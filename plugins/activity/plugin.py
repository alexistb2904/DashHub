import asyncio
import datetime as dt
import time
from collections import OrderedDict, deque
from urllib.parse import unquote

from aiohttp import web

from dashhub.activity_native import IdleProbe
from dashhub.api import Plugin, action, field
from dashhub.focus import backend

from .agents import AgentActivity
from .catalog import PRESETS, WIDGETS
from .context import ContextResolver
from .sessions import DIMENSIONS, Timeline
from .store import ActivityStore, Session

PERIODS = {"day", "week", "month", "year"}
FILTERS = ("category", "app", "project", "language", "game")
CHECKPOINT = 30
MAX_GAP = 12
STATS_TTL = 15
MAX_FILTERS = 12
SUMMARY = {"screen", "idle", "coding", "gaming", "ai_real", "ai_cumulative", "ai_overlap", "ai_assistance",
           "sessions", "average", "longest", "daily_average", "streak", "ai_sessions", "ai_tasks", "ai_edits",
           "ai_added", "ai_removed", "goal_daily", "goal_weekly", "gaming_limit"}


def anonymous_metrics(data):
    return {k: v for k, v in data.items() if k in SUMMARY and (v is None or type(v) in (float, int, bool))}


def screen_access(req, setting):
    settings = req.app["settings"]
    if req["role"] == "admin":
        return "admin"
    if not any(isinstance(c, dict) and c.get("ip") == req.remote for c in (*settings["casts"], *settings["clients"])):
        return None
    return {"screens": "full", "summary": "summary"}.get(setting)


def _int(value, minimum, maximum, default):
    try:
        return min(maximum, max(minimum, int(value)))
    except (TypeError, ValueError, OverflowError):
        return default


def _text(value):
    return value.strip()[:120] if isinstance(value, str) else ""


def _project_allowed(config, project):
    from fnmatch import fnmatchcase

    rules = config.get("exclude_projects")
    return not any(fnmatchcase(project.casefold(), str(rule).casefold())
                   for rule in (rules[:200] if isinstance(rules, list) else []))


def _duration(row):
    return round(max(0, row.end - row.start), 1) if row else 0


class Activity(Plugin):
    id = "activity"
    name = "activity.name"
    description = "activity.description"
    icon = "clock"
    category = "activity"
    opt_in = always = private_storage = private_state = True
    interval = 2
    widgets = WIDGETS
    presets = PRESETS
    settings = [
        field("visibility", "activity.visibility", "select", "screens",
              [("screens", "activity.share_screens"), ("summary", "activity.paired_totals"), ("local", "activity.local_only")],
              help="activity.visibility_help"),
        field("daily_goal", "activity.daily_goal_minutes", "number", 0, min=0, max=1440, help="activity.daily_goal_help"),
        field("mode", "activity.mode", "select", "standard",
              [(mode, "activity." + mode) for mode in ("essential", "standard", "advanced")],
              help="activity.mode_help", advanced=True),
        field("idle_seconds", "activity.idle_after", "number", 300, min=15, max=3600, help="activity.idle_help", advanced=True),
        field("controller", "activity.controller", "bool", True, help="activity.controller_help", advanced=True),
        field("weekly_goal", "activity.weekly_goal_minutes", "number", 0, min=0, max=10080, advanced=True),
        field("coding_goal", "activity.coding_goal_minutes", "number", 0, min=0, max=1440, advanced=True),
        field("gaming_limit", "activity.gaming_limit_minutes", "number", 0, min=0, max=1440, advanced=True),
        field("rules", "activity.rules", "list", [], help="activity.rules_help", advanced=True),
        field("productive", "activity.productive", "list", [], help="activity.productive_help", advanced=True),
        field("exclude_apps", "activity.exclude_apps", "list", [], help="activity.exclusions_help", advanced=True),
        field("exclude_projects", "activity.exclude_projects", "list", [], help="activity.exclusions_help", advanced=True),
        field("exclude_categories", "activity.exclude_categories", "list", [], help="activity.exclusions_help", advanced=True),
        field("retention_days", "activity.retention", "number", 90, min=1, max=365, help="activity.retention_help", advanced=True),
        field("file_history", "activity.file_history", "bool", False, help="activity.file_help", advanced=True),
    ]

    def screen_access(self, req):
        return screen_access(req, self.config.get("visibility"))

    @property
    def mode(self):
        value = self.config.get("mode")
        return value if value in ("essential", "standard", "advanced") else "standard"

    async def start(self):
        self.lock = asyncio.Lock()
        self.store = ActivityStore(self.storage)
        self.timeline = Timeline()
        self.resolver = ContextResolver()
        self.probe = IdleProbe()
        self.agents = AgentActivity(project_allowed=lambda project: _project_allowed(self.config, project))
        self.frames = deque(maxlen=128)
        self.agent_rows = OrderedDict()
        self.manual_rows = OrderedDict()
        self.cache = OrderedDict()
        self.last_frame = None
        self.sleeping = self.discontinuity = False
        self.lock_status = None
        self.last_context = None
        self.last_resolution = 0
        self.last_tick = None
        self.last_checkpoint = 0
        self.last_automation = 0
        self.automation_totals = {}
        self.focus_off = self.agent_off = None
        self.manual = None
        self.paused_until = 0
        self.was_idle = False
        self.returned = 0
        self.available = False
        self.idle_available = False
        self.live = False
        try:
            await self.store.start()
        except BaseException:
            self.probe.close()
            await self.storage.close()
            self.__dict__.pop("storage", None)
            raise
        self.live = True
        self._subscribe()
        self._publish()

    def _subscribe(self):
        system = self.host.plugins.get("system")
        if system is not None and hasattr(system, "focus_wake"):
            details = True if self.mode != "essential" or self.config.get("exclude_projects") else "app"
            self.focus_off = system.subscribe_focus(self._focus, details=details)
        if self.mode != "essential":
            self.agent_off = self.host.observe_state("agents", self._agent)
            self.host.activity_agent_marker = self._mark
            self._agent(self.host.state.get("agents"), time.time())

    def _unsubscribe(self):
        for unsubscribe in (self.focus_off, self.agent_off):
            if unsubscribe:
                unsubscribe()
        self.focus_off = self.agent_off = None
        if getattr(self.host, "activity_agent_marker", None) == self._mark:
            self.host.activity_agent_marker = None
        self.frames.clear()
        self.last_frame = self.last_context = None

    def power_changed(self, event):
        if getattr(self, "live", False):
            self.sleeping = event == "sleep"
            self.discontinuity = True
            self.refresh()

    def _focus(self, window, at):
        # Fullscreen status is for auto profiles, not an Activity dimension.
        key = (window.app, window.pid, window.window_id, window.title) if window else None
        if self.last_frame is not None and self.last_frame[0] == key:
            return
        self.last_frame = (key, window)
        self.frames.append((at, window))
        self.refresh()

    def _agent(self, value, now):
        if not self.paused_until and self.mode != "essential":
            self.agents.observe(value, now)

    def _mark(self, *args, **kwargs):
        if not self.paused_until and self.mode != "essential":
            self.agents.mark(*args, **kwargs)

    async def stop(self):
        if not getattr(self, "live", False):
            return
        self.live = False
        self._unsubscribe()
        async with self.lock:
            self.timeline.stop()
            self._close_manual()
            self._agent_close(time.time())
            try:
                await self._save(time.time(), include_agents=False)
            finally:
                self.probe.close()
                self.resolver.clear()
                await self.storage.close()
                self.__dict__.pop("storage", None)
                self.store = None
                self.cache.clear()

    async def configure(self):
        if not self.live:
            return
        async with self.lock:
            self._unsubscribe()
            self.timeline.stop()
            self._agent_close(time.time())
            await self._save(time.time(), include_agents=False)
            self.resolver = ContextResolver()
            self.last_resolution = 0
            self.last_automation = 0
            self.cache.clear()
            if not self.paused_until:
                self._subscribe()
            self._publish()

    def _agent_close(self, now):
        for row in self.agents.close(now) or []:
            self.agent_rows[row.id] = row

    async def _save(self, now, include_agents=True):
        if include_agents and self.mode != "essential" and not self.paused_until:
            for row in self.agents.drain(now):
                self.agent_rows[row.id] = row
        current_manual = self.manual
        if current_manual is not None and now >= current_manual.start:
            from dataclasses import replace

            current_manual = replace(current_manual, end=now)
        rows = [*self.timeline.pending(), *self.agent_rows.values(), *self.manual_rows.values()]
        if current_manual and current_manual.end > current_manual.start:
            rows.append(current_manual)
        await self.store.record(rows, retention_days=_int(self.config.get("retention_days"), 1, 365, 90))
        self.timeline.ack()
        self.agent_rows.clear()
        self.manual_rows.clear()
        self.cache.clear()
        self.last_checkpoint = time.monotonic()

    async def poll(self):
        async with self.lock:
            if not self.live:
                return
            now, mono = time.time(), time.monotonic()
            if self.paused_until:
                if mono < self.paused_until:
                    return
                self.paused_until = 0
                self.last_tick = None
                self._subscribe()
            threshold = _int(self.config.get("idle_seconds"), 15, 3600, 300)
            sample = await self.probe.read(threshold=threshold)
            self.lock_status = sample.locked
            self.idle_available = sample.idle_seconds is not None
            late = self.last_tick is not None and (now - self.last_tick > MAX_GAP or now < self.last_tick)
            interrupted = late or sample.interrupted or self.discontinuity or self.sleeping or sample.locked is True
            self.discontinuity = False
            if interrupted:
                if late or sample.interrupted or self.sleeping:
                    self.agents.interrupt(now)
                self.timeline.stop()
                self._close_manual()
                self.frames.clear()
                self.last_context = None
                if self.sleeping or sample.locked is True:
                    self.last_tick = now
                    self._publish(status="sleeping" if self.sleeping else "locked")
                    if mono - self.last_checkpoint >= CHECKPOINT:
                        await self._save(now)
                    return
            if self.host.state.get(self.id, {}).get("status") in ("locked", "sleeping"):
                interrupted = True
            idle = sample.idle_seconds
            frames = list(self.frames)
            self.frames.clear()
            if self.last_frame and (interrupted or (not frames and mono - self.last_resolution >= 8)):
                frames = [(now, self.last_frame[1])]
            for at, window in frames:
                if not window or not window.app:
                    self.last_context = None
                else:
                    self.last_context = await asyncio.to_thread(self.resolver.resolve, window, self.config)
                self.available = window is not None
                self.last_resolution = mono
                controller_idle = sample.controller_idle_seconds
                observed_idle = min(idle, controller_idle) if (
                    idle is not None and controller_idle is not None and self.config.get("controller", True)
                    and (self.last_context or {}).get("category") == "gaming"
                ) else idle
                if observed_idle is None or observed_idle < threshold or not self.last_context:
                    self.timeline.observe(max(at, self.last_tick or at), self.last_context)
            if (self.last_context or {}).get("category") == "gaming" and self.config.get("controller", True):
                if sample.controller_idle_seconds is not None and idle is not None:
                    idle = min(idle, sample.controller_idle_seconds)
            idle_for = max(0, idle - threshold) if self.last_context and idle is not None else 0
            self.timeline.observe(now, self.last_context, idle_for=idle_for)
            if self.was_idle and self.timeline.row and self.timeline.row.kind == "active":
                self.returned += 1
            self.was_idle = idle_for > 0
            self.last_tick = now
            if mono - self.last_checkpoint >= CHECKPOINT or len(self.timeline.finished) >= 48:
                await self._save(now)
            await self._automation(now, mono)
            self._publish()

    def _current(self, status=None):
        row = self.timeline.row
        now = self.last_tick or time.time()
        return {**{k: getattr(row, k, "") for k in DIMENSIONS if k != "file"},
                "since": row.start if row else None, "duration": _duration(row),
                "icon_id": (self.last_context or {}).get("app_id", "") if row and row.kind == "active" else "",
                "status": status or ("paused" if self.paused_until else "sleeping" if self.sleeping else
                                     "locked" if self.lock_status else row.kind if row else
                                     "ready" if self.available else "unavailable"),
                "manual": bool(self.manual and self.manual.start <= now)}

    def _publish(self, status=None):
        current = self._current(status)
        self.publish({"active_seconds": None, "coding_seconds": None, "gaming_seconds": None, "ai_seconds": None,
                      "daily_goal": False, "weekly_goal": False, "status": current["status"], "category": current["category"], "project": current["project"],
                      "app": current["app"], "session_seconds": int(current["duration"]),
                      "idle_return": self.returned, "focus_session": bool(self.manual),
                      **(self.automation_totals if not self.paused_until else {})})

    async def _automation(self, now, mono):
        autos = self.host.deck.get("automations") or []
        if not autos or mono - self.last_automation < 10:
            return
        paths = set()

        def watched(block):
            if isinstance(block.get("path"), str) and block["path"]:
                paths.add(block["path"])
            for condition in block.get("conds") or []:
                if isinstance(condition, dict):
                    watched(condition)

        for auto in autos:
            if auto.get("enabled", True):
                watched(auto.get("trigger") or {})
                watched(auto.get("only") or {})
        if not any(path.startswith("activity.") for path in paths):
            self.automation_totals = {}
            return
        self.last_automation = mono
        wanted = sorted(p.removeprefix("activity.app_seconds.") for p in paths
                        if p.startswith("activity.app_seconds."))[:16]
        labels = {key: unquote(key) for key in wanted}
        totals = await self.store.automation_totals(now, weekly="activity.weekly_goal" in paths, apps=labels.values())
        dg = _int(self.config.get("daily_goal"), 0, 1440, 0) * 60
        wg = _int(self.config.get("weekly_goal"), 0, 10080, 0) * 60
        row = self.timeline.row
        unsaved = 0 if not row else max(0, row.end - (self.timeline.saved_end or row.start))
        live = unsaved if row and row.kind == "active" else 0
        self.automation_totals = {
            "active_seconds": int(totals["screen"] + live),
            "coding_seconds": int(totals["coding"] + (live if row and row.category == "development" else 0)),
            "gaming_seconds": int(totals["gaming"] + (live if row and row.category == "gaming" else 0)),
            "ai_seconds": int(totals["ai_real"] or 0),
            "daily_goal": bool(dg and totals["screen"] + live >= dg),
            "weekly_goal": bool(wg and totals["weekly"] + live >= wg),
        }
        if wanted:
            self.automation_totals["app_seconds"] = {
                key: int(totals["apps"].get(label, 0) + (live if row and row.app.casefold() == label.casefold() else 0))
                for key, label in labels.items()
            }

    @action("pause", "activity.pause", icon="pause", fields=[
        field("minutes", "activity.pause_minutes", "number", 15, min=1, max=1440),
    ])
    async def pause(self, minutes=15):
        async with self.lock:
            if not self.live:
                return
            self.paused_until = time.monotonic() + 60 * _int(minutes, 1, 1440, 15)
            self._unsubscribe()
            self.timeline.stop()
            self._close_manual()
            self._agent_close(time.time())
            await self._save(time.time(), include_agents=False)
            self._publish()

    @action("resume", "activity.resume", icon="play")
    async def resume(self):
        async with self.lock:
            if self.live and self.paused_until:
                self.paused_until = 0
                self.last_tick = None
                self._subscribe()
                self._publish()
                self.refresh()

    @action("start_focus", "activity.start_focus", icon="clock")
    async def start_focus(self):
        from uuid import uuid4

        async with self.lock:
            if self.live and not self.paused_until and self.manual is None:
                now = time.time()
                self.manual = Session(uuid4().hex, now, now, kind="manual")
                self._publish()

    def _close_manual(self):
        if self.manual:
            from dataclasses import replace

            end = self.last_tick or self.manual.start
            if end > self.manual.start:
                self.manual_rows[self.manual.id] = replace(self.manual, end=end)
            self.manual = None

    @action("end_focus", "activity.end_focus", icon="check")
    async def end_focus(self):
        async with self.lock:
            if self.live and self.manual:
                self.last_tick = time.time()
                self._close_manual()
                await self._save(time.time())
                self._publish()

    def routes(self):
        return [("GET", "metrics", self._metrics), ("GET", "export", self._export), ("POST", "delete", self._delete),
                ("GET", "icon", self._icon), ("GET", "labels", self._labels)]

    async def _labels(self, req):
        from dashhub import i18n

        self._check(req, "admin")
        dimension = req.query.get("dimension", "")
        if dimension not in FILTERS:
            raise web.HTTPBadRequest()
        async with self.lock:
            self._check(req, "admin")
            seen = await self.store.labels(dimension)
        folder = self.folder / "locales" if self.folder else None
        if dimension == "category":
            rules = self.config.get("rules")
            ruled = [str(r).rpartition("=")[2].strip() for r in (rules[:200] if isinstance(rules, list) else []) if "=" in str(r)]
            seen = sorted({*seen, *filter(None, ruled)}, key=str.casefold)

        def label(value):
            if dimension != "category":
                return value
            key = "activity." + ("gaming_category" if value.casefold() == "gaming" else value.casefold())
            shown = i18n.t(key, folder)
            return value if shown == key else shown

        options = [{"value": "", "label": i18n.t("activity.no_filter", folder)}]
        options += [{"value": value, "label": label(value)} for value in seen]
        return web.json_response(options, headers={"Cache-Control": "no-store"})

    def _check(self, req, *allowed):
        access = self.screen_access(req)
        if access not in allowed:
            raise web.HTTPForbidden()
        if not getattr(self, "live", False):
            raise web.HTTPServiceUnavailable()
        return access

    async def _metrics(self, req):
        admin = self._check(req, "admin", "full", "summary") != "summary"
        period = req.query.get("period", "day")
        filters = {k: _text(req.query.get(k)) for k in FILTERS}
        if period not in PERIODS:
            raise web.HTTPBadRequest()
        if not admin and any(filters.values()):
            raise web.HTTPForbidden()
        limit = _int(req.query.get("limit"), 1, 40, 10)
        # Identical requests share the same snapshot, including concurrent clients.
        key = (period, admin, limit if admin else 1, *filters.values())
        async with self.lock:
            admin = self._check(req, "admin", "full", "summary") != "summary"
            if not admin and any(filters.values()):
                raise web.HTTPForbidden()
            at = time.monotonic()
            cached = self.cache.get(key)
            if not cached or at - cached[0] >= STATS_TTL:
                data = await self.store.metrics(period=period, limit=limit if admin else 1, **filters)
                productive = self.config.get("productive")
                names = {str(n).casefold() for n in productive[:200]} if isinstance(productive, list) else set()
                data.update(goal_daily=_int(self.config.get("daily_goal"), 0, 1440, 0) * 60,
                            goal_weekly=_int(self.config.get("weekly_goal"), 0, 10080, 0) * 60,
                            coding_goal=_int(self.config.get("coding_goal"), 0, 1440, 0) * 60,
                            gaming_limit=_int(self.config.get("gaming_limit"), 0, 1440, 0) * 60,
                            productivity=[item for item in data["categories"] if item["label"].casefold() in names])
                cached = self.cache[key] = (at, data if admin else anonymous_metrics(data))
                self.cache.move_to_end(key)
                if len(self.cache) > MAX_FILTERS:
                    self.cache.popitem(last=False)
            payload = {**cached[1]}
            if admin:
                agents = self.host.plugins.get("agents")
                payload.update(current=self._current(), mode=self.mode, backend=backend(), idle_available=self.idle_available,
                               ai_available=bool(self.mode != "essential" and agents and self.host.enabled(agents) and not agents.error))
            return web.json_response(payload, headers={"Cache-Control": "no-store"})

    async def _icon(self, req):
        self._check(req, "admin", "full")
        identifier = _text(req.query.get("app"))
        async with self.lock:
            self._check(req, "admin", "full")
            icon = await asyncio.to_thread(self.resolver.icon, identifier) if identifier else None
        if not icon:
            raise web.HTTPNotFound()
        kind = "image/svg+xml" if b"<svg" in icon[:2048] else "image/jpeg" if icon.startswith(b"\xff\xd8\xff") else "image/png"
        return web.Response(body=icon, content_type=kind, headers={
            "Cache-Control": "private, max-age=60", "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
        })

    async def _export(self, req):
        self._check(req, "admin")
        format = req.query.get("format", "json")
        if format not in ("json", "csv"):
            raise web.HTTPBadRequest()
        async with self.lock:
            self._check(req, "admin")
            await self._save(time.time())
            data = await self.store.export(format=format)
        headers = {"Cache-Control": "no-store", "Content-Disposition": f'attachment; filename="dashhub-activity.{format}"'}
        if format == "json" and not isinstance(data, str):
            return web.json_response(data, headers=headers)
        return web.Response(text=data, content_type="text/csv" if format == "csv" else "application/json", headers=headers)

    async def _delete(self, req):
        self._check(req, "admin")
        try:
            args = await req.json()
            if not isinstance(args, dict):
                raise ValueError()
            before = args.get("before") or None
            if before is not None:
                before = dt.date.fromisoformat(before).isoformat()
            filters = {k: _text(args.get(k)) or None for k in ("app", "project", "category")}
            if args.get("all") is not True and not before and not any(filters.values()):
                raise ValueError()
        except (ValueError, TypeError):
            raise web.HTTPBadRequest() from None
        async with self.lock:
            self._check(req, "admin")
            now = time.time()
            self.timeline.stop()
            self._close_manual()
            self._agent_close(now)
            await self._save(now, include_agents=False)
            await self.store.delete(**({} if args.get("all") is True else dict(before=before, **filters)))
            self.cache.clear()
            self.automation_totals = {}
            self._publish()
        return web.json_response({"ok": True}, headers={"Cache-Control": "no-store"})

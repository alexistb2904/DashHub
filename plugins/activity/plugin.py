import asyncio
import datetime as dt
import os
import re
import sys
import time
from collections import OrderedDict, deque
from urllib.parse import unquote

from aiohttp import web

from dashhub.platform.activity_native import IdleProbe
from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, field
from dashhub.platform.focus import backend

from .agents import AgentActivity
from .catalog import PRESETS, WIDGETS
from .context import CATEGORIES, EDITORS, HOME, KNOWN, OVERLAYS, ContextResolver, _plain, _prefix
from .exclusions import KINDS, OLD_LISTS, RULE_LIMIT, Exclusions, entries, merged
from .sessions import DIMENSIONS, Timeline
from .store import ActivityStore, Session

PERIODS = {"day", "week", "month", "year"}
FILTERS = ("category", "app", "project", "language", "game")
NAMED = {"categories": "category", "applications": "app", "projects": "project", "languages": "language", "games": "game", "gaming_breakdown": "game"}
ERASABLE = ("app", "project", "category", "agent")
SITES = ("YouTube", "Netflix", "Twitch", "Prime Video", "Disney+", "Facebook", "Instagram", "TikTok", "Reddit", "WhatsApp", "Gmail", "ChatGPT")
WATCHED = {"navigation", "entertainment", "communication", "gaming", "study"}
WATCH_LIMIT = 3 * 3600
SLEPT = 60
CHECKPOINT = 30
MAX_GAP = 12
STATS_TTL = 15
MAX_FILTERS = 12
SUMMARY = {"screen", "idle", "coding", "gaming", "ai_real", "ai_cumulative", "ai_overlap", "ai_assistance",
           "sessions", "average", "longest", "daily_average", "streak", "ai_sessions", "ai_tasks", "ai_edits",
           "ai_added", "ai_removed", "ai_unmeasured", "away", "locked", "asleep", "unknown", "goal_daily", "goal_weekly", "coding_goal", "gaming_limit"}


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


def _awake_or_not():
    """A clock that also runs while the PC sleeps, to tell a sleep from someone changing the time."""
    for name in ("CLOCK_BOOTTIME", "CLOCK_MONOTONIC"):
        if sys.platform != "win32" and hasattr(time, name):
            return time.clock_gettime(getattr(time, name))
    return time.monotonic()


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
        field("exclude", "activity.exclude", "remote", [], url="/p/activity/exclusions", multi=True, custom=True,
              help="activity.exclude_help"),
        field("excluded_time", "activity.excluded_time", "select", "unnamed",
              [("unnamed", "activity.excluded_unnamed"), ("skip", "activity.excluded_skip")], help="activity.excluded_time_help", advanced=True),
        field("mode", "activity.mode", "select", "standard",
              [(mode, "activity." + mode) for mode in ("essential", "standard", "advanced")],
              help="activity.mode_help", advanced=True),
        field("idle_seconds", "activity.idle_after", "number", 300, min=15, max=3600, help="activity.idle_help", advanced=True),
        field("media", "activity.media", "bool", True, help="activity.media_help", advanced=True),
        field("controller", "activity.controller", "bool", True, help="activity.controller_help", advanced=True),
        field("weekly_goal", "activity.weekly_goal_minutes", "number", 0, min=0, max=10080, advanced=True),
        field("coding_goal", "activity.coding_goal_minutes", "number", 0, min=0, max=1440, advanced=True),
        field("gaming_limit", "activity.gaming_limit_minutes", "number", 0, min=0, max=1440, advanced=True),
        field("rules", "activity.rules", "list", [], help="activity.rules_help", advanced=True),
        field("productive", "activity.productive", "list", [], help="activity.productive_help", advanced=True),
        field("exclude_apps", "activity.exclude", "hidden", []),
        field("exclude_projects", "activity.exclude", "hidden", []),
        field("exclude_categories", "activity.exclude", "hidden", []),
        field("retention_days", "activity.retention", "number", 90, min=1, max=365, help="activity.retention_help", advanced=True),
        field("file_history", "activity.file_history", "bool", False, help="activity.file_help", advanced=True),
    ]

    stream_deck_support = {"activity.current": "simple"}

    def stream_deck(self, w, wide, high):
        # Reports and the timeline come from the database through /metrics, too slow for a key: they keep the icon and the name.
        if w.get("type") != "activity.current":
            return None
        s, report = self.host.state.get("activity") or {}, w.get("report") or "current_activity"
        icon = {"current_project": "folder", "current_game": "gamepad"}.get(report, "monitor")
        name = s.get("project") if report == "current_project" else s.get("app") if report != "current_game" or s.get("category") == "gaming" else ""
        if s.get("status") != "active" or not name:
            return keyart.away(icon)
        spent = keyart.fmt(keyart.number(s.get("session_seconds")), "minutes")
        if wide * high == 1:
            return {"faces": [{"t": "words", "text": name, "icon": icon, "top": spent}]}
        return {"faces": [{"t": "icon", "icon": icon, "foot": spent}, *keyart.say(name, min(wide * high - 1, 2))]}

    def screen_access(self, req):
        return screen_access(req, self.config.get("visibility"))

    @property
    def mode(self):
        value = self.config.get("mode")
        return value if value in ("essential", "standard", "advanced") else "standard"

    async def start(self):
        self.lock = asyncio.Lock()
        self._read_exclusions()
        self.store = ActivityStore(self.storage)
        self.timeline = Timeline(track_away=not self.excluded.kind("away"))
        self.resolver = ContextResolver()
        self.probe = IdleProbe()
        self.agents = AgentActivity(self._agent_project)
        self.frames = deque(maxlen=128)
        self.agent_rows = OrderedDict()
        self.manual_rows = OrderedDict()
        self.cache = OrderedDict()
        self.last_frame = None
        self.sleeping = self.slept = self.discontinuity = False
        self.last_boot = None
        self.touched = self.watched = 0
        self.front = ""
        self.lock_status = None
        self.last_context = None
        self.known_games = None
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

    def _read_exclusions(self):
        # Lists saved by an older version join the single one. The file keeps them until the next change of a setting.
        self.config["exclude"] = merged(self.config)
        self.config.update((key, []) for key in OLD_LISTS)
        self.excluded = Exclusions(self.config)

    def _agent_project(self, agent, session, label, cwd=None, files=()):
        plugin = self.host.plugins.get("agents")
        if self.excluded.agent(agent, getattr(plugin, "NAMES", {}).get(agent, "")):
            return None
        known = getattr(plugin, "sessions", {}).get((agent, session)) or {}
        if cwd is None:
            # A folder on another PC says nothing about the folders of this one.
            cwd = "" if known.get("remote") or known.get("machine") else known.get("cwd", "")
        if not cwd and known.get("cwd") and HOME.fullmatch(_plain(known["cwd"])):
            label = ""
        paths = [os.path.normpath(os.path.join(cwd, file)) for file in files] if cwd else []
        project, names = self.resolver.place(cwd, paths[0] if paths else "") if cwd else (label, (label,))
        if self.excluded.rules["project"] or self.excluded.rules["any"]:
            # An agent started elsewhere can still write in a project that must not be counted.
            for folder in {os.path.dirname(path) for path in paths}:
                at, more = self.resolver.place(folder)
                names = (*names, at, *more)
        return None if self.excluded.project(project, *names) else project

    def _counts_agents(self):
        return self.mode != "essential" and not self.excluded.kind("ai")

    def _subscribe(self):
        system = self.host.plugins.get("system")
        if system is not None and hasattr(system, "focus_wake"):
            details = True if self.mode != "essential" or self.excluded.titles or self.excluded.rules["project"] else "app"
            self.focus_off = system.subscribe_focus(self._focus, details=details)
        if self._counts_agents():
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
        self.front = ""

    def power_changed(self, event):
        if getattr(self, "live", False):
            self.sleeping = event == "sleep"
            self.slept = self.slept or self.sleeping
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
        if not self.paused_until and self._counts_agents():
            self.agents.observe(value, now)

    def _mark(self, kind, *args, **kwargs):
        if self.paused_until or not self._counts_agents():
            return
        if self.excluded.kind("lines"):
            if kind == "unmeasured":
                return
            kwargs.update(added=0, removed=0)
        self.agents.mark(kind, *args, **kwargs)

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
            self.timeline.stop()
            self._agent_close(time.time())
            await self._save(time.time(), include_agents=False)
            # Last, so an edit reported during the save is not lost.
            self._unsubscribe()
            self._read_exclusions()
            self.timeline.track_away = not self.excluded.kind("away")
            self.resolver = ContextResolver()
            self.known_games = None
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
        if include_agents and self._counts_agents() and not self.paused_until:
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

    def _games(self):
        games = self.host.plugins.get("games")
        listed = getattr(games, "games", None)
        if listed is self.known_games:
            return
        self.known_games = listed
        dirs, how, found = getattr(getattr(games, "library", None), "dirs", {}), getattr(games, "how", {}), {}
        for game in listed or ():
            place = (how.get(game["id"]) or {}).get("stop") or dirs.get(game["id"])
            if place and game.get("name") and len(getattr(place, "parts", ())) > 2:
                found[_prefix(place)] = (f"{game.get('source') or 'game'}:{game['id']}".casefold()[:128], str(game["name"])[:96])
        self.resolver.library = found

    async def _context(self, window):
        """What is in front. {} is time at the PC without a name, None is time that must not be recorded."""
        if not window or not window.app:
            self.front = ""
            # Without the last input either, nothing says that someone is there.
            return {} if self.idle_available else None
        if window.app.casefold().removesuffix(".exe") in OVERLAYS and self.front == "gaming":
            return self.last_context
        context = await asyncio.to_thread(self.resolver.resolve, window, self.config)
        self.front = self.resolver.category
        return context if context is not None else None if self.config.get("excluded_time") == "skip" else {}

    def _presence(self, sample, now, threshold):
        """The last moment someone was surely at the PC, and "" when they have been gone for long enough to be away."""
        idle, category = sample.idle_seconds, self.front
        if idle is None:
            return now, None
        if category == "gaming" and self.config.get("controller", True) and sample.controller_idle_seconds is not None:
            idle = min(idle, sample.controller_idle_seconds)
        self.touched = max(self.touched, now - idle)
        if self.config.get("media", True) and sample.display_wanted and now - self.touched < WATCH_LIMIT and (category in WATCHED or not self.last_context):
            self.watched = now
            return now, None
        # The end of a film is not an absence that began at the last key press.
        idle = min(idle, now - self.watched)
        return now - idle, "" if idle >= threshold else None

    async def poll(self):
        async with self.lock:
            if not self.live:
                return
            now, mono, boot = time.time(), time.monotonic(), _awake_or_not()
            if self.paused_until:
                if mono < self.paused_until:
                    return
                self._unpause(now)
            threshold = _int(self.config.get("idle_seconds"), 15, 3600, 300)
            sample = await self.probe.read(threshold=threshold)
            self.lock_status = sample.locked
            self.idle_available = sample.idle_seconds is not None
            late = self.last_tick is not None and (now - self.last_tick > MAX_GAP or now < self.last_tick)
            asleep = self.sleeping or late and now > self.last_tick and (self.slept or boot - self.last_boot >= SLEPT)
            if self.last_tick is not None and now < self.last_tick:
                self.touched = self.watched = 0
            cut = late or sample.interrupted or self.discontinuity or self.sleeping
            interrupted = cut or self.host.state.get(self.id, {}).get("status") in ("locked", "sleeping")
            self.discontinuity, self.slept = False, self.sleeping
            self.last_boot = boot
            if cut:
                self.agents.interrupt(now)
                self._close_manual()
                if asleep and self.last_tick is not None:
                    self.timeline.observe(now, None, confirmed=0, away="asleep")
                else:
                    self.timeline.stop()
            if self.sleeping or sample.locked is True:
                self._close_manual()
                self.frames.clear()
                self.last_context = None
                self.front = ""
                if not self.sleeping:
                    self.timeline.observe(now, None, confirmed=now - (sample.idle_seconds or 0), away="locked")
                self.last_tick = now
                self._publish(status="sleeping" if self.sleeping else "locked")
                if mono - self.last_checkpoint >= CHECKPOINT:
                    await self._save(now)
                return
            self._games()
            frames = list(self.frames)
            self.frames.clear()
            if self.last_frame and (interrupted or (not frames and mono - self.last_resolution >= 8)):
                frames = [(now, self.last_frame[1])]
            for at, window in frames:
                self.last_context = await self._context(window)
                self.available = window is not None
                self.last_resolution = mono
                confirmed, away = self._presence(sample, now, threshold)
                if away is None:
                    self.timeline.observe(min(now, max(at, self.last_tick or at)), self.last_context, confirmed=confirmed)
            confirmed, away = self._presence(sample, now, threshold)
            self.timeline.observe(now, self.last_context, confirmed=confirmed, away=away)
            if self.was_idle and away is None:
                self.returned += 1
            self.was_idle = away is not None
            self.last_tick = now
            if mono - self.last_checkpoint >= CHECKPOINT or len(self.timeline.finished) >= 48:
                await self._save(now)
            await self._automation(now, mono)
            self._publish()

    def _current(self, status=None):
        row = self.timeline.row
        now = self.last_tick or time.time()
        return {**{k: getattr(row, k, "") if row and row.kind == "active" else "" for k in DIMENSIONS if k != "file"},
                "since": row.start if row else None, "duration": _duration(row),
                "icon_id": (self.last_context or {}).get("app_id", "") if row and row.kind == "active" else "",
                "status": status or ("paused" if self.paused_until else "sleeping" if self.sleeping else
                                     "locked" if self.lock_status else row.kind if row and (self.available or row.kind == "idle") else
                                     "ready" if self.available else "unavailable"),
                "manual": bool(self.manual and self.manual.start <= now)}

    def _publish(self, status=None):
        current = self._current(status)
        self.publish({"active_seconds": None, "coding_seconds": None, "gaming_seconds": None, "ai_seconds": None,
                      "daily_goal": False, "weekly_goal": False, "status": current["status"], "category": current["category"], "project": current["project"],
                      "app": current["app"],
                      "session_seconds": 0 if current["status"] in ("locked", "sleeping") else int(current["duration"]),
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
                for block in (auto.get("trigger"), auto.get("only"), auto.get("repeat"), *(auto.get("also") or [])):
                    if isinstance(block, dict):
                        watched(block)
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
        unsaved = self.timeline.unsaved()
        live = sum(seconds for _, seconds in unsaved)
        self.automation_totals = {
            "active_seconds": int(totals["screen"] + live),
            "coding_seconds": int(totals["coding"] + sum(n for row, n in unsaved if row.category == "development")),
            "gaming_seconds": int(totals["gaming"] + sum(n for row, n in unsaved if row.category == "gaming")),
            "ai_seconds": int(totals["ai_real"] or 0),
            "daily_goal": bool(dg and totals["screen"] + live >= dg),
            "weekly_goal": bool(wg and totals["weekly"] + live >= wg),
        }
        if wanted:
            self.automation_totals["app_seconds"] = {
                key: int(totals["apps"].get(label, 0) + sum(n for row, n in unsaved if row.app.casefold() == label.casefold()))
                for key, label in labels.items()
            }

    def _unpause(self, now):
        self.paused_until = 0
        self.last_tick = None
        self.agents.begin(now)
        self._subscribe()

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
                self._unpause(time.time())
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
                ("GET", "icon", self._icon), ("GET", "labels", self._labels),
                ("GET", "exclusions", self._exclusions), ("POST", "exclude", self._exclude)]

    async def _labels(self, req):
        from dashhub.core import i18n

        self._check(req, "admin")
        dimension = req.query.get("dimension", "")
        if report := req.query.get("report"):
            dimension = NAMED.get(report)
            if not dimension:
                return web.json_response([])
        if dimension not in FILTERS:
            raise web.HTTPBadRequest()
        async with self.lock:
            self._check(req, "admin")
            seen = await self.store.labels(dimension)
        if dimension == "category":
            seen = sorted({*seen, *self._ruled()}, key=str.casefold)
        options = [] if report else [{"value": "", "label": i18n.t("activity.no_filter", self.folder and self.folder / "locales")}]
        options += [{"value": value, "label": self._category_label(value) if dimension == "category" else value} for value in seen]
        return web.json_response(options, headers={"Cache-Control": "no-store"})

    def _ruled(self):
        rules = self.config.get("rules")
        return {name for r in (rules[:200] if isinstance(rules, list) else []) if "=" in str(r) and (name := str(r).rpartition("=")[2].strip())}

    def _category_label(self, value):
        from dashhub.core import i18n

        key = "activity." + ("gaming_category" if value.casefold() == "gaming" else value.casefold())
        shown = i18n.t(key, self.folder and self.folder / "locales")
        return value if shown == key else shown

    async def _exclusions(self, req):
        from dashhub.core import i18n
        from dashhub.platform.apps import running_apps
        from dashhub.routes.base import _installed

        self._check(req, "admin")
        installed, running = await asyncio.gather(_installed(req.app), asyncio.to_thread(running_apps))
        async with self.lock:
            self._check(req, "admin")
            seen = {name: await self.store.labels(name) for name in ("app", "project", "category", "agent")}
        agents, games = (self.host.plugins.get(name) for name in ("agents", "games"))
        names = getattr(agents, "NAMES", {})
        folder = self.folder and self.folder / "locales"
        options, known = [], set()

        def add(kind, value, label, group):
            if label and (kind, label.casefold()) not in known:
                known.add((kind, label.casefold()))
                options.append({"value": f"{kind}:{value}", "label": label, "group": i18n.t(f"activity.group_{group}", folder)})

        for kind in KINDS:
            if kind != "files" or self.config.get("file_history"):
                add("kind", kind, i18n.t(f"activity.kind_{kind}", folder), "kinds")
        add("category", "gaming", i18n.t("activity.kind_games", folder), "kinds")
        for name in seen["app"]:
            add("app", name, name, "apps")
        for game in getattr(games, "games", None) or ():
            add("app", str(game["name"]), str(game["name"]), "games")
        for app in (*running, *installed):
            process, name = str(app.get("process") or "").removesuffix(".exe"), str(app["name"])
            key = process.casefold()
            # Several shortcuts can open the same known program, and that program is what gets excluded.
            known_app = next((table[k] for k in (key, re.sub(r"[ -]launcher$", "", key)) for table in (EDITORS, KNOWN) if k in table), None)
            add("app", known_app[1] if known_app else process or name, known_app[1] if known_app else name, "apps")
        for name in seen["project"]:
            add("project", name, name, "projects")
        for site in SITES:
            add("site", site, site, "sites")
        for name in sorted({*CATEGORIES, *seen["category"], *self._ruled()} - {"gaming"}):
            add("category", name, self._category_label(name), "categories")
        for name in dict.fromkeys((*seen["agent"], *(key for key, _ in getattr(agents, "sessions", {})), "claude", "codex")):
            add("agent", name, names.get(name, name), "agents")
        return web.json_response(options, headers={"Cache-Control": "no-store"})

    async def _exclude(self, req):
        self._check(req, "admin")
        try:
            args = await req.json()
            choice, = entries([{"value": args["value"], "label": args.get("label")}])
        except (ValueError, TypeError, KeyError, AttributeError):
            raise web.HTTPBadRequest() from None
        kept = [e for e in merged(self.config) if e["value"].casefold() != choice["value"].casefold()]
        if args.get("on", True) and len(kept) >= RULE_LIMIT:
            raise web.HTTPBadRequest()
        await self.host.set_config(self.id, {"exclude": [*kept, choice] if args.get("on", True) else kept, **{key: [] for key in OLD_LISTS}})
        return web.json_response({"ok": True}, headers={"Cache-Control": "no-store"})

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
                payload.update(current=self._current(), paused=round(max(0, self.paused_until - time.monotonic())) if self.paused_until else 0,
                               mode=self.mode, backend=backend(), idle_available=self.idle_available,
                               ai_available=bool(self._counts_agents() and agents and self.host.enabled(agents) and not agents.error))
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
            if not isinstance(args, dict) or set(args) - {"all", "before", *ERASABLE} or any(k in args and not _text(args[k]) for k in ERASABLE):
                raise ValueError()
            before = args.get("before") or None
            if before is not None:
                before = dt.date.fromisoformat(before).isoformat()
            filters = {k: _text(args.get(k)) or None for k in ERASABLE}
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

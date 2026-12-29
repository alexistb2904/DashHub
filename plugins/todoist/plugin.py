import asyncio
import json
import os
import re
import sys
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import aiohttp
from aiohttp import web

from dashhub.core import i18n
from dashhub.stream_deck import keyart
from dashhub.platform import xdg
from dashhub.api import Plugin, action, field, preset, read_capped

API = "https://api.todoist.com/api/v1"
TASK_URL = "https://app.todoist.com/app/task/"
INTERVAL = 60
FILTER_EVERY = 900
UNDO = 5
RETRY = 5
MAX_BODY = 32 * 1024 * 1024
MAX_TASKS = 20000
MAX_ROWS = 50
MAX_PAGES = 5
MAX_TEXT = 200
MAX_NAME = 80
LATE_BANNER = 900
BACKOFF = (60, 120, 300, 600, 900)
RESOURCES = json.dumps(["items", "projects", "sections", "filters", "user", "stats"])
TOKEN = re.compile(r"[A-Za-z0-9._~+/=-]{20,512}")
ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
LINK = re.compile(r"!?\[([^\[\]]*)\]\([^()\s]*\)")
MARKS = re.compile(r"\*\*|__|`")
COMMA = re.compile(r"(?<!\\),")


def open_url(url):
    if sys.platform == "win32":
        os.startfile(url)
    else:
        xdg.spawn(["open" if sys.platform == "darwin" else "xdg-open", url])


def clock():
    return time.time()


def fold(text, limit=MAX_TEXT):
    text = " ".join(str(text or "")[:4000].split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def plain(text):
    return fold(MARKS.sub("", LINK.sub(r"\1", str(text or "")[:4000]))) or "…"


def short(day):
    day = date.fromisoformat(day)
    return f"{day.month}/{day.day}" if i18n.current() in keyart.MONTH_FIRST else f"{day.day}/{day.month:02}"


def number(value, fallback=0):
    return value if isinstance(value, int) and not isinstance(value, bool) else fallback


def zone_of(info):
    try:
        return ZoneInfo(str(info["timezone"]))
    except Exception:
        try:
            return timezone(timedelta(hours=int(info["hours"]), minutes=int(info["minutes"])))
        except Exception:
            return None


def moment(due, zone):
    """A due object as (local day, local "HH:MM" or "", epoch or None). Without a trailing Z, the time is the account's own."""
    raw = str((due or {}).get("date") or "")
    try:
        if "T" not in raw:
            return date.fromisoformat(raw).isoformat(), "", None
        at = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        at = at.replace(tzinfo=zone) if at.tzinfo is None else at.astimezone(zone)
        return at.date().isoformat(), at.strftime("%H:%M"), int(at.timestamp())
    except (ValueError, OverflowError, OSError):
        return "", "", None


def task_of(raw, zone):
    due = raw.get("due") if isinstance(raw.get("due"), dict) else None
    day, at, epoch = moment(due, zone) if due else ("", "", None)
    return {
        "id": str(raw["id"]), "text": plain(raw.get("content")), "project": str(raw.get("project_id") or ""), "section": str(raw.get("section_id") or ""),
        "parent": str(raw.get("parent_id") or ""), "order": (str(raw.get("order_key") or "~"), number(raw.get("child_order"))),
        "p": 5 - min(max(number(raw.get("priority"), 1), 1), 4), "who": str(raw.get("responsible_uid") or ""),
        "due": {k: due.get(k) for k in ("date", "string", "lang", "timezone")} if day else None,
        "repeats": bool(day and due.get("is_recurring")), "day": day, "time": at, "at": epoch,
    }


def digest(data, zone):
    """Keeps the few fields used of a sync answer. The user object also carries the token and the email: neither goes further."""
    def rows(key):
        return [r for r in data.get(key) or [] if isinstance(r, dict) and ID.fullmatch(str(r.get("id") or ""))]

    out = {"full": bool(data.get("full_sync")), "token": str(data.get("sync_token") or ""), "late": str(data.get("full_sync_date_utc") or ""),
           "status": data["sync_status"] if isinstance(data.get("sync_status"), dict) else {}}
    user = data.get("user")
    if isinstance(user, dict) and user.get("id"):
        info = user.get("tz_info") or {}
        zone = zone_of(info) or zone
        out["user"] = {"id": str(user["id"]), "zone": zone, "goal": min(max(number(user.get("daily_goal")), 0), 999),
                       "monday": min(max(number(user.get("next_week"), 1), 1), 7), "lang": str(user.get("lang") or "en")[:8].replace("_", "-")}
    items = rows("items")
    gone = [r for r in items if r.get("checked") or r.get("is_deleted")]
    out["items"] = {str(r["id"]): None for r in gone}
    out["items"].update((str(r["id"]), task_of(r, zone)) for r in items[:MAX_TASKS] if not (r.get("checked") or r.get("is_deleted")))
    out["projects"] = {str(r["id"]): None if r.get("is_deleted") or r.get("is_archived") else {
        "name": fold(r.get("name"), MAX_NAME) or "…", "inbox": bool(r.get("inbox_project")), "parent": str(r.get("parent_id") or ""),
        "order": (str(r.get("order_key") or "~"), number(r.get("child_order")))} for r in rows("projects")}
    out["sections"] = {str(r["id"]): None if r.get("is_deleted") or r.get("is_archived") else {
        "name": fold(r.get("name"), MAX_NAME) or "…", "order": (str(r.get("order_key") or "~"), number(r.get("section_order")))} for r in rows("sections")}
    out["filters"] = {str(r["id"]): None if r.get("is_deleted") else {
        "name": fold(r.get("name"), MAX_NAME) or "…", "query": str(r.get("query") or "")[:1024],
        "order": (str(r.get("order_key") or "~"), number(r.get("item_order")))} for r in rows("filters")}
    if isinstance(data.get("stats"), dict):
        out["done"] = {str(d.get("date")): number(d.get("total_completed")) for d in (data["stats"].get("days_items") or [])[:7] if isinstance(d, dict)}
    return out


def view_of(w):
    view = w.get("view") or "today"
    return f"{view}:{w.get(view) or ''}" if view in ("project", "filter") else view


class TodoistError(Exception):
    def __init__(self, code, retry=0):
        super().__init__(code)
        self.code, self.retry = code, retry


PROJECT = field("project", "todoist.project", kind="remote", url="/p/todoist/projects", custom=True)
VIEW = [
    field("view", "todoist.view", kind="select", default="today", choices=[
        ["today", "todoist.today_and_overdue"], ["upcoming", "todoist.next_7_days"], ["project", "todoist.one_project"], ["filter", "todoist.a_filter"]]),
    {**PROJECT, "when": "view=project", "help": "todoist.project_help"},
    field("filter", "todoist.filter", kind="remote", url="/p/todoist/filters", custom=True, when="view=filter", help="todoist.filter_help"),
]
TASK = field("id", "todoist.task")
ROW_ACTIONS = ["todoist.complete", "todoist.undo", "todoist.postpone", "todoist.open"]


class Todoist(Plugin):
    id = "todoist"
    scope = "network"
    name = "todoist.name"
    description = "todoist.description"
    icon = "todoist"
    opt_in = True
    on_demand = True
    setup_help = "todoist.token_help"
    interval = INTERVAL
    settings = [
        field("token", "todoist.token", kind="secret", required=True, help="todoist.token_help"),
        field("notify", "todoist.notify", kind="bool", default=True, help="todoist.notify_help"),
    ]
    widgets = [
        dict(type="todoist.tasks", may=[*ROW_ACTIONS, "todoist.add"], label="todoist.task_list", icon="todoist", w=4, h=5, fields=[
            *VIEW,
            field("where", "todoist.show_projects", kind="bool", default=True),
            field("add", "todoist.show_add", kind="bool", default=True),
        ]),
        dict(type="todoist.next", may=ROW_ACTIONS, label="todoist.next_task", icon="check", w=4, h=2, fields=VIEW),
    ]
    stream_deck_support = {"todoist.tasks": "simple", "todoist.next": "simple"}
    presets = [
        preset("todoist.tasks_for_today", "list", "value", label="todoist.group_today", icon="list", text="{todoist.today}"),
        preset("todoist.overdue_tasks", "alert", "value", label="todoist.group_overdue", icon="alert", text="{todoist.overdue}"),
        preset("todoist.tasks_done_today", "check", "value", label="todoist.done_today", icon="check", text="{todoist.done_today}"),
    ]

    async def start(self):
        self._reset()
        self._show()

    async def configure(self):
        if self.rejected or self._token() != self.token:
            await self.stop()
            self._reset(keep=self.rejected)
            self._show()

    async def stop(self):
        for handle in (self.sender, self.sending, self.bell):
            if handle:
                handle.cancel()
        self.sender = self.sending = self.bell = None
        self._commit()
        if self.outbox and not self.rejected:
            try:
                await asyncio.wait_for(self._sync(), 4)
            except (TodoistError, aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError) as e:
                print(f"todoist: {len(self.outbox)} ticked tasks were not sent: {type(e).__name__}", flush=True)

    def _token(self):
        token = str(self.config.get("token") or "").strip()
        return token if TOKEN.fullmatch(token) else ""

    def _reset(self, keep=False):
        self.token = self._token()
        self.cursor = "*"
        self.user = {"id": "", "zone": datetime.now().astimezone().tzinfo, "goal": 0, "monday": 1, "lang": "en"}
        self.tasks, self.projects, self.sections, self.filters, self.done = {}, {}, {}, {}, {}
        self.hits = {}  # filter query -> {"ids", "stamp", "at", "bad"}
        if not keep:
            self.closing = {}  # task id -> command uuid, for the tasks ticked but not yet closed on Todoist
            self.outbox = {}  # command uuid -> command. Todoist runs a uuid once, so a retry never closes a recurring task twice
            self.tried = set()  # the uuids in the outbox that Todoist may have run already, without an answer that says so
        self.stamp = 0
        self.shown = None
        self.sender = self.sending = self.bell = None
        self.lock = asyncio.Lock()
        self.problem = None
        self.rejected = self.loaded = False
        self.failures = 0
        self.due = 0
        self.rung = clock()

    def status(self):
        if not str(self.config.get("token") or "").strip():
            return self.t("todoist.status_setup")
        if not self._token():
            return self.t("todoist.status_bad_token")
        return self.problem or self.error

    # ---- Todoist

    async def _call(self, method, path, seconds=15, zone=None, **kw):
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/json"}
        async with self.http.request(method, API + path, headers=headers, allow_redirects=False, timeout=aiohttp.ClientTimeout(total=seconds), **kw) as r:
            if r.status == 429:
                try:
                    retry = float(r.headers.get("Retry-After") or 0)
                except ValueError:
                    retry = 0
                raise TodoistError("rate", retry)
            if r.status != 200:
                raise TodoistError("auth" if r.status == 401 else f"http_{r.status}")
            body = await read_capped(r, MAX_BODY)
        if len(body) > MAX_BODY:
            raise TodoistError("too_big")

        def read():
            data = json.loads(body)
            if not isinstance(data, dict):
                raise ValueError("not an object")
            return digest(data, zone) if zone else data

        return read() if len(body) < 50000 else await asyncio.to_thread(read)

    async def _sync(self):
        """One request sends what waits in the outbox and brings back only what changed since the last one."""
        lock = self.lock
        async with lock:
            sent = dict(list(self.outbox.items())[:100])
            form = {"sync_token": self.cursor, "resource_types": RESOURCES}
            if sent:
                form["commands"] = json.dumps(list(sent.values()))
            before = self.tried & self.outbox.keys()
            self.tried = before | sent.keys()
            try:
                new = await self._call("POST", "/sync", 40 if self.cursor == "*" else 15, self.user["zone"], data=form)
            except aiohttp.ClientConnectorError:
                self.tried = before
                raise
            except TodoistError as e:
                if e.code in ("auth", "rate") or e.code.startswith(("http_3", "http_4")):
                    self.tried = before
                if e.code == "http_400":
                    self.cursor = "*"
                raise
            if lock is not self.lock:
                raise TodoistError("stale")
            refused = 0
            for uid, command in sent.items():
                self.outbox.pop(uid, None)
                ok = new["status"].get(uid) == "ok"
                refused += not ok
                if command["type"] == "item_close":
                    tid = command["args"]["id"]
                    if self.closing.get(tid) == uid:
                        del self.closing[tid]
                    if ok and not (self.tasks.get(tid) or {}).get("repeats"):
                        self.tasks.pop(tid, None)
            self._store(new)
        if refused:
            self.notify(self.t("todoist.refused"), self.t("todoist.refused_hint"), kind="error")
        return new

    def _store(self, new):
        user = new.get("user")
        if user:
            if self.loaded and not new["full"] and str(user["zone"]) != str(self.user["zone"]):
                new["token"] = "*"  # every due time was read in the old time zone: read them all again
            self.user = user
        if new["full"]:
            self.tasks, self.projects, self.sections, self.filters = {}, {}, {}, {}
        changed = bool(user or new["full"])
        for key, store in (("items", self.tasks), ("projects", self.projects), ("sections", self.sections), ("filters", self.filters)):
            for rid, value in new[key].items():
                changed = True
                if value is None:
                    store.pop(rid, None)
                elif rid in store or len(store) < MAX_TASKS:
                    store[rid] = value
        if "done" in new and new["done"] != self.done:
            self.done, changed = new["done"], True
        self.cursor = new["token"] or "*"
        self.loaded = True
        self.stamp += changed

    async def _update(self):
        """Syncs, then draws. True when it reached Todoist."""
        lock = self.lock
        self.due = time.monotonic() + INTERVAL - 5
        try:
            first = self.cursor == "*"
            new = await self._sync()
            if first and self._behind(new["late"]):
                await self._sync()
            await self._ask_filters()
        except TodoistError as e:
            if lock is not self.lock:
                return False
            if e.code == "auth":
                self._commit()
                self._reset(keep=True)
                self.rejected = True
                self.problem = self.t("todoist.status_refused")
            else:
                self._back_off(min(e.retry or 0, 3600))
                self.problem = self.t("todoist.status_rate_limited") if e.code == "rate" else self.t("todoist.status_error", code=e.code)
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            if lock is not self.lock:
                return False
            self._back_off()
            self.problem = self.t("todoist.status_offline")
        else:
            self.problem, self.failures = None, 0
        self._show()
        return self.problem is None

    def _behind(self, stamp):
        try:
            return clock() - datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp() > 60
        except ValueError:
            return False

    def _back_off(self, at_least=0):
        self.due = time.monotonic() + max(at_least, BACKOFF[min(self.failures, len(BACKOFF) - 1)])
        self.failures += 1

    async def _ask_filters(self):
        """Only Todoist can read its filter language: each filter shown is asked again when a task changed, or now and then for the ones about time."""
        wanted = {}
        for key in self._views():
            query = self._query(key)
            if query:
                wanted[query] = self.hits.get(query)
        self.hits = {q: h for q, h in wanted.items() if h}
        mark = (self.stamp, self._today().isoformat())
        for query, hit in wanted.items():
            if hit and hit["mark"] == mark and time.monotonic() - hit["at"] < FILTER_EVERY:
                continue
            ids, bad, more = {}, False, False
            # The endpoint takes one query, while a saved filter can hold several between commas.
            for part in [p.strip() for p in COMMA.split(query) if p.strip()][:3]:
                found, cut = await self._ask_filter(part)
                bad, more = bad or found is None, more or cut
                ids.update(dict.fromkeys(found or ()))
            self.hits[query] = {"ids": list(ids), "bad": bad and not ids, "more": more, "mark": mark, "at": time.monotonic()}

    async def _ask_filter(self, query):
        lang = self.user["lang"]
        for code in dict.fromkeys((lang, "en")):
            ids, params = [], {"query": query, "lang": code, "limit": "200"}
            try:
                for _ in range(MAX_PAGES):
                    data = await self._call("GET", "/tasks/filter", params=params)
                    ids += [str(r.get("id")) for r in data.get("results") or [] if isinstance(r, dict)]
                    if not data.get("next_cursor"):
                        return ids, False
                    params["cursor"] = str(data["next_cursor"])
                return ids, True
            except TodoistError as e:
                if e.code not in ("http_400", "http_403", "http_404"):
                    raise
        return None, False

    async def poll(self):
        if not self.token or self.rejected:
            return None
        # poll() also runs after every button press: only one a minute goes to Todoist.
        if time.monotonic() < self.due and not self._new_filter():
            self._show()
            return None
        await self._update()
        return None

    def _new_filter(self):
        return self.loaded and not self.failures and any(q and q not in self.hits for q in map(self._query, self._views()))

    # ---- What the screens get

    def _today(self):
        return datetime.fromtimestamp(clock(), self.user["zone"]).date()

    def _views(self):
        """View key -> how many rows it needs."""
        out = {}
        for w in self.deck_widgets("tasks", "next"):
            key = view_of(w)
            out[key] = max(out.get(key, 0), MAX_ROWS if w["type"] == "todoist.tasks" else 3 + len(self.closing))
        return dict(list(out.items())[:12])

    def _query(self, key):
        kind, _, value = key.partition(":")
        return (self.filters.get(value) or {"query": value.strip()[:1024]})["query"] if kind == "filter" else ""

    def _project(self, value):
        value = str(value or "").strip()
        if value in self.projects:
            return value
        return next((i for i, p in self.projects.items() if p["name"].casefold() == value.casefold() or not value and p["inbox"]), "")

    def _late(self, task, today, now):
        return task["at"] <= now if task["at"] else bool(task["day"]) and task["day"] < today

    def _mine(self):
        return [t for t in self.tasks.values() if t["project"] in self.projects and (not t["who"] or t["who"] == self.user["id"])]

    def _show(self):
        """Publishes, and does nothing at all while no task changed, no due time passed and the widgets are the same."""
        now = clock()
        views = self._views()
        mark = (self.loaded, self.stamp, tuple(self.closing), tuple(views.items()), self.problem, tuple(h["at"] for h in self.hits.values()))
        if self.shown and self.shown[0] == mark and self.shown[1] > now >= self.shown[2]:
            return
        if not self.loaded:
            self.shown = (mark, now + 86400, now)
            self.publish({"connected": False, "problem": self.status() or "", "overdue": 0, "today": 0, "left": 0, "inbox": 0, "done_today": 0, "goal": 0, "next": ""})
            self.publish({}, part="views")
            return
        day = self._today()
        today, last = day.isoformat(), (day + timedelta(days=7)).isoformat()
        mine = sorted((t for t in self._mine() if t["day"] and t["day"] < last), key=lambda t: (t["day"], t["time"] or "~", t["p"], t["order"]))
        self._ring([t for t in mine if t["at"] and t["day"] <= today and t["id"] not in self.closing], now)
        late, due, later = [], [], []
        for t in mine:
            (late if self._late(t, today, now) else due if t["day"] == today else later).append(t)
        left = [t for t in late + due if t["id"] not in self.closing]
        inbox = self._project("")
        self.publish({
            "connected": True, "day": today, "overdue": sum(t["id"] not in self.closing for t in late), "today": sum(t["id"] not in self.closing for t in due),
            "left": len(left), "inbox": sum(t["project"] == inbox and t["id"] not in self.closing for t in self.tasks.values()),
            "done_today": self.done.get(today, 0) + len(self.closing), "goal": self.user["goal"], "next": left[0]["text"] if left else "",
        })
        out = {}
        for key, most in views.items():
            kind, _, value = key.partition(":")
            name, bad, more = "", False, False
            if kind == "project":
                pid = self._project(value)
                rows, name, bad = self._tree(pid), (self.projects.get(pid) or {"name": value})["name"], not pid
            elif kind == "filter":
                hit = self.hits.get(self._query(key)) or {"ids": [], "bad": False}
                rows = [(self.tasks[i], "", 0) for i in hit["ids"] if i in self.tasks]
                rows.sort(key=lambda r: (r[0]["day"] or "~", r[0]["time"] or "~", r[0]["p"]))
                name, bad, more = (self.filters.get(value) or {"name": fold(value, MAX_NAME)})["name"], hit["bad"], hit.get("more")
            else:
                rows = [(t, "late", 0) for t in late] + [(t, "today", 0) for t in due]
                if kind == "upcoming":
                    rows += [(t, t["day"], 0) for t in later]
            out[key] = {"name": name, "n": sum(t["id"] not in self.closing for t, _, _ in rows), "rows": [
                self._row(t, group, depth, today, now, kind != "project") for t, group, depth in rows[:most]]}
            if bad:
                out[key]["bad"] = True
            if more:
                out[key]["more"] = True
        self.publish(out, part="views")
        midnight = datetime.combine(day + timedelta(days=1), datetime.min.time(), self.user["zone"]).timestamp()
        until = min([midnight, *(t["at"] for t in due if t["at"])])
        self.shown = (mark, until, now)
        if self.bell:
            self.bell.cancel()
        # The poll comes round once a minute: this wakes it at the due time itself.
        self.bell = asyncio.get_running_loop().call_later(until - now + 0.2, self.refresh) if until - now < 2 * INTERVAL else None

    def _row(self, t, group, depth, today, now, where):
        row = {"id": t["id"], "text": t["text"], "p": t["p"], "group": group, "day": t["day"], "time": t["time"], "repeats": t["repeats"], "sub": depth,
               "late": self._late(t, today, now), "done": t["id"] in self.closing, "project": self.projects.get(t["project"], {"name": ""})["name"] if where else ""}
        return {k: v for k, v in row.items() if v or k in ("text", "done")}

    def _tree(self, pid):
        """The tasks of a project as Todoist lists them: by section, each sub-task under its parent."""
        inside = {t["id"]: t for t in self.tasks.values() if t["project"] == pid} if pid else {}
        under = {}
        for t in sorted(inside.values(), key=lambda t: t["order"]):
            under.setdefault(t["parent"] if t["parent"] in inside else "", []).append(t)
        first = {"name": "", "order": ("", 0)}
        tops = sorted(under.get("", ()), key=lambda t: self.sections.get(t["section"], first)["order"])
        out = []

        def walk(t, name, depth):
            out.append((t, name, min(depth, 3)))
            if depth < 8:
                for child in under.get(t["id"], ()):
                    walk(child, name, depth + 1)

        for t in tops:
            walk(t, self.sections.get(t["section"], first)["name"], 0)
        return out

    def _ring(self, timed, now):
        since, self.rung = max(self.rung, now - LATE_BANNER), now
        if self.config.get("notify", True):
            for t in [t for t in timed if since < t["at"] <= now][:3]:
                where = self.projects.get(t["project"], {"name": ""})["name"]
                self.notify(t["text"], self.t("todoist.due_now", project=where), kind="attention", actions=[{"do": "todoist.complete", "id": t["id"]}])

    def routes(self):
        return [("GET", "projects", self._projects_route), ("GET", "filters", self._filters_route)]

    async def _lists(self, req):
        if req["role"] == "view":
            raise web.HTTPForbidden()
        if self.token and not self.loaded and not self.rejected:
            await self._update()

    async def _projects_route(self, req):
        await self._lists(req)
        out, under = [], {}
        for pid, p in sorted(self.projects.items(), key=lambda p: (not p[1]["inbox"], p[1]["order"])):
            under.setdefault(p["parent"] if p["parent"] in self.projects else "", []).append(pid)

        def walk(parent, path):
            for pid in under.get(parent, ()):
                name = path + self.projects[pid]["name"]
                out.append({"value": pid, "label": name})
                if len(path) < 200:
                    walk(pid, name + " / ")

        walk("", "")
        return web.json_response(out)

    async def _filters_route(self, req):
        await self._lists(req)
        return web.json_response([{"value": i, "label": f["name"]} for i, f in sorted(self.filters.items(), key=lambda f: f[1]["order"])])

    # ---- Actions

    def _task(self, tid):
        self._ready()
        task = self.tasks.get(str(tid))
        if not task:
            raise ValueError(self.t("todoist.task_gone"))
        return task

    def _ready(self):
        if not self.loaded:
            raise ValueError(self.status() or self.t("todoist.status_offline"))

    def _commit(self):
        for tid, uid in self.closing.items():
            self.outbox.setdefault(uid, {"type": "item_close", "uuid": uid, "args": {"id": tid}})

    async def _send_later(self):
        await asyncio.sleep(UNDO)
        self._commit()
        while self.outbox and not self.rejected:
            if not self.sending or self.sending.done():
                self.sending = asyncio.create_task(self._update())
            # A new tick cancels this task, never the request on its way: its answer says what Todoist already closed.
            if not await asyncio.shield(self.sending):
                await asyncio.sleep(max(self.due - time.monotonic(), RETRY))

    def _later(self):
        """Todoist hears of a tick only once the time to undo it is over: undoing after would lose the date of a recurring task and leave sub-tasks closed."""
        if self.sender:
            self.sender.cancel()
        self.sender = asyncio.create_task(self._send_later()) if self.closing or self.outbox else None
        self._show()

    @action("complete", "todoist.complete_a_task", hidden=True, fields=[TASK])
    async def complete(self, id=""):
        self.closing.setdefault(self._task(id)["id"], str(uuid.uuid4()))
        self._later()

    @action("complete_next", "todoist.finish_next", icon="check", short="todoist.finish_next_short")
    async def complete_next(self):
        self._ready()
        now, today = clock(), self._today().isoformat()
        left = [t for t in self._mine() if t["day"] and t["day"] <= today and t["id"] not in self.closing]
        if not left:
            raise ValueError(self.t("todoist.all_done"))
        # The same order as the list: what is late first, then by time.
        await self.complete(min(left, key=lambda t: (not self._late(t, today, now), t["day"], t["time"] or "~", t["p"], t["order"]))["id"])

    @action("undo", "todoist.undo_last", icon="undo", short="todoist.undo", fields=[{**TASK, "kind": "hidden"}])
    async def undo(self, id=""):
        tid = str(id or next(reversed(self.closing), ""))
        uid = self.closing.get(tid)
        if not uid or uid in self.tried:
            raise ValueError(self.t("todoist.too_late"))
        del self.closing[tid]
        self.outbox.pop(uid, None)
        self._later()

    @action("postpone", "todoist.move_a_task", hidden=True, fields=[TASK, field("day", "todoist.day")])
    async def postpone(self, id="", day="tomorrow"):
        command = self._move(self._task(id), day)
        self.outbox[command["uuid"]] = command
        await self._update()
        if self.outbox.pop(command["uuid"], None):
            raise ValueError(self.problem or self.t("todoist.status_offline"))

    def _day(self, day):
        today = self._today()
        return today if day == "today" else today + timedelta(days=1 if day == "tomorrow" else (self.user["monday"] - 1 - today.weekday()) % 7 or 7)

    def _move(self, task, day):
        """The same task on another day. Its hour stays, and so does its text ("every monday"), which is what keeps it recurring."""
        new, old = self._day(day), task["due"]
        due = {"date": new.isoformat()}
        if old:
            due.update({k: old[k] for k in ("string", "lang") if task["repeats"] and old.get(k)})
            raw = str(old["date"])
            if raw.endswith("Z"):
                zone = zone_of({"timezone": old.get("timezone")}) or self.user["zone"]
                local = datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(zone)
                at = datetime.combine(new, local.time(), zone).astimezone(timezone.utc)
                due.update(date=at.strftime("%Y-%m-%dT%H:%M:%SZ"), **({"timezone": old["timezone"]} if old.get("timezone") else {}))
            elif "T" in raw:
                due["date"] += "T" + raw.partition("T")[2]
        return {"type": "item_update", "uuid": str(uuid.uuid4()), "args": {"id": task["id"], "due": due}}

    @action("add", "todoist.add_a_task", icon="plus", short="todoist.add_a_task", fields=[
        field("text", "todoist.task", help="todoist.task_text_help", placeholder="todoist.task_example"),
        {**PROJECT, "help": "todoist.add_project_help"},
        field("day", "todoist.day", kind="select", default="", choices=[["", "todoist.no_day"], ["today", "todoist.group_today"], ["tomorrow", "todoist.group_tomorrow"]]),
        field("priority", "todoist.priority", kind="select", default="", choices=[["", "todoist.no_priority"], ["1", "todoist.p1"], ["2", "todoist.p2"], ["3", "todoist.p3"]]),
    ])
    async def add(self, text="", project="", day="", priority=""):
        text = " ".join(str(text or "").split())[:1000]
        if not text:
            raise ValueError(self.t("todoist.write_something"))
        if not self.token or self.rejected:
            raise ValueError(self.status() or self.t("todoist.status_setup"))
        if not self.loaded:
            await self._update()
            self._ready()
        before = set(self.tasks)
        try:
            made = await self._call("POST", "/tasks/quick", json={"text": text})
        except aiohttp.ClientConnectorError:
            raise ValueError(self.t("todoist.status_offline")) from None
        except (TodoistError, aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError) as e:
            code = e.code if isinstance(e, TodoistError) else ""
            if code in ("auth", "rate"):
                raise ValueError(self.t("todoist.status_refused" if code == "auth" else "todoist.status_rate_limited")) from None
            made = await self._look_for(text, before)
            if not made:
                raise ValueError(self.t("todoist.status_error", code=code) if code.startswith("http_4") else self.t("todoist.maybe_added")) from None
        # What the text itself says wins over the project, the day and the priority picked beside it.
        tid, target, change = str(made.get("id") or ""), self._project(project) if project else "", {}
        if day in ("today", "tomorrow") and not made.get("due"):
            change["due"] = {"date": self._day(day).isoformat()}
        if str(priority) in ("1", "2", "3") and number(made.get("priority"), 1) == 1:
            change["priority"] = 5 - int(priority)
        commands = []
        inbox = self._project("")
        placed = str(made.get("project_id") or inbox) != inbox or f"#{self.projects.get(inbox, {'name': ''})['name']}".casefold() in text.casefold()
        if target and target != inbox and not placed:
            commands.append(("item_move", {"id": tid, "project_id": target}))
        if change:
            commands.append(("item_update", {"id": tid, **change}))
        for kind, args in commands if ID.fullmatch(tid) else ():
            uid = str(uuid.uuid4())
            self.outbox[uid] = {"type": kind, "uuid": uid, "args": args}
        await self._update()
        if not any(r.get("id") == tid for v in (self.host.state.get("todoist_views") or {}).values() for r in v["rows"]):
            self.notify(self.t("todoist.task_added"), self._summary(tid) or plain(made.get("content")))

    async def _look_for(self, text, before):
        """Quick Add has no id to retry with, and an error can still leave the task behind. What it made has the words of the text, less the ones read as a date or a project."""
        words = set(plain(text).split())
        if not await self._update():
            return None
        task = next((t for i, t in self.tasks.items() if i not in before and words.issuperset(t["text"].split())), None)
        return task and {"id": task["id"], "content": task["text"], "project_id": task["project"], "priority": 5 - task["p"], "due": task["due"]}

    def _summary(self, tid):
        t = self.tasks.get(tid)
        if not t:
            return ""
        near = {self._day("today").isoformat(): "todoist.group_today", self._day("tomorrow").isoformat(): "todoist.group_tomorrow"}.get(t["day"])
        when = self.t(near) if near else short(t["day"]) if t["day"] else ""
        return " · ".join(x for x in (t["text"], f"{when} {t['time']}".strip(), self.projects.get(t["project"], {"name": ""})["name"]) if x)

    @action("open", "todoist.open_todoist", icon="todoist", fields=[{**TASK, "kind": "hidden"}])
    async def open(self, id=""):
        await asyncio.to_thread(open_url, TASK_URL + self._task(id)["id"] if id else "https://app.todoist.com/app/today")

    # ---- Stream Deck

    def stream_deck(self, w, wide, high):
        root, view = self.host.state.get("todoist") or {}, (self.host.state.get("todoist_views") or {}).get(view_of(w))
        if not root.get("connected") or not view:
            return keyart.away("todoist")
        rows, last = view["rows"], w["type"] == "todoist.next"

        def when(r):
            if r.get("time") and (r.get("day") == root["day"]):
                return i18n.hour_minute(*map(int, r["time"].split(":")))
            return short(r["day"]) if r.get("day", root["day"]) != root["day"] else ""

        faces = [{"t": "words", "text": r["text"], "icon": "check" if r["done"] else None, "top": self.t("todoist.undo") if r["done"] else when(r), "off": r["done"],
                  "fill": keyart.ALERT if r.get("late") and not r["done"] else None,
                  "do": [{"do": "todoist.undo" if r["done"] else "todoist.complete", "id": r["id"]}]} for r in rows[:1 if last else wide * high]]
        count = keyart.big(f"{view['n']}{'+' if view.get('more') else ''}", icon="check" if not view["n"] else "todoist", fill=keyart.ALERT if root["overdue"] and w.get("view", "today") == "today" else None)
        return {"faces": faces + [count] if last and faces else [count] + ([] if wide * high == 1 else faces)}

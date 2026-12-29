import asyncio
import json
import os
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlsplit

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.platform import xdg
from dashhub.api import Plugin, action, button, field, preset, read_capped

API = "https://api.linear.app/graphql"
INTERVAL = 120
SLOW = 3600  # teams and the workspace name change far less often than issues
SEEN = 1000
BACKOFF = (120, 300, 600, 900)
MAX_BODY = 6_000_000
BIG = 200_000
FETCH, FETCH_LIST, FETCH_CYCLE, NOTES, ROWS = 100, 50, 150, 50, 40
MAX_LISTS, MAX_CYCLES, MORE_PAGES = 6, 4, 4
TOKEN = re.compile(r"[A-Za-z0-9_-]{20,256}")
KEY = re.compile(r"[A-Z0-9]{1,12}-\d{1,9}")
REF = re.compile(r"[A-Za-z0-9-]{8,64}")
VIEW = re.compile(r"https://linear\.app/[^/]+/(?:.*/)?view/(?:[^/?#]*-)?([0-9a-f]{8,32})(?:[/?#].*)?")
LASTING = {"invalid input", "user error", "forbidden", "feature not accessible"}
KINDS = {"started": "doing", "completed": "done", "canceled": "done", "duplicate": "done"}
ORDER = {"doing": 0, "todo": 1, "done": 2}
SOURCE_ICONS = {"mine": "user", "due": "calendar", "created": "edit", "following": "eye", "finished": "check"}
TOLD = {"assignments": "linear.told_assignments", "mentions": "linear.told_mentions"}
BLANK = {"connected": False, "open": 0, "more": False, "doing": 0, "late": 0, "today": 0, "high": 0, "current": "", "current_title": "",
         "unread": 0, "unread_more": False}
PROBLEMS = {"setup": "linear.status_setup", "auth": "linear.status_auth", "rights": "linear.status_rights", "missing": "linear.status_missing",
            "rate": "linear.status_rate", "server": "linear.status_server", "off": "linear.status_offline"}
PRIORITIES = [["1", "linear.prio_4"], ["2", "linear.prio_3"], ["3", "linear.prio_2"], ["4", "linear.prio_1"], ["0", "linear.prio_0"]]
ISSUE = field("issue", "linear.issue", kind="remote", url="/p/linear/issues", custom=True, default="current", help="linear.issue_help")
SOURCE = field("source", "linear.source", kind="remote", url="/p/linear/sources", custom=True, default="mine", help="linear.source_help")
TEAM = field("team", "linear.team", kind="remote", url="/p/linear/teams", custom=True, help="linear.team_help")
MAY = ["linear.move", "linear.priority", "linear.assign", "linear.open"]
PAGE = "nodes { ...I } pageInfo { hasNextPage endCursor }"
FRAGMENT = """
fragment I on Issue { id identifier title priority dueDate updatedAt url state { name type } assignee { isMe displayName } }"""
REST = ("query($id: String!, $after: String!) { team(id: $id) { activeCycle { issues(first: %d, after: $after) { %s } } } }" % (FETCH_CYCLE, PAGE)) + FRAGMENT
INBOX = """inbox: notifications(first: %d) { nodes { id type category createdAt readAt snoozedUntilAt actor { displayName }
... on IssueNotification { issue { identifier title url } } ... on ProjectNotification { project { name url } }
... on InitiativeNotification { initiative { name url } } } pageInfo { hasNextPage } }""" % NOTES
WHO = "{ viewer { id teams(first: 50) { nodes { id key displayName activeCycle { id } } } } organization { urlKey } }"
PLACES = """{ customViews(first: 100) { nodes { id name modelName team { key } } }
teams(first: 100) { nodes { id key displayName cyclesEnabled } } }"""
STATES = "query($id: String!) { issue(id: $id) { id team { states(first: 50) { nodes { id name type position } } } } }"
UPDATE = "mutation($id: String!, $input: IssueUpdateInput!) { issueUpdate(id: $id, input: $input) { success } }"


def open_url(url):
    if sys.platform == "win32":
        os.startfile(url)
    else:
        xdg.spawn(["open" if sys.platform == "darwin" else "xdg-open", url])


def today():
    return date.today().isoformat()


def fold(text, limit=160):
    text = re.sub(r"[\s\x00-\x1f\x7f]+", " ", str(text or "")).strip()
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def stamp(text):
    try:
        return int(datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


def link(url):
    try:
        parts = urlsplit(str(url or ""))
        ok = parts.scheme == "https" and parts.hostname == "linear.app" and parts.port is None and not parts.username
    except ValueError:
        return ""
    return url if ok else ""


def filter_of(source):
    mine, ongoing = {"assignee": {"isMe": {"eq": True}}}, {"state": {"type": {"nin": ["completed", "canceled", "duplicate"]}}}
    if source == "due":
        return {**mine, **ongoing, "dueDate": {"lte": (date.today() + timedelta(days=7)).isoformat()}}
    if source == "created":
        return {"creator": {"isMe": {"eq": True}}, **ongoing}
    if source == "following":
        return {"subscribers": {"some": {"isMe": {"eq": True}}}, **ongoing}
    if source == "finished":
        return {**mine, "completedAt": {"gt": (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()}}
    if source.startswith("team:"):
        return {"team": {"id": {"eq": source[5:]}}, "state": {"type": {"nin": ["completed", "canceled", "duplicate", "backlog"]}}}
    return {**mine, **ongoing}


def place(source):
    pasted = VIEW.fullmatch(source)
    return f"view:{pasted[1]}" if pasted else source


def lasting(error):
    """A deleted team or view stays gone. Any other failure of one part, like a timeout at Linear, passes by itself."""
    more = error.get("extensions") or {}
    return bool(more.get("userError")) or str(more.get("type")).lower() in LASTING or "not found" in str(error.get("message")).lower()


def shape(n):
    key = n.get("identifier") if isinstance(n, dict) else None
    if not isinstance(key, str) or not KEY.fullmatch(key):
        return None
    state = n.get("state") or {}
    out = {"key": key, "title": fold(n.get("title")) or key, "status": fold(state.get("name"), 40), "kind": KINDS.get(state.get("type"), "todo")}
    if n.get("priority") in (1, 2, 3, 4):
        out["prio"] = 5 - int(n["priority"])
    if re.fullmatch(r"\d{4}-\d\d-\d\d", str(n.get("dueDate") or "")) and out["kind"] != "done":
        out["due"] = n["dueDate"]
    if isinstance(person := n.get("assignee"), dict):
        out.update({"me": True} if person.get("isMe") else {"who": fold(person.get("displayName"), 40)})
    return out


class LinearError(Exception):
    def __init__(self, kind, detail="", retry=0, gone=None):
        super().__init__(kind)
        self.kind, self.detail, self.retry, self.gone = kind, detail, retry, gone or {}


class Linear(Plugin):
    id = "linear"
    scope = "network"
    name = "linear.name"
    description = "linear.description"
    icon = "linear"
    opt_in = True
    on_demand = True
    interval = INTERVAL
    setup_help = "linear.token_help"
    settings = [
        field("token", "linear.token", kind="secret", required=True, help="linear.token_help"),
        field("notify", "linear.notify", kind="select", default="shown", help="linear.notify_help", choices=[
            ["shown", "linear.notify_shown"], ["always", "linear.notify_always"], ["off", "linear.notify_off"]]),
    ]
    widgets = [
        dict(type="linear.issues", may=MAY, needs=["token"], label="linear.issues_widget", icon="linear", w=6, h=4,
             keywords=["ticket", "task", "bug"], fields=[SOURCE]),
        dict(type="linear.cycle", may=MAY, needs=["token"], label="linear.cycle_widget", icon="repeat", w=6, h=4,
             keywords=["sprint"], fields=[TEAM, field("mine", "linear.only_mine", kind="bool", default=False)]),
        dict(type="linear.inbox", may=["linear.open", "linear.read", "linear.read_all"], needs=["token"], label="linear.inbox_widget", icon="bell", w=6, h=4,
             keywords=["notifications"], fields=[field("unread", "linear.only_unread", kind="bool", default=False)]),
    ]
    stream_deck_support = {"linear.issues": "simple", "linear.cycle": "simple", "linear.inbox": "simple"}
    presets = [
        preset("linear.count_open", "linear", "value", label="linear.count_open", icon="linear", text="{linear.open}"),
        preset("linear.count_doing", "play", "value", label="linear.count_doing", icon="play", text="{linear.doing}"),
        preset("linear.count_late", "alert", "value", label="linear.count_late", icon="alert", text="{linear.late}"),
        preset("linear.count_unread", "bell", "value", label="linear.count_unread", icon="bell", text="{linear.unread}"),
        preset("linear.working_on", "target", "value", w=4, label="linear.working_on", icon="target", text="{linear.current} {linear.current_title}"),
        button("linear.open_current", "external", "linear.open", page="issue", issue="current"),
        button("linear.move_current", "check", "linear.move", issue="current"),
        button("linear.read_all", "check", "linear.read_all"),
    ]

    async def start(self):
        self._reset()
        self._publish()

    async def configure(self):
        self._reset()
        self._publish()

    def _reset(self):
        self.view, self.lists, self.cycles, self.inbox = dict(BLANK), {}, {}, []
        self.me, self.space, self.team, self.info_at = None, "", "", 0
        self.due = self.hold = self.failures = 0
        self.problem = None if self._token() else "setup"
        self.targets = None
        self.links, self.notes, self.gone, self.seen = {}, {}, {}, None

    def _token(self):
        return "".join(str(self.config.get("token") or "").split())

    def wanted(self):
        return self.config.get("notify", "shown") == "always"

    def status(self):
        if not self.problem:
            return None
        text = self.t(PROBLEMS[self.problem])
        return ("error", text, "token") if self.problem == "auth" else text

    def _publish(self):
        self.publish(dict(self.view))
        self.publish(self.lists, part="lists")
        self.publish(self.cycles, part="cycles")
        self.publish(self.inbox, part="inbox")

    async def _call(self, query, variables=None):
        token = self._token()
        if not TOKEN.fullmatch(token):
            raise LinearError("auth" if token else "setup")
        try:
            async with self.http.post(API, json={"query": query, "variables": variables or {}}, headers={"Authorization": token}, allow_redirects=False) as r:
                data = await read_capped(r, MAX_BODY)
                status, retry = r.status, r.headers.get("Retry-After") or ""
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            raise LinearError("off") from None
        try:
            found = await asyncio.to_thread(json.loads, data) if len(data) > BIG else json.loads(data)
        except ValueError:
            found = None
        found = found if isinstance(found, dict) else {}
        errors = [e for e in found.get("errors") or [] if isinstance(e, dict)]
        codes = {(e.get("extensions") or {}).get("code") for e in errors}
        if status == 401 or "AUTHENTICATION_ERROR" in codes:
            raise LinearError("auth")
        if status == 429 or "RATELIMITED" in codes:
            raise LinearError("rate", retry=min(int(retry), 3600) if retry.isdigit() else 0)
        gone = {str(e["path"][0]): lasting(e) for e in errors if e.get("path")}
        if isinstance(found.get("data"), dict):
            return found["data"], gone
        said = (errors[0].get("extensions") or {}).get("userPresentableMessage") or errors[0].get("message") if errors else ""
        raise LinearError("rights" if status == 403 or "FORBIDDEN" in codes else "server", fold(said), gone=gone)

    def _targets(self):
        lists = dict.fromkeys(str(w.get("source") or "mine")[:300] for w in self.deck_widgets("issues"))
        cycles = dict.fromkeys(str(w.get("team") or "")[:80] for w in self.deck_widgets("cycle"))
        return tuple(s for s in lists if s != "mine")[:MAX_LISTS], tuple(cycles)[:MAX_CYCLES]

    async def poll(self):
        if not self._token() or self.problem == "auth":
            return None
        now, targets = time.monotonic(), self._targets()
        # poll() also runs after every button press: one read per interval is enough, unless a tile asks for something new
        if now < self.hold or (now < self.due and targets == self.targets):
            return None
        self.due, self.targets = now + INTERVAL - 5, targets
        try:
            await self._read(now, *targets)
            self.problem, self.failures = None, 0
        except (LinearError, AttributeError, TypeError, KeyError) as e:
            e = e if isinstance(e, LinearError) else LinearError("server")
            self.problem = e.kind
            self.hold = now + max(e.retry, BACKOFF[min(self.failures, len(BACKOFF) - 1)])
            self.failures += 1
            if e.kind == "auth":
                self.view, self.lists, self.cycles, self.inbox = dict(BLANK), {}, {}, []
        self._publish()
        return None

    async def _who(self):
        data, _ = await self._call(WHO)
        viewer = data.get("viewer") or {}
        self.me, self.space = viewer.get("id"), str((data.get("organization") or {}).get("urlKey") or "")
        self.space = self.space if re.fullmatch(r"[A-Za-z0-9_-]{1,80}", self.space) else ""
        teams = [t for t in (viewer.get("teams") or {}).get("nodes") or [] if isinstance(t, dict)]
        self.team = next((str(t["id"]) for t in teams if t.get("activeCycle")), "")
        self.info_at = time.monotonic()

    async def _read(self, now, lists, cycles):
        if self.me is None or now - self.info_at > SLOW:
            await self._who()
        self.gone = {k: gone for k, gone in self.gone.items() if gone[0] > now}
        asked = {"s%d" % i: s for i, s in enumerate(lists)} | {"c%d" % i: c for i, c in enumerate(cycles)}
        for _ in range(4):
            live = {a: v for a, v in asked.items() if (a[0], v) not in self.gone and REF.fullmatch(self._ref(a, v))}
            query, variables = self._query(live)
            try:
                data, lost = await self._call(query, variables)
            except LinearError as e:
                # Linear fails the whole answer when one team or view was deleted: leave that one out and ask again
                lost = e.gone
                if not lost.keys() & live.keys():
                    raise
                data = None
            for a in lost.keys() & live.keys():
                self.gone[(a[0], live[a])] = (now + (SLOW if lost[a] else 2 * INTERVAL), lost[a])
            if data:
                break
        else:
            raise LinearError("server")
        for a in live:
            if a[0] == "c":
                await self._whole(data.get(a), variables[a])
        self.links = {}
        rows, more = self._issues(data.get("mine"))
        found = {"mine": self._shown(rows, more)}
        for a, source in asked.items():
            part = data.get(a) if a in live else None
            if a[0] == "s":
                if not isinstance(part, dict):
                    if not self._failing(a, source):
                        found[source] = {"error": "missing"}
                    elif source in self.lists:
                        found[source] = self.lists[source]
                    continue
                issues, more_here = self._issues(part.get("issues") if place(source).startswith("view:") else part)
                found[source] = self._shown(issues, more_here)
        self.lists = found
        self.cycles = {team: self.cycles.get(team) if self._failing(a, team) else self._cycle(data.get(a) if a in live else None, team)
                       for a, team in asked.items() if a[0] == "c" and (team in self.cycles or not self._failing(a, team))}
        unread_more = self._notifications(data.get("inbox") or {})
        doing, day = [i for i in rows if i["kind"] == "doing"], today()
        self.view = {
            "connected": True, "open": len(rows), "more": more, "doing": len(doing), "late": found["mine"]["late"],
            "today": sum(i.get("due") == day for i in rows), "high": sum(i.get("prio", 0) >= 3 for i in rows),
            "current": doing[0]["key"] if doing else "", "current_title": doing[0]["title"] if doing else "",
            "unread": sum(n["unread"] for n in self.inbox), "unread_more": unread_more,
        }

    def _failing(self, a, value):
        """True while Linear fails on that part alone. Its tile keeps what it showed, since nothing says the team or view was deleted."""
        return not self.gone.get((a[0], value), (0, True))[1]

    async def _whole(self, team, ref):
        """The count of a cycle needs all its issues, and Linear sends them in pages."""
        page = ((team or {}).get("activeCycle") or {}).get("issues") or {}
        for _ in range(MORE_PAGES):
            info = page.get("pageInfo") or {}
            if not info.get("hasNextPage") or not info.get("endCursor"):
                return
            data, _ = await self._call(REST, {"id": ref, "after": info["endCursor"]})
            rest = ((data.get("team") or {}).get("activeCycle") or {}).get("issues") or {}
            page.update(nodes=[*(page.get("nodes") or []), *(rest.get("nodes") or [])], pageInfo=rest.get("pageInfo"))

    @staticmethod
    def _shown(issues, more):
        return {"issues": issues[:ROWS], "count": len(issues), "late": sum(i.get("due", "9") < today() for i in issues), "more": more}

    def _ref(self, alias, value):
        if alias[0] == "c":
            return value or self.team
        value = place(value)
        return value[5:] if value.startswith(("team:", "view:")) else "built-in" if value in SOURCE_ICONS else ""

    def _query(self, asked):
        parts, kinds = [f"mine: issues(first: {FETCH}, filter: $mine, orderBy: updatedAt) {{ {PAGE} }}", INBOX], ["$mine: IssueFilter"]
        variables = {"mine": filter_of("mine")}
        for a, value in asked.items():
            if a[0] == "c":
                parts.append(f"{a}: team(id: ${a}) {{ displayName activeCycle {{ number name startsAt endsAt issues(first: {FETCH_CYCLE}) {{ {PAGE} }} }} }}")
            elif place(value).startswith("view:"):
                parts.append(f"{a}: customView(id: ${a}) {{ issues(first: {FETCH_LIST}) {{ {PAGE} }} }}")
            else:
                parts.append(f"{a}: issues(first: {FETCH_LIST}, filter: ${a}, orderBy: updatedAt) {{ {PAGE} }}")
                kinds.append(f"${a}: IssueFilter")
                variables[a] = filter_of(value)
                continue
            kinds.append(f"${a}: String!")
            variables[a] = self._ref(a, value)
        return f"query({', '.join(kinds)}) {{ {' '.join(parts)} }}{FRAGMENT}", variables

    def _issues(self, page, drop=()):
        page, out = page if isinstance(page, dict) else {}, []
        for n in page.get("nodes") or []:
            issue = shape(n)
            if issue and (n.get("state") or {}).get("type") not in drop:
                self.links[issue["key"]] = link(n.get("url"))
                out.append(issue)
        out.sort(key=lambda i: (ORDER[i["kind"]], -i.get("prio", 0)))
        return out, bool((page.get("pageInfo") or {}).get("hasNextPage"))

    def _cycle(self, team, wanted):
        if not isinstance(team, dict):
            return {"error": "missing" if wanted else "none"}
        cycle, name = team.get("activeCycle"), fold(team.get("displayName"), 80)
        if not isinstance(cycle, dict):
            return {"error": "none", "team": name}
        issues, more = self._issues(cycle.get("issues"), drop=("canceled", "duplicate", "triage"))
        issues.sort(key=lambda i: (ORDER[i["kind"]], not i.get("me"), -i.get("prio", 0)))
        return {"name": fold(cycle.get("name"), 80), "number": int(cycle.get("number") or 0), "team": name, "start": stamp(cycle.get("startsAt")), "end": stamp(cycle.get("endsAt")),
                **{k: sum(i["kind"] == k for i in issues) for k in ORDER}, "count": len(issues), "more": more, "issues": issues[:ROWS]}

    def _notifications(self, page):
        now, groups, fresh = time.time(), {}, []
        for n in page.get("nodes") or []:
            if not isinstance(n, dict) or not REF.fullmatch(str(n.get("id") or "")) or (stamp(n.get("snoozedUntilAt")) or 0) > now:
                continue
            about = next((n[k] for k in ("issue", "project", "initiative") if isinstance(n.get(k), dict)), {})
            unread, cat = not n.get("readAt"), str(n.get("category") or "")[:40]
            group = groups.setdefault(about.get("identifier") or about.get("url") or n["id"], {
                "id": n["id"], "key": fold(about.get("identifier"), 24), "title": fold(about.get("title") or about.get("name")), "cat": cat,
                "who": fold((n.get("actor") or {}).get("displayName"), 40), "at": stamp(n.get("createdAt")), "n": 0, "unread": False})
            note = self.notes.setdefault(group["id"], {"ids": [], "url": ""}) if group["n"] else {"ids": [], "url": link(about.get("url"))}
            self.notes[group["id"]] = note
            group["n"] += 1
            if unread:
                group["unread"] = True
                note["ids"].append(n["id"])
                if cat in TOLD and "unassign" not in str(n.get("type")).lower():
                    fresh.append((n["id"], group))
        self.inbox = list(groups.values())[:ROWS]
        self.notes = {g["id"]: self.notes[g["id"]] for g in self.inbox}
        self._announce(fresh)
        return bool((page.get("pageInfo") or {}).get("hasNextPage")) and bool(self.inbox) and all(g["unread"] for g in self.inbox)

    def _announce(self, told):
        first, seen = self.seen is None, self.seen or {}
        fresh = list({g["id"]: g for i, g in told if i not in seen}.values())
        self.seen = dict.fromkeys(list({**seen, **dict.fromkeys(i for i, _ in told)})[-SEEN:])
        if first or not fresh or self.config.get("notify", "shown") == "off":
            return
        if len(fresh) == 1:
            g = fresh[0]
            self.notify(self.t(TOLD.get(g["cat"], "linear.told_assignments")), " ".join(filter(None, (g["key"], g["title"]))), kind="attention",
                        actions=[{"do": "linear.open", "page": "note", "note": g["id"]}])
        else:
            self.notify(self.t("linear.told_many", n=len(fresh)), ", ".join(g["title"] for g in fresh[:3]), kind="attention")

    def _key(self, issue):
        text = str(issue or "current").strip()
        if text == "current":
            if not self.view["current"]:
                raise ValueError(self.t("linear.no_current"))
            return self.view["current"]
        found = KEY.search(text.upper())
        if not found:
            raise ValueError(self.t("linear.pick_an_issue"))
        return found[0]

    async def _ask(self, query, variables=None):
        try:
            return (await self._call(query, variables))[0]
        except LinearError as e:
            raise ValueError(e.detail or self.t(PROBLEMS[e.kind])) from None

    async def _update(self, key, **values):
        await self._ask(UPDATE, {"id": key, "input": values})
        self.due = 0
        self.refresh()

    async def _states(self, key):
        issue = (await self._ask(STATES, {"id": key})).get("issue") or {}
        states = [s for s in ((issue.get("team") or {}).get("states") or {}).get("nodes") or [] if isinstance(s, dict) and s.get("type") != "duplicate"]
        order = ("triage", "backlog", "unstarted", "started", "completed", "canceled")
        states.sort(key=lambda s: (order.index(s["type"]) if s.get("type") in order else 9, s.get("position") or 0))
        return [{"id": s["id"], "name": fold(s.get("name"), 80), "kind": KINDS.get(s.get("type"), "todo")} for s in states]

    @action("move", "linear.move", icon="check", keywords=["status"], fields=[
        ISSUE, field("status", "linear.move_to", kind="remote", url="/p/linear/states?issue={issue}", custom=True, required=True, help="linear.move_to_help")])
    async def move(self, issue="current", status=""):
        key, wanted = self._key(issue), str(status or "").strip().casefold()
        if not wanted:
            raise ValueError(self.t("linear.pick_a_status"))
        states = await self._states(key)
        found = next((s for s in states if s["name"].casefold() == wanted), None)
        if not found:
            raise ValueError(self.t("linear.no_such_state", issue=key, states=", ".join(s["name"] for s in states) or "–"))
        await self._update(key, stateId=found["id"])

    @action("priority", "linear.priority", icon="ranking", fields=[ISSUE, field("priority", "linear.priority_value", kind="select", default="2", choices=PRIORITIES)])
    async def priority(self, issue="current", priority="2"):
        if str(priority) not in {"0", "1", "2", "3", "4"}:
            raise ValueError(self.t("linear.priority"))
        await self._update(self._key(issue), priority=int(priority))

    @action("assign", "linear.assign", icon="user-follow", fields=[ISSUE])
    async def assign(self, issue="current"):
        key = self._key(issue)
        if self.me is None:
            try:
                await self._who()
            except LinearError as e:
                raise ValueError(self.t(PROBLEMS[e.kind])) from None
        await self._update(key, assigneeId=self.me)

    @action("open", "linear.open", icon="external", fields=[
        field("page", "linear.page", kind="select", default="issue", choices=[
            ["issue", "linear.issue"], ["mine", "linear.source_mine"], ["inbox", "linear.inbox_widget"]]),
        {**ISSUE, "when": "page=issue"}, field("note", "linear.inbox_widget", kind="hidden")])
    async def open(self, page="issue", issue="current", note=""):
        base = "https://linear.app/" + self.space
        if page == "note":
            url = (self.notes.get(str(note)) or {}).get("url") or base + "/inbox"
        elif page in ("mine", "inbox"):
            url = base + ("/my-issues" if page == "mine" else "/inbox")
        else:
            key = self._key(issue)
            url = self.links.get(key) or f"{base}/issue/{key}"
        await asyncio.to_thread(open_url, url)

    async def _mark(self, ids):
        ids = ids[:NOTES]
        if not ids:
            return
        names = "".join(f", $i{i}: String!" for i in range(len(ids)))
        body = " ".join(f"n{i}: notificationUpdate(id: $i{i}, input: {{ readAt: $at }}) {{ success }}" for i in range(len(ids)))
        await self._ask(f"mutation($at: DateTime!{names}) {{ {body} }}", {"at": datetime.now(timezone.utc).isoformat(), **{f"i{i}": n for i, n in enumerate(ids)}})
        self.due = 0
        self.refresh()

    @action("read", "linear.read", hidden=True, fields=[field("note", "linear.inbox_widget")])
    async def read(self, note=""):
        await self._mark((self.notes.get(str(note)) or {}).get("ids") or [])

    @action("read_all", "linear.read_all", icon="check")
    async def read_all(self):
        await self._mark([i for n in self.notes.values() for i in n["ids"]])

    def routes(self):
        return [("GET", "issues", self._issues_route), ("GET", "sources", self._sources_route), ("GET", "teams", self._teams_route),
                ("GET", "states", self._states_route)]

    async def _places(self, req):
        if req["role"] == "view":
            raise web.HTTPForbidden()
        if not self._token() or self.problem == "auth" or time.monotonic() < self.hold:
            return [], []
        try:
            data, _ = await self._call(PLACES)
        except LinearError:
            return [], []
        return tuple([n for n in (data.get(k) or {}).get("nodes") or [] if isinstance(n, dict) and REF.fullmatch(str(n.get("id") or ""))]
                     for k in ("teams", "customViews"))

    async def _issues_route(self, req):
        if req["role"] == "view":
            raise web.HTTPForbidden()
        rows = (self.lists.get("mine") or {}).get("issues") or []
        return web.json_response([{"value": "current", "label": self.t("linear.current_issue"), "icon": "target"}]
                                 + [{"value": i["key"], "label": f"{i['key']} {i['title']}"} for i in rows])

    async def _sources_route(self, req):
        teams, views = await self._places(req)
        out = [{"value": s, "label": self.t(f"linear.source_{s}"), "icon": icon} for s, icon in SOURCE_ICONS.items()]
        out += [{"value": f"team:{n['id']}", "label": fold(n.get("displayName"), 80), "group": self.t("linear.teams"), "icon": "group"} for n in teams]
        out += [{"value": f"view:{n['id']}", "label": fold(n.get("name"), 80), "group": self.t("linear.views"), "icon": "layers"}
                for n in views if n.get("modelName") == "Issue"]
        return web.json_response(out)

    async def _teams_route(self, req):
        teams, _ = await self._places(req)
        return web.json_response([{"value": "", "label": self.t("linear.my_team"), "icon": "user"}]
                                 + [{"value": n["id"], "label": fold(n.get("displayName"), 80), "icon": "group"} for n in teams if n.get("cyclesEnabled")])

    async def _states_route(self, req):
        if req["role"] == "view":
            raise web.HTTPForbidden()
        try:
            states = await self._states(self._key(req.query.get("issue")))
        except ValueError:
            return web.json_response([])
        return web.json_response([{"value": s["name"], "label": s["name"], "kind": s["kind"]} for s in states])

    def stream_deck(self, w, wide, high):
        state, kind = self.host.state, w.get("type")
        view = state.get("linear") or {}
        if not view.get("connected"):
            return keyart.away("linear")
        if kind == "linear.inbox":
            count = keyart.big(f"{view['unread']}{'+' if view['unread_more'] else ''}", icon="bell", do=[{"do": "linear.read_all"}] if view["unread"] else None)
            return {"faces": [count] + [{"t": "words", "text": n["title"] or n["who"], "top": n["key"], "off": not n["unread"],
                                         "do": [{"do": "linear.open", "page": "note", "note": n["id"]}]} for n in state.get("linear_inbox") or []][:31]}
        if kind == "linear.cycle":
            s = (state.get("linear_cycles") or {}).get(w.get("team") or "") or {}
            if not s.get("count"):
                return keyart.away("repeat")
            share = s["done"] / s["count"]
            head = keyart.big(f"{round(share * 100)} %", s["name"] or f"#{s['number']}", bar=share)
            if s["end"] and wide * high > 1:
                return {"faces": [head, keyart.big(str(max(0, -(-(s["end"] - int(time.time())) // 86400))), icon="calendar")] + self._faces(s["issues"])}
            return {"faces": [head] + self._faces(s["issues"])}
        s = (state.get("linear_lists") or {}).get(w.get("source") or "mine") or {}
        if not s or s.get("error"):
            return keyart.away("linear")
        return {"faces": [keyart.big(f"{s['count']}{'+' if s['more'] else ''}", icon="linear")] + self._faces(s["issues"])}

    @staticmethod
    def _faces(issues):
        day = today()
        return [{"t": "words", "text": i["title"], "top": i["key"], "fill": keyart.ALERT if i.get("due", "9") < day else None,
                 "do": [{"do": "linear.open", "page": "issue", "issue": i["key"]}]} for i in issues[:31]]

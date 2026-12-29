import asyncio
import base64
import ipaddress
import json
import math
import os
import re
import sys
import time
from datetime import date, datetime
from urllib.parse import quote, urlsplit

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.platform import xdg
from dashhub.api import Plugin, action, button, field, preset, read_capped

GATEWAY = "https://api.atlassian.com/ex/jira/"
INTERVAL = 120
TEAM = 300  # a whole sprint is the biggest answer and moves slowly: read again sooner only after a change made here
SLOW = 900  # names of boards and dates of sprints change far less often than issues
SEEN = 1000
BACKOFF = (120, 300, 600, 900)
MAX_BODY = 6_000_000
BIG = 200_000
FETCH, FETCH_SPRINT, ROWS = 100, 200, 40
MAX_PAGES = 5
MAX_LISTS, MAX_BOARDS = 6, 4
KEY = re.compile(r"[A-Z][A-Z0-9_]{0,30}-\d{1,10}")
BOARD = re.compile(r"(?:.*rapidView=|.*/boards/)?(\d{1,12})(?:\D.*)?")
CLOUD_ID = re.compile(r"[0-9a-fA-F-]{36}")
PAGES = re.compile(r"/(?:secure|browse|projects|issues|login\.jsp|plugins)(?:/.*|$)")
KINDS = {"new": "todo", "undefined": "todo", "indeterminate": "doing", "done": "done"}
ORDER = {"doing": 0, "todo": 1, "done": 2}
# shortcut: only the priorities Jira ships with (ids 1 to 5) get a level, read the priority list if custom ones need theirs
LEVELS = {"1": 4, "2": 3, "3": 2, "4": 1, "5": 1}
FINISHED = {"done", "fixed", "resolved", "completed"}
MINE = "assignee = currentUser() AND statusCategory != Done"
SOURCES = {
    "mine": MINE + " ORDER BY priority DESC, updated DESC",
    "due": MINE + " AND duedate <= 7d ORDER BY duedate ASC",
    "reported": "reporter = currentUser() AND statusCategory != Done ORDER BY updated DESC",
    "watching": "watcher = currentUser() AND statusCategory != Done ORDER BY updated DESC",
    "finished": "assignee = currentUser() AND statusCategory = Done AND updated >= -7d ORDER BY updated DESC",
}
SOURCE_ICONS = {"mine": "user", "due": "calendar", "reported": "edit", "watching": "eye", "finished": "check"}
BLANK = {"connected": False, "open": 0, "more": False, "doing": 0, "late": 0, "today": 0, "high": 0, "current": "", "current_title": ""}
PROBLEMS = {"setup": "jira.status_setup", "address": "jira.status_address", "email": "jira.status_email", "auth": "jira.status_auth",
            "rights": "jira.status_rights", "captcha": "jira.status_captcha", "cert": "jira.status_cert", "redirect": "jira.status_redirect",
            "missing": "jira.status_missing", "rate": "jira.status_rate", "server": "jira.status_server", "off": "jira.status_offline"}
ISSUE = field("issue", "jira.issue", kind="remote", url="/p/jira/issues", custom=True, default="current", help="jira.issue_help")
SOURCE = field("source", "jira.source", kind="remote", url="/p/jira/sources", custom=True, default="mine", help="jira.source_help")
BOARD_FIELD = field("board", "jira.board", kind="remote", url="/p/jira/boards?q={query}", min_chars=0, custom=True, help="jira.board_help")
MAY = ["jira.move", "jira.assign", "jira.open"]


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
        return int(datetime.fromisoformat(str(text)).timestamp())
    except ValueError:
        return None


def site_url(text, cloud):
    text = str(text or "").strip()
    if cloud:
        host = text.partition("://")[2] if "://" in text else text
        host = host.split("/")[0].lower()
        if re.fullmatch(r"[a-z0-9][a-z0-9-]*", host):
            host += ".atlassian.net"
        return f"https://{host}" if re.fullmatch(r"[a-z0-9][a-z0-9-]*(\.[a-z0-9-]+)+", host) else ""
    try:
        parts = urlsplit(text if "://" in text else "https://" + text)
        port = f":{parts.port}" if parts.port else ""
    except ValueError:
        return ""
    host = parts.hostname
    if parts.scheme not in ("http", "https") or not host or parts.username or parts.password or not re.fullmatch(r"[A-Za-z0-9.:_-]+", host):
        return ""
    if parts.scheme == "http":
        try:
            ip = ipaddress.ip_address(host)
            if not (ip.is_private or ip.is_loopback or ip.is_link_local):
                return ""
        except ValueError:
            if "." in host and not host.endswith((".local", ".lan", ".internal", ".home.arpa")):
                return ""
    return f"{parts.scheme}://{f'[{host}]' if ':' in host else host}{port}{PAGES.sub('', parts.path).rstrip('/')}"


def shape(n):
    f = n.get("fields") if isinstance(n, dict) else None
    key = n.get("key") if isinstance(f, dict) else None
    if not isinstance(key, str) or not KEY.fullmatch(key):
        return None
    status = f.get("status") or {}
    out = {"key": key, "title": fold(f.get("summary")) or key, "status": fold(status.get("name"), 40),
           "kind": KINDS.get((status.get("statusCategory") or {}).get("key"), "todo")}
    if level := LEVELS.get(str((f.get("priority") or {}).get("id"))):
        out["prio"] = level
    if re.fullmatch(r"\d{4}-\d\d-\d\d", str(f.get("duedate") or "")) and out["kind"] != "done":
        out["due"] = f["duedate"]
    return out


class JiraError(Exception):
    def __init__(self, kind, detail="", retry=0):
        super().__init__(kind)
        self.kind, self.detail, self.retry = kind, detail, retry


class Jira(Plugin):
    id = "jira"
    keywords = ["Atlassian"]
    scope = "network"
    name = "jira.name"
    description = "jira.description"
    icon = "jira"
    opt_in = True
    on_demand = True
    interval = INTERVAL
    setup_help = "jira.token_help"
    settings = [
        field("hosting", "jira.hosting", kind="select", default="cloud", choices=[["cloud", "jira.hosting_cloud"], ["server", "jira.hosting_server"]]),
        field("site", "jira.site", required=True, placeholder="mycompany.atlassian.net", help="jira.site_help"),
        field("email", "jira.email", when="hosting=cloud", help="jira.email_help"),
        field("token", "jira.token", kind="secret", required=True, help="jira.token_help"),
        field("insecure", "jira.self_signed", kind="bool", default=False, when="hosting=server", help="jira.self_signed_help"),
        field("notify", "jira.notify", kind="select", default="shown", help="jira.notify_help", choices=[
            ["shown", "jira.notify_shown"], ["always", "jira.notify_always"], ["off", "jira.notify_off"]]),
    ]
    widgets = [
        dict(type="jira.issues", may=MAY, needs=["site", "token"], label="jira.issues_widget", icon="jira", w=6, h=4,
             keywords=["ticket", "task", "bug"], fields=[SOURCE]),
        dict(type="jira.sprint", may=MAY, needs=["site", "token"], label="jira.sprint_widget", icon="flag", w=6, h=4,
             keywords=["scrum", "kanban", "board"], fields=[
                 {**BOARD_FIELD, "required": True}, field("mine", "jira.only_mine", kind="bool", default=False)]),
    ]
    stream_deck_support = {"jira.issues": "simple", "jira.sprint": "simple"}
    presets = [
        preset("jira.count_open", "jira", "value", label="jira.count_open", icon="jira", text="{jira.open}"),
        preset("jira.count_doing", "play", "value", label="jira.count_doing", icon="play", text="{jira.doing}"),
        preset("jira.count_late", "alert", "value", label="jira.count_late", icon="alert", text="{jira.late}"),
        preset("jira.working_on", "target", "value", w=4, label="jira.working_on", icon="target", text="{jira.current} {jira.current_title}"),
        button("jira.open_current", "external", "jira.open", page="issue", issue="current"),
        button("jira.move_current", "check", "jira.move", issue="current"),
    ]

    async def start(self):
        self._reset()
        self._publish()

    async def configure(self):
        self._reset()
        self._publish()

    def _reset(self):
        self.view, self.lists, self.sprints = dict(BLANK), {}, {}
        self.me = self.api = None
        self.me_at = self.due = self.hold = self.failures = 0
        self.problem = self._missing()
        self.targets = None
        self.boards, self.ids, self.changed, self.sprints_at = {}, {}, {}, {}
        self.seen, self.read_at = None, 0

    def _cloud(self):
        return self.config.get("hosting", "cloud") != "server"

    def _site(self):
        return site_url(self.config.get("site"), self._cloud())

    def _missing(self):
        if not str(self.config.get("site") or "").strip() or not str(self.config.get("token") or "").strip():
            return "setup"
        if not self._site():
            return "address"
        if self._cloud() and "@" not in str(self.config.get("email") or ""):
            return "email"
        return None

    def missing_settings(self):
        return super().missing_settings() + (["email"] if self._cloud() and not self.config.get("email") else [])

    def wanted(self):
        return self.config.get("notify", "shown") == "always"

    def status(self):
        if not self.problem:
            return None
        text = self.t(PROBLEMS[self.problem])
        return text if self.problem in ("setup", "rate", "off") else ("error", text, {"address": "site", "email": "email", "auth": "token", "cert": "insecure"}.get(self.problem))

    def _publish(self):
        self.publish(dict(self.view))
        self.publish(self.lists, part="lists")
        self.publish(self.sprints, part="sprints")

    async def _call(self, method, path, body=None, base=None, signed=True):
        token, headers = str(self.config.get("token") or "").strip(), {"Accept": "application/json"}
        if signed and self._cloud():
            pair = f"{str(self.config.get('email') or '').strip()}:{token}"
            headers["Authorization"] = "Basic " + base64.b64encode(pair.encode()).decode()
        elif signed:
            headers["Authorization"] = "Bearer " + "".join(token.split())
        try:
            # never follow a redirect: it could carry the token to another server
            async with self.http.request(method, (base or self.api or self._site()) + path, json=body, headers=headers, allow_redirects=False,
                                         ssl=not (self.config.get("insecure") and not self._cloud())) as r:
                data = await read_capped(r, MAX_BODY)
                status, reason, retry = r.status, r.headers.get("X-Seraph-LoginReason") or "", r.headers.get("Retry-After") or ""
        except aiohttp.ClientConnectorCertificateError:
            raise JiraError("cert") from None
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            raise JiraError("off") from None
        if "AUTHENTICATION_DENIED" in reason:
            raise JiraError("captcha")
        # Jira answers an expired token like a visitor who isn't signed in: only this header tells them apart
        if status == 401 or "AUTHENTICATED_FAILED" in reason:
            raise JiraError("auth")
        if status == 429:
            raise JiraError("rate", retry=min(int(retry), 3600) if retry.isdigit() else 0)
        if 300 <= status < 400:
            raise JiraError("redirect")
        if len(data) > MAX_BODY or status >= 500:
            raise JiraError("server")
        try:
            found = await asyncio.to_thread(json.loads, data) if len(data) > BIG else json.loads(data) if data.strip() else {}
        except ValueError:
            raise JiraError("missing" if status == 404 else "server") from None
        if status >= 400:
            said = [*(found.get("errorMessages") or []), *(found.get("errors") or {}).values()] if isinstance(found, dict) else []
            raise JiraError({403: "rights", 404: "missing"}.get(status, "bad"), fold(" ".join(map(str, said))))
        return found

    def _rest(self, path):
        return ("/rest/api/3" if self._cloud() else "/rest/api/2") + path

    async def _sign_in(self):
        self.api = self._site()
        try:
            me = await self._call("GET", self._rest("/myself"))
        except JiraError as e:
            if e.kind != "auth" or not self._cloud():
                raise
            # a token made "with scopes" is refused by the site and only works through Atlassian's gateway
            try:
                cloud_id = str((await self._call("GET", "/_edge/tenant_info", signed=False)).get("cloudId") or "")
                if not CLOUD_ID.fullmatch(cloud_id):
                    raise JiraError("auth")
                me = await self._call("GET", self._rest("/myself"), base=GATEWAY + cloud_id)
            except (JiraError, AttributeError):
                raise JiraError("auth") from None
            self.api = GATEWAY + cloud_id
        name = me.get("accountId" if self._cloud() else "name") if isinstance(me, dict) else None
        if not name:
            raise JiraError("auth")
        self.me, self.me_at = str(name), time.monotonic()

    async def _search(self, jql, limit, who=False, pages=1):
        body = {"jql": jql, "maxResults": limit, "fields": ["summary", "status", "priority", "duedate", "updated"] + (["assignee"] if who else [])}
        if self._cloud():
            now = time.monotonic()
            self.changed = {i: at for i, at in self.changed.items() if now - at < 300}
            # Jira Cloud's search lags behind a change: naming the issues just changed makes it answer with their new state
            if self.changed:
                body["reconcileIssues"] = list(self.changed)[-50:]
        path = self._rest("/search/jql" if self._cloud() else "/search")
        return await self._pages(lambda at: self._call("POST", path, {**body, **at}), limit, who, pages)

    async def _pages(self, read, limit, who, pages):
        """Jira may send fewer issues than asked: the next ones are read while `pages` allows it."""
        out, at = {}, {}
        for _ in range(pages):
            found = await read(at)
            part, more = self._issues(found, limit, who)
            out.update((i["key"], (i, updated)) for i, updated in part)
            if not more:
                break
            at = {"nextPageToken": found["nextPageToken"]} if found.get("nextPageToken") else {"startAt": at.get("startAt", 0) + len(found["issues"])}
        return list(out.values()), more

    def _issues(self, found, limit, who):
        found = found if isinstance(found, dict) else {}
        out, raw = [], [n for n in (found.get("issues") or [])[:limit] if isinstance(n, dict)]
        for n in raw:
            issue = shape(n)
            if not issue:
                continue
            if who and isinstance(person := (n["fields"].get("assignee")), dict):
                if person.get("accountId" if self._cloud() else "name") == self.me:
                    issue["me"] = True
                else:
                    issue["who"] = fold(person.get("displayName"), 40)
            elif not who:
                issue["me"] = True
            if str(n.get("id") or "").isdigit():
                self.ids[issue["key"]] = int(n["id"])
            out.append((issue, stamp(n["fields"].get("updated")) or 0))
        total = found.get("total")
        more = bool(raw) and total > int(found.get("startAt") or 0) + len(raw) if isinstance(total, int) else bool(found.get("nextPageToken")) and found.get("isLast") is not True
        return out, more

    def _targets(self):
        lists = dict.fromkeys(str(w.get("source") or "mine")[:1000] for w in self.deck_widgets("issues"))
        boards = dict.fromkeys(str(w.get("board") or "")[:300] for w in self.deck_widgets("sprint"))
        return tuple(s for s in lists if s != "mine")[:MAX_LISTS], tuple(b for b in boards if b)[:MAX_BOARDS]

    async def poll(self):
        if self._missing() or self.problem in ("auth", "captcha"):
            return None
        now, targets = time.monotonic(), self._targets()
        # poll() also runs after every button press: one read per interval is enough, unless a tile asks for something new
        if now < self.hold or (now < self.due and targets == self.targets):
            return None
        self.due, self.targets = now + INTERVAL - 5, targets
        try:
            await self._read(now, *targets)
            self.problem, self.failures = None, 0
        except (JiraError, AttributeError, TypeError, KeyError) as e:
            e = e if isinstance(e, JiraError) else JiraError("server")
            self.problem = "server" if e.kind == "bad" else e.kind
            if e.kind in ("auth", "captcha"):
                self.view, self.lists, self.sprints = dict(BLANK), {}, {}
            else:
                self.hold = now + max(e.retry, BACKOFF[min(self.failures, len(BACKOFF) - 1)])
                self.failures += 1
        self._publish()
        return None

    async def _read(self, now, lists, boards):
        if self.me is None or now - self.me_at > 3600:
            await self._sign_in()
        started = time.time()
        self.ids = dict(list(self.ids.items())[-SEEN:])
        mine, more = await self._search(SOURCES["mine"], FETCH)
        rows = sorted((i for i, _ in mine), key=lambda i: (ORDER[i["kind"]], -i.get("prio", 0)))
        found = {"mine": self._shown(rows, more)}
        for source in lists:
            found[source] = await self._part(self._list(source))
        sprints = {}
        for board in boards:
            if self.changed or board not in self.sprints or now - self.sprints_at.get(board, -math.inf) > TEAM - 5:
                sprints[board] = await self._part(self._sprint(board, now))
                self.sprints_at[board] = now
            else:
                sprints[board] = self.sprints[board]
        doing, day = [i for i in rows if i["kind"] == "doing"], today()
        self.lists, self.sprints = found, sprints
        self.view = {
            "connected": True, "open": len(rows), "more": more, "doing": len(doing), "late": found["mine"]["late"],
            "today": sum(i.get("due") == day for i in rows), "high": sum(i.get("prio", 0) >= 3 for i in rows),
            "current": doing[0]["key"] if doing else "", "current_title": doing[0]["title"] if doing else "",
        }
        self._announce(mine, started)

    async def _part(self, read):
        try:
            return await read
        except JiraError as e:
            if e.kind not in ("bad", "missing", "rights", "auth"):
                raise
            return {"error": "rights" if e.kind == "auth" else e.kind, "detail": e.detail}

    @staticmethod
    def _jql(source):
        if source.startswith("filter:"):
            return f"filter = {source[7:]}" if source[7:].isdigit() else ""
        return SOURCES.get(source, source)

    async def _list(self, source):
        found, more = await self._search(self._jql(source), FETCH, who=source not in ("due", "finished"))
        return self._shown([i for i, _ in found], more)

    @staticmethod
    def _shown(issues, more):
        return {"issues": issues[:ROWS], "count": len(issues), "late": sum(i.get("due", "9") < today() for i in issues), "more": more}

    async def _sprint(self, board, now):
        number = BOARD.fullmatch(board)
        if not number:
            raise JiraError("missing")
        number = number[1]
        known = self.boards.get(number)
        if not known or now - known["at"] > SLOW or (known["end"] and time.time() > known["end"]):
            info = await self._call("GET", f"/rest/agile/1.0/board/{number}")
            known = {"at": now, "name": fold(info.get("name"), 80), "sprint": None, "end": None, "goal": "", "start": None, "title": ""}
            if info.get("type") != "kanban":
                try:
                    active = (await self._call("GET", f"/rest/agile/1.0/board/{number}/sprint?state=active&maxResults=5")).get("values") or []
                except JiraError as e:
                    # a team-managed board without sprints answers 400 here
                    if e.kind != "bad":
                        raise
                    active = []
                if active and str(active[0].get("id")).isdigit():
                    s = active[0]
                    known.update(sprint=int(s["id"]), title=fold(s.get("name"), 80), goal=fold(s.get("goal"), 200), start=stamp(s.get("startDate")), end=stamp(s.get("endDate")))
            self.boards = {**{k: v for k, v in self.boards.items() if k != number}, number: known}
            self.boards = dict(list(self.boards.items())[-MAX_BOARDS * 2:])
        if known["sprint"]:
            found, more = await self._search(f"sprint = {known['sprint']} ORDER BY key", FETCH_SPRINT, who=True, pages=MAX_PAGES)
        else:
            path = (f"/rest/software/1.0/board/{number}/issue" if self._cloud() else f"/rest/agile/1.0/board/{number}/issue")
            path += f"?maxResults={FETCH_SPRINT}&fields=summary,status,priority,duedate,updated,assignee&jql=" + quote("statusCategory != Done OR updated >= -14d", safe="")
            found, more = await self._pages(lambda at: self._call("GET", path + "".join(f"&{k}={quote(str(v), safe='')}" for k, v in at.items())), FETCH_SPRINT, True, MAX_PAGES)
        issues = sorted((i for i, _ in found), key=lambda i: (ORDER[i["kind"]], not i.get("me"), -i.get("prio", 0)))
        counts = {k: sum(i["kind"] == k for i in issues) for k in ORDER}
        return {"name": known["title"] or known["name"], "board": known["name"], "goal": known["goal"], "start": known["start"], "end": known["end"],
                "sprint": bool(known["sprint"]), **counts, "count": len(issues), "more": more, "issues": issues[:ROWS]}

    def _announce(self, mine, started):
        keys = [i["key"] for i, _ in mine]
        if self.seen is None:
            self.seen = dict.fromkeys(keys)
        # an assignment touches the issue: one that only climbed into the first hundred was not updated just now
        fresh = [i for i, updated in mine if i["key"] not in self.seen and updated >= self.read_at - 900]
        self.read_at = started
        self.seen = dict.fromkeys(list({**self.seen, **dict.fromkeys(keys)})[-SEEN:])
        if not fresh or self.config.get("notify", "shown") == "off":
            return
        if len(fresh) == 1:
            self.notify(self.t("jira.assigned_one"), f"{fresh[0]['key']} {fresh[0]['title']}", kind="attention",
                        actions=[{"do": "jira.open", "page": "issue", "issue": fresh[0]["key"]}])
        else:
            self.notify(self.t("jira.assigned_many", n=len(fresh)), ", ".join(i["title"] for i in fresh[:3]), kind="attention")

    def _say(self, e):
        return ValueError(e.detail or self.t(PROBLEMS.get(e.kind, "jira.status_server")))

    def _key(self, issue):
        text = str(issue or "current").strip()
        if text == "current":
            if not self.view["current"]:
                raise ValueError(self.t("jira.no_current"))
            return self.view["current"]
        found = KEY.search(text.upper())
        if not found:
            raise ValueError(self.t("jira.pick_an_issue"))
        return found[0]

    async def _write(self, call, key):
        if self._missing():
            raise ValueError(self.t(PROBLEMS[self._missing()]))
        try:
            if self.me is None:
                await self._sign_in()
            await call()
        except (AttributeError, TypeError, KeyError):
            raise self._say(JiraError("server")) from None
        except JiraError as e:
            raise self._say(e) from None
        if key in self.ids:
            self.changed[self.ids[key]] = time.monotonic()
        self.due = 0
        self.refresh()

    async def _moves(self, key):
        found = (await self._call("GET", self._rest(f"/issue/{key}/transitions?expand=transitions.fields"))).get("transitions") or []
        moves, names = [], [(m.get("to") or {}).get("name") for m in found if isinstance(m, dict)]
        for m in found[:30]:
            if not isinstance(m, dict) or not str(m.get("id") or "").isdigit():
                continue
            to = m.get("to") or {}
            asked = {k: f for k, f in (m.get("fields") or {}).items() if isinstance(f, dict) and f.get("required") and not f.get("hasDefaultValue")}
            fill = {}
            if set(asked) == {"resolution"}:
                allowed = [v for v in asked["resolution"].get("allowedValues") or [] if isinstance(v, dict) and v.get("id")]
                picked = next((v for v in allowed if str(v.get("name")).lower() in FINISHED), allowed[0] if len(allowed) == 1 else None)
                fill = {"resolution": {"id": str(picked["id"])}} if picked else {}
            moves.append({"id": str(m["id"]), "value": fold(m.get("name") if names.count(to.get("name")) > 1 else to.get("name") or m.get("name"), 80),
                          "name": fold(m.get("name"), 80), "kind": KINDS.get((to.get("statusCategory") or {}).get("key"), "todo"),
                          "fill": fill, "form": bool(asked) and not fill})
        return moves

    @action("move", "jira.move", icon="check", keywords=["status", "transition"], fields=[
        ISSUE, field("status", "jira.move_to", kind="remote", url="/p/jira/moves?issue={issue}", custom=True, required=True, help="jira.move_to_help")])
    async def move(self, issue="current", status=""):
        key, wanted = self._key(issue), str(status or "").strip().casefold()
        if not wanted:
            raise ValueError(self.t("jira.pick_a_status"))

        async def call():
            moves = await self._moves(key)
            found = next((m for part in ("value", "name") for m in moves if m[part].casefold() == wanted), None)
            if not found:
                raise ValueError(self.t("jira.no_such_move", issue=key, moves=", ".join(m["value"] for m in moves) or "–"))
            if found["form"]:
                raise ValueError(self.t("jira.move_needs_form", issue=key))
            await self._call("POST", self._rest(f"/issue/{key}/transitions"),
                             {"transition": {"id": found["id"]}, **({"fields": found["fill"]} if found["fill"] else {})})
        await self._write(call, key)

    @action("assign", "jira.assign", icon="user-follow", fields=[ISSUE])
    async def assign(self, issue="current"):
        key = self._key(issue)

        async def call():
            await self._call("PUT", self._rest(f"/issue/{key}/assignee"), {"accountId" if self._cloud() else "name": self.me})
        await self._write(call, key)
        if self.seen is not None:
            self.seen[key] = None

    @action("open", "jira.open", icon="external", fields=[
        field("page", "jira.page", kind="select", default="issue", choices=[["issue", "jira.issue"], ["list", "jira.source"], ["board", "jira.board"]]),
        {**ISSUE, "when": "page=issue"}, {**SOURCE, "when": "page=list"}, {**BOARD_FIELD, "when": "page=board"}])
    async def open(self, page="issue", issue="current", source="mine", board=""):
        site = self._site()
        if not site:
            raise ValueError(self.t("jira.status_address"))
        if page == "board":
            number = BOARD.fullmatch(str(board or ""))
            if not number:
                raise ValueError(self.t("jira.board_help"))
            path = f"/secure/RapidBoard.jspa?rapidView={number[1]}"
        elif page == "list":
            path = "/issues/?jql=" + quote(self._jql(str(source or "mine")[:1000]), safe="")
        else:
            path = f"/browse/{self._key(issue)}"
        await asyncio.to_thread(open_url, site + path)

    def routes(self):
        return [("GET", "issues", self._issues_route), ("GET", "sources", self._sources_route), ("GET", "boards", self._boards_route),
                ("GET", "moves", self._moves_route)]

    async def _ask(self, req, *path):
        if req["role"] == "view":
            raise web.HTTPForbidden()
        if self._missing() or self.problem in ("auth", "captcha") or time.monotonic() < self.hold:
            return None
        try:
            if self.me is None:
                await self._sign_in()
            return await self._call("GET", *path) if path else True
        except JiraError:
            return None

    async def _issues_route(self, req):
        if req["role"] == "view":
            raise web.HTTPForbidden()
        rows = (self.lists.get("mine") or {}).get("issues") or []
        return web.json_response([{"value": "current", "label": self.t("jira.current_issue"), "icon": "target"}]
                                 + [{"value": i["key"], "label": f"{i['key']} {i['title']}"} for i in rows])

    async def _sources_route(self, req):
        out = [{"value": s, "label": self.t(f"jira.source_{s}"), "icon": icon} for s, icon in SOURCE_ICONS.items()]
        path = "/filter/my?includeFavourites=true" if self._cloud() else "/filter/favourite"
        found = await self._ask(req, self._rest(path))
        saved = {str(f["id"]): fold(f.get("name"), 80) for f in found or [] if isinstance(f, dict) and str(f.get("id") or "").isdigit()}
        out += [{"value": f"filter:{i}", "label": name, "group": self.t("jira.saved_filters"), "icon": "funnel"}
                for i, name in sorted(saved.items(), key=lambda p: p[1].lower())[:200]]
        return web.json_response(out)

    async def _boards_route(self, req):
        name = str(req.query.get("q") or "").strip()[:80]
        found = await self._ask(req, "/rest/agile/1.0/board?maxResults=50" + (f"&name={quote(name, safe='')}" if name else ""))
        return web.json_response([{"value": str(b["id"]), "label": fold(b.get("name"), 80) or str(b["id"]), "icon": "queue" if b.get("type") == "kanban" else "flag"}
                                  for b in (found.get("values") if isinstance(found, dict) else None) or [] if isinstance(b, dict) and isinstance(b.get("id"), int)])

    async def _moves_route(self, req):
        if not await self._ask(req):
            raise web.HTTPServiceUnavailable()
        try:
            moves = await self._moves(self._key(req.query.get("issue")))
        except (JiraError, ValueError, AttributeError, TypeError):
            return web.json_response([])
        return web.json_response([{"value": m["value"], "label": m["value"], "kind": m["kind"], "form": m["form"]} for m in moves])

    def stream_deck(self, w, wide, high):
        if w.get("type") == "jira.sprint":
            s = (self.host.state.get("jira_sprints") or {}).get(w.get("board")) or {}
            if not s.get("count"):
                return keyart.away("flag")
            share = s["done"] / s["count"]
            head = keyart.big(f"{round(share * 100)} %", s["name"], bar=share)
            if s["end"] and wide * high > 1:
                return {"faces": [head, keyart.big(str(max(0, -(-(s["end"] - int(time.time())) // 86400))), icon="calendar")] + self._faces(s["issues"])}
            return {"faces": [head] + self._faces(s["issues"])}
        s, view = (self.host.state.get("jira_lists") or {}).get(w.get("source") or "mine") or {}, self.host.state.get("jira") or {}
        if not view.get("connected") or s.get("error") or not s:
            return keyart.away("jira")
        return {"faces": [keyart.big(f"{s['count']}{'+' if s['more'] else ''}", icon="jira")] + self._faces(s["issues"])}

    @staticmethod
    def _faces(issues):
        day = today()
        return [{"t": "words", "text": i["title"], "top": i["key"], "fill": keyart.ALERT if i.get("due", "9") < day else None,
                 "do": [{"do": "jira.open", "page": "issue", "issue": i["key"]}]} for i in issues[:31]]

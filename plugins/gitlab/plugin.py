import asyncio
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

SITE = "https://gitlab.com"
RUNNING_EVERY, SHOWN_EVERY, HIDDEN_EVERY = 30, 120, 300
NAMES_EVERY, TOKEN_EVERY = 1800, 86400
QUIET = 600  # a project without a pipeline on its main branch is slow to look up for GitLab, so it is asked again this often
BACKOFF = (60, 300, 600, 900)
TIMEOUT = aiohttp.ClientTimeout(total=25)
MAX_BODY = 4_000_000
MAX_PROJECTS, MAX_AUTO, MAX_ROWS, MAX_STAGES = 12, 8, 30, 12
REFS_WITH_LISTS, REFS_PER_READ = 4, 8  # GitLab scores a query and refuses one above 250, each branch name costs about 22
EXPIRY_WARNING = 14
SEEN = 1000
# The names a home router, mDNS or Tailscale gives out: any other name with a dot can lead outside, where http is read on the way.
HOME_NAMES = (".local", ".lan", ".home", ".internal", ".home.arpa", ".localdomain", ".fritz.box", ".ts.net")
TOKEN = re.compile(r"[A-Za-z0-9_.=~+/-]{20,400}")
PROJECT = re.compile(r"[A-Za-z0-9_][\w.+-]{0,254}(?:/[A-Za-z0-9_][\w.+-]{0,254}){1,20}", re.A)
GID = re.compile(r"gid://gitlab/[A-Za-z:]+/(\d{1,20})")
MERGE_REF = re.compile(r"refs/merge-requests/(\d+)/\w+")
WEB_PATH = re.compile(r"/[\w.~%+@/-]{1,1000}")
NOTE = re.compile(r"note_\d+")
VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,254}")
STATES = {"SUCCESS": "success", "FAILED": "failed", "RUNNING": "running", "CANCELING": "running", "CANCELED": "canceled", "SKIPPED": "skipped",
          "MANUAL": "manual", "SCHEDULED": "manual"}
ACTIVE = {"running", "pending"}
RANK = {"failed": 0, "running": 1, "pending": 1, "manual": 2}
CI_ICONS = {"failed": "alert", "running": "refresh", "pending": "timer", "manual": "play", "success": "check", "canceled": "stop"}
MERGE = {"MERGEABLE": "ready", "CONFLICT": "conflict", "NEED_REBASE": "rebase", "REQUESTED_CHANGES": "changes", "DISCUSSIONS_NOT_RESOLVED": "threads",
         "NOT_APPROVED": "approval", "APPROVALS_SYNCING": "approval"}
ASKS = {"assigned": "assigned", "review_requested": "review", "mentioned": "mention", "directly_addressed": "mention", "build_failed": "failed",
        "approval_required": "approval", "added_approver": "approval", "unmergeable": "unmergeable", "review_submitted": "reviewed",
        "review_approved": "approved", "review_changes_requested": "changes", "marked": "added", "ssh_key_expired": "key", "ssh_key_expiring_soon": "key"}
ASK_ICONS = {"assigned": "user", "review": "eye", "mention": "chat", "failed": "alert", "approval": "check", "unmergeable": "alert", "reviewed": "eye",
             "approved": "check", "changes": "edit", "key": "key"}
PAGES = {"todos": "dashboard/todos", "merges": "dashboard/merge_requests", "issues": "dashboard/issues?assignee_username={user}"}
PROJECT_PAGES = {"pipelines": "/-/pipelines", "project": "", "project_merges": "/-/merge_requests"}
INFO = "fragment I on Project { id fullPath archived repository { rootRef } }"
PIPELINE = ("fragment P on Pipeline { id status ref createdAt finishedAt commit { title } stages(first: 12) { nodes { status name } } "
            "jobs(statuses: [FAILED], retried: false, first: 5) { nodes { name allowFailure stage { name } } } }")
REQUEST = "fragment M on MergeRequest { iid title draft updatedAt webUrl project { fullPath } }"
PICKED = field("project", "gitlab.project", kind="remote", url="/p/gitlab/projects?q={query}", min_chars=0, custom=True, help="gitlab.project_help")
BRANCH = field("branch", "gitlab.branch", kind="remote", url="/p/gitlab/branches?project={project}&q={query}", min_chars=0, custom=True,
               help="gitlab.branch_help")


class GitLabError(Exception):
    def __init__(self, kind, retry=0, text=""):
        super().__init__(kind)
        self.kind, self.retry, self.text = kind, retry, text


def open_url(url):
    if sys.platform == "win32":
        os.startfile(url)
    else:
        xdg.spawn(["open" if sys.platform == "darwin" else "xdg-open", url])


def today():
    return date.today()


def server_url(text):
    text = str(text or "").strip().rstrip("/") or SITE
    try:
        parts = urlsplit(text)
        host, _ = parts.hostname, parts.port
    except ValueError:
        return ""
    if parts.scheme not in ("http", "https") or not host or parts.username or parts.password or parts.query or parts.fragment:
        return ""
    if parts.scheme == "http":
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            return text if "." not in host or host.endswith(HOME_NAMES) else ""
        if not (ip.is_private or ip.is_loopback or ip.is_link_local):
            return ""
    return text


def fold(text, limit=160):
    text = re.sub(r"[\s\x00-\x1f\x7f]+", " ", str(text or "")[:limit * 4]).strip()
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def stamp(text):
    try:
        return int(datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


def number(gid):
    found = GID.fullmatch(str(gid or ""))
    return found.group(1) if found else ""


def nodes(found, key):
    part = found.get(key) if isinstance(found, dict) else None
    return [n for n in part.get("nodes") or [] if isinstance(n, dict)] if isinstance(part, dict) else []


def total(found, key):
    part = found.get(key) if isinstance(found, dict) else None
    return part["count"] if isinstance(part, dict) and isinstance(part.get("count"), int) else None


def inner(found, *keys):
    for key in keys:
        found = found.get(key) if isinstance(found, dict) else None
    return found


def lists_query(user, old):
    # Before GitLab 17.6 a to-do has no targetEntity or targetUrl and a review request can't be filtered by its state.
    waiting = "" if old else ", reviewStates: [UNREVIEWED, REVIEW_STARTED, UNAPPROVED]"
    target = "target" if old else "targetUrl targetEntity"
    mine = "(state: opened, sort: UPDATED_DESC, first: 15) { count nodes { ...M detailedMergeStatus headPipeline { id status } } }"
    issues = f"""issues(assigneeUsernames: [{json.dumps(user)}], state: opened, sort: UPDATED_DESC, first: 15) {{
      count nodes {{ iid title webUrl updatedAt dueDate reference(full: true) }} }}""" if user else ""
    return f"""currentUser {{
      reviewRequestedMergeRequests(state: opened, sort: UPDATED_DESC, first: 15{waiting}) {{ count nodes {{ ...M author {{ username }} }} }}
      assignedMergeRequests{mine}
      authoredMergeRequests{mine}
      todos(state: pending{"" if old else ", sort: CREATED_DESC"}, first: 20) {{ count nodes {{ id action body createdAt project {{ fullPath }} author {{ username }}
        {target} {{ webUrl ... on MergeRequest {{ iid title }} ... on Issue {{ iid title }} }} }} }}
    }} {issues}"""


def pipelines_query(name, projects, which, first):
    ids = json.dumps([p["id"] for p in projects])
    return f"{name}: projects(ids: {ids}, first: {len(projects)}) {{ nodes {{ fullPath pipelines({which}, first: {first}) {{ nodes {{ ...P }} }} }} }}"


def shape_pipeline(path, p):
    """A pipeline as a row: `stages` has one letter per stage, `at` is the stage it is in and `job` the one that failed."""
    pid = number(p.get("id"))
    if not pid:
        return None
    status = STATES.get(p.get("status"), "pending")
    stages = [(fold(s.get("name"), 40), str(s.get("status") or "").lower()) for s in nodes(p, "stages")][:MAX_STAGES]
    marks = "".join({"success": "s", "failed": "f", "running": "r", "canceled": "c", "skipped": "k", "manual": "m"}.get(s, "w") for _, s in stages)
    failed = next((j for j in nodes(p, "jobs") if not j.get("allowFailure")), None) if status in ("failed", "running") else None
    letter = {"failed": "f", "running": "r", "manual": "m"}.get(status)
    at = marks.find(letter) if letter else -1
    if at < 0 and status in ACTIVE:
        at = marks.find("w")
    ref = str(p.get("ref") or "")
    merge = MERGE_REF.fullmatch(ref)
    return {"id": f"{path}/{pid}", "project": path, "ref": f"!{merge.group(1)}" if merge else fold(ref, 80), "status": status,
            "title": fold(inner(p, "commit", "title"), 120), "stages": marks,
            "at": fold(inner(failed, "stage", "name"), 40) if failed else stages[at][0] if at >= 0 else "", "step": at + 1 if at >= 0 else 0,
            "job": fold(failed.get("name"), 80) if failed else "", "time": stamp(p.get("finishedAt") or p.get("createdAt")),
            "main": False, "mine": False, "auto": False}


class GitLab(Plugin):
    id = "gitlab"
    scope = "network"
    name = "gitlab.name"
    description = "gitlab.description"
    icon = "gitlab"
    opt_in = True
    on_demand = True
    interval = SHOWN_EVERY
    setup_help = "gitlab.setup"
    settings = [
        field("token", "gitlab.token", kind="secret", required=True, help="gitlab.token_help"),
        field("url", "gitlab.address", default=SITE, help="gitlab.address_help"),
        field("notify", "gitlab.notify", kind="bool", default=True, help="gitlab.notify_help"),
        field("insecure", "gitlab.self_signed", kind="bool", default=False, advanced=True, help="gitlab.self_signed_help"),
    ]
    widgets = [
        dict(type="gitlab.pipelines", may=["gitlab.open_item", "gitlab.control"], needs=["token"], label="gitlab.pipelines_widget", icon="gitlab", w=6, h=5, fields=[
            field("projects", "gitlab.projects", kind="remote", url="/p/gitlab/projects?q={query}", min_chars=0, multi=True, custom=True,
                  help="gitlab.projects_help"),
            field("show", "gitlab.show", kind="select", default="main", choices=[["main", "gitlab.show_main"], ["mine", "gitlab.show_mine"]]),
            field("failing_only", "gitlab.failing_only", kind="bool", default=False),
        ]),
        dict(type="gitlab.merges", may=["gitlab.open_item"], needs=["token"], label="gitlab.merges_widget", icon="branch", w=5, h=5, fields=[
            field("show", "gitlab.show", kind="select", default="both", choices=[
                ["both", "gitlab.show_both"], ["review", "gitlab.section_review"], ["mine", "gitlab.section_mine"]]),
            field("drafts", "gitlab.show_drafts", kind="bool", default=True),
        ]),
        dict(type="gitlab.todos", may=["gitlab.open_item", "gitlab.todo_done", "gitlab.todos_done"], needs=["token"], label="gitlab.todos_widget", icon="bell",
             w=5, h=5, fields=[]),
        dict(type="gitlab.issues", may=["gitlab.open_item"], needs=["token"], label="gitlab.issues_widget", icon="target", w=5, h=4, fields=[]),
    ]
    stream_deck_support = {"gitlab.pipelines": "keys", "gitlab.merges": "simple", "gitlab.todos": "keys", "gitlab.issues": "simple"}
    presets = [
        preset("gitlab.pipelines_tile", "gitlab", "gitlab.pipelines", w=2, h=2),
        preset("gitlab.merges_tile", "branch", "gitlab.merges", w=2, h=2),
        preset("gitlab.failing_projects", "alert", "value", w=2, h=2, label="gitlab.failing_projects", icon="alert", text="{gitlab.red}"),
        preset("gitlab.reviews_waiting", "eye", "value", w=2, h=2, label="gitlab.reviews_waiting", icon="eye", text="{gitlab.to_review}"),
        preset("gitlab.todos_waiting", "bell", "value", w=2, h=2, label="gitlab.todos_waiting", icon="bell", text="{gitlab.todos}"),
        button("gitlab.open_todos", "bell", "gitlab.open", page="todos"),
        button("gitlab.open_merges", "branch", "gitlab.open", page="merges"),
    ]

    async def start(self):
        self._reset()
        self._publish()

    async def configure(self):
        self._reset()
        self._publish()

    def wanted(self):
        return bool(self.config.get("notify", True))

    def _reset(self):
        self.problem, self.refused, self.failures = "setup", False, 0
        self.due = self.hold = self.lists_due = self.names_due = self.token_due = 0
        self.was_shown = False
        self.user, self.write, self.expires, self.old = "", True, None, False
        self.plan, self.projects, self.auto, self.quiet = None, {}, set(), {}
        self.counts, self.rows, self.merges, self.todos, self.issues = {}, [], {"review": [], "mine": []}, [], []
        self.links, self.seen_main, self.seen_mine, self.seen_reviews, self.reviews_cut = {}, {}, None, None, 0
        self.interval = SHOWN_EVERY

    def status(self):
        if self.problem:
            key = {"setup": "token", "auth": "token", "scope": "token", "address": "url", "insecure": "url", "redirect": "url", "not_gitlab": "url",
                   "cert": "insecure"}.get(self.problem)
            return ("error", self._message(self.problem), key) if key else ("error", self._message(self.problem))
        if self.expires is not None and (left := (self.expires - today()).days) <= EXPIRY_WARNING:
            return "warn", self.t("gitlab.status_expires", date=self.expires.isoformat()) if left > 0 else self.t("gitlab.status_expired"), "token"
        return ("ok", self.t("gitlab.status_ready" if self.write else "gitlab.status_ready_read", user=self.user)) if self.user else None

    def _message(self, kind, text=""):
        if kind == "refused" and text:
            return self.t("gitlab.refused_because", why=text)
        return self.t({"setup": "gitlab.setup", "address": "gitlab.check_the_address", "insecure": "gitlab.use_https", "auth": "gitlab.token_refused",
                       "scope": "gitlab.token_cant_read", "read_only": "gitlab.token_only_reads", "cert": "gitlab.untrusted_certificate",
                       "redirect": "gitlab.server_redirects", "not_gitlab": "gitlab.not_gitlab", "rate": "gitlab.slow_down", "query": "gitlab.query_failed",
                       "rights": "gitlab.no_rights", "missing": "gitlab.not_found", "refused": "gitlab.refused"}.get(kind, "gitlab.isnt_answering"))

    # Requests

    def _account(self):
        text = str(self.config.get("url") or "").strip()
        base, token = server_url(text), str(self.config.get("token") or "").strip()
        if not base:
            raise GitLabError("insecure" if text.startswith("http://") else "address")
        if not token:
            raise GitLabError("setup")
        if self.refused or not TOKEN.fullmatch(token):
            raise GitLabError("auth")
        return base, token

    async def _request(self, method, path, body=None):
        base, token = self._account()
        try:
            # never follow a redirect: it could carry the token to another server
            async with self.http.request(method, base + path, json=body, allow_redirects=False, timeout=TIMEOUT,
                                         headers={"PRIVATE-TOKEN": token, "Accept": "application/json", "User-Agent": "DashHub"},
                                         ssl=False if self.config.get("insecure") else True) as r:
                status, retry = r.status, str(r.headers.get("Retry-After") or "")
                raw = await read_capped(r, MAX_BODY)
        except aiohttp.ClientConnectorCertificateError:
            raise GitLabError("cert") from None
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            raise GitLabError("off") from None
        if status == 401:
            self.refused = True
            raise GitLabError("auth")
        if status == 429:
            raise GitLabError("rate", int(retry) if retry.isdigit() else 60)
        if 300 <= status < 400:
            raise GitLabError("redirect")
        if status >= 500 or len(raw) > MAX_BODY:
            raise GitLabError("server")
        try:
            return status, (await asyncio.to_thread(json.loads, raw) if len(raw) > 200_000 else json.loads(raw)) if raw else None
        except ValueError:
            raise GitLabError("not_gitlab") from None

    async def _query(self, parts, fragments):
        status, found = await self._request("POST", "/api/graphql", {"query": "query { " + " ".join(parts) + " } " + " ".join(fragments)})
        if status == 403:
            raise GitLabError("scope")
        if status != 200 or not isinstance(found, dict):
            raise GitLabError("not_gitlab")
        if not isinstance(found.get("data"), dict):
            raise GitLabError("query" if found.get("errors") else "not_gitlab")
        return found["data"]

    async def _write(self, method, path, body=None):
        try:
            status, found = await self._request(method, "/api/v4" + path, body)
        except GitLabError as e:
            raise RuntimeError(self._message(e.kind)) from None
        if status < 400:
            if method != "GET":
                self.due = self.lists_due = 0
            return found
        found = found if isinstance(found, dict) else {}
        if found.get("error") == "insufficient_scope":
            self.write = False
            self._publish()
            raise RuntimeError(self._message("read_only"))
        if status in (403, 404):
            raise RuntimeError(self._message("rights" if status == 403 else "missing"))
        why = found.get("message") or found.get("error")
        if isinstance(why, dict):
            why = next(iter(why.values()), "")
        raise RuntimeError(self._message("refused", fold(why[0] if isinstance(why, list) and why else why, 200)))

    # Reading

    def _project(self, text):
        text = str(text.get("value") if isinstance(text, dict) else text or "").strip()
        base = server_url(self.config.get("url"))
        if base and text.lower().startswith(base.lower() + "/"):
            text = text[len(base) + 1:]
        text = text.split("/-/")[0].strip("/").removesuffix(".git")
        return text if PROJECT.fullmatch(text) else ""

    def _plan(self):
        picked, auto, mine, tiles = {}, False, False, list(self.deck_widgets("pipelines"))
        for w in tiles:
            names = [n for p in w.get("projects") or [] if (n := self._project(p))] if isinstance(w.get("projects"), list) else []
            for n in names:
                picked.setdefault(n.lower(), n)
            auto, mine = auto or not names, mine or w.get("show") == "mine"
        return list(picked.values())[:MAX_PROJECTS], auto or not tiles, mine

    def _shown(self):
        usage = getattr(self.host, "usage", None)
        return usage is None or any(self.deck_widgets()) or usage.reads(self.id, self.id)

    def _wait(self):
        self.interval = max(5, math.ceil(self.due - time.monotonic()))

    async def poll(self):
        now, plan, shown = time.monotonic(), self._plan(), self._shown()
        if now >= self.hold:
            if self.plan is not None and plan != self.plan:
                self.due = self.names_due = 0
            elif shown and not self.was_shown:
                self.due = self.lists_due = 0
        if now < self.due:
            self._wait()
            return None
        self.was_shown, lists = shown, now >= self.lists_due
        # Set before the read: a button pressed meanwhile puts them back to 0, and what this read brings is then already old.
        self.due = now + SHOWN_EVERY
        if lists:
            self.lists_due = now + SHOWN_EVERY
        try:
            self._account()
            if plan != self.plan or now >= self.names_due:
                await self._names(plan, now)
                self.plan, self.names_due = plan, now + NAMES_EVERY
            await self._read(lists)
            self.problem, self.failures = None, 0
            active = any(r["status"] in ACTIVE for r in self.rows)
            every = HIDDEN_EVERY if not shown else RUNNING_EVERY if active else SHOWN_EVERY
            if lists and self.lists_due:
                self.lists_due = now + max(SHOWN_EVERY, every) - 5
            if self.due:
                self.due = now + every - 1
        except GitLabError as e:
            self.problem = e.kind
            waits = BACKOFF[min(self.failures, len(BACKOFF) - 1)] if e.kind not in ("setup", "address", "insecure", "auth") else 3600
            self.failures += 1
            self.due = self.hold = now + max(waits, min(e.retry, 3600))
            if lists:
                self.lists_due = 0
            if e.kind in ("setup", "address", "insecure", "auth", "scope"):
                self.counts, self.rows, self.merges, self.todos, self.issues, self.links = {}, [], {"review": [], "mine": []}, [], [], {}
                self.seen_main, self.seen_mine, self.seen_reviews, self.reviews_cut = {}, None, None, 0
        self._wait()
        self._publish()
        return None

    async def _names(self, plan, now):
        """What rarely changes: who the token belongs to, what it may do, the projects to follow and their default branch."""
        picked, auto, _ = plan
        parts = ["currentUser { username }"]
        if auto:
            parts.append(f'auto: projects(membership: true, sort: "latest_activity_desc", first: {MAX_AUTO}) {{ nodes {{ ...I }} }}')
        parts += [f"p{i}: project(fullPath: {json.dumps(n)}) {{ ...I }}" for i, n in enumerate(picked)]
        data = await self._query(parts, [INFO] if auto or picked else [])
        user = inner(data, "currentUser", "username")
        if not isinstance(user, str) or not user:
            raise GitLabError("scope")
        self.user, self.old, self.projects = user[:255], False, {}
        for n in [*(data.get(f"p{i}") for i in range(len(picked))), *nodes(data, "auto")]:
            path, ref = str(n.get("fullPath") or "") if isinstance(n, dict) else "", inner(n, "repository", "rootRef")
            if PROJECT.fullmatch(path) and number(n.get("id")) and isinstance(ref, str) and ref:
                self.projects.setdefault(path.lower(), {"id": n["id"], "path": path, "ref": ref[:255]})
        self.auto = {str(n.get("fullPath")).lower() for n in nodes(data, "auto") if not n.get("archived")}
        if now >= self.token_due:
            status, found = await self._request("GET", "/api/v4/personal_access_tokens/self")
            scopes = found.get("scopes") if status == 200 and isinstance(found, dict) else None
            self.write = not isinstance(scopes, list) or "api" in scopes
            try:
                self.expires = date.fromisoformat(str(found.get("expires_at"))) if isinstance(found, dict) else None
            except ValueError:
                self.expires = None
            self.token_due = now + TOKEN_EVERY

    async def _read(self, lists):
        now, by_ref = time.monotonic(), {}
        for key, p in self.projects.items():
            if now >= self.quiet.get(key, 0):
                by_ref.setdefault(p["ref"], []).append(p)
        asks = [pipelines_query(f"r{i}", group, f"ref: {json.dumps(ref)}", 1) for i, (ref, group) in enumerate(by_ref.items())]
        mine = pipelines_query("mine", list(self.projects.values()), f"username: {json.dumps(self.user)}", 3) \
            if self.plan[2] and self.projects and now >= self.quiet.get("mine", 0) else ""
        asks += [mine] if mine else []
        data = {}
        if lists:
            try:
                data = await self._ask_lists(asks[:REFS_WITH_LISTS])
                asks = asks[REFS_WITH_LISTS:]
            except GitLabError as e:
                if e.kind != "server" or not asks:
                    raise
                data, asks = await self._ask_apart(by_ref, mine), []
        for i in range(0, len(asks), REFS_PER_READ):
            data.update(await self._query(asks[i:i + REFS_PER_READ], [PIPELINE]))
        for i, group in enumerate(by_ref.values()):
            found = {str(n.get("fullPath")).lower() for n in nodes(data, f"r{i}") if nodes(n, "pipelines")}
            for p in group:
                if p["path"].lower() not in found:
                    self.quiet[p["path"].lower()] = now + QUIET
        links = {}
        self._take_pipelines(data, links)
        if lists:
            self._take_lists(data, links)
        else:
            links = {**{k: v for k, v in self.links.items() if k[0] == "="}, **links}
        self.links = links

    async def _ask_lists(self, asks):
        fragments = [REQUEST, PIPELINE] if asks else [REQUEST]
        try:
            return await self._query([lists_query(self.user, self.old), *asks], fragments)
        except GitLabError as e:
            if e.kind != "query" or self.old:
                raise
            data = await self._query([lists_query(self.user, True), *asks], fragments)
            self.old = True
            return data

    async def _ask_apart(self, by_ref, mine):
        """One project that is too slow for GitLab makes it drop the whole answer: ask one by one, and leave the slow ones alone for a while."""
        data = await self._ask_lists([])
        for i, (ref, group) in enumerate(by_ref.items()):
            data[f"r{i}"] = {"nodes": []}
            for p in group:
                try:
                    found = await self._query([pipelines_query("one", [p], f"ref: {json.dumps(ref)}", 1)], [PIPELINE])
                    data[f"r{i}"]["nodes"] += nodes(found, "one")
                except GitLabError as e:
                    if e.kind != "server":
                        raise
        if mine:
            try:
                data.update(await self._query([mine], [PIPELINE]))
            except GitLabError as e:
                if e.kind != "server":
                    raise
                self.quiet["mine"] = time.monotonic() + QUIET
        return data

    def _link(self, links, key, url):
        """Only the path of an address GitLab sent is kept, so a tap always opens the server from the settings."""
        try:
            parts = urlsplit(str(url or ""))
        except ValueError:
            return
        if WEB_PATH.fullmatch(parts.path) and ".." not in parts.path and not parts.path.startswith("//"):
            root = urlsplit(server_url(self.config.get("url")))
            links["=" + key] = f"{root.scheme}://{root.netloc}{parts.path}" + (f"#{parts.fragment}" if NOTE.fullmatch(parts.fragment) else "")

    def _take_pipelines(self, data, links):
        rows, base = {}, server_url(self.config.get("url"))
        for key in data:
            if key != "mine" and not re.fullmatch(r"r\d+", key):
                continue
            for project in nodes(data, key):
                path = str(project.get("fullPath") or "")
                if path.lower() not in self.projects:
                    continue
                for p in nodes(project, "pipelines"):
                    row = shape_pipeline(path, p)
                    if row:
                        row = rows.setdefault(row["id"], row)
                        row["mine" if key == "mine" else "main"], row["auto"] = True, path.lower() in self.auto
                        links[row["id"]] = f"{base}/{path}/-/pipelines/{row['id'].rpartition('/')[2]}"
        self.rows = sorted(rows.values(), key=lambda r: (RANK.get(r["status"], 3), not r["main"], -(r["time"] or 0)))[:MAX_ROWS]
        main = [r for r in rows.values() if r["main"]]
        self.counts.update(red=sum(r["status"] == "failed" for r in main), running=sum(r["status"] in ACTIVE for r in main))
        broken = []
        for r in main:
            was, self.seen_main[r["project"]] = self.seen_main.get(r["project"]), (r["id"], r["status"])
            if was and r["status"] == "failed" and was != (r["id"], r["status"]):
                broken.append(r)
        if self.config.get("notify", True):
            for r in broken[:3]:
                self.notify(self.t("gitlab.pipeline_failed", project=r["project"].rpartition("/")[2]),
                            " · ".join(filter(None, (r["ref"], r["at"], r["job"] or r["title"]))), kind="error", actions=[{"do": "gitlab.open_item", "id": r["id"]}])

    def _merge(self, m, links):
        path, iid = str(inner(m, "project", "fullPath") or ""), str(m.get("iid") or "")
        if not PROJECT.fullmatch(path) or not iid.isdigit():
            return None
        key = f"{path}!{iid}"
        self._link(links, key, m.get("webUrl"))
        return {"id": key, "title": fold(m.get("title")) or "…", "draft": bool(m.get("draft")), "updated": stamp(m.get("updatedAt"))}

    def _take_lists(self, data, links):
        me = data.get("currentUser")
        if not isinstance(me, dict):
            raise GitLabError("scope")
        review, mine, runs = [], {}, {}
        for m in nodes(me, "reviewRequestedMergeRequests"):
            if row := self._merge(m, links):
                review.append({**row, "author": fold(inner(m, "author", "username"), 40)})
        for m in nodes(me, "assignedMergeRequests") + nodes(me, "authoredMergeRequests"):
            if row := self._merge(m, links):
                run = inner(m, "headPipeline", "status")
                runs[row["id"]] = inner(m, "headPipeline", "id"), run
                mine[row["id"]] = {**row, "ci": STATES.get(run, "pending") if run else "", "state": MERGE.get(m.get("detailedMergeStatus"), "")}
        mine = sorted(mine.values(), key=lambda m: -(m["updated"] or 0))[:20]
        self.merges = {"review": review, "mine": mine}
        self.todos = [row for n in nodes(me, "todos") if (row := self._todo(n, links))]
        self.issues = []
        for n in nodes(data, "issues"):
            key = fold(n.get("reference"), 200)
            if key and n.get("iid"):
                self._link(links, key, n.get("webUrl"))
                due = str(n.get("dueDate") or "")[:10]
                self.issues.append({"id": key, "title": fold(n.get("title")) or "…", "updated": stamp(n.get("updatedAt")),
                                    "due": due if re.fullmatch(r"\d{4}-\d\d-\d\d", due) else ""})
        self.counts.update(
            to_review=max(total(me, "reviewRequestedMergeRequests") or 0, len(review)), todos=max(total(me, "todos") or 0, len(self.todos)),
            mine=max(total(me, "assignedMergeRequests") or 0, total(me, "authoredMergeRequests") or 0, len(mine)),
            failing=sum(m["ci"] == "failed" for m in mine), issues=total(data, "issues") if isinstance(data.get("issues"), dict) else None)
        self._announce(review, mine, runs)

    def _todo(self, n, links):
        tid, target = number(n.get("id")), n.get("target" if self.old else "targetEntity") or {}
        if not tid:
            return None
        self._link(links, f"todo/{tid}", n.get("targetUrl") or target.get("webUrl"))
        ask, project = ASKS.get(n.get("action"), "other"), str(inner(n, "project", "fullPath") or "")
        said, title = fold(n.get("body")), fold(target.get("title"))
        return {"id": f"todo/{tid}", "ask": ask, "title": said if ask == "mention" and said else title or said or project or "…",
                "about": title if ask == "mention" and said != title else "", "project": project[:200], "by": fold(inner(n, "author", "username"), 40),
                "time": stamp(n.get("createdAt")), "link": f"=todo/{tid}" in links}

    def _announce(self, review, mine, runs):
        first, seen, waiting = self.seen_reviews is None, self.seen_reviews or {}, self.counts["to_review"]
        # Only the latest ones are read. With more waiting than that, one can climb back without being new: the count tells them apart.
        fresh = [r for r in review if not first and r["id"] not in seen and waiting > self.reviews_cut]
        self.reviews_cut = waiting if waiting > len(review) else 0
        failed = [m for m in mine if not first and m["ci"] == "failed" and m["id"] in self.seen_mine and self.seen_mine[m["id"]] != runs[m["id"]]]
        # what already failed or waited when DashHub started gets no banner
        self.seen_reviews = dict.fromkeys(list({**(seen if self.reviews_cut else {}), **dict.fromkeys(r["id"] for r in review)})[-SEEN:])
        self.seen_mine = runs
        if not self.config.get("notify", True):
            return
        for items, one, many, kind in ((failed, "gitlab.merge_failed", "gitlab.merges_failed", "error"),
                                       (fresh, "gitlab.review_requested", "gitlab.reviews_requested", "attention")):
            if len(items) == 1:
                self.notify(self.t(one), f"{items[0]['title']} · {items[0]['id']}", kind=kind, actions=[{"do": "gitlab.open_item", "id": items[0]["id"]}])
            elif items:
                self.notify(self.t(many, n=len(items)), ", ".join(i["title"] for i in items[:3]), kind=kind)

    def _publish(self):
        blank = {"red": 0, "running": 0, "to_review": 0, "todos": 0, "mine": 0, "failing": 0, "issues": None}
        self.publish({"connected": self.problem is None or bool(self.counts), "problem": self.problem or "", "write": self.write, **blank, **self.counts})
        self.publish(self.rows, part="pipelines")
        self.publish(self.merges, part="merges")
        self.publish(self.todos, part="todos")
        self.publish(self.issues, part="issues")

    # Pickers

    def routes(self):
        return [("GET", "projects", self.projects_route), ("GET", "branches", self.branches_route)]

    async def projects_route(self, request):
        if request.get("role") == "view":
            raise web.HTTPForbidden()
        search = str(request.query.get("q") or "").strip()[:100]
        which = f"search: {json.dumps(search)}, searchNamespaces: true, " if search else ""
        try:
            data = await self._query([f'projects(membership: true, {which}sort: "latest_activity_desc", first: 50) {{ nodes {{ fullPath archived visibility }} }}'], [])
        except GitLabError as e:
            raise web.HTTPBadGateway(text=self._message(e.kind)) from None
        return web.json_response([{"value": p["fullPath"], "label": p["fullPath"], "icon": "lock" if p.get("visibility") == "private" else "gitlab"}
                                  for p in nodes(data, "projects") if not p.get("archived") and PROJECT.fullmatch(str(p.get("fullPath") or ""))])

    async def branches_route(self, request):
        if request.get("role") == "view":
            raise web.HTTPForbidden()
        path, search = self._project(request.query.get("project")), str(request.query.get("q") or "").strip()[:100]
        if not path:
            return web.json_response([])
        try:
            status, found = await self._request("GET", f"/api/v4/projects/{quote(path, safe='')}/repository/branches?per_page=50"
                                                + (f"&search={quote(search, safe='')}" if search else ""))
        except GitLabError as e:
            raise web.HTTPBadGateway(text=self._message(e.kind)) from None
        rows = sorted((b for b in found if isinstance(b, dict) and isinstance(b.get("name"), str)), key=lambda b: not b.get("default")) \
            if status == 200 and isinstance(found, list) else []
        return web.json_response([{"value": b["name"], "label": b["name"], "icon": "branch"} for b in rows])

    # Actions

    @action("open_item", "gitlab.open_item", hidden=True, fields=[field("id", "gitlab.item")])
    async def open_item(self, id=""):
        link = self.links.get(str(id)) or self.links.get(f"={id}")
        if not link:
            raise RuntimeError(self.t("gitlab.item_gone"))
        await asyncio.to_thread(open_url, link)

    @action("open", "gitlab.open", icon="external", fields=[
        field("page", "gitlab.page", kind="select", default="todos", choices=[
            ["todos", "gitlab.todos_widget"], ["merges", "gitlab.merges_widget"], ["issues", "gitlab.issues_widget"],
            ["pipelines", "gitlab.page_pipelines"], ["project_merges", "gitlab.page_project_merges"], ["project", "gitlab.page_project"]]),
        {**PICKED, "when": "page=pipelines|project_merges|project"},
    ])
    async def open(self, page="todos", project=""):
        base, path = server_url(self.config.get("url")), self._project(project)
        if not base:
            raise RuntimeError(self._message("address"))
        if page in PROJECT_PAGES and not path or page not in {**PAGES, **PROJECT_PAGES}:
            raise RuntimeError(self.t("gitlab.project_help"))
        where = path + PROJECT_PAGES[page] if page in PROJECT_PAGES else PAGES[page].format(user=quote(self.user, safe=""))
        await asyncio.to_thread(open_url, f"{base}/{where}")

    async def _latest(self, project, branch):
        path = self._project(project)
        if not path:
            raise RuntimeError(self.t("gitlab.project_help"))
        ref = await self._ref(path, branch)
        found = await self._write("GET", f"/projects/{quote(path, safe='')}/pipelines?per_page=1&ref={quote(ref, safe='')}")
        last = found[0] if isinstance(found, list) and found and isinstance(found[0], dict) else {}
        if not isinstance(last.get("id"), int):
            raise RuntimeError(self.t("gitlab.no_pipeline", branch=ref))
        return path, ref, last["id"], str(last.get("status") or "")

    async def _ref(self, path, branch):
        ref = str(branch or "").strip()[:255] or inner(self.projects, path.lower(), "ref")
        return ref or inner(await self._write("GET", f"/projects/{quote(path, safe='')}"), "default_branch") or "main"

    @action("retry", "gitlab.retry", icon="refresh", short="gitlab.retry_short", fields=[{**PICKED, "required": True}, BRANCH])
    async def retry(self, project="", branch=""):
        path, ref, pid, status = await self._latest(project, branch)
        if status not in ("failed", "canceled"):
            raise RuntimeError(self.t("gitlab.nothing_failed", branch=ref))
        await self._write("POST", f"/projects/{quote(path, safe='')}/pipelines/{pid}/retry")

    @action("cancel", "gitlab.cancel", icon="stop", short="gitlab.cancel_short", fields=[{**PICKED, "required": True}, BRANCH])
    async def cancel(self, project="", branch=""):
        path, ref, pid, status = await self._latest(project, branch)
        if status in ("success", "failed", "canceled", "skipped", "manual"):
            raise RuntimeError(self.t("gitlab.nothing_running", branch=ref))
        await self._write("POST", f"/projects/{quote(path, safe='')}/pipelines/{pid}/cancel")

    @action("run", "gitlab.run", icon="play", short="gitlab.run_short", fields=[
        {**PICKED, "required": True}, BRANCH, field("variables", "gitlab.variables", kind="list", help="gitlab.variables_help")])
    async def run(self, project="", branch="", variables=None):
        path = self._project(project)
        if not path:
            raise RuntimeError(self.t("gitlab.project_help"))
        given = []
        for item in variables if isinstance(variables, list) else []:
            key, equals, value = str(item).partition("=")
            if not equals or not VARIABLE.fullmatch(key.strip()):
                raise RuntimeError(self.t("gitlab.variables_help"))
            given.append({"key": key.strip(), "value": value.strip()})
        ref = await self._ref(path, branch)
        await self._write("POST", f"/projects/{quote(path, safe='')}/pipeline", {"ref": ref, **({"variables": given} if given else {})})
        self.quiet.pop(path.lower(), None)

    @action("control", "gitlab.control", hidden=True, fields=[
        field("id", "gitlab.item"),
        field("what", "gitlab.control", kind="select", default="retry", choices=[["retry", "gitlab.retry_short"], ["cancel", "gitlab.cancel_short"]])])
    async def control(self, id="", what="retry"):
        row = next((r for r in self.rows if r["id"] == id), None)
        if row is None or what not in ("retry", "cancel"):
            raise RuntimeError(self.t("gitlab.item_gone"))
        await self._write("POST", f"/projects/{quote(row['project'], safe='')}/pipelines/{row['id'].rpartition('/')[2]}/{what}")

    @action("todo_done", "gitlab.todo_done", hidden=True, fields=[field("id", "gitlab.item")])
    async def todo_done(self, id=""):
        tid = str(id).removeprefix("todo/")
        if not tid.isdigit():
            raise RuntimeError(self.t("gitlab.item_gone"))
        await self._write("POST", f"/todos/{tid}/mark_as_done")
        if any(n["id"] == f"todo/{tid}" for n in self.todos):
            self.todos = [n for n in self.todos if n["id"] != f"todo/{tid}"]
            self.counts["todos"] = max(0, self.counts.get("todos", 1) - 1)
            self._publish()

    @action("todos_done", "gitlab.todos_done", icon="check", short="gitlab.todos_done_short")
    async def todos_done(self):
        await self._write("POST", "/todos/mark_as_done")
        self.todos, self.counts["todos"] = [], 0
        self._publish()

    def stream_deck(self, w, wide, high):
        s, keys, kind = self.host.state.get("gitlab") or {}, wide * high, w.get("type")
        short = lambda path: str(path).rpartition("/")[2]  # noqa: E731
        if not s.get("connected"):
            return keyart.away("gitlab")
        if kind == "gitlab.pipelines":
            picked = {n.lower() for p in w.get("projects") or [] if (n := self._project(p))} if isinstance(w.get("projects"), list) else set()
            rows = [r for r in self.rows if r["mine" if w.get("show") == "mine" else "main"] and (r["project"].lower() in picked if picked else r["auto"])
                    and (not w.get("failing_only") or r["status"] == "failed")]
            may = {"failed": "retry", "canceled": "retry", "running": "cancel", "pending": "cancel"} if s.get("write") else {}
            return {"faces": [{"t": "words", "text": short(r["project"]), "top": r["at"] or r["ref"], "icon": CI_ICONS.get(r["status"]),
                               "fill": keyart.ALERT if r["status"] == "failed" else None,
                               "do": [{"do": "gitlab.control", "id": r["id"], "what": "retry"}] if may.get(r["status"]) == "retry" else None}
                              for r in rows[:keys]]} if rows else keyart.away("check" if picked or self.rows else "gitlab")
        if kind == "gitlab.todos":
            return {"faces": [keyart.big(str(s["todos"]), icon="bell")] + [
                {"t": "words", "text": n["title"], "top": short(n["project"]), "icon": ASK_ICONS.get(n["ask"], "bell"),
                 "do": [{"do": "gitlab.todo_done", "id": n["id"]}] if s.get("write") else None} for n in self.todos[:keys - 1]]}
        if kind == "gitlab.issues":
            return {"faces": [keyart.big(str(s.get("issues") or 0), icon="target")] + [
                {"t": "words", "text": i["title"], "top": "#" + i["id"].rpartition("#")[2], "icon": "target"} for i in self.issues[:keys - 1]]}
        shown = [("eye", s["to_review"], "review")] * (w.get("show") != "mine") + [("branch", s["mine"], "mine")] * (w.get("show") != "review")
        rows = [(m, icon) for icon, _, part in shown for m in self.merges[part] if w.get("drafts", True) or not m["draft"]]
        return {"faces": [keyart.big(str(n), icon=icon) for icon, n, _ in shown][:keys] + [
            {"t": "words", "text": m["title"], "top": "!" + m["id"].rpartition("!")[2], "icon": CI_ICONS.get(m.get("ci"), icon),
             "fill": keyart.ALERT if m.get("ci") == "failed" else None} for m, icon in rows]}

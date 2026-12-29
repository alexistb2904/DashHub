import asyncio
import ipaddress
import json
import math
import os
import re
import sys
import time
from datetime import datetime
from urllib.parse import quote, urlsplit

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.platform import xdg
from dashhub.api import Plugin, action, button, field, preset, read_capped

RUNNING_EVERY, SHOWN_EVERY, HIDDEN_EVERY = 30, 120, 300
NAMES_EVERY = 1800
QUIET = 600  # a repository without any CI is asked again this often
BACKOFF = (60, 300, 600, 900)
TIMEOUT = aiohttp.ClientTimeout(total=20)
MAX_BODY = 8_000_000
MAX_REPOS, MAX_AUTO, MAX_CHECKED, MAX_ROWS, MAX_MARKS, MAX_RUNS = 12, 8, 10, 15, 12, 5
AT_ONCE = 4  # these servers often run on a small machine
SEEN = 1000
# The names a home router, mDNS or Tailscale gives out: any other name with a dot can lead outside, where http is read on the way.
HOME_NAMES = (".local", ".lan", ".home", ".internal", ".home.arpa", ".localdomain", ".fritz.box", ".ts.net")
TOKEN = re.compile(r"[A-Za-z0-9_.-]{20,400}")
REPO = re.compile(r"[\w-][\w.-]{0,99}/(?!\.{1,2}$)[\w.-]{1,100}", re.A)
SCOPE = re.compile(r"(?:read|write):(\w+)")
SHA = re.compile(r"[0-9a-f]{40,64}")
WORKFLOW = re.compile(r"[\w.-]{1,200}\.ya?ml")
WEB_PATH = re.compile(r"/[\w.~%+@/-]{1,1000}")
NOTE = re.compile(r"issuecomment-\d+")
EVENT = re.compile(r" \(\w+\)$")
INPUT = re.compile(r"[A-Za-z_][\w-]{0,254}", re.A)
STATES = {"success": "success", "failure": "failed", "error": "failed", "pending": "running", "running": "running", "warning": "warning", "skipped": "skipped"}
MARKS = {"success": "s", "failed": "f", "running": "r", "warning": "w", "skipped": "k"}
RANK = {"failed": 0, "running": 1, "warning": 2, "success": 3, "skipped": 4}
FAILED_RUNS = {"failure", "cancelled", "timed_out"}
LIVE_RUNS = {"running", "waiting", "blocked", "queued", "in_progress", "pending", "requested"}
CI_ICONS = {"failed": "alert", "running": "refresh", "warning": "alert", "success": "check"}
KIND_ICONS = {"pull": "branch", "issue": "target", "commit": "pulse", "repository": "folder"}
# The first version whose API has the button, as (Forgejo, Gitea).
NEEDS = {"rerun": ((17, 0), (1, 26)), "cancel": ((16, 0), (28, 0))}
SETUP = ("setup", "address", "insecure", "auth")
SOFT = ("missing", "rights")
SEARCH = "/repos/issues/search?state=open&limit=30&type="
LISTS = {"review": SEARCH + "pulls&review_requested=true", "created": SEARCH + "pulls&created=true", "assigned": SEARCH + "pulls&assigned=true",
         "issues": SEARCH + "issues&assigned=true", "notes": "/notifications?status-types=unread&limit=20"}
PAGES = {"notifications": "notifications", "pulls": "pulls", "reviews": "pulls?type=review_requested", "issues": "issues?type=assigned"}
REPO_PAGES = {"repository": "", "actions": "/actions"}
FOLDERS = (".forgejo/workflows", ".gitea/workflows", ".github/workflows")
PICKED = field("repository", "forgejo.repository", kind="remote", url="/p/forgejo/repos?q={query}", min_chars=0, custom=True, help="forgejo.repository_help")
BRANCH = field("branch", "forgejo.branch", kind="remote", url="/p/forgejo/branches?repository={repository}&q={query}", min_chars=0, custom=True,
               help="forgejo.branch_help")


class ForgeError(Exception):
    def __init__(self, kind, retry=0, text=""):
        super().__init__(kind)
        self.kind, self.retry, self.text = kind, retry, text


def open_url(url):
    if sys.platform == "win32":
        os.startfile(url)
    else:
        xdg.spawn(["open" if sys.platform == "darwin" else "xdg-open", url])


def server_url(text):
    text = str(text or "").strip().rstrip("/")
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


def rows(found):
    return [r for r in found if isinstance(r, dict)] if isinstance(found, list) else []


def inner(found, *keys):
    for key in keys:
        found = found.get(key) if isinstance(found, dict) else None
    return found


def server_version(text):
    """Forgejo adds the Gitea version it answers like: 17.0.5+gitea-1.22.0. A build without a number counts as the newest."""
    found = re.match(r"v?(\d+)\.(\d+)", str(text or ""))
    return "+gitea-" in str(text), (int(found[1]), int(found[2])) if found else (math.inf, 0)


def shape_checks(found):
    """The checks of a commit in one row: `marks` has a letter per check and `job` is the one that decides the state."""
    checks = rows(found.get("statuses"))
    states = [STATES.get(c.get("status"), "running") for c in checks]
    # Only the first 50 checks are read, the server's own verdict covers the others.
    status = min([*states, STATES.get(found.get("state"), "skipped")], key=RANK.get)
    first = checks[states.index(status)] if status in states else checks[0]
    total = max(len(checks), found["total_count"] if isinstance(found.get("total_count"), int) else 0)
    return {"status": status, "marks": "".join(MARKS[s] for s in states) if total <= MAX_MARKS else "", "total": total,
            "done": total - states.count("running"), "job": EVENT.sub("", fold(first.get("context"), 80)).lstrip("/ ") if status in states and status not in ("success", "skipped") else "",
            "time": max((stamp(c.get("updated_at")) or 0 for c in checks), default=0) or None}, str(first.get("target_url") or "")


class Forgejo(Plugin):
    id = "forgejo"
    scope = "network"
    name = "forgejo.name"
    description = "forgejo.description"
    icon = "forgejo"
    keywords = ("Gitea", "Forgejo", "Codeberg", "Woodpecker")
    opt_in = True
    on_demand = True
    interval = SHOWN_EVERY
    setup_help = "forgejo.setup"
    settings = [
        field("url", "forgejo.address", required=True, help="forgejo.address_help"),
        field("token", "forgejo.token", kind="secret", required=True, help="forgejo.token_help"),
        field("notify", "forgejo.notify", kind="bool", default=True, help="forgejo.notify_help"),
        field("insecure", "forgejo.self_signed", kind="bool", default=False, advanced=True, help="forgejo.self_signed_help"),
    ]
    widgets = [
        dict(type="forgejo.ci", may=["forgejo.open_item", "forgejo.control"], needs=["url", "token"], label="forgejo.ci_widget", icon="forgejo", w=6, h=5, fields=[
            field("repos", "forgejo.repositories", kind="remote", url="/p/forgejo/repos?q={query}", min_chars=0, multi=True, custom=True,
                  help="forgejo.repositories_help"),
            field("failing_only", "forgejo.failing_only", kind="bool", default=False),
        ]),
        dict(type="forgejo.pulls", may=["forgejo.open_item"], needs=["url", "token"], label="forgejo.pulls_widget", icon="branch", w=5, h=5, fields=[
            field("show", "forgejo.show", kind="select", default="both", choices=[
                ["both", "forgejo.show_both"], ["review", "forgejo.section_review"], ["mine", "forgejo.section_mine"]]),
            field("drafts", "forgejo.show_drafts", kind="bool", default=True),
        ]),
        dict(type="forgejo.inbox", may=["forgejo.open_item", "forgejo.note_read", "forgejo.notes_read"], needs=["url", "token"], label="forgejo.inbox_widget",
             icon="bell", w=5, h=5, fields=[]),
        dict(type="forgejo.issues", may=["forgejo.open_item"], needs=["url", "token"], label="forgejo.issues_widget", icon="target", w=5, h=4, fields=[]),
    ]
    stream_deck_support = {"forgejo.ci": "keys", "forgejo.pulls": "simple", "forgejo.inbox": "keys", "forgejo.issues": "simple"}
    presets = [
        preset("forgejo.ci_tile", "forgejo", "forgejo.ci", w=2, h=2),
        preset("forgejo.pulls_tile", "branch", "forgejo.pulls", w=2, h=2),
        preset("forgejo.failing_repos", "alert", "value", w=2, h=2, label="forgejo.failing_repos", icon="alert", text="{forgejo.red}"),
        preset("forgejo.reviews_waiting", "eye", "value", w=2, h=2, label="forgejo.reviews_waiting", icon="eye", text="{forgejo.to_review}"),
        preset("forgejo.unread", "bell", "value", w=2, h=2, label="forgejo.unread", icon="bell", text="{forgejo.unread}"),
        button("forgejo.open_inbox", "bell", "forgejo.open", page="notifications"),
        button("forgejo.page_pulls", "branch", "forgejo.open", page="pulls"),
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
        self.problem, self.missing, self.refused, self.failures = "setup", "", False, 0
        self.due = self.hold = self.full_due = self.names_due = 0
        self.was_shown = False
        self.user, self.uid, self.public, self.forgejo, self.version, self.locked = "", 0, "", True, (math.inf, 0), set()
        self.plan, self.repos, self.auto, self.quiet = None, {}, set(), {}
        self.interval = SHOWN_EVERY
        self._clear()

    def _clear(self):
        self.counts, self.rows, self.pulls, self.notes, self.issues = {}, {}, {"review": [], "mine": []}, [], []
        self.links, self.seen_ci, self.seen_mine, self.seen_reviews, self.shas = {}, {}, None, None, {}

    def _can(self, what):
        return self.version >= NEEDS[what][0 if self.forgejo else 1]

    def status(self):
        if self.problem:
            key = {"setup": "token" if server_url(self.config.get("url")) else "url", "auth": "token", "scope": "token", "address": "url", "insecure": "url",
                   "redirect": "url", "not_forgejo": "url", "cert": "insecure"}.get(self.problem)
            return ("error", self._message(self.problem, self.missing), key) if key else ("error", self._message(self.problem))
        return ("ok", self.t("forgejo.status_ready" if self._can("rerun") else "forgejo.status_ready_old", user=self.user)) if self.user else None

    def _message(self, kind, text=""):
        if text and kind in ("refused", "scope"):
            return self.t("forgejo.refused_because", why=text) if kind == "refused" else self.t("forgejo.token_misses", scope=text)
        return self.t({"setup": "forgejo.setup", "address": "forgejo.check_the_address", "insecure": "forgejo.use_https", "auth": "forgejo.token_refused",
                       "cert": "forgejo.untrusted_certificate", "redirect": "forgejo.server_redirects", "not_forgejo": "forgejo.not_forgejo",
                       "rate": "forgejo.slow_down", "rights": "forgejo.no_rights", "scope": "forgejo.no_rights", "missing": "forgejo.not_found",
                       "refused": "forgejo.refused"}.get(kind, "forgejo.isnt_answering"))

    # Requests

    def _account(self):
        text, token = str(self.config.get("url") or "").strip(), str(self.config.get("token") or "").strip()
        base = server_url(text)
        if not text or not token:
            raise ForgeError("setup")
        if not base:
            raise ForgeError("insecure" if text.startswith("http://") else "address")
        if self.refused or not TOKEN.fullmatch(token):
            raise ForgeError("auth")
        return base, token

    async def _request(self, method, path, body=None):
        base, token = self._account()
        try:
            # never follow a redirect: it could carry the token to another server
            async with self.http.request(method, f"{base}/api/v1{path}", json=body, allow_redirects=False, timeout=TIMEOUT,
                                         headers={"Authorization": f"token {token}", "Accept": "application/json", "User-Agent": "DashHub"},
                                         ssl=False if self.config.get("insecure") else True) as r:
                status, retry, total = r.status, str(r.headers.get("Retry-After") or ""), str(r.headers.get("X-Total-Count") or "")
                raw = await read_capped(r, MAX_BODY)
        except aiohttp.ClientConnectorCertificateError:
            raise ForgeError("cert") from None
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            raise ForgeError("off") from None
        if status == 401:
            self.refused = True
            raise ForgeError("auth")
        if status == 429:
            raise ForgeError("rate", int(retry) if retry.isdigit() else 60)
        if 300 <= status < 400:
            raise ForgeError("redirect")
        if status >= 500 or len(raw) > MAX_BODY:
            raise ForgeError("server")
        try:
            found = (await asyncio.to_thread(json.loads, raw) if len(raw) > 200_000 else json.loads(raw)) if raw else None
        except ValueError:
            if status == 404:
                raise ForgeError("missing") from None
            if method != "GET" and status < 400:
                return status, None, None
            raise ForgeError("not_forgejo") from None
        if status == 403 and (scope := SCOPE.search(str(inner(found, "message") or ""))):
            raise ForgeError("scope", text=scope[0])
        return status, found, int(total) if total.isdigit() else None

    async def _get(self, path):
        status, found, total = await self._request("GET", path)
        if status >= 400:
            raise ForgeError("rights" if status == 403 else "missing")
        return found, total

    async def _call(self, method, path, body=None):
        try:
            status, found, _ = await self._request(method, path, body)
        except ForgeError as e:
            if e.kind == "scope" and method != "GET":
                self.locked.add(SCOPE.fullmatch(e.text)[1])
                self._publish()
            raise RuntimeError(self._message(e.kind, e.text)) from None
        if status < 400:
            if method != "GET":
                self.due = self.full_due = 0
            return found
        if status in (403, 404):
            raise RuntimeError(self._message("rights" if status == 403 else "missing"))
        raise RuntimeError(self._message("refused", fold(inner(found, "message"), 200)))

    async def _each(self, call, items):
        gate = asyncio.Semaphore(AT_ONCE)

        async def one(item):
            async with gate:
                return await call(item)

        found = await asyncio.gather(*map(one, items), return_exceptions=True)
        for f in found:
            if isinstance(f, BaseException):
                raise f
        return found

    # Reading

    def _repo(self, text):
        text = str(text.get("value") if isinstance(text, dict) else text or "").strip()
        for root in (server_url(self.config.get("url")), self.public):
            if root and text.lower().startswith(root.lower() + "/"):
                text = "/".join(text[len(root) + 1:].split("/")[:2])
        text = text.strip("/").removesuffix(".git")
        return text if REPO.fullmatch(text) else ""

    def _picks(self, w):
        return [n for p in w["repos"] if (n := self._repo(p))] if isinstance(w.get("repos"), list) else []

    def _plan(self):
        picked, auto, tiles = {}, False, list(self.deck_widgets("ci"))
        for w in tiles:
            names = self._picks(w)
            for n in names:
                picked.setdefault(n.lower(), n)
            auto = auto or not names
        return list(picked.values())[:MAX_REPOS], auto or not tiles

    def _shown(self):
        usage = getattr(self.host, "usage", None)
        return usage is None or any(self.deck_widgets()) or usage.reads(self.id, self.id)

    def _wait(self):
        self.interval = max(5, math.ceil(self.due - time.monotonic()))

    async def poll(self):
        now, plan, shown = time.monotonic(), self._plan(), self._shown()
        if now >= self.hold:
            if self.plan is not None and plan != self.plan:
                self.due = self.full_due = self.names_due = 0
            elif shown and not self.was_shown:
                self.due = self.full_due = 0
        if now < self.due:
            self._wait()
            return None
        self.was_shown, full = shown, now >= self.full_due
        every = SHOWN_EVERY if shown else HIDDEN_EVERY
        # Set before the read: a button pressed meanwhile puts them back to 0, and what this read brings is then already old.
        self.due = now + every
        if full:
            self.full_due = now + every - 5
        try:
            self._account()
            if plan != self.plan or now >= self.names_due:
                await self._names(plan)
                self.plan, self.names_due = plan, now + NAMES_EVERY
            await self._read(full)
            self.problem, self.missing, self.failures = None, "", 0
            if self.due and shown and any(r["status"] == "running" for r in self.rows.values()):
                self.due = now + RUNNING_EVERY - 1
        except ForgeError as e:
            self.problem, self.missing = e.kind, e.text
            waits = 3600 if e.kind in SETUP else BACKOFF[min(self.failures, len(BACKOFF) - 1)]
            self.failures += 1
            self.due = self.hold = now + max(waits, min(e.retry, 3600))
            self.full_due = 0
            if e.kind in SETUP or e.kind == "scope":
                self._clear()
        self._wait()
        self._publish()
        return None

    async def _me(self):
        try:
            me, _ = await self._get("/user")
        except ForgeError as e:
            raise ForgeError("not_forgejo") if e.kind == "missing" else e from None
        if not isinstance(inner(me, "id"), int) or not isinstance(me.get("login"), str):
            raise ForgeError("not_forgejo")
        return me

    async def _names(self, plan):
        """What rarely changes: who the token belongs to, the version of the server, the repositories to follow and their default branch."""
        picked, auto = plan
        me = await self._me()
        self.user, self.uid = me["login"][:255], me["id"]
        self.public = str(me.get("html_url") or "").rpartition("/")[0] or server_url(self.config.get("url"))
        try:
            self.forgejo, self.version = server_version(inner((await self._get("/version"))[0], "version"))
        except ForgeError as e:
            if e.kind not in SOFT:
                raise
        latest = [r for r in await self._search() if not r.get("mirror") and not r.get("empty")][:MAX_AUTO] if auto else []
        given = await self._each(self._named, picked)
        self.repos = {}
        for r in (*given, *latest):
            path, ref = str(inner(r, "full_name") or ""), inner(r, "default_branch")
            if REPO.fullmatch(path) and isinstance(ref, str) and ref:
                self.repos.setdefault(path.lower(), {"path": path, "ref": ref[:255], "push": bool(inner(r, "permissions", "push"))})
        self.auto = {str(r.get("full_name")).lower() for r in latest}
        self.rows = {k: {**r, "auto": k in self.auto} for k, r in self.rows.items() if k in self.repos}

    async def _search(self, text=""):
        found, _ = await self._get(f"/repos/search?uid={self.uid}&archived=false&sort=updated&order=desc&limit=50"
                                   + (f"&q={quote(text, safe='')}" if text else ""))
        return rows(inner(found, "data"))

    async def _named(self, path):
        try:
            return (await self._get(f"/repos/{path}"))[0]
        except ForgeError as e:
            if e.kind not in SOFT:
                raise

    async def _read(self, full):
        now, links = time.monotonic(), {} if full else dict(self.links)
        follow = [k for k in self.repos if (now >= self.quiet.get(k, 0) if full else inner(self.rows, k, "status") == "running")]
        lists = dict(zip(LISTS, await self._each(self._get, LISTS.values()))) if full else {}
        await self._each(lambda key: self._read_repo(key, links), follow)
        if full:
            await self._take_lists(lists, links)
        self.links = links
        self.counts.update(red=sum(r["status"] == "failed" for r in self.rows.values()), running=sum(r["status"] == "running" for r in self.rows.values()))
        broken = []
        for key, r in self.rows.items():
            was, self.seen_ci[key] = self.seen_ci.get(key), (self.shas.get(key), r["status"])
            if was and r["status"] == "failed" and was != self.seen_ci[key]:
                broken.append(r)
        if self.config.get("notify", True):
            for r in broken[:3]:
                self.notify(self.t("forgejo.repo_failed", repo=r["repo"].rpartition("/")[2]), " · ".join(filter(None, (r["ref"], r["job"]))), kind="error",
                            actions=[{"do": "forgejo.open_item", "id": r["id"]}])

    async def _checks(self, path, ref):
        """The checks of a commit, whoever ran them: Actions, Woodpecker, Drone. None when it has none."""
        try:
            found, _ = await self._get(f"/repos/{path}/commits/{quote(ref, safe='')}/status?limit=50")
        except ForgeError as e:
            if e.kind in SOFT:
                return None
            raise
        return found if rows(inner(found, "statuses")) and SHA.fullmatch(str(found.get("sha"))) else None

    async def _read_repo(self, key, links):
        repo = self.repos[key]
        try:
            found = await self._checks(repo["path"], repo["ref"])
        except ForgeError as e:
            if e.kind != "server":
                raise
            if f"={key}" in self.links:
                links[f"={key}"] = self.links[f"={key}"]
            return
        if not found:
            self.quiet[key] = time.monotonic() + QUIET
            self.rows.pop(key, None)
            return
        row, target = shape_checks(found)
        self.shas[key] = found["sha"]
        page = self._local(target)
        links[f"={key}"] = page or f"{server_url(self.config.get('url'))}/{repo['path']}/commit/{found['sha']}"
        self.rows[key] = {"id": key, "repo": repo["path"], "ref": fold(repo["ref"], 80), **row, "auto": key in self.auto,
                          "act": repo["push"] and "/actions/runs/" in page}

    def _local(self, url):
        """The same page on the address from the settings. A server behind a proxy can sign its links with another name, and a link
        that leads anywhere else is dropped."""
        url, root = str(url or ""), urlsplit(self.public)
        if url.startswith("/"):
            url = f"{root.scheme}://{root.netloc}{url}"
        path, _, note = url[len(self.public):].partition("#")
        if not url.startswith(self.public + "/") or not WEB_PATH.fullmatch(path) or ".." in path or "//" in path:
            return ""
        return server_url(self.config.get("url")) + path + (f"#{note}" if NOTE.fullmatch(note) else "")

    def _item(self, i, links):
        path, number = str(inner(i, "repository", "full_name") or ""), i.get("number")
        if not REPO.fullmatch(path) or not isinstance(number, int):
            return None
        key = f"{path}#{number}"
        links[f"={key}"] = self._local(i.get("html_url")) or f"{server_url(self.config.get('url'))}/{path}/issues/{number}"
        return {"id": key, "title": fold(i.get("title")) or "…", "updated": stamp(i.get("updated_at"))}

    async def _take_lists(self, lists, links):
        def pulls(name):
            return [{**row, "draft": bool(inner(i, "pull_request", "draft")), "author": fold(inner(i, "user", "login"), 40)}
                    for i in rows(lists[name][0]) if (row := self._item(i, links))]

        review = pulls("review")
        mine = sorted({m["id"]: {**m, "ci": "", "stuck": False} for m in pulls("created") + pulls("assigned")}.values(), key=lambda m: -(m["updated"] or 0))
        heads = dict(zip((m["id"] for m in mine), await self._each(self._detail, mine[:MAX_CHECKED])))
        issues = []
        for i in rows(lists["issues"][0]):
            if row := self._item(i, links):
                due = str(i.get("due_date") or "")[:10]
                issues.append({**row, "due": due if re.fullmatch(r"\d{4}-\d\d-\d\d", due) else ""})
        self.issues = sorted(issues, key=lambda i: (i["due"] or "9999", -(i["updated"] or 0)))[:MAX_ROWS]
        self.notes = [row for n in rows(lists["notes"][0]) if (row := self._note(n, links))]
        self.pulls = {"review": review[:MAX_ROWS], "mine": mine[:MAX_ROWS]}
        total = lambda name, least: max(lists[name][1] or 0, least)  # noqa: E731
        self.counts.update(to_review=total("review", len(review)), mine=max(total("created", 0), total("assigned", 0), len(mine)),
                           failing=sum(m["ci"] == "failed" for m in mine), issues=total("issues", len(issues)), unread=total("notes", len(self.notes)))
        self._announce(review, mine, heads)

    async def _detail(self, m):
        """Fills in what the search leaves out: the checks of the last commit, and whether it can be merged."""
        path, _, number = m["id"].partition("#")
        try:
            found, _ = await self._get(f"/repos/{path}/pulls/{number}")
            sha = str(inner(found, "head", "sha") or "")
            checks = await self._checks(path, sha) if SHA.fullmatch(sha) else None
        except ForgeError as e:
            if e.kind in SOFT or e.kind == "server":
                return None
            raise
        m["stuck"] = inner(found, "mergeable") is False and not m["draft"]
        m["ci"] = shape_checks(checks)[0]["status"] if checks else ""
        return sha, m["ci"]

    def _note(self, n, links):
        nid, about = n.get("id"), n.get("subject") if isinstance(n.get("subject"), dict) else {}
        if not isinstance(nid, int):
            return None
        page = self._local(about.get("latest_comment_html_url")) or self._local(about.get("html_url"))
        if page:
            links[f"=note/{nid}"] = page
        repo, kind = str(inner(n, "repository", "full_name") or "")[:200], str(about.get("type") or "").lower()
        return {"id": f"note/{nid}", "title": fold(about.get("title")) or repo or "…", "kind": kind if kind in KIND_ICONS else "repository", "repo": repo,
                "time": stamp(n.get("updated_at")), "link": bool(page)}

    def _announce(self, review, mine, heads):
        first, seen = self.seen_reviews is None, self.seen_reviews or {}
        fresh = [r for r in review if not first and r["id"] not in seen]
        failed = [m for m in mine if not first and m["ci"] == "failed" and self.seen_mine.get(m["id"]) not in (None, heads.get(m["id"]))]
        # What already failed or waited when DashHub started gets no banner. Past ones are kept while the list is cut, as one can climb back into it.
        kept = seen if self.counts["to_review"] > len(review) else {}
        self.seen_reviews = dict.fromkeys(list({**kept, **dict.fromkeys(r["id"] for r in review)})[-SEEN:])
        self.seen_mine = {k: v or self.seen_mine and self.seen_mine.get(k) for k, v in heads.items()}
        if not self.config.get("notify", True):
            return
        for items, one, many, kind in ((failed, "forgejo.pull_failed", "forgejo.pulls_failed", "error"),
                                       (fresh, "forgejo.review_requested", "forgejo.reviews_requested", "attention")):
            if len(items) == 1:
                self.notify(self.t(one), f"{items[0]['title']} · {items[0]['id']}", kind=kind, actions=[{"do": "forgejo.open_item", "id": items[0]["id"]}])
            elif items:
                self.notify(self.t(many, n=len(items)), ", ".join(i["title"] for i in items[:3]), kind=kind)

    def _publish(self):
        blank = {"red": 0, "running": 0, "to_review": 0, "mine": 0, "failing": 0, "issues": 0, "unread": 0}
        self.publish({"connected": self.problem is None or bool(self.counts), "problem": self.problem or "", "mark": "notification" not in self.locked,
                      **{what: self._can(what) and "repository" not in self.locked for what in NEEDS}, **blank, **self.counts})
        self.publish(sorted(self.rows.values(), key=lambda r: (RANK[r["status"]], -(r["time"] or 0))), part="ci")
        self.publish(self.pulls, part="pulls")
        self.publish(self.notes, part="inbox")
        self.publish(self.issues, part="issues")

    # Pickers

    def routes(self):
        return [("GET", "repos", self.repos_route), ("GET", "branches", self.branches_route), ("GET", "workflows", self.workflows_route)]

    async def _list(self, request, read):
        if request.get("role") == "view":
            raise web.HTTPForbidden()
        try:
            return web.json_response(await read(self._repo(request.query.get("repository")), str(request.query.get("q") or "").strip()[:100]))
        except ForgeError as e:
            if e.kind in SOFT:
                return web.json_response([])
            raise web.HTTPBadGateway(text=self._message(e.kind, e.text)) from None

    async def repos_route(self, request):
        async def read(_, search):
            self.uid = self.uid or (await self._me())["id"]
            return [{"value": r["full_name"], "label": r["full_name"], "icon": "lock" if r.get("private") else "forgejo"}
                    for r in await self._search(search) if REPO.fullmatch(str(r.get("full_name") or ""))]
        return await self._list(request, read)

    async def branches_route(self, request):
        async def read(path, search):
            found = rows((await self._get(f"/repos/{path}/branches?limit=50"))[0]) if path else []
            names = [b["name"] for b in found if isinstance(b.get("name"), str) and search.lower() in b["name"].lower()]
            main = inner(self.repos, path.lower(), "ref")
            return [{"value": n, "label": n, "icon": "branch"} for n in sorted(names, key=lambda n: n != main)]
        return await self._list(request, read)

    async def workflows_route(self, request):
        async def read(path, search):
            for folder in FOLDERS if path else ():
                try:
                    found, _ = await self._get(f"/repos/{path}/contents/{folder}")
                except ForgeError as e:
                    if e.kind != "missing":
                        raise
                    continue
                if names := [f["name"] for f in rows(found) if WORKFLOW.fullmatch(str(f.get("name") or ""))]:
                    return [{"value": n, "label": n, "icon": "play"} for n in names if search.lower() in n.lower()]
            return []
        return await self._list(request, read)

    # Actions

    @action("open_item", "forgejo.open_item", hidden=True, fields=[field("id", "forgejo.item")])
    async def open_item(self, id=""):
        link = self.links.get(f"={id}")
        if not link:
            raise RuntimeError(self.t("forgejo.item_gone"))
        await asyncio.to_thread(open_url, link)

    @action("open", "forgejo.open", icon="external", fields=[
        field("page", "forgejo.page", kind="select", default="notifications", choices=[
            ["notifications", "forgejo.inbox_widget"], ["pulls", "forgejo.page_pulls"], ["reviews", "forgejo.page_reviews"],
            ["issues", "forgejo.page_issues"], ["actions", "forgejo.page_actions"], ["repository", "forgejo.page_repository"]]),
        {**PICKED, "when": "page=actions|repository"},
    ])
    async def open(self, page="notifications", repository=""):
        base, path = server_url(self.config.get("url")), self._repo(repository)
        if not base:
            raise RuntimeError(self._message("address"))
        if page in REPO_PAGES and not path or page not in {**PAGES, **REPO_PAGES}:
            raise RuntimeError(self.t("forgejo.repository_help"))
        await asyncio.to_thread(open_url, f"{base}/{path + REPO_PAGES[page] if page in REPO_PAGES else PAGES[page]}")

    async def _ref(self, repository, branch):
        path = self._repo(repository)
        if not path:
            raise RuntimeError(self.t("forgejo.repository_help"))
        ref = str(branch or "").strip()[:255] or inner(self.repos, path.lower(), "ref")
        return path, ref or inner(await self._call("GET", f"/repos/{path}"), "default_branch") or "main"

    async def _steer(self, path, ref, sha, what):
        if not self._can(what):
            raise RuntimeError(self.t(f"forgejo.{what}_too_old"))
        found = rows(inner(await self._call("GET", f"/repos/{path}/actions/runs?head_sha={sha}&limit=50"), "workflow_runs"))
        latest = {}
        for r in sorted((r for r in found if isinstance(r.get("id"), int)), key=lambda r: -r["id"]):
            latest.setdefault((r.get("workflow_id") or r.get("path"), r.get("event")), r)
        wanted = FAILED_RUNS if what == "rerun" else LIVE_RUNS
        runs = [(r["id"], how) for r in latest.values() if (how := r.get("conclusion") or r.get("status")) in wanted]
        if not runs:
            raise RuntimeError(self.t("forgejo.nothing_failed" if what == "rerun" else "forgejo.nothing_running", branch=ref))
        for run, how in runs[:MAX_RUNS]:
            await self._call("POST", f"/repos/{path}/actions/runs/{run}/" + ("rerun-failed-jobs" if how == "failure" and not self.forgejo else what))

    async def _steer_branch(self, repository, branch, what):
        path, ref = await self._ref(repository, branch)
        sha = inner(await self._call("GET", f"/repos/{path}/commits/{quote(ref, safe='')}/status?limit=1"), "sha")
        if not SHA.fullmatch(str(sha)):
            raise RuntimeError(self.t("forgejo.nothing_failed" if what == "rerun" else "forgejo.nothing_running", branch=ref))
        await self._steer(path, ref, sha, what)

    @action("rerun", "forgejo.rerun", icon="refresh", short="forgejo.rerun_short", fields=[{**PICKED, "required": True}, BRANCH])
    async def rerun(self, repository="", branch=""):
        await self._steer_branch(repository, branch, "rerun")

    @action("cancel", "forgejo.cancel", icon="stop", short="forgejo.cancel_short", fields=[{**PICKED, "required": True}, BRANCH])
    async def cancel(self, repository="", branch=""):
        await self._steer_branch(repository, branch, "cancel")

    @action("run", "forgejo.run", icon="play", short="forgejo.run_short", fields=[
        {**PICKED, "required": True},
        field("workflow", "forgejo.workflow", kind="remote", url="/p/forgejo/workflows?repository={repository}&q={query}", min_chars=0, custom=True,
              required=True, help="forgejo.workflow_help"),
        BRANCH, field("inputs", "forgejo.inputs", kind="list", help="forgejo.inputs_help")])
    async def run(self, repository="", workflow="", branch="", inputs=None):
        name = str(workflow or "").strip()
        if not WORKFLOW.fullmatch(name):
            raise RuntimeError(self.t("forgejo.workflow_help"))
        given = {}
        for item in inputs if isinstance(inputs, list) else []:
            key, equals, value = str(item).partition("=")
            if not equals or not INPUT.fullmatch(key.strip()):
                raise RuntimeError(self.t("forgejo.inputs_help"))
            given[key.strip()] = value.strip()
        path, ref = await self._ref(repository, branch)
        await self._call("POST", f"/repos/{path}/actions/workflows/{name}/dispatches", {"ref": ref, "inputs": given})
        self.quiet.pop(path.lower(), None)

    @action("control", "forgejo.control", hidden=True, fields=[
        field("id", "forgejo.item"),
        field("what", "forgejo.control", kind="select", default="rerun", choices=[["rerun", "forgejo.rerun_short"], ["cancel", "forgejo.cancel_short"]])])
    async def control(self, id="", what="rerun"):
        row = self.rows.get(str(id))
        if row is None or what not in NEEDS:
            raise RuntimeError(self.t("forgejo.item_gone"))
        await self._steer(row["repo"], row["ref"], self.shas[row["id"]], what)

    @action("note_read", "forgejo.note_read", hidden=True, fields=[field("id", "forgejo.item")])
    async def note_read(self, id=""):
        nid = str(id).removeprefix("note/")
        if not nid.isdigit():
            raise RuntimeError(self.t("forgejo.item_gone"))
        await self._call("PATCH", f"/notifications/threads/{nid}")
        if any(n["id"] == f"note/{nid}" for n in self.notes):
            self.notes = [n for n in self.notes if n["id"] != f"note/{nid}"]
            self.counts["unread"] = max(0, self.counts.get("unread", 1) - 1)
            self._publish()

    @action("notes_read", "forgejo.notes_read", icon="check", short="forgejo.notes_read_short")
    async def notes_read(self):
        await self._call("PUT", "/notifications")
        self.notes, self.counts["unread"] = [], 0
        self._publish()

    def stream_deck(self, w, wide, high):
        s, keys, kind = self.host.state.get("forgejo") or {}, wide * high, w.get("type")
        short = lambda path: str(path).rpartition("/")[2]  # noqa: E731
        if not s.get("connected"):
            return keyart.away("forgejo")
        if kind == "forgejo.ci":
            picked = {n.lower() for n in self._picks(w)}
            shown = [r for r in self.host.state.get("forgejo_ci") or [] if (r["id"] in picked if picked else r["auto"])
                     and (not w.get("failing_only") or r["status"] == "failed")]
            return {"faces": [{"t": "words", "text": short(r["repo"]), "top": r["job"] or r["ref"], "icon": CI_ICONS.get(r["status"]),
                               "fill": keyart.ALERT if r["status"] == "failed" else None,
                               "do": [{"do": "forgejo.control", "id": r["id"], "what": "rerun"}] if r["status"] == "failed" and r["act"] and s.get("rerun") else None}
                              for r in shown[:keys]]} if shown else keyart.away("check" if self.rows else "forgejo")
        if kind == "forgejo.inbox":
            return {"faces": [keyart.big(str(s["unread"]), icon="bell")] + [
                {"t": "words", "text": n["title"], "top": short(n["repo"]), "icon": KIND_ICONS[n["kind"]],
                 "do": [{"do": "forgejo.note_read", "id": n["id"]}] if s.get("mark") else None} for n in self.notes[:keys - 1]]}
        if kind == "forgejo.issues":
            return {"faces": [keyart.big(str(s["issues"]), icon="target")] + [
                {"t": "words", "text": i["title"], "top": "#" + i["id"].rpartition("#")[2], "icon": "target"} for i in self.issues[:keys - 1]]}
        shown = [("eye", s["to_review"], "review")] * (w.get("show") != "mine") + [("branch", s["mine"], "mine")] * (w.get("show") != "review")
        listed = [(m, icon) for icon, _, part in shown for m in self.pulls[part] if w.get("drafts", True) or not m["draft"]]
        return {"faces": [keyart.big(str(n), icon=icon) for icon, n, _ in shown][:keys] + [
            {"t": "words", "text": m["title"], "top": "#" + m["id"].rpartition("#")[2], "icon": CI_ICONS.get(m.get("ci"), icon),
             "fill": keyart.ALERT if m.get("ci") == "failed" else None} for m, icon in listed]}

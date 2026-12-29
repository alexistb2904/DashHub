"""GitHub: your open pull requests with their review state and CI, the reviews asked of you, the issues assigned to you,
the CI of your repositories' default branches, your unread notifications and your contributions.

Reads, and writes only when a button asks: re-run a failed CI, start a workflow, mark notifications as read.
Signs in with the GitHub CLI's token (read once with `gh auth token`) or a personal access token from the
settings. Each read (every 3 minutes by default) is one GraphQL request and one REST request for the notifications
(answered from GitHub's cache with If-Modified-Since). Optional star counts of public repositories, every 20 minutes.
The token only ever goes in the Authorization header, to the API address in the settings, and never to the screens or the log.
"""

import asyncio
import json
import math
import os
import re
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote, urlsplit

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.platform import xdg
from dashhub.api import Plugin, action, button, field, preset

API = "https://api.github.com"
INTERVAL = 180
MIN_INTERVAL = 60
BACKOFF = (300, 600, 900)
GH_RETRY = 300  # a GitHub CLI that isn't signed in (yet) is asked again this often
GH_TIMEOUT = 10
STARS_EVERY = 1200
MAX_STARS = 8
STARS_DAYS = 8
MAX_TITLE = 200
LOW = 5  # requests left before DashHub waits for GitHub's reset time
TOKEN = re.compile(r"[A-Za-z0-9_]{20,255}")
REPO = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}/[A-Za-z0-9._-]{1,100}")
PULL_PATH = re.compile(r"/[^/]+/[^/]+/(?:pull|issues)/\d+")
SUBJECT = re.compile(r"/repos/([^/]+/[^/]+)/(pulls|issues|commits)/(\w+)$")
MAX_PINS = 12
MAX_NOTES = 20
MAX_DAYS = 371
LOOPBACK = {"127.0.0.1", "::1", "localhost"}
REVIEW = {"APPROVED": "approved", "CHANGES_REQUESTED": "changes", "REVIEW_REQUIRED": "required"}
CI = {"SUCCESS": "success", "FAILURE": "failure", "ERROR": "failure", "PENDING": "pending", "EXPECTED": "pending"}
PULL = "number title url updatedAt repository { nameWithOwner }"
BRANCH = ("nameWithOwner isArchived isPrivate pushedAt defaultBranchRef { name target { ... on Commit { "
          "messageHeadline committedDate statusCheckRollup { state } } } }")
QUERY = """query {
  viewer {
    pullRequests(states: OPEN, first: 10, orderBy: {field: UPDATED_AT, direction: DESC}) {
      totalCount
      nodes { %(pull)s isDraft reviewDecision commits(last: 1) { nodes { commit { statusCheckRollup { state } } } } }
    }
    repositories(first: 12, isFork: false, affiliations: [OWNER, COLLABORATOR], orderBy: {field: PUSHED_AT, direction: DESC}) {
      nodes { %(branch)s }
    }
    contributionsCollection { contributionCalendar { totalContributions weeks { contributionDays { contributionCount date } } } }
  }
  search(query: "is:pr is:open archived:false review-requested:@me", type: ISSUE, first: 10) {
    issueCount
    nodes { ... on PullRequest { %(pull)s isDraft author { login } } }
  }
  assigned: search(query: "is:issue is:open archived:false assignee:@me sort:updated-desc", type: ISSUE, first: 10) {
    issueCount
    nodes { ... on Issue { %(pull)s } }
  }
%(pins)s}"""
PR_BLANK = {"connected": False, "prs": [], "review_requests": [], "issues": [], "branches": [], "inbox": [], "activity": None,
            "mine": 0, "failing": 0, "to_review": 0, "assigned": 0, "red": 0, "streak": None, "contributions_today": None,
            "unread": None, "unread_more": False}
BLANK = {**PR_BLANK, "stars": [], "repos": {}}
FEEDS = {"actions": "actions/runs", "commits": "commits", "pulls": "pulls", "issues": "issues", "releases": "releases"}
REPOSITORY = field("repository", "github.repository", kind="remote", url="/p/github/repos", custom=True, help="github.repository_help")
# Notification reasons where you take part, as GitHub's own "participating" filter counts them.
PARTICIPATING = {"assign", "author", "comment", "manual", "mention", "review_requested", "team_mention"}
CI_ICONS = {"failure": "alert", "pending": "timer", "success": "check"}
NOTE_ICONS = {"PullRequest": "branch", "Issue": "target", "Release": "rocket", "Discussion": "chat", "CheckSuite": "pulse", "Commit": "pulse",
              "RepositoryVulnerabilityAlert": "shield", "RepositoryDependabotAlertsThread": "shield"}
SHOW = {"both": ("mine", "review"), "mine": ("mine",), "review": ("review",), "issues": ("issues",), "all": ("mine", "review", "issues")}
PAGES = {"notifications": "notifications", "pulls": "pulls", "reviews": "pulls/review-requested", "issues": "issues/assigned"}
PROBLEMS = {
    "address": "github.status_bad_address", "no_auth": "github.status_setup", "gh_signed_out": "github.status_gh_signed_out",
    "gh_timeout": "github.status_gh_timeout", "bad_token": "github.status_bad_token", "refused": "github.status_refused",
    "rate": "github.status_rate_limited", "offline": "github.status_offline",
}


def open_url(url):
    if sys.platform == "win32":
        os.startfile(url)
    else:
        xdg.spawn(["open" if sys.platform == "darwin" else "xdg-open", url])


def today():
    return date.today()


def fold(text, limit=MAX_TITLE):
    text = re.sub(r"[\s\x00-\x1f\x7f]+", " ", str(text or "")).strip()
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def api_base(text):
    """The REST base address, or None. https only, except on this PC (a test server, a local proxy)."""
    text = str(text or "").strip().rstrip("/") or API
    try:
        parts = urlsplit(text)
        host = parts.hostname
    except ValueError:
        return None
    if not host or parts.username or parts.password or parts.query or parts.fragment:
        return None
    if parts.scheme != "https" and not (parts.scheme == "http" and host in LOOPBACK):
        return None
    return text


def graphql_url(base):
    # api.github.com/graphql; GitHub Enterprise: https://HOST/api/v3 -> https://HOST/api/graphql
    return base[:-len("/v3")] + "/graphql" if base.endswith("/api/v3") else base + "/graphql"


def web_host(base):
    host = urlsplit(base).hostname
    return "github.com" if host == "api.github.com" else host


def pull_link(url, host):
    """Only an https link to a pull request on the GitHub the API belongs to: anything else is never opened."""
    try:
        parts = urlsplit(str(url or ""))
        ok = parts.scheme == "https" and (parts.hostname or "").lower() == host and parts.port is None and not parts.username \
            and not parts.query and PULL_PATH.fullmatch(parts.path)
    except ValueError:
        return None
    return url if ok else None


def stamp(text):
    try:
        return int(datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


def repo_name(text):
    s = str(text or "").strip()
    for prefix in ("https://github.com/", "http://github.com/", "github.com/"):
        if s.lower().startswith(prefix):
            s = s[len(prefix):]
            break
    s = s.rstrip("/")
    s = s[:-4] if s.lower().endswith(".git") else s
    return s if REPO.fullmatch(s) and s.split("/")[1] not in (".", "..") else None


def gh_path():
    found = xdg.which("gh")
    if found or sys.platform != "win32":
        return found
    for root in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("LOCALAPPDATA")):
        exe = Path(root or "") / "GitHub CLI" / "gh.exe"
        if root and exe.is_file():
            return str(exe)
    return None


# The editor asks at each change while GitHub is off, and searching the whole PATH takes up to 50 ms.
@lru_cache(maxsize=1)
def gh_seen(minute):
    return gh_path()


async def gh_token(host):
    """The token the GitHub CLI signed in with, and None, or None and the reason. Its output never reaches the log."""
    exe = gh_path()
    if not exe:
        return None, "no_auth"
    args = [exe, "auth", "token"] + ([] if host == "github.com" else ["--hostname", host])
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    try:
        proc = await asyncio.create_subprocess_exec(*args, env=xdg.clean_env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                                    stderr=subprocess.DEVNULL, creationflags=flags)
    except OSError:
        return None, "no_auth"
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), GH_TIMEOUT)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return None, "gh_timeout"
    token = out.decode(errors="replace").strip()
    if proc.returncode or not TOKEN.fullmatch(token):
        return None, "gh_signed_out"
    return token, None


def calendar(data):
    """The contribution calendar for the heatmap: counts from a Sunday on (-1 pads the first week), the year's total,
    today's count, the last 7 days and the streak of days with at least one contribution, up to today or yesterday."""
    if not isinstance(data, dict):
        return None
    days = sorted(((d.get("date"), d.get("contributionCount")) for w in data.get("weeks") or [] if isinstance(w, dict)
                   for d in w.get("contributionDays") or [] if isinstance(d, dict)
                   and isinstance(d.get("date"), str) and isinstance(d.get("contributionCount"), int)))[-MAX_DAYS:]
    if not days:
        return None
    try:
        first = date.fromisoformat(days[0][0])
    except ValueError:
        return None
    counts = [n for _, n in days]
    pad = (first.weekday() + 1) % 7
    streak = 0
    for n in reversed(counts[:-1] if counts[-1] == 0 else counts):
        if not n:
            break
        streak += 1
    total = data.get("totalContributions")
    return {"start": (first - timedelta(days=pad)).isoformat(), "days": [-1] * pad + counts, "today": counts[-1],
            "week": sum(counts[-7:]), "streak": streak, "total": total if isinstance(total, int) else sum(counts)}


class GitHubError(Exception):
    def __init__(self, code, retry=None):
        super().__init__(code)
        self.code, self.retry = code, retry


class GitHub(Plugin):
    id = "github"
    scope = "network"
    name = "github.name"
    description = "github.description"
    icon = "github"
    opt_in = True
    on_demand = True
    interval = INTERVAL
    setup_help = "github.repository_permissions"
    settings = [
        field("token", "github.token", kind="secret", help="github.token_help"),
        field("notify", "github.notify", kind="bool", default=True, help="github.notify_help"),
        field("stars", "github.stars", kind="list", help="github.stars_help"),
        field("every", "github.every", kind="number", default=INTERVAL, advanced=True, help="github.every_help"),
        field("api", "github.api", default=API, advanced=True, help="github.api_help"),
    ]
    widgets = [
        dict(type="github.prs", may=["github.open_pr"], needs=["token"], label="github.prs_widget", icon="branch", w=4, h=4, fields=[
            field("show", "github.show", kind="select", default="both", choices=[
                ["both", "github.show_both"], ["mine", "github.section_mine"], ["review", "github.section_review"],
                ["issues", "github.section_issues"], ["all", "github.show_all"]]),
            field("drafts", "github.show_drafts", kind="bool", default=True),
            field("repo", "github.show_repo", kind="bool", default=True),
        ]),
        dict(type="github.stars", may=[], needs=[], label="github.stars_widget", icon="star", w=4, h=2, fields=[REPOSITORY]),
        dict(type="github.repository", may=["github.open_item", "github.rerun_run"], needs=["token"], label="github.repository_widget",
             icon="branch", w=6, h=4, fields=[
                 REPOSITORY, field("feed", "github.feed", kind="select", default="actions",
                                   choices=[[key, f"github.feed_{key}"] for key in FEEDS]),
                 field("active_only", "github.active_only", kind="bool", default=False),
             ]),
        dict(type="github.ci", may=["github.open_item", "github.rerun"], needs=["token"], label="github.ci_widget", icon="pulse", w=6, h=4, fields=[
            field("repos", "github.ci_repos", kind="remote", url="/p/github/repos", multi=True, custom=True, help="github.ci_repos_help"),
            field("failing_only", "github.failing_only", kind="bool", default=False),
        ]),
        dict(type="github.inbox", may=["github.open_item", "github.mark_read", "github.read_thread"], needs=["token"], label="github.inbox_widget", icon="bell", w=6, h=4, fields=[
            field("participating", "github.participating", kind="bool", default=False, help="github.participating_help"),
        ]),
        dict(type="github.activity", may=[], needs=["token"], label="github.activity_widget", icon="fire", w=8, h=3, fields=[]),
    ]
    stream_deck_support = {"github.prs": "simple", "github.stars": "simple", "github.repository": "keys", "github.ci": "keys", "github.inbox": "keys",
                           "github.activity": "simple"}
    presets = [
        preset("github.counts_tile", "branch", "github.prs", w=2, h=2),
        preset("github.failing_ci", "alert", "value", w=2, h=2, label="github.failing_ci", icon="alert", text="{github.failing}"),
        preset("github.reviews_waiting", "eye", "value", w=2, h=2, label="github.reviews_waiting", icon="eye", text="{github.to_review}"),
        preset("github.unread_notifications", "bell", "value", w=2, h=2, label="github.unread_notifications", icon="bell", text="{github.unread}"),
        preset("github.assigned_issues", "target", "value", w=2, h=2, label="github.assigned_issues", icon="target", text="{github.assigned}"),
        preset("github.red_branches", "pulse", "value", w=2, h=2, label="github.red_branches", icon="pulse", text="{github.red}"),
        preset("github.streak", "fire", "value", w=2, h=2, label="github.streak", icon="fire", text="{github.streak}"),
        preset("github.contributions_today", "chart", "value", w=2, h=2, label="github.contributions_today", icon="chart",
               text="{github.contributions_today}"),
        button("github.open_notifications", "bell", "github.open", page="notifications"),
        button("github.open_pulls", "branch", "github.open", page="pulls"),
        button("github.open_reviews", "eye", "github.open", page="reviews"),
        button("github.mark_all_read", "check", "github.mark_read"),
    ]

    async def start(self):
        self._reset()
        self.publish(dict(self.view))

    async def configure(self):
        self._reset()
        self.publish(dict(self.view))

    def missing_settings(self):
        if getattr(self, "token", None) or (not getattr(self, "problem", None) and gh_seen(time.monotonic() // 60)):
            return []
        return super().missing_settings()

    def wanted(self):
        return bool(self.config.get("notify", True))

    def _reset(self):
        self.view = dict(BLANK)
        self.view["stars"] = [{"repo": r, "stars": None, "today": None, "error": None} for r in self._repos()]
        self.token, self.refused_token = None, None
        self.problem, self.failures, self.due, self.gh_due, self.stars_due = None, 0, 0, 0, 0
        self.rate_until = 0
        self.links, self.seen_ci, self.seen_reviews, self.seen_branches = {}, None, set(), {}
        self.pins = []
        self.repo_list, self.repo_list_at = [], -math.inf
        self.repo_cache = {}
        self.repo_targets = {}
        self.star_targets = self._repos()
        self.modified = None
        try:
            self.interval = max(MIN_INTERVAL, int(float(self.config.get("every") or INTERVAL)))
        except (TypeError, ValueError):
            self.interval = INTERVAL

    def status(self):
        if not self.problem:
            return None
        return self.t(PROBLEMS.get(self.problem, "github.status_error"), code=self.problem)

    def redact(self, key, value):
        # View-only screens can't open a pull request: they get no links.
        if key == "github" and isinstance(value, dict):
            def strip(items):
                return [{**p, "url": ""} for p in items or []]
            return {**value, "prs": strip(value.get("prs")), "review_requests": strip(value.get("review_requests")),
                    "issues": strip(value.get("issues")), "branches": strip(value.get("branches")), "inbox": strip(value.get("inbox")),
                    "repos": {k: {**feed, "items": strip(feed["items"])} for k, feed in value.get("repos", {}).items()}}
        return value

    @staticmethod
    def _star_names(items):
        names = {}
        for item in items:
            name = repo_name(item)
            if name:
                names.setdefault(name.lower(), name)
                if len(names) == MAX_STARS:
                    break
        return names

    def _repos(self):
        defaults = self._star_names(self.config.get("stars") or [])
        picked = self._star_names(w.get("repository") for w in self.deck_widgets("stars"))
        return list({**picked, **defaults}.values())

    def _pins(self):
        names = {}
        for w in self.deck_widgets("ci"):
            repos = w.get("repos")
            for item in repos if isinstance(repos, list) else []:
                name = repo_name(item)
                if name:
                    names.setdefault(name.lower(), name)
        return list(names.values())[:MAX_PINS]

    def _feeds(self):
        targets = {}
        for w in self.deck_widgets("repository"):
            repo = repo_name(w.get("repository"))
            feed = w.get("feed", "actions")
            if repo and isinstance(feed, str) and feed in FEEDS:
                targets[(repo.lower(), feed)] = repo
        return dict(list(targets.items())[:12])

    async def _repository(self, base, token, targets):
        results = {}
        self.repo_cache = {k: v for k, v in self.repo_cache.items() if k in targets}
        for key, repo in targets.items():
            path = FEEDS[key[1]]
            query = "per_page=15" + ("&state=open" if path in ("issues", "pulls") else "&exclude_pull_requests=true" if path == "actions/runs" else "")
            etag, items = self.repo_cache.get(key, (None, []))
            try:
                status, headers, body = await self._request("GET", f"{base}/repos/{quote(repo, safe='/')}/{path}?{query}",
                                                            token, headers={"If-None-Match": etag} if etag else {})
                if status == 200:
                    rows = body.get("workflow_runs", []) if path == "actions/runs" and isinstance(body, dict) else body
                    items = [row for item in (rows if isinstance(rows, list) else [])
                             if (row := self._item(item, key[1], repo, web_host(base)))]
                    self.repo_cache[key] = headers.get("ETag"), items
                elif status != 304:
                    self.repo_cache.pop(key, None)
                    results["/".join(key)] = {"items": [], "error": True}
                    continue
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
                results["/".join(key)] = {"items": items, "error": True}
                continue
            results["/".join(key)] = {"items": items, "error": False}
        self.view["repos"] = results

    def _item(self, item, feed, repo, host):
        if not isinstance(item, dict) or (feed == "issues" and "pull_request" in item):
            return None
        identifier = item.get("sha") if feed == "commits" else item.get("id")
        if not identifier:
            return None
        title = item.get("display_title") or item.get("title") or item.get("name") or item.get("tag_name")
        detail = item.get("head_branch") or ""
        status = "none"
        if feed == "commits":
            message = (item.get("commit") or {}).get("message") or ""
            title, detail = message.splitlines()[0] if message else identifier, identifier[:7]
        elif feed == "actions":
            status = ("pending" if item.get("status") != "completed" else
                      "success" if item.get("conclusion") == "success" else
                      "failure" if item.get("conclusion") in ("failure", "timed_out", "action_required") else "none")
        url = str(item.get("html_url") or "")
        try:
            parts = urlsplit(url)
            prefix = {"actions": "actions/runs", "commits": "commit", "pulls": "pull", "issues": "issues", "releases": "releases/tag"}[feed]
            allowed = (parts.scheme == "https" and parts.hostname == host and parts.port is None and not parts.username and
                       not parts.query and not parts.fragment and parts.path.lower().startswith(f"/{repo.lower()}/{prefix}/"))
        except ValueError:
            allowed = False
        return {"id": f"{repo.lower()}/{feed}/{identifier}", "title": fold(title) or "…",
                "detail": fold(detail, 80), "status": status, "url": url if allowed else ""}

    async def _auth(self, now):
        base = api_base(self.config.get("api"))
        if not base:
            self.problem = "address"
            return None
        if self.token:
            return self.token
        typed = str(self.config.get("token") or "").strip()
        if typed:
            if not TOKEN.fullmatch(typed):
                self.problem = "bad_token"
                return None
            if typed == self.refused_token:
                self.problem = "refused"
                return None
            self.token = typed
            return typed
        if now < self.gh_due:
            return None
        self.gh_due = now + GH_RETRY
        token, why = await gh_token(web_host(base))
        if token and token == self.refused_token:
            self.problem = "refused"
            return None
        if not token:
            self.problem = why
            return None
        self.token = token
        return token

    def _headers(self, token):
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "DashHub"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    async def _request(self, method, url, token, json=None, headers=None):
        """(status, headers, body). Raises GitHubError for a refused token and a rate limit."""
        async with self.http.request(method, url, json=json, headers={**self._headers(token), **(headers or {})},
                                     allow_redirects=False) as r:
            status, h = r.status, r.headers
            body = await r.json(content_type=None) if status not in (204, 304) else None
        remaining, reset = h.get("X-RateLimit-Remaining"), h.get("X-RateLimit-Reset")
        wait = None
        if str(h.get("Retry-After") or "").isdigit():
            wait = int(h["Retry-After"])
        elif str(remaining or "").isdigit() and int(remaining) <= LOW and str(reset or "").isdigit():
            wait = max(0, int(reset) - int(time.time())) + 1
        if status == 401:
            raise GitHubError("auth")
        if status in (403, 429) and (wait is not None or status == 429):
            raise GitHubError("rate", wait)
        if wait is not None:
            # still answered, but nearly out of requests: the next read waits for GitHub's reset
            self.rate_until = time.monotonic() + min(wait, 3600)
            self.due = max(self.due, self.rate_until)
        return status, h, body

    async def _graphql(self, base, token):
        # repo_name() only lets letters, digits, - . _ through, and json.dumps quotes them: nothing else reaches the query
        pins = "".join(f"  p{i}: repository(owner: {json.dumps(r.split('/')[0])}, name: {json.dumps(r.split('/')[1])}) {{ {BRANCH} }}\n"
                       for i, r in enumerate(self.pins))
        query = QUERY % {"pull": PULL, "branch": BRANCH, "pins": pins}
        status, _, body = await self._request("POST", graphql_url(base), token, json={"query": query})
        if status != 200:
            raise GitHubError(f"http_{status}")
        data = (body or {}).get("data") if isinstance(body, dict) else None
        if not isinstance(data, dict) or not isinstance(data.get("viewer"), dict):
            raise GitHubError("graphql")
        return data

    async def _unread(self, base, token):
        """(count, more, threads), from GitHub's cache when nothing changed. Fine-grained tokens can't read notifications: (None, False, [])."""
        kept = self.view.get("unread"), self.view.get("unread_more", False), self.view.get("inbox") or []
        if time.monotonic() < self.rate_until:
            return kept
        headers = {"If-Modified-Since": self.modified} if self.modified else {}
        try:
            status, h, body = await self._request("GET", base + "/notifications?per_page=50", token, headers=headers)
        except GitHubError as e:
            if e.code == "auth":
                raise
            return kept
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            return kept
        if status == 304:
            return kept
        if status != 200 or not isinstance(body, list):
            self.modified = None
            return None, False, []
        self.modified = h.get("Last-Modified")
        threads = [note for n in body if (note := self._note(n, web_host(base)))][:MAX_NOTES]
        return len(body), 'rel="next"' in (h.get("Link") or ""), threads

    @staticmethod
    def _note(n, host):
        """One notification thread, with a web link built from its repository and subject, never taken from the answer as is."""
        if not isinstance(n, dict) or not str(n.get("id") or "").isdigit():
            return None
        subject = n.get("subject") or {}
        repo = (n.get("repository") or {}).get("full_name")
        if not isinstance(repo, str) or not REPO.fullmatch(repo):
            return None
        kind = str(subject.get("type") or "")
        match = SUBJECT.search(urlsplit(str(subject.get("url") or "")).path)
        if match and match.group(1).lower() == repo.lower():
            path = {"pulls": "pull", "issues": "issues", "commits": "commit"}[match.group(2)] + "/" + match.group(3)
        else:
            path = {"Release": "releases", "CheckSuite": "actions", "Discussion": "discussions"}.get(kind, "")
        return {"id": f"note/{n['id']}", "title": fold(subject.get("title")) or "…", "repo": repo, "type": kind[:40],
                "reason": str(n.get("reason") or "")[:40], "updated": stamp(n.get("updated_at")),
                "url": f"https://{host}/{repo}" + (f"/{path}" if path else "")}

    async def _read(self, base, token):
        data = await self._graphql(base, token)
        host = web_host(base)
        links, prs, reviews = {}, [], []
        pulls = (data["viewer"].get("pullRequests") or {})
        for n in pulls.get("nodes") or []:
            pr = self._pull(n, host, links)
            if not pr:
                continue
            commits = ((n.get("commits") or {}).get("nodes") or [{}])
            rollup = ((commits[-1] or {}).get("commit") or {}).get("statusCheckRollup") if commits else None
            pr["review"] = REVIEW.get(n.get("reviewDecision"), "none")
            pr["ci"] = CI.get((rollup or {}).get("state"), "none") if isinstance(rollup, dict) else "none"
            prs.append(pr)
        search = data.get("search") or {}
        for n in search.get("nodes") or []:
            pr = self._pull(n, host, links)
            if pr:
                pr["author"] = fold(((n.get("author") or {}).get("login")), 40) or None
                reviews.append(pr)
        assigned = data.get("assigned") or {}
        issues = [i for n in assigned.get("nodes") or [] if (i := self._pull(n, host, links))]
        branches, seen = [], set()
        for recent, nodes in ((True, ((data["viewer"].get("repositories") or {}).get("nodes") or [])),
                              (False, [data.get(f"p{i}") for i in range(len(self.pins))])):
            for n in nodes:
                row = self._branch(n, host, recent)
                if row and row["repo"].lower() not in seen:
                    seen.add(row["repo"].lower())
                    branches.append(row)
        activity = calendar(((data["viewer"].get("contributionsCollection") or {}).get("contributionCalendar")))
        unread, more, inbox = await self._unread(base, token)
        self.links = links
        self._announce(prs, reviews, branches)
        return {
            "connected": True, "prs": prs, "review_requests": reviews, "issues": issues, "branches": branches, "inbox": inbox,
            "activity": activity,
            "mine": int(pulls.get("totalCount") or len(prs)),
            "failing": sum(p["ci"] == "failure" for p in prs),
            "to_review": int(search.get("issueCount") or len(reviews)),
            "assigned": int(assigned.get("issueCount") or len(issues)),
            "red": sum(b["ci"] == "failure" for b in branches),
            "streak": activity and activity["streak"], "contributions_today": activity and activity["today"],
            "unread": unread, "unread_more": more,
        }

    @staticmethod
    def _branch(n, host, recent):
        if not isinstance(n, dict) or n.get("isArchived"):
            return None
        repo, ref = n.get("nameWithOwner"), n.get("defaultBranchRef")
        if not isinstance(repo, str) or not REPO.fullmatch(repo) or not isinstance(ref, dict):
            return None
        commit = ref.get("target") if isinstance(ref.get("target"), dict) else {}
        rollup = commit.get("statusCheckRollup")
        return {"id": f"ci/{repo.lower()}", "repo": repo, "branch": fold(ref.get("name"), 80), "title": fold(commit.get("messageHeadline")),
                "ci": CI.get(rollup.get("state"), "none") if isinstance(rollup, dict) else "none",
                "updated": stamp(commit.get("committedDate") or n.get("pushedAt")), "private": bool(n.get("isPrivate")),
                "recent": recent, "url": f"https://{host}/{repo}/actions"}

    def _pull(self, n, host, links):
        if not isinstance(n, dict) or not n.get("number"):
            return None
        repo = fold(((n.get("repository") or {}).get("nameWithOwner")), 140)
        try:
            number = int(n["number"])
        except (TypeError, ValueError):
            return None
        pid = f"{repo}#{number}"
        link = pull_link(n.get("url"), host)
        if link:
            links[pid] = link
        return {"id": pid, "title": fold(n.get("title")) or "…", "repo": repo, "number": number, "url": link or "",
                "draft": bool(n.get("isDraft")), "updated": stamp(n.get("updatedAt"))}

    def _announce(self, prs, reviews, branches=()):
        ci = {p["id"]: p["ci"] for p in prs}
        asked = {r["id"] for r in reviews}
        red = {b["id"]: b["ci"] for b in branches}
        if self.seen_ci is None:
            # what is already failing or waiting when DashHub starts gets no banner
            self.seen_ci, self.seen_reviews, self.seen_branches = ci, asked, red
            return
        failed = [p for p in prs if p["ci"] == "failure" and self.seen_ci.get(p["id"]) not in (None, "failure")]
        fresh = [r for r in reviews if r["id"] not in self.seen_reviews]
        broken = [b for b in branches if b["ci"] == "failure" and self.seen_branches.get(b["id"]) not in (None, "failure")]
        self.seen_ci, self.seen_reviews, self.seen_branches = ci, asked, red
        if not self.config.get("notify", True):
            return
        for items, one, many, kind in ((failed, "github.ci_failed", "github.ci_failed_n", "error"),
                                       (fresh, "github.review_requested", "github.reviews_requested_n", "attention")):
            if len(items) == 1:
                p = items[0]
                self.notify(self.t(one), self.t("github.pr_line", title=p["title"], repo=p["repo"], number=p["number"]), kind=kind,
                            actions=[{"do": "github.open_pr", "id": p["id"]}] if p["url"] else None)
            elif items:
                self.notify(self.t(many, n=len(items)), ", ".join(p["title"] for p in items[:3]), kind=kind)
        for b in broken[:3]:
            self.notify(self.t("github.branch_failed", branch=b["branch"]), self.t("github.branch_line", repo=b["repo"], title=b["title"]),
                        kind="error", actions=[{"do": "github.open_item", "id": b["id"]}])

    async def _stars(self, base, token, now):
        repos = self._repos()
        self.view["star_defaults"] = list(self._star_names(self.config.get("stars") or []))
        old = {s["repo"].lower(): s for s in self.view.get("stars") or []}
        if repos != self.star_targets:
            self.stars_due, self.star_targets = 0, repos
        if not repos or now < self.stars_due:
            self.view["stars"] = [old.get(r.lower()) or {"repo": r, "stars": None, "today": None, "error": None} for r in repos]
            return
        self.stars_due = now + STARS_EVERY
        history = await self.storage.get("stars", {})
        day = today().isoformat()
        out = []
        for repo in repos:
            entry = dict(old.get(repo.lower()) or {"repo": repo, "stars": None, "today": None, "error": None})
            try:
                status, _, body = await self._request("GET", f"{base}/repos/{quote(repo, safe='/')}", token)
                if status == 200 and isinstance(body, dict) and isinstance(body.get("stargazers_count"), int):
                    entry["stars"], entry["error"] = body["stargazers_count"], None
                    counts = history.setdefault(repo, {})
                    counts[day] = entry["stars"]
                    before = sorted(d for d in counts if d < day)
                    entry["today"] = entry["stars"] - counts[before[-1]] if before else None
                else:
                    entry["error"] = "missing" if status == 404 else "error"
            except GitHubError as e:
                entry["error"] = "rate" if e.code == "rate" else "error"
                if e.code == "rate":
                    self.stars_due = now + max(STARS_EVERY, e.retry or 0)
                    out.append(entry)
                    out.extend(old.get(r.lower()) or {"repo": r, "stars": None, "today": None, "error": "rate"}
                               for r in repos[len(out):])
                    break
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
                entry["error"] = "offline"
            out.append(entry)
        oldest = (today() - timedelta(days=STARS_DAYS)).isoformat()
        history = {r: {d: n for d, n in counts.items() if d >= oldest} for r, counts in history.items() if r in repos}
        await self.storage.set("stars", history)
        self.view["stars"] = out

    async def poll(self):
        now = time.monotonic()
        targets = self._feeds()
        feeds_changed = targets != self.repo_targets
        stars_changed = self._repos() != self.star_targets
        pins = self._pins()
        full = now >= self.due or (pins != self.pins and now >= self.rate_until and self.problem not in ("rate", "refused", "offline"))
        if not full and (not (feeds_changed or stars_changed) or now < self.rate_until
                         or self.problem in ("rate", "refused", "offline")):
            return None
        # poll() also runs after every button press: one read per interval is enough
        if full:
            self.due = now + self.interval - 5
            self.pins = pins
        token = await self._auth(now)
        base = api_base(self.config.get("api"))
        if token and full:
            try:
                self.view.update(await self._read(base, token))
                self.problem, self.failures = None, 0
            except GitHubError as e:
                if e.code == "auth":
                    self._refused()
                elif e.code == "rate":
                    self._back_off(min(e.retry or 0, 3600))
                    self.problem = "rate"
                else:
                    self._back_off()
                    self.problem = e.code
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
                self._back_off()
                self.problem = "offline"
        if base and (full or feeds_changed) and self.problem not in ("rate", "refused") and now >= self.rate_until:
            try:
                await self._repository(base, token, targets)
                self.repo_targets = targets
            except GitHubError as e:
                if e.code == "auth":
                    self._refused()
                else:
                    self._back_off(min(e.retry or 0, 3600))
                    self.problem = "rate"
        if not token and self.view.get("connected"):
            self.view.update(PR_BLANK)
        if base and self.problem != "rate" and now >= self.rate_until:
            await self._stars(base, self.token, now)
        return dict(self.view)

    def _refused(self):
        # never sent again; the CLI's token is read again later, in case `gh auth login` gave a new one
        self.refused_token = self.token
        self.token, self.links, self.seen_ci, self.seen_reviews, self.seen_branches = None, {}, None, set(), {}
        self.problem = "refused"
        self.view.update(PR_BLANK)
        self.view["repos"], self.repo_cache = {}, {}

    def _back_off(self, at_least=0):
        self.due = time.monotonic() + max(at_least, self.interval, BACKOFF[min(self.failures, len(BACKOFF) - 1)])
        self.failures += 1

    def stream_deck(self, w, wide, high):
        s, kind, keys = self.host.state.get("github") or {}, w.get("type"), wide * high
        short = lambda repo: str(repo).rpartition("/")[2]  # noqa: E731
        if kind == "github.stars":
            repo = (repo_name(w.get("repository")) or "").lower()
            defaults = s.get("star_defaults")
            rows = [r for r in s.get("stars") or [] if (r["repo"].lower() == repo if repo else not w.get("repository")
                                                        and (defaults is None or r["repo"].lower() in defaults))]
            return {"faces": [keyart.big("…" if r["stars"] is None else keyart.fmt(r["stars"]), short(r["repo"]), icon="star",
                                         foot=f"+{r['today']}" if r.get("today") else "", tone="up") for r in rows[:keys]]} if rows else keyart.away("star")
        if kind == "github.repository":
            feed, repo = w.get("feed") or "actions", (repo_name(w.get("repository")) or "").lower()
            items = [i for i in ((s.get("repos") or {}).get(f"{repo}/{feed}") or {}).get("items") or [] if not w.get("active_only") or i["status"] == "pending"]
            items.sort(key=lambda i: i["status"] != "pending")
            return {"faces": [{"t": "words", "text": i["title"], "top": i["detail"], "icon": CI_ICONS.get(i["status"]),
                               "fill": keyart.ALERT if i["status"] == "failure" else None,
                               "do": [{"do": "github.rerun_run", "repository": repo, "run": i["id"].rpartition("/")[2]}] if i["status"] == "failure" else None}
                              for i in items[:keys]]} if items else keyart.away("branch")
        if not s.get("connected"):
            return keyart.away("branch")
        if kind == "github.ci":
            picked = [n for n in (repo_name(r) for r in w.get("repos") or [] if isinstance(w.get("repos"), list)) if n]
            rows = [b for b in s.get("branches") or [] if b["repo"].lower() in {n.lower() for n in picked}] if picked else [b for b in s.get("branches") or [] if b.get("recent")]
            rows = sorted((b for b in rows if not w.get("failing_only") or b["ci"] == "failure"), key=lambda b: ("failure", "pending", "success", "none").index(b["ci"]))
            return {"faces": [{"t": "words", "text": short(b["repo"]), "top": b["branch"], "icon": CI_ICONS.get(b["ci"]),
                               "fill": keyart.ALERT if b["ci"] == "failure" else None,
                               "do": [{"do": "github.rerun", "repository": b["repo"], "branch": b["branch"]}] if b["ci"] == "failure" else None}
                              for b in rows[:keys]]} if rows else keyart.away("pulse")
        if kind == "github.inbox":
            if s.get("unread") is None:
                return keyart.away("bell")
            notes = [n for n in s.get("inbox") or [] if not w.get("participating") or n["reason"] in PARTICIPATING]
            head = keyart.big(f"{s['unread']}{'+' if s.get('unread_more') else ''}", icon="bell", do=[{"do": "github.mark_read"}] if s["unread"] else None)
            return {"faces": [head] + [{"t": "words", "text": n["title"], "top": short(n["repo"]), "icon": NOTE_ICONS.get(n["type"], "bell"),
                                        "do": [{"do": "github.read_thread", "id": n["id"]}]} for n in notes[:keys - 1]]}
        if kind == "github.activity":
            a = s.get("activity")
            if not a:
                return keyart.away("fire")
            busy = sorted(n for n in a["days"] if n > 0)
            cuts = [busy[int(q * (len(busy) - 1))] if busy else 1 for q in (0.25, 0.5, 0.75)]
            days = a["days"] + [-1] * (-len(a["days"]) % 7)
            heat = {"t": "heat", "cells": [-1 if n < 0 else 0 if n == 0 else 1 + sum(n > c for c in cuts) for n in days]}
            return {"faces": [] if keys == 1 else [keyart.big(str(a["streak"]), icon="fire")], "body": heat}
        counts = [("alert", s.get("failing") or 0), ("eye", s.get("to_review") or 0), *([("bell", s["unread"])] if s.get("unread") is not None else [])]
        if keys == 1:
            icon, n = next(((i, n) for i, n in counts[:2] if n), ("branch", s.get("mine") or 0))
            return {"faces": [keyart.big(str(n), icon=icon, fill=keyart.ALERT if icon == "alert" else None)]}
        rows = [(p, part) for part, items in (("mine", s.get("prs")), ("review", s.get("review_requests")), ("issues", s.get("issues")))
                if part in SHOW.get(w.get("show"), SHOW["both"]) for p in items or [] if w.get("drafts", True) or not p.get("draft")]
        return {"faces": [keyart.big(str(n), icon=icon, fill=keyart.ALERT if icon == "alert" and n else None) for icon, n in counts]
                + [{"t": "words", "text": p["title"], "top": f"#{p['number']}", "icon": CI_ICONS.get(p.get("ci")) if part == "mine" else "eye" if part == "review" else "target",
                    "fill": keyart.ALERT if part == "mine" and p.get("ci") == "failure" else None} for p, part in rows]}

    @action("open_pr", "github.open_a_pr_on_the_pc", hidden=True, fields=[field("id", "github.pull_request")])
    async def open_pr(self, id=""):
        link = self.links.get(str(id))
        if not link:
            raise ValueError(self.t("github.pr_gone"))
        await asyncio.to_thread(open_url, link)

    @action("open_item", "github.open_item", hidden=True, fields=[field("id", "github.repository")])
    async def open_item(self, id=""):
        items = [*(i for feed in self.view["repos"].values() for i in feed["items"]), *self.view["branches"], *self.view["inbox"]]
        for item in items:
            if item["id"] == id and item["url"]:
                await asyncio.to_thread(open_url, item["url"])
                return
        raise ValueError(self.t("github.pr_gone"))

    @action("open", "github.open", icon="external", fields=[
        field("page", "github.page", kind="select", default="notifications", choices=[
            ["notifications", "github.page_notifications"], ["pulls", "github.page_pulls"], ["reviews", "github.page_reviews"],
            ["issues", "github.page_issues"], ["actions", "github.page_actions"], ["repository", "github.page_repository"]]),
        {**REPOSITORY, "when": "page=actions|repository"},
    ])
    async def open(self, page="notifications", repository=""):
        base = api_base(self.config.get("api"))
        if not base:
            raise ValueError(self.t("github.status_bad_address"))
        if page in PAGES:
            path = PAGES[page]
        elif page in ("actions", "repository") and (repo := repo_name(repository)):
            path = repo + ("/actions" if page == "actions" else "")
        else:
            raise ValueError(self.t("github.repository_help"))
        await asyncio.to_thread(open_url, f"https://{web_host(base)}/{path}")

    async def _write(self, method, path, json=None):
        base = api_base(self.config.get("api"))
        token = base and await self._auth(time.monotonic())
        if not token:
            raise ValueError(self.t("github.not_connected_hint"))
        try:
            status, _, body = await self._request(method, base + path, token, json=json)
        except GitHubError as e:
            if e.code == "auth":
                self._refused()
            raise ValueError(self.t("github.status_rate_limited" if e.code == "rate" else "github.status_refused")) from None
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            raise ValueError(self.t("github.status_offline")) from None
        if status in (403, 404):
            raise ValueError(self.t("github.write_refused"))
        if status >= 400:
            message = body.get("message") if isinstance(body, dict) else None
            raise ValueError(self.t("github.status_error", code=fold(message, 120) or status))
        if method != "GET":
            self.due = 0
        return status, body

    async def _default_branch(self, repo):
        known = next((b["branch"] for b in self.view["branches"] if b["repo"].lower() == repo.lower()), None)
        if known:
            return known
        _, body = await self._write("GET", f"/repos/{quote(repo, safe='/')}")
        return (body or {}).get("default_branch") or "main"

    @action("rerun", "github.rerun", icon="refresh", fields=[
        {**REPOSITORY, "required": True},
        field("branch", "github.branch", kind="remote", url="/p/github/branches?repository={repository}", custom=True,
              help="github.branch_help"),
    ])
    async def rerun(self, repository="", branch=""):
        repo = repo_name(repository)
        if not repo:
            raise ValueError(self.t("github.repository_help"))
        branch = str(branch or "").strip() or await self._default_branch(repo)
        path = f"/repos/{quote(repo, safe='/')}/actions/runs"
        _, body = await self._write("GET", f"{path}?per_page=50&branch={quote(branch, safe='')}&exclude_pull_requests=true")
        latest = {}
        for r in (body or {}).get("workflow_runs") or [] if isinstance(body, dict) else []:
            if isinstance(r, dict) and r.get("status") == "completed" and isinstance(r.get("id"), int):
                latest.setdefault(r.get("workflow_id"), r)
        failed = [r for r in latest.values() if r.get("conclusion") in ("failure", "timed_out", "cancelled")]
        if not failed:
            raise ValueError(self.t("github.no_failed_run", branch=branch))
        for r in failed:
            await self._write("POST", f"{path}/{r['id']}/rerun-failed-jobs")

    @action("rerun_run", "github.rerun", hidden=True, fields=[REPOSITORY, field("run", "github.rerun")])
    async def rerun_run(self, repository="", run=""):
        repo = repo_name(repository)
        if not repo or not str(run).isdigit():
            raise ValueError(self.t("github.pr_gone"))
        await self._write("POST", f"/repos/{quote(repo, safe='/')}/actions/runs/{int(run)}/rerun-failed-jobs")

    @action("dispatch", "github.dispatch", icon="play", fields=[
        {**REPOSITORY, "required": True},
        field("workflow", "github.workflow", kind="remote", url="/p/github/workflows?repository={repository}", required=True),
        field("branch", "github.branch", kind="remote", url="/p/github/branches?repository={repository}", custom=True,
              help="github.branch_help"),
    ])
    async def dispatch(self, repository="", workflow="", branch=""):
        repo = repo_name(repository)
        if not repo or not str(workflow).isdigit():
            raise ValueError(self.t("github.repository_help" if not repo else "github.workflow_help"))
        ref = str(branch or "").strip() or await self._default_branch(repo)
        try:
            await self._write("POST", f"/repos/{quote(repo, safe='/')}/actions/workflows/{int(workflow)}/dispatches", json={"ref": ref})
        except ValueError as e:
            if "workflow_dispatch" in str(e):
                raise ValueError(self.t("github.not_dispatchable")) from None
            raise

    @action("mark_read", "github.mark_read", icon="check", fields=[])
    async def mark_read(self):
        await self._write("PUT", "/notifications", json={"read": True})
        self.view.update(inbox=[], unread=0, unread_more=False)
        self.modified = None
        self.publish(dict(self.view))

    @action("read_thread", "github.mark_one_read", hidden=True, fields=[field("id", "github.inbox_widget")])
    async def read_thread(self, id=""):
        thread = str(id).removeprefix("note/")
        if not thread.isdigit():
            raise ValueError(self.t("github.pr_gone"))
        await self._write("PATCH", f"/notifications/threads/{thread}")
        self.view["inbox"] = [n for n in self.view["inbox"] if n["id"] != f"note/{thread}"]
        if isinstance(self.view.get("unread"), int):
            self.view["unread"] = max(0, self.view["unread"] - 1)
        self.modified = None
        self.publish(dict(self.view))

    def routes(self):
        return [("GET", "repos", self.repos_route), ("GET", "branches", self.branches_route),
                ("GET", "workflows", self.workflows_route)]

    async def _list(self, repository, path, rows):
        repo = repo_name(repository)
        base = api_base(self.config.get("api"))
        if not repo or not base or time.monotonic() < self.rate_until or not (token := await self._auth(time.monotonic())):
            return web.json_response([])
        try:
            status, _, body = await self._request("GET", f"{base}/repos/{quote(repo, safe='/')}/{path}", token)
        except (GitHubError, aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            return web.json_response([])
        return web.json_response(rows(body) if status == 200 else [])

    async def branches_route(self, request):
        return await self._list(request.query.get("repository"), "branches?per_page=100", lambda body: [
            {"value": b["name"], "label": b["name"], "icon": "branch"} for b in body if isinstance(b, dict) and isinstance(b.get("name"), str)
        ] if isinstance(body, list) else [])

    async def workflows_route(self, request):
        return await self._list(request.query.get("repository"), "actions/workflows?per_page=100", lambda body: [
            {"value": str(w["id"]), "label": fold(w.get("name") or w.get("path"), 80), "icon": "play"}
            for w in (body or {}).get("workflows") or [] if isinstance(w, dict) and isinstance(w.get("id"), int) and w.get("state") == "active"
        ] if isinstance(body, dict) else [])

    async def repos_route(self, _):
        now = time.monotonic()
        base = api_base(self.config.get("api"))
        if base and now - self.repo_list_at > 600 and now >= self.rate_until and (token := await self._auth(now)):
            try:
                status, _, body = await self._request("GET", f"{base}/user/repos?sort=pushed&per_page=100", token)
                if status == 200 and isinstance(body, list):
                    self.repo_list = [{"value": r["full_name"], "label": r["full_name"], "icon": "lock" if r.get("private") else "branch"}
                                      for r in body if isinstance(r, dict) and REPO.fullmatch(str(r.get("full_name") or ""))
                                      and not r.get("archived")]
                    self.repo_list_at = now
            except (GitHubError, aiohttp.ClientError, asyncio.TimeoutError, ValueError):
                pass
        listed = {r["value"].lower() for r in self.repo_list}
        known = [{"value": b["repo"], "label": b["repo"], "icon": "lock" if b["private"] else "branch"}
                 for b in self.view.get("branches") or [] if b["repo"].lower() not in listed]
        return web.json_response(self.repo_list + known)

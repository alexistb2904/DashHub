import asyncio
import contextlib
import importlib.util
import io
import json
import os
import stat
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("github_plugin", HERE / "plugin.py")
gh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gh)

TOKEN = "github_pat_SECRET0123456789abcdefABCDEF"
CLI_TOKEN = "gho_CLISECRET0123456789abcdef"
NEW_CLI_TOKEN = "gho_NEWCLISECRET0123456789abcd"
SECRETS = (TOKEN, CLI_TOKEN, NEW_CLI_TOKEN)


def pull(number, title, repo="me/app", **extra):
    return {"number": number, "title": title, "url": f"https://127.0.0.1/{repo}/pull/{number}", "isDraft": False,
            "updatedAt": "2026-12-11T10:00:00Z", "repository": {"nameWithOwner": repo}, **extra}


class FakeGitHub:
    def __init__(self):
        self.valid = {TOKEN, CLI_TOKEN, NEW_CLI_TOKEN}
        self.calls, self.notes, self.limit, self.low = [], 3, False, False
        self.ci = {1: "SUCCESS", 2: "PENDING"}
        self.reviews = [pull(7, "Fix the parser", "team/lib", author={"login": "ana"})]
        self.stars = {"me/app": 120, "team/lib": 40}
        self.modified = "Wed, 09 Dec 2026 10:00:00 GMT"
        self.main = "SUCCESS"
        self.writes, self.read_only = [], False
        self.queries = []

    def auth(self, req):
        self.calls.append((req.method, req.path, req.headers.get("Authorization"), req.headers.get("If-Modified-Since")))
        return req.headers.get("Authorization", "")[7:] in self.valid

    def headers(self):
        return {"X-RateLimit-Remaining": "2" if self.low else "4999", "X-RateLimit-Reset": str(int(time.time()) + 600)}

    async def graphql(self, req):
        if not self.auth(req):
            return web.json_response({"message": "Bad credentials"}, status=401)
        if self.limit:
            return web.json_response({"message": "rate"}, status=403, headers={"Retry-After": "120", "X-RateLimit-Remaining": "0"})
        query = (await req.json())["query"]
        self.queries.append(query)
        assert "review-requested:@me" in query and "statusCheckRollup" in query and "reviewDecision" in query
        assert "assignee:@me" in query and "contributionCalendar" in query
        mine = [
            {**pull(1, "Add the GitHub widget"), "reviewDecision": "APPROVED",
             "commits": {"nodes": [{"commit": {"statusCheckRollup": {"state": self.ci[1]}}}]}},
            {**pull(2, "Draft: night mode", isDraft=True), "reviewDecision": "CHANGES_REQUESTED",
             "commits": {"nodes": [{"commit": {"statusCheckRollup": {"state": self.ci[2]}}}]}},
            {**pull(3, "Docs", url="https://evil.example/me/app/pull/3"), "reviewDecision": None,
             "commits": {"nodes": [{"commit": {"statusCheckRollup": None}}]}},
        ]
        def repo(name, state, archived=False):
            return {"nameWithOwner": name, "isArchived": archived, "isPrivate": name == "me/app", "pushedAt": "2026-12-11T09:00:00Z",
                    "defaultBranchRef": {"name": "main", "target": {"messageHeadline": "Ship it", "committedDate": "2026-12-11T09:00:00Z",
                                                                    "statusCheckRollup": state and {"state": state}}}}
        days = [{"date": f"2026-12-{d:02d}", "contributionCount": n} for d, n in ((6, 0), (7, 2), (8, 0), (9, 1), (10, 4), (11, 3))]
        data = {
            "viewer": {"pullRequests": {"totalCount": 3, "nodes": mine},
                       "repositories": {"nodes": [repo("me/app", self.main), repo("me/old", "FAILURE", True), repo("me/empty", None),
                                                  {"nameWithOwner": "bad name/x", "defaultBranchRef": {}}]},
                       "contributionsCollection": {"contributionCalendar": {"totalContributions": 10, "weeks": [{"contributionDays": days}]}}},
            "search": {"issueCount": len(self.reviews), "nodes": self.reviews + [{}]},
            "assigned": {"issueCount": 4, "nodes": [{"number": 5, "title": "Crash on start", "url": "https://127.0.0.1/me/app/issues/5",
                                                     "updatedAt": "2026-12-11T10:00:00Z", "repository": {"nameWithOwner": "me/app"}}]},
        }
        if 'p0: repository(owner: "team", name: "lib")' in query:
            data["p0"] = repo("team/lib", "PENDING")
        return web.json_response({"data": data}, headers=self.headers())

    async def notifications(self, req):
        if not self.auth(req):
            return web.json_response({"message": "Bad credentials"}, status=401)
        assert req.query.get("per_page") == "50"
        if req.headers.get("If-Modified-Since") == self.modified:
            return web.Response(status=304, headers=self.headers())
        threads = [{"id": str(i), "reason": "mention", "updated_at": "2026-12-11T10:00:00Z", "repository": {"full_name": "team/lib"},
                    "subject": {"title": f"Thread {i}", "type": "PullRequest", "url": f"https://127.0.0.1/repos/team/lib/pulls/{i}"}}
                   for i in range(self.notes)]
        threads.append({"id": "99", "repository": {"full_name": "team/lib"},
                        "subject": {"title": "v2", "type": "Release", "url": "https://evil.example/repos/x/y/releases/1"}})
        threads.append({"id": "nope", "subject": {}})
        return web.json_response(threads, headers={**self.headers(), "Last-Modified": self.modified})

    async def write(self, req):
        self.auth(req)
        self.writes.append((req.method, req.path, await req.json() if req.can_read_body else None))
        if self.read_only:
            return web.json_response({"message": "Resource not accessible by integration"}, status=403)
        if req.match_info.get("workflow") == "2":
            return web.json_response({"message": "Workflow does not have 'workflow_dispatch' trigger"}, status=422)
        return web.Response(status=204 if "dispatches" in req.path else 205 if "notifications" in req.path else 201)

    async def listing(self, req):
        self.auth(req)
        if req.path.endswith("/branches"):
            return web.json_response([{"name": "main"}, {"name": "dev"}, {}])
        return web.json_response({"workflows": [{"id": 1, "name": "CI", "state": "active"}, {"id": 2, "name": "Old", "state": "disabled_manually"}]})

    async def user_repos(self, req):
        self.auth(req)
        return web.json_response([{"full_name": "me/app", "private": True}, {"full_name": "me/old", "archived": True},
                                  {"full_name": "bad name"}])

    async def repo(self, req):
        self.auth(req)
        name = f"{req.match_info['owner']}/{req.match_info['name']}"
        if name not in self.stars:
            return web.json_response({"message": "Not Found"}, status=404)
        return web.json_response({"full_name": name, "stargazers_count": self.stars[name]})

    async def runs(self, req):
        assert self.auth(req)
        if req.query.get("branch"):
            assert req.query["branch"] == "main"
            return web.json_response({"workflow_runs": [
                {"id": 31, "workflow_id": 1, "status": "completed", "conclusion": "failure"},
                {"id": 30, "workflow_id": 1, "status": "completed", "conclusion": "success"},
                {"id": 32, "workflow_id": 2, "status": "in_progress"},
                {"id": 29, "workflow_id": 2, "status": "completed", "conclusion": "success"},
                {"id": 28, "workflow_id": 3, "status": "completed", "conclusion": "timed_out"},
            ]})
        assert req.query["per_page"] == "15"
        if req.headers.get("If-None-Match") == '"runs"':
            return web.Response(status=304)
        body = {"workflow_runs": [
            {"id": 4, "name": "Build", "status": "in_progress", "head_branch": "main",
             "html_url": "https://127.0.0.1/team/lib/actions/runs/4"},
            {"id": 5, "name": "Lint", "status": "completed", "conclusion": "failure",
             "html_url": "https://example.com/team/lib/actions/runs/5"},
        ]}
        return web.json_response(body, headers={"ETag": '"runs"'})


class Host:
    def __init__(self, http):
        self.state, self.data, self.http, self.plugins, self.banners = {}, Path(os.environ["DASHHUB_DATA"]), http, {}, []

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass

    def notify(self, app, title, body, sticky, **kw):
        self.banners.append({"app": app, "title": title, "body": body, **kw})


def script(code):
    folder = Path(tempfile.mkdtemp())
    (folder / "gh.py").write_text("import sys, time\n" + code + "\n")
    if sys.platform == "win32":
        path = folder / "gh.cmd"
        path.write_text(f'@"{sys.executable}" "{folder / "gh.py"}" %*\n')
    else:
        path = folder / "gh"
        path.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{folder / "gh.py"}" "$@"\n')
        path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return str(path)


async def main():
    fake = FakeGitHub()
    app = web.Application()
    app.router.add_post("/graphql", fake.graphql)
    app.router.add_get("/notifications", fake.notifications)
    app.router.add_get("/repos/{owner}/{name}", fake.repo)
    app.router.add_get("/user/repos", fake.user_repos)
    app.router.add_post("/repos/{owner}/{name}/actions/runs/{run}/rerun-failed-jobs", fake.write)
    app.router.add_post("/repos/{owner}/{name}/actions/workflows/{workflow}/dispatches", fake.write)
    app.router.add_put("/notifications", fake.write)
    app.router.add_patch("/notifications/threads/{thread}", fake.write)
    app.router.add_get("/repos/{owner}/{name}/branches", fake.listing)
    app.router.add_get("/repos/{owner}/{name}/actions/workflows", fake.listing)
    app.router.add_get("/repos/team/lib/actions/runs", fake.runs)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    base = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
    session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8))
    host = Host(session)
    opened = []
    gh.open_url = opened.append

    async def tick(plugin):
        plugin.due = 0
        s = await plugin.poll()
        if s is not None:
            host.set_state("github", s)
        return host.state.get("github")

    # helpers
    assert gh.api_base("http://example.com") is None and gh.api_base("https://user:pw@ghe.local/api/v3") is None
    assert gh.api_base("") == gh.API and gh.api_base(base) == base
    assert gh.graphql_url("https://ghe.local/api/v3") == "https://ghe.local/api/graphql"
    assert gh.graphql_url(gh.API) == "https://api.github.com/graphql" and gh.web_host(gh.API) == "github.com"
    assert gh.repo_name("https://github.com/me/app.git") == "me/app" and gh.repo_name("me/../x") is None and gh.repo_name("a b/c") is None

    # no CLI, no token: an actionable status, nothing sent
    gh.gh_path = lambda: None
    plugin = gh.GitHub(host, HERE)
    plugin.config = {"api": base, "notify": True, "every": 30}
    await plugin.start()
    assert plugin.interval == gh.MIN_INTERVAL
    s = await tick(plugin)
    assert not s["connected"] and "gh auth login" in plugin.status() and not fake.calls

    # the GitHub CLI, signed out, then too slow
    gh.gh_path = lambda: script("sys.exit('no oauth token')")
    await plugin.configure()
    await tick(plugin)
    assert plugin.problem == "gh_signed_out" and "isn't signed in" in plugin.status()
    gh.GH_TIMEOUT, gh.gh_path = 0.3, lambda: script("time.sleep(5)")
    await plugin.configure()
    await tick(plugin)
    assert plugin.problem == "gh_timeout"
    gh.GH_TIMEOUT = 10

    # the CLI's token, read once
    gh.gh_path = lambda: script(f"sys.argv[1:] == ['auth', 'token', '--hostname', '127.0.0.1'] or sys.exit(1)\nprint('{CLI_TOKEN}')")
    await plugin.configure()
    s = await tick(plugin)
    assert plugin.status() is None, plugin.status()
    assert s["connected"] and s["mine"] == 3 and s["failing"] == 0 and s["to_review"] == 1 and s["unread"] == 5 and not s["unread_more"]
    # assigned issues, the default branches (archived, empty and odd names left out), contributions and notification threads
    assert s["assigned"] == 4 and s["issues"][0]["id"] == "me/app#5" and s["issues"][0]["url"].endswith("/me/app/issues/5")
    assert [(b["repo"], b["ci"], b["recent"]) for b in s["branches"]] == [("me/app", "success", True), ("me/empty", "none", True)], s["branches"]
    assert s["branches"][0]["url"] == "https://127.0.0.1/me/app/actions" and s["branches"][0]["private"] and s["red"] == 0
    assert s["activity"]["today"] == 3 and s["activity"]["streak"] == 3 and s["activity"]["week"] == 10 and s["activity"]["total"] == 10
    assert s["activity"]["start"] == "2026-12-06" and s["activity"]["days"][:2] == [0, 2] and s["streak"] == 3 and s["contributions_today"] == 3
    notes = s["inbox"]
    assert [n["url"] for n in notes] == [f"https://127.0.0.1/team/lib/pull/{i}" for i in range(3)] + ["https://127.0.0.1/team/lib/releases"]
    assert notes[0] == {"id": "note/0", "title": "Thread 0", "repo": "team/lib", "type": "PullRequest", "reason": "mention",
                        "updated": 1796983200, "url": "https://127.0.0.1/team/lib/pull/0"}
    a, b, c = s["prs"]
    assert a == {"id": "me/app#1", "title": "Add the GitHub widget", "repo": "me/app", "number": 1, "url": "https://127.0.0.1/me/app/pull/1",
                 "draft": False, "updated": 1796983200, "review": "approved", "ci": "success"}, a
    assert b["draft"] and b["review"] == "changes" and b["ci"] == "pending"
    assert c["url"] == "" and c["review"] == "none" and c["ci"] == "none"  # a link to another host is never kept
    assert s["review_requests"] == [{"id": "team/lib#7", "title": "Fix the parser", "repo": "team/lib", "number": 7,
                                     "url": "https://127.0.0.1/team/lib/pull/7", "draft": False, "updated": 1796983200, "author": "ana"}]
    assert all(call[2] == f"Bearer {CLI_TOKEN}" for call in fake.calls)
    assert not host.banners  # what is there at start gets no banner

    # nothing changed: the notifications come from GitHub's cache
    s = await tick(plugin)
    assert fake.calls[-1][1] == "/notifications" and fake.calls[-1][3] == fake.modified and s["unread"] == 5 and len(s["inbox"]) == 4

    # CI turns red, a new review request: one banner each
    fake.ci[1] = "FAILURE"
    fake.reviews.append(pull(9, "Bump deps", "team/lib", author={"login": "bob"}))
    s = await tick(plugin)
    assert s["failing"] == 1 and s["to_review"] == 2
    assert [(n["title"], n["body"], n["kind"]) for n in host.banners] == [
        ("CI failed", "Add the GitHub widget · me/app #1", "error"), ("Review requested", "Bump deps · team/lib #9", "attention")]
    assert host.banners[0]["actions"] == [{"do": "github.open_pr", "id": "me/app#1"}]
    await tick(plugin)
    assert len(host.banners) == 2  # still failing: no second banner
    fake.ci[1] = "SUCCESS"
    await tick(plugin)
    fake.ci[1] = "ERROR"
    plugin.config["notify"] = False
    s = await tick(plugin)
    assert s["failing"] == 1 and len(host.banners) == 2
    plugin.config["notify"] = True

    # a default branch turns red: one banner that opens its Actions
    fake.main = "FAILURE"
    s = await tick(plugin)
    assert s["red"] == 1 and host.banners[-1]["title"] == "CI failed on main" and host.banners[-1]["body"] == "me/app: Ship it"
    assert host.banners[-1]["actions"] == [{"do": "github.open_item", "id": "ci/me/app"}]
    await plugin.open_item(id="ci/me/app")
    assert opened.pop() == "https://127.0.0.1/me/app/actions"
    await plugin.open_item(id="note/1")
    assert opened.pop() == "https://127.0.0.1/team/lib/pull/1"
    banners = len(host.banners)
    await tick(plugin)
    assert len(host.banners) == banners

    # buttons that open a GitHub page on the PC
    await plugin.open(page="reviews")
    await plugin.open(page="actions", repository="https://github.com/team/lib.git")
    assert opened[-2:] == ["https://127.0.0.1/pulls/review-requested", "https://127.0.0.1/team/lib/actions"]
    del opened[-2:]
    for page, repo in (("actions", "a b/c"), ("nope", "")):
        try:
            await plugin.open(page=page, repository=repo)
            raise AssertionError(page)
        except ValueError:
            pass

    # the repository pickers list your repositories, archived ones left out
    listed = json.loads((await plugin.repos_route(None)).text)
    assert listed[0] == {"value": "me/app", "label": "me/app", "icon": "lock"} and "me/old" not in {r["value"] for r in listed}

    # tap on a row opens the pull request on the PC, through the hidden action only
    await plugin.open_pr(id="team/lib#9")
    assert opened == ["https://127.0.0.1/team/lib/pull/9"]
    for bad in ("me/app#3", "https://evil.example", ""):
        try:
            await plugin.open_pr(id=bad)
            raise AssertionError("opened " + bad)
        except ValueError:
            pass
    meta = plugin.declared("action")["open_pr"][0]
    assert meta["hidden"] and gh.GitHub.widgets[0]["may"] == ["github.open_pr"]

    # view-only screens get no links
    seen = plugin.redact("github", s)
    assert all(p["url"] == "" for p in seen["prs"] + seen["review_requests"] + seen["issues"] + seen["branches"] + seen["inbox"])
    assert s["prs"][0]["url"] and s["inbox"][0]["url"]

    # rate limits: GitHub's wait is respected, nothing is asked meanwhile
    fake.limit = True
    count = len(fake.calls)
    assert await tick(plugin) == s
    assert plugin.problem == "rate" and "slow down" in plugin.status() and plugin.due - time.monotonic() > 100
    assert await plugin.poll() is None and len(fake.calls) == count + 1
    fake.limit = False
    fake.low = True
    await tick(plugin)
    assert plugin.problem is None and plugin.due - time.monotonic() > 500  # 2 requests left: waits for the reset
    fake.low = False

    # offline
    plugin.config["api"] = "http://127.0.0.1:9"
    await tick(plugin)
    assert plugin.problem == "offline" and "internet" in plugin.status()
    plugin.config["api"] = "http://ghe.example.com/api/v3"
    await plugin.configure()
    await tick(plugin)
    assert plugin.problem == "address"
    plugin.config["api"] = base

    # the CLI's token is refused: it is never sent again, a new one from gh auth login is picked up
    await plugin.configure()
    await tick(plugin)
    fake.valid.discard(CLI_TOKEN)
    s = await tick(plugin)
    assert not s["connected"] and s["prs"] == [] and plugin.problem == "refused" and "gh auth login" in plugin.status()
    count = len(fake.calls)
    plugin.gh_due = 0
    await tick(plugin)
    assert len(fake.calls) == count and plugin.problem == "refused"
    gh.gh_path = lambda: script(f"print('{NEW_CLI_TOKEN}')")
    plugin.gh_due = 0
    s = await tick(plugin)
    assert s["connected"] and fake.calls[-1][2] == f"Bearer {NEW_CLI_TOKEN}"

    # a personal access token wins over the CLI
    gh.gh_path = lambda: script("sys.exit(1)")
    plugin.config["token"] = "not a token"
    await plugin.configure()
    await tick(plugin)
    assert plugin.problem == "bad_token"
    plugin.config["token"] = TOKEN
    await plugin.configure()
    s = await tick(plugin)
    assert s["connected"] and fake.calls[-1][2] == f"Bearer {TOKEN}"

    # stars, with the change since yesterday from storage
    yesterday = date.fromordinal(date.today().toordinal() - 1).isoformat()
    await plugin.storage.set("stars", {"me/app": {yesterday: 100, "2020-01-01": 1}})
    plugin.config["stars"] = ["https://github.com/me/app", "me/app", "nobody/here", "bad repo"]
    await plugin.configure()
    s = await tick(plugin)
    assert s["stars"] == [{"repo": "me/app", "stars": 120, "today": 20, "error": None},
                          {"repo": "nobody/here", "stars": None, "today": None, "error": "missing"}], s["stars"]
    history = await plugin.storage.get("stars")
    assert history == {"me/app": {yesterday: 100, date.today().isoformat(): 120}}
    count = len([c for c in fake.calls if c[1].startswith("/repos/")])
    await tick(plugin)
    assert len([c for c in fake.calls if c[1].startswith("/repos/")]) == count  # every 20 minutes only

    host.deck = {"pages": [{"widgets": [
        {"type": "github.repository", "repository": "team/lib"},
        {"type": "github.repository", "repository": "https://github.com/team/lib.git"},
        {"type": "github.stars", "repository": "team/lib"},
        {"type": "github.ci", "repos": ["team/lib", "bad name", 'x/y") { a } #']},
    ]}]}
    s = await tick(plugin)
    assert 'p0: repository(owner: "team", name: "lib")' in fake.queries[-1] and "p1:" not in fake.queries[-1]
    assert ("team/lib", "pending", False) in [(b["repo"], b["ci"], b["recent"]) for b in s["branches"]]
    rows = s["repos"]["team/lib/actions"]["items"]
    assert [r["status"] for r in rows] == ["pending", "failure"] and not rows[1]["url"]
    assert len([c for c in fake.calls if c[1].endswith("/runs")]) == 1
    assert next(r for r in s["stars"] if r["repo"] == "team/lib")["stars"] == 40
    await plugin.open_item(id=rows[0]["id"])
    assert opened[-1].endswith("/team/lib/actions/runs/4")
    assert plugin.redact("github", s)["repos"]["team/lib/actions"]["items"][0]["url"] == ""
    assert (await tick(plugin))["repos"]["team/lib/actions"]["items"] == rows

    # writes: re-run what failed last on the branch, start a workflow, mark notifications as read
    await plugin.rerun(repository="team/lib")
    assert [w[1] for w in fake.writes] == ["/repos/team/lib/actions/runs/31/rerun-failed-jobs", "/repos/team/lib/actions/runs/28/rerun-failed-jobs"]
    await plugin.rerun_run(repository="team/lib", run="5")
    await plugin.dispatch(repository="team/lib", workflow="1")
    assert fake.writes[-2][1].endswith("/runs/5/rerun-failed-jobs") and fake.writes[-1] == ("POST", "/repos/team/lib/actions/workflows/1/dispatches", {"ref": "main"})
    for call, message in ((plugin.dispatch(repository="team/lib", workflow="2"), "workflow_dispatch"),
                          (plugin.rerun(repository="nope"), "owner/repository"), (plugin.dispatch(repository="team/lib", workflow="x"), "workflow")):
        try:
            await call
            raise AssertionError(message)
        except ValueError as e:
            assert message in str(e), e
    s = await tick(plugin)
    first = s["inbox"][0]["id"]
    await plugin.read_thread(id=first)
    assert fake.writes[-1][:2] == ("PATCH", "/notifications/threads/0") and first not in {n["id"] for n in host.state["github"]["inbox"]}
    await plugin.mark_read()
    assert fake.writes[-1] == ("PUT", "/notifications", {"read": True}) and host.state["github"]["unread"] == 0
    fake.read_only = True
    try:
        await plugin.rerun_run(repository="team/lib", run="5")
        raise AssertionError("a refused write")
    except ValueError as e:
        assert "GitHub CLI" in str(e)
    fake.read_only = False
    assert [o["value"] for o in json.loads((await plugin.branches_route(type("R", (), {"query": {"repository": "team/lib"}})())).text)] == ["main", "dev"]
    assert json.loads((await plugin.workflows_route(type("R", (), {"query": {"repository": "team/lib"}})())).text) == [
        {"value": "1", "label": "CI", "icon": "play"}]
    assert json.loads((await plugin.branches_route(type("R", (), {"query": {"repository": "../x"}})())).text) == []

    # presets and state paths the core widgets can use
    texts = {p["widget"].get("text") for p in gh.GitHub.presets}
    assert {"{github.failing}", "{github.to_review}", "{github.unread}", "{github.assigned}", "{github.red}", "{github.streak}"} <= texts
    assert gh.calendar({"weeks": [{"contributionDays": [{"date": "2026-12-10", "contributionCount": 2},
                                                        {"date": "2026-12-11", "contributionCount": 0}]}]})["streak"] == 1
    assert gh.calendar(None) is None and gh.calendar({"weeks": []}) is None

    await plugin.stop()
    assert not any(secret in json.dumps(host.state) + json.dumps(host.banners) for secret in SECRETS)
    await session.close()
    await runner.cleanup()


out = io.StringIO()
with contextlib.redirect_stdout(out):
    asyncio.run(main())
assert not any(secret in out.getvalue() for secret in SECRETS), "a secret reached stdout"
sys.stdout.write(out.getvalue())
print("github: ok")

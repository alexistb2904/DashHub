import asyncio
import importlib.util
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
os.environ["DASHHUB_DATA"] = str(Path(tempfile.mkdtemp()).resolve())
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
spec = importlib.util.spec_from_file_location("forgejo_plugin", HERE / "plugin.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

TOKEN = "SECRETabcdefghij0123456789SECRETabcdefghij"
PUBLIC = "https://git.example.com/forge"
WHEN = "2026-12-11T10:00:00Z"


def sha(n):
    return f"{n:040x}"


def checks(n, *states, where="/forge/team/shop/actions/runs/7/jobs/0"):
    return {"sha": sha(n), "state": "failure" if "failure" in states else states[0] if states else "", "total_count": len(states),
            "statuses": [{"context": f"ci / job{i} (push)", "status": s, "target_url": where, "updated_at": WHEN} for i, s in enumerate(states)] or None}


def issue(path, number, title, kind="issues", **extra):
    return {"id": number, "number": number, "title": title, "updated_at": WHEN, "html_url": f"{PUBLIC}/{path}/{kind}/{number}", "due_date": None,
            "repository": {"full_name": path}, "user": {"login": "ana"}, "pull_request": {"draft": False} if kind == "pulls" else None, **extra}


class FakeForge:
    def __init__(self):
        self.calls, self.writes, self.mode, self.denied = [], [], "", ""
        self.version = "17.0.5+gitea-1.22.0"
        self.repos = [self.repo("team/shop"), self.repo("team/api", default_branch="release/1.x", private=True), self.repo("me/mirror", mirror=True), self.repo("me/docs")]
        self.status = {("team/shop", "main"): checks(1, "success", "success"), ("team/shop", sha(30)): checks(30, "success"),
                       ("team/api", "release/1.x"): checks(2, "success", "pending", where="https://ci.example.org/repos/4/pipeline/9")}
        self.review = [issue("team/api", 7, "Fix the parser", "pulls")]
        self.runs = [{"id": 90, "workflow_id": "ci.yml", "event": "push", "status": "failure"}, {"id": 91, "workflow_id": "ci.yml", "event": "push", "status": "success"},
                     {"id": 80, "workflow_id": "lint.yml", "event": "push", "status": "failure"}, {"id": 95, "workflow_id": "lint.yml", "event": "push", "status": "success"},
                     {"id": 96, "workflow_id": "e2e.yml", "event": "push", "status": "running"}]
        self.during = None

    def repo(self, path, **extra):
        return {"full_name": path, "default_branch": "main", "private": False, "mirror": False, "empty": False, "permissions": {"push": True}, **extra}

    async def handle(self, req):
        path = req.path.removeprefix("/api/v1")
        self.calls.append((req.method, path, dict(req.query)))
        if self.mode == "redirect":
            raise web.HTTPFound("https://evil.example/")
        if self.mode == "rate":
            return web.Response(status=429, headers={"Retry-After": "700"})
        if self.mode == "html":
            return web.Response(text="<html>", content_type="text/html")
        if req.headers.get("Authorization") != f"token {TOKEN}":
            return web.json_response({"message": "invalid token"}, status=401)
        if self.denied and self.denied in path:
            return web.json_response({"message": "token does not have at least one of required scope(s): [read:notification]"}, status=403)
        if req.method != "GET":
            return await self.change(req, path)
        if self.during:
            during, self.during = self.during, None
            await during()
        if path == "/user":
            return web.json_response({"id": 12, "login": "sam", "html_url": f"{PUBLIC}/sam"})
        if path == "/version":
            return web.json_response({"version": self.version})
        if path == "/repos/search":
            assert req.query["uid"] == "12"
            return web.json_response({"ok": True, "data": [r for r in self.repos if req.query.get("q", "") in r["full_name"]]})
        if path == "/notifications":
            subject = {"title": "Add a\n widget", "type": "Pull", "html_url": f"{PUBLIC}/team/shop/pulls/3", "latest_comment_html_url": f"{PUBLIC}/team/shop/pulls/3#issuecomment-55"}
            return web.json_response([{"id": 11, "updated_at": WHEN, "repository": {"full_name": "team/shop"}, "subject": subject},
                                      {"id": 12, "updated_at": WHEN, "repository": None, "subject": {"title": "Odd", "type": "Thing", "html_url": "javascript:alert(1)"}}],
                                     headers={"X-Total-Count": "21"})
        if path == "/repos/issues/search":
            if req.query["type"] == "issues":
                return web.json_response([issue("team/shop", 5, "No date"), issue("team/shop", 4, "Empty cart", due_date="2026-12-30T00:00:00Z")])
            mine = issue("team/shop", 3, "Add a widget", "pulls")
            return web.json_response(self.review if "review_requested" in req.query else [mine] if "created" in req.query else
                                     [mine, issue("team/api", 6, "Docs", "pulls", pull_request={"draft": True})])
        parts = path.split("/")
        repo, rest = "/".join(parts[2:4]), parts[4:]
        if repo.lower() not in {r["full_name"].lower() for r in self.repos}:
            return web.json_response({"message": "not found"}, status=404)
        if not rest:
            return web.json_response(next(r for r in self.repos if r["full_name"].lower() == repo.lower()))
        if rest[0] == "commits":
            return web.json_response(self.status.get((repo, "/".join(rest[1:-1])), {"state": "", "sha": "", "total_count": 0, "statuses": None}))
        if rest[0] == "pulls":
            return web.json_response({"mergeable": False, "head": {"sha": sha(30) if rest[1] == "3" else sha(60)}})
        if rest[0] == "branches":
            return web.json_response([{"name": "fix"}, {"name": "main"}])
        if rest[0] == "contents":
            return web.json_response([{"name": "ci.yml"}, {"name": "README.md"}]) if ".gitea" in path else web.json_response({"message": "no"}, status=404)
        if rest == ["actions", "runs"]:
            return web.json_response({"workflow_runs": self.runs})
        return web.json_response({"message": "not found"}, status=404)

    async def change(self, req, path):
        if self.mode == "read_only":
            return web.json_response({"message": "token does not have at least one of required scope(s), required=[write:repository], token scope=read:user"}, status=403)
        if self.mode == "refuse":
            return web.json_response({"message": "Workflow has no workflow_dispatch"}, status=422)
        self.writes.append((req.method, path, await req.json() if req.can_read_body else None))
        return web.json_response({}, status=205) if "notifications" in path else web.Response(status=204)


class FakeHost:
    def __init__(self):
        self.data, self.state, self.plugins, self.banners = Path(os.environ["DASHHUB_DATA"]), {}, {}, []
        self.deck = {"pages": []}

    def set_state(self, key, value):
        self.state[key] = json.loads(json.dumps(value))

    def notify(self, app, title, body="", sticky=False, **more):
        self.banners.append({"title": title, "body": body, **more})

    def kick(self, plugin_id=None):
        pass


async def refused(call, text):
    try:
        await call
    except RuntimeError as e:
        assert text in str(e), str(e)
        assert TOKEN not in str(e)
    else:
        raise AssertionError("not refused: " + text)


async def main():
    fake, host, opened = FakeForge(), FakeHost(), []
    app = web.Application()
    app.router.add_route("*", "/{tail:.*}", fake.handle)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 0).start()
    base = f"http://127.0.0.1:{runner.addresses[0][1]}"
    mod.open_url = opened.append
    p = mod.Forgejo(host, HERE)
    host.plugins[p.id] = p
    async with aiohttp.ClientSession(cookie_jar=aiohttp.DummyCookieJar()) as http:
        host.http = http

        async def tick(full=True):
            p.due = p.hold = 0
            if full:
                p.full_due = 0
            assert await p.poll() is None
            return host.state["forgejo"]

        def ci():
            return {r["id"]: r for r in host.state["forgejo_ci"]}

        p.config = {"url": "", "token": "", "notify": True}
        await p.start()
        await tick()
        assert not fake.calls and not host.state["forgejo"]["connected"] and p.status()[2] == "url" and p.missing_settings() == ["url", "token"]

        p.config |= {"url": base + "/", "token": TOKEN}
        await p.configure()
        s = await tick()
        assert s["connected"] and s["rerun"] and s["cancel"] and s["mark"] and p.status()[0] == "ok" and "sam" in p.status()[1]
        assert (s["red"], s["running"], s["to_review"], s["mine"], s["issues"], s["unread"], s["failing"]) == (0, 1, 1, 2, 2, 21, 0)
        rows = ci()
        assert set(rows) == {"team/shop", "team/api"} and "me/docs" in p.quiet, "a mirror is not followed, a repository without CI is asked again later"
        assert rows["team/api"]["marks"] == "sr" and rows["team/api"]["job"] == "ci / job1" and (rows["team/api"]["done"], rows["team/api"]["total"]) == (1, 2)
        assert rows["team/shop"]["act"] and not rows["team/api"]["act"], "only a run of Actions can be run again"
        mine = {m["id"]: m for m in host.state["forgejo_pulls"]["mine"]}
        assert mine["team/shop#3"]["ci"] == "success" and mine["team/shop#3"]["stuck"] and mine["team/api#6"]["draft"] and not mine["team/api#6"]["stuck"]
        assert [i["id"] for i in host.state["forgejo_issues"]] == ["team/shop#4", "team/shop#5"], "the ones with a date come first"
        first, second = host.state["forgejo_inbox"]
        assert first["title"] == "Add a widget" and first["kind"] == "pull" and first["link"] and second["kind"] == "repository" and not second["link"]
        assert not host.banners and TOKEN not in json.dumps(host.state) and "http" not in json.dumps(host.state)

        fake.calls.clear()
        assert await p.poll() is None and not fake.calls and p.interval <= mod.RUNNING_EVERY
        await tick(full=False)
        assert [c[1] for c in fake.calls] == ["/repos/team/api/commits/release/1.x/status"], "between two reads, only what is running is asked for"

        for id, page in (("team/shop#3", "/team/shop/pulls/3"), ("note/11", "/team/shop/pulls/3#issuecomment-55"), ("team/shop", "/team/shop/actions/runs/7/jobs/0"),
                         ("team/api", f"/team/api/commit/{sha(2)}")):
            await p.open_item(id=id)
            assert opened.pop() == base + page, "links go to the address from the settings, never to the CI of someone else"
        await refused(p.open_item(id="note/12"), "no longer")
        await p.open(page="reviews")
        await p.open(page="actions", repository=PUBLIC + "/team/shop/src/branch/main")
        assert opened == [f"{base}/pulls?type=review_requested", f"{base}/team/shop/actions"]
        await refused(p.open(page="repository", repository="../admin"), "Pick a repository")

        fake.status["team/shop", "main"] = checks(8, "success", "failure", "skipped")
        fake.status["team/shop", sha(30)] = checks(30, "failure")
        fake.review.append(issue("team/shop", 9, "New page", "pulls"))
        s = await tick()
        assert s["red"] == 1 and s["failing"] == 1 and host.state["forgejo_ci"][0]["job"] == "ci / job1" and host.state["forgejo_ci"][0]["marks"] == "sfk"
        assert [(b["title"], b["body"], b["kind"]) for b in host.banners] == [
            ("The CI of your pull request failed", "Add a widget · team/shop#3", "error"), ("Review requested", "New page · team/shop#9", "attention"),
            ("CI failed on shop", "main · ci / job1", "error")], host.banners
        await tick()
        assert len(host.banners) == 3, "one banner per failure"
        for kind in p.stream_deck_support:
            for keys in (1, 6):
                assert p.stream_deck({"type": kind, "show": "both"}, keys, 1)["faces"], kind
        assert p.stream_deck({"type": "forgejo.ci"}, 3, 2)["faces"][0]["do"]

        await refused(p.control(id="team/shop", what="rerun"), "Nothing failed on main")
        fake.runs[1]["status"] = "failure"
        await p.control(id="team/shop", what="rerun")
        assert fake.writes == [("POST", "/repos/team/shop/actions/runs/91/rerun", None)] and p.due == 0, "the latest run of each workflow, and only if it failed"
        assert fake.calls[-2][2]["head_sha"] == sha(8)
        fake.writes.clear()
        await p.cancel(repository="team/shop")
        assert fake.writes.pop()[1] == "/repos/team/shop/actions/runs/96/cancel"
        await refused(p.control(id="team/shop", what="delete"), "no longer")
        await refused(p.rerun(repository="team/shop", branch="nope"), "Nothing failed on nope")
        await p.run(repository="team/api", workflow="deploy.yml", inputs=["target=a=b"])
        assert fake.writes.pop() == ("POST", "/repos/team/api/actions/workflows/deploy.yml/dispatches", {"ref": "release/1.x", "inputs": {"target": "a=b"}})
        await refused(p.run(repository="team/api", workflow="../../x"), "Pick a workflow")
        await refused(p.run(repository="team/api", workflow="a.yml", inputs=["no value"]), "One per line")
        fake.mode = "refuse"
        await refused(p.run(repository="team/api", workflow="a.yml"), "no workflow_dispatch")
        fake.mode = ""
        await tick()
        await p.note_read(id="note/11")
        assert fake.writes.pop()[:2] == ("PATCH", "/notifications/threads/11") and len(host.state["forgejo_inbox"]) == 1 and host.state["forgejo"]["unread"] == 20
        await p.notes_read()
        assert fake.writes.pop()[:2] == ("PUT", "/notifications") and host.state["forgejo"]["unread"] == 0
        fake.during = lambda: p.note_read(id="note/12")
        await tick()
        assert p.due == p.full_due == 0, "a button pressed during a read asks for another one"
        fake.writes.clear()

        fake.mode = "read_only"
        await refused(p.control(id="team/shop", what="rerun"), "write:repository")
        assert not host.state["forgejo"]["rerun"] and host.state["forgejo"]["mark"], "only the buttons of the missing permission go away"
        fake.mode = ""

        for version, rerun, cancel in (("15.0.15+gitea-1.22.0", False, False), ("16.0.1+gitea-1.22.0", False, True), ("1.25.3", False, False), ("1.27.3", True, False),
                                       ("28.5.0", True, True), ("main-nightly", True, True)):
            fake.version = version
            await p.configure()
            s = await tick()
            assert (s["rerun"], s["cancel"]) == (rerun, cancel), version
            assert ("Gitea 1.26" in p.status()[1]) != rerun
        fake.version = "1.25.3"
        await p.configure()
        await tick()
        await refused(p.rerun(repository="team/shop"), "Gitea 1.26")
        fake.version = "28.5.0"
        await p.configure()
        await tick()
        fake.runs = [{"id": 5, "path": "ci.yml@refs/heads/main", "event": "push", "status": "completed", "conclusion": "failure"}]
        await p.rerun(repository="team/shop")
        assert fake.writes.pop()[1] == "/repos/team/shop/actions/runs/5/rerun-failed-jobs"

        class Req(dict):
            query = {"q": "", "repository": "team/shop"}
        listed = json.loads((await p.repos_route(Req())).text)
        assert {"value": "team/api", "label": "team/api", "icon": "lock"} in listed
        assert [b["value"] for b in json.loads((await p.branches_route(Req())).text)] == ["main", "fix"]
        assert [b["value"] for b in json.loads((await p.workflows_route(Req())).text)] == ["ci.yml"]
        try:
            await p.repos_route(Req(role="view"))
            raise AssertionError("a view-only screen listed the repositories")
        except web.HTTPForbidden:
            pass

        host.deck = {"pages": [{"widgets": [{"type": "forgejo.ci", "repos": ["Team/API", {"value": "team/gone"}]}]}]}
        p.due, p.hold = time.monotonic() + 100, 0
        await p.poll()
        assert set(ci()) == {"team/api"}
        host.deck = {"pages": []}
        await tick()

        kept = len(host.state["forgejo_ci"])
        for mode, text in (("rate", "slow down"), ("redirect", "somewhere else"), ("html", "not like a Forgejo")):
            fake.mode = mode
            s = await tick()
            assert text in p.status()[1] and s["problem"] and s["connected"] and len(host.state["forgejo_ci"]) == kept
            assert mode != "rate" or p.due - time.monotonic() > 600
            fake.calls.clear()
            assert await p.poll() is None and not fake.calls, "waits after a failure"
        fake.mode, fake.denied = "", "/notifications"
        s = await tick()
        assert "read:notification" in p.status()[1] and p.status()[2] == "token" and not s["connected"]
        fake.denied = ""

        p.config["token"] = "WRONGabcdefghij0123456789"
        await p.configure()
        s = await tick()
        fake.calls.clear()
        assert not s["connected"] and p.status()[2] == "token"
        await tick()
        assert not fake.calls, "a refused token is not sent again"

        assert mod.shape_checks({"statuses": [{"context": " / build (push)", "status": "failure"}]})[0]["job"] == "build", "a workflow without a name"
        for good in ("https://codeberg.org", "https://git.example.com:8443/forge/", "http://192.168.1.4:3000", "http://nas", "http://git.lan:3000"):
            assert mod.server_url(good), good
        for bad in ("", "http://codeberg.org", "http://8.8.8.8", "ftp://x", "https://a:b@x", "codeberg.org", "https://x:y"):
            assert not mod.server_url(bad), bad
        await p.stop()
    await runner.cleanup()


asyncio.run(main())
print("forgejo: ok")

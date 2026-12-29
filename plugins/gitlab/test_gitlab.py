import asyncio
import importlib.util
import json
import os
import re
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
os.environ["DASHHUB_DATA"] = str(Path(tempfile.mkdtemp()).resolve())
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
spec = importlib.util.spec_from_file_location("gitlab_plugin", HERE / "plugin.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

TOKEN = "glpat-SECRETabcdefghij0123456789"


def pipeline(n, status, ref="main", stages=(), jobs=()):
    return {"id": f"gid://gitlab/Ci::Pipeline/{n}", "status": status, "ref": ref, "createdAt": "2026-12-11T10:00:00Z", "finishedAt": None,
            "commit": {"title": "Ship it"}, "stages": {"nodes": [{"name": a, "status": b} for a, b in stages]},
            "jobs": {"nodes": [{"name": j, "allowFailure": soft, "stage": {"name": s}} for j, s, soft in jobs]}}


def merge(path, iid, title, **extra):
    return {"iid": str(iid), "title": title, "draft": False, "updatedAt": "2026-12-11T10:00:00Z", "webUrl": f"https://evil.example/{path}/-/merge_requests/{iid}",
            "project": {"fullPath": path}, **extra}


class FakeGitLab:
    def __init__(self):
        self.calls, self.queries, self.writes = [], [], []
        self.scopes, self.expires, self.old, self.mode = ["read_api"], (date.today() + timedelta(days=200)).isoformat(), False, ""
        self.shop = pipeline(101, "SUCCESS", stages=[("build", "success"), ("test", "success")])
        self.api = pipeline(201, "RUNNING", "master", [("build", "success"), ("test", "running"), ("deploy", "created")])
        self.reviews = [merge("team/api", 7, "Fix the parser", author={"username": "ana"})]
        self.run = {"id": "gid://gitlab/Ci::Pipeline/301", "status": "RUNNING"}
        self.latest = {"id": 101, "status": "failed"}
        self.waiting, self.during = 0, None

    def project(self, path, n, ref):
        return {"id": f"gid://gitlab/Project/{n}", "fullPath": path, "archived": False, "visibility": "private", "repository": {"rootRef": ref}}

    async def handle(self, req):
        self.calls.append((req.method, req.raw_path))
        if self.mode == "redirect":
            raise web.HTTPFound("https://evil.example/")
        if self.mode == "rate":
            return web.Response(status=429, headers={"Retry-After": "700"})
        if self.mode == "html":
            return web.Response(text="<html>", content_type="text/html")
        if req.headers.get("PRIVATE-TOKEN") != TOKEN:
            return web.json_response({"message": "401 Unauthorized"}, status=401)
        if req.path == "/api/graphql":
            answer = self.graphql((await req.json())["query"])
            if self.during:
                during, self.during = self.during, None
                await during()
            return answer
        if req.path.endswith("/personal_access_tokens/self"):
            return web.json_response({"scopes": self.scopes, "expires_at": self.expires})
        if req.method == "POST":
            if "api" not in self.scopes:
                return web.json_response({"error": "insufficient_scope", "scope": "api"}, status=403)
            self.writes.append((req.raw_path, await req.json() if req.can_read_body else None))
            if self.mode == "norun":
                return web.json_response({"message": {"base": ["Missing CI config file"]}}, status=400)
            return web.Response(status=204) if req.path.endswith("/todos/mark_as_done") else web.json_response({"id": 1}, status=201)
        if req.path.endswith("/pipelines"):
            return web.json_response([self.latest])
        if req.path.endswith("/branches"):
            return web.json_response([{"name": "fix"}, {"name": "main", "default": True}])
        return web.json_response({"default_branch": "trunk"})

    def graphql(self, query):
        self.queries.append(query)
        assert query.count("{") == query.count("}"), query
        assert set(re.findall(r"\.\.\.([A-Z])\b", query)) == set(re.findall(r"fragment ([A-Z]) ", query)), query
        if self.mode == "slow" and (query.count("fragment") > 1 or "Project/2" in query):
            return web.json_response({"errors": [{"message": "Request timed out."}]}, status=503)
        if "todos(" in query and self.old and "targetEntity" in query:
            return web.json_response({"errors": [{"message": "Field 'targetEntity' doesn't exist on type 'Todo'"}]})
        data = {"currentUser": {"username": "sam"}}
        if "auto:" in query:
            data["auto"] = {"nodes": [self.project("team/shop", 1, "main"), self.project("team/api", 2, "master"), self.project("bad path/x", 3, "main")]}
        for i, path in re.findall(r'p(\d+): project\(fullPath: "([^"]+)"', query):
            data[f"p{i}"] = self.project("team/api", 2, "master") if path.lower() == "team/api" else None
        if query.startswith("query { projects("):
            return web.json_response({"data": {"projects": {"nodes": [self.project("team/shop", 1, "main"), {**self.project("team/old", 9, "main"), "archived": True}]}}})
        for name, ids, which in re.findall(r"(\w+): projects\(ids: (\[[^\]]*\]), first: \d+\) \{ nodes \{ fullPath pipelines\((\w+): ", query):
            found = {"1": ("team/shop", self.shop), "2": ("team/api", self.api)}
            data[name] = {"nodes": [{"fullPath": found[i.rpartition("/")[2]][0], "pipelines": {"nodes": [
                found[i.rpartition("/")[2]][1] if which == "ref" else pipeline(900, "SUCCESS", "refs/merge-requests/12/head")]}} for i in json.loads(ids)]}
        if "todos(" in query:
            mine = merge("team/shop", 3, "Add  a\nwidget", detailedMergeStatus="CONFLICT", headPipeline=self.run)
            entity = {"webUrl": "https://evil.example/team/shop/-/issues/4", "iid": "4", "title": "Empty cart"}
            data["currentUser"] = {
                "reviewRequestedMergeRequests": {"count": self.waiting or len(self.reviews), "nodes": self.reviews},
                "assignedMergeRequests": {"count": 1, "nodes": [mine]},
                "authoredMergeRequests": {"count": 2, "nodes": [mine, merge("team/api", 5, "Docs", draft=True, detailedMergeStatus="DRAFT_STATUS", headPipeline=None)]},
                "todos": {"count": 21, "nodes": [
                    {"id": "gid://gitlab/Todo/11", "action": "mentioned", "body": "@sam look", "createdAt": "2026-12-11T10:00:00Z", "project": {"fullPath": "team/shop"},
                     "author": {"username": "ana"}, **({"target": entity} if self.old else {"targetUrl": entity["webUrl"] + "#note_55", "targetEntity": entity})},
                    {"id": "gid://gitlab/Todo/12", "action": "never_heard_of", "body": "Key", "author": None, "project": None, "targetUrl": "javascript:alert(1)"}]}}
            data["issues"] = {"count": 1, "nodes": [{"iid": "4", "title": "Empty cart", "webUrl": "https://evil.example/team/shop/-/work_items/4",
                                                     "updatedAt": "2026-12-11T10:00:00Z", "dueDate": "2026-12-30", "reference": "team/shop#4"}]}
        return web.json_response({"data": data})


class FakeHost:
    def __init__(self):
        self.data, self.state, self.plugins, self.banners, self.sent = Path(os.environ["DASHHUB_DATA"]), {}, {}, [], 0
        self.deck = {"pages": []}

    def set_state(self, key, value):
        if self.state.get(key) != value:
            self.sent += 1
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
    fake, host, opened = FakeGitLab(), FakeHost(), []
    app = web.Application()
    app.router.add_route("*", "/{tail:.*}", fake.handle)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    base = f"http://127.0.0.1:{runner.addresses[0][1]}"
    mod.open_url = opened.append
    p = mod.GitLab(host, HERE)
    host.plugins[p.id] = p
    async with aiohttp.ClientSession(cookie_jar=aiohttp.DummyCookieJar()) as http:
        host.http = http
        p.config = {"url": base, "token": "", "notify": True}

        async def tick(lists=True):
            p.due = p.hold = 0
            if lists:
                p.lists_due = 0
            assert await p.poll() is None
            return host.state["gitlab"]

        await p.start()
        await tick()
        assert not fake.calls and not host.state["gitlab"]["connected"] and p.status()[2] == "token"

        p.config["token"] = TOKEN
        await p.configure()
        s = await tick()
        assert len(fake.calls) == 3 and s["connected"] and not s["write"] and "sam" in p.status()[1], (fake.calls, s)
        assert (s["running"], s["red"], s["to_review"], s["mine"], s["todos"], s["issues"]) == (1, 0, 1, 2, 21, 1)
        rows = {r["project"]: r for r in host.state["gitlab_pipelines"]}
        assert rows["team/api"]["stages"] == "srw" and rows["team/api"]["at"] == "test" and rows["team/api"]["step"] == 2 and rows["team/shop"]["status"] == "success"
        mine = {m["id"]: m for m in host.state["gitlab_merges"]["mine"]}
        assert [mine["team/shop!3"][k] for k in ("title", "ci", "state")] == ["Add a widget", "running", "conflict"]
        first, second = host.state["gitlab_todos"]
        assert first["title"] == "@sam look" and first["about"] == "Empty cart" and first["link"] and second["ask"] == "other" and not second["link"]
        assert TOKEN not in json.dumps(host.state) and not host.banners and "http" not in json.dumps(host.state)
        assert p.interval <= mod.RUNNING_EVERY and not [q for q in fake.queries if "username:" in q]

        calls, sent = len(fake.calls), host.sent
        assert await p.poll() is None and len(fake.calls) == calls
        await tick(lists=False)
        assert len(fake.calls) == calls + 1 and "todos(" not in fake.queries[-1] and host.sent == sent, "the fast read asks for pipelines only"
        await p.open_item(id="team/shop!3")
        assert opened.pop() == f"{base}/team/shop/-/merge_requests/3"
        await p.open_item(id="todo/11")
        assert opened.pop() == f"{base}/team/shop/-/issues/4#note_55"
        await p.open_item(id="team/api/201")
        assert opened.pop() == f"{base}/team/api/-/pipelines/201"
        await refused(p.open_item(id="todo/12"), "no longer")
        await p.open(page="issues")
        await p.open(page="pipelines", project=base + "/team/shop/-/tree/main")
        assert opened == [f"{base}/dashboard/issues?assignee_username=sam", f"{base}/team/shop/-/pipelines"]
        await refused(p.open(page="project", project="../admin"), "Pick a project")

        fake.shop = pipeline(102, "FAILED", stages=[("build", "success"), ("test", "failed"), ("deploy", "skipped")], jobs=[("lint", "test", True), ("rspec 3/4", "test", False)])
        fake.reviews = fake.reviews + [merge("team/shop", 9, "New page", author={"username": "bob"})]
        fake.run = {**fake.run, "status": "FAILED"}
        s = await tick()
        assert s["red"] == 1 and s["failing"] == 1 and host.state["gitlab_pipelines"][0]["job"] == "rspec 3/4"
        assert [(b["title"], b["body"], b["kind"]) for b in host.banners] == [
            ("Pipeline failed on shop", "main · test · rspec 3/4", "error"),
            ("The pipeline of your merge request failed", "Add a widget · team/shop!3", "error"), ("Review requested", "New page · team/shop!9", "attention")]
        await tick()
        assert len(host.banners) == 3, "one banner per failure"
        faces = p.stream_deck({"type": "gitlab.pipelines"}, 3, 2)["faces"]
        assert faces[0]["text"] == "shop" and faces[0]["fill"] and faces[0]["do"] is None

        for kind in p.stream_deck_support:
            for keys in (1, 6):
                assert p.stream_deck({"type": kind, "show": "both"}, keys, 1)["faces"], kind
        await refused(p.control(id="team/shop/102", what="retry"), "only reads")
        assert not fake.writes
        fake.scopes, p.token_due, p.names_due = ["api"], 0, 0
        s = await tick()
        assert s["write"] and p.stream_deck({"type": "gitlab.pipelines"}, 3, 2)["faces"][0]["do"]
        await p.control(id="team/shop/102", what="retry")
        assert p.due == 0 and fake.writes.pop()[0] == "/api/v4/projects/team%2Fshop/pipelines/102/retry"
        await refused(p.control(id="team/shop/999", what="retry"), "no longer")
        await refused(p.control(id="team/shop/102", what="delete"), "no longer")
        await p.retry(project="team/shop")
        assert fake.writes.pop()[0].endswith("/pipelines/101/retry") and "ref=main" in fake.calls[-2][1]
        fake.latest = {"id": 105, "status": "running"}
        await refused(p.retry(project="team/shop"), "didn't fail")
        await p.cancel(project="team/shop", branch="feature/x")
        assert fake.writes.pop()[0].endswith("/pipelines/105/cancel") and "ref=feature" in fake.calls[-2][1]
        await p.run(project="other/thing", variables=["DEPLOY=a=b"])
        assert fake.writes.pop() == ("/api/v4/projects/other%2Fthing/pipeline", {"ref": "trunk", "variables": [{"key": "DEPLOY", "value": "a=b"}]})
        await refused(p.run(project="team/shop", variables=["no value"]), "One per line")
        fake.mode = "norun"
        await refused(p.run(project="team/shop"), "Missing CI config file")
        fake.mode = ""
        fake.writes.clear()
        await p.todo_done(id="todo/11")
        assert fake.writes.pop()[0] == "/api/v4/todos/11/mark_as_done" and len(host.state["gitlab_todos"]) == 1 and host.state["gitlab"]["todos"] == 20
        await p.todos_done()
        assert host.state["gitlab"]["todos"] == 0 and not host.state["gitlab_todos"]
        fake.during = lambda: p.todo_done(id="todo/12")
        await tick()
        assert p.due == p.lists_due == 0, "a button pressed during a read asks for another one"
        await p.poll()
        assert p.due > time.monotonic() and p.lists_due > time.monotonic()

        def reviews(waiting, *numbers):
            fake.waiting, fake.reviews = waiting, [merge("team/api", n, f"R{n}", author={"username": "ana"}) for n in numbers]
            host.banners.clear()
        for waiting, numbers, told in ((0, (7, 9), 1), (4, (1, 7), 1), (4, (2, 1), 0), (4, (7, 2), 0), (5, (3, 7), 1), (2, (1, 9), 0), (2, (3, 1), 1)):
            reviews(waiting, *numbers)
            await tick()
            assert len([b for b in host.banners if b["title"] == "Review requested"]) == told, (waiting, numbers)

        class Req(dict):
            query = {"q": 'sh"op', "project": "team/shop"}
        assert json.loads((await p.projects_route(Req())).text) == [{"value": "team/shop", "label": "team/shop", "icon": "lock"}]
        assert 'search: "sh\\"op"' in fake.queries[-1]
        assert [b["value"] for b in json.loads((await p.branches_route(Req())).text)] == ["main", "fix"]
        try:
            await p.projects_route(Req(role="view"))
            raise AssertionError("a view-only screen listed the projects")
        except web.HTTPForbidden:
            pass

        host.deck = {"pages": [{"widgets": [{"type": "gitlab.pipelines", "projects": ["Team/API", {"value": "team/gone"}], "show": "mine"}]}]}
        p.due, p.hold = time.monotonic() + 100, 0
        await p.poll()
        assert {r["project"] for r in host.state["gitlab_pipelines"]} == {"team/api"} and any(r["mine"] and r["ref"] == "!12" for r in host.state["gitlab_pipelines"])
        assert 'username: "sam"' in fake.queries[-1] and "auto:" not in fake.queries[-2]

        host.deck, fake.old = {"pages": []}, True
        await p.configure()
        s = await tick()
        assert s["connected"] and p.old and host.state["gitlab_todos"][0]["about"] == "Empty cart" and "reviewStates" not in fake.queries[-1]
        fake.old = False

        fake.mode = "slow"
        s = await tick()
        assert s["connected"] and not s["problem"] and {r["project"] for r in host.state["gitlab_pipelines"]} == {"team/shop"} and "team/api" in p.quiet
        fake.mode, calls = "", len(fake.calls)
        await tick()
        assert len(fake.calls) == calls + 1 and "Project/2" not in fake.queries[-1], "a project that is too slow is left alone for a while"
        p.quiet.clear()
        await tick()

        kept = len(host.state["gitlab_pipelines"])
        for mode, text in (("rate", "slow down"), ("redirect", "somewhere else"), ("html", "not like a GitLab")):
            fake.mode = mode
            s = await tick()
            assert text in p.status()[1] and s["problem"] and s["connected"] and len(host.state["gitlab_pipelines"]) == kept
            assert mode != "rate" or p.due - time.monotonic() > 600
            calls = len(fake.calls)
            assert await p.poll() is None and len(fake.calls) == calls, "waits after a failure"
        fake.mode = ""

        fake.expires = (date.today() + timedelta(days=3)).isoformat()
        await p.configure()
        await tick()
        assert p.status()[0] == "warn" and fake.expires in p.status()[1]
        fake.shop = pipeline(103, "SUCCESS")
        fake.api = pipeline(203, "SUCCESS", "master")
        await tick()
        assert mod.RUNNING_EVERY < p.interval <= mod.SHOWN_EVERY
        host.usage = type("Usage", (), {"reads": lambda self, *keys, strict=False: False})()
        await tick()
        assert mod.SHOWN_EVERY < p.interval <= mod.HIDDEN_EVERY

        p.config["token"] = "glpat-WRONGabcdefghij0123456789"
        await p.configure()
        s = await tick()
        calls = len(fake.calls)
        assert not s["connected"] and p.status()[2] == "token" and not host.state["gitlab_merges"]["mine"]
        await tick()
        assert len(fake.calls) == calls, "a refused token is not sent again"

        for good in ("https://gitlab.com", "https://git.example.com:8443/gitlab/", "http://192.168.1.4", "http://nas", "http://gitlab.lan:8080"):
            assert mod.server_url(good), good
        for bad in ("http://gitlab.com", "http://gitlab.com.", "http://gitlab.example.com", "http://8.8.8.8", "ftp://x", "https://a:b@x", "gitlab.com", "https://x:y"):
            assert not mod.server_url(bad), bad
        assert mod.server_url("") == mod.SITE
        await p.stop()
    await runner.cleanup()


asyncio.run(main())
print("gitlab: ok")

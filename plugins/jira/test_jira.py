import asyncio
import base64
import importlib.util
import json
import os
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = str(Path(tempfile.mkdtemp()).resolve())
spec = importlib.util.spec_from_file_location("jira_plugin", HERE / "plugin.py")
jira = importlib.util.module_from_spec(spec)
spec.loader.exec_module(jira)

TOKEN, EMAIL = "ATATTsecretjiratoken0123456789", "river@example.com"
BASIC = "Basic " + base64.b64encode(f"{EMAIL}:{TOKEN}".encode()).decode()
CLOUD_ID = "11111111-2222-3333-4444-555555555555"
TODAY = date.today()


def iso(at):
    return datetime.fromtimestamp(at, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000+0000")


def issue(n, title="A task", kind="new", prio="3", due=None, who="ME", updated=None):
    names = {"new": "To Do", "indeterminate": "In Progress", "done": "Done"}
    return {"id": str(10000 + n), "key": f"WEB-{n}", "fields": {
        "summary": title, "status": {"name": names[kind], "statusCategory": {"key": kind}}, "priority": {"id": prio, "name": "x"},
        "duedate": due.isoformat() if due else None, "updated": iso(updated or time.time() - 86400),
        "assignee": {"accountId": who, "name": who.lower(), "displayName": f"Person {who}"} if who else None}}


class FakeJira:
    def __init__(self):
        self.calls, self.fail, self.scoped, self.kanban, self.pages = [], None, False, False, 1
        self.mine = [issue(1, "Fix the login", "indeterminate", "1", TODAY - timedelta(days=1)), issue(2, "Write the notes", due=TODAY), issue(3)]
        self.auth = {BASIC, f"Bearer {TOKEN}"}

    async def api(self, req):
        path, body = req.path, await req.json() if req.can_read_body else None
        self.calls.append((req.method, path, dict(req.query), body))
        if path == "/_edge/tenant_info":
            assert "Authorization" not in req.headers
            return web.json_response({"cloudId": CLOUD_ID})
        gate = f"/ex/jira/{CLOUD_ID}"
        if req.headers.get("Authorization") not in self.auth or self.scoped != path.startswith(gate):
            return web.json_response({"message": "Client must be authenticated"}, status=401)
        path = path.removeprefix(gate)
        if self.fail:
            return web.json_response({}, status=self.fail, headers={"Retry-After": "240"} if self.fail == 429 else {"Location": "https://evil.example/"} if self.fail == 302 else {})
        if path.endswith("/myself"):
            return web.json_response({"accountId": "ME", "name": "me", "displayName": "River"})
        if path in ("/rest/api/3/search/jql", "/rest/api/2/search"):
            jql = body["jql"]
            if "nonsense" in jql:
                return web.json_response({"errorMessages": ["Field 'nonsense' does not exist."], "errors": {}}, status=400)
            rows = self.mine if jql == jira.SOURCES["mine"] else [issue(50, who="ANA"), issue(51, who=None), issue(1, kind="indeterminate"), issue(52, kind="done", who="ANA")]
            if jql.startswith("sprint = ") and self.pages > 1:
                at = int(body.get("nextPageToken") or body.get("startAt") or 0)
                rows, last = [issue(100 + at, kind="done" if at else "new")], at + 1 >= self.pages
                return web.json_response({"issues": rows, **({"total": self.pages, "startAt": at} if path.endswith("2/search") else {"isLast": last, **({} if last else {"nextPageToken": str(at + 1)})})})
            return web.json_response({"issues": rows, **({"total": len(rows)} if path.endswith("2/search") else {"isLast": True})})
        if path.endswith("/filter/my") or path.endswith("/filter/favourite"):
            return web.json_response([{"id": "10007", "name": "Release bugs", "jql": "x"}, {"id": "evil", "name": "No"}])
        if path == "/rest/agile/1.0/board":
            return web.json_response({"values": [{"id": 7, "name": "Web team", "type": "scrum"}]})
        if path == "/rest/agile/1.0/board/7":
            return web.json_response({"id": 7, "name": "Web team", "type": "kanban" if self.kanban else "scrum"})
        if path == "/rest/agile/1.0/board/7/sprint":
            now = time.time()
            return web.json_response({"values": [{"id": 31, "name": "Sprint 31", "goal": "Ship it", "startDate": iso(now - 5 * 86400), "endDate": iso(now + 4 * 86400)}]})
        if path in ("/rest/software/1.0/board/7/issue", "/rest/agile/1.0/board/7/issue"):
            return web.json_response({"issues": [issue(60, who="ANA")], "isLast": True})
        if path.endswith("/transitions") and req.method == "GET":
            def move(i, to, kind, **fields):
                return {"id": i, "name": f"Go {to}", "to": {"name": to, "statusCategory": {"key": kind}}, "fields": fields}
            return web.json_response({"transitions": [
                move("11", "In Review", "indeterminate"),
                move("21", "Done", "done", resolution={"required": True, "hasDefaultValue": False, "allowedValues": [{"id": "2", "name": "Won't Do"}, {"id": "9", "name": "Done"}]}),
                move("31", "Blocked", "new", customfield_1={"required": True, "hasDefaultValue": False})]})
        if path.endswith("/transitions") or path.endswith("/assignee"):
            return web.Response(status=204)
        return web.json_response({"errorMessages": ["Not found"]}, status=404)


class Host:
    def __init__(self, http):
        self.state, self.data, self.http, self.notes, self.kicks, self.sent = {}, Path(os.environ["DASHHUB_DATA"]), http, [], 0, 0
        self.deck = {"pages": []}

    def set_state(self, key, value):
        if self.state.get(key) != value:
            self.state[key] = json.loads(json.dumps(value))
            self.sent += 1

    def kick(self, *_):
        self.kicks += 1

    def notify(self, app, title, body="", sticky=False, **kw):
        self.notes.append((title, body, kw))

    def place(self, *widgets):
        self.deck = {"pages": [{"widgets": list(widgets)}]}


class Req(dict):
    def __init__(self, role="control", **query):
        super().__init__(role=role)
        self.query = query


async def raises(coro, *words):
    try:
        await coro
    except (ValueError, web.HTTPException) as e:
        assert all(w in str(e) for w in words), e
        assert TOKEN not in str(e)
        return
    raise AssertionError("nothing raised")


def addresses():
    site = jira.site_url
    assert site("mycompany", True) == site("https://mycompany.atlassian.net/jira/software/projects/WEB/boards/7", True) == "https://mycompany.atlassian.net"
    assert site("http://mycompany.atlassian.net", True) == "https://mycompany.atlassian.net"
    assert site("a@b.example", True) == site("", True) == ""
    assert site("https://jira.example.com/tracker/browse/WEB-1", False) == "https://jira.example.com/tracker"
    assert site("https://jira.example.com:8443/secure/Dashboard.jspa", False) == "https://jira.example.com:8443"
    assert site("http://192.168.1.20:8080", False) == "http://192.168.1.20:8080" and site("http://jira.lan", False) == "http://jira.lan"
    assert site("http://8.8.8.8", False) == site("http://jira.example.com", False) == site("https://me:pw@jira.example.com", False) == site("ftp://x.lan", False) == ""
    for text in ("7", "https://x.atlassian.net/jira/software/projects/WEB/boards/7?a=1", "https://j.lan/secure/RapidBoard.jspa?rapidView=7&view=x"):
        assert jira.BOARD.fullmatch(text)[1] == "7", text


async def main():
    addresses()
    fake, app = FakeJira(), web.Application()
    app.router.add_route("*", "/{tail:.*}", fake.api)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    base = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
    real_url = jira.site_url
    jira.site_url = lambda text, cloud: base if text else real_url(text, cloud)
    jira.GATEWAY = base + "/ex/jira/"
    opened = []
    jira.open_url = opened.append

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as http:
        host = Host(http)
        p = jira.Jira(host, HERE)
        p.config = {"hosting": "cloud", "notify": "shown"}
        await p.start()
        await p.poll()
        assert not fake.calls and "address" in p.status() and not p.wanted()
        assert set(p.missing_settings()) >= {"site", "token", "email"}
        assert {f"jira.{k}" for k in ("move", "assign", "open")} == {a for w in p.widgets for a in w["may"]}

        p.config = {"hosting": "cloud", "site": "x", "email": EMAIL, "token": TOKEN, "notify": "shown"}
        host.place({"type": "jira.issues", "source": "mine"}, {"type": "jira.issues", "source": "filter:10007"},
                   {"type": "jira.issues", "source": "nonsense = 1"}, {"type": "jira.sprint", "board": "7"}, {"type": "jira.sprint"})
        await p.configure()
        await p.poll()
        s, lists, sprint = host.state["jira"], host.state["jira_lists"], host.state["jira_sprints"]["7"]
        assert (s["connected"], s["open"], s["doing"], s["late"], s["today"], s["high"], s["current"]) == (True, 3, 1, 1, 1, 1, "WEB-1"), s
        assert [i["key"] for i in lists["mine"]["issues"]] == ["WEB-1", "WEB-2", "WEB-3"] and lists["mine"]["issues"][0]["prio"] == 4
        assert lists["nonsense = 1"] == {"error": "bad", "detail": "Field 'nonsense' does not exist."}
        assert [i.get("who") for i in lists["filter:10007"]["issues"]] == ["Person ANA", None, None, "Person ANA"] and lists["filter:10007"]["issues"][2]["me"]
        assert (sprint["name"], sprint["done"], sprint["doing"], sprint["todo"], sprint["goal"]) == ("Sprint 31", 1, 1, 2, "Ship it") and sprint["issues"][0]["key"] == "WEB-1"
        assert any(c[3] and c[3]["jql"] == "filter = 10007" for c in fake.calls) and p.status() is None
        assert TOKEN not in json.dumps(host.state) and EMAIL not in json.dumps(host.state)
        assert not host.notes

        count, sent = len(fake.calls), host.sent
        await p.poll()
        assert len(fake.calls) == count, "a button press must not read again"
        p.due = 0
        await p.poll()
        assert len(fake.calls) == count + 3 and host.sent == sent, "the sprint is kept for a while, an unchanged answer is not sent again"
        p.due = 0
        p.sprints_at["7"] -= 300
        await p.poll()
        assert len(fake.calls) == count + 7 and host.sent == sent, "names and dates of the board are kept longer"

        for pages, counted, more in ((3, 3, False), (9, 5, True)):
            fake.pages, p.due, p.sprints_at = pages, 0, {}
            await p.poll()
            sprint = host.state["jira_sprints"]["7"]
            assert (sprint["count"], sprint["done"], sprint["more"]) == (counted, counted - 1, more), "a sprint is counted over its pages"
        fake.pages = 1

        fake.mine.append(issue(9, "Old one that climbed", updated=time.time() - 864000))
        fake.mine.append(issue(8, "Fresh one", updated=time.time()))
        p.due = 0
        await p.poll()
        assert [(n[0], n[1]) for n in host.notes] == [("Assigned to you", "WEB-8 Fresh one")] and host.notes[0][2]["actions"][0]["issue"] == "WEB-8"
        fake.mine = [m for m in fake.mine if m["key"] != "WEB-8"]
        p.due = 0
        await p.poll()
        fake.mine.append(issue(8, "Fresh one", updated=time.time()))
        p.due = 0
        await p.poll()
        assert len(host.notes) == 1, "an issue put back in progress is not a new assignment"

        await p.move(issue="current", status="in review")
        assert fake.calls[-1][:2] == ("POST", "/rest/api/3/issue/WEB-1/transitions") and fake.calls[-1][3] == {"transition": {"id": "11"}}
        assert host.kicks == 1 and p.due == 0
        await p.poll()
        assert next(c[3] for c in fake.calls[::-1] if c[3] and c[3]["jql"] == jira.SOURCES["mine"])["reconcileIssues"] == [10001]
        await p.move(issue="WEB-2", status="Done")
        assert fake.calls[-1][3] == {"transition": {"id": "21"}, "fields": {"resolution": {"id": "9"}}}
        await raises(p.move(issue="WEB-2", status="Blocked"), "WEB-2", "more details")
        await raises(p.move(issue="WEB-2", status="Nowhere"), "In Review, Done, Blocked")
        await raises(p.move(issue="../../evil", status="Done"))
        await p.assign(issue="https://x.atlassian.net/browse/WEB-50")
        assert fake.calls[-1][:2] == ("PUT", "/rest/api/3/issue/WEB-50/assignee") and fake.calls[-1][3] == {"accountId": "ME"}

        await p.open()
        await p.open(page="board", board="7")
        await p.open(page="list", source="filter:10007")
        assert opened == [f"{base}/browse/WEB-1", f"{base}/secure/RapidBoard.jspa?rapidView=7", f"{base}/issues/?jql=filter%20%3D%2010007"]

        def body(r):
            return json.loads(r.body)
        assert [r["value"] for r in body(await p._sources_route(Req()))][-2:] == ["finished", "filter:10007"]
        assert body(await p._boards_route(Req(q="We&b")))[0]["label"] == "Web team" and fake.calls[-1][2]["name"] == "We&b"
        assert [(m["value"], m["form"]) for m in body(await p._moves_route(Req(issue="WEB-1")))] == [("In Review", False), ("Done", False), ("Blocked", True)]
        assert body(await p._issues_route(Req()))[1]["value"] == "WEB-1"
        for route in (p._sources_route, p._boards_route, p._moves_route, p._issues_route):
            await raises(route(Req(role="view")))
        for w in ({"type": "jira.issues"}, {"type": "jira.sprint", "board": "7"}, {"type": "jira.sprint"}):
            assert p.stream_deck(w, 3, 2)["faces"]

        kept = host.state["jira"]
        for status, problem in ((429, "wait"), (503, "error"), (302, "sends to another")):
            p.due = p.hold = 0
            fake.fail = status
            await p.poll()
            text = p.status() if isinstance(p.status(), str) else p.status()[1]
            assert problem in text and host.state["jira"] == kept and p.hold - time.monotonic() > 110, text
        count, fake.fail = len(fake.calls), None
        p.due = 0
        await p.poll()
        assert len(fake.calls) == count, "it waits before trying again"
        p.hold = 0
        await p.poll()
        assert p.status() is None

        fake.auth = set()
        p.due = 0
        await p.poll()
        assert p.status()[0] == "error" and p.status()[2] == "token" and host.state["jira"]["connected"] is False
        count = len(fake.calls)
        p.due = p.hold = 0
        await p.poll()
        assert len(fake.calls) == count, "a refused token is never sent again"

        fake.auth, fake.scoped = {BASIC}, True
        await p.configure()
        await p.poll()
        assert host.state["jira"]["connected"] and p.api.endswith(CLOUD_ID), "a token with scopes goes through the gateway"

        fake.auth, fake.scoped, fake.kanban, fake.calls = {f"Bearer {TOKEN}"}, False, True, []
        p.config = {"hosting": "server", "site": "x", "token": TOKEN, "notify": "always"}
        await p.configure()
        await p.poll()
        assert p.wanted() and host.state["jira"]["open"] == 5 and all("/api/3/" not in c[1] and "/software/" not in c[1] for c in fake.calls)
        assert host.state["jira_sprints"]["7"]["sprint"] is False and host.state["jira_sprints"]["7"]["todo"] == 1
        fake.kanban, fake.pages = False, 3
        await p.configure()
        await p.poll()
        assert host.state["jira_sprints"]["7"]["count"] == 3 and not host.state["jira_sprints"]["7"]["more"]
        await p.assign(issue="WEB-3")
        assert fake.calls[-1][3] == {"name": "me"}
        await p.stop()
    await runner.cleanup()


asyncio.run(main())
print("jira: ok")

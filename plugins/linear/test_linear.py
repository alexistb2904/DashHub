import asyncio
import importlib.util
import json
import os
import re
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
spec = importlib.util.spec_from_file_location("linear_plugin", HERE / "plugin.py")
linear = importlib.util.module_from_spec(spec)
spec.loader.exec_module(linear)

TOKEN = "lin_api_secretlinearkey0123456789"
TEAM, GONE, VIEW = "aaaaaaaa-0000-4000-8000-000000000001", "aaaaaaaa-0000-4000-8000-00000000dead", "bbbbbbbb-0000-4000-8000-000000000002"
TODAY = date.today()


def iso(at):
    return datetime.fromtimestamp(at, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def issue(n, title="A task", kind="unstarted", prio=3, due=None, who="me"):
    return {"id": f"uuid-{n:08}", "identifier": f"ENG-{n}", "title": title, "priority": prio, "dueDate": due.isoformat() if due else None, "updatedAt": iso(0),
            "url": f"https://linear.app/acme/issue/ENG-{n}/slug", "state": {"name": kind.title(), "type": kind},
            "assignee": {"isMe": who == "me", "displayName": who} if who else None}


def note(n, about=None, category="assignments", kind="issueAssignedToYou", read=False, **extra):
    return {"id": f"cccccccc-0000-4000-8000-{n:012}", "type": kind, "category": category, "createdAt": iso(time.time() - n * 60),
            "readAt": iso(time.time()) if read else None, "snoozedUntilAt": None, "actor": {"displayName": "ana"},
            **({"issue": {k: about[k] for k in ("identifier", "title", "url")}} if about else {}), **extra}


def page(rows, more=False):
    return {"nodes": rows, "pageInfo": {"hasNextPage": more, "endCursor": "c-1" if more else None}}


class FakeLinear:
    def __init__(self):
        self.calls, self.fail, self.token, self.broken, self.long = [], None, TOKEN, "", False
        self.mine = [issue(1, "Fix the login", "started", 1, TODAY - timedelta(days=1)), issue(2, "Write", "backlog", 0, TODAY), issue(3)]
        self.notes = [note(1, self.mine[0]), note(2, self.mine[0], "commentsAndReplies", "issueNewComment"), note(3, issue(7, "Read one"), read=True),
                      note(4, category="system", kind="welcome"), note(5, issue(8), snoozedUntilAt=iso(time.time() + 9999))]

    async def api(self, req):
        body = await req.json()
        query, v = body["query"], body["variables"]
        self.calls.append((query, v))
        if req.headers.get("Authorization") != self.token:
            return web.json_response({"errors": [{"message": "x", "extensions": {"code": "AUTHENTICATION_ERROR"}}]}, status=401)
        if self.fail:
            return web.json_response({"errors": [{"message": "x", "extensions": {"code": "RATELIMITED" if self.fail == 429 else "INTERNAL"}}]},
                                     status=self.fail, headers={"Retry-After": "300"})
        if "organization" in query:
            return web.json_response({"data": {"viewer": {"id": "user-me", "teams": {"nodes": [
                {"id": "other-team-id", "activeCycle": None}, {"id": TEAM, "key": "ENG", "displayName": "Engine", "activeCycle": {"id": "x"}}]}}, "organization": {"urlKey": "acme"}}})
        if "customViews" in query:
            return web.json_response({"data": {"customViews": {"nodes": [{"id": VIEW, "name": "Bugs", "modelName": "Issue"}, {"id": GONE, "name": "Plans", "modelName": "Project"}]},
                                               "teams": {"nodes": [{"id": TEAM, "key": "ENG", "displayName": "Engine", "cyclesEnabled": True}]}}})
        if "states(first" in query:
            return web.json_response({"data": {"issue": {"id": "x", "team": {"states": {"nodes": [
                {"id": "st-done", "name": "Done", "type": "completed", "position": 1}, {"id": "st-rev", "name": "In Review", "type": "started", "position": 2},
                {"id": "st-dup", "name": "Duplicate", "type": "duplicate", "position": 3}]}}}}})
        if "after: $after" in query:
            return web.json_response({"data": {"team": {"activeCycle": {"issues": page([issue(25, kind="completed")])}}}})
        if self.broken and f"{self.broken}: " in query:
            return web.json_response({"data": None, "errors": [{"message": "Internal server error", "path": [self.broken], "extensions": {"code": "INTERNAL_SERVER_ERROR"}}]})
        if query.startswith("mutation"):
            return web.json_response({"data": {a: {"success": True} for a in re.findall(r"(n\d+):", query)} or {"issueUpdate": {"success": True}}})
        data = {"mine": page(self.mine), "inbox": page(self.notes)}
        for a in re.findall(r"\b([sc]\d): ", query):
            if v[a] == GONE or (isinstance(v[a], dict) and v[a].get("team", {}).get("id", {}).get("eq") == GONE):
                return web.json_response({"data": None, "errors": [{"message": "Entity not found: Team", "path": [a], "extensions": {"type": "invalid input", "code": "INPUT_ERROR", "userError": True}}]})
            if a[0] == "c":
                now = time.time()
                data[a] = {"displayName": "Engine", "activeCycle": {"number": 12, "name": None, "startsAt": iso(now - 5 * 86400), "endsAt": iso(now + 4 * 86400), "issues": page([
                    issue(20, kind="completed"), issue(21, kind="started", who="ana"), issue(22, kind="started"), issue(23, kind="canceled"), issue(24, who=None)], self.long)}}
            else:
                data[a] = {"issues": page([issue(30, who="ana")])} if isinstance(v[a], str) else page([issue(31, who="ana")], True)
        return web.json_response({"data": data})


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


async def main():
    assert linear.place("https://linear.app/acme/view/my-bugs-0123abcdef45") == "view:0123abcdef45" and linear.place("mine") == "mine"
    assert linear.link("https://linear.app/a") and not linear.link("https://linear.app.evil.example/a") and not linear.link("javascript:x")
    fake, app = FakeLinear(), web.Application()
    app.router.add_post("/graphql", fake.api)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    linear.API = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}/graphql"
    opened = []
    linear.open_url = opened.append

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as http:
        host = Host(http)
        p = linear.Linear(host, HERE)
        p.config = {"notify": "shown"}
        await p.start()
        await p.poll()
        assert not fake.calls and "key" in p.status() and not p.wanted()

        p.config = {"token": TOKEN, "notify": "shown"}
        host.place({"type": "linear.issues"}, {"type": "linear.issues", "source": f"team:{TEAM}"}, {"type": "linear.issues", "source": f"view:{VIEW}"},
                   {"type": "linear.issues", "source": f"team:{GONE}"}, {"type": "linear.issues", "source": "typed by hand"}, {"type": "linear.cycle"}, {"type": "linear.inbox"})
        await p.configure()
        await p.poll()
        assert len(fake.calls) == 3, "the workspace, the read that names the deleted team, and the read without it"
        s, lists, cycle, inbox = host.state["linear"], host.state["linear_lists"], host.state["linear_cycles"][""], host.state["linear_inbox"]
        assert (s["open"], s["doing"], s["late"], s["today"], s["high"], s["unread"], s["current"]) == (3, 1, 1, 1, 1, 2, "ENG-1"), s
        assert lists[f"team:{GONE}"] == lists["typed by hand"] == {"error": "missing"}
        assert lists[f"team:{TEAM}"]["more"] and lists[f"view:{VIEW}"]["issues"][0]["who"] == "ana"
        assert (cycle["number"], cycle["done"], cycle["doing"], cycle["todo"], cycle["count"]) == (12, 1, 2, 1, 4) and cycle["issues"][0]["key"] == "ENG-22"
        assert [(n["key"], n["n"], n["unread"]) for n in inbox] == [("ENG-1", 2, True), ("ENG-7", 1, False), ("", 1, True)], inbox
        assert TOKEN not in json.dumps(host.state) and not host.notes and p.status() is None

        count, sent = len(fake.calls), host.sent
        await p.poll()
        assert len(fake.calls) == count
        p.due = 0
        await p.poll()
        assert len(fake.calls) == count + 1 and host.sent == sent, "one request for everything, nothing sent again"

        fake.long, p.due = True, 0
        await p.poll()
        assert fake.calls[-1][1] == {"id": TEAM, "after": "c-1"}
        cycle = host.state["linear_cycles"][""]
        assert (cycle["done"], cycle["count"], cycle["more"]) == (2, 5, False), "a long cycle is counted whole"
        fake.broken, p.due = "c0", 0
        await p.poll()
        until, sure = p.gone[("c", "")]
        assert host.state["linear_cycles"][""] == cycle and not sure and until - time.monotonic() < 300 and p.status() is None, "a failure at Linear is not a deleted team"
        assert p.gone[("s", f"team:{GONE}")][1]
        fake.broken, fake.long, p.gone = "", False, {k: v for k, v in p.gone.items() if v[1]}

        fake.notes.insert(0, note(0, issue(9, "Fresh one")))
        fake.notes.insert(0, note(90, issue(10, "Taken away"), kind="issueUnassignedFromYou"))
        p.due = 0
        await p.poll()
        assert [(n[0], n[1]) for n in host.notes] == [("Assigned to you", "ENG-9 Fresh one")], host.notes

        await p.move(issue="current", status="in review")
        assert fake.calls[-1][1] == {"id": "ENG-1", "input": {"stateId": "st-rev"}} and p.due == 0 and host.kicks == 1
        await raises(p.move(issue="ENG-1", status="Duplicate"), "In Review, Done")
        await p.priority(issue="ENG-2", priority="1")
        assert fake.calls[-1][1] == {"id": "ENG-2", "input": {"priority": 1}}
        await raises(p.priority(issue="ENG-2", priority="9"))
        await p.assign(issue="https://linear.app/acme/issue/ENG-30/slug")
        assert fake.calls[-1][1] == {"id": "ENG-30", "input": {"assigneeId": "user-me"}}
        first = host.state["linear_inbox"][2]
        assert first["key"] == "ENG-1"
        await p.read(note=first["id"])
        assert sorted(v for k, v in fake.calls[-1][1].items() if k != "at") == sorted(n["id"] for n in fake.notes if (n.get("issue") or {}).get("identifier") == "ENG-1")
        await p.read_all()
        assert len(fake.calls[-1][1]) == 6

        await p.open()
        await p.open(page="note", note=first["id"])
        await p.open(page="issue", issue="ENG-500")
        await p.open(page="inbox")
        assert opened == ["https://linear.app/acme/issue/ENG-1/slug"] * 2 + ["https://linear.app/acme/issue/ENG-500", "https://linear.app/acme/inbox"]

        def body(r):
            return json.loads(r.body)
        assert [r["value"] for r in body(await p._sources_route(Req()))][-2:] == [f"team:{TEAM}", f"view:{VIEW}"]
        assert [r["value"] for r in body(await p._teams_route(Req()))] == ["", TEAM]
        assert [r["value"] for r in body(await p._states_route(Req(issue="ENG-1")))] == ["In Review", "Done"]
        for route in (p._sources_route, p._teams_route, p._states_route, p._issues_route):
            await raises(route(Req(role="view")))
        for w in ({"type": "linear.issues"}, {"type": "linear.cycle"}, {"type": "linear.inbox"}):
            assert len(p.stream_deck(w, 3, 2)["faces"]) > 1

        kept = host.state["linear"]
        for status, word in ((429, "wait"), (500, "error")):
            p.due = p.hold = 0
            fake.fail = status
            await p.poll()
            assert word in p.status() and host.state["linear"] == kept and p.hold - time.monotonic() > 110
        fake.fail, count = None, len(fake.calls)
        p.due = 0
        await p.poll()
        assert len(fake.calls) == count, "it waits before trying again"
        fake.token = "another"
        p.hold = 0
        await p.poll()
        assert p.status()[0] == "error" and host.state["linear"]["connected"] is False
        count, p.due, p.hold = len(fake.calls), 0, 0
        await p.poll()
        assert len(fake.calls) == count, "a refused key is never sent again"
        await p.stop()
    await runner.cleanup()


asyncio.run(main())
print("linear: ok")

import asyncio
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = str(Path(tempfile.mkdtemp()).resolve())
spec = importlib.util.spec_from_file_location("todoist_plugin", HERE / "plugin.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

TOKEN = "0123456789abcdef0123456789abcdef01234567"
EMAIL = "someone-private@example.com"
ZONE = ZoneInfo("America/New_York")
NOON = datetime(2026, 12, 23, 12, 0, tzinfo=ZONE)
TODAY = NOON.date()


def day(n):
    return (TODAY + timedelta(days=n)).isoformat()


def task(tid, content, due=None, project="PRO_WORK", priority=1, repeats=False, tz=None, **extra):
    out = {"id": tid, "content": content, "project_id": project, "section_id": None, "parent_id": None, "priority": priority, "child_order": 1,
           "order_key": tid, "checked": False, "is_deleted": False, "responsible_uid": None, "description": "private note",
           "due": {"date": due, "timezone": tz, "string": "every day" if repeats else "once", "lang": "en", "is_recurring": repeats} if due else None}
    return {**out, **extra}


class FakeTodoist:
    def __init__(self):
        self.calls, self.commands, self.done_uuids, self.fail, self.lost, self.serial, self.gate, self.pages = [], [], set(), None, False, 1, None, 1
        self.user = {"id": "ME_1", "token": TOKEN, "email": EMAIL, "daily_goal": 8, "next_week": 1, "lang": "fr",
                     "tz_info": {"timezone": "America/New_York", "hours": -5, "minutes": 0}}
        self.projects = [{"id": "PRO_INBOX", "name": "Inbox", "inbox_project": True, "order_key": "a0"}, {"id": "PRO_WORK", "name": "Work", "order_key": "a1"},
                         {"id": "PRO_SUB", "name": "Clients", "parent_id": "PRO_WORK", "order_key": "a0"}, {"id": "PRO_OLD", "name": "Old", "is_archived": True}]
        self.sections = [{"id": "SEC_B", "name": "Second", "project_id": "PRO_WORK", "order_key": "b"}, {"id": "SEC_A", "name": "First", "project_id": "PRO_WORK", "order_key": "a"}]
        self.filters = [{"id": "FIL_1", "name": "Important", "query": "p1, @home & today", "order_key": "a"}]
        self.items = {t["id"]: t for t in [
            task("T_LATE", "Call **the bank** [now](https://example.com/x)", day(-2), priority=4),
            task("T_PAST", "Stand-up", day(0) + "T09:30:00.000000"),
            task("T_SOON", "Review", day(0) + "T18:00:30Z", tz="Europe/Paris"),
            task("T_DAILY", "Water the plants", day(0), project="PRO_INBOX", repeats=True, priority=3),
            task("T_ANY", "No hour", day(0)),
            task("T_TOM", "Tomorrow's thing", day(1)),
            task("T_FAR", "Far away", day(20)),
            task("T_NONE", "Someday", section_id="SEC_B"),
            task("T_PARENT", "Parent", section_id="SEC_A"),
            task("T_CHILD", "Child", section_id="SEC_A", parent_id="T_PARENT"),
            task("T_OTHER", "Someone else's", day(0), responsible_uid="THEM"),
            task("T_ARCH", "In an archived project", day(0), project="PRO_OLD"),
        ]}
        self.changed = set()

    def run(self, command):
        kind, args = command["type"], command["args"]
        self.commands.append(command)
        t = self.items.get(args["id"])
        if not t:
            return {"error_tag": "ITEM_NOT_FOUND", "http_code": 404}
        if command["uuid"] in self.done_uuids:
            return "ok"
        self.done_uuids.add(command["uuid"])
        if kind == "item_close" and (t["due"] or {}).get("is_recurring"):
            t["due"] = {**t["due"], "date": day(1)}
        elif kind == "item_close":
            for one in [t, *(c for c in self.items.values() if c["parent_id"] == t["id"])]:
                one["checked"] = True
                self.changed.add(one["id"])
        elif kind == "item_update":
            if "due" in args:
                t["due"] = {"string": "x", "lang": "en", "timezone": None, "is_recurring": "string" in args["due"], **args["due"]}
            t["priority"] = args.get("priority", t["priority"])
        elif kind == "item_move":
            t["project_id"] = args["project_id"]
        self.changed.add(t["id"])
        return "ok"

    async def api(self, req):
        path = "/" + req.match_info["tail"]
        form = dict(await req.post()) if path == "/sync" else {}
        self.calls.append((path, form or dict(req.query)))
        if req.headers.get("Authorization") != f"Bearer {TOKEN}":
            return web.Response(status=401)
        if self.fail == "rate":
            return web.Response(status=429, headers={"Retry-After": "200"})
        if self.fail:
            return web.Response(status=self.fail, text="oops")
        if path == "/sync":
            status = {c["uuid"]: self.run(c) for c in json.loads(form.get("commands", "[]"))}
            if self.gate and "commands" in form:
                await self.gate.wait()
            if self.lost:
                self.lost = False
                return web.Response(status=503)
            full = form["sync_token"] == "*"
            if not full:
                assert form["sync_token"] == f"cursor-{self.serial}"
                self.serial += 1
            out = {"full_sync": full, "sync_token": f"cursor-{self.serial}", "sync_status": status,
                   "items": [t for t in self.items.values() if not t["checked"] and not t.get("gone")] if full else [self.items[i] for i in self.changed]}
            if full:
                out.update(user=self.user, projects=self.projects, sections=self.sections, filters=self.filters,
                           stats={"days_items": [{"date": day(0), "total_completed": 3}]}, full_sync_date_utc=NOON.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
            self.changed = set()
            return web.json_response(out)
        if path == "/tasks/filter":
            if req.query["lang"] == "fr" and "today" in req.query["query"] or "nonsense" in req.query["query"]:
                return web.json_response({"error_tag": "INVALID_SEARCH_QUERY"}, status=400)
            if self.pages > 1:
                at = int(req.query.get("cursor") or 0)
                return web.json_response({"results": [{"id": ["T_ANY", "T_SOON"][at % 2]}], "next_cursor": str(at + 1) if at + 1 < self.pages else None})
            return web.json_response({"results": [{"id": i} for i in (["T_LATE"] if req.query["query"] == "p1" else ["T_DAILY", "T_LATE"])], "next_cursor": None})
        if path == "/tasks/quick":
            text = (await req.json())["text"]
            if self.lost == "before":
                self.lost = False
                return web.Response(status=503)
            self.items["T_NEW"] = task("T_NEW", text.replace(" #Clients", ""), project="PRO_SUB" if "#Clients" in text else "PRO_INBOX")
            self.changed.add("T_NEW")
            if self.lost:
                self.lost = False
                return web.Response(status=503)
            return web.json_response(self.items["T_NEW"])
        return web.Response(status=404)


class Host:
    def __init__(self, http):
        self.state, self.data, self.http, self.notes, self.sent, self.kicks = {}, Path(os.environ["DASHHUB_DATA"]), http, [], 0, 0
        self.deck = {"pages": []}

    def show(self, *widgets):
        self.deck = {"pages": [{"id": "p", "widgets": [{"id": str(i), "x": 0, "y": 0, "w": 4, "h": 4, **w} for i, w in enumerate(widgets)]}]}

    def set_state(self, key, value):
        json.dumps(value)
        self.sent += self.state.get(key) != value
        self.state[key] = value

    def kick(self, *_):
        self.kicks += 1

    def notify(self, app, title, body="", sticky=False, **kw):
        self.notes.append((title, body, kw))


async def until(check, what):
    for _ in range(400):
        if check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError(what)


async def main():
    fake = FakeTodoist()
    app = web.Application()
    app.router.add_route("*", "/api/v1/{tail:.*}", fake.api)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    mod.API = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}/api/v1"
    at = [NOON.timestamp()]
    mod.clock = lambda: at[0]
    mod.UNDO = 0.3
    opened = []
    mod.open_url = opened.append
    session = aiohttp.ClientSession()
    host = Host(session)
    root = lambda: host.state["todoist"]
    rows = lambda view="today": host.state["todoist_views"][view]["rows"]
    ids = lambda view="today": [r["id"] for r in rows(view)]

    async def tick():
        p.due = 0
        assert await p.poll() is None

    async def refused(coro, words):
        try:
            await coro
        except ValueError as e:
            assert words in str(e), e
        else:
            raise AssertionError("accepted: " + words)

    p = mod.Todoist(host, HERE)
    p.config = {}
    await p.start()
    await tick()
    assert not root()["connected"] and "token" in p.status() and not fake.calls
    p.config = {"token": "not a token!"}
    assert "look like" in p.status()

    host.show({"type": "todoist.tasks"}, {"type": "todoist.tasks", "view": "upcoming"}, {"type": "todoist.tasks", "view": "project", "project": "PRO_WORK"},
              {"type": "todoist.next", "view": "filter", "filter": "FIL_1"})
    p.config = {"token": TOKEN, "notify": True}
    await p.configure()
    await tick()
    s = root()
    assert p.status() is None, p.status()
    assert ids() == ["T_LATE", "T_PAST", "T_SOON", "T_DAILY", "T_ANY"], ids()
    assert (s["overdue"], s["today"], s["left"], s["inbox"], s["done_today"], s["goal"], s["day"]) == (2, 3, 5, 1, 3, 8, day(0)), s
    first = rows()[0]
    assert first["text"] == "Call the bank now" == s["next"] and first["p"] == 1 and first["late"] and first["project"] == "Work" and first["group"] == "late"
    assert rows()[1]["time"] == "09:30" and rows()[2]["time"] == "13:00" and rows()[3]["repeats"]
    assert ids("upcoming")[-1] == "T_TOM" and rows("upcoming")[-1]["group"] == day(1) and "T_FAR" not in ids("upcoming")
    tree = [(r["id"], r.get("group", ""), r.get("sub", 0)) for r in rows("project:PRO_WORK")]
    assert tree[-3:] == [("T_PARENT", "First", 0), ("T_CHILD", "First", 1), ("T_NONE", "Second", 0)], tree
    assert "T_OTHER" in ids("project:PRO_WORK") and "T_ARCH" not in json.dumps(host.state)
    assert ids("filter:FIL_1") == ["T_LATE", "T_DAILY"] and host.state["todoist_views"]["filter:FIL_1"]["name"] == "Important"
    asked = [c[1] for c in fake.calls if c[0] == "/tasks/filter"]
    assert [(a["query"], a["lang"]) for a in asked] == [("p1", "fr"), ("@home & today", "fr"), ("@home & today", "en")], asked
    assert "private note" not in json.dumps(host.state)

    count, sent = len(fake.calls), host.sent
    await p.poll()
    assert len(fake.calls) == count, "a button press asks Todoist nothing"
    await tick()
    assert len(fake.calls) == count + 1 and fake.calls[-1][1]["sync_token"].startswith("cursor-") and host.sent == sent, "at rest: one small request, nothing published"

    # A tick shows at once, can be undone, and only leaves after the delay.
    await p.complete(id="T_DAILY")
    assert next(r for r in rows() if r["id"] == "T_DAILY")["done"] and root()["done_today"] == 4 and root()["today"] == 2 and not fake.commands
    await p.undo(id="T_DAILY")
    await asyncio.sleep(0.5)
    assert not fake.commands and not rows()[3]["done"] and root()["done_today"] == 3
    await refused(p.undo(id="T_DAILY"), "Too late")

    # An answer lost on the way: the same command goes again with the same id, so a recurring task moves on once.
    mod.BACKOFF, mod.RETRY = (0,), 0.1
    fake.lost = True
    await p.complete(id="T_DAILY")
    await p.complete(id="T_LATE")
    await until(lambda: not p.closing and not p.outbox and "T_LATE" not in ids() + ids("filter:FIL_1"), "ticks sent")
    assert len(fake.commands) == 4 and len({c["uuid"] for c in fake.commands}) == 2 and {c["type"] for c in fake.commands} == {"item_close"}
    assert ids() == ["T_PAST", "T_SOON", "T_ANY"] and "T_DAILY" in ids("upcoming") and ids("filter:FIL_1") == ["T_DAILY"], (ids(), ids("filter:FIL_1"))

    await p.complete_next()
    assert [r["id"] for r in rows() if r["done"]] == ["T_PAST"], "what is late comes first"
    await p.undo()
    await p.complete(id="T_PARENT")
    fake.commands.clear()
    await p.stop()
    assert [c["args"]["id"] for c in fake.commands] == ["T_PARENT"], "a tick still waiting is sent when the extension stops"

    # Moving a task keeps its hour, its time zone and what makes it recurring.
    fake.commands.clear()
    await p.postpone(id="T_SOON", day="tomorrow")
    await p.postpone(id="T_PAST", day="week")
    await p.postpone(id="T_DAILY", day="today")
    due = [c["args"]["due"] for c in fake.commands]
    assert due == [{"date": day(1) + "T18:00:30Z", "timezone": "Europe/Paris"}, {"date": "2026-12-28T09:30:00.000000"},
                   {"date": day(0), "string": "every day", "lang": "en"}], due
    assert ids() == ["T_DAILY", "T_ANY"], ids()
    await refused(p.postpone(id="T_LATE", day="today"), "no longer")

    fake.commands.clear()
    await p.add(text=" Buy   milk ", project="work", day="today", priority="1")
    assert [(c["type"], c["args"]) for c in fake.commands] == [
        ("item_move", {"id": "T_NEW", "project_id": "PRO_WORK"}), ("item_update", {"id": "T_NEW", "due": {"date": day(0)}, "priority": 4})], fake.commands
    assert ids()[0] == "T_NEW" and not host.notes, "a task that shows up in a list needs no banner"
    fake.commands.clear()
    del fake.items["T_NEW"]
    host.show({"type": "todoist.tasks"})
    await p.add(text="Buy bread #Clients", project="PRO_WORK")
    assert not fake.commands and host.notes.pop()[1] == "Buy bread · Clients", "the project in the text wins"
    del fake.items["T_NEW"], p.tasks["T_NEW"]
    await p.add(text="Call about order #123", project="PRO_WORK")
    assert [c["type"] for c in fake.commands] == ["item_move"] and host.notes.pop()[1] == "Call about order #123 · Work", "a # that is no project leaves the one picked"

    # Quick Add answers with an error: the task it made anyway is found and finished, never added twice.
    fake.commands.clear()
    del fake.items["T_NEW"], p.tasks["T_NEW"]
    fake.lost = True
    await p.add(text="Buy bread", project="PRO_WORK", priority="2")
    assert [c["args"] for c in fake.commands] == [{"id": "T_NEW", "project_id": "PRO_WORK"}, {"id": "T_NEW", "priority": 3}] and host.notes.pop()[1] == "Buy bread · Work"
    fake.lost = "before"
    await refused(p.add(text="Buy bread"), "may already be there")
    await refused(p.add(text="  "), "first")

    # The banner comes at the due time, once, and a tick made before it cancels it.
    fake.items["T_RING"] = task("T_RING", "Take the cake out", day(0) + "T12:30:00")
    fake.changed.add("T_RING")
    await tick()
    assert not host.notes and rows()[0]["id"] == "T_RING" and "late" not in rows()[0]
    count, at[0] = len(fake.calls), NOON.timestamp() + 1801
    await p.poll()
    assert [n[0] for n in host.notes] == ["Take the cake out"] and host.notes[0][2]["actions"] == [{"do": "todoist.complete", "id": "T_RING"}]
    assert rows()[0]["late"] and len(fake.calls) == count, "the clock alone turns a task late"
    await tick()
    assert len(host.notes) == 1
    at[0] = NOON.timestamp() + 12.5 * 3600
    await p.poll()
    assert root()["day"] == day(1) and "T_DAILY" in ids() and rows()[0]["late"], "a new day starts at midnight in the account's time zone"
    at[0] = NOON.timestamp()
    host.notes.clear()

    # Task gone elsewhere, filter typed by hand, unknown project.
    host.show({"type": "todoist.tasks", "view": "filter", "filter": "nonsense ("}, {"type": "todoist.tasks", "view": "project", "project": "PRO_GONE"},
              {"type": "todoist.next", "view": "project", "project": "clients"}, {"type": "todoist.tasks", "view": "project"})
    await p.poll()
    views = host.state["todoist_views"]
    assert views["filter:nonsense ("]["bad"] and views["project:PRO_GONE"]["bad"] and "bad" not in views["project:clients"] and views["project:"]["name"] == "Inbox"
    host.show({"type": "todoist.tasks"}, {"type": "todoist.next"})
    del fake.items["T_ANY"]
    await p.complete(id="T_ANY")
    await until(lambda: host.notes, "a refusal is told")
    assert "refused" in host.notes.pop()[0]

    # A tick made while another one is on its way: the first is closed for good and can't be undone, the second still can.
    for tid in ("T_ONE", "T_TWO"):
        fake.items[tid] = task(tid, tid, day(0))
        fake.changed.add(tid)
    await tick()
    fake.commands.clear()
    fake.gate = asyncio.Event()
    await p.complete(id="T_ONE")
    await until(lambda: fake.commands, "the first tick leaves")
    await p.complete(id="T_TWO")
    await refused(p.undo(id="T_ONE"), "Too late")
    await p.undo(id="T_TWO")
    fake.gate.set()
    await until(lambda: not p.closing and not p.outbox, "the first tick lands")
    fake.gate = None
    assert len(fake.commands) == 1 and "T_ONE" not in ids() and "T_TWO" in ids()

    # Nothing left this PC: it can still be undone.
    api, mod.API = mod.API, "http://127.0.0.1:9/api/v1"
    await p.complete(id="T_TWO")
    await until(lambda: p.outbox and p.failures and not p.lock.locked(), "the tick could not leave")
    await p.undo(id="T_TWO")
    mod.API = api
    await tick()
    assert "T_TWO" in ids() and len(fake.commands) == 1

    # A refused token keeps the ticks, a 403 is only a bad moment, and saving the same token tries again.
    await p.complete(id="T_TWO")
    fake.fail = 403
    await tick()
    assert "http_403" in p.status() and not p.rejected and p.closing
    fake.fail = 401
    await tick()
    assert p.rejected and "refused" in p.status() and len(p.outbox) == 1
    fake.fail = None
    await p.configure()
    await tick()
    assert p.status() is None and not p.closing and not p.outbox and fake.commands[-1]["args"] == {"id": "T_TWO"} and "T_TWO" not in ids()

    host.show({"type": "todoist.tasks", "view": "filter", "filter": "p4"})
    for fake.pages, more in ((3, None), (9, True)):
        p.stamp += 1
        await tick()
        assert host.state["todoist_views"]["filter:p4"].get("more") is more
    fake.pages = 1
    host.show({"type": "todoist.tasks"}, {"type": "todoist.next"})
    await tick()

    faces = p.stream_deck({"type": "todoist.next"}, 2, 1)["faces"]
    assert faces[0]["do"] == [{"do": "todoist.complete", "id": rows()[0]["id"]}] and faces[1]["t"] == "big"
    assert len(p.stream_deck({"type": "todoist.tasks"}, 1, 1)["faces"]) == 1

    class Req(dict):
        remote = "192.168.1.20"
    projects = json.loads((await p._projects_route(Req(role="admin"))).text)
    assert projects == [{"value": "PRO_INBOX", "label": "Inbox"}, {"value": "PRO_WORK", "label": "Work"}, {"value": "PRO_SUB", "label": "Work / Clients"}], projects
    assert json.loads((await p._filters_route(Req(role="admin"))).text) == [{"value": "FIL_1", "label": "Important"}]
    try:
        await p._projects_route(Req(role="view"))
        raise AssertionError("a view-only screen read the projects")
    except web.HTTPForbidden:
        pass

    await p.open(id=rows()[0]["id"])
    await p.open()
    assert opened == [mod.TASK_URL + rows()[0]["id"], "https://app.todoist.com/app/today"]

    mod.BACKOFF = (60, 120)
    kept = root()
    fake.fail = "rate"
    await tick()
    assert root() == kept and "slow down" in p.status() and p.due - time.monotonic() > 150
    fake.fail = 500
    await tick()
    assert root() == kept and "http_500" in p.status()
    fake.fail, api, mod.API = None, mod.API, "http://127.0.0.1:9/api/v1"
    await tick()
    assert "internet" in p.status() and root() == kept
    await refused(p.postpone(id=rows()[0]["id"]), "internet")
    assert not p.outbox
    mod.API = api

    await p.stop()
    p.config = {"token": "f" * 40}
    await p.configure()
    await tick()
    assert "refused" in p.status() and not root()["connected"] and host.state["todoist_views"] == {}
    count = len(fake.calls)
    await tick()
    assert len(fake.calls) == count, "a refused token is not tried again"
    await refused(p.add(text="Buy milk"), "refused")

    everything = json.dumps(host.state) + json.dumps(host.notes) + json.dumps([c[0] for c in fake.calls])
    assert TOKEN not in everything and EMAIL not in everything and EMAIL not in repr(vars(p))
    assert not any(TOKEN in json.dumps(c[1]) for c in fake.calls), "the token goes in a header only"
    await p.stop()
    await session.close()
    await runner.cleanup()


out = io.StringIO()
with contextlib.redirect_stdout(out):
    asyncio.run(main())
assert TOKEN not in out.getvalue()
print("todoist: ok")

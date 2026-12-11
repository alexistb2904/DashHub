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

import aiohttp
from aiohttp import web
from aiohttp.test_utils import make_mocked_request

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("trello_plugin", HERE / "plugin.py")
trello = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trello)

KEY = "0123456789abcdef0123456789abcdef"
TOKEN = "ATTAsecrettoken0123456789abcdefghijklmnopqrstuvwxyz"
SECRETS = (KEY, TOKEN)
B1, B2, B3 = "b" * 24, "c" * 24, "d" * 24
NOON = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)


def iso(local):
    return local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def card(cid, name, due, members=("ME",), lst="L1", **extra):
    return {"id": cid, "name": name, "due": iso(due) if due else None, "dueComplete": False, "idList": lst, "idMembers": list(members),
            "shortUrl": f"https://trello.com/c/{cid[:8]}", "labels": [], **extra}


class FakeTrello:
    def __init__(self):
        self.calls, self.fail = [], None
        self.boards = [
            {"id": B1, "name": "Work", "lists": [{"id": "L1", "name": "Doing"}, {"id": "L2", "name": "Review"}]},
            {"id": B2, "name": "Home", "lists": [{"id": "L3", "name": "Chores"}]},
            {"id": B3, "name": "Old", "closed": True, "lists": []},
        ]
        self.cards = {
            B1: [
                card("1" * 24, "Fix the login", NOON - timedelta(hours=2), labels=[
                    {"name": "Bug", "color": "red"}, {"name": "", "color": "sky_dark"}, {"name": "x", "color": "url(evil)"}]),
                card("2" * 24, "Ship it", NOON + timedelta(hours=6), lst="L2"),
                card("3" * 24, "Write the notes", NOON + timedelta(days=3)),
                card("4" * 24, "Plan Q1", NOON + timedelta(days=10)),
                card("5" * 24, "Far away", NOON + timedelta(days=20)),
                card("6" * 24, "Done already", NOON - timedelta(days=1), dueComplete=True),
                card("7" * 24, "Someone else's", NOON + timedelta(hours=1), members=("OTHER",)),
                card("8" * 24, "No date", None),
                card("9" * 24, "Archived list", NOON, lst="L9"),
                card("a" * 24, "Odd link", NOON + timedelta(days=2), shortUrl="https://evil.example/c/x"),
            ],
            B2: [card("e" * 24, "Water the plants", NOON + timedelta(hours=3), lst="L3")],
        }

    async def api(self, req):
        path = "/" + req.match_info["tail"]
        self.calls.append((path, dict(req.query)))
        if req.headers.get("Authorization") != f'OAuth oauth_consumer_key="{KEY}", oauth_token="{TOKEN}"':
            return web.Response(status=401, text="invalid token")
        if self.fail == "rate":
            return web.Response(status=429, text="slow down", headers={"Retry-After": "200"})
        if self.fail:
            return web.Response(status=self.fail, text="oops")
        if path == "/members/me":
            return web.json_response({"id": "ME"})
        if path == "/members/me/boards":
            return web.json_response(self.boards)
        if path.startswith("/boards/") and path.endswith("/cards"):
            return web.json_response(self.cards.get(path.split("/")[2], []))
        return web.Response(status=404)


class Host:
    def __init__(self, http):
        self.state, self.data, self.http, self.notes = {}, Path(os.environ["DASHHUB_DATA"]), http, []

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass

    def notify(self, app, title, body="", sticky=False, **kw):
        self.notes.append((title, body, kw))


async def main():
    fake = FakeTrello()
    app = web.Application()
    app.router.add_route("*", "/1/{tail:.*}", fake.api)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    trello.API = f"http://127.0.0.1:{port}/1"
    clock = [NOON.timestamp()]
    trello.clock = lambda: clock[0]
    opened = []
    trello.open_url = opened.append
    session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8))
    host = Host(session)
    state = lambda: host.state["trello"]
    base = {"boards": [], "mine": True, "days": 14, "notify": True}

    async def tick(plugin):
        plugin.due = 0
        s = await plugin.poll()
        if s is not None:
            host.set_state("trello", s)

    # Setup steps, each with what to do next.
    plugin = trello.Trello(host, HERE)
    plugin.config = dict(base)
    await plugin.start()
    await tick(plugin)
    assert state() == trello.BLANK and "API key" in plugin.status() and not fake.calls
    plugin.config = {**base, "key": "the-secret-not-the-key"}
    assert "32" in plugin.status()
    plugin.config = {**base, "key": KEY}
    assert plugin.status() == plugin.t("trello.status_need_token", url=trello.AUTHORIZE + KEY)
    assert "scope=read" in plugin.status() and "expiration=never" in plugin.status() and "name=DashHub" in plugin.status()
    plugin.config = {**base, "key": KEY, "token": "has spaces, quotes\""}
    await tick(plugin)
    assert "token" in plugin.status() and not fake.calls

    # Every open board, cards assigned to me with a due date in the next 14 days, soonest first.
    plugin.config = {**base, "key": f" {KEY} ", "token": TOKEN}
    await plugin.configure()
    await tick(plugin)
    s = state()
    assert plugin.status() is None, plugin.status()
    names = [c["name"] for c in s["cards"]]
    assert names == ["Fix the login", "Water the plants", "Ship it", "Odd link", "Write the notes", "Plan Q1"], names
    assert s["overdue"] == 1 and s["due_today"] == 2 and s["this_week"] == 2 and s["count"] == 6, s
    first = s["cards"][0]
    assert first["group"] == "overdue" and first["overdue"] and first["board"] == "Work" and first["list"] == "Doing"
    assert first["labels"] == [{"name": "Bug", "color": "red"}, {"name": "", "color": "sky_dark"}, {"name": "x", "color": None}]
    assert first["url"] == "https://trello.com/c/11111111" and first["due"] == int((NOON - timedelta(hours=2)).timestamp())
    assert [c["group"] for c in s["cards"]] == ["overdue", "today", "today", "week", "week", "later"]
    assert s["cards"][1]["board"] == "Home" and s["cards"][2]["list"] == "Review"
    odd = next(c for c in s["cards"] if c["name"] == "Odd link")
    assert odd["url"] == ""
    paths = [c[0] for c in fake.calls]
    assert paths == ["/members/me", "/members/me/boards", f"/boards/{B1}/cards", f"/boards/{B2}/cards"], paths
    assert fake.calls[2][1] == {"fields": trello.CARD_FIELDS}
    assert fake.calls[1][1] == {"filter": "open", "fields": "name,closed", "lists": "open", "list_fields": "name,closed"}
    assert not any(secret in json.dumps(fake.calls) for secret in SECRETS), "the key and the token go in a header only"
    assert not host.notes, "cards already late at start cause no banner"

    seen = plugin.redact("trello", s)
    assert all(c["url"] == "" for c in seen["cards"]) and seen["cards"][0]["name"] == "Fix the login" and s["cards"][0]["url"]

    # Throttled: buttons call poll(), Trello is asked every few minutes at most.
    count = len(fake.calls)
    assert await plugin.poll() is None and len(fake.calls) == count

    # Picked boards, everyone's cards, fewer days.
    plugin.config = {**plugin.config, "boards": [{"value": B1, "label": "Work"}], "mine": False, "days": 0}
    await plugin.configure()
    count = len(fake.calls)
    await tick(plugin)
    names = [c["name"] for c in state()["cards"]]
    assert names == ["Fix the login", "Someone else's", "Ship it"], names
    assert [c[0] for c in fake.calls[count:]] == ["/members/me", "/members/me/boards", f"/boards/{B1}/cards"]

    # A card whose due time passes: one banner, with a tap that opens it on the PC.
    plugin.config = {**base, "key": KEY, "token": TOKEN}
    await plugin.configure()
    await tick(plugin)
    clock[0] = (NOON + timedelta(hours=4)).timestamp()
    await tick(plugin)
    assert state()["overdue"] == 2 and len(host.notes) == 1, host.notes
    title, body, kw = host.notes[0]
    assert title == "Trello card due" and body == "Water the plants · Home" and kw["actions"] == [{"do": "trello.open_card", "id": "e" * 24}]
    await tick(plugin)
    assert len(host.notes) == 1
    await plugin.open_card(id="e" * 24)
    assert opened == ["https://trello.com/c/eeeeeeee"]
    for bad in ("a" * 24, "nope"):
        try:
            await plugin.open_card(id=bad)
            raise AssertionError("opened " + bad)
        except ValueError:
            pass
    assert len(opened) == 1

    # The boards for the settings dropdown, for the PC only.
    req = make_mocked_request("GET", "/p/trello/boards")
    try:
        await plugin._boards_route(req.clone(remote="192.168.1.20"))
        raise AssertionError("served boards to another device")
    except web.HTTPForbidden:
        pass
    boards = json.loads((await plugin._boards_route(req.clone(remote="127.0.0.1"))).text)
    assert boards == [{"value": B2, "label": "Home"}, {"value": B1, "label": "Work"}], boards

    # Errors keep the cards; a refused token clears them and stops asking.
    kept = state()
    fake.fail = "rate"
    await tick(plugin)
    assert state() == kept and "slow down" in plugin.status() and plugin.due - time.monotonic() > 150
    fake.fail = 500
    await tick(plugin)
    assert state() == kept and "http_500" in plugin.status()
    api, trello.API = trello.API, "http://127.0.0.1:9/1"
    await tick(plugin)
    assert "internet" in plugin.status() and state() == kept
    trello.API, fake.fail = api, None
    plugin.config = {**plugin.config, "token": TOKEN[:-1] + "X"}
    await tick(plugin)
    assert state() == trello.BLANK and "refused" in plugin.status()
    count = len(fake.calls)
    await tick(plugin)
    assert len(fake.calls) == count
    plugin.config = {**plugin.config, "token": TOKEN}
    await plugin.configure()
    await tick(plugin)
    assert state()["connected"] and plugin.status() is None

    assert not any(secret in json.dumps(host.state) + json.dumps(host.notes) for secret in SECRETS)
    await plugin.stop()
    await session.close()
    await runner.cleanup()


out = io.StringIO()
with contextlib.redirect_stdout(out):
    asyncio.run(main())
assert not any(secret in out.getvalue() for secret in SECRETS), "a secret reached stdout"
sys.stdout.write(out.getvalue())
print("trello: ok")

import asyncio
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location("streamerbot_plugin", HERE / "plugin.py")
streamerbot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(streamerbot)

ACTION = "47da7c2c-1b7e-4ee7-9bbf-306bf18ff1b8"
EVENTS = {"twitch": ["Follow", "ChatMessage"], "kick": ["Follow", "Subscription", "ChatMessage"], "kofi": ["Donation"], "obs": ["Connected"]}


class FakeBot:
    def __init__(self, password=""):
        self.password, self.requests, self.sockets, self.authed = password, [], [], False

    async def socket(self, req):
        ws = web.WebSocketResponse()
        await ws.prepare(req)
        self.sockets.append(ws)
        hello = {"request": "Hello", "info": {"name": "Streamer.bot", "version": "1.0.4"}}
        if self.password:
            hello["authentication"] = {"salt": "c2FsdA==", "challenge": "Y2hhbGxlbmdl"}
        await ws.send_json(hello)
        async for msg in ws:
            data = json.loads(msg.data)
            self.requests.append(data)
            kind, out = data["request"], {"status": "ok", "id": data["id"]}
            if kind == "Authenticate":
                self.authed = data["authentication"] == streamerbot.secret(self.password, "c2FsdA==", "Y2hhbGxlbmdl")
                out["status"] = "ok" if self.authed else "error"
            elif self.password and not self.authed:
                out = {"status": "error", "id": data["id"], "error": "Authentication required"}
            elif kind == "GetEvents":
                out["events"] = EVENTS
            elif kind == "GetActions":
                out["actions"] = [{"id": ACTION, "name": "Shoutout", "group": "Chat", "enabled": True},
                                  {"id": "x", "name": "Off", "group": "Chat", "enabled": False}]
            elif kind == "DoAction" and data["action"] not in ({"id": ACTION}, {"name": "Shoutout"}):
                out = {"status": "error", "id": data["id"], "error": "Action not found"}
            await ws.send_json(out)
        return ws

    async def serve(self):
        app = web.Application()
        app.router.add_get("/", self.socket)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()
        return site._server.sockets[0].getsockname()[1]

    async def emit(self, source, kind, data):
        await self.sockets[-1].send_json({"timeStamp": "2026-12-10T21:32:04", "event": {"source": source, "type": kind}, "data": data})


class Other:
    opt_in = False
    builtin = False


class Host:
    def __init__(self):
        self.state, self.data, self.plugins, self.banners = {}, Path(os.environ["DASHHUB_DATA"]), {"twitch": Other()}, []
        self.twitch_on = True

    def set_state(self, key, value):
        self.state[key] = value

    def enabled(self, plugin):
        return self.twitch_on

    def notify(self, app, title, body="", *_, **__):
        self.banners.append((title, body))


async def until(check, what):
    for _ in range(100):
        if check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError(what)


async def connect(bot, **config):
    host = Host()
    plugin = streamerbot.Streamerbot(host, HERE)
    plugin.config = {"host": "127.0.0.1", "port": await bot.serve(), "password": "", "events": [], "banners": True, **config}
    await plugin.start()
    return host, plugin


async def main():
    assert streamerbot.summary({"user_name": "Alex"}) == ("Alex", "", "")
    assert streamerbot.summary({"message": {"displayName": "Sam", "bits": 100, "message": "gg"}}) == ("Sam", "100", "gg")
    assert streamerbot.summary({"from": "Kim", "amount": "5.00", "currency": "EUR", "message": "thanks"}) == ("Kim", "5.00 EUR", "thanks")
    assert streamerbot.summary({"user": {"name": "Lou"}, "formattedAmount": "$3", "currency": "USD", "amount": 3}) == ("Lou", "$3", "")
    assert streamerbot.summary({"isTest": True, "amount": 1}) == ("", "1", "") and streamerbot.summary(None) == ("", "", "")

    bot = FakeBot()
    host, plugin = await connect(bot)
    await until(lambda: host.state["streamerbot"].get("connected"), "never connected")
    assert host.state["streamerbot"] == {"connected": True, "name": "Streamer.bot", "version": "1.0.4"} and plugin.status() is None
    subscribe = next(r for r in bot.requests if r["request"] == "Subscribe")
    assert subscribe["events"] == {"Kick": ["Follow", "Subscription"], "Kofi": ["Donation"]}, subscribe["events"]

    class Req:
        query = {}

    actions = json.loads((await plugin._actions(Req)).text)
    assert actions == [{"value": ACTION, "label": "Shoutout", "group": "Chat", "icon": "play"}]
    events = json.loads((await plugin._events(Req)).text)
    assert {"value": "kick.Follow", "label": "Follow", "group": "Kick"} in events and len(events) == 7

    await plugin.run(ACTION, '{"user": "Alex"}')
    await plugin.run("Shoutout")
    done = [r for r in bot.requests if r["request"] == "DoAction"]
    assert done[0]["action"] == {"id": ACTION} and done[0]["args"] == {"user": "Alex"} and done[1]["action"] == {"name": "Shoutout"}
    for call, kind in ((plugin.run(""), ValueError), (plugin.run(ACTION, "[1]"), ValueError), (plugin.run(ACTION, "{oops"), ValueError),
                       (plugin.run("Nope"), RuntimeError)):
        try:
            await call
            raise AssertionError("a bad action must be refused")
        except kind:
            pass

    await bot.emit("Kofi", "Donation", {"from": "Kim", "amount": "5.00", "currency": "EUR", "message": "thanks"})
    await bot.emit("Kick", "GiftSubscription", {"user": {"name": "Lou"}})
    await until(lambda: len(host.state.get("streamerbot_feed") or []) == 2, "events never reached the feed")
    feed = host.state["streamerbot_feed"]
    assert (feed[0]["icon"], feed[0]["title"], feed[0]["body"]) == ("coin", "Kim · Kofi: Donation", "5.00 EUR · thanks")
    assert (feed[1]["icon"], feed[1]["title"]) == ("gift", "Lou · Kick: Gift Subscription") and len(host.banners) == 2

    plugin.config.update(banners=False, events=[{"value": "twitch.Follow", "label": "Follow"}])
    host.twitch_on = False
    await plugin.configure()
    await until(lambda: sum(r["request"] == "Subscribe" for r in bot.requests) == 2, "never subscribed again")
    assert bot.requests[-1]["events"] == {"Twitch": ["Follow"]}
    await until(lambda: host.state["streamerbot"].get("connected"), "never reconnected")
    await bot.emit("Twitch", "Follow", {"user_name": "Alex"})
    await until(lambda: len(host.state["streamerbot_feed"]) == 3, "event lost")
    assert len(host.banners) == 2 and host.state["streamerbot_feed"][-1]["icon"] == "user-add"

    await bot.runner.cleanup()
    await until(lambda: not host.state["streamerbot"]["connected"], "never noticed the closed socket")
    assert plugin.status() == "Streamer.bot isn't answering. Start it and turn on its WebSocket server under Servers/Clients."
    try:
        await plugin.run(ACTION)
        raise AssertionError("an offline Streamer.bot must fail the action")
    except RuntimeError:
        pass
    await plugin.stop()

    locked = FakeBot("hunter2")
    host, plugin = await connect(locked, password="wrong")
    await until(lambda: plugin.problem == "auth", "a wrong password must be reported")
    await plugin.stop()
    host, plugin = await connect(locked)
    await until(lambda: plugin.problem == "auth", "a missing password must be reported")
    plugin.config["password"] = "hunter2"
    await plugin.configure()
    await until(lambda: host.state["streamerbot"].get("connected"), "the right password must connect")
    await plugin.stop()
    await locked.runner.cleanup()
    print("streamerbot ok")


asyncio.run(main())

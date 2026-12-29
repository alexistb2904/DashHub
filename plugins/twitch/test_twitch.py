import asyncio
import contextlib
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
from dashhub.core import i18n  # noqa: E402

spec = importlib.util.spec_from_file_location("twitch_plugin", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
tw = sys.modules["twitch_plugin"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tw)

SECRETS = ("tok-secret-1", "tok-secret-2", "tok-secret-3", "ref-secret-1", "ref-secret-2", "ref-secret-3")
OLD_SCOPES = tw.SCOPES.split()[:5]
ALL = {**tw.SUBS, **tw.CHAT_SUBS}
REDEMPTION = "channel.channel_points_custom_reward_redemption.add"


class FakeTwitch:
    def __init__(self):
        self.approved, self.pending, self.devices = False, 0, []
        self.valid, self.refreshes = set(), []
        self.refreshable = {"ref-secret-1": ("tok-secret-2", "ref-secret-2"), "ref-secret-2": ("tok-secret-3", "ref-secret-3")}
        self.calls, self.limit, self.live, self.fail = [], False, True, {}
        self.chat = {"slow_mode": False, "emote_mode": False, "follower_mode": True, "subscriber_mode": False}
        self.scopes, self.validations, self.shield, self.poll = f"{tw.SCOPES} {tw.MODERATION}".split(), 0, False, "ACTIVE"
        self.subs, self.blocked, self.sockets, self.attempts, self.keepalive, self.down, self.sent = [], set(), [], [], 30, False, 0
        self.port, self.dropped = 0, []

    async def device(self, req):
        self.devices.append(dict(await req.post()))
        return web.json_response({"device_code": "dev-1", "user_code": "WDJB-MJHT", "expires_in": 1800, "interval": 0.02,
                                  "verification_uri": "https://www.twitch.tv/activate?public=true&device-code=WDJB-MJHT"})

    async def token(self, req):
        form = dict(await req.post())
        if form.get("grant_type") == "refresh_token":
            self.refreshes.append(form)
            pair = self.refreshable.pop(form.get("refresh_token"), None)
            if not pair:
                return web.json_response({"status": 400, "message": "Invalid refresh token"}, status=400)
            self.valid.add(pair[0])
            return web.json_response({"access_token": pair[0], "refresh_token": pair[1], "token_type": "bearer"})
        if not self.approved:
            self.pending += 1
            return web.json_response({"status": 400, "message": "authorization_pending"}, status=400)
        self.valid.add("tok-secret-1")
        return web.json_response({"access_token": "tok-secret-1", "refresh_token": "ref-secret-1", "expires_in": 14400, "token_type": "bearer"})

    async def validate(self, req):
        self.validations += 1
        if req.headers.get("Authorization", "")[6:] not in self.valid:
            return web.json_response({"status": 401, "message": "invalid access token"}, status=401)
        return web.json_response({"client_id": "cid", "login": "me", "scopes": self.scopes, "user_id": "42", "expires_in": 14000})

    async def helix(self, req):
        path = "/" + req.match_info["tail"]
        body = await req.json() if req.can_read_body else None
        if req.headers.get("Client-Id") != "cid" or req.headers.get("Authorization", "")[7:] not in self.valid:
            self.calls.append((req.method, path, dict(req.query), body))
            return web.json_response({"status": 401, "message": "Invalid OAuth token"}, status=401)
        route = (req.method, path)
        if route == ("POST", "/eventsub/subscriptions"):
            if body["type"] in self.blocked:
                return web.json_response({"status": 403, "message": "subscription missing proper authorization"}, status=403)
            self.subs.append(body)
            return web.json_response({"data": [{"id": f"sub-{len(self.subs)}", "status": "enabled"}]}, status=202)
        self.calls.append((req.method, path, dict(req.query), body))
        if self.limit:
            return web.json_response({"status": 429}, status=429, headers={"Ratelimit-Reset": str(int(time.time()) + 60)})
        if route in self.fail:
            return web.json_response({"status": self.fail[route], "message": "raw words from Twitch"}, status=self.fail[route])
        if route == ("GET", "/users"):
            login = req.query.get("login")
            return web.json_response({"data": [{"id": "42", "login": "me"}] if not login else [{"id": "77", "login": login}] if login == "friend" else []})
        if route == ("GET", "/streams"):
            live = [{"viewer_count": 12, "started_at": "2026-12-04T10:00:00Z", "title": "Hello", "game_name": "Chess"}]
            return web.json_response({"data": live if self.live else []})
        if route == ("GET", "/channels"):
            return web.json_response({"data": [{"title": "Hello", "game_name": "Chess"}]})
        if route == ("GET", "/channels/followers"):
            return web.json_response({"total": 99, "data": []})
        if route == ("PATCH", "/chat/settings"):
            self.chat.update(body)
        if path == "/chat/settings":
            return web.json_response({"data": [self.chat]})
        if route == ("PUT", "/moderation/shield_mode"):
            self.shield = body["is_active"]
        if path == "/moderation/shield_mode":
            return web.json_response({"data": [{"is_active": self.shield, "moderator_id": "42"}]})
        if route == ("GET", "/channels/ads"):
            return web.json_response({"data": [{"snooze_count": 2, "snooze_refresh_at": 0, "next_ad_at": 1796380200, "duration": 60,
                                                "last_ad_at": 0, "preroll_free_time": 0}]})
        if route == ("POST", "/channels/ads/schedule/snooze"):
            return web.json_response({"data": [{"snooze_count": 1, "snooze_refresh_at": 1796383800, "next_ad_at": 1796380500}]})
        if path == "/polls":
            return web.json_response({"data": [{"id": "p1", "title": "Next game?", "status": self.poll}]})
        if route == ("POST", "/raids"):
            return web.json_response({"data": [{"created_at": "2026-12-04T10:30:00Z", "is_mature": False}]})
        if route == ("GET", "/search/categories"):
            return web.json_response({"data": [{"id": "743", "name": "Chess", "box_art_url": ""}]})
        if route == ("GET", "/games/top"):
            return web.json_response({"data": [{"id": "509658", "name": "Just Chatting", "box_art_url": ""}]})
        if route == ("POST", "/clips"):
            return web.json_response({"data": [{"id": "c1"}]}, status=202)
        if route == ("POST", "/chat/messages"):
            return web.json_response({"data": [{"message_id": "m1", "is_sent": True}]})
        if route == ("DELETE", "/eventsub/subscriptions"):
            self.dropped.append(req.query["id"])
        if route in (("DELETE", "/eventsub/subscriptions"), ("DELETE", "/moderation/chat"), ("PATCH", "/channels"), ("DELETE", "/raids"), ("POST", "/chat/announcements"), ("POST", "/chat/shoutouts")):
            return web.Response(status=204)
        return web.json_response({"data": [{}]})

    async def events(self, req):
        self.attempts.append(time.monotonic())
        if self.down:
            return web.Response(status=503)
        ws = web.WebSocketResponse()
        await ws.prepare(req)
        again = req.query.get("again")
        if again:
            await asyncio.sleep(0.15)
        self.sockets.append(ws)
        await ws.send_json({"metadata": {"message_id": f"welcome-{len(self.sockets)}", "message_type": "session_welcome"},
                            "payload": {"session": {"id": again or f"session-{len(self.sockets)}", "status": "connected",
                                                    "keepalive_timeout_seconds": self.keepalive, "reconnect_url": None}}})
        async for _ in ws:
            pass
        return ws

    async def send(self, kind, event, socket=None, id=None):
        self.sent += 1
        await (socket or self.sockets[-1]).send_json({
            "metadata": {"message_id": id or f"event-{self.sent}", "message_type": "notification", "subscription_type": kind, "subscription_version": "1"},
            "payload": {"subscription": {"type": kind}, "event": event}})

    async def control(self, kind, session=None):
        await self.sockets[-1].send_json({"metadata": {"message_id": f"control-{time.monotonic()}", "message_type": kind},
                                          "payload": {"session": session} if session else {}})

    def last(self):
        return self.calls[-1]


class Host:
    def __init__(self, http):
        self.state, self.data, self.http, self.notes, self.sets = {}, Path(os.environ["DASHHUB_DATA"]), http, [], {}
        self.settings = {"port": 4545}

    async def set_config(self, pid, values):
        self.plugin.config = {**self.plugin.config, **values}
        await self.plugin.configure()

    def set_state(self, key, value):
        if self.state.get(key) != value:
            self.state[key] = value
            self.sets[key] = self.sets.get(key, 0) + 1

    def notify(self, app, title, body="", sticky=False, *, approval_id=None, **_):
        self.notes.append((app, title, body))

    def kick(self, *_):
        pass


class Request(dict):
    def __init__(self, query="", role="control"):
        super().__init__(role=role)
        self.query, self.remote, self.headers, self.form = {"query": query}, "127.0.0.1", {}, {}

    async def post(self):
        return self.form


async def until(check, seconds=5):
    for _ in range(int(seconds * 50)):
        if check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("timed out")


async def refuses(call, kind, word):
    try:
        await call if asyncio.iscoroutine(call) else call()
    except kind as e:
        assert word in str(e), str(e)
        return
    raise AssertionError(f"no error with {word}")


async def moved(call):
    try:
        await call
    except web.HTTPSeeOther as e:
        return e.location
    raise AssertionError("no redirect")


async def setup_pages(plugin, host, fake):
    host.plugin = plugin
    page = await plugin.setup_get(Request())
    assert "Connected" in page.text and "Application Integration" in page.text and "http://localhost" in page.text and "Sign in again" in page.text
    assert "frame-ancestors 'none'" in page.headers["Content-Security-Policy"] and page.headers["Cache-Control"] == "no-store"
    assert not any(secret in page.text for secret in SECRETS)
    away = Request()
    away.remote = "192.168.1.9"
    await refuses(plugin.setup_get(away), web.HTTPForbidden, "")
    foreign = Request()
    foreign.headers, foreign.form = {"Sec-Fetch-Site": "cross-site"}, {"do": "again"}
    await refuses(plugin.setup_post(foreign), web.HTTPForbidden, "")
    assert plugin.token
    wrong = Request()
    wrong.form = {"do": "save", "client_id": "<script>"}
    assert (await moved(plugin.setup_post(wrong))).endswith("?error=client_id") and plugin.token
    part = Request()
    part.query = {"part": "main", "error": "client_id"}
    text = (await plugin.setup_get(part)).text
    assert not text.startswith("<!doctype") and "Copy it again" in text
    kept = plugin.token
    plugin.token, plugin.problem, plugin.code, plugin.link = None, "signin", "WDJB-MJHT", tw.ACTIVATE + "?device-code=WDJB-MJHT"
    text = (await plugin.setup_get(Request())).text
    assert "WDJB-MJHT</span>" in text and "https://www.twitch.tv/activate?device-code=WDJB-MJHT" in text
    plugin.token, plugin.problem = kept, "ready"


def same_front():
    shared = {}
    for name in ("twitch", "kick", "youtube"):
        text = (HERE.parent / name / "widget.js").read_text("utf-8")
        shared[name] = (text[text.index("// From here"):text.index("// End of the shared part.")], (HERE.parent / name / "widget.css").read_text("utf-8"))
    assert shared["twitch"] == shared["kick"] == shared["youtube"], "the live card and the chat are the same code in the three extensions"


async def main():
    fake = FakeTwitch()
    app = web.Application()
    app.router.add_post("/oauth2/device", fake.device)
    app.router.add_post("/oauth2/token", fake.token)
    app.router.add_get("/oauth2/validate", fake.validate)
    app.router.add_get("/ws", fake.events)
    app.router.add_route("*", "/helix/{tail:.*}", fake.helix)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    tw.API, tw.AUTH, tw.EVENTS = f"http://127.0.0.1:{port}/helix", f"http://127.0.0.1:{port}/oauth2", f"http://127.0.0.1:{port}/ws"
    tw.INTERVAL, tw.RETRY, tw.BACKOFF, tw.SLACK, tw.CHAT_EVERY = 0, 0.05, 0.05, 0.1, 0.2
    tw.SLOW, tw.LOOK_EVERY = 0, 0.1
    session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8))
    host = Host(session)
    state = lambda: host.state["twitch"]  # noqa: E731
    feed = lambda: host.state.get("twitch_feed") or []  # noqa: E731
    chat = lambda: host.state["twitch_chat"]  # noqa: E731
    file = host.data / "plugins" / "twitch.token.json"

    async def tick(plugin):
        s = await plugin.poll()
        if s is not None:
            host.set_state("twitch", s)

    async def event(kind, payload, title, body="", icon=None, banner=True):
        notes = len(host.notes)
        await fake.send(kind, payload)
        await until(lambda: feed() and feed()[-1]["title"] == title)
        assert feed()[-1]["body"] == body and icon in (None, feed()[-1]["icon"]), feed()[-1]
        assert (len(host.notes) > notes) == banner
        if banner:
            assert host.notes[-1] == ("Twitch", title, body)

    plugin = tw.Twitch(host, HERE)
    await plugin.start()
    assert plugin.problem == "setup" and "http://localhost:4545/p/twitch/setup" in plugin.status()[1] and state() == tw.BLANK
    assert await plugin.poll() is None and not fake.attempts

    fake.blocked = {REDEMPTION}
    plugin.config = {"client_id": "cid"}
    await plugin.configure()
    await until(lambda: plugin.problem == "signin" and fake.pending)
    assert "https://www.twitch.tv/activate" in plugin.status()[1] and "WDJB-MJHT" in plugin.status()[1]
    assert fake.devices == [{"client_id": "cid", "scopes": f"{tw.SCOPES} {tw.MODERATION}"}] and not fake.attempts
    fake.approved = True
    await until(lambda: plugin.problem == "connecting")
    assert json.loads(file.read_text("utf-8"))["refresh_token"] == "ref-secret-1"

    await until(lambda: plugin.listening and len(fake.subs) == len(ALL) - 1)
    subs = {s["type"]: s for s in fake.subs}
    assert set(subs) == set(ALL) - {REDEMPTION} and len(fake.sockets) == 1
    assert all(s["transport"] == {"method": "websocket", "session_id": "session-1"} for s in fake.subs)
    assert subs["channel.follow"]["version"] == "2" and subs["channel.follow"]["condition"] == {"broadcaster_user_id": "42", "moderator_user_id": "42"}
    assert subs["channel.hype_train.begin"]["version"] == "2" and subs["channel.hype_train.end"]["version"] == "2"
    assert subs["channel.raid"]["condition"] == {"to_broadcaster_user_id": "42"}
    assert subs["channel.chat.message"]["condition"] == {"broadcaster_user_id": "42", "user_id": "42"}
    assert subs["channel.cheer"] == {"type": "channel.cheer", "version": "1", "condition": {"broadcaster_user_id": "42"},
                                     "transport": {"method": "websocket", "session_id": "session-1"}}
    fake.blocked = set()

    await tick(plugin)
    s = state()
    assert s["connected"] and s["live"] is True and s["viewers"] == 12 and s["title"] == "Hello" and s["game"] == "Chess"
    assert s["started"] == 1796378400 and s["followers"] == 99 and plugin.status()[0] == "ok" and s["moderate"] is True and s["trend"] == [12]
    assert s["followers_only"] is True and s["slow"] is False and s["emote_only"] is False and s["subscribers_only"] is False
    assert re.fullmatch(r"\d+:\d\d", s["uptime"]) and s["shield"] is False and s["events"] is True
    assert s["next_ad"] == 1796380200 and s["ad_at"] == i18n.hour_minute(*time.localtime(1796380200)[3:5]) and s["snoozes"] == 2
    assert set(s) == set(tw.BLANK) and json.loads(file.read_text("utf-8"))["user_id"] == "42" and fake.validations == 1

    await event("channel.follow", {"user_name": "Alex"}, "Alex followed", icon="user-add")
    await event("channel.subscribe", {"user_name": "Sam", "tier": "1000", "is_gift": False}, "Sam subscribed", icon="star")
    await event("channel.subscription.message", {"user_name": "Sam", "cumulative_months": 3, "message": {"text": "Love it"}},
                "Sam subscribed for 3 months", "Love it")
    await event("channel.subscription.message", {"user_name": "Lou", "cumulative_months": 1, "message": {"text": ""}}, "Lou subscribed")
    await event("channel.subscription.gift", {"user_name": "Kim", "total": 5, "is_anonymous": False}, "Kim gifted 5 subs", icon="gift")
    await event("channel.subscription.gift", {"user_name": None, "total": 1, "is_anonymous": True}, "Someone gifted a sub")
    await event("channel.cheer", {"user_name": "Kim", "bits": 500, "message": "Cheer500 gg"}, "Kim cheered 500 bits", "Cheer500 gg", "coin")
    await event("channel.cheer", {"user_name": None, "is_anonymous": True, "bits": 1, "message": ""}, "Someone cheered 1 bit")
    await event("channel.raid", {"from_broadcaster_user_id": "900", "from_broadcaster_user_name": "Raider", "viewers": 37},
                "Raider raided with a party of 37", icon="group")
    await event(REDEMPTION, {"user_name": "Alex", "user_input": "do a flip", "reward": {"title": "Hydrate", "cost": 100}},
                "Alex redeemed Hydrate", "do a flip", "sparkle")
    await event("channel.hype_train.begin", {"level": 1, "total": 300}, "Hype train started", icon="fire")
    await event("channel.hype_train.end", {"level": 4, "total": 9000}, "Hype train ended at level 4")
    await event("channel.poll.end", {"title": "Next game?", "status": "completed", "choices": [
        {"title": "Chess", "votes": 7}, {"title": "Go", "votes": 7}, {"title": "Shogi", "votes": 2}]},
        "Poll ended: Next game?", "Chess, Go came first. Votes: 7", "chart")
    await event("channel.poll.end", {"title": "Quiet", "status": "terminated", "choices": [{"title": "A", "votes": 0}]}, "Poll ended: Quiet", "Nobody voted.")
    await event("channel.prediction.end", {"title": "Win?", "status": "resolved", "winning_outcome_id": "o2",
                                           "outcomes": [{"id": "o1", "title": "No"}, {"id": "o2", "title": "Yes"}]},
                "Prediction ended: Win?", "Yes won.", "trophy")
    await event("channel.prediction.end", {"title": "Win?", "status": "canceled", "winning_outcome_id": "", "outcomes": []}, "Prediction canceled: Win?")
    plugin.due = 99
    await event("stream.online", {"type": "live", "started_at": "2026-12-04T10:00:00Z"}, "You're live", icon="broadcast")
    assert plugin.due == 0
    await event("stream.offline", {}, "Stream ended")

    count = len(feed())
    await fake.send("channel.subscribe", {"user_name": "Gifted", "is_gift": True})
    await fake.send("channel.poll.end", {"title": "Next game?", "status": "archived", "choices": []})
    await fake.send("channel.follow", {"user_name": "Twice"}, id="same")
    await fake.send("channel.follow", {"user_name": "Twice"}, id="same")
    await fake.send("channel.subscription.message", {"user_name": "Odd", "cumulative_months": "many"})
    await event("channel.follow", {"user_name": "Last"}, "Last followed")
    assert [item["title"] for item in feed()[count:]] == ["Twice followed", "Last followed"]
    assert len(feed()) <= 30 and all(set(item) == {"id", "icon", "title", "body", "time"} for item in feed())

    attempts = len(fake.attempts)
    plugin.config = {"client_id": "cid", "banners": ["follow"]}
    await plugin.configure()
    await event("channel.cheer", {"user_name": "Kim", "bits": 50, "message": "hi"}, "Kim cheered 50 bits", "hi", banner=False)
    await event("channel.follow", {"user_name": "Shown"}, "Shown followed")
    plugin.config = {"client_id": "cid", "banners": []}
    await event("channel.follow", {"user_name": "Hidden"}, "Hidden followed", banner=False)
    notes = len(host.notes)
    plugin.test(kind="raid")
    assert feed()[-1]["title"] == "Test raided with a party of 42" and len(host.notes) == notes
    plugin.config = {"client_id": "cid"}
    for kind, title in (("follow", "Test followed"), ("sub", "Test subscribed for 3 months"), ("cheer", "Test cheered 100 bits"),
                        ("raid", "Test raided with a party of 42"), ("redemption", "Test redeemed Test")):
        plugin.test(kind=kind)
        assert feed()[-1]["title"] == title and host.notes[-1][1] == title
    assert plugin.raider == "900" and len(fake.attempts) == attempts and plugin.listening
    await refuses(lambda: plugin.test(kind="nope"), ValueError, "event")

    fake.scopes = tw.SCOPES.split()
    assert chat() == []
    sets = host.sets["twitch_chat"]
    for n in range(30):
        await fake.send("channel.chat.message", {"message_id": f"c{n}", "chatter_user_id": "7" if n % 2 else "8", "chatter_user_name": "Viewer",
                                                 "color": "#1E90FF", "message": {"text": f"line {n}"}})
    await until(lambda: len(chat()) == 30)
    assert host.sets["twitch_chat"] - sets <= 3
    assert chat()[0] == {"id": "c0", "user": "8", "name": "Viewer", "color": "#1E90FF", "text": "line 0", "tag": ""} and chat()[-1]["text"] == "line 29"
    for n in range(30, 60):
        await fake.send("channel.chat.message", {"message_id": f"c{n}", "chatter_user_id": "9", "chatter_user_name": "Viewer",
                                                 "color": "", "message": {"text": f"line {n}"}})
    await until(lambda: chat()[-1]["text"] == "line 59")
    assert len(chat()) == tw.CHAT_KEPT and chat()[0]["text"] == "line 20" and host.sets["twitch_chat"] - sets <= 6
    await fake.send("channel.chat.message", {"message_id": "me", "chatter_user_id": "9", "chatter_user_name": "Actor",
                                             "color": "red; background: url(x)", "message": {"text": "\x01ACTION waves\x01"}})
    await until(lambda: chat()[-1]["id"] == "me")
    assert chat()[-1]["text"] == "waves" and chat()[-1]["color"] == ""
    await fake.send("channel.chat.message_delete", {"message_id": "me", "target_user_id": "9"})
    await until(lambda: chat()[-1]["id"] == "c59")
    await fake.send("channel.chat.clear_user_messages", {"target_user_id": "9"})
    await until(lambda: chat()[-1]["id"] == "c29")
    assert {line["user"] for line in chat()} == {"7", "8"}
    await fake.send("channel.chat.message", {"message_id": "bits", "chatter_user_id": "9", "chatter_user_name": "Fan", "cheer": {"bits": 500},
                                             "message": {"text": "x" * 900}})
    await until(lambda: chat()[-1]["id"] == "bits")
    assert chat()[-1]["tag"] == "500 bits" and len(chat()[-1]["text"]) == 500
    await plugin.moderation(what="delete", message="bits", user="9")
    assert fake.last() == ("DELETE", "/moderation/chat", {"broadcaster_id": "42", "moderator_id": "42", "message_id": "bits"}, None)
    await until(lambda: chat()[-1]["id"] != "bits")
    await plugin.moderation(what="timeout", message="", user="7")
    assert fake.last()[1:] == ("/moderation/bans", {"broadcaster_id": "42", "moderator_id": "42"}, {"data": {"user_id": "7", "duration": 600}})
    await until(lambda: {line["user"] for line in chat()} == {"8"})
    await plugin.moderation(what="ban", user="8")
    assert fake.last()[3] == {"data": {"user_id": "8"}}
    assert plugin.redact("twitch_chat", chat()) == chat()
    await fake.send("channel.chat.clear", {})
    await until(lambda: chat() == [])
    await fake.send("channel.chat.message", {"message_id": "after", "chatter_user_id": "7", "chatter_user_name": "Viewer", "message": {"text": "back"}})
    await until(lambda: len(chat()) == 1)

    subscribed, old = len(fake.subs), fake.sockets[-1]
    await fake.control("session_reconnect", {"id": "session-1", "status": "reconnecting", "keepalive_timeout_seconds": None,
                                             "reconnect_url": f"http://127.0.0.1:{port}/ws?again=session-1"})
    await fake.send("channel.follow", {"user_name": "Late"}, socket=old)
    await until(lambda: len(fake.sockets) == 2 and old.closed)
    assert feed()[-1]["title"] == "Late followed" and len(fake.subs) == subscribed and plugin.listening
    await event("channel.follow", {"user_name": "Moved"}, "Moved followed")

    fake.keepalive = 0.3
    await fake.sockets[-1].close()
    await until(lambda: len(fake.sockets) == 3 and len(fake.subs) == subscribed + len(ALL))
    assert fake.subs[-1]["transport"]["session_id"] == "session-3"
    for _ in range(3):
        await asyncio.sleep(0.2)
        await fake.control("session_keepalive")
    assert len(fake.sockets) == 3 and plugin.listening
    fake.keepalive = 30
    await until(lambda: len(fake.sockets) == 4, seconds=2)
    await until(lambda: plugin.listening and len(fake.subs) == subscribed + 2 * len(ALL))
    await event("channel.follow", {"user_name": "Again"}, "Again followed")

    fake.down, attempts = True, len(fake.attempts)
    await fake.sockets[-1].close()
    await until(lambda: len(fake.attempts) >= attempts + 4)
    assert not plugin.listening
    await tick(plugin)
    assert state()["connected"] and state()["events"] is False
    first, second, third = (b - a for a, b in zip(fake.attempts[attempts:attempts + 3], fake.attempts[attempts + 1:attempts + 4]))
    assert second > first * 1.4 and third > second * 1.4, (first, second, third)
    fake.down = False
    await until(lambda: plugin.listening)
    assert state()["events"] is True
    await event("channel.follow", {"user_name": "Back"}, "Back followed")

    sockets, subscribed = len(fake.sockets), len(fake.subs)
    await fake.control("revocation")
    await until(lambda: len(fake.sockets) == sockets + 1 and len(fake.subs) == subscribed + len(ALL) and plugin.listening)
    await event("channel.follow", {"user_name": "Renewed"}, "Renewed followed")
    await plugin.stop()
    await until(lambda: fake.sockets[-1].closed)

    devices, validations = len(fake.devices), fake.validations
    plugin = tw.Twitch(host, HERE)
    plugin.config = {"client_id": "cid"}
    await plugin.start()
    assert plugin.problem == "connecting" and len(fake.devices) == devices
    await tick(plugin)
    await until(lambda: plugin.listening)
    assert state()["connected"] and fake.validations == validations + 1
    await plugin.stop()

    fake.scopes, fake.approved, calls = OLD_SCOPES, False, len(fake.calls)
    plugin = tw.Twitch(host, HERE)
    plugin.config = {"client_id": "cid"}
    await plugin.start()
    await until(lambda: plugin.problem == "signin")
    assert plugin.upgrade and "permissions" in plugin.status()[1] and "WDJB-MJHT" in plugin.status()[1]
    assert not file.exists() and plugin.token is None and len(fake.devices) == devices + 1 and fake.devices[-1]["scopes"].startswith(tw.SCOPES)
    assert await plugin.poll() is None and len(fake.calls) == calls and state() == tw.BLANK
    await refuses(plugin.marker(), RuntimeError, "Sign in")
    fake.scopes, fake.approved = tw.SCOPES.split(), True
    await until(lambda: plugin.listening)
    await tick(plugin)
    assert state()["connected"] and plugin.status()[0] == "ok" and not plugin.upgrade and not state()["moderate"]

    fake.valid.clear()
    await tick(plugin)
    assert state()["connected"] and plugin.problem == "ready"
    assert fake.refreshes == [{"grant_type": "refresh_token", "refresh_token": "ref-secret-1", "client_id": "cid"}]
    saved = json.loads(file.read_text("utf-8"))
    assert saved["access_token"] == "tok-secret-2" and saved["refresh_token"] == "ref-secret-2"
    await plugin.stop()
    fake.valid.clear()
    plugin = tw.Twitch(host, HERE)
    plugin.config = {"client_id": "cid"}
    await plugin.start()
    await until(lambda: plugin.listening)
    assert len(fake.refreshes) == 2 and json.loads(file.read_text("utf-8"))["access_token"] == "tok-secret-3"
    await tick(plugin)
    assert state()["connected"]

    await plugin.marker()
    assert fake.last() == ("POST", "/streams/markers", {}, {"user_id": "42"})
    await plugin.clip()
    assert fake.last() == ("POST", "/clips", {"broadcaster_id": "42"}, None)
    await plugin.ad(length="60")
    assert fake.last() == ("POST", "/channels/commercial", {}, {"broadcaster_id": "42", "length": 60})
    await plugin.chat(text="hi chat")
    assert fake.last() == ("POST", "/chat/messages", {}, {"broadcaster_id": "42", "sender_id": "42", "message": "hi chat"})
    await plugin.chat_mode(mode="slow")
    assert fake.last() == ("PATCH", "/chat/settings", {"broadcaster_id": "42", "moderator_id": "42"}, {"slow_mode": True})
    assert state()["slow"] is True
    await plugin.chat_mode(mode="followers_only")
    assert fake.last()[3] == {"follower_mode": False} and state()["followers_only"] is False
    await plugin.title(title="  New title ")
    assert fake.last() == ("PATCH", "/channels", {"broadcaster_id": "42"}, {"title": "New title"}) and state()["title"] == "New title"
    for call in (plugin.chat(text=" "), plugin.title(title=""), plugin.announce(text=" ")):
        await refuses(call, ValueError, "Type")

    plugin.due = 99
    await plugin.change_category(game="743", search="che")
    assert fake.last() == ("PATCH", "/channels", {"broadcaster_id": "42"}, {"game_id": "743"}) and plugin.due == 0
    await refuses(plugin.change_category(search="che"), ValueError, "category")
    found = await plugin.categories(Request("che"))
    assert json.loads(found.body) == [{"value": "743", "label": "Chess"}]
    assert fake.last() == ("GET", "/search/categories", {"query": "che", "first": "20"}, None)
    found = await plugin.categories(Request())
    assert json.loads(found.body) == [{"value": "509658", "label": "Just Chatting"}] and fake.last()[1] == "/games/top"
    await refuses(plugin.categories(Request("che", role="view")), web.HTTPForbidden, "")
    assert not any(secret in found.body.decode() for secret in SECRETS)

    await plugin.announce(text=" Starting soon ", color="blue")
    assert fake.last() == ("POST", "/chat/announcements", {"broadcaster_id": "42", "moderator_id": "42"}, {"message": "Starting soon", "color": "blue"})
    await plugin.announce(text="x" * 600, color="pink")
    assert fake.last()[3] == {"message": "x" * 500, "color": "primary"}

    await refuses(plugin.shoutout(), ValueError, "raided")
    await plugin.shoutout(channel=" @Friend ")
    assert fake.calls[-2] == ("GET", "/users", {"login": "friend"}, None)
    assert fake.last() == ("POST", "/chat/shoutouts", {"from_broadcaster_id": "42", "to_broadcaster_id": "77", "moderator_id": "42"}, None)
    await event("channel.raid", {"from_broadcaster_user_id": "900", "from_broadcaster_user_name": "Raider", "viewers": 5}, "Raider raided with a party of 5")
    await plugin.shoutout()
    assert fake.last()[2]["to_broadcaster_id"] == "900"
    await refuses(plugin.shoutout(channel="nobody"), ValueError, "know this channel")
    fake.fail, due = {("POST", "/chat/shoutouts"): 429}, plugin.due
    await refuses(plugin.shoutout(channel="friend"), RuntimeError, "limits shoutouts")
    assert plugin.due == due and plugin.problem == "ready"

    await plugin.raid(channel="friend")
    assert fake.last() == ("POST", "/raids", {"from_broadcaster_id": "42", "to_broadcaster_id": "77"}, None)
    await refuses(plugin.raid(), ValueError, "channel name")
    fake.fail = {("POST", "/raids"): 409, ("DELETE", "/raids"): 404}
    await refuses(plugin.raid(channel="friend"), RuntimeError, "already")
    await refuses(plugin.cancel_raid(), RuntimeError, "No raid")
    fake.fail = {}
    await plugin.cancel_raid()
    assert fake.last() == ("DELETE", "/raids", {"broadcaster_id": "42"}, None)

    await plugin.start_poll(title=" Next game? ", choices=["Chess", " Go ", ""], duration="120")
    assert fake.last() == ("POST", "/polls", {}, {"broadcaster_id": "42", "title": "Next game?", "choices": [{"title": "Chess"}, {"title": "Go"}], "duration": 120})
    count = len(fake.calls)
    for bad in ({"title": "Next?", "choices": ["Only"]}, {"title": "", "choices": ["A", "B"]}, {"title": "x" * 61, "choices": ["A", "B"]},
                {"title": "Next?", "choices": ["A", "B" * 26]}, {"title": "Next?", "choices": list("ABCDEF")}):
        await refuses(plugin.start_poll(**bad), ValueError, "2 to 5 choices")
    assert len(fake.calls) == count
    fake.fail = {("POST", "/polls"): 403}
    await refuses(plugin.start_poll(title="Next?", choices=["A", "B"]), RuntimeError, "affiliates")
    fake.fail = {("PATCH", "/polls"): 400}
    await refuses(plugin.end_poll(), RuntimeError, "raw words from Twitch")
    fake.fail = {}
    await plugin.end_poll()
    assert fake.calls[-2] == ("GET", "/polls", {"broadcaster_id": "42", "first": "1"}, None)
    assert fake.last() == ("PATCH", "/polls", {}, {"broadcaster_id": "42", "id": "p1", "status": "TERMINATED"})
    fake.poll, count = "COMPLETED", len(fake.calls)
    await refuses(plugin.end_poll(), RuntimeError, "No poll")
    assert len(fake.calls) == count + 1

    await plugin.snooze_ad()
    assert fake.last() == ("POST", "/channels/ads/schedule/snooze", {"broadcaster_id": "42"}, None)
    assert state()["next_ad"] == 1796380500 and state()["snoozes"] == 1 and state()["ad_at"] == i18n.hour_minute(*time.localtime(1796380500)[3:5])
    fake.fail = {("POST", "/channels/ads/schedule/snooze"): 429}
    await refuses(plugin.snooze_ad(), RuntimeError, "No snooze left")
    fake.fail = {("POST", "/channels/ads/schedule/snooze"): 400}
    await refuses(plugin.snooze_ad(), RuntimeError, "No ad to push back")
    fake.fail = {}

    await plugin.shield()
    assert fake.last() == ("PUT", "/moderation/shield_mode", {"broadcaster_id": "42", "moderator_id": "42"}, {"is_active": True})
    assert state()["shield"] is True
    await plugin.shield()
    assert fake.last()[3] == {"is_active": False} and state()["shield"] is False

    fake.live = False
    await tick(plugin)
    assert state()["live"] is False and state()["viewers"] == 0 and state()["started"] is None and state()["uptime"] is None
    assert state()["next_ad"] is None and state()["ad_at"] is None and not any(call[1] == "/channels/ads" for call in fake.calls[-6:])
    count = len(fake.calls)
    for call in (plugin.marker(), plugin.clip(), plugin.ad(), plugin.snooze_ad(), plugin.shoutout(channel="friend")):
        await refuses(call, RuntimeError, "not live")
    i18n.set_language("fr")
    await refuses(plugin.marker(), RuntimeError, "Tu n'es pas en direct.")
    plugin.test(kind="follow")
    assert feed()[-1]["title"] == "Test te suit"
    i18n.set_language("en")
    assert len(fake.calls) == count

    fake.fail = {("GET", "/moderation/shield_mode"): 403}
    await tick(plugin)
    assert state()["connected"] and state()["shield"] is None and plugin.problem == "ready"
    await refuses(plugin.shield(), RuntimeError, "connected")
    fake.fail = {}

    fake.limit = True
    await tick(plugin)
    assert plugin.problem == "limited" and state() == tw.BLANK and "slow down" in plugin.status()[1]
    count = len(fake.calls)
    assert await plugin.poll() is None and len(fake.calls) == count
    fake.limit, plugin.due = False, 0
    await tick(plugin)
    assert state()["connected"]

    api, tw.API = tw.API, "http://127.0.0.1:9/helix"
    await tick(plugin)
    assert plugin.problem == "offline" and state()["viewers"] is None and state()["live"] is None and "internet" in plugin.status()[1]
    tw.API = api
    await tick(plugin)
    assert state()["connected"] and plugin.listening

    kept, sockets = file.read_text("utf-8"), len(fake.sockets)
    await fake.send("channel.chat.message", {"message_id": "bye", "chatter_user_id": "7", "chatter_user_name": "Viewer", "message": {"text": "bye"}})
    await until(lambda: chat() and chat()[-1]["id"] == "bye")
    plugin.config = {"client_id": ""}
    await plugin.configure()
    assert not file.exists() and plugin.problem == "setup" and state() == tw.BLANK and chat() == []
    await until(lambda: fake.sockets[-1].closed)
    file.write_text(kept, "utf-8")
    plugin.config = {"client_id": "cid"}
    await plugin.configure()
    await tick(plugin)
    await until(lambda: plugin.listening and len(fake.sockets) == sockets + 1)
    assert state()["connected"]

    tw.SLOW = 120
    await tick(plugin)
    count = len(fake.calls)
    await tick(plugin)
    assert [c[1] for c in fake.calls[count:]] == ["/streams"] and state()["followers"] == 99
    await fake.send("channel.update", {"title": "Told by Twitch", "category_name": "Go"})
    await until(lambda: state()["title"] == "Told by Twitch" and state()["game"] == "Go")
    await tick(plugin)
    assert state()["title"] == "Told by Twitch" and state()["game"] == "Go"
    await fake.send("channel.chat_settings.update", {"slow_mode": True, "emote_mode": True, "follower_mode": False, "subscriber_mode": False})
    await until(lambda: state()["emote_only"] is True)
    await fake.send("channel.shield_mode.begin", {})
    await until(lambda: state()["shield"] is True)
    await event("channel.follow", {"user_id": "5", "user_name": "Counted"}, "Counted followed")
    assert state()["followers"] == 100

    class Usage:
        everything, types, words = False, {"twitch.live"}, set()

        def editing(self):
            return False

        def wants(self, _):
            return True

    host.usage = Usage()
    await tick(plugin)
    assert len(fake.dropped) == len(tw.CHAT_SUBS) and not plugin.joined and plugin.listening
    subscribed = len(fake.subs)
    host.usage.types = {"twitch.chat"}
    await tick(plugin)
    assert [sub["type"] for sub in fake.subs[subscribed:]] == list(tw.CHAT_SUBS)

    gone, call = plugin.joined[0], plugin._call

    async def shaky(method, path, **kw):
        if method == "DELETE" and len(plugin.joined) == 2:
            raise asyncio.TimeoutError
        if method == "DELETE" and kw["params"]["id"] == gone:
            fake.fail = {("DELETE", "/eventsub/subscriptions"): 404}
        try:
            return await call(method, path, **kw)
        finally:
            fake.fail = {}

    plugin._call, host.usage.types = shaky, {"twitch.live"}
    await tick(plugin)
    assert len(plugin.joined) == 2
    plugin._call, host.usage.types = call, {"twitch.chat"}
    subscribed = len(fake.subs)
    await tick(plugin)
    assert [sub["type"] for sub in fake.subs[subscribed:]] == list(tw.CHAT_SUBS)
    del host.usage

    await setup_pages(plugin, host, fake)

    fake.valid.clear()
    fake.approved, devices = False, len(fake.devices)
    await tick(plugin)
    assert state() == tw.BLANK and not file.exists() and plugin.token is None
    await until(lambda: plugin.problem == "signin" and fake.sockets[-1].closed)
    assert len(fake.devices) == devices + 1 and not plugin.upgrade and "permissions" not in plugin.status()[1]
    sets = dict(host.sets)
    await plugin.stop()
    await asyncio.sleep(0.1)
    assert host.sets == sets

    safe = {"twitch.marker", "twitch.clip"}
    assert {a["do"] for p in tw.Twitch.presets for a in p["widget"].get("actions", [])} == safe
    assert all(p["widget"]["type"] in ("button", "value") for p in tw.Twitch.presets)
    declared = plugin.declared("action")
    assert not any(meta["short"] for meta, _ in declared.values())
    assert set(declared) == {"marker", "clip", "ad", "snooze_ad", "chat", "announce", "chat_mode", "shield", "title", "category",
                             "shoutout", "raid", "cancel_raid", "poll", "end_poll", "test", "moderate"}
    assert {w["type"] for w in tw.Twitch.widgets} == {"twitch.live", "twitch.events", "twitch.chat"}

    assert not any(secret in json.dumps([host.state, host.notes]) for secret in SECRETS)
    await session.close()
    await runner.cleanup()


same_front()
out = io.StringIO()
with contextlib.redirect_stdout(out):
    asyncio.run(main())
assert not any(secret in out.getvalue() for secret in SECRETS), "a token reached stdout"
assert f"twitch: no {REDEMPTION} events" in out.getvalue() and "twitch: unreadable channel.subscription.message event" in out.getvalue()
sys.stdout.write(out.getvalue())
print("twitch: ok")

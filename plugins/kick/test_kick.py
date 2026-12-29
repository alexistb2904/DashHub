import asyncio
import base64
import contextlib
import importlib.util
import io
import json
import os
import socket
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import aiohttp
from aiohttp import web
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()

spec = importlib.util.spec_from_file_location("kick_plugin", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
kk = sys.modules["kick_plugin"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kk)
from dashhub.extensions.usage import Usage  # noqa: E402

SECRETS = ("tok-secret-1", "tok-secret-2", "ref-secret-1", "ref-secret-2", "app-secret")
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = KEY.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()


class FakeKick:
    def __init__(self):
        self.grants, self.calls, self.subs, self.valid = [], [], [], set()
        self.refreshable = {"ref-secret-1": ("tok-secret-2", "ref-secret-2")}
        self.live, self.keys, self.rewards = True, 0, [{"id": "r1", "title": "Hydrate", "is_enabled": True}]

    async def token(self, req):
        form = dict(await req.post())
        self.grants.append(form)
        if form.get("client_secret") != "app-secret":
            return web.json_response({"error": "invalid_client"}, status=401)
        if form["grant_type"] == "authorization_code":
            self.valid.add("tok-secret-1")
            return web.json_response({"access_token": "tok-secret-1", "refresh_token": "ref-secret-1", "expires_in": 3600, "scope": kk.SCOPES})
        pair = self.refreshable.pop(form.get("refresh_token"), None)
        if not pair:
            return web.json_response({"error": "invalid_grant"}, status=400)
        self.valid.add(pair[0])
        return web.json_response({"access_token": pair[0], "refresh_token": pair[1], "expires_in": 3600})

    async def api(self, req):
        path = "/" + req.match_info["tail"]
        if path == "/public-key":
            self.keys += 1
            return web.json_response({"data": {"public_key": PEM}, "message": "OK"})
        body = await req.json() if req.can_read_body else None
        self.calls.append((req.method, path, body))
        if req.headers.get("Authorization", "")[7:] not in self.valid:
            return web.json_response({"message": "Unauthorized"}, status=401)
        if path == "/channels" and req.method == "PATCH":
            return web.Response(status=204)
        if path == "/channels":
            stream = {"is_live": self.live, "viewer_count": 31, "start_time": "2026-12-04T10:00:00Z"} if self.live else \
                {"is_live": False, "viewer_count": 0, "start_time": "0001-01-01T00:00:00Z"}
            return web.json_response({"data": [{"broadcaster_user_id": 42, "slug": "me", "stream_title": "Hello",
                                                "category": {"id": 1, "name": "Chess"}, "active_subscribers_count": 7,
                                                "stream": stream}], "message": "OK"})
        if path == "/events/subscriptions" and req.method == "GET":
            return web.json_response({"data": [{"id": "s0", "event": "channel.followed", "version": 1, "method": "webhook",
                                                "broadcaster_user_id": 42}], "message": "OK"})
        if path == "/events/subscriptions" and req.method == "POST":
            self.subs.append(body)
            return web.json_response({"data": [{"name": e["name"], "version": 1, "subscription_id": "s", "error": "nope" if e["name"] == "kicks.gifted" else None}
                                               for e in body["events"]], "message": "OK"})
        if path == "/chat" and req.method == "POST":
            return web.json_response({"data": {"is_sent": True, "message_id": "sent"}, "message": "OK"})
        if path == "/channels/rewards" and req.method in ("GET", "POST"):
            return web.json_response({"data": self.rewards if req.method == "GET" else body, "message": "OK"})
        if path == "/categories":
            return web.json_response({"data": [{"id": 15, "name": f"Just {req.query['q']}"}], "message": "OK"})
        if path.startswith(("/chat/", "/channels/rewards/", "/moderation/bans")):
            return web.json_response({"data": {}, "message": "OK"})
        return web.json_response({"message": "Not found"}, status=404)


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Host:
    def __init__(self, http):
        self.state, self.data, self.http, self.notes, self.kicks = {}, Path(os.environ["DASHHUB_DATA"]), http, [], 0
        self.settings = {"port": free_port() - kk.DOOR}

    async def set_config(self, pid, values):
        self.plugin.config = {**self.plugin.config, **{k: v for k, v in values.items() if v != "" or k != "client_secret"}}
        await self.plugin.configure()

    def set_state(self, key, value):
        self.state[key] = value

    def notify(self, app, title, body="", sticky=False, **_):
        self.notes.append((app, title, body))

    def kick(self, *_):
        self.kicks += 1


class Request(dict):
    def __init__(self, query=None, remote="127.0.0.1", headers=None, body=b""):
        super().__init__(role="admin")
        self.query, self.remote, self.headers, self.body, self.form, self.content = query or {}, remote, headers or {}, body, {}, self

    @property
    def content_length(self):
        return len(self.body)

    async def iter_chunked(self, size):
        for start in range(0, len(self.body), size):
            yield self.body[start:start + size]

    async def post(self):
        return self.form


def signed(kind, event, message="m1", key=KEY, timestamp=None):
    body, timestamp = json.dumps(event).encode(), timestamp or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    signature = key.sign(f"{message}.{timestamp}.".encode() + body, padding.PKCS1v15(), hashes.SHA256())
    return Request(headers={"Kick-Event-Message-Id": message, "Kick-Event-Message-Timestamp": timestamp, "Kick-Event-Type": kind,
                            "Kick-Event-Signature": base64.b64encode(signature).decode()}, body=body)


async def status_of(call):
    try:
        return (await call).status
    except web.HTTPException as e:
        return e.status


async def moved(call):
    try:
        await call
    except (web.HTTPFound, web.HTTPSeeOther) as e:
        return e.location
    raise AssertionError("no redirect")


async def until(check, seconds=5):
    for _ in range(int(seconds * 50)):
        if check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("timed out")


async def asks(plugin, **form):
    req = Request()
    req.form = form
    return await moved(plugin.setup_post(req))


async def setup_pages(plugin, fake, session):
    looked = []

    def find(port):
        looked.append(port)
        return tunnel

    kk.find_tunnel, tunnel = find, None
    html = lambda query=None: plugin.setup_get(Request(query))  # noqa: E731
    page = await html()
    assert "Connected" in page.text and plugin._url("callback") in page.text and "https://kick.com/settings/developer" in page.text and not looked
    assert "https://id.kick.com" in page.headers["Content-Security-Policy"] and page.headers["Cache-Control"] == "no-store"
    assert await status_of(plugin.setup_get(Request(remote="192.168.1.9"))) == 403
    foreign = Request(headers={"Sec-Fetch-Site": "cross-site"})
    foreign.form = {"do": "events_on"}
    assert await status_of(plugin.setup_post(foreign)) == 403 and not plugin.config.get("events")
    assert await asks(plugin, do="save", client_id="a b", client_secret="") == "/p/kick/setup?error=client_id"
    assert "Copy both again" in (await html({"error": "client_id"})).text

    port = plugin._door_port()
    assert await asks(plugin, do="events_on") == "/p/kick/setup" and plugin.door
    assert "https://tailscale.com/download" in (await html()).text and looked == [port]
    tunnel, plugin.tunnel_due = ("signin", "", "", ""), 0
    text = (await html()).text
    assert "Open it and sign in" in text and "https://tailscale.com/download" not in text
    tunnel, plugin.tunnel_due = ("tailscale", "tailscale funnel test", "https://pc.example.ts.net/kick", "tailscale funnel off"), 0
    plugin.heard_at = None
    text = (await html()).text
    assert "tailscale funnel test" in text and "https://pc.example.ts.net/kick" in text and "tailscale funnel off" in text
    assert "Nothing from Kick has arrived since" in text and "events reach this PC" not in text and "No chat or event" in plugin.status()[1]
    assert await asks(plugin, do="test") == "/p/kick/setup"
    assert fake.calls[-1] == ("POST", "/chat", {"broadcaster_user_id": 42, "content": "DashHub test message", "type": "user"})
    assert "Waiting for Kick" in (await html({"part": "main"})).text
    door = f"http://127.0.0.1:{port}"
    said = signed("chat.message.sent", {"message_id": "echo", "broadcaster": {"user_id": 42}, "sender": {"username": "me", "user_id": 42},
                                        "content": "DashHub test message"}, "door-1")
    async with session.post(f"{door}/kick", data=said.body, headers=said.headers) as r:
        assert r.status == 200
    assert "Kick&#x27;s events reach this PC" in (await html()).text
    async with session.post(f"{door}/kick", data=b"{}", headers=said.headers) as r:
        assert r.status == 403
    async with session.get(f"{door}/") as r:
        assert r.status == 405
    async with session.get(f"{door}/p/kick/setup") as r:
        assert r.status == 405
    plugin.tested, plugin.heard_at = kk.time.monotonic() - kk.TEST_WAIT - 1, None
    assert "Nothing came back" in (await html()).text
    await asks(plugin, do="events_off")
    assert plugin.door is None and plugin.heard_at is None
    try:
        await session.get(door)
        raise AssertionError("the door is still open")
    except aiohttp.ClientError:
        pass
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", port))
        taken.listen()
        await asks(plugin, do="events_on")
        assert plugin.door is None and str(port) in plugin.status()[1] and plugin.status()[0] == "error"
    await asks(plugin, do="events_off")
    assert plugin.status()[0] == "ok"


async def main():
    find_tunnel = kk.find_tunnel
    fake = FakeKick()
    app = web.Application()
    app.router.add_post("/oauth/token", fake.token)
    app.router.add_route("*", "/public/v1/{tail:.*}", fake.api)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    kk.API, kk.AUTH, kk.INTERVAL, kk.CHAT_EVERY = f"http://127.0.0.1:{port}/public/v1", f"http://127.0.0.1:{port}/oauth", 0, 0.05
    session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8))
    host = Host(session)
    state = lambda: host.state["kick"]  # noqa: E731
    file = host.data / "plugins" / "kick.token.json"

    plugin = host.plugin = kk.Kick(host, HERE)
    here = f"http://localhost:{host.settings['port']}/p/kick"
    await plugin.start()
    assert plugin.problem == "setup" and f"{here}/setup" in plugin.status()[1] and state() == kk.BLANK and plugin.door is None
    assert await plugin.poll() is None and await moved(plugin.login(Request())) == "/p/kick/setup"

    plugin.config = {"client_id": "cid", "client_secret": "wrong"}
    await plugin.configure()
    assert plugin.problem == "signin" and f"{here}/callback" in plugin.status()[1]
    assert await status_of(plugin.login(Request(remote="192.168.1.9"))) == 403
    try:
        await plugin.login(Request())
        raise AssertionError("no redirect")
    except web.HTTPFound as e:
        location = e.location
    sent = parse_qs(urlsplit(location).query)
    assert location.startswith(kk.AUTH + "/authorize?") and sent["redirect_uri"] == [f"{here}/callback"]
    assert sent["code_challenge_method"] == ["S256"] and sent["scope"] == [kk.SCOPES] and sent["client_id"] == ["cid"]
    page = await moved(plugin.callback(Request({"state": sent["state"][0], "code": "c1"})))
    assert page == "/p/kick/setup?error=client_id" and plugin.problem == "bad_client" and not file.exists()
    assert await moved(plugin.callback(Request({"state": sent["state"][0], "code": "c1"}))) == "/p/kick/setup?error=expired"

    plugin.config = {"client_id": "cid", "client_secret": "app-secret"}
    await plugin.configure()
    try:
        await plugin.login(Request())
    except web.HTTPFound as e:
        location = e.location
    sent = parse_qs(urlsplit(location).query)
    page = await moved(plugin.callback(Request({"state": sent["state"][0], "code": "c2"})))
    assert page == "/p/kick/setup" and plugin.problem == "ready"
    grant = fake.grants[-1]
    assert grant["grant_type"] == "authorization_code" and grant["code"] == "c2" and grant["code_verifier"]
    assert grant["redirect_uri"] == f"{here}/callback"
    assert json.loads(file.read_text("utf-8"))["refresh_token"] == "ref-secret-1"

    host.set_state("kick", await plugin.poll())
    s = state()
    assert s["connected"] and s["live"] is True and s["viewers"] == 31 and s["title"] == "Hello" and s["category"] == "Chess"
    assert s["started"] == 1796378400 and s["subscribers"] == 7 and s["events"] is True and plugin.status()[0] == "ok"
    assert s["heard"] is False and s["moderate"] is True and s["trend"] == [31] and "one more step" in plugin.status()[1]
    assert len(fake.subs) == 1 and fake.subs[0]["broadcaster_user_id"] == 42 and fake.subs[0]["method"] == "webhook"
    assert [e["name"] for e in fake.subs[0]["events"]] == [n for n in kk.EVENTS if n != "channel.followed"]
    await plugin.poll()
    assert len(fake.subs) == 1

    fake.live = False
    host.set_state("kick", await plugin.poll())
    assert state()["live"] is False and state()["viewers"] == 0 and state()["started"] is None and state()["uptime"] is None

    fake.valid.discard("tok-secret-1")
    host.set_state("kick", await plugin.poll())
    assert state()["connected"] and fake.grants[-1]["grant_type"] == "refresh_token"
    assert json.loads(file.read_text("utf-8"))["access_token"] == "tok-secret-2"

    assert (await plugin.webhook(signed("channel.followed", {"broadcaster": {"user_id": 42}, "follower": {"username": "ana"}}))).status == 200
    assert host.state["kick_feed"][-1]["title"] == "ana followed" and host.notes[-1] == ("Kick", "ana followed", "")
    assert (await plugin.webhook(signed("channel.followed", {"broadcaster": {"user_id": 42}, "follower": {"username": "ana"}}))).status == 200
    assert len(host.state["kick_feed"]) == 1
    assert await status_of(plugin.webhook(signed("channel.followed", {"broadcaster": {"user_id": 42}}, "m2",
                                                 key=rsa.generate_private_key(public_exponent=65537, key_size=2048)))) == 403
    forged = signed("channel.followed", {"broadcaster": {"user_id": 42}, "follower": {"username": "eve"}}, "m3")
    forged.body = json.dumps({"broadcaster": {"user_id": 42}, "follower": {"username": "mallory"}}).encode()
    assert await status_of(plugin.webhook(forged)) == 403 and len(host.state["kick_feed"]) == 1
    assert fake.keys == 1
    late = (datetime.now(timezone.utc) - timedelta(seconds=kk.LATE + 60)).isoformat()
    assert await status_of(plugin.webhook(signed("channel.followed", {"broadcaster": {"user_id": 42}, "follower": {"username": "old"}}, "late", timestamp=late))) == 403
    chat = {"message_id": "c0", "broadcaster": {"user_id": 42}, "sender": {"username": "eve"}, "content": "hi"}
    for n, kind in enumerate(("livestream.status.updated", "channel.followed", "kicks.gifted")):
        await plugin.webhook(signed(kind, chat, f"relabelled{n}"))
    assert len(host.state["kick_feed"]) == 1
    me, plugin.me = plugin.me, None
    early = signed("channel.followed", {"broadcaster": {"user_id": 42}, "follower": {"username": "early"}}, "early")
    assert await status_of(plugin.webhook(early)) == 503
    plugin.me = me
    await plugin.webhook(early)
    assert host.state["kick_feed"].pop()["title"] == "early followed" and json.loads(file.read_text("utf-8"))["me"] == 42
    big = signed("channel.followed", {"pad": "x" * (kk.MAX_BODY + 10)}, "m4")
    assert await status_of(plugin.webhook(big)) == 413

    await plugin.webhook(signed("channel.followed", {"broadcaster": {"user_id": 99}, "follower": {"username": "other"}}, "m5"))
    assert len(host.state["kick_feed"]) == 1
    await plugin.webhook(signed("channel.subscription.renewal", {"broadcaster": {"user_id": 42}, "subscriber": {"username": "bo"}, "duration": 3}, "m6"))
    await plugin.webhook(signed("channel.subscription.new", {"broadcaster": {"user_id": 42}, "subscriber": {"username": "cy"}, "duration": 1}, "m7"))
    await plugin.webhook(signed("channel.subscription.gifts", {"broadcaster": {"user_id": 42}, "gifter": {"is_anonymous": True, "username": None},
                                                              "giftees": [{}, {}]}, "m8"))
    plugin.config["banners"] = ["follow"]
    await plugin.webhook(signed("kicks.gifted", {"broadcaster": {"user_id": 42}, "sender": {"username": "dee"},
                                                 "gift": {"amount": 500, "message": "gg"}}, "m9"))
    titles = [e["title"] for e in host.state["kick_feed"]]
    assert titles[1:] == ["bo subscribed for 3 months", "cy subscribed", "Someone gifted 2 subs", "dee sent 500 Kicks"], titles
    assert host.state["kick_feed"][-1]["body"] == "gg" and host.notes[-1][1] == "Someone gifted 2 subs"
    kicks = host.kicks
    await plugin.webhook(signed("livestream.status.updated", {"broadcaster": {"user_id": 42}, "is_live": True}, "m10"))
    assert host.state["kick_feed"][-1]["title"] == "You're live" and host.kicks == kicks + 1 and plugin.due == 0

    await plugin.webhook(signed("chat.message.sent", {"message_id": "c1", "broadcaster": {"user_id": 42},
                                                      "sender": {"user_id": 7, "username": "eli", "identity": {"username_color": "#FF5733"}},
                                                      "content": "Hi [emote:37226:KEKW]"}, "m11"))
    await plugin.webhook(signed("chat.message.sent", {"message_id": "c2", "broadcaster": {"user_id": 42},
                                                      "sender": {"user_id": 8, "username": "fay", "identity": {"username_color": "red;x"}}, "content": "yo"}, "m12"))
    await until(lambda: len(host.state["kick_chat"]) == 2)
    assert host.state["kick_chat"] == [{"id": "c1", "user": 7, "name": "eli", "color": "#FF5733", "text": "Hi KEKW", "tag": ""},
                                       {"id": "c2", "user": 8, "name": "fay", "color": "", "text": "yo", "tag": ""}]
    with contextlib.redirect_stdout(io.StringIO()):
        await plugin.webhook(signed("channel.subscription.renewal", {"broadcaster": {"user_id": 42}, "subscriber": {}, "duration": "x"}, "m13"))

    assert state()["heard"] is True and json.loads(file.read_text("utf-8"))["heard"] is True and "included" in plugin.status()[1]
    await plugin.webhook(signed("livestream.metadata.updated", {"broadcaster": {"user_id": 42}, "metadata": {"title": "Told by Kick", "category": {"name": "Go"}}}, "m14"))
    assert state()["title"] == "Told by Kick" and state()["category"] == "Go"
    for n, step in enumerate(("pending", "accepted")):
        await plugin.webhook(signed("channel.reward.redemption.updated", {"id": "red1", "broadcaster": {"user_id": 42}, "redeemer": {"username": "gus"},
                                                                          "reward": {"title": "Hydrate"}, "user_input": "now", "status": step}, f"m2{n}"))
    assert [e["title"] for e in host.state["kick_feed"]].count("gus redeemed Hydrate") == 1
    for n in range(60):
        await plugin.webhook(signed("chat.message.sent", {"message_id": f"b{n}", "broadcaster": {"user_id": 42}, "content": "x" * 900,
                                                          "sender": {"user_id": 9, "username": "bot"}}, f"b{n}"))
    await until(lambda: host.state["kick_chat"][-1]["id"] == "b59")
    assert len(host.state["kick_chat"]) == kk.CHAT_KEPT and len(host.state["kick_chat"][-1]["text"]) == 500

    await plugin.moderation(what="delete", message="b59")
    assert fake.calls[-1] == ("DELETE", "/chat/b59", None)
    await until(lambda: host.state["kick_chat"][-1]["id"] == "b58")

    usage = host.usage = Usage(SimpleNamespace(clients=(), running=(), hub=None, me=None))
    usage.everything, plugin.due = False, float("inf")
    for message, kinds, words in (("h1", {"kick.chat"}, {"kick"}), ("h2", {"kick.live"}, {"kick_chat"})):
        usage.types, usage.words, shown = {"kick.live"}, {"kick", "chat"}, host.state["kick_chat"]
        await plugin.webhook(signed("chat.message.sent", {"message_id": message, "broadcaster": {"user_id": 42}, "content": "held",
                                                          "sender": {"user_id": 9, "username": "bot"}}, message))
        await until(lambda: plugin.held)
        assert host.state["kick_chat"] is shown, "nothing shows the chat"
        usage.types, usage.words = kinds, words
        await plugin.poll()
        assert host.state["kick_chat"][-1]["id"] == message, "the first tile has it at once"
    plugin.due = 0
    del host.usage

    count = len(fake.calls)
    await plugin.moderation(what="delete", message="../channels")
    assert len(fake.calls) == count
    await plugin.moderation(what="timeout", user=9)
    assert fake.calls[-1] == ("POST", "/moderation/bans", {"broadcaster_user_id": 42, "user_id": 9, "duration": 10})
    await until(lambda: host.state["kick_chat"] == [])
    await plugin.title(title=" New ")
    assert fake.calls[-1] == ("PATCH", "/channels", {"stream_title": "New"}) and state()["title"] == "New"
    found = await plugin.categories(Request({"query": "chatting"}))
    assert json.loads(found.body) == [{"value": "15", "label": "Just chatting"}]
    await plugin.change_category(category="15")
    assert fake.calls[-1] == ("PATCH", "/channels", {"category_id": 15})
    await plugin.reward(reward="r1")
    assert fake.calls[-1] == ("PATCH", "/channels/rewards/r1", {"is_enabled": False})
    await plugin.add_reward(title="Song", cost="300")
    assert fake.calls[-1] == ("POST", "/channels/rewards", {"title": "Song", "cost": 300})

    await setup_pages(plugin, fake, session)
    plugin.token["scope"], count = None, len(fake.calls)
    for call in (plugin.chat(text="hi"), plugin.title(title="hi"), plugin.moderation(what="ban", user=9)):
        try:
            await call
            raise AssertionError("asked Kick without the permission")
        except RuntimeError as e:
            assert "Sign in again" in str(e)
    assert len(fake.calls) == count

    api, kk.API = kk.API, "http://127.0.0.1:9/public/v1"
    host.set_state("kick", await plugin.poll())
    assert plugin.problem == "offline" and state() == kk.BLANK and plugin.token
    kk.API, plugin.due = api, 0
    host.set_state("kick", await plugin.poll())
    assert state()["connected"]

    plugin.lines = [{"id": "old", "user": 7, "name": "eli", "color": None, "text": "Hi", "tag": ""}]
    plugin._flush()
    assert host.state["kick_chat"] == plugin.lines
    plugin.token["me"], plugin.me, plugin.due = 7, None, 0
    host.set_state("kick", await plugin.poll())
    assert plugin.me == 42 and plugin.lines == [] == host.state["kick_chat"], "another account does not inherit the chat"

    kk.shutil.which = lambda name: "tailscale" if name == "tailscale" else None
    says, serve = {"BackendState": "Running", "Self": {"DNSName": "pc.example.ts.net."}}, {}
    kk.subprocess.run = lambda command, **_: type("Ran", (), {"stdout": json.dumps(serve if "serve" in command else says).encode()})
    assert find_tunnel(4585) == ("tailscale", "tailscale funnel --bg --https=443 --set-path=/kick http://127.0.0.1:4585", "https://pc.example.ts.net/kick",
                                 "tailscale funnel --https=443 --set-path=/kick off")

    def share(port, *paths, public=False):
        at = f"pc.example.ts.net:{port}"
        return {"TCP": {str(port): {"HTTPS": True}}, "Web": {at: {"Handlers": {p: {"Proxy": "http://127.0.0.1:8123"} for p in paths}}},
                "AllowFunnel": {at: True} if public else {}}

    assert kk.funnel_port(share(443, "/kick", public=True)) == kk.funnel_port(share(443, "/", public=True)) == kk.funnel_port(share(8443, "/")) == 443
    serve = share(443, "/", "/kick")
    assert find_tunnel(4585) == ("tailscale", "tailscale funnel --bg --https=8443 --set-path=/kick http://127.0.0.1:4585", "https://pc.example.ts.net:8443/kick",
                                 "tailscale funnel --https=8443 --set-path=/kick off")
    serve = {"TCP": {"8443": {"TCPForward": "127.0.0.1:22"}, "10000": {"HTTPS": True}}, "Foreground": {"session": share(443, "/")}}
    assert find_tunnel(4585) == ("full", "", "", "")
    says = {"BackendState": "NeedsLogin", "Self": {"DNSName": ""}}
    assert find_tunnel(4585) == ("signin", "", "", "")
    kk.shutil.which = lambda name: name
    assert find_tunnel(4585)[0] == "cloudflared"

    plugin.test("gift")
    assert host.state["kick_feed"][-1]["title"] == "Test gifted 3 subs"

    plugin.lines = [{"id": "old"}]
    plugin.config = {"client_id": "other", "client_secret": "app-secret"}
    await plugin.configure()
    assert not file.exists() and plugin.token is None and state() == kk.BLANK and host.state["kick_chat"] == [] == plugin.lines
    await plugin.stop()

    assert not any(secret in json.dumps([host.state, host.notes]) for secret in SECRETS)
    assert set(plugin.declared("action")) == {"test", "chat", "moderate", "title", "category", "add_reward", "reward"}
    await session.close()
    await runner.cleanup()


out = io.StringIO()
with contextlib.redirect_stdout(out):
    asyncio.run(main())
assert not any(secret in out.getvalue() for secret in SECRETS), "a secret reached stdout"
assert "kick: no kicks.gifted events (nope)" in out.getvalue()
sys.stdout.write(out.getvalue())
print("kick: ok")

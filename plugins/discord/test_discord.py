import asyncio
import contextlib
import gc
import importlib.util
import io
import json
import os
import stat
import struct
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
spec = importlib.util.spec_from_file_location("dashhub_ext_discord", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
discord = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = discord
spec.loader.exec_module(discord)
from dashhub.extensions.usage import Usage  # noqa: E402
rpcmod = sys.modules[discord.Rpc.__module__]
BACKOFF = rpcmod.backoff
rpcmod.backoff = lambda failures: 0.01  # no real waits between reconnects
rpcmod.REFUSED_RETRY = 0.01

ME = {"id": "1", "username": "me", "global_name": "Me", "avatar": None}
ANA = {"id": "2", "username": "ana", "avatar": None}
BOB = {"id": "3", "username": "bob", "global_name": "Bob", "avatar": "abc"}


class Host:
    def __init__(self):
        self.state, self.data, self.deck, self.kicks = {}, Path(tempfile.mkdtemp()), {"pages": []}, 0

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, plugin_id=None):
        self.kicks += 1


def vs(user, **voice):
    return {"user": user, "nick": None, "mute": False, "volume": 100, "voice_state": voice}


class Refuse(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


HANG = object()


class Conn:
    def __init__(self, server):
        self.server, self.reader, self.buf, self.closed = server, asyncio.StreamReader(), b"", False

    def write(self, data):
        self.buf += data
        while len(self.buf) >= 8:
            op, n = struct.unpack("<II", self.buf[:8])
            if len(self.buf) < 8 + n:
                return
            msg, self.buf = json.loads(self.buf[8:8 + n]), self.buf[8 + n:]
            self.handle(op, msg)

    def frame(self, op, payload):
        if not self.closed:
            data = json.dumps(payload).encode()
            self.reader.feed_data(struct.pack("<II", op, len(data)) + data)

    def handle(self, op, msg):
        if op == 0:
            return self.frame(1, {"cmd": "DISPATCH", "evt": "READY", "data": {"v": 1}})
        if op != 1:
            return
        self.server.calls.append((msg["cmd"], msg.get("args") or {}, msg.get("evt")))
        try:
            data = self.server.handler(msg["cmd"], msg.get("args") or {}, msg.get("evt"))
        except Refuse as e:
            return self.frame(1, {"cmd": msg["cmd"], "evt": "ERROR", "nonce": msg["nonce"], "data": {"code": e.code, "message": e.message}})
        if data is not HANG:
            self.frame(1, {"cmd": msg["cmd"], "nonce": msg["nonce"], "data": data})

    def close(self):
        if not self.closed:
            self.closed = True
            self.reader.feed_eof()


class FakeDiscord:
    def __init__(self, handler):
        self.handler, self.calls, self.conns, self.running = handler, [], [], True

    async def open(self):
        if not self.running:
            raise rpcmod.NotRunning("Discord is not running")
        conn = Conn(self)
        self.conns.append(conn)
        return conn.reader, conn

    def count(self, name):
        return sum(1 for c in self.calls if c[0] == name)


class TokenServer:
    def __init__(self):
        self.forms, self.answer = [], (400, {"error": "invalid_grant"})

    async def token(self, req):
        form = dict(await req.post())
        self.forms.append(form)
        status, body = self.answer(form) if callable(self.answer) else self.answer
        return web.json_response(body, status=status)


# Seconds of room: the Intel Mac runner is slow to answer the fake Discord.
async def until(check, timeout=15):
    end = time.monotonic() + timeout
    while not check():
        if time.monotonic() > end:
            raise AssertionError("timed out")
        await asyncio.sleep(0.005)


def base_handler(auth=None, authorize=None, voice=None):
    def handler(cmd, args, evt):
        if cmd == "AUTHORIZE":
            return authorize(args) if authorize else HANG
        if cmd == "AUTHENTICATE":
            return auth(args["access_token"])
        if cmd == "GET_VOICE_SETTINGS":
            return voice or {"mute": False, "deaf": False, "mode": {"type": "VOICE_ACTIVITY", "shortcut": []}}
        if cmd == "GET_SELECTED_VOICE_CHANNEL":
            return None
        return {}
    return handler


def cancel(args):
    raise Refuse(5000, "OAuth2 Error: access_denied: The resource owner or authorization server denied the request")


async def login_tests(http, tokens):
    folder, seen = Path(tempfile.mkdtemp()), []

    fake = FakeDiscord(base_handler(authorize=cancel))
    rpc = discord.Rpc(folder / "a.json", http, lambda: seen.append(rpc.state["status"]), lambda *_: None)
    rpc._open = fake.open
    rpc.configure("111")
    task = asyncio.create_task(rpc.run())
    await until(lambda: rpc.state["status"] == "refused")
    assert fake.count("AUTHORIZE") == 1, fake.calls
    args = next(a for c, a, _ in fake.calls if c == "AUTHORIZE")
    assert args["response_type"] == "code" and args["scopes"] == ["identify", "rpc"] and "redirect_uri" not in args, args
    assert args["code_challenge_method"] == "S256" and len(args["code_challenge"]) == 43 and "client_secret" not in args, args
    fake.conns[-1].close()
    await until(lambda: len(fake.conns) == 2)
    await asyncio.sleep(0.05)
    assert fake.count("AUTHORIZE") == 1 and rpc.state["status"] == "refused", fake.calls

    def no_redirect(args):
        raise Refuse(5000, 'OAuth2 Error: invalid_request: Missing "redirect_uri"')
    fake.handler = base_handler(authorize=no_redirect)
    rpc.configure("111")
    await until(lambda: fake.count("AUTHORIZE") == 2 and rpc.state["status"] == "refused")
    assert "OAuth2" in rpc.state["error"] and "http://localhost" in rpc.state["error"], rpc.state["error"]
    await asyncio.sleep(0.05)
    assert fake.count("AUTHORIZE") == 2

    fake.handler = base_handler(authorize=cancel)
    fake.running = False
    fake.conns[-1].close()
    await until(lambda: rpc.state["status"] == "closed")
    seen.clear()
    await until(lambda: len(seen) > 5)
    assert set(seen) == {"closed"}, "the tries flash on the screens while Discord is closed"
    fake.running = True
    await until(lambda: fake.count("AUTHORIZE") == 3 and rpc.state["status"] == "refused")
    assert "connecting" in seen
    await asyncio.sleep(0.05)
    assert fake.count("AUTHORIZE") == 3

    rpc.configure("111")
    await until(lambda: fake.count("AUTHORIZE") == 4)
    task.cancel()

    path = folder / "b.json"
    path.write_text(json.dumps({"access_token": "old", "refresh_token": "r1", "expires_at": time.time() + 86400,
                                "scope": "identify rpc", "client_id": "111"}))
    granted = {"old": ["identify", "rpc"], "new": ["identify", "rpc", "messages.read"]}
    fake = FakeDiscord(base_handler(auth=lambda tok: {"user": ME, "scopes": granted[tok]}, authorize=cancel,
                                    voice={"mute": False, "deaf": False, "mode": {"type": "PUSH_TO_TALK", "shortcut": []}}))
    rpc = discord.Rpc(path, http, lambda: None, lambda *_: None)
    rpc._open = fake.open
    rpc.configure("111")
    rpc.want({rpcmod.MESSAGES})
    task = asyncio.create_task(rpc.run())
    await until(lambda: rpc.state["status"] == "ready")
    assert fake.count("AUTHORIZE") == 1 and "messages.read" in next(a for c, a, _ in fake.calls if c == "AUTHORIZE")["scopes"]
    assert not rpc.state["messages"] and rpc.state["declined"] == ["messages.read"], rpc.state
    assert rpc.state["ptt"] and rpc.state["ptt_nokey"], rpc.state
    saved = json.loads(path.read_text())
    assert saved["access_token"] == "old" and saved["declined"] == ["messages.read"], saved
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600, oct(path.stat().st_mode)
    assert not tokens.forms, "a fresh login was refreshed"
    rpc.want({rpcmod.MESSAGES, rpcmod.NOTIFS})
    rpc.want({rpcmod.MESSAGES})
    await asyncio.sleep(0.05)
    assert fake.count("AUTHORIZE") == 1, "asked again for a declined scope"

    challenges = []
    fake.handler = base_handler(auth=lambda tok: {"user": ME, "scopes": granted[tok]}, authorize=lambda args: challenges.append(args["code_challenge"]) or {"code": "abc"})
    tokens.answer = (200, {"access_token": "new", "refresh_token": "r2", "expires_in": 604800, "scope": "identify rpc messages.read"})
    rpc.want(set())
    rpc.want({rpcmod.MESSAGES})
    await until(lambda: rpc.state["status"] == "ready" and rpc.state["messages"])
    assert fake.count("AUTHORIZE") == 2
    form = tokens.forms[-1]
    assert form["code"] == "abc" and form["redirect_uri"] == "http://localhost" and "client_secret" not in form, form
    digest = rpcmod.base64.urlsafe_b64encode(rpcmod.hashlib.sha256(form["code_verifier"].encode()).digest()).rstrip(b"=").decode()
    assert 43 <= len(form["code_verifier"]) <= 128 and digest == challenges[-1], "the verifier doesn't match the challenge"
    saved = json.loads(path.read_text())
    assert saved["access_token"] == "new" and saved["client_id"] == "111" and saved["declined"] == [], saved
    task.cancel()

    path = folder / "sounds.json"
    path.write_text(json.dumps({"access_token": "old", "refresh_token": "r1", "expires_at": time.time() + 86400,
                                "scope": "identify rpc", "client_id": "111"}))
    granted["new"] = ["identify", "rpc", rpcmod.SOUNDS]
    base = base_handler(auth=lambda tok: {"user": ME, "scopes": granted[tok]}, authorize=cancel)
    fake = FakeDiscord(lambda cmd, args, evt: {"id": "g", "name": "General"} if cmd == "GET_SELECTED_VOICE_CHANNEL" else base(cmd, args, evt))
    rpc = discord.Rpc(path, http, lambda: None, lambda *_: None)
    rpc._open = fake.open
    rpc.configure("111")
    rpc.want({rpcmod.SOUNDS})
    task = asyncio.create_task(rpc.run())
    await until(lambda: rpc.state["status"] == "ready" and rpc.channel_id)
    assert fake.count("AUTHORIZE") == 1 and rpc.state["declined"] == [rpcmod.SOUNDS], rpc.state
    base = base_handler(auth=lambda tok: {"user": ME, "scopes": granted[tok]}, authorize=lambda args: {"code": "abc"})
    tokens.answer = (200, {"access_token": "new", "refresh_token": "r2", "expires_in": 604800, "scope": " ".join(granted["new"])})
    try:
        await rpc.play_sound("1")
        raise AssertionError("a sound was sent without the permission")
    except RuntimeError as e:
        assert "Discord opens" in str(e), e
    await until(lambda: fake.count("AUTHORIZE") == 2 and rpc.state["status"] == "ready" and rpc.channel_id)
    assert rpc.state["declined"] == [], "a tap on a sound asks again"
    await rpc.play_sound("1")
    assert ("PLAY_SOUNDBOARD_SOUND", {"sound_id": "1", "guild_id": "0"}, None) in fake.calls
    rpc.state["talking"] = True
    rpc.ask_again()
    assert ("PUSH_TO_TALK", {"active": False}, None) in fake.calls, "the mic stays open after a reconnect"
    await until(lambda: fake.count("AUTHORIZE") == 3 and rpc.state["status"] == "ready")
    granted["newer"] = [*granted["new"], rpcmod.MESSAGES]
    base = base_handler(auth=lambda tok: {"user": ME, "scopes": granted[tok]}, authorize=lambda args: rpc.want({rpcmod.SOUNDS, rpcmod.MESSAGES}) or {"code": "abc"})
    issue = lambda tok: (200, {"access_token": tok, "refresh_token": "r2", "expires_in": 604800, "scope": " ".join(granted[tok])})
    tokens.answer = lambda form: issue("newer" if fake.count("AUTHORIZE") == 5 else "new")
    rpc.ask_again()
    await until(lambda: rpc.state["status"] == "ready" and rpc.state["messages"])
    assert fake.count("AUTHORIZE") == 5, "what was added while the window was open is asked for next"
    task.cancel()

    path = folder / "c.json"
    path.write_text(json.dumps({"access_token": "old", "refresh_token": "r1", "expires_at": time.time() + 120,
                                "scope": "identify rpc", "client_id": "111"}))
    tokens.answer = (200, {"access_token": "fresh", "refresh_token": "r3", "expires_in": 604800, "scope": "identify rpc"})
    fake = FakeDiscord(base_handler(auth=lambda tok: {"user": ME, "scopes": ["identify", "rpc"]} if tok == "fresh" else HANG))
    rpc = discord.Rpc(path, http, lambda: None, lambda *_: None)
    rpc._open = fake.open
    rpc.configure("111")
    task = asyncio.create_task(rpc.run())
    await until(lambda: rpc.state["status"] == "ready")
    form = tokens.forms[-1]
    assert form == {"client_id": "111", "grant_type": "refresh_token", "refresh_token": "r1"}, form
    assert json.loads(path.read_text())["access_token"] == "fresh" and fake.count("AUTHORIZE") == 0
    assert not rpc.renewal_refused and not json.loads(path.read_text())["renewal_refused"]
    task.cancel()

    sent = len(tokens.forms)
    fake = FakeDiscord(base_handler(auth=lambda tok: {"user": ME, "scopes": ["identify", "rpc"]} if tok == "fresh" else HANG))
    rpc = discord.Rpc(path, http, lambda: None, lambda *_: None)
    rpc._open = fake.open
    rpc.configure("111")
    task = asyncio.create_task(rpc.run())
    await until(lambda: rpc.state["status"] == "ready")
    assert len(tokens.forms) == sent and fake.count("AUTHORIZE") == 0
    task.cancel()

    path = folder / "d.json"
    path.write_text(json.dumps({"access_token": "old", "refresh_token": "r1", "expires_at": time.time() + 120,
                                "scope": "identify rpc", "client_id": "111"}))
    tokens.answer = (401, {"error": "invalid_client"})
    fake = FakeDiscord(base_handler(auth=lambda tok: {"user": ME, "scopes": ["identify", "rpc"]}, authorize=lambda args: {"code": "abc"}))
    rpc = discord.Rpc(path, http, lambda: None, lambda *_: None)
    rpc._open = fake.open
    rpc.configure("111")
    task = asyncio.create_task(rpc.run())
    await until(lambda: rpc.state["status"] == "ready")
    assert fake.count("AUTHORIZE") == 0 and json.loads(path.read_text())["access_token"] == "old"
    assert rpc.renewal_refused and json.loads(path.read_text())["renewal_refused"]
    assert rpc.portal() == "https://discord.com/developers/applications/111/oauth2"
    task.cancel()
    path.write_text(json.dumps({"access_token": "old", "refresh_token": "r1", "expires_at": time.time() - 10,
                                "scope": "identify rpc", "client_id": "111", "renewal_refused": True}))
    rpc = discord.Rpc(path, http, lambda: None, lambda *_: None)
    rpc._open = fake.open
    rpc.configure("111")
    task = asyncio.create_task(rpc.run())
    await until(lambda: rpc.state["status"] == "refused")
    error = rpc.state["error"]
    assert fake.count("AUTHORIZE") == 1 and "Redirects" in error and rpc.portal() in error, rpc.state
    assert tokens.forms[-1]["grant_type"] == "authorization_code" and "client_secret" not in tokens.forms[-1]
    task.cancel()
    new = (200, {"access_token": "new", "refresh_token": "r4", "expires_in": 604800, "scope": "identify rpc"})
    tokens.answer = lambda form: (401, {"error": "invalid_client"}) if form["grant_type"] == "refresh_token" else new
    rpc = discord.Rpc(path, http, lambda: None, lambda *_: None)
    rpc._open = fake.open
    rpc.configure("111")
    task = asyncio.create_task(rpc.run())
    await until(lambda: rpc.state["status"] == "ready")
    saved = json.loads(path.read_text())
    assert saved["access_token"] == "new" and saved["renewal_refused"] and rpc.renewal_refused, saved
    task.cancel()


def migration_test():
    from dashhub.extensions import host as hostmod
    data = Path(tempfile.mkdtemp())
    (data / "plugins").mkdir()
    saved = data / "plugins" / "discord.json"
    saved.write_text(json.dumps({"client_id": "111", "client_secret": "s3cr3t", "hide_self": True}))
    hostmod.DATA, h = data, hostmod.Host.__new__(hostmod.Host)
    h.plugins, h.private_state_ids = {}, set()
    h._add(discord.Discord, HERE)
    assert h.plugins["discord"].config["client_id"] == "111" and "client_secret" not in h.plugins["discord"].config
    assert json.loads(saved.read_text()) == {"client_id": "111", "hide_self": True}, saved.read_text()
    assert "s3cr3t" not in saved.read_text() and not saved.with_suffix(".json.tmp").exists()
    assert all(f["key"] != "client_secret" for f in discord.Discord.settings)


async def socket_test():
    """The real _open() on a real Unix socket: the connection must outlive garbage collection (a collected StreamWriter closes it)."""
    if sys.platform == "win32":
        return  # named pipes: no StreamWriter is involved
    folder = Path(tempfile.mkdtemp())
    path = str(folder / "discord-ipc-0")

    async def discord_side(reader, writer):
        head = await reader.readexactly(8)
        await reader.readexactly(struct.unpack("<II", head)[1])  # the handshake
        await asyncio.sleep(0.05)  # answers once the client has let go of everything but the transport
        data = json.dumps({"cmd": "DISPATCH", "evt": "READY", "data": {"v": 1}}).encode()
        writer.write(struct.pack("<II", 1, len(data)) + data)
        await writer.drain()
        writer.close()

    server = await asyncio.start_unix_server(discord_side, path)
    rpc = discord.Rpc(folder / "socket.json", None, lambda: None, lambda *_: None)
    real_paths = rpcmod.ipc_paths
    rpcmod.ipc_paths = lambda env=None, platform=None: [(path, True)]
    try:
        reader, rpc.transport = await rpc._open()
        rpc._send(0, {"v": 1, "client_id": "111"})
        gc.collect()
        op, msg = await asyncio.wait_for(rpc._read(reader), 3)
        assert op == 1 and msg["evt"] == "READY", (op, msg)
    finally:
        rpcmod.ipc_paths = real_paths
        if rpc.transport:
            rpc.transport.close()
        server.close()
        await server.wait_closed()


async def main():
    host = Host()
    plugin = discord.Discord(host, HERE)
    plugin.config = {"notifications": True, "chat": True}
    plugin.lobbies, plugin.lobby_at = set(), 0
    rpc = plugin.rpc = discord.Rpc(Path(tempfile.mkdtemp()) / "t.json", None, plugin._changed, lambda *_: None)
    pipe = rpc.transport = type("Pipe", (), {"close": lambda self: None, "write": lambda self, data: None})()
    rpc.state.update(status="ready", user="Me", user_id=ME["id"])
    rpc.me = ME
    rpc.granted = ["identify", "rpc", rpcmod.NOTIFS, rpcmod.MESSAGES, rpcmod.SOUNDS]
    calls, chan, reply, ran = [], {}, {}, []

    async def cmd(name, args=None, evt=None, timeout=15):
        calls.append((name, (args or {}).get("channel_id"), evt))
        if name in reply:
            r = reply[name]
            if isinstance(r, Exception):
                raise r
            return r(args or {}) if callable(r) else r
        if name == "GET_CHANNELS":
            return {"channels": [{"id": "v1", "name": "Squad", "type": 2}, {"id": "t1", "name": "chat", "type": 0},
                                 {"id": "v2", "name": "AFK", "type": 2}, {"id": "s1", "name": "Stage", "type": 13},
                                 {"id": "n1", "name": "news", "type": 5}]}
        if name == "GET_CHANNEL":
            return {"voice_states": [vs(ANA)] if args["channel_id"] == "v1" else []}
        return chan.get("now") if name == "GET_SELECTED_VOICE_CHANNEL" else {}
    rpc.cmd = cmd
    pub = lambda: host.state["discord"]
    names = lambda: [m["name"] for m in pub()["members"]]

    chan["now"] = {"id": "dm", "name": "", "type": 1, "guild_id": None, "voice_states": [vs(ANA)]}
    await rpc._channel()
    assert pub()["channel"] == "ana" and names() == ["ana", "Me"], pub()
    assert ("SUBSCRIBE", "dm", "SPEAKING_START") in calls
    opened = []
    discord.os.startfile = opened.append
    discord.xdg.spawn = lambda args: opened.append(args[-1])
    await plugin.open_call()
    assert opened == ["discord://-/channels/@me/dm"], opened

    chan["now"] = {"id": "group", "name": None, "type": 3, "guild_id": None, "voice_states": [vs(ANA), vs(BOB)]}
    rpc._event("VOICE_CHANNEL_SELECT", {"channel_id": "group", "guild_id": None})
    await asyncio.sleep(0)
    assert pub()["channel"] == "ana, Bob" and names() == ["ana", "Bob", "Me"], pub()
    assert ("UNSUBSCRIBE", "dm", "VOICE_STATE_CREATE") in calls

    chan["now"] = {"id": "group", "name": "Squad", "type": 3, "guild_id": None, "voice_states": [vs(ANA)]}
    await rpc._channel()
    assert pub()["channel"] == "Squad"

    chan["now"] = {"id": "solo", "name": "", "type": 1, "guild_id": None, "voice_states": []}
    await rpc._channel()
    assert pub()["channel"] == plugin.t("discord.call") and names() == ["Me"]

    chan["now"] = {"id": "g", "name": "General", "type": 2, "guild_id": "9", "voice_states": [vs(BOB, self_mute=True), vs(ME)]}
    await rpc._channel()
    assert pub()["channel"] == "General" and names() == ["Bob", "Me"] and pub()["members"][0]["mute"]
    await plugin.open_call()
    assert opened[-1] == "discord://-/channels/9/g", opened

    rpc._event("SPEAKING_START", {"user_id": BOB["id"], "channel_id": "dm"})
    assert not pub()["members"][0]["speaking"], "a ring from the channel just left"
    rpc._event("SPEAKING_START", {"user_id": BOB["id"], "channel_id": "g"})
    assert pub()["members"][0]["speaking"]
    await rpc._channel()
    assert pub()["members"][0]["speaking"]
    rpc._event("SPEAKING_STOP", {"user_id": BOB["id"], "channel_id": "g"})
    rpc._event("SPEAKING_START", {"user_id": ME["id"]})
    rpc._voice({"mute": True, "deaf": False})
    me = pub()["members"][1]
    assert me["speaking"] and me["mute"] and not me["deaf"], me
    rpc._event("VOICE_STATE_UPDATE", vs(ME, self_mute=True))
    assert pub()["members"][1]["speaking"]
    chan["now"] = {"id": "g2", "name": "Other", "type": 2, "guild_id": "9", "voice_states": [vs(ME)]}
    await rpc._channel()
    assert not pub()["members"][0]["speaking"], "a ring carried over to another channel"
    chan["now"] = {"id": "g", "name": "General", "type": 2, "guild_id": "9", "voice_states": [vs(BOB, self_mute=True), vs(ME)]}
    await rpc._channel()

    plugin.config["hide_self"] = True
    await plugin.configure()
    assert names() == ["Bob"]
    rpc._event("VOICE_STATE_CREATE", vs(ANA))
    assert names() == ["Bob", "ana"]

    rpc._voice({"mute": False, "deaf": False, "mode": {"type": "PUSH_TO_TALK", "shortcut": []}})
    assert pub()["ptt"] and pub()["ptt_nokey"]
    rpc._voice({"mute": False, "deaf": False, "mode": {"type": "PUSH_TO_TALK", "shortcut": [{"type": 0, "code": 20}]}})
    assert pub()["ptt"] and not pub()["ptt_nokey"]

    class Req:
        def __init__(self, **query):
            self.remote, self.query = "127.0.0.1", query
    reply["GET_GUILDS"] = {"guilds": [{"id": "9", "name": "Home"}]}
    voice = json.loads((await plugin.list_channels(Req(guild="9", kind="voice"))).text)
    text = json.loads((await plugin.list_channels(Req(guild="9", kind="text"))).text)
    assert [c["value"] for c in voice] == ["v1", "v2", "s1"] and [c["value"] for c in text] == ["t1", "n1"], (voice, text)

    host.deck = {"pages": [{"widgets": [{"type": "discord.lobby", "guild": "9"}]}]}
    calls.clear()
    await plugin.poll()
    rooms = host.state["discord_lobby"]["9"]
    assert [(r["name"], [m["name"] for m in r["members"]]) for r in rooms] == [("Squad", ["ana"]), ("AFK", []), ("Stage", [])], rooms
    assert pub()["channel_id"] == "g"
    assert ("SUBSCRIBE", None, "NOTIFICATION_CREATE") in calls
    calls.clear()
    await plugin.poll()
    assert not any(c[0] in ("GET_CHANNELS", "GET_CHANNEL") for c in calls), "lobby refreshed before its interval"

    rpcmod.ROOMS_PER_PASS = 2
    calls.clear()
    await asyncio.sleep(0.05)  # Windows' monotonic clock ticks every ~16 ms: a pass in the same tick as the last one ties with it
    found = await rpc.lobby(["9"], first=["s1"])
    asked = [c[1] for c in calls if c[0] == "GET_CHANNEL"]
    assert asked[0] == "s1" and len(asked) == 2, asked
    calls.clear()
    await rpc.lobby(["9"], first=["s1"])
    assert [c[1] for c in calls if c[0] == "GET_CHANNEL"][1] != asked[1], "the budget doesn't rotate"
    assert not any(c[0] == "GET_CHANNELS" for c in calls), "channel list read again within a minute"
    rpcmod.ROOMS_PER_PASS = 20
    assert found["9"][0]["members"][0]["name"] == "ana"

    reply["GET_SOUNDBOARD_SOUNDS"] = {"sounds": [
        {"sound_id": "1", "name": "quack", "emoji_name": "\U0001f986", "guild_id": "0", "available": True},
        {"sound_id": 2, "name": "airhorn", "guild_id": "9", "emoji_id": "55", "emoji_name": "horn"},
        {"sound_id": "3", "name": "gone", "available": False},
        {"sound_id": "4", "name": "  ding  "},
    ]}
    played = []
    reply["PLAY_SOUNDBOARD_SOUND"] = lambda args: played.append(args) or {}
    host.deck["pages"][0]["widgets"].append({"type": "discord.soundboard"})
    plugin.lobby_at = time.monotonic()
    await plugin.poll()
    board = host.state["discord_sounds"]
    assert [(s["key"], s["name"], s["emoji"], s["guild"]) for s in board["sounds"]] == [
        ("0:1", "quack", "\U0001f986", None), ("9:2", "airhorn", None, "9"), ("0:4", "ding", None, None)], board
    listed = json.loads((await plugin.list_sounds(Req())).text)
    assert listed[0] == {"value": "0:1", "label": "\U0001f986 quack", "group": "Discord"} and listed[1]["group"] == "Home", listed
    assert sum(1 for c in calls if c[0] == "GET_SOUNDBOARD_SOUNDS") == 1, "sounds read again within 30 s"
    await plugin.soundboard_play(sound="0:1")
    await plugin.soundboard_play(sound="9:2")
    assert played == [{"sound_id": "1", "guild_id": "0"}, {"sound_id": "2", "guild_id": "9"}], played
    assert rpcmod.parse_sounds([{"sound_id": "7", "name": "a"}])[0]["key"] == "0:7", "a bare list"
    plan = {"premium_type": 3}

    class Plan:
        status = 200

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def json(self):
            return plan
    rpc.http, rpc.token = SimpleNamespace(get=lambda url, **_: Plan()), {"access_token": "x"}
    shown = lambda: [s["key"] for s in host.state["discord_sounds"]["sounds"]]
    for premium, guild, keys in ((0, "9", ["0:1", "9:2", "0:4"]), (3, "8", ["0:1", "0:4"]), (0, None, ["0:1", "0:4"]), (2, "8", ["0:1", "9:2", "0:4"])):
        plan["premium_type"], rpc.nitro, rpc.nitro_at, rpc.guild_id = premium, None, float("-inf"), guild
        await plugin._publish_sounds(True)
        assert shown() == keys, (premium, guild, shown())
    rpc.guild_id, rpc.http = "9", None
    rpc.sounds_at = 0
    reply["GET_SOUNDBOARD_SOUNDS"] = rpcmod.RpcError("Invalid command", 4002)
    for _ in range(2):
        try:
            await rpc.sounds()
            raise AssertionError("no error")
        except rpcmod.RpcError:
            pass
    assert sum(1 for c in calls if c[0] == "GET_SOUNDBOARD_SOUNDS") == 2, "unknown command asked again within 5 minutes"
    assert rpc.sounds_error_until - time.monotonic() > 200

    host.deck["automations"] = [{"actions": [{"do": "flow.if", "then": [{"do": "discord.screenshare"}]}]}]
    assert set(rpcmod.SHARE) <= plugin._extras(plugin._scan())
    del host.deck["automations"]
    assert not set(rpcmod.SHARE) & plugin._extras(plugin._scan())
    rpc.granted += rpcmod.SHARE
    await plugin.screenshare()
    assert calls[-1][0] == "TOGGLE_SCREENSHARE"
    rpc._event("SCREENSHARE_STATE_UPDATE", {"active": True})
    assert pub()["sharing"]
    rpc._event("SCREENSHARE_STATE_UPDATE", {"active": False})
    assert not pub()["sharing"]
    host.deck["pages"][0]["widgets"].append({"type": "discord.controls", "camera": True})
    assert set(rpcmod.VIDEO) <= plugin._extras(plugin._scan())
    host.deck["pages"][0]["widgets"].pop()
    rpc.declined = {rpcmod.SOUNDS}
    rpc._publish_scopes()
    rpc.state["declined"] = [rpcmod.SOUNDS]
    assert plugin.status()[0] == "warn" and "Discord soundboard" in plugin.status()[1], plugin.status()
    rpc.declined, rpc.state["declined"] = set(), []
    rpc.granted += rpcmod.VIDEO
    rpc.granted.remove(rpcmod.VIDEO[1])
    refused = await plugin.camera()
    assert refused["errors"] and refused["client"][0]["do"] == "flow.fix" and rpc.restart.is_set(), refused
    rpc.restart.clear()
    rpc.transport = pipe
    rpc.granted.append(rpcmod.VIDEO[1])
    reply["TOGGLE_VIDEO"] = rpcmod.RpcError("Not authenticated or invalid scope", 4006)
    assert (await plugin.camera())["client"] and rpc.renew, "Discord's own refusal asks again too"
    rpc.restart.clear()
    rpc.renew, rpc.transport = False, pipe
    del reply["TOGGLE_VIDEO"]
    await plugin.camera()
    assert calls[-1][0] == "TOGGLE_VIDEO"
    rpc._event("VIDEO_STATE_UPDATE", {"active": True})
    assert pub()["camera"]
    sent = []
    reply["SET_VOICE_SETTINGS"] = reply["PUSH_TO_TALK"] = reply["SET_ACTIVITY"] = lambda args: sent.append(args) or {}
    rpc._voice({"mute": False, "deaf": False, "noise_suppression": True, "mode": {"type": "VOICE_ACTIVITY"}})
    await plugin.option("noise_suppression")
    await plugin.device("input", "mic-2")
    assert sent == [{"noise_suppression": False}, {"input": {"device_id": "mic-2"}}] and pub()["noise_suppression"], sent
    try:
        await plugin.talk()
        raise AssertionError("push to talk is off")
    except ValueError:
        pass
    rpc._voice({"mute": False, "deaf": False, "mode": {"type": "PUSH_TO_TALK"}})
    await plugin.talk()
    assert sent[-1] == {"active": True} and pub()["talking"]
    await plugin.talk()
    assert sent[-1] == {"active": False} and not pub()["talking"]
    await plugin.talk()
    rpc._voice({"mute": False, "deaf": False, "mode": {"type": "VOICE_ACTIVITY"}})
    assert not rpc.state["talking"], "the Talk key stays lit once push to talk is off"
    await plugin.show_status("a", "")
    assert sent[-1]["activity"] == {"details": "a "}, sent[-1]
    await plugin.show_status()
    assert sent[-1]["activity"] is None
    reply["CREATE_CHANNEL_INVITE"] = {"code": "abc"}
    assert await rpc.invite() == "https://discord.gg/abc"
    asked = []
    reply["CREATE_CHANNEL_INVITE"] = lambda args: asked.append(args) or {"code": "abc"}
    host.notify, notes = lambda app, title, body="", *_, **more: notes.append((title, body, more)), []

    async def run(actions):
        ran.append(actions)
        return {"client": [], "errors": []}
    host.run = run
    await plugin.invite(guild="9", channel="v2", max_age="0", max_uses="1", temporary=True)
    assert asked[-1] == {"channel_id": "v2", "max_age": 0, "max_uses": 1, "temporary": True, "unique": True}, asked
    await plugin.show_status("Ranked", "Gold", kind="watching", name="Finals", timer="until", minutes=10, image="https://x.test/a.png", button1="Watch", link1="https://x.test")
    made = sent[-1]["activity"]
    assert made["type"] == 3 and made["name"] == "Finals" and made["timestamps"]["end"] > time.time() + 500, made
    assert made["assets"] == {"large_image": "https://x.test/a.png"} and made["buttons"] == [{"label": "Watch", "url": "https://x.test"}], made
    for wrong in ({"image": "file:///c"}, {"button1": "Watch"}, {"button1": "Watch", "link1": "javascript:1"}):
        try:
            await plugin.show_status("a", **wrong)
            raise AssertionError(wrong)
        except ValueError:
            pass
    await plugin.tune("threshold", -200)
    assert sent[-1] == {"mode": {"threshold": -100, "auto_threshold": False}}
    await plugin.tune("qos", True)
    assert sent[-1] == {"qos": True}
    try:
        await plugin.tune("mute", True)
        raise AssertionError("tune changes only its own settings")
    except ValueError:
        pass
    assert "discord.tuning" not in [w["type"] for w in plugin.widgets]
    plugin.config["tuning"] = True
    plugin._offer()
    assert "discord.tuning" in [w["type"] for w in plugin.widgets] and "discord.tuning" not in [w["type"] for w in discord.Discord.widgets]
    rpc._event("VOICE_CONNECTION_STATUS", {"state": "VOICE_CONNECTED", "last_ping": 23.4})
    assert rpc.state["ping"] == 23

    rpc.names["555"] = "chat"
    reply["GET_CHANNEL"] = lambda args: {"name": {"g": "General", "t1": "chat", "t2": "dev"}[args["channel_id"]], "guild_id": "9", "messages": [
        {"id": "12", "author": ANA, "content": "hi <@&77> see <#555> <#556> <t:1700000000:R>", "mentions": [], "timestamp": "2026-01-01T10:00:00Z"},
        {"id": "11", "author": BOB, "content": "<@1> look", "mentions": [ME], "timestamp": "2026-01-01T09:59:00Z"},
        {"id": "13", "author": ME, "content": "me", "mentions": [], "timestamp": "2026-01-01T10:01:00Z"},
    ]}
    rpcmod.FOLLOW_MAX = 2
    host.deck["pages"][0]["widgets"].append({"type": "discord.channel", "call": True, "channels": [{"value": "t1"}, {"value": "t2"}]})
    await plugin.poll()
    chats = host.state["discord_chat"]
    assert rpc.watched == ["t1", "t2", "g"] and rpc.followed == ["t2", "g"], (rpc.watched, rpc.followed)
    assert "error" in chats["t1"] and chats["g"]["name"] == "General", chats
    g = chats["g"]
    assert [m["id"] for m in g["messages"]] == ["11", "12", "13"] and g["latest"] == "12" and g["mention"] == "11", g
    assert g["messages"][1]["text"] == "hi @role see #chat #channel <t:1700000000:R>", g["messages"][1]["text"]
    assert g["messages"][0]["text"] == "@Me look" and g["messages"][2]["self"]
    rpc._event("MESSAGE_CREATE", {"channel_id": "g", "message": {"id": "14", "author": BOB, "content": "@everyone", "mention_everyone": True}})
    assert host.state["discord_chat"]["g"]["mention"] == "14"
    bob, reply["SET_USER_VOICE_SETTINGS"] = pub()["members"][0], {"volume": 150}
    await plugin.user_volume(user=BOB["id"], volume=150)
    assert pub()["members"][0]["volume"] == 150
    assert g["mention"] == "11" and bob["volume"] == 100, "the last state changed in place, so the host sees nothing new to send"
    rpcmod.FOLLOW_MAX = 25

    pan = []
    reply["SET_USER_VOICE_SETTINGS"] = lambda args: pan.append(args["pan"]) or {"pan": args["pan"]}
    await plugin.balance(user=BOB["id"], value=-40)
    assert pan == [{"left": 1, "right": 0.6}] and pub()["members"][0]["balance"] == -40, pan

    # Direct messages: Discord never lists them, a notification or a call makes them known.
    talk = {"id": "700", "type": 1, "name": "", "voice_states": [vs(BOB)], "messages": [
        {"id": "71", "author": BOB, "content": "yo", "timestamp": "2026-01-01T10:00:00Z", "edited_timestamp": "2026-01-01T10:01:00Z",
         "reactions": [{"emoji": {"id": None, "name": "x"}, "count": 2, "me": True}]},
        {"id": "72", "author": ME, "content": "", "type": 3, "timestamp": "2026-01-01T10:02:00Z"}]}
    known = reply["GET_CHANNEL"]
    reply["GET_CHANNEL"] = lambda args: json.loads(json.dumps(talk)) if args["channel_id"] == "700" else known(args)
    plugin.notify = lambda title, body="", app=None, **more: notes.append((title, body, more))
    rpc.on_notification = plugin._notified
    rpc.extras = {rpcmod.NOTIFS, rpcmod.MESSAGES}
    rpc._event("NOTIFICATION_CREATE", {"channel_id": "700", "title": "Bob", "body": "yo", "message": {"id": "71", "author": BOB, "content": "yo"}})
    await asyncio.gather(*plugin.meetings)
    assert notes[-1][:2] == ("Bob", "yo") and notes[-1][2]["open"]["channel"] == "700" and notes[-1][2]["open"]["message"] == "71", notes[-1]
    assert plugin.dms["700"]["name"] == "Bob" and (await plugin.storage.get("conversations"))["700"]["last"] == "71", plugin.dms
    rpc._event("NOTIFICATION_CREATE", {"channel_id": "31", "title": "#x", "body": "", "message": {"id": "5", "guild_id": "9", "author": BOB}})
    assert not plugin.meetings and "31" not in plugin.dms, "a server's channel is not a conversation"
    reply["GET_GUILDS"] = {"guilds": [{"id": "9", "name": "Home"}]}
    assert [g["value"] for g in json.loads((await plugin.list_guilds(Req(dm="1"))).text)] == ["@me", "9"]
    assert [c["value"] for c in json.loads((await plugin.list_channels(Req(guild="@me", kind="voice"))).text)] == ["700"]
    host.deck["pages"][0]["widgets"].append({"type": "discord.dms", "pinned": [{"value": "nonsense"}]})
    await plugin.poll()
    assert "700" in rpc.followed and [c["id"] for c in host.state["discord_dms"]] == ["700"], (rpc.followed, host.state["discord_dms"])
    bob = host.state["discord_chat"]["700"]
    assert bob["private"] and bob["name"] == "Bob" and [m["name"] for m in bob["call"]] == ["Bob"], bob
    assert bob["messages"][0]["edited"] and bob["messages"][0]["reactions"] == [{"emoji": "x", "image": None, "count": 2, "me": True}] and bob["messages"][1]["text"], bob
    seen = plugin.redact("discord_chat", host.state["discord_chat"])
    assert seen["700"] == {"private": True, "hidden": True, "messages": []} and seen["t2"]["messages"] and plugin.redact("discord_dms", [1]) == []
    rpc._event("MESSAGE_UPDATE", {"channel_id": "700", "message": {"id": "71", "content": "yo", "embeds": [{"title": "a link"}]}})
    first = host.state["discord_chat"]["700"]["messages"][0]
    assert first["author"] == "Bob" and first["embeds"][0]["title"] == "a link" and first["reactions"], first

    assert plugin.redact("discord_chat", {"700": {"name": "Bob", "messages": [], "error": "x"}})["700"].get("name") is None, "not even when it can't be read"

    def late(args):  # a message that comes in while the channel is read again
        rpc._event("MESSAGE_CREATE", {"channel_id": "700", "message": {"id": "73", "author": BOB, "content": "new"}})
        return json.loads(json.dumps(talk))
    now, reply["GET_CHANNEL"] = reply["GET_CHANNEL"], late
    await rpc.reread("700")
    assert host.state["discord_chat"]["700"]["messages"][-1]["id"] == "73" and rpc.read_at["700"] == 0
    reply["GET_CHANNEL"] = now
    try:
        await plugin.peek("123456")
        raise AssertionError("read a channel nobody asked for")
    except ValueError:
        pass
    await plugin.peek("700")
    plugin.config["chat"] = False
    await plugin.poll()
    assert not rpc.followed and not host.state["discord_chat"] and not host.state["discord_dms"] and not pub()["messages"], "turned off, nothing is read"
    plugin.config["chat"] = True
    await plugin.poll()
    assert "700" in rpc.followed

    class Body(Req):
        def __init__(self, **body):
            super().__init__()
            self.body = body

        async def json(self):
            return self.body
    await plugin.act(Body(do="join", channel="700"))
    assert ran[-1] == [{"do": "discord.join", "channel": "700"}], ran
    host.deck["automations"] = []
    for refused in ({"do": "join", "channel": "999"}, {"do": "screenshare", "source": "screen"}, {"do": "leave"}, {"do": "open_message", "channel": "../x"}):
        try:
            await plugin.act(Body(**refused))
            raise AssertionError(refused)
        except web.HTTPForbidden:
            pass

    # Sharing: a screen is asked what to share, anything else starts at once.
    toggles = []
    pmod = sys.modules[discord.Discord.__module__]
    pmod.WINDOWS, pmod.SETTLE = True, 0.01
    if sys.platform == "win32":
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            assert pmod.picker.pick("nothing.exe", lambda: True) is False
        assert not said.getvalue(), "Windows' screen reader interface loads, in the packaged program too"
    picked = []
    pmod.picker.pick = lambda process, over: picked.append(process) or False
    pmod.apps.running_apps = lambda: [{"name": "game", "process": "Game.exe", "exe": "g", "pid": 42}, {"name": "Discord", "process": "Discord.exe", "exe": "d", "pid": 1}]
    reply["TOGGLE_SCREENSHARE"] = lambda args: toggles.append(args) or {}

    async def pressed(device, **params):
        token = pmod.devices.acting.set(device)
        try:
            return await plugin.screenshare(**params)
        finally:
            pmod.devices.acting.reset(token)
    asks = await pressed("b:192.168.1.4")
    assert asks["client"][0]["do"] == "flow.open" and asks["client"][0]["params"]["share"] == "ask" and not toggles, asks
    await plugin.act(Body(do="screenshare", source="screen", key=asks["client"][0]["params"]["key"]))
    assert ran[-1] == [{"do": "discord.screenshare", "source": "screen"}], ran[-1]
    unattended = pmod.devices.unattended.set(True)
    assert await pressed("b:192.168.1.4") is None and toggles == [{}], "an automation has no screen to ask"
    pmod.devices.unattended.reset(unattended)
    toggles.clear()
    assert (await pressed("b:192.168.1.4", source="screen"))["client"][0]["params"]["share"] == "pc" and toggles == [{}]
    assert await pressed("s:deck") is None and toggles == [{}, {}], "a Stream Deck can't show the choice"
    assert [p["value"] for p in json.loads((await plugin.list_programs(SimpleNamespace(get=lambda *_: "control"))).text)] == ["Game.exe"]
    toggles.clear()
    assert (await pressed(None, source="program", program="game.exe"))["client"][0]["params"]["share"] == "pc"
    assert toggles == [{"pid": 42}, {}] and picked == ["Game.exe"], "Discord dropped a program it doesn't take for a game: its own window opens"
    toggles.clear()
    pmod.picker.pick = lambda process, over: not over()
    assert await pressed("b:192.168.1.4", source="program", program="game.exe") is None and toggles == [{}], "picked there, and Discord is not asked twice"
    plugin.not_games.clear()
    here = [(1, "Bank", "bank.exe"), (2, "Notes", "code.exe"), (3, "Bank", "code.exe"), (4, "Tab", "code.exe")]
    assert pmod.picker.choose(here, "Code.exe", {"Bank": "b", "Notes": "n", "Tab": "t"}) == "n", "the front window of the program"
    assert pmod.picker.choose(here, "Code.exe", {"Bank": "b"}) is None, "two programs have a window by that title: the owner chooses"
    reply["TOGGLE_SCREENSHARE"] = lambda args: toggles.append(args) or rpc._event("SCREENSHARE_STATE_UPDATE", {"active": not rpc.state["sharing"], "pid": 42, "application": {"name": "Game"}}) or {}
    toggles.clear()
    assert await pressed(None, source="program", program="game.exe") is None and toggles == [{"pid": 42}] and pub()["sharing_app"] == "Game"
    await pressed(None, source="ask")
    assert not pub()["sharing"], "a press while sharing stops"
    toggles.clear()
    pmod.SETTLE = 0.1
    first = asyncio.create_task(pressed(None, source="program", program="game.exe"))
    await asyncio.sleep(0.02)
    await pressed(None, source="program", program="closed.exe")
    assert await first is None and toggles == [{"pid": 42}, {}] and not pub()["sharing"], "stopped at once, it doesn't start again"
    try:
        await pressed(None, source="program", program="closed.exe")
        raise AssertionError("a closed program was shared")
    except ValueError:
        pass
    reply["SELECT_TEXT_CHANNEL"] = lambda args: {}
    await plugin.open_channel(channel="t2")
    assert calls[-1] == ("SELECT_TEXT_CHANNEL", "t2", None)

    usage = host.usage = Usage(SimpleNamespace(clients=(), running=(), hub=None, me=None))
    usage.everything, usage.types, usage.words = False, {"discord.lobby"}, {"discord", "mute"}

    async def ring():
        await plugin.poll()
        return pub()["members"][0]["speaking"]

    rpc._event("SPEAKING_START", {"user_id": BOB["id"], "channel_id": "g"})
    assert not await ring(), "nothing shows who speaks"
    for holder, key, value in ((usage, "types", {"discord.voice"}), (usage, "words", {"members"}), (usage, "timer", True), (usage, "editing", lambda: True),
                               (usage, "asked", {"discord"}), (usage.host, "running", {"mcp"}), (usage.host, "me", "pc:1"),
                               (usage.host, "hub", SimpleNamespace(sockets={"pc": 1}))):
        before = getattr(holder, key)
        setattr(holder, key, value)
        assert await ring(), f"{key}: who speaks shows at once"
        setattr(holder, key, before)
        assert not await ring(), key

    if sys.platform != "win32":  # the paths are joined with the running system's separator
        paths = rpcmod.ipc_paths({"XDG_RUNTIME_DIR": "/run/user/1000"}, "linux")
        assert ("/run/user/1000/app/com.discordapp.DiscordCanary/discord-ipc-0", True) in paths
        assert ("/run/user/1000/app/dev.vencord.Vesktop/discord-ipc-3", True) in paths
        assert ("/run/user/1000/snap.discord-ptb/discord-ipc-9", True) in paths
        assert ("/tmp/discord-ipc-0", False) in paths
    assert [BACKOFF(n) for n in (1, 2, 3, 4, 9)] == [5, 10, 20, 30, 30]

    chan["now"] = None
    await rpc._channel()
    assert pub()["channel"] is None and pub()["members"] == []
    try:
        await plugin.open_call()
        raise AssertionError("opened with no call")
    except ValueError:
        pass

    tokens = TokenServer()
    app = web.Application()
    app.router.add_post("/token", tokens.token)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    rpcmod.TOKEN_URL = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}/token"
    async with aiohttp.ClientSession() as http:
        await login_tests(http, tokens)
    await runner.cleanup()


migration_test()
asyncio.run(socket_test())
asyncio.run(main())
print("discord: ok")

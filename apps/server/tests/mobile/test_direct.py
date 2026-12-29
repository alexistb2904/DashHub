import asyncio
import json
import os
import secrets
import socket
import struct
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from aiohttp import web

import sys

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.mobile import tunnel
from dashhub.mobile.android import AndroidBridge
from dashhub.mobile.bluetooth import Bluetooth, RadioError, adapter_of
from dashhub.mobile.companion import Companions, digest
from dashhub.mobile.hotspot import Hotspot, HotspotError, wifi_cards
from dashhub.core.paths import offered
from dashhub.mobile.phones import Phones
from dashhub.routes import companion as companion_routes
from dashhub.routes import direct
from dashhub.routes.base import guard
from dashhub.routes.device_names import known_names
from dashhub.mobile.tunnel import CLOSE, CREDIT, DATA, HEAD, HELLO, OPEN, PING, PONG, WINDOW, Sealer, SocketChannel, derive

MAC = "AA:BB:CC:DD:EE:FF"
AUTHORITY = "127.0.0.1:47616"


class Radio:
    def __init__(self):
        self.gone, self.error = False, None

    async def open(self, on_channel):
        if self.error:
            raise RadioError(self.error)
        self.on_channel, self.gone = on_channel, False
        return MAC

    async def lost(self):
        return self.gone

    async def close(self):
        pass


class Phone:
    """The other side of the protocol, as Companion speaks it."""

    def __init__(self, radio, kind, who, key):
        near, far = socket.socketpair()
        self.channel, self.key, self.hello = SocketChannel(near), key, None
        self.head = b"DHB1" + kind + bytes([len(who)]) + who.encode()
        self.secret = secrets.token_hex(24)
        radio.on_channel(SocketChannel(far))

    def greet(self):
        nonce = secrets.token_bytes(16)
        self.channel.write(self.head + nonce)
        if self.channel.read(1) != b"\1":
            return False
        theirs = self.channel.read(16)
        transcript = self.head + nonce + theirs
        assert self.channel.read(32) == derive(self.key, b"pc", transcript), "the PC proves it knows the secret first"
        self.channel.write(derive(self.key, b"phone", transcript))
        self.opener, self.sealer = Sealer(derive(self.key, b"key pc", transcript)), Sealer(derive(self.key, b"key phone", transcript))
        self.send(HELLO, 0, json.dumps({"authority": AUTHORITY, "secret": self.secret}).encode())
        return True

    def send(self, kind, sid=0, body=b""):
        self.channel.write(self.sealer.seal(HEAD.pack(kind, sid) + body))

    def next(self):
        size, = struct.unpack(">H", self.channel.read(2))
        frame = self.opener.open(self.channel.read(size))
        return (*HEAD.unpack_from(frame), frame[HEAD.size:])

    def ask(self, sid, method, path, body=b"", cookie=True, **headers):
        lines = [f"{method} {path} HTTP/1.1", f"Host: {headers.pop('host', AUTHORITY)}", "Connection: close", f"Content-Length: {len(body)}"]
        if cookie:
            lines.append(f"Cookie: dashhub_bluetooth={self.secret}")
        lines += [f"{k.replace('_', '-')}: {v}" for k, v in headers.items()]
        self.send(OPEN, sid)
        data = "\r\n".join(lines).encode() + b"\r\n\r\n" + body
        room, at = WINDOW, 0
        got = {}
        while at < len(data):
            part = data[at:at + min(4096, room)]
            if part:
                self.send(DATA, sid, part)
                at, room = at + len(part), room - len(part)
            while room < 4096 and at < len(data):
                kind, other, value = self.next()
                room += struct.unpack(">I", value)[0] if kind == CREDIT and other == sid else 0
        return got

    def answers(self, *sids):
        out, left = {sid: b"" for sid in sids}, set(sids)
        while left:
            kind, sid, body = self.next()
            if kind == DATA and sid in out:
                out[sid] += body
                self.send(CREDIT, sid, struct.pack(">I", len(body)))
            elif kind == CLOSE:
                left.discard(sid)
        return {sid: parse(data) for sid, data in out.items()}

    def call(self, method, path, body=None, **headers):
        raw = json.dumps(body).encode() if body is not None else b""
        self.ask(1, method, path, raw, **({"Content_Type": "application/json"} if raw else {}), **headers)
        return self.answers(1)[1]

    def ended(self):
        self.channel.sock.settimeout(3)
        try:
            while True:
                self.next()
        except (EOFError, OSError):
            return True


def parse(data):
    head, _, body = data.partition(b"\r\n\r\n")
    lines = head.decode().split("\r\n")
    return int(lines[0].split()[1]), {k.lower(): v for k, v in (line.split(": ", 1) for line in lines[1:])}, body


class Host:
    def __init__(self):
        self.state, self.deck, self.phones = {}, {}, None

    def set_state(self, key, value):
        self.state[key] = value

    def publish(self, *args):
        pass


class Maker:
    def __init__(self):
        self.on, self.error, self.turned = False, None, 0

    async def read(self):
        return {"on": self.on, "ssid": 'My;PC"', "password": "a:b,c\\d", "via": "Ethernet", "clients": 0, "ip": "192.168.137.1" if self.on else ""}

    async def turn(self, on):
        if self.error:
            raise HotspotError(self.error)
        self.on, self.turned = on, self.turned + 1


def make_app(folder):
    host, radio, maker = Host(), Radio(), Maker()
    service = Companions(folder / "companions.json")
    host.phones = Phones(service)
    settings = {"pc_ip": "192.168.1.5", "port": 47615, "hub_ip": "", "interfaces": [], "clients": [], "casts": [], "others": "control", "bluetooth": True, "hotspot": False,
                "_companion_screen": service.screen_for, "_local": ["192.168.1.5", "192.168.137.1"]}
    app = web.Application(middlewares=[guard(settings)], client_max_size=2_000_000)
    app.update({"settings": settings, "android": AndroidBridge(), "companion": service, "refused": {}, "host": host})
    app["bluetooth"], app["hotspot"] = Bluetooth(settings, service, lambda: radio), Hotspot(settings, lambda: maker)

    async def role(req):
        return web.json_response({"role": req["role"], "remote": req.remote, "commands": req["commands"]})

    async def big(req):
        return web.Response(body=BIG, content_type="application/octet-stream")

    async def size(req):
        return web.json_response({"size": len(await req.read())})

    async def file(req):
        return web.FileResponse(folder / "app.js")

    for table in (companion_routes.routes, direct.routes):
        app.add_routes(table)
    app.router.add_get("/api/test", role)
    app.router.add_get("/edit", role)
    app.router.add_get("/big", big)
    app.router.add_post("/api/size", size)
    app.router.add_get("/assets/app.js", file)
    return app, radio, maker


BIG = os.urandom(400_000)


async def test_bluetooth(folder):
    app, radio, _ = make_app(folder)
    (folder / "app.js").write_text("const words = 1;\n" * 5000)
    service, bluetooth = app["companion"], app["bluetooth"]
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    bluetooth.runner = runner
    off = asyncio.to_thread
    try:
        await bluetooth.tend()
        assert bluetooth.address == MAC and bluetooth.status()["on"]

        stranger = Phone(radio, b"D", "0" * 24, b"guess")
        assert not await off(stranger.greet), "a phone this PC does not know gets no further than its name"
        assert not await off(Phone(radio, b"T", "", b"guess").greet), "with no pairing code waiting, nobody can pair"

        ticket = service.issue(transport="bluetooth")["ticket"]
        guest = Phone(radio, b"T", "", ticket.encode())
        assert await off(guest.greet)
        assert (await off(guest.call, "GET", "/api/test"))[0] == 403, "before it is paired, a phone can only pair"
        status, _, body = await off(guest.call, "POST", "/api/companion/pair", {"ticket": ticket, "name": "Pixel"})
        assert status == 200, body
        paired = json.loads(body)
        uid, key = paired["id"], digest(paired["token"]).encode()
        assert service.devices[uid]["transport"] == "bluetooth" and service.on_wifi()

        phone = Phone(radio, b"D", uid, key)
        assert await off(phone.greet)
        status, _, body = await off(phone.call, "GET", "/api/test")
        assert (status, json.loads(body)) == (200, {"role": "control", "remote": "bluetooth:" + uid, "commands": True})
        service.patch(uid, None, {"can": "view"})
        assert json.loads((await off(phone.call, "GET", "/api/test"))[2])["role"] == "view", "the rights of the phone apply at once"
        service.patch(uid, None, {"can": "control"})
        assert service.view(uid)["transport"] == "bluetooth" and bluetooth.status()["linked"] == [uid]
        assert known_names(app, ["bluetooth:" + uid, "bluetooth:gone"]) == {"bluetooth:" + uid: "Pixel"}

        for path in ("/edit", "/api/admin/direct", "/api/admin/companion"):
            assert (await off(phone.call, "GET", path))[0] == 403, "the tunnel never opens the editor"
        assert (await off(lambda: phone.call("GET", "/api/test", cookie=False)))[0] == 403, "another app of the phone has no secret"
        assert (await off(lambda: phone.call("GET", "/api/test", host="evil.test:47616")))[0] == 403
        assert (await off(lambda: phone.call("GET", "/api/test", Origin="http://evil.test")))[0] == 403
        auth = {"Authorization": "Bearer " + paired["token"]}
        status, _, body = await off(lambda: phone.call("POST", "/api/companion/sync", {"state": {"battery": 50}}, **auth))
        assert status == 200 and json.loads(body)["bluetooth"] == MAC

        reader, writer = await asyncio.open_connection("127.0.0.1", bluetooth.port)
        writer.write(f"GET /api/test HTTP/1.1\r\nHost: {AUTHORITY}\r\nCookie: dashhub_bluetooth={phone.secret}\r\nConnection: close\r\n\r\n".encode())
        assert b" 403 " in await reader.readline(), "a program of this PC is not a phone"
        writer.close()

        def together():
            for sid in range(2, 8):
                phone.ask(sid, "GET", "/big")
            return phone.answers(*range(2, 8))

        for status, _, body in (await off(together)).values():
            assert status == 200 and body == BIG
        status, _, body = await off(phone.call, "POST", "/api/size", "x" * 300_000)
        assert json.loads(body) == {"size": 300_002}, "more than a window goes up too"
        status, headers, body = await off(lambda: phone.call("GET", "/assets/app.js", Accept_Encoding="gzip"))
        assert status == 200 and headers["content-encoding"] == "gzip" and len(body) < 5000, "the slow link carries compressed files"
        tag = headers["etag"]
        status, headers, body = await off(lambda: phone.call("GET", "/assets/app.js", Accept_Encoding="gzip", If_None_Match=tag))
        assert (status, body) == (304, b""), (status, headers, body[:80])
        await off(phone.send, PING)
        assert (await off(phone.next))[0] == PONG

        def flood():
            phone.send(OPEN, 9)
            try:
                for _ in range(40):
                    phone.send(DATA, 9, b"GET / HTTP/1.1\r\nX: " + b"a" * 4000)
            except OSError:
                pass
            return phone.ended()

        with patch.object(tunnel.asyncio.StreamWriter, "drain", lambda self: asyncio.sleep(30)):
            assert await off(flood), "a phone that ignores the window loses its link"

        first, second = Phone(radio, b"D", uid, key), Phone(radio, b"D", uid, key)
        assert await off(first.greet)
        await off(first.call, "GET", "/api/test")
        assert await off(second.greet)
        assert (await off(second.call, "GET", "/api/test"))[0] == 200 and await off(first.ended), "a phone that comes back replaces its old link"

        tampered = Phone(radio, b"D", uid, key)
        assert await off(tampered.greet)
        await off(tampered.channel.write, struct.pack(">H", 40) + bytes(40))
        assert await off(tampered.ended), "a record nobody sealed ends the link"

        last = Phone(radio, b"D", uid, key)
        assert await off(last.greet)
        await off(last.call, "GET", "/api/test")
        with patch("asyncio.sleep", lambda s, real=asyncio.sleep: real(s / 100)):
            keeper = asyncio.create_task(bluetooth.keep())
            radio.gone = True
            for _ in range(500):
                await asyncio.sleep(1)
                if not radio.gone and bluetooth.address:
                    break
            keeper.cancel()
            await asyncio.gather(keeper, return_exceptions=True)
        assert not radio.gone and bluetooth.address, "a radio that comes back is announced again with nobody asking"
        radio.gone, radio.error = True, "off"
        await bluetooth.tend()
        assert await off(last.ended) and bluetooth.status() == {"on": False, "wanted": True, "why": "off", "linked": []}
        radio.error = None
        await bluetooth.tend()
        assert bluetooth.address == MAC, "Bluetooth switched back on is announced again"

        final = Phone(radio, b"D", uid, key)
        assert await off(final.greet)
        await off(final.call, "GET", "/api/test")
        service.forget(uid)
        bluetooth.drop(uid)
        assert await off(final.ended) and not await off(Phone(radio, b"D", uid, key).greet), "a forgotten phone is out at once"
        for _ in range(300):
            if not bluetooth.links and not bluetooth.peers:
                break
            await asyncio.sleep(0.01)
        assert not bluetooth.peers and not bluetooth.links
        settings = app["settings"]
        port, settings["pc_ip"] = settings["port"], "127.0.0.1"
        req = SimpleNamespace(app=app, query={}, url=SimpleNamespace(host="127.0.0.1"))
        with patch("socket.gethostname", lambda: "Mon PC_1"):
            url = companion_routes._url(req, {"ticket": "t", "transport": "bluetooth"})
        assert url.startswith(f"http://Mon-PC-1:{port}/?companion_pair=t&bt="), "a PC without a network still makes a code the phone accepts"
        settings["bluetooth"] = False
        await bluetooth.stop()
        await bluetooth.start()
        assert not bluetooth.address, "nothing turns it on again once its owner turned it off"
        await bluetooth.stop()
        assert not bluetooth.address
    finally:
        await bluetooth.stop()
        await runner.cleanup()


def test_rights_follow(folder):
    service = Companions(folder / "rights.json")
    ticket = service.issue()["ticket"]
    uid = service.pair(ticket, "Pixel", "Pixel", "", "192.168.1.9")["id"]
    service.sync(uid, {}, "", "192.168.1.9")
    service.arrive(uid, "bluetooth:" + uid)
    rights = lambda **row: service.screen_for("bluetooth:" + uid, [{"ip": "192.168.1.9", **row}])
    assert rights(can="control")["can"] == "control", "a phone allowed on the network keeps its rights over Bluetooth"
    assert rights(can="view", commands=False)["can"] == "view" and rights(can="view", commands=False)["commands"] is False, "and loses them there too"
    assert service.screen_for("bluetooth:" + uid, [])["can"] == service.screen(uid)["can"]
    other = service.pair(service.issue()["ticket"], "Other", "", "", "192.168.1.9")["id"]
    assert service.browser_client(uid, [{"ip": "192.168.1.9", "can": "control"}]) is None and other != uid, "its old address belongs to another phone now"
    assert service.view(uid)["transport"] == "bluetooth"
    assert service.screen_for("bluetooth:nobody") is None and service.screen_for("bluetooth:new") is None


async def test_cancelled_write():
    a, b = socket.socketpair()

    class Slow(SocketChannel):
        def write(self, data):
            time.sleep(0.03)
            super().write(data)

    link = object.__new__(tunnel.Link)
    link.loop, link.turn, link.closed, link.sealer = asyncio.get_running_loop(), asyncio.Lock(), False, tunnel.Sealer(bytes(32))
    link.writer, link.channel = ThreadPoolExecutor(1), Slow(a)
    blocker = link.writer.submit(time.sleep, 0.1)
    first = asyncio.create_task(link.send(DATA, 1, b"one"))
    await asyncio.sleep(0.02)
    first.cancel()
    await link.send(DATA, 2, b"two")
    opener, reader = tunnel.Sealer(bytes(32)), SocketChannel(b)
    for expected in (b"one", b"two"):
        assert opener.open(reader.read(struct.unpack(">H", reader.read(2))[0]))[HEAD.size:] == expected, "a cancelled write must not break the count"
    blocker.result()
    link.writer.shutdown()
    a.close(), b.close()


async def test_hotspot(folder):
    from aiohttp.test_utils import TestClient, TestServer

    app, _, maker = make_app(folder)
    saved = {}

    async def follow(app):
        saved["followed"] = True

    with patch.object(direct, "save_settings", lambda p: saved.update(p) or p), patch.object(direct, "follow_addresses", follow):
        async with TestClient(TestServer(app)) as client:
            app["settings"]["_hosts"].add(f"127.0.0.1:{client.port}")

            async def post(**body):
                async with client.post("/api/admin/direct", json=body) as res:
                    return res.status, await res.json() if res.content_type == "application/json" else None

            assert (await client.get("/api/admin/direct/wifi-qr")).status == 404
            assert (await post(hotspot="yes"))[0] == 400 and (await post(other=True))[0] == 400 and (await post())[0] == 400
            status, body = await post(hotspot=True)
            assert status == 200 and body["hotspot"]["on"] and body["hotspot"]["ip"] == "192.168.137.1" and saved["followed"]
            assert offered(app["settings"]) == ["192.168.1.5", "192.168.137.1"], "the pairing code can point at the network this PC makes"
            assert (await client.get("/api/admin/direct/wifi-qr")).status == 200
            await post(keep=True)
            maker.on = False
            await app["hotspot"].tend()
            assert maker.on, "kept on, it comes back when the system turned it off"
            maker.on = False
            await app["hotspot"].tend()
            assert not maker.on, "and never more than once a minute"
            await post(hotspot=False)
            assert saved["hotspot"] is False and offered(app["settings"]) == ["192.168.1.5"]
            maker.error = "policy"
            status, body = await post(hotspot=True)
            assert status == 409 and body["error"] == "policy"


def test_parsing():
    assert direct.wifi_code('My;PC"', "a:b,c\\d") == 'WIFI:T:WPA;S:My\\;PC\\";P:a\\:b\\,c\\\\d;;'
    text = "wlan0:wifi:connected:Cafe\\: guest\nlo:loopback:unmanaged:\nwlan1:wifi:disconnected:\neth0:ethernet:connected:Wired"
    assert wifi_cards(text) == [("wlan0", "connected", "Cafe: guest"), ("wlan1", "disconnected", "")]
    adapter = {"org.bluez.Adapter1": {"Address": "aa:bb:cc:dd:ee:ff", "Powered": True}}
    assert adapter_of({"/a": {}, "/b": adapter}) == MAC
    for objects, why in (({}, "missing"), ({"/b": {"org.bluez.Adapter1": {"Address": MAC, "Powered": False}}}, "off")):
        try:
            adapter_of(objects)
            raise AssertionError
        except RadioError as error:
            assert str(error) == why


def test_vectors():
    """The numbers BluetoothTunnelTest.kt checks too: both sides must derive the same keys and seal the same bytes."""
    transcript = b"DHB1D\x03abc" + bytes(range(16)) + bytes(range(16, 32))
    key = derive(b"secret", b"key phone", transcript)
    assert key.hex() == VECTOR_KEY
    assert Sealer(key).seal(HEAD.pack(DATA, 7) + b"hello").hex() == VECTOR_RECORD


VECTOR_KEY = "8812d3fbd0387ae4f86433b73a893b1cd9233a24bad78739aa61e6c825df7e32"
VECTOR_RECORD = "0018b57d6c5c34e91c5589ee97b85f57fc2eab984e24bd7c6e95"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        asyncio.run(test_bluetooth(Path(tmp)))
        test_rights_follow(Path(tmp))
        asyncio.run(test_hotspot(Path(tmp)))
    asyncio.run(test_cancelled_write())
    test_parsing()
    test_vectors()
    print("direct connection tests passed")

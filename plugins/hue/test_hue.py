import asyncio
import contextlib
import importlib.util
import io
import json
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("hue_plugin", HERE / "plugin.py")
hue = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hue)
NETS = [{"name": "Ethernet", "ip": "127.0.0.1", "broadcast": None, "network": "127.0.0.0/8", "kind": "lan"},
        {"name": "Tailscale", "ip": "100.64.0.9", "broadcast": None, "network": "100.64.0.0/10", "kind": "tailscale"}]
hue.networks = lambda: NETS
browsed, mdns = [], []


async def fake_browse(net):
    browsed.append(net["name"])
    return mdns if net["name"] == "Tailscale" else []


hue.browse = fake_browse

USER = "s3cr3t-hue-username"


class FakeBridge:
    def __init__(self):
        self.pressed, self.users, self.posts, self.puts, self.found = False, set(), [], [], []
        self.lights = {
            "1": {"name": "Desk", "type": "Extended color light",
                  "state": {"on": True, "bri": 254, "xy": [0.3, 0.3], "ct": 300, "reachable": True}},
            "2": {"name": "Hall", "type": "Dimmable light", "state": {"on": False, "bri": 127, "reachable": True}},
            "3": {"name": "Porch", "type": "Extended color light",
                  "state": {"on": True, "bri": 200, "xy": [0.3, 0.3], "ct": 300, "reachable": False}},
        }
        self.groups = {
            "1": {"name": "Office", "type": "Room", "lights": ["1", "2"], "state": {"any_on": True, "all_on": False}},
            "2": {"name": "Hue Sync", "type": "Entertainment", "lights": ["1"], "state": {"any_on": True}},
        }
        self.scenes = {
            "abc": {"name": "Relax", "type": "GroupScene", "group": "1"},
            "old": {"name": "Leftover", "type": "LightScene", "recycle": True},
        }

    async def discovery(self, _):
        return web.json_response(self.found)

    async def config(self, _):
        return web.json_response({"name": "Living room bridge", "modelid": "BSB002", "bridgeid": "001788FFFE000000"})

    async def pair(self, req):
        self.posts.append(await req.json())
        if not self.pressed:
            return web.json_response([{"error": {"type": 101, "address": "", "description": "link button not pressed"}}])
        self.users.add(USER)
        return web.json_response([{"success": {"username": USER}}])

    async def api(self, req):
        if req.match_info["user"] not in self.users:
            return web.json_response([{"error": {"type": 1, "address": "/", "description": "unauthorized user"}}])
        path = req.match_info["path"]
        if req.method == "PUT":
            body = await req.json()
            self.puts.append((path, body))
            return web.json_response([{"success": {f"/{path}/{k}": v}} for k, v in body.items()])
        if path.startswith("scenes/"):
            return web.json_response(self.scenes[path.split("/")[1]])
        return web.json_response({"lights": self.lights, "groups": self.groups, "scenes": self.scenes}[path])


class Host:
    def __init__(self):
        self.state, self.data, self.http = {}, Path(tempfile.mkdtemp()), aiohttp.ClientSession()

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        self.kicks = getattr(self, "kicks", 0) + 1


async def until(check, seconds=5):
    for _ in range(int(seconds * 50)):
        if check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("timed out")


async def fails(call, words):
    try:
        await call
    except (ValueError, ConnectionError) as e:
        assert words in str(e).lower(), str(e)
        return
    raise AssertionError("did not fail")


async def main():
    fake = FakeBridge()
    app = web.Application()
    app.router.add_get("/discovery", fake.discovery)
    app.router.add_post("/api", fake.pair)
    app.router.add_get("/api/config", fake.config)
    app.router.add_route("*", "/api/{user}/{path:.+}", fake.api)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    hue.DISCOVERY = f"http://127.0.0.1:{port}/discovery"
    hue.PAIR_EVERY = 0.02
    out = io.StringIO()

    class Req:
        query = {}
        get = {"role": "admin"}.get

    class Guest:
        query = {"refresh": "1"}
        get = {"role": "control"}.get

    host = Host()
    plugin = hue.Hue(host, HERE)
    await plugin.start()
    await until(lambda: plugin.problem == "none")
    assert "address" in plugin.status().lower() and not fake.posts

    probe_host = Host()
    probing = hue.Hue(probe_host, HERE)
    probing.config, probing.saved, probing.found, probing.scanned = {"bridge": f"127.0.0.1:{port}"}, {}, [], False
    mdns.append("127.0.0.1")
    browsed.clear()
    listing = json.loads((await probing.detected_route(Req)).body)
    assert browsed == ["Ethernet", "Tailscale"] and probing.scanned
    assert [(d["address"], d["online"]) for d in listing["devices"]] == [(f"127.0.0.1:{port}", True), ("127.0.0.1", False)]
    assert listing["devices"][0] == {"id": "001788FFFE000000", "label": "Living room bridge", "detail": "BSB002", "icon": "sun",
                                     "address": f"127.0.0.1:{port}", "via": "Ethernet", "online": True}
    assert [n["name"] for n in listing["scanned"]] == ["Ethernet", "Tailscale"]
    await probing.detected_route(Guest)
    assert browsed == ["Ethernet", "Tailscale"]
    Req.query = {"refresh": "1"}
    await probing.detected_route(Req)
    assert browsed == ["Ethernet", "Tailscale"] * 2
    Req.query = {}
    mdns.clear()
    await probe_host.http.close()

    fake.found = [{"id": "001788fffe000000", "internalipaddress": f"127.0.0.1:{port}"}]
    with contextlib.redirect_stdout(out):
        plugin = hue.Hue(host, HERE)
        await plugin.start()
        await until(lambda: plugin.problem == "button")
        assert "button" in plugin.status().lower() and not host.state["hue"]["connected"]
        tries = len(fake.posts)
        fake.pressed = True
        await until(lambda: plugin.saved.get("username") == USER)
        assert len(fake.posts) > tries and fake.posts[0]["devicetype"].startswith("dashhub#")
        token = json.loads((host.data / "plugins" / "hue.token.json").read_text("utf-8"))
        assert token == {"bridge": f"127.0.0.1:{port}", "username": USER}
        await plugin.stop()

        posts = len(fake.posts)
        plugin = hue.Hue(host, HERE)
        await plugin.start()
        state = await plugin.poll()
        host.set_state("hue", state)
        assert len(fake.posts) == posts and plugin.status() is None
        assert state["connected"] is True
        assert state["on"] == {"light-1": True, "light-2": False, "light-3": None, "room-1": True}
        assert state["brightness"] == {"light-1": 1.0, "light-2": 0.5, "light-3": None, "room-1": 1.0}
        assert state["reachable"] == {"light-1": True, "light-2": True, "light-3": False}
        assert state["names"] == {"light-1": "Desk", "light-2": "Hall", "light-3": "Porch", "room-1": "Office"}
        assert USER not in json.dumps(host.state)

        lights = json.loads((await plugin.lights_route(None)).body)
        assert [i["value"] for i in lights] == ["light-1", "light-2", "light-3", "room-1"]
        scenes = json.loads((await plugin.scenes_route(None)).body)
        assert scenes == [{"value": "abc", "label": "Relax", "group": "Office", "icon": "star"}]

        await plugin.light("light-1")
        await plugin.light("room-1", mode="on")
        await plugin.light("light-2", mode="off")
        await plugin.brightness(0.5, light="light-2")
        await plugin.brightness(0, light="light-1")
        await plugin.set_brightness("room-1", percent=100)
        await plugin.color("light-1", color="#ff0000")
        await plugin.white("room-1", kelvin=4000)
        await plugin.white("light-1", kelvin=20000)
        await plugin.scene("abc")
        assert fake.puts == [
            ("lights/1/state", {"on": False}),
            ("groups/1/action", {"on": True}),
            ("lights/2/state", {"on": False}),
            ("lights/2/state", {"on": True, "bri": 127}),
            ("lights/1/state", {"on": False}),
            ("groups/1/action", {"on": True, "bri": 254}),
            ("lights/1/state", {"on": True, "xy": [0.7006, 0.2993]}),
            ("groups/1/action", {"on": True, "ct": 250}),
            ("lights/1/state", {"on": True, "ct": 153}),
            ("groups/1/action", {"scene": "abc"}),
        ], fake.puts

        fake.puts.clear()
        await fails(plugin.color("light-2", color="#ff0000"), "white")
        await fails(plugin.white("light-2", kelvin=3000), "white temperature")
        await fails(plugin.color("light-1", color="tomato"), "color")
        await fails(plugin.light("light-9"), "pick")
        await fails(plugin.scene("../config"), "pick")
        assert not fake.puts
        assert hue.xy("#fff") == hue.xy("#ffffff") and hue.xy("oklch(0.380 0.11 20)")[0] > 0.4 and hue.xy("#000") is None

        fake.users.clear()
        await plugin.poll()
        assert not (host.data / "plugins" / "hue.token.json").exists() and plugin.status()
        await until(lambda: plugin.saved.get("username") == USER and plugin.problem == "connecting")
        assert (await plugin.poll())["connected"]

        await runner.cleanup()
        state = await plugin.poll()
        assert state["connected"] is False and plugin.problem == "off"
        assert set(state["on"].values()) == {None} and set(state["brightness"].values()) == {None}
        assert set(state["reachable"].values()) == {None} and state["names"]["light-1"] == "Desk"
        assert "isn't answering" in plugin.status()
        await fails(plugin.light("light-1"), "isn't answering")
        await plugin.stop()
    assert USER not in out.getvalue()
    await host.http.close()


def resource(kind, rid, v1=None, **values):
    return {"type": kind, "id": rid, **({"id_v1": v1} if v1 is not None else {}), **values}


def lamp(rid, v1, name, owner, on, brightness, **values):
    return resource("light", rid, v1, metadata={"name": name}, owner={"rid": owner, "rtype": "device"}, on={"on": on},
                    dimming={"brightness": brightness}, **values)


class ModernBridge:
    """A bridge that only answers over HTTPS, on API v2, and still pairs on /api."""

    def __init__(self):
        self.users, self.puts, self.reads, self.streams, self.refuse, self.slow, self.stranger = {USER}, [], 0, [], None, None, False
        white = {"mirek": 300, "mirek_valid": True, "mirek_schema": {"mirek_minimum": 153, "mirek_maximum": 454}}
        point = {"xy": {"x": 0.7006, "y": 0.2993}}
        self.resources = [
            lamp("l-desk", "/lights/1", "Desk", "d-desk", True, 100.0, color=point, color_temperature={**white, "mirek": None, "mirek_valid": False}),
            lamp("l-hall", "/lights/2", "Hall", "d-hall", False, 50.0, color_temperature=white),
            lamp("l-porch", "/lights/3", "Porch", "d-porch", True, 80.0),
            lamp("l-new", None, "Attic", "d-new", True, 20.0),
            *(resource("zigbee_connectivity", f"z-{k}", "", owner={"rid": f"d-{k}", "rtype": "device"}, status=status)
              for k, status in (("desk", "connected"), ("hall", "connected"), ("porch", "connectivity_issue"))),
            resource("grouped_light", "g-office", "/groups/1", on={"on": True}),
            resource("grouped_light", "g-down", "/groups/4", on={"on": True}),
            resource("room", "r-office", "/groups/1", metadata={"name": "Office"},
                     children=[{"rid": "d-desk", "rtype": "device"}, {"rid": "d-hall", "rtype": "device"}], services=[{"rid": "g-office", "rtype": "grouped_light"}]),
            resource("zone", "r-down", "/groups/4", metadata={"name": "Downstairs"},
                     children=[{"rid": "l-hall", "rtype": "light"}], services=[{"rid": "g-down", "rtype": "grouped_light"}]),
            resource("scene", "s-relax", "/scenes/abc", metadata={"name": "Relax"}, group={"rid": "r-office", "rtype": "room"}),
            resource("motion", "m-1", "/sensors/9"),
        ]

    def allowed(self, req):
        return req.headers.get("hue-application-key") in self.users

    async def read(self, req):
        if not self.allowed(req):
            return web.Response(status=403, text="<html>Forbidden</html>")
        self.reads += 1
        found = json.dumps({"errors": [], "data": self.resources})
        if self.slow:
            await self.slow.wait()
        return web.Response(text=found, content_type="application/json")

    async def write(self, req):
        if not self.allowed(req):
            return web.Response(status=403)
        self.puts.append((req.match_info["path"], await req.json()))
        errors = [{"description": "device (light) has issues, command may not have effect"}] if self.refuse else []
        return web.json_response({"errors": errors, "data": []}, status=self.refuse or 200)

    async def stream(self, req):
        if not self.allowed(req):
            return web.Response(status=403)
        out = web.StreamResponse(headers={"Content-Type": "text/event-stream"})
        await out.prepare(req)
        await out.write(b": hi\n\n")
        self.streams.append(out)
        await asyncio.sleep(60)
        return out

    async def tell(self, kind, *parts):
        await self.streams[-1].write(f"id: 1:0\ndata: {json.dumps([{'type': kind, 'id': 'e', 'data': parts}])}\n\n".encode())

    async def pair(self, _):
        return web.json_response([{"success": {"username": USER}}])

    async def config(self, _):
        return web.Response(status=401, text="<html>Log in</html>") if self.stranger else web.json_response({"bridgeid": "001788FFFE000000"})

    async def serve(self):
        folder = Path(tempfile.mkdtemp())
        cert, key = folder / "cert.pem", folder / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "30", "-subj", "/CN=001788fffe000000",
                        "-keyout", str(key), "-out", str(cert)], check=True, capture_output=True)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        app = web.Application()
        app.router.add_get("/clip/v2/resource", self.read)
        app.router.add_put("/clip/v2/resource/{path:.+}", self.write)
        app.router.add_get("/eventstream/clip/v2", self.stream)
        app.router.add_post("/api", self.pair)
        app.router.add_get("/api/config", self.config)
        self.runner = web.AppRunner(app, shutdown_timeout=0.1)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0, ssl_context=context)
        await site.start()
        return f"127.0.0.1:{site._server.sockets[0].getsockname()[1]}"


async def modern():
    if not shutil.which("openssl"):
        print("hue: openssl missing, API v2 not checked")
        return
    fake = ModernBridge()
    address = await fake.serve()
    hue.RETRY = 0.02
    host = Host()
    plugin = hue.Hue(host, HERE)
    plugin.config = {"bridge": address}
    (host.data / "plugins").mkdir()
    (host.data / "plugins" / "hue.token.json").write_text(json.dumps({"bridge": address, "username": USER}), "utf-8")
    await plugin.start()
    state = await plugin.poll()
    host.set_state("hue", state)
    assert plugin.v2 is True and plugin.interval == hue.LIVE_EVERY and state["connected"]
    # The ids of API v1 stay, or every saved widget would lose its light.
    assert state["names"] == {"light-l-new": "Attic", "light-1": "Desk", "light-2": "Hall", "light-3": "Porch", "room-4": "Downstairs", "room-1": "Office"}
    assert state["on"] == {"light-1": True, "light-2": False, "light-3": None, "light-l-new": True, "room-1": True, "room-4": True}
    assert state["brightness"] == {"light-1": 1.0, "light-2": 0.5, "light-3": None, "light-l-new": 0.2, "room-1": 1.0, "room-4": 0.5}, state["brightness"]
    lamps = plugin.lamps()
    assert lamps["1"]["color"] and lamps["1"]["state"]["saturation"] > 99 and min(lamps["1"]["state"]["hue"], 360 - lamps["1"]["state"]["hue"]) < 2, lamps["1"]
    assert not lamps["2"]["color"] and lamps["2"]["state"]["kelvin"] == 3333 and lamps["3"]["state"] is None
    assert json.loads((await plugin.scenes_route(None)).body) == [{"value": "abc", "label": "Relax", "group": "Office", "icon": "star"}]

    await until(lambda: fake.streams)
    reads = fake.reads
    await plugin.poll()
    assert fake.reads == reads, "a press must not read the whole bridge again while the stream is open"

    seen = lambda: host.state["hue"]
    await fake.tell("update", {"id": "l-hall", "type": "light", "on": {"on": True}}, {"id": "l-hall", "type": "light", "dimming": {"brightness": 25.0}})
    await until(lambda: seen()["on"]["light-2"] is True and seen()["brightness"]["light-2"] == 0.25)
    assert plugin.lamps()["2"]["white"], "a partial update must keep the rest of the light"
    await fake.tell("update", {"id": "z-porch", "type": "zigbee_connectivity", "status": "connected"}, {"id": "g-office", "type": "grouped_light", "on": {"on": False}})
    await until(lambda: seen()["reachable"]["light-3"] and seen()["on"]["room-1"] is False)
    await fake.tell("add", lamp("l-late", "/lights/8", "Lamp", "d-late", True, 10.0))
    await until(lambda: "light-8" in seen()["names"])
    await fake.tell("delete", {"id": "l-late", "type": "light"})
    await until(lambda: "light-8" not in seen()["names"])
    await fake.tell("update", {"id": "unknown", "type": "light", "on": {"on": True}})

    await plugin.light("light-1")
    assert plugin._state()["on"]["light-1"] is False, "a second press must see the first one"
    await plugin.brightness(0.5, light="room-1")
    await plugin.color("light-1", color="#ff0000")
    await plugin.white("light-2", kelvin=2000)
    await plugin.set_lamp("1", fade=400, soft=True, level=1)
    await plugin.scene("abc")
    assert fake.puts == [
        ("light/l-desk", {"on": {"on": False}}),
        ("grouped_light/g-office", {"on": {"on": True}, "dimming": {"brightness": 50.0}}),
        ("light/l-desk", {"on": {"on": True}, "color": {"xy": {"x": 0.7006, "y": 0.2993}}}),
        ("light/l-hall", {"on": {"on": True}, "color_temperature": {"mirek": 454}}),
        ("light/l-desk", {"dimming": {"brightness": 100.0}, "dynamics": {"duration": 400}}),
        ("scene/s-relax", {"recall": {"action": "active"}}),
    ], fake.puts
    await fails(plugin.scene("gone"), "pick")
    fake.refuse = 207
    await plugin.light("room-1", mode="on")
    fake.refuse = 400
    await fails(plugin.light("room-1", mode="on"), "refused")
    fake.refuse = None

    # A change that arrives while the whole bridge is being read is newer than what that reading says.
    plugin.synced, fake.slow, reads = 0, asyncio.Event(), fake.reads
    reading = asyncio.create_task(plugin.poll())
    await until(lambda: fake.reads > reads)
    await fake.tell("update", {"id": "l-new", "type": "light", "on": {"on": False}})
    await until(lambda: plugin.late)
    fake.slow.set()
    assert (await reading)["on"]["light-l-new"] is False
    fake.slow = None

    # The bridge closes the stream: DashHub asks to be polled, which opens a new one.
    kicks, opened = getattr(host, "kicks", 0), len(fake.streams)
    fake.streams[-1].force_close()
    fake.streams[-1]._req.transport.close()
    await until(lambda: getattr(host, "kicks", 0) > kicks)
    await plugin.poll()
    await until(lambda: len(fake.streams) > opened)

    hue.UNUSED = 0.05
    plugin.synced = 0
    await plugin.poll()
    listener = plugin.listener
    await until(lambda: plugin.listener is None and listener.cancelled())
    hue.UNUSED = 150
    await plugin.light("light-1", mode="off")
    assert fake.puts[-1] == ("light/l-desk", {"on": {"on": False}}), "a press still works once nothing listens"

    # One missed answer must not leave a recent bridge on API v1.
    plugin.v2, plugin.probed = False, time.monotonic() - hue.PROBE_EVERY - 1
    assert (await plugin.poll())["connected"] and plugin.v2 and len(fake.streams) > opened

    plugin.synced = time.monotonic()
    plugin.config["bridge"] = "127.0.0.1:1"
    await fails(plugin.light("light-1"), "isn't answering")
    assert (await plugin.poll())["connected"] is False, "a press that fails must not leave the lights shown as live"
    plugin.config["bridge"] = address

    with contextlib.redirect_stdout(io.StringIO()) as out:
        fake.users.clear()
        fake.stranger = True
        assert (await plugin.poll())["connected"] is False and plugin.saved["username"] == USER
        assert (host.data / "plugins" / "hue.token.json").exists(), "another device at this address must not erase the key"
        fake.stranger = False
        await plugin.poll()
        assert not plugin.v2 and plugin.status()
        fake.users.add(USER)
        await until(lambda: plugin.saved.get("username") == USER)
        assert (await plugin.poll())["connected"] and plugin.v2
        await fake.runner.cleanup()
        plugin.synced = 0
        assert (await plugin.poll())["connected"] is False and plugin.problem == "off"
        assert plugin.v2 is None and plugin.listener is None and plugin.interval == 2
    assert USER not in out.getvalue() and USER not in json.dumps(host.state)
    await plugin.stop()
    await host.http.close()


async def both():
    await main()
    await modern()


asyncio.run(both())
print("hue: ok")

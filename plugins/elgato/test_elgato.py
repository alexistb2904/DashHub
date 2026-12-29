import asyncio
import importlib.util
import json
import os
import socket
import sys
import tempfile
from pathlib import Path

import aiohttp
import zeroconf.asyncio
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("elgato_plugin", HERE / "plugin.py")
elgato = importlib.util.module_from_spec(spec)
spec.loader.exec_module(elgato)
elgato.MDNS = False
NETS = [{"name": "Ethernet", "ip": "127.0.0.1", "broadcast": None, "network": "127.0.0.0/8", "kind": "lan"},
        {"name": "Tailscale", "ip": "100.64.0.9", "broadcast": None, "network": "100.64.0.0/10", "kind": "tailscale"}]
elgato.networks = lambda: NETS


class FakeZeroconf:
    made = []

    def __init__(self, **options):
        self.options, self.zeroconf = options, object()
        self.made.append(options)

    async def async_close(self):
        pass


class FakeBrowser:
    def __init__(self, *_, **__):
        pass

    async def async_cancel(self):
        pass

KEY, STRIP = "BW33J1A00001", "EW52J1A00002"


class FakeLight:
    def __init__(self, info, state):
        self.info, self.state, self.puts = info, state, []

    async def lights(self, req):
        if req.method == "PUT":
            body = await req.json()
            self.puts.append(body)
            self.state.update(body["lights"][0])
        return web.json_response({"numberOfLights": 1, "lights": [self.state]})

    async def accessory(self, _):
        return web.json_response(self.info)

    async def serve(self):
        app = web.Application()
        app.router.add_route("*", "/elgato/lights", self.lights)
        app.router.add_get("/elgato/accessory-info", self.accessory)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()
        return site._server.sockets[0].getsockname()[1]


class Host:
    def __init__(self):
        self.state, self.data, self.http = {}, Path(os.environ["DASHHUB_DATA"]), aiohttp.ClientSession()

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass


async def fails(call, words):
    try:
        await call
    except (ValueError, ConnectionError) as e:
        assert words in str(e).lower(), str(e)
        return
    raise AssertionError("did not fail")


def closed_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def main():
    key = FakeLight({"productName": "Elgato Key Light", "serialNumber": KEY, "displayName": "Desk light"},
                    {"on": 1, "brightness": 40, "temperature": 200})
    strip = FakeLight({"productName": "Elgato Light Strip", "serialNumber": STRIP, "displayName": ""},
                      {"on": 0, "brightness": 70, "hue": 40.0, "saturation": 77.0})
    p1, p2 = await key.serve(), await strip.serve()
    host = Host()
    plugin = elgato.Elgato(host, HERE)
    plugin.config = {"addresses": [f"127.0.0.1:{p1}", f"localhost:{p1}", f"127.0.0.1:{p2}", " "]}
    await plugin.start()
    elgato.MDNS, elgato.SETTLE = True, 0
    zeroconf.asyncio.AsyncZeroconf, zeroconf.asyncio.AsyncServiceBrowser = FakeZeroconf, FakeBrowser
    await plugin._listen()
    assert FakeZeroconf.made == [{"interfaces": ["127.0.0.1", "100.64.0.9"]}]
    await plugin._unlisten()
    elgato.networks = lambda: 1 / 0
    await plugin._listen()
    assert FakeZeroconf.made[-1] == {}
    await plugin._unlisten()
    elgato.networks = lambda: NETS
    elgato.MDNS = False
    assert "no elgato light" in plugin.status().lower() and host.state["elgato"]["connected"] is False

    state = await plugin.poll()
    assert plugin.status() is None and state["connected"] is True
    assert state["on"] == {KEY: True, STRIP: False}
    assert state["brightness"] == {KEY: 0.4, STRIP: 0.7}
    assert state["temperature"] == {KEY: 5000, STRIP: None}
    assert state["names"] == {KEY: "Desk light", STRIP: "Elgato Light Strip"}
    lights = json.loads((await plugin.lights_route(None)).body)
    assert [i["value"] for i in lights] == [KEY, STRIP]

    class Req:
        query = {}
        get = {"role": "admin"}.get

    class Guest:
        query = {"refresh": "1"}
        get = {"role": "control"}.get

    listing = json.loads((await plugin.detected_route(Req)).body)
    assert [d["id"] for d in listing["devices"]] == [KEY, STRIP]
    assert listing["devices"][0] == {"id": KEY, "label": "Desk light", "detail": "Elgato Key Light", "icon": "sun",
                                     "address": f"localhost:{p1}", "via": "", "online": True}
    assert [n["name"] for n in listing["scanned"]] == ["Ethernet", "Tailscale"]

    await plugin.light(KEY)
    await plugin.light(STRIP, mode="on")
    await plugin.brightness(0.25, light=KEY)
    await plugin.brightness(0, light=KEY)
    await plugin.temperature(KEY, kelvin=5000)
    await plugin.temperature(KEY, kelvin=2700)
    await plugin.temperature(KEY, kelvin=7000)
    await plugin.color(STRIP, color="#ff0000")
    await plugin.color(STRIP, color="#00f")
    wrap = lambda values: {"numberOfLights": 1, "lights": [values]}  # noqa: E731
    assert key.puts == [wrap(v) for v in (
        {"on": 0}, {"on": 1, "brightness": 25}, {"on": 0},
        {"on": 1, "temperature": 200}, {"on": 1, "temperature": 344}, {"on": 1, "temperature": 143},
    )], key.puts
    assert strip.puts == [wrap(v) for v in (
        {"on": 1}, {"on": 1, "hue": 0, "saturation": 100}, {"on": 1, "hue": 240, "saturation": 100},
    )], strip.puts
    state = await plugin.poll()
    assert state["temperature"][KEY] == 6993 and state["on"] == {KEY: True, STRIP: True}

    await fails(plugin.color(KEY, color="#ff0000"), "light strip")
    await fails(plugin.color(STRIP, color="tomato"), "color")
    await fails(plugin.light("nope"), "pick")
    assert len(key.puts) == 6 and len(strip.puts) == 3
    assert elgato.rgb("oklch(0.380 0.11 20)")[0] > elgato.rgb("oklch(0.380 0.11 20)")[2]

    dead = closed_port()
    plugin.config["addresses"].append(f"127.0.0.1:{dead}")
    Req.query = {"refresh": "1"}
    FakeZeroconf.made.clear()
    elgato.MDNS = True
    await plugin.detected_route(Guest)
    assert not FakeZeroconf.made
    listing = json.loads((await plugin.detected_route(Req)).body)
    offline = [d for d in listing["devices"] if not d["online"]]
    assert [d["id"] for d in offline] == [f"127.0.0.1:{dead}"] and offline[0]["via"] == "Ethernet"
    assert f"127.0.0.1:{dead}" in plugin.status()
    await key.runner.cleanup()
    state = await plugin.poll()
    assert state["connected"] is True and state["on"] == {KEY: None, STRIP: True}
    assert state["brightness"][KEY] is None and state["temperature"][KEY] is None and state["names"][KEY] == "Desk light"
    assert plugin.status() == f"Desk light, 127.0.0.1:{dead} isn't answering. Check that it's plugged in and on the network."
    await fails(plugin.light(KEY, mode="on"), "isn't answering")
    await strip.runner.cleanup()
    state = await plugin.poll()
    assert state["connected"] is False and set(state["on"].values()) == {None}
    await plugin.stop()
    await host.http.close()


asyncio.run(main())
print("elgato: ok")

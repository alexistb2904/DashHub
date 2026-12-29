import asyncio
import importlib.util
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import aiohttp
import zeroconf.asyncio
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = str(Path(tempfile.mkdtemp()).resolve())
spec = importlib.util.spec_from_file_location("wled_plugin", HERE / "plugin.py")
wled = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wled)
wled.MDNS = False
wled.SETTLE = 0
NETS = [{"name": "Ethernet", "ip": "127.0.0.1", "broadcast": None, "network": "127.0.0.0/8", "kind": "lan"}]
wled.networks = lambda: NETS

DESK, SHELF = "60019423b441", "a0b7651fe2d8"
PRESETS = {
    "0": {},
    "1": {"n": "Sunset evening", "on": True, "bri": 90, "seg": [{"id": 0, "stop": 60, "fx": 2, "pal": 6, "col": [[255, 0, 0], [0, 0, 0], [0, 0, 0]]}, {"stop": 0}]},
    "4": {"n": "Work\u0007 light", "ql": "W", "seg": {"fx": 0, "pal": 0, "col": ["FFAA00", "000000"]}},
    "9": {"n": "Party playlist", "playlist": {"ps": [1, 4], "dur": [30]}},
    "300": {"n": "Out of range"}, "junk": {"n": "No"}, "5": "broken",
}


class FakeWled:
    """The routes and the WebSocket of a WLED light, as its firmware answers them (json.cpp, ws.cpp)."""

    def __init__(self, mac, name, segments=1, sockets=True):
        self.sockets_on, self.sockets, self.hits, self.commands, self.live, self.drop, self.broken = sockets, set(), [], [], 0, 0, 0
        self.state = {"on": True, "bri": 128, "transition": 7, "ps": -1, "pl": -1, "nl": {"on": False, "dur": 60, "mode": 1, "tbri": 0, "rem": -1},
                      "udpn": {"send": False, "recv": True}, "mainseg": 0,
                      "seg": [{"id": i, "start": i * 60, "stop": i * 60 + 60, "len": 60, "on": True, "bri": 255, "col": [[255, 160, 0], [0, 0, 0], [0, 0, 0]],
                               "fx": 0, "sx": 128, "ix": 64, "pal": 0, "sel": i == 0, **({"n": "Desk edge"} if i else {})} for i in range(segments)]}
        self.info = {"ver": "0.15.0", "vid": 2412100, "leds": {"count": 60 * segments, "lc": 1}, "name": name, "live": False, "ws": 0 if sockets else -1,
                     "fxcount": 5, "palcount": 8, "cpalcount": 1, "fs": {"pmt": 1700000000}, "mac": mac}

    def both(self):
        return {"state": self.state, "info": self.info}

    def change(self, body):
        self.commands.append(body)
        for k in ("on", "bri"):
            if k in body:
                self.state[k] = body[k]
        for part in ("nl", "udpn"):
            self.state[part].update(body.get(part, {}))
        if "ps" in body:
            self.state["ps"] = body["ps"]
        for s in body.get("seg", []):
            self.state["seg"][s["id"]].update({k: v for k, v in s.items() if k not in ("fxdef",)})

    async def json(self, req):
        what = req.match_info["what"]
        self.hits.append(what)
        if req.method == "POST":
            self.change(await req.json())
            return web.json_response(self.state)
        if what == "palx":
            page = int(req.query.get("page", 0))
            pages = [{"0": [[0, 85, 0, 171], [255, 132, 0, 124]], "1": ["r", "r", "r", "r"], "2": ["c1"], "3": ["c1", "c1", "c2", "c2"]},
                     {"6": [[0, 255, 0, 0], [255, 0, 0, 255]], "255": [[0, 0, 255, 0], [255, 0, 255, 0]]}]
            return web.json_response({"m": 1, "p": pages[page]})
        return web.json_response({"si": self.both(), "info": self.info, "eff": ["Solid", "Blink", "Rainbow", "RSVD", "Fire2D@!;;"],
                                  "fxdata": ["", "!,Duty cycle;!,!;!;01", "!,;!;", "", "Cooling,,;;!;2"],
                                  "pal": ["Default", "* Random Cycle", "* Color 1", "* Colors 1&2", "* Color Gradient", "* Colors Only", "Party"]}[what])

    async def presets(self, _):
        self.hits.append("presets")
        if self.broken:
            return web.Response(status=self.broken, text="{")
        return web.json_response(PRESETS)

    async def ws(self, req):
        self.hits.append("ws")
        if not self.sockets_on:
            raise web.HTTPNotFound()
        ws = web.WebSocketResponse()
        await ws.prepare(req)
        self.sockets.add(ws)
        await ws.send_json(self.both())
        async for msg in ws:
            body = json.loads(msg.data)
            assert len(msg.data) <= 528
            if self.drop:
                self.drop -= 1
                await ws.send_json({"error": 3})
            elif "lv" in body:
                self.live += 1 if body["lv"] else 0
                if body["lv"]:
                    await ws.send_bytes(b"L\x01" + bytes([255, 0, 0] * 30 + [0, 0, 255] * 30))
                else:
                    await ws.send_json({"success": True})
            else:
                self.change(body)
                await self.push()
        self.sockets.discard(ws)
        return ws

    async def push(self):
        for ws in list(self.sockets):
            await ws.send_json(self.both())

    async def serve(self, port=0):
        app = web.Application()
        app.router.add_route("*", "/json/{what}", self.json)
        app.router.add_get("/presets.json", self.presets)
        app.router.add_get("/ws", self.ws)
        self.runner = web.AppRunner(app, shutdown_timeout=0.1)
        await self.runner.setup()
        await web.TCPSite(self.runner, "127.0.0.1", port).start()
        self.address = f"127.0.0.1:{self.runner.addresses[0][1]}"
        return self


class Host:
    def __init__(self):
        self.state, self.sent, self.plugins = {}, 0, {}
        self.data, self.http = Path(os.environ["DASHHUB_DATA"]), aiohttp.ClientSession()

    def set_state(self, key, value):
        if self.state.get(key) != value:
            self.sent += 1
            self.state[key] = json.loads(json.dumps(value))

    def kick(self, *_):
        pass


class Req:
    def __init__(self, role="admin", **query):
        self.query, self.role = query, role

    def get(self, *_):
        return self.role


async def until(check, what, seconds=10):
    end = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < end, f"never: {what}"
        await asyncio.sleep(0.02)


async def fails(call, words):
    try:
        await call
    except (ValueError, ConnectionError) as e:
        assert words in str(e).lower(), str(e)
        return
    raise AssertionError("did not fail")


async def body(route):
    return json.loads((await route).body)


def pure():
    assert wled.gradient([[0, 0, 0, 0], [255, 255, 255, 255]])[::7] == ["#000000", "#ffffff"] and len(wled.gradient([[0, 1, 2, 3]])) == 8
    assert wled.gradient(["c1", "c1", "c2"]) == ["c1", "c2"] and wled.gradient(["r", "r"]) == [] and wled.gradient("bad") == []
    assert wled.shade("00FFAA00") == [255, 170, 0] and wled.shade("r") is None and wled.shade([1, 2, 3, 250]) == [251, 252, 253]
    assert wled.frame_colors(b"L\x01" + bytes([255, 0, 0] * 64)) == ["#ff0000"] * 32
    assert wled.frame_colors(b"L\x02\x02\x02" + bytes([255, 0, 0, 0, 0, 255] * 2) + b"trailing") == ["#ff0000", "#0000ff"]
    assert wled.frame_colors(b"L\x02\x10\x10abc") is None and wled.frame_colors(b"") is None
    assert wled.frame_colors(b"L\x01" + bytes(9)) == ["#000000"] * 3
    effects = {e["name"]: e for e in wled.effects_of(["Solid", "Blink", "RSVD", "-", "Wash", "Matrix"], ["", "!,Duty cycle;;!;1", "", "", "", ",Size;;50;2"])}
    assert list(effects) == ["Solid", "Blink", "Wash", "Matrix"]
    assert not effects["Solid"]["speed"] and not effects["Solid"]["palette"]
    assert effects["Blink"]["intensity"] == "Duty cycle" and effects["Blink"]["palette"]
    assert effects["Wash"]["speed"] == effects["Wash"]["intensity"] == "!" and effects["Wash"]["palette"]
    assert effects["Matrix"]["matrix"] and not effects["Matrix"]["palette"] and effects["Matrix"]["speed"] == ""
    presets = wled.presets_of(json.dumps(PRESETS))
    assert [(p["id"], p["name"]) for p in presets] == [("4", "Work light"), ("1", "Sunset evening"), ("9", "Party playlist")]


async def finding(plugin):
    class Zeroconf:
        made = []

        def __init__(self, **options):
            self.zeroconf = object()
            self.made.append(options)

        async def async_close(self):
            pass

    class Browser:
        def __init__(self, *_, **__):
            pass

        async def async_cancel(self):
            pass

    class Info:
        port, properties = 80, {b"mac": b"0123456789ab"}

        def __init__(self, *_):
            pass

        async def async_request(self, *_):
            return True

        def parsed_addresses(self, _):
            return ["127.0.0.9"]

    real = zeroconf.asyncio.AsyncZeroconf, zeroconf.asyncio.AsyncServiceBrowser, zeroconf.asyncio.AsyncServiceInfo
    zeroconf.asyncio.AsyncZeroconf, zeroconf.asyncio.AsyncServiceBrowser, zeroconf.asyncio.AsyncServiceInfo = Zeroconf, Browser, Info
    wled.MDNS = True
    await plugin.poll()
    assert Zeroconf.made == [{"interfaces": ["127.0.0.1"]}]
    plugin._seen(None, wled.SERVICE, "Kitchen._wled._tcp.local.", type("Change", (), {"name": "Added"}))
    await plugin.poll()
    assert plugin.devices["0123456789ab"].address == "127.0.0.9" and len(Zeroconf.made) == 1
    await plugin._drop(plugin.devices.pop("0123456789ab"))
    wled.MDNS = False
    await plugin._unlisten()
    zeroconf.asyncio.AsyncZeroconf, zeroconf.asyncio.AsyncServiceBrowser, zeroconf.asyncio.AsyncServiceInfo = real


async def main():
    pure()
    desk, shelf = await FakeWled(DESK, "Desk strip").serve(), await FakeWled(SHELF, "Shelf", segments=2, sockets=False).serve()
    host = Host()
    plugin = wled.Wled(host, HERE)
    host.plugins[plugin.id], plugin.config = plugin, {"addresses": [f"http://{desk.address}/", shelf.address, " ", "bad address"]}
    await plugin.start()
    lights = lambda: host.state["wled"]["lights"]  # noqa: E731

    # On, with nothing that shows it: no request at all.
    await asyncio.sleep(0.2)
    assert not desk.hits and not shelf.hits and not plugin.idle and plugin.status() is None

    assert await plugin.poll() is None
    await until(lambda: len(lights()) == 3 and all(v.get("effect") for k, v in lights().items() if k != "all"), "both lights read")
    await until(lambda: len(host.state["wled_presets"]) == 2, "the presets")
    assert plugin.status() is None and host.state["wled"]["connected"]
    s = lights()[DESK]
    assert (s["name"], s["on"], s["brightness"], s["color"], s["look"], s["moving"]) == ("Desk strip", True, 0.5, "#ffa000", ["#ffa000"], False)
    assert lights()["all"] == {"on": True, "brightness": 0.5, "nightlight": False, "sync": False}
    scenes = host.state["wled_presets"][DESK]
    assert [p["name"] for p in scenes] == ["Work light", "Sunset evening", "Party playlist"]
    assert scenes[0]["look"] == ["#ffaa00"] and scenes[1]["look"][0] == "#ff0000" and scenes[1]["look"][-1] == "#0000ff" and scenes[2]["look"] == []
    assert set(host.state["wled_segments"]) == {SHELF} and [x["name"] for x in host.state["wled_segments"][SHELF].values()] == ["Segment 1", "Desk edge"]

    # A change made elsewhere comes by the WebSocket. An identical push publishes nothing.
    desk.state.update(on=True, bri=255, ps=1)
    await desk.push()
    await until(lambda: lights()[DESK]["brightness"] == 1, "the push")
    assert lights()[DESK]["preset"] == "Sunset evening" and lights()[DESK]["playing"] == {"1": True}
    sent, hits = host.sent, list(desk.hits)
    for i in range(5):
        desk.info["uptime"] = i
        await desk.push()
    await plugin.poll()
    await asyncio.sleep(0.4)
    assert host.sent == sent and desk.hits == hits and desk.hits.count("presets") == 1

    # The pickers.
    listed = await body(plugin.lights_route(Req()))
    assert [i["value"] for i in listed] == ["all", DESK, SHELF] and len(await body(plugin.lights_route(Req(one="1")))) == 2
    assert [i["value"] for i in await body(plugin.presets_route(Req(light=DESK)))] == ["4", "1", "9"]
    assert [i["value"] for i in await body(plugin.presets_route(Req(light="all")))][0] == "Work light"
    effects = await body(plugin.effects_route(Req(light=DESK)))
    assert [i["value"] for i in effects] == ["r", "0", "1", "2"]
    palettes = {i["value"]: i for i in await body(plugin.palettes_route(Req(light=DESK)))}
    assert palettes["2"]["label"] == "Color 1" and palettes["255"]["label"] == "My palette 1" and palettes["255"]["look"][0] == "#00ff00"
    assert [i["value"] for i in await body(plugin.segments_route(Req(light=SHELF)))] == ["", "0", "1"]
    assert len(await body(plugin.segments_route(Req(light=DESK)))) == 1
    found = await body(plugin.detected_route(Req(refresh="1")))
    assert [(d["id"], d["online"], d["via"], d["detail"]) for d in found["devices"]] == [
        (DESK, True, "Ethernet", "WLED 0.15.0 · 60 LEDs"), (SHELF, True, "Ethernet", "WLED 0.15.0 · 120 LEDs")]

    # Commands, by the WebSocket for one light and by HTTP for the other.
    async def did(fake, call, expected):
        before = len(fake.commands)
        await call
        await until(lambda: len(fake.commands) > before, f"a command {expected}")
        assert fake.commands[-1] == expected, fake.commands[-1]

    posts = desk.hits.count("state")
    await did(desk, plugin.power(DESK), {"on": False})
    await until(lambda: lights()[DESK]["on"] is False and lights()[DESK]["brightness"] == 0, "off")
    count = len(desk.commands)
    await did(shelf, plugin.set_brightness(percent=10, change="down"), {"on": True, "bri": 102, "v": True})
    await plugin.set_brightness(DESK, percent=10, change="down", segment="0")
    assert len(desk.commands) == count, "lowering a light that is off leaves it off"
    await did(desk, plugin.brightness(0.5, light=DESK), {"on": True, "bri": 128, "tt": 2})
    await did(desk, plugin.brightness(0, light=DESK), {"on": False})
    await did(desk, plugin.set_brightness(DESK, percent=20, change="up"), {"on": True, "bri": 51})
    await did(desk, plugin.set_brightness(DESK, percent=90, change="down"), {"on": True, "bri": 1})
    await did(desk, plugin.preset(DESK, "sunset EVENING"), {"ps": 1})
    await until(lambda: lights()[DESK]["playing"] == {"1": True}, "the preset")
    await did(desk, plugin.cycle(DESK), {"ps": 4})
    await did(desk, plugin.cycle(DESK), {"ps": 1})
    await did(desk, plugin.cycle(DESK, step="previous"), {"ps": 4})
    await did(desk, plugin.effect(DESK, "2"), {"on": True, "seg": [{"id": 0, "fx": 2, "fxdef": True}]})
    await did(desk, plugin.palette(DESK, "Party"), {"on": True, "seg": [{"id": 0, "pal": 6}]})
    await until(lambda: lights()[DESK]["moving"] and lights()[DESK]["look"][0] == "#ff0000", "the look of the palette")
    await did(desk, plugin.tune(DESK, speed=100, intensity=0), {"seg": [{"id": 0, "sx": 255, "ix": 0}]})
    await did(desk, plugin.speed(0.5, light=DESK), {"seg": [{"id": 0, "sx": 128}]})
    await did(desk, plugin.color(DESK, "#00f"), {"on": True, "seg": [{"id": 0, "col": [[0, 0, 255]], "fx": 0}]})
    await did(desk, plugin.white(DESK, 3000), {"on": True, "seg": [{"id": 0, "fx": 0, "col": [3000]}]})
    await did(desk, plugin.nightlight(DESK, minutes=999), {"on": True, "nl": {"on": True, "dur": 255, "mode": 1, "tbri": 0}})
    await did(desk, plugin.nightlight(DESK), {"nl": {"on": False}})
    await did(desk, plugin.sync(DESK), {"udpn": {"send": True}})
    assert desk.hits.count("state") == posts
    await did(shelf, plugin.color(SHELF, "#ff0000", plain=False), {"on": True, "seg": [{"id": 0, "col": [[255, 0, 0]]}, {"id": 1, "col": [[255, 0, 0]]}], "v": True})
    await did(shelf, plugin.segment(SHELF, "1"), {"seg": [{"id": 1, "on": False}], "v": True})
    await until(lambda: host.state["wled_segments"][SHELF]["1"]["on"] is False, "the segment off")
    count = len(shelf.commands)
    await plugin.set_brightness(SHELF, percent=10, change="down", segment="1")
    assert len(shelf.commands) == count, "lowering a segment that is off leaves it off"
    await did(shelf, plugin.set_brightness(SHELF, percent=50, segment="1"), {"seg": [{"id": 1, "on": True, "bri": 128}], "v": True})
    await plugin.power("all")
    await until(lambda: lights()["all"]["on"] is False and not desk.state["on"] and not shelf.state["on"], "everything off")
    before = len(desk.commands), len(shelf.commands)
    await plugin.preset("all", "Work light")
    await until(lambda: desk.commands[before[0]:] and shelf.commands[before[1]:], "the preset everywhere")
    assert desk.commands[-1]["ps"] == shelf.commands[-1]["ps"] == 4

    count = len(desk.commands)
    await fails(plugin.power("nope"), "pick a light")
    await fails(plugin.color(DESK, "tomato soup"), "pick a color")
    await fails(plugin.effect(DESK, "Nope"), "no such effect")
    await fails(plugin.preset(DESK, "Nope"), "no such preset")
    await fails(plugin.segment(DESK, "7"), "pick a segment")
    assert len(desk.commands) == count

    # A light short of memory refuses a command with error 3: it is sent once more.
    desk.drop = 1
    await did(desk, plugin.power(DESK, "on"), {"on": True})

    # The live colors: one frame, shared by every screen that asks in the same second.
    shots = await asyncio.gather(*(body(plugin.live_route(Req(light=DESK))) for _ in range(5)))
    assert all(x == shots[0] for x in shots) and shots[0]["colors"][0] == "#ff0000" and shots[0]["colors"][-1] == "#0000ff" and desk.live == 1
    assert (await body(plugin.live_route(Req(light=SHELF))))["colors"] is None and (await body(plugin.live_route(Req(light="x"))))["colors"] is None

    deck = plugin.stream_deck({"type": "wled.strip", "light": DESK}, 3, 1)["faces"]
    assert deck[0]["do"][0]["do"] == "wled.power" and deck[1]["do"][0] == {"do": "wled.preset", "light": DESK, "preset": "4"} and len(deck) >= 3
    assert plugin.stream_deck({"type": "wled.lights"}, 1, 1)["more"]

    # A name that tries to break out is cut, not trusted.
    desk.info["name"] = "x" * 500 + "\n"
    desk.state["seg"].append("junk")
    await desk.push()
    await until(lambda: lights()[DESK]["name"] == "x" * 60, "the long name")
    desk.state["seg"].pop()
    desk.info["name"] = "Desk strip"
    await desk.push()
    await until(lambda: lights()[DESK]["name"] == "Desk strip", "the name")

    await finding(plugin)

    # Nothing shows the lights any more: the sockets close, nothing is asked. A button still works.
    wled.IDLE = 0.1
    await plugin.poll()
    await until(lambda: not desk.sockets and all(d.task is None for d in plugin.devices.values()), "the sockets closed")
    hits = list(desk.hits)
    await asyncio.sleep(0.5)
    assert desk.hits == hits and plugin.zc is None
    await did(desk, plugin.power(DESK), {"on": False, "v": True})
    wled.IDLE = 150

    # Unplugged, then back.
    await plugin.poll()
    await until(lambda: desk.sockets, "the socket back")
    await desk.runner.cleanup()
    await until(lambda: not lights()[DESK]["online"], "the light gone")
    assert "desk strip isn't answering" in plugin.status().lower()
    await fails(plugin.power(DESK), "isn't answering")
    await plugin.power("all", "on")
    await until(lambda: shelf.state["on"], "the other light on")
    port = int(desk.address.rpartition(":")[2])
    await desk.serve(port)
    plugin.devices[DESK].wake.set()
    await until(lambda: lights()[DESK]["online"], "the light back", 20)

    # Removed from the settings, a light goes. Started again, the others are known at once, without a request.
    plugin.config = {"addresses": [desk.address]}
    await plugin.configure()
    assert list(plugin.devices) == [DESK]
    await plugin.stop()
    assert not plugin.pending and not [t for t in asyncio.all_tasks() if "_follow" in repr(t) and not t.done()]
    again = wled.Wled(host, HERE)
    host.plugins[again.id], again.config = again, {"addresses": [desk.address]}
    hits = list(desk.hits)
    await again.start()
    assert list(again.devices) == [DESK] and again.devices[DESK].name == "Desk strip" and desk.hits == hits
    await again.poll()
    await until(lambda: host.state["wled_presets"].get(DESK), "the presets again")
    assert "eff" not in desk.hits[len(hits):], "the effects are kept from the last run"

    # A busy light is asked again later. A presets file nobody can read is not, until it changes.
    d = again.devices[DESK]
    for desk.broken, kept in ((503, False), (200, True)):
        d.presets_at, d.learn_after = "old", 0
        again._learn(d)
        await d.job
        assert (d.presets_at == desk.info["fs"]["pmt"]) is kept, desk.broken
    await again.stop()
    await desk.runner.cleanup()
    await shelf.runner.cleanup()
    await host.http.close()


def check_deck():
    plugin = wled.Wled(__import__("types").SimpleNamespace(state={"wled": {"lights": {"a": {"name": "A", "on": True, "brightness": 0.5}, "b": {"name": "B", "on": False, "brightness": 0.5}}}}, settings={"port": 1}), HERE)
    deck = plugin.stream_deck({"type": "wled.lights"}, 1, 1)
    assert deck["more"] and [f["slide"]["at"] for f in deck["faces"]] == [0.5, 0] and deck["faces"][0]["slide"]["do"] == {"do": "wled.set_brightness", "light": "a"}

check_deck()
asyncio.run(main())
print("wled: ok")

import asyncio
import importlib.util
import json
import os
import socket
import struct
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("lights_plugin", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
lights = sys.modules["lights_plugin"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lights)
lights.MDNS = False
lights.lepro.supported = lambda: False
lights.WAIT = 0.25
NETS = [{"name": "Wi-Fi", "ip": "127.0.0.1", "broadcast": "127.0.0.2", "network": "127.0.0.0/30", "kind": "lan"},
        {"name": "Tailscale", "ip": "127.0.0.5", "broadcast": "127.0.0.3", "network": "127.0.0.5/32", "kind": "tailscale"}]
lights.networks = lambda: NETS
TOKEN = "s3cr3t-nanoleaf-token"


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Udp(asyncio.DatagramProtocol):
    def __init__(self, answer):
        self.answer, self.got, self.sources = answer, [], []

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        self.got.append(data)
        self.sources.append(addr[0])
        for reply, to in self.answer(data, addr):
            self.transport.sendto(reply, to)


async def udp(ip, port, answer):
    _, proto = await asyncio.get_running_loop().create_datagram_endpoint(lambda: Udp(answer), local_addr=(ip, port))
    return proto


class Govee:
    def __init__(self, ip, device, sku):
        self.ip, self.device, self.sku, self.sent = ip, device, sku, []
        self.state = {"onOff": 1, "brightness": 40, "color": {"r": 0, "g": 0, "b": 0}, "colorTemInKelvin": 3000}

    def answer(self, data, addr):
        msg = json.loads(data)["msg"]
        if msg["cmd"] == "scan":
            body = {"ip": self.ip, "device": self.device, "sku": self.sku}
        elif msg["cmd"] == "devStatus":
            body = self.state
        else:
            self.sent.append(msg)
            return []
        return [(json.dumps({"msg": {"cmd": msg["cmd"], "data": body}}).encode(), (addr[0], lights.GOVEE_LISTEN))]


class Wiz:
    def __init__(self, mac, module, pilot):
        self.mac, self.module, self.pilot, self.sent = mac, module, pilot, []

    def answer(self, data, addr):
        msg = json.loads(data)
        if msg["method"] == "getPilot":
            return [(json.dumps({"method": "getPilot", "env": "pro", "result": {"mac": self.mac, **self.pilot}}).encode(), addr)]
        if msg["method"] == "getSystemConfig":
            return [(json.dumps({"method": "getSystemConfig", "result": {"mac": self.mac, "moduleName": self.module}}).encode(), addr)]
        self.sent.append(msg["params"])
        return []


class Lifx:
    MAC = bytes.fromhex("d073d5112233")

    def __init__(self):
        self.sent = []

    def answer(self, data, addr):
        kind = struct.unpack_from("<H", data, 32)[0]
        if kind == 101:
            assert data[8:16] == bytes(8) and data[3] & 0x20
            payload = struct.pack("<HHHHhH32sQ", 21845, 65535, 32768, 3500, 0, 65535, b"Kitchen", 0)
            header = struct.pack("<HHI8s6sBB8sHH", 36 + len(payload), 0x1400, 0, self.MAC + b"\0\0", b"", 0, 0, b"", 107, 0)
            return [(header + payload, addr)]
        assert data[8:14] == self.MAC
        if kind == 701:
            return []
        if kind == 511:
            payload = struct.pack("<HHB", 2, 0, 2) + struct.pack("<8H", 21845, 65535, 32768, 3500, 0, 65535, 16384, 3500) + bytes(80 * 8)
            return [(struct.pack("<HHI8s6sBB8sHH", 36 + len(payload), 0x1400, 0, self.MAC + b"\0\0", b"", 0, 0, b"", 512, 0) + payload, addr)]
        self.sent.append((kind, data[36:]))
        return []


def blob(name, colors):
    def text(s):
        raw = s.encode() + b"\0"
        return struct.pack("<H", len(raw)) + raw
    mode = text("Direct") + struct.pack("<iIIIIIIIIH", 0, 0, 0, 0, 0, 0, 0, 0, 1, 1) + struct.pack("<I", 255)
    mode += text("Wave") + struct.pack("<iIIIIIIIIH", 5, 1, 100, 0, 0, 0, 50, 0, 0, 0)
    zone = text("Keys") + struct.pack("<iIIIH", 1, 0, 0, len(colors), 16) + struct.pack("<II", 1, 2) + struct.pack("<II", 1, 0)
    leds = b"".join(text(f"Key {i}") + struct.pack("<I", i) for i in range(len(colors)))
    body = struct.pack("<i", 5) + b"".join(text(s) for s in (name, "", "1.0", "", "HID")) + struct.pack("<Hi", 2, 0) + mode
    body += struct.pack("<H", 1) + zone + struct.pack("<H", len(colors)) + leds
    body += struct.pack("<H", len(colors)) + b"".join(struct.pack("<I", r | g << 8 | b << 16) for r, g, b in colors)
    return struct.pack("<I", 4 + len(body)) + body


class OpenRGB:
    def __init__(self):
        self.devices = [["Corsair K70", [(0, 0, 255), (0, 0, 128)]], ["Corsair K70", [(0, 0, 0), (0, 0, 0)]]]
        self.got, self.names = [], []
        self.version = 4

    def changed(self):
        self.writer.write(struct.pack("<4sIII", b"ORGB", 0, 100, 0))

    async def serve(self, reader, writer):
        self.writer = writer
        try:
            while True:
                magic, index, kind, size = struct.unpack("<4sIII", await reader.readexactly(16))
                data = await reader.readexactly(size)
                assert magic == b"ORGB"
                self.got.append((kind, index, data))
                if kind == 50:
                    self.names.append(data)
                    writer.write(struct.pack("<4sIII", b"ORGB", 0, 100, 0))
                elif kind == 0:
                    writer.write(struct.pack("<4sIII", b"ORGB", 0, 0, 4) + struct.pack("<I", len(self.devices)))
                elif kind == 1:
                    body = blob(*self.devices[index])
                    writer.write(struct.pack("<4sIII", b"ORGB", index, 1, len(body)) + body)
                elif kind == 40:
                    writer.write(struct.pack("<4sIII", b"ORGB", 0, 40, 4) + struct.pack("<I", self.version))
                elif kind == 150:
                    names = b"".join(struct.pack("<H", len(n)) + n for n in (b"Gaming\0", "Soirée\0".encode()))
                    writer.write(struct.pack("<4sIII", b"ORGB", 0, 150, 6 + len(names)) + struct.pack("<IH", 6 + len(names), 2) + names)
                elif kind == 1050:
                    n = struct.unpack_from("<H", data, 4)[0]
                    self.devices[index][1] = [(c & 255, c >> 8 & 255, c >> 16 & 255) for c in struct.unpack_from(f"<{n}I", data, 6)]
                await writer.drain()
        except asyncio.IncompleteReadError:
            writer.close()


class Nanoleaf:
    def __init__(self):
        self.pressed, self.puts, self.writes, self.scene = False, [], [], "*Solid*"
        self.state = {"on": {"value": False}, "brightness": {"value": 60, "max": 100, "min": 0}, "hue": {"value": 0},
                      "sat": {"value": 0}, "ct": {"value": 4000, "max": 6500, "min": 1200}}

    async def new(self, _):
        if not self.pressed:
            return web.Response(status=403)
        return web.json_response({"auth_token": TOKEN})

    async def info(self, req):
        if req.match_info["token"] != TOKEN:
            return web.Response(status=401)
        return web.json_response({"name": "Shapes 4A2B", "serialNo": "S19124C8036", "state": self.state, "effects": {"select": self.scene, "effectsList": ["Aurora"]},
                                  "panelLayout": {"layout": {"positionData": [{"panelId": 9, "x": 200, "y": 0, "shapeType": 7}, {"panelId": 7, "x": 0, "y": 0, "shapeType": 7},
                                                                              {"panelId": 0, "x": 0, "y": 0, "shapeType": 12}]}}})

    async def put(self, req):
        if req.match_info["token"] != TOKEN:
            return web.Response(status=401)
        body = await req.json()
        self.puts.append(body)
        return web.Response(status=204)

    async def write(self, req):
        self.writes.append(await req.json())
        return web.Response(status=204)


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


async def main():
    lights.GOVEE_LISTEN, lights.GOVEE_PORT, scan = free_port(), free_port(), free_port()
    lights.GOVEE_SCAN = [("127.0.0.2", scan), ("127.0.0.3", scan)]
    lights.WIZ_PORT = lights.LIFX_PORT = free_port()
    lights.WIZ_SCAN = [("127.0.0.2", lights.WIZ_PORT), ("127.0.0.3", lights.WIZ_PORT)]
    lifx_port = free_port()
    lights.LIFX_PORT, lights.LIFX_SCAN = lifx_port, [("127.0.0.4", lifx_port)]

    strip, lamp = Govee("127.0.0.2", "1F:80:C5:32:32:36:72:4E", "H6159"), Govee("127.0.0.3", "AA:BB:CC:DD:EE:FF:00:11", "H6008")
    scans = []
    for g in (strip, lamp):
        scans.append(await udp(g.ip, scan, g.answer))
        await udp(g.ip, lights.GOVEE_PORT, g.answer)
    color = Wiz("a8bb50c0ffee", "ESP01_SHRGB1C_31", {"state": True, "dimming": 70, "r": 255, "g": 0, "b": 0})
    dim = Wiz("a8bb50000042", "ESP06_SHDW9_01", {"state": False, "dimming": 10})
    await udp("127.0.0.2", lights.WIZ_PORT, color.answer)
    await udp("127.0.0.3", lights.WIZ_PORT, dim.answer)
    bulb = Lifx()
    await udp("127.0.0.2", lifx_port, bulb.answer)

    leaf = Nanoleaf()
    app = web.Application()
    app.router.add_post("/api/v1/new", leaf.new)
    app.router.add_get("/api/v1/{token}/", leaf.info)
    app.router.add_put("/api/v1/{token}/state", leaf.put)
    app.router.add_put("/api/v1/{token}/effects", leaf.write)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    leaf_at = f"127.0.0.1:{site._server.sockets[0].getsockname()[1]}"

    rgb = OpenRGB()
    server = await asyncio.start_server(rgb.serve, "127.0.0.1", 0)
    rgb_at = f"127.0.0.1:{server.sockets[0].getsockname()[1]}"

    host = Host()
    plugin = lights.Lights(host, HERE)
    plugin.config.update(addresses=[leaf_at, "127.0.0.9"], openrgb=rgb_at)
    await plugin.start()
    state = await plugin.poll()
    assert "power button" in plugin.status() and leaf_at in plugin.status(), plugin.status()
    leaf.pressed = True
    await plugin.poll()
    state = await plugin.poll()
    host.set_state("lights", state)
    assert json.loads((host.data / "plugins" / "lights.nanoleaf.json").read_text("utf-8")) == {leaf_at: TOKEN}
    assert TOKEN not in json.dumps(state) and TOKEN not in json.dumps(json.loads((await plugin.lights_route(None)).body))
    assert rgb.names == [b"DashHub\0"], rgb.names

    assert state["names"] == {
        "govee-1f-80-c5-32-32-36-72-4e": "Govee H6159 724E", "govee-aa-bb-cc-dd-ee-ff-00-11": "Govee H6008 0011",
        "wiz-a8bb50c0ffee": "WiZ FFEE", "wiz-a8bb50000042": "WiZ 0042", "lifx-d073d5112233": "Kitchen",
        "nanoleaf-s19124c8036": "Shapes 4A2B", "openrgb-corsair-k70": "Corsair K70", "openrgb-corsair-k70-2": "Corsair K70",
    }, state["names"]
    assert state["groups"] == {"all": "All lights", "all-govee": "All Govee lights", "all-wiz": "All WiZ lights", "all-openrgb": "All OpenRGB lights"}
    assert state["connected"] and {k: v for k, v in state["on"].items() if k not in state["groups"]} == {
        "govee-1f-80-c5-32-32-36-72-4e": True, "govee-aa-bb-cc-dd-ee-ff-00-11": True, "wiz-a8bb50c0ffee": True, "wiz-a8bb50000042": False,
        "lifx-d073d5112233": True, "nanoleaf-s19124c8036": False, "openrgb-corsair-k70": True, "openrgb-corsair-k70-2": False}, state["on"]
    assert state["brightness"]["govee-1f-80-c5-32-32-36-72-4e"] == 0.4 and state["brightness"]["wiz-a8bb50c0ffee"] == 0.7
    assert state["brightness"]["lifx-d073d5112233"] == 0.5 and state["brightness"]["nanoleaf-s19124c8036"] == 0.6
    assert state["brightness"]["openrgb-corsair-k70"] == 1.0 and state["brightness"]["openrgb-corsair-k70-2"] == 0
    assert plugin.status() == plugin.t("lights.isnt_answering", name="127.0.0.9"), plugin.status()
    route = json.loads((await plugin.lights_route(None)).body)
    assert [i["value"] for i in route[:4]] == list(state["groups"])
    route = json.loads((await plugin.lights_route(SimpleNamespace(query={"single": "1"}))).body)
    assert [i["group"] for i in route] == ["Govee", "Govee", "WiZ", "WiZ", "LIFX", "Nanoleaf", "OpenRGB", "OpenRGB"], route
    assert [s.sources for s in scans] == [["127.0.0.1"], ["127.0.0.5"]], [s.sources for s in scans]

    detected = json.loads((await plugin.detected_route(SimpleNamespace(query={}))).body)
    assert detected["scanned"] == [{"name": "Wi-Fi", "ip": "127.0.0.1", "kind": "lan"}, {"name": "Tailscale", "ip": "127.0.0.5", "kind": "tailscale"}]
    assert not detected["scanning"]
    seen = {d["id"]: d for d in detected["devices"]}
    assert seen["govee-1f-80-c5-32-32-36-72-4e"] == {"id": "govee-1f-80-c5-32-32-36-72-4e", "label": "Govee H6159 724E", "detail": "Govee H6159",
                                                      "icon": "lightbulb", "address": "127.0.0.2", "via": "Wi-Fi", "online": True,
                                                      "own_name": "Govee H6159 724E"}, seen
    assert seen["govee-aa-bb-cc-dd-ee-ff-00-11"]["via"] == "Tailscale" and seen["wiz-a8bb50000042"]["via"] == "Tailscale"
    assert seen["wiz-a8bb50c0ffee"]["via"] == "Wi-Fi" and seen["wiz-a8bb50c0ffee"]["detail"] == "WiZ ESP01_SHRGB1C_31"
    assert seen["nanoleaf-s19124c8036"]["via"] == "Wi-Fi" and seen["openrgb-corsair-k70"]["online"]
    assert seen["127.0.0.9"] == {"id": "127.0.0.9", "label": "127.0.0.9", "detail": plugin.t("lights.typed"), "icon": "lightbulb",
                                 "address": "127.0.0.9", "via": None, "online": False}, seen["127.0.0.9"]
    assert len(seen) == 9, list(seen)
    await plugin.detected_route(SimpleNamespace(query={"refresh": "1"}, get={"role": "control"}.get))
    assert [s.sources for s in scans] == [["127.0.0.1"], ["127.0.0.5"]], [s.sources for s in scans]
    refreshed = json.loads((await plugin.detected_route(SimpleNamespace(query={"refresh": "1"}, get={"role": "admin"}.get))).body)
    assert refreshed == detected, refreshed
    assert [s.sources for s in scans] == [["127.0.0.1"] * 2, ["127.0.0.5"] * 2], [s.sources for s in scans]
    assert host.state["lights"]["connected"]

    g1, w1, w2, lx, nl, k1, k2 = ("govee-1f-80-c5-32-32-36-72-4e", "wiz-a8bb50c0ffee", "wiz-a8bb50000042", "lifx-d073d5112233",
                                  "nanoleaf-s19124c8036", "openrgb-corsair-k70", "openrgb-corsair-k70-2")
    await plugin.light(g1)
    await plugin.brightness(0.25, light=g1)
    await plugin.color(g1, color="#ff8000")
    await plugin.white(g1, kelvin=10000)
    await plugin.light(w2)
    await plugin.set_brightness(w1, percent=5)
    await plugin.color(w1, color="#00f")
    await plugin.white(w1, kelvin=2700)
    await plugin.brightness(0, light=w1)
    await plugin.light(lx)
    await plugin.color(lx, color="#00ff00")
    await plugin.white(lx, kelvin=4000)
    await plugin.light(nl, mode="on")
    await plugin.brightness(0.5, light=nl)
    await plugin.color(nl, color="#ff0000")
    await plugin.white(nl, kelvin=2700)
    await plugin.brightness(0.5, light=k1)
    await plugin.light(k2)
    await plugin.color(k2, color="#ff0000")
    await asyncio.sleep(0.1)

    assert strip.sent == [
        {"cmd": "turn", "data": {"value": 0}}, {"cmd": "brightness", "data": {"value": 25}},
        {"cmd": "colorwc", "data": {"color": {"r": 255, "g": 128, "b": 0}, "colorTemInKelvin": 0}},
        {"cmd": "colorwc", "data": {"color": {"r": 0, "g": 0, "b": 0}, "colorTemInKelvin": 9000}},
    ], strip.sent
    assert dim.sent == [{"state": True}], dim.sent
    assert color.sent == [{"state": True, "dimming": 10}, {"state": True, "r": 0, "g": 0, "b": 255}, {"state": True, "temp": 2700},
                          {"state": False}], color.sent
    assert bulb.sent == [
        (117, struct.pack("<HI", 0, 0)),
        (102, struct.pack("<BHHHHI", 0, 21845, 65535, 32768, 3500, 0)), (117, struct.pack("<HI", 65535, 0)),
        (102, struct.pack("<BHHHHI", 0, 21845, 0, 32768, 4000, 0)), (117, struct.pack("<HI", 65535, 0)),
    ], bulb.sent
    assert leaf.puts == [{"on": {"value": True}}, {"brightness": {"value": 50}}, {"on": {"value": True}, "hue": {"value": 0}, "sat": {"value": 100}},
                         {"on": {"value": True}, "ct": {"value": 2700}}], leaf.puts
    assert rgb.devices[0][1] == [(0, 0, 128), (0, 0, 128)] and rgb.devices[1][1] == [(255, 0, 0), (255, 0, 0)], rgb.devices
    assert [k for k, i, _ in rgb.got if k in (1050, 1100)] == [1100, 1050] * 3

    assert [p["value"] for p in json.loads((await plugin.profiles_route(None)).body)] == ["Gaming", "Soirée"]
    rgb.got.clear()
    await plugin.openrgb_profile("Soirée")
    await asyncio.sleep(0.1)
    sent = [(k, i, d) for k, i, d in rgb.got if k > 150]
    assert [(k, i) for k, i, _ in sent] == [(152, 0), (1101, 0), (1050, 0), (1101, 1), (1050, 1)], sent
    assert sent[0][2] == "Soirée\0".encode()
    size, index = struct.unpack_from("<Ii", sent[1][2])
    assert size == len(sent[1][2]) and index == 0 and sent[1][2][8:].startswith(b"\x07\0Direct\0"), sent[1]
    assert rgb.devices[1][1] == [(255, 0, 0), (255, 0, 0)], rgb.devices
    rgb.version = 6
    rgb.got.clear()
    await plugin.openrgb_profile("Gaming")
    await asyncio.sleep(0.1)
    assert [k for k, *_ in rgb.got if k > 150] == [152], rgb.got
    await fails(plugin.openrgb_profile("Nope"), "nope")
    await fails(plugin.openrgb_profile(""), "pick")

    await plugin.poll()
    was = plugin.before[k1]
    rgb.got.clear()
    await plugin.effect(k1, effect="rainbow")
    assert plugin._state()["playing"][k1] == {"rainbow": True}
    await asyncio.sleep(0.5)
    assert sum(k == 1050 for k, *_ in rgb.got) >= 3 and len(set(rgb.devices[0][1])) == 2, rgb.got
    await plugin.effect(k1, effect="stop")
    await asyncio.sleep(0.05)
    assert k1 not in plugin.playing and was["look"] == "#0000ff" and rgb.devices[0][1][0][:2] == (0, 0), (plugin.playing, was["look"], rgb.devices)
    plugin.drivers["openrgb"].hoped.clear()
    await plugin.poll()

    # The LEDs of a keyboard follow the place of the keys, not their number.
    assert plugin.lights[k1]["places"] == [0.75, 0.25]
    await plugin.paint(k1, color="#000000", second="#ff0000")
    await asyncio.sleep(0.05)
    assert rgb.devices[0][1][0][0] > rgb.devices[0][1][1][0] > 0, rgb.devices
    await fails(plugin.paint(w1, color="#ff0000"), "led by led")

    # An effect of the device may be saved in its memory: twice in ten seconds, only the last one waits.
    rgb.got.clear()
    await plugin.effect(k1, effect="openrgb:wave", speed="fast")
    await plugin.effect(k1, effect="openrgb:wave", speed="slow")
    await asyncio.sleep(0.1)
    sent = [d for k, _, d in rgb.got if k == 1101]
    assert len(sent) == 1 and struct.unpack_from("<I", sent[0], 8 + 7 + 24)[0] == 10, sent
    assert list(plugin.drivers["openrgb"].later) == [k1]
    await plugin.color(k1, color="#ff0000")
    await asyncio.sleep(0.05)
    assert not plugin.drivers["openrgb"].later and {c[1:] for c in rgb.devices[0][1]} == {(0, 0)} and rgb.devices[0][1][0][0] > 0, rgb.devices

    # OpenRGB says its list changed: the order goes to the device, not to its old number.
    rgb.devices.insert(0, ["Mouse", [(1, 1, 1)]])
    rgb.changed()
    await asyncio.sleep(0.05)
    await plugin.color(k1, color="#00ff00")
    await asyncio.sleep(0.05)
    assert rgb.devices[0][1] == [(1, 1, 1)] and rgb.devices[1][1][0][1] > 0 == rgb.devices[1][1][0][0], rgb.devices
    rgb.devices.pop(0)
    rgb.changed()
    plugin.drivers["openrgb"].hoped.clear()
    await plugin.poll()

    # Turned off in the middle of a fade: the fade ends there.
    fading = asyncio.create_task(plugin.color(k1, color="#ff0000", fade=1))
    await asyncio.sleep(0.25)
    await plugin.light(k1, mode="off")
    await fading
    await asyncio.sleep(0.05)
    assert set(rgb.devices[0][1]) == {(0, 0, 0)}, rgb.devices
    plugin.drivers["openrgb"].hoped.clear()
    await plugin.color(k1, color="#0000ff")
    await plugin.brightness(0.5, light=k1)
    plugin.drivers["openrgb"].hoped.clear()
    await asyncio.sleep(0.05)
    await plugin.poll()

    plugin.lights[k1]["extra"]["modes"].pop("direct")
    plugin.lights[k1]["live"] = False
    plugin.lights[k1].pop("places")
    plugin.drivers["openrgb"].wrote.clear()
    rgb.got.clear()
    await fails(plugin.effect(k1, effect="rainbow"), "effect")
    assert not rgb.got, rgb.got
    await plugin.color(k1, color="#00ff00")
    await plugin.color(k1, color="#0000ff")
    assert list(plugin.drivers["openrgb"].later) == [k1]
    await plugin.drivers["openrgb"].close()
    await asyncio.sleep(0.05)
    assert not plugin.drivers["openrgb"].later and set(rgb.devices[0][1]) == {(0, 0, 128)}, rgb.devices

    color.sent.clear()
    await plugin.drivers["wiz"].send({**plugin.lights[w1], "soft": True}, color=[1, 2, 3])
    await asyncio.sleep(0.05)
    assert color.sent == [{"r": 1, "g": 2, "b": 3}], "following never asks a light to turn on"
    color.sent.clear()
    await plugin.effect(w1, effect="wiz:4", speed="slow")
    await plugin.effect(w1, effect="wiz:5")
    await asyncio.sleep(0.1)
    assert color.sent == [{"state": True, "sceneId": 4}, {"speed": 50}, {"state": True, "sceneId": 5}], color.sent

    await plugin.poll()
    assert plugin.lights[lx]["places"] == [0.25, 0.75] and set(plugin.lights[lx]["effects"]) == {"breathe", "pulse", "move"}
    bulb.sent.clear()
    await plugin.color(lx, color="#00ff00", fade=2)
    await plugin.paint(lx, color="#ff0000", second="#0000ff")
    await plugin.effect(lx, effect="lifx:move")
    await plugin.white(lx, kelvin=4000)
    await plugin.flash(lx, color="#ff0000", times=2)
    await asyncio.sleep(0.1)
    assert bulb.sent[0] == (102, struct.pack("<BHHHHI", 0, 21845, 65535, 32768, 3500, 2000)), bulb.sent[0]
    kinds = [k for k, _ in bulb.sent]
    assert kinds == [102, 117, 510, 508, 117, 508, 102, 117, 117, 103], kinds
    zones = bulb.sent[2][1]
    assert len(zones) == 664 and struct.unpack_from("<IBHB", zones) == (0, 1, 0, 2) and struct.unpack_from("<H", zones, 10)[0] == 65535, zones[:30]
    assert len(bulb.sent[3][1]) == 59 and bulb.sent[3][1][4] == 1 and bulb.sent[5][1][4] == 0
    reserved, transient, hue, sat, bri, _, period, cycles, _, wave = struct.unpack("<BB4HIfhB", bulb.sent[9][1])
    assert (transient, sat, bri, period, cycles, wave) == (1, 65535, 65535, 1000, 2, 4), bulb.sent[9]
    plugin._calm_down(lx)

    leaf.writes.clear()
    await plugin.poll()
    assert plugin.lights[nl]["places"] == [0, 1] and [n for n, _ in plugin.lights[nl]["zones"].values()] == ["Panel 1", "Panel 2"]
    await plugin.paint(nl, color="#ff0000", second="#0000ff", fade=1)
    assert leaf.writes[0]["write"]["animType"] == "static" and leaf.writes[0]["write"]["animData"] == "2 7 1 255 0 0 0 10 9 1 0 0 255 0 10", leaf.writes
    leaf.scene = "*Static*"
    await plugin.poll()
    assert plugin._state()["looks"][nl] == ["#ff0000", "#0000ff"]
    await plugin.paint(nl, zone="9", color="#00ff00")
    assert leaf.writes[1]["write"]["animData"] == "2 7 1 255 0 0 0 0 9 1 0 255 0 0 0", leaf.writes[1]
    await fails(plugin.effect(w2, effect="rainbow"), "only shows white")

    await fails(plugin.color(w2, color="#ff0000"), "only shows white")
    await fails(plugin.white(w2, kelvin=3000), "white temperature")
    await fails(plugin.white(k1, kelvin=3000), "white temperature")
    await fails(plugin.color(w1, color="tomato"), "color")
    await fails(plugin.light("hue-1"), "pick")

    plugin.config["brands"] = ["wiz"]
    state = await plugin.poll()
    assert set(state["names"]) == {w1, w2}, state["names"]

    lights.networks = lambda: []
    assert set((await lights.Wiz().poll(plugin, set(), {})).keys()) == {w1, w2}
    lights.networks = lambda: NETS

    plugin.config["brands"] = lights.BRANDS
    await runner.cleanup()
    server.close()
    await plugin.stop()
    plugin = lights.Lights(host, HERE)
    plugin.config.update(addresses=[leaf_at], openrgb="127.0.0.1:1")
    await plugin.start()
    state = await plugin.poll()
    assert nl not in state["names"] and plugin.drivers["nanoleaf"].tokens == {leaf_at: TOKEN}
    plugin.lights[nl] = {"brand": "nanoleaf", "key": nl, "name": "Shapes 4A2B", "own_name": "Shapes 4A2B", "address": leaf_at, "color": True, "white": True,
                         "extra": {"base": f"http://{leaf_at}/api/v1/{TOKEN}"}, "state": None}
    await fails(plugin.light(nl), "isn't answering")
    await fails(plugin.openrgb_profile("Gaming"), "openrgb isn't answering")
    assert json.loads((await plugin.profiles_route(None)).body) == []
    state = await plugin.poll()
    assert state["on"][nl] is None and "Shapes 4A2B" in plugin.status()
    detected = json.loads((await plugin.detected_route(SimpleNamespace(query={}))).body)
    assert [d["id"] for d in detected["devices"] if not d["online"]] == [nl] and len(detected["devices"]) == 6, detected
    await plugin.stop()
    await host.http.close()


def check_deck():
    plugin = lights.Lights(__import__("types").SimpleNamespace(state={"lights": {"names": {"d": "Desk"}, "on": {"d": True}, "brightness": {"d": 0.4}, "looks": {"d": ["#ff0000"]},
                                                  "colors": {"d": True}, "playing": {"d": {}}}}, settings={"port": 1}), HERE)
    one = plugin.stream_deck({"type": "lights.light", "light": "d"}, 2, 1)
    assert one["more"] and one["faces"][0]["slide"]["at"] == 0.4 and one["faces"][0]["fill"] == "#ff0000" and one["faces"][1]["do"][0]["do"] == "lights.color"
    listed = plugin.stream_deck({"type": "lights.list"}, 1, 1)
    assert listed["more"] and listed["faces"][0]["do"] == [{"do": "lights.light", "light": "d", "mode": "toggle"}]

check_deck()
asyncio.run(main())
print("lights: ok")

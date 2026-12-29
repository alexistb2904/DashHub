import asyncio
import base64
import hashlib
import importlib.util
import json
import os
import socket
import struct
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import aiohttp
from aiohttp import web
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("lights_plugin", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
lights = sys.modules["lights_plugin"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lights)
lights.MDNS = False
lights.lepro.supported = lambda: False
lights.WAIT = 0.15
lights.TIMEOUT = aiohttp.ClientTimeout(total=0.4)
# no interface: every discovery goes to the patched *_SCAN targets only
lights.networks = lambda: []

EMAIL, PASSWORD = "me@example.com", "Pa55 word"


def free_port(kind=socket.SOCK_DGRAM):
    with socket.socket(socket.AF_INET, kind) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Udp(asyncio.DatagramProtocol):
    def __init__(self, answer):
        self.answer, self.got, self.mute = answer, [], False

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        self.got.append(data)
        reply = None if self.mute else self.answer(data)
        if reply:
            self.transport.sendto(reply, addr)


async def udp(ip, port, answer):
    _, proto = await asyncio.get_running_loop().create_datagram_endpoint(lambda: Udp(answer), local_addr=(ip, port))
    return proto


async def serve(app, ip, port):
    runner = web.AppRunner(app, shutdown_timeout=0.1)
    await runner.setup()
    await web.TCPSite(runner, ip, port).start()
    return runner


async def until(check):
    for _ in range(100):
        if check():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("never arrived")


async def raises(call, kind):
    try:
        await call
    except kind:
        return
    raise AssertionError("did not fail")


def fake_plugin(http, **config):
    return SimpleNamespace(config=config, http=http, t=lambda key, **v: f"{key} {v.get('n', '')}".strip(),
                           data_dir=Path(os.environ["DASHHUB_DATA"]), found={})


def sha256(*parts):
    return hashlib.sha256(b"".join(parts)).digest()


class TapoBulb:
    """The device side of KLAP v2, written from python-kasa's klaptransport.py."""

    def __init__(self, **info):
        self.info, self.calls, self.handshakes, self.session = info, [], 0, None
        self.tamper = self.hang = False
        self.auth = sha256(hashlib.sha1(EMAIL.encode()).digest(), hashlib.sha1(PASSWORD.encode()).digest())

    def app(self):
        app = web.Application()
        app.router.add_post("/app/{step}", self.handle)
        return app

    async def handle(self, request):
        step, body = request.match_info["step"], await request.read()
        if self.hang:
            await asyncio.sleep(0.6)
        if step == "handshake1":
            assert len(body) == 16
            self.handshakes += 1
            remote = os.urandom(16)
            self.session = {"id": os.urandom(8).hex().upper(), "local": body, "remote": remote, "open": False}
            response = web.Response(body=remote + sha256(body, remote, self.auth))
            response.headers.add("Set-Cookie", f"TP_SESSIONID={self.session['id']};TIMEOUT=86400")
            return response
        s = self.session
        if not s or request.headers.get("Cookie") != f"TP_SESSIONID={s['id']}":
            return web.Response(status=403)
        seeds = s["local"] + s["remote"] + self.auth
        if step == "handshake2":
            if body != sha256(s["remote"], s["local"], self.auth):
                return web.Response(status=403)
            s["open"], s["seq"] = True, struct.unpack(">i", sha256(b"iv", seeds)[-4:])[0]
            return web.Response()
        key, iv, sign = sha256(b"lsk", seeds)[:16], sha256(b"iv", seeds)[:12], sha256(b"ldk", seeds)[:28]
        seq = int(request.query["seq"])
        packed = struct.pack(">i", seq)
        if not s["open"] or seq != s["seq"] + 1 or body[:32] != sha256(sign, packed, body[32:]):
            return web.Response(status=403)
        s["seq"] = seq
        cipher = Cipher(algorithms.AES(key), modes.CBC(iv + packed))
        opener, unpadder = cipher.decryptor(), padding.PKCS7(128).unpadder()
        ask = json.loads(unpadder.update(opener.update(body[32:]) + opener.finalize()) + unpadder.finalize())
        self.calls.append(ask)
        result = {"error_code": 0, "result": self.info} if ask["method"] == "get_device_info" else {"error_code": 0}
        padder, sealer = padding.PKCS7(128).padder(), cipher.encryptor()
        sealed = sealer.update(padder.update(json.dumps(result).encode()) + padder.finalize()) + sealer.finalize()
        signature = sha256(sign, packed, sealed)
        if self.tamper:
            signature = bytes([signature[0] ^ 1]) + signature[1:]
        return web.Response(body=signature + sealed)

    def sets(self):
        out = [(c["method"], c.get("params")) for c in self.calls if c["method"] != "get_device_info"]
        self.calls.clear()
        return out


def tapo_reply(kind, scheme, http_port):
    result = {"device_type": kind, "device_model": "L530", "mgt_encrypt_schm": {"is_support_https": False, "encrypt_type": scheme, "http_port": http_port}}
    return bytes(16) + json.dumps({"result": result, "error_code": 0}).encode()


async def tapo(http):
    bulb = TapoBulb(device_id="80230000ABCDEF123456", nickname=base64.b64encode("Salon é".encode()).decode(), model="L530", device_on=True,
                    brightness=40, hue=240, saturation=100, color_temp=0, color_temp_range=[2500, 6500], dynamic_light_effect_enable=False)
    web_port, scan_port = free_port(socket.SOCK_STREAM), free_port()
    runner = await serve(bulb.app(), "127.0.0.2", web_port)
    finder = await udp("127.0.0.2", scan_port, lambda d: tapo_reply("SMART.TAPOBULB", "KLAP", web_port))
    old = await udp("127.0.0.3", scan_port, lambda d: tapo_reply("SMART.TAPOBULB", "AES", 80))
    plug = await udp("127.0.0.5", scan_port, lambda d: tapo_reply("SMART.TAPOPLUG", "KLAP", web_port))
    lights.TAPO_SCAN = [(f"127.0.0.{n}", scan_port) for n in (2, 3, 5)]

    plugin = fake_plugin(http)
    driver = lights.Tapo(plugin)
    assert await driver.poll(plugin, set(), {}) == {}
    assert finder.got == [bytes.fromhex("020000010000000000000000463cb5d3")]
    assert driver.seen == {"127.0.0.2": web_port, "127.0.0.3": 80} and driver.old == {"127.0.0.3"}, (driver.seen, driver.old)
    assert bulb.handshakes == 0

    plugin.config.update(tapo_email=f" {EMAIL} ", tapo_password=PASSWORD)
    found = await driver.poll(plugin, set(), {})
    (key, light), = found.items()
    assert key == "tapo-abcdef123456" and light["name"] == "Salon é" and light["model"] == "L530" and light["address"] == "127.0.0.2", found
    assert light["color"] and light["white"] and set(light["effects"]) == {"party", "relax"}
    assert light["state"] == {"on": True, "level": 0.4, "effect": "", "look": "#0000ff"}, light["state"]
    assert set(bulb.calls[0]) == {"method", "request_time_milis"} and abs(bulb.calls[0]["request_time_milis"] - time.time() * 1000) < 5000
    bulb.calls.clear()

    bulb.info.update(color_temp=3000, device_on=False, dynamic_light_effect_enable=True, dynamic_light_effect_id="L2")
    light = (await driver.poll(plugin, set(), {}))[key]
    assert light["state"]["kelvin"] == 3000 and light["state"]["on"] is False and light["state"]["effect"] == "relax", light["state"]
    assert bulb.handshakes == 1
    bulb.calls.clear()

    plain = {**light, "state": {**light["state"], "effect": ""}}
    for change, params in [({"on": True}, {"device_on": True}), ({"on": False}, {"device_on": False}),
                           ({"level": 0.5}, {"device_on": True, "brightness": 50}),
                           ({"color": [255, 128, 0]}, {"device_on": True, "hue": 30, "saturation": 100, "color_temp": 0}),
                           ({"kelvin": 9000}, {"device_on": True, "color_temp": 6500})]:
        await driver.send(plain, **change)
        assert bulb.sets() == [("set_device_info", params)], change
    await driver.send(light, color=[0, 255, 0])
    assert bulb.sets() == [("set_dynamic_light_effect_rule_enable", {"enable": False}),
                           ("set_device_info", {"device_on": True, "hue": 120, "saturation": 100, "color_temp": 0})]
    await driver.play(plain, "party")
    assert bulb.sets() == [("set_device_info", {"device_on": True}), ("set_dynamic_light_effect_rule_enable", {"enable": True, "id": "L1"})]

    bulb.session = None
    await driver.send(plain, level=1)
    assert bulb.handshakes == 2 and bulb.sets() == [("set_device_info", {"device_on": True, "brightness": 100})]

    bulb.tamper = True
    await raises(driver.send(plain, on=True), ConnectionError)
    assert await driver.poll(plugin, set(), {}) == {}
    bulb.tamper = False
    bulb.hang = True
    assert await driver.poll(plugin, set(), {}) == {}
    bulb.hang = False
    assert key in await driver.poll(plugin, set(), {})

    plugin.config["tapo_password"] = "wrong"
    driver.reset()
    before = bulb.handshakes
    assert await driver.poll(plugin, set(), {}) == {} and await driver.poll(plugin, set(), {}) == {}
    assert bulb.handshakes == before + 1 and driver.refused == {"127.0.0.2"}, (bulb.handshakes, driver.refused)
    driver.reset()
    plugin.config["tapo_password"] = PASSWORD
    assert key in await driver.poll(plugin, set(), {})

    silent = lights.Tapo(plugin)
    lights.TAPO_SCAN = [("127.0.0.1", scan_port)]
    assert await silent.poll(plugin, {"127.0.0.1"}, {}) == {} and silent.seen == {}

    host = SimpleNamespace(state={}, data=Path(os.environ["DASHHUB_DATA"]), http=http, set_state=lambda *a: None, kick=lambda *a: None)
    for scan, account, text, values in [
        ([2], {}, "lights.tapo_needs_account", {}),
        ([2], {"tapo_email": EMAIL, "tapo_password": "wrong"}, "lights.tapo_refused", {}),
        ([3], {"tapo_email": EMAIL, "tapo_password": PASSWORD}, "lights.tapo_old", {"address": "127.0.0.3"}),
    ]:
        lights.TAPO_SCAN = [(f"127.0.0.{n}", scan_port) for n in scan]
        real = lights.Lights(host, HERE)
        real.config.update(brands=["tapo"], **account)
        await real.start()
        assert (await real.poll())["names"] == {}
        assert real.status() == real.t(text, **values), real.status()
        await real.stop()

    for proto in (finder, old, plug):
        proto.transport.close()
    await runner.cleanup()


def scramble(data):
    key, out = 171, []
    for byte in data:
        key = byte ^ key
        out.append(key)
    return bytes(out)


def unscramble(data):
    key, out = 171, []
    for byte in data:
        out.append(byte ^ key)
        key = byte
    return bytes(out)


class KasaBulb:
    def __init__(self):
        self.info = {"deviceId": "8012AABBCCDDEEFF00112233", "alias": "Desk", "model": "KL130", "is_color": 1, "is_variable_color_temp": 1,
                     "light_state": {"on_off": 1, "brightness": 70, "color_temp": 0, "hue": 120, "saturation": 100}}
        self.sent = []

    def answer(self, data):
        ask = json.loads(unscramble(data))
        if "system" in ask:
            return scramble(json.dumps({"system": {"get_sysinfo": self.info}}).encode())
        self.sent.append(data)


async def kasa(http):
    bulb, port = KasaBulb(), free_port()
    server = await udp("127.0.0.1", port, bulb.answer)
    lights.KASA_PORT, lights.KASA_SCAN = port, [("127.0.0.1", port)]
    plugin = fake_plugin(http)
    driver = lights.Kasa()
    (key, light), = (await driver.poll(plugin, set(), {})).items()
    assert server.got[0] == scramble(b'{"system":{"get_sysinfo":{}}}')
    assert key == "kasa-eeff00112233", key
    assert light["name"] == "Desk" and light["model"] == "KL130" and light["address"] == "127.0.0.1" and light["color"] and light["white"]
    assert light["state"] == {"on": True, "level": 0.7, "look": "#00ff00"}, light["state"]

    bulb.info["light_state"] = {"on_off": 0, "dft_on_state": {"brightness": 25, "color_temp": 2700, "hue": 0, "saturation": 0}}
    state = (await driver.poll(plugin, set(), {"127.0.0.1": {}}))[key]["state"]
    assert state["on"] is False and state["level"] == 0.25 and state["kelvin"] == 2700, state

    async def wire(**change):
        bulb.sent.clear()
        await driver.send(light, **change)
        await until(lambda: bulb.sent)
        return bulb.sent[0]

    def command(state):
        return scramble(json.dumps({"smartlife.iot.smartbulb.lightingservice": {"transition_light_state": state}}).encode())

    for change, state in [({"on": True}, {"on_off": 1, "ignore_default": 0}), ({"on": False}, {"on_off": 0, "ignore_default": 1}),
                          ({"level": 0.5}, {"on_off": 1, "ignore_default": 1, "brightness": 50}),
                          ({"color": [255, 128, 0]}, {"on_off": 1, "ignore_default": 1, "hue": 30, "saturation": 100, "color_temp": 0}),
                          ({"kelvin": 1000}, {"on_off": 1, "ignore_default": 1, "color_temp": 2500})]:
        got = await wire(**change)
        assert got == command(state), (change, unscramble(got))

    server.mute = True
    assert await lights.Kasa().poll(plugin, {"127.0.0.1"}, {}) == {}
    assert await driver.poll(plugin, set(), {"127.0.0.1": {}}) == {}
    server.mute = False

    async def turns_on_into_a_color():
        # iotbulb.py _set_light_state: any field besides on_off needs ignore_default 1, else the bulb restores its default state
        got = json.loads(unscramble(await wire(on=True, color=[0, 0, 255])))["smartlife.iot.smartbulb.lightingservice"]["transition_light_state"]
        server.transport.close()
        assert got["ignore_default"] == 1, f"Kasa.send(on=True, color=...) sent {got}"

    return turns_on_into_a_color


class YeelightBulb:
    def __init__(self, **props):
        self.props, self.lines, self.mute = props, [], False

    async def handle(self, reader, writer):
        while line := await reader.readline():
            if self.mute:
                continue
            assert line.endswith(b"\r\n")
            ask = json.loads(line)
            self.lines.append(ask)
            result = [self.props.get(p, "") for p in ask["params"]] if ask["method"] == "get_prop" else ["ok"]
            writer.write(b'{"method":"props","params":{"power":"on"}}\r\n')
            writer.write(json.dumps({"id": ask["id"], "result": result}).encode() + b"\r\n")
        writer.close()

    def sets(self):
        out = [(a["method"], a["params"]) for a in self.lines]
        self.lines.clear()
        return out


async def yeelight(http):
    color = YeelightBulb(power="on", bright="80", rgb="16744448", ct="4000", color_mode="1", hue="0", sat="0", name="Kitchen")
    white = YeelightBulb(power="off", bright="30", ct="3000", color_mode="2")
    servers, places = [], []
    for bulb in (color, white):
        port = free_port(socket.SOCK_STREAM)
        servers.append(await asyncio.start_server(bulb.handle, "127.0.0.1", port))
        places.append(f"127.0.0.1:{port}")
    scan_port = free_port()
    reply = (f"HTTP/1.1 200 OK\r\nCache-Control: max-age=3600\r\nLocation: yeelight://{places[0]}\r\nid: 0x0000000002eb9f61\r\n"
             "model: color\r\nsupport: get_prop set_power\r\n\r\n").encode()
    finder = await udp("127.0.0.1", scan_port, lambda d: reply)
    lights.YEELIGHT_SCAN = [("127.0.0.1", scan_port)]
    plugin = fake_plugin(http)
    driver = lights.Yeelight()
    found = await driver.poll(plugin, {places[1]}, {})
    assert finder.got[0] == f'M-SEARCH * HTTP/1.1\r\nHOST: 127.0.0.1:{scan_port}\r\nMAN: "ssdp:discover"\r\nST: wifi_bulb\r\n\r\n'.encode()
    one, two = found["yeelight-0x0000000002eb9f61"], found[f"yeelight-{lights.slug(places[1])}"]
    assert one["name"] == "Kitchen" and one["address"] == places[0] and one["color"] and one["white"]
    assert one["state"] == {"on": True, "level": 0.8, "look": "#ff8000"}, one["state"]
    assert two["name"] == "Yeelight" and not two["color"] and two["white"]
    assert two["state"]["on"] is False and two["state"]["level"] == 0.3 and two["state"]["kelvin"] == 3000, two["state"]
    assert color.lines[0] == {"id": 1, "method": "get_prop", "params": ["power", "bright", "rgb", "ct", "color_mode", "hue", "sat", "name"]}

    color.props.update(color_mode="3", hue="240", sat="100")
    assert (await driver.poll(plugin, set(), {}))["yeelight-0x0000000002eb9f61"]["state"]["look"] == "#0000ff"
    color.lines.clear()

    smooth = ["smooth", 300]
    on = ("set_power", ["on", *smooth])
    for change, commands in [({"on": True}, [on]), ({"on": False}, [("set_power", ["off", *smooth])]),
                             ({"level": 0.5}, [on, ("set_bright", [50, *smooth])]),
                             ({"color": [255, 128, 0]}, [on, ("set_rgb", [16744448, *smooth])]),
                             ({"color": [0, 0, 0]}, [on, ("set_rgb", [1, *smooth])]),
                             ({"kelvin": 1000}, [on, ("set_ct_abx", [1700, *smooth])])]:
        await driver.send(one, **change)
        assert color.sets() == commands, change

    await driver.flow(one, "police", 1, 0.4)
    assert color.sets() == [on, ("start_cf", [0, 1, "50,1,16711680,40,750,7,0,0,50,1,10495,40,750,7,0,0"])]
    await driver.flow(one, "neon", 2, 1)
    assert color.sets() == [on, ("start_cf", [0, 1, "1000,1,16711880,100,1000,1,59135,100,1000,1,7864575,100"])]
    await driver.halt(one)
    assert color.sets() == [("stop_cf", [])]

    color.mute = True
    assert set(await driver.poll(plugin, set(), {})) == {f"yeelight-{lights.slug(places[1])}"}
    finder.mute = True
    silent = lights.Yeelight()
    assert await silent.poll(plugin, {f"127.0.0.1:{free_port(socket.SOCK_STREAM)}"}, {}) == {} and silent.seen == {}

    finder.transport.close()
    for server in servers:
        server.close()


class TwinklyString:
    """The xled v1 REST API: a token works once verified, a new login cancels the previous one."""

    def __init__(self):
        self.token, self.verified, self.logins, self.posts, self.hang = None, False, 0, [], False
        self.mode, self.effect = "color", 2

    def app(self):
        app = web.Application()
        app.router.add_route("*", "/xled/v1/{path:.*}", self.handle)
        return app

    async def handle(self, request):
        if self.hang:
            await asyncio.sleep(0.6)
        path = request.match_info["path"]
        body = await request.json() if request.method == "POST" else None
        if path == "login":
            assert len(base64.b64decode(body["challenge"])) == 32
            self.logins += 1
            self.token, self.verified = base64.b64encode(os.urandom(8)).decode(), False
            return web.json_response({"authentication_token": self.token, "authentication_token_expires_in": 14400,
                                      "challenge-response": f"answer{self.logins}", "code": 1000})
        if request.headers.get("X-Auth-Token") != self.token or not (self.verified or path == "verify"):
            return web.Response(status=401, text="Invalid Token.")
        if path == "verify":
            assert body == {"challenge-response": f"answer{self.logins}"}
            self.verified = True
            return web.json_response({"code": 1000})
        if body is not None:
            self.posts.append((path, body))
            return web.json_response({"code": 1000})
        return web.json_response({"code": 1000, **{
            "gestalt": {"device_name": "Tree", "product_code": "TWS250STP", "mac": "98:f4:ab:38:00:01"},
            "led/effects": {"effects_number": 5},
            "led/mode": {"mode": self.mode},
            "led/out/brightness": {"mode": "enabled", "value": 60},
            "led/color": {"hue": 0, "saturation": 255, "value": 255, "red": 255, "green": 0, "blue": 0},
            "led/effects/current": {"effect_id": self.effect},
        }[path]})

    def sets(self):
        out, self.posts = self.posts, []
        return out


async def twinkly(http):
    string, web_port, scan_port = TwinklyString(), free_port(socket.SOCK_STREAM), free_port()
    runner = await serve(string.app(), "127.0.0.1", web_port)
    finder = await udp("127.0.0.1", scan_port, lambda d: bytes([51, 0, 0, 127]) + b"OKTwinkly_380001\0")
    lights.TWINKLY_PORT, lights.TWINKLY_SCAN = web_port, [("127.0.0.1", scan_port)]
    plugin = fake_plugin(http)
    driver = lights.Twinkly(plugin)
    (key, light), = (await driver.poll(plugin, set(), {})).items()
    assert finder.got == [b"\x01discover"]
    assert key == "twinkly-98-f4-ab-38-00-01" and light["name"] == "Tree" and light["model"] == "TWS250STP" and light["address"] == "127.0.0.1", light
    assert light["color"] and not light["white"]
    assert list(light["effects"]) == ["movie", *(f"effect-{n}" for n in range(5))] and light["effects"]["effect-0"] == "lights.twinkly_effect 1"
    assert light["state"] == {"on": True, "level": 0.6, "effect": "", "look": "#ff0000"}, light["state"]
    assert string.logins == 1

    string.token = None
    string.mode = "effect"
    light = (await driver.poll(plugin, set(), {}))[key]
    assert string.logins == 2 and light["state"]["effect"] == "effect-2", (string.logins, light["state"])
    string.mode = "off"
    off = (await driver.poll(plugin, set(), {}))[key]
    assert off["state"]["on"] is False and off["state"]["effect"] == ""
    string.sets()

    def bright(value):
        return ("led/out/brightness", {"mode": "enabled", "type": "A", "value": value})

    def mode(name, **more):
        return ("led/mode", {"mode": name, **more})

    for target, change, posts in [(light, {"on": False}, [mode("off")]), (light, {"on": True}, [mode("effect")]),
                                  (light, {"level": 0.5}, [bright(50)]), (off, {"level": 0.5}, [bright(50), mode("effect")]),
                                  (light, {"color": [255, 128, 0]}, [("led/color", {"red": 255, "green": 128, "blue": 0}), mode("color")]),
                                  (light, {"kelvin": 3000}, [])]:
        await driver.send(target, **change)
        assert string.sets() == posts, change
    await driver.play(light, "movie")
    assert string.sets() == [mode("movie")]
    await driver.play(light, "effect-3")
    assert string.sets() == [("led/effects/current", {"effect_id": 3}), mode("effect", effect_id=3)]

    string.token = None
    await driver.send(light, on=False)
    assert string.logins == 3 and string.sets() == [mode("off")]

    string.hang = True
    assert await driver.poll(plugin, set(), {}) == {}
    finder.mute = True
    silent = lights.Twinkly(plugin)
    assert await silent.poll(plugin, {"127.0.0.1"}, {}) == {} and silent.seen == set()

    finder.transport.close()
    await runner.cleanup()


async def openrgb_away():
    """Without OpenRGB, only one look in a while pays for the wait."""
    own, asked, connect = lights.OpenRGB(), [], asyncio.open_connection

    async def closed(*address):
        asked.append(address)
        raise ConnectionRefusedError

    asyncio.open_connection = closed
    try:
        for _ in range(3):
            try:
                await own.poll(SimpleNamespace(config={}), set(), {})
                raise AssertionError("nothing answers there")
            except ConnectionError:
                pass
        assert len(asked) == 1
    finally:
        asyncio.open_connection = connect


async def main():
    await openrgb_away()
    async with aiohttp.ClientSession() as http:
        await tapo(http)
        kasa_on_color = await kasa(http)
        await yeelight(http)
        await twinkly(http)
        await kasa_on_color()


asyncio.run(main())
print("lights drivers: ok")

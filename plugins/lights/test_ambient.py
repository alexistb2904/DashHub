import asyncio
import importlib.util
import json
import os
import struct
import sys
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_follow import Bulbs, Host, Keyboard, fails, keep_polling, lights, started, until  # noqa: E402

ambient, correct, lepro = (sys.modules[f"lights_plugin.{name}"] for name in ("ambient", "correct", "lepro"))
if not importlib.util.find_spec("bleak"):
    # Not installed on a Mac, where the strip is a fake all the same.
    sys.modules["bleak"] = sys.modules["bleak.exc"] = SimpleNamespace(BleakError=OSError)
MAC = "02:00:00:12:34:56"
RED, GREEN, BLUE, BLACK = (255, 0, 0), (0, 255, 60), (0, 0, 255), (0, 0, 0)


class FakeStrip:
    """The strip's side of the Bluetooth link."""

    def __init__(self):
        self.values = {"d1": 1, "d2": 2, "d3": 1000, "d4": 0, "d5": "000003E803E8", "d50": lepro.scene([(10, 20, 30)] * 25), "d52": 400, "d53": 25}
        self.is_connected, self.links, self.sets, self.deaf, self.session = False, 0, [], False, None
        self.mute, self.slow, self.packets = 0, 0, 0
        self.ways = ["write-without-response", "write"]
        self.services = SimpleNamespace(get_characteristic=lambda _: SimpleNamespace(max_write_without_response_size=100, properties=self.ways))

    async def connect(self):
        assert not self.is_connected, "a strip only takes one connection"
        self.is_connected, self.session = True, None
        self.links += 1
        self.mute -= 1

    async def disconnect(self):
        self.is_connected = False

    async def start_notify(self, _, heard):
        self.heard = heard

    async def write_gatt_char(self, _, packet, response):
        if not self.is_connected:
            raise OSError("gone")
        if response is ("write-without-response" in self.ways):
            raise OSError("not supported")
        if not self.session:
            self.session = lepro.Session(MAC, 0, 0)
        assert packet[3] in (0x50, 0x51, 0x52, 0x53), "the strip ignores any other header"
        self.packets += 1
        message = self.session.feed(packet)
        if not message or self.deaf or self.mute >= 0:
            return
        opcode, payload = message
        if opcode == lepro.HELLO:
            hello = lepro.unlock(payload, self.session.start + lepro.KEY[3:], lepro.HELLO_IV)
            assert hello[:4] == bytes.fromhex("5a5aa5a5")
            self.session = lepro.Session(MAC, struct.unpack_from("<I", hello, 8)[0], 0)
            answers = self.session.packets(lepro.HELLO_ANSWER, b"hi", 60)
        elif opcode == lepro.GET:
            asked = json.loads(lepro.unlock(payload, self.session.key, lepro.IV).rstrip(b"\0"))
            answers = self.session.order(lepro.GET_ANSWER, {k: self.values[k] for k in asked}, 60)
        else:
            got = self.session.values(payload)
            self.sets.append(got)
            self.values.update(got)
            answers = self.session.packets(lepro.SET_ANSWER, b"ok", 60)
            if self.slow:
                asyncio.get_running_loop().call_later(self.slow, lambda: [self.heard(None, bytearray(a)) for a in answers])
                return
        for answer in answers:
            self.heard(None, bytearray(answer))

    @property
    def colors(self):
        return lepro.read_scene(self.values["d50"], 25)[0]


class Tape(Keyboard):
    async def restore(self, light, kept):
        await super().restore(light, kept)
        self.bulbs[light["address"]]["state"]["kept"] = kept


def words():
    assert lepro.scene([RED] * 3 + [BLUE] * 22) == "N01:P10002FF00000000FFF21000200030016U3V3000640000E1;"
    many = [(i, 0, 0) for i in range(25)]
    for effect in ("", *lepro.TAILS):
        assert lepro.read_scene(lepro.scene(many, effect, 50), 25) == (many, effect)
    assert lepro.read_scene("N02:whatever;", 25) == ([], "") == lepro.read_scene(None, 25)
    a, b = lepro.Session(MAC, 7, 0), lepro.Session(MAC, 7, 0)
    packets = a.order(lepro.SET, {"d50": lepro.scene(many)}, 50)
    assert len(packets) > 3 and [b.feed(p) for p in packets[:-1]] == [None] * (len(packets) - 1)
    assert b.values(b.feed(packets[-1])[1]) == {"d50": lepro.scene(many)}
    broken = bytearray(packets[0])
    broken[12] ^= 1
    assert b.feed(bytes(broken)) is None


MINE = {"id": "mine", "name": "Mine", "whites": [{"level": 255, "to": "#ffe6d2"}], "colors": [{"from": "#ff0000", "to": "#e60010"}, {"from": "#ffb478", "to": "#ffa05a"}]}


def corrected():
    strip = correct.Correction(correct.READY[0])
    assert strip((48, 48, 48)) == (48, 55, 70) and strip((30, 30, 30)) == BLACK
    assert strip((255, 255, 255), 0.25) == (204, 223, 255), "the light multiplies by its brightness after the correction"
    for color in (BLACK, (128, 128, 128), (255, 255, 255), (64, 48, 38), RED):
        assert strip(color) == color
    fix = correct.Correction(MINE)
    assert [fix(c) for c in ((255, 255, 255), RED, (255, 180, 120), (0, 0, 255))] == [(255, 230, 210), (230, 0, 16), (255, 160, 90), (0, 0, 255)]
    assert fix((128, 0, 0)) == (115, 0, 8)
    assert max(abs(a - b) for a, b in zip(fix((255, 1, 1)), (230, 0, 16))) <= 2, "a color next to a corrected one gets nearly all of its correction"
    odd = correct.Correction({"whites": "x", "colors": [None, {"from": 5, "to": "#000000"}, {"from": "#000000", "to": "#ffffff"}], "vivid": "nan", "curve": None})
    assert odd((12, 200, 7)) == (12, 200, 7)


def places():
    layout = [{"light": "strip", "side": "right", "first": 1, "last": 9, "flip": True}, {"light": "strip", "side": "top", "first": 21, "last": 10, "flip": True},
              {"light": "strip", "side": "left", "first": 22, "last": 99}, {"light": "strip", "side": "nowhere"}, {"light": "lamp", "side": "right"}, "junk"]
    parts = ambient.parts_of(layout, "strip", 25)
    assert [(p["first"], p["last"]) for p in parts] == [(1, 9), (10, 21), (22, 25)]
    at = ambient.spots(parts, 25)
    assert at[0][0] == 1 and at[0][1] > 0.9 and at[8][1] < 0.1 and at[9][0] > 0.9 and at[20][0] < 0.1 and at[21] == (0, 0.125) and at[24] == (0, 0.875)
    halves = ambient.test_picture(1)[0]
    seen = ambient.read(halves, at)
    assert seen[0] == RED and seen[24] == GREEN and seen[9][0] > 200 and seen[20][1] > 200
    assert ambient.read(halves, ambient.spots(ambient.parts_of(layout, "lamp", 1), 1)) == [RED]
    top = ambient.read(ambient.test_picture(7)[0], at)
    assert top[15][2] > 200 and top[0] == BLACK and top[24] == BLACK
    assert ambient.spots([], 3) == [None] * 3 and ambient.read(halves, [None]) == [BLACK]
    assert ambient.test_picture(sum(n for _, n in ambient.TEST)) is None
    for count in (1, 3, 4, 25, 300):
        assert None not in ambient.spots(ambient.around(count), count), count
    # A strip that stops half way up a side, and one LED of it alone.
    half = ambient.spots(ambient.parts_of([{"light": "strip", "side": "left", "first": 1, "last": 2, "from": 0, "to": 0.5}, {"light": "strip", "side": "top", "first": 3, "last": 3}], "strip", 3), 3)
    assert half == [(0, 0.125), (0, 0.375), (0.5, 0)]
    # A zone of its own: each LED takes its share of it, and more of its neighbors from far away.
    own = {"light": "s", "side": "left", "first": 1, "last": 2, "zone": [0, 0, 0.5, 1]}
    near, far = (ambient.spots(ambient.parts_of([{**own, "far": f}], "s", 2), 2) for f in (0, 1))
    assert near == [(0, 0, 0.5, 0.5), (0, 0.5, 0.5, 1)] and far == [(0, 0, 0.5, 1)] * 2
    assert ambient.read(halves, near) == [GREEN] * 2 and ambient.read(halves, ambient.spots(ambient.parts_of([{**own, "zone": [0.6, 0, 1, 1]}], "s", 2), 2)) == [RED] * 2
    assert ambient.spots(ambient.parts_of([{**own, "last": 1}], "s", 1), 1) == [(0, 0, 0.5, 1)]
    # A strip longer than the screen: the LEDs past an end take the color of that end.
    long = ambient.parts_of([{"light": "s", "side": "left", "first": 1, "last": 4, "from": -0.5, "to": 1.5}], "s", 4)
    assert ambient.spots(long, 4) == [(0, 0), (0, 0.25), (0, 0.75), (0, 1)]
    assert ambient.spots(ambient.parts_of([{**own, "last": 4, "zone": [0, -0.5, 0.5, 1.5]}], "s", 4), 4) == [(0, 0, 0.5, 0.05), (0, 0, 0.5, 0.5), (0, 0.5, 0.5, 1), (0, 0.95, 0.5, 1)]
    for zone in (None, "junk", [0, 1], [0.5, 0, 0.5, 1], [0, 0, "x", 1]):
        assert ambient.spots(ambient.parts_of([{**own, "zone": zone}], "s", 2), 2) == [(0, 0.25), (0, 0.75)], zone
    assert len(ambient.read(halves, ambient.spots(ambient.parts_of([{**own, "last": 300, "zone": [0, 0, 0.05, 0.05]}], "s", 300), 300))) == 300
    # With no place left to share the screen, the picture still comes, and it says so until a place frees up.
    def crowded(area):
        raise ambient.Full("full")

    kept = ambient.Shared, ambient.Shrunk, ambient.unlocked
    ambient.unlocked = lambda: True
    ambient.Shared, ambient.Shrunk = crowded, lambda: SimpleNamespace(grab=lambda area: "slow way")
    sight = ambient.Sight()
    assert sight._windows({}) == "slow way" and sight.full
    ambient.Shared, sight.retry = (lambda area: SimpleNamespace(area=area, grab=lambda: "fast way")), 0
    assert sight._windows({}) == "fast way" and not sight.full
    sight.shared, ambient.Shared, ambient.unlocked = None, crowded, lambda: False
    try:
        sight._windows({})
        raise AssertionError("a locked screen was read")
    except OSError as error:
        assert "can't be read" in str(error)
    ambient.Shared, ambient.Shrunk, ambient.unlocked = kept
    screen = {"left": 100, "top": 0, "width": 1000, "height": 500}
    assert ambient.inside(screen, {"left": 15, "bottom": "20", "right": 9999, "top": "x"}) == {"left": 115, "top": 0, "width": 535, "height": 480} and ambient.inside(screen, {}) == screen
    film = ambient.Image.new("RGB", (64, 36))
    film.paste((200, 0, 0), (0, 5, 64, 31))
    assert ambient.bars_of(film) == (0, 6) and ambient.bars_of(halves) == (0, 0) and ambient.bars_of(ambient.Image.new("RGB", (64, 36))) is None
    assert ambient.bars_of(ambient.test_picture(7)[0]) == (0, 0), "black below only is a picture, not a film"
    ambient.BARS_LAST, sight = 0.05, ambient.Sight()
    assert sight.film(film).getpixel((30, 0)) == (0, 0, 0)
    time.sleep(0.15)
    assert sight.film(film).getpixel((30, 0)) == (200, 0, 0) == sight.film(ambient.Image.new("RGB", (64, 36), (200, 0, 0))).getpixel((30, 0)) and sight.bars == (0, 0)
    assert ambient.glide([(0, 0, 0)], [(100, 0, 1)], 0.5) == [(50, 0, 1)]
    assert [ambient.lift(c, 40) for c in (BLACK, (20, 10, 0), (90, 1, 1))] == [(40, 40, 40), (40, 20, 0), (90, 1, 1)] and ambient.lift((2, 0, 0), 0) == (2, 0, 0)
    faded = [(255, 255, 255)]
    for _ in range(300):
        faded = ambient.glide(faded, [BLACK], 0.04)
    assert faded == [BLACK]


async def driver():
    strip = FakeStrip()
    lepro.supported, lepro.connection = lambda: True, lambda _: strip

    async def search(seconds, address=None):
        return {MAC: MAC}

    lepro.search = search
    lepro.IDLE = 0.3
    host = Host()
    plugin = lights.Lights(host, Path(lights.__file__).parent)
    plugin.config.update(brands=["lepro"], lepro_keep=False)
    plugin.publish = lambda state: host.set_state("lights", state)
    plugin.refresh = lambda: None
    await plugin.start()
    polling = asyncio.create_task(keep_polling(plugin))
    key = "lepro-020000123456"
    await until(lambda: key in plugin.lights)
    light = plugin.lights[key]
    assert light["state"]["on"] and light["state"]["level"] == 0.4 and light["state"]["look"] == "#0a141e" and len(light["places"]) == 25
    await until(lambda: not strip.is_connected)
    before = dict(strip.values)

    await plugin.color(key, "#ff0000")
    assert strip.values["d2"] == 1 and strip.values["d5"] == "000003E80190" and strip.values["d1"] == 1 and strip.is_connected
    await plugin.color(key, "#800000")
    assert strip.values["d2"] == 2 and set(strip.colors) == {(128, 0, 0)} and strip.values["d52"] == 400
    await plugin.white(key, 4600)
    assert strip.values["d2"] == 0 and strip.values["d4"] == 500 and strip.values["d3"] == 400
    await plugin.set_brightness(key, 80)
    assert strip.values["d3"] == 800
    await plugin.effect(key, "lepro:move")
    assert lepro.read_scene(strip.values["d50"], 25)[1] == "move" and len(set(strip.colors)) > 2
    await plugin.paint(key, "", "#ff0000", "#0000ff")
    assert strip.colors[0][0] > 240 and strip.colors[24][2] > 240
    await plugin.light(key, "off")
    assert strip.values["d1"] == 0
    await until(lambda: not strip.is_connected and not plugin.drivers["lepro"].leaving, 5)

    # The link dies without a word: the order goes through on a new one.
    await plugin.light(key, "on")
    links = strip.links
    strip.is_connected = False
    await plugin.light(key, "off")
    assert strip.values["d1"] == 0 and strip.links == links + 1

    # A strip that lags behind skips pictures instead of piling them up.
    await plugin.light(key, "on")
    await until(lambda: plugin.lights[key]["state"]["on"])
    strip.deaf = True
    target = {**plugin.lights[key], "soft": True}
    taken = [await plugin.drivers["lepro"].paint(target, [(i, 0, 0)] * 25) for i in range(8)]
    assert taken.count(True) == lepro.WAITING and taken[-1] is False
    strip.deaf = False
    plugin.drivers["lepro"].strips[MAC].unanswered = 0
    await plugin.drivers["lepro"].restore(target, {k: before[k] for k in lepro.KEPT})
    assert {k: strip.values[k] for k in lepro.KEPT} == {k: before[k] for k in lepro.KEPT}
    # Nobody hears it any more: DashHub says what to do, then finds it again by itself.
    assert not plugin.lepro_lost() and not plugin.status()
    heard, own = {}, plugin.drivers["lepro"]
    await until(lambda: not strip.is_connected and not own.pending(), 5)
    own.raw.clear()
    plugin.lights.clear()
    own.strips.clear()

    async def nothing(seconds, address=None):
        return heard

    lepro.search, lepro.READ_EVERY = nothing, 0.1
    plugin.config["screen_layout"] = {"parts": [{"light": key, "side": "top"}]}
    await until(lambda: plugin.lepro_lost() == ["Lepro 3456"])
    assert "Bluetooth" in plugin.status() and "Lepro 3456" in plugin.status()
    heard[MAC] = MAC
    await until(lambda: key in plugin.lights and not plugin.lepro_lost())
    polling.cancel()
    await plugin.stop()
    assert not strip.is_connected
    await kept(strip, key, search)
    await models(key, search)
    lepro.supported = lambda: False


async def models(key, search):
    """Each model only offers what it has."""
    def heard(pid):
        return SimpleNamespace(manufacturer_data={lepro.COMPANY: bytes((0xA0, 2, 1)) + bytes(6) + pid.to_bytes(4, "big")})

    assert lepro.product(heard(55)) == 55 and lepro.product(SimpleNamespace(manufacturer_data={lepro.COMPANY: b"\xa0\x02"})) == 0
    listed = [pid for table in (lepro.MODELS, lepro.BULBS) for pids in table.values() for pid in pids]
    assert len(listed) == len(set(listed)) and not lepro.OTHERS & set(listed)
    lepro.search = search
    for pid in (55, 53, 60):
        strip, lepro.PRODUCTS[MAC] = FakeStrip(), pid
        lepro.connection = lambda _, strip=strip: strip
        strip.values["d53"] = 15
        if pid != 55:
            strip.ways = ["write"]
        plugin = lights.Lights(Host(), Path(lights.__file__).parent)
        plugin.config["brands"] = ["lepro"]
        plugin.publish, plugin.refresh = lambda state: None, lambda: None
        await plugin.start()
        polling = asyncio.create_task(keep_polling(plugin))
        await until(lambda plugin=plugin: key in plugin.lights and plugin.lights[key]["state"])
        light, whites = plugin.lights[key], plugin._state()["whites"][key]
        if pid == 55:
            assert whites == "warm" and light["model"].startswith("ZB1 15 ") and len(light["places"]) == 15 and light["effects"]
            await plugin.white(key, 6500)
            assert (strip.values["d2"], strip.values["d4"]) == (lepro.WHITE, 0)
            await plugin._ambience(light, {"look": "#dfe8ff", "kelvin": 6000, "level": 1})
            assert strip.values["d2"] != lepro.WHITE, "a cold white is shown as a color"
        else:
            assert whites is (pid == 53) and light["model"] == ("B1" if pid == 53 else "F1") and not light["effects"] and "places" not in light
            await plugin.color(key, "#800000")
            await plugin.drivers["lepro"].paint(light, [BLUE], 0.5)
            await until(lambda strip=strip, own=plugin.drivers["lepro"]: strip.values["d5"] == own.raw[MAC]["d5"] == "00F003E801F4")
            await plugin.set_brightness(key, 30)
            assert strip.values["d5"] == "000003E8012C", "the color asked for stays, dimmed"
            assert not any({"d50", "d52"} & got.keys() for got in strip.sets)
        polling.cancel()
        await plugin.stop()
    lepro.PRODUCTS.clear()


async def kept(strip, key, search):
    """A strip that DashHub knows is connected to from the start, and stays so."""
    lepro.search, lepro.READ_EVERY, lepro.RETRY = search, 60, 0.1
    plugin = lights.Lights(Host(), Path(lights.__file__).parent)
    await plugin.storage.set("strips", [MAC])
    plugin.config["brands"] = ["lepro"]
    plugin.publish, plugin.refresh = lambda state: None, lambda: None
    links, own = strip.links, None
    await plugin.start()
    own = plugin.drivers["lepro"]
    await until(lambda: MAC in own.raw and not own.pending())
    await plugin.poll()
    await plugin.light(key, "off")
    await asyncio.sleep(lepro.IDLE * 2)
    await plugin.light(key, "on")
    assert strip.is_connected and strip.links == links + 1 and strip.values["d1"] == 1, "a press never waits for a new connection"

    # Something else takes it: a press says why, and DashHub is back on it as soon as it is free.
    async def nothing(seconds, address=None):
        return {}

    lepro.search, strip.is_connected = nothing, False
    own.read_at.clear()
    polling = asyncio.create_task(keep_polling(plugin))
    await until(lambda: plugin.lights[key]["state"] is None)
    try:
        await plugin.light(key, "on")
        raise AssertionError("a lost strip took an order")
    except ConnectionError as e:
        assert "Home Assistant" in str(e)
    lepro.search = search
    await until(lambda: plugin.lights[key]["state"] and strip.is_connected)

    # Left to another device, and taken back only when asked.
    await plugin.strip("toggle")
    assert not strip.is_connected and plugin.lights[key]["state"] is None and not plugin._state()["strip"] and not plugin.lepro_lost()
    links = strip.links
    await asyncio.sleep(0.4)
    try:
        await plugin.light(key, "on")
        raise AssertionError("an order went to a strip left to another device")
    except ConnectionError:
        pass
    assert strip.links == links and await plugin.storage.get("released") is True
    await plugin.strip("on")
    await until(lambda: plugin.lights[key]["state"] and strip.is_connected)
    polling.cancel()
    await plugin.stop()
    assert not strip.is_connected


async def radio():
    """What a weak signal or Linux does to the link."""
    async def search(seconds, address=None):
        return {MAC: MAC}

    kept = lepro.search, lepro.connection, lepro.ANSWER
    fake = FakeStrip()
    lepro.search, lepro.connection, lepro.ANSWER = search, lambda _: fake, 0.1
    picture = {"d50": lepro.scene([(i, 0, 0) for i in range(25)])}

    # A connection that stays silent is tried once more, and only once.
    fake.mute, strip = 1, lepro.Strip(MAC)
    await strip.write({"d1": 0})
    assert fake.values["d1"] == 0 and fake.links == 2
    await strip.close()
    fake.mute = 9
    try:
        await strip.write({"d1": 1})
        raise AssertionError("did not fail")
    except TimeoutError:
        pass
    assert fake.links == 4 and not fake.is_connected
    fake.mute = 0

    # A late answer does not cost the connection.
    fake.slow = 0.3
    await strip.write({"d1": 1})
    assert fake.links == 5 and fake.is_connected and len(fake.sets) == 2
    fake.slow = 0
    await strip.close()

    # Linux says 20 until it is asked for the real size.
    class Backend:
        mtu_size = 23

        async def _acquire_mtu(self):
            self.mtu_size = 517

    fake.services = SimpleNamespace(get_characteristic=lambda _: SimpleNamespace(max_write_without_response_size=20, properties=["write-without-response"]))
    fake._backend = Backend()
    await strip.read()
    before = fake.packets
    await strip.write(picture)
    assert strip.size == 490 and fake.packets == before + 1
    await strip.close()
    del fake._backend
    await strip.read()
    assert strip.size == 10
    fake.services = SimpleNamespace(get_characteristic=lambda _: SimpleNamespace(max_write_without_response_size=244, properties=["write-without-response"]))
    assert strip.size == 234, "the size can grow after the connection"
    await strip.close()
    lepro.search, lepro.connection, lepro.ANSWER = kept


async def told():
    """Colors are corrected once, whatever the light says of them."""
    class Tinted(Bulbs):
        # As many brands do, it only says its hue and saturation.
        async def poll(self, *_):
            found = await super().poll()
            for one in found.values():
                color = lights.effects.parse(one["state"]["look"])
                one["state"]["look"] = lights.tint(c * 255 / max(1, *color) for c in color)
            return found

    lamps, strip = Tinted(lamp={}), Tape(strip={"places": [0.25, 0.75], "live": True, "state": {"on": True, "level": 0.25, "look": "#ffffff"}})
    strip.clean = True
    plugin = await started(Host(), {"wiz": lamps, "lepro": strip})
    plugin.config["correction"] = {"profiles": [{**MINE, "least": 40}], "lights": {"lamp": "mine"}}
    polling = asyncio.create_task(keep_polling(plugin))
    await plugin.color("lamp", "#ff0000")
    for _ in range(3):
        await until(lambda: plugin.lights["lamp"]["state"]["look"] == "#ff0000")
        await plugin.flash("lamp", "#0000ff", 1)
        await until(lambda: not plugin.alerts)
        assert max(abs(a - b) for a, b in zip(lamps.got[-1][1]["color"], (255, 0, 18))) <= 1, lamps.got[-1]
    plugin.lights["lamp"]["state"]["level"] = 0.1
    await plugin.color("lamp", "#ffffff")
    assert min(lamps.got[-1][1]["color"]) > 100, "a color never turns a lamp off"

    # The correction follows the brightness, and a light gray stays in the mode it was corrected for.
    painted = lambda: [d["paint"] for _, d in strip.got if "paint" in d]
    await plugin.paint("strip", color="#ffffff")
    assert painted()[-1] == [(204, 223, 255)] * 2
    await plugin.set_brightness("strip", 100)
    assert painted()[-1] == [(255, 255, 255)] * 2 and strip.got[-1][1]["level"] == 1
    await plugin.set_brightness("strip", 20)
    await until(lambda: plugin.lights["strip"]["state"]["level"] == 0.2)
    await plugin.color("strip", "#dcdcdc")
    assert max(strip.got[-1][1]["color"]) == 254
    await plugin.color("strip", "#ffffff")
    assert strip.got[-1][1]["color"] == [255, 255, 255]
    polling.cancel()
    await plugin.stop()


async def screen():
    strip = Tape(strip={"places": [(i + 0.5) / 25 for i in range(25)], "live": True, "state": {"on": True, "level": 0.6, "look": "#ffffff", "kept": [(9, 9, 9)] * 25}})
    lamps = Bulbs(lamp={}, hall={}, dark={"state": {"on": False, "level": 1, "look": "#ffffff"}})
    host = Host()
    plugin = await started(host, {"wiz": lamps, "openrgb": strip})
    look = {"picture": ambient.test_picture(1)[0], "fails": False, "asked": []}

    async def sees(monitor, margins):
        look["asked"].append((monitor, margins))
        if look["fails"]:
            raise OSError("locked")
        return look["picture"]

    plugin.sight.look = sees
    plugin.config.update(screen_rate=25, screen_smooth=0, screen_monitor="2", screen_layout={"margins": {"top": 15}, "parts": [
        {"light": "strip", "side": "right", "first": 1, "last": 9, "flip": True}, {"light": "strip", "side": "top", "first": 10, "last": 21, "flip": True},
        {"light": "strip", "side": "left", "first": 22, "last": 25}, {"light": "lamp", "side": "right"}]})
    polling = asyncio.create_task(keep_polling(plugin))
    painted = lambda: [d["paint"] for _, d in strip.got if "paint" in d]
    last = lambda key: [d for k, d in strip.got if k == key][-2:]

    # A group means the lights placed around the screen, and only those.
    await plugin.follow("all", "screen")
    await until(lambda: painted() and any(d.get("color") == list(RED) for a, d in lamps.got if a == "lamp"))
    assert painted()[-1][0] == RED and painted()[-1][24] == GREEN and look["asked"][-1] == (2, {"top": 15})
    assert not any(a in ("hall", "dark") for a, _ in lamps.got)
    assert host.state["lights"]["following"]["strip"] == {"screen": True} and host.state["lights"]["following"]["hall"] == {}

    # A still picture is not sent again and again, a new one is, and never faster than asked.
    await asyncio.sleep(0.2)
    sent = len(painted())
    await asyncio.sleep(0.3)
    assert len(painted()) == sent
    plugin.config["screen_rate"] = 5
    await asyncio.sleep(0.3)
    sent = len(painted())
    for i in range(20):
        look["picture"] = ambient.Image.new("RGB", (64, 36), (i * 12, 0, 0))
        await asyncio.sleep(0.05)
    assert 3 <= len(painted()) - sent <= 7, len(painted()) - sent
    plugin.config["screen_rate"] = 25

    # With a minimum, a black picture leaves a faint light.
    plugin.config["screen_least"] = 0.2
    look["picture"] = ambient.Image.new("RGB", (64, 36))
    await until(lambda: painted()[-1] == [(51, 51, 51)] * 25)
    plugin.config["screen_least"] = 0

    # The brightness set by hand stays, a dark picture dims the lamp.
    await plugin.set_brightness("strip", 30)
    look["picture"] = ambient.test_picture(1)[0]
    await until(lambda: strip.got[-1][1].get("level") == 0.3)
    look["picture"] = ambient.Image.new("RGB", (64, 36))
    await until(lambda: painted()[-1] == [BLACK] * 25)
    await until(lambda: lamps.bulbs["lamp"]["state"]["level"] <= 0.01)
    assert lamps.bulbs["lamp"]["state"]["on"]

    # Only an admin sees the picture.
    async def ask(role):
        return await plugin.screen_route(SimpleNamespace(get={"role": role}.get))
    assert (await ask("control")).status == 403
    view = json.loads((await ask("admin")).body)
    assert view["on"] and view["following"] and len(view["pixels"]) == 64 * 36 * 6 and len(view["lights"]["strip"]["colors"]) == 25 and view["lights"]["strip"]["sent"] > 3

    # A screen that can't be read says so and comes back by itself.
    look["fails"] = True
    await until(lambda: plugin.film_error)
    look["fails"] = False
    await until(lambda: not plugin.film_error)

    # Stopped, each light gets its own look back.
    strip.got.clear()
    await plugin.follow("all", "off")
    await until(lambda: not plugin.held and not plugin.film)
    # The strip had been set to 30% by hand, the lamp gets back the brightness a dark picture took from it.
    assert last("strip") == [{"restore": [(9, 9, 9)] * 25}, {"level": 0.3}] and lamps.bulbs["lamp"]["state"]["look"] == "#ffffff"
    assert lamps.bulbs["lamp"]["state"]["level"] == 0.5

    # Given a color by hand in a dark scene, a lamp is not left in the dark.
    await asyncio.sleep(0.3)
    look["picture"] = ambient.Image.new("RGB", (64, 36))
    await plugin.follow("all", "screen")
    await until(lambda: lamps.bulbs["lamp"]["state"]["level"] <= 0.01)
    await plugin.color("lamp", "#ff0000")
    assert lamps.bulbs["lamp"]["state"]["level"] == 0.5 and lamps.bulbs["lamp"]["state"]["look"] == "#ff0000"
    await plugin.follow("all", "off")
    await until(lambda: not plugin.held and not plugin.film)
    look["picture"] = ambient.test_picture(1)[0]

    # The test needs no screen, then puts everything back too.
    look["fails"], ambient.TEST = True, (("sides", 0.4), ("top", 0.3))
    await asyncio.sleep(0.3)
    strip.got.clear()
    await plugin.screen_test()
    await until(lambda: painted() and painted()[-1][0] == RED)
    await until(lambda: painted()[-1][15][2] > 200)
    await until(lambda: plugin.testing is None and not plugin.held)
    assert last("strip")[0] == {"restore": [(9, 9, 9)] * 25}
    await fails(plugin.follow("all", "screen"), "screen")
    look["fails"] = False
    await asyncio.sleep(0.3)

    # While someone paints the strip in the editor, it shows those colors, then its own look comes back.
    ambient.DRAFT = 0.5
    strip.got.clear()
    await plugin.screen_paint("strip", ["#ff0000", "junk", "#0000ff"])
    await until(painted)
    await plugin.screen_paint("strip", ["#0000ff"] * 40)
    await until(lambda: painted()[-1] == [BLUE] * 25)
    assert painted()[0] == [RED, BLACK, BLUE] + [BLACK] * 22
    await until(lambda: not plugin.held and not plugin.drafts)
    assert last("strip")[0] == {"restore": [(9, 9, 9)] * 25}

    # A profile corrects what is painted and sent, the light still says the color it was asked for.
    plugin.config["correction"] = {"profiles": [MINE, "junk"], "lights": {"strip": "mine", "lamp": "mine"}}
    strip.got.clear()
    lamps.got.clear()
    await plugin.screen_paint("strip", ["#ff0000", "#ffffff"])
    await until(painted)
    assert painted()[0][:3] == [(230, 0, 16), (255, 230, 210), BLACK]
    await plugin.color("lamp", "#ff0000")
    assert lamps.got[-1][1]["color"] == [230, 0, 16]
    await until(lambda: plugin.lights["lamp"]["state"]["look"] == "#ff0000")
    await until(lambda: not plugin.held)

    # While a profile is being made, the light shows exactly the color sent, at full power.
    strip.got.clear()
    await plugin.try_color("strip", "#ff0000")
    await until(painted)
    assert painted()[-1] == [RED] * 25 and strip.got[-1][1]["level"] == 1
    await plugin.try_color("strip", "#ff0000", MINE)
    await until(lambda: painted()[-1] == [(230, 0, 16)] * 25)
    await plugin.try_color("strip")
    await until(lambda: not plugin.held)
    assert {"restore": [(9, 9, 9)] * 25} in last("strip")
    listed = json.loads((await plugin.corrections_route(None)).body)
    assert listed["ready"] == correct.READY and {"value": "strip", "label": "strip", "leds": 25, "own": "", "on": True} in listed["lights"]
    plugin.config["correction"] = {}

    # Following takes over from the brush at once.
    ambient.DRAFT = 60
    await plugin.screen_paint("strip", ["#ff0000"])
    await plugin.follow("all", "screen")
    assert not plugin.drafts and plugin.ambient_view()["following"]
    await plugin.follow("all", "off")
    await until(lambda: not plugin.film and not plugin.sight.display)
    # The button: lit as soon as one light follows, and stopping leaves what follows something else alone.
    ambient.DRAFT = 0.5
    lit = lambda light: plugin._state()["following"][light].get("screen", False)
    await plugin.screen_follow("strip")
    assert lit("strip") and lit("all")
    await plugin.screen_follow("all")
    assert not lit("strip") and not lit("all") and not plugin.rules
    await plugin.screen_follow("all", "on")
    await plugin.screen_follow("all", "on")
    await plugin.screen_follow("strip")
    assert not lit("strip") and plugin.rules["all"]["source"] == "screen"
    await plugin.screen_follow("all", "off")
    plugin.rules["all"] = {"source": "cover"}
    await plugin.screen_follow("all", "off")
    assert plugin.rules.pop("all") == {"source": "cover"} and not plugin.rules
    await until(lambda: not plugin.film)

    # A light that doesn't answer holds back neither the others nor the orders.
    stuck = asyncio.Event()

    async def silent(light, kept):
        await stuck.wait()

    answers, strip.restore = strip.restore, silent
    strip.got.clear()
    await plugin.follow("strip", "screen")
    await until(painted)
    await plugin.follow("strip", "off")
    await until(lambda: not plugin.busy["strip"].done())
    began = time.monotonic()
    await plugin._tick()
    assert time.monotonic() - began < 0.5 and "strip" in plugin.held
    stuck.set()
    strip.restore = answers
    await until(lambda: not plugin.held)

    # Turned off with the brush still on it, a light has its own look when it comes back.
    await plugin.screen_paint("strip", ["#ff0000"])
    await plugin.light("strip", "off")
    await until(lambda: not plugin.drafts and not plugin.film)
    strip.got.clear()
    await plugin.light("strip", "on")
    await until(lambda: not plugin.held and not plugin.follower)
    assert {"restore": [(9, 9, 9)] * 25} in last("strip")

    lamps.bulbs["lamp"]["state"]["on"] = strip.bulbs["strip"]["state"]["on"] = False
    await until(lambda: not plugin.lights["strip"]["state"]["on"])
    # Asked for the preview, the test or the screen, lights that are off come on. One turned off since stays off.
    shines = lambda light: strip.bulbs["strip"]["state"]["on"] if light == "strip" else lamps.bulbs["lamp"]["state"]["on"]
    await plugin.screen_paint("strip", ["#ff0000"])
    assert shines("strip") and not shines("lamp")
    await until(lambda: "strip" in plugin.filming)
    await plugin.light("strip", "off")
    await plugin.screen_paint("strip", ["#ff0000"])
    assert not shines("strip")
    await until(lambda: not plugin.drafts and not plugin.lights["strip"]["state"]["on"])
    await plugin.screen_test()
    assert shines("strip")
    await plugin.screen_test(False)
    await plugin.light("strip", "off")
    await until(lambda: not plugin.lights["strip"]["state"]["on"])
    await plugin.screen_follow("strip", "on")
    assert shines("strip")
    await plugin.screen_follow("strip", "off")
    plugin.config["screen_layout"] = {"parts": [{"light": "gone", "side": "left"}]}
    await fails(plugin.follow("all", "screen"), "place")
    polling.cancel()
    await plugin.stop()


async def main():
    words()
    corrected()
    places()
    await driver()
    await radio()
    await told()
    await screen()
    print("lights ambient: ok")


if __name__ == "__main__":
    asyncio.run(main())

import asyncio
import colorsys
import contextlib
import json
import math
import re
import secrets
import struct
import sys
import threading
import time

from . import effects

SERVICE = "0000a501-0000-1000-8000-00805f9b34fb"
WRITE = "1e2aa502-7292-4263-a8f1-be907f039a1f"
NOTIFY = "1e2aa503-7292-4263-a8f1-be907f039a1f"
COMPANY = 0x504C
HELLO, HELLO_ANSWER, SET, SET_ANSWER, GET, GET_ANSWER = 0x1000, 0x1001, 0x1100, 0x1101, 0x1102, 0x1103
HELLO_IV = bytes.fromhex("2c7eefe2947e635de09c73bd32edf3e3")
IV = bytes.fromhex("50e23b111cc0ae8731f5f3e773abc476")
KEY = bytes.fromhex("34aeb43522130ecff4d2525e6c290bf9")
KINDS = {0x50: "one", 0x54: "one", 0x51: "first", 0xD1: "first", 0x52: "middle", 0xD2: "middle", 0x53: "last"}
MODELS = {
    "S1": (46, 73, 74, 75), "S1-5": (45,), "S2": (101, 102, 103), "N1": (42, 44, 72), "SW1": (104, 105, 106, 107, 108), "OE1": (88,), "PG1": (63, 109, 110),
    "E1": (68, 69, 70, 115, 116), "EE1": (96, 97, 98, 99, 100, 117, 118), "ZB1": (55,), "WL1": (50,), "STV1": (47, 111, 112),
}
# These take one color at a time: no scenes, no LEDs of their own.
BULBS = {
    "O1": (59,), "TB1": (58, 87), "TB2": (57,), "T1": (41, 64, 94), "B1": (34, 35, 49, 52, 53, 54, 65), "B2": (84, 85), "B3": (92, 93, 119), "BC1": (38, 56, 67),
    "BG1": (37, 39), "BP1": (43, 48), "BR1": (36, 66, 90), "BR2": (91,), "R2": (40, 51, 61, 62), "F1": (60, 89), "F2": (120, 121, 122), "SE1": (76,), "ZC1": (71,),
}
NAMES = {pid: name for table in (MODELS, BULBS) for name, pids in table.items() for pid in pids}
# Up to 33 only Wi-Fi, then plugs and cameras.
OTHERS = {*range(1, 34), 77, 78, 79, 82, 83, 86, 95, 113, 114, 123}
STRINGS = {"ZB1", "E1", "EE1", "PG1"}
# They all answer with a temperature, whatever their LEDs can do, so only the model tells.
WHITES = {"ZB1": "warm"} | dict.fromkeys(("TB1", "TB2", "F1", "F2", "SE1", "ZC1"), False)
STATE = ("d1", "d2", "d3", "d4", "d5", "d50", "d52", "d53")
KEPT = ("d3", "d4", "d5", "d50", "d52", "d2")
WHITE, SINGLE, SCENE = 0, 1, 2
WARM, COLD = 2700, 6500
STILL = "000640000E1"
TAILS = {"breathe": "000640000E4{0}0000{0}1664", "gradient": "100640000E3{0}C2O6{0}", "move": "00164{0}E1", "back": "00264{0}E1", "circle": "100640000E1C2O6{0}"}
ANSWER = 3
# On a weak signal an answer can take seconds, and the order still arrives. Connecting again would take longer.
LATE = 8
WAITING = 4
SMALLEST, LARGEST = 20, 500
LISTEN = 5
SEARCH_EVERY = 600
# A strip takes one connection and vanishes for every other app meanwhile. Unless it is kept, it is given back when nobody uses it.
IDLE = 60
READ_EVERY = 60
# Connecting takes seconds, so a strip that was lost is listened for almost without a pause, then once a minute.
RETRY, RETRIES = 3, 20


def supported():
    # shortcut: no Mac, whose app closes when it uses Bluetooth without NSBluetoothAlwaysUsageDescription. Add that text, then test there.
    return sys.platform != "darwin"


def _crc_of(byte):
    for _ in range(8):
        byte = byte >> 1 ^ 0xA001 if byte & 1 else byte >> 1
    return byte


CRC = [_crc_of(byte) for byte in range(256)]


def crc16(data):
    crc = 0
    for byte in data:
        crc = crc >> 8 ^ CRC[(crc ^ byte) & 0xFF]
    return crc


def _aes(key, iv):
    # Loaded for the first strip: few people have one.
    from cryptography.hazmat.primitives import padding
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

    return padding.PKCS7(128), Cipher(algorithms.AES(key), modes.CBC(iv))


def lock(data, key, iv):
    pad, cipher = _aes(key, iv)
    pad, cipher = pad.padder(), cipher.encryptor()
    return cipher.update(pad.update(data) + pad.finalize()) + cipher.finalize()


def unlock(data, key, iv):
    pad, cipher = _aes(key, iv)
    pad, cipher = pad.unpadder(), cipher.decryptor()
    return pad.update(cipher.update(data) + cipher.finalize()) + pad.finalize()


class Session:
    def __init__(self, mac, number, now):
        self.start, self.number, self.now = bytes(int(x, 16) for x in mac.split(":")[3:]), number, now
        self.key = self.start + struct.pack("<I", number) + KEY[7:]
        self.seq, self.parts, self.expected = 0, None, 0

    def packets(self, opcode, payload, size):
        chunks = [payload[i:i + size] for i in range(0, len(payload), size)]
        out = []
        for i, chunk in enumerate(chunks):
            kind = 0x50 if len(chunks) == 1 else 0x51 if not i else 0x53 if i == len(chunks) - 1 else 0x52
            body = struct.pack(">BBHHH", 0x5A, kind, self.seq & 0xFFFF, len(payload) if kind == 0x51 else 0 if kind == 0x52 else opcode, len(chunk)) + chunk
            out.append(struct.pack(">H", crc16(body)) + body)
            self.seq += 1
        return out

    def hello(self, size):
        return self.packets(HELLO, lock(bytes.fromhex("5a5aa5a5") + struct.pack("<III", 0, self.number, self.now), self.start + KEY[3:], HELLO_IV), size)

    def order(self, opcode, value, size):
        return self.packets(opcode, lock(json.dumps(value, separators=(",", ":")).encode() + b"\0", self.key, IV), size)

    def feed(self, raw):
        if len(raw) < 10 or raw[2] != 0x5A or raw[3] not in KINDS or struct.unpack_from(">H", raw)[0] != crc16(raw[2:]):
            return None
        field, length = struct.unpack_from(">HH", raw, 6)
        kind, payload = KINDS[raw[3]], raw[10:10 + length]
        if kind == "one":
            self.parts = None
            return field, payload
        if kind == "first":
            self.parts, self.expected = payload, field
            return None
        if self.parts is None:
            return None
        self.parts += payload
        if kind == "middle":
            return None
        whole, self.parts = self.parts, None
        return (field, whole) if len(whole) == self.expected else None

    def values(self, payload):
        found = json.loads(unlock(payload, self.key, IV).rstrip(b"\0"))
        return found if isinstance(found, dict) else {}


def pace(speed):
    return f"{max(0, round(597.75 - 117.41 * math.log(max(1, min(100, speed)) + 1))):04X}"


def scene(colors, effect="", speed=50):
    runs = []
    for color in colors:
        if runs and runs[-1][0] == color:
            runs[-1][1] += 1
        else:
            runs.append([color, 1])
    count = f"{len(runs):04X}"
    return (f"N01:P1{count}" + "".join("{:02X}{:02X}{:02X}".format(*c) for c, _ in runs) + f"F21{count}" + "".join(f"{n:04X}" for _, n in runs)
            + "U3V3" + (TAILS[effect].format(pace(speed)) if effect else STILL) + ";")


def read_scene(text, count):
    """The colors and the effect of a scene. None of them for one only the Lepro app knows how to describe."""
    found = re.fullmatch(r"N01:P1([0-9A-F]{4})((?:[0-9A-F]{6})+)F21\1((?:[0-9A-F]{4})+)U3V3(\w+);", str(text or ""))
    if not found or int(found[1], 16) != len(found[2]) // 6 or len(found[2]) // 6 != len(found[3]) // 4:
        return [], ""
    out = []
    for i in range(len(found[2]) // 6):
        out += [tuple(bytes.fromhex(found[2][i * 6:i * 6 + 6]))] * min(int(found[3][i * 4:i * 4 + 4], 16), count - len(out))
    effect = next((k for k, v in TAILS.items() if re.fullmatch(v.format(r"[0-9A-F]{4}"), found[4])), "")
    return out + [out[-1]] * (count - len(out)) if out else [], effect


class Radio:
    """Bluetooth in a thread of its own: Windows never answers in one that a window library has set up."""

    def __init__(self):
        self.loop = None

    async def run(self, work):
        if not self.loop:
            self.loop = asyncio.new_event_loop()
            threading.Thread(target=self.loop.run_forever, name="lights-bluetooth", daemon=True).start()
        return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(self._safe(work), self.loop))

    @staticmethod
    async def _safe(work):
        from bleak.exc import BleakError

        try:
            return await work
        except (BleakError, EOFError) as e:
            raise ConnectionError(str(e) or type(e).__name__) from e

    def close(self):
        if self.loop:
            self.loop.call_soon_threadsafe(self.loop.stop)
            self.loop = None


def product(heard):
    data = heard.manufacturer_data.get(COMPANY, b"")
    return int.from_bytes(data[9:13], "big") if len(data) >= 13 and data[1] > 1 else 0


async def search(seconds, address=None):
    """The strips nearby, by address. With one asked for, stops as soon as it is heard."""
    from bleak import BleakScanner

    def ours(device, heard):
        if SERVICE not in heard.service_uuids or COMPANY not in heard.manufacturer_data or address not in (None, device.address):
            return False
        PRODUCTS[device.address] = product(heard)
        return PRODUCTS[device.address] not in OTHERS

    # Listening only: asking every device around for its name would disturb a headset. Linux needs a filter to do so.
    how = {"scanning_mode": "passive"} if sys.platform == "win32" else {}
    if address:
        found = await BleakScanner.find_device_by_filter(ours, timeout=seconds, **how)
        return {address: found} if found else {}
    seen = await BleakScanner.discover(timeout=seconds, return_adv=True, **how)
    return {device.address: device for device, heard in seen.values() if ours(device, heard)}


PRODUCTS = {}


def connection(device):
    from bleak import BleakClient

    return BleakClient(device, timeout=15)


class Strip:
    """One connection to one strip. Everything here runs in the thread of the radio."""

    def __init__(self, address):
        self.address, self.link, self.session, self.count = address, None, None, 25
        self.lock, self.room = asyncio.Lock(), 0
        self.unanswered, self.heard, self.answers = 0, 0.0, None

    @property
    def model(self):
        return NAMES.get(PRODUCTS.get(self.address), "")

    @property
    def plain(self):
        pid = PRODUCTS.get(self.address)
        return bool(pid) and self.model not in MODELS

    @property
    def size(self):
        # Read again for each order: it can grow after the connection.
        return min(LARGEST, max(SMALLEST, self.room, self.link.services.get_characteristic(WRITE).max_write_without_response_size)) - 10

    async def _measure(self, link):
        # On Linux, bleak can keep the size from before the negotiation, which cuts a scene into dozens of packets. This is the way its documentation gives.
        backend, self.room = getattr(link, "_backend", None), 0
        if self.size <= SMALLEST - 10 and hasattr(backend, "_acquire_mtu"):
            with contextlib.suppress(Exception):
                await backend._acquire_mtu()
                self.room = backend.mtu_size - 3

    async def _connect(self, again=False):
        if self.link and self.link.is_connected:
            return
        await self._drop()
        device = (await search(12, self.address)).get(self.address)
        if not device:
            raise ConnectionError(f"{self.address} is not heard")
        link, linked = connection(device), False
        self.link = link
        try:
            await link.connect()
            linked = True
            session = self.session = Session(self.address, secrets.randbits(32), int(time.time()))
            self.answers, self.unanswered = asyncio.Queue(), 0
            await link.start_notify(NOTIFY, lambda _, data: self._received(session, bytes(data)))
            await self._measure(link)
            await self._ask(session.hello(self.size), HELLO_ANSWER)
            state = await self._read()
            self.count = 1 if self.plain else max(1, min(500, int(state.get("d53") or 25)))
        except BaseException as e:
            await self._drop()
            if again or not linked or not isinstance(e, Exception):
                raise
            # An S1-5 now and then accepts a connection and answers nothing on it. The next one works.
            await self._connect(again=True)

    async def _drop(self):
        link, self.link, self.session = self.link, None, None
        if link:
            with contextlib.suppress(Exception):
                await link.disconnect()

    def _received(self, session, raw):
        if session is self.session and (message := session.feed(raw)):
            self.heard = time.monotonic()
            if message[0] == SET_ANSWER:
                self.unanswered = max(0, self.unanswered - 1)
            self.answers.put_nowait(message)

    async def _send(self, packets):
        # A strip takes both ways to write. A bulb may only take the one with a response.
        response = "write-without-response" not in self.link.services.get_characteristic(WRITE).properties
        async with asyncio.timeout(ANSWER):
            for packet in packets:
                await self.link.write_gatt_char(WRITE, packet, response=response)

    def _forget(self):
        while not self.answers.empty():
            self.answers.get_nowait()

    async def _ask(self, packets, answer, patience=None):
        self._forget()
        await self._send(packets)
        async with asyncio.timeout(patience or ANSWER):
            while True:
                opcode, payload = await self.answers.get()
                if opcode == answer:
                    return payload

    async def _read(self):
        return self.session.values(await self._ask(self.session.order(GET, list(STATE[:5] if self.plain else STATE), self.size), GET_ANSWER))

    async def _again(self, call):
        """Once more on a new connection when the one at hand had died without a word."""
        async with self.lock:
            fresh = not self.link
            await self._connect()
            try:
                return await call()
            except Exception:
                await self._drop()
                if fresh:
                    raise
            await self._connect()
            return await call()

    async def read(self):
        return await self._again(self._read)

    async def write(self, values):
        await self._again(lambda: self._ask(self.session.order(SET, values, self.size), SET_ANSWER, LATE))

    async def stream(self, values):
        """Without waiting for the answer. False when the strip lags behind: this picture is dropped, a newer one follows."""
        async with self.lock:
            await self._connect()
            if self.unanswered >= WAITING:
                if time.monotonic() - self.heard > ANSWER:
                    await self._drop()
                return False
            self._forget()
            await self._send(self.session.order(SET, values, self.size))
            self.unanswered += 1
            return True

    async def close(self):
        async with self.lock:
            await self._drop()


class Lepro:
    # One full color for the whole strip needs no correction of its dim whites: its own mode gets them right.
    clean = True

    def __init__(self, plugin):
        self.plugin = plugin
        self.radio, self.strips = Radio(), {}
        # Each strip as last read, when, and when it was last used.
        self.raw, self.read_at, self.used, self.failed = {}, {}, {}, {}
        self.scanned, self.searching, self.reading, self.leaving = -math.inf, None, {}, {}
        self.looked = self.released = False

    async def remember(self):
        """Connects to the strips already known, without looking for them first."""
        self.released = await self.plugin.storage.get("released", False) is True
        known = await self.plugin.storage.get("strips", [])
        for address in known if isinstance(known, list) else []:
            self.strips[address] = Strip(address)
            if supported() and "lepro" in self.plugin._brands() and self._keeps():
                self.reading[address] = asyncio.create_task(self._look(self.plugin, address))

    def _keeps(self):
        return not self.released and self.plugin.config.get("lepro_keep", True) is not False

    async def link(self, on):
        """Takes the strips, or leaves them to another device until asked again."""
        self.released = not on
        await self.plugin.storage.set("released", self.released)
        if on:
            self.scanned = -math.inf
            self.read_at.clear()
            self.hurry()
            return
        for task in self.pending():
            task.cancel()
        for strip in self.strips.values():
            await self.radio.run(strip.close())

    def hurry(self):
        """Tries the lost strips again right away."""
        self.failed = {address: min(times, 2) for address, times in self.failed.items()}
        for address in self.failed:
            self.read_at.pop(address, None)

    async def close(self):
        for task in (*self.pending(), *self.leaving.values()):
            task.cancel()
        for strip in self.strips.values():
            with contextlib.suppress(OSError, asyncio.TimeoutError):
                await asyncio.wait_for(self.radio.run(strip.close()), 5)
        self.strips = {}
        self.radio.close()

    def pending(self):
        return [t for t in (self.searching, *self.reading.values()) if t]

    async def _search(self, plugin):
        try:
            for address in await self.radio.run(search(LISTEN)):
                self.strips.setdefault(address, Strip(address))
                if self.failed.pop(address, None):
                    self.read_at.pop(address, None)
            if self.strips:
                plugin.refresh()
        except Exception as e:
            print(f"lights: no Bluetooth for Lepro strips: {type(e).__name__}", flush=True)
        finally:
            self.searching, self.looked = None, True

    async def _look(self, plugin, address):
        strip = self.strips[address]
        try:
            self.raw[address] = await self.radio.run(strip.read())
            self.failed.pop(address, None)
            if address not in (known := await plugin.storage.get("strips", [])):
                await plugin.storage.set("strips", [*known, address])
        except (OSError, ValueError, asyncio.TimeoutError):
            # Held by the Lepro app for a moment: one miss is not an absence.
            self.failed[address] = self.failed.get(address, 0) + 1
        finally:
            self.read_at[address] = time.monotonic()
            self.reading.pop(address, None)
        if address not in self.leaving and not self._keeps():
            await self.radio.run(strip.close())
        plugin.refresh()

    async def _leave(self, address):
        try:
            while (left := self.used[address] + IDLE - time.monotonic()) > 0:
                await asyncio.sleep(left)
            if not self._keeps():
                await self.radio.run(self.strips[address].close())
        finally:
            self.leaving.pop(address, None)

    async def poll(self, plugin, addresses, known):
        if not supported() or self.released:
            return {}
        now = time.monotonic()
        if not self.searching and now - self.scanned > (READ_EVERY if plugin.lepro_lost() else SEARCH_EVERY):
            self.scanned = now
            self.searching = asyncio.create_task(self._search(plugin))
        out = {}
        for address in self.strips:
            busy = self._keeps() or now - self.used.get(address, -IDLE) < IDLE
            missed = self.failed.get(address, 0)
            wait = (RETRY if missed < RETRIES else READ_EVERY) if missed else 10 if busy else READ_EVERY
            if address not in self.reading and now - self.read_at.get(address, -math.inf) > wait:
                self.reading[address] = asyncio.create_task(self._look(plugin, address))
            if address in self.raw and self.failed.get(address, 0) < 2:
                out[f"lepro-{address.replace(':', '').lower()}"] = self._light(plugin, address)
        return out

    def _light(self, plugin, address):
        raw, strip = self.raw[address], self.strips[address]
        count, model = strip.count, strip.model
        colors, effect = [], ""
        if raw.get("d2") == WHITE:
            level, look = int(raw.get("d3") or 0) / 1000, {"kelvin": WARM + round(int(raw.get("d4") or 0) * (COLD - WARM) / 1000)}
        elif raw.get("d2") == SINGLE:
            hue, saturation, value = (int(str(raw.get("d5") or "").ljust(12, "0")[i:i + 4], 16) for i in (0, 4, 8))
            level, look = value / 1000, {"hue": hue, "saturation": saturation / 10}
        else:
            level, look = int(raw.get("d52") or 0) / 1000, {}
            colors, effect = read_scene(raw.get("d50"), count)
        return {"name": f"Lepro {address[-5:].replace(':', '')}", "address": address, "color": True, "white": WHITES.get(model, True), "live": True,
                "model": " ".join(x for x in (model, "" if strip.plain else plugin.t("lights.n_bulbs" if model in STRINGS else "lights.n_leds", n=count)) if x),
                **({} if strip.plain else {"places": [(i + 0.5) / count for i in range(count)]}),
                "effects": {} if strip.plain else {k: plugin.t(f"lights.{name}") for k, name in (("breathe", "lifx_breathe"), ("move", "lifx_move"), ("back", "lepro_back"), ("gradient", "lifx_morph"), ("circle", "lepro_circle"))},
                "state": {"on": raw.get("d1") == 1, "level": max(0, min(1, level)), "effect": effect,
                          "kept": {**{k: raw[k] for k in KEPT if k in raw}, "colors": colors},
                          **({"looks": effects.sample([effects.tint(c) for c in colors]), "look": effects.tint(colors[0])} if colors else effects.shade_of(look.pop("kelvin", 0), **look))}}

    async def _put(self, light, values, wait=True):
        address = light["address"]
        strip = self.strips.get(address)
        if not strip or self.released:
            raise ConnectionError(f"{address} is gone")
        self.used[address] = time.monotonic()
        if address not in self.leaving:
            self.leaving[address] = asyncio.create_task(self._leave(address))
        if await self.radio.run(strip.write(values) if wait else strip.stream(values)) is False:
            return False
        self.raw[address] = {**self.raw.get(address, {}), **values}
        self.read_at[address] = max(self.read_at.get(address, 0), time.monotonic() - 5)
        return True

    @staticmethod
    def _dimmed(level):
        # A strip refuses to go under a tenth of its brightness.
        return max(100, min(1000, round(level * 1000)))

    def _single(self, color, level):
        h, s, _ = colorsys.rgb_to_hsv(*(c / 255 for c in color))
        return f"{round(h * 360) % 360:04X}{round(s * 1000):04X}{self._dimmed(level):04X}"

    async def send(self, light, on=None, level=None, color=None, kelvin=None):
        state, values = light.get("state") or {}, {}
        raw = self.raw.get(light["address"], {})
        if kelvin is not None:
            kelvin = WARM if light.get("white") == "warm" else kelvin
            values.update(d2=WHITE, d4=round((max(WARM, min(COLD, kelvin)) - WARM) * 1000 / (COLD - WARM)))
            level = level or state.get("level") or 1
        elif color is not None:
            level = level or state.get("level") or 1
            if max(color) == 255 or self.strips[light["address"]].plain:
                values.update(d2=SINGLE, d5=self._single(color, level))
            else:
                values.update(d2=SCENE, d50=scene([tuple(color)] * self.strips[light["address"]].count))
        elif level is not None and (raw.get("d2") == SINGLE or raw.get("d2") != WHITE and self.strips[light["address"]].plain):
            values["d2"] = SINGLE
            values.update(d5=str(raw.get("d5") or "").ljust(12, "0")[:8] + f"{self._dimmed(level):04X}")
        if level is not None and "d5" not in values:
            values["d3" if values.get("d2", raw.get("d2")) == WHITE else "d52"] = self._dimmed(level)
        if on is False:
            values = {"d1": 0}
        elif not light.get("soft"):
            values["d1"] = 1
        if values:
            await self._put(light, values)

    async def paint(self, light, colors, level=None, fade=0, glow=1):
        raw = self.raw.get(light["address"], {})
        level = light["state"]["level"] or 1 if level is None else level
        if self.strips[light["address"]].plain:
            return await self._put(light, {"d2": SINGLE, "d5": self._single(colors[0], level * glow * max(colors[0]) / 255)}, wait=raw.get("d2") != SINGLE)
        dimmed = self._dimmed(level)
        values = {"d50": scene([tuple(round(c * glow) for c in color) for color in colors])}
        if raw.get("d52") != dimmed:
            values["d52"] = dimmed
        if raw.get("d2") != SCENE:
            values["d2"] = SCENE
        return await self._put(light, values, wait=len(values) > 1)

    async def play(self, light, effect, speed=1):
        colors = (light["state"].get("kept") or {}).get("colors") or []
        if len(set(colors)) < 2 and effect != "breathe":
            colors = effects.colors("rainbow", 0, light["places"])
        colors = colors or [effects.parse(light["state"].get("look") or "#ffffff")] * len(light["places"])
        await self._put(light, {"d1": 1, "d2": SCENE, "d50": scene(colors, effect, 50 * speed), "d52": self._dimmed(light["state"]["level"] or 1)})

    async def restore(self, light, kept):
        await self._put(light, {k: kept[k] for k in KEPT if k in kept})

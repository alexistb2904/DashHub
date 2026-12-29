import asyncio
import base64
import colorsys
import contextlib
import ctypes
import hashlib
import hmac
import json
import math
import re
import secrets
import socket
import struct
import sys
import time

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, button, control, field, slider

from . import effects, lepro
from .ambient import FASTEST, RATE, Ambient
from .correct import MADE_FOR, READY, Correct, Correction
from .effects import sample, shade_of, tint, warmth
from .follow import SOURCES, Follow, between
from .lepro import Lepro

try:
    from dashhub.platform import interfaces
except ImportError:
    interfaces = None

WAIT = 1.0
SCAN_EVERY = 30
MOST = 64
TIMEOUT = aiohttp.ClientTimeout(total=3)
BAD = (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, LookupError, TypeError, AttributeError, struct.error)
OWN = ["govee", "wiz", "lifx", "nanoleaf", "tapo", "kasa", "yeelight", "twinkly", "lepro", "openrgb"]
GUESTS = {"hue": "Philips Hue", "wled": "WLED", "elgato": "Elgato"}
BRANDS = [*OWN, *GUESTS]
MODES = [["toggle", "lights.toggle"], ["on", "lights.turn_on"], ["off", "lights.turn_off"]]
LIGHT = field("light", "lights.light", kind="remote", url="/p/lights/lights")
EFFECT = field("effect", "lights.effect", kind="remote", url="/p/lights/effects?light={light}")
SPEED = field("speed", "lights.speed", kind="select", default="normal", choices=[["slow", "lights.slow"], ["normal", "lights.normal"], ["fast", "lights.fast"]])
FADE = field("fade", "lights.fade", kind="number", default=0, min=0, max=10, advanced=True, help="lights.fade_help")
WIDGET_MAY = [f"lights.{a}" for a in ("light", "set_brightness", "color", "white", "effect", "follow", "rename")]
SWATCHES = ["#ff3b30", "#ff8a3d", "#ffd60a", "#34c759", "#32d3e6", "#3478f6", "#af52de", "#ff5fa2", "#ffffff", "#ffd9a8"]
FRAME = 0.1
PACE = {"tapo": 2, "kasa": 2, "nanoleaf": 2, "yeelight": 2}

GOVEE_GROUP = "239.255.255.250"
GOVEE_SCAN = [(GOVEE_GROUP, 4001)]
GOVEE_LISTEN = 4002
GOVEE_PORT = 4003
WIZ_SCAN = [("255.255.255.255", 38899)]
WIZ_PORT = 38899
LIFX_SCAN = [("255.255.255.255", 56700)]
LIFX_PORT = 56700
LIFX_SOURCE = 0x44480001
NANOLEAF_PORT = 16021
NANOLEAF_SERVICE = "_nanoleafapi._tcp.local."
MDNS = True
OPENRGB_PORT = 6742
TAPO_SCAN = [("255.255.255.255", 20002)]
TAPO_ASK = bytes.fromhex("020000010000000000000000463cb5d3")
KASA_SCAN = [("255.255.255.255", 9999)]
KASA_PORT = 9999
YEELIGHT_SCAN = [("239.255.255.250", 1982)]
YEELIGHT_PORT = 55443
TWINKLY_SCAN = [("255.255.255.255", 5555)]
TWINKLY_PORT = 80
NAMES = {"govee": "Govee", "wiz": "WiZ", "lifx": "LIFX", "nanoleaf": "Nanoleaf", "tapo": "Tapo", "kasa": "Kasa", "yeelight": "Yeelight", "twinkly": "Twinkly", "lepro": "Lepro", "openrgb": "OpenRGB", **GUESTS}
WIZ_SCENES = {1: "Ocean", 2: "Romance", 3: "Sunset", 4: "Party", 5: "Fireplace", 6: "Cozy", 7: "Forest", 8: "Pastel colors", 9: "Wake-up", 10: "Bedtime",
              11: "Warm white", 12: "Daylight", 13: "Cool white", 14: "Night light", 15: "Focus", 16: "Relax", 17: "True colors", 18: "TV time", 19: "Plant growth",
              20: "Spring", 21: "Summer", 22: "Fall", 23: "Deep dive", 24: "Jungle", 25: "Mojito", 26: "Club", 27: "Christmas", 28: "Halloween", 29: "Candlelight",
              30: "Golden white", 31: "Pulse", 32: "Steampunk", 33: "Diwali"}
WIZ_WHITE = (6, 9, 10, 11, 12, 13, 14, 15, 16, 18, 29, 30, 31, 32, 33)
WIZ_DIM = (9, 10, 14, 29, 31, 32)
VIA = {}
VIA_KEEP = SCAN_EVERY * 10


def rgb(color):
    color = str(color or "").strip().lower()
    if m := re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", color):
        digits = m[1] if len(m[1]) == 6 else "".join(c * 2 for c in m[1])
        return [int(digits[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    if m := re.fullmatch(r"oklch\(([\d.]+) ([\d.]+) ([\d.]+)\)", color):
        lightness, chroma, hue = map(float, m.groups())
        a, b = chroma * math.cos(math.radians(hue)), chroma * math.sin(math.radians(hue))
        lc = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
        mc = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
        sc = (lightness - 0.0894841775 * a - 1.2914855480 * b) ** 3
        linear = [max(0.0, min(1.0, v)) for v in (
            4.0767416621 * lc - 3.3077115913 * mc + 0.2309699292 * sc,
            -1.2684380046 * lc + 2.6097574011 * mc - 0.3413193965 * sc,
            -0.0041960863 * lc - 0.7034186147 * mc + 1.7076147010 * sc,
        )]
        return [12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055 for v in linear]
    return None


def whole(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def keep_reading_after_unreachable(sock):
    # Windows ends a UDP socket's reads when a target answers with an ICMP unreachable, so one wrong address would silence every light
    if sys.platform == "win32":
        ctypes.windll.ws2_32.WSAIoctl(sock.fileno(), 0x9800000C, ctypes.byref(ctypes.c_ulong(0)), 4, None, 0, ctypes.byref(ctypes.c_ulong()), None, None)


def networks():
    try:
        return interfaces.networks()
    except Exception as e:
        print(f"lights: network interfaces unavailable: {e!r}", flush=True)
        return []


def reached_through(host, nets):
    if host in VIA:
        return VIA[host][0]
    with contextlib.suppress(Exception):
        return (interfaces.interface_of(host, nets) or {}).get("name")


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-") or "light"


def host_port(address, port):
    host, _, typed = str(address).strip().rpartition(":")
    return (host, int(typed)) if host and typed.isdigit() else (str(address).strip(), port)


class Collector(asyncio.DatagramProtocol):
    def __init__(self, expect):
        self.answers, self.expect, self.done = [], expect, asyncio.Event()

    def datagram_received(self, data, addr):
        self.answers.append((data, addr[0]))
        if self.expect and len({a for _, a in self.answers}) >= self.expect:
            self.done.set()

    def error_received(self, exc):
        pass


async def exchange(packets, port=0, wait=True, expect=0, bind=""):
    if not packets:
        return []
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if port and hasattr(socket, "SO_REUSEPORT"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        if bind:
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(bind))
        keep_reading_after_unreachable(sock)
        sock.bind((bind, port))
    except OSError:
        sock.close()
        raise
    try:
        transport, collector = await asyncio.get_running_loop().create_datagram_endpoint(lambda: Collector(expect), sock=sock)
    except OSError:
        sock.close()
        raise
    try:
        for data, target in packets:
            transport.sendto(data, target)
        if wait:
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(collector.done.wait(), WAIT)
    finally:
        if wait:
            transport.close()
        else:
            # closing at once makes Windows drop every packet after the first
            asyncio.get_running_loop().call_later(0.5, transport.close)
    return collector.answers


async def scan(packet, port, listen=0, group=None, fallback=()):
    # the multicast packet goes last: when it fails to send, Windows drops the packets queued behind it
    nets = await asyncio.to_thread(networks)
    if not nets:
        return await exchange([(packet, t) for t in fallback], listen)
    targets = [[(packet, (n["broadcast"], port))] * bool(n["broadcast"]) + [(packet, (group, port))] * bool(group) for n in nets]
    results = await asyncio.gather(*(exchange(t, listen, bind=n["ip"]) for n, t in zip(nets, targets)), return_exceptions=True)
    out = []
    for n, answers in zip(nets, results):
        for data, ip in answers if isinstance(answers, list) else []:
            VIA[ip] = (n["name"], time.monotonic())
            out.append((data, ip))
    for ip in [ip for ip, (_, seen) in VIA.items() if time.monotonic() - seen > VIA_KEEP]:
        del VIA[ip]
    return out


def decode(data):
    try:
        return json.loads(data)
    except ValueError:
        return {}


class Govee:
    def __init__(self):
        self.scanned = -math.inf

    async def poll(self, plugin, addresses, known):
        targets = {a: info for a, info in known.items()}
        if time.monotonic() - self.scanned > SCAN_EVERY:
            ask = json.dumps({"msg": {"cmd": "scan", "data": {"account_topic": "reserve"}}}).encode()
            port = GOVEE_SCAN[0][1]
            found = await scan(ask, port, GOVEE_LISTEN, GOVEE_GROUP, GOVEE_SCAN)
            found += await exchange([(ask, host_port(a, port)) for a in addresses], GOVEE_LISTEN, expect=len(addresses))
            for data, ip in found:
                found = (decode(data).get("msg") or {}).get("data") or {}
                if found.get("device"):
                    targets[ip] = {"id": str(found["device"]), "sku": str(found.get("sku") or "")}
            self.scanned = time.monotonic()
        ask = json.dumps({"msg": {"cmd": "devStatus", "data": {}}}).encode()
        answers = await exchange([(ask, (ip, GOVEE_PORT)) for ip in targets], GOVEE_LISTEN, expect=len(targets))
        out = {}
        for data, ip in answers:
            s = (decode(data).get("msg") or {}).get("data") or {}
            if ip in targets and "onOff" in s:
                device = targets[ip]
                name = " ".join(x for x in ("Govee", device["sku"], device["id"].replace(":", "")[-4:]) if x)
                out[f"govee-{slug(device['id'])}"] = {"name": name, "address": ip, "model": device["sku"], "color": True, "white": True, "extra": device,
                                                      "state": {"on": bool(s["onOff"]), "level": max(0, min(100, s.get("brightness") or 0)) / 100, **self._shade(s)}}
        return out

    @staticmethod
    def _shade(s):
        color = s.get("color") or {}
        return shade_of(s["colorTemInKelvin"]) if s.get("colorTemInKelvin") else {"look": tint([whole(color.get(k)) for k in "rgb"])}

    async def send(self, light, on=None, level=None, color=None, kelvin=None):
        commands = []
        if on is not None:
            commands.append({"cmd": "turn", "data": {"value": int(on)}})
        if level is not None:
            commands.append({"cmd": "brightness", "data": {"value": max(1, round(level * 100))}})
        if color is not None:
            commands.append({"cmd": "colorwc", "data": {"color": dict(zip("rgb", color)), "colorTemInKelvin": 0}})
        if kelvin is not None:
            commands.append({"cmd": "colorwc", "data": {"color": {"r": 0, "g": 0, "b": 0}, "colorTemInKelvin": max(2000, min(9000, kelvin))}})
        await exchange([(json.dumps({"msg": c}).encode(), (light["address"], GOVEE_PORT)) for c in commands], wait=False)


class Wiz:
    def __init__(self):
        self.scanned = -math.inf
        self.models = {}

    async def poll(self, plugin, addresses, known):
        ask = json.dumps({"method": "getPilot", "params": {}}).encode()
        targets = list(dict.fromkeys([(ip, WIZ_PORT) for ip in known] + [host_port(a, WIZ_PORT) for a in addresses]))
        broadcast = time.monotonic() - self.scanned > SCAN_EVERY
        if broadcast:
            self.scanned = time.monotonic()
        heard, direct = await asyncio.gather(scan(ask, WIZ_PORT, fallback=WIZ_SCAN) if broadcast else asyncio.sleep(0, []),
                                             exchange([(ask, t) for t in targets], expect=len(targets)))
        answers = heard + direct
        pilots = {ip: r for data, ip in answers if (r := decode(data).get("result")) and r.get("mac")}
        new = [ip for ip, r in pilots.items() if r["mac"] not in self.models]
        if new:
            config = json.dumps({"method": "getSystemConfig", "params": {}}).encode()
            for data, ip in await exchange([(config, (ip, WIZ_PORT)) for ip in new], expect=len(new)):
                if ip in pilots:
                    self.models[pilots[ip]["mac"]] = str((decode(data).get("result") or {}).get("moduleName") or "")
        out = {}
        for ip, r in pilots.items():
            model = self.models.get(r["mac"], "")
            color = "RGB" in model or not model
            white = color or "TW" in model
            out[f"wiz-{slug(r['mac'])}"] = {"name": f"WiZ {str(r['mac'])[-4:].upper()}", "address": ip, "model": model, "color": color,
                                            "white": white,
                                            "effects": {str(n): name for n, name in WIZ_SCENES.items() if color or n in (WIZ_WHITE if white else WIZ_DIM)},
                                            "state": {"on": bool(r.get("state")), "level": max(0, min(100, r.get("dimming") or 0)) / 100,
                                                      "effect": str(r["sceneId"]) if r.get("sceneId") in WIZ_SCENES else "",
                                                      **(shade_of(r["temp"]) if r.get("temp") else {"look": tint([whole(r[k]) for k in "rgb"])} if all(k in r for k in "rgb") else {})}}
        return out

    async def send(self, light, on=None, level=None, color=None, kelvin=None):
        params = {}
        if on is not None:
            params["state"] = bool(on)
        lit = {} if light.get("soft") else {"state": True}
        if level is not None:
            params.update(lit, dimming=max(10, min(100, round(level * 100))))
        if color is not None:
            params.update(lit, r=color[0], g=color[1], b=color[2])
        if kelvin is not None:
            params.update(lit, temp=max(2200, min(6500, kelvin)))
        await self._pilot(light, params)

    async def play(self, light, effect, speed=1):
        # A WiZ light ignores the speed sent together with its power.
        await self._pilot(light, {"state": True, "sceneId": int(effect)}, *([{"speed": max(10, min(200, round(100 * speed)))}] if speed != 1 else []))

    async def _pilot(self, light, *orders):
        await exchange([(json.dumps({"method": "setPilot", "params": params}).encode(), (light["address"], WIZ_PORT)) for params in orders], wait=False)


def lifx(kind, payload=b"", target=b"", tagged=False):
    flags = 1024 | 1 << 12 | (1 << 13 if tagged else 0)
    return struct.pack("<HHI8s6sBB8sHH", 36 + len(payload), flags, LIFX_SOURCE, target, b"", 0, 0, b"", kind, 0) + payload


class Lifx:
    GET_COLOR, SET_COLOR, WAVEFORM, STATE, SET_POWER = 101, 102, 103, 107, 117
    STRIP_EFFECT, SET_ZONES, GET_ZONES, ZONES, GET_CHAIN, CHAIN, TILE_EFFECT = 508, 510, 511, 512, 701, 702, 719
    MOST_ZONES = 82

    def __init__(self):
        self.scanned = -math.inf
        # What each bulb is made of, asked twice at most: a plain bulb never answers.
        self.asked, self.kinds, self.playing = {}, {}, {}

    async def poll(self, plugin, addresses, known):
        targets = list(dict.fromkeys([(ip, LIFX_PORT) for ip in known] + [host_port(a, LIFX_PORT) for a in addresses]))
        ask = lifx(self.GET_COLOR, tagged=True)
        broadcast = time.monotonic() - self.scanned > SCAN_EVERY
        if broadcast:
            self.scanned = time.monotonic()
        heard, direct = await asyncio.gather(scan(ask, LIFX_PORT, fallback=LIFX_SCAN) if broadcast else asyncio.sleep(0, []),
                                             exchange([(ask, t) for t in targets], expect=len(targets)))
        seen = {}
        for data, ip in heard + direct:
            if len(data) >= 88 and struct.unpack_from("<H", data, 32)[0] == self.STATE:
                seen[data[8:14]] = (ip, struct.unpack_from("<HHHHhH32sQ", data, 36))
        zones = await self._zones({mac: ip for mac, (ip, _) in seen.items()})
        out = {}
        for mac, (ip, (hue, sat, bri, kelvin, _, power, label, _)) in seen.items():
            name = label.split(b"\0")[0].decode("utf-8", "replace").strip() or f"LIFX {mac.hex()[-4:].upper()}"
            kind, strip = self.kinds.get(mac), zones.get(mac)
            light = {"name": name, "address": ip, "color": True, "white": True, "extra": {"mac": mac.hex(), "kind": kind},
                     "effects": {"breathe": plugin.t("lights.lifx_breathe"), "pulse": plugin.t("lights.lifx_pulse"),
                                 **({"move": plugin.t("lights.lifx_move")} if kind == "strip" else {}),
                                 **({"flame": plugin.t("lights.lifx_flame"), "morph": plugin.t("lights.lifx_morph")} if kind == "matrix" else {})},
                     "state": {"on": power > 0, "level": round(bri / 65535, 3), "hsbk": [hue, sat, bri, kelvin], "effect": self.playing.get(mac.hex(), ""),
                               **(shade_of(0, hue * 360 / 65535, sat / 655.35) if sat else shade_of(kelvin))}}
            if strip:
                light["places"] = [(i + 0.5) / len(strip) for i in range(len(strip))]
                light["state"].update(kept=strip, level=round(max(z[2] for z in strip) / 65535, 3), looks=sample(
                    [shade_of(0, h * 360 / 65535, s / 655.35)["look"] if s else warmth(k) for h, s, _, k in strip]))
            out[f"lifx-{mac.hex()}"] = light
        return out

    async def _zones(self, seen):
        new = [mac for mac in seen if mac not in self.kinds and self.asked.get(mac, 0) < 2]
        for mac in new:
            self.asked[mac] = self.asked.get(mac, 0) + 1
        packets = [(lifx(kind, target=mac), (seen[mac], LIFX_PORT)) for mac in new for kind in (self.GET_ZONES, self.GET_CHAIN)]
        packets += [(lifx(self.GET_ZONES, target=mac), (seen[mac], LIFX_PORT)) for mac in seen if self.kinds.get(mac) == "strip"]
        out = {}
        for data, _ in await exchange(packets, expect=len({t for _, t in packets})):
            kind, mac = struct.unpack_from("<H", data, 32)[0] if len(data) > 36 else 0, data[8:14]
            if kind == self.CHAIN:
                self.kinds.setdefault(mac, "matrix")
            elif kind == self.ZONES and len(data) >= 41:
                _, first, count = struct.unpack_from("<HHB", data, 36)
                count = min(count, (len(data) - 41) // 8)
                if count > 1:
                    self.kinds[mac] = "strip"
                    out.setdefault(mac, {})[first] = [struct.unpack_from("<HHHH", data, 41 + 8 * i) for i in range(count)]
        return {mac: [z for first in sorted(parts) for z in parts[first]] for mac, parts in out.items()}

    async def _put(self, light, *packets):
        target = bytes.fromhex(light["extra"]["mac"])
        await exchange([(lifx(kind, data, target), (light["address"], LIFX_PORT)) for kind, data in packets], wait=False)

    def _still(self, light):
        """The packet that stops the effect a strip or a matrix plays by itself."""
        effect = self.playing.pop(light["extra"]["mac"], "")
        return [self._strip_effect(0, 0)] if effect == "move" else [self._tile_effect(0, 0)] if effect in ("flame", "morph") else []

    def _strip_effect(self, kind, pace):
        return self.STRIP_EFFECT, struct.pack("<IBHIQII8I", 0, kind, 0, pace, 0, 0, 0, 0, 1, *[0] * 6)

    def _tile_effect(self, kind, pace, palette=()):
        colors = [self._shade(c, 1) for c in palette]
        return self.TILE_EFFECT, struct.pack("<BBIBIQII8IB", 0, 0, 0, kind, pace, 0, 0, 0, *[0] * 8, len(colors)) + b"".join(
            struct.pack("<4H", *(colors[i] if i < len(colors) else (0, 0, 0, 3500))) for i in range(16))

    @staticmethod
    def _shade(color, level):
        h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in color))
        return round(h * 65535), round(s * 65535), round(v * level * 65535), 3500

    def _strip(self, zones, fade):
        chunks = [zones[i:i + self.MOST_ZONES] for i in range(0, len(zones), self.MOST_ZONES)]
        return [(self.SET_ZONES, struct.pack("<IBHB", fade, int(n == len(chunks) - 1), n * self.MOST_ZONES, len(part))
                 + b"".join(struct.pack("<4H", *(part[i] if i < len(part) else (0, 0, 0, 0))) for i in range(self.MOST_ZONES))) for n, part in enumerate(chunks)]

    async def send(self, light, on=None, level=None, color=None, kelvin=None):
        state, fade, packets = light.get("state") or {}, light.get("fade") or 0, []
        hue, sat, bri, k = state.get("hsbk") or [0, 0, 65535, 3500]
        if level is not None:
            bri = max(1, round(level * 65535))
        if color is not None:
            hue, sat, value, _ = self._shade(color, 1)
            if not value:
                bri = 1
        if kelvin is not None:
            sat, k = 0, max(1500, min(9000, kelvin))
        if color is not None or kelvin is not None:
            packets += self._still(light)
        if level is not None and color is None and kelvin is None and state.get("kept"):
            top = max(z[2] for z in state["kept"]) or 1
            packets += self._strip([(h, s, round(b * bri / top), w) for h, s, b, w in state["kept"]], fade)
            on = True
        elif level is not None or color is not None or kelvin is not None:
            packets.append((self.SET_COLOR, struct.pack("<BHHHHI", 0, hue, sat, bri, k, fade)))
            on = True
        if on is not None and not (on and light.get("soft")):
            packets.append((self.SET_POWER, struct.pack("<HI", 65535 if on else 0, fade)))
        await self._put(light, *packets)

    async def paint(self, light, colors, level=None, fade=0, glow=1):
        level = light["state"]["level"] if level is None else level
        await self._put(light, *self._still(light), *self._strip([self._shade(c, (level or 1) * glow) for c in colors], fade))

    async def restore(self, light, kept):
        await self._put(light, *self._still(light), *self._strip(kept, 300))
        return True

    async def play(self, light, effect, speed=1):
        packets = self._still(light)
        hue, sat, bri, k = light["state"]["hsbk"]
        if effect in ("breathe", "pulse"):
            wave, period = (1, 4000) if effect == "breathe" else (4, 1500)
            packets.append((self.WAVEFORM, struct.pack("<BB4HIfhB", 0, 1, hue, sat, bri // 5, k, round(period / speed), 1e6, 0, wave)))
        elif effect == "move":
            zones = light["state"].get("kept") or []
            if len(set(zones)) < 2:
                packets += self._strip([self._shade(c, light["state"]["level"] or 1) for c in effects.colors("rainbow", 0, light.get("places") or [0])], 0)
            packets.append(self._strip_effect(1, round(5000 / speed)))
        else:
            packets.append(self._tile_effect(*((3, round(5000 / speed)) if effect == "flame" else (2, round(5000 / speed), effects.PALETTES["rainbow"][:6]))))
        await self._put(light, *packets, (self.SET_POWER, struct.pack("<HI", 65535, 0)))
        self.playing[light["extra"]["mac"]] = effect

    async def flash(self, light, color, times):
        # Transient: the bulb goes back to its own color after the last blink.
        await self._put(light, (self.SET_POWER, struct.pack("<HI", 65535, 0)), (self.WAVEFORM, struct.pack("<BB4HIfhB", 0, 1, *self._shade(color, 1), 1000, times, 0, 4)))


class Nanoleaf:
    # Painting leaves its brightness as it is.
    own_level = True

    # Controllers and connectors, which have no light of their own.
    NOT_PANELS = (1, 12, 16, 19, 20)

    def __init__(self, plugin):
        self.plugin = plugin
        self.waiting = []
        self.painted = {}
        try:
            self.tokens = json.loads(self._file().read_text("utf-8"))
        except (OSError, ValueError):
            self.tokens = {}

    def _file(self):
        return self.plugin.data_dir / "lights.nanoleaf.json"

    def _save(self):
        self._file().write_text(json.dumps(self.tokens), "utf-8")

    async def poll(self, plugin, addresses, known):
        self.waiting = []
        found = await asyncio.gather(*(self._read(a) for a in set(known) | addresses | {a for a in plugin.found.values() if a}))
        return dict(item for item in found if item)

    async def _read(self, address):
        host, port = host_port(address, NANOLEAF_PORT)
        base = f"http://{host}:{port}/api/v1"
        for token in [self.tokens.get(address)] + [t for a, t in self.tokens.items() if a != address]:
            if not token:
                continue
            try:
                async with self.plugin.http.get(f"{base}/{token}/", timeout=TIMEOUT) as r:
                    if r.status in (401, 403):
                        continue
                    info = await r.json(content_type=None)
            except BAD:
                return None
            if self.tokens.get(address) != token:
                self.tokens[address] = token
                self._save()
            s = info["state"]
            top = (s.get("brightness") or {}).get("max") or 100
            scenes = info.get("effects") or {}
            names = [str(n) for n in scenes.get("effectsList") or []]
            value = {k: whole((s.get(k) or {}).get("value")) for k in ("ct", "hue", "sat")}
            panels = ((info.get("panelLayout") or {}).get("layout") or {}).get("positionData") or []
            panels = sorted((p for p in panels if p.get("panelId") and p.get("shapeType") not in self.NOT_PANELS), key=lambda p: (p.get("x", 0), p.get("y", 0)))
            left, wide = panels[0].get("x", 0) if panels else 0, max([p.get("x", 0) for p in panels], default=0)
            # A color of each panel shows as an effect without a name.
            painted = self.painted.get(address) if str(scenes.get("select")).startswith("*") else None
            return f"nanoleaf-{slug(info.get('serialNo') or address)}", {
                **({"places": [(p.get("x", 0) - left) / ((wide - left) or 1) for p in panels],
                    "zones": {str(p["panelId"]): [self.plugin.t("lights.panel_n", n=n + 1), [n]] for n, p in enumerate(panels)}} if len(panels) > 1 else {}),
                "name": str(info.get("name") or "Nanoleaf"), "address": address, "color": True, "white": "ct" in s,
                "extra": {"base": f"{base}/{token}", "scenes": {slug(n): n for n in names}, "panels": [p["panelId"] for p in panels]}, "effects": {slug(n): n for n in names},
                "state": {"on": bool((s.get("on") or {}).get("value")), "level": max(0, min(1, (s.get("brightness") or {}).get("value", 0) / top)),
                          "effect": slug(scenes["select"]) if scenes.get("select") in names else "",
                          **shade_of(value["ct"] if s.get("colorMode") == "ct" else 0, value["hue"], value["sat"]),
                          **({"kept": painted, "looks": sample([tint(c) for c in painted])} if painted else {})}}
        try:
            async with self.plugin.http.post(f"{base}/new", timeout=TIMEOUT) as r:
                if r.status == 200:
                    self.tokens[address] = str((await r.json(content_type=None))["auth_token"])
                    self._save()
                    self.plugin.refresh()
                elif r.status in (401, 403):
                    self.waiting.append(address)
        except BAD:
            pass
        return None

    async def send(self, light, on=None, level=None, color=None, kelvin=None):
        body = {}
        if on is not None:
            body["on"] = {"value": bool(on)}
        if level is not None:
            body["brightness"] = {"value": max(1, round(level * 100)), **({"duration": max(1, round(light["fade"] / 1000))} if light.get("fade") else {})}
        if color is not None:
            h, s, _ = colorsys.rgb_to_hsv(*(c / 255 for c in color))
            body.update(hue={"value": round(h * 360)}, sat={"value": round(s * 100)})
        if kelvin is not None:
            body["ct"] = {"value": max(1200, min(6500, kelvin))}
        if (color is not None or kelvin is not None) and not light.get("soft"):
            body["on"] = {"value": True}
        await self._put(light, "state", body)

    async def paint(self, light, colors, level=None, fade=0, glow=1):
        frames = "".join(f" {panel} 1 {r} {g} {b} 0 {round(fade / 100)}" for panel, (r, g, b) in zip(light["extra"]["panels"], colors))
        await self._put(light, "effects", {"write": {"command": "display", "animType": "static", "animData": f"{len(colors)}{frames}", "loop": False, "palette": []}})
        self.painted[light["address"]] = [tuple(c) for c in colors]

    async def restore(self, light, kept):
        await self.paint(light, kept)

    async def play(self, light, effect, speed=1):
        await self._put(light, "effects", {"select": light["extra"]["scenes"][effect]})

    async def _put(self, light, path, body):
        async with self.plugin.http.put(f"{light['extra']['base']}/{path}", json=body, timeout=TIMEOUT) as r:
            r.raise_for_status()


def seal(data):
    out, key = bytearray(), 171
    for byte in data:
        key ^= byte
        out.append(key)
    return bytes(out)


def unseal(data):
    return bytes(a ^ b for a, b in zip(data, bytes([171]) + data))


class Kasa:
    SERVICE = "smartlife.iot.smartbulb.lightingservice"

    def __init__(self):
        self.scanned = -math.inf

    async def poll(self, plugin, addresses, known):
        ask = seal(b'{"system":{"get_sysinfo":{}}}')
        targets = list(dict.fromkeys([(ip, KASA_PORT) for ip in known] + [host_port(a, KASA_PORT) for a in addresses]))
        broadcast = time.monotonic() - self.scanned > SCAN_EVERY
        if broadcast:
            self.scanned = time.monotonic()
        heard, direct = await asyncio.gather(scan(ask, KASA_PORT, fallback=KASA_SCAN) if broadcast else asyncio.sleep(0, []),
                                             exchange([(ask, t) for t in targets], expect=len(targets)))
        out = {}
        for data, ip in heard + direct:
            info = (decode(unseal(data)).get("system") or {}).get("get_sysinfo") or {}
            s = info.get("light_state")
            if not s or not info.get("deviceId"):
                continue
            on = bool(s.get("on_off"))
            s = s if on else s.get("dft_on_state") or {}
            out[f"kasa-{slug(info['deviceId'])[-12:]}"] = {
                "name": str(info.get("alias") or "Kasa"), "address": ip, "model": str(info.get("model") or ""), "color": bool(info.get("is_color")),
                "white": bool(info.get("is_variable_color_temp")), "extra": {"strip": True} if info.get("length") else {},
                "state": {"on": on, "level": max(0, min(100, s.get("brightness") or 0)) / 100, **shade_of(s.get("color_temp"), s.get("hue"), s.get("saturation"))}}
        return out

    async def send(self, light, on=None, level=None, color=None, kelvin=None):
        look = tplink(level, color, kelvin)
        state = {**({} if light.get("soft") else {"on_off": int(on is not False)}), "ignore_default": int(on is False or bool(look)), **look, **({"transition_period": light["fade"]} if light.get("fade") else {})}
        service, method = ("smartlife.iot.lightStrip", "set_light_state") if light["extra"].get("strip") else (self.SERVICE, "transition_light_state")
        await exchange([(seal(json.dumps({service: {method: state}}).encode()), (light["address"], KASA_PORT))], wait=False)


def tplink(level, color, kelvin):
    out = {}
    if level is not None:
        out["brightness"] = max(1, round(level * 100))
    if color is not None:
        h, s, _ = colorsys.rgb_to_hsv(*(c / 255 for c in color))
        out.update(hue=round(h * 360) % 360, saturation=round(s * 100), color_temp=0)
    if kelvin is not None:
        out["color_temp"] = max(2500, min(6500, kelvin))
    return out


def sha(*parts):
    return hashlib.sha256(b"".join(parts)).digest()


class Klap:
    """The encrypted session of one Tapo device, opened with the hash of the account it is linked to."""

    def __init__(self, http, address, account):
        self.http, self.base, self.account = http, f"http://{address}/app", account
        self.key = self.cookie = None
        self.lock = asyncio.Lock()

    async def _post(self, path, body):
        headers = {"Cookie": self.cookie} if self.cookie else {}
        async with self.http.post(f"{self.base}/{path}", data=body, headers=headers, timeout=TIMEOUT) as r:
            if m := re.search(r"TP_SESSIONID=[^;]+", " ".join(r.headers.getall("Set-Cookie", []))):
                self.cookie = m[0]
            return r.status, await r.read()

    async def _open(self):
        self.key = self.cookie = None
        mine = secrets.token_bytes(16)
        status, answer = await self._post("handshake1", mine)
        if status != 200 or len(answer) != 48:
            raise ConnectionError("no KLAP handshake")
        theirs = answer[:16]
        if not hmac.compare_digest(answer[16:], sha(mine, theirs, self.account)):
            raise PermissionError("another account")
        status, _ = await self._post("handshake2", sha(theirs, mine, self.account))
        if status != 200:
            raise ConnectionError("KLAP handshake refused")
        seeds = mine + theirs + self.account
        iv = sha(b"iv", seeds)
        self.key, self.iv, self.sign = sha(b"lsk", seeds)[:16], iv[:12], sha(b"ldk", seeds)[:28]
        self.seq = int.from_bytes(iv[-4:], "big", signed=True)

    async def call(self, method, params=None):
        from cryptography.hazmat.primitives import padding
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

        body = json.dumps({"method": method, "request_time_milis": round(time.time() * 1000), **({"params": params} if params else {})}).encode()
        async with self.lock:
            for again in (True, False):
                if not self.key:
                    await self._open()
                self.seq = (self.seq + 1 + 2 ** 31) % 2 ** 32 - 2 ** 31
                seq = struct.pack(">i", self.seq)
                cipher = Cipher(algorithms.AES(self.key), modes.CBC(self.iv + seq))
                padder, sealer = padding.PKCS7(128).padder(), cipher.encryptor()
                sealed = sealer.update(padder.update(body) + padder.finalize()) + sealer.finalize()
                try:
                    status, answer = await self._post(f"request?seq={self.seq}", sha(self.sign, seq, sealed) + sealed)
                except BaseException:
                    self.key = None
                    raise
                if status == 200:
                    break
                self.key = None
                if not again:
                    raise ConnectionError(f"Tapo answered {status}")
            if not hmac.compare_digest(answer[:32], sha(self.sign, seq, answer[32:])):
                raise ConnectionError("unsigned answer")
            opener, unpadder = cipher.decryptor(), padding.PKCS7(128).unpadder()
            plain = unpadder.update(opener.update(answer[32:]) + opener.finalize()) + unpadder.finalize()
        out = json.loads(plain)
        if out.get("error_code"):
            raise ConnectionError(f"Tapo error {out['error_code']}")
        return out.get("result") or {}


class Tapo:
    RULES = {"party": ("L1", "Party"), "relax": ("L2", "Relax")}

    def __init__(self, plugin):
        self.plugin = plugin
        self.scanned = -math.inf
        self.seen, self.sessions = {}, {}
        self.refused, self.old = set(), set()

    def reset(self):
        self.sessions = {}
        self.refused = set()

    def _account(self):
        email, password = (str(self.plugin.config.get(k) or "") for k in ("tapo_email", "tapo_password"))
        return sha(hashlib.sha1(email.strip().encode()).digest(), hashlib.sha1(password.encode()).digest()) if email.strip() and password else None

    async def poll(self, plugin, addresses, known):
        if time.monotonic() - self.scanned > SCAN_EVERY:
            self.scanned = time.monotonic()
            port = TAPO_SCAN[0][1]
            found = await scan(TAPO_ASK, port, fallback=TAPO_SCAN) + await exchange([(TAPO_ASK, (host_port(a, port)[0], port)) for a in addresses], expect=len(addresses))
            for data, ip in found:
                info = decode(data[16:]).get("result") or {}
                how = info.get("mgt_encrypt_schm") or {}
                if "BULB" in str(info.get("device_type")) and 0 < whole(how.get("http_port") or 80) < 65536 and (ip in self.seen or len(self.seen) < MOST):
                    (self.old.discard if how.get("encrypt_type") == "KLAP" else self.old.add)(ip)
                    self.seen[ip] = whole(how.get("http_port") or 80)
        if not self._account():
            return {}
        found = await asyncio.gather(*(self._read(ip) for ip in self.seen if ip not in self.refused and ip not in self.old))
        return dict(item for item in found if item)

    def session(self, ip):
        if ip not in self.sessions:
            self.sessions[ip] = Klap(self.plugin.http, f"{ip}:{self.seen.get(ip, 80)}", self._account())
        return self.sessions[ip]

    async def _read(self, ip):
        try:
            info = await self.session(ip).call("get_device_info")
        except PermissionError:
            # A wrong password is not tried again until it changes.
            self.refused.add(ip)
            return None
        except BAD:
            return None
        name = str(info.get("nickname") or "")
        with contextlib.suppress(ValueError):
            name = base64.b64decode(name, validate=True).decode()
        heat = info.get("color_temp_range") or [0, 0]
        ruled = "dynamic_light_effect_enable" in info
        rule = next((k for k, (rule, _) in self.RULES.items() if info.get("dynamic_light_effect_enable") and info.get("dynamic_light_effect_id") == rule), "")
        return f"tapo-{slug(info.get('device_id') or ip)[-12:]}", {
            "name": name or f"Tapo {info.get('model') or ''}".strip(), "address": ip, "model": str(info.get("model") or ""), "color": "hue" in info,
            "white": heat[0] != heat[-1], "extra": {"ruled": ruled}, "effects": {k: name for k, (_, name) in self.RULES.items()} if ruled else {},
            "state": {"on": bool(info.get("device_on")), "level": max(0, min(100, info.get("brightness") or 0)) / 100, "effect": rule,
                      **shade_of(info.get("color_temp"), info.get("hue"), info.get("saturation"))}}

    async def send(self, light, on=None, level=None, color=None, kelvin=None):
        session = self.session(light["address"])
        if (light.get("state") or {}).get("effect") and (color is not None or kelvin is not None):
            await session.call("set_dynamic_light_effect_rule_enable", {"enable": False})
        await session.call("set_device_info", {**({} if light.get("soft") else {"device_on": on is not False}), **tplink(level, color, kelvin)})

    async def play(self, light, effect, speed=1):
        await self.send(light, on=True)
        await self.session(light["address"]).call("set_dynamic_light_effect_rule_enable", {"enable": True, "id": self.RULES[effect][0]})


class Yeelight:
    PROPS = ["power", "bright", "rgb", "ct", "color_mode", "hue", "sat", "name"]

    def __init__(self):
        self.scanned = -math.inf
        self.seen = {}

    async def poll(self, plugin, addresses, known):
        if time.monotonic() - self.scanned > SCAN_EVERY:
            self.scanned = time.monotonic()
            group, port = YEELIGHT_SCAN[0]
            ask = f'M-SEARCH * HTTP/1.1\r\nHOST: {group}:{port}\r\nMAN: "ssdp:discover"\r\nST: wifi_bulb\r\n\r\n'.encode()
            for data, ip in await scan(ask, port, group=group, fallback=YEELIGHT_SCAN):
                text = data.decode("utf-8", "replace")
                head = {k.strip().lower(): v.strip() for k, _, v in (line.partition(":") for line in text.splitlines())}
                # Its own address, not the one it writes: an answer must not send DashHub elsewhere.
                place = re.search(r"yeelight://[\d.]+:(\d{1,5})", text)
                if place and (len(self.seen) < MOST or f"{ip}:{place[1]}" in self.seen):
                    self.seen[f"{ip}:{place[1]}"] = {"id": head.get("id", ""), "model": head.get("model", "")}
            tried = [a for a in (":".join(map(str, host_port(a, YEELIGHT_PORT))) for a in addresses) if a not in self.seen]
            for address, answer in zip(tried, await asyncio.gather(*(self._ask(a, ["get_prop", ["power"]]) for a in tried), return_exceptions=True)):
                if isinstance(answer, list):
                    self.seen[address] = {"id": address, "model": ""}
        found = await asyncio.gather(*(self._read(a, info) for a, info in self.seen.items()))
        return dict(item for item in found if item)

    async def _ask(self, address, *commands):
        host, port = host_port(address, YEELIGHT_PORT)
        reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), 2)
        try:
            for n, (method, params) in enumerate(commands, 1):
                writer.write(json.dumps({"id": n, "method": method, "params": params}).encode() + b"\r\n")
            answer = {}
            while answer.get("id") != len(commands):
                line = await asyncio.wait_for(reader.readline(), 2)
                if not line:
                    raise ConnectionError("Yeelight hung up")
                answer = decode(line)
                if answer.get("error"):
                    raise ConnectionError(str(answer["error"]))
            return answer.get("result")
        finally:
            writer.close()

    async def _read(self, address, info):
        try:
            power, bright, color, heat, mode, hue, sat, name = await self._ask(address, ["get_prop", self.PROPS])
        except BAD:
            return None
        shade = shade_of(whole(heat) if mode == "2" else 0, whole(hue), whole(sat)) if mode != "1" else {"look": f"#{whole(color):06x}"}
        return f"yeelight-{slug(info['id'])}", {
            "name": name or f"Yeelight {info['model']}".strip(), "address": address, "model": info["model"], "color": bool(color), "white": bool(heat), "extra": info,
            "state": {"on": power == "on", "level": max(0, min(100, whole(bright))) / 100, **shade}}

    async def send(self, light, on=None, level=None, color=None, kelvin=None):
        smooth = ["smooth", max(30, light.get("fade") or 300)]
        # A bulb that is off refuses a color, so a soft order can't light it.
        commands = [] if light.get("soft") else [["set_power", ["off" if on is False else "on", *smooth]]]
        if level is not None:
            commands.append(["set_bright", [max(1, round(level * 100)), *smooth]])
        if color is not None:
            commands.append(["set_rgb", [max(1, color[0] << 16 | color[1] << 8 | color[2]), *smooth]])
        if kelvin is not None:
            commands.append(["set_ct_abx", [max(1700, min(6500, kelvin)), *smooth]])
        await self._ask(light["address"], *commands)

    async def flow(self, light, effect, speed, level):
        # The bulb takes 60 commands a minute, so it plays the effect by itself.
        move, steps = effects.MOVING[effect], effects.PALETTES[effect]
        hold = max(300, round(move["step"] * 1000 / speed))
        bright = max(1, round(level * 100))
        frames = []
        for r, g, b in steps:
            frames += [50, 1, r << 16 | g << 8 | b, bright, max(50, hold - 50), 7, 0, 0] if move["style"] == "blink" else [hold, 1, r << 16 | g << 8 | b, bright]
        await self._ask(light["address"], ["set_power", ["on", "smooth", 300]], ["start_cf", [0, 1, ",".join(map(str, frames))]])

    async def halt(self, light):
        await self._ask(light["address"], ["stop_cf", []])

    async def flash(self, light, color, times):
        # Action 0: the bulb takes back its own color at the end.
        shade = "1," + str(max(1, color[0] << 16 | color[1] << 8 | color[2])) if light["color"] else "2,4000"
        frames = f"50,{shade},100,450,7,0,0,50,{shade},1,450,7,0,0"
        await self._ask(light["address"], ["set_power", ["on", "smooth", 30]], ["start_cf", [times * 4, 0, frames]])


class Twinkly:
    def __init__(self, plugin):
        self.plugin = plugin
        self.scanned = -math.inf
        self.seen, self.tokens, self.modes, self.about = set(), {}, {}, {}

    async def poll(self, plugin, addresses, known):
        if time.monotonic() - self.scanned > SCAN_EVERY:
            self.scanned = time.monotonic()
            port = TWINKLY_SCAN[0][1]
            ask = b"\x01discover"
            found = await scan(ask, port, fallback=TWINKLY_SCAN) + await exchange([(ask, (host_port(a, port)[0], port)) for a in addresses], expect=len(addresses))
            self.seen |= {ip for data, ip in found if data[4:6] == b"OK"}
        found = await asyncio.gather(*(self._read(ip) for ip in self.seen))
        return dict(item for item in found if item)

    async def _call(self, ip, path, body=None):
        base = f"http://{ip}:{TWINKLY_PORT}/xled/v1"
        for again in (True, False):
            if ip not in self.tokens:
                async with self.plugin.http.post(f"{base}/login", json={"challenge": base64.b64encode(secrets.token_bytes(32)).decode()}, timeout=TIMEOUT) as r:
                    r.raise_for_status()
                    login = await r.json(content_type=None)
                token = {"X-Auth-Token": login["authentication_token"]}
                async with self.plugin.http.post(f"{base}/verify", json={"challenge-response": login["challenge-response"]}, headers=token, timeout=TIMEOUT) as r:
                    r.raise_for_status()
                self.tokens[ip] = token
            async with self.plugin.http.request("GET" if body is None else "POST", f"{base}/{path}", json=body, headers=self.tokens[ip], timeout=TIMEOUT) as r:
                if r.status == 401 and again:
                    del self.tokens[ip]
                    continue
                r.raise_for_status()
                out = await r.json(content_type=None)
                if out.get("code", 1000) != 1000:
                    raise ConnectionError(f"Twinkly answered {out['code']}")
                return out

    async def _read(self, ip):
        try:
            if ip not in self.about:
                self.about[ip] = await self._call(ip, "gestalt"), (await self._call(ip, "led/effects")).get("effects_number") or 0
            info, count = self.about[ip]
            mode = (await self._call(ip, "led/mode")).get("mode")
            bright = await self._call(ip, "led/out/brightness")
            shade = await self._call(ip, "led/color") if mode == "color" else {}
            current = (await self._call(ip, "led/effects/current")).get("effect_id") if mode == "effect" else None
        except BAD:
            return None
        if mode != "off":
            self.modes[ip] = mode
        own = {"movie": self.plugin.t("lights.twinkly_movie"), **{f"effect-{n}": self.plugin.t("lights.twinkly_effect", n=n + 1) for n in range(min(whole(count), 40))}}
        level = whole(bright.get("value")) if bright.get("mode") == "enabled" else 100
        return f"twinkly-{slug(info.get('mac') or info.get('hw_id') or ip)}", {
            "name": str(info.get("device_name") or "Twinkly"), "address": ip, "model": str(info.get("product_code") or ""), "color": True, "white": False,
            "extra": {}, "effects": own,
            "state": {"on": mode != "off", "level": max(0, min(100, level)) / 100, **({"kept": mode} if mode in ("playlist", "demo") else {}), "effect": "movie" if mode == "movie" else f"effect-{current}" if mode == "effect" else "",
                      **({"look": tint([whole(shade.get(k)) for k in ("red", "green", "blue")])} if shade else {})}}

    async def send(self, light, on=None, level=None, color=None, kelvin=None):
        ip = light["address"]
        if level is not None:
            await self._call(ip, "led/out/brightness", {"mode": "enabled", "type": "A", "value": max(1, round(level * 100))})
        if color is not None:
            await self._call(ip, "led/color", dict(zip(("red", "green", "blue"), color)))
        state = light.get("state") or {}
        if light.get("soft") and color is not None and self.modes.get(ip) == "color":
            return
        if on is False or color is not None or on or (level is not None and not state.get("on")):
            await self._call(ip, "led/mode", {"mode": "off" if on is False else "color" if color is not None else self.modes.get(ip) or "movie"})
            if color is not None:
                self.modes[ip] = "color"

    async def restore(self, light, kept):
        await self._call(light["address"], "led/mode", {"mode": kept})

    async def play(self, light, effect, speed=1):
        ip = light["address"]
        if effect == "movie":
            return await self._call(ip, "led/mode", {"mode": "movie"})
        n = int(effect.rpartition("-")[2])
        await self._call(ip, "led/effects/current", {"effect_id": n})
        await self._call(ip, "led/mode", {"mode": "effect", "effect_id": n})


def strings(body, at, count):
    out = []
    for _ in range(count):
        (n,) = struct.unpack_from("<H", body, at)
        out.append(body[at + 2:at + 2 + n].rstrip(b"\0").decode("utf-8", "replace"))
        at += 2 + n
    return out, at


def controller(body):
    names, at = strings(body, 8, 5)
    modes, active = struct.unpack_from("<Hi", body, at)
    at += 6
    found, mode = {}, None
    for i in range(modes):
        start = at
        (name,), at = strings(body, at, 1)
        flags = struct.unpack_from("<I", body, at + 4)[0]
        at += 36
        (per_led, n) = struct.unpack_from("<IH", body, at - 4)
        at += 2 + 4 * n
        found[slug(name)] = {"name": name, "index": i, "data": body[start:at], "per_led": per_led == 1, "flags": flags, "settings": at - 38 - 4 * n - start}
        if i == active:
            mode = slug(name)
    (count,) = struct.unpack_from("<H", body, at)
    at += 2
    places, zones = [], {}
    for i in range(count):
        (name,), at = strings(body, at, 1)
        leds, matrix = struct.unpack_from("<IH", body, at + 12)
        at += 18
        spots = [(n + 0.5) / leds for n in range(min(leds, 4096))]
        if matrix >= 8:
            high, wide = struct.unpack_from("<II", body, at)
            for cell, led in enumerate(struct.unpack_from(f"<{min(high * wide, (matrix - 8) // 4)}I", body, at + 8)):
                if led < len(spots):
                    spots[led] = (cell % wide + 0.5) / wide
        at += matrix
        zones[f"{i}-{slug(name)}"] = [name, list(range(len(places), len(places) + len(spots)))]
        places += spots
    (leds,) = struct.unpack_from("<H", body, at)
    at += 2
    for _ in range(leds):
        _, at = strings(body, at, 1)
        at += 4
    (n,) = struct.unpack_from("<H", body, at)
    colors = [(c & 255, c >> 8 & 255, c >> 16 & 255) for c in struct.unpack_from(f"<{n}I", body, at + 2)]
    places = (places + [0.5] * n)[:n]
    zones = {k: [name, [i for i in spots if i < n]] for k, (name, spots) in zones.items() if spots and spots[0] < n}
    return names[0], colors, found, mode, places, zones if len(zones) > 1 else {}


class OpenRGB:
    # Not effects: they show the colors a program or the user sets.
    PLAIN = {"direct", "custom", "static", "off"}
    COUNT, DATA, VERSION, NAME, CHANGED, PROFILES, LOAD, UPDATE, CUSTOM, MODE = 0, 1, 40, 50, 100, 150, 152, 1050, 1100, 1101
    HAS_SPEED, SAVED_BY_HAND = 1, 1 << 8
    SAVE_EVERY = 10
    # Since 1.0, a reading right after an order may still show what was there before.
    SETTLE = 2

    def __init__(self):
        self.stream = self.ears = self.waiting = None
        self.lock = asyncio.Lock()
        self.moved, self.away = True, -math.inf
        self.index, self.full, self.drawn, self.hoped = {}, {}, {}, {}
        self.wrote, self.later, self.turns = {}, {}, {}

    async def close(self):
        late, self.later = self.later, {}
        for task, _ in late.values():
            task.cancel()
        if late:
            with contextlib.suppress(*BAD):
                async with asyncio.timeout(2):
                    for _, write in late.values():
                        await write()
        if self.ears:
            self.ears.cancel()
        self._hang_up()

    def _hang_up(self):
        if self.stream:
            self.stream.close()
        self.stream = None
        if self.waiting and not self.waiting[1].done():
            self.waiting[1].set_exception(ConnectionError("OpenRGB hung up"))

    async def _listen(self, reader, writer):
        try:
            while True:
                magic, _, kind, size = struct.unpack("<4sIII", await reader.readexactly(16))
                if magic != b"ORGB" or size > 1 << 24:
                    raise ValueError("not OpenRGB")
                body = await reader.readexactly(size)
                if kind == self.CHANGED:
                    self.moved = True
                elif self.waiting and self.waiting[0] == kind and not self.waiting[1].done():
                    self.waiting[1].set_result(body)
        except (OSError, EOFError, ValueError):
            pass
        finally:
            if self.stream is writer:
                self._hang_up()

    async def _send(self, kind, index=0, data=b"", reply=None):
        host, port = host_port(self.address, OPENRGB_PORT)
        if not self.stream:
            try:
                # Windows takes 2 seconds to say that nothing listens on this PC.
                reader, self.stream = await asyncio.wait_for(asyncio.open_connection(host, port), 0.5 if host in ("127.0.0.1", "localhost", "::1") else 3)
            except OSError:
                self.away = time.monotonic()
                raise
            self.moved = True
            self.ears = asyncio.create_task(self._listen(reader, self.stream))
            self.stream.write(struct.pack("<4sIII", b"ORGB", 0, self.NAME, 8) + b"DashHub\0")
        if reply is not None:
            self.waiting = (reply, asyncio.get_running_loop().create_future())
        try:
            self.stream.write(struct.pack("<4sIII", b"ORGB", index, kind, len(data)) + data)
            # Not wait_for: on Python 3.11 it can swallow the cancellation that stops an effect.
            async with asyncio.timeout(3):
                await self.stream.drain()
                return await self.waiting[1] if reply is not None else None
        except (OSError, asyncio.TimeoutError, AttributeError) as e:
            self._hang_up()
            raise ConnectionError("OpenRGB isn't answering") from e
        except asyncio.CancelledError:
            # The answer still to come would pass for the answer to the next question.
            if reply is not None:
                self._hang_up()
            raise
        finally:
            self.waiting = None

    async def _devices(self):
        """Every device, under a name that stays the same when OpenRGB changes their numbers."""
        self.moved = False
        (count,) = struct.unpack("<I", await self._send(self.COUNT, reply=self.COUNT))
        out = {}
        for index in range(min(count, 64)):
            found = controller(await self._send(self.DATA, index, reply=self.DATA))
            key = f"openrgb-{slug(found[0])}"
            while key in out:
                key += "-2"
            out[key] = (index, found)
        self.index = {key: index for key, (index, _) in out.items()}
        return out

    async def _at(self, key):
        if self.moved or not self.stream:
            await self._devices()
        if key not in self.index:
            raise ConnectionError("this device left OpenRGB")
        return self.index[key]

    async def _profiles(self):
        body = await self._send(self.PROFILES, reply=self.PROFILES)
        return strings(body, 6, struct.unpack_from("<H", body, 4)[0])[0]

    async def profiles(self, plugin):
        self.address = plugin.config.get("openrgb") or "127.0.0.1"
        async with self.lock:
            return await self._profiles()

    async def load(self, plugin, name):
        self.address = plugin.config.get("openrgb") or "127.0.0.1"
        async with self.lock:
            if name not in await self._profiles():
                return False
            (version,) = struct.unpack("<I", await self._send(self.VERSION, data=struct.pack("<I", 0), reply=self.VERSION))
            await self._send(self.LOAD, data=name.encode() + b"\0")
            self.drawn, self.hoped = {}, {}
            for key in self.index:
                self._turn(key)
            if version >= 6:
                return True
            # Before 1.0, OpenRGB loads the effect of each device but only sends it the colors: the client has to apply the effect.
            devices = await self._devices()
        for key, (_, (_, colors, modes, active, *_)) in devices.items():
            if active in modes:
                await self._sparing(key, modes[active], lambda key=key, mode=modes[active], colors=colors: self._apply(key, mode, colors))
        return True

    def _turn(self, key):
        """The number of a new order: whatever still runs for an older one stops."""
        if later := self.later.pop(key, None):
            later[0].cancel()
        self.turns[key] = self.turns.get(key, 0) + 1
        return self.turns[key]

    async def _sparing(self, key, mode, write):
        """Most modes may be saved in the memory of the device, which wears out: one order every 10 seconds, the last one wins."""
        self._turn(key)
        if mode and (slug(mode["name"]) == "direct" or mode["flags"] & self.SAVED_BY_HAND):
            return await write()
        wait = self.wrote.get(key, -math.inf) + self.SAVE_EVERY - time.monotonic()
        if wait > 0:
            self.later[key] = asyncio.create_task(self._write_later(key, wait, write)), write
            return None
        self.wrote[key] = time.monotonic()
        return await write()

    async def _write_later(self, key, wait, write):
        await asyncio.sleep(wait)
        self.later.pop(key, None)
        self.wrote[key] = time.monotonic()
        with contextlib.suppress(*BAD):
            await write()

    async def _apply(self, key, mode, colors=()):
        async with self.lock:
            index = await self._at(key)
            await self._send(self.MODE, index, struct.pack("<Ii", 8 + len(mode["data"]), mode["index"]) + mode["data"])
            if mode["per_led"] and colors:
                await self._leds(index, colors)

    async def _leds(self, index, colors):
        leds = b"".join(struct.pack("<I", r | g << 8 | b << 16) for r, g, b in colors)
        await self._send(self.UPDATE, index, struct.pack("<IH", 6 + len(leds), len(colors)) + leds)

    async def play(self, light, effect, speed=1):
        key, mode = light["key"], light["extra"]["modes"][effect]
        if speed != 1 and mode["flags"] & self.HAS_SPEED:
            at = mode["settings"]
            slowest, fastest = struct.unpack_from("<II", mode["data"], at + 8)
            pace = struct.pack("<I", round(slowest + (fastest - slowest) * (0.15 if speed < 1 else 0.9)))
            mode = {**mode, "data": mode["data"][:at + 24] + pace + mode["data"][at + 28:]}
        self.drawn.pop(key, None)
        await self._sparing(key, mode, lambda: self._apply(key, mode, []))
        self.hoped[key] = (time.monotonic(), {"on": True, "level": 1.0, "effect": effect})

    async def paint(self, light, colors, level=None, fade=0, glow=1):
        """Colors LED by LED. Only for a device with a Direct mode, which never saves them."""
        key, state = light["key"], light["state"]
        before, was = self.drawn.get(key) or ([tuple(self.full.get(key) or (0, 0, 0))] * len(colors), state["level"] if state["on"] else 0)
        level = level if level is not None else was or 1
        steps, turn = max(1, fade // 80), self._turn(key)
        for step in range(1, steps + 1):
            part = step / steps
            shown = [tuple(round(x * was + (y * level * glow - x * was) * part) for x, y in zip(a, b)) for a, b in zip(before, colors)]
            async with self.lock:
                index = await self._at(key)
                if self.turns[key] != turn:
                    return
                if key not in self.drawn:
                    await self._send(self.CUSTOM, index)
                self.drawn[key] = (colors, level)
                await self._leds(index, shown)
            if step < steps:
                await asyncio.sleep(0.08)

    async def poll(self, plugin, addresses, known):
        self.address = plugin.config.get("openrgb") or "127.0.0.1"
        if not self.stream and time.monotonic() - self.away < SCAN_EVERY:
            raise ConnectionError("OpenRGB isn't running")
        async with self.lock:
            devices = await self._devices()
        out = {}
        for key, (_, (name, colors, modes, active, places, zones)) in devices.items():
            top = max((max(c) for c in colors), default=0)
            own = active if active in modes and active not in self.PLAIN else ""
            if key in self.drawn and (own or active == "static"):
                del self.drawn[key]
            if key in self.drawn:
                painted, level = self.drawn[key]
                state = {"on": level > 0, "level": level, "effect": "", "looks": sample([tint(c) for c in painted])}
            else:
                if top:
                    self.full[key] = [round(c * 255 / top) for c in max(colors, key=max)]
                state = {"on": top > 0 or bool(own), "level": round(top / 255, 3) or float(bool(own)), "effect": own}
                if top and len(set(colors)) > 1:
                    state["looks"] = sample([tint(c * 255 / top for c in color) for color in colors])
            if key in self.full:
                state["look"] = tint(self.full[key])
            hoped = self.hoped.get(key)
            if hoped and time.monotonic() - hoped[0] < self.SETTLE:
                state.update(hoped[1])
            out[key] = {"name": name, "address": self.address, "color": True, "white": False, "live": "direct" in modes and bool(colors),
                        "extra": {"leds": len(colors), "modes": modes}, "effects": {k: m["name"] for k, m in modes.items() if k not in self.PLAIN},
                        **({"places": places, "zones": zones} if "direct" in modes and len(colors) > 1 else {}),
                        "state": {**state, "kept": {"mode": modes.get(active), "colors": colors}}}
        return out

    async def send(self, light, on=None, level=None, color=None, kelvin=None):
        key, extra = light["key"], light["extra"]
        state = light.get("state") or {}
        if level is None:
            level = 0 if on is False else state["level"] if state.get("on") else 1
        if color is None and key in self.drawn:
            return await self.paint(light, self.drawn[key][0], level)
        color = list(color or self.full.get(key) or [255, 255, 255])
        if light.get("fade") and light.get("live"):
            await self.paint(light, [tuple(color)] * extra["leds"], level, light["fade"])
            self.full[key] = color
            return None
        self.full[key] = color
        self.drawn.pop(key, None)

        async def write():
            async with self.lock:
                index = await self._at(key)
                await self._send(self.CUSTOM, index)
                await self._leds(index, [tuple(round(c * level) for c in color)] * extra["leds"])

        await self._sparing(key, extra["modes"].get("direct"), write)
        self.hoped[key] = (time.monotonic(), {"on": level > 0, "level": level, "effect": "", "look": tint(color), "looks": None})

    async def restore(self, light, kept):
        key, mode = light["key"], kept["mode"]
        self.drawn.pop(key, None)
        self.hoped.pop(key, None)
        if mode:
            await self._sparing(key, mode, lambda: self._apply(key, mode, kept["colors"]))
        return True


class Guest:
    """The lights of another DashHub extension, seen as one more brand."""

    own_level = True

    def __init__(self, plugin, brand):
        self.plugin, self.brand = plugin, brand

    @property
    def other(self):
        found = getattr(self.plugin.host, "plugins", {}).get(self.brand)
        return found if found and hasattr(found, "lamps") and self.plugin.host.enabled(found) else None

    async def poll(self, plugin, addresses, known):
        out = {}
        for lamp, info in (self.other.lamps() if self.other else {}).items():
            state = info["state"]
            if state:
                look = {} if "look" in state else shade_of(state.pop("kelvin", 0), state.pop("hue", 0), state.pop("saturation", 0))
                state = {"on": state["on"], "level": state["level"], "look": state.get("look") or "", **look, "kept": state.get("kept")}
            out[f"{self.brand}-{lamp}"] = {"name": info["name"], "address": "", "color": info["color"], "white": info["white"], "extra": {"lamp": lamp}, "state": state,
                                           **({"leds": info["leds"]} if info.get("leds", 0) > 1 else {})}
        return out

    async def paint(self, light, colors, level=None, fade=0, glow=1):
        await self._there().paint_lamp(light["extra"]["lamp"], colors)

    def _there(self):
        if not self.other:
            raise ConnectionError(f"{self.brand} is off")
        return self.other

    async def send(self, light, on=None, level=None, color=None, kelvin=None):
        await self._there().set_lamp(light["extra"]["lamp"], fade=light.get("fade") or 0, soft=bool(light.get("soft")), on=on, level=level, color=color, kelvin=kelvin)

    async def restore(self, light, kept):
        await self._there().restore_lamp(light["extra"]["lamp"], kept)


class Lights(Correct, Ambient, Follow, Plugin):
    pace = PACE
    bad = BAD
    id = "lights"
    system = True
    opt_in = True
    name = "lights.name"
    description = "lights.description"
    setup_help = "lights.setup_help"
    icon = "lightbulb"
    interval = 3
    on_demand = True
    keywords = ["Govee", "WiZ", "LIFX", "Nanoleaf", "TP-Link Tapo", "Kasa", "Xiaomi Mi", "Yeelight", "Twinkly", "Lepro", "OpenRGB", "RGB", "LED", "ambilight", "Hue Sync", "Hyperion"]
    settings = [
        field("detected", "lights.detected", kind="devices", url="/p/lights/detected", help="lights.detected_help", rename="lights.rename"),
        field("brands", "lights.brands", kind="multi", default=BRANDS, choices=[
            ["govee", "Govee"], ["wiz", "WiZ"], ["lifx", "LIFX"], ["nanoleaf", "Nanoleaf"], ["tapo", "TP-Link Tapo"], ["kasa", "TP-Link Kasa"],
            ["yeelight", "Xiaomi Yeelight"], ["twinkly", "Twinkly"], ["lepro", "Lepro"], ["openrgb", "OpenRGB"], *([k, v] for k, v in GUESTS.items())], help="lights.brands_help"),
        field("addresses", "lights.addresses", kind="list", help="lights.addresses_help"),
        field("openrgb", "lights.openrgb_address", default="127.0.0.1", help="lights.openrgb_address_help"),
        field("tapo_email", "lights.tapo_email", section="TP-Link Tapo"),
        field("tapo_password", "lights.tapo_password", kind="secret", help="lights.tapo_help"),
        field("lepro_keep", "lights.lepro_keep", kind="bool", default=True, section="Lepro", help="lights.lepro_keep_help"),
        field("screen_monitor", "lights.screen_monitor", kind="remote", url="/p/lights/monitors", default="", section="lights.screen_section"),
        field("screen_layout", "lights.screen_layout", kind="ambient", url="/p/lights/surrounding", help="lights.screen_layout_help"),
        field("screen_rate", "lights.screen_rate", kind="range", default=RATE, min=1, max=FASTEST, step=1, plus="lights.per_second", help="lights.screen_rate_help"),
        field("screen_bars", "lights.screen_bars", kind="bool", default=True, help="lights.screen_bars_help"),
        field("screen_smooth", "lights.screen_smooth", kind="range", default=0.1, min=0, max=1, step=0.05, percent=True, help="lights.screen_smooth_help"),
        field("screen_vivid", "lights.screen_vivid", kind="range", default=1.25, min=0, max=2, step=0.05, percent=True),
        field("screen_least", "lights.screen_least", kind="range", default=0, min=0, max=0.5, step=0.01, percent=True, help="lights.screen_least_help"),
        field("correction", "lights.correction", kind="correction", section="lights.correction_section", help="lights.correction_help"),
    ]
    widgets = [
        dict(type="lights.light", label="lights.one_light", icon="lightbulb", w=4, h=4, may=WIDGET_MAY, fields=[
            {**LIGHT, "default": "all"}, field("title", "lights.widget_title", default="")]),
        dict(type="lights.list", label="lights.list", icon="lightbulb", w=4, h=4, may=WIDGET_MAY, fields=[
            field("title", "lights.widget_title", default=""),
            field("lights", "lights.lights_shown", kind="remote", url="/p/lights/lights?single=1", multi=True)]),
        dict(type="lights.color", label="lights.color_widget", icon="palette", w=6, h=6, may=WIDGET_MAY, keywords=["rgb"], fields=[
            {**LIGHT, "default": "all"}, field("title", "lights.widget_title", default="")]),
        dict(type="lights.effects", label="lights.effects_widget", icon="sparkle", w=6, h=6, may=WIDGET_MAY, keywords=["rgb"], fields=[
            {**LIGHT, "default": "all"}, field("title", "lights.widget_title", default=""),
            field("effects", "lights.effects_shown", kind="remote", url="/p/lights/effects?light={light}", multi=True, help="lights.effects_shown_help"), SPEED]),
        dict(type="lights.profiles", label="lights.profiles_widget", icon="layers", w=4, h=4, may=["lights.openrgb_profile"], section="OpenRGB",
             keywords=["rgb", "profile", "profil"], fields=[field("title", "lights.widget_title", default="")]),
    ]
    presets = [
        button("lights.light_action", "lightbulb", "lights.light", mode="toggle"),
        slider("lights.brightness", "lightbulb", "lights.brightness"),
        button("lights.all_off", "power", "lights.light", light="all", mode="off"),
        button("lights.color_action", "drop", "lights.color", light="all", color="#3478f6"),
        button("lights.effect_action", "sparkle", "lights.effect", light="all", effect="rainbow", speed="normal"),
        button("lights.follow_cover", "music", "lights.follow", light="all", source="cover"),
        button("lights.follow_screen", "monitor", "lights.screen_follow", light="all", mode="toggle", keywords=["ambilight", "hue sync"]),
        button("lights.flash_action", "alert", "lights.flash", light="all", color="#ff3b30", times=3),
        button("lights.profile_action", "layers", "lights.openrgb_profile", keywords=["rgb", "profile", "profil"], section="OpenRGB"),
    ]

    stream_deck_support = {"lights.light": "keys", "lights.list": "keys", "lights.effects": "keys"}

    @property
    def reads(self):
        # Only those already on: naming the others would turn them on, on a DashHub Server.
        found = getattr(self.host, "plugins", {})
        return tuple(b for b in GUESTS if b in found and self.host.enabled(found[b]))

    async def start(self):
        self.lights = {}
        self.missing = []
        self.found = {}
        self.playing, self.before, self.profile = {}, {}, ""
        names = await self.storage.get("names", {})
        self.named = names if isinstance(names, dict) else {}
        self.drivers = {"govee": Govee(), "wiz": Wiz(), "lifx": Lifx(), "nanoleaf": Nanoleaf(self), "tapo": Tapo(self), "kasa": Kasa(),
                        "yeelight": Yeelight(), "twinkly": Twinkly(self), "lepro": Lepro(self), "openrgb": OpenRGB(), **{b: Guest(self, b) for b in GUESTS}}
        self.zc = None
        self.lock = asyncio.Lock()
        self.scanning = False
        self._ambient_start()
        self._correct_start()
        self.publish(self._state())
        self._browse()
        await self.drivers["lepro"].remember()
        await self._follow_start()

    async def stop(self):
        await self._ambient_stop()
        await self._follow_stop()
        for key in list(self.playing):
            self._halt(key)
        await self.drivers["lepro"].close()
        await self.drivers["openrgb"].close()
        if self.zc:
            await self.browser.async_cancel()
            await self.zc.async_close()

    async def configure(self):
        await self.drivers["openrgb"].close()
        self.drivers["tapo"].reset()
        self._browse()

    def _brands(self):
        chosen = self.config.get("brands")
        return [b for b in BRANDS if b in (BRANDS if chosen is None else chosen)]

    def _browse(self):
        if not MDNS or self.zc or "nanoleaf" not in self._brands():
            return
        from zeroconf.asyncio import AsyncServiceBrowser, AsyncZeroconf

        nets = networks()
        for ips in ([n["ip"] for n in nets], [n["ip"] for n in nets if n["kind"] == "lan"], None):
            if ips == []:
                continue
            try:
                self.zc = AsyncZeroconf(**({"interfaces": ips} if ips else {}))
                self.browser = AsyncServiceBrowser(self.zc.zeroconf, NANOLEAF_SERVICE, handlers=[self._seen])
                return
            except Exception as e:
                print(f"lights: mDNS unavailable on {ips or 'the default interface'}: {e!r}", flush=True)
                self.zc = None

    def _seen(self, zeroconf, service_type, name, state_change):
        if state_change.name == "Removed":
            self.found.pop(name, None)
        else:
            self.found[name] = None

    async def _resolve(self):
        for name, address in list(self.found.items()):
            if address is None:
                from zeroconf import IPVersion
                from zeroconf.asyncio import AsyncServiceInfo

                info = AsyncServiceInfo(NANOLEAF_SERVICE, name)
                if await info.async_request(self.zc.zeroconf, 1000) and info.parsed_addresses(IPVersion.V4Only):
                    ip = info.parsed_addresses(IPVersion.V4Only)[0]
                    self.found[name] = ip if info.port == NANOLEAF_PORT else f"{ip}:{info.port}"

    def status(self):
        if self.drivers["nanoleaf"].waiting:
            return self.t("lights.hold_the_nanoleaf_button", address=self.drivers["nanoleaf"].waiting[0])
        tapo = self.drivers["tapo"]
        if tapo.seen and "tapo" in self._brands():
            if not tapo._account():
                return self.t("lights.tapo_needs_account")
            if tapo.refused:
                return self.t("lights.tapo_refused")
            if tapo.old:
                return self.t("lights.tapo_old", address=", ".join(sorted(tapo.old)))
        if self.sight.full:
            return self.t("lights.screen_slow")
        if self.drivers["lepro"].looked and (lost := self.lepro_lost()):
            return self.t("lights.lepro_lost", name=", ".join(lost))
        if self.missing:
            return self.t("lights.isnt_answering", name=", ".join(self.missing))
        return None if self.lights else self.t("lights.no_light_found")

    def lepro_lost(self):
        """The Lepro strips that went silent, or that something here still uses but nobody hears."""
        if "lepro" not in self._brands() or not lepro.supported() or self.drivers["lepro"].released:
            return []
        used = {str(p.get("light")) for p in self._layout() if isinstance(p, dict)} | set(self.rules)
        return [v["name"] for v in self.lights.values() if v["brand"] == "lepro" and not v.get("state")] + \
            [self.named.get(k) or f"Lepro {k[-4:].upper()}" for k in sorted(used) if k.startswith("lepro-") and k not in self.lights]

    def stream_deck(self, w, wide, high):
        kind, s = str(w.get("type")).partition(".")[2], self.host.state.get("lights") or {}
        names, on = s.get("names") or {}, s.get("on") or {}

        def face(k):
            level, look = keyart.part((s.get("brightness") or {}).get(k) or 0) if on[k] else 0, (s.get("looks") or {}).get(k) or [None]
            out = {"t": "icon", "icon": "lightbulb", "foot": (s.get("groups") or {}).get(k) or names.get(k) or k, "off": not on[k],
                   "fill": (look[0] or "on") if on[k] else None}
            return out if on[k] is None else {**out, "do": [{"do": "lights.light", "light": k, "mode": "toggle"}],
                                              "slide": {"at": level, "do": {"do": "lights.set_brightness", "light": k}, "key": "percent", "most": 100}}

        if kind == "list":
            picked = [str(x.get("value") if isinstance(x, dict) else x) for x in w.get("lights") or []]
            keys = [k for k in picked or sorted(names, key=names.get) if k in on]
            return {"faces": [face(k) for k in keys], "more": True} if keys else keyart.away("lightbulb")
        light = w.get("light") or "all"
        if light not in on:
            return keyart.away("lightbulb")
        if kind == "light":
            colors = SWATCHES if (s.get("colors") or {}).get(light) else []
            return {"faces": [face(light), *({"t": "big", "text": "", "fill": c, "do": [{"do": "lights.color", "light": light, "color": c}]} for c in colors)], "more": True}
        if kind != "effects":
            return None
        playing, only = (s.get("playing") or {}).get(light) or {}, [str(x.get("value") if isinstance(x, dict) else x) for x in w.get("effects") or []]
        shown = [e for e in self._effect_choices(light) if (e["value"] in only if only else e["value"] != "stop")]
        return {"faces": [face(light), *({"t": "words", "text": e["label"], "icon": "sparkle", "fill": "on" if playing.get(e["value"]) else None,
                                          "do": [{"do": "lights.effect", "light": light, "effect": "stop" if playing.get(e["value"]) else e["value"],
                                                  "speed": w.get("speed") or "normal"}]} for e in shown)], "more": True}

    def routes(self):
        return [("GET", "lights", self.lights_route), ("GET", "detected", self.detected_route), ("GET", "profiles", self.profiles_route),
                ("GET", "effects", self.effects_route), ("GET", "zones", self.zones_route), ("GET", "sources", self.sources_route),
                ("GET", "monitors", self.monitors_route), ("GET", "surrounding", self.surrounding_route), ("GET", "screen", self.screen_route),
                ("GET", "corrections", self.corrections_route)]

    async def profiles_route(self, _):
        try:
            names = await self.drivers["openrgb"].profiles(self)
        except BAD:
            names = []
        return web.json_response([{"value": n, "label": n} for n in names])

    async def lights_route(self, request):
        spots = request is not None and request.query.get("zones")
        items = [{"value": k, "label": v["name"], "group": NAMES[v["brand"]], "icon": "lightbulb"} for k, v in self.lights.items() if not spots or v.get("places")]
        items.sort(key=lambda i: (BRANDS.index(self.lights[i["value"]]["brand"]), i["label"]))
        several = [] if request is not None and request.query.get("single") else [
            {"value": k, "label": name, "group": self.t("lights.several"), "icon": "group"} for k, name in self._groups().items()]
        return web.json_response(several + items)

    async def zones_route(self, request):
        zones = self.lights.get(request.query.get("light"), {}).get("zones") or {}
        return web.json_response([{"value": "", "label": self.t("lights.whole_light")}, *({"value": k, "label": name} for k, (name, _) in zones.items())])

    async def sources_route(self, request):
        """What a light can follow, ready to press on a screen, with the value it already follows."""
        light = request.query.get("light") or "all"
        members = self._members(light)
        out = [{"value": "off", "label": self.t("lights.follow_nothing"), "icon": "stop"}, {"value": "cover", "label": self.t("lights.follow_cover_short"), "icon": "music"}]
        if any(m.get("live") for m in members):
            out.append({"value": "music", "label": self.t("lights.follow_music"), "icon": "speaker"})
        out.append({"value": "screen", "label": self.t("lights.follow_screen_short"), "icon": "monitor"})
        ready = {"path": "system.cpu", "label": self.t("lights.cpu_load"), "low": 0, "high": 100}, {"path": "system.gpu", "label": self.t("lights.gpu_load"), "low": 0, "high": 100}
        current = self._rule(light)
        if current and current["source"] == "value" and current["path"] not in {r["path"] for r in ready}:
            ready += ({**current, "label": current["path"]},)
        out += [{"value": f"value:{r['path']}", "label": r["label"], "icon": "chart", "look": ["#34c759", "#ffd60a", "#ff3b30"] if "from" not in r else [r["from"], r["to"]],
                 "params": {"source": "value", **{k: r[k] for k in ("path", "low", "high", "from", "to", "gauge") if k in r}}} for r in ready]
        return web.json_response(out)

    async def monitors_route(self, request):
        out = [{"value": "", "label": self.t("lights.main_screen")}]
        try:
            out += [{"value": str(m["monitor"]), "label": self.t("lights.screen_n", n=m["monitor"]), "sub": f"{m['width']} × {m['height']}"} for m in await self.sight.monitors()]
        except Exception:
            await self.sight.close()
        return web.json_response(out)

    async def surrounding_route(self, request):
        """The lights that can go around the screen, with how many LEDs each one has."""
        out = [{"value": k, "label": v["name"], "group": NAMES[v["brand"]], "icon": "lightbulb", "leds": self._leds(v)} for k, v in self.lights.items() if v["color"]]
        return web.json_response(sorted(out, key=lambda i: (-i["leds"], i["label"])))

    async def corrections_route(self, request):
        """The color profiles that come ready made, and the lights that can have one."""
        lights = [{"value": k, "label": v["name"], "leds": self._leds(v), "own": MADE_FOR.get(v["brand"], ""), "on": bool((v.get("state") or {}).get("on"))} for k, v in self.lights.items() if v["color"]]
        return web.json_response({"ready": READY, "lights": sorted(lights, key=lambda i: i["label"])})

    async def screen_route(self, request):
        # It shows what is on the screen, however small.
        if request.get("role") != "admin":
            return web.json_response({"error": "forbidden"}, status=403)
        return web.json_response(self.ambient_view())

    async def effects_route(self, request):
        return web.json_response(self._effect_choices(request.query.get("light") or "all"))

    def _effect_choices(self, light):
        members = self._members(light) or list(self.lights.values())
        out = [{"value": "stop", "label": self.t("lights.effect_stop"), "icon": "stop"}]
        out += [{"value": k, "label": self.t(f"lights.fx_{k}"), "group": self.t("lights.ambiences"), "icon": "sparkle", "look": [v["look"]]}
                for k, v in effects.STILL.items() if "kelvin" in v or any(m["color"] for m in members)]
        if any(self._moves(m) for m in members):
            out += [{"value": k, "label": self.t(f"lights.fx_{k}"), "group": self.t("lights.animated"), "icon": "sparkle", "look": v["look"]} for k, v in effects.MOVING.items()]
        own = {}
        for m in members:
            for k, name in m.get("effects", {}).items():
                own.setdefault((BRANDS.index(m["brand"]), k), name)
        out += [{"value": f"{BRANDS[b]}:{k}", "label": name, "group": NAMES[BRANDS[b]], "icon": "sparkle"} for (b, k), name in sorted(own.items(), key=lambda i: (i[0][0], i[1]))]
        return out

    async def detected_route(self, request):
        if request.query.get("refresh") and not self.scanning and interfaces and interfaces.refresh_allowed(self, request):
            self.scanning = True
            try:
                for brand in ("govee", "wiz", "lifx", "tapo", "kasa", "yeelight", "twinkly", "lepro"):
                    self.drivers[brand].scanned = -math.inf
                self.drivers["openrgb"].away = -math.inf
                self.drivers["lepro"].hurry()
                self.found = dict.fromkeys(self.found)
                with contextlib.suppress(asyncio.TimeoutError):
                    self.publish(await asyncio.wait_for(self.poll(), 6))
                    # Bluetooth is heard, then read, away from the poll.
                    for _ in range(2):
                        if pending := self.drivers["lepro"].pending():
                            await asyncio.wait(pending, timeout=7)
                            self.publish(await asyncio.wait_for(self.poll(), 6))
            finally:
                self.scanning = False
        nets = await asyncio.to_thread(networks)
        devices = []
        for k, v in sorted(self.lights.items(), key=lambda i: (BRANDS.index(i[1]["brand"]), i[1]["name"])):
            if v["brand"] in GUESTS:
                continue
            host = host_port(v["address"], 0)[0]
            devices.append({"id": k, "label": v["name"], "detail": " ".join(x for x in (NAMES[v["brand"]], v.get("model")) if x),
                            "icon": "lightbulb", "address": v["address"], "via": "Bluetooth" if v["brand"] == "lepro" else reached_through(host, nets),
                            "online": bool(v.get("state")), "own_name": v["own_name"]})
        shown = {d["address"] for d in devices} | {host_port(d["address"], 0)[0] for d in devices}
        for a in self._typed():
            if a not in shown and host_port(a, 0)[0] not in shown:
                devices.append({"id": a, "label": a, "detail": self.t("lights.typed"), "icon": "lightbulb", "address": a,
                                "via": reached_through(host_port(a, 0)[0], nets), "online": False})
        return web.json_response({"devices": devices, "scanned": [{"name": n["name"], "ip": n["ip"], "kind": n["kind"]} for n in nets],
                                  "scanning": self.scanning})

    def _typed(self):
        return {str(a).strip() for a in self.config.get("addresses") or [] if str(a).strip()}

    async def poll(self):
        async with self.lock:
            return await self._poll()

    async def _poll(self):
        brands = self._brands()
        typed = self._typed()
        if self.zc:
            await self._resolve()
        known = {b: {v["address"]: v.get("extra") for v in self.lights.values() if v["brand"] == b} for b in brands}
        results = await asyncio.gather(*(self.drivers[b].poll(self, typed, known[b]) for b in brands), return_exceptions=True)
        for b, found in zip(brands, results):
            for k, light in self.lights.items():
                if light["brand"] == b and k not in (found if isinstance(found, dict) else {}):
                    light["state"] = None
            if isinstance(found, dict):
                for k, light in found.items():
                    self.lights[k] = {**light, "brand": b, "key": k, "own_name": light["name"], "name": self.named.get(k) or light["name"]}
                    self._as_asked(self.lights[k])
        self.lights = {k: v for k, v in self.lights.items() if v["brand"] in brands and (v["brand"] not in GUESTS or v.get("state") or self.drivers[v["brand"]].other)}
        for k, light in self.lights.items():
            s = light.get("state") or {}
            if s.get("on") and s.get("look") and not s.get("effect") and k not in self.playing and k not in self.held and k not in self.alerts:
                self.before[k] = self._snapshot(light)
        answered = {v["address"] for v in self.lights.values() if v.get("state")} | set(self.drivers["nanoleaf"].waiting)
        self.missing = [v["name"] for v in self.lights.values() if not v.get("state") and v["brand"] not in GUESTS and v["brand"] != "lepro"] + \
            [a for a in sorted(typed) if a not in answered and host_port(a, 0)[0] not in answered]
        return self._state()

    def _state(self):
        on, level, names, brands, colors, whites, looks, playing, following = {}, {}, {}, {}, {}, {}, {}, {}, {}
        for k, light in self.lights.items():
            s = light.get("state")
            names[k] = light["name"]
            brands[k] = NAMES[light["brand"]]
            colors[k], whites[k] = bool(light.get("color")), "warm" if light.get("white") == "warm" else bool(light.get("white"))
            on[k] = s["on"] if s else None
            level[k] = s["level"] if s else None
            following[k] = self._follows(k)
            effect = self.playing[k]["effect"] if k in self.playing else f"{light['brand']}:{s['effect']}" if s and s.get("effect") else ""
            looks[k] = list(effects.MOVING[effect]["look"]) if effect in effects.MOVING else s.get("looks") or [s["look"]] if s and s.get("look") else []
            playing[k] = {effect: True} if effect else {}
        groups = self._groups()
        for g in groups:
            members = [m["key"] for m in self._members(g) if m.get("state")]
            lit = [k for k in members if on[k]]
            on[g] = bool(lit) if members else None
            level[g] = round(sum(level[k] for k in lit) / len(lit), 3) if lit else 0 if members else None
            looks[g] = list(dict.fromkeys(c for k in lit for c in looks[k]))[:6]
            colors[g], whites[g] = any(colors[k] for k in members), next((w for w in (True, "warm") if w in [whites[k] for k in members]), False)
            shared = [playing[k] for k in lit]
            playing[g] = shared[0] if shared and all(p == shared[0] for p in shared) else {}
            follows = [following[k] for k in members]
            following[g] = follows[0] if follows and all(f == follows[0] for f in follows) else {}
            if self._screened(g):
                following[g] = {**following[g], "screen": True}
        return {"connected": any(light.get("state") for light in self.lights.values()), "on": on, "brightness": level, "names": names, "brands": brands,
                "colors": colors, "whites": whites, "looks": looks, "playing": playing, "following": following, "groups": groups, "profile": self.profile, "strip": not self.drivers["lepro"].released}

    def _follows(self, light):
        rule = self._rule(light)
        return {rule["source"]: True, **({f"value:{rule['path']}": True} if rule["source"] == "value" else {})} if rule else {}

    def _groups(self):
        brands = [m["brand"] for m in self.lights.values()]
        many = {b for b in brands if brands.count(b) > 1} if len(set(brands)) > 1 else set()
        return {"all": self.t("lights.all_lights"), **{f"all-{b}": self.t("lights.all_of_brand", brand=NAMES[b]) for b in BRANDS if b in many}} if self.lights else {}

    def _members(self, light):
        if light in self.lights:
            return [self.lights[light]]
        brand = str(light).removeprefix("all").removeprefix("-")
        return [m for m in self.lights.values() if not brand or m["brand"] == brand] if str(light).startswith("all") else []

    def _light(self, light):
        if light not in self.lights:
            raise ValueError(self.t("lights.pick_a_light"))
        target = self.lights[light]
        if not target.get("state"):
            if target["brand"] == "lepro" and self.drivers["lepro"].released:
                raise ConnectionError(self.t("lights.strip_released", name=target["name"]))
            if target["brand"] == "lepro":
                self.drivers["lepro"].hurry()
                self.refresh()
                raise ConnectionError(self.t("lights.lepro_lost", name=target["name"]))
            raise ConnectionError(self.t("lights.isnt_answering", name=target["name"]))
        return target

    def _targets(self, light, usable=None, refusal=""):
        if light in self.lights or not str(light).startswith("all"):
            targets = [self._light(light)]
        else:
            members = self._members(light)
            targets = [m for m in members if m.get("state")]
            if not targets:
                raise ConnectionError(self.t("lights.isnt_answering", name=self._groups().get(light) or self.t("lights.all_lights")))
        if usable:
            targets = [t for t in targets if usable(t)]
            if not targets:
                raise ValueError(self.t(refusal))
        return targets

    async def _each(self, targets, call):
        """Runs `call` on every light at once. One that doesn't answer never stops the others."""
        async def one(target):
            try:
                await call(target)
            except BAD as e:
                raise ConnectionError(self.t("lights.lepro_lost" if target["brand"] == "lepro" else "lights.isnt_answering", name=target["name"])) from e

        failed = [e for e in await asyncio.gather(*(one(t) for t in targets), return_exceptions=True) if e]
        if failed and len(failed) == len(targets):
            raise failed[0]

    async def _chosen(self, light, usable=None, refusal=""):
        """The lights an order by hand changes, now free of what they were following."""
        return await self._claim(light, self._targets(light, usable, refusal))

    async def _set(self, target, fade=0, **change):
        flashed = self._calm_down(target["key"])
        if flashed and change.get("on") is not False:
            if "color" not in change and "kelvin" not in change:
                return await self._restore(target["key"], {**flashed, "level": change.get("level") or flashed["level"], "on": True}, True)
            if flashed["level"]:
                change.setdefault("level", flashed["level"])
        playing = self._halt(target["key"])
        if target["key"] in self.held:
            self.held[target["key"]]["wish"] = None
        if change.get("on") is False:
            self._rest(target["key"])
        else:
            self.resting.pop(target["key"], None)
        if target["brand"] == "openrgb":
            self.profile = ""
        if playing and playing.get("flow") and target["state"]["on"]:
            await self._driver(target).halt(target)
        await self._driver(target).send({**target, "fade": round(max(0.0, min(10.0, float(fade or 0))) * 1000)}, **change)

    def _halt(self, key):
        playing = self.playing.pop(key, None)
        if playing and playing.get("task"):
            playing["task"].cancel()
            self._wake()
        return playing

    async def _animate(self, key, playing):
        """Plays an effect the light doesn't have itself, until something else is asked of it."""
        brand, began, last = self.lights[key]["brand"], time.monotonic(), None
        fast = bool(self.lights[key].get("live"))
        while self.playing.get(key) is playing:
            light = self.lights.get(key) or {}
            state = light.get("state")
            if key in self.alerts:
                last = None
                await asyncio.sleep(0.2)
                continue
            if state and not fast and not state["on"] and time.monotonic() - began > 10:
                # Someone turned it off with its switch or its app: it stays off.
                self.playing.pop(key, None)
                self._wake()
                return
            wait = FRAME if fast else max(PACE.get(brand, 1), effects.MOVING[playing["effect"]]["step"] / playing["speed"] if effects.MOVING[playing["effect"]]["style"] == "blink" else 0)
            at = (time.monotonic() - began) * playing["speed"]
            try:
                if not state:
                    raise ConnectionError
                if fast:
                    await self._driver(light).paint(light, effects.colors(playing["effect"], at, light.get("places") or [0]), playing["level"])
                else:
                    colors = effects.colors(playing["effect"], at, light.get("places") or [0])
                    if colors != last:
                        await self._paint(light, colors, fade=round(wait * 900))
                        last = colors
            except BAD:
                wait = 3
            await asyncio.sleep(wait)

    async def _play(self, target, effect, speed):
        driver, key = self._driver(target), target["key"]
        state = target["state"]
        level = (self.playing.get(key) or {}).get("level") or (state["on"] and state["level"]) or 1
        if key not in self.playing and state["on"]:
            self.before[key] = self._snapshot(target)
        old = self._halt(key)
        if target["brand"] == "openrgb":
            self.profile = ""
        playing = {"effect": effect, "speed": speed if isinstance(speed, (int, float)) else effects.SPEEDS.get(speed, 1), "level": level}
        if hasattr(driver, "flow"):
            if old:
                await driver.halt(target)
            await driver.flow(target, effect, playing["speed"], level)
            self.playing[key] = {**playing, "flow": True}
        else:
            if not state["on"] and not target.get("live"):
                await driver.send(target, on=True)
            self.playing[key] = playing
            playing["task"] = asyncio.create_task(self._animate(key, playing))
            self._wake()

    @action("light", "lights.light_action", icon="lightbulb", active="lights.on.{light}", fields=[
        LIGHT, field("mode", "lights.what_to_do", kind="select", default="toggle", choices=MODES),
    ])
    async def light(self, light="", mode="toggle"):
        targets = self._targets(light)
        on = mode == "on" or (mode == "toggle" and not any(t["state"]["on"] for t in targets))

        async def switch(target):
            if on and target["state"]["on"] and target["key"] in self.playing:
                return
            await self._set(target, on=on)

        await self._each(targets, switch)

    @control("brightness", "lights.brightness", icon="lightbulb", value="lights.brightness.{light}", tap="lights.light", fields=[LIGHT])
    async def brightness(self, value=0, light=""):
        await self._dim(light, max(0.0, min(1.0, float(value or 0))))

    async def _dim(self, light, level, fade=0):
        async def dim(target):
            key, playing = target["key"], self.playing.get(target["key"])
            if not level:
                return await self._set(target, fade, on=False)
            flashed = self._calm_down(key)
            if key in self.held:
                self.held[key]["level"] = level
            if flashed:
                if playing:
                    playing["level"] = level
                return await self._restore(key, {**flashed, "level": level, "on": True}, True)
            if playing and target.get("live"):
                playing["level"] = level
            elif key not in self.dancing and (key not in self.filming or target.get("leds")):
                await self._driver(target).send({**target, "fade": round(max(0.0, min(10.0, float(fade or 0))) * 1000)}, level=level)

        await self._each(self._targets(light), dim)

    @action("set_brightness", "lights.brightness", icon="lightbulb", fields=[
        LIGHT, field("percent", "lights.percent", kind="number", default=50), FADE,
    ])
    async def set_brightness(self, light="", percent=50, fade=0):
        await self._dim(light, max(0.0, min(1.0, float(percent or 0) / 100)), fade)

    @action("color", "lights.color_action", icon="drop", fields=[LIGHT, field("color", "lights.color", kind="bgcolor", source="on"), FADE])
    async def color(self, light="", color="", fade=0):
        self._targets(light, lambda t: t["color"], "lights.no_colors")
        shade = self._color(color)
        await self._each(await self._chosen(light, lambda t: t["color"]), lambda t: self._set(t, fade, color=list(shade)))

    def _color(self, color):
        values = rgb(color)
        if values is None:
            raise ValueError(self.t("lights.pick_a_color"))
        return tuple(round(v * 255) for v in values)

    @action("paint", "lights.paint_action", icon="palette", fields=[
        field("light", "lights.light", kind="remote", url="/p/lights/lights?single=1&zones=1", help="lights.paint_help"),
        field("zone", "lights.zone", kind="remote", url="/p/lights/zones?light={light}", advanced=True),
        field("color", "lights.color", kind="bgcolor", source="on"), field("second", "lights.second_color", kind="bgcolor", source="on", help="lights.second_color_help"), FADE,
    ])
    async def paint(self, light="", zone="", color="", second="", fade=0):
        def usable(t):
            return t.get("places") and (not zone or zone in (t.get("zones") or {}))

        first = self._color(color)
        last = self._color(second) if second else first
        self._targets(light, usable, "lights.no_zones")
        fade = round(max(0.0, min(10.0, float(fade or 0))) * 1000)

        async def fill(target):
            if (self._halt(target["key"]) or {}).get("flow"):
                await self._driver(target).halt(target)
            target = self._settled(target)
            places, picked = target["places"], set(target["zones"][zone][1]) if zone else None
            colors = [between(first, last, p) for p in places]
            if picked is not None:
                old = target["state"].get("kept")
                old = old.get("colors") if isinstance(old, dict) else old
                plain = effects.parse(target["state"].get("look") or "#000000")
                base = [self._asked(target["key"], c) for c in old] if old and target["brand"] != "lifx" and len(old) == len(places) else [plain] * len(places)
                colors = [c if i in picked else base[i] for i, c in enumerate(colors)]
            await self._driver(target).paint(target, colors, target["state"]["level"] or 1, fade)

        await self._each(await self._chosen(light, usable), fill)

    @action("white", "lights.white_action", icon="sun", fields=[
        LIGHT, field("kelvin", "lights.kelvin", kind="number", default=2700, help="lights.kelvin_help"), FADE,
    ])
    async def white(self, light="", kelvin=2700, fade=0):
        targets = await self._chosen(light, lambda t: t["white"], "lights.no_white_temperature")
        await self._each(targets, lambda t: self._set(t, fade, kelvin=round(float(kelvin or 2700))))

    @action("follow", "lights.follow_action", icon="music", active="lights.following.{light}.{source}", keywords=["ambilight", "hue sync", "cover", "pochette", "screen"], fields=[
        LIGHT, field("source", "lights.follow_what", kind="select", default="cover", choices=[
            ["cover", "lights.follow_cover_short"], ["music", "lights.follow_music"], ["screen", "lights.follow_screen_short"], ["value", "lights.follow_value"], ["off", "lights.follow_nothing"]], help="lights.follow_help"),
        field("path", "lights.value", kind="path", when="source=value"),
        field("low", "lights.value_low", kind="number", default=0, when="source=value"), field("high", "lights.value_high", kind="number", default=100, when="source=value"),
        field("from", "lights.color_low", kind="bgcolor", default="#34c759", when="source=value"), field("to", "lights.color_high", kind="bgcolor", default="#ff3b30", when="source=value"),
        field("gauge", "lights.gauge", kind="bool", default=False, when="source=value", help="lights.gauge_help"),
    ])
    async def follow(self, light="all", source="cover", path="", low=0, high=100, gauge=False, **colors):
        light = light or "all"
        if source == "off":
            if light not in self.lights and not self._members(light) and light not in self.rules:
                raise ValueError(self.t("lights.pick_a_light"))
            # A light that follows with its group is set aside, the others go on.
            wider = any(k in self.rules and self.rules[k]["source"] in SOURCES for k in self._chain(light)[1:])
            await self._follow_rule(light, {"source": "none"} if wider else None)
            return self.publish(self._state())
        if source not in SOURCES:
            raise ValueError(self.t("lights.pick_what_to_follow"))
        self._targets(light, (lambda t: t.get("live")) if source == "music" else (lambda t: t["color"]), "lights.no_rhythm" if source == "music" else "lights.no_colors")
        rule = {"source": source}
        if source == "value":
            low, high = float(low or 0), float(high or 0)
            if not str(path or "").strip() or low == high:
                raise ValueError(self.t("lights.pick_a_value"))
            rule.update(path=str(path).strip(), low=low, high=high, gauge=bool(gauge), **{k: tint(self._color(colors.get(k) or d)) for k, d in (("from", "#34c759"), ("to", "#ff3b30"))})
        elif source == "screen":
            if light not in self.lights and self._layout() and not any(self._surrounds(m["key"]) for m in self._members(light)):
                raise ValueError(self.t("lights.screen_none_placed"))
            await self._see()
            self.drafts = {}
        elif not (player := getattr(self.host, "plugins", {}).get("media")) or not self.host.enabled(player):
            raise ValueError(self.t("lights.needs_media", name=player.t(player.name) if player else "Media"))
        await self._follow_rule(light, rule)
        self.publish(self._state())

    def _screened(self, light):
        """Whether a light follows the screen, or at least one of a group."""
        return self.rules.get(light, {}).get("source") == "screen" or any((self._rule(m["key"]) or {}).get("source") == "screen" for m in self._members(light))

    @action("strip", "lights.strip_link", icon="bluetooth", active="lights.strip", keywords=["Lepro", "bluetooth", "Home Assistant"], fields=[
        field("mode", "lights.what_to_do", kind="select", default="toggle", choices=[["toggle", "lights.strip_toggle"], ["on", "lights.strip_connect"], ["off", "lights.strip_disconnect"]], help="lights.strip_help"),
    ])
    async def strip(self, mode="toggle"):
        own = self.drivers["lepro"]
        await own.link(mode == "on" or mode != "off" and own.released)
        self.publish(await self.poll())

    @action("screen_follow", "lights.follow_screen", icon="monitor", active="lights.following.{light}.screen", keywords=["ambilight", "hue sync", "screen", "monitor"], fields=[
        LIGHT, field("mode", "lights.what_to_do", kind="select", default="toggle", choices=[["toggle", "lights.screen_toggle"], ["on", "lights.screen_section"], ["off", "lights.screen_stop"]]),
    ])
    async def screen_follow(self, light="all", mode="toggle"):
        light = light or "all"
        if mode == "on" or mode != "off" and not self._screened(light):
            await self.follow(light, "screen")
            return await self._turn_on(self._placed([self.lights[light]] if light in self.lights else self._members(light)))
        for key in [k for k, rule in self.rules.items() if rule["source"] == "screen" and light in self._chain(k)]:
            await self._follow_rule(key, None)
        if self._screened(light):
            return await self.follow(light, "off")
        self.publish(self._state())

    def _placed(self, lights):
        """Those the screen can drive: the ones placed around it, or all of them until some are."""
        return [v for v in lights if v.get("state") and v["color"] and (self._surrounds(v["key"]) or not self._layout())]

    async def _turn_on(self, targets):
        """Turns these on when all of them are off. With one already on, the others were turned off on purpose."""
        if not targets or any(t["state"]["on"] for t in targets):
            return
        await self._each(targets, lambda t: self._set(t, on=True))
        for target in targets:
            self.lights[target["key"]]["state"]["on"] = True

    async def _see(self):
        try:
            await self.sight.look(self._monitor(), self._margins())
        except Exception as e:
            print(f"lights: can't read the screen: {type(e).__name__}: {e}", flush=True)
            raise ValueError(self.t("lights.screen_unreadable")) from e
        finally:
            if not self.film:
                await self.sight.close()

    @action("screen_test", "lights.screen_section", icon="play", hidden=True, fields=[field("on", "lights.turn_on", kind="bool", default=True)])
    async def screen_test(self, on=True):
        if not on:
            self.testing = None
        elif not (targets := self._placed(self.lights.values())):
            raise ValueError(self.t("lights.screen_turn_on"))
        else:
            await self._turn_on(targets)
            self.testing, self.drafts, self.patience = time.monotonic(), {}, time.monotonic() + 8
            for one in self.filming.values():
                one["count"] = 0
        self._wake()
        await self._tick()
        self.publish(self._state())

    @action("screen_paint", "lights.screen_layout", icon="palette", hidden=True, fields=[LIGHT, field("colors", "lights.screen_layout", kind="list")])
    async def screen_paint(self, light="", colors=()):
        target = self._light(light)
        # Only as the preview starts: turned off during it, a light stays off.
        if colors and target["key"] not in self.drafts:
            await self._turn_on([target])
        await self.draft(target, colors)

    @action("try_color", "lights.correction", icon="palette", hidden=True, fields=[LIGHT, field("color", "lights.color", kind="bgcolor"), field("profile", "lights.correction", default=None)])
    async def try_color(self, light="", color="", profile=None):
        """Shows one color on a light as it is, or as a profile being edited corrects it. No color gives the light back."""
        target = self._light(light)
        if color and not target["state"]["on"]:
            raise ValueError(self.t("lights.screen_turn_on"))
        shade = self._color(color) if color else None
        if shade and isinstance(profile, dict):
            shade = Correction(profile)(shade)
        await self.draft(target, [tint(shade)] * self._leds(target) if shade else [], exact=True)

    @action("flash", "lights.flash_action", icon="alert", keywords=["alert", "alerte", "blink"], fields=[
        LIGHT, field("color", "lights.color", kind="bgcolor", default="#ff3b30"), field("times", "lights.times", kind="number", default=3, min=1, max=10, help="lights.flash_help"),
    ])
    async def flash(self, light="all", color="#ff3b30", times=3):
        shade = self._color(color or "#ff3b30")
        for target in self._targets(light or "all"):
            self._flash(target, shade, max(1, min(10, whole(times) or 3)))

    @action("rename", "lights.rename", icon="edit", hidden=True, fields=[LIGHT, field("name", "lights.new_name")])
    async def rename(self, light="", name=""):
        if light not in self.lights:
            raise ValueError(self.t("lights.pick_a_light"))
        name = "".join(c for c in str(name or "") if c.isprintable()).strip()[:60]
        self.named.pop(light, None)
        if name:
            self.named[light] = name
        self.lights[light]["name"] = name or self.lights[light]["own_name"]
        await self.storage.set("names", self.named)
        self.publish(self._state())

    @action("effect", "lights.effect_action", icon="sparkle", active="lights.playing.{light}.{effect}", keywords=["rainbow", "rgb"], fields=[LIGHT, EFFECT, SPEED])
    async def effect(self, light="", effect="", speed="normal"):
        effect = str(effect or "")
        brand, _, own = effect.partition(":")
        if effect == "stop":
            await self._each(self._targets(light), self._calm)
        elif effect in effects.STILL:
            await self._each(await self._chosen(light), lambda t: self._ambience(t, effects.STILL[effect]))
        elif effect in effects.MOVING:
            async def animate(target):
                await self._play(self._settled(target), effect, speed)

            await self._each(await self._chosen(light, self._moves, "lights.no_such_effect" if any(m["color"] for m in self._members(light)) else "lights.no_colors"), animate)
        elif own and brand in BRANDS:
            async def play(target):
                target = self._settled(target)
                if (self._halt(target["key"]) or {}).get("flow"):
                    await self._driver(target).halt(target)
                if target["brand"] == "openrgb":
                    self.profile = ""
                await self._driver(target).play(target, own, effects.SPEEDS.get(speed, 1))

            await self._each(await self._chosen(light, lambda t: t["brand"] == brand and own in t.get("effects", {}), "lights.no_such_effect"), play)
        else:
            raise ValueError(self.t("lights.pick_an_effect"))
        self.publish(self._state())

    @staticmethod
    def _moves(light):
        # Without a Direct mode, OpenRGB may save every color in the memory of the device.
        return light["color"] and (light["brand"] != "openrgb" or light.get("live"))

    async def _ambience(self, target, look):
        change = {"kelvin": look["kelvin"]} if "kelvin" in look and effects.whitens(target, look["kelvin"]) else {"color": list(effects.parse(look["look"]))} if target["color"] else {}
        if change or "kelvin" in look:
            await self._set(target, **change, level=look["level"])

    async def _calm(self, target):
        key, own = target["key"], target["state"].get("effect")
        if key not in self.playing and not own:
            return
        flowed = (self._halt(key) or {"none": True}).get("flow")
        flashed = self._calm_down(key)
        if flowed:
            await self._driver(target).halt(target)
        snap = self.before.get(key)
        if flashed:
            return await self._restore(key, {**(snap or flashed), "playing": None, "level": flashed["level"], "on": True}, True)
        # Coming back to an effect of the light itself would never stop it.
        if not snap or own and snap.get("effect") == own:
            return await self._set(target, **({"kelvin": 2700} if target["white"] else {"color": [255, 255, 255]} if target["color"] else {"on": True}))
        await self._restore(key, snap)

    @action("openrgb_profile", "lights.profile_action", icon="layers", keywords=["rgb", "profile", "profil"], section="OpenRGB", fields=[
        field("profile", "lights.profile", kind="remote", url="/p/lights/profiles", custom=True, help="lights.profile_help"),
    ])
    async def openrgb_profile(self, profile=""):
        name = str(profile or "").strip()
        for key in [k for k, v in self.lights.items() if v["brand"] == "openrgb"]:
            self._halt(key)
            self._calm_down(key)
            await self._claim(key, [self.lights[key]])
        try:
            found = await self.drivers["openrgb"].load(self, name)
        except BAD as e:
            raise ConnectionError(self.t("lights.isnt_answering", name="OpenRGB")) from e
        if not found:
            raise ValueError(self.t("lights.no_profile", name=name) if name else self.t("lights.pick_a_profile"))
        self.profile = name
        self.publish(self._state())

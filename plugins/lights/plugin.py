import asyncio
import colorsys
import contextlib
import ctypes
import json
import math
import re
import socket
import struct
import sys
import time

import aiohttp
from aiohttp import web

from dashhub.api import Plugin, action, button, control, field, slider

try:
    from dashhub import interfaces
except ImportError:
    interfaces = None

WAIT = 1.0
SCAN_EVERY = 30
TIMEOUT = aiohttp.ClientTimeout(total=3)
BAD = (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, LookupError, TypeError, AttributeError, struct.error)
BRANDS = ["govee", "wiz", "lifx", "nanoleaf", "openrgb"]
MODES = [["toggle", "lights.toggle"], ["on", "lights.turn_on"], ["off", "lights.turn_off"]]
LIGHT = field("light", "lights.light", kind="remote", url="/p/lights/lights")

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
NAMES = {"govee": "Govee", "wiz": "WiZ", "lifx": "LIFX", "nanoleaf": "Nanoleaf", "openrgb": "OpenRGB"}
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
                                                      "state": {"on": bool(s["onOff"]), "level": max(0, min(100, s.get("brightness") or 0)) / 100}}
        return out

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
            out[f"wiz-{slug(r['mac'])}"] = {"name": f"WiZ {str(r['mac'])[-4:].upper()}", "address": ip, "model": model, "color": color,
                                            "white": color or "TW" in model, "state": {"on": bool(r.get("state")),
                                                                                         "level": max(0, min(100, r.get("dimming") or 0)) / 100}}
        return out

    async def send(self, light, on=None, level=None, color=None, kelvin=None):
        params = {}
        if on is not None:
            params["state"] = bool(on)
        if level is not None:
            params.update(state=True, dimming=max(10, min(100, round(level * 100))))
        if color is not None:
            params.update(state=True, r=color[0], g=color[1], b=color[2])
        if kelvin is not None:
            params.update(state=True, temp=max(2200, min(6500, kelvin)))
        await exchange([(json.dumps({"method": "setPilot", "params": params}).encode(), (light["address"], WIZ_PORT))], wait=False)


def lifx(kind, payload=b"", target=b"", tagged=False):
    flags = 1024 | 1 << 12 | (1 << 13 if tagged else 0)
    return struct.pack("<HHI8s6sBB8sHH", 36 + len(payload), flags, LIFX_SOURCE, target, b"", 0, 0, b"", kind, 0) + payload


class Lifx:
    GET_COLOR, SET_COLOR, STATE, SET_POWER = 101, 102, 107, 117

    def __init__(self):
        self.scanned = -math.inf

    async def poll(self, plugin, addresses, known):
        targets = list(dict.fromkeys([(ip, LIFX_PORT) for ip in known] + [host_port(a, LIFX_PORT) for a in addresses]))
        ask = lifx(self.GET_COLOR, tagged=True)
        broadcast = time.monotonic() - self.scanned > SCAN_EVERY
        if broadcast:
            self.scanned = time.monotonic()
        heard, direct = await asyncio.gather(scan(ask, LIFX_PORT, fallback=LIFX_SCAN) if broadcast else asyncio.sleep(0, []),
                                             exchange([(ask, t) for t in targets], expect=len(targets)))
        answers = heard + direct
        out = {}
        for data, ip in answers:
            if len(data) < 88 or struct.unpack_from("<H", data, 32)[0] != self.STATE:
                continue
            mac = data[8:14]
            hue, sat, bri, kelvin, _, power, label, _ = struct.unpack_from("<HHHHhH32sQ", data, 36)
            name = label.split(b"\0")[0].decode("utf-8", "replace").strip() or f"LIFX {mac.hex()[-4:].upper()}"
            out[f"lifx-{mac.hex()}"] = {"name": name, "address": ip, "color": True, "white": True, "extra": {"mac": mac.hex()},
                                        "state": {"on": power > 0, "level": round(bri / 65535, 3), "hsbk": [hue, sat, bri, kelvin]}}
        return out

    async def send(self, light, on=None, level=None, color=None, kelvin=None):
        target = bytes.fromhex(light["extra"]["mac"])
        hue, sat, bri, k = (light.get("state") or {}).get("hsbk") or [0, 0, 65535, 3500]
        packets = []
        if level is not None:
            bri = max(1, round(level * 65535))
        if color is not None:
            h, s, _ = colorsys.rgb_to_hsv(*(c / 255 for c in color))
            hue, sat = round(h * 65535), round(s * 65535)
        if kelvin is not None:
            sat, k = 0, max(1500, min(9000, kelvin))
        if level is not None or color is not None or kelvin is not None:
            packets.append(lifx(self.SET_COLOR, struct.pack("<BHHHHI", 0, hue, sat, bri, k, 0), target))
            on = True
        if on is not None:
            packets.append(lifx(self.SET_POWER, struct.pack("<HI", 65535 if on else 0, 0), target))
        await exchange([(p, (light["address"], LIFX_PORT)) for p in packets], wait=False)


class Nanoleaf:
    def __init__(self, plugin):
        self.plugin = plugin
        self.waiting = []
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
            return f"nanoleaf-{slug(info.get('serialNo') or address)}", {
                "name": str(info.get("name") or "Nanoleaf"), "address": address, "color": True, "white": "ct" in s,
                "extra": {"base": f"{base}/{token}"},
                "state": {"on": bool((s.get("on") or {}).get("value")), "level": max(0, min(1, (s.get("brightness") or {}).get("value", 0) / top))}}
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
            body["brightness"] = {"value": max(1, round(level * 100))}
        if color is not None:
            h, s, _ = colorsys.rgb_to_hsv(*(c / 255 for c in color))
            body.update(on={"value": True}, hue={"value": round(h * 360)}, sat={"value": round(s * 100)})
        if kelvin is not None:
            body.update(on={"value": True}, ct={"value": max(1200, min(6500, kelvin))})
        async with self.plugin.http.put(f"{light['extra']['base']}/state", json=body, timeout=TIMEOUT) as r:
            r.raise_for_status()


def strings(body, at, count):
    out = []
    for _ in range(count):
        (n,) = struct.unpack_from("<H", body, at)
        out.append(body[at + 2:at + 2 + n].rstrip(b"\0").decode("utf-8", "replace"))
        at += 2 + n
    return out, at


def controller(body):
    names, at = strings(body, 8, 5)
    modes, _ = struct.unpack_from("<Hi", body, at)
    at += 6
    for _ in range(modes):
        _, at = strings(body, at, 1)
        at += 36
        (n,) = struct.unpack_from("<H", body, at)
        at += 2 + 4 * n
    (zones,) = struct.unpack_from("<H", body, at)
    at += 2
    for _ in range(zones):
        _, at = strings(body, at, 1)
        (matrix,) = struct.unpack_from("<H", body, at + 16)
        at += 18 + matrix
    (leds,) = struct.unpack_from("<H", body, at)
    at += 2
    for _ in range(leds):
        _, at = strings(body, at, 1)
        at += 4
    (n,) = struct.unpack_from("<H", body, at)
    colors = struct.unpack_from(f"<{n}I", body, at + 2)
    return names[0], [(c & 255, c >> 8 & 255, c >> 16 & 255) for c in colors]


class OpenRGB:
    COUNT, DATA, NAME, UPDATE, CUSTOM = 0, 1, 50, 1050, 1100

    def __init__(self):
        self.stream = None
        self.lock = asyncio.Lock()
        self.full = {}

    async def close(self):
        if self.stream:
            self.stream[1].close()
            self.stream = None

    async def _send(self, kind, index=0, data=b"", reply=None):
        host, port = host_port(self.address, OPENRGB_PORT)
        try:
            if not self.stream:
                self.stream = await asyncio.wait_for(asyncio.open_connection(host, port), 3)
                self.stream[1].write(struct.pack("<4sIII", b"ORGB", 0, self.NAME, 8) + b"DashHub\0")
            reader, writer = self.stream
            writer.write(struct.pack("<4sIII", b"ORGB", index, kind, len(data)) + data)
            await writer.drain()
            while reply is not None:
                magic, _, got, size = struct.unpack("<4sIII", await asyncio.wait_for(reader.readexactly(16), 3))
                if magic != b"ORGB" or size > 1 << 24:
                    raise ValueError("not OpenRGB")
                body = await asyncio.wait_for(reader.readexactly(size), 3)
                if got == reply:
                    return body
        except BaseException:
            await self.close()
            raise

    async def poll(self, plugin, addresses, known):
        self.address = plugin.config.get("openrgb") or "127.0.0.1"
        out = {}
        async with self.lock:
            (count,) = struct.unpack("<I", await self._send(self.COUNT, reply=self.COUNT))
            for index in range(min(count, 64)):
                name, colors = controller(await self._send(self.DATA, index, reply=self.DATA))
                key = f"openrgb-{slug(name)}"
                while key in out:
                    key += "-2"
                top = max((max(c) for c in colors), default=0)
                brightest = max(colors, key=max, default=(0, 0, 0))
                if top:
                    self.full[key] = [round(c * 255 / top) for c in brightest]
                out[key] = {"name": name, "address": self.address, "color": True, "white": False, "extra": {"index": index, "leds": len(colors)},
                            "state": {"on": top > 0, "level": round(top / 255, 3)}}
        return out

    async def send(self, light, on=None, level=None, color=None, kelvin=None):
        key, extra = light["key"], light["extra"]
        if color is not None:
            self.full[key] = list(color)
        full = self.full.get(key) or [255, 255, 255]
        state = light.get("state") or {}
        if level is None:
            level = 0 if on is False else state["level"] if state.get("on") else 1
        shade = struct.pack("<I", round(full[0] * level) | round(full[1] * level) << 8 | round(full[2] * level) << 16)
        async with self.lock:
            await self._send(self.CUSTOM, extra["index"])
            await self._send(self.UPDATE, extra["index"], struct.pack("<IH", 6 + 4 * extra["leds"], extra["leds"]) + shade * extra["leds"])


class Lights(Plugin):
    id = "lights"
    opt_in = True
    name = "lights.name"
    description = "lights.description"
    setup_help = "lights.setup_help"
    icon = "lightbulb"
    interval = 3
    on_demand = True
    settings = [
        field("detected", "lights.detected", kind="devices", url="/p/lights/detected", help="lights.detected_help"),
        field("brands", "lights.brands", kind="multi", default=BRANDS, choices=[
            ["govee", "Govee"], ["wiz", "WiZ"], ["lifx", "LIFX"], ["nanoleaf", "Nanoleaf"], ["openrgb", "OpenRGB"]], help="lights.brands_help"),
        field("addresses", "lights.addresses", kind="list", help="lights.addresses_help"),
        field("openrgb", "lights.openrgb_address", default="127.0.0.1", help="lights.openrgb_address_help"),
    ]
    widgets = [dict(type="lights.list", label="lights.list", icon="lightbulb", w=4, h=4, may=["lights.light", "lights.set_brightness", "lights.color", "lights.white"], fields=[
        field("title", "lights.widget_title", default=""),
        field("lights", "lights.lights_shown", kind="remote", url="/p/lights/lights", multi=True),
    ])]
    presets = [
        button("lights.light_action", "lightbulb", "lights.light", mode="toggle"),
        slider("lights.brightness", "lightbulb", "lights.brightness"),
    ]

    async def start(self):
        self.lights = {}
        self.missing = []
        self.found = {}
        self.drivers = {"govee": Govee(), "wiz": Wiz(), "lifx": Lifx(), "nanoleaf": Nanoleaf(self), "openrgb": OpenRGB()}
        self.zc = None
        self.lock = asyncio.Lock()
        self.scanning = False
        self.publish(self._state())
        self._browse()

    async def stop(self):
        await self.drivers["openrgb"].close()
        if self.zc:
            await self.browser.async_cancel()
            await self.zc.async_close()

    async def configure(self):
        await self.drivers["openrgb"].close()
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
        if self.missing:
            return self.t("lights.isnt_answering", name=", ".join(self.missing))
        return None if self.lights else self.t("lights.no_light_found")

    def routes(self):
        return [("GET", "lights", self.lights_route), ("GET", "detected", self.detected_route)]

    async def lights_route(self, _):
        items = [{"value": k, "label": v["name"], "group": NAMES[v["brand"]], "icon": "lightbulb"} for k, v in self.lights.items()]
        return web.json_response(sorted(items, key=lambda i: (BRANDS.index(self.lights[i["value"]]["brand"]), i["label"])))

    async def detected_route(self, request):
        if request.query.get("refresh") and not self.scanning and interfaces and interfaces.refresh_allowed(self, request):
            self.scanning = True
            try:
                for brand in ("govee", "wiz", "lifx"):
                    self.drivers[brand].scanned = -math.inf
                self.found = dict.fromkeys(self.found)
                with contextlib.suppress(asyncio.TimeoutError):
                    self.publish(await asyncio.wait_for(self.poll(), 6))
            finally:
                self.scanning = False
        nets = await asyncio.to_thread(networks)
        devices = []
        for k, v in sorted(self.lights.items(), key=lambda i: (BRANDS.index(i[1]["brand"]), i[1]["name"])):
            host = host_port(v["address"], 0)[0]
            devices.append({"id": k, "label": v["name"], "detail": " ".join(x for x in (NAMES[v["brand"]], v.get("model")) if x),
                            "icon": "lightbulb", "address": v["address"], "via": reached_through(host, nets),
                            "online": bool(v.get("state"))})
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
                    self.lights[k] = {**light, "brand": b, "key": k}
        self.lights = {k: v for k, v in self.lights.items() if v["brand"] in brands}
        answered = {v["address"] for v in self.lights.values() if v.get("state")} | set(self.drivers["nanoleaf"].waiting)
        self.missing = [v["name"] for v in self.lights.values() if not v.get("state")] + \
            [a for a in sorted(typed) if a not in answered and host_port(a, 0)[0] not in answered]
        return self._state()

    def _state(self):
        on, level, names, brands, colors, whites = {}, {}, {}, {}, {}, {}
        for k, light in self.lights.items():
            s = light.get("state")
            names[k] = light["name"]
            brands[k] = NAMES[light["brand"]]
            colors[k], whites[k] = bool(light.get("color")), bool(light.get("white"))
            on[k] = s["on"] if s else None
            level[k] = s["level"] if s else None
        return {"connected": any(light.get("state") for light in self.lights.values()), "on": on, "brightness": level, "names": names, "brands": brands, "colors": colors, "whites": whites}

    def _light(self, light):
        if light not in self.lights:
            raise ValueError(self.t("lights.pick_a_light"))
        target = self.lights[light]
        if not target.get("state"):
            raise ConnectionError(self.t("lights.isnt_answering", name=target["name"]))
        return target

    async def _send(self, light, **change):
        target = self._light(light)
        try:
            await self.drivers[target["brand"]].send(target, **change)
        except BAD as e:
            raise ConnectionError(self.t("lights.isnt_answering", name=target["name"])) from e

    @action("light", "lights.light_action", icon="lightbulb", active="lights.on.{light}", fields=[
        LIGHT, field("mode", "lights.what_to_do", kind="select", default="toggle", choices=MODES),
    ])
    async def light(self, light="", mode="toggle"):
        on = mode == "on" or (mode == "toggle" and not self._light(light)["state"]["on"])
        await self._send(light, on=on)

    @control("brightness", "lights.brightness", icon="lightbulb", value="lights.brightness.{light}", tap="lights.light", fields=[LIGHT])
    async def brightness(self, value=0, light=""):
        level = max(0.0, min(1.0, float(value or 0)))
        await self._send(light, **({"level": level} if level else {"on": False}))

    @action("set_brightness", "lights.brightness", icon="lightbulb", fields=[
        LIGHT, field("percent", "lights.percent", kind="number", default=50),
    ])
    async def set_brightness(self, light="", percent=50):
        await self.brightness(float(percent or 0) / 100, light)

    @action("color", "lights.color_action", icon="drop", fields=[LIGHT, field("color", "lights.color", kind="bgcolor", source="on")])
    async def color(self, light="", color=""):
        if not self._light(light)["color"]:
            raise ValueError(self.t("lights.no_colors"))
        values = rgb(color)
        if values is None:
            raise ValueError(self.t("lights.pick_a_color"))
        await self._send(light, color=[round(v * 255) for v in values])

    @action("white", "lights.white_action", icon="sun", fields=[
        LIGHT, field("kelvin", "lights.kelvin", kind="number", default=2700, help="lights.kelvin_help"),
    ])
    async def white(self, light="", kelvin=2700):
        if not self._light(light)["white"]:
            raise ValueError(self.t("lights.no_white_temperature"))
        await self._send(light, kelvin=round(float(kelvin or 2700)))

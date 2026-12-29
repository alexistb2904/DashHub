import asyncio
import contextlib
import importlib
import json
import random
import re
import socket
import time

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, button, control, field, read_capped, slider
from dashhub.platform.interfaces import interface_of, networks, refresh_allowed

SERVICE = "_wled._tcp.local."
MDNS = True
SETTLE = 2
IDLE = 150
BATCH = 0.1
POLL = 10
LONGEST_WAIT = 60
REST = 300
FORGET = 30 * 86400
TIMEOUT = aiohttp.ClientTimeout(total=4)
BAD = (aiohttp.ClientError, OSError, ValueError, LookupError, TypeError, AttributeError, RuntimeError)
BIG = 512 * 1024
FRAME = 500  # An ESP8266 refuses a WebSocket message over 528 bytes, and WLED does not join split ones.
MOST_LIGHTS, MOST_PRESETS, MOST_SEGMENTS = 32, 60, 32
DOTS = 32
LEDS_A_PACKET = 480
ALL = "all"

MODES = [["toggle", "wled.toggle"], ["on", "wled.turn_on"], ["off", "wled.turn_off"]]
LIGHT = field("light", "wled.light", kind="remote", url="/p/wled/lights", default=ALL)
SEGMENT = field("segment", "wled.segment", kind="remote", url="/p/wled/segments?light={light}", help="wled.segment_help", advanced=True)
MODE = field("mode", "wled.what_to_do", kind="select", default="toggle", choices=MODES)
WIDGET_MAY = [f"wled.{a}" for a in ("power", "set_brightness", "preset", "effect", "palette", "color", "white", "tune", "nightlight", "sync", "segment")]


def words(value, longest=60):
    return "".join(c for c in str(value or "") if c.isprintable()).strip()[:longest]


def whole(value, low=0, high=255, default=0):
    try:
        return max(low, min(high, round(float(value))))
    except (TypeError, ValueError, OverflowError):
        return default


def share(value):
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return 0.0


def hexa(rgb):
    return "#%02x%02x%02x" % tuple(rgb)


def shade(color):
    """The [r, g, b] a color slot of WLED shows, its white channel folded in, or None."""
    if isinstance(color, str):
        digits = color.lstrip("#")
        color = [int(digits[-6:][i:i + 2], 16) for i in (0, 2, 4)] if re.fullmatch(r"[0-9a-fA-F]{6}|[0-9a-fA-F]{8}", digits) else None
    if not isinstance(color, list) or len(color) < 3:
        return None
    white = whole(color[3]) if len(color) > 3 else 0
    return [min(255, whole(c) + white) for c in color[:3]]


def gradient(stops):
    """A palette of /json/palx as at most 8 colors, keeping c1, c2 and c3 for the segment's own colors."""
    if not isinstance(stops, list):
        return []
    named = [s for s in stops[:16] if s in ("c1", "c2", "c3")]
    if named:
        return list(dict.fromkeys(named))
    points = [(whole(s[0]), [whole(c) for c in s[1:4]]) for s in stops[:32] if isinstance(s, list) and len(s) > 3]
    out = []
    for at in (i * 255 / 7 for i in range(8)) if points else ():
        before = max((p for p in points if p[0] <= at), key=lambda p: p[0], default=points[0])
        after = min((p for p in points if p[0] >= at), key=lambda p: p[0], default=points[-1])
        far = (at - before[0]) / (after[0] - before[0]) if after[0] > before[0] else 0
        out.append(hexa(round(a + (b - a) * far) for a, b in zip(before[1], after[1])))
    return out


def effects_of(names, data):
    """Effects with their slider names ("" when unused, "!" for the usual one), from /json/eff and /json/fxdata."""
    out = []
    for i, name in enumerate(names if isinstance(names, list) else ()):
        name = words(str(name).split("@")[0], 40)
        if not name or name == "-" or "RSVD" in name:
            continue
        meta = data[i] if isinstance(data, list) and i < len(data) and isinstance(data[i], str) else ""
        parts = [p.split(",") for p in meta.split(";")] if meta else [["!", "!"]]
        speed, intensity = ([*parts[0], "", ""])[:2] if i else ("", "")
        colors = parts[2][0].partition("=")[0] if len(parts) > 2 else "!"
        flags = parts[3][0] if len(parts) > 3 else "1"
        out.append({"id": i, "name": name, "speed": words(speed, 24), "intensity": words(intensity, 24),
                    "palette": bool(i and colors and not colors.isdigit()), "matrix": "2" in flags and "1" not in flags})
    return out


def presets_of(raw):
    data = json.loads(raw)
    out = []
    for key, p in data.items():
        if not key.isdigit() or not 0 < int(key) <= 250 or not isinstance(p, dict) or not p:
            continue
        segments = p.get("seg")
        segments = segments if isinstance(segments, list) else [segments]
        parts = [{"fx": s.get("fx"), "pal": s.get("pal"), "col": s.get("col")} for s in segments if isinstance(s, dict) and s.get("stop") != 0][:4]
        out.append({"id": key, "name": words(p.get("n"), 40), "quick": bool(p.get("ql")), "parts": parts, "list": "playlist" in p})
    return sorted(out, key=lambda p: (not p["quick"], int(p["id"])))


def frame_colors(data):
    """The strip as at most 32 colors, from a live frame of the WebSocket. A matrix is read as its columns."""
    if len(data) < 5 or data[0] != 76 or data[1] not in (1, 2):
        return None
    wide, high, pixels = (data[2], data[3], data[4:]) if data[1] == 2 else ((len(data) - 2) // 3, 1, data[2:])
    pixels = pixels[:wide * high * 3]
    if not wide or len(pixels) < wide * high * 3:
        return None
    dots, out = min(DOTS, wide), []
    for d in range(dots):
        first, last = d * wide // dots, (d + 1) * wide // dots
        rgb = [sum(sum(pixels[c * 3 + k::wide * 3]) for c in range(first, last)) / ((last - first) * high) for k in range(3)]
        # A LED at a tenth of its power still looks bright to the eye, a screen pixel does not.
        top = max(rgb)
        lift = (255 / top) ** 0.5 if top else 0
        out.append(hexa(round(c * lift) for c in rgb))
    return out


class Device:
    def __init__(self, key, name, address, seen=0.0):
        self.key, self.name, self.address, self.seen = key, name, address, seen
        self.state = self.info = self.ws = self.task = self.job = self.shooting = self.frame = self.last = None
        self.sockets = True
        self.wake = asyncio.Event()
        self.presets, self.effects, self.palettes = [], [], []
        self.tag = self.presets_at = None
        self.learn_after = 0.0
        self.names, self.looks = {}, {}
        self.strikes, self.rest = 0, 0.0
        self.shot, self.shot_at, self.blind = None, -10.0, 0

    @property
    def segments(self):
        return [s for s in (self.state or {}).get("seg") or [] if isinstance(s, dict)][:MOST_SEGMENTS]

    @property
    def main(self):
        parts = self.segments
        return next((s for s in parts if s.get("sel")), parts[0] if parts else {})

    @property
    def matrix(self):
        return bool(((self.info or {}).get("leds") or {}).get("matrix"))


class Wled(Plugin):
    id = "wled"
    category = "lights"
    keywords = ["WLED", "LED"]
    scope = "network"
    opt_in = True
    name = "wled.name"
    description = "wled.description"
    setup_help = "wled.setup_help"
    icon = "palette"
    interval = 30
    on_demand = True
    settings = [
        field("detected", "wled.detected", kind="devices", url="/p/wled/detected"),
        field("addresses", "wled.addresses", kind="list", help="wled.addresses_help"),
    ]
    widgets = [
        dict(type="wled.strip", label="wled.strip", icon="palette", w=6, h=4, may=WIDGET_MAY, fields=[
            field("light", "wled.light", kind="remote", url="/p/wled/lights?one=1", help="wled.strip_light_help"),
            field("title", "wled.widget_title", default=""),
            field("live", "wled.live", kind="bool", default=True, help="wled.live_help"),
            field("presets", "wled.show_presets", kind="bool", default=True),
        ]),
        dict(type="wled.lights", label="wled.lights", icon="lightbulb", w=6, h=4, may=WIDGET_MAY, fields=[
            field("title", "wled.widget_title", default=""),
            field("lights", "wled.lights_shown", kind="remote", url="/p/wled/lights?one=1", multi=True),
        ]),
    ]
    presets = [
        button("wled.power", "lightbulb", "wled.power", light=ALL, mode="toggle"),
        button("wled.next_preset", "palette", "wled.cycle", light=ALL, step="next"),
        button("wled.random_effect", "sparkle", "wled.effect", light=ALL, effect="r"),
        button("wled.nightlight", "moon", "wled.nightlight", light=ALL, minutes=30, mode="toggle"),
        slider("wled.brightness", "sun", "wled.brightness", light=ALL),
    ]
    stream_deck_support = {"wled.strip": "keys", "wled.lights": "keys"}

    async def start(self):
        self.devices = {}
        self.found = {}
        self.asked = {}
        self.missing = []
        self.scenes = {}
        self.jobs = set()
        self.zc = self.browser = self.idle = self.pending = self.udp = None
        self.places = {}
        self.scanning = False
        self.lock = asyncio.Lock()
        known = await self.storage.get("known", {})
        for key, d in known.items() if isinstance(known, dict) else ():
            if time.time() - d["seen"] < FORGET:
                self.devices[key] = Device(key, d["name"], d["address"], d["seen"])
        self._publish()

    async def stop(self):
        if self.idle:
            self.idle.cancel()
        if self.pending:
            self.pending.cancel()
            self.pending = None
        if self.udp:
            self.udp.close()
            self.udp = None
        await self._sleep()

    async def configure(self):
        typed = self._typed()
        gone = [a for a in self.asked if a not in typed]
        for address in gone:
            key = self.asked.pop(address)
            if key in self.devices and self.devices[key].address == address and key not in self.found.values():
                self._drop(self.devices.pop(key))
        if gone:
            await self._save()

    # ---- Finding the lights ----

    async def _listen(self):
        if not MDNS or self.zc:
            return
        aio = await asyncio.to_thread(importlib.import_module, "zeroconf.asyncio")
        try:
            ips = list(dict.fromkeys(n["ip"] for n in await asyncio.to_thread(networks)))
        except Exception as e:
            print(f"wled: can't list the network interfaces: {e!r}", flush=True)
            ips = []
        for options in ({"interfaces": ips}, {}) if ips else ({},):
            try:
                self.zc = aio.AsyncZeroconf(**options)
                self.browser = aio.AsyncServiceBrowser(self.zc.zeroconf, SERVICE, handlers=[self._seen])
                return
            except (OSError, RuntimeError, ValueError) as e:
                print(f"wled: mDNS unavailable: {e!r}", flush=True)
                self.zc = None

    async def _unlisten(self):
        zc, self.zc = self.zc, None
        if zc:
            await self.browser.async_cancel()
            await zc.async_close()

    def _seen(self, zeroconf, service_type, name, state_change):
        if state_change.name == "Removed":
            self.found.pop(name, None)
        elif len(self.found) < MOST_LIGHTS * 2:
            self.found[name] = None
            self.refresh()

    async def _resolve(self, name):
        from zeroconf import IPVersion
        from zeroconf.asyncio import AsyncServiceInfo

        info = AsyncServiceInfo(SERVICE, name)
        if not self.zc or not await info.async_request(self.zc.zeroconf, 1500) or not info.parsed_addresses(IPVersion.V4Only):
            return
        ip = info.parsed_addresses(IPVersion.V4Only)[0]
        address = ip if info.port in (None, 80) else f"{ip}:{info.port}"
        mac = ((info.properties or {}).get(b"mac") or b"").decode("ascii", "ignore").lower()
        self.found[name] = await self._meet(address, mac if re.fullmatch(r"[0-9a-f]{12}", mac) else None)

    def _typed(self):
        out = []
        for a in self.config.get("addresses") or []:
            address = re.sub(r"^\w+://", "", str(a).strip()).split("/")[0]
            if re.fullmatch(r"[\w.-]+(:\d+)?", address):
                out.append(address)
        return list(dict.fromkeys(out))[:MOST_LIGHTS]

    async def _meet(self, address, key=None):
        """The id of the light at this address. The address alone is not one: the router may give it to another light."""
        name = None
        if not key:
            try:
                info = await self._get(address, "/json/info")
                mac = str(info.get("mac") or "").lower()
                key = mac if re.fullmatch(r"[0-9a-f]{12}", mac) else "ip-" + re.sub(r"\W", "-", address)
                name = words(info.get("name"))
            except BAD:
                return None
        d = self.devices.get(key)
        if d is None:
            if len(self.devices) >= MOST_LIGHTS:
                return None
            d = self.devices[key] = Device(key, name or address, address)
        elif d.address != address and (name is None or d.state is None):
            d.address = address
            self._drop(d)
        d.wake.set()
        return key

    async def _save(self):
        await self.storage.set("known", {d.key: {"name": d.name, "address": d.address, "seen": d.seen} for d in self.devices.values() if d.seen})

    async def poll(self):
        """Holds no state: it says a screen still needs the lights, which then push their changes themselves."""
        loop = asyncio.get_running_loop()
        if self.idle:
            self.idle.cancel()
        self.idle = loop.call_later(IDLE, lambda: loop.create_task(self._sleep()))
        async with self.lock:
            await self._listen()
            typed = self._typed()
            await asyncio.gather(*(self._resolve(n) for n, key in list(self.found.items()) if key is None),
                                 *(self._ask(a) for a in typed if self.asked.get(a) not in self.devices))
            self.missing = [a for a in typed if not self.asked.get(a)]
            for d in self.devices.values():
                if d.info:
                    self._learn(d)
                if d.task is None or d.task.done():
                    d.task = asyncio.create_task(self._follow(d))

    async def _ask(self, address):
        self.asked[address] = await self._meet(address)

    async def _sleep(self):
        async with self.lock:
            await self._unlisten()
            self.found = {}
            await asyncio.gather(*(self._drop(d) for d in self.devices.values() if d.task or d.job), return_exceptions=True)

    def _drop(self, d):
        tasks = [t for t in (d.task, d.job) if t]
        d.task = d.job = None
        for t in tasks:
            t.cancel()
        return asyncio.gather(*tasks, return_exceptions=True)

    # ---- Talking to a light ----

    async def _get(self, address, path, limit=BIG, raw=False):
        async with self.http.get(f"http://{address}{path}", timeout=TIMEOUT, allow_redirects=False) as r:
            if r.status == 404:
                raise LookupError(path)
            if r.status != 200:
                raise ConnectionError(f"HTTP {r.status}")
            body = await read_capped(r, limit)
        if len(body) > limit:
            raise ValueError("the answer is too big")
        return body if raw else json.loads(body)

    async def _read(self, d):
        self._take(d, await self._get(d.address, "/json/si"))

    async def _follow(self, d):
        misses = 0
        while True:
            d.wake.clear()
            reached, began = True, time.monotonic()
            if d.sockets and began > d.rest:
                try:
                    await self._socket(d)
                except aiohttp.WSServerHandshakeError:
                    d.sockets = False
                except BAD:
                    reached = False
                # A small chip keeps 3 sockets and closes the oldest: when others need them, asking now and then is enough.
                d.strikes = d.strikes + 1 if reached and time.monotonic() - began < LONGEST_WAIT else 0
                if d.strikes > 2:
                    d.strikes, d.rest = 0, time.monotonic() + REST
            if reached:
                try:
                    await self._read(d)
                except BAD:
                    reached = False
            misses = 0 if reached else misses + 1
            if misses > 1 and d.state is not None:
                d.state = None
                self._changed()
            wait = POLL if reached else 2 if misses == 1 else min(LONGEST_WAIT, 5 * 2 ** min(misses - 2, 5))
            try:
                await asyncio.wait_for(d.wake.wait(), wait)
            except asyncio.TimeoutError:
                pass

    async def _socket(self, d):
        async with self.http.ws_connect(f"ws://{d.address}/ws", heartbeat=30, max_msg_size=BIG) as ws:
            retries = 0
            try:
                async for msg in ws:
                    if msg.type == aiohttp.WSMsgType.TEXT:
                        if not msg.data.startswith("{"):
                            continue
                        data = json.loads(msg.data)
                        if "state" in data:
                            d.ws = ws
                            self._take(d, data)
                        elif data.get("error") == 3 and retries < 5:
                            # The light was out of memory for a moment: it dropped the command, or could not send its state.
                            retries += 1
                            again, d.last = d.last or '{"v":true}', None
                            await asyncio.sleep(0.3)
                            await ws.send_str(again)
                    elif msg.type == aiohttp.WSMsgType.BINARY:
                        # One frame is enough, and a late one must not leave the stream running.
                        await ws.send_str('{"lv":false}')
                        if d.frame and not d.frame.done():
                            d.frame.set_result(msg.data)
            finally:
                d.ws = None
                if d.frame and not d.frame.done():
                    d.frame.set_result(None)

    def _take(self, d, data):
        state, info = data["state"], data.get("info")
        if not isinstance(state, dict):
            raise ValueError("not a WLED answer")
        d.state = state
        if isinstance(info, dict):
            d.info = info
            if info.get("ws") == -1:
                d.sockets = False
            name = words(info.get("name")) or d.name
            if name != d.name or time.time() - d.seen > 86400:
                d.name, d.seen = name, time.time()
                self._spawn(self._save())
            self._learn(d)
        self._changed()

    def _spawn(self, coro):
        task = asyncio.get_running_loop().create_task(coro)
        self.jobs.add(task)
        task.add_done_callback(self.jobs.discard)

    # ---- What a light can do: read once, then only after its presets or its firmware change ----

    def _learn(self, d):
        fs = d.info.get("fs") or {}
        tag = [d.info.get(k) for k in ("vid", "fxcount", "palcount", "cpalcount")]
        if (d.tag == tag and d.presets_at == fs.get("pmt")) or (d.job and not d.job.done()) or time.monotonic() < d.learn_after:
            return
        d.learn_after = time.monotonic() + 60
        d.job = asyncio.create_task(self._study(d, tag, fs.get("pmt")))

    async def _study(self, d, tag, saved_at):
        try:
            if d.tag != tag:
                known = await self.storage.get(f"catalog:{d.key}")
                if not known or known.get("tag") != tag:
                    known = {"tag": tag, **await self._catalog(d)}
                    await self.storage.set(f"catalog:{d.key}", known)
                d.effects, d.palettes, d.tag = known["effects"], known["palettes"], tag
            if d.presets_at != saved_at or d.presets_at is None:
                try:
                    d.presets = await asyncio.to_thread(presets_of, await self._get(d.address, "/presets.json", raw=True, limit=4 * BIG))
                except (LookupError, ValueError):
                    d.presets = []
                d.presets_at = saved_at
            d.names = {e["id"]: e["name"] for e in d.effects}
            d.looks = {p["id"]: p["look"] for p in d.palettes}
            scenes = [{"id": p["id"], "name": p["name"] or self.t("wled.preset_n", n=p["id"]), "look": self._blend(d, p["parts"])}
                      for p in d.presets[:MOST_PRESETS]]
            self.scenes = {**self.scenes, d.key: scenes}
            d.learn_after = 0.0
            self._changed()
        except BAD as e:
            print(f"wled: can't read the presets or effects of {d.address}: {type(e).__name__}", flush=True)

    async def _catalog(self, d):
        names = await self._get(d.address, "/json/eff")
        try:
            data = await self._get(d.address, "/json/fxdata")
        except BAD:
            data = []
        titles = await self._get(d.address, "/json/pal")
        looks, page, last = {}, 0, 0
        while page <= min(last, 50):
            got = await self._get(d.address, f"/json/palx?page={page}")
            last = whole(got.get("m"), 0, 50)
            looks.update({k: gradient(v) for k, v in (got.get("p") or {}).items() if str(k).isdigit()})
            page += 1
            # A small chip serves one page at a time: leave it time for its LEDs.
            await asyncio.sleep(0.08)
        palettes = [{"id": i, "name": words(str(n).lstrip("* "), 40), "look": looks.pop(str(i), [])} for i, n in enumerate(titles[:256])]
        palettes += [{"id": int(k), "name": "", "look": v} for k, v in sorted(looks.items(), key=lambda i: -int(i[0]))]
        return {"effects": effects_of(names[:256], data), "palettes": palettes}

    # ---- State ----

    def _changed(self):
        if not self.pending:
            self.pending = asyncio.get_running_loop().call_later(BATCH, self._publish)

    def _publish(self):
        self.pending = None
        lights = {d.key: self._light(d) for d in self.devices.values()}
        shown = [v for v in lights.values() if v["online"]]
        if shown:
            lights[ALL] = {"on": any(v["on"] for v in shown), "brightness": max(v["brightness"] for v in shown),
                           "nightlight": any(v["nightlight"] for v in shown), "sync": all(v["sync"] for v in shown)}
        self.publish({"connected": bool(shown), "lights": lights})
        self.publish({k: v for k, v in self.scenes.items() if v and k in self.devices}, part="presets")
        self.publish({d.key: {str(s.get("id")): self._segment(d, s) for s in d.segments} for d in self.devices.values() if len(d.segments) > 1},
                     part="segments")

    def _light(self, d):
        s, main = d.state, d.main
        if s is None:
            return {"name": d.name, "online": False, "on": False, "brightness": 0, "nightlight": False, "sync": False}
        on = bool(s.get("on"))
        playing = str(s.get("pl") if whole(s.get("pl"), -1) > 0 else s.get("ps"))
        chosen = next((p for p in d.presets if p["id"] == playing), None)
        kinds = whole(((d.info or {}).get("leds") or {}).get("lc"), default=1)
        live = (d.info or {}).get("live") is True
        return {
            "name": d.name, "online": True, "on": on, "brightness": round(whole(s.get("bri")) / 255, 2) if on else 0,
            **self._style(d, main), "look": self._blend(d, [p for p in d.segments if p.get("on", True)]),
            "moving": on and (live or any(whole(p.get("fx")) for p in d.segments)),
            "source": (words(d.info.get("lm"), 24) or "UDP") if live else "",
            "preset": (chosen["name"] or self.t("wled.preset_n", n=playing)) if chosen else "",
            "playing": {playing: True} if chosen else {},
            "nightlight": bool((s.get("nl") or {}).get("on")), "minutes": whole((s.get("nl") or {}).get("dur"), 1, 255, 60),
            "sync": bool((s.get("udpn") or {}).get("send")), "colors": bool(kinds & 1), "whites": bool(kinds & 7),
        }

    def _style(self, d, s):
        effect, tint = whole(s.get("fx")), whole(s.get("pal"))
        return {"effect": d.names.get(effect, ""), "fx": effect, "pal": tint,
                "color": hexa(shade((s.get("col") or [None])[0]) or (0, 0, 0)),
                "speed": round(whole(s.get("sx")) / 255, 2), "intensity": round(whole(s.get("ix")) / 255, 2)}

    def _segment(self, d, s):
        return {"name": words(s.get("n")) or self.t("wled.segment_n", n=whole(s.get("id")) + 1), "on": bool(s.get("on", True)),
                "brightness": round(whole(s.get("bri"), default=255) / 255, 2), "look": self._blend(d, [s]), **self._style(d, s)}

    def _blend(self, d, parts):
        """What these segments look like at rest: their color, or the colors of their palette."""
        out = []
        for s in parts[:4]:
            own = [shade(c) for c in (s.get("col") if isinstance(s.get("col"), list) else [])[:3]]
            own += [None] * (3 - len(own))
            first = hexa(own[0]) if own[0] else ""
            tint = whole(s.get("pal"))
            look = [first] if not whole(s.get("fx")) else []
            if not look and tint:
                look = [(hexa(own[int(c[1]) - 1]) if own[int(c[1]) - 1] else "") if c.startswith("c") else c for c in d.looks.get(tint, ())]
            look = [c for c in look if c and c != "#000000"] or [hexa(c) for c in own if c and any(c)]
            out += look if len(parts) < 3 else look[::3]
        return out[:12]

    def status(self):
        if self.missing:
            return self.t("wled.isnt_answering", name=", ".join(self.missing))
        away = [d.name for d in self.devices.values() if d.task and d.state is None and d.info is not None]
        if away:
            return self.t("wled.isnt_answering", name=", ".join(away))
        return None if self.devices or not self.idle else self.t("wled.no_light_found")

    # ---- Lists for the pickers ----

    def routes(self):
        return [("GET", "lights", self.lights_route), ("GET", "detected", self.detected_route), ("GET", "presets", self.presets_route),
                ("GET", "effects", self.effects_route), ("GET", "palettes", self.palettes_route), ("GET", "segments", self.segments_route),
                ("GET", "live", self.live_route)]

    async def lights_route(self, req):
        if not self.devices:
            await self.poll()
            for _ in range(30):
                if self.devices:
                    break
                await asyncio.sleep(0.1)
                if any(key is None for key in self.found.values()):
                    await self.poll()
        items = sorted(({"value": d.key, "label": d.name, "icon": "lightbulb"} for d in self.devices.values()), key=lambda i: i["label"].casefold())
        return web.json_response(items if req.query.get("one") else [{"value": ALL, "label": self.t("wled.all_lights"), "icon": "home"}, *items])

    def _asked_for(self, req):
        """The light a picker names, or the one that knows the most when it names all of them."""
        light = req.query.get("light")
        found = self.devices.get(light)
        return found or max(self.devices.values(), key=lambda d: (len(d.presets), len(d.effects)), default=None)

    async def presets_route(self, req):
        light = req.query.get("light")
        if light in self.devices:
            items = [{"value": p["id"], "label": p["name"] or self.t("wled.preset_n", n=p["id"])} for p in self.devices[light].presets]
        else:
            names = dict.fromkeys(p["name"] for d in self.devices.values() for p in d.presets if p["name"])
            items = [{"value": n, "label": n} for n in names]
        return web.json_response(items)

    async def effects_route(self, req):
        d = self._asked_for(req)
        items = [{"value": str(e["id"]), "label": e["name"], "speed": e["speed"], "intensity": e["intensity"], "palette": e["palette"]}
                 for e in (d.effects if d else ()) if not e["matrix"] or d.matrix]
        items = items[:1] + sorted(items[1:], key=lambda i: i["label"].casefold())
        return web.json_response([{"value": "r", "label": self.t("wled.random_effect")}, *items])

    async def palettes_route(self, req):
        d = self._asked_for(req)
        custom = 0
        items = []
        for p in d.palettes if d else ():
            custom += not p["name"]
            items.append({"value": str(p["id"]), "label": p["name"] or self.t("wled.own_palette_n", n=custom), "look": p["look"]})
        return web.json_response([{"value": "r", "label": self.t("wled.random_palette"), "look": []}, *items])

    async def segments_route(self, req):
        d = self.devices.get(req.query.get("light"))
        parts = d.segments if d else []
        return web.json_response([{"value": "", "label": self.t("wled.whole_light")},
                                  *({"value": str(s.get("id")), "label": self._segment(d, s)["name"]} for s in parts if len(parts) > 1)])

    async def live_route(self, req):
        d = self.devices.get(req.query.get("light"))
        return web.json_response({"colors": await self._shot(d) if d else None}, headers={"Cache-Control": "no-store"})

    async def _shot(self, d):
        """The LEDs as they are now. One picture serves every screen for a second: the stream itself is 25 frames a second."""
        if d.ws is None or d.blind > 2:
            return None
        if d.shooting is None or d.shooting.done() and time.monotonic() - d.shot_at > 1:
            d.shooting = asyncio.create_task(self._shoot(d))
        await asyncio.shield(d.shooting)
        return d.shot

    async def _shoot(self, d):
        ws, d.shot = d.ws, None
        d.frame = asyncio.get_running_loop().create_future()
        try:
            await ws.send_str('{"lv":true}')
            async with asyncio.timeout(2):
                d.shot = frame_colors(await d.frame or b"")
        except BAD:
            with contextlib.suppress(*BAD):
                await ws.send_str('{"lv":false}')
        d.blind = 0 if d.shot else d.blind + 1
        d.frame, d.shot_at = None, time.monotonic()

    async def detected_route(self, req):
        if req.query.get("refresh") and not self.scanning and refresh_allowed(self, req):
            self.scanning = True
            try:
                async with asyncio.timeout(8):
                    async with self.lock:
                        await self._unlisten()
                        self.found = {}
                    await self.poll()
                    await asyncio.sleep(SETTLE)
                    await self.poll()
                    await asyncio.sleep(SETTLE / 4)
            except asyncio.TimeoutError:
                pass
            finally:
                self.scanning = False
        nets = await asyncio.to_thread(networks)

        def row(key, label, detail, address, online):
            via = interface_of(address.partition(":")[0], nets)
            return {"id": key, "label": label, "detail": detail, "icon": "palette", "address": address, "via": via["name"] if via else "", "online": online}

        rows = []
        for d in self.devices.values():
            leds = ((d.info or {}).get("leds") or {}).get("count")
            version = words((d.info or {}).get("ver"), 20)
            detail = " · ".join(x for x in (f"WLED {version}" if version else "", self.t("wled.n_leds", n=whole(leds, 0, 99999)) if leds else "") if x)
            rows.append(row(d.key, d.name, detail, d.address, d.state is not None))
        rows += [row(a, a, "", a, False) for a in self.missing]
        return web.json_response({"devices": sorted(rows, key=lambda r: r["label"].casefold()), "scanning": self.scanning,
                                  "scanned": [{"name": n["name"], "ip": n["ip"], "kind": n["kind"]} for n in nets]})

    # ---- Commands ----

    def _targets(self, light):
        light = str(light or "")
        if light and light != ALL:
            if light not in self.devices:
                raise ValueError(self.t("wled.pick_a_light"))
            return [self.devices[light]]
        if not self.devices:
            raise ValueError(self.t("wled.no_light_found"))
        # A light known to be unplugged would hold the button until its request times out.
        return [d for d in self.devices.values() if d.state is not None or not d.task] or list(self.devices.values())

    async def _each(self, light, change):
        async def one(d):
            try:
                await self._fresh(d)
            except BAD as e:
                raise ConnectionError(self.t("wled.isnt_answering", name=d.name)) from e
            body = change(d)
            if not body:
                return
            try:
                await self._send(d, body)
            except BAD as e:
                raise ConnectionError(self.t("wled.isnt_answering", name=d.name)) from e

        targets = self._targets(light)
        done = await asyncio.gather(*(one(d) for d in targets), return_exceptions=True)
        failed = [e for e in done if isinstance(e, Exception)]
        if len(failed) == len(targets):
            raise failed[0]

    async def _fresh(self, d):
        # Without a screen to feed, nothing follows the light: its state may be hours old.
        if d.state is None or d.ws is None and not d.task:
            await self._read(d)

    async def _send(self, d, body):
        text = json.dumps(body, separators=(",", ":"))
        if d.ws is not None and len(text) <= FRAME:
            d.last = text
            await d.ws.send_str(text)
            self._foresee(d, body)
            return
        async with self.http.post(f"http://{d.address}/json/state", json={**body, "v": True}, timeout=TIMEOUT, allow_redirects=False) as r:
            if r.status != 200:
                raise OSError(f"HTTP {r.status}")
            state = json.loads(await read_capped(r, BIG))
        if isinstance(state, dict) and "on" in state:
            self._take(d, {"state": state})

    def _foresee(self, d, body):
        """WLED confirms a change within a second: the screens show it now."""
        state = {**d.state, **{k: body[k] for k in ("on", "bri", "ps") if k in body}}
        for part in ("nl", "udpn"):
            if part in body:
                state[part] = {**(state.get(part) or {}), **body[part]}
        if changes := {s["id"]: s for s in body.get("seg") or ()}:
            state["seg"] = [{**s, **{k: v for k, v in changes.get(s.get("id"), {}).items() if k in ("on", "bri", "sx", "ix") or k in ("fx", "pal") and v != "r"
                                     or k == "col" and shade(v[0])}} for s in d.segments]
        d.state = state
        self._changed()

    def _seg(self, d, segment, **values):
        """The same change for each segment, or for one. Without ids WLED only changes the segments ticked in its own page."""
        parts = d.segments
        if segment not in (None, ""):
            parts = [s for s in parts if str(s.get("id")) == str(segment)]
            if not parts:
                raise ValueError(self.t("wled.pick_a_segment"))
        return {"seg": [{"id": s.get("id"), **values} for s in parts]}

    def _pick(self, items, value, message):
        value = str(value or "").strip()
        for p in items:
            if str(p["id"]) == value:
                return p["id"]
        for p in items:
            if p["name"] and p["name"].casefold() == value.casefold():
                return p["id"]
        raise ValueError(self.t(message))

    async def _studied(self, light):
        for d in self._targets(light):
            try:
                await self._fresh(d)
                if d.job:
                    async with asyncio.timeout(6):
                        await asyncio.shield(d.job)
            except BAD:
                pass

    @action("power", "wled.power", icon="lightbulb", active="wled.lights.{light}.on", fields=[LIGHT, MODE], keywords=["LED", "strip"])
    async def power(self, light=ALL, mode="toggle"):
        # Several lights switch together: if one is on, a toggle turns them all off.
        targets = self._targets(light)
        if mode == "toggle" and len(targets) > 1:
            await asyncio.gather(*(self._fresh(d) for d in targets), return_exceptions=True)
            mode = "off" if any((d.state or {}).get("on") for d in targets) else "on"
        await self._each(light, lambda d: {"on": not d.state.get("on") if mode == "toggle" else mode == "on"})

    @control("brightness", "wled.brightness", icon="sun", value="wled.lights.{light}.brightness", tap="wled.power", fields=[LIGHT])
    async def brightness(self, value=0, light=ALL):
        level = round(share(value) * 255)
        await self._each(light, lambda d: {"on": True, "bri": level, "tt": 2} if level else {"on": False})

    @action("set_brightness", "wled.set_brightness", icon="sun", fields=[
        LIGHT, field("percent", "wled.percent", kind="range", default=50, min=0, max=100, step=1),
        field("change", "wled.how", kind="select", default="set", choices=[["set", "wled.set_to"], ["up", "wled.raise_by"], ["down", "wled.lower_by"]]),
        SEGMENT,
    ])
    async def set_brightness(self, light=ALL, percent=50, change="set", segment=""):
        step = share(float(percent or 0) / 100) * 255

        def level(now):
            return whole(step if change == "set" else now + step if change == "up" else max(1, now - step))

        def body(d):
            part = next((s for s in d.segments if str(s.get("id")) == str(segment)), {})
            if change == "down" and not (d.state.get("on") and part.get("on", True)):
                return None
            if segment not in (None, ""):
                new = level(whole(part.get("bri"), default=255))
                return self._seg(d, segment, **({"on": True, "bri": new} if new else {"on": False}))
            new = level(whole(d.state.get("bri")) if d.state.get("on") else 0)
            return {"on": True, "bri": new} if new else {"on": False}

        await self._each(light, body)

    @action("preset", "wled.apply_preset", icon="palette", active="wled.lights.{light}.playing.{preset}", fields=[
        LIGHT, field("preset", "wled.preset", kind="remote", url="/p/wled/presets?light={light}", custom=True, help="wled.preset_help"),
    ])
    async def preset(self, light=ALL, preset=""):
        await self._studied(light)
        await self._each(light, lambda d: {"ps": int(self._pick(d.presets, preset, "wled.pick_a_preset"))})

    @action("cycle", "wled.change_preset", icon="palette", fields=[
        LIGHT, field("step", "wled.which", kind="select", default="next",
                     choices=[["next", "wled.next"], ["previous", "wled.previous"], ["random", "wled.random"]]),
    ])
    async def cycle(self, light=ALL, step="next"):
        await self._studied(light)

        def body(d):
            ids = sorted(int(p["id"]) for p in d.presets if not p["list"])
            if not ids:
                raise ValueError(self.t("wled.no_presets", name=d.name))
            now = whole(d.state.get("ps"), -1)
            if step == "random":
                return {"ps": random.choice([i for i in ids if i != now] or ids)}
            if step == "previous":
                return {"ps": max((i for i in ids if i < now), default=ids[-1])}
            return {"ps": min((i for i in ids if i > now), default=ids[0])}

        await self._each(light, body)

    @action("effect", "wled.set_effect", icon="sparkle", fields=[
        LIGHT, field("effect", "wled.effect", kind="remote", url="/p/wled/effects?light={light}", custom=True), SEGMENT,
    ])
    async def effect(self, light=ALL, effect="", segment=""):
        await self._studied(light)

        def body(d):
            usable = [e for e in d.effects if e["id"] and (not e["matrix"] or d.matrix)]
            chosen = random.choice(usable)["id"] if effect == "r" and usable else self._pick(d.effects, effect, "wled.pick_an_effect")
            return {"on": True, **self._seg(d, segment, fx=chosen, fxdef=True)}

        await self._each(light, body)

    @action("palette", "wled.set_palette", icon="palette", fields=[
        LIGHT, field("palette", "wled.palette", kind="remote", url="/p/wled/palettes?light={light}", custom=True, help="wled.palette_help"), SEGMENT,
    ])
    async def palette(self, light=ALL, palette="", segment=""):
        await self._studied(light)

        def body(d):
            chosen = random.choice(d.palettes)["id"] if palette == "r" and d.palettes else self._pick(d.palettes, palette, "wled.pick_a_palette")
            return {"on": True, **self._seg(d, segment, pal=chosen)}

        await self._each(light, body)

    @action("color", "wled.set_color", icon="drop", fields=[
        LIGHT, field("color", "wled.color", kind="bgcolor", source="on"),
        field("plain", "wled.plain", kind="bool", default=True, help="wled.plain_help"), SEGMENT,
    ])
    async def color(self, light=ALL, color="", plain=True, segment=""):
        rgb = keyart.rgb(color, "#010203")
        if not color or rgb == (1, 2, 3):
            raise ValueError(self.t("wled.pick_a_color"))
        await self._each(light, lambda d: {"on": True, **self._seg(d, segment, col=[list(rgb)], **({"fx": 0} if plain else {}))})

    @action("white", "wled.set_white", icon="sun", fields=[
        LIGHT, field("kelvin", "wled.kelvin", kind="range", default=2700, min=2000, max=6500, step=100, help="wled.kelvin_help"), SEGMENT,
    ])
    async def white(self, light=ALL, kelvin=2700, segment=""):
        kelvin = whole(kelvin, 1900, 10000, 2700)

        def body(d):
            kinds = whole(((d.info or {}).get("leds") or {}).get("lc"), default=1)
            values = {"fx": 0}
            if kinds & 4:
                values["cct"] = kelvin
            # WLED turns a color given as a number into that white itself. Strips with white LEDs use those instead.
            values["col"] = [[0, 0, 0, 255]] if kinds & 2 else [kelvin]
            return {"on": True, **self._seg(d, segment, **values)}

        await self._each(light, body)

    @action("tune", "wled.tune", icon="sliders", fields=[
        LIGHT, field("speed", "wled.speed", kind="number", help="wled.tune_help"), field("intensity", "wled.intensity", kind="number"), SEGMENT,
    ])
    async def tune(self, light=ALL, speed=None, intensity=None, segment=""):
        values = {k: round(share(float(v) / 100) * 255) for k, v in (("sx", speed), ("ix", intensity)) if v not in (None, "")}
        if values:
            await self._each(light, lambda d: self._seg(d, segment, **values))

    @control("speed", "wled.speed_control", icon="gauge", value="wled.lights.{light}.speed", fields=[LIGHT])
    async def speed(self, value=0, light=ALL):
        await self._each(light, lambda d: self._seg(d, "", sx=round(share(value) * 255)))

    @control("intensity", "wled.intensity_control", icon="sliders", value="wled.lights.{light}.intensity", fields=[LIGHT])
    async def intensity(self, value=0, light=ALL):
        await self._each(light, lambda d: self._seg(d, "", ix=round(share(value) * 255)))

    @action("segment", "wled.segment_power", icon="lightbulb", active="wled_segments.{light}.{segment}.on", fields=[
        field("light", "wled.light", kind="remote", url="/p/wled/lights?one=1"),
        field("segment", "wled.segment", kind="remote", url="/p/wled/segments?light={light}"), MODE,
    ])
    async def segment(self, light="", segment="", mode="toggle"):
        def body(d):
            part = next((s for s in d.segments if str(s.get("id")) == str(segment)), None)
            if part is None:
                raise ValueError(self.t("wled.pick_a_segment"))
            return self._seg(d, segment, on=not part.get("on", True) if mode == "toggle" else mode == "on")

        await self._each(light, body)

    @action("nightlight", "wled.nightlight", icon="moon", active="wled.lights.{light}.nightlight", fields=[
        LIGHT, field("minutes", "wled.minutes", kind="number", default=30, help="wled.nightlight_help"), MODE,
    ])
    async def nightlight(self, light=ALL, minutes=30, mode="toggle"):
        def body(d):
            on = not (d.state.get("nl") or {}).get("on") if mode == "toggle" else mode == "on"
            # Mode 1 fades the brightness slowly down to 0.
            return {"on": True, "nl": {"on": True, "dur": whole(minutes, 1, 255, 30), "mode": 1, "tbri": 0}} if on else {"nl": {"on": False}}

        await self._each(light, body)

    @action("sync", "wled.sync", icon="refresh", active="wled.lights.{light}.sync", fields=[LIGHT, MODE])
    async def sync(self, light=ALL, mode="toggle"):
        await self._each(light, lambda d: {"udpn": {"send": not (d.state.get("udpn") or {}).get("send") if mode == "toggle" else mode == "on"}})

    # ---- For the Lights extension, which drives these lights together with the others ----

    def lamps(self):
        out = {}
        for d in self.devices.values():
            s = self._light(d)
            out[d.key] = {"name": d.name, "color": bool(s.get("colors")), "white": bool(s.get("whites")), "leds": 0 if d.matrix else whole(((d.info or {}).get("leds") or {}).get("count"), 0, 99999), "state": {
                "on": s["on"], "level": s["brightness"], "look": next(iter(s["look"]), ""),
                "kept": [{k: part[k] for k in ("id", "on", "bri", "fx", "sx", "ix", "pal", "col", "cct") if k in part} for part in d.segments],
            } if s["online"] else None}
        return out

    async def set_lamp(self, lamp, fade=0, soft=False, on=None, level=None, color=None, kelvin=None):
        def body(d):
            if on is False:
                return {"on": False, "tt": round(fade / 100)}
            out = {**({} if soft else {"on": True}), "tt": round(fade / 100)}
            if level is not None:
                out["bri"] = max(1, round(level * 255))
            if color is not None:
                out.update(self._seg(d, "", fx=0, col=[list(color)]))
            return out

        if kelvin is not None:
            await self.white(lamp, kelvin)
        if color is not None or kelvin is None or level is not None:
            await self._each(lamp, body)

    async def paint_lamp(self, lamp, colors):
        """Shows a color per LED for two seconds, then the light goes back to its own look unless more follow."""
        d = self.devices[lamp]
        host = str(d.address).partition(":")[0]
        port = whole((d.info or {}).get("udpport"), 1, 65535, 21324)
        ip, until = self.places.get(host, ("", 0))
        if time.monotonic() > until:
            ip = (await asyncio.get_running_loop().getaddrinfo(host, port, family=socket.AF_INET, type=socket.SOCK_DGRAM))[0][4][0]
            self.places[host] = ip, time.monotonic() + 60
        if not self.udp:
            self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.udp.setblocking(False)
        for first in range(0, len(colors), LEDS_A_PACKET):
            self.udp.sendto(bytes([4, 2, first >> 8, first & 255, *(c for color in colors[first:first + LEDS_A_PACKET] for c in color)]), (ip, port))

    async def restore_lamp(self, lamp, kept):
        await self._each(lamp, lambda d: {"on": True, "seg": kept})

    # ---- Stream Deck ----

    def stream_deck(self, w, wide, high):
        lights = {k: v for k, v in ((self.host.state.get("wled") or {}).get("lights") or {}).items() if k != ALL}
        if not lights:
            return keyart.away("palette")

        def face(key, icon="lightbulb"):
            s = lights[key]
            level = keyart.part(s.get("brightness") or 0) if s["on"] else 0
            return {"t": "icon", "icon": icon, "foot": s["name"], "fill": (s.get("look") or [None])[0] if s["on"] else None, "off": not s["on"],
                    "do": [{"do": "wled.power", "light": key, "mode": "toggle"}],
                    "slide": {"at": level, "do": {"do": "wled.set_brightness", "light": key}, "key": "percent", "most": 100}}

        if w.get("type") == "wled.lights":
            picked = [str(x.get("value") if isinstance(x, dict) else x) for x in w.get("lights") or []]
            return {"faces": [face(k) for k in (picked or lights) if k in lights], "more": True}
        key = w.get("light") if w.get("light") in lights else next(iter(lights))
        scenes = (self.host.state.get("wled_presets") or {}).get(key) or []
        return {"faces": [face(key), *({"t": "words", "text": p["name"], "fill": (p["look"] or [None])[0],
                                        "do": [{"do": "wled.preset", "light": key, "preset": p["id"]}]} for p in scenes)], "more": True}

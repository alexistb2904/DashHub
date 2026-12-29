import asyncio
import colorsys
import contextlib
import json
import math
import re
import socket
import time

import aiohttp
from aiohttp import web

from dashhub.api import Plugin, action, button, control, field, slider
from dashhub.platform.interfaces import interface_of, networks, refresh_allowed

DISCOVERY = "https://discovery.meethue.com"
SERVICE = "_hue._tcp.local."
SETTLE = 2
PAIR_EVERY = 3
PAIR_TRIES = 100
TIMEOUT = aiohttp.ClientTimeout(total=3)
CLIP_TIMEOUT = aiohttp.ClientTimeout(total=10, sock_connect=3)
# The bridge sends no heartbeat: a stream silent for that long is opened again, in case the PC slept or the link died.
STREAM_TIMEOUT = aiohttp.ClientTimeout(total=None, sock_connect=3, sock_read=300)
LIVE_EVERY = 60
UNUSED = 150
RETRY = 5
PROBE_EVERY = 300
KINDS = {"light", "grouped_light", "room", "zone", "device", "zigbee_connectivity", "scene"}
LOST = ("disconnected", "connectivity_issue")
UNAUTHORIZED = 1
BAD = (aiohttp.ClientError, OSError, ValueError, LookupError, TypeError, AttributeError)
MODES = [["toggle", "hue.toggle"], ["on", "hue.turn_on"], ["off", "hue.turn_off"]]
LIGHT = field("light", "hue.light_or_room", kind="remote", url="/p/hue/lights")


def xy(color):
    color = str(color or "").strip().lower()
    if m := re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", color):
        digits = m[1] if len(m[1]) == 6 else "".join(c * 2 for c in m[1])
        rgb = [int(digits[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        r, g, b = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    elif m := re.fullmatch(r"oklch\(([\d.]+) ([\d.]+) ([\d.]+)\)", color):
        lightness, chroma, hue = map(float, m.groups())
        a, bb = chroma * math.cos(math.radians(hue)), chroma * math.sin(math.radians(hue))
        lc = (lightness + 0.3963377774 * a + 0.2158037573 * bb) ** 3
        mc = (lightness - 0.1055613458 * a - 0.0638541728 * bb) ** 3
        sc = (lightness - 0.0894841775 * a - 1.2914855480 * bb) ** 3
        r, g, b = [max(0.0, min(1.0, v)) for v in (
            4.0767416621 * lc - 3.3077115913 * mc + 0.2309699292 * sc,
            -1.2684380046 * lc + 2.6097574011 * mc - 0.3413193965 * sc,
            -0.0041960863 * lc - 0.7034186147 * mc + 1.7076147010 * sc,
        )]
    else:
        return None
    x = r * 0.664511 + g * 0.154324 + b * 0.162028
    y = r * 0.283881 + g * 0.668433 + b * 0.047685
    z = r * 0.000088 + g * 0.072310 + b * 0.986039
    total = x + y + z
    return [round(x / total, 4), round(y / total, 4)] if total else None


def hue_sat(x, y):
    if not y:
        return 0, 0
    x, z = x / y, (1 - x - y) / y
    rgb = [max(0, c) for c in (
        x * 1.656492 - 0.354851 - z * 0.255038,
        -x * 0.707196 + 1.655397 + z * 0.036152,
        x * 0.051713 - 0.121364 + z * 1.011530,
    )]
    top = max(rgb) or 1
    return colorsys.rgb_to_hsv(*(12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055 for c in (c / top for c in rgb)))[:2]


def number(resource):
    """The id this light, room or scene has in API v1, which the saved widgets use."""
    return (resource.get("id_v1") or resource["id"]).rpartition("/")[2]


def title(resource):
    return (resource.get("metadata") or {}).get("name") or ""


def modern(body):
    """An API v1 change, as API v2 wants it."""
    out = {}
    if "on" in body:
        out["on"] = {"on": body["on"]}
    if "bri" in body:
        out["dimming"] = {"brightness": round(body["bri"] / 2.54, 2)}
    if "xy" in body:
        out["color"] = {"xy": dict(zip("xy", body["xy"]))}
    if "ct" in body:
        out["color_temperature"] = {"mirek": body["ct"]}
    if "transitiontime" in body:
        out["dynamics"] = {"duration": body["transitiontime"] * 100}
    return out


async def browse(net):
    from zeroconf.asyncio import AsyncServiceBrowser, AsyncServiceInfo, AsyncZeroconf

    names = set()
    zc = None
    try:
        zc = AsyncZeroconf(interfaces=[net["ip"]])
        browser = AsyncServiceBrowser(zc.zeroconf, SERVICE, handlers=[
            lambda zeroconf, service_type, name, state_change: names.add(name)])
        await asyncio.sleep(SETTLE)
        await browser.async_cancel()
        found = []
        for name in names:
            info = AsyncServiceInfo(SERVICE, name)
            if await info.async_request(zc.zeroconf, 1000) and info.parsed_addresses():
                found.append(info.parsed_addresses()[0])
        return found
    except Exception as e:
        print(f"hue: mDNS unavailable on {net['name']}: {e!r}", flush=True)
        return []
    finally:
        if zc:
            await zc.async_close()


class Hue(Plugin):
    id = "hue"
    category = "lights"
    keywords = ["Philips Hue", "Signify"]
    scope = "network"
    opt_in = True
    name = "hue.name"
    description = "hue.description"
    setup_help = "hue.setup_help"
    icon = "hue"
    interval = 2
    on_demand = True
    settings = [
        field("detected", "hue.detected", kind="devices", url="/p/hue/detected"),
        field("bridge", "hue.bridge_address", help="hue.bridge_address_help"),
    ]
    presets = [
        button("hue.light_action", "sun", "hue.light", mode="toggle"),
        slider("hue.brightness", "sun", "hue.brightness"),
    ]

    async def start(self):
        self.lights, self.groups = {}, {}
        self.pairing = self.listener = self.unused = None
        self.v2, self.known, self.late = None, {}, None
        self.synced, self.probed, self.lock, self.opened = 0, 0, asyncio.Lock(), asyncio.Event()
        self.found, self.scanned = [], False
        try:
            self.saved = json.loads(self._token().read_text("utf-8"))
        except (OSError, ValueError):
            self.saved = {}
        self.problem = "connecting"
        if not self.saved.get("username"):
            self._pair_again()
        self.publish(self._state())

    async def stop(self):
        if self.pairing:
            self.pairing.cancel()
        self.saved = {}
        self._drop()

    async def configure(self):
        self._drop()
        self.problem = "connecting"
        if not self.saved.get("username"):
            self._pair_again()

    def status(self):
        return None if self.problem == "ready" else self.t({
            "connecting": "hue.connecting", "find": "hue.looking", "none": "hue.no_bridge_found",
            "button": "hue.press_the_button", "late": "hue.too_late",
        }.get(self.problem, "hue.isnt_answering"))

    def routes(self):
        return [("GET", "lights", self.lights_route), ("GET", "scenes", self.scenes_route),
                ("GET", "detected", self.detected_route)]

    async def lights_route(self, _):
        if not self.lights:
            await self.poll()
        items = [{"value": f"light-{k}", "label": v.get("name") or k, "group": self.t("hue.lights"), "icon": "sun"}
                 for k, v in self.lights.items()]
        items += [{"value": f"room-{k}", "label": v.get("name") or k, "group": self.t("hue.rooms"), "icon": "home"}
                  for k, v in self.groups.items()]
        return web.json_response(items)

    async def scenes_route(self, _):
        if not self.lights:
            await self.poll()
        if self.v2:
            items = [{"value": number(s), "label": title(s) or number(s), "icon": "star",
                      "group": title(self.known.get((s.get("group") or {}).get("rid")) or {})} for s in self._all("scene")]
            return web.json_response(sorted(items, key=lambda i: (i["group"], i["label"])))
        try:
            scenes = await self._call("GET", "/scenes")
        except BAD:
            return web.json_response([])
        rooms = {k: g.get("name") for k, g in self.groups.items()}
        items = [{"value": k, "label": s.get("name") or k, "group": rooms.get(s.get("group")) or "", "icon": "star"}
                 for k, s in scenes.items() if not s.get("recycle")]
        return web.json_response(sorted(items, key=lambda i: (i["group"], i["label"])))

    async def _nets(self):
        try:
            return await asyncio.to_thread(networks)
        except Exception as e:
            print(f"hue: can't list the network interfaces: {e!r}", flush=True)
            return []

    async def _cloud(self):
        try:
            async with self.http.get(DISCOVERY, timeout=TIMEOUT) as r:
                return [str(b["internalipaddress"]) for b in await r.json(content_type=None)]
        except BAD:
            return []

    async def _mdns(self, nets):
        found = await asyncio.gather(*(browse(n) for n in nets))
        return [a for part in found for a in part]

    async def _scan(self):
        cloud, local = await asyncio.gather(self._cloud(), self._mdns(await self._nets()))
        self.found, self.scanned = list(dict.fromkeys(cloud + local)), True

    async def _ask(self, method, address, path, body=None):
        """Recent bridges refuse plain HTTP, the round ones only speak that. A bridge signs its own certificate, so it isn't checked."""
        try:
            async with self.http.request(method, f"https://{address}{path}", json=body, timeout=TIMEOUT, ssl=False) as r:
                return await r.json(content_type=None)
        except (aiohttp.ClientError, OSError, ValueError):
            async with self.http.request(method, f"http://{address}{path}", json=body, timeout=TIMEOUT) as r:
                return await r.json(content_type=None)

    async def _probe(self, address):
        try:
            info = await self._ask("GET", address, "/api/config")
            return {"id": str(info["bridgeid"]), "label": str(info.get("name") or ""), "detail": str(info.get("modelid") or "")}
        except BAD:
            return None

    async def detected_route(self, req):
        if not self.scanned or (req.query.get("refresh") and refresh_allowed(self, req)):
            try:
                await asyncio.wait_for(self._scan(), 6)
            except asyncio.TimeoutError:
                self.scanned = True
        nets = await self._nets()
        addresses = [a for a in dict.fromkeys([str(self.config.get("bridge") or "").strip(), self.saved.get("bridge", ""),
                                               *self.found]) if a]
        probes = await asyncio.gather(*(self._probe(a) for a in addresses))
        devices = {}
        for address, probe in zip(addresses, probes):
            n = interface_of(address.rsplit(":", 1)[0], nets)
            device = {"id": address, "label": self.t("hue.name"), "detail": "", **(probe or {}), "icon": "sun",
                      "address": address, "via": n["name"] if n else "", "online": probe is not None}
            devices.setdefault(device["id"], device)
        return web.json_response({"devices": list(devices.values()), "scanning": False,
                                  "scanned": [{"name": n["name"], "ip": n["ip"], "kind": n["kind"]} for n in nets]})

    def _token(self):
        return self.data_dir / "hue.token.json"

    def _address(self):
        return str(self.config.get("bridge") or "").strip() or self.saved.get("bridge", "")

    def _pair_again(self):
        if self.pairing:
            self.pairing.cancel()
        self.problem = "connecting"
        self.pairing = asyncio.create_task(self._pair())

    def _forget(self):
        self._drop()
        self.saved = {}
        self._token().unlink(missing_ok=True)
        self._pair_again()

    async def _pair(self):
        address = str(self.config.get("bridge") or "").strip()
        if not address:
            self.problem = "find"
            found = await self._cloud() or await self._mdns(await self._nets())
            if not found:
                self.problem = "none"
                return
            address = found[0]
        for _ in range(PAIR_TRIES):
            try:
                answer = (await self._ask("POST", address, "/api", {"devicetype": f"dashhub#{socket.gethostname()[:19]}"}))[0]
                if "success" in answer:
                    self.saved = {"bridge": address, "username": answer["success"]["username"]}
                    self._token().write_text(json.dumps(self.saved), "utf-8")
                    self.problem = "connecting"
                    self.refresh()
                    return
                self.problem = "button"
            except BAD:
                self.problem = "off"
            await asyncio.sleep(PAIR_EVERY)
        self.problem = "late"

    # ---- API v2: the bridge sends each change as it happens ----

    async def _speaks_v2(self):
        try:
            async with self.http.get(f"https://{self._address()}/clip/v2/resource", timeout=TIMEOUT, ssl=False) as r:
                return r.status in (401, 403)
        except BAD:
            return False

    async def _clip(self, method, path="", body=None):
        try:
            async with self.http.request(method, f"https://{self._address()}/clip/v2/resource{path}", json=body, timeout=CLIP_TIMEOUT,
                                         headers={"hue-application-key": self.saved["username"]}, ssl=False) as r:
                if r.status in (401, 403):
                    # Another device may have taken the address of the bridge: its refusal says nothing about the key.
                    if not await self._probe(self._address()):
                        raise ConnectionError(self.t("hue.isnt_answering"))
                    self._forget()
                    raise ValueError(self.t("hue.press_the_button"))
                # 207 means that some lights of the room didn't get it, not that the bridge refused.
                if r.status >= 400:
                    raise ValueError(self.t("hue.refused"))
                return (await r.json(content_type=None))["data"]
        except (aiohttp.ClientError, OSError) as e:
            self.synced = 0
            raise ConnectionError(self.t("hue.isnt_answering")) from e

    def _all(self, *kinds):
        return sorted((r for r in self.known.values() if r["type"] in kinds), key=title)

    def _quiet(self):
        if self.unused:
            self.unused.cancel()
        if self.listener:
            self.listener.cancel()
        self.unused = self.listener = None

    def _drop(self):
        self._quiet()
        self.v2 = None

    async def _sync(self):
        async with self.lock:
            if self.unused:
                self.unused.cancel()
            self.unused = asyncio.get_running_loop().call_later(UNUSED, self._quiet)
            listening = self.listener and not self.listener.done()
            if listening and time.monotonic() - self.synced < LIVE_EVERY / 2:
                return
            self.late = []
            try:
                if not listening:
                    self.opened.clear()
                    self.listener = asyncio.create_task(self._listen())
                    # The stream first, or a change made between the reading and the stream would be missed.
                    with contextlib.suppress(asyncio.TimeoutError):
                        await asyncio.wait_for(self.opened.wait(), 3)
                found = await self._clip("GET")
                self.known = {r["id"]: r for r in found if r.get("type") in KINDS}
                missed = self.late
            finally:
                self.late = None
            self._apply(missed)
            self.synced = time.monotonic()

    async def _listen(self):
        try:
            async with self.http.get(f"https://{self._address()}/eventstream/clip/v2", timeout=STREAM_TIMEOUT, ssl=False, read_bufsize=2 ** 20,
                                     headers={"hue-application-key": self.saved["username"], "Accept": "text/event-stream"}) as r:
                r.raise_for_status()
                self.opened.set()
                async for line in r.content:
                    if line.startswith(b"data:"):
                        self._apply(json.loads(line[5:]))
                        if self.problem == "ready":
                            self.publish(self._state())
        except BAD:
            pass
        self.opened.set()
        await asyncio.sleep(RETRY)
        self.refresh()

    def _apply(self, events):
        if self.late is not None:
            self.late += events
        for event in events:
            for part in event.get("data") or []:
                old = self.known.get(part["id"])
                if event.get("type") == "delete":
                    self.known.pop(part["id"], None)
                elif old:
                    self.known[part["id"]] = {**old, **{k: {**old[k], **v} if isinstance(v, dict) and isinstance(old.get(k), dict) else v
                                                        for k, v in part.items()}}
                elif event.get("type") == "add" and part.get("type") in KINDS:
                    self.known[part["id"]] = part
        self._rebuild()

    def _rebuild(self):
        """The lights and rooms in the shape of API v1, which the rest of the extension reads."""
        lost = {r["owner"]["rid"] for r in self._all("zigbee_connectivity") if r.get("status") in LOST}
        lights, owners = {}, {}
        for r in self._all("light"):
            owner = r["owner"]["rid"]
            state = {"on": r["on"]["on"], "reachable": owner not in lost}
            if r.get("dimming"):
                state["bri"] = r["dimming"]["brightness"] * 2.54
            if r.get("color"):
                x, y = r["color"]["xy"]["x"], r["color"]["xy"]["y"]
                hue, sat = hue_sat(x, y)
                state.update(xy=[x, y], hue=hue * 65536, sat=sat * 254)
            if r.get("color_temperature"):
                state.update(ct=r["color_temperature"].get("mirek"), colormode="ct" if r["color_temperature"].get("mirek_valid") else "xy")
            lights[number(r)] = {"name": title(r) or title(self.known.get(owner) or {}), "id": r["id"], "state": state}
            owners[number(r)] = {r["id"], owner}
        groups = {}
        for r in self._all("room", "zone"):
            inside = {c["rid"] for c in r.get("children") or []}
            rid = next((s["rid"] for s in r.get("services") or [] if s["rtype"] == "grouped_light"), "")
            groups[number(r)] = {"name": title(r), "id": rid, "lights": [k for k, ids in owners.items() if ids & inside],
                                 "state": {"any_on": ((self.known.get(rid) or {}).get("on") or {}).get("on")}}
        self.lights, self.groups = lights, groups

    async def _put(self, path, body):
        if not self.v2:
            await self._call("PUT", path, body)
            return
        _, kind, n, _ = path.split("/")
        rid = (self.lights if kind == "lights" else self.groups)[n]["id"]
        body = modern(body)
        reach = ((self.known.get(rid) or {}).get("color_temperature") or {}).get("mirek_schema")
        if reach and "color_temperature" in body:
            body["color_temperature"]["mirek"] = max(reach["mirek_minimum"], min(reach["mirek_maximum"], body["color_temperature"]["mirek"]))
        await self._clip("PUT", f"/{'light' if kind == 'lights' else 'grouped_light'}/{rid}", body)
        self._apply([{"type": "update", "data": [{"id": rid, **body}]}])

    # ---- API v1, for the round bridges ----

    async def _call(self, method, path, body=None):
        if not self.saved.get("username"):
            raise ConnectionError(self.status())
        url = f"http://{self._address()}/api/{self.saved['username']}{path}"
        try:
            async with self.http.request(method, url, json=body, timeout=TIMEOUT) as r:
                data = await r.json(content_type=None)
        except (aiohttp.ClientError, OSError) as e:
            raise ConnectionError(self.t("hue.isnt_answering")) from e
        errors = [item["error"] for item in data if "error" in item] if isinstance(data, list) else []
        if any(e.get("type") == UNAUTHORIZED for e in errors):
            self._forget()
            raise ValueError(self.t("hue.press_the_button"))
        if errors:
            raise ValueError(self.t("hue.refused"))
        return data

    async def poll(self):
        if not self.saved.get("username"):
            return self._state()
        try:
            if not self.v2 and (self.v2 is None or time.monotonic() - self.probed > PROBE_EVERY):
                self.v2, self.probed = await self._speaks_v2(), time.monotonic()
            if self.v2:
                await self._sync()
            else:
                self.lights = await self._call("GET", "/lights")
                groups = await self._call("GET", "/groups")
                self.groups = {k: g for k, g in groups.items() if g.get("type") in ("Room", "Zone")}
            self.problem = "ready"
        except BAD:
            if self.saved.get("username"):
                self.problem = "off"
                self._drop()
        self.interval = LIVE_EVERY if self.v2 else Hue.interval
        return self._state()

    def _state(self):
        ready = self.problem == "ready"
        names, on, level, reachable = {}, {}, {}, {}
        live = {}
        for k, light in self.lights.items():
            s = light.get("state") or {}
            names[f"light-{k}"] = light.get("name") or k
            reachable[f"light-{k}"] = bool(s.get("reachable", True)) if ready else None
            if ready and s.get("reachable", True):
                live[k] = s
            on[f"light-{k}"] = s.get("on") if k in live else None
            level[f"light-{k}"] = round(s["bri"] / 254, 3) if k in live and "bri" in s else None
        for k, group in self.groups.items():
            members = [live[i] for i in group.get("lights") or [] if i in live]
            levels = [s["bri"] for s in members if s.get("on") and "bri" in s] or [s["bri"] for s in members if "bri" in s]
            names[f"room-{k}"] = group.get("name") or k
            on[f"room-{k}"] = (group.get("state") or {}).get("any_on") if ready else None
            level[f"room-{k}"] = round(sum(levels) / len(levels) / 254, 3) if levels else None
        return {"connected": ready, "names": names, "on": on, "brightness": level, "reachable": reachable}

    # ---- For the Lights extension, which drives these lights together with the others ----

    def lamps(self):
        out = {}
        for k, light in self.lights.items():
            s = light.get("state") or {}
            live = self.problem == "ready" and s.get("reachable", True)
            white = s.get("colormode") == "ct" or "hue" not in s
            out[k] = {"name": light.get("name") or k, "color": "xy" in s, "white": "ct" in s, "state": {
                "on": bool(s.get("on")), "level": round(s.get("bri", 254) / 254, 3) if s.get("on") else 0,
                **({"kelvin": round(1e6 / (s.get("ct") or 370))} if white else {"hue": s["hue"] * 360 / 65536, "saturation": s.get("sat", 0) / 2.54}),
            } if live else None}
        return out

    async def set_lamp(self, lamp, fade=0, soft=False, on=None, level=None, color=None, kelvin=None):
        body = {**({} if soft else {"on": on is not False}), **({"transitiontime": round(fade / 100)} if fade else {})}
        if level is not None:
            body["bri"] = max(1, min(254, round(level * 254)))
        if color is not None and (point := xy("#{:02x}{:02x}{:02x}".format(*color))):
            body["xy"] = point
        if kelvin is not None:
            body["ct"] = max(153, min(500, round(1e6 / kelvin)))
        path, _ = self._target(f"light-{lamp}")
        await self._put(path, body)

    # ---- Actions ----

    def _target(self, light):
        if self.problem != "ready":
            raise ConnectionError(self.status())
        kind, _, n = str(light or "").partition("-")
        if kind == "light" and n in self.lights:
            return f"/lights/{n}/state", [self.lights[n]]
        if kind == "room" and n in self.groups:
            return f"/groups/{n}/action", [self.lights[i] for i in self.groups[n].get("lights") or [] if i in self.lights]
        raise ValueError(self.t("hue.pick_a_light_or_room"))

    @staticmethod
    def _can(members, key):
        return any(key in (m.get("state") or {}) for m in members)

    @action("light", "hue.light_action", icon="sun", active="hue.on.{light}", fields=[
        LIGHT, field("mode", "hue.what_to_do", kind="select", default="toggle", choices=MODES),
    ])
    async def light(self, light="", mode="toggle"):
        path, _ = self._target(light)
        on = mode == "on" or (mode == "toggle" and not self._state()["on"].get(light))
        await self._put(path, {"on": on})

    @control("brightness", "hue.brightness", icon="sun", value="hue.brightness.{light}", tap="hue.light", fields=[LIGHT])
    async def brightness(self, value=0, light=""):
        path, _ = self._target(light)
        level = max(0.0, min(1.0, float(value or 0)))
        await self._put(path, {"on": True, "bri": max(1, round(level * 254))} if level else {"on": False})

    @action("set_brightness", "hue.brightness", icon="sun", fields=[
        LIGHT, field("percent", "hue.percent", kind="number", default=50),
    ])
    async def set_brightness(self, light="", percent=50):
        await self.brightness(float(percent or 0) / 100, light)

    @action("color", "hue.color_action", icon="drop", fields=[LIGHT, field("color", "hue.color", kind="bgcolor", source="on")])
    async def color(self, light="", color=""):
        path, members = self._target(light)
        if not self._can(members, "xy"):
            raise ValueError(self.t("hue.no_colors"))
        point = xy(color)
        if point is None:
            raise ValueError(self.t("hue.pick_a_color"))
        await self._put(path, {"on": True, "xy": point})

    @action("white", "hue.white_action", icon="sun", fields=[
        LIGHT, field("kelvin", "hue.kelvin", kind="number", default=2700, help="hue.kelvin_help"),
    ])
    async def white(self, light="", kelvin=2700):
        path, members = self._target(light)
        if not self._can(members, "ct"):
            raise ValueError(self.t("hue.no_white_temperature"))
        await self._put(path, {"on": True, "ct": max(153, min(500, round(1e6 / max(float(kelvin or 2700), 1))))})

    @action("scene", "hue.scene_action", icon="star", fields=[field("scene", "hue.scene", kind="remote", url="/p/hue/scenes")])
    async def scene(self, scene=""):
        if not re.fullmatch(r"[\w-]+", str(scene or "")):
            raise ValueError(self.t("hue.pick_a_scene"))
        if self.v2 is None:
            await self.poll()
        if self.v2:
            rid = next((s["id"] for s in self._all("scene") if number(s) == scene), None)
            if not rid:
                raise ValueError(self.t("hue.pick_a_scene"))
            await self._clip("PUT", f"/scene/{rid}", {"recall": {"action": "active"}})
            return
        found = await self._call("GET", f"/scenes/{scene}")
        await self._call("PUT", f"/groups/{found.get('group') or 0}/action", {"scene": scene})

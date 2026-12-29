import asyncio
import colorsys
import math
import re

import aiohttp
from aiohttp import web

from dashhub.api import Plugin, action, button, control, field, slider
from dashhub.platform.interfaces import interface_of, networks, refresh_allowed

PORT = 9123
SERVICE = "_elg._tcp.local."
MDNS = True
SETTLE = 2
TIMEOUT = aiohttp.ClientTimeout(total=3)
BAD = (aiohttp.ClientError, OSError, ValueError, LookupError, TypeError, AttributeError)
MODES = [["toggle", "elgato.toggle"], ["on", "elgato.turn_on"], ["off", "elgato.turn_off"]]
LIGHT = field("light", "elgato.light", kind="remote", url="/p/elgato/lights")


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


class Elgato(Plugin):
    id = "elgato"
    category = "lights"
    keywords = ["Elgato Key Light", "Ring Light", "Light Strip"]
    scope = "network"
    opt_in = True
    name = "elgato.name"
    description = "elgato.description"
    icon = "elgato"
    interval = 3
    on_demand = True
    settings = [
        field("detected", "elgato.detected", kind="devices", url="/p/elgato/detected"),
        field("addresses", "elgato.addresses", kind="list", help="elgato.addresses_help"),
    ]
    presets = [
        button("elgato.light_action", "sun", "elgato.light", mode="toggle"),
        slider("elgato.brightness", "sun", "elgato.brightness"),
    ]

    async def start(self):
        self.lights = {}
        self.ids = {}
        self.found = {}
        self.missing = []
        self.addresses = []
        self.zc = None
        self.scanning = False
        self.lock = asyncio.Lock()
        self.publish(self._state())
        await self._listen()

    async def stop(self):
        await self._unlisten()

    async def _nets(self):
        try:
            return await asyncio.to_thread(networks)
        except Exception as e:
            print(f"elgato: can't list the network interfaces: {e!r}", flush=True)
            return []

    async def _listen(self):
        if not MDNS:
            return
        from zeroconf.asyncio import AsyncServiceBrowser, AsyncZeroconf

        ips = list(dict.fromkeys(n["ip"] for n in await self._nets()))
        for options in ({"interfaces": ips}, {}) if ips else ({},):
            try:
                self.zc = AsyncZeroconf(**options)
                self.browser = AsyncServiceBrowser(self.zc.zeroconf, SERVICE, handlers=[self._seen])
                return
            except (OSError, RuntimeError, ValueError) as e:
                print(f"elgato: mDNS unavailable: {e!r}", flush=True)
                self.zc = None

    async def _unlisten(self):
        zc, self.zc = self.zc, None
        if zc:
            await self.browser.async_cancel()
            await zc.async_close()

    async def _rescan(self):
        await self._unlisten()
        await self._listen()
        await asyncio.sleep(SETTLE)
        await self.poll()

    def status(self):
        if self.missing:
            return self.t("elgato.isnt_answering", name=", ".join(self.missing))
        return None if self.lights else self.t("elgato.no_light_found")

    def routes(self):
        return [("GET", "lights", self.lights_route), ("GET", "detected", self.detected_route)]

    async def lights_route(self, _):
        return web.json_response(sorted(({"value": k, "label": v["name"], "icon": "sun"} for k, v in self.lights.items()),
                                        key=lambda i: i["label"]))

    async def detected_route(self, req):
        if req.query.get("refresh") and not self.scanning and refresh_allowed(self, req):
            self.scanning = True
            try:
                await asyncio.wait_for(self._rescan(), 6)
            except asyncio.TimeoutError:
                pass
            finally:
                self.scanning = False
        nets = await self._nets()

        def via(address):
            n = interface_of(address.rsplit(":", 1)[0], nets)
            return n["name"] if n else ""

        devices = [{"id": k, "label": v["name"], "detail": v.get("model", ""), "icon": "sun", "address": v["address"],
                    "via": via(v["address"]), "online": bool(v.get("state"))} for k, v in self.lights.items()]
        devices += [{"id": a, "label": a, "detail": "", "icon": "sun", "address": a, "via": via(a), "online": False}
                    for a in self.addresses if a not in self.ids]
        return web.json_response({"devices": sorted(devices, key=lambda d: d["label"]), "scanning": self.scanning,
                                  "scanned": [{"name": n["name"], "ip": n["ip"], "kind": n["kind"]} for n in nets]})

    def _seen(self, zeroconf, service_type, name, state_change):
        if state_change.name == "Removed":
            self.found.pop(name, None)
        else:
            self.found[name] = None

    async def poll(self):
        async with self.lock:
            return await self._poll()

    async def _poll(self):
        for name, address in list(self.found.items()):
            if address is None:
                from zeroconf import IPVersion
                from zeroconf.asyncio import AsyncServiceInfo

                info = AsyncServiceInfo(SERVICE, name)
                if self.zc and await info.async_request(self.zc.zeroconf, 1000) and info.parsed_addresses(IPVersion.V4Only):
                    self.found[name] = f"{info.parsed_addresses(IPVersion.V4Only)[0]}:{info.port}"
        typed = [str(a).strip() for a in self.config.get("addresses") or [] if str(a).strip()]
        addresses = list(dict.fromkeys([a if ":" in a else f"{a}:{PORT}" for a in typed] + [a for a in self.found.values() if a]))
        self.addresses = addresses
        answered = await asyncio.gather(*(self._read(a) for a in addresses))
        self.missing = list(dict.fromkeys(self.lights[self.ids[a]]["name"] if a in self.ids else a
                                          for a, ok in zip(addresses, answered) if not ok))
        for k, light in self.lights.items():
            if k not in answered:
                light["state"] = None
        return self._state()

    async def _read(self, address):
        try:
            async with self.http.get(f"http://{address}/elgato/lights", timeout=TIMEOUT) as r:
                state = (await r.json(content_type=None))["lights"][0]
            if address not in self.ids:
                async with self.http.get(f"http://{address}/elgato/accessory-info", timeout=TIMEOUT) as r:
                    info = await r.json(content_type=None)
                key = re.sub(r"[^\w-]", "-", str(info.get("serialNumber") or address))
                product = str(info.get("productName") or "")
                self.lights[key] = {"name": str(info.get("displayName") or product or address), "model": product,
                                    "strip": "strip" in product.lower()}
                self.ids[address] = key
        except BAD:
            return None
        key = self.ids[address]
        self.lights[key].update(address=address, state=state)
        return key

    def _state(self):
        on, level, kelvin, names = {}, {}, {}, {}
        for k, light in self.lights.items():
            s = light.get("state")
            names[k] = light["name"]
            on[k] = bool(s.get("on")) if s else None
            level[k] = s.get("brightness", 0) / 100 if s else None
            kelvin[k] = round(1e6 / s["temperature"]) if s and s.get("temperature") else None
        return {"connected": any(light.get("state") for light in self.lights.values()),
                "on": on, "brightness": level, "temperature": kelvin, "names": names}

    def _light(self, light):
        if light not in self.lights:
            raise ValueError(self.t("elgato.pick_a_light"))
        return self.lights[light]

    async def _put(self, light, values):
        target = self._light(light)
        try:
            async with self.http.put(f"http://{target['address']}/elgato/lights", timeout=TIMEOUT,
                                     json={"numberOfLights": 1, "lights": [values]}) as r:
                r.raise_for_status()
        except (aiohttp.ClientError, OSError) as e:
            raise ConnectionError(self.t("elgato.isnt_answering", name=target["name"])) from e

    # ---- For the Lights extension, which drives these lights together with the others ----

    def lamps(self):
        out = {}
        for k, light in self.lights.items():
            s = light.get("state")
            out[k] = {"name": light["name"], "color": light["strip"], "white": not light["strip"] or bool((s or {}).get("temperature")), "state": s and {
                "on": bool(s.get("on")), "level": s.get("brightness", 0) / 100,
                **({"kelvin": round(1e6 / s["temperature"])} if s.get("temperature") else {"hue": s.get("hue", 0), "saturation": s.get("saturation", 0)})}}
        return out

    async def set_lamp(self, lamp, fade=0, soft=False, on=None, level=None, color=None, kelvin=None):
        values = {} if soft else {"on": int(on is not False)}
        if level is not None:
            values["brightness"] = max(1, round(level * 100))
        if color is not None:
            hue, saturation, _ = colorsys.rgb_to_hsv(*(c / 255 for c in color))
            values.update(hue=round(hue * 360), saturation=round(saturation * 100))
        if kelvin is not None:
            values["temperature"] = max(143, min(344, round(1e6 / kelvin)))
        await self._put(lamp, values)

    @action("light", "elgato.light_action", icon="sun", active="elgato.on.{light}", fields=[
        LIGHT, field("mode", "elgato.what_to_do", kind="select", default="toggle", choices=MODES),
    ])
    async def light(self, light="", mode="toggle"):
        on = mode == "on" or (mode == "toggle" and not (self._light(light).get("state") or {}).get("on"))
        await self._put(light, {"on": int(on)})

    @control("brightness", "elgato.brightness", icon="sun", value="elgato.brightness.{light}", tap="elgato.light", fields=[LIGHT])
    async def brightness(self, value=0, light=""):
        level = max(0.0, min(1.0, float(value or 0)))
        await self._put(light, {"on": 1, "brightness": max(1, round(level * 100))} if level else {"on": 0})

    @action("temperature", "elgato.temperature_action", icon="sun", fields=[
        LIGHT, field("kelvin", "elgato.kelvin", kind="number", default=4500, help="elgato.kelvin_help"),
    ])
    async def temperature(self, light="", kelvin=4500):
        await self._put(light, {"on": 1, "temperature": max(143, min(344, round(1e6 / max(float(kelvin or 4500), 1))))})

    @action("color", "elgato.color_action", icon="drop", fields=[LIGHT, field("color", "elgato.color", kind="bgcolor", source="on")])
    async def color(self, light="", color=""):
        if not self._light(light)["strip"]:
            raise ValueError(self.t("elgato.only_the_light_strip"))
        values = rgb(color)
        if values is None:
            raise ValueError(self.t("elgato.pick_a_color"))
        hue, saturation, _ = colorsys.rgb_to_hsv(*values)
        await self._put(light, {"on": 1, "hue": round(hue * 360), "saturation": round(saturation * 100)})

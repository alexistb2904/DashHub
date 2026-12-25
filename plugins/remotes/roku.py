import re
import xml.etree.ElementTree as ET
from urllib.parse import quote

import aiohttp

from .base import BAD, TIMEOUT, Adapter

KEYS = {
    "up": "Up", "down": "Down", "left": "Left", "right": "Right", "ok": "Select", "back": "Back", "home": "Home", "info": "Info", "search": "Search",
    "play_pause": "Play", "rewind": "Rev", "forward": "Fwd", "enter": "Enter", "delete": "Backspace",
}
# Only a Roku TV has a screen, a tuner and a speaker of its own.
TV = {"power": "Power", "power_on": "PowerOn", "power_off": "PowerOff", "volume_up": "VolumeUp", "volume_down": "VolumeDown", "mute": "VolumeMute",
      "channel_up": "ChannelUp", "channel_down": "ChannelDown"}
MAX_TEXT = 200


def xml(text):
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise ValueError("unexpected XML")
    return ET.fromstring(text)


async def about(hub, address):
    async with hub.http.get(f"http://{address}:8060/query/device-info", timeout=TIMEOUT) as r:
        r.raise_for_status()
        root = xml(await r.text())
    return {child.tag: child.text or "" for child in root}


class Roku(Adapter):
    kind = "roku"
    polled = types = True

    def __init__(self, device, hub):
        super().__init__(device, hub)
        self.limited = False

    @property
    def keys(self):
        return (*KEYS, *(TV if self.device.get("tv") else ()))

    @property
    def can(self):
        there = self.state["online"]
        return (*(("text",) if there else ()), *(("on", "off") if there and self.device.get("tv") else ()), *(("sources",) if self.sources else ()),
                *(("apps",) if self.apps else ()))

    async def _query(self, what):
        async with self.hub.http.get(f"http://{self.address}:8060/query/{what}", timeout=TIMEOUT) as r:
            if r.status == 403:
                raise PermissionError
            r.raise_for_status()
            return xml(await r.text())

    async def poll(self):
        try:
            info = await about(self.hub, self.address)
        except BAD:
            if self.state["online"] or self.problem == "connecting":
                self.offline()
            return
        self.keep(tv=info.get("is-tv") == "true")
        mode = info.get("power-mode")
        values = {"power": mode == "PowerOn" if mode and self.device["tv"] else None}
        try:
            if not self.apps:
                every = [(a.get("id"), a.text or a.get("id")) for a in await self._query("apps")]
                self.sources = [{"id": i, "name": n} for i, n in every if i and i.startswith("tvinput.")]
                self.apps = sorted(({"id": i, "name": n} for i, n in every if i and not i.startswith("tvinput.")), key=lambda a: a["name"].lower())
                self.hub.changed()
            active = (await self._query("active-app")).find("app")
            on = active.get("id") if active is not None else None
            values["source" if on and on.startswith("tvinput.") else "app"] = on
            media = await self._query("media-player")
            values["playing"] = {"play": True, "pause": False}.get(media.get("state"))
        except PermissionError:
            self.limited = True
        except BAD:
            pass
        self.problem = "limited" if self.limited and not self.apps else None
        self.update(**{**self.blank(), **values, "online": True})

    async def _post(self, path):
        try:
            async with self.hub.http.post(f"http://{self.address}:8060/{path}", timeout=TIMEOUT) as r:
                status = r.status
        except BAD:
            raise ConnectionError(self.hub.t("remotes.not_answering", name=self.device["name"])) from None
        if status in (401, 403):
            raise RuntimeError(self.hub.t("remotes.roku_limited"))
        if status >= 400:
            raise RuntimeError(self.hub.t("remotes.app_refused"))

    async def press(self, key):
        await self._post(f"keypress/{KEYS.get(key) or TV[key]}")

    async def set_source(self, source):
        if not re.fullmatch(r"tvinput\.\w+", source):
            raise ValueError(self.hub.t("remotes.no_sources"))
        await self._post(f"launch/{source}")

    async def open_app(self, app):
        await self._post(f"launch/{quote(app, safe='')}")

    async def type(self, text):
        for letter in text[:MAX_TEXT]:
            await self._post(f"keypress/Lit_{quote(letter, safe='')}")


async def pair(hub, flow, device):
    try:
        info = await about(hub, device["address"])
    except (*BAD, aiohttp.ClientError):
        raise ConnectionError(hub.t("remotes.cannot_reach", address=device["address"])) from None
    device["tv"] = info.get("is-tv") == "true"

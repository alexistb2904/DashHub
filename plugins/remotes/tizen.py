import asyncio
import base64
import json
import re
from urllib.parse import quote

import aiohttp

from .base import BAD, COLORS, DIGITS, TIMEOUT, Adapter, Unpaired, reachable, wake
from .webos import trust

KEYS = {
    "power": "KEY_POWER", "up": "KEY_UP", "down": "KEY_DOWN", "left": "KEY_LEFT", "right": "KEY_RIGHT", "ok": "KEY_ENTER", "back": "KEY_RETURN",
    "home": "KEY_HOME", "menu": "KEY_MENU", "exit": "KEY_EXIT", "info": "KEY_INFO", "guide": "KEY_GUIDE", "settings": "KEY_TOOLS",
    "volume_up": "KEY_VOLUP", "volume_down": "KEY_VOLDOWN", "mute": "KEY_MUTE", "channel_up": "KEY_CHUP", "channel_down": "KEY_CHDOWN",
    "input": "KEY_SOURCE", "play": "KEY_PLAY", "pause": "KEY_PAUSE", "stop": "KEY_STOP", "rewind": "KEY_REWIND", "forward": "KEY_FF",
    "record": "KEY_REC", "subtitles": "KEY_CAPTION", "red": "KEY_RED", "green": "KEY_GREEN", "yellow": "KEY_YELLOW", "blue": "KEY_CYAN",
    **{d: f"KEY_{d}" for d in DIGITS},
}
ANSWER = 5
MAX_MSG = 4 << 20
SOUND = "urn:schemas-upnp-org:service:RenderingControl:1"


async def about(hub, address):
    async with hub.http.get(f"http://{address}:8001/api/v2/", timeout=TIMEOUT) as r:
        said = await r.json(content_type=None)
    return said if isinstance(said.get("device"), dict) else {"device": {}}


async def dial(hub, address, token=None):
    secure = await reachable(address, 8002)
    name = quote(base64.b64encode(b"DashHub").decode())
    url = f"{'wss' if secure else 'ws'}://{address}:{8002 if secure else 8001}/api/v2/channels/samsung.remote.control?name={name}"
    if secure and token:
        url += f"&token={quote(token)}"
    return await hub.http.ws_connect(url, ssl=trust() if secure else None, heartbeat=20, max_msg_size=MAX_MSG)


async def greet(ws, seconds):
    """Wait to be let in. Returns the token to come back with, None from a TV that uses none."""
    async with asyncio.timeout(seconds):
        async for message in ws:
            if message.type != aiohttp.WSMsgType.TEXT:
                continue
            said = json.loads(message.data)
            if said.get("event") == "ms.channel.connect":
                return (said.get("data") or {}).get("token")
            if said.get("event") == "ms.channel.unauthorized":
                raise Unpaired
            # Nobody answered on the screen, or the TV fell asleep with the link open: it did not turn DashHub away.
            if said.get("event") == "ms.channel.timeOut":
                raise ConnectionError
    raise ConnectionError


class Tizen(Adapter):
    kind = "tizen"
    types = True
    keys = ("power_on", "power_off", *KEYS)

    def __init__(self, device, hub):
        super().__init__(device, hub)
        self.ws = None
        self.sound = False

    @property
    def can(self):
        there = self.state["online"]
        return (*(("text",) if there else ()), *(("off",) if self.state["power"] is not None else ()), *(("on",) if self.device.get("mac") else ()),
                *(("volume",) if there and self.sound else ()), *(("apps",) if self.apps else ()))

    async def session(self):
        info = (await about(self.hub, self.address))["device"]
        if info.get("wifiMac"):
            self.keep(mac=info["wifiMac"])
        # Asking a TV in standby to connect can light it up: only one that says it is on, or says nothing, is connected to.
        if info.get("PowerState") not in (None, "on"):
            self.problem = None
            self.update(online=True, power=False)
            while (info := (await about(self.hub, self.address))["device"]).get("PowerState") != "on":
                try:
                    await asyncio.wait_for(self.again.wait(), 10)
                    self.again.clear()
                except asyncio.TimeoutError:
                    pass
        ws = await dial(self.hub, self.address, self.device.get("token"))
        watch = None
        try:
            token = await greet(ws, ANSWER if self.device.get("token") else 30)
            if token and str(token) != self.device.get("token"):
                self.keep(token=str(token))
            self.ws = ws
            self.online()
            self.update(power=True if info.get("PowerState") else None)
            await ws.send_str(json.dumps({"method": "ms.channel.emit", "params": {"event": "ed.installedApp.get", "to": "host"}}))
            watch = asyncio.create_task(self._watch(ws))
            async for message in ws:
                if message.type == aiohttp.WSMsgType.TEXT:
                    self._take(json.loads(message.data))
        finally:
            self.ws = None
            if watch:
                watch.cancel()
            await ws.close()

    async def _watch(self, ws):
        """The remote's socket says nothing about sound or standby: ask for them beside it."""
        while True:
            try:
                state = (await about(self.hub, self.address))["device"].get("PowerState")
                if state:
                    self.update(power=state == "on")
                    if state != "on":
                        await ws.close()
                        return
                level = await self._upnp("GetVolume", "CurrentVolume")
                self.sound = True
                self.update(volume=int(level) / 100, muted=await self._upnp("GetMute", "CurrentMute") in ("1", "true"))
            except BAD:
                if self.sound:
                    self.sound = False
                    self.update(volume=None, muted=None)
            await asyncio.sleep(3 if self.sound else 15)

    async def _upnp(self, action, wanted=None, extra=""):
        body = (f'<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
                f'<s:Body><u:{action} xmlns:u="{SOUND}"><InstanceID>0</InstanceID><Channel>Master</Channel>{extra}</u:{action}></s:Body></s:Envelope>')
        async with self.hub.http.post(f"http://{self.address}:9197/upnp/control/RenderingControl1", data=body, timeout=TIMEOUT,
                                      headers={"SOAPAction": f'"{SOUND}#{action}"', "Content-Type": 'text/xml; charset="utf-8"'}) as r:
            r.raise_for_status()
            text = await r.text()
        if wanted:
            return re.search(rf"<{wanted}>([^<]*)</{wanted}>", text)[1]
        return None

    def _take(self, said):
        if not isinstance(said, dict) or said.get("event") != "ed.installedApp.get":
            return
        listed = (said.get("data") or {}).get("data") or []
        self.apps = sorted(({"id": str(a["appId"]), "name": str(a.get("name") or a["appId"]), "type": a.get("app_type")}
                            for a in listed if isinstance(a, dict) and a.get("appId")), key=lambda a: a["name"].lower())
        self.hub.changed()

    async def _send(self, message):
        if not self.ws or self.ws.closed:
            self.again.set()
            raise ConnectionError(self.hub.t("remotes.not_answering", name=self.device["name"]))
        await self.ws.send_str(json.dumps(message))

    async def press(self, key):
        if key == "power_on":
            if self.state["power"]:
                return
            if self.ws:
                key = "power"
            else:
                if not wake(self.device.get("mac")):
                    raise RuntimeError(self.hub.t("remotes.no_wake"))
                self.again.set()
                return
        if key == "power_off":
            if self.state["power"] is False:
                return
            key = "power"
        if key == "power" and not self.ws:
            return await self.press("power_on")
        await self._send({"method": "ms.remote.control", "params": {"Cmd": "Click", "DataOfCmd": KEYS[key], "Option": "false", "TypeOfRemote": "SendRemoteKey"}})

    async def set_volume(self, value):
        await self._upnp("SetVolume", extra=f"<DesiredVolume>{round(value * 100)}</DesiredVolume>")
        self.update(volume=round(value, 2))

    async def open_app(self, app):
        async with self.hub.http.post(f"http://{self.address}:8001/api/v2/applications/{quote(app, safe='')}", timeout=TIMEOUT) as r:
            if r.status >= 400:
                raise RuntimeError(self.hub.t("remotes.app_refused"))

    async def type(self, text):
        await self._send({"method": "ms.remote.control", "params": {"Cmd": base64.b64encode(text.encode()).decode(), "DataOfCmd": "base64",
                                                                    "TypeOfRemote": "SendInputString"}})
        await self._send({"method": "ms.remote.control", "params": {"TypeOfRemote": "SendInputEnd"}})


async def pair(hub, flow, device):
    title = hub.t("remotes.pair_title", name=device["name"])
    flow.tell(title, hub.t("remotes.accept_on_screen"))
    try:
        info = (await about(hub, device["address"]))["device"]
        # These two years mostly want an encrypted link of their own, on this port.
        if str(info.get("modelName"))[4:5] in ("H", "J") and await reachable(device["address"], 8000):
            raise RuntimeError(hub.t("remotes.samsung_old"))
        if info.get("PowerState") not in (None, "on"):
            raise ConnectionError
        ws = await dial(hub, device["address"])
    except BAD:
        raise ConnectionError(hub.t("remotes.cannot_reach", address=device["address"])) from None
    device["mac"] = info.get("wifiMac") or ""
    try:
        token = await greet(ws, 60)
        if token:
            device["token"] = str(token)
    except (TimeoutError, ConnectionError) as e:
        # A TV that was told no once keeps it in mind, and closes the link without asking again.
        raise RuntimeError(hub.t("remotes.pair_refused" if isinstance(e, TimeoutError) else "remotes.samsung_blocked")) from None
    except Unpaired:
        raise RuntimeError(hub.t("remotes.samsung_blocked")) from None
    finally:
        await ws.close()

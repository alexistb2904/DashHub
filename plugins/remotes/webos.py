import asyncio
import functools
import itertools
import json
import ssl

import aiohttp

from .base import COLORS, DIGITS, Adapter, Unpaired, reachable, wake

# What LG's own test remote sends to be let in. The signature is public and every open client uses it (from aiowebostv, Apache-2.0).
SIGNATURE = (
    "eyJhbGdvcml0aG0iOiJSU0EtU0hBMjU2Iiwia2V5SWQiOiJ0ZXN0LXNpZ25pbmctY2VydCIsInNpZ25hdHVyZVZlcnNpb24iOjF9.hrVRgjCwXVvE2OOSpDZ58hR"
    "+59aFNwYDyjQgKk3auukd7pcegmE2CzPCa0bJ0ZsRAcKkCTJrWo5iDzNhMBWRyaMOv5zWSrthlf7G128qvIlpMT0YNY+n/FaOHE73uLrS/g7swl3/qH/BGFG2Hu4"
    "RlL48eb3lLKqTt2xKHdCs6Cd4RMfJPYnzgvI4BNrFUKsjkcu+WD4OO2A27Pq1n50cMchmcaXadJhGrOqH5YmHdOCj5NSHzJYrsW0HPlpuAx/ECMeIZYDh6RMqaFM"
    "2DXzdKX9NmmyqzJ3o/0lkk/N97gfVRLW5hA29yeAwaCViZNCP8iC9aO0q9fQojoa7NQnAtw==")
HELLO = {"forcePairing": False, "pairingType": "PROMPT", "manifest": {
    "appVersion": "1.1", "manifestVersion": 1,
    "permissions": ["LAUNCH", "LAUNCH_WEBAPP", "APP_TO_APP", "CLOSE", "TEST_OPEN", "TEST_PROTECTED", "CONTROL_AUDIO", "CONTROL_DISPLAY",
                    "CONTROL_INPUT_JOYSTICK", "CONTROL_INPUT_MEDIA_RECORDING", "CONTROL_INPUT_MEDIA_PLAYBACK", "CONTROL_INPUT_TV", "CONTROL_POWER",
                    "CONTROL_TV_SCREEN", "READ_APP_STATUS", "READ_CURRENT_CHANNEL", "READ_INPUT_DEVICE_LIST", "READ_NETWORK_STATE",
                    "READ_RUNNING_APPS", "READ_TV_CHANNEL_LIST", "WRITE_NOTIFICATION_TOAST", "READ_POWER_STATE", "READ_COUNTRY_INFO",
                    "CONTROL_INPUT_TEXT", "CONTROL_MOUSE_AND_KEYBOARD", "READ_INSTALLED_APPS", "READ_SETTINGS"],
    "signatures": [{"signature": SIGNATURE, "signatureVersion": 1}],
    "signed": {"appId": "com.lge.test", "created": "20140509", "vendorId": "com.lge", "serial": "2f930e2d2cfe083771f68e4fe7bb07",
               "localizedAppNames": {"": "LG Remote App", "ko-KR": "리모컨 앱", "zxx-XX": "ЛГ Rэмotэ AПП"},
               "localizedVendorNames": {"": "LG Electronics"},
               "permissions": ["TEST_SECURE", "CONTROL_INPUT_TEXT", "CONTROL_MOUSE_AND_KEYBOARD", "READ_INSTALLED_APPS", "READ_LGE_SDX",
                               "READ_NOTIFICATIONS", "SEARCH", "WRITE_SETTINGS", "WRITE_NOTIFICATION_ALERT", "CONTROL_POWER",
                               "READ_CURRENT_CHANNEL", "READ_RUNNING_APPS", "READ_UPDATE_INFO", "UPDATE_FROM_REMOTE_APP",
                               "READ_LGE_TV_INPUT_EVENTS", "READ_TV_CURRENT_TIME"]}}}
KEYS = {
    "up": "UP", "down": "DOWN", "left": "LEFT", "right": "RIGHT", "ok": "ENTER", "back": "BACK", "home": "HOME", "menu": "MENU", "exit": "EXIT",
    "info": "INFO", "guide": "GUIDE", "settings": "QMENU", "volume_up": "VOLUMEUP", "volume_down": "VOLUMEDOWN", "mute": "MUTE",
    "channel_up": "CHANNELUP", "channel_down": "CHANNELDOWN", "input": "INPUT_HUB", "play": "PLAY", "pause": "PAUSE", "stop": "STOP",
    "rewind": "REWIND", "forward": "FASTFORWARD", "record": "RECORD", "subtitles": "CC", **{c: c.upper() for c in COLORS}, **{d: d for d in DIGITS},
}
PORTS = ((3001, "wss"), (3000, "ws"))
ANSWER = 5
MAX_MSG = 4 << 20
# States of the TV where its screen is off although it still answers.
ASLEEP = {"Power Off", "Suspend", "Active Standby"}


@functools.cache
def trust():
    # The TV signs its own certificate, and there is nobody to vouch for it on a home network.
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    return context


class Link:
    """The TV's control socket: requests by number, and readings it pushes."""

    def __init__(self, ws):
        self.ws, self.ids = ws, itertools.count(1)
        self.waiting, self.feeds = {}, {}

    async def send(self, kind, uri, payload=None, id=None):
        await self.ws.send_str(json.dumps({"type": kind, "id": id, "uri": f"ssap://{uri}", "payload": payload or {}}))

    async def ask(self, uri, payload=None):
        id = f"dh{next(self.ids)}"
        future = self.waiting[id] = asyncio.get_running_loop().create_future()
        try:
            await self.send("request", uri, payload, id)
            return await asyncio.wait_for(future, ANSWER)
        finally:
            self.waiting.pop(id, None)

    async def follow(self, uri, callback):
        id = f"dh{next(self.ids)}"
        self.feeds[id] = callback
        await self.send("subscribe", uri, None, id)

    def take(self, message):
        id, payload = message.get("id"), message.get("payload")
        payload = payload if isinstance(payload, dict) else {}
        future = self.waiting.get(id)
        if future and not future.done():
            if message.get("type") == "error" or payload.get("returnValue") is False:
                future.set_exception(RuntimeError(str(message.get("error") or payload.get("errorText") or "refused")[:200]))
            else:
                future.set_result(payload)
        elif id in self.feeds and message.get("type") == "response":
            self.feeds[id](payload)


async def dial(hub, address):
    for port, scheme in PORTS:
        if not await reachable(address, port):
            continue
        try:
            return await hub.http.ws_connect(f"{scheme}://{address}:{port}", ssl=trust() if scheme == "wss" else None, heartbeat=20, max_msg_size=MAX_MSG,
                                             timeout=aiohttp.ClientWSTimeout(ws_close=2))
        except (aiohttp.ClientError, OSError, asyncio.TimeoutError):
            continue
    raise ConnectionError(address)


async def greet(ws, key, seconds, prompted=None):
    """Say who we are. Returns the key that lets DashHub in, after someone accepted on the TV when there is none yet."""
    await ws.send_str(json.dumps({"type": "register", "id": "register_0", "payload": {**HELLO, **({"client-key": key} if key else {})}}))
    async with asyncio.timeout(seconds):
        async for message in ws:
            if message.type != aiohttp.WSMsgType.TEXT:
                continue
            said = json.loads(message.data)
            if said.get("type") == "registered":
                return said["payload"]["client-key"]
            if said.get("type") == "error":
                raise Unpaired(str(said.get("error"))[:200])
            if (said.get("payload") or {}).get("pairingType") == "PROMPT":
                if key:
                    raise Unpaired
                if prompted:
                    prompted()
    raise ConnectionError


class WebOS(Adapter):
    kind = "webos"
    types = True
    keys = ("power_on", "power_off", *KEYS)

    def __init__(self, device, hub):
        super().__init__(device, hub)
        self.link = self.pointer = None

    @property
    def can(self):
        there = self.state["online"]
        return (*(("volume", "text", "off") if there else ()), *(("on",) if self.device.get("mac") else ()),
                *(("sources",) if self.sources else ()), *(("apps",) if self.apps else ()))

    async def session(self):
        ws = await dial(self.hub, self.address)
        try:
            key = await greet(ws, self.device.get("key"), ANSWER)
            if key != self.device.get("key"):
                self.keep(key=key)
            link = self.link = Link(ws)
            self.online()
            setup = asyncio.create_task(self._setup(link))
            try:
                async for message in ws:
                    if message.type == aiohttp.WSMsgType.TEXT:
                        said = json.loads(message.data)
                        if isinstance(said, dict):
                            link.take(said)
            finally:
                setup.cancel()
        finally:
            self.link = None
            await self._drop_pointer()
            await ws.close()

    async def _setup(self, link):
        async def quietly(call):
            # An older TV lacks some of these services, the rest still works.
            try:
                return await call
            except (RuntimeError, asyncio.TimeoutError, ConnectionError, LookupError, TypeError):
                return {}

        self.update(power=True)
        await quietly(link.follow("com.webos.service.tvpower/power/getPowerState", self._power))
        await quietly(link.follow("audio/getVolume", self._volume))
        await quietly(link.follow("com.webos.applicationManager/getForegroundAppInfo", self._app))
        inputs = await quietly(link.ask("tv/getExternalInputList"))
        self.sources = [{"id": str(d["id"]), "name": str(d.get("label") or d["id"]), "app": d.get("appId")} for d in inputs.get("devices") or [] if d.get("id")]
        apps = await quietly(link.ask("com.webos.applicationManager/listLaunchPoints"))
        inside = {s["app"] for s in self.sources}
        self.apps = sorted(({"id": str(a["id"]), "name": str(a.get("title") or a["id"])} for a in apps.get("launchPoints") or []
                            if a.get("id") and a["id"] not in inside), key=lambda a: a["name"].lower())
        self._match_source()
        self.hub.changed()
        net = await quietly(link.ask("com.webos.service.connectionmanager/getinfo"))
        for part in ("wiredInfo", "wifiInfo"):
            info = net.get(part) or {}
            if info.get("macAddress") and (part == "wiredInfo" or not self.device.get("mac")):
                self.keep(mac=info["macAddress"])

    def _power(self, said):
        if said.get("state"):
            self.update(power=said["state"] not in ASLEEP)

    def _volume(self, said):
        status = said.get("volumeStatus") if isinstance(said.get("volumeStatus"), dict) else said
        level, muted = status.get("volume"), status.get("muteStatus", status.get("muted", said.get("mute")))
        # Sound sent to an amplifier over the cable has no level here: the TV answers -1.
        self.update(volume=round(level / 100, 3) if isinstance(level, (int, float)) and level >= 0 else None,
                    muted=muted if isinstance(muted, bool) else None)

    def _app(self, said):
        self.update(app=said.get("appId") or None)
        self._match_source()

    def _match_source(self):
        self.update(source=next((s["id"] for s in self.sources if s["app"] and s["app"] == self.state["app"]), None))

    async def _drop_pointer(self):
        pointer, self.pointer = self.pointer, None
        if pointer:
            await pointer.close()

    def _live(self):
        if not self.link:
            self.again.set()
            raise ConnectionError(self.hub.t("remotes.not_answering", name=self.device["name"]))
        return self.link

    async def press(self, key):
        if key == "power_on":
            if self.link:
                await self.link.ask("com.webos.service.tvpower/power/turnOnScreen")
                return
            if not wake(self.device.get("mac")):
                raise RuntimeError(self.hub.t("remotes.no_wake"))
            self.again.set()
            return
        link = self._live()
        if key == "power_off":
            await link.ask("system/turnOff")
            return
        for _ in range(2):
            if not self.pointer or self.pointer.closed:
                path = (await link.ask("com.webos.service.networkinput/getPointerInputSocket"))["socketPath"]
                if path.split("://", 1)[-1].split(":")[0].split("/")[0] != self.address:
                    raise RuntimeError(self.hub.t("remotes.not_answering", name=self.device["name"]))
                self.pointer = await self.hub.http.ws_connect(path, ssl=trust() if path.startswith("wss") else None, heartbeat=20)
            try:
                await self.pointer.send_str(f"type:button\nname:{KEYS[key]}\n\n")
                return
            except (ConnectionError, aiohttp.ClientError):
                await self._drop_pointer()

    async def set_volume(self, value):
        await self._live().ask("audio/setVolume", {"volume": round(value * 100)})

    async def set_source(self, source):
        await self._live().ask("tv/switchInput", {"inputId": source})

    async def open_app(self, app):
        await self._live().ask("system.launcher/launch", {"id": app})

    async def type(self, text):
        await self._live().ask("com.webos.service.ime/insertText", {"text": text, "replace": 0})


async def pair(hub, flow, device):
    title = hub.t("remotes.pair_title", name=device["name"])
    flow.tell(title, hub.t("remotes.connecting"))
    try:
        ws = await dial(hub, device["address"])
    except ConnectionError:
        raise ConnectionError(hub.t("remotes.cannot_reach", address=device["address"])) from None
    try:
        device["key"] = await greet(ws, None, 60, lambda: flow.tell(title, hub.t("remotes.accept_on_screen")))
    except (Unpaired, TimeoutError, ConnectionError):
        raise RuntimeError(hub.t("remotes.pair_refused")) from None
    finally:
        await ws.close()

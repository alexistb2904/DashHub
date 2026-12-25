from urllib.parse import quote

from .base import BAD, Adapter, fetch

CURSOR = {"up": "up", "down": "down", "left": "left", "right": "right", "ok": "select", "back": "return"}
MENU = {"menu": "on_screen", "home": "home", "settings": "option", "info": "display"}
PLAY = {"play_pause": "play_pause", "play": "play", "pause": "pause", "stop": "stop", "next": "next", "previous": "previous"}


async def ask(hub, address, path):
    said = await fetch(hub, f"http://{address}/YamahaExtendedControl/v1/{path}")
    if said.get("response_code") != 0:
        raise RuntimeError(f"Yamaha error {said.get('response_code')}")
    return said


class MusicCast(Adapter):
    kind = "musiccast"
    icon = "speaker"
    polled = True

    def __init__(self, device, hub):
        super().__init__(device, hub)
        self.funcs, self.top, self.names, self.play = None, 0, {}, set()

    @property
    def keys(self):
        funcs = self.funcs or ()
        return ("power", "power_on", "power_off", *(("volume_up", "volume_down") if "volume" in funcs else ()), *(("mute",) if "mute" in funcs else ()),
                *(CURSOR if "cursor" in funcs else ()), *(MENU if "menu" in funcs else ()), *PLAY)

    @property
    def can(self):
        if not self.state["online"]:
            return ()
        return ("on", "off", *(("volume",) if self.top else ()), *(("sources",) if self.sources else ()))

    async def poll(self):
        try:
            if self.funcs is None:
                zone = next(z for z in (await ask(self.hub, self.address, "system/getFeatures"))["zone"] if z.get("id") == "main")
                self.funcs = set(zone.get("func_list") or ())
                try:
                    texts = await ask(self.hub, self.address, "system/getNameText")
                    names = {i["id"]: i["text"] for i in texts.get("input_list") or []}
                except (*BAD, RuntimeError):
                    names = {}
                self.sources = [{"id": i, "name": names.get(i) or i.replace("_", " ").upper()} for i in zone.get("input_list") or []]
                self.hub.changed()
            said = await ask(self.hub, self.address, "main/getStatus")
            self.top = said.get("max_volume") or 0
            playing = title = None
            if said.get("power") == "on":
                try:
                    now = await ask(self.hub, self.address, "netusb/getPlayInfo")
                    if now.get("input") == said.get("input"):
                        playing = {"play": True, "pause": False, "stop": False}.get(now.get("playback"))
                        title = " - ".join(x for x in (now.get("artist"), now.get("track")) if x) or None
                except (*BAD, RuntimeError):
                    pass
            self.problem = None
            self.update(online=True, power=said.get("power") == "on", muted=said.get("mute"), source=said.get("input"), playing=playing, title=title,
                        volume=round(said["volume"] / self.top, 3) if self.top and "volume" in said else None)
        except (*BAD, RuntimeError, StopIteration):
            if self.state["online"] or self.problem == "connecting":
                self.offline()

    async def _do(self, path):
        try:
            await ask(self.hub, self.address, path)
        except BAD:
            raise ConnectionError(self.hub.t("remotes.not_answering", name=self.device["name"])) from None

    async def press(self, key):
        if key in ("power", "power_on", "power_off"):
            await self._do(f"main/setPower?power={'toggle' if key == 'power' else 'on' if key == 'power_on' else 'standby'}")
        elif key in ("volume_up", "volume_down"):
            await self._do(f"main/setVolume?volume={key[7:]}")
        elif key == "mute":
            await self._do(f"main/setMute?enable={'false' if self.state['muted'] else 'true'}")
        elif key in CURSOR:
            await self._do(f"main/controlCursor?cursor={CURSOR[key]}")
        elif key in MENU:
            await self._do(f"main/controlMenu?menu={MENU[key]}")
        else:
            await self._do(f"netusb/setPlayback?playback={PLAY[key]}")

    async def set_volume(self, value):
        if not self.top:
            raise ConnectionError(self.hub.t("remotes.not_answering", name=self.device["name"]))
        await self._do(f"main/setVolume?volume={round(value * self.top)}")

    async def set_source(self, source):
        await self._do(f"main/setInput?input={quote(source, safe='')}")


async def pair(hub, flow, device):
    try:
        await ask(hub, device["address"], "system/getDeviceInfo")
    except (*BAD, RuntimeError):
        raise ConnectionError(hub.t("remotes.cannot_reach", address=device["address"])) from None

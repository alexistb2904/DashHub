import sys

from aiohttp import web

from dashhub.api import Plugin, action, button, control, field, slider

if sys.platform == "win32":
    from .gg import Backend
elif sys.platform.startswith("linux"):
    from .linux import Backend
else:
    raise ImportError("SteelSeries Sonar/Arctis mixer is not supported on macOS")

WINDOWS = sys.platform == "win32"
CHANNELS = [["master", "sonar.master"], ["game", "sonar.game"], ["chatRender", "sonar.chat"], ["chatCapture", "sonar.mic"],
            ["media", "sonar.media"], ["aux", "sonar.aux"]]
MIXES = [["monitoring", "sonar.monitoring_what_you_hear"], ["streaming", "sonar.stream_what_your_stream_hears"]]
CHANNEL = field("channel", "sonar.channel", kind="select", choices=CHANNELS, default="master")
MIX = field("mix", "sonar.mix", kind="select", choices=MIXES, default="monitoring")


class Sonar(Plugin):
    id = "sonar"
    keywords = ["Arctis", "Sonar"]
    name = "sonar.steelseries_sonar" if WINDOWS else "sonar.steelseries_arctis"
    icon = "steelseries"
    description = "sonar.volume_and_mute_for_each_sonar" if WINDOWS else "sonar.volume_and_mute_for_each_channel_of"
    interval = 1
    on_demand = shown_only = True
    presets = (
        [slider(label, icon, "sonar.volume", channel=channel, mix="monitoring")
         for channel, label, icon in (("master", "sonar.master", "volume"), ("game", "sonar.game", "gamepad"), ("chatRender", "sonar.chat", "chat"),
                                      ("media", "sonar.media", "music"), ("aux", "sonar.aux", "plug"), ("chatCapture", "sonar.mic", "mic-wave"))]
        + [button("sonar.mute_mic", "mic-wave", "sonar.mute", icon_on="mic-off", channel="chatCapture", mix="both", op="toggle"),
           button("sonar.mute_headset", "volume", "sonar.mute", icon_on="volume-off", channel="master", mix="monitoring", op="toggle"),
           button("sonar.mute_game", "gamepad", "sonar.mute", icon_on="volume-off", channel="game", mix="monitoring", op="toggle"),
           button("sonar.mute_chat", "chat", "sonar.mute", icon_on="volume-off", channel="chatRender", mix="monitoring", op="toggle"),
           button("sonar.mute_media", "music", "sonar.mute", icon_on="volume-off", channel="media", mix="monitoring", op="toggle")]
    )

    async def start(self):
        self.backend = Backend(self, CHANNELS)
        self.last = None

    async def stop(self):
        close = getattr(self.backend, "close", None)
        if close:
            close()

    async def poll(self):
        self.last = await self.backend.read()
        return self.last

    def status(self):
        if self.error:
            return self.t(self.backend.offline)
        return (self.last or {}).get("hint")

    async def _set(self, channel, mix, key, value):
        last = self.last or await self.poll()
        await self.backend.set(channel, mix, key, value, last)
        self.refresh()

    def routes(self):
        return [] if WINDOWS else [("GET", "settings", self._settings_route)]

    async def _settings_route(self, _req):
        keys = await self.backend.settings()
        return web.json_response([{"value": k, "label": k} for k in keys])

    def _mixes(self, mix):
        streamer = bool(self.last and self.last["streamer"])
        wanted = ["monitoring", "streaming"] if mix == "both" else [mix]
        return wanted if streamer else ["monitoring"]

    @action("mute", "sonar.mute_or_unmute_a_channel", icon="volume-off", active="sonar.{mix}.{channel}.muted", fields=[
        CHANNEL,
        field("mix", "sonar.mix", kind="select", choices=MIXES + [["both", "sonar.both"]], default="monitoring"),
        field("op", "sonar.on_tap", kind="select", choices=[["toggle", "sonar.toggle"], ["on", "sonar.mute_text"], ["off", "sonar.unmute"]], default="toggle"),
    ])
    async def mute(self, channel="master", mix="monitoring", op="toggle"):
        mixes = self._mixes(mix)
        current = (self.last or await self.poll())[mixes[0]][channel]["muted"]
        value = (not current) if op == "toggle" else op == "on"
        for m in mixes:
            await self._set(channel, m, "mute", value)

    @action("set_volume", "sonar.set_a_volume", icon="volume", fields=[
        CHANNEL, MIX,
        field("value", "sonar.volume_in", kind="number", default=50),
        field("relative", "sonar.add_to_the_current_volume_negative", kind="bool", default=False),
    ])
    async def set_volume(self, channel="master", mix="monitoring", value=50, relative=False):
        target = float(value) / 100
        if relative:
            target += (self.last or await self.poll())[self._mixes(mix)[0]][channel]["vol"]
        await self._set(channel, self._mixes(mix)[0], "volume", round(min(max(target, 0), 1), 2))

    @control("volume", "sonar.channel_volume", icon="volume", fields=[CHANNEL, MIX],
             value="sonar.{mix}.{channel}.vol", muted="sonar.{mix}.{channel}.muted", tap="sonar.mute")
    async def volume(self, value, channel="master", mix="monitoring"):
        await self._set(channel, self._mixes(mix)[0], "volume", round(value, 2))

    if not WINDOWS:
        @action("headset_setting", "sonar.change_a_headset_setting", icon="headphones", fields=[
            field("setting", "sonar.setting", kind="remote", url="/p/sonar/settings", help="sonar.settings_come_from_arctis_sound_manager"),
            field("value", "sonar.value", kind="number", default=0),
        ])
        async def headset_setting(self, setting="", value=0):
            number = float(value)
            await self.backend.change(setting, int(number) if number.is_integer() else number)

"""The Computer extension as it is on every system. What each system does its own way is in windows/, linux/ and macos/."""
from aiohttp import web

from ...core import i18n
from ..capture import Capture
from ...api import Plugin, button, slider
from .integration import SETTINGS as PC_SETTINGS, PcIntegration
from .windowing import PRESETS as WINDOW_PRESETS


def device_choices(outputs, inputs, kind=None):
    groups = (("output", outputs, "core.outputs", "speaker"), ("input", inputs, "core.microphones", "mic"))
    return [{"value": value, "label": label, "group": i18n.t(group), "icon": icon}
            for name, devices, group, icon in groups if kind in (None, name) for value, label in devices]


class Computer(PcIntegration, Capture, Plugin):
    id = "windows"
    name = "core.computer"
    icon = "monitor"
    description = "core.apps_volume_power_system_shortcuts_and"
    interval = 2
    settings = PC_SETTINGS
    presets = [
        slider("core.pc_volume", "volume", "windows.volume", keywords=["son", "volume", "audio", "sound"]),
        button("core.shut_down", "power", "windows.power", what="shutdown"),
        button("core.restart", "power", "windows.power", what="restart"),
        button("core.sign_out", "user", "windows.power", what="signout"),
        button("core.volume", "volume", "windows.volume_step", step=5, keywords=["son", "volume", "augmenter", "plus fort", "sound", "louder"]),
        button("core.volume_2", "volume", "windows.volume_step", step=-5, keywords=["son", "volume", "baisser", "moins fort", "sound", "quieter"]),
        button("core.sound_output", "headphones", "windows.audio_device", device="", other=""),
        button("core.app", "app", "windows.app", mode="toggle", path="", process=""),
        button("core.folder_or_website", "folder", "windows.open", target=""),
        button("core.command", "terminal", "windows.command", cmd=""),
        *WINDOW_PRESETS,
    ]

    async def stop(self):
        await self.pc_stop()

    def routes(self):
        return [("GET", "audio_devices", self._audio_devices), *self.pc_routes()]

    async def _audio_devices(self, req):
        return web.json_response(await self.audio_devices(req.query.get("kind")))

import ctypes
import re
import sys
import time
from pathlib import Path

from aiohttp import web

from dashhub.api import Plugin, action, button, control, field, slider

if sys.platform != "win32":
    raise ImportError("Voicemeeter only runs on Windows")

import winreg

UNINSTALL = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\VB:Voicemeeter {17359A74-1236-5467}"
# Voicemeeter, Banana, Potato: hardware inputs, virtual inputs, hardware outputs, virtual outputs.
LAYOUTS = {1: (2, 1, 1, 1), 2: (3, 2, 3, 2), 3: (5, 3, 5, 3), 6: (5, 3, 5, 3)}
FLOOR, SPAN = -60, 72
CHANNEL = field("channel", "voicemeeter.channel", kind="remote", url="/p/voicemeeter/channels", custom=True, default="strip0")


class Remote:
    def __init__(self, t):
        self.t = t
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, UNINSTALL, access=winreg.KEY_READ | winreg.KEY_WOW64_32KEY) as key:
                folder = Path(winreg.QueryValueEx(key, "UninstallString")[0].strip('"')).parent
            self.dll = ctypes.WinDLL(str(folder / "VoicemeeterRemote64.dll"))
        except OSError:
            raise RuntimeError(t("voicemeeter.voicemeeter_isnt_installed")) from None
        # Without the declared types, ctypes hands the float over in the wrong register and Voicemeeter reads garbage.
        self.dll.VBVMR_SetParameterFloat.argtypes = [ctypes.c_char_p, ctypes.c_float]
        self.dll.VBVMR_Login()

    def close(self):
        self.dll.VBVMR_Logout()

    def _check(self, code):
        if code:
            raise RuntimeError(self.t("voicemeeter.voicemeeter_isnt_running"))

    def kind(self):
        out = ctypes.c_long()
        if self.dll.VBVMR_GetVoicemeeterType(ctypes.byref(out)):
            # A login made while Voicemeeter was closed never connects: a new one does once it is back.
            self.dll.VBVMR_Logout()
            self.dll.VBVMR_Login()
            self._check(1)
        return out.value

    def dirty(self):
        # The call that reports a change still serves the old values: they follow on the next call.
        return sum(self.dll.VBVMR_IsParametersDirty() > 0 for _ in range(3)) > 0

    def get(self, name):
        out = ctypes.c_float()
        self._check(self.dll.VBVMR_GetParameterFloat(name.encode(), ctypes.byref(out)))
        return out.value

    def text(self, name):
        out = ctypes.create_unicode_buffer(512)
        self.dll.VBVMR_GetParameterStringW(name.encode(), out)
        return out.value

    def set(self, name, value):
        self._check(self.dll.VBVMR_SetParameterFloat(name.encode(), float(value)))


class Voicemeeter(Plugin):
    id = "voicemeeter"
    keywords = ["Banana", "Potato"]
    opt_in = True
    name = "voicemeeter.name"
    icon = "sliders"
    description = "voicemeeter.description"
    interval = 1
    presets = [
        slider("voicemeeter.input_1", "mic", "voicemeeter.volume", channel="strip0"),
        slider("voicemeeter.input_2", "plug", "voicemeeter.volume", channel="strip1"),
        slider("voicemeeter.output_a1", "headphones", "voicemeeter.volume", channel="bus0"),
        button("voicemeeter.mute_input_1", "mic", "voicemeeter.mute", icon_on="mic-off", channel="strip0", op="toggle"),
        button("voicemeeter.mute_output_a1", "volume", "voicemeeter.mute", icon_on="volume-off", channel="bus0", op="toggle"),
    ]

    async def start(self):
        self.vm = self.last = None
        self.settled = 0

    async def stop(self):
        if self.vm:
            self.vm.close()

    def _remote(self):
        if not self.vm:
            self.vm = Remote(self.t)
        return self.vm

    async def poll(self):
        vm = self._remote()
        if self.last and time.monotonic() < self.settled:
            return self.last
        last, self.last = self.last, None
        kind = vm.kind()
        self.last = last if last and last["kind"] == kind and not vm.dirty() else self._read(vm, kind)
        return self.last

    def _read(self, vm, kind):
        hw_in, virtual_in, hw_out, virtual_out = LAYOUTS.get(kind, LAYOUTS[3])
        outs = [f"A{i + 1}" for i in range(hw_out)] + [f"B{i + 1}" for i in range(virtual_out)]

        def level(name, fallback):
            return {"label": vm.text(f"{name}.Label") or fallback, "muted": vm.get(f"{name}.Mute") > 0,
                    "vol": round(min(max((vm.get(f"{name}.Gain") - FLOOR) / SPAN, 0), 1), 3)}

        state = {"kind": kind, "outs": outs}
        for i in range(hw_in + virtual_in):
            fallback = self.t("voicemeeter.input_n", n=i + 1) if i < hw_in else self.t("voicemeeter.virtual_input_n", n=i - hw_in + 1)
            state[f"strip{i}"] = {**level(f"Strip[{i}]", fallback), **{out: vm.get(f"Strip[{i}].{out}") > 0 for out in outs}}
        for i, out in enumerate(outs):
            state[f"bus{i}"] = level(f"Bus[{i}]", out)
        return state

    async def _entry(self, channel):
        last = self.last or await self.poll()
        if not re.fullmatch(r"(strip|bus)\d", str(channel)) or channel not in last:
            raise ValueError(self.t("voicemeeter.this_channel_doesnt_exist"))
        return last[channel]

    async def _set(self, channel, param, value, **shown):
        entry = await self._entry(channel)
        self.vm.set(f"{'Strip' if channel[0] == 's' else 'Bus'}[{channel[-1]}].{param}", value)
        # Voicemeeter applies a change a moment later: show it now, and read again once it has settled.
        self.settled = time.monotonic() + 0.25
        self.last = {**self.last, channel: {**entry, **shown}}
        self.publish(self.last)

    def routes(self):
        return [("GET", "channels", self._channels)]

    async def _channels(self, req):
        try:
            last = self.last or await self.poll()
        except RuntimeError:
            return web.json_response([])
        if req.query.get("only") == "outs":
            return web.json_response([{"value": out, "label": out} for out in last["outs"]])
        groups = {"strip": self.t("voicemeeter.inputs"), "bus": self.t("voicemeeter.outputs")}
        return web.json_response([{"value": key, "label": entry["label"], "group": groups[key[:-1]]}
                                  for key, entry in last.items() if isinstance(entry, dict) and req.query.get("only") in (None, key[:-1])])

    @action("mute", "voicemeeter.mute_or_unmute_a_channel", icon="volume-off", active="voicemeeter.{channel}.muted", fields=[
        CHANNEL,
        field("op", "voicemeeter.on_tap", kind="select", default="toggle",
              choices=[["toggle", "voicemeeter.toggle"], ["on", "voicemeeter.mute_text"], ["off", "voicemeeter.unmute"]]),
    ])
    async def mute(self, channel="strip0", op="toggle"):
        muted = (not (await self._entry(channel))["muted"]) if op == "toggle" else op == "on"
        await self._set(channel, "Mute", muted, muted=muted)

    @action("route", "voicemeeter.send_an_input_to_an_output", icon="swap", active="voicemeeter.{channel}.{out}", fields=[
        field("channel", "voicemeeter.input", kind="remote", url="/p/voicemeeter/channels?only=strip", custom=True, default="strip0"),
        field("out", "voicemeeter.output", kind="remote", url="/p/voicemeeter/channels?only=outs", custom=True, default="A1"),
    ])
    async def route(self, channel="strip0", out="A1"):
        entry = await self._entry(channel)
        if out not in self.last["outs"] or out not in entry:
            raise ValueError(self.t("voicemeeter.this_channel_doesnt_exist"))
        await self._set(channel, out, not entry[out], **{out: not entry[out]})

    @action("restart", "voicemeeter.restart_the_audio_engine", icon="refresh", short="voicemeeter.restart_engine")
    async def restart(self):
        self._remote().set("Command.Restart", 1)

    @control("volume", "voicemeeter.channel_volume", icon="volume", fields=[CHANNEL],
             value="voicemeeter.{channel}.vol", muted="voicemeeter.{channel}.muted", tap="voicemeeter.mute")
    async def volume(self, value, channel="strip0"):
        await self._set(channel, "Gain", round(FLOOR + value * SPAN, 1), vol=round(value, 3))

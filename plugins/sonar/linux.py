import asyncio
import json
from pathlib import Path

from dashhub.platform.linux import dbus, pulse

from . import headset

ASM = "name.giacomofurlan.ArctisManager.Next"
ASM_PATH = "/name/giacomofurlan/ArctisManager/Next"
ASM_SINKS = {"game": "Arctis_Game", "chatRender": "Arctis_Chat", "media": "Arctis_Media", "aux": "Arctis_Aux"}
ASM_MIC = "effect_output.sonar-micro-eq"
ASM_VOLUMES = Path.home() / ".config" / "arctis_manager" / "channel_volumes.json"


def steelseries(node):
    text = f"{node['name']} {node['description']} {node['props'].get('device.vendor.name', '')}".lower()
    return node["name"].startswith(("alsa_", "bluez_")) and ("steelseries" in text or "arctis" in text)


def chat(node):
    return "chat" in f"{node['name']} {node['description']}".lower()


class Backend:
    offline = "sonar.no_steelseries_headset_found"

    def __init__(self, plugin, channels):
        self.plugin = plugin
        self.channels = channels
        self.direct = headset.Direct()
        self.targets = {}
        self.asm = False
        self.mic = None

    def close(self):
        self.direct.close()

    async def _asm_call(self, obj, member, signature="", body=()):
        return (await dbus.call(ASM, f"{ASM_PATH}/{obj}", f"{ASM}.{obj}", member, signature, body))[0]

    async def _asm_info(self):
        status = json.loads(await self._asm_call("Status", "GetStatus") or "{}")
        flat = {k: v.get("value") for cat in status.values() if isinstance(cat, dict) for k, v in cat.items() if isinstance(v, dict)}
        power = flat.get("headset_power_status")
        out = {"name": headset.headset_name(), "via": "asm"}
        if power is not None:
            out["online"] = str(power) not in headset.OFF
        if flat.get("headset_battery_charge") is not None:
            out["battery"] = flat["headset_battery_charge"]
        charging = (flat.get("cable_charging"), flat.get("charging_status"), flat.get("headset_charging_status"), power)
        out["charging"] = any(v in ("on", "charging", "cable_charging") for v in charging)
        for key in ("chat_mix", "media_mix", "station_volume"):
            if flat.get(key) is not None:
                out[key] = flat[key]
        return out

    async def _asm_mic(self):
        if self.mic is None:
            try:
                settings = json.loads(await self._asm_call("Settings", "GetSettings"))
                self.mic = (settings.get("general") or {}).get("micro_input_source") or ""
            except Exception:
                self.mic = ""
        return self.mic

    async def _targets(self, sinks, sources):
        by_name = {n["name"]: ("sink", n) for n in sinks}
        physical = [n for n in sinks if steelseries(n)]
        main = next((n for n in physical if not chat(n)), None)
        default_sink = by_name.get(await pulse.default("sink"))
        out = {}
        if main or default_sink:
            out["master"] = ("sink", main) if main else default_sink
        if self.asm:
            for channel, name in ASM_SINKS.items():
                if name in by_name:
                    out[channel] = by_name[name]
        else:
            if main:
                out["game"] = ("sink", main)
            chat_sink = next((n for n in physical if chat(n)), None)
            if chat_sink:
                out["chatRender"] = ("sink", chat_sink)
        mics = {n["name"]: n for n in sources}
        mic = None
        if self.asm:
            mic = mics.get(ASM_MIC) or mics.get(await self._asm_mic())
        mic = mic or next((n for n in sources if steelseries(n)), None) or mics.get(await pulse.default("source"))
        if mic:
            out["chatCapture"] = ("source", mic)
        return out

    async def read(self):
        self.asm = await dbus.has(ASM)
        if self.asm:
            self.direct.close()
        sinks = await pulse.nodes("sinks")
        sources = [n for n in await pulse.nodes("sources") if not n["monitor"]]
        if not self.asm and not any(steelseries(n) for n in sinks + sources) and headset.find() is None:
            raise RuntimeError(self.plugin.t(self.offline))
        self.targets = await self._targets(sinks, sources)
        monitoring = {}
        for channel, _ in self.channels:
            target = self.targets.get(channel)
            monitoring[channel] = {"vol": target[1]["volume"], "muted": target[1]["muted"]} if target else {"vol": 0, "muted": False, "missing": True}
        out = {"streamer": False, "monitoring": monitoring, "both": monitoring, "via": "asm" if self.asm else "direct"}
        try:
            info = await self._asm_info() if self.asm else await asyncio.to_thread(self.direct.read)
        except Exception:
            info = None
        if info:
            out["headset"] = info
        elif self.direct.error == "permission":
            out["hint"] = self.plugin.t("sonar.no_access_to_the_headset_install")
        return out

    async def set(self, channel, mix, key, value, last):
        target = self.targets.get(channel)
        if not target:
            raise RuntimeError(self.plugin.t("sonar.this_channel_isnt_available"))
        kind, node = target
        if key == "mute":
            await pulse.set_mute(kind, node["name"], bool(value))
            return
        await pulse.set_volume(kind, node["name"], value)
        if self.asm and node["name"] in ASM_SINKS.values():
            await asyncio.to_thread(self._remember, node["name"], round(float(value) * 100))

    @staticmethod
    def _remember(name, percent):
        try:
            saved = json.loads(ASM_VOLUMES.read_text())
            saved = saved if isinstance(saved, dict) else {}
        except (OSError, ValueError):
            saved = {}
        saved[name] = max(0, min(100, percent))
        try:
            ASM_VOLUMES.parent.mkdir(parents=True, exist_ok=True)
            tmp = ASM_VOLUMES.with_suffix(".dashhub.tmp")
            tmp.write_text(json.dumps(saved))
            tmp.replace(ASM_VOLUMES)
        except OSError:
            pass

    async def settings(self):
        if not await dbus.has(ASM):
            return []
        device = json.loads(await self._asm_call("Settings", "GetSettings")).get("device") or {}
        return sorted(k for k, v in device.items() if isinstance(v, (int, float, bool)))

    async def change(self, setting, value):
        if not await dbus.has(ASM):
            raise RuntimeError(self.plugin.t("sonar.needs_arctis_sound_manager"))
        if not await self._asm_call("Settings", "SetSetting", "ss", [setting, json.dumps(value)]):
            raise RuntimeError(self.plugin.t("sonar.the_headset_refused_this_setting"))

"""The PC's presence and what it is doing, for automations and for Home Assistant, as part of the Computer extension.

It adds to `windows.*`, the Computer extension's state on every system, whether the session is locked, how long nobody
has touched the PC, when it last went to sleep and woke up, whether a microphone or a camera is in use, and the output of
the owner's command sensors. Automations react to those with the `change` and `when` triggers. It adds actions to turn
the screens back on, switch Wi-Fi and Bluetooth, and set the volume of one app. It can also show the PC in Home
Assistant through an MQTT broker.
"""
import asyncio
import os
import socket
import ssl
import sys
import time

from ...core import i18n
from ..activity_native import IdleProbe
from ...api import action, control, field
from ...dashboard.deck import all_actions
from ...toolkit.mqtt import MqttClient
from . import bridge, controls, sensors
from .windowing import WIDGET as OPEN_WINDOWS, Windowing

DEVICE_EVERY = 6
LABELS = {
    "cpu": "core.pc_ha_cpu", "ram": "core.pc_ha_ram", "gpu": "core.pc_ha_gpu", "cpu_temp": "core.pc_ha_cpu_temp",
    "gpu_temp": "core.pc_ha_gpu_temp", "disk": "core.pc_ha_disk", "net_down": "core.pc_ha_net_down", "net_up": "core.pc_ha_net_up",
    "locked": "core.pc_ha_locked", "away": "core.pc_ha_away", "idle": "core.pc_ha_idle", "mic": "core.pc_ha_mic",
    "camera": "core.pc_ha_camera", "lock": "core.pc_ha_lock", "sleep": "core.pc_ha_sleep", "screen_off": "core.pc_ha_screen_off",
    "wake_screen": "core.pc_ha_wake_screen",
}
PROBLEMS = {
    "auth": "core.pc_mqtt_auth", "refused": "core.pc_mqtt_refused", "timeout": "core.pc_mqtt_timeout", "tls": "core.pc_mqtt_tls",
    "dns": "core.pc_mqtt_dns", "unreachable": "core.pc_mqtt_unreachable", "protocol": "core.pc_mqtt_protocol",
    "subscribe": "core.pc_mqtt_subscribe", "closed": "core.pc_mqtt_closed",
}
SENSOR_CHOICES = [[key, LABELS[key]] for key in bridge.SENSORS]
BUTTON_CHOICES = [[key, LABELS[key]] for key in bridge.BUTTONS]
APP = field("app", "core.pc_app", kind="remote", url="/p/windows/apps", custom=True, help="core.pc_app_help")
TARGET = field("target", "core.pc_app_target", kind="select", default="app",
               choices=[["app", "core.pc_one_app"], ["group", "core.pc_app_group"], ["others", "core.pc_other_apps"]], help="core.pc_app_target_help")
APPS = field("apps", "core.pc_apps", kind="remote", url="/p/windows/apps", custom=True, multi=True, default=[], when="target=group",
             help="core.pc_apps_help")
SKIP = field("skip", "core.pc_apps", kind="hidden")
SETTINGS = [
    field("away_after", "core.pc_away_after", kind="number", default=300, min=15, max=3600, help="core.pc_away_after_help"),
    field("commands", "core.pc_commands", kind="textarea", default="", help="core.pc_commands_help"),
    field("command_every", "core.pc_command_every", kind="select", default="30",
          choices=[["10", "core.pc_every_10s"], ["30", "core.pc_every_30s"], ["60", "core.pc_every_minute"], ["300", "core.pc_every_5min"]]),
    field("ha", "core.pc_ha_on", kind="bool", default=False, help="core.pc_ha_on_help"),
    field("ha_host", "core.pc_ha_host", default="", when="ha", help="core.pc_ha_host_help"),
    field("ha_port", "core.pc_ha_port", kind="number", default=1883, min=1, max=65535, when="ha"),
    field("ha_tls", "core.pc_ha_tls", kind="bool", default=False, when="ha"),
    field("ha_user", "core.pc_ha_user", default="", when="ha"),
    field("ha_password", "core.pc_ha_password", kind="secret", default="", when="ha"),
    field("ha_name", "core.pc_ha_name", default="", when="ha", help="core.pc_ha_name_help"),
    field("ha_sensors", "core.pc_ha_sensors", kind="multi", choices=SENSOR_CHOICES, when="ha",
          default=["cpu", "ram", "locked", "away", "mic", "camera"]),
    field("ha_buttons", "core.pc_ha_buttons", kind="multi", choices=BUTTON_CHOICES, when="ha",
          default=["lock", "screen_off", "wake_screen"], help="core.pc_ha_buttons_help"),
    field("ha_sequences", "core.pc_ha_sequences", kind="remote", url="/api/admin/sequences", multi=True, default=[],
          when="ha", help="core.pc_ha_sequences_help"),
    field("ha_prefix", "core.pc_ha_prefix", default="homeassistant", when="ha", advanced=True),
]


def _int(value, low, high, default):
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return default


class PcIntegration(Windowing):
    """Mixed into the Computer extension of each system: `pc_start`, `pc_poll`, `pc_stop` and `pc_routes` run from its own
    start, poll, stop and routes."""

    shown_only = True
    audio_deck = audio_used = None

    widgets = [dict(type="windows.mixer", label="core.pc_app_mixer", icon="sliders", w=6, h=6, may=["windows.app_volume", "windows.app_mute"],
                    keywords=["mixer", "volume", "app", "mixeur", "son"], fields=[]),
               dict(type=OPEN_WINDOWS, label="core.win_open", icon="window", w=6, h=6, may=["windows.window_tap"],
                    keywords=["window", "taskbar", "switch", "app", "fenêtre", "barre des tâches"], fields=[])]

    async def pc_start(self):
        self.probe = IdleProbe()
        self.data = {"locked": None, "idle": None, "away": False, "slept_at": None, "woke_at": None,
                     "mic": None, "mic_apps": [], "camera": None, "camera_apps": [], "commands": {}, "apps": {}, "app_muted": {},
                     "mixer": [], "playing": [], "ha": None}
        self.latest = {}
        self.mixes = {}
        self.next_device = 0
        self.next_commands = 0
        self.commands_task = None
        self.client = self.client_task = None
        self.entities, self.sent = [], {}
        self.error = None
        self.commands = {}
        await self.configure()

    def audio_wanted(self):
        if self.host.deck is not self.audio_deck:
            self.audio_deck = self.host.deck
            self.audio_used = any(a.get("do") == "windows.audio_device" for a in all_actions(self.audio_deck))
        reads = self.host.usage.reads
        return reads("windows", "volume", "muted", "mute"), reads("windows", "mic_muted", "mic_mute"), self.audio_used

    async def pc_stop(self):
        self.windowing_stop()
        await self._disconnect()
        if self.commands_task:
            self.commands_task.cancel()
        self.probe.close()

    async def configure(self):
        self.commands = sensors.parse_commands(self.config.get("commands"))
        self.next_commands = 0
        self.data["commands"] = {k: v for k, v in self.data["commands"].items() if k in self.commands}
        await self._disconnect()
        if self.wanted():
            self._connect()
        usage = getattr(self.host, "usage", None)
        if usage:
            usage.changed()

    def wanted(self):
        return bool(self.config.get("ha") and str(self.config.get("ha_host") or "").strip())

    def watching(self):
        """Words that keep the values sent to Home Assistant computed while no screen shows them."""
        if not self.wanted():
            return ()
        return [part for key in self.config.get("ha_sensors") or () if key in bridge.SENSORS
                for part in bridge.SENSORS[key][0].split(".")]

    def pc_routes(self):
        return [("GET", "apps", self._apps), ("GET", "app_icon", self._app_icon), *self.windowing_routes()]

    async def _apps(self, req):
        from aiohttp import web

        found = await controls.apps()
        return web.json_response([{"value": key, "label": entry["name"]} for key, entry in sorted(found.items())])

    async def _app_icon(self, req):
        from ..apps import app_icon

        entry = (await controls.apps()).get(req.query.get("app", ""))
        return self._icon_reply(entry and await asyncio.to_thread(app_icon, entry["exe"], os.path.basename(entry["exe"]) or entry["name"]))

    @staticmethod
    def _icon_reply(data):
        from aiohttp import web

        if not data:
            raise web.HTTPNotFound()
        kind = "image/svg+xml" if b"<svg" in data[:2048] else "image/jpeg" if data[:3] == b"\xff\xd8\xff" else "image/png"
        return web.Response(body=data, content_type=kind, headers={"Cache-Control": "max-age=86400", "Content-Security-Policy": "sandbox"})

    # State

    def _publish_data(self):
        self.latest = {**(self.host.state.get(self.id) or self.latest), **self.data}
        self.publish(dict(self.latest))

    def power_changed(self, event):
        now = round(time.time() * 1000)
        self.data["slept_at" if event == "sleep" else "woke_at"] = now
        self._publish_data()

    async def pc_poll(self, out):
        """Adds the PC's presence, devices, commands and app volumes to `out`, the rest of the extension's state."""
        self.windowing_sync()
        away_after = _int(self.config.get("away_after"), 15, 3600, 300)
        sample = await self.probe.read(threshold=away_after)
        d = self.data
        d["locked"] = sample.locked
        d["idle"] = None if sample.idle_seconds is None else int(sample.idle_seconds)
        d["away"] = bool(sample.locked) or (d["idle"] is not None and d["idle"] >= away_after)
        now = time.time()
        if sample.interrupted and not (d["woke_at"] and now * 1000 - d["woke_at"] < 60000):
            d["woke_at"] = round(now * 1000)
        usage = getattr(self.host, "usage", None)
        if now >= self.next_device and (usage is None or usage.reads(self.id, "mic", "mic_apps", "camera", "camera_apps")):
            self.next_device = now + DEVICE_EVERY
            mic, cam = await asyncio.gather(sensors.microphone(), sensors.camera())
            d["mic"], d["mic_apps"] = (None, []) if mic is None else (bool(mic), [a for a in mic if a])
            d["camera"], d["camera_apps"] = (None, []) if cam is None else (bool(cam), [a for a in cam if a])
        # Strict: profiles have an "apps" key too, and reading every app's volume is only for the sliders and the mixer.
        if usage is not None and usage.reads(self.id, "app_level", "app_muted", "mixer", strict=True):
            self._mix(await controls.apps())
        if self.commands and now >= self.next_commands and not (self.commands_task and not self.commands_task.done()):
            self.next_commands = now + _int(self.config.get("command_every"), 10, 300, 30)
            self.commands_task = asyncio.create_task(self._run_commands())
        self.latest = {**out, **d}
        self._send_states()
        return dict(self.latest)

    async def _run_commands(self):
        names = list(self.commands)
        values = await asyncio.gather(*(sensors.run_command(self.commands[n], 10) for n in names), return_exceptions=True)
        self.data["commands"] = {n: (None if isinstance(v, BaseException) else v) for n, v in zip(names, values)}
        self._publish_data()
        self._send_states()

    def _mix(self, found):
        d = self.data
        d["apps"] = {key: entry["volume"] / 100 for key, entry in found.items()}
        d["app_muted"] = {key: entry["muted"] for key, entry in found.items()}
        d["playing"] = sorted(key for key, entry in found.items() if entry["playing"])
        d["mixer"] = None if sys.platform == "darwin" else [
            {"app": key, "name": entry["name"], "volume": entry["volume"] / 100, "muted": entry["muted"]}
            for key, entry in sorted(found.items(), key=lambda item: item[1]["name"].lower()) if entry["playing"]]

    def hide_commands(self, key, value):
        return {**value, "commands": {}} if key == self.id and isinstance(value, dict) else value

    # Actions

    async def _do(self, work):
        try:
            return await work
        except (RuntimeError, ValueError) as e:
            text = str(e)
            if text.startswith("core.pc_"):
                raise RuntimeError(self.t(text)) from None
            print(f"computer: {text}", flush=True)
            raise RuntimeError(i18n.t("core.didnt_work_on_this_pc")) from None

    @action("wake_screen", "core.pc_wake_screen", icon="monitor", short="core.pc_wake_screen_short",
            keywords=["screen", "display", "wake", "écran"])
    async def wake_screen(self):
        await self._do(controls.wake_screen())

    @action("radio", "core.pc_radio", icon="wifi", short="core.pc_radio_short", keywords=["wifi", "bluetooth", "radio"], fields=[
        field("kind", "core.pc_radio_kind", kind="select", default="wifi", choices=[["wifi", "core.pc_wifi"], ["bluetooth", "core.pc_bluetooth"]]),
        field("turn", "core.pc_turn", kind="select", default="toggle",
              choices=[["toggle", "core.pc_toggle"], ["on", "core.pc_on"], ["off", "core.pc_off"]]),
    ])
    async def radio(self, kind="wifi", turn="toggle"):
        await self._do(controls.radio(kind, turn))

    @action("app_volume", "core.pc_app_volume", icon="volume", short="core.pc_app_volume_short",
            keywords=["volume", "app", "mixer", "son"], fields=[
        APP, field("level", "core.pc_level", kind="number", default=50, min=0, max=100)])
    async def app_volume(self, app="", level=50):
        await self._do(controls.set_app_volume(app, level))
        self.data["apps"][app] = max(0, min(100, round(float(level)))) / 100

    @action("app_mute", "core.pc_app_mute", icon="volume-off", active="windows.app_muted.{app}", keywords=["mute", "app", "mixer", "son"],
            fields=[APP])
    async def app_mute(self, app=""):
        muted = not self.data["app_muted"].get(app, False)
        await self._do(controls.set_app_mute(app, muted))
        self.data["app_muted"][app] = muted
        self.refresh()

    @control("app_level", "core.pc_app_volume", icon="volume", value="windows.apps.{app}", muted="windows.app_muted.{app}",
             tap="windows.app_mute", pool="windows.playing", fields=[TARGET, {**APP, "when": "target=app"}, APPS, SKIP])
    async def app_level(self, value, app="", target="app", apps=(), skip=()):
        if target not in ("group", "others"):
            return await self.app_volume(app, float(value) * 100)
        if sys.platform == "darwin":
            raise RuntimeError(self.t("core.pc_not_on_mac"))
        found = await self._do(controls.apps())
        if target == "group":
            members = [a for a in apps if isinstance(a, str) and a in found] if isinstance(apps, list) else []
        else:
            members = [key for key, entry in found.items() if entry["playing"] and key not in set(skip or ())]
        if not members:
            raise RuntimeError(self.t("core.pc_no_app_to_set"))
        now = {key: found[key]["volume"] for key in members}
        # The mix is remembered while the volumes are the ones this slider set: an app pushed to 0 or 100 gets its distance back.
        kept = self.mixes.get(tuple(sorted(members)))
        spread = kept[0] if kept and kept[1] == now else controls.spread(now)
        levels = controls.shifted(spread, float(value) * 100)
        if len(self.mixes) > 50:
            self.mixes.clear()
        self.mixes[tuple(sorted(members))] = (spread, levels)
        failed = []
        for key, level in levels.items():
            if level == found[key]["volume"]:
                continue
            # An app that stopped meanwhile is skipped: the others still move.
            try:
                await self._do(controls.set_app_volume(key, level))
                self.data["apps"][key] = level / 100
            except RuntimeError as e:
                failed.append(e)
        if failed and len(failed) == sum(level != found[key]["volume"] for key, level in levels.items()):
            raise failed[0]

    # Home Assistant

    def _label(self, key):
        if key in LABELS:
            return self.t(LABELS[key])
        return key.removeprefix("command_")

    def _sequences(self):
        chosen = set(self.config.get("ha_sequences") or [])
        return [(s["id"], s.get("name") or s["id"]) for s in (self.host.deck.get("sequences") or []) if s.get("id") in chosen]

    def _connect(self):
        name = str(self.config.get("ha_name") or "").strip() or socket.gethostname()
        self.disc = bridge.Discovery(str(self.config.get("ha_prefix") or "homeassistant"), name, self._label)
        host = str(self.config["ha_host"]).strip()
        context = ssl.create_default_context() if self.config.get("ha_tls") else None
        self.client = MqttClient(host, _int(self.config.get("ha_port"), 1, 65535, 1883), client_id=f"dashhub-{self.disc.node}",
                                 username=self.config.get("ha_user") or None, password=self.config.get("ha_password") or None,
                                 ssl=context, topics=[f"{self.disc.base}/run/+"], on_message=self._pressed,
                                 on_connect=self._announce, on_state=self._link, will=(self.disc.availability, "offline", True),
                                 skip_retained=True)
        self.client_task = asyncio.create_task(self.client.run())

    async def _disconnect(self):
        client, task = self.client, self.client_task
        self.client = self.client_task = None
        if client and client.connected:
            try:
                await client.publish(self.disc.availability, "offline", retain=True)
            except Exception:  # noqa: BLE001 - the broker marks it offline anyway
                pass
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self.data["ha"] = None

    def _link(self, connected, error):
        self.data["ha"] = "connected" if connected else error
        self.error = None if connected or not error else self.t("core.pc_ha_problem", problem=self.t(PROBLEMS.get(error, "core.pc_mqtt_other")))
        self.refresh()

    async def _announce(self):
        self.entities = bridge.entities(self.disc, self.config.get("ha_sensors") or [], self.config.get("ha_buttons") or [],
                                        list(self.commands), self._sequences())
        topics = [e[0] for e in self.entities]
        for topic in set(await self.storage.get("ha_topics", []) or []) - set(topics):
            await self.client.publish(topic, "", retain=True)
        for topic, config, _, _ in self.entities:
            await self.client.publish(topic, config, retain=True)
        await self.storage.set("ha_topics", topics)
        await self.client.publish(self.disc.availability, "online", retain=True)
        self.sent = {}
        await self._states()

    def _send_states(self):
        if self.client and self.client.connected:
            asyncio.create_task(self._states())

    async def _states(self):
        state = {**self.host.state, self.id: {**(self.host.state.get(self.id) or {}), **self.latest, **self.data}}
        for _, _, topic, what in self.entities:
            if isinstance(what, tuple):
                text = bridge.payload(what[0], bridge.read(state, what[1]))
                if text is not None and self.sent.get(topic) != text:
                    self.sent[topic] = text
                    try:
                        await self.client.publish(topic, text, retain=True)
                    except Exception:  # noqa: BLE001 - sent again after the reconnection
                        self.sent.pop(topic, None)
                        return

    def _pressed(self, topic, body):
        key = self.disc.pressed(topic)
        for _, _, command, what in self.entities:
            if command == topic and isinstance(what, list) and key and body.strip() in (b"PRESS", b""):
                asyncio.create_task(self.host.run(what))
                return

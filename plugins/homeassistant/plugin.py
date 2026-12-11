import asyncio
import json
import re
import time
from datetime import datetime
from urllib.parse import urlsplit

import aiohttp
from aiohttp import web

from dashhub.api import Plugin, action, button, control, field, player, preset, slider

MODES = [["toggle", "homeassistant.toggle"], ["on", "homeassistant.turn_on"], ["off", "homeassistant.turn_off"]]
DEVICES = ("light", "switch", "fan", "input_boolean", "scene", "script", "automation", "lock", "cover", "valve", "alarm_control_panel",
           "button", "input_button", "media_player", "climate", "vacuum", "siren", "humidifier", "timer", "counter", "update",
           "input_select", "select", "input_number", "number")
SWITCHED = ("light", "switch", "fan", "input_boolean", "automation", "media_player", "climate", "siren", "humidifier", "remote", "water_heater", "group")
LEVELS = ("light", "cover", "valve", "fan", "media_player", "climate", "input_number", "number", "humidifier")
NUMERIC = ("sensor", "input_number", "number", "counter", "todo")
ROOM_DEVICES = ("light", "climate", "cover", "valve", "fan", "switch", "input_boolean", "media_player", "remote", "lock", "vacuum", "lawn_mower",
                "humidifier", "water_heater", "siren", "alarm_control_panel", "camera", "scene", "script")
ALERT_CLASSES = ("moisture", "smoke", "gas", "carbon_monoxide", "door", "window", "opening", "garage_door", "motion", "occupancy", "presence",
                 "safety", "problem")
SENSOR_CLASSES = ("temperature", "humidity", "illuminance", "carbon_dioxide", "pm25", "power", "pressure")
CARDS = ("room", "lights", "covers", "sensors", "scenes")
ACTIVE = {"lock": {"locked"}, "cover": {"open", "opening"}, "valve": {"open", "opening"}, "media_player": {"playing"},
          "vacuum": {"cleaning", "returning"}, "climate": {"heat", "cool", "heat_cool", "auto", "dry", "fan_only"},
          "person": {"home"}, "device_tracker": {"home"}, "timer": {"active"}}
ICONS = {"light": "lightbulb", "switch": "plug", "input_boolean": "power", "fan": "windy", "scene": "star", "script": "play", "automation": "bolt",
         "lock": "lock", "cover": "window", "valve": "water", "alarm_control_panel": "shield", "button": "power", "input_button": "power",
         "media_player": "speaker", "climate": "thermometer", "vacuum": "bot", "siren": "siren", "humidifier": "drop", "binary_sensor": "eye",
         "sensor": "chart", "camera": "video", "person": "user", "device_tracker": "map-pin", "zone": "map-pin", "todo": "list", "timer": "timer",
         "counter": "plus", "input_number": "sliders", "number": "sliders", "input_select": "list", "select": "list", "input_text": "type",
         "text": "type", "input_datetime": "clock", "sun": "sun", "weather": "cloud-sun", "update": "download", "notify": "send",
         "tts": "megaphone", "remote": "tv", "water_heater": "water", "lawn_mower": "leaf", "calendar": "clock", "event": "bell"}
CLASS_ICONS = {"temperature": "thermometer", "humidity": "drop", "moisture": "water", "battery": "battery", "power": "bolt", "energy": "bolt",
               "current": "bolt", "voltage": "bolt", "illuminance": "sun", "light": "sun", "pressure": "speed", "carbon_dioxide": "leaf",
               "pm25": "leaf", "pm10": "leaf", "aqi": "leaf", "volatile_organic_compounds": "leaf", "wind_speed": "windy", "timestamp": "clock",
               "duration": "clock", "monetary": "coin", "signal_strength": "wifi", "connectivity": "wifi", "gas": "fire", "water": "water",
               "door": "door", "opening": "door", "gate": "door", "window": "window", "garage": "garage", "garage_door": "garage",
               "motion": "walk", "occupancy": "walk", "presence": "walk", "smoke": "fire", "heat": "fire", "carbon_monoxide": "alert",
               "problem": "alert", "safety": "alert", "tamper": "alert", "lock": "lock", "plug": "plug", "outlet": "plug", "sound": "volume",
               "vibration": "pulse", "tv": "tv"}
COMMANDS = {
    "cover": {"open": "open_cover", "close": "close_cover", "stop": "stop_cover"},
    "valve": {"open": "open_valve", "close": "close_valve", "stop": "stop_valve"},
    "lock": {"lock": "lock", "unlock": "unlock", "open": "open"},
    "vacuum": {"start": "start", "pause": "pause", "stop": "stop", "dock": "return_to_base", "locate": "locate"},
    "alarm_control_panel": {"arm_home": "alarm_arm_home", "arm_away": "alarm_arm_away", "arm_night": "alarm_arm_night",
                            "arm_vacation": "alarm_arm_vacation", "disarm": "alarm_disarm"},
    "media_player": {"play_pause": "media_play_pause", "play": "media_play", "pause": "media_pause", "next": "media_next_track",
                     "previous": "media_previous_track", "stop": "media_stop", "mute": "volume_mute", "volume_up": "volume_up",
                     "volume_down": "volume_down"},
    "automation": {"trigger": "trigger"},
    "counter": {"increment": "increment", "decrement": "decrement", "reset": "reset"},
    "timer": {"start": "start", "pause": "pause", "cancel": "cancel", "finish": "finish"},
    "button": {"press": "press"},
    "input_button": {"press": "press"},
    "update": {"install": "install"},
}
COMMAND_LABELS = {
    "open": "homeassistant.open", "close": "homeassistant.close", "stop": "homeassistant.stop", "lock": "homeassistant.lock",
    "unlock": "homeassistant.unlock", "start": "homeassistant.start", "pause": "homeassistant.pause", "dock": "homeassistant.back_to_the_dock",
    "locate": "homeassistant.locate", "arm_home": "homeassistant.arm_home", "arm_away": "homeassistant.arm_away",
    "arm_night": "homeassistant.arm_night", "arm_vacation": "homeassistant.arm_vacation", "disarm": "homeassistant.disarm",
    "play_pause": "homeassistant.play_or_pause", "play": "homeassistant.play", "next": "homeassistant.next_track",
    "previous": "homeassistant.previous_track", "mute": "homeassistant.mute_or_unmute", "volume_up": "homeassistant.volume_up",
    "volume_down": "homeassistant.volume_down", "trigger": "homeassistant.run_now", "increment": "homeassistant.add_one",
    "decrement": "homeassistant.remove_one", "reset": "homeassistant.reset", "cancel": "homeassistant.cancel",
    "finish": "homeassistant.finish", "press": "homeassistant.press", "install": "homeassistant.install",
}
SELECT = [("option", "options", "select_option", "option")]
OPTIONS = {
    "input_select": SELECT, "select": SELECT,
    "climate": [("mode", "hvac_modes", "set_hvac_mode", "hvac_mode"), ("preset", "preset_modes", "set_preset_mode", "preset_mode")],
    "fan": [("preset", "preset_modes", "set_preset_mode", "preset_mode")],
    "media_player": [("source", "source_list", "select_source", "source")],
    "light": [("effect", "effect_list", "turn_on", "effect")],
}
OPTION_LABELS = {"option": "homeassistant.option", "mode": "homeassistant.mode", "preset": "homeassistant.preset",
                 "source": "homeassistant.source", "effect": "homeassistant.effect"}
HEX = re.compile(r"#?([0-9a-f]{3}|[0-9a-f]{6})", re.I)
CANDIDATE = re.compile(r"(?=(?<![a-z0-9_])([a-z_]+\.[a-z0-9_]+))")
GAP = 0.5


HOME_ACTIONS = ["homeassistant.entity", "homeassistant.set_level", "homeassistant.color", "homeassistant.temperature", "homeassistant.option", "homeassistant.oscillate", "homeassistant.command", "homeassistant.area", "homeassistant.area_lights"]


class AuthFailed(Exception):
    pass


def ws_url(url):
    parts = urlsplit(str(url or "").strip())
    if parts.scheme not in ("http", "https", "ws", "wss") or not parts.netloc:
        return ""
    scheme = "wss" if parts.scheme in ("https", "wss") else "ws"
    return f"{scheme}://{parts.netloc}{parts.path.rstrip('/')}/api/websocket"


def http_url(url):
    return ws_url(url).replace("ws", "http", 1).removesuffix("/api/websocket")


def rgb(color):
    m = HEX.fullmatch(str(color or "").strip())
    if not m:
        return None
    h = m.group(1)
    h = "".join(c * 2 for c in h) if len(h) == 3 else h
    return [int(h[i:i + 2], 16) for i in (0, 2, 4)]


def is_on(entity_id, state):
    domain = entity_id.split(".", 1)[0]
    if domain == "alarm_control_panel":
        return str(state).startswith("armed")
    return state in ACTIVE.get(domain, {"on"})


def number(value, digits=2):
    try:
        n = round(float(value), digits)
    except (TypeError, ValueError, OverflowError):
        return None
    if n != n or abs(n) == float("inf"):
        return None
    return int(n) if n == int(n) else n


def stamp(text):
    try:
        return datetime.fromisoformat(str(text)).timestamp()
    except ValueError:
        return None


def icon_for(domain, cls, state):
    if domain == "lock" and state in ("unlocked", "open"):
        return "lock-open"
    return CLASS_ICONS.get(cls) or ICONS.get(domain, "home")


def level_of(domain, state, a):
    try:
        if domain == "light":
            return round((a.get("brightness") or 0) / 255, 3) if state == "on" else 0
        if domain == "fan":
            return None if a.get("percentage") is None else round(a["percentage"] / 100, 3) if state == "on" else 0
        if domain in ("cover", "valve"):
            return None if a.get("current_position") is None else round(a["current_position"] / 100, 3)
        if domain == "media_player":
            return None if a.get("volume_level") is None else round(float(a["volume_level"]), 3)
        low, high, now = span_of(domain, state, a)
        return round(min(1.0, max(0.0, (float(now) - low) / (high - low))), 3)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def span_of(domain, state, a):
    if domain == "climate":
        return float(a["min_temp"]), float(a["max_temp"]), a.get("temperature")
    if domain == "humidifier":
        return float(a.get("min_humidity", 0)), float(a.get("max_humidity", 100)), a.get("humidity")
    if domain in ("input_number", "number"):
        return float(a["min"]), float(a["max"]), state
    raise ValueError(domain)


def nest(flat):
    out = {}
    for entity_id, value in flat.items():
        domain, _, name = entity_id.partition(".")
        out.setdefault(domain, {})[name] = value
    return out


def entities_field(key, label, domains=None, **extra):
    query = "all=1" if domains is None else "d=" + ",".join(domains)
    return field(key, label, kind="remote", url=f"/p/homeassistant/entities?{query}", **extra)


class HomeAssistant(Plugin):
    id = "homeassistant"
    opt_in = True
    interval = 30
    always = True
    name = "homeassistant.name"
    description = "homeassistant.description"
    setup_help = "homeassistant.setup_help"
    icon = "home"
    settings = [
        field("url", "homeassistant.address", default="http://homeassistant.local:8123", help="homeassistant.address_help", required=True),
        field("token", "homeassistant.token", kind="secret", help="homeassistant.token_help", required=True),
        field("event", "homeassistant.banner_event", default="dashhub_notify", help="homeassistant.banner_event_help"),
        field("persistent", "homeassistant.show_notifications", kind="bool", default=False, help="homeassistant.show_notifications_help"),
        field("alarm_code", "homeassistant.alarm_code", kind="secret", help="homeassistant.alarm_code_help", advanced=True),
    ]
    widgets = [
        player("homeassistant.player", "homeassistant.player", icon="speaker",
               fields=[entities_field("entity", "homeassistant.speaker", ("media_player",))], may=["homeassistant.command", "homeassistant.seek"]),
        dict(type="homeassistant.entity", may=HOME_ACTIONS, label="homeassistant.device_tile", icon="home", w=2, h=2, fields=[
            entities_field("entity", "homeassistant.device", help="homeassistant.sensitive_hint"),
            field("name", "homeassistant.name_shown"),
            field("icon", "homeassistant.icon", kind="icon"),
            field("tap", "homeassistant.on_tap", kind="select", default="auto", help="homeassistant.on_tap_help", choices=[
                ["auto", "homeassistant.the_usual"], ["toggle", "homeassistant.toggle"], ["sheet", "homeassistant.open_the_controls"],
                ["none", "homeassistant.nothing"]]),
        ]),
        dict(type="homeassistant.thermostat", may=HOME_ACTIONS, label="homeassistant.thermostat", icon="thermometer", w=4, h=2, fields=[
            entities_field("entity", "homeassistant.thermostat", ("climate",)),
            field("name", "homeassistant.name_shown"),
        ]),
        dict(type="homeassistant.camera", may=[], label="homeassistant.camera", icon="video", w=4, h=4, fields=[
            entities_field("entity", "homeassistant.camera", ("camera",)),
            field("every", "homeassistant.new_picture_every", kind="range", default=5, min=2, max=60, step=1, plus="homeassistant.seconds"),
        ]),
        dict(type="homeassistant.room", may=HOME_ACTIONS, label="homeassistant.room", icon="sofa", w=4, h=4, fields=[
            field("area", "homeassistant.area", kind="remote", url="/p/homeassistant/areas", help="homeassistant.area_help"),
            field("name", "homeassistant.name_shown"),
            entities_field("devices", "homeassistant.devices_shown", DEVICES, multi=True, help="homeassistant.devices_shown_help"),
            field("slider", "homeassistant.brightness_slider", kind="bool", default=True),
            field("color", "homeassistant.color_swatches", kind="bool", default=False),
        ]),
        dict(type="homeassistant.home", may=HOME_ACTIONS, label="homeassistant.whole_home", icon="home", w=8, h=4, fields=[
            field("rooms", "homeassistant.rooms_shown", kind="remote", url="/p/homeassistant/areas", multi=True, help="homeassistant.rooms_shown_help"),
            field("summary", "homeassistant.show_alerts", kind="bool", default=True),
            field("motion", "homeassistant.count_motion", kind="bool", default=False),
        ]),
        dict(type="homeassistant.lights", may=HOME_ACTIONS, label="homeassistant.lights_card", icon="lightbulb", w=4, h=4, fields=[
            field("area", "homeassistant.area", kind="remote", url="/p/homeassistant/areas", help="homeassistant.card_area_help"),
            entities_field("entities", "homeassistant.lights_shown", ("light",), multi=True, help="homeassistant.shown_help"),
            field("name", "homeassistant.name_shown"),
        ]),
        dict(type="homeassistant.covers", may=HOME_ACTIONS, label="homeassistant.covers_card", icon="window", w=4, h=4, fields=[
            field("area", "homeassistant.area", kind="remote", url="/p/homeassistant/areas", help="homeassistant.card_area_help"),
            entities_field("entities", "homeassistant.covers_shown", ("cover", "valve"), multi=True, help="homeassistant.shown_help"),
            field("name", "homeassistant.name_shown"),
            field("slider", "homeassistant.position_slider", kind="bool", default=True),
        ]),
        dict(type="homeassistant.sensors", may=HOME_ACTIONS, label="homeassistant.sensors_card", icon="chart", w=4, h=3, fields=[
            field("area", "homeassistant.area", kind="remote", url="/p/homeassistant/areas", help="homeassistant.card_area_help"),
            entities_field("entities", "homeassistant.sensors_shown", ("sensor", "binary_sensor"), multi=True, help="homeassistant.shown_help"),
            field("name", "homeassistant.name_shown"),
        ]),
        dict(type="homeassistant.scenes", may=HOME_ACTIONS, label="homeassistant.scenes_card", icon="star", w=4, h=2, fields=[
            field("area", "homeassistant.area", kind="remote", url="/p/homeassistant/areas", help="homeassistant.card_area_help"),
            entities_field("entities", "homeassistant.scenes_shown", ("scene", "script"), multi=True, help="homeassistant.shown_help"),
        ]),
        dict(type="homeassistant.remote", may=HOME_ACTIONS, label="homeassistant.remote_card", icon="tv", w=4, h=4, fields=[
            entities_field("entity", "homeassistant.speaker", ("media_player",)),
            field("name", "homeassistant.name_shown"),
        ]),
        dict(type="homeassistant.alarm", may=HOME_ACTIONS, label="homeassistant.alarm_card", icon="shield", w=4, h=3, fields=[
            entities_field("entity", "homeassistant.alarm", ("alarm_control_panel",), help="homeassistant.sensitive_hint"),
            field("name", "homeassistant.name_shown"),
        ]),
        dict(type="homeassistant.energy", may=HOME_ACTIONS, label="homeassistant.energy_card", icon="bolt", w=4, h=4, fields=[
            entities_field("entities", "homeassistant.meters_shown", ("sensor",), multi=True, help="homeassistant.meters_shown_help"),
            field("name", "homeassistant.name_shown"),
        ]),
        dict(type="homeassistant.todo", may=["homeassistant.todo_add", "homeassistant.todo_check"], label="homeassistant.to_do_list", icon="list", w=4, h=4, fields=[
            entities_field("entity", "homeassistant.list", ("todo",)),
            field("name", "homeassistant.name_shown"),
            field("add", "homeassistant.allow_adding", kind="bool", default=True),
            field("done", "homeassistant.show_ticked_items", kind="bool", default=False),
        ]),
        dict(type="homeassistant.activity", may=[], label="homeassistant.messages", icon="bell", w=4, h=4, fields=[]),
    ]
    presets = [
        button("homeassistant.light_action", "lightbulb", "homeassistant.light", mode="toggle"),
        slider("homeassistant.light_brightness", "lightbulb", "homeassistant.brightness"),
        slider("homeassistant.device_level", "sliders", "homeassistant.level"),
        button("homeassistant.scene_action", "star", "homeassistant.scene"),
        button("homeassistant.script", "play", "homeassistant.script"),
        button("homeassistant.lights_off", "lightbulb", "homeassistant.area", what="lights", mode="off"),
        button("homeassistant.ask_assist", "chat", "homeassistant.assist"),
        preset("homeassistant.lights_on", "lightbulb", "value", text="{homeassistant.lights_on}", label="homeassistant.lights_on", icon="lightbulb"),
    ]

    async def start(self):
        self.ws = None
        self.waiting = {}
        self.next_id = 0
        self.problem = "connecting"
        self.raw = {}
        self.areas = {}
        self.registry = {}
        self.entity_area = {}
        self.services = {}
        self.loaded = 0.0
        self.watched = set()
        self.asked = {}
        self.rooms = {}
        self.meters = []
        self.todo = {}
        self.todo_at = {}
        self.jobs = set()
        self.seen_deck = None
        self.stale = True
        self.timer = None
        self.last = 0.0
        self._flush()
        self.task = asyncio.create_task(self._keep())

    async def stop(self):
        self.task.cancel()
        for job in self.jobs:
            job.cancel()
        if self.timer:
            self.timer.cancel()
        if self.ws is not None:
            await self.ws.close()

    async def configure(self):
        if self.ws is not None:
            await self.ws.close()
        self.task.cancel()
        self.task = asyncio.create_task(self._keep())

    async def poll(self):
        if self.ws is None:
            return
        try:
            await self._refresh(600)
            for entity_id in [e for e in self.watched if e.startswith("todo.") and time.monotonic() - self.todo_at.get(e, 0) > 20]:
                await self._load_todo(entity_id)
        except RuntimeError:
            pass
        self._flush()

    def status(self):
        return {
            "ready": None, "connecting": self.t("homeassistant.connecting"), "address": self.t("homeassistant.check_the_address"),
            "auth": self.t("homeassistant.wrong_token" if self.config.get("token") else "homeassistant.paste_a_token"),
            "off": self.t("homeassistant.isnt_answering"),
        }.get(self.problem, self.problem)

    def routes(self):
        return [*[("GET", domain, self._list(domain)) for domain in ("light", "scene", "script")], ("GET", "entities", self._list(None)),
                ("GET", "areas", self._areas), ("GET", "commands", self._commands), ("GET", "options", self._options),
                ("GET", "notifiers", self._notifiers), ("GET", "voices", self._voices), ("GET", "watch", self._watch),
                ("GET", "camera", self._camera), ("GET", "art", self._art)]

    # Routes

    def _list(self, domain):
        async def route(req):
            query = req.query if req is not None else {}
            wanted = (domain,) if domain else tuple(d for d in query.get("d", "").split(",") if d) or (None if query.get("all") else DEVICES)
            items = sorted((eid.split(".", 1)[0], self._name(eid), eid) for eid in self.raw
                           if (wanted is None or eid.split(".", 1)[0] in wanted) and not (self.registry.get(eid) or {}).get("hb"))
            return web.json_response([{"value": eid, "label": name, "icon": self._icon(eid),
                                       **({} if domain else {"group": d})} for d, name, eid in items])
        return route

    async def _areas(self, _):
        await self._refresh(15)
        return web.json_response([{"value": area, "label": name, "icon": "sofa"} for area, name in sorted(self.areas.items(), key=lambda x: x[1])])

    async def _commands(self, req):
        domain = req.query.get("entity", "").split(".", 1)[0]
        return web.json_response([{"value": c, "label": self.t(COMMAND_LABELS[c])} for c in COMMANDS.get(domain, {})])

    async def _options(self, req):
        entity_id = req.query.get("entity", "")
        attrs = (self.raw.get(entity_id) or {}).get("attributes") or {}
        return web.json_response([{"value": f"{kind}:{o}", "label": str(o), "group": self.t(OPTION_LABELS[kind])}
                                  for kind, source, _, _ in OPTIONS.get(entity_id.split(".", 1)[0], []) for o in attrs.get(source) or []])

    async def _notifiers(self, _):
        await self._refresh(15)
        services = [{"value": f"notify.{name}", "label": name} for name in sorted(self.services.get("notify") or {}) if name != "send_message"]
        return web.json_response(services + [{"value": eid, "label": self._name(eid)} for eid in sorted(self.raw) if eid.startswith("notify.")])

    async def _voices(self, _):
        await self._refresh(15)
        return web.json_response([{"value": v, "label": self._name(v) if v in self.raw else v} for v in self._engines()])

    async def _watch(self, req):
        for entity_id in req.query.get("entity", "").split(","):
            if entity_id in self.raw:
                self.asked.pop(entity_id, None)
                self.asked[entity_id] = True
        while len(self.asked) > 200:
            self.asked.pop(next(iter(self.asked)))
        self.stale = True
        self._flush()
        return web.json_response({"ok": True})

    async def _camera(self, req):
        entity_id = req.query.get("entity", "")
        if not entity_id.startswith("camera.") or entity_id not in self.raw:
            raise web.HTTPNotFound()
        return await self._image(f"/api/camera_proxy/{entity_id}")

    async def _art(self, req):
        entity_id = req.query.get("entity", "")
        if not entity_id.startswith("media_player."):
            raise web.HTTPNotFound()
        return await self._image(((self.raw.get(entity_id) or {}).get("attributes") or {}).get("entity_picture"))

    async def _image(self, path):
        base = http_url(self.config.get("url"))
        path = str(path or "")
        ours = path.startswith("/")
        if not path or not base or self.ws is None or not (ours or urlsplit(path).scheme in ("http", "https")):
            raise web.HTTPNotFound()
        headers = {"Authorization": f"Bearer {self.config.get('token')}"} if ours else {}
        try:
            async with self.http.get(base + path if ours else path, headers=headers, allow_redirects=not ours) as answer:
                kind = answer.headers.get("Content-Type", "").split(";")[0].strip()
                if answer.status != 200 or not kind.startswith("image/"):
                    raise web.HTTPBadGateway()
                body = await answer.read()
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            raise web.HTTPBadGateway() from None
        return web.Response(body=body, content_type=kind, headers={"Cache-Control": "no-store"})

    # Connection

    async def _keep(self):
        wait = 2
        while True:
            try:
                await self._session()
                wait = 2
            except AuthFailed:
                self._offline("auth")
                wait = 60
            except ValueError:
                self._offline("address")
                wait = 60
            except (aiohttp.ClientError, OSError, asyncio.TimeoutError, ConnectionError, RuntimeError):
                self._offline("off")
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print(f"homeassistant: {type(e).__name__}", flush=True)
                self._offline(type(e).__name__)
            await asyncio.sleep(wait)
            wait = min(wait * 2, 30)

    async def _session(self):
        url = ws_url(self.config.get("url"))
        if not url:
            raise ValueError("address")
        token = str(self.config.get("token") or "")
        if not token:
            raise AuthFailed()
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None, connect=5)) as session, \
                session.ws_connect(url, heartbeat=30, max_msg_size=0) as ws:
            first = await ws.receive_json(timeout=10)
            if first.get("type") != "auth_required":
                raise ConnectionError("not home assistant")
            await ws.send_json({"type": "auth", "access_token": token})
            answer = await ws.receive_json(timeout=10)
            if answer.get("type") != "auth_ok":
                raise AuthFailed()
            self.ws = ws
            reader = asyncio.create_task(self._read(ws))
            try:
                self.raw = {s["entity_id"]: s for s in await self.call("get_states") or [] if s.get("entity_id")}
                await self.call("subscribe_events", event_type="state_changed")
                await self._refresh(0)
                if self._event_name():
                    await self._try("subscribe_events", event_type=self._event_name())
                if self.config.get("persistent"):
                    await self._try("persistent_notification/subscribe")
                self.problem = "ready"
                self.stale = True
                self._flush()
                await reader
            finally:
                reader.cancel()
                self.ws = None
                for future in self.waiting.values():
                    if not future.done():
                        future.set_exception(ConnectionError("closed"))
                self.waiting.clear()
        raise ConnectionError("closed")

    async def _read(self, ws):
        async for msg in ws:
            if msg.type != aiohttp.WSMsgType.TEXT:
                continue
            data = json.loads(msg.data)
            for item in data if isinstance(data, list) else [data]:
                if item.get("type") == "event":
                    self._event(item.get("event") or {})
                elif item.get("type") == "result":
                    future = self.waiting.pop(item.get("id"), None)
                    if future and not future.done():
                        future.set_result(item)

    async def call(self, kind, timeout=10, **data):
        if self.ws is None:
            raise RuntimeError(self.t("homeassistant.isnt_connected"))
        self.next_id += 1
        rid = self.next_id
        future = asyncio.get_running_loop().create_future()
        self.waiting[rid] = future
        try:
            await self.ws.send_json({"id": rid, "type": kind, **data})
            reply = await asyncio.wait_for(future, timeout)
        except asyncio.TimeoutError:
            raise RuntimeError(self.t("homeassistant.took_too_long")) from None
        except (ConnectionError, aiohttp.ClientError):
            raise RuntimeError(self.t("homeassistant.isnt_connected")) from None
        finally:
            self.waiting.pop(rid, None)
        if not reply.get("success"):
            reason = self._scrub((reply.get("error") or {}).get("message"))
            raise RuntimeError(self.t("homeassistant.refused_reason", reason=reason) if reason else self.t("homeassistant.refused"))
        return reply.get("result")

    async def _try(self, kind, **data):
        try:
            return await self.call(kind, **data)
        except RuntimeError:
            return None

    def _scrub(self, text):
        text = str(text or "")
        for secret in (self.config.get("token"), self.config.get("alarm_code")):
            if secret:
                text = text.replace(str(secret), "…")
        return text

    def _event_name(self):
        return str(self.config.get("event") or "").strip()

    async def _refresh(self, older):
        if self.ws is None or (self.loaded and time.monotonic() - self.loaded < older):
            return
        self.loaded = time.monotonic()
        areas = await self._try("config/area_registry/list") or []
        devices = await self._try("config/device_registry/list") or []
        shown = await self._try("config/entity_registry/list_for_display") or {}
        catalogue = await self._try("get_services") or {}
        self.services = {domain: dict.fromkeys(catalogue.get(domain) or {}, True) for domain in ("notify", "tts")}
        self.areas = {a["area_id"]: str(a.get("name") or a["area_id"]) for a in areas if a.get("area_id")}
        device_area = {d.get("id"): d.get("area_id") for d in devices}
        self.registry = {e["ei"]: e for e in shown.get("entities") or [] if e.get("ei")}
        self.entity_area = {eid: e.get("ai") or device_area.get(e.get("di")) for eid, e in self.registry.items()}
        self.stale = True

    def _event(self, event):
        kind, data = event.get("event_type"), event.get("data") or {}
        if kind == "state_changed":
            self._change(data.get("entity_id") or "", data.get("new_state"))
        elif kind and kind == self._event_name():
            self._banner(data.get("title"), data.get("message"))
        elif event.get("type") == "added" and isinstance(event.get("notifications"), dict):
            for note in event["notifications"].values():
                self._banner(note.get("title"), note.get("message"))

    def _banner(self, title, message):
        title, message = str(title or "").strip()[:120], str(message or "").strip()[:400]
        if title or message:
            self.record("bell", title or message, message if title else "")

    def _change(self, entity_id, new):
        if not entity_id:
            return
        known = entity_id in self.raw
        if new is None:
            self.raw.pop(entity_id, None)
        else:
            self.raw[entity_id] = new
        if known == (new is None):
            self.stale = True
        if entity_id.startswith("todo.") and entity_id in self.watched and new is not None:
            self._spawn(self._load_todo(entity_id))
        if self.stale or entity_id in self.watched or entity_id.startswith("light."):
            self._later()

    def _spawn(self, job):
        task = asyncio.create_task(job)
        self.jobs.add(task)
        task.add_done_callback(self.jobs.discard)

    def _offline(self, problem):
        self.problem = problem
        self._flush()

    # State

    def _later(self):
        if self.timer is None:
            self.timer = asyncio.get_running_loop().call_later(max(0.0, GAP - (time.monotonic() - self.last)), self._flush)

    def _flush(self):
        if self.timer:
            self.timer.cancel()
        self.timer = None
        self.last = time.monotonic()
        ready = self.problem == "ready"
        deck = getattr(self.host, "deck", None)
        if ready and (self.stale or deck is not self.seen_deck):
            self._choose(deck or {})
        records = {eid: self._record(self.raw[eid]) for eid in sorted(self.watched) if eid in self.raw} if ready else {}

        def pick(key, skip=()):
            return nest({eid: r[key] for eid, r in records.items() if r.get(key) is not None and not eid.startswith(skip)})

        self.publish({
            "connected": ready, "status": self.problem if self.problem in ("ready", "connecting", "auth", "off", "address") else "error",
            "lights_on": sum(1 for eid, s in self.raw.items() if eid.startswith("light.") and s.get("state") == "on") if ready else None,
            "on": pick("on", "scene."), "state": pick("state", ("scene.", "button.", "input_button.")), "names": pick("name"),
            "brightness": nest({eid: r["level"] for eid, r in records.items() if eid.startswith("light.")}),
            "level": pick("level"), "current": pick("current"), "target": pick("target"),
        })
        # In a list so the editor's variable picker skips it: a path through a dotted entity id never resolves.
        self.publish([records], part="entities")
        self.publish({eid: self._media(self.raw[eid]) for eid in records if eid.startswith("media_player.")}, part="media")
        self.publish(self.rooms if ready else {}, part="rooms")
        self.publish(self.meters if ready else [], part="meters")
        self.publish({eid: self.todo[eid] for eid in records if eid in self.todo}, part="todo")

    def _choose(self, deck):
        self.seen_deck, self.stale = getattr(self.host, "deck", None), False
        text = json.dumps([deck.get("pages"), deck.get("automations"), deck.get("sequences")])
        chosen = {eid for eid in CANDIDATE.findall(text) if eid in self.raw}
        widgets = [w for page in deck.get("pages") or [] for w in page.get("widgets") or [] if str(w.get("type")).startswith("homeassistant.")]
        areas, metered = set(), False
        for w in widgets:
            kind = w["type"].split(".", 1)[1]
            if kind == "home":
                areas.update([r.get("value") if isinstance(r, dict) else r for r in w.get("rooms") or []] or self.areas)
            elif kind in CARDS and w.get("area"):
                areas.add(w["area"])
            elif kind in CARDS and kind != "room" and not w.get("entities"):
                areas.update(self.areas)
            metered = metered or (kind == "energy" and not w.get("entities"))
        self.rooms = {area: self._room(area) for area in sorted(a for a in areas if a in self.areas)}
        for room in self.rooms.values():
            chosen.update(room["things"], room["sensors"], room["alerts"], [e for e in (room["temp"], room["humidity"]) if e])
        self.meters = self._meters() if metered else []
        chosen.update(self.meters)
        chosen.update(eid for eid in self.asked if eid in self.raw)
        for entity_id in chosen - self.watched:
            if entity_id.startswith("todo."):
                self._spawn(self._load_todo(entity_id))
        self.watched = chosen

    def _in_area(self, area, domains):
        found = [eid for eid, where in self.entity_area.items() if where == area and eid in self.raw and eid.split(".", 1)[0] in domains
                 and not self.registry[eid].get("hb") and self.registry[eid].get("ec") is None]
        return sorted(found, key=lambda eid: (domains.index(eid.split(".", 1)[0]), self._name(eid)))

    def _room(self, area):
        sensors = self._in_area(area, ("sensor",))

        def first(cls):
            return next((eid for eid in sensors if (self.raw[eid].get("attributes") or {}).get("device_class") == cls), None)

        binary = [eid for eid in self._in_area(area, ("binary_sensor",)) if self._class(eid) in ALERT_CLASSES]
        return {"name": self.areas[area], "lights": self._in_area(area, ("light",)), "temp": first("temperature"),
                "humidity": first("humidity"), "things": self._in_area(area, ROOM_DEVICES)[:40],
                "sensors": (binary + [eid for eid in sensors if self._class(eid) in SENSOR_CLASSES])[:24],
                "alerts": [eid for eid in sensors if self._class(eid) == "battery"][:20]}

    def _meters(self):
        found = [eid for eid, s in self.raw.items() if eid.startswith("sensor.") and self._class(eid) == "power"
                 and str((s.get("attributes") or {}).get("unit_of_measurement")) in ("W", "kW") and not (self.registry.get(eid) or {}).get("hb")]
        return sorted(found, key=self._name)[:30]

    def _class(self, entity_id):
        return ((self.raw.get(entity_id) or {}).get("attributes") or {}).get("device_class")

    def _name(self, entity_id):
        return str(((self.raw.get(entity_id) or {}).get("attributes") or {}).get("friendly_name") or entity_id)

    def _icon(self, entity_id):
        s = self.raw.get(entity_id) or {}
        return icon_for(entity_id.split(".", 1)[0], (s.get("attributes") or {}).get("device_class"), s.get("state"))

    def _record(self, s):
        entity_id, state, a = s["entity_id"], s.get("state"), s.get("attributes") or {}
        domain = entity_id.split(".", 1)[0]
        shown = number(state, (self.registry.get(entity_id) or {}).get("dp", 2)) if domain in NUMERIC else None
        out = {"name": self._name(entity_id), "state": state if shown is None else shown, "on": is_on(entity_id, state),
               "icon": icon_for(domain, a.get("device_class"), state), "unit": a.get("unit_of_measurement"), "cls": a.get("device_class"),
               "level": level_of(domain, state, a), "area": self.entity_area.get(entity_id)}
        features = int(a.get("supported_features") or 0)
        if domain == "light":
            modes = set(a.get("supported_color_modes") or [])
            out.update(dim=bool(modes - {"onoff"}), color=bool(modes & {"rgb", "rgbw", "rgbww", "xy", "hs"}), white="color_temp" in modes,
                       kelvin=a.get("color_temp_kelvin"), min_k=a.get("min_color_temp_kelvin"), max_k=a.get("max_color_temp_kelvin"),
                       rgb=a.get("rgb_color"), effect=a.get("effect"), effects=(a.get("effect_list") or [])[:40])
        elif domain == "climate":
            out.update(current=number(a.get("current_temperature"), 1), target=number(a.get("temperature"), 1), min=a.get("min_temp"),
                       max=a.get("max_temp"), step=a.get("target_temp_step") or 0.5, modes=a.get("hvac_modes") or [], doing=a.get("hvac_action"),
                       low=number(a.get("target_temp_low"), 1), high=number(a.get("target_temp_high"), 1),
                       preset=a.get("preset_mode"), presets=a.get("preset_modes") or [])
        elif domain == "humidifier":
            out.update(current=number(a.get("current_humidity"), 0), target=number(a.get("humidity"), 0))
        elif domain == "fan":
            out.update(turning=a.get("oscillating"), preset=a.get("preset_mode"), presets=a.get("preset_modes") or [])
        elif domain == "media_player":
            out.update(muted=bool(a.get("is_volume_muted")), source=a.get("source"), sources=(a.get("source_list") or [])[:40],
                       title=a.get("media_title"), artist=a.get("media_artist"), skip=bool(features & 48) if features else None,
                       steps=bool(features & 1024) if features else None, mute=bool(features & 8) if features else None)
        elif domain in ("cover", "valve"):
            out.update(stop=bool(features & 8) if features else None)
        elif domain == "alarm_control_panel":
            out.update(arms=[m for bit, m in ((1, "arm_home"), (2, "arm_away"), (4, "arm_night"), (32, "arm_vacation")) if features & bit] or None)
        elif domain == "vacuum":
            out.update(battery=number(a.get("battery_level"), 0))
        elif domain in ("input_select", "select"):
            out.update(options=(a.get("options") or [])[:60])
        elif domain in ("input_number", "number"):
            out.update(min=a.get("min"), max=a.get("max"), step=a.get("step") or 1)
        elif domain == "timer":
            out.update(ends=stamp(a.get("finishes_at")), left=a.get("remaining"))
        return {k: v for k, v in out.items() if v is not None}

    @staticmethod
    def _media(s):
        a = s.get("attributes") or {}
        return {"title": str(a.get("media_title") or ""), "artist": str(a.get("media_artist") or ""), "album": str(a.get("media_album_name") or ""),
                "playing": s.get("state") == "playing", "pos": a.get("media_position") or 0, "dur": a.get("media_duration") or 0,
                "at": stamp(a.get("media_position_updated_at")), "volume": a.get("volume_level"), "muted": bool(a.get("is_volume_muted")),
                "source": str(a.get("source") or ""), "art": bool(a.get("entity_picture"))}

    async def _load_todo(self, entity_id):
        self.todo_at[entity_id] = time.monotonic()
        try:
            answer = await self._service("todo", "get_items", entity_id, response=True, status=["needs_action", "completed"])
        except RuntimeError:
            return
        items = ((answer or {}).get(entity_id) or {}).get("items") or []
        self.todo[entity_id] = [{"uid": str(i.get("uid") or i.get("summary")), "summary": str(i.get("summary") or ""),
                                 "done": i.get("status") == "completed"} for i in items[:60]]
        self._later()

    # Calls

    async def _service(self, domain, service, entity_id=None, response=False, timeout=10, **data):
        result = await self.call("call_service", timeout=timeout, domain=domain, service=service,
                                 **({"target": {"entity_id": entity_id}} if entity_id else {}),
                                 **({"service_data": data} if data else {}), **({"return_response": True} if response else {}))
        return (result or {}).get("response") if response else None

    def _need(self, entity_id, domains=(), pick="homeassistant.pick_a_device"):
        if not entity_id or "." not in str(entity_id):
            raise ValueError(self.t(pick))
        if self.ws is None:
            raise RuntimeError(self.t("homeassistant.isnt_connected"))
        s = self.raw.get(entity_id)
        domain = entity_id.split(".", 1)[0]
        if s is None:
            raise ValueError(self.t("homeassistant.unknown_entity", entity=entity_id))
        if domains and domain not in domains:
            raise self._cant(entity_id)
        return domain, s.get("state"), s.get("attributes") or {}

    def _cant(self, entity_id):
        return ValueError(self.t("homeassistant.cant_do_that", name=self._name(entity_id)))

    def _code(self, domain):
        return {"code": str(self.config["alarm_code"])} if domain == "alarm_control_panel" and self.config.get("alarm_code") else {}

    def _json(self, data):
        try:
            extra = json.loads(data) if str(data or "").strip() else {}
        except ValueError:
            extra = None
        if not isinstance(extra, dict):
            raise ValueError(self.t("homeassistant.service_data_isnt_json"))
        return extra

    def _engines(self):
        return sorted(eid for eid in self.raw if eid.startswith("tts.")) + \
            sorted(f"tts.{name}" for name in self.services.get("tts") or {} if name == "say" or name.endswith("_say"))

    async def _set_level(self, entity_id, value):
        domain, state, a = self._need(entity_id, LEVELS)
        ratio = max(0.0, min(1.0, float(value)))
        pct = round(ratio * 100)
        if domain in ("light", "fan") and not pct:
            await self._service(domain, "turn_off", entity_id)
        elif domain == "light":
            await self._service("light", "turn_on", entity_id, brightness_pct=pct)
        elif domain == "fan":
            await self._service("fan", "set_percentage", entity_id, percentage=pct)
        elif domain in ("cover", "valve"):
            if a.get("current_position") is None:
                raise self._cant(entity_id)
            await self._service(domain, f"set_{domain}_position", entity_id, position=pct)
        elif domain == "media_player":
            await self._service("media_player", "volume_set", entity_id, volume_level=round(ratio, 2))
        else:
            try:
                low, high, _ = span_of(domain, state, a)
            except (KeyError, TypeError, ValueError):
                raise self._cant(entity_id) from None
            step = float(a.get("target_temp_step") or 0.5) if domain == "climate" else float(a.get("step") or 1)
            target = number(low + round(ratio * (high - low) / step) * step, 3)
            if domain == "climate":
                await self._service("climate", "set_temperature", entity_id, temperature=target)
            elif domain == "humidifier":
                await self._service("humidifier", "set_humidity", entity_id, humidity=round(target))
            else:
                await self._service(domain, "set_value", entity_id, value=target)

    # Actions

    @action("light", "homeassistant.light_action", icon="lightbulb", active="homeassistant_entities.0.{light}.on", fields=[
        field("light", "homeassistant.light", kind="remote", url="/p/homeassistant/light"),
        field("mode", "homeassistant.what_to_do", kind="select", default="toggle", choices=MODES),
    ])
    async def light(self, light="", mode="toggle"):
        self._need(light, ("light",), "homeassistant.pick_a_light")
        await self._service("light", {"on": "turn_on", "off": "turn_off"}.get(mode, "toggle"), light)

    @control("brightness", "homeassistant.brightness_of_a_light", icon="lightbulb", value="homeassistant_entities.0.{light}.level",
             tap="homeassistant.light", fields=[field("light", "homeassistant.light", kind="remote", url="/p/homeassistant/light")])
    async def brightness(self, value=0, light=""):
        self._need(light, ("light",), "homeassistant.pick_a_light")
        await self._set_level(light, value)

    @control("level", "homeassistant.level_of_a_device", icon="sliders", value="homeassistant_entities.0.{entity}.level",
             muted="homeassistant_entities.0.{entity}.muted", tap="homeassistant.level_tap",
             fields=[entities_field("entity", "homeassistant.device", LEVELS, help="homeassistant.level_help")])
    async def level(self, value=0, entity=""):
        await self._set_level(entity, value)

    @action("level_tap", "homeassistant.level_of_a_device", hidden=True, fields=[field("entity", "homeassistant.device")])
    async def level_tap(self, entity=""):
        if str(entity).startswith("media_player."):
            await self.command(entity, "mute")
        else:
            await self.entity(entity)

    @action("set_level", "homeassistant.set_a_level", icon="sliders", fields=[
        entities_field("entity", "homeassistant.device", LEVELS, help="homeassistant.level_help"),
        field("percent", "homeassistant.level", kind="range", default=50, min=0, max=100, step=5, plus="homeassistant.percent"),
    ])
    async def set_level(self, entity="", percent=50):
        await self._set_level(entity, float(percent) / 100)

    @action("color", "homeassistant.light_color", icon="lightbulb", fields=[
        field("light", "homeassistant.light", kind="remote", url="/p/homeassistant/light"),
        field("kind", "homeassistant.color_or_white", kind="select", default="color",
              choices=[["color", "homeassistant.a_color"], ["white", "homeassistant.white"]]),
        field("color", "homeassistant.color", kind="bgcolor", default="#ff8a3d"),
        field("kelvin", "homeassistant.white_temperature", kind="range", default=4000, min=2000, max=6500, step=100,
              plus="homeassistant.kelvin"),
        field("level", "homeassistant.brightness", kind="range", default=0, min=0, max=100, step=5,
              zero="homeassistant.unchanged", plus="homeassistant.percent"),
    ])
    async def color(self, light="", kind="color", color="#ff8a3d", kelvin=4000, level=0):
        _, _, attrs = self._need(light, ("light",), "homeassistant.pick_a_light")
        modes = set(attrs.get("supported_color_modes") or [])
        data = {"brightness_pct": int(level)} if level else {}
        if kind == "white":
            if modes and not modes & {"color_temp", "rgbww", "rgbw", "xy", "hs", "rgb"}:
                raise ValueError(self.t("homeassistant.this_light_has_one_white"))
            data["color_temp_kelvin"] = int(kelvin)
        else:
            value = rgb(color)
            if value is None:
                raise ValueError(self.t("homeassistant.pick_a_color"))
            if modes and not modes & {"rgb", "rgbw", "rgbww", "xy", "hs"}:
                raise ValueError(self.t("homeassistant.this_light_has_no_color"))
            data["rgb_color"] = value
        await self._service("light", "turn_on", light, **data)

    @action("scene", "homeassistant.scene_action", icon="star", fields=[
        field("scene", "homeassistant.scene", kind="remote", url="/p/homeassistant/scene"),
    ])
    async def scene(self, scene=""):
        self._need(scene, ("scene",), "homeassistant.pick_a_scene")
        await self._service("scene", "turn_on", scene)

    @action("script", "homeassistant.script_action", icon="play", active="homeassistant_entities.0.{script}.on", fields=[
        field("script", "homeassistant.script", kind="remote", url="/p/homeassistant/script"),
    ])
    async def script(self, script=""):
        self._need(script, ("script",), "homeassistant.pick_a_script")
        await self._service("script", "turn_on", script)

    @action("entity", "homeassistant.any_device", icon="home", active="homeassistant_entities.0.{entity}.on", fields=[
        field("entity", "homeassistant.device", kind="remote", url="/p/homeassistant/entities", help="homeassistant.sensitive_hint"),
        field("mode", "homeassistant.what_to_do", kind="select", default="toggle", choices=MODES),
    ])
    async def entity(self, entity="", mode="toggle"):
        domain, state, _ = self._need(entity)
        on = mode == "on" or (mode == "toggle" and not is_on(entity, state))
        if domain == "lock":
            service = "lock" if on else "unlock"
        elif domain in ("cover", "valve"):
            service = f"open_{domain}" if on else f"close_{domain}"
        elif domain == "alarm_control_panel":
            service = "alarm_arm_away" if on else "alarm_disarm"
        elif domain in ("button", "input_button"):
            service = "press"
        elif domain in ("scene", "script"):
            service = "turn_on"
        elif domain == "vacuum":
            service = "start" if on else "return_to_base"
        elif domain == "timer":
            service = "start" if on else "cancel"
        elif domain in SWITCHED:
            domain, service = "homeassistant", "turn_on" if on else "turn_off"
        else:
            raise self._cant(entity)
        await self._service(domain, service, entity, **self._code(domain))

    @action("command", "homeassistant.device_command", icon="bolt", fields=[
        entities_field("entity", "homeassistant.device", tuple(COMMANDS), help="homeassistant.sensitive_hint"),
        field("command", "homeassistant.command", kind="remote", url="/p/homeassistant/commands?entity={entity}"),
    ])
    async def command(self, entity="", command=""):
        domain, _, attrs = self._need(entity)
        service = COMMANDS.get(domain, {}).get(command)
        if not service:
            raise self._cant(entity) if command else ValueError(self.t("homeassistant.pick_a_command"))
        data = {"is_volume_muted": not attrs.get("is_volume_muted")} if command == "mute" else self._code(domain)
        await self._service(domain, service, entity, **data)

    @action("seek", "homeassistant.go_to_a_position", hidden=True, fields=[
        entities_field("entity", "homeassistant.speaker", ("media_player",)),
        field("pos", "homeassistant.go_to_a_position", kind="number", default=0),
    ])
    async def seek(self, entity="", pos=0):
        self._need(entity, ("media_player",), "homeassistant.pick_a_speaker")
        await self._service("media_player", "media_seek", entity, seek_position=round(max(float(pos), 0), 1))

    @action("option", "homeassistant.pick_an_option", icon="list", fields=[
        entities_field("entity", "homeassistant.device", tuple(OPTIONS)),
        field("option", "homeassistant.option", kind="remote", url="/p/homeassistant/options?entity={entity}"),
    ])
    async def option(self, entity="", option=""):
        domain, _, attrs = self._need(entity, tuple(OPTIONS))
        kind, _, value = str(option).partition(":")
        match = next((k for k in OPTIONS[domain] if k[0] == kind), None)
        if match is None:
            value = str(option)
            match = next((k for k in OPTIONS[domain] if value in (attrs.get(k[1]) or [])), OPTIONS[domain][0])
        if value not in (attrs.get(match[1]) or []):
            raise ValueError(self.t("homeassistant.no_such_option", name=self._name(entity), option=value or "?"))
        await self._service(domain, match[2], entity, **{match[3]: value})

    @action("temperature", "homeassistant.set_a_temperature", icon="thermometer", fields=[
        entities_field("entity", "homeassistant.thermostat", ("climate",)),
        field("kind", "homeassistant.how", kind="select", default="set",
              choices=[["set", "homeassistant.set_to"], ["step", "homeassistant.change_by"]]),
        field("value", "homeassistant.degrees", kind="number", default=21, help="homeassistant.degrees_help"),
    ])
    async def temperature(self, entity="", kind="set", value=21):
        _, _, attrs = self._need(entity, ("climate",), "homeassistant.pick_a_thermostat")
        wanted = number(value, 1)
        now = number(attrs.get("temperature"), 1)
        if wanted is None or (kind == "step" and now is None):
            raise self._cant(entity) if wanted is not None else ValueError(self.t("homeassistant.write_a_temperature"))
        wanted = wanted + now if kind == "step" else wanted
        low, high = number(attrs.get("min_temp")), number(attrs.get("max_temp"))
        wanted = max(wanted, low) if low is not None else wanted
        wanted = min(wanted, high) if high is not None else wanted
        await self._service("climate", "set_temperature", entity, temperature=number(wanted, 1))

    @action("area", "homeassistant.turn_an_area_on_or_off", icon="sofa", fields=[
        field("area", "homeassistant.area", kind="remote", url="/p/homeassistant/areas"),
        field("what", "homeassistant.which_devices", kind="select", default="lights",
              choices=[["lights", "homeassistant.the_lights"], ["all", "homeassistant.lights_switches_and_fans"]]),
        field("mode", "homeassistant.what_to_do", kind="select", default="toggle", choices=MODES),
    ])
    async def area(self, area="", what="lights", mode="toggle"):
        if not area:
            raise ValueError(self.t("homeassistant.pick_an_area"))
        if self.ws is None:
            raise RuntimeError(self.t("homeassistant.isnt_connected"))
        found = self._in_area(area, ("light",) if what == "lights" else ("light", "switch", "fan"))
        if not found:
            raise ValueError(self.t("homeassistant.nothing_to_switch_there"))
        on = mode == "on" or (mode == "toggle" and not any(is_on(eid, self.raw[eid].get("state")) for eid in found))
        await self._service("light" if what == "lights" else "homeassistant", "turn_on" if on else "turn_off", found)

    @action("oscillate", "homeassistant.oscillate", hidden=True, fields=[
        field("entity", "homeassistant.device"), field("on", "homeassistant.oscillate", kind="bool", default=True),
    ])
    async def oscillate(self, entity="", on=True):
        self._need(entity, ("fan",))
        await self._service("fan", "oscillate", entity, oscillating=bool(on))

    @action("area_lights", "homeassistant.area_lights", hidden=True, fields=[
        field("area", "homeassistant.area"), field("percent", "homeassistant.level", kind="number"), field("color", "homeassistant.color"),
    ])
    async def area_lights(self, area="", percent=None, color=""):
        """The room card's slider and swatches: brightness, or a color for the lights that take one."""
        if not area:
            raise ValueError(self.t("homeassistant.pick_an_area"))
        if self.ws is None:
            raise RuntimeError(self.t("homeassistant.isnt_connected"))
        lights = self._in_area(area, ("light",))
        if percent is not None:
            data = {"brightness_pct": max(0, min(100, round(float(percent))))}
        elif (value := rgb(color)) is not None:
            lights = [eid for eid in lights if set((self.raw[eid].get("attributes") or {}).get("supported_color_modes") or [])
                      & {"rgb", "rgbw", "rgbww", "xy", "hs"}]
            data = {"rgb_color": value}
        else:
            raise ValueError(self.t("homeassistant.pick_a_color"))
        if not lights:
            raise ValueError(self.t("homeassistant.nothing_to_switch_there"))
        await self._service("light", "turn_on", lights, **data)

    @action("notify", "homeassistant.send_a_notification", icon="send", fields=[
        field("target", "homeassistant.send_to", kind="remote", url="/p/homeassistant/notifiers", help="homeassistant.send_to_help"),
        field("title", "homeassistant.title"),
        field("message", "homeassistant.message", kind="textarea"),
    ])
    async def send_notification(self, target="", title="", message=""):
        domain, _, name = str(target).partition(".")
        if domain != "notify" or not name:
            raise ValueError(self.t("homeassistant.pick_who_gets_it"))
        if not str(message).strip():
            raise ValueError(self.t("homeassistant.write_a_message"))
        data = {"message": str(message), **({"title": str(title)} if str(title).strip() else {})}
        if self.ws is not None and name not in (self.services.get("notify") or {}) and target in self.raw:
            await self._service("notify", "send_message", target, **data)
        else:
            await self._service("notify", name, **data)

    @action("speak", "homeassistant.say_a_text", icon="megaphone", fields=[
        entities_field("player", "homeassistant.speaker", ("media_player",)),
        field("message", "homeassistant.text", kind="textarea"),
        field("engine", "homeassistant.voice", kind="remote", url="/p/homeassistant/voices", help="homeassistant.voice_help", advanced=True),
    ])
    async def speak(self, player="", message="", engine=""):
        self._need(player, ("media_player",), "homeassistant.pick_a_speaker")
        if not str(message).strip():
            raise ValueError(self.t("homeassistant.write_a_message"))
        engines = self._engines()
        engine = engine or (engines[0] if engines else "")
        if engine not in engines:
            raise ValueError(self.t("homeassistant.no_voice"))
        if engine in self.raw:
            await self._service("tts", "speak", engine, media_player_entity_id=player, message=str(message))
        else:
            await self._service("tts", engine.split(".", 1)[1], entity_id=player, message=str(message))

    @action("assist", "homeassistant.ask_assist", icon="chat", fields=[
        field("text", "homeassistant.sentence", help="homeassistant.sentence_help"),
    ])
    async def assist(self, text=""):
        text = str(text).strip()
        if not text:
            raise ValueError(self.t("homeassistant.write_a_sentence"))
        answer = await self._service("conversation", "process", response=True, timeout=30, text=text)
        try:
            said = str(answer["response"]["speech"]["plain"]["speech"]).strip()
        except (KeyError, TypeError):
            said = ""
        self.record("chat", text, said or self.t("homeassistant.no_answer"))

    @action("event", "homeassistant.fire_an_event", icon="broadcast", fields=[
        field("event", "homeassistant.event_name", help="homeassistant.event_name_help"),
        field("data", "homeassistant.event_data", kind="textarea", help="homeassistant.event_data_help", advanced=True),
    ])
    async def event(self, event="", data=""):
        name = str(event).strip()
        if not name:
            raise ValueError(self.t("homeassistant.write_an_event_name"))
        extra = self._json(data)
        await self.call("fire_event", event_type=name, **({"event_data": extra} if extra else {}))

    @action("todo_add", "homeassistant.add_to_a_list", icon="list", fields=[
        entities_field("entity", "homeassistant.list", ("todo",)),
        field("item", "homeassistant.item"),
    ])
    async def todo_add(self, entity="", item=""):
        self._need(entity, ("todo",), "homeassistant.pick_a_list")
        if not str(item).strip():
            raise ValueError(self.t("homeassistant.write_an_item"))
        await self._service("todo", "add_item", entity, item=str(item).strip())
        await self._load_todo(entity)

    @action("todo_check", "homeassistant.to_do_list", hidden=True, fields=[
        field("entity", "homeassistant.list"), field("uid", "homeassistant.item"), field("done", "homeassistant.show_ticked_items", kind="bool"),
    ])
    async def todo_check(self, entity="", uid="", done=True):
        self._need(entity, ("todo",), "homeassistant.pick_a_list")
        await self._service("todo", "update_item", entity, item=str(uid), status="completed" if done else "needs_action")
        await self._load_todo(entity)

    @action("service", "homeassistant.call_a_service", icon="bolt", fields=[
        field("service", "homeassistant.service", help="homeassistant.service_help"),
        field("entity", "homeassistant.device", kind="remote", url="/p/homeassistant/entities?all=1", help="homeassistant.sensitive_hint"),
        field("data", "homeassistant.service_data", kind="textarea", help="homeassistant.service_data_help", advanced=True),
        entities_field("entities", "homeassistant.more_devices", multi=True, advanced=True),
        field("area", "homeassistant.area", kind="remote", url="/p/homeassistant/areas", advanced=True),
    ])
    async def service(self, service="", entity="", data="", entities=(), area=""):
        domain, _, name = str(service).strip().partition(".")
        if not domain or not name:
            raise ValueError(self.t("homeassistant.write_the_service_as"))
        extra = self._json(data)
        ids = ([entity] if entity else []) + [e.get("value") if isinstance(e, dict) else e for e in entities or []]
        target = {**({"entity_id": ids[0] if len(ids) == 1 else ids} if ids else {}), **({"area_id": area} if area else {})}
        await self.call("call_service", domain=domain, service=name, **({"target": target} if target else {}),
                        **({"service_data": extra} if extra else {}))

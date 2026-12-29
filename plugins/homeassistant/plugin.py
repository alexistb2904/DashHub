import asyncio
import io
import json
import re
import time
from datetime import datetime, timedelta, timezone
from functools import partial
from urllib.parse import urlsplit

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.dashboard import tiles
from dashhub.api import Plugin, action, button, control, field, player, preset, read_capped, slider

MODES = [["toggle", "homeassistant.toggle"], ["on", "homeassistant.turn_on"], ["off", "homeassistant.turn_off"]]
DEVICES = ("light", "switch", "fan", "input_boolean", "scene", "script", "automation", "lock", "cover", "valve", "alarm_control_panel",
           "button", "input_button", "media_player", "climate", "vacuum", "siren", "humidifier", "timer", "counter", "update",
           "input_select", "select", "input_number", "number", "lawn_mower", "water_heater", "remote")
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
          "vacuum": {"cleaning", "returning"}, "lawn_mower": {"mowing", "returning"}, "climate": {"heat", "cool", "heat_cool", "auto", "dry", "fan_only"},
          "person": {"home"}, "device_tracker": {"home"}, "timer": {"active"}}
ICONS = {"light": "lightbulb", "switch": "plug", "input_boolean": "power", "fan": "windy", "scene": "star", "script": "play", "automation": "bolt",
         "lock": "lock", "cover": "window", "valve": "water", "alarm_control_panel": "shield", "button": "power", "input_button": "power",
         "media_player": "speaker", "climate": "thermometer", "vacuum": "bot", "siren": "siren", "humidifier": "drop", "binary_sensor": "eye",
         "sensor": "chart", "camera": "video", "person": "user", "device_tracker": "map-pin", "zone": "map-pin", "todo": "list", "timer": "timer",
         "counter": "plus", "input_number": "sliders", "number": "sliders", "input_select": "list", "select": "list", "input_text": "type",
         "text": "type", "input_datetime": "clock", "sun": "sun", "weather": "cloud-sun", "update": "download", "notify": "send",
         "tts": "megaphone", "remote": "tv", "water_heater": "water", "lawn_mower": "leaf", "calendar": "clock", "event": "bell", "image": "image"}
CLASS_ICONS = {"temperature": "thermometer", "humidity": "drop", "moisture": "water", "battery": "battery", "power": "bolt", "energy": "bolt",
               "current": "bolt", "voltage": "bolt", "illuminance": "sun", "light": "sun", "pressure": "speed", "carbon_dioxide": "leaf",
               "pm25": "leaf", "pm10": "leaf", "aqi": "leaf", "volatile_organic_compounds": "leaf", "wind_speed": "windy", "timestamp": "clock",
               "duration": "clock", "monetary": "coin", "signal_strength": "wifi", "connectivity": "wifi", "gas": "fire", "water": "water",
               "door": "door", "opening": "door", "gate": "door", "window": "window", "garage": "garage", "garage_door": "garage",
               "motion": "walk", "occupancy": "walk", "presence": "walk", "smoke": "fire", "heat": "fire", "carbon_monoxide": "alert",
               "problem": "alert", "safety": "alert", "tamper": "alert", "lock": "lock", "plug": "plug", "outlet": "plug", "sound": "volume",
               "vibration": "pulse", "tv": "tv"}
WEATHER_ICONS = {"clear-night": "moon", "cloudy": "cloud", "exceptional": "alert", "fog": "fog", "hail": "snow", "lightning": "bolt", "lightning-rainy": "bolt",
                 "partlycloudy": "cloud-sun", "pouring": "rain", "rainy": "rain", "snowy": "snow", "snowy-rainy": "snow", "sunny": "sun", "windy": "windy",
                 "windy-variant": "windy"}
COMMANDS = {
    "cover": {"open": "open_cover", "close": "close_cover", "stop": "stop_cover", "tilt_open": "open_cover_tilt", "tilt_close": "close_cover_tilt"},
    "valve": {"open": "open_valve", "close": "close_valve", "stop": "stop_valve"},
    "lock": {"lock": "lock", "unlock": "unlock", "open": "open"},
    "vacuum": {"start": "start", "pause": "pause", "stop": "stop", "dock": "return_to_base", "locate": "locate"},
    "lawn_mower": {"start": "start_mowing", "pause": "pause", "dock": "dock"},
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
    "tilt_open": "homeassistant.tilt_open", "tilt_close": "homeassistant.tilt_close",
}
SELECT = [("option", "options", "select_option", "option")]
OPTIONS = {
    "input_select": SELECT, "select": SELECT,
    "climate": [("mode", "hvac_modes", "set_hvac_mode", "hvac_mode"), ("preset", "preset_modes", "set_preset_mode", "preset_mode"),
                ("fan", "fan_modes", "set_fan_mode", "fan_mode"), ("swing", "swing_modes", "set_swing_mode", "swing_mode")],
    "water_heater": [("mode", "operation_list", "set_operation_mode", "operation_mode")],
    "humidifier": [("mode", "available_modes", "set_mode", "mode")],
    "fan": [("preset", "preset_modes", "set_preset_mode", "preset_mode")],
    "vacuum": [("speed", "fan_speed_list", "set_fan_speed", "fan_speed")],
    "media_player": [("source", "source_list", "select_source", "source"), ("sound", "sound_mode_list", "select_sound_mode", "sound_mode")],
    "light": [("effect", "effect_list", "turn_on", "effect")],
}
OPTION_LABELS = {"option": "homeassistant.option", "mode": "homeassistant.mode", "preset": "homeassistant.preset", "fan": "homeassistant.fan_mode",
                 "swing": "homeassistant.swing", "speed": "homeassistant.suction", "source": "homeassistant.source", "sound": "homeassistant.sound_mode",
                 "effect": "homeassistant.effect"}
OPTION_LISTS = {"mode": "modes", "preset": "presets", "fan": "fans", "swing": "swings", "speed": "speeds", "source": "sources", "sound": "sounds",
                "effect": "effects", "option": "options"}
# What moves. The rest of a record (name, lists, limits) goes in a part of its own, sent again only when it changes.
LIVE = {"state", "on", "level", "kelvin", "current", "target", "doing", "low", "high", "turning", "muted", "title", "artist", "battery", "ends", "left",
        "starts", "busy", *(k for k in OPTION_LISTS if k != "option")}
READINGS = ("sensor.", "binary_sensor.")
REGISTRIES = ("area_registry_updated", "floor_registry_updated", "device_registry_updated", "entity_registry_updated")
SERVICE_TYPE = "_home-assistant._tcp.local."
PAGES = re.compile(r"/(lovelace|config|profile|energy|history|logbook|map|todo|calendar|media-browser|developer-tools|home|auth)(/.*)?$|/_my_redirect/.*$")
HEX = re.compile(r"#?([0-9a-f]{3}|[0-9a-f]{6})", re.I)
CANDIDATE = re.compile(r"(?=(?<![a-z0-9_])([a-z_]+\.[a-z0-9_]+))")
GAP = 0.5
SLOW_GAP = 2
IMAGE_LIMIT = 15_000_000
SAFE_HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox"}
LIVE_LOOK = 10
LIVE_RETRY = 5


ALERT_KINDS = {"moisture": "leak", "smoke": "smoke", "gas": "smoke", "carbon_monoxide": "smoke", "door": "open", "window": "open", "opening": "open",
               "garage_door": "open", "motion": "motion", "occupancy": "motion", "presence": "motion"}
TOGGLES = ("light", "switch", "fan", "input_boolean", "siren", "humidifier", "cover", "valve", "vacuum", "lawn_mower", "timer")
RUNS = ("script", "scene", "button", "input_button")
PASSIVE = ("sensor", "binary_sensor", "person", "device_tracker", "zone", "sun", "weather", "todo", "event", "input_text", "text",
           "input_datetime", "calendar", "camera", "image")
SHOWN = ("sensor", "input_select", "select", "input_text", "text")
STEPS = {"cover": [("open", "chevron-up"), ("stop", "stop"), ("close", "chevron-down")], "valve": [("open", "chevron-up"), ("stop", "stop"), ("close", "chevron-down")],
         "media_player": [("previous", "prev"), ("play_pause", "play"), ("next", "next")], "vacuum": [("start", "play"), ("pause", "pause"), ("dock", "home")],
         "lawn_mower": [("start", "play"), ("pause", "pause"), ("dock", "home")],
         "counter": [("decrement", "minus"), ("increment", "plus"), ("reset", "refresh")], "timer": [("start", "play"), ("pause", "pause"), ("cancel", "x")],
         "lock": [("lock", "lock")], "automation": [("trigger", "play")]}
ARMS = {"arm_home": "home", "arm_away": "shield", "arm_night": "moon", "arm_vacation": "plane"}
DECK_ICONS = {"player": "speaker", "entity": "home", "thermostat": "thermometer", "room": "sofa", "home": "home", "lights": "lightbulb", "covers": "window",
              "sensors": "chart", "scenes": "star", "remote": "tv", "alarm": "shield", "energy": "bolt", "todo": "list", "activity": "bell", "graph": "chart"}


HOME_ACTIONS = ["homeassistant.entity", "homeassistant.set_level", "homeassistant.color", "homeassistant.temperature", "homeassistant.option", "homeassistant.oscillate", "homeassistant.command", "homeassistant.area", "homeassistant.area_lights"]


class Trouble(Exception):
    pass


def address(url):
    text = str(url or "").strip()
    if text and "://" not in text:
        host = text.partition("/")[0]
        text = "http://" + (text if re.search(r":\d+$", host) else text.replace(host, f"{host}:8123", 1))
    parts = urlsplit(text)
    try:
        ok = parts.scheme in ("http", "https", "ws", "wss") and parts.hostname and (parts.port or True)
    except ValueError:
        ok = False
    return (parts, PAGES.sub("", parts.path).rstrip("/")) if ok else (None, "")


def ws_url(url):
    parts, path = address(url)
    return f"{'wss' if parts.scheme in ('https', 'wss') else 'ws'}://{parts.netloc}{path}/api/websocket" if parts else ""


def http_url(url):
    return ws_url(url).replace("ws", "http", 1).removesuffix("/api/websocket")


async def speaks_tls(url):
    import ssl

    parts = urlsplit(url)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
    try:
        async with asyncio.timeout(3):
            _, writer = await asyncio.open_connection(parts.hostname, parts.port or 80, ssl=context)
        writer.close()
        return True
    except (OSError, asyncio.TimeoutError, ValueError):
        return False


async def discover(seconds=2):
    from zeroconf import IPVersion
    from zeroconf.asyncio import AsyncServiceBrowser, AsyncServiceInfo, AsyncZeroconf

    names, found = set(), {}
    try:
        async with AsyncZeroconf(ip_version=IPVersion.V4Only) as zc:
            browser = AsyncServiceBrowser(zc.zeroconf, SERVICE_TYPE, handlers=[lambda zeroconf, service_type, name, state_change: names.add(name)])
            try:
                await asyncio.sleep(seconds)
            finally:
                await browser.async_cancel()
            for name in sorted(names)[:10]:
                info = AsyncServiceInfo(SERVICE_TYPE, name)
                if await info.async_request(zc.zeroconf, 1000):
                    found.update(announced(info.decoded_properties, info.parsed_addresses(IPVersion.V4Only), info.port, name))
    except OSError:
        pass
    return found


def announced(properties, addresses, port, name):
    # Its own address first, then the IP one for a network where the .local name doesn't resolve.
    home = str(properties.get("location_name") or name.partition(".")[0])[:60]
    inside = str(properties.get("internal_url") or "").rstrip("/")
    urls = [inside] if ws_url(inside) and "://" in inside else []
    if addresses and not inside.startswith("https"):
        urls.append(f"http://{addresses[0]}:{port}")
    return {url: f"{home} ({url})" for url in urls}


def smaller(body, edge):
    from PIL import Image

    with Image.open(io.BytesIO(body), formats=("JPEG", "PNG", "WEBP", "GIF")) as image:
        if image.width * image.height > 40_000_000:
            raise ValueError("too large")
        image.draft("RGB", (edge, edge))
        image.thumbnail((edge, edge))
        out = io.BytesIO()
        image.convert("RGB").save(out, "JPEG", quality=82)
    return out.getvalue()


def thinned(points, most=96):
    if len(points) <= most:
        return points
    first, last, slices = points[0][0], points[-1][0], {}
    for at, value in points:
        slices.setdefault(min(most - 1, int((at - first) / max(1, last - first) * most)), []).append((at, value))
    return [[sum(p[0] for p in part) / len(part), sum(p[1] for p in part) / len(part)] for part in slices.values()]


# Reads the published state and not the extension's own: a Stream Deck may show a home that another machine is connected to.
class Records:
    def __init__(self, state):
        self.info, self.live = (state.get("homeassistant_info") or {}), (state.get("homeassistant_entities") or [{}])[0] or {}
        self.values = {**(state.get("homeassistant_values") or {}), **(state.get("homeassistant_fresh") or {})}

    def get(self, entity_id, default=None):
        if entity_id in self.live:
            return {**self.info.get(entity_id, {}), **self.live[entity_id]}
        if entity_id in self.values:
            value = self.values[entity_id]
            return {**self.info.get(entity_id, {}), "state": value, "on": value == "on"}
        return default

    def __contains__(self, entity_id):
        return entity_id in self.live or entity_id in self.values

    def __getitem__(self, entity_id):
        return self.get(entity_id)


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
    if domain == "water_heater":
        return state not in ("off", "unavailable", "unknown")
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
    if domain == "weather" and state in WEATHER_ICONS:
        return WEATHER_ICONS[state]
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


def alert_of(entity_id, e):
    domain, state = entity_id.split(".", 1)[0], e.get("state")
    if state == "unavailable":
        return None if domain in ("sensor", "binary_sensor") else "offline"
    if e.get("cls") == "battery":
        low = e.get("on") if domain == "binary_sensor" else isinstance(state, (int, float)) and state <= 15
        return "battery" if low else None
    if domain == "binary_sensor" and e.get("on"):
        return ALERT_KINDS.get(e.get("cls"))
    return "unlocked" if domain == "lock" and state in ("unlocked", "open") else None


def tilting(a):
    return "current_tilt_position" in a or bool(int(a.get("supported_features") or 0) & 48)


def degrees(n):
    return "…" if n is None else f"{keyart.fmt(round(n, 1))}°"


def watts(n):
    return f"{round(n)} W" if abs(n) < 1000 else f"{keyart.fmt(n / 1000)} kW"


def picked(value):
    return value.get("value") if isinstance(value, dict) else value


def entities_field(key, label, domains=None, **extra):
    query = "all=1" if domains is None else "d=" + ",".join(domains)
    return field(key, label, kind="remote", url=f"/p/homeassistant/entities?{query}", **extra)


class HomeAssistant(Plugin):
    id = "homeassistant"
    scope = "network"
    opt_in = True
    interval = 30
    always = True
    name = "homeassistant.name"
    description = "homeassistant.description"
    setup_help = "homeassistant.setup_help"
    icon = "homeassistant"
    settings = [
        field("url", "homeassistant.address", kind="remote", url="/p/homeassistant/found", custom=True, default="http://homeassistant.local:8123",
              help="homeassistant.address_help", required=True),
        field("token", "homeassistant.token", kind="secret", help="homeassistant.token_help", required=True),
        field("event", "homeassistant.banner_event", default="dashhub_notify", help="homeassistant.banner_event_help", advanced=True),
        field("persistent", "homeassistant.show_notifications", kind="bool", default=False, help="homeassistant.show_notifications_help"),
        field("alarm_code", "homeassistant.alarm_code", kind="secret", help="homeassistant.alarm_code_help", advanced=True),
        field("insecure", "homeassistant.insecure", kind="bool", default=False, help="homeassistant.insecure_help", advanced=True),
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
            entities_field("entity", "homeassistant.thermostat", ("climate", "water_heater")),
            field("name", "homeassistant.name_shown"),
        ]),
        dict(type="homeassistant.graph", may=[], label="homeassistant.graph", icon="chart", w=4, h=2, fields=[
            entities_field("entity", "homeassistant.sensor", ("sensor", "input_number", "number")),
            field("hours", "homeassistant.period", kind="select", default="24", choices=[
                ["3", "homeassistant.last_3_hours"], ["12", "homeassistant.last_12_hours"], ["24", "homeassistant.last_24_hours"], ["168", "homeassistant.last_7_days"]]),
            field("name", "homeassistant.name_shown"),
        ]),
        dict(type="homeassistant.camera", may=[], label="homeassistant.camera", icon="video", w=4, h=4, fields=[
            entities_field("entity", "homeassistant.camera", ("camera", "image")),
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
    stream_deck_support = {f"homeassistant.{kind}": "simple" if kind in ("sensors", "energy", "activity", "graph") else "keys" for kind in DECK_ICONS}

    async def start(self):
        self.ws = None
        self.next_id = 0
        self.problem = "connecting"
        self.base = ""
        self.raw = {}
        self.areas = {}
        self.floors = {}
        self.registry = {}
        self.by_area = {}
        self.chosen_air = {}
        self.services = {}
        self.services_at = 0.0
        self.watched = set()
        self.asked = {}
        self.rooms = {}
        self.meters = []
        self.graphs = {}
        self.streams = 0
        self.jobs = set()
        self.seen_deck = None
        self.stale = True
        self.timer = self.reload = None
        self.last = self.due = 0.0
        self._reset()
        self._flush()
        self.task = asyncio.create_task(self._keep())

    def _reset(self):
        self.waiting, self.handlers = {}, {}
        self.loaded = 0.0
        self.starting = False
        self.lights, self.cells = [], {}
        self.followed, self.subscription, self.following = set(), None, False
        self.lists, self.todo = {}, {}
        self.records, self.info, self.live, self.values, self.fresh, self.spent = {}, {}, {}, {}, {}, 0
        self.named, self.offered, self.nests, self.dirty = set(), {}, {}, set()

    async def stop(self):
        self.task.cancel()
        for job in self.jobs:
            job.cancel()
        for timer in (self.timer, self.reload):
            if timer:
                timer.cancel()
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
        if self.starting:
            await self._check_started()
            await self._refresh(0)
        usage = getattr(self.host, "usage", None)
        # The variable picker lists the live state, so an open editor gets every device in use and not only those the pages name.
        offered = dict(self.records) if usage and usage.editing() else {}
        if offered != self.offered:
            self.offered, self.nests = offered, {}
        self._open_lists()
        self._flush()

    def status(self):
        text = {
            "ready": None, "connecting": self.t("homeassistant.connecting"), "address": self.t("homeassistant.check_the_address"),
            "auth": self.t("homeassistant.wrong_token" if self.config.get("token") else "homeassistant.paste_a_token"),
            "off": self.t("homeassistant.isnt_answering"), "cert": self.t("homeassistant.untrusted_certificate"),
            "http": self.t("homeassistant.use_http"), "https": self.t("homeassistant.use_https"), "banned": self.t("homeassistant.blocked_here"),
            "other": self.t("homeassistant.not_home_assistant"),
        }.get(self.problem, self.problem)
        key = {"address": "url", "http": "url", "https": "url", "other": "url", "auth": "token", "cert": "insecure"}.get(self.problem)
        level = "warn" if self.problem == "connecting" else "error"
        return text and ((level, text, key) if key else (level, text))

    def routes(self):
        return [*[("GET", domain, self._list(domain)) for domain in ("light", "scene", "script")], ("GET", "entities", self._list(None)),
                ("GET", "areas", self._areas), ("GET", "commands", self._commands), ("GET", "options", self._options),
                ("GET", "notifiers", self._notifiers), ("GET", "voices", self._voices), ("GET", "watch", self._watch),
                ("GET", "camera", self._camera), ("GET", "art", self._art),
                ("GET", "live", self._live), ("GET", "history", self._history), ("GET", "found", self._found)]

    def _list(self, domain):
        async def route(req):
            query = req.query if req is not None else {}
            await self._refresh(60)
            wanted = (domain,) if domain else tuple(d for d in query.get("d", "").split(",") if d) or (None if query.get("all") else DEVICES)
            items = sorted((eid.split(".", 1)[0], self._name(eid), eid) for eid in self.raw
                           if (wanted is None or eid.split(".", 1)[0] in wanted) and not (self.registry.get(eid) or {}).get("hb"))
            return web.json_response([{"value": eid, "label": name, "icon": self._icon(eid),
                                       **({} if domain else {"group": d})} for d, name, eid in items])
        return route

    async def _areas(self, req):
        await self._refresh(15)
        floors = [{"value": f"floor:{f}", "label": name, "icon": "home", "group": self.t("homeassistant.whole_floor")}
                  for f, name in self.floors.items()] if req.query.get("floors") else []
        return web.json_response(floors + [{"value": area, "label": name, "icon": "sofa", **({"group": self.floors.get(floor, "")} if self.floors else {})}
                                           for area, (name, floor) in sorted(self.areas.items(), key=lambda x: (self.floors.get(x[1][1], "~"), x[1][0]))])

    async def _found(self, _):
        return web.json_response([{"value": url, "label": label} for url, label in (await discover()).items()])

    async def _commands(self, req):
        entity_id = req.query.get("entity", "")
        await self._current([entity_id] if entity_id in self.raw else [])
        tilts = tilting((self.raw.get(entity_id) or {}).get("attributes") or {})
        return web.json_response([{"value": c, "label": self.t(COMMAND_LABELS[c])} for c in COMMANDS.get(entity_id.split(".", 1)[0], {})
                                  if tilts or not c.startswith("tilt_")])

    async def _options(self, req):
        entity_id = req.query.get("entity", "")
        await self._current([entity_id] if entity_id in self.raw else [])
        attrs = (self.raw.get(entity_id) or {}).get("attributes") or {}
        return web.json_response([{"value": f"{kind}:{o}", "label": str(o), "group": self.t(OPTION_LABELS[kind])}
                                  for kind, source, _, _ in OPTIONS.get(entity_id.split(".", 1)[0], []) for o in attrs.get(source) or []])

    async def _notifiers(self, _):
        await self._catalogue()
        services = [{"value": f"notify.{name}", "label": name} for name in sorted(self.services.get("notify") or {}) if name != "send_message"]
        return web.json_response(services + [{"value": eid, "label": self._name(eid)} for eid in sorted(self.raw) if eid.startswith("notify.")])

    async def _voices(self, _):
        await self._catalogue()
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
        if not entity_id.startswith(("camera.", "image.")) or entity_id not in self.raw:
            raise web.HTTPNotFound()
        width = req.query.get("w", "")
        width = max(160, min(1920, int(width))) if width.isdigit() and len(width) < 5 else 1280
        kind = entity_id.partition(".")[0]
        return await self._image(f"/api/{kind}_proxy/{entity_id}" + (f"?width={width}&height={width * 9 // 16}" if kind == "camera" else ""), width)

    async def _art(self, req):
        entity_id = req.query.get("entity", "")
        if not entity_id.startswith("media_player."):
            raise web.HTTPNotFound()
        return await self._image(((self.raw.get(entity_id) or {}).get("attributes") or {}).get("entity_picture"), 600)

    def _tls(self):
        return not self.config.get("insecure")

    async def _image(self, path, edge):
        path = str(path or "")
        ours = path.startswith("/")
        if not path or self.ws is None or not (ours or urlsplit(path).scheme in ("http", "https")):
            raise web.HTTPNotFound()
        headers = {"Authorization": f"Bearer {self.config.get('token')}"} if ours else {}
        try:
            async with self.http.get(self.base + path if ours else path, headers=headers, allow_redirects=not ours, ssl=self._tls() if ours else True) as answer:
                kind = answer.headers.get("Content-Type", "").split(";")[0].strip()
                if answer.status != 200 or not kind.startswith("image/"):
                    raise web.HTTPBadGateway()
                body = await read_capped(answer, IMAGE_LIMIT)
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            raise web.HTTPBadGateway() from None
        if len(body) > IMAGE_LIMIT:
            raise web.HTTPBadGateway()
        if len(body) > 150_000 and kind != "image/svg+xml":
            try:
                body, kind = await asyncio.to_thread(smaller, body, edge), "image/jpeg"
            except Exception:  # Pillow raises many kinds on a picture it can't read, and the original still shows
                pass
        return web.Response(body=body, content_type=kind, headers=SAFE_HEADERS)

    async def _live(self, req):
        entity_id = req.query.get("entity", "")
        # A linked machine relays whole answers only, so it gets a refusal and the screen goes back to pictures.
        if not entity_id.startswith("camera.") or entity_id not in self.raw or self.ws is None or not isinstance(req.protocol, web.RequestHandler):
            raise web.HTTPNotFound()
        if self.streams >= 4:
            raise web.HTTPServiceUnavailable()
        self.streams += 1
        out = None
        try:
            # Chromium does not tell a page when a stream it has shown ends, and keeps the last picture. So the stream is opened again here.
            while True:
                try:
                    if (ws := self.ws) is None:
                        raise aiohttp.ClientError("not connected")
                    async with await asyncio.wait_for(self.http.get(
                            f"{self.base}/api/camera_proxy_stream/{entity_id}", headers={"Authorization": f"Bearer {self.config.get('token')}"},
                            allow_redirects=False, ssl=self._tls(), timeout=aiohttp.ClientTimeout(total=None, connect=5)), 30) as answer:
                        kind = answer.headers.get("Content-Type", "")
                        if answer.status != 200 or not kind.startswith("multipart/x-mixed-replace") or out is not None and out.headers["Content-Type"] != kind:
                            raise aiohttp.ClientError("no video")
                        if out is None:
                            out = web.StreamResponse(headers={**SAFE_HEADERS, "Content-Type": kind})
                            await out.prepare(req)
                        while self.ws is ws:
                            try:
                                chunk = await asyncio.wait_for(answer.content.readany(), LIVE_LOOK)
                            except asyncio.TimeoutError:  # Home Assistant only sends a picture that changed, so silence is normal
                                if self._left(req):
                                    break
                                continue
                            if not chunk:
                                break
                            await out.write(chunk)
                except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
                    if out is None:
                        raise web.HTTPBadGateway() from None
                if self._left(req):
                    return out
                await asyncio.sleep(LIVE_RETRY)
        finally:
            self.streams -= 1

    def _left(self, req):
        return req.transport is None or req.transport.is_closing() or self.task.done()

    async def _history(self, req):
        entity_id, hours = req.query.get("entity", ""), req.query.get("hours", "")
        if entity_id not in self.raw or entity_id.split(".", 1)[0] not in NUMERIC:
            raise web.HTTPNotFound()
        hours = max(1, min(168, int(hours))) if hours.isdigit() and len(hours) < 4 else 24
        at, points = self.graphs.get((entity_id, hours), (0, None))
        if points is None or time.monotonic() - at > 240:
            try:
                points = await self._points(entity_id, hours)
            except RuntimeError:
                raise web.HTTPBadGateway() from None
            self.graphs.pop((entity_id, hours), None)
            self.graphs[entity_id, hours] = time.monotonic(), points
            while len(self.graphs) > 40:
                self.graphs.pop(next(iter(self.graphs)))
        return web.json_response({"points": points})

    async def _points(self, entity_id, hours):
        start = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        # Averages Home Assistant already keeps: a sensor that moves every second has 86,400 states a day.
        rows = await self._try("recorder/statistics_during_period", start_time=start, statistic_ids=[entity_id],
                               period="hour" if hours > 48 else "5minute", types=["mean", "state"]) or {}
        points = [(r["start"] / 1000, r.get("mean") if r.get("mean") is not None else r.get("state")) for r in rows.get(entity_id) or []]
        if not points:
            rows = await self.call("history/history_during_period", start_time=start, entity_ids=[entity_id], minimal_response=True,
                                   no_attributes=True, significant_changes_only=False) or {}
            points = [(r.get("lu") or r.get("lc") or 0, r.get("s")) for r in rows.get(entity_id) or []]
        digits = (self.registry.get(entity_id) or {}).get("dp", 2)
        points = [(at, value) for at, value in ((at, number(v, 6)) for at, v in points) if value is not None]
        return [[round(at), number(v, digits)] for at, v in thinned(points)]

    async def _keep(self):
        wait = 2
        while True:
            try:
                await self._session()
            except asyncio.CancelledError:
                raise
            except Trouble as e:
                problem = str(e)
            except Exception as e:
                problem = await self._why(e)
            if self.problem == "ready":
                wait = 2
            self._offline(problem)
            if problem in ("auth", "address"):
                # Home Assistant counts each wrong token, warns its owner and may ban this address: wait for new settings.
                return
            await asyncio.sleep(60 if problem in ("banned", "cert", "http", "other") else wait)
            wait = min(wait * 2, 30)

    async def _why(self, e):
        url = ws_url(self.config.get("url"))
        if isinstance(e, aiohttp.ClientConnectorCertificateError):
            return "cert"
        if isinstance(e, aiohttp.ClientSSLError):
            return "http"
        if isinstance(e, aiohttp.WSServerHandshakeError):
            return "banned" if e.status == 403 else "off" if e.status >= 500 else "other"
        if not isinstance(e, (aiohttp.ClientError, OSError, asyncio.TimeoutError, RuntimeError)):
            print(f"homeassistant: {type(e).__name__}", flush=True)
            return type(e).__name__
        refused = isinstance(e, (aiohttp.ServerDisconnectedError, aiohttp.ClientOSError, aiohttp.ClientResponseError)) and not isinstance(e, aiohttp.ClientConnectorError)
        return "https" if refused and self.problem != "ready" and url.startswith("ws:") and await speaks_tls(url) else "off"

    async def _session(self):
        url = ws_url(self.config.get("url"))
        if not url:
            raise Trouble("address")
        token = str(self.config.get("token") or "")
        if not token:
            raise Trouble("auth")
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None, connect=5)) as session, \
                session.ws_connect(url, heartbeat=30, max_msg_size=0, ssl=self._tls()) as ws:
            landed = getattr(getattr(ws, "_response", None), "url", None)
            if landed is not None and landed.host != urlsplit(url).hostname:
                raise Trouble("other")
            self.base = http_url(str(landed or url).removesuffix("/api/websocket"))
            first = await ws.receive_json(timeout=10)
            if first.get("type") != "auth_required":
                raise Trouble("other")
            await ws.send_json({"type": "auth", "access_token": token})
            answer = await ws.receive_json(timeout=10)
            if answer.get("type") != "auth_ok":
                raise Trouble("auth")
            self._reset()
            self.ws = ws
            reader = asyncio.create_task(self._read(ws))
            try:
                await self._try("supported_features", features={"coalesce_messages": 1})
                await self._check_started()
                await self._refresh(0)
                if not self.raw:
                    raise ConnectionError("no states")
                for kind in REGISTRIES:
                    await self._try("subscribe_events", on=self._registry_changed, event_type=kind)
                if self._event_name():
                    await self._try("subscribe_events", on=lambda event: self._banner(event.get("data") or {}), event_type=self._event_name())
                if self.config.get("persistent"):
                    await self._try("persistent_notification/subscribe", on=self._noted)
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
                if self.reload:
                    self.reload.cancel()
                    self.reload = None
        raise ConnectionError("closed")

    async def _read(self, ws):
        async for msg in ws:
            if msg.type != aiohttp.WSMsgType.TEXT:
                continue
            data = json.loads(msg.data)
            for item in data if isinstance(data, list) else [data]:
                if item.get("type") == "event":
                    if handler := self.handlers.get(item.get("id")):
                        handler(item.get("event") or {})
                elif item.get("type") == "result":
                    future = self.waiting.pop(item.get("id"), None)
                    if future and not future.done():
                        future.set_result(item)

    async def call(self, kind, timeout=10, on=None, **data):
        if self.ws is None:
            raise RuntimeError(self.t("homeassistant.isnt_connected"))
        self.next_id += 1
        rid = self.next_id
        future = asyncio.get_running_loop().create_future()
        self.waiting[rid] = future
        if on:
            self.handlers[rid] = on
        reply = {}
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
                self.handlers.pop(rid, None)
        if not reply.get("success"):
            reason = self._scrub((reply.get("error") or {}).get("message"))
            raise RuntimeError(self.t("homeassistant.refused_reason", reason=reason) if reason else self.t("homeassistant.refused"))
        return rid if on else reply.get("result")

    async def _drop(self, rid):
        self.handlers.pop(rid, None)
        await self._try("unsubscribe_events", subscription=rid)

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

    async def _check_started(self):
        config = await self._try("get_config") or {}
        self.starting = config.get("state") in ("NOT_RUNNING", "STARTING")

    async def _refresh(self, older):
        if self.ws is None or (self.loaded and time.monotonic() - self.loaded < older):
            return
        self.loaded = time.monotonic()
        states, areas, floors, devices, shown = await asyncio.gather(*(self._try(kind) for kind in (
            "get_states", "config/area_registry/list", "config/floor_registry/list", "config/device_registry/list", "config/entity_registry/list_for_display")))
        if states:
            # A followed entity may have moved while the answer was on its way.
            self.raw = {s["entity_id"]: self.raw[s["entity_id"]] if s["entity_id"] in self.followed and s["entity_id"] in self.raw
                        else {"entity_id": s["entity_id"], "state": s.get("state"), "attributes": s.get("attributes") or {}} for s in states if s.get("entity_id")}
            self.lights = [eid for eid in self.raw if eid.startswith("light.")]
        if areas is not None:
            self.floors = {f["floor_id"]: str(f.get("name") or f["floor_id"]) for f in sorted(floors or [], key=lambda f: f.get("level") or 0) if f.get("floor_id")}
            self.areas = {a["area_id"]: (str(a.get("name") or a["area_id"]), a.get("floor_id")) for a in areas if a.get("area_id")}
            self.chosen_air = {a["area_id"]: (a.get("temperature_entity_id"), a.get("humidity_entity_id")) for a in areas if a.get("area_id")}
        if shown is not None:
            device_area = {d.get("id"): d.get("area_id") for d in devices or []}
            self.registry = {e["ei"]: {"ai": e.get("ai") or device_area.get(e.get("di")), **{k: e[k] for k in ("di", "dp", "ec", "hb") if k in e}}
                             for e in shown.get("entities") or [] if e.get("ei")}
        self.by_area = {}
        for eid, e in self.registry.items():
            if e.get("ai") and eid in self.raw and not e.get("hb") and e.get("ec") is None:
                self.by_area.setdefault(e["ai"], []).append(eid)
        self.stale = True

    def _registry_changed(self, event):
        changes = (event.get("data") or {}).get("changes")
        if isinstance(changes, dict) and changes and changes.keys() <= {"capabilities", "supported_features"}:
            return  # a TV that turns on lists its sources again: they come with its state, and the pickers ask for them
        if self.reload is None:
            self.reload = asyncio.get_running_loop().call_later(max(3, 30 - (time.monotonic() - self.loaded)), lambda: self._spawn(self._reload()))

    async def _reload(self):
        self.reload = None
        await self._refresh(0)
        self._flush()

    async def _catalogue(self):
        if self.ws is None or (self.services and time.monotonic() - self.services_at < 600):
            return
        found = await self._try("get_services")
        if found:
            self.services = {domain: dict.fromkeys(found.get(domain) or {}, True) for domain in ("notify", "tts")}
            self.services_at = time.monotonic()

    def _noted(self, event):
        if event.get("type") == "added" and isinstance(event.get("notifications"), dict):
            for note in event["notifications"].values():
                self._banner(note)

    def _banner(self, data):
        title, message = str(data.get("title") or "").strip()[:120], str(data.get("message") or "").strip()[:400]
        if not title and not message:
            return
        title, message = title or message, message if title else ""
        camera = data.get("camera")
        if isinstance(camera, str) and camera.startswith("camera.") and camera in self.raw:
            self.record("bell", title, message, banner=False)
            self.notify(title, message, open={"camera": camera})
        else:
            self.record("bell", title, message)

    def _moved(self, event):
        for entity_id, s in (event.get("a") or {}).items():
            self.stale = self.stale or entity_id not in self.raw
            self.raw[entity_id] = {"entity_id": entity_id, "state": s.get("s"), "attributes": s.get("a") or {}}
            self._touched(entity_id)
        for entity_id, change in (event.get("c") or {}).items():
            was, new, gone = self.raw.get(entity_id), change.get("+") or {}, (change.get("-") or {}).get("a") or ()
            if was is None or not ("s" in new or "a" in new or gone):
                continue
            attributes = {k: v for k, v in {**was["attributes"], **(new.get("a") or {})}.items() if k not in gone}
            self.raw[entity_id] = {"entity_id": entity_id, "state": new.get("s", was["state"]), "attributes": attributes}
            self._touched(entity_id)
        for entity_id in event.get("r") or ():
            if self.raw.pop(entity_id, None):
                self.stale = True
                self._touched(entity_id)

    def _touched(self, entity_id):
        if entity_id in self.watched:
            self.dirty.add(entity_id)
            self._later(SLOW_GAP if entity_id.startswith("sensor.") else GAP)
        elif self.stale or entity_id.startswith("light."):
            self._later()
        for vacuum, sensor in self.cells.items():
            if sensor == entity_id:
                self.dirty.add(vacuum)
                self._later(SLOW_GAP)

    async def _follow(self):
        if self.following:
            return
        self.following = True
        try:
            while self.ws is not None:
                want = self.watched.union(self.lights, self.cells.values())
                if want <= self.followed and len(self.followed) <= 2 * len(want) + 50:
                    break
                old = self.subscription
                self.subscription = await self.call("subscribe_entities", on=self._moved, entity_ids=sorted(want)) if want else None
                self.followed = want
                if old:
                    await self._drop(old)
        except RuntimeError:
            pass
        finally:
            self.following = False

    async def _current(self, ids):
        ids = [eid for eid in ids if eid not in self.followed]
        if not ids or self.ws is None:
            return
        got = asyncio.get_running_loop().create_future()

        def arrived(event):
            self._moved(event)
            if not got.done():
                got.set_result(None)

        rid = await self._try("subscribe_entities", on=arrived, entity_ids=ids)
        if rid:
            try:
                await asyncio.wait_for(got, 5)
            except asyncio.TimeoutError:
                pass
            await self._drop(rid)

    def _spawn(self, job):
        task = asyncio.create_task(job)
        self.jobs.add(task)
        task.add_done_callback(self.jobs.discard)

    def _offline(self, problem):
        self.problem = problem
        self._reset()
        self._flush()

    def _later(self, gap=GAP):
        now = time.monotonic()
        due = max(now, self.last + gap)
        if self.timer is None or due < self.due:
            if self.timer:
                self.timer.cancel()
            self.due, self.timer = due, asyncio.get_running_loop().call_later(due - now, self._flush)

    def _flush(self):
        if self.timer:
            self.timer.cancel()
        self.timer = None
        self.last = time.monotonic()
        ready = self.problem == "ready"
        deck = getattr(self.host, "deck", None)
        if ready and (self.stale or deck is not self.seen_deck):
            self._choose(deck or {})
        self._sort_out()
        if not self.nests:
            records = {**self.offered, **{eid: self.records[eid] for eid in self.named if eid in self.records}}

            def pick(key, skip=()):
                return nest({eid: r[key] for eid, r in records.items() if r.get(key) is not None and not eid.startswith(skip)})

            self.nests = {"on": pick("on", "scene."), "state": pick("state", ("scene.", "button.", "input_button.")), "names": pick("name"),
                          "brightness": nest({eid: r["level"] for eid, r in records.items() if eid.startswith("light.")}),
                          "level": pick("level"), "current": pick("current"), "target": pick("target")}
        self.publish({
            "connected": ready, "status": self.problem if self.problem in ("ready", "connecting", "auth", "off", "address", "cert", "http", "https", "banned", "other") else "error",
            "lights_on": sum(1 for eid in self.lights if (self.raw.get(eid) or {}).get("state") == "on") if ready else None, **self.nests})
        self.publish(self.rooms if ready else {}, part="rooms")
        self.publish(self.meters if ready else [], part="meters")
        self.publish(dict(self.todo), part="todo")

    def _sort_out(self):
        moved, self.dirty = self.dirty, set()
        info = live = values = read = False
        for entity_id in moved:
            s = self.raw.get(entity_id) if entity_id in self.watched else None
            r = self._record(s) if s else None
            if r == self.records.get(entity_id):
                continue
            if entity_id in self.named:
                self.nests = {}
            if r is None:
                self.records.pop(entity_id, None)
                info = self.info.pop(entity_id, None) is not None or info
                live = self.live.pop(entity_id, None) is not None or live
                values = self.values.pop(entity_id, None) is not None or values
                continue
            self.records[entity_id] = r
            kept = {"icon"} if entity_id.startswith("lock.") else ()
            fixed = {k: v for k, v in r.items() if k not in LIVE and k not in kept}
            if fixed != self.info.get(entity_id):
                self.info[entity_id], info = fixed, True
            if not entity_id.startswith(READINGS):
                self.live[entity_id], live = {k: v for k, v in r.items() if k in LIVE or k in kept}, True
            elif entity_id not in self.values:
                self.values[entity_id], values = r["state"], True
            elif r["state"] != self.values[entity_id]:
                self.values[entity_id] = self.fresh[entity_id] = r["state"]
                read = True
        if info or not self.records:
            self.publish(dict(self.info), part="info")
        if live or not self.records:
            # In a list so the editor's variable picker skips it: a path through a dotted entity id never resolves.
            self.publish([dict(self.live)], part="entities")
            self.publish({eid: self._media(eid) for eid in self.live if eid.startswith("media_player.")}, part="media")
        # A reading goes out with those that moved since the last full list, and the list again once these have cost as much as it does.
        if read:
            self.spent += len(self.fresh)
        if values or not self.records or self.spent > len(self.values):
            self.fresh, self.spent = {}, 0
            self.publish(dict(self.values), part="values")
        self.publish(dict(self.fresh), part="fresh")

    def _choose(self, deck):
        self.seen_deck, self.stale = getattr(self.host, "deck", None), False
        # The pages of a linked server may read this machine's devices.
        theirs = getattr(getattr(self.host, "mirror", None), "server_deck", None)
        named = {eid for eid in CANDIDATE.findall(json.dumps([deck, theirs])) if eid in self.raw} | {eid for eid in self.asked if eid in self.raw}
        areas, metered = set(), False
        for w in [*self.deck_widgets(), *(w for w in tiles.every(theirs) if str(w.get("type")).startswith("homeassistant."))]:
            kind = w["type"].split(".", 1)[1]
            if kind == "home":
                areas.update([picked(r) for r in w.get("rooms") or []] or self.areas)
            elif kind in CARDS and w.get("area"):
                areas.add(picked(w["area"]))
            elif kind in CARDS and kind != "room" and not w.get("entities"):
                areas.update(self.areas)
            metered = metered or (kind == "energy" and not w.get("entities"))
        self.rooms = {area: self._room(area) for area in sorted(a for a in areas if a in self.areas)}
        chosen = set(named)
        for room in self.rooms.values():
            chosen.update(room["things"], room["sensors"], room["alerts"], [e for e in (room["temp"], room["humidity"]) if e])
        self.meters = self._meters() if metered else []
        chosen.update(self.meters)
        self.dirty |= chosen | self.watched
        self.watched, self.named, self.nests = chosen, named, {}
        self.cells = {eid: sensor for eid in chosen if eid.startswith("vacuum.") and (sensor := self._battery(eid))}
        self._open_lists()
        self._spawn(self._follow())

    def _open_lists(self):
        wanted = {eid for eid in self.watched if eid.startswith("todo.")}
        for entity_id in wanted - self.lists.keys():
            self.lists[entity_id] = None
            self._spawn(self._open_list(entity_id))
        for entity_id in self.lists.keys() - wanted:
            self.todo.pop(entity_id, None)
            if rid := self.lists.pop(entity_id):
                self._spawn(self._drop(rid))

    async def _open_list(self, entity_id):
        rid = await self._try("todo/item/subscribe", on=partial(self._items, entity_id), entity_id=entity_id)
        if entity_id in self.lists and rid:
            self.lists[entity_id] = rid
        else:
            self.lists.pop(entity_id, None)

    def _items(self, entity_id, event):
        self.todo[entity_id] = [{"uid": str(i.get("uid") or i.get("summary")), "summary": str(i.get("summary") or "")[:200], "done": i.get("status") == "completed",
                                 **({"due": str(i["due"])[:25]} if i.get("due") else {})} for i in (event.get("items") or [])[:60]]
        self._later()

    def _in_area(self, area, domains):
        floor = str(area).removeprefix("floor:") if str(area).startswith("floor:") else None
        areas = [area] if floor is None else [a for a, (_, where) in self.areas.items() if where == floor]
        found = [eid for a in areas for eid in self.by_area.get(a, ()) if eid in self.raw and eid.split(".", 1)[0] in domains]
        return sorted(found, key=lambda eid: (domains.index(eid.split(".", 1)[0]), self._name(eid)))

    def _room(self, area):
        sensors = self._in_area(area, ("sensor",))
        air = self.chosen_air.get(area) or (None, None)

        def first(cls, own):
            return own if own in self.raw else next((eid for eid in sensors if self._class(eid) == cls), None)

        binary = [eid for eid in self._in_area(area, ("binary_sensor",)) if self._class(eid) in ALERT_CLASSES]
        return {"name": self.areas[area][0], "lights": self._in_area(area, ("light",)), "temp": first("temperature", air[0]),
                "humidity": first("humidity", air[1]), "things": self._in_area(area, ROOM_DEVICES)[:40],
                "sensors": (binary + [eid for eid in sensors if self._class(eid) in SENSOR_CLASSES])[:24],
                "alerts": [eid for eid in sensors if self._class(eid) == "battery"][:20]}

    def _meters(self):
        found = [eid for eid, s in self.raw.items() if eid.startswith("sensor.") and self._class(eid) == "power"
                 and str(s["attributes"].get("unit_of_measurement")) in ("W", "kW") and not (self.registry.get(eid) or {}).get("hb")]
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
               "level": level_of(domain, state, a), "area": (self.registry.get(entity_id) or {}).get("ai")}
        features = int(a.get("supported_features") or 0)
        for kind, source, _, current in OPTIONS.get(domain, []):
            out[OPTION_LISTS[kind]] = [str(o) for o in (a.get(source) or [])[:60]] or None
            if kind != "option" and current != "hvac_mode":
                out[kind] = a.get(current)
        if domain == "light":
            modes = set(a.get("supported_color_modes") or [])
            out.update(dim=bool(modes - {"onoff"}), color=bool(modes & {"rgb", "rgbw", "rgbww", "xy", "hs"}), white="color_temp" in modes,
                       kelvin=a.get("color_temp_kelvin"), min_k=a.get("min_color_temp_kelvin"), max_k=a.get("max_color_temp_kelvin"))
        elif domain in ("climate", "water_heater"):
            out.update(current=number(a.get("current_temperature"), 1), target=number(a.get("temperature"), 1), min=a.get("min_temp"),
                       max=a.get("max_temp"), step=a.get("target_temp_step") or (1 if domain == "water_heater" else 0.5), doing=a.get("hvac_action"),
                       low=number(a.get("target_temp_low"), 1), high=number(a.get("target_temp_high"), 1))
        elif domain == "humidifier":
            out.update(current=number(a.get("current_humidity"), 0), target=number(a.get("humidity"), 0))
        elif domain == "fan":
            out.update(turning=a.get("oscillating"))
        elif domain == "media_player":
            out.update(muted=bool(a.get("is_volume_muted")), title=a.get("media_title"), artist=a.get("media_artist"), skip=bool(features & 48) if features else None,
                       steps=bool(features & 1024) if features else None, mute=bool(features & 8) if features else None)
        elif domain in ("cover", "valve"):
            out.update(stop=bool(features & 8) if features else None, fixed=True if features and not features & 4 else None, tilt=tilting(a) or None)
        elif domain == "alarm_control_panel":
            out.update(arms=[m for bit, m in ((1, "arm_home"), (2, "arm_away"), (4, "arm_night"), (32, "arm_vacation")) if features & bit] or None)
        elif domain == "vacuum":
            out.update(battery=number(a.get("battery_level", (self.raw.get(self.cells.get(entity_id)) or {}).get("state")), 0))
        elif domain == "weather":
            out.update(current=number(a.get("temperature"), 1))
        elif domain == "calendar":
            out.update(title=str(a.get("message") or "")[:120] or None, starts=a.get("start_time"))
        elif domain == "update":
            out.update(busy=a.get("update_percentage") or True if a.get("in_progress") else None)
        elif domain in ("input_number", "number"):
            out.update(min=a.get("min"), max=a.get("max"), step=a.get("step") or 1)
        elif domain == "timer":
            out.update(ends=stamp(a.get("finishes_at")), left=a.get("remaining"))
        return {k: v for k, v in out.items() if v is not None}

    def _battery(self, entity_id):
        device = (self.registry.get(entity_id) or {}).get("di")
        return next((eid for eid, e in self.registry.items() if device and e.get("di") == device and eid.startswith("sensor.")
                     and self._class(eid) == "battery" and eid in self.raw), None)

    def _media(self, entity_id):
        s = self.raw.get(entity_id) or {}
        a = s.get("attributes") or {}
        return {"title": str(a.get("media_title") or ""), "artist": str(a.get("media_artist") or ""), "album": str(a.get("media_album_name") or ""),
                "playing": s.get("state") == "playing", "pos": a.get("media_position") or 0, "dur": a.get("media_duration") or 0,
                "at": stamp(a.get("media_position_updated_at")), "volume": a.get("volume_level"), "muted": bool(a.get("is_volume_muted")),
                "source": str(a.get("source") or ""), "art": bool(a.get("entity_picture"))}

    async def _service(self, domain, service, entity_id=None, response=False, timeout=10, **data):
        result = await self.call("call_service", timeout=timeout, domain=domain, service=service,
                                 **({"target": {"entity_id": entity_id}} if entity_id else {}),
                                 **({"service_data": data} if data else {}), **({"return_response": True} if response else {}))
        return (result or {}).get("response") if response else None

    async def _need(self, entity_id, domains=(), pick="homeassistant.pick_a_device"):
        if not entity_id or "." not in str(entity_id):
            raise ValueError(self.t(pick))
        if self.ws is None:
            raise RuntimeError(self.t("homeassistant.isnt_connected"))
        await self._current([entity_id])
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
        domain, state, a = await self._need(entity_id, LEVELS)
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

    @action("light", "homeassistant.light_action", icon="lightbulb", active="homeassistant_entities.0.{light}.on", fields=[
        field("light", "homeassistant.light", kind="remote", url="/p/homeassistant/light"),
        field("mode", "homeassistant.what_to_do", kind="select", default="toggle", choices=MODES),
    ])
    async def light(self, light="", mode="toggle"):
        await self._need(light, ("light",), "homeassistant.pick_a_light")
        await self._service("light", {"on": "turn_on", "off": "turn_off"}.get(mode, "toggle"), light)

    @control("brightness", "homeassistant.brightness_of_a_light", icon="lightbulb", value="homeassistant_entities.0.{light}.level",
             tap="homeassistant.light", fields=[field("light", "homeassistant.light", kind="remote", url="/p/homeassistant/light")])
    async def brightness(self, value=0, light=""):
        await self._need(light, ("light",), "homeassistant.pick_a_light")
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
        _, _, attrs = await self._need(light, ("light",), "homeassistant.pick_a_light")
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
        await self._need(scene, ("scene",), "homeassistant.pick_a_scene")
        await self._service("scene", "turn_on", scene)

    @action("script", "homeassistant.script_action", icon="play", active="homeassistant_entities.0.{script}.on", fields=[
        field("script", "homeassistant.script", kind="remote", url="/p/homeassistant/script"),
    ])
    async def script(self, script=""):
        await self._need(script, ("script",), "homeassistant.pick_a_script")
        await self._service("script", "turn_on", script)

    @action("entity", "homeassistant.any_device", icon="home", active="homeassistant_entities.0.{entity}.on", fields=[
        field("entity", "homeassistant.device", kind="remote", url="/p/homeassistant/entities", help="homeassistant.sensitive_hint"),
        field("mode", "homeassistant.what_to_do", kind="select", default="toggle", choices=MODES),
    ])
    async def entity(self, entity="", mode="toggle"):
        domain, state, _ = await self._need(entity)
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
        elif domain == "lawn_mower":
            service = "start_mowing" if on else "dock"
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
        domain, _, attrs = await self._need(entity)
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
        await self._need(entity, ("media_player",), "homeassistant.pick_a_speaker")
        await self._service("media_player", "media_seek", entity, seek_position=round(max(float(pos), 0), 1))

    @action("option", "homeassistant.pick_an_option", icon="list", fields=[
        entities_field("entity", "homeassistant.device", tuple(OPTIONS)),
        field("option", "homeassistant.option", kind="remote", url="/p/homeassistant/options?entity={entity}"),
    ])
    async def option(self, entity="", option=""):
        domain, _, attrs = await self._need(entity, tuple(OPTIONS))
        kind, _, value = str(option).partition(":")
        match = next((k for k in OPTIONS[domain] if k[0] == kind), None)
        if match is None:
            value = str(option)
            match = next((k for k in OPTIONS[domain] if value in (attrs.get(k[1]) or [])), OPTIONS[domain][0])
        if value not in (attrs.get(match[1]) or []):
            raise ValueError(self.t("homeassistant.no_such_option", name=self._name(entity), option=value or "?"))
        await self._service(domain, match[2], entity, **{match[3]: value})

    @action("temperature", "homeassistant.set_a_temperature", icon="thermometer", fields=[
        entities_field("entity", "homeassistant.thermostat", ("climate", "water_heater")),
        field("kind", "homeassistant.how", kind="select", default="set",
              choices=[["set", "homeassistant.set_to"], ["step", "homeassistant.change_by"]]),
        field("value", "homeassistant.degrees", kind="number", default=21, help="homeassistant.degrees_help"),
    ])
    async def temperature(self, entity="", kind="set", value=21):
        domain, _, attrs = await self._need(entity, ("climate", "water_heater"), "homeassistant.pick_a_thermostat")
        wanted = number(value, 1)
        if wanted is None:
            raise ValueError(self.t("homeassistant.write_a_temperature"))
        limits = [n for n in (number(attrs.get("min_temp")), number(attrs.get("max_temp"))) if n is not None]

        def within(n):
            return number(min(max(n, limits[0]), limits[1]) if len(limits) == 2 else n, 1)

        now, low, high = (number(attrs.get(k), 1) for k in ("temperature", "target_temp_low", "target_temp_high"))
        if kind != "step":
            data = {"temperature": within(wanted)}
        elif now is not None:
            data = {"temperature": within(now + wanted)}
        elif low is not None and high is not None:
            data = {"target_temp_low": within(low + wanted), "target_temp_high": within(high + wanted)}
        else:
            raise self._cant(entity)
        await self._service(domain, "set_temperature", entity, **data)

    @action("area", "homeassistant.turn_an_area_on_or_off", icon="sofa", fields=[
        field("area", "homeassistant.area", kind="remote", url="/p/homeassistant/areas?floors=1"),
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
        if mode == "toggle":
            await self._current(found)
        on = mode == "on" or (mode == "toggle" and not any(is_on(eid, self.raw[eid].get("state")) for eid in found))
        await self._service("light" if what == "lights" else "homeassistant", "turn_on" if on else "turn_off", found)

    @action("oscillate", "homeassistant.oscillate", hidden=True, fields=[
        field("entity", "homeassistant.device"), field("on", "homeassistant.oscillate", kind="bool", default=True),
    ])
    async def oscillate(self, entity="", on=True):
        await self._need(entity, ("fan",))
        await self._service("fan", "oscillate", entity, oscillating=bool(on))

    @action("area_lights", "homeassistant.area_lights", hidden=True, fields=[
        field("area", "homeassistant.area"), field("percent", "homeassistant.level", kind="number"), field("color", "homeassistant.color"),
    ])
    async def area_lights(self, area="", percent=None, color=""):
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
        if target in self.raw:
            await self._catalogue()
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
        await self._need(player, ("media_player",), "homeassistant.pick_a_speaker")
        if not str(message).strip():
            raise ValueError(self.t("homeassistant.write_a_message"))
        if engine not in self.raw and not any(eid.startswith("tts.") for eid in self.raw):
            await self._catalogue()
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
        await self._need(entity, ("todo",), "homeassistant.pick_a_list")
        if not str(item).strip():
            raise ValueError(self.t("homeassistant.write_an_item"))
        await self._service("todo", "add_item", entity, item=str(item).strip())

    @action("todo_check", "homeassistant.to_do_list", hidden=True, fields=[
        field("entity", "homeassistant.list"), field("uid", "homeassistant.item"), field("done", "homeassistant.show_ticked_items", kind="bool"),
    ])
    async def todo_check(self, entity="", uid="", done=True):
        await self._need(entity, ("todo",), "homeassistant.pick_a_list")
        await self._service("todo", "update_item", entity, item=str(uid), status="completed" if done else "needs_action")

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

    def stream_deck(self, w, wide, high):
        kind, state = str(w.get("type")).partition(".")[2], self.host.state
        view = getattr(self, f"_deck_{kind}", None)
        if view is None:
            return None
        if kind != "activity" and not (state.get("homeassistant") or {}).get("connected"):
            return keyart.away(DECK_ICONS[kind])
        out = view(w, Records(state), wide * high, wide, high)
        if out and kind in ("room", "home", "lights", "covers", "scenes", "todo"):
            return {"faces": out, "more": True}
        return out if isinstance(out, dict) else {"faces": out} if out else keyart.away(DECK_ICONS[kind])

    def _deck_text(self, entity_id, e):
        domain, s = entity_id.split(".", 1)[0], e.get("state")
        if s in ("unavailable", "unknown"):
            return ""
        if isinstance(s, (int, float)):
            unit = e.get("unit") or ""
            return degrees(s) if unit in ("°C", "°F") else keyart.fmt(s, "percent") if unit == "%" else keyart.fmt(s, None, unit)
        if domain in ("climate", "water_heater", "weather", "humidifier") and e.get("current") is not None:
            return degrees(e["current"]) if domain != "humidifier" else keyart.fmt(e["current"], "percent")
        if domain in ("light", "cover", "valve", "fan") and e.get("on") and e.get("level") is not None and e.get("dim", True):
            return keyart.fmt(round(e["level"] * 100), "percent")
        if domain == "timer" and s == "active" and e.get("ends"):
            return keyart.span(max(0, e["ends"] - time.time()))
        return str(s) if domain in SHOWN and e.get("cls") != "timestamp" else ""

    def _deck_press(self, w, entity_id, e):
        domain, s, tap = entity_id.split(".", 1)[0], e.get("state"), w.get("tap") or "auto"
        if tap in ("none", "sheet") or s == "unavailable" or domain in PASSIVE:
            return None
        if tap == "toggle" or domain in TOGGLES:
            return [{"do": "homeassistant.entity", "entity": entity_id, "mode": "toggle"}]
        if domain in RUNS or (domain == "media_player" and s == "off"):
            return [{"do": "homeassistant.entity", "entity": entity_id, "mode": "on"}]
        command = {"media_player": "play_pause", "counter": "increment"}.get(domain) or ("lock" if domain == "lock" and s != "locked" else None)
        if command:
            return [{"do": "homeassistant.command", "entity": entity_id, "command": command}]
        options = e.get("options") or []
        if s in options:
            return [{"do": "homeassistant.option", "entity": entity_id, "option": f"option:{options[(options.index(s) + 1) % len(options)]}"}]
        return None

    def _deck_face(self, w, entity_id, e, name=""):
        text, icon, name = self._deck_text(entity_id, e), w.get("icon") or e.get("icon") or "home", name or e.get("name") or entity_id
        alert = alert_of(entity_id, e) not in (None, "motion", "offline")
        face = {"t": "big", "text": text, "icon": icon, "foot": name} if text else {"t": "icon", "icon": icon, "foot": name}
        face = {**face, "off": e.get("state") == "unavailable", "do": self._deck_press(w, entity_id, e),
                "fill": keyart.ALERT if alert else "on" if e.get("on") and not entity_id.startswith("sensor.") else None}
        slide = self._deck_slide(w, entity_id, e)
        return {**face, "slide": slide} if slide else face

    def _deck_slide(self, w, entity_id, e):
        domain, level = entity_id.split(".", 1)[0], e.get("level")
        able = e.get("dim") if domain == "light" else domain in ("fan", "cover", "valve", "media_player") and level is not None
        if not able or e.get("fixed") or w.get("tap") == "none" or e.get("state") == "unavailable":
            return None
        at = keyart.part(level or 0) if e.get("on") or domain not in ("light", "fan") else 0
        return {"at": at, "do": {"do": "homeassistant.set_level", "entity": entity_id}, "key": "percent", "most": 100}

    def _deck_command(self, entity_id, command, icon, **more):
        return {"t": "icon", "icon": icon, "do": [{"do": "homeassistant.command", "entity": entity_id, "command": command}], **more}

    def _deck_word(self, value):
        key = f"homeassistant.s_{value}"
        word = self.t(key)
        return str(value) if word == key else word

    def _deck_arms(self, entity_id, e):
        s = e.get("state")
        return [self._deck_command(entity_id, m, ARMS[m], foot=self.t(COMMAND_LABELS[m]), fill="on" if s == f"armed_{m[4:]}" else None)
                for m in e.get("arms") or ["arm_home", "arm_away", "arm_night"]] + \
            [self._deck_command(entity_id, "disarm", "lock-open", foot=self.t(COMMAND_LABELS["disarm"]), fill="on" if s == "disarmed" else None)]

    def _deck_steps(self, entity_id, e):
        domain = entity_id.split(".", 1)[0]
        if domain == "light" and e.get("dim"):
            now = round((e.get("level") or 0) * 100) if e.get("on") else 0
            return [{"t": "icon", "icon": icon, "do": [{"do": "homeassistant.set_level", "entity": entity_id, "percent": max(0, min(100, now + by))}]}
                    for icon, by in (("minus", -10), ("plus", 10))]
        if domain in ("climate", "water_heater"):
            step = e.get("step") or 0.5
            return [{"t": "icon", "icon": icon, "do": [{"do": "homeassistant.temperature", "entity": entity_id, "kind": "step", "value": by}]}
                    for icon, by in (("minus", -step), ("plus", step))]
        if domain == "alarm_control_panel":
            return self._deck_arms(entity_id, e)
        steps = [(c, "pause" if c == "play_pause" and e.get("state") == "playing" else icon) for c, icon in STEPS.get(domain, [])
                 if not (c in ("previous", "next") and e.get("skip") is False) and not (c == "stop" and e.get("stop") is False)]
        return [self._deck_command(entity_id, c, icon) for c, icon in steps]

    def _deck_pool(self, w, recs, domains):
        chosen = [picked(d) for d in w.get("entities") or []]
        if chosen:
            return [eid for eid in chosen if eid in recs]
        rooms, area = self.host.state.get("homeassistant_rooms") or {}, picked(w.get("area"))
        pool = [rooms[area]] if area in rooms else [] if area else rooms.values()
        found = dict.fromkeys(eid for r in pool for eid in r["things"] + r["sensors"] + r["alerts"])
        return [eid for eid in found if eid in recs and eid.split(".", 1)[0] in domains]

    def _deck_player(self, w, recs, keys, wide, high):
        eid = picked(w.get("entity"))
        m = (self.host.state.get("homeassistant_media") or {}).get(eid)
        if not m:
            return None
        has, playing = bool(m.get("title")), bool(m.get("playing"))

        def key(icon, command):
            return {**self._deck_command(eid, command, icon), "off": not has}

        toggle, back, on = key("pause" if playing else "play", "play_pause"), key("prev", "previous"), key("next", "next")
        cover = {"t": "cover", "src": self._deck_art(eid) if has and m.get("art") else "", "icon": "music", "do": toggle["do"]}
        both = {**cover, "over": toggle["icon"]}

        def names(room):
            return (keyart.say(m["title"], max(room - 1, 1)) + [{**f, "off": True} for f in keyart.say(m.get("artist") or "", 1)])[:room] if has else []

        if w.get("dial"):
            return {"faces": [both] + ([{**face, "do": toggle["do"]} for face in names(2)[:1]] or [{"t": "icon", "icon": "music", "off": True}])}
        if 1 in (wide, high):
            line = [[both], [both, on], [back, both, on]][keys - 1] if keys < 4 else [cover, back, toggle, on] + names(keys - 4)
            return {"faces": [{**face, "at": [i, 0] if high == 1 else [0, i]} for i, face in enumerate(line)]}
        dur = keyart.number(m.get("dur"))
        spent = min(max(keyart.number(m.get("pos")) + (time.time() - keyart.number(m.get("at")) if playing and m.get("at") else 0), 0), dur)
        clock = keyart.big(keyart.span(spent), foot=keyart.span(dur), bar=keyart.part(spent / dur)) if has and dur else None
        low = ([toggle, on] if wide == 2 else [back, toggle, on] + ([clock] if clock else []))[:wide]
        return {"faces": [{**face, "at": [i, 0]} for i, face in enumerate([cover] + names(wide - 1))]
                + [{**face, "at": [i, high - 1]} for i, face in enumerate(low)]}

    def _deck_art(self, entity_id):
        path, base = str(((self.raw.get(entity_id) or {}).get("attributes") or {}).get("entity_picture") or ""), http_url(self.config.get("url"))
        # Home Assistant signs the picture's address with its own token, so the plain address is enough.
        return keyart.image(base + path if path.startswith("/") and base else path if urlsplit(path).scheme in ("http", "https") else "")

    def _deck_entity(self, w, recs, keys, wide, high):
        eid = picked(w.get("entity"))
        e = recs.get(eid)
        if not e:
            return None
        return [self._deck_face(w, eid, e, w.get("name"))] + (self._deck_steps(eid, e) if w.get("tap") != "none" else [])

    def _deck_thermostat(self, w, recs, keys, wide, high):
        eid = picked(w.get("entity"))
        e = recs.get(eid)
        if not e or not eid.startswith(("climate.", "water_heater.")):
            return None
        busy = e.get("doing") in ("heating", "cooling")
        head = {"t": "big", "text": degrees(e.get("target", e.get("current"))), "icon": "thermometer", "foot": degrees(e.get("current")), "fill": "on" if busy else None}
        steps = self._deck_steps(eid, e)
        modes = [{"t": "words", "text": self._deck_word(m), "fill": "on" if m == e.get("state") else None,
                  "do": [{"do": "homeassistant.option", "entity": eid, "option": f"mode:{m}"}]} for m in e.get("modes") or []]
        return [head] + (steps[1:] if keys == 2 else steps) + modes

    def _deck_graph(self, w, recs, keys, wide, high):
        eid = picked(w.get("entity"))
        return [self._deck_face({"tap": "none"}, eid, recs[eid], w.get("name"))] if eid in recs else None

    def _deck_room(self, w, recs, keys, wide, high):
        room = (self.host.state.get("homeassistant_rooms") or {}).get(picked(w.get("area")))
        if not room:
            return None
        lights = [eid for eid in room["lights"] if eid in recs]
        lit = sum(1 for eid in lights if recs[eid].get("on"))
        temp, humidity = ((recs.get(room.get(k)) or {}).get("state") for k in ("temp", "humidity"))
        head = [{"t": "big", "text": f"{lit}/{len(lights)}", "icon": "lightbulb", "foot": w.get("name") or room["name"], "fill": "on" if lit else None,
                 "do": [{"do": "homeassistant.area", "area": picked(w.get("area")), "what": "lights", "mode": "toggle"}]}] if lights else []
        air = [{"t": "big", "text": degrees(temp), "icon": "thermometer", "foot": keyart.fmt(humidity, "percent") if isinstance(humidity, (int, float)) else ""}] \
            if isinstance(temp, (int, float)) else []
        chosen = [picked(d) for d in w.get("devices") or []] or [eid for eid in room["things"] if eid not in lights or len(lights) == 1]
        return head + air + [self._deck_face(w, eid, recs[eid]) for eid in chosen if eid in recs]

    def _deck_home(self, w, recs, keys, wide, high):
        rooms = self.host.state.get("homeassistant_rooms") or {}
        areas = [a for a in [picked(r) for r in w.get("rooms") or []] or rooms if a in rooms]
        if not areas:
            return None

        def alerts(r):
            ids = dict.fromkeys(r["things"] + r["sensors"] + r["alerts"])
            return [k for eid in ids if eid in recs and (k := alert_of(eid, recs[eid])) and (k != "motion" or w.get("motion"))]

        found = [k for a in areas for k in alerts(rooms[a])]
        head = [{"t": "big", "text": str(len(found)), "icon": "alert", "fill": keyart.ALERT} if found else {"t": "icon", "icon": "shield"}] \
            if w.get("summary") is not False else []
        faces = []
        for a in areas:
            r = rooms[a]
            lights = [eid for eid in r["lights"] if eid in recs]
            lit, temp = any(recs[eid].get("on") for eid in lights), (recs.get(r.get("temp")) or {}).get("state")
            warn = any(k not in ("motion", "offline") for k in alerts(r))
            faces.append({"t": "words", "text": r["name"], "icon": "lightbulb" if lit else None, "top": degrees(temp) if isinstance(temp, (int, float)) else "",
                          "fill": keyart.ALERT if warn else "on" if lit else None,
                          "do": [{"do": "homeassistant.area", "area": a, "what": "lights", "mode": "toggle"}] if lights else None})
        return head + faces

    def _deck_lights(self, w, recs, keys, wide, high):
        ids = self._deck_pool(w, recs, ("light",))
        if not ids:
            return None
        lit = [eid for eid in ids if recs[eid].get("on")]
        head = {"t": "big", "text": str(len(lit)), "icon": "lightbulb", "foot": w.get("name") or "", "fill": "on" if lit else None,
                "do": [{"do": "homeassistant.light", "light": eid, "mode": "off" if lit else "on"} for eid in lit or ids]}
        return [head] + [self._deck_face({}, eid, recs[eid]) for eid in ids]

    def _deck_covers(self, w, recs, keys, wide, high):
        ids = self._deck_pool(w, recs, ("cover", "valve"))
        if not ids:
            return None
        every = [{"t": "icon", "icon": icon, "do": [{"do": "homeassistant.command", "entity": eid, "command": c} for eid in ids]}
                 for c, icon in (("open", "chevron-up"), ("close", "chevron-down"))] if keys > 2 else []
        return every + [self._deck_face({}, eid, recs[eid]) for eid in ids]

    def _deck_sensors(self, w, recs, keys, wide, high):
        return [self._deck_face({}, eid, recs[eid]) for eid in self._deck_pool(w, recs, ("sensor", "binary_sensor"))]

    def _deck_scenes(self, w, recs, keys, wide, high):
        return [self._deck_face({}, eid, recs[eid]) for eid in self._deck_pool(w, recs, ("scene", "script"))]

    def _deck_remote(self, w, recs, keys, wide, high):
        eid = picked(w.get("entity"))
        e = recs.get(eid)
        if not e or not eid.startswith("media_player."):
            return None
        play = self._deck_command(eid, "play_pause", "pause" if e.get("state") == "playing" else "play")
        if keys == 1:
            return [play]
        level, muted = e.get("level"), e.get("muted")
        volume = {"t": "big" if level is not None else "icon", "text": str(round((level or 0) * 100)), "icon": "volume-off" if muted else "volume",
                  "fill": "on" if muted else None, "do": self._deck_command(eid, "mute", "")["do"] if e.get("mute") is not False else None}
        slide = self._deck_slide(w, eid, e)
        volume.update({"slide": slide} if slide else {})
        skip = [self._deck_command(eid, "previous", "prev"), play, self._deck_command(eid, "next", "next")] if e.get("skip") is not False else [play]
        power = {"t": "icon", "icon": "power", "fill": "on" if e.get("on") else None,
                 "do": [{"do": "homeassistant.entity", "entity": eid, "mode": "on" if e.get("state") == "off" else "off"}]}
        sources = [{"t": "words", "text": src, "fill": "on" if src == e.get("source") else None,
                    "do": [{"do": "homeassistant.option", "entity": eid, "option": f"source:{src}"}]} for src in e.get("sources") or []]
        if keys == 2:
            return [power, play]
        return [power] + skip + [self._deck_command(eid, "volume_down", "minus"), volume, self._deck_command(eid, "volume_up", "plus")] + sources

    def _deck_alarm(self, w, recs, keys, wide, high):
        eid = picked(w.get("entity"))
        e = recs.get(eid)
        if not e or not eid.startswith("alarm_control_panel."):
            return None
        s = str(e.get("state"))
        head = {"t": "icon", "icon": "siren" if s == "triggered" else "shield" if s.startswith("armed") else "lock-open", "foot": self._deck_word(s),
                "fill": keyart.ALERT if s == "triggered" else "on" if s.startswith("armed") else None}
        return [head] + self._deck_arms(eid, e)

    def _deck_energy(self, w, recs, keys, wide, high):
        chosen = [picked(d) for d in w.get("entities") or []]
        meters = []
        for eid in chosen or self.host.state.get("homeassistant_meters") or []:
            e = recs.get(eid) or {}
            if e.get("cls") == "power" and isinstance(e.get("state"), (int, float)):
                meters.append((e["state"] * 1000 if e.get("unit") == "kW" else e["state"], e.get("name") or eid))
        if not meters:
            return None
        meters.sort(key=lambda m: -m[0])
        top = max(1, meters[0][0])
        head = [{"t": "big", "text": watts(sum(max(0, v) for v, _ in meters)), "icon": "bolt", "foot": w.get("name") or ""}] if chosen else []
        return head + [keyart.big(watts(v), name, bar=keyart.part(v / top)) for v, name in meters]

    def _deck_todo(self, w, recs, keys, wide, high):
        eid = picked(w.get("entity"))
        items = (self.host.state.get("homeassistant_todo") or {}).get(eid)
        if eid not in recs or items is None:
            return None
        head = {"t": "big", "text": str(sum(1 for i in items if not i["done"])), "icon": "list", "foot": w.get("name") or recs[eid].get("name") or ""}
        return [head] + [{"t": "words", "text": i["summary"], "off": i["done"],
                          "do": [{"do": "homeassistant.todo_check", "entity": eid, "uid": i["uid"], "done": not i["done"]}]}
                         for i in items if w.get("done") or not i["done"]]

    def _deck_activity(self, w, recs, keys, wide, high):
        last = (self.host.state.get("homeassistant_feed") or [None])[-1]
        if not last:
            return None
        if keys == 1:
            return [{**keyart.say(last["title"], 1)[0], "icon": last.get("icon")}]
        if keys == 2:
            return [{"t": "icon", "icon": last.get("icon") or "bell"}, *keyart.say(last["title"], 1)]
        return [{"t": "icon", "icon": last.get("icon") or "bell"}, *keyart.say(last["title"], 1)] + \
            [{**f, "off": True} for f in keyart.say(last.get("body") or "", min(keys - 2, 2))]

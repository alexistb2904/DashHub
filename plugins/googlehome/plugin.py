import asyncio
import html
import re
import secrets
import ssl
import time
from urllib.parse import unquote, urlencode

import aiohttp
import certifi
import h2.config
import h2.connection
import h2.events
import h2.exceptions
from aiohttp import web

from dashhub import i18n
from dashhub.api import Plugin, action, button, control, field, player, slider

AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
PCM = "https://nestservices.google.com/partnerconnections/{project}/auth"
TOKEN = "https://oauth2.googleapis.com/token"
ASSISTANT = "embeddedassistant.googleapis.com"
ASSIST = "/google.assistant.embedded.v1alpha2.EmbeddedAssistant/Assist"
SDM = "https://smartdevicemanagement.googleapis.com/v1"
SCOPE_ASSISTANT = "https://www.googleapis.com/auth/assistant-sdk-prototype"
SCOPE_SDM = "https://www.googleapis.com/auth/sdm.service"
LOCAL = {"127.0.0.1", "::1"}
DASHCAST = "84912283"
SDM_EVERY = 60
KINDS = ["light", "plug", "fan", "blind", "thermostat", "tv", "speaker", "vacuum", "lock", "garage", "scene"]
LANGUAGES = [["auto", "googlehome.automatic"], "en-US", "en-GB", "en-CA", "en-AU", "en-IN", "fr-FR", "fr-CA", "fr-BE", "fr-CH"]
PHRASES = {
    "en": {"on": "turn on {name}", "off": "turn off {name}", "level": "set {name} to {value} percent", "color": "set {name} to {value}",
           "temp": "set {name} to {value} degrees", "open": "open {name}", "close": "close {name}", "stop": "stop {name}",
           "lock": "lock {name}", "unlock": "unlock {name}", "start": "start {name}", "pause": "pause {name}", "dock": "dock {name}",
           "volume_up": "turn up the volume on {name}", "volume_down": "turn down the volume on {name}", "mute": "mute {name}",
           "channel_up": "channel up on {name}", "channel_down": "channel down on {name}", "mode": "set {name} to {value} mode",
           "activate": "activate {name}", "room_on": "turn on the lights in {name}", "room_off": "turn off the lights in {name}",
           "room_level": "set the lights in {name} to {value} percent", "room_color": "set the lights in {name} to {value}",
           "broadcast": "broadcast {value}"},
    "fr": {"on": "allume {name}", "off": "éteins {name}", "level": "règle {name} à {value} pour cent", "color": "mets {name} en {value}",
           "temp": "règle {name} à {value} degrés", "open": "ouvre {name}", "close": "ferme {name}", "stop": "arrête {name}",
           "lock": "verrouille {name}", "unlock": "déverrouille {name}", "start": "démarre {name}", "pause": "mets {name} en pause",
           "dock": "renvoie {name} à sa base", "volume_up": "monte le volume de {name}", "volume_down": "baisse le volume de {name}",
           "mute": "coupe le son de {name}", "channel_up": "chaîne suivante sur {name}", "channel_down": "chaîne précédente sur {name}",
           "mode": "mets {name} en mode {value}", "activate": "active {name}", "room_on": "allume les lumières dans {name}",
           "room_off": "éteins les lumières dans {name}", "room_level": "règle les lumières dans {name} à {value} pour cent",
           "room_color": "mets les lumières dans {name} en {value}", "broadcast": "diffuse {value}"},
}
COLORS = {"#ff3b30": ("red", "rouge"), "#ff8a3d": ("orange", "orange"), "#ffd60a": ("yellow", "jaune"), "#34c759": ("green", "vert"),
          "#32d3e6": ("cyan", "cyan"), "#3478f6": ("blue", "bleu"), "#af52de": ("purple", "violet"), "#ff5fa2": ("pink", "rose"),
          "#ffffff": ("white", "blanc"), "#ffd9a8": ("warm white", "blanc chaud")}
REMEMBER = {"on": ("on", True), "off": ("on", False), "open": ("open", True), "close": ("open", False), "lock": ("locked", True),
            "unlock": ("locked", False), "start": ("running", True), "dock": ("running", False)}
COMMANDS = ["on", "off", "toggle", "level", "color", "temp", "open", "close", "stop", "lock", "unlock", "start", "pause", "dock",
            "volume_up", "volume_down", "mute", "channel_up", "channel_down", "mode", "activate"]
KIND_WORDS = {
    "light": ("light", "lamp", "bulb", "lumière", "lumiere", "lampe", "ampoule", "plafonnier", "spot", "led"),
    "plug": ("plug", "outlet", "switch", "socket", "prise", "interrupteur"),
    "fan": ("fan", "ventilateur", "ventilo"),
    "blind": ("blind", "shutter", "curtain", "cover", "volet", "store", "rideau"),
    "thermostat": ("thermostat", "heater", "heating", "chauffage", "radiateur", "clim"),
    "tv": ("tv", "television", "télé", "tele", "télévision"),
    "speaker": ("speaker", "enceinte", "nest mini", "nest audio", "google home"),
    "vacuum": ("vacuum", "aspirateur", "robot"),
    "lock": ("lock", "serrure", "verrou"),
    "garage": ("garage", "gate", "portail"),
    "scene": ("scene", "scène", "routine"),
}
CAST_COMMANDS = ["toggle", "play", "pause", "next", "previous", "stop", "mute", "volume_up", "volume_down"]

KIND_LABELS = {"light": "googlehome.k_light", "plug": "googlehome.k_plug", "fan": "googlehome.k_fan", "blind": "googlehome.k_blind", "thermostat": "googlehome.k_thermostat", "tv": "googlehome.k_tv", "speaker": "googlehome.k_speaker", "vacuum": "googlehome.k_vacuum", "lock": "googlehome.k_lock", "garage": "googlehome.k_garage", "scene": "googlehome.k_scene", "cast": "googlehome.k_cast"}
COMMAND_LABELS = {"on": "googlehome.c_on", "off": "googlehome.c_off", "toggle": "googlehome.c_toggle", "level": "googlehome.c_level", "color": "googlehome.c_color", "temp": "googlehome.c_temp", "open": "googlehome.c_open", "close": "googlehome.c_close", "stop": "googlehome.c_stop", "lock": "googlehome.c_lock", "unlock": "googlehome.c_unlock", "start": "googlehome.c_start", "pause": "googlehome.c_pause", "dock": "googlehome.c_dock", "volume_up": "googlehome.c_volume_up", "volume_down": "googlehome.c_volume_down", "mute": "googlehome.c_mute", "channel_up": "googlehome.c_channel_up", "channel_down": "googlehome.c_channel_down", "mode": "googlehome.c_mode", "activate": "googlehome.c_activate"}
CAST_LABELS = {"toggle": "googlehome.m_toggle", "play": "googlehome.m_play", "pause": "googlehome.m_pause", "next": "googlehome.m_next", "previous": "googlehome.m_previous", "stop": "googlehome.m_stop", "mute": "googlehome.m_mute", "volume_up": "googlehome.m_volume_up", "volume_down": "googlehome.m_volume_down"}
NEST_LABELS = {"HEAT": "googlehome.n_heat", "COOL": "googlehome.n_cool", "HEATCOOL": "googlehome.n_heatcool", "OFF": "googlehome.n_off", "ECO": "googlehome.n_eco"}
GROUP_LABELS = {"audio": "googlehome.g_audio", "group": "googlehome.g_group", "cast": "googlehome.g_cast"}


HOME_ACTIONS = ["googlehome.device", "googlehome.room", "googlehome.media", "googlehome.set_volume", "googlehome.thermostat", "googlehome.thermostat_mode"]
# Lights, rooms and the assistant go through Google sign-in. Speakers work without it.
CLIENT = ["client_id", "client_secret"]


class GoogleError(Exception):
    pass


# Protocol buffers, just what the Assistant request and answer need

def varint(n):
    out = bytearray()
    while True:
        b, n = n & 0x7F, n >> 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def pb(num, value):
    if isinstance(value, (bool, int)):
        return varint(num << 3) + varint(int(value))
    value = value.encode() if isinstance(value, str) else value
    return varint(num << 3 | 2) + varint(len(value)) + value


def unpb(buf):
    out, i = {}, 0
    while i < len(buf):
        key = shift = 0
        while True:
            b = buf[i]
            i += 1
            key |= (b & 0x7F) << shift
            shift += 7
            if not b & 0x80:
                break
        num, wire = key >> 3, key & 7
        if wire == 0:
            value = shift = 0
            while True:
                b = buf[i]
                i += 1
                value |= (b & 0x7F) << shift
                shift += 7
                if not b & 0x80:
                    break
        elif wire == 2:
            size = shift = 0
            while True:
                b = buf[i]
                i += 1
                size |= (b & 0x7F) << shift
                shift += 7
                if not b & 0x80:
                    break
            value, i = bytes(buf[i:i + size]), i + size
        elif wire in (1, 5):
            size = 8 if wire == 1 else 4
            value, i = bytes(buf[i:i + size]), i + size
        else:
            raise ValueError("protobuf wire type")
        out.setdefault(num, []).append(value)
    return out


def assist_request(text, language, state=b""):
    dialog = (pb(1, state) if state else b"") + pb(2, language) + (b"" if state else pb(7, True))
    config = (pb(2, pb(1, 2) + pb(2, 24000) + pb(3, 100)) + pb(3, pb(1, "default") + pb(3, "default")) + pb(4, dialog)
              + pb(6, text) + pb(8, pb(1, 3)))
    return pb(1, config)


def frames(body):
    out, i = [], 0
    while i + 5 <= len(body):
        size = int.from_bytes(body[i + 1:i + 5], "big")
        out.append(body[i + 5:i + 5 + size])
        i += 5 + size
    return out


def answer_of(messages):
    text, page, state = "", b"", b""
    for m in messages:
        fields = unpb(m)
        for out in fields.get(5, []):
            d = unpb(out)
            text = (d.get(1) or [b""])[-1].decode("utf-8", "replace") or text
            state = (d.get(2) or [b""])[-1] or state
        for screen in fields.get(4, []):
            page = (unpb(screen).get(2) or [b""])[-1] or page
    return text.strip() or page_text(page.decode("utf-8", "replace")), state


def page_text(page):
    found = re.search(r'class="show_text_content"[^>]*>(.*?)</div>', page, re.S)
    body = found.group(1) if found else page
    body = re.sub(r"<(script|style|head)\b.*?</\1>", " ", body, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", body))).strip()[:400]


async def grpc(host, path, message, token, timeout=25):
    context = ssl.create_default_context(cafile=certifi.where())
    context.set_alpn_protocols(["h2"])
    reader, writer = await asyncio.wait_for(asyncio.open_connection(host, 443, ssl=context, server_hostname=host), 10)
    conn = h2.connection.H2Connection(h2.config.H2Configuration(client_side=True, header_encoding="utf-8"))
    conn.initiate_connection()
    sid = conn.get_next_available_stream_id()
    conn.send_headers(sid, [(":method", "POST"), (":scheme", "https"), (":authority", host), (":path", path),
                            ("content-type", "application/grpc"), ("te", "trailers"), ("authorization", f"Bearer {token}"),
                            ("grpc-timeout", f"{timeout}S")])
    conn.send_data(sid, b"\x00" + len(message).to_bytes(4, "big") + message, end_stream=True)
    headers, body, done = {}, bytearray(), False
    try:
        writer.write(conn.data_to_send())
        await writer.drain()
        while not done:
            data = await asyncio.wait_for(reader.read(65536), timeout)
            if not data:
                break
            for ev in conn.receive_data(data):
                if isinstance(ev, (h2.events.ResponseReceived, h2.events.TrailersReceived)):
                    headers.update(dict(ev.headers))
                elif isinstance(ev, h2.events.DataReceived):
                    body += ev.data
                    conn.acknowledge_received_data(ev.flow_controlled_length, ev.stream_id)
                elif isinstance(ev, h2.events.StreamEnded) and ev.stream_id == sid:
                    done = True
                elif isinstance(ev, (h2.events.StreamReset, h2.events.ConnectionTerminated)):
                    done = True
            writer.write(conn.data_to_send())
            await writer.drain()
    finally:
        writer.close()
    return headers, frames(bytes(body))


def slug(text):
    return re.sub(r"[^\w]+", "_", str(text).strip().lower()).strip("_")


def nearest(color):
    color = str(color or "").lower()
    if color in COLORS:
        return COLORS[color]
    m = re.fullmatch(r"#?([0-9a-f]{6})", color)
    if not m:
        return None
    rgb = [int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4)]
    return min(COLORS.items(), key=lambda kv: sum((int(kv[0][1 + i * 2:3 + i * 2], 16) - rgb[i]) ** 2 for i in range(3)))[1]


def kind_of(word):
    word = str(word or "").strip().lower()
    return next((kind for kind, words in KIND_WORDS.items() if word == kind or word in words), None)


def guess_kind(name):
    name = f" {str(name).lower()} "
    return next((kind for kind, words in KIND_WORDS.items() if any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", name) for w in words)), "light")


def parse_home(lines):
    if isinstance(lines, str):
        lines = lines.splitlines()
    rooms, things = {}, {}
    for line in list(lines or [])[:300]:
        text = str(line.get("value") if isinstance(line, dict) else line).strip()
        parts = [part.strip() for part in re.split(r"[/>]", text) if part.strip()]
        if not parts:
            continue
        room = parts[0] if len(parts) > 1 else ""
        name, kind = (parts[1], parts[2] if len(parts) > 2 else "") if room else (parts[0], "")
        m = re.fullmatch(r"(.*?)\s*[:=]\s*([^:=]+)", name)
        if not kind and m and kind_of(m.group(2)):
            name, kind = m.group(1), m.group(2)
        key = "d:" + slug(name)
        if key == "d:" or key in things:
            continue
        things[key] = {"name": name, "kind": kind_of(kind) or guess_kind(name), **({"room": slug(room)} if slug(room) else {})}
        if slug(room):
            rooms.setdefault(slug(room), {"name": room, "things": []})["things"].append(key)
    return {"rooms": rooms, "things": things}


def celsius(value, scale):
    return (float(value) - 32) * 5 / 9 if scale == "F" else float(value)


def shown(value, scale):
    if value is None:
        return None
    n = float(value) * 9 / 5 + 32 if scale == "F" else float(value)
    return round(n * 2) / 2


class CastListener:
    def __init__(self, plugin, uuid):
        self.plugin, self.uuid = plugin, uuid

    def new_cast_status(self, status):
        self.plugin._from_thread()

    def new_media_status(self, status):
        self.plugin._from_thread()

    def load_media_failed(self, item, error_code):
        pass

    def new_connection_status(self, status):
        self.plugin.online[self.uuid] = getattr(status, "status", "") == "CONNECTED"
        self.plugin._from_thread()


class GoogleHome(Plugin):
    id = "googlehome"
    opt_in = True
    always = True
    interval = 30
    private_storage = True
    name = "googlehome.name"
    description = "googlehome.description"
    setup_help = "googlehome.setup_help"
    icon = "home"
    settings = [
        field("speakers", "googlehome.find_speakers", kind="bool", default=True, help="googlehome.find_speakers_help"),
        field("client_id", "googlehome.client_id", help="googlehome.client_id_help"),
        field("client_secret", "googlehome.client_secret", kind="secret"),
        field("language", "googlehome.language", kind="select", default="auto", choices=LANGUAGES, help="googlehome.language_help"),
        field("home", "googlehome.home_list", kind="list", help="googlehome.home_list_help"),
        field("project", "googlehome.project", help="googlehome.project_help", advanced=True),
    ]
    widgets = [
        player("googlehome.player", "googlehome.player", icon="speaker",
               fields=[field("device", "googlehome.speaker", kind="remote", url="/p/googlehome/casts")], may=["googlehome.media", "googlehome.seek"]),
        dict(type="googlehome.speakers", may=["googlehome.media", "googlehome.set_volume"], label="googlehome.speakers", icon="speaker", w=4, h=4, fields=[
            field("devices", "googlehome.speakers_shown", kind="remote", url="/p/googlehome/casts", multi=True, help="googlehome.speakers_shown_help"),
        ]),
        dict(type="googlehome.device", needs=CLIENT, may=HOME_ACTIONS, label="googlehome.device", icon="lightbulb", w=2, h=2, fields=[
            field("device", "googlehome.device_name", help="googlehome.device_name_help"),
            field("kind", "googlehome.kind", kind="select", default="light", choices=[[k, KIND_LABELS[k]] for k in KINDS]),
            field("name", "googlehome.name_shown"),
            field("icon", "googlehome.icon", kind="icon"),
            field("dim", "googlehome.has_level", kind="bool", default=True),
            field("color", "googlehome.has_color", kind="bool", default=False),
            field("modes", "googlehome.modes", kind="list", help="googlehome.modes_help"),
        ]),
        dict(type="googlehome.room", needs=CLIENT, may=HOME_ACTIONS, label="googlehome.room", icon="sofa", w=4, h=4, fields=[
            field("room", "googlehome.room_name", help="googlehome.room_name_help"),
            field("name", "googlehome.name_shown"),
            field("devices", "googlehome.room_devices", kind="list", help="googlehome.room_devices_help"),
            field("color", "googlehome.has_color", kind="bool", default=False),
        ]),
        dict(type="googlehome.thermostat", needs=CLIENT, may=HOME_ACTIONS, label="googlehome.thermostat", icon="thermometer", w=4, h=2, fields=[
            field("nest", "googlehome.nest_thermostat", kind="remote", url="/p/googlehome/thermostats", help="googlehome.nest_thermostat_help"),
            field("device", "googlehome.device_name", help="googlehome.thermostat_name_help"),
            field("name", "googlehome.name_shown"),
            field("modes", "googlehome.modes", kind="list", help="googlehome.thermostat_modes_help"),
        ]),
        dict(type="googlehome.home", needs=CLIENT, may=HOME_ACTIONS, label="googlehome.whole_home", icon="home", w=8, h=4, fields=[
            field("rooms", "googlehome.rooms_shown", kind="remote", url="/p/googlehome/rooms", multi=True, help="googlehome.rooms_shown_help"),
        ]),
        dict(type="googlehome.lights", needs=CLIENT, may=HOME_ACTIONS, label="googlehome.lights_card", icon="lightbulb", w=4, h=4, fields=[
            field("area", "googlehome.room", kind="remote", url="/p/googlehome/rooms", help="googlehome.card_room_help"),
            field("things", "googlehome.lights_shown", kind="remote", url="/p/googlehome/things?kinds=light", multi=True, help="googlehome.shown_help"),
            field("name", "googlehome.name_shown"),
        ]),
        dict(type="googlehome.covers", needs=CLIENT, may=HOME_ACTIONS, label="googlehome.covers_card", icon="window", w=4, h=4, fields=[
            field("area", "googlehome.room", kind="remote", url="/p/googlehome/rooms", help="googlehome.card_room_help"),
            field("things", "googlehome.covers_shown", kind="remote", url="/p/googlehome/things?kinds=blind,garage", multi=True,
                  help="googlehome.shown_help"),
            field("name", "googlehome.name_shown"),
        ]),
        dict(type="googlehome.scenes", may=HOME_ACTIONS, label="googlehome.scenes_card", icon="star", w=4, h=2, fields=[
            field("things", "googlehome.scenes_shown", kind="remote", url="/p/googlehome/things?kinds=scene", multi=True,
                  help="googlehome.scenes_shown_help"),
        ]),
        dict(type="googlehome.remote", may=HOME_ACTIONS, label="googlehome.remote_card", icon="tv", w=4, h=4, fields=[
            field("thing", "googlehome.tv_or_speaker", kind="remote", url="/p/googlehome/things?kinds=tv,speaker,cast"),
            field("name", "googlehome.name_shown"),
        ]),
        dict(type="googlehome.assistant", needs=CLIENT, may=["googlehome.ask", "googlehome.broadcast"], label="googlehome.assistant", icon="chat", w=4, h=4, fields=[
            field("quick", "googlehome.quick_commands", kind="list", help="googlehome.quick_commands_help"),
            field("broadcast", "googlehome.show_broadcast", kind="bool", default=True),
        ]),
    ]
    presets = [
        button("googlehome.control_a_device", "lightbulb", "googlehome.device", command="toggle"),
        button("googlehome.speaker_play_pause", "play", "googlehome.media", command="toggle"),
        slider("googlehome.speaker_volume", "speaker", "googlehome.volume"),
    ]

    async def start(self):
        self.loop = asyncio.get_running_loop()
        self.oauth = await self.storage.get("oauth")
        self.remembered = await self.storage.get("devices", {})
        self.home = parse_home(self.config.get("home"))
        self.pending, self.lock, self.alock = set(), asyncio.Lock(), asyncio.Lock()
        self.casts, self.online, self.zc, self.browser = {}, {}, None, None
        self.timer = None
        self.problem = None
        self.nest, self.nest_at, self.nest_problem = {}, 0.0, None
        self.conversation, self.conversation_at = b"", 0.0
        self.jobs = set()
        self._publish()
        if self.config.get("speakers", True):
            await asyncio.to_thread(self._discover)

    async def stop(self):
        for job in self.jobs:
            job.cancel()
        await asyncio.to_thread(self._undiscover)

    async def configure(self):
        self.home = parse_home(self.config.get("home"))
        await asyncio.to_thread(self._undiscover)
        if self.config.get("speakers", True):
            await asyncio.to_thread(self._discover)
        self.nest_at = 0.0
        self.refresh()

    def status(self):
        lines = []
        if not self._client():
            lines.append(self.t("googlehome.add_a_client", uri=self._local("callback")))
        elif not self.oauth:
            lines.append(self.t("googlehome.sign_in_at", login=self._local("login"), uri=self._local("callback")))
        elif self.problem:
            lines.append(self.problem)
        if self.nest_problem:
            lines.append(self.nest_problem)
        return " ".join(lines) or None

    def _client(self):
        return bool(self.config.get("client_id") and self.config.get("client_secret"))

    def _local(self, name):
        return f"http://localhost:{self.host.settings['port']}/p/googlehome/{name}"

    def _language(self):
        chosen = self.config.get("language") or "auto"
        if chosen != "auto":
            return chosen
        return "fr-FR" if i18n.current() == "fr" else "en-US"

    # Google sign-in

    def _page(self, text, status=200):
        return web.Response(text=f'<!doctype html><meta charset="utf-8"><title>DashHub · Google Home</title>'
                                 f'<p style="font:16px/1.5 system-ui;max-width:640px;margin:40px auto">{html.escape(text)}</p>',
                            content_type="text/html", status=status)

    async def _login(self, req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        if not self._client():
            return self._page(self.t("googlehome.add_a_client", uri=self._local("callback")), 400)
        state = secrets.token_urlsafe(16)
        self.pending = {state}
        project = str(self.config.get("project") or "").strip()
        params = {"client_id": self.config["client_id"], "redirect_uri": self._local("callback"), "response_type": "code",
                  "access_type": "offline", "prompt": "consent", "state": state,
                  "scope": " ".join([SCOPE_ASSISTANT] + ([SCOPE_SDM] if project else []))}
        raise web.HTTPFound((PCM.format(project=project) if project else AUTH) + "?" + urlencode(params))

    async def _callback(self, req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        if req.query.get("state") not in self.pending:
            return self._page(self.t("googlehome.sign_in_expired"), 400)
        if not req.query.get("code"):
            return self._page(self.t("googlehome.sign_in_canceled"), 400)
        try:
            await self._grant(grant_type="authorization_code", code=req.query["code"], redirect_uri=self._local("callback"))
        except GoogleError as e:
            return self._page(str(e), 400)
        self.pending, self.problem, self.nest_at = set(), None, 0.0
        self._publish()
        self.refresh()
        return self._page(self.t("googlehome.signed_in_close_tab"))

    async def _logout(self, req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        self.oauth = None
        await self.storage.delete("oauth")
        self.nest = {}
        self._publish()
        return self._page(self.t("googlehome.signed_out_close_tab"))

    async def _grant(self, **form):
        try:
            async with self.http.post(TOKEN, data={**form, "client_id": self.config.get("client_id"),
                                                   "client_secret": self.config.get("client_secret")}) as r:
                status, body = r.status, await r.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            raise GoogleError(self.t("googlehome.google_isnt_answering")) from None
        if status != 200 or not isinstance(body, dict) or "access_token" not in body:
            if form["grant_type"] == "refresh_token" and status in (400, 401):
                self.oauth = None
                await self.storage.delete("oauth")
                raise GoogleError(self.t("googlehome.sign_in_again", login=self._local("login")))
            raise GoogleError(self.t("googlehome.google_refused", reason=str((body or {}).get("error") or status)))
        self.oauth = {"access": body["access_token"], "refresh": body.get("refresh_token") or (self.oauth or {}).get("refresh"),
                      "expires": time.time() + int(body.get("expires_in") or 3600), "scope": body.get("scope") or ""}
        await self.storage.set("oauth", self.oauth)

    async def _token(self, failed=None):
        if not self._client():
            raise GoogleError(self.t("googlehome.add_a_client", uri=self._local("callback")))
        async with self.lock:
            if not self.oauth:
                raise GoogleError(self.t("googlehome.sign_in_at", login=self._local("login"), uri=self._local("callback")))
            if self.oauth["access"] == failed or self.oauth["expires"] < time.time() + 120:
                await self._grant(grant_type="refresh_token", refresh_token=self.oauth["refresh"])
            return self.oauth["access"]

    # Google Assistant

    async def assist(self, text, follow=False):
        text = str(text or "").strip()
        if not text:
            raise ValueError(self.t("googlehome.write_a_command"))
        async with self.alock:
            state = self.conversation if follow and time.monotonic() - self.conversation_at < 120 else b""
            token = None
            for _ in range(2):
                token = await self._token(token)
                try:
                    headers, messages = await grpc(ASSISTANT, ASSIST, assist_request(text[:500], self._language(), state), token)
                except (OSError, asyncio.TimeoutError, h2.exceptions.ProtocolError):
                    raise GoogleError(self.t("googlehome.assistant_isnt_answering")) from None
                code = headers.get("grpc-status", "0" if messages else "")
                if code != "16":
                    break
            if code != "0":
                reason = unquote(headers.get("grpc-message", "")) or headers.get(":status", "?")
                key = {"16": "googlehome.sign_in_again", "7": "googlehome.enable_the_api", "8": "googlehome.too_many_requests",
                       "3": "googlehome.assistant_refused"}.get(code, "googlehome.assistant_refused")
                self.problem = self.t(key, login=self._local("login"), reason=reason[:200])
                raise GoogleError(self.problem)
            said, new_state = answer_of(messages)
            self.problem = None
            if follow:
                self.conversation, self.conversation_at = new_state, time.monotonic()
            return said

    def _phrase(self, key, name="", value=""):
        lang = "fr" if self._language().startswith("fr") else "en"
        return PHRASES[lang][key].format(name=str(name).strip(), value=str(value).strip())

    def _color_name(self, color):
        names = nearest(color)
        if names is None:
            raise ValueError(self.t("googlehome.pick_a_color"))
        return names[1 if self._language().startswith("fr") else 0]

    @action("ask", "googlehome.ask_google", icon="chat", fields=[
        field("text", "googlehome.command", help="googlehome.command_help"),
    ])
    async def ask(self, text=""):
        said = await self.assist(text, follow=True)
        self.record("chat", str(text).strip(), said or self.t("googlehome.done"), banner=False)

    @action("broadcast", "googlehome.broadcast_a_message", icon="megaphone", fields=[
        field("message", "googlehome.message", kind="textarea"),
    ])
    async def broadcast(self, message=""):
        if not str(message).strip():
            raise ValueError(self.t("googlehome.write_a_message"))
        await self.assist(self._phrase("broadcast", value=str(message).strip()))
        self.record("megaphone", self.t("googlehome.broadcasted"), str(message).strip(), banner=False)

    @action("device", "googlehome.control_a_device", icon="lightbulb", fields=[
        field("device", "googlehome.device_name", help="googlehome.device_name_help"),
        field("command", "googlehome.what_to_do", kind="select", default="toggle", choices=[[c, COMMAND_LABELS[c]] for c in COMMANDS]),
        field("value", "googlehome.value", help="googlehome.value_help"),
    ])
    async def device(self, device="", command="toggle", value=""):
        name = str(device or "").strip()
        if not name:
            raise ValueError(self.t("googlehome.write_a_device_name"))
        if command not in COMMANDS:
            raise ValueError(self.t("googlehome.pick_a_command"))
        known = self.remembered.get(slug(name), {})
        if command == "toggle" and known.get("open") is not None and "on" not in known:
            command = "close" if known["open"] else "open"
        elif command == "toggle":
            command = "off" if known.get("on") else "on"
        value = str(value or "").strip()
        if command == "level":
            if not re.fullmatch(r"\d+(\.\d+)?", value):
                raise ValueError(self.t("googlehome.write_a_level"))
            value = str(max(0, min(100, round(float(value)))))
        elif command == "temp" and not re.fullmatch(r"-?\d+([.,]\d+)?", value):
            raise ValueError(self.t("googlehome.write_a_temperature"))
        said = await self.assist(self._phrase(command, name, self._color_name(value) if command == "color" else value))
        self._remember(slug(name), name, command, value, said)

    @action("room", "googlehome.control_a_room", icon="sofa", fields=[
        field("room", "googlehome.room_name", help="googlehome.room_name_help"),
        field("command", "googlehome.what_to_do", kind="select", default="toggle",
              choices=[["toggle", "googlehome.c_toggle"], ["on", "googlehome.c_on"], ["off", "googlehome.c_off"],
                       ["level", "googlehome.c_level"], ["color", "googlehome.c_color"]]),
        field("value", "googlehome.value", help="googlehome.value_help"),
    ])
    async def room(self, room="", command="toggle", value=""):
        name = str(room or "").strip()
        if not name:
            raise ValueError(self.t("googlehome.write_a_room_name"))
        key = "room_" + slug(name)
        if command == "toggle":
            command = "off" if self.remembered.get(key, {}).get("on") else "on"
        if command == "level" and not re.fullmatch(r"\d+(\.\d+)?", str(value).strip()):
            raise ValueError(self.t("googlehome.write_a_level"))
        if command not in ("on", "off", "level", "color"):
            raise ValueError(self.t("googlehome.pick_a_command"))
        shown_value = self._color_name(value) if command == "color" else str(value).strip()
        said = await self.assist(self._phrase(f"room_{command}", name, shown_value))
        self._remember(key, name, command, str(value).strip(), said)

    def _remember(self, key, name, command, value, said):
        d = dict(self.remembered.get(key, {}), name=name)
        if command in REMEMBER:
            field_name, on = REMEMBER[command]
            d[field_name] = on
        elif command == "level":
            d.update(level=int(value), on=int(value) > 0)
        elif command == "color":
            d.update(color=value, on=True)
        elif command == "temp":
            d["temp"] = float(value.replace(",", "."))
        elif command == "mode":
            d["mode"] = value
        elif command == "mute":
            d["muted"] = not d.get("muted")
        d.update(at=time.time(), said=said[:200])
        self.remembered[key] = d
        self._spawn(self.storage.set("devices", self.remembered))
        self._publish()

    # Speakers and screens on the network (Google Cast)

    def _discover(self):
        import zeroconf
        from pychromecast.discovery import CastBrowser, SimpleCastListener
        self.zc = zeroconf.Zeroconf()
        self.browser = CastBrowser(SimpleCastListener(self._cast_found, self._cast_lost, self._cast_found), self.zc)
        self.browser.start_discovery()

    def _undiscover(self):
        if self.browser:
            self.browser.stop_discovery()
        for cc in list(self.casts.values()):
            try:
                cc.disconnect(timeout=0)
            except Exception:
                pass
        if self.zc:
            self.zc.close()
        self.casts, self.online, self.browser, self.zc = {}, {}, None, None
        if hasattr(self, "loop"):
            self._from_thread()

    def _cast_found(self, uuid, _service):
        import pychromecast
        key = str(uuid)
        info = self.browser.devices.get(uuid) if self.browser else None
        if info is None or key in self.casts:
            return
        try:
            cc = pychromecast.get_chromecast_from_cast_info(info, self.zc, tries=None, retry_wait=10, timeout=10)
        except Exception as e:
            print(f"googlehome: {type(e).__name__}", flush=True)
            return
        listener = CastListener(self, key)
        cc.register_status_listener(listener)
        cc.media_controller.register_status_listener(listener)
        cc.register_connection_listener(listener)
        self.casts[key] = cc
        cc.start()
        self._from_thread()

    def _cast_lost(self, uuid, _service, _info):
        cc = self.casts.pop(str(uuid), None)
        if cc:
            try:
                cc.disconnect(timeout=0)
            except Exception:
                pass
        self._from_thread()

    def _from_thread(self):
        try:
            self.loop.call_soon_threadsafe(self._later)
        except RuntimeError:
            pass

    def _later(self):
        if self.timer is None:
            self.timer = self.loop.call_later(0.3, self._flush)

    def _flush(self):
        self.timer = None
        self._publish()

    def _cast_record(self, key, cc):
        st, ms = cc.status, cc.media_controller.status
        hub = getattr(st, "app_id", None) == DASHCAST
        playing = not hub and ms.player_state in ("PLAYING", "BUFFERING")
        has = not hub and bool(ms.title or ms.content_id) and ms.player_state not in ("IDLE", "UNKNOWN")
        at = getattr(ms.last_updated, "timestamp", None)
        kind = {"audio": "speaker", "group": "group"}.get(cc.cast_type, "screen")
        return {k: v for k, v in {
            "name": cc.name, "model": cc.model_name, "kind": kind, "online": self.online.get(key, True),
            "volume": round(st.volume_level, 3) if st and st.volume_level is not None else None,
            "muted": bool(st and st.volume_muted), "app": None if hub or not st else st.display_name, "hub": hub,
            "has": has, "playing": playing, "title": ms.title if has else None,
            "artist": (ms.artist or ms.album_artist or (ms.media_metadata or {}).get("subtitle")) if has else None,
            "album": ms.album_name if has else None, "art": ms.images[0].url if has and ms.images else None,
            "pos": round(ms.current_time or 0, 1) if has else None, "dur": ms.duration if has else None,
            "at": round(at(), 2) if has and at else None,
            "can_seek": bool(has and ms.supports_seek), "can_skip": bool(has and ms.supports_queue_next),
        }.items() if v is not None}

    def _cast(self, device):
        cc = self.casts.get(str(device or ""))
        if not device:
            raise ValueError(self.t("googlehome.pick_a_speaker"))
        if cc is None:
            raise ValueError(self.t("googlehome.speaker_not_found"))
        return cc

    @action("media", "googlehome.control_a_speaker", icon="speaker", fields=[
        field("device", "googlehome.speaker", kind="remote", url="/p/googlehome/casts"),
        field("command", "googlehome.what_to_do", kind="select", default="toggle", choices=[[c, CAST_LABELS[c]] for c in CAST_COMMANDS]),
    ])
    async def media(self, device="", command="toggle"):
        cc = self._cast(device)
        mc, st = cc.media_controller, cc.status
        if command not in CAST_COMMANDS:
            raise ValueError(self.t("googlehome.pick_a_command"))
        if command in ("toggle", "play", "pause", "next", "previous", "stop") and getattr(st, "app_id", None) == DASHCAST:
            raise ValueError(self.t("googlehome.this_screen_shows_dashhub"))
        playing = mc.status.player_state in ("PLAYING", "BUFFERING")
        run = {"toggle": mc.pause if playing else mc.play, "play": mc.play, "pause": mc.pause, "next": mc.queue_next,
               "previous": mc.queue_prev, "stop": mc.stop, "mute": lambda: cc.set_volume_muted(not (st and st.volume_muted)),
               "volume_up": lambda: cc.volume_up(0.05), "volume_down": lambda: cc.volume_down(0.05)}[command]
        await self._blocking(run)

    async def _blocking(self, fn):
        try:
            await asyncio.wait_for(asyncio.to_thread(fn), 10)
        except asyncio.TimeoutError:
            raise RuntimeError(self.t("googlehome.speaker_isnt_answering")) from None
        except Exception as e:
            if isinstance(e, (ValueError, RuntimeError)) and str(e).startswith("googlehome"):
                raise
            raise RuntimeError(self.t("googlehome.speaker_refused", reason=type(e).__name__)) from None

    @control("volume", "googlehome.volume_of_a_speaker", icon="speaker", value="googlehome_casts.{device}.volume",
             muted="googlehome_casts.{device}.muted", tap="googlehome.mute",
             fields=[field("device", "googlehome.speaker", kind="remote", url="/p/googlehome/casts")])
    async def volume(self, value=0, device=""):
        cc = self._cast(device)
        await self._blocking(lambda: cc.set_volume(max(0.0, min(1.0, float(value)))))

    @action("set_volume", "googlehome.volume_of_a_speaker", icon="speaker", hidden=True,
            fields=[field("device", "googlehome.speaker"), field("percent", "googlehome.volume")])
    async def set_volume(self, device="", percent=0):
        await self.volume(float(percent) / 100, device)

    @action("mute", "googlehome.mute_a_speaker", icon="volume-off", hidden=True, fields=[field("device", "googlehome.speaker")])
    async def mute(self, device=""):
        await self.media(device, "mute")

    @action("seek", "googlehome.go_to_a_position", hidden=True, fields=[field("device", "googlehome.speaker"), field("pos", "googlehome.position")])
    async def seek(self, device="", pos=0):
        cc = self._cast(device)
        await self._blocking(lambda: cc.media_controller.seek(max(0.0, float(pos))))

    @action("play_url", "googlehome.play_an_address", icon="play", fields=[
        field("device", "googlehome.speaker", kind="remote", url="/p/googlehome/casts"),
        field("url", "googlehome.address", help="googlehome.address_help"),
        field("kind", "googlehome.media_kind", kind="select", default="audio/mpeg",
              choices=[["audio/mpeg", "googlehome.audio"], ["video/mp4", "googlehome.video"], ["image/jpeg", "googlehome.picture"]]),
    ])
    async def play_url(self, device="", url="", kind="audio/mpeg"):
        cc = self._cast(device)
        if not re.fullmatch(r"https?://\S+", str(url or "").strip()):
            raise ValueError(self.t("googlehome.write_an_address"))
        if getattr(cc.status, "app_id", None) == DASHCAST:
            raise ValueError(self.t("googlehome.this_screen_shows_dashhub"))
        await self._blocking(lambda: cc.media_controller.play_media(str(url).strip(), kind))

    def speakers(self):
        return [{"value": key, "label": cc.name, "icon": "tv" if cc.cast_type == "cast" else "speaker"} for key, cc in self.casts.items()]

    async def play_sound(self, speaker, url):
        cc = self._cast(speaker)
        if getattr(cc.status, "app_id", None) == DASHCAST:
            # Playing through Cast would close DashHub on this screen, so the hub page plays it instead.
            self.host.publish("sound", {"url": url}, ips=[cc.cast_info.host])
            return
        await self.play_url(speaker, url, "audio/wav" if url.endswith(".wav") else "audio/mpeg")

    # Nest thermostats (Device Access)

    async def poll(self):
        project = str(self.config.get("project") or "").strip()
        if not project or not self.oauth or SCOPE_SDM not in (self.oauth or {}).get("scope", SCOPE_SDM):
            self.nest, self.nest_problem = {}, None
        elif time.monotonic() - self.nest_at > SDM_EVERY:
            self.nest_at = time.monotonic()
            try:
                body = await self._sdm("GET", f"/enterprises/{project}/devices")
                self.nest = {d["name"].rsplit("/", 1)[-1]: self._nest_record(d) for d in (body or {}).get("devices") or [] if d.get("name")}
                self.nest_problem = None
            except GoogleError as e:
                self.nest_problem = str(e)
        self._publish()

    async def _sdm(self, method, path, **kw):
        token = None
        for _ in range(2):
            token = await self._token(token)
            try:
                async with self.http.request(method, SDM + path, headers={"Authorization": f"Bearer {token}"}, **kw) as r:
                    status, body = r.status, await r.json(content_type=None)
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
                raise GoogleError(self.t("googlehome.nest_isnt_answering")) from None
            if status != 401:
                break
        if status >= 400:
            reason = ((body or {}).get("error") or {}).get("message") if isinstance(body, dict) else None
            raise GoogleError(self.t("googlehome.nest_refused", reason=str(reason or status)[:200]))
        return body

    @staticmethod
    def _nest_record(d):
        traits = d.get("traits") or {}

        def tr(name):
            return traits.get(f"sdm.devices.traits.{name}") or {}

        scale = "F" if tr("Settings").get("temperatureScale") == "FAHRENHEIT" else "C"
        setpoint = tr("ThermostatTemperatureSetpoint")
        eco = tr("ThermostatEco")
        mode = tr("ThermostatMode").get("mode")
        on_eco = eco.get("mode") == "MANUAL_ECO"
        heat, cool = setpoint.get("heatCelsius"), setpoint.get("coolCelsius")
        if on_eco:
            heat, cool = eco.get("heatCelsius"), eco.get("coolCelsius")
        target = cool if mode == "COOL" else heat
        rooms = [r.get("displayName") for r in d.get("parentRelations") or [] if r.get("displayName")]
        out = {"name": tr("Info").get("customName") or (rooms[0] if rooms else None) or d.get("type", "").rsplit(".", 1)[-1].title(),
               "room": rooms[0] if rooms else None, "type": d.get("type", "").rsplit(".", 1)[-1].lower(), "scale": scale,
               "temp": shown(tr("Temperature").get("ambientTemperatureCelsius"), scale),
               "humidity": tr("Humidity").get("ambientHumidityPercent"), "mode": "ECO" if on_eco else mode,
               "modes": [m for m in tr("ThermostatMode").get("availableModes") or []] + (["ECO"] if eco.get("availableModes") else []),
               "target": shown(target, scale), "low": shown(heat, scale) if mode == "HEATCOOL" else None,
               "high": shown(cool, scale) if mode == "HEATCOOL" else None, "hvac": tr("ThermostatHvac").get("status"),
               "online": tr("Connectivity").get("status", "ONLINE") == "ONLINE"}
        return {k: v for k, v in out.items() if v is not None}

    def _thermostat(self, nest):
        project = str(self.config.get("project") or "").strip()
        r = self.nest.get(str(nest or ""))
        if not project or r is None or r.get("type") != "thermostat":
            raise ValueError(self.t("googlehome.pick_a_nest_thermostat"))
        return f"/enterprises/{project}/devices/{nest}:executeCommand", r

    @action("thermostat", "googlehome.set_a_temperature", icon="thermometer", fields=[
        field("nest", "googlehome.nest_thermostat", kind="remote", url="/p/googlehome/thermostats"),
        field("kind", "googlehome.how", kind="select", default="set", choices=[["set", "googlehome.set_to"], ["step", "googlehome.change_by"]]),
        field("value", "googlehome.degrees", kind="number", default=20),
    ])
    async def thermostat(self, nest="", kind="set", value=20):
        path, r = self._thermostat(nest)
        if r.get("mode") in ("OFF", "ECO", None):
            raise ValueError(self.t("googlehome.turn_heating_on_first"))
        scale = r["scale"]
        try:
            value = float(value)
        except (TypeError, ValueError):
            raise ValueError(self.t("googlehome.write_a_temperature")) from None
        if r["mode"] == "HEATCOOL":
            low, high = r.get("low") or 18, r.get("high") or 24
            shift = value if kind == "step" else value - (low + high) / 2
            low, high = low + shift, high + shift
            body = {"command": "sdm.devices.commands.ThermostatTemperatureSetpoint.SetRange",
                    "params": {"heatCelsius": round(celsius(low, scale), 1), "coolCelsius": round(celsius(high, scale), 1)}}
            r.update(low=low, high=high)
        else:
            wanted = value + (r.get("target") or 0) if kind == "step" else value
            which = "Cool" if r["mode"] == "COOL" else "Heat"
            body = {"command": f"sdm.devices.commands.ThermostatTemperatureSetpoint.Set{which}",
                    "params": {f"{which.lower()}Celsius": round(celsius(wanted, scale), 1)}}
            r["target"] = round(wanted * 2) / 2
        await self._sdm("POST", path, json=body)
        self._publish()

    @action("thermostat_mode", "googlehome.change_the_heating_mode", icon="thermometer", fields=[
        field("nest", "googlehome.nest_thermostat", kind="remote", url="/p/googlehome/thermostats"),
        field("mode", "googlehome.mode", kind="select", default="HEAT", choices=list(NEST_LABELS.items())),
    ])
    async def thermostat_mode(self, nest="", mode="HEAT"):
        path, r = self._thermostat(nest)
        if mode not in r.get("modes", []):
            raise ValueError(self.t("googlehome.mode_not_available"))
        if mode == "ECO":
            await self._sdm("POST", path, json={"command": "sdm.devices.commands.ThermostatEco.SetMode", "params": {"mode": "MANUAL_ECO"}})
        else:
            if r.get("mode") == "ECO":
                await self._sdm("POST", path, json={"command": "sdm.devices.commands.ThermostatEco.SetMode", "params": {"mode": "OFF"}})
            await self._sdm("POST", path, json={"command": "sdm.devices.commands.ThermostatMode.SetMode", "params": {"mode": mode}})
        r["mode"] = mode
        self.nest_at = time.monotonic() - SDM_EVERY + 3
        self._publish()

    # Routes and state

    def routes(self):
        return [("GET", "login", self._login), ("GET", "callback", self._callback), ("GET", "logout", self._logout),
                ("GET", "casts", self._casts_route), ("GET", "thermostats", self._thermostats_route), ("GET", "things", self._things_route),
                ("GET", "rooms", self._rooms_route)]

    def _rooms(self):
        rooms = {key: r["name"] for key, r in self.home["rooms"].items()}
        for r in self.nest.values():
            if r.get("type") == "thermostat" and r.get("room"):
                rooms.setdefault(slug(r["room"]), r["room"])
        return rooms

    async def _rooms_route(self, _):
        return web.json_response([{"value": key, "label": name, "icon": "sofa"} for key, name in sorted(self._rooms().items(), key=lambda x: x[1].lower())])

    async def _things_route(self, req):
        kinds = set(filter(None, req.query.get("kinds", "").split(",")))
        rooms = self._rooms()
        source = {"d": self.t("googlehome.src_assistant"), "c": self.t("googlehome.src_cast"), "n": self.t("googlehome.src_nest")}
        rows = [(key, t["name"], t["kind"], rooms.get(t.get("room"))) for key, t in self.home["things"].items()]
        rows += [(f"c:{key}", cc.name or key, "cast", None) for key, cc in self.casts.items()]
        rows += [(f"n:{key}", r["name"], "thermostat", r.get("room")) for key, r in self.nest.items() if r.get("type") == "thermostat"]
        return web.json_response([{"value": key, "label": name, "group": f"{source[key[0]]} · {room or self.t(KIND_LABELS[kind])}"}
                                  for key, name, kind, room in rows if not kinds or kind in kinds])

    async def _casts_route(self, _):
        rows = sorted(((cc.cast_type or "", cc.name or key, key) for key, cc in self.casts.items()), key=lambda x: (x[0], x[1].lower()))
        icons = {"audio": "speaker", "group": "group"}
        return web.json_response([{"value": key, "label": name, "icon": icons.get(kind, "tv"), "group": self.t(GROUP_LABELS.get(kind, GROUP_LABELS["cast"]))}
                                  for kind, name, key in rows])

    async def _thermostats_route(self, _):
        if self.oauth and self.config.get("project") and not self.nest:
            self.nest_at = 0.0
            await self.poll()
        return web.json_response([{"value": key, "label": r["name"], "icon": "thermometer", "group": r.get("room")}
                                  for key, r in self.nest.items() if r.get("type") == "thermostat"])

    def _publish(self):
        casts = {}
        for key, cc in list(self.casts.items()):
            try:
                casts[key] = self._cast_record(key, cc)
            except Exception:
                continue
        self.publish({
            "signed_in": bool(self.oauth), "client": self._client(), "language": self._language(),
            "speakers": len(casts), "playing": sum(1 for c in casts.values() if c.get("playing")), "problem": self.problem,
        })
        self.publish(casts, part="casts")
        self.publish(self.remembered, part="devices")
        self.publish(self.nest, part="nest")
        self.publish(self.home, part="home")

    def _spawn(self, job):
        task = asyncio.create_task(job)
        self.jobs.add(task)
        task.add_done_callback(self.jobs.discard)

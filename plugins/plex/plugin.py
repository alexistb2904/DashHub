import asyncio
import ipaddress
import itertools
import time
from urllib.parse import quote, urlsplit

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, button, field, player, read_capped

LOCAL = {"127.0.0.1", "::1"}
BAD = (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, TypeError, AttributeError, LookupError)
MAX_ART = 2 << 20
ART_TYPES = ("image/jpeg", "image/png", "image/webp")
COMMANDS = {"play_pause": None, "play": "play", "pause": "pause", "next": "skipNext", "previous": "skipPrevious", "stop": "stop"}
COMMAND_CHOICES = [["play_pause", "plex.play_or_pause"], ["next", "plex.next"], ["previous", "plex.previous"], ["stop", "plex.stop"]]
PLAYER = field("player", "plex.player_device", kind="remote", url="/p/plex/players", custom=True, help="plex.player_device_help")
CLIENT_ID = "dashhub"


class PlexError(Exception):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


def server_url(text):
    text = str(text or "").strip().rstrip("/")
    try:
        parts = urlsplit(text)
    except ValueError:
        return ""
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.query or parts.fragment:
        return ""
    if parts.scheme == "http":
        try:
            ip = ipaddress.ip_address(parts.hostname)
        except ValueError:
            return text
        if not (ip.is_private or ip.is_loopback or ip.is_link_local):
            return ""
    return text


def clean(text, limit=200):
    text = "".join(c for c in str(text or "") if c.isprintable()).strip()
    return text[:limit].rstrip()


def seconds(ms):
    return round(ms / 1000, 1) if isinstance(ms, (int, float)) and not isinstance(ms, bool) and ms >= 0 else 0


def media_of(node, at, controllable):
    who = node.get("Player") if isinstance(node.get("Player"), dict) else {}
    pid = clean(who.get("machineIdentifier"), 100)
    if not pid:
        return None
    kind = str(node.get("type") or "")
    title = clean(node.get("title"))
    if kind == "episode":
        number = "S{} · E{}".format(node.get("parentIndex", "?"), node.get("index", "?"))
        title, artist = clean(node.get("grandparentTitle")) or title, f"{number} · {title}" if title else number
    elif kind == "track":
        artist = clean(node.get("originalTitle") or node.get("grandparentTitle"))
    else:
        artist = str(node.get("year") or "")
    thumb = next((t for t in (node.get("grandparentThumb") if kind == "episode" else None, node.get("thumb"), node.get("parentThumb"))
                  if isinstance(t, str) and t.startswith("/")), "")
    return pid, {
        "has": True, "title": title, "artist": artist, "music": kind == "track", "playing": who.get("state") == "playing",
        "pos": seconds(node.get("viewOffset")), "dur": seconds(node.get("duration")), "at": at, "key": clean(node.get("ratingKey"), 40),
        "art": bool(thumb), "control": pid in controllable, "can": {"prev": pid in controllable, "next": pid in controllable, "seek": pid in controllable},
        "name": clean(who.get("title"), 60) or clean(who.get("product"), 60), "thumb": thumb,
    }


class Plex(Plugin):
    id = "plex"
    scope = "network"
    name = "plex.name"
    description = "plex.description"
    icon = "plex"
    opt_in = True
    setup_help = "plex.token_help"
    on_demand = True
    interval = 5
    settings = [
        field("url", "plex.address", setup=True, default="http://localhost:32400", help="plex.address_help"),
        field("token", "plex.token", kind="secret", required=True, help="plex.token_help"),
    ]
    widgets = [player("plex.player", "plex.player", icon="film", fields=[PLAYER], may=["plex.command", "plex.seek"])]
    presets = [button("plex.play_or_pause_plex", "play", "plex.command", icon_on="pause", command="play_pause", player="")]

    stream_deck_support = {"plex.player": "keys"}

    async def start(self):
        self.problem = "setup"
        self.players = {}
        self.clients = {}
        self.seen_names = {}
        self.commands = itertools.count(1)
        self.cache = {}
        self._publish()

    async def configure(self):
        self.cache.clear()

    def status(self):
        if self.problem == "ready":
            return None
        return self.t({
            "setup": "plex.enter_the_address_and_token", "address": "plex.check_the_address", "insecure": "plex.use_https",
            "auth": "plex.token_refused", "redirect": "plex.server_redirects", "not_plex": "plex.not_a_plex_server",
        }.get(self.problem, "plex.isnt_answering"))

    def _base(self):
        text = str(self.config.get("url") or "").strip()
        base = server_url(text)
        if not base:
            raise PlexError("insecure" if text.startswith("http://") and urlsplit(text).hostname else "address" if text else "setup")
        token = str(self.config.get("token") or "").strip()
        if not token:
            raise PlexError("setup")
        if not token.replace("-", "").replace("_", "").isalnum() or len(token) > 128:
            raise PlexError("auth")
        return base, token

    async def _call(self, path, params=None, target=None, raw=False):
        base, token = self._base()
        headers = {"X-Plex-Token": token, "X-Plex-Client-Identifier": CLIENT_ID, "X-Plex-Product": "DashHub",
                   "Accept": "image/*" if raw else "application/json"}
        if target:
            headers["X-Plex-Target-Client-Identifier"] = target
        try:
            async with self.http.get(base + path, params=params, headers=headers, allow_redirects=False) as r:
                if r.status in (401, 403):
                    raise PlexError("auth")
                if 300 <= r.status < 400:
                    raise PlexError("redirect")
                if r.status >= 400:
                    raise PlexError("missing" if r.status == 404 else "server")
                if raw:
                    kind = r.headers.get("Content-Type", "").split(";")[0].strip().lower()
                    body = await read_capped(r, MAX_ART)
                    if kind not in ART_TYPES or len(body) > MAX_ART:
                        raise PlexError("server")
                    return body, kind
                if target:
                    return None
                try:
                    data = await r.json(content_type=None)
                except ValueError:
                    raise PlexError("not_plex") from None
                if not isinstance(data, dict) or not isinstance(data.get("MediaContainer"), dict):
                    raise PlexError("not_plex")
                return data["MediaContainer"]
        except PlexError:
            raise
        except BAD:
            raise PlexError("off") from None

    async def poll(self):
        try:
            sessions = await self._call("/status/sessions")
            clients = await self._call("/clients")
            self.clients = {pid: clean(c.get("name"), 60) or pid for c in clients.get("Server") or [] if isinstance(c, dict)
                            and (pid := clean(c.get("machineIdentifier"), 100)) and "playback" in str(c.get("protocolCapabilities") or "playback")}
            self._read(sessions.get("Metadata") or [])
            self.problem = "ready"
        except PlexError as e:
            self.problem = e.kind
            self.players = {}
        self._publish()

    def _read(self, nodes):
        now = round(time.time(), 1)
        players = {}
        for node in nodes:
            found = media_of(node, now, self.clients) if isinstance(node, dict) else None
            if not found:
                continue
            pid, m = found
            before = self.players.get(pid)
            # keep the last position while the new one matches what the screens already compute, so nothing is resent
            if before and before["key"] == m["key"] and before["playing"] == m["playing"]:
                guess = before["pos"] + (now - before["at"] if m["playing"] else 0)
                if abs(guess - m["pos"]) < 3:
                    m.update(pos=before["pos"], at=before["at"])
            players[pid] = m
            self.seen_names[pid] = m["name"]
        self.players = players

    def _publish(self):
        first = next((m for m in self.players.values() if m["playing"]), next(iter(self.players.values()), None))
        self.publish({"connected": self.problem == "ready", "problem": "" if self.problem == "ready" else self.problem,
                      "playing": any(m["playing"] for m in self.players.values()), "count": len(self.players),
                      "title": first["title"] if first else ""})
        self.publish({pid: {k: v for k, v in m.items() if k not in ("name", "thumb")} for pid, m in self.players.items()}, part="players")

    def stream_deck(self, w, wide, high):
        players = self.host.state.get("plex_players") or {}
        pid = w.get("player") or next((k for k, x in players.items() if x.get("playing")), next(iter(players), ""))
        m = players.get(pid) or {}
        url = f"http://127.0.0.1:{self.host.settings['port']}/p/plex/art?player={quote(pid, safe='')}&k={quote(m.get('key') or '', safe='')}" if m.get("art") else ""
        if not m.get("title"):
            return keyart.away("film")

        def go(command, icon):
            ok = m.get("control") is not False
            return {"t": "icon", "icon": icon, "off": not ok, "do": [{"do": "plex.command", "player": pid, "command": command}] if ok else None}

        return keyart.player(w, wide, high, m, keyart.image(url), "film", go("play_pause", "pause" if m.get("playing") else "play"), go("previous", "prev"), go("next", "next"))

    def routes(self):
        return [("GET", "players", self._players_route), ("GET", "art", self._art)]

    async def _players_route(self, req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        names = {**self.seen_names, **self.clients}
        return web.json_response([{"value": "", "label": self.t("plex.whatever_plays")}] +
                                 [{"value": pid, "label": name, "icon": "tv"} for pid, name in names.items()])

    async def _art(self, req):
        m = self.players.get(req.query.get("player", ""))
        if not m or not m["thumb"]:
            raise web.HTTPNotFound()
        key = (m["thumb"], m["key"])
        if key not in self.cache:
            try:
                body = await self._call("/photo/:/transcode", {"url": m["thumb"], "width": 600, "height": 600, "minSize": 1, "upscale": 1}, raw=True)
            except PlexError:
                raise web.HTTPNotFound() from None
            current = {(p["thumb"], p["key"]) for p in self.players.values()}
            self.cache = {k: v for k, v in self.cache.items() if k in current}
            if len(self.cache) >= 32:
                self.cache.pop(next(iter(self.cache)))
            self.cache[key] = body
        body, kind = self.cache[key]
        return web.Response(body=body, content_type=kind, headers={"Cache-Control": "private, max-age=86400"})

    def _pick(self, player):
        player = str(player or "").strip()
        if not player:
            player = next((p for p, m in self.players.items() if m["control"] and m["playing"]), None) or \
                next((p for p, m in self.players.items() if m["control"]), None)
            if not player:
                raise RuntimeError(self.t("plex.nothing_to_control"))
        if player not in self.clients:
            raise RuntimeError(self.t("plex.cant_control_this_player"))
        return player

    async def _send(self, player, command, **params):
        m = self.players.get(player) or {}
        try:
            await self._call(f"/player/playback/{command}", {**params, "type": "music" if m.get("music") else "video",
                                                              "commandID": next(self.commands)}, target=player)
        except PlexError as e:
            raise RuntimeError(self.t({"auth": "plex.token_refused", "off": "plex.isnt_answering"}.get(e.kind, "plex.player_refused"))) from None

    @action("command", "plex.control_playback", icon="play", icon_on="pause", active="plex.playing", fields=[
        field("command", "plex.what_to_do", kind="select", default="play_pause", choices=COMMAND_CHOICES),
        PLAYER,
    ])
    async def command(self, command="play_pause", player=""):
        if command not in COMMANDS:
            raise RuntimeError(self.t("plex.player_refused"))
        pid = self._pick(player)
        m = self.players.get(pid)
        verb = COMMANDS[command] or ("pause" if m and m["playing"] else "play")
        await self._send(pid, verb)
        if m and verb in ("play", "pause"):
            m["playing"] = verb == "play"
            self._publish()
        self.refresh()

    @action("seek", "plex.go_to_a_position", hidden=True, fields=[PLAYER, field("pos", "plex.go_to_a_position", kind="number", default=0)])
    async def seek(self, player="", pos=0):
        pid = self._pick(player)
        await self._send(pid, "seekTo", offset=round(max(float(pos or 0), 0) * 1000))
        self.refresh()

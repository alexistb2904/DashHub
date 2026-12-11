import asyncio
import base64
import hashlib
import html
import json
import math
import re
import secrets
import time
import webbrowser
from urllib.parse import urlencode

import aiohttp
from aiohttp import web

from dashhub.api import Plugin, action, button, control, field, player, slider
from dashhub.paths import read_json, write_json

API = "https://api.spotify.com/v1"
ACCOUNTS = "https://accounts.spotify.com"
SCOPES = " ".join([
    "user-read-playback-state", "user-modify-playback-state",
    "user-library-read", "user-library-modify",
    "playlist-read-private", "playlist-modify-public", "playlist-modify-private",
    "user-follow-read", "user-follow-modify", "user-top-read", "user-read-recently-played",
])
LOCAL = {"127.0.0.1", "::1"}
CLIENT_ID = re.compile(r"[0-9a-f]{32}")
REPEAT = {"off": "context", "context": "track", "track": "off"}
HELD = ("quota", "rate", "offline")
LOOKED = 75
MESSAGES = {
    "setup": "spotify.create_an_app",
    "signed_out": "spotify.open_login_to_sign_in",
    "scope": "spotify.reconnect_for_new_features",
    "offline": "spotify.spotify_isnt_answering",
    "rate": "spotify.spotify_asks_to_slow_down",
    "quota": "spotify.quota_reached",
    "premium": "spotify.this_needs_premium",
    "allowlist": "spotify.account_not_allowed",
    "no_device": "spotify.no_active_device",
    "volume": "spotify.device_has_no_volume_control",
    "refused": "spotify.spotify_refused",
}
REASONS = {"PREMIUM_REQUIRED": "premium", "NO_ACTIVE_DEVICE": "no_device", "VOLUME_CONTROL_DISALLOW": "volume"}

KINDS = ("track", "episode", "album", "artist", "playlist", "show", "audiobook", "chapter")
URI = re.compile(rf"spotify:({'|'.join(KINDS)}):([A-Za-z0-9]{{22}})")
LINK = re.compile(rf"https?://open\.spotify\.com/(?:intl-[\w-]+/)?({'|'.join(KINDS)})/([A-Za-z0-9]{{22}})")
COLLECTION = re.compile(r"spotify:user:[^:\s]{1,64}:collection")
SONGS = ("track", "episode")
CONTEXTS = ("album", "artist", "playlist", "show", "collection")
SHELF = {"track": "/me/tracks", "album": "/me/albums", "artist": "/me/following", "show": "/me/shows",
         "episode": "/me/episodes", "playlist": "/me/playlists"}

VIEWS = {
    "playlists": ("/me/playlists", None, 300, "offset"),
    "tracks": ("/me/tracks", "track", 120, "offset"),
    "albums": ("/me/albums", "album", 300, "offset"),
    "artists": ("/me/following", None, 600, "after"),
    "shows": ("/me/shows", "show", 600, "offset"),
    "episodes": ("/me/episodes", "episode", 300, "offset"),
    "recent": ("/me/player/recently-played", "track", 45, "before"),
    "top_tracks": ("/me/top/tracks", None, 3600, "offset"),
    "top_artists": ("/me/top/artists", None, 3600, "offset"),
}
RANGES = ("short_term", "medium_term", "long_term")
SEARCH_TYPES = ("track", "artist", "album", "playlist", "show", "episode")
CACHE_SIZE = 400

PLAYLIST = field("playlist", "spotify.playlist", kind="remote", url="/p/spotify/playlists")
OWN_PLAYLIST = field("playlist", "spotify.playlist", kind="remote", url="/p/spotify/playlists?own=1")
PLAYLISTS = field("playlists", "spotify.playlists", kind="remote", url="/p/spotify/playlists?own=1", multi=True)
DEVICE = field("device", "spotify.device", kind="remote", url="/p/spotify/devices")
SONG = field("uri", "spotify.song", kind="remote", url="/p/spotify/find?q={query}&kinds=track,episode",
             custom=True, help="spotify.song_help")
MODE = field("mode", "spotify.what_to_do", kind="select", default="toggle",
             choices=[["toggle", "spotify.mode_toggle"], ["add", "spotify.mode_add"], ["remove", "spotify.mode_remove"]])

CONTROLS = [["shuffle", "spotify.shuffle"], ["repeat", "spotify.repeat"], ["like", "spotify.like"],
            ["add", "spotify.add_to_playlist_short"], ["queue", "spotify.up_next"], ["devices", "spotify.devices"],
            ["save", "spotify.save_album_short"], ["follow", "spotify.follow_artist_short"]]
DETAILS = [["album", "spotify.album"], ["context", "spotify.playing_from"], ["device", "spotify.device"],
           ["next", "spotify.next_up"]]
PLAYER_MAY = ["spotify.toggle", "spotify.next", "spotify.prev", "spotify.seek", "spotify.like", "spotify.shuffle",
              "spotify.repeat", "spotify.add_to", "spotify.new_playlist", "spotify.save", "spotify.follow",
              "spotify.device", "spotify.volume_to", "spotify.play", "spotify.queue", "spotify.remove", "spotify.connect"]
BROWSE_MAY = ["spotify.play", "spotify.queue", "spotify.like", "spotify.add_to", "spotify.new_playlist",
              "spotify.remove", "spotify.save", "spotify.follow", "spotify.connect"]


class SpotifyError(Exception):
    def __init__(self, problem, message):
        super().__init__(message)
        self.problem = problem


def image(images, size=300):
    found = [i for i in images or [] if isinstance(i, dict) and i.get("url")]
    if not found:
        return None
    wide = [i for i in found if (i.get("width") or 0) >= size]
    return (min(wide, key=lambda i: i["width"]) if wide else found[0])["url"]


def names(people):
    return ", ".join(p["name"] for p in people or [] if isinstance(p, dict) and p.get("name"))


def card(o, size=300, art=None):
    if not isinstance(o, dict) or not o.get("uri"):
        return None
    kind, album = o.get("type"), o.get("album") or {}
    out = {"uri": o["uri"], "type": kind, "name": o.get("name") or "",
           "art": image(o.get("images") or album.get("images"), size) or art}
    if kind in SONGS:
        show = o.get("show") or {}
        out["sub"] = names(o.get("artists")) or show.get("name") or ""
        out["dur"] = round((o.get("duration_ms") or 0) / 1000)
        out["album"] = album.get("uri")
        out["artist"] = next((a.get("uri") for a in o.get("artists") or [] if a.get("uri")), None)
        out["local"] = bool(o.get("is_local"))
        out["explicit"] = bool(o.get("explicit"))
    elif kind == "album":
        out["sub"] = " · ".join(x for x in (names(o.get("artists")), (o.get("release_date") or "")[:4]) if x)
        out["artist"] = next((a.get("uri") for a in o.get("artists") or [] if a.get("uri")), None)
    elif kind == "playlist":
        out["sub"] = (o.get("owner") or {}).get("display_name") or ""
        out["count"] = (o.get("items") or o.get("tracks") or {}).get("total")
        out["owner"] = (o.get("owner") or {}).get("id")
        out["collaborative"] = bool(o.get("collaborative"))
    elif kind == "show":
        out["sub"] = o.get("publisher") or ""
    elif kind == "audiobook":
        out["sub"] = names(o.get("authors"))
    else:
        out["sub"] = ""
    return out


def spotify_uri(value, kinds=KINDS, collection=False):
    text = str(value or "").strip()
    if collection and COLLECTION.fullmatch(text):
        return text
    match = URI.fullmatch(text) or LINK.match(text)
    if not match or match.group(1) not in kinds:
        return None
    return f"spotify:{match.group(1)}:{match.group(2)}"


def kind_of(uri):
    return "collection" if uri.endswith(":collection") else uri.split(":")[1]


def item_id(uri):
    return uri.rsplit(":", 1)[-1]


class Spotify(Plugin):
    id = "spotify"
    opt_in = True
    name = "spotify.name"
    description = "spotify.description"
    setup_help = "spotify.setup_help"
    icon = "spotify"
    interval = 2  # the clock the pace below is counted on, no request is sent on most ticks
    on_demand = True
    settings = [field("client_id", "spotify.client_id", help="spotify.client_id_help", required=True)]
    presets = [
        slider("spotify.spotify_volume", "volume", "spotify.volume"),
        button("spotify.volume_down", "minus", "spotify.volume_step", step=-10),
        button("spotify.volume_up", "plus", "spotify.volume_step", step=10),
        button("spotify.back_15", "undo", "spotify.skip_by", seconds=-15),
        button("spotify.forward_30", "redo", "spotify.skip_by", seconds=30),
    ]
    widgets = [
        player("spotify.player", "spotify.player", icon="spotify", may=PLAYER_MAY,
               designs=["ambient", "classic", "minimal", "bar", "art"], fields=[
                   field("controls", "spotify.buttons_shown", kind="multi", choices=CONTROLS, default=["shuffle", "repeat", "like"]),
                   field("details", "spotify.details_shown", kind="multi", choices=DETAILS, default=[]),
               ]),
        dict(type="spotify.library", label="spotify.library", icon="list", w=8, h=4, may=BROWSE_MAY, fields=[
            field("view", "spotify.show", kind="variant", default="playlists", choices=[
                ["playlists", "spotify.playlists"], ["tracks", "spotify.liked_songs"], ["albums", "spotify.albums"],
                ["artists", "spotify.artists"], ["shows", "spotify.podcasts"], ["recent", "spotify.recently_played"],
                ["top_tracks", "spotify.top_tracks"], ["top_artists", "spotify.top_artists"], ["playlist", "spotify.one_playlist"]]),
            field("playlist", "spotify.playlist", kind="remote", url="/p/spotify/playlists", when="view=playlist"),
            field("range", "spotify.period", kind="select", default="medium_term", when="view=top_tracks|top_artists", choices=[
                ["short_term", "spotify.last_4_weeks"], ["medium_term", "spotify.last_6_months"], ["long_term", "spotify.last_year"]]),
            field("layout", "spotify.layout", kind="variant", default="grid", choices=[
                ["grid", "spotify.layout_grid"], ["list", "spotify.layout_list"], ["shelf", "spotify.layout_shelf"]]),
            field("titles", "spotify.show_titles", kind="bool", default=True),
        ]),
        dict(type="spotify.search", label="spotify.search", icon="search", w=8, h=5, may=BROWSE_MAY, fields=[
            field("types", "spotify.look_for", kind="multi", default=["track", "artist", "album", "playlist"], choices=[
                ["track", "spotify.songs"], ["artist", "spotify.artists"], ["album", "spotify.albums"],
                ["playlist", "spotify.playlists"], ["show", "spotify.podcasts"], ["episode", "spotify.episodes"]]),
        ]),
        dict(type="spotify.queue", label="spotify.up_next", icon="queue", w=4, h=4, may=BROWSE_MAY, fields=[
            field("design", "spotify.layout", kind="variant", default="list", choices=[
                ["list", "spotify.queue_list"], ["next", "spotify.queue_next"]]),
        ]),
        dict(type="spotify.devices", label="spotify.devices", icon="devices", w=4, h=4,
             may=["spotify.device", "spotify.volume_to", "spotify.connect"], fields=[
                 field("volume", "spotify.show_volume", kind="bool", default=True),
             ]),
    ]
    extends = ["media.player"]
    reads = ("media",)

    async def start(self):
        self.file = self.data_dir / "spotify.token.json"
        self.tokens = read_json(self.file, None)
        self.pending = {}
        self.lock = asyncio.Lock()
        self.until = 0
        self.due = self.soon = 0
        self.progress = {"key": None, "pos": 0, "at": 0, "playing": False}
        self.player = self.liked = self.premium = None
        self.problem = self.message = None
        self.cache, self.flight, self.saved, self.contexts = {}, {}, {}, {}
        self.rev = 0
        self.watched = None
        self.seen = 0

    def status(self):
        if not self.config.get("client_id"):
            return self._message("setup")
        if not self.tokens:
            return self._message("signed_out")
        if self.problem in ("rate", "quota"):
            return self._message(self.problem)
        if self.problem:
            return self.message
        if self._missing_scopes():
            return self._message("scope")
        return self.t("spotify.signed_in", logout=self._url("logout"), setup=self._url("setup"))

    def redact(self, key, value):
        if isinstance(value, dict):
            return {**value, "device": None, "device_id": None, "device_type": None}
        return value

    def _url(self, name):
        return f"http://127.0.0.1:{self.host.settings['port']}/p/spotify/{name}"

    def _message(self, problem, code=0):
        wait = max(1, math.ceil(self.until - time.monotonic()))
        return self.t(MESSAGES[problem], uri=self._url("callback"), login=self._url("login"), setup=self._url("setup"),
                      n=wait, time=time.strftime("%H:%M", time.localtime(time.time() + wait)), code=code)

    def _error(self, problem, code=0):
        return SpotifyError(problem, self._message(problem, code))

    def _missing_scopes(self):
        granted = (self.tokens or {}).get("scope")
        return granted is not None and bool(set(SCOPES.split()) - set(granted.split()))

    # Web API

    async def _send(self, method, url, **kw):
        if time.monotonic() < self.until:
            raise self._error(self.problem if self.problem in ("rate", "quota") else "rate")
        try:
            async with self.http.request(method, url, **kw) as r:
                status, wait, text = r.status, r.headers.get("Retry-After", ""), await r.text()
        except (aiohttp.ClientError, asyncio.TimeoutError):
            raise self._error("offline") from None
        try:
            body = json.loads(text) if text else None
        except ValueError:
            body = None
        if status == 429:
            # A quota error means the account's share is spent: waiting out Retry-After is the only way back.
            error = body.get("error") if isinstance(body, dict) else None
            reasons = {error.get("reason") if isinstance(error, dict) else None, body.get("reason") if isinstance(body, dict) else None}
            problem = "quota" if "QUOTA_EXCEEDED" in reasons else "rate"
            self.until = time.monotonic() + (int(wait) if wait.isdigit() else 60 if problem == "quota" else 2)
            self.problem = problem
            raise self._error(problem)
        return status, body

    async def _grant(self, **form):
        status, body = await self._send("POST", ACCOUNTS + "/api/token", data={**form, "client_id": self.config.get("client_id")})
        if status != 200 or not isinstance(body, dict) or "access_token" not in body:
            if form["grant_type"] == "refresh_token" and status in (400, 401):
                self._sign_out()
                raise self._error("signed_out")
            raise self._error("refused", status)
        old = self.tokens or {}
        self.tokens = {"access_token": body["access_token"], "refresh_token": body.get("refresh_token") or old.get("refresh_token"),
                       "expires_at": time.time() + int(body.get("expires_in") or 3600),
                       "scope": body.get("scope", old.get("scope"))}
        write_json(self.file, self.tokens)

    async def _token(self, failed=None):
        if not self.config.get("client_id"):
            raise self._error("setup")
        async with self.lock:
            if not self.tokens:
                raise self._error("signed_out")
            if self.tokens["access_token"] == failed or self.tokens["expires_at"] < time.time() + 60:
                await self._grant(grant_type="refresh_token", refresh_token=self.tokens["refresh_token"])
            return self.tokens["access_token"]

    def _sign_out(self):
        # Spotify's terms ask for every copy of the account's data to go with the sign-in.
        self.tokens = None
        self.file.unlink(missing_ok=True)
        self.cache.clear()
        self.saved.clear()
        self.contexts.clear()

    async def call(self, method, path, **kw):
        token = None
        for _ in range(2):
            token = await self._token(token)
            status, body = await self._send(method, API + path, headers={"Authorization": "Bearer " + token}, **kw)
            if status != 401:
                break
        else:
            self._sign_out()
            raise self._error("signed_out")
        if status >= 400:
            error = body.get("error") if isinstance(body, dict) else None
            reason = error.get("reason") if isinstance(error, dict) else None
            said = str(error.get("message") if isinstance(error, dict) else "").lower()
            problem = REASONS.get(reason) or ("no_device" if status == 404 and path.startswith("/me/player") else
                                              "allowlist" if status == 403 and "registered" in said else
                                              "scope" if status == 403 and "scope" in said else "refused")
            if problem == "premium":
                self.premium = False
            raise self._error(problem, status)
        return body

    async def get(self, path, ttl, **params):
        params = {k: v for k, v in params.items() if v not in (None, "")}
        key = path + ("?" + urlencode(sorted(params.items())) if params else "")
        hit = self.cache.get(key)
        if hit and hit[0] > time.monotonic():
            return hit[1]
        task = self.flight.get(key)
        if task is None:
            task = self.flight[key] = asyncio.ensure_future(self.call("GET", path, params=params or None))
            task.add_done_callback(lambda _: self.flight.pop(key, None))
        try:
            body = await asyncio.shield(task)
        except SpotifyError as e:
            if hit and e.problem in HELD:
                return hit[1]
            raise
        self.cache[key] = (time.monotonic() + ttl, body)
        if len(self.cache) > CACHE_SIZE:
            now = time.monotonic()
            for k in [k for k, (until, _) in self.cache.items() if until < now] or list(self.cache)[:CACHE_SIZE // 4]:
                self.cache.pop(k, None)
        return body

    def forget(self, *prefixes):
        for key in [k for k in self.cache if k.startswith(prefixes)]:
            del self.cache[key]

    def _changed(self, *prefixes):
        self.forget(*prefixes)
        self.rev += 1
        self._soon()

    def _soon(self):
        self.due, self.soon = 0, time.monotonic() + 1.5

    async def _me(self):
        return (await self.get("/me", 3600) or {}).get("id")

    # State

    async def poll(self):
        if not self.config.get("client_id") or not self.tokens:
            self.player = self.liked = None
            self.problem = "setup" if not self.config.get("client_id") else "signed_out"
            self.message = self._message(self.problem)
            return self._state()
        now = time.monotonic()
        if now < self.due or not self._looked_at(now):
            return None
        try:
            player = await self.call("GET", "/me/player", params={"additional_types": "episode"})
            await self._learn(player or {})
        except SpotifyError as e:
            self.problem, self.message = e.problem, str(e)
            if e.problem not in HELD:
                self.player = self.liked = None
            self.due = max(self.until, now + (30 if e.problem in ("offline", "refused", "allowlist") else 5))
            return self._state()
        self.problem, self.player = None, player
        self.liked = self.saved.get(self._current("uri"))
        self._follow(player or {})
        self.due = now + self._pace(player)
        if self.soon > now:
            self.due, self.soon = min(self.due, self.soon), 0
        return self._state()

    # The quota is shared by every app of the developer account: the bar moves on its own between two answers.
    @staticmethod
    def _pace(player):
        if not player:
            return 45
        if not player.get("is_playing"):
            return 30
        left = ((player.get("item") or {}).get("duration_ms") or 0) / 1000 - (player.get("progress_ms") or 0) / 1000
        return max(2, min(15, left + 0.6)) if left > 0 else 15

    def _looked_at(self, now):
        autos = (getattr(self.host, "deck", None) or {}).get("automations") or []
        return now - self.seen < LOOKED or '"spotify' in json.dumps(autos)

    async def seen_route(self, req):
        if (req.get("role") or ("admin" if req.remote in LOCAL else "none")) == "none":
            raise web.HTTPForbidden()
        now = time.monotonic()
        if now - self.seen >= LOOKED:
            self.due = 0
            self.host.kick(self.id)
        self.seen = now
        return web.Response(status=204)

    async def _learn(self, player):
        item = player.get("item") or {}
        uris = [u for u in (item.get("uri"), (item.get("album") or {}).get("uri"),
                            next((a.get("uri") for a in item.get("artists") or []), None), (item.get("show") or {}).get("uri"))
                if u and URI.fullmatch(u) and not item.get("is_local")]
        missing = [u for u in uris if u not in self.saved]
        if missing:
            try:
                answer = await self.call("GET", "/me/library/contains", params={"uris": ",".join(missing)})
                self.saved.update(zip(missing, (bool(x) for x in answer or [])))
            except SpotifyError as e:
                if e.problem not in ("scope", "refused"):
                    raise
            while len(self.saved) > 300:
                self.saved.pop(next(iter(self.saved)))
        ctx = player.get("context") or {}
        if ctx.get("uri") and ctx["uri"] not in self.contexts:
            self.contexts[ctx["uri"]] = await self._context_name(ctx, item)
            while len(self.contexts) > 50:
                self.contexts.pop(next(iter(self.contexts)))

    async def _context_name(self, ctx, item):
        uri, kind = ctx["uri"], ctx.get("type")
        if uri.endswith(":collection") or kind == "collection":
            return self.t("spotify.liked_songs")
        if kind == "album":
            return (item.get("album") or {}).get("name")
        if kind == "show":
            return (item.get("show") or {}).get("name")
        known = next((a["name"] for a in item.get("artists") or [] if a.get("uri") == uri), None)
        if known:
            return known
        if kind in ("playlist", "artist") and URI.fullmatch(uri):
            try:
                body = await self.get(f"/{kind}s/{item_id(uri)}", 1800, **({"fields": "name"} if kind == "playlist" else {}))
                return (body or {}).get("name")
            except SpotifyError:
                return None
        return None

    def _follow(self, player):
        pos, playing, old = (player.get("progress_ms") or 0) / 1000, bool(player.get("is_playing")), self.progress
        key = ((player.get("item") or {}).get("uri"), playing)
        expected = old["pos"] + (time.time() - old["at"] if old["playing"] else 0)
        if key != old["key"] or abs(pos - expected) >= 1.5:
            self.progress = {"key": key, "pos": round(pos, 1), "at": round(time.time(), 2), "playing": playing}

    def _current(self, key):
        item = (self.player or {}).get("item") or {}
        if key == "uri":
            return item.get("uri") if item.get("type") in SONGS and not item.get("is_local") else None
        if key == "album":
            return (item.get("album") or {}).get("uri") or (item.get("show") or {}).get("uri")
        if key == "artist":
            return next((a.get("uri") for a in item.get("artists") or [] if a.get("uri")), None)
        return None

    def _state(self):
        ok = self.problem is None and bool(self.tokens)
        held = not ok and self.problem in HELD and bool(self.tokens) and bool(self.player)
        p = (self.player or {}) if ok or held else {}
        known = ok or held
        item, device = p.get("item") or {}, p.get("device") or {}
        volume = device.get("volume_percent")
        album = item.get("album") or {}
        images = album.get("images") or item.get("images") or (item.get("show") or {}).get("images") or []
        ctx = p.get("context") or {}
        disallows = (p.get("actions") or {}).get("disallows") or {}
        album_uri, artist_uri = self._current("album"), self._current("artist")
        return {
            "connected": ok,
            "playing": bool(p.get("is_playing")) if ok else False if held else None,
            "track": item.get("name"),
            "artist": names(item.get("artists")) or (item.get("show") or {}).get("name") or None,
            "album": album.get("name") or (item.get("show") or {}).get("name"),
            "art": image(images, 640) if images else None,
            "pos": self.progress["pos"] if item else None,
            "at": self.progress["at"] if item else None,
            "dur": (item.get("duration_ms") or 0) / 1000 if item else None,
            "liked": self.liked if known else None,
            "shuffle": p.get("shuffle_state"),
            "repeat": p.get("repeat_state"),
            "device": device.get("name"),
            "volume": volume / 100 if volume is not None and device.get("supports_volume", True) else None,
            "premium": self.premium,
            "uri": item.get("uri"),
            "kind": item.get("type"),
            "album_uri": album_uri,
            "artist_uri": artist_uri,
            "saved": self.saved.get(album_uri) if known and album_uri else None,
            "following": self.saved.get(artist_uri) if known and artist_uri else None,
            "context": {"uri": ctx["uri"], "type": ctx.get("type"), "name": self.contexts.get(ctx["uri"])} if ctx.get("uri") else None,
            "device_id": device.get("id"),
            "device_type": (device.get("type") or "").lower() or None,
            "can": {k: not disallows.get(v) for k, v in (("prev", "skipping_prev"), ("next", "skipping_next"), ("seek", "seeking"),
                                                         ("shuffle", "toggling_shuffle"), ("repeat", "toggling_repeat_context"))},
            "rev": self.rev,
            "reconnect": bool(self.tokens) and self._missing_scopes(),
            "problem": None if ok else self.problem,
            "stale": held,
            "retry": round(time.time() + self.until - time.monotonic()) if self.problem in ("quota", "rate") and self.until > time.monotonic() else None,
        }

    def _track(self):
        uri = self._current("uri")
        if not uri:
            raise ValueError(self.t("spotify.no_song_is_playing"))
        return uri

    def _pick(self, value, kinds, fallback=None, collection=False):
        if value:
            uri = spotify_uri(value, kinds, collection)
            if not uri:
                raise ValueError(self.t("spotify.not_a_spotify_link"))
            return uri
        if fallback is None:
            raise ValueError(self.t("spotify.no_song_is_playing"))
        return fallback

    # Routes

    def routes(self):
        return [("GET", "setup", self.setup_page), ("POST", "setup", self.setup_save),
                ("GET", "login", self.login), ("GET", "callback", self.callback), ("GET", "logout", self.logout),
                ("GET", "playlists", self.playlists_route), ("GET", "devices", self.devices_route), ("GET", "find", self.find_route),
                ("GET", "browse", self.browse_route), ("GET", "item", self.item_route), ("GET", "search", self.search_route),
                ("GET", "queue", self.queue_route), ("GET", "connect", self.connect_route), ("GET", "contains", self.contains_route),
                ("GET", "seen", self.seen_route)]

    @staticmethod
    def _local(req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()

    @staticmethod
    def _screen(req):
        # Browsing the library is for screens that can act on it: the PC, a Cast screen or an allowed device that controls.
        role = req.get("role") or ("admin" if req.remote in LOCAL else "none")
        if role not in ("admin", "control"):
            raise web.HTTPForbidden()

    def _failed(self, e):
        return web.json_response({"error": str(e), "problem": e.problem}, status=503)

    def _page(self, text, status=200, body=""):
        return web.Response(text=f'<!doctype html><meta charset="utf-8"><title>DashHub</title>'
                                 f'<p style="font:16px system-ui">{html.escape(text)}</p>{body}',
                            content_type="text/html", status=status)

    async def setup_page(self, req):
        self._local(req)
        from .setup import page

        return web.Response(text=page(self, req.query.get("error", "")), content_type="text/html",
                            headers={"Cache-Control": "no-store", "Content-Security-Policy":
                                     "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
                                     "img-src data:; form-action 'self' " + ACCOUNTS + "; base-uri 'none'; frame-ancestors 'none'"})

    async def setup_save(self, req):
        self._local(req)
        if req.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
            raise web.HTTPForbidden()
        client_id = str((await req.post()).get("client_id", "")).strip().lower()
        if not CLIENT_ID.fullmatch(client_id):
            raise web.HTTPSeeOther("/p/spotify/setup?error=client_id")
        if client_id != self.config.get("client_id"):
            self._sign_out()
            await self.host.set_config(self.id, {"client_id": client_id})
        raise web.HTTPSeeOther("/p/spotify/login")

    async def login(self, req):
        self._local(req)
        if not self.config.get("client_id"):
            raise web.HTTPFound("/p/spotify/setup")
        verifier, state = secrets.token_urlsafe(64), secrets.token_urlsafe(16)
        self.pending = {state: verifier}
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        raise web.HTTPFound(ACCOUNTS + "/authorize?" + urlencode({
            "client_id": self.config["client_id"], "response_type": "code", "redirect_uri": self._url("callback"),
            "code_challenge_method": "S256", "code_challenge": challenge, "state": state, "scope": SCOPES,
        }))

    async def callback(self, req):
        self._local(req)
        verifier = self.pending.pop(req.query.get("state", ""), None)
        if verifier is None:
            return self._page(self.t("spotify.sign_in_expired"), 400)
        if req.query.get("error") == "access_denied" or not req.query.get("code"):
            return self._page(self.t("spotify.sign_in_canceled"), 400)
        try:
            await self._grant(grant_type="authorization_code", code=req.query["code"],
                              redirect_uri=self._url("callback"), code_verifier=verifier)
        except SpotifyError as e:
            return self._page(str(e), 502)
        self.problem, self.until, self.due = None, 0, 0
        self.cache.clear()
        self.refresh()
        return self._page(self.t("spotify.signed_in_close_tab"), body="<script>setTimeout(() => window.close(), 1500)</script>")

    async def logout(self, req):
        self._local(req)
        if req.headers.get("Sec-Fetch-Site", "none") not in ("none", "same-origin"):
            raise web.HTTPForbidden()
        self._sign_out()
        self.problem, self.player, self.liked = "signed_out", None, None
        self.publish(self._state())
        return self._page(self.t("spotify.signed_out_close_tab"))

    async def _all_playlists(self):
        out, offset = [], 0
        while offset < 1000:
            page = await self.get("/me/playlists", 300, limit=50, offset=offset)
            items = [p for p in (page or {}).get("items") or [] if p]
            out += items
            if not items or not page.get("next"):
                break
            offset += 50
        return out

    async def _editable(self, playlists):
        me = await self._me()
        return [p for p in playlists if (p.get("owner") or {}).get("id") == me or p.get("collaborative")]

    async def playlists_route(self, req):
        self._local(req)
        try:
            found = await self._all_playlists()
            if req.query.get("own"):
                found = await self._editable(found)
        except SpotifyError as e:
            raise web.HTTPServiceUnavailable(text=str(e))
        return web.json_response([{"value": p["uri"], "label": p["name"], "icon": "list"} for p in found])

    async def devices_route(self, req):
        self._local(req)
        try:
            devices = (await self.call("GET", "/me/player/devices") or {}).get("devices") or []
        except SpotifyError as e:
            raise web.HTTPServiceUnavailable(text=str(e))
        return web.json_response([{"value": d["id"], "label": d["name"]} for d in devices if d.get("id")])

    async def find_route(self, req):
        self._local(req)
        q = req.query.get("q", "").strip()[:250]
        kinds = [k for k in req.query.get("kinds", "track").split(",") if k in KINDS] or ["track"]
        pasted = spotify_uri(q, kinds)
        if pasted:
            return web.json_response([{"value": pasted, "label": pasted, "icon": "spotify"}])
        if not q:
            return web.json_response([])
        out = []
        try:
            if "playlist" in kinds:
                out += [{"value": p["uri"], "label": p["name"], "icon": "list"} for p in await self._all_playlists()
                        if q.lower() in (p.get("name") or "").lower()][:10]
            types = [k for k in kinds if k in SEARCH_TYPES]
            if types:
                found = await self.get("/search", 600, q=q, type=",".join(types), limit=10)
                for kind in types:
                    for o in ((found or {}).get(kind + "s") or {}).get("items") or []:
                        c = card(o)
                        if c and c["uri"] not in {x["value"] for x in out}:
                            out.append({"value": c["uri"], "label": " · ".join(x for x in (c["name"], c["sub"]) if x),
                                        "icon": {"track": "music", "episode": "mic", "album": "album", "artist": "user",
                                                 "playlist": "list", "show": "mic"}.get(kind, "spotify")})
        except SpotifyError as e:
            raise web.HTTPServiceUnavailable(text=str(e))
        return web.json_response(out)

    async def browse_route(self, req):
        self._screen(req)
        view = req.query.get("view", "playlists")
        if view not in VIEWS:
            raise web.HTTPBadRequest()
        path, key, ttl, paging = VIEWS[view]
        page = req.query.get("page", "")
        params = {"limit": 50}
        if paging == "offset":
            params["offset"] = int(page) if page.isdigit() else 0
        elif page:
            params[paging] = page[:64]
        if view.startswith("top_"):
            params["time_range"] = req.query.get("range") if req.query.get("range") in RANGES else "medium_term"
        if view == "artists":
            params["type"] = "artist"
        try:
            body = await self.get(path, ttl, **params) or {}
            if view == "artists":
                body = body.get("artists") or {}
            entries = body.get("items") or []
            items = [card(e.get(key) if key else e, 300) for e in entries if isinstance(e, dict)]
            if view == "recent":
                for c, e in zip(items, entries):
                    if c:
                        c["played"] = e.get("played_at")
            nxt = None
            if body.get("next"):
                nxt = (str(params.get("offset", 0) + 50) if paging == "offset" else
                       (body.get("cursors") or {}).get(paging))
            context = f"spotify:user:{await self._me()}:collection" if view == "tracks" else None
            if view == "playlists":
                me = await self._me()
                for c in items:
                    if c:
                        c["editable"] = c.pop("owner", None) == me or c["collaborative"]
        except SpotifyError as e:
            return self._failed(e)
        return web.json_response({"items": [c for c in items if c], "next": nxt, "total": body.get("total"), "context": context})

    async def item_route(self, req):
        self._screen(req)
        uri = spotify_uri(req.query.get("uri"), ("album", "artist", "playlist", "show"))
        if not uri:
            raise web.HTTPBadRequest()
        kind, iid, page = kind_of(uri), item_id(uri), req.query.get("page", "")
        offset = int(page) if page.isdigit() else 0
        try:
            head = await self.get(f"/{kind}s/{iid}", 900)
            if kind == "album":
                listed = await self.get(f"/albums/{iid}/tracks", 900, limit=50, offset=offset)
                art = image((head or {}).get("images"), 300)
                items = [card({**t, "album": {"uri": uri, "images": head.get("images")}}, 300, art) for t in listed.get("items") or []]
                size = 50
            elif kind == "artist":
                listed = await self.get(f"/artists/{iid}/albums", 1800, include_groups="album,single,compilation", limit=10, offset=offset)
                items = [card(a) for a in listed.get("items") or []]
                size = 10
            elif kind == "show":
                listed = await self.get(f"/shows/{iid}/episodes", 900, limit=50, offset=offset)
                items = [card({**e, "type": "episode", "show": {"name": head.get("name"), "uri": uri}}, 300) for e in listed.get("items") or [] if e]
                size = 50
            else:
                listed = await self.get(f"/playlists/{iid}/items", 300, limit=50, offset=offset, additional_types="track,episode")
                items = [card(e.get("item") or e.get("track")) for e in listed.get("items") or [] if isinstance(e, dict)]
                size = 50
            saved = self.saved.get(uri)
            if saved is None:
                try:
                    answer = await self.call("GET", "/me/library/contains", params={"uris": uri})
                    saved = self.saved[uri] = bool((answer or [False])[0])
                except SpotifyError:
                    saved = None
            out = card(head, 640) or {"uri": uri, "type": kind, "name": ""}
            if kind == "playlist":
                out["editable"] = out.pop("owner", None) == await self._me() or out["collaborative"]
                out["description"] = html.unescape(re.sub(r"<[^>]+>", "", head.get("description") or ""))[:300]
            if kind == "artist":
                out["followers"] = (head.get("followers") or {}).get("total")
                out["genres"] = (head.get("genres") or [])[:3]
        except SpotifyError as e:
            return self._failed(e)
        nxt = str(offset + size) if listed.get("next") else None
        return web.json_response({"head": out, "items": [c for c in items if c], "next": nxt, "saved": saved, "total": listed.get("total")})

    async def search_route(self, req):
        self._screen(req)
        q = " ".join(req.query.get("q", "").split())[:250]
        types = [k for k in req.query.get("types", "track").split(",") if k in SEARCH_TYPES][:6] or ["track"]
        page = req.query.get("page", "")
        offset = min(int(page), 990) if page.isdigit() else 0
        if not q:
            return web.json_response({"best": None, "groups": {}, "next": None})
        try:
            body = await self.get("/search", 600, q=q, type=",".join(types), limit=10, offset=offset,
                                  best_match="true" if not offset else None) or {}
        except SpotifyError as e:
            return self._failed(e)
        groups = {k: [c for c in (card(o) for o in (body.get(k + "s") or {}).get("items") or []) if c] for k in types}
        more = any((body.get(k + "s") or {}).get("next") for k in types) and offset + 10 < 1000
        best = (body.get("best_match") or {}).get("items") or []
        return web.json_response({"best": card(best[0], 640) if best else None, "groups": groups, "next": str(offset + 10) if more else None})

    async def queue_route(self, req):
        self._screen(req)
        try:
            body = await self.get("/me/player/queue", 20, at=self._current("uri") or "-", rev=self.rev) or {}
        except SpotifyError as e:
            return self._failed(e)
        return web.json_response({"current": card(body.get("currently_playing")),
                                  "items": [c for c in (card(o) for o in body.get("queue") or []) if c][:30]})

    async def connect_route(self, req):
        self._screen(req)
        try:
            body = await self.get("/me/player/devices", 4, rev=self.rev) or {}
        except SpotifyError as e:
            return self._failed(e)
        return web.json_response([{"id": d.get("id"), "name": d.get("name") or "", "type": (d.get("type") or "").lower(),
                                   "active": bool(d.get("is_active")), "volume": d.get("volume_percent"),
                                   "volume_ok": d.get("supports_volume", True) and d.get("volume_percent") is not None,
                                   "restricted": bool(d.get("is_restricted"))}
                                  for d in body.get("devices") or [] if d.get("id")])

    async def contains_route(self, req):
        self._screen(req)
        uris = [u for u in (spotify_uri(x) for x in req.query.get("uris", "").split(",")[:40]) if u]
        missing = [u for u in uris if u not in self.saved]
        if missing:
            try:
                answer = await self.call("GET", "/me/library/contains", params={"uris": ",".join(missing)})
            except SpotifyError as e:
                return self._failed(e)
            self.saved.update(zip(missing, (bool(x) for x in answer or [])))
        return web.json_response({u: self.saved.get(u) for u in uris})

    # Actions

    async def _player(self, method, path, **kw):
        await self.call(method, "/me/player" + path, **kw)
        self.premium = True
        self._soon()

    async def _keep(self, uri, mode):
        if mode == "toggle":
            now = self.saved.get(uri)
            if now is None:
                now = bool((await self.call("GET", "/me/library/contains", params={"uris": uri}) or [False])[0])
            target = not now
        else:
            target = mode == "add"
        await self.call("PUT" if target else "DELETE", "/me/library", params={"uris": uri})
        self.saved[uri] = target
        if uri == self._current("uri"):
            self.liked = target
        self._changed(SHELF.get(kind_of(uri), "/me/"))
        return target

    @action("like", "spotify.like_or_unlike_the_song", icon="heart", short="spotify.like", active="spotify.liked",
            fields=[MODE, SONG])
    async def like(self, mode="toggle", uri=""):
        await self._keep(self._pick(uri, SONGS, self._current("uri") or ""), mode)

    @action("save", "spotify.save_the_album", icon="album", short="spotify.save_album_short", active="spotify.saved", fields=[
        MODE, field("uri", "spotify.album_or_podcast", kind="remote", url="/p/spotify/find?q={query}&kinds=album,show", custom=True)])
    async def save(self, mode="toggle", uri=""):
        await self._keep(self._pick(uri, ("album", "show", "audiobook"), self._current("album") or ""), mode)

    @action("follow", "spotify.follow_the_artist", icon="user-follow", short="spotify.follow_artist_short", active="spotify.following",
            fields=[MODE, field("uri", "spotify.artist", kind="remote", url="/p/spotify/find?q={query}&kinds=artist", custom=True)])
    async def follow(self, mode="toggle", uri=""):
        await self._keep(self._pick(uri, ("artist", "playlist"), self._current("artist") or ""), mode)

    @action("play", "spotify.play_something", icon="play", fields=[
        field("uri", "spotify.what_to_play", kind="remote", custom=True, help="spotify.what_to_play_help",
              url="/p/spotify/find?q={query}&kinds=track,album,artist,playlist,show,episode"),
        field("within", "spotify.from_this_list", kind="remote", custom=True, advanced=True, help="spotify.from_this_list_help",
              url="/p/spotify/find?q={query}&kinds=album,playlist,show"),
        DEVICE | {"advanced": True},
    ])
    async def play(self, uri="", within="", device=""):
        if not uri:
            raise ValueError(self.t("spotify.pick_something_to_play"))
        uri = self._pick(uri, KINDS, collection=True)
        context = self._pick(within, ("album", "playlist", "show"), "", collection=True) if within else ""
        if kind_of(uri) in SONGS:
            body = {"context_uri": context, "offset": {"uri": uri}} if context else {"uris": [uri]}
        else:
            body = {"context_uri": uri}
        await self._player("PUT", "/play", params={"device_id": device} if device else None, json=body)

    @action("liked_songs", "spotify.play_liked_songs", icon="heart", short="spotify.liked_songs",
            fields=[field("shuffle", "spotify.shuffle", kind="bool", default=False)])
    async def liked_songs(self, shuffle=False):
        if shuffle:
            await self._player("PUT", "/shuffle", params={"state": "true"})
        try:
            await self._player("PUT", "/play", json={"context_uri": f"spotify:user:{await self._me()}:collection"})
        except SpotifyError as e:
            if e.problem != "refused":
                raise
            saved = await self.get("/me/tracks", 120, limit=50, offset=0) or {}
            uris = [t["track"]["uri"] for t in saved.get("items") or [] if (t.get("track") or {}).get("uri")]
            if not uris:
                raise ValueError(self.t("spotify.no_liked_songs")) from None
            await self._player("PUT", "/play", json={"uris": uris})

    @action("queue", "spotify.add_to_the_queue", icon="queue", fields=[SONG | {"label": "spotify.song_to_add"}])
    async def queue(self, uri=""):
        if not uri:
            raise ValueError(self.t("spotify.pick_a_song"))
        await self._player("POST", "/queue", params={"uri": self._pick(uri, SONGS)})
        self.forget("/me/player/queue")
        self.rev += 1

    @action("playlist", "spotify.play_a_playlist", icon="list", fields=[PLAYLIST])
    async def playlist(self, playlist=""):
        if not playlist:
            raise ValueError(self.t("spotify.pick_a_playlist"))
        await self._player("PUT", "/play", json={"context_uri": playlist})

    @action("add", "spotify.add_the_song_to_a_playlist", icon="playlist-add", fields=[OWN_PLAYLIST])
    async def add(self, playlist=""):
        if not playlist:
            raise ValueError(self.t("spotify.pick_a_playlist"))
        await self.add_to([playlist])

    @action("add_to", "spotify.add_the_song_to_playlists", icon="playlist-add", fields=[PLAYLISTS, SONG])
    async def add_to(self, playlists=(), uri=""):
        targets = [p for p in (spotify_uri(x, ("playlist",)) for x in ([playlists] if isinstance(playlists, str) else playlists or [])) if p]
        if not targets:
            raise ValueError(self.t("spotify.pick_a_playlist"))
        song = self._pick(uri, SONGS) if uri else self._track()
        try:
            for target in dict.fromkeys(targets):
                await self.call("POST", f"/playlists/{item_id(target)}/items", json={"uris": [song]})
        finally:
            self._changed(*(f"/playlists/{item_id(p)}" for p in targets), "/me/playlists")

    @action("remove", "spotify.remove_the_song_from_a_playlist", icon="trash", fields=[OWN_PLAYLIST, SONG])
    async def remove(self, playlist="", uri=""):
        target = spotify_uri(playlist, ("playlist",))
        if not target:
            raise ValueError(self.t("spotify.pick_a_playlist"))
        song = self._pick(uri, SONGS) if uri else self._track()
        await self.call("DELETE", f"/playlists/{item_id(target)}/items", json={"items": [{"uri": song}]})
        self._changed(f"/playlists/{item_id(target)}", "/me/playlists")

    @action("new_playlist", "spotify.new_playlist_with_the_song", icon="playlist-add", fields=[
        field("name", "spotify.playlist_name", default=""), SONG])
    async def new_playlist(self, name="", uri=""):
        name = " ".join(str(name).split())[:100]
        if not name:
            raise ValueError(self.t("spotify.name_the_playlist"))
        song = self._pick(uri, SONGS) if uri else self._current("uri")
        made = await self.call("POST", "/me/playlists", json={"name": name, "public": False})
        if song and (made or {}).get("id"):
            await self.call("POST", f"/playlists/{made['id']}/items", json={"uris": [song]})
        self._changed("/me/playlists")

    @action("shuffle", "spotify.turn_shuffle_on_or_off", icon="shuffle", short="spotify.shuffle", active="spotify.shuffle", fields=[
        field("state", "spotify.what_to_do", kind="select", default="toggle", choices=[
            ["toggle", "spotify.switch"], ["on", "spotify.turn_on"], ["off", "spotify.turn_off"]])])
    async def shuffle(self, state="toggle"):
        on = not (self.player or {}).get("shuffle_state") if state == "toggle" else state == "on"
        await self._player("PUT", "/shuffle", params={"state": "true" if on else "false"})

    @action("repeat", "spotify.change_the_repeat_mode", icon="repeat", short="spotify.repeat", fields=[
        field("state", "spotify.what_to_do", kind="select", default="cycle", choices=[
            ["cycle", "spotify.next_mode"], ["off", "spotify.repeat_off"], ["context", "spotify.repeat_all"], ["track", "spotify.repeat_one"]])])
    async def repeat(self, state="cycle"):
        mode = REPEAT.get((self.player or {}).get("repeat_state"), "context") if state not in REPEAT else state
        await self._player("PUT", "/repeat", params={"state": mode})

    @action("device", "spotify.play_on_a_device", icon="devices", fields=[DEVICE])
    async def device(self, device=""):
        if not device:
            raise ValueError(self.t("spotify.pick_a_device"))
        await self._player("PUT", "", json={"device_ids": [device]})
        self.forget("/me/player/devices")

    @action("toggle", "spotify.play_or_pause", icon="play", icon_on="pause", active="spotify.playing")
    async def toggle(self):
        await self._player("PUT", "/pause" if (self.player or {}).get("is_playing") else "/play")

    @action("pause", "spotify.pause", icon="pause")
    async def pause(self):
        if (self.player or {}).get("is_playing") is not False:
            await self._player("PUT", "/pause")

    @action("resume", "spotify.resume", icon="play")
    async def resume(self):
        if not (self.player or {}).get("is_playing"):
            await self._player("PUT", "/play")

    @action("next", "spotify.next_song", icon="next")
    async def next(self):
        await self._player("POST", "/next")

    @action("prev", "spotify.previous_song", icon="prev")
    async def prev(self):
        await self._player("POST", "/previous")

    @action("seek", "spotify.go_to_a_position", icon="clock", fields=[field("pos", "spotify.position_in_seconds", kind="number", default=0)])
    async def seek(self, pos=0):
        await self._player("PUT", "/seek", params={"position_ms": round(max(float(pos), 0) * 1000)})

    @action("skip_by", "spotify.jump_forward_or_back", icon="redo", fields=[
        field("seconds", "spotify.seconds_to_jump", kind="number", default=15, help="spotify.seconds_to_jump_help")])
    async def skip_by(self, seconds=15):
        p = self.progress
        now = p["pos"] + (time.time() - p["at"] if p["playing"] else 0)
        await self.seek(max(0.0, now + float(seconds)))

    def _volume_now(self):
        device = (self.player or {}).get("device") or {}
        if device.get("volume_percent") is None:
            raise self._error("volume" if device else "no_device")
        return device["volume_percent"]

    @action("volume_step", "spotify.turn_the_volume_up_or_down", icon="volume", fields=[
        field("step", "spotify.step_in_percent", kind="number", default=10, help="spotify.step_in_percent_help")])
    async def volume_step(self, step=10):
        await self.volume_to(self._volume_now() + float(step))

    @action("volume_to", "spotify.set_the_volume", icon="volume", fields=[
        field("level", "spotify.volume_in_percent", kind="number", default=50)])
    async def volume_to(self, level=50):
        await self._player("PUT", "/volume", params={"volume_percent": round(min(100, max(0, float(level))))})

    @action("connect", "spotify.connect_on_the_pc", icon="spotify", hidden=True)
    async def connect(self):
        # The sign-in has to happen in a browser on the PC: Spotify only sends the answer back to this computer.
        await asyncio.to_thread(webbrowser.open, self._url("setup"))

    @control("volume", "spotify.spotify_volume", icon="volume", value="spotify.volume")
    async def volume(self, value):
        await self._player("PUT", "/volume", params={"volume_percent": round(value * 100)})

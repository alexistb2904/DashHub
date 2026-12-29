import asyncio
import ipaddress
import time
import zlib
from urllib.parse import quote, urlsplit

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, button, field, player, read_capped

BAD = (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, TypeError, AttributeError, LookupError)
MAX_ART = 2 << 20
ART_TYPES = ("image/jpeg", "image/png", "image/webp", "image/gif")
COMMAND_CHOICES = [["play_pause", "kodi.play_or_pause"], ["next", "kodi.next"], ["previous", "kodi.previous"], ["stop", "kodi.stop"]]
ITEM = ["title", "artist", "album", "showtitle", "season", "episode", "year", "art"]


class KodiError(Exception):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


def kodi_url(text):
    text = str(text or "").strip().rstrip("/")
    try:
        parts = urlsplit(text)
    except ValueError:
        return ""
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.path or parts.query or parts.fragment:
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


def span(t):
    if not isinstance(t, dict):
        return 0
    return round(t.get("hours", 0) * 3600 + t.get("minutes", 0) * 60 + t.get("seconds", 0) + t.get("milliseconds", 0) / 1000, 1)


def describe(item):
    kind = item.get("type")
    title = clean(item.get("title") or item.get("label"))
    if kind == "episode":
        number = f"S{item.get('season', '?')} · E{item.get('episode', '?')}"
        return clean(item.get("showtitle")) or title, f"{number} · {title}" if title else number
    if kind == "song":
        return title, clean(", ".join(a for a in item.get("artist") or [] if isinstance(a, str)))
    return title, str(item.get("year") or "")


class Kodi(Plugin):
    id = "kodi"
    scope = "network"
    name = "kodi.name"
    description = "kodi.description"
    icon = "kodi"
    opt_in = True
    setup_help = "kodi.setup_help"
    on_demand = True
    interval = 3
    settings = [
        field("url", "kodi.address", required=True, default="http://localhost:8080", help="kodi.address_help"),
        field("username", "kodi.username", default="kodi", setup=True),
        field("password", "kodi.password", kind="secret", setup=True, help="kodi.password_help"),
    ]
    widgets = [player("kodi.player", "kodi.player", icon="tv", may=["kodi.command", "kodi.seek"])]
    presets = [button("kodi.play_or_pause_kodi", "play", "kodi.command", icon_on="pause", command="play_pause")]

    stream_deck_support = {"kodi.player": "keys"}

    async def start(self):
        self.problem = "setup"
        self.media = {"has": False}
        self.player_id = None
        self.art = ""
        self.cache = {}
        self.publish(self._state())

    async def configure(self):
        self.cache.clear()

    def status(self):
        if self.problem == "ready":
            return None
        return self.t({"setup": "kodi.enter_the_address", "address": "kodi.check_the_address", "insecure": "kodi.use_https",
                       "auth": "kodi.password_refused", "not_kodi": "kodi.not_kodi"}.get(self.problem, "kodi.isnt_answering"))

    def _base(self):
        text = str(self.config.get("url") or "").strip()
        base = kodi_url(text)
        if not base:
            raise KodiError("insecure" if text.startswith("http://") and urlsplit(text).hostname else "address" if text else "setup")
        password = str(self.config.get("password") or "")
        auth = aiohttp.BasicAuth(str(self.config.get("username") or "kodi"), password) if password else None
        return base, auth

    async def _get(self, url, auth, **kw):
        try:
            async with self.http.request(kw.pop("method", "GET"), url, auth=auth, allow_redirects=False, **kw) as r:
                if r.status == 401:
                    raise KodiError("auth")
                if r.status >= 300:
                    raise KodiError("not_kodi")
                if kw.get("json") is None:
                    kind = r.headers.get("Content-Type", "").split(";")[0].strip().lower()
                    body = await read_capped(r, MAX_ART)
                    if kind not in ART_TYPES or len(body) > MAX_ART:
                        raise KodiError("not_kodi")
                    return body, kind
                return await r.json(content_type=None)
        except KodiError:
            raise
        except ValueError:
            raise KodiError("not_kodi") from None
        except BAD:
            raise KodiError("off") from None

    async def _rpc(self, method, **params):
        base, auth = self._base()
        answer = await self._get(f"{base}/jsonrpc", auth, method="POST", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        if not isinstance(answer, dict) or "jsonrpc" not in answer:
            raise KodiError("not_kodi")
        if "error" in answer:
            raise KodiError("refused")
        return answer.get("result")

    async def poll(self):
        try:
            active = await self._rpc("Player.GetActivePlayers")
            first = next((p for p in active or [] if isinstance(p, dict) and p.get("type") in ("audio", "video")), None)
            if first:
                pid = first["playerid"]
                props = await self._rpc("Player.GetProperties", playerid=pid, properties=["time", "totaltime", "speed"])
                item = (await self._rpc("Player.GetItem", playerid=pid, properties=ITEM) or {}).get("item") or {}
                self._read(pid, first["type"], props, item)
            else:
                self.player_id, self.media, self.art = None, {"has": False}, ""
            self.problem = "ready"
        except KodiError as e:
            self.problem = e.kind if e.kind != "refused" else "not_kodi"
            self.player_id, self.media, self.art = None, {"has": False}, ""
        self.publish(self._state())

    def _read(self, pid, kind, props, item):
        now = round(time.time(), 1)
        title, artist = describe(item)
        art = item.get("art") if isinstance(item.get("art"), dict) else {}
        self.art = next((a for a in (art.get("tvshow.poster"), art.get("poster"), art.get("thumb"), art.get("album.thumb"))
                         if isinstance(a, str) and a.startswith("image://")), "")
        m = {"has": True, "title": title, "artist": artist, "music": kind == "audio", "playing": props.get("speed", 0) != 0,
             "pos": span(props.get("time")), "dur": span(props.get("totaltime")), "at": now, "art": bool(self.art),
             "key": clean(f"{zlib.crc32(self.art.encode('utf-8', 'replace')):x}-{item.get('type')}-{item.get('id', title)}", 80)}
        before = self.media
        # keep the last position while the new one matches what the screens already compute, so nothing is resent
        if before.get("has") and before["key"] == m["key"] and before["playing"] == m["playing"]:
            if abs(before["pos"] + (now - before["at"] if m["playing"] else 0) - m["pos"]) < 2:
                m.update(pos=before["pos"], at=before["at"])
        self.player_id, self.media = pid, m

    def _state(self):
        return {"connected": self.problem == "ready", "problem": "" if self.problem == "ready" else self.problem, **self.media}

    def stream_deck(self, w, wide, high):
        m = self.host.state.get("kodi") or {}
        url = f"http://127.0.0.1:{self.host.settings['port']}/p/kodi/art?k={quote(m.get('key') or '', safe='')}" if m.get("art") else ""
        if not m.get("has"):
            return keyart.away("tv")

        def go(command, icon):
            return {"t": "icon", "icon": icon, "do": [{"do": "kodi.command", "command": command}]}

        return keyart.player(w, wide, high, m, keyart.image(url), "tv", go("play_pause", "pause" if m.get("playing") else "play"), go("previous", "prev"), go("next", "next"))

    def routes(self):
        return [("GET", "art", self._art_route)]

    async def _art_route(self, req):
        # Both change while Kodi sends the picture, and a browser keeps what it gets for a day.
        art, key = self.art, self.media.get("key")
        if not art:
            raise web.HTTPNotFound()
        if art not in self.cache:
            try:
                base, auth = self._base()
                body = await self._get(f"{base}/image/{quote(art, safe='')}", auth)
            except KodiError:
                raise web.HTTPNotFound() from None
            self.cache = {art: body}
        body, kind = self.cache[art]
        return web.Response(body=body, content_type=kind, headers={"Cache-Control": "private, max-age=86400" if req.query.get("k") == key else "no-store"})

    async def _do(self, method, **params):
        if self.player_id is None:
            raise RuntimeError(self.t("kodi.nothing_is_playing"))
        try:
            await self._rpc(method, playerid=self.player_id, **params)
        except KodiError as e:
            raise RuntimeError(self.t({"auth": "kodi.password_refused", "off": "kodi.isnt_answering"}.get(e.kind, "kodi.kodi_refused"))) from None
        self.refresh()

    @action("command", "kodi.control_playback", icon="play", icon_on="pause", active="kodi.playing", fields=[
        field("command", "kodi.what_to_do", kind="select", default="play_pause", choices=COMMAND_CHOICES),
    ])
    async def command(self, command="play_pause"):
        if command == "play_pause":
            await self._do("Player.PlayPause")
            if self.media.get("has"):
                self.media["playing"] = not self.media["playing"]
                self.publish(self._state())
        elif command in ("next", "previous"):
            await self._do("Player.GoTo", to=command)
        elif command == "stop":
            await self._do("Player.Stop")
        else:
            raise RuntimeError(self.t("kodi.kodi_refused"))

    @action("seek", "kodi.go_to_a_position", hidden=True, fields=[field("pos", "kodi.go_to_a_position", kind="number", default=0)])
    async def seek(self, pos=0):
        whole = max(int(float(pos or 0)), 0)
        await self._do("Player.Seek", value={"time": {"hours": whole // 3600, "minutes": whole // 60 % 60, "seconds": whole % 60, "milliseconds": 0}})

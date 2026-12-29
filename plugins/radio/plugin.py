import asyncio
import random
import re
import shutil
import sys
from subprocess import DEVNULL

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, field

DISCOVERY = "https://all.api.radio-browser.info/json/servers"
SERVER = re.compile(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.radio-browser\.info")
HEADERS = {"User-Agent": "DashHub-radio/1.0 (+https://github.com/alexistb2904/DashHub)"}
STREAM = re.compile(r"https?://\S+")
TITLE = re.compile(rb"StreamTitle='(.*?)';", re.S)
MAX_FAVORITES = 60
SEEN = 300

if sys.platform == "win32":
    async def play(url):
        from winsdk.windows.foundation import Uri
        from winsdk.windows.media.core import MediaSource
        from winsdk.windows.media.playback import MediaPlayer

        loop, player = asyncio.get_running_loop(), MediaPlayer()
        done = loop.create_future()

        def finish(ok):
            return lambda *_: loop.call_soon_threadsafe(lambda: done.done() or done.set_result(ok))

        player.add_media_ended(finish(True))
        player.add_media_failed(finish(False))
        player.source = MediaSource.create_from_uri(Uri(url))
        player.play()
        return lambda: (player.close(), finish(True)()), done

elif sys.platform == "darwin":
    from dashhub.platform.macos.player import play_stream as play

else:
    from dashhub.platform.xdg import clean_env, die_with_parent

    ORPHAN = {"preexec_fn": die_with_parent}

    PLAYERS = (("mpv", "--no-video", "--really-quiet"), ("ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet"),
               ("gst-play-1.0", "--quiet"), ("cvlc", "--quiet", "--play-and-exit"))

    async def play(url):
        cmd = next(([shutil.which(name), *args] for name, *args in PLAYERS if shutil.which(name)), None)
        if not cmd:
            raise LookupError("no stream player")
        proc = await asyncio.create_subprocess_exec(*cmd, url, env=clean_env(), stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL, **ORPHAN)

        async def wait():
            return await proc.wait() == 0

        return lambda: proc.returncode is None and proc.kill(), asyncio.ensure_future(wait())


def station(raw):
    return {"id": str(raw.get("stationuuid") or raw.get("id") or ""), "name": str(raw.get("name") or "").strip() or "?",
            "favicon": str(raw.get("favicon") or ""), "country": str(raw.get("countrycode") or raw.get("country") or ""),
            "codec": str(raw.get("codec") or ""), "bitrate": int(raw.get("bitrate") or 0),
            "url": str(raw.get("url_resolved") or raw.get("url") or "")}


def stream_title(meta):
    found = TITLE.search(meta)
    if not found:
        return None
    try:
        text = found[1].decode()
    except UnicodeDecodeError:
        text = found[1].decode("latin-1")
    return text.strip() or None


class Radio(Plugin):
    id = "radio"
    keywords = ["Radio Browser"]
    name = "radio.name"
    description = "radio.description"
    icon = "broadcast"
    interval = 30
    on_demand = True
    settings = [
        field("favorites", "radio.favorite_stations", kind="remote", multi=True, url="/p/radio/stations?q={query}", min_chars=0, quick=True,
              help="radio.favorite_stations_help"),
        field("output", "radio.output", kind="remote", url="/p/radio/outputs", default="pc", quick=True, help="radio.output_help"),
    ]
    widgets = [dict(type="radio.stations", may=["radio.play", "radio.stop", "radio.favorite"], label="radio.stations",
                    icon="broadcast", w=4, h=4)]

    stream_deck_support = {"radio.stations": "keys"}

    def stream_deck(self, w, wide, high):
        s = self.host.state.get(self.id) or {}
        now = (s.get("station") or {}).get("id")
        rows = list(s.get("favorites") or [])
        if now and all(x["id"] != now for x in rows):
            rows.insert(0, s["station"])
        if wide * high == 1:
            rows = sorted(rows, key=lambda x: x["id"] != now)[:1]
        if not rows:
            return keyart.away("star" if s else "broadcast")

        def key(x):
            on, url = x["id"] == now, x.get("favicon") or ""
            src = keyart.image(url) if url.startswith("https://") else ""
            face = ({"t": "cover", "src": src, "icon": "broadcast", "over": "stop" if on else None, "foot": x["name"]} if src
                    else {"t": "words", "text": x["name"], "icon": "stop" if on else "broadcast"})
            return {**face, "fill": "on" if on else None, "do": [{"do": "radio.play", "station": x["id"]}]}

        return {"faces": [key(x) for x in rows], "more": True}

    async def start(self):
        self.servers, self.seen, self.handle = [], {}, None
        self.current = self.where = self.url = self.title = None
        self.favorites = [station(s) for s in await self.storage.get("favorites", [])]
        await self._sync()
        self._publish()

    async def configure(self):
        await self._sync()

    def _chosen(self):
        return [{"value": s["id"], "label": s["name"]} for s in self.favorites]

    async def _sync(self):
        # The setting and the stars on the screens edit the same list, so a list saved before the setting existed seeds it.
        chosen = self.config.get("favorites")
        if not isinstance(chosen, list):
            self.config["favorites"] = self._chosen()
            return
        wanted = {}
        for o in chosen:
            sid, label = (o.get("value"), o.get("label")) if isinstance(o, dict) else (o, "")
            if sid and isinstance(sid, (str, int)):
                wanted.setdefault(str(sid), str(label or ""))
        if list(wanted)[:MAX_FAVORITES] == [s["id"] for s in self.favorites]:
            return
        found = []
        for sid, label in list(wanted.items())[:MAX_FAVORITES]:
            try:
                found.append(await self._station(sid))
            except ValueError as e:
                print(f"radio: can't keep {sid}: {e}", flush=True)
            except RuntimeError:
                found.append(station({"id": sid, "name": label}))
        self.favorites = found
        await self.storage.set("favorites", found)
        self._publish()

    async def stop(self):
        await self._halt()

    async def poll(self):
        if self.current and self.url:
            title = await self._now_playing(self.url)
            if title != self.title:
                self.title = title
                self._publish()

    def _publish(self):
        on = {self.current["id"]: True} if self.current else {}
        self.publish({"playing": bool(self.current), "station": self.current, "title": self.title, "output": self.where,
                      "on": on, "favorites": self.favorites})

    def routes(self):
        return [("GET", "stations", self._stations), ("GET", "outputs", self._outputs)]

    async def _discover(self):
        try:
            async with self.http.get(DISCOVERY, headers=HEADERS) as r:
                r.raise_for_status()
                names = [s.get("name") for s in await r.json(content_type=None) if isinstance(s, dict)]
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, TypeError):
            names = []
        names = list(dict.fromkeys(n for n in names if isinstance(n, str) and SERVER.fullmatch(n)))
        random.shuffle(names)
        return names or ["all.api.radio-browser.info"]

    async def _api(self, path, **params):
        if not self.servers:
            self.servers = await self._discover()
        for host in self.servers[:3]:
            try:
                async with self.http.get(f"https://{host}{path}", params=params, headers=HEADERS) as r:
                    r.raise_for_status()
                    return await r.json(content_type=None)
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
                self.servers.remove(host)
                self.servers.append(host)
        self.servers = []
        raise RuntimeError(self.t("radio.directory_unreachable"))

    def _remember(self, found):
        for s in found:
            self.seen.pop(s["id"], None)
            self.seen[s["id"]] = s
        while len(self.seen) > SEEN:
            self.seen.pop(next(iter(self.seen)))

    async def _station(self, sid):
        known = next((s for s in self.favorites if s["id"] == sid), None) or self.seen.get(sid)
        if known:
            return known
        found = [station(s) for s in await self._api(f"/json/stations/byuuid/{sid}") or [] if isinstance(s, dict)]
        if not found:
            raise ValueError(self.t("radio.station_not_found"))
        self._remember(found)
        return found[0]

    async def _stations(self, req):
        q = req.query.get("q", "").strip()[:100]
        params = {"limit": "30", "hidebroken": "true", "order": "clickcount", "reverse": "true", **({"name": q} if q else {})}
        try:
            found = [station(s) for s in await self._api("/json/stations/search", **params) if isinstance(s, dict)]
        except RuntimeError as e:
            if q:
                raise web.HTTPBadGateway(text=str(e))
            found = []
        self._remember(found)
        mine = {s["id"] for s in self.favorites}
        listed = [*self.favorites, *(s for s in found if s["id"] not in mine)] if not q else found
        return web.json_response([{**s, "value": s["id"], "label": s["name"], "icon": "star" if s["id"] in mine else "broadcast",
                                   "favorite": s["id"] in mine} for s in listed])

    async def _outputs(self, req):
        out = [{"value": "", "label": self.t("radio.the_extensions_output")}] if req.query.get("same") else []
        out.append({"value": "pc", "label": self.t("radio.this_pc"), "icon": "monitor"})
        return web.json_response(out + self.host.speaker_choices(self.host.screen_addresses()))

    async def _now_playing(self, url):
        try:
            async with self.http.get(url, headers={**HEADERS, "Icy-MetaData": "1"}) as r:
                every = int(r.headers.get("icy-metaint") or 0)
                if not 0 < every <= 256 * 1024:
                    return None
                await r.content.readexactly(every)
                size = (await r.content.readexactly(1))[0] * 16
                return stream_title(await r.content.readexactly(size)) if size else self.title
        except (aiohttp.ClientError, asyncio.TimeoutError, asyncio.IncompleteReadError, ValueError):
            return None

    async def _halt(self):
        playing = self.current
        handle, where, self.handle, self.current, self.url, self.title = self.handle, self.where, None, None, None, None
        if not playing:
            return
        if handle:
            handle[0]()
        elif where and (where == "screens" or where.startswith("screen:")):
            self.host.publish("sound", {"channel": "radio", "stop": True}, ips=[where[7:]] if where != "screens" else None)
        elif where and where != "pc":
            owner, _, target = where.partition(":")
            plugin = self.host.plugins.get(owner)
            if plugin and hasattr(plugin, "media"):
                try:
                    await plugin.media(target, "stop")
                except Exception as e:
                    print(f"radio: can't stop {where}: {e!r}", flush=True)

    async def _watch(self, handle):
        ok = await handle[1]
        if self.handle is not handle:
            return
        name = self.current["name"] if self.current else ""
        await self._halt()
        self._publish()
        if not ok:
            self.notify(self.t("radio.stream_stopped", name=name))

    @action("play", "radio.play_a_station", icon="broadcast", active="radio.on.{station}", fields=[
        field("station", "radio.station", kind="remote", url="/p/radio/stations?q={query}", min_chars=0, help="radio.station_help"),
        field("output", "radio.output", kind="remote", url="/p/radio/outputs?same=1", default="", advanced=True),
    ])
    async def play(self, station="", output=""):
        sid = str(station or "").strip()
        if not sid:
            raise ValueError(self.t("radio.pick_a_station"))
        if self.current and self.current["id"] == sid:
            await self._halt()
            self._publish()
            return
        found = await self._station(sid)
        try:
            url = str((await self._api(f"/json/url/{sid}") or {}).get("url") or found["url"])
        except (RuntimeError, AttributeError):
            url = found["url"]
        if not STREAM.fullmatch(url):
            raise ValueError(self.t("radio.no_stream"))
        where = str(output or self.config.get("output") or "pc")
        owner, _, target = where.partition(":")
        plugin = self.host.plugins.get(owner)
        on_screens = owner in ("screens", "screen")
        if where != "pc" and not on_screens and (not plugin or not target or not self.host.enabled(plugin)):
            raise ValueError(self.t("radio.speaker_unavailable"))
        await self._halt()
        if where == "pc":
            try:
                self.handle = await play(url)
            except LookupError:
                self._publish()
                raise ValueError(self.t("radio.no_player")) from None
            asyncio.ensure_future(self._watch(self.handle))
        elif on_screens:
            self.host.publish("sound", {"url": url, "channel": "radio"}, ips=[target] if target else None)
        else:
            await plugin.play_sound(target, url)
        self.current, self.where, self.url = found, where, url
        self._publish()
        self.refresh()

    @action("stop", "radio.stop_the_radio", icon="stop", short="radio.stop", active="radio.playing")
    async def stop_radio(self):
        await self._halt()
        self._publish()

    @action("favorite", "radio.add_or_remove_a_favorite", icon="star", hidden=True, fields=[field("station", "radio.station")])
    async def favorite(self, station=""):
        sid = str(station or "").strip()
        if any(s["id"] == sid for s in self.favorites):
            self.favorites = [s for s in self.favorites if s["id"] != sid]
        elif not sid:
            raise ValueError(self.t("radio.pick_a_station"))
        elif len(self.favorites) >= MAX_FAVORITES:
            raise ValueError(self.t("radio.too_many_favorites", n=MAX_FAVORITES))
        else:
            self.favorites = [*self.favorites, await self._station(sid)]
        await self.storage.set("favorites", self.favorites)
        self._publish()
        await self.host.set_config("radio", {"favorites": self._chosen()})

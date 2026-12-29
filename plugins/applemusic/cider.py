"""Cider, an Apple Music player for Windows, macOS and Linux, with an API made for remote controls."""
import asyncio
from urllib.parse import quote, urlencode

import aiohttp

from dashhub.toolkit.musicapp import AppError, card

SHOWN = 50
KINDS = {"songs": "track", "library-songs": "track", "albums": "album", "library-albums": "album", "playlists": "playlist",
         "library-playlists": "playlist", "artists": "artist", "stations": "playlist"}
SEARCHED = {"track": "songs", "album": "albums", "artist": "artists", "playlist": "playlists"}
SHELVES = {"playlists": "/v1/me/library/playlists", "tracks": "/v1/me/library/songs", "albums": "/v1/me/library/albums", "recent": "/v1/me/recent/played"}
REPEAT = ["off", "one", "all"]


def entry(row):
    a = row.get("attributes") or {}
    kind = KINDS.get(row.get("type"))
    if not kind or not a.get("name"):
        return None
    sub = a.get("artistName") or a.get("curatorName") or ""
    return card(f"{row['type']}:{row['id']}", kind, a["name"], sub, artwork(a.get("artwork")), dur=round((a.get("durationInMillis") or 0) / 1000))


def artwork(art):
    url = str((art or {}).get("url") or "").replace("{w}", "500").replace("{h}", "500").replace("{c}", "bb").replace("{f}", "jpg")
    return url if url.startswith("https://") else None


class Cider:
    def __init__(self, http, token, base="http://localhost:10767"):
        self.http, self.token, self.base, self.place = http, token, base, None

    async def _ask(self, method, path, body=None, wait=8):
        headers = {"apptoken": self.token} if self.token else {}
        try:
            async with self.http.request(method, f"{self.base}/api/v1/{path}", json=body, headers=headers, timeout=aiohttp.ClientTimeout(total=wait)) as r:
                if r.status in (401, 403):
                    raise AppError("token")
                if r.status >= 400:
                    raise AppError("not_answering")
                return await r.json(content_type=None) if r.status == 200 else {}
        except (aiohttp.ClientError, OSError, TimeoutError, ValueError) as e:
            raise AppError("closed") from e

    async def read(self):
        playing, now, volume = await asyncio.gather(*(self._ask("GET", f"playback/{x}", wait=2) for x in ("is-playing", "now-playing", "volume")))
        s = now.get("info") if isinstance(now.get("info"), dict) else {}
        repeat = s.get("repeatMode")
        return {"uri": f"songs:{(s.get('playParams') or {}).get('id') or s.get('name')}", "title": s.get("name"), "artist": s.get("artistName"),
                "album": s.get("albumName"), "art": artwork(s.get("artwork")), "playing": bool(playing.get("is_playing")),
                "pos": s.get("currentPlaybackTime"), "dur": (s.get("durationInMillis") or 0) / 1000, "liked": bool(s.get("inFavorites")),
                "shuffle": bool(s.get("shuffleMode")), "repeat": REPEAT[repeat] if repeat in (0, 1, 2) else "off", "volume": volume.get("volume"),
                "can": {"seek", "shuffle", "repeat", "like", "volume"}}

    async def command(self, name, value=None):
        if name == "seek":
            await self._ask("POST", "playback/seek", {"position": value})
        elif name == "volume":
            await self._ask("POST", "playback/volume", {"volume": value})
        elif name == "like":
            await self._ask("POST", "playback/set-rating", {"rating": int(value)})
        elif name == "shuffle":
            if bool((await self._ask("GET", "playback/shuffle-mode")).get("value")) != value:
                await self._ask("POST", "playback/toggle-shuffle")
        elif name == "repeat":
            for _ in REPEAT:
                if (await self._ask("GET", "playback/repeat-mode")).get("value") == REPEAT.index(value):
                    break
                await self._ask("POST", "playback/toggle-repeat")
        else:
            await self._ask("POST", f"playback/{'previous' if name == 'prev' else name}")

    async def play_uri(self, uri, within="", at=0):
        if uri.startswith("https://music.apple.com/"):
            return await self._ask("POST", "playback/play-url", {"url": uri})
        kind, _, number = uri.partition(":")
        if kind not in KINDS or not number:
            raise AppError("unknown")
        await self._ask("POST", "playback/play-item", {"type": kind, "id": number})

    async def _apple(self, path, **query):
        answer = await self._ask("POST", "amapi/run-v3", {"path": f"{path}?{urlencode(query)}" if query else path})
        return answer.get("data") if isinstance(answer.get("data"), dict) else {}

    async def _shelf(self, path, page, **query):
        start = int(page) if page.isdigit() else 0
        found = await self._apple(path, offset=start, **query)
        rows = found.get("data") or []
        return {"items": [c for c in map(entry, rows) if c], "next": str(start + len(rows)) if rows and found.get("next") else None}

    async def _country(self):
        if not self.place:
            self.place = ((await self._apple("/v1/me/storefront")).get("data") or [{}])[0].get("id")
        return self.place or "us"

    async def browse(self, view, page):
        if view not in SHELVES:
            raise AppError("unsupported")
        return await self._shelf(SHELVES[view], page, limit=10 if view == "recent" else SHOWN)

    async def item(self, uri, page):
        kind, _, number = uri.partition(":")
        if kind not in KINDS or not number:
            raise AppError("unknown")
        number = quote(number, safe="")
        if kind == "artists":
            return await self._shelf(f"/v1/catalog/{await self._country()}/artists/{number}/view/top-songs", page, limit=SHOWN)
        root = "/v1/me/library" if kind.startswith("library-") else f"/v1/catalog/{await self._country()}"
        return await self._shelf(f"{root}/{kind.removeprefix('library-')}/{number}/tracks", page, limit=SHOWN)

    async def search(self, q, kinds):
        found = (await self._apple(f"/v1/catalog/{await self._country()}/search", term=q, types=",".join(SEARCHED.values()), limit=10)).get("results") or {}
        return {kind: [c for c in map(entry, (found.get(SEARCHED[kind]) or {}).get("data") or []) if c] for kind in kinds}

"""What YouTube Music shows to anyone, without an account: the two apps can't be asked for it. It is the page's own service, with no promise from Google."""
import asyncio
import re
import time

import aiohttp

from dashhub.core import i18n
from dashhub.toolkit.musicapp import AppError, card

FILTERS = {"track": "EgWKAQIIAWoMEA4QChADEAQQCRAF", "album": "EgWKAQIYAWoMEA4QChADEAQQCRAF", "artist": "EgWKAQIgAWoMEA4QChADEAQQCRAF",
           "playlist": "EgWKAQIoAWoMEA4QChADEAQQCRAF"}
PAGES = (("MPRE", "album"), ("UC", "artist"), ("VL", "playlist"))
TYPED = ("album", "artist")
ALL_OF = {"album": "OLAK", "artist": "RDAO"}  # what plays every song: the playlist of an album, the shuffle of an artist
SHOWN = 10


def artwork(url, side=300):
    url = re.sub(r"=w\d+-h\d+|=s\d+", f"=w{side}-h{side}", str(url or ""))
    return url if url.startswith("https://") else None


def seconds(text):
    parts = str(text or "").split(":")
    return sum(int(p) * 60 ** i for i, p in enumerate(reversed(parts))) if len(parts) > 1 and all(p.isdigit() for p in parts) else 0


def said(text):
    return "".join(str(r.get("text") or "") for r in (text or {}).get("runs") or [])


def picture(holder):
    return artwork((((holder or {}).get("thumbnail") or {}).get("thumbnails") or [{}])[-1].get("url"))


def every(tree, key):
    if isinstance(tree, dict):
        for name, value in tree.items():
            if name == key:
                yield value
            else:
                yield from every(value, key)
    elif isinstance(tree, list):
        for value in tree:
            yield from every(value, key)


def columns(row, side):
    return [said((c.get(f"musicResponsiveListItem{side}ColumnRenderer") or {}).get("text")) for c in row.get(f"{side.lower()}Columns") or []]


def entry(row, art=None):
    name, *more = columns(row, "Flex") or [""]
    parts = more[0].split(" • ") if more else [""]
    art = picture((row.get("thumbnail") or {}).get("musicThumbnailRenderer")) or art
    video = (row.get("playlistItemData") or {}).get("videoId")
    if video:
        return card(f"song:{video}", "track", name, parts[0], art, dur=seconds((columns(row, "Fixed") or parts)[-1]))
    page = str(((row.get("navigationEndpoint") or {}).get("browseEndpoint") or {}).get("browseId") or "")
    kind = next((k for start, k in PAGES if page.startswith(start)), None)
    # An album and an artist start with the word for what they are.
    return card(f"{kind}:{page.removeprefix('VL')}", kind, name, " · ".join(parts[kind in TYPED:]), art) if kind else None


class Catalogue:
    def __init__(self, http, base="https://music.youtube.com"):
        self.http, self.base = http, base

    async def _ask(self, what, **body):
        client = {"clientName": "WEB_REMIX", "clientVersion": time.strftime("1.%Y%m%d.01.00", time.gmtime()), "hl": i18n.current()}
        try:
            async with self.http.post(f"{self.base}/youtubei/v1/{what}?prettyPrint=false", json={"context": {"client": client}, **body},
                                      timeout=aiohttp.ClientTimeout(total=8)) as r:
                if r.status >= 500 or r.status == 429:
                    raise AppError("not_answering")
                return await r.json(content_type=None) if r.status == 200 else {}
        except (aiohttp.ClientError, OSError, TimeoutError, ValueError) as e:
            raise AppError("not_answering") from e

    async def search(self, q, kinds):
        found = await asyncio.gather(*(self._ask("search", query=q, params=FILTERS[k]) for k in kinds))
        return {k: [c for c in map(entry, every(answer, "musicResponsiveListItemRenderer")) if c and c["type"] == k][:SHOWN] for k, answer in zip(kinds, found)}

    async def item(self, uri):
        """The songs of an album, an artist or a playlist, and the playlist that plays them all in the app."""
        kind, _, page = uri.partition(":")
        # shortcut: the first page of a playlist, about 100 songs. Follow its continuation once people ask for longer ones.
        found = await self._ask("browse", browseId=f"VL{page}" if kind == "playlist" else page)
        everything = page if kind == "playlist" else next((p for p in every(found, "playlistId") if str(p).startswith(ALL_OF[kind])), None)
        if kind == "album" and everything:
            # The page of an album gives the videos of its songs, its playlist gives the songs.
            return {**await self.item(f"playlist:{everything}"), "within": uri}
        header = next(every(found, "musicResponsiveHeaderRenderer"), {})
        art = picture((header.get("thumbnail") or {}).get("musicThumbnailRenderer"))
        # Under a playlist come songs that YouTube Music suggests.
        shelf = next(every(found, "musicPlaylistShelfRenderer"), found)
        songs = [c for c in (entry(row, art) for row in every(shelf, "musicResponsiveListItemRenderer")) if c and c["type"] == "track"]
        if not songs:
            raise AppError("yt_private" if kind == "playlist" else "not_answering")
        return {"items": songs, "within": uri, "list": everything, "next": None}

"""Pear Desktop, a YouTube Music app for Windows, macOS and Linux. Its API Server plugin is off until the user turns it on."""
import asyncio
import contextlib
import math
import time

import aiohttp

from dashhub.toolkit.musicapp import AppError, card

from .catalogue import artwork, picture, said, seconds

REPEAT = {"NONE": "off", "ALL": "all", "ONE": "one"}
CYCLE = ["off", "all", "one"]
NEXT = "INSERT_AFTER_CURRENT_VIDEO"
ADDED_WITHIN = 5


def loudness(level):
    """YouTube Music bends its volume to the ear: this gives back the position of its slider."""
    return min(100, max(0, round(25.52556 * math.log2(level + 7.13431) - 72.19224))) / 100


def queued(item):
    wrapped = ((item.get("playlistPanelVideoWrapperRenderer") or {}).get("primaryRenderer") or {})
    return item.get("playlistPanelVideoRenderer") or wrapped.get("playlistPanelVideoRenderer") or {}


class Pear:
    def __init__(self, http, client, token=None, base="http://127.0.0.1:26538"):
        self.http, self.client, self.token, self.base = http, client, token, base
        self.filling = None

    async def _ask(self, method, path, body=None, wait=8):
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        try:
            async with self.http.request(method, f"{self.base}/{path}", json=body, headers=headers,
                                         timeout=aiohttp.ClientTimeout(total=wait, sock_connect=1)) as r:
                if r.status in (401, 403):
                    raise AppError("yt_pair")
                if r.status >= 400:
                    raise AppError("not_answering")
                return await r.json(content_type=None) if r.status == 200 else None
        except (aiohttp.ClientConnectorError, aiohttp.ConnectionTimeoutError) as e:
            raise AppError("yt_closed") from e
        except (aiohttp.ClientError, OSError, TimeoutError, ValueError) as e:
            raise AppError("not_answering") from e

    async def _get(self, name):
        return await self._ask("GET", f"api/v1/{name}", wait=3) or {}

    async def _post(self, name, **body):
        await self._ask("POST", f"api/v1/{name}", body or None)

    async def close(self):
        self._stop_filling()

    async def pair(self):
        try:
            return await self._get("song")
        except AppError as e:
            if e.problem != "yt_pair":
                raise
        # Pear asks on the computer and holds its answer until someone clicks.
        self.token = (await self._ask("POST", f"auth/{self.client}", wait=60) or {}).get("accessToken")

    async def read(self):
        song = await self._get("song")
        if not song.get("videoId"):
            return {}
        like, shuffle, repeat, volume = await asyncio.gather(*map(self._get, ("like-state", "shuffle", "repeat-mode", "volume")))
        return {"uri": f"song:{song['videoId']}", "title": song.get("title"), "artist": song.get("artist"), "album": song.get("album"),
                "art": artwork(song.get("imageSrc"), 544), "playing": song.get("isPaused") is False, "pos": song.get("elapsedSeconds"),
                "dur": song.get("songDuration"), "liked": like.get("state") == "LIKE", "disliked": like.get("state") == "DISLIKE",
                "shuffle": bool(shuffle.get("state")), "repeat": REPEAT.get(repeat.get("mode"), "off"), "volume": loudness(volume.get("state") or 0),
                "views": song.get("views"),
                "published": song.get("uploadDate"), "can": {"seek", "shuffle", "repeat", "volume", "queue", *(("like", "dislike") if like.get("state") else ())}}

    async def command(self, name, value=None):
        if name == "seek":
            await self._post("seek-to", seconds=value)
        elif name == "volume":
            await self._post("volume", volume=round(value * 100))
        elif name in ("like", "dislike"):
            # Each of the two buttons takes its own mark back when it is already there.
            if ((await self._get("like-state")).get("state") == name.upper()) != value:
                await self._post(name)
        elif name == "shuffle":
            if bool((await self._get("shuffle")).get("state")) != value:
                await self._post("shuffle")
        elif name == "repeat":
            now = REPEAT.get((await self._get("repeat-mode")).get("mode"), "off")
            if taps := (CYCLE.index(value) - CYCLE.index(now)) % len(CYCLE):
                await self._post("switch-repeat", iteration=taps)
        else:
            await self._post("previous" if name == "prev" else name)

    async def _queue(self):
        items = [queued(i) for i in (await self._get("queue")).get("items") or []]
        return items, next((i for i, item in enumerate(items) if item.get("selected")), 0)

    async def _added(self, video, where="INSERT_AT_END"):
        """Pear answers before the song is in its queue."""
        before = len((await self._queue())[0])
        await self._post("queue", videoId=video, insertPosition=where)
        until = time.monotonic() + ADDED_WITHIN
        while time.monotonic() < until:
            await asyncio.sleep(0.1)
            if len((await self._queue())[0]) > before:
                return
        raise AppError("not_answering")

    @staticmethod
    def _spot(items, now, video):
        return next((i for i in (*range(now, len(items)), *range(min(now, len(items)))) if items[i].get("videoId") == video), None)

    async def _jump(self, video):
        at = self._spot(*await self._queue(), video)
        if at is None:
            raise AppError("yt_gone")
        await self._ask("PATCH", "api/v1/queue", {"index": at})

    async def play_song(self, video):
        self._stop_filling()
        if self._spot(*await self._queue(), video) is None:
            await self._added(video, NEXT)
        await self._jump(video)

    async def play_list(self, catalogue, uri, video=None):
        try:
            songs = [c["uri"].partition(":")[2] for c in (await catalogue.item(uri))["items"]]
        except AppError:
            if not video:
                raise
            return await self.play_song(video)
        first = songs.index(video) if video in songs else 0
        self._stop_filling()
        await self._ask("DELETE", "api/v1/queue")
        await self._added(songs[first])
        await self._jump(songs[first])
        self.filling = asyncio.create_task(self._fill(songs[first + 1:]))

    async def _fill(self, songs):
        # Pear takes one song at a time. The first one already plays meanwhile.
        for video in songs:
            with contextlib.suppress(AppError):
                await self._added(video)

    def _stop_filling(self):
        if self.filling:
            self.filling.cancel()
            self.filling = None

    async def queue(self):
        items, now = await self._queue()
        return [card(f"song:{item['videoId']}", "track", said(item.get("title")), said(item.get("shortBylineText")), picture(item),
                     dur=seconds(said(item.get("lengthText"))), spot=i) for i, item in enumerate(items) if i >= now and item.get("videoId")]

    async def playlists(self):
        raise AppError("yt_ytmd")

    async def add(self, video):
        await self._added(video)

    async def play_next(self, video, spot=None):
        items, now = await self._queue()
        if spot is None:
            return await self._added(video, NEXT)
        await self._ask("PATCH", f"api/v1/queue/{self._check(items, video, spot)}", {"toIndex": now + 1})

    async def unqueue(self, video, spot):
        items, _ = await self._queue()
        await self._ask("DELETE", f"api/v1/queue/{self._check(items, video, spot)}")

    @staticmethod
    def _check(items, video, spot):
        if not 0 <= spot < len(items) or items[spot].get("videoId") != video:
            raise AppError("yt_gone")
        return spot

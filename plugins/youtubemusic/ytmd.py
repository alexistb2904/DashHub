"""YouTube Music Desktop App (ytmdesktop.app). Its companion server answers one question every few seconds, and pushes each change over Socket.IO."""
import asyncio
import json
import time

import aiohttp

from dashhub.toolkit.musicapp import AppError, card

from .catalogue import artwork, seconds

REPEAT = ["off", "all", "one"]
LIKES = {0: "dislike", 2: "like"}
ROOM = "/api/v1/realtime"
LISTED_EVERY = 35


class Ytmd:
    def __init__(self, http, client, token=None, base="http://127.0.0.1:9863"):
        self.http, self.client, self.token, self.base = http, client, token, base
        self.ws, self.state, self.line, self.wanted = None, {}, asyncio.Lock(), None
        self.shelf, self.listed = [], float("-inf")

    async def _ask(self, method, path, body=None, wait=8, refused="yt_pair"):
        headers = {"Authorization": self.token} if self.token else {}
        try:
            async with self.http.request(method, f"{self.base}/{path}", json=body, headers=headers,
                                         timeout=aiohttp.ClientTimeout(total=wait, sock_connect=1)) as r:
                if r.status in (401, 403):
                    raise AppError(refused)
                if r.status == 429:
                    raise AppError("starting")
                if r.status >= 400:
                    raise AppError("not_answering")
                return await r.json(content_type=None) if r.status == 200 else None
        except (aiohttp.ClientConnectorError, aiohttp.ConnectionTimeoutError) as e:
            raise AppError("yt_closed") from e
        except (aiohttp.ClientError, OSError, TimeoutError, ValueError) as e:
            raise AppError("not_answering") from e

    async def close(self):
        ws, self.ws = self.ws, None
        if ws:
            await ws.close()

    async def pair(self):
        try:
            return await self.read()
        except AppError as e:
            if e.problem != "yt_pair":
                raise
        self.token = None
        asked = await self._ask("POST", "api/v1/auth/requestcode", {"appId": self.client, "appName": "DashHub", "appVersion": "1.0.0"}, refused="yt_server")
        self.token = (await self._ask("POST", "api/v1/auth/request", {"appId": self.client, "code": asked["code"]}, wait=40) or {}).get("token")

    async def _listen(self):
        await self.close()
        self.state = await self._ask("GET", "api/v1/state", wait=3) or {}
        try:
            self.ws = await self.http.ws_connect(f"{self.base}/socket.io/?EIO=4&transport=websocket", timeout=aiohttp.ClientWSTimeout(ws_close=1))
            await self.ws.send_str(f"40{ROOM},{json.dumps({'token': self.token})}")
        except (aiohttp.ClientError, OSError, TimeoutError) as e:
            raise AppError("not_answering") from e

    async def _catch_up(self):
        while True:
            try:
                msg = await self.ws.receive(timeout=0.02)
            except TimeoutError:
                return
            if msg.type != aiohttp.WSMsgType.TEXT:
                return await self._listen()
            if msg.data == "2":
                await self.ws.send_str("3")
            elif msg.data.startswith(f"42{ROOM},"):
                name, *given = json.loads(msg.data.partition(",")[2])
                if name == "state-update":
                    self.state = given[0]

    async def read(self):
        if not self.token:
            await self._ask("GET", "metadata", wait=3)
            raise AppError("yt_pair")
        if self.ws is None or self.ws.closed:
            await self._listen()
        await self._catch_up()
        video, player = self.state.get("video"), self.state.get("player") or {}
        if not video:
            return {}
        queue, like = player.get("queue") or {}, LIKES.get(video.get("likeStatus"))
        repeat = queue.get("repeatMode")
        return {"uri": f"song:{video.get('id')}", "title": video.get("title"), "artist": video.get("author"), "album": video.get("album"),
                "art": artwork((video.get("thumbnails") or [{}])[-1].get("url"), 544), "playing": player.get("trackState") in (1, 2),
                "pos": player.get("videoProgress"), "dur": video.get("durationSeconds"), "liked": like == "like", "disliked": like == "dislike",
                "shuffle": bool(queue.get("shuffleEnabled")), "repeat": REPEAT[repeat] if repeat in (0, 1, 2) else "off",
                "volume": (player.get("volume") or 0) / 100, "can": {"seek", "shuffle", "repeat", "volume", "like", "dislike"}}

    async def _send(self, command, data=None):
        body = {"command": command} if data is None else {"command": command, "data": data}
        for last in (False, False, True):
            try:
                return await self._ask("POST", "api/v1/command", body)
            except AppError as e:
                if e.problem != "starting" or last:
                    raise
                await asyncio.sleep(0.5)

    async def command(self, name, value=None):
        if name == "volume":
            # The app takes two commands a second: of a moving slider, only the latest position is worth one.
            self.wanted = value
            async with self.line:
                return await self._send("setVolume", round(value * 100)) if self.wanted == value else None
        now = await self.read()
        if name in ("like", "dislike", "shuffle"):
            if now.get({"like": "liked", "dislike": "disliked"}.get(name, name)) != value:
                await self._send({"like": "toggleLike", "dislike": "toggleDislike"}.get(name, name))
        elif name == "seek":
            await self._send("seekTo", min(value, now.get("dur") or value))
        elif name == "repeat":
            await self._send("repeatMode", REPEAT.index(value))
        else:
            await self._send("previous" if name == "prev" else name)

    def _items(self):
        queue = (self.state.get("player") or {}).get("queue") or {}
        return [*(queue.get("items") or []), *(queue.get("automixItems") or [])], max(0, queue.get("selectedItemIndex") or 0)

    async def play_song(self, video):
        items, now = self._items()
        at = next((i for i in (*range(now, len(items)), *range(min(now, len(items)))) if (items[i] or {}).get("videoId") == video), None)
        await (self._send("changeVideo", {"videoId": video}) if at is None else self._send("playQueueIndex", at))

    async def play_list(self, catalogue, uri, video=None):
        kind, _, page = uri.partition(":")
        everything = page if kind == "playlist" else (await catalogue.item(uri))["list"]
        await self._send("changeVideo", {k: v for k, v in (("videoId", video), ("playlistId", everything)) if v})

    async def queue(self):
        items, now = self._items()
        return [card(f"song:{item['videoId']}", "track", item.get("title"), item.get("author"), artwork((item.get("thumbnails") or [{}])[-1].get("url")),
                     dur=seconds(item.get("duration"))) for item in items[now:] if item and item.get("videoId")]

    async def playlists(self):
        # The app only gives them once every 30 seconds.
        if time.monotonic() - self.listed > LISTED_EVERY:
            self.shelf = [card(f"playlist:{p['id']}", "playlist", p.get("title")) for p in await self._ask("GET", "api/v1/playlists") or []]
            self.listed = time.monotonic()
        return self.shelf

    async def add(self, video):
        raise AppError("yt_pear")

    async def play_next(self, video, spot=None):
        raise AppError("yt_pear")

    async def unqueue(self, video, spot):
        raise AppError("yt_pear")

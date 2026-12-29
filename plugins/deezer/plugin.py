import asyncio
import contextlib
import re
import time
from urllib.parse import urlsplit

import aiohttp

from dashhub.api import action, field
from dashhub.toolkit.musicapp import AppError, MusicApp, card, presets, widgets

from . import link

VIEWS = ["playlists", "tracks", "albums", "artists"]
FOLDERS = {"album": "cover", "artist": "artist", "playlist": "playlist"}
LINK = re.compile(r"(track|album|artist|playlist)[/:](-?\d+)")
SHORT = ("link.deezer.com", "deezer.page.link")
REPEAT = ["off", "all", "one"]
SHOWN = 50
LOOKED_EVERY = 10
FRESH = 120


def picture(md5, folder="cover"):
    return f"https://cdn-images.dzcdn.net/images/{folder}/{md5}/500x500-000000-80-0-0.jpg" if re.fullmatch(r"[0-9a-f]{32}", str(md5 or "")) else None


def entry(row, kind):
    if kind == "track":
        title = " ".join(x for x in (row.get("SNG_TITLE"), row.get("VERSION")) if x)
        return card(f"track:{row['SNG_ID']}", kind, title, row.get("ART_NAME"), picture(row.get("ALB_PICTURE")), dur=int(row.get("DURATION") or 0))
    if kind == "album":
        return card(f"album:{row['ALB_ID']}", kind, row.get("ALB_TITLE"), row.get("ART_NAME"), picture(row.get("ALB_PICTURE")))
    if kind == "artist":
        return card(f"artist:{row['ART_ID']}", kind, row.get("ART_NAME"), "", picture(row.get("ART_PICTURE"), "artist"))
    return card(f"playlist:{row['PLAYLIST_ID']}", kind, row.get("TITLE"), row.get("PARENT_USERNAME"),
                picture(row.get("PLAYLIST_PICTURE"), row.get("PICTURE_TYPE") or "playlist"))


def entries(found, kind):
    return [entry(row, kind) for row in (found or {}).get("data") or [] if isinstance(row, dict)]


class Deezer(MusicApp):
    id = "deezer"
    name = "deezer.name"
    icon = "deezer"
    description = "deezer.description"
    app = "Deezer"
    keywords = ("music", "flow")
    setup_help = "deezer.setup_help"
    widgets = widgets("deezer", VIEWS)
    presets = presets("deezer")
    settings = [field("relink", "deezer.relink", kind="bool", default=False, help="deezer.relink_help")]

    async def start(self):
        await super().start()
        # The library has a line of its own: a long list must not hold back the pause button.
        self.page, self.shelf = link.Page(self.http), link.Page(self.http)
        self.looked, self.found, self.relinked, self.opening = 0, [], None, asyncio.Lock()

    async def stop(self):
        await self.page.close()
        await self.shelf.close()

    async def _run(self, op, **args):
        try:
            return await self.page.run(op, **args)
        except link.Unlinked:
            raise AppError("unlinked") from None

    async def _list(self, op, **args):
        try:
            return await self.shelf.run(op, **args)
        except link.Unlinked:
            raise AppError("unlinked") from None

    async def read(self):
        try:
            now = await self.page.run("state")
        except link.Unlinked:
            if time.monotonic() - self.looked > LOOKED_EVERY:
                self.looked, self.found = time.monotonic(), await asyncio.to_thread(link.running)
            if not self.found:
                raise AppError("closed") from None
            await self._relink()
            raise AppError("unlinked") from None
        can = {"like", "volume", *(("seek",) if now["seek"] else ()), *(() if now["radio"] else ("shuffle", "repeat"))}
        return {"uri": f"track:{now['id']}", "title": now["title"] if now["id"] else "", "artist": now["artist"], "album": now["album"],
                "art": picture(now["picture"]), "playing": now["playing"], "pos": now["pos"], "dur": float(now["dur"] or 0), "liked": now["liked"],
                "shuffle": now["shuffle"], "repeat": REPEAT[now["repeat"]] if now["repeat"] in (0, 1, 2) else "off", "volume": now["volume"], "can": can}

    async def _relink(self):
        """Deezer has just been opened by hand: starting it again now interrupts nothing yet. Once per run of Deezer."""
        main = self._main(self.found)
        if self.config.get("relink") and not self.opening.locked() and self.relinked != main and time.time() - main[1] < FRESH:
            self.relinked = main
            with contextlib.suppress(AppError):
                await self.open()

    @staticmethod
    def _main(found):
        return (found[0].pid, found[0].info["create_time"] or 0) if found else None

    async def command(self, name, value=None):
        await self._run(name, value=REPEAT.index(value) if name == "repeat" else value)

    async def play_uri(self, uri, within="", at=0):
        if uri in ("flow", "loved"):
            return await self._run("start", type=uri, id="", index=0, track=None)
        if urlsplit(uri).hostname in SHORT:
            with contextlib.suppress(aiohttp.ClientError, TimeoutError):
                async with self.http.get(uri, timeout=aiohttp.ClientTimeout(total=5)) as r:
                    uri = str(r.url)
        found = LINK.search(uri)
        if not found:
            raise AppError("unknown")
        kind, number = found.groups()
        around = LINK.fullmatch(within)
        if kind == "track" and (around or within == "loved"):
            return await self._run("start", type=around[1].replace("artist", "topArtistFull") if around else "loved", id=around[2] if around else "", index=max(0, at), track=number)
        await self._run("start", type="topArtistFull" if kind == "artist" else kind, id=number, index=0, track=None)

    async def browse(self, view, page):
        if view not in VIEWS:
            raise AppError("unsupported")
        start = int(page) if page.isdigit() else 0
        found = await self._list("browse", view=view, start=start, nb=SHOWN)
        out = {"items": entries(found, view.removesuffix("s")), "next": None}
        if view == "tracks":
            out.update(within="loved", next=self._next(found, start))
        return out

    @staticmethod
    def _next(found, start):
        after = start + len((found or {}).get("data") or [])
        return str(after) if start < after < int((found or {}).get("total") or 0) else None

    async def item(self, uri, page):
        found = LINK.fullmatch(uri)
        if not found and uri != "loved":
            raise AppError("unknown")
        kind, number = found.groups() if found else ("loved", "")
        start = int(page) if page.isdigit() else 0
        songs = await self._list("item", type=kind, id=number, start=start, nb=SHOWN)
        return {"items": entries(songs, "track"), "within": uri, "next": self._next(songs, start)}

    async def search(self, q, kinds):
        found = [await self._list("search", q=q, output=kind.upper(), nb=10) for kind in kinds]
        return {kind: entries(rows, kind) for kind, rows in zip(kinds, found)}

    async def open(self):
        async with self.opening:
            try:
                await self._open()
            finally:
                # The Deezer that DashHub has just started is not one to restart again, even when its port never answers.
                self.relinked = self._main(await asyncio.to_thread(link.running))

    async def _open(self):
        try:
            return await self._run("state")
        except AppError as e:
            if e.problem == "signed_out":
                raise
            if e.problem == "unlinked":
                await asyncio.to_thread(link.restart)
        self.looked = 0
        until = time.monotonic() + 40
        while time.monotonic() < until:
            await asyncio.sleep(1)
            try:
                return await self._run("state")
            except AppError as e:
                if e.problem == "signed_out":
                    raise
        raise AppError("not_answering")

    @action("flow", "deezer.play_flow", icon="deezer", short="deezer.flow")
    async def flow(self):
        await self.play(uri="flow")

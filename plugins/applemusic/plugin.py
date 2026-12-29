import sys
import time

from aiohttp import web

from dashhub.api import field
from dashhub.toolkit.musicapp import AppError, MusicApp, presets, widgets

from .cider import Cider

LOOKED_EVERY = 10


class AppleMusic(MusicApp):
    id = "applemusic"
    name = "applemusic.name"
    icon = "applemusic"
    description = "applemusic.description"
    app = "Apple Music"
    reads = ("media",)
    keywords = ("music", "itunes", "cider")
    setup_help = "applemusic.setup_help"
    widgets = widgets("applemusic", ["playlists", "tracks", "albums", "recent"])
    presets = presets("applemusic")
    settings = [field("token", "applemusic.token", kind="secret", help="applemusic.token_help")]

    async def start(self):
        await super().start()
        self.cider, self.looked = Cider(self.http, self.config.get("token")), float("-inf")
        self.own = self._system()
        self.player = self.own

    def _system(self):
        if sys.platform == "win32":
            from .windows import AppleMusic as App

            return App(self)
        if sys.platform == "darwin":
            from .macos import Music

            return Music()
        return None

    async def stop(self):
        if hasattr(self.own, "close"):
            self.own.close()

    async def configure(self):
        self.cider, self.looked = Cider(self.http, self.config.get("token")), float("-inf")
        await super().configure()

    async def read(self):
        # Cider answers more than Apple's own app, so it goes first while it is open.
        if self.player is self.cider or self.own is None or time.monotonic() - self.looked > LOOKED_EVERY:
            self.looked = time.monotonic()
            try:
                now = await self.cider.read()
                self.player = self.cider
                return now
            except AppError as e:
                if e.problem == "token" or self.own is None:
                    self.player = self.cider
                    raise
        self.player = self.own
        return await self.own.read()

    def routes(self):
        return [*super().routes(), ("GET", "art", self._art)]

    async def _art(self, _req):
        found = await self.own.art() if hasattr(self.own, "art") else None
        if not found:
            raise web.HTTPNotFound()
        return web.Response(body=found[0], content_type=found[1], headers={"Cache-Control": "max-age=3600"})

    async def command(self, name, value=None):
        await self.player.command(name, value)

    async def play_uri(self, uri, within="", at=0):
        await self._any().play_uri(uri, within, at)

    async def browse(self, view, page):
        return await self._any().browse(view, page)

    async def item(self, uri, page):
        return await self._any().item(uri, page)

    async def search(self, q, kinds):
        return await self._any().search(q, kinds)

    def _any(self):
        return self.player or self.cider

    async def open(self):
        if self.own is None:
            raise AppError("missing")
        await self.own.open()

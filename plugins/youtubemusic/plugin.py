import asyncio
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

from dashhub.api import action, button, field
from dashhub.toolkit.musicapp import STATES, AppError, MusicApp, presets, processes, widgets

from .catalogue import Catalogue
from .pear import Pear
from .ytmd import Ytmd

URI = re.compile(r"(song|album|artist|playlist):([\w-]+)")
VIDEO = re.compile(r"(?:[?&]v=|youtu\.be/)([\w-]{11})(?![\w-])")
LISTS = (("playlist", re.compile(r"[?&]list=([\w-]+)")), ("artist", re.compile(r"/channel/(UC[\w-]+)")), ("album", re.compile(r"/browse/(MPRE[\w-]+)")))
SONG = field("uri", "youtubemusic.song", kind="remote", url="/p/youtubemusic/find?q={query}&kinds=track", custom=True)
NOTES = {"youtubemusic.player": "shared.music_yt_closed", "youtubemusic.search": "shared.music_yt_closed", "youtubemusic.library": "shared.music_yt_ytmd",
         "youtubemusic.queue": "youtubemusic.queue_note", "youtubemusic.about": "shared.music_yt_pear"}
LOOKED_EVERY = 10
STARTS_WITHIN = 40


def running():
    return processes("youtube music", "youtube-music", "youtube music desktop app", "youtube-music-desktop-app")


def launch(known):
    if sys.platform == "win32":
        exe = next((p for p in (known, Path(os.environ.get("LOCALAPPDATA", "")) / "Programs/youtube-music/YouTube Music.exe") if p and Path(p).is_file()), None)
        command = [str(exe)] if exe else None
    elif sys.platform == "darwin":
        app = next((a for a in ("YouTube Music", "YouTube Music Desktop App") for root in ("/Applications", Path.home() / "Applications")
                    if (Path(root) / f"{a}.app").is_dir()), None)
        command = ["open", "-a", app] if app else None
    else:
        exe = shutil.which("youtube-music") or shutil.which("youtube-music-desktop-app")
        command = [exe] if exe else None
    if not command:
        raise AppError("yt_closed")
    detached = {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP} if sys.platform == "win32" else {"start_new_session": True}
    subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **detached)


def read_link(text):
    """The song and the list behind a link of YouTube Music, or behind the address DashHub gives to what it lists."""
    own, video = URI.fullmatch(text), VIDEO.search(text)
    if own:
        return (own[2], None) if own[1] == "song" else (None, text)
    around = next((f"{kind}:{found[1]}" for kind, link in LISTS if (found := link.search(text))), None)
    return video and video[1], around


class YouTubeMusic(MusicApp):
    id = "youtubemusic"
    name = "youtubemusic.name"
    icon = "youtubemusic"
    description = "youtubemusic.description"
    app = "YouTube Music"
    keywords = ("music", "youtube", "pear desktop", "ytmdesktop")
    setup_help = "shared.music_yt_server"
    private_storage = True
    experimental = False
    suggested = "queue"
    widgets = [{**w, "note": NOTES[w["type"]]} for w in (
        *widgets("youtubemusic", ["playlists"], extra=["dislike"]),
        dict(type="youtubemusic.queue", label="youtubemusic.queue", icon="queue", w=4, h=4, fields=[],
             may=[f"youtubemusic.{a}" for a in ("play", "play_next", "unqueue", "connect")]),
        dict(type="youtubemusic.about", label="youtubemusic.about", icon="info", w=6, h=4, fields=[], may=["youtubemusic.connect"]))]
    presets = [*presets("youtubemusic"), button("youtubemusic.back_15", "undo", "youtubemusic.skip_by", seconds=-15),
               button("youtubemusic.forward_30", "redo", "youtubemusic.skip_by", seconds=30)]

    async def start(self):
        await super().start()
        kept = await self.storage.get("link", {})
        # The apps give a key again to a name they know, without asking: the name has to be one that nobody guesses.
        self.link = {"client": f"dashhub-{secrets.token_hex(8)}", **kept}
        self.apps = [Pear(self.http, self.link["client"], self.link.get("Pear")), Ytmd(self.http, self.link["client"], self.link.get("Ytmd"))]
        self.catalogue = Catalogue(self.http)
        self.player, self.opening = self.apps[0], asyncio.Lock()
        self.looked, self.found = float("-inf"), []

    async def stop(self):
        for app in self.apps:
            await app.close()

    async def _first(self, call):
        for app in sorted(self.apps, key=lambda a: a is not self.player):
            try:
                out = await getattr(app, call)()
            except AppError as e:
                if e.problem == "yt_closed":
                    continue
                self.player = app
                raise
            self.player = app
            return out
        raise AppError("yt_closed")

    async def read(self):
        try:
            return await self._first("read")
        except AppError as e:
            if e.problem != "yt_closed":
                raise
        if time.monotonic() - self.looked > LOOKED_EVERY:
            self.looked, self.found = time.monotonic(), await asyncio.to_thread(running)
        raise AppError("yt_server" if self.found else "yt_closed")

    def _state(self):
        return {**super()._state(), **{k: self.now.get(k) for k in ("disliked", "views", "published")}}

    async def command(self, name, value=None):
        await self.player.command(name, value)

    async def play_uri(self, uri, within="", at=0):
        video, around = read_link(uri)
        if video and not around:
            around = read_link(within)[1]
        if around:
            await self.player.play_list(self.catalogue, around, video)
        elif video:
            await self.player.play_song(video)
        else:
            raise AppError("unknown")

    async def browse(self, view, page):
        if view not in ("queue", "playlists"):
            raise AppError("unsupported")
        return {"items": await (self.player.queue() if view == "queue" else self.player.playlists()), "next": None}

    async def item(self, uri, page):
        if not URI.fullmatch(uri) or uri.startswith("song:"):
            raise AppError("unknown")
        return await self.catalogue.item(uri)

    async def search(self, q, kinds):
        return await self.catalogue.search(q, kinds)

    async def open(self):
        async with self.opening:
            try:
                await self._first("pair")
            except AppError as e:
                if e.problem != "yt_closed":
                    raise
                await self._launch()
            self.looked, exe = float("-inf"), next((p.info["exe"] for p in await asyncio.to_thread(running) if p.info["exe"]), None)
            self.link = {**self.link, **{type(a).__name__: a.token for a in self.apps}, "exe": exe or self.link.get("exe")}
            await self.storage.set("link", self.link)

    async def _launch(self):
        if await asyncio.to_thread(running):
            raise AppError("yt_server")
        await asyncio.to_thread(launch, self.link.get("exe"))
        until = time.monotonic() + STARTS_WITHIN
        while time.monotonic() < until:
            await asyncio.sleep(1)
            try:
                return await self._first("pair")
            except AppError as e:
                if e.problem != "yt_closed":
                    raise
        raise AppError("yt_server")

    @action("dislike", "youtubemusic.dislike_or_not", icon="thumb-down", short="shared.music_dislike", active="youtubemusic.disliked", fields=[STATES])
    async def dislike(self, state="toggle"):
        await self._fresh()
        on = not self.now.get("disliked") if state == "toggle" else state == "on"
        await self._do("dislike", on, disliked=on, **({"liked": False} if on else {}))

    async def _change(self, name, uri, *spot):
        video = read_link(str(uri).strip())[0] if uri else str(self.now.get("uri") or "").partition(":")[2]
        await self._fresh()
        if not video:
            raise AppError("unknown", self._say("unknown"))
        await self._ask(getattr(self.player, name)(video, *spot))
        self.rev += 1
        self.publish(self._state())

    @action("queue", "youtubemusic.add_to_the_queue", icon="queue", fields=[SONG])
    async def queue(self, uri=""):
        await self._change("add", uri)

    @action("play_next", "youtubemusic.play_a_song_next", icon="arrow-up", fields=[SONG])
    async def play_next(self, uri="", spot=None):
        await self._change("play_next", uri, None if spot is None else int(spot))

    # Sent by the queue of the screens, never asked in the editor.
    play_next._dh["legacy"] = ["spot"]

    @action("unqueue", "shared.music_remove_from_queue", icon="x", hidden=True, fields=[SONG, field("spot", "shared.music_queue", kind="number")])
    async def unqueue(self, uri="", spot=0):
        await self._change("unqueue", uri, int(spot))

    @action("skip_by", "youtubemusic.jump_forward_or_back", icon="redo", fields=[
        field("seconds", "youtubemusic.seconds_to_jump", kind="number", default=15, help="youtubemusic.seconds_to_jump_help")])
    async def skip_by(self, seconds=15):
        await self._fresh()
        at = self.progress["pos"] + (time.time() - self.progress["at"] if self.progress["playing"] else 0)
        await self.seek(at + float(seconds))

    @action("volume_to", "youtubemusic.set_the_volume", icon="volume", fields=[field("level", "youtubemusic.volume_in_percent", kind="number", default=50)])
    async def volume_to(self, level=50):
        await self.volume(float(level) / 100)

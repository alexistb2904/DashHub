import asyncio
import hashlib
import io
import json
import random
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import quote

from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, button, field

if sys.platform == "win32":
    from .engine_windows import Engine
elif sys.platform.startswith("linux"):
    from .engine_linux import Engine
else:
    raise ImportError("Wallpaper Engine only runs on Windows, and on Linux with linux-wallpaperengine")

LONGEST = 1920
THUMB, LARGE = 360, 1080
KEPT = 40
RETRY = 600
WALLPAPERS = "/p/wallpaperengine/library"
MONITOR = field("monitor", "wallpaperengine.monitor", kind="remote", url="/p/wallpaperengine/monitors", default="")


def read_project(folder):
    try:
        project = json.loads((folder / "project.json").read_text("utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return {}
    return project if isinstance(project, dict) else {}


def preview_of(folder, project):
    file = folder / Path(str(project.get("preview") or "preview.jpg")).name
    return file if file.is_file() else None


def scan(roots):
    out = {}
    for root in roots:
        for folder in root.iterdir() if root.is_dir() else ():
            project = read_project(folder)
            if folder.name not in out and (project.get("file") or project.get("dependency")):
                preview = preview_of(folder, project)
                out[folder.name] = {"id": folder.name, "title": str(project.get("title") or folder.name).strip(), "folder": folder,
                                    "preview": preview, "v": int(preview.stat().st_mtime) if preview else 0}
    return dict(sorted(out.items(), key=lambda item: item[1]["title"].casefold()))


def thumbnail(file, longest=THUMB):
    """A preview comes from the author of the wallpaper: it is always drawn again, never sent as it is."""
    from PIL import Image, ImageOps

    with Image.open(file, formats=("JPEG", "PNG", "GIF", "WEBP", "BMP")) as image:
        image.draft("RGB", (longest, longest))
        side = min(longest, *image.size)
        picture = ImageOps.fit(image.convert("RGB"), (side, side))
    out = io.BytesIO()
    picture.save(out, "JPEG", quality=82)
    return out.getvalue()


class WallpaperEngine(Plugin):
    id = "wallpaperengine"
    name = "wallpaperengine.name"
    keywords = ["Steam", "linux-wallpaperengine", "wallpaper"]
    icon = "image"
    description = "wallpaperengine.description"
    interval = Engine.interval
    opt_in = True
    on_demand = True
    stream_deck_support = {"wallpaperengine.library": "keys", "wallpaperengine.current": "keys"}
    presets = [button("wallpaperengine.set_wallpaper", "image", "wallpaperengine.set", wallpaper="", monitor="")]
    widgets = [
        dict(type="wallpaperengine.current", may=["wallpaperengine.set", "wallpaperengine.random"], label="wallpaperengine.current", icon="image", w=6, h=4, fields=[
            MONITOR,
            field("tap", "wallpaperengine.tap", kind="select", default="list", choices=[
                ["list", "wallpaperengine.tap_list"], ["random", "wallpaperengine.tap_random"], ["none", "wallpaperengine.tap_none"]]),
            field("title", "wallpaperengine.show_title", kind="bool", default=True)]),
        dict(type="wallpaperengine.library", may=["wallpaperengine.set"], label="wallpaperengine.library", icon="grid", w=8, h=6, fields=[
            field("wallpapers", "wallpaperengine.shown", kind="remote", multi=True, url=WALLPAPERS, help="wallpaperengine.shown_help"),
            MONITOR]),
    ]

    async def start(self):
        self.engine = Engine()
        self.token = self.drawing = None
        self.paused = self.muted = False
        self.screens, self.library, self.stamp, self.failed = [], {}, None, {}
        self.lock = asyncio.Lock()
        self.pictures = self.data_dir / "wallpaperengine"
        self.pictures.mkdir(exist_ok=True)

    async def stop(self):
        if self.drawing:
            self.drawing.cancel()

    def _desktop(self):
        desktop = getattr(self.host, "desktop", None)
        return desktop if desktop and desktop.options["on"] else None

    def wanted(self):
        return bool(self._desktop())

    def status(self):
        problem = self.engine.problem()
        return ("warn", self.t(f"wallpaperengine.problem_{problem}")) if problem else self.error

    # State

    async def poll(self):
        if self.engine.problem():
            return {"running": False}
        # The keys of a Stream Deck read the list from memory, and only the editor asks for it otherwise
        if any(self.deck_widgets("library")):
            await self._library()
        token = await asyncio.to_thread(self.engine.token)
        if token == self.token:
            return None
        try:
            screens = await self.engine.screens()
        except ValueError:
            return None
        first, self.token = self.token is None, token
        if not token:
            self.paused = self.muted = False
        await asyncio.to_thread(self._name, screens)
        self.screens = screens
        if not first and (desktop := self._desktop()):
            desktop.tell_editor()
        return self._state()

    @staticmethod
    def _name(screens):
        for screen in screens:
            folder = screen["folder"]
            screen["wallpaper"] = folder.name if folder else ""
            screen["title"] = str(read_project(folder).get("title") or folder.name).strip() if folder else ""

    def _state(self):
        main = next((s for s in self.screens if s["primary"]), self.screens[0] if self.screens else {"wallpaper": "", "title": ""})
        return {"running": bool(self.token), "wallpaper": main["wallpaper"], "title": main["title"], "paused": self.paused, "muted": self.muted,
                "on": {s["wallpaper"]: True for s in self.screens if s["wallpaper"]},
                "screens": [{"monitor": s["id"], "name": s["name"], "wallpaper": s["wallpaper"], "title": s["title"], "v": self._key(s)} for s in self.screens]}

    # Stream Deck

    def _art(self, wallpaper, version):
        return keyart.image(f"http://127.0.0.1:{self.host.settings['port']}/p/wallpaperengine/thumb?id={quote(wallpaper, safe='')}&v={version}")

    def stream_deck(self, w, wide, high):
        s, monitor, keys = self.host.state.get("wallpaperengine") or {}, w.get("monitor") or "", wide * high
        if not s.get("running"):
            return keyart.away("image")
        if w.get("type") == "wallpaperengine.current":
            screens = s.get("screens") or []
            screen = next((x for x in screens if (x["monitor"] == monitor if monitor else x["wallpaper"] == s.get("wallpaper"))), screens[0] if screens else None)
            if not screen or not screen["wallpaper"]:
                return keyart.away("image")
            face = {"t": "cover", "src": self._art(screen["wallpaper"], screen["v"]), "icon": "image",
                    "do": [{"do": "wallpaperengine.random", "monitor": monitor}] if w.get("tap") == "random" else None}
            return {"faces": [face, *(keyart.say(screen["title"], 1) if w.get("title", True) is not False else [])][:keys]}
        picked = [p.get("value") if isinstance(p, dict) else p for p in w.get("wallpapers") or []]
        items = [self.library[i] for i in picked if i in self.library] if picked else list(self.library.values())
        if not items:
            return keyart.away("image")
        # Only the pictures of the keys in sight are asked for: a whole library would push each other out of the cache
        room = keys if len(items) <= keys else max(keys - 1, 1)
        start = keyart.SCROLL.get(w.get("id"), 0) % -(-len(items) // room) * room

        def face(n, item):
            src = self._art(item["id"], item["v"]) if start <= n < start + room and item["preview"] else ""
            on = (s.get("on") or {}).get(item["id"])
            look = {"t": "cover", "src": src, "icon": "image", "over": "check" if on else None} if src else keyart.say(item["title"], 1)[0]
            return {**look, "do": [{"do": "wallpaperengine.set", "wallpaper": item["id"], "monitor": monitor}]}

        return {"faces": [face(n, item) for n, item in enumerate(items)], "more": True}

    # Pictures

    @staticmethod
    def _size(screen):
        ratio = min(1, LONGEST / max(screen["size"]))
        return [round(side * ratio) for side in screen["size"]]

    def _key(self, screen):
        folder = screen["folder"]
        try:
            stamp = (folder / "project.json").stat().st_mtime_ns if folder else 0
        except OSError:
            stamp = 0
        return hashlib.sha1(json.dumps([str(folder), stamp, screen["props"], self._size(screen)], sort_keys=True).encode()).hexdigest()[:16]

    def _drawn(self, screen):
        file = self.pictures / f"{self._key(screen)}.jpg"
        return file if file.exists() else None

    def _draw(self, screen):
        key = self._key(screen)
        if time.monotonic() - self.failed.get(key, -RETRY) < RETRY or self.engine.busy():
            return
        picture = self.engine.draw(screen, self._size(screen))
        if not picture:
            self.failed[key] = time.monotonic()
            return
        picture.save(self.pictures / f"{key}.part", "JPEG", quality=88)
        (self.pictures / f"{key}.part").replace(self.pictures / f"{key}.jpg")
        for old in sorted(self.pictures.glob("*.jpg"), key=lambda f: f.stat().st_mtime)[:-KEPT]:
            old.unlink(missing_ok=True)

    async def _picture(self, screen):
        """The wallpaper drawn at the size of its monitor, once for all, or the small picture of its author until that is possible."""
        if not screen["folder"]:
            return None
        async with self.lock:
            if not self._drawn(screen):
                try:
                    await asyncio.to_thread(self._draw, screen)
                except (OSError, RuntimeError, subprocess.SubprocessError) as e:
                    print(f"wallpaperengine: no picture of {screen['folder'].name}: {e!r}", flush=True)
                    self.failed[self._key(screen)] = time.monotonic()
        return self._drawn(screen) or preview_of(screen["folder"], read_project(screen["folder"]))

    async def wallpapers(self, monitors):
        if self.engine.problem():
            return {}
        screens = [s for s in await self.engine.screens() if s["folder"]]
        if any(not self._drawn(s) for s in screens) and not (self.drawing and not self.drawing.done()):
            self.drawing = asyncio.create_task(self._draw_all(screens))
        out = {}
        for s in screens:
            if path := self._drawn(s) or preview_of(s["folder"], read_project(s["folder"])):
                out[s["id"]] = {"path": path, "position": "span" if s["span"] else "fill"}
        return out

    async def _draw_all(self, screens):
        before = [self._drawn(s) for s in screens]
        for screen in screens:
            await self._picture(screen)
        if [self._drawn(s) for s in screens] != before and (desktop := getattr(self.host, "desktop", None)):
            desktop.tell_editor()

    # Actions

    async def _library(self):
        if self.engine.problem():
            return {}
        roots = self.engine.roots()
        stamp = [root.stat().st_mtime_ns if root.is_dir() else 0 for root in roots]
        if stamp != self.stamp:
            self.library, self.stamp = await asyncio.to_thread(scan, roots), stamp
        return self.library

    async def _on(self, monitor):
        screens = await self._ask(self.engine.screens)
        found = [s for s in screens if not monitor or monitor in (s["id"], s["name"])]
        if not found:
            raise RuntimeError(self.t("wallpaperengine.problem_monitor" if screens else "wallpaperengine.problem_closed"))
        return found

    async def _ask(self, what, *args):
        if problem := self.engine.problem():
            raise RuntimeError(self.t(f"wallpaperengine.problem_{problem}"))
        try:
            return await what(*args) if asyncio.iscoroutinefunction(what) else await asyncio.to_thread(what, *args)
        except RuntimeError as e:
            raise RuntimeError(self.t(f"wallpaperengine.problem_{e}")) from None

    async def _show(self, item, monitor):
        await self._ask(self.engine.show, [(screen, item["folder"]) for screen in await self._on(monitor)])
        if self.engine.restarts:
            self.paused = False

    @action("set", "wallpaperengine.set_wallpaper", icon="image", select=True, active="wallpaperengine.on.{wallpaper}", fields=[
        field("wallpaper", "wallpaperengine.wallpaper", kind="remote", url=WALLPAPERS, custom=True), MONITOR])
    async def set(self, wallpaper="", monitor=""):
        library, asked = await self._library(), str(wallpaper).strip()
        item = library.get(asked) or next((i for i in library.values() if i["title"].casefold() == asked.casefold()), None)
        if not item:
            raise ValueError(self.t("wallpaperengine.not_found"))
        await self._show(item, monitor)

    @action("random", "wallpaperengine.random_wallpaper", icon="shuffle", short="wallpaperengine.random_wallpaper", fields=[
        field("wallpapers", "wallpaperengine.among", kind="remote", multi=True, url=WALLPAPERS, help="wallpaperengine.among_help"), MONITOR])
    async def random(self, wallpapers=None, monitor=""):
        library, wanted = await self._library(), {str(w.get("value") if isinstance(w, dict) else w) for w in wallpapers or ()}
        shown = {s["folder"].name for s in await self._on(monitor) if s["folder"]}
        items = [i for i in library.values() if not wanted or i["id"] in wanted]
        if not items:
            raise ValueError(self.t("wallpaperengine.not_found"))
        await self._show(random.choice([i for i in items if i["id"] not in shown] or items), monitor)

    @action("playlist", "wallpaperengine.start_playlist", icon="list", fields=[
        field("playlist", "wallpaperengine.playlist", kind="remote", url="/p/wallpaperengine/playlists", custom=True, help="wallpaperengine.playlist_help"), MONITOR])
    async def playlist(self, playlist="", monitor=""):
        self._official_only("playlists")
        if playlist not in self.engine.playlists():
            raise ValueError(self.t("wallpaperengine.playlist_not_found"))
        await self._ask(self.engine.playlist, playlist, await self._on(monitor))

    @action("next", "wallpaperengine.next_in_playlist", icon="next", fields=[MONITOR])
    async def next(self, monitor=""):
        self._official_only("playlists")
        await self._ask(self.engine.next, await self._on(monitor))

    @action("profile", "wallpaperengine.apply_profile", icon="monitor", short="wallpaperengine.apply_profile", fields=[
        field("profile", "wallpaperengine.profile", kind="remote", url="/p/wallpaperengine/profiles", custom=True, help="wallpaperengine.profile_help")])
    async def profile(self, profile=""):
        self._official_only("profiles")
        if profile not in await self._ask(self.engine.profiles):
            raise ValueError(self.t("wallpaperengine.profile_not_found"))
        await self._ask(self.engine.profile, profile)

    def _official_only(self, what):
        if not self.engine.official:
            raise RuntimeError(self.t(f"wallpaperengine.problem_{what}"))

    @action("pause", "wallpaperengine.pause_wallpaper", icon="pause", icon_on="play", short="wallpaperengine.pause_wallpaper", active="wallpaperengine.paused", fields=[
        field("op", "wallpaperengine.op", kind="select", default="toggle", choices=[
            ["toggle", "wallpaperengine.op_toggle"], ["on", "wallpaperengine.op_pause"], ["off", "wallpaperengine.op_resume"]])])
    async def pause(self, op="toggle"):
        paused = not self.paused if op == "toggle" else op == "on"
        await self._ask(self.engine.pause, paused)
        self.paused = paused
        self.publish(self._state())

    @action("mute", "wallpaperengine.mute_wallpaper", icon="volume", icon_on="volume-off", short="wallpaperengine.mute_wallpaper", active="wallpaperengine.muted", fields=[
        field("op", "wallpaperengine.op", kind="select", default="toggle", choices=[
            ["toggle", "wallpaperengine.op_toggle"], ["on", "wallpaperengine.op_mute"], ["off", "wallpaperengine.op_unmute"]])])
    async def mute(self, op="toggle"):
        muted = not self.muted if op == "toggle" else op == "on"
        await self._ask(self.engine.mute, muted)
        self.muted = muted
        if self.engine.restarts:
            self.paused = False
        self.publish(self._state())

    # Routes

    def routes(self):
        return [("GET", "library", self._get_library), ("GET", "monitors", self._get_monitors), ("GET", "playlists", self._get_playlists),
                ("GET", "profiles", self._get_profiles), ("GET", "thumb", self._get_thumb), ("GET", "shot", self._get_shot)]

    async def _get_library(self, req):
        return web.json_response([{"value": i["id"], "label": i["title"], "v": i["v"]} for i in (await self._library()).values()])

    async def _get_monitors(self, req):
        screens = [] if self.engine.problem() else await self.engine.screens()
        return web.json_response([{"value": "", "label": self.t("wallpaperengine.every_monitor")}, *({"value": s["id"], "label": s["name"]} for s in screens)])

    async def _get_playlists(self, req):
        return await self._names(self.engine.playlists)

    async def _get_profiles(self, req):
        return await self._names(self.engine.profiles)

    async def _names(self, listed):
        names = [] if self.engine.problem() else await asyncio.to_thread(listed)
        return web.json_response([{"value": name, "label": name} for name in names])

    async def _get_thumb(self, req):
        item = (await self._library()).get(req.query.get("id"))
        if not item or not item["preview"]:
            raise web.HTTPNotFound()
        return await self._send_preview(item["preview"], THUMB, "private, max-age=2592000")

    @staticmethod
    async def _send_preview(file, longest, cache):
        from PIL import Image

        try:
            body = await asyncio.to_thread(thumbnail, file, longest)
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            raise web.HTTPNotFound() from None
        return web.Response(body=body, content_type="image/jpeg", headers={"Cache-Control": cache})

    async def _get_shot(self, req):
        monitor = req.query.get("monitor")
        screen = next((s for s in self.screens if s["id"] == monitor), None)
        file = screen and await self._picture(screen)
        if not file:
            raise web.HTTPNotFound()
        if file.parent != self.pictures:
            return await self._send_preview(file, LARGE, "no-store")
        return web.FileResponse(file, headers={"Cache-Control": "private, max-age=2592000"})

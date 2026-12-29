"""The widgets on the desktop of this PC. What each system does for them is in windows/, linux/ and macos/."""
import asyncio
import functools
import hashlib
import io
import re
import sys
from pathlib import Path

from ..core.paths import DATA, read_json, save_settings, write_json

FILE = DATA / "desktop.json"
SETTLE = (0.4, 2.5)
RETRY = 15
LOCAL = {"127.0.0.1", "::1"}
PREVIEW = 1920
MAX_RECTS = 400
# The first value is the one a new desktop has.
CHOICES = {"on": (False, True), "grid": (64, 0, 8, 16, 32, 128), "rate": (1000, 0, 2000, 5000, 10000),
           "fps": (60, 0, 30, 15), "motion": (True, False), "pictures": ("sharp", "light"), "game": (False, True)}
COLOR = re.compile(r"#[0-9a-f]{6}", re.IGNORECASE)


def options(raw):
    raw = raw if isinstance(raw, dict) else {}
    out = {key: next((v for v in values if type(v) is type(raw.get(key)) and v == raw[key]), values[0]) for key, values in CHOICES.items()}
    # Without a colour of its own, the desktop follows the accent of the screens.
    accent = raw.get("accent")
    return {**out, "accent": accent if isinstance(accent, str) and COLOR.fullmatch(accent) else ""}


def system():
    if sys.platform == "win32":
        from .windows import desktop
    elif sys.platform == "darwin":
        from .macos import desktop
    else:
        from .linux import desktop
    return desktop


@functools.lru_cache(maxsize=16)
def picture_size(path, stamp):
    from PIL import Image

    try:
        with Image.open(path) as image:
            return image.size[::-1] if image.getexif().get(0x0112) in (5, 6, 7, 8) else image.size
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None


def boxes(page, monitor):
    """Where the widgets are, shown or not, in the monitor's own pixels. A page made for another size is moved by the window itself."""
    (_, _, w, h), scale = monitor["work"], monitor["scale"]
    if any(abs(a / scale - b) > 1 for a, b in ((w, page["monitor"]["w"]), (h, page["monitor"]["h"]))):
        return [[0, 0, w, h]]
    return [[round(widget[k] * scale) for k in "xywh"] for widget in page["widgets"]]


def match(pages, monitors, links):
    """{monitor id: page id}. A monitor takes the page made for it. One never seen before may be a known one on another port or
    dock: it takes the page of a monitor of the same model that is gone, and `links` remembers that choice."""
    out, here = {}, {m["id"] for m in monitors}
    free = {p["id"]: p for p in pages}
    for monitor in monitors:
        if page := next((p for p in free.values() if p["monitor"]["id"] == monitor["id"]), None):
            out[monitor["id"]] = links[monitor["id"]] = page["id"]
            del free[page["id"]]
    for monitor in monitors:
        if monitor["id"] in out:
            continue
        if monitor["id"] in links:
            page = free.get(links[monitor["id"]])
        else:
            page = next((p for p in free.values() if p["monitor"]["name"] == monitor["name"] and p["monitor"]["id"] not in here), None)
        if page:
            out[monitor["id"]] = page["id"]
            del free[page["id"]]
        if any(p["monitor"]["name"] == monitor["name"] for p in pages):
            links.setdefault(monitor["id"], page["id"] if page else None)
    return out


class Desktop:
    """The widgets on this computer's own desktop. The desktop app holds one window per monitor, the pages come from the deck."""

    def __init__(self, host):
        self.host = host
        self.options = options(host.settings.get("desktop"))
        self.ready = False
        self.monitors, self.sent, self.problem, self.timers = [], None, None, []
        self.covered, self.unwatch, self.painted = set(), None, {}
        stored = read_json(FILE, {})
        self.links = stored["links"] if isinstance(stored, dict) and isinstance(stored.get("links"), dict) else {}

    async def open(self):
        """The server answers on its port from here on, which may not be the one it had before."""
        self.ready = True
        if self.options["on"]:
            await self.refresh()
        self.push(again=True)

    async def change(self, patch):
        was, self.options = self.options, options({**self.options, **patch})
        if self.options == was:
            return
        self.host.settings["desktop"] = save_settings({"desktop": self.options})["desktop"]
        if self.options["on"] != was["on"]:
            self.problem = None
            self.host.usage.changed()
            await self.refresh()
        self.push()
        self.tell_editor()

    def told(self, said):
        """What the desktop app says: the monitors changed, or its windows work or do not."""
        word, _, reason = said.partition(" ")
        if word == "changed":
            for timer in self.timers:
                timer.cancel()
            loop = asyncio.get_running_loop()
            self.timers = [loop.call_later(wait, lambda: loop.create_task(self.refresh(tell=True))) for wait in SETTLE]
        elif word in ("ok", "failed"):
            self.problem = (reason or "failed")[:40] if word == "failed" else None
            self.tell_editor()
            self.rest()

    @property
    def pages(self):
        return (self.host.deck.get("desktop") or {}).get("pages", [])

    async def refresh(self, tell=False):
        try:
            self.monitors = await system().monitors()
        except Exception as e:
            print(f"Desktop: the monitors could not be read: {e!r}", flush=True)
            if self.options["on"]:
                loop = asyncio.get_running_loop()
                self.timers = [*self.timers[-1:], loop.call_later(RETRY, lambda: loop.create_task(self.refresh(tell=True)))]
            return
        self.push()
        if tell:
            self.tell_editor()

    async def paint(self):
        """The editor is looking: asks the extensions that draw their own wallpaper what is on each monitor."""
        painted = {}
        for plugin in self.host.plugins.values():
            if self.host.enabled(plugin):
                try:
                    painted.update({id: {**look, "path": Path(look["path"])} for id, look in (await plugin.wallpapers(self.monitors)).items()})
                except Exception as e:
                    print(f"{plugin.id}.wallpapers() failed: {e!r}", flush=True)
        self.painted = painted

    def wallpaper_of(self, monitor):
        return {**monitor["wallpaper"], **self.painted.get(monitor["id"], {})}

    def held(self):
        before = dict(self.links)
        found = match(self.pages, self.monitors, self.links)
        if self.links != before:
            write_json(FILE, {"links": self.links})
        return found

    def seat(self, cfg):
        """Adds to a deck a page for each monitor that has none yet, always under the same id."""
        held = self.held()
        for monitor in self.monitors:
            if monitor["id"] not in held:
                w, h = (round(side / monitor["scale"]) for side in monitor["work"][2:])
                cfg.setdefault("desktop", {"pages": []})["pages"].append({
                    "id": hashlib.sha1(monitor["id"].encode()).hexdigest()[:8], "name": monitor["name"], "icon": "monitor",
                    "monitor": {"id": monitor["id"], "name": monitor["name"], "w": w, "h": h}, "widgets": []})

    def push(self, again=False):
        from ..routes.base import _managed_event

        if not self.ready:
            return
        windows, pages = [], {p["id"]: p for p in self.pages}
        if self.options["on"] and not system().problem():
            held = self.held()
            for monitor in self.monitors:
                page = pages.get(held.get(monitor["id"]))
                # A monitor with nothing on it costs no window.
                if page and page["widgets"]:
                    x, y, w, h = monitor["work"]
                    windows.append({"id": page["id"], "url": f"http://127.0.0.1:{self.host.settings['port']}/desktop?page={page['id']}",
                                    "monitor": monitor["name"], "x": x, "y": y, "w": w, "h": h, "boxes": boxes(page, monitor)})
        out = {"on": self.options["on"], "game": self.options["game"], "windows": windows}
        if out != self.sent or again:
            self.sent = out
            _managed_event("desktop", **out)
        self.follow(bool(windows))

    def follow(self, on):
        """Where the system does not tell the app that its windows are covered, the server looks at the other windows for it."""
        watch = getattr(system(), "watch", None)
        if watch and on and not self.unwatch:
            self.unwatch = watch(self.cover)
        elif self.unwatch and not on:
            self.unwatch()
            self.covered, self.unwatch = set(), None

    def cover(self, monitors):
        self.covered = monitors
        self.rest()

    def rest(self):
        from ..routes.base import _managed_event

        if self.unwatch:
            for monitor, page in self.held().items():
                _managed_event("desktop-rest", id=page, on=monitor in self.covered)

    def tell_editor(self):
        for queue in self.host.clients:
            if getattr(queue, "ip", None) in LOCAL:
                queue.put_nowait(("desktop", self.options))

    def shape(self, page, rects, ratio):
        from ..routes.base import _managed_event

        _managed_event("desktop-shape", id=page, rects=rects[:MAX_RECTS], ratio=ratio)

    def keyboard(self, page):
        from ..routes.base import _managed_event

        _managed_event("desktop-keyboard", id=page)

    def snapshot(self):
        held = self.held() if self.monitors else {}
        return {"problem": system().problem() or self.problem, "full_screen": getattr(system(), "FULL_SCREEN", False),
                "monitors": [{**{k: m[k] for k in ("id", "name", "primary", "area", "work", "scale")}, "page": held.get(m["id"]),
                              "wallpaper": {**{k: look[k] for k in ("position", "color")}, **self.picture(look["path"])}}
                             for m in self.monitors for look in [self.wallpaper_of(m)]]}

    @staticmethod
    def picture(path):
        """The address of a wallpaper for the preview and its real size, or nothing when it cannot be read."""
        try:
            stamp = path.stat().st_mtime_ns if path else None
        except OSError:
            stamp = None
        size = stamp and picture_size(path, stamp)
        key = hashlib.sha1(f"{path}|{stamp}".encode()).hexdigest()[:16]
        return {"url": f"/api/admin/desktop/wallpaper/{key}" if size else None, "size": size or None}

    def wallpaper(self, key):
        """A picture for the preview, no bigger than it needs. Blocking: call it in a thread."""
        from PIL import Image, ImageOps

        path = next((path for m in self.monitors if (self.picture(path := self.wallpaper_of(m)["path"])["url"] or "").endswith(f"/{key}")), None)
        if path is None:
            return None
        with Image.open(path) as image:
            image.draft("RGB", (PREVIEW, PREVIEW))
            picture = ImageOps.exif_transpose(image).convert("RGB")
        picture.thumbnail((PREVIEW * 2, PREVIEW))
        out = io.BytesIO()
        picture.save(out, "JPEG", quality=85)
        return out.getvalue()

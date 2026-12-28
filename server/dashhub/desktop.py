import asyncio
import functools
import hashlib
import io
import sys

from .paths import DATA, read_json, write_json

FILE = DATA / "desktop.json"
SETTLE = (0.4, 2.5)
LOCAL = {"127.0.0.1", "::1"}
PREVIEW = 1920
MAX_RECTS = 400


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
    except (OSError, ValueError, SyntaxError):
        return None


def match(pages, monitors, links):
    """{monitor id: page id}. A monitor takes the page made for it. One never seen before may be a known one on another port or
    dock: it takes the page of a monitor of the same model that is gone, and `links` remembers that choice."""
    out, here = {}, {m["id"] for m in monitors}
    free = {p["id"]: p for p in pages}
    for monitor in monitors:
        if page := next((p for p in free.values() if p["monitor"]["id"] == monitor["id"]), None):
            out[monitor["id"]] = page["id"]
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
        links.setdefault(monitor["id"], page["id"] if page else None)
    return out


class Desktop:
    """The widgets on this computer's own desktop. The desktop app holds one window per monitor, the pages come from the deck."""

    def __init__(self, host):
        self.host = host
        self.on = self.ready = False
        self.monitors, self.sent, self.problem, self.timers = [], None, None, []
        stored = read_json(FILE, {})
        self.links = stored["links"] if isinstance(stored, dict) and isinstance(stored.get("links"), dict) else {}

    async def start(self):
        self.on, self.problem = True, None
        await self.refresh()

    def stop(self):
        self.on = False
        self.push()

    def open(self):
        """The server answers on its port from here on, which may not be the one it had before."""
        self.ready = True
        self.push(again=True)

    def told(self, said):
        """What the desktop app says: the monitors changed, or its windows work or do not."""
        word, _, reason = said.partition(" ")
        if word == "changed":
            for timer in self.timers:
                timer.cancel()
            loop = asyncio.get_running_loop()
            self.timers = [loop.call_later(wait, lambda: loop.create_task(self.refresh())) for wait in SETTLE]
        elif word in ("ok", "failed"):
            self.problem = (reason or "failed")[:40] if word == "failed" else None
            self.tell_editor()

    @property
    def pages(self):
        return (self.host.deck.get("desktop") or {}).get("pages", [])

    async def refresh(self):
        try:
            self.monitors = await system().monitors()
        except Exception as e:
            print(f"Desktop: the monitors could not be read: {e!r}", flush=True)
            return
        self.push()
        self.tell_editor()

    def held(self):
        before = dict(self.links)
        found = match(self.pages, self.monitors, self.links)
        if self.links != before:
            write_json(FILE, {"links": self.links})
        return found

    def push(self, again=False):
        from .routes.base import _managed_event

        if not self.ready:
            return
        windows, pages = [], {p["id"]: p for p in self.pages}
        if self.on:
            held = self.held()
            for monitor in self.monitors:
                page = pages.get(held.get(monitor["id"]))
                # A monitor with nothing on it costs no window.
                if page and page["widgets"]:
                    x, y, w, h = monitor["work"]
                    windows.append({"id": page["id"], "url": f"http://127.0.0.1:{self.host.settings['port']}/desktop?page={page['id']}",
                                    "monitor": monitor["name"], "x": x, "y": y, "w": w, "h": h})
        if windows != self.sent or again:
            self.sent = windows
            _managed_event("desktop", windows=windows)

    def tell_editor(self):
        for queue in self.host.clients:
            if getattr(queue, "ip", None) in LOCAL:
                queue.put_nowait(("desktop", {}))

    def shape(self, page, rects, ratio):
        from .routes.base import _managed_event

        _managed_event("desktop-shape", id=page, rects=rects[:MAX_RECTS], ratio=ratio)

    def keyboard(self, page):
        from .routes.base import _managed_event

        _managed_event("desktop-keyboard", id=page)

    def snapshot(self):
        held = self.held() if self.monitors else {}
        return {"on": self.on, "problem": system().problem() or self.problem,
                "monitors": [{**{k: m[k] for k in ("id", "name", "primary", "area", "work", "scale")}, "page": held.get(m["id"]),
                              "wallpaper": {**{k: m["wallpaper"][k] for k in ("position", "color")}, **self.picture(m["wallpaper"]["path"])}}
                             for m in self.monitors]}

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

        path = next((m["wallpaper"]["path"] for m in self.monitors if (self.picture(m["wallpaper"]["path"])["url"] or "").endswith(f"/{key}")), None)
        if path is None:
            return None
        with Image.open(path) as image:
            image.draft("RGB", (PREVIEW, PREVIEW))
            picture = ImageOps.exif_transpose(image).convert("RGB")
        picture.thumbnail((PREVIEW * 2, PREVIEW))
        out = io.BytesIO()
        picture.save(out, "JPEG", quality=85)
        return out.getvalue()

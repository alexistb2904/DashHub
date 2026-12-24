import asyncio
import collections
import contextlib
import functools
import hashlib
import io
import sys
import threading
import time
import traceback

import psutil
from StreamDeck.Transport.Transport import Transport, TransportError

from . import deck as decks
from . import devices
from . import keyart, logic
from .paths import DATA, read_json, write_json

FILE = DATA / "streamdeck.json"
TARGET = "streamdeck"
# The Elgato app as the system names its process: StreamDeck.exe on Windows, Stream Deck on macOS. On Linux, streamdeck is streamdeck-ui.
ELGATO = {"streamdeck.exe", "stream deck", "streamdeck"}
NAMES = {0x0060: "Stream Deck (2017)", 0x006D: "Stream Deck (2019)", 0x0080: "Stream Deck MK.2", 0x00A5: "Stream Deck MK.2 (scissor keys)",
         0x00B9: "Stream Deck 15-key module"}
MADE_BY = 0x0FD9
HOLD, DOUBLE = 0.6, 0.25
PRESSED = {"button", "dial", "slider", *keyart.TIMERS}
STEP, REPEAT_AFTER, REPEAT_EVERY = 0.05, 0.4, 0.12
# One click of a dial on a slider, the most clicks one report may turn a button by, and the pause between two tracks skipped.
TICK, TICKS, SKIP_EVERY = 0.02, 5, 0.3
NOTHING = {"client": [], "errors": []}
STRIP = 100
SCAN_EVERY, ASKED_FOR, LIST_EVERY = 2, 15, 30


@functools.cache
def _models():
    from StreamDeck.Devices.StreamDeckMini import StreamDeckMini
    from StreamDeck.Devices.StreamDeckNeo import StreamDeckNeo
    from StreamDeck.Devices.StreamDeckOriginalV2 import StreamDeckOriginalV2
    from StreamDeck.Devices.StreamDeckPlus import StreamDeckPlus
    from StreamDeck.Devices.StreamDeckPlusXL import StreamDeckPlusXL
    from StreamDeck.Devices.StreamDeckXL import StreamDeckXL

    return {"mk2": ("Stream Deck MK.2", StreamDeckOriginalV2), "mini": ("Stream Deck Mini", StreamDeckMini), "xl": ("Stream Deck XL", StreamDeckXL),
            "plus": ("Stream Deck +", StreamDeckPlus), "plusxl": ("Stream Deck + XL", StreamDeckPlusXL), "neo": ("Stream Deck Neo", StreamDeckNeo)}


def dials_of(cls):
    return cls.DIAL_COUNT if cls.TOUCHSCREEN_PIXEL_WIDTH else 0


def models():
    return [{"id": mid, "name": name, "cols": cls.KEY_COLS, "rows": cls.KEY_ROWS, "px": cls.KEY_PIXEL_WIDTH, "dials": dials_of(cls)}
            for mid, (name, cls) in _models().items()]


def key_size(cfg):
    model = _models().get((cfg.get("streamdeck") or {}).get("model"))
    return model[1].KEY_PIXEL_WIDTH if model else 72


_programs = float("-inf"), frozenset(), frozenset()


def elgato_running():
    global _programs
    if sys.platform == "win32":
        from .windows import load

        # Only new programs are named, but one can get the number of a program that closed: now and then all are.
        (listed, known, app), pids, now = _programs, frozenset(psutil.pids()), time.monotonic()
        if now - listed >= LIST_EVERY:
            listed, known = now, frozenset()
        app = frozenset(pid for pid, name in load.programs((pids - known) | (pids & app)) if name in ELGATO)
        _programs = listed, pids, app
        return bool(app)
    for proc in psutil.process_iter(["name"]):
        if (proc.info.get("name") or "").lower() in ELGATO:
            return True
    return False


def quit_elgato():
    # Its plugins run as child processes and would stay behind a forced close.
    procs = [p for p in psutil.process_iter(["name"]) if (p.info.get("name") or "").lower() in ELGATO]
    for p in list(procs):
        try:
            procs += p.children(recursive=True)
        except psutil.Error:
            pass
    for p in procs:
        try:
            p.terminate()
        except psutil.Error:
            pass
    _, alive = psutil.wait_procs(procs, timeout=3)
    for p in alive:
        try:
            p.kill()
        except psutil.Error:
            pass
    psutil.wait_procs(alive, timeout=2)


# ---- The library's devices over the hid module DashHub already ships, so no extra hidapi.dll is needed ----

class Hid(Transport):
    class Device(Transport.Device):
        def __init__(self, info):
            self.info, self.handle, self.lock = info, None, threading.Lock()

        def open(self):
            import hid

            with self.lock:
                if self.handle:
                    return
                handle = hid.device()
                try:
                    handle.open_path(self.info["path"])
                    handle.set_nonblocking(1)
                except (OSError, ValueError) as e:
                    raise TransportError(str(e) or "open failed") from None
                self.handle = handle

        def close(self):
            with self.lock:
                handle, self.handle = self.handle, None
                if handle:
                    handle.close()

        def is_open(self):
            return self.handle is not None

        def connected(self):
            import hid

            return any(d["path"] == self.info["path"] for d in hid.enumerate(self.info["vendor_id"], self.info["product_id"]))

        def path(self):
            return self.info["path"].decode(errors="replace")

        def vendor_id(self):
            return self.info["vendor_id"]

        def product_id(self):
            return self.info["product_id"]

        def _call(self, name, *args):
            with self.lock:
                if not self.handle:
                    raise TransportError("device closed")
                try:
                    out = getattr(self.handle, name)(*args)
                except (OSError, ValueError) as e:
                    raise TransportError(str(e) or name) from None
            if isinstance(out, int) and out < 0:
                raise TransportError(f"{name} failed")
            return out

        def write_feature(self, payload):
            return self._call("send_feature_report", bytes(payload))

        def read_feature(self, report_id, length):
            return bytes(self._call("get_feature_report", report_id, length))

        def write(self, payload):
            return self._call("write", bytes(payload))

        def read(self, length):
            return bytes(self._call("read", length)) or None

    def __init__(self):
        self.listing, self.listed = [], 0.0

    @staticmethod
    def probe():
        import hid  # noqa: F401

    def present(self):
        import hid

        # The library asks once per model: one walk of the USB devices answers them all.
        if time.monotonic() - self.listed > 0.5:
            self.listing, self.listed = hid.enumerate(MADE_BY, 0), time.monotonic()
        return self.listing

    def enumerate(self, vid, pid):
        return [Hid.Device(d) for d in self.present() if d["product_id"] == pid]


class Sim(Transport):
    # model: (USB product, keys, dials)
    MODELS = {"mk2": (0x0080, 15, 0), "plus": (0x0084, 8, 4)}

    def __init__(self):
        self.plugged, self.busy, self.elgato = True, False, False
        self.images, self.parts, self.brightness, self.logo, self.strip = {}, {}, None, 0, None
        self.shape("mk2")

    def shape(self, model):
        self.model = model if model in self.MODELS else "mk2"
        self.PID, self.KEYS, self.DIALS = self.MODELS[self.model]
        self.pending, self.keys, self.pushed = collections.deque(), [0] * self.KEYS, [0] * self.DIALS

    class Device(Transport.Device):
        def __init__(self, sim):
            self.sim, self.opened = sim, False

        def open(self):
            if not self.sim.plugged or self.sim.busy:
                raise TransportError("the device is in use by another program")
            self.opened = True

        def close(self):
            self.opened = False

        def is_open(self):
            return self.opened

        def connected(self):
            return self.sim.plugged

        def path(self):
            return f"simulated-{self.sim.model}"

        def vendor_id(self):
            return MADE_BY

        def product_id(self):
            return self.sim.PID

        def _live(self):
            if not self.opened or not self.sim.plugged:
                self.opened = False
                raise TransportError("the device was unplugged")

        def write_feature(self, payload):
            self._live()
            if payload[:2] == b"\x03\x08":
                self.sim.brightness = payload[2]
            elif payload[:2] == b"\x03\x02":
                self.sim.images.clear()
                self.sim.strip = None
                self.sim.logo += 1
            return len(payload)

        def read_feature(self, report_id, length):
            self._live()
            text = b"SIMULATED" if report_id == 0x06 else b"0.00.000"
            lead = 4 if self.sim.DIALS else 1 if report_id == 0x06 else 5
            return (bytes([report_id]) + bytes(lead) + text).ljust(length, b"\0")

        def write(self, payload):
            self._live()
            if payload[:2] == b"\x02\x07":
                key, size = payload[2], payload[4] | payload[5] << 8
                self.sim.parts[key] = self.sim.parts.get(key, b"") + bytes(payload[8:8 + size])
                if payload[3]:
                    self.sim.images[key] = self.sim.parts.pop(key)
            elif payload[:2] == b"\x02\x0c":
                size = payload[13] | payload[14] << 8
                self.sim.parts["strip"] = self.sim.parts.get("strip", b"") + bytes(payload[16:16 + size])
                if payload[10]:
                    self.sim.strip = self.sim.parts.pop("strip")
            return len(payload)

        def read(self, length):
            self._live()
            return self.sim.pending.popleft()[:length] if self.sim.pending else None

    @staticmethod
    def probe():
        pass

    def present(self):
        return self.plugged

    def enumerate(self, vid, pid):
        return [Sim.Device(self)] if self.plugged and pid == self.PID else []

    def press(self, key, down):
        self.keys[key] = int(bool(down))
        self.pending.append(bytes([1, 0, self.KEYS, 0, *self.keys]))

    def push(self, dial, down):
        self.pushed[dial] = int(bool(down))
        self.pending.append(bytes([1, 3, 5, 0, 0, *self.pushed]))

    def turn(self, dial, clicks):
        self.pending.append(bytes([1, 3, 5, 0, 1, *((clicks & 0xFF) if d == dial else 0 for d in range(self.DIALS))]))

    def touch(self, x, long=False, to=None):
        end = x if to is None else to
        self.pending.append(bytes([1, 2, 14, 0, 3 if to is not None else 2 if long else 1, 0, x & 0xFF, x >> 8, 50, 0, end & 0xFF, end >> 8, 50, 0]))


def attached(transport):
    if not transport.present():
        return []
    from StreamDeck.DeviceManager import DeviceManager

    # DeviceManager only builds its own two transports by name, so ours is set on the instance.
    manager = DeviceManager.__new__(DeviceManager)
    manager.transport = transport
    seen = {}
    for device in manager.enumerate():
        seen.setdefault(device.device.path(), device)
    return list(seen.values())


class Wake:
    # Stands among the host's screens: the extensions keep polling for it, and any change of state or deck wakes the painter.
    ip, editing = "127.0.0.1", False

    def __init__(self, on_client):
        self.event, self.on_client = asyncio.Event(), on_client

    def put_nowait(self, item):
        if item[0] == "client":
            self.on_client(item[1])
        self.event.set()


class StreamDecks:
    def __init__(self, host):
        self.host = host
        self.saved = read_json(FILE, {})
        self.sim, self.real = Sim(), Hid()
        self.sim.shape(self.saved.get("sim_model"))
        self.device = None
        self.found = None
        self.info = None
        self.access, self.why, self.probed = None, None, None
        self.elgato = False
        self.page = None
        self.shown = {}
        self.error = None
        self.asked = self.scanned = 0.0
        self.recheck = True
        self.level = None
        self.wake = None
        self.task = None
        self.loop = None
        self.down, self.holds, self.taps, self.jobs = {}, {}, {}, set()
        self.fetching = self.singing = None
        self.pixels = {}
        self.skipped = 0.0

    def start(self):
        if self.task:
            return
        self.loop = asyncio.get_running_loop()
        self.wake = Wake(self.client)
        self.task = asyncio.create_task(self.run())

    async def stop(self):
        task, self.task = self.task, None
        if task:
            task.cancel()
            self.wake.event.set()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        await self.drop(reset=not self.elgato)
        self.found = self.info = self.access = self.why = self.probed = None
        self.host.set_state("streamdeck", None)

    def save(self, **patch):
        self.saved = {**self.saved, **patch}
        write_json(FILE, self.saved)
        self.nudge()

    async def quit_elgato(self):
        if self.simulated():
            self.sim.elgato = False
        else:
            await asyncio.to_thread(quit_elgato)
        self.elgato = self.sim.elgato if self.simulated() else await asyncio.to_thread(elgato_running)
        self.save(**{"yield": False})

    def watched(self):
        self.asked = time.monotonic()

    def nudge(self):
        self.asked, self.recheck, self.probed = time.monotonic(), True, None
        if self.wake:
            self.wake.event.set()

    async def run(self):
        # Python 3.11's wait_for can swallow a cancel that lands as the wake event fires: the loop also stops once it is no longer the task.
        me = asyncio.current_task()
        while self.task is me:
            try:
                await self.tick()
            except TransportError as e:
                self.why = str(e)
                await self.drop(reset=False)
            except Exception:
                print(f"Stream Deck: {traceback.format_exc()}", flush=True)
            if keyart.WANTED and not self.fetching:
                self.fetching = asyncio.create_task(self.pictures())
            if keyart.LYRICS and not self.singing:
                self.singing = asyncio.create_task(self.lyrics())
            wait = min(max(keyart.SOON - time.monotonic(), 0.05), 1) if self.device and keyart.SOON else 1 if self.device else SCAN_EVERY
            keyart.SOON = None
            with contextlib.suppress(asyncio.TimeoutError):
                await asyncio.wait_for(self.wake.event.wait(), wait)
            if self.device:
                # A press reports several states at once: one repaint for the lot.
                await asyncio.sleep(0.03)
            self.wake.event.clear()

    async def pictures(self):
        from PIL import Image

        wanted, keyart.WANTED = keyart.WANTED, {}
        if len(keyart.COVERS) > 64:
            keyart.COVERS.clear()
        for key, url in wanted.items():
            try:
                if url:
                    async with self.host.http.get(url) as answer:
                        answer.raise_for_status()
                        data = await answer.read()
                else:
                    media = self.host.plugins["media"]
                    data = (await media.backend.art(media.prefer))[0]
                image = Image.open(io.BytesIO(data)).convert("RGB")
                image.thumbnail((256, 256))
                keyart.COVERS[key] = image
            except Exception:
                keyart.MISSES[key] = time.monotonic()
        self.fetching = None
        self.wake.event.set()

    async def lyrics(self):
        (title, artist, duration), keyart.LYRICS = keyart.LYRICS, None
        media, key = self.host.plugins.get("media"), f"{title}|{artist}"
        try:
            if key not in media.lyrics_cache:
                media.lyrics_cache = {key: await media._find_lyrics(title, artist, duration)}
        except Exception:
            keyart.MISSES[key] = time.monotonic()
        self.singing = None
        self.wake.event.set()

    @property
    def device_key(self):
        return f"s:{self.info['serial']}" if isinstance(self.info, dict) and self.info.get("serial") else None

    @property
    def deck(self):
        return self.host.deck_for(self.device_key)

    def seen(self, w):
        return self.host.seen_by(w, self.device_key)

    def pages(self):
        return [p for p in self.deck["pages"] if p.get("target") == TARGET]

    def simulated(self):
        return bool(self.saved.get("sim"))

    def scan(self):
        found = attached(self.sim if self.simulated() else self.real)
        # shortcut: one Stream Deck at a time, the first found. Give each its own profile when someone plugs in two.
        return found[0] if found else None

    def probe(self, device):
        try:
            device.device.open()
        except TransportError as e:
            return "refused", str(e)
        device.device.close()
        return "ok", None

    def take(self, device):
        try:
            device.open()
            self.level = self.brightness()
            device.set_brightness(self.level)
            self.info = {**self.describe(device), "serial": device.get_serial_number(), "firmware": device.get_firmware_version()}
        except TransportError:
            device.close()
            raise
        loop = self.loop
        device.set_key_callback(lambda _, key, down: loop.call_soon_threadsafe(self.key, key, down))
        device.set_dial_callback(lambda _, dial, event, value: loop.call_soon_threadsafe(self.dial, dial, event, value))
        device.set_touchscreen_callback(lambda _, event, at: loop.call_soon_threadsafe(self.touch, event, at))
        for key in range(device.TOUCH_KEY_COUNT):
            device.set_key_color(device.KEY_COUNT + key, 90, 90, 90)

    def describe(self, device):
        return {"name": NAMES.get(device.product_id()) or device.deck_type(), "cols": device.KEY_COLS, "rows": device.KEY_ROWS,
                "dials": dials_of(type(device)), "px": device.KEY_PIXEL_WIDTH, "visual": device.is_visual(), "simulated": self.simulated(),
                "model": next((mid for mid, (_, cls) in _models().items() if isinstance(device, cls)), "custom")}

    def brightness(self):
        return int((self.deck.get("streamdeck") or {}).get("brightness", 70))

    async def drop(self, reset):
        device, self.device = self.device, None
        self.shown, self.pixels = {}, {}
        for timer in (*self.holds.values(), *self.taps.values()):
            timer.cancel()
        self.down, self.holds, self.taps = {}, {}, {}
        if not device:
            return

        def close():
            with contextlib.suppress(TransportError):
                if reset and device.is_open():
                    device.reset()
            with contextlib.suppress(TransportError):
                device.close()

        self.host.clients.discard(self.wake)
        await asyncio.to_thread(close)

    async def tick(self):
        pages = self.pages()
        now = time.monotonic()
        if self.device and self.device.is_open() and pages and not self.recheck and now - self.scanned < SCAN_EVERY:
            return await self.paint(pages)
        self.scanned, self.recheck = now, False
        watched = bool(pages) or self.simulated() or time.monotonic() - self.asked < ASKED_FOR
        found = await asyncio.to_thread(self.scan) if watched else None
        path = found.device.path() if found else None
        if self.simulated():
            self.elgato = self.sim.elgato
        else:
            self.elgato = await asyncio.to_thread(elgato_running) if found else False
        kept = bool(self.saved.get("yield"))
        if self.device and (not found or not self.device.is_open() or self.device.device.path() != path):
            await self.drop(reset=False)
        if self.device and (self.elgato or kept or not pages):
            # With the Elgato app running nothing more is written: the keys are its own again.
            await self.drop(reset=not self.elgato)
        if not found:
            self.found = self.info = self.access = self.why = self.probed = None
        elif not self.device:
            self.found = found
            if self.info is None or self.info.get("path") != path:
                self.info = {**self.describe(found), "path": path}
            if self.elgato or kept or not pages:
                if self.probed != (path, self.elgato):
                    self.access, self.why = await asyncio.to_thread(self.probe, found)
                    self.probed = (path, self.elgato)
            else:
                try:
                    await asyncio.to_thread(self.take, found)
                    self.info["path"] = path
                    self.device, self.access, self.why, self.probed = found, "ok", None, None
                    self.shown, self.pixels = {}, {}
                    self.host.clients.add(self.wake)
                    self.host.kick()
                    print(f"Stream Deck: driving {self.info['name']} ({self.info['serial']}).", flush=True)
                except TransportError as e:
                    if self.access != "refused":
                        print(f"Stream Deck: cannot open {self.info['name']}: {e}", flush=True)
                    self.access, self.why = "refused", str(e)
        if self.device:
            await self.paint(pages)
        self.host.set_state("streamdeck", self.status(pages))

    def status(self, pages=None):
        pages = self.pages() if pages is None else pages
        if not self.found:
            state = "absent"
        elif self.device:
            state = "on"
        elif self.saved.get("yield"):
            state = "kept"
        elif self.elgato:
            state = "elgato"
        elif not pages:
            state = "idle"
        else:
            state = "busy"
        device = {k: v for k, v in (self.info or {}).items() if k != "path"} if self.found else None
        sim = {"plugged": self.sim.plugged, "busy": self.sim.busy, "elgato": self.sim.elgato, "model": self.sim.model} if self.simulated() else None
        return {"state": state, "device": device, "elgato": self.elgato, "access": self.access, "why": self.why,
                "page": self.current(pages)["id"] if pages else None, "error": self.error, "sim": sim}

    def current(self, pages):
        return next((p for p in pages if p["id"] == self.page), pages[0]) if pages else None

    def go(self, target):
        pages = self.pages()
        if not pages:
            return
        at = pages.index(self.current(pages))
        if target in ("next", "prev"):
            self.page = pages[(at + (1 if target == "next" else -1)) % len(pages)]["id"]
        elif any(p["id"] == target for p in pages):
            self.page = target
        self.wake.event.set()

    def client(self, actions):
        for a in actions or []:
            if isinstance(a, dict) and a.get("do") == "flow.page":
                self.go(a.get("page"))

    def visible(self, w):
        rule = w.get("showWhen") or {}
        return not (rule.get("path") or rule.get("conds")) or logic.test_all(self.host.state, [rule])

    def grid(self):
        return self.deck.get("streamdeck") or {}

    def on_strip(self, w):
        # With dials, the half row under the keys is the touch strip, and the half row under it holds the dials themselves.
        # shortcut: the strip is laid over the first columns, which is wrong for the + XL (9 columns, 6 dials), centre it once someone owns one.
        grid = self.grid()
        return bool(grid.get("dials")) and w["y"] == grid.get("rows", 0) * 2 and w.get("type") != "dial"

    def shaped(self, w):
        # A cell of the strip is as wide as two keys: keyart draws the widget twice as wide, and in one cell as what its dial drives.
        return {**w, "w": w["w"] * 2, "h": 2, "dial": w["w"] == 2, "strip": True} if self.on_strip(w) else w

    def knobs(self, page):
        return {w["x"] // 2: w for w in page["widgets"] if w.get("type") == "dial"} if page else {}

    def face(self, knob, page):
        mode, box = knob.get("mode"), {"id": knob["id"], "x": knob["x"], "y": knob["y"] - 1, "w": 4, "h": 2}
        if mode == "control" and knob.get("control") in self.seen(knob).controls:
            return {**knob, **box, "type": "slider", "direction": "h", "dial": True}
        if mode == "media":
            return {**box, "type": "media.player", "dial": True}
        if mode == "pages":
            return {**box, "type": "button", "icon": "layers", "label": page.get("name") or ""}
        if mode == "actions":
            return {**knob, **box, "type": "button"}
        return None

    def band(self, page, device):
        # [(left edge in pixels, signature, keys wide)] for the items of the touch strip, then for the dials left without one
        part = device.TOUCHSCREEN_PIXEL_WIDTH // device.DIAL_COUNT
        placed = [w for w in (page["widgets"] if page else []) if self.on_strip(w) and self.visible(w) and w["x"] // 2 < device.DIAL_COUNT]
        covered = {cell for w in placed for cell in range(w["x"] // 2, (w["x"] + w["w"]) // 2)}
        faces = [(cell, self.face(knob, page)) for cell, knob in self.knobs(page).items() if cell not in covered and cell < device.DIAL_COUNT]
        return ([(w["x"] // 2 * part, keyart.signature(self.seen(w), self.shaped(w)), max(w["w"], 2)) for w in placed]
                + [(cell * part, keyart.signature(self.seen(face), face), 2) for cell, face in faces if face])

    def frames(self, page, cols, rows):
        # {key: (signature, keys wide, keys high, column in the widget, row in the widget)}
        out = {}
        for w in page["widgets"] if page else []:
            if not self.visible(w) or self.on_strip(w) or w.get("type") == "dial":
                continue
            wide, high = max(w["w"] // 2, 1), max(w["h"] // 2, 1)
            signature = keyart.signature(self.seen(w), w)
            for dy in range(high):
                for dx in range(wide):
                    col, row = w["x"] // 2 + dx, w["y"] // 2 + dy
                    if col < cols and row < rows:
                        out[row * cols + col] = (signature, wide, high, dx, dy)
        return out

    async def paint(self, pages):
        from PIL import Image, ImageDraw
        from StreamDeck.ImageHelpers import PILHelper

        device = self.device
        if not device.is_visual():
            return
        px = device.KEY_PIXEL_WIDTH
        if self.level != self.brightness():
            self.level = self.brightness()
            await asyncio.to_thread(device.set_brightness, self.level)
        page = self.current(pages)
        frames = self.frames(page, device.KEY_COLS, device.KEY_ROWS)
        changed = {key: frames.get(key) for key in range(device.KEY_COUNT) if self.shown.get(key) != (frames.get(key) or "")}
        if dials_of(type(device)):
            changed["strip"] = self.band(page, device)
        if device.SCREEN_PIXEL_WIDTH:
            changed["screen"] = (page["name"], time.strftime("%H:%M"))
        changed = {key: frame for key, frame in changed.items() if self.shown.get(key) != (frame or "")}
        if not changed:
            return

        def whole(key, image, write):
            if self.pixels.get(key) != image.tobytes():
                write(image)
                self.pixels[key] = image.tobytes()

        def send():
            keyart.pillow()
            with device:
                if "strip" in changed:
                    wide, high = device.TOUCHSCREEN_PIXEL_WIDTH, device.TOUCHSCREEN_PIXEL_HEIGHT
                    strip = Image.new("RGB", (wide, high))
                    for left, signature, keys in changed.pop("strip"):
                        strip.paste(keyart.draw(signature, keys, 1, high), (left, 0))
                    # The whole strip goes out in one picture: a part of it would need each model's own rotation.
                    whole("strip", strip, lambda image: device.set_touchscreen_image(PILHelper.to_native_touchscreen_format(device, image), 0, 0, wide, high))
                if "screen" in changed:
                    name, clock = changed.pop("screen")
                    wide, high = device.SCREEN_PIXEL_WIDTH, device.SCREEN_PIXEL_HEIGHT
                    screen = Image.new("RGB", (wide, high))
                    draw = ImageDraw.Draw(screen)
                    keyart._text(draw, (10, high / 2), name, wide * 0.6, high * 0.4, keyart.ink((0, 0, 0)), "lm")
                    keyart._text(draw, (wide - 10, high / 2), clock, wide * 0.3, high * 0.4, keyart.ink((0, 0, 0), dim=True), "rm")
                    whole("screen", screen, lambda image: device.set_screen_image(PILHelper.to_native_screen_format(device, image)))
                for key, frame in changed.items():
                    image = None
                    if frame:
                        signature, wide, high, dx, dy = frame
                        image = keyart.draw(signature, wide, high, px).crop((dx * px, dy * px, (dx + 1) * px, (dy + 1) * px))
                    pixels = image.tobytes() if image else b""
                    if self.pixels.get(key) != pixels:
                        device.set_key_image(key, PILHelper.to_native_key_format(device, image) if image else None)
                        self.pixels[key] = pixels

        now = dict(changed)
        await asyncio.to_thread(send)
        if self.device is device:
            self.shown.update({key: frame or "" for key, frame in now.items()})

    def drawn(self, w, page):
        # (the widget as keyart draws it, the height of one key in pixels), or None for a dial that shows nothing of its own
        if w.get("type") == "dial":
            face = self.face(w, page) if page else None
            return (face, STRIP) if face else None
        if "y" in w and self.on_strip(w):
            return self.shaped(w), STRIP
        return w, key_size(self.deck)

    def preview(self, widget):
        page = next((p for p in self.pages() if any(w["id"] == widget.get("id") for w in p["widgets"])), None)
        shown = self.drawn(widget, page)
        if not shown:
            return None
        widget, px = shown
        wide, high = max(int(widget.get("w", 2)) // 2, 1), max(int(widget.get("h", 2)) // 2, 1)
        out = io.BytesIO()
        keyart.draw(keyart.signature(self.seen(widget), widget), min(wide, 16), min(high, 8), px).save(out, "PNG")
        return out.getvalue()

    def marks(self, page_id):
        page = next((p for p in self.pages() if p["id"] == page_id), None)
        out = {}
        for w in page["widgets"] if page else []:
            shown = self.drawn(w, page) if self.visible(w) else None
            out[w["id"]] = hashlib.md5(keyart.signature(self.seen(shown[0]), shown[0]).encode("utf-8", "replace")).hexdigest()[:10] if shown else ""
        return out

    def widget_at(self, col, row, strip=False, part=0):
        # The widget under a key, or under a part of the touch strip: (widget as keyart sees it, its key across, its key down).
        pages = self.pages()
        page = self.current(pages) if pages else None
        for w in page["widgets"] if page else []:
            dx, dy = col - w["x"] // 2, row - w["y"] // 2
            if 0 <= dx < max(w["w"] // 2, 1) and 0 <= dy < max(w["h"] // 2, 1) and self.on_strip(w) == strip and w.get("type") != "dial":
                if not self.visible(w):
                    return None
                return (self.shaped(w), dx * 2 + part, 0) if strip else (w, dx, dy)
        knob = self.knobs(page).get(col) if strip else None
        face = self.face(knob, page) if knob else None
        return (face, part, 0) if face else None

    def key(self, key, down):
        device = self.device
        if not device:
            return
        if key >= device.KEY_COUNT:
            # The two touch keys of a Neo turn the pages.
            return self.go("prev" if key == device.KEY_COUNT else "next") if down else None
        self.push(key, down, self.widget_at(key % device.KEY_COLS, key // device.KEY_COLS) if down else None)

    def driven(self, dial):
        pages = self.pages()
        knob = self.knobs(self.current(pages) if pages else None).get(dial)
        if knob and knob.get("mode") in ("control", "media", "pages", "actions"):
            return knob
        spot = self.widget_at(dial, self.grid().get("rows", 0), strip=True)
        return spot[0] if spot else None

    def dial(self, dial, event, value):
        w = self.driven(dial)
        if not w:
            return
        if event.name == "TURN":
            return self.fire(w["id"], ("turn", value)) if value else None
        kind, mode = w.get("type"), w.get("mode")
        if kind == "slider" or (kind == "dial" and mode == "control"):
            return self.fire(w["id"], "mute") if value else None
        if kind == "dial" and mode != "actions":
            return self.fire(w["id"], [{"do": "media.toggle"}]) if value and mode == "media" else None
        self.push(("dial", dial), value, (w, 0, 0) if value else None)

    def touch(self, event, at):
        device = self.device
        if not device or not device.DIAL_COUNT:
            return
        if event.name == "DRAG":
            return self.go("next" if at["x_out"] < at["x"] else "prev")
        part = device.TOUCHSCREEN_PIXEL_WIDTH // device.DIAL_COUNT
        spot = self.widget_at(at["x"] // part, self.grid().get("rows", 0), strip=True, part=at["x"] % part * 2 // part)
        if not spot:
            return
        w = spot[0]
        if event.name == "LONG" and (w.get("holdActions") or w.get("type") in keyart.TIMERS):
            return self.fire(w["id"], "hold")
        self.push("touch", True, spot)
        self.push("touch", False)

    def push(self, key, down, spot=None):
        if down:
            w, dx, dy = spot or (None, 0, 0)
            if not w:
                return
            if w.get("type") not in PRESSED:
                do = (keyart.face_at(self.seen(w), w, dx, dy) or {}).get("do")
                return self.fire(w["id"], do) if do and not w.get("review") else None
            self.down[key] = w["id"]
            if w["type"] == "slider":
                return self.slide(key, w["id"], keyart.slider_part(w, dx, dy), REPEAT_AFTER)
            if w.get("holdActions") or w["type"] in keyart.TIMERS:
                hold = min(max(float(w.get("holdTime") or HOLD), 0.2), 5)
                self.holds[key] = self.loop.call_later(hold, self.held, key)
            return
        wid = self.down.pop(key, None)
        timer = self.holds.pop(key, None)
        if timer:
            timer.cancel()
        w = decks.find(self.deck, wid) if wid else None
        if not w or w.get("type") == "slider" or w.get("mode") == "control":
            return
        if not w.get("doubleActions"):
            return self.fire(wid, "tap")
        waiting = self.taps.pop(wid, None)
        if waiting:
            waiting.cancel()
            return self.fire(wid, "double")
        self.taps[wid] = self.loop.call_later(DOUBLE, self.fire, wid, "tap")

    def held(self, key):
        self.holds.pop(key, None)
        wid = self.down.pop(key, None)
        if wid:
            self.fire(wid, "hold")

    def slide(self, key, wid, part, wait):
        if self.down.get(key) != wid:
            return
        self.fire(wid, part)
        if part != "mute":
            self.holds[key] = self.loop.call_later(wait, self.slide, key, wid, part, REPEAT_EVERY)

    async def step(self, w, part):
        level, _, meta = keyart.level_of(self.seen(w), w)
        out = {"client": [], "errors": []}
        if w.get("review") or (w.get("control") not in self.host.controls and not self.host.aimed(w.get("control"))):
            return out
        many = meta.get("pool") and keyart._defaults(meta, w).get("target") in ("group", "others")
        if part == "mute":
            return await self.host.run([{**w, "do": meta["tap"]}]) if meta.get("tap") and not many else out
        level = min(max(level + (part if isinstance(part, float) else STEP if part == "more" else -STEP), 0), 1)
        keyart.HELD[w["id"]] = (level, time.monotonic() + 2)
        try:
            await self.host.set_control(decks.with_others(self.deck, w["id"], w), level)
        except (OSError, RuntimeError) as e:
            out["errors"].append(str(e))
        self.host.kick()
        return out

    async def turned(self, w, clicks):
        kind, mode = w.get("type"), w.get("mode")
        if kind == "slider":
            return await self.step(w, clicks * TICK)
        if kind == "dial" and mode == "pages":
            self.go("next" if clicks > 0 else "prev")
            return NOTHING
        if kind == "media.player" or (kind == "dial" and mode == "media"):
            if time.monotonic() - self.skipped < SKIP_EVERY:
                return NOTHING
            self.skipped = time.monotonic()
            return await self.host.run([{"do": "media.next" if clicks > 0 else "media.prev"}])
        # shortcut: any other item (a timer, a gauge) ignores the dial, give timers a minute per click if asked.
        actions = w.get("rightActions" if clicks > 0 else "leftActions") if kind in ("button", "dial") else None
        out = NOTHING
        for _ in range(min(abs(clicks), TICKS) if actions else 0):
            done = await self.host.run(actions)
            out = {"client": out["client"] + done["client"], "errors": out["errors"] + done["errors"]}
        return out

    def fire(self, wid, gesture):
        self.taps.pop(wid, None)
        job = asyncio.create_task(self.press(wid, gesture))
        self.jobs.add(job)
        job.add_done_callback(self.jobs.discard)

    async def press(self, wid, gesture):
        devices.acting.set(self.device_key)
        w = decks.find(self.deck, wid)
        if not w:
            return
        devices.pinned.set(self.host.pinned_of(w, devices.acting.get()))
        devices.aim.set(devices.pinned.get() or self.host.auto_of(devices.acting.get()))
        if w.get("type") == "dial" and w.get("mode") == "control":
            w = {**w, "type": "slider"}
        if isinstance(gesture, list):
            out = await self.host.run(gesture)
        elif isinstance(gesture, tuple):
            out = await self.turned(w, gesture[1])
        elif w.get("type") == "slider":
            out = await self.step(w, gesture)
        elif w.get("type") in keyart.TIMERS:
            out = await self.host.run(keyart.timer_actions(self.host, w, gesture))
        else:
            out = await self.host.press(w, gesture)
        self.client(out["client"])
        self.error = out["errors"][0] if out["errors"] else None
        if self.error:
            print(f"Stream Deck: {self.error}", flush=True)
        self.wake.event.set()


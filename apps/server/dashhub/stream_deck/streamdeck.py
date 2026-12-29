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

from ..dashboard import deck as decks
from ..displays import devices
from . import keyart, keypanel, keytheme
from ..core import logic
from ..platform.activity_native import IdleProbe
from ..api import read_capped
from ..extensions.host import CONFIRMS, gesture_key
from ..core.paths import DATA, read_json, write_json

FILE = DATA / "streamdeck.json"
TARGET = "streamdeck"
# The Elgato app as the system names its process: StreamDeck.exe on Windows, Stream Deck on macOS. On Linux, streamdeck is streamdeck-ui.
ELGATO = {"streamdeck.exe", "stream deck", "streamdeck"}
NAMES = {0x0060: "Stream Deck (2017)", 0x006D: "Stream Deck (2019)", 0x0080: "Stream Deck MK.2", 0x00A5: "Stream Deck MK.2 (scissor keys)",
         0x00B9: "Stream Deck 15-key module"}
MADE_BY = 0x0FD9
HOLD, DOUBLE = 0.6, 0.3
TWICE = 0.5  # a double press must not answer the question it opens
PRESSED = {"button", "dial", "slider", *keyart.TIMERS}
STEP, REPEAT_AFTER, REPEAT_EVERY = 0.05, 0.4, 0.12
# One click of a dial on a slider, the most clicks one report may turn a button by, and the pause between two tracks skipped.
TICK, TICKS, SKIP_EVERY = 0.02, 5, 0.3
NOTHING = {"client": [], "errors": []}
STRIP = 100
FAILED_FOR, PANEL_FOR, AWAKE_FOR = 3, 20, 60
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
        from ..platform.windows import load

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
        # By key, while it is pressed: the id of its widget, the face it shows, the timer of a long press or of the next repeat, and
        # (since, seconds) of the bar that fills. `taps` holds (widget id, timer) while a second press may still come, `twice`
        # the keys on their second press, and `jobs` the presses that run, so that they are not garbage collected.
        self.down, self.faces, self.holds, self.taps, self.twice, self.filled, self.jobs = {}, {}, {}, {}, set(), {}, set()
        self.panel, self.asleep, self.used, self.idle, self.sending = None, False, time.monotonic(), None, {}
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
        if self.idle:
            self.idle.close()
        self.found = self.info = self.access = self.why = self.probed = self.idle = None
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
        keyart.forget()
        for key, url in wanted.items():
            try:
                if url:
                    async with self.host.http.get(url) as answer:
                        answer.raise_for_status()
                        data = await read_capped(answer, 10 << 20)
                else:
                    media = self.host.plugins["media"]
                    data = (await media.backend.art(media.prefer))[0]
                image = Image.open(io.BytesIO(data)).convert("RGB")
                image.thumbnail((192, 192))
                keyart.COVERS[key] = image
            except Exception:
                keyart.MISSES[key] = time.monotonic()
        self.fetching = None
        self.wake.event.set()

    async def lyrics(self):
        (title, artist, duration), keyart.LYRICS = keyart.LYRICS, None
        media, key = self.host.plugins.get("media"), f"{title}|{artist}"
        try:
            await media.lyrics_of(key, title, artist, duration)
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
        return 0 if self.asleep else int(self.grid().get("brightness", 70))

    async def away(self):
        # Nobody has touched the PC or the keys for a while, or the session is locked. A press on a dark key keeps it lit for a minute.
        after, quiet = self.grid().get("sleep"), time.monotonic() - self.used
        if not after or quiet < AWAKE_FOR:
            return False
        if self.simulated():
            return quiet >= after * 60
        self.idle = self.idle or IdleProbe()
        seen = await self.idle.read()
        # Some Linux desktops never say how long the PC was idle: the keys then only follow the lock.
        return bool(seen.locked) or seen.idle_seconds is not None and min(quiet, seen.idle_seconds, seen.controller_idle_seconds or quiet) >= after * 60

    def woken(self):
        # The press that lights dark keys up does nothing else: nobody could read them.
        self.used, asleep, self.asleep = time.monotonic(), self.asleep, False
        if asleep:
            self.wake.event.set()
        return asleep

    async def drop(self, reset):
        device, self.device = self.device, None
        self.shown, self.pixels = {}, {}
        for timer in (*self.holds.values(), *(timer for _, timer in self.taps.values())):
            timer.cancel()
        self.down, self.faces, self.holds, self.taps, self.twice, self.filled, self.panel = {}, {}, {}, {}, set(), {}, None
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
        used, asleep = self.used, bool(self.device) and await self.away()
        if used == self.used:
            self.asleep = asleep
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
                "page": self.current(pages)["id"] if pages else None, "error": self.error, "sim": sim, "panel": self.panel_mark(),
                "blank": mark(blank) if (blank := keyart.bare(self.host, 0, 0)) else None}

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
        self.panel = None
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
        if self.panel and (time.monotonic() > self.panel["until"] or not decks.find(self.deck, self.panel["w"]["id"])):
            self.panel = None
        out = {key: (keyart.bare(self.host, key % cols, key // cols, face), 1, 1, 0, 0)
               for key, (face, _) in (self.board(cols, rows) if self.panel else {}).items()}
        for w in page["widgets"] if page and not self.panel else []:
            if not self.visible(w) or self.on_strip(w) or w.get("type") == "dial":
                continue
            wide, high = max(w["w"] // 2, 1), max(w["h"] // 2, 1)
            signature = keyart.signature(self.seen(w), w)
            for dy in range(high):
                for dx in range(wide):
                    col, row = w["x"] // 2 + dx, w["y"] // 2 + dy
                    if col < cols and row < rows:
                        out[row * cols + col] = (signature, wide, high, dx, dy)
        for key in set(range(cols * rows)) - set(out):
            if blank := keyart.bare(self.host, key % cols, key // cols):
                out[key] = (blank, 1, 1, 0, 0)
        for key, (since, seconds) in self.filled.items():
            share = (time.monotonic() - since) / seconds
            if key in out:
                out[key] = (*out[key], 0 if share * seconds < 0.15 else min(round(share * 10), 10) / 10)
                keyart.soon(seconds / 10)
        return out

    async def paint(self, pages):
        from PIL import Image, ImageDraw
        from StreamDeck.ImageHelpers import PILHelper

        device = self.device
        if not device.is_visual():
            return
        px, ground = device.KEY_PIXEL_WIDTH, keytheme.rgb(keytheme.worn(self.host)["ground"])
        if self.level != self.brightness():
            self.level = self.brightness()
            await asyncio.to_thread(device.set_brightness, self.level)
        page = self.current(pages)
        frames = self.frames(page, device.KEY_COLS, device.KEY_ROWS)
        changed = {key: frames.get(key) for key in range(device.KEY_COUNT) if self.shown.get(key) != (frames.get(key) or "")}
        if dials_of(type(device)):
            changed["strip"] = [*self.band(page, device), ground]
        if device.SCREEN_PIXEL_WIDTH:
            changed["screen"] = (page["name"], time.strftime("%H:%M"), ground)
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
                    strip = Image.new("RGB", (wide, high), ground)
                    for left, signature, keys in changed.pop("strip")[:-1]:
                        strip.paste(keyart.draw(signature, keys, 1, high), (left, 0))
                    # The whole strip goes out in one picture: a part of it would need each model's own rotation.
                    whole("strip", strip, lambda image: device.set_touchscreen_image(PILHelper.to_native_touchscreen_format(device, image), 0, 0, wide, high))
                if "screen" in changed:
                    name, clock, _ = changed.pop("screen")
                    wide, high = device.SCREEN_PIXEL_WIDTH, device.SCREEN_PIXEL_HEIGHT
                    screen = Image.new("RGB", (wide, high), ground)
                    draw = ImageDraw.Draw(screen)
                    keyart._text(draw, (10, high / 2), name, wide * 0.6, high * 0.4, keyart.ink(ground), "lm")
                    keyart._text(draw, (wide - 10, high / 2), clock, wide * 0.3, high * 0.4, keyart.ink(ground, dim=True), "rm")
                    whole("screen", screen, lambda image: device.set_screen_image(PILHelper.to_native_screen_format(device, image)))
                for key, frame in changed.items():
                    image = None
                    if frame:
                        signature, wide, high, dx, dy, *held = frame
                        image = keyart.draw(signature, wide, high, px).crop((dx * px, dy * px, (dx + 1) * px, (dy + 1) * px))
                        if held and held[0]:
                            image = keyart.filling(image, held[0])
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
            out[w["id"]] = mark(keyart.signature(self.seen(shown[0]), shown[0])) if shown else ""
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
        if not device or (down and self.woken()):
            return
        if key >= device.KEY_COUNT:
            # The two touch keys of a Neo turn the pages.
            return self.go("prev" if key == device.KEY_COUNT else "next") if down else None
        if self.panel and key not in self.down:
            return self.panel_key(key, down)
        self.push(key, down, self.widget_at(key % device.KEY_COLS, key // device.KEY_COLS) if down else None)

    # ---- What a key can't show in place takes all of them for a moment: the PIN code, a level, the minutes of a timer ----

    def open(self, kind, w, **more):
        device = self.device
        if not device or not device.is_visual() or device.KEY_COUNT < 6:
            return False
        self.panel = {"kind": kind, "w": w, "typed": "", "part": 0, "note": "", "at": None, "until": time.monotonic() + PANEL_FOR, **more}
        self.wake.event.set()
        return True

    def open_level(self, w, slide=None):
        if not w.get("review"):
            self.open("level", w, slide=slide, at=slide["at"] if slide else None)

    def board(self, cols, rows):
        p = self.panel
        if p["kind"] != "level":
            return keypanel.digits(p, cols, rows)
        if p["slide"]:
            return keypanel.levels(p["at"], False, None, cols, rows)
        level, muted, meta = keyart.level_of(self.seen(p["w"]), p["w"])
        return keypanel.levels(level, muted, bool(meta.get("tap")), cols, rows)

    def panel_mark(self):
        if not self.panel or not self.device:
            return None
        faces = self.frames(None, self.device.KEY_COLS, self.device.KEY_ROWS)
        return {key: mark(frame[0]) for key, frame in faces.items()} if self.panel else None

    def key_face(self, key, blank):
        # For the editor: a key of the panel, or a key with no item.
        if blank:
            cols = self.grid().get("cols") or 5
            return keyart.bare(self.host, key % cols, key // cols)
        frame = self.frames(None, self.device.KEY_COLS, self.device.KEY_ROWS).get(key) if self.panel and self.device else None
        return frame and frame[0]

    def panel_key(self, key, down):
        timer = self.holds.pop(key, None)
        if timer:
            timer.cancel()
        does = self.board(self.device.KEY_COLS, self.device.KEY_ROWS).get(key, (None, None))[1] if down else None
        if does:
            self.panel["until"] = time.monotonic() + PANEL_FOR
            self.panel_do(key, does, REPEAT_AFTER)

    def panel_do(self, key, does, wait):
        p = self.panel
        if not p:
            return
        p["note"] = ""
        if does == "close":
            self.panel = None
        elif does == "part":
            p["part"] += 1
        elif does == "erase":
            p["typed"] = p["typed"][:-1]
        elif does == "ok":
            self.job(self.typed(p))
        elif isinstance(does, str):
            p["typed"] = (p["typed"] + does)[:8 if p["kind"] == "pin" else 3]
        else:
            self.job(self.panel_level(p, does))
            if does[0] == "by":
                self.holds[key] = self.loop.call_later(wait, self.panel_do, key, does, REPEAT_EVERY)
        self.wake.event.set()

    async def panel_level(self, p, does):
        w, (how, value) = p["w"], does
        self.aim(w)
        if p["slide"]:
            p["at"] = min(max(p["at"] + value if how == "by" else value, 0), 1)
            does = [slid(p["slide"], p["at"])]
            return self.told(w["id"], await self.latest(w["id"], lambda: self.host.run(does)))
        self.told(w["id"], await self.step(w, value if how == "by" else "mute" if how == "mute" else {"to": value}))

    async def typed(self, p):
        w, text = p["w"], p["typed"]
        if p["kind"] == "minutes":
            self.panel = None
            if int(text or 0):
                self.told(w["id"], await self.host.run(keyart.timer_set(w, int(text), True)))
        elif text:
            p["typed"] = ""  # A second press on the check key while the code is read finds nothing to send.
            refused = await self.host.pin_refusal(text)
            if self.panel is not p:
                return
            if not refused:
                self.panel = None
                self.fire(w["id"], p["gesture"], True)
            elif refused[0] == "wrong":
                p["note"] = refused[1]
            else:
                self.panel = None
                self.told(w["id"], {"client": [], "errors": [refused[1]]})
        self.wake.event.set()

    def driven(self, dial):
        pages = self.pages()
        knob = self.knobs(self.current(pages) if pages else None).get(dial)
        if knob and knob.get("mode") in ("control", "media", "pages", "actions"):
            return knob
        spot = self.widget_at(dial, self.grid().get("rows", 0), strip=True)
        return spot[0] if spot else None

    def dial(self, dial, event, value):
        if event.name != "TURN" and not value:
            # The page may have changed since the push.
            return self.push(("dial", dial), False)
        w = self.driven(dial)
        if not w or (value and self.woken()):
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
        if not device or not device.DIAL_COUNT or self.woken():
            return
        if event.name == "DRAG":
            return self.go("next" if at["x_out"] < at["x"] else "prev")
        part = device.TOUCHSCREEN_PIXEL_WIDTH // device.DIAL_COUNT
        spot = self.widget_at(at["x"] // part, self.grid().get("rows", 0), strip=True, part=at["x"] % part * 2 // part)
        if not spot:
            return
        self.push("touch", True, spot)
        if event.name == "LONG" and "touch" in self.holds:
            self.holds["touch"].cancel()
            self.held("touch")
        self.push("touch", False)

    def push(self, key, down, spot=None):
        if not down:
            return self.release(key)
        w, dx, dy = spot or (None, 0, 0)
        if not w:
            return
        face = None if w.get("type") in PRESSED else keyart.face_at(self.seen(w), w, dx, dy) or {}
        if face is not None and (w.get("review") or not (face.get("hold") or face.get("double") or face.get("slide"))):
            return None if w.get("review") else self.tapped(w, face)
        part = keyart.slider_part(w, dx, dy) if w["type"] == "slider" else None
        self.down[key], self.faces[key] = w["id"], face
        if part and part != "mute":
            return self.slide(key, w["id"], part, REPEAT_AFTER)
        # A second press counts as soon as the key goes down, whatever time it takes to come back up.
        last = self.taps.get(key)
        if last and last[0] == w["id"]:
            self.taps.pop(key)[1].cancel()
            self.twice.add(key)
        asked = keyart.ARMED[w["id"]][0] if keyart.armed(w) else None
        by_hold = self.by_hold(w, "tap") and not w.get("doubleActions") and not held_for(w, face)
        if isinstance(asked, tuple) or by_hold:
            gesture = asked[1] if isinstance(asked, tuple) else "tap"
            if key == "touch":
                # The strip reports a touch once it is over, so nobody can hold it for three seconds: it asks for the code.
                del self.down[key], self.faces[key]
                keyart.ARMED.pop(w["id"], None)
                return self.job(self.locked(w, gesture, True))
            keyart.ARMED[w["id"]] = ("hold", gesture), time.monotonic()
            return self.wait(key, keyart.PROOF)
        if seconds := held_for(w, face):
            self.wait(key, seconds)

    def wait(self, key, seconds):
        self.holds[key] = self.loop.call_later(seconds, self.held, key)
        self.filled[key] = time.monotonic(), seconds
        self.wake.event.set()

    def by_hold(self, w, gesture):
        return self.grid().get("pin") == "hold" and w.get("type") == "button" and self.confirm_of(w, gesture) == "pin"

    def confirm_of(self, w, gesture):
        own = w.get(CONFIRMS[gesture_key(w, gesture)])
        if w.get("type") != "button" or gesture != "tap" or own == "pin":
            return own
        # As on the screens: a state changes the question of a tap, and never lifts a PIN.
        return (keyart.rule_of(self.seen(w).state, w) or {}).get("confirm") or own

    def release(self, key):
        wid, face, twice = self.down.pop(key, None), self.faces.pop(key, None), key in self.twice
        self.twice.discard(key)
        waited = self.filled.pop(key, None)
        if waited:
            self.wake.event.set()
        timer = self.holds.pop(key, None)
        if timer:
            timer.cancel()
        w = decks.find(self.deck, wid) if wid else None
        if not w or (w.get("type") == "dial" and w.get("mode") == "control"):
            return
        asked = keyart.ARMED[wid][0] if keyart.armed(w) else None
        if isinstance(asked, tuple):
            # Let go too soon: the key keeps saying how long to hold it.
            keyart.ARMED[wid] = asked, time.monotonic()
            return
        if asked in ("hold", "double"):
            # "Press again" after a long or a double press: a plain press answers for that gesture.
            return self.fire(wid, asked)
        if w.get("type") == "slider" and not waited:
            return
        double = face.get("double") if face is not None else w.get("doubleActions")
        if not double:
            return self.tapped(w, face)
        if twice:
            return self.fire(wid, "double") if face is None else self.does(w, double)
        self.taps[key] = wid, self.loop.call_later(DOUBLE, self.once, key, w, face)

    def once(self, key, w, face):
        self.taps.pop(key, None)
        self.tapped(w, face)

    def tapped(self, w, face):
        if face is None:
            return self.fire(w["id"], "tap")
        do = face.get("do")
        if do and (not face.get("confirm") or self.sure(w, do)):
            self.does(w, do)

    def does(self, w, do):
        if do != keyart.MORE:
            return self.fire(w["id"], do)
        keyart.SCROLL[w["id"]] = keyart.SCROLL.get(w["id"], 0) + 1
        self.wake.event.set()

    def sure(self, w, what):
        # A Stream Deck has no dialog: the first press turns the key into the question, the second one answers it.
        if keyart.armed(w, what):
            if time.monotonic() - keyart.ARMED[w["id"]][1] < TWICE:
                return False
            del keyart.ARMED[w["id"]]
            return True
        keyart.ARMED[w["id"]] = (what, time.monotonic())
        self.wake.event.set()
        return False

    def held(self, key):
        self.holds.pop(key, None)
        self.filled.pop(key, None)
        self.twice.discard(key)
        wid, face = self.down.pop(key, None), self.faces.pop(key, None)
        w = decks.find(self.deck, wid) if wid else None
        if not w:
            return
        asked = keyart.ARMED[wid][0] if keyart.armed(w) else None
        if isinstance(asked, tuple):
            del keyart.ARMED[wid]
            return self.fire(wid, asked[1], True)
        if face is None:
            return self.open_level(w) if w.get("type") == "slider" else self.fire(wid, "hold")
        return self.does(w, face["hold"]) if face.get("hold") else self.open_level(w, face["slide"])

    def slide(self, key, wid, part, wait):
        if self.down.get(key) != wid:
            return
        self.fire(wid, part)
        self.holds[key] = self.loop.call_later(wait, self.slide, key, wid, part, REPEAT_EVERY)

    async def step(self, w, part):
        level, _, meta = keyart.level_of(self.seen(w), w)
        if w.get("review") or (w.get("control") not in self.host.controls and not self.host.aimed(w.get("control"))):
            return NOTHING
        many = meta.get("pool") and keyart._defaults(meta, w).get("target") in ("group", "others")
        if part == "mute":
            return await self.host.run([{**w, "do": meta["tap"]}]) if meta.get("tap") and not many else NOTHING
        level = part["to"] if isinstance(part, dict) else min(max(level + (part if isinstance(part, float) else STEP if part == "more" else -STEP), 0), 1)
        keyart.HELD[w["id"]] = (level, time.monotonic() + 2)

        async def send():
            try:
                await self.host.set_control(decks.with_others(self.deck, w["id"], w), level)
            except (OSError, RuntimeError) as e:
                return {"client": [], "errors": [str(e)]}
            return NOTHING

        out = await self.latest(w["id"], send)
        self.host.kick()
        return out

    async def latest(self, wid, send):
        # One level at a time: a slow service given several at once could end on an older one. The last one asked wins.
        if wid in self.sending:
            self.sending[wid] = send
            return NOTHING
        self.sending[wid] = None
        try:
            out = await send()
            while send := self.sending[wid]:
                self.sending[wid] = None
                out = await send()
            return out
        finally:
            del self.sending[wid]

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
        if kind == "timer" and keyart.settable(self.host, w):
            return await self.host.run(keyart.timer_set(w, min(max(round(keyart.timing(self.host, w)["total"] / 60) + clicks, 1), 999)))
        if kind not in PRESSED:
            shown = self.shaped(w)
            slide = next((f["slide"] for f in keyart.view(self.seen(shown), shown).get("faces") or [] if f.get("slide")), None)
            if not slide or w.get("review"):
                return NOTHING
            key = f"{w['id']}/slide"
            level, until = keyart.HELD.get(key, (0, 0))
            level = min(max((level if until > time.monotonic() else slide["at"]) + clicks * TICK, 0), 1)
            keyart.HELD[key] = level, time.monotonic() + 2
            return await self.latest(w["id"], lambda: self.host.run([slid(slide, level)]))
        actions = w.get("rightActions" if clicks > 0 else "leftActions") if kind in ("button", "dial") else None
        out = NOTHING
        for _ in range(min(abs(clicks), TICKS) if actions else 0):
            done = await self.host.run(actions)
            out = {"client": out["client"] + done["client"], "errors": out["errors"] + done["errors"]}
        return out

    def job(self, work):
        job = asyncio.create_task(work)
        self.jobs.add(job)
        job.add_done_callback(self.jobs.discard)

    def fire(self, wid, gesture, proven=False):
        self.job(self.press(wid, gesture, proven))

    def aim(self, w):
        devices.acting.set(self.device_key)
        devices.pinned.set(self.host.pinned_of(w, devices.acting.get()))
        devices.aim.set(devices.pinned.get() or self.host.auto_of(devices.acting.get()))

    async def press(self, wid, gesture, proven=False):
        w = decks.find(self.deck, wid)
        if not w:
            return
        self.aim(w)
        if w.get("type") == "dial" and w.get("mode") == "control":
            w = {**w, "type": "slider"}
        if isinstance(gesture, list):
            out = await self.host.run(gesture)
        elif isinstance(gesture, tuple):
            out = await self.turned(w, gesture[1])
        elif w.get("type") == "slider":
            # One key can't hold a plus and a minus: a press mutes, or opens the level when there is nothing to mute.
            if gesture == "tap" and not keyart.level_of(self.seen(w), w)[2].get("tap"):
                return self.open_level(w)
            out = await self.step(w, "mute" if gesture == "tap" else gesture)
        elif w.get("type") in keyart.TIMERS:
            if gesture == "hold" and keyart.settable(self.host, w) and self.open("minutes", w):
                return
            out = await self.host.run(keyart.timer_actions(self.host, w, gesture))
        else:
            confirm = None if proven else self.confirm_of(w, gesture)
            if confirm == "tap" and not self.sure(w, gesture):
                return
            slider = decks.hold_slider(w) if gesture == "hold" and (w.get("holdSlider") or {}).get("control") else None
            if confirm == "pin" and not (slider and not w.get("holdActions")):
                return await self.locked(w, gesture)
            out = NOTHING if slider and not w.get("holdActions") else await self.host.press({**w, **dict.fromkeys(CONFIRMS.values(), "none")}, gesture)
            if slider:
                self.open_level({**slider, "id": wid, "type": "slider", "review": w.get("review")})
        self.told(wid, out)

    async def locked(self, w, gesture, typed=False):
        if self.grid().get("pin") == "hold" and not typed:
            keyart.ARMED[w["id"]] = ("hold", gesture), time.monotonic()
            return self.wake.event.set()
        refused = await self.host.pin_refusal(None)
        if refused[0] != "ask" or not self.open("pin", w, gesture=gesture):
            self.told(w["id"], {"client": [], "errors": [refused[1]]})

    def told(self, wid, out):
        self.client(out["client"])
        self.error = out["errors"][0] if out["errors"] else None
        if self.error:
            print(f"Stream Deck: {self.error}", flush=True)
            keyart.FAILED[wid] = self.error, time.monotonic() + FAILED_FOR
        self.wake.event.set()


def png(signature):
    out = io.BytesIO()
    keyart.draw(signature, 1, 1, 96).save(out, "PNG")
    return out.getvalue()


def mark(signature):
    return hashlib.md5(signature.encode("utf-8", "replace")).hexdigest()[:10]


def held_for(w, face):
    """How long a key is held before it does its other job, 0 when it has none."""
    if face is not None:
        return HOLD if face.get("hold") or face.get("slide") else 0
    if w["type"] == "slider" or w["type"] in keyart.TIMERS:
        return HOLD
    return min(max(float(w.get("holdTime") or HOLD), 0.2), 5) if w.get("holdActions") or (w.get("holdSlider") or {}).get("control") else 0


def slid(slide, level):
    most = slide.get("most", 1)
    return {**slide["do"], slide["key"]: round(level * most) if most > 1 else round(level, 2)}

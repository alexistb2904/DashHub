"""The Stream Deck as a device: its models, reaching it over USB or simulating it, and the Elgato app that may hold it."""
import collections
import functools
import sys
import threading
import time

import psutil
from StreamDeck.Transport.Transport import Transport, TransportError

# The Elgato app as the system names its process: StreamDeck.exe on Windows, Stream Deck on macOS. On Linux, streamdeck is streamdeck-ui.
ELGATO = {"streamdeck.exe", "stream deck", "streamdeck"}
NAMES = {0x0060: "Stream Deck (2017)", 0x006D: "Stream Deck (2019)", 0x0080: "Stream Deck MK.2", 0x00A5: "Stream Deck MK.2 (scissor keys)",
         0x00B9: "Stream Deck 15-key module"}
MADE_BY = 0x0FD9
LIST_EVERY = 30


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

"""Small, opt-in native probes. No input events, button states or titles are retained."""
import asyncio
import ctypes as C
import os
import socket
import struct
import sys
import threading
import time
from dataclasses import dataclass

from . import focus


@dataclass(frozen=True)
class IdleSample:
    idle_seconds: float | None = None
    locked: bool | None = None
    interrupted: bool = False
    controller_idle_seconds: float | None = None
    display_wanted: bool | None = None


def _clocks():
    mono = time.monotonic()
    boot = time.clock_gettime(time.CLOCK_BOOTTIME) if hasattr(time, "CLOCK_BOOTTIME") else mono
    return mono, time.time(), boot


class IdleProbe:
    def __init__(self, kind=None, source=None, clocks=_clocks, threshold=300):
        self.backend = kind if kind is not None else (focus.backend() or "unsupported")
        self._source, self._clocks = source, clocks
        self._previous = None
        self._closed = False
        self._threshold = max(15, min(3600, float(threshold)))
        self._mutex = threading.Lock()
        self._next_connect = float("-inf")
        self._linux_session = None
        self._next_session_check = float("-inf")
        self._locked = None
        self._next_gnome_idle = float("-inf")

    def sample(self, threshold=None):
        with self._mutex:
            if threshold is not None:
                seconds = max(15, min(3600, float(threshold)))
                self._threshold = seconds
            return self._sample()

    def _sample(self):
        if self._closed:
            return IdleSample()
        now = self._clocks()
        before, self._previous = self._previous, now
        disrupted = False
        if before is not None:
            monotonic, wall, boot = (a - b for a, b in zip(now, before))
            disrupted = (monotonic < 0 or monotonic > 20 or abs(wall - monotonic) > 2
                         or abs(boot - monotonic) > 2)
        idle = locked = controller = wanted = None
        if self._source is None and now[0] >= self._next_connect:
            self._next_connect = now[0] + 30
            try:
                factory = {"windows": _Windows, "mac": _Mac, "x11": _XIdle}.get(self.backend)
                if self.backend in {"kwin", "sway", "hyprland"}:
                    factory = lambda: _WaylandIdle(15)
                self._source = factory() if factory else None
            except (OSError, RuntimeError, ImportError, AttributeError):
                pass
        if self._source is not None:
            try:
                idle, locked, controller, *more = self._source.sample()
                wanted = more[0] if more else None
            except (OSError, RuntimeError, AttributeError):
                self._source.close()
                self._source = None
                self._next_connect = now[0] + 30
        return IdleSample(idle, locked, disrupted, controller, wanted)

    async def read(self, threshold=None):
        if self._closed:
            return IdleSample()
        sample = await asyncio.to_thread(self.sample, threshold)
        if not sys.platform.startswith("linux") or self.backend == "unsupported":
            return sample
        from .linux import dbus

        now = time.monotonic()
        if now >= self._next_session_check:
            self._next_session_check = now + 5
            try:
                async with asyncio.timeout(0.5):
                    if self._linux_session is None:
                        sid = os.environ.get("XDG_SESSION_ID")
                        reply = await dbus.call("org.freedesktop.login1", "/org/freedesktop/login1",
                                                "org.freedesktop.login1.Manager",
                                                "GetSession" if sid else "GetSessionByPID",
                                                "s" if sid else "u", [sid or os.getpid()], system=True)
                        self._linux_session = reply[0]
                    self._locked = bool(await dbus.get("org.freedesktop.login1", self._linux_session,
                                                       "org.freedesktop.login1.Session", "LockedHint", system=True))
            except Exception:
                self._locked = self._linux_session = None
                self._next_session_check = now + 30
        idle = sample.idle_seconds
        if self.backend == "gnome" and idle is None and now >= self._next_gnome_idle:
            try:
                async with asyncio.timeout(0.3):
                    idle = (await dbus.call("org.gnome.Mutter.IdleMonitor", "/org/gnome/Mutter/IdleMonitor/Core",
                                            "org.gnome.Mutter.IdleMonitor", "GetIdletime"))[0] / 1000
            except Exception:
                self._next_gnome_idle = now + 30
        return IdleSample(idle, sample.locked if sample.locked is not None else self._locked,
                          sample.interrupted, sample.controller_idle_seconds, sample.display_wanted)

    def close(self):
        with self._mutex:
            self._closed = True
            if self._source is not None:
                self._source.close()
                self._source = None


def _tick_idle(now, last):
    delta = (now - last) & 0xFFFFFFFF
    # GetLastInputInfo can report a timestamp ahead of GetTickCount. A very
    # small future reading is not evidence that the user has been idle for weeks.
    return delta / 1000 if delta < 0x80000000 else None


class _Windows:
    def __init__(self):
        from ctypes import wintypes as W

        class LastInput(C.Structure):
            _fields_ = [("cbSize", W.UINT), ("dwTime", W.DWORD)]

        class Gamepad(C.Structure):
            _fields_ = [("buttons", W.WORD), ("left_trigger", C.c_ubyte), ("right_trigger", C.c_ubyte),
                        ("lx", C.c_short), ("ly", C.c_short), ("rx", C.c_short), ("ry", C.c_short)]

        class State(C.Structure):
            _fields_ = [("packet", W.DWORD), ("gamepad", Gamepad)]

        self.input, self.pad = LastInput(C.sizeof(LastInput)), State()
        self.user, self.kernel = C.WinDLL("user32", use_last_error=True), C.WinDLL("kernel32")
        self.user.GetLastInputInfo.argtypes = [C.POINTER(LastInput)]
        self.user.GetLastInputInfo.restype = W.BOOL
        self.kernel.GetTickCount.restype = W.DWORD
        self.user.OpenInputDesktop.argtypes = [W.DWORD, W.BOOL, W.DWORD]
        self.user.OpenInputDesktop.restype = W.HANDLE
        self.user.CloseDesktop.argtypes = [W.HANDLE]
        self.user.CloseDesktop.restype = W.BOOL
        self.user.GetUserObjectInformationW.argtypes = [W.HANDLE, C.c_int, C.c_void_p, W.DWORD, C.POINTER(W.DWORD)]
        self.user.GetUserObjectInformationW.restype = W.BOOL
        self.name, self.needed = C.create_unicode_buffer(128), W.DWORD()
        self.xinput = None
        for library in ("xinput1_4", "xinput9_1_0"):
            try:
                self.xinput = C.WinDLL(library, winmode=0x800).XInputGetState
                self.xinput.argtypes = [W.DWORD, C.POINTER(State)]
                self.xinput.restype = W.DWORD
                break
            except (OSError, AttributeError):
                continue
        class Stick(C.Structure):
            _fields_ = [(name, W.DWORD) for name in ("size", "flags", "x", "y", "z", "r", "u", "v", "buttons", "number", "pov", "a", "b")]

        self.stick = Stick()
        self.sticks, self.present, self.next_scan = {}, (), 0
        self.devices, self.full_scan = 0, 0
        try:
            self.joystick = C.WinDLL("winmm").joyGetPosEx
            self.joystick.argtypes = [W.UINT, C.POINTER(Stick)]
            self.power = C.WinDLL("powrprof").CallNtPowerInformation
            self.power.argtypes = [C.c_int, C.c_void_p, W.ULONG, C.POINTER(W.ULONG), W.ULONG]
            self.wts = C.WinDLL("wtsapi32")
            self.wts.WTSQuerySessionInformationW.argtypes = [W.HANDLE, W.DWORD, C.c_int, C.POINTER(C.c_void_p), C.POINTER(W.DWORD)]
            self.wts.WTSFreeMemory.argtypes = [C.c_void_p]
        except (OSError, AttributeError):
            self.joystick = self.power = self.wts = None
        self.packets, self.next_pads = {}, 0
        self.last_controller = None

    def _elsewhere(self):
        """A screen saver, or a Windows session that is not the one on screen (another user, a closed remote desktop)."""
        running = C.c_int()
        if self.user.SystemParametersInfoW(0x72, 0, C.byref(running), 0) and running.value:
            return True
        return bool(self._session(8, 0))  # WTSConnectState

    def _session(self, kind, index):
        data, size = C.c_void_p(), C.c_ulong()
        if not self.wts or not self.wts.WTSQuerySessionInformationW(None, 0xFFFFFFFF, kind, C.byref(data), C.byref(size)):
            return None
        try:
            return C.cast(data, C.POINTER(C.c_int))[index]
        finally:
            self.wts.WTSFreeMemory(data)

    def _display_wanted(self):
        state = C.c_ulong()
        if not self.power or self.power(16, None, 0, C.byref(state), C.sizeof(state)):
            return None
        return bool(state.value & 2)

    def _stick_moved(self, now):
        """Pads without XInput (DualSense), wheels and flight sticks, through the older Windows joystick interface."""
        if not self.joystick:
            return False
        if scan := now >= self.next_scan:
            self.next_scan = now + 30
            # Asking all 16 places costs 10 ms, counting the input devices almost nothing.
            count = C.c_uint()
            self.user.GetRawInputDeviceList(None, C.byref(count), 2 * C.sizeof(C.c_void_p))
            changed = count.value != self.devices
            if scan := changed or not count.value or now >= self.full_scan:
                self.devices, self.full_scan = count.value, now + (30 if changed else 300)
        present, moved = [], False
        for index in range(16) if scan else self.present:
            self.stick.size, self.stick.flags = C.sizeof(self.stick), 0xFF
            if self.joystick(index, C.byref(self.stick)):
                self.sticks.pop(index, None)
                continue
            present.append(index)
            s = self.stick
            axes, buttons = (s.x, s.y, s.z, s.r, s.u, s.v), (s.buttons, s.pov)
            before = self.sticks.get(index)
            # Resting axes tremble. A move under 12% of the range is not a hand on the controller.
            if before is None or buttons != before[1] or any(abs(a - b) > 8000 for a, b in zip(axes, before[0])):
                moved = moved or before is not None
                self.sticks[index] = (axes, buttons)
        self.present = tuple(present)
        return moved

    def _locked(self):
        # The lock picture is on the ordinary desktop: only the password page behind it changes the input desktop.
        flags = self._session(25, 4)  # WTSSessionInfoEx, SessionFlags: 0 locked, 1 unlocked, -1 unknown
        if flags in (0, 1):
            return flags == 0
        handle = self.user.OpenInputDesktop(0, False, 1)  # DESKTOP_READOBJECTS
        if not handle:
            # Winlogon and UAC's secure desktop can deny access. Neither is trackable.
            if C.get_last_error() == 5:
                return True
            return None
        try:
            if self.user.GetUserObjectInformationW(handle, 2, self.name, C.sizeof(self.name), C.byref(self.needed)):
                return self.name.value.casefold() != "default"
        finally:
            self.user.CloseDesktop(handle)
        return None

    def _controller_idle(self, now):
        if self._stick_moved(now):
            self.last_controller = now
        # An empty place takes Windows 0.1 ms to answer, a pad almost nothing.
        if every := now >= self.next_pads:
            self.next_pads = now + 10
        for index in (range(4) if every else tuple(self.packets)) if self.xinput else ():
            if self.xinput(index, C.byref(self.pad)):
                self.packets.pop(index, None)
                continue
            # XInput's packet advances on stick noise too. Compare dead-zoned,
            # quantized state, and keep it only in memory to detect activity.
            g = self.pad.gamepad
            axes = tuple(0 if abs(v) < 9000 else v // 4096 for v in (g.lx, g.ly, g.rx, g.ry))
            state = (g.buttons, g.left_trigger > 30, g.right_trigger > 30, axes)
            previous = self.packets.get(index)
            if previous is not None and (state != previous or any(axes) or any(state[:3])):
                self.last_controller = now
            self.packets[index] = state
        if (self.packets or self.sticks) and self.last_controller is not None:
            return now - self.last_controller
        self.last_controller = None
        return None

    def sample(self):
        idle = _tick_idle(self.kernel.GetTickCount(), self.input.dwTime) if self.user.GetLastInputInfo(C.byref(self.input)) else None
        return idle, self._elsewhere() or self._locked(), self._controller_idle(time.monotonic()), self._display_wanted()

    def close(self):
        self.packets.clear()


class _Mac:
    def __init__(self):
        import Quartz

        self.quartz = Quartz

    def sample(self):
        q = self.quartz
        idle = q.CGEventSourceSecondsSinceLastEventType(q.kCGEventSourceStateCombinedSessionState, 0xFFFFFFFF)
        session = q.CGSessionCopyCurrentDictionary() or {}
        locked = session.get("CGSSessionScreenIsLocked")
        if session.get("kCGSSessionOnConsoleKey") is False:
            locked = True
        return idle if 0 <= idle < 10**8 else None, bool(locked) if locked is not None else None, None

    def close(self):
        pass


class _ScreenSaverInfo(C.Structure):
    _fields_ = [("window", C.c_ulong), ("state", C.c_int), ("kind", C.c_int),
                ("til_or_since", C.c_ulong), ("idle", C.c_ulong), ("event_mask", C.c_ulong)]


class _XIdle:
    def __init__(self):
        self.x, self.ss = C.CDLL("libX11.so.6"), C.CDLL("libXss.so.1")
        self.x.XOpenDisplay.argtypes = [C.c_char_p]
        self.x.XOpenDisplay.restype = C.c_void_p
        self.x.XDefaultRootWindow.argtypes = [C.c_void_p]
        self.x.XDefaultRootWindow.restype = C.c_ulong
        self.x.XCloseDisplay.argtypes = [C.c_void_p]
        self.ss.XScreenSaverQueryExtension.argtypes = [C.c_void_p, C.POINTER(C.c_int), C.POINTER(C.c_int)]
        self.ss.XScreenSaverQueryInfo.argtypes = [C.c_void_p, C.c_ulong, C.POINTER(_ScreenSaverInfo)]
        self.display = self.x.XOpenDisplay(None)
        if not self.display:
            raise OSError("No X11 display")
        event, error = C.c_int(), C.c_int()
        if not self.ss.XScreenSaverQueryExtension(self.display, C.byref(event), C.byref(error)):
            self.close()
            raise OSError("XScreenSaver extension unavailable")
        self.root = self.x.XDefaultRootWindow(self.display)

    def sample(self):
        info = _ScreenSaverInfo()
        if self.ss.XScreenSaverQueryInfo(self.display, self.root, C.byref(info)):
            return info.idle / 1000, None, None
        return None, None, None

    def close(self):
        if self.display:
            self.x.XCloseDisplay(self.display)
            self.display = None


class _IdleWire:
    """Subset of Wayland core + ext-idle-notify that never subscribes to input."""

    def __init__(self, threshold):
        self.threshold = threshold
        self.buffer = bytearray()
        self.seat = self.notifier = None
        self.ready = False
        self.since = None

    @staticmethod
    def u32(*values):
        return struct.pack(f"={len(values)}I", *values)

    @classmethod
    def string(cls, value):
        raw = value.encode("ascii") + b"\0"
        return cls.u32(len(raw)) + raw + b"\0" * (-len(raw) % 4)

    @classmethod
    def message(cls, obj, opcode, *args):
        return cls.u32(obj, ((8 + sum(map(len, args))) << 16) | opcode) + b"".join(args)

    @property
    def input_only(self):
        return bool(self.notifier and self.notifier[1] >= 2)

    def bind(self):
        if not self.seat or not self.notifier:
            raise OSError("Wayland compositor does not advertise an idle notifier")
        name, version = self.notifier
        notifier = self.message(2, 0, self.u32(name), self.string("ext_idle_notifier_v1"), self.u32(min(2, version), 5))
        seat = self.message(2, 0, self.u32(self.seat), self.string("wl_seat"), self.u32(1, 4))
        watch = self.message(5, 2 if self.input_only else 1, self.u32(6, int(self.threshold * 1000), 4))
        return seat + notifier + watch

    def feed(self, chunk, now):
        self.buffer += chunk
        if len(self.buffer) > 65536:
            raise OSError("Wayland idle response exceeded its buffer")
        while len(self.buffer) >= 8:
            obj, word = struct.unpack_from("=II", self.buffer)
            size, opcode = word >> 16, word & 65535
            if size < 8 or size % 4:
                raise OSError("Malformed Wayland message")
            if size > len(self.buffer):
                return
            body = self.buffer[8:size]
            del self.buffer[:size]
            if obj == 1 and opcode == 0:
                raise OSError("Wayland compositor rejected the idle connection")
            if obj == 2 and opcode == 0 and len(body) >= 16:
                name, length = struct.unpack_from("=II", body)
                pos = (length + 3) & ~3
                if 1 <= length <= 128 and 12 + pos == len(body):
                    interface = body[8:8 + length - 1]
                    version, = struct.unpack_from("=I", body, 8 + pos)
                    if interface == b"wl_seat" and self.seat is None:
                        self.seat = name
                    elif interface == b"ext_idle_notifier_v1" and self.notifier is None:
                        self.notifier = (name, version)
            elif obj == 2 and opcode == 1 and self.ready and len(body) == 4:
                name, = struct.unpack("=I", body)
                if name in (self.seat, self.notifier[0] if self.notifier else None):
                    raise OSError("Wayland idle seat was removed")
            elif obj == 3 and opcode == 0:
                self.ready = True
            elif obj == 6 and opcode == 0:
                self.since = now - self.threshold
            elif obj == 6 and opcode == 1:
                self.since = None

    def idle(self, now):
        return max(self.threshold, now - self.since) if self.since is not None else 0.0


class _WaylandIdle:
    def __init__(self, threshold):
        path = os.environ.get("WAYLAND_DISPLAY", "wayland-0")
        if not os.path.isabs(path):
            runtime = os.environ.get("XDG_RUNTIME_DIR")
            if not runtime:
                raise OSError("No Wayland runtime directory")
            path = os.path.join(runtime, path)
        self.wire = wire = _IdleWire(threshold)
        self.socket = channel = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            channel.settimeout(0.25)
            channel.connect(path)
            channel.sendall(wire.message(1, 1, wire.u32(2)) + wire.message(1, 0, wire.u32(3)))
            end = time.monotonic() + 0.25
            while not wire.ready and time.monotonic() < end:
                channel.settimeout(max(0.001, end - time.monotonic()))
                self._receive()
            if not wire.ready:
                raise OSError("Wayland registry did not respond")
            channel.settimeout(0.1)
            channel.sendall(wire.bind())
            channel.setblocking(False)
        except BaseException:
            channel.close()
            raise

    def _receive(self):
        data = self.socket.recv(16384)
        if not data:
            raise OSError("Wayland idle connection closed")
        self.wire.feed(data, time.monotonic())

    def sample(self):
        for _ in range(4):
            try:
                self._receive()
            except BlockingIOError:
                break
        return self.wire.idle(time.monotonic()), None, None

    def close(self):
        self.socket.close()

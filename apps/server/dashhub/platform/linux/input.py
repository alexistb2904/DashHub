import asyncio
import configparser
import ctypes
import ctypes.util
import fcntl
import json
import os
import re
import select
import struct
import subprocess
import threading
import time
from pathlib import Path

from ..xdg import clean_env, run, which

EV_SYN, EV_KEY, EV_REL, EV_ABS = 0, 1, 2, 3
REL_X, REL_Y, REL_WHEEL = 0, 1, 8
ABS_X, ABS_Y = 0, 1
BTN = {"left": 0x110, "right": 0x111, "middle": 0x112}
UI_SET_EVBIT, UI_SET_KEYBIT, UI_SET_RELBIT, UI_SET_ABSBIT = 0x40045564, 0x40045565, 0x40045566, 0x40045567
UI_DEV_SETUP, UI_ABS_SETUP, UI_DEV_CREATE = 0x405C5503, 0x401C5504, 0x5501
ABS_RANGE = 32767
EVENT = struct.Struct("llHHi")

KEY = {
    "ctrl": 29, "control": 29, "shift": 42, "alt": 56, "altgr": 100, "win": 125, "super": 125, "meta": 125, "cmd": 125,
    "enter": 28, "return": 28, "esc": 1, "escape": 1, "space": 57, "tab": 15, "backspace": 14, "delete": 111, "del": 111,
    "insert": 110, "home": 102, "end": 107, "pageup": 104, "pagedown": 109, "up": 103, "down": 108, "left": 105, "right": 106,
    "printscreen": 99, "print": 99, "pause": 119, "capslock": 58, "menu": 127,
    "volumeup": 115, "volumedown": 114, "volumemute": 113, "medianext": 163, "mediaprev": 165, "mediaplay": 164, "mediastop": 166,
}
FKEYS = [59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 87, 88] + list(range(183, 195))
NUMPAD = [82, 79, 80, 81, 75, 76, 77, 71, 72, 73]
DIGITS = {str(d): 2 + (d - 1) % 10 for d in range(1, 11)} | {"0": 11}
QWERTY = dict(zip("qwertyuiop", range(16, 26))) | dict(zip("asdfghjkl", range(30, 39))) | dict(zip("zxcvbnm", range(44, 51)))
SHIFT, ALTGR = 42, 100

_lock = threading.RLock()
_devices = {}
_layout = None


def _ioctl(fd, request, arg):
    fcntl.ioctl(fd, request, arg)


def _device(kind):
    if kind in _devices:
        return _devices[kind]
    try:
        fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
    except PermissionError:
        raise RuntimeError("/dev/uinput: permission denied (see docs/getting-started/linux.md)")
    if kind == "keyboard":
        _ioctl(fd, UI_SET_EVBIT, EV_KEY)
        for code in range(1, 256):
            _ioctl(fd, UI_SET_KEYBIT, code)
    elif kind == "mouse":
        _ioctl(fd, UI_SET_EVBIT, EV_KEY)
        _ioctl(fd, UI_SET_EVBIT, EV_REL)
        for code in BTN.values():
            _ioctl(fd, UI_SET_KEYBIT, code)
        for code in (REL_X, REL_Y, REL_WHEEL):
            _ioctl(fd, UI_SET_RELBIT, code)
    else:
        _ioctl(fd, UI_SET_EVBIT, EV_KEY)
        _ioctl(fd, UI_SET_EVBIT, EV_ABS)
        for code in BTN.values():
            _ioctl(fd, UI_SET_KEYBIT, code)
        for code in (ABS_X, ABS_Y):
            _ioctl(fd, UI_SET_ABSBIT, code)
            _ioctl(fd, UI_ABS_SETUP, struct.pack("HHiiiiii", code, 0, 0, 0, ABS_RANGE, 0, 0, 0))
    name = f"DashHub virtual {kind}".encode()
    _ioctl(fd, UI_DEV_SETUP, struct.pack("HHHH80sI", 0x06, 0x1D6B, 0x0104 + len(_devices), 1, name, 0))
    _ioctl(fd, UI_DEV_CREATE, 0)
    _devices[kind] = fd
    time.sleep(0.35)
    return fd


def _emit(fd, events):
    data = b"".join(EVENT.pack(0, 0, t, c, v) for t, c, v in events)
    os.write(fd, data + EVENT.pack(0, 0, EV_SYN, 0, 0))


class _Names(ctypes.Structure):
    _fields_ = [(k, ctypes.c_char_p) for k in ("rules", "model", "layout", "variant", "options")]


def _kde_names(index=0):
    kxkb = Path.home() / ".config" / "kxkbrc"
    parser = configparser.RawConfigParser(strict=False)
    try:
        parser.read(kxkb, encoding="utf-8")
        if parser.get("Layout", "Use", fallback="false") == "true" and parser.get("Layout", "LayoutList", fallback=""):
            layouts = parser.get("Layout", "LayoutList").split(",")
            variants = parser.get("Layout", "VariantList", fallback="").split(",")
            if 0 <= index < len(layouts):
                return layouts[index], variants[index] if index < len(variants) else ""
    except (configparser.Error, OSError):
        pass
    return None


def _layout_names():
    configured = _kde_names()
    if configured:
        return configured
    if os.environ.get("XKB_DEFAULT_LAYOUT"):
        return os.environ["XKB_DEFAULT_LAYOUT"].split(",")[0], (os.environ.get("XKB_DEFAULT_VARIANT") or "").split(",")[0]
    try:
        status = run(["localectl", "status"])
        layout = re.search(r"X11 Layout:\s*(\S+)", status)
        variant = re.search(r"X11 Variant:\s*(\S+)", status)
        if layout:
            return layout.group(1).split(",")[0], variant.group(1).split(",")[0] if variant else ""
    except Exception:
        pass
    return "us", ""


def _build_layout(names=None):
    table = {}
    path = ctypes.util.find_library("xkbcommon")
    if not path:
        return table
    xkb = ctypes.CDLL(path)
    xkb.xkb_context_new.restype = ctypes.c_void_p
    xkb.xkb_keymap_new_from_names.restype = ctypes.c_void_p
    xkb.xkb_keymap_new_from_names.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Names), ctypes.c_int]
    xkb.xkb_keymap_num_levels_for_key.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32]
    xkb.xkb_keymap_key_get_syms_by_level.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
                                                     ctypes.POINTER(ctypes.POINTER(ctypes.c_uint32))]
    xkb.xkb_keymap_key_get_mods_for_level.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32,
                                                      ctypes.POINTER(ctypes.c_uint32), ctypes.c_size_t]
    xkb.xkb_keymap_key_get_mods_for_level.restype = ctypes.c_size_t
    xkb.xkb_keymap_mod_get_index.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    xkb.xkb_keysym_to_utf32.argtypes = [ctypes.c_uint32]
    xkb.xkb_keymap_unref.argtypes = [ctypes.c_void_p]
    xkb.xkb_context_unref.argtypes = [ctypes.c_void_p]
    layout, variant = names or _layout_names()
    context = xkb.xkb_context_new(0)
    names = _Names(b"evdev", b"pc105", layout.encode(), variant.encode(), None)
    keymap = xkb.xkb_keymap_new_from_names(context, ctypes.byref(names), 0)
    if not keymap:
        xkb.xkb_context_unref(context)
        return table
    shift = 1 << xkb.xkb_keymap_mod_get_index(keymap, b"Shift")
    level3 = 1 << xkb.xkb_keymap_mod_get_index(keymap, b"Mod5")
    try:
        for code in range(9, 256):
            if code - 8 >= 0x60:
                continue
            for level in range(xkb.xkb_keymap_num_levels_for_key(keymap, code, 0)):
                syms = ctypes.POINTER(ctypes.c_uint32)()
                if xkb.xkb_keymap_key_get_syms_by_level(keymap, code, 0, level, ctypes.byref(syms)) != 1:
                    continue
                char = xkb.xkb_keysym_to_utf32(syms[0])
                if not char:
                    continue
                masks = (ctypes.c_uint32 * 8)()
                count = xkb.xkb_keymap_key_get_mods_for_level(keymap, code, 0, level, masks, 8)
                options = [m for m in masks[:count] if not m & ~(shift | level3)]
                if not options:
                    continue
                mask = min(options, key=lambda m: bin(m).count("1"))
                mods = ([SHIFT] if mask & shift else []) + ([ALTGR] if mask & level3 else [])
                current = table.get(chr(char))
                if current is None or len(mods) < len(current[1]):
                    table[chr(char)] = (code - 8, mods)
    finally:
        xkb.xkb_keymap_unref(keymap)
        xkb.xkb_context_unref(context)
    return table


def layout():
    global _layout
    if _layout is None:
        try:
            _layout = _build_layout()
        except Exception:
            _layout = {}
    return _layout


def keycode(key):
    key = key.strip().lower()
    if key in KEY:
        return KEY[key]
    if key in DIGITS:
        return DIGITS[key]
    if key.startswith("numpad") and key[6:].isdigit() and int(key[6:]) < 10:
        return NUMPAD[int(key[6:])]
    if key.startswith("f") and key[1:].isdigit() and 1 <= int(key[1:]) <= 24:
        return FKEYS[int(key[1:]) - 1]
    if len(key) == 1:
        found = layout().get(key) or layout().get(key.upper())
        if found:
            return found[0]
        if key in QWERTY:
            return QWERTY[key]
    raise ValueError(f"unknown key: {key}")


def hotkey(combo, hold=0, during=None):
    codes = [keycode(k) for k in combo.split("+") if k.strip()]
    with _lock:
        fd = _device("keyboard")
        try:
            for code in codes:
                _emit(fd, [(EV_KEY, code, 1)])
                time.sleep(0.01)
            if during:
                during()
            time.sleep(max(hold, 0.03))
        finally:
            for code in reversed(codes):
                _emit(fd, [(EV_KEY, code, 0)])
                time.sleep(0.01)


def _clipboard(text):
    commands = [["busctl", "--user", "call", "org.kde.klipper", "/klipper", "org.kde.klipper.klipper", "setClipboardContents", "s", text]]
    commands += [["wl-copy", "--", text], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]]
    for cmd in commands:
        if not which(cmd[0]):
            continue
        try:
            done = subprocess.run(cmd, input=None if text in cmd else text, text=True, errors="replace", env=clean_env(), capture_output=True, timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if done.returncode == 0:
            return True
    return False


def type_text(text):
    table = layout()
    text = text.replace("\r\n", "\n")
    keys = []
    for char in text:
        if char == "\n":
            keys.append((KEY["enter"], []))
        elif char == "\t":
            keys.append((KEY["tab"], []))
        elif char in table:
            keys.append(table[char])
        else:
            keys = None
            break
    if keys is None:
        if not _clipboard(text):
            raise RuntimeError("some characters are not on the keyboard layout")
        time.sleep(0.1)
        return hotkey("ctrl+v")
    with _lock:
        fd = _device("keyboard")
        for code, mods in keys:
            for mod in mods:
                _emit(fd, [(EV_KEY, mod, 1)])
            _emit(fd, [(EV_KEY, code, 1)])
            _emit(fd, [(EV_KEY, code, 0)])
            for mod in reversed(mods):
                _emit(fd, [(EV_KEY, mod, 0)])
            time.sleep(0.004)


def click(button="left", double=False):
    code = BTN[button]
    with _lock:
        fd = _device("mouse")
        for _ in range(2 if double else 1):
            _emit(fd, [(EV_KEY, code, 1)])
            _emit(fd, [(EV_KEY, code, 0)])
            time.sleep(0.03)


def scroll(notches):
    with _lock:
        _emit(_device("mouse"), [(EV_REL, REL_WHEEL, int(notches))])


def _screen():
    tool = which("kscreen-doctor")
    if tool:
        try:
            data = json.loads(run([tool, "-j"]))
            right = bottom = 0
            for output in data.get("outputs", []):
                if not output.get("enabled"):
                    continue
                mode = next((m for m in output.get("modes", []) if m.get("id") == output.get("currentModeId")), None)
                if not mode:
                    continue
                scale = float(output.get("scale") or 1)
                w, h = mode["size"]["width"], mode["size"]["height"]
                if output.get("rotation") in (2, 8):
                    w, h = h, w
                right = max(right, output["pos"]["x"] + w / scale)
                bottom = max(bottom, output["pos"]["y"] + h / scale)
            if right and bottom:
                return right, bottom
        except Exception:
            pass
    if which("xrandr"):
        try:
            m = re.search(r"current (\d+) x (\d+)", run(["xrandr", "--current"]))
            if m:
                return int(m.group(1)), int(m.group(2))
        except Exception:
            pass
    return 1920, 1080


def move(x, y, relative=False):
    with _lock:
        if relative:
            _emit(_device("mouse"), [(EV_REL, REL_X, int(x)), (EV_REL, REL_Y, int(y))])
            return
        width, height = _screen()
        ax = round(min(max(float(x) / max(width - 1, 1), 0), 1) * ABS_RANGE)
        ay = round(min(max(float(y) / max(height - 1, 1), 0), 1) * ABS_RANGE)
        _emit(_device("pointer"), [(EV_ABS, ABS_X, ax), (EV_ABS, ABS_Y, ay)])


def position():
    if os.environ.get("WAYLAND_DISPLAY") or not which("xdotool"):
        return None
    try:
        found = dict(line.split("=", 1) for line in run(["xdotool", "getmouselocation", "--shell"]).splitlines() if "=" in line)
        return int(found["X"]), int(found["Y"])
    except Exception:
        return None


EVIOCSMASK, EV_MSC = 0x40104593, 4
WATCH_BUTTONS = BTN | {"back": 0x113, "forward": 0x114} | {f"button{n}": 0x10F + n for n in range(6, 17)}
HELD = {29: "ctrl", 97: "ctrl", 42: "shift", 54: "shift", 56: "alt", 125: "win", 126: "win"}
DEVICES, RESCAN = "/dev/input", 5


_FIXED_NAMES = ({code: name for name, code in reversed(KEY.items())} | {code: digit for digit, code in DIGITS.items()}
                | {code: f"f{i + 1}" for i, code in enumerate(FKEYS)} | {code: f"numpad{i}" for i, code in enumerate(NUMPAD)}
                | {code: "mouse:" + name for name, code in WATCH_BUTTONS.items()})


def key_names(table=None):
    names = {code: char for char, code in QWERTY.items()}
    names |= {code: char.lower() for char, (code, mods) in (layout() if table is None else table).items()
              if not mods and not char.isspace()}
    return names | _FIXED_NAMES


class _XkbState(ctypes.Structure):
    _fields_ = [("group", ctypes.c_ubyte), ("locked_group", ctypes.c_ubyte),
                ("base_group", ctypes.c_ushort), ("latched_group", ctypes.c_ushort),
                *[(name, ctypes.c_ubyte) for name in ("mods", "base_mods", "latched_mods", "locked_mods", "compat_state",
                                                     "grab_mods", "compat_grab_mods", "lookup_mods", "compat_lookup_mods")],
                ("ptr_buttons", ctypes.c_ushort)]


class _X11Layout:
    """Ask the X server for its active keyboard group, not the login default."""

    def __init__(self):
        self.display = None
        self.xlib = ctypes.CDLL("libX11.so.6")
        self.xkb = ctypes.CDLL("libxkbcommon.so.0")
        for lib, name, args, result in (
            (self.xlib, "XOpenDisplay", [ctypes.c_char_p], ctypes.c_void_p),
            (self.xlib, "XCloseDisplay", [ctypes.c_void_p], ctypes.c_int),
            (self.xlib, "XkbGetState", [ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(_XkbState)], ctypes.c_int),
            (self.xlib, "XkbKeycodeToKeysym", [ctypes.c_void_p, ctypes.c_ubyte, ctypes.c_int, ctypes.c_int], ctypes.c_ulong),
            (self.xlib, "XkbSelectEvents", [ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint], ctypes.c_int),
            (self.xlib, "XPending", [ctypes.c_void_p], ctypes.c_int),
            (self.xkb, "xkb_keysym_to_utf32", [ctypes.c_uint32], ctypes.c_uint32),
        ):
            fn = getattr(lib, name)
            fn.argtypes, fn.restype = args, result
        self._open()

    def _open(self):
        self.display = self.xlib.XOpenDisplay(None)
        if self.display:
            # Only structural XKB notifications; reconnect so the local map is never stale.
            self.xlib.XkbSelectEvents(self.display, 0x100, 3, 3)

    def close(self):
        if self.display:
            self.xlib.XCloseDisplay(self.display)
            self.display = None

    def name(self, code):
        if self.display and self.xlib.XPending(self.display):
            self.close()
            self._open()
        if not self.display or not 0 <= code <= 247:
            return None
        state = _XkbState()
        if self.xlib.XkbGetState(self.display, 0x100, ctypes.byref(state)):
            return None
        symbol = self.xlib.XkbKeycodeToKeysym(self.display, code + 8, state.group, 0)
        if not symbol and state.group:
            symbol = self.xlib.XkbKeycodeToKeysym(self.display, code + 8, 0, 0)
        cp = self.xkb.xkb_keysym_to_utf32(symbol)
        char = chr(cp).lower() if 0 < cp <= 0x10FFFF else ""
        return char if len(char) == 1 and char.isprintable() and not char.isspace() else None


def _x11_layout():
    if not os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY") or os.environ.get("XDG_SESSION_TYPE") == "wayland":
        return None
    try:
        return _X11Layout()
    except (OSError, AttributeError):
        return None


class Watch:
    # Reads the event devices without grabbing them, so every key and click still reaches the desktop.
    # The kernel is asked to keep pointer movement to itself, so a moving mouse never wakes this thread.

    def __init__(self, emit, fail, mouse, exact=False):
        self.emit, self.fail, self.exact = emit, fail, exact
        self.quit, self.wake = os.pipe()
        self.kde_index = None
        self.layout_task = None
        desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower().split(":")
        if "kde" in desktop and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("XDG_SESSION_TYPE") == "wayland"):
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                pass
            else:
                self.layout_task = loop.create_task(self._kde_layout())
        threading.Thread(target=self._run, daemon=True, name="input-watch").start()

    async def _kde_layout(self):
        from . import dbus

        while True:
            try:
                result = await dbus.call("org.kde.keyboard", "/Layouts", "org.kde.KeyboardLayouts", "getLayout", timeout=1)
                self.kde_index = result[0]
            except Exception:
                self.kde_index = None
                await asyncio.sleep(4)
            await asyncio.sleep(0.75)

    def stop(self):
        if self.layout_task:
            self.layout_task.cancel()
        os.write(self.wake, b"x")

    def _open(self, open_devices):
        for node in Path(DEVICES).glob("event*"):
            if str(node) in open_devices:
                continue
            try:
                # DashHub's own virtual keyboard and mouse are left out, so its actions never trigger anything.
                own = Path(f"/sys/class/input/{node.name}/device/name").read_text().startswith("DashHub virtual")
            except OSError:
                own = False
            try:
                fd = None if own else os.open(node, os.O_RDONLY | os.O_NONBLOCK)
            except OSError:
                fd = None
            if fd is None:
                continue
            nothing = ctypes.create_string_buffer(8)
            for kind in (EV_REL, EV_ABS, EV_MSC):
                try:
                    fcntl.ioctl(fd, EVIOCSMASK, struct.pack("IIQ", kind, 8, ctypes.addressof(nothing)))
                except OSError:
                    pass
            open_devices[str(node)] = fd

    def _run(self):
        open_devices, held, down, told = {}, set(), {}, False
        # Before the layout, which is slow to read: from here on, the kernel keeps what is typed.
        self._open(open_devices)
        names = key_names()
        x11, selected, active_names = _x11_layout(), None, names
        while True:
            self._open(open_devices)
            if not open_devices and not told:
                told = True
                self.fail()
            ready = select.select([self.quit, *open_devices.values()], [], [], RESCAN)[0]
            if self.quit in ready:
                break
            for fd in ready:
                try:
                    data = os.read(fd, EVENT.size * 64)
                except OSError:
                    data = b""
                if not data:
                    os.close(fd)
                    open_devices.pop(next(path for path, other in open_devices.items() if other == fd))
                    continue
                for _, _, kind, code, value in EVENT.iter_unpack(data[:len(data) - len(data) % EVENT.size]):
                    if kind != EV_KEY:
                        continue
                    if code in HELD:
                        (held.add if value else held.discard)(code)
                        # Only a recording wants the modifiers themselves.
                        if self.exact and value != 2:
                            self.emit(frozenset(), HELD[code], bool(value))
                    elif not value:
                        if name := down.pop(code, None):
                            self.emit(frozenset(), name, False)
                    elif value == 1:
                        index = self.kde_index
                        if index != selected:
                            configured = _kde_names(index) if index is not None else None
                            active_names = names
                            if configured:
                                try:
                                    mapped = _build_layout(configured)
                                except Exception:
                                    mapped = {}
                                if mapped:
                                    active_names = key_names(mapped)
                            selected = index
                        name = _FIXED_NAMES.get(code)
                        if not name and x11:
                            name = x11.name(code)
                        name = name or active_names.get(code)
                        if name:
                            down[code] = name
                            self.emit(frozenset(HELD[c] for c in held), name)
        if x11:
            x11.close()
        for fd in (self.quit, self.wake, *open_devices.values()):
            os.close(fd)

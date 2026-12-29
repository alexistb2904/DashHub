import asyncio
import ctypes as C
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from functools import lru_cache

import psutil

HOSTS = {"applicationframehost.exe"}
SHELL = {"progman", "workerw", "shell_traywnd", "shell_secondarytraywnd", "windows.ui.core.corewindow"}
RETRY = 60
EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_MINIMIZESTART, EVENT_SYSTEM_MINIMIZEEND, WINEVENT_OUTOFCONTEXT = 0x0003, 0x0016, 0x0017, 0
DETAIL_WAKES = re.compile(r'^windowtitle>>|"change":\s*"title"')
WAKES = re.compile(r'^(activewindow|fullscreen)>>|"change":\s*"(focus|fullscreen_mode)"|^_NET_ACTIVE_WINDOW')
KWIN_NAME = "dashhub-focus"
KWIN_SCRIPT = """
var active = null;
function publish() {
  callDBus("com.dashhub.Focus", "/Focus", "com.dashhub.Focus", "Active",
    active ? String(active.pid) : "0", active ? String(active.resourceClass) : "",
    active ? Boolean(active.fullScreen) : false);
}
function send(w) {
  if (active && active.fullScreenChanged) active.fullScreenChanged.disconnect(publish);
  active = w;
  if (active && active.fullScreenChanged) active.fullScreenChanged.connect(publish);
  publish();
}
(workspace.windowActivated || workspace.clientActivated).connect(send);
send(workspace.activeWindow || workspace.activeClient);
"""

# After a failed read, nothing is asked again before `unknown_until`. `kwin` is the window the KWin script reported last,
# `kwin_bus` the D-Bus connection it reports to: a new connection loads the script again.
_state = {"unknown_until": 0, "kwin": None, "kwin_bus": None}


@dataclass(frozen=True)
class Window:
    app: str = ""
    fullscreen: bool | None = None
    pid: int = 0
    title: str = ""
    window_id: str = ""


@lru_cache(maxsize=2048)
def whole(name):
    """The name of a program without a letter cut in half: macOS shortens a long name by the byte."""
    return (name or "").encode("utf-8", "ignore").decode()


def app_name(name):
    return re.sub(r"\.(exe|app)$", "", re.split(r"[/\\]", whole(name).strip().lower())[-1])


def bundle_name(executable):
    bundle, marker, _ = (executable or "").rpartition(".app/Contents/MacOS/")
    return bundle.rsplit("/", 1)[-1] if marker else ""


def name_of(pid):
    try:
        if not pid or int(pid) <= 0:
            return ""
        process = psutil.Process(int(pid))
        if sys.platform == "darwin":
            try:
                bundle = bundle_name(process.exe())
                if bundle:
                    return bundle.lower()
            except (psutil.Error, OSError):
                pass
        return whole(process.name()).lower()
    except (psutil.Error, OSError, ValueError, TypeError):
        return ""


def _linux_name(pid):
    """What psutil calls this process. The system keeps the first 15 bytes of a name, and the command line has the rest."""
    fd = os.open(f"/proc/{pid}/comm", os.O_RDONLY)
    try:
        name = os.fsdecode(os.read(fd, 64).removesuffix(b"\n"))
    finally:
        os.close(fd)
    if len(name) < 15:
        return name
    try:
        with open(f"/proc/{pid}/cmdline", encoding=sys.getfilesystemencoding(), errors="surrogateescape") as f:
            line = f.read()
    except PermissionError:
        return name
    end = "\0" if line.endswith("\0") else " "
    first, *others = line.removesuffix(end).split(end)
    if end == "\0" and not others:
        # A program that rewrote its title: one text, with spaces.
        first = first.split(" ")[0]
    program = os.path.basename(first)
    return program if program.startswith(name) else name


def _linux_names():
    names = {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            names[int(pid)] = _linux_name(pid)
        except PermissionError:
            names[int(pid)] = ""
        except (FileNotFoundError, ProcessLookupError):
            pass
    return names


def programs():
    """The name of every program by process id, in lower case."""
    if sys.platform == "linux":
        return {pid: whole(name).lower() for pid, name in _linux_names().items()}
    if sys.platform != "win32":
        return {p.pid: whole(p.info["name"]).lower() for p in psutil.process_iter(["name"])}
    from .windows import load

    return {pid: name or name_of(pid) for pid, name in load.programs(psutil.pids())}


def running_names():
    if sys.platform != "darwin":
        return {app_name(name) for name in set(programs().values())} - {""}
    return {app_name(bundle_name(p.info.get("exe")) or p.info["name"]) for p in psutil.process_iter(["name", "exe"])} - {""}


class LaunchWatch:
    def __init__(self):
        self.watched = set()
        self.running = set()
        self.events = {}

    def update(self, watched, running):
        current = watched & running
        now = time.time_ns() // 1_000_000
        self.events = {app: now if app in current and app in self.watched and app not in self.running
                       else self.events.get(app, 0) for app in watched}
        self.watched, self.running = watched, current
        return self.events


def xprop_window(text):
    m = re.search(r"window id # (0x[0-9a-f]+)", text or "", re.I)
    return m.group(1) if m and int(m.group(1), 16) else ""


def xprop_pid(text):
    m = re.search(r"_NET_WM_PID\(CARDINAL\) = (\d+)", text or "")
    return int(m.group(1)) if m else 0


def _json_object(text):
    try:
        data = json.loads(text or "{}")
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def sway_window(text):
    todo = [_json_object(text)]
    while todo:
        node = todo.pop()
        if not isinstance(node, dict):
            continue
        if node.get("focused") and node.get("pid"):
            return node
        todo += (node.get("nodes") or []) + (node.get("floating_nodes") or [])
    return {}


def lsappinfo_pid(text):
    m = re.search(r'"pid"\s*=\s*(\d+)', text or "")
    return int(m.group(1)) if m else 0


def backend(env=None, platform=None):
    env, platform = os.environ if env is None else env, platform or sys.platform
    if platform == "win32":
        return "windows"
    if platform == "darwin":
        return "mac"
    if not platform.startswith("linux"):
        return None
    if env.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return "hyprland"
    if env.get("SWAYSOCK"):
        return "sway"
    desktop = env.get("XDG_CURRENT_DESKTOP", "").upper()
    if env.get("XDG_SESSION_TYPE") == "wayland" or (env.get("WAYLAND_DISPLAY") and env.get("XDG_SESSION_TYPE") != "x11"):
        return "kwin" if "KDE" in desktop else "gnome" if "GNOME" in desktop else None
    return "x11" if env.get("DISPLAY") else None


def _run(*args):
    try:
        out = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=2)
        return out.stdout if out.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def fills_monitor(window, monitor):
    return all(abs(a - b) <= 2 for a, b in zip(window, monitor))


def is_fullscreen(cls, caption, maximized, window, monitor):
    return cls.lower() not in SHELL and not (caption and maximized) and fills_monitor(window, monitor)


_named = [(None, 0, "")]
_full = [None, 0.0, False]
FULL_FOR = 2


def _fills_screen(window):
    """Asked up to ten times a second: a window that has not moved or changed style gives the same answer, checked again every FULL_FOR in case the screen did."""
    import win32api
    import win32con
    import win32gui

    shape, now = (window, win32gui.GetWindowRect(window), win32gui.GetWindowLong(window, win32con.GWL_STYLE)), time.monotonic()
    if shape != _full[0] or now - _full[1] >= FULL_FOR:
        bounds = win32api.GetMonitorInfo(win32api.MonitorFromWindow(window, win32con.MONITOR_DEFAULTTONEAREST))["Monitor"]
        maximized = win32gui.GetWindowPlacement(window)[1] == win32con.SW_SHOWMAXIMIZED
        _full[:] = shape, now, is_fullscreen(win32gui.GetClassName(window), shape[2] & win32con.WS_CAPTION, maximized, shape[1], bounds)
    return _full[2]


def _windows(fullscreen, details=False):
    import win32gui
    import win32process

    try:
        window = win32gui.GetForegroundWindow()
        if not window:
            return Window()
        pid = win32process.GetWindowThreadProcessId(window)[1]
        hit = _named[0]
        if hit[:2] == (window, pid):
            name = hit[2]
        else:
            name = name_of(pid)
        if name in HOSTS:
            others = []

            def each(child, _):
                owner = win32process.GetWindowThreadProcessId(child)[1]
                if owner != pid:
                    others.append(owner)
                return True

            try:
                win32gui.EnumChildWindows(window, each, None)
            except Exception:
                pass
            for owner in others:
                child_name = name_of(owner)
                if child_name:
                    name, pid = child_name, owner
                    break
        elif name:
            _named[0] = (window, pid, name)
        full = None
        if fullscreen and name:
            try:
                full = _fills_screen(window)
            except Exception:
                pass
        if not details:
            return Window(name, full)
        try:
            title = win32gui.GetWindowText(window)[:1024] if details is True else ""
        except Exception:
            title = ""
        return Window(name, full, pid, title, str(window))
    except Exception:
        return Window()


def _mac_native(fullscreen, details):
    from AppKit import NSWorkspace

    running = NSWorkspace.sharedWorkspace().frontmostApplication()
    if running is None:
        return Window()
    pid = running.processIdentifier()
    name = name_of(pid) or (running.localizedName() or "").lower()
    full, title, window_id = None, "", ""
    if name and (details or fullscreen):
        try:
            import ApplicationServices as ax

            app = ax.AXUIElementCreateApplication(pid)
            err, window = ax.AXUIElementCopyAttributeValue(app, "AXFocusedWindow", None)
            if not err and window is not None:
                if fullscreen:
                    err, value = ax.AXUIElementCopyAttributeValue(window, "AXFullScreen", None)
                    full = bool(value) if not err and value is not None else None
                if details is True:
                    err, value = ax.AXUIElementCopyAttributeValue(window, "AXTitle", None)
                    title = str(value or "")[:1024] if not err else ""
                if details:
                    # AX equality/hash identifies a window without reading its contents.
                    window_id = str(hash(window))
        except Exception:
            # Missing framework, consent or AX support must not hide the app itself.
            pass
    return Window(name, full, pid, title, window_id) if details else Window(name, full)


def _mac(fullscreen, details=False):
    if details:
        try:
            return _mac_native(fullscreen, details)
        except (AttributeError, ImportError, OSError, TypeError):
            pass
    front = _run("lsappinfo", "front").strip()
    if not front:
        return None
    pid = lsappinfo_pid(_run("lsappinfo", "info", "-only", "pid", front))
    name = name_of(pid)
    if not fullscreen or not name:
        return Window(name, pid=pid) if details else Window(name)
    state = _ax_fullscreen(pid)
    if state is None:
        full = _run("osascript", "-e", 'tell application "System Events"', "-e",
                    f'get value of attribute "AXFullScreen" of front window of (first application process whose unix id is {pid})',
                    "-e", "end tell").strip()
        state = {"true": True, "false": False}.get(full)
    return Window(name, state, pid) if details else Window(name, state)


def _ax_fullscreen(pid):
    # In process: osascript would start a process and a WindowServer client on every check.
    try:
        import ApplicationServices as ax

        if not pid or not ax.AXIsProcessTrusted():
            return None
        err, window = ax.AXUIElementCopyAttributeValue(ax.AXUIElementCreateApplication(int(pid)), "AXFocusedWindow", None)
        if err or window is None:
            return None
        err, value = ax.AXUIElementCopyAttributeValue(window, "AXFullScreen", None)
        return bool(value) if not err and value is not None else None
    except Exception:
        return None


def _x11(fullscreen, details=False):
    if shutil.which("xprop"):
        window = xprop_window(_run("xprop", "-root", "_NET_ACTIVE_WINDOW"))
        if not window:
            return Window()
        keys = ["_NET_WM_PID"] + (["_NET_WM_STATE"] if fullscreen else []) + (["_NET_WM_NAME"] if details is True else [])
        props = _run("xprop", "-id", window, *keys)
        pid = xprop_pid(props)
        name = name_of(pid)
        full = "_NET_WM_STATE_FULLSCREEN" in props if fullscreen and props else None
        title = re.search(r'^_NET_WM_NAME[^=]*=\s*"(.*)"', props, re.M) if details is True else None
        return Window(name, full, pid, title[1][:1024] if title else "", window) if details else Window(name, full)
    if shutil.which("xdotool"):
        pid = _pid(_run("xdotool", "getactivewindow", "getwindowpid").strip())
        return Window(name_of(pid), pid=pid) if details else Window(name_of(pid))
    return None


def _pid(value):
    try:
        return max(0, int(value or 0))
    except (ValueError, TypeError):
        return 0


def _with_details(name, full, details, pid, title, window):
    return Window(name, full, _pid(pid), str(title or "")[:1024] if details is True else "",
                  str(window or "")[:64]) if details else Window(name, full)


def _hyprland(_, details=False):
    if not shutil.which("hyprctl"):
        return None
    window = _json_object(_run("hyprctl", "activewindow", "-j"))
    full = window.get("fullscreen")
    return _with_details(name_of(window.get("pid")) or (window.get("class") or "").lower(),
                         full if isinstance(full, bool) else full in (2, 3) if full is not None else None,
                         details, window.get("pid"), window.get("title"), window.get("address"))


def _sway(_, details=False):
    if not shutil.which("swaymsg"):
        return None
    window = sway_window(_run("swaymsg", "-t", "get_tree"))
    return _with_details(name_of(window.get("pid")) or (window.get("app_id") or "").lower(),
                         window["fullscreen_mode"] in (1, 2) if "fullscreen_mode" in window else None,
                         details, window.get("pid"), window.get("name"), window.get("id"))


async def _gnome(details=False):
    from .linux import dbus

    reply = await dbus.call("org.gnome.Shell", "/org/gnome/shell/extensions/FocusedWindow",
                            "org.gnome.shell.extensions.FocusedWindow", "Get", timeout=2)
    window = _json_object(reply[0])
    return _with_details(name_of(window.get("pid")) or (window.get("wm_class") or "").lower(),
                         window.get("fullscreen") if isinstance(window.get("fullscreen"), bool) else None,
                         details, window.get("pid"), window.get("title"), window.get("id"))


async def _kwin():
    from dbus_fast.service import ServiceInterface, method

    from .linux import dbus
    from ..core.paths import DATA

    bus = await dbus.bus()
    if _state["kwin_bus"] is not bus:
        class Focus(ServiceInterface):
            def __init__(self):
                super().__init__("com.dashhub.Focus")

            @method()
            def Active(self, pid: "s", app: "s", fullscreen: "b"):  # noqa: F821, N802
                _state["kwin"] = Window(name_of(pid) or app.lower(), fullscreen, _pid(pid))
                if _state.get("wake"):
                    _state["wake"]()

        bus.export("/Focus", Focus())
        await bus.request_name("com.dashhub.Focus")
        script = DATA / "focus.kwin.js"
        script.write_text(KWIN_SCRIPT, "utf-8")
        scripting = ("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting")
        await dbus.call(*scripting, "unloadScript", "s", [KWIN_NAME])
        await dbus.call(*scripting, "loadScript", "ss", [str(script), KWIN_NAME])
        await dbus.call(*scripting, "start")
        _state["kwin_bus"], _state["kwin"] = bus, _state["kwin"] or Window()
    return _state["kwin"]


def poll_every(interval):
    # These spawn a process per check. On Linux, watch() still reports a new window in front at once.
    return max(interval, 1) if backend() in ("mac", "x11", "hyprland", "sway") else interval


def wakes(line, details=False):
    return bool(WAKES.search(line) or (details and DETAIL_WAKES.search(line)))


def _windows_watch(wake):
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    callback = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND, wintypes.LONG,
                                 wintypes.LONG, wintypes.DWORD, wintypes.DWORD)
    user32.SetWinEventHook.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.HMODULE, callback,
                                      wintypes.DWORD, wintypes.DWORD, wintypes.DWORD]
    user32.SetWinEventHook.restype = wintypes.HANDLE
    hook = callback(lambda *_: wake())
    for first, last in ((EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_FOREGROUND),
                        (EVENT_SYSTEM_MINIMIZESTART, EVENT_SYSTEM_MINIMIZEEND)):
        user32.SetWinEventHook(first, last, None, hook, 0, 0, WINEVENT_OUTOFCONTEXT)
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        pass


async def _lines(kind):
    if kind == "hyprland":
        sig, runtime = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE", ""), os.environ.get("XDG_RUNTIME_DIR", "")
        path = next((p for p in (f"{runtime}/hypr/{sig}/.socket2.sock", f"/tmp/hypr/{sig}/.socket2.sock") if os.path.exists(p)), None)
        if not path:
            return
        reader, writer = await asyncio.open_unix_connection(path)
        try:
            while line := await reader.readline():
                yield line.decode(errors="ignore")
        finally:
            writer.close()
        return
    # An empty workspace on sway takes the focus from every window, and only the workspace says so.
    args = {"x11": ("xprop", "-spy", "-root", "_NET_ACTIVE_WINDOW"), "sway": ("swaymsg", "-t", "subscribe", "-m", '["window", "workspace"]')}.get(kind)
    if not args or not shutil.which(args[0]):
        return
    from .xdg import die_with_parent

    proc = await asyncio.create_subprocess_exec(*args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                                preexec_fn=die_with_parent)
    try:
        while line := await proc.stdout.readline():
            yield line.decode(errors="ignore")
    finally:
        if proc.returncode is None:
            proc.kill()


def _no_details():
    return False


async def watch(wake, details=_no_details):
    kind = backend()
    _state["wake"] = wake
    if kind == "windows":
        threading.Thread(target=_windows_watch, args=(wake,), daemon=True, name="focus-watch").start()
        return
    if kind not in ("x11", "sway", "hyprland"):
        return
    while True:
        try:
            async for line in _lines(kind):
                if wakes(line, details()):
                    wake()
        except Exception:
            pass
        await asyncio.sleep(RETRY)


class _ScreenIterator(C.Structure):
    _fields_ = [("screen", C.POINTER(C.c_uint32)), ("remaining", C.c_int), ("index", C.c_int)]


@lru_cache(maxsize=1)
def _xcb():
    xcb, libc = C.CDLL("libxcb.so.1"), C.CDLL(None)
    uid, ptr, u8, u16 = C.c_uint32, C.c_void_p, C.c_uint8, C.c_uint16
    signatures = {
        "connect": (ptr, [C.c_char_p, C.POINTER(C.c_int)]),
        "connection_has_error": (C.c_int, [ptr]),
        "disconnect": (None, [ptr]),
        "get_setup": (ptr, [ptr]),
        "setup_roots_iterator": (_ScreenIterator, [ptr]),
        "screen_next": (None, [C.POINTER(_ScreenIterator)]),
        "intern_atom": (uid, [ptr, u8, u16, C.c_char_p]),
        "intern_atom_reply": (ptr, [ptr, uid, ptr]),
        "get_property": (uid, [ptr, u8, uid, uid, uid, uid, uid]),
        "get_property_reply": (ptr, [ptr, uid, ptr]),
        "get_property_value": (ptr, [ptr]),
        "get_property_value_length": (C.c_int, [ptr]),
    }
    for name, (result, args) in signatures.items():
        fn = getattr(xcb, f"xcb_{name}")
        fn.restype, fn.argtypes = result, args
    libc.free.restype, libc.free.argtypes = None, [ptr]
    return xcb, libc.free


def _xcb_window(fullscreen, details):
    # XCB replies report a vanished window as missing data, instead of Xlib's fatal
    # asynchronous BadWindow handler getting involved. Bound the text read at source.
    xcb, free = _xcb()
    index = C.c_int()
    conn = xcb.xcb_connect(None, C.byref(index))
    if not conn:
        return None
    try:
        if xcb.xcb_connection_has_error(conn):
            return None
        screen = xcb.xcb_setup_roots_iterator(xcb.xcb_get_setup(conn))
        for _ in range(index.value):
            if screen.remaining > 1:
                xcb.xcb_screen_next(C.byref(screen))
        if not screen.screen:
            return None
        root = screen.screen[0]
        names = [b"_NET_ACTIVE_WINDOW", b"_NET_WM_PID", b"WM_CLASS"]
        if fullscreen:
            names += [b"_NET_WM_STATE", b"_NET_WM_STATE_FULLSCREEN"]
        if details is True:
            names += [b"_NET_WM_NAME", b"WM_NAME"]
        atoms = {}
        for name, cookie in [(name, xcb.xcb_intern_atom(conn, 1, len(name), name)) for name in names]:
            reply = xcb.xcb_intern_atom_reply(conn, cookie, None)
            if reply:
                atoms[name] = C.c_uint32.from_address(reply + 8).value
                free(reply)

        def request(window, name):
            atom = atoms.get(name)
            return xcb.xcb_get_property(conn, 0, window, atom, 0, 0, 256) if atom else None

        def value(cookie):
            reply = xcb.xcb_get_property_reply(conn, cookie, None) if cookie is not None else None
            if reply:
                try:
                    length = xcb.xcb_get_property_value_length(reply)
                    return C.string_at(xcb.xcb_get_property_value(reply), length) if 0 < length <= 1024 else b""
                finally:
                    free(reply)
            return b""

        # No EWMH support is different from EWMH reporting no active window.
        if not atoms.get(b"_NET_ACTIVE_WINDOW"):
            return None

        def ids(raw):
            return [int.from_bytes(raw[i:i + 4], sys.byteorder) for i in range(0, len(raw) - 3, 4)]

        active = ids(value(request(root, b"_NET_ACTIVE_WINDOW")))
        if not active or not active[0]:
            return Window()
        window = active[0]
        keys = [b"_NET_WM_PID", b"WM_CLASS"] + ([b"_NET_WM_STATE"] if fullscreen else [])
        keys += [b"_NET_WM_NAME", b"WM_NAME"] if details is True else []
        info = {key: value(cookie) for key, cookie in [(key, request(window, key)) for key in keys]}
        pids = ids(info[b"_NET_WM_PID"])
        pid = pids[0] if pids else 0
        name = name_of(pid) or info[b"WM_CLASS"].rstrip(b"\0").split(b"\0")[-1].decode("utf-8", "replace").lower()
        full = atoms.get(b"_NET_WM_STATE_FULLSCREEN") in ids(info[b"_NET_WM_STATE"]) if fullscreen else None
        title = (info[b"_NET_WM_NAME"] or info[b"WM_NAME"]).decode("utf-8", "replace").rstrip("\0") if details is True else ""
        return _with_details(name, full, details, pid, title, window)
    finally:
        xcb.xcb_disconnect(conn)


def _native_x11(fullscreen, details):
    return _xcb_window(fullscreen, details) if os.environ.get("DISPLAY") else None


def _x11_preferred(fullscreen, details=False):
    try:
        native = _native_x11(fullscreen, details)
    except (OSError, AttributeError):
        native = None
    return native if native is not None else _x11(fullscreen, details)


async def foreground(fullscreen=False, details=False):
    if time.monotonic() < _state["unknown_until"]:
        return None
    kind = backend()
    try:
        if kind in ("gnome", "kwin"):
            window = await (_gnome(details) if kind == "gnome" else _kwin())
            if kind == "kwin" and not details and window is not None:
                window = Window(window.app, window.fullscreen)
        elif kind == "windows" and details is not True:
            # Only the title read sends a message to the window, and a hung window would block it: the rest runs in microseconds.
            window = _windows(fullscreen, details)
        elif kind:
            reader = {"windows": _windows, "mac": _mac, "x11": _x11_preferred, "hyprland": _hyprland, "sway": _sway}[kind]
            window = await asyncio.to_thread(reader, fullscreen, details)
        else:
            window = None
    except Exception:
        window = None
    if window is None:
        _state["unknown_until"] = time.monotonic() + RETRY
    return window

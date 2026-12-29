import asyncio
import ctypes
import functools
import os
import re
import threading
import time
from ctypes import wintypes

import psutil
import win32api
import win32con
import win32gui
import win32process
import winreg

from ..focus import HOSTS, SHELL
from ..pc.windowing import inside

ON_TOP = True
REFRESH = 30
# The shell tells when a window opens, closes or comes to the front, not when it moves. A look takes about a millisecond.
MOVES = 1
PER_MONITOR_V2 = -4
FRAME_BOUNDS, CLOAKED = 9, 14
ACCESS_DENIED = 5
SM_CXFRAME, SM_CXPADDEDBORDER = 32, 92
STILL = win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE | win32con.SWP_NOOWNERZORDER
IN_PLACE = win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE | win32con.SWP_NOOWNERZORDER
# HSHELL_ created, destroyed, activated, minimized or restored, redrawn (its title), replaced, moved to another monitor
SHELL_EVENTS = {1, 2, 4, 5, 6, 13, 16}

user32 = ctypes.WinDLL("user32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi")
user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
user32.IsHungAppWindow.argtypes = [wintypes.HWND]
user32.GetDpiForWindow.argtypes = [wintypes.HWND]
user32.GetSystemMetricsForDpi.argtypes = [ctypes.c_int, wintypes.UINT]
user32.RegisterShellHookWindow.argtypes = [wintypes.HWND]
dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]

_owners = {}


def physical(fn):
    """Runs `fn` in physical pixels: on a PC with mixed scaling every other unit lies about one monitor or another."""
    @functools.wraps(fn)
    def run(*args):
        before = user32.SetThreadDpiAwarenessContext(PER_MONITOR_V2)
        try:
            return fn(*args)
        finally:
            if before:
                user32.SetThreadDpiAwarenessContext(before)
    return run


def edid_name(edid):
    for at in range(54, min(len(edid), 126), 18):
        if edid[at:at + 4] == b"\0\0\0\xfc":
            return edid[at + 5:at + 18].split(b"\n")[0].decode("ascii", "replace").strip()
    return ""


@functools.lru_cache(maxsize=32)
def _monitor_name(path):
    parts = path.split("#")
    if len(parts) < 3:
        return ""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SYSTEM\CurrentControlSet\Enum\DISPLAY\{parts[1]}\{parts[2]}\Device Parameters") as key:
            return edid_name(winreg.QueryValueEx(key, "EDID")[0])
    except OSError:
        return ""


def _size(box):
    return box[0], box[1], box[2] - box[0], box[3] - box[1]


def _monitors():
    out = []
    for handle, _, _ in win32api.EnumDisplayMonitors():
        try:
            info = win32api.GetMonitorInfo(handle)
            path = win32api.EnumDisplayDevices(info["Device"], 0, 1).DeviceID
        except win32api.error:
            continue
        device = info["Device"].rsplit("\\", 1)[-1]
        out.append({"id": path or device, "name": _monitor_name(path) or device, "area": _size(info["Monitor"]),
                    "work": _size(info["Work"]), "primary": bool(info["Flags"] & 1)})
    if not out:
        raise RuntimeError("core.win_none")
    return sorted(out, key=lambda m: m["area"][:2])


def _cloaked(hwnd):
    value = wintypes.DWORD()
    dwmapi.DwmGetWindowAttribute(hwnd, CLOAKED, ctypes.byref(value), 4)
    return value.value


def _visible(hwnd):
    """What is seen of the window: since Windows 10 its real rectangle has invisible borders on three sides."""
    box = wintypes.RECT()
    if dwmapi.DwmGetWindowAttribute(hwnd, FRAME_BOUNDS, ctypes.byref(box), 16):
        return win32gui.GetWindowRect(hwnd)
    return box.left, box.top, box.right, box.bottom


def _borders(hwnd):
    real, seen = win32gui.GetWindowRect(hwnd), _visible(hwnd)
    return seen[0] - real[0], seen[1] - real[1], real[2] - seen[2], real[3] - seen[3]


def _handles():
    out, under, desktop = [], set(), []

    def visit(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd):
            return True
        # "Show desktop" (Win+D) raises the desktop over the windows and does not minimize them.
        if win32gui.GetClassName(hwnd) in ("Progman", "WorkerW") and win32gui.FindWindowEx(hwnd, 0, "SHELLDLL_DefView", None):
            desktop.append(hwnd)
            return True
        extended = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
        if not extended & win32con.WS_EX_APPWINDOW and (extended & (win32con.WS_EX_TOOLWINDOW | win32con.WS_EX_NOACTIVATE)
                                                       or win32gui.GetWindow(hwnd, win32con.GW_OWNER)):
            return True
        if win32gui.GetWindowText(hwnd) and win32gui.GetClassName(hwnd).lower() not in SHELL and not _cloaked(hwnd):
            out.append(hwnd)
            if desktop:
                under.add(hwnd)
        return True

    win32gui.EnumWindows(visit, None)
    return out, under


@functools.lru_cache(maxsize=256)
def _described(exe):
    try:
        language, page = win32api.GetFileVersionInfo(exe, r"\VarFileInfo\Translation")[0]
        found = win32api.GetFileVersionInfo(exe, rf"\StringFileInfo\{language:04x}{page:04x}\FileDescription")
    except (win32api.error, IndexError, TypeError):
        found = ""
    return (found or "").strip() or os.path.basename(exe).removesuffix(".exe")


def _hosted(hwnd, pid):
    """The app inside the frame Windows draws around a Store app."""
    inner = []

    def visit(child, _):
        owner = win32process.GetWindowThreadProcessId(child)[1]
        if owner != pid:
            inner.append(owner)
        return True

    try:
        win32gui.EnumChildWindows(hwnd, visit, None)
    except win32gui.error:
        pass
    return inner[0] if inner else pid


def _owner(hwnd):
    pid = win32process.GetWindowThreadProcessId(hwnd)[1]
    if (hwnd, pid) not in _owners:
        try:
            exe = psutil.Process(pid).exe()
            store = os.path.basename(exe).lower() in HOSTS
            inner = _hosted(hwnd, pid) if store else pid
            if inner != pid:
                exe = psutil.Process(inner).exe()
        except (psutil.Error, OSError):
            return "", "", ""
        found = os.path.basename(exe).lower(), exe, _described(exe)
        if store and inner == pid:
            return found  # the app is not in its frame yet: look again next time
        _owners[hwnd, pid] = found
    return _owners[hwnd, pid]


def _normal(hwnd, box, monitors):
    """Where a minimized or maximized window goes back to. Windows counts it from the work area of its monitor, borders included."""
    x, y, wide, high = _size(box)
    home = max(monitors, key=lambda m: (max(0, min(x + wide, m["area"][0] + m["area"][2]) - max(x, m["area"][0])), m["primary"]))
    x, y = x + home["work"][0] - home["area"][0], y + home["work"][1] - home["area"][1]
    if win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE) & win32con.WS_THICKFRAME:
        dpi = user32.GetDpiForWindow(hwnd) or 96
        edge = user32.GetSystemMetricsForDpi(SM_CXFRAME, dpi) + user32.GetSystemMetricsForDpi(SM_CXPADDEDBORDER, dpi) - 1
        x, wide, high = x + edge, wide - 2 * edge, high - edge
    return x, y, wide, high


def _state(hwnd):
    return "min" if win32gui.IsIconic(hwnd) else "max" if user32.IsZoomed(hwnd) else "normal"


@physical
def _snapshot():
    monitors, front, out = _monitors(), win32gui.GetForegroundWindow(), []
    # A dialog in front stands for the window it belongs to.
    fronts = {front, win32gui.GetAncestor(front, win32con.GA_ROOTOWNER)} if front else set()
    handles, under = _handles()
    for hwnd in handles:
        try:
            app, exe, name = _owner(hwnd)
            if not app:
                continue
            title, state = win32gui.GetWindowText(hwnd), _state(hwnd)
            seen = _size(_visible(hwnd))
            rect = seen if state == "normal" else _normal(hwnd, win32gui.GetWindowPlacement(hwnd)[4], monitors)
            out.append({"id": str(hwnd), "app": app, "exe": exe, "name": name, "title": title, "cls": win32gui.GetClassName(hwnd),
                        "state": state, "top": bool(win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE) & win32con.WS_EX_TOPMOST),
                        "active": hwnd in fronts, "under": hwnd in under, "rect": rect, "on": rect if state == "min" else seen})
        except win32gui.error:
            continue
    for key in [k for k in _owners if k[0] not in handles]:
        _owners.pop(key, None)
    return monitors, out


def _move(hwnd, rect, work):
    fixed = not win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE) & win32con.WS_THICKFRAME
    for _ in range(3):
        left, top, right, bottom = _borders(hwnd)
        if fixed:
            wide, high = _size(_visible(hwnd))[2:]
            rect = *inside((rect[0] + (rect[2] - wide) // 2, rect[1] + (rect[3] - high) // 2, wide, high), work)[:2], wide, high
        win32gui.SetWindowPos(hwnd, 0, rect[0] - left, rect[1] - top, rect[2] + left + right, rect[3] + top + bottom,
                              STILL | (win32con.SWP_NOSIZE if fixed else 0))
        seen = _size(_visible(hwnd))
        if all(abs(a - b) <= 1 for a, b in zip(seen, rect)):
            return
        # Another monitor has other borders and scaling, so the first try is measured again. A window with a minimum size
        # stays larger than asked: it keeps to its side without leaving the work area.
        if seen[2] > rect[2] + 1 or seen[3] > rect[3] + 1:
            wide, high = max(rect[2], seen[2]), max(rect[3], seen[3])
            rect = *inside((*rect[:2], wide, high), work)[:2], wide, high


def _said_no(error):
    return "core.win_admin" if error.winerror == ACCESS_DENIED else "core.win_refused"


def _obstacle(hwnd):
    if not win32gui.IsWindow(hwnd):
        return "core.win_gone"
    if user32.IsHungAppWindow(hwnd):
        return "core.win_hung"
    try:
        # Changes nothing, but a window that runs as administrator refuses it: ShowWindow would fail without a word.
        win32gui.SetWindowPos(hwnd, 0, 0, 0, 0, 0, IN_PLACE | win32con.SWP_NOZORDER)
    except win32gui.error as e:
        return _said_no(e)
    return None


def _apply_one(job):
    hwnd, state = int(job["id"]), job["state"]
    if obstacle := _obstacle(hwnd):
        return obstacle
    try:
        if state == "min":
            if job["rect"]:
                _place_hidden(hwnd, job["rect"], job["work"])
            win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
            return None
        if job["rect"]:
            if _state(hwnd) != "normal":
                win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)
            if _state(hwnd) != "normal":
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            _move(hwnd, job["rect"], job["work"])
        elif state == "normal" and _state(hwnd) != "normal":
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        if state == "max":
            win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
    except win32gui.error as e:
        return _said_no(e)
    return None


def _place_hidden(hwnd, rect, work):
    if _state(hwnd) != "normal":
        win32gui.ShowWindow(hwnd, win32con.SW_SHOWNOACTIVATE)
    _move(hwnd, rect, work)


@physical
def _apply(jobs):
    return [_apply_one(job) for job in jobs]


def _in_front(hwnd):
    for _ in range(10):
        front = win32gui.GetForegroundWindow()
        if front and hwnd in (front, win32gui.GetAncestor(front, win32con.GA_ROOTOWNER)) and not win32gui.IsIconic(hwnd):
            return True
        time.sleep(0.01)
    return False


def bring_forward(hwnd):
    if not win32gui.IsWindow(hwnd):
        raise RuntimeError("core.win_gone")
    if win32gui.IsIconic(hwnd):
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    for _ in range(2):
        # Windows only lets the program that got the last input change the window in front: a move of zero pixels counts.
        win32api.mouse_event(win32con.MOUSEEVENTF_MOVE, 0, 0, 0, 0)
        try:
            win32gui.SetForegroundWindow(hwnd)
        except win32gui.error:
            pass
        if _in_front(hwnd):
            return
    user32.SwitchToThisWindow(wintypes.HWND(hwnd), True)
    if not _in_front(hwnd):
        raise RuntimeError(_obstacle(hwnd) or "core.win_refused")


def _keep_on_top(hwnd, on):
    try:
        win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST if on else win32con.HWND_NOTOPMOST, 0, 0, 0, 0, IN_PLACE)
    except win32gui.error as e:
        raise RuntimeError("core.win_admin" if e.winerror == ACCESS_DENIED else "core.win_gone") from None


def _store_apps():
    import pythoncom
    from win32com.client import Dispatch

    pythoncom.CoInitialize()
    return [(item.Name, item.Path) for item in Dispatch("Shell.Application").NameSpace("shell:AppsFolder").Items()]


def _store_app(exe, name, apps):
    package = re.search(r"\\WindowsApps\\([^\\_]+)_[^\\]*_([a-z0-9]+)\\", exe, re.I)
    mine = [a for a in apps() if a[1].lower().startswith(f"{package[1]}_{package[2]}!".lower())] if package else []
    return f"shell:AppsFolder\\{next((a for a in mine if a[0] == name), mine[0])[1]}" if mine else ""


def start_paths(items):
    """What opens each app of a layout today. The folder of a Store app, and of one that updates itself, changes with its version."""
    from .builtin import installed_apps

    installed, store, out = installed_apps(), functools.lru_cache(_store_apps), {}
    for app, item in items.items():
        exe = item["exe"]
        same = [a for a in installed if a["process"].lower() == app]
        # Such an app has its shortcut on a starter kept above its versions.
        above = [a for a in installed if (a in same or a["process"].lower() == "update.exe")
                 and os.path.dirname(os.path.dirname(exe)).lower() == os.path.dirname(a["exe"]).lower()]
        found = above or ([] if os.path.isfile(exe) else same)
        out[app] = _store_app(exe, item["name"], store) or (found[0]["path"] if found else exe)
    return out


async def snapshot():
    return await asyncio.to_thread(_snapshot)


async def apply(jobs):
    return await asyncio.to_thread(_apply, jobs)


async def focus(window):
    await asyncio.to_thread(bring_forward, int(window))


async def keep_on_top(window, on):
    await asyncio.to_thread(_keep_on_top, int(window), on)


def watch(wake):
    """Calls `wake` when a window opens, closes, comes to the front, is minimized or changes title: the messages the taskbar gets."""
    ready, hidden = threading.Event(), []

    def pump():
        shell = win32gui.RegisterWindowMessage("SHELLHOOK")

        def received(hwnd, message, wparam, lparam):
            if message == shell and wparam & 0x7FFF in SHELL_EVENTS:
                try:
                    wake()
                except RuntimeError:
                    pass  # the server is stopping
                return 0
            if message == win32con.WM_DESTROY:
                win32gui.PostQuitMessage(0)
                return 0
            return win32gui.DefWindowProc(hwnd, message, wparam, lparam)

        kind = win32gui.WNDCLASS()
        kind.lpszClassName, kind.lpfnWndProc, kind.hInstance = f"DashHubWindows{threading.get_ident()}", received, win32api.GetModuleHandle(None)
        try:
            win32gui.RegisterClass(kind)
            hidden.append(win32gui.CreateWindow(kind.lpszClassName, "", 0, 0, 0, 0, 0, 0, 0, kind.hInstance, None))
            user32.RegisterShellHookWindow(hidden[0])
        finally:
            ready.set()
        win32gui.PumpMessages()
        win32gui.UnregisterClass(kind.lpszClassName, kind.hInstance)

    def close():
        ready.wait(5)
        if hidden:
            win32gui.PostMessage(hidden[0], win32con.WM_CLOSE, 0, 0)

    threading.Thread(target=pump, daemon=True, name="windows-watch").start()
    return close

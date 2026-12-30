import ctypes
import getpass
import json
import subprocess
import time
import winreg
from ctypes import wintypes
from pathlib import Path

import win32con
import win32gui

from dashhub.platform.windows.windowing import _monitors, physical

SPAN, CLONE = 1, 2
WINDOW = "DashHub"
CLIENT_AND_DWM = 3
# Far enough on the right that no monitor shows it: Wallpaper Engine ignores a negative place.
AWAY = 20000
LIT = 20
LOAD, SETTLE = 6, 0.8
BUSY = {2, 3, 4}

user32, gdi32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
for name, back, takes in (("GetDC", wintypes.HDC, [wintypes.HWND]), ("ReleaseDC", ctypes.c_int, [wintypes.HWND, wintypes.HDC]),
                          ("PrintWindow", wintypes.BOOL, [wintypes.HWND, wintypes.HDC, wintypes.UINT])):
    getattr(user32, name).restype, getattr(user32, name).argtypes = back, takes
for name, back, takes in (("CreateCompatibleDC", wintypes.HDC, [wintypes.HDC]), ("SelectObject", wintypes.HGDIOBJ, [wintypes.HDC, wintypes.HGDIOBJ]),
                          ("CreateCompatibleBitmap", wintypes.HBITMAP, [wintypes.HDC, ctypes.c_int, ctypes.c_int]),
                          ("GetDIBits", ctypes.c_int, [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]),
                          ("DeleteObject", wintypes.BOOL, [wintypes.HGDIOBJ]), ("DeleteDC", wintypes.BOOL, [wintypes.HDC])):
    getattr(gdi32, name).restype, getattr(gdi32, name).argtypes = back, takes


def installed():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\WallpaperEngine") as key:
            exe = Path(winreg.QueryValueEx(key, "installPath")[0])
    except OSError:
        return None
    return exe if exe.is_file() else None


def _shot(hwnd):
    from PIL import Image

    _, _, w, h = win32gui.GetClientRect(hwnd)
    screen = user32.GetDC(hwnd)
    memory, bitmap = gdi32.CreateCompatibleDC(screen), gdi32.CreateCompatibleBitmap(screen, w, h)
    try:
        gdi32.SelectObject(memory, bitmap)
        user32.PrintWindow(hwnd, memory, CLIENT_AND_DWM)
        header, pixels = (ctypes.c_uint32 * 10)(40, w, -h & 0xFFFFFFFF, 1 | 32 << 16), ctypes.create_string_buffer(w * h * 4)
        gdi32.GetDIBits(memory, bitmap, 0, h, pixels, header, 0)
    finally:
        gdi32.DeleteDC(memory)
        gdi32.DeleteObject(bitmap)
        user32.ReleaseDC(hwnd, screen)
    return Image.frombuffer("RGB", (w, h), pixels, "raw", "BGRX", 0, 1)


class Engine:
    interval = 3
    official, restarts = True, False

    def __init__(self):
        self.exe = installed()
        self.stamp, self.saved = None, {}

    def problem(self):
        self.exe = self.exe or installed()
        return None if self.exe else "missing"

    def running(self):
        return bool(win32gui.FindWindow("WPETrayWindow", None))

    def _config(self):
        file = self.exe.with_name("config.json")
        stamp = file.stat().st_mtime_ns
        if stamp != self.stamp:
            # Caught while Wallpaper Engine writes it, the file cannot be read: the next look finds it whole.
            users = json.loads(file.read_text("utf-8"))
            own = {name: user for name, user in users.items() if isinstance(user, dict) and "wallpaperconfig" in user.get("general", {})}
            self.saved, self.stamp = own.get(getpass.getuser()) or next(iter(own.values()), {}), stamp
        return self.saved

    def token(self):
        """Changes when the wallpapers may have changed, and costs next to nothing to read."""
        return self.running() and self.exe.with_name("config.json").stat().st_mtime_ns

    def roots(self):
        steamapps = self.exe.parents[2]
        return [steamapps / "workshop/content/431960", self.exe.parent / "projects/myprojects", self.exe.parent / "projects/defaultprojects"]

    async def screens(self):
        """The wallpaper of each monitor: its folder, the settings its owner gave it, and the name Wallpaper Engine has for the place."""
        if not self.running():
            return []
        saved = self._config()
        general = saved.get("general", {})
        config = general.get("wallpaperconfig") or {}
        layout, chosen = config.get("layout"), config.get("selectedwallpapers") or {}
        places = general.get("user", {}).get("monitormap") or {}
        monitors, out = physical(_monitors)(), []
        for monitor in monitors:
            place = "Monitor0" if layout in (SPAN, CLONE) else f"Monitor{(places.get(monitor['id'].replace(chr(92), '/')) or {}).get('location', 0)}"
            file = (chosen.get(place) or {}).get("file")
            x, y, w, h = monitor["area"]
            if layout == SPAN:
                w = max(m["area"][0] + m["area"][2] for m in monitors) - min(m["area"][0] for m in monitors)
                h = max(m["area"][1] + m["area"][3] for m in monitors) - min(m["area"][1] for m in monitors)
            out.append({"id": monitor["id"], "name": monitor["name"], "primary": monitor["primary"], "place": place, "folder": Path(file).parent if file else None,
                        "size": (w, h), "span": layout == SPAN, "props": ((saved.get("wproperties") or {}).get(file) or {}).get(place) or {}})
        return out

    def playlists(self):
        return [p["name"] for p in self._config().get("general", {}).get("playlists") or [] if p.get("name")]

    def profiles(self):
        try:
            saved = self._config()
        except (OSError, ValueError):
            # Wallpaper Engine writes the file again right after each profile, so a quick second press may catch it half written.
            saved = self.saved
        return [p["name"] for p in saved.get("general", {}).get("profiles") or [] if p.get("name")]

    def _tell(self, order, *args, raw=""):
        if not self.running():
            raise RuntimeError("closed")
        # `raw` is left as it is: Wallpaper Engine reads RAW~()~END from the line as typed, where escaped quotes would break it.
        subprocess.run(subprocess.list2cmdline([str(self.exe), "-control", order, *args]) + raw, timeout=10, stdin=subprocess.DEVNULL, check=False)

    def show(self, picks):
        for place, folder in {screen["place"]: folder for screen, folder in picks}.items():
            self._tell("openWallpaper", "-file", str(folder / "project.json"), "-location", place)

    def playlist(self, name, screens):
        for place in {s["place"] for s in screens}:
            self._tell("openPlaylist", "-playlist", name, "-location", place)

    def profile(self, name):
        self._tell("openProfile", "-profile", name)

    def next(self, screens):
        for place in {s["place"] for s in screens}:
            self._tell("nextWallpaper", "-location", place)

    def pause(self, on):
        self._tell("pause" if on else "play")

    def mute(self, on):
        self._tell("mute" if on else "unmute")

    def busy(self):
        """A game or a film fills the screen: drawing a picture can wait."""
        state = ctypes.c_int()
        ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
        return state.value in BUSY

    @physical
    def draw(self, screen, size):
        """One picture of a wallpaper as this PC shows it, from a window of Wallpaper Engine open for a second outside of the monitors.
        The wallpaper on the desktop itself can only be read with the icons over it."""
        self._tell("openWallpaper", "-file", str(screen["folder"] / "project.json"), "-playInWindow", WINDOW,
                   "-width", str(size[0]), "-height", str(size[1]), "-x", str(AWAY), "-y", "0")
        try:
            until, hwnd = time.monotonic() + LOAD, 0
            while time.monotonic() < until:
                time.sleep(0.1)
                hwnd = win32gui.FindWindow("WPEOverlappedWallpaper", WINDOW)
                if hwnd and self._lit(hwnd):
                    break
            else:
                return None
            win32gui.SetWindowPos(hwnd, win32con.HWND_BOTTOM, 0, 0, 0, 0, win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_NOACTIVATE)
            props = json.dumps({**screen["props"], "volume": 0}, separators=(",", ":"))
            if ")~END" not in props:
                self._tell("applyProperties", "-location", WINDOW, raw=f" -properties RAW~({props})~END")
            time.sleep(SETTLE)
            return _shot(hwnd)
        except win32gui.error:
            return None
        finally:
            self._tell("closeWallpaper", "-location", WINDOW)

    @staticmethod
    def _lit(hwnd):
        return max(high for _, high in _shot(hwnd).getextrema()) > LIT

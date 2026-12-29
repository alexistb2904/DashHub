import asyncio
import ctypes
import sys
from ctypes import HRESULT, POINTER, c_int, c_uint, c_wchar_p
from ctypes import wintypes
from pathlib import Path

# comtypes ties the thread that loads it to a message loop, which asyncio does not run: the covers of the player then never arrive.
if not hasattr(sys, "coinit_flags"):
    sys.coinit_flags = 0  # COINIT_MULTITHREADED

from comtypes import COMMETHOD, GUID, IUnknown, CoInitialize, CoUninitialize
from comtypes.client import CreateObject

from .windowing import _monitors, physical

# IDesktopWallpaper, in the order of DESKTOP_WALLPAPER_POSITION.
POSITIONS = ("center", "tile", "stretch", "fit", "fill", "span")
NEAREST = 2
# The desktop app can tell here that a full screen app is open.
FULL_SCREEN = True
SPI_GETDESKWALLPAPER = 0x73


class IDesktopWallpaper(IUnknown):
    _iid_ = GUID("{B92B56A9-8B55-4E14-9A89-0199BBB6F93B}")
    _methods_ = [
        COMMETHOD([], HRESULT, "SetWallpaper", (["in"], c_wchar_p), (["in"], c_wchar_p)),
        COMMETHOD([], HRESULT, "GetWallpaper", (["in"], c_wchar_p), (["out"], POINTER(c_wchar_p))),
        COMMETHOD([], HRESULT, "GetMonitorDevicePathAt", (["in"], c_uint), (["out"], POINTER(c_wchar_p))),
        COMMETHOD([], HRESULT, "GetMonitorDevicePathCount", (["out"], POINTER(c_uint))),
        COMMETHOD([], HRESULT, "GetMonitorRECT", (["in"], c_wchar_p), (["out"], POINTER(wintypes.RECT))),
        COMMETHOD([], HRESULT, "SetBackgroundColor", (["in"], wintypes.COLORREF)),
        COMMETHOD([], HRESULT, "GetBackgroundColor", (["out"], POINTER(wintypes.COLORREF))),
        COMMETHOD([], HRESULT, "SetPosition", (["in"], c_int)),
        COMMETHOD([], HRESULT, "GetPosition", (["out"], POINTER(c_int))),
    ]


def _scale(area):
    x, y, w, h = area
    monitor = ctypes.windll.user32.MonitorFromPoint(wintypes.POINT(x + w // 2, y + h // 2), NEAREST)
    dpi, _ = c_uint(96), c_uint(96)
    ctypes.windll.shcore.GetDpiForMonitor(ctypes.c_void_p(monitor), 0, ctypes.byref(dpi), ctypes.byref(_))
    return dpi.value / 96


def _file(path):
    return Path(path) if path and Path(path).is_file() else None


def _wallpapers(ids):
    CoInitialize()
    try:
        shell = CreateObject(GUID("{C2CF3110-460E-4FC1-B9D0-8A1C0C9CC4BD}"), interface=IDesktopWallpaper)
        color, position = shell.GetBackgroundColor(), shell.GetPosition()
        look = {"color": f"#{color & 255:02x}{color >> 8 & 255:02x}{color >> 16 & 255:02x}",
                "position": POSITIONS[position] if 0 <= position < len(POSITIONS) else "fill"}
        buffer = ctypes.create_unicode_buffer(1024)
        ctypes.windll.user32.SystemParametersInfoW(SPI_GETDESKWALLPAPER, 1024, buffer, 0)
        out = {}
        for id in ids:
            try:
                own = shell.GetWallpaper(id)
            except OSError:
                own = None
            out[id] = {**look, "path": _file(own) or _file(buffer.value)}
        return out
    finally:
        CoUninitialize()


@physical
def _read():
    found = _monitors()
    try:
        pictures = _wallpapers([m["id"] for m in found])
    except OSError as e:
        print(f"Desktop: the wallpaper could not be read: {e!r}", flush=True)
        pictures = {}
    return [{**m, "scale": _scale(m["area"]), "wallpaper": pictures.get(m["id"]) or {"path": None, "position": "fill", "color": None}} for m in found]


async def monitors():
    return await asyncio.to_thread(_read)


def problem():
    return None

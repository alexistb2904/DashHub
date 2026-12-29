import asyncio
import os
import re
import subprocess
import sys
from pathlib import Path

# AppleAccentColor to Apple's system colors. No value means the default, blue.
MAC_ACCENTS = {-1: "#8e8e93", 0: "#ff3b30", 1: "#ff9500", 2: "#ffcc00", 3: "#28cd41", 4: "#007aff", 5: "#af52de", 6: "#ff2d55"}
PORTAL = ["gdbus", "call", "--session", "--dest", "org.freedesktop.portal.Desktop", "--object-path", "/org/freedesktop/portal/desktop",
          "--method"]
# ReadOne came with portal 1.15. Older ones only have Read, which wraps the value once more.
_methods = ["ReadOne", "Read"]


def hex_color(r, g, b):
    return f"#{r:02x}{g:02x}{b:02x}"


def _run(*args):
    try:
        out = subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=3)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout if out.returncode == 0 else None


def _windows():
    import winreg

    def read(path, name):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                return winreg.QueryValueEx(key, name)[0]
        except OSError:
            return None

    out = {"os": "Windows"}
    abgr = read(r"Software\Microsoft\Windows\DWM", "AccentColor")
    if isinstance(abgr, int):
        out["accent"] = hex_color(abgr & 0xFF, abgr >> 8 & 0xFF, abgr >> 16 & 0xFF)
    light = read(r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "AppsUseLightTheme")
    if light is not None:
        out["light"] = bool(light)
    return out


def mac_accent(value):
    try:
        return MAC_ACCENTS.get(int(value.strip()), MAC_ACCENTS[4])
    except (AttributeError, ValueError):
        return MAC_ACCENTS[4]


def _mac():
    style = _run("defaults", "read", "-g", "AppleInterfaceStyle")
    return {"os": "macOS", "accent": mac_accent(_run("defaults", "read", "-g", "AppleAccentColor")), "light": (style or "").strip() != "Dark"}


def _accent(numbers):
    if len(numbers) != 3 or not all(0 <= n <= 1 for n in numbers):
        return None
    return hex_color(*(round(n * 255) for n in numbers))


def portal_accent(out):
    return _accent([float(n) for n in re.findall(r"-?\d+(?:\.\d+)?(?:e-?\d+)?", out or "")])


def portal_scheme(out):
    """1 prefers dark, 2 prefers light, 0 has no preference."""
    m = re.search(r"uint32 (\d)", out or "")
    return {"1": False, "2": True}.get(m.group(1)) if m else None


def _portal(key):
    for method in ("ReadOne", "Read"):
        out = _run(*PORTAL, f"org.freedesktop.portal.Settings.{method}", "org.freedesktop.appearance", key)
        if out is not None:
            return out
    return None


async def _setting(key):
    from .linux import dbus

    for method in list(_methods):
        try:
            value, = await dbus.call("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop", "org.freedesktop.portal.Settings",
                                     method, "ss", ["org.freedesktop.appearance", key])
        except Exception:
            continue
        _methods[:] = [method]
        return value
    return None


async def from_portal():
    """The accent and the light of the desktop portal, or None when read() has to ask with gdbus: a program for each question."""
    if sys.platform != "linux" or not os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        return None
    from .linux import dbus

    accent = light = None
    try:
        # Connecting has no time limit of its own.
        async with asyncio.timeout(3):
            try:
                await dbus.bus()
            except Exception:
                return None
            numbers = await _setting("accent-color")
            if isinstance(numbers, (list, tuple)) and all(isinstance(n, (int, float)) for n in numbers):
                accent = _accent(numbers)
            scheme = await _setting("color-scheme")
            light = {1: False, 2: True}.get(scheme) if isinstance(scheme, int) else None
    except TimeoutError:
        pass
    return accent, light


def kde_accent(text):
    import configparser

    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read_string(text)
        r, g, b = (int(n) for n in parser.get("General", "AccentColor").split(",")[:3])
    except (configparser.Error, ValueError):
        return None
    return hex_color(r, g, b)


def _linux(portal):
    out = {"os": "Linux"}
    accent, light = portal or (portal_accent(_portal("accent-color")), portal_scheme(_portal("color-scheme")))
    if accent is None:
        try:
            accent = kde_accent((Path.home() / ".config" / "kdeglobals").read_text("utf-8"))
        except OSError:
            pass
    if accent:
        out["accent"] = accent
    if light is not None:
        out["light"] = light
    return out


def read(portal=None):
    if sys.platform == "win32":
        return _windows()
    if sys.platform == "darwin":
        return _mac()
    return _linux(portal)

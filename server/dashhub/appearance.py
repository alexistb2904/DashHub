import configparser
import re
import subprocess
import sys
from pathlib import Path

# AppleAccentColor to Apple's system colors. No value means the default, blue.
MAC_ACCENTS = {-1: "#8e8e93", 0: "#ff3b30", 1: "#ff9500", 2: "#ffcc00", 3: "#28cd41", 4: "#007aff", 5: "#af52de", 6: "#ff2d55"}
PORTAL = ["gdbus", "call", "--session", "--dest", "org.freedesktop.portal.Desktop", "--object-path", "/org/freedesktop/portal/desktop",
          "--method"]


def hex_color(r, g, b):
    return f"#{r:02x}{g:02x}{b:02x}"


def _run(*args):
    try:
        out = subprocess.run(args, capture_output=True, text=True, timeout=3)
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


def portal_accent(out):
    """The accent from a gdbus reply such as `(<(0.2, 0.5, 0.9)>,)`. Values outside 0..1 mean the desktop has none."""
    numbers = [float(n) for n in re.findall(r"-?\d+(?:\.\d+)?(?:e-?\d+)?", out or "")]
    if len(numbers) != 3 or not all(0 <= n <= 1 for n in numbers):
        return None
    return hex_color(*(round(n * 255) for n in numbers))


def portal_scheme(out):
    """1 prefers dark, 2 prefers light, 0 has no preference."""
    m = re.search(r"uint32 (\d)", out or "")
    return {"1": False, "2": True}.get(m.group(1)) if m else None


def _portal(key):
    # ReadOne came with portal 1.15. Older ones only have Read, which wraps the value once more.
    for method in ("org.freedesktop.portal.Settings.ReadOne", "org.freedesktop.portal.Settings.Read"):
        out = _run(*PORTAL, method, "org.freedesktop.appearance", key)
        if out is not None:
            return out
    return None


def kde_accent(text):
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read_string(text)
        r, g, b = (int(n) for n in parser.get("General", "AccentColor").split(",")[:3])
    except (configparser.Error, ValueError):
        return None
    return hex_color(r, g, b)


def _linux():
    out = {"os": "Linux"}
    accent = portal_accent(_portal("accent-color"))
    if accent is None:
        try:
            accent = kde_accent((Path.home() / ".config" / "kdeglobals").read_text("utf-8"))
        except OSError:
            pass
    if accent:
        out["accent"] = accent
    light = portal_scheme(_portal("color-scheme"))
    if light is not None:
        out["light"] = light
    return out


def read():
    """The PC's accent color and light or dark choice, each only when the system has one."""
    if sys.platform == "win32":
        return _windows()
    if sys.platform == "darwin":
        return _mac()
    return _linux()

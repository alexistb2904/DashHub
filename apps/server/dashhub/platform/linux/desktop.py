import asyncio
import ctypes.util
import os
import re
from pathlib import Path
from urllib.parse import unquote, urlparse

from .. import xdg
from . import windowing

SUPPORTED = ("x11", "kwin", "sway", "hyprland")
LIBRARY = "gtk-layer-shell"
FOLDERS = ("/usr/lib", "/usr/lib64", "/usr/lib/x86_64-linux-gnu", "/usr/lib/aarch64-linux-gnu", "/usr/local/lib")
# Tiling window managers leave a gap around windows, and sway does not count their title bar.
GAP = 40
EVERY = 5
GNOME_LOOK = {"wallpaper": "tile", "centered": "center", "scaled": "fit", "stretched": "stretch", "zoom": "fill", "spanned": "span"}
KDE_LOOK = {"0": "stretch", "1": "fit", "2": "fill", "3": "tile", "6": "center"}
SWAY_LOOK = {"stretch": "stretch", "fill": "fill", "fit": "fit", "center": "center", "tile": "tile"}
PLAIN = {"path": None, "position": "fill", "color": None}


def problem():
    if windowing.KIND == "gnome":
        return "gnome"
    if windowing.KIND not in SUPPORTED:
        return "unsupported"
    if windowing.KIND != "x11" and not (ctypes.util.find_library(LIBRARY) or any(Path(f, f"lib{LIBRARY}.so.0").exists() for f in FOLDERS)):
        return "layer_shell"
    return None


def _file(text):
    path = Path(unquote(urlparse(text).path) if text.startswith("file:") else text).expanduser() if text else None
    # A KDE wallpaper is a folder with one picture for each size.
    if path and path.is_dir():
        path = max((path / "contents/images").glob("*.*"), key=lambda p: p.stat().st_size, default=None)
    return path if path and path.is_file() else None


def gsettings_look(text):
    """`gsettings list-recursively org.gnome.desktop.background`"""
    found = dict(line.split(" ", 2)[1:] for line in text.splitlines() if line.count(" ") > 1)
    value = {key: raw.strip().strip("'") for key, raw in found.items()}
    color = value.get("primary-color", "")
    return {"uri": value.get("picture-uri", ""), "dark": value.get("picture-uri-dark", ""), "position": GNOME_LOOK.get(value.get("picture-options"), "fill"),
            "color": color if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else None}


def kde_looks(text):
    """The wallpaper of each screen, by its number, from Plasma's own settings."""
    screens, looks, section = {}, {}, ""
    for line in text.splitlines():
        if line.startswith("["):
            section = line.strip()
        elif "=" in line:
            key, _, value = line.partition("=")
            if (at := re.fullmatch(r"\[Containments\]\[(\d+)\]", section)) and key == "lastScreen":
                screens[at[1]] = value.strip()
            elif (at := re.fullmatch(r"\[Containments\]\[(\d+)\]\[Wallpaper\]\[org\.kde\.image\]\[General\]", section)) and key in ("Image", "FillMode"):
                looks.setdefault(at[1], {})[key] = value.strip()
    return {int(screens[id]): look for id, look in looks.items() if screens.get(id, "").isdigit() and look.get("Image")}


def swaybg_looks(args):
    """The wallpaper of each output, `*` being all of them, from the way swaybg was started."""
    out, now = {}, "*"
    for flag, value in zip(args, args[1:]):
        if flag in ("-o", "--output"):
            now = value
        elif flag in ("-i", "--image"):
            out.setdefault(now, {})["path"] = value
        elif flag in ("-m", "--mode"):
            out.setdefault(now, {})["position"] = SWAY_LOOK.get(value, "fill")
        elif flag in ("-c", "--color") and re.fullmatch(r"#?[0-9a-fA-F]{6}", value):
            out.setdefault(now, {})["color"] = f"#{value.lstrip('#')}"
    return out


def _swaybg():
    out = {}
    for process in Path("/proc").glob("[0-9]*"):
        try:
            if (process / "comm").read_text().strip() == "swaybg":
                out |= swaybg_looks((process / "cmdline").read_text(errors="replace").split("\0"))
        except OSError:
            continue
    return out


def _wallpapers(found):
    if windowing.KIND == "kwin":
        config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "plasma-org.kde.plasma.desktop-appletsrc"
        looks = kde_looks(config.read_text(errors="replace")) if config.is_file() else {}
        return {m["id"]: {**PLAIN, "path": _file(look["Image"]), "position": KDE_LOOK.get(look.get("FillMode", "2"), "fill")}
                for n, m in enumerate(found) if (look := looks.get(n))}
    if windowing.KIND in ("sway", "hyprland"):
        looks = _swaybg()
        return {m["id"]: {**PLAIN, **look, "path": _file(look.get("path"))} for m in found if (look := looks.get(m["id"]) or looks.get("*"))}
    if not xdg.which("gsettings"):
        return {}
    schema = "org.cinnamon.desktop.background" if "CINNAMON" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper() else "org.gnome.desktop.background"
    look = gsettings_look(xdg.run(["gsettings", "list-recursively", schema], timeout=3))
    dark = "dark" in xdg.run(["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"], timeout=3)
    path = _file(look["dark"] if dark and look["dark"] else look["uri"])
    return {m["id"]: {"path": path, "position": look["position"], "color": look["color"]} for m in found}


async def monitors():
    found = (await windowing.snapshot())[0]
    looks = await asyncio.to_thread(_wallpapers, found)
    # shortcut: GDK_SCALE is the only scale read on X11, ask GTK for its own when someone sets it elsewhere.
    scale = max(1, int(os.environ.get("GDK_SCALE") or 1)) if windowing.KIND == "x11" else 1
    return [{**m, "scale": scale, "wallpaper": looks.get(m["id"]) or PLAIN} for m in found]


def seen(area, windows):
    """What of a monitor no window hides, without the thin strips a tiling window manager leaves."""
    left = [area]
    for x, y, w, h in windows:
        parts = []
        for a, b, c, d in left:
            top, bottom, near, far = max(b, y), min(b + d, y + h), max(a, x), min(a + c, x + w)
            if top >= bottom or near >= far:
                parts.append((a, b, c, d))
                continue
            parts += [(a, b, c, top - b), (a, bottom, c, b + d - bottom), (a, top, near - a, bottom - top), (far, top, a + c - far, bottom - top)]
        left = [part for part in parts if part[2] > GAP and part[3] > GAP]
    return left


def watch(told):
    """Tells which monitors windows cover each time that changes. No Linux desktop tells it to the window that is covered."""
    wake = asyncio.Event()

    async def look():
        before, failed = None, False
        while True:
            try:
                found, windows = await windowing.snapshot()
                shown = [w["rect"] for w in windows if w["state"] != "min"]
                now = {m["id"] for m in found if not seen(m["work"], shown)}
                if now != before:
                    told(now)
                    before = now
                failed = False
            except (OSError, RuntimeError, ValueError, KeyError) as e:
                if not failed:
                    print(f"Desktop: the windows could not be read: {e!r}", flush=True)
                    told(set())
                before, failed = None, True
            wake.clear()
            try:
                await asyncio.wait_for(wake.wait(), EVERY)
                await asyncio.sleep(0.3)
            except TimeoutError:
                pass

    task, stop = asyncio.create_task(look()), windowing.watch(wake.set)

    def end():
        task.cancel()
        if stop:
            stop()
    return end

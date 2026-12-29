import asyncio
import hashlib
import subprocess
import tempfile
from pathlib import Path

from .windowing import _monitors

# NSImageScaling: to the whole screen out of shape, at its own size, or in shape.
STRETCH, NONE = 1, 2
READABLE = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".gif", ".webp"}


def _readable(path):
    """Most of the wallpapers of macOS are HEIC, which only macOS reads."""
    if not path.is_file() or path.suffix.lower() in READABLE:
        return path if path.is_file() else None
    key = hashlib.sha1(f"{path}|{path.stat().st_mtime_ns}".encode()).hexdigest()[:16]
    out = Path(tempfile.gettempdir()) / f"dashhub-wallpaper-{key}.jpg"
    if not out.exists():
        subprocess.run(["/usr/bin/sips", "-s", "format", "jpeg", "-Z", "2560", str(path), "--out", str(out)], stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=20)
    return out if out.exists() else None


def _color(color):
    from AppKit import NSColorSpace

    rgb = color and color.colorUsingColorSpace_(NSColorSpace.sRGBColorSpace())
    return "#{:02x}{:02x}{:02x}".format(*(round(part * 255) for part in (rgb.redComponent(), rgb.greenComponent(), rgb.blueComponent()))) if rgb else None


def _wallpaper(screen):
    from AppKit import NSWorkspace, NSWorkspaceDesktopImageAllowClippingKey, NSWorkspaceDesktopImageFillColorKey, NSWorkspaceDesktopImageScalingKey

    shared = NSWorkspace.sharedWorkspace()
    url, look = shared.desktopImageURLForScreen_(screen), shared.desktopImageOptionsForScreen_(screen) or {}
    scaling = look.get(NSWorkspaceDesktopImageScalingKey, 3)
    position = "stretch" if scaling == STRETCH else "center" if scaling == NONE else "fill" if look.get(NSWorkspaceDesktopImageAllowClippingKey, True) else "fit"
    return {"path": _readable(Path(url.path())) if url and url.path() else None, "position": position, "color": _color(look.get(NSWorkspaceDesktopImageFillColorKey))}


def _read():
    import objc
    from AppKit import NSScreen

    with objc.autorelease_pool():
        found, screens = _monitors(), {round(s.frame().origin.x): s for s in reversed(NSScreen.screens())}
        out = []
        for m in found:
            try:
                wallpaper = _wallpaper(screens[m["area"][0]])
            except Exception as e:
                print(f"Desktop: the wallpaper could not be read: {e!r}", flush=True)
                wallpaper = {"path": None, "position": "fill", "color": None}
            # macOS already counts in points, which are the pixels of a page.
            out.append({**m, "scale": 1, "wallpaper": wallpaper})
        return out


async def monitors():
    return await asyncio.to_thread(_read)


def problem():
    return None

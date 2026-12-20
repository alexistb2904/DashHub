"""The fonts installed on this computer, by family, so a theme can use one. A screen has none of them: the file of the
chosen one is copied to the photo store, and the screens load it from there."""

import io
import os
import struct
import sys
import threading
from pathlib import Path

from . import photos

EXTENSIONS = {".ttf", ".otf"}
_lock = threading.Lock()
_cache = {"key": None, "fonts": {}}


def folders():
    home = Path.home()
    if sys.platform == "win32":
        return [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts", Path(os.environ.get("LOCALAPPDATA", home)) / "Microsoft" / "Windows" / "Fonts"]
    if sys.platform == "darwin":
        return [Path("/System/Library/Fonts"), Path("/Library/Fonts"), home / "Library" / "Fonts"]
    return [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), home / ".local" / "share" / "fonts", home / ".fonts"]


def _text(raw, platform):
    try:
        return raw.decode("utf-16-be" if platform in (0, 3) else "mac_roman").strip()
    except UnicodeDecodeError:
        return ""


def names(source):
    """(family, style) from the name table of a font file or its bytes, the typographic family first. None for what is not a font."""
    with open(source, "rb") if isinstance(source, Path) else io.BytesIO(source) as f:
        head = f.read(12)
        if len(head) < 12 or head[:4] not in (b"\x00\x01\x00\x00", b"OTTO", b"true"):
            return None
        count = struct.unpack(">H", head[4:6])[0]
        tables = f.read(16 * count)
        for i in range(count):
            tag, _, offset, length = struct.unpack(">4sIII", tables[16 * i:16 * i + 16])
            if tag == b"name":
                f.seek(offset)
                data = f.read(min(length, 1 << 18))
                break
        else:
            return None
    if len(data) < 6:
        return None
    count, start = struct.unpack(">HH", data[2:6])
    found = {}
    for i in range(count):
        at = 6 + 12 * i
        if at + 12 > len(data):
            break
        platform, _, language, name_id, length, offset = struct.unpack(">HHHHHH", data[at:at + 12])
        if name_id not in (1, 2, 16, 17) or platform not in (0, 1, 3):
            continue
        text = _text(data[start + offset:start + offset + length], platform)
        rank = (platform == 3 and language == 0x409, platform == 3)
        if text and (name_id not in found or rank > found[name_id][0]):
            found[name_id] = (rank, text)
    family = (found.get(16) or found.get(1) or (None, ""))[1]
    style = (found.get(17) or found.get(2) or (None, ""))[1]
    return (family, style) if family else None


def _files():
    for folder in folders():
        if folder.is_dir():
            for root, _, files in os.walk(folder):
                for name in files:
                    if Path(name).suffix.lower() in EXTENSIONS:
                        yield Path(root) / name


def installed():
    """{family: file}, the regular style when there is one. Read again only when a font folder changed."""
    key = tuple(f.stat().st_mtime_ns if f.is_dir() else 0 for f in folders())
    with _lock:
        if _cache["key"] == key:
            return _cache["fonts"]
        fonts = {}
        for path in _files():
            try:
                found = names(path)
            except (OSError, struct.error):
                continue
            if not found:
                continue
            family, style = found
            if family not in fonts or style.lower() in ("regular", "book", "normal", "roman"):
                fonts[family] = path
        _cache.update(key=key, fonts=fonts)
        return fonts


def find(family):
    """The installed family of that name, case ignored, or None."""
    fonts = installed()
    wanted = family.strip().casefold() if isinstance(family, str) else ""
    return next((name for name in fonts if name.casefold() == wanted), None)


def store(family):
    """Copies the family's file to the photo store and returns its stored name. LookupError when it is not installed."""
    name = find(family)
    if not name:
        raise LookupError(family)
    return photos.store(installed()[name].read_bytes())

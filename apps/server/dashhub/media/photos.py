"""Photos for backgrounds and the gallery, and the font files of themes: files named by their content's hash, so the deck only
holds short names and the same file on the server and on a linked PC is the same file. Only bitmap formats, never SVG."""

import contextlib
import hashlib
import io
import math
import os
import re
import threading
import time
from pathlib import Path

from ..dashboard import tiles
from ..core.paths import DATA, read_json, write_json

FOLDER = DATA / "photos"
MAX_BYTES = 5_000_000
MAX_FILES = 2000
NAME = re.compile(r"[0-9a-f]{24}\.(?:webp|jpg|png|gif|woff2|woff|ttf|otf)")
IMAGE = re.compile(r"[0-9a-f]{24}\.(?:webp|jpg|png|gif)")
TYPES = {"webp": "image/webp", "jpg": "image/jpeg", "png": "image/png", "gif": "image/gif",
         "woff2": "font/woff2", "woff": "font/woff", "ttf": "font/ttf", "otf": "font/otf"}
# A photo no page uses is deleted once it has been unused this long in a row: an undo, a restored backup or a page
# put back within that time finds it again. Not a .json file, or its names would count as used.
GRACE_SECONDS = 7 * 86400
UNUSED = DATA / "photos-unused.list"
PRUNE_EVERY = 3600
_pruned = 0.0


class TooLarge(ValueError):
    pass


class Full(ValueError):
    pass


def kind(data):
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return {b"wOF2": "woff2", b"wOFF": "woff", b"\x00\x01\x00\x00": "ttf", b"true": "ttf", b"OTTO": "otf"}.get(data[:4])


def name_of(data):
    """ValueError for what is not a photo, TooLarge past MAX_BYTES."""
    if len(data) > MAX_BYTES:
        raise TooLarge
    ext = kind(data)
    if ext is None:
        raise ValueError
    return f"{hashlib.sha256(data).hexdigest()[:24]}.{ext}"


def store(data):
    name = name_of(data)
    path = FOLDER / name
    if path.exists():
        os.utime(path)
    else:
        FOLDER.mkdir(parents=True, exist_ok=True)
        if _count() >= MAX_FILES:
            prune(force=True)
            if _count() >= MAX_FILES:
                raise Full
        part = path.with_suffix(".part")
        part.write_bytes(data)
        os.replace(part, path)
    return name


def _count():
    return sum(1 for _ in FOLDER.iterdir())


def find(name):
    path = FOLDER / name if isinstance(name, str) and NAME.fullmatch(name) else None
    return path if path and path.is_file() else None


def named(text):
    return set(NAME.findall(text))


def used():
    """Every deck this machine keeps (its own, the backup, the server's copy on a linked PC, profiles) lives in these files.
    OSError when one can't be read, so nothing is deleted on a partial view."""
    out = set()
    for path in (*DATA.glob("*.json"), *(DATA / "link").glob("*.json")):
        out |= named(path.read_text("utf-8", "replace"))
    return out


def prune(force=False):
    global _pruned
    now = time.time()
    if not force and now - _pruned < PRUNE_EVERY:
        return
    _pruned = now
    try:
        keep = used()
    except OSError:
        return
    since = read_json(UNUSED, {})
    since = {k: v for k, v in since.items() if isinstance(v, (int, float))} if isinstance(since, dict) else {}
    unused = {}
    for path in FOLDER.glob("*"):
        if not NAME.fullmatch(path.name) or path.name in keep:
            continue
        unused[path.name] = since.get(path.name, now)
        if now - unused[path.name] > GRACE_SECONDS:
            with contextlib.suppress(OSError):
                path.unlink()
                del unused[path.name]
    if unused != since:
        with contextlib.suppress(OSError):
            write_json(UNUSED, unused)
    try:
        shrunk = sorted(((p.stat().st_mtime, p) for p in CACHE.iterdir()), reverse=True)
    except OSError:
        shrunk = []
    for at, (mtime, path) in enumerate(shrunk):
        if at >= MAX_CACHE or now - mtime > CACHE_SECONDS:
            with contextlib.suppress(OSError):
                path.unlink()


# A gallery can show a folder of this machine, subfolders included. Its photos get names of 32 hex digits, made from
# the file's place, size and time, so a changed file gets a new name. A file past MAX_BYTES is sent shrunk.
FOLDER_NAME = re.compile(r"[0-9a-f]{32}\.(?:webp|jpg|png|gif)")
EXTS = {".jpg": "jpg", ".jpeg": "jpg", ".png": "png", ".gif": "gif", ".webp": "webp"}
CACHE = DATA / "photo-cache"
MAX_FOLDER, MAX_VISITS, MAX_CACHE = 3000, 50_000, 4000
SCAN_SECONDS, CACHE_SECONDS = 60, 30 * 86400
EDGES = (3840, 2560, 1920, 1280)
# Past this a PNG, GIF or WebP takes hundreds of MB to decode. A JPEG is decoded at a fraction of its size.
MAX_PIXELS = 50_000_000
_scans, _failed = {}, set()
_scanning, _shrinking = threading.Lock(), threading.Lock()


def folders(cfg):
    out = set()
    for w in tiles.every(cfg):
        folder = w.get("folder") if w.get("type") == "gallery" and w.get("source") == "folder" else None
        if isinstance(folder, str) and folder.strip():
            out.add(folder.strip())
    return out


def scan(folder):
    """{name: path} of the photos in a folder and its subfolders, in folder order. Blocking: call it in a thread."""
    root = os.path.realpath(os.path.expanduser(folder))
    with _scanning:
        hit = _scans.get(root)
        if hit and time.monotonic() - hit[0] < SCAN_SECONDS:
            return hit[1]
        found = _walk(root)
        _scans[root] = (time.monotonic(), found)
        return found


def _walk(root):
    found, visits = {}, 0
    for top, dirs, files in os.walk(root):
        dirs[:] = sorted((d for d in dirs if not d.startswith(".")), key=str.lower)
        visits += len(files) + len(dirs)
        for file in sorted(files, key=str.lower):
            ext = EXTS.get(os.path.splitext(file)[1].lower())
            if not ext or file.startswith("."):
                continue
            path = os.path.join(top, file)
            try:
                info = os.stat(path)
            except OSError:
                continue
            if not info.st_size or not os.path.isfile(path):
                continue
            mark = f"{root}\0{os.path.relpath(path, root)}\0{info.st_size}\0{info.st_mtime_ns}"
            found[f"{hashlib.sha256(os.fsencode(mark)).hexdigest()[:32]}.{ext if info.st_size <= MAX_BYTES else 'jpg'}"] = path
            if len(found) >= MAX_FOLDER:
                break
        if len(found) >= MAX_FOLDER or visits >= MAX_VISITS:
            break
    return found


def shrink(path):
    """The photo at most MAX_BYTES, losing as little as it can: quality first, then size, step by step."""
    from PIL import Image, ImageOps

    try:
        with Image.open(path, formats=("JPEG", "PNG", "GIF", "WEBP")) as image:
            if image.format != "JPEG" and image.width * image.height > MAX_PIXELS:
                return None
            image.draft("RGB", (EDGES[0], EDGES[0]))
            image = ImageOps.exif_transpose(image).convert("RGB")
            for edge in EDGES:
                image.thumbnail((edge, edge))
                for quality in (90, 82, 74) if edge != EDGES[-1] else (90, 82, 74, 62, 50):
                    out = io.BytesIO()
                    image.save(out, "JPEG", quality=quality, optimize=True, progressive=True)
                    if out.tell() <= MAX_BYTES:
                        return out.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None
    return None


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_bytes(data)
    os.replace(part, path)


# The sides in pixels a screen may ask for: a photo gets a few copies, never one per screen size.
SIDES = ("320", "640", "960", "1280", "1600", "1920", "2560")


def resize(path, copy, width, height):
    """Writes a copy that still covers width by height. False when it would save little or could look different: the photo
    is then sent as it is. Blocking: call it in a thread."""
    from PIL import Image, ImageOps

    with _shrinking:
        if copy.is_file():
            return True
        try:
            with Image.open(path, formats=("JPEG", "PNG", "WEBP")) as image:
                # Phones write JPEG files with several pictures, MPO for Pillow. The first one is the photo.
                jpeg, info = image.format in ("JPEG", "MPO"), image.info
                turn = image.getexif().get(0x0112, 1) if jpeg else 1
                across, down = image.size[::-1] if turn in (5, 6, 7, 8) else image.size
                scale = max(width / across, height / down)
                if scale > 0.8 or image.mode != "RGB":
                    return False
                if not jpeg and (across * down > MAX_PIXELS or getattr(image, "is_animated", False) or "transparency" in info
                                 or "gamma" in info and "srgb" not in info or image.getexif().get(0x0112, 1) != 1):
                    return False
                size = [math.ceil(side * scale) for side in image.size]
                image.draft("RGB", size)
                small = ImageOps.exif_transpose(image.resize(size, Image.Resampling.LANCZOS))
            out = io.BytesIO()
            small.save(out, "JPEG", quality=92, subsampling=0, icc_profile=info.get("icc_profile"))
            _write(copy, out.getvalue())
        except Exception:
            return False
    prune()
    return True


def cached(name):
    path = CACHE / name if isinstance(name, str) and FOLDER_NAME.fullmatch(name) else None
    if not (path and path.is_file()):
        return None
    os.utime(path)
    return path


def folder_file(name, roots):
    """The file to send for a photo of these folders: the original, or a shrunk copy. None when no folder has it.
    Blocking: call it in a thread."""
    if not (isinstance(name, str) and FOLDER_NAME.fullmatch(name)):
        return None
    for root in roots:
        path = scan(root).get(name)
        if path is None:
            continue
        real = os.path.realpath(os.path.expanduser(root))
        # A link or junction in the folder must not lead to a file outside it.
        try:
            if os.path.commonpath([os.path.realpath(path), real]) != real:
                return None
        except ValueError:
            return None
        ext = name.rsplit(".", 1)[1]
        try:
            if os.path.getsize(path) <= MAX_BYTES:
                with open(path, "rb") as f:
                    return Path(path) if kind(f.read(16)) == ext else None
        except OSError:
            return None
        # One decode at a time, and a file that failed once is not decoded again.
        with _shrinking:
            if out := cached(name):
                return out
            data = None if name in _failed else shrink(path)
            if data is None:
                _failed.add(name)
                return None
            _write(CACHE / name, data)
        prune()
        return CACHE / name
    return None


def keep(name, data):
    """A folder photo another machine sent: kept only in the form its name says."""
    if not (isinstance(name, str) and FOLDER_NAME.fullmatch(name)) or len(data) > MAX_BYTES or kind(data) != name.rsplit(".", 1)[1]:
        return None
    with _shrinking:
        _write(CACHE / name, data)
    prune()
    return CACHE / name


def browse(path):
    """The folders to pick a gallery folder from. ValueError for a path that is not a folder here."""
    if not path.strip():
        home = Path.home()
        spots = [home, home / "Pictures"]
        if os.name == "nt":
            spots += [Path(f"{letter}:\\") for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ" if os.path.isdir(f"{letter}:\\")]
        else:
            spots.append(Path("/"))
        return {"path": "", "parent": None, "photos": 0,
                "folders": [{"name": p.name or str(p), "path": str(p)} for p in spots if p.is_dir()]}
    root = Path(path.strip()).expanduser()
    if not root.is_absolute() or not root.is_dir():
        raise ValueError
    root = root.resolve()
    subs, count = [], 0
    with os.scandir(root) as entries:
        for entry in entries:
            try:
                if entry.name.startswith("."):
                    continue
                if entry.is_dir():
                    subs.append({"name": entry.name, "path": entry.path})
                elif os.path.splitext(entry.name)[1].lower() in EXTS and entry.is_file():
                    count += 1
            except OSError:
                continue
    subs.sort(key=lambda s: s["name"].lower())
    return {"path": str(root), "parent": str(root.parent) if root.parent != root else "", "photos": count, "folders": subs[:1000]}

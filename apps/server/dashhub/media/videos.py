"""Videos for the video widget: uploads named by their content's hash like photos, or the videos of a folder. ffmpeg is
not bundled: it is looked for once at start, and without it no video plays. A file a browser plays well is sent as it is,
any other is converted once into a cache."""

import asyncio
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from ..dashboard import tiles
from ..core.paths import DATA, read_json, write_json

FOLDER = DATA / "videos"
CACHE = DATA / "video-cache"
UNUSED = FOLDER / "unused.json"
MAX_BYTES = 2 * 1024 ** 3
KINDS = "mp4|m4v|mov|webm|mkv|avi"
NAME = re.compile(rf"[0-9a-f]{{24}}\.(?:{KINDS})")
FOLDER_NAME = re.compile(rf"[0-9a-f]{{32}}\.(?:{KINDS})")
USED = re.compile(rf"(?<![0-9a-f]){NAME.pattern}")
EXTS = {f".{ext}": ext for ext in KINDS.split("|")}
TYPES = {"mp4": "video/mp4", "m4v": "video/mp4", "webm": "video/webm"}
# What a browser plays well, by container: anything else, larger or heavier is converted.
PLAIN = {"mp4": ({"h264", "vp9"}, {"aac", "opus"}), "m4v": ({"h264", "vp9"}, {"aac", "opus"}),
         "webm": ({"vp8", "vp9"}, {"opus", "vorbis"})}
EDGE, SHORT, MAX_RATE = 1920, 1080, 8_000_000
SCALE = f"scale='if(gte(iw,ih),min({EDGE},trunc(iw/2)*2),-2)':'if(gte(iw,ih),-2,min({EDGE},trunc(ih/2)*2))'"
PROBE_SECONDS, CONVERT_SECONDS = 60, 4 * 3600
UNUSED_SECONDS, CACHE_SECONDS, PART_SECONDS = 7 * 86400, 30 * 86400, 86400
MAX_CACHE_BYTES = 20 * 1024 ** 3
MAX_FOLDER, MAX_VISITS, SCAN_SECONDS = 3000, 50_000, 60
PRUNE_EVERY = 3600
NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
_pruned = 0.0
_plain, _failed, _jobs, _scans = set(), set(), {}, {}
_scanning = threading.Lock()
_one, _probing = asyncio.Lock(), asyncio.Semaphore(2)
_formats = {}
MAX_JOBS = 8
# ffmpeg picks its reader from the content: a playlist or concat script named .mkv would pull in other files.
CONTAINERS = {"mov,mp4,m4a,3gp,3g2,mj2", "matroska,webm", "avi"}


class TooLarge(ValueError):
    pass


class Unplayable(Exception):
    pass


def _find(tool):
    # An app started from the dock or the Start menu has a short PATH: look where installers put ffmpeg too.
    if sys.platform == "darwin":
        spots = ["/opt/homebrew/bin", "/usr/local/bin"]
    elif os.name == "nt":
        spots = [os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links"), r"C:\ffmpeg\bin"]
    else:
        spots = ["/usr/local/bin", "/snap/bin"]
    here = os.path.normcase(os.getcwd())
    # Python on Windows looks in the current folder first, whatever path it is given: a file planted there is not ffmpeg.
    for found in (shutil.which(tool), *(shutil.which(tool, path=spot) for spot in spots)):
        if found and os.path.normcase(os.path.dirname(os.path.abspath(found))) != here:
            return found
    return None


FFMPEG, FFPROBE = _find("ffmpeg"), _find("ffprobe")


def available():
    return bool(FFMPEG and FFPROBE)


def find(name):
    path = FOLDER / name if isinstance(name, str) and NAME.fullmatch(name) else None
    return path if path and path.is_file() else None


def _converted(name):
    return CACHE / f"{name.split('.')[0]}.mp4"


def content_type(path):
    return "video/mp4" if path.parent == CACHE else TYPES[path.suffix[1:].lower()]


def _number(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if number == number and number > 0 else 0.0


def _video(info):
    return [s for s in info.get("streams") or () if isinstance(s, dict) and s.get("codec_type") == "video"
            and not (s.get("disposition") or {}).get("attached_pic")]


def plain(info, ext):
    """Whether a file with this ffprobe report plays well in a browser as it is."""
    if ext not in PLAIN:
        return False
    names = set(str((info.get("format") or {}).get("format_name", "")).split(","))
    if ("webm" if ext == "webm" else "mp4") not in names:
        return False
    video, (codecs, sounds) = _video(info), PLAIN[ext]
    audio = [s for s in info.get("streams") or () if isinstance(s, dict) and s.get("codec_type") == "audio"]
    if len(video) != 1 or video[0].get("codec_name") not in codecs or any(a.get("codec_name") not in sounds for a in audio):
        return False
    # A 10 bit or 4:4:4 H.264 file does not play in most browsers.
    if video[0].get("pix_fmt", "yuv420p") not in ("yuv420p", "yuvj420p"):
        return False
    width, height = int(_number(video[0].get("width"))), int(_number(video[0].get("height")))
    if not width or not height or max(width, height) > EDGE or min(width, height) > SHORT:
        return False
    fmt = info.get("format") or {}
    duration = _number(fmt.get("duration"))
    rate = _number(fmt.get("bit_rate")) or (_number(fmt.get("size")) * 8 / duration if duration else 0)
    return 0 < rate <= MAX_RATE


async def _run(args, timeout, output=False):
    """The output of a tool that worked, None otherwise. A tool cut short is killed."""
    try:
        proc = await asyncio.create_subprocess_exec(*args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE if output else subprocess.DEVNULL,
                                                    stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    except OSError:
        return None
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except BaseException as e:
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
        await proc.wait()
        raise
    return (out or b"") if proc.returncode == 0 else None


async def probe(path):
    out = await _run([FFPROBE, "-v", "error", "-print_format", "json", "-show_entries",
                      "format=format_name,duration,bit_rate,size:stream=codec_type,codec_name,pix_fmt,width,height:stream_disposition=attached_pic",
                      str(path)], PROBE_SECONDS, True)
    try:
        info = json.loads(out) if out else None
    except ValueError:
        return None
    return info if isinstance(info, dict) else None


async def ready(name, path):
    """The file to send for this video, None while it is being converted. Unplayable when it can't be played at all."""
    if name in _failed or not available():
        raise Unplayable
    out = _converted(name)
    if out.is_file():
        with contextlib.suppress(OSError):
            os.utime(out)
        return out
    if name in _plain:
        return Path(path)
    if name not in _jobs:
        if len(_jobs) >= MAX_JOBS:
            return None
        try:
            async with _probing:
                info = await probe(path)
        except TimeoutError:
            return None
        container = str((info or {}).get("format", {}).get("format_name", "")) if isinstance((info or {}).get("format"), dict) else ""
        if info is None or not _video(info) or container not in CONTAINERS:
            _failed.add(name)
            raise Unplayable
        if plain(info, name.rsplit(".", 1)[1].lower()):
            _plain.add(name)
            return Path(path)
        if name not in _jobs and len(_jobs) < MAX_JOBS:
            _formats[name] = container
            _jobs[name] = asyncio.create_task(_convert(name, path, out))
    return None


async def _convert(name, src, out):
    part = out.with_name(out.name + ".part")
    try:
        # One conversion at a time: it takes every core it can.
        async with _one:
            CACHE.mkdir(parents=True, exist_ok=True)
            done = await _run([FFMPEG, "-nostdin", "-hide_banner", "-loglevel", "error", "-f", _formats.pop(name), "-i", str(src),
                               "-map", "0:v:0", "-map", "0:a:0?", "-sn", "-dn", "-vf", SCALE,
                               "-c:v", "libx264", "-profile:v", "high", "-preset", "veryfast", "-crf", "26", "-pix_fmt", "yuv420p",
                               "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", "-f", "mp4", "-y", str(part)], CONVERT_SECONDS)
            if done is None:
                _failed.add(name)
            else:
                os.replace(part, out)
    except (OSError, TimeoutError, KeyError):
        _failed.add(name)
    finally:
        with contextlib.suppress(OSError):
            part.unlink(missing_ok=True)
        _jobs.pop(name, None)
    await asyncio.to_thread(prune)


async def receive(stream, ext):
    """Stores an uploaded video read from a request body, and returns its name. TooLarge past MAX_BYTES, ValueError
    for what is not a video ffmpeg can read."""
    FOLDER.mkdir(parents=True, exist_ok=True)
    part, digest, size = FOLDER / f"{uuid.uuid4().hex}.part", hashlib.sha256(), 0
    try:
        with open(part, "wb") as f:
            async for chunk in stream.iter_chunked(1 << 20):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise TooLarge
                digest.update(chunk)
                f.write(chunk)
        if not size:
            raise ValueError
        name = f"{digest.hexdigest()[:24]}.{ext}"
        path = FOLDER / name
        if path.exists():
            os.utime(path)
            return name
        os.replace(part, path)
    finally:
        with contextlib.suppress(OSError):
            part.unlink(missing_ok=True)
    try:
        await ready(name, path)
    except Unplayable:
        _failed.discard(name)
        with contextlib.suppress(OSError):
            path.unlink()
        raise ValueError from None
    return name


# A video widget can show a folder of this machine, subfolders included. Its videos get names of 32 hex digits, made
# from the file's place, size and time, so a changed file gets a new name.
def folders(cfg):
    out = set()
    for w in tiles.every(cfg):
        folder = w.get("folder") if w.get("type") == "video" and w.get("source") == "folder" else None
        if isinstance(folder, str) and folder.strip():
            out.add(folder.strip())
    return out


def scan(folder):
    """{name: path} of the videos in a folder and its subfolders, in folder order. Blocking: call it in a thread."""
    root = os.path.realpath(os.path.expanduser(folder))
    with _scanning:
        hit = _scans.get(root)
        if hit and time.monotonic() - hit[0] < SCAN_SECONDS:
            return hit[1]
        found, visits = {}, 0
        for top, dirs, files in os.walk(root):
            dirs[:] = sorted((d for d in dirs if not d.startswith(".")), key=str.lower)
            visits += len(files) + len(dirs)
            for file in sorted(files, key=str.lower):
                ext = EXTS.get(os.path.splitext(file)[1].lower())
                path = os.path.join(top, file)
                try:
                    info = None if not ext or file.startswith(".") else os.stat(path)
                except OSError:
                    continue
                if info is None or not info.st_size or not os.path.isfile(path):
                    continue
                mark = f"{root}\0{os.path.relpath(path, root)}\0{info.st_size}\0{info.st_mtime_ns}"
                found[f"{hashlib.sha256(os.fsencode(mark)).hexdigest()[:32]}.{ext}"] = path
                if len(found) >= MAX_FOLDER:
                    break
            if len(found) >= MAX_FOLDER or visits >= MAX_VISITS:
                break
        _scans[root] = (time.monotonic(), found)
        return found


def folder_file(name, roots):
    """The file of a video of these folders, None when no folder has it. Blocking: call it in a thread."""
    if not (isinstance(name, str) and FOLDER_NAME.fullmatch(name)):
        return None
    for root in roots:
        path = scan(root).get(name)
        if path is None:
            continue
        real = os.path.realpath(os.path.expanduser(root))
        # A link or junction in the folder must not lead to a file outside it.
        try:
            inside = os.path.commonpath([os.path.realpath(path), real]) == real
        except ValueError:
            inside = False
        return Path(path) if inside else None
    return None


def used():
    """The uploaded videos some deck of this machine names. OSError when one can't be read, so nothing is deleted on a
    partial view."""
    out = set()
    for path in (*DATA.glob("*.json"), *(DATA / "link").glob("*.json")):
        out |= set(USED.findall(path.read_text("utf-8", "replace")))
    return out


def _stale(path, now, seconds):
    with contextlib.suppress(OSError):
        if now - path.stat().st_mtime > seconds:
            path.unlink()


def prune(force=False):
    """An uploaded video no deck names is deleted after UNUSED_SECONDS without one, counted from the first prune that saw
    it unused. Converted copies go after CACHE_SECONDS unplayed, and the oldest past MAX_CACHE_BYTES."""
    global _pruned
    now = time.time()
    if not force and now - _pruned < PRUNE_EVERY:
        return
    _pruned = now
    try:
        keep = used()
        files = list(FOLDER.iterdir()) if FOLDER.is_dir() else []
    except OSError:
        return
    unused = read_json(UNUSED, {})
    unused = unused if isinstance(unused, dict) else {}
    still = {}
    for path in files:
        name = path.name
        if path.suffix == ".part":
            _stale(path, now, PART_SECONDS)
        if not NAME.fullmatch(name) or name in keep:
            continue
        since = unused.get(name)
        since = since if isinstance(since, (int, float)) and not isinstance(since, bool) and since <= now else now
        if now - since <= UNUSED_SECONDS:
            still[name] = since
            continue
        with contextlib.suppress(OSError):
            path.unlink()
            _converted(name).unlink(missing_ok=True)
    if still != unused:
        with contextlib.suppress(OSError):
            write_json(UNUSED, still)
    kept = {name.split(".")[0] for name in keep}
    try:
        copies = sorted(((p.stat().st_mtime, p.stat().st_size, p) for p in CACHE.iterdir()), key=lambda c: c[0], reverse=True)
    except OSError:
        copies = []
    total = 0
    for mtime, size, path in copies:
        if path.suffix == ".part":
            _stale(path, now, PART_SECONDS)
            continue
        if (path.stem not in kept and now - mtime > CACHE_SECONDS) or total + size > MAX_CACHE_BYTES:
            with contextlib.suppress(OSError):
                path.unlink()
            continue
        total += size

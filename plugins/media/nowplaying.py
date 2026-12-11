"""System-wide macOS Now Playing through the optional Homebrew `nowplaying-cli` tool.

`nowplaying-cli` (kirtan-shah/nowplaying-cli, GPL-3.0, installed separately with
`brew install nowplaying-cli`) reads the system Now Playing session, so browsers,
Podcasts, VLC... are seen, not only Music and Spotify. DashHub only runs the
executable when the user installed it; nothing is bundled or downloaded. On some
macOS versions (15.4+) Apple restricted the underlying API and the tool may print
nothing: the backend then falls back to the AppleScript players.

This module is import-safe and testable on every OS.
"""
import base64
import binascii
import datetime as dt
import io
import json
import math
import os
import shutil
import subprocess
import time

NAME = "nowplaying-cli"
EXTRA_PATHS = ("/opt/homebrew/bin", "/usr/local/bin")
PREFIX = "kMRMediaRemoteNowPlayingInfo"
LINE_KEYS = ("title", "artist", "album", "duration", "elapsedTime", "playbackRate", "timestamp")
MAX_OUTPUT = 24_000_000
MAX_ART = 8_000_000
APPS = {
    "com.apple.Music": "Music", "com.spotify.client": "Spotify", "com.apple.Safari": "Safari",
    "com.apple.WebKit.GPU": "Safari", "com.google.Chrome": "Chrome", "org.mozilla.firefox": "Firefox",
    "com.microsoft.edgemac": "Edge", "company.thebrowser.Browser": "Arc", "com.brave.Browser": "Brave",
    "com.apple.podcasts": "Podcasts", "com.apple.TV": "TV", "org.videolan.vlc": "VLC",
    "com.apple.QuickTimePlayerX": "QuickTime Player",
}
COMMANDS = {"toggle": ["togglePlayPause"], "stop": ["pause"], "next": ["next"], "prev": ["previous"]}


def find(path=None):
    """Absolute path of an executable nowplaying-cli on PATH or in the Homebrew prefixes, else None."""
    search = os.pathsep.join([p for p in (path if path is not None else os.environ.get("PATH", "")).split(os.pathsep) if p]
                             + list(EXTRA_PATHS))
    found = shutil.which(NAME, path=search)
    return os.path.abspath(found) if found and os.path.isabs(found) else None


def _env():
    try:
        from dashhub.xdg import clean_env
        return clean_env()
    except ImportError:
        return None


def run(exe, *args, timeout=4):
    result = subprocess.run([exe, *args], capture_output=True, timeout=timeout, env=_env(), stdin=subprocess.DEVNULL)
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", "replace").strip() or f"{NAME} failed")
    if len(result.stdout) > MAX_OUTPUT:
        raise RuntimeError(f"{NAME} answer too large")
    return result.stdout.decode("utf-8", "replace")


def _number(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        try:
            value = float(value.strip().replace(",", "."))
        except ValueError:
            return None
    if isinstance(value, (int, float)) and math.isfinite(value):
        return float(value)
    return None


def _text(value):
    return value.strip() if isinstance(value, str) and value.strip() not in ("", "null", "(null)") else ""


def published_at(value, now):
    """When the player published elapsedTime: an ISO/NSDate string or Unix seconds; None when missing or implausible."""
    at = None
    if isinstance(value, str) and value.strip() not in ("", "null"):
        text = value.strip()
        for parse in (lambda t: dt.datetime.fromisoformat(t.replace("Z", "+00:00")),
                      lambda t: dt.datetime.strptime(t, "%Y-%m-%d %H:%M:%S %z")):
            try:
                parsed = parse(text)
            except ValueError:
                continue
            if parsed.tzinfo is not None:
                at = parsed.timestamp()
                break
    elif (number := _number(value)) is not None:
        at = number
    if at is None or at > now + 5 or now - at > 7 * 86400:
        return None
    return at


def parse_raw(answer):
    """`nowplaying-cli get-raw` JSON (legacy kMRMediaRemoteNowPlayingInfo* or adapter camelCase keys) -> dict or None.

    Older versions print an Objective-C description instead of JSON: ValueError, so the caller uses `get`.
    """
    text = answer.strip()
    if text in ("", "null", "(null)"):
        return None
    data = json.loads(text)
    if not isinstance(data, dict):
        return None

    def pick(name):
        legacy = PREFIX + name[0].upper() + name[1:]
        return data[legacy] if legacy in data else data.get(name)

    info = {key: pick(key) for key in LINE_KEYS + ("artworkData", "artworkMIMEType")}
    info["bundle"] = _text(pick("clientBundleIdentifier")) or _text(data.get("bundleIdentifier")) \
        or _text(data.get("parentApplicationBundleIdentifier"))
    if isinstance(data.get("playing"), bool):
        info["playing"] = data["playing"]
    return info


def parse_lines(answer):
    """`nowplaying-cli get title artist ...`: one value per line, "null" when missing."""
    lines = answer.rstrip("\n").split("\n")
    if len(lines) != len(LINE_KEYS):
        return None  # a value with a line break: do not guess which line is which
    return dict(zip(LINE_KEYS, lines))


class Clock:
    """Turns readings into a position that moves while playing, even when the player publishes it rarely."""

    def __init__(self, wall=time.time, mono=time.monotonic):
        self.wall, self.mono = wall, mono
        self.key = self.raw = self.pos = self.at = None

    def state(self, info):
        if not info:
            self.key = None
            return None
        title = _text(info.get("title"))
        if not title:
            self.key = None
            return None
        artist, album = _text(info.get("artist")), _text(info.get("album"))
        dur = max(0.0, _number(info.get("duration")) or 0.0)
        rate = _number(info.get("playbackRate")) or 0.0
        playing = info["playing"] if isinstance(info.get("playing"), bool) else rate > 0
        rate = (rate if rate > 0 else 1.0) if playing else 0.0
        elapsed = max(0.0, _number(info.get("elapsedTime")) or 0.0)
        now, mono = self.wall(), self.mono()
        key = (info.get("bundle") or "", title, artist, album)
        at = published_at(info.get("timestamp"), now)
        if at is not None:
            pos = elapsed + (now - at) * rate
        elif key == self.key and elapsed == self.raw:
            pos = self.pos + (mono - self.at) * rate  # same stale value: keep counting from our last position
        else:
            pos = elapsed
        if dur:
            pos = min(pos, dur)
        self.key, self.raw, self.pos, self.at = key, elapsed, max(0.0, pos), mono
        bundle = info.get("bundle") or ""
        return {"title": title, "artist": artist, "album": album, "playing": playing, "dur": dur, "pos": self.pos,
                "app": APPS.get(bundle) or (bundle.rsplit(".", 1)[-1] if bundle else ""), "bundle": bundle,
                "timed": at is not None, "source": NAME}


def sniff(data):
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[4:12] in (b"ftypheic", b"ftypheix", b"ftypmif1"):
        return "image/heic"
    return None


def artwork(encoded):
    """Base64 artwork -> (bytes, mime) for a browser-safe type, None otherwise. HEIC/TIFF are converted to JPEG."""
    text = _text(encoded)
    if not text or len(text) > MAX_ART * 4 // 3 + 8:
        return None
    try:
        data = base64.b64decode(text, validate=False)
    except (binascii.Error, ValueError):
        return None
    if not data or len(data) > MAX_ART:
        return None
    kind = sniff(data)
    if kind in ("image/jpeg", "image/png", "image/webp"):
        return data, kind
    try:
        from PIL import Image, UnidentifiedImageError
    except ImportError:
        return None
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.width * image.height > 25_000_000:
                return None
            image.thumbnail((600, 600))
            out = io.BytesIO()
            image.convert("RGB").save(out, "JPEG", quality=85)
            return out.getvalue(), "image/jpeg"
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError):
        return None


class NowPlayingCli:
    """Reads and controls the system Now Playing session; every method raises on failure so the caller falls back."""

    def __init__(self, exe, runner=run):
        self.exe, self.runner = exe, runner
        self.mode = None  # "raw" (JSON get-raw) or "lines" (get ...), learnt from the first useful answer
        self.clock = Clock()
        self.art = None

    def info(self):
        if self.mode != "lines":
            answer = self.runner(self.exe, "get-raw")
            try:
                info = parse_raw(answer)
            except ValueError:
                self.mode = "lines"
            else:
                if info is not None:
                    self.mode = "raw"
                return info
        return parse_lines(self.runner(self.exe, "get", *LINE_KEYS))

    def read(self):
        info = self.info()
        state = self.clock.state(info)
        self.art = (info or {}).get("artworkData") if state else None
        return state

    def artwork(self):
        """Artwork of the last reading (JSON mode carries it), else asked for separately."""
        encoded = self.art
        if not encoded:
            encoded = self.runner(self.exe, "get", "artworkData").strip()
        return artwork(encoded)

    def command(self, operation, seconds=None):
        if operation == "seek":
            if seconds is None or not math.isfinite(seconds):
                raise ValueError("Invalid playback position")
            args = ["seek", f"{max(0.0, seconds):.3f}"]
        else:
            args = COMMANDS[operation]
        self.runner(self.exe, *args)
        self.clock.key = None

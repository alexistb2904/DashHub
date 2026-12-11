"""macOS Now Playing, first source that answers wins:
1. the opt-in MediaRemote helper (mediaremote.py), system-wide;
2. the nowplaying-cli tool when the user installed it, system-wide;
3. AppleScript for the running Music and Spotify apps;
4. system media keys, for play/pause, next and previous only."""
import asyncio
import math
import tempfile
import io
from pathlib import Path
from PIL import Image, UnidentifiedImageError
import subprocess
import time
from urllib.parse import urlparse

import objc
from AppKit import NSWorkspace

from dashhub.macos.builtin import _script

from . import nowplaying
from .mediaremote import NAME as MEDIAREMOTE, Helper, MediaRemoteSource
from .nowplaying import NAME as NOWPLAYING, NowPlayingCli, find as find_cli

PLAYERS = {"Music": "com.apple.Music", "Spotify": "com.spotify.client"}
SEPARATOR = chr(31)


def running():
    with objc.autorelease_pool():
        bundles = {str(app.bundleIdentifier() or "") for app in NSWorkspace.sharedWorkspace().runningApplications()}
    return [name for name, bundle in PLAYERS.items() if bundle in bundles]


def tell(name, script):
    if name not in running():
        raise RuntimeError("The selected media player is not running")
    return _script(f'tell application id "{PLAYERS[name]}"\n{script}\nend tell')


def parse(name, answer):
    parts = answer.split(SEPARATOR)
    if len(parts) != 6 or parts[0] not in ("playing", "paused"):
        return None
    state, title, artist, duration, position, art = parts
    try:
        dur, pos = float(duration.replace(",", ".")), float(position.replace(",", "."))
        if not math.isfinite(dur) or not math.isfinite(pos):
            return None
    except ValueError:
        return None
    if name == "Spotify":
        dur /= 1000
    return {"title":title,"artist":artist,"playing":state == "playing","dur":max(0,dur),
            "pos":max(0,pos),"app":name,"art_url":art}


def read_player(name):
    art = 'set cover to artwork url of tr' if name == "Spotify" else 'set cover to ""'
    return parse(name, tell(name, f"""
if player state is stopped then return ""
set tr to current track
set sep to ASCII character 31
{art}
return (player state as text) & sep & (name of tr as text) & sep & (artist of tr as text) & sep & (duration of tr as text) & sep & (player position as text) & sep & cover
"""))


def music_artwork():
    """Read the current track's public artwork property into a private temp file."""
    if "Music" not in running():
        return None
    with tempfile.TemporaryDirectory(prefix="dashhub-art-") as tmp:
        path = Path(tmp) / "cover"
        script = """
on run argv
    tell application id "com.apple.Music"
        if player state is stopped then return ""
        if (count of artworks of current track) is 0 then return ""
        set imageData to raw data of artwork 1 of current track
    end tell
    set f to open for access (POSIX file (item 1 of argv)) with write permission
    try
        set eof f to 0
        write imageData to f
        close access f
    on error messageText number errorNumber
        try
            close access f
        end try
        error messageText number errorNumber
    end try
    return "ok"
end run
"""
        try:
            result = subprocess.run(["/usr/bin/osascript", "-e", script, str(path)],
                                    capture_output=True, text=True, timeout=10)
            if result.returncode or not path.is_file() or path.stat().st_size > 20_000_000:
                return None
            with Image.open(path) as image:
                if image.width * image.height > 25_000_000:
                    return None
                image.thumbnail((600, 600))
                out = io.BytesIO()
                image.convert("RGB").save(out, "JPEG", quality=85)
                data = out.getvalue()
                return (data, "image/jpeg") if data else None
        except (OSError, ValueError, UnidentifiedImageError, subprocess.SubprocessError, Image.DecompressionBombError):
            return None


SCRIPTS = {"toggle": "playpause", "next": "next track", "prev": "previous track"}


def media_key(operation):
    """System media key for any Now Playing app (needs Accessibility). Raises PermissionError without it."""
    from dashhub.macos import input as minput
    minput.media_key({"toggle": "mediaplay", "next": "medianext", "prev": "mediaprev"}[operation])


class Backend:
    """See the module docstring for the order. `options` returns the media extension's settings."""

    CLI_CHECK = 60  # how often PATH is searched again for nowplaying-cli
    CLI_IDLE = 3  # nothing in Now Playing: ask again after this many seconds

    def __init__(self, http):
        self.http = http
        self.last = None
        self.last_at = 0
        self.prefer = None
        self.lock = asyncio.Lock()
        self.blocked = {}
        self.art_cache = (None, None)
        self.cli = None
        self.cli_checked = -1e20
        self.cli_next = 0
        self.cli_failures = 0
        self.options = lambda: {}
        self.helper = None

    def reset(self):
        self.last = None
        self.last_at = 0
        self.cli_next = 0

    def _cli(self, now):
        if now - self.cli_checked >= self.CLI_CHECK:
            self.cli_checked = now
            path = find_cli()
            if not path:
                self.cli = None
            elif self.cli is None or self.cli.exe != path:
                self.cli = NowPlayingCli(path)
        return self.cli if self.cli and now >= self.cli_next else None

    def _helper(self):
        """The MediaRemote source while its setting is on; stopped when the setting goes off."""
        wanted = bool((self.options() or {}).get("mediaremote"))
        if wanted and self.helper is None:
            self.helper = MediaRemoteSource(Helper(), nowplaying)
        elif not wanted and self.helper is not None:
            self.helper.helper.close()
            self.helper = None
        return self.helper if self.helper and self.helper.usable() else None

    def _system(self, state):
        """The system source a reading came from, to send controls and ask for artwork."""
        source = (state or {}).get("source")
        return self.helper if source == MEDIAREMOTE else self.cli if source == NOWPLAYING else None

    async def _read_system(self, now):
        helper = self._helper()
        if helper is not None:
            try:
                return await asyncio.to_thread(helper.read)
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                pass  # helper unavailable: nowplaying-cli, then AppleScript
        cli = self._cli(now)
        if cli is None:
            return None
        try:
            state = await asyncio.to_thread(cli.read)
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
            self.cli_failures += 1
            self.cli_next = now + min(5 * 2 ** min(self.cli_failures - 1, 6), 300)
            return None
        self.cli_failures = 0
        self.cli_next = 0 if state else now + self.CLI_IDLE
        return state

    async def _read_script(self, name, now):
        if self.blocked.get(name, 0) > now:
            return None
        try:
            return await asyncio.to_thread(read_player, name)
        except (OSError, RuntimeError, subprocess.SubprocessError):
            self.blocked[name] = now + 60
            raise

    async def read(self, prefer):
        async with self.lock:
            now = time.monotonic()
            if now - self.last_at < 1 and self.prefer == prefer:
                return self.last
            state = await self._read_system(now)
            names = await asyncio.to_thread(running)
            if state and not state.get("timed") and state["app"] in names:
                # Music/Spotify often publish no usable position to Now Playing (macOS 15.4+): ask the app itself.
                try:
                    state = await self._read_script(state["app"], now) or state
                except (OSError, RuntimeError, subprocess.SubprocessError):
                    pass
            candidates, errors = ([state], []) if state else ([], [])
            for name in names if not state else ():
                try:
                    found = await self._read_script(name, now)
                    if found:
                        candidates.append(found)
                except (OSError, RuntimeError, subprocess.SubprocessError) as error:
                    errors.append(error)
            self.last_at, self.prefer = now, prefer
            preferred = str(prefer or "").lower()
            self.last = min(candidates, key=lambda x:(not x["playing"], x["app"].lower() != preferred), default=None)
            if not self.last and errors:
                raise RuntimeError("Allow Music or Spotify control in macOS Privacy & Security > Automation") from None
            return self.last

    async def art(self, prefer):
        state = await self.read(prefer)
        system = self._system(state)
        if system is not None:
            key = (state["source"], state["title"], state["artist"], state.get("album"))
            if self.art_cache[0] != key:
                try:
                    found = await asyncio.to_thread(system.artwork)
                except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                    found = None
                self.art_cache = (key, found)
            if self.art_cache[1] or state["app"] not in PLAYERS:
                return self.art_cache[1]
            try:
                state = await self._read_script(state["app"], time.monotonic()) or state
            except (OSError, RuntimeError, subprocess.SubprocessError):
                return None
        if state and state.get("app") == "Music":
            key = (state["title"], state["artist"], state["dur"])
            if self.art_cache[0] != key:
                self.art_cache = (key, await asyncio.to_thread(music_artwork))
            return self.art_cache[1]
        url = (state or {}).get("art_url") or ""
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname not in ("i.scdn.co", "image-cdn-ak.spotifycdn.com"):
            return None
        try:
            async with self.http.get(url, allow_redirects=False) as response:
                kind = response.headers.get("Content-Type","").split(";")[0]
                if response.status != 200 or kind not in ("image/jpeg","image/png","image/webp"):
                    return None
                data = bytearray()
                async for chunk in response.content.iter_chunked(65536):
                    data.extend(chunk)
                    if len(data) > 2_000_000:
                        return None
                return (bytes(data), kind) if data else None
        except (OSError, asyncio.TimeoutError):
            return None

    async def _control(self, prefer, operation, seconds=None):
        state = await self.read(prefer)
        system = self._system(state)
        if system is not None:
            try:
                await asyncio.to_thread(system.command, operation, seconds)
                self.reset()
                return
            except (OSError, RuntimeError, subprocess.SubprocessError):
                pass  # the player's own AppleScript, or a media key, below
        if state and state.get("app") in PLAYERS:
            app = state["app"]
            if operation == "seek":
                script = f"set player position to {max(0, seconds):.3f}"
            elif operation == "stop":
                # Spotify exposes pause, not a stop command. Music has a real stop.
                script = "stop" if app == "Music" else "pause"
            else:
                script = SCRIPTS[operation]
            await asyncio.to_thread(tell, app, script)
            self.reset()
            return
        if operation in SCRIPTS:
            try:
                await asyncio.to_thread(media_key, operation)
            except PermissionError:
                raise RuntimeError("No compatible media player is available. Install nowplaying-cli (Homebrew) "
                                   "or allow Accessibility so DashHub can send media keys") from None
            self.reset()
            return
        raise RuntimeError("No compatible media player is available")

    async def toggle(self, prefer):
        await self._control(prefer, "toggle")

    async def stop(self, prefer):
        await self._control(prefer, "stop")

    async def next(self, prefer):
        await self._control(prefer, "next")

    async def prev(self, prefer):
        await self._control(prefer, "prev")

    async def seek(self, prefer, pos):
        seconds = float(pos)
        if not math.isfinite(seconds):
            raise ValueError("Invalid playback position")
        await self._control(prefer, "seek", seconds)

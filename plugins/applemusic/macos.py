"""The Music app of macOS, through AppleScript."""
import asyncio
import subprocess

from dashhub.platform.macos.builtin import _script
from dashhub.toolkit.musicapp import AppError, card, processes

LINE, CELL = chr(30), chr(31)
REPEAT = ("off", "all", "one")
SHOWN = 50
# Reading `favorited` fails before macOS 14, where a song was `loved`.
NOW = """set liked to "none"
if player state is stopped then return ""
set tr to current track
try
set liked to (favorited of tr) as text
on error
try
set liked to (loved of tr) as text
end try
end try
set AppleScript's text item delimiters to character id 31
return {persistent ID of tr, name of tr, artist of tr, album of tr, (duration of tr) as text, (player position) as text, (player state) as text, liked, shuffle enabled as text, (song repeat) as text, (sound volume) as text} as text"""


def quoted(text):
    clean = "".join(c for c in str(text) if c >= " ")
    return '"' + clean.replace("\\", "\\\\").replace('"', '\\"') + '"'


def number(text):
    return float(str(text).replace(",", ".") or 0)


def tell(script):
    # Asking a closed app a question opens it.
    if not processes("music"):
        raise AppError("closed")
    try:
        return _script(f'tell application id "com.apple.Music"\n{script}\nend tell').strip("\n")
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as e:
        raise AppError("not_answering") from e


def parse(answer):
    parts = answer.split(CELL)
    if len(parts) != 11:
        return {"can": {"volume"}}
    key, title, artist, album, dur, pos, state, liked, shuffle, repeat, volume = parts
    return {"uri": f"track:{key}", "title": title, "artist": artist, "album": album, "dur": number(dur), "pos": number(pos), "playing": state == "playing",
            "liked": liked == "true", "shuffle": shuffle == "true", "repeat": repeat if repeat in REPEAT else "off", "volume": number(volume) / 100,
            "can": {"seek", "shuffle", "repeat", "volume"} | ({"like"} if liked != "none" else set())}


def table(what, cells, first, last):
    """AppleScript answers in lines of cells, cut with characters no title holds."""
    return f"""set out to ""
set found to {what}
repeat with i from {first} to {last}
if i > (count of found) then exit repeat
set x to item i of found
set out to out & {f" & (character id 31) & ".join(f"({c})" for c in cells)} & (character id 30)
end repeat
return ((count of found) as text) & (character id 30) & out"""


def rows(answer):
    total, *lines = answer.split(LINE)
    return int(number(total)), [line.split(CELL) for line in lines if line]


SONG = ("persistent ID of x", "name of x", "artist of x", "(duration of x) as text")


def song(cells):
    key, name, artist, dur = cells
    return card(f"track:{key}", "track", name, artist, dur=round(number(dur)))


class Music:
    async def _tell(self, script):
        return await asyncio.to_thread(tell, script)

    async def read(self):
        return parse(await self._tell(NOW))

    async def command(self, name, value=None):
        liked = f"""try
set favorited of current track to {str(value).lower()}
on error
set loved of current track to {str(value).lower()}
end try"""
        await self._tell({"play": "play", "pause": "pause", "next": "next track", "prev": "previous track", "seek": f"set player position to {value}",
                          "shuffle": f"set shuffle enabled to {str(value).lower()}", "repeat": f"set song repeat to {value}", "like": liked,
                          "volume": f"set sound volume to {round((value or 0) * 100) if name == 'volume' else 0}"}[name])

    async def play_uri(self, uri, within="", at=0):
        kind, _, key = uri.partition(":")
        if kind == "track" and within.startswith("playlist:"):
            # A song played by itself stops at its end: its playlist goes on after it.
            return await self._tell(f"play (first track of (first user playlist whose persistent ID is {quoted(within[9:])}) whose persistent ID is {quoted(key)})")
        if kind not in ("track", "playlist") or not key:
            raise AppError("unknown")
        what = "user playlist" if kind == "playlist" else "track of library playlist 1"
        await self._tell(f"play (first {what} whose persistent ID is {quoted(key)})")

    async def browse(self, view, page):
        if view != "playlists":
            raise AppError("unsupported")
        found = rows(await self._tell(table("(every user playlist whose special kind is none)", ("persistent ID of x", "name of x"), 1, 300)))[1]
        return {"items": [card(f"playlist:{key}", "playlist", name) for key, name in found], "next": None}

    async def item(self, uri, page):
        start = int(page) if page.isdigit() else 0
        total, found = rows(await self._tell(table(f"every track of (first user playlist whose persistent ID is {quoted(uri.partition(':')[2])})",
                                                   SONG, start + 1, start + SHOWN)))
        after = start + len(found)
        return {"items": [song(x) for x in found], "within": uri, "next": str(after) if found and after < total else None}

    async def search(self, q, kinds):
        found = rows(await self._tell(table(f"(search library playlist 1 for {quoted(q)})", SONG, 1, 30)))[1]
        return {"track": [song(x) for x in found]}

    async def open(self):
        await asyncio.to_thread(subprocess.run, ["open", "-a", "Music"], capture_output=True, timeout=10)

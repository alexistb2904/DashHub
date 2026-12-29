import os
from urllib.parse import unquote, urlparse

from dashhub.platform.linux import dbus

PREFIX = "org.mpris.MediaPlayer2."
PATH = "/org/mpris/MediaPlayer2"
PLAYER = "org.mpris.MediaPlayer2.Player"
RANK = {"Playing": 0, "Paused": 1}


def _kind(data):
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if b"<svg" in data[:1024]:
        return "image/svg+xml"
    return "image/png"


class Backend:
    def __init__(self, http=None):
        self.http = http
        self.art_cache = (None, None)

    def reset(self):
        pass

    async def _player(self, prefer):
        players = [n for n in await dbus.names() if n.startswith(PREFIX)]
        if not players:
            return None, {}
        prefer = (prefer or "").lower()
        states = []
        for name in players:
            try:
                props = await dbus.get_all(name, PATH, PLAYER)
            except Exception:
                continue
            wanted = bool(prefer) and prefer in name.lower()
            states.append((not wanted, RANK.get(props.get("PlaybackStatus"), 2), "plasma-browser-integration" in name, name, props))
        if not states:
            return None, {}
        _, _, _, name, props = min(states, key=lambda s: s[:3])
        return name, props

    async def read(self, prefer):
        name, props = await self._player(prefer)
        if not name:
            return None
        meta = props.get("Metadata") or {}
        artist = meta.get("xesam:artist") or ""
        if isinstance(artist, list):
            artist = ", ".join(a for a in artist if a)
        try:
            pos = (await dbus.get(name, PATH, PLAYER, "Position")) / 1e6
        except Exception:
            pos = (props.get("Position") or 0) / 1e6
        return {"title": meta.get("xesam:title") or "", "artist": artist, "playing": props.get("PlaybackStatus") == "Playing",
                "pos": max(pos, 0), "dur": (meta.get("mpris:length") or 0) / 1e6, "art": meta.get("mpris:artUrl") or "", "app": name[len(PREFIX):].lower()}

    async def art(self, prefer):
        state = await self.read(prefer)
        url = state and state.get("art")
        if not url:
            return None
        if self.art_cache[0] == url:
            return self.art_cache[1]
        data = None
        parsed = urlparse(url)
        if parsed.scheme == "file":
            path = unquote(parsed.path)
            if os.path.isfile(path) and os.path.getsize(path) < 8_000_000:
                with open(path, "rb") as f:
                    data = f.read()
        elif parsed.scheme in ("http", "https") and self.http is not None:
            async with self.http.get(url) as r:
                if r.status == 200:
                    data = await r.read()
        result = (data, _kind(data)) if data else None
        self.art_cache = (url, result)
        return result

    async def _call(self, prefer, member, signature="", body=()):
        name, props = await self._player(prefer)
        if name:
            await dbus.call(name, PATH, PLAYER, member, signature, body)
        return name, props

    async def toggle(self, prefer):
        await self._call(prefer, "PlayPause")

    async def next(self, prefer):
        await self._call(prefer, "Next")

    async def prev(self, prefer):
        await self._call(prefer, "Previous")

    async def seek(self, prefer, pos):
        name, props = await self._player(prefer)
        if not name:
            return
        target = int(max(float(pos), 0) * 1e6)
        track = (props.get("Metadata") or {}).get("mpris:trackid")
        if track:
            await dbus.call(name, PATH, PLAYER, "SetPosition", "ox", [track, target])
        else:
            current = await dbus.get(name, PATH, PLAYER, "Position")
            await dbus.call(name, PATH, PLAYER, "Seek", "x", [target - int(current)])

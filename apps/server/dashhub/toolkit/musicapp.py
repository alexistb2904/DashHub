"""The base of the extensions that drive a music app of this computer: one player, one library and one search, whatever the app."""
import json
import time
import types

import psutil
from aiohttp import web

from ..dashboard import tiles
from ..api import Plugin, action, button, control, field, player, slider

LOCAL = {"127.0.0.1", "::1"}
PLAYERS = ("media.player", "media.lyrics")
KINDS = ("track", "album", "artist", "playlist")
STALE = 5
REPEAT = {"off": "all", "all": "one", "one": "off"}
STATES = field("state", "shared.music_what_to_do", kind="select", default="toggle", choices=[
    ["toggle", "shared.music_switch"], ["on", "shared.music_turn_on"], ["off", "shared.music_turn_off"]])
CONTROLS = {"shuffle": "shared.music_shuffle", "repeat": "shared.music_repeat", "like": "shared.music_like", "dislike": "shared.music_dislike"}


class AppError(Exception):
    """`problem` ends the key of the message, shared.music_<problem>, which the screens also read."""

    def __init__(self, problem, text=""):
        super().__init__(text or problem)
        self.problem = problem


def processes(*names):
    """The processes of an app, its main one first. Its helpers carry other names or start after it."""
    found = [p for p in psutil.process_iter(["name", "exe", "create_time"]) if (p.info["name"] or "").lower().removesuffix(".exe") in names]
    return sorted(found, key=lambda p: p.info["create_time"] or 0)


def card(uri, kind, name, sub="", art=None, **more):
    return {"uri": uri, "type": kind, "name": name or "", "sub": sub or "", "art": art, **more}


def widgets(pid, views, extra=()):
    names = {"playlists": "shared.music_playlists", "tracks": "shared.music_songs", "albums": "shared.music_albums",
             "artists": "shared.music_artists", "recent": "shared.music_recent", "queue": "shared.music_queue"}
    shown = ["shuffle", "repeat", "like", *extra]
    return [
        player(f"{pid}.player", f"{pid}.player", icon=pid, fields=[
            field("controls", "shared.music_buttons_shown", kind="multi", choices=[[c, CONTROLS[c]] for c in shown], default=shown)],
            may=[f"{pid}.{a}" for a in ("toggle", "next", "prev", "seek", *shown, "connect")]),
        dict(type=f"{pid}.library", label=f"{pid}.library", icon="list", w=8, h=4, may=[f"{pid}.play", f"{pid}.connect"], fields=[
            field("view", "shared.music_show", kind="variant", default=views[0], choices=[[v, names[v]] for v in views]),
            field("layout", "shared.music_layout", kind="variant", default="grid", choices=[
                ["grid", "shared.music_grid"], ["list", "shared.music_list"], ["shelf", "shared.music_shelf"]])]),
        dict(type=f"{pid}.search", label=f"{pid}.search", icon="search", w=8, h=5, may=[f"{pid}.play", f"{pid}.connect"], fields=[]),
    ]


def presets(pid):
    return [slider(f"{pid}.volume", "volume", f"{pid}.volume"),
            button("shared.music_volume_down", "minus", f"{pid}.volume_step", step=-10),
            button("shared.music_volume_up", "plus", f"{pid}.volume_step", step=10)]


def _named(fn, pid):
    """The same action for one extension: its fields and its state carry the id of the extension."""
    out = types.FunctionType(fn.__code__, fn.__globals__, fn.__name__, fn.__defaults__, fn.__closure__)
    out._dh = json.loads(json.dumps(fn._dh).replace("{id}", pid))
    return out


class MusicApp(Plugin):
    opt_in = on_demand = experimental = True
    interval = 2
    extends = ["media.player"]
    app = ""  # the name people know, never translated
    suggested = "playlists"  # the list offered before a search, in the field that asks what to play

    def __init_subclass__(cls, **kw):
        super().__init_subclass__(**kw)
        for name, fn in vars(MusicApp).items():
            if hasattr(fn, "_dh") and name not in vars(cls):
                setattr(cls, name, _named(fn, cls.id))

    # What each app answers in its own way. `read` gives title, artist, album, art, uri, playing, pos, dur, liked, shuffle, repeat, volume
    # and `can`, the names of what works there. A missing `title` means nothing is loaded.
    async def read(self):
        raise NotImplementedError

    async def command(self, name, value=None):
        raise NotImplementedError

    async def play_uri(self, uri, within="", at=0):
        raise NotImplementedError

    async def browse(self, view, page):
        raise AppError("unsupported")

    async def item(self, uri, page):
        raise AppError("unsupported")

    async def search(self, q, kinds):
        raise AppError("unsupported")

    async def open(self):
        raise NotImplementedError

    async def start(self):
        self.now, self.problem, self.rev, self.polled = {}, None, 0, float("-inf")
        self.progress = {"key": None, "pos": 0, "at": 0, "playing": False}

    async def configure(self):
        self.rev += 1
        self.refresh()

    def wanted(self):
        return any(w.get("type") in PLAYERS for w in tiles.every(getattr(self.host, "deck", None)))

    def status(self):
        if self.problem:
            return "warn", self._say(self.problem)
        return "ok", self._say("connected")

    def _say(self, problem):
        return self.t(f"shared.music_{problem}", app=self.app)

    async def _ask(self, call):
        try:
            return await call
        except AppError as e:
            raise AppError(e.problem, self._say(e.problem)) from None

    async def poll(self):
        try:
            self.now, self.problem = await self.read(), None
        except AppError as e:
            self.now, self.problem = {}, e.problem
        self.polled = time.monotonic()
        return self._state()

    def _state(self):
        s, old = self.now, self.progress
        playing, pos, key = bool(s.get("playing")), float(s.get("pos") or 0), (s.get("uri"), s.get("title"))
        expected = old["pos"] + (time.time() - old["at"] if old["playing"] else 0)
        # The screens count the seconds themselves: a position is sent again only once it is off.
        if key != old["key"] or playing != old["playing"] or abs(pos - expected) >= 1.5:
            self.progress = {"key": key, "pos": round(pos, 1), "at": round(time.time(), 2), "playing": playing}
        has = bool(s.get("title"))
        return {"connected": self.problem is None, "problem": self.problem, "playing": playing if self.problem is None else None,
                "track": s.get("title") or None, "artist": s.get("artist") or None, "album": s.get("album") or None, "art": s.get("art"),
                "pos": self.progress["pos"] if has else None, "at": self.progress["at"] if has else None, "dur": s.get("dur") if has else None,
                "uri": s.get("uri"), "liked": s.get("liked"), "shuffle": s.get("shuffle"), "repeat": s.get("repeat"), "volume": s.get("volume"),
                "can": sorted(s.get("can") or ()), "rev": self.rev}

    async def _fresh(self):
        """The app is only read while a screen shows it: a hotkey or an automation reads it first."""
        if time.monotonic() - self.polled > STALE:
            self.publish(await self.poll())

    async def _do(self, name, value=None, **now):
        await self._fresh()
        if self.problem:
            raise AppError(self.problem, self._say(self.problem))
        if name not in ("play", "pause", "next", "prev") and name not in (self.now.get("can") or ()):
            raise AppError("unsupported", self._say("unsupported"))
        await self._ask(self.command(name, value))
        self.now.update(now)
        self.publish(self._state())
        self.refresh()

    def routes(self):
        return [("GET", "browse", self._browse), ("GET", "item", self._item), ("GET", "search", self._search), ("GET", "find", self._find)]

    async def _answer(self, req, call):
        # Browsing is for the screens that can act on it: the PC, a Cast screen or an allowed device that controls.
        if (req.get("role") or ("admin" if req.remote in LOCAL else "none")) not in ("admin", "control"):
            call.close()
            raise web.HTTPForbidden()
        try:
            return web.json_response(await self._ask(call))
        except AppError as e:
            return web.json_response({"error": str(e), "problem": e.problem}, status=503)

    async def _browse(self, req):
        return await self._answer(req, self.browse(req.query.get("view", ""), req.query.get("page", "")))

    async def _item(self, req):
        return await self._answer(req, self.item(req.query.get("uri", ""), req.query.get("page", "")))

    async def _search(self, req):
        async def found(q):
            return {"groups": await self.search(q, KINDS) if q else {}}

        return await self._answer(req, found(req.query.get("q", "").strip()[:200]))

    async def _find(self, req):
        """The choices of the field that asks what to play: what the app suggests, then the search."""
        async def found(q):
            if q:
                kinds = [k for k in KINDS if k in req.query.get("kinds", ",".join(KINDS)).split(",")]
                groups = await self.search(q, kinds)
                rows = [c for k in kinds for c in groups.get(k, [])[:6]]
            else:
                rows = (await self.browse(self.suggested, ""))["items"]
            return [{"value": c["uri"], "label": " · ".join(x for x in (c["name"], c["sub"]) if x), "icon": "list" if c["type"] == "playlist" else "music"}
                    for c in rows]

        return await self._answer(req, found(req.query.get("q", "").strip()[:200]))

    @action("play", "shared.music_play_something", icon="play", fields=[
        field("uri", "shared.music_what_to_play", kind="remote", custom=True, url="/p/{id}/find?q={query}", help="shared.music_what_to_play_help")])
    async def play(self, uri="", within="", at=0):
        if not uri:
            raise ValueError(self._say("pick_something"))
        await self._fresh()
        await self._ask(self.play_uri(str(uri).strip(), str(within or ""), int(at or 0)))
        self.refresh()

    # Sent by the lists of the screens, never asked in the editor.
    play._dh["legacy"] = ["within", "at"]

    @action("toggle", "shared.player_play_or_pause", icon="play", icon_on="pause", active="{id}.playing", short="shared.player_play_or_pause")
    async def toggle(self):
        await self._fresh()
        playing = bool(self.now.get("playing"))
        await self._do("pause" if playing else "play", playing=not playing)

    @action("pause", "shared.player_pause", icon="pause")
    async def pause(self):
        await self._do("pause", playing=False)

    @action("resume", "shared.player_play", icon="play")
    async def resume(self):
        await self._do("play", playing=True)

    @action("next", "shared.player_next_track", icon="next")
    async def next(self):
        await self._do("next")

    @action("prev", "shared.player_previous_track", icon="prev")
    async def prev(self):
        await self._do("prev")

    @action("seek", "shared.music_go_to_a_position", icon="clock", fields=[field("pos", "shared.music_position_in_seconds", kind="number", default=0)])
    async def seek(self, pos=0):
        pos = max(float(pos), 0)
        await self._do("seek", pos, pos=pos)

    @action("like", "shared.music_like_or_unlike", icon="heart", short="shared.music_like", active="{id}.liked", fields=[STATES])
    async def like(self, state="toggle"):
        await self._fresh()
        on = not self.now.get("liked") if state == "toggle" else state == "on"
        await self._do("like", on, liked=on)

    @action("shuffle", "shared.music_shuffle_on_or_off", icon="shuffle", short="shared.music_shuffle", active="{id}.shuffle", fields=[STATES])
    async def shuffle(self, state="toggle"):
        await self._fresh()
        on = not self.now.get("shuffle") if state == "toggle" else state == "on"
        await self._do("shuffle", on, shuffle=on)

    @action("repeat", "shared.music_change_repeat", icon="repeat", short="shared.music_repeat", fields=[
        field("state", "shared.music_what_to_do", kind="select", default="cycle", choices=[
            ["cycle", "shared.music_next_mode"], ["off", "shared.music_repeat_off"], ["all", "shared.music_repeat_all"], ["one", "shared.music_repeat_one"]])])
    async def repeat(self, state="cycle"):
        await self._fresh()
        mode = state if state in REPEAT else REPEAT.get(self.now.get("repeat"), "all")
        await self._do("repeat", mode, repeat=mode)

    @action("volume_step", "shared.music_volume_up_or_down", icon="volume", fields=[field("step", "shared.music_step_in_percent", kind="number", default=10)])
    async def volume_step(self, step=10):
        await self._fresh()
        await self.volume((self.now.get("volume") or 0) + float(step) / 100)

    @action("connect", "shared.music_connect", icon="plug", hidden=True)
    async def connect(self):
        await self._ask(self.open())
        self.refresh()

    @control("volume", "{id}.volume", icon="volume", value="{id}.volume")
    async def volume(self, value):
        value = min(1.0, max(0.0, float(value)))
        await self._do("volume", value, volume=value)

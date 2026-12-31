"""The stream of each open screen: its pages, the readings, the notifications, the sounds."""
import asyncio
import json
import time

from urllib.parse import urlsplit

from aiohttp import web

from ..core.paths import WEB
from ..dashboard import deck, tiles
from ..displays import devices
from ..displays.cast import shown
from ..extensions.usage import EDITORS
from ..media.audio import ALL
from .base import CLOCK_SYNC_INTERVAL, LOCAL, NO_CACHE, _device, _host, _sse, lens, screen_of

routes = web.RouteTableDef()


MAX_SOURCES = 8


class ScreenQueue(asyncio.Queue):
    """What a screen has yet to receive. Readings that wait join in one message, so a screen that stopped reading
    (asleep, out of Wi-Fi) holds the last ones and not every one since."""

    def __init__(self):
        super().__init__()
        self.hearing = {}

    def listen(self, audio, *sources):
        """The sound comes with everything else: a browser opens six connections to an address in all its windows, and a stream
        of its own per page left none for the rest. A source is "" for the measures behind the lyrics, or what a spectrum is made from."""
        self.keep(sources)
        for source in sources:
            if source not in self.hearing:
                self.hearing[source] = asyncio.create_task(self._hear(audio, source))

    def keep(self, sources):
        for source in [s for s in self.hearing if s not in sources]:
            self.hearing.pop(source).cancel()

    async def _hear(self, audio, source):
        async with audio.of(source).listen("spectrum") if source else audio.listen() as frames:
            while (frame := await frames.get()) is not None:
                self.put_nowait(("spectrum", [source, *frame]) if source else ("audio", frame))

    def _put(self, item):
        if item[0] in ("audio", "spectrum"):
            # In the place of the one that waits: always last, it would keep the readings around it from joining.
            for i, waiting in enumerate(self._queue):
                if waiting[0] == item[0] and (item[0] == "audio" or waiting[1][0] == item[1][0]):
                    self._queue[i] = item
                    return
        if item[0] == "state" and self._queue and self._queue[-1][0] == "state":
            self._queue[-1] = ("state", {**self._queue[-1][1], **item[1]})
        else:
            super()._put(item)


# Long lists where one entry moves at a time. A screen that says it keeps them gets, for each entry it has, only its place.
LONG_LISTS = {"agents": "sessions"}
_marked = {}


def _marks(key, items):
    """By their text: an extension may complete an entry in place, and it would then equal itself. Every screen is given the same list."""
    if _marked.get(key, (None,))[0] is not items:
        _marked[key] = items, [hash(json.dumps(item, ensure_ascii=False)) for item in items]
    return _marked[key][1]


def _only_changed(state, known):
    out, long = state, []
    for key, field in LONG_LISTS.items():
        if key not in state:
            continue
        before, items = known.pop(key, {}), (state[key] or {}).get(field)
        if not items:
            _marked.pop(key, None)
            continue
        marks = _marks(key, items)
        known[key] = {mark: i for i, mark in enumerate(marks)}
        out = {**out, key: {**state[key], field: [before.get(mark, item) for mark, item in zip(marks, items)]}}
        long.append([key, field])
    return {**out, "~": long} if long else out


@routes.get("/api/events")
async def events(req):
    host, settings, viewers = _host(req), req.app["settings"], req.app["viewers"]
    resp = web.StreamResponse(headers={"Content-Type": "text/event-stream", **NO_CACHE})
    await resp.prepare(req)
    queue = ScreenQueue()
    queue.ip, queue.tab, queue.hidden = req.remote, req.query.get("tab"), False
    queue.token = req.cookies.get(devices.screen_cookie(settings))
    path = urlsplit(req.headers.get("Referer", "")).path
    queue.editing, queue.locked = path.startswith(EDITORS), False
    queue.screen = None if queue.editing or path == "/desktop" else "pc" if req.remote in LOCAL else req.remote
    device = _device(req)
    mirror, hub = host.mirror, getattr(host, "hub", None)
    wants_server = req.query.get("deck") == "server" and req["role"] == "admin" and host.mirror is not None
    # On a server: the linked PC whose pages this screen shows now, with its readings in place of the server's.
    source, machine, sent = None, None, set()
    known = {} if req.query.get("kept") else None

    def deck_now():
        nonlocal source, machine
        # The editor of a linked PC edits this PC's pages, or the server's with ?deck=server. A screen gets the pages chosen for it.
        # An explicit ?deck decides, whatever the Referer says: a stream on the wrong deck would save over the other one.
        if wants_server:
            # Never this PC's deck in their place: saved, it would replace the server's. The editor waits for them.
            return mirror.editor_deck() if mirror and mirror.on else None
        mine = req["role"] == "admin" and (queue.editing or req.query.get("deck") == "pc")
        source = None if mine or hub is None else hub.source_of(device)
        machine = hub.shown[source]["machine"] if source else None
        return hub.shown[source]["deck"] if source else host.deck if mine else host.deck_for(device)

    def screen_name():
        """What this screen is called in the layouts of the pages it shows, which another machine may keep."""
        name = devices.layout_name(req.app, req.remote)
        if source:
            return f"server/{name}"
        return f"{mirror.client.config.get('id')}/{name}" if wants_server or (mirror and mirror.serves(device)) else name

    def state_now(see, commands):
        return hub.page_readings(source, see == "view" or not commands) if source else host.visible(host.state, see, commands)

    def own_timing(data):
        """The lyrics timing of the other screens goes no further than the editor: it holds their names."""
        lead = data.get("media_lead")
        if req["role"] == "admin" or not lead or not lead.get("screens"):
            return data
        names = {screen_name(), screen_name().rpartition("/")[2]}
        return {**data, "media_lead": {**lead, "screens": {k: v for k, v in lead["screens"].items() if k in names}}}

    def state_event(data):
        data = own_timing(data)
        return _sse("state", data if known is None else _only_changed(data, known))

    def rev_now():
        return deck.revision(mirror.server_deck if wants_server else host.deck)
    host.clients.add(queue)
    _viewers_changed(req.app)
    viewers[req.remote] = viewers.get(req.remote, 0) + 1
    cast = _cast_of(req)
    req.app["shown"][req.remote] = shown(req.query) if cast is None else cast["show"]
    host.kick()
    if host.usage.scans:
        # The author of an extension only reloads the page after changing its widget.js.
        host.usage.changed()
    try:
        await resp.write(_sse("time", time.time()))
        loop = asyncio.get_running_loop()
        next_sync = loop.time() + CLOCK_SYNC_INTERVAL
        index = WEB / "index.html"
        await resp.write(_sse("build", index.stat().st_mtime if index.exists() else 0))
        if req.remote in LOCAL and (desktop := req.app.get("desktop")):
            await resp.write(_sse("desktop", desktop.shared()))
        first = deck_now()
        now = state_now(req["see"], req["commands"])
        sent = set(now)
        await resp.write((_sse("deck", _screen_deck(first, req["role"], req, rev_now(), machine, screen_name())) if first is not None else b"") + state_event(now))
        held = None
        while True:
            delay = next_sync - loop.time()
            if held:
                (event, data), held = held, None
            elif delay > 0:
                try:
                    event, data = await asyncio.wait_for(queue.get(), delay)
                except asyncio.TimeoutError:
                    continue
            else:
                event, data = "time", time.time()
                next_sync = loop.time() + CLOCK_SYNC_INTERVAL
            # After a tap several extensions report at once: one message, so the screen redraws once.
            while event == "state" and not queue.empty():
                held = queue.get_nowait()
                if held[0] != "state":
                    break
                data, held = {**data, **held[1]}, None
            if event == "time" and "known" in req.app:
                req.app["known"].refresh(queue.token)
            see, commands = lens(settings, req.remote)
            if event is None or see == "none" or not _session_alive(req):
                break
            if event in ("deck", "manifest") and req["role"] != "admin":
                queue.keep({"", ALL, *_named_sources(host)})
            if event == "deck":
                was = source
                if (data := deck_now()) is None:
                    continue
                if source != was:
                    now = state_now(see, commands)
                    await resp.write(state_event({**dict.fromkeys(sent - now.keys()), **now}))
                    sent = set(now)
            elif event == "shown":
                if data[0] != source:
                    continue
                event, data = "state", data[2] if see == "view" or not commands else data[1]
            elif event == "state":
                if source:
                    continue
                data = host.visible(data, see, commands)
            visible = (_screen_deck(data, see, req, rev_now(), machine, screen_name()) if event == "deck" else host.notice(data, commands) if event == "notify" else data)
            if event == "state":
                sent |= visible.keys()
            if visible or event != "state":
                await resp.write(state_event(visible) if event == "state" else _sse(event, visible))
    except (ConnectionResetError, asyncio.CancelledError):
        pass
    finally:
        queue.listen(None)
        host.clients.discard(queue)
        _viewers_changed(req.app)
        viewers[req.remote] -= 1
        if not viewers[req.remote]:
            del viewers[req.remote]
            req.app["shown"].pop(req.remote, None)
    return resp


def _viewers_changed(app):
    if "link_hub" in app:
        app["link_hub"].tell_watched()
    elif "link_client" in app:
        app["link_client"].viewers_changed()


def _session_alive(req):
    token = req.get("session")
    return token is None or req.app["admin_auth"].session(token)


def _activity_shared(req):
    host = _host(req)
    plugin = host.plugins.get("activity")
    return bool(plugin and host.enabled(plugin) and plugin.screen_access(req) == "full")


def _machines(req):
    host = _host(req)
    if not host.me:
        return None
    return {"me": host.me, "auto": host.auto_of(_device(req)), "bound": sorted(host.bound())}


def _screen_deck(cfg, role, req, rev=None, machine=None, name=None):
    """A screen only needs the result of an API request: its headers and body may hold a key, so only the PC sees them."""
    machine = machine or _machines(req)
    if role == "admin":
        return {**cfg, **({"machine": machine} if machine else {}), "layout_key": name, "rev": rev}
    out = dict(cfg, **({"machine": machine} if machine else {}), layout_key=name)
    out.pop("desktop", None)
    if cfg.get("apis"):
        out["apis"] = deck.public_apis(cfg)
    from ..dashboard.profiles import activity_share

    shared = _activity_shared(req)
    out["pages"] = [{**deck.only_layouts(page, lambda key: key.rpartition("@")[0] == name), "widgets": [activity_share(w, shared=shared) for w in page["widgets"]]} for page in cfg.get("pages", [])]
    screen = screen_of(req.app["settings"], req.remote) or {}
    out["screen"] = {k: screen[k] for k in ("side", "size", "bar", "show", "saver", "hide_profiles") if screen.get(k)}
    if _cast_of(req):
        out["screen"]["cast"] = True
    return out


def _cast_of(req):
    return next((c for c in req.app["settings"]["casts"] if c["ip"] == req.remote), None)


def _named_sources(host):
    if "visualizer" not in host.running:
        return
    mirror = getattr(host, "mirror", None)
    for pages in (host.deck, mirror and mirror.server_deck):
        for widget in tiles.every(pages):
            for source in widget.get("sources") or [] if str(widget.get("type")).startswith("visualizer.") else []:
                if isinstance(source, dict) and source.get("value") and source.get("on") is not False:
                    value = str(source["value"])
                    yield value if value == ALL or value.startswith(("app:", "output:", "input:")) else f"app:{value}"


@routes.post("/api/audio")
async def audio_events(req):
    """A page that shows lyrics or a visualizer asks for the sound measures, and says when it no longer needs them."""
    body = await req.json()
    if not isinstance(body, dict):
        raise web.HTTPBadRequest()
    asked = body.get("spectrum") if isinstance(body.get("spectrum"), list) else []
    # A screen only hears what a widget names: listening to a microphone is the choice of whoever edits the pages.
    allowed = {str(s) for s in asked} if req.get("role") == "admin" else {ALL, *_named_sources(_host(req))}
    sources = [s for s in dict.fromkeys(map(str, asked)) if s in allowed][:MAX_SOURCES]
    for queue in _host(req).clients:
        if body.get("tab") and getattr(queue, "tab", None) == body["tab"] and queue.ip == req.remote:
            queue.listen(_host(req).audio, *([""] if body.get("on") is True else []), *sources)
    return web.json_response({"ok": True})

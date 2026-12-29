"""Builds the web app, with the routes of the screens, and runs it. The other routes are in routes/."""
import asyncio
import json
import base64
import binascii
import contextlib
import os
import platform
import sys
import threading
import time
from collections import deque

from urllib.parse import urlencode, urlsplit

from aiohttp import web

from .dashboard import deck
from .displays import devices, display_failover, screens
from .core import feedback, i18n
from .platform import overlay, power
from .media import photos
from .mobile.android import AndroidBridge
from .displays.old_tablets import OldTablets
from .automation.automations import Automations
from .mobile.beacon import Beacon
from .displays.cast import shown
from .mobile.bluetooth import Bluetooth
from .mobile.companion import Companions
from .platform.desktop import Desktop
from .extensions.host import PIN_ANSWERS, Host, plain
from .mobile.hotspot import Hotspot
from .extensions.market import app_version
from .stream_deck.streamdeck import StreamDecks
from .core.updates import ServerUpdates, Updates
from .extensions.usage import EDITORS
from .core.paths import DATA, ICONS, PLUGINS, WEB, free_port, load_settings, offered, raw_settings, save_settings, server_ports
from .mobile.phones import Phones
from .routes import TABLES
from .routes.base import LOCAL, RESTART, EXT_TYPES, NO_CACHE, CLOCK_SYNC_INTERVAL, access, display_peer, follow_names, guard, lens, screen_of, _device, _host, _widget, _sse, _announce
from .routes.companion import publish_phones
from .routes.editor import sharpen_icons
from .routes.extensions import _extension_updates
from .routes.preferences import _keepers, follow_addresses, set_casting

routes = web.RouteTableDef()
BIND = os.environ.get("DASHHUB_BIND", "0.0.0.0")


@routes.get("/")
async def hub_page(req):
    # The owner opening the screen page on this PC before setup lands in the assistant. Screens, frames (the assistant's own
    # preview) and other devices always get the page, and any query keeps it too.
    if (req.remote in LOCAL and not req.query and req.headers.get("Sec-Fetch-Dest") == "document"
            and not req.app["settings"].get("_server") and not raw_settings()["onboarded"]):
        raise web.HTTPFound("/setup", headers=NO_CACHE)
    return web.FileResponse(WEB / "index.html", headers=NO_CACHE)


# The colour of DESIGN.md's ground: the status bar and the splash screen of a screen added to a home screen.
APP_GROUND = "#08070d"


def app_manifest(query):
    pinned = {kind: query[kind] for kind in ("profile", "pages") if query.get(kind)}
    start = "/" + ("?" + urlencode(pinned, safe=",") if pinned else "")
    icons = [{"src": "/app-icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
             {"src": "/app-icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
             {"src": "/app-icons/maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]
    return {"id": start, "name": "DashHub", "short_name": "DashHub", "lang": i18n.current(), "start_url": start, "scope": "/",
            "display": "fullscreen", "display_override": ["fullscreen", "standalone"], "orientation": "any",
            "theme_color": APP_GROUND, "background_color": APP_GROUND, "icons": icons}


@routes.get("/manifest.webmanifest")
async def web_app_manifest(req):
    return web.json_response(app_manifest(req.query), content_type="application/manifest+json", headers=NO_CACHE)


def _shell_file(name):
    async def handler(_):
        path = WEB / name
        if not path.is_file():
            raise web.HTTPNotFound()
        return web.FileResponse(path, headers=NO_CACHE)
    return handler


# Only registered where the browser allows it (localhost, or HTTPS): it shows offline.html when the PC can't be reached.
routes.get("/sw.js")(_shell_file("sw.js"))
routes.get("/offline.html")(_shell_file("offline.html"))


class ScreenQueue(asyncio.Queue):
    """What a screen has yet to receive. Readings that wait join in one message, so a screen that stopped reading
    (asleep, out of Wi-Fi) holds the last ones and not every one since."""

    hearing = None

    def listen(self, audio):
        """The sound comes with everything else: a browser opens six connections to an address in all its windows, and a stream
        of its own per page left none for the rest."""
        if self.hearing:
            self.hearing.cancel()
        self.hearing = asyncio.create_task(self._hear(audio)) if audio else None

    async def _hear(self, audio):
        async with audio.listen() as frames:
            while (frame := await frames.get()) is not None:
                self.put_nowait(("audio", frame))

    def _put(self, item):
        if item[0] == "audio":
            # In the place of the one that waits: always last, it would keep the readings around it from joining.
            for i, waiting in enumerate(self._queue):
                if waiting[0] == "audio":
                    self._queue[i] = item
                    return
        if item[0] == "state" and self._queue and self._queue[-1][0] == "state":
            self._queue[-1] = ("state", {**self._queue[-1][1], **item[1]})
        else:
            super()._put(item)


# Long lists where one entry moves at a time. A screen that says it keeps them gets, for each entry it has, only its place.
LONG_LISTS = {"agents": "sessions"}


def _only_changed(state, known):
    out, long = state, []
    for key, field in LONG_LISTS.items():
        if key not in state:
            continue
        before, items = known.pop(key, {}), (state[key] or {}).get(field)
        if not items:
            continue
        # By their text: an extension may complete an entry in place, and it would then equal itself.
        marks = [hash(json.dumps(item, ensure_ascii=False)) for item in items]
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
    queue.editing = urlsplit(req.headers.get("Referer", "")).path.startswith(EDITORS)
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
    req.app["shown"][req.remote] = shown(req.query)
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
            await resp.write(_sse("desktop", desktop.options))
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
        out["apis"] = [{k: src[k] for k in ("id", "name", "every", "open", "enabled") if k in src} for src in cfg["apis"]]
    from .dashboard.profiles import activity_share

    shared = _activity_shared(req)
    out["pages"] = [{**deck.only_layouts(page, lambda key: key.rpartition("@")[0] == name), "widgets": [activity_share(w, shared=shared) for w in page["widgets"]]} for page in cfg.get("pages", [])]
    screen = screen_of(req.app["settings"], req.remote) or {}
    out["screen"] = {k: screen[k] for k in ("side", "size", "bar", "show", "saver") if screen.get(k)}
    return out


@routes.post("/api/audio")
async def audio_events(req):
    """A page that shows lyrics asks for the sound measures, and says when it no longer needs them."""
    body = await req.json()
    if not isinstance(body, dict):
        raise web.HTTPBadRequest()
    for queue in _host(req).clients:
        if body.get("tab") and getattr(queue, "tab", None) == body["tab"] and queue.ip == req.remote:
            queue.listen(_host(req).audio if body.get("on") is True else None)
    return web.json_response({"ok": True})


@routes.post("/api/feeds/open")
async def feeds_open(req):
    feeds = _host(req).plugins.get("api")
    body = await req.json()
    if feeds and _host(req).enabled(feeds) and isinstance(body, dict):
        feeds.opened_page(str(body.get("page", "")))
    return web.json_response({"ok": True})


@routes.post("/api/admin/feeds/test")
async def feeds_test(req):
    from .builtin.feeds import explain, shape

    feeds, source = _host(req).plugins["api"], await req.json()
    if not isinstance(source, dict) or not str(source.get("url", "")).strip():
        raise web.HTTPBadRequest(text=i18n.t("core.api_needs_a_url"))
    try:
        answer = await feeds.request(source)
    except Exception as e:
        return web.json_response({"ok": False, "error": explain(e)})
    try:
        value, error = await asyncio.to_thread(shape, answer["data"], source, feeds.limits()), None
    except Exception as e:
        value, error = None, explain(e)
    return web.json_response({"ok": answer["status"] < 400 and error is None, "status": answer["status"], "ms": answer["ms"],
                              "error": error, "value": value, "data": answer["data"] if answer["size"] <= 400_000 else None,
                              "raw": answer["text"][:20_000], "size": answer["size"], "headers": answer["headers"]})


@routes.post("/api/admin/feeds/shape")
async def feeds_shape(req):
    from .builtin.feeds import explain, shape

    body = await req.json()
    if not isinstance(body, dict) or not isinstance(body.get("source"), dict):
        raise web.HTTPBadRequest()
    try:
        limit = _host(req).plugins["api"].limits()
        return web.json_response({"ok": True, "value": await asyncio.to_thread(shape, body.get("data"), body["source"], limit)})
    except Exception as e:
        return web.json_response({"ok": False, "error": explain(e)})


@routes.get(display_failover.READY_PATH, allow_head=False)
async def display_ready(req):
    # The guard verifies the requesting Origin and the screen before this read-only route.
    return web.Response(text=display_failover.READY_MARKER, headers={
        "Access-Control-Allow-Origin": req.headers["Origin"], "Vary": "Origin", "Cache-Control": "no-store",
    })


@routes.get("/api/ping")
async def ping(_):
    return web.Response(text="ok", headers=NO_CACHE)


def _deck_summary(cfg):
    if not isinstance(cfg, dict):
        return None
    pages = [{"id": p["id"], "name": p.get("name") or ""} for p in cfg.get("pages") or []
             if isinstance(p, dict) and isinstance(p.get("id"), str) and p.get("target") != "streamdeck"]
    profiles = [{"id": p["id"], "name": p.get("name") or "", "icon": p.get("icon") or "layers",
                 "pages": [x for x in p.get("pages") or [] if isinstance(x, str)]}
                for p in cfg.get("profiles") or [] if isinstance(p, dict) and isinstance(p.get("id"), str)]
    return {"pages": pages, "profiles": profiles}


@routes.get("/api/manifest")
async def manifest(req):
    role = access(req.app["settings"], req.remote)
    hosting = "server" if req.app["settings"].get("_server") else "local"
    host = _host(req)
    client = req.app.get("link_client")
    link = None
    if role == "admin" and client is not None and client.linked:
        mirror = host.mirror
        link = {"server": client.server_name(), "status": client.status, "shown": bool(mirror and mirror.on),
                "edit": bool(mirror and mirror.editable), "pages": client.config["pages"], "screens": dict(client.config["screens"]),
                "decks": {"pc": _deck_summary(host.deck), "server": _deck_summary(mirror.server_deck if mirror and mirror.on else None)}}
    out = {**host.manifest(admin=role == "admin"), "access": role, "hosting": hosting, "link": link}
    if role in ("view", "control") and (peer := display_peer(req.app["settings"], req.remote)):
        out["display_failover"] = peer
    if cid := _source(req):
        out["plugins"] = host.hub.page_plugins(cid)
    mirror = host.mirror
    if mirror and mirror.on and (mirror.serves(_device(req)) or (role == "admin" and req.query.get("deck") == "server")):
        # Kept apart from the entries: this PC's own pages must not look for these extensions under another PC's name.
        out["server_machines"] = mirror.offers
    return web.json_response(out)


def _source(req):
    """The linked PC whose pages this screen of the server shows now, None for the server's own. Never in an editor."""
    hub = getattr(_host(req), "hub", None)
    if hub is None or urlsplit(req.headers.get("Referer", "")).path.startswith(EDITORS):
        return None
    return hub.source_of(_device(req))


async def _asked(req, op, body=False, **more):
    """A screen of the server that shows a linked PC's pages: that PC answers, as it does for its own screens. None otherwise."""
    cid = _source(req)
    if not cid:
        return None
    hub, device = _host(req).hub, _device(req)
    if body:
        more["body"] = await req.json()
    answer = await hub.screen(cid, device, {"op": op, "wid": req.match_info["wid"], "by": req.headers.get("X-DashHub-By"), **more})
    name = (hub.clients.get(cid) or {}).get("name") or "PC"
    if answer is None:
        errors = [i18n.t("core.pc_did_not_answer", name=name)]
    elif answer.get("refused"):
        raise web.HTTPForbidden(text=i18n.t("core.device_may_not_control", device=hub.device_name(device), name=name))
    elif answer.get("missing"):
        raise web.HTTPNotFound()
    else:
        errors = [str(e)[:300] for e in answer.get("errors") or []]
    if op != "control":
        pin = (answer or {}).get("pin")
        return web.json_response({"client": [c for c in (answer or {}).get("client") or [] if isinstance(c, dict)], "errors": errors,
                                  **({"pin": pin} if pin in PIN_ANSWERS else {})})
    if errors:
        raise web.HTTPBadRequest(text=errors[0])
    return web.json_response({"ok": True})


def _acting(req, widget=None):
    device = _device(req)
    devices.acting.set(device)
    if widget is not None:
        host = _host(req)
        devices.pinned.set(host.pinned_of(widget, device))
        devices.aim.set(devices.pinned.get() or host.auto_of(device, req.headers.get("X-DashHub-By")))


@routes.post("/api/screen")
async def screen_report(req):
    host, device = _host(req), _device(req)
    cid = _source(req)
    cfg = ((host.hub.shown.get(cid) or {}).get("deck") if cid else host.deck_for(device)) or {}
    try:
        body = await req.json()
        entry = screens.clean(body, cfg)
    except ValueError:
        raise web.HTTPBadRequest() from None
    from .routes.device_names import known_names

    if device == devices.DESKTOP:
        page = next((p for p in (host.deck.get("desktop") or {}).get("pages", ()) if p["id"] == body.get("page")), None)
        if page:
            entry.update(page=page["id"], page_name=page["name"], desktop=True)
            screens.report(host, req.app["screens_seen"], screens.DESKTOP + page["id"], f"desktop {page['name']}", entry)
        host.page_hidden(body.get("tab"), req.remote, body.get("unseen") is True)
        return web.json_response({"ok": True})
    name = known_names(req.app, [req.remote]).get(req.remote) if device else "this_pc"
    screens.report(host, req.app["screens_seen"], device or "pc", name or device, entry)
    req.app["sizes"].learn(devices.layout_name(req.app, req.remote), body.get("size"))
    host.page_hidden(body.get("tab"), req.remote, body.get("unseen") is True)
    return web.json_response({"ok": True})


@routes.get("/api/gallery/{wid}")
async def gallery(req):
    """The photos of a gallery that shows a folder, from the machine whose pages hold it."""
    host, wid, device = _host(req), req.match_info["wid"], _device(req)
    names = None
    with contextlib.suppress(ConnectionError, TimeoutError):
        if cid := _source(req):
            names = ((await host.hub.screen(cid, device, {"op": "gallery", "wid": wid})) or {}).get("photos")
        elif host.mirror and (host.mirror.serves(device) or (req.query.get("deck") == "server" and req["role"] == "admin")):
            names = await host.mirror.gallery(wid)
        elif (widget := deck.find(host.deck, wid)) and (roots := photos.folders({"pages": [{"widgets": [widget]}]})):
            names = list(await asyncio.to_thread(photos.scan, roots.pop()))
    if not isinstance(names, list):
        raise web.HTTPNotFound()
    return web.json_response({"photos": [n for n in names if isinstance(n, str) and photos.FOLDER_NAME.fullmatch(n)][:photos.MAX_FOLDER]},
                             headers=NO_CACHE)


@routes.post("/api/press/{wid}")
async def press(req):
    gesture = req.query.get("gesture") or ("hold" if req.query.get("hold") else "tap")
    only = req.query.get("only", "")
    pin = value = None
    with contextlib.suppress(ValueError):
        body = await req.json()
        pin, value = (body.get("pin"), body.get("value")) if isinstance(body, dict) else (None, None)
    if away := await _asked(req, "press", gesture=gesture, only=int(only) if only.isdigit() else 0, pin=pin, value=value):
        return away
    host, widget = _host(req), _widget(req)
    _acting(req, widget)
    return web.json_response(await host.press(widget, gesture, int(only) if only.isdigit() else 0, pin, value))


@routes.post("/api/sound/{wid}")
async def page_sound(req):
    """The sound of a Custom HTML page, for the output its owner chose. An empty body stops it."""
    # shortcut: a server's screen that shows a linked PC's pages plays them itself; relay the samples if that PC must.
    if _source(req):
        raise web.HTTPNotFound()
    host, wid, pcm = _host(req), req.match_info["wid"], await req.read()
    if not pcm:
        host.plugins["sound"].stop_page(wid)
        return web.json_response({"ok": True})
    widget = _widget(req)
    if widget.get("type") != "html" or widget.get("review"):
        raise web.HTTPForbidden()
    try:
        rate, volume = int(req.query["rate"]), float(req.query["volume"])
    except (KeyError, ValueError):
        raise web.HTTPBadRequest() from None
    if len(pcm) % 2 or not 8000 <= rate <= 96000 or not 0 <= volume <= 1:
        raise web.HTTPBadRequest()
    try:
        await host.plugins["sound"].play_page(wid, widget.get("soundWhere") or "screens", pcm, rate, req.query.get("loop") == "1", volume)
    except (OSError, RuntimeError, ValueError) as e:
        raise web.HTTPBadRequest(text=plain(e, "sound.play")) from None
    return web.json_response({"ok": True})


@routes.post("/api/control/{wid}")
async def control(req):
    hold = req.query.get("hold") == "1"
    if away := await _asked(req, "control", body=True, hold=hold):
        return away
    host, widget = _host(req), _widget(req)
    _acting(req, widget)
    if widget.get("review"):
        raise web.HTTPForbidden()
    wid = widget.get("id")
    if hold:
        widget = deck.hold_slider(widget)
    widget = deck.with_others(host.deck_for(_device(req)), wid, widget)
    mirrored = host.mirror and host.mirror.on and widget.get("control") in host.mirror.controls
    if widget.get("control") not in host.controls and not mirrored and not host.aimed(widget.get("control")):
        raise web.HTTPNotFound()
    try:
        await host.set_control(widget, (await req.json())["value"])
    except (OSError, RuntimeError) as e:
        said = plain(e, widget.get("control"))
        raise web.HTTPBadRequest(text=said[:1].upper() + said[1:]) from None
    return web.json_response({"ok": True})


@routes.post("/api/tap/{wid}")
async def tap(req):
    host = _host(req)
    _acting(req)
    # A notification's tap comes here too: its id names what the plugin attached, never a widget.
    attached = host.taps.get(req.match_info["wid"])
    if attached:
        return web.json_response(await host.run(attached))
    if away := await _asked(req, "tap"):
        return away
    widget = _widget(req)
    _acting(req, widget)
    aimed = host.aimed(widget.get("control"))
    entry = (aimed and not aimed[1] and host.controls.get(aimed[0])) or host.controls.get(widget.get("control"))
    if not entry or not entry[0].get("tap"):
        raise web.HTTPNotFound()
    if widget.get("review"):
        raise web.HTTPForbidden()
    return web.json_response(await host.run([{**widget, "do": entry[0]["tap"]}]))


@routes.post("/api/do/{wid}")
async def widget_do(req):
    if away := await _asked(req, "do", body=True):
        return away
    host, widget = _host(req), _widget(req)
    _acting(req, widget)
    body = await req.json()
    if not host.widget_may(widget, body.get("do", "")):
        raise web.HTTPForbidden()
    return web.json_response(await host.run([body]))


@routes.get("/ext/{pid}/{file}")
async def extension_file(req):
    host = _host(req)
    pid, name = req.match_info["pid"], os.path.basename(req.match_info["file"])
    plugin = host.plugins.get(pid)
    # DashHub's own code can be read while its extension is off: the catalogue draws a page before anything is turned on.
    shown = plugin and (host.enabled(plugin) or (host.mirror and host.mirror.shows(plugin)) or (plugin.folder and plugin.folder.parent == PLUGINS))
    offer = None if shown else host.relayed().get(pid)
    folder = (PLUGINS / "_shared" if pid == "_shared" else plugin.folder if shown
              else host.relay_folder(pid, offer) if offer is not None else host.hub.page_folder(pid) if getattr(host, "hub", None) else None)
    if not folder or os.path.splitext(name)[1] not in EXT_TYPES:
        raise web.HTTPNotFound()
    path = folder / name
    if not path.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(path, headers=NO_CACHE)


RELAYED_IMAGES = {"image/png", "image/jpeg", "image/webp", "image/gif"}
SAFE_HEADERS = {"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox"}
RELAYED_HEADERS = {**SAFE_HEADERS, "Cache-Control": "private, max-age=60"}


def _relayed_reply(got, headers):
    """A route answered by another machine through the link: JSON or one of a few image types, nothing a browser runs."""
    status = got.get("status") if isinstance(got, dict) else 503
    if status != 200:
        raise {404: web.HTTPNotFound, 429: web.HTTPTooManyRequests, 413: web.HTTPBadGateway, 415: web.HTTPBadGateway}.get(status, web.HTTPServiceUnavailable)()
    if "b64" not in got:
        return web.json_response(got.get("data"), headers=headers)
    if got.get("type") not in RELAYED_IMAGES or not isinstance(got["b64"], str):
        raise web.HTTPBadGateway()
    try:
        body = base64.b64decode(got["b64"], validate=True)
    except (binascii.Error, ValueError):
        raise web.HTTPBadGateway() from None
    return web.Response(body=body, content_type=got["type"], headers=headers)


@routes.route("*", "/p/{pid}/{name}")
async def extension_route(req):
    host, pid = _host(req), req.match_info["pid"]
    plugin = host.plugins.get(pid)
    if req.method == "GET" and (cid := _source(req)):
        # A screen that shows a linked PC's pages: that PC's extension answers, with what it shows its own screens.
        got = await host.hub.screen(cid, _device(req), {"op": "fetch", "url": req.path_qs})
        return _relayed_reply(got, RELAYED_HEADERS)
    if plugin and host.enabled(plugin):
        await host.wake(pid)
        for method, name, handler in plugin.routes():
            if method == req.method and name == req.match_info["name"]:
                return await handler(req)
    elif req.method == "GET" and host.hub and pid in host.relayed():
        return _relayed_reply(await host.hub.ext_get(_device(req), pid, req.path_qs), RELAYED_HEADERS)
    elif plugin and req.method == "GET" and host.mirror and host.mirror.shows(plugin):
        return _relayed_reply(await host.mirror.fetch(req.path_qs, _device(req)), SAFE_HEADERS)
    raise web.HTTPNotFound()



@routes.get("/overlay")
async def overlay_page(req):
    if req.remote not in LOCAL:
        raise web.HTTPForbidden()
    return web.Response(text=overlay.page(req.query.get("id", "")), content_type="text/html", headers=NO_CACHE)


@routes.post("/overlay/answer")
async def overlay_answer(req):
    if req.remote not in LOCAL:
        raise web.HTTPForbidden()
    index = req.query.get("button", "")
    if not index.isdigit() or not overlay.answered(req.query.get("id", ""), int(index)):
        raise web.HTTPNotFound()
    overlay.close()
    return web.json_response({"ok": True})


@routes.post("/api/client-error")
async def client_error(req):
    seen, now = req.app["client_errors"], time.monotonic()
    if len(seen) == seen.maxlen and now - seen[0] < 60:
        raise web.HTTPTooManyRequests()
    seen.append(now)
    try:
        body = await req.json()
    except ValueError:
        raise web.HTTPBadRequest() from None
    text = " ".join(str(body.get("message") if isinstance(body, dict) else "").split())[:600]
    print(f"Screen {req.remote} error: {text}", flush=True)
    return web.json_response({"ok": True})


@routes.get("/app")
async def app_entry(_):
    raise web.HTTPFound("/edit" if raw_settings()["onboarded"] else "/setup")


@routes.get("/edit")
async def edit_page(req):
    # A linked PC whose screens show the server's pages by default opens on them while the server answers. ?deck=pc keeps this PC's.
    mirror, client = _host(req).mirror, req.app.get("link_client")
    if ("deck" not in req.query and mirror and mirror.editable and client is not None and client.config["pages"] == "server"
            and client.status == "online"):
        raise web.HTTPFound(req.rel_url.update_query(deck="server"), headers=NO_CACHE)
    return web.FileResponse(WEB / "edit.html", headers=NO_CACHE)


@routes.get("/desktop")
async def desktop_page(req):
    if req.app["desktop"] is None:
        raise web.HTTPNotFound()
    return web.FileResponse(WEB / "desktop.html", headers=NO_CACHE)


@routes.get("/setup")
async def setup_page(_):
    return web.FileResponse(WEB / "setup.html", headers=NO_CACHE)


def _listen_stdin(state):
    def handle(command):
        app = state["app"]
        order, _, ip = command.partition(" ")
        if order in ("recast", "uncast"):
            set_casting(app, order == "recast", ip or None)
        elif command.startswith("update "):
            app["updates"].receive(command[7:])
        elif order == "desktop" and app["desktop"]:
            app["desktop"].told(ip)
        elif command == "quit":
            app["exit"] = "quit"
            app["stop"].set()

    def read():
        # The desktop app writes UTF-8, Windows would read it as cp1252 and break emoji in release notes.
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        for line in sys.stdin:
            state["loop"].call_soon_threadsafe(handle, line.strip())
        state["closed"] = True
        state["loop"].call_soon_threadsafe(handle, "quit")

    threading.Thread(target=read, daemon=True, name="stdin").start()


async def _close_streams(app):
    # aiohttp stops accepting new work before this signal, but waits for existing
    # requests before plugin cleanup. Release long-lived agent prompts now.
    agents = app["host"].plugins.get("agents")
    if agents and hasattr(agents, "defer_pending_approvals"):
        agents.defer_pending_approvals()
    for queue in list(app["host"].clients):
        queue.put_nowait((None, None))
    app["companion"].notify()
    await app["old_tablets"].stop(over=True)
    if "link_hub" in app:
        await app["link_hub"].stop()
    await app["host"].audio.close()


def _on_power(app, loop, event):
    def notify_activity():
        for pid in ("activity", "windows"):
            plugin = app["host"].plugins.get(pid)
            if plugin and app["host"].enabled(plugin) and hasattr(plugin, "power_changed"):
                plugin.power_changed("sleep" if event == "end" else event)

    loop.call_soon_threadsafe(notify_activity)
    if event == "end":
        def stop_now():
            app["exit"] = "quit"
            app["stop"].set()

        loop.call_soon_threadsafe(stop_now)
    if event in ("sleep", "end"):
        loop.call_soon_threadsafe(app["host"].publish, "power", {"state": "sleep"})
    else:
        for keeper in app["casts"].values():
            loop.call_soon_threadsafe(keeper.wake.set)


async def _watch_address(app):
    while True:
        await asyncio.sleep(10)
        app["companion"].sweep(app["android"].screen)
        publish_phones(app)
        screens.prune(app["host"], app["screens_seen"])
        await follow_addresses(app)
        await app["beacon"].update(app["settings"], app["companion"].on_wifi())
        await app["hotspot"].tend()


async def _lifecycle(app):
    await app["host"].start()
    host = app["host"]
    server = app["settings"].get("_server")
    if server:
        await app["link_hub"].start()
    else:
        app["link_client"].start()
    print("Extensions on: " + (", ".join(sorted(p.id for p in host.plugins.values() if host.enabled(p) and not p.builtin)) or "none"), flush=True)
    app["automations"].start()
    for keeper in app["casts"].values():
        keeper.start(force=app["recast"])
    if not server:
        # A server has no session to sleep or wake: the PCs report their own.
        power.watch(lambda event: _on_power(app, app["loop"], event))
    watcher = asyncio.create_task(_watch_address(app))
    names = asyncio.create_task(follow_names(app))
    checker = asyncio.create_task(_extension_updates(app))
    replies = asyncio.create_task(feedback.watch(host, desktop=not server))
    icons = asyncio.create_task(sharpen_icons(app))
    releases = asyncio.create_task(app["updates"].watch()) if server else None
    yield
    watcher.cancel()
    names.cancel()
    checker.cancel()
    replies.cancel()
    icons.cancel()
    await app["beacon"].close()
    if releases:
        releases.cancel()
    await app["automations"].stop()
    if server:
        await app["link_hub"].stop()
    else:
        await app["link_client"].close()
    await app["streamdeck"].stop()
    for keeper in app["casts"].values():
        keeper.stop()
    await app["ocr_install"].close()
    await app["assistant"].close()
    await app["host"].stop()
    power.finished()


def make_app(settings, managed=False):
    from .ai.assistant import Assistant
    from .screen_vision.packs import OCRInstall
    from .routes.device_names import DeviceNames
    from .routes.vision import PREVIEW_STATE, PreviewState

    ICONS.mkdir(parents=True, exist_ok=True)
    settings["hub_url"] = f"http://{settings['pc_ip']}:{settings['port']}/"
    if settings.get("_server"):
        settings["_tls_port"] = server_ports(settings)[1]
    app = web.Application(middlewares=[guard(settings)], client_max_size=2_000_000)
    app["settings"] = settings
    app["android"] = AndroidBridge()
    app["refused"] = {}
    app["device_names"] = DeviceNames()
    app["client_errors"] = deque(maxlen=20)
    app["viewers"] = {}
    app["shown"] = {}
    app["screens_seen"] = {}
    app["managed"] = managed
    app["host"] = Host(settings)
    app["companion"] = Companions(app["host"].data / "companions.json")
    app["host"].phones = Phones(app["companion"])
    app["bluetooth"] = Bluetooth(settings, app["companion"])
    app["hotspot"] = Hotspot(settings)
    settings["_companion_screen"] = lambda ip: app["companion"].screen_for(ip, settings["clients"])
    app["old_tablets"] = OldTablets(settings, app["host"].data, access)
    app["host"].managed = managed
    app["ocr_install"] = OCRInstall(app["host"].data)
    app["assistant"] = Assistant(app["host"])
    app[PREVIEW_STATE] = PreviewState()

    app["updates"] = ServerUpdates() if settings.get("_server") else Updates(managed, lambda version: app["host"].notify(
        "DashHub", i18n.t("core.dashhub_version_is_ready", version=version), i18n.t("core.restart_dashhub_to_install_it")))
    app["automations"] = app["host"].automations = Automations(app["host"])
    app["streamdeck"] = app["host"].streamdeck = StreamDecks(app["host"])
    app["desktop"] = app["host"].desktop = Desktop(app["host"]) if managed and not settings.get("_server") else None
    app["known"] = devices.Known(app["host"].data / "known_devices.json")
    app["sizes"] = devices.Sizes(app["host"].data / "screen_sizes.json")
    app["claims"] = {}
    app["host"].known = app["known"]
    app["beacon"] = Beacon()
    app["casts"] = _keepers(app)
    if settings.get("_server"):
        from .hosting.admin_auth import AdminAuth
        from .hosting.link_server import LinkHub
        from .hosting.pki import Authority

        folder = DATA / "server"
        folder.mkdir(parents=True, exist_ok=True)
        app["server_folder"] = folder
        app["tls_port"] = settings["_tls_port"]
        app["extra_names"] = list(dict.fromkeys([*offered(settings), *(h.strip() for h in os.environ.get("DASHHUB_HOSTS", "").split(",") if h.strip())]))
        app["admin_auth"] = AdminAuth(folder / "admin.json")
        app["link_hub"] = app["host"].hub = LinkHub(app, folder)
        app["link_hub"].authority = Authority(folder / "pki", app["extra_names"])
    else:
        from .hosting.link_client import LinkClient

        from .hosting.mirror import Mirror

        app["link_client"] = LinkClient(app["host"], settings, app)
        app["host"].mirror = Mirror(app["host"], app["link_client"])
    app["stop"] = asyncio.Event()
    app["names_changed"] = asyncio.Event()
    app["exit"] = None
    for table in (routes, *TABLES):
        app.add_routes(table)
    if (WEB / "assets").exists():
        app.router.add_static("/assets", WEB / "assets")
    app.router.add_static("/icons", ICONS)
    if (WEB / "app-icons").exists():
        app.router.add_static("/app-icons", WEB / "app-icons")
    app.cleanup_ctx.append(_lifecycle)
    app.on_shutdown.append(_close_streams)
    return app


async def _run(state):
    settings = load_settings()
    i18n.set_language(settings["language"])
    i18n.set_time_format(settings["time_format"])
    app = make_app(settings, state["managed"])
    app["loop"] = asyncio.get_running_loop()
    app["recast"] = state.get("hub_url") not in (None, settings["hub_url"])
    state["hub_url"] = settings["hub_url"]
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    try:
        await web.TCPSite(runner, BIND, settings["port"]).start()
        if settings.get("_server"):
            authority = app["link_hub"].authority
            await asyncio.to_thread(authority.ensure)
            app["tls_context"] = authority.server_context()
            await web.TCPSite(runner, BIND, app["tls_port"], ssl_context=app["tls_context"]).start()
    except OSError as e:
        await runner.cleanup()
        if settings.get("_server"):
            print(f"DashHub server can't listen on port {settings['port']} or {settings['_tls_port']}: {e}. "
                  "Free the port or set DASHHUB_PORT / DASHHUB_TLS_PORT.", flush=True)
            state["failed"] = True
            return None
        port = free_port()
        print(f"Port {settings['port']} is busy, switching to port {port}.", flush=True)
        save_settings({"port": port})
        return RESTART
    app["android"].runner = app["old_tablets"].runner = app["bluetooth"].runner = runner
    app["usb_wake"] = asyncio.create_task(app["android"].wake_usb(settings, app["companion"]))
    if not settings.get("_server"):
        app["direct"] = [asyncio.create_task(app["bluetooth"].keep()), asyncio.create_task(app["hotspot"].tend())]
    state["app"], state["loop"] = app, asyncio.get_running_loop()
    if settings.get("_server"):
        import signal

        def stop_now():
            app["exit"] = "quit"
            app["stop"].set()

        for sig in (signal.SIGTERM, signal.SIGINT):
            with contextlib.suppress(NotImplementedError, RuntimeError):
                state["loop"].add_signal_handler(sig, stop_now)
    if state["managed"] and not state.get("listening"):
        state["listening"] = True
        _listen_stdin(state)
    _announce(app, "ready")
    if app["desktop"]:
        await app["desktop"].open()
    version = app_version(app["updates"].snapshot()) or "dev"
    print(f"DashHub {version} is listening on port {settings['port']} ({platform.platform()}, Python {platform.python_version()}).", flush=True)
    if settings.get("_server"):
        from .routes.hosting import server_banner

        server_banner(app)
    try:
        await app["stop"].wait()
    finally:
        app["usb_wake"].cancel()
        for task in app.get("direct", ()):
            task.cancel()
        await app["bluetooth"].stop()
        try:
            async with app["android"].lock:
                await app["android"].stop(settings)
        finally:
            await runner.cleanup()
    return app["exit"]


def serve(managed=False):
    # asyncio reserves 256 KB for each HTTPS connection it keeps open and each UDP socket, whose packets never pass 64 KB.
    asyncio.sslproto.SSLProtocol.max_size = 65536
    if sys.platform == "win32":
        asyncio.proactor_events._ProactorDatagramTransport.max_size = 65536
    state = {"managed": managed}
    while True:
        try:
            result = asyncio.run(_run(state))
        except KeyboardInterrupt:
            return
        if state.get("failed"):
            return "failed"
        if result != RESTART or state.get("closed"):
            return

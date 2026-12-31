"""What an open screen asks: the manifest, the files of the extensions, and what a press, a slider or a page does."""
import base64
import binascii
import contextlib
import os
import time

from urllib.parse import urlsplit

from aiohttp import web

from ..core import i18n
from ..core.paths import PLUGINS
from ..dashboard import deck
from ..displays import devices, display_failover, screens
from ..extensions.host import PIN_ANSWERS, plain
from ..extensions.usage import EDITORS
from ..media import photos
from .base import EXT_TYPES, NO_CACHE, _device, _host, _widget, access, display_peer

routes = web.RouteTableDef()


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


EDITOR_ONLY = {"settings", "config", "secrets_set", "setup_help", "keywords", "credits", "adds", "description"}


def _for_screen(entry):
    """What a screen needs to draw its pages, about half of what the editor gets."""
    out = {k: v for k, v in entry.items() if k not in EDITOR_ONLY}
    if not entry.get("enabled", True):
        return {**out, "widgets": [], "presets": []}
    return {**out, "widgets": [{k: v for k, v in w.items() if k != "fields"} for w in entry.get("widgets") or []]}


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
    if req.query.get("screen"):
        out["plugins"] = [_for_screen(p) for p in out["plugins"]]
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
    from .device_names import known_names

    if device == devices.DESKTOP:
        page = next((p for p in (host.deck.get("desktop") or {}).get("pages", ()) if p["id"] == body.get("page")), None)
        # Its widgets above the other windows are in a window of their own, which would say that a covered desktop is in view.
        if page and body.get("front") is not True:
            entry.update(page=page["id"], page_name=page["name"], desktop=True)
            screens.report(host, req.app["screens_seen"], screens.DESKTOP + page["id"], f"desktop {page['name']}", entry)
        host.page_hidden(body.get("tab"), req.remote, body.get("unseen") is True)
        return web.json_response({"ok": True})
    name = known_names(req.app, [req.remote]).get(req.remote) if device else "this_pc"
    screens.report(host, req.app["screens_seen"], device or "pc", name or device, entry)
    req.app["sizes"].learn(devices.layout_name(req.app, req.remote), body.get("size"))
    host.page_hidden(body.get("tab"), req.remote, body.get("unseen") is True, body.get("locked") is True)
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
        else:
            names = await photos.in_folders.shown(deck.find(host.deck, wid))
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

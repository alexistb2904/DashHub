import asyncio
import os
import platform
import sys
import threading
import time
from collections import deque

from urllib.parse import urlencode, urlsplit

from aiohttp import web

from . import i18n, overlay, power
from .android import AndroidBridge
from .automations import Automations
from .cast import shown
from .companion import Companions
from .host import Host, plain
from .market import app_version
from .updates import Updates
from .usage import EDITORS
from .paths import ICONS, PLUGINS, WEB, free_port, load_settings, local_ip, raw_settings, save_settings
from .routes import TABLES
from .routes.base import LOCAL, RESTART, EXT_TYPES, NO_CACHE, CLOCK_SYNC_INTERVAL, access, follow_names, guard, lens, screen_of, _host, _widget, _sse, _announce
from .routes.extensions import _extension_updates
from .routes.preferences import _keepers

routes = web.RouteTableDef()


@routes.get("/")
async def hub_page(_):
    return web.FileResponse(WEB / "index.html", headers=NO_CACHE)


# The colour of DESIGN.md's ground: the status bar and the splash screen of a screen added to a home screen.
APP_GROUND = "#08070d"


def app_manifest(query):
    """The web app manifest of the Hub page. A screen pinned to a profile or to some pages keeps them once added to its home screen."""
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


@routes.get("/api/events")
async def events(req):
    host, settings, viewers = _host(req), req.app["settings"], req.app["viewers"]
    resp = web.StreamResponse(headers={"Content-Type": "text/event-stream", **NO_CACHE})
    await resp.prepare(req)
    queue = asyncio.Queue()
    queue.ip = req.remote
    queue.editing = urlsplit(req.headers.get("Referer", "")).path.startswith(EDITORS)
    host.clients.add(queue)
    viewers[req.remote] = viewers.get(req.remote, 0) + 1
    req.app["shown"][req.remote] = shown(req.query)
    host.kick()
    try:
        await resp.write(_sse("time", time.time()))
        loop = asyncio.get_running_loop()
        next_sync = loop.time() + CLOCK_SYNC_INTERVAL
        index = WEB / "index.html"
        await resp.write(_sse("build", index.stat().st_mtime if index.exists() else 0))
        await resp.write(_sse("deck", _screen_deck(host.deck, req["role"], req)) + _sse("state", host.visible(host.state, req["see"], req["commands"])))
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
            see, commands = lens(settings, req.remote)
            if event is None or see == "none":
                break
            visible = (host.visible(data, see, commands) if event == "state" else _screen_deck(data, see, req) if event == "deck"
                       else host.notice(data, commands) if event == "notify" else data)
            if visible or event != "state":
                await resp.write(_sse(event, visible))
    except (ConnectionResetError, asyncio.CancelledError):
        pass
    finally:
        host.clients.discard(queue)
        viewers[req.remote] -= 1
        if not viewers[req.remote]:
            del viewers[req.remote]
            req.app["shown"].pop(req.remote, None)
    return resp


def _activity_shared(req):
    host = _host(req)
    plugin = host.plugins.get("activity")
    return bool(plugin and host.enabled(plugin) and plugin.screen_access(req) == "full")


def _screen_deck(cfg, role, req):
    """A screen only needs the result of an API request: its headers and body may hold a key, so only the PC sees them."""
    if role == "admin":
        return cfg
    out = dict(cfg)
    if cfg.get("apis"):
        out["apis"] = [{k: src[k] for k in ("id", "name", "every", "open", "enabled") if k in src} for src in cfg["apis"]]
    from .profiles import activity_share

    shared = _activity_shared(req)
    out["pages"] = [{**page, "widgets": [activity_share(w, shared=shared) for w in page["widgets"]]} for page in cfg.get("pages", [])]
    screen = screen_of(req.app["settings"], req.remote) or {}
    out["screen"] = {k: screen[k] for k in ("side", "size", "show") if screen.get(k)}
    return out


@routes.get("/api/audio")
async def audio_events(req):
    if "text/event-stream" not in req.headers.get("Accept", "") or req.headers.get("Sec-Fetch-Site") == "cross-site":
        raise web.HTTPNotAcceptable()
    host = _host(req)
    resp = web.StreamResponse(headers={"Content-Type": "text/event-stream", "Cache-Control": "no-store"})
    await resp.prepare(req)
    try:
        async with host.audio.listen() as frames:
            while access(req.app["settings"], req.remote) != "none":
                try:
                    async with asyncio.timeout(2):
                        frame = await frames.get()
                except asyncio.TimeoutError:
                    await resp.write(b": audio\n\n")
                    continue
                if frame is None:
                    break
                await resp.write(_sse("audio", frame))
    except (ConnectionResetError, asyncio.CancelledError):
        pass
    return resp


@routes.post("/api/feeds/open")
async def feeds_open(req):
    feeds = _host(req).plugins.get("api")
    body = await req.json()
    if feeds and isinstance(body, dict):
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


@routes.get("/api/ping")
async def ping(_):
    return web.Response(text="ok", headers=NO_CACHE)


@routes.get("/api/manifest")
async def manifest(req):
    role = access(req.app["settings"], req.remote)
    return web.json_response({**_host(req).manifest(admin=role == "admin"), "access": role})


@routes.post("/api/press/{wid}")
async def press(req):
    host, widget = _host(req), _widget(req)
    gesture = req.query.get("gesture") or ("hold" if req.query.get("hold") else "tap")
    if gesture == "tap" and widget.get("cycle"):
        host.advance(widget)
    chosen = widget.get({"hold": "holdActions", "double": "doubleActions"}.get(gesture, "actions"))
    return web.json_response(await host.run(chosen or widget.get("actions")))


@routes.post("/api/control/{wid}")
async def control(req):
    host, widget = _host(req), _widget(req)
    if widget.get("control") not in host.controls:
        raise web.HTTPNotFound()
    if widget.get("review"):
        raise web.HTTPForbidden()
    try:
        await host.set_control(widget, (await req.json())["value"])
    except OSError as e:
        said = plain(e, widget.get("control"))
        raise web.HTTPBadRequest(text=said[:1].upper() + said[1:]) from None
    return web.json_response({"ok": True})


@routes.post("/api/tap/{wid}")
async def tap(req):
    host = _host(req)
    # A notification's tap comes here too: its id names what the plugin attached, never a widget.
    attached = host.taps.get(req.match_info["wid"])
    if attached:
        return web.json_response(await host.run(attached))
    widget = _widget(req)
    entry = host.controls.get(widget.get("control"))
    if not entry or not entry[0].get("tap"):
        raise web.HTTPNotFound()
    if widget.get("review"):
        raise web.HTTPForbidden()
    return web.json_response(await host.run([{**widget, "do": entry[0]["tap"]}]))


@routes.post("/api/do/{wid}")
async def widget_do(req):
    host, widget = _host(req), _widget(req)
    body = await req.json()
    if not host.widget_may(widget, body.get("do", "")):
        raise web.HTTPForbidden()
    return web.json_response(await host.run([body]))


@routes.get("/ext/{pid}/{file}")
async def extension_file(req):
    host = _host(req)
    pid, name = req.match_info["pid"], os.path.basename(req.match_info["file"])
    plugin = host.plugins.get(pid)
    folder = PLUGINS / "_shared" if pid == "_shared" else plugin.folder if plugin and host.enabled(plugin) else None
    if not folder or os.path.splitext(name)[1] not in EXT_TYPES:
        raise web.HTTPNotFound()
    path = folder / name
    if not path.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(path, headers=NO_CACHE)


@routes.route("*", "/p/{pid}/{name}")
async def extension_route(req):
    host = _host(req)
    plugin = host.plugins.get(req.match_info["pid"])
    if plugin and host.enabled(plugin):
        for method, name, handler in plugin.routes():
            if method == req.method and name == req.match_info["name"]:
                return await handler(req)
    raise web.HTTPNotFound()



@routes.get("/overlay")
async def overlay_page(req):
    if req.remote not in LOCAL:
        raise web.HTTPForbidden()
    return web.Response(text=overlay.page(req.query.get("id", "")), content_type="text/html", headers=NO_CACHE)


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
async def edit_page(_):
    return web.FileResponse(WEB / "edit.html", headers=NO_CACHE)


@routes.get("/setup")
async def setup_page(_):
    return web.FileResponse(WEB / "setup.html", headers=NO_CACHE)


def _listen_stdin(state):
    def handle(command):
        app = state["app"]
        if command in ("recast", "uncast"):
            for keeper in app["casts"].values():
                asyncio.get_running_loop().run_in_executor(None, getattr(keeper, command))
        elif command.startswith("update "):
            app["updates"].receive(command[7:])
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
    await app["host"].audio.close()


def _on_power(app, loop, event):
    def notify_activity():
        plugin = app["host"].plugins.get("activity")
        if plugin and app["host"].enabled(plugin):
            plugin.power_changed(event)

    loop.call_soon_threadsafe(notify_activity)
    if event == "sleep":
        loop.call_soon_threadsafe(app["host"].publish, "power", {"state": "sleep"})
    else:
        for keeper in app["casts"].values():
            loop.call_soon_threadsafe(keeper.wake.set)


async def _watch_address(app):
    while True:
        await asyncio.sleep(10)
        app["companion"].sweep(app["android"].screen)
        if raw_settings()["pc_ip"] not in ("", "auto"):
            continue
        current = await asyncio.to_thread(local_ip, app["settings"]["hub_ip"] or "192.168.0.1")
        if current != app["settings"]["pc_ip"] and current != "127.0.0.1":
            print(f"PC address changed: {app['settings']['pc_ip']} -> {current}, restarting.", flush=True)
            app["exit"] = RESTART
            app["stop"].set()
            return


async def _lifecycle(app):
    await app["host"].start()
    host = app["host"]
    print("Extensions on: " + (", ".join(sorted(p.id for p in host.plugins.values() if host.enabled(p) and not p.builtin)) or "none"), flush=True)
    app["automations"].start()
    for keeper in app["casts"].values():
        keeper.start(force=app["recast"])
    power.watch(lambda event: _on_power(app, app["loop"], event))
    watcher = asyncio.create_task(_watch_address(app))
    names = asyncio.create_task(follow_names(app))
    checker = asyncio.create_task(_extension_updates(app))
    yield
    watcher.cancel()
    names.cancel()
    checker.cancel()
    await app["automations"].stop()
    for keeper in app["casts"].values():
        keeper.stop()
    await app["ocr_install"].close()
    await app["host"].stop()


def make_app(settings, managed=False):
    from .vision_packs import OCRInstall
    from .routes.device_names import DeviceNames
    from .routes.vision import PREVIEW_STATE, PreviewState

    ICONS.mkdir(parents=True, exist_ok=True)
    settings["hub_url"] = f"http://{settings['pc_ip']}:{settings['port']}/"
    app = web.Application(middlewares=[guard(settings)], client_max_size=2_000_000)
    app["settings"] = settings
    app["android"] = AndroidBridge()
    app["refused"] = {}
    app["device_names"] = DeviceNames()
    app["client_errors"] = deque(maxlen=20)
    app["viewers"] = {}
    app["shown"] = {}
    app["managed"] = managed
    app["host"] = Host(settings)
    app["companion"] = Companions(app["host"].data / "companions.json")
    settings["_companion_screen"] = app["companion"].screen_for
    app["host"].managed = managed
    app["ocr_install"] = OCRInstall(app["host"].data)
    app[PREVIEW_STATE] = PreviewState()

    app["updates"] = Updates(managed, lambda version: app["host"].notify(
        "DashHub", i18n.t("core.dashhub_version_is_ready", version=version), i18n.t("core.restart_dashhub_to_install_it")))
    app["automations"] = app["host"].automations = Automations(app["host"])
    app["casts"] = _keepers(app)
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
    app = make_app(settings, state["managed"])
    app["loop"] = asyncio.get_running_loop()
    app["recast"] = state.get("hub_url") not in (None, settings["hub_url"])
    state["hub_url"] = settings["hub_url"]
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    try:
        await web.TCPSite(runner, "0.0.0.0", settings["port"]).start()
    except OSError:
        await runner.cleanup()
        port = free_port()
        print(f"Port {settings['port']} is busy, switching to port {port}.", flush=True)
        save_settings({"port": port})
        return RESTART
    app["android"].runner = runner
    state["app"], state["loop"] = app, asyncio.get_running_loop()
    if state["managed"] and not state.get("listening"):
        state["listening"] = True
        _listen_stdin(state)
    _announce(app, "ready")
    version = app_version(app["updates"].snapshot()) or "dev"
    print(f"DashHub {version} is listening on port {settings['port']} ({platform.platform()}, Python {platform.python_version()}).", flush=True)
    try:
        await app["stop"].wait()
    finally:
        try:
            async with app["android"].lock:
                await app["android"].stop(settings)
        finally:
            await runner.cleanup()
    return app["exit"]


def serve(managed=False):
    state = {"managed": managed}
    while True:
        try:
            result = asyncio.run(_run(state))
        except KeyboardInterrupt:
            return
        if result != RESTART or state.get("closed"):
            return

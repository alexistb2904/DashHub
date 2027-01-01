"""Builds the web app, serves its own pages, and runs it. The other routes are in routes/."""
import asyncio
import contextlib
import os
import platform
import sys
import threading
from collections import deque

from urllib.parse import urlencode

from aiohttp import web

from .displays import devices, screens
from .core import feedback, i18n
from .platform import overlay, power
from .mobile.android import AndroidBridge
from .displays.old_tablets import OldTablets
from .automation.automations import Automations
from .mobile.beacon import Beacon
from .mobile.bluetooth import Bluetooth
from .mobile.companion import Companions
from .platform.desktop import Desktop
from .extensions.host import Host
from .mobile.hotspot import Hotspot
from .extensions.market import app_version
from .stream_deck.streamdeck import StreamDecks
from .core.updates import ServerUpdates, Updates
from .core.paths import DATA, ICONS, WEB, free_port, load_settings, offered, raw_settings, save_settings, server_ports
from .mobile.phones import Phones
from .routes import TABLES
from .routes.base import LOCAL, RESTART, NO_CACHE, access, follow_names, guard, _host, _announce
from .routes.companion import publish_phones
from .routes.extensions import _extension_updates
from .routes.images import sharpen_icons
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


@routes.get("/app")
async def app_entry(_):
    raise web.HTTPFound("/edit" if raw_settings()["onboarded"] else "/setup")


@routes.get("/edit")
async def edit_page(req):
    # An unfinished setup comes first. The query goes with it: it may name an extension asked for on the website.
    if req.remote in LOCAL and not req.app["settings"].get("_server") and not raw_settings()["onboarded"]:
        raise web.HTTPFound(req.rel_url.with_path("/setup", keep_query=True), headers=NO_CACHE)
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


async def _ask_update(app, state):
    def answer(index):
        if index == 0:
            app["updates"].request("install")

    try:
        await overlay.notify(i18n.t("core.update_available_title", version=state["latest"]), i18n.t("core.update_available_body", current=state.get("current", "")),
                             [i18n.t("core.tray_update_install"), i18n.t("core.update_later")], answer, port=app["settings"]["port"], stay=True)
    except Exception as e:
        print(f"Update notification: {e!r}", flush=True)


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
    if event == "session":
        loop.call_soon_threadsafe(app["host"].kick, "windows")
        return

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
    await overlay.withdraw()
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


@web.middleware
async def squeeze(req, handler):
    """The code of a screen and its list of extensions are four times smaller compressed. This PC's own windows gain nothing from it."""
    resp = await handler(req)
    if req.remote not in LOCAL and req.method == "GET" and (req.path.endswith((".js", ".css")) or req.path == "/api/manifest"):
        resp.headers["Vary"] = "Accept-Encoding"
        if "If-None-Match" not in req.headers and "If-Modified-Since" not in req.headers and "Range" not in req.headers:
            resp.enable_compression()
    return resp


def make_app(settings, managed=False):
    from .ai.assistant import Assistant
    from .screen_vision.packs import OCRInstall
    from .routes.device_names import DeviceNames
    from .routes.vision import PREVIEW_STATE, PreviewState

    ICONS.mkdir(parents=True, exist_ok=True)
    settings["hub_url"] = f"http://{settings['pc_ip']}:{settings['port']}/"
    if settings.get("_server"):
        settings["_tls_port"] = server_ports(settings)[1]
    app = web.Application(middlewares=[guard(settings), squeeze], client_max_size=2_000_000)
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
        "DashHub", i18n.t("core.dashhub_version_is_ready", version=version), i18n.t("core.restart_dashhub_to_install_it")),
        lambda state: app["loop"].create_task(_ask_update(app, state)))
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

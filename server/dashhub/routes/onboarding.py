import asyncio
import sys

from aiohttp import web

from .. import catalogue, deck, focus, i18n, starters
from ..linux import deps as linuxdeps
from ..apps import app_icon
from .base import NO_CACHE, _host, _installed
from .editor import _save_program_icon

routes = web.RouteTableDef()


async def _network_apps():
    from zeroconf import IPVersion, ServiceStateChange
    from zeroconf.asyncio import AsyncServiceBrowser, AsyncZeroconf

    services = {"_home-assistant._tcp.local.": "homeassistant", "_elg._tcp.local.": "elgato"}
    found = set()

    def seen(zeroconf, service_type, name, state_change):
        if state_change is not ServiceStateChange.Removed:
            found.add(services[service_type])

    try:
        async with AsyncZeroconf(ip_version=IPVersion.V4Only) as zc:
            browser = AsyncServiceBrowser(zc.zeroconf, list(services), handlers=[seen])
            try:
                await asyncio.sleep(2)
            finally:
                await browser.async_cancel()
    except OSError:
        pass
    return found


def _steelseries_audio():
    if sys.platform != "win32":
        return False
    from _ctypes import COMError

    import pythoncom
    from pycaw.constants import DEVICE_STATE
    from pycaw.pycaw import AudioUtilities

    pythoncom.CoInitialize()
    try:
        for device in AudioUtilities.GetAllDevices():
            name = (device.FriendlyName or "").lower()
            if device.state == DEVICE_STATE.ACTIVE and "sonar" not in name and ("steelseries" in name or "arctis" in name):
                return True
        return False
    except (COMError, OSError, RuntimeError):
        return False
    finally:
        pythoncom.CoUninitialize()


def _sonar_detected(host, physical):
    audio = host.state.get("sonar") or {}
    batteries = (host.state.get("battery") or {}).get("devices") or {}
    return physical or bool(audio.get("via") in ("asm", "direct") or any(
        "steelseries" in item.get("source", "").lower() or "arctis" in item.get("name", "").lower()
        for item in batteries.values()
    ))


def _linux_status():
    if not sys.platform.startswith("linux"):
        return {"linux": False, "missing": []}
    out = linuxdeps.status()
    del out["script"]
    return out


def _system_colors():
    if sys.platform != "win32":
        return {}
    import winreg

    def read(path, name):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                return winreg.QueryValueEx(key, name)[0]
        except OSError:
            return None

    out = {}
    abgr = read(r"Software\Microsoft\Windows\DWM", "AccentColor")
    if isinstance(abgr, int):
        out["accent"] = f"#{abgr & 0xFF:02x}{abgr >> 8 & 0xFF:02x}{abgr >> 16 & 0xFF:02x}"
    light = read(r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "AppsUseLightTheme")
    if light is not None:
        out["light"] = bool(light)
    return out


@routes.get("/api/admin/system-colors")
async def system_colors(_):
    return web.json_response(await asyncio.to_thread(_system_colors), headers=NO_CACHE)


@routes.get("/api/admin/linux")
async def linux_status(_):
    return web.json_response(await asyncio.to_thread(_linux_status), headers={"Cache-Control": "no-store"})


@routes.post("/api/admin/linux/install")
async def linux_install(_):
    result = await linuxdeps.install()
    return web.json_response({**await asyncio.to_thread(_linux_status), **result})


@routes.get("/api/admin/macos/permissions")
async def mac_permissions(_):
    from ..macos import permissions as macpermissions
    return web.json_response(await asyncio.to_thread(macpermissions.status), headers=NO_CACHE)


@routes.post("/api/admin/macos/permissions")
async def mac_permission_action(req):
    if sys.platform != "darwin":
        raise web.HTTPNotFound()
    # Existing guard restricts /api/admin/ to the local computer. Require
    # a same-origin browser request as well before triggering OS dialogs.
    if req.headers.get("Origin") != f"http://{req.host}":
        raise web.HTTPForbidden()
    from ..macos import permissions as macpermissions
    try:
        body = await req.json()
        action = body.get("action")
        target = body.get("target")
        if action == "open" and target in macpermissions.PANES:
            await asyncio.to_thread(macpermissions.open_pane, target)
            result = await asyncio.to_thread(macpermissions.status)
        elif action == "accessibility":
            result = await asyncio.to_thread(macpermissions.request_accessibility)
        elif action == "automation" and target in ("music", "spotify"):
            result = await asyncio.to_thread(macpermissions.request_automation, target)
        else:
            raise web.HTTPBadRequest()
    except (ValueError, TypeError, AttributeError):
        raise web.HTTPBadRequest() from None
    return web.json_response(result, headers=NO_CACHE)


@routes.get("/api/admin/setup/apps")
async def setup_apps(req):
    host = _host(req)
    installed, network_apps, physical = await asyncio.gather(
        _installed(req.app), _network_apps(), asyncio.to_thread(_steelseries_audio),
    )
    running = await asyncio.to_thread(focus.running_names)
    detected = network_apps | ({"sonar"} if _sonar_detected(host, physical) else set())
    available = starters.available(host)
    out = {}
    app_types = dict(starters.APPS)
    if sys.platform == "darwin":
        app_types["media"] = ("com.apple.music", "com.spotify.client", "Music", "Spotify")
    for pid, aliases in app_types.items():
        patterns = {focus.app_name(alias) for alias in aliases}
        plugin = host.plugins.get(pid)
        if not plugin:
            continue
        match = next((a for a in installed if patterns and
                      (focus.app_name(a.get("process")) in patterns or focus.app_name(a.get("name")) in patterns)), None)
        usable = pid in available and (bool(starters.NEEDS_CONFIG.get(pid)) or plugin.opt_in)
        out[pid] = {"detected": bool(match or running.intersection(patterns) or pid in detected),
                    "configured": usable, "app": match and {"path": match["path"], "process": match.get("process", "")}}
    return web.json_response(out, headers={"Cache-Control": "no-store"})


async def _save_icons(pages, installed):
    """Give each app button the program's own icon, saved next to the deck."""
    programs = {app["path"]: app for app in installed}
    for page in pages:
        for widget in page["widgets"]:
            action = next((a for a in widget.get("actions", []) if a.get("do") == "windows.app"), None)
            program = programs.get(action.get("path")) if action else None
            if not program:
                continue
            try:
                data = await asyncio.to_thread(app_icon, program.get("exe") or program["path"], program["process"])
                if data:
                    widget["icon"] = f"img:{_save_program_icon(data, program['name'])}"
            except (OSError, web.HTTPException):
                pass


async def _starter(req, landing="general", *, save_icons=False):
    host = _host(req)
    installed, physical = await asyncio.gather(_installed(req.app), asyncio.to_thread(_steelseries_audio))
    available = starters.available(host)
    if not _sonar_detected(host, physical):
        available.discard("sonar")
    cfg = starters.build(available, host.state, landing, installed)
    if save_icons:
        await _save_icons(cfg["pages"], installed)
    return cfg


@routes.get("/api/admin/catalogue")
async def get_catalogue(req):
    installed, running = await asyncio.gather(_installed(req.app), asyncio.to_thread(focus.running_names))
    detected = set(running) | {focus.app_name(a.get("process") or a.get("name")) for a in installed}
    ctx = catalogue.Context(_host(req), installed)
    return web.json_response(catalogue.catalogue(ctx, detected), headers=NO_CACHE)


async def _apply(req, ids, profile=None, mode="add"):
    """Turn on the extensions the templates use, build their pages, and add them to the deck or replace it.
    `build` only returns the pages and the profile, for the editor to add them itself."""
    host = _host(req)
    installed = await _installed(req.app)
    ctx = catalogue.Context(host, installed)
    templates = [catalogue.BY_ID[i] for i in ids]
    turned_on = []
    for template in templates:
        for need in catalogue.build(template, ctx)[1]:
            plugin = host.plugins.get(need["id"])
            if plugin and not host.enabled(plugin) and need["id"] not in turned_on:
                await host.set_enabled(need["id"], True)
                turned_on.append(need["id"])
    ctx = catalogue.Context(host, installed)
    pages = [catalogue.build(t, ctx)[0] for t in templates]
    await _save_icons(pages, installed)
    group = None
    if profile is not None:
        pack = catalogue.PACK_BY_ID.get(profile.get("pack"))
        group = catalogue.profile(profile.get("name") or (i18n.t(pack.name) if pack else ""),
                                  profile.get("icon") or (pack.icon if pack else None), [p["id"] for p in pages], pack)
    out = {"pages": pages, "profile": group, "enabled": turned_on}
    if mode == "build":
        return out
    if mode == "replace":
        deck.backup(host.deck)
        cfg = {"pages": pages, "profiles": [group] if group else []}
        if group:
            cfg["defaultProfile"] = group["id"]
        host.set_deck(starters.restore(host.deck, cfg))
    else:
        cfg = {**host.deck, "pages": [*host.deck["pages"], *pages], "profiles": [*host.deck.get("profiles", []), *([group] if group else [])]}
        host.set_deck(cfg)
    return {**out, "deck": host.deck}


@routes.post("/api/admin/catalogue/apply")
async def apply_catalogue(req):
    try:
        body = await req.json()
    except ValueError:
        raise web.HTTPBadRequest() from None
    if not isinstance(body, dict):
        raise web.HTTPBadRequest()
    ids, profile, mode = body.get("templates"), body.get("profile"), body.get("mode", "add")
    if (not isinstance(ids, list) or not ids or len(ids) > 40 or not all(isinstance(i, str) and i in catalogue.BY_ID for i in ids)
            or mode not in ("add", "replace", "build") or not (profile is None or isinstance(profile, dict))):
        raise web.HTTPBadRequest()
    if profile is not None and not all(isinstance(profile.get(k, ""), str) for k in ("name", "icon", "pack")):
        raise web.HTTPBadRequest()
    return web.json_response(await _apply(req, ids, profile, mode))


@routes.post("/api/admin/starter")
async def use_starter(req):
    try:
        body = await req.json()
    except ValueError:
        raise web.HTTPBadRequest() from None
    kind = body.get("kind") if isinstance(body, dict) else None
    landing = body.get("landing", "general") if isinstance(body, dict) else None
    template = body.get("template") if isinstance(body, dict) else None
    if kind == "template":
        template = catalogue.ALIASES.get(template, template) if isinstance(template, str) else None
        if template not in catalogue.BY_ID:
            raise web.HTTPBadRequest()
        chosen = catalogue.BY_ID[template]
        out = await _apply(req, [template], {"name": i18n.t(chosen.name), "icon": chosen.icon}, "replace")
        return web.json_response({"deck": out["deck"]})
    if kind == "blank":
        cfg = deck.empty()
    elif kind == "default" and isinstance(landing, str) and landing in starters.PROFILES:
        cfg = await _starter(req, landing, save_icons=True)
    else:
        raise web.HTTPBadRequest()
    host = _host(req)
    deck.backup(host.deck)
    host.set_deck(starters.restore(host.deck, cfg))
    return web.json_response({"deck": host.deck})


@routes.post("/api/admin/deck/restore")
async def restore_starter(req):
    defaults = await _starter(req, save_icons=True)
    host = _host(req)
    deck.backup(host.deck)
    host.set_deck(starters.restore(host.deck, defaults))
    return web.json_response({"deck": host.deck})

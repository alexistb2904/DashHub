import asyncio
import functools
import json
import shutil
import sys

from aiohttp import web

from ..dashboard import deck, starters
from ..platform import focus
from ..core import i18n
from ..stream_deck import streamdeck
from ..platform.linux import deps as linuxdeps
from ..platform.apps import app_icon
from ..hosting.mirror import filled
from ..core.paths import PLUGINS, raw_settings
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
    from ..platform.windows import sound

    try:
        names = [(name or "").lower() for _, name, _ in sound.devices(sound.EITHER)]
    except OSError:
        return False
    return any("sonar" not in name and ("steelseries" in name or "arctis" in name) for name in names)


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


@routes.get("/api/admin/linux")
async def linux_status(_):
    return web.json_response(await asyncio.to_thread(_linux_status), headers={"Cache-Control": "no-store"})


@routes.post("/api/admin/linux/install")
async def linux_install(_):
    result = await linuxdeps.install()
    return web.json_response({**await asyncio.to_thread(_linux_status), **result})


@routes.get("/api/admin/macos/permissions")
async def mac_permissions(_):
    from ..platform.macos import permissions as macpermissions
    return web.json_response(await asyncio.to_thread(macpermissions.status), headers=NO_CACHE)


@routes.post("/api/admin/macos/permissions")
async def mac_permission_action(req):
    if sys.platform != "darwin":
        raise web.HTTPNotFound()
    # Existing guard restricts /api/admin/ to the local computer. Require
    # a same-origin browser request as well before triggering OS dialogs.
    if req.headers.get("Origin") != f"http://{req.host}":
        raise web.HTTPForbidden()
    from ..platform.macos import permissions as macpermissions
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


async def _games(app):
    """The games of every launcher on this PC. The extension that finds them may still be off."""
    if "games" not in app:
        plugin = app["host"].plugins.get("games")
        try:
            app["games"] = await asyncio.to_thread(plugin.on_this_pc) if plugin else []
            app["stores"] = getattr(plugin, "stores", set())
        except (OSError, RuntimeError, ValueError) as e:
            print(f"Games unavailable: {e}", flush=True)
            return []
    return app["games"]


@routes.get("/api/admin/setup/apps")
async def setup_apps(req):
    from ..dashboard import catalogue

    host = _host(req)
    installed, network_apps, physical, games = await asyncio.gather(
        _installed(req.app), _network_apps(), asyncio.to_thread(_steelseries_audio), _games(req.app),
    )
    running = await asyncio.to_thread(focus.running_names)
    plugged = await asyncio.to_thread(lambda: bool(streamdeck.attached(streamdeck.Hid())))
    detected = network_apps | ({"sonar"} if _sonar_detected(host, physical) else set()) | ({"streamdeck"} if plugged else set())
    detected |= {"github"} if shutil.which("git") else set()
    detected |= req.app.get("stores", set())
    detected |= ({"games"} if games else set()) | ({"simracing"} if catalogue.owned(catalogue.PACK_BY_ID["racing"], games) else set())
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
        found = bool(match or running.intersection(patterns) or pid in detected)
        # What the setup ticks, or not, before anyone chooses. None leaves the extension as it is.
        # A launcher that is off may only have been missing the last time, the others were turned off by their owner.
        if pid in starters.STORES:
            suggested = found if found or "games" in req.app else None
        else:
            suggested = True if found and pid not in starters.ASKED_FOR and pid not in host.disabled else None
        out[pid] = {"detected": found, "suggested": suggested, "configured": usable, "app": match and {"path": match["path"], "process": match.get("process", "")}}
    for pid in starters.EVERYDAY:
        if pid in host.plugins and pid not in host.disabled:
            out.setdefault(pid, {"detected": False, "configured": False, "app": None})["suggested"] = True
    return web.json_response(out, headers={"Cache-Control": "no-store"})


async def _save_icons(app, pages, installed):
    """Gives the keys that open a program its own icon."""
    programs = {program["path"]: program for program in installed}
    saved = app.setdefault("program_icons", {})
    for page in pages:
        opening = [(widget, a) for widget in page["widgets"] for a in widget.get("actions", []) if a.get("do") == "windows.app"]
        for widget, action in [*opening, *((a, a) for widget in page["widgets"] for a in widget.get("apps", []))]:
            program = programs.get(action.get("path"))
            if not program:
                continue
            if program["path"] not in saved:
                try:
                    data = await asyncio.to_thread(app_icon, program.get("exe") or program["path"], program["process"])
                    saved[program["path"]] = data and _save_program_icon(data, program["name"])
                except (OSError, web.HTTPException):
                    saved[program["path"]] = None
            if saved[program["path"]]:
                widget["icon"] = f"img:{saved[program['path']]}"


async def _fill_docks(host, pages):
    """A dock opens its apps from a library of programs, which the page does not have until it is added."""
    for page in pages:
        for widget in page["widgets"]:
            if apps := widget.pop("apps", None):
                library = await host.plugins["games"].library_for(i18n.t("core.tpl_my_apps"), apps)
                widget["libraries"] = [library] if library else []


async def _starter(req, landing="general", *, save_icons=False):
    host = _host(req)
    installed, physical = await asyncio.gather(_installed(req.app), asyncio.to_thread(_steelseries_audio))
    available = starters.available(host)
    if not _sonar_detected(host, physical):
        available.discard("sonar")
    cfg = starters.build(available, host.state, landing, installed)
    if save_icons:
        await _save_icons(req.app, cfg["pages"], installed)
    return cfg


def _context(req, installed):
    from ..dashboard import catalogue

    return catalogue.Context(_host(req), installed, raw_settings()["apps"])


@routes.get("/api/admin/setup/programs")
async def setup_programs(req):
    installed, running = await asyncio.gather(_installed(req.app), asyncio.to_thread(focus.running_names))
    return web.json_response(starters.programs(installed, running), headers=NO_CACHE)


@routes.get("/api/admin/catalogue")
async def get_catalogue(req):
    from ..dashboard import catalogue

    installed, running, games = await asyncio.gather(_installed(req.app), asyncio.to_thread(focus.running_names), _games(req.app))
    detected = set(running) | {focus.app_name(a.get("process") or a.get("name")) for a in installed}
    ctx = _context(req, installed)
    out = catalogue.catalogue(ctx, detected, games)
    await _save_icons(req.app, [template["page"] for template in out["templates"]], installed)
    return web.json_response(out, headers=NO_CACHE, dumps=functools.partial(json.dumps, separators=(",", ":")))


@routes.get("/api/admin/catalogue/widgets")
async def catalogue_widgets(req):
    """What draws the widgets of extensions still off. Only DashHub's own: a downloaded one runs no code until it is turned on."""
    out = {}
    for pid in req.query.get("ids", "").split(","):
        plugin = _host(req).plugins.get(pid)
        folder = plugin.folder if plugin else None
        if folder and folder.parent == PLUGINS:
            out[pid] = {"strings": i18n.catalog(folder / "locales"),
                        "files": [f"/ext/{pid}/{name}" for name in ("widget.css", "widget.js") if (folder / name).exists()]}
    return web.json_response(out, headers=NO_CACHE)


# The pages the last template put in place, untouched since: replacing them again must not cover the owner's own copy.
_applied = {"rev": None}


def _pages_rev(cfg):
    """The setup adds the automations and the theme after the pages: they are not changes of the owner."""
    return deck.revision([cfg["pages"], [{k: v for k, v in p.items() if k not in ("automations", "sequences", "review")} for p in cfg.get("profiles", [])]])


def _keep(cfg):
    if filled(cfg) and _pages_rev(cfg) != _applied["rev"]:
        deck.backup(cfg)


def _replaced(host):
    return web.json_response({"deck": host.deck, "rev": deck.revision(host.deck)})


def _this_pc_only(req):
    if req.query.get("deck") == "server":
        raise web.HTTPForbidden(text=i18n.t("core.this_pc_only"))


async def _apply(req, ids, profile=None, mode="add", packs=()):
    """Turn on the extensions the templates use, build their pages, and add them to the deck or replace it.
    `build` only returns the pages and the profile, for the editor to add them itself.
    Each of the `packs` becomes a profile with its own pages. The first one is the default, and holds the templates of `ids`."""
    from ..dashboard import catalogue

    if mode != "build":
        _this_pc_only(req)
    host = _host(req)
    installed = await _installed(req.app)
    ctx = _context(req, installed)
    packs = [catalogue.PACK_BY_ID[i] for i in packs]
    own = [catalogue.first_pages(pack, ctx) for pack in packs]
    if packs:
        own[0] = list(dict.fromkeys([*own[0], *ids]))
        ids = list(dict.fromkeys(i for pages in own for i in pages))
        if not ids:
            raise web.HTTPBadRequest()
    templates = [catalogue.BY_ID[i] for i in ids]
    chosen = [*packs, *filter(None, [catalogue.PACK_BY_ID.get((profile or {}).get("pack"))])]
    # A profile that opens during a game or a call needs the extension that sees them.
    needs = [*(need["id"] for template in templates for need in catalogue.build(template, ctx)[1]), *(pid for pack in chosen for pid in catalogue.watched(pack))]
    turned_on = []
    for pid in dict.fromkeys(needs):
        plugin = host.plugins.get(pid)
        if plugin and not host.enabled(plugin):
            await host.set_enabled(pid, True)
            turned_on.append(pid)
    ctx = _context(req, installed)
    pages = [catalogue.build(t, ctx)[0] for t in templates]
    await _fill_docks(host, pages)
    await _save_icons(req.app, pages, installed)
    group = None
    if profile is not None:
        pack = catalogue.PACK_BY_ID.get(profile.get("pack"))
        group = catalogue.profile(profile.get("name") or (ctx.label(pack.name) if pack else ""),
                                  profile.get("icon") or (pack.icon if pack else None), [p["id"] for p in pages], pack)
    made = dict(zip(ids, pages))
    groups = [group] if group else [catalogue.profile(ctx.label(pack.name), pack.icon, [made[t]["id"] for t in mine], pack)
                                    for pack, mine in zip(packs, own) if mine]
    # A simple profile puts the bar away, unless its owner already said where they want it.
    theme = host.deck["theme"]
    if not theme.get("bar") and not (theme.get("look") or {}).get("bar"):
        for pack, made_group in zip([pack for pack, mine in zip(packs, own) if mine] or chosen, groups):
            if pack.minimal:
                made_group["bar"] = "swipe"
    # The editor builds them, from its templates, for the profiles made here.
    autos = {g["id"]: list(pack.autos) for pack, g in zip([p for p, mine in zip(packs, own) if mine] or chosen, groups) if pack.autos}
    default = groups[0]["id"] if groups else None
    # The first profile that fits wins. VS Code goes before Developer, which names every editor, and a game before the hours of the night.
    groups.sort(key=lambda g: (g.get("trigger") == "hours", len(g["apps"])))
    out = {"pages": pages, "profile": group, "profiles": groups, "enabled": turned_on, "autos": autos}
    if mode == "build":
        return out
    if mode == "replace":
        _keep(host.deck)
        cfg = {"pages": pages, "profiles": groups, **({"defaultProfile": default} if default else {})}
        host.set_deck(starters.restore(host.deck, cfg))
        _applied["rev"] = _pages_rev(host.deck)
    else:
        cfg = {**host.deck, "pages": [*host.deck["pages"], *pages], "profiles": [*host.deck.get("profiles", []), *groups]}
        host.set_deck(cfg)
    return {**out, "deck": host.deck, "rev": deck.revision(host.deck)}


@routes.post("/api/admin/catalogue/apply")
async def apply_catalogue(req):
    from ..dashboard import catalogue

    try:
        body = await req.json()
    except ValueError:
        raise web.HTTPBadRequest() from None
    if not isinstance(body, dict):
        raise web.HTTPBadRequest()
    ids, profile, packs, mode = body.get("templates"), body.get("profile"), body.get("packs", []), body.get("mode", "add")
    if (not isinstance(packs, list) or not all(isinstance(i, str) and i in catalogue.PACK_BY_ID for i in packs) or (packs and profile is not None)
            or not isinstance(ids, list) or not (ids or packs) or len(ids) > 40 or not all(isinstance(i, str) and catalogue.current(i) in catalogue.BY_ID for i in ids)
            or mode not in ("add", "replace", "build") or not (profile is None or isinstance(profile, dict))):
        raise web.HTTPBadRequest()
    if profile is not None and not all(isinstance(profile.get(k, ""), str) for k in ("name", "icon", "pack")):
        raise web.HTTPBadRequest()
    # Two old ids can be the same page today.
    return web.json_response(await _apply(req, list(dict.fromkeys(map(catalogue.current, ids))), profile, mode, list(dict.fromkeys(packs))))


@routes.post("/api/admin/starter")
async def use_starter(req):
    _this_pc_only(req)
    try:
        body = await req.json()
    except ValueError:
        raise web.HTTPBadRequest() from None
    kind = body.get("kind") if isinstance(body, dict) else None
    landing = body.get("landing", "general") if isinstance(body, dict) else None
    template = body.get("template") if isinstance(body, dict) else None
    if kind == "template":
        from ..dashboard import catalogue

        template = catalogue.ALIASES.get(template, template) if isinstance(template, str) else None
        if template not in catalogue.BY_ID:
            raise web.HTTPBadRequest()
        chosen = catalogue.BY_ID[template]
        await _apply(req, [template], {"name": catalogue.Context(_host(req)).label(chosen.name), "icon": chosen.icon}, "replace")
        return _replaced(_host(req))
    if kind == "blank":
        cfg = deck.empty()
    elif kind == "default" and isinstance(landing, str) and landing in starters.PROFILES:
        cfg = await _starter(req, landing, save_icons=True)
    else:
        raise web.HTTPBadRequest()
    host = _host(req)
    _keep(host.deck)
    host.set_deck(starters.restore(host.deck, cfg))
    return _replaced(host)


@routes.get("/api/admin/deck/backup")
async def get_backup(req):
    _this_pc_only(req)
    cfg = deck.saved_backup()
    if cfg is None:
        return web.json_response({})
    return web.json_response({"pages": len(cfg["pages"]), "saved": int(deck.BACKUP.stat().st_mtime)})


@routes.post("/api/admin/deck/backup")
async def restore_backup(req):
    _this_pc_only(req)
    cfg = deck.saved_backup()
    if cfg is None:
        raise web.HTTPNotFound()
    host = _host(req)
    # The backup is about the pages of the screens. The desktop keeps the ones it has.
    cfg = {**{k: v for k, v in cfg.items() if k != "desktop"}, **{k: v for k, v in host.deck.items() if k == "desktop"}}
    deck.backup(host.deck)
    host.set_deck(cfg)
    return _replaced(host)


@routes.post("/api/admin/deck/restore")
async def restore_starter(req):
    _this_pc_only(req)
    defaults = await _starter(req, save_icons=True)
    host = _host(req)
    _keep(host.deck)
    host.set_deck(starters.restore(host.deck, defaults))
    return _replaced(host)

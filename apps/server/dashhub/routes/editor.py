import asyncio
import base64
import binascii
import contextlib
import copy
import hashlib
import json
import os
import re
import struct
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode

from aiohttp import web

from ..dashboard import deck, profiles, themes, widget_code
from ..displays import devices
from ..media import fonts, photos
from ..core import i18n
from ..builtin.sound import SOUNDS, wav
from ..core.paths import ICONS, raw_settings
from ..platform.apps import app_icon, browse_program, process_for, process_list, running_apps
from .base import LOCAL, ICON_TYPES, _host, _installed
from .device_names import address_label, known_names

routes = web.RouteTableDef()


def _agents_plugin(req):
    plugin = _host(req).plugins.get("agents")
    if not plugin or not hasattr(plugin, "hook_status"):
        raise web.HTTPNotFound()
    return plugin


@routes.get("/api/admin/agents/hooks")
async def agents_hooks(req):
    plugin = _agents_plugin(req)
    return web.json_response(await asyncio.to_thread(plugin.hook_status, raw_settings()["port"]))


@routes.post("/api/admin/agents/install")
async def agents_install(req):
    plugin = _agents_plugin(req)
    try:
        body = await req.json()
    except ValueError:
        raise web.HTTPBadRequest()
    if not isinstance(body, dict):
        raise web.HTTPBadRequest()
    agents = body.get("agents", list(plugin.hook_agents))
    remove, statusline = body.get("remove", False), body.get("statusline")
    if (not isinstance(agents, list) or not agents or len(agents) > len(plugin.hook_agents)
            or any(agent not in plugin.hook_agents for agent in agents)
            or not isinstance(remove, bool) or (statusline is not None and not isinstance(statusline, bool))):
        raise web.HTTPBadRequest()
    port = raw_settings()["port"]
    errors = await asyncio.to_thread(plugin.change_hooks, dict.fromkeys(agents), port, remove=remove, statusline=statusline)
    hooks = await asyncio.to_thread(plugin.hook_status, port)
    return web.json_response({"ok": not errors, "hooks": hooks, "errors": errors})


@routes.get("/api/admin/agents/remote")
async def agents_remote(req):
    plugin = _agents_plugin(req)
    return web.json_response({"pcs": plugin.remote_list()})


@routes.post("/api/admin/agents/remote")
async def agents_remote_add(req):
    plugin = _agents_plugin(req)
    try:
        body = await req.json()
        name = body["name"]
        if not isinstance(name, str):
            raise ValueError()
    except (ValueError, KeyError, TypeError):
        raise web.HTTPBadRequest()
    running = req.app["settings"]
    try:
        added = plugin.remote_add(name, f"{running['pc_ip']}:{running['port']}")
    except ValueError as error:
        raise web.HTTPBadRequest(text=str(error))
    return web.json_response({**added, "pcs": plugin.remote_list()})


@routes.delete("/api/admin/agents/remote/{pid}")
async def agents_remote_remove(req):
    plugin = _agents_plugin(req)
    plugin.remote_remove(req.match_info["pid"])
    return web.json_response({"pcs": plugin.remote_list()})


@routes.get("/api/admin/agents/wsl")
async def agents_wsl(req):
    plugin = _agents_plugin(req)
    return web.json_response({"distros": await asyncio.to_thread(plugin.wsl_status, raw_settings()["port"])})


@routes.post("/api/admin/agents/wsl")
async def agents_wsl_change(req):
    plugin = _agents_plugin(req)
    try:
        body = await req.json()
        distro, remove = body["distro"], body.get("remove", False)
        if not isinstance(distro, str) or not isinstance(remove, bool):
            raise ValueError()
    except (ValueError, KeyError, TypeError):
        raise web.HTTPBadRequest()
    port = raw_settings()["port"]
    errors = await asyncio.to_thread(plugin.wsl_change, distro, port, remove)
    return web.json_response({"ok": not errors, "errors": errors, "distros": await asyncio.to_thread(plugin.wsl_status, port)})


@routes.put("/api/admin/deck")
async def put_deck(req):
    host = _host(req)
    cfg = await req.json()
    base = cfg.pop("rev", None) if isinstance(cfg, dict) else None
    try:
        if req.query.get("deck") == "server":
            if not (host.mirror and host.mirror.editable):
                raise web.HTTPForbidden(text=i18n.t("core.edit_not_allowed"))
            rev = await host.mirror.save(cfg, base)
        else:
            if base and base != deck.revision(host.deck):
                raise deck.Conflict
            host.set_deck(cfg)
            rev = deck.revision(host.deck)
    except deck.Conflict:
        raise web.HTTPConflict(text=i18n.t("core.deck_changed_elsewhere")) from None
    except ValueError as e:
        raise web.HTTPBadRequest(text=str(e))
    except PermissionError as e:
        raise web.HTTPForbidden(text=str(e)) from None
    except (ConnectionError, TimeoutError):
        raise web.HTTPServiceUnavailable(text=i18n.t("core.server_no_answer")) from None
    return web.json_response({"ok": True, "rev": rev})


@routes.get("/api/admin/pin")
async def pin_state(req):
    return web.json_response({"set": deck.has_pin()})


@routes.put("/api/admin/pin")
async def set_pin(req):
    try:
        body = await req.json()
    except ValueError:
        raise web.HTTPBadRequest() from None
    code = body.get("pin") if isinstance(body, dict) else None
    if not isinstance(code, str):
        raise web.HTTPBadRequest()
    try:
        await asyncio.to_thread(deck.set_pin, code)
    except ValueError as e:
        raise web.HTTPBadRequest(text=str(e)) from None
    return web.json_response({"set": deck.has_pin()})


@routes.get("/api/admin/sequences")
async def sequences(req):
    cfg = _server_deck(req) or _host(req).deck
    return web.json_response([{"value": s["id"], "label": s["name"], "icon": "play"} for s in cfg.get("sequences", [])])


@routes.get("/api/admin/profiles")
async def profile_choices(req):
    cfg = _server_deck(req) or _host(req).deck
    return web.json_response([{"value": p["id"], "label": p.get("name") or p["id"], "icon": p.get("icon") or "layers"} for p in cfg.get("profiles") or []])


@routes.get("/api/admin/themes")
async def theme_list(req):
    return web.json_response(themes.BUILTIN)


@routes.get("/api/admin/theme-choices")
async def theme_choices(req):
    cfg = _server_deck(req) or _host(req).deck
    return web.json_response([{"value": "usual", "label": i18n.t("core.usual_theme"), "icon": "undo"},
                              *({"value": t["id"], "label": t.get("name") or t["id"], "icon": "palette"} for t in themes.every(cfg))])


@routes.get("/api/admin/fonts")
async def font_list(req):
    found = await asyncio.to_thread(fonts.installed)
    return web.json_response([{"value": name, "label": name} for name in sorted(found, key=str.casefold)])


@routes.post("/api/admin/fonts")
async def font_upload(req):
    data = await req.clone(client_max_size=photos.MAX_BYTES + 1).read()
    try:
        found = fonts.names(data)
        # A WOFF keeps its names compressed: its family is the file name the editor sends.
        if not found and photos.kind(data) not in ("woff", "woff2"):
            raise ValueError
        name = await asyncio.to_thread(photos.store, data)
    except photos.TooLarge:
        raise web.HTTPRequestEntityTooLarge(photos.MAX_BYTES, len(data), text=i18n.t("core.font_too_large")) from None
    except photos.Full:
        raise web.HTTPInsufficientStorage(text=i18n.t("core.photo_too_many")) from None
    except (ValueError, struct.error):
        raise web.HTTPUnsupportedMediaType(text=i18n.t("core.font_not_a_font")) from None
    return web.json_response({"name": name, "family": found[0] if found else None})


@routes.post("/api/admin/fonts/use")
async def font_use(req):
    try:
        family = (await req.json())["family"]
        name = await asyncio.to_thread(fonts.store, family)
    except (ValueError, KeyError, TypeError, LookupError, OSError):
        raise web.HTTPNotFound(text=i18n.t("core.font_not_installed")) from None
    except photos.TooLarge:
        raise web.HTTPRequestEntityTooLarge(photos.MAX_BYTES, 0, text=i18n.t("core.font_too_large")) from None
    except photos.Full:
        raise web.HTTPInsufficientStorage(text=i18n.t("core.photo_too_many")) from None
    return web.json_response({"name": name, "family": fonts.find(family)})


@routes.get("/api/admin/server-actions")
async def server_actions(req):
    mirror = _host(req).mirror
    if not (mirror and mirror.editable):
        raise web.HTTPNotFound()
    return web.json_response({"actions": sorted(mirror.actions), **mirror.catalog})


@routes.get("/api/admin/screens")
async def screens(req):
    app = req.app
    configured = {c["ip"] for c in (*app["settings"]["casts"], *app["settings"]["clients"]) if isinstance(c, dict) and c.get("ip")}
    names = known_names(app, configured | app["viewers"].keys())
    return web.json_response([{"value": ip, "label": address_label(ip, names), "icon": "tv"}
                              for ip in sorted((configured | names.keys() | app["viewers"].keys()) - LOCAL)])


@routes.get("/api/admin/canvases")
async def canvases(req):
    return web.json_response(devices.canvases(req.app, req.query.get("deck") == "server"))


@routes.get("/api/admin/speakers")
async def speakers(req):
    app = req.app
    addresses = {cast["ip"] for cast in app["settings"]["casts"]} | app["viewers"].keys()
    names = known_names(app, addresses)
    # The sound of a Custom HTML page also plays where it was started, or on the PC.
    page = [{"value": "", "label": i18n.t("core.the_screen_you_touch"), "icon": "tablet"},
            {"value": "pc", "label": i18n.t("core.the_pcs_sound_output"), "icon": "computer"}] if req.query.get("page") else []
    return web.json_response(page + _host(req).speaker_choices(addresses, lambda ip: address_label(ip, names)))


@routes.get("/sounds/{name}.wav")
async def builtin_sound(req):
    name = req.match_info["name"]
    if made := _host(req).plugins["sound"].page_wav(name):
        return web.Response(body=made, content_type="audio/wav", headers={"Cache-Control": "no-store"})
    if name not in SOUNDS:
        raise web.HTTPNotFound()
    return web.Response(body=await asyncio.to_thread(wav, name), content_type="audio/wav",
                        headers={"Cache-Control": "max-age=86400"})


def _server_deck(req):
    host = _host(req)
    if req.query.get("deck") != "server":
        return None
    if not (host.mirror and host.mirror.editable and host.mirror.server_deck):
        raise web.HTTPForbidden(text=i18n.t("core.edit_not_allowed"))
    return host.mirror.editor_deck()


@routes.get("/api/admin/export")
async def export_profile(req):
    host = _host(req)
    try:
        data = profiles.export(_server_deck(req) or host.deck, host, req.query.get("profile") or None)
    except KeyError:
        raise web.HTTPNotFound()
    remote = req.query.get("deck") == "server"
    # The file carries its photos: imported later or on another machine, its pages find them again.
    data["photos"] = {}
    for name in sorted(photos.named(json.dumps(data))):
        path = photos.find(name)
        if path is None and remote:
            with contextlib.suppress(ConnectionError, TimeoutError, ValueError):
                path = await host.mirror.fetch_photo(name)
        if path:
            data["photos"][name] = base64.b64encode(path.read_bytes()).decode()
    name = re.sub(r"[^\w-]+", "-", data["profile"]["name"]).strip("-").lower() or "profile"
    return web.json_response(data, headers={"Content-Disposition": f'attachment; filename="dashhub-{name}.json"', "Cache-Control": "no-store"})


IMPORT_BYTES = 200_000_000


async def _import_body(req):
    try:
        return await req.clone(client_max_size=IMPORT_BYTES).json()
    except (ValueError, RecursionError):
        raise web.HTTPBadRequest(text=i18n.t("core.this_file_isnt_a_dashhub_profile")) from None


async def _import_photos(host, data, remote):
    """The photos an exported file carries, each kept only if its bytes hash to its name and the pages use it."""
    carried = data.pop("photos", None) if isinstance(data, dict) else None
    if not isinstance(carried, dict):
        return
    wanted = photos.named(json.dumps(data))
    for name, raw in carried.items():
        if name not in wanted or not isinstance(raw, str):
            continue
        try:
            body = base64.b64decode(raw, validate=True)
            if photos.name_of(body) != name:
                continue
        except (ValueError, binascii.Error):
            continue
        try:
            await asyncio.to_thread(photos.store, body)
        except photos.Full:
            raise ValueError(i18n.t("core.photo_too_many")) from None
        if remote:
            await host.mirror.push_photo(body)


@routes.post("/api/admin/import/preview")
async def import_preview(req):
    try:
        return web.json_response(profiles.preview(await _import_body(req), _host(req)))
    except ValueError as e:
        raise web.HTTPBadRequest(text=str(e)) from None


@routes.post("/api/admin/import")
async def import_profile(req):
    host = _host(req)
    remote = _server_deck(req)
    cfg = copy.deepcopy(remote or host.deck)
    body = await _import_body(req)
    try:
        await _import_photos(host, body, bool(remote))
        pid = profiles.apply(cfg, body, host, req.query.get("automations") == "1")
        if remote:
            rev = await host.mirror.save(cfg)
        else:
            host.set_deck(cfg)
            rev = deck.revision(host.deck)
    except ValueError as e:
        raise web.HTTPBadRequest(text=str(e)) from None
    except PermissionError as e:
        raise web.HTTPForbidden(text=str(e)) from None
    except (ConnectionError, TimeoutError):
        raise web.HTTPServiceUnavailable(text=i18n.t("core.server_no_answer")) from None
    return web.json_response({"ok": True, "profile": pid, "deck": cfg if remote else host.deck, "rev": rev})


async def _widget_code_body(req):
    try:
        body = await req.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise web.HTTPBadRequest(text=i18n.t("core.widget_code_invalid"))
    return body


@routes.post("/api/admin/widget-code/export")
async def widget_code_export(req):
    body = await _widget_code_body(req)
    try:
        return web.json_response(widget_code.export(body.get("widget"), _host(req), body.get("name")))
    except ValueError as e:
        raise web.HTTPBadRequest(text=str(e)) from None


@routes.post("/api/admin/widget-code/check")
async def widget_code_check(req):
    body = await _widget_code_body(req)
    try:
        return web.json_response(widget_code.check(body.get("code"), _host(req)))
    except ValueError as e:
        raise web.HTTPBadRequest(text=str(e)) from None


@routes.post("/api/admin/widget-code/actions")
async def widget_code_actions(req):
    body = await _widget_code_body(req)
    try:
        return web.json_response(widget_code.review_actions(body.get("actions"), _host(req)))
    except ValueError as e:
        raise web.HTTPBadRequest(text=str(e)) from None


@routes.post("/api/admin/run")
async def admin_run(req):
    return web.json_response(await _host(req).run((await req.json()).get("actions", [])))


@routes.get("/api/admin/automation-choices")
async def automation_choices(req):
    return web.json_response([{"value": a["id"], "label": a.get("name") or a["id"], "icon": "bolt"} for a in _host(req).deck.get("automations", [])])


async def _server_automations(req, message, timeout):
    mirror, client = _host(req).mirror, req.app.get("link_client")
    if not (mirror and mirror.editable and client is not None):
        raise web.HTTPForbidden(text=i18n.t("core.edit_not_allowed"))
    try:
        answer = await client.request({"t": "automation", **message}, timeout)
    except (ConnectionError, TimeoutError):
        raise web.HTTPServiceUnavailable(text=i18n.t("core.server_no_answer")) from None
    if answer.get("refused"):
        raise web.HTTPForbidden(text=answer.get("error") or i18n.t("core.edit_not_allowed"))
    if answer.get("missing"):
        raise web.HTTPNotFound()
    return web.json_response(answer.get("data") if isinstance(answer.get("data"), dict) else {"errors": [i18n.t("core.server_no_answer")]})


@routes.post("/api/admin/automation/{aid}/run")
async def automation_run(req):
    if req.query.get("deck") == "server":
        return await _server_automations(req, {"op": "run", "aid": req.match_info["aid"]}, 120)
    auto = req.app["automations"].find(req.match_info["aid"])
    if not auto:
        raise web.HTTPNotFound()
    return web.json_response(await req.app["automations"].manual(auto))


@routes.post("/api/admin/automation/{aid}/stop")
async def automation_stop(req):
    if req.query.get("deck") == "server":
        return await _server_automations(req, {"op": "stop", "aid": req.match_info["aid"]}, 10)
    req.app["automations"].halt(req.match_info["aid"])
    return web.json_response({"errors": []})


# What is typed on this PC only goes to an editor open on this PC, never to one on another device.
def _recorder(req):
    # A browser signed in to a DashHub server passes for a local one, wherever it is.
    if req.remote not in LOCAL or "session" in req:
        raise web.HTTPForbidden(text=i18n.t("core.record_on_this_pc_only"))
    return req.app["automations"].recorder


@routes.get("/api/admin/record")
async def record_read(req):
    return web.json_response(_recorder(req).read(), headers={"Cache-Control": "no-store"})


@routes.post("/api/admin/record")
async def record_start(req):
    recorder, body = _recorder(req), await req.json()
    recorder.start(bool(body.get("clicks", True)), bool(body.get("places", True)))
    return web.json_response(recorder.read())


@routes.post("/api/admin/record/stop")
async def record_stop(req):
    recorder, body = _recorder(req), await req.json()
    recorder.stop(str(body.get("pressed") or ""))
    return web.json_response(recorder.read(), headers={"Cache-Control": "no-store"})


@routes.get("/api/admin/automations/activity")
async def automation_activity(req):
    if req.query.get("deck") == "server":
        return await _server_automations(req, {"op": "activity"}, 10)
    return web.json_response(req.app["automations"].activity())


@routes.put("/api/admin/plugin/{pid}")
async def put_plugin(req):
    host, pid = _host(req), req.match_info["pid"]
    if pid not in host.plugins:
        raise web.HTTPNotFound()
    body = await req.json()
    if "config" in body:
        await host.set_config(pid, body["config"])
    if "enabled" in body:
        await host.set_enabled(pid, bool(body["enabled"]))
    return web.json_response({"ok": True})


async def _server_plugins(req, message):
    client = req.app.get("link_client")
    if client is None or not client.linked:
        raise web.HTTPNotFound()
    try:
        answer = await client.request(message, 15)
    except (ConnectionError, TimeoutError):
        raise web.HTTPServiceUnavailable(text=i18n.t("core.server_no_answer")) from None
    if answer.get("refused"):
        raise web.HTTPForbidden(text=answer.get("error") or i18n.t("core.server_extensions_admin_only"))
    if answer.get("missing"):
        raise web.HTTPNotFound()
    if message.get("op") == "fetch":
        if answer.get("status") != 200:
            raise web.HTTPServiceUnavailable(text=i18n.t("core.server_no_answer"))
        return web.json_response(answer.get("data"))
    if not answer.get("ok"):
        raise web.HTTPBadRequest(text=answer.get("error") or i18n.t("core.manage_not_allowed"))
    return web.json_response({**(answer.get("data") or {}), "server": client.server_name()})


@routes.get("/api/admin/server-plugins")
async def server_plugins(req):
    return await _server_plugins(req, {"t": "plugins", "op": "list"})


@routes.put("/api/admin/server-plugins/{pid}")
async def put_server_plugin(req):
    body, pid = await req.json(), req.match_info["pid"]
    if not isinstance(body, dict):
        raise web.HTTPBadRequest()
    cleared = []
    if "config" in body:
        cleared = json.loads((await _server_plugins(req, {"t": "plugins", "op": "config", "pid": pid, "values": body["config"]})).text).get("cleared") or []
    if "enabled" in body:
        await _server_plugins(req, {"t": "plugins", "op": "enable", "pid": pid, "on": bool(body["enabled"])})
    return web.json_response({"ok": True, "cleared": cleared})


@routes.get("/api/admin/server-plugins/p/{pid}/{name}")
async def server_plugin_route(req):
    query = urlencode([(k, v) for k, v in req.query.items() if k != "deck"])
    url = f"/p/{req.match_info['pid']}/{req.match_info['name']}" + (f"?{query}" if query else "")
    return await _server_plugins(req, {"t": "plugins", "op": "fetch", "url": url})


@routes.get("/api/admin/apps")
async def apps(req):
    installed, running = await asyncio.gather(_installed(req.app), asyncio.to_thread(running_apps))
    return web.json_response({"running": running, "installed": installed})


def _app_icon_kind(data):
    return "image/svg+xml" if b"<svg" in data[:2048] else "image/jpeg" if data[:3] == b"\xff\xd8\xff" else "image/png"


def _icon_stem(label):
    return re.sub(r"[^\w.-]", "_", label).strip("._-")[:48] or "app"


def _png_side(data):
    return struct.unpack(">I", data[16:20])[0] if data[:4] == b"\x89PNG" and len(data) > 24 else 0


async def sharpen_icons(app):
    """Program icons used to be saved 32 pixels wide. Once, those get today's picture under the same name, so every button and page keeps its icon."""
    done = ICONS / ".sharpened"
    if done.exists():
        return
    small = [p for p in ICONS.glob("*.png") if re.search(r"-[0-9a-f]{16}$", p.stem) and _png_side(p.read_bytes()[:32]) == 32]
    programs = {}
    for program in await _installed(app) if small else []:
        programs.setdefault(_icon_stem(program["name"]), program)
    for path in small:
        if program := programs.get(path.stem[:-17]):
            data = await asyncio.to_thread(app_icon, program.get("exe") or program["path"], program.get("process", ""))
            if data and _png_side(data) > 32:
                path.write_bytes(data)
    done.touch()


def _save_program_icon(data, label):
    if len(data) > 1_000_000:
        raise web.HTTPBadRequest(text=i18n.t("core.image_too_large_1_mb_max"))
    kind = _app_icon_kind(data)
    if kind == "image/png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise web.HTTPUnsupportedMediaType(text=i18n.t("core.unsupported_image_format"))
    suffix = {"image/svg+xml": "svg", "image/jpeg": "jpg", "image/png": "png"}[kind]
    name = f"{_icon_stem(label)}-{hashlib.sha256(data).hexdigest()[:16]}.{suffix}"
    path = ICONS / name
    if not path.exists():
        path.write_bytes(data)
    return name


@routes.get("/api/admin/app-icon")
@routes.post("/api/admin/app-icon")
async def app_icon_route(req):
    data = await asyncio.to_thread(app_icon, req.query.get("path", ""), req.query.get("process", ""))
    if not data:
        raise web.HTTPNotFound()
    if req.method == "POST":
        return web.json_response({"name": _save_program_icon(data, req.query.get("name", ""))})
    return web.Response(body=data, content_type=_app_icon_kind(data), headers={"Cache-Control": "max-age=86400"})


@routes.get("/api/admin/processes")
async def processes(_):
    return web.json_response(await asyncio.to_thread(process_list))


@routes.post("/api/admin/browse")
async def browse(_):
    path = await asyncio.to_thread(browse_program)
    return web.json_response({"path": path, "process": await asyncio.to_thread(process_for, path)})


@routes.get("/api/admin/icons")
async def icons(_):
    return web.json_response(sorted(p.name for p in ICONS.glob("*") if p.suffix.lower() in ICON_TYPES))


@routes.post("/api/admin/icon")
async def upload_icon(req):
    name = re.sub(r"[^\w.-]", "_", os.path.basename(req.query.get("name", "")))
    if os.path.splitext(name)[1].lower() not in ICON_TYPES:
        raise web.HTTPBadRequest(text=i18n.t("core.unsupported_image_format"))
    data = await req.read()
    if len(data) > 1_000_000:
        raise web.HTTPBadRequest(text=i18n.t("core.image_too_large_1_mb_max"))
    (ICONS / name).write_bytes(data)
    return web.json_response({"name": name})


@routes.post("/api/admin/photo")
async def upload_photo(req):
    host = _host(req)
    data = await req.clone(client_max_size=photos.MAX_BYTES + 1).read()
    try:
        name = await asyncio.to_thread(photos.store, data)
        if req.query.get("deck") == "server":
            if not (host.mirror and host.mirror.editable):
                raise web.HTTPForbidden(text=i18n.t("core.edit_not_allowed"))
            await host.mirror.push_photo(data)
    except photos.TooLarge:
        raise web.HTTPRequestEntityTooLarge(photos.MAX_BYTES, len(data), text=i18n.t("core.photo_too_large")) from None
    except photos.Full:
        raise web.HTTPInsufficientStorage(text=i18n.t("core.photo_too_many")) from None
    except PermissionError as e:
        raise web.HTTPForbidden(text=str(e)) from None
    except ValueError:
        raise web.HTTPUnsupportedMediaType(text=i18n.t("core.unsupported_image_format")) from None
    except (ConnectionError, TimeoutError):
        raise web.HTTPServiceUnavailable(text=i18n.t("core.server_no_answer")) from None
    return web.json_response({"name": name})


# One copy is made at a time, away from the threads the rest of DashHub shares: a wall asks for many at once.
_resizer = ThreadPoolExecutor(1, thread_name_prefix="photos")


@routes.get("/photos/{name}")
async def photo(req):
    name = req.match_info["name"]
    path = photos.find(name)
    host = _host(req)
    # The first time a screen asks, a linked PC gets the server's photos, and the server those of the pages a PC shares.
    hub = req.app.get("link_hub")
    if path is None and photos.FOLDER_NAME.fullmatch(name):
        path = photos.cached(name) or await asyncio.to_thread(photos.folder_file, name, photos.folders(host.deck))
    if path is None and (photos.NAME.fullmatch(name) or photos.FOLDER_NAME.fullmatch(name)):
        with contextlib.suppress(ConnectionError, TimeoutError, ValueError):
            if host.mirror:
                path = await host.mirror.fetch_photo(name)
            elif hub:
                path = await hub.pc_photo(name, devices.for_ip(req.app, req.remote))
    if path is None:
        raise web.HTTPNotFound()
    # A file of a folder keeps its own name, IMG_1.JPG or photo.jpeg: the type is the one its checked name says.
    ext = name.rsplit(".", 1)[1]
    size = [req.query.get(side) for side in "wh"]
    if all(side in photos.SIDES for side in size):
        copy = photos.CACHE / f"{name}.{'x'.join(size)}.jpg"
        if copy.is_file() or await asyncio.get_running_loop().run_in_executor(_resizer, photos.resize, path, copy, *map(int, size)):
            os.utime(copy)
            path, ext = copy, "jpg"
    return web.FileResponse(path, headers={"Content-Type": photos.TYPES[ext], "X-Content-Type-Options": "nosniff",
                                           "Cache-Control": "private, max-age=31536000, immutable"})


@routes.get("/api/admin/folders")
async def photo_folders(req):
    try:
        return web.json_response(await asyncio.to_thread(photos.browse, req.query.get("path", "")))
    except (OSError, ValueError):
        raise web.HTTPBadRequest(text=i18n.t("core.folder_cant_open")) from None

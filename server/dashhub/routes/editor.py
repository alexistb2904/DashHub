import asyncio
import copy
import hashlib
import os
import re

from aiohttp import web

from .. import i18n, profiles
from ..api import Plugin
from ..builtin.sound import SOUNDS, wav
from ..paths import ICONS, raw_settings
from ..apps import app_icon, browse_program, process_for, process_list, running_apps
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


@routes.put("/api/admin/deck")
async def put_deck(req):
    try:
        _host(req).set_deck(await req.json())
    except ValueError as e:
        raise web.HTTPBadRequest(text=str(e))
    return web.json_response({"ok": True})


@routes.get("/api/admin/sequences")
async def sequences(req):
    return web.json_response([{"value": s["id"], "label": s["name"], "icon": "play"} for s in _host(req).deck.get("sequences", [])])


@routes.get("/api/admin/screens")
async def screens(req):
    app = req.app
    configured = {c["ip"] for c in (*app["settings"]["casts"], *app["settings"]["clients"]) if isinstance(c, dict) and c.get("ip")}
    names = known_names(app, configured | app["viewers"].keys())
    return web.json_response([{"value": ip, "label": address_label(ip, names), "icon": "tv"}
                              for ip in sorted((configured | names.keys() | app["viewers"].keys()) - LOCAL)])


@routes.get("/api/admin/speakers")
async def speakers(req):
    app = req.app
    host = _host(req)
    addresses = {cast["ip"] for cast in app["settings"]["casts"]} | app["viewers"].keys()
    names = known_names(app, addresses)
    out = [{"value": "screens", "label": i18n.t("core.every_screen"), "icon": "monitor"}]
    out += [{"value": f"screen:{ip}", "label": address_label(ip, names), "group": i18n.t("core.one_screen"), "icon": "tv"}
            for ip in sorted(addresses - LOCAL)]
    for plugin in host.plugins.values():
        if not host.enabled(plugin) or type(plugin).speakers is Plugin.speakers:
            continue
        group = i18n.t(plugin.name, plugin.folder / "locales" if plugin.folder else None)
        try:
            out += [{"icon": "speaker", **s, "value": f"{plugin.id}:{s['value']}", "group": group} for s in plugin.speakers()]
        except Exception as e:
            print(f"{plugin.id}.speakers() failed: {e!r}", flush=True)
    return web.json_response(out)


@routes.get("/sounds/{name}.wav")
async def builtin_sound(req):
    name = req.match_info["name"]
    if name not in SOUNDS:
        raise web.HTTPNotFound()
    return web.Response(body=await asyncio.to_thread(wav, name), content_type="audio/wav",
                        headers={"Cache-Control": "max-age=86400"})


@routes.get("/api/admin/export")
async def export_profile(req):
    host = _host(req)
    try:
        data = profiles.export(host.deck, host, req.query.get("profile") or None)
    except KeyError:
        raise web.HTTPNotFound()
    name = re.sub(r"[^\w-]+", "-", data["profile"]["name"]).strip("-").lower() or "profile"
    return web.json_response(data, headers={"Content-Disposition": f'attachment; filename="dashhub-{name}.json"', "Cache-Control": "no-store"})


async def _import_body(req):
    try:
        return await req.json()
    except ValueError:
        raise web.HTTPBadRequest(text=i18n.t("core.this_file_isnt_a_dashhub_profile")) from None


@routes.post("/api/admin/import/preview")
async def import_preview(req):
    try:
        return web.json_response(profiles.preview(await _import_body(req), _host(req)))
    except ValueError as e:
        raise web.HTTPBadRequest(text=str(e)) from None


@routes.post("/api/admin/import")
async def import_profile(req):
    host = _host(req)
    cfg = copy.deepcopy(host.deck)
    try:
        pid = profiles.apply(cfg, await _import_body(req), host)
        host.set_deck(cfg)
    except ValueError as e:
        raise web.HTTPBadRequest(text=str(e)) from None
    return web.json_response({"ok": True, "profile": pid, "deck": host.deck})


@routes.post("/api/admin/run")
async def admin_run(req):
    return web.json_response(await _host(req).run((await req.json()).get("actions", [])))


@routes.get("/api/admin/automation-choices")
async def automation_choices(req):
    return web.json_response([{"value": a["id"], "label": a.get("name") or a["id"], "icon": "bolt"} for a in _host(req).deck.get("automations", [])])


@routes.post("/api/admin/automation/{aid}/run")
async def automation_run(req):
    auto = req.app["automations"].find(req.match_info["aid"])
    if not auto:
        raise web.HTTPNotFound()
    return web.json_response(await req.app["automations"].manual(auto))


@routes.get("/api/admin/automations/activity")
async def automation_activity(req):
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


@routes.get("/api/admin/apps")
async def apps(req):
    installed, running = await asyncio.gather(_installed(req.app), asyncio.to_thread(running_apps))
    return web.json_response({"running": running, "installed": installed})


def _app_icon_kind(data):
    return "image/svg+xml" if b"<svg" in data[:2048] else "image/jpeg" if data[:3] == b"\xff\xd8\xff" else "image/png"


def _save_program_icon(data, label):
    if len(data) > 1_000_000:
        raise web.HTTPBadRequest(text=i18n.t("core.image_too_large_1_mb_max"))
    kind = _app_icon_kind(data)
    if kind == "image/png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise web.HTTPUnsupportedMediaType(text=i18n.t("core.unsupported_image_format"))
    stem = re.sub(r"[^\w.-]", "_", label).strip("._-")[:48] or "app"
    suffix = {"image/svg+xml": "svg", "image/jpeg": "jpg", "image/png": "png"}[kind]
    name = f"{stem}-{hashlib.sha256(data).hexdigest()[:16]}.{suffix}"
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

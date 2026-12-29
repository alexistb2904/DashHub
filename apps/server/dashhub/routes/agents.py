"""The hooks of the coding agents: on this PC, in WSL, and on other PCs."""
import asyncio

from aiohttp import web

from ..core.paths import raw_settings
from .base import _host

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

"""Owner-only calibration metadata. No route captures a screen or enables a plugin."""
from aiohttp import web

from .base import _host
from ..screen_vision.profiles import declarations, profiles_for

routes = web.RouteTableDef()
NO_STORE = {"Cache-Control": "no-store"}


def _plugin(req):
    host = _host(req)
    plugin = host.plugins.get(req.match_info["plugin"])
    if plugin is None or not getattr(plugin, "vision_zones", None) or not plugin.opt_in:
        raise web.HTTPNotFound()
    return host, plugin


@routes.get("/api/admin/vision/profiles")
async def index(req):
    host = _host(req)
    supported = []
    for plugin in host.plugins.values():
        if not getattr(plugin, "vision_zones", None):
            continue
        try:
            declarations(plugin)
        except (KeyError, OSError, TypeError, ValueError):
            continue
        supported.append({"id": plugin.id, "name": plugin.name or plugin.id})
    return web.json_response({"plugins": supported}, headers=NO_STORE)


@routes.get("/api/admin/vision/profiles/{plugin}")
async def get_profile(req):
    host, plugin = _plugin(req)
    try:
        payload = await profiles_for(host).describe(plugin, req.query.get("aspect"))
    except (ValueError, KeyError, TypeError, OverflowError):
        return web.json_response({"error": "invalid_vision_profile"}, status=400, headers=NO_STORE)
    except OSError:
        return web.json_response({"error": "vision_profile_unavailable"}, status=422, headers=NO_STORE)
    return web.json_response(payload, headers=NO_STORE)


@routes.put("/api/admin/vision/profiles/{plugin}")
async def put_profile(req):
    host, plugin = _plugin(req)
    try:
        body = await req.json()
        if not isinstance(body, dict) or set(body) - {"monitor", "zones", "aspect"}:
            raise ValueError("Invalid Vision profile")
        payload = await profiles_for(host).save(plugin, body["monitor"], body["zones"], body.get("aspect"))
    except (ValueError, KeyError, TypeError, OverflowError):
        return web.json_response({"error": "invalid_vision_profile"}, status=400, headers=NO_STORE)
    except OSError:
        return web.json_response({"error": "vision_profile_unavailable"}, status=422, headers=NO_STORE)
    return web.json_response(payload, headers=NO_STORE)

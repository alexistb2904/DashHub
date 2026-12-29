import asyncio

from aiohttp import web

from ..platform.desktop import window_id
from .base import LOCAL, _device, devices, json_object

routes = web.RouteTableDef()
NO_STORE = {"Cache-Control": "no-store"}


def _desktop(req):
    desktop = req.app["desktop"]
    # The wallpaper and the windows are this computer's: never another screen's, whatever its role.
    if desktop is None or req.remote not in LOCAL:
        raise web.HTTPNotFound()
    return desktop


async def _window(req):
    desktop = _desktop(req)
    if _device(req) != devices.DESKTOP:
        raise web.HTTPForbidden()
    body = await json_object(req)
    if not any(p["id"] == body.get("page") for p in desktop.pages):
        raise web.HTTPBadRequest()
    return desktop, window_id(body["page"], body.get("front") is True), body


def _rects(value):
    return isinstance(value, list) and all(isinstance(r, list) and len(r) == 4 and all(type(n) is int and abs(n) <= 40000 for n in r) for r in value)


@routes.get("/api/admin/desktop")
async def about(req):
    desktop = _desktop(req)
    await desktop.refresh()
    if desktop.options["on"]:
        await desktop.paint()
    return web.json_response(desktop.snapshot(), headers=NO_STORE)


@routes.put("/api/admin/desktop")
async def change(req):
    desktop, body = _desktop(req), await req.json()
    if not isinstance(body, dict):
        raise web.HTTPBadRequest()
    await desktop.change(body)
    return web.json_response(desktop.shared(), headers=NO_STORE)


@routes.get("/api/admin/desktop/wallpaper/{key}")
async def wallpaper(req):
    try:
        picture = await asyncio.to_thread(_desktop(req).wallpaper, req.match_info["key"])
    except (OSError, ValueError, SyntaxError):
        picture = None
    if picture is None:
        raise web.HTTPNotFound()
    return web.Response(body=picture, content_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@routes.post("/api/desktop/shape")
async def shape(req):
    desktop, window, body = await _window(req)
    rects, through, ratio = body.get("rects"), body.get("through", []), body.get("ratio")
    if not _rects(rects) or not _rects(through) or not isinstance(ratio, (int, float)) or not 0.1 <= ratio <= 10:
        raise web.HTTPBadRequest()
    desktop.shape(window, rects, through, ratio)
    return web.json_response({"ok": True})


@routes.post("/api/desktop/keyboard")
async def keyboard(req):
    desktop, window, _ = await _window(req)
    desktop.keyboard(window)
    return web.json_response({"ok": True})

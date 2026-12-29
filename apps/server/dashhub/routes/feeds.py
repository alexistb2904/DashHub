"""The API requests of the pages: a page that opens refreshes its own, and the editor tries one before it is saved."""
import asyncio

from aiohttp import web

from ..core import i18n
from .base import _host

routes = web.RouteTableDef()


@routes.post("/api/feeds/open")
async def feeds_open(req):
    feeds = _host(req).plugins.get("api")
    body = await req.json()
    if feeds and _host(req).enabled(feeds) and isinstance(body, dict):
        feeds.opened_page(str(body.get("page", "")))
    return web.json_response({"ok": True})


@routes.post("/api/admin/feeds/test")
async def feeds_test(req):
    from ..builtin.feeds import explain, shape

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
    from ..builtin.feeds import explain, shape

    body = await req.json()
    if not isinstance(body, dict) or not isinstance(body.get("source"), dict):
        raise web.HTTPBadRequest()
    try:
        limit = _host(req).plugins["api"].limits()
        return web.json_response({"ok": True, "value": await asyncio.to_thread(shape, body.get("data"), body["source"], limit)})
    except Exception as e:
        return web.json_response({"ok": False, "error": explain(e)})

import asyncio
import io
import json
from urllib.parse import urlencode

from aiohttp import web

from ..companion import clean_settings

routes = web.RouteTableDef()
NO_STORE = {"Cache-Control": "no-store"}
NATIVE = {"/api/companion/pair", "/api/companion/sync"}


def reply(body, status=200):
    return web.json_response(body, status=status, headers=NO_STORE)


async def json_body(req):
    if req.content_type != "application/json":
        raise web.HTTPUnsupportedMediaType()
    try:
        raw = await asyncio.wait_for(req.content.readexactly(8193), timeout=5)
    except asyncio.IncompleteReadError as error:
        raw = error.partial
    except TimeoutError:
        raise web.HTTPRequestTimeout() from None
    if len(raw) > 8192:
        raise web.HTTPRequestEntityTooLarge(max_size=8192, actual_size=len(raw))
    try:
        body = json.loads(raw)
    except (UnicodeError, ValueError):
        raise web.HTTPBadRequest() from None
    if not isinstance(body, dict):
        raise web.HTTPBadRequest()
    return body


def _link(req):
    return req.get("companion_link", "")


@routes.post("/api/companion/pair")
async def pair(req):
    body = await json_body(req)
    try:
        result = req.app["companion"].pair(body.get("ticket"), body.get("name"), body.get("model"), _link(req), req.remote)
    except PermissionError:
        req.app["companion"].rejected("invalid_or_expired_ticket", _link(req))
        return reply({"error": "ticket"}, 403)
    except OverflowError:
        req.app["companion"].rejected("device_limit", _link(req))
        return reply({"error": "limit"}, 409)
    return reply(result)


@routes.post("/api/companion/sync")
async def sync(req):
    service = req.app["companion"]
    auth = req.headers.get("Authorization", "")
    uid = service.authenticate(auth.removeprefix("Bearer ") if auth.startswith("Bearer ") else "", _link(req))
    if uid is None:
        service.rejected("not_paired", _link(req))
        return reply({"error": "not_paired"}, 401)
    body = await json_body(req)
    return reply(service.sync(uid, body, _link(req), req.remote))


def _url(req, ticket):
    return req.app["settings"]["hub_url"] + "?" + urlencode({"companion_pair": ticket["ticket"]})


@routes.post("/api/admin/companion/pair")
async def ticket(req):
    ticket = req.app["companion"].issue()
    return reply({"url": _url(req, ticket), "expires": ticket["expires"]})


@routes.get("/api/admin/companion/qr")
async def qr(req):
    import segno

    active = req.app["companion"].current()
    if not active:
        raise web.HTTPNotFound()
    out = io.BytesIO()
    segno.make(_url(req, active), error="m").save(out, kind="svg", scale=4, border=2, dark="#141012", light="#fff7f4", xmldecl=False)
    return web.Response(body=out.getvalue(), content_type="image/svg+xml", headers=NO_STORE)


@routes.get("/api/admin/companion")
async def devices(req):
    service = req.app["companion"]
    return reply({"devices": [service.view(uid, link=req.app["android"].screen) for uid in service.devices]})


@routes.patch("/api/admin/companion/{device}")
async def patch(req):
    service, uid = req.app["companion"], req.match_info["device"]
    if uid not in service.devices:
        raise web.HTTPNotFound()
    try:
        service.patch(uid, clean_settings(await json_body(req), strict=True))
    except ValueError:
        return reply({"error": "settings"}, 400)
    return reply(service.view(uid, link=req.app["android"].screen))


@routes.delete("/api/admin/companion/{device}")
async def forget(req):
    service, uid = req.app["companion"], req.match_info["device"]
    if uid not in service.devices:
        raise web.HTTPNotFound()
    service.forget(uid)
    return reply({"ok": True})



@routes.post("/api/admin/companion/{device}/action")
async def action(req):
    service, uid = req.app["companion"], req.match_info["device"]
    if uid not in service.devices:
        raise web.HTTPNotFound()
    try:
        body = await json_body(req)
        return reply(service.queue_action(uid, body.get("kind"), req.app["android"].screen))
    except ValueError:
        return reply({"error": "action"}, 400)
    except BlockingIOError:
        return reply({"error": "busy"}, 409)
    except ConnectionError:
        return reply({"error": "offline"}, 409)

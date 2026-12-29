import asyncio
import io
import json
import re
import socket
from urllib.parse import urlencode, urlsplit

from aiohttp import web

from ..mobile.companion import TICKET_TTL, clean_screen, clean_settings, integer, with_screen
from ..core.paths import page_url, save_settings

routes = web.RouteTableDef()
NO_STORE = {"Cache-Control": "no-store"}
NATIVE = {"/api/companion/pair", "/api/companion/sync", "/api/companion/sensors", "/api/companion/find", "/api/companion/hardware"}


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
        result = req.app["companion"].pair(body.get("ticket"), body.get("name"), body.get("model"), _link(req), req.remote,
                                           req.headers.get("Authorization", "").removeprefix("Bearer "))
    except PermissionError:
        req.app["companion"].rejected("invalid_or_expired_ticket", _link(req))
        return reply({"error": "ticket"}, 403)
    except OverflowError:
        req.app["companion"].rejected("device_limit", _link(req))
        return reply({"error": "limit"}, 409)
    return reply(result)


@routes.post("/api/companion/find")
async def find(req):
    """A phone that lost this PC's address asks who answers here, before it sends its token."""
    body = await json_body(req)
    # The address asked is part of the proof, so a machine that passes the question on gets an answer the phone refuses.
    proof = None if _link(req) else req.app["companion"].prove(body.get("id"), body.get("nonce"), req.host.lower())
    return reply({"proof": proof}) if proof else reply({"error": "not_paired"}, 404)


def _device(req):
    service = req.app["companion"]
    auth = req.headers.get("Authorization", "")
    uid = service.authenticate(auth.removeprefix("Bearer ") if auth.startswith("Bearer ") else "", _link(req))
    if uid is None:
        service.rejected("not_paired", _link(req))
    return uid


def publish_phones(app):
    if app.get("host"):
        app["host"].set_state("phones", app["companion"].phones(app["android"].screen))


@routes.post("/api/companion/sync")
async def sync(req):
    service, uid = req.app["companion"], _device(req)
    if uid is None:
        return reply({"error": "not_paired"}, 401)
    body = await json_body(req)
    known = service.wifi_devices().get(req.remote) == uid
    result = service.sync(uid, body, _link(req), req.remote)
    if not known and service.wifi_devices().get(req.remote) == uid and (host := req.app.get("host")):
        # Its page may have opened before this check-in said which phone it is: the layouts are kept by phone.
        host.publish("deck", host.deck, {req.remote})
    # A waiting device gets nothing new now: hold the answer until the PC changes something for it.
    if integer(body.get("wait"), 1, 60) and result["revision"] == body.get("ack") and "action" not in result:
        await service.wait(uid, body["wait"])
        if uid in service.devices:
            # The settings this request carried may be stale by now: a newer sync could have sent fresher ones.
            result = service.sync(uid, {k: v for k, v in body.items() if k != "settings"}, _link(req), req.remote)
    # Switched off for a moment, it stays known. Turned off in DashHub, the phone forgets it.
    if not _link(req) and (radio := req.app.get("bluetooth")) and (radio.address or not req.app["settings"].get("bluetooth")):
        # Where to find this PC when the network does not lead to it any more.
        result["bluetooth"] = radio.address
    return reply(result)


@routes.post("/api/companion/sensors")
async def sensors(req):
    uid = _device(req)
    if uid is None:
        return reply({"error": "not_paired"}, 401)
    try:
        req.app["companion"].sense(uid, await json_body(req))
    except ValueError:
        return reply({"error": "sensors"}, 400)
    publish_phones(req.app)
    return reply({"ok": True})


@routes.post("/api/companion/hardware")
async def hardware(req):
    """What a phone can do with its emitter and its Bluetooth, and the commands for them."""
    uid = _device(req)
    if uid is None:
        return reply({"error": "not_paired"}, 401)
    body, phones = await json_body(req), req.app["host"].phones
    if body.get("bye") is True:
        phones.gone(uid)
        return reply({"commands": []})
    phones.report(uid, body)
    return reply({"commands": await phones.take(uid, body.get("wait"))})


def _url(req, ticket):
    settings, query = req.app["settings"], "?" + urlencode({"companion_pair": ticket["ticket"]})
    url = page_url(settings, req.query.get("ip"), req.url.host)
    if ticket["transport"] != "bluetooth":
        return url + query
    if urlsplit(url).hostname.startswith("127."):
        # No network at all: the phone refuses this address, and finds the PC by its name the day there is one.
        url = f"http://{re.sub('[^A-Za-z0-9-]+', '-', socket.gethostname()).strip('-') or 'dashhub'}:{settings['port']}/"
    return url + query + "&bt=" + req.app["bluetooth"].address.replace(":", "")


@routes.post("/api/admin/companion/pair")
async def ticket(req):
    by_radio = req.query.get("way") == "bluetooth"
    if by_radio and not req.app["bluetooth"].address:
        return reply({"error": "bluetooth"}, 409)
    ticket = req.app["companion"].issue(transport="bluetooth" if by_radio else "wifi")
    return reply({"url": _url(req, ticket), "expires": ticket["expires"], "left": TICKET_TTL})


@routes.get("/api/admin/companion/qr")
async def qr(req):
    import segno

    active = req.app["companion"].current()
    if not active:
        raise web.HTTPNotFound()
    out = io.BytesIO()
    segno.make(_url(req, active), error="m").save(out, kind="svg", scale=4, border=2, dark="#141012", light="#fff7f4", xmldecl=False)
    return web.Response(body=out.getvalue(), content_type="image/svg+xml", headers=NO_STORE)


DOWNLOAD = "https://github.com/alexistb2904/DashHub/releases/latest/download/DashHub-Companion.apk"


@routes.get("/api/admin/companion/download-qr")
async def download_qr(req):
    import segno

    out = io.BytesIO()
    segno.make(DOWNLOAD, error="m").save(out, kind="svg", scale=4, border=2, dark="#141012", light="#fff7f4", xmldecl=False)
    return web.Response(body=out.getvalue(), content_type="image/svg+xml", headers={"Cache-Control": "max-age=86400"})


@routes.get("/api/admin/companion")
async def devices(req):
    app = req.app
    service = app["companion"]
    return reply({"devices": [service.view(uid, link=app["android"].screen, clients=app["settings"]["clients"])
                              for uid in service.devices]})


@routes.patch("/api/admin/companion/{device}")
async def patch(req):
    app = req.app
    service, uid = app["companion"], req.match_info["device"]
    if uid not in service.devices:
        raise web.HTTPNotFound()
    body = await json_body(req)
    if uid not in service.devices:
        raise web.HTTPNotFound()
    try:
        wake = body.pop("usbWake", None)
        screen = clean_screen(body.pop("screen")) if "screen" in body else None
        native = clean_settings(body, strict=True)
        if not native and not screen and wake is None:
            raise ValueError("settings")
        if wake is not None:
            service.set_usb_wake(uid, wake)
    except ValueError:
        return reply({"error": "settings"}, 400)
    settings = app["settings"]
    client = service.browser_client(uid, settings["clients"]) if screen else None
    if client is not None:
        clients = [with_screen(c, screen) if c is client else c for c in settings["clients"]]
        settings["clients"] = save_settings({"clients": clients})["clients"]
    if native or (screen and client is None):
        service.patch(uid, native, None if client is not None else screen)
    view = service.view(uid, link=app["android"].screen, clients=settings["clients"])
    host = app.get("host")
    if screen and host and view["online"] and service.wifi_devices().get(view["address"]) == uid:
        targets = {view["address"]}
        host.publish("state", dict(host.state), targets)
        host.publish("deck", host.deck, targets)
        host.publish("manifest", {}, targets)
    return reply(view)


@routes.delete("/api/admin/companion/{device}")
async def forget(req):
    service, uid = req.app["companion"], req.match_info["device"]
    if uid not in service.devices:
        raise web.HTTPNotFound()
    service.forget(uid)
    if radio := req.app.get("bluetooth"):
        radio.drop(uid)
    req.app["host"].phones.gone(uid)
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

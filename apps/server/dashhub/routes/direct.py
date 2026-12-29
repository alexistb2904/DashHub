import io

from aiohttp import web

from ..mobile.hotspot import HotspotError
from ..core.paths import save_settings
from .companion import NO_STORE, json_body, reply
from .preferences import follow_addresses

routes = web.RouteTableDef()


async def _view(app):
    return {"hotspot": await app["hotspot"].status(), "bluetooth": app["bluetooth"].status()}


@routes.get("/api/admin/direct")
async def status(req):
    out = await _view(req.app)
    # The network may have come up outside DashHub, and a phone on it is refused until its address is known.
    if out["hotspot"].get("ip") and out["hotspot"]["ip"] not in req.app["settings"].get("_local", ()):
        await follow_addresses(req.app)
    return reply(out)


def _keep(app, key, value):
    app["settings"][key] = save_settings({key: value})[key]


@routes.post("/api/admin/direct")
async def change(req):
    app, body = req.app, await json_body(req)
    if not body or body.keys() - {"hotspot", "keep", "bluetooth"} or not all(type(v) is bool for v in body.values()) or app["settings"].get("_server"):
        raise web.HTTPBadRequest()
    if "keep" in body:
        _keep(app, "hotspot", body["keep"])
    if "hotspot" in body:
        if not body["hotspot"]:
            # Kept on, it would come back by itself a minute later.
            _keep(app, "hotspot", False)
        try:
            await app["hotspot"].turn(body["hotspot"])
        except HotspotError as error:
            return reply({**await _view(app), "error": str(error)}, 409)
        except (OSError, RuntimeError) as error:
            print(f"Hotspot: {error!r}", flush=True)
            return reply({**await _view(app), "error": "failed"}, 409)
        await follow_addresses(app)
    if "bluetooth" in body:
        _keep(app, "bluetooth", body["bluetooth"])
        if body["bluetooth"]:
            await _radio_on(app)
        else:
            await app["bluetooth"].stop()
        app["companion"].notify()
    return reply(await _view(app))


async def _radio_on(app):
    from ..platform.pc.controls import radio

    await app["bluetooth"].start()
    if app["bluetooth"].why == "off":
        try:
            await radio("bluetooth", "on")
        except (OSError, RuntimeError, ValueError) as error:
            print(f"Bluetooth not switched on: {error}", flush=True)
            return
        await app["bluetooth"].start()


def wifi_code(ssid, password):
    """What a phone's camera reads to join a network. These characters mean something in that text."""
    def plain(text):
        return "".join("\\" + c if c in '\\;,:"' else c for c in text)

    return f"WIFI:T:WPA;S:{plain(ssid)};P:{plain(password)};;"


@routes.get("/api/admin/direct/wifi-qr")
async def wifi_qr(req):
    import segno

    now = await req.app["hotspot"].status()
    if not now["on"] or not now.get("ssid") or not now.get("password"):
        raise web.HTTPNotFound()
    out = io.BytesIO()
    segno.make(wifi_code(now["ssid"], now["password"]), error="m").save(out, kind="svg", scale=4, border=2, dark="#141012", light="#fff7f4", xmldecl=False)
    return web.Response(body=out.getvalue(), content_type="image/svg+xml", headers=NO_STORE)

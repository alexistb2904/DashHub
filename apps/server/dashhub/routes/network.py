import asyncio

from aiohttp import web

from ..core import i18n
from ..displays.cast import CastKeeper, discover, reachable
from ..core.paths import free_port, hub_url, local_ip, offered, page_url, port_free
from .base import access, device_address
from .preferences import _interfaces, set_casting

routes = web.RouteTableDef()


@routes.get("/api/admin/network")
async def network(req):
    hub = req.app["settings"]["hub_ip"]
    return web.json_response({"detected": await asyncio.to_thread(local_ip, hub or "192.168.0.1"), "interfaces": await asyncio.to_thread(_interfaces),
                              "addresses": offered(req.app["settings"])})


@routes.get("/api/admin/port")
async def port_check(req):
    value = req.query.get("port", "")
    if value == "random":
        return web.json_response({"port": free_port(), "free": True})
    port = int(value) if value.isdigit() else 0
    current = port == req.app["settings"]["port"]
    return web.json_response({"port": port, "free": 1024 <= port <= 65535 and (current or port_free(port)), "current": current})


@routes.get("/api/admin/discover")
async def discover_route(req):
    try:
        return web.json_response({"devices": await asyncio.to_thread(discover, 5, offered(settings) if (settings := req.app["settings"]).get("_server") else ())})
    except Exception as e:
        return web.json_response({"devices": [], "error": str(e) or type(e).__name__})


@routes.post("/api/admin/cast")
async def cast_route(req):
    body = await req.json()
    app = req.app
    ip = str(body.get("ip") or body.get("hub_ip") or "").strip().lower()
    on = body.get("action") != "uncast"
    if ip and not on and ip not in app["casts"]:
        raise web.HTTPNotFound()
    if ip and ip not in app["casts"]:
        if not device_address(ip):
            raise web.HTTPBadRequest(text=i18n.t("core.invalid_cast_device_address"))
        trial = CastKeeper(ip, await asyncio.to_thread(hub_url, app["settings"], ip), page=app["shown"].get)
        ok = await asyncio.to_thread(trial.recast)
        trial.stop()
        return web.json_response({"ok": ok, "error": trial.last_error})
    keepers = [app["casts"][ip]] if ip else list(app["casts"].values())
    done = await asyncio.gather(*set_casting(app, on, ip or None))
    return web.json_response({"ok": bool(done) and all(done), "error": next((k.last_error for k in keepers if k.last_error), None)})


@routes.get("/api/admin/cast")
async def cast_status(req):
    app = req.app
    check = bool(req.query.get("check"))

    async def screen(cast):
        keeper = app["casts"][cast["ip"]]
        confirmed = cast["ip"] in app["viewers"] and app["shown"].get(cast["ip"]) == cast["show"]
        out = {**keeper.snapshot(), **cast, "url": keeper.hub_url, "page": cast["ip"] in app["viewers"],
               "confirmed": app["shown"].get(cast["ip"]) == cast["show"], "lost": keeper.lost(confirmed),
               "can": access(app["settings"], cast["ip"])}
        if check:
            out["reachable"] = await asyncio.to_thread(reachable, cast["ip"])
        return out

    casts = await asyncio.gather(*(screen(c) for c in app["settings"]["casts"] if c["ip"] in app["casts"]))
    return web.json_response({"url": app["settings"]["hub_url"], "casts": casts}, headers={"Cache-Control": "no-store"})


@routes.get("/api/admin/qr")
async def qr_code(req):
    # The plain page address: no token, and scanning it grants nothing. The device still needs to be allowed.
    import io

    import segno

    # A standalone SVG file (with its namespace): the editor shows it in an <img>, where inline SVG doesn't render.
    out = io.BytesIO()
    url = page_url(req.app["settings"], req.query.get("ip"), req.url.host)
    segno.make(url, error="m").save(out, kind="svg", scale=4, border=2, dark="#141012", light="#d8d0cd", xmldecl=False)
    return web.Response(body=out.getvalue(), content_type="image/svg+xml", headers={"Cache-Control": "no-store"})

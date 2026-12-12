import asyncio

from aiohttp import web

from .. import i18n
from ..cast import CastKeeper, discover, reachable
from ..paths import free_port, local_ip, port_free
from .base import access, device_address
from .preferences import _interfaces

routes = web.RouteTableDef()


@routes.get("/api/admin/network")
async def network(req):
    hub = req.app["settings"]["hub_ip"]
    return web.json_response({"detected": await asyncio.to_thread(local_ip, hub or "192.168.0.1"), "interfaces": _interfaces()})


@routes.get("/api/admin/port")
async def port_check(req):
    value = req.query.get("port", "")
    if value == "random":
        return web.json_response({"port": free_port(), "free": True})
    port = int(value) if value.isdigit() else 0
    current = port == req.app["settings"]["port"]
    return web.json_response({"port": port, "free": 1024 <= port <= 65535 and (current or port_free(port)), "current": current})


@routes.get("/api/admin/discover")
async def discover_route(_):
    try:
        return web.json_response({"devices": await asyncio.to_thread(discover, 5)})
    except Exception as e:
        return web.json_response({"devices": [], "error": str(e) or type(e).__name__})


@routes.post("/api/admin/cast")
async def cast_route(req):
    body = await req.json()
    app = req.app
    ip = str(body.get("ip") or body.get("hub_ip") or "").strip().lower()
    if ip and ip not in app["casts"]:
        if not device_address(ip):
            raise web.HTTPBadRequest(text=i18n.t("core.invalid_cast_device_address"))
        trial = CastKeeper(ip, app["settings"]["hub_url"], page=app["shown"].get)
        ok = await asyncio.to_thread(trial.recast)
        trial.stop()
        return web.json_response({"ok": ok, "error": trial.last_error})
    keepers = [app["casts"][ip]] if ip else list(app["casts"].values())
    action = "uncast" if body.get("action") == "uncast" else "recast"
    done = await asyncio.gather(*(asyncio.to_thread(getattr(k, action)) for k in keepers))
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
    segno.make(req.app["settings"]["hub_url"], error="m").save(out, kind="svg", scale=4, border=2, dark="#141012", light="#d8d0cd", xmldecl=False)
    return web.Response(body=out.getvalue(), content_type="image/svg+xml", headers={"Cache-Control": "no-store"})

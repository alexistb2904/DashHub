import asyncio
import re
import sys

from aiohttp import web

from ..mobile.android import AdbError, private_endpoint

routes = web.RouteTableDef()


@routes.get("/api/admin/android")
async def status(req):
    bridge = req.app["android"]
    return web.json_response({"adb": bool(bridge.adb_path()), "os": sys.platform, "active": bridge.serial, "install": bridge.install,
                              "failures": bridge.failures},
                             headers={"Cache-Control": "no-store"})


@routes.post("/api/admin/android")
async def android_action(req):
    bridge = req.app["android"]
    body = await req.json()
    if not isinstance(body, dict):
        raise web.HTTPBadRequest()
    companion, action = req.app["companion"], body.get("action")
    async with bridge.lock:
        try:
            match action:
                case "scan":
                    return web.json_response({"devices": await bridge.devices()})
                case "pair":
                    code = body.get("code")
                    if not isinstance(code, str) or not re.fullmatch(r"[0-9]{6}", code):
                        raise AdbError("code")
                    await bridge.adb("pair", await asyncio.to_thread(private_endpoint, body.get("endpoint")), input_text=f"{code}\n")
                case "connect":
                    await bridge.adb("connect", await asyncio.to_thread(private_endpoint, body.get("endpoint")))
                case "open":
                    profile = body.get("profile", "")
                    if not isinstance(profile, str) or len(profile) > 128:
                        raise web.HTTPBadRequest()
                    await bridge.start(req.app["settings"], body.get("serial"), profile, req.app["companion"].issue)
                case "install":
                    bridge.begin_install(body.get("serial"))
                case "stop":
                    await bridge.stop(req.app["settings"])
                    companion.sweep(bridge.screen)
                case _:
                    raise web.HTTPBadRequest()
        except AdbError as error:
            if action in ("scan", "pair", "connect", "open", "install", "stop"):
                companion.log(f"ADB {action} failed", reason=str(error))
            return web.json_response({"error": str(error)}, status=422)
    companion.log(f"ADB {action} succeeded")
    return web.json_response({"ok": True})

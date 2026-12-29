import asyncio

from aiohttp import web

from ..displays.old_tablets import APK, install_page

routes = web.RouteTableDef()


@routes.get("/api/admin/old-tablets")
async def status(req):
    return web.json_response(await asyncio.to_thread(req.app["old_tablets"].status), headers={"Cache-Control": "no-store"})


@routes.get("/api/old-tablet/stream")
async def stream(req):
    return await req.app["old_tablets"].stream(req)


@routes.post("/api/old-tablet/touch")
async def touch(req):
    return await req.app["old_tablets"].touch(req)


@routes.get("/old-tablet")
async def page(req):
    return web.Response(text=install_page(req.app["old_tablets"], req.host), content_type="text/html",
                        headers={"Cache-Control": "no-store", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})


@routes.get("/old-tablet.apk")
async def apk(req):
    if not req.app["old_tablets"].on:
        raise web.HTTPNotFound()
    return web.FileResponse(APK, headers={"Content-Type": "application/vnd.android.package-archive",
                                          "Content-Disposition": 'attachment; filename="DashHub-old-tablet.apk"'})

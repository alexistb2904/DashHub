import asyncio
import os
from urllib.parse import urlsplit

from aiohttp import web

from ..dashboard import deck
from ..core import i18n
from ..media import videos
from ..extensions.usage import EDITORS
from .base import NO_CACHE, _device, _host

routes = web.RouteTableDef()


@routes.get("/api/video/status")
async def status(_):
    return web.json_response({"ffmpeg": videos.available()}, headers=NO_CACHE)


def _remote(req):
    """Whether this screen shows pages another machine holds: a video can't go through the link, it carries small messages."""
    host, device = _host(req), _device(req)
    hub = getattr(host, "hub", None)
    if hub is not None and not urlsplit(req.headers.get("Referer", "")).path.startswith(EDITORS) and hub.source_of(device):
        return True
    return bool(host.mirror and (host.mirror.serves(device) or req.query.get("deck") == "server"))


@routes.get("/api/video/{wid}")
async def widget(req):
    """What a video widget needs: whether it can play here, and the videos of its folder."""
    out = {"ffmpeg": videos.available(), "remote": _remote(req), "videos": []}
    w = None if out["remote"] else deck.find(_host(req).deck, req.match_info["wid"])
    if out["ffmpeg"] and w and (roots := videos.folders({"pages": [{"widgets": [w]}]})):
        out["videos"] = list(await asyncio.to_thread(videos.scan, roots.pop()))
    return web.json_response(out, headers=NO_CACHE)


@routes.post("/api/admin/video")
async def upload(req):
    if req.query.get("deck") == "server":
        raise web.HTTPForbidden(text=i18n.t("core.video_upload_here_only"))
    if not videos.available():
        raise web.HTTPServiceUnavailable(text=i18n.t("core.video_needs_ffmpeg"))
    ext = videos.EXTS.get(os.path.splitext(req.query.get("name", ""))[1].lower())
    if not ext:
        raise web.HTTPUnsupportedMediaType(text=i18n.t("core.video_unsupported"))
    too_large = web.HTTPRequestEntityTooLarge(videos.MAX_BYTES, req.content_length or 0, text=i18n.t("core.video_too_large"))
    if (req.content_length or 0) > videos.MAX_BYTES:
        raise too_large
    try:
        name = await videos.receive(req.content, ext)
    except videos.TooLarge:
        raise too_large from None
    except ValueError:
        raise web.HTTPUnsupportedMediaType(text=i18n.t("core.video_unsupported")) from None
    except OSError:
        raise web.HTTPInsufficientStorage(text=i18n.t("core.video_cant_save")) from None
    return web.json_response({"name": name})


@routes.get("/videos/{name}")
async def video(req):
    """A video, as it is or converted. 202 while it is being converted, 415 when it can't be played."""
    name = req.match_info["name"]
    path = videos.find(name)
    if path is None and videos.FOLDER_NAME.fullmatch(name):
        path = await asyncio.to_thread(videos.folder_file, name, videos.folders(_host(req).deck))
    if path is None:
        raise web.HTTPNotFound()
    try:
        out = await videos.ready(name, path)
    except videos.Unplayable:
        raise web.HTTPUnsupportedMediaType(headers=NO_CACHE) from None
    if out is None:
        return web.Response(status=202, headers={**NO_CACHE, "Retry-After": "5"})
    return web.FileResponse(out, headers={"Content-Type": videos.content_type(out), "X-Content-Type-Options": "nosniff",
                                          "Cache-Control": "private, max-age=31536000, immutable"})

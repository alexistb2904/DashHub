"""The pictures: the icons of buttons and programs, the photos, and the folders to take them from."""
import asyncio
import contextlib
import hashlib
import os
import re
import struct
from concurrent.futures import ThreadPoolExecutor

from aiohttp import web

from ..core import i18n
from ..core.paths import ICONS
from ..displays import devices
from ..media import photos
from ..platform.apps import app_icon
from .base import ICON_TYPES, _host, _installed

routes = web.RouteTableDef()


def _app_icon_kind(data):
    return "image/svg+xml" if b"<svg" in data[:2048] else "image/jpeg" if data[:3] == b"\xff\xd8\xff" else "image/png"


def _icon_stem(label):
    return re.sub(r"[^\w.-]", "_", label).strip("._-")[:48] or "app"


def _png_side(data):
    return struct.unpack(">I", data[16:20])[0] if data[:4] == b"\x89PNG" and len(data) > 24 else 0


async def sharpen_icons(app):
    """Icons of programs saved 32 pixels wide get today's picture under the same name, once, so every button and page keeps its icon."""
    done = ICONS / ".sharpened"
    if done.exists():
        return
    small = [p for p in ICONS.glob("*.png") if re.search(r"-[0-9a-f]{16}$", p.stem) and _png_side(p.read_bytes()[:32]) == 32]
    programs = {}
    for program in await _installed(app) if small else []:
        programs.setdefault(_icon_stem(program["name"]), program)
    for path in small:
        if program := programs.get(path.stem[:-17]):
            data = await asyncio.to_thread(app_icon, program.get("exe") or program["path"], program.get("process", ""))
            if data and _png_side(data) > 32:
                path.write_bytes(data)
    done.touch()


def _save_program_icon(data, label):
    if len(data) > 1_000_000:
        raise web.HTTPBadRequest(text=i18n.t("core.image_too_large_1_mb_max"))
    kind = _app_icon_kind(data)
    if kind == "image/png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise web.HTTPUnsupportedMediaType(text=i18n.t("core.unsupported_image_format"))
    suffix = {"image/svg+xml": "svg", "image/jpeg": "jpg", "image/png": "png"}[kind]
    name = f"{_icon_stem(label)}-{hashlib.sha256(data).hexdigest()[:16]}.{suffix}"
    path = ICONS / name
    if not path.exists():
        path.write_bytes(data)
    return name


@routes.get("/api/admin/app-icon")
@routes.post("/api/admin/app-icon")
async def app_icon_route(req):
    data = await asyncio.to_thread(app_icon, req.query.get("path", ""), req.query.get("process", ""))
    if not data:
        raise web.HTTPNotFound()
    if req.method == "POST":
        return web.json_response({"name": _save_program_icon(data, req.query.get("name", ""))})
    return web.Response(body=data, content_type=_app_icon_kind(data), headers={"Cache-Control": "max-age=86400"})


@routes.get("/api/admin/icons")
async def icons(_):
    return web.json_response(sorted(p.name for p in ICONS.glob("*") if p.suffix.lower() in ICON_TYPES))


@routes.post("/api/admin/icon")
async def upload_icon(req):
    name = re.sub(r"[^\w.-]", "_", os.path.basename(req.query.get("name", "")))
    if os.path.splitext(name)[1].lower() not in ICON_TYPES:
        raise web.HTTPBadRequest(text=i18n.t("core.unsupported_image_format"))
    data = await req.read()
    if len(data) > 1_000_000:
        raise web.HTTPBadRequest(text=i18n.t("core.image_too_large_1_mb_max"))
    (ICONS / name).write_bytes(data)
    return web.json_response({"name": name})


@routes.post("/api/admin/photo")
async def upload_photo(req):
    host = _host(req)
    data = await req.clone(client_max_size=photos.MAX_BYTES + 1).read()
    try:
        name = await asyncio.to_thread(photos.store, data)
        if req.query.get("deck") == "server":
            if not (host.mirror and host.mirror.editable):
                raise web.HTTPForbidden(text=i18n.t("core.edit_not_allowed"))
            await host.mirror.push_photo(data)
    except photos.TooLarge:
        raise web.HTTPRequestEntityTooLarge(photos.MAX_BYTES, len(data), text=i18n.t("core.photo_too_large")) from None
    except photos.Full:
        raise web.HTTPInsufficientStorage(text=i18n.t("core.photo_too_many")) from None
    except PermissionError as e:
        raise web.HTTPForbidden(text=str(e)) from None
    except ValueError:
        raise web.HTTPUnsupportedMediaType(text=i18n.t("core.unsupported_image_format")) from None
    except (ConnectionError, TimeoutError):
        raise web.HTTPServiceUnavailable(text=i18n.t("core.server_no_answer")) from None
    return web.json_response({"name": name})


# One copy is made at a time, away from the threads the rest of DashHub shares: a wall asks for many at once.
_resizer = ThreadPoolExecutor(1, thread_name_prefix="photos")


@routes.get("/photos/{name}")
async def photo(req):
    name = req.match_info["name"]
    path = photos.find(name)
    host = _host(req)
    # The first time a screen asks, a linked PC gets the server's photos, and the server those of the pages a PC shares.
    hub = req.app.get("link_hub")
    if path is None and photos.FOLDER_NAME.fullmatch(name):
        path = photos.cached(name) or await asyncio.to_thread(photos.folder_file, name, photos.folders(host.deck))
    if path is None and (photos.NAME.fullmatch(name) or photos.FOLDER_NAME.fullmatch(name)):
        with contextlib.suppress(ConnectionError, TimeoutError, ValueError):
            if host.mirror:
                path = await host.mirror.fetch_photo(name)
            elif hub:
                path = await hub.pc_photo(name, devices.for_ip(req.app, req.remote))
    if path is None:
        raise web.HTTPNotFound()
    # A file of a folder keeps its own name, IMG_1.JPG or photo.jpeg: the type is the one its checked name says.
    ext = name.rsplit(".", 1)[1]
    size = [req.query.get(side) for side in "wh"]
    if all(side in photos.SIDES for side in size):
        copy = photos.CACHE / f"{name}.{'x'.join(size)}.jpg"
        if copy.is_file() or await asyncio.get_running_loop().run_in_executor(_resizer, photos.resize, path, copy, *map(int, size)):
            os.utime(copy)
            path, ext = copy, "jpg"
    return web.FileResponse(path, headers={"Content-Type": photos.TYPES[ext], "X-Content-Type-Options": "nosniff",
                                           "Cache-Control": "private, max-age=31536000, immutable"})


@routes.get("/api/admin/folders")
async def photo_folders(req):
    try:
        return web.json_response(await asyncio.to_thread(photos.browse, req.query.get("path", "")))
    except (OSError, ValueError):
        raise web.HTTPBadRequest(text=i18n.t("core.folder_cant_open")) from None

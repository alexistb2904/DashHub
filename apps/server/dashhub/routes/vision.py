"""Owner-only installation and explicit screen calibration."""
import asyncio
import base64
import io
import binascii
import hashlib
import os
import sys
import tempfile
import threading

from aiohttp import web

from ..screen_vision.packs import OCRPackRequired
from ..screen_vision.studio import REFERENCE, create_automation, format_aspect, grant_source, lookup_monitor, reference_folder, synthetic_plugin
from .base import _host

routes = web.RouteTableDef()
NO_STORE = {"Cache-Control": "no-store"}
CALIBRATION = {"sample", "color", "gauge", "ocr", "digits", "template"}


class PreviewState:
    def __init__(self):
        self.busy = False
        self.last = float("-inf")
        self.picker = None


PREVIEW_STATE = web.AppKey("vision_preview", PreviewState)


@routes.get("/api/admin/vision/ocr")
async def ocr_status(req):
    install = req.app["ocr_install"]
    info = await install.check() if req.query.get("check") == "1" else install.status()
    return web.json_response(info, headers=NO_STORE)


@routes.post("/api/admin/vision/ocr")
async def ocr_install(req):
    try:
        body = await req.json()
    except ValueError:
        raise web.HTTPBadRequest() from None
    if not isinstance(body, dict) or body.get("confirmed") is not True:
        raise web.HTTPBadRequest()
    return web.json_response(req.app["ocr_install"].begin(), headers=NO_STORE)


def image_preview(monitor):
    """Single low-resolution frame, never written to disk."""
    from ..screen_vision.service import check_capture_backend
    check_capture_backend()
    if sys.platform == "darwin":
        from Quartz import CGPreflightScreenCaptureAccess
        if not CGPreflightScreenCaptureAccess():
            raise PermissionError("Grant DashHub Screen Recording in macOS System Settings")
    import mss
    from PIL import Image
    with mss.MSS() as cap:
        if monitor >= len(cap.monitors):
            raise ValueError("Selected display is unavailable")
        display = cap.monitors[monitor]
        width, height = display["width"], display["height"]
        if width * height > 35_000_000:
            raise ValueError("Display is too large to preview")
        shot = cap.grab(display)
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
    img.thumbnail((960, 600), Image.Resampling.BILINEAR)
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=78)
    encoded = base64.b64encode(out.getvalue()).decode("ascii")
    return {"image": "data:image/jpeg;base64," + encoded, "width": width, "height": height,
            "aspect": format_aspect(width, height)}


@routes.post("/api/admin/vision/preview")
async def preview(req):
    # Busy and cooldown checks also prevent a client from turning this into
    # a continuous screenshot stream. Admin role + origin are checked globally.
    try:
        body = await req.json()
        monitor = lookup_monitor(body["monitor"])
    except (ValueError, KeyError, TypeError):
        return web.json_response({"error": "invalid_monitor"}, status=400, headers=NO_STORE)
    now = asyncio.get_running_loop().time()
    state = req.app[PREVIEW_STATE]
    if state.busy or now - state.last < 1:
        return web.json_response({"error": "preview_busy"}, status=429, headers=NO_STORE)
    state.busy = True
    state.last = now
    task = asyncio.create_task(asyncio.to_thread(image_preview, monitor))
    try:
        return web.json_response(await asyncio.shield(task), headers=NO_STORE)
    except asyncio.CancelledError:
        await asyncio.gather(task, return_exceptions=True)
        raise
    except (OSError, ValueError, RuntimeError) as exc:
        return web.json_response({"error": "capture_unavailable", "message": str(exc)},
                                 status=422, headers=NO_STORE)
    finally:
        state.busy = False


@routes.post("/api/admin/vision/pick-color")
async def pick_screen_color(req):
    try:
        body = await req.json()
    except ValueError:
        raise web.HTTPBadRequest(headers=NO_STORE) from None
    if not isinstance(body, dict) or body.get("confirmed") is not True:
        raise web.HTTPBadRequest(headers=NO_STORE)
    state = req.app[PREVIEW_STATE]
    if state.picker is not None:
        raise web.HTTPConflict(headers=NO_STORE)
    from ..screen_vision.picker import pick

    cancel = state.picker = threading.Event()
    task = asyncio.create_task(pick(cancel))
    try:
        while not task.done():
            if req.transport is None or req.transport.is_closing() or req.app["stop"].is_set():
                cancel.set()
            await asyncio.wait({task}, timeout=.1)
        return web.json_response({"rgb": task.result()}, headers=NO_STORE)
    except (OSError, RuntimeError) as exc:
        return web.json_response({"error": "capture_unavailable", "message": str(exc)},
                                 status=422, headers=NO_STORE)
    finally:
        cancel.set()
        await asyncio.gather(task, return_exceptions=True)
        state.picker = None


@routes.post("/api/admin/vision/calibrate")
async def calibrate(req):
    try:
        body = await req.json()
        if not isinstance(body, dict):
            raise ValueError("invalid calibration")
        host = _host(req)
        folder = None
        if "plugin" in body:
            from ..screen_vision.profiles import slot_spec
            name, slot = body["plugin"], body["slot"]
            if not isinstance(name, str) or not isinstance(slot, str):
                raise ValueError("invalid slot")
            extension = host.plugins.get(name)
            if not extension:
                raise ValueError("unknown extension")
            spec = slot_spec(extension, slot, body["region"])
            folder = extension.folder
        else:
            if body.get("mode") not in CALIBRATION:
                raise ValueError("invalid calibration mode")
            spec = {"kind": body["mode"], "region": body["region"]}
            if spec["kind"] == "template":
                asset = body.get("image")
                if not isinstance(asset, str) or not REFERENCE.fullmatch(asset):
                    raise ValueError("invalid_reference")
                spec["image"], folder = asset, reference_folder(host)
            for key in ("rgb", "tolerance", "direction", "coverage", "threshold", "detect"):
                if key in body:
                    spec[key] = body[key]
        probe = synthetic_plugin(host, "__vision_calibration", folder)
        reply = await host.vision.read(probe, {"probe": spec}, monitor=body.get("monitor", 1), hz=8)
        return web.json_response({"result": reply["probe"]}, headers=NO_STORE)
    except OCRPackRequired:
        return web.json_response({"error": "ocr_pack_required"}, status=409, headers=NO_STORE)
    except (ValueError, KeyError, TypeError):
        return web.json_response({"error": "invalid_calibration"}, status=400, headers=NO_STORE)
    except (OSError, RuntimeError) as exc:
        return web.json_response({"error": "capture_unavailable", "message": str(exc)},
                                 status=422, headers=NO_STORE)


@routes.post("/api/admin/vision/automations")
async def create_rule(req):
    host = _host(req)
    try:
        body = await req.json()
        aid = create_automation(host, body)
    except (ValueError, KeyError, TypeError) as exc:
        return web.json_response({"error": str(exc) if isinstance(exc, ValueError) else "invalid_automation"},
                                 status=400, headers=NO_STORE)
    return web.json_response({"id": aid, "deck": host.deck}, status=201, headers=NO_STORE)

@routes.post("/api/admin/vision/source")
async def authorize_source(req):
    try:
        probe = grant_source(_host(req), await req.json())
    except (ValueError, KeyError, TypeError, OSError) as exc:
        error = str(exc)
        if error not in {"invalid_automation", "too_many_rules", "preview_required", "invalid_reference"}:
            error = "invalid_vision_source"
        return web.json_response({"error": error}, status=400, headers=NO_STORE)
    return web.json_response({"source": probe}, headers=NO_STORE)


def _store_reference(folder, encoded):
    """Keep only a bounded, decoded raster; strip all metadata and path input."""
    from PIL import Image, ImageOps

    data = base64.b64decode(encoded, validate=True)
    if len(data) > 512 * 1024:
        raise ValueError("too_large")
    with Image.open(io.BytesIO(data), formats=["PNG", "JPEG"]) as raw:
        if not 3 <= raw.width <= 512 or not 3 <= raw.height <= 512:
            raise ValueError("invalid_dimensions")
        image = ImageOps.exif_transpose(raw).convert("L")
    low, high = image.getextrema()
    if high - low < 2:
        raise ValueError("uniform_template")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    png = buffer.getvalue()
    name = hashlib.sha256(png).hexdigest() + ".png"
    folder.mkdir(parents=True, exist_ok=True)
    if (folder / name).is_file():
        return name
    if sum(1 for _ in folder.glob("*.png")) >= 64:
        raise ValueError("too_many_references")
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as file:
            tmp = file.name
            file.write(png)
        os.replace(tmp, folder / name)
    finally:
        if tmp is not None and os.path.exists(tmp):
            os.unlink(tmp)
    return name


@routes.post("/api/admin/vision/reference")
async def store_reference(req):
    from PIL import Image
    try:
        body = await req.json()
        encoded = body.get("image") if isinstance(body, dict) else None
        if not isinstance(encoded, str) or len(encoded) > 700_000:
            raise ValueError("too_large")
        # A local user chooses the reference explicitly; files are not served
        # through public asset paths or included in the exported deck.
        name = await asyncio.to_thread(_store_reference, reference_folder(_host(req)), encoded)
    except (ValueError, OSError, binascii.Error, Image.DecompressionBombError) as exc:
        error = str(exc)
        if error not in {"too_large", "invalid_dimensions", "uniform_template", "too_many_references"}:
            error = "invalid_reference"
        return web.json_response({"error": error}, status=400, headers=NO_STORE)
    return web.json_response({"image": name}, headers=NO_STORE)

"""The assistant of the editor. Every route is the owner's: guard() keeps /api/admin/ for them."""
import html
import json

from aiohttp import web

from ..core import i18n
from ..ai.assistant import ProviderError
from ..ai.chatgpt import CALLBACK, SignInError
from ..ai.dictation import MAX_SECONDS, MODELS, RATE

routes = web.RouteTableDef()
NO_STORE = {"Cache-Control": "no-store"}
MAX_QUESTION = 20_000


def _status(req):
    return web.json_response(req.app["assistant"].status(), headers=NO_STORE)


async def _body(req):
    try:
        body = await req.json()
    except ValueError:
        raise web.HTTPBadRequest() from None
    if not isinstance(body, dict):
        raise web.HTTPBadRequest()
    return body


@routes.get("/api/admin/assistant")
async def status(req):
    return _status(req)


@routes.put("/api/admin/assistant")
async def configure(req):
    try:
        req.app["assistant"].configure(await _body(req))
    except ValueError as e:
        raise web.HTTPBadRequest(text=str(e)) from None
    return _status(req)


@routes.get("/api/admin/assistant/models")
async def models(req):
    try:
        return web.json_response(await req.app["assistant"].models(), headers=NO_STORE)
    except (ProviderError, SignInError) as e:
        raise web.HTTPBadGateway(text=str(e)) from None
    except (ValueError, KeyError, TypeError, AttributeError):
        raise web.HTTPBadGateway(text=i18n.t("core.assistant_unreadable")) from None


@routes.get("/api/admin/assistant/chatgpt/usage")
async def usage(req):
    return web.json_response(await req.app["assistant"].chatgpt.usage(), headers=NO_STORE)


@routes.post("/api/admin/assistant/chatgpt")
async def sign_in(req):
    if req.app["settings"].get("_server"):
        raise web.HTTPForbidden()
    return web.json_response({"url": req.app["assistant"].chatgpt.begin(req.app["settings"]["port"], (await _body(req)).get("other") is True)}, headers=NO_STORE)


@routes.delete("/api/admin/assistant/chatgpt")
async def sign_out(req):
    await req.app["assistant"].chatgpt.sign_out()
    return _status(req)


@routes.get(CALLBACK)
async def signed_in(req):
    try:
        await req.app["assistant"].chatgpt.finish(req.query)
        title, body, code = i18n.t("core.assistant_signed_in"), i18n.t("core.assistant_close_tab"), 200
    except SignInError as e:
        title, body, code = str(e), i18n.t("core.assistant_close_tab"), 400
    page = (f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>DashHub</title>'
            f'<body style="font:16px/1.5 system-ui;color-scheme:light dark;max-width:32rem;margin:20vh auto;padding:0 1.5rem"><h1 style="font-size:1.4rem">{html.escape(title)}</h1>'
            f'<p>{html.escape(body)}</p>')
    return web.Response(text=page, status=code, content_type="text/html",
                        headers={**NO_STORE, "Referrer-Policy": "no-referrer", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})


@routes.post("/api/admin/assistant/chat")
async def chat(req):
    body = await _body(req)
    text = str(body.get("text") or "").strip()
    if not text or len(text) > MAX_QUESTION:
        raise web.HTTPBadRequest()
    out = web.StreamResponse(headers={**NO_STORE, "Content-Type": "application/x-ndjson", "X-Accel-Buffering": "no"})
    await out.prepare(req)

    async def emit(event):
        await out.write(json.dumps(event, ensure_ascii=False).encode("utf-8", "replace") + b"\n")

    await req.app["assistant"].chat(text, emit, page=body.get("page"), selected=body.get("selected"), fresh=body.get("fresh") is True)
    return out


@routes.post("/api/admin/assistant/stop")
async def stop(req):
    await req.app["assistant"].stop()
    return web.json_response({})


@routes.post("/api/admin/assistant/answer")
async def answer(req):
    body = await _body(req)
    try:
        req.app["assistant"].answer(body.get("id"), body.get("yes") is True)
    except LookupError:
        raise web.HTTPNotFound() from None
    return web.json_response({})


@routes.post("/api/admin/assistant/dictation")
async def install(req):
    body = await _body(req)
    if body.get("model") not in MODELS or body.get("confirmed") is not True:
        raise web.HTTPBadRequest()
    req.app["assistant"].dictation.begin(body["model"])
    return _status(req)


@routes.delete("/api/admin/assistant/dictation")
async def remove(req):
    await req.app["assistant"].dictation.remove()
    return _status(req)


@routes.post("/api/admin/assistant/dictation/text")
async def dictate(req):
    # Longer than the other bodies DashHub accepts, so it is read here with a limit of its own.
    pcm = bytearray()
    async for chunk in req.content.iter_chunked(1 << 16):
        pcm += chunk
        if len(pcm) > MAX_SECONDS * RATE * 4:
            raise web.HTTPRequestEntityTooLarge(max_size=MAX_SECONDS * RATE * 4, actual_size=len(pcm))
    if not pcm or len(pcm) % 4:
        raise web.HTTPBadRequest()
    try:
        return web.json_response({"text": await req.app["assistant"].dictation.text(bytes(pcm))}, headers=NO_STORE)
    except (LookupError, RuntimeError) as e:
        raise web.HTTPConflict(text=str(e)) from None

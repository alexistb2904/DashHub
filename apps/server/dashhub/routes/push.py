"""Webhook endpoints: other programs push values, notifications and page changes to the screens.

    POST|PUT /api/push/<key>    a value, as plain text, a number or a JSON object ({value, title, sub, unit, icon,
                                level, progress, items, ttl, add, history}); ?ttl=<seconds> makes it expire
    POST     /api/push          several values at once: {"<key>": <body>, ...}, 50 at most
    GET      /api/push          every webhook value
    GET      /api/push/<key>    one value
    DELETE   /api/push/<key>    removes one value
    POST     /api/notify        a banner: {title, text, level, page, sticky, sound}
    POST     /api/goto/<page>   shows a page (its id, its number from 1, next or prev) on every screen
    POST     /api/run/<seq>     runs a sequence the owner listed in the extension's settings

From the PC no key is needed. Another machine on the network needs a key from the Webhooks extension
(Authorization: Bearer <key>, or ?token=<key>) and the "Accept webhooks from other machines" switch. The webhook key
opens these endpoints only; the read key opens the two GET endpoints only. The checks are in routes/base.py (webhook()).
"""

import json

from aiohttp import web

from ..core import i18n
from ..api import read_capped
from .base import _host

routes = web.RouteTableDef()
MAX_BODY = 64 * 1024


def _plugin(req):
    host = _host(req)
    plugin = host.plugins.get("push")
    if not plugin or not host.enabled(plugin) or not hasattr(plugin, "put"):
        raise web.HTTPServiceUnavailable(text=i18n.t("core.push_turn_on") + "\n")
    return plugin


async def _body(req):
    if req.content_length and req.content_length > MAX_BODY:
        raise web.HTTPRequestEntityTooLarge(max_size=MAX_BODY, actual_size=req.content_length)
    raw = await read_capped(req, MAX_BODY)
    if len(raw) > MAX_BODY:
        raise web.HTTPRequestEntityTooLarge(max_size=MAX_BODY, actual_size=len(raw))
    text = raw.decode("utf-8", "replace")
    kind = req.content_type or ""
    if "json" in kind or text.lstrip().startswith(("{", "[")):
        try:
            return json.loads(text) if text.strip() else {}
        except json.JSONDecodeError:
            if "json" in kind:
                raise web.HTTPBadRequest(text=i18n.t("core.push_bad_json") + "\n") from None
    if kind == "application/x-www-form-urlencoded" and "value" in (form := await _form(text)):
        return form
    return text


async def _form(text):
    from urllib.parse import parse_qsl

    return dict(parse_qsl(text))


def _bad(e):
    return web.HTTPBadRequest(text=f"{e}\n")


def _logged(handler):
    """Keeps each call in the extension's short list of recent calls, refused ones too. The path has no query, so a ?token never lands there."""
    async def wrapped(req):
        try:
            resp = await handler(req)
        except web.HTTPException as e:
            _note(req, e.status, e.text)
            raise
        _note(req, resp.status, "")
        return resp
    return wrapped


def _note(req, status, error):
    plugin = _host(req).plugins.get("push")
    if plugin is not None and hasattr(plugin, "note_call"):
        plugin.note_call(req.method, req.path, req.remote, status, error)


@routes.post("/api/push/{key}")
@routes.put("/api/push/{key}")
@_logged
async def push_value(req):
    plugin = _plugin(req)
    try:
        entry = await plugin.put(req.match_info["key"], await _body(req), req.query.get("ttl"))
    except ValueError as e:
        raise _bad(e) from None
    return web.json_response({"ok": True, "key": req.match_info["key"], **entry})


@routes.post("/api/push")
@_logged
async def push_many(req):
    plugin = _plugin(req)
    body = await _body(req)
    try:
        entries = await plugin.put_many(body, req.query.get("ttl"))
    except ValueError as e:
        raise _bad(e) from None
    return web.json_response({"ok": True, "values": entries})


@routes.get("/api/push")
async def push_list(req):
    return web.json_response(_plugin(req).listing())


@routes.get("/api/push/{key}")
async def push_get(req):
    value = _plugin(req).listing().get(req.match_info["key"])
    if value is None:
        raise web.HTTPNotFound()
    return web.json_response(value)


@routes.delete("/api/push/{key}")
@_logged
async def push_delete(req):
    if not await _plugin(req).remove(req.match_info["key"]):
        raise web.HTTPNotFound()
    return web.json_response({"ok": True})


@routes.post("/api/notify")
@_logged
async def push_notify(req):
    body = await _body(req)
    if isinstance(body, str):
        body = {"title": body.strip()[:120]}
    if not isinstance(body, dict) or not (body.get("title") or body.get("text")):
        raise _bad("Give a title or a text.")
    return web.json_response(_plugin(req).notify_from(body))


@routes.post("/api/goto/{page}")
@_logged
async def push_goto(req):
    _plugin(req)
    host = _host(req)
    page = req.match_info["page"]
    pages = host.deck.get("pages") or []
    if page not in ("next", "prev"):
        if page.isdigit() and 1 <= int(page) <= len(pages):
            page = pages[int(page) - 1].get("id")
        elif not any(p.get("id") == page for p in pages):
            raise web.HTTPNotFound(text="No page with that id or number.\n")
    host.publish("client", [{"do": "flow.page", "page": page}])
    return web.json_response({"ok": True, "page": page})


@routes.post("/api/run/{sequence}")
@_logged
async def push_run(req):
    plugin = _plugin(req)
    host = _host(req)
    name = req.match_info["sequence"]
    if req.get("role") == "admin":
        found = next((s["id"] for s in host.deck.get("sequences", []) or [] if name in (s.get("id"), s.get("name"))), None)
    else:
        found = plugin.runnable(name)
    if not found:
        # Same answer for a sequence that doesn't exist and one that isn't allowed, so the names can't be probed.
        raise web.HTTPNotFound(text="No sequence with that id or name is open to webhooks.\n")
    out = await host.run([{"do": "flow.call", "sequence": found}])
    if out.get("client"):
        host.publish("client", out["client"])
    return web.json_response({"ok": not out.get("errors"), "sequence": found, "errors": out.get("errors", [])})


@routes.get("/api/admin/push/calls")
async def push_calls(req):
    plugin = _host(req).plugins.get("push")
    return web.json_response(list(reversed(getattr(plugin, "calls", None) or [])))

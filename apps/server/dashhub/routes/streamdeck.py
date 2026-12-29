import asyncio
import json

from aiohttp import web

from ..stream_deck import hardware, keyart, streamdeck
from .base import _host

routes = web.RouteTableDef()
NO_STORE = {"Cache-Control": "no-store"}


def _decks(req) -> streamdeck.StreamDecks:
    return req.app["streamdeck"]


async def _body(req):
    try:
        body = await req.json()
    except ValueError:
        raise web.HTTPBadRequest() from None
    if not isinstance(body, dict):
        raise web.HTTPBadRequest()
    return body


def _picture(data):
    if not data:
        raise web.HTTPNotFound()
    return web.Response(body=data, content_type="image/png", headers=NO_STORE)


def _answer(decks):
    return web.json_response({"ok": True, "status": decks.status()}, headers=NO_STORE)


@routes.get("/api/admin/streamdeck")
async def about(req):
    from ..dashboard import catalogue

    decks = _decks(req)
    decks.nudge()
    return web.json_response({"models": hardware.models(), "support": keyart.support(_host(req)), "status": decks.status(),
                              "presets": catalogue.deck_pages(catalogue.Context(_host(req)))}, headers=NO_STORE)


@routes.post("/api/admin/streamdeck/presets")
async def preset(req):
    from ..dashboard import catalogue

    host, body = _host(req), await _body(req)
    grid = body.get("grid") if isinstance(body.get("grid"), dict) else host.deck.get("streamdeck") or {}
    try:
        cols, rows = min(max(int(grid.get("cols", 5)), 1), 16), min(max(int(grid.get("rows", 3)), 1), 8)
        dials = min(max(int(grid.get("dials") or 0), 0), cols)
    except (TypeError, ValueError):
        raise web.HTTPBadRequest() from None
    if body.get("id") not in catalogue.DECK_PAGES:
        raise web.HTTPBadRequest()
    page = catalogue.deck_page(body["id"], catalogue.Context(host), cols, rows, dials)
    return web.json_response({"ok": True, "status": _decks(req).status(), "page": page}, headers=NO_STORE)


@routes.get("/api/admin/streamdeck/marks")
async def marks(req):
    decks = _decks(req)
    decks.watched()
    return web.json_response({"marks": decks.marks(req.query.get("page", "")), "status": decks.status()}, headers=NO_STORE)


@routes.get("/api/admin/streamdeck/render.png")
async def render(req):
    host, decks = _host(req), _decks(req)
    if req.query.get("id"):
        from ..dashboard import deck

        widget = deck.find(host.deck, req.query["id"])
    else:
        try:
            widget = json.loads(req.query.get("w", ""))
        except ValueError:
            widget = None
    if not isinstance(widget, dict):
        raise web.HTTPNotFound()
    return _picture(await asyncio.to_thread(decks.preview, widget))


@routes.get("/api/admin/streamdeck/key.png")
async def key(req):
    try:
        number = min(max(int(req.query["key"]), 0), 127)
    except (KeyError, ValueError):
        raise web.HTTPBadRequest() from None
    signature = _decks(req).key_face(number, "blank" in req.query)
    return _picture(signature and await asyncio.to_thread(streamdeck.png, signature))


@routes.post("/api/admin/streamdeck/choice")
async def choice(req):
    decks = _decks(req)
    decks.save(**{"yield": (await _body(req)).get("keep") is True})
    return _answer(decks)


@routes.post("/api/admin/streamdeck/quit-elgato")
async def quit_elgato(req):
    decks = _decks(req)
    await decks.quit_elgato()
    return _answer(decks)


@routes.post("/api/admin/streamdeck/page")
async def page(req):
    decks = _decks(req)
    decks.go(str((await _body(req)).get("id", "")))
    return _answer(decks)


@routes.post("/api/admin/streamdeck/sim")
async def sim(req):
    decks, body = _decks(req), await _body(req)
    for key in ("plugged", "busy", "elgato"):
        if isinstance(body.get(key), bool):
            setattr(decks.sim, key, body[key])
    if isinstance(body.get("on"), bool):
        decks.save(sim=body["on"])
    if body.get("model") in decks.sim.MODELS:
        decks.sim.shape(body["model"])
        decks.save(sim_model=body["model"])
    decks.nudge()
    return _answer(decks)


@routes.post("/api/admin/streamdeck/sim/key")
async def sim_key(req):
    decks, body = _decks(req), await _body(req)
    key = body.get("key")
    if not decks.simulated() or not isinstance(key, int) or not 0 <= key < decks.sim.KEYS:
        raise web.HTTPBadRequest()
    decks.sim.press(key, body.get("down") is True)
    return _answer(decks)


@routes.post("/api/admin/streamdeck/sim/dial")
async def sim_dial(req):
    decks, body = _decks(req), await _body(req)
    dial, turn = body.get("dial"), body.get("turn")
    if not decks.simulated() or not isinstance(dial, int) or not 0 <= dial < decks.sim.DIALS:
        raise web.HTTPBadRequest()
    if isinstance(turn, int) and 0 < abs(turn) <= 20:
        decks.sim.turn(dial, turn)
    else:
        decks.sim.push(dial, body.get("down") is True)
    return _answer(decks)


@routes.post("/api/admin/streamdeck/sim/touch")
async def sim_touch(req):
    decks, body = _decks(req), await _body(req)
    x, to = body.get("x"), body.get("to")
    wide = decks.sim.DIALS * 200
    if not decks.simulated() or not isinstance(x, int) or not 0 <= x < wide or not (to is None or isinstance(to, int) and 0 <= to < wide):
        raise web.HTTPBadRequest()
    decks.sim.touch(x, body.get("long") is True, to)
    return _answer(decks)

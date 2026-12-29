import asyncio
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from aiohttp import web  # noqa: E402


async def notification_tap():
    from aiohttp.test_utils import TestClient, TestServer

    from dashhub.routes import screen

    ran = []

    async def run(actions):
        ran.append(actions)
        return {"client": [], "errors": []}

    app = web.Application()
    app.add_routes(screen.routes)
    app["host"] = SimpleNamespace(taps={"x17.5": [{"do": "notifications.open_app", "id": "7"}]}, deck={"pages": []}, run=run,
                                  deck_for=lambda device: {"pages": []})
    async with TestClient(TestServer(app)) as client:
        assert (await client.post("/api/tap/x17.5")).status == 200
        assert ran == [[{"do": "notifications.open_app", "id": "7"}]]
        assert (await client.post("/api/tap/nothing")).status == 404 and len(ran) == 1


asyncio.run(notification_tap())


async def web_app_manifest():
    from aiohttp.test_utils import TestClient, TestServer

    from dashhub import web as hub

    app = web.Application()
    app.add_routes(hub.routes)
    async with TestClient(TestServer(app)) as client:
        resp = await client.get("/manifest.webmanifest")
        assert resp.status == 200 and resp.content_type == "application/manifest+json"
        plain = await resp.json(content_type=None)
        assert plain["start_url"] == plain["id"] == "/" and plain["scope"] == "/" and plain["display"] == "fullscreen"
        assert plain["theme_color"] == plain["background_color"] == "#08070d"
        assert {i["purpose"] for i in plain["icons"]} == {"any", "maskable"} and all(i["src"].startswith("/app-icons/") for i in plain["icons"])
        pinned = await (await client.get("/manifest.webmanifest", params={"pages": "a,b", "x": "javascript:1"})).json(content_type=None)
        assert pinned["start_url"] == pinned["id"] == "/?pages=a,b"
        profile = await (await client.get("/manifest.webmanifest", params={"profile": "p1&x=<y>"})).json(content_type=None)
        assert profile["start_url"] == "/?profile=p1%26x%3D%3Cy%3E"


asyncio.run(web_app_manifest())


async def json_bodies():
    from aiohttp.test_utils import TestClient, TestServer

    from dashhub.routes.base import json_object

    async def echo(req):
        return web.json_response(await json_object(req))

    app = web.Application()
    app.router.add_post("/", echo)
    async with TestClient(TestServer(app)) as client:
        assert (await client.post("/", data="not json")).status == (await client.post("/", json=[1])).status == 400
        assert await (await client.post("/", json={"a": 1})).json() == {"a": 1}


asyncio.run(json_bodies())

print("web routes: ok")

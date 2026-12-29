import asyncio
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub import web as hub

folder = Path(tempfile.mkdtemp())
(folder / "index.html").write_text("<p>screen</p>", encoding="utf-8")
(folder / "edit.html").write_text("<p>editor</p>", encoding="utf-8")
hub.WEB = folder
onboarded = {"onboarded": False}
hub.raw_settings = lambda: onboarded


async def main():
    app = web.Application()
    app.router.add_get("/", hub.hub_page)
    app.router.add_get("/edit", hub.edit_page)
    app["settings"] = {}
    app["host"] = SimpleNamespace(mirror=None)
    client = TestClient(TestServer(app, host="127.0.0.1"))
    await client.start_server()
    try:
        async def get(path="/", dest="document"):
            return await client.get(path, headers={"Sec-Fetch-Dest": dest} if dest else {}, allow_redirects=False)

        first = await get()
        assert first.status == 302 and first.headers["Location"] == "/setup", "the owner on this PC goes to the assistant"
        assert (await get(dest="iframe")).status == 200, "the assistant's own preview frame keeps the page"
        assert (await get(dest=None)).status == 200, "a client that does not say what it loads keeps the page"
        assert (await get("/?profile=x")).status == 200, "a pinned screen keeps the page"
        editor = await get("/edit?install=weather-plus")
        assert editor.status == 302 and editor.headers["Location"] == "/setup?install=weather-plus", "the assistant comes before the editor and keeps the extension asked for"
        app["settings"]["_server"] = True
        assert (await get()).status == 200, "a server never sends its screens to the assistant"
        assert (await get("/edit")).status == 200, "nor its owner"
        app["settings"].pop("_server")
        onboarded["onboarded"] = True
        assert (await get()).status == 200, "once set up, / is the screen page again"
        assert (await get("/edit?install=weather-plus")).status == 200, "and the editor opens"
    finally:
        await client.close()


asyncio.run(main())
print("root page: ok")

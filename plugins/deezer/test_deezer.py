import asyncio
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "apps" / "server"), str(HERE.parent)]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
from dashhub.extensions.host import Host as Real  # noqa: E402
from deezer import link  # noqa: E402
from deezer.plugin import Deezer, entry, picture  # noqa: E402

COVER = "0123456789abcdef0123456789abcdef"
NOW = {"id": "7", "title": "Song", "artist": "Band", "album": "Album", "picture": COVER, "playing": True, "pos": 12, "dur": 200, "shuffle": False, "repeat": 1,
       "volume": 0.5, "radio": False, "seek": True, "liked": True}


class App:
    """Deezer's window, as the tools of web developers see it."""

    def __init__(self):
        self.calls, self.answers, self.pages, self.port = [], {"state": NOW}, None, 0

    async def targets(self, _req):
        return web.json_response(self.pages or [{"url": "https://evil.test/deezer.com", "webSocketDebuggerUrl": f"ws://127.0.0.1:{self.port}/bad"},
                                                {"url": "https://www.deezer.com/fr/", "webSocketDebuggerUrl": f"ws://127.0.0.1:{self.port}/page"}])

    async def page(self, req):
        ws = web.WebSocketResponse()
        await ws.prepare(req)
        async for msg in ws:
            ask = json.loads(msg.data)
            assert ask["method"] == "Runtime.evaluate" and ask["params"]["awaitPromise"] and ask["params"]["expression"].startswith("(async (op, args) =>")
            op, args = json.loads("[" + re.search(r'\}\)\(("\w+", \{.*\})\)$', ask["params"]["expression"], re.S)[1] + "]")
            self.calls.append((op, args))
            answer = self.answers.get(op)
            await ws.send_json({"method": "Some.event"})
            value = answer if isinstance(answer, dict) and "problem" in answer else {"result": answer}
            await ws.send_json({"id": ask["id"], "result": {"result": {"value": value}}})
        return ws


class Host:
    def __init__(self, http):
        self.http, self.state, self.data, self.deck = http, {}, Path(tempfile.mkdtemp()), None

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass


async def fails(call, problem):
    try:
        await call
    except Exception as e:
        assert getattr(e, "problem", None) == problem, repr(e)
        return str(e)
    raise AssertionError("did not fail")


async def main():
    assert picture(COVER).endswith("-80-0-0.jpg") and picture("../x") is None
    assert entry({"SNG_ID": 3, "SNG_TITLE": "Song", "VERSION": "(Live)", "ART_NAME": "Band", "DURATION": "61"}, "track")["name"] == "Song (Live)"

    app = App()
    site = web.Application()
    site.router.add_get("/json/list", app.targets)
    site.router.add_get("/page", app.page)
    runner = web.AppRunner(site)
    await runner.setup()
    server = web.TCPSite(runner, "127.0.0.1", 0)
    await server.start()
    app.port = server._server.sockets[0].getsockname()[1]
    async with aiohttp.ClientSession() as http:
        host = Host(http)
        deezer = Deezer(host, HERE)
        await deezer.start()
        deezer.page, deezer.shelf = link.Page(http, app.port), link.Page(http, app.port)

        first = await deezer.poll()
        assert first["connected"] and first["track"] == "Song" and first["repeat"] == "all" and first["liked"] and first["can"] == ["like", "repeat", "seek", "shuffle", "volume"]
        assert (await deezer.poll())["at"] == first["at"], "the screens count the seconds themselves"
        app.answers["state"] = {**NOW, "pos": 90}
        assert (await deezer.poll())["pos"] == 90

        await deezer.toggle()
        assert app.calls[-1][0] == "pause" and host.state["deezer"]["playing"] is False
        await deezer.repeat()
        assert app.calls[-1] == ("repeat", {"value": 2}) and host.state["deezer"]["repeat"] == "one"
        await deezer.like()
        assert app.calls[-1] == ("like", {"value": False}) and host.state["deezer"]["liked"] is False
        await deezer.volume(3)
        assert app.calls[-1] == ("volume", {"value": 1.0})

        await deezer.play("https://www.deezer.com/fr/playlist/42?utm=x")
        assert app.calls[-1] == ("start", {"type": "playlist", "id": "42", "index": 0, "track": None})
        await deezer.play("track:9", within="album:5", at=3)
        assert app.calls[-1] == ("start", {"type": "album", "id": "5", "index": 3, "track": "9"})
        await deezer.play("track:9", within="loved", at=1)
        assert app.calls[-1][1]["type"] == "loved"
        await deezer.flow()
        assert app.calls[-1][1]["type"] == "flow"
        await fails(deezer.play("something"), "unknown")
        meta = deezer.declared("action")["play"]
        run = SimpleNamespace(aimed=lambda _do: None, mirror=None, actions={"deezer.play": meta}, usage=SimpleNamespace(touch=lambda _id: None),
                              plugins={"deezer": deezer}, kick=lambda *_: None)
        assert not (await Real.run(run, [{"do": "deezer.play", "uri": "track:-9", "within": "album:5", "at": 3}]))["errors"]
        assert app.calls[-1] == ("start", {"type": "album", "id": "5", "index": 3, "track": "-9"}), "a tap in a list keeps its list and its place"

        app.answers["state"] = {**NOW, "playing": False}
        deezer.now, deezer.polled = {}, float("-inf")
        await deezer.toggle()
        assert app.calls[-1][0] == "play", "a hotkey reads the app first when no screen shows it"
        app.answers["state"] = NOW

        app.answers["browse"] = {"data": [{"SNG_ID": 1, "SNG_TITLE": "A"}, {"SNG_ID": 2, "SNG_TITLE": "B"}], "total": 5}
        shelf = await deezer.browse("tracks", "")
        assert [c["uri"] for c in shelf["items"]] == ["track:1", "track:2"] and shelf["within"] == "loved" and shelf["next"] == "2"
        app.answers["search"] = None
        assert await deezer.search("x", ("track", "album")) == {"track": [], "album": []}

        view = {"remote": "10.0.0.9", "query": {"view": "tracks"}, "get": lambda _key: "view"}
        try:
            await deezer._browse(SimpleNamespace(**view))
            raise AssertionError("a screen that only watches must not browse")
        except web.HTTPForbidden:
            pass

        app.answers["state"] = {**NOW, "radio": True}
        await deezer.poll()
        await fails(deezer.shuffle(), "unsupported")

        app.answers["state"] = {"problem": "signed_out"}
        out = await deezer.poll()
        assert not out["connected"] and out["problem"] == "signed_out" and "Deezer" in deezer.status()[1]

        await deezer.page.close()
        app.pages = [{"url": "https://deezer.com.evil.test/", "webSocketDebuggerUrl": f"ws://127.0.0.1:{app.port}/page"},
                     {"url": "https://www.deezer.com/", "webSocketDebuggerUrl": "ws://10.0.0.1:80/page"}]
        asked = len(app.calls)
        assert (await deezer.poll())["problem"] == "starting" and len(app.calls) == asked, "only a page of Deezer is given a script"

        await deezer.page.close()
        await deezer.shelf.close()
        await runner.cleanup()
        born = SimpleNamespace(pid=1, info={"create_time": 0})
        link.running, restarts = lambda: [], []
        assert (await deezer.poll())["problem"] == "closed"
        link.running, deezer.looked = lambda: [born], 0
        deezer.config["relink"] = True

        async def again():
            restarts.append(1)

        real, deezer.open = deezer.open, again
        assert (await deezer.poll())["problem"] == "unlinked" and not restarts, "an app that has long been open is left alone"
        import time
        born.info["create_time"] = time.time()
        await deezer.poll()
        await deezer.poll()
        assert len(restarts) == 1, "once per run of Deezer"

        async def no_port(_op):
            raise link.Unlinked

        async def at_once(_seconds):
            clock[0] += 1

        def restart():
            restarts.append(1)
            started = SimpleNamespace(pid=len(restarts), info={"create_time": time.time()})
            link.running = lambda: [started]

        clock = [1000]
        deezer.open, deezer.relinked, deezer.page.run, link.restart = real, None, no_port, restart
        with mock.patch("asyncio.sleep", at_once), mock.patch("deezer.plugin.time", SimpleNamespace(time=time.time, monotonic=lambda: clock[0])):
            for _ in range(3):
                deezer.looked = float("-inf")
                await deezer.poll()
        assert len(restarts) == 2, "a port that never answers must not restart Deezer again and again"
        await deezer.stop()
    print("ok")


asyncio.run(main())

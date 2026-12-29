import asyncio
import os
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
from applemusic import windows  # noqa: E402
from applemusic.cider import Cider  # noqa: E402
from applemusic.plugin import AppleMusic  # noqa: E402
from dashhub.toolkit.musicapp import AppError  # noqa: E402

with mock.patch.dict(sys.modules, {"dashhub.platform.macos.builtin": mock.MagicMock()}):
    from applemusic import macos  # noqa: E402


async def fails(call, problem):
    try:
        await call
    except AppError as e:
        assert e.problem == problem, repr(e)
        return
    raise AssertionError("did not fail")


async def cider():
    calls, seen = [], SimpleNamespace(repeat=0, shuffle=0)
    song = {"name": "Song", "artistName": "Band", "albumName": "Album", "durationInMillis": 200000, "currentPlaybackTime": 5, "inFavorites": True,
            "artwork": {"url": "https://a.test/{w}x{h}bb.jpg"}, "playParams": {"id": "11"}}

    async def answer(req):
        if req.headers.get("apptoken") != "secret":
            return web.Response(status=403)
        path, body = req.path.removeprefix("/api/v1/"), await req.json() if req.can_read_body else None
        if req.method == "POST":
            calls.append((path, body))
        if path == "playback/toggle-repeat":
            seen.repeat = (seen.repeat + 1) % 3
        if path == "playback/seek":
            return web.Response(status=204)
        if path == "amapi/run-v3":
            if body["path"] == "/v1/me/storefront":
                return web.json_response({"data": {"data": [{"id": "fr"}]}})
            if "/search?" in body["path"]:
                return web.json_response({"data": {"results": {"songs": {"data": [{"id": "1", "type": "songs", "attributes": {"name": "Hit"}}]}}}})
            return web.json_response({"data": {"next": "x", "data": [{"id": "p.1", "type": "library-playlists", "attributes": {"name": "Mix"}}, {"id": "?", "type": "stranger"}]}})
        return web.json_response({"playback/is-playing": {"is_playing": True}, "playback/now-playing": {"info": {**song, "repeatMode": seen.repeat}},
                                  "playback/volume": {"volume": 0.4}, "playback/repeat-mode": {"value": seen.repeat}, "playback/shuffle-mode": {"value": 0}}.get(path, {"status": "ok"}))

    app = web.Application()
    app.router.add_route("*", "/{path:.*}", answer)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    base = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
    async with aiohttp.ClientSession() as http:
        await fails(Cider(http, None, base).read(), "token")
        c = Cider(http, "secret", base)
        now = await c.read()
        assert now["title"] == "Song" and now["art"] == "https://a.test/500x500bb.jpg" and now["liked"] and now["dur"] == 200 and now["repeat"] == "off"
        await c.command("repeat", "all")
        assert seen.repeat == 2 and [p for p, _ in calls] == ["playback/toggle-repeat"] * 2
        await c.command("shuffle", False)
        assert len(calls) == 2, "already off"
        await c.command("seek", 30)
        assert calls[-1] == ("playback/seek", {"position": 30})
        shelf = await c.browse("playlists", "")
        assert [x["uri"] for x in shelf["items"]] == ["library-playlists:p.1"] and shelf["next"] == "2"
        assert (await c.search("a&b", ("track", "album")))["track"][0]["uri"] == "songs:1" and "a%26b" in calls[-1][1]["path"] and "/fr/" in calls[-1][1]["path"]
        await c.item("playlists:pl.1/../../me", "")
        assert "pl.1%2F..%2F..%2Fme/tracks" in calls[-1][1]["path"]
        await c.play_uri("library-playlists:p.1")
        assert calls[-1] == ("playback/play-item", {"type": "library-playlists", "id": "p.1"})
        await fails(c.play_uri("anything:1"), "unknown")
        await runner.cleanup()
        await fails(c.read(), "closed")


async def app_of_windows():
    pressed = []

    class Media:
        now = {"app": "appleinc.applemusicwin_x!app", "title": "Song", "artist": "Band — Album", "playing": True, "pos": 3, "dur": 100}

        async def read(self, name):
            return self.now

        async def toggle(self, name):
            pressed.append(("toggle", name))

        async def next(self, name):
            pressed.append(("next", name))

    media = Media()
    plugin = SimpleNamespace(host=SimpleNamespace(plugins={"media": SimpleNamespace(_backend=media, backend=media)}))
    app = windows.AppleMusic(plugin)

    async def press(name, *args):
        pressed.append((name, *args))
        return {"shuffle": True, "repeat": None} if name == "modes" else None

    app._press = press
    now = await app.read()
    assert (now["artist"], now["album"], now["shuffle"], now["can"]) == ("Band", "Album", True, {"seek", "shuffle", "repeat"}) and now["art"].startswith("/p/applemusic/art")
    await app.command("play")
    assert pressed == [("modes",)], "it already plays"
    await app.command("pause")
    await app.command("next")
    assert pressed[1:] == [("toggle", "applemusic"), ("next", "applemusic")]
    media.now = {**media.now, "app": "spotify.exe"}
    await fails(app.command("pause"), "nothing")
    await fails(app.play_uri("https://music.apple.com/x"), "unknown")
    app.close()


def mac():
    answer = chr(31).join(["AB12", "Song", "Band", "Album", "200,5", "12,25", "playing", "true", "false", "one", "40"])
    now = macos.parse(answer)
    assert now["dur"] == 200.5 and now["pos"] == 12.25 and now["playing"] and now["liked"] and now["repeat"] == "one" and now["volume"] == 0.4 and "like" in now["can"]
    assert "like" not in macos.parse(answer.replace("true", "none", 1))["can"] and macos.parse("")["can"] == {"volume"}
    assert macos.quoted('a"b\\c\n') == '"a\\"b\\\\c"'
    total, found = macos.rows("2" + chr(30) + chr(31).join(["K1", "One", "Me", "61"]) + chr(30))
    assert total == 2 and macos.song(found[0])["dur"] == 61


assert windows.track(["Song", "\ue735", "Band", "Album", "3:05"]) == {"name": "Song", "sub": "Band", "dur": 185}
assert windows.track(["Song", "Artist", "Time"]) is None
mac()
asyncio.run(cider())
asyncio.run(app_of_windows())
assert {fn[0]["active"] for fn in AppleMusic(SimpleNamespace(), HERE).declared("action").values()} >= {"applemusic.shuffle", "applemusic.playing"}
print("ok")

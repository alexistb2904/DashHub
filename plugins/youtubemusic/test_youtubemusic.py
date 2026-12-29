import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "apps" / "server"), str(HERE.parent)]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
from dashhub.toolkit.musicapp import AppError  # noqa: E402
from youtubemusic import plugin as main  # noqa: E402
from youtubemusic.catalogue import Catalogue  # noqa: E402
from youtubemusic.pear import CYCLE, Pear  # noqa: E402
from youtubemusic.ytmd import ROOM, Ytmd  # noqa: E402

A, B, C, D = "aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc", "ddddddddddd"


async def fails(call, problem):
    try:
        await call
    except AppError as e:
        assert e.problem == problem, repr(e)
        return
    raise AssertionError("did not fail")


async def serve(answer):
    app = web.Application()
    app.router.add_route("*", "/{path:.*}", answer)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    return runner, f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"


def runs(*texts, **more):
    return {"text": {"runs": [{"text": x} for x in texts]}, **more}


def row(name, *more, video=None, page=None, fixed=None):
    out = {"flexColumns": [{"musicResponsiveListItemFlexColumnRenderer": runs(x)} for x in (name, *more)],
           "fixedColumns": [{"musicResponsiveListItemFixedColumnRenderer": runs(fixed)}] if fixed else []}
    if video:
        out["playlistItemData"] = {"videoId": video}
    if page:
        out["navigationEndpoint"] = {"browseEndpoint": {"browseId": page}}
    return {"musicResponsiveListItemRenderer": out}


HEADER = {"musicResponsiveHeaderRenderer": {"thumbnail": {"musicThumbnailRenderer": {"thumbnail": {"thumbnails": [{"url": "https://a.test/x=w60-h60-rj"}]}}}}}


async def public(req):
    body = await req.json()
    if req.path.endswith("search"):
        found = {"EgWKAQII": [row("Song", "Band & Co • Album • 5:38", video=A)], "EgWKAQIY": [row("Album", "Album • Band • 2013", page="MPREb_1")],
                 "EgWKAQIg": [row("Band", "Artist • 72M", page="UC1")], "EgWKAQIo": [row("Mix", "Someone • 85K views", page="VLPL1")]}
        return web.json_response({"contents": found[body["params"][:8]]})
    if body["browseId"].startswith("VL") and body["browseId"] != "VLPLprivate":
        songs = [row(n, "Band", fixed="4:36", video=v) for n, v in (("One", A), ("Two", B), ("Three", C))]
        return web.json_response({"header": HEADER, "songs": {"musicPlaylistShelfRenderer": {"contents": [*songs, row("Gone", "Band")]}}, "more": [row("Suggested", video=D)]})
    if body["browseId"] == "VLPLprivate":
        return web.json_response({}, status=404)
    return web.json_response({"mix": {"playlistId": "RDAMVM1"}, "play": {"playlistId": "OLAK1"}, "shuffle": {"playlistId": "RDAO1"}, "contents": [row("The video of One", "Band", video=D)]})


async def catalogue(http):
    runner, base = await serve(public)
    shop = Catalogue(http, base)
    found = await shop.search("x", ("track", "album", "artist", "playlist"))
    assert [(c["uri"], c["sub"], c.get("dur")) for k in found for c in found[k]] == [
        (f"song:{A}", "Band & Co", 338), ("album:MPREb_1", "Band · 2013", None), ("artist:UC1", "72M", None), ("playlist:PL1", "Someone · 85K views", None)]
    album = await shop.item("album:MPREb_1")
    assert [c["uri"] for c in album["items"]] == [f"song:{v}" for v in (A, B, C)] and album["list"] == "OLAK1" and album["within"] == "album:MPREb_1"
    assert album["items"][0]["art"] == "https://a.test/x=w300-h300-rj" and album["items"][0]["dur"] == 276
    assert (await shop.item("playlist:PL1"))["list"] == "PL1"
    artist = await shop.item("artist:UC1")
    assert [c["uri"] for c in artist["items"]] == [f"song:{D}"] and artist["list"] == "RDAO1"
    await fails(shop.item("playlist:PLprivate"), "yt_private")
    return runner, shop


async def pear(http, shop):
    seen = SimpleNamespace(queue=[A, B], now=0, like="INDIFFERENT", repeat="NONE", shuffle=False, volume=100, posts=[], allow=False)

    def item(i, v):
        song = {"videoId": v, "selected": i == seen.now, "title": {"runs": [{"text": f"T{v[0]}"}]}, "lengthText": {"runs": [{"text": "1:05"}]}}
        return {"playlistPanelVideoRenderer": song} if i % 2 else {"playlistPanelVideoWrapperRenderer": {"primaryRenderer": {"playlistPanelVideoRenderer": song}}}

    async def answer(req):
        path, body = req.path, await req.json() if req.can_read_body else {}
        if path == "/auth/dashhub-x":
            return web.json_response({"accessToken": "key"}) if seen.allow else web.Response(status=403)
        if req.headers.get("Authorization") != "Bearer key":
            return web.Response(status=401)
        name = path.removeprefix("/api/v1/")
        if req.method == "GET":
            song = {"videoId": A, "title": "Song", "artist": "Band", "imageSrc": "https://a.test/i=w60-h60", "isPaused": False, "songDuration": 200, "elapsedSeconds": 5, "views": 12}
            return web.json_response({"song": song, "like-state": {"state": seen.like}, "shuffle": {"state": seen.shuffle}, "repeat-mode": {"mode": seen.repeat},
                                      "volume": {"state": 20.5, "isMuted": False}, "queue": {"items": [item(i, v) for i, v in enumerate(seen.queue)]}}[name])
        seen.posts.append((req.method, name, body))
        if name in ("like", "dislike"):
            seen.like = "INDIFFERENT" if seen.like == name.upper() else name.upper()
        elif name == "shuffle":
            seen.shuffle = not seen.shuffle
        elif name == "switch-repeat":
            seen.repeat = ["NONE", "ALL", "ONE"][(["NONE", "ALL", "ONE"].index(seen.repeat) + body["iteration"]) % 3]
        elif name == "queue" and req.method == "POST":
            at = seen.now + 1 if body["insertPosition"] == "INSERT_AFTER_CURRENT_VIDEO" and seen.queue else len(seen.queue)
            asyncio.get_running_loop().call_later(0.05, seen.queue.insert, at, body["videoId"])
        elif name == "queue" and req.method == "PATCH":
            seen.now = body["index"]
        elif name == "queue":
            seen.queue, seen.now = [], 0
        elif req.method == "PATCH":
            seen.queue.insert(body["toIndex"], seen.queue.pop(int(name.split("/")[1])))
        elif req.method == "DELETE":
            seen.queue.pop(int(name.split("/")[1]))
        return web.Response(status=204)

    runner, base = await serve(answer)
    app = Pear(http, "dashhub-x", None, base)
    await fails(app.read(), "yt_pair")
    await fails(app.pair(), "yt_pair")
    seen.allow = True
    await app.pair()
    now = await app.read()
    assert (now["title"], now["playing"], now["liked"], now["volume"], now["art"]) == ("Song", True, False, 0.5, "https://a.test/i=w544-h544") and "queue" in now["can"]
    for value, state in ((True, "LIKE"), (True, "LIKE"), (False, "INDIFFERENT"), (False, "INDIFFERENT")):
        await app.command("like", value)
        assert seen.like == state
    await app.command("dislike", True)
    assert seen.like == "DISLIKE"
    for mode in ("one", "all", "off", "off"):
        await app.command("repeat", mode)
        assert seen.repeat == {"off": "NONE", "all": "ALL", "one": "ONE"}[mode] and mode in CYCLE
    await app.command("shuffle", False)
    assert not seen.shuffle
    await app.play_song(B)
    assert seen.now == 1 and seen.queue == [A, B], "already in the queue"
    await app.play_song(C)
    assert seen.queue == [A, B, C] and seen.now == 2
    seen.now = 0
    assert [(c["uri"], c["spot"], c["dur"]) for c in await app.queue()][:2] == [(f"song:{A}", 0, 65), (f"song:{B}", 1, 65)]
    await app.play_next(C, 2)
    assert seen.queue == [A, C, B]
    await fails(app.unqueue(B, 1), "yt_gone")
    await app.unqueue(C, 1)
    await app.play_next(D)
    await app.add(C)
    assert seen.queue == [A, D, B, C]
    await app.play_list(shop, "album:MPREb_1", B)
    await app.filling
    assert seen.queue == [B, C] and seen.now == 0
    await fails(app.playlists(), "yt_ytmd")
    await runner.cleanup()
    await fails(app.read(), "yt_closed")


async def ytmd(http, shop):
    sockets, sent, state = [], [], {"player": {"trackState": 1, "volume": 40, "videoProgress": 9, "queue": {
        "repeatMode": 2, "shuffleEnabled": True, "selectedItemIndex": 1, "automixItems": [None], "items": [{"videoId": v, "title": v, "duration": "1:05"} for v in (A, B)]}},
        "video": {"id": B, "title": "Song", "author": "Band", "likeStatus": 2, "durationSeconds": 100, "thumbnails": []}}

    async def answer(req):
        if req.path == "/socket.io/":
            ws = web.WebSocketResponse()
            await ws.prepare(req)
            assert (await ws.receive()).data == f'40{ROOM},{{"token": "key"}}'
            sockets.append(ws)
            async for msg in ws:
                sent.append(msg.data)
            return ws
        name, body = req.path.removeprefix("/api/v1/"), await req.json() if req.can_read_body else {}
        if name == "/metadata":
            return web.json_response({})
        if name.startswith("auth"):
            return web.json_response({"code": "1234"} if name.endswith("code") else {"token": "key"})
        if req.headers.get("Authorization") != "key":
            return web.Response(status=401)
        if name == "command":
            sent.append((body["command"], body.get("data")))
            return web.Response(status=204)
        return web.json_response(state if name == "state" else [{"id": "PL9", "title": "Mine"}])

    runner, base = await serve(answer)
    app = Ytmd(http, "dashhub-x", None, base)
    await fails(app.read(), "yt_pair")
    await app.pair()
    now = await app.read()
    assert (now["liked"], now["repeat"], now["shuffle"], now["volume"], now["playing"]) == (True, "one", True, 0.4, True) and "queue" not in now["can"]
    while not sockets:
        await asyncio.sleep(0.01)
    state["video"]["likeStatus"] = 0
    await sockets[0].send_str("2")
    await sockets[0].send_str(f"42{ROOM}," + json.dumps(["state-update", state]))
    await asyncio.sleep(0.05)
    assert (await app.read())["disliked"]
    await asyncio.sleep(0.05)
    assert sent == ["3"], "a ping gets its answer"
    sent.clear()
    await app.command("dislike", True)
    await app.command("like", True)
    await app.command("repeat", "all")
    await app.play_song(A)
    await app.play_song(C)
    await app.play_list(shop, "album:MPREb_1", B)
    await app.play_list(shop, "playlist:PLprivate")
    assert sent == [("toggleLike", None), ("repeatMode", 1), ("playQueueIndex", 0), ("changeVideo", {"videoId": C}),
                    ("changeVideo", {"videoId": B, "playlistId": "OLAK1"}), ("changeVideo", {"playlistId": "PLprivate"})]
    sent.clear()
    await asyncio.gather(*(app.command("volume", v / 10) for v in range(1, 6)))
    assert sent[-1] == ("setVolume", 50) and len(sent) <= 2, sent
    assert [c["uri"] for c in await app.queue()] == [f"song:{B}"] and (await app.playlists())[0]["uri"] == "playlist:PL9"
    await fails(app.add(A), "yt_pear")
    await app.close()
    await runner.cleanup()


async def everything():
    async with aiohttp.ClientSession() as http:
        runner, shop = await catalogue(http)
        await asyncio.gather(pear(http, shop), ytmd(http, shop))
        await runner.cleanup()


link = main.read_link
assert link(f"song:{A}") == (A, None) and link("album:MPREb_1") == (None, "album:MPREb_1") and link(f"https://youtu.be/{A}?si=1") == (A, None)
assert link(f"https://music.youtube.com/watch?v={A}&list=PL1") == (A, "playlist:PL1") and link("https://music.youtube.com/channel/UC1") == (None, "artist:UC1")
assert link("anything") == (None, None) and link(f"song:{A}/../x") == (None, None)
asyncio.run(everything())
declared = main.YouTubeMusic(SimpleNamespace(), HERE).declared("action")
assert {"like", "dislike", "queue", "play_next", "skip_by"} <= set(declared) and declared["dislike"][0]["active"] == "youtubemusic.disliked"
assert all(w["note"] for w in main.YouTubeMusic.widgets)
print("ok")

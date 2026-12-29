import asyncio
import base64
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("kodi_plugin", HERE / "plugin.py")
kodi = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kodi)

PASSWORD = "s3cr3t-kodi"
POSTER = "image://http%3a%2f%2fimage.tmdb.org%2ft%2fp%2foriginal%2fshow.jpg/"
JPEG = b"\xff\xd8kodi-art"


class FakeKodi:
    def __init__(self):
        self.calls, self.images = [], []
        self.players = [{"playerid": 1, "playertype": "internal", "type": "video"}]
        self.speed = 1
        self.time = {"hours": 0, "minutes": 10, "seconds": 0, "milliseconds": 0}
        self.item = {"type": "episode", "id": 77, "title": "Pilot", "showtitle": "The Show", "season": 1, "episode": 3,
                     "art": {"tvshow.poster": POSTER, "thumb": "image://smb%3a%2f%2fnas%2fthumb.jpg/"}}

    def check(self, req):
        if req.headers.get("Authorization") != "Basic " + base64.b64encode(f"kodi:{PASSWORD}".encode()).decode():
            raise web.HTTPUnauthorized()

    async def rpc(self, req):
        self.check(req)
        body = await req.json()
        method, params = body["method"], body.get("params") or {}
        self.calls.append((method, params))
        result = {
            "Player.GetActivePlayers": self.players,
            "Player.GetProperties": {"speed": self.speed, "time": self.time, "totaltime": {"hours": 0, "minutes": 30, "seconds": 0, "milliseconds": 0}},
            "Player.GetItem": {"item": self.item},
        }.get(method, "OK")
        if method == "Player.GoTo" and params.get("to") == "nowhere":
            return web.json_response({"id": 1, "jsonrpc": "2.0", "error": {"code": -32602, "message": "Invalid params."}})
        return web.json_response({"id": body["id"], "jsonrpc": "2.0", "result": result})

    async def image(self, req):
        self.check(req)
        self.images.append(req.match_info["art"])
        return web.Response(body=JPEG, content_type="image/jpeg")


class Host:
    def __init__(self):
        self.state, self.data = {}, Path(tempfile.mkdtemp())

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass


async def refused(call, words):
    try:
        await call
    except RuntimeError as e:
        assert words in str(e).lower(), str(e)
        return
    raise AssertionError("not refused")


async def main():
    assert kodi.kodi_url("http://192.168.1.20:8080/") == "http://192.168.1.20:8080"
    assert kodi.kodi_url("http://8.8.8.8:8080") == "" and kodi.kodi_url("http://x:8080/jsonrpc") == ""

    fake = FakeKodi()
    app = web.Application()
    app.router.add_post("/jsonrpc", fake.rpc)
    app.router.add_get("/image/{art}", fake.image)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    url = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
    host = Host()
    host.http = aiohttp.ClientSession()

    for config, words in (({"url": ""}, "enter"), ({"url": url, "password": "wrong"}, "refused"), ({"url": "http://8.8.8.8:8080"}, "https"),
                          ({"url": "nonsense"}, "address")):
        plugin = kodi.Kodi(host, HERE)
        plugin.config = config
        await plugin.start()
        await plugin.poll()
        assert words in plugin.status().lower(), (config, plugin.status())
        assert host.state["kodi"] == {"connected": False, "problem": plugin.problem, "has": False}, host.state["kodi"]

    plugin = kodi.Kodi(host, HERE)
    plugin.config = {"url": url, "password": PASSWORD}
    await plugin.start()
    await plugin.poll()
    s = host.state["kodi"]
    assert plugin.status() is None and s["connected"] and s["has"] and s["playing"], s
    assert s["title"] == "The Show" and s["artist"] == "S1 · E3 · Pilot" and s["pos"] == 600 and s["dur"] == 1800 and s["art"] and not s["music"]
    assert PASSWORD not in json.dumps(host.state) and "image://" not in json.dumps(host.state)
    at = s["at"]
    await asyncio.sleep(0.2)
    await plugin.poll()
    assert host.state["kodi"]["at"] == at

    answer = await plugin._art_route(SimpleNamespace(remote="192.168.1.30", query={}))
    assert answer.body == JPEG and fake.images == [POSTER], fake.images
    await plugin._art_route(SimpleNamespace(remote="192.168.1.30", query={}))
    assert fake.images == [POSTER] and answer.headers["Cache-Control"] == "no-store"
    asked = SimpleNamespace(remote="192.168.1.30", query={"k": s["key"]})
    assert "86400" in (await plugin._art_route(asked)).headers["Cache-Control"]
    get, plugin.cache = plugin._get, {}

    async def slow(url, auth, **kw):
        body = await get(url, auth, **kw)
        plugin.art, plugin.media = "image://next.jpg/", {**plugin.media, "key": "next"}
        return body

    plugin._get = slow
    assert (await plugin._art_route(asked)).body == JPEG and list(plugin.cache) == [POSTER], "a picture that arrives late stays the one of its video"
    assert (await plugin._art_route(SimpleNamespace(remote="", query={"k": s["key"]}))).headers["Cache-Control"] == "no-store"
    plugin._get = get
    fake.item["art"]["tvshow.poster"] = "image://other.jpg/"
    await plugin.poll()
    assert host.state["kodi"]["key"] != s["key"], "a new picture of the same video gets a new address"
    fake.item["art"]["tvshow.poster"] = POSTER
    fake.images[:] = [POSTER]
    await plugin.poll()

    fake.calls.clear()
    await plugin.command("play_pause")
    assert host.state["kodi"]["playing"] is False
    await plugin.command("next")
    await plugin.command("previous")
    await plugin.command("stop")
    await plugin.seek(pos=3725.6)
    assert fake.calls == [
        ("Player.PlayPause", {"playerid": 1}), ("Player.GoTo", {"playerid": 1, "to": "next"}), ("Player.GoTo", {"playerid": 1, "to": "previous"}),
        ("Player.Stop", {"playerid": 1}), ("Player.Seek", {"playerid": 1, "value": {"time": {"hours": 1, "minutes": 2, "seconds": 5, "milliseconds": 0}}}),
    ], fake.calls
    await refused(plugin.command("rewind"), "didn't take")

    fake.players = [{"playerid": 0, "type": "audio"}]
    fake.speed = 0
    fake.item = {"type": "song", "title": "Song", "artist": ["Band", "Guest"], "art": {"album.thumb": "image://music.jpg/"}}
    await plugin.poll()
    s = host.state["kodi"]
    assert s["music"] and s["title"] == "Song" and s["artist"] == "Band, Guest" and not s["playing"], s
    await plugin._art_route(SimpleNamespace(remote="192.168.1.30", query={}))
    assert fake.images == [POSTER, "image://music.jpg/"] and list(plugin.cache) == ["image://music.jpg/"], "the earlier picture is released"

    fake.players = []
    await plugin.poll()
    assert host.state["kodi"] == {"connected": True, "problem": "", "has": False}
    await refused(plugin.command("play_pause"), "nothing plays")

    await runner.cleanup()
    await plugin.poll()
    assert "isn't answering" in plugin.status()
    await host.http.close()


def check_deck():
    plugin = kodi.Kodi(__import__("types").SimpleNamespace(state={"kodi": {"has": True, "title": "Film", "playing": True, "art": False}}, settings={"port": 1}), HERE)
    key = plugin.stream_deck({"type": "kodi.player"}, 1, 1)["faces"][0]
    assert key["do"] == [{"do": "kodi.command", "command": "play_pause"}] and key["double"][0]["command"] == "next"
    assert plugin.stream_deck({"type": "kodi.player"}, 3, 2)["faces"][-1]["at"][1] == 1

check_deck()
asyncio.run(main())
print("kodi: ok")

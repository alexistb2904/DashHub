import asyncio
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
spec = importlib.util.spec_from_file_location("plex_plugin", HERE / "plugin.py")
plex = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plex)

TOKEN = "s3cr3tPlexToken_1"
TV, PHONE = "tv-machine-1", "phone-machine-2"
JPEG = b"\xff\xd8plex-art"


class FakePlex:
    def __init__(self):
        self.commands, self.photos = [], []
        self.sessions = [
            {"type": "episode", "title": "Pilot", "grandparentTitle": "The Show", "parentIndex": 1, "index": 3, "ratingKey": "42",
             "grandparentThumb": "/library/metadata/40/thumb/1", "thumb": "/library/metadata/42/thumb/1", "duration": 1800000,
             "viewOffset": 600000, "Player": {"machineIdentifier": TV, "state": "playing", "title": "Living room TV"}, "User": {"title": "Alice"}},
            {"type": "track", "title": "Song", "grandparentTitle": "Band", "parentThumb": "/library/metadata/7/thumb/2", "ratingKey": "9",
             "duration": 200000, "viewOffset": 1000, "Player": {"machineIdentifier": PHONE, "state": "paused", "title": "Phone"}},
            {"type": "movie", "title": "No player"},
        ]

    def check(self, req):
        if req.headers.get("X-Plex-Token") != TOKEN:
            raise web.HTTPUnauthorized()
        assert "X-Plex-Token" not in req.query

    async def status(self, req):
        self.check(req)
        return web.json_response({"MediaContainer": {"size": len(self.sessions), "Metadata": self.sessions}})

    async def clients(self, req):
        self.check(req)
        return web.json_response({"MediaContainer": {"Server": [
            {"name": "Living room TV", "machineIdentifier": TV, "protocolCapabilities": "timeline,playback,navigation"},
            {"name": "Speaker", "machineIdentifier": "speaker-3", "protocolCapabilities": "timeline,playback"}]}})

    async def player(self, req):
        self.check(req)
        self.commands.append((req.match_info["cmd"], req.headers.get("X-Plex-Target-Client-Identifier"), dict(req.query)))
        return web.Response(text="<Response code='200' status='OK'/>")

    async def photo(self, req):
        self.check(req)
        self.photos.append(dict(req.query))
        return web.Response(body=JPEG, content_type="image/jpeg")

    async def moved(self, _):
        raise web.HTTPFound("http://evil.example/")

    async def html(self, _):
        return web.Response(text="<html></html>", content_type="text/html")


class Host:
    def __init__(self):
        self.state, self.data = {}, Path(tempfile.mkdtemp())

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass


def ask(remote="127.0.0.1", **query):
    return SimpleNamespace(remote=remote, query=query)


async def refused(call, words):
    try:
        await call
    except RuntimeError as e:
        assert words in str(e).lower(), str(e)
        return
    raise AssertionError("not refused")


async def main():
    assert plex.server_url("http://192.168.1.10:32400/") == "http://192.168.1.10:32400"
    assert plex.server_url("http://8.8.8.8:32400") == "" and plex.server_url("https://user:pw@x.example") == ""

    fake = FakePlex()
    app = web.Application()
    app.router.add_get("/status/sessions", fake.status)
    app.router.add_get("/clients", fake.clients)
    app.router.add_get("/player/playback/{cmd}", fake.player)
    app.router.add_get("/photo/:/transcode", fake.photo)
    app.router.add_get("/moved/status/sessions", fake.moved)
    app.router.add_get("/html/status/sessions", fake.html)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    url = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
    host = Host()
    host.http = aiohttp.ClientSession()

    for config, words in (({}, "enter"), ({"url": url, "token": "wrong"}, "refused"), ({"url": "http://8.8.8.8:32400", "token": TOKEN}, "https"),
                          ({"url": url + "/moved", "token": TOKEN}, "redirects"), ({"url": url + "/html", "token": TOKEN}, "doesn't answer like")):
        plugin = plex.Plex(host, HERE)
        plugin.config = config
        await plugin.start()
        await plugin.poll()
        assert words in plugin.status().lower(), (config, plugin.status())
        assert host.state["plex"]["connected"] is False and host.state["plex_players"] == {}

    plugin = plex.Plex(host, HERE)
    plugin.config = {"url": url, "token": TOKEN}
    await plugin.start()
    await plugin.poll()
    assert plugin.status() is None
    main_state, players = host.state["plex"], host.state["plex_players"]
    assert main_state == {"connected": True, "problem": "", "playing": True, "count": 2, "title": "The Show"}, main_state
    tv, phone = players[TV], players[PHONE]
    assert tv["title"] == "The Show" and tv["artist"] == "S1 · E3 · Pilot" and tv["playing"] and tv["pos"] == 600 and tv["dur"] == 1800
    assert tv["control"] and tv["can"] == {"prev": True, "next": True, "seek": True} and tv["art"] and not tv["music"]
    assert phone["title"] == "Song" and phone["artist"] == "Band" and phone["music"] and not phone["playing"] and not phone["control"]
    text = json.dumps(host.state)
    assert TOKEN not in text and "Alice" not in text and "Living room" not in text and "/library" not in text

    before = dict(tv)
    fake.sessions[0]["viewOffset"] = 601000
    await asyncio.sleep(0.2)
    await plugin.poll()
    assert host.state["plex_players"][TV]["pos"] == before["pos"] and host.state["plex_players"][TV]["at"] == before["at"]
    fake.sessions[0]["viewOffset"] = 900000
    await plugin.poll()
    assert host.state["plex_players"][TV]["pos"] == 900

    listed = json.loads((await plugin._players_route(ask())).body)
    assert [i["value"] for i in listed] == ["", TV, PHONE, "speaker-3"], listed
    try:
        await plugin._players_route(ask(remote="192.168.1.20"))
        raise AssertionError("players listed to another device")
    except web.HTTPForbidden:
        pass

    answer = await plugin._art(ask(player=TV))
    assert answer.body == JPEG and fake.photos[-1]["url"] == "/library/metadata/40/thumb/1"
    await plugin._art(ask(player=TV))
    assert len(fake.photos) == 1
    answer = await plugin._art(ask(player=PHONE))
    assert fake.photos[-1]["url"] == "/library/metadata/7/thumb/2"
    fake.sessions[1] |= {"ratingKey": "10", "parentThumb": "/library/metadata/8/thumb/1"}
    await plugin.poll()
    await plugin._art(ask(player=PHONE))
    assert set(plugin.cache) == {("/library/metadata/40/thumb/1", "42"), ("/library/metadata/8/thumb/1", "10")}, "the earlier song's picture is released"
    for bad in ("nobody", ""):
        try:
            await plugin._art(ask(player=bad))
            raise AssertionError("art for an unknown player")
        except web.HTTPNotFound:
            pass

    await plugin.command("play_pause")
    assert host.state["plex_players"][TV]["playing"] is False
    await plugin.command("next", player=TV)
    await plugin.seek(player=TV, pos=61.5)
    assert [(c, t) for c, t, _ in fake.commands] == [("pause", TV), ("skipNext", TV), ("seekTo", TV)], fake.commands
    assert fake.commands[0][2]["type"] == "video" and fake.commands[2][2]["offset"] == "61500"
    assert len({q["commandID"] for _, _, q in fake.commands}) == 3
    await refused(plugin.command("next", player=PHONE), "advertise as player")
    await refused(plugin.command("rewind"), "didn't take")
    fake.sessions = []
    await plugin.poll()
    await refused(plugin.command("play_pause"), "nothing plays")
    assert host.state["plex"]["playing"] is False and host.state["plex_players"] == {}

    await runner.cleanup()
    await plugin.poll()
    assert "isn't answering" in plugin.status()
    await host.http.close()


def check_deck():
    plugin = plex.Plex(__import__("types").SimpleNamespace(state={"plex_players": {"tv": {"title": "Film", "playing": False, "control": True, "art": False}}}, settings={"port": 1}), HERE)
    faces = plugin.stream_deck({"type": "plex.player"}, 3, 1)["faces"]
    assert [f["do"][0]["command"] for f in faces] == ["previous", "play_pause", "next"] and faces[0]["do"][0]["player"] == "tv"
    assert plugin.stream_deck({"type": "plex.player"}, 2, 1)["faces"][1]["hold"][0]["command"] == "previous"

check_deck()
asyncio.run(main())
print("plex: ok")

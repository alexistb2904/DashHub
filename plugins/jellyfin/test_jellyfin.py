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
sys.path.insert(0, str(HERE.parents[1] / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("jellyfin_plugin", HERE / "plugin.py")
jellyfin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(jellyfin)

KEY = "0123456789abcdef0123456789abcdef"
ALICE = "aaaaaaaa-0000-0000-0000-000000000001"
BOB = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb2"
MOVIE, EPISODE, SERIES, SONG = "1" * 32, "2" * 32, "3" * 32, "4" * 32
JPEG = b"\xff\xd8poster"


def item(iid, name, kind="Movie", **more):
    return {"Id": iid, "Name": name, "Type": kind, "RunTimeTicks": 2 * 3600 * 10_000_000, "ImageTags": {"Primary": "tag" + iid[:4]}, **more}


class FakeJellyfin:
    def __init__(self):
        self.modern = False
        self.posts, self.images, self.auth = [], 0, []
        self.sessions = [
            {"Id": "s1", "UserName": "Alice", "DeviceName": "Living room TV", "DeviceId": "dev-tv", "Client": "Jellyfin Android TV",
             "RemoteEndPoint": "192.168.1.50", "SupportsRemoteControl": True,
             "NowPlayingItem": item(EPISODE, "Pilot", "Episode", SeriesName="The Show", SeriesId=SERIES, SeriesPrimaryImageTag="seriestag",
                                    ParentIndexNumber=1, IndexNumber=3),
             "PlayState": {"PositionTicks": 600 * 10_000_000, "IsPaused": False}},
            {"Id": "s2", "UserName": "Bob", "DeviceName": "Phone", "DeviceId": "dev-phone", "Client": "Jellyfin Web",
             "RemoteEndPoint": "10.0.0.7", "SupportsRemoteControl": False},
        ]

    async def check(self, req):
        self.auth.append(req.headers.get("Authorization", ""))
        if f'Token="{KEY}"' not in req.headers.get("Authorization", ""):
            raise web.HTTPUnauthorized()

    async def users(self, req):
        await self.check(req)
        return web.json_response([{"Id": ALICE.replace("-", ""), "Name": "Alice"}, {"Id": BOB, "Name": "Bob"}, {"Id": "nope", "Name": "Broken"}])

    async def session_list(self, req):
        await self.check(req)
        return web.json_response(self.sessions)

    def _items(self, uid, which):
        if uid != ALICE.replace("-", ""):
            raise web.HTTPNotFound()
        if which == "resume":
            return {"Items": [item(MOVIE, "Big Film", ProductionYear=2024, Overview="A film.", UserData={"PlayedPercentage": 42.5}),
                              {"Id": "bad"}]}
        return [item(SONG, "Song", "Audio", AlbumArtist="Band", ImageTags={}), item(MOVIE, "Big Film", ProductionYear=2024)]

    async def old_resume(self, req):
        await self.check(req)
        if self.modern:
            raise web.HTTPNotFound()
        assert req.query["MediaTypes"] == "Video"
        return web.json_response(self._items(req.match_info["uid"], "resume"))

    async def old_latest(self, req):
        await self.check(req)
        if self.modern:
            raise web.HTTPNotFound()
        return web.json_response(self._items(req.match_info["uid"], "latest"))

    async def new_resume(self, req):
        await self.check(req)
        return web.json_response(self._items(req.query["userId"], "resume"))

    async def new_latest(self, req):
        await self.check(req)
        return web.json_response(self._items(req.query["userId"], "latest"))

    async def image(self, req):
        await self.check(req)
        self.images += 1
        assert req.query["maxHeight"] in ("360", "720") and req.query["tag"]
        return web.Response(body=JPEG, content_type="image/jpeg")

    async def command(self, req):
        await self.check(req)
        self.posts.append((req.match_info["sid"], req.match_info["cmd"]))
        return web.Response(status=204)

    async def play(self, req):
        await self.check(req)
        self.posts.append((req.match_info["sid"], req.query["playCommand"], req.query["itemIds"]))
        return web.Response(status=204)

    async def moved(self, req):
        raise web.HTTPFound("http://elsewhere.example/")


class Host:
    def __init__(self):
        self.state, self.data, self.banners, self.http = {}, Path(os.environ["DASHHUB_DATA"]), [], None

    def set_state(self, key, value):
        self.state[key] = json.loads(json.dumps(value))

    def kick(self, *_):
        pass

    def notify(self, app, title, body="", sticky=False, **_):
        self.banners.append((title, body))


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
    assert jellyfin.server_url("http://192.168.1.10:8096/") == "http://192.168.1.10:8096"
    assert jellyfin.server_url("https://example.com/jellyfin") == "https://example.com/jellyfin"
    assert jellyfin.server_url("http://8.8.8.8:8096") == "" and jellyfin.server_url("ftp://x") == ""
    assert jellyfin.server_url("https://user:pw@example.com") == "" and jellyfin.server_url("http://media.home:8096") == "http://media.home:8096"
    assert jellyfin.clean_id(ALICE) == ALICE.replace("-", "") and jellyfin.clean_id("x") is None

    fake = FakeJellyfin()
    app = web.Application()
    app.router.add_get("/Users", fake.users)
    app.router.add_get("/Sessions", fake.session_list)
    app.router.add_get("/Users/{uid}/Items/Resume", fake.old_resume)
    app.router.add_get("/Users/{uid}/Items/Latest", fake.old_latest)
    app.router.add_get("/UserItems/Resume", fake.new_resume)
    app.router.add_get("/Items/Latest", fake.new_latest)
    app.router.add_get("/Items/{iid}/Images/Primary", fake.image)
    app.router.add_post("/Sessions/{sid}/Playing/{cmd}", fake.command)
    app.router.add_post("/Sessions/{sid}/Playing", fake.play)
    app.router.add_get("/moved/Sessions", fake.moved)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    url = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
    host = Host()
    host.http = aiohttp.ClientSession()
    state = lambda: host.state["jellyfin"]  # noqa: E731
    shelf = lambda: host.state["jellyfin_shelf"]  # noqa: E731

    # Set-up problems, each with a sentence that says what to do
    for config, problem, words in (({}, "setup", "enter"), ({"url": url, "key": "wrong"}, "auth", "refused"),
                                   ({"url": "http://8.8.8.8:8096", "key": KEY}, "insecure", "https"),
                                   ({"url": "nonsense", "key": KEY}, "address", "address"),
                                   ({"url": url + "/moved", "key": KEY}, "redirect", "redirects")):
        plugin = jellyfin.Jellyfin(host, HERE)
        plugin.config = config
        await plugin.start()
        await plugin.poll()
        assert plugin.problem == problem and words in plugin.status().lower(), (plugin.problem, plugin.status())
        assert state()["connected"] is False and state()["sessions"] == []

    plugin = jellyfin.Jellyfin(host, HERE)
    plugin.config = {"url": url + "/", "key": KEY, "user": "", "notify": True}
    await plugin.start()
    await plugin.poll()
    assert plugin.problem == "ready" and "pick a user" in plugin.status().lower()
    s = state()
    assert s["connected"] and s["playing"] and s["count"] == 1 and s["user_problem"] == "none"
    assert s["title"] == "The Show, S1 E3"
    session = s["sessions"][0]
    assert session["user"] == "Alice" and session["device"] == "Living room TV" and session["paused"] is False and session["control"]
    assert session["item"]["poster"] == SERIES and session["item"]["tag"] == "seriestag" and session["item"]["name"] == "Pilot"
    assert session["pos"] == 600 and session["dur"] == 7200 and session["progress"] == 0.083
    assert s["devices"] == [{"id": "s1", "name": "Living room TV"}]
    assert "192.168" not in json.dumps(host.state) and "10.0.0.7" not in json.dumps(host.state) and KEY not in json.dumps(host.state)
    assert shelf() == {"resume": [], "latest": []}

    # The user is picked by name; the lists come from the older paths
    plugin.config["user"] = "alice"
    await plugin.configure()
    await plugin.poll()
    assert plugin.status() is None and state()["user_problem"] == ""
    resume, latest = shelf()["resume"], shelf()["latest"]
    assert [i["title"] for i in resume] == ["Big Film"] and resume[0]["progress"] == 0.425 and resume[0]["overview"] == "A film."
    assert resume[0]["year"] == 2024 and resume[0]["minutes"] == 120
    assert latest[0] == {**latest[0], "kind": "audio", "title": "Song", "name": "Band", "poster": None}
    assert state()["resume_count"] == 1 and state()["latest_count"] == 2

    # The editor's dropdowns answer the PC only
    users = json.loads((await plugin._users_route(ask())).body)
    assert users == [{"value": ALICE.replace("-", ""), "label": "Alice", "icon": "user"}, {"value": BOB, "label": "Bob", "icon": "user"}]
    for route in (plugin._users_route, plugin._sessions_route):
        try:
            await route(ask(remote="192.168.1.20"))
            raise AssertionError("served to a screen")
        except web.HTTPForbidden:
            pass
    sessions = json.loads((await plugin._sessions_route(ask())).body)
    assert [o["value"] for o in sessions] == ["", "dev-tv"]

    # Posters: only ids the last read gave out, cached
    for bad in ("", "x", "9" * 32):
        try:
            await plugin._poster(ask(id=bad))
            raise AssertionError("served an unknown poster")
        except web.HTTPNotFound:
            pass
    answer = await plugin._poster(ask(remote="192.168.1.20", id=SERIES, h="300"))
    assert answer.body == JPEG and answer.content_type == "image/jpeg"
    await plugin._poster(ask(id=SERIES, h="330"))
    assert fake.images == 1
    await plugin._poster(ask(id=MOVIE, h="700"))
    assert fake.images == 2

    # View-only screens see what plays, not who or where
    seen = plugin.redact("jellyfin", state())
    assert "user" not in seen["sessions"][0] and "device" not in seen["sessions"][0] and seen["devices"] == []
    assert seen["sessions"][0]["item"]["title"] == "The Show" and plugin.redact("jellyfin_shelf", shelf()) == shelf()

    # Controls
    await plugin.command("play_pause")
    assert fake.posts[-1] == ("s1", "PlayPause") and state()["sessions"][0]["paused"] is True
    await plugin.command("next", session="dev-tv")
    assert fake.posts[-1] == ("s1", "NextTrack")
    await refused(plugin.command("next", session="dev-gone"), "isn't connected")
    await plugin.play_item(MOVIE, session="s1")
    assert fake.posts[-1] == ("s1", "PlayNow", MOVIE)
    await refused(plugin.play_item(SERIES), "no longer")

    # A new stream shows a banner; the first read did not, nor does a pause ending
    assert host.banners == []
    fake.sessions[1]["NowPlayingItem"] = item(MOVIE, "Big Film")
    fake.sessions[1]["PlayState"] = {"PositionTicks": 0, "IsPaused": False}
    await plugin.poll()
    assert host.banners == [("Bob is watching Big Film", "Phone")], host.banners
    assert state()["count"] == 2
    await plugin.poll()
    assert len(host.banners) == 1

    # Unchanged playback isn't resent: the position stays as the screens compute it
    first = state()["sessions"][0]
    fake.sessions[0]["PlayState"]["PositionTicks"] += 10_000_000
    await plugin.poll()
    assert state()["sessions"][0]["at"] == first["at"] and state()["sessions"][0]["pos"] == first["pos"] == 600
    fake.sessions[0]["PlayState"]["PositionTicks"] = 3000 * 10_000_000
    await plugin.poll()
    assert state()["sessions"][0]["pos"] == 3000

    # Newer servers: the lists move to /UserItems and /Items
    fake.modern = True
    plugin.lists_at = 0
    await plugin.poll()
    assert plugin.new_paths and [i["title"] for i in shelf()["resume"]] == ["Big Film"]

    # A user the server doesn't know
    plugin.config["user"] = BOB
    await plugin.configure()
    await plugin.poll()
    assert state()["user_problem"] == "unknown" and "no such user" in plugin.status().lower() and state()["connected"]

    # The key never goes anywhere but the header
    assert all(a.startswith("MediaBrowser ") for a in fake.auth)
    await plugin.stop()
    await host.http.close()
    await runner.cleanup()


asyncio.run(main())
print("jellyfin: ok")

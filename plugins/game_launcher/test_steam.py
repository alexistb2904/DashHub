import asyncio
import contextlib
import importlib.util
import json
import os
import subprocess
import sys
import time
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("steam_plugin", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
steam = importlib.util.module_from_spec(spec)
sys.modules["steam_plugin"] = steam
spec.loader.exec_module(steam)

KEY = "ABCDEF0123456789ABCDEF0123456789"
ME = "76561197960287930"
FRIENDS = [f"765611980000{i:05d}" for i in range(150)]
JPEG = b"\xff\xd8cover"

LIBRARYFOLDERS = r'''
"libraryfolders"
{
	"0"
	{
		"path"		"%ROOT%"
		"label"		""
		"apps"
		{
			"620"		"12000000000"
			"228980"		"1000"
		}
	}
	"1"
	{
		"path"		"%SECOND%"
		"apps" { "1145360" "9000000000" }
	}
	"contentstatsid"		"-123"
}
'''

OLD_LIBRARYFOLDERS = '''"LibraryFolders"
{
	"TimeNextStatsReport"		"1700000000"
	"1"		"D:\\\\SteamLibrary"
	"2"		"E:\\\\Games\\\\Steam"
}'''


def manifest(appid, name, flags=4, played=0, size=0, extra=""):
    return f'''"AppState"
{{
	"appid"		"{appid}"
	"Universe"		"1"
	"name"		"{name}"
	"StateFlags"		"{flags}"
	"LastUpdated"		"1699999999"
	"LastPlayed"		"{played}"
	"SizeOnDisk"		"{size}"
	{extra}
	"InstalledDepots"
	{{
		"621"
		{{
			"manifest"		"123"
			"size"		"{size}"
		}}
	}}
	"UserConfig" {{ "language" "english" }}
}}
'''


LOCALCONFIG = '''"UserLocalConfigStore"
{
	"Software"
	{
		"Valve"
		{
			"Steam"
			{
				"apps"
				{
					"620" { "LastPlayed" "1765000000" "Playtime" "600" }
					"1145360" { "LastPlayed" "1700000000" }
					"nope" { "LastPlayed" "5" }
				}
			}
		}
	}
}'''


LIBRARY_CACHE = json.dumps([
    ["descriptions", {"version": 1, "data": {"strSnippet": "Offline text."}}],
    ["associations", {"version": 2, "data": {"rgDevelopers": [{"strName": "Valve"}]}}],
    ["achievements", {"version": 2, "data": {"nTotal": 51, "nAchieved": 2,
        "vecHighlight": [{"strName": "Old", "strDescription": "a", "strImage": "https://shared.steamstatic.com/a.jpg", "rtUnlocked": 1},
                         {"strName": "New", "strDescription": "b", "strImage": "http://evil.example/b.jpg", "rtUnlocked": 9}],
        "vecUnachieved": [{"strName": "Secret", "bHidden": True}, {"strName": "Todo", "strDescription": "c"}]}}],
    ])


def write(path, text, data=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text) if data else path.write_text(text, "utf-8")


def vdf_tests():
    tree, complete = steam.parse_vdf('// a comment\n"Root" { "Key" "va\\"lue" "path" "C:\\\\Games" bare token [$WIN32] "Sub" { "x" "1" } "Sub" { "y" "2" } }')
    assert complete and tree == {"root": {"key": 'va"lue', "path": "C:\\Games", "bare": "token", "sub": {"x": "1", "y": "2"}}}, tree
    assert steam.dig(tree, "ROOT", "Sub", "y") == "2" and steam.dig(tree, "root", "missing", "x") is None
    for broken in ('"a" { "b" "c"', '"a" { "b" "c', '} "a" "b"', '"a" { "b" }', '{ "a" "b" }'):
        assert steam.parse_vdf(broken)[1] is False, broken
    assert steam.parse_vdf("")[0] == {} and steam.parse_vdf("")[1] is True

    folders = steam.library_folders("/steam", LIBRARYFOLDERS.replace("%ROOT%", "/steam").replace("%SECOND%", "/mnt/games/"))
    assert folders == ["/steam", "/mnt/games"], folders
    assert steam.library_folders("C:\\Steam", OLD_LIBRARYFOLDERS) == ["C:\\Steam", "D:\\SteamLibrary", "E:\\Games\\Steam"]

    game = steam.read_manifest(manifest(620, "Portal 2", played=1600000000, size=12_345_678_901))
    assert game == {"id": "620", "name": "Portal 2", "last": 1600000000, "size": 12.3, "state": "ready", "progress": None, "dir": None}, game
    assert steam.read_manifest(manifest(5, "A", extra='"installdir" "Portal 2"'))["dir"] == "Portal 2"
    assert steam.read_manifest(manifest(5, "A", extra='"installdir" "../../x"'))["dir"] is None
    assert steam.read_manifest(manifest(228980, "Steamworks Common Redistributables")) is None
    assert steam.read_manifest(manifest(1493710, "Proton Experimental")) is None
    assert steam.read_manifest(manifest(9, "Cut")[:60]) is None and steam.read_manifest("junk") is None
    assert steam.read_manifest(manifest(10, ""))["name"] == "App 10"
    updating = steam.read_manifest(manifest(11, "Big", flags=4 | 2 | (1 << 20), extra='"BytesToDownload" "200" "BytesDownloaded" "50"'))
    assert updating["state"] == "updating" and updating["progress"] == 0.25
    assert steam.state_of(6) == ("update", None) and steam.state_of(4 | (1 << 9), 10, 10) == ("paused", 1.0) and steam.state_of(0)[0] == "update"
    cached = steam.library_cache(LIBRARY_CACHE)
    assert [a["image"] for a in cached["achievements"]["list"]] == [None, "https://shared.steamstatic.com/a.jpg", None], cached
    assert steam.library_cache("junk") is None and steam.library_cache("[]") == {}
    assert steam.last_played(LOCALCONFIG) == {"620": (1765000000, 600), "1145360": (1700000000, 0)}
    assert steam.running_from_registry_vdf('"Registry" { "HKCU" { "Software" { "Valve" { "Steam" { "RunningAppID" "620" } } } } }') == "620"

    assert steam.account_of(ME) == ("id", ME)
    assert steam.account_of(f"https://steamcommunity.com/profiles/{ME}/") == ("id", ME)
    assert steam.account_of("https://steamcommunity.com/id/gabelogannewell") == ("vanity", "gabelogannewell")
    assert steam.account_of("some name with spaces") == (None, None)
    assert steam.avatar_ok("https://avatars.steamstatic.com/abc_medium.jpg") and not steam.avatar_ok("http://avatars.steamstatic.com/a.jpg")
    assert not steam.avatar_ok("https://steamstatic.com.evil.example/a.jpg")


def fake_winreg(**values):
    def query(key, name):
        if name not in values:
            raise OSError(name)
        return values[name], 4
    return SimpleNamespace(HKEY_CURRENT_USER=0, OpenKey=lambda *a: contextlib.nullcontext(), QueryValueEx=query)


def vdf_path(path):
    return str(path).replace("\\", "\\\\")


def make_tree(home):
    root = home / ".local" / "share" / "Steam"
    second = home / "mnt" / "games"
    write(root / "steamapps" / "libraryfolders.vdf", LIBRARYFOLDERS.replace("%ROOT%", vdf_path(root)).replace("%SECOND%", vdf_path(second)))
    write(root / "steamapps" / "appmanifest_620.acf", manifest(620, "Portal 2", played=1600000000, size=12_000_000_000))
    write(root / "steamapps" / "appmanifest_228980.acf", manifest(228980, "Steamworks Common Redistributables"))
    write(root / "steamapps" / "appmanifest_70.acf", manifest(70, "Half-Life", size=500_000_000))
    write(second / "steamapps" / "appmanifest_1145360.acf", manifest(1145360, "Hades", played=1650000000, size=9_000_000_000))
    write(second / "steamapps" / "appmanifest_70.acf", manifest(70, "Half-Life", flags=6))
    write(root / "userdata" / "12345" / "config" / "localconfig.vdf", LOCALCONFIG)
    write(root / "userdata" / "12345" / "config" / "librarycache" / "620.json", LIBRARY_CACHE)
    cache = root / "appcache" / "librarycache"
    write(cache / "620" / "library_600x900.jpg", JPEG, data=True)
    write(cache / "1145360" / "0f3a" / "library_600x900.jpg", JPEG + b"nested", data=True)
    write(cache / "70_library_600x900.jpg", JPEG + b"flat", data=True)
    write(cache / "70" / "header.jpg", b"wide", data=True)
    write(home / "outside.jpg", b"secret", data=True)
    os.symlink(home / "outside.jpg", cache / "4000_library_600x900.jpg")
    write(home / ".steam" / "registry.vdf", '"Registry" { "HKCU" { "Software" { "Valve" { "Steam" { "RunningAppID" "0" } } } } }')
    return root


class FakeSteam:
    def __init__(self):
        self.calls, self.private, self.first_plays = [], False, None

    async def handle(self, req):
        method = req.match_info["method"]
        q = req.query
        self.calls.append((method, dict(q)))
        if q.get("key") != KEY:
            raise web.HTTPForbidden()
        if method == "ISteamUser/ResolveVanityURL/v1/":
            if q["vanityurl"] == "me":
                return web.json_response({"response": {"steamid": ME, "success": 1}})
            return web.json_response({"response": {"success": 42, "message": "No match"}})
        if method == "ISteamUser/GetFriendList/v1/":
            assert q["steamid"] == ME and q["relationship"] == "friend"
            if self.private:
                raise web.HTTPUnauthorized()
            return web.json_response({"friendslist": {"friends": [{"steamid": f, "relationship": "friend", "friend_since": 1} for f in FRIENDS]
                                                      + [{"steamid": "bogus"}]}})
        if method == "IPlayerService/GetRecentlyPlayedGames/v1/":
            return web.json_response({"response": {"total_count": 1, "games": [
                {"appid": 1145360, "name": "Hades", "playtime_2weeks": 90, "playtime_forever": 3000}]}})
        if method == "ISteamUser/GetPlayerSummaries/v2/":
            ids = q["steamids"].split(",")
            assert len(ids) <= 100
            players = []
            for sid in ids:
                n = int(sid[-5:])
                p = {"steamid": sid, "personaname": f"Friend {n}", "personastate": 1 if n < 3 else 0, "lastlogoff": 1700000000,
                     "avatarmedium": f"{self.avatar_base}/avatar/{n}.jpg", "communityvisibilitystate": 3}
                if n == 1:
                    p.update(gameextrainfo="Hades", gameid="1145360")
                if n == 2:
                    p["personastate"] = 3
                if n == 0 and self.first_plays:
                    p.update(gameextrainfo=self.first_plays, personastate=1)
                players.append(p)
            return web.json_response({"response": {"players": players}})
        raise web.HTTPNotFound()

    async def avatar(self, req):
        return web.Response(body=b"avatar" + req.match_info["n"].encode(), content_type="image/jpeg")

    async def cdn(self, req):
        self.calls.append(("cdn", req.match_info["appid"]))
        return web.Response(body=b"cdn" + req.match_info["appid"].encode(), content_type="image/jpeg")


    async def store(self, req):
        self.calls.append(("store", req.query["appids"], req.query["l"]))
        data = {"short_description": "A <b>puzzle</b> &amp; more.", "genres": [{"description": "Action"}], "developers": ["Valve"],
                "release_date": {"date": "18 Apr 2011"}, "metacritic": {"score": 95},
                "screenshots": [{"path_thumbnail": f"{self.avatar_base}/avatar/9.jpg"}, {"path_thumbnail": "https://evil.example/x.jpg"}]}
        return web.json_response({req.query["appids"]: {"success": True, "data": data}})


class Host:
    def __init__(self):
        self.state, self.data, self.banners, self.http = {}, Path(os.environ["DASHHUB_DATA"]), [], None
        self.plugins, self.off = {}, set()

    def enabled(self, plugin):
        return plugin.id not in self.off

    def set_state(self, key, value):
        self.state[key] = json.loads(json.dumps(value))

    def kick(self, *_):
        pass

    def notify(self, app, title, body="", sticky=False, **_):
        self.banners.append((title, body))


def ask(**query):
    return SimpleNamespace(remote="192.168.1.20", query=query)


async def body(route, **query):
    return (await route(ask(**query))).body


async def missing(route, **query):
    try:
        await route(ask(**query))
    except web.HTTPNotFound:
        return
    raise AssertionError(f"served {query}")


async def main():
    vdf_tests()
    home = Path(tempfile.mkdtemp())
    root = make_tree(home)
    assert steam.find_root(home=home, platform="linux") == root.resolve()
    assert steam.find_root(home=home / "nobody", platform="linux") is None
    assert steam.find_root(folder=str(root)) == root.resolve()
    assert [p.name for p in steam.candidates(home, "darwin")] == ["Steam"]
    assert any("com.valvesoftware.Steam" in str(p) for p in steam.candidates(home, "linux"))

    assert steam.find_cover(root, "620").read_bytes() == JPEG
    assert steam.find_cover(root, "1145360").read_bytes() == JPEG + b"nested"
    assert steam.find_cover(root, "70").read_bytes() == JPEG + b"flat"
    assert steam.find_cover(root, "4000") is None and steam.find_cover(root, "../x") is None

    library = steam.Library()
    games = library.scan(root)
    assert [g["id"] for g in games] == ["620", "1145360", "70"], games
    assert games[0]["last"] == 1765000000 and games[0]["minutes"] == 600 and games[0]["size"] == 12.0 and games[2]["state"] == "ready"
    assert "dir" not in games[0] and library.dirs["620"] is None
    reads = dict(library.files)
    assert library.scan(root) == games and library.files == reads

    big = os.urandom(300_000)

    async def chunked(req):
        resp = web.StreamResponse()
        await resp.prepare(req)
        try:
            for i in range(0, len(big), 4096):
                await resp.write(big[i:i + 4096])
        except ConnectionError:
            pass
        return resp

    fake = FakeSteam()
    app = web.Application()
    app.router.add_get("/big", chunked)
    app.router.add_get("/{method:.+/v[12]/}", fake.handle)
    app.router.add_get("/avatar/{n}.jpg", fake.avatar)
    app.router.add_get("/cdn/{appid}/library_600x900.jpg", fake.cdn)
    app.router.add_get("/store", fake.store)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    url = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
    fake.avatar_base = url
    steam.API = url
    steam.CDN, steam.HEADER = url + "/cdn/{appid}/library_600x900.jpg", url + "/none/{appid}/header.jpg"
    steam.STORE = url + "/store"
    steam.avatar_ok = lambda u: u.startswith(url + "/avatar/")
    opened = []
    steam.open_url = opened.append

    host = Host()
    host.http = aiohttp.ClientSession()
    async with host.http.get(url + "/big") as r:
        assert await steam.read_capped(r, 1 << 20) == big
    async with host.http.get(url + "/big") as r:
        assert 1000 < len(await steam.read_capped(r, 1000)) < len(big)
    plugin, games = steam.Steam(host, HERE), steam.Games(host, HERE)
    host.plugins = {"games": games, "steam": plugin}
    plugin.config, games.config = {"folder": str(root)}, {}
    if sys.platform == "win32":
        sys.modules["winreg"] = fake_winreg(RunningAppID=0)
    for p in (games, plugin):
        await p.start()
        await p.poll()
    s, g = host.state["steam"], host.state["games"]
    assert s == {"found": True, "api": False, "connected": False, "friends_online": 0, "friends_in_game": 0}, s
    assert g == {"games": 3, "running": "", "running_id": "", "playing": False, "last_game": "Portal 2", "running_since": 0}, g
    assert plugin.status() is None and games.status() is None and games.found == {"steam"}
    assert [g["id"] for g in host.state["games_library"]] == ["620", "1145360", "70"] and fake.calls == []
    dock, *recent = games.presets
    assert (dock["widget"]["type"], dock["widget"]["layout"]) == ("games.programs", "dock")
    assert [p["widget"]["actions"][0] for p in recent] == [{"do": "games.launch", "game": "620"}, {"do": "games.launch", "game": "1145360"}]
    assert [p["widget"].get("launcher") for p in plugin.presets] == ["steam", None], "Steam offers a library of its own games"

    await games.launch("620")
    await games.launch("hades")
    assert opened == ["steam://rungameid/620", "steam://rungameid/1145360"]
    for bad in ("999", "620; rm -rf", ""):
        try:
            await games.launch(bad)
            raise AssertionError("launched " + bad)
        except RuntimeError as e:
            assert "isn't installed" in str(e)
    assert len(opened) == 2
    try:
        await games.end_game("620")
        raise AssertionError("stopped a game with no folder")
    except RuntimeError as e:
        assert "isn't running" in str(e)
    folder = home / "steamapps" / "common" / "Game"
    folder.mkdir(parents=True)
    exe = str(folder / "Game.exe") if sys.platform == "win32" else "Z:" + str(folder / "Game.exe").replace("/", "\\")
    game = subprocess.Popen([getattr(sys, "_base_executable", sys.executable), "-c", "import time; time.sleep(60)", exe])
    try:
        time.sleep(0.5)
        assert steam.stop_game(folder) == 1
        game.wait(timeout=10)
        assert steam.stop_game(folder) == 0
    finally:
        game.kill()
    options = json.loads(await body(games._games_route))
    assert [o["label"] for o in options] == ["Hades", "Half-Life", "Portal 2"]

    assert await body(games._cover, id="620") == JPEG
    await missing(games._cover, id="4000")
    await missing(games._cover, id="../../outside")
    os.remove(root / "appcache" / "librarycache" / "70_library_600x900.jpg")
    assert await body(games._cover, id="70") == b"wide" and not any(c[0] == "cdn" for c in fake.calls)
    games.config["cdn"] = True
    games.images.update({name: (bytes(steam.MAX_COVER), "image/jpeg") for name in ("first", "second")})
    assert await body(games._cover, id="70") == b"cdn70" and ("cdn", "70") in fake.calls
    assert list(games.images) == ["second", ("cdn", "70")], "the oldest pictures leave the memory when they weigh too much together"

    page = json.loads(await body(games._details, id="620", lang="fr"))
    trophies = {"done": 2, "total": 51, "list": [{"name": "New", "text": "b", "image": None, "done": True},
                {"name": "Old", "text": "a", "image": None, "done": True}, {"name": "Todo", "text": "c", "image": None, "done": False}]}
    assert page == {"text": "A puzzle & more.", "genres": ["Action"], "released": "18 Apr 2011", "developer": "Valve", "score": 95,
                    "shots": [f"{url}/avatar/9.jpg"], "achievements": trophies}, page
    assert ("store", "620", "french") in fake.calls
    await missing(games._details, id="4000")
    stores = len([c for c in fake.calls if c[0] == "store"])
    await body(games._details, id="620", lang="fr")
    assert len([c for c in fake.calls if c[0] == "store"]) == stores
    games.config["cdn"] = False
    games.store.clear()
    offline = json.loads(await body(games._details, id="620"))
    assert offline["text"] == "Offline text." and offline["developer"] == "Valve" and len([c for c in fake.calls if c[0] == "store"]) == stores
    assert [a["image"] for a in offline["achievements"]["list"]] == [None, None, None]
    games.config["cdn"] = True

    write(root / "registry.vdf", '"Registry" { "HKCU" { "Software" { "Valve" { "Steam" { "RunningAppID" "620" } } } } }')
    os.environ["HOME"] = str(home / "elsewhere")
    if sys.platform == "win32":
        sys.modules["winreg"] = fake_winreg(RunningAppID=620)
    await games.poll()
    s = host.state["games"]
    assert s["playing"] and s["running"] == "Portal 2" and s["running_id"] == "620"

    games.library.running = lambda root: "431960"
    await games.poll()
    assert not host.state["games"]["playing"], "Wallpaper Engine runs all day and is not a game"
    seen = []
    with mock.patch.object(steam.launchers, "find_running", lambda targets: seen.append(set(targets)) or {}), mock.patch.object(steam, "SOFTWARE", {"620"}):
        games.library.dirs = {"620": root, "70": root}
        with mock.patch.object(games.library, "scan", lambda *_: games.games):
            games._scan(root, [])
    assert "620" not in seen[0] and "70" in seen[0], "software is not looked for among the programs that run either"
    del games.library.running
    await games.poll()

    plugin.config.update(key=KEY, account="https://steamcommunity.com/id/me/", notify=True)
    await plugin.configure()
    await plugin.poll()
    assert plugin.status() is None, plugin.status()
    batches = [c for c in fake.calls if c[0] == "ISteamUser/GetPlayerSummaries/v2/"]
    assert [len(c[1]["steamids"].split(",")) for c in batches] == [100, 50]
    s = host.state["steam"]
    assert s["api"] and s["connected"] and s["friends_online"] == 3 and s["friends_in_game"] == 1
    friends = host.state["steam_friends"]
    assert [f["state"] for f in friends[:3]] == ["in_game", "online", "away"] and friends[0]["game"] == "Hades" and len(friends) == 150
    assert host.state["steam_recent"] == [{"id": "1145360", "name": "Hades", "minutes_2w": 90, "minutes": 3000}]
    assert KEY not in json.dumps(host.state) and ME not in json.dumps(host.state["steam"])
    assert await body(plugin._avatar, id=FRIENDS[1]) == b"avatar1"
    await missing(plugin._avatar, id="76561190000000000")
    assert host.banners == []
    assert plugin.wanted()

    calls = len(fake.calls)
    await plugin.poll()
    assert len(fake.calls) == calls
    plugin.friends_at = 0
    fake.first_plays = "Portal 2"
    await plugin.poll()
    assert host.banners == [("Friend 0 is playing Portal 2", "")], host.banners

    fake.private = True
    plugin.list_at = 0
    await plugin.poll()
    assert "private" in plugin.status().lower() and host.state["steam_friends"] == []
    calls = len(fake.calls)
    await plugin.poll()
    assert len(fake.calls) == calls
    fake.private = False
    plugin.config["key"] = "WRONGKEY0000"
    await plugin.configure()
    await plugin.poll()
    assert "refused" in plugin.status().lower() and KEY not in plugin.status()
    calls = len(fake.calls)
    await plugin.poll()
    assert len(fake.calls) == calls and "refused" in plugin.status().lower()
    plugin.config.update(key=KEY, account="nobody")
    await plugin.configure()
    await plugin.poll()
    assert "doesn't know" in plugin.status().lower()
    plugin.config["account"] = ""
    await plugin.configure()
    await plugin.poll()
    assert "steamid64" in plugin.status().lower()
    steam.API = "http://127.0.0.1:1"
    plugin.config["account"] = ME
    await plugin.configure()
    await plugin.poll()
    assert "isn't answering" in plugin.status().lower() and "127.0.0.1" not in plugin.status()
    assert host.state["games"]["games"] == 3

    plugin.config = {"folder": str(home / "nothing")}
    await plugin.configure()
    await plugin.poll()
    assert host.state["steam"]["found"] is False and "wasn't found" in plugin.status().lower()
    await games.poll()
    assert host.state["games_library"] == [] and games.found == set()

    plugin.config = {"folder": str(root)}
    host.off = {"steam"}
    await games.poll()
    assert host.state["games_library"] == [] and "no launcher" in games.status().lower(), "Steam turned off leaves the library"
    host.off = set()
    await games.poll()
    assert len(host.state["games_library"]) == 3

    await plugin.stop()
    await host.http.close()
    await runner.cleanup()


asyncio.run(main())
print("steam: ok")

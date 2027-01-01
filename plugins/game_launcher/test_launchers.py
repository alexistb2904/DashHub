import asyncio
import atexit
import importlib.util
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zlib
from pathlib import Path
from types import SimpleNamespace

from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("steam_plugin", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
steam = importlib.util.module_from_spec(spec)
sys.modules["steam_plugin"] = steam
spec.loader.exec_module(steam)
launchers = steam.launchers

PNG = b"\x89PNG\r\n\x1a\nart"


def bvdf(tree):
    out = b""
    for key, value in tree.items():
        name = key.encode() + b"\x00"
        if isinstance(value, dict):
            out += b"\x00" + name + bvdf(value)
        elif isinstance(value, int):
            out += b"\x02" + name + struct.pack("<i", value)
        else:
            out += b"\x01" + name + value.encode() + b"\x00"
    return out + b"\x08"


def shortcuts_file(*entries):
    return bvdf({"shortcuts": {str(i): e for i, e in enumerate(entries)}}) + b"\x08"


def epic_item(app, name, **extra):
    return json.dumps({"FormatVersion": 0, "AppName": app, "DisplayName": name, "CatalogNamespace": "ns1", "CatalogItemId": "item1",
                       "InstallLocation": "C:\\Games\\" + name, "InstallSize": 25_000_000_000, "AppCategories": ["public", "games", "applications"],
                       "MainGameAppName": app, "bIsIncompleteInstall": False, **extra})


APPX = '''<?xml version="1.0" encoding="utf-8"?>
<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10" xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10">
  <Identity Name="Microsoft.624F8B84B80" Publisher="CN=Microsoft Corporation, O=Microsoft Corporation, L=Redmond, S=Washington, C=US" Version="1.0.0.0"/>
  <Properties><DisplayName>{name}</DisplayName><Logo>Assets\\StoreLogo.png</Logo></Properties>
  <Applications>
    <Application Id="Game" Executable="gamelaunchhelper.exe">
      <uap:VisualElements DisplayName="{name}" Square150x150Logo="Assets\\Square150.png" Square44x44Logo="Assets\\Square44.png"/>
    </Application>
  </Applications>
</Package>'''

GAME_CONFIG = '''<?xml version="1.0"?><Game configVersion="1"><ShellVisuals DefaultDisplayName="Forza Horizon 5" /></Game>'''


def lutris_db(folder, game="/games/supertux"):
    import sqlite3

    folder.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(folder / "pga.db")
    con.execute("CREATE TABLE games (id INTEGER, name TEXT, slug TEXT, runner TEXT, installed INTEGER, lastplayed INTEGER, playtime REAL, directory TEXT)")
    con.executemany("INSERT INTO games VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [(3, "SuperTux", "supertux", "linux", 1, 1700000400, 2.5, game),
                                                                        (4, "Removed", "removed", "wine", 0, 0, 0, "")])
    con.commit()
    con.close()
    return folder / "pga.db"


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data) if isinstance(data, bytes) else path.write_text(data, "utf-8")
    return path


def parser_tests(home):
    tree = launchers.parse_binary_vdf(bvdf({"Root": {"Name": "é", "N": -5, "Sub": {}}}))
    assert tree == {"root": {"name": "é", "n": -5, "sub": {}}}, tree
    full = shortcuts_file({"appid": -100, "AppName": "Heroic Game", "Exe": '"/usr/bin/flatpak"', "StartDir": '"/home/me/"', "LastPlayTime": 1700000000},
                          {"appid": 5, "AppName": "Hidden", "Exe": "x", "IsHidden": 1},
                          {"AppName": "Old Shortcut", "Exe": '"C:\\Games\\old.exe"'},
                          {"appid": 7, "AppName": "", "Exe": "nameless"})
    assert launchers.parse_binary_vdf(full[:-9]) is None and launchers.shortcuts(full[:20]) is None and launchers.shortcuts(b"") == []
    found = launchers.shortcuts(full)
    legacy = zlib.crc32(b'"C:\\Games\\old.exe"Old Shortcut') | 0x80000000
    assert found == [{"appid": 2**32 - 100, "name": "Heroic Game", "exe": "/usr/bin/flatpak", "dir": "/home/me/", "last": 1700000000},
                     {"appid": legacy, "name": "Old Shortcut", "exe": "C:\\Games\\old.exe", "dir": None, "last": 0}], found
    assert launchers.shortcut_url(2**32 - 100) == f"steam://rungameid/{((2**32 - 100) << 32) | 0x02000000}"

    grid = home / "grid"
    write(grid / "77.jpg", b"wide")
    assert launchers.grid_art(grid, 77).name == "77.jpg"
    write(grid / "77p.png", PNG)
    assert launchers.grid_art(grid, 77).name == "77p.png" and launchers.grid_art(grid, 78) is None

    game = launchers.epic_manifest(epic_item("Fortnite", "Fortnite"))
    assert game == {"key": "Fortnite", "name": "Fortnite", "catalog": "item1", "dir": "C:\\Games\\Fortnite", "size": 25.0, "state": "ready",
                    "url": "com.epicgames.launcher://apps/ns1%3Aitem1%3AFortnite?action=launch&silent=true"}, game
    assert launchers.epic_manifest(epic_item("DLC1", "Pack", MainGameAppName="Fortnite")) is None
    assert launchers.epic_manifest(epic_item("Addon", "Pack", AppCategories=["addons", "games"])) is None
    assert launchers.epic_manifest(epic_item("Tool", "Unreal", AppCategories=["applications"])) is None
    assert launchers.epic_manifest(epic_item("A&b=c", "Bad")) is None and launchers.epic_manifest("{") is None
    assert launchers.epic_manifest(epic_item("Big", "Big", bIsIncompleteInstall=True))["state"] == "updating"
    assert launchers.epic_manifest(epic_item("NoName", ""))["name"] == "NoName"

    info = json.dumps({"gameId": "1207658924", "playTasks": [
        {"category": "document", "type": "FileTask", "path": "manual.pdf"},
        {"category": "game", "type": "FileTask", "path": "bin\\launcher.exe", "arguments": "-x"},
        {"category": "game", "type": "FileTask", "isPrimary": True, "path": "Witcher.exe", "workingDir": "bin", "arguments": "-fast"}]})
    assert launchers.gog_info(info) == ("Witcher.exe", "-fast", "bin") and launchers.gog_info("[]") is None and launchers.gog_info("{") is None
    assert launchers.gog_game("1207658924", {"gameName": "The Witcher", "path": "C:\\GOG\\Witcher"})["name"] == "The Witcher"
    assert launchers.gog_game("1", {"gameName": "DLC", "path": "C:\\x", "dependsOn": "1207658924"}) is None
    assert launchers.gog_game("x1", {"gameName": "A", "path": "C:\\x"}) is None and launchers.gog_game("2", {"gameName": "A"}) is None
    gog_dir = home / "GOG" / "Witcher"
    write(gog_dir / "goggame-1207658924.info", info)
    exe, args, cwd = launchers.gog_launch({"key": "1207658924", "dir": str(gog_dir)})
    assert (exe, args, cwd) == (gog_dir / "Witcher.exe", "-fast", gog_dir / "bin")
    exe, args, cwd = launchers.gog_launch({"key": "5", "dir": str(gog_dir), "exe": str(gog_dir / "a.exe"), "args": "-w"})
    assert (exe, args, cwd) == (gog_dir / "a.exe", "-w", gog_dir) and launchers.gog_launch({"key": "5", "dir": str(gog_dir)}) is None

    assert launchers.publisher_hash("CN=Microsoft Corporation, O=Microsoft Corporation, L=Redmond, S=Washington, C=US") == "8wekyb3d8bbwe"
    assert launchers.publisher_hash("CN=Microsoft Windows, O=Microsoft Corporation, L=Redmond, S=Washington, C=US") == "cw5n1h2txyewy"
    app = launchers.appx_manifest(APPX.format(name="Halo Infinite"))
    assert app == {"name": "Halo Infinite", "family": "Microsoft.624F8B84B80_8wekyb3d8bbwe", "app": "Game",
                   "logos": ["Assets\\Square150.png", "Assets\\Square44.png", "Assets\\StoreLogo.png"]}, app
    assert launchers.appx_manifest(APPX.format(name="ms-resource:Name"))["name"] is None
    assert launchers.appx_manifest("<Package/>") is None and launchers.appx_manifest("<x") is None
    assert launchers.game_config_name(GAME_CONFIG) == "Forza Horizon 5" and launchers.game_config_name("<Game/>") is None
    assert launchers.gaming_roots(b"RGBX\x01\x00\x00\x00" + "\\XboxGames\x00".encode("utf-16-le")) == ["\\XboxGames"]
    assert launchers.gaming_roots(b"junk") == []
    assets = home / "xbox" / "Assets"
    for scale in (100, 200, 150):
        write(assets / f"Square150.scale-{scale}.png", PNG + bytes([scale]))
    assert launchers.logo_file(home / "xbox", "Assets\\Square150.png").name == "Square150.scale-200.png"
    assert launchers.logo_file(home / "xbox", "Assets\\Nope.png") is None
    assert launchers.logo_file(home / "xbox", "Assets\\..\\Assets\\Square150.png") is None, "a logo path never climbs out of the game"
    assert launchers.logo_file(home / "xbox", "\\\\evil.example\\share\\Square150.png") is None, "nor names a network share"

    libs = launchers.clean_libraries([
        {"id": "0123abcd", "name": "  Mix  ", "sources": ["epic", "steam", "bogus"], "hidden": ["epic:Sugar", "", 5],
         "programs": [{"id": "aaaaaaaaaaaa", "name": "Solitaire", "path": "/opt/sol", "process": "sol", "cover": "0123456789abcdef01234567.png"},
                      {"id": "aaaaaaaaaaaa", "name": "", "path": '"C:\\Games\\Celeste.exe"', "cover": "../../x.png"},
                      {"name": "Empty", "path": " "}, "junk"]},
        {"id": "0123abcd", "name": "", "sources": "steam", "programs": None}, "junk"])
    assert [(l["name"], l["sources"], l["hidden"]) for l in libs] == [("Mix", ["steam", "epic"], ["epic:Sugar"]), ("Library", [], [])], libs
    assert libs[0]["id"] == "0123abcd" and libs[1]["id"] != "0123abcd" and len(libs[1]["id"]) == 8
    one, two = libs[0]["programs"]
    assert one == {"id": "aaaaaaaaaaaa", "name": "Solitaire", "path": "/opt/sol", "process": "sol", "cover": "0123456789abcdef01234567.png"}
    assert two["id"] != "aaaaaaaaaaaa" and two["name"] == "Celeste" and two["cover"] == ""
    assert len(launchers.clean_libraries([{"programs": [{"path": "x"}] * 300}] * 60)) == 50
    games = [{"id": "620", "source": "steam"}, {"id": "epic:Sugar", "source": "epic"}, {"id": "epic:B", "source": "epic"},
             {"id": "gog:1", "source": "gog"}, {"id": "custom:aaaaaaaaaaaa", "source": "custom"}, {"id": f"custom:{two['id']}", "source": "custom"}]
    ids = lambda found: [g["id"] for g in found]
    assert ids(launchers.pick(games, libs)) == ["620", "epic:B", "custom:aaaaaaaaaaaa", f"custom:{two['id']}"]
    assert ids(launchers.pick(games, libs, {libs[1]["id"]})) == []
    assert ids(launchers.pick(games, libs, programs_only=True)) == ["custom:aaaaaaaaaaaa", f"custom:{two['id']}"]

    heroic = home / "heroic"
    write(heroic / "installed.json", json.dumps({"Quail": {"title": "Rocket League", "install_path": "/games/rl", "install_size": 20e9},
                                                "Dlc": {"title": "Pack", "is_dlc": True}, "bad id!": {"title": "x"}}))
    assert launchers.heroic_epic((heroic / "installed.json").read_text()) == [
        {"key": "Quail", "name": "Rocket League", "dir": "/games/rl", "runner": "legendary", "size": 20.0}]
    assert launchers.heroic_gog(json.dumps({"installed": [{"appName": "1453375253", "install_path": "/games/Shovel Knight"}, {"appName": "x"}]}),
                                json.dumps({"games": [{"app_name": "1453375253", "title": "Shovel Knight: Treasure Trove"}]})) == [
        {"key": "1453375253", "name": "Shovel Knight: Treasure Trove", "dir": "/games/Shovel Knight", "runner": "gog", "size": 0}]
    assert launchers.heroic_gog(json.dumps({"installed": [{"appName": "7", "install_path": "C:\\GOG\\Keep"}]}), "")[0]["name"] == "Keep"
    assert launchers.heroic_sideload(json.dumps({"games": [{"app_name": "abc", "title": "itch game", "folder_name": "/g"}, {"app_name": "x"}]}))[0]["runner"] == "sideload"
    assert launchers.heroic_epic("{") == [] and launchers.heroic_gog("[]", "") == []
    assert launchers.heroic_times(json.dumps({"Quail": {"firstPlayed": "2023-01-01T00:00:00.000Z", "lastPlayed": "2023-11-14T22:13:20.000Z", "totalPlayed": 95},
                                              "Bare": {"lastPlayed": "nope"}, "Odd": 3})) == {"Quail": (1700000000, 95), "Bare": (0, 0)}
    assert launchers.heroic_times("{") == {} and launchers.iso_stamp("2023-11-14 22:13:20") == 1700000000 and launchers.iso_stamp(None) == 0
    import sqlite3
    galaxy = home / "galaxy-2.0.db"
    con = sqlite3.connect(galaxy)
    con.executescript("CREATE TABLE LastPlayedDates (gameReleaseKey TEXT, lastPlayedDate TEXT); CREATE TABLE GameTimes (releaseKey TEXT, minutesInGame INTEGER);"
                      "INSERT INTO LastPlayedDates VALUES ('gog_1207658924', '2023-11-14 22:13:20'), ('steam_620', '2023-11-14 22:13:20');"
                      "INSERT INTO GameTimes VALUES ('gog_1207658924', 754), ('gog_x', 3);")
    con.commit()
    con.close()
    assert launchers.galaxy_times(galaxy) == {"1207658924": (1700000000, 754)} and launchers.galaxy_times(home / "none.db") == {}
    assert launchers.galaxy_installed(galaxy) == {} and launchers.galaxy_installed(home / "none.db") == {}
    con = sqlite3.connect(galaxy)
    con.executescript("CREATE TABLE InstalledBaseProducts (productId INTEGER, installationPath TEXT); CREATE TABLE LimitedDetails (productId INTEGER, title TEXT);"
                      "INSERT INTO InstalledBaseProducts VALUES (1207658924, '/Applications/Unreal Gold.app'), (42, '/Games/Untitled');"
                      "INSERT INTO LimitedDetails VALUES (1207658924, 'Unreal Gold');")
    con.commit()
    con.close()
    installed = launchers.galaxy_installed(galaxy)
    assert installed == {"1207658924": {"path": "/Applications/Unreal Gold.app", "gameName": "Unreal Gold"},
                         "42": {"path": "/Games/Untitled", "gameName": "Untitled"}}
    assert launchers.gog_game("1207658924", installed["1207658924"])["name"] == "Unreal Gold"
    write(home / "GOG" / "Quake.app" / "Contents" / "Info.plist", b"")
    assert launchers.mac_app(home / "GOG") == home / "GOG" / "Quake.app" and launchers.mac_app(home / "none") is None
    assert launchers.mac_app(home / "GOG" / "Quake.app") == home / "GOG" / "Quake.app"
    big = home / "sized"
    write(big / "a" / "b" / "data.pak", b"")
    with open(big / "a" / "b" / "data.pak", "r+b") as f:
        f.truncate(250_000_000)
    write(big / "small.txt", b"x" * 10)
    now = 1_800_000_000
    shelf = [{"name": "b", "last": now - 100 * 86400, "minutes": 50, "size": 3, "features": ["coop"]},
             {"name": "A", "last": 0, "minutes": 0, "size": 9, "features": []},
             {"name": "c", "last": now - 86400, "minutes": 500, "size": 0, "features": ["solo", "coop"]}]
    names = lambda show="", order="": [g["name"] for g in launchers.arrange(shelf, show, order, now)]
    assert names() == ["b", "A", "c"] and names(order="name") == ["A", "b", "c"] and names(order="playtime") == ["c", "b", "A"]
    assert names(order="size") == ["A", "b", "c"] and names("new") == ["A"] and names("recent") == ["c"] and names("forgotten") == ["b"]
    assert names("coop", "name") == ["b", "c"] and names("solo") == ["c"]
    import psutil
    me = Path(psutil.Process().exe())
    running = launchers.find_running({"me": (me, True), "drive": (Path(me.anchor), False), "other": (home / "nothing.exe", True)})
    assert set(running) == {"me"} and running["me"] <= psutil.Process().create_time() + 0.1, running
    placed = launchers.drives([(big, 1.5), (big / "a", 2.0)])
    assert len(placed) == 1 and placed[0]["games"] == 2 and placed[0]["games_gb"] == 3.5 and placed[0]["total_gb"] > 0, placed
    lib = home / "limits"
    for n in range(50):
        write(lib / "Huge" / f"file{n:03}.pak", b"")
    write(lib / "Keep" / "goggame-1.info", b"{}")
    write(lib / "Keep" / "deep" / "goggame-2.info", b"{}")
    for n in range(5):
        (lib / "Many" / f"sub{n}").mkdir(parents=True)
    left = [5]
    assert len(list(launchers.entries(lib / "Huge", 100, left))) == 5 and left == [0], "the scan's shared budget stops the reading"
    assert len(list(launchers.entries(lib / "Huge", 3, [100]))) == 3, "a folder's own limit stops the reading"
    is_info = lambda name: name.startswith("goggame-") and name.endswith(".info")
    assert [f.name for _, f in launchers.marked([lib], is_info)] == ["goggame-1.info"], "never deeper than the folders right inside"
    assert [d.name for d in launchers.children(lib / "Many")] == [f"sub{n}" for n in range(5)]
    launchers.PICKED_CHILDREN = 2
    assert len(launchers.children(lib / "Many")) == 2
    launchers.PICKED_CHILDREN = 200
    assert launchers.marked([home / "missing"], is_info) == [] and launchers.folder_size(lib, seconds=-1) is None
    assert launchers.folder_size(big) == 0.3 and launchers.folder_size(big, most=2) is None and launchers.folder_size(home / "none") is None
    assert launchers.heroic_url("Quail", "legendary") == "heroic://launch?appName=Quail&runner=legendary"
    assert [p.name for p in launchers.heroic_folders(home, "linux")] == ["heroic", "heroic"] and launchers.lutris_folders(home, "win32") == []
    db = lutris_db(home / "lutris")
    assert launchers.lutris_games(db) == [{"key": "3", "name": "SuperTux", "slug": "supertux", "dir": "/games/supertux", "last": 1700000400,
                                           "minutes": 150, "size": 0}]
    assert launchers.lutris_games(home / "nothing.db") == []
    write(home / "lutris" / "banners" / "supertux.jpg", b"banner")
    assert launchers.lutris_art(home / "lutris", "supertux").name == "supertux.jpg" and launchers.lutris_art(home / "lutris", "../x") is None
    assert launchers.is_uri("heroic://launch/legendary/Fortnite") and launchers.is_uri("steam://rungameid/10")
    assert not launchers.is_uri("C:\\Games\\a.exe") and not launchers.is_uri("C:/Games/a.exe") and not launchers.is_uri("/usr/bin/x")
    assert launchers.image_type("a.PNG") == "image/png" and launchers.image_type("a.exe") is None
    assert steam.same_name("DOOM™ Eternal") == steam.same_name("Doom Eternal") != steam.same_name("Doom")


class Host:
    def __init__(self):
        self.state, self.banners, self.http, self.settings = {}, [], None, {"port": 9000}
        self.data = Path(os.environ["DASHHUB_DATA"])

    def set_state(self, key, value):
        self.state[key] = json.loads(json.dumps(value))

    def kick(self, *_):
        pass

    def enabled(self, plugin):
        return True

    def launchers(self, folder, *sources):
        """The launcher extensions that are on, as the library finds them. The games added to Steam follow a Steam setting."""
        steam_ext = SimpleNamespace(config={"folder": folder, "shortcuts": "shortcut" in sources})
        self.plugins = {"games": getattr(self, "plugins", {}).get("games"), "steam": steam_ext, **{s: SimpleNamespace() for s in sources if s != "shortcut"}}

    def notify(self, *a, **k):
        pass


class Req(dict):
    def __init__(self, role="control", body=None, **query):
        super().__init__(role=role)
        self.remote, self.query, self.body = "192.168.1.20", query, body

    async def json(self):
        return self.body


def ask(**query):
    return Req(**query)


async def body(route, **query):
    return (await route(ask(**query))).body


async def missing(route, **query):
    try:
        await route(ask(**query))
    except web.HTTPNotFound:
        return
    raise AssertionError(f"served {query}")


async def refused(coro, text):
    try:
        await coro
    except RuntimeError as e:
        assert text in str(e), e
        return
    raise AssertionError("no error")


def make_pc(home):
    root = home / "Steam"
    write(root / "steamapps" / "libraryfolders.vdf", '"libraryfolders" { }')
    write(root / "steamapps" / "appmanifest_620.acf", '"AppState" { "appid" "620" "name" "Portal 2" "StateFlags" "4" "LastPlayed" "1700000300" }')
    config = root / "userdata" / "42" / "config"
    write(config / "shortcuts.vdf", shortcuts_file(
        {"appid": -100, "AppName": "Heroic: Fortnite", "Exe": '"/usr/bin/flatpak"', "LastPlayTime": 1700000500},
        {"appid": 300, "AppName": "Fortnite™", "Exe": '"C:\\Epic\\Fortnite.exe"', "LastPlayTime": 1700000100},
        {"appid": 301, "AppName": "Celeste", "Exe": '"/opt/Celeste/Celeste"'}))
    write(config / "grid" / f"{2**32 - 100}p.png", PNG)
    write(home / "secret.png", b"secret")
    os.symlink(home / "secret.png", config / "grid" / "301p.png")

    epic = home / "Epic" / "Manifests"
    write(epic / "A.item", epic_item("Fortnite", "Fortnite", InstallLocation=str(home / "Fortnite")))
    write(epic / "B.item", epic_item("Sugar", "Hades II", InstallLocation=str(home / "Hades II")))
    write(epic / "C.item", epic_item("Dlc", "Hades II Pack", MainGameAppName="Sugar"))

    gog_dir = home / "GOG" / "Witcher"
    write(gog_dir / "goggame-1207658924.info", json.dumps({"playTasks": [{"category": "game", "type": "FileTask", "isPrimary": True, "path": "Witcher.exe"}]}))
    write(gog_dir / "Witcher.exe", b"MZ")
    gog = {"1207658924": {"gameName": "The Witcher", "path": str(gog_dir)}, "1": {"gameName": "Witcher DLC", "path": "x", "dependsOn": "1207658924"}}

    xbox = home / "XboxGames"
    content = xbox / "Halo Infinite" / "Content"
    write(content / "appxmanifest.xml", APPX.format(name="Halo Infinite"))
    write(content / "Assets" / "Square150.scale-200.png", PNG + b"halo")
    forza = xbox / "Forza Horizon 5" / "Content"
    write(forza / "appxmanifest.xml", APPX.format(name="ms-resource:AppName").replace("624F8B84B80", "SunriseBaseGame"))
    write(forza / "MicrosoftGame.config", GAME_CONFIG)
    write(xbox / "Broken" / "Content" / "appxmanifest.xml", "<x")

    games = home / "My Games"
    marker = games / "ran.txt"
    script = write(games / "Solitaire.sh", f"#!/bin/sh\necho \"$PWD\" > '{marker}'\nsleep 30\n")
    script.chmod(0o755)
    write(games / "solitaire.png", PNG + b"own")
    return root, epic, gog, xbox, script, marker


async def main():
    home = Path(tempfile.mkdtemp())
    atexit.register(shutil.rmtree, home, ignore_errors=True)
    parser_tests(home / "parsers")
    root, epic, gog, xbox, script, marker = make_pc(home)
    launchers.epic_folders = lambda: [epic]
    launchers.eglv2_roots = lambda: []
    launchers.gog_registry = lambda: gog
    launchers.xbox_folders = lambda: [xbox]
    launchers.uninstall_entries, launchers.registry_tree = dict, lambda *a: {}
    launchers.riot_folders = launchers.amazon_folders = launchers.itch_folders = list
    opened, programs, appx = [], [], []
    steam.open_url = opened.append
    steam.start_appx = appx.append
    real_start = steam.start_program
    steam.start_program = lambda *a: programs.append(a)

    heroic = home / "heroic"
    write(heroic / "legendaryConfig" / "legendary" / "installed.json", json.dumps({"Quail": {"title": "Rocket League", "install_path": str(home / "rl")}}))
    lutris = home / "lutris"
    lutris_db(lutris, str(home / "supertux"))
    for folder in ("rl", "supertux", "Hades II", "Fortnite"):
        (home / folder).mkdir()
    write(lutris / "coverart" / "supertux.jpg", b"tux")
    write(heroic / "store" / "timestamp.json", json.dumps({"Quail": {"lastPlayed": "2023-11-14T22:14:20.000Z", "totalPlayed": 42}}))
    galaxy = home / "galaxy-2.0.db"
    import sqlite3
    con = sqlite3.connect(galaxy)
    con.executescript("CREATE TABLE GameTimes (releaseKey TEXT, minutesInGame INTEGER); INSERT INTO GameTimes VALUES ('gog_1207658924', 754);")
    con.commit()
    con.close()
    launchers.galaxy_db = lambda: galaxy
    with open(home / "GOG" / "Witcher" / "data.pak", "wb") as f:
        f.truncate(250_000_000)
    launchers.heroic_folders = lambda: [heroic]
    launchers.lutris_folders = lambda: [lutris]
    from dashhub.platform import apps
    from dashhub.media import photos
    apps.app_icon = lambda path, process: b"\x89PNGicon" if path.endswith("Portal2.exe") else None

    host = Host()
    plugin = steam.Games(host, HERE)
    plugin.config = {}
    host.launchers(str(root), *steam.SOURCES)
    host.plugins["games"] = plugin
    await plugin.start()
    # the Steam of the PC running the test may be playing a game right now
    plugin.library.running = lambda root: ""
    await plugin.poll()
    assert host.state["games_libraries"] == [] and not any(g["source"] == "custom" for g in host.state["games_library"])

    photo = "0123456789abcdef01234567.png"
    write(photos.FOLDER / photo, PNG + b"own")
    sent = [{"id": "0123abcd", "name": "Mix", "sources": ["steam", "epic", "heroic"], "hidden": ["epic:Sugar"],
             "programs": [{"id": "aaaaaaaaaaaa", "name": "Solitaire", "path": str(script), "process": "", "cover": photo},
                          {"id": "bbbbbbbbbbbb", "name": "Minecraft", "path": "minecraft://", "process": "", "cover": ""}]},
            {"id": "4567cdef", "name": "Programs", "sources": [], "hidden": [],
             "programs": [{"id": "cccccccccccc", "name": "Portal 2", "path": "C:\\Portal2.exe", "process": "", "cover": ""}]}]
    for role, route in (("control", plugin._save_libraries), ("view", plugin._libraries_route)):
        try:
            await route(Req(role=role, body={"libraries": sent}))
            raise AssertionError("a screen changed or read the libraries")
        except web.HTTPForbidden:
            pass
    try:
        await plugin._save_libraries(Req(role="admin", body=None))
    except web.HTTPBadRequest:
        pass
    back = json.loads((await plugin._save_libraries(Req(role="admin", body={"libraries": sent}))).body)
    assert back["libraries"] == sent and json.loads(plugin._libraries_file.read_text()) == sent
    assert (plugin._covers / photo).read_bytes() == PNG + b"own"
    photos.find(photo).unlink()
    assert json.loads((await plugin._libraries_route(Req(role="admin"))).body)["libraries"] == sent
    docked = [{"id": "app:0", "name": "Zed", "path": "C:\\Zed.lnk", "process": "Zed.exe"}, {"id": "app:1", "name": "Portal 2", "path": "C:\\Portal2.exe", "process": ""}]
    mine = await plugin.library_for("My apps", docked)
    assert mine and mine == await plugin.library_for("My apps", docked) and len(plugin.libraries) == 3, "the same apps share one library"
    assert [g["name"] for g in plugin.games_of({"type": "games.programs", "libraries": [mine]})] == ["Zed", "Portal 2"], "in the order they were picked"
    assert (await plugin._cover(Req(id=f"custom:{plugin.libraries[-1]['programs'][1]['id']}", icon="1"))).body == b"\x89PNGicon"
    await plugin._save_libraries(Req(role="admin", body={"libraries": sent}))
    assert host.state["games_libraries"] == [
        {"id": "0123abcd", "name": "Mix", "sources": ["steam", "epic", "heroic"], "hidden": ["epic:Sugar"], "programs": ["custom:aaaaaaaaaaaa", "custom:bbbbbbbbbbbb"]},
        {"id": "4567cdef", "name": "Programs", "sources": [], "hidden": [], "programs": ["custom:cccccccccccc"]}]

    library = host.state["games_library"]
    shortcut, celeste = f"shortcut:{2**32 - 100}", "shortcut:301"
    solitaire, minecraft, portal = "custom:aaaaaaaaaaaa", "custom:bbbbbbbbbbbb", "custom:cccccccccccc"
    family = "Microsoft.624F8B84B80_8wekyb3d8bbwe"
    assert [(g["id"], g["source"]) for g in library] == [
        (shortcut, "shortcut"), ("lutris:3", "lutris"), ("620", "steam"), ("shortcut:300", "shortcut"), ("heroic:legendary.Quail", "heroic"),
        (celeste, "shortcut"), ("xbox:Microsoft.SunriseBaseGame_8wekyb3d8bbwe", "xbox"), ("epic:Sugar", "epic"), ("xbox:" + family, "xbox"),
        (minecraft, "custom"), (portal, "custom"), (solitaire, "custom"), ("gog:1207658924", "gog")], \
        [(g["id"], g["name"]) for g in library]
    by = {g["id"]: g for g in library}
    assert by["xbox:Microsoft.SunriseBaseGame_8wekyb3d8bbwe"]["name"] == "Forza Horizon 5" and by["epic:Sugar"]["name"] == "Hades II"
    assert by["lutris:3"]["minutes"] == 150 and by["lutris:3"]["last"] == 1700000400 and by[portal]["name"] == "Portal 2"
    assert by["heroic:legendary.Quail"]["last"] == 1700000060 and by["heroic:legendary.Quail"]["minutes"] == 42
    assert by["gog:1207658924"]["minutes"] == 754 and by["gog:1207658924"]["last"] == 0
    await asyncio.wait_for(plugin.measuring, 30)
    assert {g["id"]: g["size"] for g in host.state["games_library"]}["gog:1207658924"] == 0.3, "a GOG game's folder is measured"
    assert json.loads(plugin._sizes_file.read_text())["gog:1207658924"]["gb"] == 0.3 and "epic:Sugar" not in json.loads(plugin._sizes_file.read_text()), "a launcher that gives the size is trusted"
    assert by["xbox:" + family]["fit"] == "logo" and by[minecraft]["fit"] == "logo" and "fit" not in by[solitaire]
    assert library[0]["last"] == 1700000500 and library[0]["state"] == "ready" and library[0]["minutes"] == 0
    s = host.state["games"]
    assert s["games"] == 13 and s["last_game"] == "Heroic: Fortnite"
    assert plugin.found == {"steam", "epic", "gog", "xbox", "heroic", "lutris"}, plugin.found
    assert "flatpak" not in json.dumps(host.state) and str(script) not in json.dumps(host.state)
    assert by["620"]["store"] and by["xbox:" + family]["store"] and not by["gog:1207658924"]["store"] and not by[solitaire]["store"]
    assert by["gog:1207658924"]["folder"] and not by[solitaire]["folder"] and by["620"]["features"] == []
    assert isinstance(host.state["games_disks"], list) and host.state["games"]["running_since"] == 0
    await plugin.open_store("620")
    await plugin.open_store("xbox:" + family)
    assert opened[-2:] == ["steam://store/620", f"ms-windows-store://pdp/?PFN={family}"], opened
    await refused(plugin.open_store("gog:1207658924"), "store")
    await plugin.open_folder("gog:1207658924")
    assert Path(opened[-1]).resolve() == (home / "GOG" / "Witcher").resolve()
    assert opened[-1].endswith(os.sep), "Windows would run a Witcher.exe beside the folder without the ending separator"
    await refused(plugin.open_folder(solitaire), "folder")
    picked, real_launch = [], plugin.launch
    async def fake_launch(game=""):
        picked.append(game)
    plugin.launch = fake_launch
    plugin.feats["gog:1207658924"] = {"at": time.time(), "f": ["coop"]}
    plugin._decorate()
    await plugin.random_game()
    await plugin.random_game()
    assert len(picked) == 1, "a second press right after the first must not start another game"
    found, real_poll = plugin.games, plugin.poll
    async def slow_poll():
        await asyncio.sleep(0)
        plugin.games = found
    plugin.games, plugin.poll, plugin.random_at = [], slow_poll, float("-inf")
    await asyncio.gather(plugin.random_game(), plugin.random_game())
    plugin.poll = real_poll
    assert len(picked) == 2, "two presses while the library loads must start one game"
    for _ in range(20):
        plugin.random_at = float("-inf")
        await plugin.random_game()
    assert not any(g.startswith("custom:") for g in picked) and len(set(picked)) > 1, picked
    picked.clear()
    plugin.random_at = float("-inf")
    await plugin.random_game(show="coop")
    assert picked == ["gog:1207658924"]
    plugin.random_at = float("-inf")
    await refused(plugin.random_game(show="coop", launcher="epic"), "")
    plugin.launch = real_launch
    opened.clear()

    ids = lambda w: [g["id"] for g in plugin.games_of(w)]
    assert ids({"type": "games.library"}) == [g["id"] for g in library]
    assert ids({"type": "games.library", "games": [{"value": "620"}]}) == ["620"]
    assert ids({"type": "games.library", "launcher": "epic"}) == ["epic:Sugar"] and ids({"type": "games.library", "launcher": "steam"}) == ["620"]
    assert ids({"type": "games.library", "launcher": "shortcut"}) == [shortcut, "shortcut:300", celeste]
    assert ids({"type": "games.library", "launcher": "epic", "games": [{"value": "620"}]}) == []
    assert ids({"type": "games.library", "launcher": "epic", "mine": True}) == ids({"type": "games.library", "mine": True}), "my libraries win"
    assert ids({"type": "games.library", "mine": True, "libraries": ["0123abcd"]}) == ["620", "heroic:legendary.Quail", minecraft, solitaire]
    assert ids({"type": "games.library", "mine": True}) == ["620", "heroic:legendary.Quail", minecraft, portal, solitaire]
    assert ids({"type": "games.programs"}) == [solitaire, minecraft, portal]
    assert ids({"type": "games.programs", "libraries": ["4567cdef"]}) == [portal]
    faces = plugin.stream_deck({"type": "games.programs", "libraries": ["4567cdef"]}, 2, 1)["faces"]
    assert len(faces) == 1 and faces[0]["do"] == [{"do": "games.launch", "game": portal}]
    assert plugin.stream_deck({"type": "games.programs", "libraries": ["nope"]}, 2, 1) == steam.keyart.away("app")

    options = json.loads(await body(plugin._games_route))
    assert options[0] == {"value": "620", "label": "Portal 2", "icon": "gamepad", "group": "Steam"}
    assert {o["group"] for o in options} == {"Steam", "Added in DashHub", "Added to Steam", "Epic Games", "GOG", "Xbox", "Heroic", "Lutris"}

    assert await body(plugin._cover, id=shortcut) == PNG
    assert await body(plugin._cover, id="xbox:" + family) == PNG + b"halo"
    assert await body(plugin._cover, id=solitaire) == PNG + b"own"
    assert await body(plugin._cover, id=portal) == b"\x89PNGicon"
    assert await body(plugin._cover, id="lutris:3") == b"tux"
    for nothing in (celeste, "epic:Sugar", "shortcut:999", minecraft, "heroic:legendary.Quail"):
        await missing(plugin._cover, id=nothing)
    assert json.loads(await body(plugin._details, id=shortcut)) == {}

    await plugin.launch(shortcut)
    await plugin.launch("epic:Sugar")
    await plugin.launch("hades ii")
    await plugin.launch(minecraft)
    await plugin.launch("heroic:legendary.Quail")
    await plugin.launch("lutris:3")
    epic_url = launchers.epic_manifest(epic_item("Sugar", "x"))["url"]
    assert opened == [launchers.shortcut_url(2**32 - 100), epic_url, epic_url, "minecraft://",
                      "heroic://launch?appName=Quail&runner=legendary", "lutris:rungameid/3"], opened
    await plugin.launch("xbox:" + family)
    assert appx == [family + "!Game"]
    await plugin.launch("gog:1207658924")
    gog_dir = Path(gog["1207658924"]["path"])
    assert programs == [(gog_dir / "Witcher.exe", "", gog_dir)], programs
    await plugin.launch(solitaire)
    assert programs[-1] == (script, "", script.parent)
    await refused(plugin.launch(portal), "isn't on this PC")
    for bad in ("epic:Fortnite", "custom:nope", "620; rm", "xbox:../x"):
        await refused(plugin.launch(bad), "isn't installed")
    (gog_dir / "Witcher.exe").unlink()
    await refused(plugin.launch("gog:1207658924"), "isn't on this PC")
    await refused(plugin.end_game(shortcut), "isn't running")

    steam.start_program = real_start
    if sys.platform != "win32":
        await plugin.launch("Solitaire")
        for _ in range(50):
            if marker.exists():
                break
            time.sleep(0.1)
        assert Path(marker.read_text().strip()).resolve() == script.parent.resolve()
        await plugin.end_game(solitaire)
        await refused(plugin.end_game(solitaire), "isn't running")
        named = subprocess.Popen(["sleep", "30"])
        try:
            time.sleep(0.3)
            assert steam.stop_named("sleep") >= 1
            named.wait(timeout=10)
        finally:
            named.kill()

    assert plugin._deck_url(shortcut).endswith(f"/p/games/cover?id=shortcut%3A{2**32 - 100}")

    ext = steam.Epic(host, HERE)
    assert (ext.name, ext.description, ext.icon) == ("epic.name", "epic.description", "epic")
    assert [p["widget"] for p in ext.presets] == [{"type": "games.library", "w": 8, "h": 4, "launcher": "epic"}], "a launcher has a library of its own"
    assert ext.status() is None
    assert {cls.id for cls in vars(steam).values() if isinstance(cls, type) and issubclass(cls, steam.Plugin) and cls is not steam.Plugin} \
        == {"games", *(s for s in ("steam", *steam.SOURCES[1:]) if steam.HERE[s])}, "one extension for the library and one per launcher of this system"

    host.launchers(str(root))
    await plugin.poll()
    assert [g["source"] for g in host.state["games_library"]] == ["steam", "custom", "custom", "custom"], "a launcher turned off leaves the library"
    assert "Epic Games" in ext.status() and plugin.found == {"steam"}
    host.launchers(str(root), "gog")
    await plugin.poll()
    assert sorted(g["source"] for g in host.state["games_library"]) == ["custom", "custom", "custom", "gog", "steam"]
    host.enabled = lambda p: p is not plugin
    assert ext.status()[0] == "warn", "a launcher says so when the library itself is off"
    host.enabled = lambda p: True

    more = home / "D"
    write(more / "SteamLibrary" / "steamapps" / "appmanifest_400.acf", '"AppState" { "appid" "400" "name" "Portal" "StateFlags" "4" }')
    task = [{"category": "game", "type": "FileTask", "isPrimary": True, "path": "keep.exe"}]
    write(more / "GOG" / "Keep" / "goggame-1450000000.info", json.dumps({"gameId": "1450000000", "rootGameId": "1450000000", "name": "The Quiet Keep", "playTasks": task}))
    write(more / "GOG" / "Keep" / "goggame-1450000001.info", json.dumps({"gameId": "1450000001", "rootGameId": "1450000000", "name": "Keep DLC", "playTasks": task}))
    write(more / "Epic" / "Owl Patrol" / ".egstore" / "0A1B.mancpn", json.dumps({"AppName": "Owl", "CatalogNamespace": "ns9", "CatalogItemId": "item9"}))
    write(more / "Xbox" / "Halo2" / "Content" / "appxmanifest.xml", APPX.format(name="Halo Two").replace("624F8B84B80", "HaloTwo"))
    write(more / "GOG" / "Trap" / "goggame-1450000002.info", "[" * 100000)
    assert launchers.folder_list([str(more), str(more), "relative", "", None, 3]) == [more]
    host.launchers(str(root), "gog", "epic", "xbox")
    host.plugins["steam"].config["libraries"] = [str(more / "SteamLibrary" / "steamapps"), "relative/path"]
    host.plugins["gog"].config = {"folders": [str(more / "GOG")]}
    host.plugins["epic"].config = {"folders": [str(more / "Epic")]}
    host.plugins["xbox"].config = {"folders": [str(more / "Xbox" / "Halo2"), str(xbox)]}
    await plugin.poll()
    found = {g["id"]: g for g in host.state["games_library"]}
    assert {"400", "gog:1450000000", "epic:Owl", "xbox:Microsoft.HaloTwo_8wekyb3d8bbwe"} <= set(found), sorted(found)
    assert "gog:1450000001" not in found, "an add-on folder is no game, and a file nested too deep to read doesn't stop the scan"
    assert found["epic:Owl"]["name"] == "Owl Patrol" and found["gog:1450000000"]["name"] == "The Quiet Keep" and found["400"]["name"] == "Portal"
    assert [g["id"] for g in host.state["games_library"]].count("xbox:" + family) == 1, "a folder found twice gives one game"
    assert plugin.how["epic:Owl"]["url"].startswith("com.epicgames.launcher://apps/ns9%3Aitem9%3AOwl")

    host.launchers(str(home / "no steam"), *steam.SOURCES)
    await plugin.poll()
    assert host.state["games"]["games"] == 10 and plugin.status() is None
    await refused(plugin.launch("620"), "isn't installed")
    host.launchers(str(home / "no steam"))
    await plugin.poll()
    await refused(plugin.launch("620"), "isn't installed")
    sent[0]["programs"][0]["cover"] = ""
    await plugin._save_libraries(Req(role="admin", body={"libraries": []}))
    assert not list(plugin._covers.iterdir())
    await plugin.poll()
    await refused(plugin.launch("620"), "isn't installed")
    await plugin.stop()


asyncio.run(main())
print("launchers: ok")

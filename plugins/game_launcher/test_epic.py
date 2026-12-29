import asyncio
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("steam_plugin", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
steam = importlib.util.module_from_spec(spec)
sys.modules["steam_plugin"] = steam
spec.loader.exec_module(steam)
launchers = steam.launchers

MD5 = "0123456789abcdef0123456789abcdef"
URL = "com.epicgames.launcher://apps/{}%3A{}%3A{}?action=launch&silent=true"


def line(**entry):
    return json.dumps(entry)


def log(home):
    games = home / "Games"
    for name in ("Owl", "Kart", "Civ", "Engine", "Gone"):
        (games / name).mkdir(parents=True)
    common = {"platform": "Windows", "tags": [], "sidecar": {"revision": 0}, "launchCommand": "", "writtenAt": "2026-12-01T10:00:00Z"}
    return "\n".join([
        line(version=1, writtenAt="2026-12-01T10:00:00Z", entries=0),
        line(installationId="A", complete=False, dir=str(games / "Owl"), namespace="ns1", itemId="item1", artifactId="Owl", pendingVersion="1.0", **common),
        line(installationId="A", complete=True, dir=str(games / "Owl"), namespace="ns1", itemId="item1", artifactId="Owl", version="1.0", launchExecutable="Owl.exe", **common),
        line(installationId="B", complete=True, dir=str(games / "Kart"), namespace="ns2", itemId="item2", artifactId="Kart", version="2", **common),
        line(installationId="B", complete=False, dir=str(games / "Kart"), namespace="ns2", itemId="item2", artifactId="Kart", version="2", pendingVersion="3", **common),
        line(installationId="C", complete=False, dir=str(games / "New"), namespace="ns3", itemId="item3", artifactId="New", pendingVersion="1", **common),
        line(installationId="D", complete=True, dir=str(games / "Owl" / "dlc"), namespace="ns1", itemId="dlc1", artifactId="OwlDlc", version="1",
             parentInstallationId="A", **common),
        line(installationId="E", complete=True, dir=str(games / "Gone"), namespace="ns5", itemId="item5", artifactId="Gone", version="1", **common),
        line(installationId="E", deleted=True),
        line(installationId="F", complete=True, dir=str(games / "Engine"), namespace="ue", itemId="engine", artifactId="UE_5", version="5", **common),
        line(installationId="G", complete=True, dir=str(games / "Missing"), namespace="ns7", itemId="item7", artifactId="Missing", version="1", **common),
        line(installationId="H", complete=True, dir="C:\\x", namespace="bad id", itemId="item8", artifactId="Bad", version="1", **common),
        '{"installationId": "I", "complete": tr',
    ]), games


CATALOG = {"items": {
    "item1": {"item": {"id": "item1", "title": "Owl Patrol", "description": "Fly the night shift.", "developer": "Moth & Lantern",
                       "creationDate": "2020-11-05T00:00:00Z", "categories": [{"path": "games"}, {"path": "applications"}],
                       "keyImages": [{"type": "DieselGameBox", "url": "https://cdn1.epicgames.com/wide.jpg", "md5": "f" * 32},
                                     {"type": "DieselGameBoxTall", "url": "https://cdn1.epicgames.com/tall.jpg", "md5": MD5},
                                     {"type": "Screenshot", "url": "https://cdn1.epicgames.com/shot.jpg"}]}},
    "engine": {"item": {"id": "engine", "title": "Unreal Engine", "categories": [{"path": "engines"}]}},
    "owned": {"item": {"id": "owned", "title": "Owned and Installed Later"}},
    "broken": "nope",
}}


def parser_tests(home):
    text, games = log(home)
    found = {g["key"]: g for g in launchers.eglv2_installs(text)}
    assert set(found) == {"Owl", "Kart", "Gone", "UE_5", "Missing"} - {"Gone"}, found
    owl = found["Owl"]
    assert owl["state"] == "ready" and owl["catalog"] == "item1" and owl["name"] == "Owl" and owl["dir"] == str(games / "Owl")
    assert owl["url"] == URL.format("ns1", "item1", "Owl")
    assert found["Kart"]["state"] == "updating"
    assert launchers.eglv2_installs("") == [] and launchers.eglv2_installs("[1]\nnot json") == []
    assert launchers.eglv2_installs(line(installationId="W", complete=True, dir="C:\\Epic Games\\Fortnite\\", namespace="fn", itemId="i",
                                         artifactId="Fortnite", version="1"))[0]["name"] == "Fortnite"

    items = launchers.eglv2_catalog(json.dumps(CATALOG))
    assert set(items) == {"item1", "engine", "owned"} and items["item1"]["title"] == "Owl Patrol"
    assert launchers.eglv2_catalog("[]") == {} and launchers.eglv2_catalog("{") == {} and launchers.eglv2_catalog('{"items": []}') == {}
    last = launchers.eglv2_last(json.dumps({"acc1": {"ns1:item1:Owl": "2026-05-05T17:23:51.742+00:00", "fn:x:F": "2026-11-15T15:49:08.697027300+00:00"},
                                            "acc2": {"ns1:item1:Owl": "2026-06-01T00:00:00Z", "bad": "soon"}, "acc3": []}))
    assert last == {"ns1:item1:Owl": 1780272000, "fn:x:F": 1794757748}, last
    assert launchers.eglv2_last("{") == {} and launchers.eglv2_last("[]") == {}
    sizes = launchers.eglv2_sizes(json.dumps({"entries": [{"app_id": {"itemId": "item1"}, "bytes": 7940978266.0}, {"app_id": {"itemId": "z"}, "bytes": "big"}, 3]}))
    assert sizes == {"item1": 7.9} and launchers.eglv2_sizes("{") == {} and launchers.eglv2_sizes('{"entries": {}}') == {}
    assert found["Owl"]["target"] == "ns1:item1:Owl"
    assert launchers.epic_is_game(items["item1"]) and launchers.epic_is_game(None) and launchers.epic_is_game({})
    assert not launchers.epic_is_game(items["engine"])

    images = home / "images"
    images.mkdir()
    assert launchers.eglv2_cover(items["item1"], images) is None
    (images / f"{'f' * 32}.jpg").write_bytes(b"wide")
    assert launchers.eglv2_cover(items["item1"], images) is None, "the wide picture is a fallback for games with no tall one"
    (images / f"{MD5}.jpg").write_bytes(b"tall")
    assert launchers.eglv2_cover(items["item1"], images) == images / f"{MD5}.jpg"
    assert launchers.eglv2_cover({"keyImages": [{"type": "DieselGameBox", "md5": "f" * 32}]}, images) == images / f"{'f' * 32}.jpg"
    assert launchers.eglv2_cover({"keyImages": [{"type": "DieselGameBoxTall", "md5": "../../etc/passwd"}]}, images) is None

    os.environ.pop("XDG_DATA_HOME", None)
    os.environ.pop("XDG_CACHE_HOME", None)
    linux = launchers.eglv2_roots(home / "h", "linux")
    assert linux == [(home / "h/.local/share/com.epicgames.eglv2", home / "h/.cache/com.epicgames.eglv2/images"),
                     (home / "h/.var/app/com.epicgames.eglv2/data/com.epicgames.eglv2", home / "h/.var/app/com.epicgames.eglv2/cache/com.epicgames.eglv2/images")]
    mac = launchers.eglv2_roots(home / "h", "darwin")
    assert mac == [(home / "h/Library/Application Support/com.epicgames.eglv2", home / "h/Library/Caches/com.epicgames.eglv2/images")]
    os.environ["LOCALAPPDATA"] = str(home / "local")
    launchers.eglv2_registry = lambda: None
    assert launchers.eglv2_roots(home / "h", "win32") == [(home / "local/com.epicgames.eglv2", home / "local/com.epicgames.eglv2/images")]
    del os.environ["LOCALAPPDATA"]
    assert [p.name for p in launchers.epic_catalog_files(home, "win32")] == ["catcache.bin", "catcache.bin"]
    assert launchers.epic_catalog_files(home, "darwin")[0] == home / "Library/Application Support/Epic/EpicGamesLauncher/Data/Catalog/catcache.bin"
    assert launchers.epic_catalog_files(home, "linux") == []


class Host:
    def __init__(self):
        self.state, self.http, self.settings = {}, None, {"port": 9000}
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


async def get(route, **query):
    class Req(dict):
        pass
    req = Req(role="control")
    req.query, req.remote = query, "192.168.1.20"
    return await route(req)


async def main():
    home = Path(tempfile.mkdtemp())
    parser_tests(home / "parsers")

    data, images = home / "eglv2", home / "eglv2-cache" / "images"
    text, games = log(home / "pc")
    (data / "cache" / "prod").mkdir(parents=True)
    (data / "installations.jsonl").write_text(text)
    (data / "cache" / "prod" / "catalog-cache.json").write_text(json.dumps(CATALOG))
    (data / "last-played.json").write_text(json.dumps({"acc": {"ns1:item1:Owl": "2026-06-01T00:00:00Z"}}))
    (data / "cache" / "disk-size-cache.json").write_text(json.dumps({"entries": [{"app_id": {"itemId": "item1"}, "bytes": 12.5e9}]}))
    images.mkdir(parents=True)
    (images / f"{MD5}.jpg").write_bytes(b"\xff\xd8tall")
    legacy = home / "Manifests"
    legacy.mkdir()
    (home / "Sugar").mkdir()
    for app, name in (("Owl", "Owl Patrol (old)"), ("Sugar", "Sugar Rush"), ("Gone", "Removed since")):
        (legacy / f"{app}.item").write_text(json.dumps({"AppName": app, "DisplayName": name, "CatalogNamespace": "ns", "CatalogItemId": "old" + app,
                                                        "InstallLocation": str(home / app), "AppCategories": ["public", "games"]}))
    launchers.eglv2_roots = lambda: [(data, images)]
    launchers.epic_folders = lambda: [legacy]
    launchers.epic_catalog_files = lambda: []
    for name in ("heroic_folders", "lutris_folders", "xbox_folders"):
        setattr(launchers, name, lambda: [])
    launchers.gog_registry = lambda: {}
    opened = []
    steam.open_url = opened.append

    host = Host()
    plugin = steam.Games(host, HERE)
    plugin.config = {"cdn": False}
    host.launchers(str(home / "no steam"), "epic")
    await plugin.start()
    await plugin.poll()
    library = {g["id"]: g for g in host.state["games_library"]}
    assert set(library) == {"epic:Owl", "epic:Kart", "epic:Sugar"}, library
    assert library["epic:Owl"]["name"] == "Owl Patrol" and library["epic:Kart"]["name"] == "Kart" and library["epic:Kart"]["state"] == "updating"
    assert library["epic:Sugar"]["name"] == "Sugar Rush", "a game only the old launcher knows still shows"
    assert library["epic:Owl"]["last"] == 1780272000 and library["epic:Owl"]["size"] == 12.5 and library["epic:Kart"]["last"] == 0

    page = json.loads((await get(plugin._details, id="epic:Owl", lang="en")).body)
    assert page == {"text": "Fly the night shift.", "released": "2020-11-05", "developer": "Moth & Lantern"}, page
    assert (await get(plugin._cover, id="epic:Owl")).body == b"\xff\xd8tall"

    await plugin.launch("epic:Owl")
    assert opened == [URL.format("ns1", "item1", "Owl")], opened
    assert plugin.how["epic:Owl"]["stop"] == games / "Owl"

    (data / "installations.jsonl").write_text("")
    (data / "installations.jsonl.prev").write_text(text)
    await plugin.poll()
    assert "epic:Owl" in {g["id"] for g in host.state["games_library"]}, "a torn log falls back to the copy the launcher keeps"

    assert set(plugin.library.files[str(data / "cache" / "prod" / "catalog-cache.json")][1]) == {"item1", "engine"}, "a game that is only owned stays out of memory"
    (games / "Later").mkdir()
    later = line(installationId="L", complete=True, dir=str(games / "Later"), namespace="ns9", itemId="owned", artifactId="Later", version="1")
    (data / "installations.jsonl").write_text(f"{text}\n{later}")
    await plugin.poll()
    assert "Owned and Installed Later" in {g["name"] for g in host.state["games_library"]}, "a new install is looked up in a catalog that did not change"

    catalog, parsed = data / "cache" / "prod" / "catalog-cache.json", []
    read = lambda only: plugin.library._read(catalog, 10**9, lambda text: parsed.append(1) or {"a": 1, "b": 2, "c": 3}, only=only)
    plugin.library.files.clear()
    assert read({"a"}) == {"a": 1} and read({"a", "b"}) == {"a": 1, "b": 2} and read({"a"})["a"] == 1 and len(parsed) == 2, "a scan and a page do not undo each other"


asyncio.run(main())
print("epic: ok")

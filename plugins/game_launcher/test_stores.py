import asyncio
import importlib.util
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("steam_plugin", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
steam = importlib.util.module_from_spec(spec)
sys.modules["steam_plugin"] = steam
spec.loader.exec_module(steam)
launchers = steam.launchers
GETUID = getattr(os, "getuid", None)

UNINSTALL = {
    "Battle.net": {"DisplayName": "Battle.net", "InstallLocation": "C:\\Program Files (x86)\\Battle.net",
                   "UninstallString": '"C:\\ProgramData\\Battle.net\\Agent\\Blizzard Uninstaller.exe" --lang=enUS --uid=battle.net --displayname="Battle.net"'},
    "Call of Duty": {"DisplayName": "Call of Duty", "InstallLocation": "D:\\Call of Duty", "Publisher": "Blizzard Entertainment",
                     "UninstallString": '"C:\\ProgramData\\Battle.net\\Agent\\Blizzard Uninstaller.exe" --lang=frFR --uid=auks --displayname="Call of Duty"'},
    "{c508544b-57bd-4c6c-96ed-8f57235285b4}": {"DisplayName": "Battlefield™ 6", "InstallLocation": "E:\\Battlefield 6\\", "DisplayIcon": '"E:\\Battlefield 6\\bf6.exe"',
                                               "UninstallString": '"C:\\Program Files\\Common Files\\EAInstaller\\Battlefield 6\\Cleanup.exe" uninstall_game -autologging'},
    "{0db7eafe-352f-4471-99c3-56b7ced4ce0a}": {"DisplayName": "EA app", "DisplayIcon": "C:\\ProgramData\\Package Cache\\EAappInstaller.exe,0",
                                               "UninstallString": '"C:\\Program Files\\Electronic Arts\\EA Desktop\\EA Desktop\\EAUninstall.exe" /uninstall'},
    "Grand Theft Auto V Enhanced": {"DisplayName": "Grand Theft Auto V Enhanced", "InstallLocation": "D:\\Jeux\\GTA V Enhanced", "Publisher": "Rockstar Games",
                                    "DisplayIcon": '"D:\\Jeux\\GTA V Enhanced\\GTA5_Enhanced.exe"',
                                    "UninstallString": '"D:\\Jeux\\GTA V Enhanced\\uninstall.exe" -enableFullMode -uninstall=gta5_gen9'},
    "Rockstar Games Launcher": {"DisplayName": "Rockstar Games Launcher", "InstallLocation": "C:\\Program Files\\Rockstar Games\\Launcher", "Publisher": "Rockstar Games",
                                "UninstallString": '"C:\\Program Files\\Rockstar Games\\Launcher\\uninstall.exe" -enableFullMode -uninstall=launcher'},
    "FiveM": {"DisplayName": "FiveM", "InstallLocation": "C:\\FiveM", "Publisher": "Rockstar Games", "UninstallString": '"C:\\FiveM\\modify.exe" --uninstall'},
    "Uplay Install 11903": {"DisplayName": "Ghost Recon® Breakpoint", "InstallLocation": "E:/Ghost Recon Breakpoint/"},
}
UBISOFT = {"11903": {"InstallDir": "E:/Ghost Recon Breakpoint/", "Language": "fr-FR"}, "274": {"InstallDir": "C:/Ubisoft/games/Watch_Dogs/"},
           "Broken": {"InstallDir": "C:/x"}}


def riot_entry(client):
    return {f"Riot Game {product}.{line}": {"UninstallString": f'"{client}" --uninstall-product={product} --uninstall-patchline={line}'}
            for product, line in (("league_of_legends", "live"), ("league_of_legends", "pbe"), ("valorant", "live"))}


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, "utf-8")
    return path


def riot(top, games):
    client = games / "Riot Client" / "RiotClientServices.exe"
    write(client, "MZ")
    write(top / "RiotClientInstalls.json", json.dumps({"associated_client": {f"{(games / 'League of Legends').as_posix()}/": client.as_posix()},
                                                       "rc_default": client.as_posix(), "rc_live": client.as_posix()}))
    for name, folder in (("league_of_legends.live", "League of Legends"), ("valorant.live", "VALORANT/live"), ("league_of_legends.pbe", "PBE")):
        (games / folder).mkdir(parents=True, exist_ok=True)
        write(top / "Metadata" / name / f"{name}.product_settings.yaml",
              f"auto_patching_enabled_by_player: false\nproduct_install_full_path: \"{(games / folder).as_posix()}\"\nproduct_install_root: \"{games.as_posix()}\"\nsettings:\n  create_shortcut: true\n")
    write(top / "Metadata" / "riot_client.live" / "riot_client.live.product_settings.yaml", f"product_install_full_path: {client.parent.as_posix()}\n")
    return client


def amazon(folder):
    folder.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(folder / "GameInstallInfo.sqlite")
    con.executescript("CREATE TABLE DbSet (Id TEXT, InstallDirectory TEXT, Installed INTEGER, ProductTitle TEXT);"
                      "INSERT INTO DbSet VALUES ('amzn1.adg.product.4c3e2b1a', 'C:\\Amazon Games\\Library\\Quake', 1, 'Quake™');"
                      "INSERT INTO DbSet VALUES ('amzn1.adg.product.9f8e7d6c', 'C:\\Amazon Games\\Library\\Gone', 0, 'Gone');")
    con.commit()
    con.close()


def itch(folder, games):
    (folder / "db").mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(folder / "db" / "butler.db")
    con.executescript("CREATE TABLE games (id INTEGER, title TEXT, classification TEXT);"
                      "CREATE TABLE caves (id TEXT, game_id INTEGER, verdict TEXT, last_touched_at DATETIME, seconds_run INTEGER, custom_install_folder TEXT,"
                      " install_folder_name TEXT, install_location_id TEXT);"
                      "CREATE TABLE install_locations (id TEXT, path TEXT);")
    verdict = json.dumps({"basePath": str(games / "celeste-classic"), "totalSize": 2500000000, "candidates": [{"path": "Celeste.exe", "flavor": "windows"}]})
    con.executemany("INSERT INTO games VALUES (?, ?, ?)", [(312658, "Celeste Classic", "game"), (998877, "Soundtrack", "soundtrack"), (445566, "No Exe", "game")])
    con.executemany("INSERT INTO caves VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [
        ("6f1c2d3e-aaaa-bbbb-cccc-123456789abc", 312658, verdict, "2023-11-14 22:13:20.123456789+00:00", 5400, None, "celeste-classic", "loc1"),
        ("7f1c2d3e-aaaa-bbbb-cccc-123456789abc", 998877, verdict, None, 0, None, "ost", "loc1"),
        ("8f1c2d3e-aaaa-bbbb-cccc-123456789abc", 445566, json.dumps({"basePath": str(games / "noexe"), "candidates": []}), None, 0, None, "noexe", "loc1")])
    con.execute("INSERT INTO install_locations VALUES ('loc1', ?)", (str(games),))
    con.commit()
    con.close()


def registry_tests():
    import winreg

    top = f"Software\\DashHubPerfTest\\{os.getpid()}"
    try:
        for name in ("a", "b"):
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, f"{top}\\{name}") as key:
                winreg.SetValueEx(key, "Name", 0, winreg.REG_SZ, name)
        assert launchers.registry_tree("HKEY_CURRENT_USER", top) == {"a": {"Name": "a"}, "b": {"Name": "b"}}
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, f"{top}\\a", 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "Name", 0, winreg.REG_SZ, "new")
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, f"{top}\\b")
        assert launchers.registry_tree("HKEY_CURRENT_USER", top) == {"a": {"Name": "new"}}, "a changed key is read again and a removed one is gone"
        assert launchers.registry_tree("HKEY_CURRENT_USER", top, "Other") == {"a": {}}, "a key without the named values is still listed"
        with mock.patch.object(launchers, "timedelta", lambda **_: timedelta(days=-1)):
            launchers.registry_tree("HKEY_CURRENT_USER", top)
        with mock.patch.object(winreg, "EnumValue", side_effect=AssertionError("a key nobody wrote to was opened again")):
            assert launchers.registry_tree("HKEY_CURRENT_USER", top) == {"a": {"Name": "new"}}
    finally:
        for name in (f"{top}\\a", f"{top}\\b", top, "Software\\DashHubPerfTest"):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, name)
            except OSError:
                pass


def parser_tests(home):
    assert launchers.battlenet_played(json.dumps({"Games": {"auks": {"LastPlayed": "1797808776"}, "odin": {"LastActioned": "1"}, "x": "y"}})) == {"auks": 1797808776}
    assert launchers.battlenet_played("{") == {} and launchers.battlenet_played("[]") == {}
    assert launchers.battlenet_games(UNINSTALL, {"auks": 1797808776}) == [
        {"key": "auks", "name": "Call of Duty", "dir": "D:\\Call of Duty", "last": 1797808776, "url": "battlenet://game/auks"}], "Battle.net itself is no game"
    assert launchers.ea_games(UNINSTALL) == [{"key": "c508544b-57bd-4c6c-96ed-8f57235285b4", "name": "Battlefield 6", "dir": "E:\\Battlefield 6\\",
                                              "program": "E:\\Battlefield 6\\bf6.exe"}], "the EA app itself is no game"
    assert launchers.rockstar_games(UNINSTALL) == [{"key": "gta5_gen9", "name": "Grand Theft Auto V Enhanced", "dir": "D:\\Jeux\\GTA V Enhanced",
                                                    "program": str(Path("C:\\Program Files\\Rockstar Games\\Launcher") / "LauncherPatcher.exe"),
                                                    "args": '-launchTitleInFolder "D:\\Jeux\\GTA V Enhanced"'}]
    alone = {k: v for k, v in UNINSTALL.items() if k != "Rockstar Games Launcher"}
    assert launchers.rockstar_games(alone)[0]["program"] == "D:\\Jeux\\GTA V Enhanced\\GTA5_Enhanced.exe", "without the launcher, the game's own program"
    assert launchers.ubisoft_games(UBISOFT, UNINSTALL) == [
        {"key": "11903", "name": "Ghost Recon Breakpoint", "dir": "E:/Ghost Recon Breakpoint/", "url": "uplay://launch/11903/0"},
        {"key": "274", "name": "Watch_Dogs", "dir": "C:/Ubisoft/games/Watch_Dogs/", "url": "uplay://launch/274/0"}]
    assert launchers.icon_program('"C:\\A b\\c.exe",-3') == "C:\\A b\\c.exe" and launchers.icon_program("C:\\a.exe") == "C:\\a.exe"
    assert launchers.registry_tree("HKEY_LOCAL_MACHINE", "SOFTWARE\\DashHub\\Nothing\\0123456789") == {}
    if sys.platform == "win32":
        registry_tests()

    top, games = home / "Riot Games", home / "games"
    client = riot(top, games)
    found = launchers.riot_games(top, riot_entry(client))
    assert [(g["key"], g["name"]) for g in found] == [("league_of_legends.live", "League of Legends"), ("league_of_legends.pbe", "League of Legends (PBE)"),
                                                     ("valorant.live", "VALORANT")], found
    assert {Path(g["program"]).resolve() for g in found} == {client.resolve()} and Path(found[2]["dir"]).resolve() == (games / "VALORANT" / "live").resolve()
    assert found[2]["args"] == "--launch-product=valorant --launch-patchline=live" and found[1]["args"].endswith("--launch-patchline=pbe")
    assert launchers.riot_games(home / "nowhere", {}) == []
    platform, stat = sys.platform, launchers.Path.stat
    try:
        launchers.sys.platform = "win32"
        assert len(launchers.riot_games(top, riot_entry(client))) == 3
        listed = {k: v for k, v in riot_entry(client).items() if k != "Riot Game valorant.live"}
        assert [g["key"] for g in launchers.riot_games(top, listed)] == ["league_of_legends.live", "league_of_legends.pbe"], "a game Windows doesn't list is not installed"
        assert launchers.riot_games(top, {}) == launchers.riot_games(top, riot_entry("C:\\other\\RiotClientServices.exe")) == [], "a client Windows doesn't know would start"
        launchers.sys.platform = "darwin"
        launchers.os.getuid = lambda: 501
        for owner, games_found in ((0, 3), (501, 3), (502, 0)):
            launchers.Path.stat = lambda self, _owner=owner, **k: SimpleNamespace(st_uid=_owner, st_size=stat(self, **k).st_size, st_mode=stat(self, **k).st_mode)
            assert len(launchers.riot_games(top, {})) == games_found, "a file another account planted names the program to start"
    finally:
        launchers.sys.platform, launchers.Path.stat = platform, stat
        if GETUID:
            os.getuid = GETUID
        else:
            del os.getuid
    assert launchers.riot_folders("linux") == [] and launchers.riot_folders("darwin") == [Path("/Users/Shared/Riot Games")]

    amazon(home / "100% #1")
    assert len(launchers.amazon_games(home / "100% #1" / "GameInstallInfo.sqlite")) == 1, "a # or % in the path hid the games"
    amazon(home / "amazon")
    assert launchers.amazon_games(home / "amazon" / "GameInstallInfo.sqlite") == [
        {"key": "amzn1.adg.product.4c3e2b1a", "name": "Quake", "dir": "C:\\Amazon Games\\Library\\Quake", "url": "amazon-games://play/amzn1.adg.product.4c3e2b1a"}]
    assert launchers.amazon_games(home / "none.sqlite") == [] and launchers.amazon_folders(home, "linux") == []

    itch(home / "itch", games)
    found = launchers.itch_games(home / "itch" / "db" / "butler.db")
    assert [(g["key"], g["name"], g["minutes"], g["size"], g["last"]) for g in found] == [("312658", "Celeste Classic", 90, 2.5, 1700000000)], found
    assert Path(found[0]["program"]).resolve() == (games / "celeste-classic" / "Celeste.exe").resolve()
    assert [p.name for p in launchers.itch_folders(home, "linux")] == ["itch", "itch"] and launchers.itch_folders(home, "darwin")[0].parent.name == "Application Support"


async def main():
    home = Path(tempfile.mkdtemp()).resolve()
    parser_tests(home / "parsers")
    games = home / "games"
    client = riot(home / "Riot Games", games)
    amazon(home / "amazon")
    itch(home / "itch", games)
    config = write(home / "Battle.net.config", json.dumps({"Games": {"auks": {"LastPlayed": "1797808776"}}}))
    launchers.uninstall_entries = lambda: {**UNINSTALL, **riot_entry(client)}
    launchers.registry_tree = lambda hive, path: UBISOFT if path.endswith("Ubisoft\\Launcher\\Installs") else {}
    launchers.riot_folders = lambda: [home / "Riot Games"]
    launchers.amazon_folders = lambda: []
    launchers.itch_folders = list
    launchers.battlenet_config = lambda: config

    # the folders of the fixtures that name a Windows drive exist, those in the temp folder are really looked for
    isdir, gone = os.path.isdir, set()
    os.path.isdir = lambda p: isdir(p) if home in Path(p).parents else Path(p) not in gone
    (games / "celeste-classic").mkdir()
    sources = ["riot", "battlenet", "ea", "ubisoft", "amazon", "itch", "rockstar"]
    found, how = steam.Library().others(None, sources, [], home / "covers", {"amazon": [home / "amazon"], "itch": [home / "itch"]})
    by = {g["id"]: g for g in found}
    assert set(by) == {"riot:league_of_legends.live", "riot:league_of_legends.pbe", "riot:valorant.live", "battlenet:auks", "ea:c508544b-57bd-4c6c-96ed-8f57235285b4",
                       "ubisoft:11903", "ubisoft:274", "amazon:amzn1.adg.product.4c3e2b1a", "itch:312658", "rockstar:gta5_gen9"}, sorted(by)
    assert {g["source"] for g in found} == set(sources)
    assert by["battlenet:auks"]["last"] == 1797808776 and by["itch:312658"]["minutes"] == 90 and by["itch:312658"]["size"] == 2.5
    assert how["battlenet:auks"]["url"] == "battlenet://game/auks" and how["ubisoft:11903"]["url"] == "uplay://launch/11903/0"
    assert how["amazon:amzn1.adg.product.4c3e2b1a"]["url"] == "amazon-games://play/amzn1.adg.product.4c3e2b1a"
    assert how["riot:valorant.live"]["program"].resolve() == client.resolve() and how["riot:valorant.live"]["stop"].resolve() == (games / "VALORANT" / "live").resolve()
    assert how["rockstar:gta5_gen9"]["args"].startswith("-launchTitleInFolder ")
    assert steam.Library().others(None, [], [], home / "covers")[0] == [], "a launcher turned off finds nothing"
    shutil.rmtree(games / "PBE")
    gone |= {Path("D:\\Call of Duty"), Path("E:/Ghost Recon Breakpoint/")}
    left = {g["id"] for g in steam.Library().others(None, sources, [], home / "covers", {"amazon": [home / "amazon"], "itch": [home / "itch"]})[0]}
    assert set(by) - left == {"riot:league_of_legends.pbe", "battlenet:auks", "ubisoft:11903"}, "a game whose folder was deleted is not installed"
    os.path.isdir = isdir
    assert all(s in steam.RANK and s in launchers.LIBRARY_SOURCES for s in sources)

    started = []
    steam.start_program = lambda *a: started.append(a)
    await steam.Games._launch_other(SimpleNamespace(t=str), how["riot:valorant.live"])
    assert started == [(how["riot:valorant.live"]["program"], "--launch-product=valorant --launch-patchline=live", client.parent)], started
    try:
        await steam.Games._launch_other(SimpleNamespace(t=str), {**how["riot:valorant.live"], "program": home / "gone" / "RiotClientServices.exe"})
        raise AssertionError("a program that is gone must not start")
    except RuntimeError as e:
        assert str(e) == "games.program_missing"


asyncio.run(main())
print("stores: ok")

import copy
import json
import os
import sys
import tempfile
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from dashhub.core import paths  # noqa: E402
from dashhub.core.paths import read_json, write_json  # noqa: E402
from dashhub.dashboard import deck, profiles  # noqa: E402
from dashhub.extensions.host import GAME_LAUNCHERS, RETIRED, Host, split_games  # noqa: E402
from dashhub.hosting import permissions  # noqa: E402
from dashhub.hosting.offer_checks import clean_extensions  # noqa: E402

PLAIN = ["D:\\steam_games\\Foo\\foo.exe", "E:/steam_library/x.lnk", "{vars.steam_running}", "https://steam.games"]
OLD = {
    "theme": {"accent": "#6b1a22"},
    "pages": [{"id": "p1", "name": "Games", "icon": "gamepad", "cols": 8, "rows": 5, "requires": "steam", "widgets": [
        {"id": "a", "type": "steam.library", "x": 0, "y": 0, "w": 8, "h": 4, "requires": "steam", "games": [{"value": "620"}]},
        {"id": "b", "type": "steam.programs", "x": 8, "y": 0, "w": 4, "h": 4, "libraries": ["0123abcd"]},
        {"id": "c", "type": "steam.friends", "x": 12, "y": 0, "w": 4, "h": 4, "requires": "steam"},
        {"id": "d", "type": "button", "x": 0, "y": 4, "w": 2, "h": 2, "requires": "steam", "label": "{steam.running} {steam.friends_online}",
         "rules": [{"path": "steam.playing", "op": "true"}], "actions": [{"do": "steam.launch", "game": "620"}], "holdActions": [{"do": "steam.stop", "game": "620"}]},
        {"id": "e", "type": "value", "x": 2, "y": 4, "w": 2, "h": 2, "text": "{steam.last_game} {steam.games} {steam_library.0.name} {steam.running_id}"},
        {"id": "f", "type": "value", "x": 4, "y": 4, "w": 2, "h": 2, "text": "steamy steam.exe {steam.friends_in_game} {steam.found} {steam_friends.0.name}"},
        {"id": "g", "type": "button", "x": 6, "y": 4, "w": 2, "h": 2, "label": PLAIN[2], "actions": [
            {"do": "apps.open", "path": PLAIN[0]}, {"do": "apps.open", "path": PLAIN[1]}, {"do": "web.open", "url": PLAIN[3]}]},
        {"id": "h", "type": "stat", "x": 8, "y": 4, "w": 2, "h": 2, "path": "steam.last_game.name", "compare": "steam.games", "trend": "steam_library"},
        {"id": "i", "type": "html", "x": 10, "y": 4, "w": 2, "h": 2, "paths": ["steam.running", "steam.runningx", "steam.friends_online"]},
    ]}, {"id": "sd", "name": "Keys", "icon": "grid", "target": "streamdeck", "cols": 5, "rows": 3, "widgets": [
        {"id": "k", "type": "steam.library", "x": 0, "y": 0, "w": 6, "h": 4}]}],
    "sequences": [{"id": "s1", "name": "Play", "actions": [{"do": "steam.launch", "game": ""}]}],
    "automations": [{"id": "a1", "name": "Game mode", "trigger": {"kind": "state", "conds": [{"path": "steam.playing", "op": "==", "value": True}]},
                     "actions": [{"do": "flow.if", "conds": [{"path": "steam.friends_in_game", "op": ">=", "value": 2}], "then": [{"do": "steam.stop"}]}]}],
    "profiles": [{"id": "g1", "name": "Gaming", "pages": ["p1"], "trigger": "state", "when": {"conds": [{"path": "steam.playing", "op": "true"}]},
                  "only": {"conds": [{"path": "steam.running_id", "op": "==", "value": "620"}, {"path": "steam.connected", "op": "true"}]}}],
    "apis": [{"name": "shop", "url": "https://steam.games/{steam.running_id}", "path": "steam.games", "every": 60}],
}


def test_deck():
    moved = deck.clean(copy.deepcopy(OLD))
    page, keys = moved["pages"]
    library, programs, friends, button, value, other, plain, stat, code = page["widgets"]
    assert (library["type"], library["requires"], library["games"]) == ("games.library", "games", [{"value": "620"}])
    assert programs["type"] == "games.programs" and programs["libraries"] == ["0123abcd"]
    assert (friends["type"], friends["requires"]) == ("steam.friends", "steam"), "friends stay with Steam"
    assert button["actions"] == [{"do": "games.launch", "game": "620"}] and button["holdActions"] == [{"do": "games.stop", "game": "620"}]
    assert button["rules"][0]["path"] == "games.playing" and button["label"] == "{games.running} {steam.friends_online}"
    assert [plain["actions"][0]["path"], plain["actions"][1]["path"], plain["label"], plain["actions"][2]["url"]] == PLAIN, "text that only looks like it is left alone"
    assert (stat["path"], stat["compare"], stat["trend"]) == ("games.last_game.name", "games.games", "games_library")
    assert code["paths"] == ["games.running", "steam.runningx", "steam.friends_online"], "whole ids only"
    profile = moved["profiles"][0]
    assert profile["when"]["conds"][0]["path"] == "games.playing", "a profile shown while a game runs still is"
    assert [c["path"] for c in profile["only"]["conds"]] == ["games.running_id", "steam.connected"]
    api = moved["apis"][0]
    assert (api["url"], api["path"]) == ("https://steam.games/{games.running_id}", "steam.games"), "an API's path is a path in its answer"
    assert button["requires"] == "steam", "a tile that still reads Steam keeps needing it"
    assert value["text"] == "{games.last_game} {games.games} {games_library.0.name} {games.running_id}"
    assert other["text"] == "steamy steam.exe {steam.friends_in_game} {steam.found} {steam_friends.0.name}", "what Steam still owns is left alone"
    assert page["requires"] == "steam", "a page with Steam friends still needs Steam"
    assert keys["widgets"][0]["type"] == "games.library", "Stream Deck pages are pages of the same deck"
    assert moved["sequences"][0]["actions"] == [{"do": "games.launch", "game": ""}]
    auto = moved["automations"][0]
    assert auto["trigger"]["conds"][0]["path"] == "games.playing"
    assert auto["actions"][0]["conds"][0]["path"] == "steam.friends_in_game" and auto["actions"][0]["then"] == [{"do": "games.stop"}]
    assert deck.clean(copy.deepcopy(moved)) == moved, "a migrated deck stays as it is"
    untouched = {"pages": [{"widgets": [{"type": "steam.friends", "requires": "steam"}]}], "sequences": []}
    before = copy.deepcopy(untouched)
    deck.migrate_games(untouched)
    assert untouched == before
    parts = {"pages": [{"requires": "steam", "widgets": [{"type": "steam.library"}]}], "sequences": [], "automations": [], "apis": []}
    deck.migrate_games(parts)
    assert parts["pages"] == [{"requires": "games", "widgets": [{"type": "games.library"}]}], "an imported profile moves the same way"
    shared = {"format": profiles.FORMAT, "version": profiles.VERSION, "pages": [{"widgets": [{"type": "steam.library"}]}],
              "profile": {"name": "Gaming", "trigger": "state", "when": {"conds": [{"path": "steam.playing", "op": "true"}]}}}
    profile, pages = profiles._read(shared)[:2]
    assert profile["when"]["conds"][0]["path"] == "games.playing" and pages[0]["widgets"][0]["type"] == "games.library"
    assert shared["profile"]["when"]["conds"][0]["path"] == "steam.playing", "the file read is not changed"


def test_settings():
    folder = Path(tempfile.mkdtemp())
    write_json(folder / "steam.json", {"key": "k", "folder": "D:/Steam", "cdn": False, "sources": ["shortcut", "epic", "heroic"]})
    disabled = {"weather"}
    assert split_games(disabled, folder)
    assert disabled == {"weather", "gog", "xbox", "lutris"}, "a launcher left unticked stays out"
    assert read_json(folder / "games.json", None) == {"cdn": False}, "the covers setting follows the library"
    assert "shortcuts" not in read_json(folder / "steam.json", {})
    disabled.clear()
    assert not split_games(disabled, folder) and not disabled, "once only: what the user turns back on stays on"

    folder, disabled = Path(tempfile.mkdtemp()), {"steam"}
    write_json(folder / "games.json", {"token": "x"})
    assert split_games(disabled, folder) and "games" in disabled, "what a marketplace extension called games left is not the mark"
    assert read_json(folder / "games.json", None) == {}, "and is not the library's settings"

    folder = Path(tempfile.mkdtemp())
    write_json(folder / "steam.json", {"sources": []})
    disabled = set()
    assert split_games(disabled, folder) and disabled == set(GAME_LAUNCHERS)
    assert read_json(folder / "steam.json", {})["shortcuts"] is False, "the games added to Steam are a Steam setting now"

    folder, disabled = Path(tempfile.mkdtemp()), {"steam"}
    assert split_games(disabled, folder) and disabled == {"steam", "games", *GAME_LAUNCHERS}, "Steam off meant no library at all"
    folder, disabled = Path(tempfile.mkdtemp()), set()
    assert not split_games(disabled, folder) and not disabled and read_json(folder / "games.json", None) == {}, "a new install has everything on"


def test_extensions():
    windows = {"battlenet", "ea", "ubisoft", "amazon", "rockstar"}
    ids = {"games", "steam", *GAME_LAUNCHERS, "riot", "itch", *windows}
    assert set(paths.FOLDERS) == ids and {paths.bundled(i).name for i in ids} == {"game_launcher"}
    assert "games" in permissions.MACHINE_PLUGINS and "steam" in permissions.MACHINE_PLUGINS
    for name in ("games", "weather_extra"):
        (paths.USER_PLUGINS / name).mkdir(parents=True)
        (paths.USER_PLUGINS / name / "plugin.py").write_text(f"open({str(paths.DATA / 'ran')!r}, 'w').close() if {name == 'games'} else None\n", "utf-8")
    host = Host({"disabled": ["heroic"], "opted": [], "port": 0})
    host.discover()
    assert ids - {"gog", "xbox", "lutris", "riot", *windows} <= set(host.plugins), "the launchers every system can have"
    assert "steam" in RETIRED, "an update can leave the old plugins/steam behind"
    assert host.plugins["games"].folder.name == "game_launcher" and "games" not in host.extension_errors and not (paths.DATA / "ran").exists(), \
        "an extension installed under an id DashHub now ships is not run"
    assert "weather_extra" in host.extension_errors, "any other broken extension still shows"
    assert ("xbox" in host.plugins) == (sys.platform == "win32")
    assert ("gog" in host.plugins) == (sys.platform in ("win32", "darwin"))
    assert ("lutris" in host.plugins) == (sys.platform not in ("win32", "darwin"))
    assert all((w in host.plugins) == (sys.platform == "win32") for w in windows) and ("riot" in host.plugins) == (sys.platform in ("win32", "darwin"))
    steam = host.plugins["steam"]
    assert [f["key"] for f in steam.settings] == ["key", "account", "notify", "shortcuts", "folder", "libraries"] and steam.retired == ("sources", "cdn")
    assert [(f["key"], f["kind"]) for f in host.plugins["epic"].settings] == [("folders", "folders")], "each launcher takes extra folders"
    assert [w["type"] for w in host.plugins["games"].widgets] == ["games.library", "games.programs", "games.continue", "games.free", "games.random", "games.steam_store", "games.discover", "games.stats"]
    assert host.widget_meta("games.stats")["may"] == [] and host.widget_meta("games.free")["may"] == ["games.free_game"], "a widget that only shows starts nothing"
    assert set(host.plugins["games"].declared("action")) == {"launch", "stop", "store", "folder", "random", "free_game", "discover_open"} and not steam.declared("action")
    plugins = {p["id"]: p for p in host.manifest(True)["plugins"]}
    assert [plugins[i]["category"] for i in ("games", "gameservers", "gamestate", "steam", "epic")] == ["games", "games", "games", "steam", "epic"]
    assert plugins["games"]["name"] == "Game" and plugins["epic"]["name"] == "Epic Games" and plugins["epic"]["description"]
    labels = [p["label"] for p in plugins["games"]["presets"] if p["kind"] == "button"]
    assert {"Play", "Stop game", "Store page", "Game folder"} <= set(labels) and len(labels) == len(set(labels)), labels
    assert "Random game" not in labels, "the random widget owns that name, a button with it would show as Random game · Games"
    assert plugins["epic"]["icon"] == "epic" and plugins["steam"]["icon"] == "steam" and plugins["games"]["icon"] == "gamepad"
    assert plugins["epic"]["presets"] == [{"label": "Epic Games library", "icon": "epic", "kind": "widget", "keywords": [],
                                           "widget": {"type": "games.library", "w": 8, "h": 4, "launcher": "epic"}}]
    assert plugins["steam"]["presets"][0]["widget"]["launcher"] == "steam" and not plugins["heroic"]["enabled"]
    launcher = next(f for f in plugins["games"]["widgets"][0]["fields"] if f["key"] == "launcher")
    assert [c[0] for c in launcher["choices"]][:3] == ["", "steam", "shortcut"] and ("xbox" in [c[0] for c in launcher["choices"]]) == (sys.platform == "win32")
    shared = [p["id"] for p in plugins.values() if p["script"] and "/widget.js" in p["script"] and p["id"] in ids]
    assert shared == ["games"] and plugins["games"]["strings"] and not plugins["steam"]["strings"], "one folder's code and texts are sent once"
    host.disabled.add("games")
    again = {p["id"]: p for p in host.manifest(False)["plugins"]}
    assert again["games"]["script"] is None and again["steam"]["script"] == "/ext/steam/widget.js", "the next one shown carries them"

    def offer(pid, kind):
        return {"id": pid, "name": pid, "widgets": [], "presets": [{"label": "Library", "kind": "widget", "widget": {"type": kind, "launcher": pid}}]}
    kept = {e["id"]: e["presets"] for e in clean_extensions([offer("epic", "games.library"), offer("weather", "games.library"), offer("gog", "media.player")])}
    assert len(kept["epic"]) == 1 and kept["weather"] == [] and kept["gog"] == [], "only a launcher may offer the game library as its own"
    assert json.dumps(kept["epic"][0]["widget"]) == json.dumps({"type": "games.library", "launcher": "epic"})
    core = clean_extensions([{"id": kind, "presets": [{"widget": {"type": kind, "folder": "C:/Users"}}]} for kind in ("gallery", "video", "stack")])
    assert [e["presets"] for e in core] == [[], [], []], "an extension named like a core widget does not get that widget through"


def main():
    test_deck()
    test_settings()
    test_extensions()
    print("games split: ok")


if __name__ == "__main__":
    main()

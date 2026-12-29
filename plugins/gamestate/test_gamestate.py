import asyncio
import copy
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("gamestate_plugin", HERE / "plugin.py")
gs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gs)

FIXTURES = {name: json.loads((HERE / "fixtures" / f"{name}.json").read_text("utf-8")) for name in ("cs2", "dota2", "lol")}


class Host:
    def __init__(self):
        self.state, self.data, self.settings, self.notes = {}, Path(os.environ["DASHHUB_DATA"]), {"port": 7777}, []
        self.http = aiohttp.ClientSession()

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass

    def notify(self, app, title, body, sticky, **extra):
        self.notes.append((title, body))


def check_parsers():
    c = gs.cs2(FIXTURES["cs2"])
    assert (c["live"], c["map"], c["phase"], c["round_phase"], c["round"], c["score_ct"], c["score_t"]) == (True, "de_mirage", "live", "live", 7, 4, 3)
    assert (c["health"], c["health_percent"], c["armor"], c["helmet"], c["money"], c["alive"]) == (63, 63, 81, True, 3150, True)
    assert (c["kills"], c["deaths"], c["assists"], c["mvps"], c["kda"], c["round_kills"], c["round_headshots"]) == (9, 5, 2, 2, "9/5/2", 1, 1)
    assert (c["weapon"], c["ammo"], c["ammo_max"], c["ammo_reserve"], c["team"], c["spectating"]) == ("m4a1_silencer", 17, 20, 80, "CT", False)
    watched = copy.deepcopy(FIXTURES["cs2"])
    watched["player"]["steamid"] = "76561198000000002"
    w = gs.cs2(watched)
    assert w["spectating"] is True and w["alive"] is False and "kills" not in w and "money" not in w
    menu = gs.cs2({"provider": FIXTURES["cs2"]["provider"], "player": {"steamid": "76561198000000001", "name": "alex", "activity": "menu"}})
    assert menu["live"] is False and menu["map"] is None and menu["health"] is None and menu["alive"] is None and menu["kda"] is None

    d = gs.dota2(FIXTURES["dota2"])
    assert (d["live"], d["phase"], d["clock"], d["character"], d["level"], d["alive"]) == (True, "game_in_progress", 1194, "Invoker", 18, True)
    assert (d["health"], d["health_max"], d["health_percent"], d["mana"], d["mana_max"]) == (1410, 1880, 75, 960, 1600)
    assert (d["gold"], d["gpm"], d["kda"], d["last_hits"], d["denies"], d["team"]) == (1873, 512, "6/3/11", 142, 9, "radiant")
    over = gs.dota2({"map": {"game_state": "DOTA_GAMERULES_STATE_POST_GAME"}})
    assert over["live"] is False and over["phase"] == "post_game" and over["character"] is None

    lo = gs.lol(FIXTURES["lol"])
    assert (lo["character"], lo["level"], lo["health"], lo["health_max"], lo["health_percent"]) == ("Ahri", 11, 1044, 1688, 62)
    assert (lo["gold"], lo["kda"], lo["last_hits"], lo["alive"], lo["mode"], lo["team"], lo["armor"]) == (1236, "5/2/7", 154, True, "CLASSIC", "ORDER", 64.2)
    legacy = copy.deepcopy(FIXTURES["lol"])
    for p in [legacy["activePlayer"], *legacy["allPlayers"]]:
        p.pop("riotId")
        p["summonerName"] = p["summonerName"].split("#")[0]
    assert gs.lol(legacy)["kda"] == "5/2/7"
    try:
        gs.lol({"errorCode": "RESOURCE_NOT_FOUND"})
        raise AssertionError("a spectator answer has no active player")
    except KeyError:
        pass


def check_config_text():
    text = gs.config_text("cs2", 7777, "secret-token")
    assert text.startswith('"DashHub"\n{\n\t"uri" "http://127.0.0.1:7777/p/gamestate/gsi"\n')
    assert '\t\t"token" "secret-token"\n' in text and '\t\t"player_state" "1"\n' in text and text.count("{") == text.count("}") == 3
    assert '\t\t"hero" "1"\n' in gs.config_text("dota2", 7777, "t")


def check_steam_paths(base):
    win = base / "Program Files (x86)" / "Steam"
    assert gs.steam_roots(base, "darwin") == [base / "Library" / "Application Support" / "Steam"]
    assert base / ".local" / "share" / "Steam" in gs.steam_roots(base, "linux")
    root, second = base / "Steam", base / "Games" / "SteamLibrary"
    (root / "steamapps").mkdir(parents=True)
    (root / "steamapps" / "libraryfolders.vdf").write_text(
        '"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"%s"\n\t\t"apps" { "570" "1" }\n\t}\n\t"1"\n\t{\n\t\t"path"\t\t"%s"\n\t}\n}\n'
        % (str(root).replace("\\", "\\\\"), str(second).replace("\\", "\\\\")), "utf-8")
    cs = second / "steamapps" / "common" / "Counter-Strike Global Offensive" / "game" / "csgo" / "cfg"
    dota = root / "steamapps" / "common" / "dota 2 beta" / "game" / "dota" / "cfg"
    cs.mkdir(parents=True)
    dota.mkdir(parents=True)
    assert gs.libraries([root]) == [root, root, second]
    assert gs.cfg_folder("cs2", [win, root]) == cs
    assert gs.cfg_folder("dota2", [root]) == dota / "gamestate_integration"
    assert gs.cfg_folder("cs2", [win]) is None
    return root, cs, dota


async def main():
    check_parsers()
    check_config_text()
    base = Path(tempfile.mkdtemp())
    root, cs, dota = check_steam_paths(base)
    gs.steam_roots = lambda: [root]

    lol_answer = {"status": 404}

    async def fake_lol(_):
        if lol_answer["status"] == 200:
            return web.json_response(FIXTURES["lol"])
        return web.json_response({"errorCode": "RESOURCE_NOT_FOUND"}, status=lol_answer["status"])

    lol_app = web.Application()
    lol_app.router.add_get("/liveclientdata/allgamedata", fake_lol)
    lol_server = TestServer(lol_app)
    await lol_server.start_server()
    gs.LOL_URL = str(lol_server.make_url("/liveclientdata/allgamedata"))

    host = Host()
    plugin = gs.GameState(host, HERE)
    plugin.config = {"lol": True, "token": ""}
    await plugin.start()
    token = plugin.config["token"]
    assert len(token) >= 16 and json.loads((Path(os.environ["DASHHUB_DATA"]) / "plugins" / "gamestate.json").read_text())["token"] == token
    assert host.state["gamestate"] == {"game": None, "live": False}

    role = {"value": "admin"}

    @web.middleware
    async def roles(req, handler):
        req["role"] = role["value"]
        return await handler(req)

    app = web.Application(middlewares=[roles])
    for method, name, handler in plugin.routes():
        app.router.add_route(method, f"/p/gamestate/{name}", handler)
    client = TestClient(TestServer(app))
    await client.start_server()

    def payload(name, auth=token):
        return json.dumps({**FIXTURES[name], "auth": {"token": auth}})

    assert (await client.post("/p/gamestate/gsi", data=payload("cs2", "wrong"))).status == 403
    assert (await client.post("/p/gamestate/gsi", data=json.dumps({"provider": {"appid": 730}}))).status == 403
    assert (await client.post("/p/gamestate/gsi", data="not json")).status == 400
    assert (await client.post("/p/gamestate/gsi", data=json.dumps({"provider": {"appid": 440}, "auth": {"token": token}}))).status == 400
    assert (await client.post("/p/gamestate/gsi", data=b"x" * (gs.MAX_BODY + 1))).status == 413
    assert host.state["gamestate"]["game"] is None

    assert (await client.post("/p/gamestate/gsi", data=payload("cs2"), headers={"Content-Type": "application/json"})).status == 200
    s = host.state["gamestate"]
    assert s["game"] == "cs2" and s["title"] == "Counter-Strike 2" and s["health"] == 63 and s["money"] == 3150 and "at" not in s

    watched = copy.deepcopy(FIXTURES["cs2"])
    watched["player"] = {**watched["player"], "steamid": "76561198000000002", "match_stats": {"kills": 30}}
    watched["auth"] = {"token": token}
    await client.post("/p/gamestate/gsi", data=json.dumps(watched))
    s = host.state["gamestate"]
    assert s["spectating"] is True and s["alive"] is False and s["kills"] == 9 and s["money"] == 3150, "the watched player's stats are not ours"

    await client.post("/p/gamestate/gsi", data=payload("dota2"))
    assert host.state["gamestate"]["game"] == "dota2" and host.state["gamestate"]["gold"] == 1873

    state = await plugin.poll()
    assert state["game"] == "dota2" and "lol" in plugin.games and plugin.games["lol"].get("live") is False
    lol_answer["status"] = 200
    plugin.games["dota2"]["live"] = False
    state = await plugin.poll()
    assert state["game"] == "lol" and state["character"] == "Ahri" and state["gold"] == 1236, "a live match wins over a finished one"
    plugin.games["lol"]["at"] -= gs.STALE + 1
    plugin.games["dota2"]["at"] -= gs.STALE + 1
    plugin.games["cs2"]["at"] -= gs.STALE + 1
    lol_answer["status"] = 404
    assert (await plugin.poll()) == {"game": None, "live": False}
    plugin.config["lol"] = False
    before = dict(plugin.games["lol"])
    lol_answer["status"] = 200
    await plugin.poll()
    assert plugin.games["lol"] == before, "League isn't asked once the setting is off"

    setup = {g["game"]: g for g in await (await client.get("/p/gamestate/setup")).json()}
    assert setup["cs2"]["state"] == "ready" and setup["cs2"]["path"] == str(cs / gs.CFG_NAME) and token in setup["cs2"]["text"]
    assert setup["dota2"]["state"] == "ready" and setup["dota2"]["path"] == str(dota / "gamestate_integration" / gs.CFG_NAME)
    role["value"] = "control"
    assert (await client.get("/p/gamestate/setup")).status == 403
    role["value"] = "admin"

    await plugin.install("cs2")
    assert (cs / gs.CFG_NAME).read_text("utf-8") == gs.config_text("cs2", 7777, token) and host.notes[-1] == ("Counter-Strike 2 is set up. Restart the game.", str(cs / gs.CFG_NAME))
    host.settings["port"] = 8888
    setup = {g["game"]: g for g in await (await client.get("/p/gamestate/setup")).json()}
    assert setup["cs2"]["state"] == "outdated"
    await plugin.install("cs2")
    assert "127.0.0.1:8888" in (cs / gs.CFG_NAME).read_text("utf-8")

    (dota / "gamestate_integration").mkdir()
    foreign = dota / "gamestate_integration" / gs.CFG_NAME
    foreign.write_text('"Someone else"\n{\n}\n', "utf-8")
    try:
        await plugin.install("dota2")
        raise AssertionError("another program's file was replaced")
    except ValueError as e:
        assert str(foreign) in str(e)
    assert foreign.read_text("utf-8") == '"Someone else"\n{\n}\n'
    foreign.unlink()
    await plugin.install("dota2")
    setup = {g["game"]: g for g in await (await client.get("/p/gamestate/setup")).json()}
    assert setup["cs2"]["state"] == setup["dota2"]["state"] == "installed"

    gs.steam_roots = lambda: [base / "nowhere"]
    try:
        await plugin.install("cs2")
        raise AssertionError("no game folder")
    except ValueError as e:
        assert "Counter-Strike 2" in str(e)
    setup = {g["game"]: g for g in await (await client.get("/p/gamestate/setup")).json()}
    assert setup["cs2"]["state"] == "missing" and setup["cs2"]["path"] is None and setup["cs2"]["text"]

    plugin.host.state = {"gamestate": {"game": "cs2", "alive": True, "health": 20, "health_max": 100, "health_percent": 20, "armor": 50,
                                       "ammo": 30, "ammo_max": 30, "ammo_reserve": 90, "money": 4100, "kda": "3/1/0"}}
    faces = plugin.stream_deck({}, 5, 1)["faces"]
    assert [f["text"] for f in faces] == ["20", "50", "30", "4 100", "3/1/0"] and faces[0]["fill"] and not faces[2]["fill"]
    plugin.host.state = {"gamestate": {"game": None}}
    assert plugin.stream_deck({}, 1, 1)["faces"][0]["off"]

    await client.close()
    await lol_server.close()
    await host.http.close()


asyncio.run(main())
print("gamestate: ok")

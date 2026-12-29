import hmac
import json
import math
import os
import re
import secrets
import sys
import time
from pathlib import Path

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, field, preset
from dashhub.core.paths import DATA, write_json

LOL_URL = "https://127.0.0.1:2999/liveclientdata/allgamedata"
MAX_BODY = 1 << 20
STALE = 30
APPS = {730: "cs2", 570: "dota2"}
LABELS = {"cs2": "gamestate.cs2", "dota2": "gamestate.dota2", "lol": "gamestate.lol"}
FOLDERS = {
    "cs2": ("Counter-Strike Global Offensive", "game", "csgo", "cfg"),
    "dota2": ("dota 2 beta", "game", "dota", "cfg", "gamestate_integration"),
}
DATA_BLOCKS = {
    "cs2": ("provider", "map", "round", "player_id", "player_state", "player_weapons", "player_match_stats"),
    "dota2": ("provider", "map", "player", "hero"),
}
CFG_NAME = "gamestate_integration_dashhub.cfg"
DOTA_LIVE = {"DOTA_GAMERULES_STATE_STRATEGY_TIME", "DOTA_GAMERULES_STATE_TEAM_SHOWCASE", "DOTA_GAMERULES_STATE_PRE_GAME",
             "DOTA_GAMERULES_STATE_GAME_IN_PROGRESS"}
VDF_PATH = re.compile(r'"path"\s+"((?:[^"\\]|\\.)*)"', re.I)


def number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def percent(value, most):
    value, most = number(value), number(most)
    return round(value * 100 / most) if value is not None and most else None


def kda(out):
    return f"{out['kills']}/{out['deaths']}/{out['assists']}" if None not in (out.get("kills"), out.get("deaths"), out.get("assists")) else None


def cs2(data):
    provider, game_map, rnd, player = (data.get(k) if isinstance(data.get(k), dict) else {} for k in ("provider", "map", "round", "player"))
    out = {"live": bool(game_map.get("name")), "map": game_map.get("name"), "mode": game_map.get("mode"), "phase": game_map.get("phase"),
           "round": game_map.get("round"), "round_phase": rnd.get("phase"), "bomb": rnd.get("bomb"),
           "score_ct": (game_map.get("team_ct") or {}).get("score"), "score_t": (game_map.get("team_t") or {}).get("score")}
    if player.get("steamid") and player.get("steamid") != provider.get("steamid"):
        return {**out, "alive": False, "spectating": True}
    state, stats = player.get("state") or {}, player.get("match_stats") or {}
    weapon = next((w for w in (player.get("weapons") or {}).values() if isinstance(w, dict) and w.get("state") == "active"), {})
    health = number(state.get("health"))
    out.update(spectating=False, character=player.get("name"), team=player.get("team"), activity=player.get("activity"),
               health=health, health_max=100 if health is not None else None, health_percent=health, alive=None if health is None else health > 0,
               armor=number(state.get("armor")), helmet=state.get("helmet"), money=number(state.get("money")),
               flashed=number(state.get("flashed")), smoked=number(state.get("smoked")), burning=number(state.get("burning")),
               round_kills=number(state.get("round_kills")), round_headshots=number(state.get("round_killhs")),
               kills=number(stats.get("kills")), deaths=number(stats.get("deaths")), assists=number(stats.get("assists")),
               mvps=number(stats.get("mvps")), score=number(stats.get("score")),
               weapon=str(weapon.get("name") or "").removeprefix("weapon_") or None,
               ammo=number(weapon.get("ammo_clip")), ammo_max=number(weapon.get("ammo_clip_max")), ammo_reserve=number(weapon.get("ammo_reserve")))
    out["kda"] = kda(out)
    return out


def dota2(data):
    game_map, player, hero = (data.get(k) if isinstance(data.get(k), dict) else {} for k in ("map", "player", "hero"))
    phase = str(game_map.get("game_state") or "")
    name = str(hero.get("name") or "").removeprefix("npc_dota_hero_")
    out = {"live": phase in DOTA_LIVE, "phase": phase.removeprefix("DOTA_GAMERULES_STATE_").lower() or None, "map": game_map.get("name"),
           "clock": number(game_map.get("clock_time")), "daytime": game_map.get("daytime"), "paused": game_map.get("paused"),
           "character": name.replace("_", " ").title() or None, "team": player.get("team_name"),
           "level": number(hero.get("level")), "alive": hero.get("alive"), "respawn": number(hero.get("respawn_seconds")),
           "health": number(hero.get("health")), "health_max": number(hero.get("max_health")), "health_percent": number(hero.get("health_percent")),
           "mana": number(hero.get("mana")), "mana_max": number(hero.get("max_mana")),
           "gold": number(player.get("gold")), "gpm": number(player.get("gpm")), "xpm": number(player.get("xpm")),
           "kills": number(player.get("kills")), "deaths": number(player.get("deaths")), "assists": number(player.get("assists")),
           "last_hits": number(player.get("last_hits")), "denies": number(player.get("denies"))}
    out["kda"] = kda(out)
    return out


def lol(data):
    active = data["activePlayer"]
    stats, game = active["championStats"], data.get("gameData") or {}
    names = {active.get(k) for k in ("riotId", "summonerName") if active.get(k)}
    me = next((p for p in data.get("allPlayers") or [] if names & {p.get("riotId"), p.get("summonerName")}), {})
    scores = me.get("scores") or {}
    health, health_max = number(stats.get("currentHealth")), number(stats.get("maxHealth"))
    out = {"live": True, "map": game.get("mapName"), "mode": game.get("gameMode"), "clock": number(game.get("gameTime")),
           "character": me.get("championName"), "team": me.get("team"), "level": number(active.get("level")),
           "alive": not me.get("isDead") if me else None, "respawn": number(me.get("respawnTimer")),
           "health": round(health) if health is not None else None, "health_max": round(health_max) if health_max is not None else None,
           "health_percent": percent(health, health_max), "armor": number(stats.get("armor")),
           "mana": number(stats.get("resourceValue")), "mana_max": number(stats.get("resourceMax")),
           "gold": int(number(active.get("currentGold")) or 0), "kills": number(scores.get("kills")), "deaths": number(scores.get("deaths")),
           "assists": number(scores.get("assists")), "last_hits": number(scores.get("creepScore")), "ward_score": number(scores.get("wardScore"))}
    out["kda"] = kda(out)
    return out


def config_text(game, port, token):
    blocks = "\n".join(f'\t\t"{b}" "1"' for b in DATA_BLOCKS[game])
    return (f'"DashHub"\n{{\n\t"uri" "http://127.0.0.1:{port}/p/gamestate/gsi"\n\t"timeout" "5.0"\n\t"buffer" "0.1"\n\t"throttle" "0.25"\n'
            f'\t"heartbeat" "10.0"\n\t"auth"\n\t{{\n\t\t"token" "{token}"\n\t}}\n\t"data"\n\t{{\n{blocks}\n\t}}\n}}\n')


def steam_roots(home=None, platform=None):
    home, platform = Path(home or Path.home()), platform or sys.platform
    if platform == "win32":
        out = []
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                out.append(Path(str(winreg.QueryValueEx(key, "SteamPath")[0])))
        except (ImportError, OSError):
            pass
        return out + [Path(os.environ[e]) / "Steam" for e in ("ProgramFiles(x86)", "ProgramFiles") if os.environ.get(e)]
    if platform == "darwin":
        return [home / "Library" / "Application Support" / "Steam"]
    return [home / ".steam" / "steam", home / ".local" / "share" / "Steam", home / ".steam" / "root",
            home / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / "Steam",
            home / "snap" / "steam" / "common" / ".local" / "share" / "Steam"]


def libraries(roots):
    out = []
    for root in roots:
        out.append(root)
        try:
            text = (root / "steamapps" / "libraryfolders.vdf").read_text("utf-8", errors="replace")
        except OSError:
            continue
        out += [Path(m.replace("\\\\", "\\")) for m in VDF_PATH.findall(text)]
    return out


def cfg_folder(game, roots):
    for library in libraries(roots):
        folder = library.joinpath("steamapps", "common", *FOLDERS[game])
        try:
            if folder.is_dir() or (game == "dota2" and folder.parent.is_dir()):
                return folder
        except OSError:
            continue
    return None


def is_ours(path):
    try:
        return path.read_text("utf-8", errors="replace").lstrip().startswith('"DashHub"')
    except OSError:
        return False


class GameState(Plugin):
    id = "gamestate"
    name = "gamestate.name"
    description = "gamestate.description"
    icon = "gamepad"
    category = "games"
    keywords = ["Counter-Strike 2", "CS2", "Dota 2", "League of Legends"]
    on_demand = True
    interval = 2
    stream_deck_support = {"gamestate.hud": "simple"}

    settings = [
        field("lol", "gamestate.read_lol", kind="bool", default=True, help="gamestate.read_lol_help"),
        field("token", "gamestate.token", kind="secret", advanced=True, help="gamestate.token_help"),
    ]
    widgets = [
        dict(type="gamestate.hud", may=["gamestate.install"], label="gamestate.hud", icon="gamepad", w=4, h=2),
    ]
    presets = [
        preset("gamestate.health", "heart", "gauge", w=4, h=2, label="gamestate.health", path="gamestate.health_percent", max=100, unit="%"),
        preset("gamestate.kda", "trophy", "value", w=2, h=2, label="gamestate.kda", icon="trophy", text="{gamestate.kda}"),
        preset("gamestate.money", "coin", "value", w=2, h=2, label="gamestate.money", icon="coin", text="{gamestate.money}"),
        preset("gamestate.gold", "coin", "value", w=2, h=2, label="gamestate.gold", icon="coin", text="{gamestate.gold}"),
    ]

    def stream_deck(self, w, wide, high):
        g = self.host.state.get("gamestate") or {}
        faces = []

        def add(value, icon, most=None, low=False, **more):
            if value is not None:
                bar = {"bar": keyart.part(value / most)} if most else {}
                faces.append(keyart.big(keyart.fmt(value, "full"), icon=icon, fill=keyart.ALERT if low else None, **bar, **more))

        health, cs2_game = g.get("health_percent"), g.get("game") == "cs2"
        if g.get("alive") is False:
            add(math.ceil(g.get("respawn") or 0), "alert", low=True)
        elif g.get("health") is not None:
            add(g["health"], "heart", g.get("health_max"), health is not None and health <= 25)
        if cs2_game:
            add(g.get("armor"), "shield", 100)
            ammo, clip, spare = g.get("ammo"), g.get("ammo_max"), g.get("ammo_reserve")
            add(ammo, "target", low=bool(clip) and ammo is not None and ammo <= clip / 4, foot="" if spare is None else f"/ {spare}")
        elif g.get("mana_max") and g.get("mana") is not None:
            add(round(g["mana"]), "drop", g["mana_max"])
        add(g.get("money" if cs2_game else "gold"), "coin")
        if g.get("kda"):
            faces.append(keyart.big(g["kda"], icon="trophy"))
        return {"faces": faces[:wide * high]} if g.get("game") and faces else keyart.away("gamepad")

    async def start(self):
        self.games = {}
        if len(str(self.config.get("token") or "")) < 16:
            self.config["token"] = secrets.token_urlsafe(24)
            write_json(DATA / "plugins" / f"{self.id}.json", self.config)
        self.publish(self._state())

    def routes(self):
        return [("POST", "gsi", self._gsi), ("GET", "setup", self._setup)]

    async def _gsi(self, req):
        raw = await req.read()
        if len(raw) > MAX_BODY:
            raise web.HTTPRequestEntityTooLarge(max_size=MAX_BODY, actual_size=len(raw))
        try:
            data = json.loads(raw)
        except ValueError:
            raise web.HTTPBadRequest() from None
        token = (data.get("auth") or {}).get("token") if isinstance(data, dict) else None
        if not isinstance(token, str) or not hmac.compare_digest(token.encode(), str(self.config.get("token") or "").encode()):
            raise web.HTTPForbidden()
        game = APPS.get((data.get("provider") or {}).get("appid"))
        if not game:
            raise web.HTTPBadRequest()
        self._seen(game, (cs2 if game == "cs2" else dota2)(data))
        return web.Response(text="ok")

    last = 0.0

    def _stamp(self):
        # Windows clocks tick every 15 ms, so two reports that close would tie and the older game could win
        self.last = max(time.time(), self.last + 1e-6)
        return self.last

    def _seen(self, game, values):
        self.games[game] = {**self.games.get(game, {}), **values, "at": self._stamp()}
        self.publish(self._state())

    async def poll(self):
        if self.config.get("lol", True):
            try:
                async with self.http.get(LOL_URL, ssl=False, timeout=aiohttp.ClientTimeout(total=2)) as r:
                    data = await r.json(content_type=None) if r.status == 200 else None
                self.games["lol"] = {**lol(data), "at": self._stamp()} if data else {**self.games.get("lol", {}), "live": False}
            except (aiohttp.ClientError, TimeoutError, OSError, ValueError, KeyError, TypeError, AttributeError):
                self.games.pop("lol", None)
        return self._state()

    def _state(self):
        now = time.time()
        fresh = [(v["at"], g) for g, v in self.games.items() if now - v.get("at", 0) < STALE]
        if not fresh:
            return {"game": None, "live": False}
        game = max(fresh, key=lambda f: (self.games[f[1]].get("live", False), f[0]))[1]
        return {**{k: v for k, v in self.games[game].items() if k != "at"}, "game": game, "title": self.t(LABELS[game])}

    def _target(self, game):
        folder = cfg_folder(game, steam_roots())
        return folder / CFG_NAME if folder else None

    async def _setup(self, req):
        if req["role"] != "admin":
            raise web.HTTPForbidden()
        out = []
        for game in FOLDERS:
            path, text = self._target(game), config_text(game, self.host.settings["port"], self.config["token"])
            if not path:
                kind = "missing"
            elif not path.exists():
                kind = "ready"
            elif not is_ours(path):
                kind = "taken"
            else:
                kind = "installed" if path.read_text("utf-8", errors="replace") == text else "outdated"
            out.append({"game": game, "label": self.t(LABELS[game]), "path": str(path) if path else None, "state": kind, "text": text})
        return web.json_response(out)

    @action("install", "gamestate.install_the_config", icon="download", fields=[
        field("game", "gamestate.game", kind="select", default="cs2", choices=[["cs2", "gamestate.cs2"], ["dota2", "gamestate.dota2"]]),
    ])
    async def install(self, game="cs2"):
        if game not in FOLDERS:
            raise ValueError(self.t("gamestate.pick_a_game"))
        path = self._target(game)
        if not path:
            raise ValueError(self.t("gamestate.game_not_found", game=self.t(LABELS[game])))
        exists = path.exists()
        if exists and not is_ours(path):
            raise ValueError(self.t("gamestate.file_taken", path=str(path)))
        path.parent.mkdir(exist_ok=True)
        with path.open("w" if exists else "x", encoding="utf-8", newline="\n") as f:
            f.write(config_text(game, self.host.settings["port"], self.config["token"]))
        self.notify(self.t("gamestate.config_written", game=self.t(LABELS[game])), str(path))

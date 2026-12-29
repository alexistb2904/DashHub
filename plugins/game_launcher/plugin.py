"""Game launchers: the games installed on this PC, whichever launcher they come from, and Steam friends online.

Several extensions live here. "games" is the library: it reads every launcher, starts and stops games, serves covers and
store pages, and keeps the libraries composed in the editor. Each launcher (steam, epic, gog, xbox, heroic, lutris, riot,
battlenet, ea, ubisoft, amazon, itch, rockstar) is an extension of its own: turned off, its games leave the library. "steam" also holds what only Steam has, its friends.

Steam's games come from its own files (libraryfolders.vdf, appmanifest_*.acf, localconfig.vdf for the last play time and
the library cache for covers), so the library needs no account and no internet. Epic Games, GOG, Xbox, Heroic, Lutris,
the Riot Client, Battle.net, the EA app, Ubisoft Connect, Amazon Games, itch, Rockstar and the non-Steam games added to
Steam are read by launchers.py, and the programs a user adds live in the libraries
composed in the editor. Starting a game hands the system its own link (steam://rungameid/<appid> for Steam), as a click
on that link would. A widget shows every game, only those of one launcher, or only those of the libraries it names.
A Steam Web API key adds the friends list.
"""

import asyncio
import hashlib
import html
import json
import math
import os
import re
import secrets
import shlex
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import quote, urlsplit

import aiohttp
import psutil
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.media import photos
from dashhub.platform import xdg
from dashhub.api import Plugin, action, button, field, preset, read_capped
from dashhub.core.paths import read_json, write_json

from . import details, launchers, overrides

API = "https://api.steampowered.com"
CDN = "https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/library_600x900.jpg"
STORE = "https://store.steampowered.com/api/appdetails"
STORE_LANGUAGE = {
    "fr": "french", "de": "german", "es": "spanish", "it": "italian", "pt": "brazilian", "nl": "dutch", "pl": "polish", "ru": "russian",
    "uk": "ukrainian", "tr": "turkish", "ja": "japanese", "zh": "schinese", "ko": "koreana", "id": "indonesian", "nb": "norwegian",
}
AVATAR_HOSTS = (".steamstatic.com", ".akamaihd.net", ".steamcommunity.com")
BAD = (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, TypeError, AttributeError, LookupError)
MAX_MANIFEST, MAX_LOCALCONFIG, MAX_COVER, MAX_STORE = 1 << 20, 32 << 20, 4 << 20, 1 << 20
MAX_EGL_LOG, MAX_EGL_CATALOG = 8 << 20, 64 << 20
COVER_NAMES = ("library_600x900.jpg", "library_600x900_2x.jpg", "library_capsule.jpg")
WIDE_NAMES = ("header.jpg",)
HERO_NAMES = ("library_hero.jpg",)
HERO = "https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/library_hero.jpg"
HEADER = "https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/header.jpg"
LOGO_NAMES = ("logo.png",)
LOGO = "https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/logo.png"
# Steam tools, runtimes and redistributables: installed like games, but nothing to play
TOOLS = {"228980", "1007", "1070560", "1391110", "1628350", "1493710", "2180100", "2348590", "250820", "1826330"}
# Software Steam sells and runs like a game: Wallpaper Engine, Lossless Scaling, Soundpad, fpsVR, OVR Toolkit, XSOverlay, Desktop+,
# OVR Advanced Settings, Borderless Gaming, DisplayFusion, Fences, VTube Studio, Blender, OBS Studio, DSX, Controller Companion.
# They stay in the library, but one that runs all day must not count as the game being played.
SOFTWARE = {"431960", "993090", "629520", "908520", "1068820", "1173510", "1494460", "1009850", "388080", "227260", "607380", "1325860", "365670", "1905180",
            "1812620", "367670"}
TOOL_PREFIXES = ("proton ", "steam linux runtime", "steamworks ")
FRIENDS_EVERY, LIST_EVERY = 60, 900
# a page found is kept for a month, a game no store knows is asked again after a day
PAGE_KEEP, MISS_KEEP, MAX_PAGES, MAX_ART = 30 * 86400, 86400, 400, 300
SIZE_KEEP, FEATURE_KEEP, FREE_KEEP, LIST_KEEP = 7 * 86400, 30 * 86400, 3600, 1800
PERSONA = {0: "offline", 1: "online", 2: "busy", 3: "away", 4: "snooze", 5: "online", 6: "online"}
STEAMID = re.compile(r"7656119\d{10}")
PRIVATE_METHODS = ("ISteamUser/GetFriendList", "IPlayerService/GetRecentlyPlayedGames")
SOURCES = ("shortcut", "epic", "gog", "xbox", "heroic", "lutris", "riot", "battlenet", "ea", "ubisoft", "amazon", "itch", "rockstar")
WINDOWS, MAC = sys.platform == "win32", sys.platform == "darwin"
# a launcher that cannot be on this system has no extension here, and no entry in the widget's list
HERE = {"steam": True, "shortcut": True, "epic": True, "gog": WINDOWS or MAC, "xbox": WINDOWS, "heroic": True, "lutris": not (WINDOWS or MAC),
        "riot": WINDOWS or MAC, "battlenet": WINDOWS, "ea": WINDOWS, "ubisoft": WINDOWS, "amazon": WINDOWS, "itch": True, "rockstar": WINDOWS}
LAUNCHER_CHOICES = [[s, f"games.source_{s}"] for s in ("steam", *SOURCES) if HERE[s]]
RANDOM_PAUSE = 10
SHOW_CHOICES = [["", "games.show_all"], ["new", "games.show_new"], ["recent", "games.show_recent"], ["forgotten", "games.show_forgotten"],
                *[[f, f"games.feature_{f}"] for f in ("solo", "multi", "coop", "controller")]]
# when two sources list the same game, the first one here is kept
RANK = {"steam": 0, "custom": 1, "shortcut": 2, "epic": 3, "gog": 4, "xbox": 5, "heroic": 6, "lutris": 7, "riot": 8, "battlenet": 9, "ea": 10,
        "ubisoft": 11, "amazon": 12, "itch": 13, "rockstar": 14}
SPACES = re.compile(r"\s+")


def parse_vdf(text):
    """Reads KeyValues text into nested dicts with lowercase keys. Returns (tree, complete): complete is False for a file
    cut short (Steam still writing it) or broken, and what could be read is kept. Comments, escapes and [$WIN32]-style
    conditions are handled. A key seen twice keeps its last value, and two blocks of the same name are merged."""
    root, stack, key, complete, i, n = {}, [], None, True, 0, len(text)
    node = root
    while i < n:
        c = text[i]
        if c.isspace():
            i = SPACES.match(text, i).end()
        elif c == "/" and text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif c == "{":
            i += 1
            if key is None:
                complete = False
                child = {}
            else:
                child = node.get(key) if isinstance(node.get(key), dict) else {}
                node[key] = child
                key = None
            stack.append(node)
            node = child
        elif c == "}":
            i += 1
            if stack:
                node = stack.pop()
            else:
                complete = False
            if key is not None:
                complete = False
                key = None
        else:
            if c == '"' and (end := text.find('"', i + 1)) > 0 and "\\" not in (token := text[i + 1:end]):
                i = end + 1
            elif c == '"':
                out, i = [], i + 1
                while i < n and text[i] != '"':
                    if text[i] == "\\" and i + 1 < n:
                        out.append({"n": "\n", "t": "\t"}.get(text[i + 1], text[i + 1]))
                        i += 2
                    else:
                        out.append(text[i])
                        i += 1
                if i >= n:
                    complete = False
                    break
                i += 1
                token = "".join(out)
            else:
                start = i
                while i < n and not text[i].isspace() and text[i] not in '{}"':
                    i += 1
                token = text[start:i]
                if token.startswith("[") and token.endswith("]"):
                    continue
            if key is None:
                key = token.lower()
            else:
                node[key] = token
                key = None
    if stack or key is not None:
        complete = False
    return root, complete


def dig(tree, *keys):
    for k in keys:
        tree = tree.get(k.lower()) if isinstance(tree, dict) else None
    return tree


def integer(value):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return 0


def is_appid(value):
    return isinstance(value, str) and value.isdigit() and 0 < len(value) <= 10


def candidates(home=None, platform=None):
    home = Path(home or Path.home())
    platform = platform or sys.platform
    out = []
    if platform == "win32":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                out.append(Path(str(winreg.QueryValueEx(key, "SteamPath")[0]).replace("/", "\\")))
        except (ImportError, OSError):
            pass
        for env in ("ProgramFiles(x86)", "ProgramFiles"):
            if os.environ.get(env):
                out.append(Path(os.environ[env]) / "Steam")
    elif platform == "darwin":
        out.append(home / "Library" / "Application Support" / "Steam")
    else:
        out += [home / ".steam" / "steam", home / ".local" / "share" / "Steam", home / ".steam" / "root",
                home / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / "Steam",
                home / "snap" / "steam" / "common" / ".local" / "share" / "Steam"]
    return out


def find_root(folder="", home=None, platform=None):
    for path in ([Path(os.path.expanduser(folder))] if str(folder or "").strip() else candidates(home, platform)):
        try:
            if (path / "steamapps").is_dir():
                return path.resolve()
        except OSError:
            continue
    return None


def library_folders(root, text):
    folders = [str(root)]
    tree, _ = parse_vdf(text)
    for key, value in (dig(tree, "libraryfolders") or {}).items():
        if not key.isdigit():
            continue
        path = value if isinstance(value, str) else value.get("path") if isinstance(value, dict) else None
        if path and path.strip():
            folders.append(path.strip().rstrip("/\\"))
    seen, out = set(), []
    for f in folders:
        k = os.path.normcase(os.path.normpath(f))
        if k not in seen:
            seen.add(k)
            out.append(f)
    return out


def state_of(flags, to_download=0, downloaded=0):
    progress = round(min(max(downloaded / to_download, 0), 1), 3) if to_download > 0 else None
    if flags & ((1 << 9) | (1 << 23)):
        return "paused", progress
    if flags & sum(1 << b for b in (8, 10, 16, 17, 18, 19, 20, 21, 22)):
        return "updating", progress
    if flags & 2 or not flags & 4:
        return "update", progress
    return "ready", None


def read_manifest(text):
    tree, complete = parse_vdf(text)
    app = dig(tree, "AppState")
    if not complete or not isinstance(app, dict):
        return None
    appid = str(app.get("appid") or "")
    if not is_appid(appid) or appid in TOOLS:
        return None
    name = str(app.get("name") or "").strip() or f"App {appid}"
    if name.lower().startswith(TOOL_PREFIXES):
        return None
    state, progress = state_of(integer(app.get("stateflags")), integer(app.get("bytestodownload")), integer(app.get("bytesdownloaded")))
    folder = str(app.get("installdir") or "")
    return {"id": appid, "name": name, "last": integer(app.get("lastplayed")),
            "size": round(integer(app.get("sizeondisk")) / 1e9, 1), "state": state, "progress": progress,
            "dir": folder if folder not in ("", ".", "..") and not re.search(r"[/\\:]", folder) else None}


def last_played(text):
    """Per game, when it was last played and its minutes of play, from an account's localconfig.vdf."""
    tree, _ = parse_vdf(text)
    apps = dig(tree, "UserLocalConfigStore", "Software", "Valve", "Steam", "apps") or {}
    return {k: (integer(v.get("lastplayed")), integer(v.get("playtime"))) for k, v in apps.items()
            if is_appid(k) and isinstance(v, dict) and (integer(v.get("lastplayed")) > 0 or integer(v.get("playtime")) > 0)}


def library_cache(text):
    """Steam's own cache of a game's library page: achievements, and a description that works offline."""
    try:
        found = {k: v.get("data") for k, v in json.loads(text) if isinstance(v, dict)}
    except (ValueError, TypeError):
        return None
    out = {}
    desc, links, data = (found.get(k) if isinstance(found.get(k), dict) else {} for k in ("descriptions", "associations", "achievements"))
    if desc.get("strSnippet"):
        out["text"] = str(desc["strSnippet"])[:600]
    devs = [str(d.get("strName")) for d in links.get("rgDevelopers") or [] if isinstance(d, dict) and d.get("strName")]
    if devs:
        out["developer"] = ", ".join(devs)[:120]
    if integer(data.get("nTotal")) > 0:
        def one(a, done):
            image = str(a.get("strImage") or "")
            return {"name": str(a.get("strName") or "")[:80], "text": str(a.get("strDescription") or "")[:160],
                    "image": image if avatar_ok(image) else None, "done": done}
        got = sorted((a for a in data.get("vecHighlight") or [] if isinstance(a, dict)), key=lambda a: -integer(a.get("rtUnlocked")))
        # a hidden achievement not unlocked yet keeps its secret
        todo = [a for a in data.get("vecUnachieved") or [] if isinstance(a, dict) and not a.get("bHidden")]
        out["achievements"] = {"done": integer(data.get("nAchieved")), "total": integer(data.get("nTotal")),
                               "list": ([one(a, True) for a in got] + [one(a, False) for a in todo])[:12]}
    return out


def same_path(arg, base):
    if os.sep == "/":
        # Proton runs a game as Z:\home\...\Game.exe
        arg = re.sub(r"^[A-Za-z]:", "", arg.replace("\\", "/"))
    return os.path.normcase(arg).startswith(base)


def stop_game(folder, exact=False):
    """Ends what runs from the game's folder, or with exact only its program: the executable itself, or under Proton the
    wine process that runs it."""
    base = os.path.normcase(str(folder)).rstrip("/\\") + ("" if exact else os.sep)
    found = 0
    for proc in psutil.process_iter(["exe", "cmdline"]):
        if proc.pid != os.getpid() and any(same_path(a, base) for a in [proc.info["exe"] or "", *(proc.info["cmdline"] or [])]):
            try:
                proc.terminate()
                found += 1
            except psutil.Error:
                pass
    return found


def stop_named(name):
    """Ends the processes with this name, the one the app picker gave for a program started from a shortcut."""
    name, found = name.casefold(), 0
    for proc in psutil.process_iter(["name"]):
        if proc.pid != os.getpid() and (proc.info["name"] or "").casefold() == name:
            try:
                proc.terminate()
                found += 1
            except psutil.Error:
                pass
    return found


def running_from_registry_vdf(text):
    tree, _ = parse_vdf(text)
    return str(integer(dig(tree, "Registry", "HKCU", "Software", "Valve", "Steam", "RunningAppID")))


def inside(base, path):
    try:
        real, top = os.path.realpath(path), os.path.realpath(base)
    except OSError:
        return False
    return os.path.commonpath([real, top]) == top and os.path.isfile(real)


def find_cover(root, appid, names=COVER_NAMES):
    """A cover in Steam's library cache that belongs to this app id: <appid>/<name> (also one or two folders deeper, as
    newer Steam keeps them under a hash) or <appid>_<name> (older Steam). Only files that resolve inside the cache."""
    if not is_appid(appid):
        return None
    cache = Path(root) / "appcache" / "librarycache"
    folder = cache / appid
    for name in names:
        options = [folder / name]
        if folder.is_dir():
            try:
                options += sorted(p for p in folder.glob(f"*/{name}")) + sorted(p for p in folder.glob(f"*/*/{name}"))
            except OSError:
                pass
        options.append(cache / f"{appid}_{name}")
        for path in options:
            try:
                if inside(cache, path) and 0 < path.stat().st_size <= MAX_COVER:
                    return path
            except OSError:
                continue
    return None


class Library:
    def __init__(self):
        self.files = {}
        self.dirs = {}
        self.xbox_roots, self.xbox_at = [], 0.0
        self.marks = {}

    def _read(self, path, limit, parse, binary=False, only=None):
        try:
            st = path.stat()
        except OSError:
            self.files.pop(str(path), None)
            return None
        key, stamp = str(path), ((st.st_mtime_ns, st.st_size), only)
        known = self.files.get(key)
        # What was kept for more games serves fewer too, so a scan and the page of a game share one reading.
        if known and known[0][0] == stamp[0] and (known[0][1] == only or None not in (known[0][1], only) and only <= known[0][1]):
            return known[1]
        value = None
        if st.st_size <= limit:
            try:
                value = parse(path.read_bytes() if binary else path.read_text("utf-8", errors="replace"))
            # JSON nested too deep or a number too large in one file must not stop every scan
            except (OSError, ArithmeticError, RecursionError):
                value = None
        if value and only is not None:
            value = {k: v for k, v in value.items() if k in only}
        self.files[key] = (stamp, value)
        return value

    def scan(self, root, extra=()):
        """Steam's games, in the libraries Steam lists and the extra ones the user named (a library or its steamapps folder)."""
        folders, configs = [], []
        if root is not None:
            root = Path(root)
            vdf = root / "steamapps" / "libraryfolders.vdf"
            if not vdf.is_file():
                vdf = root / "config" / "libraryfolders.vdf"
            folders = self._read(vdf, MAX_MANIFEST, lambda text: library_folders(root, text)) or [str(root)]
            try:
                configs = sorted((d / "config" / "localconfig.vdf" for d in (root / "userdata").iterdir() if d.is_dir()), key=_mtime)
            except OSError:
                configs = []
        known = {os.path.normcase(os.path.normpath(f)) for f in folders}
        for path in extra:
            path = path.parent if path.name.lower() == "steamapps" else path
            if os.path.normcase(os.path.normpath(path)) not in known:
                known.add(os.path.normcase(os.path.normpath(path)))
                folders.append(str(path))
        played = {}
        for config in configs:
            # every account that signed in here: the newest play wins
            for appid, (at, minutes) in (self._read(config, MAX_LOCALCONFIG, last_played) or {}).items():
                was = played.get(appid, (0, 0))
                played[appid] = (max(was[0], at), max(was[1], minutes))
        games, seen = {}, set()
        for folder in folders:
            apps = Path(folder) / "steamapps"
            try:
                files = sorted(apps.glob("appmanifest_*.acf"))
            except OSError:
                continue
            common = Path(folder).resolve() / "steamapps" / "common" if files else None
            for file in files:
                seen.add(str(file))
                game = self._read(file, MAX_MANIFEST, read_manifest)
                if not game:
                    continue
                at, minutes = played.get(game["id"], (0, 0))
                installdir = game["dir"]
                game = {**{k: v for k, v in game.items() if k != "dir"}, "last": max(game["last"], at), "minutes": minutes}
                other = games.get(game["id"])
                # a game in two libraries (a copy left behind): keep the one ready to play
                if not other or (other["state"] != "ready" and game["state"] == "ready"):
                    games[game["id"]] = game
                    self.dirs[game["id"]] = common / installdir if installdir else None
        for key in [k for k in self.files if k.endswith(".acf") and k not in seen]:
            del self.files[key]
        return sorted(games.values(), key=lambda g: (-g["last"], g["name"].casefold()))

    def others(self, root, sources, libraries, covers, extra=None):
        """The games of the other sources, and for each how to start, stop and show it. Ids carry their source, so a
        number alone always stays a Steam app id. extra holds the folders each launcher's settings add to the ones found."""
        games, how, extra = [], {}, extra or {}

        def add(source, key, game, fit=None, **info):
            gid = f"{source}:{key}"
            # launchers keep the record of a game whose folder was deleted
            if gid in how or (info.get("stop") and not info.get("exact") and not os.path.isdir(info["stop"])):
                return
            games.append({"id": gid, "name": game["name"], "last": game.get("last", 0), "size": game.get("size", 0),
                          "state": game.get("state", "ready"), "progress": None, "minutes": game.get("minutes", 0), "source": source,
                          **({"fit": fit} if fit else {})})
            how[gid] = {**info, **({"fit": fit} if fit else {})}

        if "shortcut" in sources and root is not None:
            try:
                users = sorted((d for d in (Path(root) / "userdata").iterdir() if d.is_dir()), key=_mtime)
            except OSError:
                users = []
            for user in users:
                config = user / "config"
                for s in self._read(config / "shortcuts.vdf", MAX_LOCALCONFIG, launchers.shortcuts, binary=True) or []:
                    # no stop: a shortcut's target is often a wrapper such as flatpak or a launcher, shared with other programs
                    add("shortcut", s["appid"], s, url=launchers.shortcut_url(s["appid"]),
                        cover=launchers.grid_art(config / "grid", s["appid"]), cover_base=config / "grid")
        if "epic" in sources:
            newer = set()
            # the rebuilt launcher leaves the old manifests behind when it moves the games over, so its list comes first
            mine = extra.get("epic", [])
            roots = launchers.eglv2_roots() + [(p, p / "images") for p in mine if (p / "installations.jsonl").is_file()]
            for data, images in roots:
                log = data / "installations.jsonl"
                installs = self._read(log, MAX_EGL_LOG, launchers.eglv2_installs)
                if not installs:
                    installs = self._read(log.with_name(log.name + ".prev"), MAX_EGL_LOG, launchers.eglv2_installs) or []
                catalog_file = data / "cache" / "prod" / "catalog-cache.json"
                # the catalog holds every game the account owns, so only the installed ones stay in memory
                ids = {game["catalog"] for game in installs}
                catalog = (self._read(catalog_file, MAX_EGL_CATALOG, launchers.eglv2_catalog, only=ids) or {}) if installs else {}
                last = (self._read(data / "last-played.json", MAX_LOCALCONFIG, launchers.eglv2_last) or {}) if installs else {}
                sizes = (self._read(data / "cache" / "disk-size-cache.json", MAX_LOCALCONFIG, launchers.eglv2_sizes) or {}) if installs else {}
                for game in installs:
                    item = catalog.get(game["catalog"])
                    if game["key"] in newer or not launchers.epic_is_game(item) or not os.path.isdir(game["dir"]):
                        continue
                    newer.add(game["key"])
                    game = {**game, "last": last.get(game["target"], 0), "size": sizes.get(game["catalog"], 0)}
                    if item and str(item.get("title") or "").strip():
                        game = {**game, "name": str(item["title"]).strip()[:200]}
                    add("epic", game["key"], game, url=game["url"], stop=Path(game["dir"]), catalog=game["catalog"],
                        eglv2=str(catalog_file), namespace=game["target"].split(":")[0], cover=launchers.eglv2_cover(item, images), cover_base=images)
            for folder in launchers.epic_folders() + [m for p in mine for m in (p, p / "Data" / "Manifests")]:
                try:
                    files = sorted(folder.glob("*.item"))
                except OSError:
                    continue
                for file in files:
                    game = self._read(file, MAX_MANIFEST, launchers.epic_manifest)
                    if game and game["key"] not in newer:
                        add("epic", game["key"], game, url=game["url"], stop=Path(game["dir"]) if game["dir"] else None, catalog=game["catalog"])
            for folder, file in self._marked("epic", mine, lambda name: name.endswith(".mancpn"), ".egstore"):
                game = self._read(file, MAX_MANIFEST, lambda text, folder=folder: launchers.epic_mancpn(text, folder))
                if game and game["key"] not in newer:
                    add("epic", game["key"], game, url=game["url"], stop=folder, catalog=game["catalog"])
        if "gog" in sources:
            registry = launchers.gog_registry()
            times = launchers.galaxy_times(launchers.galaxy_db()) if registry or extra.get("gog") else {}
            for gid, values in registry.items():
                game = launchers.gog_game(gid, values)
                if game:
                    last, minutes = times.get(game["key"], (0, 0))
                    game = {**game, "last": last, "minutes": minutes}
                    add("gog", game["key"], game, gog=game, stop=Path(game["dir"]), gog_id=game["key"])
            for folder, info in self._marked("gog", extra.get("gog", []), lambda name: name.startswith("goggame-") and name.endswith(".info")):
                game = self._read(info, MAX_MANIFEST, lambda text, folder=folder: launchers.gog_folder_game(text, folder))
                if game:
                    last, minutes = times.get(game["key"], (0, 0))
                    add("gog", game["key"], {**game, "last": last, "minutes": minutes}, gog=game, stop=folder, gog_id=game["key"])
        if "xbox" in sources:
            now = time.monotonic()
            if not self.xbox_at or now - self.xbox_at >= LIST_EVERY:
                self.xbox_roots, self.xbox_at = launchers.xbox_folders(), now
            for top in self.xbox_roots + extra.get("xbox", []):
                try:
                    folders = [Path(top)] if (Path(top) / "Content").is_dir() else launchers.children(Path(top))
                except OSError:
                    continue
                for folder in folders:
                    content = folder / "Content"
                    app = self._read(content / "appxmanifest.xml", MAX_MANIFEST, launchers.appx_manifest)
                    if not app:
                        continue
                    name = app["name"] or self._read(content / "MicrosoftGame.config", MAX_MANIFEST, launchers.game_config_name) or folder.name
                    logo = next((p for p in (launchers.logo_file(content, l) for l in app["logos"]) if p), None)
                    add("xbox", app["family"], {"name": name}, fit="logo", appx=f"{app['family']}!{app['app']}", stop=content,
                        cover=logo, cover_base=content, family=app["family"])
        if "heroic" in sources:
            for top in launchers.heroic_folders() + extra.get("heroic", []):
                found = (self._read(top / "legendaryConfig" / "legendary" / "installed.json", MAX_LOCALCONFIG, launchers.heroic_epic) or []) \
                    + (self._read(top / "sideload_apps" / "library.json", MAX_LOCALCONFIG, launchers.heroic_sideload) or [])
                gog = top / "gog_store" / "installed.json"
                if gog.is_file():
                    titles = top / "gog_store" / "library.json"
                    found += self._read(gog, MAX_LOCALCONFIG, lambda text: launchers.heroic_gog(
                        text, titles.read_text("utf-8", errors="replace") if titles.is_file() and titles.stat().st_size <= MAX_LOCALCONFIG else "")) or []
                times = self._read(top / "store" / "timestamp.json", MAX_LOCALCONFIG, launchers.heroic_times) or {}
                for game in found:
                    last, minutes = times.get(game["key"], (0, 0))
                    game = {**game, "last": last, "minutes": minutes}
                    known = {"gog_id": game["key"]} if game["runner"] == "gog" else \
                        {"legendary": top / "legendaryConfig" / "legendary" / "metadata" / f"{game['key']}.json"} if game["runner"] == "legendary" else {}
                    add("heroic", f"{game['runner']}.{game['key']}", game, url=launchers.heroic_url(game["key"], game["runner"]),
                        stop=Path(game["dir"]) if game["dir"] and Path(game["dir"]).is_absolute() else None, **known)
        if "lutris" in sources:
            for top in launchers.lutris_folders() + extra.get("lutris", []):
                db = top / "pga.db"
                if not db.is_file():
                    continue
                for game in launchers.lutris_games(db):
                    add("lutris", game["key"], game, url=f"lutris:rungameid/{game['key']}",
                        stop=Path(game["dir"]) if game["dir"] and Path(game["dir"]).is_absolute() else None,
                        cover=launchers.lutris_art(top, game["slug"]), cover_base=top)
        uninstall = launchers.uninstall_entries() if {"riot", "battlenet", "ea", "ubisoft", "rockstar"} & set(sources) else {}
        if "riot" in sources:
            for top in launchers.riot_folders() + extra.get("riot", []):
                for game in launchers.riot_games(top, uninstall):
                    add("riot", game["key"], game, program=Path(game["program"]), args=game["args"], stop=Path(game["dir"]))
        if "battlenet" in sources:
            played = self._read(launchers.battlenet_config(), MAX_LOCALCONFIG, launchers.battlenet_played) or {}
            for game in launchers.battlenet_games(uninstall, played):
                add("battlenet", game["key"], game, url=game["url"], stop=Path(game["dir"]))
        if "ea" in sources:
            for game in launchers.ea_games(uninstall):
                add("ea", game["key"], game, program=Path(game["program"]), stop=Path(game["dir"]))
        if "ubisoft" in sources:
            installs = launchers.registry_tree("HKEY_LOCAL_MACHINE", r"SOFTWARE\WOW6432Node\Ubisoft\Launcher\Installs")
            for game in launchers.ubisoft_games(installs, uninstall):
                add("ubisoft", game["key"], game, url=game["url"], stop=Path(game["dir"]))
        if "amazon" in sources:
            for top in launchers.amazon_folders() + extra.get("amazon", []):
                for game in launchers.amazon_games(top / "GameInstallInfo.sqlite"):
                    add("amazon", game["key"], game, url=game["url"], stop=Path(game["dir"]) if game["dir"] else None)
        if "itch" in sources:
            for top in launchers.itch_folders() + extra.get("itch", []):
                for game in launchers.itch_games(top / "db" / "butler.db"):
                    add("itch", game["key"], game, program=Path(game["program"]), stop=Path(game["dir"]))
        if "rockstar" in sources:
            for game in launchers.rockstar_games(uninstall):
                add("rockstar", game["key"], game, program=Path(game["program"]), args=game["args"], stop=Path(game["dir"]))
        for lib in libraries:
            for program in lib["programs"]:
                target = program["path"]
                uri = launchers.is_uri(target)
                path = None if uri else launchers.expand(target)
                cover = Path(covers) / program["cover"] if program["cover"] else None
                add("custom", program["id"], program, fit=None if cover else "logo", url=target if uri else None, program=path,
                    stop=path, exact=True, process=program["process"], cover=cover, cover_base=covers, icon=None if cover or uri else (str(path), program["process"]))
        return games, how

    def _marked(self, source, tops, match, inside=""):
        """launchers.marked for one launcher, kept a while: its folders are listed again every LIST_EVERY, or at once when the
        user changes them."""
        if not tops:
            return []
        listed, at, found = self.marks.get(source, ((), 0.0, []))
        if listed != tuple(tops) or time.monotonic() - at >= LIST_EVERY:
            found = launchers.marked(tops, match, inside)
            self.marks[source] = (tuple(tops), time.monotonic(), found)
        return found

    def cache(self, root, appid):
        try:
            files = [d / "config" / "librarycache" / f"{appid}.json" for d in (Path(root) / "userdata").iterdir() if d.is_dir()]
        except OSError:
            return None
        files = [f for f in files if f.is_file()]
        # the account that used this PC last
        return self._read(max(files, key=_mtime), MAX_LOCALCONFIG, library_cache) if files else None

    def running(self, root):
        if sys.platform == "win32":
            try:
                import winreg

                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                    found = str(int(winreg.QueryValueEx(key, "RunningAppID")[0]))
            except (ImportError, OSError, ValueError):
                found = "0"
        else:
            found = "0"
            for path in (Path.home() / ".steam" / "registry.vdf", Path(root) / "registry.vdf"):
                if path.is_file():
                    found = self._read(path, MAX_MANIFEST, running_from_registry_vdf) or "0"
                    break
        return found if found != "0" else ""


def _json_then(text, parse):
    try:
        return parse(json.loads(text))
    except ValueError:
        return None


def _mtime(path):
    try:
        return path.stat().st_mtime
    except OSError:
        return 0


def avatar_ok(url):
    """Only Steam's own image hosts, over https: the URL comes from Steam's answer, not from the screen."""
    parts = urlsplit(url)
    return parts.scheme == "https" and (parts.hostname or "").endswith(AVATAR_HOSTS)


def store_page(found, appid):
    """What the game sheet shows of the store's answer: plain text and the addresses of Steam's own images."""
    data = (found.get(appid) or {}).get("data") if isinstance(found.get(appid), dict) else None
    if not isinstance(data, dict):
        return None
    text = lambda v: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^<>]*>", " ", str(v or "")))).strip()
    urls = [s["path_thumbnail"] for s in data.get("screenshots") or [] if isinstance(s, dict) and avatar_ok(str(s.get("path_thumbnail")))][:10]
    score = (data.get("metacritic") or {}).get("score") if isinstance(data.get("metacritic"), dict) else None
    pegi = ((data.get("ratings") or {}).get("pegi") or {}).get("rating") if isinstance(data.get("ratings"), dict) else None
    return {
        "name": text(data.get("name"))[:120],
        "text": text(data.get("short_description"))[:600],
        "genres": [text(g.get("description")) for g in data.get("genres") or [] if isinstance(g, dict)][:5],
        "released": text((data.get("release_date") or {}).get("date")) if isinstance(data.get("release_date"), dict) else "",
        "developer": text(", ".join(str(d) for d in data.get("developers") or [])[:120]),
        "score": integer(score) or None, "shots": urls, "age": details.pegi(pegi),
        "features": details.features([c.get("id") for c in data.get("categories") or [] if isinstance(c, dict)], details.STEAM_FEATURES),
    }


def open_url(url):
    if sys.platform == "win32":
        os.startfile(url)
    else:
        xdg.spawn(["open" if sys.platform == "darwin" else "xdg-open", url])


def start_program(path, args="", cwd=None):
    """Starts a program the way the PC's own launcher would: a shortcut, an .exe, a .desktop entry, a macOS app or a script."""
    path, extra = Path(path), shlex.split(args) if args else []
    folder = str(cwd) if cwd and Path(cwd).is_dir() else str(path.parent)
    if sys.platform == "win32":
        os.startfile(str(path), arguments=args, cwd=folder)
    elif sys.platform == "darwin" and path.suffix == ".app" and path.is_dir():
        xdg.spawn(["/usr/bin/open", "-a", str(path), *(["--args", *extra] if extra else [])])
    elif path.suffix == ".desktop" and path.is_file() and sys.platform != "darwin":
        entry = xdg.read_entry(str(path))
        if entry is None:
            raise OSError(str(path))
        if extra or not xdg.which("gio"):
            xdg.spawn(xdg.exec_args(entry, extra), cwd=entry.get("Path") or None)
        else:
            xdg.spawn(["gio", "launch", str(path)])
    elif path.is_file() and os.access(path, os.X_OK):
        xdg.spawn([str(path), *extra], cwd=folder)
    else:
        open_url(str(path))


def start_appx(target):
    subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{target}"])


def same_name(name):
    return re.sub(r"[^\w]+", " ", re.sub(r"[™®©]", "", name)).strip().casefold()


def merge(steam_games, others):
    """Steam's games and the others in one list, the most recently played first. A game two sources list shows once."""
    seen, out = {}, []
    for game in sorted([{**g, "source": "steam"} for g in steam_games] + others, key=lambda g: RANK[g["source"]]):
        key = same_name(game["name"])
        # a program the user added to a library is theirs to keep, whatever else has the same name
        if game["source"] != "custom":
            if key and key in seen:
                continue
            seen[key] = True
        out.append(game)
    return sorted(out, key=lambda g: (-g["last"], g["name"].casefold()))


def _asked(mine):
    """The part of a game's changes that decides which store page it gets."""
    return tuple((mine or {}).get(k, "") for k in ("name", "match"))


def _keep_photos(folder, wanted):
    """Copies the photos named into the folder and deletes the others there. Returns the names it holds."""
    folder.mkdir(parents=True, exist_ok=True)
    for name in wanted:
        mine = folder / name
        if not mine.is_file() and (found := photos.find(name)):
            mine.write_bytes(found.read_bytes())
    for path in folder.iterdir():
        if path.name not in wanted:
            path.unlink(missing_ok=True)
    return {name for name in wanted if (folder / name).is_file()}


def account_of(text):
    """("id", SteamID64) or ("vanity", name) from what the user typed: an id, a profile link or a custom name."""
    text = str(text or "").strip().rstrip("/")
    if STEAMID.fullmatch(text):
        return "id", text
    if m := re.search(r"steamcommunity\.com/profiles/(7656119\d{10})", text):
        return "id", m[1]
    if m := re.search(r"steamcommunity\.com/id/([A-Za-z0-9_-]{2,32})", text):
        return "vanity", m[1]
    if re.fullmatch(r"[A-Za-z0-9_-]{2,32}", text):
        return "vanity", text
    return None, None


class SteamError(Exception):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


class _Images:
    async def _image(self, url, key):
        if key in self.images:
            return self.images[key]
        if key[0] == "avatar" and not avatar_ok(url):
            return None
        try:
            async with self.http.get(url, allow_redirects=False) as r:
                kind = r.headers.get("Content-Type", "").split(";")[0].strip().lower()
                if r.status != 200 or kind not in ("image/jpeg", "image/png", "image/webp", "image/gif"):
                    found = None
                else:
                    data = await read_capped(r, MAX_COVER)
                    found = (data, kind) if len(data) <= MAX_COVER else None
        except BAD:
            return None
        self.images[key] = found
        while len(self.images) > 200 or sum(len(kept[0]) for kept in self.images.values() if kept) > 2 * MAX_COVER:
            self.images.pop(next(iter(self.images)))
        return found


class Games(_Images, Plugin):
    id = "games"
    name = "games.name"
    description = "games.description"
    icon = "gamepad"
    category = "games"
    keywords = ["Steam", "Epic Games", "GOG", "Xbox", "Battle.net", "EA app", "Ubisoft Connect", "Riot Client", "Rockstar Games", "itch.io", "Amazon Games", "Heroic", "Lutris", "League of Legends", "VALORANT"]
    interval = 30
    on_demand = True
    settings = [
        field("cdn", "games.covers_online", kind="bool", default=True, help="games.covers_online_help"),
        field("edit", "games.edit_games", kind="gameedit", url="/p/games", help="games.edit_games_help"),
        field("griddb", "games.griddb_key", kind="secret", help="games.griddb_key_help", when="cdn", advanced=True),
    ]
    widgets = [
        dict(type="games.library", may=["games.launch", "games.stop", "games.folder", "games.store", "games.discover_open"], needs=[], label="games.library", icon="gamepad", w=8, h=4, fields=[
            field("tap", "games.on_tap", kind="select", default="sheet", choices=[
                ["sheet", "games.show_the_game"], ["launch", "games.start_the_game"], ["none", "games.nothing"]], help="games.on_tap_help"),
            field("count", "games.games_shown", kind="range", default=12, min=1, max=60, step=1),
            field("layout", "games.layout", kind="variant", default="grid", choices=[
                ["grid", "games.layout_grid"], ["shelf", "games.layout_shelf"]]),
            field("names", "games.show_names", kind="bool", default=False),
            field("shuffle", "games.shuffle_button", kind="bool", default=False, help="games.shuffle_button_help"),
            field("show", "games.show", kind="select", default="", choices=SHOW_CHOICES, help="games.show_help"),
            field("order", "games.order", kind="select", default="", choices=[
                ["", "games.order_recent"], ["name", "games.order_name"], ["playtime", "games.order_playtime"], ["size", "games.order_size"]]),
            field("launcher", "games.launcher", kind="select", default="", help="games.launcher_help", when="mine=false", choices=[
                ["", "games.all_launchers"], *LAUNCHER_CHOICES]),
            field("mine", "games.use_my_libraries", kind="bool", default=False, help="games.use_my_libraries_help"),
            field("libraries", "games.libraries", kind="gamelibs", url="/p/games", default=[], when="mine"),
            field("games", "games.game", kind="remote", url="/p/games/games", multi=True, default=[], when="mine=false"),
        ]),
        dict(type="games.programs", may=["games.launch", "games.stop"], needs=[], label="games.program_library", icon="app", w=8, h=4, fields=[
            field("tap", "games.on_tap", kind="select", default="launch", choices=[
                ["sheet", "games.show_the_program"], ["launch", "games.start_the_program"], ["none", "games.nothing"]], help="games.on_tap_help"),
            field("count", "games.programs_shown", kind="range", default=12, min=1, max=60, step=1),
            field("layout", "games.layout", kind="variant", default="grid", choices=[
                ["grid", "games.layout_grid"], ["shelf", "games.layout_shelf"], ["dock", "games.layout_dock"]]),
            field("names", "games.show_names", kind="bool", default=True),
            field("shuffle", "games.shuffle_button", kind="bool", default=False, help="games.shuffle_programs_help"),
            field("libraries", "games.libraries", kind="gamelibs", url="/p/games", programs=True, default=[], help="games.program_libraries_help"),
        ]),
        dict(type="games.continue", may=["games.launch", "games.stop", "games.folder", "games.store"], needs=[], label="games.continue", icon="play", w=8, h=4, fields=[
            field("launcher", "games.launcher", kind="select", default="", help="games.launcher_help", choices=[["", "games.all_launchers"], *LAUNCHER_CHOICES]),
        ]),
        dict(type="games.free", may=["games.free_game"], needs=[], label="games.free_games", icon="gift", w=8, h=4, fields=[
            field("next", "games.show_next_free", kind="bool", default=True),
        ]),
        # a tap only draws a game on the screen: it starts once the person says yes, so repeated taps never start a pile of games
        dict(type="games.random", may=["games.launch"], needs=[], label="games.short_random", icon="shuffle", w=2, h=2, fields=[
            field("show", "games.among", kind="select", default="", choices=SHOW_CHOICES),
            field("launcher", "games.launcher", kind="select", default="", choices=[["", "games.all_launchers"], *LAUNCHER_CHOICES]),
        ]),
        dict(type="games.steam_store", may=["games.discover_open"], needs=[], label="games.steam_store", icon="store", w=8, h=4, fields=[
            field("list", "games.steam_list", kind="select", default="new", choices=[
                ["new", "games.steam_new"], ["top", "games.steam_top"], ["specials", "games.steam_specials"], ["coming", "games.steam_coming"]]),
            field("hide_owned", "games.hide_owned", kind="bool", default=True),
        ]),
        dict(type="games.discover", may=["games.discover_open"], needs=[], label="games.discover", icon="shuffle", w=4, h=4, fields=[]),
        dict(type="games.stats", may=[], needs=[], label="games.stats", icon="pie-chart", w=8, h=4, fields=[
            field("launcher", "games.launcher", kind="select", default="", help="games.launcher_help", choices=[["", "games.all_launchers"], *LAUNCHER_CHOICES]),
        ]),
    ]
    stream_deck_support = {"games.library": "keys", "games.programs": "keys"}

    @property
    def presets(self):
        return [preset("games.app_dock", "app", "games.programs", w=16, h=2, layout="dock", names=False, tap="launch", count=20)] + [
            button(g["name"], "gamepad", "games.launch", game=g["id"]) for g in [g for g in getattr(self, "games", []) if g["last"]][:6]]

    async def start(self):
        self.library = Library()
        self.root = None
        self.games = []
        self.how = {}
        self.found = None
        self.libraries = launchers.clean_libraries(read_json(self._libraries_file, []))
        self.overrides = overrides.clean(read_json(self._overrides_file, {}))
        self.griddb = (self.config or {}).get("griddb")
        self.running = ""
        self.images = {}
        self.store = {}
        self.pages = read_json(self._pages_file, {})
        self.pages = self.pages if isinstance(self.pages, dict) else {}
        self.asking = asyncio.Semaphore(2)
        self.saving = asyncio.Lock()
        self.editing = asyncio.Lock()
        self.offline_at = 0.0
        self.disk = read_json(self._sizes_file, {})
        self.disk = self.disk if isinstance(self.disk, dict) else {}
        self.measuring = None
        self.feats = read_json(self._features_file, {})
        self.feats = self.feats if isinstance(self.feats, dict) else {}
        self.fetching = None
        self.since = 0.0
        self.disks = []
        self.free = {}
        self.free_lock = asyncio.Lock()
        self.discovered = []
        self.discovering = asyncio.Lock()
        self.featured, self.featured_lock = {}, asyncio.Lock()
        self.free_pages = {}
        self.random_at = -math.inf
        self._publish()

    async def configure(self):
        self.images.clear()
        self.store.clear()
        # a new SteamGridDB key may find the pictures of the games kept without a cover
        if self.config.get("griddb") != getattr(self, "griddb", None):
            self.griddb = self.config.get("griddb")
            self.pages = {k: v for k, v in self.pages.items() if isinstance(v, dict) and (v.get("page") or {}).get("cover")}

    async def stop(self):
        for task in (self.measuring, self.fetching):
            if task:
                task.cancel()

    def status(self):
        if not any(self._on(s) for s in ("steam", *SOURCES[1:])):
            return self.t("games.no_launcher_on")
        return None

    def _on(self, pid):
        plugin = self.host.plugins.get(pid)
        return bool(plugin and self.host.enabled(plugin))

    def _steam(self, key):
        plugin = self.host.plugins.get("steam")
        return plugin.config.get(key) if plugin else None

    def _recent(self):
        """The games the Steam account played lately, known only while the Steam extension asks Steam's Web API."""
        return (getattr(self.host.plugins.get("steam"), "recent", None) or []) if self._on("steam") else []

    async def poll(self):
        steam = self._on("steam")
        self.root = await asyncio.to_thread(find_root, self._steam("folder") or "") if steam else None
        # the games added to Steam belong to Steam: off with it, or with its own setting
        sources = [s for s in SOURCES if self._on(s)] + (["shortcut"] if steam and self._steam("shortcuts") is not False else [])
        extra = {s: launchers.folder_list((getattr(self.host.plugins.get(s), "config", None) or {}).get("folders")) for s in sources if s != "shortcut"}
        extra["steam"] = launchers.folder_list(self._steam("libraries")) if steam else []
        was = self.running
        self.games, self.how, self.running, self.found, started = await asyncio.to_thread(self._scan, self.root, sources, extra)
        self.since = (started or (self.since if was == self.running else time.time())) if self.running else 0.0
        self._sizes()
        self._decorate()
        self.disks = await asyncio.to_thread(launchers.drives, [(f, g["size"]) for g in self.games if (f := self._folder(g["id"]))])
        self._prefetch()
        self._publish()

    def on_this_pc(self):
        """The names of the games of every launcher, on or off, the last played first."""
        library, root = Library(), find_root()
        others, _ = library.others(root, [*SOURCES, "shortcut"], [], self._covers)
        self.stores = {g["source"] for g in others} | ({"steam"} if root else set())
        return [g["name"] for g in merge(library.scan(root) if root else [], others) if g["id"] not in TOOLS | SOFTWARE]

    def _folder(self, gid):
        """The folder a game is installed in, when it has one of its own (not a program the user picked)."""
        how = self.how.get(gid)
        folder = self.library.dirs.get(gid) if how is None else None if how.get("exact") else how.get("stop")
        return folder if isinstance(folder, Path) else None

    def _decorate(self):
        """What the sheet and the filters need beyond the launcher's list: features known from the stores, and which buttons apply."""
        for g in self.games:
            known = self.feats.get(g["id"])
            g["features"] = known.get("f") or [] if isinstance(known, dict) else []
            g["folder"] = g["source"] != "custom" and self._folder(g["id"]) is not None
            g["store"] = bool(self._store_url(g["id"]))
            # what the user changed in the editor: the launcher's own name stays in "auto", so this runs twice the same
            mine = self.overrides.get(g["id"]) or {}
            auto = g.pop("auto", g["name"])
            g["name"] = mine.get("name") or auto
            if mine.get("name"):
                g["auto"] = auto
            if mine.get("cover"):
                g.pop("fit", None)
            if art := overrides.version(mine):
                g["art"] = art
            else:
                g.pop("art", None)

    def _remember(self, gid, page):
        if isinstance(page, dict) and any(g["id"] == gid for g in self.games):
            self.feats[gid] = {"at": time.time(), "f": [f for f in page.get("features") or [] if f in details.FEATURES]}

    def _prefetch(self):
        """The features of each game, asked from the stores one game per poll, so a library widget can filter by them."""
        now = time.time()
        if not self.config.get("cdn") or (self.fetching and not self.fetching.done()) or self.offline_at >= now - 60:
            return
        stale = lambda gid: not isinstance(self.feats.get(gid), dict) or now - self.feats[gid].get("at", 0) >= FEATURE_KEEP
        gid = next((g["id"] for g in self.games if g["source"] != "custom" and stale(g["id"])), None)
        if gid:
            self.fetching = asyncio.create_task(self._fetch_features(gid))

    async def _fetch_features(self, gid):
        try:
            if gid in self.how:
                page = await self._other_page(self.how[gid], "en")
            else:
                async with self.asking:
                    page = await self._store(gid, "english")
        except (*BAD, RuntimeError):
            return
        if page is None and self.offline_at >= time.time() - 60:
            return
        self._remember(gid, page or {})
        for old in [k for k in self.feats if not any(g["id"] == k for g in self.games)]:
            del self.feats[old]
        async with self.saving:
            await asyncio.to_thread(write_json, self._features_file, dict(self.feats))
        self._decorate()
        self._publish()

    def _sizes(self):
        """The size of the games whose launcher doesn't say it, measured on disk once a week, one game at a time in the background."""
        now, todo = time.time(), []
        for g in self.games:
            folder = self.how.get(g["id"], {}).get("stop")
            if g["size"] or not isinstance(folder, Path) or self.how[g["id"]].get("exact"):
                continue
            known = self.disk.get(g["id"])
            if isinstance(known, dict) and known.get("dir") == str(folder) and now - known.get("at", 0) < SIZE_KEEP:
                g["size"] = known.get("gb") or 0
            else:
                todo.append((g["id"], folder))
        if todo and (self.measuring is None or self.measuring.done()):
            self.measuring = asyncio.create_task(self._measure(todo))

    async def _measure(self, todo):
        for gid, folder in todo:
            gb = await asyncio.to_thread(launchers.folder_size, folder) if await asyncio.to_thread(folder.is_dir) else None
            self.disk[gid] = {"dir": str(folder), "at": time.time(), "gb": gb or 0}
        for old in [k for k in self.disk if not any(g["id"] == k for g in self.games)]:
            del self.disk[old]
        async with self.saving:
            await asyncio.to_thread(write_json, self._sizes_file, dict(self.disk))
        self._sizes()
        self._publish()

    # The files keep the names they had when the Steam extension held the library: nothing to move on an update.
    @property
    def _libraries_file(self):
        return self.data_dir / "steam-libraries.json"

    @property
    def _covers(self):
        return self.data_dir / "steam-covers"

    @property
    def _pages_file(self):
        return self.data_dir / "steam-pages.json"

    @property
    def _features_file(self):
        return self.data_dir / "game-features.json"

    @property
    def _sizes_file(self):
        return self.data_dir / "game-sizes.json"

    @property
    def _art(self):
        return self.data_dir / "steam-art"

    @property
    def _overrides_file(self):
        return self.data_dir / "game-overrides.json"

    @property
    def _own_art(self):
        return self.data_dir / "game-art"

    def _scan(self, root, sources, extra=None):
        extra = extra or {}
        others, how = self.library.others(root, sources, self.libraries, self._covers, extra)
        steam_games = self.library.scan(root, extra.get("steam", [])) if root is not None or extra.get("steam") else []
        games = merge(steam_games, others)
        kept = {g["id"] for g in games}
        found = {"steam" if g["source"] == "shortcut" else g["source"] for g in others if g["source"] != "custom"} | ({"steam"} if steam_games else set())
        how = {k: v for k, v in how.items() if k in kept}
        steam_running = self.library.running(root) if root is not None else ""
        if steam_running in TOOLS | SOFTWARE:
            steam_running = ""
        targets = {gid: (h["stop"], bool(h.get("exact"))) for gid, h in how.items() if isinstance(h.get("stop"), Path) and not h.get("process")}
        targets.update({gid: (d, False) for gid, d in self.library.dirs.items() if gid in kept - SOFTWARE and isinstance(d, Path)})
        try:
            started = launchers.find_running(targets)
        except (OSError, psutil.Error):
            started = {}
        running = steam_running or max(started, key=started.get, default="")
        return games, how, running, found, started.get(running)

    def _publish(self):
        names = {**{g["id"]: g["name"] for g in self._recent()}, **{g["id"]: g["name"] for g in self.games}}
        self.publish({
            "games": len(self.games), "running": names.get(self.running) or self.running, "running_id": self.running,
            "playing": bool(self.running), "last_game": self.games[0]["name"] if self.games and self.games[0]["last"] else "",
            "running_since": int(self.since) if self.running else 0,
        })
        self.publish(self.disks, part="disks")
        self.publish(self.games, part="library")
        self.publish([{"id": lib["id"], "name": lib["name"], "sources": lib["sources"], "hidden": lib["hidden"],
                       "programs": [f"custom:{p['id']}" for p in lib["programs"]]} for lib in self.libraries], part="libraries")

    def routes(self):
        return [("GET", "games", self._games_route), ("GET", "cover", self._cover), ("GET", "details", self._details),
                ("GET", "libraries", self._libraries_route), ("POST", "libraries", self._save_libraries), ("GET", "free", self._free_route),
                ("GET", "free_details", self._free_details), ("GET", "discover", self._discover),
                ("GET", "steam_list", self._steam_list), ("GET", "overrides", self._overrides_route), ("POST", "overrides", self._save_overrides),
                ("GET", "steam_search", self._steam_search)]

    async def _discover(self, req):
        """A few random Steam games of a genre, for "What should I play tonight?": a random page of Steam's top sellers with those
        tags, then each game's store page. Only when the user allows asking stores."""
        genre, mode = str(req.query.get("genre") or ""), str(req.query.get("mode") or "")
        count = max(1, min(5, integer(req.query.get("count")) or 3))
        lang = str(req.query.get("lang") or "en")[:2]
        if not self.config.get("cdn"):
            return web.json_response([])
        # one draw at a time: each asks Steam many times, and a pile of them would hold up every other store page
        if self.discovering.locked():
            raise web.HTTPTooManyRequests()
        async with self.discovering:
            return web.json_response(await self._draw(genre, mode, count, lang))

    async def _draw(self, genre, mode, count, lang):
        tags = ",".join(str(t) for t in (details.DISCOVER_GENRES.get(genre), details.DISCOVER_MODES.get(mode)) if t)
        language, cc = STORE_LANGUAGE.get(lang, "english"), details.MARKETS.get(lang, "US")
        url = lambda start: details.STEAM_DISCOVER.format(start=start, tags=tags, cc=cc, language=language)
        async with self.asking:
            ids = details.steam_ids(await self._json(url(secrets.choice(range(0, 500, 50))))) or details.steam_ids(await self._json(url(0)))
        owned = {g["id"] for g in self.games}
        ids = [i for i in ids if i not in owned]
        picked, out = [], []
        for appid in secrets.SystemRandom().sample(ids, min(len(ids), count * 3)):
            if len(out) == count:
                break
            async with self.asking:
                page = await self._store(appid, language)
            if page and page.get("text"):
                picked.append(appid)
                out.append({"id": appid, **{k: v for k, v in page.items() if v and k != "achievements"}})
        self._suggest(picked)
        return out

    async def _steam_list(self, req):
        """New releases, top sellers, deals or coming soon on Steam: one store front request covers all four, asked at most every
        half hour, only when the user allows asking stores."""
        lang = str(req.query.get("lang") or "en")[:2]
        lang = lang if lang in details.MARKETS else "en"
        which = str(req.query.get("list") or "new")
        if which not in details.STEAM_LISTS or not self.config.get("cdn"):
            return web.json_response([])
        async with self.featured_lock:
            at, lists = self.featured.get(lang, (0, None))
            if lists is None or time.time() - at >= LIST_KEEP:
                found = await self._json(details.STEAM_FEATURED.format(cc=details.MARKETS[lang], language=STORE_LANGUAGE.get(lang, "english")))
                lists = details.steam_featured(found) if found else lists or {}
                self.featured[lang] = (time.time() if found else time.time() - LIST_KEEP + 300, lists)
        owned = {g["id"] for g in self.games}
        return web.json_response([{**g, "owned": g["id"] in owned} for g in lists.get(which, [])])

    def _suggest(self, appids):
        self.discovered = ([a for a in self.discovered if a not in appids] + appids)[-60:]

    def _suggested(self, appid):
        """A game DashHub itself just showed from Steam's store: a draw or one of the store front lists."""
        return appid in self.discovered or any(appid == g["id"] for _, lists in self.featured.values() for games in lists.values() for g in games)

    async def _free_details(self, req):
        """The sheet of a game Epic gives away: Epic's feed says little, so Steam's store page for the same name fills it in."""
        lang = str(req.query.get("lang") or "en")[:2]
        lang = lang if lang in details.MARKETS else "en"
        games = await self._free_games(lang)
        index = integer(req.query.get("index"))
        if not 0 <= index < len(games) or not self.config.get("cdn"):
            return web.json_response({})
        game = games[index]
        key, asked = (lang, game["title"]), time.time()
        async with self.asking:
            page = self.free_pages.get(key)
            if page is None:
                page = details.epic_content_page(await self._json(details.EPIC_CONTENT.format(locale=self._epic_locale(lang), slug=game["slug"]))) \
                    if game["slug"] else None
                page = await self._fill(page, game["title"], lang)
                # kept until the feed is asked again, unless a store didn't answer
                if page or self.offline_at < asked:
                    self.free_pages[key] = page or {}
        return web.json_response({k: v for k, v in (page or {}).items() if v and k not in ("cover", "wide", "store")})

    async def _free_games(self, lang):
        """The games Epic gives away now and next, asked at most once an hour, only when the user allows asking stores."""
        lang = lang if lang in details.MARKETS else "en"
        async with self.free_lock:
            return await self._free_games_now(lang)

    async def _free_games_now(self, lang):
        at, games = self.free.get(lang, (0, None))
        if games is None or time.time() - at >= FREE_KEEP:
            if not self.config.get("cdn"):
                return []
            country = details.MARKETS[lang]
            found = await self._json(details.EPIC_FREE.format(locale=lang, country=country))
            games = details.epic_free(found, lang) if found else games or []
            self.free_pages.clear()
            self.free[lang] = (time.time() if found else time.time() - FREE_KEEP + 300, games)
        return games

    async def _free_route(self, req):
        lang = str(req.query.get("lang") or "en")[:2]
        return web.json_response([{k: v for k, v in g.items() if k != "slug"} | {"page": bool(g["slug"])} for g in await self._free_games(lang)])

    async def _libraries_route(self, req):
        # a program's path is only for the editor on this PC
        if req["role"] != "admin":
            raise web.HTTPForbidden()
        return web.json_response({"libraries": self.libraries, "games": self.games})

    async def _save_libraries(self, req):
        if req["role"] != "admin":
            raise web.HTTPForbidden()
        try:
            body = await req.json()
        except ValueError:
            raise web.HTTPBadRequest() from None
        await self._set_libraries(body.get("libraries") if isinstance(body, dict) else None)
        return web.json_response({"libraries": self.libraries, "games": self.games})

    async def _set_libraries(self, raw):
        libraries = launchers.clean_libraries(raw)
        await asyncio.to_thread(self._keep_covers, libraries)
        await asyncio.to_thread(write_json, self._libraries_file, libraries)
        self.libraries = libraries
        await self.poll()

    async def library_for(self, name, programs):
        """The library that holds just these programs, made the first time: the dock of a page from the catalogue asks for it."""
        paths = [p["path"] for p in programs]
        same = lambda: next((lib["id"] for lib in self.libraries if not lib["hidden"] and [p["path"] for p in lib["programs"]] == paths), None)
        if not same():
            await self._set_libraries([*self.libraries, {"name": name, "programs": programs}])
        return same()

    def _keep_covers(self, libraries):
        _keep_photos(self._covers, {p["cover"] for lib in libraries for p in lib["programs"] if p["cover"]})
        for lib in libraries:
            for p in lib["programs"]:
                if p["cover"] and not (self._covers / p["cover"]).is_file():
                    p["cover"] = ""

    async def _overrides_route(self, req):
        if req["role"] != "admin":
            raise web.HTTPForbidden()
        return web.json_response(self._overrides_view())

    def _overrides_view(self):
        games = sorted(self.games, key=lambda g: g.get("auto", g["name"]).casefold())
        return {"overrides": self.overrides, "online": bool(self.config.get("cdn")),
                "games": [{"id": g["id"], "name": g.get("auto", g["name"]), "source": g["source"], **{k: g[k] for k in ("fit", "art") if g.get(k)}}
                          for g in games]}

    async def _save_overrides(self, req):
        if req["role"] != "admin":
            raise web.HTTPForbidden()
        try:
            body = await req.json()
        except ValueError:
            raise web.HTTPBadRequest() from None
        # a body without them is a mistake, not a wish to lose every change
        if not isinstance(body, dict) or not isinstance(body.get("overrides"), dict):
            raise web.HTTPBadRequest()
        async with self.editing:
            was = self.overrides
            # only the games changed are sent, null for one put back to automatic: another open editor keeps its own changes
            mine = overrides.clean({**was, **body["overrides"]})
            mine = await asyncio.to_thread(self._keep_overrides, mine, was)
            await asyncio.to_thread(write_json, self._overrides_file, mine)
            self.overrides = mine
            await asyncio.to_thread(_keep_photos, self._own_art, overrides.images(mine))
            # a new name or Steam match finds another store page
            moved = {gid for gid in set(was) | set(mine) if _asked(was.get(gid)) != _asked(mine.get(gid))}
            for key in [k for k in self.pages if k.split("|")[0] in moved]:
                del self.pages[key]
            async with self.saving:
                await asyncio.to_thread(write_json, self._pages_file, dict(self.pages))
        await self.poll()
        return web.json_response(self._overrides_view())

    def _keep_overrides(self, mine, was):
        """The pictures uploaded for a game are DashHub's photos, which go once no page uses them: the library keeps its own copy.
        Those of the changes still on disk stay until the new ones are written."""
        kept = _keep_photos(self._own_art, overrides.images(mine) | overrides.images(was))
        mine = {gid: {k: v for k, v in game.items() if k not in overrides.IMAGES or v in kept} for gid, game in mine.items()}
        return {gid: game for gid, game in mine.items() if game}

    async def _steam_search(self, req):
        """The Steam games of a name, for the editor to pick the one a game really is. An app id or a store link finds that one game."""
        if req["role"] != "admin":
            raise web.HTTPForbidden()
        query = " ".join(str(req.query.get("q") or "").split())[:100]
        language = STORE_LANGUAGE.get(str(req.query.get("lang") or "")[:2], "english")
        if not query or not self.config.get("cdn"):
            return web.json_response([])
        if m := re.fullmatch(r"(?:https?://store\.steampowered\.com/app/)?([1-9]\d{0,9})(?:/\S*)?", query):
            async with self.asking:
                page = await self._store(m[1], language)
            found = [{"value": m[1], "label": page["name"]}] if page and page.get("name") else []
        else:
            async with self.asking:
                found = details.steam_choices(await self._json(details.steam_search_url(query, language)))
        # the editor previews the pictures and the text of the one picked before it is saved
        self._suggest([c["value"] for c in found])
        return web.json_response(found)

    async def _games_route(self, req):
        mixed = len({g["source"] for g in self.games}) > 1
        return web.json_response([{"value": g["id"], "label": g["name"], "icon": "gamepad",
                                   **({"group": self.t(f"games.source_{g['source']}")} if mixed else {})}
                                  for g in sorted(self.games, key=lambda g: (RANK[g["source"]], g["name"].casefold()))])

    async def _cover(self, req):
        appid = str(req.query.get("id") or "")
        kind = next((k for k in ("wide", "logo", "icon") if req.query.get(k)), "cover")
        if not req.query.get("auto") and (mine := await self._picked_art(appid, kind)):
            return mine
        if req.query.get("wide"):
            return await self._wide(appid)
        if req.query.get("logo"):
            return await self._logo(appid)
        if req.query.get("icon"):
            return await self._program_icon((self.how.get(appid) or {}).get("icon"))
        if req.query.get("free") is not None:
            return await self._free_art(req)
        if appid in self.how:
            return await self._other_cover(self.how[appid], (self.overrides.get(appid) or {}).get("match", "").isdigit())
        # only an installed game, one the account played lately or one just suggested: the route can't read anything else
        if not is_appid(appid) or not (self._suggested(appid) or any(g["id"] == appid for g in self.games + self._recent())):
            raise web.HTTPNotFound()
        headers = {"Cache-Control": "private, max-age=86400"}
        if self.root is not None:
            path = await asyncio.to_thread(find_cover, self.root, appid)
            if path:
                return web.Response(body=await asyncio.to_thread(path.read_bytes), content_type="image/jpeg", headers=headers)
        if self.config.get("cdn"):
            body = await self._image(CDN.format(appid=appid), ("cdn", appid))
            if body:
                return web.Response(body=body[0], content_type=body[1], headers=headers)
        if self.root is not None:
            path = await asyncio.to_thread(find_cover, self.root, appid, WIDE_NAMES)
            if path:
                return web.Response(body=await asyncio.to_thread(path.read_bytes), content_type="image/jpeg", headers=headers)
        raise web.HTTPNotFound()

    async def _picked_art(self, gid, kind):
        """A picture the user uploaded for the game in the editor. A program shown as a logo shows its icon as its cover."""
        mine = self.overrides.get(gid) or {}
        logo = kind == "cover" and any(g["id"] == gid and g.get("fit") == "logo" for g in self.games)
        name = mine.get(kind) or (mine.get("icon") if logo else None)
        path = self._own_art / name if name else None
        if not path or not await asyncio.to_thread(inside, self._own_art, path):
            return None
        return web.Response(body=await asyncio.to_thread(path.read_bytes), content_type=launchers.image_type(path),
                            headers={"Cache-Control": "private, max-age=86400"})

    async def _logo(self, gid):
        """The game's title drawn as a logo, to lay over its wide picture: Steam's own, also for a game matched to Steam."""
        headers = {"Cache-Control": "private, max-age=86400"}
        body = None
        if gid in self.how:
            found = await self._other_page(self.how[gid], "en")
            body = await self._cached_art(found["logo"]) if found and found.get("logo") else None
        elif is_appid(gid) and (self._suggested(gid) or any(g["id"] == gid for g in self.games)):
            path = await asyncio.to_thread(find_cover, self.root, gid, LOGO_NAMES) if self.root is not None else None
            if path:
                return web.Response(body=await asyncio.to_thread(path.read_bytes), content_type="image/png", headers=headers)
            body = await self._image(LOGO.format(appid=gid), ("logo", gid)) if self.config.get("cdn") else None
        if not body:
            raise web.HTTPNotFound()
        return web.Response(body=body[0], content_type=body[1], headers=headers)

    async def _wide(self, gid):
        """A wide picture of the game for the Continue widget: the store's hero art, Steam's own when Steam has the game."""
        headers = {"Cache-Control": "private, max-age=86400"}
        if gid in self.how:
            found = await self._other_page(self.how[gid], "en")
            url = (found or {}).get("wide")
            body = await self._cached_art(url) if url else None
            # Steam keeps the hero picture of some games under another address, the header is there for all
            if not body and url and (m := re.search(r"/steam/apps/(\d+)/library_hero", url)):
                body = await self._cached_art(HEADER.format(appid=m[1]))
            if body:
                return web.Response(body=body[0], content_type=body[1], headers=headers)
            raise web.HTTPNotFound()
        if not is_appid(gid) or not (self._suggested(gid) or any(g["id"] == gid for g in self.games + self._recent())):
            raise web.HTTPNotFound()
        for names, online in ((HERO_NAMES, True), (WIDE_NAMES, False)):
            path = await asyncio.to_thread(find_cover, self.root, gid, names) if self.root is not None else None
            if path:
                return web.Response(body=await asyncio.to_thread(path.read_bytes), content_type="image/jpeg", headers=headers)
            if online and self.config.get("cdn"):
                body = await self._image(HERO.format(appid=gid), ("hero", gid))
                if body:
                    return web.Response(body=body[0], content_type=body[1], headers=headers)
        body = await self._image(HEADER.format(appid=gid), ("header", gid)) if self.config.get("cdn") else None
        if not body:
            raise web.HTTPNotFound()
        return web.Response(body=body[0], content_type=body[1], headers=headers)

    async def _free_art(self, req):
        """The picture of a game Epic gives away, only one its feed named."""
        lang, index, kind = str(req.query.get("lang") or "en")[:2], integer(req.query.get("free")), "wide" if req.query.get("tall") is None else "tall"
        games = await self._free_games(lang)
        url = games[index].get(kind) if 0 <= index < len(games) else None
        body = await self._cached_art(url) if url else None
        if not body:
            raise web.HTTPNotFound()
        return web.Response(body=body[0], content_type=body[1], headers={"Cache-Control": "private, max-age=3600"})

    def _store_url(self, gid):
        """The store page of an installed game, built only from what this PC's files and the stores' checked answers say."""
        if is_appid(gid):
            return f"steam://store/{gid}"
        how = self.how.get(gid) or {}
        if how.get("family"):
            return f"ms-windows-store://pdp/?PFN={quote(how['family'], safe='._')}"
        if slug := self._epic_slug(how):
            return f"https://store.epicgames.com/p/{slug}"
        known = next((v["page"] for k, v in self.pages.items() if k.startswith(gid + "|") and isinstance(v, dict) and isinstance(v.get("page"), dict)), None)
        return details.store_ok(known.get("store")) if known else None

    async def _other_page(self, how, lang):
        """A store page for a game Steam doesn't sell: from the launcher's own catalog on this PC first, then, when the user
        allows asking stores, from GOG, Microsoft or Steam. Kept on disk, so it still shows offline."""
        gid = next((k for k, v in self.how.items() if v is how), None)
        if gid is None or not any(g["id"] == gid for g in self.games):
            return None
        lang = lang if lang in details.MARKETS else "en"
        # the version drops the pages cached before the tolerant name match, the wide picture and the logo
        key = f"{gid}|{lang}|4"
        known = self.pages.get(key)
        now = time.time()
        if isinstance(known, dict) and now - known.get("at", 0) < known.get("keep", PAGE_KEEP if known.get("page") else MISS_KEEP):
            return known.get("page")
        found = await asyncio.to_thread(self._local_page, how)
        keep = PAGE_KEEP if found else MISS_KEEP
        # a store fills in what the launcher's catalog lacks: Epic's has no genres and often no screenshots
        asked = _asked(self.overrides.get(gid))
        matched = asked[1].isdigit()
        if self.config.get("cdn") and (matched or not (found and all(found.get(k) for k in ("text", "shots", "released", "genres")))):
            async with self.asking:
                online = await self._online_page(gid, how, lang, asked)
            if online:
                feats = set(online.get("features") or []) | set((found or {}).get("features") or [])
                first, rest = (online, found or {}) if matched else (found or {}, online)
                found = {**rest, **{k: v for k, v in first.items() if v}, "features": [f for f in details.FEATURES if f in feats]}
            if self.offline_at >= now:
                # a store that didn't answer is asked again tomorrow, not in a month
                keep = MISS_KEEP
        elif not self.config.get("cdn") and not found:
            return known.get("page") if isinstance(known, dict) else None
        if _asked(self.overrides.get(gid)) != asked:
            return found
        self.pages[key] = {"at": now, "page": found, "keep": keep}
        if len(self.pages) > MAX_PAGES:
            for old in sorted(self.pages, key=lambda k: self.pages[k].get("at", 0))[:len(self.pages) - MAX_PAGES]:
                del self.pages[old]
        async with self.saving:
            await asyncio.to_thread(write_json, self._pages_file, dict(self.pages))
        return found

    def _local_page(self, how):
        if how.get("legendary"):
            return self.library._read(Path(how["legendary"]), MAX_LOCALCONFIG, lambda text: _json_then(text, details.epic_page))
        ids = {h["catalog"] for h in (how, *self.how.values()) if h.get("catalog")}
        if how.get("eglv2"):
            items = self.library._read(Path(how["eglv2"]), MAX_EGL_CATALOG, launchers.eglv2_catalog, only=ids) or {}
            item = items.get(how["catalog"])
            prod = Path(how["eglv2"]).parent
            slugs = self.library._read(prod / "product-mapping-cache.json", MAX_EGL_CATALOG, details.epic_slugs) or {}
            arts = self.library._read(prod / "product-art-cache.json", MAX_EGL_CATALOG, details.epic_arts) or {}
            return details.epic_page(item, arts.get(slugs.get(how.get("namespace"))) or arts.get(details.slug((item or {}).get("title"))))
        if how.get("catalog"):
            for cache in launchers.epic_catalog_files():
                items = self.library._read(cache, MAX_EGL_CATALOG, details.epic_catcache, binary=True, only=ids) or {}
                if how["catalog"] in items:
                    return details.epic_page(items[how["catalog"]])
        return None

    async def _online_page(self, gid, how, lang, asked):
        language = STORE_LANGUAGE.get(lang, "english")
        locale = f"{lang}-{details.MARKETS.get(lang, 'US')}"
        found = []
        if how.get("gog_id"):
            product = await self._json(details.GOG_PRODUCT.format(id=how["gog_id"], locale=locale))
            game = await self._json(details.GOG_GAME.format(id=how["gog_id"], locale=locale))
            stars = await self._json(details.GOG_RATING.format(id=how["gog_id"]))
            found.append(details.gog_page(product, game, stars))
        if how.get("family"):
            xbox = await self._json(details.XBOX.format(family=quote(how["family"]), market=details.MARKETS.get(lang, "US"), language=locale.lower()))
            found.append(details.xbox_page(xbox))
        if slug := self._epic_slug(how):
            found.append(details.epic_content_page(await self._json(details.EPIC_CONTENT.format(locale=self._epic_locale(lang), slug=slug))))
        game = next((g for g in self.games if g["id"] == gid), {"name": ""})
        nickname, match = asked
        auto = game.get("auto") or game["name"]
        name = nickname or auto
        page = await self._fill(details.merge(found), name, lang, match)
        # a nickname no store knows: the launcher's own name finds the game
        if name != auto and not (page or {}).get("cover"):
            name = auto
            page = await self._fill(page, name, lang, match)
        if name and not (page or {}).get("cover") and (art := await self._griddb(name)):
            page = details.merge([page, art])
        return page

    async def _griddb(self, name):
        """A cover, a wide picture and a logo from SteamGridDB for a game no store sells under its name, with the user's own key."""
        key = str(self.config.get("griddb") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9]{16,64}", key):
            return None
        auth = {"Authorization": f"Bearer {key}"}
        found = await self._json(f"{details.GRIDDB}/search/autocomplete/{quote(name[:100], safe='')}", auth)
        if not (game := details.griddb_match(found, name)):
            return None
        art = {k: details.griddb_url(await self._json(details.GRIDDB + path.format(id=game), auth)) for k, path in details.GRIDDB_ART.items()}
        return {**details.page(cover=art["cover"], wide=art["wide"]), "logo": art["logo"]} if any(art.values()) else None

    async def _fill(self, page, name, lang, match=""):
        """What the game's own store left out, from Steam when it sells the same name, then its text from Wikipedia. match is the
        Steam game the user picked in the editor, which then comes first, or "none" for a game Steam doesn't sell."""
        language = STORE_LANGUAGE.get(lang, "english")
        if match.isdigit() or (name and match != "none" and not (page and page.get("text") and page.get("genres"))):
            appid = match if match.isdigit() else details.steam_match(await self._json(details.steam_search_url(name, language)), name)
            store = await self._store(appid, language) if appid else None
            # the pictures of a game the user picked don't need its store page, which Steam may refuse for a while
            if store or match.isdigit():
                steam = {**details.page(), **(store or {}), "cover": CDN.format(appid=appid), "wide": HERO.format(appid=appid), "logo": LOGO.format(appid=appid)}
                page = details.merge([steam, page] if match else [page, steam])
        if name and not (page or {}).get("text"):
            text = details.wiki_text(await self._json(details.wiki_url(name, lang)), lang if lang in details.WIKI_GAME else "en")
            if text:
                page = {**(page or details.page()), "text": text, "source": "wikipedia"}
        return page

    @staticmethod
    def _epic_locale(lang):
        return lang if lang in details.MARKETS and lang != "en" else "en-US"

    def _epic_slug(self, how):
        """The Epic store slug of a game the rebuilt Epic launcher installed, from its own mapping of namespaces."""
        if not (how.get("namespace") and how.get("eglv2")):
            return None
        slugs = self.library._read(Path(how["eglv2"]).parent / "product-mapping-cache.json", MAX_EGL_CATALOG, details.epic_slugs) or {}
        slug = slugs.get(how["namespace"])
        return slug if isinstance(slug, str) and details.SLUG.fullmatch(slug) else None

    async def _json(self, url, headers=None):
        try:
            async with self.http.get(url, headers=headers, allow_redirects=False) as r:
                data = await read_capped(r, MAX_STORE) if r.status == 200 else b""
                if r.status == 429 or r.status >= 500:
                    self.offline_at = time.time()
            return json.loads(data) if 0 < len(data) <= MAX_STORE else None
        except BAD:
            self.offline_at = time.time()
            return None

    async def _cached_art(self, url):
        """A cover found online, kept on disk once fetched."""
        # the prefix drops the covers cut short before read_capped
        file = self._art / hashlib.sha1(f"2|{url}".encode()).hexdigest()
        try:
            data = await asyncio.to_thread(file.read_bytes)
            return data, "image/png" if data.startswith(b"\x89PNG") else "image/webp" if data[8:12] == b"WEBP" else "image/jpeg"
        except OSError:
            pass
        if not self.config.get("cdn") or not details.image_ok(url):
            return None
        found = await self._image(url, ("art", url))
        if found:
            await asyncio.to_thread(self._keep_art, file, found[0])
            self.images.pop(("art", url), None)
        return found

    def _keep_art(self, file, data):
        self._art.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
        kept = sorted(self._art.iterdir(), key=_mtime)
        for old in kept[:max(0, len(kept) - MAX_ART)]:
            old.unlink(missing_ok=True)

    async def _other_cover(self, how, matched=False):
        headers = {"Cache-Control": "private, max-age=3600"}

        async def online():
            found = await self._other_page(how, "en")
            return await self._cached_art(found["cover"]) if found and found.get("cover") else None

        # a store poster beats a square logo from the game's files, and the Steam game the user picked beats both
        if (matched or how.get("fit") == "logo") and self.config.get("cdn") and (body := await online()):
            return web.Response(body=body[0], content_type=body[1], headers=headers)
        path, base = how.get("cover"), how.get("cover_base")
        # only the picture the game's own files or the user's settings name, inside the folder it came from
        if path and base and launchers.image_type(path) and await asyncio.to_thread(inside, base, path):
            try:
                if 0 < path.stat().st_size <= MAX_COVER:
                    return web.Response(body=await asyncio.to_thread(path.read_bytes), content_type=launchers.image_type(path), headers=headers)
            except OSError:
                pass
        if not matched and how.get("fit") != "logo" and (body := await online()):
            return web.Response(body=body[0], content_type=body[1], headers=headers)
        return await self._program_icon(how.get("icon"))

    async def _program_icon(self, program):
        from dashhub.platform.apps import app_icon

        data = await asyncio.to_thread(app_icon, *program) if program else None
        if not data:
            raise web.HTTPNotFound()
        kind = "image/svg+xml" if b"<svg" in data[:2048] else "image/jpeg" if data[:3] == b"\xff\xd8\xff" else "image/png"
        return web.Response(body=data, content_type=kind, headers={"Cache-Control": "private, max-age=3600"})

    async def _page(self, req):
        """The store page of an installed game, only when the user allowed asking Steam: it sees which game is asked for."""
        appid = str(req.query.get("id") or "")
        if not is_appid(appid) or not (self._suggested(appid) or any(g["id"] == appid for g in self.games + self._recent())):
            raise web.HTTPNotFound()
        if not self.config.get("cdn"):
            return None
        return await self._store(appid, STORE_LANGUAGE.get(str(req.query.get("lang") or ""), "english"))

    async def _store(self, appid, language):
        key = (appid, language)
        if key not in self.store:
            try:
                async with self.http.get(STORE, params={"appids": appid, "l": language}, allow_redirects=False) as r:
                    data = await read_capped(r, MAX_STORE) if r.status == 200 else b""
                    if r.status != 200:
                        self.offline_at = time.time()
                page = store_page(json.loads(data), appid) if 0 < len(data) <= MAX_STORE else None
            except BAD:
                self.offline_at = time.time()
                page = None
            if page is None:
                return None
            if len(self.store) >= 100:
                self.store.pop(next(iter(self.store)))
            self.store[key] = page
        return self.store[key]

    async def _details(self, req):
        gid = str(req.query.get("id") or "")
        if gid in self.how:
            found = dict(await self._other_page(self.how[gid], str(req.query.get("lang") or "en")[:2]) or {})
            self._remember(gid, found)
            for key in ("cover", "wide", "store", "logo"):
                found.pop(key, None)
            name = next((g["name"] for g in self.games if g["id"] == gid), "")
            if details.same_name(found.get("text")) == details.same_name(name):
                found.pop("text", None)
            if not self.config.get("cdn"):
                found["shots"] = []
            return web.json_response(self._personal(gid, {k: v for k, v in found.items() if v}, req))
        if not is_appid(gid):
            return web.json_response({})
        store = await self._page(req)
        local = await asyncio.to_thread(self.library.cache, self.root, req.query["id"]) if self.root else None
        page = {**(local or {}), **{k: v for k, v in (store or {}).items() if v}}
        if store:
            self._remember(gid, store)
        if not self.config.get("cdn") and "achievements" in page:
            page["achievements"] = {**page["achievements"], "list": [{**a, "image": None} for a in page["achievements"]["list"]]}
        return web.json_response(self._personal(gid, page, req))

    def _personal(self, gid, page, req):
        """The description and tags the user wrote in the editor in place of the store's, and their own rating and note. raw is
        the store's page alone, for the editor to show what a field falls back to."""
        mine = {} if req.query.get("raw") else self.overrides.get(gid) or {}
        if mine.get("text"):
            page = {**page, "text": mine["text"]}
            page.pop("source", None)
        if mine.get("tags"):
            page = {**page, "genres": mine["tags"]}
        return {**page, **{k: mine[k] for k in ("stars", "note") if mine.get(k)}}

    @action("launch", "games.start_a_game", icon="gamepad", short="games.short_play", fields=[
        field("game", "games.game", kind="remote", url="/p/games/games", custom=True, help="games.game_help"),
    ])
    async def launch(self, game=""):
        match = await self._installed(game)
        how = self.how.get(match["id"])
        if how is not None:
            await self._launch_other(how)
            return
        # the URL is built from the manifest's own number, never from the request's text
        url = f"steam://rungameid/{int(match['id'])}"
        try:
            await asyncio.to_thread(open_url, url)
        except (OSError, RuntimeError):
            raise RuntimeError(self.t("games.steam_did_not_start")) from None
        self.refresh()
        # Steam marks the game as running a few seconds after it starts
        asyncio.get_running_loop().call_later(10, self.refresh)

    async def _launch_other(self, how):
        """Only what this PC's files or the user's settings say for that game: nothing from the request but its id."""
        try:
            if how.get("url"):
                await asyncio.to_thread(open_url, how["url"])
            elif how.get("appx"):
                await asyncio.to_thread(start_appx, how["appx"])
            elif how.get("gog"):
                found = await asyncio.to_thread(launchers.gog_launch, how["gog"])
                if not found or not found[0].exists():
                    raise RuntimeError(self.t("games.program_missing"))
                await asyncio.to_thread(start_program, *found)
            elif how.get("program"):
                if not how["program"].exists():
                    raise RuntimeError(self.t("games.program_missing"))
                await asyncio.to_thread(start_program, how["program"], how.get("args", ""), how["program"].parent)
        except (OSError, ValueError):
            raise RuntimeError(self.t("games.game_did_not_start")) from None

    @action("stop", "games.stop_a_game", icon="stop", short="games.short_stop", fields=[
        field("game", "games.game", kind="remote", url="/p/games/games", custom=True, help="games.game_help"),
    ])
    async def end_game(self, game=""):
        match = await self._installed(game)
        how = self.how.get(match["id"])
        folder = how.get("stop") if how is not None else self.library.dirs.get(match["id"])
        exact = bool(how and how.get("exact"))
        if how and how.get("process"):
            if not await asyncio.to_thread(stop_named, how["process"]):
                raise RuntimeError(self.t("games.game_not_running"))
        # a drive root as a game's folder would end every program on that drive
        elif not folder or (not exact and Path(folder).parent == Path(folder)) or not await asyncio.to_thread(stop_game, folder, exact):
            raise RuntimeError(self.t("games.game_not_running"))
        asyncio.get_running_loop().call_later(3, self.refresh)

    @action("store", "games.open_store_page", icon="store", short="games.short_store", fields=[
        field("game", "games.game", kind="remote", url="/p/games/games", custom=True, help="games.game_help"),
    ])
    async def open_store(self, game=""):
        url = self._store_url((await self._installed(game))["id"])
        if not url:
            raise RuntimeError(self.t("games.no_store_page"))
        try:
            await asyncio.to_thread(open_url, url)
        except (OSError, RuntimeError):
            raise RuntimeError(self.t("games.page_did_not_open")) from None

    @action("folder", "games.open_game_folder", icon="folder", short="games.short_folder", fields=[
        field("game", "games.game", kind="remote", url="/p/games/games", custom=True, help="games.game_help"),
    ])
    async def open_folder(self, game=""):
        folder = self._folder((await self._installed(game))["id"])
        if folder is None or not folder.is_absolute() or not await asyncio.to_thread(folder.is_dir):
            raise RuntimeError(self.t("games.no_game_folder"))
        try:
            # without the ending separator, Windows runs a Hades.exe or Hades.bat that sits next to the folder Hades
            await asyncio.to_thread(open_url, os.path.join(folder, ""))
        except (OSError, RuntimeError):
            raise RuntimeError(self.t("games.page_did_not_open")) from None

    @action("random", "games.play_a_random_game", icon="shuffle", fields=[
        field("show", "games.among", kind="select", default="", choices=SHOW_CHOICES),
        field("launcher", "games.launcher", kind="select", default="", choices=[["", "games.all_launchers"], *LAUNCHER_CHOICES]),
    ])
    async def random_game(self, show="", launcher=""):
        # presses repeated while the first game loads would start one more game each
        if time.monotonic() - self.random_at < RANDOM_PAUSE:
            return
        # stamped before the first await, or presses that arrive while the library loads each start a game
        self.random_at = time.monotonic()
        if not self.games:
            await self.poll()
        games = [g for g in launchers.arrange(self.games, str(show or "")) if g["source"] != "custom" and g["state"] == "ready"
                 and (not launcher or g["source"] == launcher)]
        if not games:
            self.random_at = -math.inf
            raise RuntimeError(self.t("games.no_game_to_pick"))
        await self.launch(secrets.choice(games)["id"])

    @action("free_game", "games.open_free_game", icon="gift", hidden=True, fields=[
        field("index", "games.free_games", kind="number"), field("lang", "games.free_games")])
    async def open_free(self, index=0, lang="en"):
        """Only a store page Epic's own feed named, by its place in the list: never an address from the request."""
        games = await self._free_games(str(lang or "en")[:2])
        index = integer(index)
        slug = games[index]["slug"] if 0 <= index < len(games) else None
        if not slug or not details.SLUG.fullmatch(slug):
            raise RuntimeError(self.t("games.no_store_page"))
        try:
            await asyncio.to_thread(open_url, details.EPIC_STORE.format(lang=lang if lang in details.MARKETS else "en", slug=slug))
        except (OSError, RuntimeError):
            raise RuntimeError(self.t("games.page_did_not_open")) from None

    @action("discover_open", "games.open_suggested_game", icon="store", hidden=True, fields=[field("appid", "games.game")])
    async def open_suggested(self, appid=""):
        """Only a game the Steam suggestions just named: steam://store/ with its number."""
        appid = str(appid or "")
        if not is_appid(appid) or not self._suggested(appid):
            raise RuntimeError(self.t("games.no_store_page"))
        try:
            await asyncio.to_thread(open_url, f"steam://store/{appid}")
        except (OSError, RuntimeError):
            raise RuntimeError(self.t("games.page_did_not_open")) from None

    async def _installed(self, game):
        wanted = str(game or "").strip()
        if not self.games:
            await self.poll()
        match = next((g for g in self.games if g["id"] == wanted), None) or \
            next((g for g in self.games if wanted and wanted.casefold() in (g["name"].casefold(), g.get("auto", "").casefold())), None)
        if not match:
            raise RuntimeError(self.t("games.game_not_installed"))
        return match

    def _deck_url(self, sid):
        # a key is square: the icon the user picked fits it better than a tall cover
        mine = self.overrides.get(str(sid)) or {}
        extra = ("&icon=1" if mine.get("icon") else "") + (f"&v={v}" if (v := overrides.version(mine)) else "")
        return f"http://127.0.0.1:{self.host.settings['port']}/p/games/cover?id={quote(str(sid), safe='')}{extra}"

    def games_of(self, w):
        """What a library widget shows: the games of the libraries it names, or every game, or the ones it picked."""
        library = self.host.state.get("games_library") or []
        chosen = {str(x) for x in w.get("libraries") or []}
        if w.get("type") == "games.programs":
            return launchers.pick(library, self.libraries, chosen, programs_only=True)
        if w.get("mine"):
            return launchers.arrange(launchers.pick(library, self.libraries, chosen), str(w.get("show") or ""), str(w.get("order") or ""))
        picked = {str(g.get("value", g)) if isinstance(g, dict) else str(g) for g in w.get("games") or []}
        return launchers.arrange([g for g in library if (not picked or g["id"] in picked) and (not w.get("launcher") or g["source"] == w["launcher"])],
                                 str(w.get("show") or ""), str(w.get("order") or ""))

    def stream_deck(self, w, wide, high):
        s = self.host.state.get("games") or {}
        games = self.games_of(w)[:max(1, int(keyart.number(w.get("count")) or 12))]
        if not games:
            return keyart.away("app" if w.get("type") == "games.programs" else "gamepad")
        faces = []
        for g in games[:60]:
            running, src = g["id"] == s.get("running_id"), keyart.image(self._deck_url(g["id"]))
            mark = "gamepad" if running else "download" if g["state"] != "ready" else None
            face = {"t": "cover", "src": src, "over": mark} if src else {**keyart.say(g["name"], 1)[0], "icon": mark or "gamepad"}
            faces.append({**face, "fill": "on" if running else None,
                          "do": None if running or w.get("tap") == "none" else [{"do": "games.launch", "game": g["id"]}]})
        return {"faces": faces, **({} if w.get("tap") == "none" else {"more": True})}


class Steam(_Images, Plugin):
    id = "steam"
    name = "steam.name"
    description = "steam.description"
    icon = "steam"
    interval = 30
    on_demand = True
    setup_help = "steam.api_key_help"
    retired = ("sources", "cdn")
    settings = [
        field("key", "steam.api_key", kind="secret", help="steam.api_key_help"),
        field("account", "steam.account", setup=True, help="steam.account_help"),
        field("notify", "steam.banner_when_a_friend_starts_a_game", kind="bool", default=False, help="steam.banner_help"),
        field("shortcuts", "steam.shortcuts", kind="bool", default=True, help="steam.shortcuts_help"),
        field("folder", "steam.steam_folder", help="steam.steam_folder_help", advanced=True),
        field("libraries", "steam.extra_libraries", kind="folders", default=[], help="steam.extra_libraries_help", advanced=True),
    ]
    widgets = [
        dict(type="steam.friends", may=[], needs=["key"], label="steam.friends", icon="group", w=4, h=4, fields=[
            field("offline", "steam.show_offline_friends", kind="bool", default=False),
        ]),
    ]
    stream_deck_support = {"steam.friends": "simple"}
    presets = [
        preset("steam.library", "steam", "games.library", w=8, h=4, launcher="steam"),
        preset("steam.friends_online", "group", "value", text="{steam.friends_online}", label="steam.friends_online", icon="group"),
    ]

    async def start(self):
        self.root = None
        self.problem = None
        self.api_problem = None
        self.steamid = None
        self.vanity = {}
        self.friend_ids = []
        self.friends = []
        self.recent = []
        self.friends_at = self.list_at = self.retry_at = 0.0
        self.avatars = {}
        self.images = {}
        self.seen_games = None
        self._publish()
        self.host.kick("games")

    async def stop(self):
        self.host.kick("games")

    async def configure(self):
        self.steamid = None
        self.friends_at = self.list_at = self.retry_at = 0.0
        self.friend_ids, self.friends, self.recent = [], [], []
        self.seen_games = None
        self.api_problem = None
        self.images.clear()
        self.host.kick("games")

    def wanted(self):
        return bool(self.config.get("notify") and self.config.get("key"))

    def status(self):
        if self.problem == "not_found":
            return self.t("steam.steam_not_found")
        if self.api_problem:
            return self.t({"account": "steam.enter_your_account", "vanity": "steam.account_not_found", "auth": "steam.key_refused",
                           "private": "steam.friends_list_private", "off": "steam.steam_isnt_answering"}.get(self.api_problem, "steam.steam_isnt_answering"))
        return None

    async def poll(self):
        self.root = await asyncio.to_thread(find_root, self.config.get("folder") or "")
        self.problem = "not_found" if self.root is None else None
        if str(self.config.get("key") or "").strip():
            await self._web()
        else:
            self.api_problem, self.friends, self.recent = None, [], []
        self._publish()

    async def _web(self):
        if time.monotonic() < self.retry_at:
            return
        try:
            if not self.steamid:
                self.steamid = await self._account()
            now = time.monotonic()
            if now - self.list_at >= LIST_EVERY or not self.list_at:
                found = await self._api("ISteamUser/GetFriendList/v1/", steamid=self.steamid, relationship="friend")
                self.friend_ids = [f["steamid"] for f in (found.get("friendslist") or {}).get("friends") or []
                                   if isinstance(f, dict) and STEAMID.fullmatch(str(f.get("steamid")))][:1000]
                try:
                    games = await self._api("IPlayerService/GetRecentlyPlayedGames/v1/", steamid=self.steamid, count=10)
                    self.recent = [{"id": str(g["appid"]), "name": str(g.get("name") or ""), "minutes_2w": integer(g.get("playtime_2weeks")),
                                    "minutes": integer(g.get("playtime_forever"))}
                                   for g in (games.get("response") or {}).get("games") or [] if isinstance(g, dict) and g.get("appid")]
                except SteamError as e:
                    if e.kind != "private":
                        raise
                    self.recent = []
                self.list_at = now
                self.friends_at = 0.0
            if now - self.friends_at >= FRIENDS_EVERY or not self.friends_at:
                players = []
                for i in range(0, len(self.friend_ids), 100):
                    found = await self._api("ISteamUser/GetPlayerSummaries/v2/", steamids=",".join(self.friend_ids[i:i + 100]))
                    players += (found.get("response") or {}).get("players") or []
                self._friends(players)
                self.friends_at = now
            self.api_problem = None
        except SteamError as e:
            self.api_problem = e.kind
            if e.kind != "off":
                self.friends, self.recent = [], []
            # a refused key or an unknown account waits for new settings, anything else is asked again in a minute
            self.retry_at = float("inf") if e.kind in ("auth", "vanity", "account") else time.monotonic() + FRIENDS_EVERY

    def _friends(self, players):
        friends, avatars = [], {}
        for p in players:
            if not isinstance(p, dict) or not STEAMID.fullmatch(str(p.get("steamid"))):
                continue
            sid = p["steamid"]
            state = PERSONA.get(integer(p.get("personastate")), "online")
            game = str(p.get("gameextrainfo") or "").strip()[:120] or None
            url = p.get("avatarmedium") or p.get("avatar")
            if isinstance(url, str) and url.startswith(("https://", "http://")):
                avatars[sid] = url
            friends.append({"id": sid, "name": str(p.get("personaname") or "?").strip()[:60], "state": "in_game" if game else state,
                            "game": game, "game_id": str(p.get("gameid") or "") or None, "avatar": sid in avatars,
                            "since": integer(p.get("lastlogoff")) or None})
        order = {"in_game": 0, "online": 1, "busy": 2, "away": 3, "snooze": 4, "offline": 5}
        friends.sort(key=lambda f: (order[f["state"]], f["name"].casefold()))
        self._announce(friends)
        self.friends, self.avatars = friends, avatars

    def _announce(self, friends):
        games = {f["id"]: f["game"] for f in friends if f["game"]}
        if self.seen_games is not None and self.config.get("notify"):
            for f in friends:
                if f["game"] and self.seen_games.get(f["id"]) != f["game"]:
                    self.notify(self.t("steam.friend_is_playing", name=f["name"], game=f["game"]))
        self.seen_games = games

    async def _account(self):
        kind, value = account_of(self.config.get("account"))
        if kind is None:
            raise SteamError("account")
        if kind == "id":
            return value
        if value not in self.vanity:
            found = await self._api("ISteamUser/ResolveVanityURL/v1/", vanityurl=value)
            sid = str((found.get("response") or {}).get("steamid") or "")
            self.vanity[value] = sid if (found.get("response") or {}).get("success") == 1 and STEAMID.fullmatch(sid) else None
        if not self.vanity[value]:
            raise SteamError("vanity")
        return self.vanity[value]

    async def _api(self, method, **params):
        key = str(self.config.get("key") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9]{8,64}", key):
            raise SteamError("auth")
        try:
            async with self.http.get(f"{API}/{method}", params={"key": key, "format": "json", **params}, allow_redirects=False) as r:
                # Steam answers 403 for a wrong key, and 401 for a friends list or game details that aren't public
                if r.status == 403 or (r.status == 401 and not method.startswith(PRIVATE_METHODS)):
                    raise SteamError("auth")
                if r.status == 401:
                    raise SteamError("private")
                if r.status != 200:
                    raise SteamError("off")
                found = await r.json(content_type=None)
        except SteamError:
            raise
        except BAD:
            # never the exception's text: it holds the address, and the address holds the key
            raise SteamError("off") from None
        if not isinstance(found, dict):
            raise SteamError("off")
        return found

    def _publish(self):
        online = [f for f in self.friends if f["state"] != "offline"]
        key = bool(str(self.config.get("key") or "").strip())
        self.publish({"found": self.root is not None, "api": key, "connected": key and not self.api_problem,
                      "friends_online": len(online), "friends_in_game": sum(1 for f in online if f["game"])})
        self.publish(self.friends, part="friends")
        self.publish(self.recent, part="recent")

    def routes(self):
        return [("GET", "avatar", self._avatar)]

    async def _avatar(self, req):
        url = self.avatars.get(str(req.query.get("id") or ""))
        if not url:
            raise web.HTTPNotFound()
        body = await self._image(url, ("avatar", url))
        if not body:
            raise web.HTTPNotFound()
        return web.Response(body=body[0], content_type=body[1], headers={"Cache-Control": "private, max-age=3600"})

    def stream_deck(self, w, wide, high):
        s, keys = self.host.state.get("steam") or {}, wide * high
        friends = [f for f in self.host.state.get("steam_friends") or [] if w.get("offline") or f["state"] != "offline"]
        if not s.get("connected") or not friends:
            return keyart.away("group")
        if keys == 1:
            return {"faces": [keyart.big(str(s.get("friends_online") or 0), icon="group")]}
        shown = friends if len(friends) <= keys else friends[:keys - 1]
        avatar = lambda f: f"http://127.0.0.1:{self.host.settings['port']}/p/steam/avatar?id={quote(str(f['id']), safe='')}"  # noqa: E731
        return {"faces": [keyart.member({"name": f["name"], "avatar": avatar(f) if f.get("avatar") else None,
                                         "speaking": f["state"] == "in_game"}) for f in shown]
                + ([keyart.big(f"+{len(friends) - len(shown)}")] if len(shown) < len(friends) else [])}


class _Launcher:
    """One launcher as an extension of its own: on, its games are in the library and it offers a library of only them."""
    # a launcher known only by the registry has no folder to add
    folders = True

    def __init_subclass__(cls):
        cls.name, cls.description, cls.icon = f"{cls.id}.name", f"{cls.id}.description", cls.id
        cls.settings = [field("folders", "games.extra_folders", kind="folders", default=[], help=f"{cls.id}.folders_help")] if cls.folders else []
        cls.presets = [preset(f"{cls.id}.library", cls.id, "games.library", w=8, h=4, launcher=cls.id)]

    async def start(self):
        self.host.kick("games")

    async def stop(self):
        self.host.kick("games")

    def status(self):
        engine = self.host.plugins.get("games")
        if not engine or not self.host.enabled(engine):
            return "warn", self.t("games.library_is_off")
        found = getattr(engine, "found", None)
        return self.t("games.nothing_from", name=self.t(self.name)) if found is not None and self.id not in found else None


class Epic(_Launcher, Plugin):
    id = "epic"


class Heroic(_Launcher, Plugin):
    id = "heroic"


if HERE["gog"]:
    class Gog(_Launcher, Plugin):
        id = "gog"


if HERE["xbox"]:
    class Xbox(_Launcher, Plugin):
        id = "xbox"


if HERE["lutris"]:
    class Lutris(_Launcher, Plugin):
        id = "lutris"


if HERE["riot"]:
    class Riot(_Launcher, Plugin):
        id = "riot"
        keywords = ["League of Legends", "VALORANT"]


if HERE["battlenet"]:
    class Battlenet(_Launcher, Plugin):
        id, folders = "battlenet", False


if HERE["ea"]:
    class Ea(_Launcher, Plugin):
        id, folders = "ea", False


if HERE["ubisoft"]:
    class Ubisoft(_Launcher, Plugin):
        id, folders = "ubisoft", False


if HERE["amazon"]:
    class Amazon(_Launcher, Plugin):
        id = "amazon"


class Itch(_Launcher, Plugin):
    id = "itch"


if HERE["rockstar"]:
    class Rockstar(_Launcher, Plugin):
        id, folders = "rockstar", False

"""Steam: the games installed on this PC, read from Steam's own files, and, with a Web API key, friends online.

The library needs no account and no internet: libraryfolders.vdf and the appmanifest_*.acf files give the installed games,
localconfig.vdf when they were last played, and Steam's library cache their covers. Starting a game hands
steam://rungameid/<appid> to the system, as a click on a Steam link would.
"""

import asyncio
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import aiohttp
from aiohttp import web

from dashhub import xdg
from dashhub.api import Plugin, action, button, field, preset

API = "https://api.steampowered.com"
CDN = "https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/library_600x900.jpg"
AVATAR_HOSTS = (".steamstatic.com", ".akamaihd.net", ".steamcommunity.com")
BAD = (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, TypeError, AttributeError, LookupError)
MAX_MANIFEST, MAX_LOCALCONFIG, MAX_COVER = 1 << 20, 32 << 20, 4 << 20
COVER_NAMES = ("library_600x900.jpg", "library_600x900_2x.jpg", "library_capsule.jpg")
WIDE_NAMES = ("header.jpg",)
# Steam tools, runtimes and redistributables: installed like games, but nothing to play
TOOLS = {"228980", "1007", "1070560", "1391110", "1628350", "1493710", "2180100", "2348590", "250820", "1826330"}
TOOL_PREFIXES = ("proton ", "steam linux runtime", "steamworks ")
FRIENDS_EVERY, LIST_EVERY = 60, 900
PERSONA = {0: "offline", 1: "online", 2: "busy", 3: "away", 4: "snooze", 5: "online", 6: "online"}
STEAMID = re.compile(r"7656119\d{10}")
PRIVATE_METHODS = ("ISteamUser/GetFriendList", "IPlayerService/GetRecentlyPlayedGames")


# Valve's KeyValues text (.vdf, .acf)

def parse_vdf(text):
    """Reads KeyValues text into nested dicts with lowercase keys. Returns (tree, complete): complete is False for a file
    cut short (Steam still writing it) or broken; what could be read is kept. Comments, escapes and [$WIN32]-style
    conditions are handled. A key seen twice keeps its last value, and two blocks of the same name are merged."""
    root, stack, key, complete, i, n = {}, [], None, True, 0, len(text)
    node = root
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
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
            if c == '"':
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


# Finding Steam and its files

def candidates(home=None, platform=None):
    """The folders Steam may be installed in, most likely first."""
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
    """Steam's folder: the one set in the settings, or the first usual place that has a steamapps folder."""
    for path in ([Path(os.path.expanduser(folder))] if str(folder or "").strip() else candidates(home, platform)):
        try:
            if (path / "steamapps").is_dir():
                return path.resolve()
        except OSError:
            continue
    return None


def library_folders(root, text):
    """Steam's own folder first, then the folders libraryfolders.vdf lists (new and old formats)."""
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
    """A manifest's StateFlags as the widgets show them: ready, update, updating or paused, with the progress if known."""
    progress = round(min(max(downloaded / to_download, 0), 1), 3) if to_download > 0 else None
    if flags & ((1 << 9) | (1 << 23)):
        return "paused", progress
    if flags & sum(1 << b for b in (8, 10, 16, 17, 18, 19, 20, 21, 22)):
        return "updating", progress
    if flags & 2 or not flags & 4:
        return "update", progress
    return "ready", None


def read_manifest(text):
    """One appmanifest_*.acf, or None for a tool, a runtime, or a file cut short."""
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
    return {"id": appid, "name": name, "last": integer(app.get("lastplayed")),
            "size": round(integer(app.get("sizeondisk")) / 1e9, 1), "state": state, "progress": progress}


def last_played(text):
    """LastPlayed (Unix seconds) per app id from a localconfig.vdf."""
    tree, _ = parse_vdf(text)
    apps = dig(tree, "UserLocalConfigStore", "Software", "Valve", "Steam", "apps") or {}
    return {k: t for k, v in apps.items() if is_appid(k) and isinstance(v, dict) and (t := integer(v.get("lastplayed"))) > 0}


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
    """Reads the installed games, parsing a file again only when its time or size changed."""

    def __init__(self):
        self.files = {}

    def _read(self, path, limit, parse):
        try:
            st = path.stat()
        except OSError:
            self.files.pop(str(path), None)
            return None
        key = str(path)
        known = self.files.get(key)
        if known and known[0] == (st.st_mtime_ns, st.st_size):
            return known[1]
        value = None
        if st.st_size <= limit:
            try:
                value = parse(path.read_text("utf-8", errors="replace"))
            except OSError:
                value = None
        self.files[key] = ((st.st_mtime_ns, st.st_size), value)
        return value

    def scan(self, root):
        root = Path(root)
        vdf = root / "steamapps" / "libraryfolders.vdf"
        if not vdf.is_file():
            vdf = root / "config" / "libraryfolders.vdf"
        folders = self._read(vdf, MAX_MANIFEST, lambda text: library_folders(root, text)) or [str(root)]
        played = {}
        users = root / "userdata"
        try:
            configs = sorted((d / "config" / "localconfig.vdf" for d in users.iterdir() if d.is_dir()), key=_mtime)
        except OSError:
            configs = []
        for config in configs:
            # every account that signed in here: the newest play wins
            for appid, at in (self._read(config, MAX_LOCALCONFIG, last_played) or {}).items():
                played[appid] = max(played.get(appid, 0), at)
        games, seen = {}, set()
        for folder in folders:
            apps = Path(folder) / "steamapps"
            try:
                files = sorted(apps.glob("appmanifest_*.acf"))
            except OSError:
                continue
            for file in files:
                seen.add(str(file))
                game = self._read(file, MAX_MANIFEST, read_manifest)
                if not game:
                    continue
                game = {**game, "last": max(game["last"], played.get(game["id"], 0))}
                other = games.get(game["id"])
                # a game in two libraries (a copy left behind): keep the one ready to play
                if not other or (other["state"] != "ready" and game["state"] == "ready"):
                    games[game["id"]] = game
        for key in [k for k in self.files if k.endswith(".acf") and k not in seen]:
            del self.files[key]
        return sorted(games.values(), key=lambda g: (-g["last"], g["name"].casefold()))

    def running(self, root):
        """Steam's RunningAppID: the registry on Windows, registry.vdf elsewhere. "" when no game runs."""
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


def _mtime(path):
    try:
        return path.stat().st_mtime
    except OSError:
        return 0


def avatar_ok(url):
    """Only Steam's own image hosts, over https: the URL comes from Steam's answer, not from the screen."""
    parts = urlsplit(url)
    return parts.scheme == "https" and (parts.hostname or "").endswith(AVATAR_HOSTS)


def open_url(url):
    """Hands a URL to the system, as a click on a link would (Steam registers steam://)."""
    if sys.platform == "win32":
        os.startfile(url)
    else:
        xdg.spawn(["open" if sys.platform == "darwin" else "xdg-open", url])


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


class Steam(Plugin):
    id = "steam"
    name = "steam.name"
    description = "steam.description"
    icon = "steam"
    interval = 30
    on_demand = True
    setup_help = "steam.api_key_help"
    settings = [
        field("key", "steam.api_key", kind="secret", help="steam.api_key_help"),
        field("account", "steam.account", setup=True, help="steam.account_help"),
        field("notify", "steam.banner_when_a_friend_starts_a_game", kind="bool", default=False, help="steam.banner_help"),
        field("cdn", "steam.covers_from_steam", kind="bool", default=False, help="steam.covers_from_steam_help"),
        field("folder", "steam.steam_folder", help="steam.steam_folder_help", advanced=True),
    ]
    widgets = [
        dict(type="steam.library", may=["steam.launch"], needs=[], label="steam.library", icon="steam", w=8, h=4, fields=[
            field("tap", "steam.on_tap", kind="select", default="sheet", choices=[
                ["sheet", "steam.show_the_game"], ["launch", "steam.start_the_game"], ["none", "steam.nothing"]], help="steam.on_tap_help"),
            field("count", "steam.games_shown", kind="range", default=12, min=1, max=60, step=1),
            field("names", "steam.show_names", kind="bool", default=False),
            field("games", "steam.game", kind="remote", url="/p/steam/games", multi=True, default=[]),
        ]),
        dict(type="steam.friends", may=[], needs=["key"], label="steam.friends", icon="group", w=4, h=4, fields=[
            field("offline", "steam.show_offline_friends", kind="bool", default=False),
        ]),
    ]
    base_presets = [
        preset("steam.friends_online", "group", "value", text="{steam.friends_online}", label="steam.friends_online", icon="group"),
    ]

    @property
    def presets(self):
        # ready-made buttons for the games played last, built from the library as it is now
        games = [g for g in getattr(self, "games", []) if g["last"]][:6]
        return [*self.base_presets, *(button(g["name"], "gamepad", "steam.launch", game=g["id"]) for g in games)]

    async def start(self):
        self.library = Library()
        self.root = None
        self.games = []
        self.running = ""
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

    async def configure(self):
        self.steamid = None
        self.friends_at = self.list_at = self.retry_at = 0.0
        self.friend_ids, self.friends, self.recent = [], [], []
        self.seen_games = None
        self.api_problem = None
        self.images.clear()

    def wanted(self):
        return bool(self.config.get("notify") and self.config.get("key"))

    def status(self):
        if self.problem == "not_found":
            return self.t("steam.steam_not_found")
        if self.api_problem:
            return self.t({"account": "steam.enter_your_account", "vanity": "steam.account_not_found", "auth": "steam.key_refused",
                           "private": "steam.friends_list_private", "off": "steam.steam_isnt_answering"}.get(self.api_problem, "steam.steam_isnt_answering"))
        return None

    # Polling

    async def poll(self):
        self.root = await asyncio.to_thread(find_root, self.config.get("folder") or "")
        if self.root is None:
            self.problem, self.games, self.running = "not_found", [], ""
        else:
            self.problem = None
            self.games, self.running = await asyncio.to_thread(self._scan, self.root)
        if str(self.config.get("key") or "").strip():
            await self._web()
        else:
            self.api_problem, self.friends, self.recent = None, [], []
        self._publish()

    def _scan(self, root):
        return self.library.scan(root), self.library.running(root)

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
            # a refused key or an unknown account waits for new settings; anything else is asked again in a minute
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
        names = {**{g["id"]: g["name"] for g in self.recent}, **{g["id"]: g["name"] for g in self.games}}
        online = [f for f in self.friends if f["state"] != "offline"]
        self.publish({
            "found": self.root is not None, "games": len(self.games), "running": names.get(self.running) or self.running,
            "running_id": self.running, "playing": bool(self.running), "api": bool(str(self.config.get("key") or "").strip()),
            "connected": bool(str(self.config.get("key") or "").strip()) and not self.api_problem,
            "friends_online": len(online), "friends_in_game": sum(1 for f in online if f["game"]),
            "last_game": self.games[0]["name"] if self.games and self.games[0]["last"] else "",
        })
        self.publish(self.games, part="library")
        self.publish(self.friends, part="friends")
        self.publish(self.recent, part="recent")

    # Routes

    def routes(self):
        return [("GET", "games", self._games_route), ("GET", "cover", self._cover), ("GET", "avatar", self._avatar)]

    async def _games_route(self, req):
        return web.json_response([{"value": g["id"], "label": g["name"], "icon": "gamepad"} for g in sorted(self.games, key=lambda g: g["name"].casefold())])

    async def _cover(self, req):
        appid = str(req.query.get("id") or "")
        # only an installed game or one the account played lately: the route can't read anything else
        if not is_appid(appid) or not any(g["id"] == appid for g in self.games + self.recent):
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

    async def _avatar(self, req):
        url = self.avatars.get(str(req.query.get("id") or ""))
        if not url:
            raise web.HTTPNotFound()
        body = await self._image(url, ("avatar", url))
        if not body:
            raise web.HTTPNotFound()
        return web.Response(body=body[0], content_type=body[1], headers={"Cache-Control": "private, max-age=3600"})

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
                    data = await r.content.read(MAX_COVER + 1)
                    found = (data, kind) if len(data) <= MAX_COVER else None
        except BAD:
            return None
        if len(self.images) >= 200:
            self.images.pop(next(iter(self.images)))
        self.images[key] = found
        return found

    # Actions

    @action("launch", "steam.start_a_steam_game", icon="gamepad", short="steam.steam_game", fields=[
        field("game", "steam.game", kind="remote", url="/p/steam/games", custom=True, help="steam.game_help"),
    ])
    async def launch(self, game=""):
        appid = str(game or "").strip()
        if self.root is None or not self.games:
            await self.poll()
        if self.root is None:
            raise RuntimeError(self.t("steam.steam_not_found"))
        match = next((g for g in self.games if g["id"] == appid), None) or \
            next((g for g in self.games if appid and g["name"].casefold() == appid.casefold()), None)
        if not match:
            raise RuntimeError(self.t("steam.game_not_installed"))
        # the URL is built from the manifest's own number, never from the request's text
        url = f"steam://rungameid/{int(match['id'])}"
        try:
            await asyncio.to_thread(open_url, url)
        except (OSError, RuntimeError):
            raise RuntimeError(self.t("steam.steam_did_not_start")) from None
        self.refresh()

"""Games installed outside Steam's own library: non-Steam games added to Steam, Epic Games, GOG, Xbox (PC Game Pass and the
Microsoft Store) and the games the user lists in DashHub. Everything is read from files on this PC, nothing from the internet."""

import hashlib
import json
import os
import re
import secrets
import struct
import sys
import time
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

MAX_FILE = 4 << 20
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif"}
URI = re.compile(r"[A-Za-z][A-Za-z0-9+.-]{1,40}:")
EPIC_PART = re.compile(r"[A-Za-z0-9._-]{1,120}")
SHORTCUT_GAMEID = 0x02000000


def parse_binary_vdf(data):
    """Steam's binary KeyValues (shortcuts.vdf) into nested dicts with lowercase keys, or None if the file is cut short."""
    pos = 0

    def text():
        nonlocal pos
        end = data.index(b"\x00", pos)
        value = data[pos:end].decode("utf-8", errors="replace")
        pos = end + 1
        return value

    def node():
        nonlocal pos
        out = {}
        while True:
            kind = data[pos]
            pos += 1
            if kind == 0x08:
                return out
            key = text().lower()
            if kind == 0x00:
                out[key] = node()
            elif kind == 0x01:
                out[key] = text()
            elif kind in (0x02, 0x03, 0x04, 0x06):
                fmt = "<f" if kind == 0x03 else "<i"
                out[key] = struct.unpack_from(fmt, data, pos)[0]
                pos += 4
            elif kind in (0x07, 0x0A):
                out[key] = struct.unpack_from("<Q" if kind == 0x07 else "<q", data, pos)[0]
                pos += 8
            else:
                raise ValueError(kind)

    try:
        return node()
    except (IndexError, ValueError, struct.error):
        return None


def unquote_path(value):
    value = str(value or "").strip()
    return value[1:-1] if len(value) > 1 and value[0] == value[-1] == '"' else value


def shortcut_appid(entry):
    appid = entry.get("appid")
    if isinstance(appid, int) and appid:
        return appid & 0xFFFFFFFF
    # Steam before 2020 left the id out and computed it from the target and the name
    seed = (str(entry.get("exe") or "") + str(entry.get("appname") or "")).encode("utf-8")
    return zlib.crc32(seed) | 0x80000000


def shortcuts(data):
    """The non-Steam games of one account's shortcuts.vdf, as {"appid", "name", "exe", "dir", "last"}. Hidden ones are left out."""
    tree = parse_binary_vdf(data) if data else {}
    if tree is None:
        return None
    entries = tree.get("shortcuts") if isinstance(tree.get("shortcuts"), dict) else {}
    out = []
    for entry in entries.values():
        if not isinstance(entry, dict) or entry.get("ishidden") == 1:
            continue
        name = str(entry.get("appname") or "").strip()
        exe = unquote_path(entry.get("exe"))
        if not name or not exe:
            continue
        last = entry.get("lastplaytime")
        out.append({"appid": shortcut_appid(entry), "name": name[:200], "exe": exe, "dir": unquote_path(entry.get("startdir")) or None,
                    "last": last if isinstance(last, int) and last > 0 else 0})
    return out


def shortcut_url(appid):
    return f"steam://rungameid/{(int(appid) << 32) | SHORTCUT_GAMEID}"


def grid_art(grid, appid):
    """The artwork Steam keeps for a non-Steam game: the tall capsule first, the wide one after."""
    for stem in (f"{appid}p", f"{appid}"):
        for ext in (".png", ".jpg", ".jpeg", ".webp"):
            path = Path(grid) / f"{stem}{ext}"
            if path.is_file():
                return path
    return None


def epic_catalog_files(home=None, platform=None):
    """Where the classic Epic launcher keeps its catalog cache. Sources disagree on Windows, so both places are tried."""
    platform = platform or sys.platform
    if platform == "win32":
        return [Path(os.environ.get("ProgramData") or r"C:\ProgramData") / "Epic" / "EpicGamesLauncher" / "Data" / "Catalog" / "catcache.bin",
                Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "EpicGamesLauncher" / "Saved" / "Data" / "Catalog" / "catcache.bin"]
    if platform == "darwin":
        return [Path(home or Path.home()) / "Library" / "Application Support" / "Epic" / "EpicGamesLauncher" / "Data" / "Catalog" / "catcache.bin"]
    return []


def epic_folders(home=None, platform=None):
    platform = platform or sys.platform
    if platform == "win32":
        return [Path(os.environ.get("ProgramData") or r"C:\ProgramData") / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests"]
    if platform == "darwin":
        return [Path(home or Path.home()) / "Library" / "Application Support" / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests"]
    return []


def epic_manifest(text):
    """One installed Epic game from its .item manifest, or None for an add-on, a broken file or an unknown id."""
    try:
        item = json.loads(text)
    except ValueError:
        return None
    if not isinstance(item, dict):
        return None
    app, namespace, catalog = (str(item.get(k) or "") for k in ("AppName", "CatalogNamespace", "CatalogItemId"))
    if not all(EPIC_PART.fullmatch(p) for p in (app, namespace, catalog)):
        return None
    main = str(item.get("MainGameAppName") or app)
    categories = [str(c).lower() for c in item.get("AppCategories") or [] if isinstance(c, str)]
    if main != app or "addons" in categories or (categories and "games" not in categories):
        return None
    name = str(item.get("DisplayName") or "").strip() or app
    size = item.get("InstallSize")
    return {"key": app, "name": name[:200], "catalog": catalog, "dir": str(item.get("InstallLocation") or "") or None,
            "size": round(size / 1e9, 1) if isinstance(size, (int, float)) and 0 < size < 1e15 else 0,
            "state": "updating" if item.get("bIsIncompleteInstall") else "ready",
            "url": f"com.epicgames.launcher://apps/{quote(namespace, safe='')}%3A{quote(catalog, safe='')}%3A{quote(app, safe='')}?action=launch&silent=true"}


def folder_list(value, most=20):
    """The folders a launcher's "Extra folders" setting names: absolute paths only, each once."""
    out = []
    for item in value if isinstance(value, list) else []:
        text = str(item or "").strip().strip('"')
        path = Path(expand(text)) if text else None
        if path and path.is_absolute() and path not in out:
            out.append(path)
    return out[:most]


# Hard limits on what a scan of the user's extra folders reads: one level below the folder picked, never deeper, so a game's own
# thousands of files are never walked to find the one file that names it.
PICKED_CHILDREN, FOLDER_ENTRIES, SCAN_ENTRIES = 200, 400, 20_000


def entries(folder, most, left):
    """At most most entries of a folder, each one taken from left[0], the budget the whole scan shares."""
    try:
        with os.scandir(folder) as found:
            for n, entry in enumerate(found):
                if n >= most or left[0] <= 0:
                    return
                left[0] -= 1
                yield entry
    except OSError:
        return


def children(folder, left=None):
    """The folders right inside a folder, at most PICKED_CHILDREN of them."""
    left = left if left is not None else [SCAN_ENTRIES]
    return sorted(Path(e.path) for e in entries(folder, SCAN_ENTRIES, left) if e.is_dir(follow_symlinks=False))[:PICKED_CHILDREN]


def with_children(folder, left=None):
    """A folder the user picked, then the folders inside it: the game's own folder or the library that holds it both work."""
    return [folder, *children(folder, left)] if Path(folder).is_dir() else []


def marked(tops, match, inside=""):
    """The files that name a launcher's games (match on the name) in each picked folder and the folders right inside it, or in
    their subfolder inside. At most FOLDER_ENTRIES entries are read in each folder and SCAN_ENTRIES in all, so a huge folder
    can't stall the scan. Gives (game folder, file) pairs."""
    left, out = [SCAN_ENTRIES], []
    for top in tops:
        for folder in with_children(top, left):
            for entry in entries(folder / inside if inside else folder, FOLDER_ENTRIES, left):
                if match(entry.name) and entry.is_file(follow_symlinks=False):
                    out.append((folder, Path(entry.path)))
    return out


def epic_mancpn(text, folder):
    """An Epic game found by its own folder: .egstore/<id>.mancpn names it in the catalog, the folder names it on screen."""
    try:
        item = json.loads(text)
    except ValueError:
        return None
    if not isinstance(item, dict):
        return None
    app, namespace, catalog = (str(item.get(k) or "") for k in ("AppName", "CatalogNamespace", "CatalogItemId"))
    if not all(EPIC_PART.fullmatch(p) for p in (app, namespace, catalog)):
        return None
    return {"key": app, "name": Path(folder).name[:200] or app, "catalog": catalog, "dir": str(folder), "size": 0, "state": "ready",
            "url": f"com.epicgames.launcher://apps/{quote(namespace, safe='')}%3A{quote(catalog, safe='')}%3A{quote(app, safe='')}?action=launch&silent=true"}


def gog_folder_game(text, folder):
    """A GOG game found by its own folder, from its goggame-<id>.info. None for an add-on, which names another root game."""
    try:
        info = json.loads(text)
    except ValueError:
        return None
    if not isinstance(info, dict):
        return None
    gid, root = str(info.get("gameId") or ""), str(info.get("rootGameId") or info.get("gameId") or "")
    name = str(info.get("name") or "").strip()
    if not gid.isdigit() or gid != root or not name or not gog_info(text):
        return None
    return {"key": gid, "name": name[:200], "dir": str(folder), "exe": None, "args": "", "cwd": None}


EGLV2 = "com.epicgames.eglv2"


def eglv2_registry():
    if sys.platform != "win32":
        return None
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Epic Games\EpicGamesLauncher") as key:
            return Path(str(winreg.QueryValueEx(key, "AppDataPath")[0]))
    except (ImportError, OSError):
        return None


def eglv2_roots(home=None, platform=None):
    """The data folders of the rebuilt Epic launcher (October 2026 preview), each with its folder of cached pictures."""
    platform = platform or sys.platform
    home = Path(home or Path.home())
    if platform == "win32":
        local = Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local") / EGLV2
        found = [(p, p / "images") for p in (eglv2_registry(), local) if p]
    elif platform == "darwin":
        found = [(home / "Library" / "Application Support" / EGLV2, home / "Library" / "Caches" / EGLV2 / "images")]
    else:
        data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share")
        cache = Path(os.environ.get("XDG_CACHE_HOME") or home / ".cache")
        flatpak = home / ".var" / "app" / EGLV2
        found = [(data / EGLV2, cache / EGLV2 / "images"), (flatpak / "data" / EGLV2, flatpak / "cache" / EGLV2 / "images")]
    seen, out = set(), []
    for root, images in found:
        if str(root) not in seen:
            seen.add(str(root))
            out.append((root, images))
    return out


def eglv2_installs(text):
    """The installed games of the rebuilt Epic launcher. installations.jsonl is a log: the last line of an install is its state."""
    last = {}
    for line in text.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if not isinstance(entry, dict) or not isinstance(entry.get("installationId"), str):
            continue
        last.pop(entry["installationId"], None)
        if not entry.get("deleted"):
            last[entry["installationId"]] = entry
    games = []
    for entry in last.values():
        app, namespace, item = (str(entry.get(k) or "") for k in ("artifactId", "namespace", "itemId"))
        folder = str(entry.get("dir") or "")
        if entry.get("parentInstallationId") or not folder or not all(EPIC_PART.fullmatch(p) for p in (app, namespace, item)):
            continue
        if not entry.get("complete") and not entry.get("version"):
            continue
        games.append({"key": app, "name": unquote_path(folder).replace("\\", "/").rstrip("/").rsplit("/", 1)[-1][:200] or app,
                      "catalog": item, "target": f"{namespace}:{item}:{app}", "dir": folder, "size": 0, "state": "ready" if entry.get("complete") else "updating",
                      "url": f"com.epicgames.launcher://apps/{quote(namespace, safe='')}%3A{quote(item, safe='')}%3A{quote(app, safe='')}?action=launch&silent=true"})
    return games


def eglv2_catalog(text):
    """catalog-cache.json of the rebuilt Epic launcher: the catalog items by item id."""
    try:
        items = json.loads(text).get("items")
    except (ValueError, AttributeError):
        return {}
    if not isinstance(items, dict):
        return {}
    return {str(k): v["item"] for k, v in items.items() if isinstance(v, dict) and isinstance(v.get("item"), dict)}


def iso_stamp(value):
    """Seconds since 1970 of an ISO date, read as UTC when it names no zone. 0 when it isn't a date."""
    try:
        when = datetime.fromisoformat(re.sub(r"(\.\d{6})\d+", r"\1", str(value)).replace("Z", "+00:00"))
    except ValueError:
        return 0
    return int((when if when.tzinfo else when.replace(tzinfo=timezone.utc)).timestamp())


def eglv2_last(text):
    """last-played.json of the rebuilt Epic launcher: per account, namespace:item:app and an ISO date. The latest of all accounts."""
    try:
        accounts = json.loads(text)
    except ValueError:
        return {}
    last = {}
    for played in accounts.values() if isinstance(accounts, dict) else ():
        for target, when in played.items() if isinstance(played, dict) else ():
            if stamp := iso_stamp(when):
                last[target] = max(last.get(target, 0), stamp)
    return last


def eglv2_sizes(text):
    """cache/disk-size-cache.json of the rebuilt Epic launcher: the size on disk in GB by catalog item id."""
    try:
        entries = json.loads(text).get("entries")
    except (ValueError, AttributeError):
        return {}
    return {str(e["app_id"]["itemId"]): round(e["bytes"] / 1e9, 1) for e in entries if isinstance(e, dict) and isinstance(e.get("app_id"), dict)
            and e["app_id"].get("itemId") and isinstance(e.get("bytes"), (int, float)) and 0 < e["bytes"] < 1e15} if isinstance(entries, list) else {}


def epic_is_game(item):
    categories = [str(c.get("path") if isinstance(c, dict) else c).lower() for c in (item or {}).get("categories") or []]
    return not categories or "games" in categories


def eglv2_cover(item, images):
    """The tall cover the launcher already downloaded: named after the md5 the catalog gives for it."""
    pictures = [i for i in (item or {}).get("keyImages") or [] if isinstance(i, dict)]
    tall = [i for i in pictures if i.get("type") == "DieselGameBoxTall"]
    for image in tall or [i for i in pictures if i.get("type") == "DieselGameBox"]:
        md5 = str(image.get("md5") or "")
        if re.fullmatch(r"[0-9a-f]{32}", md5):
            for ext in (".jpg", ".png", ".webp", ""):
                if (images / (md5 + ext)).is_file():
                    return images / (md5 + ext)
    return None


def gog_info(text):
    """The main play task of a GOG game's goggame-<id>.info: (path, arguments, working folder), relative to the game's folder."""
    try:
        info = json.loads(text)
    except ValueError:
        return None
    tasks = [t for t in (info.get("playTasks") or []) if isinstance(t, dict) and t.get("category") == "game" and t.get("type") == "FileTask"] \
        if isinstance(info, dict) else []
    task = next((t for t in tasks if t.get("isPrimary")), tasks[0] if tasks else None)
    if not task or not task.get("path"):
        return None
    return str(task["path"]), str(task.get("arguments") or ""), str(task.get("workingDir") or "")


def gog_game(gid, values):
    """One installed GOG game from its registry values, or None for an add-on."""
    if not str(gid).isdigit() or values.get("dependsOn") or not values.get("path"):
        return None
    name = str(values.get("gameName") or values.get("GAMENAME") or "").strip()
    if not name:
        return None
    return {"key": str(gid), "name": name[:200], "dir": str(values["path"]), "exe": str(values.get("exe") or "") or None,
            "args": str(values.get("launchParam") or ""), "cwd": str(values.get("workingDir") or "") or None}


def galaxy_installed(db):
    """The GOG games GOG Galaxy installed, from its database, in the shape of the Windows registry entries gog_game reads."""
    import sqlite3

    if not Path(db).is_file():
        return {}
    try:
        con = sqlite3.connect(f"file:{quote(Path(db).as_posix(), safe='/:')}?mode=ro", uri=True, timeout=1)
    except sqlite3.Error:
        return {}
    try:
        rows = con.execute("SELECT i.productId, i.installationPath, d.title FROM InstalledBaseProducts i "
                           "LEFT JOIN LimitedDetails d ON d.productId = i.productId").fetchall()
    except sqlite3.Error:
        return {}
    finally:
        con.close()
    return {str(gid): {"path": str(path), "gameName": str(title or Path(str(path)).stem)} for gid, path, title in rows if gid and path}


def mac_app(folder):
    folder = Path(folder)
    if folder.suffix == ".app":
        return folder
    try:
        return next(iter(sorted(folder.glob("*.app"))), None)
    except OSError:
        return None


def gog_registry():
    if sys.platform == "darwin":
        return galaxy_installed(galaxy_db())
    out = {}
    for path in (r"SOFTWARE\WOW6432Node\GOG.com\Games", r"SOFTWARE\GOG.com\Games"):
        out.update(registry_tree("HKEY_LOCAL_MACHINE", path, "dependsOn", "path", "gameName", "GAMENAME", "exe", "launchParam", "workingDir"))
    return out


def gog_launch(game):
    """(executable, arguments, working folder) of a GOG game, from its .info file when there is one, else from the registry."""
    folder = Path(game["dir"])
    info = folder / f"goggame-{game['key']}.info"
    task = None
    try:
        if info.is_file() and info.stat().st_size <= MAX_FILE:
            task = gog_info(info.read_text("utf-8", errors="replace"))
    except OSError:
        task = None
    if task:
        path, args, cwd = task
        return folder / path, args, folder / cwd if cwd else (folder / path).parent
    if game.get("exe"):
        exe = Path(game["exe"])
        return exe, game.get("args") or "", Path(game["cwd"]) if game.get("cwd") else exe.parent
    app = mac_app(folder) if sys.platform == "darwin" else None
    return (app, "", app.parent) if app else None


def heroic_folders(home=None, platform=None):
    home, platform = Path(home or Path.home()), platform or sys.platform
    if platform == "win32":
        return [Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming") / "heroic"]
    if platform == "darwin":
        return [home / "Library" / "Application Support" / "heroic"]
    return [home / ".config" / "heroic", home / ".var" / "app" / "com.heroicgameslauncher.hgl" / "config" / "heroic"]


def heroic_times(text):
    """store/timestamp.json of Heroic: per app name, when it was last played and its minutes of play."""
    try:
        apps = json.loads(text)
    except ValueError:
        return {}
    out = {}
    for app, t in apps.items() if isinstance(apps, dict) else ():
        if isinstance(t, dict):
            minutes = t.get("totalPlayed")
            out[str(app)] = (iso_stamp(t.get("lastPlayed")), int(minutes) if isinstance(minutes, (int, float)) and minutes > 0 else 0)
    return out


def galaxy_db():
    if sys.platform == "darwin":
        return Path("/Users/Shared/GOG.com/Galaxy/Storage/galaxy-2.0.db")
    return Path(os.environ.get("ProgramData") or r"C:\ProgramData") / "GOG.com" / "Galaxy" / "storage" / "galaxy-2.0.db"


def galaxy_times(db):
    """Per GOG game id, when GOG Galaxy last started it and its minutes of play, read from Galaxy's database without writing to it."""
    import sqlite3

    if not Path(db).is_file():
        return {}
    out = {}
    try:
        con = sqlite3.connect(f"file:{quote(Path(db).as_posix(), safe='/:')}?mode=ro", uri=True, timeout=1)
    except sqlite3.Error:
        return {}
    try:
        for query, at in (("SELECT gameReleaseKey, lastPlayedDate FROM LastPlayedDates", 0), ("SELECT releaseKey, minutesInGame FROM GameTimes", 1)):
            try:
                rows = con.execute(query).fetchall()
            except sqlite3.Error:
                continue
            for key, value in rows:
                gid = str(key or "").removeprefix("gog_")
                if not gid.isdigit() or not str(key).startswith("gog_"):
                    continue
                last, minutes = out.get(gid, (0, 0))
                out[gid] = (max(last, iso_stamp(value)), minutes) if at == 0 else (last, max(minutes, int(value) if isinstance(value, (int, float)) else 0))
    finally:
        con.close()
    return out


def folder_size(folder, most=200_000, seconds=20):
    """A folder's size on disk in GB, links not followed. None when it holds more than most entries, takes longer than seconds
    to read (a slow network drive) or can't be read."""
    total, seen, todo, until = 0, 0, [str(folder)], time.monotonic() + seconds
    while todo:
        if time.monotonic() > until:
            return None
        try:
            with os.scandir(todo.pop()) as entries:
                for entry in entries:
                    seen += 1
                    if seen > most:
                        return None
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            todo.append(entry.path)
                        elif entry.is_file(follow_symlinks=False):
                            total += entry.stat(follow_symlinks=False).st_size
                    except OSError:
                        continue
        except OSError:
            if not seen:
                return None
    return round(total / 1e9, 1)


def find_running(targets):
    """The games with a process started from their folder, or from their exact program, each with when its oldest one started.
    targets maps a game id to (folder or program, exact)."""
    import psutil

    wanted = [(gid, os.path.normcase(os.path.normpath(str(path))), exact) for gid, (path, exact) in targets.items()
              if Path(path).parent != Path(path)]
    found = {}
    if not wanted:
        return found
    # The start time is only asked for a match: for each protected process psutil lists the whole system to find it.
    for proc in psutil.process_iter(["exe"]):
        exe = proc.info.get("exe")
        if not exe:
            continue
        exe = os.path.normcase(os.path.normpath(exe))
        for gid, path, exact in wanted:
            if exe == path if exact else exe.startswith(path + os.sep):
                try:
                    created = proc.create_time()
                except psutil.Error:
                    created = None
                found[gid] = min(found.get(gid, float("inf")), created or time.time())
                break
    return found


def drives(placed):
    """Per drive that holds games: how many, their size, and the drive's own size and free space, all in GB.
    placed is a list of (folder, size in GB)."""
    import psutil

    try:
        mounts = sorted({os.path.normcase(p.mountpoint): p.mountpoint for p in psutil.disk_partitions(all=False)}.items(), key=lambda m: -len(m[0]))
    except OSError:
        return []
    sums = {}
    for folder, gb in placed:
        path = os.path.normcase(os.path.normpath(str(folder)))
        mount = next((real for key, real in mounts if path == key.rstrip("\\/") or path.startswith(key.rstrip("\\/") + os.sep) or key in ("/", "\\")), None)
        if mount:
            count, total = sums.get(mount, (0, 0.0))
            sums[mount] = (count + 1, total + (gb or 0))
    out = []
    for mount, (count, total) in sums.items():
        try:
            usage = psutil.disk_usage(mount)
        except OSError:
            continue
        out.append({"drive": mount, "games": count, "games_gb": round(total, 1), "total_gb": round(usage.total / 1e9, 1), "free_gb": round(usage.free / 1e9, 1)})
    return sorted(out, key=lambda d: d["drive"])


FORGOTTEN, RECENT = 90 * 86400, 14 * 86400


def arrange(games, show="", order="", now=None):
    """A library widget's filter and order, the same as pick in widget.js. show: new, recent, forgotten or a feature. order: name,
    playtime or size, else the most recently played first."""
    now = now or time.time()
    keep = {"new": lambda g: not g["last"] and not g["minutes"], "recent": lambda g: g["last"] and now - g["last"] < RECENT,
            "forgotten": lambda g: g["last"] and now - g["last"] >= FORGOTTEN}.get(show) or (lambda g: show in (g.get("features") or [])) if show else None
    games = [g for g in games if keep(g)] if keep else list(games)
    if order == "name":
        return sorted(games, key=lambda g: g["name"].casefold())
    if order in ("playtime", "size"):
        return sorted(games, key=lambda g: -(g["minutes"] if order == "playtime" else g["size"] or 0))
    return games


def heroic_url(app, runner):
    return f"heroic://launch?appName={quote(app, safe='')}&runner={runner}"


def heroic_epic(text):
    """The Epic games Heroic installed, from legendary's installed.json."""
    try:
        found = json.loads(text)
    except ValueError:
        return []
    out = []
    for app, item in (found.items() if isinstance(found, dict) else []):
        if not isinstance(item, dict) or item.get("is_dlc") or not EPIC_PART.fullmatch(str(app)):
            continue
        size = item.get("install_size")
        out.append({"key": str(app), "name": (str(item.get("title") or "").strip() or str(app))[:200],
                    "dir": str(item.get("install_path") or "") or None, "runner": "legendary",
                    "size": round(size / 1e9, 1) if isinstance(size, (int, float)) and 0 < size < 1e15 else 0})
    return out


def heroic_gog(installed, library):
    """The GOG games Heroic installed: installed.json lists them, library.json names them."""
    try:
        found, names = json.loads(installed), json.loads(library) if library else {}
    except ValueError:
        return []
    titles = {str(g.get("app_name")): str(g.get("title") or "") for g in (names.get("games") or []) if isinstance(g, dict)} \
        if isinstance(names, dict) else {}
    out = []
    for item in (found.get("installed") or []) if isinstance(found, dict) else []:
        app = str(item.get("appName") or "") if isinstance(item, dict) else ""
        if not app.isdigit() or item.get("is_dlc"):
            continue
        folder = str(item.get("install_path") or "")
        name = titles.get(app) or Path(folder.replace("\\", "/")).name or app
        out.append({"key": app, "name": name.strip()[:200], "dir": folder or None, "runner": "gog", "size": 0})
    return out


def heroic_sideload(text):
    """The programs added to Heroic by hand."""
    try:
        found = json.loads(text)
    except ValueError:
        return []
    out = []
    for item in (found.get("games") or []) if isinstance(found, dict) else []:
        if isinstance(item, dict) and EPIC_PART.fullmatch(str(item.get("app_name") or "")) and item.get("title"):
            out.append({"key": str(item["app_name"]), "name": str(item["title"]).strip()[:200], "dir": str(item.get("folder_name") or "") or None,
                        "runner": "sideload", "size": 0})
    return out


def lutris_folders(home=None, platform=None):
    home, platform = Path(home or Path.home()), platform or sys.platform
    if platform in ("win32", "darwin"):
        return []
    return [home / ".local" / "share" / "lutris", home / ".var" / "app" / "net.lutris.Lutris" / "data" / "lutris"]


def lutris_games(db):
    """The installed games of Lutris, read from its database without writing to it."""
    import sqlite3

    try:
        con = sqlite3.connect(f"file:{quote(Path(db).as_posix(), safe='/:')}?mode=ro", uri=True, timeout=1)
    except sqlite3.Error:
        return []
    try:
        rows = con.execute("SELECT id, name, slug, lastplayed, playtime, directory FROM games WHERE installed = 1").fetchall()
    except sqlite3.Error:
        return []
    finally:
        con.close()
    out = []
    for gid, name, slug, last, hours, folder in rows:
        if not isinstance(gid, int) or not name:
            continue
        out.append({"key": str(gid), "name": str(name).strip()[:200], "slug": str(slug or ""), "dir": str(folder or "") or None,
                    "last": int(last or 0), "minutes": int(round(float(hours or 0) * 60)), "size": 0})
    return out


def lutris_art(folder, slug):
    if not re.fullmatch(r"[a-z0-9-]{1,120}", slug or ""):
        return None
    for sub in ("coverart", "banners"):
        for ext in (".jpg", ".png"):
            path = Path(folder) / sub / f"{slug}{ext}"
            if path.is_file():
                return path
    return None


# ---- launchers known by the registry or by a small data file of their own

UNINSTALL = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
RIOT_NAMES = {"league_of_legends": "League of Legends", "valorant": "VALORANT", "bacon": "Legends of Runeterra", "lion": "2XKO"}
RIOT_PART = re.compile(r"[a-z0-9_]{1,40}")
ITCH_KINDS = ("game", "tool", "")


_registry = {}


def registry_tree(hive, path, *names):
    """The keys right under a registry key, each with its values or only the named ones: {key name: {value name: value}}. Empty off Windows."""
    if sys.platform != "win32":
        return {}
    try:
        import win32api
        import winreg
    except ImportError:
        return {}
    # Windows dates every key, so only one written since the last scan is opened, or one so fresh that a second write could share its date.
    known, out, settled = _registry.get((hive, path, names), {}), {}, datetime.now(timezone.utc) - timedelta(seconds=2)
    try:
        with winreg.OpenKey(getattr(winreg, hive), path) as top:
            for name, _, _, written in win32api.RegEnumKeyExW(top):
                kept = known.get(name)
                if not kept or kept[0] != written:
                    try:
                        with winreg.OpenKey(top, name) as key:
                            values = (winreg.EnumValue(key, i) for i in range(winreg.QueryInfoKey(key)[1]))
                            kept = written if written < settled else None, {k: v for k, v, _ in values if not names or k in names}
                    except OSError:
                        continue
                out[name] = kept
    except win32api.error:
        out = known
    except OSError:
        pass
    _registry[hive, path, names] = out
    return {name: values for name, (_, values) in out.items()}


def uninstall_entries():
    """The installed apps Windows lists, 64 and 32 bit, for the PC and the user: Battle.net, the EA app and Rockstar leave
    their games only there."""
    out = {}
    for hive, path in (("HKEY_LOCAL_MACHINE", UNINSTALL), ("HKEY_LOCAL_MACHINE", UNINSTALL.replace("SOFTWARE", r"SOFTWARE\WOW6432Node")),
                       ("HKEY_CURRENT_USER", UNINSTALL)):
        out.update(registry_tree(hive, path, "UninstallString", "InstallLocation", "DisplayName", "DisplayIcon", "Publisher"))
    return out


def clean_title(name):
    return re.sub(r"[™®©]", "", str(name or "")).strip()[:200]


def icon_program(value):
    """The program a DisplayIcon value names, without its quotes or its icon number ("C:\\Game\\game.exe",0)."""
    return unquote_path(re.sub(r",\s*-?\d+$", "", str(value or "").strip()))


def battlenet_played(text):
    """Battle.net.config: per game id, when Battle.net last started it."""
    try:
        games = json.loads(text).get("Games")
    except (ValueError, AttributeError):
        return {}
    out = {}
    for uid, item in games.items() if isinstance(games, dict) else ():
        last = str(item.get("LastPlayed") or "") if isinstance(item, dict) else ""
        if last.isdigit():
            out[str(uid)] = int(last)
    return out


def battlenet_config(home=None):
    return Path(os.environ.get("APPDATA") or Path(home or Path.home()) / "AppData" / "Roaming") / "Battle.net" / "Battle.net.config"


def battlenet_games(entries, played=None):
    """The games Battle.net installed: each has an uninstall entry that runs Blizzard Uninstaller.exe --uid=<id>."""
    out, played = [], played or {}
    for values in entries.values():
        found = re.search(r"Blizzard Uninstaller\.exe\"?\s.*?--uid=([A-Za-z0-9_.-]{1,60})", str(values.get("UninstallString") or ""), re.I)
        if not found or found[1] == "battle.net" or not values.get("InstallLocation"):
            continue
        uid = found[1]
        out.append({"key": uid, "name": clean_title(values.get("DisplayName")) or uid, "dir": str(values["InstallLocation"]),
                    "last": played.get(uid.replace(".", "_"), played.get(uid, 0)), "url": f"battlenet://game/{uid}"})
    return out


def ea_games(entries):
    """The games the EA app installed: their uninstall entry runs a Cleanup.exe under Common Files\\EAInstaller, and names
    the game's program as its icon, the same program the EA app's own shortcut starts."""
    out = []
    for key, values in entries.items():
        exe = icon_program(values.get("DisplayIcon"))
        if "\\eainstaller\\" not in str(values.get("UninstallString") or "").lower() or not values.get("InstallLocation") \
                or not exe.lower().endswith(".exe"):
            continue
        name = clean_title(values.get("DisplayName"))
        gid = re.sub(r"[^A-Za-z0-9-]", "", key).lower()[:60]
        if name and gid:
            out.append({"key": gid, "name": name, "dir": str(values["InstallLocation"]), "program": exe})
    return out


def rockstar_games(entries):
    """The games the Rockstar Games Launcher installed: their uninstall entry runs uninstall.exe -uninstall=<title>. The
    launcher starts each one by its folder, as its own shortcuts do."""
    titles, launcher = [], None
    for values in entries.values():
        found = re.search(r"uninstall\.exe\"?\s.*?-uninstall=([A-Za-z0-9_]{1,40})", str(values.get("UninstallString") or ""), re.I)
        folder = str(values.get("InstallLocation") or "").rstrip("\\/")
        if not found or not folder or "rockstar" not in str(values.get("Publisher") or "").lower():
            continue
        if found[1] == "launcher":
            launcher = folder
        else:
            titles.append((found[1], values, folder))
    out = []
    for title, values, folder in titles:
        start = {"program": str(Path(launcher) / "LauncherPatcher.exe"), "args": f'-launchTitleInFolder "{folder}"'} if launcher \
            else {"program": icon_program(values.get("DisplayIcon")), "args": ""}
        if start["program"]:
            out.append({"key": title, "name": clean_title(values.get("DisplayName")) or title, "dir": folder, **start})
    return out


def ubisoft_games(installs, entries):
    """The games of Ubisoft Connect: Launcher\\Installs\\<id> holds the folder, the uninstall entry "Uplay Install <id>" the name."""
    out = []
    for gid, values in installs.items():
        folder = str(values.get("InstallDir") or "")
        if not gid.isdigit() or not folder:
            continue
        name = clean_title((entries.get(f"Uplay Install {gid}") or {}).get("DisplayName")) or Path(folder.replace("\\", "/").rstrip("/")).name or gid
        out.append({"key": gid, "name": name, "dir": folder, "url": f"uplay://launch/{gid}/0"})
    return out


def riot_folders(platform=None):
    platform = platform or sys.platform
    if platform == "win32":
        return [Path(os.environ.get("ProgramData") or r"C:\ProgramData") / "Riot Games"]
    if platform == "darwin":
        return [Path("/Users/Shared/Riot Games")]
    return []


def small_text(path):
    try:
        return path.read_text("utf-8", errors="replace") if path.is_file() and path.stat().st_size <= MAX_FILE else ""
    except OSError:
        return ""


def same_folder(a, b):
    return str(a).replace("\\", "/").rstrip("/").casefold() == str(b).replace("\\", "/").rstrip("/").casefold()


def riot_client_ok(top, client, uninstall):
    """Any account of the PC can create the folder RiotClientInstalls.json is in, so the program it names is trusted only when
    Windows lists it as the one that uninstalls a Riot game, or when the file belongs to this user or to root."""
    if sys.platform == "win32":
        programs = (re.match(r'\s*(?:"([^"]+)"|(.+?\.exe)(?:\s|$))', str(v.get("UninstallString") or ""), re.I) for v in uninstall.values())
        return Path(client).name.casefold() == "riotclientservices.exe" and any(m and same_folder(m[1] or m[2], client) for m in programs)
    try:
        return (Path(top) / "RiotClientInstalls.json").stat().st_uid in (0, os.getuid())
    except OSError:
        return False


def riot_games(top, uninstall):
    """The games of the Riot Client. Metadata/<product>.<patchline>/<product>.<patchline>.product_settings.yaml names each
    game's folder, RiotClientInstalls.json the Riot Client that starts it with --launch-product and --launch-patchline.
    Riot keeps that file for games that are not installed, so Windows must list the game too."""
    top = Path(top)
    try:
        clients = json.loads(small_text(top / "RiotClientInstalls.json") or "{}")
    except ValueError:
        clients = {}
    clients = clients if isinstance(clients, dict) else {}
    linked = clients.get("associated_client") if isinstance(clients.get("associated_client"), dict) else {}
    out = []
    for entry in sorted(entries(top / "Metadata", FOLDER_ENTRIES, [FOLDER_ENTRIES]), key=lambda e: e.name):
        product, _, line = entry.name.rpartition(".")
        if not RIOT_PART.fullmatch(product or "-") or not RIOT_PART.fullmatch(line) or product == "riot_client":
            continue
        found = re.search(r"^product_install_full_path:[ \t]*['\"]?([^'\"\r\n]+?)['\"]?[ \t]*$",
                          small_text(Path(entry.path) / f"{entry.name}.product_settings.yaml"), re.M)
        if not found:
            continue
        folder = found[1]
        if sys.platform == "win32" and f"Riot Game {entry.name}" not in uninstall:
            continue
        client = next((str(c) for f, c in linked.items() if same_folder(f, folder)), None) or clients.get("rc_default") or clients.get("rc_live")
        if not client or not riot_client_ok(top, client, uninstall):
            continue
        name = RIOT_NAMES.get(product) or product.replace("_", " ").title()
        out.append({"key": entry.name, "name": name if line == "live" else f"{name} ({line.upper()})", "dir": folder, "program": str(client),
                    "args": f"--launch-product={product} --launch-patchline={line}"})
    return out


def read_rows(db, query):
    """The rows a query gives from a launcher's sqlite database, read without writing to it. [] when the file or the table is missing."""
    import sqlite3

    if not Path(db).is_file():
        return []
    try:
        con = sqlite3.connect(f"file:{quote(Path(db).as_posix(), safe='/:')}?mode=ro", uri=True, timeout=1)
    except sqlite3.Error:
        return []
    try:
        return con.execute(query).fetchall()
    except sqlite3.Error:
        return []
    finally:
        con.close()


def amazon_folders(home=None, platform=None):
    if (platform or sys.platform) != "win32":
        return []
    return [Path(os.environ.get("LOCALAPPDATA") or Path(home or Path.home()) / "AppData" / "Local") / "Amazon Games" / "Data" / "Games" / "Sql"]


def amazon_games(db):
    """The games Amazon Games installed, from its GameInstallInfo.sqlite."""
    out = []
    for gid, name, folder in read_rows(db, "SELECT Id, ProductTitle, InstallDirectory FROM DbSet WHERE Installed = 1"):
        if EPIC_PART.fullmatch(str(gid or "")) and name:
            out.append({"key": str(gid), "name": clean_title(name), "dir": str(folder or "") or None, "url": f"amazon-games://play/{gid}"})
    return out


def itch_folders(home=None, platform=None):
    home, platform = Path(home or Path.home()), platform or sys.platform
    if platform == "win32":
        return [Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming") / "itch"]
    if platform == "darwin":
        return [home / "Library" / "Application Support" / "itch"]
    return [Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "itch", home / ".var" / "app" / "io.itch.itch" / "config" / "itch"]


def itch_games(db):
    """The games the itch app installed, from butler's database: each cave is one install, its verdict names the folder and
    the program to start."""
    rows = read_rows(db, "SELECT g.id, g.title, g.classification, c.verdict, c.last_touched_at, c.seconds_run, c.custom_install_folder, "
                         "c.install_folder_name, l.path FROM caves c JOIN games g ON g.id = c.game_id LEFT JOIN install_locations l ON l.id = c.install_location_id")
    out = []
    for gid, title, kind, verdict, last, seconds, custom, sub, location in rows:
        if not isinstance(gid, int) or not title or str(kind or "") not in ITCH_KINDS:
            continue
        try:
            verdict = json.loads(verdict or "{}")
        except (ValueError, TypeError):
            verdict = {}
        verdict = verdict if isinstance(verdict, dict) else {}
        folder = str(verdict.get("basePath") or custom or (Path(location) / sub if location and sub else "") or "")
        found = next((c for c in verdict.get("candidates") or [] if isinstance(c, dict) and c.get("path")), None)
        if not folder or not found:
            continue
        size = verdict.get("totalSize")
        out.append({"key": str(gid), "name": clean_title(title), "dir": folder, "program": str(Path(folder) / str(found["path"])),
                    "last": iso_stamp(last) if last else 0, "minutes": int(seconds) // 60 if isinstance(seconds, int) and seconds > 0 else 0,
                    "size": round(size / 1e9, 1) if isinstance(size, (int, float)) and 0 < size < 1e15 else 0})
    return out


CROCKFORD = "0123456789abcdefghjkmnpqrstvwxyz"


def publisher_hash(publisher):
    """The 13 characters Windows appends to a package's family name, computed from its publisher."""
    bits = int.from_bytes(hashlib.sha256(publisher.encode("utf-16-le")).digest()[:8], "big") << 1
    return "".join(CROCKFORD[(bits >> (60 - 5 * i)) & 31] for i in range(13))


def appx_manifest(text):
    """Name, family, application id and logo of a Microsoft Store game from its appxmanifest.xml, or None."""
    from xml.etree import ElementTree

    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError:
        return None
    local = lambda el: el.tag.rsplit("}", 1)[-1]
    first = lambda name: next((el for el in root.iter() if local(el) == name), None)
    identity, app = first("Identity"), first("Application")
    if identity is None or app is None:
        return None
    package, publisher, app_id = identity.get("Name") or "", identity.get("Publisher") or "", app.get("Id") or ""
    if not re.fullmatch(r"[A-Za-z0-9.-]{3,50}", package) or not publisher or not re.fullmatch(r"[A-Za-z][A-Za-z0-9.]{0,63}", app_id):
        return None
    visual = next((el for el in app.iter() if local(el) == "VisualElements"), None)
    names = [visual.get("DisplayName") if visual is not None else None, (first("DisplayName").text if first("DisplayName") is not None else None)]
    name = next((n.strip() for n in names if n and n.strip() and not n.startswith("ms-resource:")), None)
    logos = [visual.get(k) for k in ("Square150x150Logo", "Square44x44Logo") if visual is not None and visual.get(k)]
    if first("Logo") is not None and first("Logo").text:
        logos.append(first("Logo").text)
    return {"name": name, "family": f"{package}_{publisher_hash(publisher)}", "app": app_id, "logos": logos}


def game_config_name(text):
    """The shown name in a MicrosoftGame.config, used when the appxmanifest only names a resource."""
    from xml.etree import ElementTree

    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError:
        return None
    for el in root.iter():
        if el.tag.rsplit("}", 1)[-1] == "ShellVisuals" and el.get("DefaultDisplayName"):
            return el.get("DefaultDisplayName").strip() or None
    return None


def gaming_roots(data):
    """The game folders a drive's .GamingRoot file lists, relative to that drive."""
    if len(data) < 8 or data[:4] != b"RGBX":
        return []
    return [p for p in data[8:].decode("utf-16-le", errors="ignore").split("\x00") if p.strip()]


def xbox_folders():
    if sys.platform != "win32":
        return []
    import psutil

    out = []
    try:
        drives = [Path(d.mountpoint) for d in psutil.disk_partitions() if d.fstype and "cdrom" not in d.opts]
    except OSError:
        drives = []
    for drive in drives:
        marker = drive / ".GamingRoot"
        try:
            if marker.is_file() and marker.stat().st_size <= 4096:
                out += [drive / p.lstrip("\\/") for p in gaming_roots(marker.read_bytes())]
        except OSError:
            continue
    default = Path("C:\\XboxGames")
    return out if out else [default]


def logo_file(content, logo):
    """A manifest's logo path, or the scaled copy Windows ships (StoreLogo.scale-200.png for StoreLogo.png)."""
    inner = Path(logo.replace("\\", "/"))
    # a logo named by a network or outside path is never touched: asking a \\server share for it would sign this PC in there
    if inner.anchor or ".." in inner.parts:
        return None
    path = Path(content) / inner
    if path.is_file():
        return path
    try:
        scaled = sorted(path.parent.glob(f"{path.stem}.*{path.suffix}"), key=lambda p: [int(n) for n in re.findall(r"\d+", p.name)] or [0])
    except OSError:
        return None
    return scaled[-1] if scaled else None


LIBRARY_SOURCES = ("steam", "shortcut", "epic", "gog", "xbox", "heroic", "lutris", "riot", "battlenet", "ea", "ubisoft", "amazon", "itch", "rockstar")
PHOTO = re.compile(r"[0-9a-f]{24}\.(?:webp|jpg|png|gif)")
MAX_LIBRARIES, MAX_PROGRAMS, MAX_HIDDEN = 50, 200, 2000


def clean_libraries(raw):
    """The libraries as the editor sends them, kept in the one shape DashHub reads back: a name, the launchers whose games
    it holds, the programs added to it and the games hidden from it."""
    out, ids, pids = [], set(), set()
    for lib in raw if isinstance(raw, list) else []:
        if not isinstance(lib, dict) or len(out) >= MAX_LIBRARIES:
            continue
        lid = str(lib.get("id") or "")
        if not re.fullmatch(r"[0-9a-f]{8}", lid) or lid in ids:
            lid = secrets.token_hex(4)
        ids.add(lid)
        programs = []
        for program in lib.get("programs") if isinstance(lib.get("programs"), list) else []:
            if not isinstance(program, dict) or len(programs) >= MAX_PROGRAMS:
                continue
            path = str(program.get("path") or "").strip()[:1000]
            if not path:
                continue
            pid = str(program.get("id") or "")
            if not re.fullmatch(r"[0-9a-f]{12}", pid) or pid in pids:
                pid = secrets.token_hex(6)
            pids.add(pid)
            cover = str(program.get("cover") or "")
            name = str(program.get("name") or "").strip() or Path(unquote_path(path).replace("\\", "/")).stem or path
            programs.append({"id": pid, "name": name[:120], "path": path, "process": str(program.get("process") or "")[:200],
                             "cover": cover if PHOTO.fullmatch(cover) else ""})
        sources = lib.get("sources") if isinstance(lib.get("sources"), list) else []
        hidden = lib.get("hidden") if isinstance(lib.get("hidden"), list) else []
        out.append({"id": lid, "name": str(lib.get("name") or "").strip()[:60] or "Library",
                    "sources": [s for s in LIBRARY_SOURCES if s in sources], "programs": programs,
                    "hidden": sorted({h[:200] for h in hidden if isinstance(h, str) and h})[:MAX_HIDDEN]})
    return out


def pick(games, libraries, chosen=(), programs_only=False):
    """The games a widget shows from the libraries it names, all of them when it names none, in the order of games. Programs keep the order of their libraries."""
    libs = [lib for lib in libraries if not chosen or lib["id"] in chosen]
    shown, order = set(), []
    for lib in libs:
        own = [f"custom:{p['id']}" if isinstance(p, dict) else p for p in lib["programs"]]
        order += own
        hidden = set(lib["hidden"])
        shown |= {g["id"] for g in games if g["id"] not in hidden
                  and (g["id"] in own or (not programs_only and g["source"] in lib["sources"]))}
    found = [g for g in games if g["id"] in shown]
    return sorted(found, key=lambda g: order.index(g["id"])) if programs_only else found


def is_uri(target):
    # C:\Games is a path, not a link with the scheme "c"
    return bool(URI.match(target)) and not re.match(r"[A-Za-z]:[\\/]", target)


def expand(path):
    return Path(os.path.expandvars(os.path.expanduser(unquote_path(path))))


def image_type(path):
    return IMAGE_TYPES.get(Path(path).suffix.lower())

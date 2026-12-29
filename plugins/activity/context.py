"""Resolve a foreground application without collecting its window title or path."""
from collections import OrderedDict
import ctypes
from fnmatch import fnmatchcase
from itertools import islice
import json
import os
from pathlib import Path
import re
import stat
import sys
import threading
import time

import psutil

from .exclusions import Exclusions

PROCESS_LIMIT = 128
PROJECT_LIMIT = 128
LIBRARY_LIMIT = 8
RULE_LIMIT = 256
HEADS = "refs/heads/"
CATEGORIES = ("development", "gaming", "navigation", "communication", "work", "study",
              "creation", "music", "entertainment", "system", "other")
TITLE_SEPARATOR = re.compile(r"\s+(?:-|–|—|\|)\s+")
BAD_LABEL = re.compile(r"[\x00-\x1f\x7f]")
BLIZZARD_PRODUCTS = {"wow": "World of Warcraft", "wow_classic": "World of Warcraft Classic",
                     "pro": "Overwatch 2", "d3": "Diablo III", "fenris": "Diablo IV",
                     "s2": "StarCraft II", "w3": "Warcraft III: Reforged", "hsb": "Hearthstone"}
XBOX_ID = re.compile(r'<Identity\b[^>]{0,512}\bName="([\w.-]{1,128})"', re.I)
XBOX_NAME = re.compile(r'\bDisplayName="([^"\r\n]{1,128})"', re.I)
STEAM_FIELD = re.compile(r'"(appid|name|installdir)"\s*"([^"\r\n]{1,256})"', re.I)
LANGUAGE = {
    "py": "Python", "pyw": "Python", "ipynb": "Jupyter", "js": "JavaScript", "jsx": "JavaScript",
    "mjs": "JavaScript", "cjs": "JavaScript", "ts": "TypeScript", "tsx": "TypeScript", "mts": "TypeScript",
    "java": "Java", "kt": "Kotlin", "kts": "Kotlin", "scala": "Scala", "groovy": "Groovy",
    "cs": "C#", "fs": "F#", "vb": "Visual Basic", "cpp": "C++", "hpp": "C++", "cc": "C++", "cxx": "C++",
    "c": "C", "rs": "Rust", "go": "Go", "rb": "Ruby", "php": "PHP", "dart": "Dart",
    "swift": "Swift", "m": "Objective-C", "mm": "Objective-C++", "sql": "SQL", "sol": "Solidity",
    "r": "R", "jl": "Julia", "lua": "Lua", "luau": "Luau", "gd": "GDScript", "nim": "Nim",
    "zig": "Zig", "el": "Emacs Lisp", "vim": "Vim script", "ex": "Elixir", "exs": "Elixir", "erl": "Erlang",
    "clj": "Clojure", "hs": "Haskell", "ml": "OCaml", "fsx": "F#", "sh": "Shell", "bash": "Shell",
    "zsh": "Shell", "fish": "Fish", "ps1": "PowerShell", "bat": "Batch", "vue": "Vue",
    "svelte": "Svelte", "html": "HTML", "htm": "HTML", "css": "CSS", "scss": "SCSS",
    "json": "JSON", "yaml": "YAML", "yml": "YAML", "toml": "TOML", "xml": "XML", "md": "Markdown",
    "tex": "LaTeX", "tf": "Terraform", "proto": "Protocol Buffers",
}
EDITOR_GROUPS = {
    "vscode": (
        ("Visual Studio Code", "code", "code-insiders", "visual studio code", "visual studio code - insiders", "com.visualstudio.code"),
        ("VSCodium", "codium", "vscodium", "com.vscodium.codium"),
        ("Cursor", "cursor", "com.todesktop.230313mzl4w4u92"),
        ("Windsurf", "windsurf", "com.exafunction.windsurf"),
    ),
    "jetbrains": (
        ("IntelliJ IDEA", "idea", "idea64", "intellij idea", "com.jetbrains.intellij", "com.jetbrains.intellij.ce", "com.jetbrains.intellij-idea-community"),
        ("PyCharm", "pycharm", "pycharm64", "com.jetbrains.pycharm", "com.jetbrains.pycharm.ce"),
        ("WebStorm", "webstorm", "webstorm64", "com.jetbrains.webstorm"),
        ("CLion", "clion", "clion64", "com.jetbrains.clion"),
        ("Rider", "rider", "rider64", "com.jetbrains.rider"),
        ("PhpStorm", "phpstorm", "phpstorm64", "com.jetbrains.phpstorm"),
        ("GoLand", "goland", "goland64", "com.jetbrains.goland"),
        ("RubyMine", "rubymine", "rubymine64", "com.jetbrains.rubymine"),
        ("DataGrip", "datagrip", "datagrip64", "com.jetbrains.datagrip"),
        ("Android Studio", "studio", "studio64", "android studio", "com.google.android.studio"),
    ),
    "prefixed": (
        ("Visual Studio", "devenv", "visual studio"),
        ("Xcode", "xcode", "com.apple.dt.xcode"),
        ("Eclipse", "eclipse", "org.eclipse.eclipse"),
        ("Zed", "zed", "zed-preview", "dev.zed.zed"),
        ("Sublime Text", "sublime_text", "sublime text", "com.sublimetext.4"),
        ("Notepad++", "notepad++"),
        ("Kate", "kate", "org.kde.kate"),
    ),
    "terminal": (
        ("Vim", "vim", "gvim", "macvim", "org.vim.macvim"),
        ("Neovim", "neovim", "nvim", "nvim-qt", "neovide"),
        ("Emacs", "emacs", "emacsclient", "org.gnu.emacs"),
        ("Helix", "hx", "helix"),
        ("Terminal", "terminal", "com.apple.terminal"),
        ("Command Prompt", "cmd"), ("PowerShell", "powershell", "pwsh"),
        ("Windows Terminal", "windowsterminal", "microsoft.windows.terminal"),
        ("GNOME Terminal", "gnome-terminal-server", "gnome-terminal", "org.gnome.terminal"),
        ("Console", "kgx", "org.gnome.console"), ("Konsole", "konsole", "org.kde.konsole"),
        ("xterm", "xterm"), ("Kitty", "kitty"), ("Alacritty", "alacritty"), ("WezTerm", "wezterm-gui", "org.wezfurlong.wezterm"),
        ("Ghostty", "ghostty", "com.mitchellh.ghostty"), ("iTerm2", "iterm2", "com.googlecode.iterm2"),
    ),
    "engine": (
        ("Unity", "unity", "com.unity3d.unityeditor5.x"),
        ("Unreal Engine", "unrealeditor", "ue4editor", "unreal editor"),
        ("Godot", "godot", "godot4", "org.godotengine.godot"),
        ("Roblox Studio", "robloxstudiobeta", "robloxstudio", "roblox studio"),
    ),
}
WORKSPACE = re.compile(r"(?: \((?:workspace|espace de travail|arbeitsbereich|área de trabajo|area di lavoro|espaço de trabalho)\))?(?: \[[^\[\]:]+:[^\[\]]*\])?$", re.I)
TERMINAL_EDITORS = frozenset(("vim", "nvim", "emacs", "hx"))
TERMINAL_TITLE = re.compile(r"^(vim|nvim|emacs|hx)\s+([^\r\n]+)$", re.I)
EDITORS = {alias: (alias_set[1], alias_set[0], kind)
           for kind, aliases in EDITOR_GROUPS.items() for alias_set in aliases
           for alias in (alias_set[0].casefold(), *alias_set[1:])}
APPLICATIONS = {
    "navigation": (
        ("Google Chrome", "chrome", "google-chrome", "chrome-stable", "google chrome", "com.google.chrome"),
        ("Firefox", "firefox", "firefox-bin", "org.mozilla.firefox"),
        ("Microsoft Edge", "msedge", "microsoft edge", "com.microsoft.edgemac"),
        ("Safari", "safari", "com.apple.safari"), ("Brave", "brave", "brave-browser", "com.brave.browser"),
        ("Chromium", "chromium", "org.chromium.chromium"), ("Vivaldi", "vivaldi", "com.vivaldi.vivaldi"),
        ("Opera", "opera"), ("Arc", "arc", "company.thebrowser.browser"),
        ("Zen Browser", "zen", "zen-browser", "zen browser", "app.zen_browser.zen"), ("LibreWolf", "librewolf", "io.gitlab.librewolf-community"),
        ("Waterfox", "waterfox", "net.waterfox.waterfox"), ("Floorp", "floorp", "one.ablaze.floorp"), ("Thorium", "thorium", "thorium-browser"),
    ),
    "communication": (
        ("Discord", "discord", "com.discordapp.discord"), ("Slack", "slack", "com.tinyspeck.slackmacgap"),
        ("Microsoft Teams", "ms-teams", "teams", "microsoft teams", "com.microsoft.teams2"),
        ("Zoom", "zoom", "zoom.us", "us.zoom.xos"), ("Telegram", "telegram", "org.telegram.desktop"),
    ),
    "work": (
        ("Microsoft Word", "winword", "microsoft word"), ("Microsoft Excel", "excel", "microsoft excel"),
        ("Microsoft PowerPoint", "powerpnt", "microsoft powerpoint"), ("LibreOffice", "libreoffice", "soffice.bin", "soffice"),
        ("Notion", "notion"), ("Obsidian", "obsidian", "md.obsidian"),
    ),
    "study": (("Anki", "anki"), ("Zotero", "zotero", "org.zotero.zotero"), ("GeoGebra", "geogebra")),
    "creation": (
        ("OBS Studio", "obs64", "obs", "obs studio", "com.obsproject.studio"),
        ("Blender", "blender", "org.blender.blender"), ("GIMP", "gimp", "org.gimp.gimp"),
        ("Photoshop", "photoshop", "adobe photoshop"), ("DaVinci Resolve", "resolve", "davinci resolve"),
        ("Adobe Premiere Pro", "adobe premiere pro", "premiere pro"), ("Krita", "krita", "org.kde.krita"),
    ),
    "music": (("Spotify", "spotify", "com.spotify.client"), ("Apple Music", "music", "com.apple.music")),
    "entertainment": (("VLC", "vlc", "org.videolan.vlc"), ("Plex", "plex"), ("Steam", "steam")),
    "system": (
        ("File Explorer", "explorer"), ("Finder", "finder", "com.apple.finder"), ("Nautilus", "nautilus", "org.gnome.nautilus"),
        ("Dolphin", "dolphin", "org.kde.dolphin"), ("System Settings", "systemsettings", "system settings", "com.apple.systempreferences"),
    ),
    "gaming": (
        ("Counter-Strike 2", "cs2"), ("Fortnite", "fortniteclient-win64-shipping"),
        ("Minecraft", "minecraft", "minecraft.windows", "prismlauncher-minecraft"),
        ("Genshin Impact", "genshinimpact"), ("Honkai: Star Rail", "starrail"),
        ("Escape from Tarkov", "escapefromtarkov"), ("osu!", "osu!"),
        ("Microsoft Flight Simulator", "flightsimulator", "flightsimulator2024"),
        ("Roblox", "robloxplayerbeta", "robloxplayer"), ("VALORANT", "valorant-win64-shipping"),
        ("Overwatch 2", "overwatch"), ("League of Legends", "league of legends"),
        ("World of Warcraft", "wow", "wowclassic"), ("Rocket League", "rocketleague"),
    ),
}
KNOWN = {alias: (aliases[1], aliases[0], category)
         for category, group in APPLICATIONS.items() for aliases in group
         for alias in (aliases[0].casefold(), *aliases[1:])}


# Shown over a game that is still being played.
OVERLAYS = frozenset(("gameoverlayui", "gameoverlayui64", "gamebar", "gamebarftserver", "nvidia overlay", "nvidia share",
                      "overlay", "epicgamesoverlay", "eosoverlayrenderer-win64-shipping", "upc_overlay"))
UNREAL = re.compile(r"-(?:win64|win32|wingdk|winrt|winrts|wingrts|linux|mac)-shipping$", re.I)
HOME = re.compile(r"(?:[a-z]:)?(?:(?:/mnt/[a-z])?/(?:users|home)/[^/]+|/root)?/?", re.I)


def _key(value):
    return value.casefold() if isinstance(value, str) else ""


def _basename(value):
    return re.split(r"[/\\]", value.strip().rstrip("/\\"))[-1]


def _app(value):
    return re.sub(r"\.(exe|app)$", "", _basename(value), flags=re.I)


def _label(raw):
    return BAD_LABEL.sub("", raw).strip().replace("\u200b", "")[:96] if isinstance(raw, str) else ""


def _patterns(value):
    if isinstance(value, str):
        value = value.splitlines()
    return tuple(_key(v.strip())[:128] for v in islice(value, RULE_LIMIT) if isinstance(v, str) and v.strip()) if isinstance(value, (tuple, list)) else ()


def _match(patterns, *values):
    return any(fnmatchcase(value.casefold(), p) for p in patterns for value in values if value)


def _category(config, app_id, app, default):
    rules = config.get("rules")
    if isinstance(rules, str):
        rules = rules.splitlines()
    if not isinstance(rules, (tuple, list)):
        return default
    for rule in islice(rules, RULE_LIMIT):
        if isinstance(rule, str):
            pattern, _, category = rule.partition("=")
        elif isinstance(rule, dict):
            pattern, category = rule.get("app"), rule.get("category")
        else:
            continue
        category = _key(_label(category))
        if category and _match(_patterns([pattern]), app_id, app):
            return category
    return default


def _read_bytes(path, limit):
    try:
        # Metadata lives in regular files. Do not block on a FIFO named HEAD.
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
        with os.fdopen(fd, "rb") as file:
            st = os.fstat(file.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_size > limit:
                return b""
            content = file.read(limit + 1)
        return content if len(content) <= limit else b""
    except (OSError, ValueError):
        return b""


def _read(path, limit):
    return _read_bytes(path, limit).decode("utf-8-sig", errors="replace")


def _path(raw):
    if raw.startswith("\\") or raw.replace("\\", "/").startswith(("//", "/??/")):
        return None  # Do not probe a network share mentioned in a title.
    try:
        p = Path(raw)
        return p if p.is_absolute() and p.is_dir() else p.parent if p.is_absolute() and p.is_file() else None
    except (OSError, ValueError):
        return None


def _parsetitle(title, editor, style):
    pieces = TITLE_SEPARATOR.split(title.strip(" •●*\u200b"), maxsplit=6)
    if len(pieces) > 1 and (editor.casefold() in pieces[-1].casefold() or style in ("jetbrains", "engine")):
        if editor.casefold() in pieces[-1].casefold():
            pieces.pop()
    elif style == "vscode" and len(pieces) == 1:
        return "", "", ""
    file = project = rawpath = ""
    if style == "jetbrains":
        if len(pieces) > 1:
            project = pieces[0].split(" [", 1)[0].strip()
        candidates = reversed(pieces)
    elif style == "engine":
        if pieces and len(pieces) > 1:
            return "", _label(_basename(pieces[0])), ""
        return "", "", ""
    else:
        candidates = pieces
    file_index = None
    for candidate in candidates:
        candidate = candidate.strip(" •●*[]()")
        name = _basename(candidate)
        ext = name.rsplit(".", 1)[-1].casefold()
        if "." in name and ext in LANGUAGE and not BAD_LABEL.search(name):
            file, rawpath = _label(name), candidate
            file_index = next((i for i, piece in enumerate(pieces) if candidate in piece), None)
            break
    if not project and style in ("vscode", "prefixed") and len(pieces) >= 2:
        if file_index == 0:
            project = pieces[1]
        elif file_index == 1:
            project = pieces[0]
        if style == "vscode":
            project = WORKSPACE.sub("", project)
    if project.casefold() in ("welcome", "settings", "extensions", "untitled", editor.casefold()):
        project = ""
    return file, _label(_basename(project)), rawpath if rawpath != file else ""


def _memo(cache, key, read, limit, ttl=60):
    now = time.monotonic()
    value = cache.get(key)
    if value is None or now - value[0] >= ttl:
        value = (now, read())
        cache[key] = value
        if len(cache) > limit:
            cache.popitem(last=False)
    cache.move_to_end(key)
    return value[1]


def _git_root(path):
    if not path:
        return None, None
    for base in islice((path, *path.parents), 12):
        git = base / ".git"
        try:
            if git.is_dir():
                return base, git / "HEAD"
            link = _read(git, 1024) if git.is_file() else ""
            if link.startswith("gitdir: ") and "\x00" not in link:
                return base, base / link[8:].strip() / "HEAD"
        except OSError:
            return None, None
    return None, None


def _main_root(root):
    """The repository a worktree belongs to, so the same project keeps one name."""
    if root and (link := _read(root / ".git", 1024)).startswith("gitdir: ") and "\x00" not in link:
        folder = Path(os.path.normpath(root / link[8:].strip()))
        if folder.parent.name == "worktrees" and folder.parent.parent.name == ".git":
            return folder.parents[2]
    return root


def _branch(head):
    if head is None:
        return ""
    text = _read(head, 1024).strip()
    if text.startswith("ref: " + HEADS):
        name = text[5 + len(HEADS):]
        if re.fullmatch(r"[^\s\\:~^?*\[\]<>]+", name):
            return _label(name)
    return "(detached)" if re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", text) else ""


def _plain(path):
    return str(path).replace("\\", "/").rstrip("/")


def _prefix(path):
    return _plain(path).casefold()


def _mapped(path):
    """A network drive with a letter. One that is asleep or gone can take seconds to answer."""
    return bool(sys.platform == "win32" and re.match(r"[A-Za-z]:", path) and ctypes.windll.kernel32.GetDriveTypeW(path[:2] + "\\") == 4)


def _within(child, root):
    if not child or not root:
        return False
    p, base = _prefix(child), _prefix(root)
    return p == base or p.startswith(base + "/")


class ContextResolver:
    def __init__(self):
        self.processes = OrderedDict()
        self.projects = OrderedDict()
        self.steam = OrderedDict()
        self.names = OrderedDict()
        self.epic = OrderedDict()
        self.icon_lock = threading.Lock()
        self.icons = OrderedDict()
        self.icon_sources = OrderedDict()
        self.branches = OrderedDict()
        self.app_labels = OrderedDict()
        self.local_paths = OrderedDict()
        self.places = OrderedDict()
        self.known_games = OrderedDict()
        self.library = {}
        self.category = ""

    def clear(self):
        for cache in (self.processes, self.projects, self.steam, self.names, self.epic,
                      self.icon_sources, self.branches, self.app_labels, self.local_paths, self.places, self.known_games):
            cache.clear()
        with self.icon_lock:
            self.icons.clear()

    def _process(self, pid, editor):
        try:
            p = psutil.Process(pid)
            executable = p.exe()
        except (psutil.Error, OSError, ValueError):
            return "", ""
        try:
            cwd = p.cwd() if editor else ""
        except (psutil.Error, OSError):
            cwd = ""
        return executable, cwd

    @staticmethod
    def _steam_library(root):
        out = {}
        try:
            with os.scandir(root) as files:
                for entry in islice(files, 2048):
                    if not re.fullmatch(r"appmanifest_\d+\.acf", entry.name) or not entry.is_file(follow_symlinks=False):
                        continue
                    data = {k.casefold(): v for k, v in STEAM_FIELD.findall(_read(Path(entry.path), 256 * 1024))}
                    if data.get("appid", "").isdigit() and data.get("name") and data.get("installdir"):
                        out[_key(data["installdir"])] = ("steam:" + data["appid"], _label(data["name"]))
        except OSError:
            pass
        return out

    @staticmethod
    def _epic_library(root):
        out = {}
        try:
            with os.scandir(root) as files:
                for entry in islice(files, 256):
                    if not entry.name.endswith(".item") or not entry.is_file(follow_symlinks=False):
                        continue
                    try:
                        data = json.loads(_read(Path(entry.path), 256 * 1024))
                        folder, launch = data.get("InstallLocation"), data.get("LaunchExecutable")
                        app_id, name = data.get("AppName"), data.get("DisplayName")
                    except (ValueError, AttributeError):
                        continue
                    if all(isinstance(s, str) and s for s in (folder, launch, app_id, name)):
                        out[_prefix(folder + "/" + launch)] = ("epic:" + _key(_label(app_id)), _label(name))
        except OSError:
            pass
        return out

    @staticmethod
    def _windows_games():
        """The programs Windows itself has recognised as games on this PC, for the ones no launcher lists."""
        found = set()
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"System\GameConfigStore\Children") as store:
                for index in range(min(1000, winreg.QueryInfoKey(store)[0])):
                    try:
                        with winreg.OpenKey(store, winreg.EnumKey(store, index)) as game:
                            found.add(_prefix(str(winreg.QueryValueEx(game, "MatchedExeFullPath")[0])))
                    except OSError:
                        continue
        except (ImportError, OSError):
            pass
        return found

    def _listed_game(self, executable):
        stem = _app(executable)
        if _key(stem) in ("java", "javaw"):
            # The Java that the Minecraft launchers install for the game, and nothing else uses.
            return ("minecraft", "Minecraft") if "/java-runtime-" in _prefix(executable) else ("", "")
        for place in (executable, *islice(Path(executable).parents, 10)):
            if found := self.library.get(_prefix(place)):
                return found
        if UNREAL.search(stem) or sys.platform == "win32" and _prefix(executable) in _memo(self.known_games, "", self._windows_games, 1, 300):
            stem = UNREAL.sub("", stem)
            return "game:" + _key(stem)[:120], self._native_label(executable)[1] or _label(stem)
        return "", ""

    def _game(self, executable):
        if not executable:
            return "", ""
        parts = re.split(r"[/\\]", executable)
        folder = Path(executable).parent
        for i in range(len(parts) - 3):
            if parts[i].casefold() == "steamapps" and parts[i + 1].casefold() == "common":
                root = Path(executable).parents[len(parts) - i - 2]
                # The path array includes Linux's root or a Windows drive as its first part.
                client = _memo(self.steam, root, lambda: self._steam_library(root), LIBRARY_LIMIT, 120)
                result = client.get(_key(parts[i + 2]))
                if result:
                    return result
                return self._listed_game(executable)
        if sys.platform == "win32" and (programdata := os.environ.get("PROGRAMDATA")):
            root = Path(programdata) / "Epic/EpicGamesLauncher/Data/Manifests"
            client = _memo(self.epic, root, lambda: self._epic_library(root), 1, 120)
            result = client.get(_prefix(executable))
            if result:
                return result
        # These common library directory names are hints, not proof. Only a
        # nearby launcher metadata marker can promote an unrecognised binary.
        for parent in islice((folder, *folder.parents), 4):
            container = _key(parent.parent.name)
            if container in ("xboxgames", "xbox games"):
                launch = parent / "Content" / "MicrosoftGame.config"
                data = _read(launch, 128 * 1024) if launch.is_file() else ""
                identity, name = XBOX_ID.search(data), XBOX_NAME.search(data)
                if identity:
                    display = name[1] if name and not name[1].casefold().startswith("ms-resource:") else parent.name
                    return "xbox:" + _key(identity[1]), _label(display)
            if container in ("battle.net", "blizzard games"):
                manifest = parent / ".build.info"
                rows = _read(manifest, 64 * 1024).splitlines() if manifest.is_file() else []
                field = [column.partition("!")[0] for column in rows[0].split("|")] if rows else []
                if "Product" in field:
                    idx = field.index("Product")
                    for row in rows[1:33]:
                        value = row.split("|", maxsplit=48)
                        product = value[idx] if idx < len(value) else ""
                        if product in BLIZZARD_PRODUCTS:
                            return "battle.net:" + product, BLIZZARD_PRODUCTS[product]
            if container in ("gog games", "gog galaxy games"):
                try:
                    with os.scandir(parent) as entries:
                        for entry in islice(entries, 128):
                            if not re.fullmatch(r"goggame-\d+\.info", entry.name) or not entry.is_file(follow_symlinks=False):
                                continue
                            data = json.loads(_read(Path(entry.path), 128 * 1024))
                            ident, name = data.get("gameId"), data.get("name")
                            if str(ident).isdigit() and isinstance(name, str) and name:
                                return "gog:" + str(ident), _label(name)
                except (OSError, ValueError, AttributeError):
                    pass
        return self._listed_game(executable)

    @staticmethod
    def _native_label(executable):
        if not executable:
            return "", ""
        try:
            if sys.platform == "win32" and executable.lower().endswith(".exe"):
                import win32api

                for language, codepage in win32api.GetFileVersionInfo(executable, r"\VarFileInfo\Translation")[:4]:
                    prefix = f"\\StringFileInfo\\{language:04x}{codepage:04x}\\"
                    for key in ("FileDescription", "ProductName"):
                        value = win32api.GetFileVersionInfo(executable, prefix + key)
                        if isinstance(value, str) and value and ":" not in value:
                            return "", _label(_basename(value))
            elif sys.platform == "darwin" and ".app/Contents/MacOS/" in executable:
                import plistlib

                bundle = executable.split(".app/Contents/MacOS/", 1)[0] + ".app"
                content = _read_bytes(Path(bundle) / "Contents" / "Info.plist", 256 * 1024)
                if content:
                    info = plistlib.loads(content)
                    ident = _key(info.get("CFBundleIdentifier"))
                    display = info.get("CFBundleDisplayName") or info.get("CFBundleName") or _app(bundle)
                    return ident[:128], _label(_basename(display)) if isinstance(display, str) else ""
        except Exception:
            # Optional metadata can be inaccessible, absent, or malformed.
            pass
        return "", ""

    def _game_cached(self, executable):
        return _memo(self.names, executable, lambda: self._game(executable), PROCESS_LIMIT, 120) if executable else ("", "")

    def icon(self, app_id):
        """Look up a recently observed app, never an arbitrary path from a request."""
        source = self.icon_sources.get(app_id)
        if source is None or not source[0]:
            return None
        from dashhub.platform.apps import app_icon

        executable, process = source
        if sys.platform == "darwin" and ".app/Contents/MacOS/" in executable:
            executable = executable.split(".app/Contents/MacOS/", 1)[0] + ".app"
        with self.icon_lock:
            return _memo(self.icons, app_id, lambda: app_icon(executable, process), PROCESS_LIMIT, 900)

    def _branch(self, head):
        if head is None:
            return ""
        try:
            # Linux only moves the time of a file every few milliseconds, so two writes can share it.
            st = head.stat()
            stamp = st.st_mtime_ns, st.st_size
        except OSError:
            return ""
        prior = self.branches.get(head)
        if prior is None or prior[0] != stamp:
            prior = (stamp, _branch(head))
            self.branches[head] = prior
            if len(self.branches) > PROJECT_LIMIT:
                self.branches.popitem(last=False)
        self.branches.move_to_end(head)
        return prior[1]

    def place(self, folder, file=""):
        """The project of a folder. The event loop calls this, so a network drive is looked at in a thread: until it answers,
        the names in the path stand in for the repository."""
        key = (folder, os.path.dirname(file))
        if not any(map(_mapped, key)):
            return _memo(self.places, key, lambda: self._place(folder, file), PROJECT_LIMIT, 60)
        found = self.places.get(key)
        if found is None or time.monotonic() - found[0] >= 60:
            found = (time.monotonic(), found[1] if found else self._named(folder or key[1]))
            self.places[key] = found
            threading.Thread(target=self._look, args=(key, folder, file), daemon=True).start()
            if len(self.places) > PROJECT_LIMIT:
                self.places.popitem(last=False)
        return found[1]

    def _look(self, key, folder, file):
        self.places[key] = (time.monotonic(), self._place(folder, file))

    @staticmethod
    def _named(folder):
        parts = [part for part in _plain(folder).split("/")[1:] if part]
        return _label(parts[-1]) if parts else "", (folder, *parts)

    @staticmethod
    def _place(folder, file):
        for candidate in (folder, os.path.dirname(file)):
            path = _path(candidate) if candidate else None
            root = _git_root(path)[0]
            main = _main_root(root)
            if main and not HOME.fullmatch(_plain(main)) and main != Path.home():
                return _label(main.name), (main.name, root.name, str(main), str(root), str(path))
            if candidate and not HOME.fullmatch(_plain(candidate)) and path != Path.home() and candidate is folder:
                return _label(_basename(candidate)), (_basename(candidate), candidate)
        return "", (folder,)

    def resolve(self, window, config):
        self.category = ""
        app = _app(getattr(window, "app", "") or "")
        if not app:
            return None
        ident = _key(app)
        mode = config.get("mode", "standard")
        excluded = Exclusions(config)
        title = (getattr(window, "title", "") or "")[:512]
        wants_details = mode != "essential" or bool(excluded.rules["project"] or excluded.rules["any"])
        editor = EDITORS.get(ident)
        known = KNOWN.get(ident)
        exe = cwd = ""
        if pid := getattr(window, "pid", 0):
            exe, cwd = _memo(self.processes, (pid, ident, bool(editor and wants_details)),
                             lambda: self._process(pid, editor and wants_details), PROCESS_LIMIT, 15)
        if not editor and exe:
            editor = EDITORS.get(_key(_app(exe)))
        if not known and exe:
            known = KNOWN.get(_key(_app(exe)))
        if not known and ident in ("java", "javaw") and title.startswith("Minecraft"):
            known = KNOWN["minecraft"]
        launcher_id, game = self._game_cached(exe) if not editor and (not known or known[2] == "gaming") else ("", "")
        if launcher_id:
            app_id, display, default = launcher_id, game, "gaming"
        elif editor:
            app_id, display, kind = editor
            default = "system" if kind == "terminal" and app_id not in TERMINAL_EDITORS else "development"
        elif known:
            app_id, display, default = known
        else:
            native_id, native_name = (_memo(self.app_labels, exe, lambda: self._native_label(exe), PROCESS_LIMIT, 900)
                                      if exe else ("", ""))
            app_id, display, default = native_id or ident[:128], native_name or _label(app), "other"
        # Also kept for what is excluded, whose category decides if a controller or a film means someone is there.
        category = self.category = _category(config, app_id, display, default)
        if excluded.app(app_id, display, ident) or excluded.title(title, "navigation" in (default, category)):
            return None
        file = language = project = branch = ""
        observed_editor = editor[1] if editor else display if category == "development" else ""
        if wants_details and (editor or category == "development"):
            hint = TERMINAL_TITLE.fullmatch(title.strip()) if editor and editor[2] == "terminal" else None
            if hint:
                observed_editor = EDITORS[_key(hint[1])][1]
                title = hint[2]
            is_terminal = bool(editor and editor[2] == "terminal" and editor[0] not in TERMINAL_EDITORS)
            file, project, rawpath = _parsetitle(title, observed_editor, editor[2] if editor else "terminal")
            explicit = _memo(self.local_paths, rawpath, lambda: _path(rawpath), PROJECT_LIMIT, 15) if rawpath else None
            if is_terminal and not hint and not explicit:
                file = ""
            if editor and editor[2] == "terminal" and not explicit and title:
                # Only an exact, existing absolute path (never a shell command).
                explicit = _memo(self.local_paths, title, lambda: _path(title), PROJECT_LIMIT, 15) if Path(title).is_absolute() else None
            candidate = explicit or (_memo(self.local_paths, cwd, lambda: _path(cwd), PROJECT_LIMIT, 15)
                                     if cwd and not _within(exe, cwd) and not _within(Path.home(), cwd) else None)
            root, head = (_memo(self.projects, candidate, lambda: _git_root(candidate), PROJECT_LIMIT, 15)
                          if candidate else (None, None))
            if root and (explicit or not project or project.casefold() == root.name.casefold()):
                main = _main_root(root)
                if excluded.project(str(root), root.name, str(main)):
                    return None
                project = _label(main.name)
                branch = self._branch(head)
            if excluded.project(project, str(explicit) if explicit else ""):
                return None
            if file:
                language = LANGUAGE.get(file.rsplit(".", 1)[-1].casefold(), "")
            if hint and (project or language) and default == "system":
                category = _category(config, app_id, display, "development")
            if mode != "advanced" or config.get("file_history") is not True or excluded.kind("files"):
                file = ""
        if excluded.category(category):
            return None
        if mode == "essential":
            project = language = branch = ""
        if exe:
            self.icon_sources[app_id] = (exe, ident)
            self.icon_sources.move_to_end(app_id)
            if len(self.icon_sources) > PROCESS_LIMIT:
                self.icon_sources.popitem(last=False)
        return dict(app=display, app_id=app_id, category=category, project=project,
                    language=language, editor=observed_editor if mode != "essential" and category == "development" else "",
                    branch=branch, game=display if category == "gaming" else "", file=file)

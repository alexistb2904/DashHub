"""What DashHub sets up in the games of this PC: its app in Assetto Corsa, and the telemetry the others turn on in a file."""
import json
import os
import re
import sys
from pathlib import Path

from . import acc
from .assetto import EXES as KUNOS
from .model import process

APP = Path(__file__).resolve().parent / "ac_app"
APP_FILES = ("manifest.ini", "DashHub.lua", "icon.png")
MARK = b"AUTHOR = DashHub"
ACC_PORT, LOCAL = 9000, "127.0.0.1"
F1_YEARS = (2023, 2024, 2025)
XML = ("hardware_settings_config.xml", "hardware_settings_config_vr.xml")
ATTRIBUTE = r"""\b(\w+)\s*=\s*(["'])(.*?)\2"""
UDP_TAG, ACC_KEY = re.compile(r"<udp\b[^>]*?/?>"), re.compile(r'("(?:upd|udp)ListenerPort"\s*:\s*)\d+')
VDF_PATH = re.compile(r'"path"\s+"([^"]+)"')
MAX_FILE = 4 << 20
BACKUP = ".dashhub-backup"
# Where DashHub listens when the usual port is the one of another program
SHARED_PORTS = range(20787, 20887)
SIMHUB, SIMHUB_PORT = "simhubwpf.exe", 20777


class Refused(ValueError):
    """The key of the text that says why, and its values."""

    def __init__(self, key, **values):
        super().__init__(key)
        self.key, self.values = key, values


def steam_libraries():
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            root = Path(winreg.QueryValueEx(key, "SteamPath")[0])
        text = (root / "steamapps" / "libraryfolders.vdf").read_text("utf-8", "replace")
    except OSError:
        return []
    return [root, *(Path(p.replace("\\\\", "\\")) for p in VDF_PATH.findall(text))]


def read(path):
    with path.open("rb") as f:
        data = f.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise Refused("setup_unreadable", path=path)
    return data


def write(path, data):
    """The file as it was before DashHub stays next to it, once."""
    backup, fresh = path.with_name(path.name + BACKUP), path.with_name(path.name + ".dashhub-new")
    try:
        if not backup.exists():
            fresh.write_bytes(path.read_bytes())
            fresh.replace(backup)
        fresh.write_bytes(data)
        fresh.replace(path)
    finally:
        fresh.unlink(missing_ok=True)


class Setup:
    """One game. `game` is the line of the setup sheet it belongs to."""

    exes = ()
    title = ""

    def __init__(self, port, folder=None):
        self.port, self.folder = port, folder

    def path(self):
        """The folder or the file to change, None when the game is not on this PC."""
        return None

    def state(self, path):
        """ready, installed, outdated (the app has a newer version), other (it sends somewhere else) or a problem."""
        raise NotImplementedError

    def install(self, path):
        raise NotImplementedError

    def sends(self, path):
        """The port of this PC the game sends to now, which only one program can listen on. None for a game that feeds several at once."""
        return None


class Corsa(Setup):
    id, game, title = "ac", "ac", "Assetto Corsa"

    @staticmethod
    def is_game(folder):
        return (folder / "acs.exe").is_file() and (folder / "content").is_dir()

    def path(self):
        if self.folder and self.is_game(Path(self.folder)):
            return Path(self.folder)
        exe, running, _ = process([name for name, id in KUNOS.items() if id == "ac"])
        places = [running] if exe and running else []
        return next((p for p in places + [lib / "steamapps" / "common" / "assettocorsa" for lib in steam_libraries()] if self.is_game(p)), None)

    @staticmethod
    def app(path):
        return path / "apps" / "lua" / "DashHub"

    def state(self, path):
        app = self.app(path)
        if os.path.normcase(os.path.realpath(app)) != os.path.normcase(self.app(Path(os.path.realpath(path)))):
            # A link to a folder outside of the game
            return "taken"
        there = app.exists() and any(app.iterdir())
        if there:
            manifest = app / "manifest.ini"
            if not manifest.is_file() or MARK not in read(manifest):
                return "taken"
        if not (path / "dwrite.dll").is_file() or not (path / "extension" / "config" / "data_manifest.ini").is_file():
            return "no_csp"
        if not there:
            return "ready"
        return "installed" if all((app / f).is_file() and read(app / f) == (APP / f).read_bytes() for f in APP_FILES) else "outdated"

    def install(self, path):
        app = self.app(path)
        app.mkdir(parents=True, exist_ok=True)
        # The manifest says that the folder is ours, so it goes first and a copy that stops halfway can be finished
        for name in APP_FILES:
            (app / name).write_bytes((APP / name).read_bytes())

    def remove(self, path):
        app = self.app(path)
        for name in reversed(APP_FILES):
            (app / name).unlink(missing_ok=True)
        if not any(app.iterdir()):
            app.rmdir()


class Competizione(Setup):
    id, game, title = "acc", "acc_cars", "Assetto Corsa Competizione"
    exes = tuple(name for name, id in KUNOS.items() if id == "acc")

    def path(self):
        path = acc.documents() / acc.CONFIG
        return path if path.is_file() else None

    def state(self, path):
        return "installed" if acc.settings(path)[0] else "ready"

    def install(self, path):
        raw = read(path)
        code = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-16-le" if raw[1:2] == b"\0" else "utf-8"
        text, found = ACC_KEY.subn(rf"\g<1>{ACC_PORT}", raw.decode(code))
        if not found:
            raise Refused("setup_unreadable", path=path)
        write(path, text.encode(code))


class Codemasters(Setup):
    """The udp line of hardware_settings_config.xml, and of the same file for VR."""

    def __init__(self, port, folder=None):
        super().__init__(port, folder)
        self.wanted = {"enabled": "true", "ip": LOCAL, "port": str(port), **self.more}

    def path(self):
        path = acc.documents() / "My Games" / self.title / "hardwaresettings" / XML[0]
        return path if path.is_file() else None

    @staticmethod
    def files(path):
        return [p for p in (path.with_name(name) for name in XML) if p.is_file()]

    @staticmethod
    def tag(text):
        found = UDP_TAG.search(text)
        return found and {k.lower(): v for k, _, v in re.findall(ATTRIBUTE, found[0])}

    def fits(self, tag):
        return all(tag.get(k, "").lower() == v for k, v in self.wanted.items())

    def state(self, path):
        # Latin-1 gives every byte back as it was
        tags = [self.tag(read(p).decode("latin-1")) for p in self.files(path)]
        if None in tags:
            return "unreadable"
        if all(map(self.fits, tags)):
            return "installed"
        return "other" if any(t.get("enabled") == "true" and (t.get("ip"), t.get("port")) != (LOCAL, str(self.port)) for t in tags) else "ready"

    def sends(self, path):
        tags = [self.tag(read(p).decode("latin-1")) or {} for p in self.files(path)]
        ports = [int(t["port"]) for t in tags if t.get("enabled") == "true" and t.get("ip") == LOCAL and t.get("port", "").isdecimal()]
        return next((p for p in ports if p != self.port), ports[0] if ports else None)

    def install(self, path):
        def edit(found):
            line = found[0]
            for key, value in self.wanted.items():
                line, there = re.subn(ATTRIBUTE.replace(r"\w+", key, 1), f'{key}="{value}"', line)
                if not there:
                    line = re.sub(r"\s*(/?>)$", rf' {key}="{value}"\1', line)
            return line
        for one in self.files(path):
            text = read(one).decode("latin-1")
            if not self.fits(self.tag(text) or {}):
                write(one, UDP_TAG.sub(edit, text, count=1).encode("latin-1"))


class Rally(Codemasters):
    id, game, title, more = "dr2", "dr2", "DiRT Rally 2.0", {"extradata": "3"}
    exes = ("dirtrally2.exe",)


def formula(year):
    short = year % 100

    class Formula(Codemasters):
        id, game, title, more = f"f1_{short}", "f1", f"F1 {short}", {"broadcast": "false", "sendRate": "60", "format": str(year)}
        exes = (f"f1_{short}.exe",)

        @staticmethod
        def tag(text):
            found = Codemasters.tag(text)
            return found and {**found, "sendRate": found.get("sendrate", "")}

        def fits(self, tag):
            """Any rate will do, and the season pack of F1 25 has a newer format."""
            form = tag.get("format", "")
            return super().fits({**tag, "sendRate": "60", "format": str(year) if form.isdigit() and int(form) >= F1_YEARS[0] else form})
    return Formula


class Beam(Setup):
    id, game, title = "beamng", "beamng", "BeamNG.drive"
    exes = ("beamng.drive.x64.exe", "beamng.drive.exe")

    def path(self):
        path = Path(os.environ.get("LOCALAPPDATA", ""), "BeamNG", "BeamNG.drive", "current", "settings", "cloud", "settings.json")
        return path if path.is_file() else None

    def _settings(self, path):
        data = json.loads(read(path).decode("utf-8-sig"))
        if not isinstance(data, dict):
            raise ValueError
        return data

    def _wanted(self):
        return {"protocols_outgauge_enabled": True, "protocols_outgauge_address": LOCAL, "protocols_outgauge_port": self.port}

    def _now(self, path):
        # BeamNG leaves out what still has its first value
        data = self._settings(path)
        return {k: data.get(k, first) for k, first in zip(self._wanted(), (False, LOCAL, 4444))}

    def state(self, path):
        now = self._now(path)
        return "installed" if now == self._wanted() else "other" if now["protocols_outgauge_enabled"] else "ready"

    def sends(self, path):
        on, ip, port = self._now(path).values()
        return port if on and ip == LOCAL and isinstance(port, int) else None

    def install(self, path):
        write(path, json.dumps({**self._settings(path), **self._wanted()}, ensure_ascii=False, indent=2).encode())


GAMES = (Corsa, Competizione, *map(formula, reversed(F1_YEARS)), Rally, Beam)
CHANGES = ("ready", "outdated", "other", "share")
REMOVES = ("installed", "outdated", "shared")


def simhub():
    return bool(process((SIMHUB,))[0]) or any(Path(os.environ[e], "SimHub", SIMHUB).is_file() for e in ("ProgramFiles(x86)", "ProgramFiles") if os.environ.get(e))


def look(one, shares, held, hub):
    """(path, state) of a game, "missing" when it is not on this PC. `held` says that another program has the port of DashHub, `hub` that SimHub is here."""
    try:
        path = one.path()
        state = one.state(path) if path else "missing"
        if state == "installed" and one.id in shares:
            state = "shared"
        elif state in ("installed", "other") and (to := one.sends(path)):
            # SimHub reads F1 and DiRT Rally on the port DashHub also starts with
            crowded = held or hub and to == SIMHUB_PORT and isinstance(one, Codemasters)
            if to != one.port or state == "installed" and crowded:
                state = "share"
        return path, state
    except (OSError, ValueError):
        return None, "unreadable"


def removable(one, state):
    return state == "shared" or one.id == "ac" and state in REMOVES


def rows(port, folder=None, shares=None, held=False):
    """`shares` is {id: {"to": the port of the other program, "at": the one of DashHub}}."""
    if sys.platform != "win32":
        return []
    out, shares, hub = [], shares or {}, simhub()
    for kind in GAMES:
        one = kind(port, folder)
        path, state = look(one, shares, held, hub)
        out.append({"id": one.id, "game": one.game, "name": one.title, "path": path and str(one.app(path) if state in ("installed", "outdated", "taken") and one.id == "ac" else path),
                    "state": state, "install": state in CHANGES, "remove": removable(one, state), "folder": one.id == "ac"})
    # A long list of games that are not here would hide the ones that are
    return [r for r in out if r["state"] != "missing" or r["folder"]]


def share(one, path, shares, held, holder):
    """The game sends to DashHub, which passes everything on to the port the game used. Returns (port of DashHub, shares)."""
    now, before = one.sends(path), shares.get(one.id)
    # After a change of port in DashHub the game still sends to the old one, which is not the one of the other program
    to = before["to"] if before and now == before["at"] else now
    port = one.port
    if held or to == port:
        used = {port, to, *(s["to"] for s in shares.values())}
        port = next((p for p in SHARED_PORTS if p not in used and holder(p) is None), None)
        if port is None:
            raise Refused("port_taken", port=SHARED_PORTS[0])
    type(one)(port).install(path)
    return port, {**shares, one.id: {"to": to, "at": port}}


def change(id, what, port, folder=None, shares=None, held=False, holder=lambda port: None):
    """Installs or removes. Returns (port of DashHub, shares), and raises Refused with the text to show."""
    shares = shares or {}
    kind = next((k for k in GAMES if k.id == id), None)
    if not kind or sys.platform != "win32" or what not in ("install", "remove"):
        raise Refused("setup_missing", game=id)
    one = kind(port, folder)
    path, state = look(one, shares, held, simhub())
    if not path:
        raise Refused("setup_missing", game=one.title)
    if one.exes and process(one.exes)[0]:
        # The game writes its settings when it closes, over ours
        raise Refused("setup_running", game=one.title)
    try:
        if what == "install" and state == "share":
            return share(one, path, shares, held, holder)
        if what == "install" and state in CHANGES:
            one.install(path)
        elif what == "remove" and state == "shared":
            kind(shares[id]["to"]).install(path)
            return port, {k: v for k, v in shares.items() if k != id}
        elif what == "remove" and removable(one, state):
            one.remove(path)
        elif state not in ("installed", "shared"):
            raise Refused(f"setup_state_{state}")
        return port, shares
    except Refused:
        raise
    except (OSError, ValueError):
        raise Refused("setup_refused", path=path) from None

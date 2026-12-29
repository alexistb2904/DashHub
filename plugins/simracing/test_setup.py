import asyncio
import importlib.util
import json
import os
import re
import struct
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree

from aiohttp import web

HERE = Path(__file__).resolve().parent
os.environ["DASHHUB_DATA"] = str(Path(tempfile.mkdtemp()).resolve())
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
spec = importlib.util.spec_from_file_location("simracing_setup_pkg", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)
from simracing_setup_pkg import acc, assetto, games  # noqa: E402

PORT = 20777
F1_LINE = '<udp enabled="false" broadcast="false" ip="127.0.0.1" port="20777" sendRate="20" format="2023" yourTelemetry="restricted" onlineNames="off" />'


def refused(id, what="install", folder=None):
    try:
        games.change(id, what, PORT, folder)
    except games.Refused as e:
        return e.key
    return None


def state(id, folder=None, port=PORT):
    return next((r["state"] for r in games.rows(port, folder) if r["id"] == id), None)


def test_page():
    """The page the Lua app declares is the one assetto.py reads."""
    lua = (HERE / "ac_app/DashHub.lua").read_text("utf-8")
    sizes, at, offsets = {"int": 4, "float": 4, "char": 1}, 0, {}
    for kind, name, dims in re.findall(r"^  (int|float|char) (\w+)((?:\[\d+\])*);", lua, re.M):
        offsets[name] = at
        size = sizes[kind]
        for n in re.findall(r"\d+", dims):
            size *= int(n)
        at += size
    assert at == assetto.APP_SIZE and offsets["driver"] == assetto.APP_NAMES and offsets["car"] == assetto.APP_MODELS
    text = (HERE / "assetto.py").read_text("utf-8")
    for block in ("APP_HEAD", "APP_CARS"):
        fields = re.search(rf'{block} = Layout\("([^"]+)"', text)[1]
        for name, offset in re.findall(r"(\w+)@(\d+)", fields):
            assert offsets[name] == int(offset), name
    assert int(re.search(r"VERSION = (\d+)", lua)[1]) == assetto.APP_VERSION
    assert games.MARK in (HERE / "ac_app/manifest.ini").read_bytes()


def page(tick=2, version=1):
    data = bytearray(assetto.APP_SIZE)
    struct.pack_into("<3i", data, 0, version, tick, 2)
    for i, place, x, spot, name, best in ((0, 2, 10.0, 0.5, "Ana", 0), (7, 1, 20.0, 0.75, "Zoé" + "é" * 22, 92000)):
        for at, value in ((16, 1), (1040, place), (2064, 3), (3088, 0), (4112, best), (5136, int(i == 7))):
            struct.pack_into("<i", data, at + i * 4, value)
        for at, value in ((6160, x), (7184, -x), (8208, spot)):
            struct.pack_into("<f", data, at + i * 4, value)
        for at, value in ((assetto.APP_NAMES, name), (assetto.APP_MODELS, "Audi R8")):
            raw = value.encode()[:48]
            data[at + i * 48:at + i * 48 + len(raw)] = raw
    return bytes(data)


def test_cars():
    now = [None]

    class Memory:
        @staticmethod
        def view(name):
            class View:
                def __enter__(self):
                    data = now[0]
                    return data and name == assetto.APP and (lambda at, size: data[at:at + size]) or None

                def __exit__(self, *_):
                    return False
            return View()
    real, assetto.shm = assetto.shm, Memory
    try:
        game = assetto.Assetto()
        game._share()
        assert game.cars() == [] and game.hint == "ac_app"
        now[0] = page()
        game._share()
        me, other = game.cars()
        assert me["me"] and (me["x"], me["z"], me["position"], me["lap"], me["best"], me["driver"], me["car"]) == (10.0, -10.0, 2, 4, None, "Ana", "Audi R8"), me
        assert not other["me"] and (other["id"], other["spot"], other["progress"], other["pit"], other["best"]) == (7, 0.75, 3.75, True, 92.0) and other["driver"].startswith("Zoé"), other
        assert "\ufffd" not in other["driver"] and game.hint is None
        now[0] = page(tick=3)
        game._share()
        assert len(game.cars()) == 2, "half written: the one before is still good"
        now[0] = page(version=0)
        game._share()
        assert game.cars() == [], "the app was stopped"
    finally:
        assetto.shm = real


def test_corsa(root):
    game = root / "elsewhere" / "assettocorsa"
    (game / "content").mkdir(parents=True)
    (game / "acs.exe").touch()
    assert state("ac") == "missing" and refused("ac") == "setup_missing"
    assert state("ac", game) == "no_csp" and refused("ac", folder=game) == "setup_state_no_csp" and not (game / "apps").exists()
    (game / "extension/config").mkdir(parents=True)
    (game / "extension/config/data_manifest.ini").touch()
    (game / "dwrite.dll").touch()
    app = game / "apps/lua/DashHub"
    assert state("ac", game) == "ready" and refused("ac", folder=game) is None and state("ac", game) == "installed"
    assert sorted(f.name for f in app.iterdir()) == sorted(games.APP_FILES)
    (app / "DashHub.lua").write_text("old")
    (app / "mine.txt").touch()
    assert state("ac", game) == "outdated" and refused("ac", folder=game) is None and state("ac", game) == "installed"
    assert refused("ac", "remove", game) is None and [f.name for f in app.iterdir()] == ["mine.txt"], "only what DashHub wrote goes"
    assert state("ac", game) == "taken" and refused("ac", folder=game) == "setup_state_taken" and refused("ac", "remove", game) == "setup_state_taken"
    outside = root / "outside"
    outside.mkdir()
    for name in games.APP_FILES:
        (outside / name).write_bytes((games.APP / name).read_bytes())
    (app / "mine.txt").unlink()
    app.rmdir()
    _winapi.CreateJunction(str(outside), str(app))
    assert state("ac", game) == "taken" and refused("ac", "remove", game) == "setup_state_taken" and len(list(outside.iterdir())) == 3, "a link leads out of the game"
    app.rmdir()
    app.mkdir()
    (app / "mine.txt").touch()
    library = root / "library"
    (library / "steamapps/common").mkdir(parents=True)
    game.rename(library / "steamapps/common/assettocorsa")
    games.steam_libraries = lambda: [root / "gone", library]
    assert state("ac", game) == "taken", "found in the Steam libraries when the chosen folder is gone"


def test_competizione(root):
    path = root / acc.CONFIG
    path.parent.mkdir(parents=True)
    for code in ("utf-16-le", "utf-16", "utf-8"):
        text = '{\r\n    "updListenerPort": 0,\r\n    "connectionPassword": "é secret",\r\n    "commandPassword": ""\r\n}'
        path.write_bytes(text.encode(code))
        assert state("acc") == "ready" and refused("acc") is None and state("acc") == "installed", code
        assert path.read_bytes().decode(code) == text.replace(": 0", ": 9000") and acc.settings(path) == (9000, "é secret"), code
    backup = path.with_name(path.name + games.BACKUP)
    assert backup.read_bytes().decode("utf-16-le").count(": 0") == 1, "the first original is the one kept"
    path.write_text("{}")
    assert refused("acc") == "setup_unreadable" and path.read_text() == "{}"
    path.write_text('{"updListenerPort": 0}')
    games.process = lambda names: ("acc.exe", None, 1) if "acc.exe" in names else (None, None, None)
    assert refused("acc") == "setup_running" and state("acc") == "ready"
    games.process = lambda names: (None, None, None)


def test_xml(root):
    def folder(name):
        out = root / "My Games" / name / "hardwaresettings"
        out.mkdir(parents=True)
        return out
    f1 = folder("F1 25")
    text = f"<config>\r\n\t<motion>\r\n\t\t{F1_LINE}\r\n\t</motion>\r\n\t<name x=\"caf\u00e9\"/></config>"
    for name in ("hardware_settings_config.xml", "hardware_settings_config_vr.xml"):
        (f1 / name).write_bytes(text.encode())
    assert state("f1_25") == "ready" and refused("f1_25") is None and state("f1_25") == "installed"
    wanted = text.replace('enabled="false"', 'enabled="true"').replace('sendRate="20"', 'sendRate="60"').replace('format="2023"', 'format="2025"')
    for name in ("hardware_settings_config.xml", "hardware_settings_config_vr.xml"):
        assert (f1 / name).read_bytes().decode() == wanted, (f1 / name).read_bytes().decode()
    main = f1 / "hardware_settings_config.xml"
    main.write_bytes(wanted.replace('format="2025"', 'format="2026"').replace('sendRate="60"', 'sendRate="20"').encode())
    assert state("f1_25") == "installed", "the season pack and any rate are fine"
    main.write_bytes(wanted.replace('port="20777"', 'port="20778"').encode())
    assert state("f1_25") == "share"
    assert games.change("f1_25", "install", PORT) == (PORT, {"f1_25": {"to": 20778, "at": PORT}}) and state("f1_25") == "installed"
    main.write_bytes(wanted.replace('ip="127.0.0.1"', 'ip="192.168.1.9"').encode())
    assert state("f1_25") == "other" and games.change("f1_25", "install", PORT) == (PORT, {}), "another device cannot be shared with"
    main.write_text("<udp enabled = 'false' ip='127.0.0.1' port='20777' format='2025' sendRate='20' broadcast='false'/>")
    (f1 / "hardware_settings_config - Copy.xml").write_text("<config/>")
    assert state("f1_25") == "ready" and refused("f1_25") is None and state("f1_25") == "installed"
    assert ElementTree.fromstring(main.read_text()).attrib == {"enabled": "true", "ip": "127.0.0.1", "port": "20777", "format": "2025", "sendRate": "60", "broadcast": "false"}
    main.write_text("<config/>")
    assert state("f1_25") == "unreadable" and refused("f1_25") == "setup_state_unreadable"

    rally = folder("DiRT Rally 2.0") / "hardware_settings_config.xml"
    rally.write_text('<motion_platform>\n<udp enabled="false" ip="127.0.0.1" port="20777" delay="1" />\n<custom_udp enabled="false" />\n</motion_platform>')
    assert state("dr2") == "ready" and refused("dr2") is None and state("dr2") == "installed"
    assert rally.read_text() == '<motion_platform>\n<udp enabled="true" ip="127.0.0.1" port="20777" delay="1" extradata="3"/>\n<custom_udp enabled="false" />\n</motion_platform>', rally.read_text()


def test_share(root):
    """SimHub on the usual port: the game goes to DashHub on another one, and comes back."""
    main = root / "My Games/F1 25/hardwaresettings/hardware_settings_config.xml"
    main.write_text(F1_LINE.replace('enabled="false"', 'enabled="true"').replace("2023", "2025"))
    assert state("f1_25") == "installed" and [r["state"] for r in games.rows(PORT, held=True) if r["id"] == "f1_25"] == ["share"]
    port, shares = games.change("f1_25", "install", PORT, None, {}, True, lambda p: "busy.exe" if p == 20787 else None)
    assert (port, shares) == (20788, {"f1_25": {"to": PORT, "at": 20788}}) and 'port="20788"' in main.read_text()
    assert [r["state"] for r in games.rows(port, None, shares) if r["id"] == "f1_25"] == ["shared"]
    assert [r["state"] for r in games.rows(30000, None, shares) if r["id"] == "f1_25"] == ["share"], "the port changed in DashHub"
    assert games.change("f1_25", "install", 30000, None, shares) == (30000, {"f1_25": {"to": PORT, "at": 30000}}), "the other program keeps its port"
    shares = {"f1_25": {"to": PORT, "at": 30000}}
    rally = root / "My Games/DiRT Rally 2.0/hardwaresettings/hardware_settings_config.xml"
    before = rally.read_text()
    games.simhub = lambda: True
    assert state("dr2") == "share", "SimHub listens on that port too"
    rally.write_text(before.replace('port="20777"', 'port="30000"'))
    assert [r["state"] for r in games.rows(30000, None, shares) if r["id"] == "dr2"] == ["installed"], "already away from SimHub"
    games.simhub = lambda: False
    assert games.change("f1_25", "remove", 30000, None, shares) == (30000, {}) and f'port="{PORT}"' in main.read_text()


async def test_relay():
    """Every packet reaches both ports, whatever game it comes from."""
    class Wire(list):
        def recvfrom(self, _):
            if not self.waiting:
                raise BlockingIOError
            return self.waiting.pop(0), ("127.0.0.1", 9)

        def sendto(self, data, to):
            self.append((data, to))
    p = object.__new__(mod.SimRacing)
    p.config = {"port": 20787, "forward": 5000, "share": {"f1_25": {"to": 20777, "at": 20787}, "dr2": {"to": 20787, "at": 20777}}}
    assert p.forwards == {5000, 20777} and p.always, "never back to itself"
    p.sock, p.out, p.passed, p.sender, p.udp = Wire(), Wire(), {}, None, []
    p.sock.waiting = [b"menu"]
    p.sock.__class__.__bool__ = lambda self: True
    p._drain(1.0)
    assert sorted(p.out) == [(b"menu", ("127.0.0.1", 5000)), (b"menu", ("127.0.0.1", 20777))]


def test_beam(root):
    os.environ["LOCALAPPDATA"] = str(root)
    path = root / "BeamNG/BeamNG.drive/current/settings/cloud/settings.json"
    path.parent.mkdir(parents=True)
    path.write_text('{"name":"é","fov":56.5}', "utf-8")
    assert state("beamng") == "ready" and refused("beamng") is None and state("beamng") == "installed"
    assert json.loads(path.read_text("utf-8")) == {"name": "é", "fov": 56.5, "protocols_outgauge_enabled": True, "protocols_outgauge_address": "127.0.0.1", "protocols_outgauge_port": PORT}
    path.write_text('{"protocols_outgauge_enabled":true}')
    assert state("beamng") == "share", "4444 is where it sends at first"
    port, shares = games.change("beamng", "install", PORT)
    assert (port, shares) == (PORT, {"beamng": {"to": 4444, "at": PORT}})
    assert games.change("beamng", "remove", PORT, None, shares) == (PORT, {}) and json.loads(path.read_text())["protocols_outgauge_port"] == 4444
    path.write_text("[]")
    assert state("beamng") == "unreadable" and refused("beamng") in ("setup_missing", "setup_state_unreadable") and path.read_text() == "[]"


async def test_routes(root):
    class Request(dict):
        def __init__(self, body=None, role="admin"):
            super().__init__(role=role)
            self.body = body

        async def json(self):
            return self.body

    class Store(dict):
        async def get(self, key):
            return dict.get(self, key)

        async def set(self, key, value):
            self[key] = value

    class Racing(mod.SimRacing):
        storage, port = Store(), PORT
        config, sock = {}, None

        def __init__(self):
            self.changing, self.host = asyncio.Lock(), self

        async def set_config(self, _, values):
            self.saved = values

        async def _held(self):
            return False

        def t(self, key, **values):
            text = json.loads((HERE / "locales/en.json").read_text("utf-8"))[key]
            return text.format(**values)
    p = Racing()
    for handler in (p._games, p._change):
        try:
            await handler(Request({"id": "ac", "do": "install"}, role="control"))
            raise AssertionError("for the owner only")
        except web.HTTPForbidden:
            pass
    rows = json.loads((await p._games(Request())).body)["rows"]
    assert rows[0]["id"] == "ac" and rows[0]["folder"] and all(r["text"] for r in rows), rows
    for body, text in (({"id": "ac", "do": "folder", "folder": str(root)}, "acs.exe"), ({"id": "ac", "do": "install"}, "didn't create"), ({"id": "nope", "do": "install"}, "nope"), ({}, ""), ([], "")):
        try:
            await p._change(Request(body))
            raise AssertionError(body)
        except web.HTTPBadRequest as e:
            assert text in e.text, e.text
    game = root / "library/steamapps/common/assettocorsa"
    await p._change(Request({"id": "ac", "do": "folder", "folder": str(game)}))
    assert p.storage[mod.FOLDER] == str(game)
    path = root / "BeamNG/BeamNG.drive/current/settings/cloud/settings.json"
    path.write_text('{"protocols_outgauge_enabled":true,"protocols_outgauge_port":63392}')
    row = next(r for r in json.loads((await p._change(Request({"id": "beamng", "do": "install"}))).body)["rows"] if r["id"] == "beamng")
    assert row["done"] and "63392" in row["text"] and row["remove"] == "Stop sharing" and p.saved == {"port": PORT} and p.config["share"]["beamng"]["to"] == 63392, row


def test_texts():
    code = (HERE / "games.py").read_text("utf-8")
    keys = {f"simracing.{k}" for k in re.findall(r'"(setup_[a-z_]+)"', code)} - {"simracing.setup_state_"}
    keys |= {f"simracing.setup_state_{s}" for s in ("missing", "ready", "installed", "outdated", "other", "share", "shared", "taken", "no_csp", "unreadable")}
    known = json.loads((HERE / "locales/en.json").read_text("utf-8"))
    assert keys <= known.keys(), keys - known.keys()


test_page()
test_cars()
test_texts()
asyncio.run(test_relay())
if sys.platform == "win32":
    import _winapi

    root = Path(tempfile.mkdtemp())
    acc.documents, games.steam_libraries, games.process = lambda: root, lambda: [], lambda names: (None, None, None)
    games.simhub = lambda: False
    os.environ["LOCALAPPDATA"] = str(root / "none")
    test_corsa(root)
    test_competizione(root)
    test_xml(root)
    test_share(root)
    test_beam(root)
    asyncio.run(test_routes(root))
else:
    assert games.rows(PORT) == []
print("simracing setup: ok")

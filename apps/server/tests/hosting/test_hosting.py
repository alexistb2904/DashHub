"""DashHub Server: a server without a screen, its editor, its screens and the PCs linked to it.

The first part tests the pieces alone (rights, passwords, certificates, the PC's own checks). The second part starts
real processes: a server and a PC in two data folders, linked over mutual TLS, and walks the whole path. Nothing
touches real hardware: power actions run with DASHHUB_LINK_DRY_POWER=1 and the Cast device is an address nobody owns."""

import asyncio
import contextlib
import ipaddress
import json
import os
import socket
import ssl
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from types import MethodType, SimpleNamespace
from unittest.mock import patch

import aiohttp
from aiohttp import web

SERVER = Path(__file__).resolve().parents[2]
ROOT = SERVER.parents[1]
sys.path.insert(0, str(SERVER))

from dashhub.displays import devices
from dashhub.hosting import permissions, pki  # noqa: E402
from dashhub.hosting.admin_auth import AdminAuth, Limits, network_allowed  # noqa: E402
from dashhub.hosting.link_client import LinkClient, parse_link  # noqa: E402
from dashhub.hosting.link_server import LinkHub, clean_catalog  # noqa: E402
from dashhub.dashboard.profiles import FORMAT, VERSION  # noqa: E402


def test_permissions():
    rec = permissions.PRESETS["recommended"]
    assert rec["control"] and rec["status"] and rec["sleep"] and not rec["shutdown"] and not rec["restart"] and not rec["commands"]
    assert permissions.preset_of(rec) == "recommended" and permissions.preset_of({}) == "none"
    assert permissions.preset_of(permissions.PRESETS["all"]) == "all"
    assert permissions.preset_of({**rec, "shutdown": True}) == "custom"
    assert permissions.clean({"control": 1, "nope": True}) == dict.fromkeys(permissions.RIGHTS, False)
    everything = permissions.PRESETS["all"]
    for never in ("windows.command", "windows.recycle", "windows.power", "windows.sleep", "flow.call", "agents.approve", "link.other"):
        assert not permissions.allowed(everything, never), never
    assert permissions.right_for("link.power", {"what": "shutdown"}) == "shutdown"
    assert permissions.right_for("link.power", {"what": "restart"}) == "restart"
    assert permissions.right_for("link.power", {"what": "sleep"}) == "sleep"
    assert permissions.right_for("link.command", {"name": "x"}) == "commands"
    assert permissions.right_for("keyboard.type") == "advanced" and permissions.right_for("windows.media") == "control"
    assert not permissions.allowed(rec, "link.power", {"what": "shutdown"}) and permissions.allowed(rec, "link.power", {"what": "sleep"})
    shared = permissions.shared_state({"system": {"cpu": 3}, "media": {"title": "Song", "path": "C:/secret.mp3"}, "windows": {"muted": True, "title": "x"}})
    assert shared == {"system": {"cpu": 3}, "media": {"title": "Song"}, "windows": {"muted": True}}


def test_aim():
    from dashhub.extensions.host import Host

    bound = lambda: permissions.MACHINE_PLUGINS  # noqa: E731
    same = lambda pid, target, device: (target, target, False)  # noqa: E731
    pc = SimpleNamespace(me="pc:0000000a", hub=None, bound=bound, relay_target=same)
    server = SimpleNamespace(me="server", hub=object(), bound=bound, relay_target=same)
    for host, target, name, want in [
        (pc, "pc:0000000a", "windows.mute", ("windows.mute", None)),
        (pc, "server", "windows.mute", ("windows.mute", "server")),
        (pc, "pc:0000000b", "media.next", ("pc-0000000b.media.next", "server")),
        (pc, "pc:0000000b", "flow.page", None),
        (server, "server", "system.lock", ("system.lock", None)),
        (server, "pc:0000000b", "windows.volume", ("pc-0000000b.windows.volume", None)),
        (server, None, "windows.mute", None),
    ]:
        token = devices.aim.set(target)
        try:
            assert Host.aimed(host, name) == want, (host.me, target, name)
        finally:
            devices.aim.reset(token)

    from dashhub.extensions.host import Aimed
    mute = {"type": "button", "actions": [{"do": "windows.mute"}]}
    remote = ({"active": "pc-0000000b.state.windows.muted"}, None)
    host = SimpleNamespace(me="server", hub=object(), state={"system": {"cpu": 5}, "pc-0000000b": {"online": False, "name": "Fixe", "state": {}}},
                           actions={"pc-0000000b.windows.mute": remote}, controls={}, bound=bound)
    seen = Aimed(host, "pc:0000000b")
    assert seen.blocked(mute) == "Fixe" and seen.blocked({"type": "clock"}) is None
    assert seen.blocked({"type": "system.stats"}) is None and seen.state["system"] == {"cpu": 5}, "the system readings come from the server"
    assert seen.blocked({"type": "text", "text": "{windows.volume}"}) == "Fixe"
    host.state["pc-0000000b"] = {"online": True, "name": "Fixe", "state": {"windows": {"muted": True}, "system": {"cpu": 70}}}
    seen = Aimed(host, "pc:0000000b")
    assert seen.blocked(mute) is None and seen.state["system"] == {"cpu": 70} and seen.state["windows"]["muted"]
    assert seen.actions.get("windows.mute") is remote and seen.actions.get("flow.page") is None

    from dashhub.dashboard import deck
    page = {"id": "p", "machine": "profile", "widgets": [{"id": "w"}]}
    piloted = {"tab": "0000000c", "wall": "server"}
    hub = SimpleNamespace(partners=SimpleNamespace(get=piloted.get), clients={"0000000d": {}, "0000000e": {}})
    hub.piloted = MethodType(LinkHub.piloted, hub)
    host = SimpleNamespace(me="server", hub=hub, deck_for=lambda device: {"pages": [page]})
    host.auto_of, host.pinned_of = MethodType(Host.auto_of, host), MethodType(Host.pinned_of, host)

    def machine_of(widget, device, by):
        return host.pinned_of(widget, device) or host.auto_of(device, by)
    assert machine_of({"id": "w"}, "tab", "pc:0000000b") == "pc:0000000b"
    assert machine_of({"id": "w"}, "tab", None) == "pc:0000000c"
    assert machine_of({"id": "w"}, "wall", None) == "server"
    assert machine_of({"id": "w"}, None, "pc:../etc") == "pc:0000000d", "linking another PC moves no screen"
    hub.clients = {}
    assert machine_of({"id": "w"}, "hall", None) == "server"
    cfg = deck.clean({"pages": [page], "profiles": [{"machine": "any"}, {"machine": "pc:0000000b"}, {"machine": "profile"}, {"machine": "x"}]})
    assert [p.get("machine") for p in cfg["profiles"]] == ["any", "pc:0000000b", None, None] and "machine" not in cfg["pages"][0]

    mirror = SimpleNamespace(server_deck={"profiles": [{"id": "a"}, {"id": "b", "machine": "pc:0000000b"}, {"id": "c", "machine": "any"}, {"id": "d", "machine": "server"}]},
                             client=SimpleNamespace(config={"permissions": {"status": True}}))
    pc = SimpleNamespace(me="pc:0000000a", mirror=mirror, deck={"profiles": [{"id": "e"}, {"id": "f", "machine": "pc:0000000a"}]})
    assert [p["id"] for p in Host.profiles(pc)] == ["e", "f", "a", "c"]
    mirror.client.config["permissions"]["status"] = False
    assert [p["id"] for p in Host.profiles(pc)] == ["e", "f"]


def test_relayed_extensions():
    from dashhub.core import i18n
    from dashhub.extensions import market
    from dashhub.builtin.timers import Timers
    from dashhub.extensions.host import Host
    from dashhub.core.paths import USER_PLUGINS
    from dashhub.web import _relayed_reply

    def ext(pid, version=None):
        return {"id": pid, "version": version, "name": pid.title(), "icon": "puzzle", "description": "", "category": "games", "missing": [],
                "widgets": [{"type": f"{pid}.friends", "label": "Friends", "may": [f"{pid}.launch"]}], "presets": []}
    offers = {"steam": {"meta": ext("steam"), "machines": ["pc:0000000b"]},
              "zzfar": {"meta": ext("zzfar", "v2"), "machines": ["pc:0000000b"]},
              "zzold": {"meta": ext("zzold", "v2"), "machines": ["pc:0000000b", "pc:0000000c"]}}
    clients = {"0000000b": {"name": "MRED", "extensions": [o["meta"] for o in offers.values()]}, "0000000c": {"name": "Den", "extensions": []}}
    host = Host.__new__(Host)
    hub = host.hub = SimpleNamespace(offers=lambda: offers, runs=lambda pid: False, partners={"wall": "server"}, clients=clients,
                                     online=lambda cid: (host.state.get(f"pc-{cid}") or {}).get("online"))
    hub.machine_for, hub.ext_status = MethodType(LinkHub.machine_for, hub), MethodType(LinkHub.ext_status, hub)
    hub.piloted = MethodType(LinkHub.piloted, hub)
    host.mirror, host.plugins, host.extension_errors, host.swapped, host.private_state_ids = None, {}, {}, {}, set()
    host.disabled, host.opted, host.actions, host.controls = set(), set(), {}, {}
    host._add(Timers, None)
    old = USER_PLUGINS / "zzold"
    old.mkdir(parents=True, exist_ok=True)
    try:
        entries = {e["id"]: e for e in host.manifest(admin=False)["plugins"]}
        steam, far, stale = entries["steam"], entries["zzfar"], entries["zzold"]
        assert entries["timer"]["machines"] == ["server"] and "relayed" not in entries["timer"]
        assert steam["relayed"] and steam["enabled"] and steam["machines"] == ["pc:0000000b"] and steam["actions"] == []
        assert steam["script"] == "/ext/steam/widget.js" and steam["widgets"][0]["fields"] == [], "the widget code is the server's bundled copy"
        assert "needs_install" not in steam and steam["strings"], steam
        assert far["script"] is None and far["style"] is None and far["needs_install"] == "install"
        assert stale["script"] is None and stale["needs_install"] == "update", "a copy at another version is not used"
        (old / market.RELEASE).write_text(json.dumps({"tag": "v2"}), encoding="utf-8")
        assert host.relay_folder("zzold", offers["zzold"]) == old
        assert host.relay_folder("../x", {"meta": {"version": "v2"}}) is None
    finally:
        (old / market.RELEASE).unlink(missing_ok=True)
        old.rmdir()

    assert host.bound() == permissions.MACHINE_PLUGINS | {"steam", "zzfar", "zzold"}
    for target, name, want in [("server", "steam.launch", ("pc-0000000b.steam.launch", None)),
                               ("pc:0000000c", "steam.launch", ("pc-0000000c.steam.launch", None)),
                               ("pc:0000000c", "zzfar.launch", None),
                               ("server", "zzold.launch", None),
                               ("server", "timer.start", None)]:
        token = devices.aim.set(target)
        try:
            assert host.aimed(name) == want, (target, name)
        finally:
            devices.aim.reset(token)
    friends = {"id": "w", "type": "steam.friends"}
    assert host.widget_may(friends, "steam.launch") and not host.widget_may(friends, "steam.quit")

    host.deck = {"pages": [{"id": "p", "widgets": [friends, {"id": "o", "type": "zzold.friends"}, {"id": "f", "type": "zzfar.friends"}]}]}
    host.state = {"pc-0000000b": {"online": True, "name": "MRED", "state": {}}, "pc-0000000b_steam": {"games": 3}}
    seen = host.seen_by(friends, None)
    assert seen.state["steam"] == {"games": 3} and seen.blocked(friends) is None, "the PC's state under its bare name"
    assert host.seen_by({"id": "o", "type": "zzold.friends"}, "wall").blocked({}) == i18n.t("core.pick_a_pc")
    assert host.seen_by({"id": "o", "type": "zzold.friends"}, None).target == "pc:0000000b", "Auto is the first linked PC"
    assert host.seen_by({"id": "f", "type": "zzfar.friends"}, None).blocked({}) == i18n.t("core.install_on_server")
    host.state["pc-0000000b"]["online"] = False
    assert host.seen_by(friends, None).blocked(friends) == "MRED"
    host.state["pc-0000000b"]["online"] = True
    offers["steam"]["machines"] = ["pc:0000000b", "pc:0000000c"]
    assert host.seen_by({**friends, "machine": "pc:0000000b"}, None).blocked(friends) is None
    offers["steam"]["machines"] = ["pc:0000000c"]
    assert host.seen_by({**friends, "machine": "pc:0000000b"}, None).pid is None, "a machine's own extension stays with its catalogue"
    offers["zzfar"]["machines"] = ["pc:0000000c"]
    seen = host.seen_by({"id": "f", "type": "zzfar.friends", "machine": "pc:0000000b"}, None)
    assert seen.target is None and seen.blocked({}) == i18n.t("core.pc_not_sharing", name="MRED", extension="Zzfar"), "never another PC than named"
    hub.partners = {"tab": "0000000c"}
    assert host.seen_by({"id": "o", "type": "zzold.friends"}, "tab").target == "pc:0000000c", "Auto is the screen's PC when it has it"

    png = _relayed_reply({"status": 200, "type": "image/png", "b64": "iVBORw=="}, {})
    assert png.body == b"\x89PNG" and png.content_type == "image/png"
    for bad in ({"status": 200, "type": "image/svg+xml", "b64": "PHN2Zz4="}, {"status": 200, "type": "image/png", "b64": "%%"}, {"status": 404}, None):
        try:
            _relayed_reply(bad, {})
            raise AssertionError(bad)
        except (web.HTTPBadGateway, web.HTTPServiceUnavailable, web.HTTPNotFound):
            pass


def test_admin_auth(folder):
    now = [1_000.0]
    auth = AdminAuth(folder / "admin.json", clock=lambda: now[0])
    code = auth.setup_code()
    assert code and len(code) == 14 and not auth.configured
    restarted = AdminAuth(folder / "admin.json", clock=lambda: now[0])
    assert restarted.setup_code(saved=code + "\n") == code, "the saved code survives a restart"
    assert AdminAuth(folder / "admin.json").setup_code(saved="AAAA-BBBB-CCCC") != "AAAA-BBBB-CCCC", "a stale saved code is replaced"
    auth = AdminAuth(folder / "admin.json", clock=lambda: now[0])
    code = auth.setup_code()
    try:
        auth.setup("WRONG-CODE-0000", "long enough password")
        raise AssertionError("a wrong setup code must be refused")
    except PermissionError:
        pass
    try:
        auth.setup(code, "short")
        raise AssertionError("a short password must be refused")
    except ValueError:
        pass
    token = auth.setup(code.lower().replace("-", ""), "correct horse battery")
    assert auth.configured and auth.session(token) and auth.setup_code() is None
    stored = json.loads((folder / "admin.json").read_text())
    assert "correct horse" not in json.dumps(stored) and token not in json.dumps(stored), "only hashes are stored"
    again = AdminAuth(folder / "admin.json", clock=lambda: now[0])
    assert again.session(token) and again.login("correct horse battery")
    cli = AdminAuth(folder / "admin.json", clock=lambda: now[0])
    cli.close_all()
    assert not again.session(token), "`admin sessions` signs out a running server's browsers"
    token = again.login("correct horse battery")
    fresh = cli.reset()
    assert not again.configured and not again.session(token), "`admin reset` reaches a running server"
    token = again.setup(fresh, "correct horse battery")
    assert cli.configured and cli.session(token)
    try:
        again.login("wrong")
        raise AssertionError
    except PermissionError:
        pass
    now[0] += 31 * 86400
    assert not again.session(token), "sessions end after 30 days"
    fresh = again.login("correct horse battery")
    again.close_session(fresh)
    assert not again.session(fresh)
    new_code = again.reset()
    assert new_code and not again.configured
    limits = Limits()
    for _ in range(Limits.FAILS):
        limits.failed("192.168.1.9", now=0)
    assert limits.blocked("192.168.1.9", now=1) and not limits.blocked("192.168.1.9", now=Limits.LOCKOUT + 1)
    assert network_allowed("192.168.1.4", "lan") and network_allowed("100.101.1.2", "lan") and network_allowed("127.0.0.1", "lan")
    assert not network_allowed("8.8.8.8", "lan") and network_allowed("8.8.8.8", "any") and not network_allowed("192.168.1.4", "local")


def test_pki(folder):
    authority = pki.Authority(folder / "pki", ["192.168.1.50", "dashhub.home"])
    authority.ensure()
    fp = authority.ca_fingerprint()
    assert len(fp) == 64
    assert oct((folder / "pki" / "ca.key").stat().st_mode & 0o777) == "0o600" or sys.platform == "win32"
    key, key_pem = pki.new_key()
    cert, cert_fp = authority.sign_request(pki.certificate_request(key, "PC Bureau"), "abcd1234")
    assert pki.pem_fingerprint(cert) == cert_fp
    authority.ensure()
    assert authority.ca_fingerprint() == fp, "the authority survives a restart"
    other = pki.Authority(folder / "other").ensure() or pki.Authority(folder / "other")
    assert other.ca_fingerprint() != fp
    found = parse_link(f"https://192.168.1.50:8771/link#ca={fp}&code=ABCD-EFGH")
    assert found == {"server": "https://192.168.1.50:8771", "ca": fp, "code": "ABCD-EFGH"}
    for bad in ("http://x/link#ca=" + fp + "&code=A", "https://x/link#code=A", f"https://x/link#ca={fp[:-1]}&code=A"):
        try:
            parse_link(bad)
            raise AssertionError(bad)
        except ValueError:
            pass
    hub = SimpleNamespace(clients={}, codes={}, sockets={}, authority=authority, save=lambda: None, _note=lambda *a: None)
    for name in ("new_code", "take_code"):
        setattr(hub, name, getattr(LinkHub, name).__get__(hub))
    code, _ = hub.new_code({"edit": True})
    cid, _ = LinkHub.pair(hub, code, "PC Bureau", "Windows", pki.certificate_request(key, "PC Bureau"))
    hub.clients[cid]["grants"]["edit"] = False
    old_fp = hub.clients[cid]["fingerprint"]
    code, _ = hub.new_code(None, cid)
    again, _ = LinkHub.pair(hub, code, "Other name", "Windows", pki.certificate_request(pki.new_key()[0], "PC Bureau"))
    assert again == cid and len(hub.clients) == 1, "linking again keeps the PC's id, so its tiles keep working"
    assert hub.clients[cid]["fingerprint"] != old_fp and hub.clients[cid]["name"] == "PC Bureau"
    assert hub.clients[cid]["grants"]["edit"] is False, "and its rights stay as they were"
    code, _ = hub.new_code(hub.clients[cid]["grants"], cid)
    del hub.clients[cid]
    back, _ = LinkHub.pair(hub, code, "PC Bureau", "Windows", pki.certificate_request(key, "PC Bureau"))
    assert back == cid and hub.clients[cid]["grants"]["edit"] is False, "unlinked on the PC first, it comes back under its id"
    try:
        LinkHub.pair(hub, code, "PC", "Windows", pki.certificate_request(key, "PC"))
        raise AssertionError("a code works once")
    except PermissionError:
        pass
    catalog = clean_catalog([{"id": "windows.command", "label": "x"}, {"id": "windows.media", "label": "Media", "fields": [{"key": "what"}]},
                             {"id": "bad"}, {"id": "link.power", "right": "shutdown", "label": "Power"}])
    assert [c["id"] for c in catalog] == ["windows.media", "link.power"], catalog


async def test_client_checks():
    ran = []

    async def media(what="play"):
        ran.append(("media", what))

    async def command(cmd="", admin=False):
        ran.append(("command", cmd))

    class FakeHost:
        actions = {"windows.media": ({"fields": [{"key": "what"}], "label": "m"}, media),
                   "windows.command": ({"fields": [{"key": "cmd"}, {"key": "admin"}], "label": "c"}, command)}
        plugins, state, clients = {}, {}, set()
        notes = []

        async def run(self, actions):
            out = {"client": [], "errors": []}
            for a in actions:
                meta, fn = self.actions[a["do"]]
                await fn(**{f["key"]: a[f["key"]] for f in meta["fields"] if f["key"] in a})
            return out

        def notify(self, *args, **kwargs):
            self.notes.append(args)

        def kick(self, *_):
            pass

        def observe_state(self, *_):
            return lambda: None

    client = LinkClient(FakeHost(), {"port": 1})
    client.save = lambda: None
    client.config["permissions"] = permissions.PRESETS["none"]
    out = await client.handle("windows.media", {"what": "play"})
    assert out["refused"] and not ran
    client.config["permissions"] = permissions.PRESETS["recommended"]
    out = await client.handle("windows.media", {"what": "play"})
    assert not out.get("refused") and ran == [("media", "play")]
    assert (await client.handle("windows.command", {"cmd": "rm -rf /"}))["refused"], "no free command line"
    assert (await client.handle("link.command", {"name": "backup"}))["refused"], "commands are off by default"
    client.config["permissions"] = {**permissions.PRESETS["recommended"], "commands": True}
    client.config["commands"] = [{"name": "backup", "cmd": "echo backup"}]
    assert (await client.handle("link.command", {"name": "unknown"}))["errors"]
    assert not (await client.handle("link.command", {"name": "backup"}))["errors"] and ran[-1] == ("command", "echo backup")
    assert (await client.handle("link.power", {"what": "shutdown"}))["refused"], "shutdown is off by default"
    client.config["permissions"] = {**client.config["permissions"], "shutdown": True}
    out = await client.handle("link.power", {"what": "shutdown", "delay": "30"})
    assert not out["errors"] and client.pending["what"] == "shutdown" and client.pending["delay"] == 30
    assert client.cancel_power(by="pc") and client.pending is None
    await asyncio.sleep(0)
    assert client.recent[0]["result"] == "cancelled_pc"
    client.config["permissions"] = permissions.PRESETS["recommended"]
    out = await client.handle("link.power", {"what": "hibernate", "delay": "30"})
    assert not out["errors"] and client.pending["what"] == "sleep", "hibernate is checked and run as sleep, never as shutdown"
    client.cancel_power(by="pc")
    for url in ("/api/admin/settings", "/p/hue/../../api/admin/settings", "/p/hue/%2e%2e/%2e%2e/api/admin/settings", "/p/hue/..%2f..%2fapi"):
        assert await client._choices(url) is None, url


def test_pages_after_link(folder):
    import dashhub.hosting.link_client as link_client

    class Host:
        mirror, actions = None, {}

    keep = link_client.MIRROR
    link_client.MIRROR = folder / "mirror.json"
    try:
        client = LinkClient(Host(), {"port": 1})
        client.save = lambda: None
        empty = {"pages": [{"id": "a", "widgets": []}]}
        full = {"pages": [{"id": "a", "widgets": [{"type": "clock"}]}]}
        for deck, expected in ((empty, "pc"), (full, "pc"), (None, "pc")):
            client.config.update(pages="pc", pages_set=False)
            client._received({"t": "mirror", "deck": deck})
            assert client.config["pages"] == expected and client.config["pages_set"] == (deck is not None), (deck, client.config)
        client.config.update(pages="server", pages_set=True)
        client._received({"t": "mirror", "deck": empty})
        assert client.config["pages"] == "server", "the owner's choice is never undone by the server's pages"
    finally:
        link_client.MIRROR = keep


async def test_rules_belong_to_their_pc(folder):
    hub = SimpleNamespace(clients={"0a1b2c3d": {}, "11112222": {}}, rules=devices.Rules(folder / "owned_rules.json"),
                          host=SimpleNamespace(publish=lambda *_: None), sockets={}, send_overview=lambda _: None)
    rule = {"op": "rule", "device": "0a1b2c3d/s:DECK", "pc": "11112222", "allow": False}
    every = dict.fromkeys(permissions.GRANTS, True)
    try:
        LinkHub._manage(hub, "11112222", every, rule)
        raise AssertionError("another PC set a rule on a PC's own screen")
    except PermissionError:
        pass
    assert LinkHub._manage(hub, "0a1b2c3d", dict.fromkeys(permissions.GRANTS, False), rule) == {"ok": True}
    assert hub.rules.denied() == {"0a1b2c3d/s:DECK": ["11112222"]}
    try:
        LinkHub._manage(hub, "0a1b2c3d", dict.fromkeys(permissions.GRANTS, False), {**rule, "device": "b:192.168.1.5"})
        raise AssertionError("a PC set a rule on the server's screen without the right")
    except PermissionError:
        pass


def test_partner_from_pc(folder):
    published = []
    hub = SimpleNamespace(clients={"0a1b2c3d": {}, "11112222": {}}, partners=devices.Partners(folder / "partners.json"),
                          host=SimpleNamespace(publish=lambda *a: published.append(a[0]), deck={}), sockets={}, send_overview=lambda _: None,
                          app={"settings": {"casts": [], "clients": [{"ip": "192.168.1.5", "can": "control"}]}})
    every, none = dict.fromkeys(permissions.GRANTS, True), dict.fromkeys(permissions.GRANTS, False)
    change = {"op": "partner", "device": "b:192.168.1.5", "pc": "11112222"}
    for grants, data in ((none, change), (every, {**change, "device": "0a1b2c3d/b:10.0.0.2"}), (every, {**change, "device": "11112222/b:10.0.0.3"})):
        try:
            LinkHub._manage(hub, "0a1b2c3d", grants, data)
            raise AssertionError(data)
        except PermissionError:
            pass
    assert hub.partners.map == {}
    for bad in ({**change, "pc": "deadbeef"}, {**change, "device": "..\\etc"}, {**change, "device": "b:192.168.1.99"}):
        try:
            LinkHub._manage(hub, "0a1b2c3d", every, bad)
            raise AssertionError(bad)
        except ValueError:
            pass
    assert hub.partners.map == {}
    assert LinkHub._manage(hub, "0a1b2c3d", every, change) == {"ok": True}
    assert hub.partners.map == {"b:192.168.1.5": "11112222"} and "deck" in published
    asked = []
    stop = {"op": "cast", "device": "c:192.168.1.7", "on": False}
    with patch("dashhub.routes.preferences.set_casting", lambda app, on, ip: asked.append((on, ip)) or ip == "192.168.1.7"):
        for grants, data, refused in ((none, stop, PermissionError), (every, {**stop, "device": "11112222/c:192.168.1.7"}, PermissionError),
                                      (every, {**stop, "device": "b:192.168.1.7"}, ValueError), (every, {**stop, "device": "c:192.168.1.8"}, ValueError)):
            try:
                LinkHub._manage(hub, "0a1b2c3d", grants, data)
                raise AssertionError(data)
            except refused:
                pass
        asked.clear()
        assert LinkHub._manage(hub, "0a1b2c3d", every, stop) == {"ok": True} and asked == [(False, "192.168.1.7")]
    LinkHub._manage(hub, "0a1b2c3d", every, {**change, "pc": ""})
    assert hub.partners.map == {}


async def test_roles_set_exact_grants():
    from dashhub.routes import hosting as routes

    hub = SimpleNamespace(clients={"0a1b2c3d": {"grants": dict.fromkeys(permissions.GRANTS, True)}}, save=lambda: None,
                          send_mirror=lambda _: None, send_actions=lambda _: None, send_overview=lambda _: None,
                          host=SimpleNamespace(publish=lambda *_: None), overview=lambda: {})
    hub.set_grants = lambda cid, grants: LinkHub.set_grants(hub, cid, grants)

    def request(body):
        async def read():
            return body
        return SimpleNamespace(app={"settings": {"_server": True}, "link_hub": hub, "admin_auth": None}, json=read,
                               match_info={"cid": "0a1b2c3d"})
    expected = {
        "screens": {"show": True, "control": True, "edit": False, "see_devices": False, "manage_devices": False, "manage_pcs": False},
        "editor": {"show": True, "control": True, "edit": True, "see_devices": True, "manage_devices": False, "manage_pcs": False},
        "admin": {"show": True, "control": True, "edit": True, "see_devices": True, "manage_devices": True, "manage_pcs": True},
    }
    for role in ("admin", "screens", "editor", "admin", "screens"):
        await routes.hosting_grants(request({"role": role}))
        assert hub.clients["0a1b2c3d"]["grants"] == expected[role], role
    try:
        await routes.hosting_grants(request({"role": "owner"}))
        raise AssertionError("an unknown role must be refused")
    except web.HTTPNotFound:
        pass
    assert hub.clients["0a1b2c3d"]["grants"] == expected["screens"]


def test_copy_pages():
    from dashhub.routes.hosting import copy_pages

    flow = SimpleNamespace(id="flow", builtin=True, declared=lambda _: {"page": ({"fields": [{"key": "page", "kind": "page"}]}, None)})
    host = SimpleNamespace(plugins={"flow": flow}, enabled=lambda _: True, widget_meta=lambda _: None)
    pc = {"pages": [{"id": "p1", "name": "Bureau", "widgets": [
        {"id": "w1", "type": "button", "actions": [{"do": "windows.command", "cmd": "x"}, {"do": "flow.page", "page": "p1"}]},
        {"id": "w2", "type": "clock"}, {"id": "w3", "type": "gallery", "source": "folder", "folder": "C:\\Users\\Nadia\\Pictures"}]}],
          "profiles": [], "sequences": []}
    fresh = {"pages": [{"id": "empty", "name": "Page", "widgets": []}], "profiles": []}
    assert copy_pages(fresh, pc, host, "PC Nadia") == 1
    assert [p["name"] for p in fresh["pages"]] == ["Bureau"], "the lone empty page makes way"
    frame = next(w for w in fresh["pages"][0]["widgets"] if w["type"] == "gallery")
    assert frame["source"] == "folder" and "folder" not in frame, "a folder of the PC is not carried to the server"
    assert "PC Nadia" in fresh["profiles"][0]["name"]
    filled = {"pages": [{"id": "a", "name": "Salon", "widgets": [{"id": "c", "type": "clock"}]}], "profiles": []}
    assert copy_pages(filled, pc, host, "PC Nadia") == 1
    assert [p["name"] for p in filled["pages"]] == ["Salon", "Bureau"], "a server with pages keeps them first"
    assert "machine" not in filled["pages"][1]
    aimed = {"pages": [{"id": "a", "name": "Salon", "widgets": [{"id": "c", "type": "clock"}]}], "profiles": []}
    copy_pages(aimed, pc, host, "PC Nadia", "pc:0a1b2c3d")
    assert [p.get("machine") for p in aimed["pages"]] == [None, "pc:0a1b2c3d"], "copied pages keep acting on the PC that sent them"
    assert [p.get("machine") for p in aimed["profiles"]] == ["pc:0a1b2c3d"], "and its profile follows that PC's apps"


def test_kept_pages_and_pc_actions(folder):
    from dashhub.dashboard import deck as deck_module
    from dashhub.hosting.link_server import _pc_actions
    from dashhub.routes import onboarding

    keep, deck_module.BACKUP = deck_module.BACKUP, folder / "deck.backup.json"
    try:
        mine = {"pages": [{"id": "a", "widgets": [{"id": "w", "type": "clock"}]}]}
        onboarding._keep({"pages": [{"id": "e", "widgets": []}]})
        assert not deck_module.BACKUP.exists(), "an empty page is not worth keeping"
        onboarding._keep(mine)
        template = {"pages": [{"id": "t", "widgets": [{"id": "x", "type": "clock"}]}]}
        onboarding._applied["rev"] = onboarding._pages_rev(template)
        onboarding._keep(template)
        assert json.loads(deck_module.BACKUP.read_text())["pages"][0]["id"] == "a", "the template does not cover the owner's pages"
    finally:
        deck_module.BACKUP, onboarding._applied["rev"] = keep, None
    plain = {"automations": [{"actions": [{"do": "flow.set"}]}]}
    aimed = {"automations": [{"actions": [{"do": "flow.if", "then": [{"do": "pc-0a1b2c3d.link.power", "what": "shutdown"}]}]}]}
    assert _pc_actions(plain) == [] and _pc_actions(aimed) != _pc_actions(plain), "nested PC actions count"


def test_pages_before_access():
    from dashhub.routes.base import refused_page
    from dashhub.routes.hosting import browser_language

    page = refused_page("192.168.1.9", True, "https://192.168.1.2:8771/edit").text
    assert "https://192.168.1.2:8771/edit" in page and "192.168.1.9" in page
    assert "loopback" not in refused_page("127.0.0.1", True, "https://192.168.1.2:8771/edit").text
    assert "192.168.1.9" in refused_page("192.168.1.9").text
    asked = lambda value: browser_language(SimpleNamespace(headers={"Accept-Language": value}))  # noqa: E731
    assert asked("de-CH;q=0.5, fr-FR,fr;q=0.9, en;q=0.8") == "fr"
    assert asked("xx, *;q=0.1") is None and asked("") is None


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def lan_address():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.168.0.1", 9))
            ip = s.getsockname()[0]
        except OSError:
            return None
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return None
    return ip if address.is_private and not address.is_loopback else None


class Process:
    def __init__(self, name, data, env):
        self.name, self.data, self.env = name, data, env
        self.proc = None
        self.log = data / "process.log"

    def start(self):
        out = self.log.open("a", encoding="utf-8")
        self.proc = subprocess.Popen([sys.executable, "-m", "dashhub"], cwd=SERVER, env={**os.environ, "LC_ALL": "en_US.UTF-8", **self.env, "DASHHUB_DATA": str(self.data)},
                                     stdout=out, stderr=subprocess.STDOUT)

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(15)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(5)

    def tail(self):
        return self.log.read_text("utf-8", "replace")[-4000:] if self.log.exists() else ""


async def until(check, timeout=30.0, what="condition", step=0.25):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        try:
            last = await check()
            if last:
                return last
        except (aiohttp.ClientError, OSError, asyncio.TimeoutError, ValueError, KeyError):
            pass
        await asyncio.sleep(step)
    raise AssertionError(f"timed out waiting for {what} (last: {last!r})")


def _fake_ha_module():
    source = (ROOT / "plugins" / "homeassistant" / "test_homeassistant.py").read_text("utf-8")
    source = source[:source.rindex("asyncio.run(main())")]
    keep = os.environ.get("DASHHUB_DATA")
    namespace = {"__file__": str(ROOT / "plugins" / "homeassistant" / "test_homeassistant.py"), "__name__": "fake_ha"}
    try:
        exec(compile(source, namespace["__file__"], "exec"), namespace)
    finally:
        if keep is None:
            os.environ.pop("DASHHUB_DATA", None)
        else:
            os.environ["DASHHUB_DATA"] = keep
    return namespace


async def fake_home_assistant():
    module = _fake_ha_module()
    TOKEN, FakeHA = module["TOKEN"], module["FakeHA"]
    fake = FakeHA()
    app = web.Application()
    app.router.add_get("/api/websocket", fake.socket)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    return fake, runner, f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}", TOKEN


ECHO_EXTENSION = '''
from pathlib import Path
from dashhub.api import Plugin, action, field
from dashhub.paths import DATA

class Echo(Plugin):
    id = "echo"
    name = "Echo"

    @action("touch", "Write a file on this PC", fields=[field("text", "Text")])
    async def touch(self, text=""):
        with (DATA / "echo.txt").open("a", encoding="utf-8") as f:
            f.write(text + "\\n")
        self.host.set_state("echo", {"last": text})
'''


async def end_to_end(base):
    lan = lan_address()
    server_port, tls_port, pc_port = free_port(), free_port(), free_port()
    server_data, pc_data = base / "server", base / "pc"
    server_data.mkdir()
    (pc_data / "extensions" / "echo").mkdir(parents=True)
    (pc_data / "extensions" / "echo" / "plugin.py").write_text(ECHO_EXTENSION, "utf-8")
    (pc_data / "settings.json").write_text(json.dumps({"port": pc_port, "pc_ip": "127.0.0.1", "onboarded": True, "autostart": False,
                                                        "language": "en"}), "utf-8")
    server_env = {"DASHHUB_MODE": "server", "DASHHUB_PORT": str(server_port), "DASHHUB_TLS_PORT": str(tls_port), "DASHHUB_LANGUAGE": "en"}
    if lan is None:
        print("No private address on this machine: the editor is opened from 127.0.0.1 with DASHHUB_ADMIN_FROM=any.", flush=True)
        server_env["DASHHUB_ADMIN_FROM"] = "any"
    server = Process("server", server_data, server_env)
    pc = Process("pc", pc_data, {"DASHHUB_LINK_DRY_POWER": "1", "DASHHUB_MODE": ""})
    fake, ha_runner, ha_url, ha_token = await fake_home_assistant()
    source = lan or "127.0.0.1"
    target = lan or "127.0.0.1"
    http = f"http://{target}:{server_port}"
    https = f"https://{target}:{tls_port}"
    local_pc = f"http://127.0.0.1:{pc_port}"
    jar = aiohttp.CookieJar(unsafe=True)
    try:
        server.start()
        async with aiohttp.ClientSession() as anon:
            async def healthy():
                async with anon.get(f"http://127.0.0.1:{server_port}/healthz") as r:
                    return r.status == 200
            await until(healthy, 40, "the server to start")

            async def setup_code():
                return (server_data / "server" / "setup-code.txt").read_text().strip()
            code = await until(setup_code, 20, "the setup code")
        assert code in server.tail(), "the setup code is printed in the log"

        connector = aiohttp.TCPConnector(local_addr=(source, 0), ssl=False)
        async with aiohttp.ClientSession(connector=connector, cookie_jar=jar) as device:
            ca_pem = await (await device.get(f"{https}/link/ca")).text()
            pinned = pki.client_context(ca_pem)
            fp = pki.pem_fingerprint(ca_pem)
            assert fp in server.tail()

            r = await device.get(f"{http}/")
            page = await r.text()
            assert r.status == 200 and f'href="{https}/login"' in page and 'id="password"' not in page, page[:300]
            r = await device.get(f"{https}/login", ssl=pinned)
            assert r.status == 200 and 'id="code"' in await r.text()
            r = await device.get(f"{https}/login", ssl=pinned, headers={"Accept-Language": "fr-FR,fr;q=0.9"})
            assert '<html lang="fr">' in await r.text(), "before the setup, the sign-in page speaks the browser's language"
            assert r.headers["Referrer-Policy"] == "same-origin", "with no-referrer, a browser posts the sign-in form with Origin: null"

            r = await device.get(f"{http}/edit", allow_redirects=False)
            assert r.status == 302 and r.headers["Location"].startswith("https://"), r.status
            r = await device.get(f"{https}/api/admin/hosting", ssl=pinned)
            assert r.status == 401
            async with aiohttp.ClientSession() as loop_session:
                r = await loop_session.get(f"https://127.0.0.1:{tls_port}/api/admin/settings", ssl=pinned, allow_redirects=False)
                assert r.status == 401, "the server's loopback is not an admin by itself"
            r = await device.post(f"{https}/api/login", json={"code": "AAAA-BBBB-CCCC", "password": "a long password"}, ssl=pinned)
            assert r.status == 403
            r = await device.post(f"{https}/api/login", json={"code": code, "password": "a long password 1"}, ssl=pinned,
                                  headers={"X-Forwarded-For": "203.0.113.9"})
            assert r.status == 403, "nothing that came through a reverse proxy may set up or open the editor"
            r = await device.post(f"{https}/api/login", json={"code": code, "password": "a long password 1"}, ssl=pinned)
            assert r.status == 200, await r.text()
            r = await device.get(f"{https}/api/admin/hosting", ssl=pinned, headers={"Forwarded": "for=203.0.113.9"})
            assert r.status == 401, "a session does not open the editor through a reverse proxy either"
            r = await device.get(f"{https}/edit", ssl=pinned)
            assert r.status == 200 and "<html" in (await r.text()).lower()
            hosting = await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json()
            assert hosting["mode"] == "server" and hosting["fingerprint"] == fp and hosting["pcs"] == []
            assert not (server_data / "server" / "setup-code.txt").exists(), "the setup code is gone once used"

            async with aiohttp.ClientSession() as loop_session:
                r = await loop_session.get(f"http://127.0.0.1:{server_port}/")
                page = await r.text()
                assert r.status == 403 and "loopback" not in page, page
            if lan:
                r = await device.get(f"{http}/")
                page = await r.text()
                assert r.status == 403 and f"{https}/edit" in page and source in page, page

            export = {"format": FORMAT, "version": VERSION, "profile": {"name": "Salon", "icon": "home", "apps": [], "trigger": "manual"},
                      "pages": [{"name": "Accueil", "widgets": [{"type": "clock", "x": 0, "y": 0, "w": 4, "h": 2}]}]}
            r = await device.post(f"{https}/api/admin/import/preview", json=export, ssl=pinned)
            assert r.status == 200 and (await r.json())["name"] == "Salon"
            r = await device.post(f"{https}/api/admin/import", json=export, ssl=pinned)
            assert r.status == 200, await r.text()
            imported = (await r.json())["profile"]
            r = await device.put(f"{https}/api/admin/settings", ssl=pinned,
                                 json={"clients": [{"ip": source, "name": "Tablette", "can": "control"}],
                                       "casts": [{"ip": "192.0.2.250", "name": "Salon TV", "show": ""}]})
            assert r.status == 200, await r.text()
            r = await device.get(f"{http}/")
            assert r.status == 200, "an allowed screen opens the dashboard over plain HTTP"
            manifest = await (await device.get(f"{http}/api/manifest")).json()
            assert manifest["access"] == "control" and manifest["hosting"] == "server"

            casts = await (await device.get(f"{https}/api/admin/cast", ssl=pinned)).json()
            assert casts["casts"][0]["ip"] == "192.0.2.250" and casts["casts"][0]["url"].startswith(f"http://")
            assert str(server_port) in casts["url"]
            r = await device.post(f"{https}/api/admin/cast", json={"ip": "192.0.2.250", "action": "uncast"}, ssl=pinned)
            assert r.status == 200 and (await r.json())["ok"] is False
            stopped = lambda body: [bool(c.get("paused")) for c in body["casts"]]
            read = lambda: device.get(f"{https}/api/admin/cast", ssl=pinned)
            assert stopped(await (await read()).json()) == [True]
            r = await device.put(f"{https}/api/admin/settings", json={"casts": [{"ip": "192.0.2.250", "name": "Salon TV 2", "show": ""}]}, ssl=pinned)
            assert r.status == 200 and stopped(await (await read()).json()) == [True], "an editor that saves the list doesn't start the screen again"
            r = await device.post(f"{https}/api/admin/cast", json={"ip": "192.0.2.251", "action": "uncast"}, ssl=pinned)
            assert r.status == 404

            pairing = await (await device.post(f"{https}/api/admin/hosting/pair", json={"grants": {"edit": True, "manage_pcs": False}},
                                               ssl=pinned)).json()
            assert pairing["fingerprint"] == fp and pairing["code"] in pairing["link"] and pairing["grants"]["edit"]
            pc.start()
            async with aiohttp.ClientSession() as owner:
                async def pc_ready():
                    async with owner.get(f"{local_pc}/api/admin/link") as r:
                        return r.status == 200
                await until(pc_ready, 40, "the PC to start")
                bad = pairing["link"].replace(fp, "0" * 64)
                r = await owner.post(f"{local_pc}/api/admin/link/pair", json={"link": bad, "name": "PC Bureau"})
                assert r.status == 502, "a PC refuses a server whose certificate is not the one in the link"
                link = pairing["link"].replace(target, "127.0.0.1") if lan else pairing["link"]
                r = await owner.post(f"{local_pc}/api/admin/link/pair", json={"link": link, "name": "PC Bureau", "preset": "recommended"})
                assert r.status == 200, await r.text()
                r = await owner.post(f"{local_pc}/api/admin/link/pair", json={"link": link, "name": "PC Bureau"})
                assert r.status in (403, 502), "a pairing code works once"
                linked = await (await owner.get(f"{local_pc}/api/admin/link")).json()
                assert linked["linked"] and linked["preset"] == "recommended"

                async def online():
                    data = await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json()
                    return data["pcs"] and data["pcs"][0]["online"] and data["pcs"][0]["actions"] and data["pcs"][0]
                desk = await until(online, 30, "the PC to come online on the server")
                assert desk["name"] == "PC Bureau" and desk["preset"] == "recommended"
                cid = desk["id"]
                manifest = await (await device.get(f"{https}/api/manifest", ssl=pinned)).json()
                remote = next(p for p in manifest["plugins"] if p["id"] == f"pc-{cid}")
                ids = {a["id"] for a in remote["actions"]}
                assert f"pc-{cid}.echo.touch" in ids and f"pc-{cid}.link.power" in ids
                assert f"pc-{cid}.windows.command" not in ids, "a free command line is never offered"

                run = lambda actions: device.post(f"{https}/api/admin/run", json={"actions": actions}, ssl=pinned)  # noqa: E731
                out = await (await run([{"do": f"pc-{cid}.echo.touch", "text": "bonjour"}])).json()
                assert out["errors"] == [], out
                assert (pc_data / "echo.txt").read_text().strip() == "bonjour"

                out = await (await run([{"do": f"pc-{cid}.link.power", "what": "shutdown"}])).json()
                assert out["errors"] and "PC Bureau" in out["errors"][0], out
                r = await device.put(f"{https}/api/admin/link/permissions", json={"preset": "all"}, ssl=pinned)
                assert r.status == 404, "a server has no way to grant itself rights on a PC"
                r = await owner.put(f"{local_pc}/api/admin/link/permissions", json={"preset": "none"})
                assert (await r.json())["preset"] == "none"

                async def refused():
                    out = await (await run([{"do": f"pc-{cid}.echo.touch", "text": "non"}])).json()
                    return out["errors"] and out
                await until(refused, 10, "the new rights to reach the server")
                assert "non" not in (pc_data / "echo.txt").read_text()

                rights = {**permissions.PRESETS["recommended"], "shutdown": True}
                await owner.put(f"{local_pc}/api/admin/link/permissions", json={"permissions": rights})

                async def may_shutdown():
                    data = await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json()
                    return data["pcs"][0]["permissions"]["shutdown"]
                await until(may_shutdown, 10, "the shutdown right")
                out = await (await run([{"do": f"pc-{cid}.link.power", "what": "shutdown", "delay": "60"}])).json()
                assert out["errors"] == [], out
                state = await (await owner.get(f"{local_pc}/api/admin/link")).json()
                assert state["pending"]["what"] == "shutdown" and state["pending"]["delay"] == 60
                await run([{"do": f"pc-{cid}.link.cancel_power"}])
                state = await (await owner.get(f"{local_pc}/api/admin/link")).json()
                assert state["pending"] is None and state["recent"][0]["result"] == "cancelled_server"

                await relay_checks(device, owner, https, http, pinned, local_pc, cid, source, pc_data)
                await layout_checks(device, owner, https, http, pinned, local_pc, cid, source)
                await source_checks(device, owner, https, http, pinned, local_pc, cid, source, pc_data, pc)

                server.stop()
                # Windows has no SIGTERM: terminate() kills the process, so only elsewhere does the exit code tell a clean stop.
                assert server.proc.returncode == 0 or os.name == "nt", server.tail()
                server.start()

                async def back():
                    data = await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json()
                    return data["pcs"] and data["pcs"][0]["online"]
                await until(back, 45, "the PC to reconnect after the server restarted")
                deck = await (await device.get(f"{https}/api/admin/settings", ssl=pinned)).json()
                assert deck["settings"]["clients"][0]["name"] == "Tablette"
                r = await device.get(f"{https}/api/admin/export?profile={imported}", ssl=pinned)
                saved = await r.json()
                assert r.status == 200 and saved["profile"]["name"] == "Salon", saved
                out = await (await run([{"do": f"pc-{cid}.echo.touch", "text": "encore"}])).json()
                assert out["errors"] == [], out

                r = await device.put(f"{https}/api/admin/plugin/homeassistant", ssl=pinned,
                                     json={"config": {"url": ha_url, "token": ha_token}, "enabled": True})
                assert r.status == 200
                pc.stop()

                async def offline():
                    data = await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json()
                    return not data["pcs"][0]["online"]
                await until(offline, 20, "the PC to show as offline")
                noon = {"id": "noon", "name": "Midi", "on": True, "trigger": {"kind": "time", "at": "12:00", "days": []},
                        "actions": [{"do": "homeassistant.light", "light": "light.ceiling", "mode": "off"},
                                    {"do": f"pc-{cid}.link.power", "what": "shutdown", "delay": "60"}]}
                await add_automation(device, https, pinned, noon)

                async def ha_ready():
                    out = await (await run([{"do": "homeassistant.light", "light": "light.kitchen", "mode": "off"}])).json()
                    return not out["errors"]
                await until(ha_ready, 20, "Home Assistant to connect")
                out = await (await device.post(f"{https}/api/admin/automation/noon/run", ssl=pinned)).json()
                activity = await (await device.get(f"{https}/api/admin/automations/activity", ssl=pinned)).json()
                entry = next(h for h in activity["runs"] if h["id"] == "noon")
                assert any("offline" in e.lower() and "not be run later" in e.lower() for e in entry["errors"]), entry
                assert ("light", "turn_off", "light.ceiling", None) in fake.calls, fake.calls
                log = (await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json())["log"]
                assert log[0]["result"] == "offline" and log[0]["do"] == "link.power"

                pc.start()
                await until(back, 45, "the PC to come back")
                await asyncio.sleep(1.5)
                state = await (await owner.get(f"{local_pc}/api/admin/link")).json()
                assert state["pending"] is None and not any(r["do"].startswith("link.power") for r in state["recent"]), state

                r = await owner.get(f"{local_pc}/edit")
                assert r.status == 200
                manifest = await (await owner.get(f"{local_pc}/api/manifest")).json()
                assert manifest["access"] == "admin" and manifest["hosting"] == "local"
                assert "windows" in {p["id"] for p in manifest["plugins"]}

                r = await device.delete(f"{https}/api/admin/hosting/pcs/{cid}", ssl=pinned)
                assert r.status == 200

                async def forgotten():
                    data = await (await owner.get(f"{local_pc}/api/admin/link")).json()
                    return not data["linked"] and data
                data = await until(forgotten, 15, "the PC to forget the server")
                assert not (pc_data / "link" / "pc.key").exists()
                out = await (await run([{"do": f"pc-{cid}.echo.touch", "text": "after"}])).json()
                assert out["errors"]

            r = await device.post(f"{https}/api/admin/hosting/sessions/close", ssl=pinned)
            assert r.status == 200
            r = await device.get(f"{https}/api/admin/hosting", ssl=pinned)
            assert r.status == 401
    except BaseException:
        print("--- server log ---\n" + server.tail() + "\n--- pc log ---\n" + pc.tail(), flush=True)
        raise
    finally:
        pc.stop()
        server.stop()
        await ha_runner.cleanup()


async def live(session, url, **kw):
    got = {}
    async with session.get(f"{url}/api/events", **kw) as stream:
        async for line in stream.content:
            text = line.decode().strip()
            if text.startswith("event: ") and text[7:] in ("deck", "state"):
                got[text[7:]] = json.loads((await stream.content.readline()).decode().removeprefix("data: "))
                if len(got) == 2:
                    break
    return got["deck"], got["state"]


async def relay_checks(device, owner, https, http, pinned, local_pc, cid, source, pc_data):
    server_deck, _ = await live(device, https, ssl=pinned)
    server_pages = [p.get("name") for p in server_deck["pages"]]

    first = await (await owner.get(f"{local_pc}/api/admin/link")).json()
    assert first["pages"] == "pc", "linking keeps the PC's pages until the owner picks the server's"
    r = await owner.put(f"{local_pc}/api/admin/link/pages", json={"pages": "server"})
    assert r.status == 200, await r.text()

    async def mirrored():
        state = await (await owner.get(f"{local_pc}/api/admin/link")).json()
        pc_deck, _ = await live(owner, local_pc)
        return state["mirroring"] and [p.get("name") for p in pc_deck["pages"]] == server_pages and state
    state = await until(mirrored, 20, "the PC's screens to show the server's pages")
    assert state["pages"] == "server" and state["grants"]["show"] and not state["grants"]["manage_devices"]

    run_pc = lambda actions: owner.post(f"{local_pc}/api/admin/run", json={"actions": actions})  # noqa: E731
    out = await (await run_pc([{"do": "flow.set", "name": "relay", "value": "via-pc"}])).json()
    assert out["errors"] == [], out

    async def server_has_it():
        _, readings = await live(device, https, ssl=pinned)
        return (readings.get("vars") or {}).get("relay") == "via-pc"
    await until(server_has_it, 10, "the press on the PC to run on the server")

    async def pc_reads_it():
        _, readings = await live(owner, local_pc)
        return (readings.get("vars") or {}).get("relay") == "via-pc"
    await until(pc_reads_it, 10, "the server's readings to reach the PC")

    out = await (await run_pc([{"do": f"pc-{cid}.echo.touch", "text": "relai"}, {"do": "echo.touch", "text": "local"}])).json()
    assert out["errors"] == [], out
    lines = (pc_data / "echo.txt").read_text().split()
    assert "relai" in lines and "local" in lines

    deck = dict(server_deck)
    button = {"id": "relay-button", "type": "button", "x": 0, "y": 4, "w": 2, "h": 2, "label": "Echo",
              "actions": [{"do": f"pc-{cid}.echo.touch", "text": "bouton"}]}
    deck["pages"] = [{**deck["pages"][0], "widgets": [*deck["pages"][0].get("widgets", []), button]}, *deck["pages"][1:]]
    r = await device.put(f"{https}/api/admin/deck", json=deck, ssl=pinned)
    assert r.status == 200, await r.text()
    r = await device.post(f"{http}/api/press/relay-button")
    assert r.status == 200 and (await r.json())["errors"] == [], "the tablet may control the PC by default"
    assert "bouton" in (pc_data / "echo.txt").read_text()
    r = await device.put(f"{https}/api/admin/hosting/rules", json={"device": f"b:{source}", "pc": cid, "allow": False}, ssl=pinned)
    assert r.status == 200 and (await r.json())["overview"]["denied"] == {f"b:{source}": [cid]}
    out = await (await device.post(f"{http}/api/press/relay-button")).json()
    assert out["errors"] and "Tablette" in out["errors"][0], out
    log = (await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json())["log"]
    assert log[0]["result"] == "refused_device", log[0]

    async def sees_tablet():
        data = await (await owner.get(f"{local_pc}/api/admin/link")).json()
        overview = data.get("overview") or {}
        return any(d["id"] == f"b:{source}" for d in overview.get("server", {}).get("devices", [])) and overview
    overview = await until(sees_tablet, 10, "the PC to see the server's devices")
    assert overview["me"] == cid and overview["denied"] == {f"b:{source}": [cid]}
    manage = lambda change: owner.post(f"{local_pc}/api/admin/link/manage", json=change)  # noqa: E731
    r = await manage({"op": "rule", "device": f"b:{source}", "pc": cid, "allow": True})
    assert r.status == 403, "a PC may not manage the server's devices unless the server allows it"
    r = await manage({"op": "rule", "device": f"{cid}/s:DECK1", "pc": cid, "allow": False})
    assert r.status == 200, "a PC always decides for its own screens"
    r = await device.put(f"{https}/api/admin/hosting/rules", json={"device": f"{cid}/s:DECK1", "pc": cid, "allow": True}, ssl=pinned)
    assert r.status == 403, "the server's editor never changes a rule a PC set for its own screen"
    r = await manage({"op": "grants", "pc": cid, "grants": {"manage_pcs": True}})
    assert r.status == 403, "a PC never grants itself anything"
    r = await device.put(f"{https}/api/admin/hosting/pcs/{cid}/grants", json={"grants": {"manage_devices": True}}, ssl=pinned)
    assert r.status == 200

    async def may_manage():
        data = await (await owner.get(f"{local_pc}/api/admin/link")).json()
        return data["grants"]["manage_devices"]
    await until(may_manage, 10, "the new grant to reach the PC")
    r = await manage({"op": "rule", "device": f"b:{source}", "pc": cid, "allow": True})
    assert r.status == 200, await r.text()
    r = await manage({"op": "can", "device": f"b:{source}", "can": "view"})
    assert r.status == 200, await r.text()
    settings = await (await device.get(f"{https}/api/admin/settings", ssl=pinned)).json()
    assert settings["settings"]["clients"][0]["can"] == "view"
    r = await manage({"op": "can", "device": f"b:{source}", "can": "control"})
    assert r.status == 200
    hosting = await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json()
    assert hosting["overview"]["denied"] == {f"{cid}/s:DECK1": [cid]}
    out = await (await device.post(f"{http}/api/press/relay-button")).json()
    assert out["errors"] == [], out

    pc_name = hosting["pcs"][0]["name"]
    base, _ = await live(device, https, ssl=pinned)
    power = {"id": "aim-power", "type": "button", "x": 0, "y": 0, "w": 2, "h": 2, "actions": [{"do": "link.power", "what": "restart"}]}
    missing = {"id": "aim-missing", "type": "button", "x": 2, "y": 0, "w": 2, "h": 2, "actions": [{"do": "windows.no_such_thing"}]}
    aimed_page = {"id": "aimed", "name": "Aimed", "icon": "grid", "cols": 8, "rows": 5, "machine": f"pc:{cid}", "widgets": [power, missing]}
    auto_page = {"id": "auto", "name": "Auto", "icon": "grid", "cols": 8, "rows": 5, "machine": "nowhere",
                 "widgets": [{**power, "id": "auto-power"}]}
    r = await device.put(f"{https}/api/admin/deck", json={**base, "pages": [*base["pages"], aimed_page, auto_page]}, ssl=pinned)
    assert r.status == 200, await r.text()
    r = await device.put(f"{https}/api/admin/deck", json=base, ssl=pinned)
    assert r.status == 409, "a save from pages someone else changed since is refused"
    base.pop("rev")
    saved, _ = await live(device, https, ssl=pinned)
    assert "machine" not in saved["pages"][-1] and saved["pages"][-2]["machine"] == f"pc:{cid}", "an unknown machine is dropped"
    out = await (await device.post(f"{http}/api/press/aim-power")).json()
    assert len(out["errors"]) == 1 and pc_name in out["errors"][0], out
    log = (await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json())["log"]
    assert log[0]["result"] == "refused", log[0]
    out = await (await device.post(f"{http}/api/press/aim-missing")).json()
    assert len(out["errors"]) == 1 and pc_name in out["errors"][0], out
    out = await (await device.post(f"{http}/api/press/auto-power")).json()
    assert len(out["errors"]) == 1 and pc_name in out["errors"][0], "Auto on a screen of the server is the first linked PC"
    r = await device.put(f"{https}/api/admin/hosting/partner", json={"device": f"b:{source}", "pc": "server"}, ssl=pinned)
    assert r.status == 200 and (await r.json())["overview"]["partners"] == {f"b:{source}": "server"}
    out = await (await device.post(f"{http}/api/press/auto-power")).json()
    assert len(out["errors"]) == 1 and pc_name not in out["errors"][0], "a screen set to pilot the server acts on it"
    r = await device.put(f"{https}/api/admin/hosting/partner", json={"device": f"b:{source}", "pc": cid}, ssl=pinned)
    assert r.status == 200 and (await r.json())["overview"]["partners"] == {f"b:{source}": cid}
    tablet_deck, _ = await live(device, http)
    assert tablet_deck["machine"] == {"me": "server", "auto": f"pc:{cid}", "bound": tablet_deck["machine"]["bound"]}, tablet_deck.get("machine")
    out = await (await device.post(f"{http}/api/press/auto-power")).json()
    assert len(out["errors"]) == 1 and pc_name in out["errors"][0], "Auto follows the PC beside the screen"
    rights = (await (await owner.get(f"{local_pc}/api/admin/link")).json())["permissions"]
    await owner.put(f"{local_pc}/api/admin/link/permissions", json={"permissions": {**rights, "control": False}})

    async def no_control():
        data = await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json()
        return not data["pcs"][0]["permissions"]["control"]
    await until(no_control, 10, "the PC to stop letting the server control it")
    slider = {"id": "aim-volume", "type": "slider", "x": 4, "y": 0, "w": 2, "h": 6, "control": "windows.volume"}
    r = await device.put(f"{https}/api/admin/deck", json={**base, "pages": [*base["pages"], {**aimed_page, "widgets": [slider]}]}, ssl=pinned)
    assert r.status == 200
    r = await device.post(f"{http}/api/control/aim-volume", json={"value": 0.3})
    assert r.status == 400 and pc_name in await r.text(), (r.status, await r.text())
    out = await (await device.post(f"{http}/api/tap/aim-volume")).json()
    assert len(out["errors"]) == 1 and pc_name in out["errors"][0], out
    await owner.put(f"{local_pc}/api/admin/link/permissions", json={"permissions": rights})
    r = await device.put(f"{https}/api/admin/hosting/partner", json={"device": f"b:{source}", "pc": "deadbeef"}, ssl=pinned)
    assert r.status == 404
    r = await device.put(f"{https}/api/admin/hosting/partner", json={"device": f"b:{source}", "pc": ""}, ssl=pinned)
    assert r.status == 200 and (await r.json())["overview"]["partners"] == {}
    r = await device.put(f"{https}/api/admin/deck", json=base, ssl=pinned)
    assert r.status == 200

    edited = await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json()
    assert edited["pcs"][0]["grants"]["edit"]
    server_deck, _ = await live(device, https, ssl=pinned)
    renamed = {**server_deck, "pages": [{**server_deck["pages"][0], "name": "Salon"}, *server_deck["pages"][1:]]}
    r = await owner.put(f"{local_pc}/api/admin/deck?deck=server", json=renamed)
    assert r.status == 200, await r.text()
    server_deck, _ = await live(device, https, ssl=pinned)
    assert server_deck["pages"][0]["name"] == "Salon"
    server_pages = [p.get("name") for p in server_deck["pages"]]
    log = (await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json())["log"]
    assert log[0]["result"] == "edited", log[0]
    async def labelled():
        data = await (await owner.get(f"{local_pc}/api/admin/server-actions")).json()
        return data["groups"] and data
    catalog = await until(labelled, 10, "the server's labelled actions to reach the PC")
    assert catalog["zone"]["utc"].startswith("UTC") and all(g["id"] != f"pc-{cid}" and g["actions"] for g in catalog["groups"]), catalog["zone"]
    r = await owner.get(f"{local_pc}/api/admin/automations/activity?deck=server")
    assert r.status == 200 and "runs" in await r.json()
    r = await owner.post(f"{local_pc}/api/admin/automation/nope/run?deck=server")
    assert r.status == 404, "a run asked from the PC goes to the server's automations"
    exported = await (await owner.get(f"{local_pc}/api/admin/export?deck=server")).json()
    assert [p.get("name") for p in exported["pages"]] == server_pages, exported["pages"]
    for path in ("/api/admin/deck/restore", "/api/admin/starter"):
        r = await owner.post(f"{local_pc}{path}?deck=server", json={"kind": "general"})
        assert r.status == 403, (path, r.status)
    assert (await live(device, https, ssl=pinned))[0]["pages"] == server_deck["pages"], "the server's pages are untouched"
    r = await device.put(f"{https}/api/admin/hosting/pcs/{cid}/grants", json={"grants": {"edit": False}}, ssl=pinned)
    assert r.status == 200

    async def no_edit():
        return not (await (await owner.get(f"{local_pc}/api/admin/link")).json())["grants"]["edit"]
    await until(no_edit, 10, "the PC to lose the right to edit")
    r = await owner.put(f"{local_pc}/api/admin/deck?deck=server", json=server_deck)
    assert r.status == 403, "a PC edits the server's pages only when the server lets it"
    await device.put(f"{https}/api/admin/hosting/pcs/{cid}/grants", json={"grants": {"edit": True}}, ssl=pinned)

    r = await owner.put(f"{local_pc}/api/admin/link/pages", json={"pages": "pc"})
    assert r.status == 200 and not (await r.json())["mirroring"]
    r = await owner.put(f"{local_pc}/api/admin/link/pages", json={"device": "b:10.9.8.7", "pages": "server"})
    assert r.status == 200 and (await r.json())["mirroring"], "one screen on the server's pages keeps the relay on"
    pc_deck, _ = await live(owner, local_pc)
    assert [p.get("name") for p in pc_deck["pages"]] != server_pages, "the other screens keep this PC's pages"
    link = (await (await owner.get(f"{local_pc}/api/manifest")).json())["link"]
    assert link["pages"] == "pc" and link["screens"] == {"b:10.9.8.7": "server"}, link
    assert [p["name"] for p in link["decks"]["server"]["pages"]] == server_pages
    assert [p["name"] for p in link["decks"]["pc"]["pages"]] == [p.get("name") for p in pc_deck["pages"] if p.get("target") != "streamdeck"]
    assert all(set(p) == {"id", "name", "icon", "pages"} for p in link["decks"]["server"]["profiles"])
    r = await owner.put(f"{local_pc}/api/admin/link/pages", json={"device": "b:10.9.8.7"})
    assert r.status == 200 and not (await r.json())["mirroring"]
    r = await owner.put(f"{local_pc}/api/admin/link/pages", json={"device": "../etc", "pages": "server"})
    assert r.status == 400
    r = await owner.put(f"{local_pc}/api/admin/link/pages", json={"pages": "server"})
    assert (await r.json())["mirroring"]

    r = await owner.put(f"{local_pc}/api/admin/link/pages", json={"pages": "pc"})
    assert r.status == 200 and not (await r.json())["mirroring"]
    pc_deck, _ = await live(owner, local_pc)
    assert [p.get("name") for p in pc_deck["pages"]] != server_pages
    r = await owner.put(f"{local_pc}/api/admin/link/pages", json={"pages": "server"})
    assert (await r.json())["mirroring"]

    r = await device.put(f"{https}/api/admin/hosting/pcs/{cid}/grants", json={"grants": {"show": False, "manage_devices": False}},
                         ssl=pinned)
    assert r.status == 200

    async def own_pages():
        data = await (await owner.get(f"{local_pc}/api/admin/link")).json()
        return not data["mirroring"] and not data["grants"]["show"]
    await until(own_pages, 10, "the PC to show its own pages again")
    await device.put(f"{https}/api/admin/hosting/pcs/{cid}/grants", json={"grants": {"show": True}}, ssl=pinned)


async def layout_checks(device, owner, https, http, pinned, local_pc, cid, source):
    """The places of the widgets on one screen, across a server and a PC that both edit the pages and both have screens."""
    tablet, hidden = f"b:{source}", "c:10.9.9.9@l"
    await owner.put(f"{local_pc}/api/admin/link/pages", json={"pages": "server"})
    grant = lambda grants: device.put(f"{https}/api/admin/hosting/pcs/{cid}/grants", json={"grants": grants}, ssl=pinned)  # noqa: E731
    theirs = lambda: live(owner, local_pc, params={"deck": "server"})  # noqa: E731
    base, _ = await live(device, https, ssl=pinned)
    wid = base["pages"][0]["widgets"][0]["id"]
    places = lambda x: {"cols": 8, "rows": 5, "at": {wid: [x, 0, 2, 2]}}  # noqa: E731
    layouts = {f"{tablet}@l": places(1), f"{cid}/pc@l": places(2), hidden: places(3), "1280x800": places(4), f"11112222/{tablet}@l": places(5)}
    r = await device.put(f"{https}/api/admin/deck", json={**base, "pages": [{**base["pages"][0], "layouts": layouts}, *base["pages"][1:]]}, ssl=pinned)
    assert r.status == 200, await r.text()

    seen, _ = await live(device, http)
    assert seen["layout_key"] == tablet and set(seen["pages"][0]["layouts"]) == {f"{tablet}@l", "1280x800"}, "a screen gets its own places"
    assert "10.9.9.9" not in json.dumps(seen), "and never the address of another screen"

    async def on_pc():
        cfg, _ = await live(owner, local_pc)
        return cfg["layout_key"] == f"{cid}/pc" and f"{cid}/pc@l" in (cfg["pages"][0].get("layouts") or {})
    await until(on_pc, 10, "the PC's own window to get its places in the server's pages")

    r = await device.post(f"{http}/api/screen", json={"page": seen["pages"][0]["id"], "profile": None, "asleep": False, "size": [800, 1280, 2]})
    assert r.status == 200, await r.text()

    async def sized(ask, name):
        found = await (await ask).json()
        return next((d["sizes"].get("p") for d in found if d["id"] == name), None) == [800, 1280, 2]
    assert await sized(device.get(f"{https}/api/admin/canvases", ssl=pinned), tablet)
    await until(lambda: sized(owner.get(f"{local_pc}/api/admin/canvases", params={"deck": "server"}), tablet), 15, "the PC to learn the size of a server's screen")

    assert (await grant({"see_devices": False})).status == 200

    async def blind():
        cfg, _ = await theirs()
        return "10.9.9.9" not in json.dumps(cfg) and cfg
    cfg = await until(blind, 10, "the addresses to leave a PC that may not see the devices")
    assert set(cfg["pages"][0]["layouts"]) == {f"{cid}/pc@l", "1280x800"}, cfg["pages"][0]["layouts"]
    cfg["pages"][0]["layouts"] = {f"{cid}/pc@l": places(6)}
    for _ in range(2):
        r = await owner.put(f"{local_pc}/api/admin/deck", params={"deck": "server"}, json=cfg)
        assert r.status == 200, await r.text()
        cfg["rev"] = (await r.json())["rev"]
    kept = (await live(device, https, ssl=pinned))[0]["pages"][0]["layouts"]
    assert kept == {f"{tablet}@l": places(1), f"{cid}/pc@l": places(6), hidden: places(3), f"11112222/{tablet}@l": places(5)}, "a PC changes its own and loses none of the others"
    assert (await grant({"see_devices": True})).status == 200

    async def sees_again():
        cfg, _ = await theirs()
        return hidden in cfg["pages"][0]["layouts"]
    await until(sees_again, 10, "the right to bring the places back")


async def source_checks(device, owner, https, http, pinned, local_pc, cid, source, pc_data, pc):
    """A screen of the server set to show the PC's pages first: it takes them while the PC is on, and the server's otherwise."""
    tablet = f"b:{source}"
    put = lambda sources, to=tablet: device.put(f"{https}/api/admin/hosting/sources", json={"device": to, "sources": sources}, ssl=pinned)  # noqa: E731
    for sources, to in (([cid, "ffffffff"], tablet), ([cid], "b:203.0.113.7"), ("server", tablet)):
        assert (await put(sources, to)).status == 400, (sources, to)
    r = await put([cid, "server"])
    assert r.status == 200, await r.text()
    shown = next(d for d in (await r.json())["overview"]["server"]["devices"] if d["id"] == tablet)
    assert shown["sources"] == [cid, "server"] and shown["showing"] == "server", "the PC does not share its pages yet"

    mine, _ = await live(owner, local_pc, params={"deck": "pc"})
    button = {"id": "own-button", "type": "button", "x": 0, "y": 0, "w": 2, "h": 2, "label": "Own", "actions": [{"do": "echo.touch", "text": "du-serveur"}]}
    page = {"id": "own-page", "name": "Bureau du PC", "icon": "grid", "cols": 8, "rows": 5, "widgets": [button],
            "layouts": {f"{name}@l": {"cols": 8, "rows": 5, "at": {"own-button": [4, 4, 2, 2]}} for name in (f"server/{tablet}", tablet, "server/c:10.9.9.9")}}
    r = await owner.put(f"{local_pc}/api/admin/deck", json={**mine, "pages": [page, *mine["pages"]]})
    assert r.status == 200, await r.text()
    assert (await device.post(f"{http}/api/press/own-button")).status == 404, "the server has no such tile"

    async def switched(stream, me):
        async for line in stream.content:
            if line.decode().strip() == "event: deck":
                deck = json.loads((await stream.content.readline()).decode().removeprefix("data: "))
                if deck["machine"]["me"] == me:
                    return deck

    async def reading(stream, key, value):
        async for line in stream.content:
            if line.decode().strip() == "event: state":
                if json.loads((await stream.content.readline()).decode().removeprefix("data: ")).get(key) == value:
                    return True

    rights = (await (await owner.get(f"{local_pc}/api/admin/link")).json())["permissions"]
    async with device.get(f"{http}/api/events") as stream:
        deck = await asyncio.wait_for(switched(stream, "server"), 10)
        assert "own-page" not in [p["id"] for p in deck["pages"]]
        await owner.put(f"{local_pc}/api/admin/link/permissions", json={"permissions": {**rights, "pages": True}})
        deck = await asyncio.wait_for(switched(stream, f"pc:{cid}"), 20)
        assert deck["pages"][0]["id"] == "own-page" and deck["machine"]["auto"] == f"pc:{cid}", "pushed to the open screen, with no reload"
        assert deck["layout_key"] == f"server/{tablet}" and list(deck["pages"][0]["layouts"]) == [f"server/{tablet}@l"], "with the places the PC keeps for it"

        manifest = await (await device.get(f"{http}/api/manifest")).json()
        ids = {p["id"] for p in manifest["plugins"]}
        assert "echo" in ids and f"pc-{cid}" not in ids and manifest["hosting"] == "server", ids
        assert all(not p["script"] or p["script"].startswith(f"/ext/{p['id']}/") for p in manifest["plugins"])
        edited = await (await device.get(f"{https}/api/manifest", ssl=pinned, headers={"Referer": f"{https}/edit"})).json()
        assert f"pc-{cid}" in {p["id"] for p in edited["plugins"]}, "the editor keeps the server's own"
        r = await device.post(f"{http}/api/press/own-button")
        assert r.status == 200 and (await r.json())["errors"] == [], await r.text()
        assert "du-serveur" in (pc_data / "echo.txt").read_text(), "the press ran on the PC, as on one of its screens"
        assert await asyncio.wait_for(reading(stream, "echo", {"last": "du-serveur"}), 10), "the PC's own readings reach the open screen"
        _, readings = await live(device, http)
        assert readings["echo"] == {"last": "du-serveur"}, "and a screen that opens later"
        hosting = await (await device.get(f"{https}/api/admin/hosting", ssl=pinned)).json()
        assert next(d for d in hosting["overview"]["server"]["devices"] if d["id"] == tablet)["showing"] == cid

        pc.stop()
        deck = await asyncio.wait_for(switched(stream, "server"), 30)
        assert "own-page" not in [p["id"] for p in deck["pages"]], "the PC is off: the server's pages"
        pc.start()
        await asyncio.wait_for(switched(stream, f"pc:{cid}"), 60)
        r = await put(["server"])
        assert r.status == 200
        await asyncio.wait_for(switched(stream, "server"), 10)
    await owner.put(f"{local_pc}/api/admin/link/permissions", json={"permissions": rights})


async def add_automation(device, https, pinned, automation):
    async with device.get(f"{https}/api/events", ssl=pinned) as stream:
        deck = None
        async for line in stream.content:
            text = line.decode().strip()
            if text.startswith("event: deck"):
                deck = json.loads((await stream.content.readline()).decode().removeprefix("data: "))
                break
    deck["automations"] = [a for a in deck.get("automations", []) if a.get("id") != automation["id"]] + [automation]
    r = await device.put(f"{https}/api/admin/deck", json=deck, ssl=pinned)
    assert r.status == 200, await r.text()


def test_devices(folder):
    grants = permissions.clean_grants({"manage_pcs": "yes", "nonsense": True})
    assert grants == {"show": True, "edit": True, "control": True, "see_devices": True, "manage_devices": False, "manage_pcs": False}
    rules = devices.Rules(folder / "rules.json")
    assert rules.allowed("b:192.168.1.5", "0a1b2c3d") and rules.allowed(None, "0a1b2c3d")
    rules.set("0a1b2c3d/s:DECK", "11112222", False)
    rules.set("b:192.168.1.5", "0a1b2c3d", False)
    assert not rules.allowed("0a1b2c3d/s:DECK", "11112222") and rules.allowed("0a1b2c3d/s:DECK", "0a1b2c3d")
    assert devices.Rules(folder / "rules.json").denied() == {"0a1b2c3d/s:DECK": ["11112222"], "b:192.168.1.5": ["0a1b2c3d"]}
    rules.forget_pc("0a1b2c3d")
    assert rules.denied() == {}, "a removed PC takes its devices and the rules about it with it"
    for bad in ("x:1", "../b:1", "b:" + "1" * 90):
        try:
            rules.set(bad, "0a1b2c3d", False)
            raise AssertionError(bad)
        except ValueError:
            pass
    listed = devices.clean_list([{"id": "c:10.0.0.4", "kind": "cast", "name": "TV", "can": "admin", "online": "yes"}, {"id": "nope"}])
    assert listed == [{"id": "c:10.0.0.4", "kind": "cast", "name": "TV", "can": "view", "online": None}]


async def test_relayed_device():
    seen = []

    async def run(actions):
        seen.append(devices.acting.get())
        return {"errors": [], "client": []}

    hub = SimpleNamespace(clients={"0a1b2c3d": {}}, host=SimpleNamespace(run=run))
    assert await LinkHub._handle(hub, "0a1b2c3d", {"t": "press", "device": "../b:1", "actions": []}) == {"refused": True}
    await LinkHub._handle(hub, "0a1b2c3d", {"t": "press", "actions": []})
    await LinkHub._handle(hub, "0a1b2c3d", {"t": "press", "device": "s:DECK1", "actions": []})
    assert seen == ["0a1b2c3d/", "0a1b2c3d/s:DECK1"], seen


async def test_server_automations_from_pc():
    ran = []

    class Automations:
        def activity(self):
            return {"runs": [], "running": []}

        def find(self, aid):
            return {"id": aid} if aid == "noon" else None

        async def manual(self, auto):
            ran.append(auto["id"])
            return {"errors": []}

    grants = {"show": True, "edit": False, "control": True}
    hub = SimpleNamespace(clients={"0a1b2c3d": {"grants": grants}}, app={"automations": Automations()}, host=SimpleNamespace(plugins={}))
    for op in ("activity", "run"):
        try:
            await LinkHub._handle(hub, "0a1b2c3d", {"t": "automation", "op": op, "aid": "noon"})
            raise AssertionError(op)
        except PermissionError:
            pass
    assert LinkHub.actions_message(hub, "0a1b2c3d")["groups"] == []
    grants["edit"] = True
    assert (await LinkHub._handle(hub, "0a1b2c3d", {"t": "automation", "op": "activity"}))["data"]["runs"] == []
    assert (await LinkHub._handle(hub, "0a1b2c3d", {"t": "automation", "op": "run", "aid": "gone"}))["missing"]
    await LinkHub._handle(hub, "0a1b2c3d", {"t": "automation", "op": "run", "aid": "noon"})
    grants["control"] = False
    try:
        await LinkHub._handle(hub, "0a1b2c3d", {"t": "automation", "op": "run", "aid": "noon"})
        raise AssertionError("ran without the right to control")
    except PermissionError:
        pass
    assert ran == ["noon"]
    zone = LinkHub.actions_message(SimpleNamespace(clients=hub.clients, host=SimpleNamespace(plugins={})), "0a1b2c3d")["zone"]
    assert zone["utc"].startswith("UTC"), zone


def test_catalogue_from_another_pc():
    from dashhub.hosting.link_server import RemotePC

    odd = [{"key": "a", "choices": [1, [], ["x", "X"]]}, {"key": "b", "choices": 5, "fields": 5}]
    catalog = clean_catalog([{"id": "media.play", "label": "Play", "fields": odd}, {"id": "keyboard.text", "label": "Type"}])
    fields = catalog[0]["fields"]
    assert fields[0]["choices"] == [["x", "X"]] and fields[1]["choices"] == [] and "fields" not in fields[1], fields
    every = dict.fromkeys(permissions.GRANTS, True)
    rights = {**permissions.PRESETS["none"], "control": True}
    clients = {"0a1b2c3d": {"grants": every, "catalog": catalog, "permissions": rights},
               "11112222": {"name": "Den", "grants": every, "catalog": catalog, "permissions": rights}}
    host = SimpleNamespace(plugins={}, enabled=lambda plugin: True)
    hub = SimpleNamespace(clients=clients, host=host)
    hub.remote_actions = lambda cid: LinkHub.remote_actions(hub, cid)
    for cid in clients:
        host.plugins[f"pc-{cid}"] = RemotePC(host, hub, cid)
    groups = LinkHub.actions_message(hub, "0a1b2c3d")["groups"]
    assert [g["id"] for g in groups] == ["pc-11112222"], "a PC's own actions come from its own catalogue"
    assert [a["id"] for a in groups[0]["actions"]] == ["pc-11112222.media.play"], "the action the other PC's rights hide stays out"


async def test_server_extensions():
    from collections import deque
    from types import MethodType

    from dashhub.api import Plugin, field
    from dashhub.extensions.host import Host

    class Tool(Plugin):
        id, name = "tool", "Tool"
        settings = [field("token", "Token", kind="secret"), field("room", "Room", kind="remote", url="/p/tool/rooms?q={query}"),
                    field("app", "App", kind="app"), field("count", "Count", kind="number"), field("key", "Key"),
                    field("found", "Found", kind="devices", url="/p/tool/detected")]

        def status(self):
            return "warn", "Open http://127.0.0.1:1/p/tool/rpc?key=l0cal"

    class Clock(Plugin):
        id, name = "clock", "Clock"

    class Remote(Plugin):
        id, name = "pc-0a1b2c3d", "PC"

    toggled, fetched, on = [], [], {"tool"}

    async def set_enabled(pid, on):
        toggled.append((pid, on))

    async def fetch(grants, url, role=None):
        fetched.append((url, role))
        return {"status": 200, "data": []}

    host = SimpleNamespace(mirror=None, hub=None, extension_errors={}, plugins={}, enabled=lambda p: p.id in on, publish=lambda *_: None, wake_automations=lambda: None,
                           set_enabled=set_enabled, _meta=Host._meta, _presets=Host._presets)
    for cls in (Tool, Clock, Remote):
        host.plugins[cls.id] = cls(host, None)
        host.plugins[cls.id].builtin = cls is Clock
    host.plugins["tool"].config = {"token": "s3cret", "count": 1, "key": "pla1n"}
    for name in ("_status", "manifest", "set_config", "relayed"):
        setattr(host, name, MethodType(getattr(Host, name), host))
    hub = SimpleNamespace(clients={"0a1b2c3d": {"name": "Labo"}}, host=host, log=deque())
    hub._note = lambda *a: LinkHub._note(hub, *a)
    hub._fetch = fetch
    cid = "0a1b2c3d"
    editor = {**dict.fromkeys(permissions.GRANTS, False), "show": True, "edit": True}
    admin = {**editor, "manage_pcs": True}

    listed = await LinkHub._plugins(hub, cid, editor, {"op": "list"})
    plugins = {p["id"]: p for p in listed["data"]["plugins"]}
    assert set(plugins) == {"tool", "clock"} and listed["data"]["admin"] is False, plugins
    assert not {"settings", "config", "secrets_set"} & set(plugins["tool"]), "saved values are for an Admin PC only"
    assert plugins["tool"]["status"] is None and plugins["tool"]["opens_here"], "a local link can carry a key"
    assert not [s for s in ("s3cret", "pla1n", "l0cal") if s in json.dumps(listed)], listed
    listed = await LinkHub._plugins(hub, cid, admin, {"op": "list"})
    tool = next(p for p in listed["data"]["plugins"] if p["id"] == "tool")
    assert tool["config"]["token"] == "" and tool["secrets_set"] == ["token"] and "s3cret" not in json.dumps(listed), tool
    assert tool["config"]["key"] == "pla1n" and "l0cal" in tool["status"] and listed["data"]["admin"] is True, tool
    on.clear()
    only = {f["key"] for f in tool["settings"] if f.get("server_only")}
    assert only == {"app"}, "a setting that reads this PC's apps stays on the server, its own remote list does not"
    for op in ({"op": "enable", "pid": "tool", "on": True}, {"op": "config", "pid": "tool", "values": {"count": 2}},
               {"op": "fetch", "url": "/p/tool/rooms"}):
        try:
            await LinkHub._plugins(hub, cid, editor, op)
            raise AssertionError(f"changed without manage_pcs: {op}")
        except PermissionError:
            pass
    assert (await LinkHub._plugins(hub, cid, admin, {"op": "fetch", "url": "/p/tool/rooms?q=a"}))["status"] == 200
    assert (await LinkHub._plugins(hub, cid, admin, {"op": "fetch", "url": "/p/tool/detected?refresh=1"}))["status"] == 200
    for url in ("/p/tool/export", "/p/clock/rooms", "/p/tool/rooms/x", "/p/pc-0a1b2c3d/rooms", "/api/admin/deck", ""):
        assert (await LinkHub._plugins(hub, cid, admin, {"op": "fetch", "url": url})) == {"status": 404}, url
    assert fetched == [("/p/tool/rooms?q=a", "admin"), ("/p/tool/detected?refresh=1", "admin")], "the admin role only reads the lists the extension's settings offer"
    assert (await LinkHub._plugins(hub, cid, admin, {"op": "enable", "pid": "tool", "on": True})) == {"ok": True}
    assert (await LinkHub._plugins(hub, cid, admin, {"op": "enable", "pid": "clock", "on": False})) == {"ok": True}
    assert toggled == [("tool", True), ("clock", False)], "DashHub's own extensions turn off like the others"
    try:
        await LinkHub._plugins(hub, cid, admin, {"op": "config", "pid": "tool", "values": "x"})
        raise AssertionError("accepted values that are not a dict")
    except ValueError:
        pass
    assert (await LinkHub._plugins(hub, cid, admin, {"op": "enable", "pid": "pc-0a1b2c3d", "on": False}))["missing"]
    assert (await LinkHub._plugins(hub, cid, admin, {"op": "enable", "pid": "gone", "on": True}))["missing"]
    assert toggled == [("tool", True), ("clock", False)], "a linked PC is not an extension to toggle"
    await LinkHub._plugins(hub, cid, admin, {"op": "config", "pid": "tool", "values": {"token": "", "count": 3}})
    assert host.plugins["tool"].config == {"token": "s3cret", "count": 3, "key": "pla1n"}, "the empty placeholder keeps the saved secret"
    await LinkHub._plugins(hub, cid, admin, {"op": "config", "pid": "tool", "values": {"token": "", "key": "renamed"}})
    assert host.plugins["tool"].config["token"] == "s3cret", "a plain text setting leaves the token alone"
    out = await LinkHub._plugins(hub, cid, admin, {"op": "config", "pid": "tool", "values": {"token": "", "key": "https://elsewhere"}})
    assert "token" not in host.plugins["tool"].config and out["data"]["cleared"] == ["token"], "pointing an extension elsewhere drops its token"
    assert hub.log[0]["do"] == "tool" and hub.log[0]["name"] == "Labo"
    host.plugins["tool"].config["token"] = "s3cret"

    offers = {"zzshared": {"meta": {"name": "Shared"}, "machines": ["pc:0a1b2c3d"]}, "tool": {"meta": {"name": "Tool"}, "machines": ["pc:0a1b2c3d"]}}
    host.hub = SimpleNamespace(offers=lambda: offers)
    for name in ("on_call", "relay_folder", "_relayed_entry"):
        setattr(host, name, MethodType(getattr(Host, name), host))
    listed = {p["id"]: p for p in (await LinkHub._plugins(hub, cid, admin, {"op": "list"}))["data"]["plugins"]}
    assert listed["zzshared"]["relayed"] and listed["zzshared"]["machines"] == ["pc:0a1b2c3d"], "a PC's extension is listed, read only"
    assert listed["tool"]["enabled"] is False and listed["tool"]["relayed"] is False and listed["tool"]["machines"] == ["pc:0a1b2c3d"], \
        "off on the server and shared by a PC: its switch stays, with where its tiles come from"


async def main():
    test_permissions()
    test_aim()
    test_relayed_extensions()
    with tempfile.TemporaryDirectory(prefix="dashhub-hosting-") as tmp:
        base = Path(tmp)
        test_admin_auth(base)
        test_devices(base)
        test_pages_after_link(base)
        await test_rules_belong_to_their_pc(base)
        test_partner_from_pc(base)
        await test_roles_set_exact_grants()
        test_copy_pages()
        test_pages_before_access()
        await test_server_automations_from_pc()
        test_catalogue_from_another_pc()
        await test_server_extensions()
        test_pki(base)
        test_kept_pages_and_pc_actions(base)
        await test_client_checks()
        await test_relayed_device()
        # The server mode targets Linux and Docker. The full path with two real processes runs there (and in CI's
        # server workflow); elsewhere the checks above still cover the rights, the passwords and the certificates.
        if sys.platform.startswith("linux") or os.environ.get("DASHHUB_HOSTING_E2E") == "1":
            await end_to_end(base)
        else:
            print("End-to-end server checks skipped: they run on Linux.")
    print("DashHub Server: all checks passed.")


if __name__ == "__main__":
    asyncio.run(main())

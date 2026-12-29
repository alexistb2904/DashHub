import asyncio
import os
import sys
import tempfile
from pathlib import Path
from types import MethodType, SimpleNamespace
from unittest.mock import patch

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from aiohttp import web  # noqa: E402

from dashhub.displays import devices  # noqa: E402
from dashhub.hosting import permissions  # noqa: E402
from dashhub.hosting.link_server import LinkHub  # noqa: E402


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


def test_client_effects():
    assert permissions.client_effects([{"type": "toast"}, {"type": "open"}, {"type": "reload"}, "toast", None]) == [{"type": "toast"}, {"type": "open"}]
    assert permissions.client_effects(None) == []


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


async def main():
    test_permissions()
    test_client_effects()
    test_aim()
    await test_roles_set_exact_grants()
    with tempfile.TemporaryDirectory(prefix="dashhub-hosting-") as tmp:
        base = Path(tmp)
        test_partner_from_pc(base)
    print("rights: ok")


if __name__ == "__main__":
    asyncio.run(main())

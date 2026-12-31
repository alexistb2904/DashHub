import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from types import MethodType, SimpleNamespace

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from aiohttp import web  # noqa: E402

from dashhub.displays import devices  # noqa: E402
from dashhub.hosting import permissions  # noqa: E402
from dashhub.hosting.link_server import LinkHub  # noqa: E402
from dashhub.hosting.offer_checks import clean_catalog  # noqa: E402


def test_relayed_extensions():
    from dashhub.core import i18n
    from dashhub.extensions import market
    from dashhub.builtin.timers import Timers
    from dashhub.extensions.host import Host
    from dashhub.core.paths import USER_PLUGINS
    from dashhub.routes.screen import _relayed_reply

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
    host.usage = SimpleNamespace(draws=lambda p: True)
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
                           set_enabled=set_enabled, _meta=Host._meta, _presets=Host._presets,
                           usage=SimpleNamespace(draws=lambda p: True))
    for cls in (Tool, Clock, Remote):
        host.plugins[cls.id] = cls(host, None)
        host.plugins[cls.id].builtin = cls is Clock
    host.plugins["tool"].config = {"token": "s3cret", "count": 1, "key": "pla1n"}
    for name in ("_status", "manifest", "set_config", "relayed", "asleep"):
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
    test_relayed_extensions()
    test_catalogue_from_another_pc()
    await test_server_extensions()
    print("relayed extensions: ok")


if __name__ == "__main__":
    asyncio.run(main())

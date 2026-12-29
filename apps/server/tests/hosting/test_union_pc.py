import asyncio
import json
import os
import sys
import tempfile
import types
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from aiohttp import web  # noqa: E402

from dashhub.api import Plugin  # noqa: E402
from dashhub.extensions.host import Host  # noqa: E402
from dashhub.hosting import link_client, permissions  # noqa: E402
from dashhub.hosting.link_client import LinkClient  # noqa: E402

LOCAL = {"127.0.0.1", "::1"}


class Steam(Plugin):
    id, name, icon = "steam", "Steam", "steam"
    widgets = [{"type": "steam.friends", "label": "Friends", "w": 4, "h": 4, "secret": "x"}]
    settings = [{"key": "token", "kind": "secret", "label": "Token"}]

    def redact(self, key, value):
        return {k: v for k, v in value.items() if k != "private"} if isinstance(value, dict) else value

    def hide_commands(self, key, value):
        return {k: v for k, v in value.items() if k != "cmd"} if isinstance(value, dict) else value

    def routes(self):
        return [("GET", "guilds", self.guilds), ("GET", "cover", self.cover)]

    async def guilds(self, req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        return web.json_response(["secret"])

    async def cover(self, req):
        return web.json_response({"ok": True})


class Agents(Plugin):
    id, name = "agents", "Agents"


class Hidden(Plugin):
    id, name, private_state = "diary", "Diary", True


class Clip(Plugin):
    id, name = "clipboard", "Clipboard"


class Core(Plugin):
    id, name = "clock", "Clock"


class Sent(list):
    async def send_json(self, message):
        self.append(message)

    closed = False


def client(rights=None):
    host = Host.__new__(Host)
    host.plugins, host.state, host.clients, host.actions, host.controls = {}, {}, set(), {}, {}
    host.private_state_ids, host.disabled, host.opted = set(), set(), set()
    host.mirror, host.kicks = None, {}
    for cls, folder in ((Steam, SERVER), (Agents, SERVER), (Hidden, SERVER), (Clip, SERVER), (Core, None)):
        p = cls(host, folder)
        p.builtin = folder is None
        host.plugins[cls.id] = p
        if p.private_state:
            host.private_state_ids.add(cls.id)
    c = LinkClient.__new__(LinkClient)
    c.host, c.settings, c.app = host, {}, None
    c.config = {"permissions": permissions.clean(rights if rights is not None else permissions.PRESETS["recommended"]), "commands": []}
    c.wanted, c.ext_pending, c.ext_full, c.ext_timer, c.sent_extensions = set(), {}, False, None, None
    c.server_lang, c.sent_lang = None, link_client.i18n.own()
    c.ws = Sent()
    return c


def test_rights():
    assert permissions.PRESETS["recommended"]["extensions"] and not permissions.clean({"control": True, "status": True})["extensions"]
    assert permissions.PRESETS["all"]["extensions"] and not permissions.PRESETS["none"]["extensions"]


def test_filter():
    assert [e["id"] for e in client().extensions()] == ["steam"]
    assert [e["id"] for e in client({**permissions.PRESETS["recommended"], "advanced": True}).extensions()] == ["steam", "clipboard"]
    assert client({**permissions.PRESETS["recommended"], "extensions": False}).extensions() == []
    off = client()
    off.host.disabled.add("steam")
    assert off.extensions() == []
    ext = client().extensions()[0]
    assert ext["widgets"] == [{"type": "steam.friends", "label": "Friends", "w": 4, "h": 4}]
    assert not {"settings", "config", "secrets_set", "status"} & set(ext)
    summary = client({"extensions": False}).summary(permissions.clean({}))
    assert summary["extensions"] == {"on": False, "count": 1}


async def test_state():
    link_client.EXT_EVERY = 0.05
    c = client()
    c.host.state = {"steam": {"name": "a", "private": "p", "cmd": "c"}, "steam_feed": [1], "agents": {"x": 1}, "diary": {"y": 1}}
    c._received({"t": "wants", "extensions": ["steam", "agents", "diary", 5]})
    await asyncio.sleep(0.15)
    assert c.ws == [{"t": "ext_state", "data": {"steam": {"name": "a"}, "steam_feed": [1]}, "full": True}], c.ws
    c.ws.clear()
    for n in range(5):
        c._ext_state({"steam": {"name": str(n), "private": "p"}, "agents": {"x": 2}, "diary": {"y": 2}})
    await asyncio.sleep(0.15)
    assert c.ws == [{"t": "ext_state", "data": {"steam": {"name": "4"}}, "full": False}], c.ws
    c.ws.clear()
    c._received({"t": "wants", "extensions": ["steam"]})
    await asyncio.sleep(0.15)
    assert c.ws[0]["full"] and c.ws[0]["data"]["steam"] == {"name": "a"}
    mute = client({**permissions.PRESETS["recommended"], "extensions": False})
    mute.host.state = {"steam": {"name": "a"}}
    mute._received({"t": "wants", "extensions": ["steam"]})
    mute._ext_state({"steam": {"name": "b"}})
    await asyncio.sleep(0.15)
    assert mute.ws == []


async def test_extensions_resend():
    c = client()
    c.sent_extensions = c.extensions()
    c._extensions_changed()
    c.host.disabled.add("steam")
    listener = link_client._Listener(c)
    listener.put_nowait(("manifest", {}))
    await asyncio.sleep(0)
    assert c.ws == [{"t": "extensions", "extensions": []}]


async def test_routes():
    calls = []

    async def call_route(host, app, url, role, commands):
        calls.append((url, role, commands))
        return {"status": 200, "type": "application/json", "data": {}}

    real = sys.modules.get("dashhub.hosting.relay")
    try:
        import dashhub.hosting.relay  # noqa: F401
        have_relay = True
    except ImportError:
        have_relay = False
    c = client()
    if have_relay:
        assert (await c.ext_get("/p/steam/guilds"))["status"] == 403
        assert (await c.ext_get("/p/steam/cover?x=1"))["status"] == 200
    fake = types.ModuleType("dashhub.hosting.relay")
    fake.call_route = call_route
    sys.modules["dashhub.hosting.relay"] = fake
    from dashhub import hosting

    saved = getattr(hosting, "relay", None)
    hosting.relay = fake
    try:
        for url in ("/p/agents/x", "/p/diary/x", "/p/clipboard/x", "/p/clock/x", "/p/steam", "/p/steam/a/b", "/p/steam/%2e%2e",
                    "http://evil/p/steam/cover", "/x/steam/cover", "/p/steam/", "/p/steam/..", "/p/nope/x"):
            assert (await c.ext_get(url)) == {"status": 404}, url
        assert (await client({"extensions": False}).ext_get("/p/steam/cover")) == {"status": 404}
        assert calls == []
        await c.ext_get("/p/steam/cover?size=2")
        assert calls == [("/p/steam/cover?size=2", "view", False)]
    finally:
        if real is not None:
            sys.modules["dashhub.hosting.relay"] = real
        else:
            sys.modules.pop("dashhub.hosting.relay", None)
        if saved is not None:
            hosting.relay = saved
        else:
            del hosting.relay


async def test_server_machines():
    from aiohttp.test_utils import make_mocked_request
    from dashhub.routes.screen import manifest

    host = client().host
    host.manifest = lambda admin: {"plugins": []}
    shown = {"tab": "server", None: "pc"}
    host.mirror = SimpleNamespace(on=True, offers={"steam": ["pc:0000000b"]}, serves=lambda device: shown.get(device) == "server",
                                  server_deck=None, editable=True)
    app = web.Application()
    app["host"], app["settings"] = host, {"casts": [{"ip": "10.0.0.5"}], "clients": []}

    async def get(url, ip="127.0.0.1", device=None):
        req = make_mocked_request("GET", url, app=app)
        with mock.patch.object(type(req), "remote", ip), mock.patch("dashhub.displays.devices.for_ip", lambda app, ip: device):
            return json.loads((await manifest(req)).text)
    assert "server_machines" not in await get("/api/manifest")
    assert (await get("/api/manifest?deck=server"))["server_machines"] == {"steam": ["pc:0000000b"]}
    assert "server_machines" not in await get("/api/manifest?deck=server", "10.0.0.5"), "only the PC's own editor asks with ?deck=server"
    assert (await get("/api/manifest", "10.0.0.5", "tab"))["server_machines"] == {"steam": ["pc:0000000b"]}
    host.mirror.on = False
    assert "server_machines" not in await get("/api/manifest", "10.0.0.5", "tab")


async def test_server_language():
    from dashhub.core import i18n

    folder = Path(tempfile.mkdtemp())
    (folder / "locales").mkdir()
    (folder / "locales" / "en.json").write_text(json.dumps({"steam.name": "Games", "steam.friends": "Friends"}))
    (folder / "locales" / "fr.json").write_text(json.dumps({"steam.name": "Jeux", "steam.friends": "Amis"}))
    c = client()
    steam = c.host.plugins["steam"]
    steam.folder, steam.name, steam.widgets = folder, "steam.name", [{"type": "steam.friends", "label": "steam.friends"}]
    i18n.set_language("fr")
    try:
        assert c.extensions()[0]["name"] == "Jeux", "before the server names its language, the PC's own"
        c._received({"t": "lang", "lang": "en"})
        assert c.server_lang == "en"
        sent = c.extensions()[0]
        assert (sent["name"], sent["widgets"][0]["label"]) == ("Games", "Friends"), "written in the server's language"
        assert i18n.t("steam.name", folder / "locales") == "Jeux", "the PC's own pages keep its language"
        await asyncio.sleep(0)
        assert sorted(m["t"] for m in c.ws) == ["extensions", "permissions"], "the extensions and actions are sent again in the server's language"
        c._received({"t": "lang", "lang": "xx"})
        assert c.server_lang is None
        await asyncio.sleep(0)
        c.ws.clear()
        c.sent_lang = "en"
        c._lang_changed()
        await asyncio.sleep(0)
        assert c.ws == [{"t": "lang", "lang": "fr"}] and c.sent_lang == "fr", "a PC whose language changed tells the server"
        c._lang_changed()
        await asyncio.sleep(0)
        assert len(c.ws) == 1
    finally:
        i18n.set_language("en")


async def main():
    test_rights()
    test_filter()
    await test_state()
    await test_extensions_resend()
    await test_routes()
    await test_server_machines()
    await test_server_language()
    print("union PC side: ok")


if __name__ == "__main__":
    asyncio.run(main())

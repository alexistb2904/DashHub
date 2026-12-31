import asyncio
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from aiohttp import web  # noqa: E402
from aiohttp.test_utils import make_mocked_request  # noqa: E402

from dashhub.api import Plugin  # noqa: E402
from dashhub.extensions.host import Host  # noqa: E402
from dashhub.routes import base  # noqa: E402
from dashhub.routes.base import guard, lens  # noqa: E402
from dashhub.routes.screen import _for_screen  # noqa: E402
from dashhub.web import squeeze  # noqa: E402


async def screens():
    settings = {"port": 4000, "pc_ip": "192.168.1.10", "hub_ip": "192.168.1.20", "others": "none", "casts": [{"ip": "192.168.1.20", "name": "", "show": ""}],
                "clients": [{"ip": "192.168.1.30", "can": "view"}, {"ip": "192.168.1.31", "can": "control"}]}
    middleware = guard(settings)
    app = web.Application()
    app["refused"] = {}

    async def ok(req):
        return web.Response(text=req["role"])

    def request(method, ip, path="/api/press/x"):
        transport = mock.Mock()
        transport.get_extra_info.side_effect = lambda key, default=None: (ip, 5000) if key == "peername" else default
        return make_mocked_request(method, path, headers={"Host": "192.168.1.10:4000"}, transport=transport, app=app)

    async def status(method, ip, path="/api/press/x"):
        try:
            return (await middleware(request(method, ip, path), ok)).text
        except web.HTTPForbidden:
            return 403

    assert await status("POST", "192.168.1.30") == 403
    assert await status("GET", "192.168.1.30", "/api/manifest") == "view"
    assert await status("POST", "192.168.1.31") == "control"
    assert await status("POST", "192.168.1.20") == "control"
    assert await status("POST", "192.168.1.31", "/api/admin/deck") == 403
    assert await status("POST", "192.168.1.31", "/api/admin/app-icon") == 403
    assert await status("GET", "192.168.1.99", "/") == 403
    assert await status("GET", "8.8.8.8", "/") == 403
    settings["clients"].append({"ip": "tablet.lan", "can": "control"})
    settings["_named"] = {"192.168.1.99": "tablet.lan"}
    assert await status("POST", "192.168.1.99") == "control"
    del settings["clients"][-1], settings["_named"]
    assert await status("GET", "192.168.1.99", "/sounds/chime.wav") == "none"
    assert await status("GET", "8.8.8.8", "/sounds/chime.wav") == 403
    assert await status("POST", "192.168.1.99", "/sounds/chime.wav") == 403
    for path in ("/manifest.webmanifest", "/app-icons/icon-192.png", "/sw.js", "/offline.html"):
        assert await status("GET", "192.168.1.30", path) == "view"
        assert await status("GET", "192.168.1.99", path) == 403 and await status("GET", "8.8.8.8", path) == 403


asyncio.run(screens())

whole = {"id": "a", "name": "A", "enabled": True, "asleep": True, "description": "x", "settings": [1], "config": {"k": 1}, "strings": {"a.b": "c"},
         "actions": [{"id": "a.go"}], "presets": [{"widget": {}}], "widgets": [{"type": "a.b", "offline": True, "fields": [1]}]}
slim = _for_screen(whole)
assert slim == {"id": "a", "name": "A", "enabled": True, "asleep": True, "strings": {"a.b": "c"}, "actions": [{"id": "a.go"}], "presets": [{"widget": {}}],
                "widgets": [{"type": "a.b", "offline": True}]} and whole["widgets"][0]["fields"], slim
off = _for_screen({**whole, "enabled": False})
assert off["name"] == "A" and off["widgets"] == off["presets"] == []


async def squeezed():
    async def code(_):
        return web.Response(text="let a = 1;" * 500, content_type="text/javascript", headers={"ETag": '"1"'})

    async def get(ip, path, **headers):
        req = mock.Mock(remote=ip, method="GET", path=path, headers=headers)
        return (await squeeze(req, code)).compression
    assert await get("192.168.1.30", "/ext/a/widget.js") and await get("192.168.1.30", "/api/manifest")
    assert not await get("127.0.0.1", "/ext/a/widget.js") and not await get("192.168.1.30", "/ext/a/cover.png")
    assert not await get("192.168.1.30", "/ext/a/widget.js", **{"If-None-Match": '"1"'}), "a 304 has no body to compress"


asyncio.run(squeezed())

lens_settings = {"others": "view", "casts": [{"ip": "192.168.1.20", "name": "", "show": ""}, {"ip": "192.168.1.21", "name": "", "show": "", "commands": False}],
                 "clients": [{"ip": "192.168.1.30", "can": "view"}, {"ip": "192.168.1.31", "can": "control", "commands": True},
                             {"ip": "192.168.1.32", "can": "view", "commands": False}, {"ip": "192.168.1.33", "can": "control", "commands": False}]}
assert lens(lens_settings, "127.0.0.1") == ("admin", True)
assert lens(lens_settings, "192.168.1.20") == ("control", True) and lens(lens_settings, "192.168.1.21") == ("control", False)
assert lens(lens_settings, "192.168.1.30") == ("view", True) and lens(lens_settings, "192.168.1.31") == ("control", True)
assert lens(lens_settings, "192.168.1.32") == ("view", False) and lens(lens_settings, "192.168.1.33") == ("control", False)
assert lens(lens_settings, "192.168.1.99") == ("view", False), "a device the owner never added gets no commands"
assert lens({**lens_settings, "others": "control"}, "192.168.1.99") == ("view", False)
assert lens({**lens_settings, "others": "none"}, "192.168.1.99") == ("none", False)


for good in ("192.168.1.20", "tablet", "tablet.lan", "nest-hub.home.arpa"):
    assert base.device_address(good), good
for bad in ("", "127.0.0.1", "0.0.0.0", "localhost", "192.168.1.300", "1.2.3", "-tablet", "tablet..lan", "tab let", "::1"):
    assert not base.device_address(bad), bad


class Concealing(Plugin):
    id = "agents"

    def redact(self, key, value):
        return {k: v for k, v in value.items() if k != "private"}

    def hide_commands(self, key, value):
        return {**value, "cmd": ""}


stage = SimpleNamespace(plugins={"agents": Concealing(None, None)})
data = {"agents": {"cmd": "DHCANARY_STATE", "private": 1}, "other": {"x": 1}, "gone": None}
assert Host.visible(stage, data, "admin", False) is data and Host.visible(stage, data, "control", True) is data
assert Host.visible(stage, data, "control", False)["agents"] == {"cmd": "", "private": 1}
assert Host.visible(stage, data, "view", True)["agents"] == {"cmd": "DHCANARY_STATE"}
assert Host.visible(stage, data, "view", False)["agents"] == {"cmd": ""} and Host.visible(stage, data, "view", False)["other"] == {"x": 1}
banner = {"title": "t", "body": "proj: DHCANARY_BANNER", "safe": "proj"}
assert Host.notice(banner, True) == {"title": "t", "body": "proj: DHCANARY_BANNER"} and Host.notice(banner, False) == {"title": "t", "body": "proj"}
assert Host.notice({"title": "t", "body": "b"}, False) == {"title": "t", "body": "b"} and "safe" in banner, "a banner is never changed in place"


class Secretive(Plugin):
    id = "agents"

    def redact(self, key, value):
        return {"hidden": True}


fake = Host.__new__(Host)
fake.plugins = {"agents": Secretive(None, None)}
state = {"agents_approvals": {"r": {"detail": "rm -rf /"}}, "media": {"title": "x"}, "vars": {}}
assert fake.visible(state, "view") == {"agents_approvals": {"hidden": True}, "media": {"title": "x"}, "vars": {}}
assert fake.visible(state, "control") is state

print("screen rights: ok")

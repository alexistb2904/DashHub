import asyncio
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from aiohttp import web
from aiohttp.test_utils import make_mocked_request

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.core import paths
from dashhub.displays.display_failover import READY_MARKER, READY_PATH, origin
from dashhub.mobile.companion import clean_screen
from dashhub.routes.base import guard
from dashhub.routes.preferences import _casts, put_settings
from dashhub.routes.screen import display_ready, manifest

HOST = "192.168.3.8:8770"
PEER = "http://192.168.3.9:8770"
OVERRIDE = "http://192.168.3.12:8770"
SCREEN = "192.168.3.10"


async def main():
    assert origin("192.168.3.9:8770/") == PEER
    assert origin(" HTTPS://192.168.3.9:443 ") == "https://192.168.3.9"
    assert origin("http://100.64.1.2:8770") == "http://100.64.1.2:8770"
    assert origin(" ") == ""
    for value in (True, "http://127.0.0.1", "http://example.org", "http://8.8.8.8", "ftp://192.168.3.9",
                  "http://user:pass@192.168.3.9", "http://192.168.3.9/a", "http://192.168.3.9/?",
                  "http://192.168.3.9/#x", "http://192.168.3.9:99999", "http://192.168.3.9:0", "//192.168.3.9"):
        assert origin(value) is None, value

    for server in (False, True):
        settings = {"_server": server, "_tls_port": 8771, "port": 8770, "pc_ip": "192.168.3.8", "casts": [],
                    "clients": [{"ip": SCREEN, "can": "view"}], "others": "view", "display_failover": PEER}
        middleware = guard(settings)
        app = {"settings": settings, "host": SimpleNamespace(mirror=None, manifest=lambda admin: {}),
               "admin_auth": SimpleNamespace(session=lambda _: False), "refused": {}}

        async def call(path, *, source=PEER, ip=SCREEN, host=HOST, method="GET", handler=display_ready):
            headers = {"Host": host}
            if source is not None:
                headers["Origin"] = source
            transport = Mock()
            transport.get_extra_info.side_effect = lambda name, *args: (ip, 12345) if name == "peername" else None
            request = make_mocked_request(method, path, headers=headers, transport=transport, app=app)
            try:
                return await middleware(request, handler)
            except web.HTTPException as exc:
                return exc

        ok = await call(READY_PATH)
        assert ok.status == 200 and ok.text == READY_MARKER
        assert ok.headers["Access-Control-Allow-Origin"] == PEER and ok.headers["Cache-Control"] == "no-store"
        assert "Access-Control-Allow-Credentials" not in ok.headers
        for changes in ({"source": None}, {"source": "null"}, {"source": "http://192.168.3.9"},
                        {"source": "https://example.org"}, {"ip": "192.168.3.11"}, {"ip": "127.0.0.1"},
                        {"host": "example.org:8770"}, {"method": "POST"}, {"method": "OPTIONS"}):
            rejected = await call(READY_PATH, **changes)
            assert rejected.status == 403 and "Access-Control-Allow-Origin" not in rejected.headers, changes
        assert (await call(READY_PATH + "?x=1")).status == 403
        assert (await call("/api/manifest", handler=manifest)).status == 403, "no cross-origin access to other routes"
        meta = await call("/api/manifest", source=None, handler=manifest)
        assert '"display_failover": "' + PEER + '"' in meta.text
        other = await call("/api/manifest", source=None, ip="192.168.3.11", handler=manifest)
        assert "display_failover" not in other.text
        errors = []
        cast, = _casts([{"ip": SCREEN, "display_failover": OVERRIDE + "/"}], errors)
        assert not errors and cast["display_failover"] == OVERRIDE
        companion = clean_screen({"display_failover": OVERRIDE + "/"})
        assert companion["display_failover"] == OVERRIDE
        client = {"ip": SCREEN, "can": "view", **companion}
        rules = [
            {"casts": [cast]},
            {"_companion_screen": lambda ip: client if ip == SCREEN else None},
            {"clients": [client]},
        ]
        for rule in rules:
            settings.update({"casts": [], "clients": [], "_companion_screen": None, **rule})
            assert (await call(READY_PATH)).status == 403
            assert (await call(READY_PATH, source=OVERRIDE)).headers["Access-Control-Allow-Origin"] == OVERRIDE
            meta = await call("/api/manifest", source=None, handler=manifest)
            assert json.loads(meta.text)["display_failover"] == OVERRIDE

        inherited = "192.168.3.11"
        settings["clients"].append({"ip": inherited, "can": "view"})
        meta = await call("/api/manifest", source=None, ip=inherited, handler=manifest)
        assert json.loads(meta.text)["display_failover"] == PEER
        settings["display_failover"] = ""
        assert (await call(READY_PATH, source=OVERRIDE)).status == 200
        assert (await call(READY_PATH, ip=inherited)).status == 403

        settings["display_failover"] = PEER
        settings["clients"] = [{"ip": SCREEN, "can": "view", "display_failover": ""}]
        assert (await call(READY_PATH)).status == 200
        settings["display_failover"] = ""
        assert (await call(READY_PATH)).status == 403


async def test_settings():
    with TemporaryDirectory() as folder, patch.object(paths, "SETTINGS", Path(folder) / "settings.json"):
        paths.write_json(paths.SETTINGS, {**paths.DEFAULTS, "port": 8770})
        running = {**paths.raw_settings(), "pc_ip": "192.168.3.8"}
        host = SimpleNamespace(publish=Mock(), state={}, deck={})
        app = {"settings": running, "host": host, "managed": False, "refused": {}, "names_changed": asyncio.Event()}

        async def change(value):
            return await put_settings(SimpleNamespace(app=app, json=AsyncMock(return_value={"display_failover": value})))

        assert (await change("192.168.3.9:8770/")).status == 200
        assert running["display_failover"] == paths.raw_settings()["display_failover"] == PEER
        host.publish.assert_called_once_with("manifest", {})
        result = await change("https://example.org")
        assert result.status == 400 and json.loads(result.text)["errors"]
        assert running["display_failover"] == paths.raw_settings()["display_failover"] == PEER
        assert (await change("")).status == 200
        assert running["display_failover"] == paths.raw_settings()["display_failover"] == ""

        async def change_screen(value):
            return await put_settings(SimpleNamespace(app=app, json=AsyncMock(return_value={
                "clients": [{"ip": SCREEN, "can": "view", "display_failover": value}],
            })))

        assert (await change_screen(OVERRIDE + "/")).status == 200
        assert running["clients"] == paths.raw_settings()["clients"]
        assert running["clients"][0]["display_failover"] == OVERRIDE
        assert (await change_screen("https://example.org")).status == 400
        assert running["clients"][0]["display_failover"] == OVERRIDE
        assert (await change_screen("")).status == 200
        assert "display_failover" not in paths.raw_settings()["clients"][0]


if __name__ == "__main__":
    asyncio.run(main())
    asyncio.run(test_settings())
    print("Display failover authorization: all checks passed.")

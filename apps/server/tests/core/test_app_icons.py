import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from aiohttp import web  # noqa: E402
from aiohttp.test_utils import make_mocked_request  # noqa: E402

from dashhub.routes import editor as editor_routes  # noqa: E402


async def program_icon():
    png = b"\x89PNG\r\n\x1a\n" + b"icon fixture"
    with tempfile.TemporaryDirectory() as folder, mock.patch.object(editor_routes, "ICONS", Path(folder)):
        with mock.patch.object(editor_routes, "app_icon", return_value=png):
            preview = await editor_routes.app_icon_route(make_mocked_request("GET", "/api/admin/app-icon"))
            assert preview.content_type == "image/png" and preview.body == png
            assert not list(Path(folder).iterdir())
            request = make_mocked_request("POST", "/api/admin/app-icon?name=Visual%20Studio%20Code")
            saved = json.loads((await editor_routes.app_icon_route(request)).body)["name"]
            assert saved.startswith("Visual_Studio_Code-") and saved.endswith(".png")
            assert (Path(folder) / saved).read_bytes() == png
            assert json.loads((await editor_routes.app_icon_route(request)).body)["name"] == saved
            assert len(list(Path(folder).iterdir())) == 1
        with mock.patch.object(editor_routes, "app_icon", return_value=None):
            try:
                await editor_routes.app_icon_route(request)
                raise AssertionError("saved a missing icon")
            except web.HTTPNotFound:
                pass
        side = lambda n: b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR" + n.to_bytes(4, "big") * 2 + b"rest"
        old, other, mine = (Path(folder) / n for n in ("Zed-0123456789abcdef.png", "Gone-0123456789abcdef.png", "Zed.png"))
        for file in (old, other, mine):
            file.write_bytes(side(32))
        with mock.patch.object(editor_routes, "app_icon", return_value=side(192)):
            await editor_routes.sharpen_icons({"apps": [{"name": "Zed", "path": "Zed.lnk", "process": "Zed.exe"}]})
        assert [f.read_bytes() for f in (old, other, mine)] == [side(192), side(32), side(32)], "only the icon of a program that is still here changes"


asyncio.run(program_icon())

print("app icons: ok")

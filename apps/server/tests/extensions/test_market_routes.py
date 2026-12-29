import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

import aiohttp  # noqa: E402
from aiohttp import web  # noqa: E402
from aiohttp.test_utils import make_mocked_request  # noqa: E402

from dashhub.core.paths import raw_settings  # noqa: E402
from dashhub.extensions.host import Host as RealHost  # noqa: E402
from dashhub.routes import extensions  # noqa: E402


async def store_install():
    import io
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("ticker-v1/plugin.py", "x = 1")
        z.writestr("ticker-v1/dashhub.json", json.dumps({"id": "ticker"}))
    app = web.Application()
    app["host"] = RealHost({"disabled": ["ticker"], "opted": []})
    body = mock.AsyncMock(return_value={"slug": "ticker", "tag": "v1.0.0"})
    download = mock.AsyncMock(return_value=buffer.getvalue())
    with mock.patch.object(extensions, "_download", download), mock.patch("aiohttp.web_request.BaseRequest.json", body):
        await extensions.market_install(make_mocked_request("POST", "/api/admin/market/install", app=app))
        assert "ticker" in raw_settings()["opted"] and "ticker" not in raw_settings()["disabled"]
        app["host"].opted.discard("ticker")
        app["host"].disabled.add("ticker")
        await extensions.market_install(make_mocked_request("POST", "/api/admin/market/install", app=app))
        assert "ticker" in app["host"].disabled, "an update keeps an extension the owner turned off"

asyncio.run(store_install())


async def store_swap():
    import io
    import zipfile

    def pack(version, broken=False):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as z:
            z.writestr("swapper/dashhub.json", json.dumps({"id": "swapper"}))
            z.writestr("swapper/helper.py", f"VERSION = {version}")
            z.writestr("swapper/locales/en.json", json.dumps({"swapper.name": f"Swapper {version}"}))
            z.writestr("swapper/widget.js", "")
            z.writestr("swapper/plugin.py", "raise RuntimeError('broken')" if broken else """
from dashhub.api import Plugin
from . import helper
class Swapper(Plugin):
    id, name = "swapper", "swapper.name"
    async def start(self): self.publish(helper.VERSION)
    async def stop(self): self.host.stopped.append(helper.VERSION)
""")
        return buffer.getvalue()

    app = web.Application()
    host = app["host"] = RealHost({"disabled": [], "opted": []})
    host.stopped = []

    async def install(version, **kind):
        body = mock.AsyncMock(return_value={"slug": "swapper", "tag": f"v{version}"})
        with mock.patch.object(extensions, "_download", mock.AsyncMock(return_value=pack(version, **kind))), mock.patch("aiohttp.web_request.BaseRequest.json", body):
            return json.loads((await extensions.market_install(make_mocked_request("POST", "/api/admin/market/install", app=app))).body)

    def entry():
        return next(p for p in host.manifest(True)["plugins"] if p["id"] == "swapper")

    assert await install(1) == {"ok": True, "restart": False} and host.state["swapper"] == 1, "a new extension runs at once"
    first = entry()
    await asyncio.sleep(0.01)
    assert await install(2) == {"ok": True, "restart": False}
    second = entry()
    assert host.state["swapper"] == 2 and host.stopped == [1], "the old code is stopped and its modules are read again"
    assert (second["name"], second["version"]) == ("Swapper 2", "v2") and second["script"] != first["script"], "pages fetch the new widget code"
    with mock.patch.object(extensions.market, "install", side_effect=OSError("disk full")):
        try:
            await install(3)
        except Exception as e:
            raise AssertionError("a failed write is an answer") from e
    assert host.state["swapper"] == 2 and entry()["enabled"], "a failed write leaves the installed version running"
    assert (await install(4, broken=True))["restart"] and "broken" in entry()["load_error"] and "swapper" not in host.state
    assert not (await install(5))["restart"] and host.state["swapper"] == 5 and "load_error" not in entry(), "the next version repairs it"
    await host.remove_extension("swapper")

asyncio.run(store_swap())


async def extension_check():
    class Res:
        async def __aenter__(self): return self
        async def __aexit__(self, *_): pass
        def raise_for_status(self): pass
        async def json(self): return {"updates": [{"slug": "clock", "to": {"tag": "v2"}}, {"slug": "elsewhere", "to": {"tag": "v9"}}]}

    host = mock.Mock(state={"extension_updates": [{"slug": "ticker", "to": {"tag": "v3"}}, {"slug": "gone", "to": {"tag": "v1"}}]})
    host.set_state = lambda key, value: host.state.__setitem__(key, value)
    host.http.get = mock.Mock(return_value=Res())
    app = {"host": host, "updates": mock.Mock(snapshot=lambda: {"current": "1.0.0"})}
    with mock.patch.object(extensions.market, "installed_tags", lambda: {"ticker": "v1", "clock": "v1"}):
        assert await extensions._check_extension_updates(app, "clock") == [{"slug": "clock", "to": {"tag": "v2"}}]
        assert "have=clock@v1" in str(host.http.get.call_args[0][0])
        assert [u["slug"] for u in host.state["extension_updates"]] == ["ticker", "clock"], "one check keeps the others, drops removed ones"
        assert await extensions._check_extension_updates(app, "nope") == [] and host.http.get.call_count == 1

asyncio.run(extension_check())


async def share_check():
    answer = {"updates": [], "shares": [
        {"slug": "sun-clock-4821", "kind": "widget", "title": "Sun clock", "from": 2, "to": 3, "changes": "Bigger digits"},
        {"slug": "night-owl-7341", "kind": "theme", "title": "Night owl", "from": 1, "to": 5},
        {"slug": "stranger-9157", "kind": "widget", "to": 9}, {"slug": "sun-clock-4821", "kind": "widget", "to": "4"}]}

    class Res:
        async def __aenter__(self): return self
        async def __aexit__(self, *_): pass
        def raise_for_status(self): pass
        async def json(self): return answer

    cfg = {"pages": [{"widgets": [
        {"id": "w-sun-old", "type": "clock", "share": {"slug": "sun-clock-4821", "revision": 2}},
        {"id": "stack-1", "type": "stack", "children": [{"id": "w-sun-new", "type": "clock", "share": {"slug": "sun-clock-4821", "revision": 3}}]},
        {"id": "w-forged", "type": "clock", "share": {"slug": "../admin", "revision": 1}},
        {"id": "w-mine", "type": "clock"}]}],
        "themes": [{"id": "owl", "name": "Owl", "share": {"slug": "night-owl-7341", "revision": 1}}, {"id": "plain", "share": {"slug": "x", "revision": True}}]}
    host = mock.Mock(state={}, deck=cfg)
    host.set_state = lambda key, value: host.state.__setitem__(key, value)
    host.http.get = mock.Mock(return_value=Res())
    app = {"host": host, "updates": mock.Mock(snapshot=lambda: {"current": "1.0.0"})}
    with mock.patch.object(extensions.market, "installed_tags", lambda: {}):
        await extensions._check_extension_updates(app)
        query = host.http.get.call_args[0][0].query
        assert query["shares"] == "sun-clock-4821@2,night-owl-7341@1" and "have" not in query, "one request, lowest revision per share, forged origins left out"
        found = {u["slug"]: u["targets"] for u in host.state["share_updates"]}
        assert found == {"sun-clock-4821": ["w-sun-old"], "night-owl-7341": ["owl"]}, "only what is older than the new revision is a target"
        cfg["pages"][0]["widgets"][0]["share"]["revision"] = 3
        assert [u["slug"] for u in extensions.market.share_updates(cfg, host.state["share_updates"])] == ["night-owl-7341"], "an entry goes once its targets are updated"
        await extensions._check_extension_updates(app, "clock")
        assert host.http.get.call_count == 1, "a check of one extension leaves the shares alone"

asyncio.run(share_check())


async def shared_themes():
    class Res:
        async def __aenter__(self): return self
        async def __aexit__(self, *_): pass
        def raise_for_status(self): pass
        async def json(self): return {"items": [{"slug": "night-owl-7341", "title": "Night owl"}, "junk", {"title": "no slug"}]}

    host = mock.Mock()
    host.http.get = mock.Mock(return_value=Res())
    app = web.Application()
    app["host"] = host
    for _ in range(2):
        res = await extensions.share_list(make_mocked_request("GET", "/api/admin/shares?kind=theme", app=app))
        assert [i["slug"] for i in json.loads(res.body)["items"]] == ["night-owl-7341"]
    assert host.http.get.call_count == 1, "the list is cached"
    for bad in ("?kind=extension", ""):
        try:
            await extensions.share_list(make_mocked_request("GET", f"/api/admin/shares{bad}", app=app))
            raise AssertionError(bad)
        except web.HTTPBadRequest:
            pass
    class Down(Res):
        def raise_for_status(self): raise aiohttp.ClientResponseError(None, (), status=502)

    host.http.get = mock.Mock(return_value=Down())
    for route, path in ((extensions.share_list, "/api/admin/shares?kind=widget"), (extensions.market_list, "/api/admin/market")):
        res = await route(make_mocked_request("GET", path, app=app))
        assert res.status == 200 and json.loads(res.body)["offline"] is True, "a market that is down or redeploying reads as offline, never as an error"
    for slug in ("../admin", "UPPER", "a" * 65):
        try:
            await extensions.share_get(make_mocked_request("GET", "/api/admin/shares/x", app=app, match_info={"slug": slug}))
            raise AssertionError(slug)
        except web.HTTPNotFound:
            pass

    class Detail(Res):
        def __init__(self, url): self.url = str(url)
        async def json(self): return {"data": "bare"} if self.url.endswith("/download") else {"slug": "night-owl-7341", "revision": 4, "data": {"dashhub_theme": 1, "name": "Owl"}}

    host.http.get = mock.Mock(side_effect=Detail)
    res = await extensions.share_get(make_mocked_request("GET", "/api/admin/shares/night-owl-7341", app=app, match_info={"slug": "night-owl-7341"}))
    assert json.loads(res.body) == {"dashhub_theme": 1, "name": "Owl"} and res.headers["X-Share-Revision"] == "4", "the data comes with the revision it was taken at"
    assert [str(c[0][0]).rsplit("/", 1)[1] for c in host.http.get.call_args_list] == ["night-owl-7341", "download"], "the download is still counted"
    app["market_cache"].clear()
    host.http.get.reset_mock()
    await extensions.share_get(make_mocked_request("GET", "/api/admin/shares/night-owl-7341?preview=1", app=app, match_info={"slug": "night-owl-7341"}))
    assert host.http.get.call_count == 1, "a card drawn in the store is not a download"
    host.http.get = mock.Mock(return_value=Res())
    for query in ("", "&sort=popular", "&sort=odd"):
        await extensions.share_list(make_mocked_request("GET", f"/api/admin/shares?kind=widget{query}", app=app))
    assert [c[0][0].query["sort"] for c in host.http.get.call_args_list] == ["new", "popular"], "the newest first unless asked"

    class Page(Res):
        async def json(self): return {"items": [{"slug": "night-owl-7341"}], "next": 3}

    host.http.get = mock.Mock(return_value=Page())
    ask = lambda query: extensions.share_list(make_mocked_request("GET", f"/api/admin/shares?kind=widget{query}", app=app))
    for query, sent in (("&page=2&q=night%20owl", {"page": "2", "q": "night owl"}), ("&page=0&q=%20", {}), ("&page=-1&q=" + "a" * 90, {"q": "a" * 80})):
        app["market_cache"].clear()
        assert json.loads((await ask(query)).body)["next"] == 3
        assert dict(host.http.get.call_args[0][0].query) == {"kind": "widget", "sort": "new", **sent}, query
    app["market_cache"]["other"] = (time.monotonic(), {})
    host.http.get.reset_mock()
    await ask("&page=1")
    await ask("&page=1")
    await ask("&page=1&fresh=1")
    assert host.http.get.call_count == 2 and "fresh" not in host.http.get.call_args[0][0].query, "a refresh asks the market again"
    assert "other" in app["market_cache"], "a refresh of the shares leaves the rest of the cache"

asyncio.run(shared_themes())

print("market routes: ok")

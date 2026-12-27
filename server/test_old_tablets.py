import asyncio
import contextlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from aiohttp import ClientSession, web

os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
sys.path.insert(0, str(Path(__file__).resolve().parent))

from dashhub import legacy, xdg  # noqa: E402
from dashhub.legacy import APK, COOKIE, MARK, OldTablets, clean_touches  # noqa: E402
from dashhub.routes.base import access, guard  # noqa: E402
from dashhub.routes.legacy import routes  # noqa: E402

TABLET = "192.168.7.7"
SIZE = "w=1024&h=600&density=1.0"


class FakeBrowser:
    started = 0
    broken = False
    slow = 0

    def __init__(self):
        self.listeners, self.told, self.cookies, self.stopped = {}, [], [], False

    async def start(self, path, parent):
        FakeBrowser.started += 1
        self.ended = asyncio.Event()
        if FakeBrowser.slow:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self.ended.wait(), FakeBrowser.slow)
                raise legacy.BrowserError("ended")

    def end(self):
        self.ended.set()

    async def call(self, method, session=None, **params):
        if FakeBrowser.broken and method == "Page.navigate":
            raise legacy.BrowserError("broken")
        if method == "Storage.setCookies":
            self.cookies += params["cookies"]
        if method == "Page.navigate":
            self.listeners[session]("Page.domContentEventFired", {})
        if method == "Page.startScreencast":
            self.listeners[session]("Page.screencastFrame", {"sessionId": 1, "data": "/9j/2Q=="})
        return {"Target.createBrowserContext": {"browserContextId": f"c{len(self.cookies)}"}, "Target.createTarget": {"targetId": "t"},
                "Target.attachToTarget": {"sessionId": f"s{len(self.cookies)}"}}.get(method, {})

    async def tell(self, method, session=None, **params):
        self.told.append((method, params))

    async def stop(self):
        self.stopped = True


async def main():
    settings = {"port": 44444, "pc_ip": "127.0.0.1", "hub_url": "http://192.168.7.1:44444/", "clients": [{"ip": TABLET, "can": "view"}], "casts": [],
                "others": "none"}
    tablets = OldTablets(settings, Path(tempfile.mkdtemp()), access)

    @web.middleware
    async def from_tablet(req, handler):
        # Requests on the public port come from whatever address the test names.
        return await handler(req.clone(remote=req.headers["X-From"]) if "X-From" in req.headers else req)

    async def role(req):
        return web.json_response({"role": req["role"], "from": req.remote})

    app = web.Application(middlewares=[from_tablet, guard(settings)])
    app["old_tablets"], app["refused"] = tablets, {}
    app.add_routes(routes)
    for path in ("/", "/edit", "/api/admin/private"):
        app.router.add_get(path, role)
    app.router.add_post("/api/control/x", role)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    tablets.runner = runner
    port = site._server.sockets[0].getsockname()[1]
    settings["_hosts"].add(f"127.0.0.1:{port}")
    base, tablet = f"http://127.0.0.1:{port}", {"X-From": TABLET}

    with patch.object(legacy, "Browser", FakeBrowser), patch.object(legacy, "find_browser", lambda: ("Chrome", "chrome")), \
            patch.object(legacy, "LINGER", 0.2), patch.object(legacy, "KEEPALIVE", 0.2):
        async with ClientSession() as http:
            async with http.get(f"{base}/api/old-tablet/stream?{SIZE}", headers=tablet) as resp:
                assert resp.status == 409, "off until the owner turns it on"
            async with http.get(f"{base}/old-tablet.apk", headers=tablet) as resp:
                assert resp.status == 404
            assert FakeBrowser.started == 0 and tablets.port is None, "nothing runs while it is off"

            settings["old_tablets"] = True
            async with http.get(f"{base}/api/old-tablet/stream?{SIZE}", headers={"X-From": "192.168.7.99"}) as resp:
                assert resp.status == 403, "a tablet the owner has not allowed gets nothing"
            for bad in ("w=1&h=600", "w=x&h=600", "w=9999&h=600", "h=600", "w=1024&h=600&density=nan"):
                async with http.get(f"{base}/api/old-tablet/stream?{bad}", headers=tablet) as resp:
                    assert resp.status == 400, bad
            for headers in ({}, {**tablet, "Sec-Fetch-Site": "cross-site"}):
                async with http.get(f"{base}/api/old-tablet/stream?{SIZE}", headers=headers) as resp:
                    assert resp.status == 403, "this PC and other websites get no page"
            assert FakeBrowser.started == 0
            async with http.get(f"{base}/old-tablet.apk", headers=tablet) as resp:
                assert resp.status == 200 and (await resp.read())[:2] == b"PK"
            async with http.get(f"{base}/old-tablet", headers=tablet) as resp:
                assert f"dashhub-old://127.0.0.1:{port}/" in await resp.text()

            stream = await http.get(f"{base}/api/old-tablet/stream?{SIZE}", headers=tablet)
            assert stream.status == 200 and b"dashhubframe" in await stream.content.readline()
            assert FakeBrowser.started == 1 and tablets.status()["tablets"] == 1
            other = await http.get(f"{base}/api/old-tablet/stream?w=800&h=480", headers=tablet)
            assert FakeBrowser.started == 1 and len(tablets.views) == 2, "one browser for every tablet, one tab each"
            other.close()

            inner, token = f"http://127.0.0.1:{tablets.port}", tablets.browser.cookies[0]["value"]
            drawn = {"Cookie": f"{COOKIE}={token}", "User-Agent": MARK}
            async with http.get(f"{inner}/", headers=drawn) as resp:
                assert await resp.json() == {"role": "view", "from": TABLET}, "the page has the rights of its tablet"
            for path in ("/edit", "/api/admin/private"):
                async with http.get(inner + path, headers=drawn) as resp:
                    assert resp.status == 403, path
            async with http.post(f"{inner}/api/control/x", headers=drawn) as resp:
                assert resp.status == 403, "a view-only tablet controls nothing"
            for headers in ({}, {"Cookie": f"{COOKIE}=wrong"}, {**drawn, "Host": "evil.example"}, {**drawn, "Origin": "http://evil.example"}):
                async with http.get(f"{inner}/", headers=headers) as resp:
                    assert resp.status == 403, "the inner port never falls back to this PC's rights"
            async with http.get(f"{base}/edit", headers={"User-Agent": f"x {MARK}"}) as resp:
                assert resp.status == 403, "a drawn page cannot reach the port where it would pass for this PC"
            async with http.get(f"{base}/edit") as resp:
                assert (await resp.json())["role"] == "admin"

            touch = f"{base}/api/old-tablet/touch?view={stream.headers['X-DashHub-View']}"
            body = {"events": [["down", 0.5, 0.5], ["move", 1, 1], ["up", 1, 1]]}
            async with http.post(touch, json=body, headers=tablet) as resp:
                assert resp.status == 200
            sent = [p for m, p in tablets.browser.told if m == "Input.dispatchTouchEvent"]
            assert [p["type"] for p in sent] == ["touchStart", "touchMove", "touchEnd"] and sent[0]["touchPoints"] == [{"x": 512, "y": 300}]
            settings["clients"].append({"ip": "192.168.7.8", "can": "control"})
            async with http.post(touch, json=body, headers={"X-From": "192.168.7.8"}) as resp:
                assert resp.status == 404, "a tablet only touches its own page"
            async with http.post(touch, data="{", headers=tablet) as resp:
                assert resp.status == 400

            await asyncio.sleep(0.3)
            assert ("Page.screencastFrameAck", {"sessionId": 1}) in tablets.browser.told
            browser = tablets.browser
            stream.close()
            for _ in range(40):
                await asyncio.sleep(0.1)
                if tablets.browser is None:
                    break
            assert browser.stopped and tablets.browser is None and not tablets.views, "the browser closes after the last tablet"

            stream = await http.get(f"{base}/api/old-tablet/stream?{SIZE}", headers=tablet)
            settings["clients"].clear()
            await asyncio.wait_for(stream.read(), 3)
            settings["clients"].append({"ip": TABLET, "can": "control"})
            stream = await http.get(f"{base}/api/old-tablet/stream?{SIZE}", headers=tablet)
            settings["old_tablets"] = False
            await tablets.stop()
            await asyncio.wait_for(stream.read(), 3)
            assert tablets.browser is None and not tablets.views, "turning it off stops everything"

            settings["old_tablets"], FakeBrowser.broken = True, True
            async with http.get(f"{base}/api/old-tablet/stream?{SIZE}", headers=tablet) as resp:
                assert resp.status == 503
            await asyncio.sleep(0.6)
            assert tablets.browser is None, "a page that fails to open does not leave the browser running"

            FakeBrowser.broken, FakeBrowser.slow = False, 10
            joins = [asyncio.create_task(http.get(f"{base}/api/old-tablet/stream?w={w}&h=600", headers=tablet)) for w in (900, 901)]
            await asyncio.sleep(0.3)
            started, at = FakeBrowser.started, time.monotonic()
            await tablets.stop(over=True)
            assert time.monotonic() - at < 1, "stopping does not wait for a tablet that is connecting"
            assert [r.status for r in await asyncio.gather(*joins)] == [503, 503] and FakeBrowser.started == started
            tablets.over, FakeBrowser.slow = False, 0

            streams = [await http.get(f"{base}/api/old-tablet/stream?w={w}&h=600", headers=tablet) for w in range(800, 800 + legacy.MAX_VIEWS)]
            async with http.get(f"{base}/api/old-tablet/stream?{SIZE}", headers=tablet) as resp:
                assert resp.status == 429
            for stream in streams:
                stream.close()
            await tablets.stop()

    with patch.object(legacy, "find_browser", lambda: None):
        settings["old_tablets"] = True
        async with ClientSession() as http, http.get(f"{base}/api/old-tablet/stream?{SIZE}", headers=tablet) as resp:
            assert resp.status == 503 and await resp.json() == {"error": "no_browser"}
    await runner.cleanup()


for wrong in (None, [], {}, {"events": "x"}, {"events": [["tap", 0, 0]]}, {"events": [["down", 2, 0]]}, {"events": [["down", True, 0]]},
              {"events": [["down", 0]]}, {"events": [["up", 0, 0]] * 201}, json.loads('{"events": [["down", NaN, 0]]}')):
    try:
        clean_touches(wrong)
    except web.HTTPBadRequest:
        continue
    raise AssertionError(wrong)


def clean_env_appimage():
    with patch.dict(os.environ, {
        "APPDIR": "/tmp/.mount_dashhub", "LD_LIBRARY_PATH": "/tmp/.mount_dashhub/usr/lib",
        "LD_LIBRARY_PATH_ORIG": "/tmp/.mount_dashhub/usr/lib:/opt/vendor/lib",
        "LD_PRELOAD_ORIG": "/tmp/.mount_dashhub/usr/lib/libfoo.so:/opt/vendor/preload.so",
        "PYTHONHOME": "/tmp/.mount_dashhub/usr", "PYTHONPATH": "/tmp/.mount_dashhub/usr/lib/python",
    }, clear=True):
        env = xdg.clean_env()
        assert env["LD_LIBRARY_PATH"] == "/opt/vendor/lib", env
        assert env["LD_PRELOAD"] == "/opt/vendor/preload.so", env
        assert "PYTHONHOME" not in env and "PYTHONPATH" not in env, env
    with patch.dict(os.environ, {
        "APPDIR": "/tmp/.mount_dashhub", "LD_LIBRARY_PATH_ORIG": "/tmp/.mount_dashhub/usr/lib:/tmp/.mount_dashhub/usr/lib64",
    }, clear=True):
        env = xdg.clean_env()
        assert "LD_LIBRARY_PATH" not in env, env
    with patch.dict(os.environ, {"LD_LIBRARY_PATH": "/tmp/.mount_dashhub/usr/lib", "LD_LIBRARY_PATH_ORIG": "/opt/vendor/lib"}, clear=True):
        env = xdg.clean_env()
        assert env["LD_LIBRARY_PATH"] == "/opt/vendor/lib", env


assert APK.is_file()
clean_env_appimage()
asyncio.run(main())
print("old tablets: ok")

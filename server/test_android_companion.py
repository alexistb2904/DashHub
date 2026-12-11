"""ADB fixtures and real HTTP requests to the restricted reverse-tunnel listener."""
import asyncio
import platform
from unittest.mock import patch

from aiohttp import ClientSession, CookieJar, web

from dashhub.android import AdbError, AndroidBridge, parse_devices, private_endpoint
from dashhub.routes.base import guard


async def test_http():
    bridge = AndroidBridge()
    calls = []

    async def adb(*args, **_):
        calls.append(args)
        return "List of devices attached\nABC123 device model:Pixel_7\n" if args[0] == "devices" else "Status: ok"

    async def role(req):
        return web.json_response({"role": req["role"], "see": req["see"], "commands": req["commands"]})

    settings = {"port": 44444, "pc_ip": "127.0.0.1", "clients": [], "casts": [], "others": "control"}
    app = web.Application(middlewares=[guard(settings)])
    from dashhub.routes.android import routes
    app.add_routes(routes)
    app["android"] = bridge
    app["refused"] = {}
    app.router.add_get("/", role)
    app.router.add_get("/edit", role)
    app.router.add_get("/api/admin/private", role)
    app.router.add_post("/api/control/button", role)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    try:
        bridge.runner = runner
        with patch.object(bridge, "adb", adb):
            await bridge.start(settings, "ABC123", "Desk & monitor")
            first_identity = bridge.screen
            url = f"http://127.0.0.1:{bridge.port}"
            token = bridge.bootstrap
            jar = CookieJar(unsafe=True)
            async with ClientSession(cookie_jar=jar) as client:
                async with client.get(url) as resp:
                    assert resp.status == 403
                async with client.get(url + "/", params={"usb": token, "profile": "Desk & monitor"}, allow_redirects=False) as resp:
                    assert resp.status == 303
                    assert resp.headers["Location"] == "/?companion=1&profile=Desk+%26+monitor"
                    assert token not in str(resp.headers)
                    assert "HttpOnly" in resp.headers["Set-Cookie"]
                async with client.get(url) as resp:
                    assert await resp.json() == {"role": "control", "see": "view", "commands": False}
                async with client.get(url + "/", params={"usb": token}) as resp:
                    assert resp.status == 403
                for path in ("/edit", "/api/admin/private", "/api/admin/android"):
                    async with client.get(url + path) as resp:
                        assert resp.status == 403, path
                async with client.post(url + "/api/admin/android", json={"action": "stop"}) as resp:
                    assert resp.status == 403
                async with client.post(url + "/api/control/button", headers={"Origin": url}) as resp:
                    assert resp.status == 200
                async with client.post(url + "/api/control/button", headers={"Origin": "https://example.test"}) as resp:
                    assert resp.status == 403
                await bridge.stop(settings)
                # Reuse an already-accepted keep-alive socket after the listener is closed.
                # It must never fall back to loopback-admin authorization.
                try:
                    async with client.get(url + "/api/admin/private") as resp:
                        assert resp.status == 403
                except OSError:
                    pass
                await bridge.start(settings, "ABC123", "")
                assert bridge.screen != first_identity
                assert settings["_android_usb"] == bridge.screen
                bridge.expires = 0
                async with client.get(f"http://127.0.0.1:{bridge.port}/", params={"usb": bridge.bootstrap}) as resp:
                    assert resp.status == 403
            await bridge.stop(settings)
            assert "_android_usb" not in settings
            assert calls[1][2:4] == ("reverse", "--no-rebind")
            assert calls[2][2:8] == ("shell", "am", "start", "-W", "-n", "com.dashhub.companion/.MainActivity")
            assert any(cmd[2:4] == ("reverse", "--remove") for cmd in calls)
    finally:
        await bridge.stop(settings)
        await runner.cleanup()


def test_platform_tools():
    devices = parse_devices("List of devices attached\n"
                           "ABC123 device product:foo model:Pixel_6 transport_id:1\n"
                           "192.168.1.2:38000 device model:Tablet\n"
                           "NEXT unauthorized usb:123\n"
                           "OFF offline\n")
    assert [d["state"] for d in devices] == ["device", "device", "unauthorized", "offline"]
    assert devices[0]["model"] == "Pixel 6" and not devices[0]["wireless"] and devices[1]["wireless"]
    assert private_endpoint("192.168.1.20:37123") == "192.168.1.20:37123"
    for value in (None, "127.0.0.1:38000", "1.1.1.1:38000", "192.168.0.1:9", "192.168.1.20:65536",
                  "192.168.1.20:37123;echo", "example.com:37123", "192.168.400.1:38000"):
        try:
            private_endpoint(value)
        except AdbError:
            pass
        else:
            raise AssertionError(value)


if __name__ == "__main__":
    test_platform_tools()
    asyncio.run(test_http())
    print(f"Android companion: ADB fixtures and restricted HTTP transport passed ({platform.system()})")

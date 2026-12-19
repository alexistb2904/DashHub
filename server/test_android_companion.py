import asyncio
import platform
import tempfile
from pathlib import Path
from unittest.mock import patch

from aiohttp import ClientSession, CookieJar, web

from dashhub.android import AdbError, AndroidBridge, parse_devices, private_endpoint
from dashhub.companion import Companions, digest
from dashhub.routes.base import guard


async def test_http():
    bridge = AndroidBridge()
    calls = []

    async def adb(*args, **_):
        calls.append(args)
        if args[0] == "devices":
            return "List of devices attached\nABC123 device model:Pixel_7\n"
        return "package:com.dashhub.companion\n" if "pm" in args else "Status: ok"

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
            commands = [cmd[2:] for cmd in calls if cmd[0] == "-s" and "pm" not in cmd]
            assert commands[0][:2] == ("reverse", "--no-rebind")
            assert commands[1][:6] == ("shell", "am", "start", "-W", "-n", "com.dashhub.companion/.MainActivity")
            assert any(cmd[2:4] == ("reverse", "--remove") for cmd in calls)
    finally:
        await bridge.stop(settings)
        await runner.cleanup()


async def test_install():
    apk = b"PK" + b"x" * 300_000

    async def release(_):
        return web.json_response({"assets": [{"name": "notes.txt"}, {"name": "DashHub-Companion.apk", "size": len(apk),
                                              "browser_download_url": f"{base}/download/DashHub-Companion.apk"}]})

    async def download(_):
        return web.Response(body=apk)

    app = web.Application()
    app.router.add_get("/release", release)
    app.router.add_get("/download/DashHub-Companion.apk", download)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    base = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
    bridge, pushed = AndroidBridge(), []

    async def adb(*args, **_):
        if args[0] == "devices":
            return "List of devices attached\nABC123 device model:Pixel_7\n"
        if "pm" in args:
            return ""
        with open(args[-1], "rb") as file:
            pushed.append((args[:4], file.read()))
        return "Performing Streamed Install\nSuccess"

    try:
        with patch.object(bridge, "adb", adb), patch("dashhub.android.RELEASE", base + "/release"), \
                patch("dashhub.android.DOWNLOADS", base + "/download/"):
            assert (await bridge.devices())[0]["installed"] is False
            bridge.begin_install("ABC123")
            await asyncio.wait_for(bridge.installer, 10)
            assert bridge.install == {"serial": "ABC123", "phase": "done", "progress": 1.0}
            assert pushed == [(("-s", "ABC123", "install", "-r"), apk)]
        with patch.object(bridge, "adb", adb), patch("dashhub.android.RELEASE", base + "/release"):
            bridge.begin_install("ABC123")
            await asyncio.wait_for(bridge.installer, 10)
            assert bridge.install["error"] == "download", "an APK outside the DashHub releases is never fetched"
    finally:
        await runner.cleanup()


async def test_usb_wake():
    tablet, other = "TABLETSERIAL432197", "OTHERSERIAL998877"
    service = Companions(Path(tempfile.mkdtemp()).resolve() / "companions.json")
    service.devices = {
        "usb1": {"name": "Tab", "model": "", "transport": "usb", "binding": digest(tablet), "hash": "", "revision": 0, "settings": {}},
        "wifi1": {"name": "Wall", "model": "", "transport": "wifi", "binding": "", "hash": "", "revision": 0, "settings": {}},
    }
    try:
        service.set_usb_wake("wifi1", True)
    except ValueError:
        pass
    else:
        raise AssertionError("only a USB tablet can be woken over ADB")
    settings = {"port": 44444, "pc_ip": "127.0.0.1", "clients": [], "casts": [], "others": "control"}
    runner = web.AppRunner(web.Application(), access_log=None)
    await runner.setup()
    bridge = AndroidBridge()
    bridge.runner = runner
    calls, alias = [], {"ok": True}

    async def adb(*args, **_):
        calls.append(args)
        if args[0] == "devices":
            return f"List of devices attached\n{other} device model:Phone\n{tablet} device model:Tab\n"
        if "pm" in args:
            return "package:com.dashhub.companion\n"
        if "com.dashhub.companion/.UsbWake" in args and not alias["ok"]:
            raise AdbError("command")
        return "Starting: Intent"

    try:
        with patch.object(bridge, "adb", adb):
            await bridge.wake_usb(settings, service, tries=1)
            assert calls == [], "without the option nothing reaches ADB"
            service.set_usb_wake("usb1", True)
            service.devices["usb1"]["profile"] = "desk"
            await bridge.wake_usb(settings, service, tries=1)
            assert bridge.serial == tablet
            sent = [c[2:] for c in calls if c[0] == "-s" and "pm" not in c]
            assert all(c[1] == tablet for c in calls if c[0] == "-s" and "pm" not in c)
            assert sent[0][:2] == ("reverse", "--no-rebind")
            assert sent[1] == ("shell", "input", "keyevent", "KEYCODE_WAKEUP")
            assert sent[2][:5] == ("shell", "am", "start", "-n", "com.dashhub.companion/.UsbWake")
            assert "profile=desk" in " ".join(sent[2])
            assert not any("dismiss-keyguard" in " ".join(c) or "unlock" in " ".join(c) for c in calls)
            assert service.tickets[bridge.screen]["profile"] == "desk"
            await bridge.stop(settings)
            calls.clear()
            alias["ok"] = False
            await bridge.wake_usb(settings, service, tries=1)
            sent = [c[2:] for c in calls if c[0] == "-s" and "pm" not in c]
            assert sent[-1][:6] == ("shell", "am", "start", "-W", "-n", "com.dashhub.companion/.MainActivity"), \
                "an older Companion still opens behind its prompt"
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
    with patch("socket.gethostbyname", return_value="192.168.1.20"):
        assert private_endpoint("tablet.lan:37123") == "192.168.1.20:37123"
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
    asyncio.run(test_install())
    asyncio.run(test_usb_wake())
    print(f"Android companion: ADB fixtures and restricted HTTP transport passed ({platform.system()})")

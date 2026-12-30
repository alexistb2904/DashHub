import asyncio
import io
from contextlib import redirect_stdout
import socket
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from aiohttp import ClientSession, web

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.automation.automations import Automations
from dashhub.mobile.android import AndroidBridge
from dashhub.mobile.companion import Companions, clean_state, clean_settings
from dashhub.mobile.phones import Phones
from dashhub.routes.base import guard
from dashhub.routes.companion import routes


class Host:
    def __init__(self):
        self.state, self.deck, self.tasks = {}, {}, {}

    def set_state(self, key, value):
        self.state[key] = value

    def publish(self, *args):
        pass


async def run(path):
    now = [1_000.0]
    host = Host()
    service = Companions(path, clock=lambda: now[0])
    host.phones = Phones(service)
    bridge = AndroidBridge()
    settings = {"pc_ip": "127.0.0.1", "clients": [], "casts": [], "others": "none",
                "_companion_screen": service.screen_for}

    @web.middleware
    async def simulate_lan(req, handler):
        return await handler(req.clone(remote="192.168.10.42") if req.headers.get("X-Test-Lan") else req)

    async def role(req):
        return web.json_response({"role": req["role"], "commands": req["commands"]})

    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    settings["port"] = listener.getsockname()[1]
    normal = f"http://127.0.0.1:{settings['port']}"
    settings["hub_url"] = normal + "/"
    app = web.Application(middlewares=[simulate_lan, guard(settings)])
    app["settings"], app["android"], app["companion"], app["refused"], app["host"] = settings, bridge, service, {}, host
    app.add_routes(routes)
    app.router.add_get("/api/test", role)
    app.router.add_post("/api/test", role)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    bridge.runner = runner
    site = web.SockSite(runner, listener)
    await site.start()
    lan = {"X-Test-Lan": "1"}
    calls = []

    async def adb(*args, **kwargs):
        calls.append(args)
        return "List of devices attached\nABC123 device model:Pixel" if args[0] == "devices" else "Status: ok"

    try:
        async with ClientSession() as client:
            async with client.post(normal + "/api/admin/companion/pair", headers=lan) as res:
                assert res.status == 403
            async with client.post(normal + "/api/admin/companion/pair") as res:
                data = await res.json()
            assert data["expires"] == 1120 and data["left"] == 120
            key = data["url"].split("companion_pair=")[1]
            async with client.get(normal + "/api/admin/companion/qr") as res:
                assert res.status == 200 and "<svg" in await res.text()
            url = normal + "/api/companion/pair"
            async with client.post(url, json={"ticket": key}) as res:
                assert res.status == 403, "host loopback is not a native LAN endpoint"
            async with client.post(url, headers={**lan, "Origin": "http://example.test"}, json={"ticket": key}) as res:
                assert res.status == 403
            payload = {"ticket": key, "name": " Desk\x00 tablet ", "model": "Android"}
            async with client.post(url, headers=lan, json=payload) as res:
                assert res.status == 200, await res.text()
                paired = await res.json()
            async with client.post(url, headers=lan, json=payload) as res:
                assert res.status == 403, "the used pairing ticket must not work twice"
            async with client.get(normal + "/api/test", headers=lan) as res:
                assert await res.json() == {"role": "control", "commands": True}, "a phone paired with a code controls the PC from the start"
            service.patch(paired["id"], None, {"can": "view"})
            for endpoint in ("/api/test", "/api/admin/companion/pair"):
                async with client.post(normal + endpoint, headers=lan) as res:
                    assert res.status == 403
            sync = "/api/companion/sync"
            auth = {**lan, "Authorization": "Bearer " + paired["token"]}
            async with client.post(normal + sync, headers=lan, json={}) as res:
                assert res.status == 401
            uid = paired["id"]
            edit = normal + "/api/admin/companion/" + uid
            async with client.patch(edit, json={"activeBrightness": 75, "ringer": "silent", "oled": True}) as res:
                assert res.status == 200
            async with client.patch(edit, json={"enableDebugging": True}) as res:
                assert res.status == 400
            async with client.patch(edit, json={"screen": {"can": "admin"}}) as res:
                assert res.status == 400, "a companion can never be given the PC's own rights"
            async with client.patch(edit, json={"screen": {"can": "control", "show": "pages:home,music", "side": "top"}}) as res:
                assert res.status == 200 and (await res.json())["revision"] == 1, "screen rights do not resend native settings"
            for bar, kept in (("swipe", "swipe"), ("", None)):
                async with client.patch(edit, json={"screen": {"bar": bar}}) as res:
                    screen = (await res.json())["screen"]
                    assert res.status == 200 and screen.get("bar") == kept and screen["side"] == "top", "a screen goes back to the automatic bar"
            async with client.get(normal + "/api/test", headers=lan) as res:
                assert await res.json() == {"role": "control", "commands": True}
            async with client.patch(edit, json={"batteryFloor": 30}) as res:
                assert (await res.json())["revision"] == 2
            async with client.post(normal + sync, headers=auth, json={"ack": 0, "settings": {"activeBrightness": 20}, "state": {"battery": 40, "charging": True, "network": "wifi", "internet": True, "ringer": "normal"}}) as res:
                result = await res.json()
                assert result["revision"] == 2 and result["settings"]["activeBrightness"] == 75
                assert result["settings"]["ringer"] == "silent"
            held = asyncio.ensure_future(client.post(normal + sync, headers=auth, json={"ack": 2, "wait": 20}))
            await asyncio.sleep(0.2)
            assert not held.done(), "a device with nothing new waits for a change"
            async with client.patch(edit, json={"idleMinutes": 5}) as res:
                assert res.status == 200
            async with await asyncio.wait_for(held, 3) as res:
                assert (await res.json())["revision"] == 3, "a PC change answers the waiting device at once"
            held = asyncio.ensure_future(client.post(normal + sync, headers=auth, json={"ack": 3, "wait": 1, "settings": {"activeBrightness": 30}}))
            await asyncio.sleep(0.2)
            async with client.post(normal + sync, headers=auth, json={"ack": 3, "settings": {"activeBrightness": 50}}) as res:
                assert res.status == 200
            async with await asyncio.wait_for(held, 3) as res:
                assert (await res.json())["settings"]["activeBrightness"] == 50, "a held sync never brings back the settings it carried"
            hardware = normal + "/api/companion/hardware"
            async with client.post(hardware, headers=lan, json={"ir": True}) as res:
                assert res.status == 401, "only a paired phone lends its hardware"
            asked = asyncio.ensure_future(client.post(hardware, headers=auth, json={"ir": True, "wait": 20}))
            await asyncio.sleep(0.2)
            assert not asked.done() and host.phones.all()[uid]["ir"], "the phone is known while its request waits"
            host.phones.push(uid, {"do": "keys", "keys": "a"})
            async with await asyncio.wait_for(asked, 3) as res:
                assert await res.json() == {"commands": [{"do": "keys", "keys": "a"}]}
            async with client.post(hardware, headers=auth, json={"bye": True}) as res:
                assert await res.json() == {"commands": []} and not host.phones.all(), "a phone that stops says so"
            sensors = normal + "/api/companion/sensors"
            async with client.post(sensors, headers=lan, json={"near": True}) as res:
                assert res.status == 401
            for bad in ({"near": "yes"}, {"light": -1}, {"light": 1.5}, {"light": True}, {"light": 10**7}, {"humidity": 40}, [1]):
                async with client.post(sensors, headers=auth, json=bad) as res:
                    assert res.status == 400, bad
            assert "phones" not in host.state
            autos = Automations(host)
            fired = []
            autos.launch = fired.append
            near = {"id": "near", "trigger": {"kind": "when", "conds": [{"path": "phones.desk_tablet.near", "op": "true"}]}}
            light = {"id": "light", "trigger": {"kind": "change", "path": "phones.desk_tablet.light"}}
            for auto in (near, light):
                autos._check(auto, None, False, 0)
            async with client.post(sensors, headers=auth, json={"light": 320, "near": True, "moving": False}) as res:
                assert res.status == 200
            assert host.state["phones"] == {"desk_tablet": {"light": 320, "near": True, "moving": False}}
            async with client.post(sensors, headers=auth, json={"light": 12, "near": True}) as res:
                assert res.status == 200
            for auto in (near, light):
                autos._check(auto, None, False, 1)
            assert fired == [near, light], "phone sensors drive state triggers"
            async with client.post(sensors, headers=auth, json={}) as res:
                assert res.status == 200 and host.state["phones"] == {}, "a hidden panel clears its readings"
            async with client.post(sensors, headers=auth, json={"near": False}) as res:
                assert host.state["phones"] == {"desk_tablet": {"near": False}}
            button = edit + "/action"
            async with client.post(button, headers=lan, json={"kind": "open_android_settings"}) as res:
                assert res.status == 403
            async with client.post(button, json={"kind": "arbitrary_intent"}) as res:
                assert res.status == 400
            async with client.post(button, json={"kind": "open_android_settings"}) as res:
                command = await res.json()
                assert res.status == 200 and command["status"] == "pending"
            async with client.post(button, json={"kind": "open_android_settings"}) as res:
                assert (await res.json())["id"] == command["id"]
            async with client.post(button, json={"kind": "open_companion_settings"}) as res:
                assert res.status == 409
            async with client.post(normal + sync, headers=auth, json={"ack": 3, "actionAck": {"id": "wrong", "result": "opened"}}) as res:
                assert (await res.json())["action"]["id"] == command["id"]
            diagnostics = {"android": "16", "sdk": 36, "appVersion": "0.2.1", "uptimeSeconds": 321,
                           "serial": "PRIVATE-SERIAL"}
            async with client.post(normal + sync, headers=auth, json={"ack": 3, "state": {"battery": 40, "ringer": "silent", "diagnostics": diagnostics},
                                                                      "actionAck": {"id": command["id"], "result": "opened"}}) as res:
                assert res.status == 200 and "ringer" not in (await res.json())["settings"]
            async with client.get(normal + "/api/admin/companion") as res:
                public = (await res.json())["devices"][0]
                assert public["ack"] == 3 and public["online"] and public["screen"]["can"] == "control" and public["state"]["battery"] == 40
                assert public["action"]["status"] == "opened" and public["connectedSince"] == 1000
                assert public["state"]["diagnostics"] == {k: v for k, v in diagnostics.items() if k != "serial"}
                assert public["name"] == "Desk tablet"
                assert public["address"] == "192.168.10.42"
                assert "hash" not in public and "token" not in public and "ip" not in public
            assert paired["token"] not in path.read_text()
            resumed = Companions(path)
            assert resumed.authenticate(paired["token"], "") == uid
            assert resumed.view(uid)["settings"]["oled"] is True
            async with client.post(button, json={"kind": "open_companion_settings"}) as res:
                assert res.status == 200
            now[0] += 46
            assert service.phones(bridge.screen) == {}, "an offline phone publishes nothing"
            service.sweep(bridge.screen)
            assert service.sensors == {}
            assert service.view(uid)["action"]["status"] == "expired"
            async with client.post(button, json={"kind": "open_companion_settings"}) as res:
                assert res.status == 409
            async with client.get(normal + "/api/test", headers=lan) as res:
                assert res.status == 403
            async with client.delete(edit) as res:
                assert res.status == 200
            async with client.post(normal + sync, headers=auth, json={}) as res:
                assert res.status == 401

            with patch.object(bridge, "adb", adb):
                await bridge.start(settings, "ABC123", "", service.issue)
                usb = f"http://127.0.0.1:{bridge.port}"
                parms = calls[-1]
                extra = parms[parms.index("dashhub_companion_ticket") + 1]
                async with client.post(url, headers=lan, json={"ticket": extra}) as res:
                    assert res.status == 403, "a USB ticket cannot be redeemed over LAN"
                async with client.post(usb + "/api/companion/pair", json={"ticket": extra, "name": "USB tablet"}) as res:
                    assert res.status == 200
                    usb_pair = await res.json()
                usb_auth = {"Authorization": "Bearer " + usb_pair["token"]}
                async with client.post(usb + sync, headers=usb_auth, json={"ack": 0, "state": {"battery": 81}}) as res:
                    assert res.status == 200
                async with client.post(normal + sync, headers={**lan, **usb_auth}, json={}) as res:
                    assert res.status == 401
                async with client.get(usb + "/api/admin/companion", headers=usb_auth) as res:
                    assert res.status == 403
                await bridge.stop(settings)
                assert service.view(usb_pair["id"])["online"] is False
                await bridge.start(settings, "ABC123", "", service.issue)
                usb2 = f"http://127.0.0.1:{bridge.port}"
                async with client.post(usb2 + sync, headers=usb_auth, json={}) as res:
                    assert res.status == 401, "a stale USB device token is tied to its old tunnel"
                await bridge.stop(settings)
    finally:
        await runner.cleanup()


def repairing(path):
    service = Companions(path)
    first = service.pair(service.issue()["ticket"], "Tab", "Tab", "", "192.168.10.42")
    service.patch(first["id"], {}, {"can": "control"})
    again = service.pair(service.issue()["ticket"], "Tab", "Tab", "", "192.168.10.50", first["token"])
    assert again["id"] == first["id"] and len(service.devices) == 1, "pairing again with the old token keeps the device"
    assert service.screen(again["id"])["can"] == "control" and service.authenticate(first["token"], "") is None
    other = service.pair(service.issue()["ticket"], "Tab", "Tab", "", "192.168.10.51", "not-a-token")
    assert other["id"] != first["id"] and len(service.devices) == 2


def moving(path):
    now = [1000.0]
    service = Companions(path, clock=lambda: now[0])
    a = service.pair(service.issue()["ticket"], "A", "A", "", "192.168.10.42")
    b = service.pair(service.issue()["ticket"], "B", "B", "", "192.168.10.43")
    now[0] += 10
    service.sync(b["id"], {}, "", "192.168.10.42")
    assert service.wifi_devices()["192.168.10.42"] == b["id"], "the newest check-in owns an address"
    service.patch(a["id"], {"mediaVolume": 100, "idleMinutes": 5})
    assert service.sync(a["id"], {}, "", "192.168.10.44")["settings"]["mediaVolume"] == 100
    now[0] += 601
    late = service.sync(a["id"], {}, "", "192.168.10.44")["settings"]
    assert "mediaVolume" not in late and late["idleMinutes"] == 5, "an old volume change is dropped, display settings stay"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
        repairing(Path(tmp) / "again.json")
        moving(Path(tmp) / "moving.json")
    with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()) as log:
        asyncio.run(run(Path(tmp) / "devices.json"))
        contents = log.getvalue()
        assert "Companion paired" in contents and "Companion disconnected" in contents and "settings shortcut handled" in contents
        for secret in ("PRIVATE-SERIAL", "192.168.10.42", "Desk tablet", "ABC123", "Bearer", "companion_pair="):
            assert secret not in contents, secret
    legacy = clean_state({"battery": 40, "charging": True})
    assert legacy["battery"] == 40 and legacy["charging"] is True and legacy["batteryHealth"] is None
    samples = [None] * 23 + [394]
    measured = clean_state({"batteryHealth": {
        "plugged": True, "actuallyCharging": False, "temperatureDeciC": 394,
        "voltageMv": 3900, "currentUa": -1000, "cycleCount": 4, "thermalLevel": 1,
        "history": {"levelSamples": 2, "above90Samples": 1, "hourlyMaxDeciC": samples},
        "externalControl": {"mode": "shelly", "low": 40, "high": 70, "status": "holding", "address": "private"}
    }})["batteryHealth"]
    assert measured["plugged"] is True and measured["actuallyCharging"] is False
    assert measured["temperatureDeciC"] == 394 and measured["currentUa"] == -1000
    assert measured["history"]["hourlyMaxDeciC"] == samples
    assert measured["externalControl"] == {"mode": "shelly", "low": 40, "high": 70, "status": "holding"}
    invalid = clean_state({"batteryHealth": {"temperatureDeciC": "bad", "thermalLevel": 99,
        "actuallyCharging": 1, "history": {"hourlyMaxDeciC": [99] * 1000}}})["batteryHealth"]
    assert invalid["temperatureDeciC"] is None and invalid["thermalLevel"] is None
    assert invalid["actuallyCharging"] is None and invalid["history"]["hourlyMaxDeciC"] is None
    assert clean_settings({"idleStyle": "page"}, strict=True) == {"idleStyle": "page"}
    assert clean_settings({"thermalProtection": True, "sleepOffline": False, "sleepIdle": True}, strict=True) == {
        "thermalProtection": True, "sleepOffline": False, "sleepIdle": True}
    print("Companion: pairing, commands, diagnostics, log redaction, USB isolation, battery telemetry and sensors passed")

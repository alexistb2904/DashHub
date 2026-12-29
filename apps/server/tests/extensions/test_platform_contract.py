import asyncio
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

with tempfile.TemporaryDirectory(prefix="dashhub-contract-") as data:
    os.environ["DASHHUB_DATA"] = data
    from dashhub.extensions.host import Host
    from dashhub.platform.macos import hardware as machardware
    from dashhub.routes.base import guard
    from dashhub.routes.onboarding import mac_permission_action
    from aiohttp import web
    from aiohttp.test_utils import make_mocked_request

    host = Host({"disabled": [], "opted": ["media"]})
    host.discover()
    manifest = {p.id: p for p in host.plugins.values()}
    required = {
        "windows": {"app", "open", "command", "power", "sleep", "lock", "screen_off",
                    "screenshot", "desktop", "close_window", "task_manager", "explorer",
                    "settings", "recycle", "mute", "mic_mute", "volume_step"},
        "keyboard": {"hotkey", "text"},
        "mouse": {"click", "scroll", "move"},
        "brightness": {"set", "up", "down"},
        "clipboard": {"copy", "read", "check", "clear", "copy_image", "copy_files"},
        "media": {"toggle", "next", "prev", "seek"},
    }
    for plugin, names in required.items():
        assert plugin in manifest, f"Missing {plugin} on {sys.platform}"
        actual = set(manifest[plugin].declared("action"))
        assert names <= actual, (plugin, actual)
    assert "volume" in manifest["windows"].declared("control")
    assert manifest["brightness"].builtin and manifest["brightness"].category == manifest["windows"].id
    assert "level" in manifest["brightness"].declared("control")
    for plugin in ("flow", "system", "battery", "notifications", "agents", "discord"):
        assert plugin in manifest, f"Missing {plugin}"
    if sys.platform == "darwin":
        assert "sonar" not in manifest

    gpu = machardware.gpu_cards([
        {"IOClass": "AGXAccelerator", "PerformanceStatistics": {"Device Utilization %": 42, "In use system memory": 2**30}},
        {"IOName": "Intel", "PerformanceStatistics": {"GPU Activity(%)": 0}},
        {"PerformanceStatistics": {"Device Utilization %": -1}},
        {"PerformanceStatistics": {"Device Utilization %": float("nan")}},
        {}, None,
    ])
    assert gpu == [{"name": "AGXAccelerator", "gpu": 42, "gpu_shared_used": 1.0}, {"name": "Intel", "gpu": 0}]
    assert machardware.gpu_cards([]) == []
    assert all("vram" not in c and "vram_total" not in c for c in gpu)
    rows = [{"BluetoothDevice": True, "Product": "Keyboard", "BatteryPercent": 84, "SerialNumber": "secret"},
            {"BluetoothDevice": True, "Product": "Mouse", "BatteryPercent": 0},
            {"BluetoothDevice": True, "Product": "Unknown", "BatteryPercent": 101},
            {"BluetoothDevice": False, "Product": "USB", "BatteryPercent": 70}]
    batteries = machardware.bluetooth_batteries(rows)
    assert [b["level"] for b in batteries] == [84, 0] and "secret" not in str(batteries)

    def controller(name, value, state):
        device = mock.Mock()
        device.vendorName.return_value = name
        device.battery.return_value.batteryLevel.return_value = value
        device.battery.return_value.batteryState.return_value = state
        return device
    controllers = machardware.controller_batteries([controller("Xbox", 0.5, 2), controller("Xbox", 0, 0), controller("Unknown", -1, 0)], {2})
    assert [(d["name"], d["level"], d["charging"]) for d in controllers] == [("Xbox", 50, True), ("Xbox 2", 0, False)]

    async def authorization():
        settings = {"port": 4000, "pc_ip": "192.168.1.10", "hub_ip": "", "others": "none",
                    "casts": [], "clients": [{"ip": "192.168.1.30", "can": "view"},
                                             {"ip": "192.168.1.31", "can": "control"}]}
        app = web.Application()
        app["refused"] = {}
        middleware = guard(settings)
        async def handler(req):
            return web.Response(text=req["role"])
        for role, ip in (("view", "192.168.1.30"), ("control", "192.168.1.31")):
            transport = mock.Mock()
            transport.get_extra_info.side_effect = lambda key, default=None: (ip, 5000) if key == "peername" else default
            for method in ("GET", "POST"):
                req = make_mocked_request(method, "/api/admin/macos/permissions", headers={"Host": "192.168.1.10:4000"}, transport=transport, app=app)
                try:
                    await middleware(req, handler)
                except web.HTTPForbidden:
                    pass
                else:
                    raise AssertionError(f"{role} can access macOS permission administration")
        if sys.platform == "darwin":
            req = make_mocked_request("POST", "/api/admin/macos/permissions", headers={"Host": "localhost:4000"})
            try:
                await mac_permission_action(req)
            except web.HTTPForbidden:
                pass
            else:
                raise AssertionError("Permission prompt without same-origin request")
    asyncio.run(authorization())
    from dashhub.core import heaps

    assert heaps.release() or sys.platform != "win32", "Windows takes back the memory DashHub freed"
print("platform contracts: ok")

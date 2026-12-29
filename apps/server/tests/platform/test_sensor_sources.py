"""Cross-platform sensor contracts with fixtures instead of real hardware."""
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import psutil
from aiohttp import web

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))
sys.path.insert(0, str(SERVER.parents[1] / "plugins"))

from dashhub.builtin import power
from dashhub.extensions.usage import Usage
from dashhub.platform.windows import sensor_exports
from sensors import plugin


def linux():
    with tempfile.TemporaryDirectory() as root:
        path = Path(root)
        chip = path / "hwmon0"
        chip.mkdir()
        (chip / "name").write_text("k10temp")
        (chip / "temp1_input").write_text("55250")
        (chip / "temp1_label").write_text("Tctl")
        (chip / "temp2_input").write_text("nan")
        (chip / "fan1_input").write_text("0")
        (chip / "temp3_input").write_text("195000")
        found = plugin.linux_rows(path, path)
        assert sorted((row["value"], row["unit"]) for row in found.values()) == [(0, "rpm"), (55.2, "°C")]
        row_id = next(k for k, row in found.items() if row["unit"] == "°C")
        assert found[row_id]["name"] == "k10temp · Tctl"
        (chip / "temp1_input").unlink()
        assert row_id not in plugin.linux_rows(path, path)
        zone = path / "thermal_zone0"
        zone.mkdir()
        (zone / "type").write_text("cpu-thermal")
        (zone / "temp").write_text("45500")
        assert any(row["source"] == "Linux thermal" and row["value"] == 45.5
                   for row in plugin.linux_rows(path, path).values())


def windows():
    rows = [("/intelcpu/0/temperature/0", "CPU Package", "Temperature", 49.5),
            ("/gpu-amd/0/temperature/0", "GPU Core", "Temperature", 63.5),
            ("/gpu-amd/0/fan/0", "GPU Fan", "Fan", 0),
            ("/intelcpu/0/power/0", "CPU Package", "Power", 30)]
    monitor = power.HardwareMonitor()
    with patch.object(monitor, "_read_rows", side_effect=[("LibreHardwareMonitor", rows), ("", [])]) as read, \
         patch.object(power.time, "monotonic", side_effect=[0, 1, 4]):
        assert monitor.read() == {"cpu_temp": 50, "cpu_watts": 30}
        source, sensors = monitor.sample()
        assert source == "LibreHardwareMonitor" and len(sensors) == 4 and read.call_count == 1
        assert plugin.wmi_rows(source, sensors)
        assert monitor.sample() == ("", [])
    result = plugin.wmi_rows("OpenHardwareMonitor", rows)
    assert sorted((row["value"], row["unit"]) for row in result.values()) == [(0, "rpm"), (49.5, "°C"), (63.5, "°C")]
    assert all(row["source"] == "OpenHardwareMonitor" for row in result.values())
    if sys.platform == "win32":
        from dashhub.platform.windows import wmi
        power.HardwareMonitor().sample()
        wmi.pythoncom.CoInitialize()
        assert [wmi.get(s, "Caption")[:9] for s in wmi.rows("root\\cimv2:Win32_OperatingSystem")] == ["Microsoft"]
        assert "win32com.client" not in sys.modules, "2.4 MB for nothing"
        found = wmi.rows("root\\cimv2", f"SELECT Name, ProcessId FROM Win32_Process WHERE ProcessId = {os.getpid()}")
        assert [(wmi.get(p, "Name").lower(), wmi.get(p, "ProcessId")) for p in found] == [(Path(psutil.Process().exe()).name.lower(), os.getpid())]


def mac():
    rows = plugin.mac_rows({"Tp01": ("cpu", 49.5), "Tg0f": ("gpu", 39), "F0Ac": ("fan", 1100)})
    assert sorted((row["value"], row["unit"]) for row in rows.values()) == [(39, "°C"), (49.5, "°C"), (1100, "rpm")]
    assert all(row["source"] == "Apple SMC" for row in rows.values())


def merging():
    values = plugin.hwinfo_rows({"temperatures": {"abc": {"sensor": "GPU", "name": "Edge", "value": 44}}})
    assert values["hwinfo_abc"] == {"name": "GPU · Edge", "value": 44, "unit": "°C", "source": "HWiNFO"}
    assert plugin.hwinfo_rows({}) == {}


def aida():
    raw = (b"<temp><id>TCPUPKG</id><label>CPU Package</label><value>51</value></temp>"
           b"<fan><id>FCPU</id><label>CPU Fan</label><value>0</value></fan>"
           b"<volt><id>VCPU</id><label>CPU Voltage</label><value>1.3</value></volt>")
    parsed = sensor_exports.parse_aida(raw + b"\0")
    assert parsed == [("TCPUPKG", "CPU Package", 51, "°C"), ("FCPU", "CPU Fan", 0, "rpm")]
    cpu = b"<temp><id>TCPU</id><label>CPU</label><value>67</value></temp>"
    board = b"<temp><id>TMOBO</id><label>Motherboard</label><value>95</value></temp>"
    with patch.object(sensor_exports, "aida_snapshot", side_effect=[raw + cpu + board + b"\0", cpu + b"\0", board + b"\0"]):
        assert sensor_exports.cpu_temperature() == 51
        assert sensor_exports.cpu_temperature() == 67
        assert sensor_exports.cpu_temperature() is None
    assert len(plugin.aida_rows(raw + b"\0")) == 2
    assert not sensor_exports.parse_aida(raw)
    assert not sensor_exports.parse_aida(b"<!DOCTYPE readings>" + raw + b"\0")
    assert not sensor_exports.parse_aida(b"<temp>partial\0")
    if sys.platform == "win32":
        import mmap
        import os

        mapping = f"Local\\DashHubAidaTest-{os.getpid()}"
        with mmap.mmap(-1, 10240, tagname=mapping) as memory:
            memory.write(raw + b"\0")
            assert sensor_exports.aida_snapshot(mapping) == raw + b"\0"
        assert sensor_exports.aida_snapshot(mapping) is None


async def picker():
    ext = plugin.Sensors(None, SERVER.parents[1] / "plugins" / "sensors")
    ext.t = str
    ext.poll = AsyncMock(return_value={"items": {"disk_1": {"name": "SSD", "source": "Linux hwmon"}}})
    try:
        await ext.choices({"role": "view"})
    except web.HTTPForbidden:
        pass
    else:
        raise AssertionError("Viewer can list local sensor options")
    ext.poll.assert_not_awaited()
    reply = await ext.choices({"role": "admin"})
    assert {"value": "disk_1", "label": "SSD (Linux hwmon)"} in json.loads(reply.text)


async def only_named():
    fan, core = plugin.row_id("linux", "fan1"), plugin.row_id("wmi", "core")
    found = {key: {"name": key, "value": 40, "unit": "°C", "source": "Test"} for key in (fan, core)}
    host = SimpleNamespace(plugins={}, clients=[], running=set(), hub=None, me=None, enabled=lambda p: True, kick=lambda *a: None)
    host.usage = Usage(host)
    ext = plugin.Sensors(host, SERVER.parents[1] / "plugins" / "sensors")

    async def shown(**tile):
        host.deck = {"pages": [{"widgets": [tile]}]}
        host.usage.refresh()
        return set((await ext.poll())["items"])

    with patch.object(ext, "_local", return_value=found) as read, patch.object(plugin, "readable_hwinfo", return_value=None):
        assert await shown(type="sensors.reading", sensor=fan) == {fan}
        assert await shown(type="text", text=f"{{sensors.items.{core}.value}}") == {core}
        for whole in ("{sensors.items}", "const { sensors } = state.value;", f'state.value.sensors.items["{fan}"]'):
            assert await shown(type="html", code=whole) == {fan, core}, whole
        read.reset_mock()
        assert await shown(type="sensors.reading", sensor="cpu") == set() and not read.called
        for place, name, value in ((host, "clients", [SimpleNamespace(editing=True)]), (host, "running", {"mcp"}), (host, "me", "pc:a"),
                                   (host, "hub", SimpleNamespace(sockets={"a": 1})), (host.usage, "everything", True), (host.usage, "timer", 1)):
            with patch.object(place, name, value):
                assert (await ext.poll())["items"] == found, name
        host.plugins["export"] = SimpleNamespace(id="export", on_demand=False, reads=("sensors",), builtin=True, folder=None, wanted=lambda: False)
        assert await shown(type="sensors.reading", sensor="cpu") == {fan, core}, "another extension reads them"


linux()
windows()
mac()
merging()
aida()
asyncio.run(picker())
asyncio.run(only_named())
print("Sensor sources: Linux hwmon, Windows WMI, HWiNFO and AIDA64, Apple SMC")

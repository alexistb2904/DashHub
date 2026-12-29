"""Portable fixtures for the Windows sensor feeds; no driver or monitor is required."""
import asyncio
import ctypes
import mmap
from pathlib import Path
import struct
import sys
from types import SimpleNamespace
from unittest.mock import patch


SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.builtin import system
from dashhub.extensions.usage import Usage
from dashhub.platform.windows import gpu_temperature

sys.path.insert(0, str(SERVER.parents[1] / "plugins"))
from hwinfo import plugin as hwinfo


def snapshot(groups, readings, stamp=1000, version=2, period=2000):
    width, length = (392, 460) if version == 2 else (264, 316)
    a, b = 48, 48 + len(groups) * width
    data = bytearray(b + len(readings) * length)
    struct.pack_into("<IIIq7I", data, 0, 0x53695748, version, 1, stamp,
                     a, width, len(groups), b, length, len(readings), period)
    for i, name in enumerate(groups):
        struct.pack_into("<II128s", data, a + i * width, i + 1, 0, name.encode())
    for i, (group, label, value, kind) in enumerate(readings):
        struct.pack_into("<III128s128s16sd", data, b + i * length, kind, group, i,
                         label.encode(), b"Renamed by user", b"\xb0C", value)
    return data


groups = ["CPU [#0]: AMD Ryzen", "GPU [#0]: AMD Radeon", "Motherboard"]
readings = [(0, "CPU (Tctl/Tdie)", 53.5, 1), (0, "Core 0", 79.0, 1),
            (1, "GPU Temperature", 62.0, 1), (1, "GPU Hot Spot Temperature", 93.0, 1),
            (2, "CPU", 102.0, 1), (0, "Wrong type", 50.0, 2),
            (3, "Wrong group", 60.0, 1), (0, "Invalid", float("nan"), 1)]
for version in (1, 2):
    data = snapshot(groups, readings, version=version)
    state = hwinfo.decode(data, now=1001)
    assert state["cpu_temp"] == 53.5, state
    assert state["gpu_temp"] == 62, state
    assert len(state["temperatures"]) == 5, state  # Only valid temperature records.
    assert not hwinfo.decode(data, now=1060)
    assert not hwinfo.decode(data[:-1], now=1001)
    struct.pack_into("<I", data, 0, int.from_bytes(b"DEAD", "little"))
    assert not hwinfo.decode(data, now=1001)
assert "cpu_temp" not in hwinfo.decode(snapshot(["Motherboard"], [(0, "CPU", 70, 1)]), now=1001)
assert "gpu_temp" not in hwinfo.decode(snapshot(["GPU [#0]: AMD Radeon"], [(0, "GPU Hot Spot Temperature", 82, 1)]), now=1001)

sources = iter([bytes(snapshot(groups, readings)), None, bytes(snapshot(groups, readings))])
with patch.object(hwinfo, "shared_snapshot", side_effect=lambda: next(sources)), patch.object(hwinfo.time, "time", return_value=1001), patch.object(hwinfo.time, "monotonic", side_effect=[0, 1, 3, 6]):
    reader = hwinfo.Reader()
    assert reader.read()["cpu_temp"] == 53.5
    assert reader.read()["cpu_temp"] == 53.5  # System and extension reuse one sample.
    assert reader.read() == {}
    assert reader.read()["gpu_temp"] == 62


async def only_named():
    state = hwinfo.decode(snapshot(groups, readings), now=1001)
    rows = state["temperatures"]
    host = SimpleNamespace(plugins={}, clients=[], running=set(), hub=None, me=None, enabled=lambda p: True, kick=lambda *a: None)
    host.usage = Usage(host)
    ext = hwinfo.HWiNFO(host, None)
    ext.sample = lambda: state
    first = next(iter(rows))
    for text, expected in (("{hwinfo.cpu_temp}", {}), (f"{{hwinfo.temperatures.{first}.value}}", {first: rows[first]}), ("{hwinfo.temperatures}", rows)):
        host.deck = {"pages": [{"widgets": [{"type": "text", "text": text}]}]}
        host.usage.refresh()
        assert await ext.poll() == {**state, "temperatures": expected}, text
    host.deck = {"pages": []}
    host.usage.refresh()
    for place, name, value in ((host, "clients", [SimpleNamespace(editing=True)]), (host, "running", {"mcp"}), (host, "me", "pc:a"),
                               (host, "hub", SimpleNamespace(sockets={"a": 1})), (host.usage, "everything", True), (host.usage, "timer", 1)):
        with patch.object(place, name, value):
            assert await ext.poll() == state and len(rows) == 5, name
    host.plugins["export"] = SimpleNamespace(id="export", on_demand=True, reads=(), builtin=True, folder=None, wanted=lambda: True,
                                             watching=lambda: ["hwinfo", "temperatures"])
    host.usage.refresh()
    assert await ext.poll() == state, "another extension reads them"


asyncio.run(only_named())

if sys.platform == "win32":
    import os
    from ctypes import wintypes

    # Exercise the actual Windows mapping and mutex APIs, without touching HWiNFO.
    key = f"Local\\DashHubHardwareTest-{os.getpid()}"
    k = hwinfo.kernel()
    k.CreateMutexW.argtypes = ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR
    k.CreateMutexW.restype = wintypes.HANDLE
    handle = k.CreateMutexW(None, False, key + "-lock")
    assert handle
    try:
        data = bytes(snapshot(groups, readings))
        with mmap.mmap(-1, len(data), tagname=key) as memory:
            memory[:] = data
            assert hwinfo.shared_snapshot(key, key + "-lock") == data
            assert hwinfo.shared_snapshot(key, key + "-missing") is None
        assert hwinfo.shared_snapshot(key, key + "-lock") is None
    finally:
        k.CloseHandle(handle)

assert ctypes.sizeof(gpu_temperature.AdapterPerf) == 64
assert gpu_temperature.AdapterPerf.temperature.offset == 56


class Graphics:
    def __init__(self, to_return=620, fail=False):
        self.to_return = to_return
        self.fail = fail
        self.closed = []

    def open(self, request):
        assert request._obj.luid.low == 0x1234 and request._obj.luid.high == -1
        request._obj.handle = 9
        return 0

    def query(self, request):
        assert request._obj.handle == 9 and request._obj.kind == 62 and request._obj.size == 64
        ctypes.cast(request._obj.data, ctypes.POINTER(gpu_temperature.AdapterPerf)).contents.temperature = self.to_return
        return 1 if self.fail else 0

    def close(self, request):
        self.closed.append(request._obj.handle)
        return 0


for raw, error, expected in [(620, False, 62), (0, False, None), (65535, False, None), (620, True, None)]:
    api = Graphics(raw, error)
    assert gpu_temperature.read_adapter(api.open, api.query, api.close, (0xFFFFFFFF, 0x1234)) == expected
    assert api.closed == [9]


async def windows_gpus():
    obj = object.__new__(system.System)
    obj.gpu, obj.gpu_ready = SimpleNamespace(read=lambda: {(0, 1): (20, system.GB), (1, 1): (15, 0), (0, 2): (99, 0)}), True
    obj.cards = {(0, 1): ("NVIDIA Test", 8 * system.GB), (1, 1): ("AMD Test", 0), (0, 2): ("Microsoft Basic Render Driver", 0)}
    obj.sizes = []
    obj.reader, obj.gpu_measured = None, set()
    obj.nvml = SimpleNamespace(handles=[(1, "NVIDIA Test")], sensors=lambda h, watts: {"gpu_temp": 64})
    obj.gpu_temperature_at, obj.gpu_temperatures = -100, {}
    with patch.object(gpu_temperature, "read", return_value={(1, 1): 52.3}) as native:
        cold = await obj._windows_gpus(False, False, False)
        assert not any("gpu_temp" in card for card in cold)
        assert not native.called
        hot = await obj._windows_gpus(True, True, False)
        assert [card["gpu_temp"] for card in hot] == [64, 52.3], hot
        assert hot[0] == {"name": "NVIDIA Test", "gpu": 20, "vram_used": 1.0, "vram": 12, "vram_total": 8.0, "gpu_temp": 64}
        assert hot[1] == {"name": "AMD Test", "gpu": 15, "vram_used": 0.0, "gpu_temp": 52.3}
        assert await obj._windows_gpus(True, True, False) == hot
        native.assert_called_once_with([(1, 1)])
    loaded = obj.nvml
    for windows, expected in ({(0, 1): 61.4, (1, 1): 52.3}, [61, 52.3]), ({(0, 1): 61}, [61, None]):
        obj.nvml, obj.gpu_temperature_at = None, -100
        with patch.object(gpu_temperature, "read", return_value=windows), patch.object(system, "Nvml", side_effect=AssertionError("loaded for nothing")):
            assert [card.get("gpu_temp") for card in await obj._windows_gpus(True, False, False)] == expected
    obj.gpu_temperature_at = -100
    with patch.object(gpu_temperature, "read", return_value={}), patch.object(system, "Nvml", side_effect=AssertionError("loaded for nothing")):
        assert "gpu_temp" not in (await obj._windows_gpus(True, False, False))[0], "one missed read of a card that has answered"
    obj.gpu_temperature_at = -100
    with patch.object(gpu_temperature, "read", return_value={}), patch.object(system, "Nvml", return_value=loaded):
        assert (await obj._windows_gpus(True, False, False))[0]["gpu_temp"] == 64, "a card that stopped answering is asked another way"
    obj.nvml, obj.gpu = None, SimpleNamespace(read=dict)
    with patch.object(system, "Nvml", return_value=loaded):
        assert await obj._windows_gpus(True, False, False) == [{"name": "NVIDIA Test", "gpu_temp": 64}], "no card listed by Windows"
    obj.gpu, obj.nvml = SimpleNamespace(read=lambda: {(0, 1): (20, system.GB)}), None
    obj.gpu_temperature_at, obj.gpu_measured = -100, set()
    with patch.object(gpu_temperature, "read", return_value={}), patch.object(system, "Nvml", return_value=loaded):
        assert (await obj._windows_gpus(True, False, False))[0]["gpu_temp"] == 64
    obj.gpu = None
    assert (await obj._windows_gpus(True, True, False))[0]["gpu_temp"] == 64


asyncio.run(windows_gpus())


async def monitor_priority():
    from dashhub.platform.windows import sensor_exports

    sensor = SimpleNamespace(folder=None, sample=lambda: {"cpu_temp": 48.5})
    obj = object.__new__(system.System)
    obj.host = SimpleNamespace(plugins={"hwinfo": sensor}, enabled=lambda p: True)
    obj.monitor = SimpleNamespace(read=lambda: {"cpu_temp": 56, "cpu_watts": 29})
    with patch.object(system, "readable_hwinfo", return_value=sensor):
        assert await obj._windows_hardware() == {"cpu_temp": 48.5, "cpu_watts": 29}
    with patch.object(system, "readable_hwinfo", return_value=None):
        assert await obj._windows_hardware() == {"cpu_temp": 56, "cpu_watts": 29}
        obj.monitor.read = lambda: {"cpu_watts": 29}
        with patch.object(sensor_exports, "cpu_temperature", return_value=51.5):
            assert await obj._windows_hardware() == {"cpu_temp": 51.5, "cpu_watts": 29}
        with patch.object(sensor_exports, "cpu_temperature", return_value=None):
            assert await obj._windows_hardware() == {"cpu_watts": 29}


asyncio.run(monitor_priority())
print("Hardware temperature fixtures passed")

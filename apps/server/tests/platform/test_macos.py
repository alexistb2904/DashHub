"""macOS contract tests. Never inject real input, change the volume/default device or modify the general clipboard.

The first part fakes the native layers (CoreAudio, SMC, nowplaying-cli) and runs on every OS.
The second part needs macOS and PyObjC.
"""
import asyncio
import base64
import importlib
import importlib.util
import json
import math
import os
import plistlib
import queue
import stat
import struct
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.platform.macos import coreaudio as ca, hardware as machardware, smc

ROOT = SERVER.parents[1]
sys.path.insert(0, str(ROOT / "plugins"))


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def raises(error, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except error:
        return
    raise AssertionError(f"{fn.__name__} did not raise {error.__name__}")


class FakeHAL:
    def __init__(self, props, writable=()):
        self.props, self.writable, self.writes = dict(props), set(writable), []

    def has(self, obj, selector, scope=ca.GLOBAL, element=ca.MAIN):
        return (obj, selector, scope, element) in self.props

    def settable(self, obj, selector, scope=ca.GLOBAL, element=ca.MAIN):
        return (obj, selector, scope, element) in self.writable

    def _get(self, obj, selector, scope, element, kind):
        value = self.props.get((obj, selector, scope, element))
        return value if isinstance(value, kind) and not isinstance(value, bool) else None

    def u32(self, obj, selector, scope=ca.GLOBAL, element=ca.MAIN):
        return self._get(obj, selector, scope, element, int)

    def f32(self, obj, selector, scope=ca.GLOBAL, element=ca.MAIN):
        return self._get(obj, selector, scope, element, float)

    def size(self, obj, selector, scope=ca.GLOBAL, element=ca.MAIN):
        return self._get(obj, selector, scope, element, int)

    def u32_list(self, obj, selector, scope=ca.GLOBAL, element=ca.MAIN):
        return self._get(obj, selector, scope, element, list) or []

    def string(self, obj, selector, scope=ca.GLOBAL, element=ca.MAIN):
        return self._get(obj, selector, scope, element, str)

    def _set(self, obj, selector, scope, element, value):
        key = (obj, selector, scope, element)
        if key not in self.writable:
            return False
        self.props[key] = value
        self.writes.append((key, value))
        return True

    def set_u32(self, obj, selector, scope, element, value):
        return self._set(obj, selector, scope, element, int(value))

    def set_f32(self, obj, selector, scope, element, value):
        return self._set(obj, selector, scope, element, float(value))


O, I, M = ca.OUTPUT, ca.INPUT, ca.MAIN


def device(props, dev, uid, name, outputs=0, inputs=0, hidden=0):
    props.update({(dev, ca.UID, ca.GLOBAL, M): uid, (dev, ca.NAME, ca.GLOBAL, M): name,
                  (dev, ca.STREAMS, O, M): outputs * 4, (dev, ca.STREAMS, I, M): inputs * 4,
                  (dev, ca.HIDDEN, ca.GLOBAL, M): hidden, (dev, ca.ALIVE, ca.GLOBAL, M): 1})


def test_coreaudio():
    assert ca.fourcc("vmvc") == 0x766D7663 and ca.fourcc("dIn ") == 0x64496E20 and ca.MAIN == 0
    assert ctypes_size() == 12
    if sys.platform != "darwin":
        assert ca.hal() is None and ca.default_device() is None and ca.devices() == []
        assert not ca.set_volume(1, 0.5) and not ca.set_mute(1, True) and ca.set_default("x") is None
    hal = FakeHAL({
        (ca.SYSTEM, ca.DEFAULT_OUTPUT, ca.GLOBAL, M): 50,
        (50, ca.VIRTUAL_MAIN, O, M): 0.3, (50, ca.MUTE, O, M): 1,
        (51, ca.VOLUME, O, 1): 0.2, (51, ca.VOLUME, O, 2): 0.6,
        (52, ca.VIRTUAL_MAIN, O, M): float("nan"),
        (53, ca.VOLUME, I, M): 0.7,
    }, writable={(50, ca.VIRTUAL_MAIN, O, M), (50, ca.MUTE, O, M), (51, ca.VOLUME, O, 1), (51, ca.VOLUME, O, 2)})
    assert ca.default_device(h=hal) == 50 and ca.default_device(True, h=hal) is None
    assert ca.volume(50, h=hal) == 0.3 and ca.volume(51, h=hal) == 0.4
    assert ca.volume(52, h=hal) is None and ca.volume(53, h=hal) is None and ca.volume(53, True, h=hal) == 0.7
    assert ca.mute(50, h=hal) is True and ca.mute(51, h=hal) is False
    assert ca.can_mute(50, h=hal) and not ca.can_mute(51, h=hal) and ca.can_set_volume(51, h=hal)
    assert ca.set_volume(50, 1.7, h=hal) and hal.props[(50, ca.VIRTUAL_MAIN, O, M)] == 1.0
    assert ca.set_volume(51, 0.8, h=hal)
    left, right = hal.props[(51, ca.VOLUME, O, 1)], hal.props[(51, ca.VOLUME, O, 2)]
    assert math.isclose(left, 0.6) and right == 1.0
    assert not ca.set_volume(53, 0.5, True, h=hal) and not ca.set_volume(52, 0.5, h=hal)
    assert ca.set_mute(50, False, h=hal) and ca.mute(50, h=hal) is False and not ca.set_mute(51, True, h=hal)
    assert ca.scale_channels([], 0.5) == [] and ca.scale_channels([0.0, 0.0], 0.5) == [0.5, 0.5]
    assert ca.scale_channels([0.5, 0.5], 0.2) == [0.2, 0.2]

    props = {(ca.SYSTEM, ca.DEVICES, ca.GLOBAL, M): [10, 11, 12, 13, 14],
             (ca.SYSTEM, ca.DEFAULT_OUTPUT, ca.GLOBAL, M): 13, (ca.SYSTEM, ca.DEFAULT_INPUT, ca.GLOBAL, M): 13}
    device(props, 10, "BuiltInSpeakerDevice", "MacBook Speakers", outputs=1)
    device(props, 11, "BuiltInMicrophoneDevice", "MacBook Microphone", inputs=1)
    device(props, 12, "CADefaultDeviceAggregate", "Hidden", outputs=1, hidden=1)
    device(props, 13, "AppleUSBAudioEngine:Headset:1", "Headset", outputs=1, inputs=1)
    props[(14, ca.NAME, ca.GLOBAL, M)] = "No UID"
    writable = {(ca.SYSTEM, ca.DEFAULT_OUTPUT, ca.GLOBAL, M), (ca.SYSTEM, ca.DEFAULT_INPUT, ca.GLOBAL, M)}
    hal = FakeHAL(props, writable)
    found = ca.devices(h=hal)
    assert [(d["uid"], d["output"], d["input"]) for d in found] == [
        ("BuiltInSpeakerDevice", True, False), ("BuiltInMicrophoneDevice", False, True),
        ("AppleUSBAudioEngine:Headset:1", True, True)]
    assert ca.default_values(h=hal) == {"AppleUSBAudioEngine:Headset:1", "in:AppleUSBAudioEngine:Headset:1"}
    assert ca.set_default("in:BuiltInMicrophoneDevice", h=hal) == "input"
    assert hal.props[(ca.SYSTEM, ca.DEFAULT_INPUT, ca.GLOBAL, M)] == 11
    assert ca.set_default("BuiltInSpeakerDevice", h=hal) == "output"
    assert hal.props[(ca.SYSTEM, ca.DEFAULT_OUTPUT, ca.GLOBAL, M)] == 10
    writes = len(hal.writes)
    assert ca.set_default("BuiltInMicrophoneDevice", h=hal) is None
    assert ca.set_default("CADefaultDeviceAggregate", h=hal) is None and ca.set_default("", h=hal) is None
    assert len(hal.writes) == writes
    assert ca.default_values(h=hal) == {"BuiltInSpeakerDevice", "in:BuiltInMicrophoneDevice"}

    G = ca.GLOBAL
    hal = FakeHAL({(ca.SYSTEM, ca.PROCESSES, G, M): [70, 71, 72, 73], (70, ca.PROCESS_PID, G, M): 501, (70, ca.RECORDING, G, M): 1,
                   (71, ca.PROCESS_PID, G, M): 502, (71, ca.RECORDING, G, M): 0, (71, ca.PLAYING, G, M): 1,
                   (72, ca.PROCESS_PID, G, M): 503, (73, ca.RECORDING, G, M): 1})
    assert ca.process_pids(ca.RECORDING, h=hal) == [501] and ca.process_pids(ca.PLAYING, h=hal) == [502]
    assert ca.process_pids(h=FakeHAL({})) is None
    assert ca.process_pids(h=FakeHAL({(ca.SYSTEM, ca.PROCESSES, G, M): []})) == []


def test_activity():
    from ctypes import c_uint32, memmove, sizeof
    from dashhub.platform.macos import activity

    class FakeCMIO:
        def __init__(self, devices, running):
            self.devices, self.running = devices, running

        def CMIOObjectGetPropertyDataSize(self, obj, address, qsize, qdata, size):
            size._obj.value = 4 * len(self.devices)
            return 0

        def CMIOObjectGetPropertyData(self, obj, address, qsize, qdata, size, used, data):
            selector = address._obj.selector
            values = self.devices if selector == activity.DEVICES else [int(obj in self.running)]
            raw = (c_uint32 * len(values))(*values)
            memmove(data, raw, min(size, sizeof(raw)))
            used._obj.value = min(size, sizeof(raw))
            return 0

    assert activity.camera_on(FakeCMIO([7, 8], {8})) is True
    assert activity.camera_on(FakeCMIO([7, 8], set())) is False
    assert activity.camera_on(FakeCMIO([], set())) is False
    assert activity.responsible(-5) == -5 or sys.platform == "darwin"


def ctypes_size():
    import ctypes
    return ctypes.sizeof(ca.Address)


def test_slow_volume_reading():
    now = [1000.0]
    script = mock.Mock(return_value=(0.42, False, 0.2))
    slow = ca.SlowReading(script, clock=lambda: now[0])
    native = FakeHAL({(ca.SYSTEM, ca.DEFAULT_OUTPUT, ca.GLOBAL, M): 5, (ca.SYSTEM, ca.DEFAULT_INPUT, ca.GLOBAL, M): 6,
                      (5, ca.VIRTUAL_MAIN, O, M): 0.5, (5, ca.MUTE, O, M): 0, (6, ca.VIRTUAL_MAIN, I, M): 0.25})
    for _ in range(5):
        assert ca.read_state(slow, h=native) == (0.5, False, 0.25)
    script.assert_not_called()

    hdmi = FakeHAL({(ca.SYSTEM, ca.DEFAULT_OUTPUT, ca.GLOBAL, M): 7, (ca.SYSTEM, ca.DEFAULT_INPUT, ca.GLOBAL, M): 6,
                    (6, ca.VIRTUAL_MAIN, I, M): 0.25})
    assert ca.read_state(slow, h=hdmi) == (0.42, False, 0.25)
    now[0] += 9
    assert ca.read_state(slow, h=hdmi) == (0.42, False, 0.25)
    assert script.call_count == 1
    now[0] += 1
    ca.read_state(slow, h=hdmi)
    assert script.call_count == 2
    ca.read_state(slow, force=True, h=hdmi)
    assert script.call_count == 3

    script.reset_mock(return_value=True)
    script.return_value = (None, None, 0.2)
    slow = ca.SlowReading(script, clock=lambda: now[0])
    waits = []
    for _ in range(8):
        before = script.call_count
        while script.call_count == before:
            assert ca.read_state(slow, h=hdmi) == (None, None, 0.25)
            now[0] += 1
        waits.append(slow.max_age())
    assert waits == [10, 20, 40, 80, 160, 300, 300, 300], waits
    script.side_effect = RuntimeError("osascript failed")
    slow.invalidate()
    assert ca.read_state(slow, h=hdmi) == (None, None, 0.25)
    script.side_effect, script.return_value = None, (0.1, True, None)
    hdmi.props[(ca.SYSTEM, ca.DEFAULT_OUTPUT, ca.GLOBAL, M)] = 8
    assert ca.read_state(slow, h=hdmi) == (0.1, True, 0.25) and slow.failures == 0

    script.reset_mock()
    speakers = FakeHAL({(ca.SYSTEM, ca.DEFAULT_OUTPUT, ca.GLOBAL, M): 5, (5, ca.VOLUME, O, M): 0.5})
    assert ca.read_state(ca.SlowReading(script), h=speakers) == (0.5, False, None)
    script.assert_not_called()


class FakeSMC:
    def __init__(self, keys):
        self.keys = keys
        self.order = [k for k in keys if k != "#KEY"]

    def __call__(self, data):
        key, = struct.unpack_from("<I", data, 0)
        size, = struct.unpack_from("<I", data, 28)
        command, index = data[42], struct.unpack_from("<I", data, 44)[0]
        out = bytearray(smc.STRUCT_SIZE)
        name = smc.key_name(key)
        if command == smc.READ_INDEX:
            if index >= len(self.order):
                return None
            struct.pack_into("<I", out, 0, smc.fourcc(self.order[index]))
        elif name not in self.keys:
            out[40] = 0x84
        elif command == smc.READ_KEY_INFO:
            kind, payload = self.keys[name]
            struct.pack_into("<II", out, 28, len(payload), smc.fourcc(kind))
        elif command == smc.READ_KEY:
            payload = self.keys[name][1]
            assert size == len(payload)
            out[48:48 + size] = payload
        return bytes(out)


def flt(value):
    return ("flt ", struct.pack("<f", value))


def sp78(value):
    return ("sp78", struct.pack(">h", round(value * 256)))


def test_smc():
    assert smc.is_cpu_key("Tp01") and smc.is_cpu_key("Te05") and smc.is_cpu_key("Ts0S")
    assert not smc.is_cpu_key("Ts0P") and not smc.is_cpu_key("Tg0f") and smc.is_gpu_key("Tg0f")
    assert smc.average([None, 5.0, float("nan"), 151.0]) is None and smc.average([40.0, 50.0]) == 45.0
    keys = {"#KEY": ("ui32", struct.pack(">I", 7)), "Tp01": flt(50.0), "Te05": flt(60.0), "TsAP": flt(99.0),
            "Tg0f": flt(40.0), "Tg1f": flt(0.0), "Tp02": sp78(70.0), "TaLP": flt(30.0)}
    sensor = smc.SMC(FakeSMC(keys))
    assert sensor.find_keys(apple_silicon=True)
    assert sorted(map(smc.key_name, sensor.cpu)) == ["Te05", "Tp01"]
    assert sorted(map(smc.key_name, sensor.gpu)) == ["Tg0f", "Tg1f"]
    assert sensor.read() == (55.0, 40.0, None) and sensor.fans == []
    intel = smc.SMC(FakeSMC({"TC0P": sp78(45.5), "TG0P": sp78(50.0), "TC0D": sp78(0)}))
    assert intel.find_keys(apple_silicon=False) and intel.read() == (45.5, 50.0, None)
    fans = {**keys, "#KEY": ("ui32", struct.pack(">I", 10)), "FNum": ("ui8 ", b"\x02"), "F0Ac": flt(1203.6), "F1Ac": flt(0.0), "F2Ac": flt(9000.0)}
    cooled = smc.SMC(FakeSMC(fans))
    assert cooled.find_keys(apple_silicon=True) and list(map(smc.key_name, cooled.fans)) == ["F0Ac", "F1Ac"]
    assert cooled.read() == (55.0, 40.0, 1204)
    old = smc.SMC(FakeSMC({"FNum": ("ui8 ", b"\x01"), "F0Ac": ("fpe2", struct.pack(">H", 1800 * 4))}))
    assert old.find_keys(apple_silicon=False) and old.read() == (None, None, 1800)
    assert smc.fan_speed([None, float("nan"), -1, 25000]) is None and smc.fan_speed([0.0]) == 0
    assert not smc.SMC(FakeSMC({"#KEY": ("ui32", struct.pack(">I", 0))})).find_keys()
    assert not smc.SMC(lambda data: None).find_keys()

    now = [0.0]
    opener = mock.Mock(side_effect=OSError("no AppleSMC"))
    temps = smc.Temperatures(opener, clock=lambda: now[0])
    assert temps.read() == {} and temps.read() == {} and opener.call_count == 1
    now[0] += 60
    opener.side_effect, opener.return_value = None, sensor
    assert temps.read() == {"cpu_temp": 55.0, "gpu_temp": 40.0}
    assert temps.sample()[1]["Te05"][0] == "cpu" and temps.sample()[1]["Tg0f"][0] == "gpu"
    assert smc.Temperatures(lambda: cooled).read() == {"cpu_temp": 55.0, "gpu_temp": 40.0, "fan_rpm": 1204}
    gone = SimpleNamespace(read=mock.Mock(side_effect=OSError("closed")), dispose=mock.Mock())
    temps = smc.Temperatures(lambda: gone, clock=lambda: now[0])
    assert temps.read() == {} and gone.dispose.called and temps.smc is None
    if sys.platform != "darwin":
        assert smc.Temperatures().read() == {}

    card = {"name": "Apple M3", "gpu": 12}
    assert machardware.with_temperature([card], {"gpu_temp": 41.6}) == [{**card, "gpu_temp": 42}]
    assert machardware.with_temperature([card, card], {"gpu_temp": 41.6}) == [card, card]
    assert machardware.with_temperature([card], {}) == [card]
    assert machardware.with_temperature([card], {"gpu_temp": float("nan")}) == [card]
    gpus = machardware.MacGpus(temperatures=SimpleNamespace(read=lambda: {"gpu_temp": 50.0}))
    with mock.patch.object(machardware, "registry", return_value=[{"IOClass": "AGX", "PerformanceStatistics": {"Device Utilization %": 3}}]):
        assert gpus.read() == [{"name": "AGX", "gpu": 3, "gpu_temp": 50}]


nowplaying = load("dashhub_test_nowplaying", ROOT / "plugins/media/nowplaying.py")


def test_nowplaying():
    legacy = json.dumps({"kMRMediaRemoteNowPlayingInfoTitle": "Song", "kMRMediaRemoteNowPlayingInfoArtist": "Artist",
                         "kMRMediaRemoteNowPlayingInfoAlbum": "Album", "kMRMediaRemoteNowPlayingInfoDuration": 200,
                         "kMRMediaRemoteNowPlayingInfoElapsedTime": 10, "kMRMediaRemoteNowPlayingInfoPlaybackRate": 1,
                         "kMRMediaRemoteNowPlayingInfoTimestamp": "2026-12-11T10:00:00Z",
                         "kMRMediaRemoteNowPlayingInfoClientBundleIdentifier": "com.apple.Safari"})
    info = nowplaying.parse_raw(legacy)
    assert info["title"] == "Song" and info["bundle"] == "com.apple.Safari" and info["duration"] == 200
    adapter = nowplaying.parse_raw(json.dumps({"title": "Clip", "playbackRate": 1, "playing": False,
                                               "bundleIdentifier": "com.google.Chrome"}))
    assert adapter["playing"] is False and adapter["bundle"] == "com.google.Chrome"
    assert nowplaying.parse_raw("null") is None and nowplaying.parse_raw("") is None
    raises(ValueError, nowplaying.parse_raw, "{\n    kMRMediaRemoteNowPlayingInfoTitle = Song;\n}")
    lines = nowplaying.parse_lines("Song\nArtist\nnull\n200\n10\n1\nnull\n")
    assert lines["title"] == "Song" and lines["album"] == "null"
    assert nowplaying.parse_lines("Two\nlines title\nArtist\nnull\n200\n10\n1\nnull\n") is None

    now = 1_765_447_200.0  # 2025-12-11T10:00:00Z
    assert nowplaying.published_at("2025-12-11T10:00:00Z", now) == now
    assert nowplaying.published_at("2025-12-11 09:59:50 +0000", now) == now - 10
    assert nowplaying.published_at(now - 5, now) == now - 5
    assert nowplaying.published_at(now + 60, now) is None and nowplaying.published_at("soon", now) is None
    assert nowplaying.published_at(now - 30 * 86400, now) is None and nowplaying.published_at(None, now) is None

    wall, mono = [now], [50.0]
    clock = nowplaying.Clock(wall=lambda: wall[0], mono=lambda: mono[0])
    state = clock.state({"title": "Song", "artist": "A", "duration": 200, "elapsedTime": 10, "playbackRate": 1,
                         "timestamp": now - 5, "bundle": "com.apple.Safari"})
    assert state["pos"] == 15 and state["playing"] and state["app"] == "Safari" and state["timed"]
    stale = {"title": "Song", "artist": "A", "duration": 200, "elapsedTime": 30, "playbackRate": 1, "bundle": "x.y.Player"}
    assert clock.state(stale)["pos"] == 30
    mono[0] += 3
    assert clock.state(stale)["pos"] == 33 and clock.state(stale)["app"] == "Player"
    mono[0] += 500
    assert clock.state(stale)["pos"] == 200
    assert clock.state({**stale, "elapsedTime": 40})["pos"] == 40
    paused = clock.state({**stale, "elapsedTime": 40, "playbackRate": 0})
    assert not paused["playing"] and paused["pos"] == 40
    assert not clock.state({**stale, "playing": False})["playing"]
    assert clock.state({"title": "null"}) is None and clock.state(None) is None
    assert clock.state({"title": "T", "duration": "nan", "elapsedTime": "x"})["dur"] == 0

    png = b"\x89PNG\r\n\x1a\n" + b"0" * 32
    assert nowplaying.artwork(base64.b64encode(png).decode()) == (png, "image/png")
    assert nowplaying.artwork(base64.b64encode(b"not an image").decode()) is None
    assert nowplaying.artwork("null") is None and nowplaying.artwork("%%%") is None

    calls = []
    answers = {"get-raw": "{\n    kMRMediaRemoteNowPlayingInfoTitle = Song;\n}",
               "get": "Song\nArtist\nAlbum\n100\n5\n1\nnull\n"}

    def runner(exe, *args):
        calls.append(args)
        if args[:2] == ("get", "artworkData"):
            return base64.b64encode(png).decode()
        return answers.get(args[0], "")
    cli = nowplaying.NowPlayingCli("/opt/homebrew/bin/nowplaying-cli", runner)
    assert cli.read()["title"] == "Song" and cli.mode == "lines"
    assert cli.read()["artist"] == "Artist"
    assert [c[0] for c in calls] == ["get-raw", "get", "get"] and calls[1][1:] == nowplaying.LINE_KEYS
    assert cli.artwork() == (png, "image/png")
    calls.clear()
    cli.command("seek", 12.5)
    cli.command("toggle")
    cli.command("prev")
    cli.command("stop")
    assert calls == [("seek", "12.500"), ("togglePlayPause",), ("previous",), ("pause",)]
    raises(ValueError, cli.command, "seek", float("nan"))

    calls.clear()
    answers["get-raw"] = json.dumps({"title": "Raw", "playbackRate": 1, "artworkData": base64.b64encode(png).decode()})
    cli = nowplaying.NowPlayingCli("/usr/local/bin/nowplaying-cli", runner)
    assert cli.read()["title"] == "Raw" and cli.mode == "raw" and cli.artwork() == (png, "image/png")
    assert calls == [("get-raw",)]

    with tempfile.TemporaryDirectory() as temp:
        exe = Path(temp) / ("nowplaying-cli.exe" if sys.platform == "win32" else "nowplaying-cli")
        exe.write_text("#!/bin/sh\n")
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
        assert os.path.normcase(nowplaying.find(temp)) == os.path.normcase(str(exe))
        (Path(temp) / "other").mkdir()
        with mock.patch.object(nowplaying, "EXTRA_PATHS", ()):
            assert nowplaying.find(str(Path(temp) / "other")) is None


def test_bluetooth_profiler():
    data = {"SPBluetoothDataType": [{"device_connected": [
        {"Alex's AirPods Pro": {"device_address": "AA:BB", "device_minorType": "Headphones",
                                "device_batteryLevelLeft": "80 %", "device_batteryLevelRight": "75%",
                                "device_batteryLevelCase": "10%"}},
        {"MX Master 3": {"device_batteryLevelMain": "55%", "device_minorType": "Mouse"}},
        {"Speaker": {"device_minorType": "Speaker"}},
        {"Broken": {"device_batteryLevelMain": "120%"}}, "junk"],
        "device_not_connected": [{"Old Buds": {"device_batteryLevelMain": "5%"}}]}]}
    found = machardware.profiler_batteries(data)
    assert found == [{"name": "Alex's AirPods Pro", "level": 75, "charging": False, "source": "Bluetooth", "kind": "headphones"},
                     {"name": "MX Master 3", "level": 55, "charging": False, "source": "Bluetooth"}], found
    assert "AA:BB" not in str(found)
    assert machardware.profiler_batteries({}) == [] and machardware.profiler_batteries(None) == []
    now = [0.0]
    run = mock.Mock(return_value=found)
    profiler = machardware.Profiler(run, clock=lambda: now[0])
    assert profiler.read(wait=True) == found and run.call_count == 1
    now[0] += 59
    assert profiler.read(wait=True) == found and run.call_count == 1
    now[0] += 1
    run.side_effect = OSError("system_profiler failed")
    assert profiler.read(wait=True) == found and run.call_count == 2
    with mock.patch.object(machardware, "registry", return_value=[{"BluetoothDevice": True, "Product": "MX Master 3", "BatteryPercent": 60}]), \
            mock.patch.object(machardware, "_profiler", SimpleNamespace(read=lambda: found)):
        assert [(d["name"], d["level"]) for d in machardware.bluetooth()] == [("MX Master 3", 60), ("Alex's AirPods Pro", 75)]


mediaremote = importlib.import_module("media.mediaremote")


class FakeHelperProcess:
    def __init__(self, media=None, available=True, silent=False):
        self.lines, self.media, self.available, self.silent = queue.Queue(), media, available, silent
        self.requests, self.code = [], None
        self.stdin = SimpleNamespace(write=self._write, flush=lambda: None, close=self._close)
        self.stdout = iter(self.lines.get, None)

    def _write(self, data):
        request = json.loads(data)
        self.requests.append(request)
        if self.silent:
            return
        self.lines.put(json.dumps({"sequence": request["sequence"], "available": self.available, "ok": True,
                                   "media": self.media if self.available else None}).encode() + b"\n")
        if not self.available:
            self._close()

    def notify(self, media):
        self.media = media
        self.lines.put(json.dumps({"sequence": 0, "available": True, "ok": True, "media": media}).encode() + b"\n")

    def _close(self):
        self.code = 0
        self.lines.put(None)

    def poll(self):
        return self.code

    def kill(self):
        self._close()

    def wait(self, timeout=None):
        return 0


def test_mediaremote():
    assert "DynaLoader::dl_load_file" in mediaremote.LOADER and mediaremote.SYMBOL == "dashhub_media_run"
    assert mediaremote.SOURCE.is_file() and "dashhub_media_run" in mediaremote.SOURCE.read_text()
    if sys.platform != "darwin":
        assert not mediaremote.Helper().usable()
    now = [100.0]
    song = {"title": "Song", "artist": "A", "duration": 100, "elapsedTime": 5, "playbackRate": 1,
            "playing": True, "timestamp": 1_765_447_195.0, "bundleIdentifier": "com.apple.Safari"}
    process = FakeHelperProcess(song)
    helper = mediaremote.Helper(spawn=lambda: process, clock=lambda: now[0])
    helper.usable = lambda: True
    source = mediaremote.MediaRemoteSource(helper, nowplaying)
    source.clock.wall = lambda: 1_765_447_200.0
    state = source.read()
    assert state["title"] == "Song" and state["app"] == "Safari" and state["pos"] == 10 and state["source"] == "mediaremote"
    assert len(process.requests) == 1
    assert source.read()["title"] == "Song" and len(process.requests) == 1
    process.notify({**song, "title": "Next"})
    for _ in range(100):
        if helper.cache and helper.cache.get("title") == "Next":
            break
        time.sleep(0.01)
    assert source.read()["title"] == "Next" and len(process.requests) == 1
    now[0] += helper.TTL
    source.read()
    assert len(process.requests) == 2
    source.command("seek", 12.5)
    source.command("toggle")
    assert [(r["command"], r.get("value")) for r in process.requests[2:]] == [("seek", 12500), ("playpause", None)]
    raises(ValueError, source.command, "seek", float("inf"))
    helper.close()

    refused = FakeHelperProcess(available=False)
    starts = []
    helper = mediaremote.Helper(spawn=lambda: starts.append(1) or refused, clock=lambda: now[0])
    helper.usable = lambda: not helper.refused
    raises(RuntimeError, helper.media)
    assert helper.refused and not helper.usable()
    silent = FakeHelperProcess(silent=True)
    helper = mediaremote.Helper(spawn=lambda: silent, clock=lambda: now[0])
    helper.usable = lambda: True
    helper.TIMEOUT = 0.05
    raises(RuntimeError, helper.media)
    assert helper.proc is None and helper.retry_at > now[0] and helper.request("get") is None


test_coreaudio()
test_activity()
test_slow_volume_reading()
test_smc()
test_nowplaying()
test_bluetooth_profiler()
test_mediaremote()

if sys.platform != "darwin":
    print("macOS portable tests: ok; native tests skipped on this platform")
    raise SystemExit(0)

import objc
from AppKit import NSPasteboard
from PIL import Image
from dashhub.platform.macos import input as minput, layout as maclayout, permissions as macpermissions
from dashhub.builtin import BUILTIN
from dashhub.platform.macos import builtin as macos


def test_input():
    native = maclayout.mapping()
    assert native and all(key in native for key in ("a", "c", "z"))
    assert minput.KEYS["a"] == 0 and minput.KEYS["y"] == 16 and minput.KEYS["t"] == 17
    with mock.patch.object(minput, "AXIsProcessTrusted", return_value=False), mock.patch.object(minput, "_post") as post:
        raises(PermissionError, minput.hotkey, "cmd+c")
        raises(PermissionError, minput.media_key, "mediaplay")
        post.assert_not_called()
    with mock.patch.object(minput, "require_access"), mock.patch.object(maclayout, "mapping", return_value={"c": (8, ())}), mock.patch.object(minput, "_post") as post:
        minput.hotkey("cmd+c")
        assert post.call_count == 4
        post.reset_mock()
        minput.type_text("é😀")
        assert post.call_count == 4
        post.reset_mock()
        minput.hotkey("medianext")
        assert post.call_count == 2 and all(call.args[0] is not None for call in post.call_args_list)
    event = minput._media_event(minput.MEDIA_KEYS["mediaplay"], True)
    assert event.type() == minput.SYSTEM_DEFINED and event.subtype() == minput.AUX_CONTROL_BUTTONS
    assert event.data1() == (16 << 16) | (0xA << 8)
    with mock.patch.object(minput, "require_access"), mock.patch.object(maclayout, "mapping", return_value={"a": (12, ()), "1": (18, ("shift",))}), mock.patch.object(minput, "_key") as key:
        minput.hotkey("cmd+a")
        assert key.call_args_list[1].args[0] == 12
        key.reset_mock()
        minput.hotkey("cmd+1")
        assert key.call_args_list[1].args[0] == minput.MODS["shift"][0]
        assert key.call_args_list[2].args[0] == 18


def test_permissions():
    status = macpermissions.status()
    assert status["macos"] and isinstance(status["accessibility"], bool)
    assert status["network"] is None and status["automation"] is None
    with mock.patch.object(macpermissions.subprocess, "run") as run:
        raises(ValueError, macpermissions.open_pane, "unknown")
        run.assert_not_called()
        macpermissions.open_pane("accessibility")
        assert run.call_args.args[0][0] == "/usr/bin/open"


def test_apps():
    assert {"windows", "keyboard", "mouse"} <= {cls.id for cls in BUILTIN}
    mac = next(cls for cls in BUILTIN if cls.id == "windows")
    assert getattr(mac.audio_device, "_dh", {}).get("id") == "audio_device"
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "Example.app"
        (path / "Contents").mkdir(parents=True)
        (path / "Contents" / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": "com.example.Test", "CFBundleName": "Example"}))
        assert macos.process_of(path) == "com.example.test"
        assert macos._entry(path)["name"] == "Example"
    assert macos.installed_apps(), "No macOS system applications discovered"
    picture = macos.app_icon(macos.installed_apps()[0]["path"])
    assert picture[:4] == b"\x89PNG" and int.from_bytes(picture[16:20], "big") >= 128, "The icon of an app is too small for a dock"


def test_audio():
    # The real HAL loads and reads without changing anything (CI runners may have no audio device).
    assert ca.hal() is not None
    assert isinstance(ca.devices(), list) and isinstance(ca.default_values(), set)
    state = macos.volume_state()
    assert len(state) == 3 and all(v is None or 0 <= v <= 1 for v in (state[0], state[2]))
    assert isinstance(machardware.temperatures(), dict)

    with mock.patch.object(macos, "_script", return_value="42|false|20"):
        assert macos._osascript_state() == (0.42, False, 0.2)
    with mock.patch.object(macos, "_script", return_value="missing value|missing value|20"):
        assert macos._osascript_state() == (None, None, 0.2)
    with mock.patch.object(macos.coreaudio, "set_volume", return_value=True), mock.patch.object(macos, "_script") as script:
        macos.set_volume(5)
        script.assert_not_called()
    with mock.patch.object(macos.coreaudio, "set_volume", return_value=False), mock.patch.object(macos, "_script") as script:
        macos.set_volume(5)
        script.assert_called_once_with("set volume output volume 100")
    with mock.patch.object(macos.coreaudio, "set_mute", return_value=False), mock.patch.object(macos, "_script") as script:
        macos.set_mute(True)
        script.assert_called_once_with("set volume output muted true")
    with mock.patch.object(macos, "volume_state", return_value=(None, None, 0.2)):
        raises(RuntimeError, macos._master_volume)

    states = [(0.5, False, 0.4), (0.5, False, 0.0), (0.5, False, 0.0), (0.5, False, 0.4)]
    with mock.patch.object(macos, "volume_state", side_effect=states), \
            mock.patch.object(macos.coreaudio, "default_device", return_value=9), \
            mock.patch.object(macos.coreaudio, "mute", return_value=False), \
            mock.patch.object(macos.coreaudio, "can_set_volume", return_value=True), \
            mock.patch.object(macos.coreaudio, "set_volume", return_value=True) as set_volume, \
            mock.patch.object(macos, "_script") as script:
        assert macos._master_volume(mute=True, microphone=True) == (0.0, True)
        assert macos._master_volume(mute=False, microphone=True) == (0.4, False)
        assert [c.args[1] for c in set_volume.call_args_list] == [0, 0.4]
        script.assert_not_called()
    with mock.patch.object(macos, "volume_state", return_value=(0.5, False, None)), \
            mock.patch.object(macos.coreaudio, "default_device", return_value=9), \
            mock.patch.object(macos.coreaudio, "mute", side_effect=[False, True]), \
            mock.patch.object(macos.coreaudio, "can_mute", return_value=True), \
            mock.patch.object(macos.coreaudio, "can_set_volume", return_value=False), \
            mock.patch.object(macos.coreaudio, "set_mute", return_value=True) as set_mute:
        assert macos._master_volume(mute=True, microphone=True) == (None, True)
        set_mute.assert_called_once_with(9, True, True)

    found = [{"id": 1, "uid": "spk", "name": "Speakers", "output": True, "input": False},
             {"id": 2, "uid": "set", "name": "Headset", "output": True, "input": True}]
    with mock.patch.object(macos.coreaudio, "devices", return_value=found):
        assert macos.audio_devices() == ([("spk", "Speakers"), ("set", "Headset")], [("in:set", "Headset")])
    with mock.patch.object(macos.coreaudio, "set_default", return_value=None):
        raises(RuntimeError, macos.default_devices, "gone")


def test_clipboard():
    plugin = load("mac_clipboard_test", ROOT / "plugins/clipboard/plugin.py")
    backend = plugin.MacOS()
    with objc.autorelease_pool(), tempfile.TemporaryDirectory() as temp:
        board = NSPasteboard.pasteboardWithUniqueName()
        backend.board = SimpleNamespace(generalPasteboard=lambda: board)
        try:
            backend.clear()
            first = backend.seq()
            backend.set_text("DashHub é 😀")
            assert backend.seq() != first
            assert backend.text() == "DashHub é 😀"
            assert plugin.kind(backend.formats()) == "text"
            path = Path(temp) / "test.png"
            Image.new("RGB", (4,4)).save(path)
            backend.set_image(str(path))
            assert plugin.kind(backend.formats()) == "image"
            backend.set_files([str(path)])
            assert plugin.kind(backend.formats()) == "files"
            assert len(backend.files()) == 1
        finally:
            board.releaseGlobally()


class FakeCli:
    exe = "/opt/homebrew/bin/nowplaying-cli"

    def __init__(self, state=None, fail=False):
        self.state, self.fail, self.commands = state, fail, []

    def read(self):
        return self.state

    def command(self, operation, seconds=None):
        if self.fail:
            raise RuntimeError("nowplaying-cli failed")
        self.commands.append((operation, seconds))

    def artwork(self):
        return b"art", "image/png"


def test_media():
    media = importlib.import_module("media.macos")
    sep = media.SEPARATOR
    data = media.parse("Spotify", sep.join(["playing","Song","Artist","120000","15.5",""]))
    assert data["dur"] == 120 and data["pos"] == 15.5 and data["playing"]
    assert media.parse("Music", sep.join(["paused","Song","Artist","120","2",""]))["dur"] == 120
    assert media.parse("Music", "") is None

    def backend_with(cli):
        backend = media.Backend(None)
        backend.cli, backend.cli_checked = cli, 1e20
        return backend

    async def verify():
        with mock.patch.object(media, "find_cli", return_value=None):
            backend = media.Backend(None)
            for app, command in (("Music", "stop"), ("Spotify", "pause")):
                with mock.patch.object(backend, "read", new_callable=mock.AsyncMock, return_value={"app": app}), mock.patch.object(media, "tell") as tell:
                    await backend.stop(app)
                    tell.assert_called_once_with(app, command)
            with mock.patch.object(media, "running", return_value=[]), mock.patch.object(media, "tell") as tell:
                assert await backend.read("Music") is None
                tell.assert_not_called()
            with mock.patch.object(media, "running", return_value=[]), mock.patch.object(media, "media_key") as key:
                await backend.next("Music")
                key.assert_called_once_with("next")
            with mock.patch.object(media, "running", return_value=[]), mock.patch.object(media, "media_key", side_effect=PermissionError):
                try:
                    await backend.toggle("Music")
                except RuntimeError as error:
                    assert "nowplaying-cli" in str(error)
                else:
                    raise AssertionError("Media key without Accessibility must fail")
            with mock.patch.object(media, "running", return_value=[]), mock.patch.object(media, "media_key") as key:
                raises_async = False
                try:
                    await backend.seek("Music", 10)
                except RuntimeError:
                    raises_async = True
                assert raises_async and not key.called

        safari = {"title": "Clip", "artist": "", "playing": True, "pos": 3.0, "dur": 60.0, "app": "Safari",
                  "timed": True, "source": media.NOWPLAYING}
        cli = FakeCli(safari)
        backend = backend_with(cli)
        with mock.patch.object(media, "running", return_value=["Spotify"]), mock.patch.object(media, "read_player") as script:
            assert (await backend.read("Spotify"))["app"] == "Safari"
            script.assert_not_called()
            await backend.seek("Spotify", 12)
            await backend.toggle("Spotify")
            assert cli.commands == [("seek", 12.0), ("toggle", None)]
            assert await backend.art("Spotify") == (b"art", "image/png")
        helper = FakeCli({**safari, "source": media.MEDIAREMOTE, "app": "Chrome"})
        helper.usable = lambda: True
        helper.helper = SimpleNamespace(close=mock.Mock())
        backend = backend_with(FakeCli(safari))
        backend.options, backend.helper = (lambda: {"mediaremote": True}), helper
        with mock.patch.object(media, "running", return_value=[]):
            assert (await backend.read("Music"))["app"] == "Chrome"
            await backend.next("Music")
            assert helper.commands == [("next", None)] and backend.cli.commands == []
            backend.options = lambda: {}
            backend.reset()
            assert (await backend.read("Music"))["app"] == "Safari" and helper.helper.close.called
        backend = backend_with(FakeCli(safari, fail=True))
        with mock.patch.object(media, "running", return_value=[]), mock.patch.object(media, "media_key") as key:
            await backend.prev("Music")
            key.assert_called_once_with("prev")
        spotify = {**safari, "app": "Spotify", "timed": False}
        exact = {"title": "Song", "artist": "A", "playing": True, "pos": 42.0, "dur": 100.0, "app": "Spotify", "art_url": ""}
        backend = backend_with(FakeCli(spotify))
        with mock.patch.object(media, "running", return_value=["Spotify"]), mock.patch.object(media, "read_player", return_value=exact), \
                mock.patch.object(media, "tell") as tell:
            assert (await backend.read("Music"))["pos"] == 42.0
            await backend.next("Music")
            tell.assert_called_once_with("Spotify", "next track")
    asyncio.run(verify())


def test_system_apis():
    import ctypes
    import wave
    from dashhub.core import i18n
    from dashhub.builtin import brightness
    from dashhub.platform.macos import activity, player
    from dashhub.platform.pc import controls

    assert set(macos.audio_defaults()) == {"pc", "mic"}
    assert isinstance(ca.process_pids(ca.RECORDING), list) and isinstance(ca.process_pids(ca.PLAYING), list)
    assert activity.camera_on() in (True, False)
    assert activity.app_name(os.getpid()) and activity.app_names([os.getpid()]) == []
    assert activity.responsible(os.getpid()) > 0
    assert brightness.mac_panel() is not None and isinstance(brightness.mac_displays(), dict)
    from dashhub.platform.macos import ddc
    assert isinstance(ddc.screens.levels(), list)
    assert hasattr(ctypes.CDLL(controls.IOBLUETOOTH), "IOBluetoothPreferenceSetControllerPowerState")
    assert hasattr(ctypes.CDLL(macos.LOGIN), "SACLockScreenImmediate")
    assert i18n.mac_language() in i18n.LANGUAGES
    with mock.patch.object(macos.xdg, "spawn") as spawn:
        macos.run_as_admin("touch '/tmp/a b'")
        args = spawn.call_args.args[0]
        assert args[0] == "/usr/bin/osascript" and args[-2:] == ["--", "touch '/tmp/a b'"]

    async def sounds():
        with tempfile.TemporaryDirectory() as temp:
            tone, broken = Path(temp) / "tone.wav", Path(temp) / "broken.mp3"
            with wave.open(str(tone), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(22050)
                w.writeframes(b"\0\0" * 11025)
            broken.write_bytes(b"not a sound")
            stop, done = await player.play_file(broken, "", 0)
            assert await asyncio.wait_for(done, 2) is False
            if not any(d["output"] for d in ca.devices()):
                return
            stop, done = await player.play_file(tone, "", 0)
            assert not done.done()
            assert await asyncio.wait_for(done, 5) is True
            stop, done = await player.play_file(tone, "", 0)
            stop()
            assert await asyncio.wait_for(done, 1) is True

    asyncio.run(sounds())


test_input()
test_permissions()
test_system_apis()
assert isinstance(machardware.controllers(), list)
test_apps()
test_audio()
test_clipboard()
test_media()
print("macOS native tests: ok")

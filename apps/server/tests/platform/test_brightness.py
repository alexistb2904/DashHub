import asyncio
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.builtin import brightness


async def test_controls():
    actual = {"panel": 30, "external": 70, "unsupported": None}

    def displays(target=None, value=0, relative=False):
        chosen = actual.keys() if target in (None, "all") else (target,) if target in actual else ()
        out = {}
        for key in chosen:
            if target and actual[key] is not None:
                actual[key] = brightness.percentage(actual[key] + value if relative else value)
            out[key] = (key, actual[key], "core.brightness_unsupported")
        return out

    state = {}
    host = SimpleNamespace(set_state=state.__setitem__, kick=lambda *_: None)
    plugin = brightness.Brightness(host, None)
    with patch.object(brightness, "displays", displays), patch.object(brightness, "asleep", lambda: False):
        await plugin.start()
        assert (await plugin.poll())["levels"]["all"] == 0.5
        await plugin.level(0.9, "external")
        assert actual == {"panel": 30, "external": 90, "unsupported": None}
        await plugin.up()
        assert actual["panel"] == 40 and actual["external"] == 100
        await plugin.set_level("panel", -5)
        assert state["brightness"]["levels"]["panel"] == 0
        try:
            await plugin.down("unknown")
        except ValueError:
            pass
        else:
            raise AssertionError("an unknown display was accepted")
        before = await plugin.poll()
        with patch.object(brightness, "asleep", lambda: True), patch.object(brightness, "displays", side_effect=AssertionError("a sleeping monitor was asked")):
            assert await plugin.poll() == before


def test_windows_display_state():
    import ctypes

    from dashhub.builtin import brightness_windows as windows

    windows.display_off()
    was = windows._display["state"]
    try:
        for state, off in ((0, True), (1, False), (2, False)):
            windows._display_changed(None, 0, ctypes.pointer(windows.PowerSetting(length=4, data=state)))
            assert windows.display_off() is off
    finally:
        windows._display["state"] = was


def test_linux_asleep():
    with tempfile.TemporaryDirectory() as tmp:
        drm = Path(tmp)

        def screen(name, status, dpms):
            (drm / name).mkdir(exist_ok=True)
            (drm / name / "status").write_text(status + "\n")
            (drm / name / "dpms").write_text(dpms + "\n")

        with patch.dict(os.environ, {"WAYLAND_DISPLAY": "wayland-0"}):
            assert not brightness.linux_asleep(drm)
            screen("card0-DP-1", "connected", "Off")
            screen("card0-DP-2", "disconnected", "On")
            assert brightness.linux_asleep(drm)
            screen("card0-HDMI-A-1", "connected", "On")
            assert not brightness.linux_asleep(drm)
        with patch.dict(os.environ, {"WAYLAND_DISPLAY": "", "DISPLAY": ":0"}), patch.object(brightness.xdg, "which", lambda name: name):
            for answer, off in (("  Monitor is Off", True), ("  Monitor is in Standby", True), ("  Monitor is On", False), ("DPMS is Disabled", False), (None, False)):
                with patch.object(brightness, "command", lambda *_, answer=answer: answer):
                    assert brightness.linux_asleep(drm) is off, answer


def test_mac_asleep():
    for states, off in (([1, 1], True), ([1, 0], False), ([], False)):
        quartz = SimpleNamespace(CGDisplayIsAsleep=lambda d: d, CGGetOnlineDisplayList=lambda *_, states=states: (0, states, len(states)))
        with patch.dict(sys.modules, {"Quartz": quartz}):
            assert brightness.mac_asleep() is off, states


def test_mac_panel():
    class Panel:
        def __init__(self):
            self.levels = {1: 0.25, 2: None}

        def DisplayServicesCanChangeBrightness(self, display):
            return display in self.levels

        def DisplayServicesGetBrightness(self, display, out):
            if self.levels.get(display) is None:
                return 1000
            out._obj.value = self.levels[display]
            return 0

        def DisplayServicesSetBrightness(self, display, value):
            self.levels[display] = value
            return 0

    panel = Panel()
    assert brightness.panel_level(panel, 1) == 25
    assert brightness.panel_level(panel, 2) is None and brightness.panel_level(panel, 3) is None


def test_ddc():
    from dashhub.platform.macos import ddc

    assert ddc.set_packet(0x10, 70) == bytes([0x84, 0x03, 0x10, 0x00, 70, 0x6E ^ 0x51 ^ 0x84 ^ 0x03 ^ 0x10 ^ 70])
    assert ddc.get_packet(0x10) == bytes([0x82, 0x01, 0x10, 0x6E ^ 0x51 ^ 0x82 ^ 0x01 ^ 0x10])
    reply = bytes([0x6E, 0x88, 0x02, 0x00, 0x10, 0x00, 0x00, 0x64, 0x00, 0x2A, 0x99, 0x00])
    assert ddc.parse_reply(reply, 0x10) == (42, 100) and ddc.parse_reply(reply[1:], 0x10) == (42, 100)
    assert ddc.parse_reply(reply, 0x12) is None and ddc.parse_reply(b"", 0x10) is None
    assert ddc.parse_reply(bytes([0x6E, 0x88, 0x02, 0x01, 0x10, 0, 0, 100, 0, 1, 0]), 0x10) is None

    class Native:
        def __init__(self):
            self.values, self.asked, self.writes = {"a": [30, 100], "b": None}, None, []
            self.cf = SimpleNamespace(CFRelease=lambda service: None)

        def services(self):
            return ["a", "b"]

        def write(self, service, packet):
            self.writes.append((service, packet))
            if packet[1] == 0x03 and self.values[service]:
                self.values[service][0] = packet[3] << 8 | packet[4]
            self.asked = service
            return True

        def read(self, service):
            value = self.values[service]
            return bytes([0x6E, 0x88, 0x02, 0, 0x10, 0, 0, value[1], 0, value[0], 0]) if value else None

    native = Native()
    screens = ddc.Screens(native, sleep=lambda _: None)
    assert screens.levels() == [(30, 100), (None, None)]
    assert screens.set(0, 55) == 55 and native.values["a"][0] == 55
    assert screens.set(1, 55) is None and screens.set(5, 10) is None
    screens.recount(2)
    assert screens.found is not None
    screens.recount(1)
    assert screens.found is None
    assert ddc.Screens(None).levels() == [] or sys.platform == "darwin"

    found = brightness.mac_external([(1, 7, False), (2, 8, False)], None, 0, False, screens)
    assert found == {"ddc_0": ("External display 1", 55, "core.brightness_ddc_unavailable"),
                     "ddc_1": ("External display 2", None, "core.brightness_ddc_unavailable")}
    assert brightness.mac_external([(1, 7, False), (2, 8, False)], "ddc_0", 10, True, screens) == {
        "ddc_0": ("External display 1", 65, "core.brightness_ddc_unavailable")}


test_linux_asleep()
test_mac_asleep()
test_mac_panel()
test_ddc()
if sys.platform == "win32":
    test_windows_display_state()
asyncio.run(test_controls())
print("brightness: ok")

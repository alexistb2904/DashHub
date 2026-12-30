import asyncio
import sys
import unittest
from pathlib import Path
from unittest import mock

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.platform import activity_native, focus


class NativeTests(unittest.TestCase):
    def test_suspend_gap_and_wall_clock_correction(self):
        class FakeSource:
            def sample(self):
                return 1, False, None

            def close(self):
                pass

        times = iter([(100, 1000, 100), (101, 1001, 101), (102, 1102, 202),
                      (103, 1003, 203), (130, 1030, 230)])
        probe = activity_native.IdleProbe(kind="x11", source=FakeSource(), clocks=lambda: next(times))
        self.assertEqual(probe.sample(), activity_native.IdleSample(1, False, False))
        self.assertFalse(probe.sample().interrupted)
        for _ in range(3):
            self.assertTrue(probe.sample().interrupted)
        probe.close()
        probe.close()

    def test_controller_time_remains_separate_from_keyboard(self):
        source = mock.Mock()
        source.sample.return_value = (90, False, 2)
        probe = activity_native.IdleProbe(kind="windows", source=source)
        self.assertEqual(probe.sample(), activity_native.IdleSample(90, False, False, 2))

    def test_unsupported_is_not_active_or_idle(self):
        sample = activity_native.IdleProbe(kind="unsupported").sample()
        self.assertIsNone(sample.idle_seconds)
        self.assertIsNone(sample.locked)

    def test_hypr_details_are_opt_in(self):
        value = '{"pid":12,"class":"code","address":"0xff","title":"private","fullscreen":false}'
        with mock.patch.object(focus.shutil, "which", return_value=True), mock.patch.object(focus, "name_of", return_value="code"), mock.patch.object(focus, "_run", return_value=value):
            self.assertEqual(focus._hyprland(False), focus.Window("code", False))
            self.assertEqual(focus._hyprland(False, True), focus.Window("code", False, 12, "private", "0xff"))

    def test_app_details_keep_identity_without_title(self):
        value = '{"pid":12,"class":"code","address":"0xff","title":"private","fullscreen":false}'
        with mock.patch.object(focus.shutil, "which", return_value=True), mock.patch.object(focus, "name_of", return_value="code"), mock.patch.object(focus, "_run", return_value=value):
            self.assertEqual(focus._hyprland(False, "app"), focus.Window("code", False, 12, "", "0xff"))

    def test_native_x11_is_preferred_and_falls_back(self):
        with mock.patch.object(focus, "backend", return_value="x11"), mock.patch.object(focus, "_native_x11", return_value=focus.Window("terminal")) as adapter:
            self.assertEqual(asyncio.run(focus.foreground(details=True)).app, "terminal")
            adapter.assert_called_once_with(False, True)

    def test_wayland_idle_counts_only_threshold_crossings(self):
        raw = activity_native._IdleWire(15)
        announce = (raw.u32(1), raw.string("wl_seat"), raw.u32(8))
        notify = (raw.u32(2), raw.string("ext_idle_notifier_v1"), raw.u32(2))
        messages = raw.message(2, 0, *announce) + raw.message(2, 0, *notify) + raw.message(3, 0, raw.u32(0))
        raw.feed(messages[:19], 100)
        raw.feed(messages[19:], 101)
        self.assertTrue(raw.ready)
        self.assertTrue(raw.input_only)
        request = raw.bind()
        self.assertIn(b"ext_idle_notifier_v1", request)
        raw.feed(raw.message(6, 0), 115)
        self.assertEqual(raw.idle(115), 15)
        self.assertEqual(raw.idle(117), 17)
        raw.feed(raw.message(6, 1), 118)
        self.assertEqual(raw.idle(118), 0)

    def test_wayland_rejects_malformed_frames(self):
        raw = activity_native._IdleWire(15)
        with self.assertRaises(OSError):
            raw.feed(raw.u32(2, 1 << 16), 0)

    def test_wayland_v1_does_not_send_unknown_v2_request(self):
        raw = activity_native._IdleWire(300)
        raw.seat, raw.notifier = 1, (2, 1)
        self.assertFalse(raw.input_only)
        self.assertTrue(raw.bind().endswith(raw.message(5, 1, raw.u32(6, 300000, 4))))

    def test_win_idle_tick_wrap_and_unreliable_future_input(self):
        self.assertEqual(activity_native._tick_idle(120, 0xFFFFFF88), 0.24)
        self.assertEqual(activity_native._tick_idle(500, 300), 0.2)
        self.assertIsNone(activity_native._tick_idle(100, 120))

    def test_title_events_only_wake_detailed_consumers(self):
        self.assertFalse(focus.wakes("windowtitle>>0x1"))
        self.assertTrue(focus.wakes("windowtitle>>0x1", details=True))
        self.assertTrue(focus.wakes('"change": "title"', details=True))

    def test_a_film_reports_that_the_display_is_wanted(self):
        source = mock.Mock()
        source.sample.return_value = (900, False, None, True)
        probe = activity_native.IdleProbe(kind="windows", source=source)
        self.assertEqual(probe.sample(), activity_native.IdleSample(900, False, False, None, True))

    @unittest.skipUnless(sys.platform == "win32", "Windows only")
    def test_a_wheel_or_a_dualsense_counts_when_it_moves(self):
        native = activity_native._Windows()
        state = {"x": 30000, "buttons": 0}

        def read(index, pointer):
            pointer._obj.x, pointer._obj.buttons = state["x"], state["buttons"]
            return 0 if index == 2 else 167

        native.joystick = read
        self.assertFalse(native._stick_moved(100))
        for drift in (500, 3000, -6000):
            state["x"] += drift
            self.assertFalse(native._stick_moved(102))
        state["x"] += 15000
        self.assertTrue(native._stick_moved(104))
        self.assertFalse(native._stick_moved(106))
        state["buttons"] = 1
        self.assertTrue(native._stick_moved(108))

    @unittest.skipUnless(sys.platform == "win32", "Windows only")
    def test_the_lock_picture_counts_as_locked_before_the_password_page(self):
        native = activity_native._Windows()
        self.assertEqual(native._session(25, 0), 1)
        self.assertIn(native._session(25, 4), (0, 1))
        desktop = mock.Mock(return_value=0)
        native.user = mock.Mock(OpenInputDesktop=desktop)
        for flags, locked in ((0, True), (1, False)):
            native._session = lambda kind, index, flags=flags: flags
            self.assertIs(native._locked(), locked)
        desktop.assert_not_called()
        native._session = lambda kind, index: -1
        native._locked()
        desktop.assert_called_once()

    @unittest.skipUnless(sys.platform == "win32", "Windows only")
    def test_places_without_a_controller_are_asked_again_when_a_device_appears(self):
        native = activity_native._Windows()
        asked, devices = [], [3]
        native.joystick = lambda index, pointer: asked.append(index) or 167

        def count(_, pointer, size):
            pointer._obj.value = devices[0]
            return 0

        native.user = mock.Mock(GetRawInputDeviceList=count)
        found = []
        for now, connected in ((100, 3), (131, 3), (162, 3), (193, 4), (224, 4), (255, 4), (525, 4)):
            devices[0] = connected
            native._stick_moved(now)
            found.append(len(asked))
            asked.clear()
        # Once more after a change, because the joystick interface can be slower than the device list.
        self.assertEqual(found, [16, 16, 0, 16, 16, 0, 16])


if __name__ == "__main__":
    unittest.main()

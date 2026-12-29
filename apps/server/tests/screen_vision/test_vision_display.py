import unittest

from mss.exception import ScreenShotError

import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.screen_vision.display import DisplayCapture, enforce_expected_aspect, monitor_metadata


def display(width, height=800, *, output=None, uid=None, left=0):
    return {"left": left, "top": 0, "width": width, "height": height,
            "output": output, "unique_id": uid}


class Capture:
    def __init__(self, monitors):
        # Like MSS, an instance never forgets its initial enumeration.
        self.monitors = [display(10000), *monitors]
        self.closed = False

    def close(self):
        self.closed = True


class DisplayTests(unittest.TestCase):
    def setUp(self):
        self.clock = 0.0
        self.topology = [display(1280, 720, output="HDMI-1", uid="screen-a")]
        self.sessions = []
        self.failure = None
        self.capture = DisplayCapture(factory=self.factory, clock=lambda: self.clock)
        self.addCleanup(self.capture.close)

    def factory(self):
        if self.failure:
            raise OSError(self.failure)
        session = Capture(self.topology)
        self.sessions.append(session)
        return session

    def select(self, monitor=1):
        return self.capture.select(monitor)[1]

    def test_hot_path_keeps_capture_warmed_and_periodically_refreshes(self):
        self.assertEqual(self.select()["width"],1280)
        first = self.sessions[0]
        self.clock = .99
        for _ in range(25):
            self.assertEqual(self.select()["width"],1280)
        self.assertEqual(len(self.sessions),1)
        self.clock = 1.0
        self.assertEqual(self.select()["height"],720)
        self.assertEqual(len(self.sessions),2)
        self.assertFalse(first.closed)
        self.assertTrue(self.sessions[1].closed)
        self.assertEqual(self.capture.generation,1)

    def test_active_worker_refreshes_resolution_and_origins(self):
        self.select()
        self.topology = [display(1920,1080,uid="screen-a",left=-1920)]
        self.clock = 1.1
        self.assertEqual((self.select()["left"],self.select()["width"],self.select()["height"]),(-1920,1920,1080))
        self.assertTrue(self.sessions[0].closed)
        self.assertEqual(self.capture.generation,2)

    def test_known_screen_follows_reordered_ordinal_then_refuses_replacement(self):
        b = display(1200,900,output="DP-2",uid="screen-b",left=1280)
        self.topology.append(b)
        self.assertEqual(self.select()["unique_id"],"screen-a")
        self.topology = [b, self.topology[0]]
        self.clock = 1.1
        self.assertEqual(self.select()["unique_id"],"screen-a")
        self.topology = [b, display(1280,720,output="HDMI-1",uid="screen-c")]
        self.clock = 2.2
        with self.assertRaisesRegex(RuntimeError, "identity or layout changed"):
            self.select()

    def test_allow_single_unnamed_resize_but_fail_closed_when_ambiguous(self):
        self.topology = [display(1280)]
        self.select()
        self.topology = [display(1180)]
        self.clock = 1.1
        self.assertEqual(self.select()["width"],1180)
        self.topology = [display(1180),display(1280,left=1180)]
        self.clock = 2.2
        with self.assertRaisesRegex(RuntimeError, "identity or layout changed"):
            self.select()

    def test_grab_error_refreshes_and_retries_once_under_a_rate_limit(self):
        self.select()
        self.topology = [display(1920,1080,uid="screen-a")]
        self.clock = .2
        widths = []
        def read(_, monitor, generation):
            widths.append(monitor["width"])
            if len(widths) == 1:
                raise ScreenShotError("display changed mid-frame")
            return generation
        self.assertEqual(self.capture.read(1,read),2)
        self.assertEqual(widths,[1280,1920])
        self.assertEqual(len(self.sessions),2)
        def fail(*args):
            raise ScreenShotError("second failure")
        with self.assertRaises(ScreenShotError):
            self.capture.read(1,fail)
        self.assertEqual(len(self.sessions),2)

    def test_refresh_failure_does_not_return_stale_geometry(self):
        self.select()
        self.failure = "native display temporarily unavailable"
        self.clock = 1.1
        with self.assertRaises(OSError):
            self.select()
        self.assertTrue(self.sessions[0].closed)
        with self.assertRaisesRegex(RuntimeError, "temporarily unavailable"):
            self.select()
        self.clock = 2.2
        self.failure = None
        self.assertEqual(self.select()["width"],1280)

    def test_aspect_guard_allows_matching_resolution_and_rejects_mismatch(self):
        for size in [(1280,720),(3440,1440),(1366,768)]:
            if size==(3440,1440):
                with self.assertRaisesRegex(RuntimeError,"recalibrate Vision"):
                    enforce_expected_aspect(display(*size), {"subject":{"expected_aspect":"16:9"}})
            else:
                enforce_expected_aspect(display(*size), {"subject":{"expected_aspect":"16:9"}})

    def test_metadata_only_returns_numeric_geometry(self):
        monitors = self.factory().monitors
        self.assertEqual(monitor_metadata(monitors),[{"monitor":1,"left":0,"top":0,"width":1280,
                                                       "height":720,"is_primary":False}])


if __name__ == "__main__":
    unittest.main()

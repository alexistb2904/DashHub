import asyncio
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.routes import vision as routes
from dashhub.screen_vision import studio
from dashhub.screen_vision.service import VisionService
from dashhub.screen_vision.packs import OCRPackRequired


BODY = {"confirmed": True, "name": "HUD lights up", "monitor": 1, "aspect": "1920:1080", "hz": 5,
        "spec": {"kind": "color", "region": [0.1, 0.1, 0.2, 0.2], "rgb": [255, 0, 0]},
        "action": {"do": "notify.test"}}


class FakeHost:
    def __init__(self, path):
        self.data = Path(path)
        self.actions = {"notify.test": object()}
        self.deck = {"automations": []}
        self.plugins = {}

    def set_deck(self, cfg):
        self.deck = cfg


class StudioTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.host = FakeHost(temp.name)

    async def test_authorization_and_create_disabled(self):
        studio_response = studio.create_automation(self.host, BODY)
        auto = self.host.deck["automations"][0]
        self.assertEqual(studio_response, auto["id"])
        self.assertIs(auto["enabled"], False)
        self.assertEqual(auto["trigger"]["aspect"], "16:9")
        grants = studio.read_json(self.host.data / "vision-automation-grants.json", {})
        self.assertEqual(grants[studio_response], studio.fingerprint(auto["trigger"]))
        for changed in ({"confirmed": False}, {"aspect": None}, {"hz": 20}, {"name":""},
                        {"action": {"do": "not.registered"}}):
            with self.assertRaises(ValueError):
                studio.create_automation(self.host, BODY | changed)

    async def test_only_a_confirmed_rising_edge_runs(self):
        aid = studio.create_automation(self.host, BODY)
        auto = self.host.deck["automations"][0]
        auto["enabled"] = True
        readings = iter([True, True, False, True, None, False, True, True, True])
        done = asyncio.Event()
        async def sample(*args, **kw):
            try:
                v = next(readings)
            except StopIteration:
                done.set()
                await asyncio.sleep(10)
                return
            return {"source": {"value": v}}
        self.host.vision = SimpleNamespace(read=sample)
        fired = []
        runner = studio.VisionAutomationLoop(self.host, SimpleNamespace(
            find=lambda id_: auto if id_ == aid else None, launch=lambda a: fired.append(a["id"])))
        with patch.object(studio, "monitor_context", return_value=(
                dict(top=0,left=0,width=1920,height=1080), "16:9")):
            running = asyncio.create_task(runner.run())
            try:
                await asyncio.wait_for(done.wait(), 2)
            finally:
                running.cancel()
                await asyncio.gather(running, return_exceptions=True)
        self.assertEqual(fired, [aid])

    async def test_modifying_bound_region_or_importing_does_not_start_capture(self):
        aid = studio.create_automation(self.host, BODY)
        auto = self.host.deck["automations"][0]
        auto["enabled"] = True
        auto["trigger"]["spec"]["region"] = [0.2, 0, 0.2, 0.2]
        runner = studio.VisionAutomationLoop(self.host, SimpleNamespace(
            find=lambda id_: auto if id_ == aid else None))
        with patch.object(studio, "monitor_context") as context:
            running = asyncio.create_task(runner.run())
            try:
                await asyncio.sleep(.6)
            finally:
                running.cancel()
                await asyncio.gather(running, return_exceptions=True)
            context.assert_not_called()

    async def test_preview_explicit_uncached_and_limited_ocr_pack_error(self):
        app = web.Application()
        app["host"] = self.host
        app[routes.PREVIEW_STATE] = routes.PreviewState()
        async def read(*args, **kw):
            raise OCRPackRequired()
        self.host.vision = VisionService()
        self.host.vision.read = read
        app.add_routes(routes.routes)
        async with TestClient(TestServer(app)) as client:
            response = await client.post("/api/admin/vision/calibrate", json={
                "mode": "digits", "region": [0, 0, .1, .1]})
            self.assertEqual(response.status, 409)
            self.assertEqual((await response.json())["error"], "ocr_pack_required")
            with patch("dashhub.screen_vision.service.sys.platform", "linux"), patch("dashhub.screen_vision.worker.image_preview", return_value={
                    "image": "data:image/jpeg;base64,eA==", "width": 1280, "height": 720, "aspect": "16:9"}) as image:
                method = await client.get("/api/admin/vision/preview")
                self.assertEqual(method.status, 405)
                image.assert_not_called()
                first = await client.post("/api/admin/vision/preview", json={"monitor": 1})
                self.assertEqual(first.status, 200)
                self.assertEqual(first.headers["Cache-Control"], "no-store")
                self.assertEqual((await first.json())["aspect"], "16:9")
                second = await client.post("/api/admin/vision/preview", json={"monitor": 1})
                self.assertEqual(second.status, 429)
                image.assert_called_once_with(1)

    async def test_screen_picker_requires_confirmation_and_replies_with_one_pixel(self):
        app = web.Application()
        app["stop"] = asyncio.Event()
        app[routes.PREVIEW_STATE] = routes.PreviewState()
        app.add_routes(routes.routes)
        path = "/api/admin/vision/pick-color"
        with patch("dashhub.screen_vision.picker.pick", return_value=(18, 54, 90)) as picker:
            async with TestClient(TestServer(app)) as client:
                self.assertEqual((await client.get(path)).status, 405)
                self.assertEqual((await client.post(path, json={"confirmed": False})).status, 400)
                picker.assert_not_called()
                response = await client.post(path, json={"confirmed": True})
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers["Cache-Control"], "no-store")
                self.assertEqual(await response.json(), {"rgb": [18, 54, 90]})
                picker.assert_called_once()

    def test_numeric_and_text_conditions_and_ratio(self):
        self.assertTrue(studio.choice("  ROUND WON ", {"op": "contains", "value": "round"}))
        self.assertTrue(studio.choice(25, {"op": ">=", "value": 25}))
        self.assertFalse(studio.choice(24, {"op": ">=", "value": 25}))
        self.assertIsNone(studio.choice(None, {"op": ">=", "value": 25}))
        self.assertEqual(studio.format_aspect(3440, 1440), "43:18")


if __name__ == "__main__":
    unittest.main()

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

import sys

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.api import Plugin
from dashhub.screen_vision.service import validate_regions
from dashhub.screen_vision.aspect import aspect_matches
from dashhub.screen_vision.profiles import VisionProfiles, aspect_key, profiles_for, slot_spec
from dashhub.routes.vision_profiles import routes
from dashhub.routes.base import guard


REGION = [.125, .25, .375, .25]


class HUD(Plugin):
    id = "hud-test"
    name = "Test HUD"
    opt_in = True
    vision_zones = {
        "score": {"kind": "digits", "label": "Score", "threshold": .7},
        "health": {"kind": "gauge", "label": "Health", "required": False,
                   "rgb": (255, 0, 0), "direction": "right-to-left"},
    }


class VisionProfilesTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.host = SimpleNamespace(data=self.root, enabled=lambda plugin: True,
                                    vision=SimpleNamespace(read=AsyncMock(return_value={"score": {"value": 123}})))
        self.plugin = HUD(self.host, self.root)
        self.plugin.config["vision_capture"] = True
        self.host.plugins = {self.plugin.id: self.plugin}
        self.profiles = profiles_for(self.host)

    async def test_roundtrip_normalized_resolution_and_plugin_isolation(self):
        self.assertEqual(aspect_key("1920:1080"), "16:9")
        fresh = await self.profiles.describe(self.plugin)
        self.assertIsNone(fresh["profile"])
        await self.profiles.save(self.plugin, 1, {"score": REGION}, "1920:1080")
        saved = await VisionProfiles(self.root).describe(self.plugin, "1280:720")
        self.assertEqual(saved["profile"]["zones"], {"score": REGION})
        self.assertEqual(saved["version"], 1)
        self.assertEqual(saved["available_aspects"], ["16:9"])
        self.assertIsNone(saved["warning"])
        wrong_aspect = await self.profiles.describe(self.plugin, "21:9")
        self.assertEqual(wrong_aspect["warning"], "aspect_not_calibrated")
        self.assertIsNone(wrong_aspect["profile"])
        another = HUD(self.host, self.root)
        another.id = "private-other"
        self.assertIsNone((await self.profiles.describe(another, "16:9"))["profile"])
        also = HUD(self.host, self.root)
        also.id = self.plugin.id.upper()  # Must remain independent on Windows too.
        self.assertIsNone((await self.profiles.describe(also, "16:9"))["profile"])
        await self.profiles.save(also, 2, {"score": REGION}, "16:9")
        self.assertEqual(len(list((self.root / "vision" / "profiles").iterdir())), 2)

    async def test_concurrent_save_no_lost_updates_and_mutation_isolated(self):
        await asyncio.gather(
            self.profiles.save(self.plugin, 1, {"score": REGION}),
            self.profiles.save(self.plugin, 2, {"score": REGION}, "16:9"),
        )
        disk = VisionProfiles(self.root)
        a = await disk.describe(self.plugin)
        b = await disk.describe(self.plugin, "16:9")
        self.assertEqual(a["profile"]["monitor"], 1)
        self.assertEqual(b["profile"]["monitor"], 2)
        b["profile"]["zones"]["score"][0] = 0
        self.assertEqual((await disk.describe(self.plugin, "16:9"))["profile"]["zones"]["score"], REGION)

    async def test_invalid_profiles_are_not_written(self):
        for monitor, zones, aspect in [
            (True, {"score": REGION}, None),
            (1, {"undeclared": REGION}, None),
            (1, {"score": [0, 0, 0, 1]}, None),
            (1, {"score": [0, 0, True, 1]}, None),
            (1, {"score": [.95, 0, .1, 1]}, None),
            (1, {"score": REGION}, "16/9"),
            (1, {"score": [0, 0, float("nan"), .1]}, None),
        ]:
            with self.subTest(monitor=monitor, zones=zones, aspect=aspect), self.assertRaises(ValueError):
                await self.profiles.save(self.plugin, monitor, zones, aspect)
        self.assertFalse((self.root / "vision").exists())
        self.plugin.id = "../outside"
        with self.assertRaises(ValueError):
            await self.profiles.save(self.plugin, 1, {"score": REGION})

    async def test_required_and_authorization_then_real_api_delegation(self):
        await self.profiles.save(self.plugin, 1, {}, "16:9")
        with self.assertRaisesRegex(ValueError, "score"):
            await self.plugin.vision.read_calibrated(aspect="16:9")
        self.host.vision.read.assert_not_awaited()
        await self.profiles.save(self.plugin, 2, {"score": REGION}, "16:9")
        self.plugin.config["vision_capture"] = False
        with self.assertRaises(PermissionError):
            await self.plugin.vision.read_calibrated(aspect="1920:1080")
        self.host.vision.read.assert_not_awaited()
        self.plugin.config["vision_capture"] = True
        result = await self.plugin.vision.read_calibrated(aspect="1920:1080", hz=2)
        self.assertEqual(result["score"]["value"], 123)
        self.host.vision.read.assert_awaited_once_with(
            self.plugin, {"score": {"kind": "digits", "threshold": .7, "region": REGION, "expected_aspect": "16:9"}}, 2, 2,
        )

    async def test_automatic_aspect_reuse_and_changed_resolution(self):
        await self.profiles.save(self.plugin, 1, {"score": REGION})
        await self.profiles.save(self.plugin, 1, {"score": REGION}, "16:9")
        with patch("dashhub.screen_vision.profiles.probe_monitors",
                   return_value=[{"monitor": 1, "width": 1280, "height": 720}]) as probe:
            self.plugin.config["vision_capture"] = False
            with self.assertRaises(PermissionError):
                await self.plugin.vision.read_calibrated()
            probe.assert_not_called()
            self.plugin.config["vision_capture"] = True
            await self.plugin.vision.read_calibrated()
            probe.return_value = [{"monitor": 1, "width": 1366, "height": 768}]
            await self.plugin.vision.read_calibrated()
            probe.assert_called_once()
            self.profiles._topology_until = 0
            await self.plugin.vision.read_calibrated()
            self.assertEqual(probe.call_count, 2)
            self.profiles._topology_until = 0
            probe.return_value = [{"monitor": 1, "width": 1024, "height": 768}]
            with self.assertRaisesRegex(ValueError, "4:3"):
                await self.plugin.vision.read_calibrated()
            self.assertEqual(self.host.vision.read.await_count, 3)

    async def test_nominal_ratio_and_declared_calibration_preview(self):
        self.assertTrue(aspect_matches(1366, 768, "16:9"))
        self.assertFalse(aspect_matches(1024, 768, "16:9"))
        await self.profiles.save(self.plugin, 1, {"score": REGION}, "1366:768")
        observed = await self.profiles.describe(self.plugin, "16:9")
        self.assertIsNone(observed["warning"])
        self.assertEqual(observed["profile"]["zones"], {"score": REGION})
        updated = await self.profiles.save(self.plugin, 1, {"score": REGION}, "16:9")
        self.assertEqual(len(updated["available_aspects"]), 1)
        spec = slot_spec(self.plugin, "score", REGION)
        self.assertEqual(spec, {"kind": "digits", "threshold": .7, "region": REGION})
        self.assertEqual(validate_regions({"score": {**spec, "expected_aspect": "1920:1080"}}, None)
                         ["score"]["expected_aspect"], "16:9")
        with self.assertRaises(ValueError):
            validate_regions({"score": {**spec, "expected_aspect": "bad"}}, None)
        with self.assertRaises(ValueError):
            slot_spec(self.plugin, "unknown", REGION)

    async def test_guard_rejects_non_admin_lan_user(self):
        app = web.Application(middlewares=[guard({"port": 8137, "pc_ip": "127.0.0.1"})])
        app["host"] = self.host
        app.add_routes(routes)
        async with TestClient(TestServer(app)) as client:
            url = f"/api/admin/vision/profiles/{self.plugin.id}"
            headers = {"Host": "127.0.0.1:8137"}
            with patch("dashhub.routes.base.access",return_value="control"):
                self.assertEqual((await client.get(url, headers=headers)).status,403)
                self.assertEqual((await client.put(url, headers=headers, json={"monitor": 1, "zones": {"score": REGION}})).status,403)
        self.assertFalse((self.root / "vision").exists())

    async def test_http_contract(self):
        app = web.Application()
        app["host"] = self.host
        app.add_routes(routes)
        async with TestClient(TestServer(app)) as client:
            response = await client.get("/api/admin/vision/profiles")
            self.assertEqual(await response.json(), {"plugins": [{"id": self.plugin.id, "name": self.plugin.name}]})
            url = f"/api/admin/vision/profiles/{self.plugin.id}"
            response = await client.get(url + "?aspect=16:9")
            self.assertEqual((await response.json())["warning"], "aspect_not_calibrated")
            response = await client.put(url, json={"monitor": 1, "aspect": "1920:1080", "zones": {"score": REGION}})
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertIsNone((await response.json())["warning"])
            response = await client.put(url, json={"monitor": 1, "zones": {"score": REGION}, "kind": "color"})
            self.assertEqual(response.status, 400)
            response = await client.get("/api/admin/vision/profiles/unknown")
            self.assertEqual(response.status, 404)
        self.host.vision.read.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()

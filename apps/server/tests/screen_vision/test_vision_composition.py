import asyncio
import base64
import datetime
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

from PIL import Image, ImageDraw

import sys

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.automation.automations import Automations
from dashhub.routes.vision import _store_reference
from dashhub.screen_vision import studio


def spec(kind="gauge", color=(255, 0, 0)):
    field = {"color": {"rgb": color, "threshold": .05}, "gauge": {"rgb": color},
             "digits": {}, "ocr": {}}[kind]
    target = {"color": True, "gauge": 90, "digits": 3, "ocr": "ready"}[kind]
    op = "==" if kind in ("ocr", "color") else ">="
    return {"monitor": 1, "aspect": "16:9", "hz": 2,
            "spec": {"kind": kind, "region": [0.1, 0.1, .2, .2], **field},
            "comparison": {"op": op, "value": target}}


class ComposedRules(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.auto = {"id": "test", "enabled": True, "trigger": {"kind": "time", "at": "20:00"},
                     "actions": [{"do": "record"}]}
        self.host = type("Host", (), {})()
        self.host.data = Path(temp.name)
        self.host.deck = {"automations": [self.auto]}
        self.host.state = {"work": {"active": False}}
        self.host.vision = type("Vision", (), {"read": AsyncMock(return_value={"source": {"value": 96}})})()
        self.host.run = AsyncMock(return_value={"errors": []})
        self.runner = Automations(self.host)

    def permit(self, probe, role="condition", aid="test"):
        return studio.grant_source(self.host, {**probe, "confirmed": True, "id": aid, "role": role})

    def add_gate(self, probe, join="and", state=False):
        gate = {"path": "", "op": "true", "vision": probe}
        self.auto["only"] = {"conds": [gate], "join": join}
        if state:
            self.auto["only"]["conds"].append({"path": "work.active", "op": "true"})

    async def finish(self):
        tasks = list(self.runner.running.values())
        if tasks:
            await asyncio.wait_for(asyncio.gather(*tasks), 2)

    async def test_clock_reads_gauge_only_at_20h_then_runs(self):
        self.add_gate(self.permit(spec()))
        self.runner._check(self.auto, datetime.datetime(2026, 12, 6, 19, 59), True, 0)
        await self.finish()
        self.host.vision.read.assert_not_awaited()
        self.runner._check(self.auto, datetime.datetime(2026, 12, 6, 20, 0), True, 1)
        await self.finish()
        self.host.vision.read.assert_awaited_once()
        self.host.run.assert_awaited_once_with(self.auto["actions"])

    async def test_mixed_and_short_circuits_without_capture(self):
        self.add_gate(self.permit(spec()), state=True)
        self.assertTrue(self.runner.launch(self.auto))
        await self.finish()
        self.host.vision.read.assert_not_awaited()
        self.host.run.assert_not_awaited()
        self.host.state["work"]["active"] = True
        self.host.vision.read.return_value = {"source": {"value": 45}}
        self.assertTrue(self.runner.launch(self.auto))
        await self.finish()
        self.host.vision.read.assert_awaited_once()
        self.host.run.assert_not_awaited()

    async def test_mixed_or_passes_without_capture_if_state_true(self):
        self.add_gate(self.permit(spec()), join="or", state=True)
        self.host.state["work"]["active"] = True
        self.assertTrue(self.runner.launch(self.auto))
        await self.finish()
        self.host.vision.read.assert_not_awaited()
        self.host.run.assert_awaited_once()

    async def test_ocr_trigger_can_have_ordinary_and_vision_conditions(self):
        self.auto["trigger"] = self.permit(spec("ocr"), role="trigger")
        self.add_gate(self.permit(spec()), state=True)
        permits = studio.grants_for(self.host)
        self.assertTrue(studio.granted(permits, "test", self.auto["trigger"]))
        self.assertTrue(studio.granted(permits, "test", self.auto["only"]["conds"][0]["vision"]))
        self.host.state["work"]["active"] = True
        self.runner.launch(self.auto)
        await self.finish()
        self.host.run.assert_awaited_once()

    async def test_changed_or_unapproved_region_never_captures(self):
        probe = self.permit(spec())
        probe["spec"]["region"] = [0, 0, .1, .1]
        self.add_gate(probe)
        self.assertTrue(self.runner.launch(self.auto))
        await self.finish()
        self.host.vision.read.assert_not_awaited()
        self.host.run.assert_not_awaited()
        self.assertEqual(self.runner.history[-1]["errors"], ["vision_reconfigure"])

    async def test_capture_error_is_not_a_match_for_negation(self):
        self.add_gate(self.permit({**spec("color"), "comparison": {"op": "==", "value": False}}))
        self.host.vision.read.return_value = {"source": {"value": None}}
        out = await self.runner.manual(self.auto)
        self.assertEqual(out, {"errors": ["vision_read_unavailable"], "skipped": "conditions"})
        self.host.run.assert_not_awaited()

    async def test_rule_edited_during_a_read_does_not_run_stale_actions(self):
        self.add_gate(self.permit(spec()))
        entered, complete = asyncio.Event(), asyncio.Event()

        async def sample(*args, **kwargs):
            entered.set()
            await complete.wait()
            return {"source": {"value": 100}}

        self.host.vision.read.side_effect = sample
        self.runner.launch(self.auto)
        await asyncio.wait_for(entered.wait(), 2)
        self.host.deck = {"automations": [{**self.auto, "enabled": False}]}
        complete.set()
        await self.finish()
        self.host.run.assert_not_awaited()

    def test_reference_is_local_bounded_and_path_is_not_user_controlled(self):
        image = Image.new("RGB", (20, 20), "#101010")
        ImageDraw.Draw(image).rectangle((3, 5, 8, 15), fill="white")
        data = io.BytesIO()
        image.save(data, format="PNG")
        encoded = base64.b64encode(data.getvalue()).decode()
        folder = studio.reference_folder(self.host)
        name = _store_reference(folder, encoded)
        self.assertEqual(_store_reference(folder, encoded), name)
        self.assertEqual(list(folder.iterdir()), [folder / name])
        probe = spec()
        probe["spec"] = {"kind": "template", "region": [0, 0, .1, .1], "image": name}
        probe["comparison"] = {"op": "==", "value": True}
        result = self.permit(probe)
        self.assertEqual(result["spec"]["image"], name)
        self.assertTrue(studio.choice(True, result["comparison"]))
        probe["spec"]["image"] = "../secret.png"
        with self.assertRaises(ValueError):
            self.permit(probe)


if __name__ == "__main__":
    unittest.main()

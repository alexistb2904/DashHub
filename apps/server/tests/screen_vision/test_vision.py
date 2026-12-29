import asyncio
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import psutil
from PIL import Image, ImageDraw

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.screen_vision.packs import OCRPackRequired
from dashhub.screen_vision.service import PluginVision, VisionService, normalize_region, pixel_region, validate_regions
from dashhub.screen_vision import worker
from dashhub.screen_vision.worker import VisionWorker

BOX = [0, 0, .1, .1]
COLOR = {"red": {"kind": "color", "region": BOX, "rgb": [255, 0, 0]}}
OCR = {"score": {"kind": "digits", "region": BOX}}
FAKE_WORKER = """
import json
import sys
import time
from pathlib import Path
for msg in sys.stdin:
    if len(sys.argv) > 1:
        Path(sys.argv[1]).touch()
        time.sleep(2)
    request = json.loads(msg)
    readings = {name: {"value": 123, "confidence": .99} for name in request["regions"]}
    print(json.dumps({"result": readings}), flush=True)
"""


class VisionStdioTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_child_reuses_channel_after_capture_error_and_stops_on_eof(self):
        service = VisionService()
        code = f"import sys\nsys.path.insert(0, {str(SERVER)!r})\n" + """
from dashhub.screen_vision import worker
class Fixture:
    def read(self, monitor, specs):
        if monitor != 1:
            raise ValueError("fixture capture failed")
        return {key: {"value": True, "confidence": 1.0} for key in specs}
    def close(self):
        pass
worker.VisionWorker = Fixture
worker.run_stdio()
"""
        try:
            process = await service._start_stdio("_lite_subprocess", [sys.executable, "-c", code])
            async with asyncio.timeout(5):
                failed = await service._request_stdio(process, 2, COLOR)
                self.assertEqual(failed, {"error": "fixture capture failed"})
                passed = await service._request_stdio(process, 1, COLOR)
                self.assertEqual(passed, {"result": {"red": {"value": True, "confidence": 1.0}}})
                process.stdin.close()
                self.assertEqual(await process.wait(), 0)
        finally:
            await service.close()
        self.assertIsNone(service._lite_subprocess)
        self.assertEqual(process.returncode, 0)


class VisionTests(unittest.TestCase):
    def test_regions(self):
        self.assertEqual(pixel_region((.5, .25, .25, .5), 1920, 1080), (960,270,1440,810))
        self.assertEqual(pixel_region((1, 0, .000000001, .5), 20, 20), (19, 0, 20, 10))
        for value in [(0,0,0,1), (.9,0,.2,1), (float("nan"),0,1,1)]:
            with self.assertRaises(ValueError):
                normalize_region(value)

    def test_templates_cannot_escape_extension(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            plugin = root / "plugin"
            plugin.mkdir()
            (root / "outside.png").write_bytes(b"test")
            with self.assertRaises(ValueError):
                validate_regions({"x": {"kind":"template", "image":"../outside.png", "region":[0,0,1,1]}}, plugin)

    def test_color_fraction_not_average(self):
        worker = VisionWorker()
        image = Image.new("RGB", (10, 10), (0, 0, 255))
        ImageDraw.Draw(image).rectangle((0, 0, 1, 9), fill=(250, 5, 5))
        reading = worker.recognize(image, {"kind":"color","rgb":(255,0,0), "tolerance":5, "threshold":.15})
        self.assertEqual(reading, {"value": True, "confidence": .2})
        reading = worker.recognize(image, {"kind":"color","rgb":(128,0,128), "tolerance":5, "threshold":.1})
        self.assertEqual(reading, {"value": False, "confidence": 0.0})

    def test_gauge_directions_and_isolated_match(self):
        worker = VisionWorker()
        boxes = {"left-to-right": (0,0,5,9), "right-to-left": (4,0,9,9),
                 "top-to-bottom": (0,0,9,5), "bottom-to-top": (0,4,9,9)}
        for direction, box in boxes.items():
            with self.subTest(direction=direction):
                image = Image.new("RGB", (10, 10), "black")
                draw = ImageDraw.Draw(image)
                draw.rectangle(box, fill="red")
                draw.point((9,9), fill="red")
                result = worker.recognize(image, {"kind":"gauge","direction":direction,"rgb":(255,0,0),
                                                 "tolerance":0,"coverage":.5})
                self.assertEqual(result["value"], 60.0)
                self.assertGreaterEqual(result["confidence"], .6)

    def test_gauge_accepts_a_thin_border_not_a_disconnected_patch(self):
        worker = VisionWorker()
        spec = {"kind": "gauge", "direction": "left-to-right", "rgb": (255,0,0),
                "tolerance": 0, "coverage": .5}
        framed = Image.new("RGB", (101, 12), "black")
        ImageDraw.Draw(framed).rectangle((1, 0, 68, 11), fill="red")
        self.assertEqual(worker.recognize(framed, spec)["value"], 68.0)
        disconnected = Image.new("RGB", (101, 12), "black")
        ImageDraw.Draw(disconnected).rectangle((12, 0, 80, 11), fill="red")
        self.assertEqual(worker.recognize(disconnected, spec)["value"], 0.0)

    def test_color_calibration_samples_dominant_and_center(self):
        image = Image.new("RGB", (10, 10), (30, 40, 50))
        image.putpixel((5,5),(100,110,120))
        reading = VisionWorker().recognize(image, {"kind":"sample"})
        self.assertEqual(reading, {"value":[30,40,50], "confidence":.99, "center":[100,110,120]})

    def test_template_hit_miss_and_search_budget(self):
        worker = VisionWorker()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "icon.png"
            icon = Image.new("RGB",(15,15),"black")
            draw = ImageDraw.Draw(icon)
            draw.rectangle((7,3,8,11),fill="white")
            draw.rectangle((3,7,11,8),fill="white")
            icon.save(path)
            frame = Image.new("RGB",(80,80),"black")
            spec = {"kind":"template","image":str(path),"threshold":.95}
            self.assertFalse(worker.recognize(frame,spec)["value"])
            frame.paste(icon,(20,10))
            self.assertTrue(worker.recognize(frame,spec)["value"])
            with self.assertRaisesRegex(ValueError, "tighter region"):
                worker.recognize(Image.new("RGB",(200,200),"black"),spec)

    def test_invalid_signal_and_gauge_configuration(self):
        with self.assertRaises(ValueError):
            validate_regions({"a": {**COLOR["red"],"exit_threshold":.9}},None)
        with self.assertRaises(ValueError):
            validate_regions({"a": {**COLOR["red"],"hold_ms":-10}},None)
        with self.assertRaises(ValueError):
            validate_regions({"a": {**COLOR["red"],"kind":"gauge","direction":"wrong"}},None)
        with self.assertRaises(ValueError):
            validate_regions({"a": {**COLOR["red"],"kind":"gauge","coverage":float("nan")}},None)

    def test_hold_and_hysteresis_per_plugin(self):
        service = VisionService()
        regions = validate_regions({"red":{**COLOR["red"],"threshold":.8,"exit_threshold":.6,"hold_ms":200}},None)
        def state(score, elapsed, id="a"):
            return service._stabilize(id,1,regions,{"red":{"value":score>=.8,"confidence":score}},10+elapsed)["red"]["value"]
        self.assertFalse(state(.90, .0))
        self.assertFalse(state(.90, .1))
        self.assertTrue(state(.90, .21))
        self.assertFalse(state(.9, .22, id="b"))
        self.assertTrue(state(.70, .31))
        self.assertTrue(state(.55, .4))
        self.assertTrue(state(.62, .5))
        self.assertTrue(state(.55, .6))
        self.assertFalse(state(.55, .81))


class VisionLifecycleTests(unittest.IsolatedAsyncioTestCase):
    platform = "linux"

    def setUp(self):
        system = patch("dashhub.screen_vision.service.sys.platform", self.platform)
        system.start()
        self.addCleanup(system.stop)
        self.service = VisionService()
        self.addAsyncCleanup(self.service.close)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name)

    def plugin(self, name="test", capture=True, enabled=True):
        return SimpleNamespace(id=name, opt_in=True, config={"vision_capture": capture}, folder=None,
                               host=SimpleNamespace(enabled=lambda plugin: enabled, data=self.data, vision=self.service))

    def light_worker(self):
        """The light worker always answers, by its pipe or by its input and output, and the OCR one stays as it is."""
        start, request, answer = self.service._start_stdio, self.service._request_stdio, {"red":{"value":True}}

        async def start_stdio(attr, command, cwd=None):
            return await start(attr, command, cwd) if attr == "_ocr" else None

        async def request_stdio(process, monitor, specs):
            return await request(process, monitor, specs) if process else {"result": answer}

        return patch.multiple(self.service, _exchange=lambda _: answer, _start_stdio=start_stdio, _request_stdio=request_stdio)

    async def test_permission_and_lazy_worker(self):
        with patch("dashhub.screen_vision.packs.ocr_command") as pack:
            for plugin in (self.plugin(capture=False),self.plugin(enabled=False)):
                with self.assertRaises(PermissionError):
                    await self.service.read(plugin, OCR)
            pack.assert_not_called()
        self.assertIsNone(self.service._process)
        self.assertIsNone(self.service._ocr)

    async def test_missing_ocr_error_and_lite_never_asks_for_pack(self):
        with patch("dashhub.screen_vision.packs.ocr_command", side_effect=OCRPackRequired) as pack, \
                self.light_worker():
            await self.service.read(self.plugin(), COLOR)
            pack.assert_not_called()
            with self.assertRaises(OCRPackRequired) as exc:
                await self.service.read(self.plugin(), OCR)
            self.assertEqual(exc.exception.code,"ocr_pack_required")
        self.assertIsNone(self.service._ocr)

    async def test_ocr_process_reused_and_expires_while_lite_is_active(self):
        with patch("dashhub.screen_vision.packs.ocr_command", return_value=[sys.executable,"-u","-c",FAKE_WORKER]) as pack, \
                patch("dashhub.screen_vision.service.IDLE_SECONDS", .15), \
                self.light_worker():
            light, ocr = self.plugin("light"), self.plugin("ocr")
            await self.service.prepare_ocr(ocr)
            self.assertIsNone(self.service._ocr)
            result = await self.service.read(ocr, {**COLOR,**OCR},hz=20)
            self.assertEqual(result["score"]["value"],123)
            self.assertTrue(result["red"]["value"])
            process = self.service._ocr
            self.assertEqual((await self.service.read(ocr,OCR,hz=20))["score"]["value"],123)
            self.assertIs(process,self.service._ocr)
            self.assertEqual(pack.call_count, 2)
            for _ in range(10):
                if self.service._ocr is None:
                    break
                await asyncio.wait_for(self.service.read(light,COLOR,hz=20),5)
            await asyncio.wait_for(process.wait(),5)
            self.assertIsNone(self.service._ocr)

    async def test_slow_ocr_never_blocks_lite_and_cancellation_kills_it(self):
        path = self.data / "processing"
        with patch("dashhub.screen_vision.packs.ocr_command",return_value=[sys.executable,"-u","-c",FAKE_WORKER,str(path)]), \
                self.light_worker():
            reader = asyncio.create_task(self.service.read(self.plugin("ocr"),OCR,hz=20))
            self.addAsyncCleanup(self._cancel_and_join, reader)
            for _ in range(500):
                if path.exists():
                    break
                await asyncio.sleep(.02)
            self.assertTrue(path.exists())
            process = self.service._ocr
            out = await asyncio.wait_for(self.service.read(self.plugin("light"),COLOR,hz=20),.5)
            self.assertTrue(out["red"]["value"])
            self.assertFalse(reader.done())
            reader.cancel()
            await asyncio.sleep(0)
            reader.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await asyncio.wait_for(reader,2)
            self.assertIsNone(self.service._ocr)
            self.assertIsNotNone(process.returncode)

    async def test_unexpected_oversized_ocr_response_is_reaped(self):
        code = ("import sys,time; input(); "
                "sys.stdout.buffer.write(b'x'*(256*1024)); sys.stdout.flush(); time.sleep(5)")
        with patch("dashhub.screen_vision.packs.ocr_command", return_value=[sys.executable,"-u","-c",code]):
            with self.assertRaises(ValueError):
                await asyncio.wait_for(self.service.read(self.plugin("ocr"),OCR,hz=20),2)
        self.assertIsNone(self.service._ocr)

    @staticmethod
    async def _cancel_and_join(task):
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)

    async def test_cooldown_does_not_block_another_extension(self):
        slow, fast = self.plugin("slow"), self.plugin("fast")
        with self.light_worker():
            await self.service.read(slow,COLOR,hz=1)
            queued = asyncio.create_task(self.service.read(slow,COLOR,hz=1))
            try:
                await asyncio.sleep(0)
                result = await asyncio.wait_for(self.service.read(fast,COLOR,hz=20),timeout=.5)
                self.assertTrue(result["red"]["value"])
                self.assertFalse(queued.done())
            finally:
                await self._cancel_and_join(queued)

    async def test_macos_previews_in_the_process_that_reads(self):
        """macOS lets one living process per program capture the screen: the server must never be a second one."""
        asked = []
        with (patch("dashhub.screen_vision.service.sys.platform", "darwin"), patch("dashhub.screen_vision.service.IDLE_SECONDS", .01),
              patch("dashhub.screen_vision.worker.image_preview", side_effect=AssertionError("captured in the server")),
              patch.object(self.service, "_exchange", side_effect=lambda request: asked.append(request) or {"width": 1}),
              patch.object(self.service, "_dispose") as dispose):
            self.assertEqual(await self.service.preview(2), {"width": 1})
            self.assertEqual(asked, [(2, None)])
            await asyncio.sleep(.1)
            dispose.assert_called()

    async def test_worker_answers_a_preview_and_then_a_reading(self):
        requests, sent = [(1, None), (1, {"red": {}})], []
        pipe = SimpleNamespace(recv=lambda: requests.pop(0) if requests else (_ for _ in ()).throw(EOFError), send=sent.append, close=lambda: None)
        engine = SimpleNamespace(read=lambda monitor, specs: {"red": True}, close=lambda: None)
        with patch.object(worker, "image_preview", return_value={"width": 1}), patch.object(worker, "VisionWorker", return_value=engine):
            await asyncio.to_thread(worker.run, pipe)
        self.assertEqual([m for m in sent if "stage" not in m], [{"result": {"width": 1}}, {"result": {"red": True}}])

    async def test_repeated_cancellation_keeps_pipe_serialized(self):
        started, second, release = asyncio.Event(), asyncio.Event(), threading.Event()
        loop = asyncio.get_running_loop()
        calls = 0

        def exchange(_):
            nonlocal calls
            calls += 1
            if calls == 1:
                loop.call_soon_threadsafe(started.set)
                release.wait(5)
            else:
                loop.call_soon_threadsafe(second.set)
            return {}

        with patch("dashhub.screen_vision.service.sys.platform", "darwin"), patch.object(self.service, "_exchange", side_effect=exchange):
            a = asyncio.create_task(self.service.read(self.plugin("first"),COLOR))
            b = None
            try:
                await asyncio.wait_for(started.wait(),timeout=10)
                a.cancel()
                await asyncio.sleep(0)
                a.cancel()
                b = asyncio.create_task(self.service.read(self.plugin("next"),COLOR))
                with self.assertRaises(asyncio.TimeoutError):
                    await asyncio.wait_for(second.wait(),timeout=.1)
            finally:
                release.set()
                results = await asyncio.gather(a,*([b] if b else []),return_exceptions=True)
            self.assertIsInstance(results[0],asyncio.CancelledError)
            self.assertTrue(second.is_set())

    async def test_cancelled_read_ends_its_worker_and_the_next_one_starts_another(self):
        path, start = self.data / "processing", self.service._start_stdio

        async def fake(attr, command, cwd=None):
            return await start(attr, [sys.executable, "-u", "-c", FAKE_WORKER, *([] if path.exists() else [str(path)])], cwd)

        with patch("dashhub.screen_vision.service.sys.platform", "linux"), patch.object(self.service, "_start_stdio", fake):
            reader = asyncio.create_task(self.service.read(self.plugin("first"), COLOR))
            self.addAsyncCleanup(self._cancel_and_join, reader)
            for _ in range(500):
                if path.exists():
                    break
                await asyncio.sleep(.02)
            process = self.service._lite_subprocess
            reader.cancel()
            await asyncio.sleep(0)
            reader.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await asyncio.wait_for(reader, 2)
            self.assertIsNotNone(process.returncode)
            result = await asyncio.wait_for(self.service.read(self.plugin("next"), COLOR), 5)
            self.assertEqual(result["red"]["value"], 123)

    @unittest.skipUnless(sys.platform.startswith("linux"), "the real worker of Linux")
    async def test_real_worker_starts_from_any_folder_and_leaves_no_process(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.data)
        with patch("dashhub.screen_vision.service.sys.platform", "linux"), patch("dashhub.screen_vision.service.IDLE_SECONDS", .15):
            try:
                self.assertIn("red", await self.service.read(self.plugin(), COLOR))
            except RuntimeError as error:
                # Without a screen, the worker itself says so.
                self.assertNotIn("closed without a response", str(error))
            worker = self.service._lite_subprocess
            self.assertEqual([p.pid for p in psutil.Process().children()], [worker.pid])
            await asyncio.wait_for(worker.wait(), 5)
            self.assertEqual(psutil.Process().children(), [])

    async def test_wayland_rejected_before_fetch_or_worker(self):
        with patch("dashhub.screen_vision.service.sys.platform","linux"), patch.dict("os.environ",{"XDG_SESSION_TYPE":"wayland"}):
            with patch("dashhub.screen_vision.packs.ocr_command") as pack:
                with self.assertRaisesRegex(RuntimeError,"Wayland.*PipeWire"):
                    await self.service.read(self.plugin(),OCR)
                pack.assert_not_called()
        self.assertIsNone(self.service._process)
        self.assertIsNone(self.service._ocr)

    async def test_watch_value_only_ignores_confidence_noise(self):
        vision = PluginVision(self.plugin())
        states = [{"red":{"value":True,"confidence":.86}},
                  {"red":{"value":True,"confidence":.90}},
                  {"red":{"value":False,"confidence":.0}}]
        with patch.object(vision,"read",new_callable=AsyncMock,side_effect=states):
            watch = vision.watch(COLOR,value_only=True)
            self.assertEqual(await anext(watch),states[0])
            self.assertEqual(await anext(watch),states[2])
            await watch.aclose()


class VisionPipeLifecycleTests(VisionLifecycleTests):
    """macOS, and Windows from the sources, still reach the light worker by a pipe of multiprocessing."""
    platform = "darwin"


if __name__ == "__main__":
    unittest.main()

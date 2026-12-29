"""Private, local OCR subprocess for DashHub. Its stdin/stdout carry only JSON lines."""
import json
import math
import os
from collections import OrderedDict
from contextlib import redirect_stdout, suppress
from pathlib import Path
import re
import sys

if not getattr(sys, "frozen", False):
    # Developer entry point, invoked directly from the monorepo. The packaged
    # worker gets this same module at build time through its PyInstaller spec.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps" / "server"))
from dashhub.screen_vision.display import DisplayCapture, enforce_expected_aspect

MAX_LINE = 64 * 1024
MAX_PIXELS = 2_000_000
CACHE_LIMIT = 48


def region_box(region, width, height):
    if not isinstance(region, (list, tuple)) or len(region) != 4:
        raise ValueError("Vision region must contain four numbers")
    x, y, w, h = map(float, region)
    if not all(map(math.isfinite, (x, y, w, h))) or min(x, y) < 0 or min(w, h) <= 0 or x + w > 1.00000001 or y + h > 1.00000001:
        raise ValueError("Vision region is outside the source")
    left, top = int(x * width), int(y * height)
    right = min(width, max(left + 1, math.ceil((x + w) * width)))
    bottom = min(height, max(top + 1, math.ceil((y + h) * height)))
    if (right-left)*(bottom-top) > MAX_PIXELS:
        raise ValueError("Vision region exceeds the two-megapixel budget")
    return left, top, right, bottom


class OCR:
    def __init__(self):
        # Set before native libraries initialize. OCR remains strictly local.
        for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
            os.environ[var] = "1"
        os.environ["ORT_DISABLE_TELEMETRY"] = "1"
        import cv2
        import numpy as np
        import rapidocr_onnxruntime
        cv2.setNumThreads(1)
        cv2.ocl.setUseOpenCL(False)
        models = Path(rapidocr_onnxruntime.__file__).parent / "models"
        paths = {kind + "_model_path": str(next(models.glob(f"*_{kind}_*.onnx")))
                 for kind in ("det", "rec", "cls")}
        self.engine = rapidocr_onnxruntime.RapidOCR(**paths, intra_op_num_threads=1,
                                                     inter_op_num_threads=1)
        # RapidOCR 1.4.4 otherwise enlarges the short side of small HUD crops to 736 px.
        self.engine.text_det.limit_type = "max"
        self.cv, self.np = cv2, np
        self.display = DisplayCapture()
        self.cache = OrderedDict()

    def recognize(self, image, kind, threshold, detect):
        if image.shape[0] < 32:
            scale = 32 / image.shape[0]
            image = self.cv.resize(image, None, fx=scale, fy=scale, interpolation=self.cv.INTER_CUBIC)
        result, _ = self.engine(image, use_det=detect, use_cls=False, use_rec=True)
        if not result:
            return {"value": None, "confidence": 0.0}
        pairs = [(row[-2], float(row[-1])) for row in result]
        text = " ".join(str(t) for t, _ in pairs).strip()
        if any(not math.isfinite(score) for _, score in pairs):
            return {"value": None, "confidence": 0.0}
        confidence = min(s for _, s in pairs)
        value = text if text and confidence >= threshold else None
        if kind == "digits":
            value = int(text) if value is not None and re.fullmatch(r"[0-9]{1,9}", text) else None
        return {"value": value, "confidence": confidence}

    def read(self, monitor, regions):
        if type(monitor) is not int or not 1 <= monitor <= 32:
            raise ValueError("monitor must be a physical monitor index (1..32)")
        if not isinstance(regions, dict) or not 1 <= len(regions) <= 8:
            raise ValueError("provide between 1 and 8 named regions")
        return self.display.read(monitor, lambda capture, display, generation:
                                 self._read_regions(capture, display, generation, regions))

    def _read_regions(self, capture, display, generation, regions):
        enforce_expected_aspect(display, regions)
        frames, results = {}, {}
        screen = (display["left"], display["top"], display["width"], display["height"])
        for name, spec in regions.items():
            kind = spec["kind"]
            threshold = float(spec["threshold"])
            detect = bool(spec.get("detect", False))
            if kind not in ("ocr", "digits") or not 0 <= threshold <= 1:
                raise ValueError("invalid OCR mode or threshold")
            box = region_box(spec["region"], display["width"], display["height"])
            left, top, right, bottom = box
            if box not in frames:
                shot = capture.grab({"left": display["left"]+left, "top": display["top"]+top,
                                     "width": right-left, "height": bottom-top})
                frames[box] = self.cv.cvtColor(self.np.asarray(shot), self.cv.COLOR_BGRA2BGR)
            image = frames[box]
            key = (generation, screen, box, kind, threshold, detect)
            cached = self.cache.get(key)
            if cached is not None and self.np.array_equal(image, cached[0]):
                result = cached[1]
                self.cache.move_to_end(key)
            else:
                result = self.recognize(image, kind, threshold, detect)
                if image.nbytes <= 600_000:
                    self.cache[key] = (image, result)
                    self.cache.move_to_end(key)
                    if len(self.cache) > CACHE_LIMIT:
                        self.cache.popitem(last=False)
            results[name] = result
        return results

    def close(self):
        self.display.close()


def serve(stdin, stdout):
    engine = None
    with suppress(Exception):
        import psutil
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if sys.platform == "win32" else 5)
    try:
        while line := stdin.readline(MAX_LINE + 1):
            if len(line) > MAX_LINE or not line.endswith(b"\n"):
                break
            try:
                request = json.loads(line)
                with redirect_stdout(sys.stderr):
                    if engine is None:
                        engine = OCR()
                    result = engine.read(request["monitor"], request["regions"])
                reply = {"result": result}
            except Exception as exc:
                reply = {"error": str(exc) or type(exc).__name__}
            payload = (json.dumps(reply, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n").encode("utf-8")
            if len(payload) > MAX_LINE:
                payload = b'{"error":"OCR response exceeds the output limit"}\n'
            stdout.write(payload)
            stdout.flush()
    finally:
        if engine is not None:
            engine.close()


def self_test():
    from PIL import Image, ImageDraw, ImageFont
    with redirect_stdout(sys.stderr):
        ocr = OCR()
        try:
            image = Image.new("RGB", (200, 80), "white")
            ImageDraw.Draw(image).text((12, 8), "123", fill="black", font=ImageFont.load_default(size=48))
            result = ocr.recognize(ocr.np.asarray(image), "digits", .5, False)
            if result["value"] != 123:
                raise AssertionError(f"Native OCR smoke returned {result!r}")
            print(f"Native OCR smoke: {result!r}", file=sys.stderr)

            hud = Image.new("RGB", (320, 128), "#182131")
            draw = ImageDraw.Draw(hud)
            font = ImageFont.load_default(size=34)
            draw.text((12, 4), "READY", fill="white", font=font)
            draw.text((12, 58), "RELOAD", fill="white", font=font)
            detector = ocr.engine.text_det
            infer = detector.infer

            def check_size(image):
                if image.shape[-2:] != (128, 320):
                    raise AssertionError(f"Unexpected detector input size: {image.shape[-2:]}")
                return infer(image)

            detector.infer = check_size
            result = ocr.recognize(ocr.np.asarray(hud), "ocr", .5, True)
            if result["value"] != "READY RELOAD":
                raise AssertionError(f"Native OCR detection smoke returned {result!r}")
            print(f"Native OCR detection smoke: {result!r}", file=sys.stderr)
        finally:
            ocr.close()


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        self_test()
    elif not sys.argv[1:]:
        serve(sys.stdin.buffer, sys.stdout.buffer)
    else:
        sys.exit("Unknown OCR worker arguments")

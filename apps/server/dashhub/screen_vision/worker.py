"""Small, capture-only process: Pillow/MSS handle pixels locally, without OCR libraries."""
import base64
import io
import json
import math
import sys
from collections import OrderedDict
from contextlib import suppress
from functools import lru_cache

from PIL import Image, ImageChops

from .aspect import format_aspect
from .display import DisplayCapture, enforce_expected_aspect
from .service import check_capture_backend, pixel_region

CACHE_LIMIT = 48
TEMPLATE_POSITIONS = 16_384


@lru_cache(maxsize=256)
def _color_lut(component, tolerance):
    return [255 if abs(value - component) <= tolerance else 0 for value in range(256)]


def _color_mask(image, rgb, tolerance):
    red, green, blue = (band.point(_color_lut(value, tolerance)) for band, value in zip(image.split(), rgb))
    return ImageChops.darker(red, ImageChops.darker(green, blue))


def _sample(image):
    # Bound the CPU/allocations even when a user calibrates a large region. Choose
    # a color from the dominant 16×16×16 bucket, not a mean across unrelated colors.
    raw = image.resize((min(64, image.width), min(64, image.height)), Image.Resampling.NEAREST).tobytes()
    counts = {}
    for red, green, blue in zip(raw[0::3], raw[1::3], raw[2::3]):
        key = (red >> 4, green >> 4, blue >> 4)
        count = counts.setdefault(key, [0, 0, 0, 0])
        count[0] += 1
        count[1] += red
        count[2] += green
        count[3] += blue
    count, red, green, blue = max(counts.values(), key=lambda item: item[0])
    return {"value": [round(red / count), round(green / count), round(blue / count)],
            "confidence": count / (len(raw) / 3),
            "center": list(image.getpixel((image.width // 2, image.height // 2)))}


def _gauge(mask, spec, fraction):
    direction = spec["direction"]
    vertical = direction in ("top-to-bottom", "bottom-to-top")
    length = mask.height if vertical else mask.width
    axis = mask.resize((1, length) if vertical else (length, 1), Image.Resampling.BOX).tobytes()
    if direction in ("right-to-left", "bottom-to-top"):
        axis = axis[::-1]
    cutoff = math.ceil(spec["coverage"] * 255)
    # Permit the thin border left by a hand-drawn crop, not an isolated colored
    # patch later in the track. The tolerance is bounded at three pixels.
    padding = min(3, length // 50)
    start = next((idx for idx in range(padding + 1) if axis[idx] >= cutoff), None)
    if start is None:
        return {"value": 0.0, "confidence": fraction}
    end = next((idx for idx in range(start, length) if axis[idx] < cutoff), length)
    return {"value": round(100 * (end - start) / (length - start), 1), "confidence": fraction}


def _template(path):
    with Image.open(path) as source:
        if source.width * source.height > 1_000_000:
            raise ValueError("template dimensions exceed budget")
        image = source.convert("L")
    data = image.tobytes()
    low, high = min(data), max(data)
    if high - low < 2:
        raise ValueError("uniform templates are unsupported; use color recognition")
    low_i, high_i = data.index(low), data.index(high)
    low = (low_i % image.width, low_i // image.width)
    high = (high_i % image.width, high_i // image.width)
    xs = {int(i * (image.width - 1) / 7 + .5) for i in range(8)}
    ys = {int(i * (image.height - 1) / 7 + .5) for i in range(8)}
    coords = sorted({(x, y) for y in ys for x in xs} | {low, high})
    values = [image.getpixel(p) for p in coords]
    mean = sum(values) / len(values)
    centered = [value - mean for value in values]
    scale = math.sqrt(sum(x * x for x in centered))
    return image.size, coords, [x / scale for x in centered], low, high


def _template_score(image, template):
    (w, h), coords, reference, low, high = template
    width, height = image.size
    nx, ny = width - w + 1, height - h + 1
    if nx <= 0 or ny <= 0:
        return 0.0
    if nx * ny > TEMPLATE_POSITIONS:
        raise ValueError("Vision icon search is too large; use a tighter region around the icon")
    frame = image.convert("L").tobytes()
    offsets = [y * width + x for x, y in coords]
    low_i, high_i = low[1] * width + low[0], high[1] * width + high[0]
    n = len(offsets)
    best = 0.0
    for y in range(ny):
        for start in range(y * width, y * width + nx):
            if frame[start + high_i] - frame[start + low_i] < 2:
                continue
            values = [frame[start + offset] for offset in offsets]
            total = sum(values)
            variance = sum(value * value for value in values) - total * total / n
            if variance <= 0:
                continue
            score = sum(value * weight for value, weight in zip(values, reference)) / math.sqrt(variance)
            if score >= 1.0 - 1e-10:
                return 1.0
            best = max(best, score)
    return best


class VisionWorker:
    def __init__(self):
        self.display = DisplayCapture()
        self.cache = OrderedDict()
        self.templates = OrderedDict()

    def read(self, monitor, specs):
        return self.display.read(monitor, lambda capture, display, generation:
                                 self._read_regions(capture, display, generation, specs))

    def _read_regions(self, capture, display, generation, specs):
        enforce_expected_aspect(display, specs)
        frames = {}
        results = {}
        screen = tuple(display[key] for key in ("left", "top", "width", "height"))
        for name, spec in specs.items():
            box = pixel_region(spec["region"], display["width"], display["height"])
            left, top, right, bottom = box
            if (right-left)*(bottom-top) > 2_000_000:
                raise ValueError("Vision region exceeds the two-megapixel budget")
            if box not in frames:
                shot = capture.grab({"left": display["left"]+left, "top": display["top"]+top,
                                     "width": right-left, "height": bottom-top})
                frames[box] = (shot.size, shot.bgra)
            size, bgra = frames[box]
            key = (generation, screen, box, repr(spec))
            cached = self.cache.get(key)
            if cached is not None and bgra == cached[0]:
                result = cached[1]
                self.cache.move_to_end(key)
            else:
                result = self.recognize(Image.frombytes("RGB", size, bgra, "raw", "BGRX"), spec)
                # Retain only small ROI buffers, never full frames or video.
                if len(bgra) <= 800_000:
                    self.cache[key] = (bgra, result)
                    self.cache.move_to_end(key)
                    if len(self.cache) > CACHE_LIMIT:
                        self.cache.popitem(last=False)
            results[name] = result
        return results

    def recognize(self, image, spec):
        kind = spec["kind"]
        if kind in ("color", "gauge"):
            mask = _color_mask(image, spec["rgb"], spec["tolerance"])
            fraction = mask.histogram()[255] / (image.width * image.height)
            if kind == "gauge":
                return _gauge(mask, spec, fraction)
            return {"value": fraction >= spec["threshold"], "confidence": fraction}
        if kind == "sample":
            return _sample(image)
        if kind == "template":
            path = spec["image"]
            template = self.templates.get(path)
            if template is None:
                self.templates[path] = template = _template(path)
                if len(self.templates) > 24:
                    self.templates.popitem(last=False)
            else:
                self.templates.move_to_end(path)
            score = _template_score(image, template)
            return {"value": score >= spec["threshold"], "confidence": score}
        raise ValueError("unsupported lightweight Vision kind")

    def close(self):
        self.display.close()


def image_preview(monitor):
    """Single low-resolution frame, never written to disk."""
    check_capture_backend()
    if sys.platform == "darwin":
        from Quartz import CGPreflightScreenCaptureAccess
        if not CGPreflightScreenCaptureAccess():
            raise PermissionError("Grant DashHub Screen Recording in macOS System Settings")
    import mss
    with mss.MSS() as cap:
        if monitor >= len(cap.monitors):
            raise ValueError("Selected display is unavailable")
        display = cap.monitors[monitor]
        width, height = display["width"], display["height"]
        if width * height > 35_000_000:
            raise ValueError("Display is too large to preview")
        shot = cap.grab(display)
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
    img.thumbnail((960, 600), Image.Resampling.BILINEAR)
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=78)
    encoded = base64.b64encode(out.getvalue()).decode("ascii")
    return {"image": "data:image/jpeg;base64," + encoded, "width": width, "height": height,
            "aspect": format_aspect(width, height)}


def run(pipe):
    engine = None
    try:
        pipe.send({"stage": "started"})
        # Lower priority when possible; the game and main server retain priority.
        with suppress(Exception):
            import psutil
            psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if sys.platform == "win32" else 5)
        while True:
            try:
                monitor, specs = pipe.recv()
            except EOFError:
                break
            try:
                if specs is None:
                    pipe.send({"stage": "capture"})
                    pipe.send({"result": image_preview(monitor)})
                    continue
                if engine is None:
                    pipe.send({"stage": "capture"})
                    engine = VisionWorker()
                pipe.send({"result": engine.read(monitor, specs)})
            except Exception as exc:
                pipe.send({"error": str(exc) or type(exc).__name__})
    finally:
        if engine is not None:
            engine.close()
        pipe.close()


def run_stdio():
    class Stdio:
        def recv(self):
            raw = sys.stdin.buffer.readline(64 * 1024 + 1)
            if not raw:
                raise EOFError
            if len(raw) > 64 * 1024 or not raw.endswith(b"\n"):
                raise ValueError("invalid Vision request length")
            message = json.loads(raw)
            return message["monitor"], message["regions"]

        def send(self, message):
            if "stage" not in message:
                sys.stdout.buffer.write(json.dumps(message, allow_nan=False).encode("utf-8") + b"\n")
                sys.stdout.buffer.flush()

        def close(self):
            pass

    run(Stdio())

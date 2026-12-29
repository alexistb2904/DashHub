"""Local, opt-in vision service. No frame is sent over the network."""
import asyncio
import json
import math
import os
import subprocess
import sys
import time
from collections import OrderedDict
from contextlib import suppress
from pathlib import Path

from .aspect import aspect_key

MAX_REGIONS = 8
MAX_HZ = 20
IDLE_SECONDS = 12
TIMEOUT = 25
OCR_KINDS = frozenset(("ocr", "digits"))
DIRECTIONS = ("left-to-right", "right-to-left", "top-to-bottom", "bottom-to-top")
OCR_REPLY_LIMIT = 64 * 1024



def check_capture_backend():
    # Reject unsupported sessions before a worker or a model download is needed.
    if sys.platform.startswith("linux") and (
        os.environ.get("XDG_SESSION_TYPE") == "wayland" or
        (os.environ.get("WAYLAND_DISPLAY") and os.environ.get("XDG_SESSION_TYPE") != "x11")
    ):
        raise RuntimeError("Wayland capture requires a PipeWire portal backend (not yet implemented)")


def normalize_region(region):
    if not isinstance(region, (list, tuple)) or len(region) != 4:
        raise ValueError("region must be (x, y, width, height), normalized to the source")
    x, y, w, h = map(float, region)
    if not all(math.isfinite(v) for v in (x, y, w, h)):
        raise ValueError("region must be finite")
    if min(x, y) < 0 or min(w, h) <= 0 or x + w > 1.00000001 or y + h > 1.00000001:
        raise ValueError("region is outside the source")
    return x, y, w, h


def pixel_region(region, width, height):
    x, y, w, h = normalize_region(region)
    left, top = min(width - 1, int(x * width)), min(height - 1, int(y * height))
    right = min(width, max(left + 1, math.ceil((x + w) * width)))
    bottom = min(height, max(top + 1, math.ceil((y + h) * height)))
    return left, top, right, bottom


def validate_regions(regions, folder):
    if not isinstance(regions, dict) or not 1 <= len(regions) <= MAX_REGIONS:
        raise ValueError("provide between 1 and 8 named regions")
    result = {}
    for key, spec in regions.items():
        if not isinstance(key, str) or not key or len(key) > 80:
            raise ValueError("invalid region name")
        if not isinstance(spec, dict):
            raise ValueError("invalid Vision region specification")
        kind = spec.get("kind", "ocr")
        if kind not in ("ocr", "digits", "template", "color", "gauge", "sample"):
            raise ValueError("unknown vision recognition kind")
        threshold = float(spec.get("threshold", .85))
        if not 0 <= threshold <= 1:
            raise ValueError("threshold must be between zero and one")
        item = {"region": normalize_region(spec["region"]), "kind": kind,
                "threshold": threshold, "detect": bool(spec.get("detect", False))}
        expected_aspect = aspect_key(spec.get("expected_aspect"))
        if expected_aspect is not None:
            item["expected_aspect"] = expected_aspect
        if kind == "template":
            if folder is None:
                raise ValueError("template must belong to an extension")
            root = folder.resolve()
            path = (root / spec["image"]).resolve()
            if root not in path.parents or path.suffix.lower() not in (".png", ".jpg", ".jpeg") or not path.is_file():
                raise ValueError("invalid template image")
            if path.stat().st_size > 2_000_000:
                raise ValueError("template file too large")
            item["image"] = str(path)
        if kind in ("color", "gauge"):
            rgb = spec["rgb"]
            if not isinstance(rgb, (list, tuple)) or len(rgb) != 3 or any(type(v) is not int or not 0 <= v <= 255 for v in rgb):
                raise ValueError("expected an RGB triplet")
            tolerance = int(spec.get("tolerance", 20))
            if not 0 <= tolerance <= 255:
                raise ValueError("invalid color tolerance")
            item.update(rgb=tuple(rgb), tolerance=tolerance)
        if kind == "gauge":
            direction = spec.get("direction", "left-to-right")
            coverage = float(spec.get("coverage", .5))
            if direction not in DIRECTIONS or not 0 < coverage <= 1:
                raise ValueError("invalid Vision gauge direction or axis coverage")
            item.update(direction=direction, coverage=coverage)
        if kind in ("color", "template"):
            hold = float(spec.get("hold_ms", 0))
            exit_threshold = float(spec.get("exit_threshold", threshold))
            if not 0 <= hold <= 60_000 or not 0 <= exit_threshold <= threshold:
                raise ValueError("invalid hold_ms or exit_threshold for Vision signal")
            if hold or exit_threshold != threshold:
                item.update(hold_ms=hold, exit_threshold=exit_threshold)
        result[key] = item
    return result


class VisionService:
    def __init__(self):
        self._lock = asyncio.Lock()
        self._process = self._pipe = self._idle = None
        self._lite_subprocess = None
        self._last = {}
        self._closed = False
        self._gates = {}
        self._signals = OrderedDict()
        self._ocr_lock = asyncio.Lock()
        self._ocr = self._ocr_idle = None

    def _open(self):
        if self._process is not None and self._process.is_alive():
            return
        self._dispose()
        import multiprocessing as mp

        from .worker import run

        ctx = mp.get_context("spawn")
        parent, child = ctx.Pipe()
        proc = ctx.Process(target=run, args=(child,), daemon=True, name="dashhub-vision")
        try:
            proc.start()
        except BaseException:
            parent.close()
            child.close()
            raise
        child.close()
        self._pipe, self._process = parent, proc

    def _dispose(self):
        pipe, proc = self._pipe, self._process
        self._pipe = self._process = None
        if pipe is not None:
            with suppress(OSError, EOFError):
                pipe.close()
        if proc is not None:
            proc.join(.2)
            if proc.is_alive():
                proc.terminate()
                proc.join(1)
            if proc.is_alive():
                proc.kill()
                proc.join(1)
            if not proc.is_alive():
                proc.close()

    def _exchange(self, request):
        self._open()
        try:
            self._pipe.send(request)
            deadline = time.monotonic() + TIMEOUT
            stage = "waiting for a reply"
            while True:
                if not self._pipe.poll(max(0, deadline - time.monotonic())):
                    status = "running" if self._process.is_alive() else "stopped"
                    raise TimeoutError(f"Vision worker timed out ({stage}; process {status})")
                response = self._pipe.recv()
                if response == {"stage": "started"}:
                    stage = "worker entered"
                elif response == {"stage": "capture"}:
                    stage = "initial screen capture"
                else:
                    break
        except (OSError, EOFError, TimeoutError):
            self._dispose()
            raise
        if "error" in response:
            raise RuntimeError(response["error"])
        return response["result"]

    async def _expire(self):
        await asyncio.sleep(IDLE_SECONDS)
        async with self._lock:
            self._idle = None
            await asyncio.to_thread(self._dispose)
            await self._dispose_stdio("_lite_subprocess")

    def _cancel_idle(self):
        if self._idle is not None:
            self._idle.cancel()
            self._idle = None

    async def prepare_ocr(self, plugin):
        """Check that the optional pack is ready. This API never installs it."""
        self._assert_open(plugin)
        check_capture_backend()
        from .packs import ocr_command
        await asyncio.to_thread(ocr_command, plugin.host.data)
        self._assert_open(plugin)

    def _assert_open(self, plugin):
        if self._closed:
            raise RuntimeError("Vision service is closed")
        self._authorize(plugin)

    async def read(self, plugin, regions, monitor=1, hz=5):
        self._assert_open(plugin)
        specs = validate_regions(regions, plugin.folder)
        if type(monitor) is not int or not 1 <= monitor <= 32:
            raise ValueError("monitor must be a physical monitor index (1..32)")
        hz = float(hz)
        if not math.isfinite(hz) or not 0 < hz <= MAX_HZ:
            raise ValueError("frequency must be between 0 and 20 Hz")
        check_capture_backend()
        # A slow OCR request must never occupy the lightweight worker's lock.
        lite = {name: spec for name, spec in specs.items() if spec["kind"] not in OCR_KINDS}
        ocr = {name: spec for name, spec in specs.items() if spec["kind"] in OCR_KINDS}
        gate = self._gates.get(plugin.id)
        if gate is None:
            self._gates[plugin.id] = gate = [asyncio.Lock(), 0]
        gate[1] += 1
        try:
            async with gate[0]:
                now = time.monotonic()
                delay = 1 / hz - (now - self._last.get(plugin.id, -100))
                if delay > 0:
                    await asyncio.sleep(delay)
                self._assert_open(plugin)
                self._last[plugin.id] = time.monotonic()
                result = await self._read_lite(plugin, monitor, lite) if lite else {}
                if ocr:
                    result = {**result, **await self._read_ocr(plugin, monitor, ocr)}
                self._assert_open(plugin)
                return self._stabilize(plugin.id, monitor, specs, result, time.monotonic())
        finally:
            gate[1] -= 1
            if not gate[1]:
                del self._gates[plugin.id]
                if len(self._last) > 256:
                    before = time.monotonic() - IDLE_SECONDS
                    self._last = {key: value for key, value in self._last.items() if value >= before}

    def _stabilize(self, plugin_id, monitor, specs, result, now):
        for name, reading in result.items():
            spec = specs[name]
            if "hold_ms" not in spec:
                continue
            key = (plugin_id, monitor, name)
            signature = repr(spec)
            prev = self._signals.get(key)
            state, since = False, None
            if prev and prev[0] == signature and now - prev[3] < IDLE_SECONDS:
                _, state, since, _ = prev
            threshold = spec["exit_threshold"] if state else spec["threshold"]
            current = reading["confidence"] >= threshold
            if current == state:
                since = None
            elif not spec["hold_ms"] or (since is not None and (now - since) * 1000 >= spec["hold_ms"]):
                state, since = current, None
            elif since is None:
                since = now
            self._signals[key] = (signature, state, since, now)
            self._signals.move_to_end(key)
            if len(self._signals) > 256:
                self._signals.popitem(last=False)
            result[name] = {**reading, "value": state}
        return result

    async def _read_lite(self, plugin, monitor, specs):
        async with self._lock:
            self._assert_open(plugin)
            self._cancel_idle()
            frozen = getattr(sys, "frozen", False)
            # shortcut: macOS keeps multiprocessing until a Mac shows that the permission to record the screen covers this process too.
            if sys.platform.startswith("linux") or (sys.platform == "win32" and frozen):
                command = [sys.executable] if frozen else [sys.executable, "-m", "dashhub"]
                try:
                    async with asyncio.timeout(TIMEOUT):
                        process = await self._start_stdio("_lite_subprocess", [*command, "--vision-worker"],
                                                            None if frozen else Path(__file__).resolve().parents[2])
                        response = await self._request_stdio(process, monitor, specs)
                except BaseException as exc:
                    await self._drain(asyncio.create_task(self._dispose_stdio("_lite_subprocess")))
                    if isinstance(exc, TimeoutError):
                        raise TimeoutError("Vision worker timed out") from None
                    raise
                finally:
                    if self._lite_subprocess is not None:
                        self._idle = asyncio.create_task(self._expire())
                if isinstance(response.get("error"), str):
                    raise RuntimeError(response["error"][:1024])
                readings = response.get("result")
                if not isinstance(readings, dict) or set(readings) != set(specs):
                    raise ValueError("invalid Vision worker result")
                return readings
            return await self._ask_child(monitor, specs)

    async def _ask_child(self, monitor, specs):
        task = asyncio.create_task(asyncio.to_thread(self._exchange, (monitor, specs)))
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            # The underlying thread still owns the pipe, even after repeated cancellation.
            await self._drain(task)
            raise
        finally:
            self._idle = asyncio.create_task(self._expire())

    async def preview(self, monitor):
        if sys.platform != "darwin":
            from .worker import image_preview
            return await asyncio.to_thread(image_preview, monitor)
        # macOS serves one living process per program: a server that captured the screen itself would block its worker.
        async with self._lock:
            if self._closed:
                raise RuntimeError("Vision service is closed")
            self._cancel_idle()
            return await self._ask_child(monitor, None)

    @staticmethod
    async def _drain(task):
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                continue
            except Exception:
                break
        if not task.cancelled():
            task.exception()

    async def _start_ocr(self, data):
        if self._ocr is not None:
            if self._ocr.returncode is None:
                return self._ocr
            self._ocr = None
        from .packs import ocr_command
        command = await asyncio.to_thread(ocr_command, data)
        return await self._start_stdio("_ocr", command)

    async def _start_stdio(self, attr, command, cwd=None):
        process = getattr(self, attr)
        if process is not None and process.returncode is None:
            return process
        # Start a fresh PyInstaller application, not a multiprocessing child.
        # The OCR pack may also have a different Python/native runtime.
        env = os.environ.copy()
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        if getattr(sys, "frozen", False) and sys.platform != "win32":
            original = env.pop("LD_LIBRARY_PATH_ORIG", None)
            if original is None:
                env.pop("LD_LIBRARY_PATH", None)
            else:
                env["LD_LIBRARY_PATH"] = original
        options = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}
        spawn = asyncio.create_task(asyncio.create_subprocess_exec(*command, env=env, cwd=cwd, limit=OCR_REPLY_LIMIT,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=subprocess.DEVNULL, **options))
        try:
            process = await asyncio.shield(spawn)
        except asyncio.CancelledError:
            await self._drain(spawn)
            if not spawn.cancelled() and spawn.exception() is None:
                setattr(self, attr, spawn.result())
            raise
        setattr(self, attr, process)
        return process

    @staticmethod
    async def _request_stdio(process, monitor, specs):
        request = json.dumps({"monitor": monitor, "regions": specs}, allow_nan=False, separators=(",", ":"))
        process.stdin.write(request.encode("utf-8") + b"\n")
        await process.stdin.drain()
        response = await process.stdout.readline()
        if not response or not response.endswith(b"\n"):
            raise RuntimeError("Vision worker closed without a response")
        payload = json.loads(response)
        if not isinstance(payload, dict):
            raise ValueError("invalid Vision worker message")
        return payload

    async def _exchange_ocr(self, data, monitor, specs):
        process = await self._start_ocr(data)
        payload = await self._request_stdio(process, monitor, specs)
        if isinstance(payload.get("error"), str):
            return None, payload["error"][:1024]
        result = payload.get("result")
        if not isinstance(result, dict) or set(result) != set(specs):
            raise ValueError("invalid OCR worker result")
        for reading in result.values():
            if not isinstance(reading, dict) or set(reading) != {"value", "confidence"}:
                raise ValueError("invalid OCR worker reading")
            value, confidence = reading["value"], reading["confidence"]
            if ((value is not None and type(value) not in (int, str))
                    or type(confidence) not in (int, float) or not 0 <= confidence <= 1):
                raise ValueError("invalid OCR worker reading")
        return result, None

    async def _dispose_ocr(self):
        await self._dispose_stdio("_ocr")

    async def _dispose_stdio(self, attr):
        process = getattr(self, attr)
        setattr(self, attr, None)
        if process is None:
            return

        async def discard_output():
            # A malformed or truncated response can leave the asyncio pipe
            # paused at its buffer limit. Read it while reaping the child.
            with suppress(OSError):
                while await process.stdout.read(8192):
                    pass

        process.stdin.close()
        drain = asyncio.create_task(discard_output())
        try:
            if process.returncode is not None:
                return
            try:
                await asyncio.wait_for(process.wait(), .2)
                return
            except asyncio.TimeoutError:
                pass
            with suppress(ProcessLookupError):
                process.terminate()
            try:
                await asyncio.wait_for(process.wait(), .5)
                return
            except asyncio.TimeoutError:
                pass
            with suppress(ProcessLookupError):
                process.kill()
            await asyncio.wait_for(process.wait(), 2)
        finally:
            drain.cancel()
            await asyncio.gather(drain, return_exceptions=True)

    async def _expire_ocr(self):
        await asyncio.sleep(IDLE_SECONDS)
        async with self._ocr_lock:
            self._ocr_idle = None
            await self._dispose_ocr()

    def _cancel_ocr_idle(self):
        if self._ocr_idle is not None:
            self._ocr_idle.cancel()
            self._ocr_idle = None

    async def _read_ocr(self, plugin, monitor, specs):
        async with self._ocr_lock:
            self._assert_open(plugin)
            self._cancel_ocr_idle()
            try:
                async with asyncio.timeout(TIMEOUT):
                    result, error = await self._exchange_ocr(plugin.host.data, monitor, specs)
            except BaseException:
                await self._drain(asyncio.create_task(self._dispose_ocr()))
                raise
            finally:
                if self._ocr is not None:
                    self._ocr_idle = asyncio.create_task(self._expire_ocr())
            if error is not None:
                raise RuntimeError(error)
            return result

    async def stop_ocr(self):
        async with self._ocr_lock:
            self._cancel_ocr_idle()
            await self._dispose_ocr()

    @staticmethod
    def _authorize(plugin):
        host = plugin.host
        if (not plugin.opt_in or not host.enabled(plugin)
                or plugin.config.get("vision_capture") is not True):
            raise PermissionError("Enable this extension and its local screen capture setting first")

    async def close(self):
        self._closed = True
        async with self._lock:
            self._cancel_idle()
            await asyncio.to_thread(self._dispose)
            await self._dispose_stdio("_lite_subprocess")
        await self.stop_ocr()
        self._last.clear()
        self._signals.clear()


class PluginVision:
    def __init__(self, plugin):
        self.plugin = plugin

    async def prepare_ocr(self):
        await self.plugin.host.vision.prepare_ocr(self.plugin)

    async def read(self, regions, *, monitor=1, hz=5):
        return await self.plugin.host.vision.read(self.plugin, regions, monitor, hz)

    async def read_calibrated(self, *, aspect=None, hz=5):
        """Read this extension's owner-calibrated zones; never fall back to another aspect."""
        from .profiles import profiles_for

        VisionService._authorize(self.plugin)
        monitor, regions = await profiles_for(self.plugin.host).resolve(self.plugin, aspect, automatic=True)
        return await self.read(regions, monitor=monitor, hz=hz)

    async def watch(self, regions, *, monitor=1, hz=5, changes_only=True, value_only=False):
        previous = None
        while True:
            result = await self.read(regions, monitor=monitor, hz=hz)
            current = {name: reading["value"] for name, reading in result.items()} if value_only else result
            if not changes_only or current != previous:
                previous = current
                yield result

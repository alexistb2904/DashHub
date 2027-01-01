"""Speech to text on this PC, with a model the owner agreed to download."""
import asyncio
import hashlib
import importlib.util
import shutil
from pathlib import Path

import aiohttp

from ..core import i18n
from . import tinyasr

RATE = 16_000
MAX_SECONDS = 300
IDLE = 120
HUB = "https://huggingface.co/handy-computer"
MODELS = {
    **tinyasr.MODELS,
    "nemotron": {"name": "Nemotron 3.5 ASR 0.6B", "size": 495_831_520, "sha256": "41c99fa5fb6f3d35f68e79adc3e755eca2232a8d921178bd647b71194792b8fd",
                 "url": f"{HUB}/nemotron-3.5-asr-streaming-0.6b-gguf/resolve/53ce288f69326b415aeef030cfcb02a08a8096dd/nemotron-3.5-asr-streaming-0.6b-Q4_K_M.gguf"},
    "nemotron-large": {"name": "Nemotron 3.5 ASR 0.6B Q8", "size": 751_094_240, "sha256": "b94545b313b3223fda7b2857a52681da813935c2127643d1e9ff0c23d988089c",
                       "url": f"{HUB}/nemotron-3.5-asr-streaming-0.6b-gguf/resolve/53ce288f69326b415aeef030cfcb02a08a8096dd/nemotron-3.5-asr-streaming-0.6b-Q8_0.gguf"},
    "whisper-base": {"name": "Whisper Base", "size": 84_962_880, "sha256": "81c069428bc8a24551a8169cf31cf09bcfd9d4cf50389ae281323c9aa9648c81",
                     "url": f"{HUB}/whisper-base-gguf/resolve/42fcd2077de47c36d779309e0e91b76ec620f56d/whisper-base-Q8_0.gguf"},
    "whisper-small": {"name": "Whisper Small", "size": 269_751_136, "sha256": "9b9c8811bbcc82a7766f0fb0925614bdacb0923b2cc630daeac17108b655b860",
                      "url": f"{HUB}/whisper-small-gguf/resolve/4afdc7942ecf1997f359deae48a63506b062eac4/whisper-small-Q8_0.gguf"},
}


class Dictation:
    def __init__(self, data):
        self.folder = Path(data) / "dictation"
        self.task = self.loading = self.error = None
        self.downloaded = 0
        self.model = self.unload = None
        self.lock = asyncio.Lock()

    def file(self, name):
        return self.folder / f"{name}.{'tzf.gz' if name in tinyasr.MODELS else 'gguf'}"

    def installed(self):
        return next((name for name in MODELS if self.file(name).is_file()), None)

    def status(self):
        busy = bool(self.task and not self.task.done())
        return {"supported": all(importlib.util.find_spec(engine) for engine in ("transcribe_cpp", "wasmtime")), "installed": self.installed(),
                "loading": self.loading if busy else None, "downloaded": self.downloaded if busy else 0, "error": self.error,
                "models": [{"id": name, "name": m["name"], "size": m["size"], "language": m.get("language")} for name, m in MODELS.items()]}

    def begin(self, name):
        if self.task and not self.task.done() or name == self.installed():
            return
        self.loading, self.downloaded, self.error = name, 0, None
        self.task = asyncio.create_task(self._download(name))

    async def _download(self, name):
        model, part = MODELS[name], self.folder / f"{name}.part"
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(self.folder).free < model["size"] * 1.1:
                self.error = i18n.t("core.assistant_no_space")
                return
            digest = hashlib.sha256()
            timeout = aiohttp.ClientTimeout(total=None, connect=15, sock_read=60)
            async with aiohttp.ClientSession(trust_env=True, timeout=timeout) as http, http.get(model["url"]) as res:
                res.raise_for_status()
                with part.open("wb") as out:
                    async for chunk in res.content.iter_chunked(1 << 20):
                        self.downloaded += len(chunk)
                        if self.downloaded > model["size"]:
                            raise ValueError("larger than announced")
                        digest.update(chunk)
                        await asyncio.to_thread(out.write, chunk)
            if digest.hexdigest() != model["sha256"]:
                raise ValueError("not the expected file")
            async with self.lock:
                self._close()
                part.replace(self.file(name))
                for other in MODELS:
                    if other != name:
                        self.file(other).unlink(missing_ok=True)
        except (aiohttp.ClientError, TimeoutError, OSError, ValueError) as e:
            print(f"Dictation model {name}: {type(e).__name__}: {e}", flush=True)
            self.error = i18n.t("core.assistant_download_failed")
        finally:
            part.unlink(missing_ok=True)

    async def remove(self):
        await self._cancel()
        async with self.lock:
            self._close()
            for name in MODELS:
                self.file(name).unlink(missing_ok=True)
        self.error = None

    async def _cancel(self):
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)

    def _close(self):
        if self.unload:
            self.unload.cancel()
        if self.model:
            self.model.close()
        self.model = self.unload = None

    async def text(self, pcm):
        """What is said in `pcm`: mono 32-bit floats at 16 kHz."""
        async with self.lock:
            name = self.installed()
            if not name:
                raise LookupError(i18n.t("core.assistant_no_dictation"))
            if self.unload:
                self.unload.cancel()
            try:
                # No language given: one that doesn't match the voice gives an empty text.
                reading = asyncio.create_task(asyncio.to_thread(self._transcribe, name, pcm))
                try:
                    return await asyncio.shield(reading)
                except asyncio.CancelledError:
                    # The thread goes on, and two of them in one model would break it.
                    await asyncio.wait({reading})
                    raise
            except Exception as e:
                self._close()
                print(f"Dictation: {type(e).__name__}: {e}", flush=True)
                raise RuntimeError(i18n.t("core.assistant_dictation_failed")) from e
            finally:
                self.unload = asyncio.get_running_loop().call_later(IDLE, self._close)

    def _transcribe(self, name, pcm):
        if name in tinyasr.MODELS:
            if self.model is None:
                self.model = tinyasr.Model(self.file(name), MODELS[name]["language"])
            return self.model.text(pcm)
        import transcribe_cpp

        if self.model is None:
            self.model = transcribe_cpp.Model(str(self.file(name)))
        with self.model.session() as session:
            return session.run(pcm).text.strip()

    async def close(self):
        await self._cancel()
        async with self.lock:
            self._close()

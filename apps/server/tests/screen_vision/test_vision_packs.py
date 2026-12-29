import asyncio
import base64
import hashlib
import io
import json
import stat
import tempfile
import unittest
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from nacl.signing import SigningKey

import sys

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.screen_vision import packs
from dashhub.routes import vision as routes


def digest(b):
    return hashlib.sha256(b).hexdigest()


class PackFixture:
    def __init__(self):
        self.key = SigningKey.generate()
        self.release = packs.Release("alexistb2904/DashHub", "1.2.3-beta.1", bytes(self.key.verify_key), "linux", "x64")

    def assets(self, entries=None, change=None):
        entries = entries or [("dashhub-ocr", b"worker", 0), ("_internal/weights.onnx", b"weights", 0)]
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as z:
            for name, raw, mode in entries:
                if mode:
                    info = zipfile.ZipInfo(name)
                    info.create_system = 3
                    info.external_attr = mode << 16
                else:
                    info = name
                z.writestr(info, raw)
        raw = archive.getvalue()
        doc = {"schema": 1, "app_version": self.release.version, "platform": self.release.platform,
               "arch": self.release.arch, "archive": self.release.stem + ".zip", "size": len(raw),
               "sha256": digest(raw), "files": {name: digest(raw) for name, raw, _ in entries}}
        if change:
            doc.update(change)
        payload = json.dumps(doc).encode()
        sig = base64.b64encode(self.key.sign(payload).signature)
        return raw, payload, sig


class PackTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.fx = PackFixture()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.data = Path(self.tmp.name)
        patched = patch.object(packs, "release_config", return_value=(self.fx.release, None))
        patched.start()
        self.addCleanup(patched.stop)

    def fake_transport(self, raw, payload, sig, interrupt=False):
        calls = []
        assets = {self.fx.release.stem+".zip": raw, self.fx.release.stem+".json": payload,
                  self.fx.release.stem+".json.sig": sig}

        @asynccontextmanager
        async def response(_, url):
            calls.append(url)
            data = assets[url.name]

            async def chunks(size):
                yield data[:size//2] if interrupt and url.name.endswith(".zip") else data
                if interrupt and url.name.endswith(".zip"):
                    raise TimeoutError()

            yield SimpleNamespace(content=SimpleNamespace(iter_chunked=chunks), content_length=len(data))

        return response, calls

    async def test_only_opt_in_installs_and_worker_resolves_offline(self):
        raw, payload, sig = self.fx.assets()
        fake, calls = self.fake_transport(raw, payload, sig)
        installer = packs.OCRInstall(self.data)
        self.addAsyncCleanup(installer.close)
        app = web.Application()
        app["ocr_install"] = installer
        app.add_routes(routes.routes)
        async with TestClient(TestServer(app)) as client, asyncio.timeout(5):
            with patch.object(packs, "_response", fake):
                response = await client.get("/api/admin/vision/ocr")
                self.assertEqual((await response.json())["status"], "missing")
                self.assertFalse(calls)
                with self.assertRaises(packs.OCRPackRequired):
                    packs.ocr_command(self.data)
                denied = await client.post("/api/admin/vision/ocr", json={"confirmed": False})
                self.assertEqual(denied.status, 400)
                self.assertFalse(calls)
                response = await client.get("/api/admin/vision/ocr?check=1")
                status = await response.json()
                self.assertEqual((status["status"], status["size"]), ("available", len(raw)))
                self.assertEqual(len(calls), 2)
                self.assertEqual(calls[0].path.split("/")[-2], "v1.2.3-beta.1")
                response = await client.post("/api/admin/vision/ocr", json={"confirmed": True})
                self.assertEqual((await response.json())["status"], "installing")
                await installer.task
                self.assertEqual(installer.status()["status"], "installed")
                self.assertEqual(len(calls), 3)
                worker, = packs.ocr_command(self.data)
                self.assertEqual(Path(worker).read_bytes(), b"worker")
                installer.begin()
                await installer.task
                self.assertEqual(len(calls), 3)
                Path(worker).write_bytes(b"tamper")
                with self.assertRaises(packs.OCRPackRequired):
                    packs.ocr_command(self.data)

    async def test_bad_signature_or_release_cannot_install(self):
        wrong = self.fx.assets(change={"app_version": "1.2.4"})
        valid = self.fx.assets()
        for data, error in [(wrong, "incompatible_pack"),
                            ((valid[0], valid[1], base64.b64encode(b"\x01"*64)), "invalid_signature")]:
            fake, calls = self.fake_transport(*data)
            with patch.object(packs, "_response", fake):
                installer = packs.OCRInstall(self.data)
                self.assertEqual((await installer.check())["error"], error)
                installer.begin()
                await installer.task
                self.assertEqual(installer.status()["error"], error)
            self.assertFalse(any(url.name.endswith(".zip") for url in calls))

    async def test_interrupted_or_modified_archive_leaves_no_pack_and_can_retry(self):
        raw, payload, sig = self.fx.assets(entries=[("dashhub-ocr", b"worker"*50000, 0)])
        for candidate, interrupt, error in [(raw, True, "download_failed"), (raw[:-1]+b"\0" if raw[-1] else raw[:-1]+b"\1",
                                                                           False, "invalid_archive")]:
            fake, _ = self.fake_transport(candidate, payload, sig, interrupt=interrupt)
            installer = packs.OCRInstall(self.data)
            with patch.object(packs, "_response", fake):
                installer.begin()
                await installer.task
            self.assertEqual(installer.status()["error"], error)
            self.assertFalse(self.fx.release.target(self.data).exists())
            self.assertFalse(list(self.data.rglob(".install-*")))
        fake, calls = self.fake_transport(raw, payload, sig)
        with patch.object(packs, "_response", fake):
            installer.begin()
            await installer.task
        self.assertEqual(installer.status()["status"], "installed")
        self.assertEqual(len(calls), 3)

    async def test_dangerous_member_rejected_even_in_signed_pack(self):
        for name, mode in [("../escape", 0), ("_internal/CON.txt", 0), ("_internal/link", stat.S_IFLNK|0o777)]:
            data = self.fx.assets([("dashhub-ocr", b"worker", 0), (name, b"data", mode)])
            fake, _ = self.fake_transport(*data)
            with patch.object(packs, "_response", fake):
                installer = packs.OCRInstall(self.data)
                installer.begin()
                await installer.task
            self.assertEqual(installer.status()["error"], "invalid_archive")
            self.assertFalse(self.fx.release.target(self.data).exists())


if __name__ == "__main__":
    unittest.main()

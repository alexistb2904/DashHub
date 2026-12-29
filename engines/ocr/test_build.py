"""Portable staging tests for the OCR archive builder (no OCR dependencies)."""
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

import build


class ArchiveBuildTests(unittest.TestCase):
    def link(self, alias, target, *, directory=False):
        try:
            alias.symlink_to(target, target_is_directory=directory)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"Creating a staging alias is not supported on this runner: {exc}")

    def fixture(self, root, mode=None):
        alias = root / "temp-alias"
        real = root / "real-temp"
        real.mkdir()
        self.link(alias, real, directory=True)
        system = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")

        # The aliased path accurately reproduces resolving native paths on
        # the hosted runners (/var -> /private/var; RUNNER~1 -> runneradmin).
        def fake_process(*args, **kwargs):
            command = args[0]
            if "--distpath" in command:
                worker = Path(command[command.index("--distpath") + 1]) / "dashhub-ocr"
                runtime = worker / "_internal"
                runtime.mkdir(parents=True)
                name = "dashhub-ocr.exe" if system == "windows" else "dashhub-ocr"
                (worker / name).write_bytes(b"pack executable fixture")
                for name in ("det", "rec", "cls"):
                    (runtime / f"{name}.onnx").write_bytes(name.encode())
                if mode == "escape-file":
                    outside = root / "outside.txt"
                    outside.write_bytes(b"must not ship")
                    self.link(worker / "escape.txt", outside)
                if mode == "escape-dir":
                    outside = root / "outside"
                    outside.mkdir()
                    (outside / "data.bin").write_bytes(b"must not ship")
                    self.link(runtime / "escape", outside, directory=True)
                if mode == "cycle":
                    self.link(runtime / "loop", worker, directory=True)
                if mode == "framework":
                    framework = runtime / "Python.framework"
                    resources = framework / "Versions" / "3.11" / "Resources"
                    resources.mkdir(parents=True)
                    (resources / "Info.plist").write_bytes(b"framework resource")
                    self.link(framework / "Versions" / "Current", resources.parent, directory=True)
                    self.link(framework / "Resources", framework / "Versions" / "Current" / "Resources",
                              directory=True)
            return SimpleNamespace(stdout=b'{"error":"fixture"}\n')

        with (
            patch.object(build, "target", return_value=(system, "x64")),
            patch.object(build, "runtime_sources", return_value={}),
            patch.object(build.tempfile, "TemporaryDirectory", return_value=AliasTemp(alias)),
            patch.object(build.subprocess, "run", side_effect=fake_process),
        ):
            build.build(root / "output")

    def test_create_archive_from_aliased_staging_root(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            self.fixture(root)
            output = root / "output"
            path = next(output.glob("*.zip"))
            manifest = json.loads(path.with_suffix(".json").read_bytes())
            with zipfile.ZipFile(path) as archive:
                self.assertEqual(set(archive.namelist()), set(manifest["files"]))
                self.assertEqual(archive.read("_internal/rec.onnx"), b"rec")
                self.assertNotIn("temp-alias", "\n".join(archive.namelist()))

    def test_reject_link_escaping_aliased_staging_root(self):
        with tempfile.TemporaryDirectory() as work:
            with self.assertRaisesRegex(RuntimeError, "escapes its staging root"):
                self.fixture(Path(work), mode="escape-file")

    def test_internal_framework_alias_is_materialized_as_regular_files(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            self.fixture(root, mode="framework")
            path = next((root / "output").glob("*.zip"))
            with zipfile.ZipFile(path) as archive:
                resources = "_internal/Python.framework"
                for alias in ("Resources", "Versions/Current/Resources", "Versions/3.11/Resources"):
                    entry = archive.getinfo(f"{resources}/{alias}/Info.plist")
                    self.assertTrue(stat.S_ISREG(entry.external_attr >> 16))
                    self.assertEqual(archive.read(entry), b"framework resource")

    def test_external_directory_alias_is_rejected(self):
        with tempfile.TemporaryDirectory() as work:
            with self.assertRaisesRegex(RuntimeError, "escapes its staging root"):
                self.fixture(Path(work), mode="escape-dir")

    def test_ancestor_directory_cycle_is_rejected(self):
        with tempfile.TemporaryDirectory() as work:
            with self.assertRaisesRegex(RuntimeError, "Cyclic OCR bundle directory alias"):
                self.fixture(Path(work), mode="cycle")

    def test_expanded_size_counts_all_aliases(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            target = root / "real"
            target.mkdir()
            (target / "contents.bin").write_bytes(b"1234")
            self.link(root / "alias", target, directory=True)
            with patch.object(build, "MAX_EXPANDED", 7):
                with self.assertRaisesRegex(RuntimeError, "installer size limit"):
                    build.archive_sources(root, "macos", {})

    def test_case_insensitive_duplicate_is_rejected(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            license_file = root / "contents.bin"
            license_file.write_bytes(b"fixture")
            aliases = {"licenses/Test/LICENSE": license_file, "licenses/Test/license": license_file}
            with self.assertRaisesRegex(RuntimeError, "Duplicate OCR archive path"):
                build.archive_sources(root, "macos", aliases)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "special fixture unavailable")
    def test_special_file_is_rejected(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            os.mkfifo(root / "special")
            with self.assertRaisesRegex(RuntimeError, "Special file"):
                build.archive_sources(root, "macos", {})


class AliasTemp:
    def __init__(self, path):
        self.path = path

    def __enter__(self):
        return str(self.path)

    def __exit__(self, *exc):
        pass


if __name__ == "__main__":
    unittest.main()

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

ROOT = SERVER.parents[1]


# The site's Docker build runs this script on Linux and falls back to an old copy when it fails, so nobody would notice.
@unittest.skipIf(sys.platform == "darwin", "the site is built on Linux, and the committed copy on Windows or Linux")
class DemoExportTest(unittest.TestCase):
    def test_the_site_demo_gets_every_extension_and_page(self):
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run([sys.executable, str(ROOT / "apps/website/demo/capture/gen-manifest.py"), str(Path(folder) / "manifest.en.json")],
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
            self.assertEqual(done.returncode, 0, done.stderr[-2000:])
            text = (Path(folder) / "manifest.en.json").read_text(encoding="utf-8")
            manifest = json.loads(text)
            pages = json.loads((Path(folder) / "catalogue.en.json").read_text(encoding="utf-8"))
        self.assertGreater(len(manifest["plugins"]), 80)
        self.assertNotIn("MagicMock", text)
        self.assertNotIn(json.dumps(str(Path.home()))[1:-1], text)
        self.assertIn("recommended", manifest["link"]["presets"])
        self.assertTrue(pages["templates"] and pages["profiles"])


if __name__ == "__main__":
    unittest.main()

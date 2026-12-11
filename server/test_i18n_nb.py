"""Norwegian language detection and translation integrity checks."""
from collections import Counter
import json
import os
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))
from dashhub import i18n


class NorwegianTests(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("en")

    def test_norwegian_is_selectable_and_translates_backend_messages(self):
        self.assertEqual(i18n.LANGUAGES["nb"], "Norsk bokmål")
        self.assertEqual(i18n.set_language("nb"), "nb")
        self.assertEqual(i18n.t("core.unknown_language"), "Ukjent språk.")

    def test_system_detection_accepts_bokmal_and_legacy_norwegian(self):
        with patch.object(sys, "platform", "linux"):
            for setting in ("nb_NO.UTF-8", "nb-NO", "no_NO.UTF-8"):
                with self.subTest(setting=setting), patch.dict(os.environ, {"LANG": setting}, clear=True):
                    self.assertEqual(i18n.system_language(), "nb")

    def test_unsupported_language_retains_english_fallback(self):
        with patch.object(sys, "platform", "linux"), patch.dict(os.environ, {"LANG": "zz_ZZ"}, clear=True):
            self.assertEqual(i18n.system_language(), "en")

    def test_catalogues_preserve_keys_and_placeholder_counts(self):
        sources = (list((ROOT / "web/src/i18n/en").glob("*.json"))
                   + [ROOT / "server/dashhub/locales/en.json"]
                   + list(ROOT.glob("plugins/*/locales/en.json")))
        for source in sources:
            target = source.parents[1] / "nb" / source.name if source.parent.name == "en" else source.with_name("nb.json")
            with self.subTest(file=str(target.relative_to(ROOT))):
                english = json.loads(source.read_text(encoding="utf-8"))
                norwegian = json.loads(target.read_text(encoding="utf-8"))
                self.assertEqual(set(norwegian), set(english))
                for key, value in english.items():
                    self.assertEqual(Counter(re.findall(r"\{[^{}]+\}", value)),
                                     Counter(re.findall(r"\{[^{}]+\}", norwegian[key])), key)
                    self.assertNotRegex(norwegian[key], r"ZXQ(?:PH|ID)")


if __name__ == "__main__":
    unittest.main()

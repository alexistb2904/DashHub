import locale
import os
import sys
from pathlib import Path

from .paths import PLUGINS, read_json

SOURCE = "en"
# The most used languages for apps, after English. A language is offered only when its core catalog exists.
ALL_LANGUAGES = {
    "en": "English", "fr": "Français", "de": "Deutsch", "es": "Español", "it": "Italiano", "pt": "Português (Brasil)",
    "nl": "Nederlands", "pl": "Polski", "ru": "Русский", "uk": "Українська", "tr": "Türkçe", "ja": "日本語",
    "zh": "中文 (简体)", "ko": "한국어", "id": "Bahasa Indonesia", "nb": "Norsk bokmål",
}
CORE = Path(__file__).resolve().parent / "locales"
LANGUAGES = {code: label for code, label in ALL_LANGUAGES.items() if code == "en" or (CORE / f"{code}.json").exists()}
SHARED = PLUGINS / "_shared" / "locales"

_lang = SOURCE
_catalogs = {}


def system_language():
    code = ""
    if sys.platform == "win32":
        try:
            import ctypes

            code = locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage(), "")
        except Exception:
            code = ""
    if not code:
        code = os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES") or os.environ.get("LANG") or ""
    if not code:
        try:
            code = locale.getlocale()[0] or ""
        except ValueError:
            code = ""
    short = code.replace("-", "_").split("_")[0].lower()
    short = "nb" if short == "no" else short
    return short if short in LANGUAGES else "en"


def resolve(setting):
    return setting if setting in LANGUAGES else system_language()


def set_language(setting):
    global _lang
    _lang = resolve(setting)
    _catalogs.clear()
    return _lang


def current():
    return _lang


def catalog(folder=None):
    folder = Path(folder) if folder else CORE
    key = str(folder)
    if key not in _catalogs:
        _catalogs[key] = {**read_json(folder / f"{SOURCE}.json", {}), **read_json(folder / f"{_lang}.json", {})}
    return _catalogs[key]


def t(text, folder=None, **values):
    if not isinstance(text, str) or not text:
        return text
    out = catalog(folder).get(text) or (folder and (catalog(SHARED).get(text) or catalog().get(text))) or text
    return out.format(**values) if values else out


TEXT_KEYS = ("label", "help", "description", "short", "plus", "minus", "zero", "placeholder")


def translate_field(f, folder=None):
    out = {k: (t(v, folder) if k in TEXT_KEYS else v) for k, v in f.items()}
    if "choices" in f:
        out["choices"] = [[value, *(t(text, folder) for text in rest)] for value, *rest in f["choices"]]
    if "fields" in f:
        out["fields"] = [translate_field(x, folder) for x in f["fields"]]
    return out


def translate_widget(w, folder=None):
    out = {k: (t(v, folder) if k in ("label", "text") else v) for k, v in w.items()}
    if "fields" in w:
        out["fields"] = [translate_field(x, folder) for x in w["fields"]]
    if "widget" in w:
        out["widget"] = translate_widget(w["widget"], folder)
    return out


def strings(folders):
    out = {}
    for folder in folders:
        out.update(catalog(folder / "locales") if folder else {})
    return out

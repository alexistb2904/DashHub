import contextlib
import locale
import os
import sys
from contextvars import ContextVar
from pathlib import Path

from .paths import PLUGINS, read_json

SOURCE = "en"
ALL_LANGUAGES = {
    "en": "English", "fr": "Français", "de": "Deutsch", "es": "Español", "it": "Italiano", "pt": "Português (Brasil)",
    "nl": "Nederlands", "pl": "Polski", "ru": "Русский", "uk": "Українська", "tr": "Türkçe", "ja": "日本語",
    "zh": "中文 (简体)", "ko": "한국어", "id": "Bahasa Indonesia", "nb": "Norsk bokmål",
}
CORE = Path(__file__).resolve().parents[1] / "locales"
LANGUAGES = {code: label for code, label in ALL_LANGUAGES.items() if code == "en" or (CORE / f"{code}.json").exists()}
SHARED = PLUGINS / "_shared" / "locales"

TIME_FORMATS = ("auto", "24", "12")

_lang = SOURCE
_time_format = "auto"
# The language of the PC or server a request comes from, when it is not this machine's own.
_asked = ContextVar("language", default=None)
_catalogs = {}


def short_code(code):
    short = str(code or "").replace("-", "_").split("_")[0].lower()
    return "nb" if short in ("no", "nn") else short


def mac_language():
    try:
        from Foundation import NSLocale

        return next((short for short in map(short_code, NSLocale.preferredLanguages() or ()) if short in LANGUAGES), "")
    except Exception:
        return ""


def system_language():
    code = ""
    if sys.platform == "darwin":
        code = mac_language()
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
    short = short_code(code)
    return short if short in LANGUAGES else "en"


def resolve(setting):
    return setting if setting in LANGUAGES else system_language()


def set_language(setting):
    global _lang
    _lang = resolve(setting)
    _catalogs.clear()
    return _lang


def set_time_format(setting):
    global _time_format
    _time_format = setting if setting in TIME_FORMATS else "auto"


def half_day():
    return _time_format == "12" or (_time_format == "auto" and current() in ("en", "ko"))


def hour_minute(hour, minute):
    if half_day():
        return f"{hour % 12 or 12}:{minute:02} {'PM' if hour >= 12 else 'AM'}"
    return f"{hour:02}:{minute:02}"


def current():
    return _asked.get() or _lang


def own():
    return _lang


@contextlib.contextmanager
def using(language):
    token = _asked.set(language if language in LANGUAGES else None)
    try:
        yield
    finally:
        _asked.reset(token)


def forget(folder):
    for key in [k for k in _catalogs if k[0] == str(folder)]:
        del _catalogs[key]


def catalog(folder=None):
    folder, lang = folder or CORE, current()
    key = str(folder), lang
    if key not in _catalogs:
        folder = Path(folder)
        _catalogs[key] = {**read_json(folder / f"{SOURCE}.json", {}), **read_json(folder / f"{lang}.json", {})}
    return _catalogs[key]


def t(text, folder=None, **values):
    if not isinstance(text, str) or not text:
        return text
    out = catalog(folder).get(text) or (folder and (catalog(SHARED).get(text) or catalog().get(text))) or text
    return out.format(**values) if values else out


TEXT_KEYS = ("label", "help", "description", "short", "plus", "minus", "zero", "placeholder", "section")


def translate_field(f, folder=None):
    out = {k: (t(v, folder) if k in TEXT_KEYS else v) for k, v in f.items()}
    if "choices" in f:
        out["choices"] = [[value, *(t(text, folder) for text in rest)] for value, *rest in f["choices"]]
    if "fields" in f:
        out["fields"] = [translate_field(x, folder) for x in f["fields"]]
    return out


def translate_widget(w, folder=None):
    out = {k: (t(v, folder) if k in ("label", "text", "section", "note") else v) for k, v in w.items()}
    if "fields" in w:
        out["fields"] = [translate_field(x, folder) for x in w["fields"]]
    if "widget" in w:
        out["widget"] = translate_widget(w["widget"], folder)
    return out


def folder_of(plugin):
    """Where the texts of an extension are, None when it has no folder."""
    return plugin.folder / "locales" if plugin and plugin.folder else None


def strings(folders):
    out = {}
    for folder in folders:
        out.update(catalog(folder / "locales") if folder else {})
    return out

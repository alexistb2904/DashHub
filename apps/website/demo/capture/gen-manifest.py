"""Dump the Hub manifest in the languages of the site, as the editor sees it, without starting any plugin (no Discord, no hooks touched).

The market's Docker build runs this, so the site's demo editor always has every extension's widgets, actions and settings.
The default settings and the app's version go along too, for the demo's Settings window.
The ready-made pages go next to it in catalogue.en.json, with the profile each pack makes.
"""
import json, os, re, shutil, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("manifest.en.json")

if sys.platform != "win32":
    # The demo shows a Windows PC. A Linux build machine pretends to be one, with empty stand-ins for the Windows-only modules,
    # since the manifest only reads what each extension declares and never calls them.
    import ctypes, importlib.abc, importlib.machinery
    from unittest.mock import MagicMock

    WINDOWS_ONLY = {"winsdk", "win32api", "win32con", "win32gui", "win32process", "win32ui", "win32pdh", "win32clipboard", "win32com",
                    "pywintypes", "pycaw", "comtypes", "winreg", "dashhub.platform.windows.sound"}

    class StandIn(importlib.abc.MetaPathFinder, importlib.abc.Loader):
        def find_spec(self, name, path=None, target=None):
            return importlib.machinery.ModuleSpec(name, self, is_package=True) if {name, name.split(".")[0]} & WINDOWS_ONLY else None

        def create_module(self, spec):
            module = MagicMock(name=spec.name)
            module.__path__, module.__spec__ = [], spec
            return module

        def exec_module(self, module):
            pass

    for name in ("asyncio", "subprocess", "multiprocessing", "aiohttp", "psutil", "PIL.Image", "pychromecast", "hid", "segno", "dbus_fast"):
        importlib.import_module(name)  # these read the real platform once, when they load
    sys.meta_path.insert(0, StandIn())
    ctypes.windll = ctypes.WinDLL = ctypes.WINFUNCTYPE = MagicMock()
    subprocess = sys.modules["subprocess"]
    subprocess.CREATE_NO_WINDOW = 0x08000000
    shutil.which = lambda *args, **kwargs: None  # on "win32" it calls a Windows-only function
    sys.platform = "win32"
    winreg = importlib.import_module("winreg")
    winreg.OpenKey.side_effect = winreg.QueryValueEx.side_effect = OSError
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp(prefix="dashhub-promo-")
sys.path.insert(0, str(ROOT / "apps" / "server"))
from dashhub.dashboard import catalogue
from dashhub.core import i18n  # noqa: E402
from dashhub.extensions.host import Host  # noqa: E402
from dashhub.hosting.link_client import LinkClient  # noqa: E402
from dashhub.core.paths import DEFAULTS  # noqa: E402

i18n.set_language("en")
host = Host({})
host.discover()
for plugin in host.plugins.values():
    plugin.status = lambda: None  # status() needs a started plugin
on = {p.id: host.enabled(p) for p in host.plugins.values()}
host.enabled = lambda plugin: True
tauri = ROOT / "apps" / "desktop" / "src-tauri" / "tauri.conf.json"
version = json.loads(tauri.read_text(encoding="utf-8"))["version"] if tauri.exists() else ""
# Some defaults hold a path of the PC that runs this. The demo is public, so its user name stays out.
home = json.dumps(str(Path.home()))[1:-1]
for lang in ("fr", "es", "en"):  # English last: the catalogue below is in English
    i18n.set_language(lang)
    out = {**host.manifest(admin=True), "access": "control", "settings": DEFAULTS, "version": version,
           "hook_agents": list(host.plugins["agents"].hook_agents), "link": LinkClient(host, DEFAULTS).snapshot()}
    for entry in out["plugins"]:
        entry["enabled"] = on[entry["id"]]
        # What this machine lacks says nothing about the visitor's PC.
        entry["missing"] = []
        for f in entry.get("settings") or []:
            f.pop("error", None)
    text = re.sub(re.escape(home) + r'(?=[/\\"])([^"]*)', lambda m: r"C:\\Users\\You" + m[1].replace("/", r"\\"), json.dumps(out, ensure_ascii=False))
    OUT.with_name(f"manifest.{lang}.json").write_text(text, encoding="utf-8")
ctx = catalogue.Context(host)
pages = {**catalogue.catalogue(ctx), "made": {p.id: catalogue.profile(ctx.label(p.name), p.icon, [], p) for p in catalogue.PACKS}}
OUT.with_name("catalogue.en.json").write_text(json.dumps(pages, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(len(out["plugins"]), "plugins:", ", ".join(p["id"] for p in out["plugins"]))

"""Dump the Hub manifest in English, as the editor sees it, without starting any plugin (no Discord, no hooks touched).

The market's Docker build runs this, so the site's demo editor always has every extension's widgets, actions and settings.
The default settings and the app's version go along too, for the demo's Settings window.
"""
import json, os, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("manifest.en.json")

if sys.platform != "win32":
    # The demo shows a Windows PC. A Linux build machine pretends to be one, with empty stand-ins for the Windows-only modules,
    # since the manifest only reads what each extension declares and never calls them.
    import ctypes, importlib.abc, importlib.machinery
    from unittest.mock import MagicMock

    WINDOWS_ONLY = {"winsdk", "win32api", "win32con", "win32gui", "win32process", "win32ui", "win32pdh", "win32clipboard", "win32com",
                    "pywintypes", "pycaw", "comtypes", "winreg"}

    class StandIn(importlib.abc.MetaPathFinder, importlib.abc.Loader):
        def find_spec(self, name, path=None, target=None):
            return importlib.machinery.ModuleSpec(name, self, is_package=True) if name.split(".")[0] in WINDOWS_ONLY else None

        def create_module(self, spec):
            module = MagicMock(name=spec.name)
            module.__path__, module.__spec__ = [], spec
            return module

        def exec_module(self, module):
            pass

    for name in ("asyncio", "subprocess", "multiprocessing", "aiohttp", "psutil", "PIL.Image", "pychromecast", "hid", "segno", "dbus_fast"):
        importlib.import_module(name)  # these read the real platform once, when they load
    sys.meta_path.insert(0, StandIn())
    ctypes.windll = ctypes.WinDLL = MagicMock()
    subprocess = sys.modules["subprocess"]
    subprocess.CREATE_NO_WINDOW = 0x08000000
    sys.platform = "win32"
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp(prefix="dashhub-promo-")
sys.path.insert(0, str(ROOT / "server"))
from dashhub import i18n  # noqa: E402
from dashhub.host import Host  # noqa: E402
from dashhub.paths import DEFAULTS  # noqa: E402

i18n.set_language("en")
host = Host({})
host.discover()
for plugin in host.plugins.values():
    plugin.status = lambda: None  # status() needs a started plugin
on = {p.id: host.enabled(p) for p in host.plugins.values()}
host.enabled = lambda plugin: True
tauri = ROOT / "desktop" / "src-tauri" / "tauri.conf.json"
version = json.loads(tauri.read_text(encoding="utf-8"))["version"] if tauri.exists() else ""
out = {**host.manifest(admin=True), "access": "control", "settings": DEFAULTS, "version": version}
for entry in out["plugins"]:
    entry["enabled"] = on[entry["id"]]
# Some defaults hold a path of the PC that runs this. The demo is public, so its user name stays out.
home = json.dumps(str(Path.home()))[1:-1]
OUT.write_text(json.dumps(out, ensure_ascii=False).replace(home, r"C:\\Users\\You"), encoding="utf-8")
print(len(out["plugins"]), "plugins:", ", ".join(p["id"] for p in out["plugins"]))

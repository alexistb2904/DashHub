import asyncio
import importlib
import sys
import types
from pathlib import Path

from aiohttp import web

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "server"))
sys.path.insert(0, str(ROOT / "plugins"))


def test_windows_desktop_sets_mta_before_comtypes():
    import builtins

    had_flag = hasattr(sys, "coinit_flags")
    old_flag = getattr(sys, "coinit_flags", None)
    seen = {}
    orig_import = builtins.__import__

    comtypes_mod = types.ModuleType("comtypes")
    comtypes_mod.COMMETHOD = lambda *args, **kwargs: None
    comtypes_mod.GUID = lambda value: value
    comtypes_mod.IUnknown = object
    comtypes_mod.CoInitialize = lambda: None
    comtypes_mod.CoUninitialize = lambda: None
    client_mod = types.ModuleType("comtypes.client")
    client_mod.CreateObject = lambda *args, **kwargs: None
    windowing_mod = types.ModuleType("dashhub.windows.windowing")
    windowing_mod._monitors = lambda: []
    windowing_mod.physical = lambda fn: fn

    def _spy_import(name, *args, **kwargs):
        if name == "comtypes":
            seen["coinit_flags"] = getattr(sys, "coinit_flags", None)
            return comtypes_mod
        if name == "comtypes.client":
            return client_mod
        return orig_import(name, *args, **kwargs)

    saved = {k: sys.modules.get(k) for k in ("comtypes", "comtypes.client", "dashhub.windows.desktop", "dashhub.windows.windowing")}
    try:
        if had_flag:
            delattr(sys, "coinit_flags")
        sys.modules.pop("comtypes", None)
        sys.modules.pop("comtypes.client", None)
        sys.modules.pop("dashhub.windows.desktop", None)
        sys.modules["dashhub.windows.windowing"] = windowing_mod
        builtins.__import__ = _spy_import
        importlib.import_module("dashhub.windows.desktop")
        assert seen == {"coinit_flags": 0}, f"expected sys.coinit_flags=0 before comtypes import, got {seen}"
    finally:
        builtins.__import__ = orig_import
        for name, mod in saved.items():
            if mod is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = mod
        if had_flag:
            sys.coinit_flags = old_flag
        elif hasattr(sys, "coinit_flags"):
            delattr(sys, "coinit_flags")


def test_art_timeout_returns_404():
    media_mod = importlib.import_module("media.plugin")
    old_timeout = media_mod.ART_TIMEOUT
    media_mod.ART_TIMEOUT = 0.05

    class StuckBackend:
        async def art(self, prefer):
            await asyncio.sleep(10)

    plugin = media_mod.Media.__new__(media_mod.Media)
    plugin._backend = StuckBackend()
    plugin.config = {}

    async def run():
        try:
            await plugin.art(None)
        except web.HTTPNotFound:
            return True
        return False

    try:
        assert asyncio.run(run()) is True, "stuck cover lookup must time out with 404"
    finally:
        media_mod.ART_TIMEOUT = old_timeout


test_windows_desktop_sets_mta_before_comtypes()
test_art_timeout_returns_404()
print("test_art_and_com: ok")

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from aiohttp import web

SERVER = Path(__file__).resolve().parents[2]
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
sys.path.insert(0, str(SERVER))

from dashhub.builtin import BUILTIN  # noqa: E402
from dashhub.core.paths import DATA, PLUGINS, raw_settings  # noqa: E402
from dashhub.dashboard import profiles  # noqa: E402
from dashhub.extensions.host import Host  # noqa: E402
from dashhub.hosting.mirror import Mirror  # noqa: E402
from dashhub.platform import focus  # noqa: E402
from dashhub.routes.events import ScreenQueue  # noqa: E402
from dashhub.routes.onboarding import catalogue_widgets  # noqa: E402
from dashhub.routes.screen import extension_file  # noqa: E402


async def check_toggles():
    host = Host({"disabled": ["sound"], "opted": [], "clients": [], "casts": []})
    for cls in BUILTIN:
        host._add(cls, None)
    assert host.enabled(host.plugins["system"]) and not host.enabled(host.plugins["sound"]), "on by default, off when the owner says so"
    with mock.patch.object(host, "discover"), mock.patch.object(focus, "watch", mock.AsyncMock()):
        await host.start()
    try:
        assert "sound" not in host.running and "sound.play" not in host.actions and "flow.page" in host.actions
        for cls in BUILTIN:
            await host.set_enabled(cls.id, False)
        assert not host.running and not host.actions and not host.controls and not host.tasks
        assert set(raw_settings()["disabled"]) == {cls.id for cls in BUILTIN}, "kept for the next start"
        assert not any(e["enabled"] or e["actions"] for e in host.manifest(True)["plugins"])
        host.mirror = SimpleNamespace(on=True, shows=lambda plugin: True)
        assert all(e["enabled"] and not e["here"] for e in host.manifest(True)["plugins"]), "the server runs it, the switch of this PC stays off"
        host.mirror = None
        mirror = Mirror.__new__(Mirror)
        mirror.host = host
        assert mirror.owned("system") and not mirror.owned("timer"), "the server's hardware never replaces this PC's"
        data = {"dashhub": "profile", "format": profiles.FORMAT, "profile": {"name": "x"}, "pages": [{"name": "p", "widgets": [{"type": "button", "actions": [{"do": "keyboard.hotkey"}]}]}]}
        with mock.patch.object(profiles, "_read", lambda d: (d["profile"], d["pages"], [], [], [])):
            assert profiles.preview(data, host)["missing"] == ["keyboard"], "an import says which extension to turn on"

        system = host.plugins["system"]
        assert not system.follower.done(), "app profiles still follow the active window"
        heard = []
        system.subscribe_focus(lambda window, at: heard.append(window), details=True)
        for cls in BUILTIN:
            await host.set_enabled(cls.id, True)
        assert host.running == {cls.id for cls in BUILTIN} and "sound.play" in host.actions and not raw_settings()["disabled"]
        assert len(system.focus_listeners) == 1, "Activity keeps its subscription through an off and on"
    finally:
        await host.stop()


async def check_profiles_without_hardware():
    host = Host({"disabled": ["system"], "opted": []})
    host._add(next(c for c in BUILTIN if c.id == "system"), None)
    host.deck = {"pages": [], "profiles": [{"apps": ["game.exe"], "trigger": "foreground"}]}
    host.clients.add(ScreenQueue())
    system = host.plugins["system"]
    front = mock.AsyncMock(return_value=focus.Window("game.exe", None))
    with mock.patch.object(focus, "foreground", front), mock.patch.object(focus, "watch", mock.AsyncMock()):
        system.follow()
        await asyncio.sleep(0.1)
        system.follower.cancel()
    assert host.state["system"]["focus"] == "game.exe" and "cpu" not in host.state["system"]


async def check_catalogue_code():
    downloaded = DATA / "extensions" / "downloaded"
    downloaded.mkdir(parents=True)
    (downloaded / "widget.js").write_text("alert(1)")
    host = Host({"disabled": [], "opted": []})
    host.plugins = {"twitch": SimpleNamespace(id="twitch", folder=PLUGINS / "twitch"), "downloaded": SimpleNamespace(id="downloaded", folder=downloaded)}
    req = SimpleNamespace(app={"host": host}, query={"ids": "twitch,downloaded,unknown"}, match_info={"pid": "twitch", "file": "widget.js"})
    with mock.patch.object(host, "enabled", lambda plugin: False), mock.patch.object(host, "relayed", dict):
        assert set(json.loads((await catalogue_widgets(req)).text)) == {"twitch"}, "a downloaded extension offers no code while it is off"
        assert (await extension_file(req)).status == 200, "the catalogue draws a page before its extension is on"
        req.match_info["pid"] = "downloaded"
        try:
            served = (await extension_file(req)).status
        except web.HTTPException as e:
            served = e.status
        assert served == 404


def check_queue():
    queue, first = ScreenQueue(), {"a": 1}
    queue.put_nowait(("state", first))
    for n in range(500):
        queue.put_nowait(("state", {"b": n}))
    assert queue.qsize() == 1 and first == {"a": 1}, "a stalled screen keeps one message"
    queue.put_nowait(("deck", {}))
    queue.put_nowait(("state", {"a": 2}))
    assert [queue.get_nowait() for _ in range(3)] == [("state", {"a": 1, "b": 499}), ("deck", {}), ("state", {"a": 2})]


def check_winrt():
    from dashhub.platform.windows import winrt

    winrt.trim(DATA / "extensions")
    from winsdk.windows.ui.notifications.management import UserNotificationListener  # noqa: F401

    assert "winsdk.windows.applicationmodel" in sys.modules and "winsdk.windows.devices.bluetooth" not in sys.modules
    from winsdk.windows.devices.radios import Radio  # noqa: F401

    before = list(sys.meta_path)
    sys.meta_path.remove(winrt._Trim)
    own = DATA / "extensions" / "mine"
    own.mkdir(parents=True)
    (own / "plugin.py").write_text("from winsdk.windows.ui import Color")
    winrt.trim(DATA / "extensions")
    assert winrt._Trim not in sys.meta_path, "an installed extension that uses winsdk gets all of it"
    sys.meta_path[:] = before


asyncio.run(check_toggles())
asyncio.run(check_profiles_without_hardware())
asyncio.run(check_catalogue_code())
check_queue()
if sys.platform == "win32":
    check_winrt()
print("built-in extensions off: ok")

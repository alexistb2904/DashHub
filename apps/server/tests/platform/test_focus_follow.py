import asyncio
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SERVER = Path(__file__).resolve().parents[2]
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
sys.path.insert(0, str(SERVER))

from dashhub.builtin import system  # noqa: E402
from dashhub.platform import focus  # noqa: E402

TICK = 0.01


async def main():
    front, reads, heard, asked = {"app": "code.exe"}, [], [], {"focus": False}

    async def foreground(fullscreen=False, details=False):
        reads.append(details)
        return focus.Window(front["app"], False, 1, "title" if details is True else "", "w" if details else "")

    host = SimpleNamespace(deck={"pages": [], "profiles": [{"anyFullscreen": True, "apps": []}]}, clients={"screen"}, watched=lambda: True, usage=SimpleNamespace(waits=lambda plugin: False, reads=lambda *keys, strict: asked["focus"]), enabled=lambda plugin: True, profiles=lambda: host.deck["profiles"],
                           state={"system": {}}, set_state=lambda key, value: host.state.update({key: value}))
    probe = system.System.__new__(system.System)
    probe.host, probe.front, probe.focus_listeners = host, {}, {}
    wake = asyncio.Event()
    probe.focus_wake = wake
    probe.subscribe_focus(lambda window, at: heard.append(window), details=True)
    with mock.patch.object(focus, "foreground", foreground), mock.patch.object(focus, "poll_every", lambda _: TICK), \
            mock.patch.object(system, "WATCH_EVERY", 0.2):
        task = asyncio.create_task(probe._follow(wake))
        await asyncio.sleep(0.5)
        titled = reads.count(True)
        assert len(reads) > 15 and 2 <= titled <= 5, reads
        assert len(heard) == titled and all(w.title == "title" for w in heard)
        assert host.state["system"] == {"focus": "code.exe", "fullscreen": False}

        before = len(heard)
        front["app"] = "game.exe"
        await asyncio.sleep(5 * TICK)
        assert heard[before].app == "game.exe" and heard[before].title == "title", "an app change is read in full at once"
        assert host.state["system"]["focus"] == "game.exe"

        before = len(heard)
        wake.set()
        await asyncio.sleep(3 * TICK)
        assert len(heard) > before, "a focus event delivers at once"

        host.deck["profiles"].clear()
        await asyncio.sleep(0.3)
        assert "focus" not in host.state["system"], "nobody asks for it"
        asked["focus"] = True
        wake.set()
        await asyncio.sleep(5 * TICK)
        assert host.state["system"]["focus"] == "game.exe", "a condition is enough, without a profile"
        task.cancel()


async def programs():
    from dashhub.extensions.usage import OPEN_APP

    asked = frozenset(OPEN_APP.findall('{"path": "system.open.cs2", "op": "true"}, {"path": "system.open.my_game"}, {"path": "system.open."}'))
    assert asked == {"cs2", "my_game"}
    probe = system.System.__new__(system.System)
    probe.launches = focus.LaunchWatch()
    probe.host = SimpleNamespace(usage=SimpleNamespace(open_apps=asked), profiles=lambda: [])
    with mock.patch.object(focus, "running_names", lambda: {"my.game", "explorer"}):
        assert await probe._programs() == {"profile_launches": {}, "open": {"cs2": False, "my_game": True}}
        probe.host.usage.open_apps = frozenset()
        assert await probe._programs() == {"profile_launches": {}}, "nobody asks, nothing is listed"


asyncio.run(programs())
asyncio.run(main())
print("focus follow: ok")

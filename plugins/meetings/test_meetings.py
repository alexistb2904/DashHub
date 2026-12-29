import asyncio
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()

from dashhub.platform.focus import Window  # noqa: E402

spec = importlib.util.spec_from_file_location("meetings_plugin", HERE / "plugin.py")
mt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mt)
mt.SETTLE = 0
mt.sys = type("Sys", (), {"platform": "win32"})

log = []
front = [Window()]
windows = {}


async def foreground(fullscreen=False, details=False):
    return front[0]


def raise_window(app):
    if app not in windows:
        return None
    before = front[0]
    front[0] = windows[app]
    log.append(("raise", app))
    return lambda: (log.append(("restore", before.app)), front.__setitem__(0, before))


mt.focus = type("Focus", (), {"foreground": staticmethod(foreground)})
mt.raise_window = raise_window
mt.press = lambda keys: log.append(("press", keys, front[0].app))
mic, cam = [None], [None]


async def microphone():
    return mic[0]


async def camera():
    return cam[0]


mt.sensors = type("Sensors", (), {"microphone": staticmethod(microphone), "camera": staticmethod(camera)})


class Host:
    def __init__(self):
        self.state = {}

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass


async def refused(call, word):
    try:
        await call
    except RuntimeError as e:
        assert word in str(e), e
        return
    raise AssertionError("no error")


async def main():
    assert mt.kind_of("MSTeams") == mt.kind_of("ms-teams") == mt.kind_of("teams-for-linux") == "teams"
    assert mt.kind_of("Zoom") == mt.kind_of("zoom.us") == mt.kind_of("ZOOM VoiceEngine") == "zoom"
    assert mt.kind_of("chrome") == mt.kind_of("msedge") == mt.kind_of("Firefox") == "browser" and mt.kind_of("obs64") is None
    assert mt.matches("meet", "chrome", "Meet - abc-defg-hij - Google Chrome")
    assert not mt.matches("meet", "chrome", "Inbox - Gmail - Google Chrome") and not mt.matches("meet", "obs", "Meet - x")
    assert mt.matches("zoom", "Zoom", "Zoom Meeting") and not mt.matches("zoom", "Zoom", "Zoom Workplace") and mt.matches("zoom", "zoom.us", "")
    assert mt.matches("teams", "ms-teams", "Weekly sync | Microsoft Teams") and not mt.matches("teams", "chrome", "Microsoft Teams")

    host = Host()
    plugin = mt.Meetings(host, HERE)
    await plugin.start()
    s = lambda: host.state["meetings"]  # noqa: E731
    assert s() == {"in_call": False, "app": None, "mic": None, "camera": None}

    await refused(plugin.mute(), "No call found")
    assert not log

    mic[0], cam[0] = ["Zoom", "Spotify"], []
    host.set_state("meetings", await plugin.poll())
    assert s() == {"in_call": True, "app": "zoom", "mic": True, "camera": False}

    await refused(plugin.mute(), "Bring the Zoom window to the front")
    assert not log

    windows["zoom"] = Window("zoom", title="Zoom Meeting")
    front[0] = Window("code", title="plugin.py")
    for what in ("mute", "camera", "hand", "leave"):
        await getattr(plugin, what)()
    presses = [entry for entry in log if entry[0] == "press"]
    assert presses == [("press", k, "zoom") for k in ("alt+a", "alt+v", "alt+y", "alt+q")], log
    assert log[:3] == [("raise", "zoom"), ("press", "alt+a", "zoom"), ("restore", "code")] and front[0].app == "code"

    log.clear()
    front[0] = Window("ms-teams", title="Standup | Microsoft Teams")
    await plugin.mute()
    await plugin.hand()
    assert log == [("press", "ctrl+shift+m", "ms-teams"), ("press", "ctrl+shift+k", "ms-teams")]

    log.clear()
    front[0] = Window("explorer", title="Downloads")
    windows["meet"] = Window("chrome", title="Meet - abc-defg-hij - Google Chrome")
    for what in ("mute", "camera", "hand"):
        await getattr(plugin, what)(app="meet")
    assert [e[1] for e in log if e[0] == "press"] == ["ctrl+d", "ctrl+e", "ctrl+alt+h"]
    log.clear()
    await refused(plugin.leave(app="meet"), "Google Meet has no shortcut")
    assert not log

    windows["teams"] = Window("chrome", title="Not Teams")
    await refused(plugin.camera(app="teams"), "Bring the Microsoft Teams window to the front")
    assert log == [("raise", "teams"), ("restore", "explorer")] and front[0].app == "explorer"

    mt.sys = type("Sys", (), {"platform": "darwin"})
    log.clear()
    front[0] = Window("zoom.us", title="")
    for what in ("mute", "camera", "hand", "leave"):
        await getattr(plugin, what)(app="zoom")
    front[0] = Window("Google Chrome", title="Meet - abc-defg-hij")
    await plugin.hand()
    assert [e[1] for e in log] == ["cmd+shift+a", "cmd+shift+v", "alt+y", "cmd+w", "ctrl+cmd+h"]
    mt.sys = type("Sys", (), {"platform": "win32"})

    mic[0], cam[0] = ["chrome"], ["chrome"]
    host.set_state("meetings", await plugin.poll())
    assert s() == {"in_call": True, "app": "meet", "mic": True, "camera": True}
    mic[0], cam[0] = ["zoom.us"], [""]
    host.set_state("meetings", await plugin.poll())
    assert s() == {"in_call": True, "app": "zoom", "mic": True, "camera": True}
    mic[0], cam[0] = ["Spotify"], [""]
    host.set_state("meetings", await plugin.poll())
    assert s() == {"in_call": False, "app": None, "mic": False, "camera": False}
    mic[0], cam[0] = ["MSTeams", "chrome"], None
    host.set_state("meetings", await plugin.poll())
    assert s() == {"in_call": True, "app": "teams", "mic": True, "camera": None}

    deck = lambda wide, **w: plugin.stream_deck({"type": "meetings.controls", **w}, wide, 1)["faces"]  # noqa: E731
    host.set_state("meetings", {"in_call": True, "app": "teams", "mic": True, "camera": True})
    assert deck(1)[0]["do"] == [{"do": "meetings.mute", "app": "auto"}] and deck(1)[0]["hold"] == [{"do": "meetings.leave", "app": "auto"}]
    assert [f["icon"] for f in deck(4)] == ["mic", "webcam", "user", "phone-off"] and deck(4)[1]["fill"] == "on"
    assert [f["icon"] for f in deck(3, app="meet")] == ["mic", "webcam", "user"] and "hold" not in deck(2, app="meet")[0]
    host.set_state("meetings", {"in_call": False, "app": None, "mic": False, "camera": False})
    assert deck(4)[3]["off"] and not deck(4)[3]["do"] and "hold" not in deck(1)[0]

    assert set(plugin.declared("action")) == {"mute", "camera", "hand", "leave"}
    assert set(mt.Meetings.widgets[0]["may"]) == {f"meetings.{a}" for a in plugin.declared("action")}


asyncio.run(main())

real = importlib.util.module_from_spec(spec)
spec.loader.exec_module(real)
if sys.platform.startswith("linux"):
    real.focus.backend = lambda env=None, platform=None: None
    assert real.raise_window("zoom") is None
print("meetings: ok")

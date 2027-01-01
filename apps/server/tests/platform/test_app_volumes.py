import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from _pc import Host, Pc, Probe  # noqa: E402
from dashhub.core import i18n  # noqa: E402
from dashhub.platform.pc import controls  # noqa: E402
from dashhub.platform.pc.integration import PcIntegration  # noqa: E402

i18n.set_language("en")


async def mixer():
    found = {"spotify": {"name": "Spotify", "volume": 80, "muted": False, "playing": True, "exe": ""},
             "discord": {"name": "Discord", "volume": 40, "muted": True, "playing": True, "exe": ""},
             "steam": {"name": "steam", "volume": 100, "muted": False, "playing": False, "exe": ""}}
    sent, real = [], (controls.apps, controls.set_app_mute, controls.set_app_volume, controls.sys.platform)

    async def apps():
        return found

    async def set_mute(app, mute):
        if app not in found:
            raise RuntimeError("core.pc_app_not_playing")
        sent.append(("mute", app, mute))
        found[app]["muted"] = mute

    async def set_volume(app, level):
        sent.append(("volume", app, level))
        found[app]["volume"] = level

    controls.apps, controls.set_app_mute, controls.set_app_volume = apps, set_mute, set_volume
    host = Host()
    host.usage = type("Usage", (), {"reads": lambda self, pid, *keys, strict=False: "mixer" in keys, "changed": lambda self: None, "editing": lambda self: False})()
    plugin = Pc(host, None)
    try:
        await plugin.start()
        plugin.probe = Probe()
        controls.sys.platform = "linux"
        state = await plugin.poll()
        assert state["mixer"] == [{"app": "discord", "name": "Discord", "volume": 0.4, "muted": True},
                                  {"app": "spotify", "name": "Spotify", "volume": 0.8, "muted": False}]
        assert state["apps"] == {"spotify": 0.8, "discord": 0.4, "steam": 1.0}
        assert state["app_muted"] == {"spotify": False, "discord": True, "steam": False}
        await plugin.app_mute("spotify")
        await plugin.app_mute("discord")
        await plugin.app_volume("spotify", 25)
        assert sent == [("mute", "spotify", True), ("mute", "discord", False), ("volume", "spotify", 25)]
        found["steam"]["playing"] = True
        state = await plugin.poll()
        assert [(c["app"], c["volume"], c["muted"]) for c in state["mixer"]] == [("discord", 0.4, False), ("spotify", 0.25, True), ("steam", 1.0, False)]
        try:
            await plugin.app_mute("nothing")
            raise AssertionError("no error")
        except RuntimeError as e:
            assert "isn't playing sound" in str(e), e
        meta = plugin.declared("control")["app_level"][0]
        assert meta["muted"] == "windows.app_muted.{app}" and meta["tap"] == "windows.app_mute"
        controls.sys.platform = "darwin"
        assert (await plugin.poll())["mixer"] is None
        await plugin.stop()
    finally:
        controls.apps, controls.set_app_mute, controls.set_app_volume, controls.sys.platform = real

    from dashhub.hosting.permissions import shared_state

    assert shared_state({"windows": {"volume": 0.5, "mixer": [], "app_muted": {}, "apps": {}}}) == {"windows": {"volume": 0.5}}
    assert next(w for w in PcIntegration.widgets if w["type"] == "windows.mixer")["may"] == ["windows.app_volume", "windows.app_mute"]


class FakeSession:
    def __init__(self, log, name, *state):
        self.log, self.name, self.state, self.pid = log, name, state, 1

    def read(self):
        return self.state

    def set(self, level=None, mute=None):
        if level is not None:
            self.state = (level, *self.state[1:])
            self.log.append(("volume", self.name, round(level * 100)))
        if mute is not None:
            self.log.append(("mute", self.name, mute))


def fake_playing(log):
    sessions = [FakeSession(log, "Spotify.exe", 0.8, False, True), FakeSession(log, "Discord.exe", 0.4, True, True),
                FakeSession(log, "Discord.exe", 0.4, True, True), FakeSession(log, "steam.exe", 1.0, False, False)]
    return lambda **_: [(s, SimpleNamespace(exe=lambda: ""), s.name.removesuffix(".exe")) for s in sessions]


def stale_windows_sessions():
    """An app can exit between looking up its PID and reading its name."""
    import psutil

    log = []
    sessions = [FakeSession(log, name, 0.5, False, True) for name in ("Gone.exe", "Protected.exe", "Spotify.exe")]
    for pid, session in enumerate(sessions, 1):
        session.pid = pid
    gone, protected = Mock(), Mock()
    gone.name.side_effect = psutil.NoSuchProcess(1)
    protected.name.side_effect = psutil.AccessDenied(2)
    processes = {1: gone, 2: protected, 3: SimpleNamespace(name=lambda: "Spotify.exe", exe=lambda: "")}
    sound = SimpleNamespace(sessions=lambda **_: sessions)
    with patch.dict(sys.modules, {"dashhub.platform.windows.sound": sound}), patch.object(psutil, "Process", processes.get):
        assert set(controls._windows_sessions()) == {"spotify"}
        assert controls._windows_set("spotify", 25)
        assert controls._windows_set("spotify", mute=True)
        assert log == [("volume", "Spotify.exe", 25), ("mute", "Spotify.exe", True)]


def closed_players():
    """An app that closes while the visualizer lists or opens it leaves the others alone."""
    import psutil

    from dashhub.platform.windows import sound

    def program(name, parent=None):
        def read(answer):
            if isinstance(answer, Exception):
                raise answer
            return answer

        return SimpleNamespace(pid=name, name=lambda: read(name), parent=lambda: read(parent), is_running=lambda: True)

    processes = {4: program(psutil.NoSuchProcess(4)), 8: program(psutil.AccessDenied(8)),
                 12: program("Spotify.exe", program("Spotify.exe", program(psutil.AccessDenied(1))))}
    real = sound.ask, sound.value, sound.SOUND, sound.OPENER, psutil.Process
    counts = iter([1, 3, *processes] * 2)
    try:
        sound.ask, sound.value = lambda *_: None, lambda *_: next(counts)
        sound.SOUND = sound.Sound()
        sound.SOUND.enumerator = lambda: None
        sound.OPENER = lambda: SimpleNamespace(open=lambda pid: ("client", pid))
        psutil.Process = processes.get
        assert [name for _, name in sound.players()] == ["Spotify"]
        assert sound.client_of("app", "Spotify")[0] == ("client", "Spotify.exe")
    finally:
        sound.ask, sound.value, sound.SOUND, sound.OPENER, psutil.Process = real


def windows_sound():
    """The default devices are kept until Windows says that one changed, and found again when a kept one no longer answers."""
    from dashhub.platform.windows import sound

    kept, asked, real = sound.Sound(), [], sound.ask
    kept.enumerator = lambda: "devices"
    try:
        sound.ask = lambda call, *args: asked.append(args) or f"item {len(asked)}"
        speakers, before = kept.default(0)
        assert speakers.item == "item 1" and speakers.volume == speakers.volume == "item 2" and not before and kept.default(0) == (speakers, True)
        assert not kept.default(1)[1] and kept.default(0)[1] and len(asked) == 3, "the microphone is kept beside the speakers"
        assert not kept.default(0, 0)[1], "a change to the volume can ask again"
        this = sound.P(sound.c.addressof(kept.listener))
        sound.method(6, sound.w.DWORD, sound.w.DWORD, sound.P)(this, 0, 1, None)
        assert kept.changed and not kept.default(0)[1] and kept.default(0)[1], "Windows named another default device"
        out = sound.P()
        sound.method(0, sound.P, sound.P)(this, sound.NOTICES, sound.c.byref(out))
        assert out.value == this.value

        def job(device):
            jobs.append(device)
            if len(jobs) == 1:
                raise OSError("the device is gone")
            return device

        jobs = []
        assert kept.use(job) == jobs[1] != jobs[0]
        jobs, kept.changed = [], True
        try:
            kept.use(job)
            raise AssertionError("no error")
        except OSError:
            assert len(jobs) == 1, "a device that was just found is not tried twice"
    finally:
        sound.ask = real


SINK_INPUTS = [
    {"index": 1, "mute": False, "corked": False, "properties": {"application.name": "Spotify"}, "volume": {"front-left": {"value_percent": "80%"}}},
    {"index": 2, "mute": True, "corked": False, "properties": {"application.name": "Discord"}, "volume": {"front-left": {"value_percent": "40%"}}},
    {"index": 3, "mute": True, "corked": False, "properties": {"application.name": "Discord"}, "volume": {"front-left": {"value_percent": "40%"}}},
    {"index": 4, "mute": False, "corked": True, "properties": {"application.name": "steam"}, "volume": {"front-left": {"value_percent": "100%"}}},
]


async def app_groups():
    """A group or the other apps move by the same step, through the real Windows and Linux paths, and never change mute."""
    from dashhub.platform import xdg

    assert controls.spread({"a": 80, "b": 40}) == {"a": 0, "b": -40}
    assert controls.shifted({"a": 0, "b": -40}, 60) == {"a": 60, "b": 20}
    assert controls.shifted({"a": 0, "b": -40}, 100) == {"a": 100, "b": 60}
    assert controls.shifted({"a": 0, "b": -70}, 50) == {"a": 50, "b": 0}
    assert controls.shifted({"a": 0}, 140) == {"a": 100}

    real = (controls._run, controls.sys.platform, xdg.which, controls._playing)
    log = []

    async def run(*cmd, timeout=10):
        if cmd[:3] == ("pactl", "-f", "json"):
            return json.dumps(SINK_INPUTS)
        log.append(cmd[1:])
        return ""

    try:
        controls._run, xdg.which = run, lambda name: f"/usr/bin/{name}"
        for platform in ("linux", "win32"):
            log.clear()
            controls.sys.platform = platform
            if platform == "win32":
                controls._playing = fake_playing(log)
            plugin = Pc(Host(), None)
            await plugin.start()
            plugin.probe = Probe()

            await plugin.app_level(0.6, target="group", apps=["spotify", "discord", "gone_432197"])
            if platform == "linux":
                assert log == [("set-sink-input-volume", "1", "60%"), ("set-sink-input-volume", "2", "20%"),
                               ("set-sink-input-volume", "3", "20%")], log
            else:
                assert log == [("volume", "Spotify.exe", 60), ("volume", "Discord.exe", 20), ("volume", "Discord.exe", 20)], log
            assert plugin.data["apps"]["spotify"] == 0.6 and plugin.data["apps"]["discord"] == 0.2

            log.clear()
            await plugin.app_level(0.5, target="others", skip=["spotify"])
            touched = {entry[1] for entry in log}
            assert touched == ({"2", "3"} if platform == "linux" else {"Discord.exe"}), f"others: only the playing apps no slider sets: {log}"
            assert all("mute" not in entry[0] for entry in log), "moving a group never changes mute"

            log.clear()
            await plugin.app_level(0.3, app="spotify")
            assert len(log) == 1 and log[0][-1] in ("30%", 30), f"a slider for one app works as before: {log}"

            try:
                await plugin.app_level(0.5, target="others", skip=["spotify", "discord"])
                raise AssertionError("no error")
            except RuntimeError as e:
                assert "none of them is playing" in str(e), e
            await plugin.stop()
    finally:
        controls._run, controls.sys.platform, xdg.which, controls._playing = real

    mix = {"loud": {"name": "Loud", "volume": 80, "muted": False, "playing": True, "exe": ""},
           "soft": {"name": "Soft", "volume": 40, "muted": True, "playing": True, "exe": ""}}
    real = (controls.apps, controls.set_app_volume, controls.sys.platform)

    async def apps():
        return mix

    async def set_volume(app, level):
        mix[app]["volume"] = level

    try:
        controls.apps, controls.set_app_volume, controls.sys.platform = apps, set_volume, "linux"
        plugin = Pc(Host(), None)
        await plugin.start()
        group = {"target": "group", "apps": ["loud", "soft"]}
        await plugin.app_level(0.2, **group)
        assert (mix["loud"]["volume"], mix["soft"]["volume"]) == (20, 0)
        await plugin.app_level(0.8, **group)
        assert (mix["loud"]["volume"], mix["soft"]["volume"]) == (80, 40), "an app held at 0 gets its distance back"
        mix["soft"]["volume"] = 70
        await plugin.app_level(0.5, **group)
        assert (mix["loud"]["volume"], mix["soft"]["volume"]) == (50, 40), "a volume changed elsewhere sets the new mix"
        assert mix["soft"]["muted"] is True
        controls.sys.platform = "darwin"
        try:
            await plugin.app_level(0.5, **group)
            raise AssertionError("no error")
        except RuntimeError as e:
            assert "macOS" in str(e), e
        await plugin.stop()
    finally:
        controls.apps, controls.set_app_volume, controls.sys.platform = real

    from dashhub.dashboard import deck

    cfg = {"pages": [{"id": "p", "widgets": [
        {"id": "a", "type": "slider", "control": "windows.app_level", "app": "spotify"},
        {"id": "b", "type": "slider", "control": "windows.app_level", "target": "group", "apps": ["discord", "chrome"]},
        {"id": "c", "type": "slider", "control": "windows.app_level", "target": "others", "skip": ["evil_432197"]},
        {"id": "d", "type": "slider", "control": "windows.app_level", "app": "obs", "machine": "pc:other"},
        {"id": "e", "type": "stack", "children": [{"id": "f", "type": "button", "holdSlider": {"control": "windows.app_level", "app": "vlc"}}]},
        {"id": "g", "type": "slider", "control": "windows.volume"}]},
        {"id": "q", "widgets": [{"id": "h", "type": "slider", "control": "windows.app_level", "app": "teams"}]}]}
    widgets = {w["id"]: w for w in deck.tiles.every(cfg)}
    assert deck.with_others(cfg, "c", widgets["c"])["skip"] == ["chrome", "discord", "spotify", "vlc"], "same page, same PC, stacks and hold sliders included"
    assert "skip" not in deck.with_others(cfg, "a", {**widgets["a"], "skip": ["x"]}), "a saved skip is never trusted"
    assert deck.with_others(cfg, "f", {"control": "windows.app_level", "target": "others"})["skip"] == ["chrome", "discord", "spotify"]

    import types

    from dashhub.stream_deck import keyart

    meta = {"value": "windows.apps.{app}", "muted": "windows.app_muted.{app}", "pool": "windows.playing", "fields": [{"key": "target", "default": "app"}]}
    screen = types.SimpleNamespace(deck={}, mirror=types.SimpleNamespace(deck=cfg), controls={"windows.app_level": (meta, None)}, state={"windows": {
        "apps": {"spotify": 0.8, "discord": 0.4, "chrome": 0.9, "obs": 0.5}, "app_muted": {"spotify": True, "discord": True},
        "playing": ["chrome", "discord", "obs", "spotify"]}})
    level, muted, _ = keyart.level_of(screen, {"control": "windows.app_level", "target": "group", "apps": ["spotify", "discord", "gone"]})
    assert (round(level, 2), muted) == (0.8, True), "a Stream Deck slider shows the loudest of its group, muted when all are"
    level, muted, _ = keyart.level_of(screen, widgets["c"])
    assert (round(level, 2), muted) == (0.5, False), "other apps on a Stream Deck leave out what the page's other sliders set"


stale_windows_sessions()
asyncio.run(mixer())
asyncio.run(app_groups())
if sys.platform == "win32":
    windows_sound()
    closed_players()
print("app volumes: ok")

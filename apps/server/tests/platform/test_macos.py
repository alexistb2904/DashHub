"""macOS contract tests, with macOS and PyObjC. Never inject real input, change the volume/default device or modify the general clipboard."""
import asyncio
import importlib
import os
import plistlib
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

if sys.platform != "darwin":
    print("macOS native tests: skipped on this platform")
    raise SystemExit(0)

SERVER = Path(__file__).resolve().parents[2]
ROOT = SERVER.parents[1]
sys.path.insert(0, str(SERVER))
sys.path.insert(0, str(ROOT / "plugins"))

import objc
from AppKit import NSPasteboard
from PIL import Image

from _macos import load, raises
from dashhub.platform.macos import coreaudio as ca, hardware as machardware, input as minput, layout as maclayout, permissions as macpermissions
from dashhub.builtin import BUILTIN
from dashhub.platform.macos import builtin as macos


def test_input():
    native = maclayout.mapping()
    assert native and all(key in native for key in ("a", "c", "z"))
    assert minput.KEYS["a"] == 0 and minput.KEYS["y"] == 16 and minput.KEYS["t"] == 17
    with mock.patch.object(minput, "AXIsProcessTrusted", return_value=False), mock.patch.object(minput, "_post") as post:
        raises(PermissionError, minput.hotkey, "cmd+c")
        raises(PermissionError, minput.media_key, "mediaplay")
        post.assert_not_called()
    with mock.patch.object(minput, "require_access"), mock.patch.object(maclayout, "mapping", return_value={"c": (8, ())}), mock.patch.object(minput, "_post") as post:
        minput.hotkey("cmd+c")
        assert post.call_count == 4
        post.reset_mock()
        minput.type_text("é😀")
        assert post.call_count == 4
        post.reset_mock()
        minput.hotkey("medianext")
        assert post.call_count == 2 and all(call.args[0] is not None for call in post.call_args_list)
    event = minput._media_event(minput.MEDIA_KEYS["mediaplay"], True)
    assert event.type() == minput.SYSTEM_DEFINED and event.subtype() == minput.AUX_CONTROL_BUTTONS
    assert event.data1() == (16 << 16) | (0xA << 8)
    with mock.patch.object(minput, "require_access"), mock.patch.object(maclayout, "mapping", return_value={"a": (12, ()), "1": (18, ("shift",))}), mock.patch.object(minput, "_key") as key:
        minput.hotkey("cmd+a")
        assert key.call_args_list[1].args[0] == 12
        key.reset_mock()
        minput.hotkey("cmd+1")
        assert key.call_args_list[1].args[0] == minput.MODS["shift"][0]
        assert key.call_args_list[2].args[0] == 18


def test_permissions():
    status = macpermissions.status()
    assert status["macos"] and isinstance(status["accessibility"], bool)
    assert status["network"] is None and status["automation"] is None
    with mock.patch.object(macpermissions.subprocess, "run") as run:
        raises(ValueError, macpermissions.open_pane, "unknown")
        run.assert_not_called()
        macpermissions.open_pane("accessibility")
        assert run.call_args.args[0][0] == "/usr/bin/open"


def test_apps():
    assert {"windows", "keyboard", "mouse"} <= {cls.id for cls in BUILTIN}
    mac = next(cls for cls in BUILTIN if cls.id == "windows")
    assert getattr(mac.audio_device, "_dh", {}).get("id") == "audio_device"
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "Example.app"
        (path / "Contents").mkdir(parents=True)
        (path / "Contents" / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": "com.example.Test", "CFBundleName": "Example"}))
        assert macos.process_of(path) == "com.example.test"
        assert macos._entry(path)["name"] == "Example"
    assert macos.installed_apps(), "No macOS system applications discovered"
    picture = macos.app_icon(macos.installed_apps()[0]["path"])
    assert picture[:4] == b"\x89PNG" and int.from_bytes(picture[16:20], "big") >= 128, "The icon of an app is too small for a dock"


def test_audio():
    # The real HAL loads and reads without changing anything (CI runners may have no audio device).
    assert ca.hal() is not None
    assert isinstance(ca.devices(), list) and isinstance(ca.default_values(), set)
    state = macos.volume_state()
    assert len(state) == 3 and all(v is None or 0 <= v <= 1 for v in (state[0], state[2]))
    assert isinstance(machardware.temperatures(), dict)

    with mock.patch.object(macos, "_script", return_value="42|false|20"):
        assert macos._osascript_state() == (0.42, False, 0.2)
    with mock.patch.object(macos, "_script", return_value="missing value|missing value|20"):
        assert macos._osascript_state() == (None, None, 0.2)
    with mock.patch.object(macos.coreaudio, "set_volume", return_value=True), mock.patch.object(macos, "_script") as script:
        macos.set_volume(5)
        script.assert_not_called()
    with mock.patch.object(macos.coreaudio, "set_volume", return_value=False), mock.patch.object(macos, "_script") as script:
        macos.set_volume(5)
        script.assert_called_once_with("set volume output volume 100")
    with mock.patch.object(macos.coreaudio, "set_mute", return_value=False), mock.patch.object(macos, "_script") as script:
        macos.set_mute(True)
        script.assert_called_once_with("set volume output muted true")
    with mock.patch.object(macos, "volume_state", return_value=(None, None, 0.2)):
        raises(RuntimeError, macos._master_volume)

    states = [(0.5, False, 0.4), (0.5, False, 0.0), (0.5, False, 0.0), (0.5, False, 0.4)]
    with mock.patch.object(macos, "volume_state", side_effect=states), \
            mock.patch.object(macos.coreaudio, "default_device", return_value=9), \
            mock.patch.object(macos.coreaudio, "mute", return_value=False), \
            mock.patch.object(macos.coreaudio, "can_set_volume", return_value=True), \
            mock.patch.object(macos.coreaudio, "set_volume", return_value=True) as set_volume, \
            mock.patch.object(macos, "_script") as script:
        assert macos._master_volume(mute=True, microphone=True) == (0.0, True)
        assert macos._master_volume(mute=False, microphone=True) == (0.4, False)
        assert [c.args[1] for c in set_volume.call_args_list] == [0, 0.4]
        script.assert_not_called()
    with mock.patch.object(macos, "volume_state", return_value=(0.5, False, None)), \
            mock.patch.object(macos.coreaudio, "default_device", return_value=9), \
            mock.patch.object(macos.coreaudio, "mute", side_effect=[False, True]), \
            mock.patch.object(macos.coreaudio, "can_mute", return_value=True), \
            mock.patch.object(macos.coreaudio, "can_set_volume", return_value=False), \
            mock.patch.object(macos.coreaudio, "set_mute", return_value=True) as set_mute:
        assert macos._master_volume(mute=True, microphone=True) == (None, True)
        set_mute.assert_called_once_with(9, True, True)

    found = [{"id": 1, "uid": "spk", "name": "Speakers", "output": True, "input": False},
             {"id": 2, "uid": "set", "name": "Headset", "output": True, "input": True}]
    with mock.patch.object(macos.coreaudio, "devices", return_value=found):
        assert macos.audio_devices() == ([("spk", "Speakers"), ("set", "Headset")], [("in:set", "Headset")])
    with mock.patch.object(macos.coreaudio, "set_default", return_value=None):
        raises(RuntimeError, macos.default_devices, "gone")


def test_clipboard():
    plugin = load("mac_clipboard_test", ROOT / "plugins/clipboard/plugin.py")
    backend = plugin.MacOS()
    with objc.autorelease_pool(), tempfile.TemporaryDirectory() as temp:
        board = NSPasteboard.pasteboardWithUniqueName()
        backend.board = SimpleNamespace(generalPasteboard=lambda: board)
        try:
            backend.clear()
            first = backend.seq()
            backend.set_text("DashHub é 😀")
            assert backend.seq() != first
            assert backend.text() == "DashHub é 😀"
            assert plugin.kind(backend.formats()) == "text"
            path = Path(temp) / "test.png"
            Image.new("RGB", (4,4)).save(path)
            backend.set_image(str(path))
            assert plugin.kind(backend.formats()) == "image"
            backend.set_files([str(path)])
            assert plugin.kind(backend.formats()) == "files"
            assert len(backend.files()) == 1
        finally:
            board.releaseGlobally()


class FakeCli:
    exe = "/opt/homebrew/bin/nowplaying-cli"

    def __init__(self, state=None, fail=False):
        self.state, self.fail, self.commands = state, fail, []

    def read(self):
        return self.state

    def command(self, operation, seconds=None):
        if self.fail:
            raise RuntimeError("nowplaying-cli failed")
        self.commands.append((operation, seconds))

    def artwork(self):
        return b"art", "image/png"


def test_media():
    media = importlib.import_module("media.macos")
    sep = media.SEPARATOR
    data = media.parse("Spotify", sep.join(["playing","Song","Artist","120000","15.5",""]))
    assert data["dur"] == 120 and data["pos"] == 15.5 and data["playing"]
    assert media.parse("Music", sep.join(["paused","Song","Artist","120","2",""]))["dur"] == 120
    assert media.parse("Music", "") is None

    def backend_with(cli):
        backend = media.Backend(None)
        backend.cli, backend.cli_checked = cli, 1e20
        return backend

    async def verify():
        with mock.patch.object(media, "find_cli", return_value=None):
            backend = media.Backend(None)
            for app, command in (("Music", "stop"), ("Spotify", "pause")):
                with mock.patch.object(backend, "read", new_callable=mock.AsyncMock, return_value={"app": app}), mock.patch.object(media, "tell") as tell:
                    await backend.stop(app)
                    tell.assert_called_once_with(app, command)
            with mock.patch.object(media, "running", return_value=[]), mock.patch.object(media, "tell") as tell:
                assert await backend.read("Music") is None
                tell.assert_not_called()
            with mock.patch.object(media, "running", return_value=[]), mock.patch.object(media, "media_key") as key:
                await backend.next("Music")
                key.assert_called_once_with("next")
            with mock.patch.object(media, "running", return_value=[]), mock.patch.object(media, "media_key", side_effect=PermissionError):
                try:
                    await backend.toggle("Music")
                except RuntimeError as error:
                    assert "nowplaying-cli" in str(error)
                else:
                    raise AssertionError("Media key without Accessibility must fail")
            with mock.patch.object(media, "running", return_value=[]), mock.patch.object(media, "media_key") as key:
                raises_async = False
                try:
                    await backend.seek("Music", 10)
                except RuntimeError:
                    raises_async = True
                assert raises_async and not key.called

        safari = {"title": "Clip", "artist": "", "playing": True, "pos": 3.0, "dur": 60.0, "app": "Safari",
                  "timed": True, "source": media.NOWPLAYING}
        cli = FakeCli(safari)
        backend = backend_with(cli)
        with mock.patch.object(media, "running", return_value=["Spotify"]), mock.patch.object(media, "read_player") as script:
            assert (await backend.read("Spotify"))["app"] == "Safari"
            script.assert_not_called()
            await backend.seek("Spotify", 12)
            await backend.toggle("Spotify")
            assert cli.commands == [("seek", 12.0), ("toggle", None)]
            assert await backend.art("Spotify") == (b"art", "image/png")
        helper = FakeCli({**safari, "source": media.MEDIAREMOTE, "app": "Chrome"})
        helper.usable = lambda: True
        helper.helper = SimpleNamespace(close=mock.Mock())
        backend = backend_with(FakeCli(safari))
        backend.options, backend.helper = (lambda: {"mediaremote": True}), helper
        with mock.patch.object(media, "running", return_value=[]):
            assert (await backend.read("Music"))["app"] == "Chrome"
            await backend.next("Music")
            assert helper.commands == [("next", None)] and backend.cli.commands == []
            backend.options = lambda: {}
            backend.reset()
            assert (await backend.read("Music"))["app"] == "Safari" and helper.helper.close.called
        backend = backend_with(FakeCli(safari, fail=True))
        with mock.patch.object(media, "running", return_value=[]), mock.patch.object(media, "media_key") as key:
            await backend.prev("Music")
            key.assert_called_once_with("prev")
        spotify = {**safari, "app": "Spotify", "timed": False}
        exact = {"title": "Song", "artist": "A", "playing": True, "pos": 42.0, "dur": 100.0, "app": "Spotify", "art_url": ""}
        backend = backend_with(FakeCli(spotify))
        with mock.patch.object(media, "running", return_value=["Spotify"]), mock.patch.object(media, "read_player", return_value=exact), \
                mock.patch.object(media, "tell") as tell:
            assert (await backend.read("Music"))["pos"] == 42.0
            await backend.next("Music")
            tell.assert_called_once_with("Spotify", "next track")
    asyncio.run(verify())


def test_system_apis():
    import ctypes
    import wave
    from dashhub.core import i18n
    from dashhub.builtin import brightness
    from dashhub.platform.macos import activity, player
    from dashhub.platform.pc import controls

    assert set(macos.audio_defaults()) == {"pc", "mic"}
    assert isinstance(ca.process_pids(ca.RECORDING), list) and isinstance(ca.process_pids(ca.PLAYING), list)
    assert activity.camera_on() in (True, False)
    assert activity.app_name(os.getpid()) and activity.app_names([os.getpid()]) == []
    assert activity.responsible(os.getpid()) > 0
    assert brightness.mac_panel() is not None and isinstance(brightness.mac_displays(), dict)
    from dashhub.platform.macos import ddc
    assert isinstance(ddc.screens.levels(), list)
    assert hasattr(ctypes.CDLL(controls.IOBLUETOOTH), "IOBluetoothPreferenceSetControllerPowerState")
    assert hasattr(ctypes.CDLL(macos.LOGIN), "SACLockScreenImmediate")
    assert i18n.mac_language() in i18n.LANGUAGES
    with mock.patch.object(macos.xdg, "spawn") as spawn:
        macos.run_as_admin("touch '/tmp/a b'")
        args = spawn.call_args.args[0]
        assert args[0] == "/usr/bin/osascript" and args[-2:] == ["--", "touch '/tmp/a b'"]

    async def sounds():
        with tempfile.TemporaryDirectory() as temp:
            tone, broken = Path(temp) / "tone.wav", Path(temp) / "broken.mp3"
            with wave.open(str(tone), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(22050)
                w.writeframes(b"\0\0" * 11025)
            broken.write_bytes(b"not a sound")
            stop, done = await player.play_file(broken, "", 0)
            assert await asyncio.wait_for(done, 2) is False
            if not any(d["output"] for d in ca.devices()):
                return
            stop, done = await player.play_file(tone, "", 0)
            assert not done.done()
            assert await asyncio.wait_for(done, 5) is True
            stop, done = await player.play_file(tone, "", 0)
            stop()
            assert await asyncio.wait_for(done, 1) is True

    asyncio.run(sounds())


def test_apple_apps():
    from EventKit import EKEventStore

    from dashhub.platform.macos import eventkit

    assert isinstance(eventkit.allowed(eventkit.EVENTS), bool) and isinstance(eventkit.allowed(eventkit.REMINDERS), bool)
    for name in ("requestAccessToEntityType_completion_", "calendarsForEntityType_", "fetchRemindersMatchingPredicate_completion_", "saveReminder_commit_error_",
                 "predicateForEventsWithStartDate_endDate_calendars_", "predicateForIncompleteRemindersWithDueDateStarting_ending_calendars_"):
        assert hasattr(EKEventStore, name), name
    ident = "8A2B3C4D-0000-4000-8000-1234567890AB"
    with mock.patch.object(macos, "_run", return_value=f"Movie (night) ({ident})\nold one"):
        assert macos.shortcuts() == [(ident, "Movie (night)"), ("old one", "old one")]
    with tempfile.TemporaryDirectory() as temp:
        fake = Path(temp) / "shortcuts"
        fake.write_text('#!/bin/sh\n[ "$3" = good ] || { echo "no such shortcut" >&2; exit 1; }\n')
        fake.chmod(0o755)
        with mock.patch.object(macos, "SHORTCUTS", str(fake)):
            macos.run_shortcut("good")
            raises(RuntimeError, macos.run_shortcut, "bad")


test_input()
test_permissions()
test_system_apis()
assert isinstance(machardware.controllers(), list)
test_apps()
test_audio()
test_clipboard()
test_media()
test_apple_apps()
print("macOS native tests: ok")

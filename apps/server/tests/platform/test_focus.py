import asyncio
import os
import sys
from pathlib import Path
from unittest import mock

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.platform import focus  # noqa: E402

pick = focus.backend
assert pick({}, "win32") == "windows" and pick({}, "darwin") == "mac" and pick({}, "freebsd14") is None
assert pick({"HYPRLAND_INSTANCE_SIGNATURE": "x", "XDG_SESSION_TYPE": "wayland"}, "linux") == "hyprland"
assert pick({"SWAYSOCK": "/run/sway.sock", "WAYLAND_DISPLAY": "wayland-1"}, "linux") == "sway"
assert pick({"XDG_SESSION_TYPE": "wayland", "XDG_CURRENT_DESKTOP": "KDE"}, "linux") == "kwin"
assert pick({"XDG_SESSION_TYPE": "wayland", "XDG_CURRENT_DESKTOP": "ubuntu:GNOME"}, "linux") == "gnome"
assert pick({"XDG_SESSION_TYPE": "wayland", "XDG_CURRENT_DESKTOP": "COSMIC"}, "linux") is None
assert pick({"XDG_SESSION_TYPE": "x11", "XDG_CURRENT_DESKTOP": "KDE", "DISPLAY": ":0"}, "linux") == "x11"
assert pick({"WAYLAND_DISPLAY": "wayland-0", "DISPLAY": ":0", "XDG_CURRENT_DESKTOP": "GNOME"}, "linux") == "gnome"
assert pick({}, "linux") is None

assert focus.xprop_window("_NET_ACTIVE_WINDOW(WINDOW): window id # 0x3e00007") == "0x3e00007"
assert focus.xprop_window("_NET_ACTIVE_WINDOW(WINDOW): window id # 0x0") == "" and focus.xprop_window("") == ""
assert focus.xprop_pid("_NET_WM_PID(CARDINAL) = 48213") == 48213 and focus.xprop_pid("_NET_WM_PID:  not found.") == 0
tree = ('{"focused": false, "nodes": [{"type": "workspace", "focused": false, "nodes": [{"pid": 11, "focused": false},'
        ' {"nodes": [{"pid": 22, "focused": true, "name": "private", "fullscreen_mode": 1}]}], "floating_nodes": [{"pid": 33, "focused": false}]}]}')
assert focus.sway_window(tree)["pid"] == 22 and focus.sway_window("oops") == {}
assert focus.lsappinfo_pid('"pid"=612') == 612 and focus.lsappinfo_pid('"pid" = 7') == 7 and focus.lsappinfo_pid("") == 0
assert focus.app_name(r"C:\program files\OBS\obs64.EXE") == "obs64"
assert focus.app_name("/Applications/Visual Studio Code.app") == "visual studio code"
assert focus.bundle_name("/Applications/Visual Studio Code.app/Contents/MacOS/Electron") == "Visual Studio Code"
assert focus.fills_monitor((-1920, 0, 0, 1080), (-1920, 0, 0, 1080))
assert not focus.fills_monitor((-1920, 0, 0, 1040), (-1920, 0, 0, 1080))
screen = (0, 0, 2560, 1440)
assert focus.is_fullscreen("UnityWndClass", 0, False, screen, screen)
assert not focus.is_fullscreen("Chrome_WidgetWin_1", 0xC00000, True, screen, screen)
assert not focus.is_fullscreen("WorkerW", 0, False, screen, screen) and not focus.is_fullscreen("Progman", 0, False, screen, screen)
assert not focus.is_fullscreen("Notepad", 0, False, (0, 0, 1280, 720), screen)

with mock.patch.object(focus.shutil, "which", return_value=True), mock.patch.object(focus, "name_of", return_value="obs"):
    for mode in (False, True, 0, 1, 2, 3):
        with mock.patch.object(focus, "_run", return_value=f'{{"fullscreen": {str(mode).lower()}}}'):
            assert focus._hyprland(True) == focus.Window("obs", mode is True or mode in (2, 3))
    with mock.patch.object(focus, "_run", return_value=tree):
        assert focus._sway(True) == focus.Window("obs", True)
    with mock.patch.object(focus, "_run", side_effect=["window id # 0x10", "_NET_WM_PID(CARDINAL) = 1\n_NET_WM_STATE(ATOM) = _NET_WM_STATE_FULLSCREEN"]):
        assert focus._x11(True) == focus.Window("obs", True)

assert focus.wakes("activewindow>>code,main.py") and focus.wakes("fullscreen>>1") and not focus.wakes("windowtitle>>0x1")
assert focus.wakes('  "change": "focus",') and focus.wakes('"change":"fullscreen_mode"') and not focus.wakes('  "change": "title",')
assert focus.wakes("_NET_ACTIVE_WINDOW(WINDOW): window id # 0x3e00007") and not focus.wakes("")
with mock.patch.object(focus, "backend", return_value="x11"):
    assert focus.poll_every(0.25) == 1 and focus.poll_every(2) == 2
with mock.patch.object(focus, "backend", return_value="windows"):
    assert focus.poll_every(0.25) == 0.25

watch = focus.LaunchWatch()
assert watch.update({"obs64"}, {"obs64"}) == {"obs64": 0}
assert watch.update({"obs64"}, set()) == {"obs64": 0}
started = watch.update({"obs64"}, {"obs64"})["obs64"]
assert started > 0 and watch.update({"obs64"}, {"obs64", "code"})["obs64"] == started
assert watch.update({"obs64", "code"}, {"obs64", "code"})["code"] == 0
assert watch.update({"code"}, {"code"}) == {"code": 0}

if sys.platform == "win32":
    import win32api
    import win32con
    import win32gui
    import win32process

    monitor = (0, 0, 1920, 1080)
    with (mock.patch.object(win32gui, "GetForegroundWindow", return_value=123),
          mock.patch.object(win32process, "GetWindowThreadProcessId", return_value=(0, 456)),
          mock.patch.object(focus, "name_of", return_value="code.exe") as named,
          mock.patch.object(win32api, "MonitorFromWindow", return_value=1),
          mock.patch.object(win32api, "GetMonitorInfo", return_value={"Monitor": monitor}),
          mock.patch.object(win32gui, "GetWindowRect", return_value=monitor),
          mock.patch.object(win32gui, "GetClassName", return_value="Chrome_WidgetWin_1") as cls,
          mock.patch.object(win32gui, "GetWindowPlacement", return_value=(0, win32con.SW_SHOWMAXIMIZED)),
          mock.patch.object(win32gui, "GetWindowLong", return_value=win32con.WS_CAPTION) as style):
        assert focus._windows(True) == focus.Window("code.exe", False)
        style.return_value = 0
        assert focus._windows(True) == focus.Window("code.exe", True)
        cls.return_value = "WorkerW"
        assert focus._windows(True) == focus.Window("code.exe", True) and cls.call_count == 2, "the same window at the same place is not asked everything again"
        focus._full[1] -= focus.FULL_FOR
        assert focus._windows(True) == focus.Window("code.exe", False)
        assert named.call_count == 1

    import threading
    import time
    asyncio.run(focus.watch(lambda: None))
    time.sleep(0.3)
    assert any(t.name == "focus-watch" and t.is_alive() for t in threading.enumerate())

assert focus.name_of(os.getpid()) in ("python.exe", "python", "python3", "python3.11") and focus.name_of(0) == "" and focus.name_of("x") == ""

if sys.platform == "linux":
    import shutil
    import subprocess
    import tempfile
    import time

    import psutil

    with tempfile.TemporaryDirectory() as folder:
        long, started = "very-long-program-name-here", []
        for name in ["with space (x) y", "sho)rt (", long, "éàüéàüéàüéàü", "line\nbreak", "exactly15-chars", "only-14-chars-"]:
            shutil.copy("/bin/sleep", Path(folder, name))
            started.append(subprocess.Popen([Path(folder, name), "60"]))
        # A title the program wrote itself, one with its arguments in the same text, and one that ended and still waits to be read.
        for args in (["another title", "60"], [f"{long} --flag 1", "60"], [Path(folder, long), "0"]):
            started.append(subprocess.Popen(args, executable=Path(folder, long)))
        try:
            until = time.monotonic() + 10
            while psutil.Process(started[-1].pid).status() != psutil.STATUS_ZOMBIE:
                assert time.monotonic() < until
                time.sleep(0.05)
            found = focus.programs()
            assert {p.pid: found[p.pid] for p in started} == {p.pid: focus.whole(psutil.Process(p.pid).name()).lower() for p in started}
            assert found[started[2].pid] == long and found[os.getpid()] == focus.name_of(os.getpid())
        finally:
            for p in started:
                p.kill()
                p.wait()

front = asyncio.run(focus.foreground(fullscreen=True))
assert front is None or (isinstance(front, focus.Window) and front.app == front.app.lower()), front
if front is None:
    assert focus._state["unknown_until"] > 0
print(f"focus: ok ({focus.backend()}: {front!r})")

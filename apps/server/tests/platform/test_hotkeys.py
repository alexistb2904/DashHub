import asyncio
import ctypes
import errno
import os
import queue
import struct
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest import mock

from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.automation import hotkeys

CTRL = frozenset({"ctrl"})
NONE = frozenset()
assert hotkeys.combo({"kind": "keys", "keys": "Control + Shift + A"}) == (frozenset({"ctrl", "shift"}), {"a"})
assert hotkeys.combo({"kind": "keys", "keys": "cmd+f1"}) == (frozenset({hotkeys.SYSTEM}), {"f1"})
assert hotkeys.combo({"kind": "keys", "keys": "ctrl+shift"}) is None and hotkeys.combo({"kind": "keys", "keys": "a+e"}) == (NONE, {"a", "e"})
assert hotkeys.combo({"kind": "click", "button": "left", "keys": "alt"}) == (frozenset({"alt"}), {"mouse:left"})
assert hotkeys.combo({"kind": "click", "button": "left", "keys": "a+mouse:right"}) == (NONE, {"a", "mouse:left", "mouse:right"})
assert hotkeys.combo({"kind": "click", "button": "button6"}) == (NONE, {"mouse:button6"})
assert hotkeys.combo({"kind": "click", "button": "button17"}) is None
assert hotkeys.combo({"kind": "click", "button": "wheel"}) is None and hotkeys.combo({"kind": "keys", "keys": "a+mouse:wheel"}) is None
assert [hotkeys.hold({"hold": h}) for h in (None, "x", -1, 0.5, 90)] == [0, 0, 0, 0.5, 30]
assert [hotkeys.times({"count": c}) for c in (None, "x", 0, 3, 50)] == [1, 1, 1, 3, 9]


async def engine():
    ran, made = [], []

    class Fake:
        def __init__(self, emit, fail, mouse):
            self.emit, self.fail, self.mouse, self.stopped = emit, fail, mouse, False
            made.append(self)

        def stop(self):
            self.stopped = True

    hotkeys.Watch, hotkeys.GAP = Fake, 0.05
    failed = []
    keys = hotkeys.Hotkeys(lambda auto: ran.append(auto["id"]), lambda: failed.append(1))
    autos = [{"id": "one", "trigger": {"kind": "keys", "keys": "Ctrl+F1"}},
             {"id": "two", "trigger": {"kind": "keys", "keys": "ctrl+f1", "count": 2}},
             {"id": "wheel", "trigger": {"kind": "click", "button": "middle", "count": 3}},
             {"id": "off", "enabled": False, "trigger": {"kind": "keys", "keys": "f2"}},
             {"id": "bad", "trigger": {"kind": "keys", "keys": "ctrl+shift"}},
             {"id": "clock", "trigger": {"kind": "time", "keys": "f3"}}]
    keys.sync([autos[5]])
    assert not made, "no listener while no automation waits for a key or a click"
    keys.sync(autos)
    keys.sync(autos)
    assert len(made) == 1 and made[0].mouse

    async def press(*presses, wait=0.01):
        for held, main in presses:
            made[-1].emit(held, main)
        await asyncio.sleep(wait)

    await press((CTRL, "f1"))
    assert ran == [], "one press waits, because a double press of the same shortcut exists"
    await asyncio.sleep(0.08)
    assert ran == ["one"]
    await press((CTRL, "f1"), (CTRL, "f1"), wait=0.1)
    assert ran == ["one", "two"], "the double press must not also count as a single one"
    await press((frozenset(), "f1"), (frozenset({"ctrl", "shift"}), "f1"), (frozenset(), "f2"), (frozenset(), "f3"), wait=0.1)
    assert ran == ["one", "two"], "other modifiers, a paused automation or another trigger kind must not fire"
    wheel = (frozenset(), "mouse:middle")
    await press(wheel, wheel, wait=0.1)
    await press(wheel, wait=0.1)
    assert ran == ["one", "two"], "two clicks, a pause, then one more are not three in a row"
    await press(wheel, wheel, wheel)
    assert ran == ["one", "two", "wheel"]
    await press(wheel, wheel, wheel, wheel, wheel, wheel)
    assert ran == ["one", "two", "wheel", "wheel", "wheel"], "six in a row are two runs of three"
    keys.sync(autos[:2])
    assert made[0].stopped and len(made) == 2 and not made[1].mouse, "the mouse is only listened to while a click trigger exists"
    made[1].fail()
    await asyncio.sleep(0.01)
    assert failed == [1]
    keys.sync([])
    assert made[1].stopped and keys.watch is None


asyncio.run(engine())


async def together():
    ran, ended = [], []

    class Fake:
        def __init__(self, emit, fail, mouse):
            self.emit, self.mouse = emit, mouse

        def stop(self):
            pass

    hotkeys.Watch, hotkeys.GAP, hotkeys.TOGETHER, hotkeys.SETTLE = Fake, 0.05, 0.05, 0.2
    keys = hotkeys.Hotkeys(lambda auto: ran.append(auto["id"]), lambda: None, lambda auto: ended.append(auto["id"]))
    keys.sync([{"id": "ae", "trigger": {"kind": "keys", "keys": "a+e"}},
               {"id": "e", "trigger": {"kind": "keys", "keys": "e"}},
               {"id": "aim", "trigger": {"kind": "click", "button": "left", "keys": "f"}, "also": [{"kind": "keys", "keys": "f9"}, "junk"]},
               {"id": "tap", "trigger": {"kind": "keys", "keys": "f2"}},
               {"id": "long", "trigger": {"kind": "keys", "keys": "f2", "hold": 0.3}}])
    assert keys.watch.mouse

    async def do(*steps, wait=0.02):
        for step in steps:
            name = step.strip("-")
            keys.watch.emit(NONE, name, not step.startswith("-"))
        await asyncio.sleep(wait)

    async def told(*expected):
        assert ran == list(expected), (ran, expected)
        ran.clear()

    await do("a", "e")
    await told("ae")
    await do("-a", "-e")
    await do("e", "a", "-e", "-a")
    await told("e", "ae")
    await do("a", wait=0.1)
    await do("e", "-a", "-e", wait=0.3)
    await told()
    await do("a", wait=0.1)
    await do("e", wait=0.4)
    await told("ae")
    await do("-a", "-e", "e", "-e")
    await told("e")
    await do("f", "mouse:left", "-mouse:left", "mouse:left", "-mouse:left", "-f", "mouse:left", "-mouse:left", wait=0.1)
    await told("aim", "aim")
    await do("f9", "-f9", wait=0.1)
    await told("aim")
    await do("f2")
    await told()
    await do("-f2")
    await told("tap")
    await do("f2", wait=0.6)
    await do("-f2")
    await told("long")
    assert ended.count("long") == 2, "a release is told, so that a loop held by the key ends"
    keys.pause(True)
    assert keys.watch is None
    keys.pause(False)
    assert keys.watch
    keys.sync([])


asyncio.run(together())


async def recording():
    from dashhub.automation import recorder

    made = []

    class Fake:
        def __init__(self, emit, fail, mouse, **options):
            self.emit, self.fail, self.mouse, self.stopped = emit, fail, mouse, False
            made.append(self)

        def stop(self):
            self.stopped = True

    hotkeys.Watch, recorder._position = Fake, lambda: (812.4, 440)
    keys = hotkeys.Hotkeys(lambda auto: None, lambda: None)
    keys.sync([{"id": "x", "trigger": {"kind": "keys", "keys": "f1"}}])
    rec = recorder.Recorder(keys)
    rec.start()
    assert made[0].stopped and keys.watch is None, "one listener at a time on Windows"
    emit = made[1].emit
    emit(CTRL, "c")
    emit(NONE, "c", False)
    emit(NONE, "mouse:left")
    await asyncio.sleep(0.05)
    out = rec.read()
    assert out["on"] and [(s.get("key"), s.get("button"), s["held"], s.get("x")) for s in out["steps"]] == [("c", None, ["ctrl"], None), (None, "left", [], 812)]
    assert "hold" in out["steps"][0]
    rec.stop("click")
    out = rec.read()
    assert not out["on"] and len(out["steps"]) == 1, "the click on Stop is left out"
    assert made[1].stopped and keys.watch is made[2], "the shortcuts are listened to again"
    rec.start(places=False)
    made[3].emit(NONE, "mouse:left")
    made[3].emit(NONE, "f10")
    made[3].emit(NONE, "z")
    await asyncio.sleep(0.05)
    out = rec.read()
    assert not out["on"] and len(out["steps"]) == 1 and "x" not in out["steps"][0], "F10 ends it, from any app"
    rec.start(clicks=False)
    emit = made[-1].emit
    for held, main, down in ((NONE, "win", True), (NONE, "win", False), (NONE, "ctrl", True), (CTRL, "v", True), (NONE, "v", False), (NONE, "ctrl", False), (NONE, "enter", True)):
        emit(held, main, down)
    await asyncio.sleep(0.05)
    rec.stop("click")
    assert [(s["key"], s["held"]) for s in rec.read()["steps"]] == [("win", []), ("v", ["ctrl"]), ("enter", [])], "Win alone counts, and a click on Stop takes no key away"
    recorder.GONE = 0.5
    rec.start()
    made[-1].emit(NONE, "secret")
    await asyncio.sleep(0.05)
    rec.stop()
    assert rec.read()["steps"]
    await asyncio.sleep(0.7)
    assert rec.steps == [], "what was typed does not stay in memory"
    rec.start()
    made[-2].emit(NONE, "secret")
    await asyncio.sleep(2.2)
    assert not rec.watch and rec.steps == [], "nothing is kept when the editor is gone"
    keys.sync([])


asyncio.run(recording())

if sys.platform == "win32":
    from dashhub.platform.windows import input as native

    seen = []
    watch = native.Watch.__new__(native.Watch)
    watch.emit, watch.injected, watch.exact, watch.down = lambda held, main, down=True: seen.append(main if down else "-" + main), False, False, {}

    def raw(kind, body, device):
        data = struct.pack("IIPP", kind, native.HEADER + len(body), device, 0) + body
        return ctypes.create_string_buffer(data, len(data))

    def mouse_entry(flags, device=1):
        return raw(0, struct.pack("4HI2iI", 0, 0, flags, 0, 0, 3, -2, 0), device)

    def key_entry(code, up=False, device=1, scan=0):
        return raw(1, struct.pack("4H2I", scan, int(up), 0, code, 0x100, 0), device)

    def mouse(flags, device=1):
        watch._event(mouse_entry(flags, device))

    def key(code, up=False, device=1):
        watch._event(key_entry(code, up, device))

    mouse(0)
    mouse(0x0010, device=0)
    assert seen == [], "pointer movement and injected clicks are ignored"
    mouse(0x0010)
    mouse(0x0020)
    mouse(0x0040 | 0x0001)
    assert seen == ["mouse:middle", "-mouse:middle", "mouse:left", "mouse:back"], seen
    seen.clear()
    for code, up in ((0x70, False), (0x70, False), (0x70, True), (0x70, False), (0x11, False), (0xFF, False), (0x41, False)):
        key(code, up)
    key(0x42, device=0)
    assert seen == ["f1", "-f1", "f1", "a"], "a held key repeats, modifiers alone and injected keys do not count"
    assert [native.key_name(c) for c in (0x0D, 0x35, 0x60, 0x87, 0xAF)] == ["enter", "5", "numpad0", "f24", "volumeup"]

    class Queue:
        def __init__(self, *batches):
            self.batches, self.calls = list(batches), 0

        def GetRawInputBuffer(self, buf, size, header):
            self.calls += 1
            entries = self.batches.pop(0) if self.batches else []
            data = b"".join(entry.raw for entry in entries)
            ctypes.memmove(buf, data, len(data))
            return len(entries)

        def __getattr__(self, name):
            return getattr(real, name)

    real, buf, seen[:] = native._u32, ctypes.create_string_buffer(16384), []
    moves = [mouse_entry(0)] * 300
    native._u32 = queue = Queue(moves)
    assert watch._drain(buf, ctypes.c_uint()) and seen == [] and queue.calls == 1, "moves alone are settled in one read"
    native._u32 = queue = Queue([mouse_entry(0)] * 341, moves[:40] + [mouse_entry(0x0040), key_entry(0x71)] + moves[:40] + [mouse_entry(0x0100)])
    assert watch._drain(buf, ctypes.c_uint()) and seen == ["mouse:back", "f2", "mouse:forward"] and queue.calls == 2, (seen, queue.calls)
    native._u32 = Queue()
    assert not watch._drain(buf, ctypes.c_uint())
    native._u32 = real

    class LayoutAPI:
        def MapVirtualKeyExW(self, scan, mode, layout):
            assert (scan, mode) == (0x10, 3)
            return ord("A") if layout == 1 else ord("Q")

        def __getattr__(self, name):
            return getattr(real, name)

    seen.clear()
    watch.down.clear()
    with mock.patch.object(native, "_u32", LayoutAPI()), mock.patch.object(native, "foreground_layout", side_effect=[1, 2]):
        watch._event(key_entry(ord("Q"), scan=0x10))
        watch._event(key_entry(ord("A"), scan=0x10))
        watch._event(key_entry(ord("A"), up=True, scan=0x10))
        watch._event(key_entry(ord("Q"), scan=0x10))
    assert seen == ["a", "-a", "q"], seen

elif sys.platform.startswith("linux"):
    from dashhub.platform.linux import input as native

    # Use a fixed QWERTY mapping, independent of the runner's desktop.
    with tempfile.TemporaryDirectory() as folder, mock.patch.object(native, "_x11_layout", return_value=None):
        native.DEVICES, native.RESCAN = folder, 0.05
        native._layout = {}
        failed, seen = [], queue.Queue()

        def no_device():
            failed.append(1)
            seen.put(("no device",))

        watch = native.Watch(lambda held, main, down=True: down and seen.put((sorted(held), main)), no_device, True)
        out = None
        try:
            assert seen.get(timeout=5) == ("no device",), "report a missing readable device first"
            fifo = f"{folder}/event0"
            os.mkfifo(fifo)
            deadline = time.monotonic() + 5
            while out is None:
                try:
                    out = os.open(fifo, os.O_WRONLY | os.O_NONBLOCK)
                except OSError as exc:
                    if exc.errno != errno.ENXIO or time.monotonic() >= deadline:
                        raise
                    time.sleep(0.01)
            events = [(1, 29, 1), (1, 59, 1), (0, 0, 0), (1, 59, 2), (1, 59, 0), (1, 29, 0), (2, 0, 5), (1, 0x112, 1), (1, 0x112, 0),
                      (1, 54, 1), (1, 30, 1), (1, 54, 0), (1, 82, 1), (1, 0x113, 1), (1, 0x115, 1), (1, 0x11F, 1)]
            expected = [(["ctrl"], "f1"), ([], "mouse:middle"), (["shift"], "a"), ([], "numpad0"),
                        ([], "mouse:back"), ([], "mouse:button6"), ([], "mouse:button16")]
            os.write(out, b"".join(native.EVENT.pack(0, 0, *event) for event in events))
            actual = [seen.get(timeout=5) for _ in expected]
            assert actual == expected and seen.empty(), actual
            assert failed == [1], "no readable device is reported once"
        finally:
            watch.stop()
            if out is not None:
                os.close(out)

    class ActiveX11:
        def __init__(self):
            self.group = 0

        def name(self, code):
            assert code == 16
            return ("a", "q")[self.group]

        def close(self):
            pass

    with tempfile.TemporaryDirectory() as folder, mock.patch.object(native, "_x11_layout", return_value=(active := ActiveX11())):
        native.DEVICES = folder
        seen = queue.Queue()
        watch = native.Watch(lambda held, main, down=True: down and seen.put(main), lambda: seen.put("ready"), False)
        out = None
        try:
            assert seen.get(timeout=5) == "ready"
            fifo = f"{folder}/event0"
            os.mkfifo(fifo)
            deadline = time.monotonic() + 5
            while out is None:
                try:
                    out = os.open(fifo, os.O_WRONLY | os.O_NONBLOCK)
                except OSError as exc:
                    if exc.errno != errno.ENXIO or time.monotonic() >= deadline:
                        raise
                    time.sleep(0.01)
            press = native.EVENT.pack(0, 0, 1, 16, 1)
            os.write(out, press)
            assert seen.get(timeout=5) == "a"
            active.group = 1
            os.write(out, press)
            assert seen.get(timeout=5) == "q"
        finally:
            watch.stop()
            if out is not None:
                os.close(out)

from dashhub.platform.macos import layout as maclayout

released = []
api = SimpleNamespace(TISCopyCurrentKeyboardLayoutInputSource=mock.Mock(side_effect=[1, 1, 2, 1]), LMGetKbdType=lambda: 40)
cf = SimpleNamespace(CFRelease=released.append)
with mock.patch.object(maclayout, "_apis", return_value=(api, cf)), mock.patch.object(maclayout, "_source_id", side_effect=[b"fr", b"fr", b"us", b"fr"]), mock.patch.object(maclayout, "_mapping", side_effect=[{"a": (12, ())}, {"q": (12, ())}, {"a": (12, ())}]) as build:
    live = maclayout.ActiveMapping()
    french = live.current()
    assert live.current() is french
    assert french == {"a": (12, ())} and live.current() == {"q": (12, ())}
    assert live.current() == french and build.call_count == 3 and released == [1, 1, 2, 1]

print("hotkeys: ok")

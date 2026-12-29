"""Run only against a disposable Xvfb on localhost. Uses real X11 and XScreenSaver."""
import asyncio
import ctypes as C
import json
import os
import re
import sys
import time
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.platform.activity_native import IdleProbe
from dashhub.platform.focus import foreground


def library(name, signatures):
    lib = C.CDLL(name)
    for symbol, restype, argtypes in signatures:
        method = getattr(lib, symbol)
        method.restype, method.argtypes = restype, argtypes
    return lib


async def run():
    assert re.fullmatch(r"localhost:\d{2,4}(?:\.0)?", os.environ.get("DISPLAY", ""))
    assert os.environ.get("DASHHUB_TEST_X11_DISPLAY") == os.environ["DISPLAY"], "Explicitly select disposable Xvfb"
    assert os.environ.get("XAUTHORITY"), "Use a private Xauthority cookie"
    p, xid, i, u = C.c_void_p, C.c_ulong, C.c_int, C.c_uint
    x = library("libX11.so.6", [
        ("XOpenDisplay", p, [C.c_char_p]),
        ("XCloseDisplay", i, [p]),
        ("XDefaultRootWindow", xid, [p]),
        ("XCreateSimpleWindow", xid, [p, xid, i, i, u, u, u, xid, xid]),
        ("XInternAtom", xid, [p, C.c_char_p, i]),
        ("XChangeProperty", i, [p, xid, xid, xid, i, i, p, i]),
        ("XDeleteProperty", i, [p, xid, xid]),
        ("XMapWindow", i, [p, xid]),
        ("XSetInputFocus", i, [p, xid, i, xid]),
        ("XSync", i, [p, i]),
    ])
    xt = library("libXtst.so.6", [("XTestFakeMotionEvent", i, [p, i, i, i, xid])])
    display = x.XOpenDisplay(None)
    assert display, "Cannot connect to Xvfb"
    probe = IdleProbe()
    root = x.XDefaultRootWindow(display)

    def atom(key):
        return x.XInternAtom(display, key, 0)

    def prop(window, key, type_, value):
        if isinstance(value, bytes):
            data, width, n = C.create_string_buffer(value), 8, len(value)
        else:
            data, width, n = xid(value), 32, 1
        x.XChangeProperty(display, window, atom(key), atom(type_), width, 0, C.byref(data), n)

    def window(index, title):
        wid = x.XCreateSimpleWindow(display, root, index * 100, 0, 100, 100, 0, 0, 0)
        prop(wid, b"_NET_WM_PID", b"CARDINAL", os.getpid())
        prop(wid, b"_NET_WM_NAME", b"UTF8_STRING", title)
        x.XMapWindow(display, wid)
        return wid

    def change(wid):
        x.XSetInputFocus(display, wid, 0, 0)
        prop(root, b"_NET_ACTIVE_WINDOW", b"WINDOW", wid)
        x.XSync(display, 0)

    try:
        first = window(0, b"README.md - Activity X11 smoke")
        second = window(1, b"main.py - Activity X11 smoke")
        change(first)
        a = await foreground(details=True)
        assert a.pid == os.getpid() and a.window_id == str(first) and a.title.startswith("README.md"), a
        change(second)
        b = await foreground(details=True)
        assert b.pid == os.getpid() and b.window_id == str(second) and b.title.startswith("main.py"), b
        prop(second, b"_NET_WM_NAME", b"UTF8_STRING", "Renamed ü".encode())
        x.XSync(display, 0)
        assert (await foreground(details=True)).title == "Renamed ü"
        identity = await foreground(details="app")
        assert identity.pid == b.pid and identity.window_id == b.window_id and not identity.title, identity
        c = await foreground(details=False)
        assert c.app == b.app and not c.title and not c.window_id and not c.pid, c
        await asyncio.sleep(0.35)
        before = probe.sample().idle_seconds
        assert before is not None and before >= 0.3, before
        mark = time.monotonic()
        assert xt.XTestFakeMotionEvent(display, 0, 20, 20, 0)
        x.XSync(display, 0)
        after = probe.sample().idle_seconds
        elapsed = time.monotonic() - mark
        assert after is not None and 0 <= after < 0.15 and (before - after) >= 0.2, (before, after)
        print(json.dumps({"backend": probe.backend, "window_switch": a.window_id != b.window_id,
                          "same_window_title": True, "details_off": True, "idle_before_s": before,
                          "idle_after_s": after, "input_and_idle_sample_ms": round(elapsed * 1000, 2)}))
    finally:
        probe.close()
        x.XDeleteProperty(display, root, atom(b"_NET_ACTIVE_WINDOW"))
        x.XCloseDisplay(display)


if __name__ == "__main__":
    asyncio.run(run())

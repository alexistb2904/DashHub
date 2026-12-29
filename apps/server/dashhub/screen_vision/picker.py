"""One-shot screen color picker. Only the clicked pixel is read."""
import asyncio
import ctypes
import ctypes.util
import sys
import time

TIMEOUT = 30


async def pick(cancel):
    if sys.platform == "darwin":
        return await _macos(cancel)
    if sys.platform == "win32":
        return await asyncio.to_thread(_windows, cancel)
    if sys.platform.startswith("linux"):
        return await asyncio.to_thread(_linux, cancel)
    raise OSError("Screen color picking is not available on this system")


def _windows(cancel):
    import mss
    import pywintypes
    import win32api
    import win32con as wc
    import win32gui as gui

    user32 = ctypes.windll.user32
    set_dpi = user32.SetThreadDpiAwarenessContext
    set_dpi.argtypes = [ctypes.c_void_p]
    set_dpi.restype = ctypes.c_void_p
    previous_dpi = set_dpi(-4)
    if not previous_dpi:
        raise OSError("Could not use physical screen coordinates")
    try:
        with mss.MSS() as capture:
            point = _pick_point(cancel, capture.monitors[0], win32api, wc, gui)
            if point is None or cancel.is_set():
                return None
            x, y = point
            if not any(d["left"] <= x < d["left"] + d["width"] and d["top"] <= y < d["top"] + d["height"]
                       for d in capture.monitors[1:]):
                return None
            ctypes.windll.dwmapi.DwmFlush()
            return capture.grab({"left": x, "top": y, "width": 1, "height": 1}).pixel(0, 0)
    except (pywintypes.error, mss.exception.ScreenShotError) as exc:
        raise OSError("Could not sample the selected display") from exc
    finally:
        set_dpi(previous_dpi)


def _pick_point(cancel, bounds, api, wc, gui):
    point = None
    done = False

    def handle(hwnd, message, wparam, lparam):
        nonlocal point, done
        if message == wc.WM_LBUTTONUP:
            x = ctypes.c_short(lparam & 0xFFFF).value
            y = ctypes.c_short(lparam >> 16).value
            point, done = gui.ClientToScreen(hwnd, (x, y)), True
        elif message in (wc.WM_RBUTTONUP, wc.WM_CLOSE):
            done = True
        elif message == wc.WM_MOUSEACTIVATE:
            return wc.MA_NOACTIVATE
        else:
            return gui.DefWindowProc(hwnd, message, wparam, lparam)
        return 0

    window = gui.WNDCLASS()
    window.lpszClassName = "DashHubVisionPicker"
    window.hInstance = api.GetModuleHandle(None)
    window.hCursor = gui.LoadCursor(0, wc.IDC_CROSS)
    window.hbrBackground = gui.GetStockObject(wc.BLACK_BRUSH)
    window.lpfnWndProc = handle
    gui.RegisterClass(window)
    try:
        hwnd = gui.CreateWindowEx(
            wc.WS_EX_LAYERED | wc.WS_EX_TOPMOST | wc.WS_EX_TOOLWINDOW | wc.WS_EX_NOACTIVATE,
            window.lpszClassName, "", wc.WS_POPUP, bounds["left"], bounds["top"],
            bounds["width"], bounds["height"], 0, 0, window.hInstance, None,
        )
        try:
            # A fully transparent layered window passes clicks to the app underneath.
            gui.SetLayeredWindowAttributes(hwnd, 0, 1, wc.LWA_ALPHA)
            api.GetAsyncKeyState(wc.VK_ESCAPE)
            gui.ShowWindow(hwnd, wc.SW_SHOWNOACTIVATE)
            deadline = time.monotonic() + TIMEOUT
            while not done and not cancel.is_set() and time.monotonic() < deadline:
                if api.GetAsyncKeyState(wc.VK_ESCAPE) & 0x8001:
                    return None
                gui.PumpWaitingMessages()
                cancel.wait(.01)
            return point
        finally:
            gui.DestroyWindow(hwnd)
    finally:
        gui.UnregisterClass(window.lpszClassName, window.hInstance)


_sampler = None


async def _macos(cancel):
    # AppKit only draws on the main thread, which is where the server runs asyncio.
    global _sampler
    from AppKit import (NSApplication, NSApplicationActivationPolicyAccessory, NSApplicationActivationPolicyProhibited,
                        NSColorSampler, NSColorSpace, NSColorSpaceModelRGB, NSDefaultRunLoopMode, NSEventMaskAny)
    from Foundation import NSDate

    app = NSApplication.sharedApplication()
    if app.activationPolicy() == NSApplicationActivationPolicyProhibited:
        app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    app.activateIgnoringOtherApps_(True)
    result = []
    # shortcut: the system sampler has no cancel call, so it stays up until Esc, click or timeout
    _sampler = NSColorSampler.alloc().init()
    _sampler.showSamplerWithSelectionHandler_(result.append)
    deadline = time.monotonic() + TIMEOUT
    while not result and not cancel.is_set() and time.monotonic() < deadline:
        event = app.nextEventMatchingMask_untilDate_inMode_dequeue_(
            NSEventMaskAny, NSDate.dateWithTimeIntervalSinceNow_(.01), NSDefaultRunLoopMode, True)
        if event is not None:
            app.sendEvent_(event)
        await asyncio.sleep(0)
    color = result[0] if result else None
    if color is None or cancel.is_set():
        return None
    # Raw components of the display's own space match what screen capture returns.
    if color.colorSpace().colorSpaceModel() != NSColorSpaceModelRGB:
        color = color.colorUsingColorSpace_(NSColorSpace.sRGBColorSpace())
    return tuple(round(c * 255) for c in (color.redComponent(), color.greenComponent(), color.blueComponent()))


class _Event(ctypes.Structure):
    # Shared head of XButtonEvent and XKeyEvent. `code` is the button or the keycode.
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong), ("send_event", ctypes.c_int),
                ("display", ctypes.c_void_p), ("window", ctypes.c_ulong), ("root", ctypes.c_ulong),
                ("subwindow", ctypes.c_ulong), ("time", ctypes.c_ulong), ("x", ctypes.c_int), ("y", ctypes.c_int),
                ("x_root", ctypes.c_int), ("y_root", ctypes.c_int), ("state", ctypes.c_uint), ("code", ctypes.c_uint)]


def _linux(cancel):
    import mss
    from .service import check_capture_backend
    check_capture_backend()
    name = ctypes.util.find_library("X11") or "libX11.so.6"
    try:
        x11 = ctypes.CDLL(name)
    except OSError as exc:
        raise OSError("Could not load X11") from exc
    c = ctypes
    x11.XOpenDisplay.restype = c.c_void_p
    x11.XOpenDisplay.argtypes = [c.c_char_p]
    x11.XDefaultRootWindow.restype = c.c_ulong
    x11.XDefaultRootWindow.argtypes = [c.c_void_p]
    x11.XCreateFontCursor.restype = c.c_ulong
    x11.XCreateFontCursor.argtypes = [c.c_void_p, c.c_uint]
    x11.XGrabPointer.argtypes = [c.c_void_p, c.c_ulong, c.c_int, c.c_uint, c.c_int, c.c_int, c.c_ulong, c.c_ulong, c.c_ulong]
    x11.XGrabKeyboard.argtypes = [c.c_void_p, c.c_ulong, c.c_int, c.c_int, c.c_int, c.c_ulong]
    x11.XKeysymToKeycode.argtypes = [c.c_void_p, c.c_ulong]
    x11.XKeysymToKeycode.restype = c.c_ubyte
    x11.XPending.argtypes = [c.c_void_p]
    x11.XNextEvent.argtypes = [c.c_void_p, c.c_void_p]
    x11.XUngrabPointer.argtypes = x11.XUngrabKeyboard.argtypes = [c.c_void_p, c.c_ulong]
    x11.XSync.argtypes = [c.c_void_p, c.c_int]
    x11.XCloseDisplay.argtypes = [c.c_void_p]

    display = x11.XOpenDisplay(None)
    if not display:
        raise OSError("Could not open the X11 display")
    point = None
    try:
        root = x11.XDefaultRootWindow(display)
        escape = x11.XKeysymToKeycode(display, 0xFF1B)
        # Grabbing the root swallows the click, so nothing underneath receives it. 34 is XC_crosshair.
        if x11.XGrabPointer(display, root, False, 0b1100, 1, 1, 0, x11.XCreateFontCursor(display, 34), 0):
            raise OSError("Could not grab the pointer")
        x11.XGrabKeyboard(display, root, False, 1, 1, 0)
        x11.XSync(display, False)
        buffer = (c.c_long * 24)()
        event = _Event.from_buffer(buffer)
        press = None
        deadline = time.monotonic() + TIMEOUT
        while not cancel.is_set() and time.monotonic() < deadline:
            if not x11.XPending(display):
                cancel.wait(.01)
                continue
            x11.XNextEvent(display, c.addressof(buffer))
            if event.type == 2 and event.code == escape:
                break
            if event.type == 4:
                if event.code != 1:
                    break
                press = event.x_root, event.y_root
            elif event.type == 5 and press:
                point = press
                break
    finally:
        x11.XUngrabKeyboard(display, 0)
        x11.XUngrabPointer(display, 0)
        x11.XSync(display, False)
        x11.XCloseDisplay(display)
    if point is None or cancel.is_set():
        return None
    try:
        with mss.MSS() as capture:
            return capture.grab({"left": point[0], "top": point[1], "width": 1, "height": 1}).pixel(0, 0)
    except mss.exception.ScreenShotError as exc:
        raise OSError("Could not sample the selected display") from exc

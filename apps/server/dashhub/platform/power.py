import subprocess
import sys
import threading

WM_POWERBROADCAST = 0x0218
WM_QUERYENDSESSION = 0x0011
WM_ENDSESSION = 0x0016
PBT_APMSUSPEND = 0x0004
PBT_APMRESUMESUSPEND = 0x0007
PBT_APMRESUMEAUTOMATIC = 0x0012
WM_WTSSESSION_CHANGE = 0x02B1
WTS_SESSION_LOCK = 7
WTS_SESSION_UNLOCK = 8
SM_SHUTTINGDOWN = 0x2000
END_WAIT = 4  # seconds the server gets to stop its extensions once Windows ends the session


_listener = None
asleep = False  # True from a sleep or shutdown notice until the wake: a program started in between fails
ending = False  # True once Windows asks to end the session, until it says the shutdown was cancelled
_finished = threading.Event()


def session_ending():
    if ending:
        return True
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        return bool(ctypes.windll.user32.GetSystemMetrics(SM_SHUTTINGDOWN))
    except Exception:
        return False


def guard_spawns():
    """Refuse to start a program while the session ends.

    Windows cannot start a program once it has begun ending the session: the program fails with
    0xc0000142 and Windows shows its "Application Error" box on the shutdown screen, which the user
    has to click before the PC turns off. Every subprocess, asyncio's included, goes through
    Popen._execute_child, so one check here covers ping, spotify_cli and the rest.
    """
    execute = subprocess.Popen._execute_child
    if getattr(execute, "_dashhub_guard", False):
        return

    def guarded(self, *args, **kwargs):
        if session_ending():
            raise OSError("not started: Windows is ending the session")
        return execute(self, *args, **kwargs)

    guarded._dashhub_guard = True
    subprocess.Popen._execute_child = guarded


def finished():
    _finished.set()


def watch(on_event):
    global _listener
    started = _listener is not None
    _listener = on_event
    if sys.platform == "win32" and not started:
        guard_spawns()
        threading.Thread(target=_pump, daemon=True, name="power").start()
    elif sys.platform == "darwin":
        import asyncio

        loop = asyncio.get_running_loop()
        if not any(t.get_name() == "dashhub-mac-power" for t in asyncio.all_tasks(loop)):
            loop.create_task(_mac_watch(), name="dashhub-mac-power")
    elif sys.platform.startswith("linux"):
        import asyncio

        asyncio.get_running_loop().create_task(_logind())


async def _mac_watch():
    # The server runs asyncio on its main thread. Pump a bounded Cocoa run-loop
    # slice so NSWorkspace can deliver native sleep/wake notifications.
    import asyncio
    import objc
    from AppKit import NSWorkspace, NSWorkspaceWillSleepNotification, NSWorkspaceDidWakeNotification, NSWorkspaceWillPowerOffNotification
    from Foundation import NSDate, NSRunLoop

    center = NSWorkspace.sharedWorkspace().notificationCenter()
    tokens = []
    try:
        for name, event in ((NSWorkspaceWillSleepNotification, "sleep"), (NSWorkspaceDidWakeNotification, "wake"),
                            (NSWorkspaceWillPowerOffNotification, "sleep")):
            tokens.append(center.addObserverForName_object_queue_usingBlock_(name, None, None,
                           lambda _notification, event=event: _emit(event)))
        while True:
            with objc.autorelease_pool():
                NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(0.005))
            await asyncio.sleep(0.25)
    finally:
        for token in tokens:
            center.removeObserver_(token)


async def _logind():
    from .linux import dbus

    def signal(member, body):
        if member in ("PrepareForSleep", "PrepareForShutdown") and body:
            _emit("sleep" if body[0] else "wake")

    try:
        await dbus.on_signal("type='signal',sender='org.freedesktop.login1',interface='org.freedesktop.login1.Manager'", signal, system=True)
    except Exception as e:
        print(f"logind unavailable: {e!r}", flush=True)


def _emit(event):
    global asleep
    if event != "session":
        asleep = event in ("sleep", "end")
    try:
        _listener(event)
    except Exception:
        pass


def on_message(msg, wparam):
    global ending
    if msg == WM_POWERBROADCAST:
        if wparam == PBT_APMSUSPEND:
            _emit("sleep")
        elif wparam in (PBT_APMRESUMESUSPEND, PBT_APMRESUMEAUTOMATIC):
            _emit("wake")
        return True
    if msg == WM_WTSSESSION_CHANGE:
        if wparam in (WTS_SESSION_LOCK, WTS_SESSION_UNLOCK):
            _emit("session")
        return 0
    if msg == WM_QUERYENDSESSION:
        ending = True
        _emit("sleep")
        return True
    if msg == WM_ENDSESSION:
        if not wparam:
            ending = False
            _emit("wake")
            return 0
        # Windows may end the process as soon as this returns: stop the extensions and the
        # programs they started first, in order, instead of leaving them to be cut off.
        _finished.clear()
        _emit("end")
        _finished.wait(END_WAIT)
        return 0
    return None


def _pump():
    import ctypes

    import win32api
    import win32gui

    def proc(hwnd, msg, wparam, lparam):
        answer = on_message(msg, wparam)
        return win32gui.DefWindowProc(hwnd, msg, wparam, lparam) if answer is None else answer

    wc = win32gui.WNDCLASS()
    wc.lpfnWndProc = proc
    wc.lpszClassName = "DashHubPower"
    wc.hInstance = win32api.GetModuleHandle(None)
    win32gui.RegisterClass(wc)
    hwnd = win32gui.CreateWindow(wc.lpszClassName, "DashHub", 0, 0, 0, 0, 0, 0, 0, wc.hInstance, None)
    ctypes.windll.wtsapi32.WTSRegisterSessionNotification(hwnd, 0)
    win32gui.PumpMessages()

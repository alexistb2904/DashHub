import asyncio
import re
import shutil
import subprocess
import sys

from dashhub.platform import focus
from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, button, field
from dashhub.builtin.inputs import winput
from dashhub.platform.pc import sensors

# Teams retired its local API for third-party controls on June 30, 2026: each app gets its own documented shortcuts.
KEYS = {
    "teams": {"mute": "ctrl+shift+m", "camera": "ctrl+shift+o", "hand": "ctrl+shift+k", "leave": "ctrl+shift+h"},
    "zoom": {"mute": "alt+a", "camera": "alt+v", "hand": "alt+y", "leave": "alt+q"},
    "meet": {"mute": "ctrl+d", "camera": "ctrl+e", "hand": "ctrl+alt+h"},
}
MAC_KEYS = {
    "teams": {"mute": "cmd+shift+m", "camera": "cmd+shift+o", "hand": "cmd+shift+k", "leave": "cmd+shift+h"},
    "zoom": {"mute": "cmd+shift+a", "camera": "cmd+shift+v", "hand": "alt+y", "leave": "cmd+w"},
    "meet": {"mute": "cmd+d", "camera": "cmd+e", "hand": "ctrl+cmd+h"},
}
NAMES = {"teams": "Microsoft Teams", "zoom": "Zoom", "meet": "Google Meet"}
MAC_APPS = {"teams": "Microsoft Teams", "zoom": "zoom.us"}
X11_TITLES = {"teams": "Microsoft Teams", "zoom": "^Zoom (Meeting|Webinar)", "meet": "^Meet "}
BROWSERS = ("chrome", "msedge", "edge", "firefox", "brave", "opera", "vivaldi", "arc", "safari", "chromium")
MEET_TITLE = re.compile(r"^Meet\b|Google Meet", re.I)
ZOOM_TITLE = re.compile(r"^Zoom (Meeting|Webinar)|^Meeting Controls", re.I)
APP = field("app", "meetings.app", kind="select", default="auto",
            choices=[["auto", "meetings.the_current_call"], ["teams", "meetings.teams"], ["zoom", "meetings.zoom"], ["meet", "meetings.meet"]])
SETTLE = 0.15


def press(keys):
    winput.hotkey(keys)


def kind_of(label):
    """The meeting app an app name stands for: teams, zoom, browser or None."""
    name = str(label or "").lower()
    if "teams" in name:
        return "teams"
    if "zoom" in name:
        return "zoom"
    if any(b in name for b in BROWSERS):
        return "browser"
    return None


def matches(app, name, title):
    kind = kind_of(name)
    if app == "teams":
        return kind == "teams"
    if app == "zoom":
        return kind == "zoom" and (not title or bool(ZOOM_TITLE.search(title)))
    return app == "meet" and kind == "browser" and bool(MEET_TITLE.search(title or ""))


def _windows_raise(app):
    import win32api
    import win32con
    import win32gui
    import win32process

    found = []

    def visit(hwnd, _):
        if win32gui.IsWindowVisible(hwnd):
            title = win32gui.GetWindowText(hwnd)
            if title and matches(app, focus.name_of(win32process.GetWindowThreadProcessId(hwnd)[1]), title):
                found.append(hwnd)
        return True

    win32gui.EnumWindows(visit, None)
    if not found:
        return None
    before = win32gui.GetForegroundWindow()
    if win32gui.IsIconic(found[0]):
        win32gui.ShowWindow(found[0], win32con.SW_RESTORE)
    # A tap of Alt lets a background process bring a window to the front.
    win32api.keybd_event(win32con.VK_MENU, 0, 0, 0)
    win32gui.SetForegroundWindow(found[0])
    win32api.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
    return lambda: before and win32gui.SetForegroundWindow(before)


def _x11_raise(app):
    def xdotool(*args):
        return subprocess.run(["xdotool", *args], capture_output=True, text=True, errors="replace", timeout=5).stdout.split()

    found = xdotool("search", "--onlyvisible", "--name", X11_TITLES[app])
    if not found:
        return None
    before = xdotool("getactivewindow")
    xdotool("windowactivate", "--sync", found[0])
    return lambda: before and xdotool("windowactivate", before[0])


def _mac_raise(app):
    if app not in MAC_APPS:
        return None
    subprocess.run(["/usr/bin/osascript", "-e", f'tell application "{MAC_APPS[app]}" to activate'], capture_output=True, timeout=5)
    return lambda: None


def raise_window(app):
    """Brings the call's window to the front. Returns a function that puts the previous window back, or None."""
    try:
        if sys.platform == "win32":
            return _windows_raise(app)
        if sys.platform == "darwin":
            return _mac_raise(app)
        if focus.backend() == "x11" and shutil.which("xdotool"):
            return _x11_raise(app)
    except Exception as e:  # noqa: BLE001 - a window that can't be raised gets the "bring it to the front" message
        print(f"meetings: can't raise the {app} window ({type(e).__name__})", flush=True)
    return None


class Meetings(Plugin):
    id = "meetings"
    keywords = ["Microsoft Teams", "Zoom", "Google Meet"]
    name = "meetings.name"
    description = "meetings.description"
    icon = "webcam"
    interval = 3
    on_demand = True
    widgets = [dict(type="meetings.controls", label="meetings.call_controls", icon="webcam", w=6, h=4,
                    may=["meetings.mute", "meetings.camera", "meetings.hand", "meetings.leave"], fields=[APP])]
    presets = [
        button("meetings.mute_short", "mic", "meetings.mute", app="auto"),
        button("meetings.camera_short", "webcam", "meetings.camera", app="auto"),
        button("meetings.hand_short", "user", "meetings.hand", app="auto"),
        button("meetings.leave_short", "phone-off", "meetings.leave", app="auto"),
    ]

    stream_deck_support = {"meetings.controls": "keys"}

    def stream_deck(self, w, wide, high):
        m = self.host.state.get(self.id)
        if not m:
            return keyart.away("webcam")
        app, keys, call = w.get("app") or "auto", wide * high, bool(m.get("in_call"))
        # Google Meet has no shortcut to leave.
        can_leave = (m.get("app") if app == "auto" else app) != "meet"

        def key(icon, name, on=False, off=False):
            return {"t": "icon", "icon": icon, "off": off, "fill": "on" if on else None, "do": None if off else [{"do": f"meetings.{name}", "app": app}]}

        mic, camera, hand = key("mic", "mute"), key("webcam", "camera", on=bool(m.get("camera"))), key("user", "hand")
        leave = [key("phone-off", "leave", off=not call)] if can_leave else []
        if keys < 3 and can_leave and call:
            mic["hold"] = leave[0]["do"]
        return {"faces": ([mic, camera, *leave] if keys == 3 and leave else [mic, camera, hand, *leave])[:keys]}

    async def start(self):
        self.mic = self.cam = None
        self.publish(self._state())

    async def poll(self):
        self.mic, self.cam = await asyncio.gather(sensors.microphone(), sensors.camera())
        return self._state()

    def _holding(self, apps):
        kinds = {kind_of(a) for a in apps or ()}
        return [app for app, kind in (("teams", "teams"), ("zoom", "zoom"), ("meet", "browser")) if kind in kinds]

    def _state(self):
        talking = self._holding(self.mic)
        calls = talking + [a for a in self._holding(self.cam) if a not in talking]
        # macOS says a camera is on but not which app holds it: during a call, it is the call's.
        filming = bool(self._holding(self.cam)) or (bool(talking) and "" in (self.cam or ()))
        return {"in_call": bool(calls), "app": calls[0] if calls else None,
                "mic": None if self.mic is None else bool(talking),
                "camera": None if self.cam is None else filming}

    async def _pick(self, app, front):
        if app in KEYS:
            return app
        if front:
            for name in KEYS:
                if matches(name, front.app, front.title):
                    return name
        found = self._state()["app"]
        if not found:
            raise RuntimeError(self.t("meetings.no_call_found"))
        return found

    async def _send(self, what, app):
        front = await focus.foreground(details=True)
        app = await self._pick(app, front)
        keys = (MAC_KEYS if sys.platform == "darwin" else KEYS)[app].get(what)
        if not keys:
            raise RuntimeError(self.t("meetings.no_shortcut", app=NAMES[app]))
        if front and matches(app, front.app, front.title):
            await asyncio.to_thread(press, keys)
            return
        restore = await asyncio.to_thread(raise_window, app)
        if restore is None:
            raise RuntimeError(self.t("meetings.bring_the_window_to_the_front", app=NAMES[app]))
        await asyncio.sleep(SETTLE)
        front = await focus.foreground(details=True)
        try:
            if not (front and matches(app, front.app, front.title)):
                raise RuntimeError(self.t("meetings.bring_the_window_to_the_front", app=NAMES[app]))
            await asyncio.to_thread(press, keys)
            await asyncio.sleep(SETTLE)
        finally:
            await asyncio.to_thread(restore)

    @action("mute", "meetings.mute_or_unmute", icon="mic", fields=[APP], keywords=["teams", "zoom", "meet", "mic", "micro"])
    async def mute(self, app="auto"):
        await self._send("mute", app)

    @action("camera", "meetings.camera_on_or_off", icon="webcam", active="meetings.camera", fields=[APP],
            keywords=["teams", "zoom", "meet", "camera", "caméra", "video"])
    async def camera(self, app="auto"):
        await self._send("camera", app)
        self.refresh()

    @action("hand", "meetings.raise_or_lower_hand", icon="user", fields=[APP], keywords=["teams", "zoom", "meet", "hand", "main"])
    async def hand(self, app="auto"):
        await self._send("hand", app)

    @action("leave", "meetings.leave_the_call", icon="phone-off", fields=[APP], keywords=["teams", "zoom", "meet", "leave", "quitter"])
    async def leave(self, app="auto"):
        await self._send("leave", app)
        self.refresh()

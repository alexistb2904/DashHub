import asyncio
import math
import sys
import time

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, button, field
from dashhub.builtin.inputs import winput

APPS = [["powerpoint", "presentation.powerpoint"], ["google", "presentation.google_slides"], ["pdf", "presentation.pdf"]]
if sys.platform == "darwin":
    APPS.insert(1, ["keynote", "presentation.keynote"])
# PowerPoint and PDF viewers in full screen take what presenter clickers send. Google Slides wants the arrows,
# since Page Down can leave the slide show in some browsers.
KEYS = {
    "powerpoint": {"next": "pagedown", "previous": "pageup", "black": "b"},
    "google": {"next": "right", "previous": "left", "black": "b"},
    "pdf": {"next": "pagedown", "previous": "pageup"},
    "keynote": {"next": "right", "previous": "left", "black": "b"},
}
NOTES_MAX = 4000
BLACK_SCREEN, RUNNING = 3, 1


def press(keys):
    winput.hotkey(keys)


def powerpoint():
    """The slide show PowerPoint is running, read through COM: {slide, slides, notes, black}, or None."""
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    try:
        try:
            app = win32com.client.GetActiveObject("PowerPoint.Application")
        except pythoncom.com_error:
            return None
        if not app.SlideShowWindows.Count:
            return None
        show = app.SlideShowWindows(1)
        view = show.View
        slide = view.Slide
        try:
            notes = slide.NotesPage.Shapes.Placeholders(2).TextFrame.TextRange.Text
        except pythoncom.com_error:
            notes = ""
        return {"slide": int(slide.SlideIndex), "slides": int(show.Presentation.Slides.Count),
                "notes": str(notes).replace("\r", "\n").strip()[:NOTES_MAX], "black": view.State == BLACK_SCREEN}
    except pythoncom.com_error:
        return None
    finally:
        pythoncom.CoUninitialize()


QUIET = 30
MAC_BUNDLES = {"powerpoint": "com.microsoft.Powerpoint", "keynote": "com.apple.iWork.Keynote"}
MAC_SCRIPTS = {
    "keynote": """tell application id "com.apple.iWork.Keynote"
    if not playing then return ""
    set d to front document
    set s to current slide of d
    set n to ""
    try
        set n to presenter notes of s as text
    end try
    return (slide number of s as text) & tab & ((count of slides of d) as text) & tab & n
end tell""",
    "powerpoint": """tell application id "com.microsoft.Powerpoint"
    if (count of slide show windows) is 0 then return ""
    set i to slide index of slide of slideshow view of slide show window 1
    set p to active presentation
    set n to ""
    try
        set n to content of text range of text frame of place holder 2 of notes page of slide i of p
    end try
    return (i as text) & tab & ((count of slides of p) as text) & tab & n
end tell""",
}


def parse_show(text):
    slide, _, rest = str(text or "").partition("\t")
    total, _, notes = rest.partition("\t")
    if not slide.strip().isdigit() or not total.strip().isdigit():
        return None
    return {"slide": int(slide), "slides": int(total), "notes": notes.replace("\r", "\n").strip()[:NOTES_MAX], "black": None}


class MacShows:
    """Reads the slide show through Apple events, in this process and only while the app already runs. NSAppleScript is only
    safe on the main thread, which runs the event loop, so each script waits two seconds at most."""

    def __init__(self, clock=time.monotonic):
        self.scripts, self.quiet, self.clock = {}, {}, clock

    def _read(self, app):
        import objc
        from AppKit import NSRunningApplication
        from Foundation import NSAppleScript

        with objc.autorelease_pool():
            if not NSRunningApplication.runningApplicationsWithBundleIdentifier_(MAC_BUNDLES[app]):
                return None
            if app not in self.scripts:
                self.scripts[app] = NSAppleScript.alloc().initWithSource_(f"with timeout of 2 seconds\n{MAC_SCRIPTS[app]}\nend timeout")
            result, error = self.scripts[app].executeAndReturnError_(None)
            if error or result is None:
                # Until Automation is allowed, or while the app is busy, each try would hold the server two seconds.
                self.quiet[app] = self.clock() + QUIET
                return None
            return parse_show(result.stringValue())

    async def read(self, app):
        if app not in MAC_BUNDLES or self.clock() < self.quiet.get(app, 0):
            return None
        return self._read(app)


class Presentation(Plugin):
    id = "presentation"
    keywords = ["PowerPoint", "Keynote", "Google Slides", "PDF"]
    name = "presentation.name"
    description = "presentation.description"
    icon = "monitor"
    interval = 1
    on_demand = True
    settings = [
        field("app", "presentation.app", kind="select", default="powerpoint", choices=APPS, quick=True, help="presentation.app_help"),
    ]
    widgets = [dict(type="presentation.remote", label="presentation.remote", icon="monitor", w=6, h=4,
                    may=["presentation.next", "presentation.previous", "presentation.black", "presentation.timer", "presentation.stop_timer"],
                    fields=[field("minutes", "presentation.minutes", kind="number", default=20, min=1, max=600)])]
    presets = [
        button("presentation.previous_short", "prev", "presentation.previous"),
        button("presentation.next_short", "next", "presentation.next"),
        button("presentation.black_short", "eye-off", "presentation.black"),
        button("presentation.timer_short", "timer", "presentation.timer", minutes=20),
    ]

    stream_deck_support = {"presentation.remote": "keys"}

    def stream_deck(self, w, wide, high):
        p = self.host.state.get(self.id)
        if not p:
            return keyart.away("monitor")
        keys, timer, minutes = wide * high, p.get("timer") or {}, w.get("minutes") or 20

        def does(name, **params):
            return [{"do": f"presentation.{name}", **params}]

        ahead = {"t": "icon", "icon": "next", "foot": f"{p['slide']}/{p['slides']}" if p.get("slide") else "", "do": does("next")}
        black = [{"t": "icon", "icon": "eye-off", "fill": "on" if p.get("black") else None, "do": does("black")}] if p.get("can_black") else []
        if black and keys < 3:
            ahead["hold"] = black[0]["do"]
        if keys == 1:
            return {"faces": [{**ahead, "double": does("previous")}]}
        left = timer["ends"] / 1000 - time.time() if timer.get("ends") else timer.get("left")
        left = keyart.number(minutes) * 60 if left is None else max(left, 0)
        clock = keyart.big(keyart.span(math.ceil(left)), icon="timer", alert=bool(timer.get("over")), do=does("timer", minutes=minutes))
        if timer.get("total"):
            clock["hold"] = does("stop_timer")
        return {"faces": [{"t": "icon", "icon": "prev", "do": does("previous")}, ahead, *black, clock][:keys]}

    async def start(self):
        self.black, self.show, self.ends, self.left, self.total, self.alarm = False, None, None, None, None, None
        self.mac = MacShows() if sys.platform == "darwin" else None
        self.publish(self._state())

    async def stop(self):
        if self.alarm:
            self.alarm.cancel()

    def redact(self, key, value):
        return {**value, "notes": None} if key == self.id and isinstance(value, dict) else value

    async def poll(self):
        if self.mac:
            self.show = await self.mac.read(self._app())
        else:
            self.show = await asyncio.to_thread(powerpoint) if sys.platform == "win32" and self._app() == "powerpoint" else None
        if self.show and self.show["black"] is not None:
            self.black = self.show["black"]
        return self._state()

    def _app(self):
        app = self.config.get("app")
        return app if app in KEYS else "powerpoint"

    def _state(self):
        show = self.show or {}
        return {"app": self._app(), "slide": show.get("slide"), "slides": show.get("slides"), "notes": show.get("notes"),
                "black": self.black, "can_black": "black" in KEYS[self._app()],
                "timer": {"ends": self.ends and round(self.ends * 1000), "left": self.left, "total": self.total,
                          "over": self.total is not None and self.ends is None and self.left == 0}}

    async def _send(self, what):
        keys = KEYS[self._app()].get(what)
        if not keys:
            raise RuntimeError(self.t("presentation.no_black_screen_for_pdfs"))
        await asyncio.to_thread(press, keys)

    @action("next", "presentation.next_slide", icon="next", keywords=["slide", "next", "diapo", "suivante"])
    async def next(self):
        await self._send("next")
        self.black = False
        self.refresh()

    @action("previous", "presentation.previous_slide", icon="prev", keywords=["slide", "previous", "diapo", "précédente"])
    async def previous(self):
        await self._send("previous")
        self.black = False
        self.refresh()

    @action("black", "presentation.black_screen", icon="eye-off", active="presentation.black", keywords=["black", "blank", "noir"])
    async def black_screen(self):
        await self._send("black")
        self.black = not self.black
        self.publish(self._state())

    @action("timer", "presentation.start_or_pause_the_timer", icon="timer", fields=[
        field("minutes", "presentation.minutes", kind="number", default=20, min=1, max=600),
    ])
    async def timer(self, minutes=20):
        if self.ends:
            self.left, self.ends = max(round(self.ends - time.time()), 0), None
        elif self.left:
            self.ends, self.left = time.time() + self.left, None
        else:
            self.total = max(1, min(600, float(minutes or 20))) * 60
            self.ends, self.left = time.time() + self.total, None
        self._arm()
        self.publish(self._state())

    @action("stop_timer", "presentation.reset_the_timer", icon="stop")
    async def stop_timer(self):
        self.ends = self.left = self.total = None
        self._arm()
        self.publish(self._state())

    def _arm(self):
        if self.alarm:
            self.alarm.cancel()
        self.alarm = asyncio.get_running_loop().call_later(max(self.ends - time.time(), 0), self._ring) if self.ends else None

    def _ring(self):
        self.alarm, self.ends, self.left = None, None, 0
        self.notify(self.t("presentation.times_up"), self.t("presentation.the_talk_reached_its_time"), sticky=True, kind="attention")
        self.publish(self._state())

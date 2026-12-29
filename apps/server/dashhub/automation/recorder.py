import asyncio
import sys
import time

from . import hotkeys

STOP = "f10"
# A recording ends by itself: it is full, too long, or the editor that asked for it is gone.
MOST, LONGEST, GONE = 200, 300, 8
# What presses Stop in the editor is not part of the recording.
STOPPERS = {"click": ("left",), "key": ("enter", "space")}


def _position():
    if sys.platform == "win32":
        from ..platform.windows.input import position
    elif sys.platform == "darwin":
        from ..platform.macos.input import position
    else:
        from ..platform.linux.input import position
    return position()


class Recorder:
    """The keys and clicks made between start and stop, kept in memory until the editor turns them into actions."""

    def __init__(self, keys):
        self.keys, self.watch, self.timer = keys, None, None
        self.steps, self.open, self.failed, self.lone = [], {}, False, None
        self.begun = self.seen = 0

    def start(self, clicks=True, places=True):
        self.stop()
        if self.timer:
            self.timer.cancel()
        self.steps, self.open, self.failed, self.lone = [], {}, False, None
        self.begun = self.seen = time.monotonic()
        self.keys.pause(True)
        loop = asyncio.get_running_loop()

        def emit(held, main, down=True):
            at = time.monotonic()
            place = _position() if down and places and main.startswith("mouse:") else None
            loop.call_soon_threadsafe(self._add, held, main, down, at, place)

        self.watch = hotkeys.Watch(emit, lambda: loop.call_soon_threadsafe(self._fail), clicks, exact=True)
        self.timer = loop.call_later(1, self._check)

    def _fail(self):
        self.failed = True
        self.stop()

    def _check(self):
        now = time.monotonic()
        if now - self.seen > GONE or now - self.begun > LONGEST:
            return self.stop()
        self.timer = asyncio.get_running_loop().call_later(1, self._check)

    def _add(self, held, main, down, at, place):
        if not self.watch:
            return
        if main in hotkeys.MODIFIERS:
            # Pressed alone, a modifier is a key like another: Win opens the Start menu.
            if down:
                self.lone = main, at
            elif self.lone and self.lone[0] == main:
                begun, self.lone = self.lone[1], None
                self._keep({"at": round(begun - self.begun, 3), "held": [], "key": main, "hold": round(at - begun, 3)})
            return
        if not down:
            if step := self.open.pop(main, None):
                step["hold"] = round(at - self.begun - step["at"], 3)
            return
        self.lone = None
        if main == STOP:
            return self.stop()
        order = [m for m in ("win", "cmd", "ctrl", "alt", "shift") if m in held]
        step = {"at": round(at - self.begun, 3), "held": order}
        if main.startswith("mouse:"):
            step["button"] = main[6:]
            if place:
                step["x"], step["y"] = round(place[0]), round(place[1])
        else:
            step["key"] = main
        self.open[main] = step
        self._keep(step)

    def _keep(self, step):
        self.steps.append(step)
        if len(self.steps) >= MOST:
            self.stop()

    def stop(self, pressed=""):
        if not self.watch:
            return
        self.watch.stop()
        self.watch = None
        self.timer.cancel()
        # What was typed does not stay in memory once the editor has read it.
        self.timer = asyncio.get_running_loop().call_later(GONE, self._forget)
        self.keys.pause(False)
        last = self.steps[-1] if self.steps else {}
        if (last.get("button") or last.get("key")) in STOPPERS.get(pressed, ()) and time.monotonic() - self.begun - last["at"] < 2:
            self.steps.pop()

    def _forget(self):
        self.steps, self.open = [], {}

    def read(self):
        self.seen = time.monotonic()
        return {"on": bool(self.watch), "failed": self.failed, "full": len(self.steps) >= MOST, "steps": self.steps}

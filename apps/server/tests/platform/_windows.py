"""A desk of fake windows on two screens, and the Computer extension on it. DASHHUB_DATA must be set before the import."""
import asyncio
import os
import types
from pathlib import Path

from dashhub.api import Plugin
from dashhub.platform.pc import windowing
from dashhub.platform.pc.integration import PcIntegration

LEFT = {"id": "screen-left-7781", "name": "Small", "area": (-1920, 452, 1920, 1080), "work": (-1920, 452, 1920, 1032), "primary": False}
MAIN = {"id": "screen-main-7782", "name": "Big", "area": (0, 0, 2560, 1440), "work": (0, 0, 2560, 1392), "primary": True}
SCREENS = [LEFT, MAIN]


def window(id, app, title="", rect=(100, 100, 800, 600), state="normal", active=False, top=False, cls="Main", on=None):
    return {"id": id, "app": app, "exe": f"C:/{app}", "name": app.removesuffix(".exe").title(), "title": title, "cls": cls, "state": state,
            "top": top, "active": active, "rect": rect, "on": on or rect}


class Desk:
    """A fake desktop with the functions each system has."""
    ON_TOP, REFRESH = True, 30

    def __init__(self, *windows):
        self.windows, self.screens, self.asked, self.refused, self.reads, self.wake, self.closed = list(windows), SCREENS, [], {}, 0, None, 0

    def get(self, id):
        return next(w for w in self.windows if w["id"] == id)

    async def snapshot(self):
        self.reads += 1
        return self.screens, [dict(w) for w in self.windows]

    async def apply(self, jobs):
        self.asked.append(jobs)
        out = []
        for job in jobs:
            w = self.get(job["id"])
            out.append(self.refused.get(w["app"]))
            if not out[-1]:
                w["state"] = job["state"]
                if job["rect"]:
                    w["rect"] = w["on"] = tuple(job["rect"])
        return out

    async def focus(self, id):
        for w in self.windows:
            w["active"] = w["id"] == id

    async def keep_on_top(self, id, on):
        self.get(id)["top"] = on

    def start_paths(self, items):
        return {"code.exe": "C:/links/code.exe", "gone.exe": None}

    def watch(self, wake):
        self.wake = wake

        def close():
            self.closed += 1
        return close


class Usage:
    def __init__(self):
        self.types = self.unseen = frozenset()
        self.words, self.edited = frozenset(), False

    def editing(self):
        return self.edited

    def reads(self, _, *keys, strict=False):
        return strict and not self.words.isdisjoint(keys)

    def changed(self):
        pass


class Host:
    def __init__(self):
        self.state, self.data, self.usage, self.shown, self.said, self.deck, self.ran = {}, Path(os.environ["DASHHUB_DATA"]), Usage(), False, [], {}, []

    def watched(self):
        return self.shown

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass

    async def run(self, actions):
        self.ran.append(actions)
        return {"client": [], "errors": []}

    def notify(self, *args, **_):
        self.said.append(args)


class Pc(PcIntegration, Plugin):
    id = "windows"

    async def start(self):
        self.apps, self.opened = types.SimpleNamespace(process_of=lambda path, process="": (process or os.path.basename(path or "")).lower()), []
        await self.pc_start()

    async def stop(self):
        await self.pc_stop()

    async def app(self, path="", args="", process="", mode="toggle"):
        self.opened.append((path, mode))
        if "broken" in path:
            raise OSError("no such file")
        windowing.backend().windows.append(window(f"new-{len(self.opened)}", os.path.basename(path), rect=(0, 0, 300, 300)))


async def refuses(work, text):
    try:
        await work
    except RuntimeError as e:
        assert text in str(e), e
        return
    raise AssertionError(f"accepted, expected: {text}")


async def until(check, seconds=10):
    for _ in range(int(seconds * 50)):
        if check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("timed out")

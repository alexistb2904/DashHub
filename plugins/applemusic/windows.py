"""The Apple Music app of the Microsoft Store. It tells Windows what plays and takes pause and next from it, but nothing else: the rest is
pressed in its window, through what Windows gives screen readers. A window put away in the tray has no buttons to press."""
import asyncio
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

from dashhub.toolkit.musicapp import AppError, card, processes

NAME = "applemusic"
PACKAGE = "AppleInc.AppleMusicWin_nzyj5cx40ttqa"
WINDOW = "WinUIDesktopWin32WindowClass"
PLAYLIST = "IKIND:ePlaylist"
LENGTH = re.compile(r"\d+:\d\d(:\d\d)?")
REPEAT = {"do not repeat": "off", "repeat all": "all", "repeat one": "one"}
MODES_EVERY = 10


def window():
    import win32gui
    import win32process

    ours, found = {p.pid for p in processes("applemusic")}, []

    def visit(hwnd, _):
        if win32gui.GetClassName(hwnd) == WINDOW and win32process.GetWindowThreadProcessId(hwnd)[1] in ours and win32gui.IsWindowVisible(hwnd):
            found.append(hwnd)

    if ours:
        win32gui.EnumWindows(visit, None)
    if not found:
        raise AppError("hidden" if ours else "closed")
    return found[0]


def track(texts):
    """The words of a line of a song list: its title, then its artist and album, then its length."""
    texts = [t for t in texts if t and not all("\ue000" <= c <= "\uf8ff" or c >= "\U000f0000" for c in t)]
    if len(texts) < 2 or not LENGTH.fullmatch(texts[-1]):
        return None
    seconds = 0
    for part in texts[-1].split(":"):
        seconds = seconds * 60 + int(part)
    return {"name": texts[0], "sub": texts[1] if len(texts) > 2 else "", "dur": seconds}


class Reader:
    """Every call runs in the one thread that may touch the buttons."""

    def __init__(self):
        import comtypes
        import comtypes.client

        comtypes.CoInitialize()
        self.uia = comtypes.client.GetModule("UIAutomationCore.dll")
        self.com = comtypes.client.CreateObject(self.uia.CUIAutomation, interface=self.uia.IUIAutomation)
        self.hwnd = 0

    def root(self):
        import win32gui

        if not self.hwnd or not win32gui.IsWindow(self.hwnd) or not win32gui.IsWindowVisible(self.hwnd):
            self.hwnd = window()
        return self.com.ElementFromHandle(self.hwnd)

    def every(self, root, prop, value, scope=None):
        found = root.FindAll(scope or self.uia.TreeScope_Descendants, self.com.CreatePropertyCondition(prop, value))
        return [found.GetElement(i) for i in range(found.Length)]

    def named(self, name):
        found = self.root().FindFirst(self.uia.TreeScope_Descendants, self.com.CreatePropertyCondition(self.uia.UIA_AutomationIdPropertyId, name))
        if not found:
            raise AppError("hidden")
        return found

    def of_type(self, root, name):
        return self.every(root, self.uia.UIA_ControlTypePropertyId, getattr(self.uia, f"UIA_{name}ControlTypeId"))

    def pattern(self, element, name):
        found = element.GetCurrentPattern(getattr(self.uia, f"UIA_{name}PatternId"))
        return found.QueryInterface(getattr(self.uia, f"IUIAutomation{name}Pattern")) if found else None

    def modes(self):
        shuffle = self.pattern(self.named("ShuffleButton"), "Toggle")
        return {"shuffle": bool(shuffle and shuffle.CurrentToggleState), "repeat": self.repeat_mode()}

    def repeat_mode(self):
        # The button only says its state in words: in another language than English, DashHub can press it but not read it.
        return REPEAT.get((self.named("RepeatButton").CurrentName or "").strip().lower())

    def shuffle(self, on):
        button = self.pattern(self.named("ShuffleButton"), "Toggle")
        if bool(button.CurrentToggleState) != on:
            button.Toggle()

    def repeat(self, mode):
        for _ in REPEAT:
            now = self.repeat_mode()
            if now == mode:
                return
            self.pattern(self.named("RepeatButton"), "LegacyIAccessible").DoDefaultAction()
            if now is None:
                return
            time.sleep(0.15)

    def seek(self, seconds):
        self.pattern(self.named("LCDScrubber"), "RangeValue").SetValue(float(seconds))

    def playlists(self):
        return [(row.CurrentAutomationId, row.CurrentName) for row in self.of_type(self.root(), "ListItem") if PLAYLIST in (row.CurrentAutomationId or "")]

    def songs(self, playlist):
        """Opens the playlist in the app, whose lines are the only place its songs can be read."""
        root, name = self.root(), dict(self.playlists()).get(playlist)
        if name is None:
            raise AppError("unknown")
        self.pattern(self.named(playlist), "SelectionItem").Select()
        time.sleep(0.4)
        until = time.monotonic() + 8
        while time.monotonic() < until:
            for shelf in self.of_type(root, "List"):
                if (shelf.CurrentAutomationId or "").startswith("PlayQueue"):
                    continue
                first = self.com.ControlViewWalker.GetFirstChildElement(shelf)
                if not first or not (first.CurrentName or "").startswith(name):
                    continue
                rows = [(row, track([text.CurrentName for text in self.of_type(row, "Text")])) for row in self.of_type(shelf, "ListItem")]
                rows = [(row, song) for row, song in rows if song]
                if rows:
                    return rows
            time.sleep(0.2)
        raise AppError("not_answering")

    def play(self, playlist, at):
        """The menu of a song starts it within its playlist. Its line is found by the title, which is the same in every language."""
        rows = self.songs(playlist)
        row, song = rows[min(at, len(rows) - 1)]
        buttons = self.of_type(row, "Button")
        if not buttons:
            raise AppError("unsupported")
        self.pattern(buttons[-1], "Invoke").Invoke()
        until = time.monotonic() + 3
        while time.monotonic() < until:
            line = next((i for i in self.of_type(self.root(), "MenuItem") if song["name"][:10] in (i.CurrentName or "")), None)
            if line:
                return self.pattern(line, "Invoke").Invoke()
            time.sleep(0.05)
        raise AppError("not_answering")


class AppleMusic:
    def __init__(self, plugin):
        self.plugin = plugin
        self.pool = ThreadPoolExecutor(1, "applemusic")
        self.reader, self.asked, self.known = None, float("-inf"), {}

    def close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)

    async def _press(self, name, *args):
        from comtypes import COMError

        def work():
            self.reader = self.reader or Reader()
            return getattr(self.reader, name)(*args)

        try:
            return await asyncio.get_running_loop().run_in_executor(self.pool, work)
        except (COMError, OSError, AttributeError, ValueError) as e:
            # A button that went away while it was pressed: the app redraws its window as it goes from page to page.
            raise AppError("not_answering") from e

    @property
    def session(self):
        """The media extension already follows every app that plays. Asked by name, it answers for this one even while another one plays."""
        media = self.plugin.host.plugins.get("media")
        if not media or not hasattr(media, "_backend"):
            raise AppError("media_off")
        return media.backend

    async def _now(self):
        try:
            now = await self.session.read(NAME)
        except OSError:
            self.session.reset()
            raise AppError("not_answering") from None
        return now if now and NAME in now["app"] else {}

    async def art(self):
        return await self.session.art(NAME) if await self._now() else None

    async def read(self):
        now = await self._now()
        if time.monotonic() - self.asked > MODES_EVERY:
            self.asked = time.monotonic()
            try:
                self.known = await self._press("modes")
            except AppError as e:
                self.known = {}
                if e.problem == "closed" and not now:
                    self.asked = float("-inf")
                    raise
        # Apple Music gives Windows the artist and the album in one line.
        artist, _, album = str(now.get("artist") or "").partition(" — ")
        art = f"/p/applemusic/art?t={quote(now['title'] + artist)}" if now.get("title") else None
        return {"uri": None, "title": now.get("title"), "artist": artist, "album": album, "art": art, "playing": now.get("playing"), "pos": now.get("pos"),
                "dur": now.get("dur"), **self.known, "can": {"seek", "shuffle", "repeat"} if self.known else set()}

    async def command(self, name, value=None):
        if name in ("play", "pause", "next", "prev"):
            now = await self._now()
            if not now:
                raise AppError("nothing")
            if name in ("next", "prev"):
                await getattr(self.session, name)(NAME)
            elif now["playing"] != (name == "play"):
                await self.session.toggle(NAME)
            return
        await self._press(name, value)
        if name in self.known:
            # The button takes a moment to say its new state.
            self.known, self.asked = {**self.known, name: value}, time.monotonic() - MODES_EVERY + 2

    async def play_uri(self, uri, within="", at=0):
        playlist = within or uri
        if PLAYLIST not in playlist:
            raise AppError("unknown")
        await self._press("play", playlist.removeprefix("playlist:"), at if within else 0)

    async def browse(self, view, page):
        if view != "playlists":
            raise AppError("unsupported")
        return {"items": [card(f"playlist:{key}", "playlist", name) for key, name in await self._press("playlists")], "next": None}

    async def item(self, uri, page):
        rows = await self._press("songs", uri.removeprefix("playlist:"))
        return {"items": [card(f"track:{i}", "track", song["name"], song["sub"], dur=song["dur"]) for i, (_, song) in enumerate(rows)], "within": uri, "next": None}

    async def search(self, q, kinds):
        raise AppError("unsupported")

    async def open(self):
        if not (Path(os.environ.get("LOCALAPPDATA", "")) / "Packages" / PACKAGE).is_dir():
            raise AppError("missing")
        os.startfile(f"shell:AppsFolder\\{PACKAGE}!App")
        self.asked = float("-inf")

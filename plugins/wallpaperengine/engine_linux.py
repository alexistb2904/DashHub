import os
import re
import signal
import threading
import time
from pathlib import Path

from dashhub.platform import xdg
from dashhub.platform.linux import windowing

NAME = "linux-wallpaperengine"
HOMES = (".steam/steam", ".local/share/Steam", ".var/app/com.valvesoftware.Steam/.local/share/Steam", "snap/steam/common/.local/share/Steam")
PROC = Path("/proc")
SWAP = 1.5
VALUED = {"-r", "--screen-root", "--screen-span", "-b", "--bg", "--scaling", "--clamp", "-f", "--fps", "-v", "--volume", "--hwdec", "--layer", "--assets-dir",
          "--fullscreen-pause-ignore-appid", "-w", "--window", "--playlist", "--screenshot", "--screenshot-delay", "--set-property", "--property", "--render-debug"}
# Made for the wallpaper that was there, so the next one starts without them.
OWN = {"-w", "--window", "--playlist", "--screenshot", "--screenshot-delay", "--set-property", "--property"}


def steamapps():
    out = []
    for home in HOMES:
        folder = Path.home() / home / "steamapps"
        try:
            text = (folder / "libraryfolders.vdf").read_text("utf-8", "replace")
        except OSError:
            continue
        out += [folder, *(Path(p) / "steamapps" for p in re.findall(r'"path"\s+"([^"]+)"', text))]
    return list(dict.fromkeys(p.resolve() for p in out if p.is_dir()))


def read_args(args):
    """({screen: its own options}, the options for all of them) of a command line."""
    screens, group, rest, last, args = {}, (), [], None, iter(args)
    for arg in args:
        value = next(args, "") if arg in VALUED else None
        if arg in ("-r", "--screen-root", "--screen-span"):
            group = value.split(",") if arg == "--screen-span" else [value]
            screens.update({name: {} for name in group})
        elif group and arg in ("-b", "--bg", "--scaling", "--clamp"):
            for name in group:
                screens[name]["--bg" if arg == "-b" else arg] = value
        elif not arg.startswith("-"):
            last = arg
        elif arg not in OWN:
            rest += [arg] if value is None else [arg, value]
    if last:
        for options in screens.values():
            options.setdefault("--bg", last)
    return screens, rest


class Engine:
    interval = 5
    official, restarts = False, True

    def __init__(self):
        # The arguments outlive the program: when it crashes, the next one still knows the other monitors.
        self.pid, self.args, self.lock = None, [], threading.Lock()

    def problem(self):
        return None if xdg.which(NAME) else "missing_linux"

    def _args(self, pid):
        try:
            line = (PROC / str(pid) / "cmdline").read_text(errors="replace").rstrip("\0").split("\0")
        except OSError:
            return None
        at = next((n for n, arg in enumerate(line[:3]) if arg.rsplit("/", 1)[-1] == NAME), None)
        return None if at is None else line[at + 1:]

    def _find(self):
        """The one that runs, looked up again only once it is gone."""
        if self.pid and (args := self._args(self.pid)) is not None:
            self.args = args
            return self.pid
        self.pid = None
        for process in PROC.glob("[0-9]*"):
            try:
                near = (process / "comm").read_text().strip() == NAME[:15]
            except OSError:
                continue
            if near and (args := self._args(process.name)) is not None:
                self.pid, self.args = int(process.name), args
                break
        return self.pid

    def running(self):
        return bool(self._find())

    def token(self):
        return self._find() and (self.pid, *self.args)

    def roots(self):
        return [root for lib in steamapps() for root in (lib / "workshop/content/431960", lib / "common/wallpaper_engine/projects/myprojects",
                                                         lib / "common/wallpaper_engine/projects/defaultprojects")]

    def _folder(self, value):
        if not value:
            return None
        if "/" in value:
            return Path(value)
        return next((p for lib in steamapps() if (p := lib / "workshop/content/431960" / value).is_dir()), None)

    async def screens(self):
        shown = read_args(self.args)[0] if self._find() else {}
        try:
            monitors = (await windowing.snapshot())[0]
        except (RuntimeError, OSError):
            monitors = [{"id": name, "name": name, "primary": n == 0, "area": (0, 0, 1920, 1080)} for n, name in enumerate(shown)]
        return [{"id": m["id"], "name": m["name"], "primary": bool(m.get("primary")), "place": m["id"], "folder": self._folder(shown.get(m["id"], {}).get("--bg")),
                 "size": tuple(m["area"][2:]), "span": False, "props": {}} for m in monitors]

    def playlists(self):
        return []

    def profiles(self):
        return []

    def _start(self, screens, rest):
        """It cannot change while it runs: a new one starts, and the old one goes once the new one had time to draw."""
        old = self._find()
        args = [part for name, options in screens.items() if "--bg" in options
                for part in ("--screen-root", name, *(p for option in options.items() for p in option))]
        new = xdg.spawn([xdg.which(NAME), *rest, *args])
        time.sleep(SWAP)
        if new.poll() is not None:
            raise RuntimeError("refused")
        self._signal(old, signal.SIGCONT, signal.SIGTERM)
        self.pid = new.pid

    @staticmethod
    def _signal(pid, *signals):
        for one in signals if pid else ():
            try:
                os.kill(pid, one)
            except ProcessLookupError:
                return

    def show(self, picks):
        with self.lock:
            self._find()
            screens, rest = read_args(self.args)
            for screen, folder in picks:
                screens.setdefault(screen["place"], {})["--bg"] = str(folder)
            self._start(screens, rest)

    def pause(self, on):
        if not self._find():
            raise RuntimeError("closed")
        self._signal(self.pid, signal.SIGSTOP if on else signal.SIGCONT)

    def mute(self, on):
        with self.lock:
            if not self._find():
                raise RuntimeError("closed")
            screens, rest = read_args(self.args)
            self._start(screens, [a for a in rest if a not in ("-s", "--silent")] + ["--silent"] * on)

    def busy(self):
        return True

    def draw(self, screen, size):
        return None

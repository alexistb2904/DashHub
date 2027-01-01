import asyncio
import json
import os
import re
import shutil
import signal
import subprocess
import time
from collections import deque
from pathlib import Path

import psutil

from dashhub.platform.linux import deps
from dashhub.platform.xdg import arun, clean_env, die_with_parent, which

from .engine import Failed

TOOL = "gpu-screen-recorder"
FLATPAK = "com.dec05eba.gpu_screen_recorder"
CANCELLED = 60
PATIENCE = 60  # for the owner to share a screen, or for a long video to be closed
# The lengths the recorder can save besides its whole memory, and the real-time signal of each.
LENGTHS = {10: 1, 30: 2, 60: 3, 300: 4, 600: 5, 1800: 6}
AREA = re.compile(r" (\d+)x(\d+)\+(\d+)\+(\d+)")
HZ = re.compile(r"(\d+(?:\.\d+)?)\*")


def command():
    if which(TOOL):
        return [TOOL]
    flatpak = which("flatpak")
    roots = (Path("/var/lib/flatpak/app"), Path.home() / ".local/share/flatpak/app")
    if flatpak and any((root / FLATPAK).is_dir() for root in roots):
        return ["flatpak", "run", f"--command={TOOL}", FLATPAK]
    return None


def wayland():
    return bool(os.environ.get("WAYLAND_DISPLAY")) or os.environ.get("XDG_SESSION_TYPE") == "wayland"


def length_for(seconds, whole):
    return next((n for n in LENGTHS if seconds <= n < whole), None)


def screens(text, xrandr=""):
    rates, areas, main = {}, {}, ""
    name = ""
    for line in xrandr.splitlines():
        if line[:1].strip():
            name = line.split()[0]
            main = name if " primary " in line else main
            if place := AREA.search(line):
                w, h, x, y = map(int, place.groups())
                areas[name] = [x, y, w, h]
        elif (rate := HZ.search(line)):
            rates[name] = round(float(rate[1]))
    out = []
    for line in text.splitlines():
        name, _, size = line.partition("|")
        if m := re.match(r"(\d+)x(\d+)", size):
            out.append({"id": name, "name": name, "width": int(m[1]), "height": int(m[2]), "area": areas.get(name), "hz": rates.get(name, 60), "primary": name == main})
    if out and not any(s["primary"] for s in out):
        out[0]["primary"] = True
    return out


def codecs(info):
    section, out = "", set()
    for line in info.splitlines():
        if line.startswith("section="):
            section = line[8:]
        elif section == "video_codecs":
            out.add(line.strip())
    return out


def sound(source):
    if source["kind"] == "app":
        return f"app:{source['id']}"
    if source["id"] == "default":
        return "default_output" if source["kind"] == "output" else "default_input"
    return f"device:{source['id']}"


def arguments(plan, sources, out, portal, replay=True):
    args = ["-w", *(["portal", "-restore-portal-session", "yes"] if portal else [plan["monitor"] or "screen"])]
    if not plan["native"]:
        args += ["-s", f"{plan['width'] & ~1}x{plan['height'] & ~1}"]
    args += ["-f", str(plan["fps"]), "-c", "mp4", *(["-r", str(plan["kept"])] if replay else []), "-bm", "cbr", "-q", str(plan["bitrate"] // 1000), "-k", "hevc" if plan["hevc"] else "h264",
             "-ac", "aac", "-cursor", "yes", "-v", "no", "-o", str(out)]
    if not plan["hevc"]:
        args += ["-fallback-cpu-encoding", "yes"]
    heard = [sound(s) for s in sources if s["level"] > 0]
    return args + (["-a", "|".join(heard)] if heard else [])


class Recorder:
    def __init__(self, tell):
        self.tell = tell
        self.proc = None
        self.reader = self.ear = None
        self.folder = None
        self.saves = deque()
        self.films = {}
        self.total = 0

    @property
    def alive(self):
        return self.proc is not None and self.proc.returncode is None

    async def look(self):
        tool = command()
        if tool is None:
            raise Failed("no_recorder")

        async def ask(*args):
            try:
                return await arun(*args, timeout=15)
            except (OSError, RuntimeError):
                return ""

        info, monitors, devices, apps, xrandr = await asyncio.gather(
            ask(*tool, "--info"), ask(*tool, "--list-monitors"), ask(*tool, "--list-audio-devices"), ask(*tool, "--list-application-audio"),
            ask("xrandr", "--current") if which("xrandr") else ask("true"))
        known, cards = codecs(info), await asyncio.to_thread(self._dedicated)
        audio = [{"id": "default", "kind": "output", "name": ""}, {"id": "default", "kind": "input", "name": ""}]
        for line in devices.splitlines():
            name, _, label = line.partition("|")
            if name and name not in ("default_output", "default_input"):
                audio.append({"id": name, "kind": "output" if name.endswith(".monitor") else "input", "name": label or name})
        audio += [{"id": name, "kind": "app", "name": name} for name in apps.splitlines() if name.strip()]
        return {"monitors": screens(monitors, xrandr), "audio": audio, "hardware": not info or bool(known - {"h264_software"}), "hevc": "hevc" in known, "dedicated": cards}

    @staticmethod
    def _dedicated():
        if Path("/proc/driver/nvidia/version").exists():
            return True
        for file in Path("/sys/class/drm").glob("card*/device/mem_info_vram_total"):
            try:
                if int(file.read_text()) > 2_500_000_000:
                    return True
            except (OSError, ValueError):
                pass
        return False

    async def open(self, plans, sources):
        plan, = plans
        tool = command()
        if tool is None:
            raise Failed("no_recorder")
        # The recorder names its file after the second, so two screens would write the same one: each has a folder of its own.
        self.folder = Path(plan["folder"]) / f".recording-{re.sub(r'[^A-Za-z0-9-]', '_', plan['monitor'])}"
        await asyncio.to_thread(self.folder.mkdir, parents=True, exist_ok=True)
        self.plan, self.sources = plan, sources
        self.total = plan["kept"]
        self.saves.clear()
        self.proc = proc = await asyncio.create_subprocess_exec(
            *tool, *arguments(plan, sources, self.folder, wayland()), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=clean_env(), preexec_fn=die_with_parent)
        self.reader = asyncio.create_task(self._read(proc, plan, sources))
        if source := next((s for s in sources if s["ear"]), None):
            self.ear = asyncio.create_task(self._listen(source))

    async def _listen(self, source):
        device = "@DEFAULT_SOURCE@" if source["id"] == "default" else source["id"]
        if not which("parec"):
            self.tell({"event": "error", "source": self.sources.index(source), "code": "no_ear", "detail": "parec"})
            return
        while True:
            proc = await asyncio.create_subprocess_exec("parec", f"--device={device}", "--raw", "--format=s16le", "--rate=16000", "--channels=1", "--latency-msec=200",
                                                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=clean_env(), preexec_fn=die_with_parent)
            try:
                while True:
                    self.tell({"event": "voice", "pcm": await proc.stdout.readexactly(6400)})
            except asyncio.IncompleteReadError:
                pass
            finally:
                if proc.returncode is None:
                    proc.kill()
                await proc.wait()
            await asyncio.sleep(3)

    async def _read(self, proc, plan, sources):
        said = deque(maxlen=6)

        async def errors():
            while line := await proc.stderr.readline():
                said.append(line.decode(errors="replace").strip())

        async def ready():
            await asyncio.sleep(2)
            if self.proc is proc and proc.returncode is None:
                self.tell({"event": "ready", "encoder": TOOL, "hardware": not plan["software"], "hevc": plan["hevc"], "width": plan["width"], "height": plan["height"], "fps": plan["fps"]})
                await self.levels(sources)

        side = [asyncio.create_task(errors()), asyncio.create_task(ready())]
        while line := await proc.stdout.readline():
            file = Path(line.decode(errors="replace").strip())
            if self.saves and file.suffix == ".mp4":
                number, path, seconds = self.saves.popleft()
                self._next()
                try:
                    await asyncio.to_thread(shutil.move, file, path)
                    self.tell({"event": "saved", "id": number, "path": str(path), "seconds": seconds})
                except OSError as e:
                    self.tell({"event": "failed", "id": number, "code": "write", "detail": str(e)})
        code = await proc.wait()
        await asyncio.wait(side, timeout=1)
        for task in side:
            task.cancel()
        if self.proc is proc:
            self.proc = None
            if self.ear:
                self.ear.cancel()
            self.tell({"event": "gone", "code": "permission" if code == CANCELLED else "stopped", "detail": " ".join(said)[-400:], "refused": code == CANCELLED})

    @staticmethod
    def _signal(proc, number):
        try:
            # Flatpak starts the recorder in a sandbox of its own, and does not pass signals on.
            inside = [p for p in psutil.Process(proc.pid).children(recursive=True) if p.name() == TOOL[:15] or p.name() == TOOL]
            os.kill(inside[-1].pid if inside else proc.pid, number)
        except (OSError, psutil.Error):
            pass

    async def save(self, number, path, seconds, screen=0):
        if self.proc is None:
            raise Failed("stopped")
        self.saves.append((number, path, length_for(seconds, self.total) or self.total))
        if len(self.saves) == 1:
            self._next()

    # The recorder remembers a single request, so the next one waits for the file of the one before.
    def _next(self):
        if self.saves and self.proc:
            length = self.saves[0][2]
            self._signal(self.proc, signal.SIGUSR1 if length == self.total else signal.SIGRTMIN + LENGTHS[length])

    def forget(self, number):
        first = self.saves[0][0] if self.saves else None
        self.saves = deque(s for s in self.saves if s[0] != number)
        if first == number:
            self._next()

    # shortcut: a video is encoded beside the clips, because the recorder cannot pause one while it keeps them. Share the encoder once it can.
    async def record(self, number, path, screen=0, since=None):
        partial, tool = path.with_name(path.name + ".part"), command()
        if tool is None:
            raise Failed("no_recorder")
        proc = await asyncio.create_subprocess_exec(
            *tool, *arguments(self.plan, self.sources, partial, wayland(), replay=False), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, env=clean_env(), preexec_fn=die_with_parent)
        self.films[number] = film = {"proc": proc, "paused": False}
        film["end"] = asyncio.create_task(self._film(number, proc, partial, path))
        # Until its file is there, the recorder does not listen to signals: one of them would end it.
        limit = time.monotonic() + PATIENCE
        while proc.returncode is None and not partial.exists():
            if time.monotonic() > limit:
                proc.kill()
                raise Failed("stopped", "the video did not start")
            await asyncio.sleep(0.1)
        await self.levels(self.sources)

    async def _film(self, number, proc, partial, path):
        code = await proc.wait()
        del self.films[number]
        try:
            if code or not partial.stat().st_size:
                raise OSError(f"exit {code}")
            partial.rename(path)
            self.tell({"event": "recorded", "id": number, "path": str(path)})
        except OSError as e:
            partial.unlink(missing_ok=True)
            self.tell({"event": "failed", "id": number, "code": "permission" if code == CANCELLED else "write", "detail": str(e)})

    async def pause(self, number, on):
        film = self.films.get(number)
        # The signal changes the state, whatever it is.
        if film and film["paused"] != on:
            film["paused"] = on
            self._signal(film["proc"], signal.SIGUSR2)

    async def finish(self, number):
        if film := self.films.get(number):
            self._signal(film["proc"], signal.SIGINT)
            asyncio.get_running_loop().call_later(PATIENCE, self._kill, film["proc"])

    @staticmethod
    def _kill(proc):
        if proc.returncode is None:
            proc.kill()

    async def levels(self, sources):
        self.sources = sources
        # The recorder has no volume per source, but the sound server has one for each device it listens to.
        if not which("pactl"):
            return
        try:
            streams = json.loads(await arun("pactl", "-f", "json", "list", "source-outputs"))
        except (OSError, RuntimeError, ValueError):
            return
        for source in sources:
            if source["kind"] == "app":
                continue
            wanted = f"gsr-{sound(source).removeprefix('device:')}"
            for stream in streams:
                if wanted in (stream.get("properties") or {}).values():
                    try:
                        await arun("pactl", "set-source-output-volume", str(stream["index"]), f"{round(source['level'] * 100)}%")
                    except (OSError, RuntimeError):
                        pass

    async def close(self):
        await self._end()
        if self.folder:
            await asyncio.to_thread(shutil.rmtree, self.folder, ignore_errors=True)

    async def _end(self):
        if self.ear:
            self.ear.cancel()
        proc, self.proc = self.proc, None
        if proc is None or proc.returncode is not None:
            return
        self._signal(proc, signal.SIGINT)
        try:
            await asyncio.wait_for(proc.wait(), 5)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()


def can_install():
    return deps.status()["family"] == "arch" and which("pkexec") is not None or which("flatpak") is not None


async def install():
    if deps.status()["family"] == "arch" and which("pkexec"):
        args = ["pkexec", "pacman", "-S", "--needed", "--noconfirm", TOOL]
    else:
        # On AMD and Intel, the recorder can only read a screen when it is installed for the whole system.
        args = ["flatpak", "install", "--system", "-y", "--noninteractive", "https://dl.flathub.org/repo/appstream/" + FLATPAK + ".flatpakref"]
    await arun(*args, timeout=900)

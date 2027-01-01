import asyncio
import json
import platform
import subprocess
import sys
from pathlib import Path

from dashhub.core.paths import BUNDLE, FROZEN
from dashhub.platform.xdg import clean_env

HERE = Path(__file__).resolve().parent
NAME = "dashhub-clip.exe" if sys.platform == "win32" else "dashhub-clip"
FLAGS = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
LINE = 1 << 20
DLL_NOT_FOUND = (0xC0000135, 0xC0000135 - (1 << 32))
REFUSED, HALTED = 77, 78

if sys.platform == "win32":
    import ctypes

    # A program that misses a library would otherwise open a system window and wait for a click. Programs inherit this mode.
    ctypes.windll.kernel32.SetErrorMode(ctypes.windll.kernel32.GetErrorMode() | 1)


class Failed(Exception):
    def __init__(self, code, detail=""):
        super().__init__(detail or code)
        self.code = code
        self.detail = detail


def program():
    built = [HERE / "native" / NAME] if FROZEN else [BUNDLE / "engines" / "clip" / "target" / "release" / NAME]
    return next((p for p in built if p.is_file()), None)


# Windows without the Media Feature Pack ("N" editions) has none of the video libraries, so the program cannot even load.
def ending(code):
    return "media_pack" if code in DLL_NOT_FOUND else "permission" if code == REFUSED else "stopped"


class Native:
    def __init__(self, tell):
        self.tell = tell
        self.proc = None
        self.reader = None

    @property
    def alive(self):
        return self.proc is not None and self.proc.returncode is None

    async def _spawn(self, *args):
        if sys.platform == "darwin" and int(platform.mac_ver()[0].partition(".")[0] or 0) < 13:
            raise Failed("old_system")
        exe = program()
        if exe is None:
            raise Failed("missing")
        try:
            return await asyncio.create_subprocess_exec(str(exe), *args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                                        creationflags=FLAGS, limit=LINE, env=clean_env())
        except OSError as e:
            raise Failed("missing", str(e)) from None

    async def look(self):
        proc = await self._spawn("list")
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), 20)
        except asyncio.TimeoutError:
            proc.kill()
            raise Failed("stopped", "list: timeout") from None
        try:
            found = json.loads(out)
        except ValueError:
            raise Failed(ending(proc.returncode), f"list: exit {proc.returncode}") from None
        if "monitors" not in found:
            raise Failed(found.get("code") or "stopped", found.get("detail") or "")
        return found

    async def open(self, plans, sources):
        self.proc = proc = await self._spawn()
        self._send([{"monitor": plan["monitor"], "strict": plan["strict"], "height": 0 if plan["native"] else plan["height"], "fps": plan["fps"], "bitrate": plan["bitrate"],
                    "seconds": plan["kept"], "hevc": plan["hevc"], "software": plan["software"],
                    "sources": [{k: s[k] for k in ("id", "kind", "level", "ear")} for s in sources]} for plan in plans])
        self.reader = asyncio.create_task(self._read(proc))

    def _send(self, order):
        if self.proc is None:
            raise Failed("stopped")
        try:
            self.proc.stdin.write((json.dumps(order) + "\n").encode())
        except (OSError, RuntimeError):
            pass

    async def _read(self, proc):
        while line := await proc.stdout.readline():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if event.get("event") == "voice":
                event["pcm"] = bytes.fromhex(event["pcm"])
            self.tell(event)
        code = await proc.wait()
        if self.proc is proc:
            self.proc = None
            self.tell({"event": "gone", "code": ending(code), "detail": f"exit {code}", "halted": code == HALTED})

    async def save(self, number, path, seconds, screen):
        self._send({"do": "save", "id": number, "path": str(path), "seconds": seconds, "screen": screen})

    async def look_back(self, number, seconds, screen):
        self._send({"do": "look", "id": number, "seconds": seconds, "screen": screen})

    def forget(self, number):
        pass

    async def record(self, number, path, screen, since=None):
        self._send({"do": "record", "id": number, "path": str(path), "screen": screen, "since": since})

    async def pause(self, number, on):
        self._send({"do": "pause", "id": number, "on": on})

    async def finish(self, number):
        self._send({"do": "finish", "id": number})

    async def levels(self, sources):
        self._send({"do": "levels", "levels": [s["level"] for s in sources]})

    async def close(self):
        proc, self.proc = self.proc, None
        if proc is None or proc.returncode is not None:
            return
        proc.stdin.close()
        try:
            await asyncio.wait_for(proc.wait(), 3)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()

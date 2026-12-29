import asyncio
import os
import re
import sys

from dashhub.platform.xdg import clean_env, which

from .base import COLORS, DIGITS, Adapter

# The "user control" codes of the HDMI-CEC specification.
KEYS = {
    "ok": 0x00, "up": 0x01, "down": 0x02, "left": 0x03, "right": 0x04, "home": 0x09, "menu": 0x0A, "back": 0x0D,
    **{d: 0x20 + int(d) for d in DIGITS}, "enter": 0x2B, "channel_up": 0x30, "channel_down": 0x31, "input": 0x34, "info": 0x35,
    "volume_up": 0x41, "volume_down": 0x42, "mute": 0x43, "play": 0x44, "stop": 0x45, "pause": 0x46, "record": 0x47, "rewind": 0x48, "forward": 0x49,
    "next": 0x4B, "previous": 0x4C, "guide": 0x53, "exit": 0x0D, **dict(zip(COLORS, (0x72, 0x73, 0x74, 0x71))),
}
SOUND = {"volume_up": "volup", "volume_down": "voldown", "mute": "mute"}
READY = 20
ASK = 15


def program():
    """HDMI-CEC needs an adapter and the cec-client program (libCEC), which people install themselves: its licence is not DashHub's."""
    if found := which("cec-client"):
        return found
    if sys.platform == "win32":
        for root in filter(None, (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"))):
            for name in ("x64/cec-client.exe", "cec-client.exe"):
                path = os.path.join(root, "Pulse-Eight", "USB-CEC Adapter", name)
                if os.path.exists(path):
                    return path
    return None


class Cec(Adapter):
    kind = "cec"
    keys = ("power_on", "power_off", *KEYS)

    def __init__(self, device, hub):
        super().__init__(device, hub)
        self.proc = None
        self.sources = [{"id": str(n), "name": f"HDMI {n}"} for n in range(1, 5)]

    @property
    def can(self):
        return ("on", "off", "sources") if self.state["online"] else ()

    async def session(self):
        path = program()
        if not path:
            raise ConnectionError
        flags = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
        proc = await asyncio.create_subprocess_exec(path, "-t", "p", "-o", "DashHub", "-d", "1", stdin=asyncio.subprocess.PIPE,
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, env=clean_env(), **flags)
        ask = None
        try:
            async with asyncio.timeout(READY):
                while "waiting for input" not in (line := await self._line(proc)):
                    if "unable to open" in line or "no serial port" in line.lower():
                        raise ConnectionError
            self.proc = proc
            self.online()
            ask = asyncio.create_task(self._ask())
            while True:
                if m := re.search(r"power status: (.+)", await self._line(proc)):
                    said = m[1].strip()
                    self.update(power=True if said == "on" else False if said == "standby" else None)
        finally:
            self.proc = None
            if ask:
                ask.cancel()
            if proc.returncode is None:
                proc.kill()
            await proc.wait()

    @staticmethod
    async def _line(proc):
        line = await proc.stdout.readline()
        if not line:
            raise ConnectionError
        return line.decode("utf-8", "replace")

    async def _ask(self):
        while True:
            await self._tell("pow 0")
            await asyncio.sleep(ASK)

    async def _tell(self, *commands):
        if not self.proc:
            self.again.set()
            raise ConnectionError(self.hub.t("remotes.not_answering", name=self.device["name"]))
        self.proc.stdin.write("".join(f"{c}\n" for c in commands).encode())
        await self.proc.stdin.drain()

    async def press(self, key):
        if key in ("power_on", "power_off"):
            await self._tell("on 0" if key == "power_on" else "standby 0", "pow 0")
        elif key in SOUND:
            # The TV passes the sound keys on to an amplifier when there is one.
            await self._tell(SOUND[key])
        else:
            await self._tell(f"tx 40:44:{KEYS[key]:02X}", "tx 40:45")

    async def set_source(self, source):
        if source not in {s["id"] for s in self.sources}:
            raise ValueError(self.hub.t("remotes.no_sources"))
        await self._tell(f"tx 4F:82:{int(source)}0:00")


async def pair(hub, flow, device):
    if not program():
        raise RuntimeError(hub.t("remotes.cec_missing"))

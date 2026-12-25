import asyncio
import re

from .base import Adapter

KEYS = {
    "power_on": "PWON", "power_off": "PWSTANDBY", "volume_up": "MVUP", "volume_down": "MVDOWN",
    "up": "MNCUP", "down": "MNCDN", "left": "MNCLT", "right": "MNCRT", "ok": "MNENT", "back": "MNRTN", "menu": "MNMEN ON", "info": "MNINF",
    "settings": "MNOPT", "play": "NS9A", "pause": "NS9B", "stop": "NS9C", "next": "NS9D", "previous": "NS9E",
}
SOURCES = {
    "CD": "CD", "PHONO": "Phono", "TUNER": "Tuner", "DVD": "DVD", "BD": "Blu-ray", "TV": "TV Audio", "SAT/CBL": "CBL/SAT", "MPLAY": "Media Player",
    "GAME": "Game", "AUX1": "AUX 1", "AUX2": "AUX 2", "NET": "Network", "BT": "Bluetooth", "USB": "USB", "8K": "8K",
}
PORT = 23
# The receiver drops commands that come faster than this.
GAP = 0.06
PING = 40


def level(text):
    """The receiver writes 50.5 as 505."""
    return int(text) / 10 if len(text) == 3 else float(int(text))


class Denon(Adapter):
    kind = "denon"
    icon = "speaker"
    keys = ("power", *KEYS, "mute")

    def __init__(self, device, hub):
        super().__init__(device, hub)
        self.writer = None
        self.lock = asyncio.Lock()
        self.top = 98.0
        self.names, self.gone = dict(SOURCES), set()

    @property
    def can(self):
        return ("volume", "sources", "on", "off") if self.state["online"] else ()

    async def session(self):
        async with asyncio.timeout(4):
            reader, self.writer = await asyncio.open_connection(self.address, PORT)
        ask = None
        try:
            self.online()
            self._list()
            ask = asyncio.create_task(self._ask())
            while True:
                async with asyncio.timeout(PING * 2):
                    line = await reader.readuntil(b"\r")
                self._take(line.decode("utf-8", "replace").strip())
        except (asyncio.IncompleteReadError, asyncio.LimitOverrunError) as e:
            raise ConnectionError from e
        finally:
            if ask:
                ask.cancel()
            self.writer.close()
            self.writer = None

    async def _ask(self):
        for command in ("PW?", "MV?", "MU?", "SI?", "SSFUN ?", "SSSOD ?"):
            await self._send(command)
        while True:
            await asyncio.sleep(PING)
            await self._send("PW?")

    async def _send(self, command):
        if not self.writer:
            self.again.set()
            raise ConnectionError(self.hub.t("remotes.not_answering", name=self.device["name"]))
        async with self.lock:
            self.writer.write(command.encode() + b"\r")
            await self.writer.drain()
            await asyncio.sleep(GAP)

    def _list(self):
        self.sources = [{"id": k, "name": v} for k, v in self.names.items() if k not in self.gone]
        self.hub.changed()

    def _take(self, line):
        head, rest = line[:2], line[2:].strip()
        if head == "PW":
            self.update(power=rest == "ON")
        elif head == "MU" and rest in ("ON", "OFF"):
            self.update(muted=rest == "ON")
        elif head == "MV" and (m := re.fullmatch(r"MAX\s*(\d{2,3})", rest)):
            self.top = level(m[1]) or 98.0
        elif head == "MV" and re.fullmatch(r"\d{2,3}", rest):
            self.update(volume=round(min(level(rest) / self.top, 1), 3))
        elif head == "SI" and rest:
            if rest not in self.names:
                self.names[rest] = rest
                self._list()
            self.update(source=rest)
        elif (m := re.fullmatch(r"SSFUN(\S+) (.+)", line)) and m[1] != "END":
            self.names[m[1]] = m[2].strip()
            self._list()
        elif m := re.fullmatch(r"SSSOD(\S+) (USE|DEL)", line):
            (self.gone.add if m[2] == "DEL" else self.gone.discard)(m[1])
            self._list()

    async def press(self, key):
        if key == "power":
            key = "power_off" if self.state["power"] else "power_on"
        await self._send(("MUOFF" if self.state["muted"] else "MUON") if key == "mute" else KEYS[key])

    async def set_volume(self, value):
        steps = round(value * self.top * 2)
        await self._send(f"MV{steps // 2:02d}{'5' if steps % 2 else ''}")

    async def set_source(self, source):
        if not re.fullmatch(r"[A-Z0-9/. ]{1,20}", source):
            raise ValueError(self.hub.t("remotes.no_sources"))
        await self._send(f"SI{source}")


async def pair(hub, flow, device):
    try:
        async with asyncio.timeout(4):
            _, writer = await asyncio.open_connection(device["address"], PORT)
        writer.close()
    except (OSError, TimeoutError):
        raise ConnectionError(hub.t("remotes.cannot_reach", address=device["address"])) from None

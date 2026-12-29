import asyncio
import re
import socket

import aiohttp

TIMEOUT = aiohttp.ClientTimeout(total=4)
BAD = (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, LookupError, TypeError, AttributeError)
RETRY = (2, 4, 8, 15, 30)

# Every button a remote can have, in the order the editor lists them, with its icon. An adapter offers only those its protocol knows.
KEYS = {
    "power": "power", "power_on": "power", "power_off": "power",
    "up": "chevron-up", "down": "chevron-down", "left": "chevron-left", "right": "chevron-right", "ok": "target",
    "back": "undo", "home": "home", "menu": "menu", "exit": "x", "info": "info", "guide": "calendar", "settings": "settings", "search": "search",
    "volume_up": "plus", "volume_down": "minus", "mute": "volume-off", "channel_up": "arrow-up", "channel_down": "arrow-down", "input": "swap",
    "play_pause": "play", "play": "play", "pause": "pause", "stop": "stop", "previous": "prev", "next": "next",
    "rewind": "rewind", "forward": "forward", "record": "record", "subtitles": "subtitles",
    "red": "drop", "green": "drop", "yellow": "drop", "blue": "drop",
    **{str(n): "dial" for n in range(10)}, "enter": "check", "delete": "backspace",
}
DIGITS = tuple("0123456789")
NAV = ("up", "down", "left", "right", "ok", "back")
COLORS = ("red", "green", "yellow", "blue")


class Unpaired(Exception):
    """The device no longer accepts what DashHub was given when it was added."""


def slug(text):
    """A name that can sit in a state path: no dot, no space."""
    return re.sub(r"[^\w-]+", "_", str(text or "")).strip("_")[:80] or "x"


def wake(mac):
    raw = bytes.fromhex(re.sub(r"[^0-9A-Fa-f]", "", str(mac or "")))
    if len(raw) != 6:
        return False
    from dashhub.platform.interfaces import networks

    packet = b"\xff" * 6 + raw * 16
    for target in dict.fromkeys(["255.255.255.255", *(n["broadcast"] for n in networks() if n["broadcast"])]):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            for port in (9, 7):
                try:
                    s.sendto(packet, (target, port))
                except OSError:
                    pass
    return True


class Adapter:
    """One device. `state` holds only what the device said: None means it does not say."""

    kind = ""
    icon = "tv"
    polled = False
    keys = ()
    types = False

    def __init__(self, device, hub):
        self.device, self.hub = device, hub
        self.sources, self.apps = [], []
        self.again = asyncio.Event()
        self.problem = "connecting"
        self.state = self.blank()

    @staticmethod
    def blank():
        return {"online": False, "power": None, "volume": None, "muted": None, "source": None, "app": None, "playing": None, "title": None}

    @property
    def address(self):
        return self.device["address"]

    @property
    def can(self):
        """What this device lets DashHub do besides pressing a button: volume (set a level), sources, apps, text, on (from standby), off."""
        return ()

    def update(self, **values):
        fresh = {**self.state, **values}
        if fresh != self.state:
            self.state = fresh
            self.hub.changed()

    def online(self):
        self.problem = None
        self.update(online=True)

    def offline(self, problem="off"):
        self.problem = problem
        self.state = self.blank()
        self.hub.changed()

    def keep(self, **values):
        """Remember what the device said about itself, such as the address that wakes it."""
        if any(self.device.get(k) != v for k, v in values.items()):
            self.device.update(values)
            self.hub.save()

    async def run(self):
        """Stay connected. A polled device has nothing to hold open."""
        if self.polled:
            return
        tries = 0
        while True:
            problem = "off"
            try:
                await self.session()
            except Unpaired:
                problem = "pair"
            except BAD as e:
                if not isinstance(e, (OSError, asyncio.TimeoutError, aiohttp.ClientError)):
                    print(f"remotes: {self.kind} link failed: {e!r}", flush=True)
            except Exception as e:
                print(f"remotes: {self.kind} link failed: {e!r}", flush=True)
            tries = 0 if self.state["online"] else tries + 1
            self.offline(problem)
            self.again.clear()
            try:
                await asyncio.wait_for(self.again.wait(), 600 if problem == "pair" else RETRY[min(tries, len(RETRY) - 1)])
                tries = 0
            except asyncio.TimeoutError:
                pass

    async def session(self):
        raise NotImplementedError

    async def poll(self):
        pass

    async def close(self):
        pass

    async def press(self, key):
        raise NotImplementedError

    async def turn(self, on):
        """Turn on or off. Raises when the device has no way to do it."""
        key = "power_on" if on else "power_off"
        if key in self.keys:
            return await self.press(key)
        if self.state["power"] is on:
            return None
        if self.state["power"] is None or "power" not in self.keys:
            raise RuntimeError(self.hub.t("remotes.power_unknown"))
        return await self.press("power")

    async def set_volume(self, value):
        raise RuntimeError(self.hub.t("remotes.no_level"))

    async def set_source(self, source):
        raise RuntimeError(self.hub.t("remotes.no_sources"))

    async def open_app(self, app):
        raise RuntimeError(self.hub.t("remotes.no_apps"))

    async def type(self, text):
        raise RuntimeError(self.hub.t("remotes.no_text"))


async def fetch(hub, url):
    async with hub.http.get(url, timeout=TIMEOUT) as r:
        r.raise_for_status()
        return await r.json(content_type=None)


async def reachable(address, port, seconds=2):
    try:
        async with asyncio.timeout(seconds):
            _, writer = await asyncio.open_connection(address, port)
    except (OSError, TimeoutError):
        return False
    writer.close()
    return True

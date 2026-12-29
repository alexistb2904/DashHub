"""The Computer extension's PC part on a fake host. DASHHUB_DATA must be set before the import."""
import asyncio
import tempfile
from pathlib import Path

from dashhub.api import Plugin
from dashhub.platform.activity_native import IdleSample
from dashhub.platform.pc.integration import PcIntegration


class Pc(PcIntegration, Plugin):
    """The Computer extension's PC part alone: `base` stands for what the extension reads itself, and System's readings
    are in the host's state."""
    id = "windows"

    async def start(self):
        self.base = {"running": {}}
        await self.pc_start()

    async def poll(self):
        state = await self.pc_poll(dict(self.base))
        self.host.set_state(self.id, state)
        return state

    async def stop(self):
        await self.pc_stop()


class Host:
    def __init__(self):
        self.state, self.data, self.ran = {"system": {"cpu": 12, "cpu_temp": 51.5}}, Path(tempfile.mkdtemp()), []
        self.deck = {"pages": [], "sequences": [{"id": "s1", "name": "Movie night"}, {"id": "s2", "name": "Other"}]}

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass

    def notify(self, *_, **__):
        pass

    async def run(self, actions):
        self.ran.append(actions)
        return {"client": [], "errors": []}


class Probe:
    def __init__(self):
        self.sample = IdleSample(10, False)

    async def read(self, threshold=None):
        return self.sample

    def close(self):
        pass


async def until(check, seconds=5):
    for _ in range(int(seconds * 50)):
        if check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("timed out")

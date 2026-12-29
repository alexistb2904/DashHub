"""Which of the programs that buttons open are running. Nothing is scanned when no button opens one."""
import asyncio
import math
import time

from ..dashboard import deck

SCAN_EVERY = 5


class AppWatch:
    def __init__(self, process_of, running_processes):
        self.process_of = process_of
        self.running_processes = running_processes
        self.cfg = None
        self.watched = set()
        self.running = set()
        self.scanned = -math.inf

    async def state(self, cfg):
        if cfg is not self.cfg:
            self.cfg = cfg
            self.watched = {self.process_of(a.get("path"), a.get("process")) for a in deck.all_actions(cfg)
                            if a.get("do") == "windows.app"} - {""}
            self.scanned = -math.inf
        if not self.watched:
            return {}
        if time.monotonic() - self.scanned >= SCAN_EVERY:
            self.running = await asyncio.to_thread(self.running_processes)
            self.scanned = time.monotonic()
        return {name: True for name in sorted(self.watched & self.running)}

    def changed(self):
        self.scanned = -math.inf

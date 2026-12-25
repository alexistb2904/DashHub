"""What the paired phones do for DashHub with their own hardware: an infrared emitter, a Bluetooth keyboard and mouse.
A phone asks for its commands on a request DashHub holds until there is one, so it opens no port of its own."""
import asyncio
import itertools
import re
import time

from .companion import WAIT_LIMIT, clean_text, integer

LIVE = WAIT_LIMIT + 15
MAX_WAITING = 64
MAX_BATCH = 24
MAX_HOSTS = 12
ANSWER = 5
# A key or a code that could not leave for this long is not wanted anymore: it would play in another moment.
STALE = 5
ADDRESS = re.compile(r"[0-9A-F]{2}(?::[0-9A-F]{2}){5}")
# Why the Bluetooth keyboard of a phone is not ready, as the phone says it.
REASONS = ("old_android", "no_bluetooth", "off", "permission", "unsupported", "taken", "stopped", "")


def clean_caps(body):
    hid = body.get("hid") if isinstance(body.get("hid"), dict) else {}
    hosts = [{"address": h["address"], "name": clean_text(h.get("name")) or h["address"]} for h in (hid.get("hosts") or [])[:MAX_HOSTS]
             if isinstance(h, dict) and isinstance(h.get("address"), str) and ADDRESS.fullmatch(h["address"])]
    host = hid.get("host") if isinstance(hid.get("host"), str) and ADDRESS.fullmatch(hid["host"]) else ""
    return {"ir": body.get("ir") is True, "hid": {"ready": hid.get("ready") is True, "why": hid.get("why") if hid.get("why") in REASONS else "", "host": host,
                                                  "hosts": hosts}}


class Phones:
    def __init__(self, companions):
        self.companions, self.watchers = companions, set()
        self.caps, self.seen, self.queues, self.wakes = {}, {}, {}, {}
        self.turns, self.waiting = {}, {}
        self.there, self.looking = set(), None
        self.ids = itertools.count(1)

    def changed(self):
        for watcher in tuple(self.watchers):
            watcher()

    def _look(self):
        """A phone that went silent says nothing about it: whoever shows it is told."""
        self.looking = None
        there = set(self.all())
        if there != self.there:
            self.there = there
            self.changed()
        if there:
            self.looking = asyncio.get_running_loop().call_later(LIVE / 2, self._look)

    def report(self, uid, body):
        fresh = clean_caps(body)
        self.seen[uid] = time.monotonic()
        if uid not in self.there or self.caps.get(uid) != fresh:
            self.caps[uid] = fresh
            self.there = set(self.all())
            self.changed()
        if self.looking is None:
            self._look()
        for done in (body.get("done") or [])[:MAX_WAITING] if isinstance(body.get("done"), list) else ():
            future = self.waiting.get((uid, done.get("id"))) if isinstance(done, dict) else None
            if future and not future.done():
                error = clean_text(done.get("error"))
                future.set_exception(RuntimeError(error)) if error else future.set_result(None)

    def all(self):
        now = time.monotonic()
        return {uid: {"name": self.companions.devices[uid]["name"], **caps} for uid, caps in self.caps.items()
                if uid in self.companions.devices and now - self.seen.get(uid, -LIVE) < LIVE}

    def push(self, uid, command):
        if uid not in self.all():
            raise ConnectionError
        queue, now = self._fresh(uid), time.monotonic()
        last = queue[-1][1] if queue else None
        # A finger moves faster than the phone asks: its moves add up instead of piling up.
        if last and command["do"] in ("move", "scroll") and last["do"] == command["do"]:
            last["x"] += command["x"]
            last["y"] += command["y"]
        elif len(queue) >= MAX_WAITING:
            raise ConnectionError
        else:
            queue.append((now, dict(command)))
        self.wakes.setdefault(uid, asyncio.Event()).set()

    def _fresh(self, uid):
        # Letting go of a mouse button is never too late.
        now = time.monotonic()
        queue = self.queues[uid] = [(at, c) for at, c in self.queues.get(uid) or () if now - at < STALE or c.get("hold") == "up"]
        return queue

    async def ask(self, uid, command):
        """Push a command and wait until the phone says it is done."""
        id = next(self.ids)
        future = self.waiting[(uid, id)] = asyncio.get_running_loop().create_future()
        try:
            self.push(uid, {**command, "id": id})
            await asyncio.wait_for(future, ANSWER)
        finally:
            self.waiting.pop((uid, id), None)
            self.queues[uid] = [(at, c) for at, c in self.queues.get(uid) or () if c.get("id") != id]

    async def take(self, uid, seconds):
        """The commands of a phone, at once or as soon as there is one. Only its latest request is served: the one before may be a dead link."""
        turn = self.turns[uid] = self.turns.get(uid, 0) + 1
        wake = self.wakes.setdefault(uid, asyncio.Event())
        wake.set()
        await asyncio.sleep(0)
        if not self._fresh(uid) and integer(seconds, 1, 60):
            wake.clear()
            try:
                await asyncio.wait_for(wake.wait(), min(seconds, WAIT_LIMIT))
            except TimeoutError:
                pass
        if self.turns.get(uid) != turn:
            return []
        self.seen[uid] = time.monotonic()
        queue = self._fresh(uid)
        self.queues[uid] = queue[MAX_BATCH:]
        return [c for _, c in queue[:MAX_BATCH]]

    def gone(self, uid):
        """The phone said goodbye: what it could do is not offered anymore."""
        self.queues.pop(uid, None)
        self.there.discard(uid)
        if self.caps.pop(uid, None):
            self.changed()

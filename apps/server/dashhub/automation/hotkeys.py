import asyncio
import sys
import time

from ..core.logic import starts

GAP = 0.4
# Fast typing overlaps two letters for an instant. A shortcut made of letters alone starts at once when they go down
# together, and otherwise only once they stay down.
TOGETHER, SETTLE = 0.05, 0.15
# shortcut: a release Windows never reports (the L of Win + L, while the lock screen has the keyboard) is forgotten after this long. Ask the system for the real state of each key if a wrong match ever shows up.
STALE = 120
KINDS = ("keys", "click")
# Windows only reports the first five. Linux and macOS number the others, button6 to button16.
BUTTONS = ("left", "right", "middle", "back", "forward", *(f"button{n}" for n in range(6, 17)))
SYSTEM = "cmd" if sys.platform == "darwin" else "win"
MODIFIERS = {"ctrl": "ctrl", "control": "ctrl", "shift": "shift", "alt": "alt", "option": "alt",
             "win": SYSTEM, "cmd": SYSTEM, "command": SYSTEM, "super": SYSTEM, "meta": SYSTEM}


def Watch(emit, fail, mouse, **options):
    if sys.platform == "win32":
        from ..platform.windows.input import Watch as native
    elif sys.platform == "darwin":
        from ..platform.macos.input import Watch as native
    else:
        from ..platform.linux.input import Watch as native
    return native(emit, fail, mouse, **options)


def combo(trigger):
    """The modifiers and the other keys or buttons that must be down together."""
    keys = [k.strip().lower() for k in str(trigger.get("keys") or "").split("+") if k.strip()]
    mains = {k for k in keys if k not in MODIFIERS}
    if trigger.get("kind") == "click":
        mains.add(f"mouse:{trigger.get('button')}")
    if not mains or any(k.startswith("mouse:") and k[6:] not in BUTTONS for k in mains):
        return None
    return frozenset(MODIFIERS[k] for k in keys if k in MODIFIERS), frozenset(mains)


def times(trigger):
    try:
        return min(max(int(trigger.get("count") or 1), 1), 9)
    except (TypeError, ValueError):
        return 1


def hold(trigger):
    try:
        seconds = float(trigger.get("hold") or 0)
    except (TypeError, ValueError):
        return 0
    return min(seconds, 30) if seconds > 0 else 0


class Hotkeys:
    def __init__(self, launch, failed, released=lambda auto: None):
        self.launch, self.failed, self.released = launch, failed, released
        self.table, self.names, self.watch, self.mouse = {}, frozenset(), None, False
        self.streak, self.pending, self.down, self.waiting = {}, {}, {}, {}
        self.paused = False

    def sync(self, autos):
        table = {}
        for auto in autos:
            for trigger in starts(auto) if auto.get("enabled", True) else ():
                press = combo(trigger) if trigger.get("kind") in KINDS else None
                if press:
                    table.setdefault(press, []).append((times(trigger), hold(trigger), auto))
        self.table, self.names = table, frozenset(name for _, mains in table for name in mains)
        mouse = any(name.startswith("mouse:") for name in self.names)
        for press in list(self.waiting):
            self._drop(press)
        if self.watch and (not table or mouse != self.mouse):
            self.stop()
        self.mouse = mouse
        self._listen()

    def _listen(self):
        if self.table and not self.watch and not self.paused:
            loop = asyncio.get_running_loop()
            self.watch = Watch(lambda held, main, down=True: main in self.names and loop.call_soon_threadsafe(self.key, held, main, down),
                               lambda: loop.call_soon_threadsafe(self.failed), self.mouse)

    def stop(self):
        if self.watch:
            self.watch.stop()
        self.watch = None
        self.down.clear()

    def pause(self, paused):
        # Windows gives the keyboard to one listener per program: a recording takes it over, then hands it back.
        self.paused = paused
        if paused:
            self.stop()
        self._listen()

    def _drop(self, press):
        taps, timers = self.waiting.pop(press)
        for timer in timers:
            timer.cancel()
        return taps

    def key(self, held, main, down=True):
        now = time.monotonic()
        if not down:
            self.down.pop(main, None)
            for press in [p for p in self.waiting if main in p[1]]:
                for auto in self._drop(press):
                    self.launch(auto)
            for (_, mains), entries in self.table.items():
                if main in mains:
                    for *_, auto in entries:
                        self.released(auto)
            return
        self.down = {name: at for name, at in self.down.items() if now - at < STALE}
        self.down[main] = now
        found = [p for p in self.table if p[0] == held and main in p[1] and p[1] <= self.down.keys()]
        # A + E pressed together is that shortcut, not also the one on E alone.
        size = max((len(mains) for _, mains in found), default=0)
        for press in found:
            if len(press[1]) == size:
                self.press(press, now)

    def press(self, key, now):
        count, at = self.streak.get(key, (0, 0))
        count = count + 1 if now - at <= GAP else 1
        wanted = {n for n, *_ in self.table.get(key, [])}
        timer = self.pending.pop(key, None)
        if timer:
            timer.cancel()
        if count >= max(wanted, default=0):
            self.streak.pop(key, None)
            self.fire(key, count)
        else:
            self.streak[key] = (count, now)
            if count in wanted:
                # A longer run of the same press exists, so wait to see whether this one goes on.
                self.pending[key] = asyncio.get_running_loop().call_later(GAP, self.fire, key, count)

    def _settle(self, held, mains):
        at = [self.down[name] for name in mains if name in self.down]
        letters = len(mains) > 1 and held <= {"shift"} and all(len(name) == 1 or name == "space" for name in mains)
        return SETTLE if letters and at and max(at) - min(at) > TOGETHER else 0

    def fire(self, key, count):
        self.pending.pop(key, None)
        settle = self._settle(*key)
        entries = [(max(seconds, settle), auto) for n, seconds, auto in self.table.get(key, []) if n == count]
        taps, longs = [auto for wait, auto in entries if not wait], [entry for entry in entries if entry[0]]
        if longs and key[1] <= self.down.keys():
            if key in self.waiting:
                self._drop(key)
            # A short press of the same keys only counts once they are up again: until then it may become the long one.
            loop = asyncio.get_running_loop()
            self.waiting[key] = taps, [loop.call_later(wait, self._long, key, auto) for wait, auto in longs]
            return
        for auto in taps:
            self.launch(auto)
            if not key[1] <= self.down.keys():
                self.released(auto)

    def _long(self, key, auto):
        if key in self.waiting:
            self.waiting[key][0].clear()
        self.launch(auto)

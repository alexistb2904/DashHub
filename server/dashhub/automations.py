import asyncio
import datetime
import os
import time
import traceback
from collections import deque

from . import devices
from .deck import checks
from .hotkeys import KINDS as PRESSED, Hotkeys
from .logic import resolve, test_all

from .vision_studio import (MAX_CONDITIONS, VisionAutomationLoop, choice, granted, grants_for,
                            reference_folder, source, synthetic_plugin)

START_DELAY = 3
WATCHED = {"when", "change", "interval", "timer"}
HISTORY = 60


def _at(text):
    hour, _, minute = str(text).partition(":")
    return (int(hour), int(minute)) if hour.strip().isdigit() and minute.strip().isdigit() else None


def clock_state(now):
    offset = now.astimezone().utcoffset() or datetime.timedelta()
    minutes = int(offset.total_seconds() // 60)
    sign = "+" if minutes >= 0 else "-"
    return {"minute": now.hour * 60 + now.minute, "weekday": now.isoweekday(), "time": f"{now.hour:02d}:{now.minute:02d}",
            "zone": os.environ.get("TZ") or now.astimezone().tzname() or "", "utc": f"UTC{sign}{abs(minutes) // 60:02d}:{abs(minutes) % 60:02d}"}


def _number(value, default=0.0):
    try:
        return max(float(value), 0.0)
    except (TypeError, ValueError):
        return default


class Automations:
    def __init__(self, host):
        self.host = host
        self.task = None
        self.clock_task = None
        self.vision_task = None
        self.running = {}
        self.history = deque(maxlen=HISTORY)
        self.last = {}
        self.armed, self.since, self.seen, self.due, self.rang = {}, {}, {}, {}, {}
        self.wake = asyncio.Event()
        self.hotkeys = Hotkeys(self.launch, self._cannot_listen)

    def _cannot_listen(self):
        for auto in self.host.deck.get("automations", []):
            if auto.get("enabled", True) and auto.get("trigger", {}).get("kind") in PRESSED:
                self.history.append({"id": auto["id"], "name": auto.get("name", auto["id"]), "at": time.time(), "ms": 0,
                                     "source": "trigger", "errors": ["input_unavailable"]})

    def start(self):
        self.task = asyncio.create_task(self._loop())
        self.clock_task = asyncio.create_task(self._clock())
        self.vision_task = asyncio.create_task(VisionAutomationLoop(self.host, self).run())

    async def stop(self):
        self.hotkeys.stop()
        for task in [self.task, self.clock_task, self.vision_task, *self.running.values()]:
            if task:
                task.cancel()
        if self.vision_task:
            await asyncio.gather(self.vision_task, return_exceptions=True)

    def find(self, aid):
        return next((a for a in self.host.deck.get("automations", []) if a.get("id") == aid), None)

    def activity(self):
        return {"runs": list(reversed(self.history)), "running": list(self.running)}

    def launch(self, auto):
        aid = auto.get("id")
        if aid in self.running or not self._allowed(auto):
            return False
        task = asyncio.create_task(self._run_trigger(auto))
        self.running[aid] = task
        task.add_done_callback(lambda _: self.running.pop(aid, None))
        return True

    @staticmethod
    def _vision_conditions(auto):
        only = auto.get("only")
        conds = only.get("conds") if isinstance(only, dict) else None
        return [c["vision"] for c in conds or [] if isinstance(c, dict) and "vision" in c]

    def _allowed(self, auto):
        only = auto.get("only") or {}
        if not self._vision_conditions(auto):
            if only.get("conds") and not test_all(self.host.state, only["conds"], only.get("join")):
                return False
        last = self.last.get(auto.get("id"))
        return not last or time.time() - last >= _number(auto.get("cooldown"))

    async def _check_vision_gate(self, auto):
        only = auto["only"]
        current = [c for c in only["conds"] if isinstance(c, dict) and "vision" not in c]
        any_of = only.get("join") == "or"
        if current:
            settled = test_all(self.host.state, current, only.get("join"))
            if settled == any_of:
                return settled, None
        probes = self._vision_conditions(auto)
        if len(probes) > MAX_CONDITIONS:
            return False, "vision_too_many_conditions"
        permits = await asyncio.to_thread(grants_for, self.host)
        folder = reference_folder(self.host)
        failed = None
        for i, raw in enumerate(probes):
            try:
                if not isinstance(raw, dict):
                    raise ValueError("unconfigured")
                probe = source(raw, folder)
                if not granted(permits, auto["id"], probe):
                    raise ValueError("unapproved")
            except (OSError, KeyError, TypeError, ValueError):
                if not any_of:
                    return False, "vision_reconfigure"
                failed = "vision_reconfigure"
                continue
            try:
                stub = synthetic_plugin(self.host, f"__vision_gate_{auto['id']}_{i}", folder)
                results = await self.host.vision.read(stub, {"source": probe["spec"]},
                                                      monitor=probe["monitor"], hz=probe["hz"])
                matched = choice(results["source"]["value"], probe["comparison"])
                if matched is None:
                    error = "vision_read_unavailable"
                else:
                    error = None
            except (OSError, RuntimeError, TimeoutError, ValueError):
                matched, error = None, "vision_read_unavailable"
            if matched is any_of:
                return matched, None
            if matched is None:
                if not any_of:
                    return False, error
                failed = failed or error
        return (not any_of), failed

    async def _run_trigger(self, auto):
        if self._vision_conditions(auto):
            ok, error = await self._check_vision_gate(auto)
            if error:
                self.history.append({"id": auto["id"], "name": auto.get("name", auto["id"]),
                                     "at": time.time(), "ms": 0, "source": "trigger", "errors": [error]})
            if not ok or auto != self.find(auto["id"]):
                return
        return await self.run(auto, "trigger")

    async def manual(self, auto):
        if self._vision_conditions(auto):
            if auto["id"] in self.running:
                return {"errors": [], "skipped": "busy"}
            ok, error = await self._check_vision_gate(auto)
            if not ok or auto != self.find(auto["id"]):
                return {"errors": [error] if error else [], "skipped": "conditions"}
        return await self.run(auto, "manual")

    async def run(self, auto, source):
        aid, name = auto.get("id"), auto.get("name") or auto.get("id")
        self.last[aid] = started = time.time()
        out = {"client": [], "errors": []}
        token = devices.unattended.set(True)
        try:
            out = await self.host.run(auto.get("actions"))
        except Exception:
            out["errors"].append(traceback.format_exc(limit=2).strip().splitlines()[-1])
            print(f"Automation \"{name}\" failed:\n{traceback.format_exc()}", flush=True)
        finally:
            devices.unattended.reset(token)
        # Nobody waits on an automation's answer: what it asks of the screens (a page, a profile) goes to all of them.
        if out.get("client"):
            self.host.publish("client", out["client"])
        for error in out["errors"]:
            print(f"Automation \"{name}\": {error}", flush=True)
        self.history.append({"id": aid, "name": name, "at": started, "ms": round((time.time() - started) * 1000),
                             "source": source, "errors": out["errors"][:5]})
        return out

    async def _loop(self):
        await asyncio.sleep(START_DELAY)
        for auto in self.host.deck.get("automations", []):
            if auto.get("enabled", True) and auto.get("trigger", {}).get("kind") == "start":
                self.launch(auto)
        minute = synced = None
        while True:
            pressed = [*self.host.deck.get("automations", []), *self.host.shortcuts()]
            if synced != pressed:
                synced = pressed
                self.hotkeys.sync(pressed)
            now = datetime.datetime.now()
            new_minute = now.strftime("%Y-%m-%d %H:%M") != minute
            minute = now.strftime("%Y-%m-%d %H:%M")
            for auto in list(self.host.deck.get("automations", [])):
                try:
                    self._check(auto, now, new_minute, time.monotonic())
                except Exception as e:
                    print(f"Automation \"{auto.get('name')}\" is unreadable: {e!r}", flush=True)
            await self._rest(now)

    async def _clock(self):
        while True:
            now = datetime.datetime.now()
            self.host.set_state("clock", clock_state(now))
            await asyncio.sleep(60.05 - now.second - now.microsecond / 1e6)

    async def _rest(self, now):
        autos = [a for a in self.host.deck.get("automations", []) if a.get("enabled", True)]
        kinds = {a.get("trigger", {}).get("kind") for a in autos}
        if kinds & WATCHED:
            delay = checks(self.host.deck)["automations"]
        else:
            for tracked in (self.armed, self.since, self.seen, self.due, self.rang):
                tracked.clear()
            delay = 60.05 - now.second - now.microsecond / 1e6 if "time" in kinds else None
        try:
            await asyncio.wait_for(self.wake.wait(), delay)
        except asyncio.TimeoutError:
            pass
        self.wake.clear()

    def _check(self, auto, now, new_minute, mono):
        trigger, on, aid = auto.get("trigger", {}), auto.get("enabled", True), auto["id"]
        kind = trigger.get("kind")
        if kind == "when":
            true = test_all(self.host.state, trigger.get("conds"), trigger.get("join"))
            if not true or not on:
                self.armed[aid] = not true
                self.since.pop(aid, None)
            elif self.armed.get(aid) and mono - self.since.setdefault(aid, mono) >= _number(trigger.get("hold")):
                self.armed[aid] = False
                self.launch(auto)
        elif kind == "change":
            # shortcut: polled at the check speed (every 0.25 to 3 s), so a value that flips and flips back in between is missed. Hook set_state if that matters.
            value = resolve(self.host.state, trigger.get("path", "")) if trigger.get("path") else None
            key = (trigger.get("path"), value)
            before = self.seen.get(aid)
            self.seen[aid] = key
            if on and before and before[0] == key[0] and before[1] != value:
                self.launch(auto)
        elif kind == "interval":
            every = max(_number(trigger.get("every"), 15), 1) * 60
            plan = self.due.get(aid)
            if not on or not plan or plan[0] != every:
                self.due[aid] = (every, mono + every)
            elif mono >= plan[1]:
                self.due[aid] = (every, mono + every)
                self.launch(auto)
        elif kind == "timer":
            wanted, at = trigger.get("timer"), time.time() * 1000
            runs = {wid: run["ends"] for wid, run in (self.host.state.get("timer") or {}).items() if run.get("ends") and run.get("since") is not None}
            runs.update((w["id"], w["until"]) for page in self.host.deck.get("pages", []) for w in page.get("widgets", [])
                        if w.get("type") == "timer" and w.get("mode") == "date" and isinstance(w.get("until"), (int, float)))
            done = {(wid, ends) for wid, ends in runs.items() if ends <= at and (not wanted or wid == wanted)}
            before = self.rang.get(aid)
            self.rang[aid] = done
            # The first look only remembers: a timer that ended while DashHub was off does not fire late.
            if on and before is not None and done - before:
                self.launch(auto)
        elif kind == "time" and on and new_minute and _at(trigger.get("at")) == (now.hour, now.minute):
            days = {str(d) for d in trigger.get("days") or []}
            if not days or str(now.isoweekday()) in days:
                self.launch(auto)

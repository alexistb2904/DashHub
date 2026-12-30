import asyncio
import os
import sys
import tempfile
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from dashhub.automation.automations import Automations  # noqa: E402
from dashhub.builtin.timers import clean  # noqa: E402
from dashhub.core import logic as live  # noqa: E402
from dashhub.extensions.host import Host as RealHost  # noqa: E402


class FakeHost:
    def __init__(self):
        self.state, self.deck, self.ran = {"system": {"cpu": 10}, "media": {"title": "A"}}, {"automations": []}, []

        self.pressed, self.tasks = [], {}

    def shortcuts(self):
        return self.pressed

    async def run(self, actions):
        self.ran.append(actions[0]["do"])
        return {"client": [], "errors": []}


async def engine():
    fake = FakeHost()
    autos = Automations(fake)
    now = __import__("datetime").datetime(2026, 12, 5, 12, 0)
    hot = {"id": "hot", "enabled": True, "trigger": {"kind": "when", "conds": [{"path": "system.cpu", "op": ">", "value": "90"}], "hold": 5},
           "actions": [{"do": "hot"}]}
    song = {"id": "song", "enabled": True, "trigger": {"kind": "change", "path": "media.title"}, "cooldown": 60, "actions": [{"do": "song"}],
            "only": {"conds": [{"path": "system.cpu", "op": "<", "value": "50"}]}}
    tick = {"id": "tick", "enabled": True, "trigger": {"kind": "interval", "every": 1}, "actions": [{"do": "tick"}]}

    async def step(mono):
        for a in (hot, song, tick):
            autos._check(a, now, False, mono)
        await asyncio.sleep(0)
        await asyncio.sleep(0)

    await step(0)
    fake.state["system"]["cpu"] = 95
    await step(1)
    await step(5)
    assert fake.ran == [], fake.ran
    await step(6.5)
    await step(30)
    assert fake.ran == ["hot"], fake.ran
    fake.state["media"]["title"] = "B"
    await step(31)
    assert fake.ran == ["hot"], "only-if must block while the CPU is busy"
    fake.state["system"]["cpu"] = 10
    fake.state["media"]["title"] = "C"
    await step(32)
    fake.state["media"]["title"] = "D"
    await step(33)
    assert fake.ran == ["hot", "song"], "cooldown must hold back the second change"
    await step(61)
    assert fake.ran == ["hot", "song", "tick"], fake.ran
    assert [r["source"] for r in autos.activity()["runs"]] == ["trigger"] * 3 and autos.activity()["running"] == []


asyncio.run(engine())


async def first_value():
    fake = FakeHost()
    fake.tasks = {"discord": None, "twitch": None}
    autos = Automations(fake)
    call = {"id": "call", "enabled": True, "trigger": {"kind": "change", "path": "discord.channel"}, "actions": [{"do": "call"}]}

    async def step(state):
        fake.state["discord"] = state
        autos._check(call, None, False, 0)
        await asyncio.sleep(0)
        await asyncio.sleep(0)

    for state in (None, {"channel": "General"}, None, {"channel": "Music"}):
        await step(state)
    assert fake.ran == [], "the first value of an extension that starts, or of a PC that comes back, is not a change"
    await step({"channel": None})
    await step({"channel": "General"})
    assert fake.ran == ["call", "call"], "an empty value it did publish counts"

    fake.state["twitch"] = {"live": False}
    for path in ("twitch_feed", "flow.at", "pc-0a1b2c3d_media.title"):
        fake.ran.clear()
        event = {"id": path, "enabled": True, "trigger": {"kind": "change", "path": path}, "actions": [{"do": path}]}
        autos._check(event, None, False, 0)
        fake.state.update({"twitch_feed": [{"id": "1"}], "flow": {"at": 5}, "pc-0a1b2c3d_media": {"title": "A"}})
        autos._check(event, None, False, 1)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert fake.ran == ([] if path.startswith("pc-") else [path]), "the first event counts, the first reading does not"
        for key in ("twitch_feed", "flow", "pc-0a1b2c3d_media"):
            del fake.state[key]


asyncio.run(first_value())


async def timer_trigger():
    import time as clock
    fake = FakeHost()
    autos = Automations(fake)
    ring = {"id": "ring", "enabled": True, "trigger": {"kind": "timer", "timer": "t1"}, "actions": [{"do": "ring"}]}
    past = clock.time() * 1000 - 5000
    fake.state["timer"] = {"t1": {"before": 0, "since": past - 60000, "ends": past}}
    autos._check(ring, None, False, 0)
    await asyncio.sleep(0)
    assert fake.ran == [], "a timer that ended before the first look must not fire"
    fake.state["timer"] = {"t1": {"before": 0, "since": past, "ends": clock.time() * 1000 + 60000}, "t2": {"before": 0, "since": past, "ends": past}}
    autos._check(ring, None, False, 1)
    fake.state["timer"]["t1"]["ends"] = past + 1
    autos._check(ring, None, False, 2)
    autos._check(ring, None, False, 3)
    await asyncio.sleep(0)
    assert fake.ran == ["ring"], fake.ran

    fake.ran, soon = [], clock.time() * 1000 + 60000
    party = {"id": "party", "enabled": True, "trigger": {"kind": "timer", "timer": "d1"}, "actions": [{"do": "party"}]}
    fake.deck = {"automations": [], "pages": [{"widgets": [{"id": "d1", "type": "timer", "mode": "date", "until": soon},
                                                           {"id": "d0", "type": "timer", "mode": "date", "until": past}]}]}
    autos._check(party, None, False, 0)
    autos._check(party, None, False, 1)
    await asyncio.sleep(0)
    assert fake.ran == [], "a date still ahead must not fire"
    fake.deck["pages"][0]["widgets"][0]["until"] = past + 2
    autos._check(party, None, False, 2)
    autos._check(party, None, False, 3)
    await asyncio.sleep(0)
    assert fake.ran == ["party"], fake.ran


asyncio.run(timer_trigger())



async def pressed_trigger():
    from dashhub.automation import automations, hotkeys
    made = []

    class Listener:
        def __init__(self, emit, fail, mouse):
            self.emit, self.fail, self.stopped = emit, fail, False
            made.append(self)

        def stop(self):
            self.stopped = True

    hotkeys.Watch, automations.START_DELAY = Listener, 0
    fake = FakeHost()
    macro = {"id": "macro", "enabled": True, "trigger": {"kind": "keys", "keys": "ctrl+f1"}, "actions": [{"do": "macro"}],
             "only": {"conds": [{"path": "system.cpu", "op": "<", "value": "50"}]}}
    fake.deck = {"automations": [macro]}
    autos = Automations(fake)
    autos.task = asyncio.create_task(autos._loop())
    await asyncio.sleep(0.05)
    made[0].emit(frozenset({"ctrl"}), "f1")
    made[0].emit(frozenset(), "f1")
    await asyncio.sleep(0.05)
    assert fake.ran == ["macro"], fake.ran
    fake.state["system"]["cpu"] = 95
    made[0].emit(frozenset({"ctrl"}), "f1")
    await asyncio.sleep(0.05)
    assert fake.ran == ["macro"], "only-if applies to a pressed shortcut too"
    made[0].fail()
    await asyncio.sleep(0.05)
    assert autos.activity()["runs"][0]["errors"] == ["input_unavailable"]
    fake.deck = {"automations": [{**macro, "enabled": False}]}
    autos.wake.set()
    await asyncio.sleep(0.05)
    assert made[0].stopped and len(made) == 1, "pausing the last one stops the listener"
    fake.pressed = [{"id": "clips.save", "name": "Clips", "trigger": {"kind": "keys", "keys": "ctrl+f8"}, "actions": [{"do": "clips.save"}]}]
    autos.wake.set()
    await asyncio.sleep(0.05)
    made[1].emit(frozenset({"ctrl"}), "f8")
    await asyncio.sleep(0.05)
    assert fake.ran == ["macro", "clips.save"], "the shortcut of an extension goes through the same listener"
    autos.vision_task = None
    await autos.stop()


asyncio.run(pressed_trigger())


async def loops():
    class Host(FakeHost):
        refill = staticmethod(lambda: None)

        async def run(self, actions, quiet=False):
            self.quiet = quiet
            self.ran += [a["do"] for a in actions]
            return {"client": [], "errors": []}

    fake = Host()
    autos = Automations(fake)

    def auto(**extra):
        made = {"id": "loop", "name": "Loop", "enabled": True, "trigger": {"kind": "keys", "keys": "f6"}, "actions": [{"do": "round"}], **extra}
        fake.deck = {"automations": [made]}
        return made

    async def settled():
        for _ in range(100):
            if not autos.running:
                return
            await asyncio.sleep(0.05)
        raise AssertionError("the loop never ends")

    again = auto(repeat={"mode": "again"})
    assert autos.launch(again)
    await asyncio.sleep(0.4)
    assert 2 <= len(fake.ran) <= 9 and fake.quiet, (fake.ran, "a loop rests between two rounds and wakes no extension")
    assert not autos.launch(again), "doing the trigger again ends the loop"
    await settled()
    seen = len(fake.ran)
    await asyncio.sleep(0.2)
    assert len(fake.ran) == seen and autos.activity()["runs"][0]["times"] >= 2

    held = auto(repeat={"mode": "held"})
    autos.launch(held, pressed=True)
    autos._released(held)
    await settled()
    assert len(fake.ran) == seen + 1, "a quick press still runs everything once"
    autos.launch(held)
    await settled()
    assert len(fake.ran) == seen + 2, "with no key to let go of, it runs once"

    fake.ran.clear()
    autos.launch(auto(repeat={"mode": "until", "conds": [{"path": "loop.times", "op": ">=", "value": "3"}]}))
    await settled()
    assert len(fake.ran) == 3, fake.ran

    autos.launch(auto(repeat={"mode": "until", "conds": [{"path": "loop.seconds", "op": ">=", "value": "1"}]}))
    await settled()
    assert autos.activity()["runs"][0]["ms"] >= 900

    edited = auto(repeat={"mode": "again"})
    autos.launch(edited)
    await asyncio.sleep(0.05)
    auto(repeat={"mode": "again"}, enabled=False)
    await settled()

    fake.ran.clear()
    told = auto(tell={"screens": True, "pc": "toast"}, only={"conds": [{"path": "run.last_seconds", "op": ">=", "value": "0"}, {"path": "run.count", "op": ">", "value": "3"}]})
    autos.launch(told)
    await asyncio.sleep(0.1)
    assert sorted(fake.ran) == ["flow.notify", "flow.pc_notify", "round"], fake.ran

    both = auto(also=[{"kind": "time", "at": "18:00"}, {"kind": "start"}])
    fake.ran.clear()
    import datetime
    autos._check(both, datetime.datetime(2026, 1, 5, 18, 0), True, 1)
    await asyncio.sleep(0.05)
    assert fake.ran == ["round"], "any of its triggers starts it"


asyncio.run(loops())


async def until_loops():
    from dashhub.automation import automations as engine

    real = RealHost({"disabled": [], "opted": []})
    real.discover()
    await real._start(real.plugins["flow"])
    autos = real.automations = engine.Automations(real)
    engine.SOON = 0.2

    def loop(limit, name="turns"):
        real.set_var(name, 0)
        return [{"do": "flow.repeat", "until": {"conds": [{"path": "loop.times", "op": ">=", "value": str(limit)}]},
                 "actions": [{"do": "flow.set", "name": name, "op": "add", "value": "1"}]}]

    async def ended(what):
        for _ in range(100):
            if not autos.running and not autos.loops:
                return
            await asyncio.sleep(0.05)
        raise AssertionError(what)

    out = await real.run(loop(3))
    assert not out["errors"] and real.state["vars"]["turns"] == 3, out
    blank = await real.run([{"do": "flow.repeat", "until": {"conds": [{"path": "", "op": "true"}]}, "actions": []}])
    assert blank["errors"], "a loop with no end is refused"

    button = asyncio.create_task(real.run(loop(10**6)))
    await asyncio.sleep(0.15)
    await real.run(loop(10**6))
    await ended("a second press ends the loop of a button")
    await button
    button = asyncio.create_task(real.run(loop(10**6)))
    await asyncio.sleep(0.15)
    autos.halt()
    await ended("stopping everything reaches the loop of a button")
    await button

    auto = {"id": "endless", "name": "Endless", "enabled": True, "trigger": {"kind": "keys", "keys": "f6"}, "actions": loop(10**6)}
    real.deck["automations"] = [auto]
    assert (await autos.manual(auto)).get("started") and (await autos.manual(auto))["skipped"] == "busy"
    real.deck["automations"] = [{**auto, "enabled": False}]
    await ended("turning the automation off ends the loop inside it")
    real.deck["automations"] = [auto]
    await autos.manual(auto)
    autos.halt("endless")
    await ended("Stop reaches the loop inside an automation")

    long = {**auto, "id": "long", "repeat": {"mode": "until", "conds": [{"path": "loop.times", "op": ">=", "value": "3"}]},
            "actions": [{"do": "flow.set", "name": "long", "op": "add", "value": "1"}] * 200}
    real.deck["automations"] = [long]
    out = await real.run([{"do": "flow.automation", "automation": "long"}])
    assert not out["errors"], out
    await ended("a loop started by another action")
    assert real.state["vars"]["long"] == 600, "each round has its own budget of actions"


asyncio.run(until_loops())

mark = live.running.set({"run": lambda: {"seconds": 21, "minute": 600}})
assert live.test({}, "run.seconds", ">=", "20") and live.test({"clock": {"minute": 620}}, "clock.minute", ">=", "{run.minute + 20}")
assert live.render("{run.seconds / 2} {run.seconds*2} {run.nope + 1}|{run.seconds / 0}", {}) == "10.5 42 |"
live.running.reset(mark)
assert live.resolve({}, "run.seconds") is None and live.test({"system": {"focus": "OBS64.exe"}}, "system.focus", "==", "obs64")
assert not live.test({"system": {"focus": "obsidian.exe"}}, "system.focus", "==", "obs")

assert clean({"before": "-3", "since": None, "ends": 5, "set": [10, "x", 2, 9], "was": 4}) == {"before": 0.0, "since": None, "set": [10.0]}
assert clean("junk") == {"before": 0.0, "since": None}

print("automation engine: ok")

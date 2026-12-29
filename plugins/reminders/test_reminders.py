import asyncio
import datetime as dt
import importlib.util
import os
import sys
import tempfile
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
spec = importlib.util.spec_from_file_location("reminders_plugin", HERE / "plugin.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

PARIS = ZoneInfo("Europe/Paris")
D = dt.datetime


def paris(*args):
    return D(*args, tzinfo=PARIS).timestamp()


class Host:
    def __init__(self):
        self.data, self.state, self.plugins, self.banners, self.kicks = Path(os.environ["DASHHUB_DATA"]), {}, {}, [], 0

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        self.kicks += 1

    def notify(self, app, title, body="", sticky=False, **kw):
        self.banners.append({"title": title, "body": body, "sticky": sticky, **kw})


class Clock:
    def __init__(self, at):
        self.at = at

    def __call__(self):
        return self.at


async def fails(call, words):
    try:
        await call
    except ValueError as e:
        assert words in str(e), str(e)
        return
    raise AssertionError("did not fail")


def rules():
    f = mod.following
    fri = D(2026, 12, 11, 9, 0)
    assert f(fri, "daily", fri, fri) == D(2026, 12, 12, 9, 0)
    assert f(fri, "daily", fri, D(2026, 12, 20, 12, 0)) == D(2026, 12, 21, 9, 0)
    assert f(fri, "weekdays", fri, fri) == D(2026, 12, 14, 9, 0)
    assert f(fri, "weekly", fri, D(2026, 12, 25, 9, 0)) == D(2027, 1, 1, 9, 0)
    jan31 = D(2027, 1, 31, 18, 0)
    feb = f(jan31, "monthly", jan31, jan31)
    assert feb == D(2027, 2, 28, 18, 0) and f(feb, "monthly", jan31, feb) == D(2027, 3, 31, 18, 0)
    assert f(fri, "none", fri, fri) is None
    now = D(2026, 12, 11, 8, 0)
    assert mod.parse_at("18:30", now) == D(2026, 12, 11, 18, 30) and mod.parse_at("7h", now) == D(2026, 12, 12, 7, 0)
    assert mod.parse_at("2026-12-24 18:30", now) == D(2026, 12, 24, 18, 30)
    try:
        mod.parse_at("soon", now)
        raise AssertionError("accepted")
    except ValueError:
        pass
    lines = mod.daily_lines(["08:30  Take my pills", "", "pills at 9", "25:00 Never"])
    assert lines[0][1:] == (dt.time(8, 30), "Take my pills") and lines[0][0].startswith("d")
    assert [x[0] for x in lines[1:]] == [None, None]


async def plugin():
    host = Host()
    clock = Clock(paris(2026, 12, 11, 8, 0))  # a Friday

    def make():
        p = mod.Reminders(host, HERE)
        p.clock, p.zone = clock, PARIS
        p.config = {"banner": True, "snooze": 10, "daily": ["08:30 Take my pills", "pills at nine"]}
        host.plugins["reminders"] = p
        return p

    p = make()
    await p.start()
    assert "pills at nine" in p.status()
    await fails(p.add("Tea"), "minutes or a time")
    await fails(p.add("Tea", at="soon"), "isn't a time")
    await p.add("Tea", minutes=10)
    await p.add("Stand-up", at="09:00", repeat="weekdays")
    await p.add("", at="2026-12-24 18:30")
    s = host.state["reminders"]
    assert [i["text"] for i in s["items"]] == ["Tea", "Take my pills", "Stand-up", "Reminder"]
    assert s["count"] == 4 and s["due_count"] == 0 and s["next"]["text"] == "Tea" and s["minutes_to_next"] == 10
    assert s["items"][1]["from_list"] and s["items"][2]["repeat"] == "weekdays" and s["tomorrow"] == "2026-12-12"
    assert s["items"][0]["when"] == int(paris(2026, 12, 11, 8, 10)) and s["items"][0]["offset"] == 3600
    await fails(p.snooze_next(), "No reminder is due")

    clock.at = paris(2026, 12, 11, 8, 9, 45)
    await p.poll()
    assert p.timer is not None and host.banners == []
    clock.at = paris(2026, 12, 11, 8, 10)
    await p.poll()
    await p.poll()
    tea = host.state["reminders"]["items"][0]
    assert len(host.banners) == 1 and host.state["reminders"]["due_count"] == 1 and host.state["reminders"]["due"] == {tea["id"]: True}
    b = host.banners[0]
    assert b["title"] == "Tea" and b["sticky"] and b["kind"] == "attention" and b["until"] == f"reminders.due.{tea['id']}"
    assert b["actions"] == [{"do": "reminders.done", "id": tea["id"], "at": paris(2026, 12, 11, 8, 10)}]

    await p.snooze(tea["id"], 5)
    assert host.state["reminders"]["due_count"] == 0 and host.state["reminders"]["items"][0]["snoozed"]
    clock.at = paris(2026, 12, 11, 8, 14)
    await p.poll()
    assert len(host.banners) == 1
    clock.at = paris(2026, 12, 11, 8, 15)
    await p.poll()
    assert len(host.banners) == 2 and host.state["reminders"]["due_count"] == 1
    await p.done(**{k: v for k, v in host.banners[0]["actions"][0].items() if k != "do"})
    s = host.state["reminders"]
    assert s["due_count"] == 0 and s["items"][-1]["text"] == "Tea" and s["items"][-1]["done"] and s["count"] == 3
    await p.done(tea["id"])
    assert host.state["reminders"]["items"][-1]["done"]

    clock.at = paris(2026, 12, 11, 8, 31)
    await p.poll()
    pills = next(i for i in host.state["reminders"]["items"] if i["text"] == "Take my pills")
    assert host.banners[-1]["title"] == "Take my pills" and pills["overdue"]
    old = host.banners[-1]["actions"][0]
    await p.done_next()
    pills = next(i for i in host.state["reminders"]["items"] if i["text"] == "Take my pills")
    assert pills["when"] == int(paris(2026, 12, 12, 8, 30)) and not pills["overdue"] and not pills["done"]
    await p.done(old["id"], at=old["at"])
    assert next(i for i in host.state["reminders"]["items"] if i["text"] == "Take my pills")["when"] == int(paris(2026, 12, 12, 8, 30))
    await fails(p.delete(pills["id"]), "Every day setting")

    clock.at = paris(2026, 12, 11, 9, 0)
    await p.poll()
    await p.snooze_next()
    standup = next(i for i in host.state["reminders"]["items"] if i["text"] == "Stand-up")
    assert standup["snoozed"] and standup["when"] == int(paris(2026, 12, 11, 9, 10))
    await p.done(standup["id"])
    standup = next(i for i in host.state["reminders"]["items"] if i["text"] == "Stand-up")
    assert standup["when"] == int(paris(2026, 12, 14, 9, 0)) and not standup["snoozed"]

    rang = len(host.banners)
    again = make()
    again.config["daily"] = []
    await again.start()
    s = host.state["reminders"]
    assert len(host.banners) == rang and [i["text"] for i in s["items"]] == ["Stand-up", "Reminder", "Tea"]
    assert again.status() is None

    again.config["banner"] = False
    clock.at = paris(2026, 12, 14, 9, 1)
    await again.poll()
    assert len(host.banners) == rang and host.state["reminders"]["due_count"] == 1

    await again.clear_done()
    assert [i["text"] for i in host.state["reminders"]["items"]] == ["Stand-up", "Reminder"]
    await again.add("Old", minutes=1)
    old_id = next(i["id"] for i in host.state["reminders"]["items"] if i["text"] == "Old")
    await again.done(old_id)
    clock.at = paris(2026, 12, 22, 9, 0)
    await again.poll()
    assert "Old" not in [i["text"] for i in host.state["reminders"]["items"]]
    await again.delete(next(i["id"] for i in host.state["reminders"]["items"] if i["text"] == "Reminder"))
    await fails(again.done("nope"), "no longer exists")
    await again.stop()


rules()
def check_deck():
    plugin = mod.Reminders(__import__("types").SimpleNamespace(state={"reminders": {"items": [{"id": n, "text": "x", "done": False, "when": 0, "repeat": "none", "overdue": False} for n in range(70)]}}, settings={"port": 1}), HERE)
    deck = plugin.stream_deck({}, 2, 1)
    assert deck["more"] and len(deck["faces"]) == 60

check_deck()
async def apple():
    kit = mod.eventkit
    real, allowed, finished = (mod.MAC, kit.reminders, kit.complete), True, []
    noon = paris(2026, 12, 11, 12, 0)
    held = [{"id": "A", "text": "Late", "when": noon - 7200, "timed": True, "list": "Home", "repeats": False},
            {"id": "B", "text": "Soon", "when": noon + 20, "timed": True, "list": "Home", "repeats": True},
            {"id": "C", "text": "Some day", "when": None, "timed": False, "list": "Home", "repeats": False},
            {"id": "D", "text": "All day", "when": paris(2026, 12, 11), "timed": False, "list": "Work", "repeats": False}]

    def reminders(wanted):
        if not allowed:
            raise PermissionError
        assert wanted == {"home"}
        return [r for r in held if r["id"] not in finished]

    mod.MAC, kit.reminders, kit.complete = True, reminders, finished.append
    host = Host()
    host.data = Path(tempfile.mkdtemp())
    p = mod.Reminders(host, HERE)
    p.clock, p.zone, p.config = Clock(noon), PARIS, {"apple": [{"value": "home", "label": "Home"}]}
    try:
        await p.start()
        await p.poll()
        s = host.state["reminders"]
        assert [i["text"] for i in s["items"]] == ["All day", "Late", "Soon", "Some day"] and s["count"] == 4
        assert s["due"] == {"apple:A": True} and not host.banners, "what was late before stays quiet"
        p.clock.at = noon + 21
        await p.poll()
        await p.poll()
        assert [b["title"] for b in host.banners] == ["Soon"] and host.banners[0]["actions"][0]["id"] == "apple:B"
        await p.done("apple:A")
        assert finished == ["A"] and "apple:A" not in host.state["reminders"]["due"]
        await fails(p.done("apple:other"), "no longer exists")
        assert finished == ["A"]
        await p.done_next()
        assert finished == ["A", "B"]
        assert host.state["reminders"]["next"] is None and host.state["reminders"]["count"] == 2
        await fails(p.done_next(), "")
        assert finished == ["A", "B"], "a reminder without a time is never the due one"
        kit.reminders = lambda wanted: 1 / 0
        await p.add("Tea", minutes=1)
        p.clock.at += 61
        await p.poll()
        assert host.banners[-1]["title"] == "Tea" and "division" in p.status(), "a fault of EventKit doesn't silence the others"
        await p.done_next()
        kit.reminders, allowed = reminders, False
        await p.poll()
        assert "System Settings" in p.status() and host.state["reminders"]["count"] == 0
        p.config = {"apple": []}
        await p.configure()
        assert p.status() is None
    finally:
        p.timer and p.timer.cancel()
        mod.MAC, kit.reminders, kit.complete = real


asyncio.run(apple())
asyncio.run(plugin())
print("reminders: ok")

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
sys.path.insert(0, str(HERE.parents[1] / "server"))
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
    assert f(fri, "daily", fri, D(2026, 12, 20, 12, 0)) == D(2026, 12, 21, 9, 0)  # missed days are skipped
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
    assert p.timer is not None and host.banners == []  # woken right at 08:10 rather than at the next interval
    clock.at = paris(2026, 12, 11, 8, 10)
    await p.poll()
    await p.poll()
    tea = host.state["reminders"]["items"][0]
    assert len(host.banners) == 1 and host.state["reminders"]["due_count"] == 1 and host.state["reminders"]["due"] == {tea["id"]: True}
    b = host.banners[0]
    assert b["title"] == "Tea" and b["sticky"] and b["kind"] == "attention" and b["until"] == f"reminders.due.{tea['id']}"
    assert b["actions"] == [{"do": "reminders.done", "id": tea["id"], "at": paris(2026, 12, 11, 8, 10)}]

    # Snoozed: quiet until the snooze ends, then it rings again.
    await p.snooze(tea["id"], 5)
    assert host.state["reminders"]["due_count"] == 0 and host.state["reminders"]["items"][0]["snoozed"]
    clock.at = paris(2026, 12, 11, 8, 14)
    await p.poll()
    assert len(host.banners) == 1
    clock.at = paris(2026, 12, 11, 8, 15)
    await p.poll()
    assert len(host.banners) == 2 and host.state["reminders"]["due_count"] == 1
    await p.done(**{k: v for k, v in host.banners[0]["actions"][0].items() if k != "do"})  # a tap on the first banner
    s = host.state["reminders"]
    assert s["due_count"] == 0 and s["items"][-1]["text"] == "Tea" and s["items"][-1]["done"] and s["count"] == 3
    await p.done(tea["id"])  # a second tap changes nothing
    assert host.state["reminders"]["items"][-1]["done"]

    # The daily reminder from the settings: done moves it to tomorrow, and its old banner can't move it again.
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

    # Weekdays: Friday's stand-up comes back on Monday; snooze_next takes every due reminder.
    clock.at = paris(2026, 12, 11, 9, 0)
    await p.poll()
    await p.snooze_next()
    standup = next(i for i in host.state["reminders"]["items"] if i["text"] == "Stand-up")
    assert standup["snoozed"] and standup["when"] == int(paris(2026, 12, 11, 9, 10))
    await p.done(standup["id"])
    standup = next(i for i in host.state["reminders"]["items"] if i["text"] == "Stand-up")
    assert standup["when"] == int(paris(2026, 12, 14, 9, 0)) and not standup["snoozed"]

    # A restart keeps everything and doesn't ring again what already rang.
    rang = len(host.banners)
    again = make()
    again.config["daily"] = []
    await again.start()
    s = host.state["reminders"]
    assert len(host.banners) == rang and [i["text"] for i in s["items"]] == ["Stand-up", "Reminder", "Tea"]
    assert again.status() is None

    # Banners can be turned off; the state still says it's due.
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
    assert "Old" not in [i["text"] for i in host.state["reminders"]["items"]]  # done one-offs go after a week
    await again.delete(next(i["id"] for i in host.state["reminders"]["items"] if i["text"] == "Reminder"))
    await fails(again.done("nope"), "no longer exists")
    await again.stop()


rules()
asyncio.run(plugin())
print("reminders: ok")

"""Local reminders: a banner at the set time, again after a snooze, until it's marked done. Nothing leaves the PC."""

import asyncio
import calendar
import datetime as dt
import hashlib
import re
import secrets
import time

from dashhub.core import i18n
from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, button, field

REPEATS = ("none", "daily", "weekdays", "weekly", "monthly")
KEEP_DONE = 7 * 86400  # one-off reminders marked done stay listed this long
SHOWN_DONE = 10
MAX_ITEMS = 200
DAY = dt.timedelta(days=1)

REPEAT = field("repeat", "reminders.repeat", kind="select", default="none", choices=[
    ["none", "reminders.repeat_none"], ["daily", "reminders.repeat_daily"], ["weekdays", "reminders.repeat_weekdays"],
    ["weekly", "reminders.repeat_weekly"], ["monthly", "reminders.repeat_monthly"]])
ID = field("id", "reminders.reminder")
MINUTES = field("minutes", "reminders.snooze_minutes", kind="number", default=10)


def parse_at(text, now):
    """"18:30" (the next time it's 18:30), "2026-12-24 18:30" or "2026-12-24T18:30" -> naive local datetime."""
    text = str(text or "").strip()
    m = re.fullmatch(r"(\d{1,2})\s*[:hH.]\s*(\d{2})?", text)
    if m:
        moment = dt.datetime.combine(now.date(), dt.time(int(m[1]), int(m[2] or 0)))
        return moment if moment > now else moment + DAY
    m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})[ T](\d{1,2})\s*[:hH]\s*(\d{2})(?::\d{2})?", text)
    if m:
        return dt.datetime.combine(dt.date.fromisoformat(m[1]), dt.time(int(m[2]), int(m[3])))
    raise ValueError(text)


def weekday(moment):
    while moment.weekday() >= 5:
        moment += DAY
    return moment


def months_after(moment, months):
    year, month = divmod(moment.year * 12 + moment.month - 1 + months, 12)
    return moment.replace(year=year, month=month + 1, day=min(moment.day, calendar.monthrange(year, month + 1)[1]))


def following(due, repeat, anchor, after):
    base = max(due, after)
    if repeat in ("daily", "weekdays"):
        moment = dt.datetime.combine(base.date(), due.time())
        while moment <= base or (repeat == "weekdays" and moment.weekday() >= 5):
            moment += DAY
        return moment
    if repeat == "weekly":
        moment = due + dt.timedelta(weeks=max(0, (base - due).days // 7))
        while moment <= base:
            moment += dt.timedelta(weeks=1)
        return moment
    if repeat == "monthly":
        k = max(0, (base.year - anchor.year) * 12 + base.month - anchor.month - 1)
        while months_after(anchor, k) <= base:
            k += 1
        return months_after(anchor, k)
    return None


def daily_lines(lines):
    """Settings lines "08:30 Take my pills" -> (id, time, text); lines that can't be read come back with id None."""
    out = []
    for line in lines or []:
        line = " ".join(str(line).split())
        if not line:
            continue
        m = re.fullmatch(r"(\d{1,2})\s*[:hH.]\s*(\d{2})\s+(.+)", line)
        if not m or int(m[1]) > 23 or int(m[2]) > 59:
            out.append((None, None, line))
            continue
        moment = dt.time(int(m[1]), int(m[2]))
        out.append(("d" + hashlib.sha1(f"{moment:%H:%M} {m[3]}".encode()).hexdigest()[:10], moment, m[3]))
    return out


class Reminders(Plugin):
    id = "reminders"
    scope = "network"
    name = "reminders.name"
    category = "calendar"
    description = "reminders.description"
    icon = "bell"
    private_storage = True
    # Reminders must go off on time even while no screen is connected: the banner then waits in the
    # Notifications list, and automations see reminders.due_count change. The poll only compares a few
    # timestamps, and a timer wakes it right at the next reminder, so 30 s is only a safety net.
    interval = 30
    always = True

    settings = [
        field("banner", "reminders.show_a_banner", kind="bool", default=True, quick=True, help="reminders.banner_help"),
        field("snooze", "reminders.snooze_minutes", kind="number", default=10, min=1, max=1440, quick=True),
        field("daily", "reminders.every_day", kind="list", default=[], help="reminders.every_day_help"),
    ]

    widgets = [
        dict(type="reminders.list", label="reminders.reminders", icon="bell", w=4, h=4,
             may=["reminders.add", "reminders.done", "reminders.snooze", "reminders.delete"], fields=[
                 field("done", "reminders.show_done", kind="bool", default=False),
                 field("add", "reminders.show_the_add_button", kind="bool", default=True),
                 field("snooze", "reminders.snooze_minutes", kind="number", min=1, max=1440),
             ]),
    ]

    stream_deck_support = {"reminders.list": "keys"}

    presets = [
        button("reminders.in_10_min", "timer", "reminders.add", minutes=10, repeat="none"),
        button("reminders.in_30_min", "timer", "reminders.add", minutes=30, repeat="none"),
    ]

    clock = staticmethod(time.time)

    async def start(self):
        # None is the time zone of this machine.
        self.zone = getattr(self, "zone", None)
        self.items = await self.storage.get("items", [])
        self.problems = []
        self.timer = None
        await self._sync()
        await self._check()

    async def stop(self):
        if self.timer:
            self.timer.cancel()

    async def configure(self):
        await self._sync()
        await self._check()

    async def poll(self):
        await self._check()

    def status(self):
        if self.problems:
            return self.t("reminders.lines_not_understood", lines=", ".join(self.problems))
        return self.t("reminders.error", error=self.error) if self.error else None

    def _now(self):
        now = self.clock()
        return now, dt.datetime.fromtimestamp(now, self.zone).replace(tzinfo=None, microsecond=0)

    def _stamp(self, naive):
        return naive.replace(tzinfo=self.zone).timestamp()

    def _when(self, r):
        return r["snoozed"] or self._stamp(dt.datetime.fromisoformat(r["due"]))

    @action("add", "reminders.add_a_reminder", icon="plus", fields=[
        field("text", "reminders.text", help="reminders.text_help"),
        field("minutes", "reminders.in_minutes", kind="number", help="reminders.in_minutes_help"),
        field("at", "reminders.at", help="reminders.at_help"),
        REPEAT,
    ])
    async def add(self, text="", minutes=None, at="", repeat="none"):
        now, local = self._now()
        if minutes not in (None, ""):
            try:
                minutes = float(minutes)
            except (TypeError, ValueError):
                raise ValueError(self.t("reminders.give_a_time"))
            if not 0 < minutes <= 525600:
                raise ValueError(self.t("reminders.give_a_time"))
            due = dt.datetime.fromtimestamp(now + minutes * 60, self.zone).replace(tzinfo=None, microsecond=0)
        elif str(at or "").strip():
            try:
                due = parse_at(at, local)
            except ValueError:
                raise ValueError(self.t("reminders.time_not_understood", at=str(at).strip()))
        else:
            raise ValueError(self.t("reminders.give_a_time"))
        repeat = repeat if repeat in REPEATS else "none"
        if repeat == "weekdays":
            due = weekday(due)
        if len([r for r in self.items if not r["done"]]) >= MAX_ITEMS:
            raise ValueError(self.t("reminders.too_many"))
        self.items.append(self._new("r" + secrets.token_hex(4), str(text or "").strip()[:200], due, repeat))
        await self._save()

    @action("done_next", "reminders.mark_the_due_reminder_done", icon="check", short="reminders.mark_the_due_reminder_done")
    async def done_next(self):
        target = self._pick()
        if not target:
            raise ValueError(self.t("reminders.nothing_to_mark"))
        await self.done(target["id"])

    @action("snooze_next", "reminders.snooze_the_due_reminders", icon="timer", short="reminders.snooze", fields=[
        field("minutes", "reminders.snooze_minutes", kind="number", help="reminders.snooze_default_help"),
    ])
    async def snooze_next(self, minutes=None):
        now, _ = self._now()
        due = [r for r in self.items if not r["done"] and self._when(r) <= now]
        if not due:
            raise ValueError(self.t("reminders.nothing_due"))
        for r in due:
            r["snoozed"] = now + self._minutes(minutes) * 60
        await self._save()

    @action("clear_done", "reminders.clear_done_reminders", icon="trash", short="reminders.clear_done_reminders")
    async def clear_done(self):
        self.items = [r for r in self.items if not r["done"]]
        await self._save()

    @action("done", "reminders.mark_a_reminder_done", icon="check", fields=[ID, field("at", "reminders.at", kind="number")], hidden=True)
    async def done(self, id="", at=None):
        r = self._find(id)
        now, local = self._now()
        if r["done"] or (at not in (None, "") and float(at) < self._stamp(dt.datetime.fromisoformat(r["due"])) - 1):
            return  # already done, or a tap on the banner of an earlier occurrence of a repeating reminder
        if r["repeat"] != "none":
            due = following(dt.datetime.fromisoformat(r["due"]), r["repeat"], dt.datetime.fromisoformat(r["anchor"]), local)
            r.update(due=due.isoformat(), snoozed=None, fired=None)
        else:
            r.update(done=True, done_at=now, snoozed=None)
        await self._save()

    @action("snooze", "reminders.snooze_a_reminder", icon="timer", fields=[ID, MINUTES], hidden=True)
    async def snooze(self, id="", minutes=None):
        r = self._find(id)
        if not r["done"]:
            r["snoozed"] = self._now()[0] + self._minutes(minutes) * 60
            await self._save()

    @action("delete", "reminders.delete_a_reminder", icon="trash", fields=[ID], hidden=True)
    async def delete(self, id=""):
        r = self._find(id)
        if r.get("from_list"):
            raise ValueError(self.t("reminders.remove_it_from_settings"))
        self.items.remove(r)
        await self._save()

    def _minutes(self, minutes):
        try:
            value = float(minutes)
        except (TypeError, ValueError):
            value = 0
        if value <= 0:
            try:
                value = float(self.config.get("snooze") or 10)
            except (TypeError, ValueError):
                value = 10
        return min(max(value, 1), 1440)

    def _new(self, rid, text, due, repeat, from_list=False):
        return {"id": rid, "text": text, "due": due.isoformat(), "anchor": due.isoformat(), "repeat": repeat, "done": False,
                "done_at": None, "snoozed": None, "fired": None, "from_list": from_list}

    def _find(self, rid):
        for r in self.items:
            if r["id"] == rid:
                return r
        raise ValueError(self.t("reminders.not_found"))

    def _pick(self):
        waiting = sorted((r for r in self.items if not r["done"]), key=self._when)
        return waiting[0] if waiting else None

    async def _sync(self):
        _, local = self._now()
        lines = daily_lines(self.config.get("daily"))
        self.problems = [text for rid, _, text in lines if rid is None]
        wanted = {rid: (moment, text) for rid, moment, text in lines if rid}
        have = {r["id"] for r in self.items}
        changed = False
        for rid, (moment, text) in wanted.items():
            if rid not in have:
                due = dt.datetime.combine(local.date(), moment)
                self.items.append(self._new(rid, text, due if due > local else due + DAY, "daily", from_list=True))
                changed = True
        before = len(self.items)
        self.items = [r for r in self.items if not r.get("from_list") or r["id"] in wanted]
        if changed or len(self.items) != before:
            await self.storage.set("items", self.items)

    async def _save(self):
        await self.storage.set("items", self.items)
        await self._check(saved=True)

    async def _check(self, saved=False):
        now, _ = self._now()
        before = len(self.items)
        self.items = [r for r in self.items if not (r["done"] and (r["done_at"] or 0) < now - KEEP_DONE)]
        changed = len(self.items) != before
        for r in sorted(self.items, key=self._when):
            when = self._when(r)
            if r["done"] or when > now or r["fired"] == when:
                continue
            r["fired"] = when
            changed = True
            if self.config.get("banner", True):
                self.notify(r["text"] or self.t("reminders.reminder"), self.t("reminders.tap_when_done"), sticky=True,
                            kind="attention", actions=[{"do": "reminders.done", "id": r["id"], "at": when}], until=f"reminders.due.{r['id']}")
        if changed and not saved:
            await self.storage.set("items", self.items)
        self.publish(self._state(now))
        self._arm(now)

    def _state(self, now):
        local = dt.datetime.fromtimestamp(now, self.zone).astimezone(self.zone)
        waiting = sorted((r for r in self.items if not r["done"]), key=self._when)
        done = sorted((r for r in self.items if r["done"]), key=lambda r: -(r["done_at"] or 0))[:SHOWN_DONE]
        items = [self._item(r, now) for r in waiting + done]
        upcoming = [i for i in items if not i["done"] and not i["overdue"]]
        return {
            "items": items,
            "due_count": sum(i["overdue"] for i in items),
            "due": {i["id"]: True for i in items if i["overdue"]},
            "count": len(waiting),
            "next": items[0] if waiting else None,
            "minutes_to_next": -(-int(upcoming[0]["when"] - now) // 60) if upcoming else None,
            "snooze": self._minutes(None),
            "today": local.date().isoformat(),
            "tomorrow": (local.date() + DAY).isoformat(),
            "offset": int(local.utcoffset().total_seconds()),
        }

    def _item(self, r, now):
        when = self._when(r)
        return {
            "id": r["id"], "text": r["text"] or self.t("reminders.reminder"), "when": int(when),
            "offset": int(dt.datetime.fromtimestamp(when, self.zone).astimezone(self.zone).utcoffset().total_seconds()),
            "snoozed": bool(r["snoozed"]) and not r["done"], "repeat": r["repeat"], "done": r["done"],
            "overdue": not r["done"] and when <= now, "from_list": bool(r.get("from_list")),
        }

    def stream_deck(self, w, wide, high):
        s = self.host.state.get("reminders") or {}
        items = [i for i in s.get("items") or [] if w.get("done") or not i["done"]]
        if not items:
            return keyart.away("bell")

        def when(i):
            at = dt.datetime.fromtimestamp(i["when"], dt.timezone(dt.timedelta(seconds=i.get("offset") or 0)))
            return i18n.hour_minute(at.hour, at.minute) if at.date().isoformat() == s.get("today") else f"{at.day}/{at.month:02}"

        return {"faces": [{"t": "words", "text": i["text"], "top": when(i), "icon": "repeat" if i["repeat"] != "none" else None, "fill": keyart.ALERT if i["overdue"] else None,
                           "off": i["done"], "do": None if i["done"] else [{"do": "reminders.done", "id": i["id"]}]} for i in items[:60]], "more": True}

    def _arm(self, now):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        coming = [self._when(r) for r in self.items if not r["done"] and self._when(r) > now]
        if coming and min(coming) - now < self.interval:
            try:
                self.timer = asyncio.get_running_loop().call_later(min(coming) - now + 0.2, self.refresh)
            except RuntimeError:
                pass

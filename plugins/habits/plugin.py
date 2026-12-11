import datetime as dt

from aiohttp import web

from dashhub.api import Plugin, action, field

WEEKS = 21
SCHEMA = 1


def _key(name):
    return " ".join(str(name).split()).casefold()


def _run(days, today):
    """Days in a row up to today, or up to yesterday while today is still open."""
    day = today if today in days else today - dt.timedelta(days=1)
    n = 0
    while day in days:
        n += 1
        day -= dt.timedelta(days=1)
    return n


def _best(days):
    best = n = 0
    prev = None
    for day in sorted(days):
        n = n + 1 if prev and day - prev == dt.timedelta(days=1) else 1
        best = max(best, n)
        prev = day
    return best


class Habits(Plugin):
    id = "habits"
    name = "habits.name"
    description = "habits.description"
    icon = "fire"
    interval = 60
    private_storage = True

    settings = [
        field("habits", "habits.habits", kind="list", default=[], help="habits.habits_help"),
    ]

    widgets = [
        dict(type="habits.calendar", may=[], label="habits.streaks", icon="fire", w=11, h=6, fields=[]),
        dict(type="habits.today", may=["habits.tick"], label="habits.todays_habits", icon="check", w=5, h=6, fields=[]),
        dict(type="habits.habit", may=["habits.tick"], label="habits.habit", icon="check", w=4, h=4, fields=[
            field("habit", "habits.habit", kind="remote", url="/p/habits/list"),
            field("icon", "habits.icon", kind="icon", default="check"),
        ]),
    ]


    async def start(self):
        await self.storage.transaction(self._migrate)
        await self._publish()

    async def configure(self):
        await self._publish()

    async def poll(self):
        await self._publish()

    def routes(self):
        return [("GET", "list", self._list)]

    async def _list(self, req):
        return web.json_response([{"value": _key(n), "label": n} for n in self._names()])

    @action("tick", "habits.tick_off_a_habit", icon="check", fields=[
        field("habit", "habits.habit", kind="remote", url="/p/habits/list"),
    ])
    async def tick(self, habit=""):
        habit = _key(habit)
        if habit not in {_key(n) for n in self._names()}:
            raise ValueError(self.t("habits.unknown_habit"))
        today = dt.date.today().isoformat()
        await self.storage.transaction(lambda db: self._toggle(db, habit, today))
        await self._publish()

    @staticmethod
    def _migrate(db):
        if db.execute("PRAGMA user_version").fetchone()[0] < SCHEMA:
            db.execute("CREATE TABLE IF NOT EXISTS done (habit TEXT NOT NULL, day TEXT NOT NULL, PRIMARY KEY (habit, day))")
            db.execute(f"PRAGMA user_version = {SCHEMA}")

    @staticmethod
    def _toggle(db, habit, day):
        if db.execute("DELETE FROM done WHERE habit = ? AND day = ?", (habit, day)).rowcount == 0:
            db.execute("INSERT INTO done VALUES (?, ?)", (habit, day))

    def _names(self):
        seen, out = set(), []
        for name in self.config.get("habits") or []:
            name = " ".join(str(name).split())
            if name and _key(name) not in seen:
                seen.add(_key(name))
                out.append(name)
        return out

    async def _publish(self):
        today = dt.date.today()
        names = self._names()
        keys = [_key(n) for n in names]
        rows = await self.storage.sql("SELECT habit, day FROM done")
        days = {k: set() for k in keys}
        for r in rows:
            if r["habit"] in days:
                days[r["habit"]].add(dt.date.fromisoformat(r["day"]))

        start = today - dt.timedelta(days=today.weekday() + 7 * (WEEKS - 1))
        calendar = []
        for i in range((today - start).days + 1):
            day = start + dt.timedelta(days=i)
            done = sum(day in d for d in days.values())
            calendar.append(-(-4 * done // len(keys)) if keys else 0)

        self.publish({
            "list": [{"id": k, "label": n, "done": today in days[k], "streak": _run(days[k], today)} for k, n in zip(keys, names)],
            "calendar": calendar,
            "best": max((_best(d) for d in days.values()), default=0),
            "today": today.isoformat(),
        })

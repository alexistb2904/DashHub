import json
import math
import time

from aiohttp import web

from ..api import Plugin
from ..core.logic import resolve
from ..dashboard import tiles

EVERY = 10
# Period: how far back, seconds per point, and the readings it is made of.
PERIODS = {"1h": (3600, 30, EVERY), "6h": (6 * 3600, 180, 60), "24h": (86400, 720, 60), "7d": (7 * 86400, 5400, 1800), "30d": (30 * 86400, 21600, 1800)}
KEPT = {EVERY: 3900, 60: 25 * 3600, 1800: 31 * 86400}
MOST_PATHS = 30
MOST_KEPT = 40
MOST_CHANGES = 2000
GAP = 60
TABLES = """
CREATE TABLE IF NOT EXISTS paths (id INTEGER PRIMARY KEY, path TEXT UNIQUE, seen INTEGER);
CREATE TABLE IF NOT EXISTS readings (path INTEGER, step INTEGER, at INTEGER, total REAL, low REAL, high REAL, n INTEGER, PRIMARY KEY (path, step, at)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS changes (path INTEGER, at INTEGER, value TEXT, PRIMARY KEY (path, at)) WITHOUT ROWID
"""


def _paths(values):
    return list(dict.fromkeys(p for p in values if isinstance(p, str) and p.strip() and p.split(".")[0] not in ("history", "screen")))


def recorded(cfg):
    numbers, states = [], []
    for w in tiles.every(cfg):
        if w.get("type") == "timeline":
            states += w["paths"][:12] if isinstance(w.get("paths"), list) else []
        elif w.get("type") in ("graph", "stat") and isinstance(w.get("period"), str) and w["period"] in PERIODS:
            numbers += [w.get("path"), *(w["also"][:7] if isinstance(w.get("also"), list) else [])]
    numbers = _paths(numbers)[:MOST_PATHS]
    return numbers, _paths(states)[:MOST_PATHS - len(numbers)]


def _reading(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _state(value):
    return None if isinstance(value, (dict, list)) or value == "" else value[:80] if isinstance(value, str) else value


class History(Plugin):
    id = "history"
    name = "core.history"
    icon = "line-chart"
    description = "core.history_description"
    interval = EVERY
    always = private_storage = True

    async def start(self):
        for table in TABLES.split(";"):
            await self.storage.sql(table)
        self.pruned = self.summed = 0
        self.about = {}

    def wanted(self):
        return any(recorded(self.host.deck))

    def watching(self):
        numbers, states = recorded(self.host.deck)
        return [*numbers, *states]

    async def poll(self):
        numbers, states = recorded(self.host.deck)
        now, state = int(time.time()), self.host.state
        if abs(now - self.pruned) >= 3600:
            self.pruned = now
            await self.storage.transaction(lambda db: self._prune(db, now, {*numbers, *states}))
        if numbers or states:
            await self.storage.transaction(lambda db: self._keep(
                db, now, {p: _reading(resolve(state, p)) for p in numbers}, {p: _state(resolve(state, p)) for p in states}))
        about = {p.replace(".", "_"): p for p in numbers if p.split(".")[0].partition("_")[0] not in self.host.private_state_ids}
        if abs(now - self.summed) < 60 and about == self.about:
            return None
        self.summed, self.about = now, about
        return await self.storage.read(lambda db: {key: self._summary(db, now, p) for key, p in self.about.items()})

    @staticmethod
    def _keep(db, now, numbers, states):
        # The clock went back: what it dated in the future would stay the latest value until then.
        for table in ("readings", "changes"):
            db.execute(f"DELETE FROM {table} WHERE at > ?", (now,))
        db.executemany("INSERT OR IGNORE INTO paths (path, seen) VALUES (?, ?)", [(p, now) for p in {**numbers, **states}])
        ids = {path: (id, seen) for id, path, seen in db.execute("SELECT id, path, seen FROM paths")}
        for path, value in numbers.items():
            for step in KEPT if value is not None else ():
                db.execute("INSERT INTO readings VALUES (?, ?, ?, ?, ?, ?, 1) ON CONFLICT (path, step, at) DO UPDATE SET "
                           "total = total + excluded.total, low = min(low, excluded.low), high = max(high, excluded.high), n = n + 1",
                           (ids[path][0], step, now // step * step, value, value, value))
        for path, value in states.items():
            id, seen = ids[path]
            if now - seen > GAP:
                db.execute("INSERT OR REPLACE INTO changes VALUES (?, ?, 'null')", (id, seen + 1))
            last = db.execute("SELECT value FROM changes WHERE path = ? ORDER BY at DESC LIMIT 1", (id,)).fetchone()
            text = json.dumps(value, ensure_ascii=False)
            if last is None or last[0] != text:
                db.execute("INSERT OR REPLACE INTO changes VALUES (?, ?, ?)", (id, now, text))
        db.executemany("UPDATE paths SET seen = ? WHERE path = ?", [(now, p) for p in {**numbers, **states}])

    @staticmethod
    def _prune(db, now, shown):
        for step, age in KEPT.items():
            db.execute("DELETE FROM readings WHERE step = ? AND at < ?", (step, now - age))
        known = db.execute("SELECT id, path, seen FROM paths ORDER BY seen DESC").fetchall()
        for i, (id, path, seen) in enumerate(sorted(known, key=lambda row: row[1] not in shown)):
            # The last change before the oldest period says what the state was when that period began.
            db.execute("DELETE FROM changes WHERE path = ?1 AND at < coalesce((SELECT max(at) FROM changes WHERE path = ?1 AND at < ?2), 0)", (id, now - KEPT[1800]))
            db.execute("DELETE FROM changes WHERE path = ?1 AND at <= (SELECT at FROM changes WHERE path = ?1 ORDER BY at DESC LIMIT 1 OFFSET ?2)", (id, MOST_CHANGES))
            # A tile moved to the bin and put back finds its readings again for a week.
            if path not in shown and (i >= MOST_KEPT or now - seen > 7 * 86400):
                for table, column in (("readings", "path"), ("changes", "path"), ("paths", "id")):
                    db.execute(f"DELETE FROM {table} WHERE {column} = ?", (id,))

    @staticmethod
    def _summary(db, now, path):
        out = {}
        for name, since in (("hour", 3600), ("day", 86400)):
            low, high, total, n = db.execute(
                "SELECT min(low), max(high), sum(total), sum(n) FROM readings WHERE path = (SELECT id FROM paths WHERE path = ?) AND step = 60 AND at >= ?",
                (path, now - since)).fetchone()
            if n:
                out.update({f"min_{name}": round(low, 2), f"avg_{name}": round(total / n, 2), f"max_{name}": round(high, 2)})
        return out

    def _open_to(self, path, role, commands=True):
        if role == "admin":
            return True
        top = path.split(".")[0]
        now = {top: self.host.state.get(top)}
        if top == "screens":
            return False
        seen = self.host.visible(now, role, commands)
        # With no value right now, nothing says whether an extension would hide it.
        real, shown = resolve(now, path), resolve(seen, path)
        return seen is now or (real not in (None, "") and type(shown) is type(real) and shown == real)

    def _asked(self, req, kept):
        if req.query.get("period") not in PERIODS:
            raise web.HTTPNotFound()
        role, commands = req.get("see", req.get("role")) or "view", req.get("commands", True)
        return [p for p in dict.fromkeys(req.query.getall("path", [])) if p in kept and self._open_to(p, role, commands)], PERIODS[req.query["period"]]

    async def series(self, req):
        paths, (span, width, step) = self._asked(req, recorded(self.host.deck)[0])
        start = (int(time.time()) // width + 1) * width - span
        count = span // width

        def read(db):
            out = {}
            for path in paths:
                out[path] = [None] * count
                for at, value in db.execute("SELECT (at - ?1) / ?2, sum(total) / sum(n) FROM readings WHERE path = (SELECT id FROM paths WHERE path = ?3) "
                                            "AND step = ?4 AND at >= ?1 GROUP BY 1", (start, width, path, step)):
                    if at < count:
                        out[path][at] = round(value, 3)
            return out

        return web.json_response({"from": start, "to": start + span, "step": width, "series": await self.storage.read(read)}, headers={"Cache-Control": "no-store"})

    async def changes(self, req):
        paths, (span, _, _) = self._asked(req, recorded(self.host.deck)[1])
        now = int(time.time())
        start = now - span

        def read(db):
            out = {}
            for path in paths:
                rows = db.execute("SELECT at, value FROM changes WHERE path = (SELECT id FROM paths WHERE path = ?) ORDER BY at", (path,)).fetchall()
                before = [value for at, value in rows if at <= start]
                out[path] = [[start, json.loads(before[-1]) if before else None], *([at, json.loads(value)] for at, value in rows if at > start)]
            return out

        return web.json_response({"from": start, "to": now, "lanes": await self.storage.read(read)}, headers={"Cache-Control": "no-store"})

    def routes(self):
        return [("GET", "series", self.series), ("GET", "changes", self.changes)]

    def _shown(self, value, role, commands):
        return {k: v for k, v in (value or {}).items() if k in self.about and self._open_to(self.about[k], role, commands)}

    def redact(self, key, value):
        return self._shown(value, "view", True)

    def hide_commands(self, key, value):
        return self._shown(value, "control", False)

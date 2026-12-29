"""Private Activity history. Timestamps are epoch seconds; calendar bins are local."""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import math
import re
import sqlite3
import time
from collections import Counter, OrderedDict, defaultdict
from dataclasses import dataclass

from dashhub.core.storage import LIMIT

MINUTE = 60
DETAIL_DAYS = 90
DAY_DAYS = 400
MAX_SESSIONS = 2_000
MAX_SESSION = 32 * 86400
TEXT = re.compile(r"[\x00-\x1f\x7f\ud800-\udfff]+")
CONTEXT = ("kind", "app", "category", "project", "language", "editor", "branch", "game", "agent")
TOTALS = ("screen", "idle", "coding", "gaming", "ai_real")
AWAY = ("idle", "locked", "asleep")
SUMS = (*TOTALS, "locked", "asleep", "ai_cumulative", "ai_overlap", "focus_seconds")
CHARTS = {"app": "applications", "category": "categories", "project": "projects", "language": "languages",
          "editor": "editors", "branch": "branches", "game": "games"}
BREAK = 300
NIGHT = 2 * 3600
PAST_VIEWS = 12
QUIET_SAVES = 60


@dataclass(frozen=True)
class Session:
    id: str
    start: float
    end: float
    app: str = ""
    category: str = ""
    project: str = ""
    language: str = ""
    editor: str = ""
    branch: str = ""
    game: str = ""
    file: str = ""
    agent: str = ""
    kind: str = "active"
    edits: int = 0
    added: int = 0
    removed: int = 0
    tasks: int = 0
    logical_id: str = ""


def _label(value, basename=False):
    text = TEXT.sub("", str(value or "")).strip()
    if basename:
        text = re.split(r"[/\\]", text.rstrip("/\\"))[-1]
    return text[:96]


def _week(day):
    return day - dt.timedelta(days=day.weekday())


def _month(day, diff=0):
    year, m = divmod(day.year * 12 + day.month - 1 + diff, 12)
    return dt.date(year, m + 1, 1)


def _windows(period, day):
    if period in ("week", "weekly", "7d"):
        start = _week(day)
        return start, start + dt.timedelta(days=7), start - dt.timedelta(days=7)
    if period in ("month", "monthly", "30d"):
        return _month(day), _month(day, 1), _month(day, -1)
    if period in ("year", "yearly", "annual", "365d"):
        return dt.date(day.year, 1, 1), dt.date(day.year + 1, 1, 1), dt.date(day.year - 1, 1, 1)
    return day, day + dt.timedelta(days=1), day - dt.timedelta(days=1)


def _merge(intervals):
    merged = []
    for start, end in sorted(intervals):
        if start >= end:
            continue
        if merged and start <= merged[-1][1]:
            merged[-1] = merged[-1][0], max(end, merged[-1][1])
        else:
            merged.append((start, end))
    return merged


def _overlap(first, second):
    a = b = 0
    seconds = 0.0
    while a < len(first) and b < len(second):
        x, y = first[a], second[b]
        seconds += max(0, min(x[1], y[1]) - max(x[0], y[0]))
        if x[1] <= y[1]:
            a += 1
        else:
            b += 1
    return seconds


def _stretches(spans):
    """Joins (start, end, seconds) spans less than a break apart: switching apps or a short pause is still one session."""
    joined = []
    for start, end, seconds in sorted(spans):
        if joined and start - joined[-1][1] < BREAK:
            last = joined[-1]
            joined[-1] = (last[0], max(end, last[1]), last[2] + seconds)
        else:
            joined.append((start, end, seconds))
    return joined


class _Part:

    def __init__(self):
        self.totals, self.counts, self.hours, self.coding_hours = Counter(), Counter(), Counter(), Counter()
        self.charts = {name: Counter() for name in (*CHARTS.values(), "agents")}
        self.spans = {"all": [], "coding": [], "gaming": []}
        self.longest = Counter()
        self.away = []
        self.ai = defaultdict(list)
        self.ai_ids = set()
        self.archived_ai = self.covered = self.covered_agents = False


class ActivityStore:
    def __init__(self, storage, tz=None):
        self.storage = storage
        self.tz = tz
        self._purge_due = 0
        self._retention = DETAIL_DAYS
        self._writes = 0
        self._revision = 0
        self._cache = OrderedDict()
        self._past = OrderedDict()
        self._quiet = {}
        self._crossed = set()

    def _invalidate(self, past=False):
        self._revision += 1
        self._cache.clear()
        if past:
            self._past.clear()

    def _local(self, stamp):
        return dt.datetime.fromtimestamp(stamp, self.tz)

    def _midnight(self, day):
        return dt.datetime.combine(day, dt.time.min, self.tz).timestamp()

    def _days(self, start, end):
        day = self._local(start).date()
        if start == end:
            yield day, start, end
        while start < end:
            following = day + dt.timedelta(days=1)
            boundary = min(end, self._midnight(following))
            if boundary > start:
                yield day, start, boundary
                start = boundary
            day = following

    def _hours(self, start, end):
        while start < end:
            wall = self._local(start)
            boundary = min(end, start + 3600 - wall.minute * 60 - wall.second - wall.microsecond / 1e6)
            yield wall.hour, boundary - start
            start = boundary

    async def start(self):
        await self.storage.transaction(self._migrate)

    @staticmethod
    def _migrate(db):
        for sql in (
            """CREATE TABLE IF NOT EXISTS context (
                cid INTEGER PRIMARY KEY, kind TEXT, app TEXT, category TEXT, project TEXT, language TEXT,
                editor TEXT, branch TEXT, game TEXT, agent TEXT,
                UNIQUE(kind,app,category,project,language,editor,branch,game,agent))""",
            """CREATE TABLE IF NOT EXISTS activity_session (
                id TEXT PRIMARY KEY, start REAL NOT NULL, end REAL NOT NULL, cid INTEGER NOT NULL,
                file TEXT NOT NULL, logical_id TEXT NOT NULL, edits INTEGER NOT NULL,
                added INTEGER NOT NULL, removed INTEGER NOT NULL, tasks INTEGER NOT NULL)""",
            "CREATE INDEX IF NOT EXISTS activity_session_end ON activity_session(end)",
            """CREATE TABLE IF NOT EXISTS activity_archive (
                day TEXT NOT NULL, cid INTEGER NOT NULL, seconds REAL NOT NULL, n INTEGER NOT NULL, total REAL NOT NULL,
                longest REAL NOT NULL, edits INTEGER NOT NULL, added INTEGER NOT NULL, removed INTEGER NOT NULL,
                tasks INTEGER NOT NULL, hours TEXT NOT NULL, PRIMARY KEY(day,cid)) WITHOUT ROWID""",
            """CREATE TABLE IF NOT EXISTS activity_ai_coverage (
                day TEXT NOT NULL, agent TEXT NOT NULL, project TEXT NOT NULL,
                real REAL NOT NULL, overlap REAL NOT NULL, PRIMARY KEY(day,agent,project)) WITHOUT ROWID""",
            """CREATE TABLE IF NOT EXISTS activity_meta (
                key TEXT PRIMARY KEY, value REAL NOT NULL) WITHOUT ROWID""",
        ):
            db.execute(sql)

    @staticmethod
    def _normalize(s):
        try:
            start, end = float(s.start), float(s.end)
            kind = s.kind if s.kind in {"active", "idle", "agent", "agent_event", "manual"} else "active"
            if not (math.isfinite(start) and math.isfinite(end) and 0 <= start <= end <= 4_102_444_800):
                return None
            if end - start > MAX_SESSION or (end == start and kind != "agent_event"):
                return None
            ident = _label(s.id)
            if not ident:
                return None
            labels = (kind,) + tuple(_label(getattr(s, key), basename=key in {"app", "project", "game", "editor"})
                                    for key in CONTEXT[1:])
            counters = tuple(min(1_000_000_000, max(0, int(getattr(s, k) or 0)))
                             for k in ("edits", "added", "removed", "tasks"))
            return ident, start, end, labels, _label(s.file, basename=True), _label(s.logical_id), *counters
        except (ValueError, OverflowError, TypeError):
            return None

    @staticmethod
    def _context(db, labels):
        where = " AND ".join(k + " = ?" for k in CONTEXT)
        row = db.execute("SELECT cid FROM context WHERE " + where, labels).fetchone()
        if row:
            return row[0]
        return db.execute("INSERT INTO context VALUES (NULL,?,?,?,?,?,?,?,?,?)", labels).lastrowid

    def _append(self, db, sessions):
        cids = {}
        cutoff = db.execute("SELECT max(value) FROM activity_meta WHERE key IN ('pruned','compacted')").fetchone()[0]
        for ident, start, end, labels, file, logical, *counters in sessions:
            if cutoff is not None and end < cutoff:
                continue
            if labels not in cids:
                cids[labels] = self._context(db, labels)
            db.execute("""
                INSERT INTO activity_session VALUES (?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET end=excluded.end,
                edits=max(edits,excluded.edits), added=max(added,excluded.added),
                removed=max(removed,excluded.removed), tasks=max(tasks,excluded.tasks)
                WHERE excluded.start=start AND excluded.cid=cid AND excluded.end>=end
            """, (ident, start, end, cids[labels], file, logical, *counters))

    def _sessions(self, db, first, last):
        return db.execute("""
            SELECT s.*,c.kind,c.app,c.category,c.project,c.language,c.editor,c.branch,c.game,c.agent
            FROM activity_session s JOIN context c USING(cid)
            WHERE (s.end > ? OR (s.end = ? AND s.start = s.end)) AND s.start < ?
            ORDER BY s.start,s.id
        """, (first, first, last))

    @staticmethod
    def _archive_row(db, day, cid, seconds, count, total, longest, edits, added, removed, tasks, hours):
        old = db.execute("SELECT hours FROM activity_archive WHERE day=? AND cid=?", (day, cid)).fetchone()
        hours = Counter({str(k): v for k, v in hours.items()})
        if old:
            hours.update(json.loads(old[0]))
        db.execute("""
            INSERT INTO activity_archive VALUES (?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(day,cid) DO UPDATE SET seconds=seconds+excluded.seconds, n=n+excluded.n,
                total=total+excluded.total, longest=max(longest,excluded.longest), edits=edits+excluded.edits,
                added=added+excluded.added, removed=removed+excluded.removed, tasks=tasks+excluded.tasks,
                hours=excluded.hours
        """, (day, cid, seconds, count, total, longest, edits, added, removed, tasks, json.dumps(hours, separators=(",", ":"))))

    @staticmethod
    def _store_coverage(db, key, agent, project, real, overlap):
        db.execute("""INSERT INTO activity_ai_coverage VALUES (?,?,?,?,?)
                      ON CONFLICT(day,agent,project) DO UPDATE SET real=real+excluded.real, overlap=overlap+excluded.overlap""",
                   (key, agent, project, real, overlap))

    def _purge(self, db, now, retention_days, pressure=False):
        today = self._local(now).date()
        cutoff = self._midnight(today - dt.timedelta(days=retention_days))
        old = db.execute("SELECT value FROM activity_meta WHERE key='pruned'").fetchone()
        if pressure:
            threshold = db.execute("SELECT end FROM activity_session ORDER BY end LIMIT 1 OFFSET (SELECT count(*)/3 FROM activity_session)").fetchone()
            if threshold:
                cutoff = max(cutoff, min(self._midnight(today), self._midnight(self._local(threshold[0]).date() + dt.timedelta(days=1))))
        if old:
            cutoff = max(cutoff, old[0])
        max_closed = db.execute("SELECT min(start) FROM activity_session WHERE start < ? AND end >= ?",
                                (cutoff, cutoff)).fetchone()[0]
        if max_closed is not None:
            cutoff = self._midnight(self._local(max_closed).date())
        if old is None or cutoff > old[0]:
            self._past.clear()
            groups = {}
            agent_spans, coding_spans = defaultdict(list), defaultdict(list)
            for s in self._sessions(db, 0, cutoff):
                if s["end"] >= cutoff:
                    continue
                count_day = self._local(s["start"]).date()
                for day, left, right in self._days(s["start"], s["end"]):
                    key, span = day.isoformat(), right - left
                    acc = groups.setdefault((key, s["cid"]), [0.0, 0, 0.0, 0.0, 0, 0, 0, 0, Counter()])
                    acc[0] += span
                    if day == count_day:
                        acc[1] += 1
                        acc[2] += s["end"] - s["start"]
                        acc[3] = max(acc[3], span)
                        for i, counter in enumerate(("edits", "added", "removed", "tasks"), 4):
                            acc[i] += s[counter]
                    if s["kind"] in {"active", "manual"}:
                        for hour, seconds in self._hours(left, right):
                            acc[8][hour] += seconds
                        if s["category"] == "development":
                            for project in {"", s["project"]}:
                                coding_spans[(key, project)].append((left, right))
                    elif s["kind"] == "agent":
                        for agent in {"", s["agent"]}:
                            for project in {"", s["project"]}:
                                agent_spans[(key, agent, project)].append((left, right))
            for (day, cid), acc in groups.items():
                self._archive_row(db, day, cid, *acc)
            for (day, agent, project), spans in agent_spans.items():
                merged = _merge(spans)
                self._store_coverage(db, day, agent, project, sum(end - start for start, end in merged),
                                     _overlap(merged, _merge(coding_spans[(day, project)])))
            db.execute("DELETE FROM activity_session WHERE end < ?", (cutoff,))
            db.execute("""INSERT INTO activity_meta VALUES ('pruned',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value""", (cutoff,))
        month = min(_month(today - dt.timedelta(days=DAY_DAYS)).isoformat()[:7], self._local(cutoff).date().isoformat()[:7])
        if pressure:
            month = max(month, _month(today - dt.timedelta(days=365)).isoformat()[:7])
        before = month + "-00"
        eligible = ("length(day)=10 AND day < ?", (before,))
        for s in db.execute("SELECT * FROM activity_archive WHERE " + eligible[0], eligible[1]).fetchall():
            self._archive_row(db, s["day"][:7], s["cid"], *(s[k] for k in ("seconds", "n", "total", "longest", "edits", "added", "removed", "tasks")), json.loads(s["hours"]))
        db.execute("DELETE FROM activity_archive WHERE " + eligible[0], eligible[1])
        for s in db.execute("SELECT * FROM activity_ai_coverage WHERE " + eligible[0], eligible[1]).fetchall():
            self._store_coverage(db, s["day"][:7], s["agent"], s["project"], s["real"], s["overlap"])
        db.execute("DELETE FROM activity_ai_coverage WHERE " + eligible[0], eligible[1])
        self._delete_unused(db)

    @staticmethod
    def _delete_unused(db):
        db.execute("DELETE FROM context WHERE cid NOT IN (SELECT cid FROM activity_session UNION SELECT cid FROM activity_archive)")

    def _relieve(self, db, now):
        """Keep coarse usage if a day of high-cardinality detail exhausts the quota."""
        boundary = db.execute("""
            SELECT end FROM activity_session WHERE end < ?
            ORDER BY end LIMIT 1 OFFSET (SELECT count(*)/3 FROM activity_session WHERE end < ?)
        """, (now - 60, now - 60)).fetchone()
        self._past.clear()
        if boundary:
            cutoff = boundary[0]
            coarse = {}
            rows = db.execute("""SELECT start,end,kind,category,edits,added,removed,tasks FROM activity_session
                                 JOIN context USING(cid) WHERE end < ?""", (cutoff,)).fetchall()
            db.execute("DELETE FROM activity_session WHERE end < ?", (cutoff,))
            self._delete_unused(db)
            labels = {}
            for row in rows:
                kind, category = row["kind"], row["category"]
                key = (kind, category)
                if key not in labels:
                    labels[key] = self._context(db, (kind, "", category, "", "", "", "", "", ""))
                for day, left, right in self._days(row["start"], row["end"]):
                    span = right - left
                    acc = coarse.setdefault((day.isoformat(), labels[key]), [0, 0, 0, 0, 0, 0, 0, 0, Counter()])
                    acc[0] += span
                    if left == row["start"]:
                        acc[1] += 1
                        acc[2] += row["end"] - row["start"]
                        for i, counter in enumerate(("edits", "added", "removed", "tasks"), 4):
                            acc[i] += row[counter]
                    acc[3] = max(acc[3], span)
            for (day, cid), acc in coarse.items():
                self._archive_row(db, day, cid, *acc)
            db.execute("""INSERT INTO activity_meta VALUES ('compacted',?)
                          ON CONFLICT(key) DO UPDATE SET value=max(value,excluded.value)""", (cutoff,))
        else:
            oldest = db.execute("SELECT distinct day FROM activity_archive ORDER BY day LIMIT 1 OFFSET 2").fetchone()
            if oldest:
                for table in ("activity_archive", "activity_ai_coverage"):
                    db.execute(f"DELETE FROM {table} WHERE day <= ?", (oldest[0],))
                self._delete_unused(db)

    async def record(self, sessions, retention_days=DETAIL_DAYS, now=None):
        # Counted in saves, one every 30 seconds, because a clock also runs while the PC sleeps and no widget can ask.
        self._quiet = {view: self._quiet.get(view, 0) + 1 for view in list(self._past)}
        for view, saves in self._quiet.items():
            if saves >= QUIET_SAVES:
                self._past.pop(view, None)
        now = time.time() if now is None else now
        retention = min(365, max(1, int(retention_days or DETAIL_DAYS)))
        rows = [r for s in sessions if (r := self._normalize(s)) is not None]
        changed = retention != self._retention
        if not rows and now < self._purge_due and not changed:
            return
        self._writes += len(rows)
        pressure = self._writes >= 512 and self.storage.path.exists() and self.storage.path.stat().st_size >= LIMIT * 0.85
        maintenance = now >= self._purge_due or pressure or changed
        if maintenance:
            self._writes = 0
        for offset in range(0, max(1, len(rows)), MAX_SESSIONS):
            batch = rows[offset:offset + MAX_SESSIONS]

            def insert(db):
                self._append(db, batch)
                if maintenance and offset + MAX_SESSIONS >= len(rows):
                    self._purge(db, now, retention, pressure)

            try:
                await self.storage.transaction(insert)
            except sqlite3.DatabaseError as exc:
                if getattr(exc, "sqlite_errorcode", None) != sqlite3.SQLITE_FULL and "no transaction is active" not in str(exc):
                    raise

                await self.storage.transaction(lambda db: self._relieve(db, now))
                await self.storage.transaction(insert)
        if maintenance:
            self._purge_due = now + 3600
            self._retention = retention
        midnight = self._midnight(self._local(now).date())
        late = {r[0] for r in rows if r[1] < midnight and not (r[2] >= midnight and r[0] in self._crossed)}
        self._crossed = {r[0] for r in rows if r[1] < midnight <= r[2]}
        self._invalidate(past=bool(late))
        wal = self.storage.path.with_name(self.storage.path.name + "-wal")
        try:
            large_wal = wal.stat().st_size >= 1024 * 1024
        except FileNotFoundError:
            large_wal = False
        if maintenance or large_wal:
            maintain = getattr(self.storage, "maintain", None)
            if maintain:
                await maintain(erase=False)

    async def automation_totals(self, now, weekly=False, apps=()):
        today = self._local(now).date()
        start = self._midnight(today)
        week = _week(today) if weekly else today
        week_start = self._midnight(week)
        app_keys = {str(key).casefold(): key for key in apps}

        def read(db):
            totals = Counter()
            hits = Counter()
            ai = []
            for row in db.execute("""SELECT start,end,kind,app,category FROM activity_session JOIN context USING(cid)
                                     WHERE end > ? AND start < ? AND kind IN ('active','agent')""", (week_start, now)):
                right = min(now, row["end"])
                span = max(0, right - max(start, row["start"]))
                if row["kind"] == "agent":
                    if span:
                        ai.append((right - span, right))
                    continue
                totals["weekly"] += max(0, right - max(week_start, row["start"]))
                totals["screen"] += span
                if row["category"] in {"gaming", "development"}:
                    totals["gaming" if row["category"] == "gaming" else "coding"] += span
                if (key := app_keys.get(row["app"].casefold())) is not None:
                    hits[key] += span
            for row in db.execute("""SELECT day,seconds,app,category FROM activity_archive JOIN context USING(cid)
                                     WHERE day>=? AND day<=? AND kind='active'""", (week.isoformat(), today.isoformat())):
                totals["weekly"] += row["seconds"]
                if row["day"] != today.isoformat():
                    continue
                totals["screen"] += row["seconds"]
                if row["category"] in {"gaming", "development"}:
                    totals["gaming" if row["category"] == "gaming" else "coding"] += row["seconds"]
                if (key := app_keys.get(row["app"].casefold())) is not None:
                    hits[key] += row["seconds"]
            totals["ai_real"] = sum(right - left for left, right in _merge(ai))
            archived = db.execute("SELECT real FROM activity_ai_coverage WHERE day=? AND agent='' AND project=''",
                                  (today.isoformat(),)).fetchone()
            if archived:
                totals["ai_real"] += archived[0]
            return {**{k: totals[k] for k in ("screen", "coding", "gaming", "ai_real", "weekly")}, "apps": dict(hits)}
        query = getattr(self.storage, "read", self.storage.transaction)
        return await query(read)

    async def metrics(self, period="day", category="", app="", project="", language="", game="", limit=10, now=None,
                      editor="", branch="", agent=""):
        live = now is None
        now = time.time() if live else now
        today = self._local(now).date()
        start, end, previous = _windows(str(period).lower(), today)
        limit = min(100, max(1, int(limit or 10)))
        filters = {k: str(v).casefold() for k, v in {"category": category, "app": app, "project": project, "language": language,
                                                     "game": game, "editor": editor, "branch": branch, "agent": agent}.items() if v}
        self._quiet.pop((today, *filters.items()), None)
        key = (today, start, end, limit, tuple(filters.items()))
        if live and key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        rev = self._revision
        read = getattr(self.storage, "read", self.storage.transaction)
        result = await read(lambda db: self._metrics(db, start, end, previous, today, now, filters, limit))
        if live and self._revision == rev:
            self._cache[key] = result
            if len(self._cache) > 6:
                self._cache.popitem(last=False)
        return result

    def _parts(self, db, filters, first, last, now):
        parts = defaultdict(_Part)
        agent_filters = {k: v for k, v in filters.items() if k in ("project", "agent")}
        project, scope = agent_filters.get("project", ""), agent_filters.get("agent", "")
        began, limit = self._midnight(first), min(self._midnight(last), now + 1e-4)
        seen = []

        def match(row, wanted=filters):
            return all(str(row[k]).casefold() == v for k, v in wanted.items())

        def add(part, row, seconds, counters):
            kind, category = row["kind"], row["category"]
            if kind in ("agent", "agent_event"):
                if match(row, agent_filters):
                    for name, n in zip(("ai_edits", "ai_added", "ai_removed", "ai_tasks"), counters):
                        part.counts[name] += n
                    if category == "unmeasured":
                        part.counts["ai_unmeasured"] += counters[0]
            elif kind in ("idle", "manual"):
                if not filters:
                    part.totals["focus_seconds" if kind == "manual" else category if category in AWAY else "idle"] += seconds
            elif match(row):
                part.totals["screen"] += seconds
                if category in ("development", "gaming"):
                    part.totals["coding" if category == "development" else "gaming"] += seconds
                for column, name in CHARTS.items():
                    if row[column]:
                        part.charts[name][row[column]] += seconds
                return True
            return False

        archive = (_month(first).isoformat()[:7] if first.day == 1 else first.isoformat(), last.isoformat())
        for row in db.execute("""SELECT a.*,c.kind,c.app,c.category,c.project,c.language,c.editor,c.branch,c.game,c.agent
                                FROM activity_archive a JOIN context c USING(cid) WHERE day>=? AND day<?""", archive):
            part = parts[row["day"]]
            seen.append(self._midnight(dt.date.fromisoformat((row["day"] + "-01")[:10])))
            if add(part, row, row["seconds"], tuple(row[k] for k in ("edits", "added", "removed", "tasks"))):
                histogram = Counter({int(k): v for k, v in json.loads(row["hours"]).items()})
                part.hours.update(histogram)
                group = {"development": "coding", "gaming": "gaming"}.get(row["category"])
                if group == "coding":
                    part.coding_hours.update(histogram)
                for name in ("all", group) if group else ("all",):
                    part.counts[name + "_sessions"] += row["n"]
                    part.counts[name + "_seconds"] += row["total"]
                    part.longest[name] = max(part.longest[name], row["longest"])
            elif row["kind"] == "manual" and not filters:
                part.counts["focus_sessions"] += row["n"]
            elif row["kind"] == "agent" and match(row, agent_filters):
                part.counts["ai_sessions"] += row["n"]
                part.archived_ai = True

        for row in self._sessions(db, began, limit):
            start_at, end_at = row["start"], min(row["end"], now)
            if end_at < start_at:
                continue
            seen.append(start_at)
            for day, left, right in self._days(max(began, start_at), min(end_at, max(limit, start_at))):
                part, kind = parts[day.isoformat()], row["kind"]
                first_piece = left <= start_at <= right
                mine = add(part, row, right - left, tuple(row[k] * first_piece for k in ("edits", "added", "removed", "tasks")))
                if mine:
                    group = {"development": "coding", "gaming": "gaming"}.get(row["category"])
                    for name in ("all", group) if group else ("all",):
                        part.spans[name].append((left, right, right - left))
                    for hour, seconds in self._hours(left, right):
                        part.hours[hour] += seconds
                        if group == "coding":
                            part.coding_hours[hour] += seconds
                elif kind == "agent" and match(row, agent_filters):
                    part.ai[row["agent"]].append((left, right))
                    if right > left:
                        part.ai_ids.add(row["logical_id"] or row["id"])
                elif kind == "idle":
                    part.away.append((left, right))
                elif kind == "manual" and not filters:
                    part.counts["focus_sessions"] += first_piece

        for part in parts.values():
            working = _merge([span for spans in part.ai.values() for span in spans])
            part.totals["ai_real"] += sum(b - a for a, b in working)
            part.totals["ai_overlap"] += _overlap(working, _merge([span[:2] for span in part.spans["coding"]]))
            for agent, spans in part.ai.items():
                seconds = sum(b - a for a, b in _merge(spans))
                part.totals["ai_cumulative"] += seconds
                if agent:
                    part.charts["agents"][agent] += seconds
            part.ai.clear()
            part.away = _merge(part.away)
            part.spans = {name: _stretches(spans) for name, spans in part.spans.items()}

        overlaps = set(filters) <= {"agent", "project", "category"} and filters.get("category", "development") == "development"
        for row in db.execute("SELECT * FROM activity_ai_coverage WHERE day>=? AND day<?", archive):
            if row["project"].casefold() != project:
                continue
            part, agent = parts[row["day"]], row["agent"]
            if agent.casefold() == scope:
                part.totals["ai_real"] += row["real"]
                part.totals["ai_overlap"] += row["overlap"] if overlaps else 0
                part.covered = True
            if agent and (not scope or agent.casefold() == scope):
                part.totals["ai_cumulative"] += row["real"]
                part.charts["agents"][agent] += row["real"]
                part.covered_agents = True
        return dict(parts), min(seen, default=None), overlaps

    def _timeline(self, db, filters, first, now):
        rows = []
        for row in db.execute("""SELECT s.start,s.end,c.kind,c.app,c.category,c.project,c.language,c.game,c.editor,c.branch,c.agent
                                 FROM activity_session s JOIN context c USING(cid)
                                 WHERE s.end > ? AND s.start < ? ORDER BY s.end DESC LIMIT 5000""", (first, now + 1e-4)):
            idle = row["kind"] == "idle" and not filters
            if idle or row["kind"] in ("active", "manual") and all(str(row[k]).casefold() == v for k, v in filters.items()):
                rows.append({"start": max(row["start"], first), "end": min(row["end"], now),
                             **{k: row[k] for k in ("app", "category", "kind", "project", "language", "game")}})
                if len(rows) == 120:
                    break
        return rows

    @staticmethod
    def _bounds(part, midnight, now):
        present = part.spans["all"]
        if not present:
            return None
        first = 0
        if present[0][0] <= midnight + 1:
            # Still up from yesterday, so the day starts after the first long absence.
            first = next((i for i in range(1, len(present)) if present[i][0] - present[i - 1][1] >= NIGHT), None)
        since, last = present[first or 0][0], present[-1][1]
        here = now - last < 2 * BREAK and not any(end > last for _, end in part.away)
        breaks = [b - a for a, b in part.away if b - a >= BREAK and a >= since and b <= last + 1]
        return {"arrival": None if first is None else since, "departure": None if here else last,
                "breaks": len(breaks), "break_seconds": round(sum(breaks), 2)}

    def _metrics(self, db, start, end, previous, today, now, filters, limit):
        view = (today, *filters.items())
        past = self._past.get(view)
        if past is None:
            # A finished day no longer changes, so a year of history is read once and only today is read again.
            past = self._parts(db, filters, dt.date(today.year - 1, 1, 1), today, now)
            self._past[view] = past
            if len(self._past) > PAST_VIEWS:
                self._past.popitem(last=False)
        fresh, fresh_seen, overlaps = self._parts(db, filters, today, today + dt.timedelta(days=1), now)
        parts = {**past[0], **fresh}
        empty = _Part()
        start_key, end_key, previous_key = (d.isoformat() for d in (start, end, previous))

        def bracket(low, high):
            return [part for key, part in parts.items() if low <= (key + "-01")[:10] < high]

        chosen = bracket(start_key, end_key)
        output, baseline, longest = Counter(), Counter(), Counter()
        charts, hours, coding_hours, agent_ids = defaultdict(Counter), Counter(), Counter(), set()
        for part in chosen:
            for total in (part.totals, part.counts):
                for name, n in total.items():
                    output[name] += n
            for name, chart in part.charts.items():
                charts[name].update(chart)
            hours.update(part.hours)
            coding_hours.update(part.coding_hours)
            agent_ids |= part.ai_ids
            for name, seconds in part.longest.items():
                longest[name] = max(longest[name], seconds)
        for part in bracket(previous_key, start_key):
            baseline.update({k: part.totals[k] for k in TOTALS})
        for name in ("all", "coding", "gaming"):
            joined = _stretches([span for part in chosen for span in part.spans[name]])
            output[name + "_sessions"] += len(joined)
            output[name + "_seconds"] += sum(span[2] for span in joined)
            longest[name] = max([longest[name], *(span[2] for span in joined)])

        def rounded(n):
            return round(n, 2)

        def rows(items):
            return [{"label": k, "value": rounded(v)} for k, v in items if v > 0]

        def on(day):
            return parts.get(day.isoformat(), empty).totals

        def history(key, dates):
            return [{"label": d.isoformat(), "value": rounded(on(d)[key])} for d in dates]

        def streak(key):
            day = today if on(today)[key] else today - dt.timedelta(days=1)
            count = 0
            while on(day)[key]:
                count += 1
                day -= dt.timedelta(days=1)
            return count

        period_days = min(366, max(1, (min(today, end - dt.timedelta(days=1)) - start).days + 1))
        dates = [start + dt.timedelta(days=i) for i in range(period_days)]
        heat = [today - dt.timedelta(days=offset) for offset in range(364, -1, -1)]
        out = {k: rounded(output[k]) for k in (*SUMS, "ai_tasks", "ai_edits", "ai_added", "ai_removed", "ai_unmeasured", "focus_sessions")}
        out["away"] = rounded(sum(output[k] for k in AWAY))
        archived = [part for part in chosen if part.archived_ai]
        if any(not part.covered for part in archived):
            out.update(ai_real=None, ai_overlap=None)
        if archived and not overlaps:
            out["ai_overlap"] = None
        if any(not part.covered_agents for part in archived):
            out["ai_cumulative"] = None
        first_seen = min((s for s in (past[1], fresh_seen) if s is not None), default=None)
        elapsed = min(now, self._midnight(end)) - max(self._midnight(start), first_seen) if first_seen is not None else 0
        out["unknown"] = None if filters else rounded(max(0, elapsed - output["screen"] - out["away"]))
        return {
            **out, "sessions": output["all_sessions"], "gaming_sessions": output["gaming_sessions"],
            "ai_sessions": output["ai_sessions"] + len(agent_ids),
            "average": rounded(output["all_seconds"] / max(1, output["all_sessions"])), "longest": rounded(longest["all"]),
            "daily_average": rounded(output["screen"] / period_days),
            "development_sessions": output["coding_sessions"],
            "coding_average": rounded(output["coding"] / period_days),
            "gaming_average": rounded(output["gaming_seconds"] / max(1, output["gaming_sessions"])),
            "gaming_longest": rounded(longest["gaming"]),
            "ai_assistance": rounded(100 * output["ai_overlap"] / output["coding"]) if output["coding"] and out["ai_overlap"] is not None else None,
            "streak": streak("screen"), "coding_streak": streak("coding"),
            "previous": {k: rounded(baseline[k]) for k in TOTALS},
            "day_bounds": self._bounds(fresh[start_key], self._midnight(today), now) if start_key in fresh and end == today + dt.timedelta(days=1) and start == today and not filters else None,
            "active_vs_idle": rows((("active", output["screen"]), ("idle", output["idle"]))),
            "presence": rows((("active", output["screen"]), *((k, output[k]) for k in AWAY), ("untracked", out["unknown"] or 0))),
            "gaming_vs_work": rows((("gaming", output["gaming"]), ("other", output["screen"] - output["gaming"]))),
            "hours": [{"label": f"{h:02d}:00", "value": rounded(hours[h])} for h in range(24)],
            "coding_hours": [{"label": f"{h:02d}:00", "value": rounded(coding_hours[h])} for h in range(24)],
            "timeline": self._timeline(db, filters, self._midnight(start), now),
            **{name: rows(charts[name].most_common(limit)) for name in (*CHARTS.values(), "agents")},
            **{prefix + "history": history(key, dates) for prefix, key in
               (("", "screen"), ("coding_", "coding"), ("gaming_", "gaming"), ("ai_", "ai_real"))},
            **{prefix + "heatmap": history(key, heat) for prefix, key in
               (("", "screen"), ("coding_", "coding"), ("gaming_", "gaming"))},
        }

    async def labels(self, dimension, limit=300):
        if dimension not in ("app", "category", "project", "language", "game", "agent"):
            return []

        def read(db):
            return [row[0] for row in db.execute(
                f"SELECT {dimension} FROM context WHERE coalesce({dimension}, '') != '' "
                f"AND ({dimension == 'project':d} OR {dimension == 'agent':d} OR kind = 'active') "
                f"GROUP BY lower({dimension}) ORDER BY lower({dimension}) LIMIT ?", (limit,))]
        return await self.storage.transaction(read)

    async def export(self, format="json"):
        def collect(db):
            return {"schema": 1, "sessions": [dict(row) for row in self._sessions(db, 0, 4_102_444_801)],
                    "daily": [dict(row) for row in db.execute("SELECT * FROM activity_archive JOIN context USING(cid) ORDER BY day,cid")],
                    "ai_coverage": [dict(row) for row in db.execute("SELECT * FROM activity_ai_coverage ORDER BY day")]}
        payload = await self.storage.transaction(collect)
        if format != "csv":
            return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        keys = ("section", "day", "start", "end", "seconds", *CONTEXT, "file", "n", "edits", "added", "removed", "tasks", "real", "overlap")
        dest = io.StringIO(newline="")
        writer = csv.DictWriter(dest, fieldnames=keys, extrasaction="ignore")
        writer.writeheader()
        for section in ("sessions", "daily", "ai_coverage"):
            for row in payload[section]:
                # Do not let a user-controlled label turn into a spreadsheet formula.
                safe = {k: "'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) else v for k, v in row.items()}
                writer.writerow(dict(safe, section=section))
        return dest.getvalue()

    async def delete(self, before=None, app=None, project=None, category=None, agent=None):
        filters = {k: v for k, v in {"app": app, "project": project, "category": category, "agent": agent}.items() if v}
        if isinstance(before, str):
            before = self._midnight(dt.date.fromisoformat(before))
        if before is not None:
            before = float(before)

        def purge(db):
            if not filters and before is None:
                for table in ("activity_session", "activity_archive", "activity_ai_coverage", "activity_meta", "context"):
                    db.execute(f"DELETE FROM {table}")
                return
            wanted = {key: value.casefold() for key, value in filters.items()}
            context = "cid IN (SELECT value FROM json_each(?))"
            labels = (json.dumps([row["cid"] for row in db.execute("SELECT * FROM context")
                                  if all(str(row[key]).casefold() == value for key, value in wanted.items())]),)
            session_bound = " AND end < ?" if before is not None else ""
            archive_bound = " AND (CASE length(day) WHEN 7 THEN date(day||'-01','+1 month') ELSE date(day,'+1 day') END) <= ?" if before is not None else ""
            archive_params = labels + ((self._local(before).date().isoformat(),) if before is not None else ())
            # AI totals only come from agents and from coding, so erasing anything else leaves them right.
            keys = [r[0] for r in db.execute("SELECT distinct day FROM activity_archive JOIN context USING(cid) WHERE (kind='agent' OR category='development') AND "
                                             + context + archive_bound, archive_params)]
            db.execute("DELETE FROM activity_session WHERE " + context + session_bound,
                       labels + ((before,) if before is not None else ()))
            db.execute("DELETE FROM activity_archive WHERE " + context + archive_bound, archive_params)
            if set(filters) == {"agent"}:
                db.executemany("DELETE FROM activity_ai_coverage WHERE day = ? AND agent COLLATE NOCASE IN (?, '')", ((day, agent) for day in keys))
            else:
                db.executemany("DELETE FROM activity_ai_coverage WHERE day = ?", ((day,) for day in keys))
            self._delete_unused(db)
        await self.storage.transaction(purge)
        self._purge_due = 0
        self._invalidate(past=True)
        maintain = getattr(self.storage, "maintain", None)
        if maintain:
            await maintain(erase=True)

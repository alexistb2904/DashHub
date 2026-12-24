from dataclasses import replace
from uuid import uuid4

from .store import Session

DIMENSIONS = ("app", "category", "project", "language", "editor", "branch", "game", "file")
LOCKED_SAVE = 300


class Timeline:
    """Turns samples into rows. An active row is only saved up to the last proof that someone was there, so the minutes
    before an absence is noticed never have to be taken back out of the history."""

    def __init__(self, track_away=True):
        self.track_away = track_away
        self.row = None
        self.finished = []
        self.settled = []
        self.saved = {}
        self.seen = self.confirmed = None

    def _clip(self, limit):
        self.finished = [replace(r, end=min(r.end, limit)) if r.kind == "active" else r
                         for r in self.finished if r.kind != "active" or r.start < limit]
        if self.row and self.row.kind == "active":
            self.row = replace(self.row, end=min(self.row.end, limit)) if self.row.start < limit else None

    def _close(self):
        if self.row and self.row.end > self.row.start:
            self.finished.append(self.row)
        self.row = None

    def stop(self):
        self._close()
        self.settled += self.finished
        self.finished = []
        self.seen = self.confirmed = None

    def observe(self, at, context, *, confirmed=None, away=None):
        """context is None for time that must not be recorded. confirmed is the last moment someone was surely there.
        away is None, or why nobody is: "" without input, "locked" or "asleep"."""
        if self.seen is not None and at < self.seen:
            self.stop()
        absent = self.row is not None and self.row.kind == "idle"
        self.confirmed = max(at if self.confirmed is None else self.confirmed, at if confirmed is None else min(at, confirmed))
        if away is not None:
            if absent and self.row.category == away:
                self.row = replace(self.row, end=at)
            else:
                start = self.row.end if absent else self.confirmed
                if not absent:
                    self._clip(start)
                self._close()
                if self.track_away:
                    self.row = Session(uuid4().hex, start, at, kind="idle", category=away)
        else:
            fields = {k: (context or {}).get(k, "") for k in DIMENSIONS}
            if self.row:
                self.row = replace(self.row, end=at)
            if absent:
                self.confirmed = at
            if absent or context is None or self.row and any(getattr(self.row, k) != v for k, v in fields.items()):
                self._close()
            if context is not None and not self.row:
                self.row = Session(uuid4().hex, at, at, **fields)
        self.seen = at

    def pending(self):
        rows = [row for row in self.settled if row.end != self.saved.get(row.id)]
        # A locked PC has nothing new to say all night, so its row does not wake the disk at every save.
        waits = self.row and (self.row.kind, self.row.category) == ("idle", "locked") and self.row.end - self.saved.get(self.row.id, 0) < LOCKED_SAVE
        for row in (*self.finished, *([self.row] if self.row and not waits else [])):
            if row.kind == "active":
                row = replace(row, end=min(row.end, self.confirmed))
            if row.end > row.start and row.end != self.saved.get(row.id):
                rows.append(row)
        return rows

    def unsaved(self):
        return [(row, row.end - self.saved.get(row.id, row.start)) for row in self.pending() if row.kind == "active"]

    def ack(self):
        self.saved.update((row.id, row.end) for row in self.pending())
        self.finished = [r for r in self.finished if r.kind == "active" and r.end > self.confirmed]
        self.settled = []
        kept = {r.id for r in (*self.finished, *([self.row] if self.row else []))}
        self.saved = {k: v for k, v in self.saved.items() if k in kept}

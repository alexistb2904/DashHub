"""Private, bounded projection of the existing Agents state; no hooks or log reads."""

import math
import re
import uuid
from collections import OrderedDict, deque
from dataclasses import dataclass
from hashlib import sha256
from itertools import islice

from .store import Session

SILENCE_SECONDS = 120
# A long command or a long answer sends nothing. If the same turn then goes on, the quiet part was work too.
PATIENCE_SECONDS = 600
MAX_GAP_SECONDS = 45
MAX_SESSIONS = 256
MAX_MARKERS = 4096
MAX_READY = 4096
_AGENT = re.compile(r"[a-z0-9][a-z0-9_-]{0,31}\Z")
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")


def _stamp(value, default):
    if isinstance(value, (int, float)) and math.isfinite(value):
        return float(value)
    return default


def _identity(agent, sid):
    if not isinstance(agent, str) or not _AGENT.fullmatch(agent) or not isinstance(sid, str) or not 0 < len(sid) <= 2048:
        return None
    return sha256(f"{agent}\0{sid}".encode("utf-8", "replace")).hexdigest()[:32]


def _project(value):
    if not isinstance(value, str):
        return ""
    name = value.rstrip("/\\").replace("\\", "/").rsplit("/", 1)[-1]
    return _CONTROL.sub("", name).strip()[:100] if name not in ("Session", "Codex", ".", "..") else ""


def _signal(row, now):
    since = min(now, _stamp(row.get("since"), float("-inf")))
    signal = min(now, max(since, _stamp(row.get("seen"), since)))
    parent = signal if row.get("status") == "working" and math.isfinite(signal) else None
    children = row.get("subagents")
    if not isinstance(children, dict):
        return parent
    blocked = row.get("status") in ("approval", "waiting")
    for child in islice(children.values(), MAX_SESSIONS):
        if not isinstance(child, dict) or child.get("status") != "working":
            continue
        signal = min(now, _stamp(child.get("since"), float("-inf")))
        if (not blocked or signal > since) and (parent is None or signal > parent):
            parent = signal
    return parent


def _count(value):
    return min(1_000_000, max(0, value)) if type(value) is int else 0


@dataclass
class _Span:
    id: str
    logical_id: str
    agent: str
    project: str
    start: float
    signal: float
    end: float

    def record(self):
        return Session(id=self.id, logical_id=self.logical_id, agent=self.agent, project=self.project,
                       start=self.start, end=self.end, kind="agent")


class AgentActivity:
    def __init__(self, project_of=None):
        """project_of(agent, session id, label, **where) gives the project name to store, or None to leave the session out."""
        self.project_of = project_of or (lambda agent, sid, label, **where: label)
        self.available = False
        self._active = {}
        self._ready = deque(maxlen=MAX_READY)
        self._seen = OrderedDict()
        self._last = None
        self._start = None
        self._resume = float("-inf")

    def _finish(self, key):
        span = self._active.pop(key)
        if span.end > span.start:
            self._ready.append(span.record())

    def _advance(self, now):
        previous = self._last
        self._last = now
        if previous is not None and not 0 <= now - previous <= MAX_GAP_SECONDS:
            for key in list(self._active):
                self._finish(key)
            self._resume = now
            return
        for key, span in list(self._active.items()):
            span.end = max(span.end, min(now, span.signal + SILENCE_SECONDS))
            if now >= span.signal + PATIENCE_SECONDS:
                self._finish(key)

    def begin(self, now):
        self._start = now

    def observe(self, state, now):
        """Unchanged published state can be observed again without extending its evidence."""
        self._start = now if self._start is None else self._start
        self._advance(now)
        self.available = isinstance(state, dict)
        rows = state.get("sessions") if self.available else None
        found, last = {}, {}
        for row in rows[:MAX_SESSIONS] if isinstance(rows, (list, tuple)) else ():
            if not isinstance(row, dict):
                continue
            agent = row.get("agent")
            key = _identity(agent, row.get("id"))
            if not key:
                continue
            signal = _signal(row, now)
            if signal is None:
                if row.get("status") in ("done", "error", "approval", "waiting"):
                    last[key] = min(now, _stamp(row.get("since"), float("-inf")))
                continue
            if signal < self._resume or signal + (PATIENCE_SECONDS if key in self._active else SILENCE_SECONDS) <= now:
                continue
            project = self.project_of(agent, row["id"], _project(row.get("project")))
            if project is not None and (key not in found or found[key][2] < signal):
                found[key] = (agent, project, signal)
        for key, span in list(self._active.items()):
            candidate = found.get(key)
            if candidate is None or candidate[1] != span.project:
                if span.signal < last.get(key, 0) < span.signal + PATIENCE_SECONDS:
                    span.end = max(span.end, last[key])
                self._finish(key)
        for key, (agent, project, signal) in found.items():
            span = self._active.get(key)
            if span:
                span.signal = max(span.signal, signal)
                span.end = max(span.end, min(now, span.signal + SILENCE_SECONDS))
            else:
                self._active[key] = _Span(uuid.uuid4().hex, key, agent, project, now, signal, now)

    def mark(self, kind, agent, session_id, project, event_id, at, edits=0, added=0, removed=0, **where):
        if kind not in ("task", "edit", "unmeasured") or not isinstance(event_id, str) or not 0 < len(event_id) <= 2048:
            return
        key = _identity(agent, session_id)
        # An agent's log is read a few seconds late, so an edit made just before a pause in sampling still counts.
        if not key or self._start is None or _stamp(at, float("-inf")) < self._start:
            return
        project = self.project_of(agent, session_id, _project(project), **where)
        if project is None:
            return
        rid = sha256(f"activity:{key}:{kind}:{event_id}".encode("utf-8", "replace")).hexdigest()[:32]
        if rid in self._seen:
            return
        self._seen[rid] = None
        if len(self._seen) > MAX_MARKERS:
            self._seen.popitem(last=False)
        self._ready.append(Session(id=rid, logical_id=key, start=at, end=at, kind="agent_event", agent=agent,
                                   category="unmeasured" if kind == "unmeasured" else "",
                                   project=project, tasks=int(kind == "task"), edits=_count(edits),
                                   added=_count(added), removed=_count(removed)))

    def interrupt(self, now):
        """A suspend or session boundary: end at the last sampled time, never at wake."""
        for key in list(self._active):
            self._finish(key)
        self._resume = now
        self._last = now

    def drain(self, now):
        self._advance(now)
        ready = list(self._ready)
        self._ready.clear()
        ready.extend(span.record() for span in self._active.values() if span.end > span.start)
        return ready

    def close(self, now):
        self._advance(now)
        self.interrupt(now)
        self.available = False
        return self.drain(now)

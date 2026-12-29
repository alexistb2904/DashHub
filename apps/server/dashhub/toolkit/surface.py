"""Buttons and faders that live outside DashHub: a MIDI controller, an app that sends OSC. Each one learned here moves a slider of
DashHub, runs actions the owner chose, or only shows its value, and it follows what DashHub shows when it can light up or move by itself.
What comes in is never part of an action: it can only start what the owner wrote."""
import asyncio
import re
import secrets
import time
from collections import deque

from ..displays import devices
from ..stream_deck import keyart
from ..api import field
from ..core.paths import read_json, write_json

MAX_ROWS = 128
MAX_ACTIONS = 20
NEAR = 0.004
# A value that comes back this soon after DashHub sent it is the device repeating it.
ECHO = 0.6
# While a hand is on a fader, the fader is not moved under it.
HELD = 0.5
# How many times in a second one input may start its actions: a loop between two programs stops here.
RUNS = 8
# An extension that starts after this one, or is turned on later, brings its sliders then.
AGAIN = 3
LISTEN = 60
DOES = [["none", "core.surface_none"], ["slider", "core.surface_slider"], ["button", "core.surface_button"]]
ICONS = {"none": "eye", "slider": "sliders", "button": "target"}


def clean_actions(actions):
    return [a for a in actions[:MAX_ACTIONS] if isinstance(a, dict) and isinstance(a.get("do"), str)] if isinstance(actions, list) else []


class Surface:
    """`send(match, level)` returns a value to the outside, `describe(match)` says in words what was learned."""

    def __init__(self, plugin, send, describe):
        self.plugin, self.host, self.send, self.describe = plugin, plugin.host, send, describe
        self.path = plugin.data_dir / f"{plugin.id}.inputs.json"
        self.rows = [r for r in read_json(self.path, []) if isinstance(r, dict) and isinstance(r.get("match"), str) and r.get("id")]
        self.live, self.sent, self.moving, self.runs = {}, {}, {}, {}
        self.watched, self.keys, self.tasks = [], set(), set()
        self.catching = self.telling = self.checking = self.later = None

    def start(self):
        self._watch()
        self._tell()

    def stop(self):
        for off in self.watched:
            off()
        self.watched = []
        for timer in (self.telling, self.checking, self.later):
            if timer:
                timer.cancel()
        self.telling = self.checking = self.later = None
        for task in tuple(self.tasks):
            task.cancel()

    def _spawn(self, coroutine):
        task = asyncio.create_task(coroutine)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    def _save(self):
        write_json(self.path, self.rows)
        self._watch()
        self._tell()

    # From the outside

    def mark(self, match, level):
        """DashHub itself sent this: the same value coming back is not a hand."""
        self.sent.setdefault(match, deque(maxlen=64)).append((level, time.monotonic()))

    def feed(self, match, level=None, text=None):
        """A message came in. `level` goes from 0 to 1, None for a message that carries no number."""
        now = time.monotonic()
        if self.catching and not self.catching.done():
            # The release of the button that opened the window is not the one to learn.
            if level is None or level > 0:
                self.catching.set_result(match)
            return
        # A slider that moves by itself sends many values: each one can come back, not only the last.
        echo = level is not None and any(now - at < ECHO and abs(sent - level) <= NEAR for sent, at in self.sent.get(match, ()))
        for row in self.rows:
            if row["match"] != match:
                continue
            live = self.live.setdefault(row["id"], {"value": None, "on": False, "count": 0})
            was = live["value"]
            pressed = not echo and (level is None or level >= 0.5 and (was is None or was < 0.5 or abs(was - level) <= NEAR))
            live.update(value=level if level is not None else was, on=level is None or level >= 0.5)
            if text is not None:
                live["text"] = text
            if pressed:
                live["count"] += 1
            live["at"], live["hard"] = now, level
            if echo:
                continue
            if row.get("does") == "slider" and level is not None:
                self._drive(row, level)
            elif row.get("does") == "button" and pressed:
                self._press(row)
        self._later()

    def _drive(self, row, level):
        busy = row["id"] in self.moving
        self.moving[row["id"]] = level
        if not busy:
            self._spawn(self._move(row))

    async def _move(self, row):
        # One request at a time, the latest value wins: a fader sends more values than a lamp or an app can follow.
        try:
            done = None
            while (level := self.moving[row["id"]]) != done:
                await self.host.set_control(row.get("control") or {}, level)
                done = level
                await asyncio.sleep(0.02)
            self._failed(row, None)
        except Exception as e:
            self._failed(row, str(e) or type(e).__name__)
        finally:
            self.moving.pop(row["id"], None)

    def _press(self, row):
        now, recent = time.monotonic(), self.runs.setdefault(row["id"], deque(maxlen=RUNS))
        if len(recent) == RUNS and now - recent[0] < 1:
            return self._failed(row, self.plugin.t("core.surface_too_fast"))
        recent.append(now)
        self._spawn(self._run(row))

    async def _run(self, row):
        devices.unattended.set(True)
        try:
            out = await self.host.run([dict(a) for a in row.get("actions") or []])
            self._failed(row, next(iter(out["errors"]), None))
        except Exception as e:
            self._failed(row, str(e) or type(e).__name__)

    def _failed(self, row, error):
        self.live.setdefault(row["id"], {"value": None, "on": False, "count": 0})["error"] = error

    # What the screens and the automations read

    def _later(self):
        if self.telling is None:
            self.telling = asyncio.get_running_loop().call_later(0.03, self._tell)

    def _tell(self):
        if self.telling:
            self.telling.cancel()
        self.telling = None
        out = {}
        for row in self.rows:
            live = self.live.get(row["id"], {})
            value = live.get("value")
            out[row["id"]] = {"name": row["name"], "value": None if value is None else round(value, 3), "on": live.get("on", False), "count": live.get("count", 0),
                              "text": live.get("text")}
        self.plugin.publish(out, "inputs")
        self.host.wake_automations()

    # Back to the outside

    def _meta(self, row):
        if row.get("does") == "slider":
            return (self.host.controls.get((row.get("control") or {}).get("control")) or ({},))[0]
        first = next(iter(row.get("actions") or []), {})
        return (self.host.actions.get(first.get("do")) or ({},))[0] if row.get("does") == "button" else {}

    def _shown(self, row):
        """What DashHub shows for this input, from 0 to 1. None when nothing says it."""
        meta = self._meta(row)
        if row.get("does") == "slider":
            if not meta.get("value"):
                return None
            params = keyart._defaults(meta, row["control"])
            return keyart.level_of(self.host, row["control"])[0] if keyart._lookup(self.host.state, meta["value"], params) is not None or meta.get("pool") else None
        if meta.get("active"):
            return 1.0 if keyart._lookup(self.host.state, meta["active"], keyart._defaults(meta, row["actions"][0])) else 0.0
        return None

    def _watch(self):
        if self.later:
            self.later.cancel()
            self.later = None
        following = [self._meta(row) for row in self.rows if row.get("feedback") and row.get("does") in ("slider", "button")]
        keys = {str(path).partition(".")[0] for meta in following for path in (meta.get("value"), meta.get("active")) if path}
        if keys != self.keys:
            for off in self.watched:
                off()
            self.keys, self.watched = keys, [self.host.observe_state(key, lambda *_: self.check()) for key in keys]
            # An extension that reads its values only while something shows them has to know this does.
            self.host.usage.changed()
        if not all(following):
            self.later = asyncio.get_running_loop().call_later(AGAIN, self._watch)
        self.check()

    def check(self, after=0.03):
        if self.checking is None:
            self.checking = asyncio.get_running_loop().call_later(after, self._check)

    def resync(self):
        """The device came back and shows nothing: tell it everything again."""
        for live in self.live.values():
            live["hard"] = None
        self.check()

    def _check(self):
        self.checking, now, again = None, time.monotonic(), None
        for row in self.rows:
            if not row.get("feedback"):
                continue
            live = self.live.setdefault(row["id"], {"value": None, "on": False, "count": 0})
            level, hard = self._shown(row), live.get("hard")
            if level is None or hard is not None and abs(hard - level) <= NEAR:
                continue
            held = HELD - (now - live.get("at", -HELD)) if row["does"] == "slider" else 0
            if row["id"] in self.moving or held > 0:
                again = max(again or 0, held, 0.1)
                continue
            if self.send(row["match"], level) is not False:
                live["hard"] = level
                self.mark(row["match"], level)
        if again:
            self.check(again)

    # The list in the settings

    def items(self):
        out = []
        for row in self.rows:
            does = row.get("does", "none")
            meta = self._meta(row)
            named = self.plugin.t({"none": "core.surface_none"}.get(does, "core.surface_nothing_chosen")) if not meta else meta.get("label") or ""
            error = self.live.get(row["id"], {}).get("error")
            out.append({"id": row["id"], "label": row["name"], "detail": f"{self.describe(row['match'])} · {named}", "icon": ICONS[does], "status": error or "", "warn": bool(error),
                        "actions": [{"do": "edit", "label": self.plugin.t("core.surface_edit"), "icon": "edit"},
                                    {"do": "remove", "label": self.plugin.t("core.surface_remove"), "icon": "trash", "danger": True}]})
        return out

    async def heard(self):
        """The next thing someone moves or presses."""
        self.catching = asyncio.get_running_loop().create_future()
        try:
            return await asyncio.wait_for(self.catching, LISTEN)
        except TimeoutError:
            raise RuntimeError(self.plugin.t("core.surface_heard_nothing")) from None
        finally:
            self.catching = None

    async def ask(self, flow, title, row):
        """Name an input and choose what it does. `row` has at least its match."""
        control = row.get("control") or {}
        values = {**control, "in_name": row.get("name") or "", "in_does": row.get("does") or "slider", "in_actions": row.get("actions") or [], "in_feedback": row.get("feedback", True)}
        error = None
        while True:
            values = await flow.ask(title, [
                field("in_name", "core.surface_name", placeholder=self.describe(row["match"])),
                field("in_does", "core.surface_does", kind="variant", choices=DOES, default="slider", icons=ICONS),
                {**field("control", "core.surface_slider", kind="control"), "when": "in_does=slider"},
                {**field("in_actions", "core.surface_actions", kind="actions"), "when": "in_does=button"},
                field("in_feedback", "core.surface_feedback", kind="bool", default=True, help="core.surface_feedback_help", when="in_does=slider|button"),
            ], self.describe(row["match"]), self.plugin.t("core.surface_save"), values, error)
            does = values.get("in_does") if values.get("in_does") in ICONS else "none"
            name, actions = str(values.get("control") or ""), clean_actions(values.get("in_actions"))
            if does == "slider" and name not in self.host.controls:
                error = self.plugin.t("core.surface_choose_slider")
                continue
            if does == "button" and not actions:
                error = self.plugin.t("core.surface_choose_action")
                continue
            fresh = {"id": row.get("id") or secrets.token_hex(4), "match": row["match"], "does": does, "feedback": values.get("in_feedback") is not False,
                     "name": re.sub(r"\s+", " ", str(values.get("in_name") or "")).strip()[:60] or self.describe(row["match"])[:60]}
            if does == "slider":
                fresh["control"] = {"control": name, **{f["key"]: values[f["key"]] for f in self.host.controls[name][0]["fields"] if f["key"] in values}}
            if does == "button":
                fresh["actions"] = actions
            break
        if row.get("id"):
            self.rows = [fresh if r["id"] == row["id"] else r for r in self.rows]
            self.live.pop(row["id"], None)
        elif len(self.rows) >= MAX_ROWS:
            raise RuntimeError(self.plugin.t("core.surface_full"))
        else:
            self.rows.append(fresh)
        self._save()
        return fresh["name"]

    async def edit(self, flow, row, _):
        found = next((r for r in self.rows if r["id"] == row), None)
        if not found:
            raise LookupError(self.plugin.t("core.setup_step_over"))
        await self.ask(flow, self.plugin.t("core.surface_edit"), found)

    async def remove(self, flow, row, _):
        self.rows = [r for r in self.rows if r["id"] != row]
        self.live.pop(row, None)
        self._save()

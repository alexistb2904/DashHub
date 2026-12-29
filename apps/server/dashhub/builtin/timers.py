import asyncio
import time

from ..api import Plugin, action, field
from ..dashboard.deck import find

KINDS = ("timer", "pomodoro")


def _number(value):
    try:
        return max(float(value), 0.0)
    except (TypeError, ValueError):
        return None


def clean(run):
    run = run if isinstance(run, dict) else {}
    out = {"before": _number(run.get("before")) or 0.0, "since": _number(run.get("since"))}
    if out["since"] is not None and _number(run.get("ends")) is not None:
        out["ends"] = _number(run.get("ends"))
    if isinstance(run.get("set"), list):
        out["set"] = [n for n in map(_number, run["set"][:2]) if n is not None]
    if isinstance(run.get("was"), str):
        out["was"] = run["was"][:80]
    return out


class Timers(Plugin):
    id = "timer"
    name = "core.timers"
    icon = "timer"
    description = "core.timers_description"
    extends = KINDS

    async def start(self):
        self.runs, self.waits = await self.storage.get("runs", {}), {}
        self.publish(self.runs)
        for wid in self.runs:
            self._arm(wid)

    async def stop(self):
        for task in self.waits.values():
            task.cancel()

    def _arm(self, wid):
        if old := self.waits.pop(wid, None):
            old.cancel()
        ends = self.runs.get(wid, {}).get("ends")
        if ends and ends > time.time() * 1000:
            self.waits[wid] = asyncio.create_task(self._ring(wid, ends))

    async def _ring(self, wid, ends):
        await asyncio.sleep(ends / 1000 - time.time())
        widget = find(self.host.deck, wid)
        if widget and widget.get("sound") not in (None, "", "none"):
            out = await self.host.run([{"do": "sound.play", "speaker": widget.get("soundWhere") or "screens", "sound": widget["sound"]}])
            for error in out["errors"]:
                print(f"Timer sound: {error}", flush=True)

    @action("set", "core.timers", hidden=True, fields=[field("widget", "core.timers"), field("run", "core.timers", kind="json")])
    async def set_(self, widget="", run=None):
        found = find(self.host.deck, str(widget))
        if not found or found.get("type") not in KINDS:
            raise ValueError(self.t("core.timer_not_found"))
        self.runs = {**self.runs, found["id"]: clean(run)}
        self.publish(self.runs)
        self._arm(found["id"])
        await self.storage.set("runs", self.runs)

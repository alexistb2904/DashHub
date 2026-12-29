import asyncio
import datetime as dt
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))

spec = importlib.util.spec_from_file_location("habits_plugin", HERE / "plugin.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class FakeHost:
    def __init__(self):
        self.data = Path(os.environ["DASHHUB_DATA"])
        self.state = {}
        self.plugins = {}

    def set_state(self, key, value):
        self.state[key] = value


def streaks():
    d = dt.date(2026, 12, 4)
    ago = lambda *n: {d - dt.timedelta(days=i) for i in n}
    assert mod._run(ago(0, 1, 2), d) == 3
    assert mod._run(ago(1, 2), d) == 2
    assert mod._run(ago(2, 3), d) == 0
    assert mod._best(ago(0, 1, 5, 6, 7, 8)) == 4
    assert mod._best(set()) == 0


async def plugin():
    host = FakeHost()
    p = mod.Habits(host, HERE)
    host.plugins["habits"] = p
    p.config = {"habits": ["Water", " walk ", "Walk", ""]}
    await p.start()
    s = host.state["habits"]
    assert [h["label"] for h in s["list"]] == ["Water", "walk"]
    assert len(s["calendar"]) % 7 == (dt.date.today().weekday() + 1) % 7 and len(s["calendar"]) > 7 * 20
    await p.tick("WATER")
    s = host.state["habits"]
    assert s["list"][0]["done"] and s["list"][0]["streak"] == 1 and s["calendar"][-1] == 2
    await p.tick("walk")
    assert host.state["habits"]["calendar"][-1] == 4 and host.state["habits"]["best"] == 1
    await p.tick("water")
    assert not host.state["habits"]["list"][0]["done"]
    for state, done in (("on", True), ("on", True), ("off", False), ("off", False)):
        await p.tick("water", state)
        assert host.state["habits"]["list"][0]["done"] == done, "on and off never toggle"
    try:
        await p.tick("swim")
        raise AssertionError("unknown habit accepted")
    except ValueError:
        pass

    again = mod.Habits(host, HERE)
    again.config = {"habits": ["Water", "Walk"]}
    await again.start()
    assert host.state["habits"]["list"][1]["done"]
    for shown, reads in (({"today": dt.date.today().isoformat()}, False), ({"today": "2026-01-01"}, True), (None, True)):
        host.state["habits"] = shown
        await again.poll()
        assert (host.state["habits"] is not shown) == reads, "a poll reads the ticks again only on a new day or with nothing shown yet"


streaks()
def check_deck():
    plugin = mod.Habits(__import__("types").SimpleNamespace(state={"habits": {"list": [{"id": str(n), "label": "x", "done": False, "streak": 1} for n in range(5)]}}, settings={"port": 1}), HERE)
    deck = plugin.stream_deck({"type": "habits.today"}, 2, 1)
    assert deck["more"] and len(deck["faces"]) == 6

check_deck()
asyncio.run(plugin())
print("habits: ok")

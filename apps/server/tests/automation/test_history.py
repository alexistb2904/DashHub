import asyncio
import json
import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from aiohttp import web
from multidict import MultiDict

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from dashhub.builtin import history  # noqa: E402
from dashhub.builtin.flow import Flow  # noqa: E402
from dashhub.core.storage import LIMIT  # noqa: E402
from dashhub.extensions.host import Host  # noqa: E402

DECK = {"pages": [{"widgets": [
    {"type": "graph", "period": "1h", "path": "system.cpu", "also": ["system.ram", "secret.level"]},
    {"type": "graph", "path": "system.gpu"},
    {"type": "stack", "children": [{"type": "timeline", "paths": ["media.playing", "media.title"]}]},
]}]}


class Request(dict):
    def __init__(self, role, **query):
        super().__init__(role=role, see=role, commands=True)
        self.query = MultiDict([(k, v) for k, vs in query.items() for v in (vs if isinstance(vs, list) else [vs])])


async def refused(call):
    try:
        await call
    except web.HTTPNotFound:
        return True
    return False


def check_odd_charts():
    odd = [{"type": "timeline", "paths": [{}, ["a"], 3, "history", "history.x"]}, {"type": "graph", "period": [], "path": "system.cpu"},
           {"type": "graph", "period": "1h", "path": ["a"], "also": [{}]}]
    assert history.recorded({"pages": [{"widgets": odd}]}) == ([], []), "a shared chart can hold anything"


def check_room():
    with sqlite3.connect(":memory:") as db:
        for table in history.TABLES.split(";"):
            db.execute(table)
        def fill(paths, end):
            ids = [db.execute("INSERT INTO paths (path, seen) VALUES (?, ?)", (p, end)).lastrowid for p in paths]
            for step, age in history.KEPT.items():
                db.executemany("INSERT INTO readings VALUES (?, ?, ?, 1234.5, 12.345, 98.765, 6)", ((i, step, at) for i in ids for at in range((end - age) // step * step, end + 1, step)))
        now = 1_800_000_000
        fill([f"old.{i}" for i in range(history.MOST_PATHS)], now)
        fill([f"new.{i}" for i in range(history.MOST_PATHS)], now)
        history.History._prune(db, now, {f"new.{i}" for i in range(history.MOST_PATHS)})
        assert [n for n, in db.execute("SELECT count(*) FROM paths")] == [history.MOST_KEPT]
        db.commit()
        db.execute("VACUUM")
        size = db.execute("PRAGMA page_count").fetchone()[0] * db.execute("PRAGMA page_size").fetchone()[0]
        assert size < 0.8 * LIMIT, size
        history.History._keep(db, now - 7200, {}, {"new.0": "back"})
        assert not db.execute("SELECT 1 FROM readings WHERE at > ?", (now - 7200,)).fetchone(), "nothing from the future after the clock went back"


async def check_recorder():
    host = Host({"disabled": [], "opted": [], "clients": [], "casts": []})
    host._add(history.History, None)
    host.deck = DECK
    plugin = host.plugins["history"]
    host.private_state_ids = {"secret"}
    host.plugins["media"] = SimpleNamespace(redact=lambda key, value: {**value, "title": ""}, hide_commands=lambda key, value: value)
    host.state.update(system={"cpu": 10, "ram": "50"}, media={"playing": True, "title": "A"}, secret={"level": 3})
    assert history.recorded(DECK) == (["system.cpu", "system.ram", "secret.level"], ["media.playing", "media.title"])
    assert plugin.wanted() and "system.gpu" not in plugin.watching()
    await plugin.start()
    begun = int(time.time()) // 60 * 60 - 1800
    try:
        for after, cpu, playing in ((0, 10, True), (10, 20, True), (30, 90, False), (600, 40, False)):
            host.state["system"]["cpu"], host.state["media"]["playing"] = cpu, playing
            with mock.patch.object(history.time, "time", lambda after=after: begun + after):
                state = await plugin.poll() or {}
        assert "secret_level" not in state and state["system_cpu"] == {"min_hour": 10, "avg_hour": 40, "max_hour": 90, "min_day": 10, "avg_day": 40, "max_day": 90}

        async def get(route, role="control", **query):
            return json.loads((await getattr(plugin, route)(Request(role, **query))).text)

        past = await get("series", period="1h", path=["system.cpu", "system.ram", "secret.level", "system.gpu"])
        assert list(past["series"]) == ["system.cpu", "system.ram"], "neither a private value nor one no tile records"
        at = (begun - past["from"]) // past["step"]
        assert past["series"]["system.cpu"][at:at + 3] == [15, 90, None] and len(past["series"]["system.cpu"]) == 120
        assert past["to"] >= time.time()

        lanes = (await get("changes", period="6h", path=["media.playing", "media.title"]))["lanes"]
        assert [v for _, v in lanes["media.playing"]] == [None, True, False, None, False], "a stop of the PC is a hole, not the last state"
        assert list((await get("changes", "view", period="6h", path=["media.playing", "media.title"]))["lanes"]) == ["media.playing"]
        assert not (await get("changes", "view", period="6h", path="media.title"))["lanes"]
        assert await refused(plugin.series(Request("admin", period="2h", path="system.cpu")))

        host.state["media"]["title"] = ""
        assert not (await get("changes", "view", period="6h", path="media.title"))["lanes"], "an empty value says nothing about who may see its past"

        with mock.patch.object(history.time, "time", lambda: begun + 40 * 86400):
            host.deck = {"pages": []}
            await plugin.poll()
        assert not await plugin.storage.sql("SELECT 1 FROM readings") and not await plugin.storage.sql("SELECT 1 FROM paths")
    finally:
        await plugin.storage.close()


def check_lists():
    host = SimpleNamespace(state={"vars": {}, "media": {"artist": "Daft Punk"}}, set_var=lambda name, value: host.state["vars"].__setitem__(name, value))
    flow = Flow.__new__(Flow)
    flow.host = host
    for artist, value in (("Daft Punk", 1), ("Air", 2), ("Daft Punk", "3")):
        host.state["media"]["artist"] = artist
        flow.append("plays", "name", "{media.artist}", value)
    assert host.state["vars"]["plays"] == [{"name": "Air", "value": 2}, {"name": "Daft Punk", "value": 4}]
    flow.append("days", "day", value="1")
    flow.append("days", "day", value="1")
    assert [r["value"] for r in host.state["vars"]["days"]] == [2]
    for n in range(5):
        flow.append("log", value=n, keep=3)
    assert [r["value"] for r in host.state["vars"]["log"]] == [2, 3, 4]
    for bad in (("", "time"), ("x", "name"), ("x", "day", "", "abc")):
        try:
            flow.append(*bad)
        except ValueError:
            continue
        raise AssertionError(bad)


check_odd_charts()
check_room()
asyncio.run(check_recorder())
check_lists()
print("test_history: ok")

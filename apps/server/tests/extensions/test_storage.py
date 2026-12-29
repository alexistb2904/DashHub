import asyncio
import importlib.util
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from dashhub.api import Plugin  # noqa: E402
from dashhub.core import storage  # noqa: E402


class FakeHost:
    def __init__(self, data):
        self.data = Path(data)
        self.state = {}
        self.plugins = {}

    def set_state(self, key, value):
        self.state[key] = value

    def notify(self, *args, **kwargs):
        pass


def make(plugin_id, host, **attrs):
    plugin = type("P", (Plugin,), {"id": plugin_id, **attrs})(host, None)
    host.plugins[plugin_id] = plugin
    return plugin


async def basics(host):
    habits, other = make("habits", host), make("other", host)
    assert await habits.storage.get("streaks") is None and await habits.storage.keys() == []
    await habits.storage.set("streaks", {"read": [1, 2], "run": (3,)})
    await habits.storage.set("total", 4)
    assert await habits.storage.get("streaks") == {"read": [1, 2], "run": [3]}
    (await habits.storage.get("streaks"))["read"].append(99)
    assert (await habits.storage.get("streaks"))["read"] == [1, 2]
    assert await other.storage.keys() == []
    assert (host.data / "storage" / "habits.db").exists()

    await habits.storage.set("total", 5)
    assert await make("habits", host).storage.keys() == ["streaks", "total"]
    await habits.storage.delete("total")
    await habits.storage.delete("missing")
    assert await habits.storage.keys() == ["streaks"]

    for bad in (habits.storage.set(1, "x"), habits.storage.set("x", object())):
        try:
            await bad
            raise AssertionError("bad key or value accepted")
        except TypeError:
            pass

    assert await other.storage.of("habits").get("streaks") == {"read": [1, 2], "run": [3]}
    assert await other.storage.of("habits").keys() == ["streaks"]
    assert not hasattr(other.storage.of("habits"), "set")


async def sql(host):
    log = make("log", host)
    await log.storage.sql("CREATE TABLE IF NOT EXISTS done (habit TEXT, day TEXT, PRIMARY KEY (habit, day))")
    await log.storage.sql("INSERT INTO done VALUES (?, ?)", ("read", "2026-12-04"))
    await log.storage.transaction(lambda db: db.executemany("INSERT INTO done VALUES (?, ?)", [("run", "a"), ("run", "b")]))
    assert await log.storage.sql("SELECT habit, COUNT(*) AS days FROM done GROUP BY habit ORDER BY habit") == [
        {"habit": "read", "days": 1}, {"habit": "run", "days": 2}]

    def half_done(db):
        db.execute("INSERT INTO done VALUES ('swim', 'x')")
        raise RuntimeError("stop")
    try:
        await log.storage.transaction(half_done)
    except RuntimeError:
        pass
    assert await log.storage.sql("SELECT * FROM done WHERE habit = 'swim'") == []

    other = host.data / "storage" / "habits.db"
    for query in (f"ATTACH '{other}' AS h", f"VACUUM INTO '{host.data / 'copy.db'}'", "PRAGMA max_page_count=1000000", "PRAGMA writable_schema=1"):
        try:
            await log.storage.sql(query)
            raise AssertionError(f"{query} accepted")
        except sqlite3.DatabaseError:
            pass
    assert not (host.data / "copy.db").exists()
    await log.storage.sql("PRAGMA user_version = 2")
    assert await log.storage.sql("PRAGMA user_version") == [{"user_version": 2}]

    await log.storage.set("big", "x" * (storage.LIMIT // 2))
    try:
        await log.storage.set("huge", "x" * (storage.LIMIT // 2))
        raise AssertionError("over the limit accepted")
    except sqlite3.OperationalError:
        pass
    assert await log.storage.keys() == ["big"]
    await log.storage.delete("big")
    await log.storage.set("huge", "x" * (storage.LIMIT // 2))


async def privacy(host):
    secret = make("secret", host, private_storage=True)
    reader = make("reader", host)
    await secret.storage.set("token", "abc")
    assert await secret.storage.of("secret").get("token") == "abc"
    try:
        reader.storage.of("secret")
        raise AssertionError("private storage read")
    except PermissionError:
        pass
    try:
        reader.storage.of("missing")
        raise AssertionError("unknown plugin read")
    except LookupError:
        pass


async def isolation(host):
    for escape in ("../habits", "a/b", "", "x.y"):
        try:
            make(escape, host).storage
            raise AssertionError(f"id {escape!r} accepted")
        except ValueError:
            pass
    (host.data / "storage" / "broken.db").write_text("{not a database" * 100, "utf-8")
    broken = make("broken", host)
    assert await broken.storage.keys() == []
    assert len(list((host.data / "storage").glob("broken.bad*"))) == 1
    await broken.storage.set("a", 1)
    assert await make("broken", host).storage.get("a") == 1


async def locked(host):
    first = make("locked", host)
    await first.storage.set("a", 1)
    await first.storage.close()
    connect = sqlite3.connect
    holder = connect(host.data / "storage" / "locked.db", isolation_level=None)
    holder.execute("PRAGMA locking_mode=EXCLUSIVE")
    holder.execute("BEGIN EXCLUSIVE")
    second = make("locked", host)
    with patch.object(sqlite3, "connect", lambda *args, **options: connect(*args, timeout=0, **options)):
        try:
            await second.storage.get("a")
            raise AssertionError("a locked file was read")
        except sqlite3.OperationalError:
            pass
    holder.close()
    assert not list((host.data / "storage").glob("locked.bad*"))
    assert await second.storage.get("a") == 1


async def template(host):
    folder = SERVER.parents[1] / "plugins" / "_template"
    spec = importlib.util.spec_from_file_location("dashhub_ext_template_test", folder / "plugin.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    first = module.Template(host, folder)
    await first.start()
    await first.add(3)
    again = module.Template(host, folder)
    await again.start()
    assert again.count == 3 and host.state["template"]["count"] == 3
    await again.reset()
    assert await module.Template(host, folder).storage.keys() == []


async def main():
    host = FakeHost(tempfile.mkdtemp())
    for check in (basics, sql, privacy, isolation, locked, template):
        await check(host)


asyncio.run(main())
print("storage: ok")

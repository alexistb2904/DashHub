"""The commands paired phones run with their own hardware, and the guided lists of the settings."""
import asyncio
import json
import os
import tempfile
from pathlib import Path

os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()

from aiohttp import web  # noqa: E402

from dashhub.api import field  # noqa: E402
from dashhub.manager import Manager  # noqa: E402
from dashhub.phones import MAX_WAITING, Phones, clean_caps  # noqa: E402

UID = "a1b2c3d4e5f60718"
HOST = "AA:BB:CC:DD:EE:01"


class Companions:
    devices = {UID: {"name": "Old phone"}}


async def test_phones():
    said = []
    p = Phones(Companions())
    p.watchers.add(lambda: said.append(1))
    try:
        p.push(UID, {"do": "keys", "keys": "a"})
        raise AssertionError("a phone that never came is not there")
    except ConnectionError:
        pass
    p.report(UID, {"ir": True, "hid": {"ready": True, "host": HOST, "hosts": [{"address": HOST, "name": "TV"}, {"address": "junk"}, 4]}})
    assert p.all()[UID] == {"name": "Old phone", "ir": True, "hid": {"ready": True, "why": "", "host": HOST, "hosts": [{"address": HOST, "name": "TV"}]}} and said == [1]
    p.report(UID, {"ir": True, "hid": {"ready": True, "host": HOST, "hosts": [{"address": HOST, "name": "TV"}]}})
    assert said == [1], "nothing new, nothing told"
    # A request that waits is answered by the first command.
    waiting = asyncio.create_task(p.take(UID, 20))
    await asyncio.sleep(0.05)
    p.push(UID, {"do": "keys", "keys": "ctrl+c"})
    assert await asyncio.wait_for(waiting, 5) == [{"do": "keys", "keys": "ctrl+c"}]
    # Moves add up, and a key between two moves keeps its place.
    for command in ({"do": "move", "x": 3, "y": 1}, {"do": "move", "x": 2, "y": -4}, {"do": "click"}, {"do": "move", "x": 1, "y": 1}):
        p.push(UID, command)
    assert await p.take(UID, 1) == [{"do": "move", "x": 5, "y": -3}, {"do": "click"}, {"do": "move", "x": 1, "y": 1}]
    # A newer request takes over from one whose link died, which then gets nothing.
    old = asyncio.create_task(p.take(UID, 20))
    await asyncio.sleep(0.05)
    new = asyncio.create_task(p.take(UID, 20))
    await asyncio.sleep(0.05)
    assert await asyncio.wait_for(old, 5) == []
    p.push(UID, {"do": "ir"})
    assert await asyncio.wait_for(new, 5) == [{"do": "ir"}]
    # Asking waits for the phone to say it is done, or why it is not.
    for error in ("", "No emitter"):
        asked = asyncio.create_task(p.ask(UID, {"do": "ir"}))
        [command] = await p.take(UID, 5)
        p.report(UID, {"ir": True, "done": [{"id": command["id"], "error": error}, {"id": 999}, 3]})
        try:
            await asyncio.wait_for(asked, 5)
            assert not error
        except RuntimeError as e:
            assert str(e) == error
    for _ in range(MAX_WAITING):
        p.push(UID, {"do": "click"})
    try:
        p.push(UID, {"do": "click"})
        raise AssertionError("a phone that no longer takes its commands does not pile them up")
    except ConnectionError:
        pass
    p.gone(UID)
    assert not p.all() and not p.queues.get(UID)
    p.report("someone-else", {"ir": True})
    assert "someone-else" not in p.all(), "a forgotten phone"
    assert clean_caps({"hid": "x", "ir": 1}) == {"ir": False, "hid": {"ready": False, "why": "", "host": "", "hosts": []}}


class Plugin:
    id, folder = "x", None

    @staticmethod
    def t(key, **values):
        return key


class Req(dict):
    def __init__(self, body=None, role="admin", size=10, **query):
        super().__init__(role=role)
        self.body, self.query, self.content_length = body, query, size

    async def json(self):
        return self.body


async def test_manager():
    rows, stopped = [], []

    async def add(flow, row, kind):
        try:
            error = None
            while True:
                got = await flow.ask("Add", [field("name", "Name")], error=error)
                if got.get("name"):
                    break
                error = "A name, please"
            rows.append({"id": got["name"], "label": got["name"]})
            return "Added"
        except asyncio.CancelledError:
            stopped.append(1)
            raise

    async def broken(flow, row, kind):
        raise ValueError(f"no {row}")

    m = Manager(Plugin(), lambda: {"items": rows}, {"add": add, "broken": broken})
    say = lambda r: json.loads(r.text)  # noqa: E731
    assert say(await m.get(Req())) == {"items": [], "step": None}
    out = say(await m.post(Req({"do": "add"})))
    assert out["step"]["title"] == "Add" and out["step"]["fields"][0]["key"] == "name"
    assert say(await m.get(Req(step="1"))) == {"step": out["step"]}
    out = say(await m.post(Req({"do": "answer", "values": {}})))
    assert out["step"]["error"] == "A name, please"
    out = say(await m.post(Req({"do": "answer", "values": {"name": "TV"}})))
    assert out["step"] == {"done": True, "text": "Added", "fields": []} and out["items"] == rows
    assert say(await m.get(Req()))["step"] is None, "what is over is said once"
    out = say(await m.post(Req({"do": "broken", "id": "7"})))
    assert out["step"]["error"] == "no 7"
    await m.post(Req({"do": "add"}))
    await m.post(Req({"do": "cancel"}))
    await asyncio.sleep(0.05)
    assert stopped == [1]
    for wrong, status in ((Req({"do": "add"}, role="control"), 403), (Req({"do": "nothing"}), 400), (Req([1]), 400), (Req({"do": "answer"}), 409), (Req({}, size=10**7), 413)):
        try:
            await m.post(wrong)
            raise AssertionError(status)
        except web.HTTPException as e:
            assert e.status == status, e


asyncio.run(test_phones())
asyncio.run(test_manager())
print("phones and lists OK")

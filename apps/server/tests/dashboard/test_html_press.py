import asyncio
import os
import sys
import tempfile
from pathlib import Path

os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from aiohttp import web  # noqa: E402
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from dashhub.extensions.host import Host  # noqa: E402
from dashhub.routes import screen  # noqa: E402

ran = []
host = Host({"disabled": [], "opted": []})
host.actions["test.go"] = ({"fields": [{"key": "step"}, {"key": "name"}]}, lambda **got: ran.append(got))
page = {"id": "page", "type": "html", "actions": [{"do": "test.go", "step": "{value}", "name": "knob"}, {"do": "test.go", "step": 5}]}
key = {"id": "key", "type": "button", "actions": [{"do": "test.go", "step": "{value}"}]}
host.deck = {"pages": [{"id": "p", "widgets": [page, key]}]}


async def values():
    await host.press(page, only=1, value=-12.5)
    await host.press(page, only=1, value=True)
    assert ran == [{"step": -12.5, "name": "knob"}, {"step": True, "name": "knob"}], ran
    ran.clear()
    for bad in ("{clipboard.text}", "7", None, float("nan"), float("inf"), {"a": 1}, [1]):
        await host.press(page, only=1, value=bad)
    assert all(got["step"] == "{value}" for got in ran), f"a page sends numbers and true or false, never a text DashHub would fill in: {ran}"
    ran.clear()
    await host.press(page, only=2, value=9)
    await host.press(key, value=9)
    assert ran == [{"step": 5}, {"step": "{value}"}], "only a field its owner left open takes the value, and only for a page"
    assert page["actions"][0]["step"] == "{value}", "the saved action is left as it was"


async def over_http():
    app = web.Application()
    app["host"] = host
    app.add_routes(screen.routes)
    ran.clear()
    async with TestClient(TestServer(app)) as client:
        assert (await client.post("/api/press/page?only=1", json={"value": 42})).status == 200
        assert (await client.post("/api/press/page?only=1", json={"value": "{clipboard.text}"})).status == 200
        assert (await client.post("/api/press/page?only=1")).status == 200
    assert [got["step"] for got in ran] == [42, "{value}", "{value}"], ran


async def one_action():
    real, ran = Host({"disabled": [], "opted": []}), []
    for name in ("a", "b"):
        real.actions[f"test.{name}"] = ({"label": name, "fields": []}, lambda name=name: ran.append(name))
    page = {"type": "html", "actions": [{"do": "test.a"}, {"do": "test.b"}]}
    await real.press(page, only=2)
    await real.press(page, only=9)
    await real.press({**page, "type": "button"}, only=1)
    assert ran == ["b"], "a Custom HTML page runs one action of its list by number, and only such a page"
    await real.press(page)
    assert ran == ["b", "a", "b"]


asyncio.run(one_action())
asyncio.run(values())
asyncio.run(over_http())
print("html press: ok")

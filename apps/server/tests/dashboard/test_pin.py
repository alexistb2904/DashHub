import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))


from aiohttp import web  # noqa: E402
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from dashhub.dashboard import deck  # noqa: E402
from dashhub import web as hub  # noqa: E402
from dashhub.extensions.host import PIN_TRIES, Host  # noqa: E402
from dashhub.routes import editor  # noqa: E402

ran = []
host = Host({"disabled": [], "opted": []})
host.actions["test.go"] = ({"fields": [{"key": "what"}]}, lambda what="": ran.append(what))
door = {"id": "door", "type": "button", "confirm": "pin", "actions": [{"do": "test.go", "what": "tap"}],
        "holdConfirm": "none", "holdActions": [{"do": "test.go", "what": "hold"}]}
lamp = {"id": "lamp", "type": "button", "confirm": "tap", "actions": [{"do": "test.go", "what": "lamp"}]}
host.deck = {"pages": [{"id": "p", "widgets": [door, lamp]}]}


async def presses():
    out = await host.press(door)
    assert out["pin"] == "unset" and out["errors"] and not ran, "a PIN button runs nothing while no PIN is set"
    for bad in ("12", "123456789", "12a4", 1234):
        try:
            deck.set_pin(bad)
        except (ValueError, TypeError):
            continue
        raise AssertionError(f"{bad!r} is no PIN code")
    deck.set_pin("0420")
    stored = deck.PIN_FILE.read_text()
    assert deck.has_pin() and "0420" not in stored and "salt" not in deck.FILE.read_text(), "the deck never carries the PIN"
    assert deck.pin_matches("0420") and not deck.pin_matches("420") and not deck.pin_matches(None)

    assert (await host.press(door))["pin"] == "ask" and not ran
    assert (await host.press(door, pin="1111"))["pin"] == "wrong" and not ran
    assert (await host.press(door, pin="0420")) == {"client": [], "errors": []} and ran == ["tap"]
    assert (await host.press(door, "hold")) == {"client": [], "errors": []} and ran[-1] == "hold", "the long press has its own setting"
    assert (await host.press(door, "double"))["pin"] == "ask", "a gesture without actions runs the tap's, so asks for its PIN"
    assert (await host.press(lamp))["errors"] == [] and ran[-1] == "lamp", "a tap confirmation is the screen's to ask"
    assert (await host.press({**door, "type": "html"}, only=1))["pin"] == "ask"

    ran.clear()
    for _ in range(PIN_TRIES - 1):
        assert (await host.press(door, pin="9999"))["pin"] == "wrong"
    assert (await host.press(door, pin="9999"))["pin"] == "locked"
    assert (await host.press(door, pin="0420"))["pin"] == "locked" and not ran, "the right code waits out the block too"
    host.pin_locked = 0
    assert (await host.press(door, pin="0420"))["errors"] == [] and ran == ["tap"]

    assert (await host.run(door["actions"]))["errors"] == [] and ran[-1] == "tap", "an automation never asks for the PIN"


asyncio.run(presses())


async def routes():
    ran.clear()
    app = web.Application()
    app.add_routes(hub.routes)
    app.add_routes(editor.routes)
    app["host"] = host
    async with TestClient(TestServer(app)) as client:
        assert (await (await client.get("/api/admin/pin")).json()) == {"set": True}
        answer = await (await client.post("/api/press/door?gesture=tap")).json()
        assert answer["pin"] == "ask" and not ran, "calling the API directly runs nothing without the code"
        answer = await (await client.post("/api/press/door", json={"pin": "1234"})).json()
        assert answer["pin"] == "wrong" and not ran
        answer = await (await client.post("/api/press/door", data="not json")).json()
        assert answer["pin"] == "ask" and not ran
        answer = await (await client.post("/api/press/door", json={"pin": "0420"})).json()
        assert answer["errors"] == [] and ran == ["tap"]

        assert (await client.put("/api/admin/pin", json={"pin": "12"})).status == 400
        assert (await client.put("/api/admin/pin", json={"pin": 1234})).status == 400
        assert (await (await client.put("/api/admin/pin", json={"pin": "87654321"})).json()) == {"set": True}
        assert (await (await client.post("/api/press/door", json={"pin": "0420"})).json())["pin"] == "wrong"
        assert (await (await client.put("/api/admin/pin", json={"pin": ""})).json()) == {"set": False}
        assert (await (await client.post("/api/press/door", json={"pin": "87654321"})).json())["pin"] == "unset" and ran == ["tap"]


asyncio.run(routes())

presets = [p["widget"] for p in Host._presets(type("P", (), {
    "id": "windows", "icon": "x", "presets": [],
    "declared": lambda self, kind: {"power": ({"short": "Off", "fields": []}, None), "mute": ({"short": "Mute", "fields": []}, None)}})())]
assert [w.get("confirm") for w in presets] == ["tap", None], "a new shut down button asks first, a mute button does not"
assert json.dumps(deck.clean({"pages": [{"widgets": [dict(door)]}]})).count('"confirm": "pin"') == 1

print("pin: ok")

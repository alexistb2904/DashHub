"""The Bluetooth keyboard and mouse, with simulated phones."""
import asyncio
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()

from dashhub.displays import devices  # noqa: E402
from dashhub.mobile.phones import Phones  # noqa: E402

spec = importlib.util.spec_from_file_location("bthid", HERE / "plugin.py")
bthid = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bthid)

ONE, TWO = "a1b2c3d4e5f60718", "b1b2c3d4e5f60718"
TV, PC = "AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02"
HOSTS = [{"address": TV, "name": "TV"}, {"address": PC, "name": "Bedroom PC"}]


class Host:
    def __init__(self):
        self.state = {"weather": {"now": "Sunny"}}
        self.phones = Phones(type("Companions", (), {"devices": {ONE: {"name": "Pixel"}, TWO: {"name": "Tablet"}}}))

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass


async def refused(call, words):
    try:
        await call
    except (RuntimeError, ValueError) as e:
        assert words in str(e), e
        return
    raise AssertionError(f"expected: {words}")


async def main():
    host = Host()
    p = bthid.BluetoothInput(host, {})
    p.t = lambda key, **values: " ".join([key, *map(str, values.values())])
    state = lambda: host.state["bthid"]
    sent = lambda uid: [c for _, c in host.phones.queues.get(uid) or []]
    hid = lambda uid, host_="", why="", ready=True: host.phones.report(uid, {"hid": {"ready": ready, "why": why, "host": host_, "hosts": HOSTS}})
    await p.start()
    assert state() == {"count": 0, "phones": {}} and p.status()[1] == "bthid.no_phone"
    await refused(p.keys("a"), "no_phone")

    hid(ONE, why="off", ready=False)
    detected = lambda: p.detected_route(None)
    assert json.loads((await detected()).body)["items"][0]["detail"] == "bthid.why_off", "the reason a phone is not ready is said"
    await refused(p.keys("a"), "no_host")
    hid(ONE)
    assert p.status()[1] == "bthid.no_host" and state()["phones"]["auto"]["connected"] is False

    # The connected phone is the automatic one, whatever came first.
    hid(TWO, TV)
    assert state()["phones"]["auto"] == {"name": "Tablet", "ready": True, "why": "", "connected": True, "host": "TV", "on": {TV: True}} and p.status() is None
    await p.keys(" Ctrl+C ")
    await p.text("It is {weather.now}")
    await p.media("next")
    await p.click("right", "down")
    await p.scroll(-3)
    await p.move(99999, "4")
    assert sent(ONE) == [] and list(sent(TWO)) == [
        {"do": "keys", "keys": "ctrl+c"}, {"do": "text", "text": "It is Sunny"}, {"do": "media", "key": "next"},
        {"do": "click", "button": "right", "hold": "down"}, {"do": "scroll", "x": 0, "y": -3}, {"do": "move", "x": 2000, "y": 4}], sent(TWO)
    await refused(p.media("format_disk"), "format_disk")
    await refused(p.click("left", "forever"), "left")
    await p.keys("")
    await p.text("")
    assert len(sent(TWO)) == 6, "nothing to type, nothing sent"

    # A button on a phone that is itself a connected keyboard goes through that phone.
    hid(ONE, PC)
    token = devices.acting.set("a:" + ONE)
    await p.keys("enter")
    devices.acting.reset(token)
    assert list(sent(ONE)) == [{"do": "keys", "keys": "enter"}]
    await p.connect(ONE, TV)
    assert sent(ONE)[-1] == {"do": "connect", "host": TV}
    await refused(p.connect(ONE, "AA:BB:CC:DD:EE:99"), "host_unknown")

    host.phones.gone(TWO)
    assert set(state()["phones"]) == {"auto", ONE}
    await refused(p.keys("a", TWO), "no_phone")
    await p.stop()
    host.phones.gone(ONE)
    assert ONE in state()["phones"], "an extension that is off is no longer told"


asyncio.run(main())
print("bthid: automatic phone, reasons, commands, limits, unknown hosts OK")

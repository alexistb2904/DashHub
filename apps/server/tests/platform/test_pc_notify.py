import asyncio
import io
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from aiohttp import web  # noqa: E402
from aiohttp.test_utils import TestClient, TestServer  # noqa: E402

from dashhub import web as hub  # noqa: E402
from dashhub.builtin.flow import Flow  # noqa: E402
from dashhub.dashboard import deck  # noqa: E402
from dashhub.extensions.host import Host  # noqa: E402
from dashhub.hosting import permissions  # noqa: E402
from dashhub.platform import overlay  # noqa: E402
from dashhub.platform.linux import dbus  # noqa: E402

PLAIN = '<toast><visual><binding template="ToastGeneric"><text>Hi &amp; bye</text><text>b</text></binding></visual></toast>'
assert overlay.toast_xml("Hi & bye", "b") == PLAIN, "a notification without buttons stays the same"
xml = overlay.toast_xml("t", "b", ["Yes", 'La"ter'], "k1")
assert xml == PLAIN.replace("Hi &amp; bye", "t")[:-8] + ('<actions><action content="Yes" arguments="k1:0" activationType="background"/>'
                                                        '<action content="La&quot;ter" arguments="k1:1" activationType="background"/></actions></toast>')
assert overlay.bubble_actions(["Yes", "Later"]) == ["0", "Yes", "1", "Later"] and overlay.bubble_actions([]) == []

ran = []
host = Host({"disabled": [], "opted": [], "port": 4000})
host._add(Flow, None)
asyncio.run(host._start(host.plugins["flow"]))
host.actions["test.go"] = ({"fields": [{"key": "what"}]}, lambda what="": ran.append(what))
backup = {"do": "flow.pc_notify", "title": "Run the backup?", "body": "", "timeout": 30,
          "buttons": [{"label": "Yes", "actions": [{"do": "test.go", "what": "backup"}]}, {"label": "Later", "actions": []}, {"label": " "}]}


class Bus:
    def __init__(self):
        self.calls, self.rules, self.handlers = [], [], []

    async def bus(self, system=False):
        return self

    async def on_signal(self, rule, handler, system=False):
        self.rules.append(rule)
        self.handlers.append(handler)

    async def call(self, *args):
        self.calls.append(args)
        return [len(self.calls)]

    def emit(self, member, body):
        for handler in self.handlers:
            handler(member, body)


async def linux():
    fake = Bus()
    with mock.patch.object(sys, "platform", "linux"), mock.patch.multiple(dbus, bus=fake.bus, on_signal=fake.on_signal, call=fake.call):
        assert (await host.run([{"do": "flow.pc_notify", "title": "Hello", "body": "there"}]))["errors"] == []
        assert fake.calls[-1][-1] == ["DashHub", 0, "", "Hello", "there", [], {}, -1] and not fake.rules, "no buttons, the call of old"

        assert (await host.run([backup]))["errors"] == []
        assert fake.calls[-1][-1] == ["DashHub", 0, "", "Run the backup?", "", ["0", "Yes", "1", "Later"], {}, 30000]
        assert len(fake.rules) == 1 and "ActionInvoked" in fake.rules[0]
        await host.run([backup])
        assert len(fake.rules) == 1, "one listener for every notification"

        fake.emit("ActionInvoked", [3, "default"])
        fake.emit("ActionInvoked", [99, "0"])
        fake.emit("ActionInvoked", [2, "7"])
        fake.emit("NotificationClosed", [2, 2])
        await asyncio.sleep(0)
        assert not ran and "flow" not in host.state, "an unknown notification or button does nothing"
        fake.emit("ActionInvoked", [2, "0"])
        await asyncio.sleep(0.05)
        assert ran == ["backup"] and host.state["flow"]["answer"] == "Yes" and host.state["flow"]["question"] == "Run the backup?"
        fake.emit("ActionInvoked", [2, "0"])
        await asyncio.sleep(0.05)
        assert ran == ["backup"], "a notification answers once"
        fake.emit("ActionInvoked", [3, "1"])
        await asyncio.sleep(0.05)
        assert ran == ["backup"] and host.state["flow"]["answer"] == "Later"
        assert not overlay.BUBBLES and not overlay.ANSWERS

        hits = []
        await overlay.notify("Clip saved", "a.mp4", on_answer=hits.append, seconds=3600, tap="Show in its folder")
        assert fake.calls[-1][-1][5:] == [["default", "Show in its folder"], {}, -1] and ("Clip saved", "a.mp4") in overlay.OWN
        fake.emit("ActionInvoked", [len(fake.calls), "0"])
        assert not hits
        fake.emit("ActionInvoked", [len(fake.calls), "default"])
        assert hits == [0] and not overlay.BUBBLES, "a click on the notification itself is its only answer"

        variant = SimpleNamespace(Variant=lambda kind, value: SimpleNamespace(value=value))
        with mock.patch.dict(sys.modules, dbus_fast=variant):
            await overlay.notify("DashHub 2 is available", "", ["Restart", "Later"], hits.append, stay=True)
        hints, expires = fake.calls[-1][-1][-2:]
        shown = len(fake.calls)
        assert hints["urgency"].value == 2 and expires == 0, "it stays until it is answered"
        await overlay.withdraw()
        assert fake.calls[-1][3:] == ("CloseNotification", "u", [shown]) and not overlay.STAYING
        overlay.forget(next(iter(overlay.ANSWERS)))


asyncio.run(linux())
assert overlay.toast_xml("Hi & bye", "b", ["Show"], "k1", tap=True) == PLAIN.replace("<toast>", '<toast launch="k1:0">'), "no button, the notification is the button"

assert overlay.toast_xml("t", "b", ["Yes"], "k1", stay=True).startswith('<toast scenario="reminder"><visual>')


async def expiry():
    hits = []
    key = overlay.wait(hits.append, 2, 0.01)
    await asyncio.sleep(0.05)
    assert not overlay.answered(key, 0) and hits == [], "an expired notification takes no answer"
    key = overlay.wait(hits.append, 2, 5)
    assert not overlay.answered(key, 2) and overlay.answered(key, 1) and hits == [1]
    overlay.forget(key)


asyncio.run(expiry())


async def windows():
    loop = SimpleLoop()
    key = overlay.wait(lambda i: ran.append(f"toast {i}"), 2, 5)
    overlay.toast_clicked(loop, f"{key}:1")
    overlay.toast_clicked(loop, "nope")
    assert ran[-1] == "toast 1"


class SimpleLoop:
    def call_soon_threadsafe(self, fn, *args):
        fn(*args)


asyncio.run(windows())


async def mac():
    out = io.StringIO()
    with mock.patch.object(sys, "platform", "darwin"), mock.patch.object(sys, "__stdout__", out):
        host.managed = False
        errors = (await host.run([backup]))["errors"]
        assert errors and not overlay.ANSWERS, "buttons on macOS need the app's window"
        host.managed = True
        assert (await host.run([backup]))["errors"] == []
    event = json.loads(out.getvalue().split("DASHHUB ", 1)[1])
    assert event["buttons"] is True and event["seconds"] == 30
    key = event["url"].split("id=")[1]
    page = overlay.page(key)
    assert '<button type="button" data-i="0">Yes</button>' in page and json.dumps(key) in page
    assert "<button" not in overlay.page("gone"), "a message without buttons keeps its page"

    app = web.Application()
    app.add_routes(hub.routes)
    app["host"] = host
    ran.clear()
    with mock.patch.object(sys, "__stdout__", out):
        async with TestClient(TestServer(app)) as client:
            assert (await client.post(f"/overlay/answer?id={key}&button=5")).status == 404
            assert (await client.post(f"/overlay/answer?id={key}&button=0")).status == 200
            assert (await client.post(f"/overlay/answer?id={key}&button=0")).status == 404
    await asyncio.sleep(0.05)
    assert ran == ["backup"] and '"overlay_close"' in out.getvalue()


asyncio.run(mac())

assert permissions.right_for("flow.pc_notify", {"buttons": [{"label": "Ok"}]}) == "control"
assert permissions.right_for("flow.pc_notify", backup) is None, "a server never runs actions here through a notification's buttons"
nested = [a["do"] for a in deck.walk([backup])]
assert nested == ["flow.pc_notify", "test.go"], "imports, exports and sequence checks see a button's actions"

print("pc_notify: ok")

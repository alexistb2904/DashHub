import asyncio
import copy
import os
import sys
import tempfile
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
sys.path.insert(0, str(SERVER))

from dashhub.api import Plugin, action, field  # noqa: E402
from dashhub.builtin.flow import Flow  # noqa: E402
from dashhub.dashboard import deck, profiles, tiles  # noqa: E402
from dashhub.extensions.host import Host  # noqa: E402
from dashhub.media import photos  # noqa: E402

STACK = {"id": "s1", "type": "stack", "x": 0, "y": 0, "w": 4, "h": 4, "mode": "sparkles", "every": 0.5, "children": [
    {"id": "c1", "type": "button", "x": 9, "y": 9, "w": 2, "h": 2, "machine": "nowhere", "label": "Go",
     "showWhen": {"path": "agents.attention", "op": ">", "value": "0"},
     "actions": [{"do": "ops.request", "url": "https://api.x/ping?key=zzz", "token": "zzz"}, {"do": "windows.command", "cmd": "shutdown /s"}]},
    {"type": "push.html", "mode": "url"},
    {"type": "gallery", "source": "folder", "folder": "/photos/stack"},
    {"type": "stack", "children": [{"type": "clock"}]},
    {"type": "dial"},
    "junk",
]}


def page(*widgets):
    return {"pages": [{"id": "p1", "name": "Home", "widgets": [copy.deepcopy(w) for w in widgets]}]}


cfg = deck.clean(page(STACK))
stack = cfg["pages"][0]["widgets"][0]
assert stack["mode"] == "swipe" and stack["every"] == 2, "an unknown mode falls back to swiping, a rotation lasts at least 2 seconds"
kids = stack["children"]
assert [k["type"] for k in kids] == ["button", "web", "gallery"], "a stack holds no stack, no dial and nothing that is not a widget"
assert all(k.get("id") for k in kids) and kids[0]["id"] == "c1"
assert not any(key in k for k in kids for key in ("x", "y", "w", "h")), "children take the stack's place"
assert "machine" not in kids[0] and kids[0]["showWhen"]["path"] == "agents.attention"
assert deck.clean(page({"type": "stack", "x": 0, "y": 0, "w": 2, "h": 2, "children": "x"}))["pages"][0]["widgets"][0]["children"] == []

assert deck.find(cfg, "c1") is kids[0], "a press reaches a widget inside a stack"
assert [w["type"] for w in tiles.every(cfg)] == ["stack", "button", "web", "gallery"]
assert any(a.get("do") == "windows.command" for a in deck.all_actions(cfg))
assert photos.folders(cfg) == {"/photos/stack"}


async def press():
    host, ran = Host({"disabled": [], "opted": []}), []
    host.actions["ops.request"] = ({"label": "x", "fields": []}, lambda **_: ran.append("request"))
    host.actions["windows.command"] = ({"label": "x", "fields": []}, lambda **_: ran.append("command"))
    await host.press(deck.find(cfg, "c1"))
    assert ran == ["request", "command"]


asyncio.run(press())


class Ops(Plugin):
    id = "ops"
    builtin = False

    @action("request", "x", fields=[field("url", "x"), field("token", "x", kind="secret")])
    def request(self, **_):
        raise AssertionError("an import never runs an action")


class FakeHost:
    def __init__(self):
        self.plugins = {"ops": Ops(self, None)}
        flow = Flow(self, None)
        flow.builtin = True
        self.plugins["flow"] = flow

    def enabled(self, plugin):
        return True

    def widget_meta(self, wtype):
        return None


host = FakeHost()
out = profiles.export(cfg, host)
child = out["pages"][0]["widgets"][0]["children"][0]
assert "zzz" not in str(out) and child["actions"][0] == {"do": "ops.request", "todo": ["url", "token"]}, "a child's secrets stay home"
assert out["requires"] == ["ops", "windows"]
assert cfg["pages"][0]["widgets"][0]["children"][0]["actions"][0]["token"] == "zzz", "an export leaves the deck as it was"

seen = profiles.preview(out, host)
assert {r["action"] for r in seen["review"]} == {"ops.request", "windows.command"} and "windows" in seen["missing"]

target = deck.clean(page({"type": "button", "x": 0, "y": 0, "w": 2, "h": 2}))
profiles.apply(target, out, host)
deck.clean(target)
stacked = target["pages"][-1]["widgets"][0]
request, command = stacked["children"][0]["actions"]
assert stacked["children"][0]["id"] != "c1" and stacked["id"] != "s1", "imported widgets get ids of their own"
assert command["off"] is True and command["review"] is True, "a child's sensitive action arrives turned off"
assert request["off"] is True and request["todo"] == ["url", "token"]

private = {"type": "stack", "children": [{"type": "activity.today", "app": "code.exe", "label": "Work"}]}
assert profiles.activity_share(private, export=True)["children"][0] == {"type": "activity.today"}, "a child keeps the same privacy"
print("stack: ok")

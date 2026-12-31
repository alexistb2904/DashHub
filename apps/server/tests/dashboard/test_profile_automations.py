import copy
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from _decks import OLD, FakeHost  # noqa: E402
from dashhub.dashboard import deck, profiles  # noqa: E402

host = FakeHost()
host.plugins.pop("ops")

packed = deck.clean({"pages": [{"id": "p1", "name": "Desk", "widgets": [
    {"id": "w1", "type": "timer", "x": 0, "y": 0, "w": 2, "h": 2},
    {"type": "button", "x": 2, "y": 0, "w": 2, "h": 2, "actions": [{"do": "flow.page", "page": "p1"}, {"do": "flow.automation", "automation": "quiet"}]}]}],
    "sequences": [{"id": "deep", "name": "Deep", "actions": [{"do": "flow.delay", "ms": 5}]}, {"id": "kept", "name": "Kept", "actions": []}],
    "automations": [
        {"id": "quiet", "name": "Quiet", "trigger": {"kind": "timer", "timer": "w1", "password": "DHCANARY_KEY"},
         "also": [{"kind": "when", "conds": [{"path": "timer.w1.ends", "op": "true"}, {"path": "system.focus", "op": "==", "value": "192.168.1.9"}]}],
         "tell": {"screens": True, "ips": [{"value": "192.168.1.20", "label": "Kitchen"}], "text": "DHCANARY_TEXT on 192.168.1.22"},
         "actions": [{"do": "flow.call", "sequence": "deep"}, {"do": "flow.profile_on", "profile": "pr", "screens": [{"value": "192.168.1.21", "label": "Kitchen"}]},
                     {"do": "flow.notify", "screens": ["192.168.1.21"]}, {"do": "flow.next_page", "screens": [{"value": "all", "label": "Every one"}, {"value": "192.168.1.21"}]},
                     {"do": "flow.stop_automation", "automation": "elsewhere"}]},
        {"id": "risky", "name": "Risky", "trigger": {"kind": "start"}, "actions": [{"do": "windows.lock"}]},
        {"id": "eyes", "name": "Eyes", "trigger": {"kind": "vision"}, "actions": []},
        {"id": "other", "name": "Other", "trigger": {"kind": "start"}, "actions": []}],
    "profiles": [{"id": "pr", "name": "Desk", "pages": ["p1"], "automations": ["quiet", "risky", "eyes", "gone"], "sequences": ["kept"]},
                 {"id": "bare", "name": "Bare", "pages": [], "automations": "junk"}]})
assert packed["profiles"][0]["automations"] == ["quiet", "risky", "eyes"] and "automations" not in packed["profiles"][1]
out = profiles.export(packed, host, "pr")
blob = json.dumps(out)
assert [a["name"] for a in out["automations"]] == ["Quiet", "Risky"] and {s["name"] for s in out["sequences"]} == {"Deep", "Kept"}
assert '{"do": "flow.next_page", "screens": [{"value": "all", "label": "Every one"}]}' in blob, "every screen means the same elsewhere"
assert "DHCANARY" not in blob and "192.168" not in blob and out["profile"]["automations"] == ["quiet", "risky"]
started = copy.deepcopy(packed)
started["profiles"][0]["automations"], started["automations"][0]["enabled"] = [], False
started = profiles.export(started, host, "pr")
assert started["profile"]["automations"] == ["quiet"] and {s["name"] for s in started["sequences"]} == {"Deep", "Kept"}, "what a button starts travels too"
target = deck.clean(copy.deepcopy(OLD))
profiles.apply(target, started, host, True)
assert target["automations"][-1]["enabled"] is False and not target["automations"][-1].get("onApproval"), "one its author turned off stays off"
assert len(profiles.export(packed, host)["automations"]) == 3, "every page takes every automation that does not read the screen"
said = [{"do": "flow.notify", "title": "Break", "body": "Back at {system.time}"}, {"do": "flow.desktop_message", "title": "Key", "body": "DHCANARY9f3kX77aQ"}, {"do": "flow.pc_notify", "body": "Open http://DHCANARY"}]
told = copy.deepcopy(packed)
told["automations"][0].update(actions=said, tell={"screens": True, "text": "Time to stretch"})
fields = {"flow.notify": {"title": "text", "body": "textarea"}}
fields.update({"flow.desktop_message": fields["flow.notify"], "flow.pc_notify": fields["flow.notify"]})
with mock.patch.object(profiles, "_action_fields", lambda _: fields):
    told = profiles.export(told, host, "pr")["automations"][0]
assert told["tell"]["text"] == "Time to stretch" and told["actions"] == [said[0], {"do": "flow.desktop_message", "title": "Key", "todo": ["body"]}, {"do": "flow.pc_notify", "todo": ["body"]}]
assert profiles.preview(out, host)["automations"] == [{"name": "Quiet", "sensitive": False}, {"name": "Risky", "sensitive": True}]
for on in (False, True):
    hostile = copy.deepcopy(out)
    hostile["automations"][1].update(enabled=True, review=False)
    target = deck.clean(copy.deepcopy(OLD))
    pid = profiles.apply(target, hostile, host, on)
    deck.clean(target)
    quiet, risky = target["automations"][-2:]
    new, page = target["profiles"][-1], target["pages"][-1]
    assert quiet["enabled"] is on and bool(quiet.get("review")) is not on
    assert risky["enabled"] is False and risky["review"] and risky["actions"][0]["off"] and bool(risky.get("onApproval")) is on
    assert new["automations"] == [quiet["id"], risky["id"]] and len(new["sequences"]) == 2 and quiet["id"] != "quiet"
    timer, button = page["widgets"]
    assert quiet["trigger"]["timer"] == timer["id"] != "w1" and quiet["also"][0]["conds"][0]["path"] == f"timer.{timer['id']}.ends"
    assert [a.get("page") or a.get("automation") for a in button["actions"]] == [page["id"], quiet["id"]]
    call, switch, _, _, stop = quiet["actions"]
    assert call["sequence"] in new["sequences"] and switch["profile"] == pid and stop["automation"] == "-"
hidden = {**out, "automations": [{"name": "Sly", "trigger": {"kind": "start"}, "actions": [{"do": "flow.call", "sequence": "bad"}]}],
          "sequences": [{"id": "bad", "name": "Bad", "actions": [{"do": "windows.lock"}]}]}
target = deck.clean(copy.deepcopy(OLD))
profiles.apply(target, hidden, host, True)
assert target["automations"][-1]["enabled"] is False, "a sensitive action reached through a sequence holds the automation too"
start = {"kind": "start"}
for name, actions, more in (
        ("a click at a chosen spot", [{"do": "mouse.click", "spot": {"x": 1, "y": 1}}], []),
        ("an action nobody listed", [{"do": "flow.if", "branches": [{"conds": [], "then": [{"do": "flow.new_thing"}]}]}], []),
        ("an automation that starts a held one", [{"do": "flow.automation", "automation": "b"}], [{"id": "b", "trigger": start, "actions": [{"do": "api.run", "source": "deploy"}]}]),
        ("a sound fetched from an address", [{"do": "sound.play", "sound": "url", "url": "http://192.168.1.1/reboot"}], []),
        ("stopping every automation", [{"do": "flow.stop_automation", "automation": ""}], [])):
    target = deck.clean(copy.deepcopy(OLD))
    profiles.apply(target, {**out, "automations": [{"id": "a", "trigger": start, "actions": actions}, *more]}, host, True)
    assert not any(a["enabled"] for a in target["automations"][-1 - len(more):]), f"{name} waits for approval"
loop = [{"id": i, "trigger": start, "actions": [{"do": "flow.automation", "automation": j}]} for i, j in ("ab", "ba")]
assert not any(a["sensitive"] for a in profiles.preview({**out, "automations": loop}, host)["automations"]), "two that start each other end the search"
deep = {"do": "flow.notify"}
for _ in range(400):
    deep = {"do": "flow.repeat", "actions": [deep]}

for bad in ({"format": profiles.FORMAT, "version": 99, "pages": [{}]}, {"hello": 1}, [], {"pages": []}, {**out, "sequences": [{"id": "x", "actions": [deep]}]}):
    try:
        profiles.preview(bad, host)
        raise AssertionError(f"accepted {bad}")
    except ValueError:
        pass

print("profile automations: ok")

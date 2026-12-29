import copy
import json
import os
import sys
import tempfile
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from _decks import OLD, Fake, FakeHost  # noqa: E402
from dashhub.dashboard import deck, profiles  # noqa: E402

host = FakeHost()
source = deck.clean({"pages": [{"id": "p1", "name": "Ops", "widgets": [
    {"type": "button", "x": 0, "y": 0, "w": 2, "h": 2, "label": "Ping", "actions": [
        {"do": "ops.request", "url": "https://api.x/ping?city=Paris", "token": "zzz"},
        {"do": "flow.call", "sequence": "s1"}]},
]}], "sequences": [{"id": "s1", "name": "Wrap", "actions": [{"do": "windows.command", "cmd": "shutdown /s"}]},
                   {"id": "s2", "name": "Unused", "actions": []}],
    "profiles": [{"id": "pr", "name": "Ops", "pages": ["p1"], "apps": ["code.exe"], "trigger": "fullscreen",
                  "anyFullscreen": True, "exclude": ["Chrome.exe"], "defaultPage": "p1", "immersive": True, "side": "top",
                  "only": {"conds": [{"path": "flightsim.kind", "op": "==", "value": "helicopter"}], "join": "and"}}]})

out = profiles.export(source, host, "pr")
text = str(out)
assert out["format"] == profiles.FORMAT and out["version"] == profiles.VERSION and out["profile"]["apps"] == ["code.exe"]
assert out["profile"]["trigger"] == "fullscreen"
assert [s["name"] for s in out["sequences"]] == ["Wrap"] and out["requires"] == ["ops", "windows"]
assert "zzz" not in text and "city=Paris" not in text
assert out["pages"][0]["widgets"][0]["actions"][0] == {"do": "ops.request", "todo": ["url", "token"]}
assert source["pages"][0]["widgets"][0]["actions"][0]["token"] == "zzz", "export must not change the deck"

host.plugins.pop("ops")
before = copy.deepcopy(source)
seen = profiles.preview(out, host)
assert seen["missing"] == ["ops", "windows"] and seen["pages"] == [{"name": "Ops", "widgets": 1}]
assert {r["action"] for r in seen["review"]} == {"ops.request", "windows.command"} and not seen["legacy"]
assert source == before

target = deck.clean(copy.deepcopy(OLD))
pid = profiles.apply(target, out, host)
deck.clean(target)
new_page = target["pages"][-1]
button = new_page["widgets"][0]
assert pid == target["profiles"][-1]["id"] and target["profiles"][-1]["pages"] == [new_page["id"]] and new_page["id"] != "p1"
assert target["profiles"][-1]["trigger"] == "fullscreen"
assert target["profiles"][-1]["anyFullscreen"] is True and target["profiles"][-1]["exclude"] == ["chrome.exe"]
assert target["profiles"][-1]["defaultPage"] == new_page["id"] and target["profiles"][-1]["bar"] == "swipe" and target["profiles"][-1]["side"] == "top"
assert target["profiles"][-1]["only"]["conds"][0]["path"] == "flightsim.kind", "the profile condition travels with it"
private = copy.deepcopy(source)
private["profiles"][0]["only"]["conds"][0]["value"] = "http://192.168.1.9/x"
assert "192.168" not in json.dumps(profiles.export(private, host, "pr")) and profiles.export(private, host, "pr")["profile"]["only"]["join"] == "and"
assert button["actions"][0]["off"] and button["actions"][0]["review"]
call = button["actions"][1]
assert not call.get("off") and call["sequence"] == target["sequences"][-1]["id"] != "s1"
assert target["sequences"][-1]["actions"][0]["off"]
assert target["profiles"][-1]["review"], "an imported profile with switched-off actions waits for approval"

home = copy.deepcopy(out)
home["pages"][0]["widgets"] = [{"type": "googlehome.assistant", "x": 0, "y": 0, "w": 4, "h": 4, "review": False}, {"type": "clock", "x": 4, "y": 0, "w": 2, "h": 2}]
assert "googlehome.assistant" in [r["action"] for r in profiles.preview(home, host)["review"]]
assert profiles._sensitive("docker.power") and profiles._sensitive("proxmox.power"), "power buttons of a home lab wait for approval in an imported page"
target = deck.clean(copy.deepcopy(OLD))
profiles.apply(target, home, host)
assistant, clock = target["pages"][-1]["widgets"]
assert assistant["review"] is True and "review" not in clock and target["profiles"][-1]["review"]

with_api = copy.deepcopy(source)
with_api["apis"] = [{"id": "a1", "name": "stats", "url": "https://x.io/v1?api_key=K1&site=7", "every": 60, "mode": "js",
                     "headers": '{"Authorization": "Bearer K2", "Accept": "application/json"}', "script": "return data.n"},
                    {"id": "a2", "name": "unused", "url": "https://y.io"}]
with_api["pages"][0]["widgets"].append({"type": "stat", "x": 0, "y": 6, "w": 2, "h": 2, "path": "api.stats.total"})
shared = profiles.export(with_api, host, "pr")
assert [a["name"] for a in shared["apis"]] == ["stats"], "only the requests the pages read travel with them"
assert "K1" not in str(shared) and "K2" not in str(shared) and "application/json" not in str(shared) and "site=7" not in str(shared)
assert shared["apis"][0]["url"] == "https://x.io/v1?api_key=&site=" and shared["apis"][0]["todo"] == ["url", "headers", "script"]
assert json.loads(shared["apis"][0]["headers"]) == {"Authorization": "", "Accept": ""} and shared["apis"][0]["every"] == 60
assert profiles.preview(shared, host)["apis"] == ["stats"] and "api.stats" in [r["item"] for r in profiles.preview(shared, host)["review"]]
target = deck.clean(copy.deepcopy(OLD))
target["apis"] = [{"id": "z", "name": "stats", "url": "https://other.io"}]
profiles.apply(target, shared, host)
deck.clean(target)
mine, theirs = target["apis"]
assert mine["url"] == "https://other.io" and theirs["name"] == "stats_2" and theirs["enabled"] is False and theirs["review"]
assert theirs["script"] == "" and theirs["todo"] == ["url", "headers", "script"] and target["pages"][-1]["widgets"][-1]["path"] == "api.stats_2.total"

CANARY = {"path": "DHCANARY_PATH_TOKEN", "query": "DHCANARY_QUERY", "header": "DHCANARY_HEADER", "body": "DHCANARY_BODY", "script": "DHCANARY_SCRIPT",
          "typed": "DHCANARY_TYPED", "cmd": "DHCANARY_CMD", "extra": "DHCANARY_EXTRA"}
leaky = deck.clean({"pages": [{"id": "p1", "name": "Ops", "widgets": [
    {"type": "button", "x": 0, "y": 0, "w": 2, "h": 2, "label": "Go", "actions": [
        {"do": "ops.type", "text": CANARY["typed"], "speed": 3, "mode": "fast", "extra": CANARY["extra"]},
        {"do": "ops.run", "cmd": f"net use X: /user:u {CANARY['cmd']}"},
        {"do": "flow.repeat", "times": 2, "actions": [{"do": "ops.type", "text": CANARY["typed"]}]}]},
    {"type": "stat", "x": 2, "y": 0, "w": 2, "h": 2, "path": "api.hook.x"}]}],
    "apis": [{"id": "h", "name": "hook", "method": "POST", "mode": "js", "path": "data.x", "every": 30, "script": f"return '{CANARY['script']}'",
              "url": f"https://discord.com/api/webhooks/123456789012345678/{CANARY['path']}?wait=true&token={CANARY['query']}",
              "headers": json.dumps({"X-Weird": CANARY["header"], "Authorization": "Bearer x"}), "body": f'{{"password":"{CANARY["body"]}"}}'}]})
host.plugins["ops"] = Fake(host, None)
exported = profiles.export(leaky, host)
blob = json.dumps(exported)
for name, value in CANARY.items():
    assert value not in blob, f"the export kept the {name} value"
api = exported["apis"][0]
assert api["url"] == "https://discord.com/api/webhooks?wait=&token=" and api["body"] == "" and api["script"] == ""
assert api["todo"] == ["url", "headers", "body", "script"] and json.loads(api["headers"]) == {"X-Weird": "", "Authorization": ""}
assert (api["method"], api["mode"], api["path"], api["every"]) == ("POST", "js", "data.x", 30)
typed, ran, repeat = exported["pages"][0]["widgets"][0]["actions"]
assert typed == {"do": "ops.type", "speed": 3, "mode": "fast", "todo": ["text", "extra"]} and ran == {"do": "ops.run", "todo": ["cmd"]}
assert repeat["times"] == 2 and repeat["actions"] == [{"do": "ops.type", "todo": ["text"]}]
assert leaky["pages"][0]["widgets"][0]["actions"][0]["text"] == CANARY["typed"] and leaky["apis"][0]["body"].count(CANARY["body"]) == 1
assert {r["action"] for r in profiles.preview(exported, host)["review"]} >= {"ops.type", "ops.run", "POST discord.com"}
target = deck.clean(copy.deepcopy(OLD))
profiles.apply(target, exported, host)
first = target["pages"][-1]["widgets"][0]["actions"][0]
assert first["off"] and first["review"] and first["todo"] == ["text", "extra"] and target["apis"][-1]["todo"] == api["todo"] and not target["apis"][-1]["enabled"]
for odd, shown in (("not a url", "https://reconfigure.invalid"), ("ftp://h/x", "https://reconfigure.invalid"), ("https://h:99999/", "https://reconfigure.invalid"),
                   ("https://u:p@h.io/v1/forecast", "https://h.io/v1/forecast"), ("https://h.io/bot123:ABC/send", "https://h.io")):
    assert profiles._share_url(odd)[0] == shown, odd
host.plugins.pop("ops")

old_http = copy.deepcopy(OLD)
old_http["pages"][0]["widgets"].append({"type": "button", "x": 0, "y": 8, "w": 2, "h": 2, "label": "Who", "actions": [
    {"do": "http.request", "method": "get", "url": "https://user:pw@api.x/me?token=abc", "headers": '{"Authorization": "Bearer s3cret"}',
     "name": "user", "path": "data.id"},
    {"do": "flow.if", "conds": [{"path": "http.user.ok", "op": "==", "value": True}],
     "then": [{"do": "http.request", "method": "POST", "url": "https://api.x/users/{http.user.json.id}/ping"}]},
    {"do": "http.get_json", "name": "price", "url": "https://api.x/price", "path": "data.0.price", "off": True}]})
old_http["pages"][0]["widgets"].append({"type": "stat", "x": 2, "y": 8, "w": 2, "h": 2, "path": "http.user.value", "label": "{http.price} {http.user.status}"})
moved = deck.clean(copy.deepcopy(old_http))
who, stat = moved["pages"][0]["widgets"][-2:]
user, ping, price = moved["apis"]
assert (user["name"], user["method"], user["path"], user["manual"], user["enabled"], user["every"]) == ("user", "GET", "", True, True, 0)
assert ping["method"] == "POST" and ping["url"] == "https://api.x/users/{api.user.id}/ping" and ping["name"].startswith("request_")
assert price["path"] == "data.0.price" and price["method"] == "GET"
assert who["actions"][0] == {"do": "api.run", "source": "user"} and who["actions"][2] == {"do": "api.run", "source": "price", "off": True}
assert who["actions"][1]["conds"][0]["path"] == "api_status.user.ok" and who["actions"][1]["then"][0] == {"do": "api.run", "source": ping["name"]}
assert stat["path"] == "api.user.data.id" and stat["label"] == "{api.price} {api_status.user.status}"
assert deck.clean(copy.deepcopy(moved)) == moved, "a migrated deck stays as it is"
again = deck.clean({**copy.deepcopy(old_http), "apis": [{"id": "z", "name": "user", "url": "https://other.io"}]})
assert [a["name"] for a in again["apis"]][:2] == ["user", "user_2"] and again["pages"][0]["widgets"][-1]["path"] == "api.user_2.data.id"
shared = profiles.export(moved, host)
assert "s3cret" not in str(shared) and "token=abc" not in str(shared) and "pw@" not in str(shared)
assert {a["name"] for a in shared["apis"]} == {"user", ping["name"], "price"}, "requests run by keys travel with them"
legacy_http = copy.deepcopy(old_http)
legacy_http.pop("profiles", None)
target = deck.clean(copy.deepcopy(OLD))
target["apis"] = [{"id": "z", "name": "user", "url": "https://other.io"}]
profiles.apply(target, legacy_http, host)
deck.clean(target)
imported = {a["name"]: a for a in target["apis"][1:]}
assert set(imported) >= {"user_2", "price"} and all(a["enabled"] is False and a["review"] for a in imported.values())
assert target["pages"][-1]["widgets"][-2]["actions"][0]["source"] == "user_2"

legacy = copy.deepcopy(OLD)
legacy["automations"] = [{"id": "a", "name": "Night", "enabled": True, "trigger": {"kind": "start"}, "actions": [{"do": "windows.power"}]}]
assert profiles.preview(legacy, host)["legacy"]
target = deck.clean(copy.deepcopy(OLD))
profiles.apply(target, legacy, host)
auto = target["automations"][-1]
assert auto["enabled"] is False and auto["review"] and auto["actions"][0]["off"]

unsafe = [{"do": "mouse.click", "button": "left", "keys": "win+r"}, {"do": "mouse.click", "button": "left"}]
assert [profiles._review(a, {"mouse"}) for a in unsafe] == [True, False], "a click that holds keys waits for approval"

print("profile sharing: ok")

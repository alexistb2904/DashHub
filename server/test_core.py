import asyncio
import copy
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(HERE))

import aiohttp  # noqa: E402
from aiohttp import web  # noqa: E402
from aiohttp.test_utils import make_mocked_request  # noqa: E402

from dashhub import deck, profiles, starters, tiles  # noqa: E402
from dashhub.routes import editor as editor_routes, extensions, preferences  # noqa: E402
from dashhub.api import Plugin, action, field  # noqa: E402
from dashhub.host import Host  # noqa: E402
from dashhub.builtin.feeds import Feeds  # noqa: E402
from dashhub.builtin.flow import Flow  # noqa: E402
from dashhub.routes import base  # noqa: E402
from dashhub.focus import app_name  # noqa: E402
from dashhub.paths import write_json  # noqa: E402
from dashhub.routes.base import guard, lens  # noqa: E402

assert base._sse("state", {"\udcd1": ["Привет\udcd1"]}) == 'event: state\ndata: {"?": ["Привет?"]}\n\n'.encode(), "a broken name must not cut the stream"
with tempfile.TemporaryDirectory() as broken:
    write_json(Path(broken) / "deck.json", {"app": "Привет\udcd1"})
    assert json.loads((Path(broken) / "deck.json").read_text("utf-8")) == {"app": "Привет?"}, "nor stop a save"
assert app_name("Телегра\udcd1") == "телегра" and app_name("Телеграм.app") == "телеграм"

OLD = {
    "theme": {"accent": "#6b1a22"},
    "pages": [{"id": "p1", "name": "Home", "icon": "home", "cols": 8, "rows": 5, "widgets": [
        {"type": "button", "x": 0, "y": 0, "w": 2, "h": 2, "label": "Mic", "actions": [
            {"do": "flow.if", "path": "discord.mute", "op": "true", "then": [{"do": "discord.mute"}], "else": []}]},
    ]}],
}
cfg = deck.clean(copy.deepcopy(OLD))
assert cfg["profiles"] == [] and cfg["sequences"] == [] and cfg["automations"] == []
assert cfg["pages"][0]["widgets"][0]["id"] and cfg["pages"][0]["widgets"][0]["actions"][0]["then"] == [{"do": "discord.mute"}]
assert cfg["idle"] == {"seconds": 90, "level": 0.6, "wake_only": False}
assert cfg["sounds"] == {} and deck.clean(deck.empty())["sounds"] == {}, "sounds stay off until the owner picks one"
old_html = {"pages": [{"id": "p", "widgets": [{"type": "push.html", "mode": "url", "url": "https://example.com"},
                                              {"type": "push.html", "mode": "html", "html": "<b>hi</b>"}]}]}
web_page, own = deck.clean(old_html)["pages"][0]["widgets"]
assert web_page["type"] == "web" and web_page["url"] == "https://example.com" and "mode" not in web_page
assert own["type"] == "html" and own["html"] == "<b>hi</b>" and "mode" not in own

cfg["profiles"] = [{"name": "Stream", "pages": ["p1", "gone"], "apps": ["OBS64.exe", " "]}]
deck.clean(cfg)
assert cfg["profiles"][0]["pages"] == ["p1"] and cfg["profiles"][0]["apps"] == ["obs64.exe"] and cfg["profiles"][0]["id"]
assert cfg["profiles"][0]["trigger"] == "foreground"
assert cfg["profiles"][0]["anyFullscreen"] is False and cfg["profiles"][0]["exclude"] == []
assert not {"immersive", "bar", "side"} & cfg["profiles"][0].keys()
cfg["profiles"][0]["defaultPage"] = "p1"
assert deck.clean(cfg)["profiles"][0]["defaultPage"] == "p1"
cfg["profiles"][0]["defaultPage"] = "gone"
assert "defaultPage" not in deck.clean(cfg)["profiles"][0]
timed = deck.clean({**cfg, "profiles": [{"name": "Morning", "trigger": "hours", "from": "6:00", "to": "25:00", "days": [1, 9, 1, "x"]}]})["profiles"][0]
assert (timed["trigger"], timed["from"], timed["to"], timed["days"]) == ("hours", "06:00", "09:00", [1]), timed
assert "from" not in deck.clean({**cfg, "profiles": [{"name": "Old", "from": "06:00"}]})["profiles"][0], "only a timed profile keeps its hours"
playing = {"conds": [{"path": "spotify.playing", "op": "true"}, {"op": "true"}], "join": "or"}
stated = deck.clean({**cfg, "profiles": [{"name": "Music", "trigger": "state", "when": playing, "hold": 9999.4}, {"name": "Old", "when": playing, "hold": 5}]})["profiles"]
assert stated[0]["hold"] == 3600 and "hold" not in stated[1], stated
assert stated[0]["when"] == {"conds": [{"path": "spotify.playing", "op": "true"}], "join": "or"}, stated[0]
assert "when" not in stated[1], "only a state profile keeps its state"

looped = copy.deepcopy(cfg)
looped["sequences"] = [{"id": "a", "name": "A", "actions": [{"do": "flow.call", "sequence": "b"}]},
                       {"id": "b", "name": "B", "actions": [{"do": "flow.repeat", "actions": [{"do": "flow.call", "sequence": "a"}]}]}]
try:
    deck.clean(looped)
    raise AssertionError("cycle accepted")
except ValueError:
    pass
chained = copy.deepcopy(cfg)
chained["sequences"] = [{"id": "a", "name": "A", "actions": [{"do": "flow.call", "sequence": "b"}]}, {"id": "b", "name": "B", "actions": []}]
deck.clean(chained)


def fits(page):
    seen = set()
    for w in page["widgets"]:
        assert w["x"] >= 0 and w["y"] >= 0 and w["x"] + w["w"] <= page["cols"] * 2 and w["y"] + w["h"] <= page["rows"] * 2, w
        cells = {(x, y) for x in range(w["x"], w["x"] + w["w"]) for y in range(w["y"], w["y"] + w["h"])}
        assert not cells & seen, w
        seen |= cells


basic = {"media", "windows", "notifications", "battery"}
full = basic | {"agents", "discord", "sonar", "obs", "streamlabs", "twitch", "youtube", "homeassistant", "spotify", "weather", "hue"}
for enabled in (set(), {"discord"}, basic, full):
    cfg = deck.clean(starters.build(enabled, {
        "sonar": {"monitoring": {"master": {}, "game": {}, "chatRender": {}, "chatCapture": {}, "media": {"missing": True}}},
        "hue": {"names": {"light-1": "Desk light"}, "brightness": {"light-1": 0.5}},
    }, "record"))
    assert len(cfg["profiles"]) == 4
    assert cfg["defaultProfile"] == cfg["profiles"][-1]["id"]
    assert all(p["pages"] for p in cfg["profiles"])
    assert {"code.exe", "code", "visual studio code.app"} <= set(cfg["profiles"][1]["apps"])
    assert {"obs64.exe", "obs", "obs.app"} <= set(cfg["profiles"][2]["apps"])
    for page in cfg["pages"]:
        fits(page)
        assert page["widgets"]
        assert page.get("requires") is None or page["requires"] in enabled
        for w in tiles.of(page):
            assert "." not in w["type"] or w["type"].split(".")[0] in enabled
            assert not w.get("control") or w["control"].split(".")[0] in enabled
            assert all(a["do"].split(".")[0] in enabled for a in deck.walk(w.get("actions")))
            assert w.get("channel") != "media" or w.get("control") != "sonar.volume"
    types = {w["type"] for p in cfg["pages"] for w in tiles.of(p)}
    assert ("obs.monitor" in types) == ("obs" in enabled)
    assert ("agents.sessions" in types) == ("agents" in enabled)
    home = cfg["pages"][0]["widgets"]
    sound = next((w for w in home if w.get("control") == "windows.volume"), None)
    if "windows" in enabled:
        assert sound and sound["direction"] == "v" and sound["design"] == "rail" and sound["h"] > sound["w"]
        actions = {a["do"] for w in home for a in w.get("actions", [])}
        voice = {"discord.mute", "discord.deafen"} if "discord" in enabled else {"windows.mic_mute"}
        assert actions & {"discord.mute", "discord.deafen", "windows.mic_mute"} == voice
assert deck.empty()["pages"][0]["widgets"] == [] and deck.empty()["profiles"] == []

current = starters.build(
    basic | {"agents", "discord", "obs", "homeassistant", "weather"},
    {"obs": {"connected": True}, "battery": {"devices": {"fixture": {"name": "Battery fixture"}}}},
    apps=[{"name": "Steam", "path": "Steam.lnk", "process": "Steam.exe"},
          {"name": "IntelliJ IDEA", "path": "Idea.lnk", "process": "idea64.exe"},
          {"name": "Visual Studio Code", "path": "Editor.lnk", "process": "Code.exe"}],
)
assert [p["icon"] for p in current["pages"]] == ["home", "discord", "music", "terminal", "video", "timer", "monitor", "timer", "home"]
general, development, *_ = current["profiles"]
assert current["defaultProfile"] == general["id"]
assert general["pages"] == [current["pages"][i]["id"] for i in (0, 1, 2, 3, 8)]
assert development["pages"] == [current["pages"][3]["id"]]
home = current["pages"][0]["widgets"]
assert [(w["type"], w["x"], w["y"], w["w"], w["h"]) for w in home] == [
    ("clock", 0, 0, 6, 4), ("weather.now", 0, 4, 6, 2), ("stack", 6, 0, 10, 4), ("stack", 6, 4, 10, 2), ("stack", 0, 6, 5, 4), ("slider", 5, 6, 3, 4),
    ("button", 8, 6, 4, 2), ("button", 8, 8, 4, 2), ("button", 12, 6, 4, 2), ("button", 12, 8, 4, 2),
]
assert [[c["type"] for c in w["children"]] for w in home if w["type"] == "stack"] == [
    ["weather.hours", "rings", "media.player"], ["media.lyrics"], ["discord.voice", "battery.list", "rings"]]
assert all("showWhen" not in w["children"][-1] for w in (home[2], home[4])), "something is always there"
assert home[8]["actions"][0]["path"] == "Steam.lnk"
assert current["pages"][1]["widgets"][-2]["design"] == "rail"
editor = current["pages"][3]["widgets"][-2]
assert editor["label"] == "VSCode" and editor["actions"][0]["path"] == "Editor.lnk"

for connected in (False, True):
    cfg = starters.build({"obs", "streamlabs"}, {"obs": {"connected": connected}}, "stream")
    stream = cfg["profiles"][2]
    pages = [p for p in cfg["pages"] if p["id"] in stream["pages"]]
    assert [p["id"] for p in pages] == stream["pages"]
    assert pages[0].get("requires") == ("obs" if connected else None)

custom = {**copy.deepcopy(OLD), "theme": {"accent": "#005577"}, "sequences": [{"id": "keep"}],
          "automations": [{"id": "keep"}], "idle": {"seconds": 51}}
restored = starters.restore(custom, starters.build(basic, {}))
assert all(restored[key] == custom[key] for key in ("theme", "idle", "automations", "sequences"))
assert restored["pages"] != custom["pages"] and len(restored["profiles"]) == 4

assert deck.clean({**copy.deepcopy(OLD), "theme": {"accent": "#005577", "mode": "light"}})["theme"] == {"accent": "#005577", "mode": "light"}
assert deck.clean({**copy.deepcopy(OLD), "theme": {"accent": "#005577", "side": "top"}})["theme"]["side"] == "top"
assert "side" not in deck.clean({**copy.deepcopy(OLD), "theme": {"accent": "#005577", "side": "middle"}})["theme"]
assert deck.clean({**copy.deepcopy(OLD), "theme": {"accent": "#005577", "mode": "system"}})["theme"]["mode"] == "system"
auto = deck.clean({**copy.deepcopy(OLD), "theme": {"accent": "#005577", "mode": "hours", "from": "09:00", "to": "25:00"}})["theme"]
assert auto == {"accent": "#005577", "mode": "hours", "from": "09:00"}, "a time that is not one is dropped"
assert deck.clean({**copy.deepcopy(OLD), "theme": {"accent": "#005577", "mode": "sun"}})["theme"]["mode"] == "sun"
for mode in ("dark", "", None, 1):
    assert "mode" not in deck.clean({**copy.deepcopy(OLD), "theme": {"accent": "#005577", "mode": mode}})["theme"]


class Fake(Plugin):
    id = "ops"
    builtin = False

    @action("request", "x", fields=[field("url", "x"), field("headers", "x"), field("token", "x", kind="secret")])
    def request(self, **_):
        raise AssertionError("an import must never run an action")

    @action("type", "x", fields=[field("text", "x", kind="textarea"), field("speed", "x", kind="number"), field("mode", "x", kind="select")])
    def type(self, **_):
        raise AssertionError("an export must never type anything")

    @action("run", "x", fields=[field("cmd", "x", kind="textarea")])
    def run(self, **_):
        raise AssertionError("an export must never run a command")


class FakeHost:
    def __init__(self):
        self.plugins = {"ops": Fake(self, None)}
        for cls in (Flow, Feeds):
            plugin = cls(self, None)
            plugin.builtin = True
            self.plugins[cls.id] = plugin

    def enabled(self, plugin):
        return True

    def widget_meta(self, wtype):
        return None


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
# Automations travel with their profile.
packed = deck.clean({"pages": [{"id": "p1", "name": "Desk", "widgets": [
    {"id": "w1", "type": "timer", "x": 0, "y": 0, "w": 2, "h": 2},
    {"type": "button", "x": 2, "y": 0, "w": 2, "h": 2, "actions": [{"do": "flow.page", "page": "p1"}, {"do": "flow.automation", "automation": "quiet"}]}]}],
    "sequences": [{"id": "deep", "name": "Deep", "actions": [{"do": "flow.delay", "ms": 5}]}, {"id": "kept", "name": "Kept", "actions": []}],
    "automations": [
        {"id": "quiet", "name": "Quiet", "trigger": {"kind": "timer", "timer": "w1", "password": "DHCANARY_KEY"},
         "also": [{"kind": "when", "conds": [{"path": "timer.w1.ends", "op": "true"}, {"path": "system.focus", "op": "==", "value": "192.168.1.9"}]}],
         "tell": {"screens": True, "ips": [{"value": "192.168.1.20", "label": "Kitchen"}], "text": "DHCANARY_TEXT on 192.168.1.22"},
         "actions": [{"do": "flow.call", "sequence": "deep"}, {"do": "flow.profile_on", "profile": "pr"}, {"do": "flow.notify", "screens": ["192.168.1.21"]},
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
    call, switch, _, stop = quiet["actions"]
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


async def screens():
    settings = {"port": 4000, "pc_ip": "192.168.1.10", "hub_ip": "192.168.1.20", "others": "none", "casts": [{"ip": "192.168.1.20", "name": "", "show": ""}],
                "clients": [{"ip": "192.168.1.30", "can": "view"}, {"ip": "192.168.1.31", "can": "control"}]}
    middleware = guard(settings)
    app = web.Application()
    app["refused"] = {}

    async def ok(req):
        return web.Response(text=req["role"])

    def request(method, ip, path="/api/press/x"):
        transport = mock.Mock()
        transport.get_extra_info.side_effect = lambda key, default=None: (ip, 5000) if key == "peername" else default
        return make_mocked_request(method, path, headers={"Host": "192.168.1.10:4000"}, transport=transport, app=app)

    async def status(method, ip, path="/api/press/x"):
        try:
            return (await middleware(request(method, ip, path), ok)).text
        except web.HTTPForbidden:
            return 403

    assert await status("POST", "192.168.1.30") == 403
    assert await status("GET", "192.168.1.30", "/api/manifest") == "view"
    assert await status("POST", "192.168.1.31") == "control"
    assert await status("POST", "192.168.1.20") == "control"
    assert await status("POST", "192.168.1.31", "/api/admin/deck") == 403
    assert await status("POST", "192.168.1.31", "/api/admin/app-icon") == 403
    assert await status("GET", "192.168.1.99", "/") == 403
    assert await status("GET", "8.8.8.8", "/") == 403
    settings["clients"].append({"ip": "tablet.lan", "can": "control"})
    settings["_named"] = {"192.168.1.99": "tablet.lan"}
    assert await status("POST", "192.168.1.99") == "control"
    del settings["clients"][-1], settings["_named"]
    assert await status("GET", "192.168.1.99", "/sounds/chime.wav") == "none"
    assert await status("GET", "8.8.8.8", "/sounds/chime.wav") == 403
    assert await status("POST", "192.168.1.99", "/sounds/chime.wav") == 403
    for path in ("/manifest.webmanifest", "/app-icons/icon-192.png", "/sw.js", "/offline.html"):
        assert await status("GET", "192.168.1.30", path) == "view"
        assert await status("GET", "192.168.1.99", path) == 403 and await status("GET", "8.8.8.8", path) == 403


asyncio.run(screens())

lens_settings = {"others": "view", "casts": [{"ip": "192.168.1.20", "name": "", "show": ""}, {"ip": "192.168.1.21", "name": "", "show": "", "commands": False}],
                 "clients": [{"ip": "192.168.1.30", "can": "view"}, {"ip": "192.168.1.31", "can": "control", "commands": True},
                             {"ip": "192.168.1.32", "can": "view", "commands": False}, {"ip": "192.168.1.33", "can": "control", "commands": False}]}
assert lens(lens_settings, "127.0.0.1") == ("admin", True)
assert lens(lens_settings, "192.168.1.20") == ("control", True) and lens(lens_settings, "192.168.1.21") == ("control", False)
assert lens(lens_settings, "192.168.1.30") == ("view", True) and lens(lens_settings, "192.168.1.31") == ("control", True)
assert lens(lens_settings, "192.168.1.32") == ("view", False) and lens(lens_settings, "192.168.1.33") == ("control", False)
assert lens(lens_settings, "192.168.1.99") == ("view", False), "a device the owner never added gets no commands"
assert lens({**lens_settings, "others": "control"}, "192.168.1.99") == ("view", False)
assert lens({**lens_settings, "others": "none"}, "192.168.1.99") == ("none", False)


for good in ("192.168.1.20", "tablet", "tablet.lan", "nest-hub.home.arpa"):
    assert base.device_address(good), good
for bad in ("", "127.0.0.1", "0.0.0.0", "localhost", "192.168.1.300", "1.2.3", "-tablet", "tablet..lan", "tab let", "::1"):
    assert not base.device_address(bad), bad


class Concealing(Plugin):
    id = "agents"

    def redact(self, key, value):
        return {k: v for k, v in value.items() if k != "private"}

    def hide_commands(self, key, value):
        return {**value, "cmd": ""}


stage = SimpleNamespace(plugins={"agents": Concealing(None, None)})
data = {"agents": {"cmd": "DHCANARY_STATE", "private": 1}, "other": {"x": 1}, "gone": None}
assert Host.visible(stage, data, "admin", False) is data and Host.visible(stage, data, "control", True) is data
assert Host.visible(stage, data, "control", False)["agents"] == {"cmd": "", "private": 1}
assert Host.visible(stage, data, "view", True)["agents"] == {"cmd": "DHCANARY_STATE"}
assert Host.visible(stage, data, "view", False)["agents"] == {"cmd": ""} and Host.visible(stage, data, "view", False)["other"] == {"x": 1}
banner = {"title": "t", "body": "proj: DHCANARY_BANNER", "safe": "proj"}
assert Host.notice(banner, True) == {"title": "t", "body": "proj: DHCANARY_BANNER"} and Host.notice(banner, False) == {"title": "t", "body": "proj"}
assert Host.notice({"title": "t", "body": "b"}, False) == {"title": "t", "body": "b"} and "safe" in banner, "a banner is never changed in place"

from dashhub.cast import APP_BACKDROP, DASHCAST_ID, CastKeeper, Unreachable, cast_url, shown  # noqa: E402

assert shown({"profile": "p1"}) == "profile:p1" and shown({"pages": "a,b"}) == "pages:a,b" and shown({}) == ""


def keeper_on(app, page=None, show="", patient=False):
    dev = mock.Mock()
    dev.status = mock.Mock(app_id=app, display_name="Spotify")
    k = CastKeeper("192.168.1.20", "http://pc/", show, patient, lambda ip: page)
    k.loaded_at = 0
    k._device = lambda: dev
    k._load = mock.Mock()
    return k


k = keeper_on("SPOTIFY")
assert k.cast() and k._load.called and k.phase == "showing", "by default DashHub takes the screen back"
k = keeper_on("SPOTIFY", patient=True)
assert k.cast() and not k._load.called and k.phase == "waiting" and k.busy == "Spotify" and k.reason == "busy"
assert k.cast(force=True) and k._load.call_args.kwargs == {"quit_first": False}, "Cast again always switches"
k = keeper_on(APP_BACKDROP, patient=True)
assert k.cast() and k._load.called, "a free Hub gets the page even when patient"
k = keeper_on(DASHCAST_ID, page="profile:p1", show="profile:p1")
assert k.cast(force=True) and not k._load.called and k.reason is None, "a working DashHub page is left alone"
k = keeper_on(DASHCAST_ID, page="profile:old", show="profile:p1")
assert k.cast() and k._load.call_args.kwargs == {"quit_first": False} and k.reason == "wrong"
k = keeper_on(DASHCAST_ID, page=None)
k.loaded_at = time.time()
assert k.cast() and not k._load.called and k.reason == "loading", "a page just loaded gets time to connect"
k = keeper_on(DASHCAST_ID)
k._device = mock.Mock(side_effect=Unreachable("x"))
assert not k.cast() and k.reason == "unreachable" and k.phase == "failed"
k = keeper_on(DASHCAST_ID)
assert not k.lost(False), "a screen just started gets time to connect"
k.sure_at = time.time() - 80
assert k.lost(False), "a screen nobody confirmed for over a minute counts as not connected"
assert not k.lost(True) and not k.lost(False), "a confirmed page resets the doubt"
k.sure_at = 0
assert k.recast() and not k.lost(False), "taking the screen back starts a new wait"

k = keeper_on(DASHCAST_ID, page="")
k.auto = False
dev = k._device()
assert k.uncast() and dev.quit_app.called and k.phase == "idle" and not k.leaving
assert k.cast() and k.cast(force=True) and not k._load.called and k.phase == "idle", "a check that was already waiting never relights a stopped screen"
k.auto = True
dev.quit_app.reset_mock()
assert k.uncast() and not dev.quit_app.called, "started again before the stop had its turn"
k = keeper_on("SPOTIFY")
k.auto = False
assert k.uncast() and not k._device().quit_app.called, "another app on the screen is left alone"
k = keeper_on(DASHCAST_ID)
k.auto, there = False, k._device
k._device = mock.Mock(side_effect=Unreachable("x"))
assert not k.uncast() and k.leaving and k.phase == "idle" and k.last_error is None, "off or out of reach: stopped all the same"
k._device, k.wake = there, mock.Mock(wait=lambda _: setattr(k, "stopped", True))
with mock.patch("dashhub.cast.time.sleep"):
    k._loop()
assert there().quit_app.called and not k.leaving and not k._load.called, "the page left behind goes when the device is back"
k = CastKeeper("192.168.1.20", "http://pc/", paused=True)
k._device, k.wake = mock.Mock(), mock.Mock(wait=lambda _: setattr(k, "stopped", True))
with mock.patch("dashhub.cast.time.sleep"):
    k.force_first = True
    k._loop()
assert not k._device.called and not k.snapshot()["auto"], "a stopped screen stays stopped after a restart, even when the address of DashHub changed"

assert cast_url("http://pc:4000/", "") == "http://pc:4000/"
assert cast_url("http://pc:4000/", "pages:ab12,cd34") == "http://pc:4000/?pages=ab12,cd34"
assert cast_url("http://pc:4000/", "profile:p1") == "http://pc:4000/?profile=p1"
assert cast_url("http://pc:4000/", "other:x") == "http://pc:4000/"
errors = []
casts = preferences._casts([{"ip": "192.168.1.20", "show": "profile:p1"}, {"ip": "192.168.1.20", "name": "Hub", "show": "<script>"},
                        {"ip": "192.168.1.21", "show": "pages:a,b"}, {"ip": "no pe"}], errors)
assert casts == [{"ip": "192.168.1.20", "name": "Hub", "show": "", "patient": False, "commands": True},
                 {"ip": "192.168.1.21", "name": "", "show": "pages:a,b", "patient": False, "commands": True}]
assert len(errors) == 1


async def program_icon():
    png = b"\x89PNG\r\n\x1a\n" + b"icon fixture"
    with tempfile.TemporaryDirectory() as folder, mock.patch.object(editor_routes, "ICONS", Path(folder)):
        with mock.patch.object(editor_routes, "app_icon", return_value=png):
            preview = await editor_routes.app_icon_route(make_mocked_request("GET", "/api/admin/app-icon"))
            assert preview.content_type == "image/png" and preview.body == png
            assert not list(Path(folder).iterdir())
            request = make_mocked_request("POST", "/api/admin/app-icon?name=Visual%20Studio%20Code")
            saved = json.loads((await editor_routes.app_icon_route(request)).body)["name"]
            assert saved.startswith("Visual_Studio_Code-") and saved.endswith(".png")
            assert (Path(folder) / saved).read_bytes() == png
            assert json.loads((await editor_routes.app_icon_route(request)).body)["name"] == saved
            assert len(list(Path(folder).iterdir())) == 1
        with mock.patch.object(editor_routes, "app_icon", return_value=None):
            try:
                await editor_routes.app_icon_route(request)
                raise AssertionError("saved a missing icon")
            except web.HTTPNotFound:
                pass
        side = lambda n: b"\x89PNG\r\n\x1a\n" + b"\0\0\0\rIHDR" + n.to_bytes(4, "big") * 2 + b"rest"
        old, other, mine = (Path(folder) / n for n in ("Zed-0123456789abcdef.png", "Gone-0123456789abcdef.png", "Zed.png"))
        for file in (old, other, mine):
            file.write_bytes(side(32))
        with mock.patch.object(editor_routes, "app_icon", return_value=side(192)):
            await editor_routes.sharpen_icons({"apps": [{"name": "Zed", "path": "Zed.lnk", "process": "Zed.exe"}]})
        assert [f.read_bytes() for f in (old, other, mine)] == [side(192), side(32), side(32)], "only the icon of a program that is still here changes"


asyncio.run(program_icon())


class Secretive(Plugin):
    id = "agents"

    def redact(self, key, value):
        return {"hidden": True}


fake = Host.__new__(Host)
fake.plugins = {"agents": Secretive(None, None)}
state = {"agents_approvals": {"r": {"detail": "rm -rf /"}}, "media": {"title": "x"}, "vars": {}}
assert fake.visible(state, "view") == {"agents_approvals": {"hidden": True}, "media": {"title": "x"}, "vars": {}}
assert fake.visible(state, "control") is state


def status_of(value):
    def status():
        if isinstance(value, Exception):
            raise value
        return value
    return Host._status(SimpleNamespace(enabled=lambda _: True, running={"x"}), SimpleNamespace(id="x", status=status))


no_status = {"status": None, "status_level": None, "status_field": None}
assert status_of("Ready") == {**no_status, "status": "Ready"}
assert status_of(("error", "Wrong password", "password")) == {"status": "Wrong password", "status_level": "error", "status_field": "password"}
assert status_of(["warn", "Connecting"]) == {**no_status, "status": "Connecting", "status_level": "warn"}
assert status_of(("<b>", "text", {"x": 1})) == {**no_status, "status": "text"}, "an unknown level or setting is dropped"
for bad in ((), ("warn",), ("warn", None), ("error", {"html": "<img>"}), {"a": 1}, 7, None):
    assert status_of(bad) == no_status, bad
assert status_of(RuntimeError("boom")) == {**no_status, "status": "boom", "status_level": "error"}, "a status that raises is that extension's error"
asleep = SimpleNamespace(id="x", status=lambda: (_ for _ in ()).throw(AttributeError("problems")))
assert Host._status(SimpleNamespace(enabled=lambda _: True, running=set()), asleep) == no_status, "an asleep extension that never started shows no error"

from dashhub.host import Host as RealHost  # noqa: E402
from dashhub.paths import raw_settings  # noqa: E402

real = RealHost({"disabled": ["weather"], "opted": []})
real.discover()
quiet = [p.id for p in real.plugins.values() if p.opt_in]
assert {"hue", "elgato", "twitch", "youtube", "spotify", "homeassistant", "obs", "streamlabs"} <= set(quiet), quiet
assert not any(real.enabled(real.plugins[i]) for i in quiet)
assert real.enabled(real.plugins["media"]) == (sys.platform != "darwin")
assert real.enabled(real.plugins["calendar"]) and real.enabled(real.plugins["websites"]), "on from the start"
assert not real.enabled(real.plugins["weather"]) and real.enabled(real.plugins["flow"])
for p in real.plugins.values():
    shadowed = [a for a in ("id", "name", "icon", "description", "category", "presets", "settings", "widgets", "extends", "credits") if callable(getattr(p, a))]
    assert not shadowed, (p.id, shadowed)
    defaults = {w["type"]: {"w": w["w"], "h": w["h"], **{f["key"]: f["default"] for f in w.get("fields", []) if "default" in f}}
                for w in p.widgets}
    acts = {f"{p.id}.{k}": {f["key"]: f["default"] for f in m["fields"] if "default" in f} for k, (m, _) in p.declared("action").items()}
    seen = {}
    for x in RealHost._presets(p):
        if x.get("hidden"):
            continue
        widget = {k: v for k, v in x["widget"].items() if k not in ("label", "icon", "iconOn")}
        if widget["type"] in defaults:
            assert any(defaults[widget["type"]].get(k) != v for k, v in widget.items() if k != "type"), (p.id, x["label"], "repeats its widget")
        widget["actions"] = [{**acts.get(a["do"], {}), **a} for a in widget.get("actions", [])]
        same = seen.setdefault(json.dumps(widget, sort_keys=True), x["label"])
        assert same == x["label"], (p.id, x["label"], "repeats", same)
real.opted.add("hue")
assert real.enabled(real.plugins["hue"]) and not real.enabled(real.plugins["elgato"])
later = RealHost({"disabled": ["weather"], "opted": []})
later.enable_on_start("elgato")
later.enable_on_start("weather")
assert later.enabled(real.plugins["elgato"]) and later.enabled(real.plugins["weather"])
assert "elgato" in raw_settings()["opted"] and "weather" not in raw_settings()["disabled"]


async def store_install():
    import io
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("ticker-v1/plugin.py", "x = 1")
        z.writestr("ticker-v1/dashhub.json", json.dumps({"id": "ticker"}))
    app = web.Application()
    app["host"] = RealHost({"disabled": ["ticker"], "opted": []})
    body = mock.AsyncMock(return_value={"slug": "ticker", "tag": "v1.0.0"})
    download = mock.AsyncMock(return_value=buffer.getvalue())
    with mock.patch.object(extensions, "_download", download), mock.patch("aiohttp.web_request.BaseRequest.json", body):
        await extensions.market_install(make_mocked_request("POST", "/api/admin/market/install", app=app))
        assert "ticker" in raw_settings()["opted"] and "ticker" not in raw_settings()["disabled"]
        app["host"].opted.discard("ticker")
        app["host"].disabled.add("ticker")
        await extensions.market_install(make_mocked_request("POST", "/api/admin/market/install", app=app))
        assert "ticker" in app["host"].disabled, "an update keeps an extension the owner turned off"

asyncio.run(store_install())


async def store_swap():
    import io
    import zipfile

    def pack(version, broken=False):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as z:
            z.writestr("swapper/dashhub.json", json.dumps({"id": "swapper"}))
            z.writestr("swapper/helper.py", f"VERSION = {version}")
            z.writestr("swapper/locales/en.json", json.dumps({"swapper.name": f"Swapper {version}"}))
            z.writestr("swapper/widget.js", "")
            z.writestr("swapper/plugin.py", "raise RuntimeError('broken')" if broken else """
from dashhub.api import Plugin
from . import helper
class Swapper(Plugin):
    id, name = "swapper", "swapper.name"
    async def start(self): self.publish(helper.VERSION)
    async def stop(self): self.host.stopped.append(helper.VERSION)
""")
        return buffer.getvalue()

    app = web.Application()
    host = app["host"] = RealHost({"disabled": [], "opted": []})
    host.stopped = []

    async def install(version, **kind):
        body = mock.AsyncMock(return_value={"slug": "swapper", "tag": f"v{version}"})
        with mock.patch.object(extensions, "_download", mock.AsyncMock(return_value=pack(version, **kind))), mock.patch("aiohttp.web_request.BaseRequest.json", body):
            return json.loads((await extensions.market_install(make_mocked_request("POST", "/api/admin/market/install", app=app))).body)

    def entry():
        return next(p for p in host.manifest(True)["plugins"] if p["id"] == "swapper")

    assert await install(1) == {"ok": True, "restart": False} and host.state["swapper"] == 1, "a new extension runs at once"
    first = entry()
    await asyncio.sleep(0.01)
    assert await install(2) == {"ok": True, "restart": False}
    second = entry()
    assert host.state["swapper"] == 2 and host.stopped == [1], "the old code is stopped and its modules are read again"
    assert (second["name"], second["version"]) == ("Swapper 2", "v2") and second["script"] != first["script"], "pages fetch the new widget code"
    with mock.patch.object(extensions.market, "install", side_effect=OSError("disk full")):
        try:
            await install(3)
        except Exception as e:
            raise AssertionError("a failed write is an answer") from e
    assert host.state["swapper"] == 2 and entry()["enabled"], "a failed write leaves the installed version running"
    assert (await install(4, broken=True))["restart"] and "broken" in entry()["load_error"] and "swapper" not in host.state
    assert not (await install(5))["restart"] and host.state["swapper"] == 5 and "load_error" not in entry(), "the next version repairs it"
    await host.remove_extension("swapper")

asyncio.run(store_swap())


async def extension_check():
    class Res:
        async def __aenter__(self): return self
        async def __aexit__(self, *_): pass
        def raise_for_status(self): pass
        async def json(self): return {"updates": [{"slug": "clock", "to": {"tag": "v2"}}, {"slug": "elsewhere", "to": {"tag": "v9"}}]}

    host = mock.Mock(state={"extension_updates": [{"slug": "ticker", "to": {"tag": "v3"}}, {"slug": "gone", "to": {"tag": "v1"}}]})
    host.set_state = lambda key, value: host.state.__setitem__(key, value)
    host.http.get = mock.Mock(return_value=Res())
    app = {"host": host, "updates": mock.Mock(snapshot=lambda: {"current": "1.0.0"})}
    with mock.patch.object(extensions.market, "installed_tags", lambda: {"ticker": "v1", "clock": "v1"}):
        assert await extensions._check_extension_updates(app, "clock") == [{"slug": "clock", "to": {"tag": "v2"}}]
        assert "have=clock@v1" in str(host.http.get.call_args[0][0])
        assert [u["slug"] for u in host.state["extension_updates"]] == ["ticker", "clock"], "one check keeps the others, drops removed ones"
        assert await extensions._check_extension_updates(app, "nope") == [] and host.http.get.call_count == 1

asyncio.run(extension_check())


async def share_check():
    answer = {"updates": [], "shares": [
        {"slug": "sun-clock-4821", "kind": "widget", "title": "Sun clock", "from": 2, "to": 3, "changes": "Bigger digits"},
        {"slug": "night-owl-7341", "kind": "theme", "title": "Night owl", "from": 1, "to": 5},
        {"slug": "stranger-9157", "kind": "widget", "to": 9}, {"slug": "sun-clock-4821", "kind": "widget", "to": "4"}]}

    class Res:
        async def __aenter__(self): return self
        async def __aexit__(self, *_): pass
        def raise_for_status(self): pass
        async def json(self): return answer

    cfg = {"pages": [{"widgets": [
        {"id": "w-sun-old", "type": "clock", "share": {"slug": "sun-clock-4821", "revision": 2}},
        {"id": "stack-1", "type": "stack", "children": [{"id": "w-sun-new", "type": "clock", "share": {"slug": "sun-clock-4821", "revision": 3}}]},
        {"id": "w-forged", "type": "clock", "share": {"slug": "../admin", "revision": 1}},
        {"id": "w-mine", "type": "clock"}]}],
        "themes": [{"id": "owl", "name": "Owl", "share": {"slug": "night-owl-7341", "revision": 1}}, {"id": "plain", "share": {"slug": "x", "revision": True}}]}
    host = mock.Mock(state={}, deck=cfg)
    host.set_state = lambda key, value: host.state.__setitem__(key, value)
    host.http.get = mock.Mock(return_value=Res())
    app = {"host": host, "updates": mock.Mock(snapshot=lambda: {"current": "1.0.0"})}
    with mock.patch.object(extensions.market, "installed_tags", lambda: {}):
        await extensions._check_extension_updates(app)
        query = host.http.get.call_args[0][0].query
        assert query["shares"] == "sun-clock-4821@2,night-owl-7341@1" and "have" not in query, "one request, lowest revision per share, forged origins left out"
        found = {u["slug"]: u["targets"] for u in host.state["share_updates"]}
        assert found == {"sun-clock-4821": ["w-sun-old"], "night-owl-7341": ["owl"]}, "only what is older than the new revision is a target"
        cfg["pages"][0]["widgets"][0]["share"]["revision"] = 3
        assert [u["slug"] for u in extensions.market.share_updates(cfg, host.state["share_updates"])] == ["night-owl-7341"], "an entry goes once its targets are updated"
        await extensions._check_extension_updates(app, "clock")
        assert host.http.get.call_count == 1, "a check of one extension leaves the shares alone"

asyncio.run(share_check())


async def shared_themes():
    class Res:
        async def __aenter__(self): return self
        async def __aexit__(self, *_): pass
        def raise_for_status(self): pass
        async def json(self): return {"items": [{"slug": "night-owl-7341", "title": "Night owl"}, "junk", {"title": "no slug"}]}

    host = mock.Mock()
    host.http.get = mock.Mock(return_value=Res())
    app = web.Application()
    app["host"] = host
    for _ in range(2):
        res = await extensions.share_list(make_mocked_request("GET", "/api/admin/shares?kind=theme", app=app))
        assert [i["slug"] for i in json.loads(res.body)["items"]] == ["night-owl-7341"]
    assert host.http.get.call_count == 1, "the list is cached"
    for bad in ("?kind=extension", ""):
        try:
            await extensions.share_list(make_mocked_request("GET", f"/api/admin/shares{bad}", app=app))
            raise AssertionError(bad)
        except web.HTTPBadRequest:
            pass
    class Down(Res):
        def raise_for_status(self): raise aiohttp.ClientResponseError(None, (), status=502)

    host.http.get = mock.Mock(return_value=Down())
    for route, path in ((extensions.share_list, "/api/admin/shares?kind=widget"), (extensions.market_list, "/api/admin/market")):
        res = await route(make_mocked_request("GET", path, app=app))
        assert res.status == 200 and json.loads(res.body)["offline"] is True, "a market that is down or redeploying reads as offline, never as an error"
    for slug in ("../admin", "UPPER", "a" * 65):
        try:
            await extensions.share_get(make_mocked_request("GET", "/api/admin/shares/x", app=app, match_info={"slug": slug}))
            raise AssertionError(slug)
        except web.HTTPNotFound:
            pass

    class Detail(Res):
        def __init__(self, url): self.url = str(url)
        async def json(self): return {"data": "bare"} if self.url.endswith("/download") else {"slug": "night-owl-7341", "revision": 4, "data": {"dashhub_theme": 1, "name": "Owl"}}

    host.http.get = mock.Mock(side_effect=Detail)
    res = await extensions.share_get(make_mocked_request("GET", "/api/admin/shares/night-owl-7341", app=app, match_info={"slug": "night-owl-7341"}))
    assert json.loads(res.body) == {"dashhub_theme": 1, "name": "Owl"} and res.headers["X-Share-Revision"] == "4", "the data comes with the revision it was taken at"
    assert [str(c[0][0]).rsplit("/", 1)[1] for c in host.http.get.call_args_list] == ["night-owl-7341", "download"], "the download is still counted"
    app["market_cache"].clear()
    host.http.get.reset_mock()
    await extensions.share_get(make_mocked_request("GET", "/api/admin/shares/night-owl-7341?preview=1", app=app, match_info={"slug": "night-owl-7341"}))
    assert host.http.get.call_count == 1, "a card drawn in the store is not a download"
    host.http.get = mock.Mock(return_value=Res())
    for query in ("", "&sort=popular", "&sort=odd"):
        await extensions.share_list(make_mocked_request("GET", f"/api/admin/shares?kind=widget{query}", app=app))
    assert [c[0][0].query["sort"] for c in host.http.get.call_args_list] == ["new", "popular"], "the newest first unless asked"

    class Page(Res):
        async def json(self): return {"items": [{"slug": "night-owl-7341"}], "next": 3}

    host.http.get = mock.Mock(return_value=Page())
    ask = lambda query: extensions.share_list(make_mocked_request("GET", f"/api/admin/shares?kind=widget{query}", app=app))
    for query, sent in (("&page=2&q=night%20owl", {"page": "2", "q": "night owl"}), ("&page=0&q=%20", {}), ("&page=-1&q=" + "a" * 90, {"q": "a" * 80})):
        app["market_cache"].clear()
        assert json.loads((await ask(query)).body)["next"] == 3
        assert dict(host.http.get.call_args[0][0].query) == {"kind": "widget", "sort": "new", **sent}, query
    app["market_cache"]["other"] = (time.monotonic(), {})
    host.http.get.reset_mock()
    await ask("&page=1")
    await ask("&page=1")
    await ask("&page=1&fresh=1")
    assert host.http.get.call_count == 2 and "fresh" not in host.http.get.call_args[0][0].query, "a refresh asks the market again"
    assert "other" in app["market_cache"], "a refresh of the shares leaves the rest of the cache"

asyncio.run(shared_themes())


async def notification_tap():
    from aiohttp.test_utils import TestClient, TestServer

    from dashhub import web as hub

    ran = []

    async def run(actions):
        ran.append(actions)
        return {"client": [], "errors": []}

    app = web.Application()
    app.add_routes(hub.routes)
    app["host"] = SimpleNamespace(taps={"x17.5": [{"do": "notifications.open_app", "id": "7"}]}, deck={"pages": []}, run=run,
                                  deck_for=lambda device: {"pages": []})
    async with TestClient(TestServer(app)) as client:
        assert (await client.post("/api/tap/x17.5")).status == 200
        assert ran == [[{"do": "notifications.open_app", "id": "7"}]]
        assert (await client.post("/api/tap/nothing")).status == 404 and len(ran) == 1


asyncio.run(notification_tap())


async def web_app_manifest():
    from aiohttp.test_utils import TestClient, TestServer

    from dashhub import web as hub

    app = web.Application()
    app.add_routes(hub.routes)
    async with TestClient(TestServer(app)) as client:
        resp = await client.get("/manifest.webmanifest")
        assert resp.status == 200 and resp.content_type == "application/manifest+json"
        plain = await resp.json(content_type=None)
        assert plain["start_url"] == plain["id"] == "/" and plain["scope"] == "/" and plain["display"] == "fullscreen"
        assert plain["theme_color"] == plain["background_color"] == "#08070d"
        assert {i["purpose"] for i in plain["icons"]} == {"any", "maskable"} and all(i["src"].startswith("/app-icons/") for i in plain["icons"])
        pinned = await (await client.get("/manifest.webmanifest", params={"pages": "a,b", "x": "javascript:1"})).json(content_type=None)
        assert pinned["start_url"] == pinned["id"] == "/?pages=a,b"
        profile = await (await client.get("/manifest.webmanifest", params={"profile": "p1&x=<y>"})).json(content_type=None)
        assert profile["start_url"] == "/?profile=p1%26x%3D%3Cy%3E"


asyncio.run(web_app_manifest())


async def sounds():
    import io
    import wave

    from dashhub.builtin.sound import SOUNDS, wav

    for name in SOUNDS:
        with wave.open(io.BytesIO(wav(name))) as w:
            assert w.getframerate() == 32000 and 0.2 * 32000 < w.getnframes() < 4 * 32000, name
    real.settings["hub_url"] = "http://192.168.1.10:4000/"
    hub, other = asyncio.Queue(), asyncio.Queue()
    hub.ip, other.ip = "192.168.1.20", "192.168.1.30"
    real.clients |= {hub, other}
    played = []

    class Speakers(Plugin):
        id = "speakers"

        def speakers(self):
            return [{"value": "mini", "label": "Kitchen"}]

        async def play_sound(self, speaker, url):
            played.append((speaker, url))

    real._add(Speakers, None)
    was = real.settings.get("casts"), real.settings.get("clients")
    real.settings.update(casts=[{"ip": "192.168.1.40", "name": "Nest Hub"}], clients=[])
    assert real.screen_addresses() == {"192.168.1.20", "192.168.1.30", "192.168.1.40"}
    assert [(c["value"], c["label"]) for c in real.speaker_choices(real.screen_addresses())] == [
        ("screens", "Every screen"), ("screen:192.168.1.20", "192.168.1.20"), ("screen:192.168.1.30", "192.168.1.30"),
        ("screen:192.168.1.40", "192.168.1.40 (Nest Hub)"), ("speakers:mini", "Kitchen")]
    real.settings.update(casts=was[0] or [], clients=was[1] or [])
    play = real.plugins["sound"].play
    await play("screens", "ding")
    assert hub.get_nowait() == other.get_nowait() == ("sound", {"url": "/sounds/ding.wav"})
    await play("screen:192.168.1.20", "url", " https://x.test/a.mp3 ")
    assert hub.get_nowait() == ("sound", {"url": "https://x.test/a.mp3"}) and other.empty()
    await play("speakers:mini", "beep")
    assert played == [("mini", "http://192.168.1.10:4000/sounds/beep.wav")]
    for bad in (("screens", "url", "file:///etc/passwd"), ("screens", "nope"), ("gone:x", "ding"), ("speakers:", "ding")):
        try:
            await play(*bad)
            raise AssertionError(f"accepted {bad}")
        except ValueError:
            pass
    meta, fn = real.plugins["sound"].declared("action")["play"]
    real.actions["sound.play"] = (meta, fn)
    real.deck = deck.clean({**real.deck, "sounds": {"notify": "pop", "attention": "question", "done": "none", "where": "screen:192.168.1.30",
                                                   "bogus": "x", "error": 3}})
    assert real.deck["sounds"] == {"notify": "pop", "attention": "question", "done": "none", "where": "screen:192.168.1.30"}
    for kind, heard in ((None, "pop"), ("attention", "question"), ("error", "pop"), ("where", "pop"), ("done", None)):
        real.notify("Test", "hello", kind=kind)
        await asyncio.gather(*real.chimes)
        got = [q for q in (other.get_nowait() for _ in range(other.qsize())) if q[0] == "sound"]
        assert got == ([("sound", {"url": f"/sounds/{heard}.wav"})] if heard else []), (kind, got)
        assert not any(e == "sound" for e, _ in (hub.get_nowait() for _ in range(hub.qsize())))
    real.clients -= {hub, other}
    del real.plugins["speakers"]


asyncio.run(sounds())

if system_audio := real.plugins.get("windows"):
    meta, mute_mic = system_audio.declared("action")["mic_mute"]
    assert meta["active"] == "windows.mic_muted"
    mock_endpoint = mock.Mock if os.name == "nt" else mock.AsyncMock
    with mock.patch(f"{type(system_audio).__module__}.master_volume", mock_endpoint(return_value=(0.5, False))) as level:
        asyncio.run(mute_mic())
        assert level.call_args_list == [mock.call(microphone=True), mock.call(mute=True, microphone=True)]

real.actions.update({"spotify.like": None, "media.toggle": None, "googlehome.ask": None, "googlehome.device": None, "template.toggle": None,
                     "template.add": None})
media_player, spotify_player = {"type": "media.player"}, {"type": "spotify.player"}
assert real.widget_may(media_player, "media.toggle") and real.widget_may(media_player, "spotify.like")
assert real.widget_may(spotify_player, "spotify.like") and not real.widget_may(spotify_player, "media.toggle")
assert real.widget_may({"type": "googlehome.device"}, "googlehome.device") and not real.widget_may({"type": "googlehome.device"}, "googlehome.ask")
assert real.widget_may({"type": "googlehome.assistant"}, "googlehome.ask")
real.actions.update({"homeassistant.service": None, "homeassistant.area_lights": None})
assert real.widget_may({"type": "homeassistant.room"}, "homeassistant.area_lights")
assert not real.widget_may({"type": "homeassistant.room"}, "homeassistant.service"), "a card never calls an arbitrary Home Assistant service"
assert not real.widget_may({"type": "googlehome.assistant", "review": True}, "googlehome.ask"), "an imported widget waits for approval"
for p in real.plugins.values():
    for w in p.widgets:
        assert all(do.startswith(f"{p.id}.") for do in w.get("may", [])), (w["type"], w.get("may"))

seen = []
real.notify_sink = seen.append
media = real.plugins["media"]
for n in range(32):
    media.record("star", f"Event {n}", "body", banner=n == 31)
feed = real.state["media_feed"]
assert len(feed) == 30 and feed[-1]["title"] == "Event 31" and feed[0]["title"] == "Event 2" and feed[-1]["icon"] == "star"
assert [item["title"] for item in seen] == ["Event 31"]
media.notify("Tap", page="p2", actions=[{"do": "media.toggle"}])
tapped = seen[-1]
assert tapped["page"] == "p2" and tapped["tap"] and real.taps[tapped["id"]] == [{"do": "media.toggle"}] and "open" not in tapped

from dashhub import i18n  # noqa: E402

assert i18n.t("shared.player_pause", media.folder / "locales") == "Pause" and i18n.t("shared.player_pause") == "shared.player_pause"
assert "shared.player_pause" in i18n.catalog(i18n.SHARED)

from dashhub.automations import Automations  # noqa: E402


class FakeHost:
    def __init__(self):
        self.state, self.deck, self.ran = {"system": {"cpu": 10}, "media": {"title": "A"}}, {"automations": []}, []

        self.pressed = []

    def shortcuts(self):
        return self.pressed

    async def run(self, actions):
        self.ran.append(actions[0]["do"])
        return {"client": [], "errors": []}


async def engine():
    fake = FakeHost()
    autos = Automations(fake)
    now = __import__("datetime").datetime(2026, 12, 5, 12, 0)
    hot = {"id": "hot", "enabled": True, "trigger": {"kind": "when", "conds": [{"path": "system.cpu", "op": ">", "value": "90"}], "hold": 5},
           "actions": [{"do": "hot"}]}
    song = {"id": "song", "enabled": True, "trigger": {"kind": "change", "path": "media.title"}, "cooldown": 60, "actions": [{"do": "song"}],
            "only": {"conds": [{"path": "system.cpu", "op": "<", "value": "50"}]}}
    tick = {"id": "tick", "enabled": True, "trigger": {"kind": "interval", "every": 1}, "actions": [{"do": "tick"}]}

    async def step(mono):
        for a in (hot, song, tick):
            autos._check(a, now, False, mono)
        await asyncio.sleep(0)
        await asyncio.sleep(0)

    await step(0)
    fake.state["system"]["cpu"] = 95
    await step(1)
    await step(5)
    assert fake.ran == [], fake.ran
    await step(6.5)
    await step(30)
    assert fake.ran == ["hot"], fake.ran
    fake.state["media"]["title"] = "B"
    await step(31)
    assert fake.ran == ["hot"], "only-if must block while the CPU is busy"
    fake.state["system"]["cpu"] = 10
    fake.state["media"]["title"] = "C"
    await step(32)
    fake.state["media"]["title"] = "D"
    await step(33)
    assert fake.ran == ["hot", "song"], "cooldown must hold back the second change"
    await step(61)
    assert fake.ran == ["hot", "song", "tick"], fake.ran
    assert [r["source"] for r in autos.activity()["runs"]] == ["trigger"] * 3 and autos.activity()["running"] == []


asyncio.run(engine())


async def timer_trigger():
    import time as clock
    fake = FakeHost()
    autos = Automations(fake)
    ring = {"id": "ring", "enabled": True, "trigger": {"kind": "timer", "timer": "t1"}, "actions": [{"do": "ring"}]}
    past = clock.time() * 1000 - 5000
    fake.state["timer"] = {"t1": {"before": 0, "since": past - 60000, "ends": past}}
    autos._check(ring, None, False, 0)
    await asyncio.sleep(0)
    assert fake.ran == [], "a timer that ended before the first look must not fire"
    fake.state["timer"] = {"t1": {"before": 0, "since": past, "ends": clock.time() * 1000 + 60000}, "t2": {"before": 0, "since": past, "ends": past}}
    autos._check(ring, None, False, 1)
    fake.state["timer"]["t1"]["ends"] = past + 1
    autos._check(ring, None, False, 2)
    autos._check(ring, None, False, 3)
    await asyncio.sleep(0)
    assert fake.ran == ["ring"], fake.ran

    fake.ran, soon = [], clock.time() * 1000 + 60000
    party = {"id": "party", "enabled": True, "trigger": {"kind": "timer", "timer": "d1"}, "actions": [{"do": "party"}]}
    fake.deck = {"automations": [], "pages": [{"widgets": [{"id": "d1", "type": "timer", "mode": "date", "until": soon},
                                                           {"id": "d0", "type": "timer", "mode": "date", "until": past}]}]}
    autos._check(party, None, False, 0)
    autos._check(party, None, False, 1)
    await asyncio.sleep(0)
    assert fake.ran == [], "a date still ahead must not fire"
    fake.deck["pages"][0]["widgets"][0]["until"] = past + 2
    autos._check(party, None, False, 2)
    autos._check(party, None, False, 3)
    await asyncio.sleep(0)
    assert fake.ran == ["party"], fake.ran


asyncio.run(timer_trigger())



async def pressed_trigger():
    from dashhub import automations, hotkeys
    made = []

    class Listener:
        def __init__(self, emit, fail, mouse):
            self.emit, self.fail, self.stopped = emit, fail, False
            made.append(self)

        def stop(self):
            self.stopped = True

    hotkeys.Watch, automations.START_DELAY = Listener, 0
    fake = FakeHost()
    macro = {"id": "macro", "enabled": True, "trigger": {"kind": "keys", "keys": "ctrl+f1"}, "actions": [{"do": "macro"}],
             "only": {"conds": [{"path": "system.cpu", "op": "<", "value": "50"}]}}
    fake.deck = {"automations": [macro]}
    autos = Automations(fake)
    autos.task = asyncio.create_task(autos._loop())
    await asyncio.sleep(0.05)
    made[0].emit(frozenset({"ctrl"}), "f1")
    made[0].emit(frozenset(), "f1")
    await asyncio.sleep(0.05)
    assert fake.ran == ["macro"], fake.ran
    fake.state["system"]["cpu"] = 95
    made[0].emit(frozenset({"ctrl"}), "f1")
    await asyncio.sleep(0.05)
    assert fake.ran == ["macro"], "only-if applies to a pressed shortcut too"
    made[0].fail()
    await asyncio.sleep(0.05)
    assert autos.activity()["runs"][0]["errors"] == ["input_unavailable"]
    fake.deck = {"automations": [{**macro, "enabled": False}]}
    autos.wake.set()
    await asyncio.sleep(0.05)
    assert made[0].stopped and len(made) == 1, "pausing the last one stops the listener"
    fake.pressed = [{"id": "clips.save", "name": "Clips", "trigger": {"kind": "keys", "keys": "ctrl+f8"}, "actions": [{"do": "clips.save"}]}]
    autos.wake.set()
    await asyncio.sleep(0.05)
    made[1].emit(frozenset({"ctrl"}), "f8")
    await asyncio.sleep(0.05)
    assert fake.ran == ["macro", "clips.save"], "the shortcut of an extension goes through the same listener"
    autos.vision_task = None
    await autos.stop()


asyncio.run(pressed_trigger())


async def loops():
    class Host(FakeHost):
        refill = staticmethod(lambda: None)

        async def run(self, actions, quiet=False):
            self.quiet = quiet
            self.ran += [a["do"] for a in actions]
            return {"client": [], "errors": []}

    fake = Host()
    autos = Automations(fake)

    def auto(**extra):
        made = {"id": "loop", "name": "Loop", "enabled": True, "trigger": {"kind": "keys", "keys": "f6"}, "actions": [{"do": "round"}], **extra}
        fake.deck = {"automations": [made]}
        return made

    async def settled():
        for _ in range(100):
            if not autos.running:
                return
            await asyncio.sleep(0.05)
        raise AssertionError("the loop never ends")

    again = auto(repeat={"mode": "again"})
    assert autos.launch(again)
    await asyncio.sleep(0.4)
    assert 2 <= len(fake.ran) <= 9 and fake.quiet, (fake.ran, "a loop rests between two rounds and wakes no extension")
    assert not autos.launch(again), "doing the trigger again ends the loop"
    await settled()
    seen = len(fake.ran)
    await asyncio.sleep(0.2)
    assert len(fake.ran) == seen and autos.activity()["runs"][0]["times"] >= 2

    held = auto(repeat={"mode": "held"})
    autos.launch(held, pressed=True)
    autos._released(held)
    await settled()
    assert len(fake.ran) == seen + 1, "a quick press still runs everything once"
    autos.launch(held)
    await settled()
    assert len(fake.ran) == seen + 2, "with no key to let go of, it runs once"

    fake.ran.clear()
    autos.launch(auto(repeat={"mode": "until", "conds": [{"path": "loop.times", "op": ">=", "value": "3"}]}))
    await settled()
    assert len(fake.ran) == 3, fake.ran

    autos.launch(auto(repeat={"mode": "until", "conds": [{"path": "loop.seconds", "op": ">=", "value": "1"}]}))
    await settled()
    assert autos.activity()["runs"][0]["ms"] >= 900

    edited = auto(repeat={"mode": "again"})
    autos.launch(edited)
    await asyncio.sleep(0.05)
    auto(repeat={"mode": "again"}, enabled=False)
    await settled()

    fake.ran.clear()
    told = auto(tell={"screens": True, "pc": "toast"}, only={"conds": [{"path": "run.last_seconds", "op": ">=", "value": "0"}, {"path": "run.count", "op": ">", "value": "3"}]})
    autos.launch(told)
    await asyncio.sleep(0.1)
    assert sorted(fake.ran) == ["flow.notify", "flow.pc_notify", "round"], fake.ran

    both = auto(also=[{"kind": "time", "at": "18:00"}, {"kind": "start"}])
    fake.ran.clear()
    import datetime
    autos._check(both, datetime.datetime(2026, 1, 5, 18, 0), True, 1)
    await asyncio.sleep(0.05)
    assert fake.ran == ["round"], "any of its triggers starts it"


asyncio.run(loops())


async def until_loops():
    from dashhub import automations as engine

    real = RealHost({"disabled": [], "opted": []})
    real.discover()
    await real._start(real.plugins["flow"])
    autos = real.automations = engine.Automations(real)
    engine.SOON = 0.2

    def loop(limit, name="turns"):
        real.set_var(name, 0)
        return [{"do": "flow.repeat", "until": {"conds": [{"path": "loop.times", "op": ">=", "value": str(limit)}]},
                 "actions": [{"do": "flow.set", "name": name, "op": "add", "value": "1"}]}]

    async def ended(what):
        for _ in range(100):
            if not autos.running and not autos.loops:
                return
            await asyncio.sleep(0.05)
        raise AssertionError(what)

    out = await real.run(loop(3))
    assert not out["errors"] and real.state["vars"]["turns"] == 3, out
    blank = await real.run([{"do": "flow.repeat", "until": {"conds": [{"path": "", "op": "true"}]}, "actions": []}])
    assert blank["errors"], "a loop with no end is refused"

    button = asyncio.create_task(real.run(loop(10**6)))
    await asyncio.sleep(0.15)
    await real.run(loop(10**6))
    await ended("a second press ends the loop of a button")
    await button
    button = asyncio.create_task(real.run(loop(10**6)))
    await asyncio.sleep(0.15)
    autos.halt()
    await ended("stopping everything reaches the loop of a button")
    await button

    auto = {"id": "endless", "name": "Endless", "enabled": True, "trigger": {"kind": "keys", "keys": "f6"}, "actions": loop(10**6)}
    real.deck["automations"] = [auto]
    assert (await autos.manual(auto)).get("started") and (await autos.manual(auto))["skipped"] == "busy"
    real.deck["automations"] = [{**auto, "enabled": False}]
    await ended("turning the automation off ends the loop inside it")
    real.deck["automations"] = [auto]
    await autos.manual(auto)
    autos.halt("endless")
    await ended("Stop reaches the loop inside an automation")

    long = {**auto, "id": "long", "repeat": {"mode": "until", "conds": [{"path": "loop.times", "op": ">=", "value": "3"}]},
            "actions": [{"do": "flow.set", "name": "long", "op": "add", "value": "1"}] * 200}
    real.deck["automations"] = [long]
    out = await real.run([{"do": "flow.automation", "automation": "long"}])
    assert not out["errors"], out
    await ended("a loop started by another action")
    assert real.state["vars"]["long"] == 600, "each round has its own budget of actions"


asyncio.run(until_loops())

unsafe = [{"do": "mouse.click", "button": "left", "keys": "win+r"}, {"do": "mouse.click", "button": "left"}]
assert [profiles._review(a, {"mouse"}) for a in unsafe] == [True, False], "a click that holds keys waits for approval"


async def typing_click():
    from dashhub.builtin import inputs

    pressed, kept = [], inputs.winput
    inputs.winput = SimpleNamespace(hotkey=lambda keys, hold, go: pressed.append(keys), click=lambda *a: pressed.append("click"))
    try:
        mouse = inputs.Mouse.__new__(inputs.Mouse)
        await mouse.click(keys="ctrl+Shift")
        try:
            await mouse.click(keys="win+r")
            raise AssertionError("a click only holds modifiers")
        except ValueError:
            pass
    finally:
        inputs.winput = kept
    assert pressed == ["ctrl+Shift"], pressed


asyncio.run(typing_click())

held = {"pages": [{"widgets": []}], "automations": [{"trigger": {"kind": "keys", "keys": "f1", "hold": 5}, "also": [{"kind": "start"}, "x"]},
                                                    {"trigger": {"kind": "when", "conds": [], "hold": 5}}]}
kept = deck.clean(held)["automations"]
assert "hold" not in kept[0]["trigger"] and kept[0]["also"] == [{"kind": "start"}] and kept[1]["trigger"]["hold"] == 5
kept[0]["trigger"]["hold"] = 2
assert deck.clean(held)["automations"][0]["trigger"]["hold"] == 2, "a long press set since then stays"

from dashhub import logic as live  # noqa: E402

mark = live.running.set({"run": lambda: {"seconds": 21, "minute": 600}})
assert live.test({}, "run.seconds", ">=", "20") and live.test({"clock": {"minute": 620}}, "clock.minute", ">=", "{run.minute + 20}")
assert live.render("{run.seconds / 2} {run.seconds*2} {run.nope + 1}|{run.seconds / 0}", {}) == "10.5 42 |"
live.running.reset(mark)
assert live.resolve({}, "run.seconds") is None and live.test({"system": {"focus": "OBS64.exe"}}, "system.focus", "==", "obs64")
assert not live.test({"system": {"focus": "obsidian.exe"}}, "system.focus", "==", "obs")

from dashhub.builtin.timers import clean  # noqa: E402

assert clean({"before": "-3", "since": None, "ends": 5, "set": [10, "x", 2, 9], "was": 4}) == {"before": 0.0, "since": None, "set": [10.0]}
assert clean("junk") == {"before": 0.0, "since": None}

assert [deck.poll_every({"checks": "minimal"}, s) for s in (1, 5, 45, 900)] == [2, 10, 60, 900]
assert deck.poll_every({}, 1) == 1 and deck.poll_every({"checks": "fast"}, 5) == 5 and deck.poll_every({"checks": "light"}, 5) == 5
assert deck.checks({})["focus"] < deck.checks({"checks": "light"})["focus"] < deck.checks({"checks": "minimal"})["focus"]
mine = {"checks": "custom", "checks_custom": {"automations": 0.01, "system": 7, "focus": "x", "junk": 1}}
assert deck.checks(mine) == {"automations": 0.1, "system": 7.0, "focus": 0.25}
assert deck.custom_checks({"system": True, "focus": float("nan"), "automations": 900}) == {"automations": 60}
cleaned = deck.clean({"pages": [{"widgets": []}], **mine})
assert cleaned["checks"] == "custom" and cleaned["checks_custom"] == {"automations": 0.1, "system": 7.0}
assert "checks_custom" not in deck.clean({"pages": [{"widgets": []}], "checks_custom": "nope"})

from dashhub.builtin.system import slug  # noqa: E402

assert [slug(n) for n in ("C:", "/", "/mnt/data", "Wi-Fi", "Connexion réseau 2", "vEthernet (WSL)")] == \
    ["c", "root", "mnt_data", "wi_fi", "connexion_r_seau_2", "vethernet_wsl"]

from dashhub.whatsnew import highlights  # noqa: E402

NOTES = """DashHub 9.9 adds things. Click **Restart to update**.

## What's new

### 👁️ Vision (experimental)

- **Four ways to read a region.** Sample its colors, or find an image.
- **Four layouts for the voice channel:** List, Grid.
- The **Download speed** preset now comes from [Network](https://x.example/a) and `ping`.

### 🔒 Empty

## Download

- `DashHub_9.9_x64-setup.exe`
"""
assert highlights(NOTES) == [{"title": "Vision (experimental)", "items": [
    "Four ways to read a region.", "Four layouts for the voice channel", "The Download speed preset now comes from Network and ping."]}]
assert highlights("Just a sentence.") == []

from dashhub.market import app_version  # noqa: E402
from dashhub.updates import newest_server  # noqa: E402

assert newest_server([{"tag_name": "v9.0.0"}, {"tag_name": "server-v1.9.0", "body": "a"}, {"tag_name": "server-v1.10.0", "body": "b"},
                      {"tag_name": "server-v2.0.0", "prerelease": True}, {"tag_name": "server-v3.0.0", "draft": True}]) == ("1.10.0", "b"), \
    "the newest published server release, by number, ignoring the desktop's"
assert newest_server([{"tag_name": "v1.0.0"}]) is None
assert app_version({"server": True, "current": "1.0.0"}) != "1.0.0", "extensions are matched against the engine, not the server's own number"

from types import SimpleNamespace as NS  # noqa: E402

from dashhub.builtin import system as hardware  # noqa: E402

real_psutil = hardware.psutil
hardware.psutil = NS(sensors_temperatures=lambda: {"acpitz": [NS(current=27.8)], "k10temp": [NS(current=61.4), NS(current=58.0)]},
                     sensors_fans=lambda: {"nct6798": [NS(current=0), NS(current=1180)]})
assert hardware.board_sensors() == {"cpu_temp": 61, "fan_rpm": 1180}
hardware.psutil = NS()
assert hardware.board_sensors() == {}
hardware.psutil = real_psutil



async def one_action():
    real, ran = RealHost({"disabled": [], "opted": []}), []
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

from dashhub import __main__ as entry  # noqa: E402

log_path = Path(tempfile.mkdtemp()) / "dashhub.log"
old_path = log_path.with_suffix(".old.log")
with mock.patch.object(entry, "LIMIT", 200), open(log_path, "a", encoding="utf-8", buffering=1) as stream:
    log = entry.Stamped(stream, old_path)
    log.write("first " + "x" * 200 + "\n")
    log.write("last\n")
assert "first" in old_path.read_text(encoding="utf-8")
assert log_path.read_text(encoding="utf-8").endswith(" last\n") and "first" not in log_path.read_text(encoding="utf-8")

print("core: ok")

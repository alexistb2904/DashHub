import copy
import os
import sys
import tempfile
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from _decks import OLD  # noqa: E402
from dashhub.dashboard import deck, starters, tiles  # noqa: E402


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

print("starters: ok")

import copy
import os
import sys
import tempfile
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from _decks import OLD  # noqa: E402
from dashhub.dashboard import deck  # noqa: E402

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

assert deck.clean({**copy.deepcopy(OLD), "theme": {"accent": "#005577", "mode": "light"}})["theme"] == {"accent": "#005577", "mode": "light"}
assert deck.clean({**copy.deepcopy(OLD), "theme": {"accent": "#005577", "side": "top"}})["theme"]["side"] == "top"
assert "side" not in deck.clean({**copy.deepcopy(OLD), "theme": {"accent": "#005577", "side": "middle"}})["theme"]
assert deck.clean({**copy.deepcopy(OLD), "theme": {"accent": "#005577", "mode": "system"}})["theme"]["mode"] == "system"
auto = deck.clean({**copy.deepcopy(OLD), "theme": {"accent": "#005577", "mode": "hours", "from": "09:00", "to": "25:00"}})["theme"]
assert auto == {"accent": "#005577", "mode": "hours", "from": "09:00"}, "a time that is not one is dropped"
assert deck.clean({**copy.deepcopy(OLD), "theme": {"accent": "#005577", "mode": "sun"}})["theme"]["mode"] == "sun"
for mode in ("dark", "", None, 1):
    assert "mode" not in deck.clean({**copy.deepcopy(OLD), "theme": {"accent": "#005577", "mode": mode}})["theme"]

held = {"pages": [{"widgets": []}], "automations": [{"trigger": {"kind": "keys", "keys": "f1", "hold": 5}, "also": [{"kind": "start"}, "x"]},
                                                    {"trigger": {"kind": "when", "conds": [], "hold": 5}}]}
kept = deck.clean(held)["automations"]
assert "hold" not in kept[0]["trigger"] and kept[0]["also"] == [{"kind": "start"}] and kept[1]["trigger"]["hold"] == 5
kept[0]["trigger"]["hold"] = 2
assert deck.clean(held)["automations"][0]["trigger"]["hold"] == 2, "a long press set since then stays"

assert [deck.poll_every({"checks": "minimal"}, s) for s in (1, 5, 45, 900)] == [2, 10, 60, 900]
assert deck.poll_every({}, 1) == 1 and deck.poll_every({"checks": "fast"}, 5) == 5 and deck.poll_every({"checks": "light"}, 5) == 5
assert deck.checks({})["focus"] < deck.checks({"checks": "light"})["focus"] < deck.checks({"checks": "minimal"})["focus"]
mine = {"checks": "custom", "checks_custom": {"automations": 0.01, "system": 7, "focus": "x", "junk": 1}}
assert deck.checks(mine) == {"automations": 0.1, "system": 7.0, "focus": 0.25}
assert deck.custom_checks({"system": True, "focus": float("nan"), "automations": 900}) == {"automations": 60}
cleaned = deck.clean({"pages": [{"widgets": []}], **mine})
assert cleaned["checks"] == "custom" and cleaned["checks_custom"] == {"automations": 0.1, "system": 7.0}
assert "checks_custom" not in deck.clean({"pages": [{"widgets": []}], "checks_custom": "nope"})

secret = {"id": "a", "name": "stats", "every": 60, "url": "https://x.io?key=1", "headers": [["Token", "1"]], "body": "1", "path": "x"}
assert deck.public_apis({"apis": [secret, "junk"]}) == [{"id": "a", "name": "stats", "every": 60}] and deck.public_apis({}) == []

print("deck cleaning: ok")

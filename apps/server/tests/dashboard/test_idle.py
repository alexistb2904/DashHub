import copy
import os
import sys
import tempfile
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
sys.path.insert(0, str(SERVER))

from dashhub.dashboard import deck  # noqa: E402
from dashhub.mobile import companion  # noqa: E402
from dashhub.routes import preferences  # noqa: E402

PHOTO = "0123456789abcdef01234567.jpg"


def cleaned(idle):
    return deck.clean({"pages": [{"id": "p1", "widgets": []}, {"id": "p2", "widgets": []}], "idle": copy.deepcopy(idle)})["idle"]


old = {"seconds": 30, "level": 0.4, "wake_only": True, "sleep": ["date"]}
assert cleaned(old) == old, "a deck from before screensavers keeps its idle settings as they were"
assert cleaned({}) == deck.DEFAULT_IDLE
assert deck.clean({"pages": [{"id": "p1"}], "idle": "broken"})["idle"] == deck.DEFAULT_IDLE

full = {**old, "mode": "photos", "overlays": ["music", "time", "weather"], "bg": "#141f2e", "bg2": "#2c1826", "image": PHOTO, "dim": 2,
        "photos": [PHOTO, "../../etc/passwd", 4], "every": 1, "shuffle": True, "page": "p2", "wake": "home",
        "night": {"mode": "black", "from": "23:00", "to": "07:00", "extra": 1}}
got = cleaned(full)
assert got["mode"] == "photos"
assert got["overlays"] == ["time", "music"], "unknown overlays go, the order is fixed"
assert (got["bg"], got["bg2"], got["image"], got["dim"]) == ("#141f2e", "#2c1826", PHOTO, 0.8)
assert got["photos"] == [PHOTO], "only names of uploaded photos stay"
assert got["every"] == 3 and got["shuffle"] is True and got["page"] == "p2" and got["wake"] == "home"
assert got["night"] == {"mode": "black", "from": "23:00", "to": "07:00"}

bad = cleaned({**old, "mode": "dim", "overlays": "time", "bg": "red;x:url(a)", "bg2": 3, "image": "a.svg", "dim": 0.5, "photos": [],
               "every": "x", "shuffle": "yes", "page": "gone", "wake": "back", "night": {"mode": "photos", "from": "07:00", "to": "07:00"}})
assert bad == old, f"invalid or default values leave no trace: {bad}"
for night in ({"mode": "sparkles", "from": "23:00", "to": "07:00"}, {"mode": "black", "from": "25:00", "to": "07:00"}, "black"):
    assert "night" not in cleaned({**old, "night": night})
lost = {**old, "mode": "pet", "lost": "page", "lost_page": "p1", "lost_all": True}
assert cleaned(lost) == lost
assert cleaned({**old, "lost": "clock", "lost_page": "gone", "lost_all": 1}) == old, "the clock is what an absent choice shows"
assert cleaned({**old, "image": PHOTO})["dim"] == 0.35, "a photo gets the widgets' default darkening"

assert preferences._rail({"saver": "black"}) == {"saver": "black"}
assert preferences._rail({"saver": "sparkles"}) == {}
assert preferences._rail({"bar": "swipe"}) == {"bar": "swipe"}
assert preferences._rail({"bar": "sometimes"}) == {}
assert preferences._rail({"hide_profiles": True}) == {"hide_profiles": True}
assert preferences._rail({"hide_profiles": False}) == preferences._rail({"hide_profiles": "yes"}) == {}
assert companion.clean_screen({"hide_profiles": False}) == {"hide_profiles": False}, "a phone can show the button again"
nav = {"swipe": "y", "dotsAt": "bottom", "dots": True}
deck._nav(nav)
assert nav == {"swipe": "y", "dotsAt": "bottom", "dots": True}
wrong = {"swipe": "diagonal", "dotsAt": "middle"}
deck._nav(wrong)
assert wrong == {}
assert companion.clean_screen({"saver": "clock"}) == {"saver": "clock"}
assert companion.clean_screen({"saver": ""}) == {"saver": ""}, "an empty choice clears the screen's own screensaver"
try:
    companion.clean_screen({"saver": "sparkles"})
    raise AssertionError("accepted an unknown screensaver")
except ValueError:
    pass
print("idle: ok")

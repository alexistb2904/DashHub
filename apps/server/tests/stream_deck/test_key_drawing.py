"""What a Stream Deck key shows with a theme, and the faces of a timer that counts down to a date."""
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

SERVER = Path(__file__).resolve().parents[2]
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
sys.path.insert(0, str(SERVER))

from dashhub.core import i18n  # noqa: E402
from dashhub.stream_deck import keyart, keytheme  # noqa: E402

keyart.pillow()
i18n.set_language("en")


def themes_on_keys():
    host = SimpleNamespace(state={}, deck={"streamdeck": {"cols": 5, "rows": 3}}, actions={}, controls={}, plugins={}, widget_meta=lambda t: None)

    def key(theme, **w):
        host.deck["theme"] = theme
        return keyart.draw(keyart.signature(host, {"id": "k", "type": "button", "x": 0, "y": 0, "w": 2, "h": 2, **w}), 1, 1, 72)

    look = {"dark": {"ground": "#204060", "tile": "#6080a0", "text": "#ffffff"}, "exact": True}
    square, rounded = key({"look": {**look, "radius": 0}}), key({"look": {**look, "radius": 30}})
    assert square.getpixel((0, 0)) == square.getpixel((36, 5)) == (96, 128, 160), "square corners, in the colour of the tiles"
    assert rounded.getpixel((0, 0)) == (32, 64, 96) and rounded.getpixel((36, 5)) == (96, 128, 160), "round corners show the page behind"
    assert key({"look": {**look, "radius": 30}}, corners="0").getpixel((0, 0)) == (96, 128, 160), "the corners of an item win over the theme"
    assert key({"look": {**look, "opacity": 0}}).getpixel((36, 5)) == (32, 64, 96), "tiles the theme hides leave the page"
    assert keyart.bare(host, 0, 0) and key({}).getpixel((36, 5)) == key({"look": {}}).getpixel((36, 5))
    host.deck["theme"] = {}
    assert keyart.bare(host, 0, 0) is None, "a black page sends no picture"
    host.deck["theme"], host.deck["themes"] = {"look": look}, [{"id": "own", "name": "Own", **look, "dark": {**look["dark"], "ground": "#ff0000"}}]
    host.deck["streamdeck"]["theme"] = "own"
    assert keytheme.worn(host)["ground"] == "#ff0000", "the theme picked for the keys wins over the screens"
    assert keytheme.contrast("#000000", "#ffffff") == 21
    keyart.COVERS.update(old="cover", new="cover")
    keyart.SEEN.update(old=time.monotonic() - 61, new=time.monotonic())
    keyart.forget()
    assert "old" not in keyart.COVERS and keyart.COVERS.pop("new"), "a cover no key shows any more is let go"
    light, chroma, hue = keytheme.oklch("#86393f")
    assert keytheme.from_oklch(light, chroma, hue) == "#86393f"


nye = {"id": "nye", "type": "timer", "mode": "date", "label": "NYE", "until": (time.time() + 3 * 86400 + 600) * 1000}
idle = type("Idle", (), {"state": {}})()
faces = keyart._timer(idle, nye, 2, 1)["faces"]
assert faces[0]["icon"] == "calendar" and faces[1]["text"] == i18n.t("core.n_days_short", n=3) and "bar" not in faces[1], faces
assert keyart.timer_actions(idle, nye, "tap") == [], "a key counting down to a date has nothing to start"
nye["until"] = (time.time() + 95) * 1000
assert keyart._timer(idle, nye, 1, 1)["faces"][0]["text"] in ("01:34", "01:35")
nye["until"] = 1000
assert keyart._timer(idle, nye, 1, 1)["on"] and keyart._timer(idle, {**nye, "until": None}, 1, 1)["on"] is False

themes_on_keys()
print("key drawing: ok")

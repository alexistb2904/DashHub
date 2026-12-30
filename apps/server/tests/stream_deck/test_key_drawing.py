"""What a Stream Deck key shows with a theme, and the faces of a timer that counts down to a date."""
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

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


def chosen_colours():
    host = SimpleNamespace(state={"list": [{"name": "Steam", "n": 3}, {"name": "Epic", "n": 9}], "on": {"a": True}}, deck={"theme": {}}, actions={}, controls={}, plugins={},
                           widget_meta=lambda t: None)
    base = {"id": "c", "path": "list", "w": 4, "h": 4, "palette": "ocean", "colors": [{"name": "steam", "color": "#ff0000"}]}
    slices, *rows = keyart.view(host, {**base, "type": "piechart"})["faces"]
    assert slices["paints"] == ["#2f8fd8", "#ff0000"] == [r["paint"] for r in rows], "a colour set for a name wins over the palette"
    faces = keyart.view(host, {**base, "type": "ranking", "steps": [{"value": 5, "color": "#00ff00"}]})["faces"]
    assert [f["paint"] for f in faces] == ["#00ff00", "#ff0000"]
    assert keyart.view(host, {"id": "t", "type": "timeline", "paths": ["on.a"], "w": 2, "h": 2})["faces"][0]["text"] == "On"
    host.state["checks"] = [{"name": "web", "state": "down"}, {"name": "db", "value": True}, {"name": "disk", "value": 71}]
    faces = keyart.view(host, {"id": "s", "type": "statusgrid", "path": "checks", "unit": "%", "colors": [{"name": "down", "color": "#ff0000"}], "w": 4, "h": 4})["faces"]
    assert [f["text"] for f in faces] == ["down", "On", "71 %"] and [f.get("paint") for f in faces] == ["#ff0000", None, None], faces
    assert keyart.view(host, {"id": "g", "type": "graph", "path": "checks.2.value", "max": 0, "w": 4, "h": 4})["body"]["top"] == 0
    for kind in ("piechart", "ranking", "statusgrid", "barchart", "linechart", "timeline", "table"):
        keyart.draw(keyart.signature(host, {**base, "type": kind, "accent": "#112233", "paths": ["on.a"]}), 2, 2, 72)
    copied = (SERVER.parent / "ui/src/widgets/paints.ts").read_text(encoding="utf-8")
    assert all(", ".join(f'"{c}"' for c in colours) in copied for colours in keyart.PALETTES.values()), "the keys and the screens share their palettes"


def songs_let_go():
    host = SimpleNamespace(state={}, deck={"theme": {}}, actions={}, controls={}, plugins={}, widget_meta=lambda t: None)

    def play(song):
        host.state["media"] = {"has": True, "title": song, "artist": "A", "playing": True, "pos": 0, "at": time.time(), "dur": 200}
        keyart.COVERS[f"media:{song}|A"] = keyart.Image.new("RGB", (192, 192), (200, 40, 40))
        return keyart.draw(keyart.signature(host, {"id": "pl", "type": "media.player", "w": 8, "h": 4, "look": "styled"}), 4, 2, 72)

    made_from_covers = keyart._blurred, keyart._record, keyart._small_record
    play("one")
    assert keyart._blurred.cache_info().currsize
    keyart.forget()
    assert keyart._blurred.cache_info().currsize, "the cover is still shown"
    with patch.object(keyart.time, "monotonic", return_value=time.monotonic() + 61):
        keyart.forget()
        assert not any(cache.cache_info().currsize for cache in made_from_covers), "the pictures made from a cover go with it"
        assert play("two").size == (288, 144) and keyart._blurred.cache_info().currsize == 1


nye = {"id": "nye", "type": "timer", "mode": "date", "label": "NYE", "until": (time.time() + 3 * 86400 + 600) * 1000}
idle = type("Idle", (), {"state": {}})()
faces = keyart._timer(idle, nye, 2, 1)["faces"]
assert faces[0]["icon"] == "calendar" and faces[1]["text"] == i18n.t("core.n_days_short", n=3) and "bar" not in faces[1], faces
assert keyart.timer_actions(idle, nye, "tap") == [], "a key counting down to a date has nothing to start"
nye["until"] = (time.time() + 95) * 1000
assert keyart._timer(idle, nye, 1, 1)["faces"][0]["text"] in ("01:34", "01:35")
nye["until"] = 1000
assert keyart._timer(idle, nye, 1, 1)["on"] and keyart._timer(idle, {**nye, "until": None}, 1, 1)["on"] is False

def imported_icons():
    host = SimpleNamespace(state={}, deck={"theme": {}}, actions={}, controls={}, plugins={}, widget_meta=lambda t: None)
    keyart.ICONS.mkdir(parents=True, exist_ok=True)
    logo = keyart.Image.new("RGBA", (60, 60))
    logo.paste((200, 30, 30, 255), (20, 0, 40, 60))
    logo.save(keyart.ICONS / "test_logo.png")

    def key(icon, text, size):
        host.deck["theme"] = {"look": {"dark": {"ground": "#000000", "tile": "#203040", "text": text}, "exact": True}}
        return keyart.draw(keyart.signature(host, {"id": "k", "type": "button", "x": 0, "y": 0, "w": 2, "h": 2, "icon": icon, "iconSize": size}), 1, 1, 72)

    for size in ("m", "fill"):
        red, green, blue = key("img:test_logo.png", "#ffffff", size).getpixel((36, 36))
        assert red > 180 and green < 50 and blue < 50, "an image keeps its colors"
        for text in ("#ffffff", "#ffee00"):
            own, drawn = key("img:test_logo.png#theme", text, size), key("stop", text, "m")
            assert all(abs(a - b) < 5 for a, b in zip(own.getpixel((36, 36)), drawn.getpixel((36, 36)))), "a themed one has the color of the other icons"
            assert own.getpixel((12, 36)) == (32, 48, 64), "and keeps its shape"


chosen_colours()
themes_on_keys()
songs_let_go()
imported_icons()
print("key drawing: ok")

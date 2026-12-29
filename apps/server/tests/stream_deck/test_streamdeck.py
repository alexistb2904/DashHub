import asyncio
import copy
import io
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

SERVER = Path(__file__).resolve().parents[2]
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
sys.path.insert(0, str(SERVER))

from PIL import Image  # noqa: E402

from dashhub.dashboard import catalogue, deck, starters
from dashhub.core import i18n
from dashhub.stream_deck import keyart, keypanel, keytheme, streamdeck
from dashhub.platform import windows  # noqa: E402
from dashhub.extensions.host import PIN_TRIES, Host  # noqa: E402

keyart.pillow()
assert len(keyart.icons()) > 150 and all(keyart.outline(d) for d in keyart.icons().values()), "every icon has a shape to fill"
home = keyart.icon_mask("home", 96)
assert home.getpixel((48, 60)) == 0 and home.getpixel((48, 14)) == 255, "the house is an outline: its roof is drawn, its room is empty"
assert keyart.outline("M0 0a1 1 0 011 1z")[0][-1] == (1.0, 1.0), "arc flags glued by the minifier are read one digit each"
assert keyart._icon(Image.new("RGB", (72, 72)), "img:missing.png", (0, 0, 72), None) is False, "a picture that is gone leaves the key without icon"
assert keyart.rgb("#6b1a22") == (107, 26, 34) and keyart.rgb("nope") == keyart.rgb(keyart.TILE)
assert all(abs(a - b) <= 2 for a, b in zip(keyart.rgb("oklch(0.628 0.2577 29.23)"), (255, 0, 0)))

PAGE = {"id": "sd", "name": "Deck", "target": "streamdeck", "cols": 9, "rows": 9, "widgets": [
    {"id": "mic", "type": "button", "x": 0, "y": 0, "w": 2, "h": 2, "label": "Mic", "icon": "mic", "actions": [{"do": "test.toggle"}],
     "rules": [{"path": "test.live", "op": "true", "label": "LIVE", "color": "#1c5133"}]},
    {"id": "cpu", "type": "gauge", "x": 2, "y": 0, "w": 4, "h": 2, "label": "CPU", "path": "test.cpu", "max": 100, "unit": "%"},
    {"id": "next", "type": "button", "x": 8, "y": 4, "w": 2, "h": 2, "label": "Next", "actions": [{"do": "test.next"}],
     "holdActions": [{"do": "test.held"}], "holdTime": 0.2},
    {"id": "graph", "type": "graph", "x": 0, "y": 2, "w": 4, "h": 2},
    {"id": "tea", "type": "timer", "x": 4, "y": 2, "w": 4, "h": 2, "minutes": 1},
    {"id": "vol", "type": "slider", "x": 8, "y": 0, "w": 2, "h": 4, "control": "test.level"},
    {"id": "dc", "type": "discord.controls", "x": 6, "y": 0, "w": 2, "h": 2},
]}
cfg = deck.clean({"pages": [{"id": "home", "widgets": []}, PAGE, {"id": "sd2", "target": "streamdeck", "widgets": []}], "streamdeck": {"model": "mk2", "cols": 5, "rows": 3}})
assert cfg["streamdeck"] == {"model": "mk2", "cols": 5, "rows": 3, "dials": 0, "brightness": 70}
assert deck.clean({"pages": [{"id": "home", "widgets": []}], "streamdeck": {"cols": 5, "rows": 3, "pin": "hold", "sleep": 10, "theme": "paper"}})["streamdeck"] \
    == {"model": "mk2", "cols": 5, "rows": 3, "dials": 0, "brightness": 70, "sleep": 10, "pin": "hold", "theme": "paper"}
assert [(p["cols"], p["rows"]) for p in cfg["pages"]] == [(8, 5), (5, 3), (5, 3)], "Stream Deck pages take the device's grid"
assert "target" not in deck.clean({"pages": [{"id": "a", "target": "tv", "widgets": []}]})["pages"][0]
try:
    deck.clean({"pages": [dict(PAGE)]})
    raise AssertionError("a deck needs a page for the screens")
except ValueError:
    pass
assert {m["id"]: (m["cols"], m["rows"], m["px"]) for m in streamdeck.models()}["mk2"] == (5, 3, 72)
assert {m["id"]: m["dials"] for m in streamdeck.models()} == {"mk2": 0, "mini": 0, "xl": 0, "plus": 4, "plusxl": 6, "neo": 0}
PLUS = deck.clean({"pages": [{"id": "home", "widgets": []}, {"id": "p", "name": "Plus", "target": "streamdeck", "widgets": [
    {"id": "k", "type": "button", "x": 0, "y": 0, "w": 2, "h": 2, "label": "Mic", "actions": [{"do": "test.toggle"}]},
    {"id": "dv", "type": "slider", "x": 0, "y": 4, "w": 2, "h": 1, "control": "test.level", "direction": "h"},
    {"id": "db", "type": "button", "x": 2, "y": 4, "w": 2, "h": 1, "label": "Zoom", "actions": [{"do": "test.toggle"}],
     "leftActions": [{"do": "test.left"}], "rightActions": [{"do": "test.right"}]},
    {"id": "d2", "type": "dial", "x": 4, "mode": "control", "control": "test.level", "label": "Level"},
    {"id": "d3", "type": "dial", "x": 6, "mode": "actions", "label": "Own", "icon": "star", "actions": [{"do": "test.toggle"}], "leftActions": [{"do": "test.left"}]},
]}, {"id": "p2", "target": "streamdeck", "widgets": [{"id": "pg", "type": "dial", "x": 0, "mode": "pages"}, {"id": "md", "type": "dial", "x": 2, "mode": "media"}]}],
    "streamdeck": {"model": "plus", "cols": 4, "rows": 2, "dials": 4}})
assert [p["rows"] for p in PLUS["pages"]] == [5, 3, 3], "with dials, a Stream Deck page has one more row: the touch strip and its dials"
knobs = [w for w in PLUS["pages"][1]["widgets"] if w["type"] == "dial"]
assert [(w["x"], w["y"], w["w"], w["h"], w["mode"]) for w in knobs] == [(0, 5, 2, 1, "follow"), (2, 5, 2, 1, "follow"), (4, 5, 2, 1, "control"), (6, 5, 2, 1, "actions")]
assert not [w for w in deck.clean({**copy.deepcopy(PLUS), "streamdeck": {"model": "mk2", "cols": 5, "rows": 3}})["pages"][2]["widgets"] if w["type"] == "dial"], "no dial, no dial item"


i18n.set_language("fr")
assert keyart.in_words(17, 43) == "Il est six heures moins le quart" and keyart.in_words(0, 2) == "Il est minuit"
assert keyart.fmt(1284) == "1,3 k" and keyart.fmt(3725, "duration") == "1 h 02" and keyart.fmt(None) == "…"
i18n.set_language("en")
assert keyart.in_words(9, 30) == "It's half past nine" and keyart.fmt(12.5, "percent") == "12.5 %"
assert [f["text"] for f in keyart._say("Around the World in a Day", 2)] == ["Around the", "World in a Day"]
assert keyart._say("21 %", 3) == [keyart._big("21 %")], "a short value is never split between keys"
tall, flat = {"type": "slider", "w": 2, "h": 6}, {"type": "slider", "w": 6, "h": 2, "direction": "h"}
assert [keyart.slider_part(tall, 0, y) for y in range(3)] == ["more", "mute", "less"]
assert [keyart.slider_part(flat, x, 0) for x in range(3)] == ["less", "mute", "more"]


def picture(sim, key):
    # The MK.2 takes its pictures upside down.
    return Image.open(io.BytesIO(sim.images[key])).convert("RGB").rotate(180)


async def panels(host, decks, sim, ran, tap, settle):
    """What a screen does with a dialog, a slider or a pad, on keys."""
    page = next(p for p in host.deck["pages"] if p["id"] == "sd")
    mic, tea = (next(w for w in page["widgets"] if w["id"] == wid) for wid in ("mic", "tea"))
    before, clock = copy.deepcopy(page), copy.deepcopy(host.state.get("timer"))
    pad = {d: key for key, (_, d) in keypanel.digits({"kind": "pin", "typed": "1", "part": 0, "note": "", "w": {}}, 5, 3).items() if d}
    assert sorted(pad) == sorted([*"0123456789", "close", "erase", "ok"])

    async def hold(key, seconds):
        sim.press(key, True)
        await asyncio.sleep(seconds)
        sim.press(key, False)
        await asyncio.sleep(0.1)

    # The PIN
    mic["confirm"], mic["rules"] = "pin", [{"path": "test.cpu", "op": ">", "value": "0", "confirm": "none"}]
    ran.clear()
    await tap(0)
    assert ran == [] and decks.panel is None and "mic" in keyart.FAILED, "no PIN is set: the key says so"
    keyart.FAILED.clear()
    deck.set_pin("4821")
    await tap(0)
    assert ran == [] and decks.panel["kind"] == "pin" and decks.status()["panel"][0]
    for key in "4820":
        await tap(pad[key])
    await tap(pad["erase"])
    await tap(pad["2"])
    await tap(pad["ok"])
    await settle(lambda: decks.panel["note"])
    assert ran == [] and not decks.panel["typed"], "a wrong PIN runs nothing"
    for key in "4821":
        await tap(pad[key])
    await tap(pad["ok"])
    await settle(lambda: ran == ["toggle"] and not decks.panel)
    await tap(0)
    decks.panel["until"] = 0
    await settle(lambda: not decks.panel)
    assert ran == ["toggle"], "a pad left alone closes"
    await tap(0)
    for _ in range(PIN_TRIES):
        if decks.panel:
            await tap(pad["9"])
            await tap(pad["ok"])
            await asyncio.sleep(0.2)
    assert host.pin_locked and not decks.panel and "mic" in keyart.FAILED and ran == ["toggle"], "too many wrong codes lock the PIN here too"
    host.pin_locked, host.pin_fails = 0, 0
    keyart.FAILED.clear()

    await tap(0)
    for key in "4821":
        await tap(pad[key])
    ran.clear()
    for _ in range(2):
        sim.press(pad["ok"], True)
        sim.press(pad["ok"], False)
    await settle(lambda: ran and not decks.panel)
    await asyncio.sleep(0.2)
    assert ran == ["toggle"] and not host.pin_fails, "two quick presses on the check key run it once"

    # A long hold instead of the PIN, only when chosen
    host.deck["streamdeck"]["pin"], proof, keyart.PROOF = "hold", keyart.PROOF, 0.5
    ran.clear()
    await tap(0)
    assert ran == [] and not decks.panel and keyart.armed(mic), "too short: the key says how long to hold"
    await hold(0, 0.7)
    assert ran == ["toggle"] and not keyart.armed(mic)
    ran.clear()
    decks.push("touch", True, (mic, 0, 0))
    await settle(lambda: decks.panel)
    assert decks.panel["kind"] == "pin" and ran == [] and not decks.holds, "a touch on the strip can't be timed: it asks for the code"
    decks.push("touch", False)
    decks.panel = None
    keyart.PROOF = proof
    del host.deck["streamdeck"]["pin"]

    # The question after a long press is answered by a plain one
    mic.update(confirm="none", holdConfirm="tap", holdActions=[{"do": "test.held"}])
    await hold(0, 0.8)
    assert ran == [] and keyart.ARMED["mic"][0] == "hold"
    keyart.ARMED["mic"] = "hold", time.monotonic() - 1
    await tap(0)
    assert ran == ["held"], "not the action of a plain press"

    # One level at a time, and the last one wins
    sent, gate = [], asyncio.Event()

    async def slow(n):
        await gate.wait()
        sent.append(n)
        return streamdeck.NOTHING

    jobs = [asyncio.create_task(decks.latest("x", lambda n=n: slow(n))) for n in range(4)]
    await asyncio.sleep(0.05)
    gate.set()
    await asyncio.gather(*jobs)
    assert sent == [0, 3] and not decks.sending

    # The level behind a long press, and a level that failed
    page["widgets"][:] = [w for w in page["widgets"] if w["id"] != "mic"] + [{**before["widgets"][0], "holdSlider": {"control": "test.level"}}]
    ran.clear()
    host.set_state("test", {**host.state["test"], "level": 0.5})
    await hold(0, 0.8)
    assert decks.panel["kind"] == "level" and ran == [], "the release of the hold presses nothing"
    await tap(2)
    await settle(lambda: abs(host.state["test"]["level"] - 0.55) < 0.001)
    await tap(5)
    await settle(lambda: host.state["test"]["level"] == 0)
    await tap(14)
    assert not decks.panel
    keyart.HELD.clear()

    page["widgets"][-1]["review"] = True
    await hold(0, 0.8)
    assert not decks.panel, "an imported button waiting for its review opens no level"

    # The minutes of a timer that has not started
    host.set_state("timer", {})
    await hold(7, 0.8)
    assert decks.panel["kind"] == "minutes"
    await tap(pad["1"])
    await tap(pad["2"])
    await tap(pad["ok"])
    await settle(lambda: (host.state["timer"].get("tea") or {}).get("set") == [12])
    assert round(keyart.timing(host, tea)["total"]) == 720 and not decks.panel
    await hold(7, 0.8)
    assert not decks.panel and not keyart.timing(host, tea)["run"], "once started, a long press resets"

    # The keys of a widget: a double press, a long press, the rest of a list
    drawn, ring = keyart.VIEWS["discord.controls"], {"do": [{"do": "test.toggle"}], "double": [{"do": "test.next"}], "hold": [{"do": "test.held"}]}
    keyart.VIEWS["discord.controls"] = lambda *_: {"faces": [{"t": "icon", "icon": "play", **ring}]}
    del ran[:]
    await tap(3)
    await settle(lambda: ran == ["toggle"])
    await hold(3, 0.8)
    assert ran == ["toggle", "held"]
    sim.press(3, True)
    sim.press(3, False)
    sim.press(3, True)
    sim.press(3, False)
    await settle(lambda: decks.status()["page"] == "sd2")
    assert ran == ["toggle", "held"]
    decks.go("sd")
    rows = [{"t": "words", "text": str(n), "do": [{"do": "test.toggle"}]} for n in range(5)]
    keyart.VIEWS["discord.controls"] = lambda *_: {"faces": [dict(r) for r in rows], "more": True}
    single, wide = ({"id": "dc", "type": "discord.controls", "w": w, "h": 2} for w in (2, 6))
    await hold(3, 0.8)
    assert keyart.view(host, single)["faces"][0]["text"] == "1", "on one key a long press shows the next row"
    keyart.SCROLL["dc"] = 1
    assert [f.get("text") or f["foot"] for f in keyart.view(host, wide)["faces"]] == ["2", "3", "2/3"]
    rows[1]["slide"] = {"at": 0.5}
    assert keyart.view(host, single)["faces"][0]["double"] == keyart.MORE, "holding sets the level, so a double press shows the next row"
    keyart.SCROLL.clear()
    keyart.VIEWS["discord.controls"] = drawn

    # Dark keys: the first press only lights them
    host.deck["streamdeck"]["sleep"], decks.used = 5, time.monotonic() - 600
    await settle(lambda: sim.brightness == 0)
    ran.clear()
    page["widgets"][:] = copy.deepcopy(before["widgets"])
    await tap(0)
    await settle(lambda: sim.brightness == 70)
    assert ran == []
    await tap(0)
    assert ran == ["toggle"]
    del host.deck["streamdeck"]["sleep"]
    host.set_state("timer", clock or {})
    host.set_state("test", {**host.state["test"], "live": True})
    ran.clear()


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


async def main():
    host = Host({"disabled": [], "opted": []})
    host.deck = cfg
    host.state["test"] = {"live": False, "cpu": 10, "level": 0.5}
    ran = []

    async def level(value):
        host.set_state("test", {**host.state["test"], "level": value})

    host.controls["test.level"] = ({"value": "test.level", "fields": []}, level)
    host.actions["timer.set"] = ({"label": "Set", "fields": [{"key": "widget"}, {"key": "run"}]},
                                 lambda widget, run: host.set_state("timer", {**(host.state.get("timer") or {}), widget: run}))

    def toggle():
        ran.append("toggle")
        host.set_state("test", {**host.state["test"], "live": not host.state["test"]["live"]})

    host.actions["test.toggle"] = ({"label": "Toggle", "fields": []}, toggle)
    host.actions["test.next"] = ({"label": "Next", "fields": []}, lambda: {"client": [{"do": "flow.page", "page": "next"}]})
    host.actions["test.held"] = ({"label": "Held", "fields": []}, lambda: ran.append("held"))
    streamdeck.SCAN_EVERY = 0.05
    decks = streamdeck.StreamDecks(host)
    sim = decks.sim
    decks.saved = {"sim": True}
    both = [{"path": "test.live"}, {"path": "test.cpu", "op": ">", "value": "5"}]
    assert decks.visible({"showWhen": {"join": "or", "conds": both}}) and not decks.visible({"showWhen": {"conds": both}}), "a key shows on several conditions"
    assert decks.visible({"showWhen": {"path": "test.live", "op": "false"}}) and decks.visible({"showWhen": {"conds": []}}), "one condition, or none"

    async def settle(want, seconds=3):
        for _ in range(int(seconds / 0.02)):
            decks.nudge()
            await asyncio.sleep(0.02)
            if want():
                return
        raise AssertionError(f"never settled: {decks.status()}")

    decks.start()

    await settle(lambda: (host.state.get("streamdeck") or {}).get("state") == "on" and len(sim.images) == 15)
    status = host.state["streamdeck"]
    assert status["device"] == {"name": "Stream Deck MK.2", "cols": 5, "rows": 3, "dials": 0, "px": 72, "visual": True, "simulated": True, "model": "mk2",
                                "serial": "SIMULATED", "firmware": "0.00.000"}, status
    assert status["access"] == "ok" and not status["elgato"] and status["page"] == "sd" and sim.brightness == 70
    assert decks.wake in host.clients, "a driven Stream Deck counts as a screen, so the extensions keep polling"

    assert all(img.size == (72, 72) for img in (picture(sim, k) for k in range(15)))
    idle = picture(sim, 0).getpixel((3, 3))
    sim.press(0, True)
    sim.press(0, False)
    await settle(lambda: ran == ["toggle"] and picture(sim, 0).getpixel((3, 3)) != idle)
    live = picture(sim, 0).getpixel((3, 3))
    assert live[1] > live[0] and live[1] > live[2], f"the live key turns green, got {live}"
    assert picture(sim, 13).getpixel((36, 36)) == (0, 0, 0), "a key without a widget stays black"

    def lit(key):
        img = picture(sim, key)
        return sum(1 for x in range(72) if max(img.getpixel((x, 36))) > 120)

    assert 0 < lit(2) < 12, lit(2)
    host.set_state("test", {**host.state["test"], "cpu": 90})
    await settle(lambda: lit(2) > 40)

    run = lambda: (host.state.get("timer") or {}).get("tea") or {}
    sim.press(7, True)
    sim.press(7, False)
    await settle(lambda: run().get("since"))
    assert round((run()["ends"] - run()["since"]) / 1000) == 60, run()
    sim.press(8, True)
    sim.press(8, False)
    await settle(lambda: run()["since"] is None)
    host.set_state("timer", {"tea": {"before": 30, "since": None}})
    sim.press(7, True)
    await settle(lambda: run()["before"] == 0)
    sim.press(7, False)
    await asyncio.sleep(0.1)
    assert run() == {"before": 0, "since": None}, "the release after a hold does not start it again"

    sim.press(4, True)
    sim.press(4, False)
    await settle(lambda: host.state["test"]["level"] == 0.55)
    sim.press(9, True)
    await settle(lambda: host.state["test"]["level"] <= 0.4, 4)
    sim.press(9, False)

    host.actions["discord.mute"] = ({"label": "Mute", "fields": []}, lambda: ran.append("mute"))
    host.set_state("discord", {"status": "ready", "mute": False, "members": []})
    await settle(lambda: max(picture(sim, 3).convert("L").getdata()) > 200)
    sim.press(3, True)
    sim.press(3, False)
    await settle(lambda: "mute" in ran)
    PAGE_SD = next(p for p in host.deck["pages"] if p["id"] == "sd")
    asked = next(w for w in PAGE_SD["widgets"] if w["id"] == "mic")
    asked["confirm"] = "tap"
    ran.clear()

    async def tap(key):
        sim.press(key, True)
        sim.press(key, False)
        await asyncio.sleep(0.15)

    await tap(0)
    assert ran == [] and keyart.armed(asked) and keyart.view(host, asked)["labels"][0]["text"] == "Press again", "a button that asks turns into the question"
    await tap(0)
    assert ran == [], "a double press does not answer it"
    keyart.ARMED["mic"] = ("tap", time.monotonic() - 1)
    await tap(0)
    assert ran == ["toggle"] and not keyart.armed(asked)
    keyart.ARMED["mic"] = ("tap", time.monotonic() - keyart.ARM_FOR)
    await tap(0)
    assert ran == ["toggle"], "a late press asks again"
    keyart.ARMED.clear()
    del asked["confirm"]
    host.set_state("test", {**host.state["test"], "live": True})
    ran.clear()

    keys, first, second = keyart.VIEWS["discord.controls"], [{"do": "test.toggle"}], [{"do": "test.held"}]
    keyart.VIEWS["discord.controls"] = lambda *_: {"faces": [{"t": "icon", "icon": "stop", "confirm": "stop", "do": first}]}
    await tap(3)
    face = keyart.face_at(host, {"id": "dc", "type": "discord.controls", "w": 2, "h": 2}, 0, 0)
    assert ran == [] and face["text"] == "Press again" and face["do"] == first
    keyart.ARMED["dc"] = (first, time.monotonic() - 1)
    keyart.VIEWS["discord.controls"] = lambda *_: {"faces": [{"t": "icon", "icon": "play", "confirm": "play", "do": second}]}
    await tap(3)
    assert ran == [], "a key that changed meanwhile asks for its new action"
    keyart.ARMED["dc"] = (second, time.monotonic() - 1)
    await tap(3)
    assert ran == ["held"]
    keyart.VIEWS["discord.controls"] = keys
    ran.clear()

    host.set_state("media", {"has": True, "title": "Song", "artist": "Band", "playing": True, "pos": 1, "dur": 10, "at": 0})
    player = {"id": "p", "type": "media.player", "w": 6, "h": 2}
    assert [keyart.face_at(host, player, x, 0)["do"][0]["do"] for x in range(3)] == ["media.prev", "media.toggle", "media.next"]
    assert "media:Song|Band" in keyart.WANTED, "the cover is asked for, and drawn once it has arrived"

    await panels(host, decks, sim, ran, tap, settle)

    sim.press(14, True)
    await settle(lambda: "held" in ran)
    sim.press(14, False)
    await asyncio.sleep(0.1)
    assert decks.status()["page"] == "sd", "the release after a hold is not a tap"
    sim.press(14, True)
    sim.press(14, False)
    await settle(lambda: decks.status()["page"] == "sd2" and picture(sim, 0).getpixel((3, 3)) == (0, 0, 0))
    decks.go("sd")
    await settle(lambda: picture(sim, 0).getpixel((3, 3)) == live)

    sim.plugged = False
    await settle(lambda: decks.status()["state"] == "absent" and decks.wake not in host.clients)
    sim.images.clear()
    sim.plugged = True
    await settle(lambda: decks.status()["state"] == "on" and len(sim.images) == 15)

    logos = sim.logo
    sim.elgato = True
    await settle(lambda: decks.status()["state"] == "elgato")
    status = decks.status()
    assert status["elgato"] and status["access"] == "ok", "the app runs, yet the device could be opened: two separate facts"
    assert sim.logo == logos and decks.device is None
    sim.images.clear()
    await asyncio.sleep(0.3)
    assert not sim.images, "nothing is written while the Elgato app runs"
    sim.busy = True
    decks.nudge()
    await settle(lambda: decks.status()["access"] == "refused")
    assert decks.status()["state"] == "elgato" and "in use" in decks.status()["why"]

    sim.busy = False
    await decks.quit_elgato()
    assert not sim.elgato and not decks.status()["elgato"]
    await settle(lambda: decks.status()["state"] == "on" and len(sim.images) == 15)
    sim.elgato = True
    await settle(lambda: decks.status()["state"] == "elgato")
    sim.images.clear()

    decks.save(**{"yield": True})
    sim.elgato = sim.busy = False
    await settle(lambda: decks.status()["state"] == "kept" and decks.status()["access"] == "ok")
    await asyncio.sleep(0.2)
    assert not sim.images
    decks.save(**{"yield": False})
    await settle(lambda: decks.status()["state"] == "on" and len(sim.images) == 15)

    sim.plugged = False
    await settle(lambda: decks.status()["state"] == "absent")
    sim.busy = sim.plugged = True
    await settle(lambda: decks.status()["state"] == "busy" and decks.status()["access"] == "refused")
    sim.busy = False
    await settle(lambda: decks.status()["state"] == "on")

    host.deck = deck.clean({"pages": [{"id": "home", "widgets": []}]})
    await settle(lambda: decks.status()["state"] == "idle" and sim.logo > logos)
    assert sim.logo == logos + 1, "leaving shows the logo again"

    host.deck = cfg
    decks.watched()
    marks = decks.marks("sd")
    assert set(marks) == {"mic", "cpu", "next", "graph", "tea", "vol", "dc"} and all(marks.values())
    host.set_state("test", {**host.state["test"], "cpu": 20})
    assert decks.marks("sd")["cpu"] != marks["cpu"] and decks.marks("sd")["mic"] == marks["mic"]
    assert Image.open(io.BytesIO(decks.preview(PAGE["widgets"][1]))).size == (144, 72)
    assert Image.open(io.BytesIO(decks.preview({"type": "calendar.agenda", "w": 8, "h": 4}))).size == (288, 144)

    host.actions["test.left"] = ({"label": "Left", "fields": []}, lambda: ran.append("left"))
    host.actions["test.right"] = ({"label": "Right", "fields": []}, lambda: ran.append("right"))
    sim.shape("plus")
    sim.images.clear()
    host.deck = PLUS
    host.set_state("test", {**host.state["test"], "level": 0.5})
    await settle(lambda: decks.status()["state"] == "on" and decks.status()["device"]["dials"] == 4 and len(sim.images) == 8 and sim.strip)
    assert decks.status()["device"]["name"] == "Stream Deck +"
    strip = Image.open(io.BytesIO(sim.strip)).convert("L")
    assert strip.size == (800, 100)
    assert all(strip.crop((x, 0, x + 200, 100)).getextrema()[1] > 150 for x in (0, 200, 400, 600)), "two items and two dials with a job of their own fill the strip"
    del ran[:]
    sim.turn(0, 3)
    await settle(lambda: abs(host.state["test"]["level"] - 0.56) < 0.001)
    sim.turn(0, -1)
    await settle(lambda: abs(host.state["test"]["level"] - 0.54) < 0.001)
    sim.touch(150)
    await settle(lambda: abs(host.state["test"]["level"] - 0.59) < 0.001)
    sim.touch(30)
    await settle(lambda: abs(host.state["test"]["level"] - 0.54) < 0.001)
    sim.turn(1, 2)
    sim.turn(1, -1)
    await settle(lambda: ran == ["right", "right", "left"])
    sim.push(1, True)
    sim.push(1, False)
    await settle(lambda: ran[3:] == ["toggle"])
    sim.touch(250)
    await settle(lambda: ran[3:] == ["toggle", "toggle"])
    sim.turn(2, -2)
    await settle(lambda: abs(host.state["test"]["level"] - 0.50) < 0.001)
    sim.touch(550)
    await settle(lambda: abs(host.state["test"]["level"] - 0.55) < 0.001)
    del ran[:]
    sim.turn(3, -1)
    sim.turn(3, 1)
    sim.push(3, True)
    sim.push(3, False)
    sim.touch(700)
    await settle(lambda: ran == ["left", "toggle", "toggle"])
    assert Image.open(io.BytesIO(decks.preview(PLUS["pages"][1]["widgets"][1]))).size == (200, 100)
    assert Image.open(io.BytesIO(decks.preview(knobs[2]))).size == (200, 100) and decks.preview(knobs[0]) is None
    assert decks.marks("p")["d2"] and not decks.marks("p")[knobs[0]["id"]]
    sim.touch(600, to=100)
    await settle(lambda: decks.status()["page"] == "p2")
    for name in ("next", "prev", "toggle"):
        host.actions[f"media.{name}"] = ({"label": name, "fields": []}, lambda name=name: ran.append(name))
    del ran[:]
    sim.turn(1, 2)
    sim.turn(1, 1)
    sim.push(1, True)
    sim.push(1, False)
    sim.touch(300)
    await settle(lambda: ran == ["next", "toggle", "toggle"])
    sim.turn(0, 1)
    await settle(lambda: decks.status()["page"] == "p")
    page = catalogue.deck_page("pc", catalogue.Context(host), 4, 2, 4)
    assert [w.get("mode") for w in page["widgets"] if w["type"] == "dial"] == ["control", "media", "control", "pages"] and page["rows"] == 3
    assert not any(w["type"] == "slider" for w in page["widgets"]), "with dials the volume is a dial, not keys"
    flat = catalogue.deck_page("pc", catalogue.Context(host), 3, 2)
    assert [w["type"] for w in flat["widgets"]][:1] == ["slider"] and all(w["x"] + w["w"] <= 6 and w["y"] + w["h"] <= 4 for w in flat["widgets"])

    await decks.stop()
    assert decks.device is None and decks.task is None and host.state.get("streamdeck") is None, "turned off, nothing keeps scanning"

    media = type("Media", (), {"id": "media", "config": {"lyrics": True}, "lyrics_cache": {}})()
    host.plugins["media"], host.enabled = media, lambda p: True
    host.state["media"] = {"has": True, "title": "T", "artist": "A", "playing": True, "pos": 6, "at": time.time(), "dur": 60}
    sung = {"id": "ly", "type": "media.lyrics", "w": 2, "h": 2}
    assert keyart.view(host, sung)["body"] == {"t": "lyric", "now": "T", "next": "A", "quiet": True} and keyart.LYRICS == ("T", "A", 60.0)
    media.lyrics_cache["T|A"] = {"synced": True, "lines": [[0, "one", []], [5, "two", []], [8.5, "", []], [9, "three", []]]}
    keyart.SOON = None
    assert keyart.view(host, sung)["body"] == {"t": "lyric", "now": "two", "next": "three", "quiet": False}
    assert 2.5 < keyart.SOON - time.monotonic() < 3.1, "the keys change when the next line starts, not a second later"
    wide = keyart.view(host, {**sung, "w": 8, "h": 4})["faces"]
    assert wide[0]["text"] == "two" and wide[-1]["at"] == [0, 1] and wide[-1]["off"], "on several keys: whole words, the next line on the last row"
    styled = keyart.view(host, {**sung, "look": "styled"})
    assert styled["look"] == "styled" and "backdrop" in styled and "backdrop" not in keyart.view(host, sung)
    assert keyart.draw(keyart.signature(host, {"id": "pl", "type": "media.player", "w": 4, "h": 2, "look": "styled"}), 2, 1, 72).size == (144, 72)

    def meter(cpu):
        host.state["test"] = {"cpu": cpu}
        return keyart.draw(keyart.signature(host, {"id": "cpu", "type": "gauge", "w": 4, "h": 2, "path": "test.cpu", "max": 100}), 2, 1, 72)

    drawn = [meter(cpu) for cpu in range(20)]
    assert meter(19) is drawn[19] and keyart._wide.cache_info().currsize <= 16, "the keys of an item share one picture, and the old ones are let go"


nye = {"id": "nye", "type": "timer", "mode": "date", "label": "NYE", "until": (time.time() + 3 * 86400 + 600) * 1000}
idle = type("Idle", (), {"state": {}})()
faces = keyart._timer(idle, nye, 2, 1)["faces"]
assert faces[0]["icon"] == "calendar" and faces[1]["text"] == i18n.t("core.n_days_short", n=3) and "bar" not in faces[1], faces
assert keyart.timer_actions(idle, nye, "tap") == [], "a key counting down to a date has nothing to start"
nye["until"] = (time.time() + 95) * 1000
assert keyart._timer(idle, nye, 1, 1)["faces"][0]["text"] in ("01:34", "01:35")
nye["until"] = 1000
assert keyart._timer(idle, nye, 1, 1)["on"] and keyart._timer(idle, {**nye, "until": None}, 1, 1)["on"] is False

fresh = starters.restore({"pages": [{"id": "old"}, {"id": "keys", "target": "streamdeck"}], "streamdeck": {"cols": 5}},
                         {"pages": [{"id": "new"}], "profiles": []})
assert [p["id"] for p in fresh["pages"]] == ["new", "keys"] and fresh["streamdeck"] == {"cols": 5}

themes_on_keys()
asyncio.run(main())

names, asked = {4: "", 8: "chrome.exe"}, []
windows.load = SimpleNamespace(programs=lambda pids: asked.append(sorted(pids)) or [(pid, names[pid]) for pid in pids])
streamdeck.sys, streamdeck.psutil = SimpleNamespace(platform="win32"), SimpleNamespace(pids=lambda: list(names))
assert not streamdeck.elgato_running()
names[12] = "streamdeck.exe"
assert streamdeck.elgato_running() and streamdeck.elgato_running() and asked == [[4, 8], [12], [12]], asked
names[12] = "notepad.exe"
assert not streamdeck.elgato_running(), "its number went to another program"
names[8], streamdeck.LIST_EVERY = "streamdeck.exe", 0
assert streamdeck.elgato_running(), "a program that took a known number is found on the next full list"
print("streamdeck ok")

import asyncio
import copy
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

SERVER = Path(__file__).resolve().parents[2]
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
sys.path.insert(0, str(SERVER))

from dashhub.builtin.flow import Flow  # noqa: E402
from dashhub.dashboard import deck, profiles, starters, tiles  # noqa: E402
from dashhub.displays import devices, screens  # noqa: E402
from dashhub.extensions.host import Host  # noqa: E402
from dashhub.hosting.link_client import LinkClient  # noqa: E402
from dashhub.platform import desktop  # noqa: E402
from dashhub.routes import base, onboarding  # noqa: E402
from dashhub.routes.events import _screen_deck  # noqa: E402
from dashhub.web import make_app  # noqa: E402

LEFT, RIGHT = {"id": "path-1", "name": "LG", "w": 1920, "h": 1032}, {"id": "path-2", "name": "Dell", "w": 2560, "h": 1392}
KEYS = {"id": "sd", "name": "Keys", "target": "streamdeck", "cols": 5, "rows": 3, "widgets": [{"id": "k", "type": "button", "x": 0, "y": 0, "w": 2, "h": 2}]}
CFG = {"pages": [{"id": "home", "widgets": []}, KEYS], "streamdeck": {"model": "mk2", "cols": 5, "rows": 3},
       "desktop": {"pages": [
           {"id": "left", "name": "LG", "monitor": LEFT, "widgets": [
               {"id": "clock", "type": "clock", "x": 40, "y": 41, "w": 250, "h": 131, "hours": "24"},
               {"id": "pile", "type": "stack", "x": 300, "y": 40, "w": 200, "h": 200, "children": [{"id": "kid", "type": "button", "x": 3, "actions": [{"do": "test.run"}]}]},
               {"id": "odd", "type": "button", "x": -5, "y": "no", "w": 1, "h": 10 ** 9, "front": "yes", "through": 1, "clickWhen": "x"}, {"id": "knob", "type": "dial"}, "nonsense"]},
           {"id": "right", "monitor": RIGHT, "widgets": [{"id": "cpu", "type": "gauge", "x": 0, "y": 0, "w": 100, "h": 100, "path": "system.cpu"}]},
           {"id": "home", "monitor": {"id": "path-3"}, "widgets": []}, {"id": "lost", "widgets": []}, None]}}

# Saving and loading
cfg = deck.clean(copy.deepcopy(CFG))
assert [p["id"] for p in cfg["pages"]] == ["home", "sd"] and cfg["pages"][1]["target"] == "streamdeck", "Stream Deck pages stay as they were"
assert "desktop" not in deck.clean({"pages": [{"id": "a", "widgets": []}, copy.deepcopy(KEYS)]}), "a deck without a desktop gets none"
pages = cfg["desktop"]["pages"]
assert [p["id"] for p in pages[:2]] == ["left", "right"] and len(pages) == 3 and pages[2]["id"] != "home", "a page needs its monitor and an id of its own"
clock, pile, odd = pages[0]["widgets"]
assert (clock["x"], clock["y"], clock["w"], clock["h"]) == (40, 41, 250, 131) and "hours" not in clock, "places are free, and the old formats are updated here too"
assert "x" not in pile["children"][0] and (odd["x"], odd["y"], odd["w"], odd["h"]) == (0, 0, 24, 32000) and not {"front", "through", "clickWhen"} & set(odd)
deck.save(cfg)
assert deck.load() == cfg and deck.clean(copy.deepcopy(cfg)) == cfg, "saved and loaded without a change"
assert {"clock", "kid", "k"} <= {w["id"] for w in tiles.every(cfg)} and deck.find(cfg, "kid")
old = json.loads(json.dumps(cfg))
assert [p["id"] for p in old["pages"] if p.get("target") != "streamdeck"] == ["home"], "an older DashHub finds no page to show"
assert starters.restore(cfg, {"pages": [{"id": "new", "widgets": []}], "profiles": []})["desktop"] == cfg["desktop"], "starting the pages over keeps the desktop"

# Monitors
def there(*monitors):
    return [{"id": m["id"], "name": m["name"], "primary": n == 0, "area": (n * 3000, 0, m["w"], m["h"] + 48), "work": (n * 3000, 0, m["w"], m["h"]), "scale": 1,
             "wallpaper": {"path": None, "position": "fill", "color": "#000000"}} for n, m in enumerate(monitors)]

links = {}
assert desktop.match(pages, there(LEFT, RIGHT), links) == {"path-1": "left", "path-2": "right"}
assert desktop.match(pages, there(RIGHT), links) == {"path-2": "right"}, "a monitor that is gone gives its page to no other"
assert desktop.match(pages, there(RIGHT, LEFT), links) == {"path-1": "left", "path-2": "right"}, "and gets it back"
docked = {**LEFT, "id": "path-9"}
assert desktop.match(pages, there(docked, RIGHT), links)["path-9"] == "left", "the same monitor on another port keeps its widgets"
assert desktop.match(pages, there(docked, RIGHT), links)["path-9"] == "left", "every time"
assert desktop.match(pages, there(docked, LEFT), links) == {"path-1": "left"}, "until the first one is back"
twin = {**RIGHT, "id": "path-8"}
again, moved = {}, [{**pages[0], "monitor": {**pages[0]["monitor"], "id": "path-9"}}, *pages[1:]]
assert desktop.match([], there(LEFT), again) == {} and not again, "nothing is decided before there is a page"
assert desktop.match(pages, there(LEFT), again) and desktop.match(moved, there(docked), again)
assert desktop.match(moved, there(LEFT), again) == {"path-1": "left"}, "a dock and back, with a change in between"
seen = {}
assert "path-8" not in desktop.match(pages, there(RIGHT, twin), seen) and desktop.match(pages, there(twin), seen) == {}, "the twin of a monitor never takes its widgets"

place = {**there(LEFT)[0], "scale": 1.5, "work": (0, 0, 2880, 1548)}
assert desktop.boxes(pages[0], place, [clock])[0] == [60, 62, 375, 196], "in the pixels of the monitor"
assert desktop.boxes(pages[1], place, []) == [[0, 0, 2880, 1548]], "anywhere, for a page made at another size"
huge, limit = Path(os.environ["DASHHUB_DATA"]) / "huge.png", Image.MAX_IMAGE_PIXELS
Image.new("1", (100, 100)).save(huge)
Image.MAX_IMAGE_PIXELS = 10
assert desktop.picture_size(huge, 0) is None, "a wallpaper too big to open is left out"
Image.MAX_IMAGE_PIXELS = limit

# What leaves this PC
app = make_app({"disabled": [], "opted": [], "casts": [], "clients": [{"ip": "10.0.0.5", "can": "control"}], "others": "none", "port": 47600, "pc_ip": "10.0.0.2", "language": "en", "time_format": "auto", "_local": ()}, managed=True)
host = app["host"]
host.deck = cfg
req = SimpleNamespace(app=app, remote="10.0.0.5", headers={}, query={}, cookies={})
for role in ("view", "control"):
    sent = _screen_deck(cfg, role, req)
    assert "desktop" not in sent and '"clock"' not in json.dumps(sent), "a screen never gets the desktop"
assert _screen_deck(cfg, "admin", req)["desktop"] == cfg["desktop"]
assert [p["id"] for p in profiles.export(cfg, host)["pages"]] == ["home", "sd"], "an export leaves the desktop out"
shared = LinkClient.pages(SimpleNamespace(page_want=True, config={"permissions": {"pages": True}}, host=host, server_lang="en"))
assert "desktop" not in shared["deck"] and '"clock"' not in json.dumps(shared["deck"]), "a server that shows this PC's pages does not get them either"

# Who a desktop window is
mine = SimpleNamespace(app=app, remote="127.0.0.1", headers={"Referer": "http://127.0.0.1:47600/desktop?page=left"})
assert base._device(mine) == devices.DESKTOP and base._device(SimpleNamespace(app=app, remote="127.0.0.1", headers={})) is None
assert base._device(SimpleNamespace(app=app, remote="10.0.0.5", headers=mine.headers)) == "b:10.0.0.5", "another machine cannot pass for it"
host.mirror = SimpleNamespace(on=True, deck={"pages": []}, serves=lambda device: device is None, me="pc:1", shows=lambda p: False)
assert host.deck_for(None) == {"pages": []} and host.deck_for(devices.DESKTOP) is cfg, "it shows this PC's pages even when its screens show a server's"
host.mirror = None
entry = {"page": "", "page_name": "", "profile": "", "profile_name": "", "asleep": False, "hidden": False}
screens.report(host, app["screens_seen"], screens.DESKTOP + "left", "desktop LG", entry)
screens.report(host, app["screens_seen"], "b:10.0.0.5", "Tablet", {**entry, "asleep": True})
assert host.state["screens"]["desktop_lg"] == entry and host.state["screens"]["all_asleep"] is True, "a desktop window never keeps the screens awake"
host.state["screens"]["desktop_lg"] = {**entry, "desktop": True}
told = {role: host.visible({"screens": host.state["screens"]}, role)["screens"] for role in ("admin", "control", "view")}
assert "desktop_lg" in told["admin"] and all("desktop_lg" not in told[r] and "tablet" in told[r] for r in ("control", "view")), "no screen hears of the monitors"
assert make_app({**app["settings"]}, managed=False)["desktop"] is None, "no desktop without the desktop app"


# Options
start = desktop.options(None)
assert start == {"on": False, "grid": 64, "rate": 1000, "fps": 60, "motion": True, "pictures": "sharp", "game": False, "accent": ""}, "off until wanted"
assert desktop.options({"on": 1, "grid": True, "rate": 7, "accent": "red;}", "fps": "60", "extra": 1}) == start, "nothing else gets in"
assert desktop.options({"on": True, "grid": 0, "accent": "#12AbCd", "motion": False}) == {**start, "on": True, "grid": 0, "accent": "#12AbCd", "motion": False}


async def windows():
    events, here = [], [there(LEFT, RIGHT)]

    async def monitors():
        return here[0]

    base._managed_event = lambda event, **details: events.append(details["windows"] if event == "desktop" else (event, details))
    desktop.system = lambda: SimpleNamespace(monitors=monitors, problem=lambda: None)
    mine = host.desktop
    await mine.change({"on": True})
    assert not events and app["settings"]["desktop"]["on"], "nothing opens before the server answers"
    await mine.open()
    assert [(w["id"], w["x"], w["w"], w["url"]) for w in events.pop()] == [
        ("left", 0, 1920, "http://127.0.0.1:47600/desktop?page=left"), ("right", 3000, 2560, "http://127.0.0.1:47600/desktop?page=right")]
    events.clear()
    mine.push()
    await mine.change({"grid": 16, "accent": "#112233"})
    assert not events and mine.options["grid"] == 16, "the app hears of a change of its own only"
    theme = copy.deepcopy(cfg)
    theme["theme"] = {**cfg["theme"], "accent": "#445566"}
    host.set_deck(theme)
    assert mine.options["accent"] == "#112233", "another theme leaves the desktop's own colour alone"
    here[0] = there(RIGHT)
    await mine.refresh()
    assert [w["id"] for w in events.pop()] == ["right"]
    here[0] = there(RIGHT, LEFT)
    await mine.refresh()
    assert {w["id"] for w in events.pop()} == {"left", "right"}
    emptied = copy.deepcopy(cfg)
    emptied["desktop"]["pages"][1]["widgets"] = []
    host.set_deck(emptied)
    assert [w["id"] for w in events.pop()] == ["left"], "a monitor with no widget costs no window"
    above = copy.deepcopy(emptied)
    above["desktop"]["pages"][0]["widgets"][0]["front"] = True
    host.set_deck(above)
    behind, front = events.pop()
    assert (behind["id"], behind["front"], len(behind["boxes"])) == ("left", False, 2) and front["boxes"] == [[40, 41, 250, 131]], "a widget kept on top has a window of its own"
    assert front["id"] == "left-front" and front["front"] and front["url"].endswith("/desktop?page=left&front")
    above["desktop"]["pages"][0]["widgets"] = above["desktop"]["pages"][0]["widgets"][:1]
    host.set_deck(copy.deepcopy(above))
    assert [w["id"] for w in events.pop()] == ["left-front"], "which is the only one when nothing is behind"
    host.set_deck(emptied)
    events.clear()

    act = lambda **params: Flow(host, None).desktop_widget(**{"widget": "clock", **params})
    windows = lambda: {w["id"]: [box for box in w["boxes"] if box[3] < 32000] for w in events.pop()}
    act(op="show", layer="front", x=5000, y="10")
    assert windows() == {"left": [[300, 40, 200, 200]], "left-front": [[1670, 10, 250, 131]]}, "on top, and never outside of its monitor"
    assert host.deck["desktop"]["pages"][0]["widgets"][0]["x"] == 40, "its settings stay"
    assert desktop.Desktop(host).moved["clock"]["x"] == 1670, "a restart keeps it there"
    act(op="toggle")
    assert windows() == {"left": [[300, 40, 200, 200]]} and mine.shared()["moved"]["clock"]["shown"] is False
    act(op="toggle", x="", y=None)
    assert windows() == {"left": [[40, 41, 250, 131], [300, 40, 200, 200]]}, "without a place, it has its own"
    act(op="show", x=0, y=0)
    changed = copy.deepcopy(emptied)
    changed["desktop"]["pages"][0]["widgets"][0]["x"] = 80
    host.set_deck(changed)
    assert windows()["left"][0] == [80, 41, 250, 131] and not mine.moved, "moved in the editor, it goes where the editor says"
    act(op="through")
    assert mine.moved["clock"]["through"] is True and "shown" not in mine.moved["clock"], "only its clicks change"
    act(op="hide")
    act(op="toggle")
    assert mine.moved["clock"]["through"] and mine.moved["clock"]["shown"], "shown again, it keeps them"
    act(op="click")
    assert mine.moved["clock"]["through"] is False
    clicks = copy.deepcopy(changed)
    clicks["desktop"]["pages"][0]["widgets"][0]["through"] = True
    host.set_deck(clicks)
    assert not mine.moved, "changed in the editor, its settings count again"
    host.set_deck(changed)
    events.clear()
    act(op="hide")
    act(op="back")
    assert windows()["left"][0] == [80, 41, 250, 131] and not mine.moved
    for wrong in ({"widget": "nobody"}, {"x": "left"}):
        try:
            act(**wrong)
        except ValueError:
            continue
        raise AssertionError(wrong)
    assert not mine.moved, "a place that is not a number changes nothing"
    host.set_deck(emptied)
    events.clear()
    host.settings["port"] = 47601
    await mine.open()
    assert ":47601/" in events.pop()[0]["url"], "the windows follow the server to its new port"
    mine.told("failed layer_shell")
    assert mine.snapshot()["problem"] == "layer_shell"
    mine.told("ok")
    now = mine.snapshot()
    assert now["problem"] is None and [m["page"] for m in now["monitors"]] == ["right", "left"]
    events.clear()
    await mine.change({"on": False})
    assert events == [[]], "off closes every window"

asyncio.run(windows())


async def assistant():
    from dashhub.ai.assistant import Assistant

    said = lambda out: json.loads(out["content"][0]["text"])
    host.set_deck({**cfg, "desktop": {"pages": cfg["desktop"]["pages"][:1]}})
    host.desktop.monitors = there(LEFT, RIGHT)
    ai = Assistant(host)
    ai._level = lambda: 2
    assert said(await ai._call("get_deck", {}))["desktop"].startswith("Off")
    host.desktop.options = {**host.desktop.options, "on": True}
    seen = said(await ai._call("get_deck", {}))["desktop"]
    assert [(p["name"], p["pixels"]) for p in seen] == [("LG", [1920, 1032]), ("Dell", [2560, 1392])] and seen[0]["id"] == "left"
    assert "Dell" in ai._context("path-2", None).split("open in the editor")[1], "it knows the monitor the owner looks at, even an empty one"
    added = said(await ai._call("add_widgets", {"page": seen[1]["id"], "widgets": [{"type": "clock", "x": 2296, "y": 16, "opacity": 0}, {"type": "button", "label": "A", "actions": []}]}))
    added = added["added"] if isinstance(added, dict) else added
    assert (added[0]["x"], added[1]["w"], added[1]["h"], added[1]["x"]) == (2296, 120, 120, 16), "in pixels, at the size a screen gives them"
    kept = next(p for p in host.deck["desktop"]["pages"] if p["monitor"]["id"] == "path-2")
    assert len(kept["widgets"]) == 2 and kept["id"] == seen[1]["id"] and [p["id"] for p in host.deck["pages"]] == ["home", "sd"]
    assert (await ai._call("add_widgets", {"page": kept["id"], "widgets": [{"type": "clock", "x": 0, "y": 0, "w": 4, "h": 2}]})).get("isError"), "units of the screens are refused"
    await ai._call("update_widget", {"id": added[0]["id"], "changes": {"accent": "#112233"}})
    kept = next(p for p in host.deck["desktop"]["pages"] if p["monitor"]["id"] == "path-2")
    assert [w["id"] for w in kept["widgets"]] == [w["id"] for w in added], "a widget that changes stays under the same ones"
    await ai._call("update_widget", {"id": added[1]["id"], "page": "home"})
    assert next(p for p in host.deck["pages"] if p["id"] == "home")["widgets"][0]["w"] == 2, "back in units on a screen"
    assert (await ai._call("remove_page", {"page": "left"})).get("isError") and host.deck["desktop"]["pages"][0]["id"] == "left"

asyncio.run(assistant())


async def backup():
    host.set_deck(cfg)
    deck.backup({"pages": [{"id": "before", "widgets": []}], "desktop": {"pages": [copy.deepcopy(pages[1])]}})
    await onboarding.restore_backup(SimpleNamespace(app=app, remote="127.0.0.1", headers={}, query={}, cookies={}))
    assert [p["id"] for p in host.deck["pages"]] == ["before"] and host.deck["desktop"] == cfg["desktop"], "going back to other pages keeps the desktop"

asyncio.run(backup())


# Linux
from dashhub.platform.linux import desktop as linux  # noqa: E402

assert linux.seen((0, 0, 1920, 1080), []) and not linux.seen((0, 0, 1920, 1080), [(0, 0, 1920, 1080)])
assert not linux.seen((0, 30, 1920, 1050), [(10, 40, 945, 1030), (965, 40, 945, 1030)]), "two tiled windows cover a monitor, gaps and all"
assert linux.seen((0, 0, 1920, 1080), [(0, 0, 1920, 900)]) == [(0, 900, 1920, 180)]
look = linux.gsettings_look("""org.gnome.desktop.background picture-uri 'file:///usr/share/a%20b.jpg'
org.gnome.desktop.background picture-options 'zoom'
org.gnome.desktop.background primary-color '#023c88'""")
assert look == {"uri": "file:///usr/share/a%20b.jpg", "dark": "", "position": "fill", "color": "#023c88"}
assert linux.kde_looks("""[Containments][1]
lastScreen=0
[Containments][1][Wallpaper][org.kde.image][General]
Image=/usr/share/wallpapers/Next/
FillMode=2
[Containments][9][Wallpaper][org.kde.image][General]
Image=/old.jpg""") == {0: {"Image": "/usr/share/wallpapers/Next/", "FillMode": "2"}}
assert linux.swaybg_looks(["swaybg", "-o", "*", "-i", "/a.png", "-m", "fill", "-o", "DP-1", "-c", "#112233"]) == {
    "*": {"path": "/a.png", "position": "fill"}, "DP-1": {"color": "#112233"}}


async def covered():
    events, told, ended = [], [], []

    async def monitors():
        return there(LEFT, RIGHT)

    host.set_deck(cfg)
    base._managed_event = lambda event, **details: events.append((event, details))
    desktop.system = lambda: SimpleNamespace(monitors=monitors, problem=lambda: None, watch=lambda cover: told.append(cover) or (lambda: ended.append(1)))
    mine = host.desktop
    await mine.change({"on": True})
    await mine.refresh()
    events.clear()
    told[0]({next(iter(mine.held()))})
    assert sorted(d["on"] for _, d in events) == [False, True] and all(e == "desktop-rest" for e, _ in events)
    await mine.change({"on": False})
    assert ended == [1], "nothing is followed once the desktop is off"

asyncio.run(covered())


async def silent():
    replies, told = [None, RuntimeError("core.win_kwin_silent"), RuntimeError("core.win_kwin_silent"), None], []
    screen, window = {"id": "a", "work": (0, 0, 1920, 1080)}, {"rect": (0, 0, 1920, 1080), "state": "max"}

    async def snapshot():
        reply = replies.pop(0) if replies else None
        if reply:
            raise reply
        return [screen], [window]

    kept = linux.windowing, linux.EVERY
    linux.windowing, linux.EVERY = SimpleNamespace(snapshot=snapshot, watch=lambda wake: None), 0.01
    end = linux.watch(told.append)
    for _ in range(500):
        if len(told) > 2:
            break
        await asyncio.sleep(0.01)
    end()
    linux.windowing, linux.EVERY = kept
    assert told == [{"a"}, set(), {"a"}], "a desktop that does not answer once is still followed"

asyncio.run(silent())


async def uncovered():
    told, wakes, reads = [], [], []
    screen, window = {"id": "a", "work": (0, 0, 1920, 1080)}, {"rect": (0, 0, 1920, 1080), "state": "max"}

    async def snapshot():
        reads.append(1)
        if len(reads) > 1:
            return [screen], []
        # The window closes while it is still being read.
        wakes[0]()
        return [screen], [window]

    kept = linux.windowing
    linux.windowing = SimpleNamespace(snapshot=snapshot, watch=wakes.append)
    end = linux.watch(told.append)
    for _ in range(100):
        if len(told) > 1:
            break
        await asyncio.sleep(0.02)
    end()
    linux.windowing = kept
    assert told == [{"a"}, set()], "what moves during a look is not left for the next one"

asyncio.run(uncovered())
print("ok")

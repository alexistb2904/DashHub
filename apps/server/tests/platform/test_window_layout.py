import asyncio
import json
import os
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = str(Path(tempfile.mkdtemp()).resolve())
sys.path.insert(0, str(SERVER))

from aiohttp import web  # noqa: E402

from _windows import LEFT, MAIN, SCREENS, Desk, Host, Pc, refuses, until, window  # noqa: E402
from dashhub.api import button  # noqa: E402
from dashhub.extensions.host import Host as RealHost  # noqa: E402
from dashhub.hosting import permissions  # noqa: E402
from dashhub.platform.pc import windowing  # noqa: E402
from dashhub.platform.pc.integration import PcIntegration  # noqa: E402


def geometry():
    work = MAIN["work"]
    left, right = (windowing.zone(p, work, None) for p in ("left", "right"))
    assert left == (0, 0, 1280, 1392) and right == (1280, 0, 1280, 1392)
    thirds = [windowing.zone(p, work, None) for p in ("left-third", "center-third", "right-third")]
    assert thirds[0][0] == 0 and all(a[0] + a[2] == b[0] for a, b in zip(thirds, thirds[1:])) and thirds[2][0] + thirds[2][2] == 2560
    assert windowing.zone("left-two-thirds", work, None)[2] + thirds[2][2] == 2560
    assert windowing.zone("bottom-right", LEFT["work"], None) == (-960, 968, 960, 516)
    assert windowing.zone("center", work, (0, 0, 1000, 500)) == (780, 446, 1000, 500)
    assert windowing.zone("height", work, (2400, 200, 600, 300)) == (1960, 0, 600, 1392)
    assert set(windowing.ZONES) < {p for p, _ in windowing.PLACES}

    w = window("1", "a.exe", rect=(1280, 0, 1280, 1392))
    assert windowing.monitor_of((-100, 500, 500, 100), SCREENS) is MAIN and windowing.monitor_of((9000, 0, 10, 10), SCREENS) is MAIN
    assert windowing.plan(w, "", "next", SCREENS)["rect"] == (-960, 452, 960, 1032), "the right half stays the right half"
    assert windowing.plan(w, "", "previous", SCREENS)["work"] == LEFT["work"] and windowing.plan(w, "", "", SCREENS) is None
    assert windowing.plan(w, "", "next", [MAIN]) is None
    assert windowing.plan(w, "left", LEFT["id"], SCREENS)["rect"] == (-1920, 452, 960, 1032)
    assert windowing.plan(w, "left", "1", SCREENS)["work"] == LEFT["work"]
    assert windowing.plan(w, "max", "", SCREENS) == {"id": "1", "state": "max", "rect": None, "work": MAIN["work"]}
    big = window("2", "a.exe", rect=(100, 100, 800, 600), state="max", on=(-1920, 452, 1920, 1032))
    assert windowing.plan(big, "", "next", SCREENS)["state"] == "max" and windowing.plan(big, "", "next", SCREENS)["work"] == MAIN["work"]
    filled = window("3", "a.exe", rect=(0, 0, 2560, 1392), state="max")
    assert windowing.plan(filled, "center", "", SCREENS)["rect"] == (384, 209, 1792, 974), "a window that fills the screen would not look centered"
    for wrong, monitor, text in (("sideways", "", "core.win_no_place"), ("left", "unplugged", "core.win_no_screen")):
        try:
            windowing.plan(w, wrong, monitor, SCREENS)
            raise AssertionError("accepted")
        except RuntimeError as e:
            assert str(e) == text


def layouts():
    salt = "a1b2c3"
    notes = [window(f"{n}", "notes.exe", title, cls=cls) for n, (title, cls) in enumerate((("Shopping", "Main"), ("Work plan", "Main"), ("Find", "Dialog")))]
    saved = [windowing.remember(w, SCREENS, salt) for w in notes]
    assert "Shopping" not in json.dumps(saved) and "Work plan" not in json.dumps(saved), "titles are private"
    later = [window("91", "notes.exe", "Find", cls="Dialog"), window("92", "notes.exe", "Work plan"), window("93", "notes.exe", "Groceries"),
             window("94", "other.exe", "Shopping")]
    assert {n: w["id"] for n, w in windowing.match(saved, later, salt).items()} == {0: "93", 1: "92", 2: "91"}
    assert {n: w["id"] for n, w in windowing.match(saved, notes, salt).items()} == {0: "0", 1: "1", 2: "2"}

    far = windowing.remember(window("5", "a.exe", rect=(-1920, 452, 960, 1032)), SCREENS, salt)
    assert far["monitor"] == LEFT["id"] and windowing.recall(far, SCREENS)["rect"] == (-1920, 452, 960, 1032)
    assert windowing.recall(far, [MAIN])["rect"] == (0, 0, 1280, 1392), "a screen that is gone: same place on the main one"
    assert windowing.shown_title("⠹ Building") == "Building" and windowing.shown_title("● notes.md") == "notes.md"
    assert windowing.shown_title("(3) Inbox") == "(3) Inbox" and len(windowing.shown_title("x" * 500)) == windowing.MAX_TITLE


async def actions():
    host = Host()
    pc = Pc(host, None)
    pc.config = {}
    chat, mail, code = window("11", "chat.exe", "#general", active=True), window("12", "mail.exe", "Inbox 4471"), window("13", "code.exe", state="min")
    second = window("14", "chat.exe", "#random")
    desk = Desk(chat, mail, second, code)
    windowing.backend = lambda: desk
    await pc.start()
    try:
        await pc.window_place(place="left")
        assert chat["rect"] == (0, 0, 1280, 1392)
        await pc.window_place(app="Mail", place="max", monitor=LEFT["id"])
        assert mail["state"] == "max" and mail["rect"][0] < 0
        await refuses(pc.window_place(app="absent.exe"), "absent has no open window")
        desk.refused["mail.exe"] = "core.win_admin"
        await refuses(pc.window_place(app="mail.exe", place="left"), "administrator")
        desk.refused.clear()

        await pc.window_focus(path="C:/apps/mail.exe")
        assert mail["active"] and not pc.opened
        await pc.window_focus(path="C:/apps/chat.exe")
        assert chat["active"]
        desk.windows.sort(key=lambda w: not w["active"])
        await pc.window_focus(path="C:/apps/chat.exe")
        assert second["active"], "a second press shows the next window of the app"
        desk.windows.sort(key=lambda w: not w["active"])
        await pc.window_focus(path="C:/apps/chat.exe", again="min")
        assert second["state"] == "min"
        await pc.window_focus(path="C:/apps/fresh.exe")
        assert pc.opened == [("C:/apps/fresh.exe", "open")], "closed, so it opens once"
        await refuses(pc.window_focus(process="never.exe", then=[{"do": "keyboard.hotkey", "keys": "esc"}]), "never has no open window")
        assert not host.ran, "a key for a closed app goes nowhere"
        await pc.window_focus(process="mail.exe", again="", then=[{"do": "keyboard.hotkey", "keys": "esc"}])
        assert mail["active"] and host.ran == [[{"do": "keyboard.hotkey", "keys": "esc"}]], "the key follows the window"
        with mock.patch.object(desk, "focus", mock.AsyncMock()):
            await refuses(pc.window_focus(process="chat.exe", again="", then=[{"do": "keyboard.hotkey", "keys": "esc"}]), "refused")
        assert len(host.ran) == 1, "a window that stayed behind gets no key either"
        await refuses(pc.window_focus(), "Choose an app")

        await pc.window_top(app="mail.exe")
        assert mail["top"]
        await pc.window_top(app="mail.exe", turn="on")
        assert mail["top"]
        await pc.window_top(app="mail.exe")
        assert not mail["top"]
        await pc.window_tap(id="12")
        assert mail["active"]
        await pc.window_tap(id="12")
        assert mail["state"] == "min"
        await refuses(pc.window_tap(id="999"), "closed")

        # Layouts
        desk.windows = [chat, mail, code]
        chat.update(rect=(0, 0, 1280, 1392), on=(0, 0, 1280, 1392), state="normal")
        mail.update(rect=(1280, 0, 1280, 1392), on=(1280, 0, 1280, 1392), state="normal", top=True)
        await refuses(pc.layout_save(name="  "), "name")
        await pc.layout_save(name=" Work ")
        stored = await pc.storage.get("layouts")
        assert list(stored) == ["Work"] and "Inbox 4471" not in json.dumps(stored) and host.said[-1][1] == "Layout saved: Work", host.said
        chat.update(rect=(10, 10, 300, 300), on=(10, 10, 300, 300))
        mail.update(state="max", top=False)
        desk.asked.clear()
        assert await pc.layout_restore(name="Work") == {"errors": []}
        assert chat["rect"] == (0, 0, 1280, 1392) and mail["state"] == "normal" and mail["top"]
        assert [len(jobs) for jobs in desk.asked] == [2], "one request, and nothing for the window already in place"
        await pc.layout_restore(name="Work")
        assert len(desk.asked) == 1

        chat.update(rect=(10, 10, 300, 300), on=(10, 10, 300, 300))
        desk.refused["chat.exe"] = "core.win_admin"
        errors = (await pc.layout_restore(name="Work"))["errors"]
        assert len(errors) == 1 and errors[0].startswith("Chat: "), errors
        desk.refused.clear()

        windowing.OPEN_STEP = 0.02
        layout = (await pc.storage.get("layouts"))["Work"]
        layout["windows"].append({**layout["windows"][0], "id": "77", "app": "broken.exe", "exe": "C:/broken.exe", "name": "Broken"})
        layout["windows"].append({**layout["windows"][0], "id": "78", "app": "gone.exe", "exe": "C:/gone.exe", "name": "Gone"})
        await pc.storage.set("layouts", {"Work": layout})
        desk.windows, pc.opened = [chat], []
        await pc.layout_restore(name="Work", launch=True)
        await asyncio.wait_for(pc.opening, 10)
        placed = next(w for w in desk.windows if w["app"] == "mail.exe")
        assert placed["rect"] == (1280, 0, 1280, 1392) and placed["top"], placed
        assert sorted(pc.opened) == [("C:/broken.exe", "open"), ("C:/links/code.exe", "open"), ("C:/mail.exe", "open")]
        assert host.said[-1][1:3] == ("Some apps didn't open", "Broken, Gone"), host.said[-1]
        desk.windows = []
        await refuses(pc.layout_restore(name="Work"), "None of the windows")
        await refuses(pc.layout_restore(name="Gone"), "No layout is called")
        await pc.layout_delete(name="Work")
        assert await pc.storage.get("layouts") == {}
    finally:
        await pc.stop()


async def listing():
    host = Host()
    pc = Pc(host, None)
    pc.config = {}
    desk = Desk(window("21", "zed.exe", "⠹ secret-report-9914.txt", active=True), window("22", "app.exe", "Two", state="min"))
    windowing.backend = lambda: desk
    windowing.SETTLE, windowing.SPACING = 0.01, 0.05
    await pc.start()
    try:
        pc.windowing_sync()
        host.usage.types = frozenset({windowing.WIDGET})
        pc.windowing_sync()
        assert pc.follow is None and desk.reads == 0, "nothing is read for a widget no screen shows"
        host.shown = True
        pc.windowing_sync()
        await until(lambda: "windows_open" in host.state)
        shown = host.state["windows_open"]
        assert shown == {"list": [{"id": "22", "app": "app.exe", "name": "App", "title": "Two", "min": True, "active": False},
                                  {"id": "21", "app": "zed.exe", "name": "Zed", "title": "secret-report-9914.txt", "min": False, "active": True}]}
        assert "9914" not in json.dumps(pc.redact("windows_open", shown)) and "9914" in json.dumps(shown)
        assert pc.redact("windows", {"a": 1}) == {"a": 1}
        assert not permissions.shared_state({"windows": {"volume": 1}, "windows_open": shown}).get("windows_open"), "never sent with the PC's status"

        await until(lambda: desk.wake)
        reads = desk.reads
        await asyncio.sleep(0.3)
        assert desk.reads == reads, "no poll between two events"
        desk.windows.append(window("23", "new.exe"))
        for _ in range(500):
            desk.wake()
        await until(lambda: len(host.state["windows_open"]["list"]) == 3)
        assert desk.reads <= reads + 5, "a burst of events is read together"
        desk.windows += [window(f"4{n}", f"many{n}.exe") for n in range(100)]
        desk.wake()
        await until(lambda: len(host.state["windows_open"]["list"]) == windowing.MAX_SHOWN)

        host.shown = False
        desk.wake()
        await until(lambda: pc.follow.done())
        assert desk.closed == 1

        async def broken():
            raise RuntimeError("core.win_gnome")
        desk.snapshot, host.shown = broken, True
        pc.windowing_sync()
        await until(lambda: host.state["windows_open"].get("note"))
        assert "Window Calls" in host.state["windows_open"]["note"]
        host.usage.types = frozenset()
        pc.windowing_sync()
        assert host.state["windows_open"] is None, "a widget taken off the page leaves no titles behind"
    finally:
        await pc.stop()
    assert pc.follow is None


def monitors():
    keys = windowing.monitor_keys([{**MAIN, "id": "b", "name": "LG Ultra"}, {**LEFT, "id": "a", "name": "LG Ultra"}])
    assert keys == {"a": "lg_ultra", "b": "lg_ultra_2"}, "two monitors of one model keep their own name"
    full = window("1", "game.exe", rect=(0, 0, 2560, 1392), state="max", active=True)
    small = window("2", "note.exe", rect=(-1800, 500, 400, 300))
    said = windowing.desktops(SCREENS, [full, window("3", "back.exe"), small])
    assert said == {"big": {"name": "Big", "visible": False, "windows": 2, "focused": True, "app": "game.exe"},
                    "small": {"name": "Small", "visible": True, "windows": 1, "focused": False, "app": "note.exe"}}, said
    for gone in ({**full, "state": "min"}, {**full, "under": True}):
        assert windowing.desktops(SCREENS, [gone])["big"] == {"name": "Big", "visible": True, "windows": 0, "focused": False, "app": ""}


async def followed():
    host = Host()
    pc = Pc(host, None)
    pc.config = {}
    desk = Desk(window("21", "zed.exe", active=True))
    windowing.backend = lambda: desk
    windowing.SETTLE = 0.01
    await pc.start()
    try:
        host.shown = True
        pc.windowing_sync()
        assert pc.follow is None, "nothing is read while nothing asks for it"
        host.shown, host.usage.words = False, frozenset({"windows_desktops"})
        pc.windowing_sync()
        assert pc.follow is None, "nor for a widget no screen shows"
        host.usage.unseen = frozenset({"windows"})
        pc.windowing_sync()
        await until(lambda: host.state.get("windows_desktops"))
        assert host.state["windows_desktops"]["big"]["visible"] and "windows_open" not in host.state, "an automation needs no screen"
        desk.windows = [window("22", "game.exe", rect=(0, 0, 2560, 1392))]
        await until(lambda: desk.wake)
        desk.wake()
        await until(lambda: not host.state["windows_desktops"]["big"]["visible"])
        host.usage.words = frozenset()
        desk.wake()
        await until(lambda: pc.follow.done())
        pc.windowing_sync()
        assert host.state["windows_desktops"] is None
    finally:
        await pc.stop()


async def pickers():
    host = Host()
    pc = Pc(host, None)
    pc.config = {}
    desk = Desk(window("31", "zed.exe", "private-title-5520"), window("32", "zed.exe"))
    windowing.backend = lambda: desk
    await pc.start()
    req = {"role": "control"}

    class Request(dict):
        app, query = {"apps": [{"name": "Zed", "process": "Zed.exe"}, {"name": "Paint", "process": "mspaint.exe"}]}, {}

    routes = {name: handler for _, name, handler in pc.pc_routes()}
    try:
        got = json.loads((await routes["window_apps"](Request(req))).text)
        assert [o["value"] for o in got] == ["", "zed.exe", "mspaint.exe"] and "5520" not in json.dumps(got)
        got = json.loads((await routes["window_screens"](Request(req))).text)
        assert [o["value"] for o in got] == ["", "next", "previous", LEFT["id"], MAIN["id"]] and got[4]["label"] == "2. Big (2560x1440)"
        await pc.layout_save(name="Desk")
        assert [o["value"] for o in json.loads((await routes["window_layouts"](Request(req))).text)] == ["Desk"]
        for name in ("window_apps", "window_screens", "window_layouts"):
            try:
                await routes[name](Request(role="view"))
                raise AssertionError(f"{name}: a view-only screen got it")
            except web.HTTPForbidden:
                pass

        async def broken():
            raise RuntimeError("core.win_unsupported")
        desk.snapshot = broken
        try:
            await routes["window_screens"](Request(req))
            raise AssertionError("no reason given")
        except web.HTTPServiceUnavailable as e:
            assert "X11" in e.text
    finally:
        await pc.stop()


def declared():
    pc = Pc(Host(), None)
    metas = {key: meta for key, (meta, _) in pc.declared("action").items() if key.startswith(("window_", "layout_"))}
    assert set(metas) == {"window_place", "window_focus", "window_top", "window_tap", "layout_save", "layout_restore", "layout_delete"}
    assert metas["window_tap"]["hidden"]
    widget = next(w for w in PcIntegration.widgets if w["type"] == windowing.WIDGET)
    assert widget["may"] == ["windows.window_tap"]
    for preset in windowing.PRESETS:
        for step in preset["widget"]["actions"]:
            assert step["do"].removeprefix("windows.") in metas
    assert all(permissions.right_for(f"windows.{key}") for key in metas)
    for key in ("window_focus", "layout_restore"):
        assert not permissions.allowed(permissions.DEFAULT, f"windows.{key}", {"launch": True}), f"{key} starts programs"
    assert permissions.allowed(permissions.DEFAULT, "windows.window_place")

    stop, own = button("a", "power", "nas.power", what="shutdown"), button("b", "power", "nas.power", what="restart")
    own["widget"]["confirm"] = "hold"
    plain = button("c", "play", "nas.wake")
    fake = types.SimpleNamespace(id="nas", icon="disk", declared=lambda _: {}, presets=[stop, own, plain])
    assert [p["widget"].get("confirm") for p in RealHost._presets(fake)] == ["tap", "hold", None], "a ready-made button that stops something asks first"
    assert "confirm" not in stop["widget"]


async def main():
    await actions()
    await listing()
    await followed()
    await pickers()


geometry()
layouts()
declared()
monitors()
asyncio.run(main())

print("window layout: ok")

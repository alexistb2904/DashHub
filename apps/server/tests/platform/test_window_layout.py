import asyncio
import json
import os
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock

os.environ["DASHHUB_DATA"] = str(Path(tempfile.mkdtemp()).resolve())

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))


from aiohttp import web  # noqa: E402

from dashhub.hosting import permissions
from dashhub.dashboard import profiles  # noqa: E402
from dashhub.api import Plugin, button  # noqa: E402
from dashhub.extensions.host import Host as RealHost  # noqa: E402
from dashhub.platform.linux import windowing as linux  # noqa: E402
from dashhub.platform.pc import windowing  # noqa: E402
from dashhub.platform.pc.integration import PcIntegration  # noqa: E402

LEFT = {"id": "screen-left-7781", "name": "Small", "area": (-1920, 452, 1920, 1080), "work": (-1920, 452, 1920, 1032), "primary": False}
MAIN = {"id": "screen-main-7782", "name": "Big", "area": (0, 0, 2560, 1440), "work": (0, 0, 2560, 1392), "primary": True}
SCREENS = [LEFT, MAIN]


def window(id, app, title="", rect=(100, 100, 800, 600), state="normal", active=False, top=False, cls="Main", on=None):
    return {"id": id, "app": app, "exe": f"C:/{app}", "name": app.removesuffix(".exe").title(), "title": title, "cls": cls, "state": state,
            "top": top, "active": active, "rect": rect, "on": on or rect}


class Desk:
    """A fake desktop with the functions each system has."""
    ON_TOP, REFRESH = True, 30

    def __init__(self, *windows):
        self.windows, self.screens, self.asked, self.refused, self.reads, self.wake, self.closed = list(windows), SCREENS, [], {}, 0, None, 0

    def get(self, id):
        return next(w for w in self.windows if w["id"] == id)

    async def snapshot(self):
        self.reads += 1
        return self.screens, [dict(w) for w in self.windows]

    async def apply(self, jobs):
        self.asked.append(jobs)
        out = []
        for job in jobs:
            w = self.get(job["id"])
            out.append(self.refused.get(w["app"]))
            if not out[-1]:
                w["state"] = job["state"]
                if job["rect"]:
                    w["rect"] = w["on"] = tuple(job["rect"])
        return out

    async def focus(self, id):
        for w in self.windows:
            w["active"] = w["id"] == id

    async def keep_on_top(self, id, on):
        self.get(id)["top"] = on

    def start_paths(self, items):
        return {"code.exe": "C:/links/code.exe", "gone.exe": None}

    def watch(self, wake):
        self.wake = wake

        def close():
            self.closed += 1
        return close


class Usage:
    def __init__(self):
        self.types = frozenset()

    def reads(self, *_, **__):
        return False

    def changed(self):
        pass


class Host:
    def __init__(self):
        self.state, self.data, self.usage, self.shown, self.said, self.deck, self.ran = {}, Path(os.environ["DASHHUB_DATA"]), Usage(), False, [], {}, []

    def watched(self):
        return self.shown

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass

    async def run(self, actions):
        self.ran.append(actions)
        return {"client": [], "errors": []}

    def notify(self, *args, **_):
        self.said.append(args)


class Pc(PcIntegration, Plugin):
    id = "windows"

    async def start(self):
        self.apps, self.opened = types.SimpleNamespace(process_of=lambda path, process="": (process or os.path.basename(path or "")).lower()), []
        await self.pc_start()

    async def stop(self):
        await self.pc_stop()

    async def app(self, path="", args="", process="", mode="toggle"):
        self.opened.append((path, mode))
        if "broken" in path:
            raise OSError("no such file")
        windowing.backend().windows.append(window(f"new-{len(self.opened)}", os.path.basename(path), rect=(0, 0, 300, 300)))


async def refuses(work, text):
    try:
        await work
    except RuntimeError as e:
        assert text in str(e), e
        return
    raise AssertionError(f"accepted, expected: {text}")


async def until(check, seconds=10):
    for _ in range(int(seconds * 50)):
        if check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("timed out")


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


# Linux: what each desktop answers, read without that desktop

def linux_parsing():
    listed = " 0: +*eDP-1 1920/344x1080/193+0+360  eDP-1\n 1: +HDMI-1 2560/597x1440/336+1920+0  HDMI-1\n"
    assert linux.parse_xrandr("Monitors: 2\n" + listed) == [("eDP-1", (0, 360, 1920, 1080), True), ("HDMI-1", (1920, 0, 2560, 1440), False)]
    root = (4480, 1440)
    bottom, side = [0, 0, 0, 40, 0, 0, 0, 0, 0, 0, 0, 1919], [0, 60, 0, 0, 0, 0, 0, 1439, 0, 0, 0, 0]
    assert linux.without_bars((0, 360, 1920, 1080), [bottom, side], root) == (0, 360, 1920, 1040)
    assert linux.without_bars((1920, 0, 2560, 1440), [bottom, side], root) == (1920, 0, 2500, 1440)

    tree = {"type": "root", "nodes": [{"type": "output", "nodes": [
        {"type": "workspace", "name": "1", "nodes": [{"type": "con", "id": 5, "pid": 999999991, "app_id": "foot", "name": "shell", "focused": True,
                                                      "rect": {"x": 0, "y": 30, "width": 960, "height": 1050}}],
         "floating_nodes": [{"type": "floating_con", "id": 6, "pid": 999999992, "window_properties": {"class": "Gimp"}, "name": "Gimp",
                             "rect": {"x": 10, "y": 40, "width": 300, "height": 200}}]},
        {"type": "workspace", "name": "2", "nodes": [{"type": "con", "id": 7, "pid": 999999993, "rect": {"x": 0, "y": 0, "width": 1, "height": 1}}]}]}]}
    found = linux.sway_windows(tree, [{"name": "1", "visible": True}, {"name": "2", "visible": False}])
    assert [(w["id"], w["app"], w["active"]) for w in found] == [("5", "foot", True), ("6", "gimp", False)]

    clients = [{"address": "0x55aa", "mapped": True, "hidden": False, "workspace": {"name": "1"}, "class": "org.kde.dolphin", "title": "Home", "pid": 0,
                "at": [10, 20], "size": [300, 400], "focusHistoryID": 1},
               {"address": "0x55bb", "mapped": True, "hidden": False, "workspace": {"name": "1"}, "class": "kitty", "title": "", "pid": 0,
                "at": [0, 0], "size": [10, 10], "focusHistoryID": 0},
               {"address": "0x55cc", "mapped": True, "hidden": False, "workspace": {"name": "9"}, "class": "x", "pid": 0, "at": [0, 0], "size": [1, 1]}]
    found = linux._hypr_windows(clients, {"1"})
    assert [(w["id"], w["name"], w["rect"], w["active"]) for w in found] == [("0x55bb", "Kitty", (0, 0, 10, 10), True), ("0x55aa", "Dolphin", (10, 20, 300, 400), False)]

    kept = linux.xdg.applications, linux.xdg.read_entry, linux.xdg.which
    linux.xdg.applications = lambda: [{"path": f"/apps/{stem}.desktop", "process": process} for stem, process in
                                      (("google-chrome", "google-chrome-stable"), ("com.spotify.Client", "com.spotify.Client"), ("gimp", "gimp-3.0"))]
    linux.xdg.read_entry = lambda path: {"StartupWMClass": "Spotify"} if "spotify" in path else {}
    linux.xdg.which = lambda name: None
    try:
        assert linux.start_paths({app: {"exe": app, "cls": cls} for app, cls in (("chrome", "Google-chrome"), ("spotify", "Spotify"), ("gimp-3.0", ""), ("odd", "Odd"))}) == {
            "chrome": "/apps/google-chrome.desktop", "spotify": "/apps/com.spotify.Client.desktop", "gimp-3.0": "/apps/gimp.desktop", "odd": None}
    finally:
        linux.xdg.applications, linux.xdg.read_entry, linux.xdg.which = kept
    assert linux._window(1, 0, "", "private-title-3307", (0, 0, 1, 1))["name"] == "", "a title is never the name: view-only screens get the name"

    current = (1, [(("DP-1", "DEL", "U2720Q", "s"), [("m", 3840, 2160, 60.0, 2.0, [2.0], {"is-current": True})], {"display-name": "Dell 27"})],
               [(0, 0, 2.0, 0, True, [("DP-1", "DEL", "U2720Q", "s")], {})], {"layout-mode": 1})
    screen = linux.gnome_monitors(current)[0]
    assert screen["name"] == "Dell 27" and screen["area"] == (0, 0, 1920, 1080) and screen["work"] == (0, 32, 1920, 1048)


async def tiled():
    sent = []

    async def arun(*args, **_):
        sent.append(args)
        return "ok" if args[0] == "swaymsg" or not args[-1].startswith("hl.") else "Invalid dispatcher"
    linux.xdg.arun = arun
    linux.KIND = "hyprland"
    job = {"id": "0x55aa", "state": "normal", "rect": (0, 0, 960, 1080), "work": (0, 0, 1920, 1080)}
    assert await linux.apply([job, {**job, "state": "min"}]) == [None, "core.win_no_min"]
    assert [a[2] for a in sent if not a[2].startswith("hl.")] == ["setfloating address:0x55aa", "resizewindowpixel exact 960 1080,address:0x55aa",
                                                                 "movewindowpixel exact 0 0,address:0x55aa"]
    linux.KIND = "sway"
    sent.clear()
    assert await linux.apply([{**job, "id": "5", "state": "max"}]) == [None]
    assert sent == [("swaymsg", "[con_id=5] floating enable, resize set 1920 px 1080 px, move absolute position 0 px 0 px")]
    linux.KIND = None
    await refuses(linux.snapshot(), "core.win_unsupported")


def kwin_script():
    import quickjs

    fake = """
    var sent, KWin = {MaximizeArea: 2, ScreenArea: 7}, desk = {}, out = {name: "DP-1", manufacturer: "Dell", model: "U27", geometry: {x: 0, y: 0, width: 1920, height: 1080}};
    function make(id, more) { return Object.assign({internalId: id, pid: 0, resourceClass: "app" + id, caption: "T" + id, frameGeometry: {x: 1.4, y: 2, width: 300, height: 200},
      normalWindow: true, skipTaskbar: false, minimized: false, keepAbove: false, maximizeMode: 0, desktops: [desk], onAllDesktops: false, moveable: true,
      setMaximize: function (v, h) { this.maximizeMode = v && h ? 3 : 0; }}, more); }
    var list = [make("{a}", {}), make("{b}", {maximizeMode: 3}), make("{c}", {skipTaskbar: true}), make("{d}", {desktops: [{}]})];
    var workspace = {windowList: function () { return list; }, stackingOrder: list, activeWindow: list[1], screens: [out], currentDesktop: desk,
      clientArea: function () { return {x: 0, y: 0, width: 1920, height: 1040}; }};
    function callDBus() { sent = Array.prototype.slice.call(arguments); }
    """
    context = quickjs.Context()
    context.eval(fake)

    def run(**request):
        context.eval("(function () {" + linux.KWIN_SCRIPT.replace("REQUEST", json.dumps({**request, "token": "token-8842"}), 1) + "})()")
        sent = json.loads(context.eval("JSON.stringify(sent)"))
        assert sent[:5] == ["com.dashhub.Windows", "/Windows", "com.dashhub.Windows", "Answer", "token-8842"]
        return json.loads(sent[5])

    monitors, windows = linux._kwin_read(run(do="list", max=60))
    assert monitors == [{"id": "DP-1", "name": "Dell U27", "area": (0, 0, 1920, 1080), "work": (0, 0, 1920, 1040), "primary": True}]
    assert [(w["id"], w["state"], w["active"], w["rect"]) for w in windows] == [("{b}", "max", True, (1, 2, 300, 200)), ("{a}", "normal", False, (1, 2, 300, 200))]
    work = [0, 0, 1920, 1040]
    assert run(do="apply", jobs=[{"id": "{b}", "state": "normal", "rect": [0, 0, 960, 1040], "work": work}, {"id": "{z}", "state": "min", "rect": None}]) == [None, "core.win_gone"]
    assert json.loads(context.eval("JSON.stringify([list[1].frameGeometry, list[1].maximizeMode])")) == [{"x": 0, "y": 0, "width": 960, "height": 1040}, 0]
    context.eval("list[0].minSize = {width: 1286, height: 700}")
    run(do="apply", jobs=[{"id": "{a}", "state": "normal", "rect": [960, 520, 960, 520], "work": work}])
    assert json.loads(context.eval("JSON.stringify(list[0].frameGeometry)")) == {"x": 634, "y": 340, "width": 1286, "height": 700}, "a minimum size stays on screen"
    assert run(do="focus", id="{a}") is None and context.eval("workspace.activeWindow == list[0]")
    assert run(do="top", id="{a}", on=True) is None and context.eval("list[0].keepAbove")


def macos():
    from dashhub.platform.macos import windowing as mac

    kept = {}
    point, size = ("point", (10.0, 20.0)), ("size", (300.0, 200.0))
    values = {("w", "AXPosition"): point, ("w", "AXSize"): size, ("w", "AXFullScreen"): False}
    ax = types.ModuleType("ApplicationServices")
    ax.kAXValueCGPointType, ax.kAXValueCGSizeType = "point", "size"
    ax.trusted = False
    ax.AXIsProcessTrusted = lambda: ax.trusted
    ax.AXUIElementCopyAttributeValue = lambda element, name, _: (0, values[element, name]) if (element, name) in values else (-25205, None)
    ax.AXValueGetValue = lambda value, kind, _: (True, types.SimpleNamespace(**dict(zip(("x", "y") if kind == "point" else ("width", "height"), value[1]))))
    ax.AXValueCreate = lambda kind, value: (kind, value)

    def write(element, name, value):
        kept[name] = values[element, name] = ("size", tuple(map(max, value[1], ax.least))) if name == "AXSize" else value
        return 0
    ax.least, ax.AXUIElementSetAttributeValue = (0, 0), write
    sys.modules["ApplicationServices"] = ax
    try:
        try:
            mac._ax()
            raise AssertionError("no permission, yet no error")
        except RuntimeError as e:
            assert str(e) == "core.win_mac_permission"
        ax.trusted = True
        assert mac._rect(ax, "w") == (10, 20, 300, 200)
        mac._known["1-9"] = "w", "app"
        assert mac._apply_one(ax, {"id": "1-9", "state": "normal", "rect": (0, 25, 720, 875), "work": (0, 25, 1440, 875)}) is None
        assert kept["AXPosition"] == ("point", (0, 25)) and kept["AXSize"] == ("size", (720, 875)) and kept["AXMinimized"] is False
        ax.least = 800, 0
        assert mac._apply_one(ax, {"id": "1-9", "state": "normal", "rect": (960, 25, 480, 875), "work": (0, 25, 1440, 875)}) is None
        assert kept["AXPosition"] == ("point", (640, 25)), "a minimum size stays on screen"
        assert mac._apply_one(ax, {"id": "gone", "state": "min", "rect": None, "work": None}) == "core.win_gone"
    finally:
        del sys.modules["ApplicationServices"]


def windows_parsing():
    if sys.platform != "win32":
        return
    from dashhub.platform.windows import windowing as real

    edid = bytearray(128)
    edid[72:90] = b"\0\0\0\xfc\0" + b"U2720Q\n      "
    assert real.edid_name(bytes(edid)) == "U2720Q" and real.edid_name(b"") == ""
    monitors, _ = real._snapshot()
    assert monitors and all(m["id"] and m["name"] and m["work"][2] > 0 for m in monitors)

    from unittest import mock

    import pywintypes
    from dashhub.platform.windows import builtin

    work, at = (0, 0, 1920, 1032), [100, 100, 1286, 749]

    def put(hwnd, after, x, y, wide, high, flags):
        at[:2] = x, y
    gui = mock.Mock(wraps=real.win32gui, error=pywintypes.error, SetWindowPos=put, GetWindowLong=lambda *_: 0)
    with mock.patch.multiple(real, win32gui=gui, _borders=lambda _: (0, 0, 0, 0), _visible=lambda _: (at[0], at[1], at[0] + at[2], at[1] + at[3])):
        for place, corner in (("left", (0, 141)), ("right", (634, 141)), ("left-third", (0, 141)), ("top", (317, 0)), ("bottom", (317, 283)), ("center", (317, 141))):
            real._move(1, windowing.zone(place, work, tuple(at)), work)
            assert tuple(at[:2]) == corner, ("a window of a fixed size stays on the screen", place, at)

    # A Store app: its name comes from its program, and a frame that is still empty is looked at again.
    process = lambda pid: mock.Mock(exe=lambda: {1: r"C:\Windows\System32\ApplicationFrameHost.exe", 2: r"C:\apps\Mail.exe"}[pid])
    inside = mock.Mock(side_effect=[1, 2])
    with mock.patch.multiple(real, _owners={}, _hosted=inside, win32process=mock.Mock(GetWindowThreadProcessId=lambda _: (0, 1))), mock.patch.object(real.psutil, "Process", process):
        assert real._owner(9)[0] == "applicationframehost.exe"
        assert real._owner(9) == real._owner(9) == ("mail.exe", r"C:\apps\Mail.exe", "Mail") and inside.call_count == 2

    def denied(*_):
        raise pywintypes.error(real.ACCESS_DENIED, "SetWindowPos", "")
    gui = mock.Mock(error=pywintypes.error, SetWindowPos=denied, IsWindow=lambda _: True, IsIconic=lambda _: True, GetForegroundWindow=lambda: 0)
    with mock.patch.multiple(real, win32gui=gui, win32api=mock.Mock(), user32=mock.Mock(IsHungAppWindow=lambda _: 0)):
        try:
            real.bring_forward(1)
            raise AssertionError("a window that stayed minimized was reported as shown")
        except RuntimeError as e:
            assert str(e) == "core.win_admin", e

    here = sys.executable
    links = [{"name": n, "path": f"{n}.lnk", "exe": exe, "process": exe.rsplit("\\", 1)[-1]} for n, exe in
             (("Chat", r"C:\Chat\Chat.exe"), ("Slack", r"C:\slack\Update.exe"), ("Moved", r"D:\new\moved.exe"), ("Script", here))]
    store = [("Mail help", "Acme.Mail_abc123!Help"), ("Mail", "Acme.Mail_abc123!App"), ("Other", "Acme.MailPro_abc123!App")]
    wanted = {"chat.exe": (r"C:\Chat\app-1.0.1\Chat.exe", "Chat.lnk"), "slack.exe": (r"C:\slack\app-4\slack.exe", "Slack.lnk"), "moved.exe": (r"C:\old\moved.exe", "Moved.lnk"),
              os.path.basename(here).lower(): (here, here), "unknown.exe": (r"C:\gone\unknown.exe", r"C:\gone\unknown.exe"),
              "mail.exe": (r"C:\Program Files\WindowsApps\Acme.Mail_1.2.0.0_x64__abc123\Mail.exe", r"shell:AppsFolder\Acme.Mail_abc123!App")}
    with mock.patch.object(builtin, "installed_apps", lambda: links), mock.patch.object(real, "_store_apps", lambda: store):
        found = real.start_paths({app: {"exe": exe, "name": app.removesuffix(".exe").title()} for app, (exe, _) in wanted.items()})
    assert found == {app: path for app, (_, path) in wanted.items()}, found


async def main():
    kept = windowing.backend
    await actions()
    await listing()
    await pickers()
    windowing.backend = kept
    await tiled()


geometry()
layouts()
declared()
linux_parsing()
kwin_script()
macos()
windows_parsing()
asyncio.run(main())
print("window layout: ok")

"""What each system answers about its windows, read without that system."""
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

from _windows import refuses  # noqa: E402
from dashhub.platform.linux import windowing as linux  # noqa: E402
from dashhub.platform.pc import windowing  # noqa: E402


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


linux_parsing()
kwin_script()
macos()
windows_parsing()
asyncio.run(tiled())

print("window systems: ok")

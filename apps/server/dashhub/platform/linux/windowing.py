import asyncio
import ctypes as C
import json
import re
import struct
import subprocess
import sys
import time
from pathlib import Path

from . import dbus
from .. import focus as front, xdg
from ..pc.windowing import inside

KIND = front.backend() if sys.platform.startswith("linux") else None
ON_TOP = KIND in ("x11", "kwin", "gnome")
REFRESH = 5 if KIND in ("kwin", "gnome") else 15
MAX_WINDOWS = 60
GNOME = ("org.gnome.Shell", "/org/gnome/Shell/Extensions/Windows", "org.gnome.Shell.Extensions.Windows")
DISPLAYS = ("org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig", "org.gnome.Mutter.DisplayConfig")
GNOME_BAR = 32
ABOVE_LAYER = 4
MIN_SIZE = 1 << 4


def _window(id, pid, cls, title, rect, state="normal", top=False, active=False):
    cls, name = str(cls or ""), front.name_of(pid)
    return {"id": str(id), "app": name or cls.lower(), "exe": name or cls.lower(), "name": cls.rsplit(".", 1)[-1].capitalize() or name,
            "title": str(title or "")[:1024], "cls": cls, "state": state, "top": top, "active": active, "rect": rect, "on": rect}


def _monitor(id, name, area, work, primary):
    return {"id": id, "name": name or id, "area": tuple(area), "work": tuple(work), "primary": primary}


# X11, through the messages every window manager answers (EWMH). libxcb is always there, xprop and wmctrl are not.

class _Geometry(C.Structure):
    _fields_ = [("head", C.c_uint8 * 8), ("root", C.c_uint32), ("x", C.c_int16), ("y", C.c_int16), ("wide", C.c_uint16), ("high", C.c_uint16)]


class _Point(C.Structure):
    _fields_ = [("head", C.c_uint8 * 8), ("child", C.c_uint32), ("x", C.c_int16), ("y", C.c_int16)]


class Display:
    REDIRECT = 1 << 20 | 1 << 19  # SubstructureRedirect | SubstructureNotify: the root window's messages for the window manager

    def __enter__(self):
        self.xcb, self.free = front._xcb()
        x, u32, ptr = self.xcb, C.c_uint32, C.c_void_p
        for name, result, args in (("get_geometry", u32, [ptr, u32]), ("get_geometry_reply", ptr, [ptr, u32, ptr]),
                                   ("translate_coordinates", u32, [ptr, u32, u32, C.c_int16, C.c_int16]),
                                   ("translate_coordinates_reply", ptr, [ptr, u32, ptr]),
                                   ("send_event", u32, [ptr, C.c_uint8, u32, u32, C.c_char_p]), ("flush", C.c_int, [ptr])):
            fn = getattr(x, f"xcb_{name}")
            fn.restype, fn.argtypes = result, args
        index = C.c_int()
        self.conn = x.xcb_connect(None, C.byref(index))
        if x.xcb_connection_has_error(self.conn):
            x.xcb_disconnect(self.conn)
            raise RuntimeError("core.win_unsupported")
        screen = x.xcb_setup_roots_iterator(x.xcb_get_setup(self.conn))
        for _ in range(index.value):
            x.xcb_screen_next(C.byref(screen))
        self.root, self.atoms = screen.screen[0], {}
        return self

    def __exit__(self, *_):
        self.xcb.xcb_disconnect(self.conn)

    def _reply(self, kind, cookie, shape):
        reply = getattr(self.xcb, f"xcb_{kind}_reply")(self.conn, cookie, None)
        if not reply:
            return None
        try:
            return shape.from_buffer_copy(C.string_at(reply, C.sizeof(shape)))
        finally:
            self.free(reply)

    def atom(self, name):
        if name not in self.atoms:
            reply = self.xcb.xcb_intern_atom_reply(self.conn, self.xcb.xcb_intern_atom(self.conn, 0, len(name), name.encode()), None)
            self.atoms[name] = C.c_uint32.from_address(reply + 8).value
            self.free(reply)
        return self.atoms[name]

    def raw(self, window, name):
        cookie = self.xcb.xcb_get_property(self.conn, 0, window, self.atom(name), 0, 0, 1024)
        reply = self.xcb.xcb_get_property_reply(self.conn, cookie, None)
        if not reply:
            return b""
        try:
            return C.string_at(self.xcb.xcb_get_property_value(reply), max(0, self.xcb.xcb_get_property_value_length(reply)))
        finally:
            self.free(reply)

    def numbers(self, window, name):
        data = self.raw(window, name)
        return [int.from_bytes(data[i:i + 4], sys.byteorder) for i in range(0, len(data) - 3, 4)]

    def text(self, window, *names):
        return next((data.rstrip(b"\0").decode("utf-8", "replace") for name in names if (data := self.raw(window, name))), "")

    def box(self, window):
        size = self._reply("get_geometry", self.xcb.xcb_get_geometry(self.conn, window), _Geometry)
        at = size and self._reply("translate_coordinates", self.xcb.xcb_translate_coordinates(self.conn, window, self.root, 0, 0), _Point)
        return (at.x, at.y, size.wide, size.high) if at else None

    def send(self, window, name, *values):
        values = [v & 0xFFFFFFFF for v in (*values, 0, 0, 0, 0, 0)[:5]]
        event = struct.pack("=BBHII5I", 33, 32, 0, window, self.atom(name), *values)
        self.xcb.xcb_send_event(self.conn, 0, self.root, self.REDIRECT, event)
        self.xcb.xcb_flush(self.conn)


def parse_xrandr(text):
    """`xrandr --listmonitors`: ` 0: +*eDP-1 1920/344x1080/193+0+0  eDP-1`."""
    out = []
    for primary, name, wide, high, x, y in re.findall(r"^\s*\d+:\s+\+?(\*?)(\S+)\s+(\d+)/\d+x(\d+)/\d+\+(-?\d+)\+(-?\d+)", text, re.M):
        out.append((name, (int(x), int(y), int(wide), int(high)), bool(primary)))
    return out


def without_bars(area, struts, root):
    """The part of a monitor the panels leave free. A strut counts from the edge of the whole desktop, so it only
    concerns the monitors its own length crosses."""
    x, y, wide, high = area
    left, top, right, bottom = x, y, x + wide, y + high
    for s in struts:
        if s[0] and s[4] < y + high and s[5] >= y and s[0] > x:
            left = max(left, min(s[0], x + wide))
        if s[1] and s[6] < y + high and s[7] >= y and root[0] - s[1] < x + wide:
            right = min(right, max(root[0] - s[1], x))
        if s[2] and s[8] < x + wide and s[9] >= x and s[2] > y:
            top = max(top, min(s[2], y + high))
        if s[3] and s[10] < x + wide and s[11] >= x and root[1] - s[3] < y + high:
            bottom = min(bottom, max(root[1] - s[3], y))
    return left, top, right - left, bottom - top


def _x11_edges(d, window):
    """How far what is seen goes past the window itself: the title bar outside it, minus the shadow drawn inside it."""
    frame, shadow = d.numbers(window, "_NET_FRAME_EXTENTS")[:4], d.numbers(window, "_GTK_FRAME_EXTENTS")[:4]
    frame, shadow = frame if len(frame) == 4 else [0] * 4, shadow if len(shadow) == 4 else [0] * 4
    return frame, [f - s for f, s in zip(frame, shadow)]


def _x11_state(d, window):
    states = set(d.numbers(window, "_NET_WM_STATE"))
    has = {name: d.atom(f"_NET_WM_STATE_{name}") in states for name in ("HIDDEN", "MAXIMIZED_VERT", "MAXIMIZED_HORZ", "ABOVE", "SKIP_TASKBAR")}
    state = "min" if has["HIDDEN"] else "max" if has["MAXIMIZED_VERT"] and has["MAXIMIZED_HORZ"] else "normal"
    return state, has["ABOVE"], has["SKIP_TASKBAR"]


def _x11_snapshot():
    listed = xdg.run(["xrandr", "--listmonitors"], timeout=3) if xdg.which("xrandr") else ""
    with Display() as d:
        ids = d.numbers(d.root, "_NET_CLIENT_LIST_STACKING") or d.numbers(d.root, "_NET_CLIENT_LIST")
        active, desktop = d.numbers(d.root, "_NET_ACTIVE_WINDOW"), d.numbers(d.root, "_NET_CURRENT_DESKTOP")
        normal, dialog = d.atom("_NET_WM_WINDOW_TYPE_NORMAL"), d.atom("_NET_WM_WINDOW_TYPE_DIALOG")
        root = d.box(d.root)
        windows, struts = [], []
        for window in reversed(ids[-200:]):
            strut = d.numbers(window, "_NET_WM_STRUT_PARTIAL")
            if len(strut) == 12:
                struts.append(strut)
            kinds, on = d.numbers(window, "_NET_WM_WINDOW_TYPE"), d.numbers(window, "_NET_WM_DESKTOP")
            state, top, skipped = _x11_state(d, window)
            box = d.box(window)
            if not box or skipped or kinds and not {normal, dialog} & set(kinds) or on and desktop and on[0] not in (desktop[0], 0xFFFFFFFF):
                continue
            _, (left, right, up, down) = _x11_edges(d, window)
            pid = d.numbers(window, "_NET_WM_PID")
            windows.append(_window(window, pid[0] if pid else 0, d.text(window, "WM_CLASS").split("\0")[-1], d.text(window, "_NET_WM_NAME", "WM_NAME"),
                                   (box[0] - left, box[1] - up, box[2] + left + right, box[3] + up + down), state, top, active[:1] == [window]))
        screens = parse_xrandr(listed) or [("screen", root, True)]
        area = d.numbers(d.root, "_NET_WORKAREA")[:4]
        monitors = [_monitor(name, name, box, without_bars(box, struts, root[2:]), primary) for name, box, primary in screens]
        if len(monitors) == 1 and len(area) == 4 and not struts:
            monitors[0]["work"] = tuple(area)
        return monitors, windows


def _x11_apply(jobs):
    out = []
    with Display() as d:
        vertical, horizontal = d.atom("_NET_WM_STATE_MAXIMIZED_VERT"), d.atom("_NET_WM_STATE_MAXIMIZED_HORZ")
        for job in jobs:
            window = int(job["id"])
            if not d.box(window):
                out.append("core.win_gone")
                continue
            if job["state"] == "min":
                d.send(window, "WM_CHANGE_STATE", 3)
                out.append(None)
                continue
            state = _x11_state(d, window)[0]
            if state == "min":
                d.send(window, "_NET_ACTIVE_WINDOW", 2)
            if job["rect"] or job["state"] == "normal":
                d.send(window, "_NET_WM_STATE", 0, vertical, horizontal, 2)
            if job["rect"]:
                if state != "normal":
                    time.sleep(0.08)  # the window manager gives a maximized window other borders
                frame, edges = _x11_edges(d, window)
                x, y, wide, high = job["rect"]
                hints = d.numbers(window, "WM_NORMAL_HINTS")
                if len(hints) > 6 and hints[0] & MIN_SIZE:
                    wide, high = max(wide, hints[5] + edges[0] + edges[1]), max(high, hints[6] + edges[2] + edges[3])
                    x, y = inside((x, y, wide, high), job["work"])[:2]
                # North-west gravity: x and y are the corner of the title bar, the size is the window without it.
                d.send(window, "_NET_MOVERESIZE_WINDOW", 1 | 0xF00 | 2 << 12, x + edges[0] - frame[0], y + edges[2] - frame[2],
                       max(1, wide - edges[0] - edges[1]), max(1, high - edges[2] - edges[3]))
            if job["state"] == "max":
                d.send(window, "_NET_WM_STATE", 1, vertical, horizontal, 2)
            out.append(None)
        d.numbers(d.root, "_NET_SUPPORTED")  # a round trip, so the messages have left before the connection closes
    return out


def _x11_send(window, name, *values):
    with Display() as d:
        if not d.box(int(window)):
            raise RuntimeError("core.win_gone")
        d.send(int(window), name, *(d.atom(v) if isinstance(v, str) else v for v in values))
        d.numbers(d.root, "_NET_SUPPORTED")


# KDE Plasma, X11 or Wayland: a small script KWin runs, which answers over D-Bus

KWIN_SCRIPT = """
var request = REQUEST;
var plasma6 = typeof workspace.windowList == "function";
var windows = Array.prototype.slice.call(plasma6 ? workspace.stackingOrder : workspace.clientList());
function box(g) { return [Math.round(g.x), Math.round(g.y), Math.round(g.width), Math.round(g.height)]; }
function screens() {
  var out = [], i;
  if (workspace.screens) {
    for (i = 0; i < workspace.screens.length; i++) {
      var s = workspace.screens[i];
      out.push({ id: s.name, name: [s.manufacturer, s.model].filter(Boolean).join(" ") || s.name, area: box(s.geometry),
                 work: box(workspace.clientArea(KWin.MaximizeArea, s, workspace.currentDesktop)) });
    }
  } else {
    for (i = 0; i < workspace.numScreens; i++)
      out.push({ id: "screen-" + i, name: "", area: box(workspace.clientArea(KWin.ScreenArea, i, workspace.currentDesktop)),
                 work: box(workspace.clientArea(KWin.MaximizeArea, i, workspace.currentDesktop)) });
  }
  return out;
}
function full(w) {
  if (w.maximizeMode !== undefined) return w.maximizeMode == 3;
  return String(box(w.frameGeometry)) == String(box(workspace.clientArea(KWin.MaximizeArea, w)));
}
function here(w) {
  if (w.onAllDesktops || !plasma6) return w.onAllDesktops || w.desktop === undefined || w.desktop == workspace.currentDesktop;
  for (var i = 0; i < w.desktops.length; i++) if (w.desktops[i] == workspace.currentDesktop) return true;
  return !w.desktops.length;
}
function find(id) {
  for (var i = 0; i < windows.length; i++) if (String(windows[i].internalId) == id) return windows[i];
  return null;
}
function apply(job) {
  var w = find(job.id);
  if (!w) return "core.win_gone";
  if (job.state == "min") { w.minimized = true; return null; }
  if (job.rect && !w.moveable && !full(w)) return "core.win_refused";
  w.minimized = false;
  if (job.rect || job.state == "normal") w.setMaximize(false, false);
  if (job.rect) {
    var least = w.minSize || { width: 0, height: 0 }, wide = Math.max(job.rect[2], least.width), high = Math.max(job.rect[3], least.height);
    w.frameGeometry = { x: Math.max(job.work[0], Math.min(job.rect[0], job.work[0] + job.work[2] - wide)),
                        y: Math.max(job.work[1], Math.min(job.rect[1], job.work[1] + job.work[3] - high)), width: wide, height: high };
  }
  if (job.state == "max") w.setMaximize(true, true);
  return null;
}
function answer() {
  if (request.do == "apply") return request.jobs.map(apply);
  if (request.do != "list") {
    var w = find(request.id);
    if (!w) return "core.win_gone";
    if (request.do == "top") { w.keepAbove = request.on; return null; }
    w.minimized = false;
    if (plasma6) workspace.activeWindow = w; else workspace.activeClient = w;
    return null;
  }
  var active = plasma6 ? workspace.activeWindow : workspace.activeClient;
  return { monitors: screens(), windows: windows.filter(function (w) { return w.normalWindow && !w.skipTaskbar && here(w); }).reverse()
    .slice(0, request.max).map(function (w) {
      return { id: String(w.internalId), pid: w.pid, cls: String(w.resourceClass), title: String(w.caption), rect: box(w.frameGeometry),
               state: w.minimized ? "min" : full(w) ? "max" : "normal", top: Boolean(w.keepAbove), active: w == active };
    }) };
}
var said;
try { said = JSON.stringify(answer()); } catch (e) { said = JSON.stringify({ failed: String(e) }); }
callDBus("com.dashhub.Windows", "/Windows", "com.dashhub.Windows", "Answer", request.token, said);
"""

# KWin tells it at once when a window may cover the desktop or leave it. A window that is dragged only counts where it is dropped.
KWIN_WATCH = """
function tell() { callDBus("com.dashhub.Windows", "/Windows", "com.dashhub.Windows", "Changed"); }
function follow(w) {
  if (!w || !w.normalWindow) return;
  ["minimizedChanged", "maximizedChanged", "fullScreenChanged", "desktopsChanged", "interactiveMoveResizeFinished", "clientFinishUserMovedResized"]
    .forEach(function (name) { if (w[name]) w[name].connect(tell); });
}
(workspace.windowAdded || workspace.clientAdded).connect(function (w) { follow(w); tell(); });
(workspace.windowRemoved || workspace.clientRemoved).connect(tell);
(workspace.windowActivated || workspace.clientActivated).connect(tell);
workspace.currentDesktopChanged.connect(tell);
(typeof workspace.windowList == "function" ? workspace.windowList() : workspace.clientList()).forEach(follow);
"""
KWIN_WATCH_NAME = "dashhub-windows-watch"
KWIN_SCRIPTING = ("org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting")
_kwin = {"bus": None, "waiting": {}, "count": 0, "lock": None, "watched": None, "wakes": set()}


async def _kwin_bus():
    from dbus_fast.service import ServiceInterface, method

    bus = await dbus.bus()
    if _kwin["bus"] is not bus:
        class Windows(ServiceInterface):
            def __init__(self):
                super().__init__("com.dashhub.Windows")

            @method()
            def Answer(self, token: "s", said: "s"):  # noqa: F821, N802
                waiting = _kwin["waiting"].pop(token, None)
                if waiting and not waiting.done():
                    waiting.set_result(said)

            @method()
            def Changed(self):  # noqa: N802
                for wake in list(_kwin["wakes"]):
                    wake()

        bus.export("/Windows", Windows())
        await bus.request_name("com.dashhub.Windows")
        _kwin["bus"], _kwin["lock"] = bus, asyncio.Lock()
    return bus


async def _kwin_ask(**request):
    from ...core.paths import DATA

    await _kwin_bus()
    async with _kwin["lock"]:
        _kwin["count"] += 1
        token = f"dashhub-windows-{_kwin['count']}"
        waiting = _kwin["waiting"][token] = asyncio.get_running_loop().create_future()
        file = Path(DATA) / "windows.kwin.js"
        await asyncio.to_thread(file.write_text, KWIN_SCRIPT.replace("REQUEST", json.dumps({**request, "token": token}), 1), "utf-8")
        try:
            await dbus.call(*KWIN_SCRIPTING, "loadScript", "ss", [str(file), token])
            await dbus.call(*KWIN_SCRIPTING, "start")
            said = json.loads(await asyncio.wait_for(waiting, 5))
        except asyncio.TimeoutError:
            raise RuntimeError("core.win_kwin_silent") from None
        finally:
            _kwin["waiting"].pop(token, None)
            await dbus.call(*KWIN_SCRIPTING, "unloadScript", "s", [token])
    if isinstance(said, dict) and "failed" in said:
        print(f"computer: KWin: {said['failed']}", flush=True)
        raise RuntimeError("core.win_refused")
    if isinstance(said, str):
        raise RuntimeError(said)
    return said


async def _kwin_watch(wake):
    from ...core.paths import DATA

    _kwin["wakes"].add(wake)
    try:
        bus = await _kwin_bus()
        if _kwin["watched"] is bus:
            return
        _kwin["watched"] = bus
        file = Path(DATA) / "windows-watch.kwin.js"
        await asyncio.to_thread(file.write_text, KWIN_WATCH, "utf-8")
        await dbus.call(*KWIN_SCRIPTING, "unloadScript", "s", [KWIN_WATCH_NAME])
        await dbus.call(*KWIN_SCRIPTING, "loadScript", "ss", [str(file), KWIN_WATCH_NAME])
        await dbus.call(*KWIN_SCRIPTING, "start")
    except (OSError, RuntimeError) as e:
        _kwin["watched"] = None
        print(f"computer: KWin does not tell when a window moves: {e!r}", flush=True)


def _kwin_read(found):
    monitors = [_monitor(m["id"], m["name"], m["area"], m["work"], n == 0) for n, m in enumerate(found["monitors"])]
    return monitors, [_window(w["id"], w["pid"], w["cls"], w["title"], tuple(w["rect"]), w["state"], w["top"], w["active"]) for w in found["windows"]]


# GNOME on Wayland lets no program see or move the windows: it takes the Window Calls extension

async def _gnome(member, signature="", body=()):
    try:
        return await dbus.call(*GNOME, member, signature, body)
    except (RuntimeError, OSError) as e:
        text = str(e)
        raise RuntimeError("core.win_gone" if "not found" in text else "core.win_gnome") from None


def gnome_monitors(state):
    _, monitors, logical, properties = state[:4]
    names, sizes = {}, {}
    for (connector, vendor, product, _), modes, extra in monitors:
        names[connector] = extra.get("display-name") or f"{vendor} {product}".strip()
        sizes[connector] = next(((mode[1], mode[2]) for mode in modes if mode[6].get("is-current")), (1920, 1080))
    out = []
    for x, y, scale, transform, primary, shown, _ in logical:
        connector = shown[0][0]
        wide, high = sizes.get(connector, (1920, 1080))
        if transform % 2:
            wide, high = high, wide
        if properties.get("layout-mode", 1) == 1:
            wide, high = round(wide / scale), round(high / scale)
        bar = GNOME_BAR if primary else 0
        out.append(_monitor(connector, names.get(connector), (x, y, wide, high), (x, y + bar, wide, high - bar), primary))
    return out


async def _gnome_snapshot():
    listed = json.loads((await _gnome("List"))[0])
    ids = [w["id"] for w in listed if w.get("window_type") == 0 and w.get("in_current_workspace") is not False][-MAX_WINDOWS:]
    details = await asyncio.gather(*(_gnome("Details", "u", [i]) for i in ids), return_exceptions=True)
    monitors = gnome_monitors(await dbus.call(*DISPLAYS, "GetCurrentState"))
    windows = []
    for reply in reversed([d for d in details if not isinstance(d, BaseException)]):
        w = json.loads(reply[0])
        state = "min" if w.get("minimized") else "max" if w.get("maximized_horizontally") and w.get("maximized_vertically") or w.get("maximized") == 3 else "normal"
        windows.append(_window(w["id"], w.get("pid"), w.get("wm_class"), w.get("title"), (w["x"], w["y"], w["width"], w["height"]), state,
                               w.get("layer") == ABOVE_LAYER, bool(w.get("focus"))))
    return monitors, windows


async def _gnome_apply(job):
    window = int(job["id"])
    try:
        if job["state"] == "min":
            await _gnome("Minimize", "u", [window])
            return None
        await _gnome("Unminimize", "u", [window])
        if job["rect"] or job["state"] == "normal":
            await _gnome("Unmaximize", "u", [window])
        if job["rect"]:
            await _gnome("MoveResize", "uiiuu", [window, *job["rect"]])
        if job["state"] == "max":
            await _gnome("Maximize", "u", [window])
    except RuntimeError as e:
        return str(e)
    return None


# Sway and Hyprland: windows are tiled, so placing one makes it float

def sway_windows(tree, workspaces):
    shown = {w["name"] for w in workspaces if w.get("visible")}
    out, todo = [], [(tree, None)]
    while todo:
        node, workspace = todo.pop()
        if node.get("type") == "workspace":
            workspace = node.get("name")
        elif node.get("pid") and workspace in shown:
            r = node["rect"]
            cls = node.get("app_id") or (node.get("window_properties") or {}).get("class")
            out.append(_window(node["id"], node["pid"], cls, node.get("name"), (r["x"], r["y"], r["width"], r["height"]), active=bool(node.get("focused"))))
        todo += [(n, workspace) for n in (node.get("nodes") or []) + (node.get("floating_nodes") or [])]
    return sorted(out, key=lambda w: not w["active"])


async def _sway_snapshot():
    tree, outputs, workspaces = [json.loads(await xdg.arun("swaymsg", "-r", "-t", kind)) for kind in ("get_tree", "get_outputs", "get_workspaces")]
    monitors = []
    for o in outputs:
        if not o.get("active"):
            continue
        r = o["rect"]
        area = (r["x"], r["y"], r["width"], r["height"])
        free = next((w["rect"] for w in workspaces if w.get("visible") and w.get("output") == o["name"]), r)
        monitors.append(_monitor(o["name"], f"{o.get('make') or ''} {o.get('model') or ''}".strip(), area,
                                 (free["x"], free["y"], free["width"], free["height"]), not monitors))
    return monitors, sway_windows(tree, workspaces)


async def _sway_run(command):
    try:
        await xdg.arun("swaymsg", command)
    except RuntimeError:
        raise RuntimeError("core.win_refused") from None


def _hypr_windows(clients, shown):
    out = []
    for c in sorted(clients, key=lambda c: c.get("focusHistoryID", 999)):
        if c.get("mapped") and not c.get("hidden") and (c.get("workspace") or {}).get("name") in shown:
            out.append(_window(c["address"], c.get("pid"), c.get("class"), c.get("title"), (*c["at"], *c["size"]), active=c.get("focusHistoryID") == 0))
    return out


async def _hypr_snapshot():
    clients, found = [json.loads(await xdg.arun("hyprctl", kind, "-j")) for kind in ("clients", "monitors")]
    monitors = []
    for m in found:
        wide, high = (m["height"], m["width"]) if m.get("transform", 0) % 2 else (m["width"], m["height"])
        wide, high = round(wide / (m.get("scale") or 1)), round(high / (m.get("scale") or 1))
        left, top, right, bottom = m.get("reserved") or (0, 0, 0, 0)
        monitors.append(_monitor(m["name"], f"{m.get('make') or ''} {m.get('model') or ''}".strip(), (m["x"], m["y"], wide, high),
                                 (m["x"] + left, m["y"] + top, wide - left - right, high - top - bottom), not monitors))
    return monitors, _hypr_windows(clients, {(m.get("activeWorkspace") or {}).get("name") for m in found})


async def _hypr_run(lua, old):
    """Hyprland 0.55 and later write their commands in Lua, the older ones in words. Each refuses the other's."""
    for command in (lua, old):
        if (await xdg.arun("hyprctl", "dispatch", command)).strip().startswith("ok"):
            return
    raise RuntimeError("core.win_refused")


async def _tiled_apply(job):
    if job["state"] == "min":
        return "core.win_no_min"
    rect = job["rect"] if job["state"] != "max" else job["work"]
    if not rect:
        return None
    x, y, wide, high = rect
    try:
        if KIND == "sway":
            await _sway_run(f"[con_id={int(job['id'])}] floating enable, resize set {wide} px {high} px, move absolute position {x} px {y} px")
            return None
        window = f"address:{int(job['id'], 16):#x}"
        await _hypr_run(f'hl.dsp.window.float({{ action = "on", window = "{window}" }})', f"setfloating {window}")
        await _hypr_run(f'hl.dsp.window.resize({{ x = {wide}, y = {high}, window = "{window}" }})', f"resizewindowpixel exact {wide} {high},{window}")
        await _hypr_run(f'hl.dsp.window.move({{ x = {x}, y = {y}, window = "{window}" }})', f"movewindowpixel exact {x} {y},{window}")
    except RuntimeError as e:
        return str(e)
    return None


# What the Computer extension calls

def start_paths(items):
    """What opens each app of a layout: a window only tells the name of its process and its class, not its .desktop file."""
    apps, out = xdg.applications(), {}
    classes = {a["path"]: (xdg.read_entry(a["path"]) or {}).get("StartupWMClass", "").lower() for a in apps}
    for app, item in items.items():
        cls = item["cls"].lower()
        found = (next((a for a in apps if cls and cls in (Path(a["path"]).stem.lower(), classes[a["path"]])), None)
                 or next((a for a in apps if a["process"].lower() == app), None))
        out[app] = found["path"] if found else xdg.which(item["exe"])
    return out


async def snapshot():
    if KIND == "x11":
        found = await asyncio.to_thread(_x11_snapshot)
    elif KIND == "kwin":
        found = _kwin_read(await _kwin_ask(do="list", max=MAX_WINDOWS))
    elif KIND == "gnome":
        found = await _gnome_snapshot()
    elif KIND == "sway":
        found = await _sway_snapshot()
    elif KIND == "hyprland":
        found = await _hypr_snapshot()
    else:
        raise RuntimeError("core.win_unsupported")
    if not found[0]:
        raise RuntimeError("core.win_none")
    return sorted(found[0], key=lambda m: m["area"][:2]), found[1][:MAX_WINDOWS]


async def apply(jobs):
    if KIND == "x11":
        return await asyncio.to_thread(_x11_apply, jobs)
    if KIND == "kwin":
        return await _kwin_ask(do="apply", jobs=jobs)
    one = _gnome_apply if KIND == "gnome" else _tiled_apply
    return [await one(job) for job in jobs]


async def focus(window):
    if KIND == "x11":
        await asyncio.to_thread(_x11_send, window, "_NET_ACTIVE_WINDOW", 2)
    elif KIND == "kwin":
        await _kwin_ask(do="focus", id=window)
    elif KIND == "gnome":
        await _gnome("Unminimize", "u", [int(window)])
        await _gnome("Activate", "u", [int(window)])
    elif KIND == "sway":
        await _sway_run(f"[con_id={int(window)}] focus")
    else:
        window = f"address:{int(window, 16):#x}"
        await _hypr_run(f'hl.dsp.focus({{ window = "{window}" }})', f"focuswindow {window}")


async def keep_on_top(window, on):
    if KIND == "x11":
        await asyncio.to_thread(_x11_send, window, "_NET_WM_STATE", 1 if on else 0, "_NET_WM_STATE_ABOVE", 0, 2)
    elif KIND == "kwin":
        await _kwin_ask(do="top", id=window, on=on)
    elif KIND == "gnome":
        await _gnome("MakeAbove" if on else "UnmakeAbove", "u", [int(window)])
    else:
        raise RuntimeError("core.win_no_top")


async def _listen(wake):
    if KIND == "x11" and xdg.which("xprop"):
        proc = await asyncio.create_subprocess_exec("xprop", "-spy", "-root", "_NET_ACTIVE_WINDOW", "_NET_CLIENT_LIST", stdin=subprocess.DEVNULL,
                                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, preexec_fn=xdg.die_with_parent)
        try:
            while await proc.stdout.readline():
                wake()
        finally:
            if proc.returncode is None:
                proc.kill()
    else:
        async for _ in front._lines(KIND):
            wake()


def watch(wake):
    if KIND == "kwin":
        task = asyncio.create_task(_kwin_watch(wake))

        def end():
            task.cancel()
            _kwin["wakes"].discard(wake)
        return end
    if KIND not in ("x11", "sway", "hyprland"):
        return None
    task = asyncio.create_task(_listen(wake))
    return task.cancel

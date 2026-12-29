import asyncio
import hashlib
import re
import secrets
import sys
import time

from ...core import i18n
from ...api import action, button, field
from ...displays.screens import _slug

WIDGET = "windows.open_windows"
DESKTOPS = "windows_desktops"
DESKTOPS_EVERY, DESKTOPS_SPACING = 5, 0.3
# Tiling window managers leave a gap around windows, and sway does not count their title bar.
GAP = 40
MAX_SHOWN, MAX_TITLE = 40, 80
MAX_LAYOUTS, MAX_SAVED, MAX_NAME = 30, 60, 60
SETTLE, SPACING = 0.2, 1.0
OPEN_SECONDS, OPEN_STEP = 25, 1.0
THIRD = 1 / 3
ZONES = {
    "left": (0, 0, 0.5, 1), "right": (0.5, 0, 1, 1), "top": (0, 0, 1, 0.5), "bottom": (0, 0.5, 1, 1),
    "top-left": (0, 0, 0.5, 0.5), "top-right": (0.5, 0, 1, 0.5), "bottom-left": (0, 0.5, 0.5, 1), "bottom-right": (0.5, 0.5, 1, 1),
    "left-third": (0, 0, THIRD, 1), "center-third": (THIRD, 0, 2 * THIRD, 1), "right-third": (2 * THIRD, 0, 1, 1),
    "left-two-thirds": (0, 0, 2 * THIRD, 1), "right-two-thirds": (THIRD, 0, 1, 1),
}
PLACES = [
    ["", "core.win_keep_size"], ["left", "core.win_left"], ["right", "core.win_right"], ["top", "core.win_top"], ["bottom", "core.win_bottom"],
    ["top-left", "core.win_top_left"], ["top-right", "core.win_top_right"], ["bottom-left", "core.win_bottom_left"],
    ["bottom-right", "core.win_bottom_right"], ["left-third", "core.win_left_third"], ["center-third", "core.win_center_third"],
    ["right-third", "core.win_right_third"], ["left-two-thirds", "core.win_left_two_thirds"],
    ["right-two-thirds", "core.win_right_two_thirds"], ["max", "core.win_max"], ["center", "core.win_center"],
    ["height", "core.win_height"], ["min", "core.win_min"], ["restore", "core.win_restore"],
]
APP = field("app", "core.win_app", kind="remote", url="/p/windows/window_apps", custom=True, default="", help="core.win_app_help")
LAYOUT = field("name", "core.win_layout", kind="remote", url="/p/windows/window_layouts", custom=True, required=True)
SCREEN = field("monitor", "core.win_screen", kind="remote", url="/p/windows/window_screens", custom=True, default="")
PRESETS = [
    button("core.win_left", "snap-left", "windows.window_place", place="left", keywords=["window", "snap", "fenêtre"]),
    button("core.win_right", "snap-right", "windows.window_place", place="right", keywords=["window", "snap", "fenêtre"]),
    button("core.win_next_screen", "monitor", "windows.window_place", place="", monitor="next",
           keywords=["window", "monitor", "screen", "fenêtre", "écran"]),
]


def backend():
    if sys.platform == "win32":
        from ..windows import windowing
    elif sys.platform == "darwin":
        from ..macos import windowing
    elif sys.platform.startswith("linux"):
        from ..linux import windowing
    else:
        raise RuntimeError("core.win_unsupported")
    return windowing


# Geometry. A rect is (x, y, width, height) of what is seen of a window, in the coordinates of its system.

def overlap(a, b):
    wide = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    high = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return max(0, wide) * max(0, high)


def clamp(value, low, high):
    return max(low, min(high, value))


def inside(rect, work):
    wide, high = min(rect[2], work[2]), min(rect[3], work[3])
    return clamp(rect[0], work[0], work[0] + work[2] - wide), clamp(rect[1], work[1], work[1] + work[3] - high), wide, high


def monitor_of(rect, monitors):
    return max(monitors, key=lambda m: (overlap(rect, m["area"]), m["primary"]))


def seen(area, windows):
    """What of a monitor no window hides, without the thin strips a tiling window manager leaves."""
    left = [area]
    for x, y, w, h in windows:
        parts = []
        for a, b, c, d in left:
            top, bottom, near, far = max(b, y), min(b + d, y + h), max(a, x), min(a + c, x + w)
            if top >= bottom or near >= far:
                parts.append((a, b, c, d))
                continue
            parts += [(a, b, c, top - b), (a, bottom, c, b + d - bottom), (a, top, near - a, bottom - top), (far, top, a + c - far, bottom - top)]
        left = [part for part in parts if part[2] > GAP and part[3] > GAP]
    return left


def monitor_keys(monitors):
    out = {}
    for m in sorted(monitors, key=lambda m: m["id"]):
        base = key = _slug(m["name"]) or "monitor"
        n = 2
        while key in out.values():
            key, n = f"{base}_{n}", n + 1
        out[m["id"]] = key
    return out


def desktops(monitors, windows):
    keys, out = monitor_keys(monitors), {}
    windows = [w for w in windows if w["state"] != "min" and not w.get("under")]
    for m in monitors:
        mine = [w for w in windows if monitor_of(w["on"], monitors) is m]
        out[keys[m["id"]]] = {"name": m["name"], "visible": bool(seen(m["work"], [w["on"] for w in windows])), "windows": len(mine),
                              "focused": any(w["active"] for w in mine), "app": mine[0]["app"] if mine else ""}
    return out


def pick_monitor(choice, monitors, here):
    choice = str(choice or "")
    if not choice:
        return here
    if choice in ("next", "previous"):
        return monitors[(monitors.index(here) + (1 if choice == "next" else -1)) % len(monitors)]
    found = next((m for m in monitors if choice in (m["id"], m["name"])), None)
    if found is None and choice.isdigit() and 1 <= int(choice) <= len(monitors):
        found = monitors[int(choice) - 1]
    if found is None:
        raise RuntimeError("core.win_no_screen")
    return found


def zone(place, work, rect):
    x, y, wide, high = work
    if place in ZONES:
        left, top, right, bottom = ZONES[place]
        left, right, top, bottom = x + round(wide * left), x + round(wide * right), y + round(high * top), y + round(high * bottom)
        return left, top, right - left, bottom - top
    if place == "height":
        left, _, w, _ = inside(rect, work)
        return left, y, w, high
    w, h = min(rect[2], wide), min(rect[3], high)
    return x + (wide - w) // 2, y + (high - h) // 2, w, h


def scaled(rect, size, work):
    """`rect` counted from the corner of a work area of `size`, on the work area `work`."""
    sx, sy = work[2] / max(1, size[0]), work[3] / max(1, size[1])
    return inside((work[0] + round(rect[0] * sx), work[1] + round(rect[1] * sy), max(1, round(rect[2] * sx)), max(1, round(rect[3] * sy))), work)


def from_corner(rect, work):
    return [rect[0] - work[0], rect[1] - work[1], rect[2], rect[3]]


def plan(window, place, monitor, monitors):
    """What to ask of the system: a job {id, state, rect, work}, or None when the window is already there."""
    here = monitor_of(window["on"], monitors)
    there = pick_monitor(monitor, monitors, here)
    moved = scaled(from_corner(window["rect"], here["work"]), here["work"][2:], there["work"]) if there is not here else None
    if place == "min":
        return {"id": window["id"], "state": "min", "rect": None, "work": here["work"]}
    if place == "restore":
        return {"id": window["id"], "state": "normal", "rect": moved, "work": there["work"]}
    if place == "max":
        return {"id": window["id"], "state": "max", "rect": moved, "work": there["work"]}
    if place:
        if place not in ZONES and place not in ("center", "height"):
            raise RuntimeError("core.win_no_place")
        rect, (_, _, wide, high) = moved or window["rect"], there["work"]
        if place == "center" and rect[2] > wide * 0.95 and rect[3] > high * 0.95:
            rect = (*rect[:2], round(wide * 0.7), round(high * 0.7))
        return {"id": window["id"], "state": "normal", "rect": zone(place, there["work"], rect), "work": there["work"]}
    if moved is None:
        return None
    return {"id": window["id"], "state": "max" if window["state"] == "max" else "normal", "rect": moved, "work": there["work"]}


def bare(app):
    return re.sub(r"\.(exe|app)$", "", str(app or "").strip().lower())


def same_app(window, app):
    return bool(app) and bare(app) in (bare(window["app"]), bare(window["cls"]))


def title_key(title, salt):
    return hashlib.blake2s(title.encode("utf-8", "replace"), digest_size=8, key=salt.encode()).hexdigest() if title else ""


def remember(window, monitors, salt):
    home = monitor_of(window["on"], monitors)
    return {"id": window["id"], "app": window["app"], "exe": window["exe"], "name": window["name"], "cls": window["cls"],
            "title": title_key(window["title"], salt), "state": window["state"], "top": window["top"], "monitor": home["id"],
            "rect": from_corner(window["rect"], home["work"]), "work": list(home["work"][2:])}


def recall(item, monitors):
    home = next((m for m in monitors if m["id"] == item["monitor"]), None) or next((m for m in monitors if m["primary"]), monitors[0])
    return {"state": item["state"], "rect": scaled(item["rect"], item["work"], home["work"]), "work": home["work"]}


def match(saved, windows, salt):
    """Pairs each saved window with an open one of the same app: the same window, then the same title, then the same kind."""
    pairs, taken = {}, set()
    titles = {w["id"]: title_key(w["title"], salt) for w in windows}
    tests = (lambda s, w: s["id"] == w["id"], lambda s, w: s["title"] and s["title"] == titles[w["id"]],
             lambda s, w: s["cls"] == w["cls"], lambda s, w: True)
    for test in tests:
        for n, item in enumerate(saved):
            if n in pairs:
                continue
            found = next((w for w in windows if w["id"] not in taken and w["app"] == item["app"] and test(item, w)), None)
            if found:
                pairs[n] = found
                taken.add(found["id"])
    return pairs


def in_place(window, job):
    if window["state"] != job["state"]:
        return False
    return job["state"] != "normal" or all(abs(a - b) <= 2 for a, b in zip(window["rect"], job["rect"]))


def shown_title(title):
    # A leading spinner or unsaved mark changes several times a second in some terminals and editors.
    return re.sub(r"^[^\w(\[{\"'«#@/~$]+", "", title)[:MAX_TITLE].strip()


class Windowing:
    """Mixed into the Computer extension: place, focus and remember the windows of the other apps."""

    follow = opening = None
    window_exes = {}

    # The list of open windows, read only while a screen shows the widget

    def _shown(self):
        usage, watched = getattr(self.host, "usage", None), getattr(self.host, "watched", None)
        return bool(usage and watched and WIDGET in usage.types and watched())

    def _desktops_read(self):
        usage = getattr(self.host, "usage", None)
        return bool(usage and (usage.editing() or usage.reads("windows", DESKTOPS, strict=True)))

    def _desktops_wanted(self):
        return self._desktops_read() and (self.host.watched() or "windows" in self.host.usage.unseen)

    def windowing_sync(self):
        if self.host.state.get("windows_open") and WIDGET not in self.host.usage.types:
            self.publish(None, part="open")
        if self.host.state.get(DESKTOPS) and not self._desktops_read():
            self.publish(None, part="desktops")
        if (self._shown() or self._desktops_wanted()) and (self.follow is None or self.follow.done()):
            self.follow = asyncio.create_task(self._follow())

    def windowing_stop(self):
        for task in (self.follow, self.opening):
            if task:
                task.cancel()
        self.follow = self.opening = None

    async def _follow(self):
        loop, woken = asyncio.get_running_loop(), asyncio.Event()
        close, every = None, DESKTOPS_EVERY

        def wake():
            if not woken.is_set():
                loop.call_soon_threadsafe(woken.set)

        try:
            system = backend()
            close = system.watch(wake)
            while (widget := self._shown()) | (monitors := self._desktops_wanted()):
                every = min(system.REFRESH, getattr(system, "MOVES", DESKTOPS_EVERY)) if monitors else system.REFRESH
                woken.clear()
                read = loop.time()
                await self._list(system, widget, monitors)
                try:
                    await asyncio.wait_for(woken.wait(), every)
                    await asyncio.sleep(max(SETTLE, read + (DESKTOPS_SPACING if monitors else SPACING) - loop.time()))
                except asyncio.TimeoutError:
                    pass
        except RuntimeError as e:
            if self._shown():
                self.publish({"list": [], "note": self._said(e)}, part="open")
            await asyncio.sleep(every)
        finally:
            if close:
                close()

    async def _list(self, system, widget, read):
        try:
            monitors, windows = await system.snapshot()
        except RuntimeError as e:
            if widget:
                self.publish({"list": [], "note": self._said(e)}, part="open")
            return
        if read:
            self.publish(desktops(monitors, windows), part="desktops")
        if not widget:
            return
        windows = windows[:MAX_SHOWN]
        self.window_exes = {w["app"]: w["exe"] for w in windows}
        # Sorted by app, not by what was used last: a button that moves under the finger is a wrong tap.
        self.publish({"list": [{"id": w["id"], "app": w["app"], "name": w["name"][:MAX_TITLE], "title": shown_title(w["title"]),
                                "min": w["state"] == "min", "active": w["active"]}
                               for w in sorted(windows, key=lambda w: (w["name"].lower(), w["id"]))]}, part="open")

    def redact(self, key, value):
        if key == "windows_open" and isinstance(value, dict):
            return {**value, "list": [{**w, "title": ""} for w in value.get("list") or []]}
        return super().redact(key, value)

    # Data for the pickers and the widget

    def windowing_routes(self):
        return [("GET", "window_apps", self._window_apps), ("GET", "window_screens", self._window_screens),
                ("GET", "window_layouts", self._window_layouts), ("GET", "window_icon", self._window_icon)]

    async def _picker(self, req, read):
        from aiohttp import web

        if req["role"] == "view":
            raise web.HTTPForbidden()
        try:
            return web.json_response(await read())
        except RuntimeError as e:
            raise web.HTTPServiceUnavailable(text=self._said(e)) from None

    async def _window_apps(self, req):
        async def read():
            from ...routes.base import _installed

            (_, windows), installed = await asyncio.gather(backend().snapshot(), _installed(req.app))
            out = {bare(w["app"]): {"value": w["app"], "label": w["name"], "group": i18n.t("core.win_open_now")} for w in windows if w["app"]}
            out = dict(sorted(out.items(), key=lambda item: item[1]["label"].lower()))
            for a in installed:
                if a["process"]:
                    out.setdefault(bare(a["process"]), {"value": a["process"].lower(), "label": a["name"], "group": i18n.t("core.win_installed")})
            return [{"value": "", "label": i18n.t("core.win_front")}, *out.values()]

        return await self._picker(req, read)

    async def _window_screens(self, req):
        async def read():
            monitors, _ = await backend().snapshot()
            return [{"value": "", "label": i18n.t("core.win_same_screen")}, {"value": "next", "label": i18n.t("core.win_next_screen")},
                    {"value": "previous", "label": i18n.t("core.win_previous_screen")},
                    *({"value": m["id"], "label": f"{n}. {m['name']} ({m['area'][2]}x{m['area'][3]})"} for n, m in enumerate(monitors, 1))]

        return await self._picker(req, read)

    async def _window_layouts(self, req):
        async def read():
            return [{"value": name, "label": name} for name in sorted(await self._layouts(), key=str.lower)]

        return await self._picker(req, read)

    async def _window_icon(self, req):
        from ..apps import app_icon

        app = req.query.get("app", "")
        exe = self.window_exes.get(app)
        # With no path, app_icon goes through every process to find one: only when there is nothing better.
        return self._icon_reply(exe is not None and await asyncio.to_thread(app_icon, exe, "" if exe and sys.platform == "win32" else app))

    def _said(self, error):
        text = str(error)
        return self.t(text) if text.startswith("core.win_") else text

    async def _ask(self, work):
        try:
            return await work
        except RuntimeError as e:
            raise RuntimeError(self._said(e)) from None

    async def _window(self, app):
        monitors, windows = await self._ask(backend().snapshot())
        if app:
            window = next((w for w in windows if same_app(w, app)), None)
            if window is None:
                raise RuntimeError(self.t("core.win_not_open", app=bare(app)))
        else:
            window = next((w for w in windows if w["active"]), None) or next((w for w in windows if w["state"] != "min"), None)
            if window is None:
                raise RuntimeError(self.t("core.win_none"))
        return monitors, window

    async def _apply(self, jobs):
        return [error and self._said(error) for error in await self._ask(backend().apply(jobs))] if jobs else []

    @action("window_place", "core.win_place", icon="window", short="core.win_place_short", fields=[
        APP, field("place", "core.win_where", kind="select", default="max", choices=PLACES), SCREEN,
    ], keywords=["window", "snap", "move", "monitor", "maximize", "minimize", "fenêtre", "écran", "agrandir", "réduire"])
    async def window_place(self, app="", place="max", monitor=""):
        monitors, window = await self._window(app)
        try:
            job = plan(window, place, monitor, monitors)
        except RuntimeError as e:
            raise RuntimeError(self._said(e)) from None
        if job and (errors := [e for e in await self._apply([job]) if e]):
            raise RuntimeError(errors[0])

    @action("window_focus", "core.win_focus", icon="app", short="core.win_focus_short", fields=[
        field("path", "core.program", kind="app"),
        field("process", "core.process_name", kind="process", advanced=True, help="core.used_to_tell_whether_the_app"),
        field("args", "core.arguments", advanced=True),
        field("again", "core.win_again", kind="select", default="next",
              choices=[["next", "core.win_again_next"], ["min", "core.win_again_min"], ["", "core.win_again_nothing"]]),
        field("then", "core.win_then", kind="actions", advanced=True, help="core.win_then_help"),
    ], keywords=["window", "focus", "switch", "front", "fenêtre", "premier plan"])
    async def window_focus(self, path="", process="", args="", again="next", then=None):
        app = await asyncio.to_thread(self.apps.process_of, path, process)
        if not app:
            raise RuntimeError(self.t("core.win_pick_app"))
        system = backend()
        _, windows = await self._ask(system.snapshot())
        mine = [w for w in windows if same_app(w, app)]
        if not mine:
            if not path:
                raise RuntimeError(self.t("core.win_not_open", app=bare(app)))
            reopen = getattr(system, "reopen", None)
            return await (reopen(path) if reopen and not args else self.app(path=path, args=args, process=process, mode="open"))
        if not mine[0]["active"]:
            await self._ask(system.focus(mine[0]["id"]))
        elif again == "min":
            await self._apply([{"id": mine[0]["id"], "state": "min", "rect": None, "work": None}])
        elif again == "next" and len(mine) > 1:
            await self._ask(system.focus(mine[-1]["id"]))
        if then:
            await asyncio.sleep(0.15)  # the window takes a moment to get the keyboard
            _, windows = await self._ask(system.snapshot())
            if not any(w["active"] and same_app(w, app) for w in windows):
                raise RuntimeError(self.t("core.win_refused"))
            return await self.host.run(then)

    @action("window_top", "core.win_on_top", icon="layers", short="core.win_on_top_short", fields=[
        APP, field("turn", "core.pc_turn", kind="select", default="toggle", help="core.win_on_top_help",
                   choices=[["toggle", "core.pc_toggle"], ["on", "core.pc_on"], ["off", "core.pc_off"]]),
    ], keywords=["window", "top", "pin", "fenêtre", "premier plan"])
    async def window_top(self, app="", turn="toggle"):
        _, window = await self._window(app)
        await self._ask(backend().keep_on_top(window["id"], not window["top"] if turn == "toggle" else turn == "on"))

    @action("window_tap", "core.win_focus", hidden=True, fields=[field("id", "core.win_app")])
    async def window_tap(self, id=""):
        system = backend()
        _, windows = await self._ask(system.snapshot())
        window = next((w for w in windows if w["id"] == str(id)), None)
        if window is None:
            raise RuntimeError(self.t("core.win_gone"))
        if window["active"]:
            await self._apply([{"id": window["id"], "state": "min", "rect": None, "work": None}])
        else:
            await self._ask(system.focus(window["id"]))

    async def _layouts(self):
        found = await self.storage.get("layouts", {})
        return found if isinstance(found, dict) else {}

    async def _layout(self, name):
        layouts, name = await self._layouts(), str(name or "").strip()
        if name not in layouts:
            raise RuntimeError(self.t("core.win_no_layout", name=name) if name else self.t("core.win_pick_layout"))
        return layouts, name

    @action("layout_save", "core.win_layout_save", icon="bookmark", short="core.win_layout_save", fields=[
        {**LAYOUT, "help": "core.win_layout_save_help"}], keywords=["window", "layout", "save", "fenêtre", "disposition"])
    async def layout_save(self, name=""):
        name = str(name or "").strip()[:MAX_NAME]
        if not name:
            raise RuntimeError(self.t("core.win_pick_layout"))
        monitors, windows = await self._ask(backend().snapshot())
        if not windows:
            raise RuntimeError(self.t("core.win_none"))
        layouts = await self._layouts()
        if name not in layouts and len(layouts) >= MAX_LAYOUTS:
            raise RuntimeError(self.t("core.win_too_many_layouts", n=MAX_LAYOUTS))
        salt, windows = secrets.token_hex(8), windows[:MAX_SAVED]
        layouts[name] = {"saved": round(time.time() * 1000), "salt": salt, "windows": [remember(w, monitors, salt) for w in windows]}
        await self.storage.set("layouts", layouts)
        self.notify(self.t("core.win_layout_saved", name=name), self.t("core.win_layout_count", n=len(windows)))

    @action("layout_restore", "core.win_layout_restore", icon="grid", short="core.win_layout_restore", fields=[
        LAYOUT, field("launch", "core.win_layout_open", kind="bool", default=False, help="core.win_layout_open_help"),
    ], keywords=["window", "layout", "restore", "fenêtre", "disposition"])
    async def layout_restore(self, name="", launch=False):
        layouts, name = await self._layout(name)
        saved, salt = layouts[name]["windows"], layouts[name]["salt"]
        system = backend()
        monitors, windows = await self._ask(system.snapshot())
        if self.opening:
            self.opening.cancel()
            self.opening = None
        pairs = match(saved, windows, salt)
        errors = await self._put_back(system, saved, pairs, monitors)
        absent = {item["app"]: item for n, item in enumerate(saved) if n not in pairs and not any(w["app"] == item["app"] for w in windows)}
        if launch and absent:
            self.opening = asyncio.create_task(self._open_and_place(system, saved, salt, absent))
        elif not pairs:
            raise RuntimeError(self.t("core.win_layout_nothing", name=name))
        return {"errors": errors}

    async def _put_back(self, system, saved, pairs, monitors):
        jobs, names = [], []
        for n, window in pairs.items():
            job = recall(saved[n], monitors)
            if not in_place(window, job) or window["state"] != "normal" and monitor_of(window["on"], monitors)["work"] != job["work"]:
                jobs.append({"id": window["id"], **job})
                names.append(window["name"])
        said = {}
        for name, error in zip(names, await self._apply(jobs)):
            if error:
                said.setdefault(error, []).append(name)
        for n, window in pairs.items():
            if window["top"] != saved[n]["top"] and system.ON_TOP:
                try:
                    await system.keep_on_top(window["id"], saved[n]["top"])
                except RuntimeError as e:
                    said.setdefault(self._said(e), []).append(window["name"])
        return [f"{', '.join(dict.fromkeys(who))}: {error}" for error, who in said.items()]

    async def _open_and_place(self, system, saved, salt, absent):
        failed, paths, find, reopen = [], {}, getattr(system, "start_paths", None), getattr(system, "reopen", None)
        if find:
            try:
                paths = await asyncio.to_thread(find, absent)
            except Exception as e:  # noqa: BLE001 - the saved paths may still open
                print(f"computer: installed apps: {e}", flush=True)
        for app, item in absent.items():
            try:
                path = paths.get(app, item["exe"])
                if not path:
                    raise RuntimeError("no installed app found")
                await (reopen(path) if reopen else self.app(path=path, process=app, mode="open"))
            except Exception as e:  # noqa: BLE001 - the other apps still open
                print(f"computer: {app}: {e}", flush=True)
                failed.append(app)
        saved = [item for item in saved if item["app"] in absent and item["app"] not in failed]
        deadline, calm, tries = time.monotonic() + OPEN_SECONDS, 0, {}
        # An app shows a splash screen, then its window, then may move it to where it last was: two quiet rounds end it.
        while saved and calm < 2 and time.monotonic() < deadline:
            await asyncio.sleep(OPEN_STEP)
            try:
                monitors, windows = await system.snapshot()
                pairs = match(saved, windows, salt)
                late = {n: w for n, w in pairs.items() if not in_place(w, recall(saved[n], monitors)) and tries.get(w["id"], 0) < 3}
                for w in late.values():
                    tries[w["id"]] = tries.get(w["id"], 0) + 1
                await self._put_back(system, saved, late, monitors)
            except RuntimeError as e:
                print(f"computer: {e}", flush=True)
                return
            calm = calm + 1 if len(pairs) == len(saved) and not late else 0
        if failed:
            self.notify(self.t("core.win_layout_failed"), ", ".join(absent[a]["name"] for a in failed), kind="error")

    @action("layout_delete", "core.win_layout_delete", icon="trash", short="core.win_layout_delete", fields=[LAYOUT],
            keywords=["window", "layout", "delete", "fenêtre", "disposition"])
    async def layout_delete(self, name=""):
        layouts, name = await self._layout(name)
        del layouts[name]
        await self.storage.set("layouts", layouts)

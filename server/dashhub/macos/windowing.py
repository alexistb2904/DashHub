import asyncio
import subprocess
import time

from ..pc.windowing import inside

ON_TOP = False
REFRESH = 5
TIMEOUT = 0.5
GONE = -25202  # kAXErrorInvalidUIElement

_known = {}


def _ax():
    import ApplicationServices as ax

    if not ax.AXIsProcessTrusted():
        raise RuntimeError("core.win_mac_permission")
    return ax


def _read(ax, element, name):
    error, value = ax.AXUIElementCopyAttributeValue(element, name, None)
    return None if error else value


def _rect(ax, window):
    at, size = _read(ax, window, "AXPosition"), _read(ax, window, "AXSize")
    if at is None or size is None:
        return None
    ok, point = ax.AXValueGetValue(at, ax.kAXValueCGPointType, None)
    ok2, box = ax.AXValueGetValue(size, ax.kAXValueCGSizeType, None)
    return (round(point.x), round(point.y), round(box.width), round(box.height)) if ok and ok2 else None


def _monitors():
    from AppKit import NSScreen
    import Quartz

    out, screens = [], NSScreen.screens()
    if not screens:
        raise RuntimeError("core.win_none")
    # AppKit counts from the bottom of the main screen, the windows from its top.
    height = screens[0].frame().size.height

    def flipped(box):
        return round(box.origin.x), round(height - box.origin.y - box.size.height), round(box.size.width), round(box.size.height)

    for n, screen in enumerate(screens):
        display = screen.deviceDescription()["NSScreenNumber"]
        # The number of a display changes when it is plugged again, what it says of itself does not.
        id = "-".join(str(read(display)) for read in (Quartz.CGDisplayVendorNumber, Quartz.CGDisplayModelNumber, Quartz.CGDisplaySerialNumber))
        out.append({"id": id if all(m["id"] != id for m in out) else f"{id}-{n}", "name": str(screen.localizedName()),
                    "area": flipped(screen.frame()), "work": flipped(screen.visibleFrame()), "primary": n == 0})
    return sorted(out, key=lambda m: m["area"][:2])


def _same(a, b):
    return all(abs(x - y) <= 4 for x, y in zip(a, b))


def _snapshot():
    import objc
    from AppKit import NSApplicationActivationPolicyRegular, NSWorkspace
    from Quartz import CGWindowListCopyWindowInfo, kCGNullWindowID, kCGWindowListExcludeDesktopElements, kCGWindowListOptionOnScreenOnly

    ax = _ax()
    with objc.autorelease_pool():
        monitors, out, kept = _monitors(), [], {}
        # Front to back. Asking for the names would need the screen recording permission: only the owners are read.
        listed = CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements, kCGNullWindowID) or ()
        order = list(dict.fromkeys(int(w["kCGWindowOwnerPID"]) for w in listed if not w.get("kCGWindowLayer")))
        for app in NSWorkspace.sharedWorkspace().runningApplications():
            if app.activationPolicy() != NSApplicationActivationPolicyRegular or app.isHidden():
                continue
            pid = int(app.processIdentifier())
            element = ax.AXUIElementCreateApplication(pid)
            ax.AXUIElementSetMessagingTimeout(element, TIMEOUT)
            windows = _read(ax, element, "AXWindows") or ()
            main = _read(ax, element, "AXFocusedWindow") if windows and app.isActive() else None
            bundle, path = str(app.bundleIdentifier() or "").lower(), app.bundleURL()
            for window in windows:
                rect = _rect(ax, window)
                if rect is None or _read(ax, window, "AXSubrole") not in ("AXStandardWindow", "AXDialog"):
                    continue
                # The hash of an element stays the same for as long as its window is open.
                id, name = f"{pid}-{hash(window) & 0xFFFFFFFF}", str(app.localizedName() or bundle)
                home = max(monitors, key=lambda m: (max(0, min(rect[0] + rect[2], m["area"][0] + m["area"][2]) - max(rect[0], m["area"][0])), m["primary"]))
                state = ("min" if _read(ax, window, "AXMinimized") else
                         "max" if _read(ax, window, "AXFullScreen") or _same(rect, home["work"]) else "normal")
                kept[id] = window, element
                out.append({"id": id, "app": bundle or name.lower(), "exe": str(path.path()) if path else "", "name": name,
                            "title": str(_read(ax, window, "AXTitle") or "")[:1024], "cls": name, "state": state, "top": False,
                            "active": main is not None and window == main, "rect": rect, "on": rect, "pid": pid})
        _known.clear()
        _known.update(kept)
        place = {pid: n for n, pid in enumerate(order)}
        return monitors, sorted(out, key=lambda w: (not w["active"], w["state"] == "min", place.get(w.pop("pid"), len(place))))


def _write(ax, window, name, value):
    error = ax.AXUIElementSetAttributeValue(window, name, value)
    if error == GONE:
        raise RuntimeError("core.win_gone")
    return not error


def _apply_one(ax, job):
    window, _ = _known.get(job["id"], (None, None))
    if window is None:
        return "core.win_gone"
    try:
        if job["state"] == "min":
            return None if _write(ax, window, "AXMinimized", True) else "core.win_refused"
        _write(ax, window, "AXMinimized", False)
        if _read(ax, window, "AXFullScreen"):
            _write(ax, window, "AXFullScreen", False)
            time.sleep(1)  # the animation out of full screen, during which a window does not move
        rect = job["work"] if job["state"] == "max" else job["rect"]
        if not rect:
            return None
        point, size = ax.AXValueCreate(ax.kAXValueCGPointType, tuple(rect[:2])), ax.AXValueCreate(ax.kAXValueCGSizeType, tuple(rect[2:]))
        # The size first and last: macOS cuts it to the screen the window is on, before and after the move.
        _write(ax, window, "AXSize", size)
        moved = _write(ax, window, "AXPosition", point)
        _write(ax, window, "AXSize", size)
        # A window with a minimum or a fixed size stays larger than asked: it moves back onto the screen.
        seen = _rect(ax, window)
        if seen and (seen[2] > rect[2] + 1 or seen[3] > rect[3] + 1):
            _write(ax, window, "AXPosition", ax.AXValueCreate(ax.kAXValueCGPointType, inside((*rect[:2], *seen[2:]), job["work"])[:2]))
        return None if moved else "core.win_refused"
    except RuntimeError as e:
        return str(e)


def _apply(jobs):
    import objc

    ax = _ax()
    with objc.autorelease_pool():
        return [_apply_one(ax, job) for job in jobs]


def _focus(id):
    import objc

    ax = _ax()
    window, element = _known.get(id, (None, None))
    if window is None:
        raise RuntimeError("core.win_gone")
    with objc.autorelease_pool():
        _write(ax, window, "AXMinimized", False)
        _write(ax, window, "AXMain", True)
        ax.AXUIElementPerformAction(window, "AXRaise")
        if not _write(ax, element, "AXFrontmost", True):
            raise RuntimeError("core.win_refused")


async def snapshot():
    return await asyncio.to_thread(_snapshot)


async def apply(jobs):
    return await asyncio.to_thread(_apply, jobs)


async def focus(window):
    await asyncio.to_thread(_focus, window)


async def keep_on_top(window, on):
    raise RuntimeError("core.win_no_top_mac")


async def reopen(path):
    """`open` shows a window of an app that runs without any, and starts one that does not run."""
    done = await asyncio.to_thread(subprocess.run, ["/usr/bin/open", "-a", path], capture_output=True, timeout=10)
    if done.returncode:
        raise RuntimeError("core.win_refused")


def watch(wake):
    return None

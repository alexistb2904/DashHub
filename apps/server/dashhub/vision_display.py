import os
import sys
import time
from contextlib import suppress

from .vision_aspect import aspect_matches

REFRESH_SECONDS = 1.0
_GEOMETRY = ("left", "top", "width", "height")


def enforce_expected_aspect(display, specs):
    for spec in specs.values():
        expected = spec.get("expected_aspect")
        if expected is not None and not aspect_matches(display["width"], display["height"], expected):
            raise RuntimeError(f"Display aspect ratio no longer matches {expected}; recalibrate Vision")


def _new_capture():
    session = os.environ.get("XDG_SESSION_TYPE")
    if sys.platform.startswith("linux") and (session == "wayland" or (
            os.environ.get("WAYLAND_DISPLAY") and session != "x11")):
        raise RuntimeError("Wayland capture requires a PipeWire portal backend (not yet implemented)")
    if sys.platform == "darwin":
        import Quartz
        if not Quartz.CGPreflightScreenCaptureAccess():
            raise PermissionError("Grant DashHub Screen Recording in macOS System Settings")
    import mss
    return mss.MSS()


def monitor_metadata(monitors):
    """JSON-safe physical display geometry; no images or native IDs are exposed."""
    return [{**{key: int(mon[key]) for key in _GEOMETRY},
             "monitor": number, "is_primary": mon.get("is_primary") is True}
            for number, mon in enumerate(monitors[1:], 1)]


def _identity_fields(mon):
    # A connector/output is preferable to a human-readable name. Monitor names
    # commonly aren't unique and Windows display numbers may be reused.
    return tuple((key, str(mon[key])) for key in ("unique_id", "output") if mon.get(key))


def _layout(monitors):
    return tuple((_identity_fields(mon), *(mon[key] for key in _GEOMETRY), mon.get("is_primary"))
                 for mon in monitors)


class DisplayCapture:
    def __init__(self, *, factory=_new_capture, clock=time.monotonic):
        self._factory, self._clock = factory, clock
        self._capture = None
        self._monitors = ()
        self._layout = ()
        self._bindings = {}
        self._resolved = {}
        self._seen_multiple = False
        self._checked = self._recovered = float("-inf")
        self._failure = None
        self.generation = 0

    def _refresh(self, now, *, recovering=False):
        self._checked = now
        candidate = None
        try:
            # MSS 10.2 caches .monitors on the instance. Open a public fresh
            # instance for the probe, but keep the warmed pixel backend if the
            # configuration matches. No reliance on MSS private cache fields.
            # https://github.com/BoboTiG/python-mss/blob/v10.2.0/src/mss/base.py
            candidate = self._factory()
            monitors = tuple(dict(m) for m in candidate.monitors)
            layout = _layout(monitors)
            if self._capture is None or recovering or layout != self._layout:
                self.close()
                self._capture, candidate = candidate, None
                self._monitors, self._layout = monitors, layout
                self._seen_multiple |= len(monitors) > 2
                self._resolved.clear()
                self.generation += 1
            self._failure = None
        except Exception as exc:
            self.close()
            self._failure = exc
            raise
        finally:
            if candidate is not None:
                with suppress(Exception):
                    candidate.close()

    def select(self, monitor):
        now = self._clock()
        if now - self._checked >= REFRESH_SECONDS:
            self._refresh(now)
        if self._failure is not None:
            raise RuntimeError(str(self._failure)) from self._failure
        if type(monitor) is not int or not 1 <= monitor <= 32:
            raise ValueError("monitor must be a physical monitor index (1..32)")
        if monitor in self._resolved:
            return self._capture, self._resolved[monitor]
        monitors = self._monitors
        if monitor not in self._bindings:
            if monitor >= len(monitors):
                raise ValueError("Selected display is unavailable")
            item = monitors[monitor]
            # Bind to the first unique stable native ID available. If a
            # stronger ID exists but disappears, never fall back to an output
            # that might now host a different screen.
            identity = next((token for token in _identity_fields(item)
                             if sum(token in _identity_fields(m) for m in monitors[1:]) == 1), None)
            self._bindings[monitor] = (identity, self._layout, len(monitors))
            self._resolved[monitor] = item
            return self._capture, item

        identity, original, original_count = self._bindings[monitor]
        if identity:
            matches = [m for m in monitors[1:] if identity in _identity_fields(m)]
            if len(matches) == 1:
                self._resolved[monitor] = matches[0]
                return self._capture, matches[0]
        elif monitor < len(monitors) and (
            self._layout == original
            or (not self._seen_multiple and original_count == len(monitors) == 2
                and not _identity_fields(monitors[monitor]))
        ):
            # Without any stable native ID, only follow geometry changes when
            # there has only been a single unidentified physical display.
            self._resolved[monitor] = monitors[monitor]
            return self._capture, monitors[monitor]
        raise RuntimeError("Selected display's identity or layout changed; restart capture and reselect the display")

    def read(self, monitor, read_regions):
        from mss.exception import ScreenShotError
        capture, display = self.select(monitor)
        try:
            return read_regions(capture, display, self.generation)
        except ScreenShotError:
            now = self._clock()
            if now - self._recovered < REFRESH_SECONDS:
                raise
            self._recovered = now
            self._refresh(now, recovering=True)
            capture, display = self.select(monitor)
            return read_regions(capture, display, self.generation)

    def close(self):
        capture, self._capture = self._capture, None
        if capture is not None:
            with suppress(Exception):
                capture.close()

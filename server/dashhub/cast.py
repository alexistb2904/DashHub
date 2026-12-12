import os
import re
import socket
import threading
import time
import traceback
from urllib.parse import quote

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

DASHCAST_ID = "84912283"
APP_BACKDROP = "E8C28D3C"
CHECK_EVERY = 30
PAGE_GRACE = 45
LOST_AFTER = 75


TOUCH = re.compile(r"hub|smart display|link view|wk9", re.I)
SHOW = re.compile(r"profile:[\w-]{1,64}|pages:[\w-]{1,64}(,[\w-]{1,64}){0,99}")


def cast_url(hub_url, show):
    """The page a screen opens: the hub itself, or pinned to one profile or some pages ("profile:<id>", "pages:<id>,<id>")."""
    kind, _, target = (show or "").partition(":")
    return f"{hub_url}?{kind}={quote(target, safe=',')}" if kind in ("profile", "pages") and target else hub_url


def shown(query):
    """What a page shows, from its address: the inverse of cast_url."""
    for kind in ("profile", "pages"):
        if query.get(kind):
            return f"{kind}:{query[kind]}"
    return ""


def discover(timeout=5):
    from pychromecast.discovery import discover_chromecasts

    devices, browser = discover_chromecasts(timeout=timeout)
    browser.stop_discovery()
    found = [{"name": d.friendly_name, "model": d.model_name or "", "ip": d.host,
              "screen": d.cast_type not in ("audio", "group"), "touch": bool(TOUCH.search(d.model_name or ""))}
             for d in devices if d.host]
    return sorted(found, key=lambda d: (not d["touch"], not d["screen"], d["name"].lower()))


def reachable(ip, port=8009, timeout=2):
    """True when something answers on the Cast port: tells "device off or wrong address" from "Cast refused"."""
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return True
    except OSError:
        return False


class Unreachable(OSError):
    pass


def _drop(dev):
    try:
        dev.disconnect(timeout=0)
    except Exception:
        pass


class CastKeeper:

    def __init__(self, hub_ip, hub_url, show="", patient=False, page=lambda ip: None):
        self.hub_ip = hub_ip
        self.hub_url = hub_url
        self.show = show
        self.patient = patient
        self.page = page
        self.reason = None
        self.busy = None
        self.loaded_at = time.time()
        self.sure_at = time.time()
        self.auto = True
        self.dev = None
        self.last_error = None
        self.wake = threading.Event()
        self.stopped = False
        self.lock = threading.Lock()
        self.phase = "idle" if hub_ip else "off"
        self.failures = 0
        self.last_ok = None
        self.since = time.time()

    def _phase(self, phase):
        if phase != self.phase:
            self.phase, self.since = phase, time.time()

    def snapshot(self):
        """Cast state for the editor: phase, last error, failures in a row, last success (epoch seconds)."""
        return {"phase": self.phase, "error": self.last_error, "failures": self.failures, "last_ok": self.last_ok,
                "since": self.since, "auto": self.auto, "reason": self.reason, "busy": self.busy}

    def lost(self, confirmed):
        """True once the page has gone unconfirmed for LOST_AFTER seconds: a screen we cannot vouch for counts as not connected."""
        if confirmed:
            self.sure_at = time.time()
        return time.time() - self.sure_at > LOST_AFTER

    def start(self, force=False):
        self.force_first = force
        if self.hub_ip:
            threading.Thread(target=self._loop, daemon=True, name="cast").start()

    def stop(self):
        self.stopped = True
        self.wake.set()
        if self.dev is not None:
            _drop(self.dev)

    def _device(self):
        dev = self.dev
        if dev is None or not dev.socket_client.is_connected:
            if dev is not None:
                _drop(dev)
            # An address that doesn't answer would hold the lock through pychromecast's timeouts (half a minute).
            if not reachable(self.hub_ip):
                raise Unreachable(f"Nothing answers at {self.hub_ip}")
            import pychromecast

            dev = pychromecast.get_chromecast_from_host((self.hub_ip, 8009, None, None, None), tries=1, timeout=8)
            dev.wait(timeout=8)
            self.dev = dev
        return dev

    def _load(self, dev, quit_first):
        if quit_first:
            dev.quit_app()
            time.sleep(3)
        from pychromecast.controllers.dashcast import DashCastController

        dash = DashCastController()
        dev.register_handler(dash)
        dash.load_url(self.hub_url, force=True)
        self.loaded_at = time.time()

    def cast(self, force=False):
        """Show the page. A forced cast takes the screen from anything else, a patient one waits until the Hub is free.
        Either way a DashHub page that shows the right pages and is connected is left alone."""
        with self.lock:
            if self.phase not in ("showing", "waiting"):
                self._phase("connecting")
            try:
                dev = self._device()
                app = dev.status.app_id if dev.status else None
                seen = self.page(self.hub_ip)
                self.busy = None
                if app == DASHCAST_ID and seen == self.show:
                    self.reason = None
                elif app == DASHCAST_ID and not force and time.time() - self.loaded_at < PAGE_GRACE:
                    self.reason = "loading"
                elif app not in (None, APP_BACKDROP, DASHCAST_ID) and self.patient and not force:
                    self.busy = dev.status.display_name or app
                    self.reason = "busy"
                    self._phase("waiting")
                    return True
                else:
                    self.reason = "loading" if app != DASHCAST_ID else "missing" if seen is None else "wrong"
                    self._load(dev, quit_first=app == DASHCAST_ID and force)
                self.last_error = None
                self.failures = 0
                self.last_ok = time.time()
                self._phase("showing")
                return True
            except Exception as e:
                self.dev = None
                self.failures += 1
                self.reason = "unreachable" if isinstance(e, Unreachable) else "refused"
                self._phase("failed")
                if self.last_error != str(e):
                    print(f"cast: {traceback.format_exc()}", flush=True)
                self.last_error = str(e) or type(e).__name__
                return False

    def recast(self):
        self.auto = True
        self.sure_at = time.time()
        return self.cast(force=True)

    def uncast(self):
        self.auto = False
        with self.lock:
            try:
                self._device().quit_app()
                self._phase("idle")
                return True
            except Exception:
                self.dev = None
                return False

    def _loop(self):
        time.sleep(2)
        force = getattr(self, "force_first", False)
        while not self.stopped:
            ok = True
            if self.auto:
                ok = self.cast(force=force)
                force = force and not ok
            # Back off after repeated failures (10 s, 20 s, 40 s… up to 2 min). A tap on "Cast again" or a wake from sleep retries now.
            self.wake.wait(CHECK_EVERY if ok else min(10 * 2 ** max(self.failures - 1, 0), 120))
            self.wake.clear()

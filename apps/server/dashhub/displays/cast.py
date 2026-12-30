import builtins
import importlib
import ipaddress
import os
import re
import socket
import sys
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
RELAUNCHES = 3
SEARCH_AFTER = 3
SEARCH_EVERY = 600


TOUCH = re.compile(r"hub|smart display|link view|wk9", re.I)
SHOW = re.compile(r"profile:[\w-]{1,64}|pages:[\w-]{1,64}(,[\w-]{1,64}){0,99}")


def cast_url(hub_url, show):
    """The page a screen opens: the hub itself, or pinned to one profile or some pages ("profile:<id>", "pages:<id>,<id>")."""
    kind, _, target = (show or "").partition(":")
    return f"{hub_url}?{kind}={quote(target, safe=',')}" if kind in ("profile", "pages") and target else hub_url


def shown(query):
    for kind in ("profile", "pages"):
        if query.get(kind):
            return f"{kind}:{query[kind]}"
    return ""


HOME_NETWORKS = [ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]


def scan_targets(addresses):
    """Every other host of the /24 around each home network address given: mDNS doesn't cross a VPN such as WireGuard."""
    nets = set()
    for address in addresses:
        try:
            ip = ipaddress.IPv4Address(address)
        except ValueError:
            continue
        if any(ip in net for net in HOME_NETWORKS):
            nets.add(ipaddress.IPv4Network(f"{ip}/24", strict=False))
    return [str(h) for net in nets for h in net.hosts() if str(h) not in addresses]


class _Requests:
    def __getattr__(self, name):
        import requests

        return getattr(requests, name)


_loading = threading.Lock()


def chromecast():
    # pychromecast imports requests, 8 MB, for calls DashHub never makes: it gets a stand-in that loads it if asked, everybody else gets the real one.
    with _loading:
        if "pychromecast" in sys.modules:
            return
        plain = builtins.__import__

        def lighter(name, globals=None, *rest, **options):
            if name == "requests" and globals and str(globals.get("__name__")).startswith("pychromecast."):
                return _Requests()
            return plain(name, globals, *rest, **options)
        builtins.__import__ = lighter
        try:
            importlib.import_module("pychromecast")
        finally:
            builtins.__import__ = plain


def _search(timeout, addresses):
    from concurrent.futures import ThreadPoolExecutor

    chromecast()
    from pychromecast.discovery import discover_chromecasts

    targets = scan_targets(addresses)
    with ThreadPoolExecutor(128) as pool:
        known = [ip for ip, cast in zip(targets, pool.map(_casts, targets)) if cast]
    devices, browser = discover_chromecasts(timeout=timeout, known_hosts=known or None)
    browser.stop_discovery()
    return devices


def find(uuid, addresses=()):
    """The address a known Cast device answers at now, None when nothing on the network has its identifier."""
    return next((d.host for d in _search(5, addresses) if d.host and str(d.uuid) == uuid and _ipv4(d.host)), None)


def _ipv4(value):
    try:
        return bool(ipaddress.IPv4Address(value))
    except ValueError:
        return False


def identity(ip):
    chromecast()
    from pychromecast.dial import get_device_info

    info = get_device_info(ip, timeout=8)
    return str(info.uuid) if info and info.uuid else None


def discover(timeout=5, addresses=()):
    devices = _search(timeout, addresses)
    found = [{"name": d.friendly_name, "model": d.model_name or "", "ip": d.host,
              "screen": d.cast_type not in ("audio", "group"), "touch": bool(TOUCH.search(d.model_name or ""))}
             for d in devices if d.host]
    return sorted(found, key=lambda d: (not d["touch"], not d["screen"], d["name"].lower()))


def _casts(ip):
    # pychromecast asks each known host in turn for 15 s: a host without its info port would stall the search.
    return reachable(ip, timeout=0.5) and (reachable(ip, 8443, 0.5) or reachable(ip, 8008, 0.5))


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

    def __init__(self, hub_ip, hub_url, show="", patient=False, page=lambda ip: None, uuid=None, identified=None, find=None, moved=None, paused=False):
        self.hub_ip = hub_ip
        self.hub_url = hub_url
        self.show = show
        self.patient = patient
        self.page = page
        self.uuid = uuid
        self.identified = identified
        self.find = find
        self.moved = moved
        self.stranger = False
        self.searched = None
        self.reason = None
        self.busy = None
        self.loaded_at = time.time()
        self.missing_at = None
        self.relaunches = 0
        self.sure_at = time.time()
        # False once the owner stopped this screen: nothing here turns it back on.
        self.auto = not paused
        self.leaving = False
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
            self._identify()
            chromecast()
            import pychromecast

            dev = pychromecast.get_chromecast_from_host((self.hub_ip, 8009, None, None, None), tries=1, timeout=8)
            self.dev = dev
            dev.wait(timeout=8)
        return dev

    def _identify(self):
        """The network can hand this address to another Cast device: the page must not land on it."""
        self.stranger = False
        if not self.identified or not _ipv4(self.hub_ip):
            return
        found = identity(self.hub_ip)
        if found and self.uuid and found != self.uuid:
            self.stranger = True
            raise Unreachable(f"Another Cast device answers at {self.hub_ip}")
        if found and not self.uuid:
            self.uuid = found
            self.identified(found)

    def _look(self):
        """True when the device was found at another address, which a new keeper takes over."""
        self.searched = time.monotonic()
        try:
            ip = self.find(self.uuid)
        except Exception as e:
            print(f"cast: search failed: {e!r}", flush=True)
            return False
        if not ip or ip == self.hub_ip or self.stopped:
            return False
        self.moved(ip)
        return True

    def _lost_address(self):
        return bool(self.reason == "unreachable" and self.uuid and self.find and _ipv4(self.hub_ip))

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
        with self.lock:
            if not self.auto:  # stopped while this call waited for its turn
                return True
            if self.phase not in ("showing", "waiting"):
                self._phase("connecting")
            try:
                dev = self._device()
                app = dev.status.app_id if dev.status else None
                seen = self.page(self.hub_ip)
                self.busy = None
                here = app == DASHCAST_ID and seen == self.show
                if here or force:
                    self.relaunches = 0
                # A page that was fine has as long to come back as one just loaded: after a sleep, it only looks for the PC every 30 seconds.
                self.missing_at = None if here or app != DASHCAST_ID else self.missing_at or time.time()
                if here:
                    self.reason = None
                elif app == DASHCAST_ID and not force and time.time() - max(self.loaded_at, self.missing_at) < PAGE_GRACE * 2 ** self.relaunches:
                    self.reason = "loading"
                elif app == DASHCAST_ID and not force and self.relaunches >= RELAUNCHES:
                    self.reason = "missing" if seen is None else "wrong"
                elif app not in (None, APP_BACKDROP, DASHCAST_ID) and self.patient and not force:
                    self.busy = dev.status.display_name or app
                    self.reason = "busy"
                    self._phase("waiting")
                    return True
                else:
                    self.reason = "loading" if app != DASHCAST_ID else "missing" if seen is None else "wrong"
                    # Our page took the place of DashCast, which hears nothing any more: only starting it again brings a dead page back.
                    # Behind Docker's gateway a page is never seen though it works, so this stops after a few tries.
                    if app == DASHCAST_ID:
                        self.relaunches += 1
                    self._load(dev, quit_first=app == DASHCAST_ID)
                self.last_error = None
                self.failures = 0
                self.last_ok = time.time()
                self._phase("showing")
                return True
            except Exception as e:
                self._forget_connection()
                self.failures += 1
                self.reason = "unreachable" if isinstance(e, Unreachable) else "refused"
                self._phase("failed")
                if self.last_error != str(e):
                    print(f"cast: {traceback.format_exc()}", flush=True)
                self.last_error = str(e) or type(e).__name__
                return False

    def _forget_connection(self):
        dev, self.dev = self.dev, None
        if dev is not None:
            _drop(dev)

    def recast(self):
        self.sure_at = time.time()
        if self.cast(force=True):
            return True
        if not self._lost_address():
            return False
        if self._look():
            return True
        if not self.stranger:
            return False
        # The owner asked for this address and the old device is nowhere: the device there is its replacement.
        self.uuid = None
        return self.cast(force=True)

    def uncast(self):
        """Takes the page off the screen and leaves another app playing there alone. A device that doesn't answer is tried again by the loop."""
        with self.lock:
            if self.auto:  # started again while this call waited for its turn
                return True
            self.reason = self.busy = self.last_error = None
            self._phase("idle")
            try:
                dev = self._device()
                if not dev.status or dev.status.app_id in (None, APP_BACKDROP, DASHCAST_ID):
                    dev.quit_app()
                self.leaving, self.failures = False, 0
                return True
            except Exception:
                self.leaving = True
                self.failures += 1
                return False
            finally:
                self._forget_connection()

    def _loop(self):
        time.sleep(2)
        force = getattr(self, "force_first", False)
        while not self.stopped:
            ok = True
            if self.auto:
                ok = self.cast(force=force)
                force = force and not ok
                if (not ok and self.failures >= SEARCH_AFTER and self._lost_address()
                        and (self.searched is None or time.monotonic() - self.searched > SEARCH_EVERY)):
                    self._look()
            elif self.leaving:
                ok = self.uncast()
            # Back off after repeated failures (10 s, 20 s, 40 s… up to 2 min). A tap on "Cast again" or a wake from sleep retries now.
            self.wake.wait(CHECK_EVERY if ok else min(10 * 2 ** max(self.failures - 1, 0), 120))
            self.wake.clear()

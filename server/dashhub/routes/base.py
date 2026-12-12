import asyncio
import contextlib
import hmac
import html
import ipaddress
import json
import re
import socket
import sys
import time
import traceback

from aiohttp import web

from .. import deck, i18n
from ..host import Host
from ..android import SCREEN_PREFIX
from .companion import NATIVE
from ..paths import raw_settings
from ..apps import installed_apps

LOCAL = {"127.0.0.1", "::1"}
PC_ONLY = {"/edit", "/setup", "/app"}
READ_ONLY = {"GET", "HEAD"}
ROLES = ("none", "view", "control")
RESTART = "restart"
VIRTUAL = re.compile(r"vEthernet|WSL|Hyper-V|VirtualBox|VMware|Loopback|docker|veth|virbr", re.I)
ICON_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}
EXT_TYPES = {".js", ".css", ".svg", ".png", ".webp"}
NO_CACHE = {"Cache-Control": "no-cache"}
CLOCK_SYNC_INTERVAL = 20


def _private(ip):
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return isinstance(address, ipaddress.IPv4Address) and address.is_private and not address.is_loopback


NAME = re.compile(r"(?=.{1,253}$)(?=.*[a-z])[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*", re.I | re.ASCII)


def device_address(value):
    try:
        return isinstance(ipaddress.ip_address(value), ipaddress.IPv4Address) and not value.startswith("127.") and value != "0.0.0.0"
    except ValueError:
        return bool(NAME.fullmatch(value)) and value.lower() != "localhost"


def _lookup(name):
    try:
        return socket.gethostbyname(name)
    except OSError:
        return ""


async def follow_names(app):
    """Devices saved under a name: a request from the address the name points to is known by that name."""
    settings = app["settings"]
    while True:
        app["names_changed"].clear()
        names = [row["ip"] for row in (*settings["casts"], *settings["clients"]) if isinstance(row, dict) and NAME.fullmatch(str(row.get("ip", "")))]
        found = await asyncio.gather(*(asyncio.to_thread(_lookup, name) for name in names))
        settings["_named"] = {ip: name for name, ip in zip(names, found) if _private(ip)}
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(app["names_changed"].wait(), 30)


def access(settings, ip):
    if ip in LOCAL:
        return "admin"
    if ip and ip.startswith(SCREEN_PREFIX):
        return "control" if ip == settings.get("_android_usb") else "none"
    if ip and any(cast["ip"] == ip for cast in settings["casts"]):
        return "control"
    for client in settings["clients"]:
        if isinstance(client, dict) and client.get("ip") == ip:
            return client["can"] if client.get("can") in ROLES else "none"
    companion = settings.get("_companion_screen")
    screen = companion(ip) if ip and companion else None
    if screen:
        return screen["can"]
    if settings["others"] != "none" and _private(ip):
        return settings["others"]
    return "none"


def screen_of(settings, ip):
    """The owner's settings for one screen: a Cast device, an allowed browser or a paired Android companion."""
    found = next((s for s in (*settings["casts"], *settings["clients"]) if isinstance(s, dict) and s.get("ip") == ip), None)
    companion = settings.get("_companion_screen")
    return found if found is not None or not ip or not companion else companion(ip)


def lens(settings, ip):
    """How a client is shown the PC: the role its data is filtered for, and whether it gets the agents' commands.
    A device the owner never added gets view-style data and no commands, even when `others` lets it in."""
    role = access(settings, ip)
    if ip and ip.startswith(SCREEN_PREFIX):
        return ("view" if role != "none" else role), False
    if ip in LOCAL:
        return role, True
    screen = screen_of(settings, ip)
    if screen is None:
        return ("view" if role != "none" else role), False
    return role, screen.get("commands") is not False


def _refused(app, ip):
    if not _private(ip):
        return
    refused = app["refused"]
    refused.pop(ip, None)
    refused[ip] = time.time()
    while len(refused) > 16:
        refused.pop(next(iter(refused)))


REFUSED_PAGE = """<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="5"><title>DashHub</title>
<style>html{{color-scheme:dark}}body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#08070d;color:#d8d0cd;
font:15px/1.35 "Google Sans","Segoe UI",Roboto,system-ui,sans-serif}}main{{max-width:420px;margin:24px;padding:24px;border-radius:14px;background:#1a191f}}
h1{{margin:0 0 12px;font-size:22px;font-weight:500;line-height:1.15}}p{{margin:0 0 12px}}b{{font-weight:500}}
code{{padding:2px 8px;border-radius:8px;background:#27252e;font:15px ui-monospace,"Cascadia Mono",Consolas,monospace}}small{{color:#a0978f;font-size:13px}}</style></head>
<body><main><h1>{title}</h1><p>{how}</p><p><code>{ip}</code></p><small>{retry}</small></main></body></html>"""


def refused_page(ip):
    text = {"title": i18n.t("core.refused_title"), "how": i18n.t("core.refused_how"), "retry": i18n.t("core.refused_retry"), "ip": str(ip), "lang": i18n.current()}
    return web.HTTPForbidden(text=REFUSED_PAGE.format(**{k: html.escape(v) for k, v in text.items()}), content_type="text/html",
                             headers={"Cache-Control": "no-store", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})


TAILSCALE = ipaddress.ip_network("100.64.0.0/10")


def _webhook_path(path):
    return path in ("/api/push", "/api/notify") or path.startswith(("/api/push/", "/api/goto/", "/api/run/"))


class WebhookLimits:
    """Per-address limits for webhook senders on the network. Ten wrong keys in a minute shut the address out for five
    minutes, right key or not, so a key can't be guessed. A sender with a key gets 60 requests per 10 seconds."""

    FAILS, FAIL_WINDOW, LOCKOUT = 10, 60.0, 300.0
    BURST, BURST_WINDOW = 60, 10.0

    def __init__(self):
        self.fails, self.locked, self.hits = {}, {}, {}

    def _trim(self, table, ip, window, now):
        times = [t for t in table.get(ip, ()) if now - t < window]
        if times:
            table[ip] = times
        else:
            table.pop(ip, None)
        return times

    def blocked(self, ip, now=None):
        now = time.monotonic() if now is None else now
        until = self.locked.get(ip)
        if until and until > now:
            return True
        self.locked.pop(ip, None)
        return False

    def failed(self, ip, now=None):
        now = time.monotonic() if now is None else now
        times = self._trim(self.fails, ip, self.FAIL_WINDOW, now) + [now]
        self.fails[ip] = times
        if len(times) >= self.FAILS:
            self.locked[ip] = now + self.LOCKOUT
            self.fails.pop(ip, None)
        if len(self.fails) > 1024:
            self.fails.pop(next(iter(self.fails)))

    def allow(self, ip, now=None):
        now = time.monotonic() if now is None else now
        times = self._trim(self.hits, ip, self.BURST_WINDOW, now)
        if len(times) >= self.BURST:
            return False
        self.hits[ip] = times + [now]
        if len(self.hits) > 1024:
            self.hits.pop(next(iter(self.hits)))
        return True


LIMITS = WebhookLimits()
READ_PATH = re.compile(r"/api/push(/[A-Za-z0-9_-]{1,64})?")


def webhook(req, remote):
    """The access a request from another machine gets with a key of the Webhooks extension: "write" with the
    webhook key, "read" with the read key on the GET endpoints, otherwise None. Keys work only from the local network
    or Tailscale, only while the owner accepts webhooks from other machines, and only on the webhook endpoints."""
    if not _webhook_path(req.path):
        return None
    try:
        address = ipaddress.ip_address(remote or "")
    except ValueError:
        return None
    if not (_private(remote) or address in TAILSCALE):
        return None
    plugin = req.app["host"].plugins.get("push") if "host" in req.app else None
    if not plugin or not getattr(plugin, "accepts_lan", lambda: False)():
        return None
    given = req.headers.get("Authorization", "").removeprefix("Bearer ").strip() or req.query.get("token", "")
    if not given:
        return None
    if LIMITS.blocked(remote):
        raise web.HTTPTooManyRequests(text="Too many wrong keys from this address. Try again in five minutes.\n",
                                      headers={"Retry-After": str(int(LIMITS.LOCKOUT))})
    given = given.encode()
    write = hmac.compare_digest(given, plugin.webhook_key().encode())
    read_key = getattr(plugin, "read_key", lambda: "")().encode()
    read = bool(read_key) and hmac.compare_digest(given, read_key)
    if not (write or read):
        LIMITS.failed(remote)
        return None
    if not LIMITS.allow(remote):
        raise web.HTTPTooManyRequests(text="Slow down: 60 requests per 10 seconds at most.\n", headers={"Retry-After": "10"})
    if write:
        return "write"
    return "read" if req.method in ("GET", "HEAD") and READ_PATH.fullmatch(req.path) else None


def guard(settings):
    hosts = {f"{h}:{settings['port']}" for h in ("127.0.0.1", "localhost", settings["pc_ip"])}

    @web.middleware
    async def middleware(req, handler):
        bridge = req.app.get("android")
        usb = bridge is not None and bridge.is_request(req)
        address = req.remote
        named = settings.get("_named", {}).get(address)
        if named:
            req = req.clone(remote=named)
        if req.path in NATIVE:
            if req.method != "POST" or "companion" not in req.app:
                raise web.HTTPForbidden()
            if usb:
                bridge.verify_request(req)
                if not bridge.screen:
                    raise web.HTTPForbidden()
                req["companion_link"] = bridge.screen
            elif not _private(address) or req.host not in hosts:
                raise web.HTTPForbidden()
            elif req.headers.get("Origin", f"http://{req.host}") not in (f"http://{req.host}", f"https://{req.host}"):
                raise web.HTTPForbidden()
            # Exact native endpoints: the ticket or bearer authenticates the device, not its IP.
            return await handler(req)
        if usb:
            req = bridge.request(req)
        role = access(settings, req.remote)
        if role != "admin" and _webhook_path(req.path) and (level := webhook(req, address)):
            # A webhook sender is a program, not a screen: no Host or Origin of ours to check, the key is the proof.
            req["role"] = req["see"] = "webhook"
            req["webhook"] = level
            req["commands"] = False
            return await handler(req)
        # Speakers on the network fetch the built-in sounds without being allowed as screens.
        if role == "none" and not (req.method == "GET" and req.path.startswith("/sounds/") and _private(address)):
            _refused(req.app, req.remote)
            if req.method == "GET" and req.path == "/":
                raise refused_page(req.remote)
            raise web.HTTPForbidden()
        if not usb and req.host not in hosts:
            raise web.HTTPForbidden()
        origin = req.headers.get("Origin")
        if not usb and origin and origin.removeprefix("http://") not in hosts:
            raise web.HTTPForbidden()
        if req.method != "GET" and not origin and req.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"):
            raise web.HTTPForbidden()
        if role != "admin" and (req.path in PC_ONLY or req.path.startswith("/api/admin/")):
            raise web.HTTPForbidden()
        if role == "view" and req.method not in READ_ONLY:
            raise web.HTTPForbidden()
        req["role"] = role
        req["see"], req["commands"] = lens(settings, req.remote)
        try:
            return await handler(req)
        except (web.HTTPException, ConnectionError):
            raise
        except Exception:
            print(f"{req.method} {req.path} failed:\n{traceback.format_exc()}", flush=True)
            raise web.HTTPInternalServerError() from None

    return middleware


def _host(req) -> Host:
    return req.app["host"]


def _widget(req):
    widget = deck.find(_host(req).deck, req.match_info["wid"])
    if not widget:
        raise web.HTTPNotFound()
    return widget


def _sse(event, data):
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode()


async def _installed(app):
    if "apps" not in app:
        try:
            app["apps"] = await asyncio.to_thread(installed_apps)
        except (OSError, RuntimeError) as e:
            print(f"Installed apps unavailable: {e}", flush=True)
            return []
    return app["apps"]


# The desktop app's tray menu items, translated here so the app needs no catalog of its own.
# Tray menu items and their texts, written out so the i18n test sees each key in use.
TRAY = {"open": "core.tray_open", "recast": "core.tray_recast", "uncast": "core.tray_uncast", "restart": "core.tray_restart",
        "log": "core.tray_log", "update_install": "core.tray_update_install", "update_check": "core.tray_update_check",
        "update_force": "core.tray_update_force", "quit": "core.tray_quit"}


def _managed_event(event, **details):
    print("DASHHUB " + json.dumps({"event": event, **details}), file=sys.__stdout__, flush=True)


def _announce(app, event):
    if not app["managed"]:
        return
    running = app["settings"]
    line = {"event": event, "port": running["port"], "url": f"http://127.0.0.1:{running['port']}/app",
            "hub_url": running["hub_url"], "lang": i18n.current(), "autostart": raw_settings()["autostart"],
            "tray": {item: i18n.t(key) for item, key in TRAY.items()}}
    _managed_event(**line)

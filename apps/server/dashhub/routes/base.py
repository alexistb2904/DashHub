import asyncio
import contextlib
import hmac
import html
import ipaddress
import json
import os
import re
import socket
import functools
import sys
import time
import traceback

from urllib.parse import urlsplit

from aiohttp import web

from ..dashboard import deck
from ..displays import devices, display_failover
from ..core import i18n
from ..extensions.host import Host
from ..mobile.android import SCREEN_PREFIX
from ..displays.old_tablets import MARK
from .companion import NATIVE
from ..core.paths import offered, raw_settings
from ..platform.apps import installed_apps

LOCAL = {"127.0.0.1", "::1"}
PC_ONLY = {"/edit", "/setup", "/app", "/desktop"}
READ_ONLY = {"GET", "HEAD"}
ROLES = ("none", "view", "control")
RESTART = "restart"
VIRTUAL = re.compile(r"vEthernet|WSL|Hyper-V|VirtualBox|vboxnet|VMware|Loopback|docker|veth|virbr|^br-[0-9a-f]{12}$", re.I)
ICON_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}
EXT_TYPES = {".js", ".css", ".svg", ".png", ".webp"}
NO_CACHE = {"Cache-Control": "no-cache"}
CLOCK_SYNC_INTERVAL = 20


def container_gateway(route="/proc/net/route"):
    """In a container, its default gateway: a device seen at this address was rewritten by Docker's network, so every
    device that reaches the server the same way shares it."""
    if not (os.path.exists("/.dockerenv") or os.path.exists("/run/.containerenv")):
        return None
    try:
        with open(route, encoding="ascii") as f:
            for line in f.read().splitlines()[1:]:
                fields = line.split()
                if len(fields) > 7 and fields[1] == "00000000" and fields[7] == "00000000":
                    gateway = socket.inet_ntoa(int(fields[2], 16).to_bytes(4, sys.byteorder))
                    return None if gateway == "0.0.0.0" else gateway
    except (OSError, ValueError):
        pass
    return None


@functools.cache
def shared_address():
    return container_gateway()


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
    # Docker's gateway stands for every device it rewrote, so "every other device" never covers it: only an explicit entry does.
    if settings["others"] != "none" and _private(ip) and ip != shared_address():
        return settings["others"]
    return "none"


def screen_of(settings, ip):
    found = next((s for s in (*settings["casts"], *settings["clients"]) if isinstance(s, dict) and s.get("ip") == ip), None)
    companion = settings.get("_companion_screen")
    return found if found is not None or not ip or not companion else companion(ip)


def display_peer(settings, ip):
    screen = screen_of(settings, ip)
    if screen is None:
        return None
    return display_failover.origin(screen.get("display_failover") or settings.get("display_failover"))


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


def _unknown_host(server):
    # A name this DashHub doesn't know can be a page trying to reach it through DNS rebinding: refused, but said plainly.
    return i18n.t("core.unknown_host_server" if server else "core.unknown_host") + "\n"


def _refused(app, ip):
    if not _private(ip):
        return
    refused = app["refused"]
    now = time.time()
    # The access list shows the last 15 minutes: a device back after that is waiting again, so the PC says it again.
    new = now - (refused.pop(ip, None) or 0) > 900
    refused[ip] = now
    while len(refused) > 16:
        refused.pop(next(iter(refused)))
    host = app.get("host")
    usage = getattr(host, "usage", None)
    if new and getattr(host, "managed", False) and usage and not app["settings"].get("_server") and not usage.editing():
        _notify_pc(i18n.t("core.device_asks_title"), i18n.t("core.device_asks_body", ip=ip))


def _notify_pc(title, body, buttons=(), on_answer=None, port=None):
    from ..platform import overlay

    async def send():
        try:
            await overlay.notify(title, body, buttons, on_answer, CLAIM_TTL, port)
        except Exception as e:
            print(f"notification failed: {e!r}", flush=True)
    with contextlib.suppress(RuntimeError):
        asyncio.get_running_loop().create_task(send())


REFUSED_PAGE = """<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="5"><title>DashHub</title>
<style>html{{color-scheme:dark}}body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#08070d;color:#d8d0cd;
font:15px/1.35 "Google Sans","Segoe UI",Roboto,system-ui,sans-serif}}main{{max-width:420px;margin:24px;padding:24px;border-radius:14px;background:#1a191f}}
h1{{margin:0 0 12px;font-size:22px;font-weight:500;line-height:1.15}}p{{margin:0 0 12px}}b{{font-weight:500}}
code{{padding:2px 8px;border-radius:8px;background:#27252e;font:15px ui-monospace,"Cascadia Mono",Consolas,monospace}}small{{color:#a0978f;font-size:13px}}</style></head>
<body><main><h1>{title}</h1>{steps}<small>{retry}</small></main></body></html>"""


def refused_page(ip, server=False, editor="", moved=False):
    ip = str(ip)
    if moved:
        steps = [("core.refused_editor_server", editor), ("core.refused_moved_server", None)] if server else [("core.refused_moved_pc", None)]
    elif not server:
        steps = [("core.refused_where", ip)]
    elif ip in LOCAL:
        steps = [("core.refused_local_server", None)]
    elif ip == shared_address():
        steps = [("core.refused_editor_server", editor), ("core.refused_shared", None)]
    else:
        steps = [("core.refused_editor_server", editor), ("core.refused_allow", ip)]
    body = "".join(f"<p>{html.escape(i18n.t(key, ip=ip))}</p>" + (f"<p><code>{html.escape(value)}</code></p>" if value else "") for key, value in steps)
    page = REFUSED_PAGE.format(title=html.escape(i18n.t("core.refused_moved_title" if moved else "core.refused_title")), steps=body, retry=html.escape(i18n.t("core.refused_retry")),
                               lang=html.escape(i18n.current()))
    return web.HTTPForbidden(text=page, content_type="text/html",
                             headers={"Cache-Control": "no-store", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"})


TAILSCALE = ipaddress.ip_network("100.64.0.0/10")


def _tailnet(ip):
    try:
        return ipaddress.ip_address(ip) in TAILSCALE
    except ValueError:
        return False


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


AGENT_REMOTE = "/p/agents/remote"


def agent_pc(req, remote):
    """The PC an AI agent's event comes from, when it carries the key of a PC added in the AI agents settings. Keys work only
    from this PC, the local network or Tailscale."""
    if not (remote in LOCAL or _private(remote) or _tailnet(remote)):
        return None
    plugin = req.app["host"].plugins.get("agents") if "host" in req.app else None
    given = req.headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if not plugin or not hasattr(plugin, "remote_key") or not given or len(given) > 200:
        return None
    if LIMITS.blocked(remote):
        raise web.HTTPTooManyRequests(text="Too many wrong keys from this address. Try again in five minutes.\n",
                                      headers={"Retry-After": str(int(LIMITS.LOCKOUT))})
    pc = plugin.remote_key(given)
    if not pc:
        LIMITS.failed(remote)
    return pc


# On a DashHub server, paths anyone on the network may reach: the health check, the editor's sign-in and the PCs' link.
SERVER_PUBLIC = {"/healthz", "/login", "/api/login", "/api/logout", "/link/ca", "/link/pair", "/link/ws"}
SESSION_LOOPBACK = "127.0.0.1"


def server_hosts(settings, tls_port):
    from ..hosting.pki import local_names

    extra = [h.strip().lower() for h in os.environ.get("DASHHUB_HOSTS", "").split(",") if h.strip()]
    names, ips = local_names(extra)
    found = {*names, *ips, *offered(settings), "127.0.0.1", "localhost"}
    out = {f"{h}:{port}" for h in found for port in (settings["port"], tls_port)}
    out |= {f"[{h}]:{port}" for h in found if ":" in h for port in (settings["port"], tls_port)}
    return out | set(extra)


def _server_gate(req, settings, hosts):
    """A server's editor answers only to a signed-in browser over HTTPS. Returns the request as the rest of DashHub sees it."""
    from ..hosting.admin_auth import COOKIE
    from .login import admin_network, secure_url

    auth = req.app["admin_auth"]
    token = req.cookies.get(COOKIE)
    signed_in = req.secure and auth.session(token) and admin_network(req)
    if signed_in:
        clone = req.clone(remote=SESSION_LOOPBACK)
        clone["session"] = token
        return clone
    if req.remote in LOCAL:
        # A reverse proxy on the server itself must not open the editor to everyone it forwards.
        req = req.clone(remote="loopback")
    if req.path in PC_ONLY and req.method == "GET":
        raise web.HTTPFound(secure_url(req, f"/login?next={req.path}"))
    if req.path.startswith("/api/admin/"):
        raise web.HTTPUnauthorized(text="Sign in to the editor first.\n")
    return req


CLAIM_TTL = 600


def claim_of(app, ip):
    claim = app.get("claims", {}).get(ip)
    return claim if claim and time.time() - claim["at"] < CLAIM_TTL and claim["from"] in {c.get("ip") for c in app["settings"]["clients"]} else None


def _claim(app, old, ip, key):
    """A browser DashHub knows comes from a new address while the old one is in use: the owner says whether it is the same device."""
    claims, new = app["claims"], not claim_of(app, ip)
    claims[ip] = {"from": old, "key": key, "at": time.time()}
    while len(claims) > 16:
        claims.pop(next(iter(claims)))
    host, settings = app["host"], app["settings"]
    if new and getattr(host, "managed", False) and not settings.get("_server") and not host.usage.editing():
        row = next(c for c in settings["clients"] if c.get("ip") == old)
        _notify_pc(i18n.t("core.moved_title", name=row.get("name") or old), i18n.t("core.moved_body", ip=ip, old=old),
                   (i18n.t("core.moved_yes"), i18n.t("core.moved_no")), lambda button: settle_claim(app, ip, button == 0), settings["port"])


def settle_claim(app, ip, same):
    claim = claim_of(app, ip)
    app["claims"].pop(ip, None)
    if not claim:
        return False
    if same:
        return devices.move(app, "clients", claim["from"], ip, claim["key"])
    # From now on it is a device like any other, which the owner can still allow by itself.
    app["known"].drop(claim["key"])
    app["refused"][ip] = time.time()
    return True


def _follow(req, settings, hosts):
    """An allowed browser that the network gave a new address keeps its place: its cookie proves it is the same one."""
    known, token = req.app.get("known"), req.cookies.get(devices.screen_cookie(settings))
    ip = req.remote
    if not known or not token or not (_private(ip) or _tailnet(ip)) or ip == shared_address() or req.host.lower() not in hosts:
        return
    held = known.holder(token)
    if held is None or held["ip"] == ip or screen_of(settings, ip) is not None:
        return
    # The old address still shows pages on another browser: perhaps a router or a VPN that several devices share.
    if any(getattr(q, "ip", None) == held["ip"] and getattr(q, "token", None) != token for q in req.app["host"].clients):
        return _claim(req.app, held["ip"], ip, devices.digest(token))
    devices.move(req.app, "clients", held["ip"], ip)


def _remember(req, settings, resp):
    known, name = req.app.get("known"), devices.screen_cookie(settings)
    ip = req.remote
    if (not known or resp.prepared or not (_private(ip) or _tailnet(ip)) or ip == shared_address()
            or not any(isinstance(c, dict) and c.get("ip") == ip for c in settings["clients"])):
        return
    token = req.cookies.get(name)
    held = known.holder(token)
    if held is None:
        token = known.issue(ip)
    elif held["ip"] != ip:
        return
    if token:
        resp.set_cookie(name, token, max_age=400 * 86400, path="/", httponly=True, samesite="Lax")


def guard(settings):
    """The access check of every request. The order matters, each step only sees what the ones before it let through:
    1. where it comes from: a cable, Bluetooth, the drawer of old tablets, or the network;
    2. the addresses of the Android app and of the agents on another PC, which carry their own proof;
    3. on a server, what anyone may open, then the sign-in of the editor;
    4. the role of the sender's address, or the key of a webhook. Without either it stops here, except for the built-in sounds;
    5. the Host and Origin headers, against other sites open in the same browser;
    6. what only the editor may do, then what a view-only screen may do."""
    # The PC's own name, bare or under a zone no public site can have, so a screen may be given the name instead of the address.
    name = socket.gethostname().lower().split(".")[0]
    names = (name, *(f"{name}.{zone}" for zone in ("local", "lan", "home", "home.arpa"))) if name else ()
    # Every address of this PC: a bare IP can't be a rebinding name. follow_addresses adds those that appear later.
    hosts = {f"{h}:{settings['port']}" for h in ("127.0.0.1", "localhost", settings["pc_ip"], *settings.get("_local", ()), *names)}
    settings["_hosts"] = hosts
    server = bool(settings.get("_server"))
    if server:
        hosts |= server_hosts(settings, settings["_tls_port"])

    @web.middleware
    async def middleware(req, handler):
        bridge = req.app.get("android")
        usb = bridge is not None and bridge.is_request(req)
        tablets = req.app.get("old_tablets")
        drawn = tablets is not None and tablets.is_request(req)
        if drawn:
            req = tablets.request(req)
        elif req.remote in LOCAL and MARK in req.headers.get("User-Agent", ""):
            # A page drawn for an old tablet only comes through its own port: here it would be taken for this PC.
            raise web.HTTPForbidden()
        radio = req.app.get("bluetooth")
        wireless = radio is not None and radio.is_request(req)
        if wireless:
            req = radio.request(req, req.path in NATIVE)
        inner = usb or drawn or wireless
        address = req.remote
        named = settings.get("_named", {}).get(address)
        if named:
            req = req.clone(remote=named)
        if drawn and (req.path in NATIVE or req.path == AGENT_REMOTE):
            raise web.HTTPForbidden()
        if req.path in NATIVE:
            if req.method != "POST" or "companion" not in req.app:
                raise web.HTTPForbidden()
            if usb:
                bridge.verify_request(req)
                if not bridge.screen:
                    raise web.HTTPForbidden()
                req["companion_link"] = bridge.screen
            elif wireless:
                pass
            elif not (_private(address) or _tailnet(address)) or req.host.lower() not in hosts:
                raise web.HTTPForbidden()
            elif req.headers.get("Origin", f"http://{req.host}") not in (f"http://{req.host}", f"https://{req.host}"):
                raise web.HTTPForbidden()
            # Exact native endpoints: the ticket or bearer authenticates the device, not its IP.
            return await handler(req)
        if req.path == AGENT_REMOTE and not usb:
            pc = agent_pc(req, address)
            if not pc or req.method != "POST":
                raise web.HTTPForbidden()
            req["agent_pc"] = pc
            req["role"] = req["see"] = "webhook"
            req["commands"] = False
            return await handler(req)
        if server:
            if req.path in SERVER_PUBLIC or (req.path.startswith("/link/") and req.secure):
                if req.path not in ("/link/ca", "/link/pair", "/link/ws") and req.host.lower() not in hosts:
                    raise web.HTTPForbidden(text=_unknown_host(server))
                origin = req.headers.get("Origin")
                if origin and urlsplit(origin).netloc.lower() not in hosts:
                    raise web.HTTPForbidden()
                req["role"] = req["see"] = "none"
                req["commands"] = False
                return await handler(req)
            req = _server_gate(req, settings, hosts)
        if usb:
            req = bridge.request(req)
        elif not inner:
            _follow(req, settings, hosts)
        role = access(settings, req.remote)
        if role != "admin" and _webhook_path(req.path) and (level := webhook(req, address)):
            # A webhook sender is a program, not a screen: no Host or Origin of ours to check, the key is the proof.
            req["role"] = req["see"] = "webhook"
            req["webhook"] = level
            req["commands"] = False
            return await handler(req)
        # A program calling a webhook without a valid key is not a screen asking in: no access request, a logged refusal.
        if role == "none" and _webhook_path(req.path):
            reason = i18n.t("core.webhook_refused")
            plugin = req.app["host"].plugins.get("push") if "host" in req.app else None
            if plugin is not None and hasattr(plugin, "note_call"):
                plugin.note_call(req.method, req.path, req.remote, 403, reason)
            raise web.HTTPForbidden(text=reason + "\n")
        # Speakers on the network fetch the built-in sounds without being allowed as screens.
        if role == "none" and not (req.method == "GET" and req.path.startswith("/sounds/") and _private(address)):
            claimed = claim_of(req.app, req.remote)
            if not claimed:
                _refused(req.app, req.remote)
            if req.method == "GET" and req.path in ("/", "/old-tablet"):
                if server and not req.app["admin_auth"].configured:
                    from .login import _page, welcome_page

                    return _page(welcome_page(req))
                if not server:
                    raise refused_page(req.remote, moved=bool(claimed))
                from .login import secure_url

                raise refused_page(address, True, secure_url(req, "/edit"), bool(claimed))
            raise web.HTTPForbidden()
        if not inner and req.host.lower() not in hosts:
            raise web.HTTPForbidden(text=_unknown_host(server))
        origin = req.headers.get("Origin")
        if req.path == display_failover.READY_PATH:
            # One credential-free probe for an explicitly paired screen and the configured reciprocal origin.
            peer = display_peer(settings, req.remote)
            if (inner or req.method != "GET" or req.query_string or role not in ("view", "control")
                    or not peer or origin != peer):
                raise web.HTTPForbidden()
        elif not inner and origin and urlsplit(origin).netloc.lower() not in hosts:
            raise web.HTTPForbidden()
        if req.method != "GET" and not origin and req.headers.get("Sec-Fetch-Site", "same-origin") not in ("same-origin", "none"):
            raise web.HTTPForbidden()
        if role != "admin" and (req.path in PC_ONLY or req.path.startswith("/api/admin/")):
            raise web.HTTPForbidden()
        # A view-only screen still says what it shows: its report changes nothing on the PC but its own entry. The touches of an
        # old tablet land in a page that has its rights.
        if role == "view" and req.method not in READ_ONLY and req.path not in ("/api/screen", "/api/audio", "/api/old-tablet/touch"):
            raise web.HTTPForbidden()
        req["role"] = role
        req["see"], req["commands"] = lens(settings, req.remote)
        try:
            resp = await handler(req)
            if req.method == "GET" and req.path == "/" and not inner:
                _remember(req, settings, resp)
            if wireless:
                radio.shrink(req, resp)
            return resp
        except (web.HTTPException, ConnectionError):
            raise
        except Exception:
            print(f"{req.method} {req.path} failed:\n{traceback.format_exc()}", flush=True)
            raise web.HTTPInternalServerError() from None

    return middleware


async def json_object(req):
    try:
        body = await req.json()
    except ValueError:
        raise web.HTTPBadRequest() from None
    if not isinstance(body, dict):
        raise web.HTTPBadRequest()
    return body


def _host(req) -> Host:
    return req.app["host"]


def _device(req):
    if req.remote in LOCAL and urlsplit(req.headers.get("Referer", "")).path == "/desktop" and not req.app["settings"].get("_server"):
        return devices.DESKTOP
    return devices.for_ip(req.app, req.remote)


def _widget(req):
    widget = deck.find(_host(req).deck_for(_device(req)), req.match_info["wid"])
    if not widget:
        raise web.HTTPNotFound()
    return widget


def _sse(event, data):
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode("utf-8", "replace")


async def _installed(app):
    if "apps" not in app:
        try:
            app["apps"] = await asyncio.to_thread(installed_apps)
        except (OSError, RuntimeError) as e:
            print(f"Installed apps unavailable: {e}", flush=True)
            return []
    return app["apps"]


# Items of the tray menu and of the macOS menu bar (`menu_`) and their texts, written out so the i18n test sees each key in use.
TRAY = {"open": "core.tray_open", "recast": "core.tray_recast", "uncast": "core.tray_uncast", "restart": "core.tray_restart",
        "log": "core.tray_log", "update_install": "core.tray_update_install", "update_check": "core.tray_update_check",
        "update_force": "core.tray_update_force", "quit": "core.tray_quit",
        "menu_about": "core.menu_about", "menu_services": "core.menu_services", "menu_hide": "core.menu_hide",
        "menu_hide_others": "core.menu_hide_others", "menu_quit": "core.menu_quit", "menu_file": "core.menu_file",
        "menu_close": "core.menu_close", "menu_edit": "core.menu_edit", "menu_undo": "core.menu_undo",
        "menu_redo": "core.menu_redo", "menu_cut": "core.menu_cut", "menu_copy": "core.menu_copy",
        "menu_paste": "core.menu_paste", "menu_select_all": "core.menu_select_all", "menu_view": "core.menu_view",
        "menu_fullscreen": "core.menu_fullscreen", "menu_window": "core.menu_window", "menu_minimize": "core.menu_minimize",
        "menu_zoom": "core.menu_zoom", "menu_help": "core.menu_help"}
TRAY_ALL = {"recast": "core.tray_recast_all", "uncast": "core.tray_uncast_all"}


def _managed_event(event, **details):
    print("DASHHUB " + json.dumps({"event": event, **details}), file=sys.__stdout__, flush=True)


def _announce(app, event):
    if not app["managed"]:
        return
    running = app["settings"]
    casts = [{"ip": d["ip"], "name": d["name"], "on": not d["paused"]} for d in devices.listed(app) if d["kind"] == "cast"]
    texts = {**TRAY, **(TRAY_ALL if len(casts) > 1 else {})}
    line = {"event": event, "port": running["port"], "url": f"http://127.0.0.1:{running['port']}/app",
            "hub_url": running["hub_url"], "lang": i18n.current(), "autostart": raw_settings()["autostart"],
            "tray": {item: i18n.t(key) for item, key in texts.items()}, "casts": casts}
    _managed_event(**line)

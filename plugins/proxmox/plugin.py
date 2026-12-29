import asyncio
import ipaddress
import re
from urllib.parse import quote, urlsplit

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, button, field, preset

TOKEN_ID = re.compile(r"[^\s=!@]+@[^\s=!@]+![A-Za-z][A-Za-z0-9._-]*")
SECRET = re.compile(r"[A-Za-z0-9-]{8,64}")
WHAT = ("start", "shutdown", "stop", "reboot")
POWER_TIMEOUT = aiohttp.ClientTimeout(total=30)
BAD = (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, TypeError, AttributeError, LookupError)
GUEST = field("guest", "proxmox.guest", kind="remote", url="/p/proxmox/guests", custom=True, help="proxmox.guest_help")


class ProxmoxError(Exception):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


def server_url(text):
    text = str(text or "").strip().rstrip("/")
    try:
        parts = urlsplit(text)
    except ValueError:
        return ""
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.query or parts.fragment:
        return ""
    if parts.scheme == "http":
        try:
            ip = ipaddress.ip_address(parts.hostname)
        except ValueError:
            return text
        if not (ip.is_private or ip.is_loopback or ip.is_link_local):
            return ""
    return text


def number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0 else None


def shape(node):
    if not isinstance(node, dict) or node.get("type") not in ("qemu", "lxc") or node.get("template") or not isinstance(node.get("vmid"), int):
        return None
    cpu = number(node.get("cpu"))
    return {"id": str(node["vmid"]), "name": str(node.get("name") or node["vmid"])[:80], "node": str(node.get("node") or "")[:60],
            "kind": node["type"], "status": str(node.get("status") or "unknown").lower(), "cpu": round(cpu * 100, 1) if cpu is not None else None,
            "cpus": number(node.get("maxcpu")), "mem": number(node.get("mem")), "maxmem": number(node.get("maxmem")),
            "uptime": number(node.get("uptime"))}


class Proxmox(Plugin):
    id = "proxmox"
    scope = "network"
    name = "proxmox.name"
    description = "proxmox.description"
    icon = "proxmox"
    opt_in = True
    on_demand = True
    setup_help = "proxmox.token_help"
    interval = 15
    stream_deck_support = {"proxmox.guests": "keys"}
    settings = [
        field("url", "proxmox.address", required=True, help="proxmox.address_help"),
        field("token_id", "proxmox.token_id", required=True, help="proxmox.token_id_help"),
        field("token", "proxmox.token", kind="secret", required=True, help="proxmox.token_help"),
        field("insecure", "proxmox.self_signed", kind="bool", default=False, help="proxmox.self_signed_help"),
    ]
    widgets = [
        dict(type="proxmox.guests", may=["proxmox.power"], label="proxmox.guests", icon="computer", w=6, h=4, fields=[
            field("only_running", "proxmox.only_running", kind="bool", default=False),
        ]),
    ]
    presets = [
        preset("proxmox.running", "computer", "value", text="{proxmox.running}/{proxmox.total}", label="proxmox.running", icon="computer"),
        button("proxmox.start_a_guest", "power", "proxmox.power", what="start", guest=""),
    ]

    def stream_deck(self, w, wide, high):
        s = self.host.state.get("proxmox") or {}
        guests = [g for g in s.get("guests") or [] if not w.get("only_running") or g["status"] == "running"]
        if not s.get("guests") or (wide * high > 1 and not guests):
            return keyart.away("computer")
        if wide * high == 1:
            bad = any(g["status"] not in ("running", "stopped") for g in s["guests"])
            return {"faces": [keyart.big(f"{s['running']}/{s['total']}", icon="computer", fill=keyart.ALERT if bad else None)]}

        def face(g):
            def power(what):
                return [{"do": "proxmox.power", "guest": g["id"], "what": what}]

            if g["status"] == "stopped":
                return {"t": "icon", "icon": "play", "foot": g["name"], "off": True, "do": power("start")}
            if g["status"] == "running":
                cpu = "…" if g["cpu"] is None else f"{round(g['cpu'])} %"
                return keyart.big(cpu, g["name"], icon="computer", do=power("shutdown"), confirm="power")
            return {"t": "icon", "icon": "alert", "foot": g["name"], "fill": keyart.ALERT, "do": power("shutdown"), "confirm": "power"}

        return {"faces": [face(g) for g in guests], "more": True}

    async def start(self):
        self.problem = "setup"
        self.guests = []
        self._publish()

    def status(self):
        return None if self.problem is None else self._message(self.problem)

    def _message(self, kind):
        return self.t({"setup": "proxmox.enter_the_address_and_token", "address": "proxmox.check_the_address", "insecure": "proxmox.use_https",
                       "auth": "proxmox.token_refused", "rights": "proxmox.token_lacks_rights", "cert": "proxmox.untrusted_certificate",
                       "redirect": "proxmox.server_redirects", "not_proxmox": "proxmox.not_proxmox", "server": "proxmox.server_error",
                       "missing": "proxmox.guest_not_found"}.get(kind, "proxmox.isnt_answering"))

    def _auth(self):
        text = str(self.config.get("url") or "").strip()
        base = server_url(text)
        token_id, secret = str(self.config.get("token_id") or "").strip(), str(self.config.get("token") or "").strip()
        if not base:
            raise ProxmoxError("insecure" if text.startswith("http://") and urlsplit(text).hostname else "address" if text else "setup")
        if not token_id or not secret:
            raise ProxmoxError("setup")
        if not TOKEN_ID.fullmatch(token_id) or not SECRET.fullmatch(secret):
            raise ProxmoxError("auth")
        return base, {"Authorization": f"PVEAPIToken={token_id}={secret}", "Accept": "application/json"}

    async def _call(self, method, path, timeout=None):
        base, headers = self._auth()
        try:
            # never follow a redirect: it could carry the token to another server
            async with self.http.request(method, base + "/api2/json" + path, headers=headers, allow_redirects=False, timeout=timeout,
                                         ssl=False if self.config.get("insecure") else True) as r:
                if r.status == 401:
                    raise ProxmoxError("auth")
                if r.status == 403:
                    raise ProxmoxError("rights")
                if r.status in (404, 501):
                    raise ProxmoxError("missing")
                if 300 <= r.status < 400:
                    raise ProxmoxError("redirect")
                if r.status >= 400:
                    raise ProxmoxError("server")
                try:
                    found = await r.json(content_type=None)
                except ValueError:
                    raise ProxmoxError("not_proxmox") from None
                if not isinstance(found, dict) or "data" not in found:
                    raise ProxmoxError("not_proxmox")
                return found["data"]
        except ProxmoxError:
            raise
        except aiohttp.ClientConnectorCertificateError:
            raise ProxmoxError("cert") from None
        except BAD:
            raise ProxmoxError("off") from None

    async def poll(self):
        try:
            found = await self._call("GET", "/cluster/resources?type=vm")
            if not isinstance(found, list):
                raise ProxmoxError("not_proxmox")
            guests = [g for n in found if (g := shape(n))]
            self.guests = sorted(guests, key=lambda g: (g["status"] != "running", int(g["id"])))
            self.problem = None
        except ProxmoxError as e:
            self.problem = "not_proxmox" if e.kind == "missing" else e.kind
            self.guests = []
        self._publish()

    def _publish(self):
        running = sum(g["status"] == "running" for g in self.guests)
        self.publish({"connected": self.problem is None, "problem": self.problem or "", "guests": self.guests, "total": len(self.guests),
                      "running": running, "stopped": len(self.guests) - running})

    def routes(self):
        return [("GET", "guests", self._guests_route)]

    async def _guests_route(self, _):
        return web.json_response([{"value": g["id"], "label": f"{g['id']} {g['name']}", "icon": "computer"} for g in self.guests])

    @action("power", "proxmox.start_or_stop", icon="power", fields=[
        GUEST,
        field("what", "proxmox.what_to_do", kind="select", default="start", choices=[
            ["start", "proxmox.start"], ["shutdown", "proxmox.shutdown"], ["reboot", "proxmox.reboot"], ["stop", "proxmox.stop"]]),
    ])
    async def power(self, guest="", what="start"):
        vmid = str(guest or "").strip()
        if not vmid.isdigit():
            raise RuntimeError(self.t("proxmox.pick_a_guest"))
        if what not in WHAT:
            raise RuntimeError(self.t("proxmox.server_error"))
        found = next((g for g in self.guests if g["id"] == vmid), None)
        if found is None:
            await self.poll()
            found = next((g for g in self.guests if g["id"] == vmid), None)
        if found is None:
            raise RuntimeError(self._message(self.problem or "missing"))
        try:
            await self._call("POST", f"/nodes/{quote(found['node'], safe='')}/{found['kind']}/{vmid}/status/{what}", timeout=POWER_TIMEOUT)
        except ProxmoxError as e:
            raise RuntimeError(self._message(e.kind)) from None
        self.refresh()

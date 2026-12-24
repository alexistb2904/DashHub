import asyncio
import errno
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from urllib.parse import quote

import aiohttp

from aiohttp import web

from dashhub.api import Plugin, field, preset

if sys.platform == "win32":
    LOCAL = r"\\.\pipe\ProtectedPrefix\Administrators\Tailscale\tailscaled"
    CLI = [os.path.join(os.environ.get(v) or "", "Tailscale", "tailscale.exe") for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA")]
elif sys.platform == "darwin":
    LOCAL = "/var/run/tailscaled.socket"
    CLI = ["/Applications/Tailscale.app/Contents/MacOS/Tailscale", "/usr/local/bin/tailscale", "/opt/homebrew/bin/tailscale"]
else:
    LOCAL = "/var/run/tailscale/tailscaled.sock"
    CLI = ["/usr/bin/tailscale", "/usr/local/bin/tailscale", "/usr/sbin/tailscale"]
CLI_TIMEOUT = 8
SEARCH_EVERY = 300
API = "https://api.tailscale.com/api/v2"
API_EVERY = 60
ONLINE_WITHIN = 300  # seconds since a device last reached Tailscale, when the API doesn't say whether it is connected
TIMEOUT = aiohttp.ClientTimeout(total=8)
TAILNET = re.compile(r"-|[A-Za-z0-9._@+-]{1,200}")
BAD = (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, TypeError, AttributeError, LookupError, NotImplementedError)


class TailscaleError(Exception):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


def stamp(text):
    try:
        at = datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError, OverflowError):
        return None
    return at if at > 0 else None


def short(name):
    return str(name or "").strip(".").split(".")[0][:60]


def first_ip(addresses):
    ips = [a for a in addresses or [] if isinstance(a, str)]
    return next((a for a in ips if "." in a), ips[0] if ips else "")[:45]


def cli_path():
    return shutil.which("tailscale") or next((p for p in CLI if os.path.isabs(p) and os.path.isfile(p)), None)


async def run_cli(exe):
    """The exit code and output of `tailscale status --json`, or None when it could not run in time."""
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    try:
        proc = await asyncio.create_subprocess_exec(exe, "status", "--json", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                                    stderr=subprocess.DEVNULL, creationflags=flags)
    except OSError:
        return None
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), CLI_TIMEOUT)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return None
    except asyncio.CancelledError:
        proc.kill()
        raise
    return proc.returncode, out


def from_local(status):
    if not isinstance(status, dict) or "BackendState" not in status:
        raise TailscaleError("not_tailscale")
    if status["BackendState"] in ("NeedsLogin", "NeedsMachineAuth"):
        raise TailscaleError("signed_out")
    if status["BackendState"] != "Running":
        raise TailscaleError("stopped")
    peers = [(True, status.get("Self"))] + [(False, p) for p in (status.get("Peer") or {}).values()]
    devices = []
    for me, p in peers:
        if not isinstance(p, dict):
            continue
        devices.append({"name": short(p.get("DNSName")) or str(p.get("HostName") or "?")[:60], "os": str(p.get("OS") or "")[:20],
                        "ip": first_ip(p.get("TailscaleIPs")), "online": me or p.get("Online") is True, "self": me,
                        "last_seen": None if me else stamp(p.get("LastSeen")), "exit_node": p.get("ExitNode") is True})
    tailnet = status.get("CurrentTailnet") if isinstance(status.get("CurrentTailnet"), dict) else {}
    return devices, str(tailnet.get("Name") or "")[:100]


def from_api(found, now):
    if not isinstance(found, dict) or not isinstance(found.get("devices"), list):
        raise TailscaleError("not_tailscale")
    devices = []
    for d in found["devices"]:
        if not isinstance(d, dict):
            continue
        seen = stamp(d.get("lastSeen"))
        online = d["connectedToControl"] if isinstance(d.get("connectedToControl"), bool) else seen is not None and now - seen < ONLINE_WITHIN
        devices.append({"name": short(d.get("name")) or str(d.get("hostname") or "?")[:60], "os": str(d.get("os") or "")[:20],
                        "ip": first_ip(d.get("addresses")), "online": online, "self": False, "last_seen": seen, "exit_node": False})
    return devices, ""


class Tailscale(Plugin):
    id = "tailscale"
    scope = "network"
    name = "tailscale.name"
    description = "tailscale.description"
    icon = "tailscale"
    opt_in = True
    on_demand = True
    interval = 15
    settings = [
        field("mode", "tailscale.source", kind="select", default="local", help="tailscale.source_help", choices=[
            ["local", "tailscale.this_machine"], ["api", "tailscale.tailscale_api"]]),
        field("detected", "tailscale.detected", kind="devices", url="/p/tailscale/detected"),
        field("key", "tailscale.api_key", kind="secret", when="mode=api", help="tailscale.api_key_help"),
        field("tailnet", "tailscale.tailnet", default="-", when="mode=api", advanced=True, help="tailscale.tailnet_help"),
        field("socket", "tailscale.socket", default="", when="mode=local", advanced=True, help="tailscale.socket_help"),
    ]
    widgets = [
        dict(type="tailscale.devices", may=[], label="tailscale.devices", icon="devices", w=4, h=4, fields=[
            field("only_online", "tailscale.only_online", kind="bool", default=False),
        ]),
    ]
    presets = [
        preset("tailscale.online_devices", "devices", "value", text="{tailscale.online}/{tailscale.total}", label="tailscale.online", icon="devices"),
    ]

    async def start(self):
        self.problem = None
        self.devices, self.tailnet, self.source = [], "", ""
        self.session = None
        self.scanning = False
        self.exe = None
        self.asked = self.search_at = 0.0
        self._publish()

    async def stop(self):
        await self._close()

    async def configure(self):
        await self._close()
        self.exe = None
        self.asked = self.search_at = 0.0

    async def _close(self):
        if self.session:
            await self.session.close()
            self.session = None

    def status(self):
        if self.problem is None:
            return None
        return self.t({"setup": "tailscale.enter_a_key", "auth": "tailscale.key_refused", "stopped": "tailscale.stopped",
                       "signed_out": "tailscale.signed_out", "missing": "tailscale.not_installed",
                       "denied": "tailscale.cant_open_the_socket", "not_tailscale": "tailscale.not_tailscale", "tailnet": "tailscale.check_the_tailnet",
                       "api_off": "tailscale.api_isnt_answering"}.get(self.problem, "tailscale.isnt_running"))

    def redact(self, key, value):
        if key == "tailscale" and isinstance(value, dict):
            return {**value, "devices": [{**d, "ip": ""} for d in value.get("devices", [])]}
        return value

    def routes(self):
        return [("GET", "detected", self.detected_route)]

    async def detected_route(self, req):
        if req.get("role") != "admin":  # tailnet addresses are for the owner's editor only
            raise web.HTTPForbidden()
        if req.query.get("refresh") == "1":
            self.asked = self.search_at = 0.0
            await self.poll()
        me = next((d for d in self.devices if d["self"]), None)
        return web.json_response({
            "devices": [{"id": d["ip"] or d["name"], "label": d["name"], "detail": d["os"], "icon": "devices", "address": d["ip"],
                         "via": "Tailscale", "online": d["online"]} for d in self.devices],
            "scanned": [{"name": self.source, "ip": me["ip"] if me else "", "kind": "tailscale"}] if self.source else [],
            "scanning": self.scanning})

    async def _cli(self, installed):
        gone = self.exe and not os.path.isfile(self.exe)
        if gone or not self.exe and (installed or time.monotonic() >= self.search_at or any(map(os.path.isfile, CLI))):
            self.search_at = time.monotonic() + SEARCH_EVERY
            self.exe = await asyncio.to_thread(cli_path)
        return self.exe

    async def _this_machine(self):
        try:
            found = await self._local()
            self.source = "tailscaled"
            return found
        except TailscaleError as e:
            if e.kind not in ("denied", "off") or str(self.config.get("socket") or "").strip():
                raise
            # tailscaled's Windows pipe answers 401 (cannot impersonate) to aiohttp, its own CLI gets through
            exe = await self._cli(e.kind == "denied")
            if exe is None:
                raise TailscaleError("missing" if e.kind == "off" else e.kind) from None
            ran = await run_cli(exe)
            try:
                status = json.loads(ran[1].decode(errors="replace")) if ran else None
            except ValueError:
                status = None
            if not isinstance(status, dict):
                raise TailscaleError("off") from None
            self.source = "tailscale status"
            return from_local(status)

    async def _local(self):
        path = str(self.config.get("socket") or "").strip() or LOCAL
        if self.session is None:
            pipe = sys.platform == "win32" and path.startswith("\\\\")
            connector = aiohttp.NamedPipeConnector(path=path) if pipe else aiohttp.UnixConnector(path=path)
            self.session = aiohttp.ClientSession(connector=connector, timeout=TIMEOUT)
        try:
            async with self.session.get("http://local-tailscaled.sock/localapi/v0/status", allow_redirects=False) as r:
                if r.status in (401, 403):
                    raise TailscaleError("denied")
                if r.status >= 400:
                    raise TailscaleError("not_tailscale")
                try:
                    return from_local(await r.json(content_type=None))
                except ValueError:
                    raise TailscaleError("not_tailscale") from None
        except TailscaleError:
            raise
        except aiohttp.ClientConnectorError as e:
            raise TailscaleError("denied" if getattr(e.os_error, "errno", None) == errno.EACCES else "off") from None
        except BAD:
            raise TailscaleError("off") from None

    async def _api(self):
        key = str(self.config.get("key") or "").strip()
        tailnet = str(self.config.get("tailnet") or "").strip() or "-"
        if not key:
            raise TailscaleError("setup")
        if not key.isascii() or any(c.isspace() for c in key):
            raise TailscaleError("auth")
        if not TAILNET.fullmatch(tailnet):
            raise TailscaleError("tailnet")
        try:
            async with self.http.get(f"{API}/tailnet/{quote(tailnet, safe='@')}/devices", headers={"Authorization": f"Bearer {key}"},
                                     allow_redirects=False) as r:
                if r.status in (401, 403):
                    raise TailscaleError("auth")
                if r.status == 404:
                    raise TailscaleError("tailnet")
                if r.status >= 300:
                    raise TailscaleError("api_off")
                try:
                    return from_api(await r.json(content_type=None), time.time())
                except ValueError:
                    raise TailscaleError("api_off") from None
        except TailscaleError:
            raise
        except BAD:
            raise TailscaleError("api_off") from None

    async def poll(self):
        api = self.config.get("mode") == "api"
        if api and self.asked and time.monotonic() - self.asked < API_EVERY:
            return
        self.asked = time.monotonic()
        self.scanning = True
        try:
            if api:
                self.source = "Tailscale API"
            devices, self.tailnet = await (self._api() if api else self._this_machine())
            self.devices = sorted(devices, key=lambda d: (not d["self"], not d["online"], d["name"].lower()))
            self.problem = None
        except TailscaleError as e:
            self.problem, self.devices, self.tailnet, self.source = e.kind, [], "", ""
        finally:
            self.scanning = False
        self._publish()

    def _publish(self):
        self.publish({"connected": self.problem is None, "problem": self.problem or "", "tailnet": self.tailnet, "devices": self.devices,
                      "total": len(self.devices), "online": sum(d["online"] for d in self.devices)})

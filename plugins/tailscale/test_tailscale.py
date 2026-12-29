import asyncio
import importlib.util
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import aiohttp
from aiohttp import web
from aiohttp.test_utils import make_mocked_request

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("tailscale_plugin", HERE / "plugin.py")
tailscale = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tailscale)

KEY = "tskey-api-abc123-XYZ"


def editor(url, role="admin"):
    req = make_mocked_request("GET", url)
    req["role"] = role
    return req


def iso(seconds_ago):
    return datetime.fromtimestamp(time.time() - seconds_ago, timezone.utc).isoformat().replace("+00:00", "Z")


class FakeTailscale:
    def __init__(self):
        self.backend, self.hosts, self.api_hits = "Running", [], 0
        self.cli_runs, self.cli_answer = [], None

    async def status(self, req):
        self.hosts.append(req.host)
        return web.json_response(self.body())

    def body(self):
        return ({
            "BackendState": self.backend, "CurrentTailnet": {"Name": "me@example.com"},
            "Self": {"HostName": "desk", "DNSName": "desk.tail1234.ts.net.", "OS": "linux", "TailscaleIPs": ["fd7a:115c::1", "100.64.0.1"], "Online": False},
            "Peer": {
                "nodekey:1": {"HostName": "Pixel", "DNSName": "phone.tail1234.ts.net.", "OS": "android", "TailscaleIPs": ["100.64.0.2"],
                              "Online": True, "LastSeen": "0001-01-01T00:00:00Z", "ExitNode": True},
                "nodekey:2": {"HostName": "nas", "DNSName": "", "OS": "linux", "TailscaleIPs": ["100.64.0.3"], "Online": False,
                              "LastSeen": iso(7200)},
                "nodekey:3": "junk",
            },
        })

    async def cli(self, exe):
        self.cli_runs.append(exe)
        return self.cli_answer if self.cli_answer is not None else (0, json.dumps(self.body()).encode())

    async def devices(self, req):
        self.api_hits += 1
        if req.headers.get("Authorization") != f"Bearer {KEY}":
            raise web.HTTPUnauthorized()
        if req.match_info["tailnet"] not in ("-", "example.com"):
            raise web.HTTPNotFound()
        return web.json_response({"devices": [
            {"name": "laptop.tail1234.ts.net", "hostname": "laptop", "os": "macOS", "addresses": ["100.64.0.4"], "lastSeen": iso(3600),
             "connectedToControl": True},
            {"name": "old.tail1234.ts.net", "os": "windows", "addresses": ["100.64.0.5"], "lastSeen": iso(86400 * 3), "connectedToControl": False},
            {"name": "", "hostname": "pi", "os": "linux", "addresses": [], "lastSeen": iso(30)},
            {"name": "gone.tail1234.ts.net", "os": "linux", "addresses": ["100.64.0.6"], "lastSeen": iso(3600)},
        ]})


class Host:
    def __init__(self):
        self.state, self.data, self.http = {}, Path(os.environ["DASHHUB_DATA"]), aiohttp.ClientSession()

    def set_state(self, key, value):
        self.state[key] = json.loads(json.dumps(value))


async def main():
    fake = FakeTailscale()
    app = web.Application()
    app.router.add_get("/localapi/v0/status", fake.status)
    app.router.add_get("/api/v2/tailnet/{tailnet}/devices", fake.devices)
    runner = web.AppRunner(app)
    await runner.setup()
    folder = tempfile.mkdtemp()
    sock = os.path.join(folder, "tailscaled.sock")
    unix = sys.platform != "win32"
    if unix:
        await web.UnixSite(runner, sock).start()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    tailscale.API = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}/api/v2"

    host = Host()
    plugin = tailscale.Tailscale(host, HERE)
    plugin.config = {"socket": os.path.join(folder, "missing.sock")}
    await plugin.start()
    if unix:
        await plugin.poll()
        assert "isn't running on this machine" in plugin.status() and host.state["tailscale"]["devices"] == []

        plugin.config = {"mode": "local", "socket": sock}
        await plugin.configure()
        await plugin.poll()
        s = host.state["tailscale"]
        assert plugin.status() is None and fake.hosts == ["local-tailscaled.sock"], fake.hosts
        assert s["tailnet"] == "me@example.com" and s["total"] == 3 and s["online"] == 2
        me, phone, nas = s["devices"]
        assert me == {"name": "desk", "os": "linux", "ip": "100.64.0.1", "online": True, "self": True, "last_seen": None, "exit_node": False}
        assert phone["name"] == "phone" and phone["online"] and phone["exit_node"] and phone["last_seen"] is None
        assert nas["name"] == "nas" and not nas["online"] and abs(time.time() - 7200 - nas["last_seen"]) < 5
        view = plugin.redact("tailscale", s)
        assert all(d["ip"] == "" for d in view["devices"]) and s["devices"][0]["ip"] == "100.64.0.1"

        fake.backend = "NeedsLogin"
        await plugin.poll()
        assert "signed out" in plugin.status() and host.state["tailscale"]["connected"] is False
        fake.backend = "Stopped"
        await plugin.poll()
        assert "turned off" in plugin.status()
        fake.backend = "Running"

    tailscale.LOCAL = r"\\.\pipe\dashhub-test-missing" if not unix else os.path.join(folder, "nothing.sock")
    tailscale.run_cli = fake.cli
    searches, exe = [], os.path.join(folder, "tailscale")
    tailscale.CLI = [exe]
    tailscale.cli_path = lambda: searches.append(1) or (exe if os.path.isfile(exe) else None)
    plugin.config = {"mode": "local"}
    await plugin.configure()
    await plugin.poll()
    await plugin.poll()
    assert "isn't installed" in plugin.status() and fake.cli_runs == [] and len(searches) == 1

    Path(exe).touch()
    await plugin.poll()
    s = host.state["tailscale"]
    assert plugin.status() is None and fake.cli_runs == [exe], plugin.status()
    await plugin.poll()
    assert fake.cli_runs == [exe, exe] and len(searches) == 2, "the command is searched once"
    assert s["tailnet"] == "me@example.com" and s["total"] == 3 and s["online"] == 2
    me, phone, nas = s["devices"]
    assert me == {"name": "desk", "os": "linux", "ip": "100.64.0.1", "online": True, "self": True, "last_seen": None, "exit_node": False}
    assert phone["exit_node"] and abs(time.time() - 7200 - nas["last_seen"]) < 5

    fake.backend = "NeedsLogin"
    reply = await plugin.detected_route(editor("/p/tailscale/detected?refresh=1"))
    found = json.loads(reply.body)
    assert "signed out" in plugin.status() and found == {"devices": [], "scanned": [], "scanning": False}, found
    fake.backend = "Running"
    found = json.loads((await plugin.detected_route(editor("/p/tailscale/detected?refresh=1"))).body)
    assert found["scanned"] == [{"name": "tailscale status", "ip": "100.64.0.1", "kind": "tailscale"}] and not found["scanning"]
    assert found["devices"][1] == {"id": "100.64.0.2", "label": "phone", "detail": "android", "icon": "devices", "address": "100.64.0.2",
                                   "via": "Tailscale", "online": True}, found["devices"]

    try:
        await plugin.detected_route(editor("/p/tailscale/detected", "view"))
        raise AssertionError("a view-only screen got the tailnet addresses")
    except web.HTTPForbidden:
        pass

    fake.cli_answer = (1, b"failed to connect to local tailscaled")
    await plugin.poll()
    assert "isn't running" in plugin.status()
    fake.cli_answer = None
    os.remove(exe)
    await plugin.poll()
    assert "isn't installed" in plugin.status()

    plugin.config = {"mode": "local", "socket": os.path.join(folder, "missing.sock")}
    await plugin.configure()
    runs = len(fake.cli_runs)
    await plugin.poll()
    assert "isn't running" in plugin.status() and len(fake.cli_runs) == runs, "a custom socket is never swapped for the CLI"

    plugin.config = {"mode": "api"}
    await plugin.configure()
    await plugin.poll()
    assert "Enter a Tailscale API key" in plugin.status() and fake.api_hits == 0

    plugin.config = {"mode": "api", "key": "wrong"}
    await plugin.configure()
    await plugin.poll()
    assert "refused the API key" in plugin.status()

    plugin.config = {"mode": "api", "key": KEY, "tailnet": "-"}
    await plugin.configure()
    hits = fake.api_hits
    await plugin.poll()
    s = host.state["tailscale"]
    assert plugin.status() is None, plugin.status()
    names = {d["name"]: d for d in s["devices"]}
    assert [d["name"] for d in s["devices"]] == ["laptop", "pi", "gone", "old"], s["devices"]
    assert names["laptop"]["online"] and not names["old"]["online"] and names["pi"]["online"] and not names["gone"]["online"]
    assert names["pi"]["ip"] == "" and names["laptop"]["ip"] == "100.64.0.4" and s["online"] == 2
    await plugin.poll()
    assert fake.api_hits == hits + 1, "the API is asked once a minute at most"

    plugin.config = {"mode": "api", "key": KEY, "tailnet": "other.org"}
    await plugin.configure()
    await plugin.poll()
    assert "no tailnet with that name" in plugin.status()
    plugin.config["tailnet"] = "../x"
    await plugin.configure()
    await plugin.poll()
    assert "no tailnet with that name" in plugin.status()

    await plugin.stop()
    await runner.cleanup()
    await host.http.close()


asyncio.run(main())
print("tailscale: ok")

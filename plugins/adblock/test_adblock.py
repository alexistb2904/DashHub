import asyncio
import base64
import importlib.util
import json
import os
import sys
import tempfile
import time
from pathlib import Path

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("adblock_plugin", HERE / "plugin.py")
adblock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adblock)


class FakePihole:
    def __init__(self):
        self.sids, self.logins, self.logouts, self.blocking, self.timer, self.posts = set(), 0, [], "enabled", None, []

    async def auth(self, req):
        if req.method == "DELETE":
            self.logouts.append(req.headers.get("X-FTL-SID"))
            self.sids.discard(req.headers.get("X-FTL-SID"))
            return web.Response(status=204)
        body = await req.json()
        if body.get("password") != "app-pw":
            return web.json_response({"session": {"valid": False, "sid": None}}, status=401)
        self.logins += 1
        sid = f"sid{self.logins}"
        self.sids.add(sid)
        return web.json_response({"session": {"valid": True, "sid": sid, "validity": 1800}})

    def check(self, req):
        if req.headers.get("X-FTL-SID") not in self.sids:
            raise web.HTTPUnauthorized()

    async def summary(self, req):
        self.check(req)
        return web.json_response({"queries": {"total": 2000, "blocked": 250, "percent_blocked": 12.5}})

    async def dns(self, req):
        self.check(req)
        if req.method == "POST":
            body = await req.json()
            self.posts.append(body)
            self.blocking, self.timer = ("enabled" if body["blocking"] else "disabled"), body["timer"]
        return web.json_response({"blocking": self.blocking, "timer": self.timer})


class FakeAdguard:
    def __init__(self):
        self.enabled, self.left, self.posts = True, 0, []

    def check(self, req):
        if req.headers.get("Authorization") != "Basic " + base64.b64encode(b"admin:secret").decode():
            raise web.HTTPUnauthorized()

    async def stats(self, req):
        self.check(req)
        return web.json_response({"num_dns_queries": 400, "num_blocked_filtering": 100, "avg_processing_time": 0.01})

    async def status(self, req):
        self.check(req)
        return web.json_response({"protection_enabled": self.enabled, "protection_disabled_duration": self.left, "version": "v0.107.55"})

    async def protection(self, req):
        self.check(req)
        body = await req.json()
        self.posts.append(body)
        self.enabled, self.left = body["enabled"], body.get("duration", 0)
        return web.Response(text="OK\n")


async def moved(req):
    raise web.HTTPFound("http://192.168.1.99/steal")


class Host:
    def __init__(self):
        self.state, self.data, self.http = {}, Path(os.environ["DASHHUB_DATA"]), aiohttp.ClientSession()

    def set_state(self, key, value):
        self.state[key] = json.loads(json.dumps(value))

    def kick(self, *_):
        pass


async def fails(call, words):
    try:
        await call
    except RuntimeError as e:
        assert words in str(e), str(e)
    else:
        raise AssertionError("no error")


def check_urls():
    assert adblock.server_url("http://192.168.1.2/admin/", "pihole") == "http://192.168.1.2"
    assert adblock.server_url("http://192.168.1.2/admin", "adguard") == "http://192.168.1.2/admin"
    assert adblock.server_url("http://pi.hole", "pihole") == "http://pi.hole"
    assert adblock.server_url("https://8.8.8.8", "pihole") == "https://8.8.8.8"
    for bad in ("http://8.8.8.8", "ftp://pi.hole", "http://u:p@pi.hole", "pi.hole"):
        assert adblock.server_url(bad, "pihole") == "", bad


async def main():
    check_urls()
    pihole, adguard = FakePihole(), FakeAdguard()
    app = web.Application()
    app.router.add_route("*", "/api/auth", pihole.auth)
    app.router.add_get("/api/stats/summary", pihole.summary)
    app.router.add_route("*", "/api/dns/blocking", pihole.dns)
    app.router.add_get("/control/stats", adguard.stats)
    app.router.add_get("/control/status", adguard.status)
    app.router.add_post("/control/protection", adguard.protection)
    app.router.add_post("/moved/api/auth", moved)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    base = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"

    host = Host()
    plugin = adblock.Adblock(host, HERE)
    await plugin.start()
    await plugin.poll()
    assert "Enter the address" in plugin.status() and host.state["adblock"]["connected"] is False

    plugin.config = {"kind": "pihole", "url": base + "/admin/", "password": "wrong"}
    await plugin.configure()
    await plugin.poll()
    assert "password was refused" in plugin.status()

    plugin.config["password"] = "app-pw"
    await plugin.configure()
    await plugin.poll()
    s = host.state["adblock"]
    assert plugin.status() is None, plugin.status()
    assert s["total"] == 2000 and s["blocked"] == 250 and s["percent"] == 12.5 and s["paused"] is False and s["until"] is None
    assert pihole.logins == 1
    await plugin.poll()
    assert pihole.logins == 1, "the session is kept between reads"

    pihole.sids.clear()
    await plugin.pause(5)
    assert pihole.logins == 2, "an expired session signs in again once"
    assert pihole.posts[-1] == {"blocking": False, "timer": 300}
    assert host.state["adblock"]["paused"] and abs(host.state["adblock"]["until"] - (time.time() + 300)) < 5
    await plugin.poll()
    assert host.state["adblock"]["paused"] and host.state["adblock"]["until"] > time.time()
    await plugin.pause(5)
    assert pihole.posts[-1] == {"blocking": True, "timer": None} and host.state["adblock"]["paused"] is False

    await plugin.configure()
    assert pihole.logouts == ["sid2"], "the session is closed when the settings change"

    plugin.config = {"kind": "adguard", "url": base, "user": "admin", "password": "nope"}
    await plugin.configure()
    await plugin.poll()
    assert "password was refused" in plugin.status()
    plugin.config["password"] = "secret"
    await plugin.poll()
    s = host.state["adblock"]
    assert plugin.status() is None and s["kind"] == "adguard" and s["percent"] == 25.0 and s["paused"] is False
    await plugin.pause("2")
    assert adguard.posts[-1] == {"enabled": False, "duration": 120_000} and host.state["adblock"]["paused"]
    await plugin.poll()
    assert abs(host.state["adblock"]["until"] - (time.time() + 120)) < 5
    await plugin.pause(99999)
    assert adguard.posts[-1] == {"enabled": True}
    await plugin.poll()
    await plugin.pause("x")
    assert adguard.posts[-1] == {"enabled": False, "duration": 300_000}

    plugin.config = {"kind": "pihole", "url": base, "password": "app-pw"}
    await plugin.configure()
    await plugin.poll()
    assert plugin.status() is None
    plugin.config = {"kind": "adguard", "url": base + "/moved", "password": "x"}
    await plugin.configure()
    await plugin.poll()
    assert "doesn't answer like" in plugin.status()

    plugin.config = {"kind": "pihole", "url": base + "/moved", "password": "app-pw"}
    await plugin.configure()
    await plugin.poll()
    assert "redirects elsewhere" in plugin.status()

    plugin.config = {"kind": "pihole", "url": "http://8.8.8.8", "password": "app-pw"}
    await plugin.configure()
    await plugin.poll()
    assert "Use https://" in plugin.status()
    await fails(plugin.pause(), "Use https://")

    plugin.config = {"kind": "pihole", "url": "http://127.0.0.1:9", "password": "app-pw"}
    await plugin.configure()
    await plugin.poll()
    assert "isn't answering" in plugin.status()
    await fails(plugin.pause(), "isn't answering")

    plugin.host.state = {"adblock": {"connected": True, "paused": False, "percent": 23.4, "blocked": 1200, "total": 5000, "until": None}}
    ring = plugin.stream_deck({"minutes": 10}, 1, 1)["faces"][0]
    assert ring["ratio"] == 0.234 and ring["text"] == "23 %" and ring["do"] == [{"do": "adblock.pause", "minutes": 10}]
    plugin.host.state["adblock"].update(paused=True)
    assert plugin.stream_deck({}, 1, 1)["faces"][0]["icon"] == "play"

    await plugin.stop()
    await runner.cleanup()
    await host.http.close()


asyncio.run(main())
print("adblock: ok")

import asyncio
import importlib.util
import json
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
from pathlib import Path

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("proxmox_plugin", HERE / "plugin.py")
proxmox = importlib.util.module_from_spec(spec)
spec.loader.exec_module(proxmox)

TOKEN_ID = "root@pam!dashhub"
SECRET = "0b5e0f1a-1c2d-4e5f-8a9b-0c1d2e3f4a5b"


class FakePve:
    def __init__(self):
        self.posts, self.deny = [], False

    def check(self, req):
        if req.headers.get("Authorization") != f"PVEAPIToken={TOKEN_ID}={SECRET}":
            raise web.HTTPUnauthorized()

    async def resources(self, req):
        self.check(req)
        assert req.query.get("type") == "vm"
        return web.json_response({"data": [
            {"vmid": 101, "name": "nas", "node": "pve1", "type": "qemu", "status": "stopped", "maxcpu": 2, "maxmem": 4 * 2 ** 30},
            {"vmid": 100, "name": "web", "node": "pve1", "type": "lxc", "status": "running", "cpu": 0.0425, "maxcpu": 4,
             "mem": 512 * 2 ** 20, "maxmem": 2 ** 30, "uptime": 3600},
            {"vmid": 9000, "name": "tpl", "node": "pve2", "type": "qemu", "status": "stopped", "template": 1},
            {"id": "storage/pve1/local", "type": "storage"},
            {"vmid": 102, "name": "ha", "node": "pve2", "type": "qemu", "status": "running", "cpu": True},
        ]})

    async def power(self, req):
        self.check(req)
        if self.deny:
            raise web.HTTPForbidden()
        self.posts.append(req.path)
        return web.json_response({"data": "UPID:pve1:0001:task"})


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


def tls():
    if not shutil.which("openssl"):
        return None
    folder = Path(tempfile.mkdtemp())
    cert, key = folder / "cert.pem", folder / "key.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=pve.lan",
                    "-keyout", str(key), "-out", str(cert)], check=True, capture_output=True)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, key)
    return ctx


async def main():
    fake = FakePve()
    app = web.Application()
    app.router.add_get("/api2/json/cluster/resources", fake.resources)
    app.router.add_post("/api2/json/nodes/{node}/{kind}/{vmid}/status/{what}", fake.power)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    base = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"

    host = Host()
    plugin = proxmox.Proxmox(host, HERE)
    await plugin.start()
    await plugin.poll()
    assert "Enter the server address" in plugin.status()

    plugin.config = {"url": base, "token_id": TOKEN_ID, "token": "wrong-secret-0000"}
    await plugin.poll()
    assert "refused the token" in plugin.status()
    plugin.config["token_id"] = "root@pam"
    await plugin.poll()
    assert "refused the token" in plugin.status()

    plugin.config = {"url": base + "/", "token_id": TOKEN_ID, "token": SECRET}
    await plugin.poll()
    s = host.state["proxmox"]
    assert plugin.status() is None, plugin.status()
    assert [g["id"] for g in s["guests"]] == ["100", "102", "101"], s["guests"]
    web_, ha, nas = s["guests"]
    assert web_["kind"] == "lxc" and web_["cpu"] == 4.2 and web_["mem"] == 512 * 2 ** 20 and web_["node"] == "pve1"
    assert ha["cpu"] is None and nas["status"] == "stopped" and nas["kind"] == "qemu"
    assert s["running"] == 2 and s["total"] == 3 and s["stopped"] == 1
    route = json.loads((await plugin._guests_route(None)).text)
    assert route[0] == {"value": "100", "label": "100 web", "icon": "computer"}

    await plugin.power("101", "start")
    await plugin.power(100, "shutdown")
    assert fake.posts == ["/api2/json/nodes/pve1/qemu/101/status/start", "/api2/json/nodes/pve1/lxc/100/status/shutdown"], fake.posts
    await fails(plugin.power("555", "start"), "no guest")
    await fails(plugin.power("abc", "start"), "Pick a virtual machine")
    await fails(plugin.power("100", "destroy"), "had an error")
    fake.deny = True
    await fails(plugin.power("100", "reboot"), "isn't allowed")
    assert len(fake.posts) == 2

    plugin.config["url"] = "http://8.8.8.8:8006"
    await plugin.poll()
    assert "Use https://" in plugin.status() and host.state["proxmox"]["guests"] == []

    ctx = tls()
    if ctx:
        secure = web.TCPSite(runner, "127.0.0.1", 0, ssl_context=ctx)
        await secure.start()
        plugin.config = {"url": f"https://127.0.0.1:{secure._server.sockets[0].getsockname()[1]}", "token_id": TOKEN_ID, "token": SECRET}
        await plugin.poll()
        assert "isn't trusted" in plugin.status(), plugin.status()
        plugin.config["insecure"] = True
        await plugin.poll()
        assert plugin.status() is None and host.state["proxmox"]["total"] == 3
    else:
        print("proxmox: openssl missing, certificate check skipped")

    plugin.host.state = {"proxmox": {"running": 1, "total": 2, "guests": [{"id": "100", "name": "web", "status": "running", "cpu": 12.4},
                                                                      {"id": "101", "name": "db", "status": "stopped", "cpu": None}]}}
    on, off = plugin.stream_deck({}, 2, 1)["faces"]
    assert on["text"] == "12 %" and on["confirm"] == "power" and on["do"] == [{"do": "proxmox.power", "guest": "100", "what": "shutdown"}]
    assert off["do"] == [{"do": "proxmox.power", "guest": "101", "what": "start"}] and "confirm" not in off
    assert plugin.stream_deck({}, 1, 1)["faces"][0]["text"] == "1/2" and "do" not in plugin.stream_deck({}, 1, 1)["faces"][0]

    await runner.cleanup()
    await host.http.close()


asyncio.run(main())
print("proxmox: ok")

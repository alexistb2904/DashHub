import asyncio
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("docker_plugin", HERE / "plugin.py")
docker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(docker)

WEB = "a" * 64
DB = "b" * 64
OLD = "c" * 64


class FakeDocker:
    def __init__(self):
        self.posts, self.cpu = [], 1_000_000

    async def containers(self, req):
        assert req.query.get("all") == "1"
        return web.json_response([
            {"Id": DB, "Names": ["/db"], "Image": "postgres:16", "State": "running", "Status": "Up 2 hours (unhealthy)"},
            {"Id": WEB, "Names": ["/web"], "Image": "nginx", "State": "running", "Status": "Up 3 hours"},
            {"Id": OLD, "Names": ["/old"], "Image": "busybox", "State": "exited", "Status": "Exited (0) 2 days ago"},
            "junk",
        ])

    async def stats(self, req):
        assert req.query.get("stream") == "false"
        cid = req.match_info["id"]
        if cid == DB[:12]:
            raise web.HTTPInternalServerError()
        self.cpu += 500_000
        return web.json_response({
            "cpu_stats": {"cpu_usage": {"total_usage": self.cpu}, "system_cpu_usage": self.cpu * 10, "online_cpus": 4},
            "precpu_stats": {"cpu_usage": {"total_usage": 0}},
            "memory_stats": {"usage": 300 * 2 ** 20, "limit": 2 ** 30, "stats": {"inactive_file": 100 * 2 ** 20}},
        })

    async def power(self, req):
        self.posts.append((req.match_info["name"], req.match_info["what"]))
        if req.match_info["name"] == "ghost":
            raise web.HTTPNotFound()
        if req.match_info["name"] == "locked":
            raise web.HTTPForbidden()
        return web.Response(status=204)

    def app(self):
        app = web.Application()
        app.router.add_get("/containers/json", self.containers)
        app.router.add_get("/containers/{id}/stats", self.stats)
        app.router.add_post("/containers/{name}/{what}", self.power)
        return app


class Host:
    def __init__(self):
        self.state, self.data = {}, Path(os.environ["DASHHUB_DATA"])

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


def check_endpoint():
    assert docker.endpoint("tcp://192.168.1.10:2375")[1] == "http://192.168.1.10:2375"
    assert docker.endpoint("https://docker.lan:2376")[1] == "https://docker.lan:2376"
    assert docker.endpoint("unix:///run/docker.sock")[1] == "http://docker"
    for bad in ("ftp://x", "http://user:pw@host:2375", "http://host/path", "unix://relative", "nonsense"):
        assert docker.endpoint(bad) is None, bad
    if sys.platform != "win32":
        assert docker.endpoint("npipe:////./pipe/docker_engine") is None
        assert docker.endpoint("")[1] == "http://docker"


async def main():
    check_endpoint()
    fake = FakeDocker()
    runner = web.AppRunner(fake.app())
    await runner.setup()
    folder = tempfile.mkdtemp()
    sock = os.path.join(folder, "docker.sock")
    unix = sys.platform != "win32"
    if unix:
        await web.UnixSite(runner, sock).start()
    tcp = web.TCPSite(runner, "127.0.0.1", 0)
    await tcp.start()
    port = tcp._server.sockets[0].getsockname()[1]

    host = Host()
    plugin = docker.Docker(host, HERE)
    plugin.config = {"host": f"unix://{os.path.join(folder, 'missing.sock')}" if unix else "tcp://127.0.0.1:1"}
    await plugin.start()
    await plugin.poll()
    assert host.state["docker"]["connected"] is False and "isn't answering" in plugin.status()

    plugin.config = {"host": f"unix://{sock}" if unix else f"tcp://127.0.0.1:{port}"}
    await plugin.configure()
    await plugin.poll()
    s = host.state["docker"]
    assert s["connected"] and plugin.status() is None, plugin.status()
    assert [c["name"] for c in s["containers"]] == ["db", "web", "old"], s["containers"]
    assert s["total"] == 3 and s["running"] == 2 and s["stopped"] == 1 and s["unhealthy"] == 1
    db, web_, old = s["containers"]
    assert db["health"] == "unhealthy" and db["cpu"] is None and db["mem"] is None
    assert web_["cpu"] is None, "one sample gives no CPU yet"
    assert web_["mem"] == 200 * 2 ** 20 and web_["mem_limit"] == 2 ** 30 and old["state"] == "exited"

    await plugin.poll()
    assert host.state["docker"]["containers"][1]["cpu"] == 40.0, host.state["docker"]["containers"][1]

    host.usage, asked = SimpleNamespace(used={"docker"}, whole=lambda pid: False, reads=lambda _, *keys: False), fake.cpu
    await plugin.poll()
    s = host.state["docker"]
    assert fake.cpu == asked and s["running"] == 2 and s["unhealthy"] == 1 and s["containers"][1]["mem"] is None, "a deck that only counts the containers asks for no statistics"
    host.usage.reads = lambda _, *keys: keys == ("containers",)
    await plugin.poll()
    assert fake.cpu > asked and host.state["docker"]["containers"][1]["mem"] == 200 * 2 ** 20
    del host.usage

    await plugin.power("web", "restart")
    await plugin.power("old", "start")
    assert fake.posts == [("web", "restart"), ("old", "start")], fake.posts
    await fails(plugin.power("ghost", "stop"), "no container")
    await fails(plugin.power("locked", "stop"), "refused")
    await fails(plugin.power("../etc", "stop"), "Pick a container")
    await fails(plugin.power("web", "kill"), "refused")
    assert len(fake.posts) == 4

    plugin.config = {"host": f"tcp://127.0.0.1:{port}"}
    await plugin.configure()
    await plugin.poll()
    assert host.state["docker"]["total"] == 3
    route = json.loads((await plugin._containers_route(None)).text)
    assert [r["value"] for r in route] == ["db", "web", "old"]

    plugin.config = {"host": "ftp://nope"}
    await plugin.configure()
    await plugin.poll()
    assert "Check the Docker host" in plugin.status() and host.state["docker"]["containers"] == []

    await plugin.stop()
    await runner.cleanup()


asyncio.run(main())
print("docker: ok")

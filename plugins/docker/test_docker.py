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
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("docker_plugin", HERE / "plugin.py")
docker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(docker)

WEB = "a" * 64
DB = "b" * 64
OLD = "c" * 64


def frame(stream, text):
    raw = text.encode()
    return bytes([stream, 0, 0, 0]) + len(raw).to_bytes(4, "big") + raw


class FakeDocker:
    def __init__(self):
        self.posts, self.cpu = [], 1_000_000
        self.asked, self.latest = [], {"nginx": "sha256:new", "postgres:16": "sha256:same", "ghcr.io/me/old:1": "sha256:moved"}

    async def containers(self, req):
        assert req.query.get("all") == "1"
        return web.json_response([
            {"Id": DB, "Names": ["/db"], "Image": "postgres:16", "ImageID": "sha256:db", "State": "running", "Status": "Up 2 hours (unhealthy)"},
            {"Id": WEB, "Names": ["/web"], "Image": "nginx", "ImageID": "sha256:web", "State": "running", "Status": "Up 3 hours"},
            {"Id": OLD, "Names": ["/old"], "Image": "sha256:old", "ImageID": "sha256:old", "State": "exited", "Status": "Exited (0) 2 days ago"},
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

    async def inspect(self, req):
        assert req.match_info["id"] == OLD[:12], "only a container whose tag moved needs a look inside"
        return web.json_response({"Config": {"Image": "ghcr.io/me/old:1"}})

    async def image(self, req):
        digest = {"sha256:db": "sha256:same", "sha256:web": "sha256:was", "sha256:old": "sha256:was"}[req.match_info["id"]]
        return web.json_response({"RepoDigests": [f"some/name@{digest}"]})

    async def registry(self, req):
        name = req.match_info["name"]
        self.asked.append(name)
        if name not in self.latest:
            raise web.HTTPForbidden()
        return web.json_response({"Descriptor": {"digest": self.latest[name]}})

    async def logs(self, req):
        assert dict(req.query) == {"stdout": "1", "stderr": "1", "timestamps": "1", "tail": "200"}
        if req.match_info["id"] == "mute":
            raise web.HTTPNotImplemented()
        if req.match_info["id"] == "ghost":
            raise web.HTTPNotFound()
        return web.Response(body=frame(1, "2026-12-28T10:00:00.123456789Z \x1b[32mready\x1b[0m\n") + frame(2, "2026-12-28T10:00:01.5Z 10%\r100% é\n"))

    def app(self):
        app = web.Application()
        app.router.add_get("/containers/{id}/json", self.inspect)
        app.router.add_get("/containers/{id}/logs", self.logs)
        app.router.add_get("/images/{id}/json", self.image)
        app.router.add_get("/distribution/{name:.+}/json", self.registry)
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


class Request(dict):
    def __init__(self, name, role):
        super().__init__(role=role)
        self.query = {"container": name}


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


def check_logs():
    assert docker.log_lines(b"") == []
    tty = docker.log_lines(b"2026-12-28T10:00:00Z one\r\n2026-12-28T10:00:01Z two\r\nno stamp here\n")
    assert [x["text"] for x in tty] == ["one", "two", "no stamp here"] and tty[2]["at"] is None, tty
    assert tty[1]["at"] - tty[0]["at"] == 1 and tty[0]["at"] == 1798452000, tty
    many = docker.log_lines(b"".join(frame(1, f"2026-12-28T10:00:00Z {i} {'x' * 2000}\n") for i in range(250)))
    assert len(many) == 200 and many[-1]["text"].startswith("249 ") and len(many[-1]["text"]) == 1000
    assert docker.log_lines(frame(1, "2026-12-28T10:00:00Z whole\n") + frame(1, "2026-12-28T10:00:00Z cut")[:-3])[0]["text"] == "whole"


async def checked(plugin):
    for _ in range(500):
        if not plugin._busy():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("the check never ended")


async def main():
    check_endpoint()
    check_logs()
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

    plugin.config = {"host": f"tcp://127.0.0.1:{port}"}
    await plugin.configure()
    plugin.updates, fake.asked = {}, []
    await plugin.poll()
    assert host.state["docker"]["checking"] is True, "the list doesn't wait for the registries"
    await checked(plugin)
    s = host.state["docker"]
    assert {c["name"]: c["update"] for c in s["containers"]} == {"db": False, "web": True, "old": True}, s["containers"]
    assert s["updates"] == 2 and s["unchecked"] == 0 and s["checking"] is False
    assert sorted(fake.asked) == ["ghcr.io/me/old:1", "nginx", "postgres:16"], fake.asked

    await plugin.poll()
    assert not plugin._busy() and len(fake.asked) == 3, "a registry is asked twice a day at most"
    again = docker.Docker(host, HERE)
    again.config = plugin.config
    await again.start()
    await again.poll()
    assert not again._busy() and host.state["docker"]["updates"] == 2, "a restart keeps what was found"
    await again.stop()

    del fake.latest["nginx"]
    await plugin.check_updates()
    await plugin.poll()
    await checked(plugin)
    s = host.state["docker"]
    assert len(fake.asked) == 6 and s["unchecked"] == 1 and s["updates"] == 2, "a registry that fails doesn't hide a known update"

    plugin.config = {**plugin.config, "updates": False}
    await plugin.configure()
    await plugin.poll()
    s = host.state["docker"]
    assert s["looking"] is False and s["updates"] == 0 and len(fake.asked) == 6
    await fails(plugin.check_updates(), "Look for image updates")

    def ask(name, role="control"):
        return plugin._logs_route(Request(name, role))
    got = json.loads((await ask("web")).text)
    assert [x["text"] for x in got["lines"]] == ["ready", "100% é"] and "error" not in got, got
    assert "no container" in json.loads((await ask("ghost")).text)["error"]
    assert "logging driver" in json.loads((await ask("mute")).text)["error"]
    for name, role, error in (("web", "view", web.HTTPForbidden), ("../etc", "control", web.HTTPBadRequest)):
        try:
            await ask(name, role)
        except error:
            continue
        raise AssertionError(f"{role} read {name}")

    await plugin.stop()
    await runner.cleanup()


asyncio.run(main())
print("docker: ok")

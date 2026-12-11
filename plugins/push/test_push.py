import asyncio
import importlib.util
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()

from aiohttp import web  # noqa: E402
from aiohttp.test_utils import TestClient, TestServer, make_mocked_request  # noqa: E402

spec = importlib.util.spec_from_file_location("push_plugin", HERE / "plugin.py")
push = importlib.util.module_from_spec(spec)
spec.loader.exec_module(push)

from dashhub.routes import base, push as push_routes  # noqa: E402

n = push.normalize
assert n("21.5") == {"value": 21.5}
assert n("42") == {"value": 42}
assert n(" open ") == {"value": "open"}
assert n("passed") == {"value": "passed", "level": "ok"}
assert n({"value": "failed", "sub": "main"}) == {"value": "failed", "sub": "main", "level": "error"}
assert n({"value": 3, "level": "bogus"}) == {"value": 3}
assert n({"progress": 45})["progress"] == 0.45 and n({"progress": 0.3})["progress"] == 0.3
assert n({"items": ["a", {"label": "b", "value": 2, "level": "warn"}, {"label": "c", "level": "nope"}]})["items"] == [
    {"label": "a"}, {"label": "b", "value": 2, "level": "warn"}, {"label": "c"}]
assert len(n({"value": "x" * 5000})["value"]) == push.MAX_TEXT
assert n(True) == {"value": True}


class FakeHost:
    def __init__(self):
        self.state, self.notes, self.published = {}, [], []
        self.plugins, self.ran = {}, []
        self.deck = {"pages": [{"id": "home"}, {"id": "music"}],
                     "sequences": [{"id": "s1", "name": "Lights off"}, {"id": "s2", "name": "Shutdown"}]}
        self.data = Path(os.environ["DASHHUB_DATA"])

    def set_state(self, key, value):
        self.state[key] = value

    def notify(self, app, title, body="", sticky=False, **kw):
        self.notes.append((title, body, kw.get("page"), kw.get("kind")))

    def enabled(self, plugin):
        return True

    async def run(self, actions):
        self.ran.append(actions)
        return {"client": [], "errors": []}

    def publish(self, event, data, ips=None):
        self.published.append((event, data))


class Store:
    def __init__(self):
        self.d = {}

    async def get(self, key, default=None):
        return self.d.get(key, default)

    async def set(self, key, value):
        self.d[key] = value

    async def delete(self, key):
        self.d.pop(key, None)


def make_plugin(host):
    plugin = push.Push(host, HERE)
    plugin.config = {"lan": False, "key": "", "read_key": "", "sequences": [], "notify_sound": True}
    plugin._storage = Store()
    type(plugin).storage = property(lambda self: self._storage)
    plugin.publish = lambda state, part=None: host.set_state("push", state)
    host.plugins["push"] = plugin
    return plugin


async def plugin_flow():
    host = FakeHost()
    plugin = make_plugin(host)
    await plugin.start()
    assert len(plugin.webhook_key()) >= 16, "a key is made at start"
    assert not plugin.accepts_lan()
    await plugin.put("temp", "21.5")
    assert host.state["push"]["temp"]["value"] == 21.5 and "at" in host.state["push"]["temp"]
    await plugin.put("door", "open", ttl="1")
    assert "expires" not in host.state["push"]["door"], "the expiry stays on the PC"
    plugin.values["door"]["expires"] = time.time() - 1
    out = await plugin.poll()
    assert out is not None and "door" not in out and "door" not in plugin.values
    for bad in ("", "a.b", "x" * 65, "../x"):
        try:
            await plugin.put(bad, "1")
            raise AssertionError(f"accepted key {bad!r}")
        except ValueError:
            pass
    assert await plugin.remove("temp") and not await plugin.remove("temp")
    plugin.notify_from({"title": "Deploy", "text": "Live", "level": "error", "page": "music"})
    assert host.notes[-1] == ("Deploy", "Live", "music", "error")
    plugin.notify_from({"title": "Quiet", "sound": False})
    assert host.notes[-1][3] is None
    # Values survive a restart.
    await plugin.put("kept", "1")
    again = make_plugin(host)
    again._storage = plugin._storage
    await again.start()
    assert "kept" in host.state["push"]
    # Two different keys, both long enough.
    assert len(again.read_key()) >= 16 and again.read_key() != again.webhook_key()
    # Counters and series.
    await again.put("visits", {"add": 1})
    await again.put("visits", {"add": 2.5})
    assert host.state["push"]["visits"]["value"] == 3.5 and host.state["push"]["visits"]["series"] == [1, 3.5]
    for bad in ({"add": "x"}, {"add": "nan"}, {"add": [1]}):
        try:
            await again.put("visits", bad)
            raise AssertionError("accepted a bad add")
        except ValueError:
            pass
    await again.put("visits", {"value": 9, "history": False})
    assert "series" not in host.state["push"]["visits"]
    for i in range(push.SERIES + 5):
        await again.put("cpu", str(i))
    assert host.state["push"]["cpu"]["series"] == list(range(5, push.SERIES + 5))
    await again.put("cpu", "idle")
    assert "series" not in host.state["push"]["cpu"], "text ends the series"
    # Batch: all or nothing.
    out = await again.put_many({"a": 1, "b": {"value": "failed"}})
    assert out["b"]["level"] == "error" and host.state["push"]["a"]["value"] == 1
    for bad in ({}, [], {"ok": 1, "bad.key": 2}, {f"k{i}": i for i in range(push.MAX_BATCH + 1)}):
        try:
            await again.put_many(bad)
            raise AssertionError(f"accepted batch {bad!r}"[:80])
        except ValueError:
            pass
    assert "ok" not in host.state["push"], "a refused batch keeps nothing"
    again.values = {f"k{i}": {"value": i, "at": 0} for i in range(push.MAX_KEYS - 1)}
    try:
        await again.put_many({"new1": 1, "new2": 2})
        raise AssertionError("went over MAX_KEYS")
    except ValueError:
        pass
    await again.put_many({"new1": 1, "k0": 5})
    # Sequences: only the listed ones, by id or name.
    assert again.runnable("s1") is None
    again.config["sequences"] = ["s1"]
    assert again.runnable("s1") == "s1" and again.runnable("Lights off") == "s1" and again.runnable("Shutdown") is None


asyncio.run(plugin_flow())


async def middleware_flow():
    host = FakeHost()
    plugin = make_plugin(host)
    await plugin.start()
    settings = {"port": 4000, "pc_ip": "192.168.1.10", "others": "none", "casts": [], "clients": [{"ip": "192.168.1.31", "can": "control"}]}
    middleware = base.guard(settings)
    app = web.Application()
    app["refused"] = {}
    app["host"] = host

    async def ok(req):
        return web.Response(text=req["role"])

    async def status(method, ip, path, headers=None, host_header="192.168.1.10:4000"):
        transport = mock.Mock()
        transport.get_extra_info.side_effect = lambda key, default=None: (ip, 5000) if key == "peername" else default
        req = make_mocked_request(method, path, headers={"Host": host_header, **(headers or {})}, transport=transport, app=app)
        try:
            return (await middleware(req, ok)).text
        except web.HTTPForbidden:
            return 403

    key = plugin.webhook_key()
    bearer = {"Authorization": f"Bearer {key}"}
    assert await status("POST", "192.168.1.50", "/api/push/x", bearer) == 403, "off until the owner allows other machines"
    plugin.config["lan"] = True
    assert await status("POST", "192.168.1.50", "/api/push/x", bearer) == "webhook"
    assert await status("POST", "192.168.1.50", f"/api/push/x?token={key}") == "webhook"
    assert await status("POST", "100.101.1.2", "/api/notify", bearer, host_header="mypc.tail1234.ts.net:4000") == "webhook", "Tailscale"
    assert await status("POST", "192.168.1.50", "/api/push/x", {"Authorization": "Bearer wrong"}) == 403
    assert await status("POST", "192.168.1.50", "/api/push/x") == 403
    assert await status("POST", "192.168.1.50", "/api/press/x", bearer) == 403, "the key opens the webhook endpoints only"
    assert await status("GET", "192.168.1.50", "/api/admin/deck", bearer) == 403
    assert await status("POST", "8.8.8.8", "/api/push/x", bearer) == 403, "never from the internet"
    assert await status("POST", "127.0.0.1", "/api/push/x", host_header="127.0.0.1:4000") == "admin", "the PC needs no key"
    assert await status("POST", "192.168.1.31", "/api/goto/music") == "control", "a screen with control may push too"
    # The read key reads and nothing more.
    reader = {"Authorization": f"Bearer {plugin.read_key()}"}
    assert await status("GET", "192.168.1.50", "/api/push", reader) == "webhook"
    assert await status("GET", "192.168.1.50", "/api/push/temp", reader) == "webhook"
    for method, path in (("POST", "/api/push/x"), ("POST", "/api/push"), ("DELETE", "/api/push/x"), ("POST", "/api/notify"),
                         ("POST", "/api/goto/1"), ("POST", "/api/run/s1"), ("GET", "/api/admin/deck")):
        assert await status(method, "192.168.1.51", path, reader) == 403, (method, path)
    assert await status("POST", "192.168.1.50", "/api/run/s1", bearer) == "webhook"
    # Wrong keys lock the address out, even with the right key afterwards; other addresses are not affected.
    base.LIMITS.__init__()
    for _ in range(base.WebhookLimits.FAILS):
        assert await status("POST", "192.168.1.60", "/api/push/x", {"Authorization": "Bearer guess"}) == 403
    try:
        await status("POST", "192.168.1.60", "/api/push/x", bearer)
        raise AssertionError("not locked out")
    except web.HTTPTooManyRequests:
        pass
    assert await status("POST", "192.168.1.61", "/api/push/x", bearer) == "webhook"
    # A sender with a key gets a burst budget.
    base.LIMITS.__init__()
    for _ in range(base.WebhookLimits.BURST):
        assert await status("POST", "192.168.1.62", "/api/push/x", bearer) == "webhook"
    try:
        await status("POST", "192.168.1.62", "/api/push/x", bearer)
        raise AssertionError("no burst limit")
    except web.HTTPTooManyRequests:
        pass
    limits = base.WebhookLimits()
    for i in range(limits.FAILS):
        limits.failed("ip", now=100.0 + i)
    assert limits.blocked("ip", now=150.0) and not limits.blocked("ip", now=100.0 + limits.LOCKOUT + 10)
    base.LIMITS.__init__()


asyncio.run(middleware_flow())


async def routes_flow():
    host = FakeHost()
    plugin = make_plugin(host)
    await plugin.start()
    app = web.Application()
    app["host"] = host
    app.add_routes(push_routes.routes)
    async with TestClient(TestServer(app)) as client:
        r = await client.post("/api/push/temperature", data="21.5")
        assert r.status == 200 and (await r.json())["value"] == 21.5
        r = await client.post("/api/push/build?ttl=60", json={"value": "passed", "sub": "main · 3m"})
        assert (await r.json())["level"] == "ok"
        r = await client.get("/api/push")
        assert set(await r.json()) == {"temperature", "build"}
        assert (await client.get("/api/push/build")).status == 200
        assert (await client.delete("/api/push/build")).status == 200
        assert (await client.get("/api/push/build")).status == 404
        assert (await client.post("/api/push/bad.key", data="1")).status == 400
        assert (await client.post("/api/push/x", data="{not json", headers={"Content-Type": "application/json"})).status == 400
        assert (await client.post("/api/push/big", data="x" * (70 * 1024))).status == 413
        assert (await client.post("/api/notify", json={"title": "Hi", "text": "there"})).status == 200
        assert host.notes[-1][:2] == ("Hi", "there")
        assert (await client.post("/api/notify", json={})).status == 400
        r = await client.post("/api/goto/2")
        assert (await r.json())["page"] == "music" and host.published[-1] == ("client", [{"do": "flow.page", "page": "music"}])
        assert (await client.post("/api/goto/next")).status == 200
        assert (await client.post("/api/goto/nowhere")).status == 404
        r = await client.post("/api/push", json={"cpu": 41, "ram": {"value": 63, "unit": "%"}})
        assert r.status == 200 and (await r.json())["values"]["ram"]["unit"] == "%"
        assert (await client.post("/api/push", json=["x"])).status == 400
        r = await client.post("/api/push/count", json={"add": 2})
        assert (await r.json())["value"] == 2
        # The PC runs any sequence; another sender only the listed ones, and an unknown name looks the same as a refused one.
        @web.middleware
        async def as_role(req, handler):
            req["role"] = req.headers.get("X-Test-Role", "admin")
            return await handler(req)
        app2 = web.Application(middlewares=[as_role])
        app2["host"] = host
        app2.add_routes(push_routes.routes)
        async with TestClient(TestServer(app2)) as c2:
            r = await c2.post("/api/run/Shutdown")
            assert r.status == 200 and host.ran[-1] == [{"do": "flow.call", "sequence": "s2"}]
            plugin.config["sequences"] = ["s1"]
            ran = len(host.ran)
            assert (await c2.post("/api/run/Shutdown", headers={"X-Test-Role": "webhook"})).status == 404
            assert (await c2.post("/api/run/nothing", headers={"X-Test-Role": "webhook"})).status == 404
            assert len(host.ran) == ran
            assert (await c2.post("/api/run/s1", headers={"X-Test-Role": "webhook"})).status == 200
        host.enabled = lambda plugin: False
        assert (await client.post("/api/push/x", data="1")).status == 503


asyncio.run(routes_flow())
print("push: ok")

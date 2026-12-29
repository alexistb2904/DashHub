import asyncio
import importlib.util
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
spec = importlib.util.spec_from_file_location("websites_plugin", HERE / "plugin.py")
websites = importlib.util.module_from_spec(spec)
spec.loader.exec_module(websites)

TIME = [1000.0]
websites.clock = lambda: TIME[0]
websites.wall = lambda: 1_700_000_000 + TIME[0]


class FakeSites:
    def __init__(self):
        self.hits, self.flaky = [], 200

    async def handle(self, req):
        self.hits.append((req.method, req.path))
        if req.path == "/ok":
            return web.Response(text="<h1>Welcome home</h1>", content_type="text/html")
        if req.path == "/fail":
            return web.Response(status=500, text="boom")
        if req.path == "/slow":
            await asyncio.sleep(3)
            return web.Response(text="late")
        if req.path == "/nohead":
            return web.Response(status=405) if req.method == "HEAD" else web.Response(text="fine")
        if req.path == "/flaky":
            return web.Response(status=self.flaky, text="flaky")
        if req.path == "/redirect":
            raise web.HTTPFound("/ok")
        return web.Response(status=404)

    async def serve(self):
        app = web.Application()
        app.router.add_route("*", "/{tail:.*}", self.handle)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()
        return site._server.sockets[0].getsockname()[1]


class Host:
    def __init__(self):
        self.state, self.data, self.http, self.notes = {}, Path(os.environ["DASHHUB_DATA"]), aiohttp.ClientSession(), []

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass

    def notify(self, app, title, body, sticky, **extra):
        self.notes.append((title, body, extra.get("kind")))


def by_name(state):
    return {s["name"]: s for s in state["sites"]}


def check_parse():
    sites, bad = websites.parse([
        "https://example.com/health?token=hunter2", "Shop | shop.example.com | Add to cart", "example.org | Welcome",
        "Blog | blog.example.net", "Blog | https://other.example.net", "ftp://files.example.com", "not a url", "", "# comment",
        "https://user:pw@private.example.com:8443/x",
    ])
    assert [(s["name"], s["host"], s["keyword"]) for s in sites] == [
        ("example.com", "example.com", ""), ("Shop", "shop.example.com", "Add to cart"), ("example.org", "example.org", "Welcome"),
        ("Blog", "blog.example.net", ""), ("Blog 2", "other.example.net", ""),
        ("private.example.com:8443", "private.example.com:8443", ""),
    ], sites
    assert bad == ["ftp://files.example.com", "not a url"], bad
    assert sites[1]["url"] == "https://shop.example.com" and sites[1]["port"] == 443


async def check_cert():
    if not shutil.which("openssl"):
        print("websites: openssl missing, certificate check skipped")
        return
    folder = Path(tempfile.mkdtemp())
    cert, key = folder / "cert.pem", folder / "key.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "30", "-subj", "/CN=localhost",
                    "-addext", "subjectAltName=DNS:localhost", "-keyout", str(key), "-out", str(cert)],
                   check=True, capture_output=True)
    server_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_ctx.load_cert_chain(cert, key)

    async def hello(reader, writer):
        writer.close()

    server = await asyncio.start_server(hello, "127.0.0.1", 0, ssl=server_ctx)
    port = server.sockets[0].getsockname()[1]
    saved_tls, saved_wall = websites.tls_context, websites.wall
    websites.wall = __import__("time").time
    try:
        try:
            await websites.cert_days("localhost", port, 3)
            raise AssertionError("an unknown certificate was accepted")
        except ssl.SSLCertVerificationError:
            pass
        websites.tls_context = lambda: ssl.create_default_context(cafile=str(cert))
        days = await websites.cert_days("localhost", port, 3)
        assert days in (29, 30), days
    finally:
        websites.tls_context, websites.wall = saved_tls, saved_wall
        server.close()
        await server.wait_closed()


async def main():
    check_parse()
    await check_cert()
    fake = FakeSites()
    port = await fake.serve()
    base = f"http://127.0.0.1:{port}"
    host = Host()
    plugin = websites.Websites(host, HERE)
    plugin.config = {"sites": []}
    await plugin.start()
    assert "add the address" in plugin.status().lower()
    assert host.state["websites"]["total"] == 0 and host.state["websites"]["all_up"] is False

    plugin.config = {"every": 60, "timeout": 1, "sites": [
        f"Home | {base}/ok?token=hunter2 | welcome", f"Broken | {base}/fail", f"Slow | {base}/slow",
        f"Words | {base}/ok | missing-word", f"No head | {base}/nohead", f"Flaky | {base}/flaky", f"Moved | {base}/redirect",
    ]}
    await plugin.configure()
    state = await plugin.poll()
    s = by_name(state)
    assert s["Home"]["up"] is True and s["Home"]["status"] == 200 and isinstance(s["Home"]["ms"], int)
    assert s["Home"]["host"] == f"127.0.0.1:{port}" and "hunter2" not in repr(state)
    assert ("GET", "/ok") in fake.hits and ("HEAD", "/ok") in fake.hits
    assert fake.hits.index(("HEAD", "/nohead")) < fake.hits.index(("GET", "/nohead")) and s["No head"]["up"] is True
    assert s["Moved"]["up"] is True and s["Moved"]["status"] == 200
    for name in ("Broken", "Slow", "Words"):
        assert s[name]["up"] is None and s[name]["failing"] is True, (name, s[name])
    assert s["Broken"]["status"] == 500 and "500" in s["Broken"]["reason"]
    assert "1 s" in s["Slow"]["reason"] and "missing-word" in s["Words"]["reason"]
    assert state["down"] == 0 and state["up"] == 4 and state["all_up"] is True

    hits = len(fake.hits)
    TIME[0] += 5
    assert await plugin.poll() == state and len(fake.hits) == hits, "a poll before anything is due must not ask the sites again"

    TIME[0] += 11
    state = await plugin.poll()
    s = by_name(state)
    assert {n for n, x in s.items() if x["up"] is False} == {"Broken", "Slow", "Words"}
    assert state["down"] == 3 and state["all_up"] is False and s["Home"]["history"] == [s["Home"]["ms"]]
    assert host.notes == [], "a site already down at start is not news"
    assert "Broken" in plugin.status()

    TIME[0] += 50  # Home, No head, Flaky and Moved are due at 1060, the confirmed ones at 1076
    fake.flaky = 503
    flaky = by_name(await plugin.poll())["Flaky"]
    assert flaky["up"] is True and flaky["failing"] is True, "one failure is not enough"
    TIME[0] += 16
    state = await plugin.poll()
    flaky = by_name(state)["Flaky"]
    assert flaky["up"] is False and flaky["history"][-2:] == [None, None] and host.notes[-1][2] == "error"
    assert host.notes[-1][0] == "Flaky is down" and "503" in host.notes[-1][1], host.notes

    fake.flaky = 200
    TIME[0] += 16
    await plugin.check_now()
    flaky = by_name(host.state["websites"])["Flaky"]
    assert flaky["up"] is True and flaky["failing"] is False and host.notes[-1][0] == "Flaky is back up", host.notes
    assert "16 s" in host.notes[-1][1], host.notes

    plugin.config["notify"] = False
    fake.flaky = 500
    await plugin.check_now()
    await plugin.check_now()
    assert by_name(host.state["websites"])["Flaky"]["up"] is False and len(host.notes) == 2

    plugin.config["sites"] = [f"Home | {base}/ok", f"Flaky | {base}/flaky", "nope nope"]
    await plugin.configure()
    assert "nope nope" in plugin.status()
    for _ in range(35):
        await plugin.check_now()
    s = by_name(host.state["websites"])
    assert len(s["Home"]["history"]) == websites.HISTORY and set(s) == {"Home", "Flaky"}

    made, used = [], []

    async def answers(_site):
        return True, 200, 5, None

    async def days(*args):
        used.append(args[-1])
        return 30

    plugin._probe, websites.cert_days, websites.tls_context = answers, days, lambda: made.append(object()) or made[-1]
    plugin.config["sites"] = ["one.example", "two.example", "three.example"]
    await plugin.configure()
    await plugin.check_now()
    assert len(made) == 1 and used == made * 3, "one TLS context for all the certificates of a pass"

    await plugin.stop()
    await fake.runner.cleanup()
    await host.http.close()


def check_deck():
    plugin = websites.Websites(__import__("types").SimpleNamespace(state={"websites": {"sites": [{"id": n, "name": "x", "up": True, "ms": 1, "cert_days": None, "failing": False} for n in range(5)]}}, settings={"port": 1}), HERE)
    plugin.t = lambda key, **_: key
    deck = plugin.stream_deck({}, 2, 1)
    assert deck["more"] and len(deck["faces"]) == 6

check_deck()
asyncio.run(main())
print("websites: ok")

import asyncio
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("uptimekuma_plugin", HERE / "plugin.py")
kuma = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kuma)

PAGE = {"config": {"slug": "home", "title": "Home lab"}, "publicGroupList": [
    {"name": "Services", "monitorList": [{"id": 1, "name": "Nextcloud"}, {"id": 2, "name": "Plex"}, "junk"]},
    {"name": "Network", "monitorList": [{"id": 3, "name": "Router"}, {"id": 1, "name": "Nextcloud"}, {"id": 4, "name": "New"}]},
]}
BEATS = {"heartbeatList": {
    "1": [{"status": 1, "time": "2026-12-18 10:00:00.000", "ping": 41.6}] * 40,
    "2": [{"status": 1, "time": "2026-12-18 10:00:00", "ping": 12}, {"status": 0, "time": "2026-12-18 10:01:00", "ping": None, "msg": "timeout"}],
    "3": [{"status": 3, "time": "2026-12-18T10:00:00Z", "ping": True}],
}, "uptimeList": {"1_24": 0.99875, "2_24": 0.5, "3_24": 7}}


class FakeKuma:
    def __init__(self):
        self.hits = []

    async def page(self, req):
        self.hits.append(req.path)
        if req.match_info["slug"] != "home":
            return web.json_response({"ok": False, "msg": "Not Found"}, status=404)
        return web.json_response(PAGE)

    async def beats(self, req):
        self.hits.append(req.path)
        return web.json_response(BEATS)

    async def html(self, req):
        return web.Response(text="<html>", content_type="text/html")


class Host:
    def __init__(self):
        self.state, self.data, self.http = {}, Path(os.environ["DASHHUB_DATA"]), aiohttp.ClientSession()

    def set_state(self, key, value):
        self.state[key] = json.loads(json.dumps(value))


async def main():
    fake = FakeKuma()
    app = web.Application()
    app.router.add_get("/kuma/api/status-page/heartbeat/{slug}", fake.beats)
    app.router.add_get("/kuma/api/status-page/{slug}", fake.page)
    app.router.add_get("/other/{tail:.*}", fake.html)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    base = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"

    host = Host()
    plugin = kuma.UptimeKuma(host, HERE)
    await plugin.start()
    await plugin.poll()
    assert "Enter the Uptime Kuma address" in plugin.status() and not host.state["uptimekuma"]["all_up"]

    plugin.config = {"url": f"{base}/kuma/", "slug": "home"}
    await plugin.poll()
    s = host.state["uptimekuma"]
    assert plugin.status() is None and s["title"] == "Home lab"
    m = {x["name"]: x for x in s["monitors"]}
    assert list(m) == ["Nextcloud", "Plex", "Router", "New"], list(m)
    assert m["Nextcloud"]["status"] == "up" and m["Nextcloud"]["ping"] == 42 and m["Nextcloud"]["uptime"] == 99.88
    assert len(m["Nextcloud"]["history"]) == kuma.HISTORY and m["Nextcloud"]["group"] == "Services"
    assert m["Plex"]["status"] == "down" and m["Plex"]["ping"] is None and m["Plex"]["history"] == ["up", "down"]
    assert m["Router"]["status"] == "maintenance" and m["Router"]["ping"] is None and m["Router"]["uptime"] is None
    assert m["New"]["status"] == "unknown" and m["New"]["history"] == []
    assert m["Plex"]["since"] == m["Nextcloud"]["since"] + 60 == m["Router"]["since"] + 60
    assert s["up"] == 1 and s["down"] == 1 and s["total"] == 4 and s["all_up"] is False
    assert set(fake.hits) == {"/kuma/api/status-page/home", "/kuma/api/status-page/heartbeat/home"}

    for config, words in (({"url": base + "/kuma", "slug": "away"}, "no status page"), ({"url": base + "/kuma", "slug": "../x"}, "no status page"),
                          ({"url": "ftp://x", "slug": "home"}, "Check the Uptime Kuma address"),
                          ({"url": base + "/other", "slug": "home"}, "doesn't answer like"),
                          ({"url": "http://127.0.0.1:9", "slug": "home"}, "isn't answering")):
        plugin.config = config
        await plugin.poll()
        assert words in plugin.status(), (config, plugin.status())
        assert host.state["uptimekuma"]["monitors"] == [] and host.state["uptimekuma"]["connected"] is False

    plugin.host.state = {"uptimekuma": {"up": 1, "total": 2, "monitors": [{"name": "Site", "status": "up", "ping": 40}, {"name": "NAS", "status": "down", "ping": None}]}}
    assert [f.get("foot") for f in plugin.stream_deck({}, 2, 1)["faces"]] == ["NAS", "ms"]
    one = plugin.stream_deck({}, 1, 1)["faces"][0]
    assert (one["text"], one["top"]) == ("1", "NAS") and one["fill"]

    await runner.cleanup()
    await host.http.close()


asyncio.run(main())
print("uptimekuma: ok")

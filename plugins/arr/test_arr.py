import asyncio
import importlib.util
import io
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
os.environ["DASHHUB_DATA"] = str(Path(tempfile.mkdtemp()).resolve())
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
spec = importlib.util.spec_from_file_location("arr_plugin", HERE / "plugin.py")
arr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(arr)

KEY = "0123456789abcdef0123456789abcdef"
NOW = datetime.now().astimezone().replace(hour=12, minute=0, second=0, microsecond=0)
iso = lambda when: when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
series = lambda n, title: {"id": n, "title": title, "year": 2024, "network": "Sample TV", "genres": ["Drama"], "overview": "A show."}  # noqa: E731
episode = lambda n, sid, season, number, **more: {"id": n, "seriesId": sid, "seasonNumber": season, "episodeNumber": number,  # noqa: E731
                                                "title": f"Part {number}", "airDateUtc": iso(NOW + timedelta(hours=1)), "hasFile": False, **more}
movie = lambda n, title, **more: {"id": n, "title": title, "year": 2026, "studio": "Sample Films", "overview": "A film.", **more}  # noqa: E731


class Fake:
    def __init__(self, app_id):
        self.id, self.calls, self.commands, self.deleted, self.queries = app_id, [], [], [], {}
        self.down = self.key = None
        self.queue, self.history, self.calendar, self.missing, self.health = [], [], [], [], []
        self.poster = b"\xff\xd8small"

    async def handle(self, req):
        path = req.match_info["path"]
        if req.path == "/ping":
            return web.json_response({"status": "OK"})
        self.calls.append(path)
        self.queries[path] = dict(req.query)
        if self.down:
            return self.down()
        if req.headers.get("X-Api-Key") != KEY:
            return web.Response(status=401)
        if path == "command":
            self.commands.append(await req.json())
            return web.json_response({"id": 1}, status=201)
        if req.method == "DELETE":
            self.deleted.append((path, dict(req.query)))
            return web.json_response({})
        if path.startswith("mediacover/"):
            return web.Response(body=self.poster, content_type="image/jpeg") if self.poster else web.Response(status=404)
        if path in ("calendar", "health"):
            return web.json_response(getattr(self, path))
        found = getattr(self, path.split("/")[-1])
        if path in ("queue", "history") and not any(k.startswith("include") and "Unknown" not in k for k in req.query):
            found = [{k: v for k, v in r.items() if k not in ("series", "episode", "movie")} for r in found]
        return web.json_response({"page": 1, "totalRecords": len(found), "records": found[:int(req.query["pageSize"])]})


class Host:
    def __init__(self, http):
        self.data, self.state, self.plugins, self.http = Path(os.environ["DASHHUB_DATA"]), {}, {}, http
        self.settings, self.sent, self.banners = {"port": 1}, [], []

    def set_state(self, key, value):
        value = json.loads(json.dumps(value))
        if self.state.get(key) != value:
            self.state[key] = value
            self.sent.append(key)

    def kick(self, *_):
        pass

    def notify(self, app, title, body="", sticky=False, **more):
        self.banners.append((title, body, more["open"]["params"]))


async def serve(fake):
    app = web.Application()
    app.router.add_route("*", "/ping", lambda r: web.json_response({"status": "OK"}))
    app.router.add_route("*", "/sub/api/v3/{path:.*}", fake.handle)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    return runner, f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}/sub"


async def fails(call, words):
    try:
        await call
    except RuntimeError as e:
        assert words in str(e), str(e)
    else:
        raise AssertionError("no error")


async def refused(call, kind=web.HTTPNotFound):
    try:
        await call
    except kind:
        return
    raise AssertionError("not refused")


def helpers():
    assert arr.server_url("http://192.168.1.4:8989/sonarr/") == "http://192.168.1.4:8989/sonarr"
    assert arr.server_url("https://sample.example/radarr") and arr.server_url("http://nas:7878")
    assert all(map(arr.server_url, ("http://100.101.102.103:8989", "http://nas.lan:8989", "http://nas.tail1234.ts.net:8989", "http://[fd00::2]:8989")))
    assert not any(map(arr.server_url, ("http://8.8.8.8:8989", "http://sonarr.example.com", "http://100.128.0.1", "http://evil-lan.example", "ftp://nas", "nas:8989", "http://u:p@nas", "http://nas:99999", "http://nas/?a=1")))
    assert [arr.minutes_left(t) for t in ("00:11:20", "02:03:04", "1.00:00:00", "00:00:00", "soon", None)] == [12, 125, 1440, 0, None, None]
    assert arr.moment("1950-01-01T00:00:00Z").year in (1949, 1950) and arr.moment("nope") is None
    assert arr.queue_state({"status": "downloading", "trackedDownloadStatus": "ok"}) == "downloading"
    assert arr.queue_state({"status": "warning"}) == "stuck" and arr.queue_state({"status": "completed", "trackedDownloadState": "importBlocked"}) == "stuck"
    assert arr.queue_state({"status": "completed", "trackedDownloadState": "importPending"}) == "importing" and arr.queue_state({}) == "waiting"


async def main():
    helpers()
    tv, films = Fake("sonarr"), Fake("radarr")
    harbor, moons = series(11, "The Quiet Harbor"), series(12, "Paper Moons")
    pack = [{"id": 100 + n, "seriesId": 12, "episodeId": n, "downloadId": "PACKDOWNLOAD", "size": 1000, "sizeleft": 400, "status": "downloading",
             "trackedDownloadStatus": "ok", "trackedDownloadState": "downloading", "timeleft": "00:09:30", "title": "x", "series": moons,
             "episode": episode(n, 12, 1, n)} for n in range(1, 9)]
    tv.queue = [*pack, {"id": 1503378561, "seriesId": 11, "episodeId": 5, "downloadId": "STUCKDOWNLOAD", "size": 10, "sizeleft": 0, "status": "completed",
                        "trackedDownloadStatus": "warning", "trackedDownloadState": "importPending", "series": harbor, "episode": episode(5, 11, 2, 5),
                        "statusMessages": [{"title": "t", "messages": ["Not a valid file in /srv/private/folder"]}]}]
    tv.calendar = [*({**episode(n, 12, 1, n, hasFile=True), "series": moons} for n in range(1, 9)), {**episode(6, 11, 2, 6), "series": harbor},
                   {"id": "broken"}, 7]
    tv.missing = [{**episode(4, 11, 2, 4, airDateUtc="1960-05-05T20:00:00Z"), "series": harbor}]
    tv.health = [{"type": "warning", "message": "Indexer down", "source": "x"}, {"type": "ok", "message": "fine"}]
    tv.history = [{"id": 900, "date": iso(NOW), "eventType": "downloadFolderImported", "series": harbor, "episode": episode(3, 11, 2, 3)}]
    tomorrow = (NOW + timedelta(days=1)).date().isoformat()
    films.calendar = [movie(21, "Northern Lights", inCinemas="2020-01-01T00:00:00Z", digitalRelease=f"{tomorrow}T00:00:00Z")]
    films.missing = [movie(23, "Tiny Planet", isAvailable=False), movie(22, "Harbor Lights", isAvailable=True, digitalRelease="2025-02-03T00:00:00Z")]
    films.queue = [{"id": 7, "title": "Unknown.Release.2020", "status": "paused", "size": 0, "sizeleft": 0}]

    (r1, url1), (r2, url2) = await serve(tv), await serve(films)
    async with aiohttp.ClientSession() as http:
        host = Host(http)
        p = arr.Arr(host, HERE)
        host.plugins[p.id], p.config = p, {}
        await p.start()
        await p.poll()
        assert "Paste the API key" in p.status()[1] and not tv.calls
        await fails(p.search_missing(), "Paste the API key")

        p.config = {"sonarr_url": url1, "sonarr_key": KEY, "radarr_url": url2, "notify": True}
        await p.configure()
        await p.poll()
        s = host.state
        assert p.status() is None and s["arr"]["connected"] and list(s["arr"]["apps"]) == ["sonarr"] and not films.calls
        stuck, going = s["arr_queue"]
        assert stuck["title"] == "The Quiet Harbor" and stuck["state"] == "stuck" and "private/folder" in stuck["why"]
        assert (going["title"], going["season"], going["first"], going["last"], going["count"]) == ("Paper Moons", 1, 1, 8, 8)
        assert going["progress"] == 0.6 and going["left"] == 10 and "why" not in going and s["arr"]["queue"] == 2 and s["arr"]["stuck"] == 1
        assert "why" not in str([i for i in p.redact("arr_queue", s["arr_queue"]) if i["why"]]) and p.redact("arr_health", s["arr_health"])[0]["text"] == ""
        assert {i["title"]: (i["count"], i["have"]) for i in s["arr_upcoming"]} == {"Paper Moons": (8, True), "The Quiet Harbor": (1, False)}
        assert s["arr"]["missing"] == 1 and s["arr_missing"][0]["day"].startswith("1960") and [h["text"] for h in s["arr_health"]] == ["Indexer down"]
        assert "overview" not in str(s) and not host.banners and s["arr_recent"][0]["first"] == 3
        assert tv.queries["calendar"]["start"].endswith("Z") and tv.queries["history"]["eventType"] == "3"

        # a press on any button polls every extension: nothing is asked again before it is due, and nothing unchanged is sent
        calls, sent = len(tv.calls), len(host.sent)
        for _ in range(5):
            await p.poll()
        assert len(tv.calls) == calls
        p.apps["sonarr"].next = 0
        await p.poll()
        assert tv.calls[calls:] == ["queue"] and len(host.sent) == sent

        # the pack is imported: a banner, and the lists are read again
        tv.queue = tv.queue[-1:]
        tv.history = [{"id": 901 + n, "date": iso(NOW), "series": moons, "episode": episode(n, 12, 1, n)} for n in range(8, 0, -1)] + tv.history
        p.apps["sonarr"].next = 0
        await p.poll()
        assert host.banners == [("Now in your library", "Paper Moons S1 E1-8", {"list": "recent"})], host.banners
        assert [i["title"] for i in s["arr_recent"]] == ["Paper Moons", "The Quiet Harbor"] and tv.calls[-1] == "wanted/missing"

        p.config["radarr_key"] = KEY
        await p.configure()
        await p.poll()
        assert [i["title"] for i in s["arr_missing"]][-1] == "Tiny Planet" and s["arr"]["missing"] == 3 and s["arr"]["apps"]["radarr"]["ok"]
        light = next(i for i in s["arr_upcoming"] if i["app"] == "radarr")
        assert light["day"] == tomorrow and light["release"] == "digital" and "time" not in light
        assert any(i["title"] == "Unknown.Release.2020" and i["state"] == "paused" for i in s["arr_queue"]) and len(host.banners) == 1

        await p.search("sonarr:4")
        await p.search_missing("radarr")
        await p.refresh_now("", "library")
        await p.refresh_now("radarr", "downloads")
        assert tv.commands == [{"name": "EpisodeSearch", "episodeIds": [4]}, {"name": "RefreshSeries"}]
        assert films.commands == [{"name": "MissingMoviesSearch"}, {"name": "RefreshMovie"}, {"name": "RefreshMonitoredDownloads"}]
        await fails(p.search("sonarr:4/../5"), "Pick a missing")
        await fails(p.drop("radarr:7"), "no longer in the list")
        await p.drop("sonarr:1503378561")
        assert tv.deleted == [("queue/1503378561", {"removeFromClient": "true", "blocklist": "true", "skipRedownload": "false"})]
        assert s["arr"]["stuck"] == 0 and p.timer
        await p.stop()
        assert p.timer.cancelled()

        ask = lambda role="control", remote="192.168.1.9", **q: SimpleNamespace(remote=remote, query=q, get=lambda k, d=None: role if k == "role" else d)  # noqa: E731
        wanted = json.loads((await p._wanted_route(None)).body)
        assert {"value": "sonarr:4", "label": "The Quiet Harbor S2 E4", "group": "Sonarr", "icon": "tv"} in wanted
        assert json.loads((await p._about(ask(list="upcoming", id="radarr:21"))).body) == {"overview": "A film.", "facts": [2026, "Sample Films"]}
        await refused(p._about(ask(list="nope", id="radarr:21")))
        await refused(p._found(ask(app="sonarr")), web.HTTPForbidden)
        arr.KINDS["sonarr"]["port"] = int(url1.split(":")[2].split("/")[0])
        found = json.loads((await p._found(ask(app="sonarr", remote="127.0.0.1"))).body)
        assert found and found[0]["value"].startswith("http://localhost:")

        calls = len(tv.calls)
        for _ in range(3):
            cover = await p._poster(ask(app="sonarr", id="11", h="250"))
        assert cover.body == tv.poster and tv.calls[calls:] == ["mediacover/11/poster-250.jpg"]
        for bad in (dict(app="sonarr", id="999"), dict(app="sonarr", id="11/../1"), dict(app="other", id="11")):
            await refused(p._poster(ask(**bad)))
        from PIL import Image

        out = io.BytesIO()
        Image.effect_noise((900, 1350), 90).convert("RGB").save(out, "JPEG", quality=95)
        tv.poster = out.getvalue()
        cover = await p._poster(ask(app="sonarr", id="11"))
        assert Image.open(io.BytesIO(cover.body)).size[1] == 500 and len(cover.body) < len(tv.poster) / 3
        p.cache.clear()
        arr.MAX_CACHE = len(cover.body)
        for height in ("250", "500"):
            assert (await p._poster(ask(app="sonarr", id="11", h=height))).body == cover.body
        assert list(p.cache) == [("sonarr", 11, 500)], "the oldest poster leaves when the kept ones get too heavy"

        for answer, words in ((lambda: web.Response(status=401), "refused the API key"), (lambda: web.Response(status=302, headers={"Location": "http://x"}), "redirects"),
                              (lambda: web.Response(text="<html>"), "doesn't answer like"), (lambda: web.Response(status=500), "had an error")):
            tv.down, p.apps["sonarr"].next = answer, 0
            await p.poll()
            assert p.status()[0] in ("warn", "error") and words in p.status()[1] and KEY not in str(p.status()), p.status()
        assert not s["arr"]["apps"]["sonarr"]["ok"] and s["arr"]["connected"] and s["arr"]["apps"]["sonarr"]["queue"] == 0
        assert p.apps["sonarr"].next - arr.time.monotonic() > 200
        p.config["sonarr_url"] = "http://8.8.8.8:8989"
        await p.configure()
        await p.poll()
        assert "https" in p.status()[1]
        w = {"type": "arr.queue"}
        assert all(p.stream_deck({**w, "type": x["type"]}, 2, 1)["faces"] for x in p.widgets)
        assert KEY not in json.dumps(s)
    await r1.cleanup()
    await r2.cleanup()


asyncio.run(main())
print("arr: ok")

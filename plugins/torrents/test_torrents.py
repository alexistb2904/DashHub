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
sys.path.insert(0, str(HERE.parents[1] / "server"))
os.environ["DASHHUB_DATA"] = str(Path(tempfile.mkdtemp()).resolve())
spec = importlib.util.spec_from_file_location("torrents_plugin", HERE / "plugin.py")
torrents = importlib.util.module_from_spec(spec)
spec.loader.exec_module(torrents)

A, B, C = ("a1" * 20, "b2" * 20, "c3" * 20)
KEY, PASSWORD = "qbt_fixturekey0123456789abcdefgh", "fixture-password-51973"
MAGNET = "magnet:?xt=urn:btih:" + C + "&dn=Third+file"


def qb(name, state="downloading", progress=0.5, size=1000_000_000, speed=2_000_000, **more):
    return {"name": name, "state": state, "progress": progress, "size": size, "amount_left": int(size * (1 - progress)), "dlspeed": speed, "eta": 250,
            "added_on": 100, "completion_on": 0, "downloaded": int(size * progress), "save_path": "/private/folder", "tracker": "https://tracker.invalid/secret", **more}


class FakeQb:
    """The answers of qBittorrent 5.2, or of 4.6 with old=True."""

    def __init__(self, old=False):
        self.old, self.calls, self.logins, self.sids, self.banned, self.open = old, [], [], set(), False, False
        self.torrents = {A: qb("First file"), B: qb("Second file", "stoppedUP", 1, completion_on=90)}
        self.server = {"dl_info_speed": 2_012_345, "up_info_speed": 54_321, "free_space_on_disk": 123_456_789_012, "use_alt_speed_limits": False}
        self.rid, self.delta, self.rids, self.host = 0, None, [], True

    async def api(self, req):
        path = req.match_info["path"]
        form = dict(await req.post()) if req.method == "POST" else {}
        self.calls.append((req.method, path, form))
        if not self.host:
            return web.Response(status=401, text="Unauthorized")
        given = req.headers.get("Authorization", "")
        if path == "auth/login":
            self.logins.append(form)
            if self.banned:
                return web.Response(status=403, text="Your IP address has been banned after too many failed authentication attempts.")
            if form != {"username": "admin", "password": PASSWORD}:
                return web.Response(text="Fails.") if self.old else web.Response(status=401)
            name, sid = "SID" if self.old else "QBT_SID_8080", f"sid/{len(self.logins)}+x="
            self.sids.add(sid)
            answer = web.Response(text="Ok.") if self.old else web.Response(status=204)
            answer.headers["Set-Cookie"] = f"{name}={sid}; HttpOnly; path=/"
            return answer
        cookie = req.headers.get("Cookie", "")
        if given:
            if given != f"Bearer {KEY}" or self.old:
                return web.Response(status=401 if not self.old else 403, text="Forbidden")
        elif not self.open and not any(sid in cookie for sid in self.sids):
            return web.Response(status=403, text="Forbidden")
        if path == "sync/maindata":
            rid = int(req.query["rid"])
            self.rids.append(rid)
            self.rid += 1
            if rid and rid == self.rid - 1 and self.delta is not None:
                delta, self.delta = self.delta, None
                return web.json_response({"rid": self.rid, **delta})
            if rid and rid == self.rid - 1:
                return web.json_response({"rid": self.rid})
            return web.json_response({"rid": self.rid, "full_update": True, "torrents": self.torrents, "server_state": self.server})
        if path == "transfer/speedLimitsMode":
            return web.Response(text="1" if self.server["use_alt_speed_limits"] else "0")
        if path == "transfer/toggleSpeedLimitsMode":
            self.server["use_alt_speed_limits"] = not self.server["use_alt_speed_limits"]
            return web.Response()
        if path in (("torrents/pause", "torrents/resume") if self.old else ("torrents/stop", "torrents/start")) or path == "torrents/delete":
            return web.Response()
        if path == "torrents/add":
            return (web.Response(text="Fails.") if self.old else web.Response(status=409)) if C in self.torrents else web.Response(text="Ok.")
        return web.Response(status=404, text="Not Found")


class FakeTr:
    def __init__(self):
        self.calls, self.sid, self.tries, self.slow, self.full = [], "session-one", 0, False, True
        self.rows = {1: self.row(1, A, "First file", 4, 0.25, 750, rateDownload=1_500_000), 2: self.row(2, B, "Second file", 6, 1, 0, rateUpload=20_000, doneDate=50)}
        self.recent, self.removed = [], []

    @staticmethod
    def row(n, key, name, status, part, left, **more):
        return {"id": n, "hashString": key, "name": name, "status": status, "percentDone": part, "metadataPercentComplete": 1, "rateDownload": 0, "rateUpload": 0,
                "eta": -1, "sizeWhenDone": 1000, "leftUntilDone": left, "addedDate": n, "doneDate": 0, "downloadedEver": 1000 - left, "error": 0, **more}

    async def rpc(self, req):
        if req.headers.get("Authorization") != "Basic " + base64.b64encode(f"me:{PASSWORD}".encode()).decode():
            self.tries += 1
            return web.Response(status=401, headers={"WWW-Authenticate": 'Basic realm="Transmission"'})
        if req.headers.get("X-Transmission-Session-Id") != self.sid:
            return web.Response(status=409, headers={"X-Transmission-Session-Id": self.sid})
        body = await req.json()
        method, args = body["method"], body["arguments"]
        self.calls.append((method, args))
        out = {}
        if method == "torrent-get":
            recent = args.get("ids") == "recently-active"
            rows = [self.rows[n] for n in (self.recent if recent else self.rows)]
            out = {"torrents": [args["fields"], *([r[f] for f in args["fields"]] for r in rows)], **({"removed": self.removed} if recent else {})}
        elif method == "session-get":
            out = {"alt-speed-enabled": self.slow, "download-dir": "/downloads"}
        elif method == "session-set":
            self.slow = args["alt-speed-enabled"]
        elif method == "free-space":
            out = {"path": args["path"], "size-bytes": 5_000_000_000}
        elif method == "torrent-add":
            out = {"torrent-duplicate" if 3 in self.rows else "torrent-added": {"hashString": C}}
        return web.json_response({"result": "success", "arguments": out})


class Host:
    def __init__(self):
        self.state, self.data, self.http, self.banners = {}, Path(os.environ["DASHHUB_DATA"]), aiohttp.ClientSession(), []

    def set_state(self, key, value):
        self.state[key] = json.loads(json.dumps(value))

    def kick(self, *_):
        pass

    def notify(self, app, title, body, *_, **more):
        self.banners.append((app, title, body, more))


class Request(dict):
    query = {}


async def fails(call, words):
    try:
        await call
    except RuntimeError as e:
        assert words in str(e), str(e)
        assert PASSWORD not in str(e) and KEY not in str(e)
    else:
        raise AssertionError("no error")


async def again(plugin):
    plugin.at = -1e9
    await plugin.poll()


def words(plugin):
    return plugin.status()[1]


def check_values():
    url = torrents.server_url
    assert url("192.168.1.20:8080") == "http://192.168.1.20:8080"
    assert url("http://nas:9091/transmission/web/") == "http://nas:9091" == url("http://nas:9091/transmission/rpc")
    assert url("https://seed.example.com/qbittorrent/") == "https://seed.example.com/qbittorrent"
    assert url("100.101.102.103:8080") and url("http://seedbox.home.arpa") and url("http://nas.tail1234.ts.net:9091")
    for bad in ("http://8.8.8.8:8080", "http://seed.example.com:8080", "seed.example.com", "ftp://nas", "http://u:p@nas", "http://nas:99999", ""):
        assert url(bad) == "", bad
    assert torrents.rough(12_345_678) == 12_000_000 and torrents.rough(0) == 0 and torrents.rough(7) == 7
    assert torrents.rough_time(8_640_000) is None and torrents.rough_time(0) is None and torrents.rough_time(65) == 60 and torrents.rough_time(4000) == 3900
    assert torrents.number(float("nan")) == 0 and torrents.number(True) == 0 and torrents.number("5") == 0
    ok = torrents.MAGNET.fullmatch
    assert ok(MAGNET) and not ok("https://example.com/a.torrent") and not ok(MAGNET + "\nhttp://evil.invalid") and not ok("magnet:?dn=nothing")
    states = {("downloading", 5): "downloading", ("metaDL", 0): "metadata", ("checkingResumeData", 0): "sharing", ("checkingResumeData", 5): "checking",
              ("moving", 0): "sharing", ("stoppedDL", 5): "paused", ("pausedDL", 5): "paused", ("somethingNew", 5): "checking"}
    for (raw, left), want in states.items():
        assert torrents.qb_state({"raw": raw, "left": left}) == want, raw


async def check_qbittorrent(base, fake, host, old):
    fake.__init__(old)
    plugin = torrents.Torrents(host, HERE)
    plugin.config = {}
    await plugin.start()
    await plugin.poll()
    assert plugin.status()[0] == "warn" and "address" in words(plugin) and host.state["torrents"]["connected"] is False

    plugin.config = {"kind": "qbittorrent", "url": base, "user": "admin", "password": "wrong"}
    await plugin.configure()
    for _ in range(4):
        await again(plugin)
        await fails(plugin.pause(), "refused the user name or password")
    assert len(fake.logins) == 1, "a refused password is tried once"
    assert plugin.status()[2] == "password"
    await plugin.stop()
    await plugin.start()
    await again(plugin)
    assert len(fake.logins) == 1, "starting again does not try it again"

    plugin.config["password"] = PASSWORD
    await plugin.configure()
    await again(plugin)
    s, rows = host.state["torrents"], host.state["torrents_list"]
    assert plugin.status()[0] == "ok", plugin.status()
    assert s["down"] == 2_000_000 and s["up"] == 54_000 and s["free"] == 123_000_000_000 and s["percent"] == 50 and s["eta"] == 240 and s["total"] == 1
    assert rows == [{"id": A, "name": "First file", "state": "downloading", "percent": 50, "size": 1_000_000_000, "down": 2_000_000, "eta": 240}]
    assert [d["id"] for d in host.state["torrents_done"]] == [B]
    assert not host.banners, "what was there at the start is not news"
    assert "tracker" not in json.dumps(host.state) and "private" not in json.dumps(host.state)

    before = json.dumps(host.state)
    logins = len(fake.logins)
    await again(plugin)
    assert fake.rids[-1] > 0 and json.dumps(host.state) == before and len(fake.logins) == logins, "only the changes are asked, with the same session"
    calls = len(fake.calls)
    fake.delta = {"torrents": {A: {"state": "stalledDL", "dlspeed": 0}}}
    await again(plugin)
    plugin.at = time.monotonic()
    await plugin.poll()
    assert len(fake.calls) == calls + 1, "nothing moves: the next turns are skipped"

    fake.delta = {"torrents": {A: {"state": "uploading", "progress": 1, "amount_left": 0, "completion_on": 200, "dlspeed": 0},
                               C: qb("Quick file", "uploading", 1, completion_on=201), "9" * 40: qb("Already here", "uploading", 1, downloaded=0)}}
    await again(plugin)
    app, title, body, more = host.banners.pop()
    assert not host.banners and "2" in title and "First file" in body and "Quick file" in body and "Already here" not in body and more["kind"] == "done" and more["safe"] == ""
    assert host.state["torrents"]["total"] == 0 and host.state["torrents"]["paused"] is False
    fake.delta = {"torrents_removed": [C]}
    await again(plugin)
    assert C not in plugin.items

    fake.sids.clear()
    fake.rid = 500
    await again(plugin)
    assert plugin.status()[0] == "ok" and len(fake.logins) == logins + 1, "an ended session signs in again once"
    assert host.state["torrents_list"][0]["id"] == A and not host.banners

    stop, start = ("torrents/pause", "torrents/resume") if old else ("torrents/stop", "torrents/start")
    await plugin.pause()
    assert ("POST", stop, {"hashes": A}) in fake.calls, "finished torrents keep sharing"
    assert host.state["torrents"]["paused"] is True and host.state["torrents_list"][0]["state"] == "paused"
    await plugin.pause()
    assert fake.calls[-1] == ("POST", start, {"hashes": A})
    await plugin.pause(torrent="second FILE", what="pause")
    assert fake.calls[-1] == ("POST", stop, {"hashes": B})
    await fails(plugin.pause(torrent="nothing like it"), "no torrent with that name")

    await plugin.slow()
    assert fake.server["use_alt_speed_limits"] and host.state["torrents"]["slow"]
    await plugin.slow("on")
    assert fake.server["use_alt_speed_limits"] and fake.calls[-1][1] == "transfer/speedLimitsMode"
    await plugin.slow("off")
    assert not fake.server["use_alt_speed_limits"]

    await plugin.add(f"  {MAGNET} ")
    assert fake.calls[-1] == ("POST", "torrents/add", {"urls": MAGNET})
    fake.torrents[C] = qb("Third file")
    await fails(plugin.add(MAGNET), "already")
    count = len(fake.calls)
    await fails(plugin.add("https://example.com/file.torrent"), "magnet")
    await fails(plugin.remove(), "Pick a torrent")
    assert len(fake.calls) == count
    await plugin.remove(torrent=B)
    assert fake.calls[-1] == ("POST", "torrents/delete", {"hashes": B, "deleteFiles": "false"}), "the files stay unless asked"
    await plugin.remove(torrent=A, files=True)
    assert fake.calls[-1][2]["deleteFiles"] == "true" and A not in [r["id"] for r in host.state["torrents_list"]]

    hidden = plugin.redact("torrents_list", [{"id": A, "name": "First file", "percent": 5}])
    assert A not in str(hidden) and "First" not in str(hidden) and hidden[0]["percent"] == 5 and plugin.redact("torrents_done", [{"id": A}]) == []

    await plugin.stop()
    assert fake.calls[-1][1] == "auth/logout"
    fake.banned = True
    fake.sids.clear()
    await plugin.configure()
    tries = len(fake.logins)
    for _ in range(3):
        await again(plugin)
    assert len(fake.logins) == tries + 1 and "too many wrong passwords" in words(plugin)

    fake.banned, fake.open = False, True
    plugin.config.update(user="", password="")
    await plugin.configure()
    await again(plugin)
    assert plugin.status()[0] == "ok" and len(fake.logins) == tries + 1, "no login where qBittorrent asks for none"
    fake.open = False
    await again(plugin)
    assert plugin.status()[2] == "password" and "asks for a login" in words(plugin)
    fake.host = False
    await plugin.configure()
    await again(plugin)
    assert "doesn't accept this address" in words(plugin)
    fake.host = True

    plugin.config["key"] = KEY
    await plugin.configure()
    await again(plugin)
    tries = len(fake.logins)
    if old:
        assert plugin.status()[2] == "key" and len(fake.logins) == tries
    else:
        assert plugin.status()[0] == "ok" and len(fake.logins) == tries
        plugin.config["key"] = "qbt_revokedkey0123456789abcdefgh"
        await plugin.configure()
        count = len(fake.calls)
        for _ in range(3):
            await again(plugin)
        assert plugin.status()[2] == "key" and len(fake.calls) == count + 1
    await plugin.stop()


async def check_transmission(base, fake, host):
    plugin = torrents.Torrents(host, HERE)
    plugin.config = {"kind": "transmission", "url": base + "/transmission/web/", "user": "me", "password": "wrong"}
    await plugin.start()
    for _ in range(3):
        await again(plugin)
    assert fake.tries == 1 and "refused the user name or password" in words(plugin)
    plugin.config["password"] = PASSWORD
    await plugin.configure()
    await again(plugin)
    s = host.state["torrents"]
    assert plugin.status()[0] == "ok", plugin.status()
    assert s["kind"] == "transmission" and s["down"] == 1_500_000 and s["up"] == 20_000 and s["free"] == 5_000_000_000 and s["percent"] == 25 and s["total"] == 1
    assert host.state["torrents_done"][0]["id"] == B
    assert fake.calls[0][0] == "torrent-get" and "ids" not in fake.calls[0][1]

    count = len(fake.calls)
    fake.recent = [1]
    fake.rows[1] = fake.row(1, A, "First file", 6, 1, 0, doneDate=99)
    await again(plugin)
    assert [c[0] for c in fake.calls[count:]] == ["torrent-get"] and fake.calls[-1][1]["ids"] == "recently-active"
    assert host.banners.pop()[2] == "First file" and host.state["torrents"]["down"] == 0
    fake.recent, fake.removed = [], [2]
    await again(plugin)
    assert B not in plugin.items

    fake.sid, fake.removed = "session-two", []
    fake.rows[1] = fake.row(1, A, "First file", 4, 0.5, 500, rateDownload=10)
    await again(plugin)
    await again(plugin)
    assert "ids" not in fake.calls[-1][1] and plugin.items[A]["state"] == "downloading", "a new session id asks for the whole list"
    await plugin.pause()
    assert fake.calls[-1] == ("torrent-stop", {"ids": [A]}) and host.state["torrents"]["paused"]
    await plugin.pause(torrent=A, what="resume")
    assert fake.calls[-1] == ("torrent-start", {"ids": [A]})
    await plugin.slow()
    assert fake.slow and host.state["torrents"]["slow"]
    await plugin.add(MAGNET)
    assert fake.calls[-1] == ("torrent-add", {"filename": MAGNET})
    fake.rows[3] = fake.row(3, C, "Third file", 4, 0, 0, sizeWhenDone=0, metadataPercentComplete=0)
    await fails(plugin.add(MAGNET), "already")
    plugin.full_at = -1e9
    await again(plugin)
    assert plugin.items[C]["state"] == "metadata"
    await plugin.remove(torrent=A)
    assert fake.calls[-1] == ("torrent-remove", {"ids": [A], "delete-local-data": False})
    await plugin.stop()


async def check_routes(base, port, host):
    plugin = torrents.Torrents(host, HERE)
    plugin.config = {"url": base, "user": "admin", "password": PASSWORD}
    await plugin.start()
    req = Request(role="view")
    for route in (plugin._servers_route, plugin._list_route):
        try:
            await route(req)
        except web.HTTPForbidden:
            continue
        raise AssertionError("a view-only screen read a private route")
    torrents.PORTS.update(qbittorrent=port, transmission=port)
    req = Request(role="admin")
    for kind in ("qbittorrent", "transmission", "other"):
        req.query = {"kind": kind}
        found = json.loads((await plugin._servers_route(req)).body)
        assert [f["value"] for f in found] == ([f"http://127.0.0.1:{port}"] if kind != "other" else []), kind
    listed = json.loads((await plugin._list_route(req)).body)
    assert {"value": A, "label": "First file", "group": "Downloads"} in listed and {"value": B, "label": "Second file", "group": "Finished"} in listed
    faces = plugin.stream_deck({}, 3, 2)["faces"]
    assert faces == plugin.stream_deck({}, 3, 2)["faces"] and plugin.stream_deck({}, 1, 1)
    await again(plugin)
    faces = plugin.stream_deck({}, 3, 2)["faces"]
    assert faces[0]["text"] == "50 %" and faces[3]["do"] == [{"do": "torrents.pause", "torrent": A}] and len(plugin.stream_deck({}, 1, 1)["faces"]) == 1
    await plugin.stop()


async def check_trouble(base, host):
    plugin = torrents.Torrents(host, HERE)
    plugin.config = {}
    await plugin.start()
    for config, said in (({"url": "http://127.0.0.1:9"}, "isn't answering"), ({"url": base + "/moved"}, "redirects elsewhere"), ({"url": base + "/junk"}, "doesn't answer like"),
                         ({"url": "http://8.8.8.8"}, "Use https://"), ({"url": "ftp://nas"}, "Check the address"),
                         ({"url": base + "/junk", "kind": "transmission"}, "doesn't answer like")):
        plugin.config = config
        await plugin.configure()
        await again(plugin)
        assert said in words(plugin), (config, plugin.status())
        assert host.state["torrents"]["connected"] is False and host.state["torrents_list"] == []
    waits = []
    for n in range(1, 7):
        plugin.failures = n
        waits.append(plugin._pace())
    assert waits == sorted(waits) and waits[-1] == 60, "it asks less and less often"


async def main():
    check_values()
    qbit, tr = FakeQb(), FakeTr()

    async def moved(_):
        raise web.HTTPFound("http://192.168.1.99/steal")

    async def junk(_):
        return web.Response(text="<html>hello</html>", content_type="text/html")

    app = web.Application()
    app.router.add_route("*", "/api/v2/{path:.+}", qbit.api)
    app.router.add_post("/transmission/rpc", tr.rpc)
    app.router.add_get("/transmission/rpc", tr.rpc)
    app.router.add_route("*", "/moved/{path:.+}", moved)
    app.router.add_route("*", "/junk/{path:.+}", junk)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    host = Host()
    await check_qbittorrent(base, qbit, host, old=False)
    await check_qbittorrent(base, qbit, host, old=True)
    await check_transmission(base, tr, host)
    qbit.__init__()
    await check_routes(base, port, host)
    await check_trouble(base, host)
    await host.http.close()
    await runner.cleanup()


asyncio.run(main())
print("torrents: ok")

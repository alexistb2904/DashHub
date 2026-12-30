import asyncio
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import aiohttp
from aiohttp import web
from aiohttp.test_utils import make_mocked_request

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("grafana_plugin", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
grafana = importlib.util.module_from_spec(spec)
sys.modules["grafana_plugin"] = grafana
spec.loader.exec_module(grafana)
query, shape = grafana.query, grafana.shape

TOKEN = "glsa_fake_service_account_token_0001"
PROM = {"type": "prometheus", "uid": "prom"}


def frame(ref, *fields):
    return {"schema": {"refId": ref, "fields": [{"name": n, "type": k, "labels": labels} for n, k, labels, _ in fields]}, "data": {"values": [v for *_, v in fields]}}


def results(**frames):
    return {ref: {"frames": f} for ref, f in frames.items()}


def entry(*values, many=True, **more):
    return {"name": "x", "values": list(values), "many": many, "options": [], "all": "", **more}


def test_query():
    now = 1_800_000_000
    assert query.span("now-6h", "now", now) == ((now - 21600) * 1000, now * 1000)
    assert query.span("1700000000000", "1700000060000", now) == (1700000000000, 1700000060000)
    start, stop = query.span("now-1d/d", "now-1d/d", now)
    assert 82800 <= (stop - start) / 1000 <= 90000 and stop <= now * 1000
    for bad in (("now", "now-1h"), ("yesterday", "now")):
        try:
            query.span(*bad, now)
        except ValueError:
            continue
        raise AssertionError(bad)
    assert query.shifted({"timeFrom": "1h", "timeShift": "1d"}, 0, 0, now) == ((now - 3600 - 86400) * 1000, (now - 86400) * 1000)
    assert query.step(0, 21_600_000, 240) == 120_000 and query.step(0, 60_000, 240, "30s") == 30_000

    fill = query.fill
    assert fill('up{job=~"$x"}', {"x": entry("a.b", "c")}, "prometheus") == 'up{job=~"(a\\\\.b|c)"}'
    assert fill('up{job="$x"}', {"x": entry("a.b", many=False)}, "prometheus") == 'up{job="a.b"}'
    assert fill('up{job=~"$x"}', {"x": entry(query.ALL)}, "prometheus") == 'up{job=~".*"}'
    assert fill("${x:regex}", {"x": entry(query.ALL, all=".+")}, "prometheus") == ".+"
    assert fill("where s in ($x)", {"x": entry("O'Hara", "b")}, "grafana-postgresql-datasource") == "where s in ('O''Hara','b')"
    assert fill("where s = '$x'", {"x": entry("a' or '1'='1", many=False)}, "mysql") == "where s = 'a'' or ''1''=''1'"
    assert fill("[[x]] ${x:csv} $__interval $other", {"x": entry("a", "b")}, "graphite") == "{a,b} a,b $__interval $other"
    assert fill("/^$x$/", {"x": entry("web.lan")}, "influxdb") == "/^web\\.lan$/"
    assert fill("on $x", {"x": entry("a", "b")}, "title") == "on a + b"
    assert query.filtered(["disk-1", "net-2", "disk-3"], "/disk-(\\d)/") == ["1", "3"]
    assert query.written({"type": "custom", "query": "one, Two : 2"}) == ["one", "2"]
    sources = [{"uid": "u1", "name": "Main", "type": "prometheus", "default": True}, {"uid": "u2", "name": "Logs", "type": "loki", "default": False}]
    assert query.source(None, sources, {})["uid"] == "u1" and query.source("Logs", sources, {})["uid"] == "u2"
    assert query.source({"type": "loki", "uid": "${ds}"}, sources, {"ds": entry("u2", many=False)})["uid"] == "u2"


def test_shapes():
    times = [1000, 2000, 3000]
    panel = {"type": "timeseries", "targets": [{"refId": "A"}], "fieldConfig": {"defaults": {"unit": "percent", "custom": {"stacking": {"mode": "normal"}}}, "overrides": [
        {"matcher": {"id": "byName", "options": "b"}, "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": "dark-red"}}, {"id": "displayName", "value": "Bee"}]},
        {"matcher": {"id": "byName", "options": "c"}, "properties": [{"id": "custom.hideFrom", "value": {"viz": True}}]}]}}
    v = shape.view(panel, results(A=[frame("A", ("time", "time", {}, times), ("Value", "number", {"host": h, "job": "j"}, n)) for h, n in (("a", [1, 2, None]), ("b", [10, 20, 30]), ("c", [0, 0, 0]))]), 3000)
    assert [s["name"] for s in v["series"]] == ["a", "Bee"] and v["series"][1]["color"] == "#C4162A", v
    assert v["series"][1]["v"] == [11, 22, 30] and v["series"][1]["base"] == [1, 2, 0] and v["times"] == [times]

    steps = {"mode": "absolute", "steps": [{"color": "green", "value": None}, {"color": "red", "value": 80}]}
    v = shape.view({"type": "stat", "targets": [{}], "options": {"reduceOptions": {"calcs": ["mean"]}}, "fieldConfig": {"defaults": {"thresholds": steps, "mappings": [
        {"type": "range", "options": {"from": 0, "to": 10, "result": {"text": "Low"}}}]}}}, results(A=[frame("A", ("time", "time", {}, times), ("x", "number", {}, [80, 90, 100]), ("y", "number", {}, [1, 2, 3]))]), 3000)
    assert [(i["value"], i["color"], i.get("text")) for i in v["items"]] == [(90, "#F2495C", None), (2, "#73BF69", "Low")], v
    assert shape.paint("url(javascript:1)") is None and shape.paint("red;background:url(x)") is None and shape.paint("rgba(1, 2, 3, 0.5)")

    up = [frame("A", ("Time", "time", {}, [1]), ("Value", "number", {"job": j}, [1])) for j in ("web", "db")]
    took = [frame("B", ("Time", "time", {}, [1]), ("Value", "number", {"job": j}, [n])) for j, n in (("web", 0.5), ("db", 0.1))]
    v = shape.view({"type": "table", "source": PROM, "targets": [{"refId": r, "format": "table"} for r in "AB"], "transformations": [
        {"id": "merge"}, {"id": "organize", "options": {"excludeByName": {"Time": True}, "renameByName": {"Value #B": "Took"}}}, {"id": "groupBy"}, {"id": "limit", "disabled": True}],
        "options": {"sortBy": [{"displayName": "Took", "desc": True}]}}, results(A=up, B=took), 1)
    assert [c["name"] for c in v["columns"]] == ["job", "Value #A", "Took"] and v["rows"] == [["web", 1, 0.5], ["db", 1, 0.1]] and v["skipped"] == ["groupBy"], v

    buckets = [frame("A", ("Time", "time", {}, [1, 2]), ("Value", "number", {"le": le}, n)) for le, n in (("+Inf", [9, 9]), ("0.1", [2, 3]), ("1", [5, 9]))]
    v = shape.view({"type": "heatmap", "source": PROM, "targets": [{"refId": "A", "format": "heatmap"}]}, results(A=buckets), 2)
    assert [(b["name"], b["v"]) for b in v["bands"]] == [("0.1", [2, 3]), ("1", [3, 6]), ("+Inf", [4, 0])], v

    v = shape.view({"type": "state-timeline", "targets": [{}]}, results(A=[frame("A", ("time", "time", {}, times), ("door", "string", {}, ["open", "open", "shut"]))]), 5000)
    assert [(p["from"], p["to"], p["value"]) for p in v["lanes"][0]["parts"]] == [(1000, 3000, "open"), (3000, 5000, "shut")]
    v = shape.view({"type": "logs", "targets": [{}]}, results(A=[frame("A", ("labels", "other", {}, [{"level": "ERROR"}, {}]), ("Time", "time", {}, [1, 2]), ("Line", "string", {}, ["boom", "fine"]))]), 5)
    assert [(x["text"], x["level"]) for x in v["lines"]] == [("fine", ""), ("boom", "error")]
    v = shape.view({"type": "barchart", "targets": [{}]}, results(A=[frame("A", ("day", "string", {}, ["Mon", "Tue"]), ("in", "number", {}, [3, 8]))]), 5)
    assert v["labels"] == ["Mon", "Tue"] and v["series"][0]["v"] == [3, 8]
    hide = {"defaults": {"custom": {"hideFrom": {"viz": True}}}}
    assert shape.view({"type": "timeseries", "targets": [{}], "fieldConfig": hide}, results(A=[frame("A", ("time", "time", {}, times), ("v", "number", {}, [1, 2, 3]))]), 5)["empty"]
    pods = [frame("A", ("time", "time", {}, [n, n + 1]), ("Value", "number", {"pod": str(n)}, [1, 2])) for n in range(1500)]
    v = shape.view({"type": "timeseries", "targets": [{}]}, results(A=pods), 5)
    assert len(v["series"]) == len(v["times"]) == shape.MAX_SERIES and v["more"] == 1500 - shape.MAX_SERIES
    for kind in shape.KINDS.keys() - {"text", "alertlist"}:
        assert shape.view({"type": kind, "targets": [{}]}, {}, 1)["empty"], kind
    big = list(range(5000))
    v = shape.view({"type": "timeseries", "targets": [{}]}, results(A=[frame("A", ("time", "time", {}, big), ("v", "number", {}, big))]), 5000)
    assert len(v["times"][0]) == len(v["series"][0]["v"]) <= shape.MAX_POINTS and v["series"][0]["v"][-1] == 4999


BOARD = {"title": "Home", "time": {"from": "now-1h", "to": "now"}, "templating": {"list": [
    {"name": "ds", "type": "datasource", "query": "prometheus", "current": {}},
    {"name": "job", "type": "query", "datasource": {"type": "prometheus", "uid": "$ds"}, "query": {"query": "label_values(up, job)"}, "multi": True, "includeAll": True, "current": {}}]},
    "panels": [
        {"id": 1, "type": "timeseries", "title": "Up $job", "gridPos": {"x": 0, "y": 0, "w": 12, "h": 8}, "datasource": {"type": "prometheus", "uid": "${ds}"},
         "targets": [{"refId": "A", "expr": 'up{job=~"$job"}'}, {"refId": "B", "expr": "x", "hide": True}]},
        {"id": 2, "type": "text", "title": "Note", "gridPos": {"x": 12, "y": 0, "w": 12, "h": 8}, "options": {"content": "Hi $job<script>alert(1)</script>"}},
        {"id": 3, "type": "row", "title": "More", "collapsed": True, "gridPos": {"x": 0, "y": 8, "w": 24, "h": 1}, "panels": [
            {"id": 4, "gridPos": {"x": 0, "y": 9, "w": 6, "h": 4}, "libraryPanel": {"uid": "lib1"}}]}]}


RULES = [{"uid": "r1", "name": "Router", "state": "inactive", "health": "ok"}, {"uid": "r2", "name": "Disk", "state": "firing", "health": "ok", "alerts": [{"activeAt": "2026-12-23T00:00:00Z"}]},
         {"uid": "r3", "name": "Backup", "state": "inactive", "health": "nodata"}, {"name": "Broken", "state": "inactive", "health": "error"},
         {"uid": "r5", "name": "Old", "state": "inactive", "isPaused": True}, {"uid": "r6", "name": "sum:cpu", "type": "recording"}]


class FakeGrafana:
    def __init__(self):
        self.asked, self.alerts, self.boards, self.written, self.viewer = [], [], 0, [], False

    def app(self):
        app = web.Application(middlewares=[self.check])
        app.router.add_get("/api/search", lambda r: web.json_response([{"uid": "home", "title": "Home", "folderTitle": "Lab"}]))
        app.router.add_get("/api/frontend/settings", lambda r: web.json_response({"datasources": {"Prom": {"uid": "prom", "type": "prometheus", "isDefault": True}}}))
        app.router.add_get("/api/dashboards/uid/{uid}", self.board)
        app.router.add_get("/api/library-elements/lib1", lambda r: web.json_response({"result": {"model": {"id": 99, "type": "stat", "title": "Shared", "targets": []}}}))
        app.router.add_get("/api/datasources/uid/prom/resources/api/v1/label/job/values", self.labels)
        app.router.add_get("/api/alertmanager/grafana/api/v2/alerts", lambda r: web.json_response(self.alerts))
        app.router.add_get("/api/prometheus/grafana/api/v1/rules", lambda r: web.json_response({"data": {"groups": [{"name": "g", "file": "Lab", "rules": RULES}]}}))
        app.router.add_post("/api/annotations", self.write)
        app.router.add_post("/api/alertmanager/grafana/api/v2/silences", self.write)
        app.router.add_post("/api/ds/query", self.query)
        return app

    @web.middleware
    async def check(self, req, handler):
        if req.headers.get("Authorization") != f"Bearer {TOKEN}":
            raise web.HTTPUnauthorized()
        return await handler(req)

    async def board(self, req):
        self.boards += 1
        if req.match_info["uid"] == "moved":
            raise web.HTTPFound("http://example.com/")
        if req.match_info["uid"] != "home":
            raise web.HTTPNotFound()
        return web.json_response({"dashboard": BOARD})

    async def labels(self, req):
        assert req.query["match[]"] == "up"
        return web.json_response({"data": ["node", "web"]})

    async def write(self, req):
        if self.viewer:
            raise web.HTTPForbidden()
        self.written.append((req.path, await req.json()))
        return web.json_response({"id": 1})

    async def query(self, req):
        body = await req.json()
        self.asked.append(body)
        if "bad" in body["queries"][0]["expr"]:
            return web.json_response({"results": {"A": {"error": "parse error", "status": 400}}}, status=400)
        return web.json_response({"results": results(A=[frame("A", ("Time", "time", {}, [1, 2]), ("Value", "number", {"job": "node"}, [1, 1]))])})


class Host:
    def __init__(self):
        self.state, self.data, self.http, self.deck, self.notes = {}, Path(os.environ["DASHHUB_DATA"]), aiohttp.ClientSession(), {"pages": []}, []

    def set_state(self, key, value):
        self.state[key] = json.loads(json.dumps(value))

    def notify(self, app, title, body, *_, **more):
        self.notes.append((title, body, more["open"]))

    def kick(self, *_):
        pass


async def test_plugin():
    fake = FakeGrafana()
    runner = web.AppRunner(fake.app())
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    host = Host()
    plugin = grafana.Grafana(host, HERE)
    await plugin.start()
    await plugin.poll()
    assert plugin.status()[2] == "url"
    plugin.config = {"url": f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}/", "token": "a_wrong_token"}
    await plugin.poll()
    assert plugin.status()[2] == "token" and "refused" in plugin.status()[1]

    async def get(name, text="", role="admin"):
        req = make_mocked_request("GET", f"/p/grafana/{name}?{text}")
        req["role"] = req["see"] = role
        return json.loads((await next(h for _, n, h in plugin.routes() if n == name)(req)).body)

    async def refused(*args):
        try:
            await get(*args)
        except web.HTTPForbidden:
            return
        raise AssertionError(args)

    plugin.config.update(token=TOKEN, notify=True)
    await plugin.configure()
    fake.alerts = [{"fingerprint": "f1", "labels": {"alertname": "Disk"}, "annotations": {"summary": "93 %"}, "startsAt": "2026-12-22T23:59:40.123Z"}]
    await plugin.poll()
    assert plugin.status() is None and host.state["grafana"]["firing"] == 1 and not host.notes, "alerts already firing at the start stay quiet"
    fake.alerts = fake.alerts + [{"fingerprint": "f2", "labels": {"alertname": "DatasourceNoData", "rulename": "Router"}, "startsAt": "bad"}]
    await plugin.poll()
    await plugin.poll()
    assert host.notes == [("Router", "", {"plugin": "grafana", "params": {"alerts": True}})], host.notes

    assert await get("dashboards") == [{"value": "home", "label": "Home", "icon": "chart", "group": "Lab"}]
    assert [p["value"] for p in await get("panels", "dashboard=home")] == ["1", "2", "4"]
    assert [v["value"] for v in await get("variables", "dashboard=home")] == ["ds=prom", "job=$__all", "job=node", "job=web"]
    board = await get("dashboard", "dashboard=home")
    assert [(s["title"], s["closed"], [(p["id"], p["title"], p["kind"], p["y"]) for p in s["panels"]]) for s in board["sections"]] == [
        ("", False, [(1, "Up All", "lines", 0), (2, "Note", "text", 0)]), ("More", True, [(4, "Shared", "stat", 0)])], board

    views = await asyncio.gather(*(get("panel", "dashboard=home&panel=1&vars=job%3Dnode&vars=job%3Dweb") for _ in range(5)))
    assert views[0]["series"][0]["v"] == [1, 1] and views[0]["title"] == "Up node + web" and len(fake.asked) == 1, "one question for five screens"
    asked = fake.asked[0]
    assert [q["expr"] for q in asked["queries"]] == ['up{job=~"(node|web)"}'] and asked["queries"][0]["datasource"]["uid"] == "prom"
    assert int(asked["to"]) - int(asked["from"]) == 3600_000
    await get("panel", "dashboard=home&panel=1&range=now-15m")
    assert int(fake.asked[-1]["to"]) - int(fake.asked[-1]["from"]) == 900_000 and fake.asked[-1]["queries"][0]["expr"] == 'up{job=~"(node|web)"}'
    drawn = {show: (await get("panel", f"dashboard=home&panel=1&show={show}"))["kind"] for show in ("", *grafana.SHOWN, "nothing")}
    assert drawn == {"": "lines", **{k: k for k in grafana.SHOWN}, "nothing": "lines"}, drawn
    assert (await get("panel", "dashboard=home&panel=2"))["text"] == "Hi All" and fake.boards == 1
    assert "no longer" in (await get("panel", "dashboard=home&panel=77"))["error"] and "no longer" in (await get("panel", "dashboard=gone&panel=1"))["error"]
    assert "no longer" in (await get("dashboard", "dashboard=..%2F..%2Fadmin"))["error"]
    assert "redirects" in (await get("dashboard", "dashboard=moved"))["error"]

    host.deck = {"pages": [{"id": "p", "widgets": [{"id": "w", "type": "grafana.panel", "dashboard": "home", "panel": "1", "vars": [{"value": "job=node", "label": "node"}]}]}]}
    assert (await get("panel", "dashboard=home&panel=1&vars=job%3Dnode", "view"))["series"]
    for args in (("dashboards", "", "view"), ("panels", "dashboard=home", "view"), ("variables", "dashboard=home", "view"), ("dashboard", "dashboard=home&vars=job%3Dnode", "view"),
                 ("panel", "dashboard=home&panel=2&vars=job%3Dnode", "view"), ("panel", "dashboard=home&panel=1&vars=job%3Dother", "view"),
                 ("panel", "dashboard=home&panel=1&vars=job%3Dnode&show=table", "view")):
        await refused(*args)

    hostile = entry('x"} or secret{a="')["values"][0]
    await get("panel", f"dashboard=home&panel=1&vars={grafana.quote('job=' + hostile)}")
    assert not any("secret" in q["expr"] for a in fake.asked for q in a["queries"]), "a screen can't write its own query"

    assert plugin.redact("grafana", host.state["grafana"])["alerts"]
    host.deck = {"pages": []}
    assert plugin.redact("grafana", host.state["grafana"])["alerts"] == [] and plugin.redact("grafana", host.state["grafana"])["firing"] == 2

    value = {"id": "v", "type": "grafana.value", "dashboard": "home", "panel": "1", "reading": "node", "vars": [{"value": "job=node"}]}
    rules = {"id": "r", "type": "grafana.rules", "rules": [{"value": "r1", "label": "Router"}, "r2"]}
    assert [r["value"] for r in await get("readings", "dashboard=home&panel=1")] and await get("readings", "dashboard=home&panel=2") == []
    name = (await get("readings", "dashboard=home&panel=1"))[0]["value"]
    found = await get("value", f"dashboard=home&panel=1&reading={grafana.quote(name)}")
    assert found["item"]["value"] == 1 and found["item"]["trend"] == [1, 1] and found["title"] == "Up All"
    assert (await get("value", "dashboard=home&panel=1&reading=gone"))["item"] is None, "a value that is gone isn't replaced by another one"
    assert [(r["name"], r["state"]) for r in (await get("rules"))["rules"]] == [("Disk", "firing"), ("Broken", "error"), ("Backup", "nodata"), ("Router", "ok"), ("Old", "paused")]
    assert [r["id"] for r in (await get("rules", "rules=r1&rules=r2"))["rules"]] == ["r2", "r1"] and len(await get("rulelist")) == 5
    await refused("rules", "", "view")
    host.deck = {"pages": [{"id": "p", "widgets": [value, rules]}]}
    assert (await get("rules", "rules=r2&rules=r1", "view"))["rules"] and (await get("value", "dashboard=home&panel=1&vars=job%3Dnode", "view"))["item"]
    for args in (("rules", "", "view"), ("rules", "rules=r1", "view"), ("rulelist", "", "view"), ("readings", "dashboard=home&panel=1&vars=job%3Dnode", "view"), ("value", "dashboard=home&panel=2", "view")):
        await refused(*args)
    value["reading"] = name
    assert plugin.stream_deck(value, 1, 1)["faces"][0]["text"] == "…" and not plugin.keys
    await plugin.poll()
    assert plugin.stream_deck(value, 1, 1)["faces"][0]["text"] == "1" and plugin.stream_deck(value, 2, 1)["body"]["series"] == [[1, 1]]
    face = plugin.stream_deck(rules, 3, 1)["faces"]
    assert [f["text"] for f in face] == ["1/2", "Disk", "Router"] and face[0]["fill"]
    said = lambda v, unit="": grafana.spoken({"value": v, "unit": unit})
    assert [said(42.51, "percent"), said(0.5, "percentunit"), said(3 * 1024 ** 3, "bytes"), said(1500, "Bps"), said(21.4, "celsius"), said(90, "s"), said(None)] == ["42.5 %", "50 %", "3 GB", "1.5 kB/s", "21.4 °C", "1:30", "–"]
    host.deck = {"pages": []}

    plugin.config.update(dashboard1="home", panel1="1", name1="CPU load", dashboard2="home", panel2="2")
    await plugin.check()
    said = host.state["grafana"]
    assert said["values"] == {"cpu_load": 1, "note": None}, said["values"]
    assert said["rule"] == {"disk": "firing", "broken": "error", "backup": "nodata", "router": "ok", "old": "paused"} and (said["rules_ok"], said["rules_total"], said["rules_failing"]) == (1, 5, 2)
    assert "rule" not in plugin.redact("grafana", said) and "values" not in plugin.redact("grafana", said)
    host.usage = SimpleNamespace(editing=lambda: False, words=frozenset())
    asks = len(fake.asked)
    await plugin.check()
    assert len(fake.asked) == asks, "values nothing reads cost no query"
    del host.usage
    await plugin.annotate(dashboard="home", text="Deployed")
    await plugin.silence(rule="r2", minutes="30")
    path, body = fake.written[1]
    assert fake.written[0][1]["text"] == "Deployed" and body["matchers"][0]["value"] == "r2"
    length = grafana.datetime.fromisoformat(body["endsAt"]) - grafana.datetime.fromisoformat(body["startsAt"])
    assert length.total_seconds() == 1800
    fake.viewer = True
    try:
        await plugin.silence(rule="r2")
        raise AssertionError("a Viewer token can't silence")
    except RuntimeError as e:
        assert "Editor" in str(e)
    address, firing = plugin.config["url"], host.state["grafana"]["firing"]
    plugin.config["url"] = "http://127.0.0.1:9"
    await plugin.poll()
    assert not host.state["grafana"]["connected"] and host.state["grafana"]["firing"] == firing, "an unreachable Grafana doesn't read as solved alerts"
    plugin.config["url"] = address
    await plugin.poll()

    BOARD["panels"][0]["repeat"] = BOARD["panels"][2]["repeat"] = "job"
    plugin.kept.clear()
    board = await get("dashboard", "dashboard=home")
    assert [[(p["id"], p["title"], p["x"], p["w"]) for p in s["panels"]] for s in board["sections"]] == [
        [("1~job=node", "Up node", 0, 12), ("1~job=web", "Up web", 12, 12), (2, "Note", 12, 12)], [("4~job=node", "Shared", 0, 6)], [("4~job=web", "Shared", 0, 6)]], board
    assert [p["value"] for p in await get("panels", "dashboard=home")] == ["1~job=node", "1~job=web", "2", "4~job=node", "4~job=web"]
    assert (await get("panel", "dashboard=home&panel=1~job%3Dweb"))["title"] == "Up web" and fake.asked[-1]["queries"][0]["expr"] == 'up{job=~"web"}'
    assert "no longer" in (await get("panel", "dashboard=home&panel=1~job%3Dother"))["error"]
    lots = [{"id": 1, "repeat": "x", "gridPos": {"y": 0, "w": 24, "h": 5}}, {"id": 2, "gridPos": {"y": 5, "w": 24, "h": 3}}]
    assert [(p["x"], p["y"], p["w"]) for p in grafana.sections(lots, {"x": entry(*"abcde")})[0]["panels"]] == [(0, 0, 6), (6, 0, 6), (12, 0, 6), (18, 0, 6), (0, 5, 6), (0, 10, 24)]

    BOARD["panels"][0]["targets"][0]["expr"] = "bad"
    plugin.kept.clear()
    assert "parse error" in (await get("panel", "dashboard=home&panel=1~job%3Dweb"))["error"]
    face = plugin.stream_deck({"type": "grafana.alerts"}, 2, 1)["faces"]
    assert len(face) == 2 and plugin.stream_deck({"type": "grafana.panel"}, 1, 1) is None
    assert grafana.server_url("http://8.8.8.8:3000") == "" and grafana.server_url("https://me.grafana.net/") == "https://me.grafana.net"

    plugin.kept.clear()
    grafana.KEEP["board"], answer = -1, asyncio.Event()
    slow = asyncio.ensure_future(plugin._once("board", ("slow",), answer.wait))
    await plugin._once("board", ("quick",), lambda: asyncio.sleep(0))
    await asyncio.sleep(0.1)
    assert list(plugin.kept) == [("board", "slow")], "an expired answer is freed without a new question, one on its way is not"
    answer.set()
    await slow
    await asyncio.sleep(0.1)
    assert not plugin.kept
    await plugin.stop()
    await host.http.close()
    await runner.cleanup()


test_query()
test_shapes()
asyncio.run(test_plugin())
print("grafana: ok")

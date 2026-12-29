import asyncio
import importlib.util
import json
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = str(Path(tempfile.mkdtemp()).resolve())
spec = importlib.util.spec_from_file_location("nas_plugin", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
nas = importlib.util.module_from_spec(spec)
sys.modules["nas_plugin"] = nas
spec.loader.exec_module(nas)
nas.MDNS = False
common, synology, truenas, unraid = nas.common, nas.synology, nas.truenas, nas.unraid

PASSWORD, KEY, SID = "correct-horse-battery-0042", "7-abcdefghijklmnop0123456789", "session-id-of-the-fake-dsm-00"
TB = 10 ** 12


class Host:
    def __init__(self):
        self.state, self.data, self.plugins, self.sent, self.banners = {}, Path(os.environ["DASHHUB_DATA"]), {}, 0, []
        self.http = aiohttp.ClientSession()

    def set_state(self, key, value):
        value = json.loads(json.dumps(value))
        if self.state.get(key) != value:
            self.state[key] = value
            self.sent += 1

    def notify(self, app, title, body="", sticky=False, **more):
        self.banners.append((title, more.get("kind"), sticky))

    def kick(self, *_):
        pass


class Dsm:
    def __init__(self, disks=4, volumes=1):
        self.calls, self.sids, self.logins, self.outs = [], set(), 0, 0
        self.answer, self.temp, self.status, self.fail_load, self.wide = None, 40, "normal", False, disks
        self.volumes = volumes

    async def handle(self, req):
        body = await req.post()
        assert PASSWORD not in req.path_qs and SID not in req.path_qs, "a secret in the URL ends in the logs of the NAS"
        api, method = req.query["api"], req.query["method"]
        self.calls.append((api, method))
        if api == "SYNO.API.Info":
            return self.ok({a: {"path": "entry.cgi", "minVersion": 1, "maxVersion": 7} for a in body["query"].split(",")})
        if api == "SYNO.API.Auth" and method == "login":
            if self.answer:
                return self.no(self.answer)
            if body["passwd"] != PASSWORD:
                return self.no(400)
            self.logins += 1
            self.sids.add(sid := f"{SID}{self.logins}")
            return self.ok({"sid": sid, "synotoken": "token-of-the-fake-dsm"})
        if body.get("_sid") not in self.sids:
            return self.no(119)
        assert body.get("SynoToken") == "token-of-the-fake-dsm"
        if method == "logout":
            self.sids.discard(body["_sid"])
            self.outs += 1
            return self.ok(None)
        if api == "SYNO.DSM.Info":
            return self.ok({"model": "DS920+", "serial": "SERIALNUMBER01", "temperature": 41, "temperature_warn": False, "uptime": 86400, "version_string": "DSM 7.2.2-72806"})
        if api == "SYNO.Core.System.Utilization":
            if self.fail_load:
                return self.no(1055)
            return self.ok({"cpu": {"user_load": 4, "system_load": 2, "other_load": 3}, "memory": {"real_usage": 24},
                            "network": [{"device": "total", "rx": 1095490, "tx": 45097}, {"device": "eth0", "rx": 1095490, "tx": 45097}]})
        if api == "SYNO.Storage.CGI.Storage":
            return self.ok({
                "disks": [{"id": f"sd{i}", "name": f"Drive {i}", "vendor": "WDC     ", "model": "WD80EFAX-68KNBN0        ", "diskType": "SATA", "isSsd": False, "size_total": "8001563222016",
                           "temp": self.temp if i == 1 else 38, "status": "normal", "smart_status": "normal", "overview_status": "normal", "exceed_bad_sector_thr": False,
                           "below_remain_life_thr": False, "used_by": "reuse_1", "serial": "SERIALNUMBER01"} for i in range(1, self.wide + 1)],
                "storagePools": [{"id": "reuse_1", "device_type": "shr_with_2_disk_protect", "status": self.status, "progress": {"percent": "-1", "step": "none"}}],
                "volumes": [{"id": f"volume_{i}", "num_id": i, "pool_path": "reuse_1", "status": "normal", "progress": {"percent": "-1"},
                             "size": {"total": str(40 * TB), "used": str(20 * TB)}} for i in range(1, self.volumes + 1)]})
        if api == "SYNO.Core.System":
            return self.ok(None)
        return self.no(102)

    def ok(self, data):
        return web.json_response({"success": True, "data": data}, content_type="text/plain")

    def no(self, code):
        return web.json_response({"success": False, "error": {"code": code}}, content_type="text/plain")


class Middleware:
    def __init__(self):
        self.calls, self.open, self.rights, self.scan, self.status = [], 0, True, None, "ONLINE"

    async def handle(self, req):
        ws = web.WebSocketResponse()
        await ws.prepare(req)
        self.open += 1
        signed = False
        try:
            async for msg in ws:
                ask = msg.json()
                method, params = ask["method"], ask["params"]
                self.calls.append(method)
                out = {"jsonrpc": "2.0", "id": ask["id"]}
                if method == "auth.login_ex":
                    signed = params[0] == {"mechanism": "API_KEY_PLAIN", "username": "dashhub", "api_key": KEY, "login_options": {"user_info": False}}
                    out["result"] = {"response_type": "SUCCESS" if signed else "AUTH_ERR"}
                elif not signed:
                    out["error"] = {"code": -32001, "message": "Method call error", "data": {"error": 13, "reason": "Not authenticated"}}
                elif method in ("system.reboot", "system.shutdown") and not self.rights:
                    out["error"] = {"code": -32001, "message": "Method call error", "data": {"error": 13, "errname": "EACCES", "reason": "Not authorized"}}
                elif method == "app.query":
                    out["error"] = {"code": -32001, "message": "Method call error", "data": {"error": 14, "reason": "No pool for the apps"}}
                else:
                    out["result"] = self.answer(method, params)
                await ws.send_json(out)
                if method == "core.subscribe":
                    await ws.send_json({"jsonrpc": "2.0", "method": "collection_update", "params": {"msg": "added", "collection": params[0], "fields": {
                        "cpu": {"cpu": {"usage": 17.4, "temp": 52.0}, "cpu0": {"usage": 30, "temp": 52}}, "disks": {},
                        "interfaces": {"enp3s0": {"received_bytes_rate": 5e6, "sent_bytes_rate": 1234567}, "br0": {"received_bytes_rate": 5e6, "sent_bytes_rate": 1e6}},
                        "memory": {"physical_memory_total": 1000, "physical_memory_available": 200, "arc_size": 300}}}})
        finally:
            self.open -= 1
        return ws

    def answer(self, method, params):
        leaf = lambda name, errors=0, status="ONLINE": {"type": "DISK", "disk": name, "status": status, "children": [], "stats": {"read_errors": errors, "write_errors": 0, "checksum_errors": 0}}
        return {
            "system.info": {"hostname": "vault", "version": "25.10.1", "uptime_seconds": 7200.5, "system_product": "MINI-3.0-X", "system_serial": "SERIALNUMBER01"},
            "pool.query": [{"name": "tank", "status": self.status, "healthy": self.status == "ONLINE", "warning": False, "size": 30 * TB, "allocated": 10 * TB, "scan": self.scan,
                            "topology": {"data": [{"type": "RAIDZ1", "children": [leaf("sda"), leaf("sdb", 4), leaf("sdc", status="FAULTED")]}], "cache": [], "log": []}}],
            "pool.dataset.query": [{"id": "tank", "used": {"parsed": 5 * TB}, "available": {"parsed": 15 * TB}}],
            "alert.list": [{"level": "CRITICAL", "dismissed": False, "formatted": "Pool <b>tank</b> state is DEGRADED", "text": "Pool %s"},
                           {"level": "WARNING", "dismissed": False, "formatted": "The UPS is on <i>battery</i> &amp; low", "text": ""},
                           {"level": "INFO", "dismissed": False, "formatted": "New update"}, {"level": "CRITICAL", "dismissed": True, "formatted": "Old one"}],
            "disk.query": [{"name": n, "model": "HGST", "size": 10 * TB, "type": "SSD" if n == "sdb" else "HDD", "pool": "tank"} for n in ("sda", "sdb", "sdc")] + [{"name": "nvme0n1", "model": None, "size": None, "type": "SSD", "pool": None}],
            "disk.temperatures": {"sda": 35, "sdb": 60, "sdc": None},
            "core.subscribe": "subscription", "system.reboot": 42, "system.shutdown": 43,
        }[method]


class Graph:
    def __init__(self):
        self.queries, self.forbid = [], False

    async def handle(self, req):
        query = (await req.json())["query"]
        self.queries.append(query)
        if req.headers.get("x-api-key") != KEY:
            return web.json_response({"errors": [{"message": "API key validation failed", "extensions": {"code": "UNAUTHENTICATED"}}], "data": None})
        if self.forbid:
            return web.json_response({"errors": [{"message": "Forbidden resource", "path": ["array"], "extensions": {"code": "FORBIDDEN"}}], "data": None})
        if "network" in query:
            return web.json_response({"errors": [{"message": 'Cannot query field "network" on type "Metrics".', "extensions": {"code": "GRAPHQL_VALIDATION_FAILED"}}]}, status=400)
        if "packages" in query:
            return web.json_response({"errors": [{"message": "no sensor", "path": ["heat", "cpu", "packages"]}], "data": None})
        if "load" in query:
            return web.json_response({"data": {"load": {"cpu": {"percentTotal": 7.62}, "memory": {"percentTotal": 55.1}}}})
        drive = lambda name, **more: {"name": name, "device": "sdb", "size": "7814026532", "status": "DISK_OK", "rotational": True, "temp": 33, "numErrors": 0, "fsSize": None, "fsUsed": None, "transport": "ata", **more}
        return web.json_response({"data": {
            "system": {"os": {"hostname": "Tower", "uptime": (datetime.now(timezone.utc) - timedelta(hours=5)).isoformat().replace("+00:00", "Z")}}, "version": {"versions": {"core": {"unraid": "7.2.0"}}},
            "array": {"state": "STARTED", "capacity": {"kilobytes": {"used": "6000000000", "total": "8000000000"}}, "parityCheckStatus": {"status": "RUNNING", "progress": 12},
                      "parities": [drive("parity")], "disks": [drive("disk1", temp=None), drive("disk2", status="DISK_DSBL"), drive("disk3", status="DISK_NP")],
                      "caches": [drive("cache", rotational=False, transport="nvme", fsSize="1000000000", fsUsed="250000000", temp=58), drive("cache2", rotational=False, status="DISK_NP_MISSING")]},
            "docker": None, "notes": {"warningsAndAlerts": [{"title": "Array", "subject": "Warning [TOWER] - disk2 is disabled", "importance": "ALERT"}, {"title": "Plugins", "subject": "An update is out", "importance": "WARNING"}]}}})


def tls():
    if not shutil.which("openssl"):
        return None
    folder = Path(tempfile.mkdtemp()).resolve()
    cert, key = folder / "cert.pem", folder / "key.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=nas.lan", "-keyout", str(key), "-out", str(cert)], check=True, capture_output=True)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, key)
    return ctx


async def serve(route, handle, ctx=None):
    app = web.Application()
    app.router.add_route("*", route, handle)
    runner = web.AppRunner(app, shutdown_timeout=0.2)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0, ssl_context=ctx)
    await site.start()
    return runner, f"http{'s' if ctx else ''}://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"


async def fails(call, words):
    try:
        await call
    except RuntimeError as e:
        assert words in str(e), str(e)
    else:
        raise AssertionError("no error")


async def made(host, config):
    plugin = nas.Nas(host, HERE)
    host.plugins["nas"] = plugin
    plugin.config = config
    await plugin.start()
    return plugin


def again(plugin):
    for u in plugin.units:
        u.slow_at = u.retry_at = 0
    return plugin.poll()


def test_common():
    client = lambda brand, host: nas.BRANDS[brand](None, host, "u", "s", False)
    assert client("synology", "192.168.1.20").url == "https://192.168.1.20:5001"
    assert client("synology", "192.168.1.20:5000").url == "http://192.168.1.20:5000"
    assert client("synology", "https://nas.example.com/").url == "https://nas.example.com"
    assert client("truenas", "truenas.local").url == "https://truenas.local"
    assert client("unraid", "tower:8080").url == "http://tower:8080"
    assert client("unraid", "[fd00::2]").url == "http://[fd00::2]"
    assert client("unraid", "8.8.8.8").missing() == "insecure"
    assert client("synology", "http://mynas.synology.me:5000").missing() == client("synology", "mynas.synology.me:5000").missing() == "insecure"
    assert not any(client("synology", h).missing() for h in ("http://100.101.102.103:5000", "http://nas:5000", "http://nas.local:5000", "http://nas.tail1234.ts.net:5000", "https://mynas.synology.me"))
    assert [p["widget"].get("confirm") for p in nas.Nas.presets] == [None, "tap", "tap"], "a ready-made power button asks first"
    assert client("truenas", "http://192.168.1.4").missing() == "https"
    assert client("synology", "https://u:p@nas").missing() == client("synology", "ftp://nas").missing() == client("synology", "nas:port").missing() == client("synology", "").missing() == "address"
    assert [common.near(n) for n in (12, 1095490, 1099999, None)] == [0, 1000000, 1000000, None]
    assert common.traffic([("lo", 9e9, 9e9), ("eth0", 1e6, 2e6), ("br0", 1e6, 2e6), ("veth12", 5e6, 0)]) == (1000000, 2000000)
    assert common.volume("a", "a", "7", 0, "ok")["pct"] is None
    data = {"volumes": [common.volume("v", "v", "ok", 88.5, 100)], "disks": [common.disk("d", "", "hdd", 1, 53, "ok"), common.disk("s", "", "ssd", 1, 69, "ok")], "alerts": []}
    assert common.judge(data, 55, 90) == []
    assert [a["kind"] for a in common.judge(data, 55, 90, {("full", "v"), ("hot", "d")})] == ["full", "hot"], "a banner does not come back for one degree"
    assert [synology.volume_state(s) for s in ("normal", "degrade", "crashed", "data_scrubbing", "attention")] == ["ok", "degraded", "failed", "working", "check"]


async def test_synology(host):
    dsm = Dsm()
    runner, url = await serve("/webapi/{path:.*}", dsm.handle)
    p = await made(host, {})
    await p.poll()
    assert "Choose the brand" in p.status() and host.state["nas"]["count"] == 0
    p.config = {"n1_type": "synology", "n1_host": url, "n1_user": "dashhub"}
    await p.configure()
    assert "enter the password" in p.status()
    p.config["n1_password"] = "wrong-password-000"
    await p.configure()
    await p.poll()
    tries = len(dsm.calls)
    await p.poll()
    assert "refused the account" in p.status() and len(dsm.calls) == tries, "a refused password is not tried again by itself"
    for code, words in ((403, "2-step"), (407, "blocked this PC"), (402, "may not sign in")):
        dsm.answer = code
        await p.configure()
        await p.poll()
        assert words in p.status(), p.status()
    dsm.answer = None

    p.config["n1_password"] = PASSWORD
    await p.configure()
    await p.poll()
    assert p.status() is None, p.status()
    row, kept = host.state["nas"]["list"][0], host.state["nas_storage"]["1"]
    assert (row["cpu"], row["mem"], row["down"], row["up"], row["temp"], row["pct"]) == (9, 24, 1000000, 45000, 41, 50), row
    assert row["name"] == "DS920+" and row["health"] == "ok" and host.state["nas"]["ok"] is True
    assert kept["volumes"][0]["detail"] == "SHR-2" and kept["disks"][0] == {"name": "Drive 1", "model": "WDC WD80EFAX-68KNBN0", "kind": "hdd", "size": 8001563222016, "temp": 40, "state": "ok", "volume": "Volume 1"}
    assert "SERIALNUMBER01" not in json.dumps(host.state) and PASSWORD not in json.dumps(host.state)

    sent, calls = host.sent, len(dsm.calls)
    await p.poll()
    assert host.sent == sent and len(dsm.calls) - calls == 1, "one request between two looks at the disks, and nothing sent when nothing moved"

    dsm.sids.clear()
    await p.poll()
    assert dsm.logins == 2 and p.status() is None, "an ended session is opened again"

    dsm.temp, dsm.status = 57, "degrade"
    await again(p)
    assert host.banners == [("DS920+: Volume 1 is degraded", "error", True), ("DS920+: Drive 1 is at 57 °C", "attention", False)], host.banners
    dsm.temp = 53
    await again(p)
    assert len(host.banners) == 2 and host.state["nas"]["list"][0]["health"] == "bad" and host.state["nas"]["trouble"] == 1
    await p.stop()
    assert not dsm.sids and dsm.outs == 1, "stop() logs out"

    p = await made(host, p.config)
    await p.poll()
    assert len(host.banners) == 2, "a problem already announced is not announced again after a restart"
    dsm.temp, dsm.status = 40, "normal"
    await again(p)
    dsm.temp = 60
    await again(p)
    assert len(host.banners) == 3, "it is announced again once it came back"

    dsm.fail_load = True
    await p.poll()
    assert host.state["nas"]["list"][0]["cpu"] == 9 and p.status() is None
    dsm.fail_load = False

    route = json.loads((await p._units_route(SimpleNamespace(query={"all": "1"}))).text)
    assert [r["value"] for r in route] == ["", "1"] and route[1]["label"] == "DS920+"
    try:
        await p._found_route({"role": "view"})
        raise AssertionError("a view-only screen looks for devices")
    except web.HTTPForbidden:
        pass

    await p.power("ds920+", "restart")
    await p.power("", "shutdown")
    assert [c for c in dsm.calls if c[0] == "SYNO.Core.System"] == [("SYNO.Core.System", "reboot"), ("SYNO.Core.System", "shutdown")]
    await fails(p.power("other", "restart"), "Pick which NAS")
    await fails(p.power("1", "format"), "Pick which NAS")

    dsm.sids.clear()
    p.units[0].client.sid, dsm.answer = "", 400
    tries = len(dsm.calls)
    await fails(p.power("1", "restart"), "refused the account")
    assert len(dsm.calls) == tries + 1 and host.state["nas"]["list"][0]["problem"] == "auth"
    await fails(p.power("1", "restart"), "refused the account")
    assert len(dsm.calls) == tries + 1, "a refused password is not tried again by a button"
    dsm.answer = None
    await p.configure()
    await p.poll()
    assert p.status() is None, p.status()

    face = p.stream_deck({"type": "nas.overview"}, 2, 2)["faces"]
    assert face[0]["text"] == "50 %" and len(face) == 4
    assert len(p.stream_deck({"type": "nas.disks", "unit": "1"}, 3, 1)["faces"]) == 3 and p.stream_deck({"type": "nas.volumes"}, 1, 1)["faces"][0]["foot"] == "Volume 1"
    assert p.stream_deck({"type": "nas.volumes", "unit": "gone"}, 1, 1)["faces"][0]["off"]

    await runner.cleanup()
    await p.poll()
    assert host.state["nas"]["list"][0]["online"] is True, "one lost answer is not an outage"
    await p.poll()
    row = host.state["nas"]["list"][0]
    assert row["online"] is False and row["problem"] == "going_shutdown" and row["cpu"] is None and p.status() is None, row
    waits = []
    for _ in range(6):
        p.units[0].going, p.units[0].retry_at = None, 0
        await p.poll()
        waits.append(p.units[0].wait)
    assert waits[-1] == nas.LAST_WAIT and "isn't answering" in p.status(), waits
    await p.stop()
    assert p.resting is None


async def test_truenas(host, ctx):
    box = Middleware()
    runner, url = await serve("/api/current", box.handle, ctx)
    host.banners.clear()
    config = {"n1_type": "truenas", "n1_host": url, "n1_user": "dashhub", "n1_key": KEY}
    p = await made(host, config)
    await p.poll()
    assert "isn't trusted" in p.status() and box.calls == [], p.status()
    p.config = {**config, "n1_insecure": True, "n1_key": "7-another-key-0000000000000"}
    await p.configure()
    await p.poll()
    assert "refused the account" in p.status() and box.calls == ["auth.login_ex"], p.status()
    p.config = {**config, "n1_insecure": True}
    await p.configure()
    await p.poll()
    assert p.status() is None, p.status()
    row, kept = host.state["nas"]["list"][0], host.state["nas_storage"]["1"]
    assert (row["name"], row["cpu"], row["mem"], row["temp"], row["down"], row["up"]) == ("vault", 17, 50, 52, 5000000, 1200000), row
    tank = kept["volumes"][0]
    assert tank["total"] == 20 * TB and tank["pct"] == 25 and tank["detail"] == "RAIDZ1" and tank["state"] == "ok"
    assert [(d["name"], d["state"], d["temp"], d["kind"]) for d in kept["disks"]] == [("sda", "ok", 35, "hdd"), ("sdb", "check", 60, "ssd"), ("sdc", "failed", None, "hdd"), ("nvme0n1", "ok", None, "nvme")]
    assert [a["kind"] for a in kept["alerts"]] == ["disk_failed", "own", "disk_check", "own"], kept["alerts"]
    assert kept["alerts"][3]["text"] == "The UPS is on battery & low"

    calls = len(box.calls)
    await p.poll()
    assert len(box.calls) == calls, "the speeds are pushed: nothing is asked between two looks at the disks"
    box.status, box.scan = "DEGRADED", {"function": "RESILVER", "state": "SCANNING", "percentage": 41.7}
    await again(p)
    kept = host.state["nas_storage"]["1"]
    assert kept["volumes"][0]["state"] == "degraded" and kept["volumes"][0]["job"] == "repair" and kept["volumes"][0]["progress"] == 42
    assert box.calls[calls:].count("disk.query") == 0 and "tank" not in json.dumps([a for a in kept["alerts"] if a["kind"] == "own"]), "the pool's own alert is not shown twice"

    await p.power("1", "restart")
    box.rights = False
    await fails(p.power("1", "shutdown"), "Full Admin")
    await p._close_all()
    for _ in range(50):
        if not box.open:
            break
        await asyncio.sleep(0.1)
    assert box.open == 0 and p.units[0].client.ws is None, "nothing stays open when nothing looks"
    await p.poll()
    assert p.status() is None and box.open == 1
    await p.stop()
    await runner.cleanup()


async def test_unraid(host):
    graph = Graph()
    runner, url = await serve("/graphql", graph.handle)
    p = await made(host, {"n1_type": "synology", "n2_type": "unraid", "n2_host": url, "n2_key": "a-wrong-key-000000000", "notify": False})
    await p.poll()
    assert [r["problem"] for r in host.state["nas"]["list"]] == ["address", "auth"], host.state["nas"]
    p.config["n2_key"] = KEY
    await p.configure()
    host.banners.clear()
    await p.poll()
    row, kept = host.state["nas"]["list"][1], host.state["nas_storage"]["2"]
    assert (row["name"], row["cpu"], row["mem"], row["down"], row["base"], row["version"]) == ("Tower", 8, 55, None, 1000, "Unraid 7.2.0"), row
    assert [(v["name"], v["state"], v["pct"], v["job"], v["progress"]) for v in kept["volumes"]] == [("Array", "degraded", 75, "parity", 12), ("cache", "degraded", 25, "", None)], kept["volumes"]
    assert [(d["name"], d["state"], d["kind"]) for d in kept["disks"]] == [("parity", "ok", "hdd"), ("disk1", "ok", "hdd"), ("disk2", "failed", "hdd"), ("cache", "ok", "nvme"), ("cache2", "failed", "ssd")]
    assert [a["text"] for a in kept["alerts"] if a["kind"] == "own"] == ["An update is out"] and host.banners == []
    asked = len(graph.queries)
    await again(p)
    assert len(graph.queries) - asked == 2 and "network" not in graph.queries[-1], "what this Unraid does not know is not asked again"
    await fails(p.power("2", "restart"), "Unraid doesn't let")
    graph.forbid = True
    p.units[1].slow_at = 0
    await p.poll()
    assert "Viewer role" in host_problem(p, 1)

    usage = SimpleNamespace(everything=False, editing=lambda: False, words=frozenset(), types=frozenset(), reads=lambda *a, **k: False)
    host.usage, graph.forbid = usage, False
    await p.configure()
    await p.poll()
    asked = len(graph.queries)
    for _ in range(5):
        await p.poll()
    assert len(graph.queries) == asked, "with nothing on a screen, no request between two half-hour checks"
    del host.usage
    await p.stop()
    await runner.cleanup()


def host_problem(p, n):
    return p._say(p.units[n].problem)


async def test_wrong_place(host):
    async def elsewhere(req):
        raise web.HTTPFound("http://127.0.0.1:9/stolen")

    async def page(req):
        return web.Response(text="<html>a router</html>", content_type="text/html")

    for handle, words in ((elsewhere, "sends to another address"), (page, "not this kind of NAS")):
        runner, url = await serve("/{path:.*}", handle)
        for brand in ("synology", "unraid"):
            p = await made(host, {"n1_type": brand, "n1_host": url, "n1_user": "u", "n1_password": PASSWORD, "n1_key": KEY})
            await p.poll()
            assert words in p.status(), (brand, p.status())
            await p.stop()
        await runner.cleanup()


async def main():
    test_common()
    host = Host()
    await test_synology(host)
    ctx = tls()
    if ctx:
        await test_truenas(host, ctx)
    else:
        print("nas: openssl missing, TrueNAS skipped")
    await test_unraid(host)
    await test_wrong_place(host)
    await host.http.close()


if __name__ == "__main__":
    asyncio.run(main())
    print("nas: ok")

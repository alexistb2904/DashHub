import asyncio
import importlib.util
import json
import os
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("dashhub_ext_printers", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
printers = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = printers
spec.loader.exec_module(printers)
from dashhub.toolkit import mqtt  # noqa: E402
printers.BAMBU_FIRST_WAIT = 0.05

KEY, MOON_KEY, CODE, SERIAL = "octo-app-key-123", "moon-key-456", "12345678", "01P00A123456789"


class FakeMoonraker:
    def __init__(self):
        self.status = {
            "webhooks": {"state": "ready", "state_message": "Printer is ready"},
            "print_stats": {"state": "printing", "filename": "parts/bracket_v2.gcode", "print_duration": 1800.0, "message": "",
                            "info": {"current_layer": 42, "total_layer": None}},
            "virtual_sdcard": {"progress": 0.48},
            "display_status": {"progress": 0.5, "message": None},
            "extruder": {"temperature": 214.96, "target": 215.0},
            "heater_bed": {"temperature": 60.04, "target": 60.0},
        }
        self.meta_asked = []
        self.down = self.broken = False
        self.commands, self.slow = [], 0

    async def query(self, req):
        if req.headers.get("X-Api-Key") != MOON_KEY:
            raise web.HTTPUnauthorized()
        if self.down:
            raise web.HTTPServiceUnavailable()
        if self.broken:
            return web.Response(status=500, text="<html>Internal error</html>")
        assert set(req.query) == set(printers.KLIPPER_OBJECTS), req.query
        return web.json_response({"result": {"eventtime": 1.0, "status": self.status}})

    async def command(self, req):
        assert req.headers.get("X-Api-Key") == MOON_KEY
        what = req.match_info["what"]
        self.commands.append(what)
        await asyncio.sleep(self.slow)
        self.status["print_stats"]["state"] = {"pause": "paused", "resume": "printing", "cancel": "cancelled"}[what]
        return web.json_response({"result": "ok"})

    async def metadata(self, req):
        self.meta_asked.append(req.query["filename"])
        if req.query["filename"] != "parts/bracket_v2.gcode":
            raise web.HTTPNotFound()
        return web.json_response({"result": {"estimated_time": 4000.0, "layer_count": 120, "filename": req.query["filename"]}})


class FakeOctoPrint:
    def __init__(self):
        self.job = {"state": "Printing", "job": {"file": {"name": "benchy.gcode", "display": "Benchy.gcode", "path": "benchy.gcode"}},
                    "progress": {"completion": 25.0, "printTime": 600, "printTimeLeft": 1800}}
        self.connected = True
        self.commands, self.refuse = [], 0

    def check(self, req):
        if req.headers.get("X-Api-Key") != KEY:
            raise web.HTTPForbidden()

    async def api_job(self, req):
        self.check(req)
        return web.json_response(self.job)

    async def command(self, req):
        self.check(req)
        self.commands.append(await req.json())
        return web.Response(status=self.refuse or 204)

    async def api_printer(self, req):
        self.check(req)
        assert req.query.get("exclude") == "sd,history"
        if not self.connected:
            return web.Response(status=409, text="Printer is not operational")
        return web.json_response({"temperature": {"tool0": {"actual": 200.3, "target": 200.0}, "bed": {"actual": 55.0, "target": 55.0}},
                                  "state": {"text": self.job["state"]}})


async def serve(routes, posts=()):
    app = web.Application()
    for path, handler in routes:
        app.router.add_get(path, handler)
    for path, handler in posts:
        app.router.add_post(path, handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    return runner, site._server.sockets[0].getsockname()[1]


class FakeBroker:
    def __init__(self, ssl_ctx):
        self.ssl = ssl_ctx
        self.full = {"print": {"gcode_state": "RUNNING", "mc_percent": 30, "mc_remaining_time": 90, "layer_num": 12, "total_layer_num": 200,
                               "nozzle_temper": 219.8, "nozzle_target_temper": 220, "bed_temper": "65", "bed_target_temper": 65,
                               "subtask_name": "Plate_1", "print_error": 0, "command": "push_status"}}
        self.clients, self.logins, self.pushalls, self.pings, self.subscribed = [], [], 0, 0, []

    async def start(self):
        self.server = await asyncio.start_server(self.handle, "127.0.0.1", 0, ssl=self.ssl)
        return self.server.sockets[0].getsockname()[1]

    async def send(self, message):
        for w in list(self.clients):
            w.write(mqtt.publish_packet(f"device/{SERIAL}/report", json.dumps(message)))
            await w.drain()

    async def drop(self):
        for w in list(self.clients):
            w.close()

    async def handle(self, reader, writer):
        try:
            kind, _, body = await mqtt.read_packet(reader)
            assert kind == mqtt.CONNECT
            assert body[:7] == b"\x00\x04MQTT\x04" and body[7] == 0xC2, body[:8]
            keepalive = struct.unpack("!H", body[8:10])[0]
            fields, rest = [], body[10:]
            while rest:
                n = struct.unpack("!H", rest[:2])[0]
                fields.append(rest[2:2 + n].decode())
                rest = rest[2 + n:]
            client_id, user, password = fields
            self.logins.append((client_id, user, password, keepalive))
            if (user, password) != ("bblp", CODE):
                writer.write(mqtt.packet(mqtt.CONNACK, b"\x00\x05"))
                await writer.drain()
                writer.close()
                return
            writer.write(mqtt.packet(mqtt.CONNACK, b"\x00\x00"))
            self.clients.append(writer)
            while True:
                kind, flags, body = await mqtt.read_packet(reader)
                if kind == mqtt.SUBSCRIBE:
                    packet_id = body[:2]
                    n = struct.unpack("!H", body[2:4])[0]
                    topic = body[4:4 + n].decode()
                    self.subscribed.append(topic)
                    ok = topic == f"device/{SERIAL}/report"
                    writer.write(mqtt.packet(mqtt.SUBACK, packet_id + (b"\x00" if ok else b"\x80")))
                elif kind == mqtt.PUBLISH:
                    topic, payload, _ = mqtt.parse_publish(flags, body)
                    assert topic == f"device/{SERIAL}/request", topic
                    assert json.loads(payload) == {"pushing": {"sequence_id": "0", "command": "pushall"}}
                    self.pushalls += 1
                    # a QoS 1 message, as some firmware sends: the client must answer PUBACK and still read it
                    data = json.dumps(self.full).encode()
                    writer.write(mqtt.packet(mqtt.PUBLISH, mqtt._string(f"device/{SERIAL}/report") + b"\x00\x07" + data, flags=0x2))
                elif kind == mqtt.PINGREQ:
                    self.pings += 1
                    writer.write(mqtt.packet(mqtt.PINGRESP))
                elif kind == mqtt.DISCONNECT:
                    break
                await writer.drain()
        except mqtt.MqttError:
            pass
        finally:
            if writer in self.clients:
                self.clients.remove(writer)
            writer.close()


def server_tls(folder):
    """A self-signed certificate for the fake printer, as a real Bambu printer presents one no system trusts."""
    if not shutil.which("openssl"):
        return None
    key, cert = folder / "key.pem", folder / "cert.pem"
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", key, "-out", cert, "-days", "1",
                    "-subj", f"/CN={SERIAL}"], check=True, capture_output=True)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, key)
    return ctx


class Host:
    def __init__(self, http):
        self.state, self.data, self.http, self.banners = {}, Path(os.environ["DASHHUB_DATA"]), http, []

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass

    def notify(self, app, title, body="", sticky=False, **more):
        self.banners.append((title, body, more.get("kind")))


async def until(check, seconds=5):
    for _ in range(int(seconds * 50)):
        if check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("timed out")


def closed_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_pure():
    assert mqtt._length(0) == b"\x00" and mqtt._length(127) == b"\x7f" and mqtt._length(128) == b"\x80\x01"
    assert mqtt._length(16384) == b"\x80\x80\x01"
    assert mqtt.connect_packet("id", "u", "p", 30)[0] == 0x10
    assert printers.split_host("192.168.1.5", 7125) == ("192.168.1.5", 7125)
    assert printers.split_host("printer.lan:8080", 80) == ("printer.lan", 8080)
    assert printers.split_host("[fd00::2]:9000", 80) == ("fd00::2", 9000)
    assert printers.base_url("192.168.1.5", "klipper") == "http://192.168.1.5:7125"
    assert printers.base_url("octopi.local", "octoprint") == "http://octopi.local:80"
    assert printers.base_url("https://octo.example/", "octoprint") == "https://octo.example"
    assert printers.base_url("fd00::2", "klipper") == "http://[fd00::2]:7125"
    assert printers.is_local("192.168.1.5") and printers.is_local("10.0.0.2") and printers.is_local("127.0.0.1")
    assert printers.is_local("fe80::1%eth0") and printers.is_local("fd12::1")
    assert not printers.is_local("8.8.8.8") and not printers.is_local("2001:4860::8888") and not printers.is_local("nope")
    assert printers.file_name("a/b/Benchy.GCODE") == "Benchy" and printers.file_name("Plate_1.gcode.3mf") == "Plate_1"
    assert printers.file_name("") is None and printers.num("45") == 45 and printers.num(True) is None and printers.num(float("nan")) is None

    done = printers.klipper_job({"print_stats": {"state": "complete", "filename": "x.gcode", "print_duration": 99.6},
                                 "virtual_sdcard": {"progress": 1.0}})
    assert done["state"] == "finished" and done["progress"] == 1 and done["file"] == "x" and done["remaining"] is None and done["elapsed"] == 100
    down = printers.klipper_job({"webhooks": {"state": "shutdown", "state_message": "MCU 'mcu' shutdown: Timer too close"},
                                 "print_stats": {"state": "printing"}})
    assert down["state"] == "error" and down["message"].startswith("MCU")
    idle = printers.klipper_job({"print_stats": {"state": "standby", "filename": ""}, "extruder": {"temperature": 22.04, "target": 0}})
    assert idle["state"] == "idle" and idle["file"] is None and idle["nozzle"] == 22.0
    # Pace alone without metadata: 1000 s for 25 %, so 3000 s left.
    pace = printers.klipper_job({"print_stats": {"state": "printing", "print_duration": 1000}, "display_status": {"progress": 0.25}})
    assert pace["remaining"] == 3000

    assert printers.octoprint_state("Printing from SD", 10, True) == "printing"
    assert printers.octoprint_state("Operational", 100, True) == "finished"
    assert printers.octoprint_state("Operational", 100, False) == "idle"
    assert printers.octoprint_state("Cancelling", 40, True) == "idle"
    assert printers.octoprint_state("Offline after error", None, True) == "error"
    assert printers.octoprint_state("Offline", None, False) is None

    r = printers.BambuReport()
    assert not r.merge({"info": {}}, 0) and not r.merge([], 0)
    r.merge({"print": {"gcode_state": "IDLE", "nozzle_temper": 25}}, 0)
    r.merge({"print": {"gcode_state": "RUNNING", "mc_percent": 10, "mc_remaining_time": 60, "subtask_name": "Cube"}}, 1000)
    r.merge({"print": {"mc_percent": 11}}, 1060)
    job = r.job(1060)
    assert job["state"] == "printing" and job["progress"] == 0.11 and job["remaining"] == 3540 and job["file"] == "Cube"
    assert job["nozzle"] == 25 and job["elapsed"] == 60
    r.merge({"print": {"gcode_state": "PAUSE"}}, 1120)
    assert r.job(1500)["remaining"] == 3480 and r.job(1500)["state"] == "paused"
    r.merge({"print": {"gcode_state": "RUNNING"}}, 2000)
    assert r.job(2060)["remaining"] == 3420
    r.merge({"print": {"gcode_state": "FAILED", "print_error": printers.BAMBU_CANCELLED}}, 2100)
    assert r.job(2100)["state"] == "idle"
    r.merge({"print": {"gcode_state": "FAILED", "print_error": 0x07008011}}, 2200)
    assert r.job(2200)["state"] == "error" and r.job(2200)["message"] == "07008011"
    h2 = printers.BambuReport()
    h2.merge({"print": {"device": {"extruder": {"state": 0x10, "info": [{"id": 0, "temp": (200 << 16) | 25}, {"id": 1, "temp": (250 << 16) | 248}]},
                                   "bed": {"info": {"temp": (90 << 16) | 88}}}}}, 0)
    assert (h2.nozzle, h2.nozzle_target, h2.bed, h2.bed_target) == (248, 250, 88, 90)


async def test_mqtt_client(tls):
    broker = FakeBroker(tls)
    port = await broker.start()
    got, states = [], []
    client = None

    async def connected():
        await client.publish(f"device/{SERIAL}/request", json.dumps({"pushing": {"sequence_id": "0", "command": "pushall"}}))

    client = mqtt.MqttClient("127.0.0.1", port, client_id="test", username="bblp", password=CODE,
                             ssl=printers.insecure_tls() if tls else None, keepalive=1, topics=[f"device/{SERIAL}/report"],
                             on_message=lambda topic, payload: got.append((topic, json.loads(payload))),
                             on_connect=connected, on_state=lambda up, kind: states.append((up, kind)), first_wait=0.05)
    task = asyncio.create_task(client.run())
    await until(lambda: got)
    assert got[0] == (f"device/{SERIAL}/report", broker.full) and broker.pushalls == 1 and states[0] == (True, None)
    await until(lambda: broker.pings >= 2)  # keepalive 1 s: a PINGREQ every 0.75 s
    await broker.drop()
    await until(lambda: broker.pushalls == 2 and client.connected)
    assert (False, "closed") in states and client.attempts == 2
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    await until(lambda: not broker.clients)
    assert not client.connected

    bad = mqtt.MqttClient("127.0.0.1", port, client_id="bad", username="bblp", password="00000000",
                          ssl=printers.insecure_tls() if tls else None, first_wait=10)
    task = asyncio.create_task(bad.run())
    await until(lambda: bad.error == "auth")
    task.cancel()
    wrong = mqtt.MqttClient("127.0.0.1", port, client_id="w", username="bblp", password=CODE, topics=["device/NOPE/report"],
                            ssl=printers.insecure_tls() if tls else None, first_wait=10)
    task2 = asyncio.create_task(wrong.run())
    await until(lambda: wrong.error == "subscribe")
    task2.cancel()
    gone = mqtt.MqttClient("127.0.0.1", closed_port(), client_id="g", first_wait=10)
    task3 = asyncio.create_task(gone.run())
    await until(lambda: gone.error == "refused")
    task3.cancel()
    await asyncio.gather(task, task2, task3, return_exceptions=True)
    broker.server.close()


async def test_plugin(tls):
    moon, octo, broker = FakeMoonraker(), FakeOctoPrint(), FakeBroker(tls)
    moon_runner, moon_port = await serve([("/printer/objects/query", moon.query), ("/server/files/metadata", moon.metadata)])
    octo_runner, octo_port = await serve([("/api/job", octo.api_job), ("/api/printer", octo.api_printer)])
    mqtt_port = await broker.start()
    if not tls:
        printers.insecure_tls = lambda: None
    host = Host(aiohttp.ClientSession())
    plugin = printers.Printers(host, HERE)
    plugin.config = {"notify": True,
                     "p1_type": "klipper", "p1_name": "Voron", "p1_host": f"127.0.0.1:{moon_port}", "p1_secret": MOON_KEY,
                     "p2_type": "octoprint", "p2_name": "", "p2_host": f"http://127.0.0.1:{octo_port}", "p2_secret": KEY,
                     "p3_type": "bambu", "p3_name": "P1S", "p3_host": f"127.0.0.1:{mqtt_port}", "p3_serial": SERIAL.lower(), "p3_secret": CODE}
    await plugin.start()
    state = lambda: host.state["printers"]  # noqa: E731

    async def poll():
        out = await plugin.poll()
        host.set_state("printers", out)
        return out

    row = lambda n: state()["list"][n]  # noqa: E731
    assert state()["count"] == 3 and state()["printing"] == 0

    await until(lambda: state()["list"][2]["online"] and state()["list"][2]["progress"] is not None)
    assert broker.logins[0][1:] == ("bblp", CODE, 30) and broker.logins[0][0].startswith("dashhub-")
    bambu = row(2)
    assert bambu["state"] == "printing" and bambu["progress"] == 0.3 and bambu["layer"] == 12 and bambu["layers"] == 200
    assert bambu["file"] == "Plate_1" and bambu["bed"] == 65 and bambu["nozzle"] == 219.8 and 5390 <= bambu["remaining"] <= 5400
    assert bambu["eta"] - time.time() > 5300 and bambu["name"] == "P1S" and bambu["type"] == "bambu"

    started = time.time()
    out = await poll()
    klipper, octoprint = out["list"][0], out["list"][1]
    assert klipper == {**klipper, "name": "Voron", "type": "klipper", "online": True, "problem": None, "state": "printing", "progress": 0.5,
                       "file": "bracket_v2", "elapsed": 1800, "layer": 42, "layers": 120, "nozzle": 215.0, "nozzle_target": 215.0,
                       "bed": 60.0, "bed_target": 60.0}, klipper
    # Slicer: 4000 - 1800 = 2200 s; pace: 1800 s for half, so 1800 s; blended half and half.
    assert klipper["remaining"] == 2000 and abs(klipper["eta"] - (started + 2000)) <= 2
    assert moon.meta_asked == ["parts/bracket_v2.gcode"]
    assert octoprint["name"] == "Printer 2" and octoprint["state"] == "printing" and octoprint["progress"] == 0.25
    assert octoprint["remaining"] == 1800 and octoprint["file"] == "Benchy" and octoprint["nozzle"] == 200.3 and octoprint["layer"] is None
    assert out["printing"] == 3 and out["any_printing"] is True and out["online"] == 3
    assert plugin.status() is None and host.banners == []
    await poll()
    assert moon.meta_asked == ["parts/bracket_v2.gcode"]

    dumped = json.dumps(host.state)
    for secret in (KEY, MOON_KEY, CODE, SERIAL, SERIAL.lower(), "127.0.0.1", str(moon_port), str(mqtt_port)):
        assert secret not in dumped, secret

    await broker.send({"print": {"mc_percent": 31, "command": "push_status"}})
    await until(lambda: row(2)["progress"] == 0.31)
    assert row(2)["layer"] == 12 and row(2)["file"] == "Plate_1" and row(2)["bed"] == 65

    moon.status["print_stats"]["state"] = "complete"
    moon.status["display_status"]["progress"] = 1.0
    await poll()
    await poll()
    assert host.banners == [("Voron finished printing", "bracket_v2", "done")], host.banners
    assert state()["printing"] == 2 and row(0)["state"] == "finished" and row(0)["eta"] is None

    octo.job["state"] = "Error"
    octo.job["error"] = "Thermal runaway"
    await poll()
    assert host.banners[-1] == ("Printer 2 stopped with an error", "Benchy", "error") and row(1)["message"] == "Thermal runaway"

    await broker.send({"print": {"gcode_state": "FINISH", "mc_percent": 100, "mc_remaining_time": 0}})
    await until(lambda: len(host.banners) == 3)
    assert host.banners[-1] == ("P1S finished printing", "Plate_1", "done") and row(2)["progress"] == 1
    await broker.send({"print": {"gcode_state": "FINISH", "nozzle_temper": 100}})
    await asyncio.sleep(0.7)
    assert len(host.banners) == 3 and state()["printing"] == 0 and state()["any_printing"] is False

    moon.status["print_stats"]["state"] = "printing"
    await poll()
    moon.down = True
    await poll()
    assert row(0)["online"] is True and row(0)["state"] == "error", (row(0), host.banners)
    assert host.banners[-1] == ("Voron stopped with an error", "", "error")
    moon.down = False

    await poll()
    count = len(host.banners)
    moon.broken = True
    await poll()
    assert row(0)["online"] is False and row(0)["problem"] == "not_moonraker" and row(0)["state"] == "printing"
    moon.status["print_stats"]["state"] = "complete"
    moon.broken = False
    await poll()
    assert len(host.banners) == count + 1 and host.banners[-1][0] == "Voron finished printing"
    moon.status["print_stats"]["state"] = "printing"
    await poll()
    plugin.config["p1_host"] = f"127.0.0.1:{closed_port()}"
    await plugin.configure()
    assert plugin.printers[0].seen is None
    await poll()
    assert row(0)["online"] is False and row(0)["problem"] == "unreachable"
    assert plugin.status() == "Voron: isn't answering. Check that it's on and that the address is right."
    plugin.config["p1_host"] = f"127.0.0.1:{moon_port}"
    await plugin.configure()

    plugin.config["notify"] = False
    octo.job["state"] = "Printing"
    await poll()
    octo.job["state"] = "Operational"
    octo.job["progress"]["completion"] = 100.0
    count = len(host.banners)
    await poll()
    assert row(1)["state"] == "finished" and len(host.banners) == count

    octo.connected = False
    octo.job["state"] = "Offline"
    await poll()
    assert row(1)["online"] is False and row(1)["problem"] == "no_printer" and "Connect" in plugin.status()
    octo.connected = True
    plugin.config["p2_secret"] = "wrong"
    await plugin.configure()
    await poll()
    assert row(1)["problem"] == "auth" and "API key was refused" in plugin.status()
    task = plugin.printers[2].task
    plugin.config["p3_name"] = "Bambu"
    await plugin.configure()
    assert plugin.printers[2].task is task and row(2)["name"] == "Bambu"

    logins = len(broker.logins)
    plugin.config["p3_secret"] = "87654321"
    await plugin.configure()
    await until(lambda: row(2)["problem"] == "code")
    assert task.cancelled() or task.done()
    assert len(broker.logins) > logins and not row(2)["online"]
    plugin.config.update(p3_host="8.8.8.8", p3_secret=CODE)
    await plugin.configure()
    await until(lambda: row(2)["problem"] == "not_local")
    plugin.config["p2_secret"] = KEY
    octo.job["state"] = "Operational"
    await plugin.configure()
    await poll()
    assert plugin.status() == "Bambu: this address isn't on your local network. Enter the printer's local IP address.", plugin.status()

    plugin.config.update(p1_type="", p2_type="", p3_host=f"127.0.0.1:{mqtt_port}", p3_serial="")
    await plugin.configure()
    assert plugin.status() == "Bambu: enter its serial number in the settings."
    plugin.config.update(p3_type="")
    await plugin.configure()
    assert state()["count"] == 0 and "Pick a printer type" in plugin.status()

    plugin.config.update(p3_type="bambu", p3_serial=SERIAL, p3_secret=CODE)
    await plugin.configure()
    await until(lambda: row(0)["online"])
    await plugin.stop()
    await until(lambda: not broker.clients)
    assert all(p.task is None for p in plugin.printers)

    await host.http.close()
    await moon_runner.cleanup()
    await octo_runner.cleanup()
    broker.server.close()


async def test_commands():
    moon, octo = FakeMoonraker(), FakeOctoPrint()
    moon_runner, moon_port = await serve([("/printer/objects/query", moon.query), ("/server/files/metadata", moon.metadata)],
                                         [("/printer/print/{what}", moon.command)])
    octo_runner, octo_port = await serve([("/api/job", octo.api_job), ("/api/printer", octo.api_printer)], [("/api/job", octo.command)])
    host = Host(aiohttp.ClientSession())
    plugin = printers.Printers(host, HERE)
    plugin.config = {"p1_type": "klipper", "p1_name": "Voron", "p1_host": f"127.0.0.1:{moon_port}", "p1_secret": MOON_KEY,
                     "p2_type": "octoprint", "p2_host": f"127.0.0.1:{octo_port}", "p2_secret": KEY, "p3_type": "bambu"}
    await plugin.start()

    async def fails(said, **params):
        try:
            await plugin.job(**params)
        except RuntimeError as e:
            assert said in str(e), e
            return
        raise AssertionError(f"{params} went through")

    def keys(*states, wide=4, **more):
        host.state["printers"] = {"list": [{"slot": n + 1, "name": "P", "type": "klipper", "online": True, "progress": 0.5, "state": s, **more} for n, s in enumerate(states)]}
        return [(f["t"], f.get("confirm"), f["do"][0]["what"] if f.get("do") else None) for f in plugin.stream_deck({}, wide, 1)["faces"]]

    assert keys("printing") == [("ring", None, None), ("icon", "pause", "pause"), ("icon", "stop", "cancel")]
    assert keys("paused") == [("ring", None, None), ("icon", "play", "resume"), ("icon", "stop", "cancel")]
    assert keys("paused", wide=1) == [("ring", "play", "resume")]
    assert keys("printing", "idle") == [("ring", "pause", "pause"), ("ring", None, None)]
    assert keys("printing", type="bambu") == keys("finished") == [("ring", None, None)]

    listed = json.loads((await plugin._controllable_route(None)).body)
    assert [(p["value"], p["label"]) for p in listed] == [("1", "Voron"), ("2", "Printer 2")]
    await fails("Pick a", what="pause")
    await fails("Pick a", printer="3", what="pause")
    await fails("Pick a", printer="1", what="emergency_stop")
    await fails("isn't paused", printer="1", what="resume")
    assert moon.commands == []
    await plugin.job("1", "pause")
    await fails("isn't printing", printer="1", what="pause")
    await plugin.job("voron", "resume")
    await plugin.job("1", "cancel")
    await fails("isn't printing", printer="1", what="cancel")
    assert moon.commands == ["pause", "resume", "cancel"]

    moon.status["print_stats"]["state"] = "printing"
    normal, printers.COMMAND_TIMEOUT = printers.COMMAND_TIMEOUT, aiohttp.ClientTimeout(total=None, sock_read=0.1)
    moon.slow = 0.5
    await plugin.job("1", "pause")
    printers.COMMAND_TIMEOUT = normal
    assert moon.commands[-1] == "pause"

    await plugin.job("2", "pause")
    octo.job["state"] = "Paused"
    await plugin.job("2", "resume")
    await plugin.job("2", "cancel")
    assert octo.commands == [{"command": "pause", "action": "pause"}, {"command": "pause", "action": "resume"}, {"command": "cancel"}]
    for octo.refuse in (403, 409):
        await fails("refused", printer="2", what="cancel")
    octo.connected = False
    await fails("Connect", printer="2", what="cancel")

    plugin.config.update(p1_type="", p2_host=f"127.0.0.1:{closed_port()}")
    await plugin.configure()
    await fails("isn't answering", what="cancel")
    await plugin.stop()
    await host.http.close()
    await moon_runner.cleanup()
    await octo_runner.cleanup()


async def main():
    test_pure()
    tls = server_tls(Path(tempfile.mkdtemp()))
    await test_mqtt_client(tls)
    await test_plugin(tls)
    await test_commands()


asyncio.run(main())
print("printers: ok")

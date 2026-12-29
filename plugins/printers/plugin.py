"""3D printers: Klipper (Moonraker), OctoPrint and Bambu Lab, read on the local network.

Klipper and OctoPrint are asked over HTTP while a screen is connected. A Bambu Lab printer pushes its reports over
MQTT: one connection per printer stays open from start() to stop(). Klipper and OctoPrint also take pause, resume and
cancel. Bambu Lab stays read only: it takes commands only in developer mode, which cuts the printer from its cloud.
"""

import asyncio
import hashlib
import ipaddress
import json
import math
import socket
import ssl
import time
from urllib.parse import quote, urlsplit

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, button, field, preset

from dashhub.toolkit.mqtt import MqttClient

SLOTS = (1, 2, 3)
LABELS = {1: "printers.printer_1", 2: "printers.printer_2", 3: "printers.printer_3"}
TYPES = [["", "printers.none"], ["klipper", "printers.klipper"], ["octoprint", "printers.octoprint"], ["bambu", "printers.bambu"]]
PORTS = {"klipper": 7125, "octoprint": 80, "bambu": 8883}
HTTP_TYPES = ("klipper", "octoprint")
TIMEOUT = aiohttp.ClientTimeout(total=5)
COMMAND_TIMEOUT = aiohttp.ClientTimeout(total=None, connect=5, sock_connect=5, sock_read=8)
BAMBU_FIRST_WAIT = 5.0  # seconds before the first reconnection; doubles up to a minute
BAMBU_CANCELLED = 50348044  # print_error of a print stopped from the printer or the app: not a failure
META_RETRY = 60
ACTIVE = ("printing", "paused")
COMMANDS = {"pause": ("printing",), "resume": ("paused",), "cancel": ACTIVE}
KLIPPER_OBJECTS = ("webhooks", "print_stats", "virtual_sdcard", "display_status", "extruder", "heater_bed")
KLIPPER_STATES = {"printing": "printing", "paused": "paused", "complete": "finished", "error": "error", "shutdown": "error",
                  "standby": "idle", "cancelled": "idle", "startup": "idle"}
BAMBU_STATES = {"RUNNING": "printing", "PREPARE": "printing", "SLICING": "printing", "PAUSE": "paused",
                "FINISH": "finished", "FAILED": "error", "IDLE": "idle"}
# What status() says for each problem. The widget reads the same keys, as printers.problem_<kind>.
PROBLEMS = {
    "no_address": "printers.problem_no_address", "no_key": "printers.problem_no_key", "no_serial": "printers.problem_no_serial",
    "no_code": "printers.problem_no_code", "auth": "printers.problem_auth", "code": "printers.problem_code",
    "unreachable": "printers.problem_unreachable", "not_moonraker": "printers.problem_not_moonraker",
    "not_octoprint": "printers.problem_not_octoprint", "no_printer": "printers.problem_no_printer",
    "not_local": "printers.problem_not_local", "tls": "printers.problem_tls", "serial": "printers.problem_serial",
}


class BadAnswer(Exception):
    pass


def num(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        try:
            value = float(value)
        except ValueError:
            return None
    if isinstance(value, (int, float)) and math.isfinite(value) and abs(value) < 1e12:
        return value
    return None


def temp(value):
    n = num(value)
    return round(n, 1) if n is not None else None


def whole(value):
    n = num(value)
    return int(n) if n is not None and n >= 0 else None


def obj(d, *path):
    for key in path:
        d = d.get(key) if isinstance(d, dict) else None
    return d if isinstance(d, dict) else {}


def text(value, limit=120):
    if not isinstance(value, str):
        return None
    clean = "".join(ch for ch in value if ch.isprintable()).strip()
    return clean[:limit] or None


def file_name(path):
    name = text(path, 255)
    if not name:
        return None
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    for ext in (".gcode.3mf", ".3mf", ".gcode", ".bgcode"):
        if name.lower().endswith(ext):
            name = name[: -len(ext)]
            break
    return name[:120] or None


def blank():
    return {"state": "idle", "progress": None, "file": None, "elapsed": None, "remaining": None, "layer": None, "layers": None,
            "nozzle": None, "nozzle_target": None, "bed": None, "bed_target": None, "message": None}


def klipper_job(status, meta=None):
    if not isinstance(status, dict):
        raise BadAnswer("no status")
    ps = obj(status, "print_stats")
    hooks = obj(status, "webhooks")
    klippy = text(hooks.get("state"), 16)
    raw = text(ps.get("state"), 16) if klippy in (None, "ready") else klippy
    job = blank()
    job["state"] = KLIPPER_STATES.get(raw or "standby", "idle")
    # display_status follows the slicer's own M73 progress when it sends one; virtual_sdcard is how far the file was read.
    p = num(obj(status, "display_status").get("progress"))
    if p is None:
        p = num(obj(status, "virtual_sdcard").get("progress"))
    p = None if p is None else max(0.0, min(1.0, p))
    elapsed = num(ps.get("print_duration"))
    if job["state"] in ACTIVE:
        # Early on the slicer's estimate knows best, later the printer's real pace does: blend the two by progress.
        total = num((meta or {}).get("estimated_time"))
        slicer = max(0.0, total - elapsed) if total and total > 0 and elapsed is not None else None
        pace = elapsed * (1 - p) / p if p is not None and 0.01 < p < 1 and elapsed else None
        if slicer is not None and pace is not None:
            left = (1 - p) * slicer + p * pace
        else:
            left = slicer if slicer is not None else pace
        job["remaining"] = round(max(0.0, left)) if left is not None else None
    if job["state"] != "idle":
        job["progress"] = round(p, 4) if p is not None else None
        job["file"] = file_name(ps.get("filename"))
        job["elapsed"] = round(elapsed) if elapsed is not None else None
        info = obj(ps, "info")
        job["layer"] = whole(info.get("current_layer"))
        job["layers"] = whole(info.get("total_layer")) or whole((meta or {}).get("layer_count"))
    if job["state"] == "error":
        job["message"] = text(ps.get("message"), 160) or text(hooks.get("state_message"), 160)
    tool, bed = obj(status, "extruder"), obj(status, "heater_bed")
    job.update(nozzle=temp(tool.get("temperature")), nozzle_target=temp(tool.get("target")),
               bed=temp(bed.get("temperature")), bed_target=temp(bed.get("target")))
    return job


def octoprint_state(state, completion, has_file):
    s = (state or "").lower()
    if s.startswith("error") or "after error" in s:
        return "error"
    if s.startswith(("pausing", "paused")):
        return "paused"
    if s.startswith("cancel"):
        return "idle"
    if s.startswith(("printing", "starting", "resuming", "finishing", "sending", "transferring")):
        return "printing"
    if s.startswith(("operational", "ready")):
        return "finished" if has_file and completion is not None and completion >= 100 else "idle"
    return None  # Offline, Opening serial connection, Detecting, Connecting, Closed


def octoprint_job(job, printer):
    if not isinstance(job, dict) or "state" not in job:
        raise BadAnswer("no state")
    progress, file = obj(job, "progress"), obj(job, "job", "file")
    name = file.get("display") or file.get("name") or file.get("path")
    completion = num(progress.get("completion"))
    state = octoprint_state(text(job.get("state"), 64), completion, bool(name))
    if state is None:
        return None
    out = blank()
    out["state"] = state
    elapsed = num(progress.get("printTime"))
    if state in ACTIVE:
        left = num(progress.get("printTimeLeft"))
        if left is None and completion is not None and 1 < completion < 100 and elapsed:
            left = elapsed * (100 - completion) / completion
        out["remaining"] = round(max(0.0, left)) if left is not None else None
    if state != "idle":
        out["progress"] = round(max(0.0, min(100.0, completion)) / 100, 4) if completion is not None else None
        out["file"] = file_name(name)
        out["elapsed"] = round(elapsed) if elapsed is not None else None
    if state == "error":
        out["message"] = text(job.get("error"), 160) or text(job.get("state"), 160)
    temps = obj(printer, "temperature")
    out.update(nozzle=temp(obj(temps, "tool0").get("actual")), nozzle_target=temp(obj(temps, "tool0").get("target")),
               bed=temp(obj(temps, "bed").get("actual")), bed_target=temp(obj(temps, "bed").get("target")))
    return out


class BambuReport:
    """A Bambu printer's state, merged report by report: an A1 or a P1 sends only what changed, so a field a report
    leaves out keeps its last value."""

    def __init__(self):
        self.any = False
        self.status = None
        self.percent = self.layer = self.layers = self.error = None
        self.file = None
        self.remaining = None  # seconds left when it was last counted (at self.at)
        self.at = None
        self.started = None  # when this connection saw the print start, for the time printed
        self.nozzle = self.nozzle_target = self.bed = self.bed_target = None

    def merge(self, message, now):
        p = message.get("print") if isinstance(message, dict) else None
        if not isinstance(p, dict):
            return False
        self.any = True
        status = text(p.get("gcode_state"), 16)
        if status:
            status = status.upper()
            if status != self.status:
                # The countdown runs only while printing: take off the time printed since the last report of the time left.
                if self.remaining is not None:
                    if self.status == "RUNNING" and self.at is not None and now > self.at:
                        self.remaining = max(0.0, self.remaining - (now - self.at))
                    self.at = now
                if BAMBU_STATES.get(status) in ACTIVE and BAMBU_STATES.get(self.status) not in ACTIVE and self.status is not None:
                    self.started = now
                elif BAMBU_STATES.get(status) not in ACTIVE:
                    self.started = None
                self.status = status
        if name := text(p.get("subtask_name")):
            self.file = name
        if (percent := whole(p.get("mc_percent"))) is not None:
            self.percent = min(100, percent)
        if (left := whole(p.get("mc_remaining_time"))) is not None:
            self.remaining, self.at = left * 60.0, now
        if (layer := whole(p.get("layer_num"))) is not None:
            self.layer = layer
        if (layers := whole(p.get("total_layer_num"))) is not None:
            self.layers = layers
        if (error := num(p.get("print_error"))) is not None:
            self.error = int(error)
        for key, attr in (("nozzle_temper", "nozzle"), ("nozzle_target_temper", "nozzle_target"), ("bed_temper", "bed"),
                          ("bed_target_temper", "bed_target")):
            if (value := temp(p.get(key))) is not None:
                setattr(self, attr, value)
        self._device(obj(p, "device"))
        return True

    def _device(self, device):
        # The H2 series sends its temperatures under "device", each packed in one number: the target in the high 16 bits.
        nozzles = obj(device, "extruder").get("info")
        if isinstance(nozzles, list):
            state = num(obj(device, "extruder").get("state"))
            active = (int(state) >> 4) & 0xF if state is not None else 0
            items = [n for n in nozzles if isinstance(n, dict)]
            pick = next((n for n in items if num(n.get("id")) == active), items[0] if items else None)
            if pick and (packed := num(pick.get("temp"))) is not None:
                self.nozzle, self.nozzle_target = float(int(packed) & 0xFFFF), float((int(packed) >> 16) & 0xFFFF)
        if (packed := num(obj(device, "bed", "info").get("temp"))) is not None:
            self.bed, self.bed_target = float(int(packed) & 0xFFFF), float((int(packed) >> 16) & 0xFFFF)

    def job(self, now):
        job = blank()
        state = BAMBU_STATES.get(self.status or "IDLE", "idle")
        if state == "error" and self.error == BAMBU_CANCELLED:
            state = "idle"
        job["state"] = state
        if state in ACTIVE and self.remaining is not None:
            spent = now - self.at if state == "printing" and self.at is not None else 0
            job["remaining"] = round(max(0.0, self.remaining - max(0.0, spent)))
        if state != "idle":
            job.update(progress=self.percent / 100 if self.percent is not None else None, file=file_name(self.file),
                       layer=self.layer, layers=self.layers or None)
            job["elapsed"] = round(now - self.started) if self.started and state in ACTIVE else None
        if state == "error" and self.error:
            job["message"] = f"{self.error:08X}"
        job.update(nozzle=self.nozzle, nozzle_target=self.nozzle_target, bed=self.bed, bed_target=self.bed_target)
        return job


def split_host(host, port):
    """(host, port) from "192.168.1.20", "printer.lan:7125", "[fd00::2]:80" or an http(s) address."""
    host = (host or "").strip().rstrip("/")
    if "://" in host:
        host = urlsplit(host).netloc
    if host.count(":") > 1 and not host.startswith("["):
        return host, port
    try:
        parts = urlsplit(f"http://{host}")
        return parts.hostname or "", parts.port or port
    except ValueError:
        return "", port


def base_url(host, kind):
    typed = (host or "").strip().rstrip("/")
    if typed.lower().startswith(("http://", "https://")):
        return typed
    name, port = split_host(typed, PORTS[kind])
    if not name:
        return ""
    return f"http://{f'[{name}]' if ':' in name else name}:{port}"


def is_local(address):
    try:
        ip = ipaddress.ip_address(address.split("%")[0])
    except ValueError:
        return False
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_private or ip.is_loopback or ip.is_link_local


def insecure_tls():
    """TLS for a Bambu printer: it presents a certificate of its own, made for its serial number and signed by Bambu, that
    no system trusts and that does not match its address. The traffic stays encrypted, but the certificate is not checked,
    which is why DashHub only makes this connection to an address on the local network."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


class Printer:
    def __init__(self, slot, config):
        self.slot = slot
        self.kind = config.get(f"p{slot}_type") or ""
        self.host = (config.get(f"p{slot}_host") or "").strip()
        self.serial = (config.get(f"p{slot}_serial") or "").strip().upper()
        self.secret = (config.get(f"p{slot}_secret") or "").strip()
        self.name = (config.get(f"p{slot}_name") or "").strip()
        self.online = False
        self.problem = None
        self.job = blank()
        self.seen = None
        self.meta_file = self.meta = None
        self.meta_retry = 0
        self.report = BambuReport()
        self.task = self.client = None

    @property
    def signature(self):
        return self.kind, self.host, self.serial, self.secret

    def missing(self):
        if not self.host:
            return "no_address"
        if self.kind == "octoprint" and not self.secret:
            return "no_key"
        if self.kind == "bambu" and not self.serial:
            return "no_serial"
        if self.kind == "bambu" and not self.secret:
            return "no_code"
        return None


class Printers(Plugin):
    id = "printers"
    keywords = ["Bambu Lab", "Klipper", "OctoPrint", "Moonraker"]
    scope = "network"
    name = "printers.name"
    description = "printers.description"
    icon = "layers"
    interval = 10
    opt_in = True
    on_demand = True
    setup_help = "printers.type_help"
    printers = ()
    _flush_handle = None

    def wanted(self):
        return bool(self.config.get("notify", True))

    settings = [
        field("notify", "printers.notify", kind="bool", default=True, help="printers.notify_help"),
        *[f for n in SLOTS for f in (
            field(f"p{n}_type", LABELS[n], kind="select", default="", choices=TYPES,
                  help="printers.type_help" if n == 1 else None, advanced=n > 1),
            field(f"p{n}_name", "printers.printer_name", when=f"p{n}_type", advanced=n > 1, setup=n == 1),
            field(f"p{n}_host", "printers.address", when=f"p{n}_type", help="printers.address_help", advanced=n > 1),
            field(f"p{n}_serial", "printers.serial", when=f"p{n}_type", help="printers.serial_help", advanced=n > 1, setup=n == 1),
            field(f"p{n}_secret", "printers.key", kind="secret", when=f"p{n}_type", help="printers.key_help", advanced=n > 1, setup=n == 1),
        )],
    ]
    widgets = [dict(type="printers.status", may=["printers.job"], needs=["p1_type", "p1_host"], label="printers.all_printers", icon="layers", w=4, h=4, fields=[
        field("printer", "printers.show", kind="select", default="",
              choices=[["", "printers.every_printer"], *[[str(n), LABELS[n]] for n in SLOTS]]),
        field("file", "printers.show_the_file_name", kind="bool", default=True),
        field("temps", "printers.show_the_temperatures", kind="bool", default=True),
        field("expand", "printers.open_details_on_tap", kind="bool", default=True),
    ])]
    presets = [
        preset("printers.one_printer", "layers", "printers.status", w=4, h=2, printer="1"),
        button("printers.pause", "pause", "printers.job", printer="", what="pause"),
        button("printers.resume", "play", "printers.job", printer="", what="resume"),
        button("printers.cancel", "stop", "printers.job", printer="", what="cancel"),
    ]

    stream_deck_support = {"printers.status": "keys"}

    def stream_deck(self, w, wide, high):
        rows = [r for r in (self.host.state.get("printers") or {}).get("list") or [] if not w.get("printer") or str(r["slot"]) == str(w["printer"])]
        if not rows:
            return keyart.away("layers")

        def command(r, what):
            icon = {"pause": "pause", "resume": "play", "cancel": "stop"}[what]
            return {"t": "icon", "icon": icon, "confirm": icon, "do": [{"do": "printers.job", "printer": str(r["slot"]), "what": what}]}

        def commands(r):
            able = r["online"] and r["type"] in HTTP_TYPES
            return [command(r, what) for what, states in COMMANDS.items() if able and r["state"] in states]

        def pressed(r):
            return {**{k: v for f in commands(r)[:1] for k, v in f.items() if k in ("do", "confirm")}, **ring(r)}

        def ring(r):
            kind, n = r["state"] if r["online"] else "offline", r.get("progress")
            shown = kind == "printing" and n is not None
            return {"t": "ring", "ratio": 1 if kind == "finished" else keyart.part(n or 0), "foot": r["name"], "alert": kind == "error", "off": kind in ("offline", "idle"),
                    **({"text": f"{int(n * 100)} %"} if shown else {"icon": {"paused": "pause", "finished": "check", "error": "alert", "offline": "wifi-off"}.get(kind, "layers")})}

        if len(rows) > 1:
            return {"faces": [pressed(r) for r in rows[:wide * high]]}
        r = rows[0]
        left = max(0, r["eta"] - time.time()) if r["state"] == "printing" and r.get("eta") else r.get("remaining")
        temps = [(r.get(k), r.get(f"{k}_target"), icon) for k, icon in (("nozzle", "fire"), ("bed", "thermometer"))] if w.get("temps") is not False else []
        more = ([keyart.big(keyart.fmt(left, "minutes"), icon="timer")] if r["state"] in ACTIVE and left is not None else []) + (
            [keyart.big(f"{r['layer']}/{r['layers']}", icon="layers")] if r.get("layer") is not None and r.get("layers") else []) + [
            keyart.big(f"{round(now)}°", icon=icon, foot=f"/{round(goal)}°" if goal else "") for now, goal, icon in temps if now is not None]
        if wide * high == 1:
            return {"faces": [pressed(r)]}
        return {"faces": [ring(r), *commands(r), *(more if r["online"] else [])][:wide * high]}

    async def start(self):
        self.printers = []
        self._flush_handle = None
        self._setup()
        self.publish(self._state())

    async def stop(self):
        for p in self.printers:
            await self._stop_bambu(p)
        if self._flush_handle:
            self._flush_handle.cancel()
            self._flush_handle = None

    async def configure(self):
        self._setup()
        self.publish(self._state())

    def status(self):
        if not self.printers:
            return self.t("printers.choose_a_printer")
        for p in self.printers:
            if p.problem:
                return self.t("printers.name_problem", name=self._name(p), problem=self.t(PROBLEMS[p.problem]))
        return self.error

    def _name(self, p):
        return p.name or self.t("printers.printer_n", n=p.slot)

    def _setup(self):
        old = {p.slot: p for p in self.printers}
        printers = []
        for n in SLOTS:
            p = Printer(n, self.config)
            if p.kind not in PORTS:
                continue
            was = old.pop(n, None)
            if was and was.signature == p.signature:
                was.name = p.name
                p = was
            else:
                if was:
                    self._drop(was)
                p.problem = p.missing()
                if p.kind == "bambu" and not p.problem:
                    p.task = asyncio.create_task(self._bambu(p))
            printers.append(p)
        for p in old.values():
            self._drop(p)
        self.printers = printers

    def _drop(self, p):
        if p.task:
            p.task.cancel()
            p.task = None

    async def _stop_bambu(self, p):
        task, p.task = p.task, None
        if task:
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001 - it is stopping
                pass

    def _state(self, now=None):
        now = time.time() if now is None else now
        rows = []
        for p in self.printers:
            job = p.report.job(now) if p.kind == "bambu" else p.job
            eta = round(now + job["remaining"]) if job["state"] == "printing" and job["remaining"] is not None else None
            rows.append({"slot": p.slot, "name": self._name(p), "type": p.kind, "online": p.online, "problem": p.problem,
                         **job, "eta": eta})
        printing = sum(1 for r in rows if r["online"] and r["state"] in ACTIVE)
        return {"count": len(rows), "online": sum(1 for r in rows if r["online"]), "printing": printing,
                "any_printing": printing > 0, "list": rows}

    def _track(self, p, job):
        if not p.online:
            return
        state = job["state"]
        if p.seen in ACTIVE and state in ("finished", "error") and self.config.get("notify", True):
            done = state == "finished"
            self.notify(self.t("printers.print_finished" if done else "printers.print_failed", name=self._name(p)),
                        job.get("file") or "", kind="done" if done else "error", sticky=not done)
        p.seen = state

    async def poll(self):
        http = [p for p in self.printers if p.kind in HTTP_TYPES and not p.missing()]
        await asyncio.gather(*(self._read(p) for p in http))
        for p in http:
            self._track(p, p.job)
        return self._state()

    async def _get(self, p, path):
        headers = {"X-Api-Key": p.secret} if p.secret else {}
        async with self.http.get(base_url(p.host, p.kind) + path, headers=headers, timeout=TIMEOUT, allow_redirects=False) as r:
            if r.status in (401, 403):
                raise PermissionError()
            if r.status != 200:
                return r.status, None
            return r.status, await r.json(content_type=None)

    def routes(self):
        return [("GET", "controllable", self._controllable_route)]

    async def _controllable_route(self, _):
        return web.json_response([{"value": str(p.slot), "label": self._name(p), "icon": "layers"} for p in self.printers if p.kind in HTTP_TYPES])

    @action("job", "printers.job", icon="pause", fields=[
        field("printer", "printers.show", kind="remote", url="/p/printers/controllable", custom=True, default="", help="printers.job_help"),
        field("what", "printers.what_to_do", kind="select", default="pause", choices=[[k, f"printers.{k}"] for k in COMMANDS]),
    ])
    async def job(self, printer="", what="pause"):
        wanted = str(printer or "").strip()
        able = [p for p in self.printers if p.kind in HTTP_TYPES]
        found = [p for p in able if wanted == str(p.slot)] or [p for p in able if wanted.lower() == self._name(p).lower()] if wanted else able
        if len(found) != 1 or what not in COMMANDS:
            raise RuntimeError(self.t("printers.pick_a_printer"))
        p = found[0]
        if not p.missing():
            # A macro of Klipper moves the head even when nothing prints, so the state is read again just before.
            await self._read(p)
        if p.problem:
            raise RuntimeError(self.t("printers.name_problem", name=self._name(p), problem=self.t(PROBLEMS[p.problem])))
        if p.job["state"] not in COMMANDS[what]:
            raise RuntimeError(self.t("printers.not_paused" if what == "resume" else "printers.not_printing", name=self._name(p)))
        try:
            await self._command(p, what)
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            raise RuntimeError(self.t("printers.name_problem", name=self._name(p), problem=self.t(PROBLEMS["unreachable"]))) from None
        finally:
            self.refresh()

    async def _command(self, p, what):
        if p.kind == "klipper":
            path, body = f"/printer/print/{what}", None
        else:
            path, body = "/api/job", {"command": "cancel"} if what == "cancel" else {"command": "pause", "action": what}
        headers = {"X-Api-Key": p.secret} if p.secret else {}
        try:
            async with self.http.post(base_url(p.host, p.kind) + path, json=body, headers=headers, timeout=COMMAND_TIMEOUT, allow_redirects=False) as r:
                if r.status not in (200, 204):
                    raise RuntimeError(self.t("printers.refused", name=self._name(p)))
        except aiohttp.SocketTimeoutError:
            pass  # Moonraker answers once the macro is over, which can take minutes: the printer has the command.

    async def _read(self, p):
        try:
            if p.kind == "klipper":
                await self._read_klipper(p)
            else:
                await self._read_octoprint(p)
        except PermissionError:
            p.online, p.problem = False, "auth"
        except (BadAnswer, ValueError, TypeError, KeyError, AttributeError, aiohttp.ContentTypeError):
            p.online, p.problem = False, "not_moonraker" if p.kind == "klipper" else "not_octoprint"
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            p.online, p.problem = False, "unreachable"

    async def _read_klipper(self, p):
        status, body = await self._get(p, "/printer/objects/query?" + "&".join(KLIPPER_OBJECTS))
        if status == 503:
            # Moonraker runs but Klipper itself does not (shut down, restarting): the printer is there, in error.
            p.online, p.problem, p.job = True, None, {**blank(), "state": "error"}
            return
        if status != 200:
            raise BadAnswer(status)
        result = obj(body, "result")
        if "status" not in result:
            raise BadAnswer("no status")
        filename = text(obj(result, "status", "print_stats").get("filename"), 255)
        now = time.time()
        if filename != p.meta_file:
            p.meta_file, p.meta, p.meta_retry = filename, None, now if filename else 0
        if p.meta_retry and now >= p.meta_retry:
            p.meta_retry = await self._klipper_meta(p, filename, now)
        p.job = klipper_job(result["status"], p.meta)
        p.online, p.problem = True, None

    async def _klipper_meta(self, p, filename, now):
        """Reads the slicer's estimate once per file. Answers when to ask again: 0 for never."""
        try:
            status, body = await self._get(p, "/server/files/metadata?filename=" + quote(filename))
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, PermissionError):
            return now + META_RETRY
        found = obj(body, "result") if status == 200 else {}
        p.meta = {k: found.get(k) for k in ("estimated_time", "layer_count")}
        return 0

    async def _read_octoprint(self, p):
        status, job = await self._get(p, "/api/job")
        if status != 200:
            raise BadAnswer(status)
        status, printer = await self._get(p, "/api/printer?exclude=sd,history")
        parsed = octoprint_job(job, printer if status == 200 else None)
        if parsed is None or status == 409:
            p.online, p.problem, p.job = False, "no_printer", blank()
            return
        p.job = parsed
        p.online, p.problem = True, None

    async def _bambu(self, p):
        host, port = split_host(p.host, PORTS["bambu"])
        while True:
            try:
                found = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
            except OSError:
                found = []
            addresses = [a[4][0] for a in found]
            if addresses:
                break
            p.problem = "unreachable"
            self._soon()
            await asyncio.sleep(60)
        if not all(is_local(a) for a in addresses):
            # The certificate can't be checked, so the access code only ever goes to an address on the local network.
            p.problem = "not_local"
            self._soon()
            return
        topic = f"device/{p.serial}"

        async def connected():
            await client.publish(f"{topic}/request", json.dumps({"pushing": {"sequence_id": "0", "command": "pushall"}}))

        def message(name, payload):
            if name != f"{topic}/report":
                return
            try:
                report = json.loads(payload)
            except ValueError:
                return
            if p.report.merge(report, time.time()):
                p.online, p.problem = True, None
                self._soon()

        def changed(up, kind):
            p.online = up
            p.problem = None if up else {"auth": "code", "tls": "tls", "subscribe": "serial"}.get(kind, "unreachable")
            self._soon()

        ident = hashlib.sha256(f"{socket.gethostname()}/{p.serial}".encode()).hexdigest()[:12]
        client = p.client = MqttClient(addresses[0], port, client_id=f"dashhub-{ident}", username="bblp", password=p.secret,
                                       ssl=insecure_tls(), keepalive=30, topics=[f"{topic}/report"], on_message=message,
                                       on_connect=connected, on_state=changed, first_wait=BAMBU_FIRST_WAIT)
        await client.run()

    def _soon(self):
        """Publishes within half a second: a printer can send several reports a second, the screens need one."""
        if self._flush_handle is None:
            self._flush_handle = asyncio.get_running_loop().call_later(0.5, self._flush)

    def _flush(self):
        self._flush_handle = None
        now = time.time()
        for p in self.printers:
            if p.kind == "bambu":
                self._track(p, p.report.job(now))
        self.publish(self._state(now))

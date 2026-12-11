import asyncio
import copy
import ipaddress
import re
import socket
import subprocess
import sys
import time

import aiohttp
from aiohttp import web

from dashhub.api import Plugin, action, field, preset
from dashhub.deck import all_actions
from dashhub.xdg import clean_env

FLAGS = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
PING_TIMEOUT = 1
HTTP_TIMEOUT = aiohttp.ClientTimeout(total=5)
WAKE_TIMEOUT = 120
WAKE_EVERY = 3
HOST = re.compile(r"[A-Za-z0-9:][A-Za-z0-9._:%-]*")
MAC = re.compile(r"[0-9A-Fa-f]{2}([:-])(?:[0-9A-Fa-f]{2}\1){4}[0-9A-Fa-f]{2}")
# a number after = or <, then a short unit and a space: "time=12ms", "temps=12 ms", "time<1ms", in any language
TIME = re.compile(r"[=<]\s*(\d+(?:[.,]\d+)?)\s?[^\W\d_]{1,4}(?=\s|$)")


def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def parse_ping(output):
    m = TIME.search(output)
    return float(m[1].replace(",", ".")) if m else None


async def ping(host, timeout=PING_TIMEOUT):
    if sys.platform == "win32":
        cmd = ["ping", "-n", "1", "-w", str(timeout * 1000), host]
    elif sys.platform == "darwin":
        cmd = ["ping", "-c", "1", "-W", str(timeout * 1000), host]
    else:
        cmd = ["ping", "-c", "1", "-W", str(timeout), host]
    proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
                                                env=clean_env(), creationflags=FLAGS)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout + 5)
    except asyncio.TimeoutError:
        proc.kill()
        return None
    return parse_ping(out.decode("oem" if sys.platform == "win32" else "utf-8", errors="replace"))


def target(entry):
    if entry.startswith("https://") and len(entry) > 8:
        kind = "https"
    elif HOST.fullmatch(entry):
        kind = "icmp"
    else:
        raise ValueError("network.bad_target")
    extra = {"lost": 0, "loss": None} if kind == "icmp" else {"failed": 0, "error": None}
    return {"name": entry, "kind": kind, "status": "unknown", "up": False, "since": None, "latency": None,
            "avg": None, "history": [], "sent": 0, "streak": 0, **extra}


def observe(t, latency, window, down_after, up_after, error=None):
    t["history"] = (t["history"] + [latency])[-window:]
    t["streak"] = max(t["streak"], 0) + 1 if latency is not None else min(t["streak"], 0) - 1
    answered = [v for v in t["history"] if v is not None]
    t["latency"] = latency
    t["avg"] = round(sum(answered) / len(answered), 1) if answered else None
    t["sent"] = len(t["history"])
    if t["kind"] == "icmp":
        t["lost"] = t["sent"] - len(answered)
        t["loss"] = round(100 * t["lost"] / t["sent"], 1)
    else:
        t["failed"] = t["sent"] - len(answered)
        t["error"] = error or t["error"]
    before = t["status"]
    after = "up" if t["streak"] >= up_after else "down" if -t["streak"] >= down_after else before
    if after != before:
        t.update(status=after, up=after == "up", since=time.time())
        return before, after
    return None


def parse_device(line):
    words = line.split()
    if len(words) < 2 or len(words) > 5:
        raise ValueError("network.bad_device")
    if not MAC.fullmatch(words[1]):
        raise ValueError("network.bad_mac")
    broadcast, port, host = (words[2:] + ["255.255.255.255", "9", None][len(words) - 2:])[:3]
    try:
        ipaddress.IPv4Address(broadcast)
    except ValueError:
        raise ValueError("network.bad_device") from None
    if not port.isdigit() or not 0 < int(port) < 65536 or (host and not HOST.fullmatch(host)):
        raise ValueError("network.bad_device")
    return {"name": words[0], "mac": bytes.fromhex(re.sub("[:-]", "", words[1])), "broadcast": broadcast,
            "port": int(port), "host": host}


def deck_line(name, mac, host):
    line = f"{'-'.join(name.split())} {mac.strip()}"
    return f"{line} 255.255.255.255 9 {host.strip()}" if host and host.strip() else line


def magic(mac):
    return b"\xff" * 6 + mac * 16


def send_magic(d):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.sendto(magic(d["mac"]), (d["broadcast"], d["port"]))


ADDRESS = field("target", "network.address", kind="remote", url="/p/network/targets", custom=True)


class Network(Plugin):
    id = "network"
    opt_in = True
    name = "network.name"
    description = "network.description"
    icon = "wifi"
    settings = [
        field("targets", "network.targets", kind="list", default=["1.1.1.1"], help="network.targets_help"),
        field("every", "network.every", kind="number", default=5),
        field("window", "network.window", kind="number", default=20, advanced=True, help="network.window_help"),
        field("down_after", "network.down_after", kind="number", default=3, advanced=True),
        field("up_after", "network.up_after", kind="number", default=2, advanced=True),
        field("devices", "network.devices", kind="list", default=[], help="network.devices_help"),
    ]
    interval = 30
    presets = [
        preset("network.download_speed", "download", "value", label="network.download", icon="download", text="{system.net_down} Mb/s"),
        preset("network.upload_speed", "upload", "value", label="network.upload", icon="upload", text="{system.net_up} Mb/s"),
    ]
    widgets = [
        dict(type="network.monitor", may=[], label="network.monitor", icon="pulse", w=4, h=4, fields=[
            field("targets", "network.addresses", kind="list", source="network.names", help="network.addresses_help")]),
        dict(type="network.latency", may=[], label="network.latency", icon="pulse", w=2, h=2, fields=[ADDRESS]),
        dict(type="network.loss", may=[], label="network.packet_loss", icon="wifi", w=2, h=2, fields=[ADDRESS]),
    ]

    async def start(self):
        self.targets, self.devices, self.wol, self.waits, self.lines = {}, {}, {}, {}, []
        await self.configure()
        self.task = asyncio.create_task(self._monitor())

    async def stop(self):
        for task in [self.task, *self.waits.values()]:
            task.cancel()

    async def configure(self):
        self.problems, targets, devices = [], {}, {}
        for entry in filter(None, map(str.strip, self.config.get("targets") or [])):
            try:
                targets[slug(entry)] = self.targets.get(slug(entry)) or target(entry)
            except ValueError as e:
                self.problems.append(self.t(e.args[0], line=entry))
        for line in filter(None, map(str.strip, self.config.get("devices") or [])):
            try:
                d = parse_device(line)
                devices[slug(d["name"])] = d
            except ValueError as e:
                self.problems.append(self.t(e.args[0], line=line))
        self.lines = self._wanted()[1]
        for line in self.lines:
            try:
                d = parse_device(line)
            except ValueError:
                continue
            devices.setdefault(slug(d["name"]), d)
        self.targets, self.devices = targets, devices
        self.wol = {k: self.wol.get(k) or {"name": d["name"], "phase": None, "waiting": False, "since": None}
                    for k, d in devices.items()}
        self._publish()

    def status(self):
        return (self.problems or [self.error])[0]

    def routes(self):
        return [("GET", "devices", self.devices_route), ("GET", "targets", self.targets_route)]

    async def targets_route(self, _):
        return web.json_response([{"value": t["name"], "label": t["name"], "icon": "wifi"} for t in self.targets.values()])

    # Deck-driven config

    def _wanted(self):
        cfg, found, lines = self.host.deck or {"pages": []}, [], []
        for page in cfg.get("pages", []):
            for w in page.get("widgets", []):
                if str(w.get("type", "")).startswith("network."):
                    found += [w.get("target"), *(w.get("targets") or [])]
        for a in all_actions(cfg):
            if a.get("do") == "network.wake" and a.get("device") and a.get("mac"):
                lines.append(deck_line(a["device"], a["mac"], a.get("host")))
        return [x.strip() for x in dict.fromkeys(found) if isinstance(x, str) and x.strip()], sorted(set(lines))

    async def poll(self):
        found, lines = self._wanted()
        known = {slug(e) for e in self.config.get("targets") or []}
        new = []
        for x in found:
            try:
                target(x)
            except ValueError:
                continue
            if slug(x) not in known:
                known.add(slug(x))
                new.append(x)
        if new:
            await self.host.set_config(self.id, {"targets": [*(self.config.get("targets") or []), *new]})
        elif lines != self.lines:
            await self.configure()

    async def devices_route(self, _):
        return web.json_response([{"value": k, "label": d["name"], "icon": "power"} for k, d in self.devices.items()])

    def _num(self, key, default):
        return max(1, int(self.config.get(key) or default))

    def _publish(self):
        self.publish(copy.deepcopy({"targets": self.targets, "wol": self.wol, "names": [t["name"] for t in self.targets.values()]}))

    # Monitor

    async def _monitor(self):
        while True:
            began = time.monotonic()
            try:
                await asyncio.gather(*(self._probe(t) for t in list(self.targets.values())))
                self.error = None
            except Exception as e:
                self.error = str(e) or type(e).__name__
            self._publish()
            await asyncio.sleep(max(1, self._num("every", 5) - (time.monotonic() - began)))

    async def _probe(self, t):
        error = None
        if t["kind"] == "icmp":
            latency = await ping(t["name"])
        else:
            latency, error = await self._fetch(t["name"])
        flip = observe(t, latency, self._num("window", 20), self._num("down_after", 3), self._num("up_after", 2), error)
        if flip and flip[1] == "down":
            self.record("alert", self.t("network.is_down", name=t["name"]), t.get("error") or "")
        elif flip == ("down", "up"):
            self.record("check", self.t("network.is_back", name=t["name"]))

    async def _fetch(self, url):
        began = time.perf_counter()
        try:
            async with self.http.head(url, timeout=HTTP_TIMEOUT) as r:
                if r.status >= 500:
                    return None, f"HTTP {r.status}"
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError) as e:
            return None, str(e) or type(e).__name__
        return round((time.perf_counter() - began) * 1000, 1), None

    # Wake-on-LAN

    @action("wake", "network.wake_a_device", icon="power", short="network.wake_a_device", active="network.wol.{device|lower}.waiting",
            fields=[field("device", "network.device", kind="remote", url="/p/network/devices", custom=True, help="network.device_help"),
                    field("mac", "network.mac", help="network.mac_help"),
                    field("host", "network.host", help="network.host_help")])
    async def wake(self, device=None, mac=None, host=None):
        key = slug(device or "")
        if key not in self.devices:
            await self.configure()
        d = self.devices.get(key)
        if not d:
            if mac:
                line = deck_line(key, mac, host)
                try:
                    parse_device(line)
                except ValueError as e:
                    raise ValueError(self.t(e.args[0], line=line)) from None
            raise ValueError(self.t("network.pick_a_device"))
        if task := self.waits.pop(key, None):
            task.cancel()
        send_magic(d)
        self._phase(key, "sent")
        if d["host"]:
            self._phase(key, "waiting")
            self.waits[key] = asyncio.create_task(self._confirm(key, d))
        else:
            self.record("power", self.t("network.packet_sent", name=d["name"]))

    async def _confirm(self, key, d):
        end = time.monotonic() + WAKE_TIMEOUT
        while time.monotonic() < end:
            try:
                if await ping(d["host"]) is not None:
                    self._phase(key, "awake")
                    self.record("check", self.t("network.is_awake", name=d["name"]))
                    return
            except OSError:
                pass
            await asyncio.sleep(WAKE_EVERY)
        self._phase(key, "timeout")
        self.record("alert", self.t("network.no_answer", name=d["name"], seconds=WAKE_TIMEOUT))

    def _phase(self, key, phase):
        if key in self.wol:
            self.wol[key] = {**self.wol[key], "phase": phase, "waiting": phase == "waiting", "since": time.time()}
            self._publish()

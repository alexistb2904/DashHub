import asyncio
import copy
import ipaddress
import re
import socket
import struct
import subprocess
import sys
import threading
import time
from concurrent.futures import Future

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.platform import power
from dashhub.dashboard import tiles
from dashhub.api import Plugin, action, field, preset
from dashhub.dashboard.deck import all_actions
from dashhub.platform.xdg import clean_env

IDLE = {"running": False, "phase": None, "live": None, "percent": None}
FLAGS = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
PING_TIMEOUT = 1
HTTP_TIMEOUT = aiohttp.ClientTimeout(total=5)
WAKE_TIMEOUT = 120
WAKE_EVERY = 3
HOST = re.compile(r"[A-Za-z0-9:][A-Za-z0-9._:%-]*")
MAC = re.compile(r"[0-9A-Fa-f]{2}([:-])(?:[0-9A-Fa-f]{2}\1){4}[0-9A-Fa-f]{2}")
# a number after = or <, then a short unit and a space: "time=12ms", "temps=12 ms", "time<1ms", in any language
TIME = re.compile(r"[=<]\s*(\d+(?:[.,]\d+)?)\s?[^\W\d_]{1,4}(?=\s|$)")
SPEED = "https://speed.cloudflare.com"
SPEED_HEADERS = {"User-Agent": "DashHub speed test"}
SPEED_TIMEOUT = aiohttp.ClientTimeout(total=30)
PING_SAMPLES = 6
LOCATIONS = {}
STREAMS = 4
DOWN_SECONDS = 5
UP_SECONDS = 4
WARMUP = 1  # seconds of each phase left out of the result while TCP ramps up
SAMPLE_EVERY = 0.5
# Each stream asks for a bigger transfer while the last one took under GROW_UNDER seconds, so a slow line moves little data.
START_SIZE = 100_000
DOWN_MAX = 50_000_000
UP_MAX = 25_000_000
DOWN_BYTES = 250_000_000
UP_BYTES = 100_000_000
GROW_UNDER = 1
CHUNK = 65536
SPEED_KEEP = 48
SPEED_EVERY = [["0", "network.never"], ["1", "network.every_hour"], ["6", "network.every_6_hours"], ["24", "network.every_day"]]

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    ECHO = b"abcdefghijklmnopqrstuvwabcdefghi"
    IP_STATUS = range(11001, 11050)
    iphlpapi = ctypes.WinDLL("iphlpapi", use_last_error=True)
    iphlpapi.IcmpCreateFile.restype = wintypes.HANDLE
    iphlpapi.IcmpSendEcho.argtypes = (wintypes.HANDLE, wintypes.DWORD, ctypes.c_char_p, wintypes.WORD, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD)
    iphlpapi.IcmpCloseHandle.argtypes = (wintypes.HANDLE,)


def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def parse_ping(output):
    m = TIME.search(output)
    return float(m[1].replace(",", ".")) if m else None


def echo(host, timeout):
    try:  # like ping.exe, reads 10.1 and 192.168.001.001, which getaddrinfo refuses
        ip = socket.inet_aton(host)
    except OSError:
        family, *_, address = socket.getaddrinfo(host.encode(), None)[0]
        if family != socket.AF_INET:
            raise LookupError(host)
        ip = socket.inet_aton(address[0])
    ip, reply = struct.unpack("=I", ip)[0], ctypes.create_string_buffer(256)
    handle = iphlpapi.IcmpCreateFile()
    try:
        if not iphlpapi.IcmpSendEcho(handle, ip, ECHO, len(ECHO), None, reply, len(reply), timeout * 1000):
            if ctypes.get_last_error() in IP_STATUS:
                return None
            raise LookupError(host)
    finally:
        iphlpapi.IcmpCloseHandle(handle)
    _, status, ms = struct.unpack_from("=III", reply)
    return None if status else float(max(ms, 1))


def in_thread(fn, *args):
    done = Future()
    done.set_running_or_notify_cancel()

    def run():
        try:
            done.set_result(fn(*args))
        except Exception as e:
            done.set_exception(e)

    threading.Thread(target=run, daemon=True, name="ping").start()
    return asyncio.wrap_future(done)


async def ping(host, timeout=PING_TIMEOUT):
    if sys.platform == "win32":
        try:  # in its own thread: looking a name up can block for longer than the shared pool can spare
            return await asyncio.wait_for(in_thread(echo, host, timeout), timeout + 5)
        except LookupError:  # an IPv6 address, or an echo that could not be sent
            cmd = ["ping", "-n", "1", "-w", str(timeout * 1000), host]
        except (asyncio.TimeoutError, OSError):
            return None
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
    except BaseException:  # stopped mid ping: end ping.exe with the server rather than leave it behind
        if proc.returncode is None:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
        raise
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


def mbps(size, seconds):
    return round(size * 8 / max(seconds, 1e-6) / 1e6, 1)


def sustained(samples, warmup):
    """Mb/s from (seconds, bytes) samples once the warmup is over, or over the whole phase when it ended too soon for that."""
    stable = [x for x in samples if x[0] >= warmup]
    if len(stable) < 2 or stable[-1][1] == stable[0][1]:
        stable = samples
    return mbps(stable[-1][1] - stable[0][1], stable[-1][0] - stable[0][0])


def recent(samples, seconds=1):
    now = samples[-1]
    then = next((x for x in reversed(samples) if now[0] - x[0] >= seconds), samples[0])
    return mbps(now[1] - then[1], now[0] - then[0])


def jitter(times):
    return round(sum(abs(a - b) for a, b in zip(times, times[1:])) / max(1, len(times) - 1), 1)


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
    keywords = ["Wake-on-LAN", "Cloudflare"]
    scope = "network"
    system = True
    on_demand = True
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
        field("speed_every", "network.speed_every", kind="select", default="0", choices=SPEED_EVERY, help="network.speed_every_help"),
    ]
    interval = 30
    presets = [
        preset("network.download_speed", "download", "value", label="network.download", icon="download", text="{system.net_down} Mb/s"),
        preset("network.upload_speed", "upload", "value", label="network.upload", icon="upload", text="{system.net_up} Mb/s"),
        preset("network.speed_history", "speed", "linechart", w=8, h=4, label="network.download_speed", icon="speed",
               path="network_speed.history", labelKey="time", valueKey="down", format="full", unit="Mb/s"),
    ]
    widgets = [
        dict(type="network.monitor", may=[], label="network.monitor", icon="pulse", w=4, h=4, fields=[
            field("targets", "network.addresses", kind="list", source="network.names", help="network.addresses_help")]),
        dict(type="network.latency", may=[], label="network.latency", icon="pulse", w=2, h=2, fields=[ADDRESS]),
        dict(type="network.loss", may=[], label="network.packet_loss", icon="wifi", w=2, h=2, fields=[ADDRESS]),
        dict(type="network.speed", may=["network.speedtest"], label="network.speed_test", icon="speed", w=4, h=3, fields=[]),
        dict(type="network.service", may=[], label="network.service", icon="globe", w=4, h=1, fields=[
            ADDRESS, field("title", "network.service_name", help="network.service_name_help"),
            field("note", "network.service_detail", help="network.service_detail_help"),
            field("icon", "network.icon", kind="icon", default="globe")]),
    ]

    stream_deck_support = {"network.monitor": "simple", "network.latency": "simple", "network.loss": "simple", "network.service": "simple"}

    async def start(self):
        self.targets, self.devices, self.wol, self.waits, self.lines = {}, {}, {}, {}, []
        stored = await self.storage.get("speed", {})
        self.speed = {"down": None, "up": None, "ping": None, "jitter": None, "at": None, "time": None, "error": None, "history": [], **stored, **IDLE}
        self.tried, self.speed_task = self.speed["at"] or 0, None
        self._publish_speed()
        await self.configure()
        self.task = asyncio.create_task(self._monitor())
        self.speed_loop = asyncio.create_task(self._speed_loop())

    async def stop(self):
        for task in [self.task, self.speed_loop, self.speed_task, *self.waits.values()]:
            if task:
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

    def stream_deck(self, w, wide, high):
        known, kind, keys = (self.host.state.get("network") or {}).get("targets") or {}, w.get("type"), wide * high

        def face(x, loss=False):
            icmp, top = x["kind"] == "icmp", x["name"].removeprefix("https://")
            if loss:
                return keyart.big(f"{round(x.get('loss') or 0)} %" if icmp else str(x.get("failed") or 0), top, foot="" if icmp else self.t("network.failed", count="").strip(),
                                  fill=keyart.ALERT if (x.get("loss") if icmp else x.get("failed")) else None)
            return keyart.big("-" if x.get("latency") is None else str(round(x["latency"])), top, foot=self.t("network.ms", ms="").strip(),
                              fill=keyart.ALERT if x["status"] == "down" else None)

        if kind == "network.monitor":
            listed = [known[slug(n)] for n in w.get("targets") or [] if isinstance(n, str) and slug(n) in known] if w.get("targets") else list(known.values())
            listed = sorted(listed, key=lambda x: x["status"] != "down") if keys < len(listed) else listed
            return {"faces": [face(x) for x in listed[:keys]]} if listed else keyart.away("wifi")
        x = known.get(slug(str(w.get("target") or "")))
        if not x:
            return keyart.away("wifi")
        if kind == "network.loss":
            return {"faces": [face(x, True), face(x)][:keys]}
        trail = [v for v in x.get("history") or [] if v is not None]
        return {"faces": [face(x)], "body": {"t": "plot", "series": [trail]}} if keys > 1 and len(trail) > 1 else {"faces": [face(x)]}

    def _wanted(self):
        cfg, found, lines = self.host.deck or {"pages": []}, [], []
        for w in tiles.every(cfg):
            if str(w.get("type", "")).startswith("network."):
                found += [w.get("target"), *(w.get("targets") or [])]
        for a in all_actions(cfg):
            if a.get("do") == "network.wake" and a.get("device") and a.get("mac"):
                lines.append(deck_line(a["device"], a["mac"], a.get("host")))
        return [x.strip() for x in dict.fromkeys(found) if isinstance(x, str) and x.strip()], sorted(set(lines))

    async def poll(self):
        self._publish()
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

    async def _monitor(self):
        while True:
            if power.asleep or power.session_ending():  # Windows shows an error box for a ping started while the session ends
                await asyncio.sleep(1)
                continue
            began = time.monotonic()
            try:
                await asyncio.gather(*(self._probe(t) for t in list(self.targets.values())))
                self.error = None
            except Exception as e:
                self.error = str(e) or type(e).__name__
            usage = getattr(self.host, "usage", None)
            if usage is None or usage.wants(self) or usage.whole(self.id):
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
                if not power.asleep and await ping(d["host"]) is not None:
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

    def _publish_speed(self):
        self.publish(copy.deepcopy(self.speed), part="speed")

    def _speed_due(self, now):
        hours = int(self.config.get("speed_every") or 0)
        return hours > 0 and not self.speed["running"] and now - self.tried >= max(1, hours) * 3600

    async def _speed_loop(self):
        while True:
            await asyncio.sleep(60)
            if not power.asleep and self._speed_due(time.time()):
                self._start_speed(False)

    def _start_speed(self, manual):
        if self.speed["running"]:
            return
        self.tried = time.time()
        self.speed = {**self.speed, "running": True, "phase": "ping", "live": None, "percent": 0}
        self._publish_speed()
        self.speed_task = asyncio.create_task(self._speed_test(manual))

    async def _speed_test(self, manual):
        total = 1 + DOWN_SECONDS + UP_SECONDS
        try:
            ping, spread, colo = await self._latency(100 / total)
            down = await self._rate("download", False, DOWN_SECONDS, 100 / total, 100 * DOWN_SECONDS / total)
            up = await self._rate("upload", True, UP_SECONDS, 100 * (1 + DOWN_SECONDS) / total, 100 * UP_SECONDS / total)
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
            self.speed = {**self.speed, **IDLE, "error": self.t("network.speed_test_failed")}
            if manual:
                self.notify(self.speed["error"])
        else:
            at = time.time()
            point = {"time": time.strftime("%Y-%m-%d %H:%M", time.localtime(at)), "down": down, "up": up, "ping": ping}
            self.speed = {**point, "jitter": spread, "server": await self._server(colo), "at": at, "error": None, "history": (self.speed["history"] + [point])[-SPEED_KEEP:], **IDLE}
            await self.storage.set("speed", {k: v for k, v in self.speed.items() if k not in IDLE})
        self._publish_speed()

    def _progress(self, phase, live, percent):
        self.speed = {**self.speed, "phase": phase, "live": live, "percent": min(99, round(percent))}
        self._publish_speed()

    async def _latency(self, span):
        times, colo = [], None
        for i in range(PING_SAMPLES + 1):
            began = time.perf_counter()
            async with self.http.get(f"{SPEED}/__down", params={"bytes": "0"}, headers=SPEED_HEADERS, timeout=HTTP_TIMEOUT) as r:
                r.raise_for_status()
                colo = colo or r.headers.get("colo")
                await r.read()
            if i:  # the first request also opens the connection, so it is left out
                times.append((time.perf_counter() - began) * 1000)
                self._progress("ping", None, span * i / PING_SAMPLES)
        return round(sorted(times)[len(times) // 2], 1), jitter(times), colo

    async def _server(self, colo):
        if not colo:
            return None
        if colo not in LOCATIONS:
            try:
                async with self.http.get(f"{SPEED}/locations", headers={**SPEED_HEADERS, "Origin": SPEED}, timeout=HTTP_TIMEOUT) as r:
                    LOCATIONS[colo] = next((p for p in await r.json(content_type=None) if p["iata"] == colo), {})
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, KeyError, TypeError):
                pass
        place = LOCATIONS.get(colo) or {}
        where = ", ".join(x for x in (place.get("city"), place.get("cca2")) if x)
        return f"Cloudflare {where} ({colo})" if where else f"Cloudflare ({colo})"

    async def _transfer(self, size, upload, moved, deadline):
        if upload:
            async def body():
                block = bytes(CHUNK)
                for left in range(size, 0, -CHUNK):
                    moved[0] += min(CHUNK, left)
                    yield block[:left]

            headers = {**SPEED_HEADERS, "Content-Length": str(size), "Content-Type": "application/octet-stream"}
            async with self.http.post(f"{SPEED}/__up", data=body(), headers=headers, timeout=SPEED_TIMEOUT) as r:
                r.raise_for_status()
                await r.read()
            return
        async with self.http.get(f"{SPEED}/__down", params={"bytes": str(size)}, headers=SPEED_HEADERS, timeout=SPEED_TIMEOUT) as r:
            r.raise_for_status()
            async for chunk in r.content.iter_chunked(CHUNK):
                moved[0] += len(chunk)
                if time.monotonic() >= deadline:
                    return

    async def _rate(self, phase, upload, seconds, start, span):
        """Sustained Mb/s over `seconds` with STREAMS parallel connections, publishing the live rate as it goes."""
        moved, errors, cap = [0], [], UP_MAX if upload else DOWN_MAX
        budget = UP_BYTES if upload else DOWN_BYTES
        began = time.monotonic()
        deadline = began + seconds

        async def stream():
            size = START_SIZE
            while time.monotonic() < deadline and moved[0] < budget:
                asked = time.monotonic()
                try:
                    await self._transfer(size, upload, moved, deadline)
                except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
                    errors.append(e)
                    return
                if time.monotonic() - asked < GROW_UNDER:
                    size = min(size * 4, cap)

        streams = [asyncio.create_task(stream()) for _ in range(STREAMS)]
        samples = [(0.0, 0)]
        try:
            while time.monotonic() < deadline and moved[0] < budget and not all(t.done() for t in streams):
                await asyncio.wait(streams, timeout=SAMPLE_EVERY)
                samples.append((time.monotonic() - began, moved[0]))
                self._progress(phase, recent(samples), start + span * min(1, samples[-1][0] / seconds))
        finally:
            for t in streams:
                t.cancel()
            await asyncio.gather(*streams, return_exceptions=True)
        if not moved[0]:
            raise errors[0] if errors else aiohttp.ClientError("nothing moved")
        return sustained(samples, WARMUP)

    @action("speedtest", "network.test_the_connection_speed", icon="speed", active="network_speed.running")
    async def speedtest(self):
        self._start_speed(True)

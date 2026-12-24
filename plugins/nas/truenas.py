import asyncio
import html
import re
import time

import aiohttp

from .common import BAD, MAX_APPS, BIG, Client, Problem, away, disk, loads, num, obj, rows, temperature, text, traffic, volume, whole

LIVE = 'reporting.realtime:{"interval": 10}'
LEVELS = {"WARNING": "warn", "ERROR": "bad", "CRITICAL": "bad", "ALERT": "bad", "EMERGENCY": "bad"}
SIGN_IN = {"OTP_REQUIRED": "otp", "EXPIRED": "expired", "REDIRECT": "redirect"}
POOLS = {"ONLINE": "ok", "DEGRADED": "degraded", "FAULTED": "failed", "UNAVAIL": "failed", "REMOVED": "failed", "SUSPENDED": "failed", "OFFLINE": "offline"}
TAG = re.compile(r"<[^>]*>")
DISKS_EVERY, TEMPS_EVERY = 600, 300  # TrueNAS itself reads the temperatures every five minutes


def leaves(vdevs, depth=0):
    for v in rows(vdevs):
        if v.get("type") == "DISK" or v.get("disk"):
            yield v
        elif depth < 4:
            yield from leaves(v.get("children"), depth + 1)


def disk_state(vdev):
    stats = obj(vdev, "stats")
    if vdev.get("status") in ("FAULTED", "UNAVAIL", "REMOVED", "DEGRADED"):
        return "failed"
    return "check" if any(num(stats.get(k)) for k in ("read_errors", "write_errors", "checksum_errors")) else "ok"


def realtime(fields):
    cpus, memory = obj(fields, "cpu"), obj(fields, "memory")
    cpu = obj(cpus, "cpu")
    total, available = num(memory.get("physical_memory_total")), num(memory.get("physical_memory_available"))
    # ZFS lends its cache back when a program needs the memory, so it does not count as used
    used = None if not total or available is None else max(0, total - available - (num(memory.get("arc_size")) or 0))
    down, up = traffic([(name, i.get("received_bytes_rate"), i.get("sent_bytes_rate")) for name, i in obj(fields, "interfaces").items() if isinstance(i, dict)])
    return {"cpu": whole(cpu.get("usage"), 100), "temp": temperature(cpu.get("temp")), "mem": None if used is None else round(used / total * 100), "down": down, "up": up}


class TrueNAS(Client):
    def __init__(self, *args):
        super().__init__(*args)
        self.ws = self.reader = self.live = None
        self.calls, self.last, self.subscribed = {}, 0, False
        self.first = asyncio.Event()
        self.known, self.known_at, self.temps, self.temps_at = [], None, {}, None

    def missing(self):
        # TrueNAS cancels an API key as soon as it arrives without encryption, so it never leaves over http
        return super().missing() or ("https" if self.url.startswith("http://") else "account" if not self.user else "key" if not self.secret else None)

    async def _open(self):
        try:
            ws = await self.http.ws_connect(f"wss{self.url[5:]}/api/current", ssl=not self.insecure, heartbeat=30, max_msg_size=8 * 2 ** 20, timeout=aiohttp.ClientWSTimeout(ws_close=2))
        except aiohttp.WSServerHandshakeError as e:
            raise Problem("old" if e.status == 404 else "server" if e.status >= 500 else "wrong") from None
        except BAD as e:
            raise away(e) from None
        self.ws, self.subscribed, self.live = ws, False, None
        self.first.clear()
        self.reader = asyncio.create_task(self._read(ws))
        try:
            if getattr(ws._response, "history", None):
                raise Problem("redirect")
            said = obj(await self._ask("auth.login_ex", {"mechanism": "API_KEY_PLAIN", "username": self.user, "api_key": self.secret, "login_options": {"user_info": False}}))
            if said.get("response_type") != "SUCCESS":
                raise Problem(SIGN_IN.get(said.get("response_type"), "auth"))
            if self.closed:
                raise Problem("off")
        except BaseException:
            await self.close()
            raise

    async def _read(self, ws):
        try:
            async for msg in ws:
                if msg.type != aiohttp.WSMsgType.TEXT:
                    continue
                try:
                    said = await loads(msg.data) if len(msg.data) > BIG else msg.json()
                except ValueError:
                    continue
                if not isinstance(said, dict):
                    continue
                call = self.calls.get(said.get("id"))
                if call and not call.done():
                    call.set_result(said)
                elif said.get("method") == "collection_update" and str(obj(said, "params").get("collection")).startswith("reporting.realtime"):
                    self.live = realtime(obj(said, "params", "fields"))
                    self.first.set()
        except BAD:
            pass
        finally:
            if self.ws is ws:
                self.ws = None
            for call in self.calls.values():
                if not call.done():
                    call.set_exception(Problem("off"))

    async def _ask(self, method, *params):
        ws = self.ws
        if not ws or ws.closed:
            raise Problem("off")
        self.last += 1
        key, answer = self.last, asyncio.get_running_loop().create_future()
        self.calls[key] = answer
        try:
            await ws.send_json({"jsonrpc": "2.0", "id": key, "method": method, "params": list(params)})
            async with asyncio.timeout(10):
                said = await answer
        except BAD as e:
            raise away(e) from None
        finally:
            del self.calls[key]
        if "error" not in said:
            return said.get("result")
        error, data = obj(said, "error"), obj(said, "error", "data")
        if error.get("code") == -32601:
            raise Problem("old")
        raise Problem("rights" if data.get("error") == 13 or "not authorized" in f"{error.get('message')} {data.get('reason')}".lower() else "server")

    async def _call(self, method, *params):
        if not self.ws or self.ws.closed:
            await self._open()
        return await self._ask(method, *params)

    async def _maybe(self, method, *params):
        # A NAS may have no apps, and a key may not read them: the rest still shows.
        try:
            return await self._ask(method, *params)
        except Problem as e:
            if e.kind == "off":
                raise
            return None

    async def fast(self):
        if not self.ws or self.ws.closed:
            await self._open()
        if not self.subscribed:
            self.subscribed = True
            await self._ask("core.subscribe", LIVE)
        if not self.first.is_set():
            try:
                async with asyncio.timeout(3):
                    await self.first.wait()
            except asyncio.TimeoutError:
                pass
        return self.live

    async def slow(self):
        info = obj(await self._call("system.info"))
        now = time.monotonic()
        jobs = [self._ask("pool.query", [], {"select": ["name", "status", "healthy", "warning", "size", "allocated", "scan", "topology"]}),
                self._maybe("pool.dataset.query", [], {"extra": {"retrieve_children": False, "properties": ["used", "available"], "retrieve_user_props": False},
                                                       "select": ["id", "used", "available"]}),
                self._maybe("alert.list"), self._maybe("app.query", [], {"select": ["name", "state"]})]
        fresh, warm = self.known_at is None or now - self.known_at >= DISKS_EVERY, self.temps_at is None or now - self.temps_at >= TEMPS_EVERY
        jobs += [self._maybe("disk.query", [], {"extra": {"pools": True}, "select": ["name", "model", "size", "type", "pool"]})] if fresh else []
        jobs += [self._maybe("disk.temperatures", [])] if warm else []
        pools, sets, alerts, apps, *more = await asyncio.gather(*jobs)
        if fresh:
            self.known, self.known_at = rows(more.pop(0)), now
        if warm:
            self.temps, self.temps_at = obj(more.pop(0)), now
        sizes = {s.get("id"): s for s in rows(sets)}
        volumes, seen = [], {}
        for p in rows(pools):
            topology, scan = obj(p, "topology"), obj(p, "scan")
            for vdev in (v for group in topology.values() for v in leaves(group)):
                seen[vdev.get("disk")] = (disk_state(vdev), p.get("name"))
            data = rows(topology.get("data"))
            root = sizes.get(p.get("name")) or {}
            used, free = num(obj(root, "used").get("parsed")), num(obj(root, "available").get("parsed"))
            if used is None or free is None:
                used, total = p.get("allocated"), p.get("size")
            else:
                total = used + free
            state = POOLS.get(p.get("status"), "check")
            running = scan.get("state") == "SCANNING"
            repair = running and scan.get("function") == "RESILVER"
            if state == "ok" and (repair or p.get("healthy") is False):
                state = "working" if repair else "check"
            volumes.append(volume(p.get("name"), p.get("name"), state, used, total, detail="" if not data or data[0].get("type") == "DISK" else text(data[0].get("type")),
                                  job="" if not running else "repair" if repair else "scrub", progress=scan.get("percentage") if running else None))
        disks = []
        for d in self.known:
            name = text(d.get("name"))
            state, place = seen.get(name, ("ok", d.get("pool")))
            disks.append(disk(name, d.get("model"), "nvme" if name.startswith("nvme") else "ssd" if d.get("type") == "SSD" else "hdd",
                              d.get("size"), self.temps.get(name), state, place or ""))
        return {"host": text(info.get("hostname")), "model": text(info.get("system_product")), "version": text(info.get("version")), "uptime": num(info.get("uptime_seconds")),
                "volumes": volumes, "disks": disks,
                "alerts": [{"level": LEVELS[a["level"]], "text": text(" ".join(html.unescape(TAG.sub(" ", str(a.get("formatted") or a.get("text") or "")[:2000])).split()), 160)}
                           for a in rows(alerts) if a.get("level") in LEVELS and not a.get("dismissed")],
                "apps": [{"name": text(a.get("name"), 40), "state": {"RUNNING": "up", "CRASHED": "bad"}.get(a.get("state"), "busy" if a.get("state") in ("DEPLOYING", "STOPPING") else "off")}
                         for a in rows(apps)[:MAX_APPS]]}

    async def power(self, what):
        await self._call("system.reboot" if what == "restart" else "system.shutdown", "DashHub", {})

    async def close(self):
        ws, reader, self.ws, self.reader, self.live, self.subscribed = self.ws, self.reader, None, None, None, False
        if ws and not ws.closed:
            try:
                await ws.close()
            except BAD:
                pass
        if reader:
            reader.cancel()

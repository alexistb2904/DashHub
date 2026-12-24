import re
from datetime import datetime, timezone

from .common import MAX_APPS, Client, Problem, disk, num, obj, rows, text, traffic, volume, whole

DISK = "name device size status rotational temp numErrors fsSize fsUsed transport"
FAST = {"load": "metrics{cpu{percentTotal} memory{percentTotal}}", "net": "metrics{network{name rxSec txSec}}"}
SLOW = {"system": "info{os{hostname uptime}}", "version": "info{versions{core{unraid}}}", "heat": "info{cpu{packages{temp}}}",
        "array": "array{state capacity{kilobytes{used total}} parityCheckStatus{status progress} parities{%s} disks{%s} caches{%s}}" % (DISK, DISK, DISK),
        "docker": "docker{containers{names state}}", "notes": "notifications{warningsAndAlerts{title subject importance}}"}
NEEDED = {"load", "system", "array"}
UNKNOWN = re.compile(r'Cannot query field "(\w+)"')
DISKS = {"DISK_OK": "ok", "DISK_NEW": "ok", "DISK_INVALID": "check", "DISK_DSBL_NEW": "check"}


def disk_state(d):
    state = DISKS.get(d.get("status"), "failed")
    return "check" if state == "ok" and num(d.get("numErrors")) else state


def since(stamp):
    try:
        at = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return None
    return num((datetime.now(timezone.utc) - at).total_seconds()) if at.tzinfo else None


def kb(value):
    n = num(value)
    return None if n is None else n * 1000


def storage(array):
    drives = [d for d in rows(array.get("parities")) + rows(array.get("disks")) if d.get("status") != "DISK_NP"]
    pools = [d for d in rows(array.get("caches")) if d.get("status") != "DISK_NP"]
    size, check, volumes = obj(array, "capacity", "kilobytes"), obj(array, "parityCheckStatus"), []
    if drives:
        states = {disk_state(d) for d in drives}
        running = check.get("status") == "RUNNING"
        started = array.get("state") == "STARTED"
        volumes.append(volume("array", "Array", "offline" if array.get("state") == "STOPPED" else "degraded" if "failed" in states else "ok" if started else "check",
                              kb(size.get("used")), kb(size.get("total")), job="parity" if running else "", progress=check.get("progress") if running else None))
    for d in pools:
        name, bad = text(d.get("name")), disk_state(d) == "failed"
        if num(d.get("fsSize")):
            volumes.append(volume(name, name, "degraded" if bad else "ok", kb(d.get("fsUsed")), kb(d.get("fsSize"))))
        elif bad:
            # the other drives of a pool carry its name and a number: cache, cache2, cache3
            for v in volumes[bool(drives):]:
                if name.startswith(v["name"]):
                    v["state"] = "degraded"
    return volumes, [disk(d.get("name") or d.get("device"), "", "nvme" if d.get("transport") == "nvme" else "ssd" if d.get("rotational") is False else "hdd",
                          (num(d.get("size")) or 0) * 1024 or None, d.get("temp"), disk_state(d), "Array" if d in drives else "") for d in drives + pools]


class Unraid(Client):
    base = 1000

    def __init__(self, *args):
        super().__init__(*args)
        self.dropped = set()

    def guess(self, host, port):
        return f"https://{host}" if port == 443 else f"http://{host}{f':{port}' if port else ''}"

    def missing(self):
        return super().missing() or (None if self.secret else "key")

    async def _query(self, wanted):
        # An older Unraid does not know every part: it names the one it misses, which is left out from then on.
        for _ in range(len(wanted) + 1):
            parts = {k: q for k, q in wanted.items() if k not in self.dropped}
            status, body = await self.fetch("POST", f"{self.url}/graphql", headers={"x-api-key": self.secret},
                                            json={"query": "query{%s}" % " ".join(f"{k}:{q}" for k, q in parts.items())})
            if status in (401, 403):
                raise Problem("auth")
            if not isinstance(body, dict) or not ("data" in body or "errors" in body):
                raise Problem("server" if status >= 500 else "wrong")
            if isinstance(body.get("data"), dict):
                return body["data"]
            errors = rows(body.get("errors"))
            said = " ".join(f"{e.get('message')} {obj(e, 'extensions').get('code')}" for e in errors)
            if re.search(r"UNAUTHENTICATED|Unauthorized|API key", said, re.I):
                raise Problem("auth")
            unknown = set(UNKNOWN.findall(said))
            blamed = {str(e["path"][0]) for e in errors if isinstance(e.get("path"), list) and e["path"]}
            out = {k for k, q in parts.items() if k in blamed or unknown & set(re.findall(r"\w+", q))}
            if not out or out & NEEDED:
                raise Problem("rights" if "FORBIDDEN" in said.upper() else "old" if unknown else "server")
            self.dropped |= out
        raise Problem("server")

    async def fast(self):
        data = await self._query(FAST)
        down, up = traffic([(n.get("name"), n.get("rxSec"), n.get("txSec")) for n in rows(obj(data, "net").get("network"))])
        return {"cpu": whole(obj(data, "load", "cpu").get("percentTotal"), 100), "mem": whole(obj(data, "load", "memory").get("percentTotal"), 100), "down": down, "up": up}

    async def slow(self):
        data = await self._query(SLOW)
        os = obj(data, "system", "os")
        volumes, disks = storage(obj(data, "array"))
        temps = obj(data, "heat", "cpu", "packages").get("temp")
        version = text(obj(data, "version", "versions", "core").get("unraid"))
        states = {"RUNNING": "up", "PAUSED": "busy"}
        return {"host": text(os.get("hostname")), "model": "", "version": f"Unraid {version}" if version else "", "uptime": since(os.get("uptime")),
                "temp": max((t for t in temps if num(t)), default=None) if isinstance(temps, list) else None, "volumes": volumes, "disks": disks,
                "alerts": [{"level": "bad" if n.get("importance") == "ALERT" else "warn", "text": text(n.get("subject") or n.get("title"), 160)}
                           for n in rows(obj(data, "notes").get("warningsAndAlerts"))],
                "apps": [{"name": text(str((c.get("names") or [""])[0]).lstrip("/"), 40), "state": states.get(c.get("state"), "off")}
                         for c in rows(obj(data, "docker").get("containers"))[:MAX_APPS]]}

    async def power(self, what):
        raise Problem("no_power")

    async def close(self):
        self.dropped = set()

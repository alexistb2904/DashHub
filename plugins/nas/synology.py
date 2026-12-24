import re

from .common import BYE, Client, Problem, disk, num, obj, rows, text, traffic, volume

AUTH, INFO, LOAD, STORAGE, SYSTEM = ("SYNO.API.Auth", "SYNO.DSM.Info", "SYNO.Core.System.Utilization", "SYNO.Storage.CGI.Storage", "SYNO.Core.System")
VERSIONS = {AUTH: 6, INFO: 2, LOAD: 1, STORAGE: 1, SYSTEM: 1}
PATH = re.compile(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*\.cgi")
EXPIRED = (106, 107, 119)
SIGN_IN = {400: "auth", 401: "auth", 402: "denied", 403: "otp", 404: "otp", 406: "otp", 407: "blocked", 408: "expired", 409: "expired", 410: "expired"}
FINE = ("normal", "not_use", "sys_partition_normal", "initialized")


class Refused(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def volume_state(status):
    s = text(status).lower()
    if not s or s == "normal":
        return "ok"
    if "crash" in s or "read_only" in s:
        return "failed"
    if "degrade" in s:
        return "degraded"
    # data_scrubbing, repairing, expanding... : the NAS is busy with it, nothing is lost
    return "working" if s.endswith("ing") else "check"


def disk_state(d):
    said = [text(d.get(k)).lower() for k in ("status", "smart_status", "overview_status")]
    if any(word in s for s in said for word in ("crash", "fail", "critical")):
        return "failed"
    if d.get("exceed_bad_sector_thr") is True or d.get("below_remain_life_thr") is True or any("warn" in s for s in said) or (said[0] and said[0] not in FINE):
        return "check"
    return "ok"


def storage(data):
    worst = ("failed", "degraded", "check", "working", "ok")
    pools = {p.get("id"): p for p in rows(data.get("storagePools"))}
    names, volumes = {}, []
    for v in rows(data.get("volumes")):
        pool = pools.get(v.get("pool_path")) or {}
        name = f"Volume {v['num_id']}" if num(v.get("num_id")) else text(v.get("id"))
        names.setdefault(v.get("pool_path"), name)
        busy = next((p for p in (v, pool) if (num(obj(p, "progress").get("percent")) or 0) > 0), {})
        size = obj(v, "size")
        volumes.append(volume(v.get("id"), name, min((volume_state(x.get("status")) for x in (v, pool)), key=worst.index), size.get("used"), size.get("total"),
                              detail=raid(pool or v), job="busy" if busy else "", progress=obj(busy, "progress").get("percent")))
    disks = [disk(d.get("name") or d.get("id"), " ".join(filter(None, (text(d.get("vendor")), text(d.get("model"))))),
                  "nvme" if "nvme" in text(d.get("diskType")).lower() else "ssd" if d.get("isSsd") is True else "hdd",
                  d.get("size_total"), d.get("temp"), disk_state(d), names.get(d.get("used_by"), "")) for d in rows(data.get("disks"))]
    return volumes, disks


def raid(pool):
    kind = text(pool.get("device_type"))
    if kind.startswith("shr"):
        return "SHR-2" if "2_disk" in kind else "SHR"
    return kind.replace("_", " ").upper() if kind.startswith(("raid", "basic", "jbod")) else ""


class Synology(Client):
    def __init__(self, *args):
        super().__init__(*args)
        self.paths, self.sid, self.token = {}, "", ""

    def guess(self, host, port):
        return f"http://{host}:5000" if port == 5000 else f"https://{host}:{port or 5001}"

    def missing(self):
        return super().missing() or ("account" if not self.user else "password" if not self.secret else None)

    async def _send(self, api, method, timeout=None, **params):
        path = self.paths.get(api, "entry.cgi")
        # Only the routing words are in the URL: the password and the session stay in the body, out of the NAS's own logs.
        status, body = await self.fetch("POST", f"{self.url}/webapi/{path}", params={"api": api, "version": VERSIONS.get(api, 1), "method": method},
                                        data=params, **({"timeout": timeout} if timeout else {}))
        if not isinstance(body, dict) or "success" not in body:
            raise Problem("wrong" if status < 500 else "server")
        if not body["success"]:
            raise Refused(num(obj(body, "error").get("code")) or 100)
        return body.get("data")

    async def _login(self):
        try:
            if not self.paths:
                found = obj(await self._send("SYNO.API.Info", "query", query=",".join(VERSIONS)))
                self.paths = {api: d["path"] for api, d in found.items() if api in VERSIONS and isinstance(d, dict) and PATH.fullmatch(str(d.get("path")))}
                if AUTH not in self.paths:
                    raise Problem("wrong")
            data = obj(await self._send(AUTH, "login", account=self.user, passwd=self.secret, format="sid", enable_syno_token="yes"))
        except Refused as e:
            raise Problem(SIGN_IN.get(e.code, "server")) from None
        self.sid, self.token = str(data.get("sid") or ""), str(data.get("synotoken") or "")
        if not self.sid:
            raise Problem("server")
        if self.closed:
            await self.close()
            raise Problem("off")

    async def _call(self, api, method, **params):
        for again in (True, False):
            if not self.sid:
                await self._login()
            try:
                return await self._send(api, method, _sid=self.sid, **({"SynoToken": self.token} if self.token else {}), **params)
            except Refused as e:
                if e.code == 105:
                    raise Problem("rights") from None
                if e.code not in EXPIRED or not again:
                    raise Problem("server") from None
                self.sid = ""

    async def fast(self):
        try:
            data = obj(await self._call(LOAD, "get"))
        except Problem as e:
            # DSM now and then fails to measure itself: the last values stay for ten seconds more
            if e.kind == "server":
                return None
            raise
        cpu, net = obj(data, "cpu"), rows(data.get("network"))
        load = [num(cpu.get(f"{k}_load")) for k in ("user", "system", "other")]
        total = [n for n in net if n.get("device") == "total"]
        down, up = traffic([(("eth0" if total else n.get("device")), n.get("rx"), n.get("tx")) for n in total or net])
        return {"cpu": None if None in load else min(100, round(sum(load))), "mem": num(obj(data, "memory").get("real_usage")), "down": down, "up": up}

    async def slow(self):
        info = obj(await self._call(INFO, "getinfo"))
        volumes, disks = storage(obj(await self._call(STORAGE, "load_info")))
        return {"model": text(info.get("model")), "version": text(info.get("version_string")), "uptime": num(info.get("uptime")),
                "temp": info.get("temperature"), "hot": info.get("temperature_warn") is True, "volumes": volumes, "disks": disks, "alerts": [], "apps": []}

    async def power(self, what):
        await self._call(SYSTEM, "reboot" if what == "restart" else "shutdown", **({"local": "true"} if what == "shutdown" else {}))

    async def close(self):
        sid, self.sid, token, self.token = self.sid, "", self.token, ""
        if sid:
            try:
                await self._send(AUTH, "logout", timeout=BYE, _sid=sid, **({"SynoToken": token} if token else {}))
            except (Problem, Refused):
                pass

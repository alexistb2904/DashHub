import asyncio
import errno
import re
import sys
import time
from datetime import datetime, timezone
from urllib.parse import quote, urlsplit

import aiohttp
from aiohttp import web

from dashhub.api import Plugin, action, button, field, preset, read_capped

DEFAULT = "npipe:////./pipe/docker_engine" if sys.platform == "win32" else "unix:///var/run/docker.sock"
TIMEOUT = aiohttp.ClientTimeout(total=8)
POWER_TIMEOUT = aiohttp.ClientTimeout(total=45)  # docker waits 10 s for a container to stop before it kills it
REGISTRY_TIMEOUT = aiohttp.ClientTimeout(total=30)
MAX_STATS = 40
LOG_LINES = 200
LOG_LINE = 1000
LOG_BYTES = 8 * 2 ** 20  # docker cuts entries at 16 KB, so the last 200 always fit
UPDATE_EVERY = 12 * 3600  # Docker Hub limits how often an address may ask
UPDATE_RETRY = 3600
IMAGE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./:-]{0,254}")
ESCAPES = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\^_])")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
HEALTH = {"(healthy)": "healthy", "(unhealthy)": "unhealthy", "(health: starting)": "starting"}
WHAT = ("restart", "stop", "start")
BAD = (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, TypeError, AttributeError, LookupError)
CONTAINER = field("container", "docker.container", kind="remote", url="/p/docker/containers", custom=True)


class DockerError(Exception):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


def endpoint(text):
    text = str(text or "").strip() or DEFAULT
    if text.startswith("unix://") and text[7:].startswith("/"):
        return (lambda: aiohttp.UnixConnector(path=text[7:])), "http://docker"
    if text.startswith("npipe://") and sys.platform == "win32":
        return (lambda: aiohttp.NamedPipeConnector(path=text[8:].replace("/", "\\"))), "http://docker"
    if text.startswith("tcp://"):
        text = "http://" + text[6:]
    try:
        parts = urlsplit(text)
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.path.strip("/") or parts.query:
        return None
    return None, f"{parts.scheme}://{parts.netloc}"


def shape(node):
    if not isinstance(node, dict) or not isinstance(node.get("Id"), str):
        return None
    names = [n.lstrip("/") for n in node.get("Names") or [] if isinstance(n, str)]
    status = str(node.get("Status") or "")
    return {"id": node["Id"][:12], "name": (names[0] if names else node["Id"][:12])[:80], "image": str(node.get("Image") or "")[:120],
            "state": str(node.get("State") or "unknown").lower(), "health": next((v for k, v in HEALTH.items() if k in status), None),
            "cpu": None, "mem": None, "mem_limit": None, "update": False}


def entries(raw):
    """Without a terminal, docker puts 8 bytes before each entry: the stream, three zeros and the length."""
    if raw[:1] not in (b"\0", b"\1", b"\2") or raw[1:4] != b"\0\0\0":
        return [raw]
    out, at = [], 0
    while at + 8 <= len(raw):
        end = at + 8 + int.from_bytes(raw[at + 4:at + 8], "big")
        out.append(raw[at + 8:end])
        at = end
    return out


def log_line(line):
    stamp, _, text = line.partition(" ")
    try:
        at = datetime.fromisoformat(stamp[:19]).replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        at, text = None, line
    text = ESCAPES.sub("", text).rstrip("\r").rsplit("\r", 1)[-1]
    return {"at": at, "text": "".join(c for c in text if c == "\t" or c.isprintable())[:LOG_LINE]}


def log_lines(raw):
    return [log_line(line) for entry in entries(raw) for line in entry.decode("utf-8", "replace").rstrip("\n").split("\n") if line][-LOG_LINES:]


def cpu_percent(now, before):
    try:
        cpu, old = now["cpu_stats"], before["cpu_stats"]
        if not old.get("system_cpu_usage"):
            return None
        used = cpu["cpu_usage"]["total_usage"] - old["cpu_usage"]["total_usage"]
        system = cpu["system_cpu_usage"] - old["system_cpu_usage"]
        cpus = cpu.get("online_cpus") or len(cpu["cpu_usage"].get("percpu_usage") or []) or 1
    except (KeyError, TypeError, AttributeError):
        return None
    return round(used / system * cpus * 100, 1) if system > 0 and used >= 0 else None


def memory(raw):
    m = raw.get("memory_stats") or {}
    usage, stats = m.get("usage"), m.get("stats") or {}
    if not isinstance(usage, int):
        return None, None
    # what `docker stats` shows: the page cache the kernel can drop doesn't count
    cache = stats.get("inactive_file", stats.get("total_inactive_file", 0))
    limit = m.get("limit")
    return max(usage - (cache if isinstance(cache, int) else 0), 0), limit if isinstance(limit, int) and limit > 0 else None


class Docker(Plugin):
    id = "docker"
    scope = "network"
    name = "docker.name"
    description = "docker.description"
    icon = "docker"
    opt_in = True
    on_demand = True
    interval = 10
    settings = [
        field("host", "docker.host", default="", quick=True, help="docker.host_help"),
        field("updates", "docker.look_for_updates", kind="bool", default=True, help="docker.look_for_updates_help"),
    ]
    widgets = [
        dict(type="docker.containers", may=["docker.power", "docker.check_updates"], label="docker.containers", icon="layers", w=6, h=4, fields=[
            field("only_running", "docker.only_running", kind="bool", default=False),
        ]),
    ]
    presets = [
        preset("docker.running", "layers", "value", text="{docker.running}/{docker.total}", label="docker.running", icon="layers"),
        preset("docker.updates", "download", "value", text="{docker.updates}", label="docker.updates", icon="download"),
        button("docker.restart_a_container", "refresh", "docker.power", what="restart", container=""),
    ]

    async def start(self):
        self.problem = None
        self.containers = []
        self.samples = {}
        self.session = None
        self.images = {}
        self.updates = await self.storage.get("updates", {})
        self.checking = None
        self._publish()

    async def stop(self):
        await self._stop_checking()
        await self._close()

    async def configure(self):
        await self._stop_checking()
        await self._close()
        self.samples = {}

    async def _close(self):
        if self.session:
            await self.session.close()
            self.session = None

    def _busy(self):
        return self.checking is not None and not self.checking.done()

    async def _stop_checking(self):
        task, self.checking = self.checking, None
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    def status(self):
        if self.problem is None:
            return None
        return self.t({"address": "docker.check_the_host", "denied": "docker.cant_open_the_socket", "not_docker": "docker.not_docker",
                       "server": "docker.server_error"}.get(self.problem, "docker.isnt_answering"))

    async def _call(self, method, path, params=None, timeout=TIMEOUT, raw=False):
        found = endpoint(self.config.get("host"))
        if not found:
            raise DockerError("address")
        make, base = found
        if self.session is None:
            self.session = aiohttp.ClientSession(connector=make() if make else None, timeout=TIMEOUT)
        try:
            async with self.session.request(method, base + path, params=params, allow_redirects=False, timeout=timeout) as r:
                if r.status == 404:
                    raise DockerError("missing")
                if r.status in (401, 403):
                    raise DockerError("refused")
                if r.status >= 400:
                    raise DockerError("server")
                if method != "GET" or r.status in (204, 304):
                    return None
                if raw:
                    return await read_capped(r, LOG_BYTES)
                try:
                    return await r.json(content_type=None)
                except ValueError:
                    raise DockerError("not_docker") from None
        except DockerError:
            raise
        except aiohttp.ClientConnectorError as e:
            raise DockerError("denied" if getattr(e.os_error, "errno", None) == errno.EACCES else "off") from None
        except BAD:
            raise DockerError("off") from None

    def _shown(self):
        usage = getattr(self.host, "usage", None)
        return usage is None or self.id not in usage.used or usage.whole(self.id) or usage.reads(self.id, "containers")

    async def poll(self):
        try:
            found = await self._call("GET", "/containers/json", {"all": "1"})
            if not isinstance(found, list):
                raise DockerError("not_docker")
            containers = [c for n in found if (c := shape(n))]
            self.images = {n["Id"][:12]: (n["ImageID"], str(n.get("Image") or "")) for n in found if shape(n) and isinstance(n.get("ImageID"), str)}
            running = [c for c in containers if c["state"] == "running"][:MAX_STATS] if self._shown() else []
            raws = await asyncio.gather(*(self._call("GET", f"/containers/{c['id']}/stats", {"stream": "false", "one-shot": "true"})
                                          for c in running), return_exceptions=True)
            samples = {}
            for c, raw in zip(running, raws):
                if isinstance(raw, dict):
                    c["cpu"] = cpu_percent(raw, self.samples.get(c["id"]) or {"cpu_stats": raw.get("precpu_stats") or {}})
                    c["mem"], c["mem_limit"] = memory(raw)
                    samples[c["id"]] = {"cpu_stats": raw.get("cpu_stats")}
            self.samples = samples
            order = {"running": 0, "restarting": 1, "paused": 2}
            self.containers = sorted(containers, key=lambda c: (order.get(c["state"], 3), c["name"].lower()))
            self.problem = None
            self._look_for_updates()
        except DockerError as e:
            self.problem = "not_docker" if e.kind == "missing" else e.kind
            self.containers = []
        self._publish()

    def _look_for_updates(self):
        if self._busy() or not self.config.get("updates", True):
            return
        now = time.time()
        due = {image: cid for cid, image in self.images.items() if not 0 <= now - self.updates.get("|".join(image), {}).get("at", 0) < UPDATE_EVERY}
        if due:
            self.checking = asyncio.create_task(self._check(due))

    async def _check(self, due):
        latest, found = {}, {}
        for image, cid in due.items():
            key = "|".join(image)
            try:
                found[key] = {"new": await self._outdated(cid, *image, latest), "at": time.time()}
            except (DockerError, AttributeError, TypeError):
                found[key] = {"new": self.updates.get(key, {}).get("new"), "at": time.time() - UPDATE_EVERY + UPDATE_RETRY, "failed": True}
        used = {"|".join(image) for image in self.images.values()}
        self.updates = {k: v for k, v in {**self.updates, **found}.items() if k in used}
        self.checking = None
        self._publish()
        await self.storage.set("updates", self.updates)

    async def _outdated(self, cid, image_id, name, latest):
        """Whether the registry has another image under the tag this container came from. None when nothing can tell."""
        if name.startswith("sha256:"):  # the tag has moved to a newer image since the container was created
            name = ((await self._call("GET", f"/containers/{cid}/json") or {}).get("Config") or {}).get("Image")
        if not isinstance(name, str) or not IMAGE.fullmatch(name) or name.startswith("sha256:"):
            return None
        have = (await self._call("GET", f"/images/{image_id}/json") or {}).get("RepoDigests") or []
        if not have:
            return None
        if name not in latest:
            try:
                got = await self._call("GET", f"/distribution/{name}/json", timeout=REGISTRY_TIMEOUT)
                latest[name] = got["Descriptor"]["digest"]
            except (DockerError, KeyError, TypeError):
                latest[name] = None
        if not latest[name]:
            raise DockerError("registry")
        return latest[name] not in {str(d).rpartition("@")[2] for d in have}

    def _publish(self):
        on = self.config.get("updates", True)
        known = {cid: self.updates.get("|".join(image), {}) for cid, image in self.images.items()} if on else {}
        for c in self.containers:
            c["update"] = known.get(c["id"], {}).get("new") is True
        running = sum(c["state"] == "running" for c in self.containers)
        self.publish({"connected": self.problem is None, "problem": self.problem or "", "containers": self.containers,
                      "total": len(self.containers), "running": running, "stopped": len(self.containers) - running,
                      "unhealthy": sum(c["health"] == "unhealthy" for c in self.containers),
                      "updates": sum(c["update"] for c in self.containers), "looking": on, "checking": self._busy(),
                      "unchecked": sum(bool(known.get(c["id"], {}).get("failed")) for c in self.containers)})

    def routes(self):
        return [("GET", "containers", self._containers_route), ("GET", "logs", self._logs_route)]

    async def _containers_route(self, _):
        return web.json_response([{"value": c["name"], "label": c["name"], "icon": "layers"} for c in self.containers])

    async def _logs_route(self, req):
        if req["role"] == "view":
            raise web.HTTPForbidden()
        name = req.query.get("container", "")
        if not NAME.fullmatch(name):
            raise web.HTTPBadRequest()
        try:
            raw = await self._call("GET", f"/containers/{name}/logs", {"stdout": "1", "stderr": "1", "timestamps": "1", "tail": str(LOG_LINES)}, raw=True)
        except DockerError as e:
            return web.json_response({"lines": [], "error": self.t({"missing": "docker.container_not_found", "off": "docker.isnt_answering",
                                                                    "denied": "docker.cant_open_the_socket"}.get(e.kind, "docker.cant_read_logs"))})
        return web.json_response({"lines": log_lines(raw or b"")})

    @action("check_updates", "docker.check_for_updates", icon="download", short="docker.check_for_updates")
    async def check_updates(self):
        if not self.config.get("updates", True):
            raise RuntimeError(self.t("docker.updates_are_off"))
        if not self._busy():
            self.updates = {k: {**v, "at": 0} for k, v in self.updates.items()}
            self.refresh()

    @action("power", "docker.start_stop_or_restart", icon="refresh", fields=[
        CONTAINER,
        field("what", "docker.what_to_do", kind="select", default="restart", choices=[
            ["restart", "docker.restart"], ["stop", "docker.stop"], ["start", "docker.start"]]),
    ])
    async def power(self, container="", what="restart"):
        name = str(container or "").strip()
        if not NAME.fullmatch(name):
            raise RuntimeError(self.t("docker.pick_a_container"))
        if what not in WHAT:
            raise RuntimeError(self.t("docker.docker_refused"))
        try:
            await self._call("POST", f"/containers/{quote(name, safe='')}/{what}", timeout=POWER_TIMEOUT)
        except DockerError as e:
            raise RuntimeError(self.t({"missing": "docker.container_not_found", "refused": "docker.docker_refused",
                                       "off": "docker.isnt_answering", "denied": "docker.cant_open_the_socket"}
                                      .get(e.kind, "docker.docker_refused"))) from None
        self.refresh()

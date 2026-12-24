import asyncio
import errno
import re
import sys
from urllib.parse import quote, urlsplit

import aiohttp
from aiohttp import web

from dashhub.api import Plugin, action, button, field, preset

DEFAULT = "npipe:////./pipe/docker_engine" if sys.platform == "win32" else "unix:///var/run/docker.sock"
TIMEOUT = aiohttp.ClientTimeout(total=8)
POWER_TIMEOUT = aiohttp.ClientTimeout(total=45)  # docker waits 10 s for a container to stop before it kills it
MAX_STATS = 40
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
            "cpu": None, "mem": None, "mem_limit": None}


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
    ]
    widgets = [
        dict(type="docker.containers", may=["docker.power"], label="docker.containers", icon="layers", w=6, h=4, fields=[
            field("only_running", "docker.only_running", kind="bool", default=False),
        ]),
    ]
    presets = [
        preset("docker.running", "layers", "value", text="{docker.running}/{docker.total}", label="docker.running", icon="layers"),
        button("docker.restart_a_container", "refresh", "docker.power", what="restart", container=""),
    ]

    async def start(self):
        self.problem = None
        self.containers = []
        self.samples = {}
        self.session = None
        self._publish()

    async def stop(self):
        await self._close()

    async def configure(self):
        await self._close()
        self.samples = {}

    async def _close(self):
        if self.session:
            await self.session.close()
            self.session = None

    def status(self):
        if self.problem is None:
            return None
        return self.t({"address": "docker.check_the_host", "denied": "docker.cant_open_the_socket", "not_docker": "docker.not_docker",
                       "server": "docker.server_error"}.get(self.problem, "docker.isnt_answering"))

    async def _call(self, method, path, params=None, timeout=TIMEOUT):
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
        except DockerError as e:
            self.problem = "not_docker" if e.kind == "missing" else e.kind
            self.containers = []
        self._publish()

    def _publish(self):
        running = sum(c["state"] == "running" for c in self.containers)
        self.publish({"connected": self.problem is None, "problem": self.problem or "", "containers": self.containers,
                      "total": len(self.containers), "running": running, "stopped": len(self.containers) - running,
                      "unhealthy": sum(c["health"] == "unhealthy" for c in self.containers)})

    def routes(self):
        return [("GET", "containers", self._containers_route)]

    async def _containers_route(self, _):
        return web.json_response([{"value": c["name"], "label": c["name"], "icon": "layers"} for c in self.containers])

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

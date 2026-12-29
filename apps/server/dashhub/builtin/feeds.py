import asyncio
import json
import math
import re
import ssl
import time
from datetime import date, timedelta

import aiohttp
import quickjs

from ..core import i18n
from ..api import Plugin, action, button, field
from ..core.logic import render

TOKEN = re.compile(r"\[([^\]]*)\]|([^.\[\]]+)")
OPS = ("sum", "avg", "min", "max", "count", "first", "last", "reverse")
SUFFIX = re.compile(r"^(.*?)\s*\|\s*(" + "|".join(OPS) + r")\s*$", re.S)
COND = re.compile(r"^\s*([\w.-]+)\s*(!=|!~|>=|<=|=|~|>|<)\s*(.*?)\s*$")
DAYS = re.compile(r"\{today(?:([+-])(\d{1,4}))?\}")
METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]
SETTLE = 1.5
# Settings > API: default, lowest and highest value of each limit.
LIMITS = {"timeout": (15, 1, 300), "answer_mb": (4, 1, 200), "value_kb": (150, 10, 10_000), "script_seconds": (1, 0.1, 60),
          "script_mb": (64, 8, 2048), "min_every": (5, 1, 3600), "open_gap": (10, 0, 3600)}


class Safe(ValueError):
    pass


def explain(error):
    """A short message for any failure of a request. Never the address, the headers or the body, which may hold a key."""
    if isinstance(error, Safe):
        return str(error)
    if isinstance(error, aiohttp.InvalidURL):
        key = "core.api_url_invalid"
    elif isinstance(error, (asyncio.TimeoutError, aiohttp.ServerTimeoutError)):
        key = "core.api_timeout"
    elif isinstance(error, (aiohttp.ClientSSLError, ssl.SSLError)):
        key = "core.api_tls"
    elif isinstance(error, aiohttp.TooManyRedirects):
        key = "core.api_redirects"
    elif isinstance(error, (aiohttp.ClientConnectionError, OSError)):
        key = "core.api_unreachable"
    elif isinstance(error, aiohttp.ClientError):
        key = "core.api_request_failed"
    else:
        key = "core.api_failed"
    return i18n.t(key)


def limits(raw=None):
    raw = raw if isinstance(raw, dict) else {}
    out = {}
    for key, (default, lo, hi) in LIMITS.items():
        v = raw.get(key)
        out[key] = min(max(float(v), lo), hi) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else default
    return out


def _n(v):
    return f"{v:g}"


def _number(v):
    if isinstance(v, bool) or v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _items(node):
    return list(node.values()) if isinstance(node, dict) else node if isinstance(node, list) else []


def _get(node, key):
    if isinstance(node, dict):
        return node.get(key)
    if isinstance(node, list) and re.fullmatch(r"-?\d+", key) and -len(node) <= int(key) < len(node):
        return node[int(key)]
    return None


def _match(item, cond):
    m = COND.match(cond)
    if not m:
        raise Safe(i18n.t("core.api_bad_filter", filter=cond))
    key, op, want = m.groups()
    have = extract(item, key)
    if op in ("~", "!~"):
        return (re.search(want, "" if have is None else str(have), re.I) is not None) == (op == "~")
    a, b = _number(have), _number(want)
    if op in ("=", "!="):
        same = a == b if a is not None and b is not None else str(have).lower() == want.lower()
        return same == (op == "=")
    return a is not None and b is not None and {">": a > b, "<": a < b, ">=": a >= b, "<=": a <= b}[op]


def _combine(value, op):
    items = value if isinstance(value, list) else [] if value is None else [value]
    if op == "reverse":
        return items[::-1]
    if op == "count":
        return len(items)
    if op in ("first", "last"):
        return (items[0] if op == "first" else items[-1]) if items else None
    nums = [n for n in map(_number, items) if n is not None]
    if not nums:
        return 0 if op == "sum" else None
    out = {"sum": sum(nums), "avg": sum(nums) / len(nums), "min": min(nums), "max": max(nums)}[op]
    return int(out) if float(out).is_integer() else round(out, 4)


def extract(data, expr):
    expr = (expr or "").strip()
    op = None
    m = SUFFIX.match(expr)
    if m:
        expr, op = m.group(1), m.group(2)
    nodes, many = [data], False
    for cond, key in TOKEN.findall(expr):
        key = key.strip()
        if cond:
            nodes = [x for n in nodes for x in (n if isinstance(n, list) else [n]) if _match(x, cond)]
            many = True
        elif key == "*":
            nodes = [x for n in nodes for x in _items(n)]
            many = True
        elif key:
            nodes = [_get(n, key) for n in nodes]
            if many:
                nodes = [n for n in nodes if n is not None]
    value = nodes if many else nodes[0]
    return _combine(value, op) if op else value


def mapping(text):
    out = []
    for line in str(text or "").splitlines():
        name, eq, expr = line.partition("=")
        if eq and name.strip() and not name.strip().startswith("#"):
            out.append((name.strip(), expr.strip()))
    return out


def _compile(body):
    return quickjs.Function("run", "function run(raw) { const data = JSON.parse(raw); const out = (function (data) {\n"
                            + body + "\n})(data); return out === undefined ? 'null' : JSON.stringify(out); }")


def script(data, code, limit=None):
    code, limit = str(code or "").strip(), limit or limits()
    if not code:
        return data
    try:
        try:
            fn = _compile(code if re.search(r"\breturn\b", code) else f"return ({code});")
        except quickjs.JSException:
            fn = _compile(code)
        fn.set_time_limit(limit["script_seconds"])
        fn.set_memory_limit(int(limit["script_mb"]) << 20)
        return json.loads(fn(json.dumps(data, ensure_ascii=False)))
    except quickjs.JSException as e:
        text = str(e).splitlines()[0]
        raise Safe(i18n.t("core.api_script_timeout", seconds=_n(limit["script_seconds"])) if "interrupted" in text
                   else i18n.t("core.api_script_error", error=re.sub(r"\S+://\S+", "...", text)[:120]))


def shape(data, source, limit=None):
    if source.get("mode") == "js":
        return script(data, source.get("script"), limit)
    value = extract(data, source.get("path"))
    fields = mapping(source.get("map"))
    if fields:
        one = lambda item: {name: extract(item, expr) for name, expr in fields}
        value = [one(item) for item in value] if isinstance(value, list) and not source.get("whole") else one(value)
    return value


def fill(template, state):
    def day(m):
        shift = int(m.group(2) or 0) * (-1 if m.group(1) == "-" else 1)
        return (date.today() + timedelta(days=shift)).isoformat()
    text = DAYS.sub(day, str(template or "")).replace("{now}", str(int(time.time())))
    return render(text, state)


def sources(cfg):
    return [s for s in cfg.get("apis", []) if s.get("url") and s.get("enabled", True)]


class Feeds(Plugin):
    id = "api"
    name = "core.api_requests"
    icon = "globe"
    description = "core.api_requests_description"
    interval = 1
    presets = [button("core.run_an_api_request", "send", "api.run", source=""), button("core.refresh_api_data", "refresh", "api.refresh", source="")]

    async def start(self):
        self.values, self.health, self.due, self.busy, self.opened, self.seen = {}, {}, {}, set(), {}, {}

    def limits(self):
        return limits((getattr(self.host, "settings", None) or {}).get("api_limits"))

    async def request(self, source):
        state = self.host.state
        try:
            headers = json.loads(fill(source.get("headers"), state) or "{}")
        except ValueError:
            raise Safe(self.t("core.api_headers_json"))
        if not isinstance(headers, dict):
            raise Safe(self.t("core.api_headers_json"))
        method = source.get("method") if source.get("method") in METHODS else "GET"
        body = fill(source.get("body"), state) if method != "GET" else ""
        started, limit = time.monotonic(), self.limits()
        async with self.http.request(method, fill(source["url"], state), headers={k: str(v) for k, v in headers.items()},
                                     data=body.encode() if body else None, timeout=aiohttp.ClientTimeout(total=limit["timeout"])) as r:
            raw, status = bytearray(), r.status
            async for chunk in r.content.iter_chunked(65536):
                raw += chunk
                if len(raw) > limit["answer_mb"] * 1_000_000:
                    raise Safe(self.t("core.api_answer_too_large", size=_n(limit["answer_mb"])))
        text = raw.decode("utf-8", "replace")
        try:
            data = json.loads(text)
        except ValueError:
            data = text
        return {"status": status, "ms": round((time.monotonic() - started) * 1000), "data": data, "text": text,
                "size": len(raw), "headers": dict(r.headers)}

    async def fetch(self, source):
        name, sid, status = source.get("name") or source["id"], source["id"], 0
        self.busy.add(sid)
        try:
            answer = await self.request(source)
            status = answer["status"]
            if status >= 400:
                raise Safe(self.t("core.api_status", status=answer["status"]))
            limit = self.limits()
            value = await asyncio.to_thread(shape, answer["data"], source, limit)
            if len(json.dumps(value, ensure_ascii=False)) > limit["value_kb"] * 1000:
                raise Safe(self.t("core.api_value_too_large", size=_n(limit["value_kb"])))
            self.values[name] = value
            self.health[name] = {"ok": True, "at": time.time(), "ms": answer["ms"], "status": status}
        except Exception as e:
            self.health[name] = {"ok": False, "at": time.time(), "status": status, "error": explain(e)}
        finally:
            self.busy.discard(sid)
        self.publish(dict(self.values))
        self.publish(dict(self.health), part="status")

    def launch(self, source):
        if source["id"] not in self.busy:
            asyncio.create_task(self.fetch(source))

    async def poll(self):
        now, live, limit = time.monotonic(), sources(self.host.deck), self.limits()
        names = {s.get("name") or s["id"] for s in live}
        if set(self.values) - names or set(self.health) - names:
            self.values = {k: v for k, v in self.values.items() if k in names}
            self.health = {k: v for k, v in self.health.items() if k in names}
            self.publish(dict(self.values))
            self.publish(dict(self.health), part="status")
        for source in live:
            if source.get("manual"):
                continue
            every = _number(source.get("every")) or 0
            # A new or edited request runs soon instead of waiting for its next turn, once the owner stops typing.
            seen = json.dumps(source, sort_keys=True)
            if self.seen.get(source["id"]) != seen:
                self.seen[source["id"]] = seen
                self.due[source["id"]] = now + SETTLE
                continue
            if now >= self.due.get(source["id"], float("inf")):
                self.due[source["id"]] = now + max(every, limit["min_every"]) if every else float("inf")
                self.launch(source)
        return None

    def opened_page(self, page_id):
        page = next((p for p in self.host.deck.get("pages", []) if p.get("id") == page_id), None)
        if not page:
            return
        text, now, gap = json.dumps(page.get("widgets", [])), time.monotonic(), self.limits()["open_gap"]
        for source in sources(self.host.deck):
            name = source.get("name") or source["id"]
            if source.get("open") and not source.get("manual") and f"api.{name}" in text and now - self.opened.get(source["id"], -math.inf) >= gap:
                self.opened[source["id"]] = now
                self.launch(source)

    @action("refresh", "core.refresh_api_data", icon="refresh", fields=[
        field("source", "core.api_source_name", help="core.api_source_name_help"),
    ])
    async def refresh(self, source=""):
        wanted = str(source or "").strip()
        chosen = [s for s in sources(self.host.deck) if wanted in (s.get("name"), s["id"]) or not (wanted or s.get("manual"))]
        if wanted and not chosen:
            raise ValueError(self.t("core.api_no_source", name=wanted))
        await asyncio.gather(*(self.fetch(s) for s in chosen if s["id"] not in self.busy))

    @action("run", "core.run_an_api_request", icon="send", fields=[field("source", "core.api_source_name", kind="api")])
    async def run(self, source=""):
        wanted = str(source or "").strip()
        found = next((s for s in self.host.deck.get("apis", []) if wanted and wanted in (s.get("name"), s.get("id"))), None)
        if found is None:
            raise ValueError(self.t("core.api_no_source", name=wanted))
        if not found.get("url") or found.get("enabled") is False:
            raise ValueError(self.t("core.api_request_off", name=found["name"]))
        if found["id"] not in self.busy:
            await self.fetch(found)
        health = self.health.get(found["name"], {})
        if not health.get("ok", True):
            raise RuntimeError(health.get("error"))

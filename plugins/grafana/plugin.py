import asyncio
import json
import math
import re
import time
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, unquote, urlsplit

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.toolkit.address import server_url
from dashhub.api import Plugin, action, field, preset, read_capped

from . import query, shape

BAD = (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, TypeError, AttributeError, LookupError, ArithmeticError)
TIMEOUT = aiohttp.ClientTimeout(total=30, sock_connect=5)
MAX_BODY = 8 * 1024 * 1024
UID = re.compile(r"[A-Za-z0-9_-]{1,64}")
RANGES = ("now-15m", "now-1h", "now-3h", "now-6h", "now-24h", "now-7d", "now-30d", "now/d")
POINTS = 240
AT_ONCE = 6
KEEP = {"view": 5, "rules": 8, "options": 60, "board": 60, "sources": 300}
MAX_KEPT = 300
MAX_ALERTS = 100
MAX_REPEATS = 50
MAX_RULES = 300
SLOTS = 8
STATES = ("firing", "error", "pending", "nodata", "ok", "paused")
SCALES = {"bytes": (1024, "B"), "decbytes": (1000, "B"), "bits": (1024, "b"), "decbits": (1000, "b"), "Bps": (1000, "B/s"), "binBps": (1024, "B/s"), "bps": (1000, "b/s"),
          "binbps": (1024, "b/s"), "hertz": (1000, "Hz"), "watt": (1000, "W"), "kwatt": (1000, "kW"), "watth": (1000, "Wh"), "kwatth": (1000, "kWh")}
SHOWN = {"lines": "timeseries", "stat": "stat", "gauge": "gauge", "bargauge": "bargauge", "pie": "piechart", "table": "table", "states": "state-timeline"}
SIGNS = {"celsius": "°C", "fahrenheit": "°F", "humidity": "%", "volt": "V", "amp": "A", "ms": "ms", "reqps": "req/s", "ops": "ops/s", "rotrpm": "rpm", "pressurehpa": "hPa", "ppm": "ppm", "dB": "dB"}

PANEL = field("panel", "grafana.panel", kind="remote", url="/p/grafana/panels?dashboard={dashboard}")
DASHBOARD = field("dashboard", "grafana.dashboard", kind="remote", url="/p/grafana/dashboards", help="grafana.dashboard_help")
VARS = field("vars", "grafana.variables", kind="remote", multi=True, url="/p/grafana/variables?dashboard={dashboard}", help="grafana.variables_help")
RANGE = field("range", "grafana.range", kind="select", default="", choices=[["", "grafana.range_dashboard"]] + [
    [r, "grafana.range_" + r.replace("now-", "").replace("now/d", "today")] for r in RANGES])
EVERY = field("every", "grafana.every", kind="select", default="30", choices=[["10", "10 s"], ["30", "30 s"], ["60", "1 min"], ["300", "5 min"]])
READINGS = "/p/grafana/readings?dashboard={dashboard}&panel={panel}"
SHOW = field("show", "grafana.show", kind="select", default="", help="grafana.show_help", choices=[["", "grafana.as_in_grafana"]] + [[k, f"grafana.show_{k}"] for k in SHOWN])
PALETTE = field("palette", "grafana.palette", kind="palette", default="")
COLORS = field("colors", "grafana.colors", kind="namecolors", url=READINGS, help="grafana.colors_help")
LINES = [
    field("shape", "grafana.shape", kind="select", default="", choices=[["", "grafana.as_in_grafana"]] + [[k, f"grafana.shape_{k}"] for k in ("straight", "smooth", "steps", "bars", "points")]),
    field("stroke", "grafana.stroke", kind="select", default="", choices=[["thin", "grafana.stroke_thin"], ["", "grafana.stroke_normal"], ["thick", "grafana.stroke_thick"]]),
    field("fill", "grafana.fill", kind="select", default="", choices=[["", "grafana.as_in_grafana"], ["0", "grafana.fill_none"], ["15", "grafana.fill_light"], ["45", "grafana.fill_strong"]]),
    field("legend", "grafana.legend", kind="select", default="", choices=[["", "grafana.as_in_grafana"], ["show", "grafana.legend_show"], ["hide", "grafana.legend_hide"]])]


def slot_fields(n):
    more = {} if n == 1 else {"when": f"dashboard{n - 1}"}
    return [field(f"dashboard{n}", "grafana.auto_value", kind="remote", url="/p/grafana/dashboards", **more, **({"help": "grafana.auto_value_help"} if n == 1 else {})),
            field(f"panel{n}", "grafana.panel", kind="remote", url=f"/p/grafana/panels?dashboard={{dashboard{n}}}", when=f"dashboard{n}"),
            field(f"reading{n}", "grafana.value", kind="remote", url=f"/p/grafana/readings?dashboard={{dashboard{n}}}&panel={{panel{n}}}", when=f"dashboard{n}"),
            field(f"name{n}", "grafana.auto_name", when=f"dashboard{n}")]


def slug(text):
    return re.sub(r"\W+", "_", str(text)).strip("_").lower()[:80]


class GrafanaError(Exception):
    def __init__(self, kind, detail=""):
        super().__init__(kind)
        self.kind, self.detail = kind, detail


def chosen(values):
    out = {}
    for v in values or []:
        name, _, value = str(v.get("value") if isinstance(v, dict) else v).partition("=")
        if name:
            out.setdefault(name, []).append(value)
    return out


def flat(panels):
    for p in panels or []:
        if p.get("type") == "row":
            yield from flat(p.get("panels"))
        else:
            yield p


def box(panel):
    at = panel.get("gridPos") or {}
    return [max(low, int(at.get(k) or 0)) for k, low in (("x", 0), ("y", 0), ("w", 1), ("h", 1))]


def selected(entry):
    return entry["options"] if entry["values"] == [query.ALL] else entry["values"]


def scoped(scope, only):
    return {**scope, **{name: {**scope[name], "values": [value]} for name, value in only.items() if name in scope}}


def copies(repeat, scope):
    entry = scope.get(repeat) if isinstance(repeat, str) else None
    values = selected(entry)[:MAX_REPEATS] if entry else []
    return [{repeat: v} for v in values] or [{}]


def copy_id(number, only):
    return "~".join([str(number), *(f"{name}={quote(v, safe='')}" for name, v in only.items())])


def spread(panels, scope):
    out, down = [], 0
    for p in panels:
        x, y, w, h = box(p)
        found = copies(p.get("repeat"), scope)
        columns = 1
        if p.get("repeat") and p.get("repeatDirection") != "v" and found != [{}]:
            columns = min(len(found), max(1, int(p.get("maxPerRow") or 4)))
            x, w = 0, 24 // columns
        out += [(p, only, x + n % columns * w, y + down + n // columns * h, w, h) for n, only in enumerate(found)]
        down += ((len(found) - 1) // columns) * h
    return out


def sections(panels, scope):
    out, now = [], {"title": "", "closed": False, "panels": []}
    for p in sorted((p for p in panels or [] if isinstance(p, dict)), key=lambda p: (box(p)[1], box(p)[0])):
        if p.get("type") != "row":
            now["panels"].append(p)
            continue
        out.append(now)
        now = {"title": str(p.get("title") or ""), "closed": bool(p.get("collapsed")), "panels": list(p.get("panels") or []), "repeat": p.get("repeat")}
    out.append(now)
    found = []
    for s in out:
        inside = sorted((p for p in s["panels"] if isinstance(p, dict)), key=lambda p: (box(p)[1], box(p)[0]))
        top = min((box(p)[1] for p in inside), default=0)
        for row in copies(s.get("repeat"), scope) if inside else ():
            seen = scoped(scope, row)
            found.append({"title": query.fill(s["title"], seen, "title"), "closed": s["closed"], "panels": [
                {"id": copy_id(p.get("id"), {**row, **only}) if row or only else p.get("id"), "title": query.fill(str(p.get("title") or ""), scoped(seen, only), "title"),
                 "kind": shape.kind_of(p) if p.get("type") else "library", "x": x, "y": y - top, "w": min(w, 24), "h": h} for p, only, x, y, w, h in spread(inside, seen)]})
    return found


def stamp(text):
    try:
        return int(datetime.fromisoformat(re.sub(r"\.\d+", "", str(text)).replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


def alert(a):
    labels, notes = a.get("labels") or {}, a.get("annotations") or {}
    name = str(labels.get("rulename") or labels.get("alertname") or "")
    tags = [str(v) for k, v in labels.items() if k not in ("alertname", "rulename", "grafana_folder", "severity", "ref_id", "datasource_uid") and not k.startswith("__")]
    return {"id": str(a.get("fingerprint") or name), "name": name[:120], "summary": str(notes.get("summary") or notes.get("description") or ", ".join(tags))[:300],
            "severity": str(labels.get("severity") or labels.get("priority") or "")[:30], "folder": str(labels.get("grafana_folder") or "")[:80], "since": stamp(a.get("startsAt"))}


def rule_of(rule, folder, group):
    health = str(rule.get("health") or "")
    state = "paused" if rule.get("isPaused") else rule.get("state") if rule.get("state") in ("firing", "pending") else {"error": "error", "err": "error", "nodata": "nodata"}.get(health, "ok")
    first = min(filter(None, (stamp(a.get("activeAt")) for a in rule.get("alerts") or [])), default=None)
    return {"id": str(rule.get("uid") or f"{folder}/{group}/{rule.get('name')}"), "name": str(rule.get("name") or "")[:120], "folder": folder[:80], "state": state,
            "since": first if state in ("firing", "pending") else None}


def reading(items, name):
    return next((i for i in items if i["name"] == name), None) if name else items[0] if items else None


def spoken(item):
    v, unit = item["value"], str(item.get("unit") or "")
    if item.get("text") or not shape.is_number(v):
        return str(item.get("text") or ("–" if v is None else v))
    if unit in ("percent", "percentunit"):
        return keyart.fmt(v * (100 if unit == "percentunit" else 1), "percent")
    if unit in SCALES:
        base, sign = SCALES[unit]
        power = min(4, int(math.log(abs(v), base))) if abs(v) >= base else 0
        return f"{keyart.fmt(v / base ** power)} {('', 'K' if base == 1024 else 'k', 'M', 'G', 'T')[power]}{sign}"
    if unit in ("s", "m", "h", "d", "dtdurations"):
        return keyart.fmt(v * query.SECONDS.get(unit, 1), "duration")
    return keyart.fmt(v, unit=SIGNS.get(unit, unit[7:] if unit.startswith("suffix:") else ""))


class Grafana(Plugin):
    id = "grafana"
    scope = "network"
    name = "grafana.name"
    description = "grafana.description"
    icon = "grafana"
    opt_in = True
    on_demand = True
    setup_help = "grafana.token_help"
    interval = 30
    stream_deck_support = {"grafana.alerts": "simple", "grafana.value": "simple", "grafana.rules": "simple"}
    settings = [
        field("url", "grafana.address", required=True, help="grafana.address_help"),
        field("token", "grafana.token", kind="secret", setup=True, help="grafana.token_help"),
        field("insecure", "grafana.self_signed", kind="bool", default=False, help="grafana.self_signed_help"),
        field("notify", "grafana.notify", kind="bool", default=False, help="grafana.notify_help"),
        *(f for n in range(1, SLOTS + 1) for f in slot_fields(n)),
    ]
    widgets = [
        dict(type="grafana.dashboard", may=[], label="grafana.a_dashboard", icon="grafana", w=10, h=8, fields=[DASHBOARD, VARS, RANGE, EVERY, PALETTE, *LINES]),
        dict(type="grafana.panel", may=[], label="grafana.a_panel", icon="chart", w=6, h=4, fields=[
            DASHBOARD, PANEL, SHOW,
            field("label", "grafana.title", help="grafana.title_help"), VARS, RANGE, EVERY, PALETTE, COLORS, *LINES]),
        dict(type="grafana.alerts", may=[], label="grafana.alerts", icon="alert", w=4, h=4, fields=[]),
        dict(type="grafana.value", may=[], label="grafana.a_value", icon="pulse", w=3, h=2, fields=[
            DASHBOARD, PANEL, field("reading", "grafana.value", kind="remote", url=READINGS, help="grafana.value_help"),
            field("design", "grafana.design", kind="variant", default="", choices=[["", "grafana.design_curve"], ["number", "grafana.design_number"], ["gauge", "grafana.show_gauge"], ["bar", "grafana.design_bar"]]),
            field("label", "grafana.title", help="grafana.title_help"), VARS, RANGE, EVERY, field("color", "grafana.color", kind="inkcolor", help="grafana.color_help")]),
        dict(type="grafana.rules", may=[], label="grafana.rules", icon="check", w=4, h=4, fields=[
            field("rules", "grafana.rules", kind="remote", multi=True, url="/p/grafana/rulelist", help="grafana.rules_help")]),
    ]
    presets = [preset("grafana.firing_count", "alert", "value", text="{grafana.firing}", label="grafana.firing_count", icon="alert")]

    async def start(self):
        self.problem, self.alerts, self.known = "" if self.config.get("url") else "setup", [], None
        self.keys, self.keys_at = {}, 0
        self.values, self.titles, self.rule_states, self.shown = {}, {}, {}, (None, False)
        self.kept, self.gate = OrderedDict(), asyncio.Semaphore(AT_ONCE)
        self._publish()

    async def stop(self):
        for _, task in self.kept.values():
            task.cancel()
        self.kept.clear()

    async def configure(self):
        await self.stop()
        self.known = None

    def wanted(self):
        return bool(self.config.get("notify"))

    def status(self):
        if not self.problem:
            return None
        key = {"setup": "url", "address": "url", "insecure": "url", "auth": "token", "rights": "token", "cert": "insecure"}.get(self.problem)
        text = self._message(self.problem)
        return ("error", text, key) if key else ("error", text)

    def _message(self, kind, detail=""):
        text = self.t({"setup": "grafana.enter_the_address", "address": "grafana.check_the_address", "insecure": "grafana.use_https", "auth": "grafana.token_refused",
                       "rights": "grafana.token_lacks_rights", "cert": "grafana.untrusted_certificate", "redirect": "grafana.server_redirects", "not_grafana": "grafana.not_grafana",
                       "missing": "grafana.not_found", "source": "grafana.source_not_found", "server": "grafana.server_error", "query": "grafana.query_failed",
                       "range": "grafana.bad_range"}.get(kind, "grafana.isnt_answering"))
        return f"{text} {detail}".strip()

    async def _call(self, method, path, body=None):
        text = str(self.config.get("url") or "").strip()
        base, token = server_url(text), str(self.config.get("token") or "").strip()
        if not base:
            raise GrafanaError("insecure" if text.startswith("http://") and urlsplit(text).hostname else "address" if text else "setup")
        if token and not re.fullmatch(r"[\x21-\x7e]{8,2000}", token):
            raise GrafanaError("auth")
        headers = {"Accept": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})}
        try:
            # never follow a redirect: it could carry the token to another server
            async with self.http.request(method, base + path, headers=headers, json=body, allow_redirects=False, timeout=TIMEOUT,
                                         ssl=False if self.config.get("insecure") else True) as r:
                if r.status in (401, 403, 404) or 300 <= r.status < 400:
                    raise GrafanaError({401: "auth", 403: "rights", 404: "missing"}.get(r.status, "redirect"))
                raw = await read_capped(r, MAX_BODY)
                if len(raw) > MAX_BODY:
                    raise GrafanaError("server")
                try:
                    # shortcut: a big answer is parsed on the event loop up to 256 KB, in a thread past that
                    found = json.loads(raw) if len(raw) < 262144 else await asyncio.to_thread(json.loads, raw)
                except ValueError:
                    raise GrafanaError("server" if r.status >= 400 else "not_grafana") from None
                if r.status >= 400 and not (isinstance(found, dict) and "results" in found):
                    raise GrafanaError("query" if path == "/api/ds/query" else "server", str(found.get("message") or "")[:300] if isinstance(found, dict) else "")
                return found
        except GrafanaError:
            raise
        except aiohttp.ClientConnectorCertificateError:
            raise GrafanaError("cert") from None
        except BAD:
            raise GrafanaError("off") from None

    def _expire(self):
        now = time.monotonic()
        for old in [k for k, (until, t) in self.kept.items() if until < now and t.done()]:
            del self.kept[old]

    async def _once(self, kind, key, make):
        key, now = (kind, *key), time.monotonic()
        hit = self.kept.get(key)
        if hit is None or (hit[1].done() and (hit[0] < now or hit[1].cancelled() or hit[1].exception())):
            task = asyncio.ensure_future(make())
            task.add_done_callback(lambda t: t.cancelled() or t.exception())
            # With no question after this one, nothing else would free a whole dashboard.
            task.add_done_callback(lambda t: t.get_loop().call_later(KEEP[kind] + 1, self._expire))
            hit = self.kept[key] = (now + KEEP[kind], task)
            self.kept.move_to_end(key)
            self._expire()
            while len(self.kept) > MAX_KEPT:
                self.kept.popitem(last=False)
        return await asyncio.shield(hit[1])

    async def poll(self):
        try:
            if not isinstance(await self._call("GET", "/api/search?type=dash-db&limit=1"), list):
                raise GrafanaError("not_grafana")
            self.problem = None
        except GrafanaError as e:
            self.problem = "not_grafana" if e.kind == "missing" else e.kind
        if self.problem is None:
            try:
                found = await self._call("GET", "/api/alertmanager/grafana/api/v2/alerts?active=true&silenced=false&inhibited=false")
                self.alerts = sorted((alert(a) for a in found if isinstance(a, dict)), key=lambda a: -(a["since"] or 0)) if isinstance(found, list) else []
                self._announce()
            except GrafanaError as e:
                # A server without Grafana alerting, or a token without the right to read it, still shows its dashboards.
                if e.kind in ("missing", "rights", "auth"):
                    self.alerts = []
        elif self.problem in ("setup", "address", "insecure", "auth"):
            # A Grafana that is only unreachable keeps its last alerts, or an automation would take them for resolved.
            self.alerts = []
        await self._variables()
        self._publish()
        # Only a Stream Deck reads these from here: the screens ask for what they show.
        if self.problem is None and time.monotonic() - self.keys_at < 120:
            placed = list(self.deck_widgets("value", "rules"))
            found = await asyncio.gather(*(self._key_data(w) for w in placed))
            self.keys = {w.get("id"): f for w, f in zip(placed, found)}

    def _read(self, *words):
        usage = getattr(self.host, "usage", None)
        return usage is None or usage.editing() or bool(usage.words.intersection(words))

    async def _variables(self):
        slots = [{"type": "grafana.value", "dashboard": self.config.get(f"dashboard{n}"), "panel": self.config.get(f"panel{n}"), "reading": self.config.get(f"reading{n}"),
                  "name": self.config.get(f"name{n}")} for n in range(1, SLOTS + 1) if self.config.get(f"dashboard{n}") and self.config.get(f"panel{n}")]
        found = await asyncio.gather(*(self._key_data(w) for w in slots)) if slots and self.problem is None and self._read("values") else [None] * len(slots)
        self.values = {}
        for n, (w, got) in enumerate(zip(slots, found), 1):
            item = (got or {}).get("item") or {}
            if got:
                self.titles[w["dashboard"], w["panel"]] = got["title"]
            key = slug(w["name"] or w["reading"] or self.titles.get((w["dashboard"], w["panel"])) or "") or f"value_{n}"
            self.values[f"{key}_{n}" if key in self.values else key] = item.get("text") or item.get("value")
        if self._read("rule", "rules_total", "rules_ok", "rules_failing"):
            try:
                rules = await self._rules() if self.problem is None else None
            except GrafanaError:
                rules = None
            if rules is not None:
                names = {}
                for r in reversed(rules):
                    names[slug(r["name"]) or r["id"]] = r["state"]
                self.rule_states = {"rule": names, "rules_total": len(rules), "rules_ok": sum(r["state"] == "ok" for r in rules),
                                    "rules_failing": sum(r["state"] in ("firing", "error") for r in rules)}

    @action("check", "grafana.check_now", icon="refresh")
    async def check(self):
        self._forget()
        await self.poll()

    @action("annotate", "grafana.annotate", icon="flag", fields=[
        field("dashboard", "grafana.dashboard", kind="remote", url="/p/grafana/dashboards", required=True, help="grafana.editor_help"),
        field("text", "grafana.annotation", required=True)])
    async def annotate(self, dashboard="", text=""):
        if not UID.fullmatch(str(dashboard)) or not str(text).strip():
            raise RuntimeError(self.t("grafana.pick_a_dashboard"))
        await self._write("/api/annotations", {"dashboardUID": str(dashboard), "text": str(text)[:1000], "tags": ["dashhub"], "time": int(time.time() * 1000)})

    @action("silence", "grafana.silence", icon="bell", fields=[
        field("rule", "grafana.rule", kind="remote", url="/p/grafana/rulelist", required=True, help="grafana.editor_help"),
        field("minutes", "grafana.minutes", kind="number", default=60)])
    async def silence(self, rule="", minutes=60):
        try:
            length = min(43200, max(1, float(minutes)))
        except (TypeError, ValueError):
            length = 60
        if not UID.fullmatch(str(rule)):
            raise RuntimeError(self.t("grafana.no_rule"))
        now = datetime.now(timezone.utc)
        await self._write("/api/alertmanager/grafana/api/v2/silences", {
            "matchers": [{"name": "__alert_rule_uid__", "value": str(rule), "isRegex": False, "isEqual": True}], "createdBy": "DashHub", "comment": "DashHub",
            "startsAt": now.isoformat(), "endsAt": (now + timedelta(minutes=length)).isoformat()})
        self.refresh()

    async def _write(self, path, body):
        try:
            await self._call("POST", path, body)
        except GrafanaError as e:
            raise RuntimeError(self.t("grafana.needs_editor") if e.kind == "rights" else self._message(e.kind, e.detail)) from None

    def _forget(self):
        for key in [k for k in self.kept if k[0] in ("view", "rules")]:
            del self.kept[key]

    async def _key_data(self, w):
        try:
            if w["type"] == "grafana.rules":
                return await self._rules(w.get("rules"))
            view = await self._view(str(w.get("dashboard") or ""), str(w.get("panel") or ""), w.get("range") if w.get("range") in RANGES else "", chosen(w.get("vars")), "stat")
            return {"title": view["title"], "item": reading(view.get("items") or [], w.get("reading"))}
        except (GrafanaError, *BAD):
            return None

    def _announce(self):
        ids = {a["id"] for a in self.alerts}
        fresh = [a for a in self.alerts if a["id"] not in self.known] if self.known is not None else []
        self.known = ids
        if not fresh or not self.config.get("notify"):
            return
        if len(fresh) > 3:
            self.notify(self.t("grafana.n_new_alerts", n=len(fresh)), ", ".join(a["name"] for a in fresh[:5]), open={"alerts": True})
        else:
            for a in fresh:
                self.notify(a["name"], a["summary"], open={"alerts": True})

    def _publish(self):
        self.publish({"connected": self.problem is None, "problem": self.problem or "", "alerts": self.alerts[:MAX_ALERTS], "firing": len(self.alerts),
                      **({"values": self.values} if self.values else {}), **self.rule_states})

    def redact(self, key, value):
        # A view-only screen reads the alerts and the rules only when a page shows something of Grafana.
        if key != "grafana" or not isinstance(value, dict):
            return value
        deck = getattr(self.host, "deck", None)
        if self.shown[0] is not deck:
            self.shown = (deck, "grafana." in json.dumps((deck or {}).get("pages")))
        return value if self.shown[1] else {k: v for k, v in value.items() if k not in ("values", "rule")} | {"alerts": []}

    def stream_deck(self, w, wide, high):
        s = self.host.state.get("grafana") or {}
        if not s.get("connected"):
            return None
        keys = wide * high
        if w.get("type") in ("grafana.value", "grafana.rules"):
            self.keys_at = time.monotonic()
            found = self.keys.get(w.get("id"))
            if w["type"] == "grafana.value":
                item = (found or {}).get("item")
                face = keyart.big(spoken(item) if item else "…", str(w.get("label") or w.get("reading") or (found or {}).get("title") or ""))
                trend = [v for v in (item or {}).get("trend") or [] if v is not None]
                return {"faces": [face], **({"body": {"t": "plot", "series": [trend]}} if keys > 1 and len(trend) > 1 else {})}
            if found is None:
                return {"faces": [keyart.big("…", self.t("grafana.rules_ok"))]}
            bad = [r for r in found if r["state"] in ("firing", "error")]
            return {"faces": [keyart.big(f"{sum(r['state'] == 'ok' for r in found)}/{len(found)}", self.t("grafana.rules_ok"), fill=keyart.ALERT if bad else None)]
                    + [{"t": "words", "text": r["name"], "icon": "alert" if r in bad else "check" if r["state"] == "ok" else "clock"} for r in found[:keys - 1]]}
        if w.get("type") != "grafana.alerts":
            return None
        found = s["alerts"][:wide * high - 1] if wide * high > 1 else []
        return {"faces": [keyart.big(str(s["firing"]), self.t("grafana.alerts"), icon="alert" if s["firing"] else "check", fill=keyart.ALERT if s["firing"] else None)]
                + [{"t": "words", "text": a["name"], "icon": "alert"} for a in found]}

    async def _rules(self, wanted=None):
        async def load():
            found = await self._call("GET", "/api/prometheus/grafana/api/v1/rules")
            groups = (found.get("data") or {}).get("groups") if isinstance(found, dict) else None
            rules = [rule_of(r, str(g.get("file") or ""), str(g.get("name") or "")) for g in groups or [] for r in g.get("rules") or [] if r.get("type") != "recording"]
            return sorted(rules, key=lambda r: (STATES.index(r["state"]), r["name"].lower()))
        ids = {str(v.get("value") if isinstance(v, dict) else v) for v in wanted or []}
        return [r for r in await self._once("rules", (), load) if not ids or r["id"] in ids][:MAX_RULES]

    async def _sources(self):
        async def load():
            found = (await self._call("GET", "/api/frontend/settings")).get("datasources") or {}
            return [{"uid": str(s.get("uid") or name), "name": name, "type": str(s.get("type") or ""), "default": bool(s.get("isDefault"))}
                    for name, s in found.items() if isinstance(s, dict)]
        return await self._once("sources", (), load)

    async def _board(self, uid):
        if not UID.fullmatch(uid):
            raise GrafanaError("missing")

        async def load():
            found = await self._call("GET", f"/api/dashboards/uid/{uid}")
            board = found.get("dashboard") if isinstance(found, dict) else None
            if not isinstance(board, dict):
                raise GrafanaError("not_grafana")
            linked = [p for p in flat(board.get("panels")) if (p.get("libraryPanel") or {}).get("uid") and not p.get("type")]

            async def link(p):
                try:
                    model = (await self._call("GET", f"/api/library-elements/{quote(str(p['libraryPanel']['uid']), safe='')}"))["result"]["model"]
                    p.update({k: v for k, v in model.items() if k not in ("id", "gridPos", "libraryPanel")})
                except (GrafanaError, KeyError, TypeError, AttributeError):
                    pass
            await asyncio.gather(*map(link, linked))
            return board
        return await self._once("board", (uid,), load)

    async def _scope(self, board, picked, since, until):
        sources, scope = await self._sources(), {}
        placed = {(name, v) for w in self.deck_widgets("dashboard", "panel", "value") for name, values in chosen(w.get("vars")).items() for v in values}
        for v in (board.get("templating") or {}).get("list") or []:
            name, kind = str(v.get("name") or ""), v.get("type")
            if not name or kind == "adhoc":
                continue
            current = [x for x in query.listed((v.get("current") or {}).get("value")) if x != ""]
            options = query.written(v)
            if kind == "datasource":
                options = [s["uid"] for s in sources if s["type"] == v.get("query")]
            elif kind == "query":
                options = await self._options(v, scope, since, until)
            elif kind in ("textbox", "constant"):
                current = current or [str(v.get("query") or "")]
            # Only values Grafana lists or a page already holds: a screen must not write its own query through a variable.
            values = [x for x in picked.get(name) or [] if kind == "textbox" or x == query.ALL or x in options or (name, x) in placed] or current
            if query.ALL in values or (not values and v.get("includeAll")):
                values = [query.ALL]
            values = values or options[:1] or [""]
            if kind == "interval" and values[0].startswith("$__auto"):
                values = [f"{query.step(since, until, int(v.get('auto_count') or 30)) // 1000}s"]
            scope[name] = {"name": name, "values": values, "options": options, "many": bool(v.get("multi") or v.get("includeAll")), "all": str(v.get("allValue") or ""),
                           "label": str(v.get("label") or name), "word": self.t("grafana.all"), "every": bool(v.get("includeAll")), "hidden": v.get("hide") == 2 or kind == "constant",
                           "names": {s["uid"]: s["name"] for s in sources} if kind == "datasource" else {}}
        for name, value in (("__from", since), ("__to", until), ("__dashboard", board.get("title") or "")):
            scope[name] = query.constant(name, value)
        return scope

    async def _options(self, v, scope, since, until):
        target = query.source(v.get("datasource"), await self._sources(), scope)
        if not target:
            return query.written(v)
        ask = query.fill(v.get("query"), scope, target["type"])
        text = str((ask.get("query") or ask.get("rawSql") or "") if isinstance(ask, dict) else ask or "")

        async def load():
            base = f"/api/datasources/uid/{quote(target['uid'], safe='')}/resources/"
            if query.is_a(target["type"], ("prometheus", "loki")):
                label = query.LABEL_VALUES.fullmatch(text)
                name, series = (label[2], label[1]) if label else ("", "")
                if isinstance(ask, dict) and not label and ask.get("label"):
                    name, series = str(ask["label"]), str(ask.get("stream") or "")
                if not name:
                    return []
                loki = "loki" in target["type"]
                bounds = f"?start={since}000000&end={until}000000" if loki else f"?start={since // 1000}&end={until // 1000}"
                series = f"&{'query' if loki else 'match[]'}={quote(series.strip(), safe='')}" if series else ""
                found = await self._call("GET", f"{base}{'' if loki else 'api/v1/'}label/{quote(name, safe='')}/values{bounds}{series}")
                return [str(x) for x in (found.get("data") if isinstance(found, dict) else found) or []]
            if not text:
                return []
            ask_for = {"refId": "A", "datasource": {"uid": target["uid"], "type": target["type"]}, "rawSql": text, "query": text, "rawQuery": True, "format": "table",
                       "resultFormat": "table", "intervalMs": 60000, "maxDataPoints": POINTS, **(ask if isinstance(ask, dict) else {})}
            found = shape.frames_of((await self._call("POST", "/api/ds/query", {"queries": [ask_for], "from": str(since), "to": str(until)})).get("results") or {})
            fields = [f for frame in found for f in frame["fields"]]
            best = next((f for f in fields if f["name"] == "__value"), None) or next((f for f in fields if f["type"] == "string"), None) or (fields[0] if fields else None)
            return [str(x) for x in best["values"] if x is not None] if best else []
        try:
            found = await self._once("options", (target["uid"], json.dumps(ask, sort_keys=True), since // 3600000), load)
        except GrafanaError:
            found = []
        return query.filtered(found, v.get("regex"))[:1000] if found else query.written(v)

    def _span(self, board, since, now):
        clock = board.get("time") or {}
        try:
            return query.span(since or clock.get("from") or "now-6h", "now" if since else clock.get("to") or "now", now)
        except (ValueError, OverflowError):
            raise GrafanaError("range") from None

    async def _view(self, uid, number, since, picked, kind=None):
        board, now = await self._board(uid), time.time()
        panels = list(flat(board.get("panels")))
        number, *parts = number.split("~")
        panel = next((p for p in panels if str(p.get("id")) == number), None)
        if panel is None:
            raise GrafanaError("missing")
        panel = {**panel}
        start, stop = self._span(board, since, now)
        scope = await self._scope(board, picked, start, stop)
        only = {name: unquote(value) for name, _, value in (p.partition("=") for p in parts)}
        if any(name not in scope or value not in selected(scope[name]) for name, value in only.items()):
            raise GrafanaError("missing")
        scope = scoped(scope, only)
        start, stop = query.shifted(panel, start, stop, now)
        scope.update(__from=query.constant("__from", start), __to=query.constant("__to", stop))
        out = {"title": query.fill(str(panel.get("title") or ""), scope, "title"), "kind": shape.kind_of(panel), "from": start, "to": stop}
        if out["kind"] == "text":
            o = panel.get("options") or panel
            text = re.sub(r"<(script|style)\b.*?</\1\s*>|<[^>]+>", "", str(o.get("content") or "")[:20000], flags=re.S | re.I)
            return {**out, "text": query.fill(text, scope, "title")[:20000]}
        if out["kind"] == "alerts" or (out["kind"] == "none" and not kind):
            return out
        if kind:
            panel = {**panel, "type": kind, "options": {"pieType": "donut", **(panel.get("options") or {})}}
        reused = next((t["panelId"] for t in panel.get("targets") or [] if t.get("panelId") is not None and "-- Dashboard --" in str(t.get("datasource") or panel.get("datasource"))), None)
        if reused is not None:
            other = next((p for p in panels if p.get("id") == reused), {})
            panel.update(targets=other.get("targets"), datasource=other.get("datasource"))
        sources = await self._sources()
        asks, hidden, every = [], set(), query.step(start, stop, POINTS, query.fill(str(panel.get("interval") or ""), scope))
        targets = [t for t in panel.get("targets") or [] if isinstance(t, dict)]
        mixed = any((t.get("datasource") or {}).get("type") == "__expr__" for t in targets if isinstance(t.get("datasource"), dict))
        for n, t in enumerate(targets):
            if t.get("hide") and not mixed:
                continue
            ref = str(t.get("refId") or chr(65 + n % 26))
            if t.get("hide"):
                hidden.add(ref)
            expression = isinstance(t.get("datasource"), dict) and t["datasource"].get("type") == "__expr__"
            of = {"uid": "__expr__", "type": "__expr__"} if expression else query.source(t.get("datasource") or panel.get("datasource"), sources, scope)
            if of is None:
                raise GrafanaError("source")
            panel.setdefault("source", of)
            ask = {**query.fill(t, scope, of["type"]), "refId": ref, "datasource": {"uid": of["uid"], "type": of["type"]}, "intervalMs": every,
                   "maxDataPoints": int(panel.get("maxDataPoints") or 0) or POINTS}
            if "prometheus" in str(of["type"]):
                ask["exemplar"] = False
                if not ask.get("range") and not ask.get("instant"):
                    ask["range"] = True
            ask.pop("hide", None)
            asks.append(ask)
        if not asks:
            return {**out, "empty": True}
        async with self.gate:
            answer = await self._call("POST", "/api/ds/query", {"queries": asks, "from": str(start), "to": str(stop)})
        results = {k: v for k, v in (answer.get("results") or {}).items() if k not in hidden}
        errors = [str(r["error"]) for r in results.values() if isinstance(r, dict) and r.get("error")]
        if errors and len(errors) == len(results):
            raise GrafanaError("query", errors[0][:300])
        return {**out, **shape.view(panel, results, stop), "warning": errors[0][:300] if errors else ""}

    def routes(self):
        return [("GET", "dashboards", self._dashboards_route), ("GET", "panels", self._panels_route), ("GET", "variables", self._variables_route),
                ("GET", "dashboard", self._dashboard_route), ("GET", "panel", self._panel_route),
                ("GET", "readings", self._readings_route), ("GET", "value", self._value_route), ("GET", "rulelist", self._rulelist_route), ("GET", "rules", self._rules_route)]

    def _allow(self, req, uid="", panel=None):
        # A view-only screen reads what the pages show, with the variables they set, and nothing else of the Grafana behind the token.
        if req.get("see", req.get("role")) not in (None, "view"):
            return
        for w in self.deck_widgets("dashboard", "panel", "value") if uid else ():
            whole = w["type"] == "grafana.dashboard"
            if w.get("dashboard") == uid and (whole or str(w.get("panel")) == panel) and chosen(w.get("vars")) == chosen(req.query.getall("vars", [])) \
                    and ("" if whole else str(w.get("show") or "")) == req.query.get("show", ""):
                return
        raise web.HTTPForbidden()

    async def _answer(self, make):
        try:
            return web.json_response(await make)
        except GrafanaError as e:
            return web.json_response({"error": self._message(e.kind, e.detail)})
        except BAD as e:
            print(f"grafana: {type(e).__name__}: {e}", flush=True)
            return web.json_response({"error": self._message("query")})

    async def _dashboards_route(self, req):
        self._allow(req)
        try:
            found = await self._call("GET", "/api/search?type=dash-db&limit=5000")
        except GrafanaError as e:
            raise web.HTTPBadGateway(text=self._message(e.kind)) from None
        return web.json_response([{"value": d["uid"], "label": str(d.get("title") or d["uid"]), "icon": "chart", **({"group": d["folderTitle"]} if d.get("folderTitle") else {})}
                                  for d in found if isinstance(d, dict) and d.get("uid")])

    async def _panels_route(self, req):
        self._allow(req)
        try:
            board = await self._board(req.query.get("dashboard", ""))
        except GrafanaError:
            return web.json_response([])
        try:
            found = sections(board.get("panels"), await self._scope(board, {}, *self._span(board, "", time.time())))
        except GrafanaError:
            found = sections(board.get("panels"), {})
        return web.json_response([{"value": str(p["id"]), "label": p["title"] or self.t("grafana.panel_n", n=str(p["id"]).split("~")[0]), "icon": "chart"}
                                  for s in found for p in s["panels"] if p["id"] is not None])

    async def _variables_route(self, req):
        self._allow(req)
        try:
            board = await self._board(req.query.get("dashboard", ""))
            scope = await self._scope(board, {}, *self._span(board, "", time.time()))
        except GrafanaError:
            return web.json_response([])
        return web.json_response([{"value": f"{name}={v}", "label": self.t("grafana.all") if v == query.ALL else e["names"].get(v, v), "group": e["label"]}
                                  for name, e in scope.items() if e.get("label") and not e["hidden"] for v in ([query.ALL] if e["every"] else []) + e["options"][:300]])

    async def _dashboard_route(self, req):
        uid = req.query.get("dashboard", "")
        self._allow(req, uid)

        async def make():
            board = await self._board(uid)
            scope = await self._scope(board, chosen(req.query.getall("vars", [])), *self._span(board, "", time.time()))
            return {"title": str(board.get("title") or ""), "sections": sections(board.get("panels"), scope)}
        return await self._answer(make())

    async def _ask_panel(self, req, kind=None):
        uid, number, since = (req.query.get(k, "") for k in ("dashboard", "panel", "range"))
        self._allow(req, uid, number)
        since = since if since in RANGES else ""
        picked = req.query.getall("vars", [])
        return await self._once("view", (uid, number, since, kind, *sorted(picked)), lambda: self._view(uid, number, since, chosen(picked), kind))

    async def _panel_route(self, req):
        return await self._answer(self._ask_panel(req, SHOWN.get(req.query.get("show", ""))))

    async def _value_route(self, req):
        async def make():
            view = await self._ask_panel(req, "stat")
            name = req.query.get("reading", "")
            return {"title": view["title"], "item": reading(view.get("items") or [], name)}
        return await self._answer(make())

    async def _readings_route(self, req):
        self._allow(req)
        try:
            view = await self._ask_panel(req, "stat")
        except (GrafanaError, *BAD):
            return web.json_response([])
        return web.json_response([{"value": n, "label": n, "icon": "pulse"} for n in dict.fromkeys(i["name"] for i in view.get("items") or []) if n])

    async def _rulelist_route(self, req):
        self._allow(req)
        try:
            return web.json_response([{"value": r["id"], "label": r["name"], "group": r["folder"], "icon": "alert"} for r in sorted(await self._rules(), key=lambda r: r["name"].lower())])
        except GrafanaError as e:
            raise web.HTTPBadGateway(text=self._message(e.kind)) from None

    async def _rules_route(self, req):
        wanted = req.query.getall("rules", [])
        if req.get("see", req.get("role")) in (None, "view") and not any({str(r.get("value") if isinstance(r, dict) else r) for r in w.get("rules") or []} == set(wanted)
                                                                          for w in self.deck_widgets("rules")):
            raise web.HTTPForbidden()

        async def make():
            return {"rules": await self._rules(wanted)}
        return await self._answer(make())

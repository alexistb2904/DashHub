import asyncio
import functools
import hashlib
import ssl
import time
from urllib.parse import urlsplit

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, button, field, preset, read_capped

# Injected in the tests: `clock` paces the checks, `wall` dates the changes shown to the user.
clock = time.monotonic
wall = time.time

HISTORY = 30
FAILS_TO_DOWN = 2     # consecutive failures before a site counts as down, so one lost request doesn't flap
RETRY = 15            # seconds before the check that confirms a first failure
CERT_EVERY = 12 * 3600
BODY_LIMIT = 1_000_000
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; DashHub status check)"}
ACCEPT = {"ok": (200, 400), "strict": (200, 300), "answer": (100, 500)}
DNS_ERROR = getattr(aiohttp, "ClientConnectorDNSError", ())  # aiohttp 3.11 and later


def tls_context():
    return ssl.create_default_context()


def parse(lines):
    """`[Name |] URL [| keyword]` lines -> (sites, rejected lines). The URL may leave out https://."""
    sites, bad, names = [], [], set()
    for raw in lines or []:
        line = str(raw or "").strip()
        if not line or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        if len(parts) == 1 or "://" in parts[0] or (len(parts) == 2 and "." in parts[0] and " " not in parts[0] and "." not in parts[1]):
            name, url, keyword = "", parts[0], "|".join(parts[1:]).strip()
        else:
            name, url, keyword = parts[0], parts[1], "|".join(parts[2:]).strip()
        if "://" not in url:
            url = "https://" + url
        try:
            split = urlsplit(url)
            scheme, host, port = split.scheme, split.hostname, split.port
        except ValueError:
            scheme = host = port = None
        if scheme not in ("http", "https") or not host or " " in url:
            bad.append(line)
            continue
        shown = host + (f":{port}" if port else "")
        name = name or shown
        base, n = name, 2
        while name in names:
            name, n = f"{base} {n}", n + 1
        names.add(name)
        sites.append({"id": hashlib.sha256(url.encode()).hexdigest()[:16], "name": name, "url": url, "host": shown, "hostname": host, "port": port or (443 if scheme == "https" else 80),
                      "tls": scheme == "https", "keyword": keyword})
    return sites, bad


async def cert_days(host, port, timeout, context=None):
    reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port, ssl=context or tls_context(), server_hostname=host), timeout)
    try:
        cert = writer.get_extra_info("peercert") or {}
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except (OSError, ssl.SSLError):
            pass
    end = cert.get("notAfter")
    return None if not end else int((ssl.cert_time_to_seconds(end) - wall()) // 86400)


class Websites(Plugin):
    id = "websites"
    scope = "network"
    name = "websites.name"
    description = "websites.description"
    icon = "globe"
    system = True
    on_demand = True
    setup_help = "websites.sites_help"
    interval = 15
    def wanted(self):
        return bool(self.config.get("notify", True))

    settings = [
        field("sites", "websites.sites", kind="list", quick=True, required=True, help="websites.sites_help"),
        field("every", "websites.every", kind="number", default=60, min=15, max=3600, help="websites.every_help"),
        field("timeout", "websites.timeout", kind="number", default=8, min=1, max=30, help="websites.timeout_help"),
        field("accept", "websites.accept", kind="select", default="ok", help="websites.accept_help", choices=[
            ["ok", "websites.accept_ok"], ["strict", "websites.accept_strict"], ["answer", "websites.accept_answer"]]),
        field("certs", "websites.certs", kind="bool", default=True, help="websites.certs_help"),
        field("notify", "websites.notify", kind="bool", default=True, help="websites.notify_help"),
    ]
    widgets = [
        dict(type="websites.status", may=["websites.check"], label="websites.status", icon="globe", w=4, h=4, fields=[
            field("site", "websites.sites", kind="remote", url="/p/websites/sites"),
            field("only_down", "websites.only_down", kind="bool", default=False, help="websites.only_down_help"),
            field("graph", "websites.graph", kind="bool", default=True),
        ]),
    ]
    presets = [
        preset("websites.summary", "globe", "websites.status", w=2, h=2),
        preset("websites.alert", "alert", "websites.status", w=4, h=2, only_down=True,
               showWhen={"path": "websites.all_up", "op": "false"}),
        button("websites.check_now", "refresh", "websites.check"),
    ]

    stream_deck_support = {"websites.status": "keys"}

    def stream_deck(self, w, wide, high):
        s = self.host.state.get("websites") or {}
        sites = [x for x in s.get("sites") or [] if not w.get("site") or x["id"] == w["site"]]
        if not sites:
            return keyart.away("globe")
        check, down = [{"do": "websites.check"}], [x for x in sites if x["up"] is False]
        head = keyart.big(str(len(down)) if down else f"{sum(x['up'] is True for x in sites)}/{len(sites)}", icon="alert" if down else "globe",
                          fill=keyart.ALERT if down else None, do=check)

        def face(x):
            cert = x["cert_days"] is not None and x["cert_days"] < 14
            if x["up"] is False:
                return keyart.big(duration(int(wall() - x["since"]), self.t) if x["since"] else "-", x["name"], icon="alert", fill=keyart.ALERT, do=check)
            return keyart.big("…" if x["ms"] is None else str(x["ms"]), x["name"], foot=self.t("websites.cert_short", n=x["cert_days"]) if cert else self.t("websites.ms", n="").strip(),
                              tone="down" if cert or x["failing"] else "", do=check)

        rows = [x for x in sites if x["up"] is False or x["failing"]] if w.get("only_down") else sites
        if len(sites) == 1:
            return {"faces": [face(sites[0])]}
        return {"faces": [head, *map(face, rows[:60])], "more": True}

    async def start(self):
        self.lock = asyncio.Lock()
        self.runs = {}
        self.bad = []
        self.checked = None
        self._load()
        self.publish(self._state())

    async def configure(self):
        self._load()
        self.publish(self._state())

    def routes(self):
        return [("GET", "sites", self._sites_route)]

    async def _sites_route(self, _):
        return web.json_response([{"value": "", "label": self.t("websites.sites")}, *(
            {"value": r["site"]["id"], "label": r["site"]["name"]} for r in self.runs.values()
        )])

    def _load(self):
        sites, self.bad = parse(self.config.get("sites"))
        old = self.runs
        self.runs = {}
        for site in sites:
            run = old.get(site["url"]) or {"up": None, "fails": 0, "status": None, "ms": None, "since": None, "history": [],
                                            "reason": None, "cert": None, "cert_at": None}
            run.update(site=site, due=0)
            self.runs[site["url"]] = run

    def status(self):
        if not self.runs:
            return self.t("websites.add_a_site")
        if self.bad:
            return self.t("websites.cant_read_lines", lines=", ".join(self.bad[:3]))
        down = [r["site"]["name"] for r in self.runs.values() if r["up"] is False]
        if down:
            return self.t("websites.down_now", names=", ".join(down))
        return self.error

    def _every(self):
        try:
            return max(15.0, float(self.config.get("every") or 60))
        except (TypeError, ValueError):
            return 60.0

    def _timeout(self):
        try:
            return min(30.0, max(1.0, float(self.config.get("timeout") or 8)))
        except (TypeError, ValueError):
            return 8.0

    async def poll(self):
        await self._check(force=False)
        return self._state()

    @action("check", "websites.check_the_sites_now", icon="refresh")
    async def check_now(self):
        await self._check(force=True)
        self.publish(self._state())

    async def _check(self, force):
        async with self.lock:
            now = clock()
            due = [r for r in self.runs.values() if force or now >= r["due"]]
            if due:
                context = functools.cache(tls_context)
                await asyncio.gather(*(self._check_one(r, context) for r in due))
                self.checked = wall()

    async def _check_one(self, run, context):
        site = run["site"]
        started = clock()
        ok, status, ms, reason = await self._probe(site)
        run["status"], run["reason"] = status, None if ok else reason
        run["history"] = (run["history"] + [ms if ok else None])[-HISTORY:]
        if ok:
            run["ms"], run["fails"] = ms, 0
            if run["up"] is not True:
                if run["up"] is False and self.config.get("notify", True):
                    away = int(wall() - run["since"]) if run["since"] else 0
                    self.notify(self.t("websites.is_back", name=site["name"]), self.t("websites.was_down_for", time=duration(away, self.t)))
                run["up"], run["since"] = True, wall()
        else:
            run["ms"] = None
            run["fails"] += 1
            if run["fails"] >= FAILS_TO_DOWN and run["up"] is not False:
                if run["up"] is True and self.config.get("notify", True):
                    self.notify(self.t("websites.is_down", name=site["name"]), reason, kind="error", sticky=True)
                run["up"], run["since"] = False, wall()
        every = self._every()
        run["due"] = started + (min(RETRY, every) if 0 < run["fails"] < FAILS_TO_DOWN else every)
        if site["tls"] and ok and self.config.get("certs", True) and (run["cert_at"] is None or started - run["cert_at"] >= CERT_EVERY):
            run["cert_at"] = started
            try:
                run["cert"] = await cert_days(site["hostname"], site["port"], self._timeout(), context())
            except (OSError, ssl.SSLError, asyncio.TimeoutError, ValueError):
                run["cert"] = None

    async def _probe(self, site):
        """(ok, HTTP status, latency in ms, reason). HEAD first, GET when HEAD is refused or a keyword must be found."""
        timeout = aiohttp.ClientTimeout(total=self._timeout())
        low, high = ACCEPT.get(self.config.get("accept"), ACCEPT["ok"])
        keyword = site["keyword"]
        try:
            if not keyword:
                began = time.perf_counter()
                async with self.http.head(site["url"], allow_redirects=True, timeout=timeout, headers=HEADERS) as r:
                    ms = round((time.perf_counter() - began) * 1000)
                    if low <= r.status < high:
                        return True, r.status, ms, None
            began = time.perf_counter()
            async with self.http.get(site["url"], allow_redirects=True, timeout=timeout, headers=HEADERS) as r:
                ms = round((time.perf_counter() - began) * 1000)
                if not low <= r.status < high:
                    return False, r.status, ms, self.t("websites.answered_status", status=r.status)
                if keyword:
                    body = text((await read_capped(r, BODY_LIMIT))[:BODY_LIMIT], r.charset)
                    if keyword.casefold() not in body.casefold():
                        return False, r.status, ms, self.t("websites.keyword_missing", keyword=keyword)
                return True, r.status, ms, None
        except asyncio.TimeoutError:
            return False, None, None, self.t("websites.no_answer_in", seconds=round(self._timeout()))
        except aiohttp.ClientConnectorCertificateError:
            return False, None, None, self.t("websites.bad_certificate")
        except DNS_ERROR:
            return False, None, None, self.t("websites.host_not_found")
        except aiohttp.TooManyRedirects:
            return False, None, None, self.t("websites.too_many_redirects")
        except (aiohttp.ClientError, OSError, LookupError, ValueError):
            return False, None, None, self.t("websites.cant_connect")

    def _state(self):
        sites = []
        for run in self.runs.values():
            site = run["site"]
            sites.append({"id": site["id"], "name": site["name"], "host": site["host"], "up": run["up"], "failing": run["fails"] > 0 and run["up"] is not False,
                          "status": run["status"], "ms": run["ms"], "since": run["since"], "reason": run["reason"],
                          "cert_days": run["cert"], "history": list(run["history"])})
        down = sum(s["up"] is False for s in sites)
        up = sum(s["up"] is True for s in sites)
        # all_up stays true while sites wait for their first check, so a tile shown only on trouble doesn't flash at start.
        return {"sites": sites, "total": len(sites), "up": up, "down": down, "all_up": down == 0 and len(sites) > 0,
                "checked": self.checked}


def text(raw, charset):
    try:
        return raw.decode(charset or "utf-8", "replace")
    except LookupError:
        return raw.decode("utf-8", "replace")


def duration(seconds, t):
    if seconds < 90:
        return t("websites.n_seconds", n=max(1, seconds))
    if seconds < 5400:
        return t("websites.n_minutes", n=round(seconds / 60))
    if seconds < 172800:
        return t("websites.n_hours", n=round(seconds / 3600))
    return t("websites.n_days", n=round(seconds / 86400))


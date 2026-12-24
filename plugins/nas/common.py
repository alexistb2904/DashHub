import asyncio
import ipaddress
import json
import math
import re
from urllib.parse import urlsplit

import aiohttp

from dashhub.api import read_capped

TIMEOUT = aiohttp.ClientTimeout(total=10, connect=4)
BYE = aiohttp.ClientTimeout(total=3)
LIMIT = 4 * 2 ** 20
BIG = 64 * 1024  # a longer answer is parsed in a thread, to leave the loop to the screens
MAX_VOLUMES, MAX_DISKS, MAX_ALERTS, MAX_APPS = 24, 60, 8, 60
SSD_MARGIN = 15  # an SSD is at ease where a hard disk is already too hot
NEARLY_NONE = 97
# The names a home router, mDNS or Tailscale gives out: any other name with a dot can lead outside, where http is read on the way.
HOME_NAMES = (".local", ".lan", ".home", ".internal", ".home.arpa", ".localdomain", ".fritz.box", ".ts.net")
TAILSCALE = ipaddress.ip_network("100.64.0.0/10")
WIRED = re.compile(r"(?:eth|en|wl|ib)[a-z0-9]+")
BAD = (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, TypeError, AttributeError, LookupError)


class Problem(Exception):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


def num(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, str):
        try:
            value = float(value)
        except ValueError:
            return None
    return value if isinstance(value, (int, float)) and math.isfinite(value) and value >= 0 else None


def whole(value, most=None):
    n = num(value)
    return None if n is None else round(n if most is None else min(n, most))


def text(value, limit=60):
    if not isinstance(value, str):
        return ""
    return "".join(ch for ch in value if ch.isprintable()).strip()[:limit]


def rows(value):
    return [r for r in value if isinstance(r, dict)] if isinstance(value, list) else []


def obj(value, *path):
    for key in path:
        value = value.get(key) if isinstance(value, dict) else None
    return value if isinstance(value, dict) else {}


def near(value):
    # Two digits are enough to read a speed, and a steady one is not sent again.
    n = num(value)
    if n is None:
        return None
    if n < 1000:
        return 0
    step = 10 ** (int(math.log10(n)) - 1)
    return int(n // step * step)


def traffic(cards):
    # Bridges and bonds repeat what their network card carries.
    cards = [(str(name), num(down) or 0, num(up) or 0) for name, down, up in cards]
    real = [c for c in cards if WIRED.fullmatch(c[0])] or [c for c in cards if c[0] != "lo"]
    return (near(sum(c[1] for c in real)), near(sum(c[2] for c in real))) if real else (None, None)


def temperature(value):
    n = num(value)
    return round(n) if n is not None and 0 < n < 150 else None


def volume(id, name, state, used, total, detail="", job="", progress=None):
    used, total = num(used), num(total)
    if not total or used is None:
        used = total = pct = None
    else:
        pct = round(min(100, used / total * 100), 1)
        step = max(1, int(total // 1000))
        used, total = int(used // step * step), int(total)
    return {"id": text(str(id)), "name": text(name), "state": state, "used": used, "total": total, "pct": pct, "detail": text(detail, 24),
            "job": job, "progress": whole(progress, 100)}


def disk(name, model, kind, size, temp, state, place=""):
    return {"name": text(name, 32), "model": text(model, 48), "kind": kind, "size": whole(size), "temp": temperature(temp), "state": state, "volume": text(place)}


def judge(data, hot, full, told=()):
    # What was already told needs to get clearly better before it goes away, so a disk that hovers around the limit does not come back every minute.
    found = []
    if data.get("hot"):
        found.append({"level": "warn", "kind": "nas_hot", "name": ""})
    for v in data["volumes"]:
        if v["state"] in ("failed", "degraded", "check"):
            found.append({"level": "warn" if v["state"] == "check" else "bad", "kind": f"volume_{v['state']}", "name": v["name"]})
        if v["pct"] is not None and v["pct"] >= full - (2 if ("full", v["name"]) in told else 0):
            found.append({"level": "bad" if v["pct"] >= NEARLY_NONE else "warn", "kind": "full", "name": v["name"], "n": round(v["pct"])})
    for d in data["disks"]:
        if d["state"] in ("failed", "check"):
            found.append({"level": "bad" if d["state"] == "failed" else "warn", "kind": f"disk_{d['state']}", "name": d["name"]})
        limit = hot + (0 if d["kind"] == "hdd" else SSD_MARGIN)
        if d["temp"] is not None and d["temp"] >= limit - (3 if ("hot", d["name"]) in told else 0):
            found.append({"level": "warn", "kind": "hot", "name": d["name"], "n": d["temp"]})
    named = [a["name"].lower() for a in found if a["name"]]
    for a in data["alerts"]:
        if not any(re.search(rf"\b{re.escape(n)}\b", a["text"].lower()) for n in named):
            found.append({"level": a["level"], "kind": "own", "name": "", "text": a["text"]})
    return sorted(found, key=lambda a: a["level"] != "bad")[:MAX_ALERTS]


def local(host):
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return "." not in host or host.endswith(HOME_NAMES)
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip in TAILSCALE


async def loads(raw):
    return json.loads(raw) if len(raw) < BIG else await asyncio.to_thread(json.loads, raw)


class Client:
    base = 1024  # the NAS's own pages count in these, so the sizes match them
    secure = True

    def __init__(self, http, host, user, secret, insecure):
        self.http, self.user, self.secret, self.insecure = http, user, secret, insecure
        self.typed = host
        self.closed = False
        self.url = self.address(host)

    def guess(self, host, port):
        return f"https://{host}{f':{port}' if port else ''}"

    def address(self, typed):
        typed = typed.strip().rstrip("/")
        try:
            if "://" not in typed:
                parts = urlsplit(f"//{typed}")
                name = f"[{parts.hostname}]" if parts.hostname and ":" in parts.hostname else parts.hostname
                typed = self.guess(name, parts.port) if name else ""
            parts = urlsplit(typed)
            port = f":{parts.port}" if parts.port else ""
        except ValueError:
            return ""
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.username:
            return ""
        name = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
        return f"{parts.scheme}://{name}{port}"

    def missing(self):
        if not self.url:
            return "address"
        if self.url.startswith("http://") and not local(urlsplit(self.url).hostname):
            return "insecure"
        return None

    async def fetch(self, method, url, timeout=TIMEOUT, **more):
        # A redirect is never followed: it could carry the password to another machine.
        try:
            async with self.http.request(method, url, allow_redirects=False, timeout=timeout, ssl=not self.insecure, **more) as r:
                if 300 <= r.status < 400:
                    raise Problem("redirect")
                raw = await read_capped(r, LIMIT)
                try:
                    return r.status, await loads(raw) if len(raw) <= LIMIT else None
                except ValueError:
                    return r.status, None
        except BAD as e:
            raise away(e) from None

    async def close(self):
        pass


def away(error):
    if isinstance(error, aiohttp.ClientConnectorCertificateError):
        return Problem("cert")
    if isinstance(error, aiohttp.ClientConnectorSSLError):
        return Problem("tls")
    return Problem("off")

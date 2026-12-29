import asyncio
import re
from datetime import datetime, timezone
from urllib.parse import quote, urlsplit

import aiohttp

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, field, preset

SLUG = re.compile(r"[A-Za-z0-9_-]{1,64}")
STATUS = {0: "down", 1: "up", 2: "pending", 3: "maintenance"}
HISTORY = 30
BAD = (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, TypeError, AttributeError, LookupError)


class KumaError(Exception):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


def base_url(text):
    text = str(text or "").strip().rstrip("/")
    try:
        parts = urlsplit(text)
    except ValueError:
        return ""
    ok = parts.scheme in ("http", "https") and parts.hostname and not parts.username and not parts.query and not parts.fragment
    return text if ok else ""


def stamp(text):
    try:
        return datetime.fromisoformat(str(text).replace(" ", "T")).replace(tzinfo=timezone.utc).timestamp()
    except (TypeError, ValueError):
        return None


def monitors(page, beats):
    groups = page.get("publicGroupList") if isinstance(page, dict) else None
    if not isinstance(groups, list):
        raise KumaError("not_kuma")
    beats = beats if isinstance(beats, dict) else {}
    lists = beats.get("heartbeatList") if isinstance(beats.get("heartbeatList"), dict) else {}
    uptimes = beats.get("uptimeList") if isinstance(beats.get("uptimeList"), dict) else {}
    out, seen = [], set()
    for group in groups:
        for m in (group.get("monitorList") or []) if isinstance(group, dict) else []:
            if not isinstance(m, dict) or not isinstance(m.get("id"), int) or m["id"] in seen:
                continue
            seen.add(m["id"])
            history = [b for b in lists.get(str(m["id"])) or [] if isinstance(b, dict)][-HISTORY:]
            last = history[-1] if history else {}
            ping = last.get("ping")
            uptime = uptimes.get(f"{m['id']}_24")
            out.append({"id": m["id"], "name": str(m.get("name") or "?")[:80], "group": str(group.get("name") or "")[:80],
                        "status": STATUS.get(last.get("status"), "unknown"),
                        "ping": round(ping) if isinstance(ping, (int, float)) and not isinstance(ping, bool) else None,
                        "uptime": round(uptime * 100, 2) if isinstance(uptime, (int, float)) and 0 <= uptime <= 1 else None,
                        "since": stamp(last.get("time")), "history": [STATUS.get(b.get("status"), "unknown") for b in history]})
    return out


class UptimeKuma(Plugin):
    id = "uptimekuma"
    scope = "network"
    name = "uptimekuma.name"
    description = "uptimekuma.description"
    icon = "uptimekuma"
    opt_in = True
    on_demand = True
    setup_help = "uptimekuma.slug_help"
    interval = 60
    stream_deck_support = {"uptimekuma.status": "simple"}
    settings = [
        field("url", "uptimekuma.address", required=True, help="uptimekuma.address_help"),
        field("slug", "uptimekuma.slug", required=True, help="uptimekuma.slug_help"),
    ]
    widgets = [
        dict(type="uptimekuma.status", may=[], label="uptimekuma.monitors", icon="pulse", w=4, h=4, fields=[
            field("only_down", "uptimekuma.only_down", kind="bool", default=False),
        ]),
    ]
    presets = [
        preset("uptimekuma.up_now", "pulse", "value", text="{uptimekuma.up}/{uptimekuma.total}", label="uptimekuma.up_now", icon="pulse"),
        preset("uptimekuma.alert", "alert", "uptimekuma.status", w=4, h=2, only_down=True,
               showWhen={"path": "uptimekuma.all_up", "op": "false"}),
    ]

    def stream_deck(self, w, wide, high):
        s = self.host.state.get("uptimekuma") or {}
        monitors = s.get("monitors") or []
        if not monitors:
            return keyart.away("pulse")
        down = [m for m in monitors if m["status"] == "down"]

        def face(m):
            if m["status"] == "down":
                return {"t": "icon", "icon": "alert", "foot": m["name"], "fill": keyart.ALERT}
            if m["status"] == "up":
                ping = "-" if m["ping"] is None else str(m["ping"])
                return keyart.big(ping, m["name"], foot=self.t("uptimekuma.ms", n="").strip())
            return {"t": "icon", "icon": "pause" if m["status"] == "maintenance" else "timer", "foot": m["name"], "off": True}

        total = f"{s['up']}/{s['total']}"
        if wide * high == 1:
            if not down:
                return {"faces": [keyart.big(total, icon="pulse")]}
            return {"faces": [keyart.big(str(len(down)), down[0]["name"] if len(down) == 1 else self.t("uptimekuma.down"), icon="alert", fill=keyart.ALERT)]}
        rows = [m for m in monitors if not w.get("only_down") or m["status"] != "up"]
        if not rows:
            return {"faces": [{"t": "icon", "icon": "check", "foot": total}]}
        return {"faces": [face(m) for m in sorted(rows, key=lambda m: m["status"] != "down")], "more": True}

    async def start(self):
        self.problem = "setup"
        self.title = ""
        self.monitors = []
        self._publish()

    def status(self):
        if self.problem is None:
            return None
        return self.t({"setup": "uptimekuma.enter_the_address_and_slug", "address": "uptimekuma.check_the_address",
                       "slug": "uptimekuma.no_such_page", "not_kuma": "uptimekuma.not_kuma"}.get(self.problem, "uptimekuma.isnt_answering"))

    async def _get(self, base, path):
        try:
            async with self.http.get(base + path, headers={"Accept": "application/json"}) as r:
                if r.status == 404:
                    raise KumaError("slug")
                if r.status >= 400:
                    raise KumaError("off")
                try:
                    return await r.json(content_type=None)
                except ValueError:
                    raise KumaError("not_kuma") from None
        except KumaError:
            raise
        except BAD:
            raise KumaError("off") from None

    async def poll(self):
        text, slug = str(self.config.get("url") or "").strip(), str(self.config.get("slug") or "").strip()
        base = base_url(text)
        try:
            if not text or not slug:
                raise KumaError("setup")
            if not base:
                raise KumaError("address")
            if not SLUG.fullmatch(slug):
                raise KumaError("slug")
            page, beats = await asyncio.gather(self._get(base, f"/api/status-page/{quote(slug)}"),
                                               self._get(base, f"/api/status-page/heartbeat/{quote(slug)}"))
            self.monitors = monitors(page, beats)
            config = page.get("config")
            self.title = str(config.get("title") or "")[:80] if isinstance(config, dict) else ""
            self.problem = None
        except KumaError as e:
            self.problem, self.monitors = e.kind, []
        self._publish()

    def _publish(self):
        down = sum(m["status"] == "down" for m in self.monitors)
        self.publish({"connected": self.problem is None, "problem": self.problem or "", "title": self.title, "monitors": self.monitors,
                      "total": len(self.monitors), "up": sum(m["status"] == "up" for m in self.monitors), "down": down,
                      "all_up": self.problem is None and down == 0 and bool(self.monitors)})

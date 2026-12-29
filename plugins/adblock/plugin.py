import asyncio
import ipaddress
import time
from urllib.parse import urlsplit

import aiohttp

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, field, preset

BAD = (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, TypeError, AttributeError, LookupError)
KINDS = ("pihole", "adguard")


class BlockerError(Exception):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


def server_url(text, kind):
    text = str(text or "").strip().rstrip("/")
    if kind == "pihole":
        text = text.removesuffix("/admin")
    try:
        parts = urlsplit(text)
    except ValueError:
        return ""
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.query or parts.fragment:
        return ""
    if parts.scheme == "http":
        # over http the password can be read on the way: refuse a public address typed as a number
        try:
            ip = ipaddress.ip_address(parts.hostname)
        except ValueError:
            return text
        if not (ip.is_private or ip.is_loopback or ip.is_link_local):
            return ""
    return text


def count(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


class Adblock(Plugin):
    id = "adblock"
    scope = "network"
    name = "adblock.name"
    description = "adblock.description"
    icon = "shield"
    opt_in = True
    on_demand = True
    setup_help = "adblock.password_help"
    interval = 30
    stream_deck_support = {"adblock.stats": "keys"}
    settings = [
        field("kind", "adblock.kind", kind="select", default="pihole", setup=True, choices=[["pihole", "adblock.pihole"], ["adguard", "adblock.adguard"]]),
        field("url", "adblock.address", required=True, help="adblock.address_help"),
        field("user", "adblock.user", when="kind=adguard", setup=True, help="adblock.user_help"),
        field("password", "adblock.password", kind="secret", setup=True, help="adblock.password_help"),
    ]
    widgets = [
        dict(type="adblock.stats", may=["adblock.pause"], label="adblock.ad_blocking", icon="shield", w=4, h=4, fields=[
            field("minutes", "adblock.minutes", kind="number", default=5, min=1, max=1440),
        ]),
    ]
    presets = [
        preset("adblock.blocked_today", "shield", "value", text="{adblock.percent} %", label="adblock.blocked", icon="shield"),
    ]

    def stream_deck(self, w, wide, high):
        s = self.host.state.get("adblock") or {}
        if not s.get("connected"):
            return keyart.away("shield")
        press = [{"do": "adblock.pause", "minutes": max(1, keyart.number(w.get("minutes")) or 5)}]
        if s["paused"]:
            left = keyart.span(max(0, s["until"] - time.time())) if s.get("until") else self.t("adblock.paused")
            ring = {"t": "ring", "ratio": 0, "icon": "play", "foot": left, "fill": keyart.ALERT, "do": press}
        else:
            ring = {"t": "ring", "ratio": keyart.part(s["percent"] / 100), "text": f"{round(s['percent'])} %", "foot": self.t("adblock.blocked"), "do": press}
        count = keyart.big(keyart.fmt(s["blocked"]), self.t("adblock.blocked"), foot=f"/ {keyart.fmt(s['total'])}")
        return {"faces": [ring, count][:wide * high]}

    async def start(self):
        self.problem = "setup"
        self.sid = None
        self.stats = {}
        self._publish()

    async def stop(self):
        await self._logout()

    async def configure(self):
        await self._logout()

    def status(self):
        return None if self.problem is None else self._message(self.problem)

    def _message(self, kind):
        return self.t({"setup": "adblock.enter_the_address", "address": "adblock.check_the_address", "insecure": "adblock.use_https",
                       "auth": "adblock.password_refused", "redirect": "adblock.server_redirects", "wrong": "adblock.wrong_kind",
                       "server": "adblock.server_error"}.get(kind, "adblock.isnt_answering"))

    def _kind(self):
        return self.config.get("kind") if self.config.get("kind") in KINDS else "pihole"

    def _base(self):
        text = str(self.config.get("url") or "").strip()
        base = server_url(text, self._kind())
        if not base:
            raise BlockerError("insecure" if text.startswith("http://") and urlsplit(text).hostname else "address" if text else "setup")
        return base

    async def _request(self, method, path, body=None, headers=None, auth=None):
        try:
            # never follow a redirect: it could carry the password to another server
            async with self.http.request(method, self._base() + path, json=body, headers=headers, auth=auth, allow_redirects=False) as r:
                if r.status in (401, 403):
                    raise BlockerError("auth")
                if r.status in (400, 404, 405):
                    raise BlockerError("wrong")
                if 300 <= r.status < 400:
                    raise BlockerError("redirect")
                if r.status >= 400:
                    raise BlockerError("server")
                try:
                    found = await r.json(content_type=None)
                except ValueError:
                    # AdGuard Home answers a change with a plain "OK"
                    if method == "GET":
                        raise BlockerError("wrong") from None
                    found = {}
                return found if isinstance(found, dict) else {}
        except BlockerError:
            raise
        except BAD:
            raise BlockerError("off") from None

    async def _pihole(self, method, path, body=None):
        for retry in (False, True):
            if self.sid is None:
                found = await self._request("POST", "/api/auth", {"password": str(self.config.get("password") or "")})
                session = found.get("session") if isinstance(found.get("session"), dict) else {}
                if not session.get("valid"):
                    raise BlockerError("auth")
                self.sid = str(session.get("sid") or "")
            try:
                return await self._request(method, path, body, headers={"X-FTL-SID": self.sid} if self.sid else None)
            except BlockerError as e:
                # a session ends after some idle time: sign in again once
                if e.kind != "auth" or retry:
                    raise
                self.sid = None

    async def _adguard(self, method, path, body=None):
        user, password = str(self.config.get("user") or ""), str(self.config.get("password") or "")
        return await self._request(method, path, body, auth=aiohttp.BasicAuth(user, password) if user else None)

    async def _logout(self):
        sid, self.sid = getattr(self, "sid", None), None
        if sid and self._kind() == "pihole":
            try:
                await self._request("DELETE", "/api/auth", headers={"X-FTL-SID": sid})
            except BlockerError:
                pass

    async def poll(self):
        try:
            if self._kind() == "pihole":
                summary = await self._pihole("GET", "/api/stats/summary")
                blocking = await self._pihole("GET", "/api/dns/blocking")
                queries = summary.get("queries") if isinstance(summary.get("queries"), dict) else None
                if queries is None or "blocking" not in blocking:
                    raise BlockerError("wrong")
                timer = blocking.get("timer")
                self.stats = {"total": count(queries.get("total")), "blocked": count(queries.get("blocked")),
                              "enabled": blocking.get("blocking") == "enabled",
                              "until": round(time.time() + timer) if isinstance(timer, (int, float)) and timer > 0 else None}
            else:
                stats = await self._adguard("GET", "/control/stats")
                status = await self._adguard("GET", "/control/status")
                if "num_dns_queries" not in stats or "protection_enabled" not in status:
                    raise BlockerError("wrong")
                left = status.get("protection_disabled_duration")
                self.stats = {"total": count(stats.get("num_dns_queries")), "blocked": count(stats.get("num_blocked_filtering")),
                              "enabled": status.get("protection_enabled") is True,
                              "until": round(time.time() + left / 1000) if isinstance(left, (int, float)) and left > 0 else None}
            self.problem = None
        except BlockerError as e:
            self.problem, self.stats = e.kind, {}
        self._publish()

    def _publish(self):
        total, blocked = self.stats.get("total", 0), self.stats.get("blocked", 0)
        self.publish({"connected": self.problem is None, "problem": self.problem or "", "kind": self._kind(), "total": total, "blocked": blocked,
                      "percent": round(100 * blocked / total, 1) if total else 0.0, "paused": self.stats.get("enabled") is False,
                      "until": self.stats.get("until")})

    @action("pause", "adblock.pause_or_resume", icon="pause", icon_on="play", short="adblock.pause_ad_blocking", active="adblock.paused", fields=[
        field("minutes", "adblock.minutes", kind="number", default=5, help="adblock.minutes_help"),
    ])
    async def pause(self, minutes=5):
        try:
            minutes = min(1440, max(1, int(float(minutes or 5))))
        except (TypeError, ValueError):
            minutes = 5
        resume = self.stats.get("enabled") is False
        try:
            if self._kind() == "pihole":
                await self._pihole("POST", "/api/dns/blocking", {"blocking": True, "timer": None} if resume else {"blocking": False, "timer": minutes * 60})
            else:
                await self._adguard("POST", "/control/protection", {"enabled": True} if resume else {"enabled": False, "duration": minutes * 60_000})
        except BlockerError as e:
            raise RuntimeError(self._message(e.kind)) from None
        self.stats.update(enabled=resume, until=None if resume else round(time.time() + minutes * 60))
        self._publish()
        self.refresh()

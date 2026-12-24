import asyncio
import ipaddress
import json
import math
import re
import time
from heapq import nlargest
from urllib.parse import urlsplit

import aiohttp
from aiohttp import web

from dashhub import keyart
from dashhub.api import Plugin, action, button, field, preset, read_capped

BAD = (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, TypeError, AttributeError, LookupError)
KINDS = {"qbittorrent": "qBittorrent", "transmission": "Transmission"}
PORTS = {"qbittorrent": 8080, "transmission": 9091}
PROBE = aiohttp.ClientTimeout(total=1.5)
GOODBYE = aiohttp.ClientTimeout(total=2)
FIRST = aiohttp.ClientTimeout(total=20)

IDLE = 15            # seconds between reads while nothing downloads
UNSEEN = 45          # the same with no widget, only to tell that a download ended. Under the 60 seconds Transmission calls recent
FACTS = 60           # Transmission gives the free space and the speed limits apart: read them less often
FULL = 300           # Transmission: a whole list from time to time, in case a change was missed
RECENT = 55
STALE = 600          # after a longer pause, what ended in the meantime is not news
BANNED = 3600        # the time qBittorrent keeps an address out by default
MAX_BODY = 32 * 1024 * 1024
BIG_BODY = 128 * 1024
MAX_TORRENTS = 20_000
MAX_ROWS = 40
MAX_DONE = 12
MAX_PICKER = 300
MAX_LINK = 16_000

HASH = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
MAGNET = re.compile(r"magnet:\?\S*xt=urn:bt(?:ih|mh):[0-9A-Za-z]{32,}\S*", re.IGNORECASE)
COOKIE = re.compile(r"(?:QBT_)?SID\w*")

COMING = {"downloading", "metadata", "stalled", "queued"}
HERE = {"sharing", "finished"}
ORDER = {"error": 0, "missing": 0, "downloading": 1, "metadata": 1, "stalled": 1, "checking": 2, "queued": 3, "paused": 4}
QB_STATES = {"downloading": "downloading", "forcedDL": "downloading", "metaDL": "metadata", "forcedMetaDL": "metadata", "stalledDL": "stalled",
             "queuedDL": "queued", "pausedDL": "paused", "stoppedDL": "paused", "error": "error", "missingFiles": "missing",
             "uploading": "sharing", "forcedUP": "sharing", "stalledUP": "sharing", "queuedUP": "sharing", "checkingUP": "sharing",
             "pausedUP": "finished", "stoppedUP": "finished"}
QB_FIELDS = {"name": "name", "state": "raw", "progress": "part", "dlspeed": "down", "eta": "eta", "size": "size", "amount_left": "left",
             "added_on": "added", "completion_on": "ended", "downloaded": "got"}
TR_FIELDS = {"name": "name", "status": "raw", "percentDone": "part", "rateDownload": "down", "rateUpload": "up", "eta": "eta", "sizeWhenDone": "size",
             "leftUntilDone": "left", "addedDate": "added", "doneDate": "ended", "downloadedEver": "got", "error": "fault",
             "metadataPercentComplete": "meta"}
TR_ASK = ["id", "hashString", *TR_FIELDS]
MESSAGES = {"setup": "torrents.enter_the_address", "address": "torrents.check_the_address", "insecure": "torrents.use_https", "auth": "torrents.password_refused",
            "key": "torrents.key_refused", "login": "torrents.needs_a_login", "banned": "torrents.banned", "blocked": "torrents.blocked",
            "host": "torrents.address_refused", "redirect": "torrents.server_redirects", "wrong": "torrents.wrong_kind", "cert": "torrents.untrusted_certificate",
            "server": "torrents.server_error", "exists": "torrents.already_there", "missing": "torrents.torrent_not_found"}
WHAT = [["toggle", "torrents.what_toggle"], ["pause", "torrents.pause"], ["resume", "torrents.resume"]]
TORRENT = dict(kind="remote", url="/p/torrents/list", custom=True)


class ClientError(Exception):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


# The names a home router, mDNS or Tailscale gives out: any other name with a dot can lead outside, where http is read on the way.
HOME_NAMES = (".local", ".lan", ".home", ".internal", ".home.arpa", ".localdomain", ".fritz.box", ".ts.net")
TAILSCALE = ipaddress.ip_network("100.64.0.0/10")


def local(host):
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return "." not in host or host.endswith(HOME_NAMES)
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip in TAILSCALE


def server_url(text):
    text = str(text or "").strip()
    if text and "://" not in text:
        text = "http://" + text
    text = re.sub(r"/transmission(/(web|rpc))?/*$", "", text.rstrip("/"))
    try:
        parts = urlsplit(text)
        parts.port
    except ValueError:
        return ""
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.query or parts.fragment:
        return ""
    if parts.scheme == "http" and not local(parts.hostname):
        return ""
    return text


def number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0 else 0


def rough(value, digits=2):
    """The first digits only: a speed that wavers a little is not a new state for every screen."""
    value = int(value)
    return round(value, digits - len(str(value))) if value else 0


def rough_time(seconds):
    if not 0 < seconds < 8_640_000:
        return None
    step = 60 if seconds < 1800 else 300 if seconds < 7200 else 1800 if seconds < 86_400 else 21_600
    return max(step, round(seconds / step) * step)


def title(value):
    return " ".join(str(value or "").split())[:160]


def qb_state(t):
    state = QB_STATES.get(t.get("raw"))
    if state:
        return state
    if t.get("raw") == "moving":
        return "downloading" if t.get("left") else "sharing"
    return "checking" if t.get("left") else "sharing"


def tr_state(t):
    status, there = t.get("raw"), t.get("size") and not t.get("left")
    if t.get("fault") == 3:
        return "error"
    if status == 0:
        return "finished" if there else "paused"
    if status in (5, 6) or there:
        return "sharing"
    if status in (1, 2):
        return "checking"
    if status == 3:
        return "queued"
    if t.get("meta", 1) < 1:
        return "metadata"
    return "downloading" if t.get("down") else "stalled"


class Torrents(Plugin):
    id = "torrents"
    scope = "network"
    name = "torrents.name"
    description = "torrents.description"
    icon = "download"
    opt_in = True
    on_demand = True
    interval = 5
    setup_help = "torrents.setup_help"
    settings = [
        field("kind", "torrents.kind", kind="select", default="qbittorrent", setup=True, choices=[
            ["qbittorrent", "torrents.qbittorrent"], ["transmission", "torrents.transmission"]]),
        field("url", "torrents.address", kind="remote", url="/p/torrents/servers?kind={kind}", custom=True, required=True, help="torrents.address_help"),
        field("key", "torrents.key", kind="secret", setup=True, when="kind=qbittorrent", help="torrents.key_help"),
        field("user", "torrents.user", setup=True, help="torrents.user_help"),
        field("password", "torrents.password", kind="secret", setup=True, help="torrents.password_help"),
        field("insecure", "torrents.self_signed", kind="bool", default=False, advanced=True, help="torrents.self_signed_help"),
        field("tell", "torrents.tell", kind="select", default="shown", help="torrents.tell_help", choices=[
            ["shown", "torrents.tell_shown"], ["always", "torrents.tell_always"], ["never", "torrents.tell_never"]]),
    ]
    widgets = [
        dict(type="torrents.downloads", may=["torrents.pause", "torrents.slow", "torrents.add", "torrents.remove"], label="torrents.downloads",
             icon="download", w=6, h=4, keywords=["torrent", "qbittorrent", "transmission", "magnet"], fields=[
                 field("buttons", "torrents.show_buttons", kind="bool", default=True),
                 field("finished", "torrents.show_finished", kind="bool", default=True),
             ]),
    ]
    stream_deck_support = {"torrents.downloads": "keys"}
    presets = [
        preset("torrents.downloads_tile", "download", "torrents.downloads", w=2, h=2),
        preset("torrents.total_progress", "download", "gauge", w=4, h=2, label="torrents.downloads", path="torrents.percent", max=100, unit="%", alert=101),
        button("torrents.pause_or_resume", "pause", "torrents.pause", icon_on="play"),
        button("torrents.slow_mode", "walk", "torrents.slow"),
        button("torrents.add_a_magnet", "plus", "torrents.add"),
    ]
    refused = cookie = None

    async def start(self):
        self.lock, self.door = asyncio.Lock(), asyncio.Lock()
        self._forget()
        self._publish()

    async def stop(self):
        await self._logout()

    async def configure(self):
        await self._logout()
        self._forget()
        self.refused = None
        self._publish()

    def _forget(self):
        self.sid = None
        self.problem = "setup"
        self.failures = 0
        self.at = self.good_at = self.full_at = self.facts_at = -math.inf
        self.rid = 0
        self.items, self.numbers, self.server = {}, {}, {}
        self.known = False
        self.old_api = False

    def wanted(self):
        return self.config.get("tell") == "always"

    def status(self):
        if self.problem is None:
            return ("ok", self.t("torrents.connected_to", app=KINDS[self._kind()]))
        key = {"setup": "url", "address": "url", "insecure": "url", "wrong": "url", "host": "url", "key": "key", "auth": "password", "login": "password",
               "cert": "insecure"}.get(self.problem)
        text = self._message(self.problem)
        return ("warn" if self.problem == "setup" else "error", text, *([key] if key else []))

    def _message(self, kind):
        return self.t(MESSAGES.get(kind, "torrents.isnt_answering"), app=KINDS[self._kind()])

    def redact(self, key, value):
        # a view-only screen sees how far the downloads are, not what they are
        if key == "torrents_list" and isinstance(value, list):
            return [{**r, "id": str(i), "name": self.t("torrents.download_n", n=i + 1)} for i, r in enumerate(value)]
        return [] if key == "torrents_done" else value

    def _kind(self):
        return self.config.get("kind") if self.config.get("kind") in KINDS else "qbittorrent"

    def _base(self):
        text = str(self.config.get("url") or "").strip()
        base = server_url(text)
        if not base:
            raise ClientError("insecure" if text.startswith("http://") and urlsplit(text).hostname else "address" if text else "setup")
        return base

    def _credentials(self):
        return tuple(str(self.config.get(k) or "").strip() if k != "password" else str(self.config.get(k) or "") for k in ("key", "user", "password"))

    def _refuse(self, kind):
        """A client that counts failures locks the address out, so the same login is not tried again until the settings are saved."""
        self.refused = (self._base(), self._credentials(), kind, time.monotonic() + BANNED if kind in ("banned", "blocked") else math.inf)
        raise ClientError(kind)

    def _check_refused(self):
        if self.refused and self.refused[:2] == (self._base(), self._credentials()) and time.monotonic() < self.refused[3]:
            raise ClientError(self.refused[2])

    async def _request(self, method, path, timeout=None, **more):
        self._check_refused()
        try:
            # never follow a redirect: it could carry the password to another server
            async with self.http.request(method, self._base() + path, allow_redirects=False, timeout=timeout or self.http.timeout,
                                         ssl=not self.config.get("insecure"), **more) as r:
                if 300 <= r.status < 400:
                    raise ClientError("redirect")
                if r.status >= 500:
                    raise ClientError("server")
                body = await read_capped(r, MAX_BODY)
                if len(body) > MAX_BODY:
                    raise ClientError("server")
                return r, body
        except ClientError:
            raise
        except aiohttp.ClientConnectorCertificateError:
            raise ClientError("cert") from None
        except BAD:
            raise ClientError("off") from None

    async def _json(self, body):
        try:
            found = await asyncio.to_thread(json.loads, body) if len(body) > BIG_BODY else json.loads(body)
        except (ValueError, RecursionError):
            raise ClientError("wrong") from None
        if not isinstance(found, dict):
            raise ClientError("wrong")
        return found

    async def _qb(self, method, path, data=None, timeout=None):
        key = self._credentials()[0]
        for retry in (False, True):
            headers = {"Authorization": f"Bearer {key}"} if key else {"Cookie": self.cookie[1]} if self.cookie else None
            r, body = await self._request(method, "/api/v2/" + path, data=data, headers=headers, timeout=timeout)
            if key and r.status in (401, 403):
                self._refuse("key")
            if r.status == 401:
                raise ClientError("host")
            if r.status != 403:
                return r.status, body
            if retry:
                raise ClientError("server")
            await self._sign_in()

    async def _sign_in(self):
        base, had = self._base(), self.cookie
        _, user, password = self._credentials()
        async with self.door:
            if self.cookie is not had:
                return
            if not password:
                self._refuse("login")
            self.cookie = None
            r, body = await self._request("POST", "/api/v2/auth/login", data={"username": user, "password": password})
            if r.status == 403:
                self._refuse("banned")
            # a refusal is a 401 since qBittorrent 5.2, and a 200 that says "Fails." before
            if r.status == 401 or body.strip() == b"Fails.":
                self._refuse("auth")
            if r.status not in (200, 204):
                raise ClientError("wrong")
            self.cookie = next(((base, f"{name}={c.value}") for name, c in r.cookies.items() if COOKIE.fullmatch(name)), None)

    async def _logout(self):
        cookie, self.cookie = self.cookie, None
        if cookie:
            try:
                async with self.http.post(cookie[0] + "/api/v2/auth/logout", headers={"Cookie": cookie[1]}, timeout=GOODBYE, allow_redirects=False,
                                          ssl=not self.config.get("insecure")):
                    pass
            except BAD:
                pass

    # shortcut: the older message format, which Transmission 4.1 still reads, move to JSON-RPC when a release drops it
    async def _tr(self, method, timeout=None, **arguments):
        _, user, password = self._credentials()
        auth = aiohttp.BasicAuth(user, password, "utf-8") if user or password else None
        for _ in range(2):
            r, body = await self._request("POST", "/transmission/rpc", json={"method": method, "arguments": arguments}, auth=auth, timeout=timeout,
                                          headers={"X-Transmission-Session-Id": self.sid} if self.sid else None)
            if r.status != 409:
                break
            # a new session id also follows a restart, when the torrents get other numbers
            self.sid, self.full_at = r.headers.get("X-Transmission-Session-Id", "")[:200], -math.inf
        if r.status == 401:
            self._refuse("auth" if auth else "login")
        if r.status == 403:
            self._refuse("blocked")
        if r.status != 200:
            raise ClientError("wrong")
        found = await self._json(body)
        if "result" not in found:
            raise ClientError("wrong")
        if found["result"] != "success":
            raise ClientError("server")
        return found.get("arguments") if isinstance(found.get("arguments"), dict) else {}

    def _merge(self, given, names, state_of, ended):
        for key, raw in given:
            if not isinstance(key, str) or not HASH.fullmatch(key) or not isinstance(raw, dict):
                continue
            old = self.items.get(key)
            if old is None and len(self.items) >= MAX_TORRENTS:
                continue
            t = dict(old or {})
            for there, here in names.items():
                if there in raw:
                    v = raw[there]
                    t[here] = title(v) if here == "name" else str(v)[:40] if here == "raw" and isinstance(v, str) else number(v)
            t["state"] = state_of(t)
            if self.known and t["state"] in HERE:
                # one that came and went between two reads was still downloaded: files that were already there were not
                if old["state"] in COMING if old else t.get("got", 0) >= t.get("size", 0) / 2 > 0:
                    ended.append(t.get("name") or key)
            self.items[key] = t

    async def _sync(self):
        async with self.lock:
            ended = []
            fresh = time.monotonic() - self.good_at < STALE
            self.known = self.known and fresh
            await (self._sync_qb if self._kind() == "qbittorrent" else self._sync_tr)(ended)
            self.known, self.problem, self.failures, self.good_at = True, None, 0, time.monotonic()
        if ended and self.config.get("tell") != "never":
            head = self.t("torrents.download_finished" if len(ended) == 1 else "torrents.downloads_finished", n=len(ended))
            self.notify(head, " · ".join(ended[:3]) + (" …" if len(ended) > 3 else ""), app=KINDS[self._kind()], kind="done", safe="")

    async def _sync_qb(self, ended):
        status, body = await self._qb("GET", f"sync/maindata?rid={self.rid}", timeout=None if self.rid else FIRST)
        found = await self._json(body) if status == 200 else {}
        if "rid" not in found:
            raise ClientError("wrong")
        torrents = found.get("torrents") if isinstance(found.get("torrents"), dict) else {}
        if found.get("full_update"):
            self.items = {k: v for k, v in self.items.items() if k in torrents}
            self.server = {}
        for key in found.get("torrents_removed") or ():
            self.items.pop(str(key), None)
        self._merge(torrents.items(), QB_FIELDS, qb_state, ended)
        state = found.get("server_state")
        if isinstance(state, dict):
            for there, here in (("dl_info_speed", "down"), ("up_info_speed", "up"), ("free_space_on_disk", "free")):
                if there in state:
                    self.server[here] = number(state[there])
            if "use_alt_speed_limits" in state:
                self.server["slow"] = state["use_alt_speed_limits"] is True
        self.rid = int(number(found["rid"]))

    async def _sync_tr(self, ended):
        now = time.monotonic()
        whole = now - self.full_at > FULL or now - self.good_at > RECENT
        found = await self._tr("torrent-get", fields=TR_ASK, format="table", timeout=FIRST if whole else None, **({} if whole else {"ids": "recently-active"}))
        rows = found.get("torrents")
        if not isinstance(rows, list):
            raise ClientError("wrong")
        if rows and isinstance(rows[0], list):
            rows = [dict(zip(rows[0], r)) for r in rows[1:] if isinstance(r, list)]
        rows = [(str(r.get("hashString") or "").lower(), r) for r in rows if isinstance(r, dict)]
        if whole:
            listed = {k for k, _ in rows}
            self.items, self.numbers = {k: v for k, v in self.items.items() if k in listed}, {}
            self.full_at = now
        for n in found.get("removed") or () if not whole else ():
            self.items.pop(self.numbers.pop(n, None), None)
        self._merge(rows, TR_FIELDS, tr_state, ended)
        self.numbers.update((r["id"], k) for k, r in rows if isinstance(r.get("id"), int) and k in self.items)
        if now - self.facts_at > FACTS:
            await self._facts()
            self.facts_at = now
        self.server["down"], self.server["up"] = (sum(t.get(k, 0) for t in self.items.values()) for k in ("down", "up"))

    async def _facts(self):
        session = await self._tr("session-get", fields=["alt-speed-enabled", "download-dir"])
        self.server["slow"] = session.get("alt-speed-enabled") is True
        try:
            space = await self._tr("free-space", path=str(session.get("download-dir") or ""))
            self.server["free"] = number(space.get("size-bytes"))
        except ClientError as e:
            # a folder on a disk that is gone: the downloads still show
            if e.kind != "server":
                raise
            self.server["free"] = 0

    def _pace(self):
        if self.failures:
            return min(60, 5 * 2 ** min(self.failures, 4))
        usage = getattr(self.host, "usage", None)
        if usage and self.wanted() and not usage.reads(self.id, "torrents", "torrents_list", "torrents_done"):
            return UNSEEN
        return 0 if any(t["state"] in ("downloading", "metadata", "checking") for t in self.items.values()) else IDLE

    async def poll(self):
        if time.monotonic() - self.at < self._pace() - 1:
            return
        self.at = time.monotonic()
        try:
            await self._sync()
        except ClientError as e:
            self._failed(e.kind)
        self._publish()

    def _failed(self, kind):
        self.problem, self.failures, self.rid, self.full_at = kind, self.failures + 1, 0, -math.inf

    def _publish(self):
        items = self.items if self.problem is None else {}
        coming = sorted(((k, t) for k, t in items.items() if t["state"] not in HERE), key=lambda x: (ORDER[x[1]["state"]], x[1].get("added", 0), x[0]))
        going = [t for _, t in coming if t["state"] != "paused" and t.get("size")]
        size, left = sum(t["size"] for t in going), sum(t.get("left", 0) for t in going)
        down, up = (self.server.get(k, 0) if items else 0 for k in ("down", "up"))
        self.publish({
            "connected": self.problem is None, "problem": self.problem or "", "kind": self._kind(),
            "down": rough(down), "up": rough(up), "down_mb": round(rough(down) / 1e6, 1), "up_mb": round(rough(up) / 1e6, 1),
            "slow": bool(self.server.get("slow")) and self.problem is None, "free": rough(self.server.get("free", 0), 3) if self.problem is None else 0,
            "total": len(coming), "downloading": sum(t["state"] == "downloading" for _, t in coming),
            "paused": bool(coming) and all(t["state"] == "paused" for _, t in coming),
            "faults": sum(t["state"] in ("error", "missing") for _, t in coming),
            "percent": min(100, int(100 * (size - left) / size)) if size else 0, "eta": rough_time(left / down) if down > 1000 else None})
        self.publish([{"id": k, "name": t.get("name") or k, "state": t["state"], "percent": min(99, int(t.get("part", 0) * 100)), "size": rough(t.get("size", 0), 3),
                       "down": rough(t.get("down", 0)) if t["state"] == "downloading" else 0,
                       "eta": rough_time(t.get("eta", 0)) if t["state"] == "downloading" else None} for k, t in coming[:MAX_ROWS]], part="list")
        done = nlargest(MAX_DONE, ((t.get("ended", 0), k) for k, t in items.items() if t["state"] in HERE and t.get("ended")))
        self.publish([{"id": k, "name": items[k].get("name") or k, "size": rough(items[k].get("size", 0), 3)} for _, k in done], part="done")

    def routes(self):
        return [("GET", "servers", self._servers_route), ("GET", "list", self._list_route)]

    async def _servers_route(self, req):
        if req["role"] != "admin":
            raise web.HTTPForbidden()
        kind = req.query.get("kind")
        base = f"http://127.0.0.1:{PORTS.get(kind, 0)}"
        found = kind in KINDS and await self._probe(kind, base)
        return web.json_response([{"value": base, "label": self.t("torrents.on_this_computer", app=KINDS[kind]), "icon": kind}] if found else [])

    async def _probe(self, kind, base):
        try:
            async with self.http.get(base + ("/api/v2/app/version" if kind == "qbittorrent" else "/transmission/rpc"), timeout=PROBE, allow_redirects=False) as r:
                if kind == "transmission":
                    return "X-Transmission-Session-Id" in r.headers or "Transmission" in r.headers.get("WWW-Authenticate", "")
                body = await read_capped(r, 200)
                return r.status == 403 and body == b"Forbidden" or r.status == 200 and bool(re.fullmatch(rb"v\d[\w.]+", body))
        except BAD:
            return False

    async def _list_route(self, req):
        if req["role"] == "view":
            raise web.HTTPForbidden()
        try:
            await self._fresh()
        except ClientError:
            return web.json_response([])
        rows = sorted(self.items.items(), key=lambda x: (x[1]["state"] in HERE, (x[1].get("name") or "").lower()))
        groups = {True: self.t("torrents.finished"), False: self.t("torrents.downloads")}
        return web.json_response([{"value": k, "label": t.get("name") or k, "group": groups[t["state"] in HERE]} for k, t in rows[:MAX_PICKER]])

    async def _fresh(self):
        if time.monotonic() - self.good_at > IDLE + 5 or self.problem:
            await self._sync()

    async def _do(self, work):
        try:
            await work
        except ClientError as e:
            raise RuntimeError(self._message(e.kind)) from None
        self._publish()
        # a client answers before it has finished: the next turn reads the real state
        self.at = -math.inf

    def _pick(self, torrent):
        given = str(torrent or "").strip()
        if given.lower() in self.items:
            return given.lower()
        named = [k for k, t in self.items.items() if (t.get("name") or "").lower() == given.lower()]
        if len(named) != 1:
            raise ClientError("missing")
        return named[0]

    async def _set(self, what, keys):
        if self._kind() == "transmission":
            await self._tr("torrent-start" if what == "resume" else "torrent-stop", ids=keys)
            return
        names = (("start", "resume"), ("stop", "pause"))[what == "pause"]
        status, _ = await self._qb("POST", f"torrents/{names[self.old_api]}", {"hashes": "|".join(keys)})
        if status == 404 and not self.old_api:
            # before 5.0, qBittorrent called them pause and resume
            self.old_api = True
            status, _ = await self._qb("POST", f"torrents/{names[1]}", {"hashes": "|".join(keys)})
        if status != 200:
            raise ClientError("server")

    async def _pause(self, torrent, what):
        await self._fresh()
        keys = [self._pick(torrent)] if str(torrent or "").strip() else [k for k, t in self.items.items() if t["state"] not in HERE]
        if what not in ("pause", "resume"):
            what = "resume" if all(self.items[k]["state"] in ("paused", "finished") for k in keys) else "pause"
        if not keys:
            return
        await self._set(what, keys)
        for k in keys:
            t = self.items.get(k)
            if t:
                here = t["state"] in HERE
                t.update(down=0, state=("finished" if here else "paused") if what == "pause" else "sharing" if here else "stalled")

    @action("pause", "torrents.pause_or_resume", icon="pause", icon_on="play", short="torrents.pause_or_resume", active="torrents.paused", fields=[
        field("torrent", "torrents.torrent", help="torrents.torrent_help", **TORRENT),
        field("what", "torrents.what_to_do", kind="select", default="toggle", choices=WHAT),
    ])
    async def pause(self, torrent="", what="toggle"):
        await self._do(self._pause(torrent, what))

    async def _slow(self, what):
        want = {"on": True, "off": False}.get(what)
        if self._kind() == "transmission":
            if want is None:
                want = (await self._tr("session-get", fields=["alt-speed-enabled"])).get("alt-speed-enabled") is not True
            await self._tr("session-set", **{"alt-speed-enabled": want})
        else:
            status, body = await self._qb("GET", "transfer/speedLimitsMode")
            if status != 200:
                raise ClientError("wrong")
            now = body.strip() == b"1"
            want = not now if want is None else want
            if want != now and (await self._qb("POST", "transfer/toggleSpeedLimitsMode"))[0] != 200:
                raise ClientError("server")
        self.server["slow"] = want

    @action("slow", "torrents.slow_mode", icon="walk", short="torrents.slow_mode", active="torrents.slow", fields=[
        field("what", "torrents.what_to_do", kind="select", default="toggle", help="torrents.slow_help", choices=[
            ["toggle", "torrents.slow_toggle"], ["on", "torrents.slow_on"], ["off", "torrents.slow_off"]]),
    ])
    async def slow(self, what="toggle"):
        await self._do(self._slow(what))

    async def _add(self, link):
        if self._kind() == "transmission":
            found = await self._tr("torrent-add", filename=link)
            if "torrent-duplicate" in found:
                raise ClientError("exists")
            return
        status, body = await self._qb("POST", "torrents/add", {"urls": link})
        if status == 409 or body.strip() == b"Fails.":
            raise ClientError("exists")
        if status not in (200, 202):
            raise ClientError("server")

    @action("add", "torrents.add_a_magnet", icon="plus", short="torrents.add_a_magnet", fields=[
        field("link", "torrents.magnet_link", placeholder="magnet:?xt=urn:btih:…", help="torrents.magnet_help"),
    ])
    async def add(self, link=""):
        link = str(link or "").strip()
        if len(link) > MAX_LINK or not MAGNET.fullmatch(link):
            raise RuntimeError(self.t("torrents.not_a_magnet"))
        await self._do(self._add(link))

    async def _remove(self, torrent, files):
        await self._fresh()
        key = self._pick(torrent)
        if self._kind() == "transmission":
            await self._tr("torrent-remove", ids=[key], **{"delete-local-data": files})
        elif (await self._qb("POST", "torrents/delete", {"hashes": key, "deleteFiles": "true" if files else "false"}))[0] != 200:
            raise ClientError("server")
        self.items.pop(key, None)

    @action("remove", "torrents.remove_a_torrent", icon="trash", fields=[
        field("torrent", "torrents.torrent", required=True, **TORRENT),
        field("files", "torrents.also_delete_files", kind="bool", default=False, help="torrents.also_delete_files_help"),
    ])
    async def remove(self, torrent="", files=False):
        if not str(torrent or "").strip():
            raise RuntimeError(self.t("torrents.pick_a_torrent"))
        await self._do(self._remove(torrent, files is True))

    def stream_deck(self, w, wide, high):
        s = self.host.state.get("torrents") or {}
        if not s.get("connected"):
            return keyart.away("download")
        mb = keyart.fmt(s["down_mb"], "full")
        faces = [{"t": "ring", "ratio": s["percent"] / 100, "text": f"{s['percent']} %" if s["total"] else "0", "foot": f"{mb} MB/s"},
                 {"t": "icon", "icon": "play" if s["paused"] else "pause", "do": [{"do": "torrents.pause"}], "off": not s["total"]},
                 {"t": "icon", "icon": "walk", "fill": "on" if s["slow"] else None, "do": [{"do": "torrents.slow"}]}]
        for r in (self.host.state.get("torrents_list") or [])[:max(0, wide * high - 3)]:
            faces.append({"t": "ring", "ratio": r["percent"] / 100, "text": str(r["percent"]), "foot": r["name"][:24], "off": r["state"] == "paused",
                          "alert": r["state"] in ("error", "missing"), "do": [{"do": "torrents.pause", "torrent": r["id"]}]})
        return {"faces": faces[:wide * high]}

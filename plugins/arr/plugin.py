import asyncio
import io
import ipaddress
import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlsplit

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, button, field, preset, read_capped

LOCAL = {"127.0.0.1", "::1"}
BAD = (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, TypeError, AttributeError, LookupError)
EVERY = 30  # Sonarr and Radarr look at their download clients once a minute, so a faster read shows nothing newer
SLOW = 600
BACK_OFF = 600
CHECK_AGAIN = 6  # seconds a command gets before its effect is read
TIMEOUT = aiohttp.ClientTimeout(total=20)
PROBE = aiohttp.ClientTimeout(total=2)
MAX_JSON, MAX_POSTER, HEAVY_POSTER, HEAVY_JSON, MAX_CACHE = 8 << 20, 4 << 20, 150_000, 50_000, 2 << 20
MAX_QUEUE, MAX_UPCOMING, MAX_RECENT, MAX_MISSING, MAX_HEALTH, MAX_POSTERS = 20, 60, 20, 30, 8, 64
HEIGHTS = (250, 500)  # the poster sizes Sonarr and Radarr keep ready
POSTER_TYPES = ("image/jpeg", "image/png", "image/webp", "image/gif")
IMPORTED = 3  # downloadFolderImported, the same number in both history tables
STUCK = {"trackedDownloadStatus": ("warning", "error"), "trackedDownloadState": ("importBlocked", "failedPending", "failed"),
         "status": ("warning", "failed", "downloadClientUnavailable")}
RELEASES = (("digitalRelease", "digital"), ("physicalRelease", "disc"), ("inCinemas", "cinema"))
PRIVATE = ("overview", "facts", "day_id")
KINDS = {
    "sonarr": dict(name="Sonarr", port=8989, thing="series", item="episode", days=14, unknown="includeUnknownSeriesItems",
                   queue={"includeSeries": "true", "includeEpisode": "true"}, calendar={"includeSeries": "true"},
                   missing={"includeSeries": "true", "pageSize": MAX_MISSING, "sortKey": "episodes.airDateUtc"},
                   search="EpisodeSearch", ids="episodeIds", search_all="MissingEpisodeSearch", refresh="RefreshSeries"),
    "radarr": dict(name="Radarr", port=7878, thing="movie", item="movie", days=60, unknown="includeUnknownMovieItems",
                   queue={"includeMovie": "true"}, calendar={},
                   missing={"pageSize": MAX_MISSING * 2, "sortKey": "movieMetadata.digitalRelease"},
                   search="MoviesSearch", ids="movieIds", search_all="MissingMoviesSearch", refresh="RefreshMovie"),
}
WHAT = field("what", "arr.show", kind="select", default="", choices=[["", "arr.both"], ["sonarr", "arr.series"], ["radarr", "arr.films"]])
APP = field("app", "arr.app", kind="select", default="", choices=[["", "arr.both"], ["sonarr", "Sonarr"], ["radarr", "Radarr"]])


class ArrError(Exception):
    """A failure as a kind, never as a text: an aiohttp message can hold the address."""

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
    text = str(text or "").strip().rstrip("/")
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


def local_now():
    return datetime.now().astimezone()


def clean(text, limit=120):
    return "".join(c if c.isprintable() else " " for c in str(text or "")[:limit * 2]).strip()[:limit].rstrip()


def whole(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def node(value):
    return value if isinstance(value, dict) else {}


def nodes(value):
    return [n for n in value if isinstance(n, dict)] if isinstance(value, list) else []


def moment(text):
    try:
        when = datetime.fromisoformat(str(text))
    except ValueError:
        return None
    when = when if when.tzinfo else when.replace(tzinfo=timezone.utc)
    try:
        return when.astimezone()
    except (OSError, OverflowError):  # Windows has no local time before 1970
        return when


def day_of(text):
    try:
        return date.fromisoformat(str(text)[:10]).isoformat()
    except ValueError:
        return None


def minutes_left(text):
    found = re.fullmatch(r"(?:(\d{1,3})\.)?(\d{1,2}):(\d{2}):(\d{2})(?:\.\d+)?", str(text or ""))
    if not found:
        return None
    d, h, m, s = (int(x or 0) for x in found.groups())
    total = (d * 24 + h) * 60 + m + (s > 0)
    return total if total < 60 else round(total / 5) * 5


def about(thing):
    genres = [clean(g, 24) for g in (thing.get("genres") or [])[:3] if isinstance(g, str)] if isinstance(thing.get("genres"), list) else []
    return [x for x in (whole(thing.get("year")) or None, clean(thing.get("network") or thing.get("studio"), 40), *genres) if x]


def episode_item(e, series):
    return {"title": clean(series.get("title")) or "?", "name": clean(e.get("title")), "season": whole(e.get("seasonNumber")),
            "first": whole(e.get("episodeNumber")), "last": whole(e.get("episodeNumber")), "count": 1, "poster": whole(series.get("id")),
            "overview": clean(e.get("overview") or series.get("overview"), 600), "facts": about(series)}


def film_item(movie):
    return {"title": clean(movie.get("title")) or "?", "name": "", "season": None, "first": None, "last": None, "count": 1,
            "poster": whole(movie.get("id")), "year": whole(movie.get("year")) or None, "overview": clean(movie.get("overview"), 600),
            "facts": about(movie)}


def item_of(app_id, record):
    """What a queue or history record is about, or None when the app doesn't know it."""
    if app_id == "radarr":
        movie = node(record.get("movie"))
        return film_item(movie) if whole(movie.get("id")) else None
    series, episode = node(record.get("series")), node(record.get("episode"))
    return episode_item(episode, series) if whole(series.get("id")) else None


def group(items, key):
    """One line for the episodes of a season that go together."""
    out = {}
    for item in items:
        at = out.setdefault(key(item), item)
        if at is item:
            continue
        at["count"] += 1
        at["name"] = ""
        if item["first"] is not None and at["first"] is not None:
            at["first"], at["last"] = min(at["first"], item["first"]), max(at["last"], item["last"])
        for flag, merge in (("have", all), ("stuck", any)):
            if flag in at:
                at[flag] = merge((at[flag], item[flag]))
        at["why"] = at.get("why") or item.get("why") or ""
    return list(out.values())


def queue_state(r):
    if any(r.get(k) in bad for k, bad in STUCK.items()):
        return "stuck"
    if r.get("trackedDownloadState") in ("importPending", "importing", "imported") or r.get("status") == "completed":
        return "importing"
    return {"paused": "paused", "downloading": "downloading"}.get(r.get("status"), "waiting")


def reason(r):
    for note in nodes(r.get("statusMessages")):
        for text in note.get("messages") or []:
            if isinstance(text, str) and text.strip():
                return clean(text, 200)
    return clean(r.get("errorMessage"), 200)


def smaller(body):
    from PIL import Image

    with Image.open(io.BytesIO(body)) as image:
        if image.width * image.height > 40_000_000:
            raise ValueError("too large")
        image.draft("RGB", (334, 500))
        image.thumbnail((334, 500))
        out = io.BytesIO()
        image.convert("RGB").save(out, "JPEG", quality=82)
    return out.getvalue()


class App:
    def __init__(self, app_id):
        self.id, self.kind = app_id, KINDS[app_id]
        self.problem, self.fails, self.next, self.slow = "setup", 0, 0.0, 0.0
        self.queue, self.queued, self.ids, self.names = [], 0, set(), {}
        self.upcoming, self.recent, self.missing, self.missing_count, self.health = [], [], [], 0, []
        self.last_import = None

    @property
    def ok(self):
        return not self.problem


class Arr(Plugin):
    id = "arr"
    scope = "network"
    name = "arr.name"
    description = "arr.description"
    icon = "sonarr"
    opt_in = True
    on_demand = True
    interval = EVERY
    setup_help = "arr.setup_help"
    settings = [
        field("sonarr_url", "arr.sonarr_address", kind="remote", url="/p/arr/found?app=sonarr", custom=True, setup=True,
              default="http://localhost:8989", help="arr.address_help"),
        field("sonarr_key", "arr.sonarr_key", kind="secret", setup=True, help="arr.key_help"),
        field("radarr_url", "arr.radarr_address", kind="remote", url="/p/arr/found?app=radarr", custom=True, setup=True,
              default="http://localhost:7878", help="arr.address_help"),
        field("radarr_key", "arr.radarr_key", kind="secret", setup=True, help="arr.key_help"),
        field("notify", "arr.banner", kind="bool", default=False, help="arr.banner_help"),
        field("insecure", "arr.self_signed", kind="bool", default=False, advanced=True, help="arr.self_signed_help"),
    ]
    widgets = [
        dict(type="arr.upcoming", may=[], label="arr.coming_up", icon="calendar", w=8, h=4, keywords=["sonarr", "radarr"], fields=[
            WHAT,
            field("layout", "arr.layout", kind="variant", default="posters", choices=[
                ["posters", "arr.layout_posters"], ["list", "arr.layout_list"], ["week", "arr.layout_week"]]),
        ]),
        dict(type="arr.queue", may=["arr.refresh", "arr.drop"], label="arr.on_the_way", icon="download", w=6, h=4, keywords=["sonarr", "radarr"],
             fields=[WHAT]),
        dict(type="arr.recent", may=[], label="arr.recently_added", icon="film", w=8, h=4, keywords=["sonarr", "radarr"], fields=[
            WHAT,
            field("layout", "arr.layout", kind="variant", default="posters", choices=[
                ["posters", "arr.layout_posters"], ["list", "arr.layout_list"]]),
        ]),
        dict(type="arr.missing", may=["arr.search", "arr.search_missing"], label="arr.missing", icon="search", w=6, h=4,
             keywords=["sonarr", "radarr"], fields=[WHAT]),
        dict(type="arr.health", may=["arr.refresh"], label="arr.health", icon="shield", w=4, h=2, keywords=["sonarr", "radarr"], fields=[]),
    ]
    stream_deck_support = {"arr.upcoming": "simple", "arr.recent": "simple", "arr.queue": "simple", "arr.missing": "simple", "arr.health": "simple"}
    presets = [
        preset("arr.this_week", "calendar", "arr.upcoming", w=10, h=5, layout="week"),
        preset("arr.number_on_the_way", "download", "value", text="{arr.queue}", label="arr.on_the_way", icon="download"),
        button("arr.search_everything_missing", "search", "arr.search_missing", app=""),
        button("arr.check_downloads", "refresh", "arr.refresh", app="", what="downloads"),
    ]

    async def start(self):
        self.apps = {app_id: App(app_id) for app_id in KINDS}
        self.today = ""
        self.cache = {}
        self.posters = set()
        self.timer = None
        self._publish()

    async def stop(self):
        if self.timer:
            self.timer.cancel()

    async def configure(self):
        self.apps = {app_id: App(app_id) for app_id in KINDS}
        self.cache.clear()

    def wanted(self):
        return bool(self.config.get("notify"))

    def status(self):
        found = [a for a in self.apps.values() if a.problem and a.problem != "setup"]
        if found:
            app = found[0]
            return "error" if app.problem == "auth" else "warn", self._message(app, app.problem), \
                f"{app.id}_{'key' if app.problem == 'auth' else 'url'}"
        if not any(self._key(a) for a in self.apps.values()):
            return "warn", self.t("arr.paste_a_key"), "sonarr_key"
        return None

    def redact(self, key, value):
        # these texts quote folders, indexers and download clients
        if key == "arr_queue" and isinstance(value, list):
            return [{**i, "why": ""} for i in value]
        if key == "arr_health" and isinstance(value, list):
            return [{**h, "text": ""} for h in value]
        return value

    def _message(self, app, kind):
        return self.t({"address": "arr.check_the_address", "insecure": "arr.use_https", "auth": "arr.key_refused", "cert": "arr.untrusted_certificate",
                       "redirect": "arr.server_redirects", "not_arr": "arr.not_the_app", "server": "arr.server_error", "gone": "arr.no_longer_listed",
                       "setup": "arr.app_not_set_up"}.get(kind, "arr.isnt_answering"), app=app.kind["name"])

    def _key(self, app):
        return str(self.config.get(f"{app.id}_key") or "").strip()

    def _on(self, wanted=""):
        found = [a for a in self.apps.values() if wanted in ("", a.id) and self._key(a)]
        if not found:
            raise RuntimeError(self._message(self.apps[wanted], "setup") if wanted in self.apps else self.t("arr.paste_a_key"))
        return found

    async def _call(self, app, method, path, params=None, body=None, picture=False):
        text, key = str(self.config.get(f"{app.id}_url") or "").strip(), self._key(app)
        base = server_url(text)
        if not key:
            raise ArrError("setup")
        if not base:
            raise ArrError("insecure" if text.startswith("http://") else "address")
        if len(key) > 128 or not key.isascii() or not key.isprintable() or " " in key:
            raise ArrError("auth")
        try:
            # never follow a redirect: it could carry the key to another server
            async with self.http.request(method, f"{base}/api/v3/{path}", params=params, json=body, timeout=TIMEOUT, allow_redirects=False,
                                         headers={"X-Api-Key": key, "Accept": "image/*" if picture else "application/json"},
                                         ssl=False if self.config.get("insecure") else True) as r:
                if r.status in (401, 403):
                    raise ArrError("auth")
                if r.status == 404:
                    raise ArrError("gone")
                if 300 <= r.status < 400:
                    raise ArrError("redirect")
                if r.status >= 400:
                    raise ArrError("server")
                if method != "GET":
                    return None
                limit = MAX_POSTER if picture else MAX_JSON
                data = await read_capped(r, limit)
                if len(data) > limit:
                    raise ArrError("server")
                if picture:
                    kind = r.headers.get("Content-Type", "").split(";")[0].strip().lower()
                    if kind not in POSTER_TYPES:
                        raise ArrError("gone")
                    return data, kind
            try:
                return await asyncio.to_thread(json.loads, data) if len(data) > HEAVY_JSON else json.loads(data)
            except ValueError:
                raise ArrError("not_arr") from None
        except ArrError:
            raise
        except aiohttp.ClientConnectorCertificateError:
            raise ArrError("cert") from None
        except BAD:
            raise ArrError("off") from None

    async def _page(self, app, path, **params):
        found = await self._call(app, "GET", path, {"page": 1, "sortDirection": "descending", **params})
        if not isinstance(found, dict) or not isinstance(found.get("records"), list):
            raise ArrError("not_arr")
        return nodes(found["records"]), whole(found.get("totalRecords")) or 0

    async def _list(self, app, path, params=None):
        found = await self._call(app, "GET", path, params)
        if not isinstance(found, list):
            raise ArrError("not_arr")
        return nodes(found)

    async def poll(self):
        # Any button pressed on a deck wakes every extension: read again only what is due.
        now = time.monotonic()
        due = [a for a in self.apps.values() if now >= a.next]
        await asyncio.gather(*(self._read(a, now) for a in due))
        if due or self.today != local_now().date().isoformat():
            self._publish()

    async def _read(self, app, now):
        app.next = now + EVERY - 5
        if not self._key(app):
            app.problem = "setup"
            return
        try:
            gone, late = await self._queue(app), now >= app.slow
            if gone or late:
                added = await self._history(app)
                if added or late:
                    await self._calendar(app)
                    await self._wanted(app)
                if late:
                    app.health = [{"app": app.id, "level": h["type"], "text": clean(h.get("message"), 200)} for h in await self._list(app, "health")
                                  if h.get("type") in ("notice", "warning", "error")][:MAX_HEALTH]
                    app.slow = now + SLOW
            app.problem, app.fails = "", 0
        except ArrError as e:
            app.problem = "not_arr" if e.kind == "gone" else e.kind
            app.fails += 1
            app.next = now + min(EVERY * 2 ** min(app.fails, 6), BACK_OFF) - 5
            app.queue, app.queued, app.ids = [], 0, set()

    async def _queue(self, app):
        ask = {"pageSize": 100, "sortKey": "timeleft", "sortDirection": "ascending", app.kind["unknown"]: "true"}
        records, total = await self._page(app, "queue", **ask)
        owner = app.kind["thing"] + "Id"
        ids = {r["id"] for r in records if whole(r.get("id")) is not None}
        # A record with its series weighs ten times more, so the names are asked once, when something new comes in.
        if any(whole(r.get(owner)) and r.get("id") not in app.names for r in records):
            for r in (await self._page(app, "queue", **ask, **app.kind["queue"]))[0]:
                app.names[r.get("id")] = item_of(app.id, r)
        app.names = {i: app.names[i] for i in ids if i in app.names}
        items = []
        for r in records:
            if whole(r.get("id")) is None:
                continue
            known = app.names.get(r["id"]) or {"title": clean(r.get("title")) or "?", "name": "", "season": None, "first": None, "last": None,
                                               "count": 1, "poster": None}
            size, left, state = r.get("size"), r.get("sizeleft"), queue_state(r)
            done = 1 - left / size if isinstance(size, (int, float)) and isinstance(left, (int, float)) and size > 0 else 0
            items.append({**known, "id": f"{app.id}:{r['id']}", "app": app.id, "state": state, "stuck": state == "stuck",
                          "progress": round(min(max(done, 0), 1), 2), "left": minutes_left(r.get("timeleft")) if state == "downloading" else None,
                          "why": reason(r) if state == "stuck" else "", "day_id": clean(r.get("downloadId"), 200) or r["id"]})
        app.queue = group(items, lambda i: i["day_id"])
        for i in app.queue:
            if i.pop("stuck"):
                i["state"] = "stuck"
        app.queued = len(app.queue) + max(total - len(records), 0)
        gone, app.ids = bool(app.ids - ids), ids
        return gone

    async def _history(self, app):
        ask = {"sortKey": "date", "eventType": IMPORTED}
        latest = [r["id"] for r in (await self._page(app, "history", pageSize=1, **ask))[0] if whole(r.get("id"))]
        if app.last_import is not None and (not latest or latest[0] == app.last_import):
            return False
        before, app.last_import = app.last_import, latest[0] if latest else 0
        if not latest:
            return False
        items = []
        for r in (await self._page(app, "history", pageSize=40, **ask, **app.kind["queue"]))[0]:
            item, when = item_of(app.id, r), moment(r.get("date"))
            if item and when and whole(r.get("id")):
                items.append({**item, "id": f"{app.id}:{r['id']}", "app": app.id, "day": when.date().isoformat(),
                              "time": when.hour * 60 + when.minute, "new": before is not None and r["id"] > before})
        together = lambda i: (i["poster"], i["season"], i["day"])  # noqa: E731
        self._announce(group([dict(i) for i in items if i.pop("new")], together))
        app.recent = group(items, together)[:MAX_RECENT]
        return True

    def _announce(self, items):
        if not items or not self.config.get("notify"):
            return
        many = len(items) > 3
        for title, body in [(self.t("arr.n_new_in_your_library", n=len(items)), ", ".join(i["title"] for i in items)[:200])] if many else \
                [(self.t("arr.now_in_your_library"), self._label(i)) for i in items]:
            self.notify(title, body, open={"list": "recent"}, kind="done")

    def _code(self, i):
        if i.get("season") is None or i.get("first") is None:
            return str(i.get("year") or "")
        shape = "arr.season_episode" if i["first"] == i["last"] else \
            "arr.season_episodes" if i["last"] - i["first"] + 1 == i["count"] else "arr.season_n_episodes"
        return self.t(shape, season=i["season"], first=i["first"], last=i["last"], n=i["count"])

    def _label(self, i):
        return " ".join(x for x in (i["title"], self._code(i)) if x)

    async def _calendar(self, app):
        begin = local_now().replace(hour=0, minute=0, second=0, microsecond=0)
        end = begin + timedelta(days=app.kind["days"])
        found = await self._list(app, "calendar", {"start": begin.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                                   "end": end.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), **app.kind["calendar"]})
        today, items = begin.date().isoformat(), []
        for n in found:
            if not whole(n.get("id")):
                continue
            base = {"id": f"{app.id}:{n['id']}", "app": app.id, "have": n.get("hasFile") is True}
            if app.id == "sonarr":
                when = moment(n.get("airDateUtc"))
                if when:
                    items.append({**episode_item(n, node(n.get("series"))), **base, "day": when.date().isoformat(), "time": when.hour * 60 + when.minute})
            else:
                days = sorted((day, release) for name, release in RELEASES if (day := day_of(n.get(name))) and day >= today)
                if days:
                    items.append({**film_item(n), **base, "day": days[0][0], "time": None, "release": days[0][1]})
        app.upcoming = group(items, lambda i: (i["poster"], i["season"], i["day"]))[:MAX_UPCOMING]

    async def _wanted(self, app):
        records, app.missing_count = await self._page(app, "wanted/missing", monitored="true", **app.kind["missing"])
        items = []
        for n in records:
            if not whole(n.get("id")):
                continue
            item = episode_item(n, node(n.get("series"))) if app.id == "sonarr" else film_item(n)
            when = moment(n.get("airDateUtc")) if app.id == "sonarr" else None
            day = when.date().isoformat() if when else next((d for name, _ in RELEASES if (d := day_of(n.get(name)))), None)
            items.append({**item, "id": f"{app.id}:{n['id']}", "app": app.id, "day": day, "out": n.get("isAvailable") is not False})
        # Radarr counts films that aren't out yet as missing: they come last, since a search can't find them
        app.missing = sorted(items, key=lambda i: not i["out"])[:MAX_MISSING]

    def _publish(self):
        self.today = today = local_now().date().isoformat()
        apps = list(self.apps.values())
        order = {"stuck": 0, "downloading": 1, "importing": 2, "paused": 3, "waiting": 4}
        queue = sorted((i for a in apps for i in a.queue), key=lambda i: (order[i["state"]], i["left"] if i["left"] is not None else 1 << 20))
        upcoming = sorted((i for a in apps for i in a.upcoming if i["day"] >= today),
                          key=lambda i: (i["day"], 1440 if i["time"] is None else i["time"], i["title"]))[:MAX_UPCOMING]
        recent = sorted((i for a in apps for i in a.recent), key=lambda i: (i["day"], i["time"]), reverse=True)[:MAX_RECENT]
        missing = sorted((i for a in apps for i in a.missing), key=lambda i: (i["out"], i["day"] or ""), reverse=True)[:MAX_MISSING]
        health = [h for a in apps for h in a.health]
        lists = {"queue": queue[:MAX_QUEUE], "upcoming": upcoming, "recent": recent, "missing": missing}
        self.lists = lists
        self.posters = {(i["app"], i["poster"]) for items in lists.values() for i in items if i["poster"]}
        set_up = [a for a in apps if a.problem != "setup"]
        self.publish({
            "connected": any(a.ok for a in apps), "today": today, "queue": sum(a.queued for a in apps),
            "stuck": sum(i["state"] == "stuck" for i in queue), "missing": sum(a.missing_count for a in apps), "warnings": len(health),
            "out_today": sum(i["count"] for i in upcoming if i["day"] == today), "next": self._label(upcoming[0]) if upcoming else "",
            "last": self._label(recent[0]) if recent else "",
            "apps": {a.id: {"ok": a.ok, "queue": a.queued, "missing": a.missing_count} for a in set_up},
        })
        for name, items in lists.items():
            self.publish([{k: v for k, v in i.items() if k not in PRIVATE and v not in (None, "")} for i in items], part=name)
        self.publish(health, part="health")

    def routes(self):
        return [("GET", "found", self._found), ("GET", "wanted", self._wanted_route), ("GET", "poster", self._poster), ("GET", "about", self._about)]

    async def _found(self, req):
        if req.remote not in LOCAL and req.get("role") != "admin":
            raise web.HTTPForbidden()
        app = self.apps.get(req.query.get("app"))
        if not app:
            raise web.HTTPNotFound()
        hosts = ["localhost"]
        for other in self.apps:
            host = urlsplit(server_url(self.config.get(f"{other}_url"))).hostname
            if host and host not in (*hosts, "127.0.0.1"):
                hosts.append(host)

        async def probe(url):
            try:
                async with self.http.get(url + "/ping", timeout=PROBE, allow_redirects=False) as r:
                    return r.status == 200 and str(node(json.loads(await read_capped(r, 1000))).get("status")).upper() == "OK"
            except BAD:
                return False

        urls = [f"http://{f'[{h}]' if ':' in h else h}:{app.kind['port']}" for h in hosts]
        answers = await asyncio.gather(*(probe(u) for u in urls))
        return web.json_response([{"value": u, "label": u, "icon": app.id} for u, ok in zip(urls, answers) if ok])

    async def _wanted_route(self, _):
        return web.json_response([{"value": i["id"], "label": self._label(i), "group": KINDS[i["app"]]["name"], "icon": "film" if i["app"] == "radarr" else "tv"}
                                  for i in self.lists["missing"]])

    async def _about(self, req):
        item = next((i for i in self.lists.get(req.query.get("list"), []) if i["id"] == req.query.get("id")), None)
        if not item:
            raise web.HTTPNotFound()
        return web.json_response({"overview": item.get("overview", ""), "facts": item.get("facts", [])})

    async def _poster(self, req):
        app, pid = self.apps.get(req.query.get("app")), str(req.query.get("id") or "")
        # only a poster the lists show: the route can't be used to browse the server
        if not app or not re.fullmatch(r"[0-9]{1,9}", pid) or (app.id, int(pid)) not in self.posters:
            raise web.HTTPNotFound()
        height = HEIGHTS[req.query.get("h") != "250"]
        key = (app.id, int(pid), height)
        if key not in self.cache:
            try:
                body, kind = await self._call(app, "GET", f"mediacover/{int(pid)}/poster-{height}.jpg", picture=True)
                if len(body) > HEAVY_POSTER:  # it sends the original when the small one isn't made yet
                    body, kind = await asyncio.to_thread(smaller, body), "image/jpeg"
                found = body, kind
            except ArrError as e:
                if e.kind != "gone":
                    raise web.HTTPNotFound() from None
                found = None
            except Exception:
                found = None
            room = MAX_CACHE - len(found[0] if found else b"")
            while self.cache and (len(self.cache) >= MAX_POSTERS or sum(len(f[0]) for f in self.cache.values() if f) > room):
                self.cache.pop(next(iter(self.cache)))
            self.cache[key] = found
        if not self.cache[key]:
            raise web.HTTPNotFound()
        body, kind = self.cache[key]
        return web.Response(body=body, content_type=kind, headers={"Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff"})

    async def _command(self, app, name, **body):
        try:
            await self._call(app, "POST", "command", body={"name": name, **body})
        except ArrError as e:
            raise RuntimeError(self._message(app, e.kind)) from None

    @staticmethod
    def _parse(item):
        found = re.fullmatch(r"(sonarr|radarr):([0-9]{1,10})", str(item or "").strip())
        return (found[1], int(found[2])) if found else (None, None)

    @action("search", "arr.search_for_a_missing_one", icon="search", short="arr.search", fields=[
        field("item", "arr.missing_one", kind="remote", url="/p/arr/wanted", custom=True, help="arr.missing_one_help"),
    ])
    async def search(self, item=""):
        app_id, number = self._parse(item)
        if not app_id:
            raise RuntimeError(self.t("arr.pick_a_missing_one"))
        app = self._on(app_id)[0]
        await self._command(app, app.kind["search"], **{app.kind["ids"]: [number]})

    @action("search_missing", "arr.search_everything_missing", icon="search", fields=[APP])
    async def search_missing(self, app=""):
        for one in self._on(app):
            await self._command(one, one.kind["search_all"])

    @action("refresh", "arr.refresh_the_app", icon="refresh", fields=[
        APP,
        field("what", "arr.refresh_what", kind="select", default="downloads", choices=[
            ["downloads", "arr.refresh_downloads"], ["library", "arr.refresh_library"]], help="arr.refresh_help"),
    ])
    async def refresh_now(self, app="", what="downloads"):
        for one in self._on(app):
            await self._command(one, one.kind["refresh"] if what == "library" else "RefreshMonitoredDownloads")
            one.slow = 0.0
            self._soon(one)

    @action("drop", "arr.remove_and_try_another", icon="trash", hidden=True, fields=[field("item", "arr.download")])
    async def drop(self, item=""):
        app_id, number = self._parse(item)
        app = self.apps.get(app_id)
        if not app or not any(i["id"] == item and i["state"] == "stuck" for i in app.queue):
            raise RuntimeError(self.t("arr.download_no_longer_listed"))
        try:
            await self._call(app, "DELETE", f"queue/{number}", {"removeFromClient": "true", "blocklist": "true", "skipRedownload": "false"})
        except ArrError as e:
            raise RuntimeError(self.t("arr.download_no_longer_listed") if e.kind == "gone" else self._message(app, e.kind)) from None
        app.queue = [i for i in app.queue if i["id"] != item]
        app.queued = max(app.queued - 1, 0)
        self._publish()
        self._soon(app)

    def _soon(self, app):
        app.next = time.monotonic() + CHECK_AGAIN
        if self.timer:
            self.timer.cancel()
        self.timer = asyncio.get_running_loop().call_later(CHECK_AGAIN + 0.1, self.refresh)

    def _deck_poster(self, item):
        return keyart.image(f"http://127.0.0.1:{self.host.settings['port']}/p/arr/poster?app={item['app']}&id={item['poster']}&h=250"
                            if item.get("poster") else None)

    def stream_deck(self, w, wide, high):
        s, keys, kind = self.host.state.get("arr") or {}, wide * high, w.get("type")
        if not s.get("connected"):
            return keyart.away("film")
        what = w.get("what") or ""

        def items(name):
            return [i for i in self.host.state.get(f"arr_{name}") or [] if what in ("", i["app"])]

        def count(name):
            return sum(a[name] for app_id, a in s["apps"].items() if what in ("", app_id))

        if kind in ("arr.upcoming", "arr.recent"):
            faces = []
            for i in items(kind[4:])[:keys]:
                src = self._deck_poster(i)
                faces.append({"t": "cover", "src": src, "icon": "film"} if src else {**(keyart.say(i["title"], 1) or [{"t": "icon"}])[0], "icon": "film"})
            return {"faces": faces} if faces else keyart.away("calendar" if kind == "arr.upcoming" else "film")
        if kind == "arr.health":
            n = s["warnings"]
            return {"faces": [keyart.big(str(n), icon="alert") if n else {"t": "icon", "icon": "check"}]}
        found, n = items(kind[4:]), count(kind[4:])
        faces = [keyart.big(str(n), icon="download" if kind == "arr.queue" else "search")]
        for i in found[:keys - 1]:
            if kind == "arr.queue":
                faces.append({"t": "ring", "ratio": i["progress"], "text": f"{round(i['progress'] * 100)}%", "foot": i["title"], "alert": i["state"] == "stuck"})
            else:
                faces += keyart.say(i["title"], 1)
        return {"faces": faces}

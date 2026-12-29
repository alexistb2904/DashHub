"""Jellyfin: what plays on a Jellyfin server, what to continue and what was added last.

DashHub asks the server for its sessions, and for one chosen user's Continue watching and Latest additions. Posters go
through the poster route, so the screens never get the server's address or the API key.
"""

import asyncio
import ipaddress
import re
import time
from urllib.parse import quote, urlsplit

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, button, field, preset, read_capped

LOCAL = {"127.0.0.1", "::1"}
BAD = (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, TypeError, AttributeError, LookupError)
TICKS = 10_000_000  # Jellyfin counts time in ticks of 100 ns
LISTS_EVERY = 60  # seconds between two reads of Continue watching and Latest additions
MAX_ITEMS = 16
MAX_POSTER = 2 << 20
POSTER_TYPES = ("image/jpeg", "image/png", "image/webp")
COMMANDS = {"play_pause": "PlayPause", "pause": "Pause", "unpause": "Unpause", "next": "NextTrack", "previous": "PreviousTrack",
            "stop": "Stop"}
COMMAND_CHOICES = [["play_pause", "jellyfin.play_or_pause"], ["next", "jellyfin.next"], ["previous", "jellyfin.previous"],
                   ["stop", "jellyfin.stop"]]
SESSION = field("session", "jellyfin.player", kind="remote", url="/p/jellyfin/sessions", custom=True, help="jellyfin.player_help")
HIDE_FROM_VIEW = ("user", "device", "client")


class JellyfinError(Exception):
    """A failure as a kind, never as a text: an aiohttp message can hold the address."""

    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind


def server_url(text):
    """The server address as a base without a trailing slash, or "" when the API key must not be sent there."""
    text = str(text or "").strip().rstrip("/")
    try:
        parts = urlsplit(text)
    except ValueError:
        return ""
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.query or parts.fragment:
        return ""
    if parts.scheme == "http":
        # over http the key can be read on the way: refuse a public address typed as a number
        try:
            ip = ipaddress.ip_address(parts.hostname)
        except ValueError:
            return text
        if not (ip.is_private or ip.is_loopback or ip.is_link_local):
            return ""
    return text


def clean_id(value):
    text = str(value or "").strip().lower().replace("-", "")
    return text if re.fullmatch(r"[0-9a-f]{32}", text) else None


def clean(text, limit=200):
    text = "".join(c for c in str(text or "") if c.isprintable()).strip()
    return text[:limit].rstrip() or None


def number(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def tag_ok(tag):
    return isinstance(tag, str) and 0 < len(tag) <= 64 and tag.isalnum()


def shape(node, overview=False):
    if not isinstance(node, dict) or not (item_id := clean_id(node.get("Id"))):
        return None
    kind = node.get("Type") or ""
    name = clean(node.get("Name"))
    series = clean(node.get("SeriesName"))
    poster = tag = None
    images = node.get("ImageTags") if isinstance(node.get("ImageTags"), dict) else {}
    for pid, ptag in ((node.get("SeriesId"), node.get("SeriesPrimaryImageTag")), (node.get("Id"), images.get("Primary")),
                      (node.get("AlbumId"), node.get("AlbumPrimaryImageTag"))):
        if clean_id(pid) and tag_ok(ptag):
            poster, tag = clean_id(pid), ptag
            break
    user = node.get("UserData") if isinstance(node.get("UserData"), dict) else {}
    played = user.get("PlayedPercentage")
    ticks = node.get("RunTimeTicks")
    out = {
        "id": item_id, "kind": kind.lower(), "title": series or name or "?", "name": name if series else None,
        "season": number(node.get("ParentIndexNumber")) if series else None, "episode": number(node.get("IndexNumber")) if series else None,
        "year": number(node.get("ProductionYear")), "poster": poster, "tag": tag,
        "progress": round(min(float(played), 100) / 100, 3) if isinstance(played, (int, float)) and played > 0 else None,
        "minutes": round(ticks / TICKS / 60) if isinstance(ticks, int) and ticks > 0 else None,
    }
    if kind == "Audio":
        out["name"] = clean(node.get("AlbumArtist")) or clean(", ".join(a for a in node.get("Artists") or [] if isinstance(a, str)))
    if overview:
        out["overview"] = clean(node.get("Overview"), 600)
    return out


def session_of(node, at):
    item = shape(node.get("NowPlayingItem"))
    sid = clean(node.get("Id"), 100)
    if not item or not sid:
        return None
    play = node.get("PlayState") if isinstance(node.get("PlayState"), dict) else {}
    ticks = (node.get("NowPlayingItem") or {}).get("RunTimeTicks")
    dur = ticks / TICKS if isinstance(ticks, int) and ticks > 0 else None
    pos = play.get("PositionTicks")
    pos = pos / TICKS if isinstance(pos, int) and pos >= 0 else None
    return {
        "id": sid, "user": clean(node.get("UserName"), 60), "device": clean(node.get("DeviceName"), 60), "client": clean(node.get("Client"), 60),
        "item": item, "paused": bool(play.get("IsPaused")), "pos": round(pos, 1) if pos is not None else None,
        "dur": round(dur, 1) if dur else None, "at": at, "control": bool(node.get("SupportsRemoteControl")),
        "progress": round(min(pos / dur, 1), 3) if pos is not None and dur else None,
    }


class Jellyfin(Plugin):
    id = "jellyfin"
    scope = "network"
    name = "jellyfin.name"
    description = "jellyfin.description"
    icon = "jellyfin"
    opt_in = True
    setup_help = "jellyfin.api_key_help"
    on_demand = True
    interval = 10
    settings = [
        field("url", "jellyfin.address", setup=True, default="http://localhost:8096", help="jellyfin.address_help"),
        field("key", "jellyfin.api_key", kind="secret", required=True, help="jellyfin.api_key_help"),
        field("user", "jellyfin.user", kind="remote", url="/p/jellyfin/users", custom=True, setup=True, help="jellyfin.user_help"),
        field("notify", "jellyfin.banner_when_playback_starts", kind="bool", default=False, help="jellyfin.banner_help"),
    ]
    widgets = [
        dict(type="jellyfin.now", may=["jellyfin.command"], label="jellyfin.playing_on_jellyfin", icon="film", w=6, h=3, fields=[
            field("controls", "jellyfin.show_controls", kind="bool", default=True),
            field("poster", "jellyfin.show_the_poster", kind="bool", default=True),
        ]),
        dict(type="jellyfin.shelf", may=["jellyfin.play_item"], label="jellyfin.continue_watching", icon="film", w=8, h=4, fields=[
            field("list", "jellyfin.list", kind="select", default="resume", choices=[
                ["resume", "jellyfin.continue_watching"], ["latest", "jellyfin.latest_additions"]]),
            field("titles", "jellyfin.show_titles", kind="bool", default=True),
        ]),
    ]
    stream_deck_support = {"jellyfin.now": "keys", "jellyfin.shelf": "keys"}
    presets = [
        preset("jellyfin.latest_additions", "film", "jellyfin.shelf", w=8, h=4, list="latest"),
        button("jellyfin.next_on_jellyfin", "next", "jellyfin.command", command="next", session=""),
        preset("jellyfin.streams", "film", "value", text="{jellyfin.count}", label="jellyfin.streams", icon="film"),
    ]

    async def start(self):
        self.problem = "setup"
        self.sessions = []
        self.devices = []
        self.shelf = {"resume": [], "latest": []}
        self.lists_at = 0.0
        self.user_id = None
        self.user_problem = None
        self.new_paths = False
        self.seen = None
        self.posters = {}
        self.cache = {}
        self._publish()

    def wanted(self):
        return bool(self.config.get("notify"))

    async def configure(self):
        self.lists_at = 0.0
        self.user_id = None
        self.seen = None
        self.cache.clear()

    def status(self):
        if self.problem == "ready":
            return self.t({"none": "jellyfin.pick_a_user", "unknown": "jellyfin.user_not_found"}[self.user_problem]) if self.user_problem else None
        return self.t({
            "setup": "jellyfin.enter_the_address_and_key", "address": "jellyfin.check_the_address", "insecure": "jellyfin.use_https",
            "auth": "jellyfin.key_refused", "redirect": "jellyfin.server_redirects", "off": "jellyfin.isnt_answering",
            "not_jellyfin": "jellyfin.not_a_jellyfin_server", "server": "jellyfin.server_error",
        }.get(self.problem, "jellyfin.isnt_answering"))

    def redact(self, key, value):
        # view-only screens see what plays, not who watches it or on which device
        if key == "jellyfin" and isinstance(value, dict):
            return {**value, "devices": [], "sessions": [{k: v for k, v in s.items() if k not in HIDE_FROM_VIEW} for s in value.get("sessions", [])]}
        return value

    def _base(self):
        text = str(self.config.get("url") or "").strip()
        base = server_url(text)
        if not base:
            raise JellyfinError("insecure" if text.startswith("http://") and urlsplit(text).hostname else "address" if text else "setup")
        key = str(self.config.get("key") or "").strip()
        if not key:
            raise JellyfinError("setup")
        if not key.isalnum() or len(key) > 128:
            raise JellyfinError("auth")
        return base, key

    async def _call(self, method, path, params=None, raw=False):
        base, key = self._base()
        headers = {"Authorization": f'MediaBrowser Client="DashHub", Device="DashHub", DeviceId="dashhub", Version="1", Token="{key}"',
                   "Accept": "image/*" if raw else "application/json"}
        try:
            # never follow a redirect: it could carry the key to another server
            async with self.http.request(method, base + path, params=params, headers=headers, allow_redirects=False) as r:
                if r.status in (401, 403):
                    raise JellyfinError("auth")
                if r.status in (400, 404):
                    raise JellyfinError("missing")
                if 300 <= r.status < 400:
                    raise JellyfinError("redirect")
                if r.status >= 400:
                    raise JellyfinError("server")
                if raw:
                    kind = r.headers.get("Content-Type", "").split(";")[0].strip().lower()
                    if kind not in POSTER_TYPES or (r.content_length or 0) > MAX_POSTER:
                        raise JellyfinError("server")
                    body = await read_capped(r, MAX_POSTER)
                    if len(body) > MAX_POSTER:
                        raise JellyfinError("server")
                    return body, kind
                if r.status == 204 or method != "GET":
                    return None
                try:
                    return await r.json(content_type=None)
                except ValueError:
                    raise JellyfinError("not_jellyfin") from None
        except JellyfinError:
            raise
        except BAD:
            raise JellyfinError("off") from None

    async def _users(self):
        users = await self._call("GET", "/Users")
        if not isinstance(users, list):
            raise JellyfinError("not_jellyfin")
        return [(uid, name) for u in users if isinstance(u, dict) and (uid := clean_id(u.get("Id"))) and (name := clean(u.get("Name"), 100))]

    async def _user(self):
        chosen = str(self.config.get("user") or "").strip()
        if not chosen:
            self.user_problem = "none"
            return None
        if self.user_id is None:
            uid = clean_id(chosen)
            if uid is None:
                uid = next((u for u, name in await self._users() if name.casefold() == chosen.casefold()), None)
            self.user_id = uid
        self.user_problem = None if self.user_id else "unknown"
        return self.user_id

    async def _list(self, which, uid):
        common = {"Limit": MAX_ITEMS, "Fields": "Overview", "EnableImageTypes": "Primary", "EnableUserData": "true"}
        if which == "resume":
            old, new, params = f"/Users/{uid}/Items/Resume", "/UserItems/Resume", {**common, "MediaTypes": "Video"}
        else:
            old, new, params = f"/Users/{uid}/Items/Latest", "/Items/Latest", {**common, "IncludeItemTypes": "Movie,Episode,Series"}
        # Jellyfin 10.9 moved these under /UserItems and /Items; the older paths still answer on most servers
        try:
            found = await self._call("GET", new if self.new_paths else old, {**params, "userId": uid} if self.new_paths else params)
        except JellyfinError as e:
            if e.kind != "missing" or self.new_paths:
                raise
            found = await self._call("GET", new, {**params, "userId": uid})
            self.new_paths = True
        nodes = found.get("Items") if isinstance(found, dict) else found
        if not isinstance(nodes, list):
            raise JellyfinError("not_jellyfin")
        return [i for n in nodes if (i := shape(n, overview=True))][:MAX_ITEMS]

    async def poll(self):
        try:
            found = await self._call("GET", "/Sessions", {"ActiveWithinSeconds": 960})
            if not isinstance(found, list):
                raise JellyfinError("not_jellyfin")
            self._sessions(found)
            if time.monotonic() - self.lists_at >= LISTS_EVERY or not self.lists_at:
                try:
                    uid = await self._user()
                    self.shelf = {"resume": await self._list("resume", uid), "latest": await self._list("latest", uid)} if uid else \
                        {"resume": [], "latest": []}
                except JellyfinError as e:
                    if e.kind != "missing":
                        raise
                    self.user_problem, self.user_id, self.shelf = "unknown", None, {"resume": [], "latest": []}
                self.lists_at = time.monotonic()
            self.problem = "ready"
        except JellyfinError as e:
            self.problem = "not_jellyfin" if e.kind == "missing" else e.kind
            self.sessions, self.devices = [], []
            self.lists_at = 0.0
        self._publish()

    def _sessions(self, nodes):
        now = round(time.time(), 1)
        old = {s["id"]: s for s in self.sessions}
        sessions, devices, seen = [], [], set()
        for node in nodes:
            if not isinstance(node, dict):
                continue
            s = session_of(node, now)
            if s:
                before = old.get(s["id"])
                # keep the last position while the new one matches what the screens already compute, so nothing is resent
                if before and before["item"]["id"] == s["item"]["id"] and before["paused"] == s["paused"] and s["pos"] is not None \
                        and before["pos"] is not None:
                    guess = before["pos"] + (0 if s["paused"] else now - before["at"])
                    if abs(guess - s["pos"]) < 3:
                        s.update(pos=before["pos"], at=before["at"])
                sessions.append(s)
            device = clean(node.get("DeviceId"), 200)
            if node.get("SupportsRemoteControl") and device and device not in seen and clean(node.get("Id"), 100):
                seen.add(device)
                devices.append({"id": clean(node.get("Id"), 100), "name": clean(node.get("DeviceName"), 60) or clean(node.get("Client"), 60) or "?",
                                "device": device})
        sessions.sort(key=lambda s: (s["paused"], s["user"] or ""))
        self._announce(sessions)
        self.sessions, self.devices = sessions[:8], devices[:12]

    def _announce(self, sessions):
        # a banner for what starts playing, not for a pause that ends nor for what played before DashHub looked
        current = {(s["id"], s["item"]["id"]) for s in sessions}
        if self.seen is not None and self.config.get("notify"):
            for s in sessions:
                if not s["paused"] and (s["id"], s["item"]["id"]) not in self.seen:
                    self.notify(self.t("jellyfin.someone_is_watching", user=s["user"] or "?", title=self._title(s["item"])), s["device"] or "")
        self.seen = current

    def _title(self, item):
        if item.get("season") is not None and item.get("episode") is not None:
            return self.t("jellyfin.title_episode", title=item["title"], season=item["season"], episode=item["episode"])
        return item["title"]

    def _publish(self):
        first = self.sessions[0] if self.sessions else None
        self.posters = {i["poster"]: i["tag"] for i in [*(s["item"] for s in self.sessions), *self.shelf["resume"], *self.shelf["latest"]]
                        if i.get("poster")}
        self.publish({
            "connected": self.problem == "ready", "problem": "" if self.problem == "ready" else self.problem,
            "playing": any(not s["paused"] for s in self.sessions), "count": len(self.sessions),
            "title": self._title(first["item"]) if first else "", "sessions": self.sessions,
            "devices": [{"id": d["id"], "name": d["name"]} for d in self.devices],
            "resume_count": len(self.shelf["resume"]), "latest_count": len(self.shelf["latest"]), "user_problem": self.user_problem or "",
        })
        self.publish(self.shelf, part="shelf")

    def routes(self):
        return [("GET", "users", self._users_route), ("GET", "sessions", self._sessions_route), ("GET", "poster", self._poster)]

    async def _users_route(self, req):
        # the editor only: the list names every account on the server
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        try:
            users = await self._users()
        except JellyfinError:
            return web.json_response([])
        return web.json_response([{"value": uid, "label": name, "icon": "user"} for uid, name in users])

    async def _sessions_route(self, req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        out = [{"value": "", "label": self.t("jellyfin.whatever_plays")}]
        return web.json_response(out + [{"value": d["device"], "label": d["name"], "icon": "tv"} for d in self.devices])

    async def _poster(self, req):
        pid = clean_id(req.query.get("id"))
        # only a poster the last read gave out: the route can't be used to browse the server
        if not pid or pid not in self.posters:
            raise web.HTTPNotFound()
        try:
            height = max(60, min(900, int(req.query.get("h") or 360)))
        except ValueError:
            height = 360
        height = (height + 119) // 120 * 120  # a few sizes only, so the cache works
        tag = self.posters[pid]
        key = (pid, tag, height)
        if key not in self.cache:
            try:
                body = await self._call("GET", f"/Items/{quote(pid)}/Images/Primary", {"maxHeight": height, "quality": 85, "tag": tag}, raw=True)
            except JellyfinError:
                raise web.HTTPNotFound() from None
            self.cache = {k: v for k, v in self.cache.items() if self.posters.get(k[0]) == k[1]}
            if len(self.cache) >= 96:
                self.cache.pop(next(iter(self.cache)))
            self.cache[key] = body
        body, kind = self.cache[key]
        return web.Response(body=body, content_type=kind, headers={"Cache-Control": "private, max-age=86400"})

    def _session_for(self, session):
        session = str(session or "").strip()
        if not session:
            chosen = next((s for s in self.sessions if s["control"] and not s["paused"]), None) or \
                next((s for s in self.sessions if s["control"]), None)
            if not chosen:
                raise RuntimeError(self.t("jellyfin.nothing_to_control"))
            return chosen["id"]
        for d in self.devices:
            if session in (d["device"], d["id"]):
                return d["id"]
        if any(s["id"] == session for s in self.sessions):
            return session
        raise RuntimeError(self.t("jellyfin.player_not_found"))

    def _fail(self, e):
        return RuntimeError(self.t({"auth": "jellyfin.key_refused", "off": "jellyfin.isnt_answering", "setup": "jellyfin.enter_the_address_and_key"}
                                   .get(e.kind, "jellyfin.the_server_refused")))

    @action("command", "jellyfin.control_playback", icon="play", icon_on="pause", active="jellyfin.playing", short="jellyfin.play_or_pause_jellyfin", fields=[
        field("command", "jellyfin.what_to_do", kind="select", default="play_pause", choices=COMMAND_CHOICES),
        SESSION,
    ])
    async def command(self, command="play_pause", session=""):
        if command not in COMMANDS:
            raise RuntimeError(self.t("jellyfin.the_server_refused"))
        sid = self._session_for(session)
        try:
            await self._call("POST", f"/Sessions/{quote(sid, safe='')}/Playing/{COMMANDS[command]}")
        except JellyfinError as e:
            raise self._fail(e) from None
        if command in ("play_pause", "pause", "unpause"):
            for s in self.sessions:
                if s["id"] == sid:
                    s["paused"] = {"pause": True, "unpause": False}.get(command, not s["paused"])
            self._publish()
        self.refresh()

    @action("play_item", "jellyfin.play_on_a_player", icon="play", hidden=True, fields=[
        field("item", "jellyfin.item"),
        SESSION,
    ])
    async def play_item(self, item="", session=""):
        item_id = clean_id(item)
        known = {i["id"] for i in self.shelf["resume"] + self.shelf["latest"]}
        if not item_id or item_id not in known:
            raise RuntimeError(self.t("jellyfin.item_not_found"))
        sid = self._session_for(session) if session else (self.devices[0]["id"] if self.devices else None)
        if not sid:
            raise RuntimeError(self.t("jellyfin.nothing_to_control"))
        try:
            await self._call("POST", f"/Sessions/{quote(sid, safe='')}/Playing", {"playCommand": "PlayNow", "itemIds": item_id})
        except JellyfinError as e:
            raise self._fail(e) from None
        self.refresh()

    def _deck_poster(self, item):
        # Through the poster route, like the screens: the server's address and key stay in this extension.
        return keyart.image(f"http://127.0.0.1:{self.host.settings['port']}/p/jellyfin/poster?id={item['poster']}&tag={item['tag']}&h=240"
                            if item.get("poster") else None)

    def stream_deck(self, w, wide, high):
        j = self.host.state.get("jellyfin") or {}
        if not j.get("connected"):
            return keyart.away("film")
        if w.get("type") == "jellyfin.shelf":
            return self._deck_shelf(j, w, wide * high)
        s = next(iter(j.get("sessions") or []), None)
        if not s:
            return keyart.away("film")
        item, keys = s["item"], wide * high

        def key(icon, command):
            return {"t": "icon", "icon": icon, "off": not s.get("control"),
                    "do": [{"do": "jellyfin.command", "command": command, "session": s["id"]}] if s.get("control") else None}

        toggle, back, on = key("play" if s.get("paused") else "pause", "play_pause"), key("prev", "previous"), key("next", "next")
        cover = {"t": "cover", "src": self._deck_poster(item), "icon": "film", "do": toggle["do"]}
        both = {**cover, "over": toggle["icon"]}
        code = self.t("jellyfin.season_episode", season=item["season"], episode=item["episode"]) \
            if item.get("season") is not None and item.get("episode") is not None else ""
        sub = " ".join(str(x) for x in (code, item.get("name") or ("" if code else item.get("year") or "")) if x)

        def names(room):
            return (keyart.say(item.get("title") or "", max(room - 1, 1)) + [{**f, "off": True} for f in keyart.say(sub, 1)])[:max(room, 0)]

        if w.get("dial"):
            return {"faces": [both] + names(1)}
        if 1 in (wide, high):
            line = [[both], [both, on], [back, both, on]][keys - 1] if keys < 4 else [cover, back, toggle, on] + names(keys - 4)
            return {"faces": [{**face, "at": [i, 0] if high == 1 else [0, i]} for i, face in enumerate(line)]}
        dur = keyart.number(s.get("dur"))
        spent = min(max(keyart.number(s.get("pos")) + (0 if s.get("paused") else time.time() - keyart.number(s.get("at"))), 0), dur)
        clock = [keyart.big(keyart.span(spent), foot=keyart.span(dur), bar=keyart.part(spent / dur))] if dur and s.get("pos") is not None else []
        low = ([toggle, on] if wide == 2 else [back, toggle, on] + clock)[:wide]
        return {"faces": [{**face, "at": [i, 0]} for i, face in enumerate([cover] + names(wide - 1))]
                + [{**face, "at": [i, high - 1]} for i, face in enumerate(low)]}

    def _deck_shelf(self, j, w, keys):
        items = (self.host.state.get("jellyfin_shelf") or {}).get("latest" if w.get("list") == "latest" else "resume") or []
        if j.get("user_problem") or not items:
            return keyart.away("user" if j.get("user_problem") else "film")
        devices, faces = j.get("devices") or [], []
        for i in items[:keys]:
            src = self._deck_poster(i)
            face = {"t": "cover", "src": src, "icon": "film"} if src else {**keyart.say(i.get("title") or "?", 1)[0], "icon": "film"}
            faces.append({**face, "do": [{"do": "jellyfin.play_item", "item": i["id"], "session": devices[0]["id"]}] if len(devices) == 1 else None})
        return {"faces": faces}

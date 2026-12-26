import asyncio
import datetime as dt
import functools
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path


class DesktopError(Exception):
    pass


class Unsupported(DesktopError):
    pass


COMMANDS = {"status", "me", "now-playing", "devices", "queue", "search", "lookup", "library", "playlist", "history",
            "play", "pause", "next", "previous", "seek", "shuffle", "repeat", "volume", "speed", "open", "navigate", "jam", "taste"}
FIELDS = "duration,release_date,genres,followers"
SONG_FIELDS = "release_date,total_plays,bpm,key,mode,camelot_key,formats,content_ratings"
ARTIST_FIELDS = "monthly_listeners,followers,is_verified,genres"
REPEAT = {0: "off", 1: "track", 2: "context"}
BIGGER = {"ab67616d00004851": ("ab67616d00001e02", "ab67616d0000b273"), "ab67616d00001e02": ("ab67616d00001e02", "ab67616d0000b273"),
          "ab6761610000f178": ("ab67616100005174", "ab6761610000e5eb")}
ID = re.compile(r"[A-Za-z0-9]{22}")
PLAYLIST_URI = re.compile(r"spotify:playlist:[A-Za-z0-9]{22}")


NAMES = ("spotify_cli", "spotify_cli.exe")


def chosen(custom):
    path = Path(str(custom or "").strip().strip('"'))
    return path if str(custom or "").strip() and path.name.lower() in NAMES and path.is_absolute() and path.is_file() else None


def executable(custom=None):
    return chosen(custom) or detect()


def detect():
    if sys.platform == "darwin":
        bundle = Path("Spotify.app/Contents/MacOS/spotify_cli")
        candidates = [Path("/Applications") / bundle, Path.home() / "Applications" / bundle]
    elif sys.platform == "win32":
        candidates = [Path(os.environ[key]) / sub / "spotify_cli.exe"
                      for key, sub in (("APPDATA", "Spotify"), ("LOCALAPPDATA", "Spotify"), ("LOCALAPPDATA", "Microsoft/WindowsApps"))
                      if os.environ.get(key)]
    else:
        candidates = []
    found = next((p for p in candidates if p.is_absolute() and p.is_file()), None)
    return found or on_path(time.monotonic() // 60)


# The minute only makes the answer expire: a search of a long PATH takes 50 ms and every status asks for it.
@functools.lru_cache(maxsize=1)
def on_path(minute):
    found = shutil.which("spotify_cli")
    return Path(found) if found else None


async def run(path, *args, timeout=10):
    if args[0] not in COMMANDS:
        raise DesktopError(args[0])
    try:
        process = await asyncio.create_subprocess_exec(
            str(path), *args, "--format", "json",
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            **({"creationflags": 0x08000000} if sys.platform == "win32" else {}),
        )
    except (OSError, ValueError):
        raise DesktopError("spotify_cli") from None
    try:
        out, err = await asyncio.wait_for(process.communicate(), timeout)
    except BaseException:
        if process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
        await process.wait()
        raise
    text = out.decode("utf-8", "replace").strip()
    try:
        value = json.loads(text) if text else {}
    except ValueError:
        value = {"text": text}
    # lookup answers what it found and exits 1 when one of the URIs is unknown
    if process.returncode and not (args[0] == "lookup" and isinstance(value, dict) and "entities" in value):
        said = (err.decode("utf-8", "replace").strip() or text).splitlines()
        raise DesktopError((said[-1] if said else args[0])[:200])
    if not isinstance(value, dict):
        raise DesktopError(args[0])
    return value


def images(url):
    if not isinstance(url, str) or not url:
        return []
    if url.startswith("spotify:image:"):
        url = "https://i.scdn.co/image/" + url[len("spotify:image:"):]
    for small, (mid, big) in BIGGER.items():
        if url.startswith("https://i.scdn.co/image/" + small):
            return [{"url": url.replace(small, big), "width": 640}, {"url": url.replace(small, mid), "width": 300}]
    return [{"url": url, "width": 300}]


def kind(uri):
    return uri.split(":")[1] if uri.count(":") == 2 else "collection"


def people(listed):
    out = []
    for p in listed or []:
        if isinstance(p, dict) and p.get("name"):
            out.append({"name": p["name"], **({"uri": p["uri"]} if p.get("uri") else {})})
        elif isinstance(p, str) and p:
            out.append({"name": p})
    return out


def basic(row):
    uri = row["uri"]
    o = {"uri": uri, "type": kind(uri), "name": row.get("name") or "", "images": images(row.get("image"))}
    artists = row.get("artists")
    if isinstance(row.get("artist"), str):
        artists = [a.strip() for a in row["artist"].split(",")]
    o["artists"] = people(artists)
    if o["type"] == "track":
        o["album"] = {"name": row["album"] if isinstance(row.get("album"), str) else None, "images": o["images"]}
    if o["type"] == "episode" and row.get("show_name"):
        o["show"] = {"name": row["show_name"], "uri": row.get("show_uri"), "images": o["images"]}
    if o["type"] == "playlist" and row.get("author"):
        o["owner"] = {"display_name": row["author"]}
    return o


def shape(e):
    uri = e["uri"]
    meta = {m.get("field"): m.get("value") for m in e.get("metadata") or [] if isinstance(m, dict)}
    number = lambda key: int(meta[key]) if str(meta.get(key, "")).isdigit() else None  # noqa: E731
    parent, who = e.get("parent") if isinstance(e.get("parent"), dict) else {}, people(e.get("contributors"))
    o = {"uri": uri, "type": kind(uri), "name": e.get("name") or "", "images": images(e.get("image_url"))}
    if o["type"] in ("track", "episode"):
        o["duration_ms"] = number("duration") or 0
        o["artists"] = who if o["type"] == "track" else []
        o["album" if o["type"] == "track" else "show"] = {"name": parent.get("name"), "uri": parent.get("uri"), "images": o["images"]}
    elif o["type"] == "album":
        o["artists"], o["release_date"] = who, meta.get("release_date") or ""
    elif o["type"] == "artist":
        o["followers"] = {"total": number("followers")}
        o["genres"] = [g.strip() for g in str(meta.get("genres") or "").split(",") if g.strip()]
    elif o["type"] == "playlist":
        owner = who[0] if who else {}
        o["owner"] = {"id": (owner.get("uri") or "").rsplit(":", 1)[-1] or None, "display_name": owner.get("name")}
        o["description"] = e.get("description") or ""
    elif o["type"] == "show":
        o["publisher"] = ", ".join(p["name"] for p in who)
    elif o["type"] == "audiobook":
        o["authors"] = who
    return o


def page(items, offset, limit, total=None, more=None):
    more = more if more is not None else total is not None and offset + len(items) < total
    return {"items": items, "total": total, "next": str(offset + limit) if more else None}


def number(params, key, default):
    value = str(params.get(key, ""))
    return int(value) if value.isdigit() else default


class Desktop:
    def __init__(self, media=lambda: None, custom=lambda: None):
        self.media, self.custom = media, custom
        self.known, self.facts_seen = {}, {}
        self.me = None
        self.manager = None
        self.gate = asyncio.Semaphore(4)

    async def cli(self, *args, timeout=10):
        path = executable(self.custom())
        if path is None:
            raise DesktopError("spotify_cli")
        async with self.gate:
            try:
                return await run(path, *args, timeout=timeout)
            except asyncio.TimeoutError:
                raise DesktopError(args[0]) from None

    async def lookup(self, uris):
        missing = [u for u in dict.fromkeys(uris) if u and u not in self.known and kind(u) != "collection"]
        for i in range(0, len(missing), 50):
            found = await self.cli("lookup", *missing[i:i + 50], "--fields", FIELDS)
            for e in found.get("entities") or []:
                if isinstance(e, dict) and e.get("uri") and e.get("name"):
                    self.known[e["uri"]] = shape(e)
        while len(self.known) > 3000:
            self.known.pop(next(iter(self.known)))
        return {u: self.known[u] for u in uris if u in self.known}

    async def rows(self, rows):
        rows = [r for r in rows if isinstance(r, dict) and isinstance(r.get("uri"), str) and r["uri"].startswith("spotify:")]
        known = await self.lookup([r["uri"] for r in rows])
        return [{**basic(r), **{k: v for k, v in known.get(r["uri"], {}).items() if v}, **queued(r)} for r in rows]

    async def user(self):
        if self.me is None:
            me = await self.cli("me")
            self.me = {"id": me.get("username"), "display_name": me.get("display_name"), "product": me.get("product"),
                       "country": me.get("country")}
        return self.me

    async def devices(self):
        listed = (await self.cli("devices", "list")).get("devices") or []
        return [{"id": d.get("device_id"), "name": d.get("name") or "", "type": str(d.get("device_type") or "").replace("_", ""),
                 "is_active": bool(d.get("is_active")), "is_self": bool(d.get("is_self")), "volume_percent": d.get("volume"), "is_restricted": False,
                 "supports_volume": not (d.get("capabilities") or {}).get("disable_volume")}
                for d in listed if isinstance(d, dict) and d.get("device_id")]

    async def live(self):
        """Position, shuffle and repeat of the Spotify app, which the CLI does not give."""
        if sys.platform == "win32":
            try:
                from winsdk.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager

                if self.manager is None:
                    self.manager = await Manager.request_async()
                s = next((s for s in self.manager.get_sessions() if "spotify" in s.source_app_user_model_id.lower()), None)
                if s is None:
                    return None
                p, t, info = await s.try_get_media_properties_async(), s.get_timeline_properties(), s.get_playback_info()
                pos = t.position.total_seconds()
                if info.playback_status == 4:
                    pos += (dt.datetime.now(dt.timezone.utc) - t.last_updated_time).total_seconds()
                repeat = info.auto_repeat_mode
                return {"title": p.title, "pos": pos, "shuffle": info.is_shuffle_active,
                        "repeat": REPEAT.get(int(repeat)) if repeat is not None else None}
            except (ImportError, OSError, RuntimeError):
                self.manager = None
                return None
        m = self.media() or {}
        if m.get("has") and "spotify" in str(m.get("app") or "").lower():
            moved = dt.datetime.now().timestamp() - m["at"] if m.get("playing") and m.get("at") else 0
            return {"title": m.get("title"), "pos": (m.get("pos") or 0) + moved, "shuffle": None, "repeat": None}
        return None

    async def player(self):
        now, devices, live = await asyncio.gather(self.cli("now-playing"), self.devices(), self.live())
        current = now.get("currently_playing") if isinstance(now.get("currently_playing"), dict) else {}
        uri = current.get("uri")
        # After a while paused no device is active, yet the CLI still sets this PC's volume: its level must not read as unknown
        device = next((d for d in devices if d["is_active"]), None) or next((d for d in devices if d["is_self"]), {})
        if not isinstance(uri, str) or not uri.startswith("spotify:"):
            # no song loaded, yet the volume still works and its slider needs the level
            return {"is_playing": False, "device": device} if device else None
        title, _, artist = str(current.get("description") or "").partition(" — ")
        item = (await self.lookup([uri])).get(uri) or basic({"uri": uri, "name": title, "artist": artist})
        same = live and str(live.get("title") or "").casefold() == item["name"].casefold()
        return {
            "is_playing": current.get("is_playing") is True,
            "item": item,
            "progress_ms": round(max(0, live["pos"]) * 1000) if same else None,
            "shuffle_state": live.get("shuffle") if same else None,
            "repeat_state": live.get("repeat") if same else None,
            "device": device,
            "context": {"name": current["context_description"]} if current.get("context_description") else None,
            "actions": {"disallows": {}},
        }

    async def tracks(self, uri, offset, limit):
        body = await self.cli("playlist", "get", uri, "--limit", str(limit), "--offset", str(offset), timeout=20)
        return body, await self.rows(body.get("tracks") or [])

    async def get(self, path, params):
        offset, limit = number(params, "offset", 0), min(number(params, "limit", 50), 50)
        if path == "/me":
            return await self.user()
        if path == "/me/player":
            return await self.player()
        if path == "/me/player/devices":
            return {"devices": await self.devices()}
        if path == "/me/player/queue":
            body = await self.cli("queue", "list")
            upcoming = [{**r, "spot": i} for i, r in enumerate(body.get("next_tracks") or []) if isinstance(r, dict)][:30]
            found = await self.rows([body.get("currently_playing") or {}] + upcoming)
            first = found[0] if found and found[0]["uri"] == (body.get("currently_playing") or {}).get("uri") else None
            return {"currently_playing": first, "queue": found[1:] if first else found}
        if path == "/me/library/contains":
            uris = [u for u in str(params.get("uris", "")).split(",") if u]
            answer = (await self.cli("library", "contains", *uris)).get("contains") or {}
            return [bool(answer.get(u)) for u in uris]
        if path == "/search":
            return await self.search(params, offset)
        if path == "/jam":
            return await self.jam()
        if path == "/taste":
            return await self.taste()
        shelf = {"/me/playlists": "playlist", "/me/albums": "album", "/me/following": "artist", "/me/shows": "show"}.get(path)
        if shelf:
            if shelf == "artist":
                offset = number(params, "after", 0)
            body = await self.cli("library", "list", "--type", shelf, "--limit", str(limit), "--offset", str(offset))
            found = page(await self.rows(body.get("items") or []), offset, limit, body.get("total"), bool(body.get("has_more")))
            if shelf == "artist":
                return {"artists": {**found, "cursors": {"after": found["next"]}}}
            if shelf in ("album", "show"):
                found["items"] = [{shelf: o} for o in found["items"]]
            return found
        if path == "/me/tracks":
            body, found = await self.tracks(f"spotify:user:{(await self.user())['id']}:collection", offset, limit)
            return page([{"track": o} for o in found], offset, limit, body.get("track_count"))
        if path in ("/me/player/recently-played", "/me/top/tracks", "/me/top/artists"):
            body = await self.cli("history", "recent" if "recent" in path else "top", "--limit", "50")
            entries = [e for e in body.get("items") or [] if isinstance(e, dict) and str(e.get("uri", "")).startswith("spotify:track:")]
            found = await self.rows([{"uri": e["uri"]} for e in entries])
            if path == "/me/top/artists":
                artists = list(dict.fromkeys(a["uri"] for o in found for a in o.get("artists") or [] if a.get("uri")))[:50]
                return page(list((await self.lookup(artists)).values()), 0, 50, more=False)
            if "recent" in path:
                return page([{"track": o, "played_at": e.get("last_played_at")} for o, e in zip(found, entries)], 0, 50, more=False)
            return page(found, 0, 50, more=False)
        match = re.fullmatch(r"/(playlists|albums|artists|shows)/([A-Za-z0-9]{22})(/\w+)?", path)
        if match:
            uri = f"spotify:{match.group(1)[:-1]}:{match.group(2)}"
            if not match.group(3):
                head = dict((await self.lookup([uri])).get(uri) or {"uri": uri, "type": kind(uri), "name": ""})
                if match.group(1) == "playlists":
                    body = await self.cli("playlist", "get", uri, "--no-tracks")
                    head.update(collaborative=bool(body.get("collaborative")), tracks={"total": body.get("track_count")},
                                name=head["name"] or body.get("name") or "")
                    head["owner"] = {**head.get("owner", {}), "id": body.get("owner") or head.get("owner", {}).get("id")}
                return head
            if match.group(1) == "artists":
                name = ((await self.lookup([uri])).get(uri) or {}).get("name")
                found = await self.cli("search", clean(name), "--type", "album", "--limit", "20") if name else {}
                albums = [a for a in found.get("albums") or [] if isinstance(a, dict) and name in (a.get("artists") or [])]
                return page(await self.rows(albums), 0, 20, more=False)
            body, found = await self.tracks(uri, offset, limit)
            total = body.get("track_count")
            if match.group(1) == "playlists":
                return page([{"item": o} for o in found], offset, limit, total)
            return page(found, offset, limit, total)
        raise Unsupported(path)

    async def search(self, params, offset):
        q = clean(params.get("q"))
        types = [t for t in str(params.get("type", "track")).split(",") if t]
        limit = number(params, "limit", 10)
        body = await self.cli("search", q, *(("--type", types[0]) if len(types) == 1 else ()), "--limit", str(offset + limit))
        out, rows = {}, {}
        for t in types:
            listed = [r for r in body.get(t + "s") or [] if isinstance(r, dict) and r.get("uri")]
            rows[t] = listed[offset:offset + limit]
            out[t + "s"] = {"next": "more" if len(listed) > offset + limit else None}
        found = iter(await self.rows([r for t in types for r in rows[t]]))
        for t in types:
            out[t + "s"]["items"] = [next(found) for _ in rows[t]]
        return out

    async def send(self, method, path, params, body):
        if path == "/me/library":
            uris = [u for u in str(params.get("uris", "")).split(",") if u]
            return await self.cli("library", "add" if method == "PUT" else "remove", *uris)
        if path == "/me/player/play":
            device = ("--device", params["device_id"]) if params.get("device_id") else ()
            # shortcut: the CLI cannot start a list at one of its songs, so a song chosen within a list plays alone
            uri = (body.get("offset") or {}).get("uri") or body.get("context_uri") or next(iter(body.get("uris") or []), None)
            return await self.cli("play", *((uri,) if uri else ()), *device)
        if path == "/me/player":
            return await self.cli("devices", "transfer", (body.get("device_ids") or [""])[0])
        simple = {"/me/player/pause": ("pause",), "/me/player/next": ("next",), "/me/player/previous": ("previous",)}
        if path in simple:
            return await self.cli(*simple[path])
        if path == "/me/player/seek":
            if "relative_ms" in params:
                return await self.cli("seek", str(int(params["relative_ms"])), "--relative")
            return await self.cli("seek", str(int(params["position_ms"])))
        if path == "/me/player/volume":
            return await self.cli("volume", f"{int(params['volume_percent']) / 100:.2f}")
        if path == "/me/player/shuffle":
            return await self.cli("shuffle", "on" if params.get("state") == "true" else "off")
        if path == "/me/player/repeat":
            return await self.cli("repeat", str(params.get("state") or "off"))
        if path == "/me/player/queue":
            return await self.cli("queue", "add", params["uri"])
        if path == "/me/playlists":
            made = await self.cli("playlist", "create", clean(body.get("name")), *(("--public",) if body.get("public") else ()))
            uri = PLAYLIST_URI.search(json.dumps(made))
            return {"id": uri.group(0).rsplit(":", 1)[-1], "uri": uri.group(0)} if uri else {}
        match = re.fullmatch(r"/playlists/([A-Za-z0-9]{22})/items", path)
        if match:
            target = "spotify:playlist:" + match.group(1)
            if method == "POST":
                return await self.cli("playlist", "add", target, *body.get("uris") or [])
            gone = {i.get("uri") for i in body.get("items") or [] if isinstance(i, dict)}
            listed = (await self.cli("playlist", "get", target, "--limit", "10000", timeout=30)).get("tracks") or []
            spots = [str(t["position"]) for t in listed if isinstance(t, dict) and t.get("uri") in gone and isinstance(t.get("position"), int)]
            return await self.cli("playlist", "remove", target, "--positions", ",".join(spots)) if spots else {}
        raise Unsupported(path)

    async def jam(self):
        body = await self.cli("jam", "status")
        token = body.get("join_token") if isinstance(body.get("join_token"), str) and ID.fullmatch(body["join_token"]) else None
        members = [{"id": m.get("username"), "name": m.get("display_name") or m.get("username") or "", "art": m.get("image_url"),
                    "me": bool(m.get("is_current_user"))} for m in body.get("members") or [] if isinstance(m, dict)]
        return {"active": body.get("active") is True, "owner": body.get("is_session_owner") is True, "members": members,
                "queue_only": body.get("queue_only_mode") is True, "volume_control": body.get("volume_control_enabled") is True,
                "link": f"https://open.spotify.com/socialsession/{token}" if token and body.get("active") is True else None}

    async def requeue(self, uri, spot, to=None):
        upcoming = [r.get("uri") for r in (await self.cli("queue", "list")).get("next_tracks") or [] if isinstance(r, dict)]
        spot = spot if 0 <= spot < len(upcoming) and upcoming[spot] == uri else upcoming.index(uri) if uri in upcoming else None
        if spot is None:
            return False
        await self.cli("queue", *(("remove", str(spot)) if to is None else ("move", str(spot), str(to))))
        return True

    async def about(self, uri):
        if kind(uri) != "track":
            return {"track": None, "artist": None}
        song = await self.facts(uri, SONG_FIELDS)
        if not song:
            return {"track": None, "artist": None}
        meta, artist = song["meta"], next((p["uri"] for p in people(song["e"].get("contributors")) if p.get("uri")), None)
        found = await self.facts(artist, ARTIST_FIELDS) if artist else None
        whole = lambda m, key: int(m[key]) if str(m.get(key, "")).isdigit() else None  # noqa: E731
        try:
            bpm = round(float(meta.get("bpm") or 0)) or None
        except ValueError:
            bpm = None
        track = {"uri": uri, "name": song["e"].get("name") or "", "art": (images(song["e"].get("image_url")) or [{}])[0].get("url"),
                 "album": (song["e"].get("parent") or {}).get("name") if isinstance(song["e"].get("parent"), dict) else None,
                 "year": str(meta.get("release_date") or "")[:4] or None, "plays": whole(meta, "total_plays"), "bpm": bpm,
                 "key": meta.get("key") or None, "mode": meta.get("mode") if meta.get("mode") in ("major", "minor") else None,
                 "camelot": meta.get("camelot_key") or None, "lossless": "FORMAT_LOSSLESS" in str(meta.get("formats") or ""),
                 "explicit": "EXPLICIT" in str(meta.get("content_ratings") or "")}
        if not found:
            return {"track": track, "artist": None}
        a, m = found["e"], found["meta"]
        return {"track": track, "artist": {
            "uri": artist, "name": a.get("name") or "", "art": (images(a.get("image_url")) or [{}])[-1].get("url"),
            "listeners": whole(m, "monthly_listeners"), "followers": whole(m, "followers"), "verified": m.get("is_verified") == "true",
            "genres": [g.strip() for g in str(m.get("genres") or "").split(",") if g.strip()][:3],
            "bio": " ".join(str(a.get("description") or "").split())[:1500] or None}}

    async def facts(self, uri, fields):
        if uri not in self.facts_seen:
            found = (await self.cli("lookup", uri, "--fields", fields)).get("entities") or []
            e = next((x for x in found if isinstance(x, dict) and x.get("uri") == uri), None)
            self.facts_seen[uri] = e and {"e": e, "meta": {m.get("field"): m.get("value") for m in e.get("metadata") or [] if isinstance(m, dict)}}
            while len(self.facts_seen) > 200:
                self.facts_seen.pop(next(iter(self.facts_seen)))
        return self.facts_seen[uri]

    async def bpm(self, uri):
        found = await self.facts(uri, SONG_FIELDS)
        return float((found or {}).get("meta", {}).get("bpm") or 0)

    async def taste(self):
        body = await self.cli("taste")
        artists = [u for u in body.get("artist_uris") or [] if isinstance(u, str) and u.startswith("spotify:artist:")][:8]
        return {"identity": str(body.get("musical_identity") or ""), "rhythm": str(body.get("what_makes_you_distinctive") or ""),
                "artists": list((await self.lookup(artists)).values())}

    async def call(self, method, path, params=None, body=None):
        params, body = params or {}, body or {}
        return await (self.get(path, params) if method == "GET" else self.send(method, path, params, body))


def queued(row):
    return {"spot": row["spot"], "added": row.get("provider") == "queue"} if isinstance(row.get("spot"), int) else {}


def clean(text):
    # the CLI reads anything that starts with a dash as one of its options
    return " ".join(str(text or "").split()).lstrip("-") or "?"

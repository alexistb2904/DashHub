import asyncio
import base64
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import aiohttp
from aiohttp import web
from aiohttp.test_utils import make_mocked_request

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("spotify_plugin", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
spotify = importlib.util.module_from_spec(spec)
sys.modules["spotify_plugin"] = spotify
spec.loader.exec_module(spotify)

PORT = 8123
CID = "0123456789abcdef0123456789abcdef"
TRACK, ALBUM, ARTIST = "spotify:track:" + "T" * 22, "spotify:album:" + "A" * 22, "spotify:artist:" + "R" * 22
P1, P2, P3 = "spotify:playlist:" + "1" * 22, "spotify:playlist:" + "2" * 22, "spotify:playlist:" + "3" * 22
PLAYER = {
    "is_playing": True, "shuffle_state": False, "repeat_state": "off", "progress_ms": 12000,
    "device": {"id": "dev1", "name": "PC", "type": "Computer", "volume_percent": 42, "supports_volume": True},
    "context": {"type": "playlist", "uri": P1},
    "actions": {"disallows": {"skipping_prev": True}},
    "item": {"type": "track", "uri": TRACK, "name": "Song", "is_local": False, "duration_ms": 200000,
             "artists": [{"name": "A", "uri": ARTIST}, {"name": "B"}],
             "album": {"name": "Album", "uri": ALBUM, "images": [{"url": "https://i.scdn.co/big", "width": 640}, {"url": "https://i.scdn.co/small", "width": 64}]}},
}
PREMIUM = (403, {"error": {"status": 403, "message": "Player command failed: Premium required", "reason": "PREMIUM_REQUIRED"}})
NO_DEVICE = (404, {"error": {"status": 404, "message": "Player command failed: No active device found", "reason": "NO_ACTIVE_DEVICE"}})
NOT_ALLOWED = (403, {"error": {"status": 403, "message": "User not registered in the Developer Dashboard"}})
QUOTA = (429, {"error": {"status": 429, "message": "Quota exceeded", "reason": "QUOTA_EXCEEDED"}})
RATE = (429, None)


class FakeSpotify:
    def __init__(self):
        self.calls, self.grants = [], []
        self.challenge = None
        self.valid = "tok-1"
        self.refreshes = 0
        self.refresh_ok = True
        self.player = PLAYER
        self.override = None
        self.delay = 0

    async def handle(self, req):
        path = req.path
        if path == "/api/token":
            form = dict(await req.post())
            self.grants.append(form)
            if form["client_id"] != CID:
                return web.json_response({"error": "invalid_client"}, status=400)
            if form["grant_type"] == "authorization_code":
                digest = base64.urlsafe_b64encode(hashlib.sha256(form["code_verifier"].encode()).digest()).rstrip(b"=").decode()
                ok = form["code"] == "good-code" and digest == self.challenge \
                    and form["redirect_uri"] == f"http://127.0.0.1:{PORT}/p/spotify/callback"
                if not ok:
                    return web.json_response({"error": "invalid_grant"}, status=400)
                self.valid = "tok-1"
                return web.json_response({"access_token": "tok-1", "refresh_token": "ref-1", "expires_in": 3600, "scope": spotify.SCOPES})
            if not self.refresh_ok or form["refresh_token"] != "ref-1":
                return web.json_response({"error": "invalid_grant"}, status=400)
            self.refreshes += 1
            self.valid = f"tok-r{self.refreshes}"
            return web.json_response({"access_token": self.valid, "expires_in": 3600})
        if req.headers.get("Authorization") != f"Bearer {self.valid}":
            return web.json_response({"error": {"status": 401, "message": "The access token expired"}}, status=401)
        body = await req.json() if req.can_read_body else None
        self.calls.append((req.method, path.removeprefix("/v1"), dict(req.query), body))
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.override:
            status, data = self.override
            self.override = None
            if status == 429:
                return web.json_response(data, status=429, headers={"Retry-After": "7"}) if data else web.Response(status=429, headers={"Retry-After": "7"})
            return web.json_response(data, status=status)
        if path == "/v1/me" and req.method == "GET":
            return web.json_response({"id": "me"})
        if path == "/v1/me/player" and req.method == "GET":
            return web.json_response(self.player) if self.player else web.Response(status=204)
        if path == "/v1/me/library/contains":
            return web.json_response([True for _ in req.query["uris"].split(",")])
        if path == "/v1/me/playlists" and req.method == "GET":
            offset = int(req.query["offset"])
            items = [{"type": "playlist", "uri": P1, "name": "Mix", "owner": {"id": "me"}}, None] if offset == 0 else \
                [{"type": "playlist", "uri": P2, "name": "Chill", "owner": {"id": "friend"}},
                 {"type": "playlist", "uri": P3, "name": "Shared", "owner": {"id": "friend"}, "collaborative": True}]
            return web.json_response({"items": items, "next": "more" if offset == 0 else None, "total": 3})
        if path == "/v1/me/playlists" and req.method == "POST":
            return web.json_response({"id": "N" * 22, "uri": "spotify:playlist:" + "N" * 22}, status=201)
        if path == "/v1/me/player/devices":
            return web.json_response({"devices": [{"id": "dev1", "name": "PC", "type": "Computer", "is_active": True, "volume_percent": 42},
                                                  {"id": None, "name": "Hidden"}, {"id": "dev2", "name": "Phone", "type": "Smartphone"}]})
        if path == "/v1/me/player/queue":
            return web.json_response({"currently_playing": PLAYER["item"], "queue": [PLAYER["item"]] * 3})
        if path == "/v1/search":
            return web.json_response({"tracks": {"items": [PLAYER["item"]], "next": "x"}, "artists": {"items": []},
                                      "best_match": {"items": [PLAYER["item"]]}})
        if path == "/v1/me/tracks":
            return web.json_response({"items": [{"track": PLAYER["item"]}], "next": None, "total": 1})
        if path.startswith("/v1/playlists/") and req.method == "GET":
            return web.json_response({"name": "Mix"})
        if path.startswith("/v1/playlists/"):
            return web.json_response({"snapshot_id": "s"}, status=201)
        return web.Response(status=204)


class Host:
    def __init__(self):
        self.state, self.data, self.settings = {}, Path(os.environ["DASHHUB_DATA"]), {"port": PORT}
        self.published = []
        self.http = None
        self.saved = None

    def set_state(self, key, value):
        self.state[key] = value
        self.published.append(json.dumps(value))

    def kick(self, *_):
        pass

    async def set_config(self, plugin_id, values):
        self.saved = (plugin_id, values)
        self.plugin.config = values


def request(path, remote="127.0.0.1", method="GET", role=None, **headers):
    req = make_mocked_request(method, path, headers=headers).clone(remote=remote)
    if role:
        req["role"] = role
    return req


async def refused(handler, req):
    try:
        await handler(req)
    except web.HTTPForbidden:
        return True
    return False


async def redirected(handler, req):
    try:
        await handler(req)
    except web.HTTPRedirection as r:
        return r.location
    raise AssertionError("no redirect")


async def main():
    fake = FakeSpotify()
    app = web.Application()
    app.router.add_route("*", "/{tail:.*}", fake.handle)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    spotify.API, spotify.ACCOUNTS = f"http://127.0.0.1:{port}/v1", f"http://127.0.0.1:{port}"
    host = Host()
    host.http = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8))
    plugin = host.plugin = spotify.Spotify(host, HERE)
    plugin.config = {"client_id": ""}
    await plugin.start()
    state = lambda: host.state["spotify"]  # noqa: E731
    redirect = f"http://127.0.0.1:{PORT}/p/spotify/callback"

    async def tick():
        plugin.due, plugin.seen = 0, time.monotonic()
        host.set_state("spotify", await plugin.poll())

    # links and URIs

    assert spotify.spotify_uri(f"https://open.spotify.com/intl-fr/track/{'T' * 22}?si=abc") == TRACK
    assert spotify.spotify_uri(TRACK, ("album",)) is None and spotify.spotify_uri("spotify:track:short") is None
    assert spotify.spotify_uri("spotify:user:me:collection", collection=True) == "spotify:user:me:collection"
    assert spotify.spotify_uri("https://evil.example/track/" + "T" * 22) is None

    # guided setup

    await tick()
    assert "/p/spotify/setup" in plugin.status() and redirect in plugin.status()
    assert state()["connected"] is False and state()["problem"] == "setup" and state()["volume"] is None
    assert await refused(plugin.setup_page, request("/p/spotify/setup", remote="192.168.1.5"))
    page = await plugin.setup_page(request("/p/spotify/setup"))
    assert "frame-ancestors 'none'" in page.headers["Content-Security-Policy"] and redirect in page.text
    assert "developer.spotify.com/dashboard" in page.text
    assert await redirected(plugin.login, request("/p/spotify/login")) == "/p/spotify/setup"

    async def save(value, **headers):
        req = request("/p/spotify/setup", method="POST", **headers)

        async def post():
            return {"client_id": value}
        req.post = post
        return req
    assert await refused(plugin.setup_save, await save(CID, **{"Sec-Fetch-Site": "cross-site"}))
    assert await redirected(plugin.setup_save, await save("not an id")) == "/p/spotify/setup?error=client_id"
    assert host.saved is None
    assert await redirected(plugin.setup_save, await save(f"  {CID.upper()} ")) == "/p/spotify/login"
    assert host.saved == ("spotify", {"client_id": CID})

    await tick()
    assert f"http://127.0.0.1:{PORT}/p/spotify/login" in plugin.status() and redirect in plugin.status()
    assert state()["connected"] is False and not fake.calls

    # PKCE sign-in

    assert await refused(plugin.login, request("/p/spotify/login", remote="192.168.1.5"))
    url = urlsplit(await redirected(plugin.login, request("/p/spotify/login")))
    q = {k: v[0] for k, v in parse_qs(url.query).items()}
    assert f"{url.scheme}://{url.netloc}{url.path}" == spotify.ACCOUNTS + "/authorize"
    assert q["client_id"] == CID and q["response_type"] == "code" and q["redirect_uri"] == redirect
    assert q["code_challenge_method"] == "S256" and len(q["code_challenge"]) == 43 and q["state"]
    assert set(q["scope"].split()) == set(spotify.SCOPES.split())
    fake.challenge = q["code_challenge"]
    verifier = plugin.pending[q["state"]]

    resp = await plugin.callback(request("/p/spotify/callback?code=good-code&state=wrong"))
    assert resp.status == 400 and not plugin.file.exists() and not fake.grants
    assert await refused(plugin.callback, request(f"/p/spotify/callback?code=good-code&state={q['state']}", remote="10.0.0.2"))
    resp = await plugin.callback(request(f"/p/spotify/callback?code=good-code&state={q['state']}"))
    assert resp.status == 200 and "close this tab" in resp.text
    assert fake.grants[-1]["grant_type"] == "authorization_code" and fake.grants[-1]["code_verifier"] == verifier
    assert "client_secret" not in fake.grants[-1]
    saved = json.loads(plugin.file.read_text("utf-8"))
    assert saved["refresh_token"] == "ref-1" and saved["scope"] == spotify.SCOPES
    assert plugin.file.parent == host.data / "plugins"
    resp = await plugin.callback(request(f"/p/spotify/callback?code=good-code&state={q['state']}"))
    assert resp.status == 400

    # state: one contains for song, album and artist, once per song

    fake.calls.clear()
    await tick()
    contains = [c for c in fake.calls if c[1] == "/me/library/contains"]
    assert len(contains) == 1 and contains[0][2]["uris"].split(",") == [TRACK, ALBUM, ARTIST]
    s = state()
    assert s["connected"] and s["playing"] and s["track"] == "Song" and s["artist"] == "A, B" and s["album"] == "Album"
    assert s["liked"] is True and s["saved"] is True and s["following"] is True
    assert s["art"] == "https://i.scdn.co/big" and s["pos"] == 12.0 and s["dur"] == 200.0 and s["volume"] == 0.42
    assert s["device"] == "PC" and s["device_id"] == "dev1" and s["device_type"] == "computer"
    assert s["context"] == {"uri": P1, "type": "playlist", "name": "Mix"}
    assert s["can"]["prev"] is False and s["can"]["next"] is True and s["reconnect"] is False and s["problem"] is None
    assert plugin.redact("spotify", s)["device"] is None and plugin.redact("spotify", s)["track"] == "Song"
    at = s["at"]

    fake.calls.clear()
    fake.player = {**PLAYER, "progress_ms": 13000}
    await tick()
    assert state()["pos"] == 12.0 and state()["at"] == at
    assert [c[1] for c in fake.calls] == ["/me/player"]
    fake.player = {**PLAYER, "progress_ms": 90000}
    await tick()
    assert state()["pos"] == 90.0 and state()["at"] >= at
    assert "Signed in" in plugin.status() and "/p/spotify/setup" in plugin.status()

    # adaptive pace: no request between due times, quick after an action

    fake.calls.clear()
    assert await plugin.poll() is None and not fake.calls
    assert spotify.Spotify._pace(None) == 45 and spotify.Spotify._pace({"is_playing": False}) == 30
    assert spotify.Spotify._pace({**PLAYER, "progress_ms": 199000}) == 2
    assert spotify.Spotify._pace({**PLAYER, "progress_ms": 0}) == 15

    # no request while no screen shows a Spotify widget, unless an automation reads its state

    plugin.due, plugin.seen = 0, 0
    assert await plugin.poll() is None and not fake.calls
    host.deck = {"automations": [{"when": {"path": ["spotify", "playing"]}}]}
    assert await plugin.poll() is not None and fake.calls
    host.deck, plugin.seen = {}, 0
    assert await refused(plugin.seen_route, request("/p/spotify/seen", remote="192.168.1.5"))
    resp = await plugin.seen_route(request("/p/spotify/seen", remote="192.168.1.5", role="view"))
    assert resp.status == 204 and plugin.seen and plugin.due == 0

    # missing scopes ask for a new sign-in

    plugin.tokens["scope"] = "user-read-playback-state"
    assert "/p/spotify/login" in plugin.status()
    await tick()
    assert state()["reconnect"] is True
    plugin.tokens["scope"] = spotify.SCOPES

    # refresh

    fake.valid = "revoked"
    fake.calls.clear()
    await tick()
    assert state()["connected"] and fake.grants[-1]["grant_type"] == "refresh_token" and fake.refreshes == 1
    assert fake.grants[-1]["client_id"] == CID
    saved = json.loads(plugin.file.read_text("utf-8"))
    assert saved["access_token"] == "tok-r1" and saved["refresh_token"] == "ref-1" and saved["scope"] == spotify.SCOPES

    # actions

    async def hit(coro):
        fake.calls.clear()
        await coro
        return fake.calls[-1]
    assert await hit(plugin.like()) == ("DELETE", "/me/library", {"uris": TRACK}, None)
    assert plugin.saved[TRACK] is False and plugin.liked is False
    assert await hit(plugin.like("add", f"https://open.spotify.com/track/{'T' * 22}")) == ("PUT", "/me/library", {"uris": TRACK}, None)
    assert await hit(plugin.save()) == ("DELETE", "/me/library", {"uris": ALBUM}, None)
    assert await hit(plugin.follow("add")) == ("PUT", "/me/library", {"uris": ARTIST}, None)
    assert await hit(plugin.shuffle()) == ("PUT", "/me/player/shuffle", {"state": "true"}, None)
    assert await hit(plugin.shuffle("off")) == ("PUT", "/me/player/shuffle", {"state": "false"}, None)
    assert await hit(plugin.repeat()) == ("PUT", "/me/player/repeat", {"state": "context"}, None)
    assert await hit(plugin.repeat("track")) == ("PUT", "/me/player/repeat", {"state": "track"}, None)
    assert await hit(plugin.playlist(P1)) == ("PUT", "/me/player/play", {}, {"context_uri": P1})
    assert await hit(plugin.play(ALBUM)) == ("PUT", "/me/player/play", {}, {"context_uri": ALBUM})
    assert await hit(plugin.play(TRACK, P1, "dev2")) == ("PUT", "/me/player/play", {"device_id": "dev2"},
                                                         {"context_uri": P1, "offset": {"uri": TRACK}})
    assert await hit(plugin.play(TRACK)) == ("PUT", "/me/player/play", {}, {"uris": [TRACK]})
    assert await hit(plugin.liked_songs()) == ("PUT", "/me/player/play", {}, {"context_uri": "spotify:user:me:collection"})
    assert await hit(plugin.queue(TRACK)) == ("POST", "/me/player/queue", {"uri": TRACK}, None)
    assert await hit(plugin.add(P1)) == ("POST", f"/playlists/{'1' * 22}/items", {}, {"uris": [TRACK]})
    fake.calls.clear()
    await plugin.add_to([P1, P2, P1])
    assert [c[1] for c in fake.calls] == [f"/playlists/{'1' * 22}/items", f"/playlists/{'2' * 22}/items"]
    assert await hit(plugin.remove(P1)) == ("DELETE", f"/playlists/{'1' * 22}/items", {}, {"items": [{"uri": TRACK}]})
    fake.calls.clear()
    await plugin.new_playlist("  Road   trip ")
    assert fake.calls[0][:2] == ("POST", "/me/playlists") and fake.calls[0][3] == {"name": "Road trip", "public": False}
    assert fake.calls[1] == ("POST", f"/playlists/{'N' * 22}/items", {}, {"uris": [TRACK]})
    assert await hit(plugin.device("dev2")) == ("PUT", "/me/player", {}, {"device_ids": ["dev2"]})
    assert await hit(plugin.toggle()) == ("PUT", "/me/player/pause", {}, None)
    assert await hit(plugin.seek(42.5)) == ("PUT", "/me/player/seek", {"position_ms": "42500"}, None)
    assert await hit(plugin.next()) == ("POST", "/me/player/next", {}, None)
    assert await hit(plugin.prev()) == ("POST", "/me/player/previous", {}, None)
    assert await hit(plugin.volume(0.5)) == ("PUT", "/me/player/volume", {"volume_percent": "50"}, None)
    assert await hit(plugin.volume_step(10)) == ("PUT", "/me/player/volume", {"volume_percent": "52"}, None)
    assert await hit(plugin.volume_to(140)) == ("PUT", "/me/player/volume", {"volume_percent": "100"}, None)
    method, path, query, _ = await hit(plugin.skip_by(30))
    assert path == "/me/player/seek" and 119000 <= int(query["position_ms"]) <= 122000
    assert plugin.premium is True and plugin.due == 0
    for bad, words in ((plugin.playlist(""), "playlist"), (plugin.play("https://example.com"), "Spotify link"),
                       (plugin.new_playlist(" "), "name"), (plugin.add_to([]), "playlist")):
        try:
            await bad
            raise AssertionError("no error")
        except ValueError as e:
            assert words in str(e), str(e)

    # shared cache: one request for screens asking together, dropped when the account changes

    plugin.cache.clear()
    fake.calls.clear()
    fake.delay = 0.05
    await asyncio.gather(*(plugin.get("/me/tracks", 60, limit=50, offset=0) for _ in range(5)))
    fake.delay = 0
    await plugin.get("/me/tracks", 60, offset=0, limit=50)
    assert len(fake.calls) == 1
    rev = plugin.rev
    await plugin.like("remove", TRACK)
    assert plugin.rev == rev + 1 and not any(k.startswith("/me/tracks") for k in plugin.cache)

    # editor routes, PC only

    resp = await plugin.playlists_route(request("/p/spotify/playlists"))
    assert [p["value"] for p in json.loads(resp.text)] == [P1, P2, P3]
    resp = await plugin.playlists_route(request("/p/spotify/playlists?own=1"))
    assert [p["value"] for p in json.loads(resp.text)] == [P1, P3]
    resp = await plugin.devices_route(request("/p/spotify/devices"))
    assert json.loads(resp.text) == [{"value": "dev1", "label": "PC"}, {"value": "dev2", "label": "Phone"}]
    assert await refused(plugin.devices_route, request("/p/spotify/devices", remote="192.168.1.5"))
    resp = await plugin.find_route(request(f"/p/spotify/find?q=https://open.spotify.com/album/{'A' * 22}&kinds=album"))
    assert json.loads(resp.text)[0]["value"] == ALBUM
    resp = await plugin.find_route(request("/p/spotify/find?q=mi&kinds=playlist,track"))
    assert [x["value"] for x in json.loads(resp.text)] == [P1, TRACK]
    assert await refused(plugin.find_route, request("/p/spotify/find?q=x", remote="192.168.1.5"))

    # screen routes: only screens that control

    for route, path in ((plugin.browse_route, "/p/spotify/browse"), (plugin.search_route, "/p/spotify/search?q=x"),
                        (plugin.queue_route, "/p/spotify/queue"), (plugin.connect_route, "/p/spotify/connect"),
                        (plugin.item_route, f"/p/spotify/item?uri={P1}"), (plugin.contains_route, f"/p/spotify/contains?uris={TRACK}")):
        assert await refused(route, request(path, remote="192.168.1.5", role="view")), path
        assert await refused(route, request(path, remote="192.168.1.5")), path
    tablet = dict(remote="192.168.1.5", role="control")
    body = json.loads((await plugin.browse_route(request("/p/spotify/browse?view=playlists", **tablet))).text)
    assert [(c["uri"], c["editable"]) for c in body["items"]] == [(P1, True)] and body["next"] == "50"
    body = json.loads((await plugin.browse_route(request("/p/spotify/browse?view=tracks", **tablet))).text)
    assert body["items"][0]["uri"] == TRACK and body["context"] == "spotify:user:me:collection"
    body = json.loads((await plugin.search_route(request("/p/spotify/search?q=song&types=track,artist", **tablet))).text)
    assert body["best"]["uri"] == TRACK and body["groups"]["track"][0]["album"] == ALBUM and body["next"] == "10"
    assert fake.calls[-1][2]["best_match"] == "true" and fake.calls[-1][2]["limit"] == "10"
    body = json.loads((await plugin.queue_route(request("/p/spotify/queue", **tablet))).text)
    assert body["current"]["uri"] == TRACK and len(body["items"]) == 3
    body = json.loads((await plugin.connect_route(request("/p/spotify/connect", **tablet))).text)
    assert [d["id"] for d in body] == ["dev1", "dev2"] and body[0]["active"] and body[1]["type"] == "smartphone"
    body = json.loads((await plugin.contains_route(request(f"/p/spotify/contains?uris={TRACK},{ALBUM},bad", **tablet))).text)
    assert set(body) == {TRACK, ALBUM}

    # errors

    for reply, words in ((PREMIUM, "Premium"), (NO_DEVICE, "No device"), (NOT_ALLOWED, "User Management")):
        fake.override = reply
        try:
            await plugin.next()
            raise AssertionError("no error")
        except spotify.SpotifyError as e:
            assert words in str(e), str(e)
    assert plugin.premium is False

    fake.player = None
    await tick()
    assert state()["connected"] and state()["playing"] is False and state()["track"] is None and state()["liked"] is None
    fake.player = PLAYER

    fake.override = RATE
    await tick()
    assert state()["connected"] is False and state()["problem"] == "rate" and "slow down" in plugin.status() and "7 s" in plugin.status()
    fake.calls.clear()
    await tick()
    assert not fake.calls and state()["connected"] is False
    plugin.until = 0
    await tick()
    assert state()["connected"]

    fake.override = QUOTA
    await tick()
    assert state()["problem"] == "quota" and "quota" in plugin.status() and plugin.due >= plugin.until
    s = state()
    assert s["stale"] and s["track"] == "Song" and s["playing"] is False and s["connected"] is False
    assert s["retry"] and abs(s["retry"] - time.time() - (plugin.until - time.monotonic())) < 2
    plugin.cache["/me/playlists"] = (0, {"items": ["old"]})
    assert await plugin.get("/me/playlists", 60) == {"items": ["old"]}
    try:
        await plugin.get("/me/albums", 60)
        raise AssertionError("no error")
    except spotify.SpotifyError as e:
        assert e.problem == "quota"
    plugin.cache.pop("/me/playlists")
    plugin.until = 0
    await tick()
    assert state()["connected"]

    spotify.API = "http://127.0.0.1:9/v1"
    await tick()
    assert state()["connected"] is False and "internet" in plugin.status() and plugin.file.exists()
    spotify.API = f"http://127.0.0.1:{port}/v1"

    fake.valid, fake.refresh_ok = "other", False
    await tick()
    assert state()["connected"] is False and not plugin.file.exists() and "/p/spotify/login" in plugin.status()
    assert not plugin.cache and not plugin.saved and not plugin.contexts

    # sign-out

    plugin.tokens = {"access_token": "tok-x", "refresh_token": "ref-1", "expires_at": 9e9}
    plugin.file.write_text(json.dumps(plugin.tokens), "utf-8")
    plugin.saved[TRACK] = True
    assert await refused(plugin.logout, request("/p/spotify/logout", **{"Sec-Fetch-Site": "cross-site"}))
    resp = await plugin.logout(request("/p/spotify/logout", **{"Sec-Fetch-Site": "none"}))
    assert resp.status == 200 and not plugin.file.exists() and plugin.tokens is None and state()["connected"] is False
    assert not plugin.saved

    published = "\n".join(host.published)
    for secret in ("tok-1", "tok-r1", "tok-x", "ref-1", verifier):
        assert secret not in published

    await host.http.close()
    await runner.cleanup()
    return verifier


out = io.StringIO()
with contextlib.redirect_stdout(out):
    verifier = asyncio.run(main())
for secret in ("tok-1", "tok-r1", "ref-1", verifier):
    assert secret not in out.getvalue()
print("spotify: ok")

import asyncio
import contextlib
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

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("youtube_plugin", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
yt = sys.modules["youtube_plugin"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(yt)

SECRETS = ("shh-secret", "ya29-secret-1", "ya29-secret-2", "1//refresh-secret")
CONFIG = {"client_id": "cid.apps.googleusercontent.com", "client_secret": "shh-secret"}


def said(id, text, name="Ana", channel="UCana", kind="textMessageEvent", **details):
    return {"id": id, "snippet": {"type": kind, "displayMessage": text, **details}, "authorDetails": {"channelId": channel, "displayName": name}}


class FakeGoogle:
    def __init__(self):
        self.approved, self.pending, self.devices, self.refreshes = False, 0, [], []
        self.valid, self.next_access, self.refusing = set(), "ya29-secret-2", False
        self.calls, self.live, self.quota, self.limit = [], True, False, False
        self.desktop, self.api_off, self.streams, self.pages, self.codes, self.scope = False, False, True, [], [], yt.SCOPE

    async def device(self, req):
        if self.desktop:
            return web.json_response({"error": "invalid_client", "error_description": "Invalid client type."}, status=401)
        self.devices.append(dict(await req.post()))
        return web.json_response({"device_code": "dev-1", "user_code": "GQVQ-JKEC", "verification_url": "https://www.google.com/device",
                                  "expires_in": 1800, "interval": 0.02})

    async def token(self, req):
        form = dict(await req.post())
        if form.get("client_secret") != "shh-secret":
            return web.json_response({"error": "invalid_client"}, status=401)
        if form.get("grant_type") == "refresh_token":
            self.refreshes.append(form)
            if self.refusing or form.get("refresh_token") != "1//refresh-secret":
                return web.json_response({"error": "invalid_grant"}, status=400)
            self.valid.add(self.next_access)
            return web.json_response({"access_token": self.next_access, "expires_in": 3599, "token_type": "Bearer"})
        if form.get("grant_type") == "authorization_code":
            self.codes.append(form)
            self.valid.add("ya29-secret-1")
            return web.json_response({"access_token": "ya29-secret-1", "refresh_token": "1//refresh-secret", "expires_in": 3599, "scope": self.scope})
        if not self.approved:
            self.pending += 1
            return web.json_response({"error": "authorization_pending"}, status=428)
        self.valid.add("ya29-secret-1")
        return web.json_response({"access_token": "ya29-secret-1", "refresh_token": "1//refresh-secret", "expires_in": 3599, "token_type": "Bearer"})

    async def api(self, req):
        path = "/" + req.match_info["tail"]
        body = await req.json() if req.can_read_body else None
        self.calls.append((req.method, path, dict(req.query), body))
        if req.headers.get("Authorization", "")[7:] not in self.valid:
            return web.json_response({"error": {"code": 401, "message": "Invalid Credentials"}}, status=401)
        if self.quota:
            return web.json_response({"error": {"code": 403, "message": "quota", "errors": [{"reason": "quotaExceeded"}]}}, status=403)
        if self.limit:
            return web.json_response({"error": {"code": 429, "message": "slow"}}, status=429, headers={"Retry-After": "60"})
        if self.api_off:
            return web.json_response({"error": {"code": 403, "message": "raw words from Google", "errors": [{"reason": "accessNotConfigured"}]}}, status=403)
        if path == "/liveBroadcasts" and req.method == "GET":
            live = [{"id": "vid1", "snippet": {"title": "My stream", "liveChatId": "chat1", "scheduledStartTime": "2026-12-04T09:00:00Z"}}]
            return web.json_response({"items": live if self.live is not None else []})
        if path == "/channels":
            return web.json_response({"items": [{"statistics": {"subscriberCount": "1234", "hiddenSubscriberCount": False}}]})
        if path == "/videos":
            ended = {} if self.live else {"actualEndTime": "2026-12-04T12:00:00Z"}
            return web.json_response({"items": [{"id": "vid1", "snippet": {"title": "My stream"}, "statistics": {"likeCount": "7"}, "liveStreamingDetails": {
                "concurrentViewers": "56", "actualStartTime": "2026-12-04T10:00:00Z", "activeLiveChatId": "chat1", **ended}}]})
        if path == "/liveChat/messages/stream":
            if not self.streams:
                return web.json_response([{"error": {"code": 404, "message": "gone"}}], status=404)
            answer = web.StreamResponse(headers={"Content-Type": "application/json"})
            await answer.prepare(req)
            text = "[" + ",\r\n".join(json.dumps({"nextPageToken": f"p{n}", "items": page}, ensure_ascii=False) for n, page in enumerate(self.pages)) + "]"
            data, self.pages = text.encode(), []
            for start in range(0, len(data), 7):
                await answer.write(data[start:start + 7])
            await answer.write_eof()
            return answer
        if path == "/liveChat/messages" and req.method == "GET":
            page, self.pages = self.pages[:1], self.pages[1:]
            return web.json_response({"nextPageToken": "q", "pollingIntervalMillis": 10, "items": page[0] if page else []})
        if req.method == "DELETE":
            return web.Response(status=204)
        return web.json_response({"id": "m1"})

    def last(self):
        return self.calls[-1]


class Host:
    def __init__(self, http):
        self.state, self.data, self.http = {}, Path(os.environ["DASHHUB_DATA"]), http
        self.settings, self.plugins = {"port": 4545}, {}

    async def set_config(self, pid, values):
        self.plugin.config = {**self.plugin.config, **{k: v for k, v in values.items() if v != "" or k != "client_secret"}}
        await self.plugin.configure()

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass


class Request(dict):
    def __init__(self, query=None, remote="127.0.0.1", headers=None, form=None, role="admin"):
        super().__init__(role=role)
        self.query, self.remote, self.headers, self.form = query or {}, remote, headers or {}, form or {}

    async def post(self):
        return self.form


async def moved(call):
    try:
        await call
    except (web.HTTPFound, web.HTTPSeeOther) as e:
        return e.location
    raise AssertionError("no redirect")


async def refused(call, kind=web.HTTPForbidden):
    try:
        await call
    except kind as e:
        return str(e)
    raise AssertionError(f"no {kind.__name__}")


async def until(check, seconds=5):
    for _ in range(int(seconds * 20)):
        if check():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("timed out")


async def live_chat(plugin, host, fake, tick):
    chat = lambda: host.state["youtube_chat"]  # noqa: E731
    count = len(fake.calls)
    await tick(plugin)
    assert plugin.reader is None and not any("liveChat" in c[1] for c in fake.calls[count:])
    fake.pages = [[said("a", "Héllo wörld"), said("b", "spam", "Bot", "UCbot")], [
        said("c", "", "Rich", "UCrich", "superChatEvent", superChatDetails={"amountDisplayString": "€5.00", "userComment": "Great stream"}),
        said("d", "", "New", "UCnew", "newSponsorEvent", newSponsorDetails={"memberLevelName": "Gold"}),
        said("e", "", "Old", "UCold", "memberMilestoneChatEvent", memberMilestoneChatDetails={"memberMonth": 12, "userComment": "A year"}),
        said("f", "", "Kind", "UCkind", "membershipGiftingEvent", membershipGiftingDetails={"giftMembershipsCount": 5}), said("g", "", kind="futureEvent")]]
    assert (await plugin.seen(Request(role="view"))).status == 204
    await refused(plugin.seen(Request(role="none")))
    await until(lambda: len(chat()) == 6)
    assert chat()[0] == {"id": "a", "user": "UCana", "name": "Ana", "color": "", "text": "Héllo wörld", "tag": ""}
    assert [(m["text"], m["tag"]) for m in chat()[2:]] == [("Great stream", "€5.00"), ("Gold", "New member"), ("A year", "Member for 12 months"), ("", "Gifted 5 memberships")]
    asked = next(c for c in fake.calls[count:] if c[1] == "/liveChat/messages/stream")
    assert asked[2]["liveChatId"] == "chat1" and asked[2]["part"] == "id,snippet,authorDetails" and "pageToken" not in asked[2]
    await until(lambda: fake.last()[2].get("pageToken") == "p1")
    fake.pages = [[{"id": "a", "snippet": {"type": "tombstone"}}, said("", "", kind="userBannedEvent", userBannedDetails={"bannedUserDetails": {"channelId": "UCbot"}})]]
    await until(lambda: [m["id"] for m in chat()] == ["c", "d", "e", "f"])
    fake.pages = [[said(f"n{n}", "x" * 900) for n in range(90)]]
    await until(lambda: chat()[-1]["id"] == "n89")
    assert len(chat()) == yt.CHAT_KEPT and len(chat()[-1]["text"]) == 500

    await plugin.moderation(what="delete", message="n89", user="UCana")
    assert any(c[:3] == ("DELETE", "/liveChat/messages", {"id": "n89"}) for c in fake.calls[-5:]) and chat()[-1]["id"] == "n88"
    await plugin.moderation(what="timeout", user="UCana")
    ban = next(c for c in reversed(fake.calls) if c[1] == "/liveChat/bans")
    assert ban[3]["snippet"] == {"liveChatId": "chat1", "bannedUserDetails": {"channelId": "UCana"}, "type": "temporary", "banDurationSeconds": 600}
    assert chat() == []
    await plugin.title(title=" New title ")
    put = next(c for c in reversed(fake.calls) if c[0] == "PUT")
    assert put[1:] == ("/liveBroadcasts", {"part": "snippet"}, {"id": "vid1", "snippet": {"scheduledStartTime": "2026-12-04T09:00:00Z", "title": "New title"}})
    assert host.state["youtube"]["title"] == "New title"

    fake.streams, count = False, len(fake.calls)
    await until(lambda: any(c[0] == "GET" and c[1] == "/liveChat/messages" for c in fake.calls[count:]))
    fake.pages = [[said("plain", "from the list")]]
    await until(lambda: chat() and chat()[-1]["id"] == "plain")

    plugin.spent = 8000
    await tick(plugin)
    assert host.state["youtube"]["chat"] == "slow" and not plugin.reader.done()
    plugin.spent = 9300
    await until(plugin.reader.done)
    await tick(plugin)
    assert host.state["youtube"]["chat"] == "paused" and host.state["youtube"]["back_at"] and host.state["youtube"]["viewers"] == 56
    count = len(fake.calls)
    await plugin.seen(Request())
    assert plugin.reader.done() and len(fake.calls) == count
    plugin.spent = 0
    await plugin.seen(Request())
    assert not plugin.reader.done()
    plugin.looked -= yt.LOOKED + 1
    await until(plugin.reader.done)
    await tick(plugin)
    assert plugin.reader.done()

    fake.quota = True
    await plugin.seen(Request())
    await until(plugin.reader.done)
    assert plugin.problem == "quota" and host.state["youtube"] == yt.BLANK and "midnight" in plugin.status()[1]
    fake.quota, plugin.due, plugin.spent = False, 0, 0
    plugin.looked -= yt.LOOKED + 1
    await tick(plugin)
    assert host.state["youtube"]["connected"]


async def browser_sign_in(plugin, host, fake):
    fake.desktop, fake.refusing = True, False
    text = (await plugin.setup_get(Request())).text
    assert "GQVQ-JKEC</span>" in text and "auth/overview/personal" in text and not any(secret in text for secret in SECRETS)
    assert await moved(plugin.setup_post(Request(form={"do": "save", "client_id": "no spaces", "client_secret": ""}))) == "/p/youtube/setup?error=client_id"
    await refused(plugin.setup_post(Request(headers={"Sec-Fetch-Site": "cross-site"}, form={"do": "again"})))
    await refused(plugin.login(Request(remote="192.168.1.9")))
    assert await moved(plugin.setup_post(Request(form={"do": "save", "client_id": "desktop.apps.googleusercontent.com", "client_secret": ""}))) == "/p/youtube/setup"
    await until(lambda: plugin.problem == "browser")
    page = await plugin.setup_get(Request())
    assert 'href="/p/youtube/login"' in page.text and "https://accounts.google.com" in page.headers["Content-Security-Policy"]
    sent = parse_qs(urlsplit(await moved(plugin.login(Request()))).query)
    assert sent["redirect_uri"] == ["http://127.0.0.1:4545/p/youtube/callback"] and sent["scope"] == [yt.SCOPE] and sent["access_type"] == ["offline"]
    assert await moved(plugin.callback(Request({"state": "forged", "code": "c"}))) == "/p/youtube/setup?error=expired" and not fake.codes
    sent = parse_qs(urlsplit(await moved(plugin.login(Request()))).query)
    fake.scope = "openid"
    assert await moved(plugin.callback(Request({"state": sent["state"][0], "code": "c"}))) == "/p/youtube/setup?error=scope" and not plugin.token
    fake.scope = yt.SCOPE
    sent = parse_qs(urlsplit(await moved(plugin.login(Request()))).query)
    assert await moved(plugin.callback(Request({"state": sent["state"][0], "code": "c"}))) == "/p/youtube/setup"
    assert fake.codes[-1]["code_verifier"] and plugin.problem == "ready" and host.state["youtube"]["connected"] and not plugin.weekly
    assert "Connected" in (await plugin.setup_get(Request({"part": "main"}))).text


async def main():
    fake = FakeGoogle()
    app = web.Application()
    app.router.add_post("/oauth/device/code", fake.device)
    app.router.add_post("/oauth/token", fake.token)
    app.router.add_route("*", "/youtube/v3/{tail:.*}", fake.api)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    yt.API, yt.AUTH, yt.INTERVAL, yt.RETRY = f"http://127.0.0.1:{port}/youtube/v3", f"http://127.0.0.1:{port}/oauth", 0, 0.05
    yt.SLOW, yt.PACE, yt.TREND_EVERY = 0, ((0.5, 0.05), (0.75, 0.06), (0.92, 0.07)), 0
    session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8))
    host = Host(session)
    state = lambda: host.state["youtube"]  # noqa: E731
    file = host.data / "plugins" / "youtube.token.json"

    async def tick(plugin):
        s = await plugin.poll()
        if s is not None:
            host.set_state("youtube", s)

    plugin = host.plugin = yt.YouTube(host, HERE)
    plugin.config = {"client_id": CONFIG["client_id"]}
    await plugin.start()
    assert plugin.problem == "setup" and "http://127.0.0.1:4545/p/youtube/setup" in plugin.status()[1] and state() == yt.BLANK and not fake.devices

    plugin.config = {**CONFIG, "client_secret": "wrong"}
    await plugin.configure()
    await until(lambda: plugin.problem == "bad_client")
    assert "Check them in the settings" in plugin.status()[1]

    fake.devices.clear()
    plugin.config = dict(CONFIG)
    await plugin.configure()
    await until(lambda: plugin.problem == "signin" and fake.pending)
    assert "https://www.google.com/device" in plugin.status()[1] and "GQVQ-JKEC" in plugin.status()[1]
    assert fake.devices == [{"client_id": CONFIG["client_id"], "scope": "https://www.googleapis.com/auth/youtube"}]
    assert "GQVQ-JKEC</span>" in (await plugin.setup_get(Request())).text
    fake.approved = True
    await until(lambda: plugin.problem == "connecting")
    saved = json.loads(file.read_text("utf-8"))
    assert saved["refresh_token"] == "1//refresh-secret" and "client_secret" not in saved

    count = len(fake.calls)
    await tick(plugin)
    s = state()
    assert s["connected"] and s["live"] is True and s["viewers"] == 56 and s["title"] == "My stream" and s["subscribers"] == 1234 and s["likes"] == 7
    assert s["started"] == 1796378400 and s["uptime"] and s["chat"] == "on" and s["back_at"] is None and s["moderate"] is True and s["trend"] == [56]
    assert set(s) == set(yt.BLANK) and plugin.status()[0] == "ok" and plugin.reader is None
    assert [c[1] for c in fake.calls[count:]] == ["/liveBroadcasts", "/videos", "/channels"]
    assert fake.calls[count][2] == {"part": "snippet", "broadcastStatus": "active"}
    assert fake.calls[count + 1][2] == {"part": "snippet,liveStreamingDetails,statistics", "id": "vid1"}
    assert fake.calls[count + 2][2] == {"part": "statistics", "mine": "true"}
    count, yt.SLOW = len(fake.calls), 600
    await tick(plugin)
    await tick(plugin)
    assert [c[1] for c in fake.calls[count:]] == ["/videos", "/channels", "/videos"] and plugin.spent == 6
    await plugin.stop()

    plugin = host.plugin = yt.YouTube(host, HERE)
    plugin.config = dict(CONFIG)
    await plugin.start()
    assert plugin.spent == 6
    assert plugin.problem == "connecting" and len(fake.devices) == 1
    await tick(plugin)
    assert state()["connected"]

    fake.valid.clear()
    await tick(plugin)
    assert state()["connected"] and plugin.problem == "ready"
    assert fake.refreshes == [{**CONFIG, "refresh_token": "1//refresh-secret", "grant_type": "refresh_token"}]
    saved = json.loads(file.read_text("utf-8"))
    assert saved["access_token"] == "ya29-secret-2" and saved["refresh_token"] == "1//refresh-secret"

    await plugin.chat(text="hello chat")
    assert fake.last() == ("POST", "/liveChat/messages", {"part": "snippet"}, {"snippet": {
        "liveChatId": "chat1", "type": "textMessageEvent", "textMessageDetails": {"messageText": "hello chat"}}})
    try:
        await plugin.chat(text="  ")
        raise AssertionError("sent an empty message")
    except ValueError:
        pass

    plugin.chat_id = None
    await plugin.chat(text="again")
    assert [c[1] for c in fake.calls[-2:]] == ["/liveBroadcasts", "/liveChat/messages"]

    await live_chat(plugin, host, fake, tick)

    fake.live = False
    count = len(fake.calls)
    await tick(plugin)
    assert state() == {**yt.BLANK, "connected": True, "live": False, "viewers": 0, "subscribers": 1234, "moderate": True}
    assert [c[1] for c in fake.calls[count:]] == ["/videos", "/liveBroadcasts", "/videos"]
    fake.live, count = None, len(fake.calls)
    await tick(plugin)
    assert [c[1] for c in fake.calls[count:]] == ["/liveBroadcasts"]
    try:
        await plugin.chat(text="anyone?")
        raise AssertionError("posted while offline")
    except RuntimeError as e:
        assert "not live" in str(e)
    assert fake.last()[1] == "/liveBroadcasts"

    fake.quota = True
    await tick(plugin)
    assert plugin.problem == "quota" and state() == yt.BLANK and "midnight" in plugin.status()[1]
    assert plugin.due - time.monotonic() > 3000
    count = len(fake.calls)
    assert await plugin.poll() is None and len(fake.calls) == count
    fake.quota, plugin.due, plugin.spent = False, 0, 0

    fake.api_off = True
    await tick(plugin)
    assert plugin.problem == "api_off" and "YouTube Data API v3 is off" in plugin.status()[1] and "raw words" not in plugin.status()[1]
    text = (await plugin.setup_get(Request())).text
    assert "library/youtube.googleapis.com" in text and "Check again" in text
    fake.api_off = False
    assert await moved(plugin.setup_post(Request(form={"do": "check"}))) == "/p/youtube/setup" and plugin.problem == "ready"

    fake.limit = True
    await tick(plugin)
    assert plugin.problem == "limited" and state() == yt.BLANK and "slow down" in plugin.status()[1]
    assert await plugin.poll() is None
    fake.limit, plugin.due = False, 0
    await tick(plugin)
    assert state()["connected"]

    api, yt.API = yt.API, "http://127.0.0.1:9/youtube/v3"
    await tick(plugin)
    assert plugin.problem == "offline" and state()["subscribers"] is None and state()["live"] is None and "internet" in plugin.status()[1]
    yt.API = api
    await tick(plugin)
    assert state()["connected"] and file.exists()

    kept = file.read_text("utf-8")
    plugin.config = {**CONFIG, "client_id": ""}
    await plugin.configure()
    assert not file.exists() and plugin.problem == "setup" and state() == yt.BLANK
    file.write_text(kept, "utf-8")
    plugin.config = dict(CONFIG)
    await plugin.configure()
    await tick(plugin)
    assert state()["connected"]

    fake.valid.clear()
    plugin.token["since"] = int(time.time()) - yt.WEEK - 60
    fake.refusing, fake.approved = True, False
    await tick(plugin)
    assert state() == yt.BLANK and not file.exists() and plugin.token is None
    await until(lambda: plugin.problem == "signin")
    assert len(fake.devices) == 2 and plugin.weekly and "after 7 days" in plugin.status()[1]
    await browser_sign_in(plugin, host, fake)
    host.hub = object()
    assert plugin.status() is None
    plugin.problem = "setup"
    assert "/p/youtube/" not in plugin.status()[1]
    await plugin.stop()

    assert not any(a.get("do") == "youtube.chat" for p in yt.YouTube.presets for a in p["widget"].get("actions", []))
    assert not plugin.declared("action")["chat"][0]["short"]

    assert not any(secret in json.dumps(host.state) for secret in SECRETS)
    await session.close()
    await runner.cleanup()


out = io.StringIO()
with contextlib.redirect_stdout(out):
    asyncio.run(main())
assert not any(secret in out.getvalue() for secret in SECRETS), "a secret reached stdout"
sys.stdout.write(out.getvalue())
print("youtube: ok")

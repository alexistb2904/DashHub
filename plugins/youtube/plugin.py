import asyncio
import codecs
import json
import re
import secrets
import time
from datetime import datetime
from urllib.parse import urlencode

import aiohttp
from aiohttp import web

from dashhub.core import i18n
from dashhub.stream_deck import keyart
from dashhub.toolkit import setup_page
from dashhub.api import Plugin, action, field, preset

API = "https://www.googleapis.com/youtube/v3"
AUTH = "https://oauth2.googleapis.com"
SIGN_IN = "https://accounts.google.com"
# The one scope that reads the live chat, writes in it and is allowed for a sign-in with a code.
SCOPE = "https://www.googleapis.com/auth/youtube"
CLIENT_ID = re.compile(r"[\w.-]{10,200}", re.ASCII)
BROADCAST = re.compile(r"[\w-]{1,64}", re.ASCII)
REFUSED = (400, 401, 403)
INTERVAL = 30
OFF_AIR = 60
LONGEST = 300
SLOW = 600
RETRY = 30
QUOTA_WAIT = 3600
QUOTA = 10_000
KEEP_EVERY = 50
WEEK = 7 * 86400
# What Google counts for each call: https://developers.google.com/youtube/v3/determine_quota_cost
COSTS = {"/liveChat/messages": 5, "/liveChat/messages/stream": 5}
WRITES = {"/liveChat/messages": 20, "/liveChat/bans": 200, "/liveBroadcasts": 1}
# Seconds between two readings of the chat, by the share of the day's quota already used. Past the last one, only the numbers go on.
PACE = ((0.5, 10), (0.75, 20), (0.92, 40))
LOOKED = 90
CHAT_KEPT = 40
CHAT_MAX = 4_000_000
TREND_EVERY = 60
TREND_KEPT = 60
TIMEOUT_SECONDS = 600
CHAT_OVER = {"liveChatEnded", "liveChatDisabled", "liveChatNotFound"}
BLANK = {"connected": False, "live": None, "viewers": None, "title": None, "subscribers": None, "likes": None, "started": None, "uptime": None,
         "moderate": False, "chat": None, "back_at": None, "trend": []}


class Problem(Exception):
    def __init__(self, key, message):
        super().__init__(message)
        self.key = key


def number(value):
    return int(value) if value is not None else None


def stamp(value):
    try:
        return int(datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


# Google starts a new quota at midnight Pacific time. Eight hours is winter time there: in summer the count restarts an hour late, on the safe side.
def quota_day():
    return int((time.time() - 8 * 3600) // 86400)


async def answers(r):
    text, decoder, parser = "", codecs.getincrementaldecoder("utf-8")(), json.JSONDecoder()
    async for chunk in r.content.iter_any():
        text += decoder.decode(chunk)
        if len(text) > CHAT_MAX:
            raise ValueError("answer too long")
        while text := text.lstrip("[], \r\n\t"):
            try:
                found, end = parser.raw_decode(text)
            except ValueError:
                break
            text = text[end:]
            yield found


class YouTube(Plugin):
    id = "youtube"
    scope = "network"
    opt_in = True
    name = "youtube.name"
    description = "youtube.description"
    setup_help = "youtube.setup_help"
    icon = "youtube"
    interval = INTERVAL
    on_demand = True
    settings = [
        field("client_id", "youtube.client_id", help="youtube.client_id_help", required=True),
        field("client_secret", "youtube.client_secret", kind="secret", required=True),
    ]
    widgets = [
        dict(type="youtube.live", may=[], label="youtube.live_card", icon="broadcast", w=6, h=4, fields=[
            field("trend", "youtube.show_trend", kind="bool", default=True),
        ]),
        dict(type="youtube.chat", may=["youtube.chat", "youtube.moderate"], label="youtube.live_chat", icon="chat", w=6, h=6, fields=[
            field("write", "youtube.write_from_tile", kind="bool", default=True),
        ]),
    ]
    stream_deck_support = {"youtube.live": "simple", "youtube.chat": "simple"}
    presets = [
        preset("youtube.viewers", "user", "value", w=4, h=2, label="youtube.viewers", icon="user", text="{youtube.viewers}"),
        preset("youtube.subscribers", "star", "value", w=4, h=2, label="youtube.subscribers", icon="star", text="{youtube.subscribers}"),
    ]

    async def start(self):
        self.task = self.reader = None
        self.lock, self.pending, self.looked, self.weekly = asyncio.Lock(), {}, 0, False
        used = await self.storage.get("quota", {})
        self.day = quota_day()
        self.spent = self.kept = used.get("units", 0) if used.get("day") == self.day else 0
        self._setup()

    async def stop(self):
        for task in (self.task, self.reader):
            if task:
                task.cancel()
        if self.spent != self.kept:
            await self._keep()

    async def configure(self):
        if self._client() != self.client:
            self._setup()

    def _page_url(self):
        # The page only answers on the PC itself, so a DashHub Server shows the plain text instead.
        return None if getattr(self.host, "hub", None) else self._url("setup")

    def _url(self, name):
        return f"http://127.0.0.1:{self.host.settings['port']}/p/youtube/{name}"

    def status(self):
        page = self._page_url()
        if self.problem == "ready":
            return ("ok", self.t("youtube.signed_in", setup=page)) if page else None
        text = {
            "setup": self.t("youtube.open_the_setup_page", setup=page) if page else self.t("youtube.paste_the_client_id_and_secret"),
            "browser": self.t("youtube.sign_in_on_the_setup_page", setup=page), "connecting": self.t("youtube.connecting"),
            "starting": self.t("youtube.getting_a_code"), "signin": self.t("youtube.open_and_enter_the_code", url=self.url, code=self.code),
            "bad_client": self.t("youtube.google_refused_the_client"), "offline": self.t("youtube.cant_reach_youtube"),
            "limited": self.t("youtube.too_many_requests"), "quota": self.t("youtube.quota_used_up"), "api_off": self.t("youtube.turn_the_api_on"),
        }.get(self.problem, self.problem)
        return "warn", f"{self.t('youtube.signed_out_every_week')} {text}" if self.weekly and self.problem in ("signin", "browser") else text

    def routes(self):
        return [("GET", "setup", self.setup_get), ("POST", "setup", self.setup_post), ("GET", "login", self.login),
                ("GET", "callback", self.callback), ("GET", "seen", self.seen)]

    async def setup_get(self, req):
        setup_page.local(req)
        from .setup import main

        body = main(self, req.query.get("error", ""))
        # Saving goes on to Google's sign-in, and a browser holds the pages a form leads to against its policy.
        return setup_page.response(body if req.query.get("part") else setup_page.document(self.t("youtube.setup_title"), body), SIGN_IN)

    async def setup_post(self, req):
        do, client, secret = await setup_page.posted(req, "do", "client_id", "client_secret")
        if do == "save":
            if not CLIENT_ID.fullmatch(client) or not CLIENT_ID.fullmatch(secret or self.client[1]):
                raise web.HTTPSeeOther("/p/youtube/setup?error=client_id")
            if self.problem == "bad_client":
                self.client = None
            await self.host.set_config(self.id, {"client_id": client, "client_secret": secret})
        elif do == "check" and self.token:
            self.due = self.slow_due = 0
            if (state := await self.poll()) is not None:
                self.publish(state)
        elif do == "again" and all(self.client):
            self._forget()
        raise web.HTTPSeeOther("/p/youtube/setup")

    async def login(self, req):
        setup_page.local(req)
        client, secret = self.client
        if not (client and secret):
            raise web.HTTPFound("/p/youtube/setup")
        (verifier, challenge), state = setup_page.pkce(), secrets.token_urlsafe(16)
        self.pending = {state: verifier}
        raise web.HTTPFound(f"{SIGN_IN}/o/oauth2/v2/auth?" + urlencode({
            "client_id": client, "redirect_uri": self._url("callback"), "response_type": "code", "scope": SCOPE, "state": state,
            "code_challenge": challenge, "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent",
        }))

    async def callback(self, req):
        setup_page.local(req)
        verifier = self.pending.pop(req.query.get("state", ""), None)
        if verifier is None or not req.query.get("code"):
            raise web.HTTPSeeOther(f"/p/youtube/setup?error={'expired' if verifier is None else 'canceled'}")
        client, secret = self.client
        try:
            async with self.http.post(f"{AUTH}/token", data={
                "client_id": client, "client_secret": secret, "code": req.query["code"], "code_verifier": verifier,
                "redirect_uri": self._url("callback"), "grant_type": "authorization_code",
            }) as r:
                data = await r.json(content_type=None) or {}
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            raise web.HTTPSeeOther("/p/youtube/setup?error=offline") from None
        if r.status != 200 or not data.get("refresh_token"):
            raise web.HTTPSeeOther(f"/p/youtube/setup?error={'client_id' if r.status in REFUSED else 'offline'}")
        if SCOPE not in str(data.get("scope") or SCOPE).split():
            raise web.HTTPSeeOther("/p/youtube/setup?error=scope")
        if self.task:
            self.task.cancel()
        self._signed_in(client, data)
        if (state := await self.poll()) is not None:
            self.publish(state)
        raise web.HTTPSeeOther("/p/youtube/setup")

    # Reading the chat costs quota, so it only runs while a screen says it is showing it.
    async def seen(self, req):
        if req.get("role") == "none":
            raise web.HTTPForbidden()
        self.looked = time.monotonic()
        self._read_on()
        return web.Response(status=204)

    def _signed_in(self, client, data):
        self.token = {"client_id": client, "access_token": data["access_token"], "refresh_token": data["refresh_token"], "since": int(time.time())}
        self._save()
        self.task, self.problem, self.due, self.slow_due, self.weekly = None, "connecting", 0, 0, False
        self.refresh()

    @property
    def file(self):
        return self.data_dir / "youtube.token.json"

    def _client(self):
        return str(self.config.get("client_id") or "").strip(), str(self.config.get("client_secret") or "").strip()

    def _setup(self):
        if self.task:
            self.task.cancel()
        if self.reader:
            self.reader.cancel()
        self.task, self.code, self.url, self.due, self.chat_id, self.live = None, "", "", 0, None, dict(BLANK)
        self.reader, self.video, self.subscribers, self.slow_due, self.misses = None, None, None, 0, 0
        self.trend, self.trend_at, self.lines, self.streams = [], 0, [], True
        self.client = client, secret = self._client()
        try:
            token = json.loads(self.file.read_text("utf-8"))
        except (OSError, ValueError):
            token = None
        self.token = token if client and token and token.get("client_id") == client else None
        if not self.token:
            self.file.unlink(missing_ok=True)
        if not (client and secret):
            self.problem = "setup"
        elif self.token:
            self.problem = "connecting"
            self.refresh()
        else:
            self._sign_in()
        self.publish(self.live)
        self.publish([], part="chat")

    def _sign_in(self):
        self.problem, self.code = "starting", ""
        self.task = asyncio.create_task(self._device_flow(*self.client))

    async def _device_flow(self, client, secret):
        while True:
            try:
                async with self.http.post(f"{AUTH}/device/code", data={"client_id": client, "scope": SCOPE}) as r:
                    if r.status in (400, 401):
                        # A Desktop app client can't use a code: it signs in from the setup page, which a server doesn't have.
                        self.problem = "browser" if self._page_url() else "bad_client"
                        return
                    r.raise_for_status()
                    device = await r.json()
                self.code, self.url, self.problem = device["user_code"], device["verification_url"], "signin"
                wait, ends = device.get("interval", 5), time.monotonic() + device.get("expires_in", 1800)
                while time.monotonic() < ends:
                    await asyncio.sleep(wait)
                    async with self.http.post(f"{AUTH}/token", data={
                        "client_id": client, "client_secret": secret, "device_code": device["device_code"],
                        "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                    }) as r:
                        data = await r.json(content_type=None) or {}
                    if r.status == 200:
                        self._signed_in(client, data)
                        return
                    error = data.get("error")
                    if error in ("invalid_client", "unauthorized_client"):
                        self.problem = "bad_client"
                        return
                    if error == "slow_down":
                        wait += 5
                    elif error != "authorization_pending":
                        break
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, KeyError) as e:
                self.problem = "offline"
                print(f"youtube: sign-in failed ({type(e).__name__})", flush=True)
                await asyncio.sleep(RETRY)

    def _save(self):
        self.file.write_text(json.dumps(self.token), "utf-8")

    def _forget(self):
        # Seven days to the hour is how long Google keeps a sign-in for a project still in Testing.
        self.weekly = abs(time.time() - (self.token or {}).get("since", 0) - WEEK) < 6 * 3600
        self.token, self.chat_id, self.video, self.live = None, None, None, dict(BLANK)
        self.file.unlink(missing_ok=True)
        self.publish(self.live)
        self._sign_in()

    async def _refresh(self):
        client, secret = self.client
        async with self.http.post(f"{AUTH}/token", data={
            "client_id": client, "client_secret": secret, "refresh_token": self.token["refresh_token"], "grant_type": "refresh_token",
        }) as r:
            data = await r.json(content_type=None) or {}
        if r.status in REFUSED:
            return False
        if r.status != 200 or not data.get("access_token"):
            raise aiohttp.ClientError("refresh failed")
        self.token = {**self.token, "access_token": data["access_token"], "refresh_token": data.get("refresh_token") or self.token["refresh_token"]}
        self._save()
        return True

    def _spend(self, units):
        if self.day != quota_day():
            self.day, self.spent = quota_day(), 0
        self.spent += units

    # One request, signed in again when the token ran out. `read` turns the answer into what the caller wants while it is still open.
    async def _call(self, method, path, read=None, **kw):
        for retry in (True, False):
            if not self.token:
                raise Problem(self.problem, self.t("youtube.sign_in_first"))
            used = self.token["access_token"]
            self._spend((COSTS if method == "GET" else WRITES).get(path, 1 if method == "GET" else 50))
            async with self.http.request(method, API + path, headers={"Authorization": f"Bearer {used}"}, **kw) as r:
                status, after = r.status, r.headers.get("Retry-After")
                if status == 200 and read:
                    return await read(r)
                body = await r.json(content_type=None) if status != 204 else None
            if status == 401:
                async with self.lock:
                    if retry and self.token and (self.token["access_token"] != used or await self._refresh()):
                        continue
                    self._forget()
                raise Problem("starting", self.t("youtube.sign_in_again"))
            body = body[0] if isinstance(body, list) and body else body
            error = (body or {}).get("error") or {}
            reasons = {e.get("reason") for e in error.get("errors") or []} | {d.get("reason") for d in error.get("details") or [] if isinstance(d, dict)}
            if status == 403 and reasons & {"quotaExceeded", "dailyLimitExceeded"}:
                self.due, self.spent = time.monotonic() + QUOTA_WAIT, max(self.spent, QUOTA)
                self.live, self.problem = dict(BLANK), "quota"
                self.publish(self.live)
                raise Problem("quota", self.t("youtube.quota_used_up"))
            if status == 403 and reasons & {"accessNotConfigured", "SERVICE_DISABLED"}:
                raise Problem("api_off", self.t("youtube.turn_the_api_on"))
            if status == 429 or status == 403 and reasons & {"rateLimitExceeded", "userRateLimitExceeded"}:
                self.due = time.monotonic() + (float(after) if str(after or "").isdigit() else 60)
                raise Problem("limited", self.t("youtube.too_many_requests"))
            if status >= 400:
                refused = RuntimeError(error.get("message") or self.t("youtube.youtube_refused"))
                refused.reasons, refused.status = reasons, status
                raise refused
            return body

    async def _broadcast(self):
        try:
            items = (await self._call("GET", "/liveBroadcasts", params={"part": "snippet", "broadcastStatus": "active"})).get("items") or []
        except RuntimeError as e:
            if "liveStreamingNotEnabled" not in getattr(e, "reasons", ()):
                raise
            items = []
        self.chat_id = items[0]["snippet"].get("liveChatId") if items else None
        self.video = items[0]["id"] if items and BROADCAST.fullmatch(str(items[0]["id"])) else None

    async def poll(self):
        if not self.token or time.monotonic() < self.due:
            return None
        self.due = time.monotonic() + INTERVAL - 1
        try:
            self.live, self.problem, self.misses = await self._read(), "ready", 0
            if INTERVAL and not self.live["live"]:
                self.due += OFF_AIR - INTERVAL
        except Problem as e:
            self.live, self.problem = dict(BLANK), e.key
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            self.live, self.problem, self.misses = dict(BLANK), "offline", self.misses + 1
            self.due = time.monotonic() + min(INTERVAL * 2 ** self.misses, LONGEST) - 1
        except RuntimeError as e:
            self.live, self.problem = dict(BLANK), str(e)
        if self.spent - self.kept >= KEEP_EVERY or self.spent < self.kept:
            await self._keep()
        return self.live

    async def _keep(self):
        self.kept = self.spent
        await self.storage.set("quota", {"day": self.day, "units": self.spent})

    async def _read(self):
        # While live one request tells everything, the end of the stream included. The list of broadcasts is only read to find the next one.
        about = await self._about(self.video) if self.video else None
        if not about:
            await self._broadcast()
            about = await self._about(self.video) if self.video else None
        if time.monotonic() >= self.slow_due:
            stats = (((await self._call("GET", "/channels", params={"part": "statistics", "mine": "true"})).get("items") or [{}])[0]).get("statistics") or {}
            self.subscribers = None if stats.get("hiddenSubscriberCount") else number(stats.get("subscriberCount"))
            self.slow_due = time.monotonic() + SLOW
        seen, stats = (about or {}).get("liveStreamingDetails") or {}, (about or {}).get("statistics") or {}
        started = stamp(seen.get("actualStartTime")) if about else None
        minutes = max(int(time.time() - started), 0) // 60 if started else 0
        viewers = number(seen.get("concurrentViewers")) if about else 0
        if not about:
            self.chat_id = None
        self._read_on()
        return {
            **BLANK, "connected": True, "live": bool(about), "viewers": viewers, "title": about["snippet"]["title"] if about else None,
            "subscribers": self.subscribers, "likes": number(stats.get("likeCount")) if about else None, "started": started,
            "uptime": f"{minutes // 60}:{minutes % 60:02d}" if started else None, "moderate": True, **self._chat_state(),
            "trend": self._trend(viewers if about else None),
        }

    async def _about(self, video):
        items = (await self._call("GET", "/videos", params={"part": "snippet,liveStreamingDetails,statistics", "id": video})).get("items") or []
        if not items or (items[0].get("liveStreamingDetails") or {}).get("actualEndTime"):
            self.video = None
            return None
        self.chat_id = (items[0].get("liveStreamingDetails") or {}).get("activeLiveChatId") or self.chat_id
        return items[0]

    def _trend(self, viewers):
        now = time.monotonic()
        if viewers is None:
            self.trend, self.trend_at = [], 0
        elif now >= self.trend_at:
            self.trend, self.trend_at = [*self.trend, viewers][-TREND_KEPT:], now + TREND_EVERY
        return self.trend

    def _pace(self):
        share = self.spent / QUOTA if self.day == quota_day() else 0
        return next((gap for limit, gap in PACE if share < limit), None)

    def _chat_state(self):
        gap = self._pace()
        ends = (self.day + 1) * 86400 + 8 * 3600
        return {"chat": None if not self.chat_id else "paused" if gap is None else "slow" if gap > PACE[0][1] else "on",
                "back_at": i18n.hour_minute(*time.localtime(ends)[3:5]) if gap is None else None}

    def _read_on(self):
        shown = time.monotonic() - self.looked < LOOKED and self.looked
        if self.token and self.chat_id and shown and self._pace() and (self.reader is None or self.reader.done()):
            self.reader = asyncio.create_task(self._follow_chat(self.chat_id))

    async def _follow_chat(self, chat):
        self.lines, page = [], None
        while chat == self.chat_id and time.monotonic() - self.looked < LOOKED and (gap := self._pace()):
            begun = time.monotonic()
            params = {"part": "id,snippet,authorDetails", "liveChatId": chat, "maxResults": 200, **({"pageToken": page} if page else {})}

            async def read(r):
                nonlocal page, gap
                async for answer in answers(r):
                    page = answer.get("nextPageToken") or page
                    gap = max(gap, (answer.get("pollingIntervalMillis") or 0) / 1000)
                    self._messages(answer.get("items") or [])

            try:
                await self._call("GET", "/liveChat/messages/stream" if self.streams else "/liveChat/messages", read=read, params=params,
                                 timeout=aiohttp.ClientTimeout(total=45))
            except Problem as e:
                print(f"youtube: chat stopped ({e.key})", flush=True)
                return
            except RuntimeError as e:
                if CHAT_OVER & getattr(e, "reasons", set()):
                    self.chat_id = None
                    return
                if self.streams:
                    self.streams = False  # the plain list has the same messages, only later
                else:
                    gap = max(gap, RETRY)
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
                gap = max(gap, RETRY)
            # A stream stays open about ten seconds, and costs the same when it closes at once.
            await asyncio.sleep(max(begun + gap - time.monotonic(), 0))

    def _messages(self, items):
        lines = {line["id"]: line for line in self.lines}
        for item in items[-200:]:
            about, author = item.get("snippet") or {}, item.get("authorDetails") or {}
            kind = about.get("type")
            if kind == "tombstone":
                lines.pop(item.get("id"), None)
            elif kind == "userBannedEvent":
                banned = ((about.get("userBannedDetails") or {}).get("bannedUserDetails") or {}).get("channelId")
                lines = {key: line for key, line in lines.items() if line["user"] != banned}
            elif (told := self._line(kind, about)) is not None:
                text, tag = told
                lines[item.get("id")] = {"id": item.get("id"), "user": author.get("channelId") or "", "name": str(author.get("displayName") or "")[:60],
                                         "color": "", "text": str(text or "")[:500], "tag": str(tag or "")[:60]}
        shown = list(lines.values())[-CHAT_KEPT:]
        if shown != self.lines:
            self.lines = shown
            self.publish(shown, part="chat")

    def _line(self, kind, about):
        if kind == "textMessageEvent":
            return about.get("displayMessage"), ""
        if kind == "superChatEvent":
            paid = about.get("superChatDetails") or {}
            return paid.get("userComment"), paid.get("amountDisplayString")
        if kind == "superStickerEvent":
            paid = about.get("superStickerDetails") or {}
            return (paid.get("superStickerMetadata") or {}).get("altText"), paid.get("amountDisplayString")
        if kind == "newSponsorEvent":
            return (about.get("newSponsorDetails") or {}).get("memberLevelName"), self.t("youtube.new_member")
        if kind == "memberMilestoneChatEvent":
            member = about.get("memberMilestoneChatDetails") or {}
            return member.get("userComment"), self.t("youtube.member_for_months", months=member.get("memberMonth") or 1)
        if kind == "membershipGiftingEvent":
            return "", self.t("youtube.gifted_members", count=(about.get("membershipGiftingDetails") or {}).get("giftMembershipsCount") or 1)
        if kind == "giftEvent":
            gift = about.get("giftDetails") or {}
            return gift.get("altText") or gift.get("giftName"), self.t("youtube.jewels", count=gift.get("jewelsAmount") or 0)
        return None

    @action("chat", "youtube.send_a_chat_message", icon="chat", fields=[field("text", "youtube.message")])
    async def chat(self, text=""):
        if not str(text).strip():
            raise ValueError(self.t("youtube.type_a_message"))
        if not self.chat_id:
            await self._broadcast()
        if not self.chat_id:
            raise RuntimeError(self.t("youtube.youre_not_live"))
        await self._call("POST", "/liveChat/messages", params={"part": "snippet"}, json={"snippet": {
            "liveChatId": self.chat_id, "type": "textMessageEvent", "textMessageDetails": {"messageText": str(text).strip()[:200]},
        }})

    @action("moderate", "youtube.moderate", icon="shield", hidden=True, fields=[
        field("what", "youtube.moderate"), field("message", "youtube.message"), field("user", "youtube.moderate"),
    ])
    async def moderation(self, what="", message="", user=""):
        if what == "delete" and message:
            await self._call("DELETE", "/liveChat/messages", params={"id": str(message)})
            self._messages([{"id": message, "snippet": {"type": "tombstone"}}])
        elif what in ("timeout", "ban") and user and self.chat_id:
            await self._call("POST", "/liveChat/bans", params={"part": "snippet"}, json={"snippet": {
                "liveChatId": self.chat_id, "bannedUserDetails": {"channelId": str(user)},
                **({"type": "temporary", "banDurationSeconds": TIMEOUT_SECONDS} if what == "timeout" else {"type": "permanent"}),
            }})
            self._messages([{"id": "", "snippet": {"type": "userBannedEvent", "userBannedDetails": {"bannedUserDetails": {"channelId": user}}}}])

    @action("title", "youtube.change_the_stream_title", icon="type", fields=[field("title", "youtube.title")])
    async def title(self, title=""):
        title = str(title).strip()[:100]
        if not title:
            raise ValueError(self.t("youtube.type_a_title"))
        items = (await self._call("GET", "/liveBroadcasts", params={"part": "id,snippet", "broadcastStatus": "active"})).get("items") or []
        if not items:
            raise RuntimeError(self.t("youtube.youre_not_live"))
        await self._call("PUT", "/liveBroadcasts", params={"part": "snippet"}, json={
            "id": items[0]["id"], "snippet": {"scheduledStartTime": items[0]["snippet"].get("scheduledStartTime"), "title": title}})
        if self.live["connected"]:
            self.live = {**self.live, "title": title}
            self.publish(self.live)

    def stream_deck(self, w, wide, high):
        if w.get("type") == "youtube.live":
            return keyart.away("youtube") if not self.live["connected"] else {"faces": [
                {"t": "words", "text": str(self.live["viewers"] or 0), "top": self.t("youtube.viewers"), "icon": "eye"} if self.live["live"]
                else {"t": "words", "text": self.t("youtube.off_air"), "icon": "youtube"}]}
        self.looked = time.monotonic()
        self._read_on()
        lines = self.lines[-(wide * high):]
        return {"faces": [{"t": "words", "text": m["text"] or m["tag"] or "…", "top": m["name"]} for m in lines]} if lines else keyart.away("chat")

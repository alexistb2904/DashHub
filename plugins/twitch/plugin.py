import asyncio
import json
import re
import secrets
import time
from collections import deque
from datetime import datetime

import aiohttp
from aiohttp import web

from dashhub.core import i18n
from dashhub.stream_deck import keyart
from dashhub.toolkit import setup_page
from dashhub.api import Plugin, action, button, field, preset

API = "https://api.twitch.tv/helix"
AUTH = "https://id.twitch.tv/oauth2"
EVENTS = "wss://eventsub.wss.twitch.tv/ws"
ACTIVATE = "https://www.twitch.tv/activate"
SCOPES = " ".join([
    "channel:manage:broadcast", "clips:edit", "channel:edit:commercial", "moderator:manage:chat_settings", "user:write:chat",
    "moderator:read:followers", "channel:read:subscriptions", "bits:read", "channel:read:redemptions", "channel:read:hype_train",
    "channel:manage:polls", "channel:read:predictions", "user:read:chat", "moderator:manage:announcements",
    "moderator:manage:shoutouts", "channel:manage:raids", "channel:read:ads", "channel:manage:ads", "moderator:manage:shield_mode",
])
# Asked for at sign-in but not required, so a sign-in made before them goes on working.
MODERATION = "moderator:manage:chat_messages moderator:manage:banned_users"
CLIENT_ID = re.compile(r"[a-z0-9]{10,60}")
REFUSED = (400, 401, 403)
INTERVAL = 30
SLOW = 120
TREND_EVERY = 60
TREND_KEPT = 60
TIMEOUT_SECONDS = 600
LOOK_EVERY = 10
RETRY = 30
CHECK = 3600
KEEPALIVE = 30
SLACK = 5
BACKOFF = 1
CHAT_EVERY = 0.5
CHAT_BUSY = 5
CHAT_KEPT = 40
BLANK = {"connected": False, "live": None, "viewers": None, "title": None, "game": None, "started": None, "uptime": None,
         "followers": None, "slow": None, "emote_only": None, "followers_only": None, "subscribers_only": None,
         "shield": None, "next_ad": None, "ad_at": None, "snoozes": None, "events": False, "moderate": False, "trend": []}
MODES = {"slow": "slow_mode", "emote_only": "emote_mode", "followers_only": "follower_mode", "subscribers_only": "subscriber_mode"}
MODE_CHOICES = [["slow", "twitch.slow_mode"], ["emote_only", "twitch.emote_only"],
                ["followers_only", "twitch.followers_only"], ["subscribers_only", "twitch.subscribers_only"]]
BANNERS = [["follow", "twitch.follows"], ["sub", "twitch.subs"], ["cheer", "twitch.cheers"], ["raid", "twitch.raids"],
           ["redemption", "twitch.channel_point_rewards"], ["hype_train", "twitch.hype_trains"],
           ["poll", "twitch.polls_and_predictions"], ["stream", "twitch.stream_start_and_end"]]
COLORS = [["primary", "twitch.channel_color"], ["blue", "twitch.blue"], ["green", "twitch.green"],
          ["orange", "twitch.orange"], ["purple", "twitch.purple"]]
COLOR = re.compile(r"#[0-9A-Fa-f]{6}")
BROADCASTER = ("broadcaster_user_id",)
MODERATOR = ("broadcaster_user_id", "moderator_user_id")
READER = ("broadcaster_user_id", "user_id")
SUBS = {
    "channel.follow": ("2", MODERATOR),
    "channel.subscribe": ("1", BROADCASTER),
    "channel.subscription.gift": ("1", BROADCASTER),
    "channel.subscription.message": ("1", BROADCASTER),
    "channel.cheer": ("1", BROADCASTER),
    "channel.raid": ("1", ("to_broadcaster_user_id",)),
    "channel.channel_points_custom_reward_redemption.add": ("1", BROADCASTER),
    "channel.hype_train.begin": ("2", BROADCASTER),
    "channel.hype_train.end": ("2", BROADCASTER),
    "channel.poll.end": ("1", BROADCASTER),
    "channel.prediction.end": ("1", BROADCASTER),
    "stream.online": ("1", BROADCASTER),
    "stream.offline": ("1", BROADCASTER),
    "channel.update": ("2", BROADCASTER),
    "channel.chat_settings.update": ("1", READER),
    "channel.shield_mode.begin": ("1", MODERATOR),
    "channel.shield_mode.end": ("1", MODERATOR),
}
CHAT_SUBS = {
    "channel.chat.message": ("1", READER),
    "channel.chat.message_delete": ("1", READER),
    "channel.chat.clear": ("1", READER),
    "channel.chat.clear_user_messages": ("1", READER),
}
SAMPLES = {
    "follow": ("channel.follow", {"user_name": "Test"}),
    "sub": ("channel.subscription.message", {"user_name": "Test", "cumulative_months": 3, "message": {"text": "Test"}}),
    "cheer": ("channel.cheer", {"user_name": "Test", "bits": 100, "message": "Test"}),
    "raid": ("channel.raid", {"from_broadcaster_user_name": "Test", "viewers": 42}),
    "redemption": ("channel.channel_points_custom_reward_redemption.add", {"user_name": "Test", "reward": {"title": "Test"}}),
}


class Problem(Exception):
    def __init__(self, key, message):
        super().__init__(message)
        self.key = key


def stamp(value):
    if not value:
        return None
    return int(value) if str(value).isdigit() else int(datetime.fromisoformat(value).timestamp())


class Twitch(Plugin):
    id = "twitch"
    scope = "network"
    opt_in = True
    name = "twitch.name"
    description = "twitch.description"
    setup_help = "twitch.setup_help"
    icon = "twitch"
    interval = INTERVAL
    on_demand = True
    settings = [
        field("client_id", "twitch.client_id", help="twitch.client_id_help", required=True),
        field("banners", "twitch.banners", kind="multi", default=[kind for kind, _ in BANNERS], choices=BANNERS,
              help="twitch.banners_help", quick=True),
    ]
    widgets = [
        dict(type="twitch.live", may=[], label="twitch.live_card", icon="broadcast", w=6, h=4, fields=[
            field("trend", "twitch.show_trend", kind="bool", default=True),
        ]),
        dict(type="twitch.events", may=[], label="twitch.events", icon="bell", w=6, h=4, fields=[]),
        dict(type="twitch.chat", may=["twitch.chat", "twitch.moderate"], label="twitch.live_chat", icon="chat", w=6, h=6, fields=[
            field("write", "twitch.write_from_tile", kind="bool", default=True),
        ]),
    ]
    stream_deck_support = {"twitch.live": "simple", "twitch.events": "simple", "twitch.chat": "simple"}
    presets = [
        preset("twitch.viewers", "eye", "value", w=4, h=2, label="twitch.viewers", icon="eye", text="{twitch.viewers}"),
        preset("twitch.uptime", "timer", "value", w=4, h=2, label="twitch.uptime", icon="timer", text="{twitch.uptime}"),
        preset("twitch.followers", "heart", "value", w=4, h=2, label="twitch.followers", icon="heart", text="{twitch.followers}"),
        preset("twitch.next_ad", "film", "value", w=4, h=2, label="twitch.next_ad", icon="film", text="{twitch.ad_at}"),
        button("twitch.marker", "bookmark", "twitch.marker"),
        button("twitch.clip", "scissors", "twitch.clip"),
    ]

    async def start(self):
        self.task = self.timer = None
        self.suffix = secrets.randbelow(9000) + 1000  # Twitch wants a name no other app has
        self.lock, self.checking, self.joining = asyncio.Lock(), asyncio.Lock(), asyncio.Lock()
        self._setup()

    async def stop(self):
        task, self.task = self.task, None
        if task:
            task.cancel()
        if self.timer:
            self.timer.cancel()

    async def configure(self):
        if str(self.config.get("client_id") or "").strip() != self.client:
            self._setup()
        elif self.token and self.task.done() and self._events_wanted():
            self._begin()

    def _page_url(self):
        # The page only answers on the PC itself, so a DashHub Server shows the plain text instead.
        return None if getattr(self.host, "hub", None) else f"http://localhost:{self.host.settings['port']}/p/twitch/setup"

    def status(self):
        page = self._page_url()
        if self.problem == "ready":
            return ("ok", self.t("twitch.signed_in", setup=page)) if page else None
        code = dict(url=self.link or ACTIVATE, code=self.code)
        return "warn", {
            "setup": self.t("twitch.open_the_setup_page", setup=page) if page else self.t("twitch.paste_a_client_id"),
            "connecting": self.t("twitch.connecting"), "starting": self.t("twitch.getting_a_code"),
            "signin": self.t("twitch.new_permissions_open_and_enter_the_code" if self.upgrade else "twitch.open_and_enter_the_code", **code),
            "bad_client": self.t("twitch.unknown_client_id"), "offline": self.t("twitch.cant_reach_twitch"),
            "limited": self.t("twitch.too_many_requests"),
        }.get(self.problem, self.problem)

    def routes(self):
        return [("GET", "categories", self.categories), ("GET", "setup", self.setup_get), ("POST", "setup", self.setup_post)]

    async def setup_get(self, req):
        setup_page.local(req)
        from .setup import main

        body = main(self, req.query.get("error", ""))
        return setup_page.response(body if req.query.get("part") else setup_page.document(self.t("twitch.setup_title"), body))

    async def setup_post(self, req):
        do, client = await setup_page.posted(req, "do", "client_id")
        if do == "again" and self.client:
            self._forget()
        elif do == "save":
            client = client.lower()
            if not CLIENT_ID.fullmatch(client):
                raise web.HTTPSeeOther("/p/twitch/setup?error=client_id")
            if client == self.client and self.problem == "bad_client":
                self._setup()
            await self.host.set_config(self.id, {"client_id": client})
        raise web.HTTPSeeOther("/p/twitch/setup")

    @property
    def file(self):
        return self.data_dir / "twitch.token.json"

    def _setup(self):
        if self.timer:
            self.timer.cancel()
        self.timer, self.code, self.link, self.due, self.checked, self.live = None, "", "", 0, 0, dict(BLANK)
        self.upgrade, self.listening, self.raider, self.lines, self.sent, self.seen = False, False, None, [], 0, deque(maxlen=200)
        self.slow, self.slow_due, self.trend, self.trend_at, self.fresh, self.pause = {}, 0, [], 0, 0, CHAT_EVERY
        self.session, self.joined, self.leaving, self.moderate, self.look = None, [], False, False, 0
        self.client = str(self.config.get("client_id") or "").strip()
        try:
            token = json.loads(self.file.read_text("utf-8"))
        except (OSError, ValueError):
            token = None
        self.token = token if self.client and token and token.get("client_id") == self.client else None
        if not self.token:
            self.file.unlink(missing_ok=True)
        self.problem = "connecting" if self.token else "setup"
        if self.client:
            self._begin()
        elif self.task:
            self.task.cancel()
        if self.token:
            self.refresh()
        self.publish(self.live)
        self.publish([], part="chat")

    def _begin(self):
        if self.task and self.task is not asyncio.current_task():
            self.task.cancel()
        self.listening, self.session, self.joined = False, None, []
        if not self.token:
            self.problem, self.code, self.link = "starting", "", ""
        self.task = asyncio.create_task(self._session(self.client))

    async def _session(self, client):
        if not self.token:
            await self._device_flow(client)
        if self.token:
            await self._listen()

    async def _device_flow(self, client):
        while True:
            try:
                async with self.http.post(f"{AUTH}/device", data={"client_id": client, "scopes": f"{SCOPES} {MODERATION}"}) as r:
                    if 400 <= r.status < 500:
                        self.problem = "bad_client"
                        return
                    r.raise_for_status()
                    device = await r.json()
                link = str(device.get("verification_uri") or "")
                self.code, self.link, self.problem = device["user_code"], link if link.startswith("https://www.twitch.tv/") else ACTIVATE, "signin"
                wait, ends = device.get("interval", 5), time.monotonic() + device.get("expires_in", 1800)
                while time.monotonic() < ends:
                    await asyncio.sleep(wait)
                    async with self.http.post(f"{AUTH}/token", data={
                        "client_id": client, "scopes": f"{SCOPES} {MODERATION}", "device_code": device["device_code"],
                        "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
                    }) as r:
                        data = await r.json(content_type=None) or {}
                    if r.status == 200:
                        self.token = {"client_id": client, "access_token": data["access_token"], "refresh_token": data["refresh_token"]}
                        self._save()
                        self.upgrade, self.problem, self.due, self.checked = False, "connecting", 0, 0
                        self.refresh()
                        return
                    if data.get("message") == "slow_down":
                        wait += 5
                    elif data.get("message") != "authorization_pending":
                        break
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, KeyError) as e:
                self.problem = "offline"
                print(f"twitch: sign-in failed ({type(e).__name__})", flush=True)
                await asyncio.sleep(RETRY)

    def _save(self):
        self.file.write_text(json.dumps(self.token), "utf-8")

    def _forget(self, upgrade=False):
        self.token, self.live, self.slow, self.slow_due, self.upgrade, self.moderate = None, dict(BLANK), {}, 0, upgrade, False
        self.file.unlink(missing_ok=True)
        self.publish(self.live)
        self._begin()

    async def _refresh(self):
        async with self.http.post(f"{AUTH}/token", data={
            "grant_type": "refresh_token", "refresh_token": self.token["refresh_token"], "client_id": self.token["client_id"],
        }) as r:
            data = await r.json(content_type=None) or {}
        if r.status in REFUSED:
            return False
        if r.status != 200 or not data.get("access_token"):
            raise aiohttp.ClientError("refresh failed")
        self.token = {**self.token, "access_token": data["access_token"], "refresh_token": data.get("refresh_token") or self.token["refresh_token"]}
        self._save()
        return True

    async def _check(self):
        async with self.checking:
            if not self.token:
                raise Problem(self.problem, self.t("twitch.sign_in_first"))
            if time.monotonic() < self.checked:
                return
            for retry in (True, False):
                async with self.http.get(f"{AUTH}/validate", headers={"Authorization": f"OAuth {self.token['access_token']}"}) as r:
                    status, data = r.status, await r.json(content_type=None) or {}
                if status == 200:
                    break
                if status != 401:
                    raise RuntimeError(self.t("twitch.twitch_refused"))
                async with self.lock:
                    if not (retry and await self._refresh()):
                        self._forget()
                        raise Problem("starting", self.t("twitch.sign_in_again"))
            allowed = set(data.get("scopes") or [])
            self.moderate = set(MODERATION.split()) <= allowed
            if not set(SCOPES.split()) <= allowed:
                self._forget(upgrade=True)
                raise Problem("starting", self.t("twitch.new_permissions_needed"))
            self.checked = time.monotonic() + CHECK

    async def _call(self, method, path, refused=None, **kw):
        for retry in (True, False):
            if not self.token:
                raise Problem(self.problem, self.t("twitch.sign_in_first"))
            used = self.token["access_token"]
            headers = {"Client-Id": self.token["client_id"], "Authorization": f"Bearer {used}"}
            async with self.http.request(method, API + path, headers=headers, **kw) as r:
                status, reset = r.status, r.headers.get("Ratelimit-Reset")
                body = await r.json(content_type=None) if status != 204 else None
            if status == 401:
                async with self.lock:
                    if retry and self.token and (self.token["access_token"] != used or await self._refresh()):
                        continue
                    self._forget()
                raise Problem("starting", self.t("twitch.sign_in_again"))
            if status == 429 and method == "GET":
                self.due = time.monotonic() + max(float(reset or 0) - time.time(), 5)
                raise Problem("limited", self.t("twitch.too_many_requests"))
            if status >= 400:
                key = (refused or {}).get(status)
                refusal = RuntimeError(self.t(key) if key else (body or {}).get("message")
                                       or self.t("twitch.too_many_requests" if status == 429 else "twitch.twitch_refused"))
                refusal.status = status
                raise refusal
            return body

    async def _optional(self, path, **params):
        try:
            return ((await self._call("GET", path, params=params))["data"] or [None])[0]
        except RuntimeError:
            return None

    async def poll(self):
        if not self.token:
            return None
        if self.task.done() and self._events_wanted():
            self._begin()
        elif self.listening:
            await self._follow_chat()
        if time.monotonic() < self.due:
            return None
        self.due = time.monotonic() + INTERVAL - 1
        try:
            await self._check()
            self.live, self.problem = await self._read(), "ready"
        except Problem as e:
            self.live, self.problem = dict(BLANK), e.key
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            self.live, self.problem = dict(BLANK), "offline"
        except RuntimeError as e:
            self.live, self.problem = dict(BLANK), str(e)
        return self.live

    async def _read(self):
        me = {"broadcaster_id": await self._me()}
        streams = (await self._call("GET", "/streams", params={"user_id": me["broadcaster_id"]}))["data"]
        stream = streams[0] if streams else None
        if time.monotonic() >= self.slow_due or bool(stream) != self.live["live"]:
            await self._read_slow(me, stream)
        started = stamp(stream["started_at"]) if stream else None
        minutes = max(int(time.time() - started), 0) // 60 if started else 0
        viewers = stream["viewer_count"] if stream else 0
        return {
            **BLANK, **self.slow, "connected": True, "live": bool(stream), "viewers": viewers, "started": started,
            "uptime": f"{minutes // 60}:{minutes % 60:02d}" if started else None, "events": self.listening,
            "moderate": self.moderate, "trend": self._trend(viewers if stream else None),
        }

    async def _read_slow(self, me, stream):
        # Names, modes and counts, which Twitch also sends as events: asking for them with every viewer count would be 6 requests instead of 1.
        channel = (await self._call("GET", "/channels", params=me))["data"][0]
        followers = (await self._call("GET", "/channels/followers", params=me))["total"]
        chat = (await self._call("GET", "/chat/settings", params=me))["data"][0]
        shield = await self._optional("/moderation/shield_mode", **me, moderator_id=me["broadcaster_id"])
        self.slow = {
            "title": channel["title"], "game": channel["game_name"], "followers": followers,
            **{key: bool(chat[name]) for key, name in MODES.items()}, "shield": bool(shield["is_active"]) if shield else None,
            **self._ads(await self._optional("/channels/ads", **me) if stream else None),
        }
        self.slow_due = time.monotonic() + SLOW

    def _trend(self, viewers):
        now = time.monotonic()
        if viewers is None:
            self.trend, self.trend_at = [], 0
        elif now >= self.trend_at:
            self.trend, self.trend_at = [*self.trend, viewers][-TREND_KEPT:], now + TREND_EVERY
        return self.trend

    def _set(self, **values):
        self.slow, self.live = {**self.slow, **values}, {**self.live, **values}
        if self.live["connected"]:
            self.publish(self.live)

    def _ads(self, ads):
        due = stamp((ads or {}).get("next_ad_at"))
        return {"next_ad": due, "ad_at": i18n.hour_minute(*time.localtime(due)[3:5]) if due else None,
                "snoozes": (ads or {}).get("snooze_count")}

    async def _me(self):
        if self.token and "user_id" not in self.token:
            user = (await self._call("GET", "/users"))["data"][0]["id"]
            if self.token:
                self.token["user_id"] = user
                self._save()
        if not self.token:
            raise RuntimeError(self.t("twitch.sign_in_first"))
        return self.token["user_id"]

    async def _user(self, login):
        login = str(login).strip().lstrip("@").lower()
        if not login:
            raise ValueError(self.t("twitch.type_a_channel"))
        found = (await self._call("GET", "/users", params={"login": login}, refused={400: "twitch.channel_not_found"}))["data"]
        if not found:
            raise ValueError(self.t("twitch.channel_not_found"))
        return found[0]["id"]

    def _need_live(self):
        if self.live["live"] is False:
            raise RuntimeError(self.t("twitch.youre_not_live"))

    def _reread(self):
        self.due = self.slow_due = 0
        self.refresh()

    async def categories(self, req):
        if req.get("role") == "view":
            raise web.HTTPForbidden()
        query = req.query.get("query", "").strip()
        try:
            found = (await self._call("GET", "/search/categories", params={"query": query, "first": 20}) if query
                     else await self._call("GET", "/games/top", params={"first": 20}))
        except (Problem, RuntimeError, aiohttp.ClientError, asyncio.TimeoutError) as e:
            raise web.HTTPServiceUnavailable(text=str(e) or self.t("twitch.cant_reach_twitch"))
        return web.json_response([{"value": game["id"], "label": game["name"]} for game in found["data"]])

    async def _listen(self):
        wait = BACKOFF
        while self.task is asyncio.current_task() and self._events_wanted():
            ws = old = None
            try:
                await self._check()
                me = await self._me()
                ws, limit = await self.http.ws_connect(EVENTS), KEEPALIVE
                while True:
                    msg = await ws.receive(timeout=limit + SLACK)
                    if msg.type != aiohttp.WSMsgType.TEXT:
                        break
                    data = json.loads(msg.data)
                    kind, session = data["metadata"]["message_type"], (data.get("payload") or {}).get("session") or {}
                    if kind == "session_welcome":
                        limit, self.session = session.get("keepalive_timeout_seconds") or limit, session["id"]
                        if old:
                            await self._drain(old)
                            old = None
                        else:
                            self.joined = []
                            await self._subscribe(SUBS, me)
                        wait = BACKOFF
                        self._listening(True)
                        await self._follow_chat()
                    elif kind == "session_reconnect":
                        old, ws = ws, await self.http.ws_connect(session["reconnect_url"])
                    elif kind == "notification":
                        self._notification(data)
                    elif kind == "revocation":
                        break
                    await self._check()
                    if time.monotonic() >= self.look:
                        self.look = time.monotonic() + LOOK_EVERY
                        if not self._events_wanted():
                            break
                        await self._follow_chat()
            except (Problem, RuntimeError, aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, KeyError) as e:
                print(f"twitch: events connection lost ({type(e).__name__})", flush=True)
            finally:
                self._listening(False)
                for socket in (ws, old):
                    if socket:
                        await socket.close()
            if self.task is not asyncio.current_task():
                return
            await asyncio.sleep(wait)
            wait = min(wait * 2, 60)

    def _uses(self, *words):
        usage = getattr(self.host, "usage", None)
        return usage is None or usage.everything or usage.editing() or bool(set(words) & (usage.types | usage.words))

    def _events_wanted(self):
        banners = self.config.get("banners")
        usage = getattr(self.host, "usage", None)
        return banners is None or bool(banners) or usage is None or usage.wants(self)

    async def _subscribe(self, kinds, me):
        made = []
        for kind, (version, keys) in kinds.items():
            try:
                body = await self._call("POST", "/eventsub/subscriptions", json={
                    "type": kind, "version": version, "condition": {key: me for key in keys},
                    "transport": {"method": "websocket", "session_id": self.session},
                })
                made += [sub["id"] for sub in body["data"]]
            except RuntimeError as e:
                print(f"twitch: no {kind} events ({e})", flush=True)
        return made

    async def _follow_chat(self):
        # The chat of a busy channel is the heaviest thing Twitch sends, so it only comes while a page shows it.
        async with self.joining:
            wanted = self._uses("twitch.chat", "twitch_chat")
            if wanted == bool(self.joined) and not self.leaving or not self.session:
                return
            try:
                if joined := self.joined:
                    self.leaving = True
                    while joined:
                        try:
                            await self._call("DELETE", "/eventsub/subscriptions", params={"id": joined[0]})
                        except RuntimeError as e:
                            if getattr(e, "status", 0) != 404:
                                raise
                        joined.pop(0)
                    self.lines = []
                    self.publish([], part="chat")
                self.leaving = False
                if wanted:
                    self.joined = await self._subscribe(CHAT_SUBS, await self._me())
            except (Problem, RuntimeError, aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
                print(f"twitch: chat not updated ({type(e).__name__})", flush=True)

    async def _drain(self, old):
        try:
            while (msg := await old.receive(timeout=0.1)).type == aiohttp.WSMsgType.TEXT:
                data = json.loads(msg.data)
                if data["metadata"]["message_type"] == "notification":
                    self._notification(data)
        except asyncio.TimeoutError:
            pass
        await old.close()

    def _listening(self, on):
        if self.task is asyncio.current_task() and self.listening != on:
            self.listening = on
            if self.live["connected"]:
                self.live = {**self.live, "events": on}
                self.publish(self.live)

    def _notification(self, data):
        meta = data["metadata"]
        if meta.get("message_id"):
            if meta["message_id"] in self.seen:
                return
            self.seen.append(meta["message_id"])
        kind, event = meta.get("subscription_type") or "", (data.get("payload") or {}).get("event") or {}
        try:
            if kind in CHAT_SUBS:
                self._chat(kind, event)
            elif kind == "channel.update":
                self._set(title=event["title"], game=event["category_name"])
            elif kind == "channel.chat_settings.update":
                self._set(**{key: bool(event[name]) for key, name in MODES.items()})
            elif kind.startswith("channel.shield_mode."):
                self._set(shield=kind.endswith("begin"))
            else:
                self._event(kind, event)
        except Exception as e:
            print(f"twitch: unreadable {kind} event ({type(e).__name__})", flush=True)

    def _show(self, kind, icon, title, body=""):
        shown = self.config.get("banners")
        self.record(icon, title, body or "", banner=shown is None or kind in shown)

    def _event(self, kind, e):
        name = e.get("user_name") or self.t("twitch.someone")
        if kind == "channel.follow":
            self._show("follow", "user-add", self.t("twitch.name_followed", name=name))
            if self.live["followers"] is not None and e.get("user_id"):
                self._set(followers=self.live["followers"] + 1)
        elif kind == "channel.subscribe":
            if not e.get("is_gift"):
                self._show("sub", "star", self.t("twitch.name_subscribed", name=name))
        elif kind == "channel.subscription.message":
            months = e.get("cumulative_months") or 0
            title = (self.t("twitch.name_subscribed_for_months", name=name, months=months) if months > 1
                     else self.t("twitch.name_subscribed", name=name))
            self._show("sub", "star", title, (e.get("message") or {}).get("text"))
        elif kind == "channel.subscription.gift":
            total = e.get("total") or 1
            self._show("sub", "gift", self.t("twitch.name_gifted_subs", name=name, count=total) if total > 1
                       else self.t("twitch.name_gifted_a_sub", name=name))
        elif kind == "channel.cheer":
            bits = e.get("bits") or 0
            self._show("cheer", "coin", self.t("twitch.name_cheered_bits", name=name, bits=bits) if bits != 1
                       else self.t("twitch.name_cheered_one_bit", name=name), e.get("message"))
        elif kind == "channel.raid":
            self.raider = e.get("from_broadcaster_user_id") or self.raider
            self._show("raid", "group", self.t("twitch.name_raided_with_a_party_of", viewers=e.get("viewers") or 0,
                                               name=e.get("from_broadcaster_user_name") or self.t("twitch.someone")))
        elif kind == "channel.channel_points_custom_reward_redemption.add":
            self._show("redemption", "sparkle", self.t("twitch.name_redeemed_reward", name=name, reward=(e.get("reward") or {}).get("title") or ""),
                       e.get("user_input"))
        elif kind == "channel.hype_train.begin":
            self._show("hype_train", "fire", self.t("twitch.hype_train_started"))
        elif kind == "channel.hype_train.end":
            self._show("hype_train", "fire", self.t("twitch.hype_train_ended_at_level", level=e.get("level") or 1))
        elif kind == "channel.poll.end":
            if e.get("status") != "archived":
                choices = e.get("choices") or []
                top = max((c.get("votes") or 0 for c in choices), default=0)
                first = ", ".join(str(c.get("title")) for c in choices if (c.get("votes") or 0) == top)
                self._show("poll", "chart", self.t("twitch.poll_ended", title=e.get("title") or ""),
                           self.t("twitch.choices_came_first", choices=first, votes=top) if top else self.t("twitch.nobody_voted"))
        elif kind == "channel.prediction.end":
            winner = next((o.get("title") for o in e.get("outcomes") or [] if o.get("id") == e.get("winning_outcome_id")), "")
            if e.get("status") == "resolved":
                self._show("poll", "trophy", self.t("twitch.prediction_ended", title=e.get("title") or ""), self.t("twitch.outcome_won", outcome=winner))
            else:
                self._show("poll", "trophy", self.t("twitch.prediction_canceled", title=e.get("title") or ""))
        elif kind == "stream.online":
            self._show("stream", "broadcast", self.t("twitch.youre_live"))
            self._reread()
        elif kind == "stream.offline":
            self._show("stream", "power", self.t("twitch.stream_ended"))
            self._reread()

    def _chat(self, kind, e):
        if kind == "channel.chat.message":
            text, color = (e.get("message") or {}).get("text") or "", e.get("color") or ""
            if text.startswith("\x01ACTION"):
                text = text[7:].strip("\x01 ")
            bits = (e.get("cheer") or {}).get("bits")
            self.lines = (self.lines + [{"id": e.get("message_id"), "user": e.get("chatter_user_id"), "name": e.get("chatter_user_name") or "",
                                         "color": color if COLOR.fullmatch(color) else "", "text": text[:500],
                                         "tag": self.t("twitch.bits", count=bits) if bits else ""}])[-CHAT_KEPT:]
            self.fresh += 1
        elif kind == "channel.chat.message_delete":
            self.lines = [line for line in self.lines if line["id"] != e.get("message_id")]
        elif kind == "channel.chat.clear_user_messages":
            self.lines = [line for line in self.lines if line["user"] != e.get("target_user_id")]
        elif kind == "channel.chat.clear":
            self.lines = []
        if not self.timer:
            self.timer = asyncio.get_running_loop().call_later(max(self.sent + self.pause - time.monotonic(), 0), self._flush)

    def _flush(self):
        self.timer, self.sent = None, time.monotonic()
        self.pause, self.fresh = CHAT_EVERY * (2 if self.fresh > CHAT_BUSY else 1), 0
        self.publish(self.lines, part="chat")

    @action("marker", "twitch.add_a_stream_marker", icon="bookmark")
    async def marker(self):
        self._need_live()
        await self._call("POST", "/streams/markers", json={"user_id": await self._me()})

    @action("clip", "twitch.create_a_clip", icon="scissors")
    async def clip(self):
        self._need_live()
        await self._call("POST", "/clips", params={"broadcaster_id": await self._me()})

    @action("ad", "twitch.run_an_ad", icon="film", fields=[
        field("length", "twitch.ad_length", kind="select", default=30, choices=[30, 60, 90, 120, 150, 180]),
    ])
    async def ad(self, length=30):
        self._need_live()
        await self._call("POST", "/channels/commercial", json={"broadcaster_id": await self._me(), "length": int(length)})
        self._reread()

    @action("snooze_ad", "twitch.push_the_next_ad_back_5_minutes", icon="timer")
    async def snooze_ad(self):
        self._need_live()
        ads = (await self._call("POST", "/channels/ads/schedule/snooze", params={"broadcaster_id": await self._me()},
                                refused={400: "twitch.no_ad_to_snooze", 429: "twitch.no_snooze_left"}))["data"][0]
        self._set(**self._ads(ads))

    @action("chat", "twitch.send_a_chat_message", icon="chat", fields=[field("text", "twitch.message")])
    async def chat(self, text=""):
        if not str(text).strip():
            raise ValueError(self.t("twitch.type_a_message"))
        me = await self._me()
        sent = (await self._call("POST", "/chat/messages", json={"broadcaster_id": me, "sender_id": me, "message": str(text)}))["data"][0]
        if not sent.get("is_sent"):
            raise RuntimeError((sent.get("drop_reason") or {}).get("message") or self.t("twitch.twitch_refused"))

    @action("moderate", "twitch.moderate", icon="shield", hidden=True, fields=[
        field("what", "twitch.moderate"), field("message", "twitch.message"), field("user", "twitch.channel"),
    ])
    async def moderation(self, what="", message="", user=""):
        me = await self._me()
        ids = {"broadcaster_id": me, "moderator_id": me}
        if what == "delete" and message:
            await self._call("DELETE", "/moderation/chat", params={**ids, "message_id": str(message)})
            self._chat("channel.chat.message_delete", {"message_id": message})
        elif what in ("timeout", "ban") and str(user).isdigit():
            await self._call("POST", "/moderation/bans", params=ids, json={
                "data": {"user_id": str(user), **({"duration": TIMEOUT_SECONDS} if what == "timeout" else {})}})
            self._chat("channel.chat.clear_user_messages", {"target_user_id": user})

    @action("announce", "twitch.send_an_announcement", icon="megaphone", fields=[
        field("text", "twitch.message"),
        field("color", "twitch.color", kind="select", default="primary", choices=COLORS),
    ])
    async def announce(self, text="", color="primary"):
        if not str(text).strip():
            raise ValueError(self.t("twitch.type_a_message"))
        me = await self._me()
        await self._call("POST", "/chat/announcements", params={"broadcaster_id": me, "moderator_id": me},
                         json={"message": str(text).strip()[:500], "color": color if color in dict(COLORS) else "primary"})

    @action("chat_mode", "twitch.toggle_a_chat_mode", icon="lock", active="twitch.{mode}", fields=[
        field("mode", "twitch.chat_mode", kind="select", default="slow", choices=MODE_CHOICES),
    ])
    async def chat_mode(self, mode="slow"):
        if mode not in MODES:
            raise ValueError(self.t("twitch.pick_a_chat_mode"))
        if self.live[mode] is None:
            raise RuntimeError(self.t("twitch.not_connected"))
        me = await self._me()
        chat = (await self._call("PATCH", "/chat/settings", params={"broadcaster_id": me, "moderator_id": me},
                                 json={MODES[mode]: not self.live[mode]}))["data"][0]
        self._set(**{key: bool(chat[name]) for key, name in MODES.items()})

    @action("shield", "twitch.turn_shield_mode_on_or_off", icon="shield", active="twitch.shield")
    async def shield(self):
        if self.live["shield"] is None:
            raise RuntimeError(self.t("twitch.not_connected"))
        me = await self._me()
        now = (await self._call("PUT", "/moderation/shield_mode", params={"broadcaster_id": me, "moderator_id": me},
                                json={"is_active": not self.live["shield"]}))["data"][0]
        self._set(shield=bool(now["is_active"]))

    @action("title", "twitch.change_the_stream_title", icon="type", fields=[field("title", "twitch.title")])
    async def title(self, title=""):
        if not str(title).strip():
            raise ValueError(self.t("twitch.type_a_title"))
        await self._call("PATCH", "/channels", params={"broadcaster_id": await self._me()}, json={"title": str(title).strip()})
        self._set(title=str(title).strip())

    @action("category", "twitch.change_the_category", icon="gamepad", fields=[
        field("game", "twitch.category", kind="remote", url="/p/twitch/categories?query={query}", min_chars=0),
    ])
    async def change_category(self, game="", search=""):
        if not str(game).strip():
            raise ValueError(self.t("twitch.pick_a_category"))
        await self._call("PATCH", "/channels", params={"broadcaster_id": await self._me()}, json={"game_id": str(game).strip()})
        self._reread()

    @action("shoutout", "twitch.shout_out_a_channel", icon="heart", fields=[field("channel", "twitch.channel", help="twitch.shoutout_help")])
    async def shoutout(self, channel=""):
        self._need_live()
        target = await self._user(channel) if str(channel).strip() else self.raider
        if not target:
            raise ValueError(self.t("twitch.nobody_raided_you_yet"))
        me = await self._me()
        await self._call("POST", "/chat/shoutouts", params={"from_broadcaster_id": me, "to_broadcaster_id": target, "moderator_id": me},
                         refused={429: "twitch.shoutout_cooldown"})

    @action("raid", "twitch.start_a_raid", icon="rocket", fields=[field("channel", "twitch.channel")])
    async def raid(self, channel=""):
        target = await self._user(channel)
        await self._call("POST", "/raids", params={"from_broadcaster_id": await self._me(), "to_broadcaster_id": target},
                         refused={404: "twitch.channel_not_found", 409: "twitch.already_raiding", 429: "twitch.too_many_raids"})

    @action("cancel_raid", "twitch.cancel_the_raid", icon="x")
    async def cancel_raid(self):
        await self._call("DELETE", "/raids", params={"broadcaster_id": await self._me()},
                         refused={404: "twitch.no_raid_to_cancel", 429: "twitch.too_many_raids"})

    @action("poll", "twitch.start_a_poll", icon="chart", fields=[
        field("title", "twitch.question"),
        field("choices", "twitch.choices", kind="list", default=[]),
        field("duration", "twitch.poll_length", kind="select", default=60, choices=[30, 60, 120, 180, 300, 600]),
    ])
    async def start_poll(self, title="", choices=(), duration=60):
        title, choices = str(title).strip(), [str(c).strip() for c in choices or [] if str(c).strip()]
        if not 0 < len(title) <= 60 or not 2 <= len(choices) <= 5 or any(len(c) > 25 for c in choices):
            raise ValueError(self.t("twitch.poll_limits"))
        await self._call("POST", "/polls", refused={403: "twitch.affiliates_only"}, json={
            "broadcaster_id": await self._me(), "title": title, "choices": [{"title": c} for c in choices],
            "duration": min(max(int(duration), 15), 1800),
        })

    @action("end_poll", "twitch.end_the_poll", icon="stop")
    async def end_poll(self):
        me = await self._me()
        polls = (await self._call("GET", "/polls", params={"broadcaster_id": me, "first": 1}))["data"]
        if not polls or polls[0].get("status") != "ACTIVE":
            raise RuntimeError(self.t("twitch.no_poll_running"))
        await self._call("PATCH", "/polls", json={"broadcaster_id": me, "id": polls[0]["id"], "status": "TERMINATED"})

    @action("test", "twitch.send_a_test_event", icon="bell", fields=[
        field("kind", "twitch.event", kind="select", default="follow", choices=BANNERS[:5]),
    ])
    def test(self, kind="follow"):
        if kind not in SAMPLES:
            raise ValueError(self.t("twitch.pick_an_event"))
        self._event(*SAMPLES[kind])

    def stream_deck(self, w, wide, high):
        state, keys = self.host.state, wide * high
        if w.get("type") == "twitch.live":
            return keyart.away("twitch") if not self.live["connected"] else {"faces": [
                {"t": "words", "text": str(self.live["viewers"]), "top": self.t("twitch.viewers"), "icon": "eye"} if self.live["live"]
                else {"t": "words", "text": self.t("twitch.off_air"), "icon": "twitch"}]}
        if w.get("type") == "twitch.chat":
            lines = (state.get("twitch_chat") or [])[-keys:]
            if not lines:
                return keyart.away("chat")
            return {"faces": [{"t": "words", "text": m.get("text") or "…", "top": m.get("name") or ""} for m in lines]}
        feed = (state.get("twitch_feed") or [])[::-1][:keys]
        if not feed:
            return keyart.away("bell")
        return {"faces": [{"t": "words", "text": e.get("title") or "", "icon": e.get("icon") if e.get("icon") in keyart.icons() else "bell"} for e in feed]}

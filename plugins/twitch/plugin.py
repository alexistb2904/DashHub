import asyncio
import json
import re
import time
from collections import deque
from datetime import datetime

import aiohttp
from aiohttp import web

from dashhub import i18n, keyart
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
INTERVAL = 30
RETRY = 30
CHECK = 3600
KEEPALIVE = 30
SLACK = 5
BACKOFF = 1
CHAT_EVERY = 0.5
CHAT_KEPT = 50
BLANK = {"connected": False, "live": None, "viewers": None, "title": None, "game": None, "started": None, "uptime": None,
         "followers": None, "slow": None, "emote_only": None, "followers_only": None, "subscribers_only": None,
         "shield": None, "next_ad": None, "ad_at": None, "snoozes": None, "events": False}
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
        dict(type="twitch.events", may=[], label="twitch.events", icon="bell", w=6, h=4, fields=[]),
        dict(type="twitch.chat", may=[], label="twitch.live_chat", icon="chat", w=6, h=6, fields=[]),
    ]
    stream_deck_support = {"twitch.events": "simple", "twitch.chat": "simple"}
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
        self.lock, self.checking = asyncio.Lock(), asyncio.Lock()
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

    def status(self):
        signin = (self.t("twitch.new_permissions_open_and_enter_the_code", url=ACTIVATE, code=self.code) if self.upgrade
                  else self.t("twitch.open_and_enter_the_code", url=ACTIVATE, code=self.code))
        return {
            "ready": None, "setup": self.t("twitch.paste_a_client_id"), "connecting": self.t("twitch.connecting"),
            "starting": self.t("twitch.getting_a_code"), "signin": signin,
            "bad_client": self.t("twitch.unknown_client_id"), "offline": self.t("twitch.cant_reach_twitch"),
            "limited": self.t("twitch.too_many_requests"),
        }.get(self.problem, self.problem)

    def routes(self):
        return [("GET", "categories", self.categories)]

    @property
    def file(self):
        return self.data_dir / "twitch.token.json"

    def _setup(self):
        if self.timer:
            self.timer.cancel()
        self.timer, self.code, self.due, self.checked, self.live = None, "", 0, 0, dict(BLANK)
        self.upgrade, self.listening, self.raider, self.lines, self.sent, self.seen = False, False, None, [], 0, deque(maxlen=200)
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
        self.listening = False
        if not self.token:
            self.problem, self.code = "starting", ""
        self.task = asyncio.create_task(self._session(self.client))

    async def _session(self, client):
        if not self.token:
            await self._device_flow(client)
        if self.token:
            await self._listen()

    async def _device_flow(self, client):
        while True:
            try:
                async with self.http.post(f"{AUTH}/device", data={"client_id": client, "scopes": SCOPES}) as r:
                    if 400 <= r.status < 500:
                        self.problem = "bad_client"
                        return
                    r.raise_for_status()
                    device = await r.json()
                self.code, self.problem = device["user_code"], "signin"
                wait, ends = device.get("interval", 5), time.monotonic() + device.get("expires_in", 1800)
                while time.monotonic() < ends:
                    await asyncio.sleep(wait)
                    async with self.http.post(f"{AUTH}/token", data={
                        "client_id": client, "scopes": SCOPES, "device_code": device["device_code"],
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
        self.token, self.live, self.upgrade = None, dict(BLANK), upgrade
        self.file.unlink(missing_ok=True)
        self._begin()

    async def _refresh(self):
        async with self.http.post(f"{AUTH}/token", data={
            "grant_type": "refresh_token", "refresh_token": self.token["refresh_token"], "client_id": self.token["client_id"],
        }) as r:
            data = await r.json(content_type=None) or {}
        if r.status != 200 or not data.get("access_token"):
            return False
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
            if not set(SCOPES.split()) <= set(data.get("scopes") or []):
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
                raise RuntimeError(self.t(key) if key else (body or {}).get("message")
                                   or self.t("twitch.too_many_requests" if status == 429 else "twitch.twitch_refused"))
            return body

    async def _optional(self, path, **params):
        try:
            return ((await self._call("GET", path, params=params))["data"] or [None])[0]
        except RuntimeError:
            return None

    async def poll(self):
        if not self.token or time.monotonic() < self.due:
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
        channel = (await self._call("GET", "/channels", params=me))["data"][0]
        followers = (await self._call("GET", "/channels/followers", params=me))["total"]
        chat = (await self._call("GET", "/chat/settings", params=me))["data"][0]
        shield = await self._optional("/moderation/shield_mode", **me, moderator_id=me["broadcaster_id"])
        stream = streams[0] if streams else None
        started = stamp(stream["started_at"]) if stream else None
        minutes = max(int(time.time() - started), 0) // 60 if started else 0
        return {
            **BLANK, "connected": True, "live": bool(stream), "viewers": stream["viewer_count"] if stream else 0,
            "title": channel["title"], "game": channel["game_name"], "started": started,
            "uptime": f"{minutes // 60}:{minutes % 60:02d}" if started else None,
            "followers": followers, **{key: bool(chat[name]) for key, name in MODES.items()},
            "shield": bool(shield["is_active"]) if shield else None, "events": self.listening,
            **self._ads(await self._optional("/channels/ads", **me) if stream else None),
        }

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
        self.due = 0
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
        while self.task is asyncio.current_task():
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
                        limit = session.get("keepalive_timeout_seconds") or limit
                        if old:
                            await self._drain(old)
                            old = None
                        else:
                            await self._subscribe(session["id"], me)
                        wait = BACKOFF
                        self._listening(True)
                    elif kind == "session_reconnect":
                        old, ws = ws, await self.http.ws_connect(session["reconnect_url"])
                    elif kind == "notification":
                        self._notification(data)
                    elif kind == "revocation":
                        break
                    await self._check()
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

    async def _subscribe(self, session, me):
        for kind, (version, keys) in SUBS.items():
            try:
                await self._call("POST", "/eventsub/subscriptions", json={
                    "type": kind, "version": version, "condition": {key: me for key in keys},
                    "transport": {"method": "websocket", "session_id": session},
                })
            except RuntimeError as e:
                print(f"twitch: no {kind} events ({e})", flush=True)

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
            if kind.startswith("channel.chat."):
                self._chat(kind, event)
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
            self.lines = (self.lines + [{"id": e.get("message_id"), "user": e.get("chatter_user_id"), "name": e.get("chatter_user_name") or "",
                                         "color": color if COLOR.fullmatch(color) else "", "text": text}])[-CHAT_KEPT:]
        elif kind == "channel.chat.message_delete":
            self.lines = [line for line in self.lines if line["id"] != e.get("message_id")]
        elif kind == "channel.chat.clear_user_messages":
            self.lines = [line for line in self.lines if line["user"] != e.get("target_user_id")]
        elif kind == "channel.chat.clear":
            self.lines = []
        if not self.timer:
            self.timer = asyncio.get_running_loop().call_later(max(self.sent + CHAT_EVERY - time.monotonic(), 0), self._flush)

    def _flush(self):
        self.timer, self.sent = None, time.monotonic()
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
        self.live = {**self.live, **self._ads(ads)}
        self.publish(self.live)

    @action("chat", "twitch.send_a_chat_message", icon="chat", fields=[field("text", "twitch.message")])
    async def chat(self, text=""):
        if not str(text).strip():
            raise ValueError(self.t("twitch.type_a_message"))
        me = await self._me()
        sent = (await self._call("POST", "/chat/messages", json={"broadcaster_id": me, "sender_id": me, "message": str(text)}))["data"][0]
        if not sent.get("is_sent"):
            raise RuntimeError((sent.get("drop_reason") or {}).get("message") or self.t("twitch.twitch_refused"))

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
        self.live = {**self.live, **{key: bool(chat[name]) for key, name in MODES.items()}}
        self.publish(self.live)

    @action("shield", "twitch.turn_shield_mode_on_or_off", icon="shield", active="twitch.shield")
    async def shield(self):
        if self.live["shield"] is None:
            raise RuntimeError(self.t("twitch.not_connected"))
        me = await self._me()
        now = (await self._call("PUT", "/moderation/shield_mode", params={"broadcaster_id": me, "moderator_id": me},
                                json={"is_active": not self.live["shield"]}))["data"][0]
        self.live = {**self.live, "shield": bool(now["is_active"])}
        self.publish(self.live)

    @action("title", "twitch.change_the_stream_title", icon="type", fields=[field("title", "twitch.title")])
    async def title(self, title=""):
        if not str(title).strip():
            raise ValueError(self.t("twitch.type_a_title"))
        await self._call("PATCH", "/channels", params={"broadcaster_id": await self._me()}, json={"title": str(title).strip()})
        self.live = {**self.live, "title": str(title).strip()}
        self.publish(self.live)

    @action("category", "twitch.change_the_category", icon="gamepad", fields=[
        field("search", "twitch.search", help="twitch.search_help"),
        field("game", "twitch.category", kind="remote", url="/p/twitch/categories?query={search}"),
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
        if w.get("type") == "twitch.chat":
            lines = (state.get("twitch_chat") or [])[-keys:]
            if not lines:
                return keyart.away("chat")
            return {"faces": [{"t": "words", "text": m.get("text") or "…", "top": m.get("name") or ""} for m in lines]}
        feed = (state.get("twitch_feed") or [])[::-1][:keys]
        if not feed:
            return keyart.away("bell")
        return {"faces": [{"t": "words", "text": e.get("title") or "", "icon": e.get("icon") if e.get("icon") in keyart.icons() else "bell"} for e in feed]}

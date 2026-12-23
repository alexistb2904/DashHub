import asyncio
import base64
import hashlib
import html
import json
import re
import secrets
import time
from collections import deque
from datetime import datetime
from urllib.parse import urlencode

import aiohttp
from aiohttp import web

from dashhub import keyart
from dashhub.api import Plugin, action, field, preset

API = "https://api.kick.com/public/v1"
AUTH = "https://id.kick.com/oauth"
SCOPES = "channel:read events:subscribe"
EVENTS = ["chat.message.sent", "channel.followed", "channel.subscription.new", "channel.subscription.renewal",
          "channel.subscription.gifts", "kicks.gifted", "livestream.status.updated"]
LOCAL = {"127.0.0.1", "::1"}
INTERVAL = 30
KEY_EVERY = 600
MAX_BODY = 65536
CHAT_EVERY = 0.5
CHAT_KEPT = 50
BLANK = {"connected": False, "live": None, "viewers": None, "title": None, "category": None, "started": None, "uptime": None,
         "subscribers": None, "events": False}
BANNERS = [["follow", "kick.follows"], ["sub", "kick.subs"], ["gift", "kick.gifted_subs"], ["kicks", "kick.kicks"],
           ["stream", "kick.stream_start_and_end"]]
COLOR = re.compile(r"#[0-9A-Fa-f]{6}")
EMOTE = re.compile(r"\[emote:\d+:([^\]]*)\]")
SAMPLES = {
    "follow": ("channel.followed", {"follower": {"username": "Test"}}),
    "sub": ("channel.subscription.renewal", {"subscriber": {"username": "Test"}, "duration": 3}),
    "gift": ("channel.subscription.gifts", {"gifter": {"username": "Test"}, "giftees": [{}, {}, {}]}),
    "kicks": ("kicks.gifted", {"sender": {"username": "Test"}, "gift": {"amount": 100, "message": "Test"}}),
}


class Problem(Exception):
    def __init__(self, key, message):
        super().__init__(message)
        self.key = key


def stamp(value):
    try:
        moment = int(datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None
    return moment if moment > 0 else None


def who(user):
    user = user or {}
    return None if user.get("is_anonymous") else user.get("username")


class Kick(Plugin):
    id = "kick"
    scope = "local"  # its sign-in sends the browser back to localhost, which a remote server never is
    opt_in = True
    name = "kick.name"
    description = "kick.description"
    setup_help = "kick.setup_help"
    icon = "kick"
    interval = INTERVAL
    on_demand = True
    settings = [
        field("client_id", "kick.client_id", help="kick.client_id_help", required=True),
        field("client_secret", "kick.client_secret", kind="secret", help="kick.client_secret_help", required=True),
        field("banners", "kick.banners", kind="multi", default=[kind for kind, _ in BANNERS], choices=BANNERS,
              help="kick.banners_help", quick=True),
    ]
    widgets = [
        dict(type="kick.events", may=[], label="kick.events", icon="bell", w=6, h=4, fields=[]),
        dict(type="kick.chat", may=[], label="kick.live_chat", icon="chat", w=6, h=6, fields=[]),
    ]
    stream_deck_support = {"kick.events": "simple", "kick.chat": "simple"}
    presets = [
        preset("kick.viewers", "eye", "value", w=4, h=2, label="kick.viewers", icon="eye", text="{kick.viewers}"),
        preset("kick.uptime", "timer", "value", w=4, h=2, label="kick.uptime", icon="timer", text="{kick.uptime}"),
        preset("kick.subscribers", "star", "value", w=4, h=2, label="kick.subscribers", icon="star", text="{kick.subscribers}"),
    ]

    async def start(self):
        self.lock, self.pending, self.key, self.key_at = asyncio.Lock(), {}, None, 0
        self.timer, self.lines, self.sent, self.seen = None, [], 0, deque(maxlen=200)
        self._setup()

    async def stop(self):
        if self.timer:
            self.timer.cancel()

    async def configure(self):
        if (self._client(), self._secret()) != (self.client, self.secret):
            self._setup()

    def status(self):
        return {
            "ready": None, "setup": self.t("kick.paste_the_client_id_and_secret"), "connecting": self.t("kick.connecting"),
            "signin": self.t("kick.open_to_sign_in", url=self._url("login"), uri=self._url("callback")),
            "bad_client": self.t("kick.check_the_client_id_and_secret"), "offline": self.t("kick.cant_reach_kick"),
            "limited": self.t("kick.too_many_requests"),
        }.get(self.problem, self.problem)

    def routes(self):
        return [("GET", "login", self.login), ("GET", "callback", self.callback), ("POST", "webhook", self.webhook)]

    @property
    def file(self):
        return self.data_dir / "kick.token.json"

    def _client(self):
        return str(self.config.get("client_id") or "").strip()

    def _secret(self):
        return str(self.config.get("client_secret") or "").strip()

    def _url(self, name):
        return f"http://localhost:{self.host.settings['port']}/p/kick/{name}"

    def _setup(self):
        self.client, self.secret, self.live, self.me, self.subscribed, self.due = self._client(), self._secret(), dict(BLANK), None, False, 0
        try:
            token = json.loads(self.file.read_text("utf-8"))
        except (OSError, ValueError):
            token = None
        self.token = token if self.client and self.secret and token and token.get("client_id") == self.client else None
        if not self.token:
            self.file.unlink(missing_ok=True)
        self.problem = "connecting" if self.token else "signin" if self.client and self.secret else "setup"
        if self.token:
            self.refresh()
        self.publish(self.live)
        self.publish([], part="chat")

    def _save(self, data):
        self.token = {"client_id": self.client, "access_token": data["access_token"],
                      "refresh_token": data.get("refresh_token") or (self.token or {}).get("refresh_token"),
                      "expires_at": time.time() + float(data.get("expires_in") or 3600)}
        self.file.write_text(json.dumps(self.token), "utf-8")

    def _forget(self):
        self.token, self.live, self.me, self.subscribed, self.problem = None, dict(BLANK), None, False, "signin"
        self.file.unlink(missing_ok=True)

    async def _grant(self, **form):
        async with self.http.post(f"{AUTH}/token", data={**form, "client_id": self.client, "client_secret": self.secret}) as r:
            data = await r.json(content_type=None) or {}
        if r.status in (400, 401) and form["grant_type"] == "authorization_code":
            raise Problem("bad_client", self.t("kick.check_the_client_id_and_secret"))
        if r.status != 200 or not data.get("access_token"):
            return False
        self._save(data)
        return True

    async def _call(self, method, path, **kw):
        for retry in (True, False):
            if not self.token:
                raise Problem(self.problem, self.t("kick.sign_in_first"))
            async with self.lock:
                if self.token["expires_at"] < time.time() + 60 and not await self._grant(
                        grant_type="refresh_token", refresh_token=self.token["refresh_token"]):
                    self._forget()
                    raise Problem("signin", self.t("kick.sign_in_again"))
            used = self.token["access_token"]
            async with self.http.request(method, API + path, headers={"Authorization": f"Bearer {used}"}, **kw) as r:
                status = r.status
                body = await r.json(content_type=None) if status != 204 else None
            if status == 401:
                async with self.lock:
                    if retry and self.token and (self.token["access_token"] != used or await self._grant(
                            grant_type="refresh_token", refresh_token=self.token["refresh_token"])):
                        continue
                    self._forget()
                raise Problem("signin", self.t("kick.sign_in_again"))
            if status == 429:
                self.due = time.monotonic() + 60
                raise Problem("limited", self.t("kick.too_many_requests"))
            if status >= 400:
                raise RuntimeError((body or {}).get("message") or self.t("kick.kick_refused"))
            return body

    async def poll(self):
        if not self.token or time.monotonic() < self.due:
            return None
        self.due = time.monotonic() + INTERVAL - 1
        try:
            self.live, self.problem = await self._read(), "ready"
            if not self.subscribed:
                await self._subscribe()
                self.live["events"] = self.subscribed
        except Problem as e:
            self.live, self.problem = dict(BLANK), e.key
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            self.live, self.problem = dict(BLANK), "offline"
        except RuntimeError as e:
            self.live, self.problem = dict(BLANK), str(e)
        return self.live

    async def _read(self):
        channel = ((await self._call("GET", "/channels")).get("data") or [None])[0]
        if not channel:
            raise RuntimeError(self.t("kick.kick_refused"))
        self.me = channel.get("broadcaster_user_id")
        stream = channel.get("stream") or {}
        live = bool(stream.get("is_live"))
        started = stamp(stream.get("start_time")) if live else None
        minutes = max(int(time.time() - started), 0) // 60 if started else 0
        return {
            **BLANK, "connected": True, "live": live, "viewers": (stream.get("viewer_count") or 0) if live else 0,
            "title": channel.get("stream_title"), "category": (channel.get("category") or {}).get("name"), "started": started,
            "uptime": f"{minutes // 60}:{minutes % 60:02d}" if started else None,
            "subscribers": channel.get("active_subscribers_count"), "events": self.subscribed,
        }

    async def _subscribe(self):
        have = {s.get("event") for s in (await self._call("GET", "/events/subscriptions")).get("data") or []
                if s.get("method") == "webhook" and str(s.get("broadcaster_user_id")) == str(self.me)}
        missing = [name for name in EVENTS if name not in have]
        if missing:
            made = (await self._call("POST", "/events/subscriptions", json={
                "broadcaster_user_id": self.me, "method": "webhook", "events": [{"name": n, "version": 1} for n in missing],
            })).get("data") or []
            for item in made:
                if item.get("error"):
                    print(f"kick: no {item.get('name')} events ({item['error']})", flush=True)
        self.subscribed = True

    async def login(self, req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        if not (self.client and self.secret):
            return self._page(self.t("kick.paste_the_client_id_and_secret"), 400)
        verifier, state = secrets.token_urlsafe(64), secrets.token_urlsafe(16)
        self.pending = {state: verifier}
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        raise web.HTTPFound(f"{AUTH}/authorize?" + urlencode({
            "response_type": "code", "client_id": self.client, "redirect_uri": self._url("callback"), "scope": SCOPES,
            "code_challenge": challenge, "code_challenge_method": "S256", "state": state,
        }))

    async def callback(self, req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        verifier = self.pending.pop(req.query.get("state", ""), None)
        if verifier is None:
            return self._page(self.t("kick.sign_in_expired"), 400)
        if not req.query.get("code"):
            return self._page(self.t("kick.sign_in_canceled"), 400)
        try:
            granted = await self._grant(grant_type="authorization_code", code=req.query["code"],
                                        redirect_uri=self._url("callback"), code_verifier=verifier)
        except Problem as e:
            self.problem = e.key
            return self._page(str(e), 400)
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            granted = False
        if not granted:
            self.problem = "offline"
            return self._page(self.t("kick.cant_reach_kick"), 502)
        self.problem, self.due, self.subscribed = "connecting", 0, False
        self.refresh()
        return self._page(self.t("kick.signed_in_close_tab"))

    def _page(self, text, status=200):
        return web.Response(text=f'<!doctype html><meta charset="utf-8"><title>DashHub</title>'
                                 f'<p style="font:16px system-ui">{html.escape(text)}</p>', content_type="text/html", status=status)

    async def _public_key(self, fresh):
        if self.key is None or fresh and time.monotonic() > self.key_at:
            async with self.http.get(f"{API}/public-key") as r:
                r.raise_for_status()
                text = await r.text()
            try:
                text = (json.loads(text).get("data") or {}).get("public_key") or text
            except ValueError:
                pass
            from cryptography.hazmat.primitives import serialization

            self.key, self.key_at = serialization.load_pem_public_key(text.encode()), time.monotonic() + KEY_EVERY
        return self.key

    async def _genuine(self, headers, body):
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding

        try:
            signature = base64.b64decode(headers.get("Kick-Event-Signature", ""), validate=True)
        except ValueError:
            return False
        signed = f"{headers.get('Kick-Event-Message-Id', '')}.{headers.get('Kick-Event-Message-Timestamp', '')}.".encode() + body
        for fresh in (False, True):
            try:
                (await self._public_key(fresh)).verify(signature, signed, padding.PKCS1v15(), hashes.SHA256())
                return True
            except InvalidSignature:
                continue
        return False

    async def webhook(self, req):
        if (req.content_length or 0) > MAX_BODY:
            raise web.HTTPRequestEntityTooLarge(max_size=MAX_BODY, actual_size=req.content_length)
        body = await req.read()
        try:
            genuine = await self._genuine(req.headers, body)
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            raise web.HTTPServiceUnavailable()
        if not genuine:
            raise web.HTTPForbidden()
        message = req.headers.get("Kick-Event-Message-Id", "")
        if message not in self.seen:
            self.seen.append(message)
            try:
                event = json.loads(body)
            except ValueError:
                raise web.HTTPBadRequest()
            mine = str((event.get("broadcaster") or {}).get("user_id")) == str(self.me)
            if mine:
                self._handle(req.headers.get("Kick-Event-Type", ""), event)
        return web.Response(status=200)

    def _handle(self, kind, event):
        try:
            if kind == "chat.message.sent":
                self._chat(event)
            else:
                self._event(kind, event)
        except Exception as e:
            print(f"kick: unreadable {kind} event ({type(e).__name__})", flush=True)

    def _show(self, kind, icon, title, body=""):
        shown = self.config.get("banners")
        self.record(icon, title, body or "", banner=shown is None or kind in shown)

    def _event(self, kind, e):
        someone = self.t("kick.someone")
        if kind == "channel.followed":
            self._show("follow", "user-add", self.t("kick.name_followed", name=who(e.get("follower")) or someone))
        elif kind in ("channel.subscription.new", "channel.subscription.renewal"):
            name, months = who(e.get("subscriber")) or someone, e.get("duration") or 1
            self._show("sub", "star", self.t("kick.name_subscribed_for_months", name=name, months=months) if months > 1
                       else self.t("kick.name_subscribed", name=name))
        elif kind == "channel.subscription.gifts":
            name, count = who(e.get("gifter")) or someone, len(e.get("giftees") or []) or 1
            self._show("gift", "gift", self.t("kick.name_gifted_subs", name=name, count=count) if count > 1
                       else self.t("kick.name_gifted_a_sub", name=name))
        elif kind == "kicks.gifted":
            gift = e.get("gift") or {}
            self._show("kicks", "coin", self.t("kick.name_sent_kicks", name=who(e.get("sender")) or someone, count=gift.get("amount") or 0),
                       gift.get("message"))
        elif kind == "livestream.status.updated":
            self._show("stream", "broadcast" if e.get("is_live") else "power",
                       self.t("kick.youre_live" if e.get("is_live") else "kick.stream_ended"))
            self.due = 0
            self.refresh()

    def _chat(self, e):
        sender = e.get("sender") or {}
        color = (sender.get("identity") or {}).get("username_color") or ""
        self.lines = (self.lines + [{"id": e.get("message_id"), "name": sender.get("username") or "",
                                     "color": color if COLOR.fullmatch(color) else "",
                                     "text": EMOTE.sub(r"\1", e.get("content") or "")}])[-CHAT_KEPT:]
        if not self.timer:
            self.timer = asyncio.get_running_loop().call_later(max(self.sent + CHAT_EVERY - time.monotonic(), 0), self._flush)

    def _flush(self):
        self.timer, self.sent = None, time.monotonic()
        self.publish(self.lines, part="chat")

    @action("test", "kick.send_a_test_event", icon="bell", fields=[
        field("kind", "kick.event", kind="select", default="follow", choices=BANNERS[:4]),
    ])
    def test(self, kind="follow"):
        if kind not in SAMPLES:
            raise ValueError(self.t("kick.pick_an_event"))
        self._event(*SAMPLES[kind])

    def stream_deck(self, w, wide, high):
        state, keys = self.host.state, wide * high
        if w.get("type") == "kick.chat":
            lines = (state.get("kick_chat") or [])[-keys:]
            if not lines:
                return keyart.away("chat")
            return {"faces": [{"t": "words", "text": m.get("text") or "…", "top": m.get("name") or ""} for m in lines]}
        feed = (state.get("kick_feed") or [])[::-1][:keys]
        if not feed:
            return keyart.away("bell")
        return {"faces": [{"t": "words", "text": e.get("title") or "", "icon": e.get("icon") if e.get("icon") in keyart.icons() else "bell"} for e in feed]}

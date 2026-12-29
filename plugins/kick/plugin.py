import asyncio
import base64
import contextlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from collections import deque
from datetime import datetime
from urllib.parse import urlencode

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.toolkit import setup_page
from dashhub.api import Plugin, action, field, preset, read_capped

API = "https://api.kick.com/public/v1"
AUTH = "https://id.kick.com/oauth"
SIGN_IN = "https://id.kick.com https://kick.com"
FIRST_SCOPES = "channel:read events:subscribe"
SCOPES = f"{FIRST_SCOPES} channel:write chat:write channel:rewards:read channel:rewards:write moderation:ban moderation:chat_message:manage"
MODERATION = {"moderation:ban", "moderation:chat_message:manage"}
# Each event with a field only its body has: Kick signs the body and not the header that names the event.
EVENTS = {"chat.message.sent": "content", "channel.followed": "follower", "channel.subscription.new": "subscriber",
          "channel.subscription.renewal": "subscriber", "channel.subscription.gifts": "giftees", "kicks.gifted": "gift",
          "livestream.status.updated": "is_live", "livestream.metadata.updated": "metadata", "channel.reward.redemption.updated": "reward"}
REFUSED = (400, 401, 403)
INTERVAL = 30
LONGEST = 300
SUBSCRIBE_EVERY = 3600
SUBSCRIBE_RETRY = 600
TEST_WAIT = 30
TREND_EVERY = 60
TREND_KEPT = 60
TIMEOUT_MINUTES = 10
# The door for Kick's events listens this far from DashHub's own port and answers nothing else, so a tunnel to it exposes nothing of DashHub.
DOOR = 40
CLIENT = re.compile(r"[\w-]{8,128}", re.ASCII)
TAILSCALE = [os.path.join(os.environ.get(v) or "", "Tailscale", "tailscale.exe") for v in ("ProgramFiles", "LOCALAPPDATA")] + [
    "/Applications/Tailscale.app/Contents/MacOS/Tailscale", "/opt/homebrew/bin/tailscale", "/usr/local/bin/tailscale"]
# Funnel makes a whole port public, and these are the only ones it takes.
FUNNEL_PORTS = (443, 8443, 10000)
KEY_EVERY = 600
LATE = 300
MAX_BODY = 65536
CHAT_EVERY = 0.5
CHAT_BUSY = 5
CHAT_KEPT = 40
BLANK = {"connected": False, "live": None, "viewers": None, "title": None, "category": None, "started": None, "uptime": None,
         "subscribers": None, "events": False, "heard": False, "moderate": False, "trend": []}
BANNERS = [["follow", "kick.follows"], ["sub", "kick.subs"], ["gift", "kick.gifted_subs"], ["kicks", "kick.kicks"],
           ["reward", "kick.channel_rewards"], ["stream", "kick.stream_start_and_end"]]
COLOR = re.compile(r"#[0-9A-Fa-f]{6}")
EMOTE = re.compile(r"\[emote:\d+:([^\]]*)\]")
SAMPLES = {
    "follow": ("channel.followed", {"follower": {"username": "Test"}}),
    "sub": ("channel.subscription.renewal", {"subscriber": {"username": "Test"}, "duration": 3}),
    "gift": ("channel.subscription.gifts", {"gifter": {"username": "Test"}, "giftees": [{}, {}, {}]}),
    "kicks": ("kicks.gifted", {"sender": {"username": "Test"}, "gift": {"amount": 100, "message": "Test"}}),
    "reward": ("channel.reward.redemption.updated", {"redeemer": {"username": "Test"}, "reward": {"title": "Test"}, "status": "pending"}),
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


def command(path):
    return f'& "{path}"' if sys.platform == "win32" else f'"{path}"' if " " in path else path


def funnel_port(serve):
    configs = [serve, *(serve.get("Foreground") or {}).values()]
    for port in FUNNEL_PORTS:
        shared = {path for c in configs for name, site in (c.get("Web") or {}).items() if name.endswith(f":{port}") for path in site.get("Handlers") or {}}
        public = any(on and name.endswith(f":{port}") for c in configs for name, on in (c.get("AllowFunnel") or {}).items())
        if not any(str(port) in (c.get("TCP") or {}) for c in configs) or shared and (public or shared == {"/kick"}):
            return port
    return None


def ask_tailscale(path, *words):
    ran = subprocess.run([path, *words, "--json"], capture_output=True, stdin=subprocess.DEVNULL, timeout=5,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return json.loads(ran.stdout)


def find_tunnel(port):
    found = shutil.which("tailscale")
    path = found or next((p for p in TAILSCALE if os.path.isfile(p)), None)
    missing = "signin" if path else None
    if path:
        try:
            status = ask_tailscale(path, "status")
            name = str((status.get("Self") or {}).get("DNSName") or "").rstrip(".") if status.get("BackendState") == "Running" else ""
            public = funnel_port(ask_tailscale(path, "serve", "status")) if name else None
        except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
            name = ""
        if name and public:
            run = f"{'tailscale' if found else command(path)} funnel"
            return ("tailscale", f"{run} --bg --https={public} --set-path=/kick http://127.0.0.1:{port}",
                    f"https://{name}{'' if public == 443 else f':{public}'}/kick", f"{run} --https={public} --set-path=/kick off")
        missing = "full" if name else "signin"
    if shutil.which("cloudflared"):
        return "cloudflared", f"cloudflared tunnel --url http://127.0.0.1:{port}", "", ""
    return missing and (missing, "", "", "")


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
    scopes = SCOPES.split()
    test_wait = TEST_WAIT
    settings = [
        field("client_id", "kick.client_id", help="kick.client_id_help", required=True),
        field("client_secret", "kick.client_secret", kind="secret", help="kick.client_secret_help", required=True),
        field("banners", "kick.banners", kind="multi", default=[kind for kind, _ in BANNERS], choices=BANNERS,
              help="kick.banners_help", quick=True),
        field("events", "kick.receive_events", kind="bool", default=False, help="kick.receive_events_help"),
    ]
    widgets = [
        dict(type="kick.live", may=[], label="kick.live_card", icon="broadcast", w=6, h=4, fields=[
            field("trend", "kick.show_trend", kind="bool", default=True),
        ]),
        dict(type="kick.events", may=[], label="kick.events", icon="bell", w=6, h=4, fields=[]),
        dict(type="kick.chat", may=["kick.chat", "kick.moderate"], label="kick.live_chat", icon="chat", w=6, h=6, fields=[
            field("write", "kick.write_from_tile", kind="bool", default=True),
        ]),
    ]
    stream_deck_support = {"kick.live": "simple", "kick.events": "simple", "kick.chat": "simple"}
    presets = [
        preset("kick.viewers", "eye", "value", w=4, h=2, label="kick.viewers", icon="eye", text="{kick.viewers}"),
        preset("kick.uptime", "timer", "value", w=4, h=2, label="kick.uptime", icon="timer", text="{kick.uptime}"),
        preset("kick.subscribers", "star", "value", w=4, h=2, label="kick.subscribers", icon="star", text="{kick.subscribers}"),
    ]

    async def start(self):
        self.lock, self.pending, self.key, self.key_at = asyncio.Lock(), {}, None, 0
        self.timer, self.lines, self.sent, self.seen = None, [], 0, deque(maxlen=2000)
        self.fresh, self.pause, self.trend, self.trend_at, self.redeemed = 0, CHAT_EVERY, [], 0, deque(maxlen=200)
        self.door, self.tunnel, self.tunnel_due = None, None, 0
        self._setup()
        await self._open_door()

    async def stop(self):
        if self.timer:
            self.timer.cancel()
        await self._close_door()

    async def configure(self):
        if (self._client(), self._secret()) != (self.client, self.secret):
            self._setup()
        await self._open_door()

    async def _open_door(self):
        self.door_problem = None
        if not self.config.get("events"):
            return await self._close_door()
        if self.door:
            return
        app = web.Application()
        app.router.add_post("/{tail:.*}", self.webhook)
        self.door = web.AppRunner(app, access_log=None)
        self.keeper = asyncio.create_task(self._keep_subscribed())
        await self.door.setup()
        try:
            await web.TCPSite(self.door, "127.0.0.1", self._door_port()).start()
        except OSError:
            await self._close_door()
            self.door_problem = self.t("kick.port_taken", port=self._door_port())

    async def _close_door(self):
        door, self.door = self.door, None
        if door:
            self.keeper.cancel()
            self.heard_at = None
            await door.cleanup()

    async def _keep_subscribed(self):
        while True:
            if self.token and time.monotonic() >= self.subscribe_due:
                with contextlib.suppress(Problem, RuntimeError, aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
                    await self._me()
                    await self._subscribe()
            await asyncio.sleep(SUBSCRIBE_RETRY)

    def _door_port(self):
        return self.host.settings["port"] + DOOR

    def status(self):
        if self.problem == "ready":
            if self.door_problem:
                return "error", self.door_problem
            return "ok", self.t("kick.signed_in" if self.heard_at else "kick.signed_in_quiet" if self.token.get("heard") else "kick.signed_in_no_events",
                                setup=self._url("setup"))
        return "warn", {
            "setup": self.t("kick.open_the_setup_page", setup=self._url("setup")), "connecting": self.t("kick.connecting"),
            "signin": self.t("kick.open_to_sign_in", url=self._url("login"), uri=self._url("callback")),
            "bad_client": self.t("kick.check_the_client_id_and_secret"), "offline": self.t("kick.cant_reach_kick"),
            "limited": self.t("kick.too_many_requests"),
        }.get(self.problem, self.problem)

    def routes(self):
        return [("GET", "setup", self.setup_get), ("POST", "setup", self.setup_post), ("GET", "login", self.login),
                ("GET", "callback", self.callback), ("POST", "webhook", self.webhook), ("GET", "categories", self.categories),
                ("GET", "rewards", self.rewards)]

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
        self.client, self.secret, self.live, self.me, self.slug = self._client(), self._secret(), dict(BLANK), None, ""
        self.subscribed, self.subscribe_due, self.due, self.misses, self.tested, self.heard_at = False, 0, 0, 0, None, None
        try:
            token = json.loads(self.file.read_text("utf-8"))
        except (OSError, ValueError):
            token = None
        self.token = token if self.client and self.secret and token and token.get("client_id") == self.client else None
        if not self.token:
            self.file.unlink(missing_ok=True)
        self.problem = "connecting" if self.token else "signin" if self.client and self.secret else "setup"
        if self.token:
            self.me = self.token.get("me")
            self.refresh()
        self.publish(self.live)
        self._clear_chat()

    def _clear_chat(self):
        self.lines, self.held = [], False
        self.publish([], part="chat")

    def _save(self, data):
        self.token = {"client_id": self.client, "access_token": data["access_token"],
                      "refresh_token": data.get("refresh_token") or (self.token or {}).get("refresh_token"),
                      "scope": data.get("scope") or (self.token or {}).get("scope"), "heard": (self.token or {}).get("heard", False),
                      "me": self.me, "expires_at": time.time() + float(data.get("expires_in") or 3600)}
        self._write()

    def _write(self):
        self.file.write_text(json.dumps(self.token), "utf-8")

    def _forget(self):
        self.token, self.live, self.me, self.subscribed, self.subscribe_due, self.problem = None, dict(BLANK), None, False, 0, "signin"
        self.file.unlink(missing_ok=True)
        self.publish(self.live)

    def _allowed(self, *scopes):
        return set(scopes) <= set(((self.token or {}).get("scope") or FIRST_SCOPES).split())

    def _need(self, *scopes):
        if self.token and not self._allowed(*scopes):
            raise RuntimeError(self.t("kick.sign_in_again_for_this"))

    async def _grant(self, **form):
        async with self.http.post(f"{AUTH}/token", data={**form, "client_id": self.client, "client_secret": self.secret}) as r:
            data = await r.json(content_type=None) or {}
        if r.status in REFUSED:
            if form["grant_type"] == "authorization_code":
                raise Problem("bad_client", self.t("kick.check_the_client_id_and_secret"))
            return False
        if r.status != 200 or not data.get("access_token"):
            raise aiohttp.ClientError("no token")
        self._save(data)
        return True

    async def _call(self, method, path, refused=None, **kw):
        for retry in (True, False):
            if not self.token:
                raise Problem(self.problem, self.t("kick.sign_in_first"))
            async with self.lock:
                if self.token["expires_at"] < time.time() + 60 and not await self._grant(
                        grant_type="refresh_token", refresh_token=self.token["refresh_token"]):
                    self._forget()
                    raise Problem("signin", self.t("kick.sign_in_again"))
            used = self.token["access_token"]
            async with self.http.request(method, path if path.startswith("http") else API + path, headers={"Authorization": f"Bearer {used}"}, **kw) as r:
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
                key = (refused or {}).get(status)
                raise RuntimeError(self.t(key) if key else (body or {}).get("message") or self.t("kick.kick_refused"))
            return body

    async def poll(self):
        if self.held and self._uses("kick.chat", "kick_chat"):
            self.held = False
            self.publish(self.lines, part="chat")
        if not self.token or time.monotonic() < self.due:
            return None
        self.due = time.monotonic() + INTERVAL - 1
        try:
            self.live, self.problem, self.misses = await self._read(), "ready", 0
            if time.monotonic() >= self.subscribe_due:
                await self._subscribe()
                self.live["events"] = self.subscribed
        except Problem as e:
            self.live, self.problem = dict(BLANK), e.key
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            self.live, self.problem, self.misses = dict(BLANK), "offline", self.misses + 1
            self.due = time.monotonic() + min(INTERVAL * 2 ** self.misses, LONGEST) - 1
        except RuntimeError as e:
            self.live, self.problem = dict(BLANK), str(e)
        return self.live

    async def _read(self):
        channel = ((await self._call("GET", "/channels")).get("data") or [None])[0]
        if not channel:
            raise RuntimeError(self.t("kick.kick_refused"))
        self.me, self.slug = channel.get("broadcaster_user_id"), str(channel.get("slug") or "")
        if self.token and self.token.get("me") != self.me:
            self.token["me"] = self.me
            self._write()
            self._clear_chat()
        stream = channel.get("stream") or {}
        live = bool(stream.get("is_live"))
        viewers = (stream.get("viewer_count") or 0) if live else 0
        started = stamp(stream.get("start_time")) if live else None
        minutes = max(int(time.time() - started), 0) // 60 if started else 0
        return {
            **BLANK, "connected": True, "live": live, "viewers": viewers,
            "title": channel.get("stream_title"), "category": (channel.get("category") or {}).get("name"), "started": started,
            "uptime": f"{minutes // 60}:{minutes % 60:02d}" if started else None,
            "subscribers": channel.get("active_subscribers_count"), "events": self.subscribed,
            "heard": bool(self.token and self.token.get("heard")), "moderate": self._allowed(*MODERATION), "trend": self._trend(viewers if live else None),
        }

    def _trend(self, viewers):
        now = time.monotonic()
        if viewers is None:
            self.trend, self.trend_at = [], 0
        elif now >= self.trend_at:
            self.trend, self.trend_at = [*self.trend, viewers][-TREND_KEPT:], now + TREND_EVERY
        return self.trend

    async def _me(self):
        if self.me is None:
            await self._read()
        return self.me

    def _set(self, **values):
        self.live = {**self.live, **values}
        if self.live["connected"]:
            self.publish(self.live)

    # Kick drops a subscription after a day of failures and whenever webhooks are turned off in the app, so they are looked at again.

    async def _subscribe(self):
        self.subscribe_due = time.monotonic() + SUBSCRIBE_RETRY
        try:
            have = {s.get("event") for s in (await self._call("GET", "/events/subscriptions")).get("data") or []
                    if s.get("method") == "webhook" and str(s.get("broadcaster_user_id")) == str(self.me)}
            missing = [name for name in EVENTS if name not in have]
            made = (await self._call("POST", "/events/subscriptions", json={
                "broadcaster_user_id": self.me, "method": "webhook", "events": [{"name": n, "version": 1} for n in missing],
            })).get("data") or [] if missing else []
        except (RuntimeError, aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError) as e:
            self.subscribed = False
            print(f"kick: events not subscribed ({type(e).__name__})", flush=True)
            return
        for item in made:
            if item.get("error"):
                print(f"kick: no {item.get('name')} events ({item['error']})", flush=True)
        self.subscribed, self.subscribe_due = True, time.monotonic() + SUBSCRIBE_EVERY

    async def setup_get(self, req):
        setup_page.local(req)
        from .setup import main

        if self.config.get("events") and time.monotonic() >= self.tunnel_due:
            self.tunnel, self.tunnel_due = await asyncio.to_thread(find_tunnel, self._door_port()), time.monotonic() + 30
        body = main(self, req.query.get("error", ""))
        # Saving goes on to Kick's sign-in, and a browser holds the pages a form leads to against its policy.
        return setup_page.response(body if req.query.get("part") else setup_page.document(self.t("kick.setup_title"), body), SIGN_IN)

    async def setup_post(self, req):
        do, client, secret = await setup_page.posted(req, "do", "client_id", "client_secret")
        error = ""
        if do == "save":
            if not CLIENT.fullmatch(client) or not CLIENT.fullmatch(secret or self._secret()):
                raise web.HTTPSeeOther("/p/kick/setup?error=client_id")
            await self.host.set_config(self.id, {"client_id": client, "client_secret": secret})
            raise web.HTTPSeeOther("/p/kick/login")
        if do in ("events_on", "events_off"):
            self.tested, self.tunnel_due = None, 0
            await self.host.set_config(self.id, {"events": do == "events_on"})
        elif do == "test" and self.token:
            try:
                await self._me()
                await self._subscribe()
                self.tested = time.monotonic()
                await self.chat(self.t("kick.test_message"))
            except (Problem, RuntimeError, aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
                self.tested, error = None, "?error=test"
        raise web.HTTPSeeOther(f"/p/kick/setup{error}")

    async def login(self, req):
        setup_page.local(req)
        if not (self.client and self.secret):
            raise web.HTTPFound("/p/kick/setup")
        (verifier, challenge), state = setup_page.pkce(), secrets.token_urlsafe(16)
        self.pending = {state: verifier}
        raise web.HTTPFound(f"{AUTH}/authorize?" + urlencode({
            "response_type": "code", "client_id": self.client, "redirect_uri": self._url("callback"), "scope": SCOPES,
            "code_challenge": challenge, "code_challenge_method": "S256", "state": state,
        }))

    async def callback(self, req):
        setup_page.local(req)
        verifier, error = self.pending.pop(req.query.get("state", ""), None), ""
        if verifier is None or not req.query.get("code"):
            raise web.HTTPSeeOther(f"/p/kick/setup?error={'expired' if verifier is None else 'canceled'}")
        try:
            await self._grant(grant_type="authorization_code", code=req.query["code"], redirect_uri=self._url("callback"), code_verifier=verifier)
            self.me, self.problem, self.due, self.subscribe_due = None, "connecting", 0, 0
            self.host.set_state(self.id, await self.poll())
        except Problem as e:
            self.problem, error = e.key, "?error=client_id"
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            error = "?error=offline"
        raise web.HTTPSeeOther(f"/p/kick/setup{error}")

    async def _picker(self, req, read):
        if req.get("role") == "view":
            raise web.HTTPForbidden()
        try:
            found = (await read).get("data") or []
        except (Problem, RuntimeError, aiohttp.ClientError, asyncio.TimeoutError) as e:
            raise web.HTTPServiceUnavailable(text=str(e) or self.t("kick.cant_reach_kick"))
        return found

    async def categories(self, req):
        query = req.query.get("query", "").strip()[:100]
        found = await self._picker(req, self._call("GET", "/categories", params={"q": query})) if query else []
        return web.json_response([{"value": str(c["id"]), "label": c["name"]} for c in found[:50]])

    async def rewards(self, req):
        found = await self._picker(req, self._call("GET", "/channels/rewards"))
        return web.json_response([{"value": r["id"], "label": r["title"]} for r in found])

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
        body = await read_capped(req, MAX_BODY)
        if len(body) > MAX_BODY:
            raise web.HTTPRequestEntityTooLarge(max_size=MAX_BODY, actual_size=len(body))
        try:
            genuine = await self._genuine(req.headers, body)
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            raise web.HTTPServiceUnavailable()
        if not genuine:
            raise web.HTTPForbidden()
        sent = stamp(req.headers.get("Kick-Event-Message-Timestamp"))
        if sent is None or abs(time.time() - sent) > LATE:
            raise web.HTTPForbidden()
        if self.token and self.me is None:
            raise web.HTTPServiceUnavailable()
        message, kind = req.headers.get("Kick-Event-Message-Id", ""), req.headers.get("Kick-Event-Type", "")
        if message not in self.seen:
            self.seen.append(message)
            try:
                event = json.loads(body)
            except ValueError:
                raise web.HTTPBadRequest()
            mine = self.token and str((event.get("broadcaster") or {}).get("user_id")) == str(self.me)
            if mine and EVENTS.get(kind) in event:
                self.heard_at = time.monotonic()
                if not self.token.get("heard"):
                    self.token["heard"] = True
                    self._write()
                    self._set(heard=True)
                self._handle(kind, event)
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
        elif kind == "channel.reward.redemption.updated":
            if e.get("status") != "rejected" and (e.get("id") is None or e["id"] not in self.redeemed):
                self.redeemed.append(e.get("id"))
                self._show("reward", "sparkle", self.t("kick.name_redeemed_reward", name=who(e.get("redeemer")) or someone,
                                                       reward=(e.get("reward") or {}).get("title") or ""), e.get("user_input"))
        elif kind == "livestream.metadata.updated":
            about = e.get("metadata") or {}
            if "title" in about:
                self._set(title=about["title"], category=(about.get("category") or {}).get("name"))
        elif kind == "livestream.status.updated":
            self._show("stream", "broadcast" if e.get("is_live") else "power",
                       self.t("kick.youre_live" if e.get("is_live") else "kick.stream_ended"))
            self.due = 0
            self.refresh()

    def _chat(self, e):
        sender = e.get("sender") or {}
        color = (sender.get("identity") or {}).get("username_color") or ""
        self.lines = (self.lines + [{"id": e.get("message_id"), "user": sender.get("user_id"), "name": sender.get("username") or "",
                                     "color": color if COLOR.fullmatch(color) else "",
                                     "text": EMOTE.sub(r"\1", e.get("content") or "")[:500], "tag": ""}])[-CHAT_KEPT:]
        self.fresh += 1
        self._soon()

    def _soon(self):
        if not self.timer:
            self.timer = asyncio.get_running_loop().call_later(max(self.sent + self.pause - time.monotonic(), 0), self._flush)

    def _uses(self, *words):
        usage = getattr(self.host, "usage", None)
        return usage is None or usage.shows(self.id, *words)

    def _flush(self):
        self.timer, self.sent = None, time.monotonic()
        self.pause, self.fresh = CHAT_EVERY * (2 if self.fresh > CHAT_BUSY else 1), 0
        self.held = not self._uses("kick.chat", "kick_chat")
        if not self.held:
            self.publish(self.lines, part="chat")

    @action("chat", "kick.send_a_chat_message", icon="chat", fields=[field("text", "kick.message")])
    async def chat(self, text=""):
        if not str(text).strip():
            raise ValueError(self.t("kick.type_a_message"))
        self._need("chat:write")
        sent = (await self._call("POST", "/chat", json={
            "broadcaster_user_id": await self._me(), "content": str(text).strip()[:500], "type": "user"})).get("data") or {}
        if sent.get("is_sent") is False:
            raise RuntimeError(self.t("kick.kick_refused"))

    @action("moderate", "kick.moderate", icon="shield", hidden=True, fields=[
        field("what", "kick.moderate"), field("message", "kick.message"), field("user", "kick.moderate"),
    ])
    async def moderation(self, what="", message="", user=""):
        self._need(*MODERATION)
        if what == "delete" and re.fullmatch(r"[\w-]{1,80}", str(message)):
            await self._call("DELETE", f"/chat/{message}")
            self.lines = [line for line in self.lines if line["id"] != message]
        elif what in ("timeout", "ban") and str(user).isdigit():
            await self._call("POST", "/moderation/bans", json={
                "broadcaster_user_id": await self._me(), "user_id": int(user), **({"duration": TIMEOUT_MINUTES} if what == "timeout" else {})})
            self.lines = [line for line in self.lines if str(line["user"]) != str(user)]
        self._soon()

    @action("title", "kick.change_the_stream_title", icon="type", fields=[field("title", "kick.title")])
    async def title(self, title=""):
        if not str(title).strip():
            raise ValueError(self.t("kick.type_a_title"))
        self._need("channel:write")
        await self._call("PATCH", "/channels", json={"stream_title": str(title).strip()})
        self._set(title=str(title).strip())

    @action("category", "kick.change_the_category", icon="gamepad", fields=[
        field("category", "kick.category", kind="remote", url="/p/kick/categories?query={query}"),
    ])
    async def change_category(self, category=""):
        if not str(category).strip().isdigit():
            raise ValueError(self.t("kick.pick_a_category"))
        self._need("channel:write")
        await self._call("PATCH", "/channels", json={"category_id": int(category)})
        self.due = 0
        self.refresh()

    @action("add_reward", "kick.create_a_reward", icon="gift", fields=[
        field("title", "kick.reward_title"), field("cost", "kick.reward_cost", kind="number", default=500, min=1),
    ])
    async def add_reward(self, title="", cost=500):
        if not str(title).strip():
            raise ValueError(self.t("kick.type_a_title"))
        self._need("channel:rewards:write")
        await self._call("POST", "/channels/rewards", json={"title": str(title).strip()[:50], "cost": max(int(cost or 1), 1)})

    @action("reward", "kick.turn_a_reward_on_or_off", icon="sparkle", fields=[
        field("reward", "kick.reward", kind="remote", url="/p/kick/rewards", custom=True, help="kick.reward_help"),
    ])
    async def reward(self, reward=""):
        self._need("channel:rewards:write")
        now = next((r for r in (await self._call("GET", "/channels/rewards")).get("data") or [] if r["id"] == reward), None)
        if not now:
            raise ValueError(self.t("kick.pick_a_reward"))
        await self._call("PATCH", f"/channels/rewards/{now['id']}", json={"is_enabled": not now.get("is_enabled")},
                         refused={403: "kick.reward_help"})

    @action("test", "kick.send_a_test_event", icon="bell", fields=[
        field("kind", "kick.event", kind="select", default="follow", choices=BANNERS[:5]),
    ])
    def test(self, kind="follow"):
        if kind not in SAMPLES:
            raise ValueError(self.t("kick.pick_an_event"))
        self._event(*SAMPLES[kind])

    def stream_deck(self, w, wide, high):
        state, keys = self.host.state, wide * high
        if w.get("type") == "kick.live":
            return keyart.away("kick") if not self.live["connected"] else {"faces": [
                {"t": "words", "text": str(self.live["viewers"]), "top": self.t("kick.viewers"), "icon": "eye"} if self.live["live"]
                else {"t": "words", "text": self.t("kick.off_air"), "icon": "kick"}]}
        if w.get("type") == "kick.chat":
            lines = (state.get("kick_chat") or [])[-keys:]
            if not lines:
                return keyart.away("chat")
            return {"faces": [{"t": "words", "text": m.get("text") or "…", "top": m.get("name") or ""} for m in lines]}
        feed = (state.get("kick_feed") or [])[::-1][:keys]
        if not feed:
            return keyart.away("bell")
        return {"faces": [{"t": "words", "text": e.get("title") or "", "icon": e.get("icon") if e.get("icon") in keyart.icons() else "bell"} for e in feed]}

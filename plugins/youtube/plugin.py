import asyncio
import json
import time

import aiohttp

from dashhub.api import Plugin, action, field, preset

API = "https://www.googleapis.com/youtube/v3"
AUTH = "https://oauth2.googleapis.com"
SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"
INTERVAL = 60
RETRY = 30
QUOTA_WAIT = 3600
BLANK = {"connected": False, "live": None, "viewers": None, "title": None, "subscribers": None, "likes": None}


class Problem(Exception):
    def __init__(self, key, message):
        super().__init__(message)
        self.key = key


def number(value):
    return int(value) if value is not None else None


class YouTube(Plugin):
    id = "youtube"
    opt_in = True
    name = "youtube.name"
    description = "youtube.description"
    setup_help = "youtube.setup_help"
    icon = "video"
    interval = INTERVAL
    on_demand = True
    settings = [
        field("client_id", "youtube.client_id", help="youtube.client_id_help", required=True),
        field("client_secret", "youtube.client_secret", kind="secret", required=True),
    ]
    presets = [
        preset("youtube.viewers", "user", "value", w=4, h=2, label="youtube.viewers", icon="user", text="{youtube.viewers}"),
        preset("youtube.subscribers", "star", "value", w=4, h=2, label="youtube.subscribers", icon="star", text="{youtube.subscribers}"),
    ]

    async def start(self):
        self.task = None
        self.lock = asyncio.Lock()
        self._setup()

    async def stop(self):
        if self.task:
            self.task.cancel()

    async def configure(self):
        self._setup()

    def status(self):
        return {
            "ready": None, "setup": self.t("youtube.paste_the_client_id_and_secret"), "connecting": self.t("youtube.connecting"),
            "starting": self.t("youtube.getting_a_code"), "signin": self.t("youtube.open_and_enter_the_code", url=self.url, code=self.code),
            "bad_client": self.t("youtube.google_refused_the_client"), "offline": self.t("youtube.cant_reach_youtube"),
            "limited": self.t("youtube.too_many_requests"), "quota": self.t("youtube.quota_used_up"),
        }.get(self.problem, self.problem)

    # Sign-in

    @property
    def file(self):
        return self.data_dir / "youtube.token.json"

    def _client(self):
        return str(self.config.get("client_id") or "").strip(), str(self.config.get("client_secret") or "").strip()

    def _setup(self):
        if self.task:
            self.task.cancel()
        self.task, self.code, self.url, self.due, self.chat_id, self.live = None, "", "", 0, None, dict(BLANK)
        client, secret = self._client()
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

    def _sign_in(self):
        self.problem, self.code = "starting", ""
        self.task = asyncio.create_task(self._device_flow(*self._client()))

    async def _device_flow(self, client, secret):
        while True:
            try:
                async with self.http.post(f"{AUTH}/device/code", data={"client_id": client, "scope": SCOPE}) as r:
                    if 400 <= r.status < 500:
                        self.problem = "bad_client"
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
                        self.token = {"client_id": client, "access_token": data["access_token"], "refresh_token": data["refresh_token"]}
                        self._save()
                        self.task, self.problem, self.due = None, "connecting", 0
                        self.refresh()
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
        self.token, self.chat_id, self.live = None, None, dict(BLANK)
        self.file.unlink(missing_ok=True)
        self._sign_in()

    async def _refresh(self):
        client, secret = self._client()
        async with self.http.post(f"{AUTH}/token", data={
            "client_id": client, "client_secret": secret, "refresh_token": self.token["refresh_token"], "grant_type": "refresh_token",
        }) as r:
            data = await r.json(content_type=None) or {}
        if r.status != 200 or not data.get("access_token"):
            return False
        self.token = {**self.token, "access_token": data["access_token"], "refresh_token": data.get("refresh_token") or self.token["refresh_token"]}
        self._save()
        return True

    # Requests

    async def _call(self, method, path, **kw):
        for retry in (True, False):
            if not self.token:
                raise Problem(self.problem, self.t("youtube.sign_in_first"))
            used = self.token["access_token"]
            async with self.http.request(method, API + path, headers={"Authorization": f"Bearer {used}"}, **kw) as r:
                status, after = r.status, r.headers.get("Retry-After")
                body = await r.json(content_type=None) if status != 204 else None
            if status == 401:
                async with self.lock:
                    if retry and self.token and (self.token["access_token"] != used or await self._refresh()):
                        continue
                    self._forget()
                raise Problem("starting", self.t("youtube.sign_in_again"))
            error = (body or {}).get("error") or {}
            reasons = {e.get("reason") for e in error.get("errors") or []}
            if status == 403 and reasons & {"quotaExceeded", "dailyLimitExceeded"}:
                self.due = time.monotonic() + QUOTA_WAIT
                raise Problem("quota", self.t("youtube.quota_used_up"))
            if status == 429:
                self.due = time.monotonic() + (float(after) if str(after or "").isdigit() else 60)
                raise Problem("limited", self.t("youtube.too_many_requests"))
            if status >= 400:
                raise RuntimeError(error.get("message") or self.t("youtube.youtube_refused"))
            return body

    async def _broadcast(self):
        items = (await self._call("GET", "/liveBroadcasts", params={"part": "snippet", "broadcastStatus": "active"}))["items"]
        self.chat_id = items[0]["snippet"].get("liveChatId") if items else None
        return items[0] if items else None

    async def poll(self):
        if not self.token or time.monotonic() < self.due:
            return None
        self.due = time.monotonic() + INTERVAL - 1
        try:
            self.live, self.problem = await self._read(), "ready"
        except Problem as e:
            self.live, self.problem = dict(BLANK), e.key
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            self.live, self.problem = dict(BLANK), "offline"
        except RuntimeError as e:
            self.live, self.problem = dict(BLANK), str(e)
        return self.live

    async def _read(self):
        broadcast = await self._broadcast()
        channel = ((await self._call("GET", "/channels", params={"part": "statistics", "mine": "true"})).get("items") or [{}])[0]
        stats = channel.get("statistics") or {}
        video = {}
        if broadcast:
            items = (await self._call("GET", "/videos", params={"part": "liveStreamingDetails,statistics", "id": broadcast["id"]}))["items"]
            video = items[0] if items else {}
        return {
            "connected": True, "live": bool(broadcast),
            "viewers": number((video.get("liveStreamingDetails") or {}).get("concurrentViewers")) if broadcast else 0,
            "title": broadcast["snippet"]["title"] if broadcast else None,
            "subscribers": None if stats.get("hiddenSubscriberCount") else number(stats.get("subscriberCount")),
            "likes": number((video.get("statistics") or {}).get("likeCount")) if broadcast else None,
        }

    # Actions

    @action("chat", "youtube.send_a_chat_message", icon="chat", fields=[field("text", "youtube.message")])
    async def chat(self, text=""):
        if not str(text).strip():
            raise ValueError(self.t("youtube.type_a_message"))
        if not self.chat_id:
            await self._broadcast()
        if not self.chat_id:
            raise RuntimeError(self.t("youtube.youre_not_live"))
        await self._call("POST", "/liveChatMessages", params={"part": "snippet"}, json={"snippet": {
            "liveChatId": self.chat_id, "type": "textMessageEvent", "textMessageDetails": {"messageText": str(text)},
        }})

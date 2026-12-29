import asyncio
import base64
import hashlib
import itertools
import json
import re

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, field

ALERTS = {"Follow", "Cheer", "Sub", "ReSub", "GiftSub", "GiftBomb", "Raid", "HypeChat", "CharityDonation", "Donation", "Tip", "Merch",
          "Merchandise", "Subscription", "Resubscription", "GiftSubscription", "MassGiftSubscription", "KicksGifted", "ShopOrder",
          "Commission", "SuperChat", "SuperSticker", "NewSponsor", "MembershipGift", "PledgeCreated", "OrderPlaced", "GiftPurchase", "Treat"}
ICONS = (("follow", "user-add"), ("gift", "gift"), ("raid", "megaphone"), ("order", "cart"), ("merch", "cart"), ("sub", "star"),
         ("sponsor", "star"), ("pledge", "star"))
WHO = ("displayName", "display_name", "userName", "user_name", "username", "name", "from", "login")
AMOUNT = ("formattedAmount", "amount", "bits", "viewers", "viewerCount", "gifts", "total")
OWN = {"twitch": "twitch", "youTube": "youtube"}


class AuthFailed(Exception):
    pass


def secret(password, salt, challenge):
    key = base64.b64encode(hashlib.sha256((password + salt).encode()).digest()).decode()
    return base64.b64encode(hashlib.sha256((key + challenge).encode()).digest()).decode()


def words(name):
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)


def first(data, keys):
    return next((str(data[k]) for k in keys if isinstance(data.get(k), (str, int, float)) and not isinstance(data[k], bool) and data[k] not in ("", 0)), "")


def summary(data):
    data = data if isinstance(data, dict) else {}
    layers = [layer for layer in (data.get("user"), data.get("message"), data) if isinstance(layer, dict)]
    who = next(filter(None, (first(layer, WHO) for layer in layers)), "")
    amount = next(filter(None, (first(layer, AMOUNT) for layer in layers)), "")
    currency = first(data, ("currency",)) if amount and not first(data, ("formattedAmount",)) else ""
    text = next(filter(None, (first(layer, ("message", "text")) for layer in layers)), "")
    return who, " ".join(filter(None, (amount, currency))), text


class Streamerbot(Plugin):
    id = "streamerbot"
    keywords = ["Twitch", "YouTube", "Kick", "Ko-fi", "Streamlabs", "StreamElements", "Patreon"]
    opt_in = True
    name = "streamerbot.name"
    description = "streamerbot.description"
    icon = "bot"
    settings = [
        field("host", "streamerbot.address", default="127.0.0.1", required=True, help="streamerbot.address_help"),
        field("port", "streamerbot.port", kind="number", default=8080, setup=True),
        field("password", "streamerbot.password", kind="secret", setup=True, help="streamerbot.password_help"),
        field("events", "streamerbot.events_to_follow", kind="remote", multi=True, url="/p/streamerbot/events", help="streamerbot.events_to_follow_help"),
        field("banners", "streamerbot.show_events_as_banners", kind="bool", default=True, help="streamerbot.show_events_as_banners_help"),
    ]
    widgets = [dict(type="streamerbot.events", may=[], label="streamerbot.event_history", icon="bell", w=6, h=6, fields=[])]
    stream_deck_support = {"streamerbot.events": "simple"}

    def stream_deck(self, w, wide, high):
        feed = (self.host.state.get("streamerbot_feed") or [])[::-1][:wide * high]
        return {"faces": [{"t": "words", "text": e.get("title") or "", "icon": e.get("icon")} for e in feed]} if feed else keyart.away("bell")

    async def start(self):
        self.ws, self.problem, self.info, self.available = None, "connecting", {}, {}
        self.waiting, self.ids = {}, itertools.count(1)
        self.publish({"connected": False})
        self.task = asyncio.create_task(self._keep())

    async def stop(self):
        self.task.cancel()

    async def configure(self):
        self.task.cancel()
        self.task = asyncio.create_task(self._keep())

    def status(self):
        return {"ready": None, "connecting": self.t("streamerbot.connecting"), "auth": self.t("streamerbot.wrong_password"),
                "off": self.t("streamerbot.streamerbot_isnt_answering")}.get(self.problem, self.problem)

    def _offline(self, problem):
        self.problem = problem
        self.publish({"connected": False})

    async def _keep(self):
        wait = 2
        while True:
            try:
                await self._session()
                self._offline("off")
                wait = 1
            except AuthFailed:
                self._offline("auth")
                wait = 60
            except (aiohttp.ClientError, OSError, asyncio.TimeoutError, ConnectionError):
                self._offline("off")
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print(f"streamerbot: {e!r}", flush=True)
                self._offline(str(e) or type(e).__name__)
            await asyncio.sleep(wait)
            wait = min(wait * 2, 30)

    async def _session(self):
        host = str(self.config.get("host") or "127.0.0.1").strip()
        url = f"ws://{'[' + host + ']' if ':' in host else host}:{int(self.config.get('port') or 8080)}/"
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None, connect=5)) as session, \
                session.ws_connect(url, heartbeat=20) as ws:
            hello = await ws.receive_json(timeout=5)
            reader = asyncio.create_task(self._read(ws))
            self.ws = ws
            try:
                challenge, password = hello.get("authentication"), str(self.config.get("password") or "")
                try:
                    if challenge and password:
                        await self.call("Authenticate", authentication=secret(password, challenge["salt"], challenge["challenge"]))
                    self.available = (await self.call("GetEvents")).get("events") or {}
                except RuntimeError:
                    if challenge:
                        raise AuthFailed() from None
                    raise
                wanted = self._wanted()
                if wanted:
                    await self.call("Subscribe", events=wanted)
                self.problem, self.info = "ready", hello.get("info") or {}
                self.publish({"connected": True, "name": str(self.info.get("name") or ""), "version": str(self.info.get("version") or "")})
                await reader
            finally:
                reader.cancel()
                self.ws = None
                for future in self.waiting.values():
                    if not future.done():
                        future.set_exception(ConnectionError("closed"))
                self.waiting.clear()

    def _wanted(self):
        chosen = {str(e.get("value") if isinstance(e, dict) else e) for e in self.config.get("events") or []}
        out = {}
        for source, kinds in self.available.items():
            # DashHub's own Twitch and YouTube extensions already show these alerts: no second banner unless asked for.
            own = self.host.plugins.get(OWN.get(source))
            picked = [k for k in kinds if (f"{source}.{k}" in chosen if chosen else k in ALERTS and not (own and self.host.enabled(own)))]
            if picked:
                out[source[:1].upper() + source[1:]] = picked
        return out

    async def _read(self, ws):
        async for msg in ws:
            if msg.type != aiohttp.WSMsgType.TEXT:
                continue
            data = json.loads(msg.data)
            future = self.waiting.pop(data.get("id"), None)
            if future and not future.done():
                future.set_result(data)
            elif isinstance(data.get("event"), dict):
                try:
                    self._event(data["event"], data.get("data"))
                except Exception as e:
                    print(f"streamerbot: unreadable event ({type(e).__name__})", flush=True)

    def _event(self, event, data):
        source, kind = str(event.get("source") or ""), str(event.get("type") or "")
        who, amount, text = summary(data)
        icon = next((icon for word, icon in ICONS if word in kind.lower()), "coin" if amount else "bell")
        title = " · ".join(filter(None, (who, f"{words(source)}: {words(kind)}")))
        self.record(icon, title, " · ".join(filter(None, (amount, text)))[:300], banner=self.config.get("banners") is not False)

    async def call(self, request, **data):
        if self.ws is None:
            raise RuntimeError(self.t("streamerbot.streamerbot_isnt_connected"))
        rid = f"dashhub-{next(self.ids)}"
        future = self.waiting[rid] = asyncio.get_running_loop().create_future()
        try:
            await self.ws.send_json({"request": request, "id": rid, **data})
            answer = await asyncio.wait_for(future, 5)
        except (asyncio.TimeoutError, ConnectionError):
            raise RuntimeError(self.t("streamerbot.streamerbot_isnt_answering")) from None
        finally:
            self.waiting.pop(rid, None)
        if answer.get("status") != "ok":
            raise RuntimeError(str(answer.get("error") or self.t("streamerbot.streamerbot_refused")))
        return answer

    def routes(self):
        return [("GET", "actions", self._actions), ("GET", "events", self._events)]

    async def _actions(self, _req):
        try:
            found = (await self.call("GetActions")).get("actions") or []
        except RuntimeError:
            found = []
        return web.json_response([{"value": a["id"], "label": a["name"], "group": a.get("group") or None, "icon": "play"}
                                  for a in sorted(found, key=lambda a: (str(a.get("group") or ""), str(a["name"]).lower())) if a.get("enabled", True)])

    async def _events(self, _req):
        return web.json_response([{"value": f"{source}.{kind}", "label": words(kind), "group": words(source[:1].upper() + source[1:])}
                                  for source, kinds in self.available.items() for kind in kinds])

    @action("run", "streamerbot.run_a_streamerbot_action", icon="play", fields=[
        field("action", "streamerbot.action", kind="remote", url="/p/streamerbot/actions", custom=True, help="streamerbot.action_help"),
        field("args", "streamerbot.arguments", kind="textarea", advanced=True, help="streamerbot.arguments_help"),
    ])
    async def run(self, action="", args=""):
        action = str(action or "").strip()
        if not action:
            raise ValueError(self.t("streamerbot.pick_an_action"))
        try:
            values = json.loads(args) if str(args or "").strip() else {}
            if not isinstance(values, dict):
                raise ValueError()
        except ValueError:
            raise ValueError(self.t("streamerbot.arguments_must_be_json")) from None
        key = "id" if re.fullmatch(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", action) else "name"
        await self.call("DoAction", action={key: action}, args=values)

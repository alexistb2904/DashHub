import asyncio
import functools
import json
import os
import secrets
import sys
import time

from aiohttp import web

from dashhub.platform import apps, xdg
from dashhub.displays import devices
from dashhub.dashboard import tiles
from dashhub.api import Plugin, action, control, field, slider

from . import picker
from .rpc import FOLLOW_MAX, MESSAGES, NOTIFS, OPTIONS, SHARE, SOUNDS, TEXT_TYPES, VIDEO, VOICE_TYPES, Discord as Rpc, NeedsApproval, RpcError, snowflake

LOCAL = {"127.0.0.1", "::1"}
STATUS = {
    "no_app": "discord.enter_the_id_of",
    "connecting": "discord.connecting_to_discord",
    "need_auth": "discord.discord_is_waiting_for_your_approval",
    "closed": "discord.discord_is_closed_trying_again_in",
}
# What asks for a permission of its own, and the name it goes by when Discord says no
NEEDS = {"discord.play_sound": ((SOUNDS,), "discord.discord_soundboard"), "discord.talk": ((SOUNDS,), "discord.talk"),
         "discord.screenshare": (SHARE, "discord.share_screen"), "discord.camera": (VIDEO, "discord.camera")}
LOBBY_EVERY = 10
FAVORITES_MAX = 30
WINDOWS = sys.platform == "win32"
PRIVATE = "@me"  # the "server" of direct messages and groups, as Discord's own links write it
CONVERSATIONS, KEPT = 12, 50  # shown and followed, remembered
PEEK, PEEKS = 120, 5  # seconds a conversation opened on a screen stays followed, and how many at once
SHEET = 3600  # seconds the buttons of an open share sheet work
SETTLE = 3  # Discord drops the share of a program it does not take for a game within this time
KINDS = {"playing": 0, "listening": 2, "watching": 3, "competing": 5}
CALLS, TALKS, TUNING, PROFILE = "discord.section_calls", "discord.section_messages", "discord.section_tuning", "discord.section_profile"
HELP = "discord.create_an_application_at_discord_com"
GUILD = field("guild", "discord.server", kind="remote", url="/p/discord/guilds")
GUILD_OR_PRIVATE = field("guild", "discord.server_or_direct_messages", kind="remote", url="/p/discord/guilds?dm=1")
VOICE = field("channel", "discord.channel_or_conversation", kind="remote", custom=True, url="/p/discord/channels?kind=voice&guild={guild}",
              help="discord.conversation_help")
TEXT = field("channel", "discord.channel_or_conversation", kind="remote", custom=True, url="/p/discord/channels?kind=text&guild={guild}",
             help="discord.conversation_help")
TEXTS = field("channels", "discord.followed_channels", kind="remote", multi=True, custom=True, url="/p/discord/channels?kind=text&guild={guild}",
              help="discord.pick_a_server_or_dm_then_add")
ROTATE = field("rotate", "discord.cycle_through_channels_automatically", kind="bool", default=False,
               help="discord.otherwise_tap_a_channel_in_the")
EVERY = field("every", "discord.seconds_on_each_channel", kind="number", default=10,
              help="discord.for_automatic_cycling_it_pauses_for")
SOUND = field("sound", "discord.sound", kind="remote", url="/p/discord/sounds", help="discord.sound_help")
SHARED = [
    field("source", "discord.what_to_share", kind="select", default="ask", choices=[
        ["ask", "discord.share_ask"], ["screen", "discord.share_screen_or_window"], ["program", "discord.share_a_program"]]),
    field("program", "discord.program", kind="remote", custom=True, url="/p/discord/programs", when="source=program", help="discord.program_help"),
] if WINDOWS else []  # elsewhere Discord takes no program, only its own window can choose
TUNING_WIDGETS = [
    dict(type="discord.tuning", may=["discord.tune", "discord.ptt"], label="discord.mic_settings", icon="sliders", w=6, h=6, section=TUNING, fields=[]),
    dict(type="discord.mixer", may=["discord.user_volume", "discord.user_mute", "discord.balance"], label="discord.call_mixer", icon="volume", w=6, h=6,
         section=TUNING, fields=[field("balance", "discord.show_balance", kind="bool", default=True)]),
]


def on_screen():
    """Whether a screen that can show a sheet pressed: not an automation, a Stream Deck or another machine."""
    who = devices.acting.get("")
    return not devices.unattended.get() and (who is None or who != devices.SERVER_SCREEN and bool(devices.SCREEN.fullmatch(who)))


def link(value):
    value = str(value or "").strip()
    return value if value.lower().startswith(("https://", "http://")) else ""


def asks(fn):
    """A permission Discord has not given opens a sheet on the screen that says what to do, instead of only an error."""
    @functools.wraps(fn)
    async def wrapper(self, *args, **kwargs):
        try:
            return await fn(self, *args, **kwargs)
        except NeedsApproval as e:
            text = str(e)
        except RpcError as e:
            if "scope" not in str(e).lower():
                raise
            self.rpc.ask_again()
            text = self.t("discord.accept_in_discord")
        return {"errors": [text], "client": [{"do": "flow.fix", "icon": "discord", "title": self.t("discord.discord_needs_your_ok"),
                                              "text": text, "label": self.t("discord.ask_again")}]}
    return wrapper


class Discord(Plugin):
    id = "discord"
    name = "discord.discord"
    icon = "discord"
    description = "discord.mic_deafen_voice_channel_per_person"
    setup_help = "discord.setup_help"
    retired = ("client_secret",)  # PKCE needs no secret
    interval = 5
    private_storage = True
    settings = [
        field("client_id", "discord.application_id_client_id", help=HELP, required=True, renew="/p/discord/authorize"),
        field("hide_self", "discord.hide_me_from_the_voice_channel_list", kind="bool", default=False, quick=True),
        field("notifications", "discord.show_discord_notifications", kind="bool", default=True, help="discord.show_discord_notifications_help"),
        field("chat", "discord.read_messages", kind="bool", default=True, help="discord.read_messages_help"),
        field("tuning", "discord.tuning_widgets", kind="bool", default=False, help="discord.tuning_widgets_help"),
    ]
    presets = [
        slider("discord.discord_mic", "mic", "discord.input", section=CALLS),
        slider("discord.discord_output", "headphones", "discord.output", section=CALLS),
    ]
    widgets = [
        dict(type="discord.voice", may=["discord.mute", "discord.deafen", "discord.ptt", "discord.set_volume", "discord.user_volume", "discord.user_mute", "discord.balance", "discord.open_call"], label="discord.voice_channel", icon="discord", w=6, h=6, section=CALLS, fields=[
            field("design", "discord.layout", kind="variant", default="list", choices=[
                ["list", "discord.voice_list"], ["grid", "discord.voice_grid"],
                ["spotlight", "discord.voice_spotlight"], ["faces", "discord.voice_faces"]]),
            field("names", "discord.show_names_under_avatars", kind="bool", default=False, when="design=faces"),
            field("details", "discord.show_call_details", kind="bool", default=False, when="design=list|grid", help="discord.show_call_details_help"),
        ]),
        dict(type="discord.dms", may=["discord.open_message", "discord.join", "discord.peek"], label="discord.direct_messages", icon="user", w=6, h=6, section=TALKS, fields=[
            field("pinned", "discord.pinned_conversations", kind="remote", multi=True, custom=True, url=f"/p/discord/channels?kind=text&guild={PRIVATE}",
                  help="discord.conversation_help"),
            field("preview", "discord.show_last_message", kind="bool", default=True, help="discord.show_last_message_help"),
        ]),
        dict(type="discord.channel", may=["discord.open_channel", "discord.open_message", "discord.join"], label="discord.channel_messages", icon="chat", w=6, h=6, section=TALKS, fields=[
            field("call", "discord.follow_my_call", kind="bool", default=False, help="discord.follow_my_call_help"),
            GUILD_OR_PRIVATE, TEXTS, ROTATE, EVERY,
            field("design", "discord.layout", kind="variant", default="list", choices=[
                ["list", "discord.chat_list"], ["cozy", "discord.chat_cozy"],
                ["compact", "discord.chat_compact"], ["latest", "discord.chat_latest"]]),
            field("media", "discord.show_images_videos_and_link_previews", kind="bool", default=True),
            field("topic", "discord.show_channel_topic", kind="bool", default=False),
        ]),
        dict(type="discord.controls", may=["discord.mute", "discord.deafen", "discord.leave", "discord.camera", "discord.screenshare"], label="discord.voice_controls",
             icon="mic", w=6, h=3, section=CALLS, fields=[
                 field("camera", "discord.camera_key", kind="bool", default=False),
                 field("share", "discord.share_key", kind="bool", default=False),
             ]),
        dict(type="discord.lobby", may=["discord.join"], label="discord.server_voice_channels", icon="group", w=6, h=6, section=CALLS, fields=[
            GUILD,
            field("favorites", "discord.pinned_channels", kind="remote", multi=True, url="/p/discord/channels?kind=voice&guild={guild}",
                  help="discord.pinned_channels_help"),
            field("hide_empty", "discord.hide_empty_channels", kind="bool", default=False),
        ]),
        dict(type="discord.soundboard", may=["discord.play_sound"], label="discord.discord_soundboard", icon="music", w=6, h=4, section=CALLS, fields=[
            field("sounds", "discord.sounds_shown", kind="remote", multi=True, url="/p/discord/sounds", help="discord.sounds_shown_help"),
        ]),
    ]

    def __init__(self, host, folder):
        super().__init__(host, folder)
        self.dms, self.peeked, self.heard, self.meetings, self.shown, self.sheets, self.presses = {}, {}, {}, set(), [], {}, 0
        self.not_games = set()  # programs Discord refused to start by itself, which go straight to its window

    async def start(self):
        self.rpc = Rpc(self.data_dir / "discord.token.json", self.http, on_change=self._changed, on_notification=self._notified)
        self.rpc.configure(self.config.get("client_id"))
        self._offer()
        self.dms = await self.storage.get("conversations", {})
        self.lobbies, self.lobby_at, self.call_id = set(), 0, None
        self.rpc.want(self._extras(self._scan()))
        self._changed()
        self.task = asyncio.create_task(self.rpc.run())

    async def stop(self):
        self.task.cancel()
        self.rpc.close()

    def _offer(self):
        self.widgets = [*type(self).widgets, *(TUNING_WIDGETS if self.config.get("tuning") else ())]

    async def configure(self):
        self._offer()
        self.rpc.configure(self.config.get("client_id"))
        self.rpc.want(self._extras(self._scan()))
        self._changed()

    def _scan(self):
        out = {"chat": False, "call": False, "texts": [], "lobbies": set(), "pinned": [], "sounds": False, "dms": False, "conversations": [], "details": False}
        deck = json.dumps(getattr(self.host, "deck", None))
        out["uses"] = {do for do in NEEDS if f'"{do}"' in deck}
        for w in tiles.every(getattr(self.host, "deck", None)):
            kind = w.get("type")
            if kind == "discord.channel":
                out["chat"] = True
                out["call"] = out["call"] or bool(w.get("call"))
                out["texts"] += [c["value"] for c in w.get("channels") or []]
                if w.get("channel"):
                    out["texts"].append(w["channel"])
            elif kind == "discord.dms":
                out["dms"] = True
                out["conversations"] += [c["value"] for c in w.get("pinned") or [] if snowflake(c.get("value"))]
            elif kind == "discord.voice":
                out["details"] = out["details"] or bool(w.get("details"))
            elif kind == "discord.lobby" and w.get("guild"):
                out["lobbies"].add(w["guild"])
                out["pinned"] += [c["value"] for c in w.get("favorites") or []][:FAVORITES_MAX]
            elif kind == "discord.soundboard":
                out["sounds"] = True
                out["uses"].add("discord.play_sound")
            elif kind == "discord.controls":
                out["uses"].update(do for key, do in (("camera", "discord.camera"), ("share", "discord.screenshare")) if w.get(key))
        return out

    def _extras(self, scan):
        return ({NOTIFS} if self._listens(scan) else set()) | \
            ({MESSAGES} if self.config.get("chat", True) and (scan["chat"] or scan["dms"]) else set()) | \
            {s for do in scan["uses"] for s in NEEDS[do][0]}

    def _listens(self, scan):
        # Discord never lists the conversations: a notification is how a new one is found.
        return self.config.get("notifications", True) or (scan["dms"] and self.config.get("chat", True))

    def _notified(self, note):
        cid, message = note["channel"], note["message"]
        if self.config.get("notifications", True):
            # Every screen gets a notification: the message itself is read again once it is opened.
            self.notify(note["title"], note["body"], "Discord", open={
                **{k: note[k] for k in ("channel", "guild", "title", "body")}, "message": message and message["id"], "time": message and message["time"]} if cid else None)
        if not cid:
            return
        self.heard = dict(list({**self.heard, cid: True}.items())[-KEPT:])
        if message and not note["guild"] and self.config.get("chat", True):
            task = asyncio.create_task(self._meet(cid, message))
            self.meetings.add(task)
            task.add_done_callback(self.meetings.discard)

    async def _meet(self, cid, message):
        known = self.dms.get(cid)
        if not known:
            try:
                chan = await self.rpc.read(cid)
            except Exception:
                return
            if not chan["private"]:
                return
            known = {"name": chan["name"] or message["author"], "avatar": chan["avatar"] or (None if chan["group"] else message["avatar"]), "group": chan["group"]}
        await self._keep({cid: {**known, "last": message["id"]}})
        self.refresh()

    async def _keep(self, found):
        known = {**self.dms, **found}
        known = {c: known[c] for c in self._recent(known)[:KEPT]}
        if known != self.dms:
            self.dms = known
            await self.storage.set("conversations", known)

    @staticmethod
    def _recent(known):
        return sorted(known, key=lambda c: int(known[c].get("last") or 0), reverse=True)

    async def _learn(self):
        """What the conversations are called, kept for the next start."""
        found = {}
        cid = self.rpc.channel_id
        if self.rpc.private_call and cid not in self.dms:
            name = ", ".join(m["name"] for m in self.rpc.state["members"] if m["id"] != self.rpc.state.get("user_id"))
            found[cid] = {"name": self.rpc.state["channel"] or name or None, "avatar": None, "group": False, "last": None}
        for cid, chan in self.rpc.state["channels"].items():
            if chan.get("private"):
                old = self.dms.get(cid) or {}
                found[cid] = {"name": chan["name"] or old.get("name"), "avatar": chan["avatar"] or old.get("avatar"), "group": chan["group"],
                              "last": chan["messages"][-1]["id"] if chan["messages"] else old.get("last")}
        await self._keep(found)

    def redact(self, key, value):
        # A view-only screen gets the channels of a server, never who writes to the person in private.
        if key == "discord_dms":
            return []
        if key == "discord_chat" and isinstance(value, dict):
            return {cid: {"private": True, "hidden": True, "messages": []} if cid in self.dms or isinstance(chan, dict) and chan.get("private") else chan
                    for cid, chan in value.items()}
        return value

    def _uses(self, *words):
        usage = getattr(self.host, "usage", None)
        return usage is None or usage.shows(self.id, *words)

    def _changed(self):
        state = dict(self.rpc.state)
        state["input_ratio"], state["output_ratio"] = state["input"] / 100, state["output"] / 100
        me, rings = state.get("user_id"), self._uses("discord.voice", "discord.controls", "members", "speaking")
        state["channel_id"] = self.rpc.channel_id
        state["tuning"], state["messages"] = bool(self.config.get("tuning")), state["messages"] and self.config.get("chat", True)
        if not self._uses("ping") and not getattr(self, "details", False):
            state["ping"] = None
        state["guild_id"] = self.rpc.guild_id
        if state["channel"] == "":
            state["channel"] = ", ".join(m["name"] for m in state["members"] if m["id"] != me) or self.t("discord.call")
        # Copies: the connection changes its people and its channels in place, but never a message.
        state["members"] = [{**m, "speaking": m["speaking"] and rings, **({"mute": state["mute"], "deaf": state["deaf"]} if m["id"] == me else {})}
                            for m in state["members"] if m["id"] != me or not self.config.get("hide_self")]
        self.publish({cid: dict(chan) for cid, chan in state.pop("channels").items()}, part="chat")
        self.publish(state)
        if getattr(self, "call_id", None) != self.rpc.channel_id:
            self.call_id = self.rpc.channel_id
            self.refresh()

    async def poll(self):
        scan = self._scan()
        self.details = scan["details"]
        self.rpc.want(self._extras(scan))
        self._changed()
        await self.rpc.sync_notes()
        self.peeked = {cid: until for cid, until in self.peeked.items() if until > time.monotonic()}
        texts = scan["texts"] + ([self.rpc.channel_id] if scan["call"] and self.rpc.channel_id else []) + list(self.peeked)
        shown = self.shown = list(dict.fromkeys([*scan["conversations"], *self._recent(self.dms)]))[:CONVERSATIONS] if scan["dms"] else []
        wanted = list(dict.fromkeys(texts))
        wanted += [cid for cid in shown if cid not in wanted][:max(0, FOLLOW_MAX - len(wanted))]
        if not self.config.get("chat", True):
            wanted, shown = [], []
        if wanted != self.rpc.watched:
            await self.rpc.watch(wanted)
        await self.rpc.freshen()
        await self._learn()
        if scan["dms"]:
            self.publish([{"id": cid, **{k: self.dms.get(cid, {}).get(k) for k in ("name", "avatar", "group", "last")}} for cid in shown], part="dms")
        ready = self.rpc.state["status"] == "ready"
        lobbies = scan["lobbies"]
        if lobbies and ready and (lobbies != self.lobbies or time.monotonic() - self.lobby_at >= LOBBY_EVERY):
            self.lobbies, self.lobby_at = lobbies, time.monotonic()
            rooms = dict(self.host.state.get("discord_lobby") or {})
            rooms.update(await self.rpc.lobby(sorted(lobbies), first=scan["pinned"]))
            self.publish({g: rooms[g] for g in lobbies if g in rooms}, part="lobby")
        if scan["sounds"]:
            await self._publish_sounds(ready)

    async def _publish_sounds(self, ready):
        if not ready or not self.rpc.channel_id:
            return self.publish({"sounds": [], "error": None}, part="sounds")
        try:
            sounds, error = await self.rpc.playable(), None
        except Exception as e:
            sounds, error = [], str(e) or type(e).__name__
        self.publish({"sounds": sounds, "error": error}, part="sounds")

    def status(self):
        state = self.rpc.state
        if state["status"] == "error":
            return "error", self.t("discord.error_error", error=state.get("error"))
        if state["status"] == "refused":
            return "error", f'{state.get("error")} {self.t("discord.wont_ask_again")}'
        if state["status"] == "ready":
            tail = ""
            declined = state.get("declined") or []
            if MESSAGES in declined and self.config.get("chat", True):
                tail += " " + self.t("discord.discord_refused_access_to_messages")
            if NOTIFS in declined and self._listens(self._scan()):
                tail += " " + self.t("discord.discord_refused_access_to_notifications")
            if tail:
                tail += " " + self.t("discord.turn_the_setting_off_and_on")
            uses = self._scan()["uses"] if declined else ()
            refused = [self.t(name) for do, (scopes, name) in NEEDS.items() if do in uses and any(s in declined for s in scopes)]
            if refused:
                tail += " " + self.t("discord.refused_permissions", names=", ".join(refused))
            if self.rpc.renewal_refused:
                tail += " " + self.t("discord.turn_on_public_client", url=self.rpc.portal())
            return "warn" if tail else "ok", self.t("discord.connected_as_user", user=state.get("user")) + tail
        if state["status"] == "no_app":
            return "warn", self.t(STATUS["no_app"]), "client_id"
        return "warn", self.t(STATUS.get(state["status"]))


    def routes(self):
        return [("GET", "guilds", self.list_guilds), ("GET", "channels", self.list_channels), ("GET", "sounds", self.list_sounds),
                ("GET", "devices", self.list_devices), ("GET", "programs", self.list_programs), ("GET", "program_icon", self.program_icon),
                ("POST", "act", self.act), ("POST", "authorize", self.authorize)]

    async def list_guilds(self, req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        try:
            guilds = await self.rpc.guilds()
        except Exception as e:
            raise web.HTTPServiceUnavailable(text=self.t("discord.discord_is_not_responding_error", error=e))
        private = [{"value": PRIVATE, "label": self.t("discord.direct_messages")}] if req.query.get("dm") else []
        return web.json_response(private + [{"value": g["id"], "label": g["name"]} for g in sorted(guilds, key=lambda g: g["name"].lower())])

    async def list_channels(self, req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        guild = req.query.get("guild")
        kinds = VOICE_TYPES if req.query.get("kind") == "voice" else TEXT_TYPES
        if not guild:
            return web.json_response([])
        if guild == PRIVATE:
            return web.json_response([{"value": cid, "label": self.dms[cid]["name"] or cid, "group": self.t("discord.direct_messages")} for cid in self._recent(self.dms)])
        try:
            channels = await self.rpc.channels(guild)
            name = next((g["name"] for g in await self.rpc.guilds() if g["id"] == guild), "") if kinds == TEXT_TYPES else ""
        except Exception as e:
            raise web.HTTPServiceUnavailable(text=self.t("discord.discord_is_not_responding_error", error=e))
        return web.json_response([{"value": c["id"], "label": c["name"], **({"group": name} if name else {})}
                                  for c in channels if c.get("type") in kinds])

    async def _programs(self):
        found = await asyncio.to_thread(apps.running_apps)
        return [p for p in found if not p["process"].lower().startswith(("discord", "dashhub"))]

    async def list_programs(self, req):
        if req.get("see", req.get("role")) == "view":
            raise web.HTTPForbidden()
        return web.json_response(sorted(({"value": p["process"], "label": p.get("label") or p["name"]} for p in await self._programs()), key=lambda p: p["label"].lower()))

    async def program_icon(self, req):
        if req.get("see", req.get("role")) == "view":
            raise web.HTTPForbidden()
        process = req.query.get("process", "").lower()
        exe = next((p["exe"] for p in await self._programs() if p["process"].lower() == process), None)
        data = exe and await asyncio.to_thread(apps.app_icon, exe)
        if not data:
            raise web.HTTPNotFound()
        return web.Response(body=data, content_type="image/png", headers={"Cache-Control": "max-age=86400"})

    def _knows(self, channel):
        return any(channel in seen for seen in (self.heard, self.dms, self.shown, self.rpc.watched))

    def _sheet(self, step):
        """The sheet that says what to share, with the key its buttons need: only the screen allowed to press the button gets one."""
        now, key = time.monotonic(), secrets.token_urlsafe(12)
        self.sheets = {**{k: until for k, until in self.sheets.items() if until > now}, key: now + SHEET}
        return {"client": [{"do": "flow.open", "plugin": "discord", "params": {"share": step, "key": key}}]}

    async def act(self, req):
        """What the sheets run: a notification and the choice of what to share open without a widget to run it from."""
        try:
            body = await req.json()
        except ValueError:
            raise web.HTTPBadRequest() from None
        if not isinstance(body, dict):
            raise web.HTTPBadRequest()
        do, channel = body.get("do"), body.get("channel")
        if do == "screenshare":
            allowed, keys = self.sheets.get(str(body.get("key")), 0) > time.monotonic(), ("source", "program")
        elif do == "open_message":  # it only shows a place in Discord, also for a notification from before a restart
            allowed, keys = bool(snowflake(channel)), ("guild", "channel", "message")
        elif do in ("join", "peek"):
            allowed, keys = isinstance(channel, str) and self._knows(channel), ("channel",)
        else:
            allowed = False
        if not allowed:
            raise web.HTTPForbidden()
        return web.json_response(await self.host.run([{"do": f"discord.{do}", **{k: str(body[k]) for k in keys if body.get(k)}}]))

    async def authorize(self, req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        try:
            self.rpc.ask_again()
        except ConnectionError as e:
            raise web.HTTPServiceUnavailable(text=str(e))
        return web.json_response({"ok": True})

    async def list_devices(self, req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        try:
            devices = await self.rpc.devices("output" if req.query.get("side") == "output" else "input")
        except Exception as e:
            raise web.HTTPServiceUnavailable(text=self.t("discord.discord_is_not_responding_error", error=e))
        return web.json_response([{"value": d["id"], "label": d.get("name") or d["id"]} for d in devices])

    async def list_sounds(self, req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        try:
            sounds = await self.rpc.playable()
            names = {g["id"]: g["name"] for g in await self.rpc.guilds()} if any(s["guild"] for s in sounds) else {}
        except Exception as e:
            raise web.HTTPServiceUnavailable(text=self.t("discord.soundboard_unavailable_error", error=e))
        return web.json_response([{"value": s["key"], "label": f'{s["emoji"]} {s["name"]}' if s["emoji"] else s["name"],
                                   "group": names.get(s["guild"]) or (self.t("discord.another_server") if s["guild"] else "Discord")}
                                  for s in sounds])


    def _open_url(self, url):
        if sys.platform == "win32":
            os.startfile(url)
        else:
            xdg.spawn(["open" if sys.platform == "darwin" else "xdg-open", url])

    @action("mute", "discord.mute_or_unmute_the_mic", icon="mic", icon_on="mic-off", short="discord.mute_text", active="discord.mute", section=CALLS)
    async def mute(self):
        await self.rpc.set_mute()

    @action("deafen", "discord.deafen_or_undeafen", icon="headphones", icon_on="headphones-off", short="discord.deafen_text", active="discord.deaf", section=CALLS)
    async def deafen(self):
        await self.rpc.set_deaf()

    @action("ptt", "discord.toggle_push_to_talk", icon="keyboard", short="discord.push_to_talk", active="discord.ptt", section=CALLS)
    async def ptt(self):
        await self.rpc.set_ptt()

    @action("leave", "discord.leave_the_voice_channel", icon="phone-off", short="discord.leave_voice", section=CALLS)
    async def leave(self):
        await self.rpc.leave()

    @action("screenshare", "discord.start_or_stop_screen_share", icon="monitor", short="discord.share_screen", active="discord.sharing", guess=False, section=CALLS,
            fields=SHARED)
    @asks
    async def screenshare(self, source="ask", program=""):
        self.rpc.can_share()
        self.presses += 1
        if self.rpc.state["sharing"]:
            return await self.rpc.share()
        if source == "program" and WINDOWS:
            return await self._share_program(program, self.presses)
        if source == "ask" and on_screen() and WINDOWS:
            return self._sheet("ask")
        await self.rpc.share()
        return self._sheet("pc") if on_screen() else None

    async def _share_program(self, process, press):
        if not process:
            raise ValueError(self.t("discord.pick_a_program"))
        found = next((p for p in await self._programs() if p["process"].lower() == process.lower()), None)
        if not found:
            raise ValueError(self.t("discord.program_not_open", name=process.removesuffix(".exe")))
        over = lambda: self.rpc.state["sharing"] or press != self.presses  # another press meanwhile: that one decides
        if found["exe"] not in self.not_games:
            await self.rpc.share(found["pid"])
            await asyncio.sleep(SETTLE)
            if over():
                return None
            self.not_games.add(found["exe"])
        await self.rpc.share()
        if await asyncio.to_thread(picker.pick, found["process"], over) or over():
            return None
        return self._sheet("pc") if on_screen() else None

    @action("camera", "discord.turn_camera_on_or_off", icon="webcam", short="discord.camera", active="discord.camera", section=CALLS)
    @asks
    async def camera(self):
        await self.rpc.camera()

    @action("talk", "discord.open_or_close_the_mic", icon="mic", short="discord.talk", active="discord.talking", section=CALLS)
    @asks
    async def talk(self):
        if not self.rpc.state["ptt"] and not self.rpc.state["talking"]:
            raise ValueError(self.t("discord.turn_on_push_to_talk_first"))
        await self.rpc.talk(not self.rpc.state["talking"])

    @action("option", "discord.turn_a_voice_option_on_or_off", icon="mic", active="discord.{option}", section=CALLS, fields=[
        field("option", "discord.voice_option", kind="select", default=OPTIONS[0], choices=[[o, f"discord.{o}"] for o in OPTIONS])])
    async def option(self, option=OPTIONS[0]):
        await self.rpc.set_option(option)

    @action("device", "discord.change_the_mic_or_headset", icon="headphones", section=CALLS, fields=[
        field("side", "discord.input_or_output", kind="select", default="output",
              choices=[["input", "discord.discord_mic"], ["output", "discord.discord_output"]]),
        field("device", "discord.device", kind="remote", url="/p/discord/devices?side={side}")])
    async def device(self, side="output", device=""):
        if not device:
            raise ValueError(self.t("discord.pick_a_device"))
        await self.rpc.set_device("input" if side == "input" else "output", device)

    @action("invite", "discord.create_an_invite", icon="user-add", short="discord.invite", section=PROFILE, fields=[
        field("guild", "discord.server", kind="remote", url="/p/discord/guilds", help="discord.invite_guild_help"),
        field("channel", "discord.voice_channel", kind="remote", url="/p/discord/channels?kind=voice&guild={guild}", when="guild"),
        field("max_age", "discord.invite_expires", kind="select", default="86400", choices=[
            ["1800", "discord.after_30_minutes"], ["3600", "discord.after_1_hour"], ["21600", "discord.after_6_hours"], ["43200", "discord.after_12_hours"],
            ["86400", "discord.after_1_day"], ["604800", "discord.after_7_days"], ["0", "discord.never"]]),
        field("max_uses", "discord.invite_uses", kind="select", default="0", choices=[["0", "discord.no_limit"], "1", "5", "10", "25", "50", "100"]),
        field("temporary", "discord.invite_temporary", kind="bool", default=False, help="discord.invite_temporary_help")])
    async def invite(self, guild="", channel="", max_age="86400", max_uses="0", temporary=False):
        link = await self.rpc.invite(channel if guild else None, int(max_age or 0), int(max_uses or 0), bool(temporary))
        try:
            await self.host.run([{"do": "clipboard.copy", "text": link}])
        except Exception:
            pass  # the clipboard extension may be off: the notification has the link
        self.notify(self.t("discord.invite"), link)

    @action("status", "discord.show_a_status", icon="edit", short="discord.status", section=PROFILE, fields=[
        field("kind", "discord.status_kind", kind="select", default="playing", choices=[
            ["playing", "discord.status_playing"], ["listening", "discord.status_listening"], ["watching", "discord.status_watching"], ["competing", "discord.status_competing"]]),
        field("name", "discord.status_name", help="discord.status_name_help"),
        field("text", "discord.status_text", help="discord.status_help"),
        field("line", "discord.status_line"),
        field("timer", "discord.status_timer", kind="select", default="none", choices=[
            ["none", "discord.timer_none"], ["since", "discord.timer_since"], ["until", "discord.timer_until"]]),
        field("minutes", "discord.timer_minutes", kind="number", default=60, when="timer=until"),
        field("image", "discord.status_image", help="discord.status_image_help", advanced=True),
        field("image_text", "discord.status_image_text", advanced=True),
        field("button1", "discord.status_button1", advanced=True), field("link1", "discord.status_link1", advanced=True),
        field("button2", "discord.status_button2", advanced=True), field("link2", "discord.status_link2", advanced=True, help="discord.status_buttons_help")])
    async def show_status(self, text="", line="", kind="playing", name="", timer="none", minutes=60, image="", image_text="", button1="", link1="", button2="", link2=""):
        text, line, name = (str(v or "").strip() for v in (text, line, name))
        if not (text or line or name):
            return await self.rpc.set_activity(None)
        out = {k: v for k, v in (("name", name), ("details", text), ("state", line), ("type", KINDS.get(kind, 0))) if v}
        if timer == "since":
            out["timestamps"] = {"start": int(time.time())}
        elif timer == "until":
            out["timestamps"] = {"end": int(time.time() + max(1, float(minutes or 60)) * 60)}
        if image:
            if not link(image) or len(link(image)) > 300:
                raise ValueError(self.t("discord.status_image_refused"))
            out["assets"] = {"large_image": link(image), **({"large_text": str(image_text).strip()[:128].ljust(2)} if str(image_text or "").strip() else {})}
        buttons = []
        for label, url in ((button1, link1), (button2, link2)):
            if not (label or url):
                continue
            if not (str(label or "").strip() and link(url)):
                raise ValueError(self.t("discord.status_button_refused"))
            buttons.append({"label": str(label).strip()[:32], "url": link(url)[:512]})
        if buttons:
            out["buttons"] = buttons
        await self.rpc.set_activity(out)

    @action("open_call", "discord.open_the_call_in_discord", icon="discord", short="discord.open_the_call", section=CALLS)
    async def open_call(self):
        if not self.rpc.channel_id:
            raise ValueError(self.t("discord.not_in_a_voice_channel"))
        self._open_url(f"discord://-/channels/{self.rpc.guild_id or '@me'}/{self.rpc.channel_id}")

    @action("open_channel", "discord.open_a_channel_or_conversation", icon="chat", short="discord.open_a_conversation", section=TALKS, fields=[GUILD_OR_PRIVATE, TEXT])
    async def open_channel(self, guild="", channel=""):
        if not channel:
            raise ValueError(self.t("discord.pick_a_channel"))
        try:
            await self.rpc.select_text(channel)
        except Exception:
            guild = guild or (self.host.state.get("discord_chat") or {}).get(channel, {}).get("guild_id")
            if not snowflake(channel):
                raise
            self._open_url(f"discord://-/channels/{snowflake(guild) or PRIVATE}/{channel}")

    @action("open_message", "discord.open_a_message_in_discord", hidden=True, fields=[
        field("guild", "discord.server"), field("channel", "discord.channel_text_2"), field("message", "discord.message")])
    async def open_message(self, guild="", channel="", message=""):
        if not (snowflake(channel) and snowflake(message)):
            return await self.open_channel(channel=channel)
        try:
            await self.rpc.open_message(snowflake(guild), channel, message)
        except Exception:
            self._open_url(f"discord://-/channels/{snowflake(guild) or PRIVATE}/{channel}/{message}")

    @action("peek", "discord.read_a_conversation", hidden=True, fields=[field("channel", "discord.channel_text_2")])
    async def peek(self, channel=""):
        if not self._knows(channel):
            raise ValueError(self.t("discord.pick_a_channel"))
        self.peeked = dict([*((c, t) for c, t in self.peeked.items() if c != channel), (channel, time.monotonic() + PEEK)][-PEEKS:])
        if channel in self.rpc.followed:
            await self.rpc.reread(channel)

    @action("join", "discord.join_a_voice_channel_or_call", icon="volume", short="discord.join_a_channel", section=CALLS, fields=[GUILD_OR_PRIVATE, VOICE])
    async def join(self, guild="", channel=""):
        if not channel:
            raise ValueError(self.t("discord.pick_a_voice_channel_in_the"))
        await self.rpc.join(channel)

    @action("play_sound", "discord.play_a_soundboard_sound", icon="music", short="discord.discord_sound", section=CALLS, fields=[SOUND])
    @asks
    async def soundboard_play(self, sound=""):
        guild, _, sound_id = str(sound or "").rpartition(":")
        if not sound_id.isdigit():
            raise ValueError(self.t("discord.pick_a_sound_in_the_button_settings"))
        await self.rpc.play_sound(sound_id, guild if guild not in ("", "0") else None)

    @action("set_volume", "discord.set_my_volume", hidden=True, fields=[field("side", "discord.input_or_output"), field("value", "discord.volume", kind="number")])
    async def set_volume(self, side="input", value=100):
        await self.rpc.set_volume("output" if side == "output" else "input", float(value))

    @action("user_volume", "discord.set_someones_volume", hidden=True, fields=[field("user", "discord.person"), field("volume", "discord.volume", kind="number")])
    async def user_volume(self, user="", volume=100):
        await self.rpc.set_user(user, volume=float(volume))

    @action("user_mute", "discord.mute_someone_for_me", hidden=True, fields=[field("user", "discord.person"), field("mute", "discord.mute_text_2", kind="bool")])
    async def user_mute(self, user="", mute=True):
        await self.rpc.set_user(user, mute=bool(mute))

    @action("balance", "discord.set_someones_balance", hidden=True, fields=[field("user", "discord.person"), field("value", "discord.balance", kind="number")])
    async def balance(self, user="", value=0):
        await self.rpc.set_user(user, pan=float(value))

    @action("tune", "discord.change_a_mic_setting", hidden=True, fields=[field("key", "discord.voice_option"), field("value", "discord.volume")])
    async def tune(self, key="", value=0):
        await self.rpc.tune(key, value)

    @control("input", "discord.discord_mic_volume", icon="mic", value="discord.input_ratio", muted="discord.mute", tap="discord.mute", section=CALLS)
    async def input(self, value):
        await self.rpc.set_volume("input", value * 100)

    @control("output", "discord.discord_output_volume", icon="headphones", value="discord.output_ratio", muted="discord.deaf", tap="discord.deafen", section=CALLS)
    async def output(self, value):
        await self.rpc.set_volume("output", value * 100)

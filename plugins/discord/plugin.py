import asyncio
import functools
import json
import os
import sys
import time

from aiohttp import web

from dashhub import tiles, xdg
from dashhub.api import Plugin, action, control, field, slider

from .rpc import MESSAGES, NOTIFS, OPTIONS, SHARE, SOUNDS, TEXT_TYPES, VIDEO, VOICE_TYPES, Discord as Rpc, NeedsApproval, RpcError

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
HELP = "discord.create_an_application_at_discord_com"
GUILD = field("guild", "discord.server", kind="remote", url="/p/discord/guilds")
VOICE = field("channel", "discord.voice_channel", kind="remote", url="/p/discord/channels?kind=voice&guild={guild}")
TEXTS = field("channels", "discord.followed_channels", kind="remote", multi=True, url="/p/discord/channels?kind=text&guild={guild}",
              help="discord.pick_a_server_above_then_add")
ROTATE = field("rotate", "discord.cycle_through_channels_automatically", kind="bool", default=False,
               help="discord.otherwise_tap_a_channel_in_the")
EVERY = field("every", "discord.seconds_on_each_channel", kind="number", default=10,
              help="discord.for_automatic_cycling_it_pauses_for")
SOUND = field("sound", "discord.sound", kind="remote", url="/p/discord/sounds", help="discord.sound_help")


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
    settings = [
        field("client_id", "discord.application_id_client_id", help=HELP, required=True, renew="/p/discord/authorize"),
        field("hide_self", "discord.hide_me_from_the_voice_channel_list", kind="bool", default=False, quick=True),
        field("notifications", "discord.show_discord_notifications", kind="bool", default=True, help="discord.show_discord_notifications_help"),
        field("chat", "discord.read_channel_messages", kind="bool", default=True, help="discord.read_channel_messages_help"),
    ]
    presets = [
        slider("discord.discord_mic", "mic", "discord.input"),
        slider("discord.discord_output", "headphones", "discord.output"),
    ]
    widgets = [
        dict(type="discord.voice", may=["discord.mute", "discord.deafen", "discord.ptt", "discord.set_volume", "discord.user_volume", "discord.user_mute", "discord.open_call"], label="discord.voice_channel", icon="discord", w=6, h=6, fields=[
            field("design", "discord.layout", kind="variant", default="list", choices=[
                ["list", "discord.voice_list"], ["grid", "discord.voice_grid"],
                ["spotlight", "discord.voice_spotlight"], ["faces", "discord.voice_faces"]]),
            field("names", "discord.show_names_under_avatars", kind="bool", default=False, when="design=faces"),
        ]),
        dict(type="discord.channel", may=["discord.open_channel"], label="discord.channel_messages", icon="chat", w=6, h=6, fields=[
            field("call", "discord.follow_my_call", kind="bool", default=False, help="discord.follow_my_call_help"),
            GUILD, TEXTS, ROTATE, EVERY,
            field("design", "discord.layout", kind="variant", default="list", choices=[
                ["list", "discord.chat_list"], ["cozy", "discord.chat_cozy"],
                ["compact", "discord.chat_compact"], ["latest", "discord.chat_latest"]]),
            field("media", "discord.show_images_videos_and_link_previews", kind="bool", default=True),
        ]),
        dict(type="discord.controls", may=["discord.mute", "discord.deafen", "discord.leave", "discord.camera", "discord.screenshare"], label="discord.voice_controls",
             icon="mic", w=6, h=3, fields=[
                 field("camera", "discord.camera_key", kind="bool", default=False),
                 field("share", "discord.share_key", kind="bool", default=False),
             ]),
        dict(type="discord.lobby", may=["discord.join"], label="discord.server_voice_channels", icon="group", w=6, h=6, fields=[
            GUILD,
            field("favorites", "discord.pinned_channels", kind="remote", multi=True, url="/p/discord/channels?kind=voice&guild={guild}",
                  help="discord.pinned_channels_help"),
            field("hide_empty", "discord.hide_empty_channels", kind="bool", default=False),
        ]),
        dict(type="discord.soundboard", may=["discord.play_sound"], label="discord.discord_soundboard", icon="music", w=6, h=4, fields=[
            field("sounds", "discord.sounds_shown", kind="remote", multi=True, url="/p/discord/sounds", help="discord.sounds_shown_help"),
        ]),
    ]

    async def start(self):
        self.rpc = Rpc(self.data_dir / "discord.token.json", self.http, on_change=self._changed,
                       on_notification=lambda app, title, body: self.notify(title, body, app))
        self.rpc.configure(self.config.get("client_id"))
        self.lobbies, self.lobby_at, self.call_id = set(), 0, None
        self.rpc.want(self._extras(self._scan()))
        self._changed()
        self.task = asyncio.create_task(self.rpc.run())

    async def stop(self):
        self.task.cancel()
        self.rpc.close()

    async def configure(self):
        self.rpc.configure(self.config.get("client_id"))
        self.rpc.want(self._extras(self._scan()))
        self._changed()

    def _scan(self):
        out = {"chat": False, "call": False, "texts": [], "lobbies": set(), "pinned": [], "sounds": False}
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
        return ({NOTIFS} if self.config.get("notifications", True) else set()) | \
            ({MESSAGES} if self.config.get("chat", True) and scan["chat"] else set()) | \
            {s for do in scan["uses"] for s in NEEDS[do][0]}

    def _uses(self, *words):
        usage = getattr(self.host, "usage", None)
        return usage is None or usage.shows(self.id, *words)

    def _changed(self):
        state = dict(self.rpc.state)
        state["input_ratio"], state["output_ratio"] = state["input"] / 100, state["output"] / 100
        me, rings = state.get("user_id"), self._uses("discord.voice", "discord.controls", "members", "speaking")
        state["channel_id"] = self.rpc.channel_id
        if not self._uses("ping"):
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
        self.rpc.want(self._extras(scan))
        self._changed()
        await self.rpc.sync_notes()
        texts = scan["texts"] + ([self.rpc.channel_id] if scan["call"] and self.rpc.channel_id else [])
        wanted = list(dict.fromkeys(texts))
        if wanted != self.rpc.watched:
            await self.rpc.watch(wanted)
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
            sounds, error = await self.rpc.sounds(), None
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
            if NOTIFS in declined and self.config.get("notifications", True):
                tail += " " + self.t("discord.discord_refused_access_to_notifications")
            if tail:
                tail += " " + self.t("discord.turn_the_setting_off_and_on")
            refused = [self.t(name) for do, (scopes, name) in NEEDS.items() if do in self._scan()["uses"] and any(s in declined for s in scopes)]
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
                ("GET", "devices", self.list_devices), ("POST", "authorize", self.authorize)]

    async def list_guilds(self, req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        try:
            guilds = await self.rpc.guilds()
        except Exception as e:
            raise web.HTTPServiceUnavailable(text=self.t("discord.discord_is_not_responding_error", error=e))
        return web.json_response([{"value": g["id"], "label": g["name"]} for g in sorted(guilds, key=lambda g: g["name"].lower())])

    async def list_channels(self, req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        guild = req.query.get("guild")
        kinds = VOICE_TYPES if req.query.get("kind") == "voice" else TEXT_TYPES
        if not guild:
            return web.json_response([])
        try:
            channels = await self.rpc.channels(guild)
            name = next((g["name"] for g in await self.rpc.guilds() if g["id"] == guild), "") if kinds == TEXT_TYPES else ""
        except Exception as e:
            raise web.HTTPServiceUnavailable(text=self.t("discord.discord_is_not_responding_error", error=e))
        return web.json_response([{"value": c["id"], "label": c["name"], **({"group": name} if name else {})}
                                  for c in channels if c.get("type") in kinds])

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
            sounds = await self.rpc.sounds()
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

    @action("mute", "discord.mute_or_unmute_the_mic", icon="mic", icon_on="mic-off", short="discord.mute_text", active="discord.mute")
    async def mute(self):
        await self.rpc.set_mute()

    @action("deafen", "discord.deafen_or_undeafen", icon="headphones", icon_on="headphones-off", short="discord.deafen_text", active="discord.deaf")
    async def deafen(self):
        await self.rpc.set_deaf()

    @action("ptt", "discord.toggle_push_to_talk", icon="keyboard", short="discord.push_to_talk", active="discord.ptt")
    async def ptt(self):
        await self.rpc.set_ptt()

    @action("leave", "discord.leave_the_voice_channel", icon="phone-off", short="discord.leave_voice")
    async def leave(self):
        await self.rpc.leave()

    @action("screenshare", "discord.start_or_stop_screen_share", icon="monitor", short="discord.share_screen", active="discord.sharing")
    @asks
    async def screenshare(self):
        await self.rpc.share()

    @action("camera", "discord.turn_camera_on_or_off", icon="webcam", short="discord.camera", active="discord.camera")
    @asks
    async def camera(self):
        await self.rpc.camera()

    @action("talk", "discord.open_or_close_the_mic", icon="mic", short="discord.talk", active="discord.talking")
    @asks
    async def talk(self):
        if not self.rpc.state["ptt"] and not self.rpc.state["talking"]:
            raise ValueError(self.t("discord.turn_on_push_to_talk_first"))
        await self.rpc.talk(not self.rpc.state["talking"])

    @action("option", "discord.turn_a_voice_option_on_or_off", icon="mic", active="discord.{option}", fields=[
        field("option", "discord.voice_option", kind="select", default=OPTIONS[0], choices=[[o, f"discord.{o}"] for o in OPTIONS])])
    async def option(self, option=OPTIONS[0]):
        await self.rpc.set_option(option)

    @action("device", "discord.change_the_mic_or_headset", icon="headphones", fields=[
        field("side", "discord.input_or_output", kind="select", default="output",
              choices=[["input", "discord.discord_mic"], ["output", "discord.discord_output"]]),
        field("device", "discord.device", kind="remote", url="/p/discord/devices?side={side}")])
    async def device(self, side="output", device=""):
        if not device:
            raise ValueError(self.t("discord.pick_a_device"))
        await self.rpc.set_device("input" if side == "input" else "output", device)

    @action("invite", "discord.create_an_invite", icon="user-add", short="discord.invite")
    async def invite(self):
        link = await self.rpc.invite()
        try:
            await self.host.run([{"do": "clipboard.copy", "text": link}])
        except Exception:
            pass  # the clipboard extension may be off: the notification has the link
        self.notify(self.t("discord.invite"), link)

    @action("status", "discord.show_a_status", icon="edit", short="discord.status", fields=[
        field("text", "discord.status_text", help="discord.status_help"), field("line", "discord.status_line")])
    async def show_status(self, text="", line=""):
        await self.rpc.set_activity(str(text or "").strip(), str(line or "").strip())

    @action("open_call", "discord.open_the_call_in_discord", icon="discord", short="discord.open_the_call")
    async def open_call(self):
        if not self.rpc.channel_id:
            raise ValueError(self.t("discord.not_in_a_voice_channel"))
        self._open_url(f"discord://-/channels/{self.rpc.guild_id or '@me'}/{self.rpc.channel_id}")

    @action("open_channel", "discord.open_a_channel_in_discord", hidden=True, fields=[field("channel", "discord.channel_text_2")])
    async def open_channel(self, channel=""):
        if not channel:
            raise ValueError(self.t("discord.pick_a_channel"))
        try:
            await self.rpc.select_text(channel)
        except Exception:
            guild = (self.host.state.get("discord_chat") or {}).get(channel, {}).get("guild_id")
            self._open_url(f"discord://-/channels/{guild or '@me'}/{channel}")

    @action("join", "discord.join_a_voice_channel", icon="volume", short="discord.join_a_channel", fields=[GUILD, VOICE])
    async def join(self, guild="", channel=""):
        if not channel:
            raise ValueError(self.t("discord.pick_a_voice_channel_in_the"))
        await self.rpc.join(channel)

    @action("play_sound", "discord.play_a_soundboard_sound", icon="music", short="discord.discord_sound", fields=[SOUND])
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

    @control("input", "discord.discord_mic_volume", icon="mic", value="discord.input_ratio", muted="discord.mute", tap="discord.mute")
    async def input(self, value):
        await self.rpc.set_volume("input", value * 100)

    @control("output", "discord.discord_output_volume", icon="headphones", value="discord.output_ratio", muted="discord.deaf", tap="discord.deafen")
    async def output(self, value):
        await self.rpc.set_volume("output", value * 100)

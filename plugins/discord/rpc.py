import asyncio
import base64
import hashlib
import json
import os
import re
import secrets
import struct
import sys
import time
import uuid
from pathlib import Path

import aiohttp

from dashhub.core import i18n

LOCALES = Path(__file__).parent / "locales"
REDIRECT = "http://localhost"
TOKEN_URL = "https://discord.com/api/oauth2/token"
ME_URL = "https://discord.com/api/users/@me"
PORTAL = "https://discord.com/developers/applications/{}/oauth2"
BASE = ["identify", "rpc"]
NOTIFS = "rpc.notifications.read"
MESSAGES = "messages.read"
SOUNDS = "rpc.voice.write"  # "rpc" alone lists the sounds, but Discord wants both to play one
SHARE = ("rpc.screenshare.read", "rpc.screenshare.write")
VIDEO = ("rpc.video.read", "rpc.video.write")
OPTIONS = ("noise_suppression", "echo_cancellation", "automatic_gain_control")
EXTRAS = (NOTIFS, MESSAGES, SOUNDS, *SHARE, *VIDEO)  # asked for only while something in the deck needs it
SPEAKING = ("SPEAKING_START", "SPEAKING_STOP")
VOICE_EVENTS = ["VOICE_STATE_CREATE", "VOICE_STATE_UPDATE", "VOICE_STATE_DELETE", *SPEAKING]
MESSAGE_EVENTS = ["MESSAGE_CREATE", "MESSAGE_UPDATE", "MESSAGE_DELETE"]
VOICE_TYPES = (2, 13)  # voice, stage
TEXT_TYPES = (0, 5)  # text, announcement
PRIVATE_TYPES = (1, 3)  # direct message, group
CALL_MESSAGE = 3
GAME_INVITES = (1, 5)  # join my game, let me join yours
KEEP = 40
FOLLOW_MAX = 25  # channels whose new messages Discord sends us, oldest dropped first
READ_AGAIN = 20  # a followed channel is read again after this long: Discord announces no reaction, pin or call
MODES = {"auto_threshold": None, "threshold": (-100, 0), "delay": (0, 2000)}
TUNING = ("qos", "silence_warning")
ASK_AGAIN = 10  # a press this many seconds after the window opened opens it again
AUTH_WAIT = 120  # seconds Discord's approval window stays open
REFRESH_BEFORE = 300  # refresh the token this many seconds before it expires
REFUSED_RETRY = 2  # after a refusal: how soon the idle connection is opened again
SOUNDS_MAX = 300
NITRO = 2  # premium_type: Nitro Basic (3) and Classic (1) don't play the sounds of another server
SOUNDS_CACHE = 30
SOUNDS_RETRY = 300  # after Discord said it doesn't know the command
SOUNDS_REFUSED = 10  # after any other refusal
UNKNOWN_COMMAND = 4002
ROOMS_PER_PASS = 20  # GET_CHANNEL per pass for the server voice channels widget
ROOM_STALE = 60  # who is in a channel read longer ago than this is forgotten
GUILD_CHANNELS_EVERY = 60
SANDBOXES = ("app/com.discordapp.Discord", "app/com.discordapp.DiscordCanary", "app/com.discordapp.DiscordPTB",
             "app/dev.vencord.Vesktop", "snap.discord", "snap.discord-canary", "snap.discord-ptb")


def tr(key, **values):
    return i18n.t(key, LOCALES, **values)


class RpcError(RuntimeError):
    """Discord answered a command with ERROR: its message and its code (4002: a command it doesn't know)."""

    def __init__(self, message, code=0):
        super().__init__(message)
        self.code = code


class NeedsApproval(RuntimeError):
    """Discord has to be asked for a permission before this can work."""


class LoginRefused(Exception):
    def __init__(self, message, prompt=False):
        super().__init__(message)
        self.prompt = prompt


class NotRunning(ConnectionError):
    pass


class TokenError(RuntimeError):
    pass


def backoff(failures):
    return min(30, 5 * 2 ** max(0, failures - 1))


def refusal(message):
    if 'Missing "redirect_uri"' in message or "redirect_uri" in message.lower():
        return tr("discord.login_refused_redirect", error=message, redirect=REDIRECT)
    return tr("discord.login_refused", error=message)


def pkce():
    """A fresh S256 PKCE pair: the verifier stays here, Discord sees only the challenge."""
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def snowflake(value):
    s = str(value) if isinstance(value, (str, int)) and not isinstance(value, bool) else ""
    return s if 0 < len(s) <= 24 and s.isascii() and s.isdigit() else None


def parse_sounds(answer):
    items = answer if isinstance(answer, list) else (answer or {}).get("sounds") if isinstance(answer, dict) else None
    out, seen = [], set()
    for o in items if isinstance(items, list) else []:
        if not isinstance(o, dict) or o.get("available") is False:
            continue
        sid, name = snowflake(o.get("sound_id")), str(o.get("name") or "").strip()
        if not sid or not name:
            continue
        guild = snowflake(o.get("guild_id"))
        guild = None if guild in (None, "0") else guild
        if (sid, guild) in seen:
            continue
        seen.add((sid, guild))
        emoji = o.get("emoji_name") if isinstance(o.get("emoji_name"), str) and not snowflake(o.get("emoji_id")) else None
        emoji = "".join(" " if not c.isprintable() else c for c in emoji).strip() if emoji and len(emoji) <= 16 else None
        name = "".join(" " if not c.isprintable() else c for c in name[:32])
        out.append({"key": f"{guild or 0}:{sid}", "id": sid, "name": name, "emoji": emoji or None, "guild": guild})
        if len(out) == SOUNDS_MAX:
            break
    return out


def media_preview(url, width, height, limit=480):
    if not url:
        return None
    if width and height:
        scale = min(1, limit / width)
        size = f"&width={max(1, round(width * scale))}&height={max(1, round(height * scale))}"
    else:
        size = ""
    return f"{url}{'&' if '?' in url else '?'}format=webp{size}"


def avatar_url(user):
    return f"https://cdn.discordapp.com/avatars/{user['id']}/{user['avatar']}.png?size=64" if user.get("avatar") else None


def person(user):
    return user.get("global_name") or user.get("username")


def reactions(m):
    out = []
    for r in (m.get("reactions") or [])[:8]:
        emoji = r.get("emoji") or {}
        eid = snowflake(emoji.get("id"))
        out.append({"emoji": emoji.get("name") or "", "image": f"https://cdn.discordapp.com/emojis/{eid}.webp?size=32" if eid else None,
                    "count": r.get("count") or 1, "me": bool(r.get("me"))})
    return out


def poll(m):
    p = m.get("poll")
    if not isinstance(p, dict):
        return None
    votes = {a.get("id"): a.get("count") or 0 for a in (p.get("results") or {}).get("answer_counts") or []}
    return {"question": (p.get("question") or {}).get("text") or "",
            "answers": [{"text": (a.get("poll_media") or {}).get("text") or "", "votes": votes.get(a.get("answer_id"), 0)} for a in (p.get("answers") or [])[:10]]}


def game_invite(m):
    activity, app = m.get("activity") or {}, m.get("application") or {}
    if activity.get("type") not in GAME_INVITES:
        return None
    icon = f"https://cdn.discordapp.com/app-icons/{app['id']}/{app['icon']}.png?size=64" if app.get("id") and app.get("icon") else None
    return {"name": app.get("name") or "", "icon": icon}


def balance(pan):
    """-100 (left only) to 100 (right only)."""
    if not isinstance(pan, dict):
        return 0
    side = lambda key: pan[key] if isinstance(pan.get(key), (int, float)) else 1  # noqa: E731
    return round((side("right") - side("left")) * 100)


def ipc_paths(env=None, platform=None):
    """Where Discord listens, as (path, private). A socket outside the user's own runtime folder must belong to the user."""
    env, platform = os.environ if env is None else env, platform or sys.platform
    if platform == "win32":
        return [(rf"\\.\pipe\discord-ipc-{i}", True) for i in range(10)]
    sockets = lambda folder: [os.path.join(folder, f"discord-ipc-{i}") for i in range(10)]
    out = []
    runtime = env.get("XDG_RUNTIME_DIR")
    if runtime:
        for sub in ("",) + SANDBOXES:
            out += [(p, True) for p in sockets(os.path.join(runtime, sub) if sub else runtime)]
    for folder in dict.fromkeys(d for d in [env.get(k) for k in ("TMPDIR", "TMP", "TEMP")] + ["/tmp"] if d and d != runtime):
        out += [(p, False) for p in sockets(folder)]
    return out


def owned(path):
    try:
        return os.stat(path).st_uid == os.getuid()
    except (OSError, AttributeError):
        return False


class Discord:
    def __init__(self, path, http, on_change, on_notification):
        self.path = path
        self.http = http
        self.on_change = on_change
        self.on_notification = on_notification
        self.creds = {"client_id": ""}
        self.token = None
        self.declined, self.declined_for = set(), None
        try:
            self.token = json.loads(path.read_text("utf-8")) or None
        except (OSError, ValueError):
            pass
        self.renewal_refused = bool((self.token or {}).get("renewal_refused"))  # Public Client off: a new approval about once a week
        if self.token:
            self.declined = set(self.token.get("declined") or []) & set(EXTRAS)
            if self.token.get("asked_messages") and MESSAGES not in (self.token.get("scope") or "").split():
                self.declined.add(MESSAGES)  # declined with an older version: not asked again on upgrade
        self.state = {"status": "no_app", "mute": False, "deaf": False, "ptt": False, "ptt_nokey": False, "input": 100,
                      "output": 100, "channel": None, "members": [], "channels": {}, "messages": False,
                      "notifications": False, "declined": [], "sharing": False, "sharing_app": None, "camera": False, "talking": False, "ping": None, "guild": None, "bitrate": None, "limit": 0,
                      "auto_threshold": True, "threshold": -60, "delay": 20, **dict.fromkeys(OPTIONS + TUNING, False)}
        self.transport = None
        self._writer = None  # the unix socket's StreamWriter: it has to stay referenced while the connection is in use
        self.pending = {}
        self.channel_id = None
        self.guild_id = None
        self.private_call = False
        self.guild_info = {}
        self.read_at = {}
        self.speaking_for = None
        self.me = {}
        self.granted = []
        self.extras, self.asked = set(), set()
        self.refused_for = None
        self.failures = 0
        self.logged_in = False
        self.notes_on = False
        self.ptt_key = True
        self.watched = []
        self.activity = None
        self.renew, self.opened_at = False, 0
        self.followed = []
        self.names = {}
        self.sound_list, self.sounds_at, self.sounds_error, self.sounds_error_until = [], 0, None, 0
        self.nitro, self.nitro_at = None, float("-inf")
        self.guild_chans = {}
        self.rooms, self.room_asked = {}, {}
        self.restart = asyncio.Event()

    def _key(self):
        return (self.creds["client_id"],)

    def _refusal_key(self):
        return self._key() + (frozenset(self.extras),)

    def _save(self, tok):
        """The login, with the optional scopes declined so a restart doesn't ask for them again. Owner-only on POSIX."""
        tok = {k: v for k, v in tok.items() if k != "asked_messages"}
        tok["declined"] = sorted(self.declined)
        tok["renewal_refused"] = self.renewal_refused
        self.token = tok
        try:
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(json.dumps(tok))
            if os.name == "posix":
                os.chmod(self.path, 0o600)
        except OSError as e:
            print("discord: could not save the login:", repr(e), flush=True)

    def _load(self):
        tok = self.token
        return tok if tok and tok.get("access_token") and tok.get("client_id") in (None, self.creds["client_id"]) else None

    def portal(self):
        return PORTAL.format(self.creds["client_id"])

    def configured(self):
        return bool(self.creds.get("client_id"))

    def configure(self, client_id):
        client_id = (client_id or "").strip()
        if (client_id,) == self._key():
            if self.refused_for:  # saving the settings again is a way to be asked again
                self.refused_for = None
                self.reconnect()
            return
        if self.creds["client_id"] and client_id != self.creds["client_id"]:
            self.token, self.renewal_refused = None, False
        self.creds.update(client_id=client_id)
        self.refused_for = None
        self.reconnect()

    def reconnect(self):
        self.restart.set()
        self.close()

    def close(self):
        if not self.transport:
            return
        if self.state["talking"]:  # or the mic could stay open with nothing left to close it
            self._send(1, {"cmd": "PUSH_TO_TALK", "args": {"active": False}, "nonce": str(uuid.uuid4())})
            self.state["talking"] = False
        self.transport.close()
        self.transport = None  # a command sent from here on fails at once instead of waiting for an answer

    def ask_again(self):
        """Shows Discord's window again for everything the deck needs, even what was declined."""
        if self.state["status"] in ("no_app", "closed", "error"):
            raise NotRunning(tr("discord.discord_is_not_running"))
        self.declined.clear()
        self.refused_for = None
        self.renew = True
        self.reconnect()

    def _set(self, **changes):
        self.state.update(changes)
        self.on_change()

    def scopes(self):
        return list(self.granted)

    def wanted_scopes(self):
        if self.configured() and self.declined_for != self._key():
            saved_for = (self.token or {}).get("client_id")
            if self.declined_for is not None or saved_for not in (None, self.creds["client_id"]):
                self.declined.clear()
            self.declined_for = self._key()
        self.declined &= self.extras  # a setting turned off and on again asks again
        return [s for s in EXTRAS if s in self.extras and s not in self.declined]

    def needs_login(self):
        return any(s not in self.granted for s in self.wanted_scopes())

    def want(self, extras):
        extras = {s for s in extras if s in EXTRAS} | self.asked
        if extras == self.extras:
            return
        self.extras = extras
        if self.refused_for and self.refused_for != self._refusal_key():
            self.refused_for = None
            self.reconnect()
        elif self.state["status"] == "ready" and self.needs_login():
            self.reconnect()
        else:
            self._publish_scopes()

    def allow(self, *scopes):
        """Raises until Discord granted these. Using the feature is a way to be asked again after a refusal."""
        if self.state["status"] not in ("ready", "need_auth") or all(s in self.granted for s in scopes):
            return
        if self.state["status"] == "ready":
            self.asked |= set(scopes)
            self.extras = self.extras | self.asked
            self.declined -= set(scopes)
            self.reconnect()
        elif time.monotonic() - self.opened_at > ASK_AGAIN:
            self.ask_again()
        raise NeedsApproval(tr("discord.accept_in_discord"))

    def _in_call(self, *scopes):
        if self.state["status"] == "need_auth" or self.channel_id:
            self.allow(*scopes)
        if not self.channel_id:
            raise RuntimeError(tr("discord.not_in_a_voice_channel"))

    def _publish_scopes(self):
        self.wanted_scopes()
        self.state.update(messages=MESSAGES in self.granted, notifications=NOTIFS in self.granted,
                          declined=sorted(self.declined))


    async def run(self):
        while True:
            self.restart.clear()
            if not self.configured():
                self._set(status="no_app", error=None)
                await self.restart.wait()
                continue
            self.logged_in = False
            try:
                if self.refused_for != self._refusal_key():
                    self.refused_for = None
                    # With Discord closed, each try would flash on every screen: it says so once Discord answers.
                    if self.state["status"] != "closed":
                        self._set(status="connecting", error=None)
                await self._session()
                if not self.refused_for:
                    self._set(status="closed", error=None)
            except NotRunning:
                # Discord quit: after a refusal, it asks again once it is back
                self.refused_for = None
                self._set(status="closed", error=None)
            except ConnectionError:
                self._set(status="closed", error=None)
            except Exception as e:
                self._set(status="error", error=str(e) or type(e).__name__)
            finally:
                self._cleanup()
            self.failures = 0 if self.logged_in else self.failures + 1
            try:
                await asyncio.wait_for(self.restart.wait(), REFUSED_RETRY if self.refused_for else backoff(self.failures))
            except asyncio.TimeoutError:
                pass

    def _cleanup(self):
        if self.transport:
            self.transport.close()
        self.transport = self._writer = None
        self.channel_id = self.guild_id = self.speaking_for = None
        self.followed = []
        self.granted = []
        self.notes_on = False
        self.sound_list, self.sounds_at, self.sounds_error, self.sounds_error_until = [], 0, None, 0
        self.guild_chans.clear()
        self.guild_info.clear()
        self.read_at.clear()
        self.nitro, self.nitro_at = None, float("-inf")
        self.rooms.clear()
        self.room_asked.clear()
        self._fail_pending()
        self._set(channel=None, members=[], messages=False, notifications=False, sharing=False, sharing_app=None, camera=False, talking=False, ping=None,
                  guild=None, bitrate=None, limit=0)

    def _fail_pending(self):
        for fut in self.pending.values():
            if not fut.done():
                fut.set_exception(ConnectionError(tr("discord.discord_is_not_connected")))
        self.pending.clear()

    async def _open(self):
        loop = asyncio.get_running_loop()
        for path, private in ipc_paths():
            if sys.platform != "win32" and (not os.path.exists(path) or (not private and not owned(path))):
                continue  # a socket in /tmp made by another account could read the handshake
            try:
                if sys.platform == "win32":
                    reader = asyncio.StreamReader()
                    transport, _ = await loop.create_pipe_connection(lambda: asyncio.StreamReaderProtocol(reader), path)
                    return reader, transport
                reader, writer = await asyncio.open_unix_connection(path)
                self._writer = writer  # only its transport is used, but a StreamWriter that is collected closes the socket
                return reader, writer.transport
            except OSError:
                continue
        raise NotRunning(tr("discord.discord_is_not_running"))

    async def _session(self):
        reader, self.transport = await self._open()
        if self.state["status"] == "closed" and not self.refused_for:
            self._set(status="connecting", error=None)
        self._send(0, {"v": 1, "client_id": self.creds["client_id"]})
        op, msg = await self._read(reader)
        if op == 2:
            raise RuntimeError(msg.get("message", tr("discord.connection_refused_by_discord")))
        reading = asyncio.create_task(self._read_loop(reader))
        try:
            if self.refused_for == self._refusal_key():
                # refused: keep the connection open without asking, so its end tells when Discord quits
                self._set(status="refused")
                await reading
                return
            try:
                user = self.me = await self._auth()
            except LoginRefused as e:
                self.refused_for = self._refusal_key()
                print("discord:", e, flush=True)
                self._set(status="refused", error=str(e))
                await reading
                return
            self.logged_in = True
            for evt in ("VOICE_SETTINGS_UPDATE", "VOICE_CHANNEL_SELECT"):
                try:
                    await self.cmd("SUBSCRIBE", evt=evt)
                except Exception:
                    pass
            self._voice(await self.cmd("GET_VOICE_SETTINGS"), quiet=True)
            if self.needs_login():  # something new was added while the window was open
                return self.reconnect()
            self._publish_scopes()
            self._set(status="ready", error=None, user=user.get("global_name") or user.get("username"), user_id=user.get("id"))
            await self.sync_notes()
            await self._channel()
            for evt, scope in (("SCREENSHARE_STATE_UPDATE", SHARE[0]), ("VIDEO_STATE_UPDATE", VIDEO[0]), ("VOICE_CONNECTION_STATUS", "rpc")):
                if scope in self.granted:
                    try:
                        await self.cmd("SUBSCRIBE", evt=evt)
                    except Exception:
                        pass
            if self.activity:
                try:
                    await self._show_activity()
                except RpcError as e:
                    print("discord: could not show the status again:", e, flush=True)
            await self.watch(self.watched)
            await reading
        finally:
            reading.cancel()
            # Its end fails what still waits for an answer, which must not be the first requests of the next connection.
            await asyncio.wait([reading])


    def _send(self, op, payload):
        if not self.transport:
            return
        data = json.dumps(payload).encode()
        self.transport.write(struct.pack("<II", op, len(data)) + data)

    async def _read(self, reader):
        op, length = struct.unpack("<II", await reader.readexactly(8))
        return op, json.loads(await reader.readexactly(length))

    async def _read_loop(self, reader):
        try:
            while True:
                try:
                    op, msg = await self._read(reader)
                except (asyncio.IncompleteReadError, OSError, ValueError):
                    return
                if op == 3:
                    self._send(4, msg)
                elif op == 2:
                    return
                elif op == 1:
                    fut = self.pending.pop(msg.get("nonce"), None)
                    if fut and not fut.done():
                        if msg.get("evt") == "ERROR":
                            data = msg.get("data") or {}
                            fut.set_exception(RpcError(data.get("message") or tr("discord.discord_error"), data.get("code") or 0))
                        else:
                            fut.set_result(msg.get("data"))
                    elif msg.get("cmd") == "DISPATCH":
                        try:
                            self._event(msg.get("evt"), msg.get("data") or {})
                        except Exception as e:
                            print("discord: unreadable event:", repr(e), flush=True)
        finally:
            # a login window still open ends now as "no answer", not as a refusal two minutes later
            self._fail_pending()

    async def cmd(self, name, args=None, evt=None, timeout=15):
        if not self.transport:
            raise ConnectionError(tr("discord.discord_is_not_connected"))
        nonce = str(uuid.uuid4())
        fut = asyncio.get_running_loop().create_future()
        self.pending[nonce] = fut
        payload = {"cmd": name, "args": args or {}, "nonce": nonce}
        if evt:
            payload["evt"] = evt
        try:
            self._send(1, payload)
            return await asyncio.wait_for(fut, timeout)
        finally:
            self.pending.pop(nonce, None)


    async def _exchange(self, scope=None, **fields):
        data = {"client_id": self.creds["client_id"], **fields}
        async with self.http.post(TOKEN_URL, data=data) as r:
            if r.status in (400, 401):
                return None
            if r.status >= 300:
                raise TokenError(tr("discord.token_service_answered_http", status=r.status))
            tok = await r.json(content_type=None)
        if not isinstance(tok, dict) or not tok.get("access_token"):
            return None
        tok["expires_at"] = time.time() + (tok.get("expires_in") or 3600)
        tok["scope"] = tok.get("scope") or scope or ""
        tok["client_id"] = self.creds["client_id"]
        return tok

    async def _authenticate(self, tok, new=False):
        """AUTHENTICATE; a new login is saved only once Discord took it, so a refused one never replaces one that works."""
        r = await self.cmd("AUTHENTICATE", {"access_token": tok["access_token"]}) or {}
        saved = (tok.get("scope") or "").split()
        scopes = r.get("scopes")
        self.granted = [s for s in scopes if isinstance(s, str)] if isinstance(scopes, list) else saved
        if isinstance(scopes, list) and any(s not in self.granted for s in saved):
            self._save({**tok, "scope": " ".join(self.granted)})
        elif new:
            self._save(tok)
        else:
            self.token = tok
        return r.get("user") or {}

    async def _login(self, extras):
        """AUTHORIZE (the approval window) → PKCE token exchange → AUTHENTICATE."""
        self.opened_at = time.monotonic()
        self._set(status="need_auth")
        verifier, challenge = pkce()
        args = {"client_id": self.creds["client_id"], "response_type": "code", "scopes": BASE + list(extras),
                "code_challenge": challenge, "code_challenge_method": "S256"}
        try:
            grant = await self.cmd("AUTHORIZE", args, timeout=AUTH_WAIT)
        except asyncio.TimeoutError:
            raise LoginRefused(tr("discord.not_approved_in_time"), prompt=True) from None
        except RpcError as e:
            raise LoginRefused(refusal(str(e)), prompt=True) from None
        code = (grant or {}).get("code")
        if not code:
            raise ConnectionError(tr("discord.discord_is_not_connected"))
        try:
            tok = await self._exchange(grant_type="authorization_code", code=code, redirect_uri=REDIRECT, code_verifier=verifier)
        except (aiohttp.ClientError, asyncio.TimeoutError, TokenError, ValueError) as e:
            # the code is single-use: retrying would only show the window again
            raise LoginRefused(tr("discord.login_not_finished", error=str(e) or type(e).__name__)) from None
        if not tok:
            raise LoginRefused(tr("discord.redirect_refused", redirect=REDIRECT, url=self.portal()))
        try:
            return await self._authenticate(tok, new=True)
        except (RpcError, asyncio.TimeoutError) as e:
            raise LoginRefused(tr("discord.new_login_refused", error=str(e) or type(e).__name__)) from None

    async def _auth(self):
        self.granted = []
        wanted = self.wanted_scopes()
        tok = self._load()
        user = None
        renew, self.renew = self.renew, False
        if tok and (renew or any(s not in (tok.get("scope") or "").split() for s in wanted)):
            try:
                user = await self._login(wanted)
            except LoginRefused as e:
                missing = {s for s in wanted if s not in (tok.get("scope") or "").split()}
                print("discord:", e, "Going on without", " ".join(sorted(missing)), flush=True)
                self.declined |= missing
        if user is None and tok:
            if tok.get("expires_at", 0) - time.time() < REFRESH_BEFORE:
                fresh = await self._exchange(scope=tok.get("scope"), grant_type="refresh_token", refresh_token=tok.get("refresh_token") or "")
                self.renewal_refused = not fresh
                if fresh:
                    self._save(fresh)  # at once: the refresh token it replaces may no longer work
                else:
                    print("discord: the refresh was refused, a new approval is asked once the login expires", flush=True)
                    self._save(tok)
                tok = fresh or (tok if tok.get("expires_at", 0) > time.time() else None)
            if tok:
                try:
                    user = await self._authenticate(tok)
                except (RpcError, asyncio.TimeoutError) as e:
                    print("discord: the saved login no longer works:", e, flush=True)
        if user is None:
            user = await self._login(self.wanted_scopes())
        self.declined |= {s for s in wanted if s not in self.granted}
        if self.token and sorted(self.declined) != self.token.get("declined"):
            self._save(self.token)
        return user


    def _voice(self, settings, quiet=False):
        changes = {"mute": settings.get("mute", False), "deaf": settings.get("deaf", False)}
        mode = settings.get("mode")
        if isinstance(mode, dict):
            changes["ptt"] = mode.get("type") == "PUSH_TO_TALK"
            if "shortcut" in mode:
                self.ptt_key = isinstance(mode["shortcut"], list) and len(mode["shortcut"]) > 0
            if not changes["ptt"]:
                changes["talking"] = False
            changes["ptt_nokey"] = changes["ptt"] and not self.ptt_key
            if isinstance(mode.get("auto_threshold"), bool):
                changes["auto_threshold"] = mode["auto_threshold"]
            changes.update({k: round(mode[k]) for k in ("threshold", "delay") if isinstance(mode.get(k), (int, float))})
        for side in ("input", "output"):
            if isinstance(settings.get(side), dict) and "volume" in settings[side]:
                changes[side] = round(settings[side]["volume"])
        changes.update({o: bool(settings[o]) for o in OPTIONS + TUNING if o in settings})
        self.state.update(changes)
        if not quiet:
            self.on_change()

    async def sync_notes(self):
        want = NOTIFS in self.extras and NOTIFS in self.granted and self.state["status"] == "ready"
        if want == self.notes_on or not self.transport:
            return
        try:
            await self.cmd("SUBSCRIBE" if want else "UNSUBSCRIBE", evt="NOTIFICATION_CREATE")
            self.notes_on = want
        except Exception:
            pass

    @staticmethod
    def _member(v):
        u, vs = v["user"], v.get("voice_state", {})
        return {
            "id": u["id"],
            "name": v.get("nick") or u.get("global_name") or u.get("username"),
            "avatar": avatar_url(u),
            "mute": bool(vs.get("mute") or vs.get("self_mute")),
            "deaf": bool(vs.get("deaf") or vs.get("self_deaf")),
            "local_mute": bool(v.get("mute")),
            "volume": round(v.get("volume", 100)),
            "balance": balance(v.get("pan")),
            "speaking": False,
        }

    async def _channel(self):
        chan = await self.cmd("GET_SELECTED_VOICE_CHANNEL")
        new_id = chan["id"] if chan else None
        same = new_id == self.channel_id
        if not same:
            # no ring counts until both speaking events follow the new channel, and none carries over
            self.speaking_for = None
            for cid, verb in ((self.channel_id, "UNSUBSCRIBE"), (new_id, "SUBSCRIBE")):
                for evt in VOICE_EVENTS if cid else []:
                    try:
                        await self.cmd(verb, {"channel_id": cid}, evt=evt)
                    except Exception:
                        pass
            self.channel_id = new_id
            self.speaking_for = new_id
            self.sounds_at = 0
            if self.state["talking"]:
                try:
                    await self.talk(False)
                except Exception:
                    self.state["talking"] = False
        self.guild_id = chan.get("guild_id") if chan else None
        self.private_call = bool(chan) and chan.get("type") in PRIVATE_TYPES
        talking = {m["id"] for m in self.state["members"] if m["speaking"]} if same else set()
        members = [self._member(v) for v in chan.get("voice_states", [])] if chan else []
        if chan and self.me.get("id") and all(m["id"] != self.me["id"] for m in members):
            members.append(self._member({"user": self.me}))
        for m in members:
            m["speaking"] = m["id"] in talking
        if chan and chan.get("name"):
            self.names[new_id] = chan["name"]
        self._set(channel=(chan.get("name") or "") if chan else None, members=members, guild=self.guild_info.get(self.guild_id),
                  bitrate=chan.get("bitrate") if chan else None, limit=(chan.get("user_limit") or 0) if chan else 0)
        if self.guild_id and self.guild_id not in self.guild_info:
            guild_id, found = self.guild_id, await self._guild(self.guild_id)
            if found and guild_id == self.guild_id:
                self._set(guild=found)

    async def _guild(self, guild_id):
        try:
            g = await self.cmd("GET_GUILD", {"guild_id": guild_id}, timeout=5) or {}
        except Exception:
            return None
        self.guild_info[guild_id] = {"name": g.get("name") or "", "icon": g.get("icon_url")}
        return self.guild_info[guild_id]


    def _message(self, m):
        author = m.get("author") or {}
        mentions = {u.get("id"): u.get("global_name") or u.get("username") for u in m.get("mentions") or []}
        text = m.get("content") or ""
        text = re.sub(r"<@!?(\d+)>", lambda x: "@" + (mentions.get(x.group(1)) or tr("discord.someone")), text)
        text = re.sub(r"<@&\d+>", "@" + tr("discord.role"), text)
        text = re.sub(r"<#(\d+)>", lambda x: "#" + self.names[x.group(1)] if self.names.get(x.group(1)) else tr("discord.channel_text"), text)
        text = re.sub(r"<a?:(\w+):\d+>", r":\1:", text)  # <t:unix:style> stays: the widget writes it in local time
        files = []
        for a in m.get("attachments") or []:
            kind = (a.get("content_type") or "").split("/")[0]
            files.append({"kind": kind if kind in ("image", "video") else "file", "name": a.get("filename"),
                          "url": a.get("url"), "preview": media_preview(a.get("proxy_url"), a.get("width"), a.get("height"))})
        embeds = []
        for e in m.get("embeds") or []:
            picture = e.get("thumbnail") or e.get("image") or {}
            embeds.append({
                "site": (e.get("provider") or {}).get("name") or (e.get("author") or {}).get("name"),
                "title": e.get("title"), "text": (e.get("description") or "")[:300], "url": e.get("url"),
                "video": bool(e.get("video")),
                "image": media_preview(picture.get("proxy_url"), picture.get("width"), picture.get("height")),
                "fields": [{"name": f.get("name"), "value": (f.get("value") or "")[:120]} for f in (e.get("fields") or [])[:4]],
            })
        for sticker in m.get("sticker_items") or []:
            if sticker.get("format_type") == 3 or not snowflake(sticker.get("id")):  # an animation only Discord can play
                text = f"{text} :{sticker.get('name') or ''}:".strip()
                continue
            url = f"https://media.discordapp.net/stickers/{sticker['id']}.{'gif' if sticker.get('format_type') == 4 else 'png'}?size=160"
            files.append({"kind": "image", "name": sticker.get("name"), "url": url, "preview": url, "sticker": True})
        if m.get("type") == CALL_MESSAGE:
            text = tr("discord.started_a_call")
        me = self.me.get("id")
        color = m.get("author_color")
        return {"id": m.get("id"), "author": m.get("nick") or person(author) or "?",
                "color": color if isinstance(color, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", color) and color != "#000000" else None,
                "edited": bool(m.get("edited_timestamp")), "pinned": bool(m.get("pinned")), "reactions": reactions(m), "poll": poll(m), "game": game_invite(m),
                "avatar": avatar_url(author) if author.get("id") else None, "text": text[:600], "time": m.get("timestamp"),
                "files": files, "embeds": embeds, "self": bool(me) and author.get("id") == me,
                "mention": bool(me) and (me in mentions or bool(m.get("mention_everyone")))}

    @staticmethod
    def _marks(chan):
        chan["latest"] = next((m["id"] for m in reversed(chan["messages"]) if not m.get("self")), None)
        chan["mention"] = next((m["id"] for m in reversed(chan["messages"]) if m.get("mention")), None)
        return chan

    async def read(self, cid):
        chan = await self.cmd("GET_CHANNEL", {"channel_id": cid}) or {}
        private, avatar = chan.get("type") in PRIVATE_TYPES, None
        calls = [self._member(v) for v in chan.get("voice_states") or []] if private else []
        if private:
            # Discord names neither a direct message nor a group without a title: whoever wrote or called is who it is with.
            people = {u["id"]: u for u in [*(v.get("user") or {} for v in chan.get("voice_states") or []), *(m.get("author") or {} for m in chan.get("messages") or [])]
                      if u.get("id") and u["id"] != self.me.get("id")}
            chan["name"] = chan.get("name") or ", ".join(filter(None, map(person, list(people.values())[:3]))) or None
            avatar = avatar_url(next(iter(people.values()))) if people and chan["type"] == 1 else None
        if chan.get("name"):
            self.names[cid] = chan["name"]
        messages = sorted(chan.get("messages") or [], key=lambda m: int(m["id"]) if str(m.get("id", "")).isdigit() else 0)
        self.read_at[cid] = time.monotonic()
        return self._marks({"name": chan.get("name") or self.names.get(cid), "guild_id": chan.get("guild_id"), "private": private, "group": chan.get("type") == 3,
                            "avatar": avatar, "topic": (chan.get("topic") or "")[:300], "call": calls,
                            "messages": [self._message(m) for m in messages][-KEEP:]})

    async def freshen(self):
        """Reads again the followed channel read longest ago."""
        cid = min(self.followed, key=lambda c: self.read_at.get(c, 0), default=None)
        if cid and time.monotonic() - self.read_at.get(cid, 0) >= READ_AGAIN:
            await self.reread(cid)

    async def reread(self, cid):
        self.read_at[cid] = time.monotonic()
        before = (self.state["channels"].get(cid) or {}).get("messages")
        try:
            chan = await self.read(cid)
        except Exception:
            return
        if (self.state["channels"].get(cid) or {}).get("messages") is not before:  # a message came in meanwhile, maybe newer than this answer
            self.read_at[cid] = 0
            return
        if cid in self.followed and chan != self.state["channels"].get(cid):
            self._set(channels={**self.state["channels"], cid: chan})

    async def _unfollow(self, cid):
        for evt in MESSAGE_EVENTS:
            try:
                await self.cmd("UNSUBSCRIBE", {"channel_id": cid}, evt=evt)
            except Exception:
                pass
        if cid in self.followed:
            self.followed.remove(cid)

    async def watch(self, channel_ids):
        self.watched = list(dict.fromkeys(channel_ids))
        if not self.transport or self.state["status"] != "ready" or MESSAGES not in self.granted:
            return
        wanted = set(self.watched)
        for cid in [c for c in self.followed if c not in wanted]:
            await self._unfollow(cid)
        channels = {k: v for k, v in self.state["channels"].items() if k in wanted}
        for cid in self.watched:
            if cid in self.followed:
                continue
            while len(self.followed) >= FOLLOW_MAX:
                oldest = self.followed[0]
                await self._unfollow(oldest)
                channels[oldest] = {"name": self.names.get(oldest), "messages": [], "error": tr("discord.too_many_channels", max=FOLLOW_MAX)}
            try:
                channels[cid] = await self.read(cid)
                for evt in MESSAGE_EVENTS:
                    await self.cmd("SUBSCRIBE", {"channel_id": cid}, evt=evt)
                self.followed.append(cid)
            except Exception as e:
                channels[cid] = {"name": self.names.get(cid), "messages": [], "error": str(e)}
        self._set(channels=channels)

    async def guilds(self):
        return (await self.cmd("GET_GUILDS")).get("guilds", [])

    async def channels(self, guild_id):
        found = (await self.cmd("GET_CHANNELS", {"guild_id": guild_id})).get("channels", [])
        self.names.update({c["id"]: c["name"] for c in found if c.get("id") and c.get("name")})
        return found

    async def voice_channels(self, guild_id):
        at, chans = self.guild_chans.get(guild_id, (0, None))
        if chans is None or time.monotonic() - at > GUILD_CHANNELS_EVERY:
            chans = [c for c in await self.channels(guild_id) if c.get("type") in VOICE_TYPES]
            self.guild_chans[guild_id] = (time.monotonic(), chans)
        return chans

    async def lobby(self, guilds, first=()):
        """
        Who is in the voice channels of these servers, read within a budget: at most ROOMS_PER_PASS GET_CHANNEL per
        call, the pinned channels first, then those asked longest ago. A read older than ROOM_STALE shows nobody.
        """
        known = {}
        for g in guilds:
            try:
                known[g] = await self.voice_channels(g)
            except Exception as e:
                print("discord: voice channels of", g, "unreadable:", repr(e), flush=True)
        ids = list(dict.fromkeys(c["id"] for chans in known.values() for c in chans))
        pinned = set(first)
        order = sorted(range(len(ids)), key=lambda i: (ids[i] not in pinned, self.room_asked.get(ids[i], float("-inf")), i))
        pick = [ids[i] for i in order][:ROOMS_PER_PASS]
        now = time.monotonic()
        for cid in pick:
            self.room_asked[cid] = now
        found = await asyncio.gather(*(self.cmd("GET_CHANNEL", {"channel_id": cid}, timeout=5) for cid in pick), return_exceptions=True)
        for cid, f in zip(pick, found):
            if not isinstance(f, BaseException):
                self.rooms[cid] = (time.monotonic(), [self._member(v) for v in (f or {}).get("voice_states") or []], (f or {}).get("user_limit") or 0)
        live = set(ids)
        now = time.monotonic()
        for cid in [c for c, (at, *_) in self.rooms.items() if c not in live or now - at > ROOM_STALE]:
            del self.rooms[cid]
        for cid in [c for c in self.room_asked if c not in live]:
            del self.room_asked[cid]
        here = [m for m in self.state["members"]]
        return {g: [{"id": c["id"], "name": c.get("name"),
                     "members": here if c["id"] == self.channel_id else self.rooms.get(c["id"], (0, []))[1],
                     "limit": self.state["limit"] if c["id"] == self.channel_id else self.rooms.get(c["id"], (0, [], 0))[2]} for c in chans]
                for g, chans in known.items()}


    async def sounds(self):
        now = time.monotonic()
        if self.sounds_error and now < self.sounds_error_until:
            raise RpcError(self.sounds_error)
        if self.sounds_at and now - self.sounds_at < SOUNDS_CACHE:
            return self.sound_list
        if not self.channel_id:
            if self.sound_list:
                return self.sound_list
            raise RuntimeError(tr("discord.join_a_voice_channel_to_list_sounds"))
        try:
            answer = await self.cmd("GET_SOUNDBOARD_SOUNDS", timeout=8)
        except RpcError as e:
            self.sounds_error = str(e)
            self.sounds_error_until = time.monotonic() + (SOUNDS_RETRY if e.code == UNKNOWN_COMMAND else SOUNDS_REFUSED)
            self.sounds_at = 0
            raise
        self.sound_list, self.sounds_at, self.sounds_error = parse_sounds(answer), time.monotonic(), None
        return self.sound_list

    async def playable(self):
        """The sounds this account can play in this call: Discord lists every server's, but without Nitro refuses those from elsewhere."""
        found = await self.sounds()
        if self.nitro is None and time.monotonic() - self.nitro_at >= SOUNDS_RETRY:
            self.nitro_at = time.monotonic()
            try:
                async with self.http.get(ME_URL, headers={"Authorization": f"Bearer {self.token['access_token']}"}, timeout=aiohttp.ClientTimeout(total=8)) as r:
                    if r.status == 200:
                        self.nitro = (await r.json()).get("premium_type") == NITRO
            except Exception as e:
                print("discord: the account's plan is unknown, every sound stays listed:", type(e).__name__, flush=True)
        return [s for s in found if self.nitro is not False or s["guild"] in (None, self.guild_id)]

    async def play_sound(self, sound_id, guild_id=None):
        if self.state["status"] == "need_auth" or self.channel_id:
            self.allow(SOUNDS)
        if not self.channel_id:
            raise RuntimeError(tr("discord.join_a_voice_channel_to_play_sounds"))
        # Discord lists its own sounds with guild_id "0" and wants that back, or it answers "Invalid Sound."
        await self.cmd("PLAY_SOUNDBOARD_SOUND", {"sound_id": str(sound_id), "guild_id": str(guild_id or "0")})

    def can_share(self):
        self._in_call(*SHARE)

    async def share(self, pid=None):
        """
        Stops the current share. Without one, Discord shares the game it detects, or opens its own picker.
        With `pid` (Windows), it starts that program instead, but keeps it only when it knows it as a game.
        """
        self.can_share()
        await self.cmd("TOGGLE_SCREENSHARE", {"pid": pid} if pid else {})

    async def camera(self):
        self._in_call(*VIDEO)
        await self.cmd("TOGGLE_VIDEO")

    async def talk(self, on):
        """Holds Discord's push to talk down, or lets it go."""
        if on:
            self._in_call(SOUNDS)
        await self.cmd("PUSH_TO_TALK", {"active": on})
        self._set(talking=on)

    async def set_option(self, option):
        if option not in OPTIONS:
            raise ValueError(option)
        await self.cmd("SET_VOICE_SETTINGS", {option: not self.state[option]})

    async def devices(self, side):
        found = (await self.cmd("GET_VOICE_SETTINGS") or {}).get(side) or {}
        return [d for d in found.get("available_devices") or [] if d.get("id")]

    async def set_device(self, side, device):
        await self.cmd("SET_VOICE_SETTINGS", {side: {"device_id": device}})

    async def tune(self, key, value):
        if key in MODES:
            limits = MODES[key]
            value = bool(value) if limits is None else max(limits[0], min(limits[1], round(float(value))))
            await self.cmd("SET_VOICE_SETTINGS", {"mode": {key: value, **({"auto_threshold": False} if key == "threshold" else {})}})
        elif key in OPTIONS + TUNING:
            await self.cmd("SET_VOICE_SETTINGS", {key: bool(value)})
        else:
            raise ValueError(key)

    async def invite(self, channel=None, max_age=86400, max_uses=0, temporary=False):
        if not channel:
            self._in_call()
        # Without `unique`, Discord hands out the same link again: one meant for a single use would already be spent.
        return "https://discord.gg/" + (await self.cmd("CREATE_CHANNEL_INVITE", {
            "channel_id": channel or self.channel_id, "max_age": max_age, "max_uses": max_uses, "temporary": temporary, "unique": bool(max_uses)}))["code"]

    async def set_activity(self, activity):
        # Discord refuses a line of one character.
        self.activity = {k: v[:128].ljust(2) if k in ("details", "state", "name") else v for k, v in (activity or {}).items()} or None
        await self._show_activity()

    async def _show_activity(self):
        await self.cmd("SET_ACTIVITY", {"pid": os.getpid(), "activity": self.activity})

    async def select_text(self, channel_id):
        await self.cmd("SELECT_TEXT_CHANNEL", {"channel_id": channel_id})

    async def open_message(self, guild_id, channel_id, message_id):
        await self.cmd("OPEN_MESSAGE", {"guild_id": guild_id or "@me", "channel_id": channel_id, "message_id": message_id, "pid": os.getpid()})


    def _event(self, evt, data):
        members = self.state["members"]
        if evt == "VOICE_SETTINGS_UPDATE":
            self._voice(data)
        elif evt == "VOICE_CHANNEL_SELECT":
            asyncio.create_task(self._channel())
        elif evt in ("VOICE_STATE_CREATE", "VOICE_STATE_UPDATE"):
            m = self._member(data)
            old = next((x for x in members if x["id"] == m["id"]), None)
            m["speaking"] = bool(old and old["speaking"])
            self._set(members=[m if x["id"] == m["id"] else x for x in members] if old else members + [m])
        elif evt == "VOICE_STATE_DELETE":
            self._set(members=[x for x in members if x["id"] != data["user"]["id"]])
        elif evt in SPEAKING:
            # one still on its way from the channel just left, or one before both subscriptions are in place, is dropped
            channel = data.get("channel_id")
            if not self.speaking_for or (channel and channel != self.speaking_for):
                return
            talking = evt == "SPEAKING_START"
            self._set(members=[{**m, "speaking": talking} if m["id"] == data.get("user_id") else m for m in members])
        elif evt == "SCREENSHARE_STATE_UPDATE":
            self._set(sharing=bool(data.get("active")), sharing_app=((data.get("application") or {}).get("name") or None) if data.get("active") else None)
        elif evt == "VIDEO_STATE_UPDATE":
            self._set(camera=bool(data.get("active")))
        elif evt == "VOICE_CONNECTION_STATUS":
            ping = round(data.get("last_ping") or 0) if data.get("state") == "VOICE_CONNECTED" else None
            if ping != self.state["ping"]:
                self._set(ping=ping)
        elif evt == "NOTIFICATION_CREATE":
            if NOTIFS in self.extras:
                msg = data.get("message") or {}
                self.on_notification({"title": data.get("title") or "Discord", "body": data.get("body") or "", "channel": snowflake(data.get("channel_id")),
                                      "guild": snowflake(msg.get("guild_id")), "message": self._message(msg) if snowflake(msg.get("id")) else None})
        elif evt in MESSAGE_EVENTS:
            chan = self.state["channels"].get(data.get("channel_id"))
            msg = data.get("message") or {}
            if not chan or not msg.get("id"):
                return
            rest = [m for m in chan["messages"] if m["id"] != msg["id"]]
            if evt == "MESSAGE_DELETE":
                chan["messages"] = rest
            elif evt == "MESSAGE_CREATE":
                chan["messages"] = (rest + [self._message(msg)])[-KEEP:]
            else:
                # The preview of a link arrives as an update without its author.
                kept = [*(() if msg.get("author") else ("author", "avatar", "color", "self", "time")), *(() if "reactions" in msg else ("reactions",)), *(() if "content" in msg else ("text",))]
                chan["messages"] = [{**self._message(msg), **{k: m[k] for k in kept}} if m["id"] == msg["id"] else m for m in chan["messages"]]
            self._marks(chan)
            self.on_change()


    async def set_mute(self, value=None):
        await self.cmd("SET_VOICE_SETTINGS", {"mute": (not self.state["mute"]) if value is None else bool(value)})

    async def set_deaf(self, value=None):
        await self.cmd("SET_VOICE_SETTINGS", {"deaf": (not self.state["deaf"]) if value is None else bool(value)})

    async def set_ptt(self, value=None):
        on = (not self.state["ptt"]) if value is None else bool(value)
        # only the type: Discord keeps the key, the delay and the sensitivity as they are
        data = await self.cmd("SET_VOICE_SETTINGS", {"mode": {"type": "PUSH_TO_TALK" if on else "VOICE_ACTIVITY"}})
        if isinstance(data, dict):
            self._voice({"mute": self.state["mute"], "deaf": self.state["deaf"], **data})

    async def set_volume(self, side, percent):
        await self.cmd("SET_VOICE_SETTINGS", {side: {"volume": max(0, min(100, round(percent)))}})

    async def leave(self):
        await self.cmd("SELECT_VOICE_CHANNEL", {"channel_id": None})

    async def join(self, channel_id):
        await self.cmd("SELECT_VOICE_CHANNEL", {"channel_id": channel_id, "force": True})

    async def set_user(self, user_id, volume=None, mute=None, pan=None):
        args = {"user_id": user_id}
        if volume is not None:
            args["volume"] = max(0, min(200, round(volume)))
        if mute is not None:
            args["mute"] = bool(mute)
        if pan is not None:
            pan = max(-100, min(100, round(pan))) / 100
            args["pan"] = {"left": min(1, 1 - pan), "right": min(1, 1 + pan)}
        data = await self.cmd("SET_USER_VOICE_SETTINGS", args)
        for m in self.state["members"]:
            if m["id"] == user_id:
                m["volume"] = round(data.get("volume", m["volume"]))
                m["local_mute"] = bool(data.get("mute", m["local_mute"]))
                m["balance"] = balance(data["pan"]) if data.get("pan") else m["balance"]
        self.on_change()

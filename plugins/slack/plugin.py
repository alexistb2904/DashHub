"""Slack: unread mentions and direct messages, read with a user token of the user's own Slack app.

Each poll (every minute at most) makes two searches (search.messages, Tier 2: about 20 a minute), looks up at most
MAX_PEOPLE new names (users.info) and at most MAX_MARKS read positions (conversations.info, conversations.replies).
Slack has no endpoint that gives unread counts to a user token (users.counts only works with the web client's session
tokens), so a message counts as unread when it is newer than the user's read position in its conversation or thread.
"""

import asyncio
import os
import re
import sys
import time
from urllib.parse import urlsplit

import aiohttp
from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.platform import xdg
from dashhub.api import Plugin, action, field, preset

API = "https://slack.com/api/"
SCOPES = ("search:read", "users:read", "channels:read", "groups:read", "im:read", "mpim:read",
          "channels:history", "groups:history", "im:history", "mpim:history")
MANIFEST = {"display_information": {"name": "DashHub", "description": "Mentions and unread direct messages on my DashHub screens (read-only)."},
            "oauth_config": {"scopes": {"user": list(SCOPES)}},
            "settings": {"org_deploy_enabled": False, "socket_mode_enabled": False, "token_rotation_enabled": False}}
INTERVAL = 60
SEARCH_COUNT = 20
MAX_PEOPLE = 10
MAX_MARKS = 15
MAX_TEXT = 140
MAX_NAME = 60
KEEP = 20
BACKOFF = (60, 120, 240, 480, 900)
AUTH_ERRORS = {"invalid_auth", "not_authed", "token_revoked", "token_expired", "account_inactive", "no_permission"}
GONE = {"channel_not_found", "thread_not_found", "not_in_channel", "user_not_found", "user_not_visible", "method_not_supported_for_channel_type"}
BLANK = {"connected": False, "mentions": 0, "unread_dms": 0, "unread": 0, "recent": []}

TOKEN = re.compile(r"<((?:[@#!]|[a-z][a-z0-9+.-]*:)[^<>]*)>", re.IGNORECASE)
MENTIONED = re.compile(r"<@([UW][A-Z0-9]+)")
URL_LABEL = re.compile(r"^\s*(?:[a-z][a-z0-9+.-]*:\S+|[^\s/?#]+\.[^\s/?#]+[/?#]\S*)\s*$", re.IGNORECASE)
SPACES = re.compile(r"[\s\x00-\x1f\x7f]+")
THREAD = re.compile(r"[?&]thread_ts=(\d+\.\d+)")


def manifest_yaml():
    d, user = MANIFEST["display_information"], MANIFEST["oauth_config"]["scopes"]["user"]
    lines = ["display_information:", f"  name: {d['name']}", f"  description: {d['description']}", "oauth_config:", "  scopes:", "    user:",
             *[f"      - {s}" for s in user], "settings:", *[f"  {k}: {str(v).lower()}" for k, v in MANIFEST["settings"].items()]]
    return "\n".join(lines) + "\n"


def open_url(url):
    """Opens an address in the PC's default browser (or the Slack app, which claims slack.com links)."""
    if sys.platform == "win32":
        os.startfile(url)
    else:
        xdg.spawn(["open" if sys.platform == "darwin" else "xdg-open", url])


def fold(text, limit):
    text = SPACES.sub(" ", text or "").strip()
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def clean_name(name):
    return fold(name, MAX_NAME) or None


def ts_of(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def safe_link(url):
    """Only an https link on slack.com, as Slack gives it: anything else is never opened."""
    try:
        parts = urlsplit(url or "")
        host = parts.hostname or ""
    except ValueError:
        return None
    ok = parts.scheme == "https" and parts.port is None and not parts.username and (host == "slack.com" or host.endswith(".slack.com"))
    return url if ok else None


def plain(text, name_of):
    """Slack's markup as one line of plain text: <@U1> is @name, <url|label> is the label, a bare link is its host."""
    def token(m):
        inner = m.group(1)
        target, _, label = inner.partition("|")
        kind, rest = target[0], target[1:]
        if kind == "@":
            return "@" + (label or name_of(rest) or "…")
        if kind == "#":
            return "#" + (label or "…")
        if kind == "!":
            return label or "@" + rest.split("^")[0]
        if label and not URL_LABEL.match(label):
            return label
        parts = urlsplit(target)
        return parts.hostname if parts.scheme in ("http", "https") and parts.hostname else "[link]"
    linked = TOKEN.sub(token, text or "")
    return fold(linked.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&"), MAX_TEXT)


def group_name(name):
    """A group DM's name ("mpdm-ann--bob--me-1") as "ann, bob, me"."""
    return ", ".join(p for p in re.sub(r"-\d+$", "", re.sub(r"^mpdm-", "", name)).split("--") if p)


class SlackError(Exception):
    def __init__(self, code, retry=None, needed=None):
        super().__init__(code)
        self.code, self.retry, self.needed = code, retry, needed


class Slack(Plugin):
    id = "slack"
    scope = "network"
    name = "slack.name"
    description = "slack.description"
    icon = "slack"
    opt_in = True
    on_demand = True
    setup_help = "slack.token_help"
    interval = INTERVAL
    problem = None
    extra_scopes = ()
    def wanted(self):
        return bool(self.config.get("notify", True))

    settings = [
        field("token", "slack.token", kind="secret", required=True, help="slack.token_help"),
        field("notify", "slack.notify", kind="bool", default=True, quick=True, help="slack.notify_help"),
    ]
    widgets = [
        dict(type="slack.mentions", may=["slack.open_message"], label="slack.mentions_widget", icon="chat", w=4, h=4, fields=[
            field("dms", "slack.show_dms", kind="bool", default=True),
            field("text", "slack.show_text", kind="bool", default=True, help="slack.show_text_help"),
            field("channel", "slack.channel_filter", help="slack.channel_filter_help"),
        ]),
    ]
    stream_deck_support = {"slack.mentions": "simple"}
    presets = [
        preset("slack.unread_mentions", "chat", "value", w=2, h=2, label="slack.unread_mentions", icon="chat", text="{slack.mentions}"),
        preset("slack.unread_dms", "send", "value", w=2, h=2, label="slack.unread_dms", icon="send", text="{slack.unread_dms}"),
    ]

    async def start(self):
        self._reset()
        self.publish(dict(BLANK))

    async def configure(self):
        self._reset()
        self.publish(dict(BLANK))

    def _reset(self):
        self.me = self.me_name = None
        self.extra_scopes = []
        self.items = {}
        self.people = {}      # user id -> name (None: Slack doesn't show that person)
        self.marks = {}       # "channel" or "channel:thread" -> last_read ts, None when Slack keeps none
        self.checked = {}
        self.round = 0
        self.notified = set()
        self.since = None     # Slack time of the first successful poll: nothing older is announced
        self.problem = None
        self.rejected = False
        self.failures = 0
        self.due = 0

    def _token(self):
        return str(self.config.get("token") or "").strip()

    def status(self):
        token = self._token()
        if not token:
            return self.t("slack.status_setup")
        if not token.startswith("xoxp-"):
            return self.t("slack.status_not_user_token")
        if self.problem:
            return self.problem
        if self.extra_scopes:
            return self.t("slack.status_extra_scopes", scopes=", ".join(self.extra_scopes))
        return None

    def redact(self, key, value):
        # View-only screens see who wrote and where, never what was written nor the link to it.
        if key == "slack" and isinstance(value, dict):
            return {**value, "recent": [{**m, "text": "", "permalink": ""} for m in value.get("recent", [])]}
        return value

    def routes(self):
        return [("GET", "manifest", self._manifest)]

    async def _manifest(self, req):
        if req.query.get("format") == "json":
            return web.json_response(MANIFEST)
        return web.Response(text=manifest_yaml(), content_type="text/plain")

    async def poll(self):
        token = self._token()
        if not token or not token.startswith("xoxp-"):
            return dict(BLANK)
        now = time.monotonic()
        if self.rejected or now < self.due:
            return None
        # poll() also runs after every button press: never more than one read a minute (search is Tier 2)
        self.due = now + INTERVAL - 2
        try:
            state = await self._read(token)
        except SlackError as e:
            return self._failed(e, token)
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            self._back_off()
            self.problem = self.t("slack.status_offline")
            return None
        self.problem, self.failures = None, 0
        return state

    def _back_off(self, at_least=0):
        self.due = time.monotonic() + max(at_least, BACKOFF[min(self.failures, len(BACKOFF) - 1)])
        self.failures += 1

    def _failed(self, e, token):
        if e.code == "ratelimited":
            self._back_off(min(e.retry or 60, 3600))
            self.problem = self.t("slack.status_rate_limited")
            return None
        if e.code in AUTH_ERRORS:
            self._reset()
            self.rejected = True
            self.problem = self.t("slack.status_refused", code=e.code)
            return dict(BLANK)
        self._back_off()
        if e.code == "missing_scope":
            self.problem = self.t("slack.status_missing_scope", scope=e.needed or "?")
        else:
            self.problem = self.t("slack.status_error", code=e.code)
        print(f"slack: {e.code}", flush=True)
        return None

    async def _call(self, token, method, **params):
        async with self.http.get(API + method, params=params, headers={"Authorization": f"Bearer {token}"}, allow_redirects=False) as r:
            if r.status == 429:
                raise SlackError("ratelimited", retry=ts_of(r.headers.get("Retry-After")))
            if r.status != 200:
                raise SlackError(f"http_{r.status}")
            body = await r.json(content_type=None)
            scopes = r.headers.get("X-OAuth-Scopes")
        if not isinstance(body, dict):
            raise SlackError("unreadable")
        if not body.get("ok"):
            code = str(body.get("error") or "unknown_error")
            code = code if re.fullmatch(r"[a-z_]{1,64}", code) else "unknown_error"
            needed = body.get("needed") if isinstance(body.get("needed"), str) else None
            raise SlackError(code, needed=needed and re.sub(r"[^a-z:,_]", "", needed))
        return body, scopes

    async def _optional(self, token, method, **params):
        try:
            return (await self._call(token, method, **params))[0]
        except SlackError as e:
            if e.code in GONE:
                return None
            raise

    async def _search(self, token, query):
        body, _ = await self._call(token, "search.messages", query=query, sort="timestamp", sort_dir="desc", count=str(SEARCH_COUNT))
        matches = (body.get("messages") or {}).get("matches") or []
        return [m for m in matches if isinstance(m, dict)]

    async def _read(self, token):
        if self.me is None:
            body, scopes = await self._call(token, "auth.test")
            self.me = body.get("user_id")
            if not self.me:
                raise SlackError("no_user")
            self.me_name = clean_name(body.get("user"))
            granted = [s.strip() for s in (scopes or "").split(",") if s.strip()]
            self.extra_scopes = sorted(set(granted) - set(SCOPES))
        self.round += 1
        mentions = await self._search(token, f"<@{self.me}>")
        direct = await self._search(token, "to:me")
        matches = [(m, False) for m in mentions] + [(m, True) for m in direct]

        wanted = [m.get("user") for m, _ in matches] + [u for m, _ in matches for u in MENTIONED.findall(m.get("text") or "")]
        for uid in [u for u in dict.fromkeys(wanted) if u and u not in self.people and u != self.me][:MAX_PEOPLE]:
            user = ((await self._optional(token, "users.info", user=uid)) or {}).get("user") or {}
            profile = user.get("profile") or {}
            self.people[uid] = clean_name(profile.get("display_name")) or clean_name(user.get("real_name")) or clean_name(user.get("name"))

        found = {}
        for m, from_dm_search in matches:
            item = self._item(m, from_dm_search)
            if item and item["id"] not in found:
                known = self.items.get(item["id"])
                item["seen"] = known["seen"] if known else self.round
                found[item["id"]] = item
        self.items = found
        await self._fetch_marks(token)

        newest = max([i["ts"] for i in found.values()], default=0)
        if self.since is None:
            self.since = max(newest, time.time() - 60)
            self.notified = set(found)
        unread = sorted((i for i in found.values() if self._unread(i)), key=lambda i: -i["ts"])
        self._announce([i for i in unread if i["id"] not in self.notified and i["ts"] > self.since])
        self.notified = (self.notified & set(found)) | {i["id"] for i in unread}
        recent = sorted(found.values(), key=lambda i: -i["ts"])[:KEEP]
        return {
            "connected": True,
            "mentions": sum(1 for i in unread if i["kind"] == "mention"),
            "unread_dms": sum(1 for i in unread if i["kind"] == "dm"),
            "unread": len(unread),
            "recent": [self._public(i) for i in recent],
        }

    def _name(self, uid):
        if uid and uid == self.me:
            return self.me_name
        return self.people.get(uid) if uid else None

    def _item(self, m, from_dm_search):
        ch = m.get("channel") or {}
        channel, ts = ch.get("id"), ts_of(m.get("ts"))
        if not channel or ts is None or (m.get("user") and m.get("user") == self.me):
            return None
        im, mpim = bool(ch.get("is_im")) or m.get("type") == "im", bool(ch.get("is_mpim"))
        if from_dm_search and not (im or mpim):
            return None
        thread = (THREAD.search(m.get("permalink") or "") or [None, None])[1]
        text = m.get("text") or " · ".join(a.get("text") or a.get("fallback") or "" for a in m.get("attachments") or [] if isinstance(a, dict))
        name = ch.get("name") or ""
        return {
            "id": f"{channel}:{m.get('ts')}", "channel_id": channel, "thread": thread if thread and thread != m.get("ts") else None,
            "ts": ts, "kind": "dm" if im or mpim else "mention", "user": m.get("user"), "username": clean_name(m.get("username")),
            "where": None if im else (clean_name(group_name(name)) or "…") if mpim else "#" + (clean_name(name) or "…"),
            "raw": text, "permalink": safe_link(m.get("permalink")),
        }

    @staticmethod
    def _key(item):
        return f"{item['channel_id']}:{item['thread']}" if item["thread"] else item["channel_id"]

    def _marks_of(self, item):
        key = self._key(item)
        # a thread Slack keeps no read position for (one the user doesn't follow) uses its conversation's
        return [key, item["channel_id"]] if item["thread"] and key in self.marks and self.marks[key] is None else [key]

    def _unread(self, item):
        """True or False once the read positions it needs were fetched after the item was first seen; None meanwhile."""
        for key in self._marks_of(item):
            if self.checked.get(key, 0) < item["seen"]:
                return None
            mark = self.marks.get(key)
            if mark is not None:
                return item["ts"] > mark
        return False  # no read position at all: a channel the user hasn't joined

    async def _fetch_marks(self, token):
        keys = {}
        for item in self.items.values():
            for key in self._marks_of(item):
                waiting = self.checked.get(key, 0) < item["seen"]
                keys[key] = min(keys.get(key, (1, self.checked.get(key, 0))), (0 if waiting else 1, self.checked.get(key, 0)))
        for key in sorted(keys, key=keys.get)[:MAX_MARKS]:
            channel, _, thread = key.partition(":")
            if thread:
                body = await self._optional(token, "conversations.replies", channel=channel, ts=thread, limit="1")
                holder = next((m for m in (body or {}).get("messages") or [] if m.get("ts") == thread), {}) if body else None
            else:
                holder = ((await self._optional(token, "conversations.info", channel=channel)) or {}).get("channel")
            self.checked[key] = self.round
            # "0000000000.000000" is a real position (nothing read yet); a missing one means Slack keeps none
            self.marks[key] = ts_of((holder or {}).get("last_read"))
        used = {k for item in self.items.values() for k in self._marks_of(item)}
        self.marks = {k: v for k, v in self.marks.items() if k in used}
        self.checked = {k: v for k, v in self.checked.items() if k in used}

    def _public(self, item):
        author = self._name(item["user"]) or item["username"] or "…"
        return {
            "id": item["id"], "kind": item["kind"], "channel": item["where"] or author, "author": author,
            "text": plain(item["raw"], lambda uid: self._name(uid)), "permalink": item["permalink"] or "",
            "ts": item["ts"], "unread": self._unread(item) is True,
        }

    def _announce(self, fresh):
        if not fresh or not self.config.get("notify", True):
            return
        shown = [self._public(i) for i in sorted(fresh, key=lambda i: i["ts"])]
        if len(shown) == 1:
            m = shown[0]
            title = self.t("slack.new_mention" if m["kind"] == "mention" else "slack.new_message")
            body = m["author"] if m["channel"] == m["author"] else self.t("slack.author_in_channel", author=m["author"], channel=m["channel"])
            # the banner names who wrote and where, never the text: banners also reach view-only screens
            self.notify(title, body, actions=[{"do": "slack.open_message", "id": m["id"]}] if m["permalink"] else None)
            return
        names = list(dict.fromkeys(m["author"] for m in shown))
        body = ", ".join(names[:2]) + (f" +{len(names) - 2}" if len(names) > 2 else "")
        self.notify(self.t("slack.n_new", n=len(shown)), body)

    def stream_deck(self, w, wide, high):
        s = self.host.state.get("slack") or {}
        if not s.get("connected"):
            return keyart.away("chat")
        where = str(w.get("channel") or "").strip().lstrip("#").lower()
        rows = [m for m in s.get("recent") or [] if (w.get("dms", True) or m["kind"] == "mention") and (not where or m["channel"].lstrip("#").lower() == where)]
        mentions = sum(m["kind"] == "mention" for m in rows) if where else s.get("mentions", 0)
        dms = sum(m["kind"] != "mention" for m in rows) if where else s.get("unread_dms", 0)
        if wide * high == 1:
            return {"faces": [keyart.big(str(mentions + (dms if w.get("dms", True) else 0)), icon="chat", fill="on" if mentions or dms else None)]}
        counts = [keyart.big(str(mentions), icon="chat"), *([keyart.big(str(dms), icon="send")] if w.get("dms", True) else [])]
        return {"faces": counts + [{"t": "words", "text": m["author"], "top": "" if m["channel"] == m["author"] else m["channel"],
                                    "icon": "send" if m["kind"] == "dm" else "chat", "off": not m["unread"]} for m in rows]}

    @action("open_message", "slack.open_a_message_on_the_pc", hidden=True, fields=[field("id", "slack.message")])
    async def open_message(self, id=""):
        item = self.items.get(str(id))
        if not item:
            raise ValueError(self.t("slack.message_gone"))
        if not item["permalink"]:
            raise ValueError(self.t("slack.no_link"))
        await asyncio.to_thread(open_url, item["permalink"])

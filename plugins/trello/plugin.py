"""Trello: open cards by due date, read-only, with the user's API key and a read-only token.

Each read (every 5 minutes at most) makes one request for the boards and their open lists, then one per board shown.
The key and the token go in the Authorization header, never in an address.
"""

import asyncio
import os
import re
import sys
import time
from datetime import datetime, timedelta
from urllib.parse import quote, urlsplit

import aiohttp
from aiohttp import web

from dashhub.core import i18n
from dashhub.stream_deck import keyart
from dashhub.platform import xdg
from dashhub.api import Plugin, action, field, preset

API = "https://api.trello.com/1"
AUTHORIZE = "https://trello.com/1/authorize?expiration=never&scope=read&response_type=token&name=DashHub&key="
INTERVAL = 300
MAX_BOARDS = 20
MAX_CARDS = 100
MAX_NAME = 200
BACKOFF = (60, 120, 300, 600, 900)
LOCAL = {"127.0.0.1", "::1"}
KEY = re.compile(r"[0-9a-fA-F]{32}")
TOKEN = re.compile(r"[A-Za-z0-9]{32,256}")
COLOR = re.compile(r"[a-z_]{1,16}")
CARD_FIELDS = "name,due,dueComplete,idList,idMembers,shortUrl,labels"
BLANK = {"connected": False, "cards": [], "overdue": 0, "due_today": 0, "this_week": 0, "count": 0}


def open_url(url):
    if sys.platform == "win32":
        os.startfile(url)
    else:
        xdg.spawn(["open" if sys.platform == "darwin" else "xdg-open", url])


def clock():
    return time.time()


def fold(text, limit=MAX_NAME):
    text = re.sub(r"[\s\x00-\x1f\x7f]+", " ", text or "").strip()
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def card_link(url):
    """Only an https link to a card on trello.com, as Trello gives it: anything else is never opened."""
    try:
        parts = urlsplit(url or "")
        ok = parts.scheme == "https" and parts.hostname == "trello.com" and parts.port is None and not parts.username \
            and parts.path.startswith("/c/")
    except ValueError:
        return None
    return url if ok else None


def parse_due(value):
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp() if value else None
    except ValueError:
        return None


def group_of(due, now):
    if due < now:
        return "overdue"
    midnight = datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0)
    if due < (midnight + timedelta(days=1)).timestamp():
        return "today"
    if due < (midnight + timedelta(days=7)).timestamp():
        return "week"
    return "later"


class TrelloError(Exception):
    def __init__(self, code, retry=None):
        super().__init__(code)
        self.code, self.retry = code, retry


class Trello(Plugin):
    id = "trello"
    scope = "network"
    name = "trello.name"
    description = "trello.description"
    icon = "trello"
    opt_in = True
    on_demand = True
    setup_help = "trello.token_help"
    interval = INTERVAL
    problem = None
    settings = [
        field("key", "trello.api_key", kind="secret", required=True, help="trello.api_key_help"),
        field("token", "trello.token", kind="secret", required=True, help="trello.token_help"),
        field("boards", "trello.boards", kind="remote", url="/p/trello/boards", multi=True, quick=True, help="trello.boards_help"),
        field("mine", "trello.only_mine", kind="bool", default=True, quick=True),
        field("days", "trello.days_ahead", kind="number", default=14, quick=True, help="trello.days_ahead_help"),
        field("notify", "trello.notify", kind="bool", default=True, help="trello.notify_help"),
    ]
    widgets = [
        dict(type="trello.board", may=["trello.open_card"], label="trello.board_widget", icon="list", w=4, h=4, fields=[
            field("board", "trello.boards", kind="remote", url="/p/trello/widget-boards"),
            field("labels", "trello.show_labels", kind="bool", default=True),
            field("where", "trello.show_board_and_list", kind="bool", default=True),
        ]),
    ]
    stream_deck_support = {"trello.board": "simple"}
    presets = [
        preset("trello.overdue_cards", "alert", "value", w=2, h=2, label="trello.overdue_cards", icon="alert", text="{trello.overdue}"),
        preset("trello.due_today_cards", "clock", "value", w=2, h=2, label="trello.due_today_cards", icon="clock", text="{trello.due_today}"),
    ]

    async def start(self):
        self._reset()
        self.publish(dict(BLANK))

    async def configure(self):
        self._reset()
        self.publish(dict(BLANK))

    def _reset(self):
        self.me = None
        self.links = {}
        self.overdue_seen = None
        self.problem = None
        self.rejected = False
        self.failures = 0
        self.due = 0

    def _auth(self):
        return str(self.config.get("key") or "").strip(), str(self.config.get("token") or "").strip()

    def wanted(self):
        return bool(self.config.get("notify", True))

    def status(self):
        key, token = self._auth()
        if not key:
            return self.t("trello.status_setup")
        if not KEY.fullmatch(key):
            return self.t("trello.status_bad_key")
        if not token:
            return self.t("trello.status_need_token", url=AUTHORIZE + key)
        if not TOKEN.fullmatch(token):
            return self.t("trello.status_bad_token")
        return self.problem

    def redact(self, key, value):
        # View-only screens can't open a card: they get no links.
        if key == "trello" and isinstance(value, dict):
            return {**value, "cards": [{**c, "url": ""} for c in value.get("cards", [])],
                    "by_board": {bid: [{**c, "url": ""} for c in rows] for bid, rows in value.get("by_board", {}).items()}}
        return value

    def routes(self):
        return [("GET", "boards", self._boards_route), ("GET", "widget-boards", self._widget_boards_route)]

    async def _widget_boards_route(self, req):
        return web.json_response([{"value": "", "label": self.t("trello.boards")}, *await self._board_choices(req)])

    async def _boards_route(self, req):
        return web.json_response(await self._board_choices(req))

    async def _board_choices(self, req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        key, token = self._auth()
        if not (KEY.fullmatch(key) and TOKEN.fullmatch(token)):
            return []
        try:
            boards = await self._get(key, token, "/members/me/boards", filter="open", fields="name,closed")
        except (TrelloError, aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            raise web.HTTPServiceUnavailable(text=self.t("trello.status_offline"))
        return sorted(({"value": b["id"], "label": fold(b.get("name"), 80) or "…"} for b in boards
                       if isinstance(b, dict) and b.get("id") and not b.get("closed")), key=lambda b: b["label"].lower())

    async def poll(self):
        key, token = self._auth()
        if not (KEY.fullmatch(key) and TOKEN.fullmatch(token)):
            return dict(BLANK)
        now = time.monotonic()
        if self.rejected or now < self.due:
            return None
        # poll() also runs after every button press: one read every few minutes is enough for due dates
        self.due = now + INTERVAL - 5
        try:
            state = await self._read(key, token)
        except TrelloError as e:
            if e.code == "auth":
                self._reset()
                self.rejected = True
                self.problem = self.t("trello.status_refused")
                return dict(BLANK)
            self._back_off(min(e.retry or 0, 3600))
            self.problem = self.t("trello.status_rate_limited") if e.code == "rate" else self.t("trello.status_error", code=e.code)
            return None
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            self._back_off()
            self.problem = self.t("trello.status_offline")
            return None
        self.problem, self.failures = None, 0
        return state

    def _days(self):
        try:
            return min(max(int(float(self.config.get("days") or 0)), 0), 365)
        except (TypeError, ValueError):
            return 14

    def _back_off(self, at_least=0):
        self.due = time.monotonic() + max(at_least, BACKOFF[min(self.failures, len(BACKOFF) - 1)])
        self.failures += 1

    async def _get(self, key, token, path, **params):
        # In a header, never in the address: an address can end up in a proxy's log.
        headers = {"Authorization": f'OAuth oauth_consumer_key="{key}", oauth_token="{token}"', "Accept": "application/json"}
        async with self.http.get(API + path, params=params, headers=headers, allow_redirects=False) as r:
            if r.status in (401, 403):
                raise TrelloError("auth")
            if r.status == 429:
                try:
                    retry = float(r.headers.get("Retry-After") or 0)
                except ValueError:
                    retry = 0
                raise TrelloError("rate", retry)
            if r.status != 200:
                raise TrelloError(f"http_{r.status}")
            return await r.json(content_type=None)

    async def _read(self, key, token):
        if self.me is None:
            self.me = (await self._get(key, token, "/members/me", fields="id") or {}).get("id")
        boards = await self._get(key, token, "/members/me/boards", filter="open", fields="name,closed", lists="open", list_fields="name,closed")
        boards = {b["id"]: b for b in boards or [] if isinstance(b, dict) and b.get("id") and not b.get("closed")}
        picked = [b.get("value") if isinstance(b, dict) else b for b in self.config.get("boards") or []]
        ids = [i for i in picked if i in boards] if picked else list(boards)
        default_ids = set(ids[:MAX_BOARDS])
        placed = [w.get("board") for w in self.deck_widgets("board")]
        ids = list(dict.fromkeys(ids[:MAX_BOARDS] + [i for i in placed if isinstance(i, str) and i in boards][:MAX_BOARDS]))
        now = clock()
        horizon = datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1 + self._days())
        mine = self.config.get("mine", True)
        cards, links = [], {}
        for board_id in ids:
            board = boards[board_id]
            lists = {l["id"]: fold(l.get("name")) or "…" for l in board.get("lists") or [] if isinstance(l, dict) and l.get("id") and not l.get("closed")}
            for c in await self._get(key, token, f"/boards/{quote(board_id, safe='')}/cards", fields=CARD_FIELDS) or []:
                if not isinstance(c, dict) or not c.get("id") or c.get("dueComplete") or c.get("closed") or c.get("idList") not in lists:
                    continue
                if mine and self.me not in (c.get("idMembers") or []):
                    continue
                due = parse_due(c.get("due"))
                if due is None or due >= horizon.timestamp():
                    continue
                group = group_of(due, now)
                link = card_link(c.get("shortUrl"))
                if link:
                    links[c["id"]] = link
                cards.append({
                    "id": c["id"], "name": fold(c.get("name")) or "…", "board_id": board_id,
                    "board": fold(board.get("name")) or "…", "list": lists[c["idList"]],
                    "due": int(due), "group": group, "overdue": group == "overdue",
                    "labels": [{"name": fold(label.get("name"), 40), "color": label.get("color") if COLOR.fullmatch(str(label.get("color") or "")) else None}
                               for label in (c.get("labels") or [])[:6] if isinstance(label, dict)],
                    "url": link or "",
                })
        cards.sort(key=lambda c: c["due"])
        by_board = {bid: [c for c in cards if c["board_id"] == bid][:MAX_CARDS] for bid in ids if bid in placed}
        cards = [c for c in cards if c["board_id"] in default_ids][:MAX_CARDS]
        self.links = {c["id"]: links[c["id"]] for c in cards + [c for rows in by_board.values() for c in rows] if c["id"] in links}
        self._announce(cards)
        return {
            "connected": True, "cards": cards, "by_board": by_board, "count": len(cards),
            "overdue": sum(c["group"] == "overdue" for c in cards),
            "due_today": sum(c["group"] == "today" for c in cards),
            "this_week": sum(c["group"] == "week" for c in cards),
        }

    def _announce(self, cards):
        overdue = {c["id"]: c for c in cards if c["overdue"]}
        if self.overdue_seen is None:
            self.overdue_seen = set(overdue)
            return
        fresh = [c for i, c in overdue.items() if i not in self.overdue_seen]
        self.overdue_seen = set(overdue)
        if not fresh or not self.config.get("notify", True):
            return
        if len(fresh) == 1:
            c = fresh[0]
            self.notify(self.t("trello.card_is_due"), self.t("trello.card_on_board", card=c["name"], board=c["board"]),
                        actions=[{"do": "trello.open_card", "id": c["id"]}] if c["url"] else None)
        else:
            self.notify(self.t("trello.n_cards_are_due", n=len(fresh)), ", ".join(c["name"] for c in fresh[:3]))

    def stream_deck(self, w, wide, high):
        s = self.host.state.get("trello") or {}
        if not s.get("connected"):
            return keyart.away("list")
        cards, now = ((s.get("by_board") or {}).get(w["board"]) if w.get("board") else s.get("cards")) or [], time.time()
        tomorrow = (datetime.now().replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)).timestamp()
        late, today = sum(c["due"] < now for c in cards), sum(now <= c["due"] < tomorrow for c in cards)
        if wide * high == 1:
            return {"faces": [keyart.big(str(late), icon="alert", fill=keyart.ALERT) if late else keyart.big(str(today), icon="clock")]}

        def due(c):
            at = datetime.fromtimestamp(c["due"])
            return i18n.hour_minute(at.hour, at.minute) if at.date() == datetime.now().date() else f"{at.day}/{at.month:02}"

        return {"faces": [keyart.big(str(late), icon="alert", fill=keyart.ALERT if late else None), keyart.big(str(today), icon="clock")]
                + [{"t": "words", "text": c["name"], "top": due(c), "fill": keyart.ALERT if c["due"] < now else None} for c in cards]}

    @action("open_card", "trello.open_a_card_on_the_pc", hidden=True, fields=[field("id", "trello.card")])
    async def open_card(self, id=""):
        link = self.links.get(str(id))
        if not link:
            raise ValueError(self.t("trello.card_gone"))
        await asyncio.to_thread(open_url, link)

"""The server's pages on the screens of a linked PC.

When this PC is linked to a DashHub server, each screen paired to this PC (its Cast displays, browsers, Android phones
and Stream Deck) shows either the pages the server keeps or this PC's own, as its owner chose for that screen or for
every screen at once. Nothing else changes for those screens: they still talk to this PC and keep the access the owner
gave them here. The PC's editor can edit the server's pages too, when the server lets this PC do it.

The PC acts as the relay. A press on one of its screens runs on the server, except the actions only this PC can run
(its own media keys, volume, apps), which run here, and the steps that belong to the screen itself (go to a page,
a notification on the screens, a pause). The server sends its readings, so the widgets show the server's lights,
timers and linked PCs. The PC's own pages and automations stay in its data folder, untouched, and keep running.
"""

import asyncio
import base64
import copy
import json

from ..dashboard import deck
from ..displays import devices
from ..core import i18n
from ..extensions import market
from . import permissions
from ..media import photos

# Run where the press happens: the logic of a sequence and what belongs to the screens.
HERE = {"flow.if", "flow.repeat", "flow.delay", "flow.notify", "flow.pc_notify", "flow.desktop_message", "flow.page",
        "flow.next_page", "flow.prev_page", "flow.profile_on", "flow.profile_off", "flow.call", "sound.play"}
REQUEST_SECONDS = 20


def filled(cfg):
    return isinstance(cfg, dict) and any(isinstance(p, dict) and p.get("widgets") for p in cfg.get("pages") or [])


class Mirror:
    def __init__(self, host, client):
        self.host, self.client = host, client
        self.server_deck = None
        self.enabled = set()
        self.actions = set()
        self.controls = set()
        self.offers = {}
        self.catalog = {"groups": [], "zone": None}
        self.saved = {}
        self.on = False
        self.deck = None

    def receive(self, data):
        cfg = data.get("deck")
        self.server_deck = cfg if isinstance(cfg, dict) and isinstance(cfg.get("pages"), list) else None
        self.enabled = {str(p) for p in data.get("enabled") or [] if isinstance(p, str)}
        self.actions = {str(a) for a in data.get("actions") or [] if isinstance(a, str)}
        self.controls = {str(c) for c in data.get("controls") or [] if isinstance(c, str)}
        offers = data.get("offers") if isinstance(data.get("offers"), dict) else {}
        self.offers = {pid: [m for m in machines if isinstance(m, str) and devices.MACHINE.fullmatch(m)]
                       for pid, machines in offers.items() if isinstance(pid, str) and market.SLUG.fullmatch(pid) and isinstance(machines, list)}
        self.host.usage.changed()
        self.apply()

    def readings(self, data):
        if not self.on or not isinstance(data, dict):
            return
        own = {}
        for key, value in data.items():
            if not isinstance(key, str) or key == "clock":
                continue
            if self.owned(key):
                if key in permissions.SHARED_STATE:
                    own[key] = value
                continue
            if key not in self.saved:
                self.saved[key] = self.host.state.get(key)
            self.host.set_state(key, value)
        if own:
            self.saved.setdefault("server", None)
            before = self.host.state.get("server") or {}
            self.host.set_state("server", {"online": True, "name": self.client.server_name(), "state": {**(before.get("state") or {}), **own}})

    def link_down(self):
        before = self.host.state.get("server")
        if before:
            self.host.set_state("server", {**before, "online": False})

    @property
    def me(self):
        cid = self.client.config.get("id")
        return f"pc:{cid}" if cid and self.client.config.get("server") else None

    def owned(self, key):
        """A reading this PC makes itself: its own extensions win over the server's, and the server's hardware is never passed off as this PC's."""
        plugin = self.host.plugins.get(key.partition("_")[0])
        return bool(plugin and not plugin.id.startswith("pc-") and (plugin.id in ("system", "windows") or self.host.enabled(plugin)))

    @property
    def wanted(self):
        return self.client.linked and self.client.grants.get("show", False) and self.server_deck is not None

    def serves(self, device):
        """Whether this screen shows the server's pages. None is this PC itself: its own window and its automations."""
        return self.on and self.client.pages_of(device) == "server"

    @property
    def editable(self):
        return self.on and self.client.grants.get("edit", False)

    def apply(self):
        if self.wanted:
            self.on = True
            self.deck = self.merged()
        elif self.on:
            self.on, self.deck = False, None
            for key, value in self.saved.items():
                self.host.set_state(key, value)
            self.saved = {}
        else:
            return
        self.host.publish("deck", self.host.deck)
        self.host.publish("manifest", {})
        self.host.kick()

    def merged(self):
        own = self.host.deck
        cfg = copy.deepcopy(self.server_deck)
        theirs = [s for s in cfg.get("sequences") or [] if isinstance(s, dict)]
        ids = {s.get("id") for s in theirs}
        cfg["sequences"] = theirs + copy.deepcopy([s for s in own.get("sequences") or [] if isinstance(s, dict) and s.get("id") not in ids])
        try:
            return deck.clean(cfg)
        except Exception:
            return cfg

    def _renamed(self, cfg, change):
        def walk(node):
            if isinstance(node, dict):
                if isinstance(node.get("do"), str):
                    node["do"] = change(node["do"])
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)
        cfg = copy.deepcopy(cfg)
        walk(cfg)
        return cfg

    def editor_deck(self):
        mine = f"pc-{self.client.config.get('id')}."
        return self._renamed(self.server_deck, lambda do: do[len(mine):] if do.startswith(mine) else do)

    async def save(self, cfg, rev=None):
        mine = f"pc-{self.client.config.get('id')}"
        theirs = self.actions

        def named(do):
            if do in theirs or do.startswith("pc-") or do not in self.host.actions or do.partition(".")[0] == "flow":
                return do
            return f"{mine}.{do}" if f"{mine}.{do}" in theirs else do
        cfg = deck.clean(self._renamed(cfg, named))
        return await self.client.save_deck(cfg, rev)

    async def push_photo(self, data):
        answer = await self.client.request({"t": "photo", "op": "put", "data": base64.b64encode(data).decode()}, REQUEST_SECONDS)
        if answer.get("refused"):
            raise PermissionError(answer.get("error") or i18n.t("core.edit_not_allowed"))
        if answer.get("name") != photos.name_of(data):
            raise PermissionError(answer.get("error") or i18n.t("core.edit_not_allowed"))

    async def gallery(self, wid):
        if not self.server_deck or not deck.find(self.server_deck, wid):
            return None
        answer = await self.client.request({"t": "photo", "op": "list", "wid": wid}, REQUEST_SECONDS)
        return answer.get("photos")

    async def fetch_photo(self, name):
        folder = photos.FOLDER_NAME.fullmatch(name)
        if not self.server_deck or not (photos.folders(self.server_deck) if folder else name in photos.named(json.dumps(self.server_deck))):
            return None
        answer = await self.client.request({"t": "photo", "op": "get", "name": name}, REQUEST_SECONDS)
        if not isinstance(answer.get("data"), str):
            return None
        data = base64.b64decode(answer["data"], validate=True)
        if folder:
            return photos.keep(name, data)
        # Only the bytes that hash to the name asked for are kept.
        if photos.name_of(data) != name:
            return None
        photos.store(data)
        return photos.find(name)

    def route(self, do, serving=True):
        """"server", "self" (this PC, named by the server) or None (here, as usual). On the server's pages an action
        the server has runs there. On this PC's pages an action runs here, unless only the server has it."""
        do = str(do or "")
        plugin = do.partition(".")[0]
        mine = f"pc-{self.client.config.get('id')}"
        if plugin == mine:
            return "self"
        if plugin.startswith("pc-"):
            return "server"
        if do in HERE:
            return None
        if serving and do in self.actions:
            return "server"
        if do in self.host.actions:
            return None
        return "server" if serving or do in self.actions else None

    def shows(self, plugin):
        return self.on and (plugin.id in self.enabled or plugin.id in self.offers)

    @staticmethod
    def _acting():
        # A widget on this PC's desktop is this PC itself, which the server knows without a name.
        device = devices.acting.get()
        return None if device == devices.DESKTOP else device

    async def forward(self, actions):
        try:
            answer = await self.client.request({"t": "press", "actions": actions, "device": self._acting(), "via": devices.asked.get()}, REQUEST_SECONDS)
        except (ConnectionError, asyncio.TimeoutError, TimeoutError):
            return {"client": [], "errors": [i18n.t("core.server_no_answer")]}
        if answer.get("refused"):
            return {"client": [], "errors": [i18n.t("core.server_refused_control")]}
        return {"client": [c for c in answer.get("client") or [] if isinstance(c, dict) and c.get("type") in ("toast", "open")],
                "errors": [str(e)[:300] for e in answer.get("errors") or []]}

    async def control(self, widget, value):
        try:
            answer = await self.client.request({"t": "control", "widget": widget, "value": value, "device": self._acting(),
                                                "via": devices.asked.get()}, REQUEST_SECONDS)
        except (ConnectionError, asyncio.TimeoutError, TimeoutError):
            raise RuntimeError(i18n.t("core.server_no_answer")) from None
        if answer.get("refused") or answer.get("errors"):
            raise RuntimeError((answer.get("errors") or [i18n.t("core.server_refused_control")])[0])

    async def fetch(self, url, device=None):
        try:
            return await self.client.request({"t": "fetch", "url": url, "device": device}, REQUEST_SECONDS)
        except (ConnectionError, asyncio.TimeoutError, TimeoutError):
            return None

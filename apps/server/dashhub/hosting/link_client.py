"""This PC, linked to a DashHub server.

The PC keeps its own key and its own rights. The server can ask it to run an action; the PC checks that request
against the rights the owner gave here, runs it with its usual extensions and sends back the result. The server can
read the rights to show them, never change them. A shutdown or a restart asked by the server waits a minute first
(unless the owner picked another delay) and the owner can cancel it from this PC."""

import asyncio
import base64
import contextlib
import json
import os
import platform
import secrets
import ssl
import sys
import time
from urllib.parse import parse_qs, urlsplit

import aiohttp

from ..dashboard import deck
from ..displays import devices, screens
from ..core import i18n
from ..extensions import market
from . import permissions, pki
from ..media import photos
from .mirror import filled
from ..core.paths import DATA, read_json, write_json

FOLDER = DATA / "link"
CONFIG = FOLDER / "link.json"
MIRROR = FOLDER / "mirror.json"
PAGES = ("server", "pc")
DEVICES_EVERY = 5.0
KEY, CERT = FOLDER / "pc.key", FOLDER / "pc.crt"
RETRY_FIRST, RETRY_MAX = 1.0, 60.0
STATE_EVERY = 3.0
DELAYS = (0, 15, 30, 60, 120, 300, 600)
DEFAULT_DELAY = 60
POWER_WHAT = ("shutdown", "restart", "sleep")
# Written out so the catalog checks can see every key.
POWER_LABEL = {"shutdown": "core.link_power_shutdown", "restart": "core.link_power_restart", "sleep": "core.link_power_sleep"}
POWER_SOON = {"shutdown": "core.link_power_soon_shutdown", "restart": "core.link_power_soon_restart", "sleep": "core.link_power_soon_sleep"}
MAX_COMMANDS = 30
EXT_EVERY = 1.0
PAGE_EVERY = 0.3
PAGE_PLUGIN = ("id", "name", "icon", "category", "builtin", "enabled", "version", "actions", "controls", "widgets")
EXT_WIDGET = ("type", "label", "icon", "w", "h", "fields", "needs", "keywords", "section", "may")
EXT_PRESET = ("label", "icon", "kind", "keywords", "section", "widget")


def parse_link(text):
    text = str(text or "").strip()
    if "://" not in text:
        text = "https://" + text
    parts = urlsplit(text)
    if parts.scheme != "https" or not parts.hostname:
        raise ValueError("link")
    found = {k: v[0] for k, v in parse_qs(parts.fragment or parts.query).items() if v}
    ca = found.get("ca", "").strip().lower()
    code = found.get("code", "").strip()
    if len(ca) != 64 or any(c not in "0123456789abcdef" for c in ca) or not code:
        raise ValueError("link")
    host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
    return {"server": f"https://{host}:{parts.port or 443}", "ca": ca, "code": code}


def _os_name():
    return {"win32": "Windows", "darwin": "macOS"}.get(sys.platform, "Linux")


class _Listener(asyncio.Queue):
    """Counts as a screen while the PC shares its status or its extensions, so the readings keep coming. It passes the
    extensions' readings and the changes of the extensions on to the server."""

    ip = "link"
    editing = False

    def __init__(self, client):
        super().__init__()
        self.client = client

    def put_nowait(self, item):
        event, data = item if isinstance(item, tuple) and len(item) == 2 else (None, None)
        if event == "state" and isinstance(data, dict):
            self.client._ext_state(data)
            self.client._page_state(data)
        elif event == "manifest":
            self.client._lang_changed()
            self.client._extensions_changed()
            self.client._pages_changed()
        elif event == "deck":
            self.client._pages_changed()


class LinkClient:
    # Whether a screen of the server is set to show this PC's pages, what was sent for it and the readings still to send.
    page_want, sent_pages, page_pending, page_full, page_timer = False, None, None, False, None

    def _version(self):
        updates = self.app.get("updates") if self.app is not None else None
        return market.app_version(updates.snapshot() if updates is not None else {})

    def __init__(self, host, settings, app=None):
        self.host, self.settings, self.app = host, settings, app
        stored = read_json(CONFIG, {})
        self.config = stored if isinstance(stored, dict) else {}
        rights = self.config.get("permissions", permissions.DEFAULT)
        if isinstance(rights, dict) and "pages" not in rights and permissions.preset_of({**rights, "pages": True}) == "all":
            rights = {**rights, "pages": True}
        self.config["permissions"] = permissions.clean(rights)
        self.config.setdefault("commands", [])
        self.config.setdefault("delay", DEFAULT_DELAY)
        if self.config.get("pages") not in PAGES:
            self.config["pages"] = "server" if self.linked else "pc"
        # Until the server's pages are first seen: the PC's screens then take them only if the server has something to show.
        self.config.setdefault("pages_set", self.linked)
        screens = self.config.get("screens")
        self.config["screens"] = {k: v for k, v in screens.items() if v in PAGES} if isinstance(screens, dict) else {}
        self.grants = permissions.clean_grants(self.config.get("grants"))
        self.overview = None
        self.named = None
        self.first_pc = None
        self.requests = {}
        self.sent_devices = None
        self.ws = None
        self.task = None
        self.status = "off"
        self.error = None
        self.pending = None
        self.power_task = None
        self.listener = None
        self.watched = True  # until a server says nobody looks: an older one never does
        self.viewing = None
        self.unsubscribe = []
        self.last_state = None
        self.recent = []
        self.wanted = set()
        self.ext_pending, self.ext_full, self.ext_timer = {}, False, None
        self.sent_extensions = None
        self.server_lang = None
        self.sent_lang = None

    @property
    def linked(self):
        return bool(self.config.get("server") and self.config.get("id") and CERT.exists() and KEY.exists())

    def save(self):
        write_json(CONFIG, self.config)

    def snapshot(self):
        rights = permissions.clean(self.config["permissions"])
        return {"linked": self.linked, "status": self.status if self.linked else "off", "error": self.error,
                "server": self.config.get("server"), "editor": f"{self.config['server']}/edit" if self.config.get("server") else None,
                "name": self.config.get("name"), "id": self.config.get("id"), "paired": self.config.get("paired"),
                "permissions": rights, "preset": permissions.preset_of(rights), "presets": permissions.PRESETS,
                "rights": list(permissions.RIGHTS), "sensitive": list(permissions.SENSITIVE_RIGHTS),
                "commands": [{"name": c["name"], "cmd": c["cmd"]} for c in self.config["commands"]], "delay": self.config["delay"],
                "delays": list(DELAYS), "pending": self.pending, "recent": self.recent[:20], "summary": self.summary(rights),
                "pages": self.config["pages"], "pages_set": self.config["pages_set"], "after": bool(self.config.get("after")), "screens": self.devices(), "grants": self.grants,
                "server_filled": filled(self.host.mirror.server_deck) if self.host.mirror and self.host.mirror.server_deck is not None else None,
                "pc_filled": filled(getattr(self.host, "deck", None)),
                "mirroring": bool(self.host.mirror and self.host.mirror.on and (self.config["pages"] == "server" or "server" in self.config["screens"].values())),
                "overview": self.overview if self.linked and self.grants.get("see_devices") else None}

    def summary(self, rights):
        counts = {right: 0 for right in permissions.RIGHTS}
        for do, (meta, _) in self.host.actions.items():
            right = permissions.right_for(do)
            if right and not do.startswith("pc-"):
                counts[right] += 1
        counts["commands"] = len(self.config["commands"])
        counts["sleep"] = int("windows.sleep" in self.host.actions)
        counts["shutdown"] = counts["restart"] = int("windows.power" in self.host.actions)
        counts["extensions"] = sum(self._shares(p, {**rights, "extensions": True}) for p in self.host.plugins.values())
        return {right: {"on": rights[right], "count": counts[right]} for right in permissions.RIGHTS}

    async def pair(self, link, name, rights=None):
        found = parse_link(link)
        timeout = aiohttp.ClientTimeout(total=10)
        async with aiohttp.ClientSession(timeout=timeout) as http:
            async with http.get(f"{found['server']}/link/ca", ssl=pki.unverified_context()) as resp:
                if resp.status != 200:
                    raise ConnectionError(f"HTTP {resp.status}")
                ca_pem = await resp.text()
            if pki.pem_fingerprint(ca_pem) != found["ca"]:
                raise ssl.SSLError("fingerprint")
            key, key_pem = pki.new_key()
            csr = pki.certificate_request(key, name or platform.node())
            verified = pki.client_context(ca_pem)
            body = {"code": found["code"], "name": name or platform.node(), "os": _os_name(), "csr": csr}
            async with http.post(f"{found['server']}/link/pair", json=body, ssl=verified) as resp:
                if resp.status == 403:
                    said = (await resp.text()).strip()
                    raise PermissionError(said if said in ("network", "proxy") else "code")
                if resp.status == 429:
                    raise PermissionError("limit")
                if resp.status != 200:
                    raise ConnectionError(f"HTTP {resp.status}")
                answer = await resp.json()
        await self.stop()
        pki.write_private(KEY, key_pem)
        pki.write_private(CERT, answer["cert"])
        back = answer["id"] == self.config.pop("was", None)
        self.config.update({"server": found["server"], "ca": ca_pem, "id": answer["id"], "name": answer.get("name") or name, "paired": time.time(),
                            **({"after": False} if back else {"pages": "pc", "pages_set": False, "screens": {}, "after": True})})
        if rights is not None:
            self.config["permissions"] = permissions.clean(rights)
        self.save()
        self.start()
        return self.snapshot()

    async def unlink(self, *, tell=True):
        if tell and self.ws is not None and not self.ws.closed:
            with contextlib.suppress(Exception):
                await self.ws.send_json({"t": "bye"})
        await self.stop()
        self.cancel_power(by="unlink")
        for path in (KEY, CERT, MIRROR):
            path.unlink(missing_ok=True)
        self.config["was"] = self.config.get("id")
        for key in ("server", "ca", "id", "paired", "grants", "after"):
            self.config.pop(key, None)
        self.save()
        self.status, self.error = "off", None
        self.grants, self.overview, self.named, self.first_pc = permissions.clean_grants({}), None, None, None
        if self.host.mirror:
            self.host.mirror.server_deck = None
            self.host.mirror.apply()

    def set_pages(self, pages, device=None):
        if device is None:
            self.config["pages"] = pages if pages in PAGES else "server"
            self.config["pages_set"] = True
        elif pages in PAGES:
            self.config["screens"][device] = pages
        else:
            self.config["screens"].pop(device, None)
        self.save()
        if self.host.mirror:
            self.host.mirror.apply()

    def renamed(self, old, new):
        """A screen of this PC changed address: the server keeps the rules it set for it, told now or at the next link."""
        screens = self.config["screens"]
        if old in screens:
            screens[new] = screens.pop(old)
        if self.linked:
            self.config["moved"] = [*self.config.get("moved", []), [old, new]][-devices.MAX:]
            self.sent_devices = self.devices()
            asyncio.get_running_loop().create_task(self._send({"t": "devices", "devices": self.sent_devices, "moved": self.config["moved"]}))
        self.save()
        if self.host.mirror:
            self.host.mirror.apply()

    def after_done(self):
        if self.config.pop("after", None) is not None:
            self.save()

    async def manage(self, change):
        answer = await self.request({"t": "manage", **change}, 15)
        if not answer.get("ok"):
            raise PermissionError(answer.get("error") or i18n.t("core.manage_not_allowed"))
        return answer

    def pages_of(self, device):
        return "pc" if device in (devices.SERVER_SCREEN, devices.DESKTOP) else self.config["screens"].get(device) or self.config["pages"]

    def devices(self):
        listed = devices.listed(self.app) if self.app is not None else []
        return [{**d, "pages": self.pages_of(d["id"]), "own": d["id"] in self.config["screens"]} for d in listed]

    def server_name(self):
        named = ((self.overview or {}).get("server") or {}).get("name") or self.named
        return named or urlsplit(self.config.get("server") or "").hostname or "DashHub Server"

    async def save_deck(self, cfg, rev=None):
        """Save the server's pages, edited in this PC's editor. The server checks that it lets this PC do it, and that
        nobody saved them since `rev`. Returns the new revision, or None from a server too old to give it."""
        answer = await self.request({"t": "deck", "deck": cfg, **({"rev": rev} if rev else {})}, 20)
        if answer.get("conflict"):
            raise deck.Conflict
        if answer.get("refused"):
            raise PermissionError(answer.get("error") or i18n.t("core.edit_not_allowed"))
        if not answer.get("ok"):
            raise ValueError(answer.get("error") or i18n.t("core.edit_not_allowed"))
        return answer.get("rev")

    async def request(self, message, timeout):
        ws = self.ws
        if ws is None or ws.closed:
            raise ConnectionError
        rid = secrets.token_hex(6)
        future = asyncio.get_running_loop().create_future()
        self.requests[rid] = future
        try:
            await ws.send_json({**message, "id": rid})
            async with asyncio.timeout(timeout):
                return await future
        finally:
            self.requests.pop(rid, None)

    async def set_permissions(self, rights):
        self.config["permissions"] = permissions.clean(rights)
        self.host.usage.changed()
        self.save()
        self._share_status(off=True)
        self._share_status()
        self._extensions_changed()
        self._pages_changed()
        await self._send({"t": "permissions", **self._rights_message(), "catalog": self.catalog(), "levels": self.levels(), "state": self._state()})

    async def set_commands(self, commands):
        out, seen = [], set()
        for item in commands if isinstance(commands, list) else []:
            if not isinstance(item, dict):
                continue
            name = " ".join(str(item.get("name") or "").split())[:40]
            cmd = str(item.get("cmd") or "").strip()[:2000]
            if name and cmd and name.lower() not in seen:
                seen.add(name.lower())
                out.append({"name": name, "cmd": cmd})
        self.config["commands"] = out[:MAX_COMMANDS]
        self.save()
        await self._send({"t": "permissions", **self._rights_message(), "catalog": self.catalog(), "levels": self.levels()})

    def set_delay(self, delay):
        self.config["delay"] = delay if delay in DELAYS else DEFAULT_DELAY
        self.save()

    def _rights_message(self):
        return {"permissions": permissions.clean(self.config["permissions"]), "commands": [c["name"] for c in self.config["commands"]]}

    def catalog(self):
        from ..extensions.host import Host

        with i18n.using(self.server_lang):
            out = []
            for do, (meta, _) in self.host.actions.items():
                right = permissions.right_for(do)
                if right is None or do.startswith("pc-"):
                    continue
                plugin = self.host.plugins.get(do.partition(".")[0])
                loc = i18n.folder_of(plugin)
                shown = Host._meta(meta, loc)
                group = i18n.t(plugin.name, loc) if plugin else ""
                out.append({"id": do, "label": shown["label"], "right": right, "group": group, "icon": meta.get("icon") or (plugin.icon if plugin else None),
                            "short": shown.get("short"), "active": meta.get("active"), "select": meta.get("select", False), "fields": shown["fields"]})
            what = [[w, i18n.t(POWER_LABEL[w])] for w in POWER_WHAT]
            out.append({"id": "link.power", "label": i18n.t("core.link_power"), "right": "shutdown", "group": "DashHub", "icon": "power",
                        "fields": [{"key": "what", "label": i18n.t("core.link_power_what"), "kind": "select", "default": "shutdown", "choices": what},
                                   {"key": "delay", "label": i18n.t("core.link_power_delay"), "kind": "select", "default": "",
                                    "choices": [["", i18n.t("core.link_power_delay_pc")], *[[str(d), i18n.t("core.link_seconds", n=d)] for d in DELAYS]]}]})
            out.append({"id": "link.cancel_power", "label": i18n.t("core.link_cancel_power"), "right": "control", "group": "DashHub", "icon": "close", "fields": []})
            if self.config["commands"]:
                out.append({"id": "link.command", "label": i18n.t("core.link_command"), "right": "commands", "group": "DashHub", "icon": "terminal",
                            "fields": [{"key": "name", "label": i18n.t("core.link_command_name"), "kind": "select",
                                        "default": self.config["commands"][0]["name"], "choices": [[c["name"], c["name"]] for c in self.config["commands"]]}]})
            return out

    def levels(self):
        from ..extensions.host import Host

        with i18n.using(self.server_lang):
            out = []
            for name, (meta, _) in self.host.controls.items():
                if name.startswith("pc-") or permissions.right_for(name) is None:
                    continue
                plugin = self.host.plugins.get(name.partition(".")[0])
                shown = Host._meta(meta, i18n.folder_of(plugin))
                out.append({"id": name, "label": shown["label"], "icon": meta.get("icon") or (plugin.icon if plugin else None),
                            "value": meta.get("value"), "muted": meta.get("muted"), "tap": meta.get("tap"), "pool": meta.get("pool"),
                            "fields": shown["fields"]})
            return out

    def start(self):
        if self.task is None and self.linked:
            cached = read_json(MIRROR, {})
            if self.host.mirror and isinstance(cached, dict) and cached.get("deck"):
                self.host.mirror.receive(cached)
            self.task = asyncio.get_running_loop().create_task(self._keep())

    async def stop(self):
        task, self.task = self.task, None
        if task:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
        self._share_status(off=True)

    async def close(self):
        await self.stop()
        if self.power_task:
            self.power_task.cancel()

    async def _keep(self):
        wait = RETRY_FIRST
        while self.linked:
            self.status = "connecting"
            try:
                await self._connect()
                wait = RETRY_FIRST
            except asyncio.CancelledError:
                raise
            except _Revoked:
                print("The DashHub server removed this PC.", flush=True)
                await self.unlink(tell=False)
                self.error = "revoked"
                return
            except (aiohttp.ClientError, OSError, ssl.SSLError, asyncio.TimeoutError) as e:
                self.error = "certificate" if isinstance(e, ssl.SSLError) or "certificate" in str(e).lower() else "unreachable"
            self.status = "offline"
            self.ws = None
            if self.host.mirror:
                self.host.mirror.link_down()
            await asyncio.sleep(wait)
            wait = min(wait * 2, RETRY_MAX)

    async def _connect(self):
        ctx = pki.client_context(self.config["ca"], CERT, KEY)
        timeout = aiohttp.ClientTimeout(total=None, sock_connect=10)
        async with aiohttp.ClientSession(timeout=timeout) as http:
            async with http.ws_connect(f"{self.config['server']}/link/ws", ssl=ctx, heartbeat=20, max_msg_size=8_000_000) as ws:
                if ws.close_code == 4003:
                    raise _Revoked
                self.ws, self.status, self.error = ws, "online", None
                print(f"Linked to the DashHub server at {self.config['server']}.", flush=True)
                self.wanted, self.ext_pending, self.ext_full = set(), {}, False
                self.page_want, self.sent_pages = False, None
                self.sent_extensions = self.extensions()
                self._share_status()
                self.sent_devices = self.devices()
                self.sent_lang = i18n.own()
                await ws.send_json({"t": "hello", "lang": self.sent_lang, "name": self.config.get("name") or platform.node(), "os": _os_name(),
                                    "version": self._version(), "catalog": self.catalog(), "levels": self.levels(), **self._rights_message(),
                                    "extensions": self.sent_extensions,
                                    "state": self._state(), "pending": self.pending, "devices": self.sent_devices,
                                    "moved": self.config.get("moved", []), "pages": self.config["pages"]})
                self.viewing = None
                self.viewers_changed()
                watcher = asyncio.get_running_loop().create_task(self._watch_devices(ws))
                try:
                    await self._read(ws)
                finally:
                    watcher.cancel()
                    for future in self.requests.values():
                        if not future.done():
                            future.set_exception(ConnectionError())
                if ws.close_code == 4003:
                    raise _Revoked
        self._share_status(off=True)

    def viewers_changed(self):
        screen = any(getattr(c, "ip", None) != "link" for c in self.host.clients)
        # The server's values that this PC's automations read come with no screen open too.
        kept, mirror = self.host.usage.kept, self.host.mirror
        read = [p for p in ("server", *sorted(mirror.enabled)) if p in kept and not mirror.owned(p)] if mirror and mirror.on else []
        viewing = {"on": screen or bool(read), "screen": screen, "reads": [p[3:] for p in read if p.startswith("pc-")]}
        if self.ws is not None and viewing != self.viewing:
            self.viewing = viewing
            asyncio.get_running_loop().create_task(self._send({"t": "watching", **viewing}))

    async def _watch_devices(self, ws):
        while not ws.closed:
            await asyncio.sleep(DEVICES_EVERY)
            self.viewers_changed()
            now = self.devices()
            if now != self.sent_devices:
                self.sent_devices = now
                await self._send({"t": "devices", "devices": now, "moved": self.config.get("moved", [])})

    def _received(self, data):
        kind = data.get("t")
        if kind == "reply":
            future = self.requests.pop(str(data.get("id")), None)
            if future and not future.done():
                future.set_result(data)
        elif kind == "mirror":
            # The screens keep this PC's pages until the owner picks the server's in the choice shown after linking.
            if not self.config["pages_set"] and isinstance(data.get("deck"), dict):
                self.config["pages_set"] = True
                self.save()
            if self.host.mirror:
                self.host.mirror.receive(data)
            with contextlib.suppress(OSError):
                write_json(MIRROR, {k: data.get(k) for k in ("deck", "enabled", "actions", "controls", "offers")})
        elif kind == "actions" and self.host.mirror:
            groups = [g for g in data.get("groups") or [] if isinstance(g, dict) and isinstance(g.get("actions"), list)]
            zone = data.get("zone") if isinstance(data.get("zone"), dict) else None
            self.host.mirror.catalog = {"groups": groups, "zone": zone}
        elif kind == "readings" and self.host.mirror:
            self.host.mirror.readings(data.get("data"))
        elif kind == "overview":
            self.grants = permissions.clean_grants(data.get("grants"))
            self.overview = data if self.grants["see_devices"] else None
            self.first_pc = data.get("first_pc") if isinstance(data.get("first_pc"), str) else None
            named = (data.get("server") or {}).get("name") if isinstance(data.get("server"), dict) else None
            self.named = named if isinstance(named, str) and named else None
            if self.config.get("grants") != self.grants:
                self.config["grants"] = self.grants
                self.save()
                if self.host.mirror:
                    self.host.mirror.apply()
        elif kind == "pages":
            self.page_want, self.sent_pages = data.get("want") is True, None
            self._share_status()
            self._pages_changed()
        elif kind == "wants":
            pids = data.get("extensions") if isinstance(data.get("extensions"), list) else []
            self.wanted = {p for p in pids[:200] if isinstance(p, str)}
            self._ext_state({}, full=True)
        elif kind == "lang":
            self.server_lang = data.get("lang") if data.get("lang") in i18n.LANGUAGES else None
            self._extensions_changed()
            with contextlib.suppress(RuntimeError):
                asyncio.get_running_loop().create_task(self._send({"t": "permissions", **self._rights_message(), "catalog": self.catalog(), "levels": self.levels()}))
        elif kind == "moved":
            # Kept until the server confirms them: a rule lost on the way would let the screen control a PC it may not.
            done = data.get("moved")
            left = [pair for pair in self.config.get("moved", []) if not isinstance(done, list) or pair not in done]
            if left != self.config.get("moved", []):
                self.config["moved"] = left
                self.save()
        elif kind == "watched":
            self.watched = data.get("on") is not False
            self._share_status()
        elif kind == "notify" and self.host.mirror and self.host.mirror.on and isinstance(data.get("item"), dict):
            self.host.publish("notify", data["item"])

    async def _read(self, ws):
        async for msg in ws:
            if msg.type != aiohttp.WSMsgType.TEXT:
                continue
            try:
                data = json.loads(msg.data)
            except ValueError:
                continue
            if not isinstance(data, dict):
                continue
            if data.get("t") == "revoked":
                raise _Revoked
            if data.get("t") in ("run", "choices", "ext_get", "screen", "photo_get"):
                asyncio.get_running_loop().create_task(self._answer(ws, data))
            else:
                self._received(data)

    async def _send(self, message):
        ws = self.ws
        if ws is not None and not ws.closed:
            with contextlib.suppress(Exception):
                await ws.send_json(message)

    async def _answer(self, ws, data):
        rid = str(data.get("id", ""))
        if data["t"] == "choices":
            reply = {"t": "choices", "id": rid, "data": await self._choices(str(data.get("url") or ""))}
        elif data["t"] == "ext_get":
            reply = {"t": "ext_got", "id": rid, **await self.ext_get(str(data.get("url") or ""))}
        elif data["t"] == "screen":
            reply = {"t": "result", "id": rid, **await self.screen(data)}
        elif data["t"] == "photo_get":
            reply = {"t": "photo_got", "id": rid, **await asyncio.to_thread(self.photo, data.get("name"))}
        else:
            reply = {"t": "result", "id": rid, **await self.handle(str(data.get("do") or ""), data.get("params"))}
        with contextlib.suppress(Exception):
            await ws.send_json(reply)

    def _remember(self, do, result):
        self.recent.insert(0, {"at": time.time(), "do": do, "result": result})
        del self.recent[40:]

    async def handle(self, do, params):
        params = params if isinstance(params, dict) else {}
        rights = self.config["permissions"]
        if not permissions.allowed(rights, do, params):
            self._remember(do, "refused")
            print(f"Refused {do} for the DashHub server: not allowed on this PC.", flush=True)
            return {"refused": True, "errors": [], "client": []}
        if do == "link.power":
            return self.schedule_power(params.get("what"), params.get("delay"))
        if do == "link.cancel_power":
            self.cancel_power(by="server")
            return {"errors": [], "client": []}
        if do == "link.control":
            control = str(params.get("control") or "")
            if control not in self.host.controls:
                self._remember(do, "failed")
                return {"errors": [i18n.t("core.not_available_on_this_pc")], "client": []}
            try:
                widget = params.get("widget") if isinstance(params.get("widget"), dict) else {}
                await self.host.set_control({**widget, "control": control}, float(params.get("value") or 0))
            except (OSError, RuntimeError, ValueError, TypeError) as e:
                self._remember(do, "failed")
                return {"errors": [str(e)[:300]], "client": []}
            self._remember(do, "ok")
            return {"errors": [], "client": []}
        if do == "link.command":
            found = next((c for c in self.config["commands"] if c["name"] == params.get("name")), None)
            if not found or "windows.command" not in self.host.actions:
                self._remember(do, "failed")
                return {"errors": [i18n.t("core.link_command_unknown")], "client": []}
            out = await self._local("windows.command", cmd=found["cmd"], admin=False)
            self._remember(f"{do}:{found['name']}", "failed" if out["errors"] else "ok")
            return out
        if do not in self.host.actions:
            self._remember(do, "failed")
            return {"errors": [i18n.t("core.action_unavailable_action", action=do)], "client": []}
        # Some actions run others, which need their own rights.
        devices.guard.set(self.beyond)
        out = await self.host.run([{**params, "do": do}])
        self._remember(do, "failed" if out["errors"] else "ok")
        return {"errors": out["errors"], "client": permissions.client_effects(out["client"])}

    async def _local(self, do, **params):
        """An action the PC runs for itself (power, approved command), never one the server can name."""
        entry = self.host.actions.get(do)
        if not entry:
            return {"errors": [i18n.t("core.not_available_on_this_pc")], "client": []}
        try:
            result = entry[1](**params)
            if asyncio.iscoroutine(result):
                await result
        except Exception as e:
            print(f"{do} failed: {e!r}", flush=True)
            return {"errors": [i18n.t("core.didnt_work_on_this_pc")], "client": []}
        return {"errors": [], "client": []}

    async def _choices(self, url):
        path = urlsplit(url).path
        # The URL is fetched with this PC's own rights: nothing outside the extensions' pages, even encoded.
        if not path.startswith("/p/") or ".." in path or "%" in path or "\\" in path:
            return None
        try:
            async with self.host.http.get(f"http://127.0.0.1:{self.settings['port']}{url}") as resp:
                return await resp.json() if resp.status == 200 else None
        except (aiohttp.ClientError, ValueError, asyncio.TimeoutError):
            return None

    def schedule_power(self, what, delay):
        what = permissions.POWER.get(what, "shutdown")
        try:
            delay = int(delay) if str(delay).strip() != "" else self.config["delay"]
        except ValueError:
            delay = self.config["delay"]
        delay = max(0, min(delay, 600))
        self.cancel_power(by=None)
        deadline = time.time() + delay
        self.pending = {"what": what, "at": deadline, "delay": delay}
        if delay:
            self.host.notify("DashHub", i18n.t(POWER_SOON[what], n=delay), i18n.t("core.link_power_cancel_here"), sticky=True)
        self.power_task = asyncio.get_running_loop().create_task(self._power_after(what, delay))
        self._remember(f"link.power:{what}", "scheduled")
        asyncio.get_running_loop().create_task(self._send({"t": "pending", "pending": self.pending}))
        return {"errors": [], "client": [{"type": "toast", "text": i18n.t(POWER_SOON[what], n=delay)}]}

    async def _power_after(self, what, delay):
        try:
            await asyncio.sleep(delay)
        except asyncio.CancelledError:
            return
        self.pending = None
        await self._send({"t": "pending", "pending": None})
        if os.environ.get("DASHHUB_LINK_DRY_POWER") == "1":
            print(f"Would {what} now (DASHHUB_LINK_DRY_POWER=1).", flush=True)
            self._remember(f"link.power:{what}", "dry_run")
            return
        if what == "sleep":
            out = await self._local("windows.sleep")
        else:
            out = await self._local("windows.power", what=what)
        if out["errors"]:
            self.host.notify("DashHub", i18n.t("core.link_power_failed"), out["errors"][0])

    def cancel_power(self, by="pc"):
        task, self.power_task = self.power_task, None
        was = self.pending
        self.pending = None
        if task and not task.done():
            task.cancel()
        if was and by:
            self._remember(f"link.power:{was['what']}", f"cancelled_{by}")
            self.host.notify("DashHub", i18n.t("core.link_power_cancelled"))
            with contextlib.suppress(RuntimeError):
                asyncio.get_running_loop().create_task(self._send({"t": "pending", "pending": None}))
        return was is not None

    def _state(self):
        if not self.config["permissions"].get("status"):
            return {}
        return permissions.shared_state(self.host.state)

    def _share_status(self, off=False):
        rights = self.config["permissions"]
        shares = rights.get("status") or rights.get("extensions") or (rights.get("pages") and self.page_want)
        sharing = not off and self.watched and self.linked and shares and self.ws is not None
        if sharing and self.listener is None:
            self.listener = _Listener(self)
            self.host.clients.add(self.listener)
            if rights.get("status"):
                for key in permissions.SHARED_STATE:
                    self.unsubscribe.append(self.host.observe_state(key, lambda *_: self._state_changed()))
                self._state_changed()
            self.host.kick()
            self._extensions_changed()
            self._pages_changed()
            self._page_state({}, full=True)
        elif not sharing and self.listener is not None:
            self.host.clients.discard(self.listener)
            self.listener = None
            for undo in self.unsubscribe:
                undo()
            self.unsubscribe = []

    def _state_changed(self):
        # At most one message every few seconds: the last reading wins.
        if self.last_state is not None:
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return

        def send():
            self.last_state = None
            loop.create_task(self._send({"t": "state", "state": self._state()}))

        self.last_state = loop.call_later(STATE_EVERY, send)


    # Extensions shared with the server: their description, their readings and their data routes, never their code

    def _shares(self, plugin, rights=None):
        rights = rights or self.config["permissions"]
        return bool(rights.get("extensions") and not plugin.builtin and not plugin.private_state and self.host.enabled(plugin)
                    and plugin.id not in permissions.NEVER_PLUGINS and not plugin.id.startswith("pc-")
                    and (plugin.id not in permissions.ADVANCED_PLUGINS or rights.get("advanced")))

    def extensions(self):
        from ..extensions.host import Host

        with i18n.using(self.server_lang):
            out = []
            for p in self.host.plugins.values():
                if not self._shares(p):
                    continue
                loc = i18n.folder_of(p)
                widgets = (i18n.translate_widget(w, loc) for w in p.widgets)
                presets = (i18n.translate_widget(x, loc) for x in Host._presets(p))
                out.append({"id": p.id, "version": market.installed_tag(p.folder) if p.folder else None, "name": i18n.t(p.name, loc),
                            "icon": p.icon, "description": i18n.t(p.description, loc), "category": p.category or p.id,
                            "keywords": [i18n.t(k, loc) for k in p.keywords], "missing": p.missing_settings(),
                            "widgets": [{k: w[k] for k in EXT_WIDGET if k in w} for w in widgets],
                            "presets": [{k: x[k] for k in EXT_PRESET if k in x} for x in presets]})
            return out

    def _lang_changed(self):
        if self.ws is not None and self.sent_lang != i18n.own():
            self.sent_lang = i18n.own()
            with contextlib.suppress(RuntimeError):
                asyncio.get_running_loop().create_task(self._send({"t": "lang", "lang": self.sent_lang}))

    def _extensions_changed(self):
        if self.ws is None:
            return
        now = self.extensions()
        if now != self.sent_extensions:
            self.sent_extensions = now
            with contextlib.suppress(RuntimeError):
                asyncio.get_running_loop().create_task(self._send({"t": "extensions", "extensions": now}))

    def _ext_state(self, data, full=False):
        # At most one message a second, and the whole state of what the server wants once after each of its requests.
        if not self.wanted:
            return
        self.ext_pending.update({k: v for k, v in data.items() if k.partition("_")[0] in self.wanted})
        self.ext_full |= full
        if self.ext_timer is None and (self.ext_pending or self.ext_full):
            with contextlib.suppress(RuntimeError):
                self.ext_timer = asyncio.get_running_loop().call_later(EXT_EVERY, self._ext_flush)

    def _ext_flush(self):
        self.ext_timer = None
        pending, full = self.ext_pending, self.ext_full
        self.ext_pending, self.ext_full = {}, False
        shared = {pid for pid in self.wanted if pid in self.host.plugins and self._shares(self.host.plugins[pid])}
        if full:
            pending = {k: v for k, v in self.host.state.items() if k.partition("_")[0] in shared}
        data = {k: v for k, v in pending.items() if k.partition("_")[0] in shared}
        if shared and (data or full):
            asyncio.get_running_loop().create_task(self._send({"t": "ext_state", "data": self.host.visible(data, "view", False), "full": full}))

    # This PC's own pages on the screens of the server set to show them: the pages and what draws them, the readings, and
    # what such a screen asks. The owner allows it with the right "pages", and a press also takes the right to control.

    def pages(self):
        if not (self.page_want and self.config["permissions"].get("pages")):
            return None
        from ..dashboard.profiles import activity_share

        cfg = self.host.deck
        with i18n.using(self.server_lang):
            plugins = [{**{k: p[k] for k in PAGE_PLUGIN if k in p}, "script": bool(p.get("script")), "style": bool(p.get("style"))}
                       for p in self.host.manifest(False)["plugins"]]
        # Like a screen, the server gets the API requests without their URL, headers and body, and no automation.
        return {"deck": {**{k: v for k, v in cfg.items() if k not in ("automations", "desktop")},
                         "apis": deck.public_apis(cfg),
                         "pages": [{**deck.only_layouts(page, lambda key: key.startswith("server/")), "widgets": [activity_share(w) for w in page.get("widgets") or []]}
                                   for page in cfg.get("pages") or []]},
                "plugins": plugins, "bound": sorted(self.host.bound())}

    def _pages_changed(self):
        if self.ws is None:
            return
        now = self.pages()
        if now != self.sent_pages:
            self.sent_pages = now
            with contextlib.suppress(RuntimeError):
                asyncio.get_running_loop().create_task(self._send({"t": "pages", **(now or {"deck": None})}))
            self._page_state({}, full=True)

    def _page_state(self, data, full=False):
        if not self.sent_pages:
            return
        self.page_pending = {**(self.page_pending or {}), **data}
        self.page_full |= full
        if self.page_timer is None:
            with contextlib.suppress(RuntimeError):
                self.page_timer = asyncio.get_running_loop().call_later(PAGE_EVERY, self._page_flush)

    def _page_flush(self):
        self.page_timer = None
        pending, full = self.page_pending or {}, self.page_full
        self.page_pending, self.page_full = None, False
        if not self.sent_pages:
            return
        private = self.host.private_state_ids
        data = screens.others({k: v for k, v in (self.host.state if full else pending).items() if k.partition("_")[0] not in private})
        looks = self.host.visible(data, "view", False)
        if not self.config["permissions"].get("control"):
            # Without the right to control, the server's screens only look: what a screen that only looks gets, whatever the server says of them.
            data = looks
        if data or full:
            asyncio.get_running_loop().create_task(self._send({"t": "page_state", "data": data, "full": full,
                                                               "view": {k: looks.get(k) for k in data if looks.get(k) != data[k]}}))

    async def screen(self, data):
        """What a screen of the server that shows this PC's pages asks, answered as for a screen of this PC."""
        rights, host, op = self.config["permissions"], self.host, data.get("op")
        if not rights.get("pages"):
            return {"refused": True}
        if op == "fetch":
            return await self.ext_get(str(data.get("url") or ""), pages=True)
        if op == "gallery":
            names = await photos.in_folders.shown(deck.find(host.deck, str(data.get("wid") or "")))
            return {"missing": True} if names is None else {"photos": names}
        if not rights.get("control"):
            return {"refused": True}
        widget = deck.find(host.deck, str(data.get("wid") or ""))
        if widget is None:
            return {"missing": True}
        devices.acting.set(devices.SERVER_SCREEN)
        devices.guard.set(self.refusal)
        devices.asked.set(str(data.get("id") or ""))
        devices.pinned.set(host.pinned_of(widget, devices.SERVER_SCREEN))
        devices.aim.set(devices.pinned.get() or host.auto_of(devices.SERVER_SCREEN, data.get("by")))
        body = data.get("body") if isinstance(data.get("body"), dict) else {}
        if op == "press":
            only = data.get("only")
            return await host.press(widget, str(data.get("gesture") or "tap"), only if isinstance(only, int) and only > 0 else 0, data.get("pin"),
                                    data.get("value"))
        if op == "do":
            return await host.run([body]) if host.widget_may(widget, str(body.get("do") or "")) else {"refused": True}
        if widget.get("review"):
            return {"refused": True}
        if op == "control":
            wid = widget.get("id")
            if data.get("hold") is True:
                widget = deck.hold_slider(widget)
                if not widget:
                    return {"missing": True}
            widget = deck.with_others(host.deck, wid, widget)
            if not rights.get(permissions.page_right(widget.get("control"))):
                return {"refused": True}
            try:
                await host.set_control(widget, float(body.get("value") or 0))
            except (OSError, RuntimeError, ValueError, TypeError) as e:
                return {"errors": [str(e)[:300]]}
            return {"errors": []}
        aimed = host.aimed(widget.get("control"))
        entry = (aimed and not aimed[1] and host.controls.get(aimed[0])) or host.controls.get(widget.get("control"))
        if op != "tap" or not entry or not entry[0].get("tap"):
            return {"missing": True}
        return await host.run([{**widget, "do": entry[0]["tap"]}])

    def refusal(self, action):
        """Why an action of this PC's pages does not run for a screen of the server: a right the owner did not give guards it."""
        if self.config["permissions"].get(permissions.page_right(action.get("do"), action)):
            return None
        return self._refused(str(action.get("do") or ""))

    def beyond(self, action):
        """Why an action sent by the server does not run on this PC, also when it comes inside another one."""
        if permissions.allowed(self.config["permissions"], action.get("do"), action):
            return None
        return self._refused(str(action.get("do") or ""))

    def _refused(self, do):
        self._remember(do, "refused")
        return i18n.t("core.pc_refused_action", name=self.config.get("name") or "PC", action=do)

    async def ext_get(self, url, pages=False):
        """One data route of a shared extension, for a screen of the server: GET only, as a view-only screen with no commands.
        For a screen that shows this PC's pages, any extension that is on answers, except the ones no server ever reaches."""
        parts = urlsplit(url)
        path = parts.path.split("/")
        plugin = self.host.plugins.get(path[2]) if len(path) == 4 and path[:2] == ["", "p"] and path[3] else None
        shown = plugin is not None and (self._shares(plugin) if not pages else self.host.enabled(plugin) and not plugin.private_state
                                        and plugin.id not in permissions.NEVER_PLUGINS and not plugin.id.startswith("pc-"))
        if (not shown or parts.scheme or parts.netloc or len(url) > 2000
                or ".." in url or "\\" in url or "%" in parts.path):
            return {"status": 404}
        from . import relay

        return await relay.call_route(self.host, self.app, url, "view", False)

    def photo(self, name):
        """A photo of the pages this PC shares, for the server's screens. Only one these pages show."""
        if not self.sent_pages:
            return {}
        path = (photos.find(name) if name in photos.named(json.dumps(self.host.deck))
                else photos.folder_file(name, photos.folders(self.host.deck)))
        return {"data": base64.b64encode(path.read_bytes()).decode()} if path else {}


class _Revoked(Exception):
    pass

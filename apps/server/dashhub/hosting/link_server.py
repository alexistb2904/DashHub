"""The PCs linked to a DashHub server.

A PC pairs once with a one-time code the owner creates in the server's editor. From then on it keeps a mutually
authenticated TLS connection open to the server. Each linked PC shows up in the editor as an extension of its own,
`pc-<id>`, whose actions are the ones the PC agreed to run. When a widget or an automation runs one of them, the
server sends it over that connection and waits for the PC's answer. Nothing is ever queued: when the PC is off the
action fails at once, the history says so, and it is never run later."""

import asyncio
import base64
import binascii
import contextlib
import datetime
import hashlib
import hmac
import json
import re
import secrets
import time
from collections import deque
from urllib.parse import quote, urlsplit

from aiohttp import WSMsgType, web

from ..dashboard import deck, tiles
from ..displays import devices
from ..core import i18n
from ..extensions import market
from . import permissions, relay
from ..media import photos, videos
from .admin_auth import CODE_ALPHABET, Limits
from ..api import Plugin
from ..core.paths import FOLDERS, USER_PLUGINS, read_json, write_json
from ..extensions.usage import WORD

ADDRESS = re.compile(r"url|host|address|server|endpoint|domain", re.I)
CODE_MINUTES = 10
ANSWER_SECONDS = 15
CHOICES_SECONDS = 8
NAME = re.compile(r"[^\w .'()-]+", re.UNICODE)
ICON = re.compile(r"[a-z0-9-]{1,40}")
CLIENT_ID = re.compile(r"[0-9a-f]{8}")
MAX_ACTIONS = 400
MAX_PRESS = 50
READINGS_DELAY = 0.3
OVERVIEW_EVERY = 3.0
# Settings a PC can edit for the server as they are. Others read this PC's own pages, apps or state, so they stay on the server.
SHARED_KINDS = {"text", "textarea", "number", "bool", "select", "variant", "range", "secret", "entries", "icon", "multi"}
FETCHED_KINDS = ("remote", "devices", "levels", "screens")
LOCAL_LINK = re.compile(r"https?://(localhost|127\.0\.0\.1)\b")
PLUGIN_KEYS = ("id", "name", "icon", "description", "builtin", "enabled", "status", "status_level", "status_field", "version",
               "setup_help", "adds", "credits", "settings", "config", "secrets_set", "system", "missing", "relayed", "machines",
               "needs_install", "on_call", "running", "used", "turned_off")
# The extensions a PC offers to the server's pages: what they describe, the state they send and the routes they answer.
RESERVED = {"flow", "sound", "system", "timer", "timers", "feeds", "brightness", "windows", "keyboard", "mouse", "server", "vars",
            "states", "clock", *permissions.NEVER_PLUGINS}
WIDGET_TYPE = re.compile(r"[a-z][a-z0-9_]{1,39}\.[A-Za-z0-9_-]{1,60}")
STATE_KEY = re.compile(r"[A-Za-z0-9_]{1,100}")
MAX_EXTENSIONS, MAX_EXT_WIDGETS, MAX_EXT_PRESETS, MAX_EXT_BYTES = 64, 40, 60, 512_000
MAX_KEY_BYTES, MAX_KEYS, MAX_STATE_BYTES = 256_000, 200, 2_000_000
STATE_BURST, STATE_WINDOW = 3, 3.0
EXT_GET_SECONDS, EXT_IN_FLIGHT, EXT_RATE, EXT_WINDOW, EXT_CACHE, EXT_CACHE_SECONDS = 8, 4, 60, 10.0, 64, 60.0
MAX_B64 = (relay.MAX_BYTES + 2) // 3 * 4
MAX_PAGE_PLUGINS, MAX_PAGE_KEYS, MAX_PAGE_KEY_BYTES, MAX_PAGE_BYTES = 200, 400, 512_000, 4_000_000
MAX_PHOTO_B64 = (photos.MAX_BYTES + 2) // 3 * 4
PHOTO_SECONDS = 15


class RemoteError(RuntimeError):
    pass


def _name(value, fallback="PC"):
    text = NAME.sub("", str(value or "")).strip()[:40]
    return text or fallback


def _code():
    raw = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
    return f"{raw[:4]}-{raw[4:]}"


def _digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def _field(field):
    if not isinstance(field, dict) or not isinstance(field.get("key"), str):
        return None
    keep = ("key", "label", "kind", "default", "help", "placeholder", "min", "max", "step", "multi", "unit", "choices", "advanced",
            "fields", "plus", "minus", "zero", "url", "suggest", "showIf", "hideIf", "when")
    out = {k: field[k] for k in keep if k in field}
    out.setdefault("kind", "text")
    out.setdefault("label", out["key"])
    # The server's manifest and the catalogue sent to the other PCs unpack these: one PC's odd shape must not break them for all.
    if "choices" in out:
        out["choices"] = [c for c in out["choices"] if isinstance(c, list) and c] if isinstance(out["choices"], list) else []
    if isinstance(out.get("fields"), list):
        out["fields"] = [f for f in map(_field, out["fields"]) if f]
    else:
        out.pop("fields", None)
    return out


def clean_catalog(items):
    out = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or "." not in item["id"] or len(item["id"]) > 80:
            continue
        right = item.get("right") if item.get("right") in permissions.RIGHTS else permissions.right_for(item["id"])
        if right is None:
            continue
        out.append({"id": item["id"], "label": str(item.get("label") or item["id"])[:120], "right": right,
                    "group": str(item.get("group") or "")[:60], "icon": item["icon"] if ICON.fullmatch(str(item.get("icon") or "")) else None,
                    "short": str(item["short"])[:60] if item.get("short") else None,
                    "active": str(item["active"])[:120] if item.get("active") else None, "select": bool(item.get("select")),
                    "fields": [f for f in map(_field, item.get("fields") or []) if f]})
        if len(out) >= MAX_ACTIONS:
            break
    return out


def clean_levels(items):
    out = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or "." not in item["id"] or len(item["id"]) > 80:
            continue
        right = permissions.right_for(item["id"])
        if right is None:
            continue
        text = lambda key: str(item[key])[:120] if isinstance(item.get(key), str) and item[key] else None  # noqa: E731
        out.append({"id": item["id"], "label": str(item.get("label") or item["id"])[:120], "right": right,
                    "icon": item["icon"] if ICON.fullmatch(str(item.get("icon") or "")) else None,
                    "value": text("value"), "muted": text("muted"), "tap": text("tap"), "pool": text("pool"), "fields": [f for f in map(_field, item.get("fields") or []) if f]})
        if len(out) >= MAX_ACTIONS:
            break
    return out


def _words(value, cap=20):
    return [str(w)[:120] for w in value[:cap] if isinstance(w, str)] if isinstance(value, list) else []


def _size(value):
    return len(json.dumps(value, ensure_ascii=False))


def _icon(value):
    return value if isinstance(value, str) and ICON.fullmatch(value) else None


def _box(value, low=1, high=24):
    return min(max(value, low), high) if isinstance(value, int) and not isinstance(value, bool) else None


def _smuggles(value, pid, depth=0):
    if depth > 12:
        return True
    if isinstance(value, dict):
        if value.get("type") in ("html", "web"):
            return True
        if any(key in value and not str(value[key]).startswith(pid + ".") for key in ("do", "control")):
            return True
        return any(_smuggles(v, pid, depth + 1) for v in value.values())
    return isinstance(value, list) and any(_smuggles(v, pid, depth + 1) for v in value)


def _ext_widget(pid, w):
    if not isinstance(w, dict) or not isinstance(w.get("type"), str) or not w["type"].startswith(pid + ".") or not WIDGET_TYPE.fullmatch(w["type"]):
        return None
    out = {"type": w["type"], "label": str(w.get("label") or w["type"])[:120], "icon": _icon(w.get("icon")),
           "w": _box(w.get("w")) or 2, "h": _box(w.get("h")) or 2, "fields": [f for f in map(_field, w.get("fields") or []) if f],
           "needs": _words(w.get("needs")), "keywords": _words(w.get("keywords")), **_section(w)}
    if "may" in w:
        out["may"] = [m for m in _words(w.get("may"), 100) if m.startswith(pid + ".")]
    return out


def _kin(pid, kind):
    """A ready-made widget is the extension's own, or one of an extension bundled in the same folder (a launcher's game library)."""
    owner, dot, _ = kind.partition(".")
    return bool(dot) and (owner == pid or (pid in FOLDERS and FOLDERS.get(owner) == FOLDERS[pid]))


def _section(x):
    return {"section": str(x["section"])[:120]} if x.get("section") else {}


def _ext_preset(pid, x):
    widget = x.get("widget") if isinstance(x, dict) else None
    kind = str(widget.get("type") or "") if isinstance(widget, dict) else ""
    if (kind not in ("button", "slider") and not _kin(pid, kind)) or _smuggles(widget, pid):
        return None
    return {"label": str(x.get("label") or pid)[:120], "icon": _icon(x.get("icon")),
            "kind": x["kind"] if x.get("kind") in ("button", "slider", "widget") else "widget", "keywords": _words(x.get("keywords")), **_section(x), "widget": widget}


def clean_extensions(items, reserved=(), notes=None):
    """The extensions a PC offers, kept to data the server's editor and screens can show as text. Never code."""
    notes = notes if notes is not None else []
    items = items if isinstance(items, list) else []
    if _size(items) > MAX_EXT_BYTES:
        notes.append("too_large")
        return []
    out, seen = [], set()
    for item in items:
        pid = item.get("id") if isinstance(item, dict) else None
        if not isinstance(pid, str) or not market.SLUG.fullmatch(pid) or pid in RESERVED or pid in reserved or pid in seen:
            notes.append(f"refused {str(pid)[:40]}")
            continue
        seen.add(pid)
        raw_widgets, raw_presets = (v if isinstance(v, list) else [] for v in (item.get("widgets"), item.get("presets")))
        widgets = [w for w in (_ext_widget(pid, w) for w in raw_widgets) if w]
        presets = [x for x in (_ext_preset(pid, x) for x in raw_presets) if x]
        if len(widgets) > MAX_EXT_WIDGETS or len(presets) > MAX_EXT_PRESETS or len(widgets) + len(presets) < len(raw_widgets) + len(raw_presets):
            notes.append(f"trimmed {pid}")
        version = item.get("version")
        out.append({"id": pid, "version": version if isinstance(version, str) and market.TAG.fullmatch(version) else None,
                    "name": str(item.get("name") or pid)[:120], "icon": _icon(item.get("icon")), "description": str(item.get("description") or "")[:120],
                    "category": str(item.get("category") or pid)[:120], "keywords": _words(item.get("keywords"), 40), "missing": _words(item.get("missing"), 40),
                    "widgets": widgets[:MAX_EXT_WIDGETS], "presets": presets[:MAX_EXT_PRESETS]})
        if len(out) >= MAX_EXTENSIONS:
            break
    return out


def _owns(key, pids):
    return any(key == pid or key.startswith(pid + "_") for pid in pids)


def _ext_answer(answer):
    """A PC's answer to a data route, as a screen of the server may get it: JSON or an image of the allowed kinds, capped."""
    status = answer.get("status")
    if status != 200:
        return {"status": status if isinstance(status, int) and 400 <= status < 600 else 502}
    kind = answer.get("type")
    if kind == "application/json" and "data" in answer:
        return {"status": 200, "type": kind, "data": answer["data"]} if _size(answer["data"]) <= relay.MAX_BYTES else {"status": 413}
    b64 = answer.get("b64")
    if kind not in relay.IMAGES or not isinstance(b64, str):
        return {"status": 415}
    if len(b64) > MAX_B64:
        return {"status": 413}
    try:
        base64.b64decode(b64, validate=True)
    except (ValueError, binascii.Error):
        return {"status": 502}
    return {"status": 200, "type": kind, "b64": b64}


class RemotePC(Plugin):
    icon = "monitor"
    category = "pcs"
    description = "core.linked_pc_description"

    def __init__(self, host, hub, cid):
        super().__init__(host, None)
        self.hub, self.cid = hub, cid
        self.id = f"pc-{cid}"
        self.builtin = True
        self.config = {}

    @property
    def name(self):
        return self.hub.clients.get(self.cid, {}).get("name") or "PC"

    def status(self):
        return None if self.hub.online(self.cid) else i18n.t("core.pc_is_offline", name=self.name)

    def declared(self, kind):
        found = self.hub.remote_actions(self.cid) if kind == "action" else self.hub.remote_levels(self.cid) if kind == "control" else []
        return {item["id"]: (meta, fn) for item, meta, fn in found}

    def redact(self, key, value):
        if key != self.id or not isinstance(value, dict):
            return value
        return {k: value[k] for k in ("online", "name", "pending", "state") if k in value}


class _Forward:
    ip = "link"
    editing = False

    def __init__(self, hub, cid):
        self.hub, self.cid = hub, cid
        self.readings = {}
        self.timer = None

    @property
    def idle(self):
        return not self.hub.watching.get(self.cid, True)

    def put_nowait(self, item):
        event, data = item
        if event == "state" and isinstance(data, dict) and not self.idle:
            private, own = self.hub.host.private_state_ids, f"pc-{self.cid}_"
            self.readings.update({k: v for k, v in data.items() if k.partition("_")[0] not in private and not k.startswith(own)})
            if self.timer is None and self.readings:
                self.timer = asyncio.get_running_loop().call_later(READINGS_DELAY, self.flush)
        elif event in ("deck", "manifest"):
            self.hub.send_mirror(self.cid)
            self.hub.send_lang(self.cid)
            self.hub.send_actions(self.cid)
            self.hub.sync_extensions(self.cid)
        elif event == "notify" and isinstance(data, dict):
            self.hub.send(self.cid, {"t": "notify", "item": data})

    def flush(self):
        self.timer = None
        readings, self.readings = self.readings, {}
        if readings:
            self.hub.send(self.cid, {"t": "readings", "data": readings})

    def close(self):
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None


def _pc_actions(cfg):
    found = [a for key in ("automations", "sequences") for item in cfg.get(key) or [] if isinstance(item, dict)
             for a in deck.walk(item.get("actions")) if str(a.get("do") or "").startswith("pc-")]
    return sorted(json.dumps(a, sort_keys=True) for a in found)


class LinkHub:
    def __init__(self, app, folder):
        self.app, self.host = app, app["host"]
        self.folder = folder
        self.path = folder / "clients.json"
        stored = read_json(self.path, {})
        self.clients = stored if isinstance(stored, dict) else {}
        self.codes = {}
        self.sockets = {}
        self.pending = {}
        self.log = deque(maxlen=200)
        self.limits = Limits()
        self.authority = None
        self.rules = devices.Rules(folder / "device_rules.json")
        self.partners = devices.Partners(folder / "screen_pcs.json")
        self.sources = devices.Sources(folder / "screen_pages.json")
        # The pages each connected PC shares with the screens set to show them, and its readings for them.
        self.shown = {}
        self.readings = {}
        # By PC: what stands for it among the screens of the host, and passes the state on to it.
        self.forwards = {}
        # Whether each PC has a screen open (old PCs never say: they count as looking), and what each PC was told last.
        self.watching = {}
        self.told = {}
        # The last message of each kind sent to each PC, so that only a change is sent again.
        self.overviews = {}
        self.mirrors = {}
        self.catalogs = {}
        self.langs = {}
        self.loop_task = None
        # The extensions a PC shares: the size of each state key it sent and when it sent some, the extensions the server asked it
        # for, the answers of their routes by (PCs, path), when each screen asked for one, and how many requests each PC has now.
        self.ext_sizes = {}
        self.ext_times = {}
        self.wanted = {}
        self.ext_cache = {}
        self.ext_rate = {}
        self.ext_busy = {}
        self.deck_words = (None, frozenset())

    def save(self):
        write_json(self.path, self.clients)

    def online(self, cid):
        return cid in self.sockets

    def publish(self, cid):
        client = self.clients.get(cid)
        pid = f"pc-{cid}"
        if not client:
            self.host.set_state(pid, None)
            return
        self.host.set_state(pid, {"online": self.online(cid), "name": client.get("name"), "os": client.get("os"),
                                  "lastSeen": client.get("lastSeen"), "pending": client.get("pending"),
                                  "permissions": permissions.clean(client.get("permissions")),
                                  "preset": permissions.preset_of(client.get("permissions")), "state": client.get("state") or {}})

    async def start(self):
        for cid in list(self.clients):
            self.clients[cid].pop("pending", None)
            await self._add_plugin(cid)
        self.host.publish("manifest", {})
        self.loop_task = asyncio.get_running_loop().create_task(self._overview_loop())

    async def stop(self):
        if self.loop_task is not None:
            self.loop_task.cancel()
            self.loop_task = None
        for cid in list(self.forwards):
            self._drop_forward(cid)
        for ws in list(self.sockets.values()):
            with contextlib.suppress(Exception):
                await ws.close(code=1012, message=b"restart")
        for future in self.pending.values():
            if not future.done():
                future.cancel()

    async def _add_plugin(self, cid):
        pid = f"pc-{cid}"
        old = self.host.plugins.get(pid)
        if old:
            await self.host._stop(old)
        plugin = RemotePC(self.host, self, cid)
        self.host.plugins[pid] = plugin
        await self.host._start(plugin)
        self.publish(cid)

    async def _refresh_actions(self, cid):
        pid = f"pc-{cid}"
        for registry, found in ((self.host.actions, self.remote_actions(cid)), (self.host.controls, self.remote_levels(cid))):
            for key in [k for k in registry if k.startswith(pid + ".")]:
                del registry[key]
            for item, meta, fn in found:
                registry[f"{pid}.{item['id']}"] = (meta, fn)
        self.host.publish("manifest", {})

    def remote_actions(self, cid):
        client = self.clients.get(cid) or {}
        rights = permissions.clean(client.get("permissions"))
        pid = f"pc-{cid}"
        out = []
        for item in client.get("catalog") or []:
            fields = []
            for f in item["fields"]:
                f = dict(f)
                if f.get("kind") == "remote" and isinstance(f.get("url"), str):
                    f["url"] = f"/api/admin/server/pcs/{cid}/choices?u={quote(f['url'], safe='')}"
                fields.append(f)
            label = f"{client.get('name') or 'PC'} · {item['label']}"
            meta = {"kind": "action", "id": item["id"], "label": label, "fields": fields, "icon": item.get("icon"),
                    "short": item.get("short"), "iconOn": None, "select": item.get("select", False),
                    "active": f"{pid}.state.{item['active']}" if item.get("active") else None,
                    "hidden": not rights.get(item["right"], False), "right": item["right"], "target": pid}

            def run(_do=item["id"], **params):
                return self.relay(cid, _do, params)

            out.append((item, meta, run))
        return out

    def remote_levels(self, cid):
        client = self.clients.get(cid) or {}
        rights = permissions.clean(client.get("permissions"))
        pid = f"pc-{cid}"
        out = []
        for item in client.get("levels") or []:
            meta = {"kind": "control", "id": item["id"], "label": f"{client.get('name') or 'PC'} · {item['label']}", "fields": item["fields"],
                    "icon": item.get("icon"), "hidden": not rights.get(item["right"], False), "target": pid,
                    "value": f"{pid}.state.{item['value']}" if item.get("value") else None,
                    "muted": f"{pid}.state.{item['muted']}" if item.get("muted") else None,
                    "tap": f"{pid}.{item['tap']}" if item.get("tap") else None,
                    "pool": f"{pid}.state.{item['pool']}" if item.get("pool") else None}

            async def set_level(value, _id=item["id"], **params):
                await self.relay(cid, "link.control", {"control": _id, "value": value, "widget": params})

            out.append((item, meta, set_level))
        return out

    async def remove(self, cid, *, notify=True):
        client = self.clients.pop(cid, None)
        if not client:
            return False
        self.save()
        self.rules.forget_pc(cid)
        self.partners.forget_pc(cid)
        self.sources.forget_pc(cid)
        self._drop_forward(cid)
        self._drop_pages(cid)
        self.prune_state(cid)
        ws = self.sockets.pop(cid, None)
        if ws is not None:
            if notify:
                await ws.send_json({"t": "revoked"})
            await ws.close()
        plugin = self.host.plugins.pop(f"pc-{cid}", None)
        if plugin:
            await self.host._stop(plugin)
        self.host.set_state(f"pc-{cid}", None)
        self.host.publish("manifest", {})
        self._note(cid, client.get("name"), "", "removed")
        return True

    def rename(self, cid, name):
        if cid not in self.clients:
            return False
        self.clients[cid]["name"] = _name(name, self.clients[cid].get("name") or "PC")
        self.save()
        self.publish(cid)
        asyncio.get_running_loop().create_task(self._refresh_actions(cid))
        return True

    def summary(self):
        out = []
        for cid, client in self.clients.items():
            rights = permissions.clean(client.get("permissions"))
            catalog = client.get("catalog") or []
            out.append({"id": cid, "plugin": f"pc-{cid}", "name": client.get("name"), "os": client.get("os"), "online": self.online(cid),
                        "lastSeen": client.get("lastSeen"), "paired": client.get("paired"), "version": client.get("version"),
                        "permissions": rights, "preset": permissions.preset_of(rights), "commands": client.get("commands") or [],
                        "pending": client.get("pending"), "actions": len(catalog),
                        "allowed": sum(1 for item in catalog if rights.get(item["right"])),
                        "grants": permissions.clean_grants(client.get("grants")), "pages": client.get("pages") or "server",
                        "devices": client.get("devices") or []})
        return sorted(out, key=lambda c: (not c["online"], (c["name"] or "").lower()))

    def _note(self, cid, name, do, result, detail=""):
        self.log.appendleft({"at": time.time(), "pc": cid, "name": name or "PC", "do": do, "result": result, "detail": str(detail)[:200]})

    def new_code(self, grants=None, again=None):
        """A one-time code, with what the PC that uses it may do here, chosen when the link is made. `again` is a linked
        PC the code links anew: it keeps its id, so the pages that name it keep working, and its old certificate stops."""
        now = time.time()
        self.codes = {k: v for k, v in self.codes.items() if v[0] > now}
        code = _code()
        # Unlinking on the PC removes it here before it uses the code: the id is kept in the code, so it comes back under it.
        self.codes[_digest(code)] = (now + CODE_MINUTES * 60, permissions.clean_grants(grants), again if again in self.clients else None)
        return code, now + CODE_MINUTES * 60

    def relinking(self, cid):
        now = time.time()
        return any(again == cid and expires > now for expires, _, again in self.codes.values())

    def take_code(self, code):
        """(grants, PC linked anew or None) the code was made with, or None for a wrong or expired code."""
        given = str(code or "").strip().upper().replace(" ", "")
        if len(given) == 8:
            given = f"{given[:4]}-{given[4:]}"
        now = time.time()
        for key, (expires, grants, again) in list(self.codes.items()):
            if expires <= now:
                self.codes.pop(key, None)
            elif hmac.compare_digest(key, _digest(given)):
                self.codes.pop(key, None)
                return grants, again
        return None

    def pair(self, code, name, os_name, csr):
        taken = self.take_code(code)
        if taken is None:
            raise PermissionError("code")
        grants, again = taken
        if again in self.clients:
            cid = again
            cert, fp = self.authority.sign_request(csr, cid)
            client = self.clients[cid]
            client.update(fingerprint=fp, os=str(os_name or "")[:20], paired=time.time())
            ws = self.sockets.get(cid)
            if ws is not None:
                asyncio.get_running_loop().create_task(ws.close())
            self.save()
            self._note(cid, client.get("name"), "", "paired")
            return cid, cert
        cid = again or secrets.token_hex(4)
        while cid in self.clients:
            cid = secrets.token_hex(4)
        cert, fp = self.authority.sign_request(csr, cid)
        self.clients[cid] = {"name": _name(name), "os": str(os_name or "")[:20], "fingerprint": fp, "paired": time.time(),
                             "lastSeen": None, "catalog": [], "permissions": permissions.clean({}), "commands": [], "state": {},
                             "grants": grants, "devices": []}
        self.save()
        self._note(cid, self.clients[cid]["name"], "", "paired")
        return cid, cert

    def client_for(self, fp):
        return next((cid for cid, c in self.clients.items() if fp and hmac.compare_digest(c.get("fingerprint", ""), fp)), None)

    async def serve(self, req, cid):
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=8_000_000)
        await ws.prepare(req)
        old = self.sockets.get(cid)
        if old is not None:
            await old.close()
        self.sockets[cid] = ws
        client = self.clients[cid]
        client["lastSeen"] = time.time()
        print(f"Linked PC {client.get('name')} connected.", flush=True)
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    data = msg.json()
                except ValueError:
                    continue
                if isinstance(data, dict):
                    await self._received(cid, data)
        finally:
            if self.sockets.get(cid) is ws:
                del self.sockets[cid]
                self._drop_forward(cid)
                self._drop_pages(cid)
                self.watching.pop(cid, None)
                self.told.pop(cid, None)
                self.tell_watched()
                self.prune_state(cid)
                if cid in self.clients:
                    self.clients[cid]["lastSeen"] = time.time()
                    self.save()
                    self.publish(cid)
                    self.host.publish("manifest", {})
                    print(f"Linked PC {self.clients[cid].get('name')} went offline.", flush=True)
            for rid, future in list(self.pending.items()):
                if getattr(future, "cid", None) == cid and not future.done():
                    future.set_exception(RemoteError(i18n.t("core.pc_went_offline", name=client.get("name") or "PC")))
        return ws

    async def _received(self, cid, data):
        client = self.clients.get(cid)
        if client is None:
            return
        kind = data.get("t")
        client["lastSeen"] = time.time()
        if kind == "hello":
            client["name"] = _name(data.get("name"), client.get("name") or "PC")
            client["os"] = str(data.get("os") or client.get("os") or "")[:20]
            client["version"] = str(data.get("version") or "")[:30]
            client["pages"] = data.get("pages") if data.get("pages") in ("server", "pc") else "server"
        if kind in ("hello", "lang"):
            client["lang"] = data.get("lang") if data.get("lang") in i18n.LANGUAGES else None
            if kind == "lang":
                self.send_actions(cid)
                return
        if kind in ("hello", "devices") and "devices" in data:
            for pair in data["moved"][:devices.MAX] if isinstance(data.get("moved"), list) else []:
                if isinstance(pair, list) and len(pair) == 2 and all(isinstance(d, str) and devices.DEVICE.fullmatch(d) for d in pair):
                    self.rules.rename(f"{cid}/{pair[0]}", f"{cid}/{pair[1]}")
                    if moved := deck.move_layouts(self.host.deck, f"{cid}/{pair[0]}", f"{cid}/{pair[1]}"):
                        self.host.set_deck(moved)
            if data.get("moved"):
                self.send(cid, {"t": "moved", "moved": data["moved"]})
            client["devices"] = devices.clean_list(data.get("devices"))
            if kind == "devices":
                self.save()
        if kind == "bye":
            # Unlinked to use a code that links it again: it keeps its place, its rules and the screens beside it.
            if not self.relinking(cid):
                asyncio.get_running_loop().create_task(self.remove(cid, notify=False))
            return
        if kind == "watching":
            on = data.get("on") is True
            if on and not self.watching.get(cid, True):
                self._send_readings(cid)
            self.watching[cid] = on
            self.host.kick()
            self.tell_watched()
            return
        if kind in ("press", "control", "fetch", "manage", "deck", "automation", "plugins", "photo"):
            asyncio.get_running_loop().create_task(self._answer(cid, data))
            return
        if kind == "ext_state":
            self.ext_state(cid, data.get("data"), data.get("full") is True)
            return
        if kind == "pages":
            self.take_pages(cid, data)
            return
        if kind == "page_state":
            self.page_state(cid, data)
            return
        if kind in ("hello", "extensions"):
            # A PC that does not send them (an older one) offers nothing.
            notes = []
            client["extensions"] = clean_extensions(data.get("extensions"), {pid for pid, p in self.host.plugins.items() if p.builtin} | self.host.private_state_ids, notes)
            if notes:
                self._note(cid, client.get("name"), "extensions", "dropped", ", ".join(notes))
        if kind in ("hello", "catalog") and "catalog" in data:
            client["catalog"] = clean_catalog(data.get("catalog"))
        if kind in ("hello", "permissions") and "levels" in data:
            client["levels"] = clean_levels(data.get("levels"))
        if kind in ("hello", "permissions") and "permissions" in data:
            client["permissions"] = permissions.clean(data.get("permissions"))
            client["commands"] = [_name(c, "") for c in data.get("commands") or [] if _name(c, "")][:50]
        if kind in ("hello", "state", "permissions"):
            shared = data.get("state") if isinstance(data.get("state"), dict) else client.get("state") or {}
            client["state"] = permissions.shared_state(shared) if client["permissions"].get("status") else {}
        if kind in ("hello", "pending"):
            pending = data.get("pending")
            client["pending"] = pending if isinstance(pending, dict) and isinstance(pending.get("what"), str) else None
        if kind in ("result", "choices", "ext_got", "photo_got"):
            future = self.pending.pop(str(data.get("id")), None)
            if future and not future.done():
                future.set_result(data)
            return
        if kind in ("hello", "catalog", "permissions", "extensions"):
            self.save()
            await self._refresh_actions(cid)
        self.publish(cid)
        if kind == "hello":
            self._start_forward(cid)

    async def _ask(self, cid, message, timeout, device=None):
        ws = self.sockets.get(cid)
        if ws is None:
            raise ConnectionError
        rid = secrets.token_hex(6)
        future = asyncio.get_running_loop().create_future()
        future.cid, future.device = cid, device
        self.pending[rid] = future
        try:
            await ws.send_json({**message, "id": rid})
            async with asyncio.timeout(timeout):
                return await future
        finally:
            self.pending.pop(rid, None)

    async def relay(self, cid, do, params):
        client = self.clients.get(cid)
        name = (client or {}).get("name") or "PC"
        label = next((item["label"] for item in (client or {}).get("catalog") or [] if item["id"] == do), do)
        if client is None:
            raise RemoteError(i18n.t("core.pc_not_linked"))
        device = devices.acting.get()
        if not self.rules.allowed(device, cid):
            self._note(cid, name, do, "refused_device", self.device_name(device))
            raise RemoteError(i18n.t("core.device_may_not_control", device=self.device_name(device), name=name))
        if not self.online(cid):
            self._note(cid, name, do, "offline")
            raise RemoteError(i18n.t("core.pc_offline_not_replayed", name=name))
        if not permissions.allowed(client.get("permissions"), do, params):
            self._note(cid, name, do, "refused")
            raise RemoteError(i18n.t("core.pc_refused_action", name=name, action=label))
        try:
            answer = await self._ask(cid, {"t": "run", "do": do, "params": params}, ANSWER_SECONDS)
        except (ConnectionError, ConnectionResetError):
            self._note(cid, name, do, "offline")
            raise RemoteError(i18n.t("core.pc_offline_not_replayed", name=name)) from None
        except TimeoutError:
            self._note(cid, name, do, "timeout")
            raise RemoteError(i18n.t("core.pc_did_not_answer", name=name)) from None
        errors = [str(e)[:300] for e in answer.get("errors") or []]
        if answer.get("refused"):
            self._note(cid, name, do, "refused")
            raise RemoteError(i18n.t("core.pc_refused_action", name=name, action=label))
        self._note(cid, name, do, "failed" if errors else "ok", "; ".join(errors))
        if errors:
            raise RemoteError(f"{name}: " + "; ".join(errors))
        return {"client": [c for c in answer.get("client") or [] if isinstance(c, dict) and c.get("type") in ("toast", "open")], "errors": []}

    async def choices(self, cid, url):
        client = self.clients.get(cid)
        if client is None or not url.startswith("/p/") or ".." in url:
            raise web.HTTPNotFound()
        plugin = url.split("/")[2]
        rights = permissions.clean(client.get("permissions"))
        if not any(item["id"].startswith(plugin + ".") and rights.get(item["right"]) for item in client.get("catalog") or []):
            raise web.HTTPForbidden()
        if not self.online(cid):
            raise web.HTTPServiceUnavailable(text=i18n.t("core.pc_is_offline", name=client.get("name") or "PC"))
        try:
            answer = await self._ask(cid, {"t": "choices", "url": url}, CHOICES_SECONDS)
        except (ConnectionError, TimeoutError):
            raise web.HTTPServiceUnavailable(text=i18n.t("core.pc_did_not_answer", name=client.get("name") or "PC")) from None
        return answer.get("data")

    # The extensions the PCs offer to the server's pages. The server shows them with its own copy of their files and
    # takes from the PC only data: their description, their state under the PC's own keys, and the answers of their routes.

    def offered(self, cid):
        client = self.clients.get(cid) or {}
        rights = permissions.clean(client.get("permissions"))
        if not rights.get("extensions") or not permissions.clean_grants(client.get("grants"))["show"]:
            return []
        return [e for e in client.get("extensions") or [] if e["id"] not in permissions.ADVANCED_PLUGINS or rights["advanced"]]

    def runs(self, pid):
        plugin = self.host.plugins.get(pid)
        return plugin is not None and self.host.enabled(plugin)

    def offers(self):
        out = {}
        for cid in sorted(self.clients):
            for ext in self.offered(cid):
                if not self.runs(ext["id"]):
                    out.setdefault(ext["id"], {"meta": ext, "machines": []})["machines"].append(f"pc:{cid}")
        return out

    def relayed(self, cid):
        return {e["id"] for e in self.offered(cid) if not self.runs(e["id"])}

    def machine_for(self, pid, target):
        """The machine running an extension for a tile aimed at `target` ("pc:<cid>", "server", or empty for Auto): the
        server when it runs it, the named PC when it offers it, else the only PC that offers it. None otherwise."""
        if self.runs(pid):
            return "server"
        machines = (self.offers().get(pid) or {}).get("machines") or []
        target = str(target or "")
        if target.startswith("pc:"):
            return target if target in machines else None
        return machines[0] if len(machines) == 1 else None

    def ext_status(self, pid, target):
        """Why a tile of an extension a PC offers can't work: ("offline" | "not_shared", PC name), ("no_machine", None),
        ("install", None) when the server has no copy of its files, or None when it works."""
        machine = self.machine_for(pid, target)
        if machine == "server":
            return None
        named = machine or str(target or "")
        cid = named[3:] if named.startswith("pc:") else None
        client = self.clients.get(cid) if cid else None
        if client is None:
            return "no_machine", None
        name = client.get("name") or "PC"
        if machine is None:
            return ("not_shared" if self.online(cid) else "offline"), name
        ext = next((e for e in client.get("extensions") or [] if e["id"] == pid), {})
        if relay.asset_folder(pid, ext.get("version")) is None:
            return "install", None
        return None if self.online(cid) else ("offline", name)

    def prune_state(self, cid, keep=()):
        sizes = self.ext_sizes.get(cid) or {}
        for key in [k for k in sizes if not _owns(k, keep)]:
            del sizes[key]
            self.host.set_state(f"pc-{cid}_{key}", None)

    def ext_state(self, cid, data, full):
        name = (self.clients.get(cid) or {}).get("name")
        now = time.monotonic()
        times = [t for t in self.ext_times.get(cid, ()) if now - t < STATE_WINDOW]
        if len(times) >= STATE_BURST:
            self._note(cid, name, "ext_state", "dropped", "rate")
            return
        self.ext_times[cid] = [*times, now]
        relayed = self.relayed(cid)
        sizes = self.ext_sizes.setdefault(cid, {})
        incoming = data if isinstance(data, dict) else {}
        if full:
            incoming = {**dict.fromkeys(sizes), **incoming}
        dropped = 0
        for key, value in incoming.items():
            if not (isinstance(key, str) and STATE_KEY.fullmatch(key) and _owns(key, relayed)):
                dropped += 1
                continue
            size = 0 if value is None else _size(value)
            if size > MAX_KEY_BYTES or (key not in sizes and value is not None and len(sizes) >= MAX_KEYS) \
                    or sum(sizes.values()) - sizes.get(key, 0) + size > MAX_STATE_BYTES:
                dropped += 1
                continue
            if value is None:
                sizes.pop(key, None)
            else:
                sizes[key] = size
            self.host.set_state(f"pc-{cid}_{key}", value)
        if dropped:
            self._note(cid, name, "ext_state", "dropped", f"{dropped} keys")

    def used_words(self):
        deck = self.host.deck
        if self.deck_words[0] is not deck:
            words = set(WORD.findall(json.dumps(deck, ensure_ascii=False)))
            self.deck_words = (deck, frozenset(words | {w.partition("_")[0] for w in words}))
        return self.deck_words[1]

    def sync_extensions(self, cid):
        relayed = self.relayed(cid)
        self.prune_state(cid, relayed)
        if not self.online(cid):
            return
        used = self.used_words()
        wants = sorted(pid for pid in relayed if pid in used)
        if self.wanted.get(cid, []) != wants:
            self.wanted[cid] = wants
            self.send(cid, {"t": "wants", "extensions": wants})

    async def ext_get(self, device, pid, path_qs):
        parts = urlsplit(path_qs)
        segments = parts.path.split("/")
        offer = self.offers().get(pid)
        if (offer is None or len(segments) != 4 or segments[:3] != ["", "p", pid] or not segments[3] or parts.scheme or parts.netloc
                or ".." in path_qs or "\\" in path_qs or len(path_qs) > 2000):
            return {"status": 404}
        machines = [self.machine_for(pid, w.get("machine") or page.get("machine")) for page in self.host.deck.get("pages") or []
                    for w in tiles.of(page) if str(w.get("type") or "").startswith(pid + ".")]
        machines.append(self.machine_for(pid, ""))
        cids = [m[3:] for m in dict.fromkeys(machines) if m and m.startswith("pc:") and self.online(m[3:])]
        if not cids:
            return {"status": 503}
        now = time.monotonic()
        key = (tuple(cids), path_qs)
        hit = self.ext_cache.get(key)
        if hit and hit[0] > now:
            return hit[1]
        device = str(device or "")
        times = [t for t in self.ext_rate.get(device, ()) if now - t < EXT_WINDOW]
        if len(times) >= EXT_RATE:
            return {"status": 429}
        self.ext_rate[device] = [*times, now]
        while len(self.ext_rate) > 1024:
            self.ext_rate.pop(next(iter(self.ext_rate)))
        out = {"status": 503}
        for cid in cids:
            if self.ext_busy.get(cid, 0) >= EXT_IN_FLIGHT:
                continue
            self.ext_busy[cid] = self.ext_busy.get(cid, 0) + 1
            try:
                out = _ext_answer(await self._ask(cid, {"t": "ext_get", "url": path_qs}, EXT_GET_SECONDS))
            except (ConnectionError, TimeoutError, RemoteError):
                out = {"status": 503}
                continue
            finally:
                self.ext_busy[cid] -= 1
            if out["status"] == 200:
                self.ext_cache = {k: v for k, v in self.ext_cache.items() if v[0] > now}
                while len(self.ext_cache) >= EXT_CACHE:
                    self.ext_cache.pop(next(iter(self.ext_cache)))
                self.ext_cache[key] = (now + EXT_CACHE_SECONDS, out)
                return out
        return out

    def send(self, cid, message):
        ws = self.sockets.get(cid)
        if ws is None or ws.closed:
            return
        task = asyncio.get_running_loop().create_task(ws.send_json(message))
        task.add_done_callback(lambda t: t.cancelled() or t.exception())

    def mirror_message(self, cid):
        client = self.clients.get(cid) or {}
        if not permissions.clean_grants(client.get("grants"))["show"]:
            return {"t": "mirror", "deck": None}
        host = self.host
        cfg = host.deck
        # Like a screen, a PC that cannot edit the pages gets the API requests without their URL, headers and body.
        if not permissions.clean_grants(client.get("grants"))["edit"] and cfg.get("apis"):
            cfg = {**cfg, "apis": [{k: a[k] for k in ("id", "name", "every", "open", "enabled") if k in a} for a in cfg["apis"] if isinstance(a, dict)]}
        cfg = self._seen_by(cid, cfg)
        return {"t": "mirror", "deck": cfg,
                "enabled": sorted(pid for pid, plugin in host.plugins.items() if host.enabled(plugin)),
                "actions": sorted(host.actions), "controls": sorted(host.controls),
                "offers": {pid: offer["machines"] for pid, offer in self.offers().items()}}

    def _seen_by(self, cid, cfg):
        """The pages without the addresses of the other screens, for a PC that may not see them or has no use for them."""
        grants = permissions.clean_grants((self.clients.get(cid) or {}).get("grants"))
        if grants["edit"] and grants["see_devices"]:
            return cfg
        return {**cfg, "pages": [deck.only_layouts(p, lambda key: key.startswith(f"{cid}/")) for p in cfg.get("pages") or []]}

    def _unseen_kept(self, cid, cfg):
        """Pages saved by a PC, with the layouts it was not shown put back."""
        seen = {p["id"]: p.get("layouts") or {} for p in self._seen_by(cid, self.host.deck).get("pages") or []}
        hidden = {p["id"]: {k: v for k, v in (p.get("layouts") or {}).items() if k not in seen[p["id"]]} for p in self.host.deck.get("pages") or []}
        return {**cfg, "pages": [{**p, "layouts": {**(p.get("layouts") or {}), **hidden[p["id"]]}} if isinstance(p, dict) and hidden.get(p.get("id")) else p
                                 for p in cfg.get("pages") or []]}

    def send_mirror(self, cid):
        message = self.mirror_message(cid)
        if self.mirrors.get(cid) != message:
            self.mirrors[cid] = message
            self.send(cid, message)

    def actions_message(self, cid):
        from ..automation.automations import clock_state
        from ..extensions.host import Host

        grants = permissions.clean_grants((self.clients.get(cid) or {}).get("grants"))
        if not (grants["show"] and grants["edit"]):
            return {"t": "actions", "groups": [], "zone": None}
        groups = []
        for plugin in self.host.plugins.values():
            if plugin.id == f"pc-{cid}" or not self.host.enabled(plugin):
                continue
            loc = plugin.folder / "locales" if plugin.folder else None
            found = [{**Host._meta(meta, loc), "id": f"{plugin.id}.{key}"} for key, (meta, _) in plugin.declared("action").items() if not meta.get("hidden")]
            if found:
                groups.append({"id": plugin.id, "name": i18n.t(plugin.name, loc), "icon": plugin.icon, "actions": found})
        clock = clock_state(datetime.datetime.now())
        return {"t": "actions", "groups": groups, "zone": {"zone": clock["zone"], "utc": clock["utc"]}}

    def send_lang(self, cid):
        if self.langs.get(cid) != i18n.own():
            self.langs[cid] = i18n.own()
            self.send(cid, {"t": "lang", "lang": i18n.own()})

    def send_actions(self, cid):
        with i18n.using((self.clients.get(cid) or {}).get("lang")):
            message = self.actions_message(cid)
        if self.catalogs.get(cid) != message:
            self.catalogs[cid] = message
            self.send(cid, message)

    def _start_forward(self, cid):
        self._drop_forward(cid)
        forward = _Forward(self, cid)
        self.forwards[cid] = forward
        self.host.clients.add(forward)
        self.send_mirror(cid)
        self.send_lang(cid)
        self.send_actions(cid)
        self._send_readings(cid)
        self.overviews.pop(cid, None)
        self.send_overview(cid)
        self.told.pop(cid, None)
        self.tell_watched()
        self.sync_extensions(cid)
        self.ask_pages(cid)
        self.host.kick()

    def _send_readings(self, cid):
        private, own = self.host.private_state_ids, f"pc-{cid}_"
        self.send(cid, {"t": "readings", "data": {k: v for k, v in self.host.state.items()
                                                  if k.partition("_")[0] not in private and not k.startswith(own)}})

    def tell_watched(self):
        on = any(getattr(c, "ip", None) != "link" for c in self.host.clients) or any(self.watching.get(cid, True) for cid in self.sockets)
        for cid in list(self.sockets):
            if self.told.get(cid) != on:
                self.told[cid] = on
                self.send(cid, {"t": "watched", "on": on})

    def _drop_forward(self, cid):
        forward = self.forwards.pop(cid, None)
        if forward is not None:
            forward.close()
            self.host.clients.discard(forward)
        self.mirrors.pop(cid, None)
        self.catalogs.pop(cid, None)
        self.langs.pop(cid, None)
        self.overviews.pop(cid, None)
        self.wanted.pop(cid, None)

    # A PC's own pages on the screens of the server. Each screen has a list of whose pages to show, and takes the first
    # PC of it that is connected and shares its pages, else the server's. The PC answers such a screen like one of its own.

    def source_of(self, device):
        """The linked PC whose pages a screen of the server shows now. None is the server, which ends every list."""
        # Every address is a browser to for_ip: one taken off the list, or handed to another device, gets the server's pages.
        if not device or (device[:2] == "b:" and not any(isinstance(c, dict) and c.get("ip") == device[2:] for c in self.app["settings"].get("clients") or [])):
            return None
        return next((s for s in self.sources.get(device) if s in self.shown), None)

    def ask_pages(self, cid):
        self.send(cid, {"t": "pages", "want": self.sources.uses(cid)})

    def set_sources(self, device, sources):
        if (not isinstance(sources, list) or device not in {d["id"] for d in devices.listed(self.app)}
                or any(not isinstance(s, str) or (s != "server" and s not in self.clients) for s in sources)):
            raise ValueError("sources")
        self.sources.set(device, sources)
        for cid in list(self.sockets):
            self.ask_pages(cid)
            if not self.sources.uses(cid):
                self._drop_pages(cid, quiet=True)
        self.repick()

    def repick(self):
        self.host.publish("deck", self.host.deck)
        self.host.publish("manifest", {})

    def _drop_pages(self, cid, quiet=False):
        self.readings.pop(cid, None)
        if self.shown.pop(cid, None) is not None and not quiet:
            self.repick()

    def take_pages(self, cid, data):
        """The pages a PC shares, as its own screens get them. Its extensions draw with the server's copy of their files and
        its texts: from the PC come only names, sizes and where each reading is, never code."""
        try:
            cfg = deck.clean(data.get("deck")) if self.sources.uses(cid) else None
        except Exception:
            cfg = None
        if cfg is None:
            return self._drop_pages(cid)
        plugins, folders = [], {}
        for item in (data.get("plugins") if isinstance(data.get("plugins"), list) else [])[:MAX_PAGE_PLUGINS]:
            pid = item.get("id") if isinstance(item, dict) else None
            if not isinstance(pid, str) or not market.SLUG.fullmatch(pid) or pid in folders:
                continue
            own, version = self.host.plugins.get(pid), item.get("version")
            folder = folders[pid] = own.folder if own else relay.asset_folder(pid, version if isinstance(version, str) else None)
            files = {key: f"/ext/{pid}/{name}" if item.get(key) and folder and (folder / name).exists() else None
                     for key, name in (("script", "widget.js"), ("style", "widget.css"))}
            metas = {key: [m for m in item.get(key) or [] if isinstance(m, dict) and isinstance(m.get(named), str)] if isinstance(item.get(key), list) else []
                     for key, named in (("actions", "id"), ("controls", "id"), ("widgets", "type"))}
            entry = {"id": pid, "name": str(item.get("name") or pid)[:120], "icon": _icon(item.get("icon")) or "puzzle", "description": "",
                     "category": str(item.get("category") or pid)[:120], "builtin": item.get("builtin") is True, "enabled": item.get("enabled") is True,
                     "status": None, **metas, "presets": [], **files, "adds": {"widgets": 0, "presets": 0, "actions": 0, "controls": 0}}
            if item.get("script") and not files["script"]:
                entry.update(relayed=True, needs_install="update" if (USER_PLUGINS / pid).is_dir() else "install")
            plugins.append(entry)
        bound = [b for b in data.get("bound") or [] if isinstance(b, str) and market.SLUG.fullmatch(b)][:MAX_PAGE_PLUGINS] if isinstance(data.get("bound"), list) else []
        self.shown[cid] = {"deck": cfg, "plugins": plugins, "folders": folders, "machine": {"me": f"pc:{cid}", "auto": f"pc:{cid}", "bound": bound}}
        self.repick()

    async def pc_photo(self, name, device=None):
        folder = photos.FOLDER_NAME.fullmatch(name)
        # A folder photo can't be checked against its name: only the PC this screen shows may answer for it.
        source = self.source_of(device) if folder and device else None
        for cid, shown in list(self.shown.items()):
            if folder and cid != source:
                continue
            if not self.online(cid) or not (photos.folders(shown["deck"]) if folder else name in photos.named(json.dumps(shown["deck"]))):
                continue
            try:
                answer = await self._ask(cid, {"t": "photo_get", "name": name}, PHOTO_SECONDS)
            except (ConnectionError, TimeoutError):
                continue
            raw = answer.get("data")
            if isinstance(raw, str) and len(raw) <= MAX_PHOTO_B64:
                with contextlib.suppress(ValueError):
                    data = base64.b64decode(raw, validate=True)
                    if folder:
                        if path := photos.keep(name, data):
                            return path
                        continue
                    if photos.name_of(data) == name:
                        photos.store(data)
                        return photos.find(name)
        return None

    def page_plugins(self, cid):
        shown = self.shown[cid]
        return [{**p, "strings": i18n.catalog(folder / "locales") if (folder := shown["folders"].get(p["id"])) else {}} for p in shown["plugins"]]

    def page_folder(self, pid):
        return next((s["folders"][pid] for s in self.shown.values() if s["folders"].get(pid)), None)

    def page_state(self, cid, data):
        """A PC's readings for the screens that show its pages. `view` holds what a screen that only looks gets instead."""
        if cid not in self.shown:
            return
        full, view = (data.get(k) if isinstance(data.get(k), dict) else {} for k in ("data", "view"))
        kept = self.readings.setdefault(cid, {"full": {}, "view": {}, "sizes": {}})
        sizes = kept["sizes"]
        if data.get("full") is True:
            full = {**dict.fromkeys(kept["full"]), **full}
        sent, dropped = {}, 0
        for key, value in full.items():
            size = 0 if value is None else _size(value) + (_size(view[key]) if key in view else 0)
            if len(key) > 100 or size > MAX_PAGE_KEY_BYTES or (key not in sizes and value is not None and len(sizes) >= MAX_PAGE_KEYS) \
                    or sum(sizes.values()) - sizes.get(key, 0) + size > MAX_PAGE_BYTES:
                dropped += 1
                continue
            for part in kept.values():
                part.pop(key, None)
            if value is not None:
                kept["full"][key], sizes[key] = value, size
                if key in view:
                    kept["view"][key] = view[key]
            sent[key] = value
        if dropped:
            self._note(cid, (self.clients.get(cid) or {}).get("name"), "page_state", "dropped", f"{dropped} keys")
        if sent:
            self.host.publish("shown", (cid, sent, {**sent, **{k: view[k] for k in sent if k in view}}))

    def page_readings(self, cid, looks):
        kept = self.readings.get(cid) or {"full": {}, "view": {}}
        return {**kept["full"], **kept["view"]} if looks else dict(kept["full"])

    async def screen(self, cid, device, message):
        """What a screen that shows a PC's pages asks of that PC: a press or a level on one of its tiles, or the data of
        one of its extensions. The PC decides, as it does for its own screens. None when it does not answer."""
        if message["op"] != "fetch" and not self.rules.allowed(device, cid):
            return {"refused": True}
        if self.ext_busy.get(cid, 0) >= EXT_IN_FLIGHT * 2:
            return None
        self.ext_busy[cid] = self.ext_busy.get(cid, 0) + 1
        try:
            if message["op"] == "fetch":
                return _ext_answer(await self._ask(cid, {"t": "screen", **message}, EXT_GET_SECONDS))
            return await self._ask(cid, {"t": "screen", **message}, ANSWER_SECONDS, device)
        except (ConnectionError, TimeoutError, RemoteError):
            return None
        finally:
            self.ext_busy[cid] -= 1

    def piloted(self, device):
        """The machine a screen of the server pilots: the one set for it, else the first linked PC, so that linking
        another PC moves no screen. "server", a PC's id, or "" with no PC."""
        return self.partners.get(device) or next(iter(self.clients), "")

    def device_name(self, key):
        if not key:
            return ""
        owner, _, device = key.rpartition("/")
        if owner and not device:
            return (self.clients.get(owner) or {}).get("name") or "PC"
        found = devices.listed(self.app) if not owner else (self.clients.get(owner) or {}).get("devices") or []
        return next((d["name"] for d in found if d["id"] == device), device)

    def overview(self, viewer=None):
        pcs = [{"id": cid, "name": c.get("name") or "PC", "os": c.get("os"), "online": self.online(cid),
                "pages": c.get("pages") or "server", "devices": c.get("devices") or [], "shares_pages": permissions.clean(c.get("permissions"))["pages"],
                "grants": permissions.clean_grants(c.get("grants"))} for cid, c in self.clients.items()]
        pcs.sort(key=lambda p: (p["id"] != viewer, not p["online"], p["name"].lower()))
        screens = [{**d, "sources": self.sources.get(d["id"]), "showing": self.source_of(d["id"]) or "server"} if devices.SCREEN.fullmatch(d["id"]) else d
                   for d in devices.listed(self.app)]
        out = {"server": {"name": self.app["settings"].get("server_name") or "DashHub Server", "devices": screens},
               "pcs": pcs, "denied": self.rules.denied(), "partners": dict(self.partners.map),
               "first_pc": next(iter(self.clients), None)}
        if viewer is not None:
            out["me"] = viewer
            out["grants"] = permissions.clean_grants((self.clients.get(viewer) or {}).get("grants"))
        return out

    def send_overview(self, cid):
        grants = permissions.clean_grants((self.clients.get(cid) or {}).get("grants"))
        message = {"t": "overview", **self.overview(cid)} if grants["see_devices"] else {"t": "overview", "grants": grants,
                                                                                    "first_pc": next(iter(self.clients), None)}
        if grants["show"] and not grants["see_devices"]:
            message["server"] = {"name": self.app["settings"].get("server_name") or "DashHub Server"}
        if self.overviews.get(cid) != message:
            self.overviews[cid] = message
            self.send(cid, message)

    async def _overview_loop(self):
        while True:
            await asyncio.sleep(OVERVIEW_EVERY)
            for cid in list(self.sockets):
                with contextlib.suppress(Exception):
                    self.send_overview(cid)
            with contextlib.suppress(Exception):
                self.tell_watched()

    def set_grants(self, cid, grants):
        client = self.clients.get(cid)
        if client is None:
            return False
        client["grants"] = permissions.clean_grants({**permissions.clean_grants(client.get("grants")), **(grants or {})})
        self.save()
        self.send_mirror(cid)
        self.send_actions(cid)
        self.send_overview(cid)
        self.host.publish("manifest", {})
        return True

    async def _answer(self, cid, data):
        rid = data.get("id")
        try:
            with i18n.using((self.clients.get(cid) or {}).get("lang")):
                out = await self._handle(cid, data)
        except PermissionError as e:
            out = {"ok": False, "refused": True, "error": str(e) or i18n.t("core.manage_not_allowed")}
        except (ValueError, KeyError, TypeError):
            out = {"ok": False, "error": i18n.t("core.manage_not_allowed")}
        except Exception as e:
            out = {"ok": False, "error": str(e)[:300] or type(e).__name__}
        ws = self.sockets.get(cid)
        if ws is not None and not ws.closed:
            with contextlib.suppress(Exception):
                await ws.send_json({"t": "reply", "id": rid, **out})

    async def _handle(self, cid, data):
        client = self.clients[cid]
        grants = permissions.clean_grants(client.get("grants"))
        kind = data.get("t")
        device = data.get("device")
        if kind in ("press", "control") and device and not (isinstance(device, str) and devices.DEVICE.fullmatch(device)):
            return {"refused": True}  # a device the rules could not name must not pass as the server itself
        # Without a device, the PC acts as itself (its own screen, its automations): its grants decide, not the server's.
        acting = f"{cid}/{device or ''}"
        if kind in ("press", "control") and device == devices.SERVER_SCREEN:
            # One of the server's own screens pressed, on this PC's pages: the rules set for that screen apply, not this PC's.
            asked = self.pending.get(str(data.get("via")))
            acting = getattr(asked, "device", None) if getattr(asked, "cid", None) == cid else None
            if not acting:
                return {"refused": True}
        if kind == "press":
            if not grants["control"]:
                return {"refused": True}
            actions = [a for a in data.get("actions") or [] if isinstance(a, dict)][:MAX_PRESS]
            token = devices.acting.set(acting)
            try:
                result = await self.host.run(actions)
            finally:
                devices.acting.reset(token)
            return {"ok": not result["errors"], "client": result["client"], "errors": result["errors"]}
        if kind == "control":
            widget = data.get("widget") if isinstance(data.get("widget"), dict) else {}
            named = str(widget.get("control") or "")
            if not grants["control"] or (named not in self.host.controls and not named.startswith("pc-")):
                return {"refused": True}
            token = devices.acting.set(acting)
            try:
                await self.host.set_control(widget, float(data.get("value") or 0))
            except (OSError, RuntimeError) as e:
                return {"errors": [str(e)[:300]]}
            finally:
                devices.acting.reset(token)
            return {"ok": True}
        if kind == "fetch":
            named = isinstance(device, str) and devices.DEVICE.fullmatch(device)
            return await self._fetch(grants, str(data.get("url") or ""), device=acting if named else f"{cid}/")
        if kind == "manage":
            return self._manage(cid, grants, data)
        if kind == "automation":
            automations = self.app["automations"]
            if not grants["show"] or not grants["edit"]:
                raise PermissionError(i18n.t("core.edit_not_allowed"))
            if data.get("op") == "activity":
                return {"ok": True, "data": automations.activity()}
            auto = automations.find(str(data.get("aid") or ""))
            if data.get("op") not in ("run", "stop") or not grants["control"]:
                raise PermissionError(i18n.t("core.edit_not_allowed"))
            if auto is None:
                return {"ok": False, "missing": True}
            if data["op"] == "stop":
                automations.halt(auto["id"])
                return {"ok": True, "data": {"errors": []}}
            return {"ok": True, "data": await automations.manual(auto)}
        if kind == "photo":
            if not grants["show"]:
                raise PermissionError(i18n.t("core.edit_not_allowed"))
            if data.get("op") == "get":
                name = data.get("name")
                path = photos.find(name) or await asyncio.to_thread(photos.folder_file, name, photos.folders(self.host.deck))
                return {"ok": True, "data": base64.b64encode(path.read_bytes()).decode()} if path else {"ok": False}
            if data.get("op") == "list":
                widget = deck.find(self.host.deck, str(data.get("wid") or ""))
                roots = photos.folders({"pages": [{"widgets": [widget]}]}) if widget else None
                return {"ok": True, "photos": list(await asyncio.to_thread(photos.scan, roots.pop()))} if roots else {"ok": False}
            raw = data.get("data")
            if data.get("op") != "put" or not grants["edit"]:
                raise PermissionError(i18n.t("core.edit_not_allowed"))
            if not isinstance(raw, str) or len(raw) > MAX_PHOTO_B64:
                return {"ok": False, "error": i18n.t("core.photo_too_large")}
            try:
                return {"ok": True, "name": await asyncio.to_thread(photos.store, base64.b64decode(raw, validate=True))}
            except photos.Full:
                return {"ok": False, "error": i18n.t("core.photo_too_many")}
        if kind == "deck":
            if not grants["show"] or not grants["edit"] or not isinstance(data.get("deck"), dict):
                raise PermissionError(i18n.t("core.edit_not_allowed"))
            if data.get("rev") and data["rev"] != deck.revision(self._seen_by(cid, self.host.deck)):
                return {"ok": False, "conflict": True}
            # Automations run with no screen, so no device rule stops them: setting one that acts on a PC takes Control.
            # shortcut: an automation that starts an existing sequence is not counted, check it if roles grow finer.
            if not grants["control"] and _pc_actions(data["deck"]) != _pc_actions(self.host.deck):
                raise PermissionError(i18n.t("core.edit_needs_control"))
            # A folder shown in a gallery is a read of the server's disk: a layout right is not enough to pick a new one.
            new = any(kind.folders(data["deck"]) - kind.folders(self.host.deck) for kind in (photos, videos))
            if not grants["manage_pcs"] and new:
                raise PermissionError(i18n.t("core.folder_needs_manage"))
            try:
                self.host.set_deck(self._unseen_kept(cid, data["deck"]))
            except ValueError as e:
                return {"ok": False, "error": str(e)}
            self._note(cid, client.get("name"), "", "edited")
            return {"ok": True, "rev": deck.revision(self._seen_by(cid, self.host.deck))}
        if kind == "plugins":
            return await self._plugins(cid, grants, data)
        raise ValueError(kind)

    async def _plugins(self, cid, grants, data):
        """The server's extensions, for the Extensions window of a linked PC. Only an Admin PC changes them."""
        op = data.get("op")
        admin = grants["edit"] and grants["manage_pcs"]
        if op == "list":
            if not grants["show"]:
                raise PermissionError(i18n.t("core.edit_not_allowed"))
            out = []
            for entry in self.host.manifest(True)["plugins"]:
                if entry["id"].startswith("pc-") or entry.get("load_error"):
                    continue
                entry = {**{k: entry[k] for k in PLUGIN_KEYS if k in entry}, **({"enabled": False, "relayed": False} if entry.get("blocked") else {})}
                own = f"/p/{entry['id']}/"
                entry["settings"] = [{**f, "server_only": True} if f.get("kind", "text") not in SHARED_KINDS
                                     and not (f.get("kind") in FETCHED_KINDS and str(f.get("url") or "").startswith(own)) else f
                                     for f in entry.get("settings") or []]
                entry["opens_here"] = bool(LOCAL_LINK.search(entry.get("status") or ""))
                if not admin:
                    # Saved values hold keys, addresses and accounts as plain text, and a local link can carry a key.
                    for key in ("settings", "config", "secrets_set"):
                        entry.pop(key, None)
                    if entry["opens_here"]:
                        entry.update(status=None, status_level=None, status_field=None)
                out.append(entry)
            return {"ok": True, "data": {"plugins": out, "admin": admin}}
        if not admin:
            raise PermissionError(i18n.t("core.server_extensions_admin_only"))
        if op == "fetch":
            # The lists a setting offers answer the owner's editor only, which an Admin PC stands for here.
            # Only those lists: the admin role must not open the extension's other routes.
            url = str(data.get("url") or "")
            path = urlsplit(url).path
            plugin = self.host.plugins.get(path.split("/")[2]) if path.count("/") == 3 else None
            if plugin is None or not any(f.get("kind") in FETCHED_KINDS and urlsplit(str(f.get("url") or "")).path == path for f in plugin.settings):
                return {"status": 404}
            return await self._fetch(grants, url, "admin")
        pid = str(data.get("pid") or "")
        plugin = self.host.plugins.get(pid)
        if plugin is None or pid.startswith("pc-"):
            return {"ok": False, "missing": True}
        if op == "enable":
            await self.host.set_enabled(pid, data.get("on") is True)
        elif op == "config" and isinstance(data.get("values"), dict):
            values = data["values"]
            # A remote PC that points an extension elsewhere must not take the saved token along: it has to give it again.
            moved = any(f.get("kind", "text") in ("text", "textarea") and f["key"] in values and values[f["key"]] != plugin.config.get(f["key"])
                        and (ADDRESS.search(f["key"]) or "://" in f"{values[f['key']]}{plugin.config.get(f['key']) or ''}")
                        for f in plugin.settings)
            cleared = [f["key"] for f in plugin.settings if moved and f.get("kind") == "secret" and plugin.config.get(f["key"]) and not values.get(f["key"])]
            for key in cleared:
                plugin.config.pop(key, None)
            await self.host.set_config(pid, values)
            self._note(cid, self.clients[cid].get("name"), pid, "edited")
            return {"ok": True, "data": {"cleared": cleared}}
        else:
            raise ValueError(op)
        self._note(cid, self.clients[cid].get("name"), pid, "edited")
        return {"ok": True}

    async def _fetch(self, grants, url, role=None, device=None):
        if not grants["show"]:
            return {"status": 404}
        path = urlsplit(url).path
        parts = path.split("/")
        pid = parts[2] if path.startswith("/p/") and len(parts) == 4 else ""
        if role is None and pid and not self.runs(pid) and pid in self.offers():
            return await self.ext_get(device, pid, url)
        return await relay.call_route(self.host, self.app, url, role or ("control" if grants["control"] else "view"), grants["control"])

    def _manage(self, cid, grants, data):
        op = data.get("op")
        if op == "rule":
            device, pc = str(data.get("device") or ""), str(data.get("pc") or "")
            # A PC always decides for its own screens, and only it does. The server's screens need the right to manage devices.
            if "/" in device and not device.startswith(cid + "/"):
                raise PermissionError(i18n.t("core.device_setting_belongs_to_pc"))
            if "/" not in device and not grants["manage_devices"]:
                raise PermissionError(i18n.t("core.manage_not_allowed"))
            if pc not in self.clients:
                raise ValueError(pc)
            self.rules.set(device, pc, data.get("allow") is True)
        elif op == "can":
            if not grants["manage_devices"]:
                raise PermissionError(i18n.t("core.manage_not_allowed"))
            device = str(data.get("device") or "")
            if "/" in device:
                raise PermissionError(i18n.t("core.device_setting_belongs_to_pc"))
            if not devices.set_can(self.app, device, data.get("can")):
                raise ValueError(device)
        elif op == "cast":
            from ..routes.preferences import set_casting

            if not grants["manage_devices"]:
                raise PermissionError(i18n.t("core.manage_not_allowed"))
            device = str(data.get("device") or "")
            if "/" in device:
                raise PermissionError(i18n.t("core.device_setting_belongs_to_pc"))
            if not device.startswith("c:") or not set_casting(self.app, data.get("on") is True, device[2:]):
                raise ValueError(device)
        elif op == "partner":
            # The machine a screen of the server acts on when its pages say Auto. A PC's own screens are not the server's to set.
            if not grants["manage_devices"]:
                raise PermissionError(i18n.t("core.manage_not_allowed"))
            device, pc = str(data.get("device") or ""), str(data.get("pc") or "")
            if "/" in device:
                raise PermissionError(i18n.t("core.device_setting_belongs_to_pc"))
            if pc and pc != "server" and pc not in self.clients:
                raise ValueError(pc)
            # Only a screen paired here gets a machine: a PC must not fill the list with addresses nobody allowed yet.
            if pc and device not in {d["id"] for d in devices.listed(self.app)}:
                raise ValueError(device)
            self.partners.set(device, pc)
            self.host.publish("deck", self.host.deck)
        elif op == "sources":
            if not grants["manage_devices"]:
                raise PermissionError(i18n.t("core.manage_not_allowed"))
            self.set_sources(str(data.get("device") or ""), data.get("sources"))
        elif op in ("rename_pc", "remove_pc", "grants"):
            pc = str(data.get("pc") or "")
            if not grants["manage_pcs"] or (op != "rename_pc" and pc == cid):
                raise PermissionError(i18n.t("core.manage_not_allowed"))
            if pc not in self.clients:
                raise ValueError(pc)
            if op == "rename_pc":
                self.rename(pc, data.get("name"))
            elif op == "grants":
                self.set_grants(pc, data.get("grants") if isinstance(data.get("grants"), dict) else {})
            else:
                asyncio.get_running_loop().create_task(self.remove(pc))
        else:
            raise ValueError(op)
        self.host.publish("manifest", {})
        for other in list(self.sockets):
            self.send_overview(other)
        return {"ok": True}

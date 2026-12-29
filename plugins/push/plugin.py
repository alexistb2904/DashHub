"""Values, notifications and page changes pushed to the Hub by other programs.

Anything that can send an HTTP request (a script, Home Assistant, a CI job, a game add-on) can put a value on the
screens without writing an extension:

    curl -X POST http://127.0.0.1:<port>/api/push/temperature -d 21.5
    curl -X POST http://127.0.0.1:<port>/api/push/build -H "Content-Type: application/json" -d '{"value":"passed","sub":"main"}'
    curl -X POST http://127.0.0.1:<port>/api/push/visitors -H "Content-Type: application/json" -d '{"add":1}'
    curl -X POST http://127.0.0.1:<port>/api/push -H "Content-Type: application/json" -d '{"cpu":41,"ram":63}'
    curl -X POST http://127.0.0.1:<port>/api/notify -H "Content-Type: application/json" -d '{"title":"Deploy","text":"Live"}'

The routes live in apps/server/dashhub/routes/push.py; this plugin keeps the values, publishes them under `push.<key>`
and draws the Webhook value widget.
"""

import re
import secrets
import time
from collections import deque

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, field
from dashhub.core.paths import DATA, write_json

KEY = re.compile(r"[A-Za-z0-9_-]{1,64}")
MAX_KEYS = 200
MAX_TEXT = 500
MAX_ITEMS = 50
MAX_BATCH = 50
SERIES = 48
CALLS = 10
LEVELS = {"ok", "warn", "error", "info"}
AUTO_LEVEL = {
    "ok": "ok", "passed": "ok", "pass": "ok", "success": "ok", "succeeded": "ok", "up": "ok", "online": "ok", "done": "ok", "on": "ok",
    "warn": "warn", "warning": "warn", "running": "info", "pending": "info", "queued": "info", "in_progress": "info",
    "error": "error", "failed": "error", "failure": "error", "fail": "error", "down": "error", "offline": "error", "crashed": "error",
}
FIELDS = ("value", "title", "sub", "unit", "icon", "level", "progress", "items", "ttl")


def _text(value, limit=MAX_TEXT):
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value
    return str(value)[:limit]


def _number(text):
    try:
        number = float(text)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return int(number) if number.is_integer() and "." not in str(text) and "e" not in str(text).lower() else number


def normalize(body):
    if not isinstance(body, dict):
        if isinstance(body, str):
            raw = body.strip()
            number = _number(raw)
            body = {"value": number if number is not None else raw}
        else:
            body = {"value": body}
    out = {}
    for key in FIELDS:
        if key not in body or body[key] is None:
            continue
        value = body[key]
        if key == "items":
            if isinstance(value, list):
                items = []
                for item in value[:MAX_ITEMS]:
                    if isinstance(item, dict):
                        entry = {k: _text(item.get(k), 120) for k in ("label", "value", "level") if item.get(k) is not None}
                        if entry.get("level") not in LEVELS:
                            entry.pop("level", None)
                        items.append(entry)
                    else:
                        items.append({"label": _text(item, 120)})
                out["items"] = items
        elif key == "progress":
            number = value if isinstance(value, (int, float)) and not isinstance(value, bool) else _number(value)
            if number is not None:
                out["progress"] = max(0.0, min(1.0, number / 100 if number > 1 else number))
        elif key == "ttl":
            number = _number(value) if not isinstance(value, (int, float)) else value
            if number and number > 0:
                out["ttl"] = min(float(number), 365 * 86400)
        elif key == "value":
            out["value"] = value if isinstance(value, (bool, int, float)) else _text(value)
        else:
            out[key] = _text(value, 120 if key != "sub" else 200)
    level = out.get("level")
    if level not in LEVELS:
        out.pop("level", None)
        guess = AUTO_LEVEL.get(str(out.get("value", "")).strip().lower())
        if guess:
            out["level"] = guess
    return out


class Push(Plugin):
    id = "push"
    scope = "network"
    name = "push.name"
    description = "push.description"
    icon = "send"
    interval = 5
    always = True

    settings = [
        field("lan", "push.allow_other_machines", kind="bool", default=False, help="push.allow_other_machines_help"),
        field("key", "push.webhook_key", default="", when="lan", help="push.webhook_key_help"),
        field("read_key", "push.read_key", default="", when="lan", help="push.read_key_help"),
        field("sequences", "push.runnable_sequences", kind="remote", url="/api/admin/sequences", multi=True, default=[],
              help="push.runnable_sequences_help"),
        field("notify_sound", "push.notifications_chime", kind="bool", default=True, help="push.notifications_chime_help", advanced=True),
    ]

    widgets = [
        dict(type="push.value", label="push.pushed_value", icon="send", w=4, h=2, fields=[
            field("key", "push.key", kind="remote", url="/p/push/keys", custom=True, help="push.key_help"),
            field("caption", "push.caption", help="push.caption_help"),
            field("style", "push.style", kind="select", default="value", choices=[
                ["value", "push.style_value"], ["gauge", "push.style_gauge"], ["chart", "push.style_chart"], ["list", "push.style_list"]]),
            field("stale", "push.show_age", kind="bool", default=True),
        ]),
    ]

    stream_deck_support = {"push.value": "simple"}

    async def start(self):
        self.values = {}
        self.calls = deque(maxlen=CALLS)
        stored = await self.storage.get("values", {}) or {}
        now = time.time()
        for key, entry in stored.items():
            if KEY.fullmatch(key) and isinstance(entry, dict) and (not entry.get("expires") or entry["expires"] > now):
                self.values[key] = entry
        self._ensure_key()
        self._publish()

    async def configure(self):
        self._ensure_key()
        self._publish()

    def _ensure_key(self):
        """The two keys are made once and kept in the plugin's settings, where the owner can read or replace them.
        A key shorter than 16 characters is replaced: it would be too easy to guess."""
        changed = False
        for name in ("key", "read_key"):
            if len(str(self.config.get(name) or "")) < 16:
                self.config[name] = secrets.token_urlsafe(24)
                changed = True
        if self.config["key"] == self.config["read_key"]:
            self.config["read_key"] = secrets.token_urlsafe(24)
            changed = True
        if changed:
            write_json(DATA / "plugins" / f"{self.id}.json", self.config)

    async def poll(self):
        now = time.time()
        gone = [k for k, v in self.values.items() if v.get("expires") and v["expires"] <= now]
        if gone:
            for key in gone:
                self.values.pop(key, None)
            await self._save()
            return self._state()
        return None

    def _state(self):
        return {key: {k: v for k, v in entry.items() if k != "expires"} for key, entry in self.values.items()}

    def _publish(self):
        self.publish(self._state())

    async def _save(self):
        await self.storage.set("values", self.values)

    # Used by apps/server/dashhub/routes/push.py.

    def webhook_key(self):
        return self.config.get("key") or ""

    def read_key(self):
        return self.config.get("read_key") or ""

    def runnable(self, sequence):
        allowed = set(self.config.get("sequences") or [])
        for seq in self.host.deck.get("sequences", []) or []:
            if seq.get("id") in allowed and sequence in (seq.get("id"), seq.get("name")):
                return seq["id"]
        return None

    def note_call(self, method, path, sender, status, error=""):
        """The last calls received, for the owner's editor only. No header and no query string is kept, so no key either."""
        if not hasattr(self, "calls"):
            self.calls = deque(maxlen=CALLS)
        self.calls.append({"at": time.time(), "method": method, "path": str(path)[:200], "from": str(sender or "")[:64],
                           "status": int(status), "error": str(error or "").strip()[:200]})

    def accepts_lan(self):
        return bool(self.config.get("lan")) and bool(self.webhook_key())

    def _check(self, key, adding=0):
        if not KEY.fullmatch(key or ""):
            raise ValueError(self.t("push.bad_key"))
        if key not in self.values and len(self.values) + adding >= MAX_KEYS:
            raise ValueError(self.t("push.too_many_keys", max=MAX_KEYS))

    def _entry(self, key, body, ttl=None):
        """The stored entry for a pushed body. {"add": n} adds to the current number; numbers keep a short series."""
        previous = self.values.get(key) or {}
        add = body.get("add") if isinstance(body, dict) else None
        if add is not None:
            step = _number(add) if not isinstance(add, (int, float)) or isinstance(add, bool) else add
            if step is None:
                raise ValueError(self.t("push.bad_number"))
            base = previous.get("value")
            base = base if isinstance(base, (int, float)) and not isinstance(base, bool) else 0
            total = base + step
            body = {**{k: v for k, v in body.items() if k != "add"}, "value": round(total, 6) if isinstance(total, float) else total}
        entry = normalize(body)
        ttl = _number(ttl) if ttl is not None else entry.get("ttl")
        entry.pop("ttl", None)
        value = entry.get("value")
        history = not (isinstance(body, dict) and body.get("history") is False)
        if history and isinstance(value, (int, float)) and not isinstance(value, bool):
            entry["series"] = ([v for v in previous.get("series") or [] if isinstance(v, (int, float))] + [value])[-SERIES:]
        now = time.time()
        entry["at"] = now
        if ttl and ttl > 0:
            entry["expires"] = now + min(float(ttl), 365 * 86400)
        return entry

    async def put(self, key, body, ttl=None):
        self._check(key)
        entry = self._entry(key, body, ttl)
        self.values[key] = entry
        await self._save()
        self._publish()
        return {k: v for k, v in entry.items() if k != "expires"}

    async def put_many(self, bodies, ttl=None):
        """Several values in one request, as {key: body}. Nothing is kept if one key or body is refused."""
        if not isinstance(bodies, dict) or not bodies:
            raise ValueError(self.t("push.bad_batch"))
        if len(bodies) > MAX_BATCH:
            raise ValueError(self.t("push.batch_too_big", max=MAX_BATCH))
        new = [k for k in bodies if k not in self.values]
        for key in bodies:
            self._check(str(key), adding=len(new) - 1 if key in new else 0)
        entries = {key: self._entry(key, body, ttl) for key, body in bodies.items()}
        self.values.update(entries)
        await self._save()
        self._publish()
        return {key: {k: v for k, v in e.items() if k != "expires"} for key, e in entries.items()}

    async def remove(self, key):
        if self.values.pop(key, None) is None:
            return False
        await self._save()
        self._publish()
        return True

    def listing(self):
        return self._state()

    def notify_from(self, body):
        if not isinstance(body, dict):
            body = {"title": str(body)[:120]}
        title = _text(body.get("title"), 120) or self.t("push.name")
        text = _text(body.get("text") or body.get("body"), MAX_TEXT) or ""
        level = body.get("level") if body.get("level") in LEVELS else None
        page = _text(body.get("page"), 64) or None
        sound = body.get("sound")
        kind = "error" if level == "error" else ("attention" if level == "warn" else None)
        silent = sound is False or (sound is None and not self.config.get("notify_sound", True))
        self.notify(str(title), str(text), app=_text(body.get("app"), 60) or None, sticky=bool(body.get("sticky")), page=page,
                    kind=None if silent else kind)
        return {"ok": True}

    def stream_deck(self, w, wide, high):
        key = str(w.get("key") or "").strip()
        v = (self.host.state.get("push") or {}).get(key) if key else None
        if not v:
            return keyart.away("send")
        keys, style, title = wide * high, w.get("style") or "value", w.get("caption") or v.get("title") or key

        def shown(value, unit=""):
            if isinstance(value, bool):
                return self.t("push.on" if value else "push.off")
            return keyart.fmt(value, unit=unit) if isinstance(value, (int, float)) else "" if value is None else str(value)

        def red(level):
            return keyart.ALERT if level in ("warn", "error") else None

        sub = [{"t": "words", "text": v["sub"], "off": True}] if v.get("sub") and keys > 1 else []
        if style == "list" and isinstance(v.get("items"), list):
            return {"faces": [keyart.big(shown(i["value"]), i.get("label") or "", fill=red(i.get("level"))) if i.get("value") is not None
                              else {"t": "words", "text": i.get("label") or "", "fill": red(i.get("level"))} for i in v["items"][:keys]]}
        text, icon, ratio = shown(v.get("value"), v.get("unit") or ""), v.get("icon") if v.get("icon") in keyart.icons() else None, v.get("progress")
        if style == "gauge" and ratio is not None:
            return {"faces": [{"t": "ring", "ratio": keyart.part(ratio), "text": text, "foot": title, "alert": bool(red(v.get("level")))}] + sub}
        head = (keyart.big(text, title, icon=icon) if len(text) <= 9 else {"t": "words", "text": text, "top": title, "icon": icon}) | {"fill": red(v.get("level"))}
        series = [n for n in v.get("series") or [] if isinstance(n, (int, float))]
        if style == "chart" and len(series) > 1:
            plot = {"t": "plot", "series": [[n - min(series) for n in series]]}
            return {"faces": [{**head, "mini": plot}]} if keys == 1 else {"faces": [head], "body": plot}
        if ratio is not None and head["t"] == "big":
            head["bar"] = keyart.part(ratio)
        return {"faces": [head] + sub}

    @action("set", "push.set_a_value", icon="send", fields=[
        field("key", "push.key", kind="remote", url="/p/push/keys", custom=True),
        field("value", "push.value"),
    ])
    async def set_value(self, key="", value=""):
        await self.put(str(key), str(value))

    @action("clear", "push.clear_a_value", icon="x", fields=[
        field("key", "push.key", kind="remote", url="/p/push/keys", custom=True),
    ])
    async def clear(self, key=""):
        await self.remove(str(key))

    def routes(self):
        return [("GET", "keys", self._keys)]

    async def _keys(self, req):
        from aiohttp import web

        return web.json_response([{"value": k, "label": k} for k in sorted(self.values)])

    def status(self):
        if self.error:
            return self.t("push.error", error=self.error)
        return None

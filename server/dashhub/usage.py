import asyncio
import json
import re
import time

from . import tiles
from .paths import PLUGINS

WORD = re.compile(r"[A-Za-z_]\w*")
DEBOUNCE = 0.3
HOLD = 30
IMPLICIT = {"rings": ("system", "battery")}
EDITORS = ("/edit", "/setup")


def bundled(plugin):
    return plugin.builtin or plugin.folder.parent == PLUGINS


class Usage:
    def __init__(self, host):
        self.host = host
        self.words = self.types = self.used = self.automated = self.sensor_defaults = frozenset()
        self.everything = True
        self.holds = {}
        self.timer = None

    def changed(self):
        if self.timer is None:
            try:
                self.timer = asyncio.get_running_loop().call_later(DEBOUNCE, self.refresh)
            except RuntimeError:
                self.refresh()

    def refresh(self):
        self.timer = None
        cfg, plugins = self.host.deck, self.host.plugins
        mirror = getattr(self.host, "mirror", None)
        theirs = mirror.server_deck if mirror and mirror.server_deck and any(mirror.client.config["permissions"].get(r) for r in ("status", "extensions")) else {"pages": []}
        enabled = [p for p in plugins.values() if self.host.enabled(p)]
        watched = [list(getattr(p, "watching", tuple)()) for p in enabled if p.wanted()]
        self.words = frozenset(WORD.findall(json.dumps([cfg, theirs, watched], ensure_ascii=False)))
        autos = [a for a in cfg.get("automations") or [] if isinstance(a, dict) and a.get("enabled", True)]
        self.automated = frozenset(WORD.findall(json.dumps(autos, ensure_ascii=False)))
        widgets = [w for c in (cfg, theirs) for w in tiles.every(c) if isinstance(w.get("type"), str)]
        self.types = frozenset(w["type"] for w in widgets)
        self.sensor_defaults = frozenset((w.get("sensor") or "cpu") for w in widgets if w["type"] == "sensors.reading"
                                         and (w.get("sensor") or "cpu") in ("cpu", "gpu", "fan"))
        prefixes = {w.partition("_")[0] for w in self.words} | self.words
        used = {p.id for p in plugins.values() if p.id in prefixes}
        for kind in self.types:
            used.update(IMPLICIT.get(kind, ()))
        if cfg.get("profiles") or theirs.get("profiles"):
            used.add("system")
        used.update(p.id for p in enabled if p.wanted())
        every = any(p.reads is None and not bundled(p) or "*" in (p.reads or ()) for p in enabled) or any(
            t.partition(".")[0] in plugins and not bundled(plugins[t.partition(".")[0]]) for t in self.types if "." in t)
        while True:
            reached = {r for p in enabled if not p.on_demand or p.id in used for r in (p.reads or ())}
            if reached <= used:
                break
            used |= reached
        was, before = self.everything, self.used
        self.used, self.everything = frozenset(used), every
        for pid in self.used - before:
            self.host.kick(pid)
        if every and not was:
            self.host.kick()
        resync = getattr(self.host, "resync", None)
        if resync:
            resync()

    def places(self, pid):
        def uses(node):
            words = WORD.findall(json.dumps(node, ensure_ascii=False))
            return any(w == pid or w.partition("_")[0] == pid for w in words)
        cfg = self.host.deck
        return {"tiles": sum(uses(w) for page in cfg.get("pages") or [] for w in page.get("widgets") or []),
                "automations": sum(uses(a) for a in cfg.get("automations") or []),
                "sequences": sum(uses(s) for s in cfg.get("sequences") or [])}

    def editing(self):
        return any(getattr(queue, "editing", False) for queue in self.host.clients)

    def wants(self, plugin):
        return (not plugin.on_demand or self.everything or plugin.id in self.used
                or self.holds.get(plugin.id, 0) > time.monotonic() or self.editing())

    def reads(self, pid, *keys, strict=False):
        listed = bool(self.words.intersection(keys))
        if strict:
            return self.everything or listed
        return (self.everything or self.editing() or listed or any(t.startswith(pid + ".") for t in self.types)
                or any(pid in IMPLICIT.get(t, ()) for t in self.types))

    def touch(self, pid):
        plugin = self.host.plugins.get(pid)
        if plugin and plugin.on_demand:
            fresh = not self.wants(plugin)
            self.holds[pid] = time.monotonic() + HOLD
            if fresh:
                self.host.kick(pid)

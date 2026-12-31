"""What the pages, the automations and the open screens use, so that an extension nobody uses does not poll."""
import asyncio
import json
import re
import time

from ..dashboard import deck, tiles
from . import reads
from ..core.paths import PLUGINS

WORD = re.compile(r"[A-Za-z_]\w*")
TEMPLATE = re.compile(r"\{([\w.|]+)")
OPEN_APP = re.compile(r'"system\.open\.([^"]+)"')
DEBOUNCE = 0.3
HOLD = 30
IMPLICIT = {"rings": ("system", "battery")}
EDITORS = ("/edit", "/setup")
ACTION = re.compile(r'"do": "[^"]*"')


def bundled(plugin):
    return plugin.builtin or plugin.folder.parent == PLUGINS


def paths(node):
    """The state paths of conditions, triggers and {templates}."""
    if isinstance(node, str):
        yield from TEMPLATE.findall(node)
    elif isinstance(node, dict):
        if isinstance(node.get("path"), str):
            yield node["path"]
        for value in node.values():
            yield from paths(value)
    elif isinstance(node, (list, tuple)):
        for value in node:
            yield from paths(value)


def owners(found):
    return {s for path in found for s in (path.partition(".")[0], path.partition(".")[0].partition("_")[0])}


def stamps(files):
    return {f: f.stat().st_mtime_ns if f.exists() else None for f in files}


class Usage:
    def __init__(self, host):
        self.host = host
        self.scans = {}
        self.words = self.types = self.used = self.unseen = self.asked = self.sensor_defaults = self.open_apps = self.kept = frozenset()
        self.everything = True
        self.holds = {}
        self.timer = None

    def changed(self):
        if self.timer is None:
            try:
                self.timer = asyncio.get_running_loop().call_later(DEBOUNCE, self.refresh)
            except RuntimeError:
                self.refresh()

    def alone(self, plugin):
        others = frozenset(self.host.plugins) - {plugin.id}
        try:
            top = {f for f in plugin.folder.iterdir() if f.suffix in reads.CODE}
            known, files, answer = self.scans.get(plugin.id, (None, set(), False))
            if known != (others, stamps(top | files)):
                code = reads.code_of(plugin.folder)
                files, answer = set(code), reads.only_itself(plugin.id, others, code)
                self.scans[plugin.id] = (others, stamps(top | files)), files, answer
        except (OSError, ValueError):
            return False
        return answer

    def refresh(self):
        self.timer = None
        cfg, plugins = self.host.deck, self.host.plugins
        if "desktop" in cfg and not (self.host.desktop and self.host.desktop.options["on"]):
            cfg = {k: v for k, v in cfg.items() if k != "desktop"}
        mirror = getattr(self.host, "mirror", None)
        theirs = mirror.server_deck if mirror and mirror.server_deck and any(mirror.client.config["permissions"].get(r) for r in ("status", "extensions")) else {"pages": []}
        enabled = [p for p in plugins.values() if self.host.enabled(p)]
        watched = [list(getattr(p, "watching", tuple)()) for p in enabled if p.wanted()]
        text = json.dumps([cfg, theirs, watched], ensure_ascii=False)
        self.words, self.open_apps = frozenset(WORD.findall(text)), frozenset(OPEN_APP.findall(text))
        self.asked = frozenset(w for words in (*watched, *(p.reads or () for p in enabled)) for w in words)
        autos = [a for a in cfg.get("automations") or [] if isinstance(a, dict) and a.get("enabled", True)]
        kept, self.kept = self.kept, self._kept(cfg, autos, [w for words in watched for w in words], enabled)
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
        owners = [plugins[t.partition(".")[0]] for t in self.types if "." in t and t.partition(".")[0] in plugins]
        every = any("*" in (p.reads or ()) for p in enabled) or any(
            not bundled(p) and not self.alone(p) for p in [*owners, *(p for p in enabled if p.reads is None)])
        while True:
            reached = {r for p in enabled if not p.on_demand or p.id in used for r in (p.reads or ())}
            if reached <= used:
                break
            used |= reached
        # What is read without a screen: conditions and texts of automations and sequences, API requests, values sent elsewhere, and what
        # the extensions that keep running read.
        unseen = {w.partition("_")[0] for w in WORD.findall(ACTION.sub("", json.dumps([autos, cfg.get("sequences"), cfg.get("apis"), watched], ensure_ascii=False)))}
        unseen.update(r for p in enabled if not getattr(p, "shown_only", False) and (not p.on_demand or p.id in used) for r in (p.reads or ()))
        if any(deck.profile_trigger(p) == "launch" for c in (cfg, theirs) for p in c.get("profiles") or []):
            unseen.add("system")
        self.unseen = frozenset(unseen | self.kept)
        was, before = self.everything, self.used
        self.used, self.everything = frozenset(used), every
        for pid in (self.used - before) | (self.kept - kept) & set(plugins):
            self.host.kick(pid)
        if every and not was:
            self.host.kick()
        resync = getattr(self.host, "resync", None)
        if resync:
            resync()

    @staticmethod
    def _kept(cfg, read, sent, enabled):
        """What is read even with no screen connected: by the automations that are on and the sequences they call, by the
        extensions that send values elsewhere, and by the extensions those need."""
        idle = [s for s in cfg.get("sequences") or [] if isinstance(s, dict) and s.get("id")]
        while True:
            text = json.dumps(read, ensure_ascii=False)
            called = [s for s in idle if json.dumps(s["id"], ensure_ascii=False) in text]
            if not called:
                break
            read, idle = read + called, [s for s in idle if s not in called]
        kept = owners([*paths(read), *sent])
        if "api" in kept:
            kept |= owners(paths(cfg.get("apis")))
        while more := {r for p in enabled if p.id in kept for r in (p.reads or ())} - kept:
            kept |= more
        return frozenset(kept)

    def draws(self, plugin):
        """A page, an automation or an extension in use names it, so a screen needs its code. One from the store that does
        not say it is `on_demand` may also act by itself."""
        return plugin.id in self.used or not (bundled(plugin) or plugin.on_demand)

    def places(self, pid):
        def uses(node):
            words = WORD.findall(json.dumps(node, ensure_ascii=False))
            return any(w == pid or w.partition("_")[0] == pid for w in words)
        cfg = self.host.deck
        return {"tiles": sum(uses(w) for page in tiles.pages(cfg) for w in page.get("widgets") or []),
                "automations": sum(uses(a) for a in cfg.get("automations") or []),
                "sequences": sum(uses(s) for s in cfg.get("sequences") or [])}

    def editing(self):
        return any(getattr(queue, "editing", False) for queue in self.host.clients)

    def waits(self, plugin):
        """Every page that is open is hidden, and nothing but a screen uses what this extension reads."""
        return (getattr(plugin, "shown_only", False) and not self.everything and plugin.id not in self.unseen and not plugin.wanted()
                and self.holds.get(plugin.id, 0) <= time.monotonic() and not self.host.seen())

    def needs(self, plugin):
        return (not plugin.on_demand or self.everything or plugin.id in self.used
                or self.holds.get(plugin.id, 0) > time.monotonic() or self.editing())

    def wants(self, plugin):
        return self.needs(plugin) and not self.waits(plugin)

    def whole(self, pid):
        # The editor, an AI agent, a linked machine and some extensions may read any value of an extension, the pages only those they name.
        host = self.host
        return bool(self.timer or self.everything or self.editing() or "mcp" in host.running or (host.hub.sockets if host.hub else host.me)
                    or any(w.startswith(pid) for w in self.asked))

    def shows(self, pid, *words):
        return self.whole(pid) or not self.types.isdisjoint(words) or not self.words.isdisjoint(words)

    def reads(self, pid, *keys, strict=False):
        listed = bool(self.words.intersection(keys))
        if strict:
            return self.everything or listed
        return (self.everything or self.editing() or listed or any(t.startswith(pid + ".") for t in self.types)
                or any(pid in IMPLICIT.get(t, ()) for t in self.types))

    def touch(self, pid):
        plugin = self.host.plugins.get(pid)
        if plugin and (plugin.on_demand or getattr(plugin, "shown_only", False)):
            fresh = not self.wants(plugin)
            self.holds[pid] = time.monotonic() + HOLD
            if fresh:
                self.host.kick(pid)

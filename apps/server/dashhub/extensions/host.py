"""The running centre of DashHub: the extensions, the state they publish, the actions people start, and what the screens receive."""
import asyncio
from collections import OrderedDict
import contextlib
import gc
import importlib.util
import inspect
import json
import math
import re
import sys
import time
import traceback
from contextvars import ContextVar
from pathlib import Path

import aiohttp

from ..platform import appearance
from ..dashboard import deck, tiles
from ..displays import devices, screens
from ..core import heaps, i18n
from . import market
from ..hosting import permissions
from ..media import photos, videos
from ..api import Plugin
from ..media.audio import AudioFeatures
from ..screen_vision.service import VisionService
from ..core.logic import OPS
from ..dashboard.profiles import ASK_FIRST
from ..hosting.relay import asset_folder
from .asleep import Asleep, asleep, can_sleep, unload
from .usage import HOLD, Usage
from ..core.paths import DATA, PLUGINS, USER_PLUGINS, bundled, raw_settings, read_json, save_disabled, write_json

# How deep the actions that run other actions are, and how many may still run: they stop a sequence that calls itself.
_depth = ContextVar("depth", default=0)
_budget = ContextVar("budget", default=None)
MAX_ACTIONS = 500
# A new screen, an edited deck or a request wakes an extension at once, so one nobody uses has little to look for by itself.
# Together they stay under 20 s, the silence that activity_native takes for a PC that slept.
IDLE_EVERY, HIDDEN_EVERY = 5, 12
PIN_TRIES, PIN_LOCK = 5, 60
PIN_ANSWERS = ("unset", "ask", "locked", "wrong")
CONFIRMS = {"actions": "confirm", "holdActions": "holdConfirm", "doubleActions": "doubleConfirm"}
GESTURE_KEYS = {"hold": "holdActions", "double": "doubleActions"}
VARS = DATA / "vars.json"
STATES = DATA / "states.json"

# Bundled extensions DashHub no longer ships. An update can leave their folder behind.
RETIRED = {"http", "steam"}
GAME_LAUNCHERS = ("epic", "gog", "xbox", "heroic", "lutris")


def gesture_key(widget, gesture):
    key = GESTURE_KEYS.get(gesture, "actions")
    return key if widget.get(key) else "actions"


def split_games(disabled, folder=None):
    """Before 0.4.4 the Steam extension held the whole game library. What it kept out stays out: every launcher when it
    was off, else those its `sources` setting left unticked. Its covers setting moves to the library. Runs once, a file
    of its own is the mark: games.json may be what a marketplace extension with that id left."""
    folder = folder or DATA / "plugins"
    mark = folder / "games-split.json"
    if mark.exists():
        return False
    old = _dict(read_json(folder / "steam.json", {}))
    sources = old.get("sources") if isinstance(old.get("sources"), list) else None
    off = {"games", *GAME_LAUNCHERS} if "steam" in disabled else {s for s in GAME_LAUNCHERS if sources is not None and s not in sources}
    if sources is not None and "shortcut" not in sources:
        write_json(folder / "steam.json", {**old, "shortcuts": False})
    cdn = old.get("cdn", _dict(read_json(folder / "games.json", {})).get("cdn"))
    write_json(folder / "games.json", {} if cdn is None else {"cdn": cdn})
    write_json(mark, True)
    disabled |= off
    return bool(off)


class Host:
    def __init__(self, settings):
        self.settings = settings
        self.data = DATA
        self.deck = deck.load()
        self.state = {"vars": _dict(read_json(VARS, {})), "states": _dict(read_json(STATES, {}))}
        self.clients = set()
        self.known = None
        self.plugins = {}
        self.extension_errors = {}
        self.swapped = {}  # when an extension was last replaced while running: its widget files get a new address
        self.actions = {}
        self.controls = {}
        self.tasks = {}
        self.running = set()
        self.syncing = asyncio.Lock()
        self.recheck = None
        self.state_observers = {}
        self.private_state_ids = set()
        self.kicks = {}
        self.disabled = set(settings.get("disabled", []))
        self.opted = set(settings.get("opted", []))
        self.notify_sink = None
        self.managed = False
        self.desktop = None  # the widgets on this computer's desktop, only when the desktop app runs this server
        self.http = None
        self.taps = OrderedDict()
        self.chimes = set()
        self.audio = AudioFeatures(self._audio_track)
        self.vision = VisionService()
        self.usage = Usage(self)
        self.sleeping = frozenset()
        self.mirror = None  # on a PC linked to a server: the server's pages on this PC's screens
        self.hub = None  # on a DashHub server: its linked PCs
        self.phones = None  # what the paired phones do with their own hardware
        self.dictation = None  # speech to text, once the assistant is there
        self.pin_fails = 0
        self.pin_locked = 0

    def _audio_track(self):
        media = self.state.get("media") or {}
        return f"{media.get('title') or ''}|{media.get('artist') or ''}", bool(media.get("has") and media.get("playing"))

    def discover(self):
        from ..builtin import BUILTIN, SESSION_ONLY
        from ..core.paths import SERVER

        if split_games(self.disabled):
            save_disabled(self.disabled, self.opted)
        for cls in BUILTIN:
            self._add(cls, None)
        folders = [f for root in (PLUGINS, USER_PLUGINS) if root.exists() for f in sorted(root.iterdir()) if not (root == PLUGINS and f.name in RETIRED)]
        if sys.platform == "win32":
            from ..platform.windows import winrt

            winrt.trim(USER_PLUGINS)
        for folder in folders:
            file = folder / "plugin.py"
            if folder.parent == PLUGINS and (SERVER and folder.name in SESSION_ONLY or
                                               folder.name == "hwinfo" and sys.platform != "win32"):
                continue
            if folder.name.startswith(("_", ".")) or not file.exists() or any(p.folder and p.folder.name == folder.name for p in self.plugins.values()):
                continue
            if folder.parent == USER_PLUGINS and bundled(folder.name).exists():
                print(f"Extension {folder.name} skipped: DashHub now ships its own. {folder} can be deleted.", flush=True)
                continue
            # Only what this extension brings is searched for what to free, so putting it to sleep costs next to nothing.
            gc.freeze()
            self._load(folder)
            if folder.parent == PLUGINS:
                self._put_to_sleep(folder)
        gc.unfreeze()

    def _put_to_sleep(self, folder):
        if (found := [p for p in self.plugins.values() if p.folder == folder]) and all(map(can_sleep, found)):
            self.plugins.update({p.id: asleep(p) for p in found})
            unload(folder)
            found.clear()
            gc.collect()

    def awake(self, plugin):
        """The extension with its code, in the same place of the list."""
        if isinstance(self.plugins[plugin.id], Asleep) and (error := self._load(plugin.folder)):
            raise error
        return self.plugins[plugin.id]

    def _load(self, folder):
        name = f"dashhub_ext_{folder.name}"
        try:
            spec = importlib.util.spec_from_file_location(name, folder / "plugin.py", submodule_search_locations=[str(folder)])
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            classes = [cls for cls in vars(module).values()
                       if isinstance(cls, type) and issubclass(cls, Plugin) and cls.__module__ == name]
            if folder.parent == USER_PLUGINS:
                classes = [cls for cls in classes if cls.id == folder.name]
                if len(classes) != 1 or folder.name in self.plugins:
                    raise ValueError(f"Expected one extension with ID {folder.name}")
            for cls in classes:
                self._add(cls, folder)
        except Exception as e:
            sys.modules.pop(name, None)
            if folder.parent == USER_PLUGINS:
                self.extension_errors[folder.name] = str(e) or type(e).__name__
            print(f"Extension {folder.name} failed to load:\n{traceback.format_exc()}", flush=True)
            return e

    async def swap_extension(self, plugin_id, write):
        """Stops an installed extension, lets `write` change its files and runs what is there then, without restarting DashHub.
        When `write` fails, the files it left run again. False when the new code only loads after a restart, or not at all."""
        folder = USER_PLUGINS / plugin_id
        if plugin_id in self.running:
            await self._stop(self.plugins[plugin_id])
        try:
            await write()
        finally:
            self.plugins.pop(plugin_id, None)
            self.extension_errors.pop(plugin_id, None)
            self.kicks.pop(plugin_id, None)
            self.private_state_ids.discard(plugin_id)
            if folder.is_dir():
                await self._reload(folder)
            self.usage.changed()
            self.wake_automations()
            self.publish("manifest", {})
        return plugin_id in self.plugins

    async def _reload(self, folder):
        if sys.platform == "win32":
            from ..platform.windows import winrt

            if await asyncio.to_thread(winrt.trimmed_for, folder):
                self.extension_errors[folder.name] = "Restart DashHub to load this extension"
                return
        for name, module in list(sys.modules.items()):
            file = getattr(module, "__file__", None)
            if name.partition(".")[0] == f"dashhub_ext_{folder.name}" or isinstance(file, str) and Path(file).is_relative_to(folder):
                del sys.modules[name]
        importlib.invalidate_caches()
        i18n.forget(folder / "locales")
        self.swapped[folder.name] = time.time_ns() // 1_000_000
        self._load(folder)
        plugin = self.plugins.get(folder.name)
        if plugin and self.enabled(plugin) and not self.on_call(plugin):
            await self._start(plugin)

    def _asset(self, pid, folder, file):
        if not (folder / file).exists():
            return None
        # A page keeps a script it imported for as long as its address stays the same.
        return f"/ext/{pid}/{file}" + (f"?v={self.swapped[pid]}" if pid in self.swapped else "")

    def _add(self, cls, folder):
        slept = self.plugins.get(cls.id)
        plugin = slept.wake(cls) if isinstance(slept, Asleep) else cls(self, folder)
        plugin.builtin = folder is None
        plugin.config = {f["key"]: f.get("default") for f in plugin.settings}
        stored = read_json(DATA / "plugins" / f"{cls.id}.json", {})
        if [k for k in cls.retired if stored.pop(k, None) is not None]:
            write_json(DATA / "plugins" / f"{cls.id}.json", stored)
        plugin.config.update(stored)
        self.plugins[cls.id] = plugin
        if plugin.private_state:
            self.private_state_ids.add(cls.id)

    def enabled(self, plugin):
        if plugin.opt_in:
            return plugin.id in self.opted
        return plugin.id not in self.disabled

    def working(self, plugin_id):
        plugin = self.plugins.get(plugin_id)
        return bool(plugin and self.enabled(plugin) and plugin.id in self.tasks and plugin.error is None and plugin.id in self.state)

    async def start(self):
        self.http = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8))
        self.discover()
        self.usage.refresh()
        self.chores = [asyncio.create_task(self._follow_appearance()), asyncio.create_task(heaps.keep_low())]
        for plugin in self.plugins.values():
            if self.enabled(plugin) and not self.on_call(plugin):
                await self._start(plugin)
        # App profiles and Activity follow the active window even when the Hardware readings are off.
        if system := self.plugins.get("system"):
            system.follow()
        await self.sync_running()

    async def stop(self):
        for chore in self.chores:
            chore.cancel()
        for plugin in list(self.plugins.values()):
            await self._stop(plugin)
        await self.vision.close()
        await self.http.close()

    def on_call(self, plugin):
        """On a server, a network extension runs only while its pages use it or someone just asked for it. One that works
        with no screen at all (`always`: webhooks, reminders, alerts) runs as usual."""
        return bool(self.hub) and not plugin.builtin and plugin.scope == "network" and not plugin.always

    def asleep(self):
        """The extensions that are on for the user but used nowhere: a screen does not load their code. Those of one folder share it."""
        if self.mirror and self.mirror.on:
            return frozenset()
        awake = {p.folder for p in self.plugins.values() if self.usage.draws(p)}
        return frozenset(p.id for p in self.plugins.values() if p.folder and p.folder not in awake)

    def resync(self):
        before, self.sleeping = self.sleeping, self.asleep()
        if before - self.sleeping:
            self.publish("manifest", {})
        if not self.hub:
            return
        try:
            asyncio.get_running_loop().create_task(self.sync_running())
            self.hub.tell_watched()
        except RuntimeError:
            pass

    async def sync_running(self):
        """Start the network extensions a server's pages came to use, stop those nobody used for a while. The first use
        turns an opt-in one on, unless an admin turned it off or a linked PC already serves it to these pages."""
        if not self.hub:
            return
        async with self.syncing:
            now, changed, later = time.monotonic(), False, False
            offered = self.hub.offers()
            for plugin in list(self.plugins.values()):
                if not self.on_call(plugin):
                    continue
                held = self.usage.holds.get(plugin.id, 0) > now
                wanted = plugin.id in self.usage.used or held
                if wanted and plugin.opt_in and plugin.id not in self.opted | self.disabled and plugin.id not in offered:
                    self.opted.add(plugin.id)
                    save_disabled(self.disabled, self.opted)
                if wanted and self.enabled(plugin) and plugin.id not in self.running:
                    await self._start(plugin)
                    changed = True
                elif not wanted and plugin.id in self.running and not self.usage.editing():
                    await self._stop(plugin)
                    changed = True
                later = later or held or (plugin.id in self.running and not wanted)
            if self.recheck:
                self.recheck.cancel()
            # Holds end and editors close without telling anyone: look again once a hold has passed.
            self.recheck = asyncio.get_running_loop().call_later(HOLD, self.resync) if later else None
            if changed:
                self.publish("manifest", {})

    async def wake(self, pid):
        plugin = self.plugins.get(pid)
        if not plugin or not self.on_call(plugin) or plugin.id in self.running or not self.enabled(plugin):
            return False
        self.usage.holds[pid] = time.monotonic() + HOLD
        await self.sync_running()
        return plugin.id in self.running

    async def _start(self, plugin):
        plugin.error = None
        self.running.add(plugin.id)
        try:
            plugin = self.awake(plugin)
            await plugin.start()
            # start() may have added actions to its class.
            vars(plugin).pop("_marked", None)
        except Exception as e:
            plugin.error = str(e) or type(e).__name__
            print(f"{plugin.id}: failed to start:\n{traceback.format_exc()}", flush=True)
            return
        for kind, registry in (("action", self.actions), ("control", self.controls)):
            for key, (meta, fn) in plugin.declared(kind).items():
                registry[f"{plugin.id}.{key}"] = (meta, fn)
        if plugin.interval:
            self.kicks[plugin.id] = asyncio.Event()
            self.tasks[plugin.id] = asyncio.create_task(self._poll(plugin))

    async def _follow_appearance(self):
        while True:
            try:
                # The D-Bus library takes 1 MB, and on a server nothing else needs it.
                portal = None if self.settings.get("_server") else await appearance.from_portal()
                self.set_state("appearance", await asyncio.to_thread(appearance.read, portal))
            except Exception as e:
                print(f"appearance: {e!r}", flush=True)
            await asyncio.sleep(10)

    async def _stop(self, plugin):
        self.running.discard(plugin.id)
        task = self.tasks.pop(plugin.id, None)
        if task:
            task.cancel()
        for registry in (self.actions, self.controls):
            for key in [k for k in registry if k.startswith(plugin.id + ".")]:
                del registry[key]
        try:
            await plugin.stop()
        except Exception:
            pass
        for key in [k for k in self.state if k == plugin.id or k.startswith(plugin.id + "_")]:
            del self.state[key]
            self._state_observed(key, None)
            self._publish_state(key, None)

    def watched(self):
        return any(not getattr(c, "idle", False) for c in self.clients)

    def seen(self):
        return any(not getattr(c, "idle", False) and not getattr(c, "hidden", False) for c in self.clients)

    def screens_open(self):
        """The screens that show pages now. An open editor and the widgets of the desktop are none."""
        return [q for q in self.clients if getattr(q, "screen", None)]

    def order(self, item, screens=None):
        """Asks these open screens, or all of them, for a page or a profile. Returns the ones that were asked."""
        if screens and self.known:
            listed = {c["ip"] for c in (*self.settings["clients"], *self.settings["casts"]) if isinstance(c, dict) and c.get("ip")}
            screens = {self.known.address(s, listed) for s in screens}
        # A Stream Deck has pages of its own and no profile.
        reached = [q for q in self.screens_open() if (screens is None or q.screen in screens) and (q.screen != "streamdeck" or item["do"] == "flow.page")]
        for queue in reached:
            queue.put_nowait(("client", [item]))
        return reached

    def page_hidden(self, tab, ip, hidden, locked=False):
        for queue in self.clients:
            if not tab or getattr(queue, "tab", None) != tab or queue.ip != ip:
                continue
            queue.locked = locked
            if queue.hidden != hidden:
                queue.hidden = hidden
                if not hidden:
                    self.kick()
                    self.plugins["system"].focus_wake.set()

    async def _poll(self, plugin):
        kick = self.kicks[plugin.id]
        task = asyncio.current_task()
        polled = float("-inf")
        while True:
            due = (plugin.always or self.watched() or plugin.id in self.usage.kept) and self.usage.needs(plugin) and (
                time.monotonic() - polled >= HIDDEN_EVERY or not self.usage.waits(plugin))
            if due:
                polled = time.monotonic()
                try:
                    state = await plugin.poll()
                    if task.cancelling():
                        return
                    plugin.error = None
                    if state is not None:
                        self.set_state(plugin.id, state)
                except Exception as e:
                    if plugin.error is None:
                        print(f"{plugin.id}: {e!r}", flush=True)
                    plugin.error = str(e) or type(e).__name__
            if task.cancelling():
                return
            try:
                interval = plugin.interval if plugin.id == "system" else deck.poll_every(self.deck, plugin.interval)
                async with asyncio.timeout(interval if due else max(interval, IDLE_EVERY)):
                    await kick.wait()
            except asyncio.TimeoutError:
                pass
            kick.clear()

    def kick(self, plugin_id=None):
        for pid, event in self.kicks.items():
            if plugin_id in (None, pid):
                event.set()

    def enable_on_start(self, plugin_id):
        self.opted.add(plugin_id)
        self.disabled.discard(plugin_id)
        save_disabled(self.disabled, self.opted)

    def off_on_start(self, plugin_id):
        self.opted.discard(plugin_id)
        self.disabled.add(plugin_id)
        save_disabled(self.disabled, self.opted)

    async def remove_extension(self, plugin_id):
        plugin = self.plugins.pop(plugin_id, None)
        if plugin and self.enabled(plugin):
            await self._stop(plugin)
        self.kicks.pop(plugin_id, None)
        self.usage.changed()
        self.extension_errors.pop(plugin_id, None)
        self.set_state("extension_updates", [u for u in self.state.get("extension_updates") or [] if u["slug"] != plugin_id])
        self.wake_automations()
        self.publish("manifest", {})

    async def set_enabled(self, plugin_id, on):
        plugin = self.plugins[plugin_id]
        if plugin.id.startswith("pc-") or on == self.enabled(plugin):
            return
        # Off is written in both sets: on a server, a first use must not turn back on what an admin turned off.
        if on:
            if plugin.opt_in:
                self.opted.add(plugin_id)
            self.disabled.discard(plugin_id)
        else:
            self.opted.discard(plugin_id)
            self.disabled.add(plugin_id)
        save_disabled(self.disabled, self.opted)
        if not on and plugin.id in self.running:
            await self._stop(plugin)
        elif on and self.on_call(plugin):
            # It starts with its first use, but its status counts from now. If its code does not load, that start says why.
            with contextlib.suppress(Exception):
                self.awake(plugin)
        elif on:
            await self._start(plugin)
        self.usage.changed()
        self.wake_automations()
        self.publish("manifest", {})

    async def set_config(self, plugin_id, values):
        plugin = self.plugins[plugin_id]
        for f in plugin.settings:
            key = f["key"]
            if key in values and not (f["kind"] == "secret" and values[key] == ""):
                plugin.config[key] = values[key]
        write_json(DATA / "plugins" / f"{plugin_id}.json", plugin.config)
        if self.enabled(plugin) and not await self.wake(plugin_id):
            await plugin.configure()
            self.usage.changed()
            self.kick(plugin_id)
        self.wake_automations()
        self.publish("manifest", {})

    @staticmethod
    def _presets(plugin):
        out = []
        for key, (meta, _) in plugin.declared("action").items():
            if meta.get("short"):
                defaults = {f["key"]: f["default"] for f in meta["fields"] if "default" in f}
                icon = meta.get("icon") or plugin.icon
                widget = {"type": "button", "w": 2, "h": 2, "label": meta["short"], "icon": icon,
                          "actions": [{"do": f"{plugin.id}.{key}", **defaults}]}
                if meta.get("iconOn"):
                    widget["iconOn"] = meta["iconOn"]
                out.append({"label": meta["short"], "icon": icon, "kind": "button", "keywords": meta.get("keywords") or [], "widget": widget,
                            **({"section": meta["section"]} if meta.get("section") else {})})
        out += [dict(p) for p in plugin.presets]
        for p in out:
            if any(a.get("do") in ASK_FIRST for a in p["widget"].get("actions") or []):
                p["widget"] = {"confirm": "tap", **p["widget"]}
        return out

    @staticmethod
    def _meta(meta, folder):
        out = {**meta, "label": i18n.t(meta["label"], folder), "fields": [i18n.translate_field(f, folder) for f in meta["fields"]]}
        if meta.get("short"):
            out["short"] = i18n.t(meta["short"], folder)
        if meta.get("section"):
            out["section"] = i18n.t(meta["section"], folder)
        return out

    def _status(self, p):
        # One extension's faulty status must not take the manifest of every screen down with it.
        try:
            s = p.status() if self.enabled(p) else None
        except Exception as e:
            # An asleep on-demand extension never ran start(), so its status may read attributes it does not have yet.
            s = ("error", str(e) or type(e).__name__) if p.id in self.running else None
        level, text, field = (*s, None, None, None)[:3] if isinstance(s, (tuple, list)) else (None, s, None)
        text = text if isinstance(text, str) and text else None
        return {"status": text, "status_level": level if text and level in ("ok", "warn", "error") else None,
                "status_field": field if text and isinstance(field, str) else None}

    def relayed(self):
        offers = getattr(self.hub, "offers", None)
        return dict(offers()) if offers else {}

    def offered(self):
        if self.hub:
            return {pid: o["machines"] for pid, o in self.relayed().items()}
        return dict(self.mirror.offers) if self.mirror and self.mirror.on else {}

    def bound(self):
        return permissions.MACHINE_PLUGINS | set(self.offered())

    def relay_target(self, pid, target, pinned):
        """(machine, asked, relayed) for a tile aimed at `target`: the machine that runs a relayed
        extension, None when none does, and the target the pages name ("" for Auto). `pinned` is the machine the tile or
        its page names, "" for Auto: Auto wins when its machine offers the extension, else falls to the one that does. A machine's own extension (media, steam) aimed at a PC that
        doesn't offer it stays there: that PC's catalogue and status answer."""
        here, plugin, machines = target == self.me, self.plugins.get(pid), self.offered().get(pid)
        if machines is None or (here and plugin and self.enabled(plugin)) or not (here or target in machines or pid not in permissions.MACHINE_PLUGINS):
            return target, target, False
        asked = target if target in machines or pinned else ""
        if self.hub:
            return self.hub.machine_for(pid, asked), asked, True
        return (asked if asked in machines else machines[0] if not asked and len(machines) == 1 else None), asked, True

    def relay_folder(self, pid, offer):
        """The server's own copy of a relayed extension, where its widget code comes from. Never the PC's."""
        own = self.plugins.get(pid)
        return own.folder if own else asset_folder(pid, (offer.get("meta") or {}).get("version"))

    def _relayed_entry(self, pid, offer, admin, served=None):
        meta, folder = offer.get("meta") or {}, self.relay_folder(pid, offer)
        loc = folder / "locales" if folder and _first(served, folder) else None
        widgets = [{"fields": [], **w} for w in meta.get("widgets") or []]
        presets = list(meta.get("presets") or [])
        entry = {"id": pid, "name": meta.get("name") or pid, "icon": meta.get("icon") or "puzzle", "description": meta.get("description") or "",
                 "category": meta.get("category") or pid, "keywords": list(meta.get("keywords") or []), "builtin": False, "enabled": True, "relayed": True, "machines": offer["machines"],
                 "status": None, "status_level": None, "status_field": None, "version": meta.get("version"),
                 "actions": [], "controls": [], "widgets": widgets, "presets": presets,
                 "strings": i18n.catalog(loc) if loc else {}, "credits": [], "setup_help": None,
                 "script": self._asset(pid, folder, "widget.js") if loc else None,
                 "style": self._asset(pid, folder, "widget.css") if loc else None,
                 "adds": {"widgets": len(widgets), "presets": len(presets), "actions": 0, "controls": 0}}
        if not folder:
            entry["needs_install"] = "update" if (USER_PLUGINS / pid).is_dir() else "install"
        if admin:
            entry.update(removable=False, settings=[], config={}, secrets_set=[], missing=list(meta.get("missing") or []))
        return entry

    def manifest(self, admin):
        out = []
        served, asleep = set(), self.asleep()
        mirror = self.mirror if self.mirror and self.mirror.on else None
        offers = self.relayed()
        for p in self.plugins.values():
            on = self.enabled(p) or bool(mirror and mirror.shows(p))
            offer = None if self.enabled(p) else offers.pop(p.id, None)
            shown = on or bool(offer)
            loc = i18n.folder_of(p)
            installed = p.folder is not None and p.folder.parent == USER_PLUGINS
            files = shown and p.folder and _first(served, p.folder)
            entry = {
                "id": p.id, "name": i18n.t(p.name, loc), "icon": p.icon, "description": i18n.t(p.description, loc),
                "category": p.category or p.id, "keywords": [i18n.t(k, loc) for k in p.keywords], "builtin": p.builtin, "system": p.builtin or p.system, "experimental": p.experimental, "enabled": on, "here": self.enabled(p), **self._status(p),
                "version": market.installed_tag(p.folder) if installed else None,
                "actions": [{**self._meta(m, loc), "id": f"{p.id}.{k}"} for k, (m, _) in p.declared("action").items()] if on else [],
                "controls": [{**self._meta(m, loc), "id": f"{p.id}.{k}"} for k, (m, _) in p.declared("control").items()] if on else [],
                "widgets": [{"fields": [], **i18n.translate_widget(w, loc)} for w in p.widgets] if shown or admin else [],
                "presets": [i18n.translate_widget(x, loc) for x in self._presets(p)] if shown or admin else [],
                "strings": i18n.catalog(loc) if files else {},
                "script": self._asset(p.id, p.folder, "widget.js") if files else None,
                "style": self._asset(p.id, p.folder, "widget.css") if files else None,
                "credits": [{"name": name, "url": url} for name, url in p.credits],
                "setup_help": i18n.t(p.setup_help, loc) if p.setup_help else None,
                "adds": {
                    "widgets": len(p.widgets),
                    "presets": sum(not x.get("hidden") for x in self._presets(p)),
                    "actions": sum(not m.get("hidden") for m, _ in p.declared("action").values()),
                    "controls": len(p.declared("control")),
                },
            }
            if files and p.id in asleep:
                entry["asleep"] = True
            if admin:
                fields = p.settings
                entry["removable"] = installed
                entry["settings"] = [i18n.translate_field(f, loc) for f in fields]
                entry["config"] = {f["key"]: ("" if f["kind"] == "secret" else p.config.get(f["key"])) for f in fields}
                entry["secrets_set"] = [f["key"] for f in fields if f["kind"] == "secret" and p.config.get(f["key"])]
                entry["missing"] = p.missing_settings()
            if offer:
                # Blocked on the server and run by a PC: its widgets draw from the server's copy, its data from the PC.
                entry.update(enabled=True, relayed=True, blocked=True, machines=offer["machines"])
            elif self.hub and on:
                entry["machines"] = ["server"]
            if self.hub and admin and self.on_call(p):
                entry.update(on_call=True, running=p.id in self.running, used=self.usage.places(p.id), turned_off=p.id in self.disabled)
            out.append(entry)
        out += [self._relayed_entry(pid, offer, admin, served) for pid, offer in sorted(offers.items())]
        if admin:
            for pid, error in self.extension_errors.items():
                out.append({"id": pid, "name": pid, "icon": "puzzle", "description": "", "category": pid,
                            "builtin": False, "enabled": False, "status": None, "load_error": error, "removable": True,
                            "actions": [], "controls": [], "widgets": [], "presets": [], "script": None, "style": None,
                            "adds": {"widgets": 0, "presets": 0, "actions": 0, "controls": 0}})
        shared = sorted(f"/ext/_shared/{f.name}" for f in i18n.SHARED.parent.glob("*") if f.suffix in (".js", ".css"))
        return {"plugins": out, "ops": OPS, "platform": sys.platform, "lang": i18n.current(), "languages": i18n.LANGUAGES, "keyboard": raw_settings()["keyboard"],
                "time_format": raw_settings()["time_format"],
                "strings": i18n.catalog(i18n.SHARED), "shared": shared}

    def visible(self, data, role, commands=True):
        """State as a screen may see it: view-only screens get what each plugin's redact() leaves,
        and a screen without commands also gets what hide_commands() leaves."""
        private = getattr(self, "private_state_ids", ())
        if role != "admin":
            data = screens.others(data)
        if role == "admin" or (role != "view" and commands
                               and not any(k.partition("_")[0] in private for k in data)):
            return data
        out = {}
        for key, value in data.items():
            plugin = self.plugins.get(key.split("_")[0])
            if key.partition("_")[0] in private:
                continue
            if plugin and value is not None:
                value = plugin.redact(key, value) if role == "view" else value
                value = value if commands else plugin.hide_commands(key, value)
            out[key] = value
        return out

    @staticmethod
    def notice(item, commands=True):
        """A banner as a screen may see it: a banner with a `safe` text shows it instead of its body to a screen without commands."""
        item = dict(item)
        safe = item.pop("safe", None)
        return {**item, "body": safe} if safe is not None and not commands else item

    def screen_addresses(self):
        casts = {c["ip"] for c in self.settings["casts"] if isinstance(c, dict) and c.get("ip")}
        return casts | {q.ip for q in self.clients if getattr(q, "ip", None)}

    def speaker_choices(self, addresses, label=None):
        names = {c["ip"]: c["name"] for c in (*self.settings["clients"], *self.settings["casts"]) if isinstance(c, dict) and c.get("ip") and c.get("name")}
        label = label or (lambda ip: f"{ip} ({names[ip]})" if ip in names else ip)
        out = [{"value": "screens", "label": i18n.t("core.every_screen"), "icon": "monitor"}]
        out += [{"value": f"screen:{ip}", "label": label(ip), "group": i18n.t("core.one_screen"), "icon": "tv"}
                for ip in sorted(set(addresses) - {"127.0.0.1", "::1"})]
        for plugin in self.plugins.values():
            if not self.enabled(plugin) or type(plugin).speakers is Plugin.speakers:
                continue
            group = i18n.t(plugin.name, i18n.folder_of(plugin))
            try:
                out += [{"icon": "speaker", **s, "value": f"{plugin.id}:{s['value']}", "group": group} for s in plugin.speakers()]
            except Exception as e:
                print(f"{plugin.id}.speakers() failed: {e!r}", flush=True)
        return out

    def publish(self, event, data, ips=None):
        if event == "sound" and ips and self.known:
            listed = {c["ip"] for c in (*self.settings["clients"], *self.settings["casts"]) if isinstance(c, dict) and c.get("ip")}
            ips = [self.known.address(ip, listed) for ip in ips]
        for queue in self.clients:
            if ips is None or getattr(queue, "ip", None) in ips:
                queue.put_nowait((event, data))

    def observe_state(self, key, callback):
        callbacks = self.state_observers.setdefault(key, set())
        callbacks.add(callback)

        def unsubscribe():
            callbacks.discard(callback)
            if not callbacks and self.state_observers.get(key) is callbacks:
                self.state_observers.pop(key, None)

        return unsubscribe

    def _state_observed(self, key, value):
        for callback in tuple(self.state_observers.get(key, ())):
            try:
                callback(value, time.time())
            except Exception:
                print(f"State observer failed: {key}", flush=True)

    def set_state(self, key, value):
        if self.state.get(key) != value:
            self.state[key] = value
            if key in self.state_observers:
                self._state_observed(key, value)
            self._publish_state(key, value)

    def _publish_state(self, key, value):
        local = {"127.0.0.1", "::1"} if key.partition("_")[0] in self.private_state_ids else None
        self.publish("state", {key: value}, ips=local)

    def set_var(self, name, value):
        self.set_state("vars", {**self.state["vars"], name: value})
        write_json(VARS, self.state["vars"])

    def advance(self, widget):
        states = dict(self.state["states"])
        states[widget["id"]] = (states.get(widget["id"], 0) + 1) % (len(widget.get("rules") or []) + 1)
        self.set_state("states", states)
        write_json(STATES, states)

    def tap(self, item, actions):
        # Screens send only the id, so a tap runs nothing but what the plugin attached.
        self.taps[str(item["id"])] = actions
        while len(self.taps) > 100:
            self.taps.popitem(last=False)
        item["tap"] = True

    def notify(self, app, title, body="", sticky=False, *, approval_id=None, until=None, open=None, page=None, actions=None, kind=None, safe=None, ips=None):
        now = time.time()
        item = {"id": f"x{now}", "app": app, "title": title, "body": body, "time": now, "sticky": sticky}
        if safe is not None:
            item["safe"] = safe
        if approval_id:
            item["approval_id"] = approval_id
        if until:
            item["until"] = until
        if open:
            item["open"] = open
        if page:
            item["page"] = page
        if actions:
            self.tap(item, actions)
        if self.notify_sink and ips is None:
            self.notify_sink(item)
        else:
            self.publish("notify", item, ips)
        self._chime(kind)

    def _chime(self, kind):
        sounds = self.deck.get("sounds") or {}
        sound = sounds.get(kind if kind in deck.SOUND_EVENTS else "notify") or sounds.get("notify")
        player = self.plugins.get("sound")
        if not sound or sound == "none" or (player and not self.enabled(player)):
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return

        async def play():
            out = await self.run([{"do": "sound.play", "speaker": sounds.get("where") or "screens", "sound": sound}])
            for error in out["errors"]:
                print(f"Notification sound: {error}", flush=True)

        task = loop.create_task(play())
        self.chimes.add(task)
        task.add_done_callback(self.chimes.discard)

    def deck_for(self, device):
        return self.mirror.deck if self.mirror and self.mirror.serves(device) else self.deck

    @property
    def me(self):
        """This machine as the pages name it: "server", "pc:<id>" on a linked PC, None on a PC alone."""
        return "server" if self.hub else self.mirror.me if self.mirror else None

    def pinned_of(self, widget, device):
        page = next((p for p in tiles.pages(self.deck_for(device)) if any(w.get("id") == widget.get("id") for w in tiles.of(p))), {})
        target = str(widget.get("machine") or page.get("machine") or "")
        return target if devices.MACHINE.fullmatch(target) else ""

    def auto_of(self, device, by=None):
        if devices.MACHINE.fullmatch(str(by or "")):
            return str(by)
        cid = self.hub.piloted(device) if self.hub else ""
        return f"pc:{cid}" if cid and cid != "server" else self.me

    def aimed(self, name):
        """Where an action or a control of a machine goes for the press being run: (its name there, "server" when the
        server runs it for this PC, or None here). None when it runs as usual. It never falls back to another machine."""
        target, pid = devices.aim.get(), str(name or "").partition(".")[0]
        if not target or pid not in self.bound():
            return None
        pinned = devices.pinned.get()
        if not (target := self.relay_target(pid, target, target if pinned is None else pinned)[0]):
            return None
        if target == self.me:
            return name, None
        named = name if target == "server" else f"pc-{target[3:]}.{name}"
        return named, None if self.hub else "server"

    def profiles(self):
        mine = ("", "any", self.me)
        theirs = self.mirror.server_deck if self.mirror and self.mirror.server_deck and self.mirror.client.config["permissions"].get("status") else {}
        return [p for cfg in (self.deck, theirs) for p in cfg.get("profiles") or [] if p.get("machine", "") in mine]

    def seen_by(self, widget, device):
        pinned = self.pinned_of(widget, device)
        target = pinned or self.auto_of(device)
        pid = str(widget.get("type") or "").partition(".")[0]
        target, asked, relayed = self.relay_target(pid, target, pinned)
        if relayed:
            return Aimed(self, target, pid, asked) if target != self.me else self
        return Aimed(self, target) if target and target != self.me else self

    def shortcuts(self):
        """The keyboard shortcuts of the extensions, as automations: Windows gives the keyboard to one listener per program."""
        out = []
        for p in self.plugins.values():
            if p.id not in self.running:
                continue
            try:
                out += [{"id": f"{p.id}.{do}", "name": i18n.t(p.name, i18n.folder_of(p)), "trigger": {"kind": "keys", "keys": keys},
                         "actions": [{"do": f"{p.id}.{do}"}]} for keys, do in p.shortcuts()]
            except Exception as e:
                print(f"{p.id}.shortcuts() failed: {e!r}", flush=True)
        return out

    def wake_automations(self):
        if automations := getattr(self, "automations", None):
            automations.wake.set()

    def set_deck(self, cfg):
        cfg = deck.clean(cfg)
        deck.save(cfg)
        self.deck = cfg
        if self.desktop:
            self.desktop.tidy()
            self.desktop.push()
        self.set_state("share_updates", market.share_updates(cfg, self.state.get("share_updates") or []))
        self.usage.changed()
        self.wake_automations()
        self.publish("deck", cfg)
        if self.mirror:
            self.mirror.apply()
        self.kick()
        photos.prune(force=True)
        videos.prune(force=True)

    async def run(self, actions, quiet=False):
        out = {"client": [], "errors": []}
        depth = _depth.get()
        if depth > 8:
            out["errors"].append(i18n.t("core.too_many_nested_actions"))
            return out
        token = _depth.set(depth + 1)
        budget = _budget.set([MAX_ACTIONS]) if depth == 0 else None
        try:
            for a in actions or []:
                if a.get("off"):
                    continue
                left = _budget.get()
                left[0] -= 1
                if left[0] < 0:
                    out["errors"].append(i18n.t("core.too_many_actions_at_once_max", max=MAX_ACTIONS))
                    break
                aimed = self.aimed(a.get("do"))
                if aimed:
                    a, where = {**a, "do": aimed[0]}, aimed[1]
                else:
                    where = self.mirror.route(a.get("do"), self.mirror.serves(devices.acting.get())) if self.mirror and self.mirror.on else None
                if where == "server":
                    result = await self.mirror.forward([a])
                    out["client"] += result["client"]
                    out["errors"] += result["errors"]
                    continue
                if where == "self":
                    a = {**a, "do": a["do"].partition(".")[2]}
                guard = devices.guard.get()
                if guard and (refusal := guard(a)):
                    out["errors"].append(refusal)
                    continue
                entry = self.actions.get(a.get("do"))
                if not entry and await self.wake(str(a.get("do") or "").partition(".")[0]):
                    entry = self.actions.get(a.get("do"))
                if not entry:
                    if aimed and self.hub:
                        who = ((self.hub.clients.get(a["do"][3:11]) or {}).get("name") or "PC" if a["do"].startswith("pc-")
                               else self.hub.app["settings"].get("server_name") or "DashHub Server")
                        out["errors"].append(i18n.t("core.pc_lacks_action", name=who))
                    else:
                        out["errors"].append(i18n.t("core.action_unavailable_action", action=a.get("do")))
                    continue
                meta, fn = entry
                self.usage.touch(a["do"].partition(".")[0])
                keys = [f["key"] for f in meta["fields"]] + meta.get("legacy", [])
                params = {k: a[k] for k in keys if k in a}
                try:
                    result = fn(**params)
                    if inspect.isawaitable(result):
                        result = await result
                    if isinstance(result, dict):
                        out["client"] += result.get("client", [])
                        out["errors"] += result.get("errors", [])
                except Exception as e:
                    if not isinstance(e, OSError):
                        expected = isinstance(e, (RuntimeError, ValueError))
                        print(f"Action {a['do']} failed: " + (f"{type(e).__name__}: {e}" if expected else traceback.format_exc()), flush=True)
                    plugin = self.plugins.get(a["do"].split(".")[0])
                    loc = i18n.folder_of(plugin)
                    out["errors"].append(i18n.t("core.action_failed", label=i18n.t(meta['label'], loc), error=plain(e, a['do'])))
        finally:
            _depth.reset(token)
            if budget is not None:
                _budget.reset(budget)
        if depth == 0:
            out["errors"] = list(dict.fromkeys(out["errors"]))
            # A loop runs many times a second: waking every extension after each round would keep them all reading.
            if not quiet:
                self.kick()
        return out

    @staticmethod
    def refill():
        if left := _budget.get():
            left[0] = MAX_ACTIONS

    async def press(self, widget, gesture="tap", only=0, pin=None, value=None):
        key = "actions" if only else gesture_key(widget, gesture)
        if widget.get(CONFIRMS[key]) == "pin" and (refused := await self.pin_refusal(pin)):
            return {"client": [], "errors": [refused[1]], "pin": refused[0]}
        if only:
            # A Custom HTML page asks for one action of its own list by its number, never for anything outside it.
            chosen = (widget.get("actions") or [])[only - 1:only] if widget.get("type") == "html" else []
            # Only a number or true/false: a text would be read as a template and could fetch what the page was denied.
            if isinstance(value, (int, float)) and math.isfinite(value):
                chosen = [{k: value if v == "{value}" else v for k, v in a.items()} for a in chosen]
            return await self.run(chosen)
        if gesture == "tap" and widget.get("cycle"):
            self.advance(widget)
        return await self.run(widget.get(key))

    async def pin_refusal(self, pin):
        if not deck.has_pin():
            return "unset", i18n.t("core.pin_unset")
        wait = self.pin_locked - time.monotonic()
        if wait > 0:
            return "locked", i18n.t("core.pin_locked", seconds=int(wait) + 1)
        if pin is None or pin == "":
            return "ask", i18n.t("core.pin_needed")
        if await asyncio.to_thread(deck.pin_matches, pin):
            self.pin_fails = 0
            return None
        self.pin_fails += 1
        if self.pin_fails >= PIN_TRIES:
            self.pin_fails, self.pin_locked = 0, time.monotonic() + PIN_LOCK
            return "locked", i18n.t("core.pin_locked", seconds=PIN_LOCK)
        return "wrong", i18n.t("core.pin_wrong")

    async def set_control(self, widget, value):
        name = widget.get("control")
        aimed = self.aimed(name)
        if aimed and aimed[1] == "server":
            return await self.mirror.control({**widget, "control": aimed[0]}, value)
        name = aimed[0] if aimed else name
        if name not in self.controls and not aimed and self.mirror and self.mirror.on:
            return await self.mirror.control(widget, value)
        if name not in self.controls:
            raise OSError(i18n.t("core.not_available_on_this_pc"))
        meta, fn = self.controls[name]
        params = {f["key"]: widget[f["key"]] for f in meta["fields"] if f["key"] in widget}
        await fn(value=min(max(float(value), 0.0), 1.0), **params)

    def widget_meta(self, wtype):
        plugin = self.plugins.get(str(wtype).split(".")[0])
        return next((w for w in plugin.widgets if w["type"] == wtype), None) if plugin else None

    def widget_may(self, widget, do):
        """A widget calls only the actions its declaration lists in `may`, or any action of its plugin when it lists none (older extensions)."""
        owner = do.split(".")[0]
        if widget.get("review"):
            return False
        pid = str(widget.get("type")).partition(".")[0]
        if do not in self.actions and (offer := self.relayed().get(pid)):
            # A relayed widget: what the PC declared, checked again by the PC's rights when it runs there.
            meta = next((w for w in (offer.get("meta") or {}).get("widgets") or [] if w.get("type") == widget["type"]), None)
            return do in meta["may"] if meta and "may" in meta else owner == pid
        if do not in self.actions and self.mirror and self.mirror.on and self.mirror.route(do, self.mirror.serves(devices.acting.get())) == "server":
            return owner == str(widget.get("type")).split(".")[0]
        if do not in self.actions:
            return False
        if widget["type"] in self.plugins[owner].extends:
            return True
        meta = self.widget_meta(widget["type"])
        return do in meta["may"] if meta and "may" in meta else owner == widget["type"].split(".")[0]


GESTURES = ("actions", "holdActions", "doubleActions", "leftActions", "rightActions")


def machine_use(w, bound):
    """(acts on a machine, shows its readings, shows only its system readings), like machineUse in hub/PageGrid.tsx."""
    plugin = lambda value: str(value or "").partition(".")[0]  # noqa: E731
    acts = any(plugin(a.get("do")) in bound for k in GESTURES for a in w.get(k) or [] if isinstance(a, dict)) \
        or any(plugin(name) in bound for name in deck.widget_controls(w))
    rest = json.dumps({k: v for k, v in w.items() if k not in GESTURES}, default=str)
    own = plugin(w.get("type")) in bound and plugin(w.get("type")) != "system"
    reads = own or w.get("type") == "rings" or bool(re.search(r"\b(system|media|windows)\.", rest))
    return acts, reads, not own and not re.search(r"\b(media|windows)\.", rest)


class _Named:
    def __init__(self, base, prefix, bound):
        self.base, self.prefix, self.bound = base, prefix, bound

    def get(self, name, default=None):
        if self.prefix and str(name or "").partition(".")[0] in self.bound:
            return self.base.get(self.prefix + name, default)
        return self.base.get(name, default)

    def __contains__(self, name):
        return self.get(name) is not None


class Aimed:
    """The host as a widget aimed at another machine sees it: that machine's readings, its actions and levels.
    A machine that can't answer shows nothing of its own, except the system readings, which come from the server."""

    def __init__(self, host, target, pid=None, asked=None):
        self._host, self.target, self.pid, self.asked = host, target, pid, asked
        self.source = (host.state.get("server" if target == "server" else f"pc-{target[3:]}") or {}) if target else {}
        self.live = bool(self.source.get("online") and self.source.get("state"))
        state = dict(host.state)
        for key in permissions.SHARED_STATE:
            state[key] = self.source["state"].get(key) if self.live else None
        if not self.live and target != "server":
            state["system"] = host.state.get("system") if host.hub else ((host.state.get("server") or {}).get("state") or {}).get("system")
        if target and target != "server":
            mine = f"pc-{target[3:]}_"
            state.update({k[len(mine):]: v for k, v in host.state.items() if k.startswith(mine)})
        self.state = state
        self._bound = host.bound()
        prefix = "" if target in ("server", None) else f"pc-{target[3:]}."
        self.actions, self.controls = _Named(host.actions, prefix, self._bound), _Named(host.controls, prefix, self._bound)

    def __getattr__(self, name):
        return getattr(self._host, name)

    def blocked(self, w):
        if self.pid:
            return self._relay_blocked()
        if self.live:
            return None
        acts, reads, only_system = machine_use(w, self._bound)
        if (not acts and not reads) or (self.source.get("online") and not reads) or (not acts and only_system and self.target != "server"):
            return None
        return self.source.get("name") or ("DashHub Server" if self.target == "server" else "PC")

    def _relay_blocked(self):
        host = self._host
        if host.hub:
            kind, name = host.hub.ext_status(self.pid, self.asked) or (None, None)
        else:
            kind, name = ("no_machine", None) if not self.target else (None if self.source.get("online") else "offline", self.source.get("name") or "PC")
        if kind == "not_shared":
            meta = (host.relayed().get(self.pid) or {}).get("meta") or {}
            return i18n.t("core.pc_not_sharing", name=name, extension=meta.get("name") or self.pid)
        return {"offline": name, "no_machine": i18n.t("core.pick_a_pc"), "install": i18n.t("core.install_on_server")}.get(kind)



def _dict(value):
    return value if isinstance(value, dict) else {}


def _first(served, folder):
    """The extensions of one folder share its widget code and its texts: a manifest gives them once, with the first one shown."""
    if served is None:
        return True
    first = folder not in served
    served.add(folder)
    return first


def plain(e, what=""):
    """What a screen says when an action fails: the system's own wording goes to the log, not to the toast."""
    if not isinstance(e, OSError):
        return str(e) or type(e).__name__
    print(f"{what}: {type(e).__name__}: {e}", flush=True)
    if isinstance(e, (FileNotFoundError, PermissionError)):
        return i18n.t("core.not_available_on_this_pc")
    if isinstance(e, (ConnectionError, TimeoutError)) or type(e).__module__.startswith("aiohttp"):
        return i18n.t("core.no_answer")
    return i18n.t("core.didnt_work_on_this_pc")

import asyncio
from collections import OrderedDict
import importlib.util
import inspect
import sys
import time
import traceback
from contextvars import ContextVar

import aiohttp

from . import appearance, deck, i18n, market
from .api import Plugin
from .audio import AudioFeatures
from .vision import VisionService
from .logic import OPS
from .usage import Usage
from .paths import DATA, PLUGINS, USER_PLUGINS, raw_settings, read_json, save_disabled, write_json

_depth = ContextVar("depth", default=0)
_budget = ContextVar("budget", default=None)
MAX_ACTIONS = 500
VARS = DATA / "vars.json"
STATES = DATA / "states.json"

# Bundled extensions DashHub no longer ships. An update can leave their folder behind.
RETIRED = {"http"}

class Host:
    def __init__(self, settings):
        self.settings = settings
        self.data = DATA
        self.deck = deck.load()
        self.state = {"vars": _dict(read_json(VARS, {})), "states": _dict(read_json(STATES, {}))}
        self.clients = set()
        self.plugins = {}
        self.extension_errors = {}
        self.actions = {}
        self.controls = {}
        self.tasks = {}
        self.state_observers = {}
        self.private_state_ids = set()
        self.kicks = {}
        self.disabled = set(settings.get("disabled", []))
        self.opted = set(settings.get("opted", []))  # opt-in extensions the owner turned on
        self.notify_sink = None
        self.managed = False
        self.http = None
        self.taps = OrderedDict()
        self.chimes = set()
        self.audio = AudioFeatures(self._audio_track)
        self.vision = VisionService()
        self.usage = Usage(self)

    def _audio_track(self):
        media = self.state.get("media") or {}
        return f"{media.get('title') or ''}|{media.get('artist') or ''}", bool(media.get("has") and media.get("playing"))

    def discover(self):
        from .builtin import BUILTIN

        for cls in BUILTIN:
            self._add(cls, None)
        folders = [f for root in (PLUGINS, USER_PLUGINS) if root.exists() for f in sorted(root.iterdir()) if not (root == PLUGINS and f.name in RETIRED)]
        for folder in folders:
            file = folder / "plugin.py"
            if folder.name.startswith(("_", ".")) or not file.exists() or any(p.folder and p.folder.name == folder.name for p in self.plugins.values()):
                continue
            try:
                name = f"dashhub_ext_{folder.name}"
                spec = importlib.util.spec_from_file_location(name, file, submodule_search_locations=[str(folder)])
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

    def _add(self, cls, folder):
        plugin = cls(self, folder)
        plugin.builtin = folder is None
        plugin.config = {f["key"]: f.get("default") for f in cls.settings}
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
        return plugin.builtin or plugin.id not in self.disabled

    def working(self, plugin_id):
        plugin = self.plugins.get(plugin_id)
        return bool(plugin and self.enabled(plugin) and plugin.id in self.tasks and plugin.error is None and plugin.id in self.state)

    async def start(self):
        self.http = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8))
        self.discover()
        self.usage.refresh()
        self.appearance = asyncio.create_task(self._follow_appearance())
        for plugin in self.plugins.values():
            if self.enabled(plugin):
                await self._start(plugin)

    async def stop(self):
        self.appearance.cancel()
        for plugin in list(self.plugins.values()):
            await self._stop(plugin)
        await self.vision.close()
        await self.http.close()

    async def _start(self, plugin):
        plugin.error = None
        try:
            await plugin.start()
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
        # The PC's accent and light or dark choice, for the editor and the screens that follow them.
        while True:
            try:
                self.set_state("appearance", await asyncio.to_thread(appearance.read))
            except Exception as e:
                print(f"appearance: {e!r}", flush=True)
            await asyncio.sleep(10)

    async def _stop(self, plugin):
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

    async def _poll(self, plugin):
        kick = self.kicks[plugin.id]
        task = asyncio.current_task()
        while True:
            if (plugin.always or self.clients) and self.usage.wants(plugin):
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
                async with asyncio.timeout(interval):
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

    async def remove_extension(self, plugin_id):
        plugin = self.plugins.pop(plugin_id, None)
        if plugin and self.enabled(plugin):
            await self._stop(plugin)
        self.kicks.pop(plugin_id, None)
        self.usage.changed()
        self.extension_errors.pop(plugin_id, None)
        self.set_state("extension_updates", [u for u in self.state.get("extension_updates") or [] if u["slug"] != plugin_id])
        self.publish("manifest", {})

    async def set_enabled(self, plugin_id, on):
        plugin = self.plugins[plugin_id]
        if plugin.builtin or on == self.enabled(plugin):
            return
        if plugin.opt_in:
            (self.opted.add if on else self.opted.discard)(plugin_id)
        else:
            (self.disabled.discard if on else self.disabled.add)(plugin_id)
        save_disabled(self.disabled, self.opted)
        await (self._start(plugin) if on else self._stop(plugin))
        self.usage.changed()
        self.publish("manifest", {})

    async def set_config(self, plugin_id, values):
        plugin = self.plugins[plugin_id]
        for f in plugin.settings:
            key = f["key"]
            if key in values and not (f["kind"] == "secret" and values[key] == ""):
                plugin.config[key] = values[key]
        write_json(DATA / "plugins" / f"{plugin_id}.json", plugin.config)
        if self.enabled(plugin):
            await plugin.configure()
            self.usage.changed()
            self.kick(plugin_id)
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
                out.append({"label": meta["short"], "icon": icon, "kind": "button", "widget": widget})
        return out + [dict(p) for p in plugin.presets]

    @staticmethod
    def _meta(meta, folder):
        out = {**meta, "label": i18n.t(meta["label"], folder), "fields": [i18n.translate_field(f, folder) for f in meta["fields"]]}
        if meta.get("short"):
            out["short"] = i18n.t(meta["short"], folder)
        return out

    def manifest(self, admin):
        out = []
        for p in self.plugins.values():
            on = self.enabled(p)
            loc = p.folder / "locales" if p.folder else None
            entry = {
                "id": p.id, "name": i18n.t(p.name, loc), "icon": p.icon, "description": i18n.t(p.description, loc),
                "category": p.category or p.id, "builtin": p.builtin, "enabled": on, "status": p.status() if on else None,
                "version": None if p.builtin or not p.folder else market.installed_tag(p.folder),
                "actions": [{**self._meta(m, loc), "id": f"{p.id}.{k}"} for k, (m, _) in p.declared("action").items()] if on else [],
                "controls": [{**self._meta(m, loc), "id": f"{p.id}.{k}"} for k, (m, _) in p.declared("control").items()] if on else [],
                "widgets": [{"fields": [], **i18n.translate_widget(w, loc)} for w in p.widgets] if on or admin else [],
                "presets": [i18n.translate_widget(x, loc) for x in self._presets(p)] if on or admin else [],
                "strings": i18n.catalog(loc) if on and loc else {},
                "script": f"/ext/{p.id}/widget.js" if on and p.folder and (p.folder / "widget.js").exists() else None,
                "style": f"/ext/{p.id}/widget.css" if on and p.folder and (p.folder / "widget.css").exists() else None,
                "credits": [{"name": name, "url": url} for name, url in p.credits],
                "setup_help": i18n.t(p.setup_help, loc) if p.setup_help else None,
                "adds": {
                    "widgets": len(p.widgets),
                    "presets": sum(not x.get("hidden") for x in self._presets(p)),
                    "actions": sum(not m.get("hidden") for m, _ in p.declared("action").values()),
                    "controls": len(p.declared("control")),
                },
            }
            if admin:
                entry["removable"] = p.folder is not None and p.folder.parent == USER_PLUGINS
                entry["settings"] = [i18n.translate_field(f, loc) for f in p.settings]
                entry["config"] = {f["key"]: ("" if f["kind"] == "secret" else p.config.get(f["key"])) for f in p.settings}
                entry["secrets_set"] = [f["key"] for f in p.settings if f["kind"] == "secret" and p.config.get(f["key"])]
                entry["missing"] = p.missing_settings()
            out.append(entry)
        if admin:
            for pid, error in self.extension_errors.items():
                out.append({"id": pid, "name": pid, "icon": "puzzle", "description": "", "category": pid,
                            "builtin": False, "enabled": False, "status": None, "load_error": error, "removable": True,
                            "actions": [], "controls": [], "widgets": [], "presets": [], "script": None, "style": None,
                            "adds": {"widgets": 0, "presets": 0, "actions": 0, "controls": 0}})
        shared = sorted(f"/ext/_shared/{f.name}" for f in i18n.SHARED.parent.glob("*") if f.suffix in (".js", ".css"))
        return {"plugins": out, "ops": OPS, "lang": i18n.current(), "languages": i18n.LANGUAGES, "keyboard": raw_settings()["keyboard"],
                "strings": i18n.catalog(i18n.SHARED), "shared": shared}


    def visible(self, data, role, commands=True):
        """State as a screen may see it: view-only screens get what each plugin's redact() leaves,
        and a screen without commands also gets what hide_commands() leaves."""
        private = getattr(self, "private_state_ids", ())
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

    def publish(self, event, data, ips=None):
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
        if not sound or sound == "none":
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

    def set_deck(self, cfg):
        cfg = deck.clean(cfg)
        deck.save(cfg)
        self.deck = cfg
        self.usage.changed()
        automations = getattr(self, "automations", None)
        if automations:
            automations.wake.set()
        self.publish("deck", cfg)
        self.kick()


    async def run(self, actions):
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
                entry = self.actions.get(a.get("do"))
                if not entry:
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
                    loc = plugin.folder / "locales" if plugin and plugin.folder else None
                    out["errors"].append(f"{i18n.t(meta['label'], loc)}: {plain(e, a['do'])}")
        finally:
            _depth.reset(token)
            if budget is not None:
                _budget.reset(budget)
        if depth == 0:
            out["errors"] = list(dict.fromkeys(out["errors"]))
            self.kick()
        return out

    async def set_control(self, widget, value):
        meta, fn = self.controls[widget.get("control")]
        params = {f["key"]: widget[f["key"]] for f in meta["fields"] if f["key"] in widget}
        await fn(value=min(max(float(value), 0.0), 1.0), **params)

    def widget_meta(self, wtype):
        plugin = self.plugins.get(str(wtype).split(".")[0])
        return next((w for w in plugin.widgets if w["type"] == wtype), None) if plugin else None

    def widget_may(self, widget, do):
        """A widget calls only the actions its declaration lists in `may`, or any action of its plugin when it lists none (older extensions)."""
        owner = do.split(".")[0]
        if do not in self.actions or widget.get("review"):
            return False
        if widget["type"] in self.plugins[owner].extends:
            return True
        meta = self.widget_meta(widget["type"])
        return do in meta["may"] if meta and "may" in meta else owner == widget["type"].split(".")[0]


def _dict(value):
    return value if isinstance(value, dict) else {}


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

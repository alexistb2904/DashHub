import functools
import inspect
import itertools
import re
import time

from . import i18n
from .storage import Storage

_ids = itertools.count(1)


def field(key, label, kind="text", default=None, choices=None, help=None, **extra):
    out = {"key": key, "label": label, "kind": kind, **extra}
    if default is not None:
        out["default"] = default
    if choices is not None:
        out["choices"] = [c if isinstance(c, (list, tuple)) else [c, str(c)] for c in choices]
    if help:
        out["help"] = help
    return out


LYRICS_STYLE = field("style", "shared.lyrics_animation", kind="variant", default="fill", choices=[
    ["fill", "shared.lyrics_fill"], ["glow", "shared.lyrics_glow"], ["karaoke", "shared.lyrics_karaoke"],
    ["pop", "shared.lyrics_pop"], ["dynamic", "shared.lyrics_dynamic"]])


PLAYER_DESIGNS = [
    ["ambient", "shared.player_ambient"], ["vinyl", "shared.player_vinyl"], ["classic", "shared.player_classic"],
    ["cover", "shared.player_cover"], ["minimal", "shared.player_minimal"], ["bar", "shared.player_bar"],
    ["art", "shared.player_art"]]


# `designs` keeps only some layouts, for a source whose artwork must stay whole (no crop, no veil over it).
def player(type, label, icon="music", fields=(), may=(), designs=None):
    return dict(type=type, label=label, icon=icon, w=8, h=4, may=list(may), fields=[
        *fields,
        field("design", "shared.player_layout", kind="variant", default=(designs or ["ambient"])[0],
              choices=[c for c in PLAYER_DESIGNS if designs is None or c[0] in designs]),
        field("seek", "shared.player_show_progress", kind="bool", default=True),
        field("immersive", "shared.player_immersive", kind="bool", default=True),
        field("expand", "shared.player_expand", kind="bool", default=True),
        LYRICS_STYLE,
    ])


def action(id, label, fields=(), active=None, icon=None, short=None, icon_on=None, hidden=False, select=False):
    def wrap(fn):
        fn._dh = {"kind": "action", "id": id, "label": label, "fields": list(fields), "active": active, "icon": icon,
                  "short": short, "iconOn": icon_on, "hidden": hidden, "select": select}
        return fn
    return wrap


def button(label, icon, do, icon_on=None, **params):
    widget = {"type": "button", "w": 2, "h": 2, "label": label, "icon": icon, "actions": [{"do": do, **params}]}
    if icon_on:
        widget["iconOn"] = icon_on
    return {"label": label, "icon": icon, "kind": "button", "widget": widget}


def preset(title, glyph, type, /, w=2, h=2, **props):
    return {"label": title, "icon": glyph, "kind": "widget", "widget": {"type": type, "w": w, "h": h, **props}}


def slider(label, icon, control, w=2, h=6, **params):
    return {"label": label, "icon": icon, "kind": "slider",
            "widget": {"type": "slider", "w": w, "h": h, "label": label, "icon": icon, "control": control, **params}}


def control(id, label, fields=(), value=None, muted=None, tap=None, icon=None):
    def wrap(fn):
        fn._dh = {"kind": "control", "id": id, "label": label, "fields": list(fields),
                  "value": value, "muted": muted, "tap": tap, "icon": icon}
        return fn
    return wrap


class Plugin:
    id = ""
    name = ""
    icon = "puzzle"
    description = ""
    interval = None
    always = False
    opt_in = False  # True: off until the owner turns it on, for an extension that reaches a service or a device by itself
    private_storage = False
    private_state = False  # Internal automation data must not be sent to remote screens.
    category = None
    presets = ()
    settings = ()
    credits = ()
    widgets = ()
    extends = ()
    vision_zones = {}  # Optional named zones; the owner calibrates rectangles separately.
    on_demand = False  # True: the extension only publishes state, so it stops polling while no widget, automation or sequence reads it
    reads = None  # ids of the extensions whose state this one reads, ("*",) for any. None means none for a bundled extension and any for an installed one
    setup_help = None  # locale key: what to do before the extension works (where to get a token...), shown when a widget is added
    retired = ()  # setting keys the extension dropped: erased from its saved settings when it loads

    def __init__(self, host, folder):
        self.host = host
        self.folder = folder
        self.config = {}
        self.error = None


    async def start(self):
        pass

    async def stop(self):
        pass

    async def poll(self):
        pass

    async def configure(self):
        pass

    def wanted(self):
        return False

    def deck_widgets(self, *types):
        """The widgets of this extension placed on the deck, optionally only the given types (with or without the id prefix)."""
        wanted = {t if "." in t else f"{self.id}.{t}" for t in types}
        for page in (getattr(self.host, "deck", None) or {}).get("pages", []):
            for widget in page.get("widgets", []):
                kind = widget.get("type")
                if isinstance(kind, str) and kind.startswith(self.id + ".") and (not wanted or kind in wanted):
                    yield widget

    def missing_settings(self):
        """Keys of the settings marked required=True, or named by a widget's needs, that are still empty."""
        named = {k for w in self.widgets for k in w.get("needs", ())}
        out = []
        for f in self.settings:
            if not (f.get("required") or f["key"] in named):
                continue
            value = self.config.get(f["key"], f.get("default"))
            if value is None or (isinstance(value, str) and not value.strip()) or value == [] or value == {}:
                out.append(f["key"])
        return out

    def status(self):
        return self.error

    def routes(self):
        return []

    def redact(self, key, value):
        """What a view-only screen may see of state `key`. Override to hide private details."""
        return value

    def hide_commands(self, key, value):
        """What a screen whose owner turned off the agents' commands may see of state `key`. Override to blank command text."""
        return value

    def speakers(self):
        return []

    async def play_sound(self, speaker, url):
        raise NotImplementedError


    @functools.cached_property
    def vision(self):
        from .vision import PluginVision

        return PluginVision(self)

    @property
    def http(self):
        return self.host.http

    @property
    def data_dir(self):
        path = self.host.data / "plugins"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @functools.cached_property
    def storage(self):
        if not re.fullmatch(r"[A-Za-z0-9_-]+", self.id or ""):
            raise ValueError(f"extension id {self.id!r} cannot name a storage file")
        return Storage(self.host.data / "storage" / f"{self.id}.db", self._peer_storage)

    def _peer_storage(self, plugin_id):
        other = self.host.plugins.get(plugin_id)
        if other is None:
            raise LookupError(f"no extension {plugin_id!r}")
        if other.private_storage and other is not self:
            raise PermissionError(f"{plugin_id} keeps its storage private")
        return other.storage

    def t(self, text, **values):
        return i18n.t(text, self.folder / "locales" if self.folder else None, **values)

    def publish(self, state, part=None):
        self.host.set_state(f"{self.id}_{part}" if part else self.id, state)

    def refresh(self):
        self.host.kick(self.id)

    def notify(self, title, body="", app=None, sticky=False, *, approval_id=None, until=None, open=None, page=None, actions=None, kind=None, safe=None):
        self.host.notify(app or self.t(self.name), title, body, sticky, approval_id=approval_id, until=until,
                         open=None if open is None else {"plugin": self.id, "params": open}, page=page, actions=actions, kind=kind, safe=safe)

    def record(self, icon, title, body="", banner=True):
        now = time.time()
        feed = (self.host.state.get(f"{self.id}_feed") or [])[-29:]
        self.publish(feed + [{"id": f"{self.id}{next(_ids)}", "icon": icon, "title": title, "body": body, "time": now}], part="feed")
        if banner:
            self.notify(title, body)

    def declared(self, kind):
        out = {}
        for _, fn in inspect.getmembers(self, inspect.ismethod):
            meta = getattr(fn, "_dh", None)
            if meta and meta["kind"] == kind:
                out[meta["id"]] = (meta, fn)
        return out

import functools
import inspect
import itertools
import re
import time

from .core import i18n
from .dashboard import tiles
from .core.storage import Storage

_ids = itertools.count(1)


async def read_capped(r, limit):
    """The whole body of an aiohttp response or request, or a little past limit when it is longer.
    content.read(n) stops at the first chunk that arrives, so it cut pictures and pages short."""
    data = bytearray()
    async for chunk in r.content.iter_chunked(65536):
        data += chunk
        if len(data) > limit:
            break
    return bytes(data)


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
LYRICS_NO_CREDIT = field("hideCredit", "shared.lyrics_hide_credit", kind="bool", default=False)
LYRICS_COLORS = field("lyricsColors", "shared.lyrics_colors", kind="bool", default=True, when="style=dynamic")


PLAYER_DESIGNS = [
    ["ambient", "shared.player_ambient"], ["vinyl", "shared.player_vinyl"], ["classic", "shared.player_classic"],
    ["cover", "shared.player_cover"], ["minimal", "shared.player_minimal"], ["bar", "shared.player_bar"],
    ["art", "shared.player_art"], ["sleeve", "shared.player_sleeve"], ["ring", "shared.player_ring"],
    ["cassette", "shared.player_cassette"], ["polaroid", "shared.player_polaroid"], ["poster", "shared.player_poster"],
    ["ticket", "shared.player_ticket"]]


# `designs` keeps only some layouts, for a source whose artwork must stay whole (no crop, no veil over it).
def player(type, label, icon="music", fields=(), may=(), designs=None, keywords=()):
    return dict(type=type, label=label, icon=icon, w=8, h=4, lyrics=True, may=list(may), keywords=list(keywords), fields=[
        *fields,
        field("design", "shared.player_layout", kind="variant", default=(designs or ["ambient"])[0],
              choices=[c for c in PLAYER_DESIGNS if designs is None or c[0] in designs]),
        field("seek", "shared.player_show_progress", kind="bool", default=True),
        field("immersive", "shared.player_immersive", kind="bool", default=True),
        field("expand", "shared.player_expand", kind="bool", default=True),
        LYRICS_STYLE,
        LYRICS_COLORS,
        LYRICS_NO_CREDIT,
    ])


def action(id, label, fields=(), active=None, icon=None, short=None, icon_on=None, hidden=False, select=False, keywords=(), section=None, guess=True):
    # guess=False: the button lights only once the state says so, for a press that may still be turned down or needs another step.
    def wrap(fn):
        fn._dh = {"kind": "action", "id": id, "label": label, "fields": list(fields), "active": active, "icon": icon,
                  "short": short, "iconOn": icon_on, "hidden": hidden, "select": select, "keywords": list(keywords), **({"section": section} if section else {}),
                  **({} if guess else {"guess": False})}
        return fn
    return wrap


def _filed(entry, section):
    return {**entry, "section": section} if section else entry


def button(label, icon, do, icon_on=None, keywords=(), section=None, **params):
    widget = {"type": "button", "w": 2, "h": 2, "label": label, "icon": icon, "actions": [{"do": do, **params}]}
    if icon_on:
        widget["iconOn"] = icon_on
    return _filed({"label": label, "icon": icon, "kind": "button", "keywords": list(keywords), "widget": widget}, section)


def preset(title, glyph, type, /, w=2, h=2, keywords=(), section=None, **props):
    return _filed({"label": title, "icon": glyph, "kind": "widget", "keywords": list(keywords), "widget": {"type": type, "w": w, "h": h, **props}}, section)


def slider(label, icon, control, w=2, h=6, keywords=(), section=None, **params):
    return _filed({"label": label, "icon": icon, "kind": "slider", "keywords": list(keywords),
            "widget": {"type": "slider", "w": w, "h": h, "label": label, "icon": icon, "control": control, **params}}, section)


def control(id, label, fields=(), value=None, muted=None, tap=None, icon=None, pool=None, section=None):
    # pool: the state path of the keys a slider set to "others" may reach, with the `target`, `app`, `apps` and `skip` fields.
    def wrap(fn):
        fn._dh = {"kind": "control", "id": id, "label": label, "fields": list(fields),
                  "value": value, "muted": muted, "tap": tap, "icon": icon, "pool": pool, **({"section": section} if section else {})}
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
    experimental = False  # True: tagged Experimental in the Extensions dialog, for an extension that still needs wider testing
    private_storage = False
    private_state = False  # Internal automation data must not be sent to remote screens.
    category = None  # id of the extension this one is filed under: "lights" makes it a subcategory of Lights
    keywords = ()  # names people look it up by, such as the products and brands it covers
    system = False  # True: listed with DashHub's own extensions in the Extensions dialog
    presets = ()
    settings = ()
    credits = ()
    widgets = ()
    extends = ()
    vision_zones = {}  # Optional named zones; the owner calibrates rectangles separately.
    on_demand = False  # True: the extension only publishes state, so it stops polling while no widget, automation or sequence reads it
    shown_only = False  # True: only screens use what it publishes, so it slows down while every open page is hidden
    scope = "local"  # "network": the extension only needs the network, so a server can run it once for every screen. "local" needs this machine
    reads = None  # ids of the extensions whose state this one reads, ("*",) for any. None means none, or any for an installed extension whose code may read a state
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

    def screen_moved(self, old, new):
        """A screen changed address, and its name with it: for an extension that keeps a value per screen."""

    def watching(self):
        """State words this extension reads by itself, like a screen would: what it sends elsewhere stays computed."""
        return ()

    def shortcuts(self):
        """The keyboard shortcuts that run an action of this extension from any app, as (keys, action id)."""
        return ()

    def deck_widgets(self, *types):
        wanted = {t if "." in t else f"{self.id}.{t}" for t in types}
        for widget in tiles.every(getattr(self.host, "deck", None)):
            kind = widget.get("type")
            if isinstance(kind, str) and kind.startswith(self.id + ".") and (not wanted or kind in wanted):
                yield widget

    def missing_settings(self):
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

    async def wallpapers(self, monitors):
        """What this extension draws over the system's wallpaper: {monitor id: {"path": picture, "position": "fill" or "span"}}."""
        return {}


    @functools.cached_property
    def vision(self):
        from .screen_vision.service import PluginVision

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

    @functools.cached_property
    def _marked(self):
        return {name for name in dir(type(self)) if hasattr(inspect.getattr_static(type(self), name, None), "_dh")}

    def declared(self, kind):
        # Only what a decorator marked: looking at every attribute would run each property, and data_dir touches the disk.
        found = (getattr(self, name, None) for name in sorted(self._marked | vars(self).keys()))
        return {fn._dh["id"]: (fn._dh, fn) for fn in found if inspect.ismethod(fn) and getattr(fn, "_dh", {}).get("kind") == kind}

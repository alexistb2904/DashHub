"""The deck is every page, profile, automation and setting made in the editor. It is saved in deck.json, and `clean` checks all of it."""
import hashlib
import hmac
import json
import os
import re
import uuid

from ..displays import devices
from ..core import i18n
from ..media import photos
from . import tiles
from ..core.paths import DATA, read_json, write_json

FILE = DATA / "deck.json"
DEFAULT_IDLE = {"seconds": 90, "level": 0.6, "wake_only": False}
ACCENT = "#86393f"
SAVERS = ("dim", "clock", "pet", "photos", "page", "black")
LOST = ("pet", "page", "black")
OVERLAYS = ("time", "music", "notification")
HOUR = re.compile(r"([01]\d|2[0-3]):[0-5]\d")
COLOR = re.compile(r"#[0-9a-fA-F]{3,8}")
CHECKS = {"minimal": {"automations": 3, "system": 5, "focus": 2}, "light": {"automations": 1, "system": 2, "focus": 1},
          "balanced": {"automations": 0.5, "system": 1, "focus": 0.25}, "fast": {"automations": 0.25, "system": 0.5, "focus": 0.1}}
CUSTOM_RANGE = {"automations": (0.1, 60), "system": (0.25, 60), "focus": (0.05, 60)}


def checks(cfg):
    if cfg.get("checks") == "custom":
        return {**CHECKS["balanced"], **custom_checks(cfg.get("checks_custom"))}
    return CHECKS.get(cfg.get("checks"), CHECKS["balanced"])


def custom_checks(raw):
    raw = raw if isinstance(raw, dict) else {}
    return {k: min(max(float(raw[k]), lo), hi) for k, (lo, hi) in CUSTOM_RANGE.items()
            if isinstance(raw.get(k), (int, float)) and not isinstance(raw[k], bool) and raw[k] == raw[k]}


def poll_every(cfg, interval):
    return max(interval, min(interval * 2, 60)) if cfg.get("checks") == "minimal" else interval


def new_id():
    return uuid.uuid4().hex[:8]


def load():
    cfg = read_json(FILE, None)
    if not cfg:
        cfg = empty()
        save(cfg)
    return clean(cfg)


def save(cfg):
    write_json(FILE, cfg)


SOUND_EVENTS = ("notify", "attention", "done", "error")

# The deck's PIN code lives beside the deck, hashed, so a saved deck, an export or a screen never carries it.
PIN_FILE = DATA / "pin.json"
PIN = re.compile(r"\d{4,8}")


def _pin_hash(code, salt):
    return hashlib.pbkdf2_hmac("sha256", code.encode(), salt, 200_000).hex()


def set_pin(code):
    if not code:
        PIN_FILE.unlink(missing_ok=True)
        return
    if not PIN.fullmatch(code):
        raise ValueError(i18n.t("core.pin_digits"))
    salt = os.urandom(16)
    write_json(PIN_FILE, {"salt": salt.hex(), "hash": _pin_hash(code, salt)})


def has_pin():
    return isinstance(read_json(PIN_FILE, None), dict)


def pin_matches(code):
    stored = read_json(PIN_FILE, None)
    if not isinstance(stored, dict) or not isinstance(code, str) or not PIN.fullmatch(code):
        return False
    try:
        salt = bytes.fromhex(stored["salt"])
    except (KeyError, TypeError, ValueError):
        return False
    return hmac.compare_digest(_pin_hash(code, salt), str(stored.get("hash")))


BACKUP = FILE.with_name("deck.backup.json")


def backup(cfg):
    """Keep the deck that is about to be replaced, so a ready-made deck never loses the owner's own."""
    write_json(BACKUP, cfg)


def saved_backup():
    cfg = read_json(BACKUP, None)
    try:
        return clean(cfg) if cfg else None
    except ValueError:
        return None


def revision(cfg):
    """A short fingerprint of a deck: an editor sends back the one it started from, so a save never undoes someone else's."""
    return hashlib.sha256(json.dumps(cfg, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()[:16]


SIDES = ("left", "right", "top", "bottom")
BARS = ("show", "swipe", "button")
NAV = ("bar", "side", "nav", "dots", "dotsAt", "swipe")


def _nav(own):
    for key, known in (("side", SIDES), ("bar", BARS), ("nav", ("full", "slim")), ("dotsAt", SIDES), ("swipe", ("x", "y"))):
        if own.get(key) not in known:
            own.pop(key, None)
    if not isinstance(own.get("dots"), bool):
        own.pop("dots", None)


class Conflict(Exception):
    pass


def clean(cfg):
    if not isinstance(cfg, dict) or not isinstance(cfg.get("pages"), list) or not cfg["pages"]:
        raise ValueError(i18n.t("core.you_need_at_least_one_page"))
    cfg.setdefault("theme", {}).setdefault("accent", ACCENT)
    theme = cfg["theme"]
    if theme.get("mode") not in ("light", "hours", "sun", "system"):
        theme.pop("mode", None)
    for key in ("from", "to"):
        if not (isinstance(theme.get(key), str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", theme[key])):
            theme.pop(key, None)
    _nav(theme)
    if not (isinstance(theme.get("image"), str) and photos.IMAGE.fullmatch(theme["image"])):
        theme.pop("image", None)
        theme.pop("dim", None)
    elif "dim" in theme:
        dim = theme["dim"]
        theme["dim"] = float(min(max(dim, 0), 0.8)) if isinstance(dim, (int, float)) and not isinstance(dim, bool) and dim == dim else 0.3
    _idle(cfg)
    if cfg.get("checks") not in (*CHECKS, "custom"):
        cfg.pop("checks", None)
    if cfg.get("transition") not in ("fast", "none"):
        cfg.pop("transition", None)
    if custom := custom_checks(cfg.get("checks_custom")):
        cfg["checks_custom"] = custom
    else:
        cfg.pop("checks_custom", None)
    sounds = cfg.get("sounds")
    cfg["sounds"] = {k: v for k, v in (sounds if isinstance(sounds, dict) else {}).items()
                     if k in ("where", *SOUND_EVENTS) and isinstance(v, str) and len(v) <= 200}
    cfg.pop("machine", None)
    cfg.pop("layout_key", None)
    cfg.pop("rev", None)
    for page in cfg["pages"]:
        page.setdefault("id", new_id())
        # A page on "profile" acts on what Auto already stands for.
        if page.get("machine") == "profile" or not devices.TARGET.fullmatch(str(page.get("machine") or "")):
            page.pop("machine", None)
        page.setdefault("name", i18n.t("core.page"))
        page.setdefault("icon", "grid")
        page.setdefault("cols", 8)
        page.setdefault("rows", 5)
        view = None if page.get("target") else _view(page)
        page.pop("view", None)
        if view:
            page["view"] = view
        for widget in page.setdefault("widgets", []):
            _widget(widget)
            if widget.get("type") == tiles.STACK:
                _stack(widget)
        _layouts(page)
    _streamdeck(cfg)
    _desktop(cfg)
    _profiles(cfg)
    if "defaultProfile" in cfg and cfg["defaultProfile"] not in [p["id"] for p in cfg["profiles"]]:
        cfg.pop("defaultProfile")
    _sequences(cfg)
    autos = cfg.get("automations")
    cfg["automations"] = [a for a in autos if isinstance(a, dict)] if isinstance(autos, list) else []
    for auto in cfg["automations"]:
        auto.setdefault("id", new_id())
        auto.setdefault("name", i18n.t("core.automation"))
        auto.setdefault("enabled", True)
        if not isinstance(auto.get("trigger"), dict):
            auto["trigger"] = {}
        auto["trigger"].setdefault("kind", "time")
        if "also" in auto:
            auto["also"] = [t for t in auto["also"] if isinstance(t, dict)] if isinstance(auto["also"], list) else []
        auto.setdefault("actions", [])
    # What travels with a profile when it is exported. It does not change when an automation runs.
    for key in ("automations", "sequences"):
        known = {x.get("id") for x in cfg[key]}
        for profile in cfg["profiles"]:
            ids = profile.get(key)
            if kept := list(dict.fromkeys(i for i in ids if isinstance(i, str) and i in known)) if isinstance(ids, list) else []:
                profile[key] = kept
            else:
                profile.pop(key, None)
    migrate_http(cfg)
    migrate_games(cfg)
    migrate_clocks(cfg)
    migrate_holds(cfg)
    _apis(cfg)
    return cfg


def migrate_clocks(cfg):
    """Once per deck: a clock saved with 24 hours loses it, and follows the time format of the settings."""
    if cfg.get("clocks_follow"):
        return
    for widget in tiles.every(cfg):
        if widget.get("type") in ("clock", "worldclock") and widget.get("hours") == "24":
            del widget["hours"]
    cfg["clocks_follow"] = True


def migrate_holds(cfg):
    """An old deck may hold the duration of a condition on a `keys` or `click` trigger, where it would mean a long press."""
    if cfg.get("holds_press"):
        return
    for auto in cfg["automations"]:
        if auto["trigger"]["kind"] in ("keys", "click"):
            auto["trigger"].pop("hold", None)
    cfg["holds_press"] = True


GAMES_ID = re.compile(r"^steam\.(library|programs|launch|stop)$")
GAMES_PATH = re.compile(r"^steam(\.(?:playing|running_id|running|last_game|games)|_librar(?:y|ies))(?=\.|$)")
GAMES_PATHS = ("path", "compare", "trend", "paths")
TEMPLATE = re.compile(r"\{([\w.|]+)\}")
STEAM_WORD = re.compile(r"\bsteam[._]")


def _games_template(m):
    return "{" + "|".join(GAMES_PATH.sub(r"games\1", path) for path in m.group(1).split("|")) + "}"


def _games(node, name=None, paths=True):
    """Only a whole id is renamed: in the fields that hold one and in {...} references, never inside other text."""
    if not isinstance(node, (dict, list)):
        return False
    moved = False
    for key, value in list(node.items() if isinstance(node, dict) else enumerate(node)):
        field = key if isinstance(node, dict) else name
        if isinstance(value, str):
            text = GAMES_ID.sub(r"games.\1", value) if field in ("type", "do") else GAMES_PATH.sub(r"games\1", value) if paths and field in GAMES_PATHS else value
            text = TEMPLATE.sub(_games_template, text)
            if text != value:
                node[key], moved = text, True
        elif _games(value, field, paths):
            moved = True
    if moved and isinstance(node, dict) and node.get("requires") == "steam":
        if not STEAM_WORD.search(json.dumps({k: v for k, v in node.items() if k != "requires"}, ensure_ascii=False)):
            node["requires"] = "games"
    return moved


def migrate_games(cfg):
    """Decks saved before 0.4.4: the library widgets, the actions that start and stop a game and the readings about the
    game being played go from "steam" to "games". Friends stay with Steam."""
    for key in ("pages", "desktop", "sequences", "automations", "profiles"):
        _games(cfg.get(key))
    # An API's path is a path in its own answer, not a reading.
    _games(cfg.get("apis"), paths=False)


HTTP_ACTIONS = ("http.request", "http.get_json")
HTTP_REF = re.compile(r"\bhttp\.(\w+)(?:\.(value|json|text|status|ok|at|error)\b)?")


def migrate_http(cfg):
    """Decks saved before 0.3.1 held a whole request in each HTTP action. It becomes one of the `apis`, run by its name,
    and the {...} references to its answer follow."""
    apis = cfg["apis"] = cfg.get("apis") if isinstance(cfg.get("apis"), list) else []
    found, renamed = [], {}

    def visit(node):
        if isinstance(node, list):
            for item in node:
                visit(item)
        elif isinstance(node, dict):
            if node.get("do") in HTTP_ACTIONS:
                found.append(node)
            for value in node.values():
                visit(value)

    visit([cfg.get(k) for k in ("pages", "desktop", "sequences", "automations")])
    if not found:
        return
    taken = {a.get("name"): a for a in apis if isinstance(a, dict)}
    for n, a in enumerate(found, 1):
        old = str(a.get("name") or "").strip()
        reads = a["do"] == "http.get_json"
        src = {"method": "GET" if reads else str(a.get("method") or "GET").upper(), "url": str(a.get("url") or ""),
               "headers": str(a.get("headers") or ""), "body": "" if reads else str(a.get("body") or ""),
               "path": str(a.get("path") or "") if reads else ""}
        base = re.sub(r"\W", "_", old or ("value" if reads else f"request_{n}"))
        name = base
        for i in range(2, 1000):
            same = taken.get(name)
            if same is None or all(same.get(k, "") == v for k, v in src.items()):
                break
            name = f"{base}_{i}"
        if name not in taken:
            taken[name] = {"id": new_id(), "name": name, **src, "every": 0, "manual": True, "enabled": True}
            apis.append(taken[name])
        if old:
            renamed.setdefault(old, (name, reads, str(a.get("path") or "")))
        flags = {k: a[k] for k in ("off", "review") if k in a}
        a.clear()
        a.update(do="api.run", source=name, **flags)

    def swap(m):
        hit = renamed.get(m.group(1))
        if not hit:
            return m.group(0)
        name, reads, path = hit
        part = m.group(2)
        if reads:
            return f"api.{name}" + (f".{part}" if part else "")
        if part in ("status", "ok", "at", "error"):
            return f"api_status.{name}.{part}"
        return f"api.{name}.{path}" if part == "value" and path else f"api.{name}"

    if renamed:
        for key in ("pages", "desktop", "sequences", "automations", "apis"):
            if key in cfg:
                cfg[key] = json.loads(HTTP_REF.sub(swap, json.dumps(cfg[key], ensure_ascii=False)))


def _apis(cfg):
    raw = cfg.get("apis")
    cfg["apis"], names = [], set()
    for src in raw if isinstance(raw, list) else []:
        if not isinstance(src, dict):
            continue
        src.setdefault("id", new_id())
        name = re.sub(r"\W", "_", str(src.get("name") or "").strip()) or f"api_{src['id']}"
        while name in names:
            name += "_2"
        names.add(name)
        src["name"] = name
        try:
            every = max(float(src.get("every") or 0), 0)
        except (TypeError, ValueError):
            every = 0
        src["every"] = max(every, 1) if every else 0
        cfg["apis"].append(src)


def _number(value, low, high, default):
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and value == value
    return min(max(value, low), high) if ok else default


def _idle(cfg):
    """What the screen becomes when nobody touches it. A deck from before screensavers only dims: every new key stays absent."""
    idle = cfg["idle"] = cfg["idle"] if isinstance(cfg.get("idle"), dict) else {}
    for key, value in DEFAULT_IDLE.items():
        idle.setdefault(key, value)
    pages = {p.get("id") for p in cfg["pages"] if isinstance(p, dict)}
    if idle.get("mode") not in SAVERS[1:]:
        idle.pop("mode", None)
    if isinstance(idle.get("overlays"), list):
        idle["overlays"] = [k for k in OVERLAYS if k in idle["overlays"]]
    else:
        idle.pop("overlays", None)
    for key in ("bg", "bg2"):
        if not (isinstance(idle.get(key), str) and COLOR.fullmatch(idle[key])):
            idle.pop(key, None)
    if isinstance(idle.get("image"), str) and photos.IMAGE.fullmatch(idle["image"]):
        idle["dim"] = float(_number(idle.get("dim"), 0, 0.8, 0.35))
    else:
        idle.pop("image", None)
        idle.pop("dim", None)
    shown = idle.get("photos")
    idle["photos"] = [n for n in shown if isinstance(n, str) and photos.IMAGE.fullmatch(n)][:200] if isinstance(shown, list) else []
    if not idle["photos"]:
        idle.pop("photos")
    if (every := _number(idle.get("every"), 3, 3600, None)) is None:
        idle.pop("every", None)
    else:
        idle["every"] = round(every)
    if idle.get("shuffle") is not True:
        idle.pop("shuffle", None)
    for key in ("page", "lost_page"):
        if idle.get(key) not in pages:
            idle.pop(key, None)
    if idle.get("lost") not in LOST:
        idle.pop("lost", None)
    if idle.get("lost_all") is not True:
        idle.pop("lost_all", None)
    if idle.get("wake") != "home":
        idle.pop("wake", None)
    night = idle.get("night")
    if (isinstance(night, dict) and night.get("mode") in SAVERS and all(isinstance(night.get(k), str) and HOUR.fullmatch(night[k]) for k in ("from", "to"))
            and night["from"] != night["to"]):
        idle["night"] = {k: night[k] for k in ("mode", "from", "to")}
    else:
        idle.pop("night", None)


def _whole(value, low, high, default):
    try:
        return min(max(int(value), low), high)
    except (TypeError, ValueError, OverflowError):
        return default


# A screen and the way it is held (portrait, landscape), or a size in CSS pixels for every screen that has it.
LAYOUT = re.compile(r"(?:(?:(?:[0-9a-f]{8}|server)/)?(?:pc|[cab]:[\w.:%-]{1,80})@[pl]|\d{2,5}x\d{2,5})")
MAX_LAYOUTS = 256
SCROLL_ROWS = 400


def _view(page):
    """How many rows show at once, the others scroll. 0 says they all fit, None that nobody chose."""
    view = page.get("view")
    return min(max(view, 0), 12) if type(view) is int else None


def _layouts(page):
    """Where a page's widgets are on the screens that do not follow the page itself. Only places: the widgets are the page's."""
    raw = page.pop("layouts", None)
    if page.get("target") or not isinstance(raw, dict):
        return
    ids, out = {w["id"] for w in page["widgets"]}, {}
    for key, layout in list(raw.items())[:MAX_LAYOUTS]:
        if not LAYOUT.fullmatch(key) or not isinstance(layout, dict) or not isinstance(layout.get("at"), dict):
            continue
        cols, scroll = _whole(layout.get("cols"), 2, 12, 8), layout.get("scroll") is True
        view = _view(layout)
        rows = _whole(layout.get("rows"), 1, SCROLL_ROWS, 5)
        at = {wid: box for wid, box in layout["at"].items()
              if wid in ids and isinstance(box, list) and len(box) == 4 and all(type(n) is int for n in box)
              and min(box[:2]) >= 0 and min(box[2:]) >= 1 and box[0] + box[2] <= cols * 2 and box[1] + box[3] <= rows * 2}
        out[key] = {"cols": cols, "rows": rows, **({"scroll": True} if scroll else {}), **({"view": view} if view is not None else {}), "at": at}
    if out:
        page["layouts"] = out


def only_layouts(page, keep):
    """The page with the places kept by size and those of the screens to `keep`: the others' names go no further."""
    if "layouts" not in page:
        return page
    mine = {k: v for k, v in page["layouts"].items() if "@" not in k or keep(k)}
    return {**{k: v for k, v in page.items() if k != "layouts"}, **({"layouts": mine} if mine else {})}


def public_apis(cfg):
    """What another machine may know of the API requests: never their URL, headers or body, which may hold a key."""
    return [{k: a[k] for k in ("id", "name", "every", "open", "enabled") if k in a} for a in cfg.get("apis") or [] if isinstance(a, dict)]


def move_layouts(cfg, old, new):
    """A deck whose layouts follow a screen to its new address, or None when that screen has none."""
    def named(key):
        name, at, side = key.rpartition("@")
        return f"{new}@{side}" if at and name == old else key
    def moved(layouts):
        # What an earlier screen left under the new address gives way.
        mine = any(k.rpartition("@")[0] == old for k in layouts)
        return {named(k): v for k, v in layouts.items() if not (mine and k.rpartition("@")[0] == new)}
    pages = [{**p, "layouts": moved(p["layouts"])} if "layouts" in p else p for p in cfg.get("pages") or []]
    return {**cfg, "pages": pages} if pages != (cfg.get("pages") or []) else None


def _streamdeck(cfg):
    """Stream Deck pages (target "streamdeck") share the device's grid, kept in cfg["streamdeck"]. Screens never show them."""
    for page in cfg["pages"]:
        if page.get("target") != "streamdeck":
            page.pop("target", None)
    pages = [p for p in cfg["pages"] if p.get("target")]
    if len(pages) == len(cfg["pages"]):
        raise ValueError(i18n.t("core.you_need_at_least_one_page"))
    raw = cfg.get("streamdeck") if isinstance(cfg.get("streamdeck"), dict) else {}
    if not pages and not raw:
        cfg.pop("streamdeck", None)
        return
    first = pages[0] if pages else {}
    cols = _whole(raw.get("cols", first.get("cols")), 1, 16, 5)
    cfg["streamdeck"] = {"model": str(raw.get("model") or "mk2")[:20], "cols": cols, "rows": _whole(raw.get("rows", first.get("rows")), 1, 8, 3),
                         "dials": _whole(raw.get("dials"), 0, cols, 0), "brightness": _whole(raw.get("brightness"), 0, 100, 70),
                         **({"sleep": sleep} if (sleep := _whole(raw.get("sleep"), 0, 240, 0)) else {}), **({"pin": "hold"} if raw.get("pin") == "hold" else {}),
                         **({"theme": raw["theme"][:40]} if isinstance(raw.get("theme"), str) and raw["theme"] not in ("", "usual") else {})}
    rows, dials = cfg["streamdeck"]["rows"], cfg["streamdeck"]["dials"]
    for page in pages:
        # With dials, one more row under the keys: its top half is the touch strip, its bottom half holds one item per dial.
        page["cols"], page["rows"] = cols, rows + bool(dials)
        knobs = {w["x"] // 2: w for w in reversed(page["widgets"]) if w.get("type") == "dial" and isinstance(w.get("x"), int)}
        page["widgets"] = [w for w in page["widgets"] if w.get("type") != "dial"]
        for cell in range(dials):
            page["widgets"].append({"id": new_id(), "mode": "follow", **knobs.get(cell, {}), "type": "dial", "x": cell * 2, "y": rows * 2 + 1, "w": 2, "h": 1})


DESKTOP_PAGES, DESKTOP_SIDE, DESKTOP_LEAST = 24, 32000, 24


def _desktop(cfg):
    """The pages of the computer's own desktop, one per monitor. They are kept away from cfg["pages"], so no screen, no linked
    machine and no older DashHub ever takes one for a page of its own. Places are in CSS pixels of the monitor's work area."""
    raw = cfg.pop("desktop", None)
    pages, taken = [], {p["id"] for p in cfg["pages"]}
    for page in raw["pages"] if isinstance(raw, dict) and isinstance(raw.get("pages"), list) else ():
        monitor = page.get("monitor") if isinstance(page, dict) else None
        if not isinstance(monitor, dict) or not isinstance(monitor.get("id"), str) or not monitor["id"]:
            continue
        pid = page.get("id") if isinstance(page.get("id"), str) and page["id"] not in taken else new_id()
        taken.add(pid)
        kept = {"id": pid, "name": str(page.get("name") or monitor.get("name") or "")[:120], "icon": str(page.get("icon") or "computer")[:200],
                "monitor": {"id": monitor["id"][:400], "name": str(monitor.get("name") or "")[:120],
                            "w": _whole(monitor.get("w"), 100, DESKTOP_SIDE, 1920), "h": _whole(monitor.get("h"), 100, DESKTOP_SIDE, 1080)},
                "widgets": []}
        if isinstance(page.get("image"), str) and photos.IMAGE.fullmatch(page["image"]):
            kept["image"] = page["image"]
        for widget in page["widgets"] if isinstance(page.get("widgets"), list) else ():
            if not isinstance(widget, dict) or widget.get("type") == "dial":
                continue
            _widget(widget)
            if widget.get("type") == tiles.STACK:
                _stack(widget)
            for key in ("front", "through"):
                if widget.get(key) is not True:
                    widget.pop(key, None)
            if not isinstance(widget.get("clickWhen"), dict):
                widget.pop("clickWhen", None)
            widget.update({k: _whole(widget.get(k), 0, DESKTOP_SIDE, 0) for k in "xy"}, **{k: _whole(widget.get(k), DESKTOP_LEAST, DESKTOP_SIDE, 184) for k in "wh"})
            kept["widgets"].append(widget)
        pages.append(kept)
    if pages:
        cfg["desktop"] = {"pages": pages[:DESKTOP_PAGES]}


def _widget(widget):
    widget.setdefault("id", new_id())
    if not devices.TARGET.fullmatch(str(widget.get("machine") or "")):
        widget.pop("machine", None)
    # Decks saved by 0.3.6 and older: Custom HTML was in the Webhooks extension, with the Web page widget as one of its modes.
    if widget.get("type") == "push.html":
        widget["type"] = "web" if widget.pop("mode", None) == "url" else "html"


STACK_MODES = ("swipe", "rotate", "first")


def _stack(stack):
    """A stack's widgets take the stack's place on the page, so they keep no place of their own. A stack holds no stack."""
    kids = stack.get("children")
    stack["children"] = [c for c in kids if isinstance(c, dict) and c.get("type") not in (tiles.STACK, "dial")] if isinstance(kids, list) else []
    for child in stack["children"]:
        _widget(child)
        for key in ("x", "y", "w", "h"):
            child.pop(key, None)
    if stack.get("mode") not in STACK_MODES:
        stack["mode"] = STACK_MODES[0]
    every = stack.get("every")
    if isinstance(every, (int, float)) and not isinstance(every, bool) and every == every:
        stack["every"] = min(max(round(every), 2), 3600)
    else:
        stack.pop("every", None)


def profile_trigger(profile):
    trigger = profile.get("trigger")
    return trigger if trigger in ("foreground", "fullscreen", "launch", "manual", "hours", "state") else "foreground"


def _hour(text, default):
    hour, _, minute = str(text or "").partition(":")
    ok = hour.isdigit() and minute.isdigit() and int(hour) < 24 and int(minute) < 60
    return f"{int(hour):02d}:{int(minute):02d}" if ok else default


def _profiles(cfg):
    pages = {page["id"] for page in cfg["pages"]}
    raw = cfg.get("profiles")
    cfg["profiles"] = [p for p in raw if isinstance(p, dict)] if isinstance(raw, list) else []
    for profile in cfg["profiles"]:
        profile.setdefault("id", new_id())
        profile.setdefault("name", i18n.t("core.profile"))
        profile.setdefault("icon", "layers")
        shown = profile.get("pages")
        profile["pages"] = [pid for pid in shown if pid in pages] if isinstance(shown, list) else []
        if profile.get("defaultPage") not in profile["pages"]:
            profile.pop("defaultPage", None)
        for key in ("apps", "exclude"):
            apps = profile.get(key)
            profile[key] = [str(a).strip().lower()[:120] for a in apps if str(a).strip()][:40] if isinstance(apps, list) else []
        profile["anyFullscreen"] = profile.get("anyFullscreen") is True
        # An old deck says `immersive` for a profile whose bar comes with a swipe.
        if profile.pop("immersive", False) is True:
            profile.setdefault("bar", "swipe")
        _nav(profile)
        profile["trigger"] = profile_trigger(profile)
        for key in ("only", "when"):
            only = profile.get(key) if isinstance(profile.get(key), dict) else {}
            conds = [c for c in only.get("conds", []) if isinstance(c, dict) and isinstance(c.get("path"), str) and c["path"]] if isinstance(only.get("conds"), list) else []
            if conds and (key == "only" or profile["trigger"] == "state"):
                profile[key] = {"conds": conds[:8], "join": "or" if only.get("join") == "or" else "and"}
            else:
                profile.pop(key, None)
        if profile["trigger"] == "hours":
            profile["from"], profile["to"] = _hour(profile.get("from"), "06:00"), _hour(profile.get("to"), "09:00")
            days = profile.get("days")
            profile["days"] = sorted({d for d in days if isinstance(d, int) and 1 <= d <= 7}) if isinstance(days, list) else []
        else:
            for key in ("from", "to", "days"):
                profile.pop(key, None)
        if profile["trigger"] == "state" and isinstance(profile.get("hold"), (int, float)) and not isinstance(profile["hold"], bool):
            profile["hold"] = min(max(round(profile["hold"]), 0), 3600)
        else:
            profile.pop("hold", None)
        if profile.get("machine") != "any" and not devices.MACHINE.fullmatch(str(profile.get("machine") or "")):
            profile.pop("machine", None)


def _sequences(cfg):
    raw = cfg.get("sequences")
    cfg["sequences"] = [s for s in raw if isinstance(s, dict)] if isinstance(raw, list) else []
    for seq in cfg["sequences"]:
        seq.setdefault("id", new_id())
        seq.setdefault("name", i18n.t("core.sequence"))
        if not isinstance(seq.get("actions"), list):
            seq["actions"] = []
    cycle = sequence_cycle(cfg)
    if cycle:
        raise ValueError(i18n.t("core.sequence_calls_itself", name=cycle))


def walk(actions):
    for a in actions or []:
        if not isinstance(a, dict):
            continue
        yield a
        for key in ("then", "else", "actions"):
            yield from walk(a.get(key))
        for branch in a.get("branches") or []:
            if isinstance(branch, dict):
                yield from walk(branch.get("then"))
        for choice in a.get("buttons") or []:
            if isinstance(choice, dict):
                yield from walk(choice.get("actions"))


def sequence_cycle(cfg):
    calls = {s["id"]: {a.get("sequence") for a in walk(s["actions"]) if a.get("do") == "flow.call"} for s in cfg["sequences"]}
    names = {s["id"]: s["name"] for s in cfg["sequences"]}
    done, path = set(), []

    def visit(sid):
        if sid in path:
            return names[sid]
        if sid in done or sid not in calls:
            return None
        path.append(sid)
        for nxt in calls[sid]:
            found = visit(nxt)
            if found:
                return found
        path.pop()
        done.add(sid)
        return None

    return next((found for sid in calls if (found := visit(sid))), None)


def find(cfg, wid):
    return next((widget for widget in tiles.every(cfg) if widget.get("id") == wid), None)


# The volume a player shows on the side of its full screen.
PLAYER_VOLUMES = {"media.player": "windows.volume", "spotify.player": "spotify.volume", "sonos.player": "sonos.volume",
                  "googlehome.player": "googlehome.volume", "homeassistant.player": "homeassistant.level"}


def hold_slider(widget):
    if control := PLAYER_VOLUMES.get(str(widget.get("type"))):
        return {**widget, "control": control}
    slider = widget.get("holdSlider")
    if widget.get("type") == "button" and isinstance(slider, dict) and isinstance(slider.get("control"), str) and slider["control"]:
        return slider
    return {}


def with_others(cfg, wid, slider):
    """A slider set to "others" skips the apps the other sliders of its page already set with the same control on the same
    machine. `skip` is never taken from the saved slider."""
    slider = {k: v for k, v in slider.items() if k != "skip"}
    if slider.get("target") != "others":
        return slider
    for page in tiles.pages(cfg):
        mates = list(tiles.of(page))
        me = next((w for w in mates if w.get("id") == wid), None)
        if me is None:
            continue
        aim = lambda w: (w.get("control") if w.get("type") == "slider" else hold_slider(w).get("control"), w.get("machine") or page.get("machine"))  # noqa: E731
        skip = set()
        for w in mates:
            if w is me or aim(w) != aim(me):
                continue
            s = w if w.get("type") == "slider" else hold_slider(w)
            target = s.get("target") or "app"
            if target == "app" and isinstance(s.get("app"), str):
                skip.add(s["app"])
            elif target == "group" and isinstance(s.get("apps"), list):
                skip.update(a for a in s["apps"] if isinstance(a, str))
        return {**slider, "skip": sorted(skip)}
    return {**slider, "skip": []}


def widget_controls(widget):
    return tuple(name for name in (widget.get("control"), hold_slider(widget).get("control")) if isinstance(name, str) and name)


def all_actions(cfg):
    for widget in tiles.every(cfg):
        for key in ("actions", "holdActions", "doubleActions", "leftActions", "rightActions"):
            yield from walk(widget.get(key))
    for auto in cfg.get("automations", []):
        yield from walk(auto.get("actions"))
    for seq in cfg.get("sequences", []):
        yield from walk(seq.get("actions"))


def page(name, icon, widgets=()):
    return {"id": new_id(), "name": i18n.t(name), "icon": icon, "cols": 8, "rows": 5,
            "widgets": [w for w in widgets if w is not None]}


def empty():
    return {
        "theme": {"accent": ACCENT},
        "idle": DEFAULT_IDLE.copy(),
        "pages": [page("core.page", "grid")],
        "profiles": [],
        "sequences": [],
        "automations": [],
        "clocks_follow": True,
    }

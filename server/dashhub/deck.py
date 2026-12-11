import json
import re
import uuid

from . import i18n
from .paths import DATA, read_json, write_json

FILE = DATA / "deck.json"
DEFAULT_IDLE = {"seconds": 90, "level": 0.6, "wake_only": False}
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


def backup(cfg):
    """Keep the deck that is about to be replaced, so a ready-made deck never loses the owner's own."""
    write_json(FILE.with_name("deck.backup.json"), cfg)


def clean(cfg):
    if not isinstance(cfg, dict) or not isinstance(cfg.get("pages"), list) or not cfg["pages"]:
        raise ValueError(i18n.t("core.you_need_at_least_one_page"))
    cfg.setdefault("theme", {}).setdefault("accent", "#6b1a22")
    theme = cfg["theme"]
    if theme.get("mode") not in ("light", "hours", "sun"):
        theme.pop("mode", None)
    for key in ("from", "to"):
        if not (isinstance(theme.get(key), str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", theme[key])):
            theme.pop(key, None)
    idle = cfg.setdefault("idle", {})
    for key, value in DEFAULT_IDLE.items():
        idle.setdefault(key, value)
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
    for page in cfg["pages"]:
        page.setdefault("id", new_id())
        page.setdefault("name", i18n.t("core.page"))
        page.setdefault("icon", "grid")
        page.setdefault("cols", 8)
        page.setdefault("rows", 5)
        for widget in page.setdefault("widgets", []):
            widget.setdefault("id", new_id())
            # After 0.3.6 Custom HTML moved from the Webhooks extension to the core, and its web page mode to the Web page widget.
            if widget.get("type") == "push.html":
                widget["type"] = "web" if widget.pop("mode", None) == "url" else "html"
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
        auto.setdefault("actions", [])
    migrate_http(cfg)
    _apis(cfg)
    return cfg


# ---- HTTP actions, before 0.3.1 ----

HTTP_ACTIONS = ("http.request", "http.get_json")
HTTP_REF = re.compile(r"\bhttp\.(\w+)(?:\.(value|json|text|status|ok|at|error)\b)?")


def migrate_http(cfg):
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

    visit([cfg.get(k) for k in ("pages", "sequences", "automations")])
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
        for key in ("pages", "sequences", "automations", "apis"):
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


def profile_trigger(profile):
    trigger = profile.get("trigger")
    return trigger if trigger in ("foreground", "fullscreen", "launch", "manual") else "foreground"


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
            profile[key] = [str(a).strip().lower()[:120] for a in apps if str(a).strip()][:20] if isinstance(apps, list) else []
        profile["anyFullscreen"] = profile.get("anyFullscreen") is True
        profile["immersive"] = profile.get("immersive") is True
        only = profile.get("only") if isinstance(profile.get("only"), dict) else {}
        conds = [c for c in only.get("conds", []) if isinstance(c, dict) and isinstance(c.get("path"), str) and c["path"]] if isinstance(only.get("conds"), list) else []
        if conds:
            profile["only"] = {"conds": conds[:8], "join": "or" if only.get("join") == "or" else "and"}
        else:
            profile.pop("only", None)
        profile["trigger"] = profile_trigger(profile)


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
    """Every action in a list, nested ones included (If branches, Else, Repeat)."""
    for a in actions or []:
        if not isinstance(a, dict):
            continue
        yield a
        for key in ("then", "else", "actions"):
            yield from walk(a.get(key))
        for branch in a.get("branches") or []:
            if isinstance(branch, dict):
                yield from walk(branch.get("then"))


def sequence_cycle(cfg):
    """Name of a sequence that ends up calling itself, or None."""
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
    for page in cfg["pages"]:
        for widget in page["widgets"]:
            if widget["id"] == wid:
                return widget
    return None


def all_actions(cfg):
    for page in cfg["pages"]:
        for widget in page["widgets"]:
            for key in ("actions", "holdActions", "doubleActions"):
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
        "theme": {"accent": "#6b1a22"},
        "idle": DEFAULT_IDLE.copy(),
        "pages": [page("core.page", "grid")],
        "profiles": [],
        "sequences": [],
        "automations": [],
    }

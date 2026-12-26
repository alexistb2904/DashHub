import copy
import json
import re
import time
from urllib.parse import urlsplit

from . import i18n, tiles
from .deck import migrate_games, migrate_http, new_id, profile_trigger, walk, widget_controls

FORMAT = "dashhub.profile"
VERSION = 1
MAX_PAGES = 30
MAX_WIDGETS = 400
SENSITIVE = {"windows.command", "windows.open", "windows.app", "windows.power", "windows.lock", "windows.sleep", "windows.close_window",
             "windows.recycle", "keyboard.text", "keyboard.hotkey", "bthid.text", "bthid.keys", "network.wake", "youtube.chat",
             "twitch.chat", "twitch.announce", "twitch.raid", "twitch.ad", "twitch.shoutout", "twitch.title", "twitch.category",
             "docker.power", "proxmox.power", "nas.power",
             "windows.window_focus", "windows.layout_restore", "windows.layout_delete",
             "twitch.moderate", "kick.chat", "kick.moderate", "kick.title", "kick.category", "kick.add_reward", "kick.reward",
             "youtube.moderate", "youtube.title",
             "arr.drop", "arr.search_missing", "torrents.remove", "torrents.add", "todoist.add",
             "gitlab.run", "gitlab.retry", "gitlab.cancel", "gitlab.control", "gitlab.todos_done",
             "jira.move", "jira.assign", "linear.move", "linear.priority", "linear.assign"}
SENSITIVE_PLUGINS = {"homeassistant", "googlehome", "mqtt"}
# The sensitive actions that stop or delete something: a new button for one of them asks before it runs.
ASK_FIRST = {"windows.power", "windows.sleep", "windows.close_window", "windows.recycle", "windows.layout_delete",
             "nas.power", "torrents.remove", "gitlab.run", "gitlab.cancel"}
GESTURES = ("actions", "holdActions", "doubleActions", "leftActions", "rightActions")
API_REF = re.compile(r"\bapi\.(\w+)")
API_KEYS = ("name", "method", "url", "headers", "body", "path", "map", "whole", "mode", "script", "every", "open", "manual")
API_PRIVATE = ("url", "headers", "body", "script")
FREE_TEXT = ("text", "textarea", "secret", "list", "entries")
NESTED = ("then", "else", "actions", "branches", "buttons")
PLAIN_WORD = re.compile(r"[a-z][a-z_-]{0,23}(?:\.(?:json|xml|csv|txt))?|v?\d{1,2}(?:\.\d{1,2})?|\{[\w.+-]{1,40}\}")
PARAM_NAME = re.compile(r"[A-Za-z][A-Za-z_-]{0,23}")
HEADER_NAME = re.compile(r"[A-Za-z][A-Za-z-]{0,39}")
UNSET_URL = "https://reconfigure.invalid"
API_RUNS = ("api.run", "api.refresh")


def _plugin_of(do):
    return str(do or "").split(".")[0]


def _widget_actions(widget):
    for key in GESTURES:
        yield from walk(widget.get(key))


def _share_url(url):
    """The host and the plain words of the path. Credentials, the fragment, parameter values and any path part
    that could be a token are left out, so the owner sets them again after importing. Returns (url, lost something)."""
    try:
        parts = urlsplit(str(url or ""))
        host, port = parts.hostname, parts.port
    except ValueError:
        return UNSET_URL, True
    if parts.scheme not in ("http", "https") or not host:
        return UNSET_URL, True
    words = parts.path.split("/")[1:]
    if words and words[-1] == "":
        words.pop()
    kept = []
    for word in words:
        if not PLAIN_WORD.fullmatch(word):
            break
        kept.append(word)
    params = [q.partition("=") for q in parts.query.split("&") if q]
    names = [name for name, eq, _ in params if eq and PARAM_NAME.fullmatch(name)]
    lost = len(kept) < len(words) or bool(params) or bool(parts.fragment) or "@" in parts.netloc
    shown = f"[{host}]" if ":" in host else host
    return f"{parts.scheme}://{shown}{f':{port}' if port else ''}" + "".join(f"/{w}" for w in kept) + (f"?{'&'.join(f'{n}=' for n in names)}" if names else ""), lost


def _share_headers(text):
    """The header names only. A value is never kept, whatever its name."""
    try:
        headers = json.loads(text or "{}")
    except ValueError:
        return "", True
    if not isinstance(headers, dict) or not headers:
        return "", False
    names = [k for k in headers if isinstance(k, str) and HEADER_NAME.fullmatch(k)]
    return (json.dumps(dict.fromkeys(names, ""), ensure_ascii=False) if names else ""), True


def _share_api(src):
    api = {k: copy.deepcopy(src[k]) for k in API_KEYS if k in src and k not in API_PRIVATE}
    todo = []
    if "url" in src:
        api["url"], lost = _share_url(src["url"])
        todo += ["url"] * lost
    if "headers" in src:
        api["headers"], lost = _share_headers(src["headers"])
        todo += ["headers"] * lost
    for key in ("body", "script"):
        if key in src:
            api[key] = ""
            todo += [key] * bool(src[key])
    return {**api, **({"todo": todo} if todo else {})}


def _share_action(action, fields):
    """Keeps what shapes the action. Free text, which may hold a password or a token, is left for the owner to type again."""
    known = fields.get(action.get("do"))
    todo = []
    for key in [k for k in action if k not in ("do", "off", "todo")]:
        kind = known.get(key) if known is not None else None
        if key in NESTED or (kind is not None and kind not in FREE_TEXT and kind != "json"):
            continue
        if kind == "json" and isinstance(action[key], list):
            for inner in walk(action[key]):
                _share_action(inner, fields)
            continue
        todo += [key] * bool(action[key])
        del action[key]
    action.pop("todo", None)
    if todo:
        action["todo"] = todo


def _runs(pages, sequences, automations=()):
    lists = [w.get(k) for p in pages for w in tiles.of(p) for k in GESTURES]
    lists += [s.get("actions") for s in [*sequences, *automations]]
    return [a for actions in lists for a in walk(actions) if a.get("do") in API_RUNS and isinstance(a.get("source"), str)]


def _apis_used(cfg, things):
    names = set(API_REF.findall(json.dumps(things, ensure_ascii=False))) | {a["source"] for a in _runs(*things)}
    return [_share_api(src) for src in cfg.get("apis", []) if src.get("name") in names]


def _action_fields(host):
    out = {}
    for plugin in host.plugins.values():
        for key, (meta, _) in plugin.declared("action").items():
            out[f"{plugin.id}.{key}"] = {f["key"]: f.get("kind", "text") for f in meta["fields"]}
    return out


def activity_share(widget, export=False, shared=False):
    if widget.get("type") == tiles.STACK and isinstance(widget.get("children"), list):
        return {**widget, "children": [activity_share(c, export, shared) if isinstance(c, dict) else c for c in widget["children"]]}
    if (shared and not export) or not str(widget.get("type") or "").startswith("activity."):
        return widget
    private = {"app", "project", "category", "language", "game", "label"}
    hidden = any(widget.get(key) for key in private - {"label"})
    if not hidden and not widget.get("label"):
        return widget
    safe = {k: v for k, v in widget.items() if k not in private}
    if hidden and not export:
        safe["activityPrivate"] = True
    return safe


def export(cfg, host, profile_id=None):
    profile = next((p for p in cfg.get("profiles", []) if p["id"] == profile_id), None)
    if profile_id and not profile:
        raise KeyError(profile_id)
    ids = set(profile["pages"]) if profile else {p["id"] for p in cfg["pages"]}
    pages = copy.deepcopy([p for p in cfg["pages"] if p["id"] in ids])
    fields = _action_fields(host)
    sequences, wanted = {s["id"]: s for s in cfg.get("sequences", [])}, set()

    def calls(actions):
        for a in walk(actions):
            if a.get("do") == "flow.call" and a.get("sequence") in sequences and a["sequence"] not in wanted:
                wanted.add(a["sequence"])
                calls(sequences[a["sequence"]]["actions"])

    for page in pages:
        for widget in tiles.of(page):
            calls([a for key in GESTURES for a in widget.get(key) or []])
    chosen = copy.deepcopy([s for s in cfg.get("sequences", []) if s["id"] in wanted])
    needs = set()
    for page in pages:
        page.pop("layouts", None)
        page["widgets"] = [activity_share(w, export=True) for w in page["widgets"]]
        for widget in tiles.of(page):
            if "." in widget.get("type", ""):
                needs.add(_plugin_of(widget["type"]))
            needs.update(_plugin_of(control) for control in widget_controls(widget))
            for a in _widget_actions(widget):
                needs.add(_plugin_of(a.get("do")))
                _share_action(a, fields)
    for seq in chosen:
        for a in walk(seq["actions"]):
            needs.add(_plugin_of(a.get("do")))
            _share_action(a, fields)
    builtin = {p.id for p in host.plugins.values() if p.builtin}
    return {
        "format": FORMAT, "version": VERSION, "exported": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "profile": {**{k: profile[k] for k in ("name", "icon", "apps", "exclude", "anyFullscreen", "immersive")}, "trigger": profile_trigger(profile),
                    **{k: profile[k] for k in ("from", "to", "days", "only", "when", "hold") if k in profile},
           "defaultPage": profile.get("defaultPage")}
        if profile else {"name": i18n.t("core.all_pages"), "icon": "layers", "apps": [], "trigger": "manual"},
        "pages": pages, "sequences": chosen, "apis": _apis_used(cfg, [pages, chosen]), "requires": sorted(needs - builtin - {""}),
    }


def _read(data):
    if not isinstance(data, dict):
        raise ValueError(i18n.t("core.this_file_isnt_a_dashhub_profile"))
    if data.get("format") == FORMAT:
        if not isinstance(data.get("version"), int) or data["version"] > VERSION:
            raise ValueError(i18n.t("core.this_profile_comes_from_a_newer"))
        profile = data.get("profile") if isinstance(data.get("profile"), dict) else {}
        automations = []
    elif isinstance(data.get("pages"), list):
        profile, automations = {}, [a for a in data.get("automations") or [] if isinstance(a, dict)]
    else:
        raise ValueError(i18n.t("core.this_file_isnt_a_dashhub_profile"))
    pages = [p for p in data.get("pages") or [] if isinstance(p, dict) and isinstance(p.get("widgets", []), list)]
    if not pages:
        raise ValueError(i18n.t("core.this_file_has_no_page"))
    if len(pages) > MAX_PAGES or sum(1 for p in pages for _ in tiles.of(p)) > MAX_WIDGETS:
        raise ValueError(i18n.t("core.this_file_is_too_large"))
    sequences = [s for s in data.get("sequences") or [] if isinstance(s, dict)]
    apis = [a for a in data.get("apis") or [] if isinstance(a, dict) and isinstance(a.get("name"), str) and a.get("url")][:50]
    parts = copy.deepcopy({"pages": pages, "sequences": sequences, "automations": automations, "apis": apis, "profiles": [profile]})
    migrate_http(parts)
    migrate_games(parts)
    return parts["profiles"][0], parts["pages"], parts["sequences"], parts["automations"], [a for a in parts["apis"] if a.get("url")][:50]


def _available(host):
    return {p.id for p in host.plugins.values() if host.enabled(p)}


def _sensitive(do):
    return do in SENSITIVE or _plugin_of(do) in SENSITIVE_PLUGINS


def _review(action, have):
    do = action.get("do")
    return bool(action.get("todo") or do == "mouse.click" and action.get("keys")) or _sensitive(do) or (_plugin_of(do) not in have and do != "flow.call")


def _review_widget(widget, host):
    wtype = str(widget.get("type", ""))
    if any(_sensitive(control) for control in widget_controls(widget)):
        return True
    if "." not in wtype:
        return False
    meta = host.widget_meta(wtype)
    if meta is None:
        return True
    may = meta["may"] if "may" in meta else [f"{_plugin_of(wtype)}.{k}" for k in host.plugins[_plugin_of(wtype)].declared("action")]
    return any(_sensitive(do) for do in may)


def preview(data, host):
    profile, pages, sequences, automations, apis = _read(data)
    have = _available(host)
    needs, review = set(), []
    lists = [(page.get("name") or "", w.get("label") or w.get("type", ""), list(_widget_actions(w)))
             for page in pages for w in tiles.of(page)]
    lists += [("", s.get("name") or "", list(walk(s.get("actions")))) for s in sequences]
    for page in pages:
        for w in tiles.of(page):
            if "." in str(w.get("type", "")):
                needs.add(_plugin_of(w["type"]))
            needs.update(_plugin_of(control) for control in widget_controls(w))
    for where, what, actions in lists:
        for a in actions:
            needs.add(_plugin_of(a.get("do")))
            if _review(a, have):
                review.append({"page": where, "item": what, "action": str(a.get("do") or "")})
    review += [{"page": page.get("name") or "", "item": w.get("label") or w.get("type", ""), "action": str(w.get("type", ""))}
               for page in pages for w in tiles.of(page) if _review_widget(w, host)]
    review += [{"page": "", "item": f"api.{a['name']}", "action": f"{a.get('method') or 'GET'} {urlsplit(str(a['url'])).netloc}"}
               for a in apis]
    builtin = {p.id for p in host.plugins.values() if p.builtin and host.enabled(p)}
    needs -= builtin | {""}
    return {
        "name": str(profile.get("name") or i18n.t("core.imported_profile"))[:60],
        "pages": [{"name": str(p.get("name") or ""), "widgets": len(p.get("widgets") or [])} for p in pages],
        "sequences": [str(s.get("name") or "") for s in sequences],
        "automations": len(automations), "apis": [str(a["name"]) for a in apis],
        "requires": sorted(needs), "missing": sorted(needs - have),
        "review": review[:100], "legacy": data.get("format") != FORMAT,
    }


def apply(cfg, data, host):
    profile, pages, sequences, automations, apis = _read(data)
    taken, renamed = {a.get("name") for a in cfg.get("apis", [])}, {}
    for api in apis:
        name = base = re.sub(r"\W", "_", api["name"])[:60] or "api"
        for i in range(2, 1000):
            if name not in taken:
                break
            name = f"{base}_{i}"
        taken.add(name)
        if name != api["name"]:
            renamed[api["name"]] = name
        api.update(id=new_id(), name=name, enabled=False, review=True)
    if renamed:
        swap = lambda m: f"api.{renamed.get(m.group(1), m.group(1))}"
        pages, sequences, automations = json.loads(API_REF.sub(swap, json.dumps([pages, sequences, automations], ensure_ascii=False)))
        for a in _runs(pages, sequences, automations):
            a["source"] = renamed.get(a["source"], a["source"])
    have = _available(host)
    seq_ids = {}
    for seq in sequences:
        seq_ids[seq.get("id")] = new_id()
    for seq in sequences:
        seq["id"] = seq_ids[seq.get("id")]
        seq["actions"] = seq.get("actions") if isinstance(seq.get("actions"), list) else []

    marked = []

    def mark(actions):
        for a in walk(actions):
            if a.get("do") == "flow.call":
                a["sequence"] = seq_ids.get(a.get("sequence"), a.get("sequence"))
            if _review(a, have):
                a["off"] = True
                a["review"] = True
                marked.append(a)

    old_ids = [page.get("id") for page in pages]
    page_ids = []
    for page in pages:
        page["id"] = new_id()
        page_ids.append(page["id"])
        page.pop("layouts", None)
        page["widgets"] = [w for w in page.get("widgets") or [] if isinstance(w, dict)]
        for w in tiles.of(page):
            w["id"] = new_id()
            w.pop("review", None)
            if _review_widget(w, host):
                w["review"] = True
                marked.append(w)
            for key in GESTURES:
                mark(w.get(key))
    for seq in sequences:
        mark(seq["actions"])
    for auto in automations:
        auto["id"] = new_id()
        auto["enabled"] = False
        auto["review"] = True
        mark(auto.get("actions"))
    new = {"id": new_id(), "name": str(profile.get("name") or i18n.t("core.imported_profile"))[:60],
           "icon": str(profile.get("icon") or "layers")[:40], "pages": page_ids,
           **{k: [str(a).lower()[:120] for a in profile.get(k) or [] if isinstance(a, str)][:20] for k in ("apps", "exclude")},
           "anyFullscreen": profile.get("anyFullscreen") is True, "immersive": profile.get("immersive") is True,
           "trigger": profile_trigger(profile), **{k: profile[k] for k in ("only", "when") if isinstance(profile.get(k), dict)}, **({"hold": profile["hold"]} if "hold" in profile else {}),
           **{k: profile[k] for k in ("from", "to", "days") if k in profile},
           **({"review": True} if marked or apis else {})}
    default = profile.get("defaultPage")
    if default and default in old_ids:
        new["defaultPage"] = page_ids[old_ids.index(default)]
    cfg["pages"] += pages
    cfg.setdefault("sequences", []).extend(sequences)
    cfg.setdefault("automations", []).extend(automations)
    cfg.setdefault("apis", []).extend({k: a[k] for k in (*API_KEYS, "id", "enabled", "review", "todo") if k in a} for a in apis)
    cfg.setdefault("profiles", []).append(new)
    return new["id"]

"""Exporting a profile, importing one, and which of its actions the owner has to review first."""
import copy
import json
import re
import time
from urllib.parse import urlsplit

from ..core import i18n
from . import tiles
from .deck import NAV, migrate_games, migrate_http, new_id, profile_trigger, walk, widget_controls
from ..core.logic import starts

FORMAT = "dashhub.profile"
VERSION = 1
MAX_PAGES = 30
MAX_WIDGETS = 400
MAX_AUTOMATIONS = 100
SENSITIVE = {"windows.command", "windows.open", "windows.app", "windows.power", "windows.lock", "windows.sleep", "windows.close_window",
             "windows.recycle", "windows.shortcut", "keyboard.text", "keyboard.hotkey", "bthid.text", "bthid.keys", "network.wake", "youtube.chat",
             "twitch.chat", "twitch.announce", "twitch.raid", "twitch.ad", "twitch.shoutout", "twitch.title", "twitch.category",
             "docker.power", "proxmox.power", "nas.power", "printers.job",
             "windows.window_focus", "windows.layout_restore", "windows.layout_delete",
             "twitch.moderate", "kick.chat", "kick.moderate", "kick.title", "kick.category", "kick.add_reward", "kick.reward",
             "youtube.moderate", "youtube.title",
             "arr.drop", "arr.search_missing", "torrents.remove", "torrents.add", "todoist.add",
             "gitlab.run", "gitlab.retry", "gitlab.cancel", "gitlab.control", "gitlab.todos_done",
             "forgejo.run", "forgejo.rerun", "forgejo.cancel", "forgejo.control", "forgejo.notes_read",
             "jira.move", "jira.assign", "linear.move", "linear.priority", "linear.assign"}
SENSITIVE_PLUGINS = {"homeassistant", "googlehome", "mqtt"}
# The sensitive actions that stop or delete something: a new button for one of them asks before it runs.
ASK_FIRST = {"windows.power", "windows.sleep", "windows.close_window", "windows.recycle", "windows.layout_delete",
             "nas.power", "printers.job", "torrents.remove", "gitlab.run", "gitlab.cancel", "forgejo.run", "forgejo.cancel"}
# All that an imported automation may do by itself. SENSITIVE is about a button, that a person taps.
UNATTENDED = {*(f"flow.{k}" for k in ("delay", "if", "repeat", "set", "call", "automation", "stop_automation", "notify", "desktop_message", "pc_notify",
                                      "page", "next_page", "prev_page", "profile", "profile_on", "profile_off")),
              "sound.play", "timer.set", "brightness.set", "media.toggle", "media.next", "media.prev", "windows.mute", "windows.volume_step"}
MAX_DEPTH = 100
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
# The messages a screen shows, as public as the label of a button. An address or a long code in one still leaves it out.
MESSAGES = {"flow.notify", "flow.pc_notify", "flow.desktop_message"}
LONG_CODE = re.compile(r"(?=\S*\d)[\w+/=-]{16,}")
ADDRESS = re.compile(r"://|\b\d{1,3}(?:\.\d{1,3}){3}\b")
PATH_ROOT = re.compile(r'"path": "(\w+)\.')
# The block a Custom HTML page declares its needs in, read the way apps/ui/src/widgets/htmlManifest.ts does.
OPENER = re.compile(r"<script\b([^>]{0,300})>", re.I)
CLOSER = re.compile(r"</script\s*>", re.I)
MANIFEST_ID = re.compile(r"""(?:^|\s)id\s*=\s*(["']?)dashhub\1(?:\s|$)""", re.I)
SYSTEMS = ("windows", "macos", "linux")
EXTENSION = re.compile(r"[a-z][a-z0-9_]{1,39}")
TIMER_REF = re.compile(r"\btimer\.(\w+)")
# The actions that name a page, a profile, a sequence, an automation or a widget by its id.
REFS = {"flow.page": "page", "flow.profile_on": "profile", "flow.profile_off": "profile", "flow.call": "sequence",
        "flow.automation": "automation", "flow.stop_automation": "automation", "timer.set": "widget"}


def _plugin_of(do):
    return str(do or "").split(".")[0]


def _html_manifest(widget):
    code = widget.get("html")
    if widget.get("type") == "html" and isinstance(code, str):
        for m in OPENER.finditer(code):
            if MANIFEST_ID.search(m[1]) and "application/json" in m[1].lower():
                end = CLOSER.search(code, m.end())
                try:
                    data = json.loads(code[m.end():end.start()]) if end else None
                except (ValueError, RecursionError):
                    data = None
                return data if isinstance(data, dict) else {}
    return {}


def declared_needs(widget):
    lists = [v for v in (widget.get("needs"), _html_manifest(widget).get("requires")) if isinstance(v, list)]
    return {i for ids in lists for i in ids if isinstance(i, str) and EXTENSION.fullmatch(i)}


def declared_systems(widget):
    for given in (widget.get("os"), _html_manifest(widget).get("os")):
        if found := {s for s in SYSTEMS if isinstance(given, list) and s in given}:
            return found
    return set(SYSTEMS)


def listing(widget):
    code = _html_manifest(widget)
    summary, tags = widget.get("summary") or code.get("summary"), widget.get("tags") or code.get("tags")
    summary = " ".join(summary.split())[:200] if isinstance(summary, str) else ""
    tags = tags.split(",") if isinstance(tags, str) else tags if isinstance(tags, list) else []
    tags = list(dict.fromkeys(t.strip().lower()[:24] for t in tags if isinstance(t, str) and t.strip()))[:8]
    return {**({"summary": summary} if summary else {}), **({"tags": tags} if tags else {})}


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


def _shown(text):
    # A value in braces is read on the deck that shows the message.
    plain = re.sub(r"\{[^{}]*\}", "", text) if isinstance(text, str) else ""
    return isinstance(text, str) and not ADDRESS.search(plain) and not LONG_CODE.search(plain)


def _share_action(action, fields):
    """Keeps what shapes the action. Free text, which may hold a password or a token, is left for the owner to type again."""
    known = fields.get(action.get("do"))
    todo = []
    action.pop("review", None)
    if str(action.get("do")).startswith("flow.") and "screens" in action:
        # The others are addresses of this network.
        everyone = [s for s in action.pop("screens") or [] if isinstance(s, dict) and s.get("value") == "all"]
        if everyone:
            action["screens"] = [{"value": "all", "label": str(everyone[0].get("label") or "")[:80]}]
    for key in [k for k in action if k not in ("do", "off", "todo")]:
        kind = known.get(key) if known is not None else None
        if key in NESTED or (kind is not None and kind not in FREE_TEXT and kind != "json"):
            continue
        if kind == "json" and isinstance(action[key], list):
            for inner in walk(action[key]):
                _share_action(inner, fields)
            continue
        if action.get("do") in MESSAGES and key in ("title", "body") and _shown(action[key]):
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


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _conds(conds):
    out = []
    for c in conds if isinstance(conds, list) else []:
        if not isinstance(c, dict):
            continue
        kept = {k: c[k] for k in ("path", "op", "join", "link") if isinstance(c.get(k), str)}
        value = c.get("value")
        if isinstance(value, (str, int, float)) and not ADDRESS.search(str(value)):
            kept["value"] = value
        if isinstance(c.get("conds"), list):
            kept["conds"] = _conds(c["conds"])
        out.append(kept)
    return out


def _trigger(raw):
    raw = raw if isinstance(raw, dict) else {}
    out = {k: raw[k] for k in ("kind", "at", "join", "path", "timer", "keys", "button") if isinstance(raw.get(k), str)}
    out.update({k: raw[k] for k in ("every", "hold", "count") if _is_number(raw.get(k))})
    if isinstance(raw.get("days"), list):
        out["days"] = [d for d in raw["days"] if _is_number(d)]
    if "conds" in raw:
        out["conds"] = _conds(raw["conds"])
    return out


def _dicts(value):
    return [copy.deepcopy(x) for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def _automation(auto):
    """Only what shapes an automation: that its author turned it off stays, whether it was checked and any key not listed are left out."""
    out = {k: auto[k] for k in ("id", "name") if isinstance(auto.get(k), str) and auto[k]}
    if auto.get("enabled") is False:
        out["enabled"] = False
    out["trigger"] = _trigger(auto.get("trigger"))
    if also := [_trigger(t) for t in _dicts(auto.get("also"))]:
        out["also"] = also
    out["actions"] = _dicts(auto.get("actions"))
    only, repeat, tell = (auto.get(k) if isinstance(auto.get(k), dict) else {} for k in ("only", "repeat", "tell"))
    if only:
        out["only"] = {"conds": _conds(only.get("conds")), "join": "or" if only.get("join") == "or" else "and"}
    if isinstance(repeat.get("mode"), str):
        out["repeat"] = {"mode": repeat["mode"], **({"pause": repeat["pause"]} if _is_number(repeat.get("pause")) else {}),
                         **({"conds": _conds(repeat["conds"]), "join": "or" if repeat.get("join") == "or" else "and"} if "conds" in repeat else {})}
    if kept := {**({"screens": True} if tell.get("screens") is True else {}), **{k: tell[k] for k in ("pc", "text") if isinstance(tell.get(k), str)}}:
        out["tell"] = kept
    if _is_number(auto.get("cooldown")):
        out["cooldown"] = auto["cooldown"]
    return out


def _sees(auto):
    """A Vision automation reads the screen of the PC it was made on, with a permission given there."""
    text = json.dumps(auto, default=str)
    return '"vision":' in text or any(t.get("kind") == "vision" for t in starts(auto))


def _reached(actions, sequences, automations):
    """The actions and those of the sequences and automations they start."""
    queue, seen = list(walk(actions)), set()
    for action in queue:
        yield action
        kind = {"flow.call": "sequence", "flow.automation": "automation"}.get(action.get("do"))
        target = (kind, str(action.get(kind)))
        if kind and target not in seen:
            seen.add(target)
            queue += [a for x in (sequences if kind == "sequence" else automations) if str(x.get("id")) == target[1] and isinstance(x.get("actions"), list) for a in walk(x["actions"])]


def _held(auto, sequences, automations, have):
    """Whether an imported automation waits for approval instead of running by itself. One that stops every other, or that
    fetches an address its author chose, waits too."""
    return any(_review(a, have) or a.get("do") not in UNATTENDED or a["do"] == "flow.stop_automation" and not a.get("automation")
               or a["do"] == "sound.play" and a.get("sound") == "url"
               for a in _reached(auto["actions"], sequences, automations))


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
    sequences, automations = {s["id"]: s for s in cfg.get("sequences", [])}, {a["id"]: a for a in cfg.get("automations", []) if a.get("id") and not _sees(a)}
    wanted, started = set(), set()

    def calls(actions):
        for a in walk(actions):
            key, known, found = ("sequence", sequences, wanted) if a.get("do") == "flow.call" else ("automation", automations, started)
            if a.get("do") in ("flow.call", "flow.automation") and a.get(key) in known and a[key] not in found:
                found.add(a[key])
                calls(known[a[key]]["actions"])

    for page in pages:
        for widget in tiles.of(page):
            calls([a for key in GESTURES for a in widget.get(key) or []])
    calls([{"do": "flow.automation", "automation": aid} for aid in (profile.get("automations", []) if profile else automations)])
    calls([{"do": "flow.call", "sequence": sid} for sid in (profile.get("sequences", []) if profile else sequences)])
    autos = [_automation(a) for aid, a in automations.items() if aid in started]
    for auto in autos:
        if not _shown(auto.get("tell", {}).get("text", "")):
            del auto["tell"]["text"]
    chosen = copy.deepcopy([s for s in cfg.get("sequences", []) if s["id"] in wanted])
    needs = set()
    for page in pages:
        page.pop("layouts", None)
        page["widgets"] = [activity_share(w, export=True) for w in page["widgets"]]
        for widget in tiles.of(page):
            if "." in widget.get("type", ""):
                needs.add(_plugin_of(widget["type"]))
            needs.update(_plugin_of(control) for control in widget_controls(widget))
            needs |= declared_needs(widget)
            for a in _widget_actions(widget):
                needs.add(_plugin_of(a.get("do")))
                _share_action(a, fields)
    for item in [*chosen, *autos]:
        for a in walk(item["actions"]):
            needs.add(_plugin_of(a.get("do")))
            _share_action(a, fields)
    needs.update(set(PATH_ROOT.findall(json.dumps(autos))) & set(host.plugins))
    builtin = {p.id for p in host.plugins.values() if p.builtin}
    return {
        "format": FORMAT, "version": VERSION, "exported": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "profile": {**{k: profile[k] for k in ("id", "name", "icon", "apps", "exclude", "anyFullscreen")}, "trigger": profile_trigger(profile),
                    **{k: profile[k] for k in ("from", "to", "days", "hold", *NAV) if k in profile},
                    **{k: {**profile[k], "conds": _conds(profile[k].get("conds"))} for k in ("only", "when") if isinstance(profile.get(k), dict)},
           "defaultPage": profile.get("defaultPage"), "automations": [a.get("id") for a in autos], "sequences": [s["id"] for s in chosen]}
        if profile else {"name": i18n.t("core.all_pages"), "icon": "layers", "apps": [], "trigger": "manual",
                         "automations": [a.get("id") for a in autos], "sequences": [s["id"] for s in chosen]},
        "pages": pages, "sequences": chosen, "automations": autos, "apis": _apis_used(cfg, [pages, chosen, autos]), "requires": sorted(needs - builtin - {""}),
    }


def _too_deep(data):
    level = [data]
    for _ in range(MAX_DEPTH):
        level = [v for x in level if isinstance(x, (dict, list)) for v in (x.values() if isinstance(x, dict) else x)]
        if not level:
            return False
    return True


def _read(data):
    if not isinstance(data, dict):
        raise ValueError(i18n.t("core.this_file_isnt_a_dashhub_profile"))
    if _too_deep(data):
        raise ValueError(i18n.t("core.this_file_is_too_large"))
    if data.get("format") == FORMAT:
        if not isinstance(data.get("version"), int) or data["version"] > VERSION:
            raise ValueError(i18n.t("core.this_profile_comes_from_a_newer"))
        profile = data.get("profile") if isinstance(data.get("profile"), dict) else {}
    elif isinstance(data.get("pages"), list):
        profile = {}
    else:
        raise ValueError(i18n.t("core.this_file_isnt_a_dashhub_profile"))
    pages = [p for p in data.get("pages") or [] if isinstance(p, dict) and isinstance(p.get("widgets", []), list)]
    if not pages:
        raise ValueError(i18n.t("core.this_file_has_no_page"))
    if len(pages) > MAX_PAGES or sum(1 for p in pages for _ in tiles.of(p)) > MAX_WIDGETS:
        raise ValueError(i18n.t("core.this_file_is_too_large"))
    sequences = [s for s in data.get("sequences") or [] if isinstance(s, dict)]
    automations = [_automation(a) for a in _dicts(data.get("automations"))[:MAX_AUTOMATIONS] if not _sees(a)]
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
    lists += [("", s.get("name") or "", list(walk(s.get("actions")))) for s in [*sequences, *automations]]
    needs.update(set(PATH_ROOT.findall(json.dumps(automations))) & {*host.plugins, *(r for r in data.get("requires") or [] if isinstance(r, str))})
    for page in pages:
        for w in tiles.of(page):
            if "." in str(w.get("type", "")):
                needs.add(_plugin_of(w["type"]))
            needs.update(_plugin_of(control) for control in widget_controls(w))
            needs |= declared_needs(w)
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
        "automations": [{"name": str(a.get("name") or i18n.t("core.automation"))[:80], "sensitive": _held(a, sequences, automations, have)} for a in automations],
        "apis": [str(a["name"]) for a in apis],
        "requires": sorted(needs), "missing": sorted(needs - have),
        "review": review[:100], "legacy": data.get("format") != FORMAT,
    }


def apply(cfg, data, host, automations=False):
    """`automations` turns on those of the file, except the ones holding something to approve."""
    profile, pages, sequences, autos, apis = _read(data)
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
        pages, sequences, autos = json.loads(API_REF.sub(swap, json.dumps([pages, sequences, autos], ensure_ascii=False)))
        for a in _runs(pages, sequences, autos):
            a["source"] = renamed.get(a["source"], a["source"])
    have = _available(host)
    ids = {"page": {}, "widget": {}, "sequence": {}, "automation": {}, "profile": {}}

    def renew(kind, item):
        old, item["id"] = item.get("id"), new_id()
        if isinstance(old, str) and old:
            ids[kind][old] = item["id"]

    held = [_held(a, sequences, autos, have) for a in autos]
    for page in pages:
        renew("page", page)
        page.pop("layouts", None)
        page["widgets"] = [w for w in page.get("widgets") or [] if isinstance(w, dict)]
        for w in tiles.of(page):
            renew("widget", w)
    for seq in sequences:
        renew("sequence", seq)
        seq["actions"] = seq.get("actions") if isinstance(seq.get("actions"), list) else []
    for auto in autos:
        renew("automation", auto)
    pid = new_id()
    if isinstance(profile.get("id"), str):
        ids["profile"][profile["id"]] = pid

    marked = []

    def mark(actions):
        for a in walk(actions):
            kind = REFS.get(a.get("do"))
            if kind and isinstance(ref := a.get(kind), str) and ref:
                # A sequence or automation the file does not hold must not reach one of this deck.
                a[kind] = ids[kind].get(ref, "-" if kind in ("sequence", "automation") else ref)
            if _review(a, have):
                a["off"] = True
                a["review"] = True
                marked.append(a)

    for page in pages:
        for w in tiles.of(page):
            w.pop("review", None)
            if _review_widget(w, host):
                w["review"] = True
                marked.append(w)
            for key in GESTURES:
                mark(w.get(key))
    for seq in sequences:
        mark(seq["actions"])
    for auto, waits in zip(autos, held):
        wanted = automations and auto.get("enabled") is not False
        auto["enabled"] = wanted and not waits
        if not auto["enabled"]:
            auto["review"] = True
        if wanted and waits:
            auto["onApproval"] = True
        for trigger in starts(auto):
            if trigger.get("timer"):
                trigger["timer"] = ids["widget"].get(trigger["timer"], trigger["timer"])
        mark(auto["actions"])
    new = {"id": pid, "name": str(profile.get("name") or i18n.t("core.imported_profile"))[:60],
           "icon": str(profile.get("icon") or "layers")[:40], "pages": [p["id"] for p in pages],
           **{k: [str(a).lower()[:120] for a in profile.get(k) or [] if isinstance(a, str)][:20] for k in ("apps", "exclude")},
           "anyFullscreen": profile.get("anyFullscreen") is True,
           "trigger": profile_trigger(profile), **{k: profile[k] for k in ("only", "when") if isinstance(profile.get(k), dict)}, **({"hold": profile["hold"]} if "hold" in profile else {}),
           **{k: profile[k] for k in ("from", "to", "days", "immersive", *NAV) if k in profile},
           **({"automations": [a["id"] for a in autos]} if autos else {}),
           **({"sequences": [s["id"] for s in sequences]} if sequences else {}),
           **({"review": True} if marked or apis or any(a.get("onApproval") for a in autos) else {})}
    default = profile.get("defaultPage")
    if isinstance(default, str) and default in ids["page"]:
        new["defaultPage"] = ids["page"][default]
    # The state of a timer is read under the id of its widget.
    retime = lambda m: f"timer.{ids['widget'].get(m.group(1), m.group(1))}"
    pages, sequences, autos, new = json.loads(TIMER_REF.sub(retime, json.dumps([pages, sequences, autos, new], ensure_ascii=False)))
    cfg["pages"] += pages
    cfg.setdefault("sequences", []).extend(sequences)
    cfg.setdefault("automations", []).extend(autos)
    cfg.setdefault("apis", []).extend({k: a[k] for k in (*API_KEYS, "id", "enabled", "review", "todo") if k in a} for a in apis)
    cfg.setdefault("profiles", []).append(new)
    return pid

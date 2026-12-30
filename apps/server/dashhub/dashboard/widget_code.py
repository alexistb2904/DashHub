import copy
import json
import re

from ..core import i18n
from . import profiles, tiles
from .deck import new_id, widget_controls

FORMAT = "dashhub_widget"
VERSION = 1
MAX_BYTES = 256 * 1024
MAX_ACTIONS = 32
CORE = {"button", "slider", "clock", "worldclock", "gallery", "stack", "video", "timer", "pomodoro", "value", "gauge", "graph", "stat",
        "linechart", "barchart", "piechart", "ranking", "funnel", "heatmap", "goal", "rings", "table", "timeline",
        "statusgrid", "text", "web", "html"}
# grants and refused are the owner's answers to what a shared page asks for: code that carried them would answer for its next owner.
# soundWhere names one of the owner's speakers or screens, by its address.
DROP = ("id", "x", "y", "machine", "review", "off", "shared", "allow", "share", "grants", "refused", "soundWhere", "anyway")
# A Custom HTML page presses its actions without a tap: this one copies the PC's clipboard into the state, where the page that asked would read it.
HOLD = {"clipboard.read"}
COLORS = ("bg", "textColor", "iconColor", "bgOn", "textColorOn", "iconColorOn", "accent")
# A colour is pasted into the tile's style: only colour syntax, never url() or image(), which would reach the network.
COLOR = re.compile(r"[#\w\s.,%()/+-]{1,80}")
FETCHES = re.compile(r"(url|image|image-set|src|var)\s*\(", re.I)
# The addresses a shared widget names, shown before it is added: whoever adds it decides whether to trust them.
ADDRESS = re.compile(r"""(?:\b(?:https?|wss?):)?//[^\s"'`<>()\\]{3,300}""", re.I)


def _addresses(item):
    found = []
    if item["type"] == "html" and isinstance(item.get("html"), str):
        found += [m.group(0).rstrip(".,;") for m in ADDRESS.finditer(item["html"])]
    if item["type"] == "web" and isinstance(item.get("url"), str) and item["url"].strip():
        found.append(item["url"].strip()[:300])
    return found


def _needs(widget, host):
    needs = set()
    for item in tiles.of({"widgets": [widget]}):
        if "." in str(item.get("type", "")):
            needs.add(profiles._plugin_of(item["type"]))
        needs.update(profiles._plugin_of(control) for control in widget_controls(item))
        needs.update(profiles._plugin_of(a.get("do")) for a in profiles._widget_actions(item))
        needs |= profiles.declared_needs(item)
    builtin = {p.id for p in host.plugins.values() if p.builtin}
    return sorted(needs - builtin - {""})


def export(widget, host, name=None):
    if not isinstance(widget, dict) or not isinstance(widget.get("type"), str) or widget["type"] == "dial":
        raise ValueError(i18n.t("core.widget_code_invalid"))
    out = profiles.activity_share(copy.deepcopy(widget), export=True)
    fields = profiles._action_fields(host)
    for item in tiles.of({"widgets": [out]}):
        for key in DROP:
            item.pop(key, None)
        for a in profiles._widget_actions(item):
            a.pop("off", None)
            a.pop("review", None)
            known = fields.get(a.get("do"))
            if known is None or profiles._sensitive(a.get("do")) or "secret" in known.values():
                profiles._share_action(a, fields)
    label = name if isinstance(name, str) and name.strip() else out.get("label") or out["type"]
    works = set(profiles.SYSTEMS).intersection(*(profiles.declared_systems(item) for item in tiles.of({"widgets": [out]})))
    return {FORMAT: VERSION, "name": str(label)[:60], "widget": out, "needs": _needs(out, host), **(profiles.listing(out) if out["type"] == "html" else {}),
            **({"os": [s for s in profiles.SYSTEMS if s in works]} if len(works) < len(profiles.SYSTEMS) else {})}


def _read(code):
    if isinstance(code, str):
        if len(code.encode()) > MAX_BYTES:
            raise ValueError(i18n.t("core.widget_code_too_large"))
        try:
            code = json.loads(code)
        except ValueError:
            raise ValueError(i18n.t("core.widget_code_invalid")) from None
    elif len(json.dumps(code, ensure_ascii=False).encode()) > MAX_BYTES:
        raise ValueError(i18n.t("core.widget_code_too_large"))
    if not isinstance(code, dict) or FORMAT not in code:
        raise ValueError(i18n.t("core.widget_code_invalid"))
    version = code[FORMAT]
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise ValueError(i18n.t("core.widget_code_invalid"))
    if version > VERSION:
        raise ValueError(i18n.t("core.widget_code_newer"))
    widget = code.get("widget")
    if not isinstance(widget, dict) or not isinstance(widget.get("type"), str):
        raise ValueError(i18n.t("core.widget_code_invalid"))
    return copy.deepcopy(widget)


def _known(wtype, host):
    return wtype in CORE or ("." in wtype and host.widget_meta(wtype) is not None)


def _dicts(value):
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def safe_color(value):
    return isinstance(value, str) and bool(COLOR.fullmatch(value)) and not FETCHES.search(value)


def _safe_colors(item):
    held = [(item, COLORS), *((look.get("style"), COLORS) for look in _dicts(item.get("looks"))), *((rule, ("color",)) for rule in _dicts(item.get("rules")))]
    for holder, keys in held:
        if not isinstance(holder, dict):
            continue
        for key in keys:
            if key in holder and not safe_color(holder[key]):
                del holder[key]
    if isinstance(item.get("palette"), list):
        item["palette"] = [c for c in item["palette"] if safe_color(c)][:12]
    for key in ("colors", "steps"):
        if key in item:
            item[key] = [row for row in _dicts(item[key]) if safe_color(row.get("color"))][:50]


def check(code, host):
    try:
        widget = _read(code)
    except RecursionError:
        raise ValueError(i18n.t("core.widget_code_invalid")) from None
    # Only a stack holds widgets, and never a stack or a dial: what the checks below do not reach must not stay in the code.
    kids = widget.pop("children", None)
    if widget["type"] == tiles.STACK:
        widget["children"] = [c for c in _dicts(kids) if isinstance(c.get("type"), str) and c["type"] not in (tiles.STACK, "dial")]
        for child in widget["children"]:
            child.pop("children", None)
    for item in tiles.of({"widgets": [widget]}):
        if not _known(item["type"], host):
            if "." in item["type"]:
                raise ValueError(i18n.t("core.widget_code_needs_extension", name=profiles._plugin_of(item["type"])))
            raise ValueError(i18n.t("core.widget_code_unknown_type", type=item["type"][:40]))
    for key in ("w", "h"):
        size = widget.get(key)
        widget[key] = min(max(size, 1), 24) if isinstance(size, int) and not isinstance(size, bool) else 2
    have = profiles._available(host)
    review, html, addresses, declared = [], False, [], set()
    for item in tiles.of({"widgets": [widget]}):
        for key in DROP:
            item.pop(key, None)
        item["id"] = new_id()
        _safe_colors(item)
        if profiles._review_widget(item, host):
            item["review"] = True
            review.append(item["type"])
        for a in profiles._widget_actions(item):
            a.pop("review", None)
            if profiles._review(a, have) or a.get("do") in HOLD:
                a["off"] = True
                a["review"] = True
                review.append(str(a.get("do") or ""))
        declared |= profiles.declared_needs(item)
        if item["type"] == "html":
            item["shared"] = True
            html = True
        # A page address filled from the deck's readings would send them to whoever wrote the code.
        if item["type"] == "web" and isinstance(item.get("url"), str):
            item["url"] = item["url"].replace("{", "").replace("}", "")
        addresses += _addresses(item)
    return {"widget": widget, "review": review[:100], "missing": sorted((declared | set(_needs(widget, host))) - have), "html": html,
            "addresses": list(dict.fromkeys(addresses))[:50]}


def review_actions(actions, host):
    try:
        if not isinstance(actions, list) or len(json.dumps(actions, ensure_ascii=False).encode()) > MAX_BYTES:
            raise ValueError(i18n.t("core.widget_code_invalid"))
        item = {"actions": copy.deepcopy([a for a in actions if isinstance(a, dict) and isinstance(a.get("do"), str)][:MAX_ACTIONS])}
        have, review = profiles._available(host), []
        for a in profiles._widget_actions(item):
            a.pop("review", None)
            if profiles._review(a, have) or a.get("do") in HOLD:
                a["off"] = True
                a["review"] = True
                review.append(str(a.get("do") or ""))
    except (RecursionError, TypeError):
        raise ValueError(i18n.t("core.widget_code_invalid")) from None
    return {"actions": item["actions"], "review": review[:100]}

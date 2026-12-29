"""What a linked PC says it offers (its actions, its levels, its extensions and their answers), cleaned before the server uses it."""
import base64
import binascii
import json
import re

from ..core.paths import FOLDERS
from ..extensions import market
from . import permissions, relay

ICON = re.compile(r"[a-z0-9-]{1,40}")
MAX_ACTIONS = 400
# Names a PC's extension may not take: the server's own.
RESERVED = {"flow", "sound", "system", "timer", "timers", "feeds", "brightness", "windows", "keyboard", "mouse", "server", "vars",
            "states", "clock", *permissions.NEVER_PLUGINS}
WIDGET_TYPE = re.compile(r"[a-z][a-z0-9_]{1,39}\.[A-Za-z0-9_-]{1,60}")
MAX_EXTENSIONS, MAX_EXT_WIDGETS, MAX_EXT_PRESETS, MAX_EXT_BYTES = 64, 40, 60, 512_000
MAX_B64 = (relay.MAX_BYTES + 2) // 3 * 4


def _field(field):
    if not isinstance(field, dict) or not isinstance(field.get("key"), str):
        return None
    keep = ("key", "label", "kind", "default", "help", "placeholder", "min", "max", "step", "multi", "unit", "choices", "advanced",
            "fields", "plus", "minus", "zero", "url", "suggest", "showIf", "hideIf", "when")
    out = {k: field[k] for k in keep if k in field}
    out.setdefault("kind", "text")
    out.setdefault("label", out["key"])
    # The server's manifest and the catalogue sent to the other PCs unpack these: one PC's odd shape must not break them for all.
    if "choices" in out:
        out["choices"] = [c for c in out["choices"] if isinstance(c, list) and c] if isinstance(out["choices"], list) else []
    if isinstance(out.get("fields"), list):
        out["fields"] = [f for f in map(_field, out["fields"]) if f]
    else:
        out.pop("fields", None)
    return out


def clean_catalog(items):
    out = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or "." not in item["id"] or len(item["id"]) > 80:
            continue
        right = item.get("right") if item.get("right") in permissions.RIGHTS else permissions.right_for(item["id"])
        if right is None:
            continue
        out.append({"id": item["id"], "label": str(item.get("label") or item["id"])[:120], "right": right,
                    "group": str(item.get("group") or "")[:60], "icon": item["icon"] if ICON.fullmatch(str(item.get("icon") or "")) else None,
                    "short": str(item["short"])[:60] if item.get("short") else None,
                    "active": str(item["active"])[:120] if item.get("active") else None, "select": bool(item.get("select")),
                    "fields": [f for f in map(_field, item.get("fields") or []) if f]})
        if len(out) >= MAX_ACTIONS:
            break
    return out


def clean_levels(items):
    out = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or "." not in item["id"] or len(item["id"]) > 80:
            continue
        right = permissions.right_for(item["id"])
        if right is None:
            continue
        text = lambda key: str(item[key])[:120] if isinstance(item.get(key), str) and item[key] else None  # noqa: E731
        out.append({"id": item["id"], "label": str(item.get("label") or item["id"])[:120], "right": right,
                    "icon": item["icon"] if ICON.fullmatch(str(item.get("icon") or "")) else None,
                    "value": text("value"), "muted": text("muted"), "tap": text("tap"), "pool": text("pool"), "fields": [f for f in map(_field, item.get("fields") or []) if f]})
        if len(out) >= MAX_ACTIONS:
            break
    return out


def _words(value, cap=20):
    return [str(w)[:120] for w in value[:cap] if isinstance(w, str)] if isinstance(value, list) else []


def _size(value):
    return len(json.dumps(value, ensure_ascii=False))


def _icon(value):
    return value if isinstance(value, str) and ICON.fullmatch(value) else None


def _box(value, low=1, high=24):
    return min(max(value, low), high) if isinstance(value, int) and not isinstance(value, bool) else None


def _smuggles(value, pid, depth=0):
    if depth > 12:
        return True
    if isinstance(value, dict):
        if value.get("type") in ("html", "web"):
            return True
        if any(key in value and not str(value[key]).startswith(pid + ".") for key in ("do", "control")):
            return True
        return any(_smuggles(v, pid, depth + 1) for v in value.values())
    return isinstance(value, list) and any(_smuggles(v, pid, depth + 1) for v in value)


def _ext_widget(pid, w):
    if not isinstance(w, dict) or not isinstance(w.get("type"), str) or not w["type"].startswith(pid + ".") or not WIDGET_TYPE.fullmatch(w["type"]):
        return None
    out = {"type": w["type"], "label": str(w.get("label") or w["type"])[:120], "icon": _icon(w.get("icon")),
           "w": _box(w.get("w")) or 2, "h": _box(w.get("h")) or 2, "fields": [f for f in map(_field, w.get("fields") or []) if f],
           "needs": _words(w.get("needs")), "keywords": _words(w.get("keywords")), **_section(w)}
    if "may" in w:
        out["may"] = [m for m in _words(w.get("may"), 100) if m.startswith(pid + ".")]
    return out


def _kin(pid, kind):
    """A ready-made widget is the extension's own, or one of an extension bundled in the same folder (a launcher's game library)."""
    owner, dot, _ = kind.partition(".")
    return bool(dot) and (owner == pid or (pid in FOLDERS and FOLDERS.get(owner) == FOLDERS[pid]))


def _section(x):
    return {"section": str(x["section"])[:120]} if x.get("section") else {}


def _ext_preset(pid, x):
    widget = x.get("widget") if isinstance(x, dict) else None
    kind = str(widget.get("type") or "") if isinstance(widget, dict) else ""
    if (kind not in ("button", "slider") and not _kin(pid, kind)) or _smuggles(widget, pid):
        return None
    return {"label": str(x.get("label") or pid)[:120], "icon": _icon(x.get("icon")),
            "kind": x["kind"] if x.get("kind") in ("button", "slider", "widget") else "widget", "keywords": _words(x.get("keywords")), **_section(x), "widget": widget}


def clean_extensions(items, reserved=(), notes=None):
    """The extensions a PC offers, kept to data the server's editor and screens can show as text. Never code."""
    notes = notes if notes is not None else []
    items = items if isinstance(items, list) else []
    if _size(items) > MAX_EXT_BYTES:
        notes.append("too_large")
        return []
    out, seen = [], set()
    for item in items:
        pid = item.get("id") if isinstance(item, dict) else None
        if not isinstance(pid, str) or not market.SLUG.fullmatch(pid) or pid in RESERVED or pid in reserved or pid in seen:
            notes.append(f"refused {str(pid)[:40]}")
            continue
        seen.add(pid)
        raw_widgets, raw_presets = (v if isinstance(v, list) else [] for v in (item.get("widgets"), item.get("presets")))
        widgets = [w for w in (_ext_widget(pid, w) for w in raw_widgets) if w]
        presets = [x for x in (_ext_preset(pid, x) for x in raw_presets) if x]
        if len(widgets) > MAX_EXT_WIDGETS or len(presets) > MAX_EXT_PRESETS or len(widgets) + len(presets) < len(raw_widgets) + len(raw_presets):
            notes.append(f"trimmed {pid}")
        version = item.get("version")
        out.append({"id": pid, "version": version if isinstance(version, str) and market.TAG.fullmatch(version) else None,
                    "name": str(item.get("name") or pid)[:120], "icon": _icon(item.get("icon")), "description": str(item.get("description") or "")[:120],
                    "category": str(item.get("category") or pid)[:120], "keywords": _words(item.get("keywords"), 40), "missing": _words(item.get("missing"), 40),
                    "widgets": widgets[:MAX_EXT_WIDGETS], "presets": presets[:MAX_EXT_PRESETS]})
        if len(out) >= MAX_EXTENSIONS:
            break
    return out


def _ext_answer(answer):
    """A PC's answer to a data route, as a screen of the server may get it: JSON or an image of the allowed kinds, capped."""
    status = answer.get("status")
    if status != 200:
        return {"status": status if isinstance(status, int) and 400 <= status < 600 else 502}
    kind = answer.get("type")
    if kind == "application/json" and "data" in answer:
        return {"status": 200, "type": kind, "data": answer["data"]} if _size(answer["data"]) <= relay.MAX_BYTES else {"status": 413}
    b64 = answer.get("b64")
    if kind not in relay.IMAGES or not isinstance(b64, str):
        return {"status": 415}
    if len(b64) > MAX_B64:
        return {"status": 413}
    try:
        base64.b64decode(b64, validate=True)
    except (ValueError, binascii.Error):
        return {"status": 502}
    return {"status": 200, "type": kind, "b64": b64}

"""The automation and sequence templates (web/src/edit/templates.ts) only use what the extensions really offer.

Checks every action id and its parameters against the actions the extensions declare (with the choices of select
fields), every state path against the keys the extensions publish, trigger kinds, condition operators, times,
icons, categories and the en/fr texts of each template. Runs without Node.
"""
import ast
import contextlib
import io
import json
import os
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(HERE))

from dashhub.host import Host  # noqa: E402
from dashhub.logic import OPS  # noqa: E402

SOURCE = (ROOT / "web/src/edit/templates.ts").read_text(encoding="utf-8")
LOCALES = {lang: json.loads((ROOT / f"web/src/i18n/{lang}/automate.json").read_text(encoding="utf-8")) for lang in ("en", "fr")}
ICONS = set(re.findall(r'^\s*"?([a-z0-9-]+)"?:', (ROOT / "web/src/core/remix.ts").read_text(encoding="utf-8"), re.M))
TRIGGERS = {"time", "interval", "when", "change", "timer", "start"}
CATEGORIES = {"work", "developer", "streaming", "gaming", "media", "home", "system", "wellbeing"}
CORE_ROOTS = {"vars", "states", "timer"}
# State paths whose next segments are names chosen by the owner (an entity, a pushed key, a display...), not published keys.
FREE = {"vars": 1, "push": 1, "timer": 1, "homeassistant.state": 2, "homeassistant.on": 2, "homeassistant.level": 2,
        "brightness.levels": 1, "system.drive": 1, "system.nic": 1, "system.card": 1, "activity.app_seconds": 1,
        "hue.on": 1, "hue.brightness": 1, "elgato.on": 1, "elgato.brightness": 1, "windows.running": 1, "windows.audio": 1,
        "obs.current": 1, "obs.muted": 1, "obs.volume": 1, "obs.visible": 2, "obs.filters": 2, "network.targets": 1}
# The PC built-in is one class per OS under the same id: its keys may come from any of them.
EXTRA_SOURCES = {"windows": ["dashhub/windows/builtin.py", "dashhub/macos/builtin.py", "dashhub/linux/builtin.py"],
                 "system": ["dashhub/macos/hardware.py"]}

errors = []


def fail(message):
    errors.append(message)


# Extensions, their actions and what they publish

host = Host({"disabled": [], "opted": []})
with contextlib.redirect_stdout(io.StringIO()):
    host.discover()
PLUGINS = host.plugins
ACTIONS = {}
for pid, plugin in PLUGINS.items():
    for aid, (meta, _) in plugin.declared("action").items():
        ACTIONS[f"{pid}.{aid}"] = {f["key"]: f for f in meta["fields"]} | {k: {} for k in meta.get("legacy", [])}


def sources(pid):
    import inspect

    plugin = PLUGINS[pid]
    files = [Path(inspect.getsourcefile(type(plugin)))]
    if plugin.folder:
        files += [f for f in plugin.folder.rglob("*.py") if not f.name.startswith("test_")]
    files += [HERE / extra for extra in EXTRA_SOURCES.get(pid, [])]
    return [ast.parse(f.read_text(encoding="utf-8")) for f in dict.fromkeys(files) if f.exists()]


KNOWN = {}


def known(pid):
    """(keys published at the top of a state dict, every string in the sources, the publish parts)."""
    if pid not in KNOWN:
        keys, strings, parts = set(), set(), set()
        for tree in sources(pid):
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    strings.add(node.value)
                elif isinstance(node, ast.Dict):
                    keys |= {k.value for k in node.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)}
                elif isinstance(node, (ast.Tuple, ast.List, ast.Set)):
                    keys |= {e.value for e in node.elts if isinstance(e, ast.Constant) and isinstance(e.value, str)}
                elif isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Store) and isinstance(node.slice, ast.Constant):
                    keys.add(node.slice.value)
                elif isinstance(node, ast.Call):
                    for kw in node.keywords:
                        if kw.arg == "part" and isinstance(kw.value, ast.Constant):
                            parts.add(kw.value.value)
                        elif kw.arg and isinstance(node.func, ast.Name) and node.func.id == "dict":
                            keys.add(kw.arg)
                    if isinstance(node.func, ast.Attribute) and node.func.attr == "record":
                        parts.add("feed")
        KNOWN[pid] = keys, strings, parts
    return KNOWN[pid]


def check_path(path, where):
    segments = path.split(".")
    root = segments[0]
    if root in CORE_ROOTS:
        if len(segments) < 2:
            fail(f"{where}: {path} names no value")
        return
    if root in PLUGINS:
        pid, part = root, None
    elif root.partition("_")[0] in PLUGINS:
        pid, part = root.partition("_")[0], root.partition("_")[2]
    else:
        return fail(f"{where}: {path}: no extension publishes {root}")
    keys, strings, parts = known(pid)
    if part and part not in parts:
        return fail(f"{where}: {path}: {pid} publishes no {root}")
    i = 1
    while i < len(segments):
        prefix = ".".join(segments[:i])
        if prefix in FREE:
            i += FREE[prefix]
            continue
        seg = segments[i]
        if not seg.isdigit() and seg not in (keys if i == 1 and not part else strings):
            fail(f"{where}: {path}: {pid} does not publish {seg!r}")
        i += 1


# A small reader for the object literals and calls of templates.ts

STRING = re.compile(r'"(?:[^"\\]|\\.)*"|`(?:[^`\\]|\\.)*`')


def close(text, start):
    """Index after the bracket that closes the one at text[start]."""
    pairs, depth, i = {"(": ")", "[": "]", "{": "}"}, [], start
    while i < len(text):
        c = text[i]
        if c in "\"`":
            i = STRING.match(text, i).end()
            continue
        if c in pairs:
            depth.append(pairs[c])
        elif c in ")]}":
            depth.pop()
            if not depth:
                return i + 1
        i += 1
    raise ValueError(f"unbalanced bracket at {start}")


def split(body):
    """Top-level comma-separated parts of a bracket's content."""
    out, depth, cur, i = [], 0, "", 0
    while i < len(body):
        c = body[i]
        if c in "\"`":
            end = STRING.match(body, i).end()
            cur += body[i:end]
            i = end
            continue
        depth += c in "([{"
        depth -= c in ")]}"
        if c == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += c
        i += 1
    return [p for p in out + [cur.strip()] if p]


def literal(text):
    text = text.strip()
    if re.fullmatch(r'"(?:[^"\\]|\\.)*"', text):
        return json.loads(text)
    if re.fullmatch(r"-?\d+(\.\d+)?", text):
        return float(text) if "." in text else int(text)
    return None


def calls(name):
    for m in re.finditer(rf"(?<![\w.]){name}\(", SOURCE):
        start = m.end() - 1
        yield split(SOURCE[start + 1:close(SOURCE, start) - 1])


def check_value(aid, key, raw, where):
    value = literal(raw)
    field = ACTIONS[aid].get(key) or {}
    choices = [str(c[0]) for c in field.get("choices") or []]
    if value is not None and choices and str(value) not in choices:
        fail(f"{where}: {aid} {key}={value!r} is not one of {choices}")


# Actions: every { do: "x.y", ... } literal, helpers included

for m in re.finditer(r'\bdo:\s*"([^"]+)"', SOURCE):
    start = SOURCE.rindex("{", 0, m.start())
    aid, line = m.group(1), SOURCE.count("\n", 0, m.start()) + 1
    if aid not in ACTIONS:
        fail(f"templates.ts:{line}: unknown action {aid}")
        continue
    for entry in split(SOURCE[start + 1:close(SOURCE, start) - 1]):
        if entry.startswith("..."):
            continue
        key, _, raw = entry.partition(":")
        key = key.strip().strip('"')
        if key == "do":
            continue
        if key not in ACTIONS[aid]:
            fail(f"templates.ts:{line}: {aid} has no field {key!r} (it would be dropped silently)")
        elif raw:
            check_value(aid, key, raw, f"templates.ts:{line}")

for args in calls("sound"):
    check_value("sound.play", "sound", args[0], "sound()")
for args in calls("desktop"):
    if len(args) > 2:
        check_value("flow.desktop_message", "position", args[2], "desktop()")
for args in calls("setVar"):
    check_value("flow.set", "op", args[1], "setVar()")
for args in calls("bright"):
    if literal(args[0]) is not None and not 0 <= literal(args[0]) <= 100:
        fail(f"bright({args[0]}) is out of 0..100")

# Triggers and conditions

for args in calls("cond"):
    path = literal(args[0])
    if path is not None:
        check_path(path, "cond()")
    if len(args) > 1 and literal(args[1]) not in OPS:
        fail(f"cond({args[0]}): unknown operator {args[1]}")
for args in calls("changes"):
    if literal(args[0]) is not None:
        check_path(literal(args[0]), "changes()")
for kind in re.findall(r'\bkind:\s*"([^"]+)"', SOURCE):
    if kind not in TRIGGERS | {"automation", "sequence"}:
        fail(f"unknown trigger kind {kind}")
for args in calls("at"):
    if literal(args[0]) is not None and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", literal(args[0])):
        fail(f"at({args[0]}): not a 24-hour time")
    if len(args) > 1 and args[1] != "WEEKDAYS" and not all(d.strip() in "1234567" for d in args[1].strip("[]").split(",")):
        fail(f"at({args[0]}): days must be 1 (Monday) to 7")
for args in calls("every"):
    if not 1 <= (literal(args[0]) or 0) <= 1440:
        fail(f"every({args[0]}): minutes must be 1 to 1440")

# Templates, their texts and icons

HEAD = re.compile(r'(?<![\w.])(automation|sequence)\("([a-z0-9]+)",\s*"([a-z]+)",\s*"([a-z0-9-]+)"')
heads = list(HEAD.finditer(SOURCE))
ids = [m.group(2) for m in heads]
assert 90 <= len(ids) <= 130, f"{len(ids)} templates"
assert len(set(ids)) == len(ids), sorted({i for i in ids if ids.count(i) > 1})
for n, m in enumerate(heads):
    kind, tid, cat, icon = m.groups()
    body = SOURCE[m.start():heads[n + 1].start() if n + 1 < len(heads) else len(SOURCE)]
    if cat not in CATEGORIES:
        fail(f"{tid}: unknown category {cat}")
    if icon not in ICONS:
        fail(f"{tid}: unknown icon {icon}")
    if kind == "automation" and not re.search(r"trigger:", body):
        fail(f"{tid}: an automation needs a trigger")
    if kind == "sequence" and "trigger:" in body:
        fail(f"{tid}: a sequence has no trigger")
    for needs in re.findall(r'\],\s*\[([^\]]*)\]\)', body):
        for pid in re.findall(r'"([^"]+)"', needs):
            if pid not in PLUGINS:
                fail(f"{tid}: needs unknown extension {pid}")
    for lang, texts in LOCALES.items():
        for key in (f"automate.tpl_{tid}", f"automate.tpl_{tid}_desc"):
            if not texts.get(key):
                fail(f"{lang}/automate.json: missing {key}")
for m in re.finditer(r'\{ id: "(\w+)", icon: "([a-z0-9-]+)" \}', SOURCE):
    if m.group(1) not in CATEGORIES or m.group(2) not in ICONS:
        fail(f"category {m.group(1)} / icon {m.group(2)}")
    for lang, texts in LOCALES.items():
        if f"automate.tpl_group_{m.group(1)}" not in texts:
            fail(f"{lang}/automate.json: missing automate.tpl_group_{m.group(1)}")

PLACEHOLDER = re.compile(r"\{([a-z][\w]*(?:\.[\w]+)+)\}")
used = set(re.findall(r't\("(automate\.[a-z0-9_]+)"\)', SOURCE)) | {f"automate.tpl_{i}{s}" for i in ids for s in ("", "_desc")}
for key in sorted(used):
    found = {lang: texts.get(key) for lang, texts in LOCALES.items()}
    for lang, text in found.items():
        if text is None:
            fail(f"{lang}/automate.json: missing {key}")
    if None in found.values():
        continue
    marks = {lang: set(PLACEHOLDER.findall(text)) for lang, text in found.items()}
    if marks["en"] != marks["fr"]:
        fail(f"{key}: the French text uses other values than the English one: {marks}")
    for path in marks["en"]:
        check_path(path, key)
for text in STRING.findall(SOURCE):
    for path in PLACEHOLDER.findall(text):
        check_path(path, "templates.ts")

if errors:
    print("\n".join(errors))
    sys.exit(f"automation templates: {len(errors)} problems")
actions = set(re.findall(r'do:\s*"([^"]+)"', SOURCE))
print(f"automation templates: {len(ids)} templates ok, {len(actions)} actions checked")

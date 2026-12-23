import json
import re
from datetime import datetime, timedelta
from urllib.parse import quote

ALL = "$__all"
RELATIVE = re.compile(r"now((?:[+-]\d+[smhdwMy])*)(?:/([smhdwMy]))?")
STEP = re.compile(r"([+-])(\d+)([smhdwMy])")
SECONDS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800, "M": 2592000, "y": 31536000}
VARIABLE = re.compile(r"\$(\w+)|\[\[(\w+?)(?::(\w+))?\]\]|\$\{(\w+)(?:\.[^:}]+)?(?::([^}]+))?\}")
SPECIAL = re.compile(r"[\\^$*+?.()|{}\[\]/]")
LABEL_VALUES = re.compile(r"\s*label_values\((?:(.+),)?\s*([\w.:]+)\s*\)\s*", re.S)
STEPS = (1, 2, 5, 10, 15, 20, 30, 60, 120, 300, 600, 900, 1200, 1800, 3600, 7200, 10800, 21600, 43200, 86400)
MATCHERS = ("prometheus", "loki", "influx", "mimir", "amazonprometheus")
SQL = ("sql", "postgres", "clickhouse", "timescale", "redshift", "athena", "snowflake", "bigquery")


def moment(text, now, end=False):
    text = str(text or "").strip()
    if text.isdigit():
        return int(text) / 1000
    found = RELATIVE.fullmatch(text)
    if not found:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    at = datetime.fromtimestamp(now)
    for sign, count, unit in STEP.findall(found[1]):
        n = int(count) * (1 if sign == "+" else -1)
        if unit in "My":
            month = at.year * 12 + at.month - 1 + n * (12 if unit == "y" else 1)
            at = at.replace(year=month // 12, month=month % 12 + 1, day=min(at.day, 28))
        else:
            at += timedelta(seconds=n * SECONDS[unit])
    unit = found[2]
    if unit:
        day = at.replace(hour=0, minute=0, second=0, microsecond=0)
        start = {"s": at.replace(microsecond=0), "m": at.replace(second=0, microsecond=0), "h": at.replace(minute=0, second=0, microsecond=0), "d": day,
                 "w": day - timedelta(days=day.weekday()), "M": day.replace(day=1), "y": day.replace(month=1, day=1)}[unit]
        if not end:
            at = start
        elif unit in "My":
            month = start.year * 12 + start.month - 1 + (12 if unit == "y" else 1)
            at = start.replace(year=month // 12, month=month % 12 + 1)
        else:
            at = start + timedelta(seconds=SECONDS[unit])
    return at.timestamp()


def span(since, until, now):
    start, stop = moment(since, now), moment(until, now, end=True)
    if stop <= start:
        raise ValueError("empty range")
    return int(start * 1000), int(stop * 1000)


def shifted(panel, start, stop, now):
    since, shift = str(panel.get("timeFrom") or ""), str(panel.get("timeShift") or "")
    if re.fullmatch(r"\d+[smhdwMy]", since):
        start, stop = int(moment(f"now-{since}", now) * 1000), int(now * 1000)
    if found := re.fullmatch(r"(\d+)([smhdwMy])", shift):
        back = int(found[1]) * SECONDS[found[2]] * 1000
        start, stop = start - back, stop - back
    return start, stop


def interval_ms(text):
    found = re.fullmatch(r">?\s*(\d+)(ms|[smhdwMy])", str(text or "").strip())
    return (int(found[1]) if found[2] == "ms" else int(found[1]) * SECONDS[found[2]] * 1000) if found else 0


def step(start, stop, points, floor=""):
    want = (stop - start) / 1000 / points
    return max(next((s for s in STEPS if s >= want), STEPS[-1]) * 1000, interval_ms(floor))


def listed(value):
    return [str(v) for v in value] if isinstance(value, list) else [] if value is None else [str(value)]


def written(variable):
    found = [str(o["value"]) for o in variable.get("options") or [] if isinstance(o, dict) and not isinstance(o.get("value"), (list, dict, type(None)))]
    found = [v for v in found if v != ALL]
    if found or variable.get("type") not in ("custom", "interval"):
        return found
    parts = [p.strip() for p in re.split(r"(?<!\\),", str(variable.get("query") or "")) if p.strip()]
    return [p.split(" : ", 1)[-1].strip().replace("\\,", ",") for p in parts]


def pattern(text):
    text = str(text or "")
    found = re.fullmatch(r"/(.*)/([a-z]*)", text, re.S)
    try:
        return re.compile(re.sub(r"\(\?<(?=[A-Za-z_])", "(?P<", found[1] if found else text), re.I if found and "i" in found[2] else 0)
    except re.error:
        return None


def filtered(values, regex):
    rule = pattern(regex) if regex else None
    if rule is None:
        return list(dict.fromkeys(values))
    out = []
    for v in values:
        if m := rule.search(v):
            named = m.groupdict()
            out.append(named.get("value") or named.get("text") or (m[1] if rule.groups and m[1] is not None else v if not rule.groups else m[0]))
    return list(dict.fromkeys(out))


def is_a(kind, names):
    return any(n in str(kind) for n in names)


def write(entry, style, kind):
    values, many = entry["values"], entry["many"]
    if kind == "title" and not style:
        return entry.get("word", "*") if values == [ALL] else " + ".join(values)
    if values == [ALL]:
        if entry.get("all"):
            return entry["all"]
        values = entry["options"]
        if not values:
            return ".*" if is_a(kind, MATCHERS) else "*"
    style = str(style or "").split(":")[0]
    escaped = [SPECIAL.sub(r"\\\g<0>", v) for v in values]
    if style == "regex":
        return escaped[0] if len(escaped) == 1 else f"({'|'.join(escaped)})"
    if style in ("csv", "text"):
        return ",".join(values)
    if style == "raw":
        return values[0] if len(values) == 1 else "{" + ",".join(values) + "}"
    if style == "pipe":
        return "|".join(values)
    if style == "json":
        return json.dumps(values if many else values[0] if values else "")
    if style in ("singlequote", "sqlstring"):
        return ",".join("'" + v.replace("'", "''" if style == "sqlstring" else "\\'") + "'" for v in values)
    if style == "doublequote":
        return ",".join('"' + v.replace('"', '\\"') + '"' for v in values)
    if style in ("percentencode", "queryparam"):
        return quote(",".join(values), safe="") if style == "percentencode" else "&".join(f"var-{entry['name']}={quote(v, safe='')}" for v in values)
    if style == "lucene" or (not style and "elasticsearch" in str(kind)):
        quoted = ['"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"' for v in values]
        return values[0] if len(values) == 1 and not many else f"({' OR '.join(quoted)})"
    if not style and is_a(kind, SQL):
        return ",".join("'" + v.replace("'", "''") + "'" for v in values) if many else ",".join(v.replace("'", "''") for v in values)
    if not style and is_a(kind, MATCHERS):
        if not many:
            return ",".join(v.replace("\\", "\\\\").replace("'", "\\\\'") if "prometheus" in str(kind) else v for v in values)
        doubled = escaped if "influx" in str(kind) else [e.replace("\\", "\\\\") for e in escaped]
        return doubled[0] if len(doubled) == 1 else f"({'|'.join(doubled)})"
    return values[0] if len(values) == 1 else "{" + ",".join(values) + "}"


def fill(value, scope, kind=""):
    if isinstance(value, str):
        def swap(m):
            entry = scope.get(m[1] or m[2] or m[4])
            return write(entry, m[3] or m[5], kind) if entry else m[0]
        return VARIABLE.sub(swap, value)
    if isinstance(value, list):
        return [fill(v, scope, kind) for v in value]
    if isinstance(value, dict):
        return {k: v if k in ("refId", "datasource") else fill(v, scope, kind) for k, v in value.items()}
    return value


def constant(name, text):
    return {"name": name, "values": [str(text)], "many": False, "options": [], "all": ""}


def source(ref, sources, scope):
    name = ref.get("uid") if isinstance(ref, dict) else ref
    name = fill(str(name), scope) if name else ""
    kind = ref.get("type") if isinstance(ref, dict) else None
    if name in ("", "default"):
        same = [s for s in sources if s["type"] == kind] if kind else sources
        return next((s for s in same if s["default"]), None) or (same[0] if kind and same else next((s for s in sources if s["default"]), None))
    found = next((s for s in sources if name in (s["uid"], s["name"])), None)
    return found or ({"uid": name, "type": kind, "name": name, "default": False} if kind else None)

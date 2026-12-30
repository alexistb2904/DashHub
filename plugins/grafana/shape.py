import json
import math
import re

from .query import pattern

SHADES = {
    "red": ("#FFA6B0", "#FF7383", "#F2495C", "#E02F44", "#C4162A"),
    "orange": ("#FFCB7D", "#FFB357", "#FF9830", "#FF780A", "#FA6400"),
    "yellow": ("#FFF899", "#FFEE52", "#FADE2A", "#F2CC0C", "#E0B400"),
    "green": ("#C8F2C2", "#96D98D", "#73BF69", "#56A64B", "#37872D"),
    "blue": ("#C0D8FF", "#8AB8FF", "#5794F2", "#3274D9", "#1F60C4"),
    "purple": ("#DEB6F2", "#CA95E5", "#B877D9", "#A352CC", "#8F3BB8"),
}
NAMED = {(f"{shade}-{hue}" if shade else hue): code for hue, codes in SHADES.items()
         for shade, code in zip(("super-light", "light", "", "semi-dark", "dark"), codes)}
CLASSIC = ("#73BF69", "#F2CC0C", "#8AB8FF", "#FF780A", "#F2495C", "#5794F2", "#B877D9", "#FADE2A", "#56A64B", "#FFB357", "#3274D9", "#E02F44", "#A352CC", "#96D98D")
INITIAL = {"Gr": "green", "Yl": "yellow", "Rd": "red", "Bl": "blue", "Pu": "purple"}
CSS_COLOR = re.compile(r"#[0-9a-fA-F]{3,8}|(?:rgb|hsl)a?\([\d.,%/ ]{3,60}\)")
KINDS = {"timeseries": "lines", "graph": "lines", "trend": "lines", "stat": "stat", "singlestat": "stat", "gauge": "gauge", "radialbar": "gauge",
         "bargauge": "bargauge", "barchart": "bars", "piechart": "pie", "grafana-piechart-panel": "pie", "table": "table", "table-old": "table",
         "state-timeline": "states", "status-history": "states", "heatmap": "heat", "logs": "logs", "text": "text", "alertlist": "alerts"}
DRAWN_ELSEWHERE = {"geomap", "canvas", "nodeGraph", "flamegraph", "traces", "news", "dashlist", "annolist"}
MAX_SERIES, MAX_POINTS, MAX_ITEMS, MAX_ROWS, MAX_COLUMNS, MAX_LANES, MAX_BARS, MAX_LINES = 30, 400, 60, 200, 30, 40, 60, 100
NUMERIC = ("number", "boolean")


def kind_of(panel):
    return KINDS.get(panel.get("type"), "none" if panel.get("type") in DRAWN_ELSEWHERE or not panel.get("targets") else "other")


def paint(name):
    name = str(name or "")
    return NAMED.get(name) or (name if CSS_COLOR.fullmatch(name) else None)


def is_number(v):
    return isinstance(v, (int, float)) and math.isfinite(v)


def short(v):
    return float(f"{v:.7g}") if isinstance(v, float) and math.isfinite(v) else v if is_number(v) else None


def frames_of(results):
    out = []
    for ref, result in results.items():
        for frame in (result or {}).get("frames") or []:
            schema, values = frame.get("schema") or {}, (frame.get("data") or {}).get("values") or []
            fields = [{"name": str(f.get("name") or ""), "type": f.get("type") or "other", "labels": f.get("labels") or {}, "config": f.get("config") or {}, "values": v}
                      for f, v in zip(schema.get("fields") or [], values)]
            out.append({"ref": schema.get("refId") or ref, "name": schema.get("name") or "", "fields": fields})
    return out


def rows_in(frame):
    return max((len(f["values"]) for f in frame["fields"]), default=0)


def name_fields(frames):
    marks = {}
    for frame in frames:
        for f in frame["fields"]:
            if f["type"] != "time":
                for k, v in f["labels"].items():
                    marks.setdefault(k, set()).add(v)
    series = [f for frame in frames for f in frame["fields"] if f["type"] != "time" and f["labels"]]
    alike = len({s["name"] for s in series}) == 1
    for frame in frames:
        for f in frame["fields"]:
            if "shown" in f:
                continue
            labels = {k: v for k, v in f["labels"].items() if k != "__name__" and (len(series) < 2 or len(marks[k]) > 1)}
            base = "" if f["name"] in ("Value", "value") else f["name"]
            if len(series) > 1 and labels and alike:
                base = ""
            f["shown"] = f["config"].get("displayNameFromDS") or " ".join(filter(None, (base, ", ".join(map(str, labels.values()))))) \
                or f["labels"].get("__name__") or frame["name"] or f["name"]
    return frames


def called(f, name):
    return name in (f.get("shown"), f["name"])


def field(name, kind, values):
    return {"name": name, "type": kind, "labels": {}, "config": {}, "values": values, "shown": name}


def kind_of_values(values):
    seen = [v for v in values if v is not None]
    return "number" if seen and all(is_number(v) for v in seen) else "string"


# Prometheus answers a "table" query with one series per row, and Grafana's own page builds the table from them.
def table_frames(frames, refs):
    out = [f for f in frames if f["ref"] not in refs]
    for ref in refs:
        mine = [f for f in frames if f["ref"] == ref and f["fields"]]
        if not mine or not all(any(x["type"] == "time" for x in f["fields"]) for f in mine):
            out += mine
            continue
        labels = sorted({k for f in mine for x in f["fields"] for k in x["labels"]})
        value = f"Value #{ref}" if len(refs) > 1 else "Value"
        columns = {k: [] for k in ("Time", *labels, value)}
        for frame in mine:
            times = next(x for x in frame["fields"] if x["type"] == "time")["values"]
            for x in frame["fields"]:
                if x["type"] == "time":
                    continue
                for at, v in zip(times, x["values"]):
                    columns["Time"].append(at)
                    columns[value].append(v)
                    for k in labels:
                        columns[k].append(x["labels"].get(k, ""))
        out.append({"ref": ref, "name": "", "fields": [field(k, "time" if k == "Time" else "number" if k == value else "string", v) for k, v in columns.items()]})
    return out


# Prometheus histogram buckets are cumulative, and a heatmap shows what falls in each one.
def bucket_frames(frames, refs):
    out = [f for f in frames if f["ref"] not in refs]
    for ref in refs:
        mine = [f for f in frames if f["ref"] == ref and len(f["fields"]) > 1]

        def edge(frame):
            le = frame["fields"][1]["labels"].get("le") or frame["fields"][1]["shown"]
            try:
                return float(str(le).replace("+Inf", "inf"))
            except ValueError:
                return math.inf
        below = {}
        for frame in sorted(mine, key=edge):
            times, values = frame["fields"][0]["values"], frame["fields"][1]
            now = dict(zip(times, values["values"]))
            values["values"] = [None if v is None else max(0, v - (below.get(t) or 0)) for t, v in now.items()]
            frame["fields"][0]["values"], below = list(now), now
            out.append(frame)
    return out


def organize(frames, o):
    hidden, order, names = o.get("excludeByName") or {}, o.get("indexByName") or {}, o.get("renameByName") or {}
    for frame in frames:
        keep = [f for f in frame["fields"] if not (hidden.get(f["shown"]) or hidden.get(f["name"]))]
        keep.sort(key=lambda f: order.get(f["shown"], order.get(f["name"], 10000)))
        for f in keep:
            f["shown"] = names.get(f["shown"]) or names.get(f["name"]) or f["shown"]
        frame["fields"] = keep
    return frames


def pick_fields(frames, o):
    def hit(f, rule):
        found = pattern(rule.get("pattern")) if rule.get("pattern") else None
        return any(called(f, n) for n in rule.get("names") or []) or bool(found and found.search(f["shown"]))
    include, exclude = o.get("include") or {}, o.get("exclude") or {}
    for frame in frames:
        frame["fields"] = [f for f in frame["fields"] if (not include or hit(f, include)) and not (exclude and hit(f, exclude))]
    return frames


def columns_of(frames):
    out = {}
    for frame in frames:
        for f in frame["fields"]:
            out.setdefault(f["shown"], f)
    return out


def rebuilt(rows, columns, ref):
    return [{"ref": ref, "name": "", "fields": [{**f, "values": [r.get(k) for r in rows]} for k, f in columns.items()]}]


def merge(frames, _):
    if len(frames) < 2:
        return frames
    columns, counts = columns_of(frames), {}
    for frame in frames:
        for name in {f["shown"] for f in frame["fields"]}:
            counts[name] = counts.get(name, 0) + 1
    common, rows, at = [k for k, n in counts.items() if n == len(frames)], [], {}
    for frame in frames:
        for i in range(rows_in(frame)):
            row = {f["shown"]: f["values"][i] for f in frame["fields"] if i < len(f["values"])}
            key = tuple(str(row.get(k)) for k in common)
            known = next((r for r in at.get(key, [])[:MAX_ROWS] if all(r.get(k) in (None, v) for k, v in row.items())), None)
            if known is None:
                rows.append(row)
                at.setdefault(key, []).append(row)
            else:
                known.update(row)
    return rebuilt(rows, columns, frames[0]["ref"])


def join(frames, o):
    if len(frames) < 2:
        return frames
    by, rows, columns = o.get("byField"), {}, {}
    for frame in frames:
        key = next((f for f in frame["fields"] if (called(f, by) if by else f["type"] == "time")), None)
        if key is None:
            continue
        columns.setdefault(key["shown"], key)
        for f in frame["fields"]:
            if f is key:
                continue
            name = f["shown"]
            while name in columns:
                name += f" {frame['ref']}"
            columns[name] = {**f, "shown": name}
            for k, v in zip(key["values"], f["values"]):
                rows.setdefault(str(k), {key["shown"]: k})[name] = v
    found = list(rows.values())
    if o.get("mode") == "inner":
        found = [r for r in found if len(r) == len(columns)]
    first = next(iter(columns), None)
    if first and columns[first]["type"] == "time":
        found.sort(key=lambda r: r[first] or 0)
    return rebuilt(found, columns, frames[0]["ref"]) if columns else frames


def rename(frames, o):
    rule = pattern(o.get("regex"))
    if rule:
        text = re.sub(r"\$(\d)", r"\\g<\1>", str(o.get("renamePattern") or "").replace("\\", ""))
        for frame in frames:
            for f in frame["fields"]:
                try:
                    f["shown"] = rule.sub(text, f["shown"]) or f["shown"]
                except (re.error, IndexError):
                    pass
    return frames


def sort_key(v):
    return (0, v, "") if is_number(v) else (1, 0, str(v).lower())


def sort_rows(frame, name, desc):
    by = next((f for f in frame["fields"] if called(f, name)), None)
    if by:
        order = sorted((i for i, v in enumerate(by["values"]) if v is not None), key=lambda i: sort_key(by["values"][i]), reverse=bool(desc))
        order += [i for i, v in enumerate(by["values"]) if v is None]
        for f in frame["fields"]:
            f["values"] = [f["values"][i] if i < len(f["values"]) else None for i in order]
    return frame


def sort_by(frames, o):
    for rule in (o.get("sort") or [])[:1]:
        frames = [sort_rows(f, rule.get("field"), rule.get("desc")) for f in frames]
    return frames


def limit(frames, o):
    n = int(o.get("limitField") or 10)
    for frame in frames:
        for f in frame["fields"]:
            f["values"] = f["values"][:n] if n >= 0 else f["values"][n:]
    return frames


def reduced(frames, o):
    calcs = o.get("reducers") or ["max"]
    found = [f for frame in frames for f in frame["fields"] if f["type"] == "number"]
    if o.get("mode") == "reduceFields":
        for frame in frames:
            frame["fields"] = [{**f, "values": [reduce(f["values"], calcs[0])]} for f in frame["fields"] if f["type"] == "number"]
        return frames
    names = {"lastNotNull": "Last *", "firstNotNull": "First *"}
    return [{"ref": frames[0]["ref"], "name": "", "fields": [field("Field", "string", [f["shown"] for f in found])] + [
        field(names.get(c, c[:1].upper() + c[1:]), "number", [reduce(f["values"], c) for f in found]) for c in calcs]}] if frames else frames


CHANGES = {"organize": organize, "filterFieldsByName": pick_fields, "merge": merge, "joinByField": join, "seriesToColumns": join,
           "renameByRegex": rename, "sortBy": sort_by, "limit": limit, "reduce": reduced}


def reduce(values, how):
    if how in ("last", "first"):
        return values[-1 if how == "last" else 0] if values else None
    seen = [v for v in values if v is not None]
    if not seen:
        return 0 if how in ("count", "sum") else None
    if how in ("lastNotNull", "current"):
        return seen[-1]
    if how == "firstNotNull":
        return seen[0]
    if how == "count":
        return len(values)
    if how in ("distinctCount", "uniqueValues"):
        return len(set(map(str, seen)))
    numbers = [v for v in seen if is_number(v)]
    if not numbers:
        return seen[-1]
    if how in ("sum", "total"):
        return sum(numbers)
    if how in ("mean", "avg"):
        return sum(numbers) / len(numbers)
    if how in ("max", "min"):
        return max(numbers) if how == "max" else min(numbers)
    if how == "range":
        return max(numbers) - min(numbers)
    if how == "diff":
        return numbers[-1] - numbers[0]
    if how == "diffperc":
        return (numbers[-1] - numbers[0]) / numbers[0] * 100 if numbers[0] else None
    if how == "delta":
        return sum(b - a if b >= a else b for a, b in zip(numbers, numbers[1:]))
    if percentile := re.fullmatch(r"p(\d{1,2})|median", how):
        return sorted(numbers)[min(len(numbers) - 1, int(len(numbers) * int(percentile[1] or 50) / 100))]
    return seen[-1]


def matches(matcher, f, frame):
    kind, o = matcher.get("id"), matcher.get("options")
    if kind == "byName":
        return called(f, o)
    if kind == "byRegexp":
        rule = pattern(o)
        return bool(rule and rule.search(f["shown"]))
    if kind == "byType":
        return f["type"] == o
    if kind == "byFrameRefID":
        return frame["ref"] == o
    if kind == "byNames" and isinstance(o, dict):
        return any(called(f, n) for n in o.get("names") or []) != (o.get("mode") == "exclude")
    return False


def configure(frames, panel):
    setup = panel.get("fieldConfig") or {}
    base, overrides = setup.get("defaults") or {}, setup.get("overrides") or []
    legacy = ((panel.get("yaxes") or [{}])[0] or {}).get("format") or panel.get("format")
    for frame in frames:
        for f in frame["fields"]:
            conf = {**({"unit": legacy} if isinstance(legacy, str) else {}), **base, **{k: v for k, v in f["config"].items() if v is not None}}
            conf["custom"] = {**(base.get("custom") or {}), **(f["config"].get("custom") or {})}
            for rule in overrides:
                if matches(rule.get("matcher") or {}, f, frame):
                    for p in rule.get("properties") or []:
                        name = str(p.get("id") or "")
                        if name.startswith("custom."):
                            conf["custom"][name[7:]] = p.get("value")
                        else:
                            conf[name] = p.get("value")
            if conf.get("displayName"):
                f["shown"] = re.sub(r"\$\{__field\.labels\.(\w+)\}", lambda m: str(f["labels"].get(m[1], "")), str(conf["displayName"])) \
                    .replace("${__field.name}", f["shown"]).replace("${__series.name}", f["shown"])
            f["conf"] = conf
        frame["fields"] = [f for f in frame["fields"] if not (f["conf"]["custom"].get("hideFrom") or {}).get("viz") and not f["conf"]["custom"].get("hidden")]
    return frames


def bounds(conf, seen):
    lo, hi = conf.get("min"), conf.get("max")
    if not is_number(lo):
        lo = min([0, *seen])
    if not is_number(hi):
        hi = {"percent": 100, "percentunit": 1, "humidity": 100}.get(conf.get("unit")) or max([*seen, lo + 1] if len(seen) > 1 else [100, *seen])
    return lo, hi


def mapped(conf, v):
    key = str(int(v)) if isinstance(v, float) and v.is_integer() else str(v).lower() if isinstance(v, bool) else str(v)
    for m in conf.get("mappings") or []:
        o, kind = m.get("options") or {}, m.get("type")
        if kind == "value" and key in o:
            return o[key] or {}
        if kind == "range" and is_number(v) and (o.get("from") is None or v >= o["from"]) and (o.get("to") is None or v <= o["to"]):
            return o.get("result") or {}
        if kind == "regex" and isinstance(v, str) and (rule := pattern(o.get("pattern"))) and rule.search(v):
            return o.get("result") or {}
        if kind == "special" and ((v is None and "null" in str(o.get("match"))) or (v is None and "nan" in str(o.get("match"))) or (v == "" and o.get("match") == "empty")
                                  or (isinstance(v, bool) and o.get("match") == str(v).lower())):
            return o.get("result") or {}
    return {}


def tint(conf, v, lo, hi, index=0, mode="thresholds"):
    color = conf.get("color") or {}
    mode = color.get("mode") or mode
    ratio = (v - lo) / (hi - lo) if is_number(v) and hi > lo else 0
    if mode in ("fixed", "shades"):
        return paint(color.get("fixedColor"))
    if mode.startswith("continuous-"):
        name = mode[11:]
        stops = [INITIAL[p] for p in re.findall("[A-Z][a-z]", name) if p in INITIAL] or ["light-" + h for h in (name[:-1],) if h in SHADES] + [h for h in (name[:-1],) if h in SHADES]
        return paint(stops[min(len(stops) - 1, max(0, int(ratio * len(stops))))]) if stops else CLASSIC[index % len(CLASSIC)]
    if mode != "thresholds":
        return CLASSIC[index % len(CLASSIC)]
    rules = conf.get("thresholds") or {"steps": [{"color": "green", "value": None}, {"color": "red", "value": 80}]}
    at, out = ratio * 100 if rules.get("mode") == "percentage" else v, None
    for s in rules.get("steps") or []:
        if s.get("value") is None or (is_number(at) and at >= s["value"]):
            out = s.get("color")
    return paint(out)


def simple(v):
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)[:200]
    return v[:300] if isinstance(v, str) else v if v is None or isinstance(v, (bool, int)) or is_number(v) else None


def look(conf, **extra):
    return {k: v for k, v in {"unit": conf.get("unit"), "decimals": conf.get("decimals") if is_number(conf.get("decimals")) else None, **extra}.items() if v not in (None, "")}


def thin(values, most):
    size = math.ceil(len(values) / most) if values else 1
    return values if size < 2 else values[(len(values) - 1) % size::size]


def items(panel, frames, mode="thresholds"):
    o = panel.get("options") or {}
    how = o.get("reduceOptions") or {}
    calc = (how.get("calcs") or [panel.get("valueName") or "lastNotNull"])[0]
    wanted = str(how.get("fields") or "")
    rule = pattern(wanted) if wanted and wanted != "/.*/" else None
    found = []
    for frame in frames:
        times = next((f for f in frame["fields"] if f["type"] == "time"), None)
        label = next((f for f in frame["fields"] if f["type"] == "string"), None)
        for f in frame["fields"]:
            if not (rule.search(f["shown"]) if rule else wanted or f["type"] in NUMERIC):
                continue
            if how.get("values"):
                numbers = sum(x["type"] in NUMERIC for x in frame["fields"])
                for i, v in enumerate(f["values"][:int(how.get("limit") or MAX_ITEMS)]):
                    name = str(label["values"][i]) if label and label is not f else f["shown"]
                    found.append((f"{name} {f['shown']}" if label and numbers > 1 else name, v, f, None))
            else:
                found.append((f["shown"], reduce(f["values"], calc), f, f["values"] if times and f["type"] == "number" else None))
    seen, out = [v for _, v, _, _ in found if is_number(v)], []
    for i, (name, v, f, trend) in enumerate(found[:MAX_ITEMS]):
        lo, hi = bounds(f["conf"], seen)
        match = mapped(f["conf"], v)
        item = look(f["conf"], name=name, text=match.get("text") or (f["conf"].get("noValue") if v is None else None), color=paint(match.get("color")) or tint(f["conf"], v, lo, hi, i, mode),
                    ratio=round(min(1, max(0, (v - lo) / (hi - lo))), 4) if is_number(v) and hi > lo else None, trend=[short(x) for x in thin(trend, 60)] if trend and len(trend) > 1 else None)
        if f["type"] == "time":
            item["time"] = True
        out.append({**item, "value": simple(v)})
    return out


def stat(panel, frames):
    o = panel.get("options") or {}
    found = items(panel, frames)
    if o.get("graphMode") == "none":
        for item in found:
            item.pop("trend", None)
    mode = o.get("textMode") or "auto"
    return {"items": found, "names": mode in ("name", "value_and_name") or (mode == "auto" and len(found) > 1), "values": mode not in ("name", "none"),
            "paint": o.get("colorMode") or "value"}


def lines(panel, frames):
    series, times, more = [], [], 0
    for frame in frames:
        clock = next((f for f in frame["fields"] if f["type"] == "time"), None)
        if clock is None:
            continue
        axis = [t for t in thin(clock["values"], MAX_POINTS)]
        for f in frame["fields"]:
            if f["type"] not in NUMERIC:
                continue
            if len(series) == MAX_SERIES:
                more += 1
                continue
            if axis not in times:
                times.append(axis)
            series.append((f, times.index(axis), [short(int(v) if isinstance(v, bool) else v) for v in thin(f["values"], MAX_POINTS)]))
    out, piles = [], {}
    for i, (f, axis, values) in enumerate(series):
        custom, conf = f["conf"]["custom"], f["conf"]
        seen = [v for v in values if v is not None]
        lo, hi = bounds(conf, seen)
        stack = custom.get("stacking") or {}
        entry = look(conf, name=f["shown"], color=tint(conf, seen[-1] if seen else None, lo, hi, i, "palette-classic"), t=axis, v=values, draw=custom.get("drawStyle"),
                     fill=custom.get("fillOpacity") or None, span=bool(custom.get("spanNulls")) or None, min=conf.get("min"), max=conf.get("max"),
                     step=str(custom.get("lineInterpolation") or "").startswith("step") or None, smooth=custom.get("lineInterpolation") == "smooth" or None)
        marks = conf.get("thresholds") or {}
        if (custom.get("thresholdsStyle") or {}).get("mode") not in (None, "off") and marks.get("mode") != "percentage":
            entry["marks"] = [[s["value"], paint(s.get("color"))] for s in marks.get("steps") or [] if is_number(s.get("value"))]
        if stack.get("mode") in ("normal", "percent") and seen:
            piles.setdefault((stack.get("group"), stack["mode"], axis, conf.get("unit")), []).append(entry)
        out.append(entry)
    for (_, mode, _, _), pile in piles.items():
        size = max(len(e["v"]) for e in pile)
        rows = [[(e["v"][n] or 0) if n < len(e["v"]) else 0 for e in pile] for n in range(size)]
        if mode == "percent":
            rows = [[v / (sum(r) or 1) * 100 for v in r] for r in rows]
        for i, e in enumerate(pile):
            e["base"], e["v"] = [short(sum(r[:i])) for r in rows], [short(sum(r[:i + 1])) for r in rows]
            if mode == "percent":
                e.update(unit="percent", min=0, max=100)
    legend = (panel.get("options") or {}).get("legend") or {}
    return {"series": out, "times": times, "more": more, "legend": legend.get("showLegend") is not False and legend.get("displayMode") != "hidden"}


def cell(f, v, seen):
    v, conf = simple(v), f["conf"]
    style = (conf["custom"].get("cellOptions") or {}).get("type") or conf["custom"].get("displayMode") or ""
    match = mapped(conf, v)
    color = (paint(match.get("color")) or tint(conf, v, *bounds(conf, seen))) if style.startswith("color-") else None
    text = match.get("text")
    return [v, text, color, "background" in style] if text is not None or color else v


def table(panel, frames):
    if len(frames) > 1 and all(len(f["fields"]) == 2 and f["fields"][0]["type"] == "time" for f in frames):
        conf = frames[0]["fields"][1]["conf"]
        last = {**field("Value", "number", [reduce(f["fields"][1]["values"], "lastNotNull") for f in frames]), "conf": conf}
        frames = [{"ref": "", "name": "", "fields": [{**field("", "string", [f["fields"][1]["shown"] for f in frames]), "conf": {"custom": {}}}, last]}]
    frame = next((f for f in frames if rows_in(f)), frames[0] if frames else {"fields": []})
    for rule in ((panel.get("options") or {}).get("sortBy") or [])[:1]:
        sort_rows(frame, rule.get("displayName"), rule.get("desc"))
    fields, count = frame["fields"][:MAX_COLUMNS], rows_in(frame)
    seen = [[v for v in f["values"] if is_number(v)] for f in fields]
    return {"columns": [look(f["conf"], name=f["shown"], type=f["type"]) for f in fields], "more": max(0, count - MAX_ROWS),
            "rows": [[cell(f, f["values"][i] if i < len(f["values"]) else None, s) for f, s in zip(fields, seen)] for i in range(min(count, MAX_ROWS))]}


def states(panel, frames, stop):
    lanes = []
    for frame in frames:
        clock = next((f for f in frame["fields"] if f["type"] == "time"), None)
        for f in frame["fields"] if clock else ():
            if f["type"] == "time" or len(lanes) >= MAX_LANES:
                continue
            seen, parts = [v for v in f["values"] if is_number(v)], []
            lo, hi = bounds(f["conf"], seen)
            order = list(dict.fromkeys(str(v) for v in f["values"]))
            for at, v in zip(clock["values"], f["values"]):
                if parts and parts[-1]["value"] == v:
                    continue
                if parts:
                    parts[-1]["to"] = at
                match = mapped(f["conf"], v)
                plain = "thresholds" if f["type"] == "number" else "palette-classic"
                parts.append({"from": at, "to": stop, "value": v, "text": match.get("text"), "color": paint(match.get("color")) or tint(f["conf"], v, lo, hi, order.index(str(v)), plain)})
            lanes.append(look(f["conf"], name=f["shown"], parts=[p for p in parts if p["value"] is not None][-MAX_POINTS:]))
    return {"lanes": lanes}


def bars(panel, frames):
    o = panel.get("options") or {}
    frame = next((f for f in frames if rows_in(f)), {"fields": []})
    axis = next((f for f in frame["fields"] if o.get("xField") and called(f, o["xField"])), None) \
        or next((f for f in frame["fields"] if f["type"] == "string"), None) or next((f for f in frame["fields"] if f["type"] == "time"), None)
    fields = [f for f in frame["fields"] if f is not axis and f["type"] == "number"][:MAX_SERIES]
    count = min(rows_in(frame), MAX_BARS)
    seen = [v for f in fields for v in f["values"][:count] if is_number(v)]
    out = []
    for i, f in enumerate(fields):
        lo, hi = bounds(f["conf"], seen)
        out.append(look(f["conf"], name=f["shown"], color=tint(f["conf"], None, lo, hi, i, "palette-classic"), v=[short(v) for v in f["values"][:count]],
                        colors=[tint(f["conf"], v, lo, hi, i) for v in f["values"][:count]] if (f["conf"].get("color") or {}).get("mode") == "thresholds" else None))
    return {"series": out, "labels": [simple(v) for v in axis["values"][:count]] if axis else [str(i + 1) for i in range(count)], "dates": bool(axis and axis["type"] == "time"),
            "stack": o.get("stacking") in ("normal", "percent")}


def heat(panel, frames):
    if (panel.get("options") or {}).get("calculate"):
        return None
    rows = [(f, next(x for x in frame["fields"] if x["type"] == "time")["values"]) for frame in frames if any(x["type"] == "time" for x in frame["fields"])
            for f in frame["fields"] if f["type"] == "number"][:MAX_SERIES]
    if not rows or {"yMin", "yMax", "count", "Count"} & {f["name"] for f, _ in rows}:
        return None
    return {"times": thin(rows[0][1], 120), "bands": [look(f["conf"], name=str(f["labels"].get("le") or f["shown"]), v=[short(v) for v in thin(f["values"], 120)]) for f, _ in rows]}


def logs(frames):
    out = []
    for frame in frames:
        clock = next((f for f in frame["fields"] if f["type"] == "time"), None)
        strings = [f for f in frame["fields"] if f["type"] == "string"]
        body = next((f for f in strings if f["name"].lower() in ("body", "line", "message", "msg")), strings[0] if strings else None)
        labels = next((f["values"] for f in frame["fields"] if f["name"] == "labels"), None)
        level = next((f["values"] for f in strings if f["name"].lower() in ("level", "severity")), None)
        for i, text in enumerate(body["values"] if body else ()):
            tags = labels[i] if labels and i < len(labels) and isinstance(labels[i], dict) else body["labels"]
            grade = str((level[i] if level else None) or tags.get("level") or tags.get("detected_level") or "").lower()
            out.append({"at": clock["values"][i] if clock else None, "text": str(text)[:2000],
                        "level": "error" if grade[:3] in ("err", "cri", "fat", "ala", "eme") else "warn" if grade.startswith("warn") else ""})
    out.sort(key=lambda x: x["at"] or 0, reverse=True)
    return {"lines": out[:MAX_LINES], "more": max(0, len(out) - MAX_LINES)}


def view(panel, results, stop):
    formats = {}
    for q in panel.get("targets") or []:
        formats.setdefault(q.get("format"), []).append(q.get("refId"))
    frames, skipped = name_fields(frames_of(results)), []
    if "prometheus" in str((panel.get("source") or {}).get("type")):
        frames = bucket_frames(table_frames(frames, formats.get("table") or []), formats.get("heatmap") or [])
    for change in panel.get("transformations") or []:
        if change.get("disabled"):
            continue
        if apply := CHANGES.get(change.get("id")):
            frames = apply(frames, change.get("options") or {})
        else:
            skipped.append(str(change.get("id")))
    frames = configure(frames, panel)
    kind = kind_of(panel)
    if kind == "heat":
        found = heat(panel, frames)
        kind = "heat" if found else "other"
    if kind == "other" or (kind == "lines" and not any(f["type"] == "time" for x in frames for f in x["fields"])):
        kind = "lines" if any({"time", "number"} <= {f["type"] for f in x["fields"]} for x in frames) else "table"
    if kind != "heat":
        found = {"stat": stat, "lines": lines, "table": table, "bars": bars}.get(kind, lambda p, f: None)(panel, frames)
    if kind in ("gauge", "bargauge"):
        found = {"items": items(panel, frames)}
    elif kind == "pie":
        found = {"items": items(panel, frames, "palette-classic"), "donut": (panel.get("options") or {}).get("pieType") == "donut"}
    elif kind == "states":
        found = states(panel, frames, stop)
    elif kind == "logs":
        found = logs(frames)
    empty = not any(rows_in(f) for f in frames) or (kind == "lines" and not found["series"])
    return {"kind": kind, **found, "empty": empty, "skipped": skipped}

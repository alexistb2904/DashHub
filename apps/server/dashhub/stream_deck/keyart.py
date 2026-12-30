import functools
import json
import math
import re
import time
from collections import deque
from contextvars import ContextVar
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from ..dashboard import deck
from ..media import fonts, photos
from ..core import i18n, logic
from . import keytheme
from ..core.paths import ICONS, read_json

SUPPORT = {"button": "full", "dial": "full", "timer": "timer", "pomodoro": "timer", "slider": "slider",
           **dict.fromkeys(("clock", "worldclock", "value", "text", "gauge", "goal", "rings", "graph", "stat", "linechart", "barchart", "piechart",
                            "ranking", "funnel", "heatmap", "statusgrid", "timeline"), "simple")}
SUPPORT.update({"media.player": "keys", "discord.controls": "keys", "discord.lobby": "keys", "discord.soundboard": "keys", "soundboard.board": "keys", "discord.mixer": "keys",
                "discord.voice": "simple", "discord.channel": "simple", "media.lyrics": "lyrics"})
CARD_ICONS, CARD_NAMES = {"web": "globe", "html": "window"}, {"web": "Web", "html": "HTML"}

SS = 3
TILE, ALERT, LIVE = "#1f1e25", "#c0392b", "#5fd38d"
LATIN = ("seguisb.ttf", "segoeui.ttf", "SFNS.ttf", "Helvetica.ttc", "DejaVuSans-Bold.ttf", "DejaVuSans.ttf", "NotoSans-Regular.ttf")
WIDE = ("msyh.ttc", "YuGothM.ttc", "malgun.ttf", "PingFang.ttc", "NotoSansCJK-Regular.ttc")
SERIES = ("#5aa9e6", "#f2c14e", "#7bd389", "#c58af9", "#f28482")
COMMA = {"fr", "de", "es", "it", "pt", "nl", "pl", "ru", "uk", "tr", "id", "nb"}
MONTH_FIRST = {"en", "ja", "zh", "ko"}
LABEL_SIZES = {"s": 0.8, "m": 1, "l": 1.3, "xl": 1.7}
TEXT_SIZES = {"s": 0.85, "m": 1, "l": 1.2, "xl": 1.45}
ICON_SIZES = {"s": 0.34, "m": 0.46, "l": 0.62}


COMMANDS = re.compile(r"([MmLlHhVvCcSsQqTtAaZz])([^MmLlHhVvCcSsQqTtAaZz]*)")
NUMBER = re.compile(r"[\s,]*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)")
FLAG = re.compile(r"[\s,]*([01])")
ARGS = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}
CURVE = 12


def pillow():
    # The pictures weigh 1.3 MB: they come with the first key drawn, and most people have no Stream Deck.
    global Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps
    from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps


@functools.cache
def icons():
    return read_json(Path(__file__).resolve().parents[1] / "assets" / "remix.json", {})


def _numbers(text, arc):
    out, at = [], 0
    while True:
        # A minified arc glues its two flags to what follows ("0 011 1").
        m = (FLAG if arc and len(out) % 7 in (3, 4) else NUMBER).match(text, at)
        if not m:
            return out
        out.append(float(m.group(1)))
        at = m.end()


def _cubic(p0, p1, p2, p3):
    return [tuple(u ** 3 * a + 3 * u * u * t * b + 3 * u * t * t * c + t ** 3 * d for a, b, c, d in zip(p0, p1, p2, p3))
            for t, u in ((i / CURVE, 1 - i / CURVE) for i in range(1, CURVE + 1))]


def _arc(x1, y1, rx, ry, turn, large, sweep, x2, y2):
    if not rx or not ry or (x1, y1) == (x2, y2):
        return [(x2, y2)]
    rx, ry, turn = abs(rx), abs(ry), math.radians(turn)
    c, s = math.cos(turn), math.sin(turn)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    xp, yp = c * dx + s * dy, -s * dx + c * dy
    grow = math.sqrt(max(xp * xp / (rx * rx) + yp * yp / (ry * ry), 1))
    rx, ry = rx * grow, ry * grow
    below = rx * rx * yp * yp + ry * ry * xp * xp
    k = math.sqrt(max((rx * rx * ry * ry - below) / below, 0)) * (-1 if large == sweep else 1) if below else 0
    cxp, cyp = k * rx * yp / ry, -k * ry * xp / rx
    cx, cy = c * cxp - s * cyp + (x1 + x2) / 2, s * cxp + c * cyp + (y1 + y2) / 2
    start = math.atan2((yp - cyp) / ry, (xp - cxp) / rx)
    span = math.atan2((-yp - cyp) / ry, (-xp - cxp) / rx) - start
    if sweep and span < 0:
        span += 2 * math.pi
    elif not sweep and span > 0:
        span -= 2 * math.pi
    steps = max(4, int(abs(span) / (math.pi / 16)))
    angles = [start + span * i / steps for i in range(1, steps)]
    return [(cx + rx * math.cos(a) * c - ry * math.sin(a) * s, cy + rx * math.cos(a) * s + ry * math.sin(a) * c) for a in angles] + [(x2, y2)]


def outline(d):
    shapes, shape, x, y, sx, sy, last, ctrl = [], [], 0.0, 0.0, 0.0, 0.0, "", (0.0, 0.0)
    for cmd, rest in COMMANDS.findall(d):
        op, rel = cmd.upper(), cmd.islower()
        numbers = _numbers(rest, op == "A")
        size = ARGS[op]
        for n in range(max(len(numbers) // size, 1) if size else 1):
            a = numbers[n * size:(n + 1) * size]
            if len(a) < size:
                break
            ox, oy = (x, y) if rel else (0.0, 0.0)
            if op == "Z":
                if len(shape) > 2:
                    shapes.append(shape)
                x, y, shape = sx, sy, [(sx, sy)]
            elif op == "M" and n == 0:
                if len(shape) > 2:
                    shapes.append(shape)
                x, y = sx, sy = a[0] + ox, a[1] + oy
                shape = [(x, y)]
            elif op in "ML":
                x, y = a[0] + ox, a[1] + oy
                shape.append((x, y))
            elif op == "H":
                x = a[0] + ox
                shape.append((x, y))
            elif op == "V":
                y = a[0] + oy
                shape.append((x, y))
            elif op in "CS":
                mirror = (2 * x - ctrl[0], 2 * y - ctrl[1]) if last in ("C", "S") else (x, y)
                p1 = (a[0] + ox, a[1] + oy) if op == "C" else mirror
                ctrl, end = (a[-4] + ox, a[-3] + oy), (a[-2] + ox, a[-1] + oy)
                shape += _cubic((x, y), p1, ctrl, end)
                x, y = end
            elif op in "QT":
                ctrl = (a[0] + ox, a[1] + oy) if op == "Q" else (2 * x - ctrl[0], 2 * y - ctrl[1]) if last in ("Q", "T") else (x, y)
                end = (a[-2] + ox, a[-1] + oy)
                near, far = [(p + 2 * (q - p) / 3) for p, q in zip((x, y), ctrl)], [(p + 2 * (q - p) / 3) for p, q in zip(end, ctrl)]
                shape += _cubic((x, y), near, far, end)
                x, y = end
            elif op == "A":
                end = (a[5] + ox, a[6] + oy)
                shape += _arc(x, y, a[0], a[1], a[2], bool(a[3]), bool(a[4]), *end)
                x, y = end
            last = op
    if len(shape) > 2:
        shapes.append(shape)
    return shapes


@functools.lru_cache(maxsize=512)
def icon_mask(name, px):
    d = icons().get(name)
    if not d or px < 2:
        return None
    # shortcut: shapes are combined even-odd, which matches Remix's cut-outs. An icon that overlaps two filled shapes would show a hole.
    scale, mask = px / 24, Image.new("1", (px, px))
    for shape in outline(d):
        layer = Image.new("1", (px, px))
        ImageDraw.Draw(layer).polygon([(px_ * scale, py_ * scale) for px_, py_ in shape], fill=1)
        mask = ImageChops.logical_xor(mask, layer)
    return mask.convert("L")


@functools.lru_cache(maxsize=64)
def picture(name, mtime):
    try:
        with Image.open(ICONS / Path(name).name) as img:
            return img.convert("RGBA")
    except (OSError, ValueError):
        return None


THEMED = "#theme"


def _themed(icon):
    """An imported image that takes the colors of the theme: only its shape is kept."""
    return str(icon).startswith("img:") and str(icon).endswith(THEMED)


def _picture(icon):
    name = icon[4:].removesuffix(THEMED)
    try:
        return picture(name, (ICONS / Path(name).name).stat().st_mtime)
    except OSError:
        return None


OKLCH = re.compile(r"oklch\(\s*([\d.]+)(%?)\s+([\d.]+)\s+([\d.]+)")


def rgb(value, fallback=TILE):
    m = OKLCH.match(str(value or ""))
    if m:
        light, chroma, hue = float(m[1]) / (100 if m[2] else 1), float(m[3]), math.radians(float(m[4]))
        a, b = chroma * math.cos(hue), chroma * math.sin(hue)
        l, m_, s = ((light + p * a + q * b) ** 3 for p, q in ((0.3963377774, 0.2158037573), (-0.1055613458, -0.0638541728), (-0.0894841775, -1.2914855480)))
        linear = (4.0767416621 * l - 3.3077115913 * m_ + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m_ - 0.3413193965 * s,
                  -0.0041960863 * l - 0.7034186147 * m_ + 1.7076147010 * s)
        return tuple(round(255 * min(max(12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055, 0), 1)) for v in linear)
    from PIL import ImageColor

    try:
        return ImageColor.getrgb(str(value))[:3]
    except ValueError:
        return ImageColor.getrgb(fallback)[:3]


def ink(background, dim=False):
    r, g, b = background
    dark = 0.2126 * r + 0.7152 * g + 0.0722 * b < 150
    return ((168, 160, 154) if dim else (240, 235, 231)) if dark else ((70, 66, 64) if dim else (24, 22, 22))


FONT = ContextVar("font", default="")
HEAVIER = {b"SemiBold", b"Semibold Display"}


@functools.lru_cache(maxsize=32)
def _files(family):
    # The font of a theme: a kind of font, a file it brought, or a family of this computer.
    if family in keytheme.FACES:
        return keytheme.FACES[family]
    own = photos.find(family) or fonts.installed().get(fonts.find(family))
    return (str(own),) if own else ()


@functools.lru_cache(maxsize=128)
def _font(px, wide, family):
    for name in (*(() if wide or not family else _files(family)), *(WIDE if wide else LATIN)):
        try:
            face = ImageFont.truetype(name, px)
        except OSError:
            continue
        try:
            weight = next((n for n in face.get_variation_names() if n in ({b"SemiBold Condensed"} if family == "condensed" else HEAVIER)), None)
            if weight:
                face.set_variation_by_name(weight)
        except (OSError, NotImplementedError):
            pass
        return face
    return ImageFont.load_default(px)


def font(px, wide):
    return _font(px, wide, FONT.get())


def _fit(draw, text, width, px, smallest):
    wide = any(ord(ch) > 0x2E80 for ch in text)
    while True:
        face = font(max(int(px), 6), wide)
        if draw.textlength(text, font=face) <= width or px <= smallest:
            break
        px -= max(px * 0.08, 1)
    while len(text) > 1 and draw.textlength(text, font=face) > width:
        text = text[:-2].rstrip() + "…"
    return face, text


def _text(draw, xy, text, width, px, fill, anchor="mm", smallest=None):
    if text:
        face, text = _fit(draw, text, width, px, smallest or px * 0.62)
        draw.text(xy, text, font=face, fill=fill, anchor=anchor)


def _icon(canvas, icon, box, fill, cover=False):
    x, y, size = (int(v) for v in box)
    if str(icon).startswith("img:"):
        img = _picture(icon)
        if img is None:
            return False
        if _themed(icon):
            shape, img = img.getchannel("A"), Image.new("RGBA", img.size, fill)
            img.putalpha(shape)
        if cover:
            img = ImageOps.fit(img, canvas.size, Image.LANCZOS) if cover != "contain" else ImageOps.contain(img, canvas.size, Image.LANCZOS)
            canvas.paste(img, ((canvas.width - img.width) // 2, (canvas.height - img.height) // 2), img)
            return True
        img = img.copy()
        img.thumbnail((size, size), Image.LANCZOS)
        canvas.paste(img, (x + (size - img.width) // 2, y + (size - img.height) // 2), img)
        return True
    mask = icon_mask(icon, size)
    if mask is None:
        return False
    canvas.paste(Image.new("RGB", mask.size, fill), (x, y), mask)
    return True


def _lookup(state, template, params):
    def filled(m):
        value = params.get(m[1])
        value = "" if value is None or value is False else str(value)
        return value.lower() if m[2] == "lower" else value

    node = state
    for seg in str(template).split("."):
        seg = re.sub(r"\{(\w+)(?:\|(\w+))?\}", filled, seg)
        node = node.get(seg) if isinstance(node, dict) else node[int(seg)] if isinstance(node, list) and seg.isdigit() and int(seg) < len(node) else None
    return node


def _defaults(meta, params):
    return {**{f["key"]: f.get("default") for f in meta.get("fields") or ()}, **params}


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _part(value):
    return round(min(max(value, 0), 1), 3)


def _size(w):
    return max(int(_number(w.get("w"))) // 2, 1), max(int(_number(w.get("h"))) // 2, 1)


def _plain(n, digits=1):
    text = f"{n:.{digits}f}"
    text = text.rstrip("0").rstrip(".") if "." in text else text
    return text.replace(".", ",") if i18n.current() in COMMA else text


def fmt(n, how=None, unit=""):
    if n is None or n != n:
        return "…"
    if how == "percent":
        text = f"{_plain(n)} %"
    elif how in ("duration", "minutes"):
        s = round(n)
        h, m = s // 3600, s % 3600 // 60
        text = f"{h} h {m:02}" if h else f"{m} min" if how == "minutes" else f"{m}:{s % 60:02}" if m else f"{s} s"
    elif how == "full":
        text = f"{n:,.2f}".rstrip("0").rstrip(".").replace(",", " ")
        text = text.replace(".", ",") if i18n.current() in COMMA else text
    else:
        step = next(((size, sign) for size, sign in ((1e9, "G"), (1e6, "M"), (1e3, "k")) if abs(n) >= size), None)
        text = f"{_plain(n / step[0])} {step[1]}" if step else _plain(n, 2)
    return f"{text} {unit}" if unit else text


def _date(day):
    return f"{day.month}/{day.day}" if i18n.current() in MONTH_FIRST else f"{day.day}/{day.month:02}"


def _nice(label):
    try:
        return _date(date.fromisoformat(label[:10])) if re.match(r"\d{4}-\d{2}-\d{2}", label) else label
    except ValueError:
        return label


def _leaf(path):
    return str(path or "").rpartition(".")[2]


NAMES = ("name", "label", "title", "day", "date", "time")


def _rows(data, x="", y=""):
    def value(item):
        if isinstance(item, dict):
            item = logic.resolve(item, y) if y else next((v for v in item.values() if isinstance(v, (int, float)) and not isinstance(v, bool)), 0)
        return _number(item)

    def name(item, i):
        if not isinstance(item, dict):
            return str(i + 1)
        if not x:
            return next((item[k] for k in NAMES if isinstance(item.get(k), str) and item[k]), str(i + 1))
        found = logic.resolve(item, x)
        return "" if found is None else str(found)

    if isinstance(data, list):
        return [(name(item, i), value(item)) for i, item in enumerate(data)]
    if isinstance(data, dict):
        return [(str(label), value(item)) for label, item in data.items()]
    return []


def _big(text, top="", **more):
    return {"t": "big", "text": text, "top": top, **more}


def _say(text, keys):
    words, out = [word for word in re.split(r"[ \t\r\n]+", str(text)) if word], []
    if sum(map(len, words)) + len(words) <= 9:
        return [_big(" ".join(words))] if words else []
    for left in range(keys, 0, -1):
        share, take = sum(map(len, words)) / left, 0
        while take < max(len(words) - left + 1, min(len(words), 1)) and (not take or sum(map(len, words[:take + 1])) <= share * 1.15):
            take += 1
        out.append(" ".join(words[:take]))
        words = words[take:]
    return [{"t": "words", "text": part} for part in out if part]


def _labels(w, rule):
    listed = [l for l in (w.get("labels") or [])[:4] if isinstance(l, dict)]
    labels = [({**l, "text": w.get("label", l.get("text"))} if i == 0 else l) for i, l in enumerate(listed)] or [{"text": w.get("label") or ""}]
    out = []
    for i, l in enumerate(labels):
        over = (rule or {}).get(f"label{i + 1}" if i else "label")
        out.append({**l, "text": (over if isinstance(over, str) and over else l.get("text")) or ""})
    return out


def rule_of(state, w):
    rules = [r for r in w.get("rules") or [] if isinstance(r, dict)]
    if w.get("cycle"):
        at = int(_number((state.get("states") or {}).get(w["id"]))) - 1
        return rules[at] if 0 <= at < len(rules) else None
    return next((r for r in rules if (logic.test_all(state, r["conds"], r.get("join")) if r.get("conds")
                                      else r.get("path") and logic.test(state, r["path"], r.get("op", "true"), r.get("value")))), None)


def _button(host, w, wide, high):
    if armed(w):
        hold = isinstance(ARMED[w["id"]][0], tuple)
        return {"kind": "button", "icon": "lock" if hold else w.get("icon"), "size": "s", "fit": "contain", "on": True, "bg": None,
                "labels": [{"text": i18n.t("core.hold_n_seconds", n=PROOF) if hold else i18n.t("core.press_again"), "pos": "auto", "size": "m", "color": None}]}
    state = host.state
    first = next(iter(w.get("actions") or []), None) or {}
    meta = (host.actions.get(first.get("do")) or ({},))[0]
    active = bool(_lookup(state, meta["active"], _defaults(meta, first))) if meta.get("active") else False
    icon = w.get("iconOn") if active and w.get("iconOn") else w.get("icon")
    rule, background = rule_of(state, w), None
    if rule:
        icon, background = rule.get("icon") or icon, rule.get("color") or None
        if isinstance(rule.get("active"), bool):
            active = rule["active"]
    if active and w.get("bgOn") and not background:
        background = w["bgOn"]
    labels = [] if w.get("showLabel") is False else [{"text": logic.render(l["text"], state), "pos": l.get("pos") or "auto",
                                                      "size": l.get("size") or "m", "color": l.get("color")} for l in _labels(w, rule)]
    lit = {key: w[f"{key}On"] for key in ("textColor", "iconColor") if active and w.get(f"{key}On")}
    return {"kind": "button", "icon": icon, "size": w.get("iconSize") or "m", "fit": w.get("iconFit") or "cover", "on": active, "bg": background or (None if active else w.get("bg")),
            "labels": [l for l in labels if l["text"]], "scale": TEXT_SIZES.get(w.get("textSize"), 1), **lit}


HELD = {}
ARMED = {}  # widget id: (what its next press confirms, when it was asked)
ARM_FOR = 4
PROOF = 3  # the seconds that holding a key takes to stand for the PIN code
FAILED = {}  # widget id: (why its last press failed, until when the keys say so)
SCROLL = {}  # widget id: the part of its list the keys show
MORE = "more"


def armed(w, what=None):
    asked = ARMED.get(w.get("id"))
    return bool(asked and time.monotonic() - asked[1] < ARM_FOR and what in (None, asked[0]))


def level_of(host, w):
    state, meta = host.state, (host.controls.get(w.get("control")) or ({},))[0]
    params = _defaults(meta, w)
    muted = bool(_lookup(state, meta["muted"], params)) if meta.get("muted") else False
    if w.get("control") == "brightness.level":
        level = ((state.get("brightness") or {}).get("levels") or {}).get(w.get("display") or "all")
    elif meta.get("pool") and meta.get("value") and params.get("target") in ("group", "others"):
        # A group or the other apps show the loudest of them, muted only when every one is. Same as the slider on a screen.
        if params["target"] == "group":
            members = [a for a in params.get("apps") or () if isinstance(a, str)]
        else:
            real = getattr(host, "_host", host)
            decks = (getattr(real, "deck", None), getattr(getattr(real, "mirror", None), "deck", None))
            cfg = next((d for d in decks if d and deck.find(d, w.get("id"))), {})
            skip = set(deck.with_others(cfg, w.get("id"), w)["skip"])
            members = [a for a in _lookup(state, meta["pool"], params) or () if isinstance(a, str) and a not in skip]
        found = [m for m in members if isinstance(_lookup(state, meta["value"], {**params, "app": m}), (int, float))]
        level = max((_lookup(state, meta["value"], {**params, "app": m}) for m in found), default=None)
        muted = bool(found) and all(_lookup(state, meta["muted"], {**params, "app": m}) for m in found) if meta.get("muted") else False
    else:
        level = _lookup(state, meta["value"], params) if meta.get("value") else 0
    held = HELD.get(w.get("id"))
    if held and held[1] > time.monotonic():
        level = held[0]
    return _part(_number(level)), muted, meta


def _axis(w):
    wide, high = _size(w)
    upright = w.get("direction") == "v" or (w.get("direction") != "h" and high >= wide)
    return upright, high if upright else wide


def slider_part(w, dx, dy):
    upright, length = _axis(w)
    at = dy if upright else dx
    return "mute" if length == 1 or at not in (0, length - 1) else "more" if (at == 0) == upright else "less"


def _slider(host, w, wide, high):
    level, muted, _ = level_of(host, w)
    upright, length = _axis(w)
    icon = "volume-off" if muted else w.get("icon") or "volume"
    share = f"{round(level * 100)} %" if w.get("showValue") is not False else ""
    if w.get("dial"):
        return {"faces": [{"t": "icon", "icon": icon, "foot": w.get("label") or "", "off": muted}, _big(share, bar=0 if muted else level)]}
    if length == 1:
        return {"faces": [{"t": "ring", "ratio": level, "icon": icon, "foot": share or w.get("label") or "", "off": muted}]}
    spot = (lambda i: [0, i]) if upright else (lambda i: [i, 0])
    more = 0 if upright else length - 1
    faces = [{"t": "icon", "icon": "plus", "at": spot(more), "foot": share if length == 2 else ""},
             {"t": "icon", "icon": "minus", "at": spot(length - 1 - more), "foot": (w.get("label") or "") if length == 2 else ""}]
    if length > 2:
        faces.append({"t": "icon", "icon": icon, "at": spot(length // 2), "foot": share or w.get("label") or ""})
    return {"faces": faces, "tank": {"ratio": level, "upright": upright, "off": muted}}


TIMERS = ("timer", "pomodoro")


def _js(v):
    return "undefined" if v is None else str(v).lower() if isinstance(v, bool) else str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)


def _minutes(v, fallback, least=1):
    return max(least, _number(fallback if v is None else v) or (fallback if least else 0))


def _span(seconds):
    s = int(seconds)
    return f"{s // 3600}:{s % 3600 // 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60:02}:{s % 60:02}"


def timing(host, w):
    if w.get("type") == "timer" and w.get("mode") == "date":
        until = _number(w.get("until")) / 1000
        left = max(0.0, until - time.time()) if until else 0.0
        return {"clock": {}, "elapsed": 0, "run": left > 0, "down": False, "date": True, "total": 0, "over": bool(until) and not left, "left": left}
    clock = (host.state.get("timer") or {}).get(w.get("id")) or {}
    since, pomodoro = clock.get("since"), w.get("type") == "pomodoro"
    elapsed = _number(clock.get("before")) + (max(0, time.time() * 1000 - since) / 1000 if since is not None else 0)
    was = f"{_js(w.get('work'))}/{_js(w.get('rest'))}" if pomodoro else _js(w.get("minutes"))
    own = (clock.get("set") if clock.get("was") == was else None) or []
    out = {"clock": clock, "elapsed": elapsed, "run": since is not None}
    if not pomodoro:
        down, total = w.get("mode") != "up", max(1, _number(own[0] if own else w.get("minutes")) or 5) * 60
        return {**out, "down": down, "total": total, "over": down and elapsed >= total, "left": max(0, total - elapsed) if down else elapsed}
    rounds = min(12, round(_minutes(w.get("rounds"), 4)))
    work, rest = own[0] if own else _minutes(w.get("work"), 25), own[1] if len(own) > 1 else _minutes(w.get("rest"), 5, 0)
    plan = [phase for n in range(1, rounds + 1) for phase in (("work", work * 60, n), ("break", (rest if n < rounds else _minutes(w.get("long"), 15, 0)) * 60, n))
            if phase[1] > 0]
    at = elapsed % sum(phase[1] for phase in plan)
    for kind, seconds, n in plan:
        if at < seconds:
            break
        at -= seconds
    return {**out, "down": True, "total": seconds, "over": False, "left": seconds - at, "phase": kind, "round": n, "rounds": rounds}


def timer_actions(host, w, gesture):
    t, now = timing(host, w), time.time() * 1000
    if t.get("date"):
        return []
    kept = {key: t["clock"][key] for key in ("set", "was") if key in t["clock"]}
    if gesture == "hold" or t["over"]:
        run = {"before": 0, "since": None, **kept}
    else:
        run = {"before": t["elapsed"], "since": None if t["run"] else now, **kept}
        if run["since"] and w.get("type") == "timer" and t["down"]:
            run["ends"] = now + (t["total"] - t["elapsed"]) * 1000
    actions = [{"do": "timer.set", "widget": w["id"], "run": run}]
    if run["since"] and not run["before"] and w.get("startSound") not in (None, "", "none"):
        actions.append({"do": "sound.play", "speaker": w.get("soundWhere") or "screens", "sound": w["startSound"]})
    return actions


def settable(host, w):
    # A countdown that has not started takes another duration.
    if w.get("type") != "timer" or w.get("mode") in ("up", "date"):
        return False
    t = timing(host, w)
    return not t["run"] and not t["elapsed"]


def timer_set(w, minutes, start=False):
    now = time.time() * 1000
    return [{"do": "timer.set", "widget": w["id"], "run": {"before": 0, "since": now if start else None, "set": [minutes], "was": _js(w.get("minutes")),
                                                          **({"ends": now + minutes * 60000} if start else {})}}]


def _timer(host, w, wide, high):
    t = timing(host, w)
    state = "check" if t["over"] else "calendar" if t.get("date") else "pause" if t["run"] else "play"
    if w["type"] == "pomodoro":
        work = t["phase"] == "work"
        name, mark, on = f"{t['round']}/{t['rounds']}", "target" if work else "sofa", t["run"] and not work
    else:
        name, mark, on = w.get("label") or "", None, t["over"]
    text = i18n.t("core.n_days_short", n=int(t["left"] // 86400)) if t.get("date") and t["left"] >= 86400 else _span(t["left"])
    time_ = _big(text, **({"bar": _part(t["left"] / t["total"])} if t["down"] and (t["run"] or t["elapsed"]) else {}))
    if wide * high == 1:
        return {"on": on, "faces": [{**time_, "top": name, "icon": state}]}
    return {"on": on, "faces": [{"t": "icon", "icon": state, "foot": name}, {**time_, "icon": mark}]}


FR = ["minuit", "une", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix", "onze", "midi"]
EN = ["midnight", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "noon"]


def in_words(h, m):
    five = round(m / 5) * 5
    to = five > 30
    hour, left = (h + to) % 24, (60 - five if to else five) // 5
    n = hour if hour in (0, 12) else hour % 12
    if i18n.current() == "fr":
        name = FR[n] if n in (0, 12) else f"{FR[n]} {'heure' if n == 1 else 'heures'}"
        after = (["", "moins cinq", "moins dix", "moins le quart", "moins vingt", "moins vingt-cinq"] if to
                 else ["", "cinq", "dix", "et quart", "vingt", "vingt-cinq", "et demi" if n in (0, 12) else "et demie"])[left]
        return f"Il est {name} {after}".strip()
    if not left:
        return f"It's {EN[n]}" if n in (0, 12) else f"It's {EN[n]} o'clock"
    return f"It's {['', 'five', 'ten', 'quarter', 'twenty', 'twenty-five', 'half'][left]} {'to' if to else 'past'} {EN[n]}"


def _now(zone=None):
    try:
        return datetime.now(ZoneInfo(zone)) if zone else datetime.now().astimezone()
    except (KeyError, ValueError, OSError):
        return datetime.now().astimezone()


def _city(zone):
    return str(zone or "").rpartition("/")[2].replace("_", " ")


def _half(w):
    return str(w["hours"]) == "12" if w.get("hours") else i18n.half_day()


def _clock(host, w, wide, high):
    keys, now, design = wide * high, _now(w.get("zone")), w.get("design") or "digital"
    half, seconds = _half(w), bool(w.get("seconds"))
    hour, minute, second = str(now.hour % 12 or 12) if half else f"{now.hour:02}", f"{now.minute:02}", f"{now.second:02}"
    place, day = w.get("label") or _city(w.get("zone")), _date(now) if w.get("date", True) is not False else ""
    if design == "words":
        return {"faces": _say(in_words(now.hour, now.minute), keys)}
    if design == "binary":
        pairs = [hour.zfill(2), minute] + ([second] if seconds else [])
        shown = min(keys, len(pairs))
        return {"faces": [{"t": "bits", "digits": "".join(pairs[i * len(pairs) // shown:(i + 1) * len(pairs) // shown])} for i in range(shown)]}
    if design == "analog":
        dial = {"t": "dial", "h": now.hour % 12 + now.minute / 60, "m": now.minute, "s": now.second if seconds else None}
        return {"faces": [dial, _big(f"{hour}:{minute}", place, foot=day)]}
    if design == "hour":
        head = _big(hour, place, foot=day)
        return {"faces": [{**head, "bar": _part(now.minute / 60)}]} if keys == 1 else {"faces": [head], "body": {"t": "bar", "ratio": _part(now.minute / 60)}}
    if keys == 1:
        return {"faces": [_big(f"{hour}:{minute}", place or (day if seconds else ""), foot=f":{second}" if seconds else day)]}
    more = [text for text in (second if seconds else "", day, place) if text][:keys - 2]
    faces = [_big(hour, "" if place in more else place, foot="" if day in more else day),
             _big(minute, ("PM" if now.hour >= 12 else "AM") if half else "", foot=f":{second}" if seconds and second not in more[:1] else "")]
    faces += [face for text in more for face in _say(text, 1)]
    for row in ("top", "foot"):
        if any(face.get(row) for face in faces):
            faces = [{**face, row: face.get(row) or " "} if face["t"] == "big" else face for face in faces]
    return {"faces": faces}


def _world(host, w, wide, high):
    here, faces = datetime.now().astimezone().utcoffset(), []
    for zone in [z for z in (w.get("zones") if isinstance(w.get("zones"), list) else []) if isinstance(z, str)][:wide * high]:
        try:
            at = datetime.now(ZoneInfo(zone))
        except (KeyError, ValueError, OSError):
            continue
        gap = round((at.utcoffset() - here).total_seconds() / 60)
        shift = f"{'+' if gap > 0 else '−'}{abs(gap) // 60}{f':{abs(gap) % 60:02}' if abs(gap) % 60 else ''} h" if gap else ""
        time_ = at.strftime("%I:%M").lstrip("0") if _half(w) else at.strftime("%H:%M")
        faces.append(_big(time_, _city(zone), foot=shift, icon="moon" if at.hour < 7 or at.hour >= 20 else "sun"))
    return {"faces": faces or [{"t": "icon", "icon": "globe", "off": True}]}


TRAILS = {}
KINDS = {"cpu": "cpu", "ram": "memory", "gpu": "monitor", "vram": "layers", "disk": "disk", "battery": "battery"}


def _trail(key, value):
    if len(TRAILS) > 200:
        TRAILS.clear()
    trail = TRAILS.setdefault(key, [deque(maxlen=60), 0.0])
    if time.monotonic() - trail[1] >= 2:
        trail[0].append(value)
        trail[1] = time.monotonic()
    return list(trail[0])


def _columns(wide, high):
    return wide - 1 if high == 1 and wide > 1 else wide


def _empty(w, icon):
    return {"faces": [{"t": "icon", "icon": w.get("icon") or icon, "foot": w.get("label") or "", "off": True}]}


def _charted(head, plot, keys, values=(), how=None):
    if keys == 1:
        return {"faces": [{**head, "mini": plot}]}
    return {"faces": [head] + ([_big(fmt(max(values), how), "max"), _big(fmt(min(values), how), "min")] if values else []), "body": plot}


# Same as PALETTES in apps/ui/src/widgets/paints.ts.
PALETTES = {
    "vivid": ("#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"),
    "classic": ("#73bf69", "#f2cc0c", "#8ab8ff", "#ff780a", "#f2495c", "#5794f2", "#b877d9", "#96d98d"),
    "soft": ("#8fb8ec", "#f0b08a", "#8fd0b5", "#e6cc85", "#e3a3c4", "#b5a9ee"),
    "ocean": ("#2f8fd8", "#35b5b0", "#7cc4f0", "#4a6fd0", "#8fdcc8", "#5a8fa8"),
    "sunset": ("#e8604c", "#f2a144", "#d9477f", "#f5c95c", "#a34a8c", "#f08a6c"),
    "forest": ("#4a9c5d", "#a3b84a", "#2f7f78", "#d0b45c", "#7cc48a", "#8a7a4a"),
}


def _paint(w, name, i, value=None):
    rows = lambda key: [r for r in w.get(key) or [] if isinstance(r, dict) and r.get("color")] if isinstance(w.get(key), list) else []
    named = next((r["color"] for r in rows("colors") if str(r.get("name") or "").strip().lower() == str(name or "").strip().lower()), None)
    if named:
        return named
    steps = [(_number(r["value"]), r["color"]) for r in rows("steps") if r.get("value") not in (None, "")]
    reached = [s for s in steps if value is not None and s[0] <= value]
    if reached:
        return max(reached, key=lambda s: s[0])[1]
    palette = w["palette"] if isinstance(w.get("palette"), list) else PALETTES.get(w.get("palette") or "", ())
    return palette[i % len(palette)] if palette else None


def _painted(face, paint):
    return {**face, "paint": paint} if paint else face


def _gauge(host, w, wide, high):
    raw, least, most = _number(logic.resolve(host.state, w.get("path") or "")), _number(w.get("min")), _number(w.get("max")) or 100
    part, paint = _part((raw - least) / (most - least)) if most > least else 0, _paint({"steps": w.get("steps")}, "", 0, raw)
    alert = not w.get("steps") and raw / most >= (_number(w.get("alert")) or 85) / 100
    label, text = w.get("label") or _leaf(w.get("path")), f"{_plain(raw)} {w.get('unit') or ''}".strip()
    ring = _painted({"t": "ring", "ratio": part, "alert": alert}, paint)
    if wide * high == 1:
        return {"faces": [{**ring, "text": text, "foot": label}]}
    return {"faces": [_big(text, label), {**ring, "text": f"{round(ring['ratio'] * 100)} %"}], "body": _painted({"t": "bar", "ratio": part, "alert": alert, "ends": [_plain(least), _plain(most)]}, paint)}


def _goal(host, w, wide, high):
    raw, goal = logic.resolve(host.state, w.get("path") or ""), _number(w.get("goal")) or 100
    share = _part(_number(raw) / goal)
    ring = _painted({"t": "ring", "ratio": share, "text": f"{round(share * 100)} %"}, _paint({"steps": w.get("steps")}, "", 0, _number(raw)))
    text = fmt(None if raw is None else _number(raw), w.get("format"), w.get("unit") or "")
    if wide * high == 1:
        return {"faces": [{**ring, "foot": w.get("label") or text}]}
    return {"faces": [ring, _big(text, w.get("label") or "", icon=w.get("icon"), foot=f"/ {fmt(goal, w.get('format'), w.get('unit') or '')}")]}


def _measures(state, keys, device):
    system = state.get("system") or {}
    gpus = system.get("gpus") or [{"gpu": system.get("gpu"), "vram": system.get("vram")}]
    disks = system.get("disks") or [{"name": "", "percent": system.get("disk"), "system": True}]
    known = {"cpu": ("CPU", system.get("cpu")), "ram": ("RAM", system.get("ram"))}
    for i, g in enumerate(gpus):
        n, key = f" {i + 1}" if len(gpus) > 1 else "", f":{i + 1}" if i else ""
        known.update({f"gpu{key}": (f"GPU{n}", g.get("gpu")), f"vram{key}": (f"VRAM{n}", g.get("vram"))})
    for d in disks:
        known["disk" if d.get("system") else f"disk:{d.get('name')}"] = (str(d.get("name") or ""), d.get("percent"))
    batteries, out = (state.get("battery") or {}).get("list") or [], []
    for key in keys:
        kind, _, rest = str(key).partition(":")
        name = rest or device if kind == "battery" else None
        d = next((b for b in batteries if not name or str(b.get("name", "")).lower() == str(name).strip().lower()), None) if kind == "battery" else None
        if d:
            icon = "battery-charging" if d.get("charging") else d.get("icon") if d.get("icon") in icons() else "battery"
            out.append({"t": "ring", "ratio": _part(_number(d.get("level")) / 100), "icon": icon, "foot": f"{round(_number(d.get('level')))} %",
                        "alert": _number(d.get("level")) <= 20 and not d.get("charging"), "off": bool(d.get("offline"))})
        elif kind != "battery" or rest:
            name, level = known.get(key) or (rest or kind.replace("_", " ").upper(), None)
            out.append({"t": "ring", "ratio": _part(_number(level) / 100), "text": "…" if level is None else str(round(_number(level))),
                        "foot": name, "icon": None if name else KINDS.get(kind), "alert": _number(level) >= 85, "off": level is None})
    return out


def _rings(host, w, wide, high):
    faces = _measures(host.state, w.get("metrics") or ["cpu", "ram", "gpu"], w.get("device"))
    return {"faces": [_painted(f, _paint(w, f["foot"], i)) for i, f in enumerate(faces)]} if faces else _empty(w, "battery")


def _graph(host, w, wide, high):
    now = _number(logic.resolve(host.state, w.get("path") or ""))
    points = _trail((w.get("id"), w.get("path")), round(now, 2))
    head = _big(f"{_plain(now)} {w.get('unit') or ''}".strip(), w.get("label") or _leaf(w.get("path")))
    return _charted(head, {"t": "plot", "series": [points], "paints": [_paint(w, _leaf(w.get("path")), 0, now)], "top": _number(w.get("max", 100)), "span": 59}, wide * high, points)


def _stat(host, w, wide, high):
    state = host.state
    raw = logic.resolve(state, w["path"]) if w.get("path") else None
    value = None if raw in (None, "") else _number(raw)
    before = _number(logic.resolve(state, w["compare"])) if w.get("compare") else 0
    delta = (value - before) / before if value is not None and before > 0 else 0
    moved = abs(delta) >= 0.0005
    head = _big(fmt(value, w.get("format"), w.get("unit") or ""), w.get("label") or "", icon=w.get("icon"),
                foot=f"{'+' if delta > 0 else '−'}{round(abs(delta) * 100)} %" if moved else "",
                tone="" if w.get("neutral") or not moved else "up" if (delta < 0) == bool(w.get("invert")) else "down")
    head, paint = _painted(head, _paint({"steps": w.get("steps")}, "", 0, value)), _paint(w, w.get("label") or _leaf(w.get("path")), 0, value)
    trend = [v for _, v in _rows(logic.resolve(state, w["trend"]), "", w.get("trendKey") or "")] if w.get("trend") else []
    return _charted(head, {"t": "plot", "series": [trend[-120:]], "paints": [paint]}, wide * high) if len(trend) > 1 else {"faces": [head]}


def _linechart(host, w, wide, high):
    data = logic.resolve(host.state, w.get("path") or "")
    fields = [key.strip() for key in str(w.get("valueKey") or "").split(",") if key.strip()] or [""]
    series = [[v for _, v in _rows(data, w.get("labelKey") or "", key)][-120:] for key in fields[:6]]
    if not series[0]:
        return _empty(w, "line-chart")
    head = _big(fmt(series[0][-1], w.get("format"), w.get("unit") or ""), w.get("label") or "", icon=w.get("icon"))
    names = [n.strip() for n in str(w.get("names") or "").split(",")]
    paints = [_paint(w, (names[i:] or [""])[0] or key, i, series[0][-1] if len(series) == 1 else None) for i, key in enumerate(fields[:6])]
    return _charted(head, {"t": "plot", "series": series, "paints": paints, "area": w.get("area") is not False}, wide * high, [v for values in series for v in values], w.get("format"))


def _barchart(host, w, wide, high):
    rows = _rows(logic.resolve(host.state, w.get("path") or ""), w.get("labelKey") or "", w.get("valueKey") or "")
    values = [v for _, v in rows][-min(int(_number(w.get("max")) or 30), 6 * _columns(wide, high)):]
    if not values:
        return _empty(w, "chart")
    head = _big(fmt(values[-1] if w.get("hideTotal") else sum(values), w.get("format"), w.get("unit") or ""), w.get("label") or "", icon=w.get("icon"))
    return _charted(head, _painted({"t": "bars", "values": values}, _paint({"palette": w.get("palette")}, "", 0)), wide * high, values, w.get("format"))


def _piechart(host, w, wide, high):
    rows = sorted((r for r in _rows(logic.resolve(host.state, w.get("path") or ""), w.get("labelKey") or "", w.get("valueKey") or "") if r[1] > 0),
                  key=lambda r: -r[1])
    most = max(2, int(_number(w.get("max")) or 5))
    if len(rows) > most:
        rows = rows[:most - 1] + [(f"+{len(rows) - most + 1}", sum(v for _, v in rows[most - 1:]))]
    total = sum(v for _, v in rows)
    if not total:
        return _empty(w, "pie-chart")
    hole = w.get("donut") is not False
    paints = [_paint(w, _nice(label), i) for i, (label, _) in enumerate(rows)]
    donut = {"t": "donut", "paints": paints, "shares": [round(v / total, 4) for _, v in rows], "hole": hole, "text": fmt(total, w.get("format")) if hole else ""}
    return {"faces": [donut] + [_painted(_big(f"{_plain(v / total * 100)} %", _nice(label), bar=_part(v / total), color=i), paints[i]) for i, (label, v) in enumerate(rows)]}


def _ranks(host, w, wide, high):
    funnel = w["type"] == "funnel"
    rows = _rows(logic.resolve(host.state, w.get("path") or ""), w.get("labelKey") or "", w.get("valueKey") or "")
    rows = (rows if funnel else sorted(rows, key=lambda r: -r[1]))[:int(_number(w.get("max")) or (8 if funnel else 5))]
    if not rows:
        return _empty(w, "funnel" if funnel else "ranking")
    base = rows[0][1] if funnel else max(v for _, v in rows)
    return {"faces": [_painted(_big(fmt(v, w.get("format"), w.get("unit") or ""), _nice(label) or "…", bar=_part(v / base) if base else 0), _paint(w, _nice(label), i, v))
                      for i, (label, v) in enumerate(rows)]}


def _figure(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _said(value):
    return i18n.t("core.pc_on" if value else "core.pc_off") if isinstance(value, bool) else "–" if value in (None, "") else str(value)


def _statuses(host, w, wide, high):
    data, key, faces = logic.resolve(host.state, w.get("path") or ""), w.get("valueKey") or "", []
    items = list(data.values()) if isinstance(data, dict) else data if isinstance(data, list) else []
    for i, ((label, _), item) in enumerate(zip(_rows(data, w.get("labelKey") or "", key)[:int(_number(w.get("max")) or 24)], items)):
        raw = item
        if isinstance(item, dict):
            others = sorted((v for k, v in item.items() if k not in NAMES), key=lambda v: not isinstance(v, (int, float)))
            raw = logic.resolve(item, key) if key else item.get("value", others[0] if others else None)
        number = None if isinstance(raw, bool) or _figure(raw) is None else _figure(raw)
        text = fmt(number, w.get("format"), w.get("unit") or "") if number is not None else _said(raw)
        paint = _paint({"colors": w.get("colors")}, raw if isinstance(raw, str) else text, i) or _paint(w, _nice(label), i, number)
        faces.append(_painted(_big(text, _nice(label) or "…", bar=1), paint))
    return {"faces": faces, "more": True} if faces else _empty(w, "grid")


def _states(host, w, wide, high):
    paths = [p for p in w.get("paths") or [] if isinstance(p, str)][:12]
    names, faces = [n.strip() for n in str(w.get("names") or "").split(",")], []
    for i, path in enumerate(paths):
        value = logic.resolve(host.state, path)
        text = _said(value)
        faces.append(_painted({"t": "words", "text": text, "top": (names[i:] or [""])[0] or _leaf(path), "off": value in (None, "", False)}, _paint(w, text, i) if value else None))
    return {"faces": faces, "more": True} if faces else _empty(w, "clock")


def _heatmap(host, w, wide, high):
    rows = _rows(logic.resolve(host.state, w.get("path") or ""), w.get("labelKey") or "day", w.get("valueKey") or "")
    by_day, today, weeks = {label[:10]: v for label, v in rows}, date.today(), 7 * _columns(wide, high)
    start = today - timedelta(days=(weeks - 1) * 7 + today.weekday())
    values = [by_day.get((start + timedelta(days=i)).isoformat(), 0) if start + timedelta(days=i) <= today else None for i in range(weeks * 7)]
    most = max(v or 0 for v in values)
    heat = {"t": "heat", "cells": [-1 if v is None else math.ceil(max(v, 0) / most * 4) if most else 0 for v in values]}
    if wide * high == 1:
        return {"faces": [], "body": heat}
    return {"faces": [_big(fmt(sum(v or 0 for v in values), w.get("format"), w.get("unit") or ""), w.get("label") or "", icon=w.get("icon"))], "body": heat}


def _value(host, w, wide, high):
    text, label, icon = logic.render(w.get("text") or "", host.state).strip() or "…", w.get("label") or "", w.get("icon")
    if wide * high == 1:
        return {"faces": [{**_say(text, 1)[0], "top": label, "icon": icon}]}
    head = [{"t": "icon", "icon": icon, "foot": label}] if icon else [{"t": "words", "text": label, "off": True}] if label else []
    return {"faces": head + _say(text, wide * high - len(head))}


def _note(host, w, wide, high):
    return {"faces": _say(logic.render(w.get("text") or "", host.state), wide * high)}


def _card(host, w, wide, high):
    kind = w.get("type")
    meta, owner = host.widget_meta(kind) or {}, host.plugins.get(str(kind).split(".")[0])
    name = i18n.t(meta["label"], i18n.folder_of(owner)) if meta.get("label") else CARD_NAMES.get(kind) or _leaf(kind)
    if kind == "web":
        name = urlsplit(logic.render(w.get("url") or "", host.state).strip()).hostname or name
    label = w.get("label") or name
    icon = {"t": "icon", "icon": w.get("icon") or meta.get("icon") or CARD_ICONS.get(kind) or "grid", "off": True}
    if wide * high > 1:
        return {"faces": [icon] + [{**face, "off": True} for face in _say(label, wide * high - 1)]}
    return {"faces": [{**icon, "foot": label} if len(label) <= 11 else {"t": "words", "text": label, "icon": icon["icon"], "off": True}]}


COVERS, WANTED, MISSES, SEEN = {}, {}, {}, {}


def _wanted(key, url=None):
    if key not in COVERS and time.monotonic() - MISSES.get(key, -60) > 15:
        WANTED[key] = url
    SEEN[key] = time.monotonic()
    return key if key in COVERS else ""


def forget():
    # The covers no key asked for in the last minute.
    old = [k for k, at in SEEN.items() if time.monotonic() - at > 60]
    for key in old:
        del SEEN[key]
        COVERS.pop(key, None)
    if old:
        for pictures in (_blurred, _record, _small_record):
            pictures.cache_clear()


def _player(host, w, wide, high):
    m = host.state.get("media") or {}
    has = bool(m.get("has"))

    def key(icon, do):
        return {"t": "icon", "icon": icon, "off": not has, "do": [{"do": do}]}

    art = _wanted(f"media:{m.get('title')}|{m.get('artist')}") if has else ""
    return player(w, wide, high, m if has else {}, art, "music", key("pause" if m.get("playing") else "play", "media.toggle"), key("prev", "media.prev"), key("next", "media.next"))


def player(w, wide, high, m, art, icon, toggle, back, on):
    """The keys of anything that plays: the cover, the title, the artist, the position, and its three commands."""
    keys, title, dur = wide * high, m.get("title"), _number(m.get("dur"))
    cover = {"t": "cover", "src": art, "icon": icon, "do": toggle["do"]}
    # The gestures of headphones, for the commands that have no key of their own.
    both = {**cover, "over": toggle["icon"], **({"double": on["do"], "hold": back["do"]} if keys == 1 else {})}
    if keys == 2:
        on = {**on, "hold": back["do"]}
    names = lambda room: (_say(title, max(room - 1, 1)) + [{**f, "off": True} for f in _say(m.get("artist") or "", 1)])[:room] if title else []
    if w.get("dial"):
        return {"backdrop": art, "faces": [both] + ([{**face, "do": toggle["do"]} for face in names(2)[:1]] if title else [{"t": "icon", "icon": icon, "off": True}])}
    if 1 in (wide, high):
        line = [[both], [both, on], [back, both, on]][keys - 1] if keys < 4 else [cover, back, toggle, on] + names(keys - 4)
        return {"backdrop": art, "faces": [{**face, "at": [i, 0] if high == 1 else [0, i]} for i, face in enumerate(line)]}
    # Whole seconds, as the clock shows: the bar then moves with it, not four times a second under a turning record.
    spent = int(min(max(_number(m.get("pos")) + (time.time() - _number(m.get("at")) if m.get("playing") else 0), 0), dur))
    clock = [_big(_span(spent), foot=_span(dur), bar=_part(spent / dur))] if dur else []
    low = ([toggle, on] if wide == 2 else [back, toggle, on] + clock)[:wide]
    return {"backdrop": art, "faces": [{**face, "at": [i, 0]} for i, face in enumerate([cover] + names(wide - 1))]
            + [{**face, "at": [i, high - 1]} for i, face in enumerate(low)]}


def _dressed(v, w):
    faces = v.get("faces") or []
    toggles = [f for f in faces if f.get("t") == "icon" and f.get("icon") in ("play", "pause") and f.get("do")]
    cover = next((f for f in faces if f.get("t") == "cover" and not f.get("round") and f.get("do")), None)
    if not (toggles or cover and cover.get("over") in ("play", "pause")):
        return v
    playing = any(f.get("icon") == "pause" for f in toggles) or bool(cover and cover.get("over") == "pause")
    faces = [{**f, "main": True} if f in toggles else f for f in faces]
    if cover:
        turned = {**cover, "spin": _spin(w, playing), **({"over": None} if playing else {})}
        faces = [turned if f is cover or f == cover else f for f in faces]
    return {**v, "faces": faces, "backdrop": v.get("backdrop") or (cover or {}).get("src") or ""}


SPIN = {}


def _spin(w, playing):
    # The record turns while the music plays, in steps of 9 degrees: forty pictures a turn, drawn once each.
    if playing:
        SPIN[w.get("id")] = int(time.monotonic() * 36) // 9 * 9 % 360
        soon(0.25)
    return SPIN.get(w.get("id"), 0)


LYRICS = None


def _sung(host, m):
    global LYRICS
    media = host.plugins.get("media")
    if not media or not host.enabled(media) or not media.config.get("lyrics", True):
        return []
    key = f"{m.get('title')}|{m.get('artist')}"
    found = (getattr(media, "lyrics_cache", None) or {}).get(key)
    if found is None:
        if time.monotonic() - MISSES.get(key, -60) > 15:
            LYRICS = (m.get("title"), m.get("artist") or "", _number(m.get("dur")))
        return []
    return [l for l in found.get("lines") or [] if l[0] is not None and str(l[1]).strip()] if found.get("synced") else []


def _lyrics(host, w, wide, high):
    m = host.state.get("media") or {}
    if not m.get("has"):
        return _away("music")
    art, lines = _wanted(f"media:{m.get('title')}|{m.get('artist')}"), _sung(host, m)
    now, after, quiet = m.get("title") or "", m.get("artist") or "", True
    if lines:
        at = _number(m.get("pos")) + (time.time() - _number(m.get("at")) if m.get("playing") else 0) + _number(m.get("offset"))
        i = max((n for n, line in enumerate(lines) if line[0] <= at), default=-1)
        if m.get("playing") and i + 1 < len(lines):
            soon(lines[i + 1][0] - at)
        now, after, quiet = lines[i][1] if i >= 0 else "♪", lines[i + 1][1] if i + 1 < len(lines) else "", False
    if w.get("strip") or wide * high == 1:
        return {"backdrop": art, "faces": [], "body": {"t": "lyric", "now": now, "next": after, "quiet": quiet}}
    # On separate keys a line split by the gaps can't be read: each key takes whole words, and the last row the next line.
    rows = high - 1 if high > 1 else 1
    sung = [{**face, "off": quiet} for face in _say(now, wide * rows)]
    coming = [{**face, "off": True, "at": [i, high - 1]} for i, face in enumerate(_say(after, wide))] if high > 1 else []
    return {"backdrop": art, "faces": sung + coming}


def _discord(host):
    d = host.state.get("discord") or {}
    return d if d.get("status") == "ready" else None


def _away(icon):
    return {"faces": [{"t": "icon", "icon": icon, "off": True}]}


def _member(m, me=None):
    return {"t": "cover", "round": True, "src": _wanted(m["avatar"], m["avatar"]) if m.get("avatar") else "", "text": str(m.get("name") or "?")[:2],
            "foot": m.get("name") or "", "live": bool(m.get("speaking")), "badge": "headphones-off" if m.get("deaf") else "mic-off" if m.get("mute") else None,
            **({"do": [{"do": "discord.mute"}]} if me and m.get("id") == me else {})}


def _discord_controls(host, w, wide, high):
    d = _discord(host)
    if not d:
        return _away("discord")
    leave = [{"do": "discord.leave"}] if d.get("channel") else None
    faces = [{"t": "icon", "icon": "mic-off" if d.get("mute") else "mic", "fill": ALERT if d.get("mute") else None, "do": [{"do": "discord.mute"}]},
             {"t": "icon", "icon": "headphones-off" if d.get("deaf") else "headphones", "fill": ALERT if d.get("deaf") else None, "do": [{"do": "discord.deafen"}]},
             *({"t": "icon", "icon": icon, "fill": "on" if d.get(live) else None, "do": [{"do": do}]}
               for key, icon, live, do in (("camera", "webcam", "camera", "discord.camera"), ("share", "monitor", "sharing", "discord.screenshare")) if w.get(key)),
             {"t": "icon", "icon": "phone-off", "off": not d.get("channel"), "do": leave}]
    # What has no key of its own goes on the mic: a double press deafens, a long one leaves.
    faces[0].update({"double": [{"do": "discord.deafen"}]} if wide * high == 1 else {}, **({"hold": leave} if wide * high < len(faces) else {}))
    return {"faces": faces + [{**face, "off": True} for face in _say(d.get("channel") or "", max(wide * high - len(faces), 1))]}


def _discord_voice(host, w, wide, high):
    d = _discord(host)
    members = (d or {}).get("members") or []
    if not d or not d.get("channel") or not members:
        return _away("discord")
    if wide * high == 1:
        return {"faces": [_member(next((m for m in members if m.get("speaking")), members[0]), d.get("user_id"))]}
    return {"faces": [_member(m, d.get("user_id")) for m in members], "more": True}


def _discord_mixer(host, w, wide, high):
    d = _discord(host)
    people = [m for m in (d or {}).get("members") or [] if m.get("id") != d.get("user_id")]
    if not d or not d.get("channel") or not people:
        return _away("discord")
    return {"faces": [{**_member(m), "badge": "volume-off" if m.get("local_mute") else None,
                       "do": [{"do": "discord.user_mute", "user": m["id"], "mute": not m.get("local_mute")}],
                       "slide": {"at": _part(_number(m.get("volume")) / 200), "do": {"do": "discord.user_volume", "user": m["id"]}, "key": "volume", "most": 200}}
                      for m in people], "more": True}


def _discord_lobby(host, w, wide, high):
    d = _discord(host)
    rooms = (host.state.get("discord_lobby") or {}).get(w.get("guild")) if d else None
    pinned = [c.get("value") for c in (w.get("favorites") or [])[:30] if isinstance(c, dict)]
    rooms = sorted(rooms or [], key=lambda r: pinned.index(r["id"]) if r["id"] in pinned else len(pinned))
    if w.get("hide_empty"):
        rooms = [r for r in rooms if r["members"] or r["id"] == d.get("channel_id") or r["id"] in pinned]
    if not rooms:
        return _away("group")
    return {"faces": [{"t": "words", "text": r.get("name") or "", "icon": "group" if r["members"] else None, "top": str(len(r["members"])) if r["members"] else "",
                       "off": not r["members"] and r["id"] != d.get("channel_id"), "fill": "on" if r["id"] == d.get("channel_id") else None,
                       "do": None if r["id"] == d.get("channel_id") else [{"do": "discord.join", "guild": w.get("guild"), "channel": r["id"]}]} for r in rooms], "more": True}


def _discord_channel(host, w, wide, high):
    d, chats = _discord(host), host.state.get("discord_chat") or {}
    followed = [d.get("channel_id") if d and w.get("call") is True else None, *(c.get("value") for c in w.get("channels") or [] if isinstance(c, dict)), w.get("channel")]
    last = max((chats[c]["messages"][-1] for c in followed if c and (chats.get(c) or {}).get("messages")), key=lambda m: str(m.get("time") or ""), default=None)
    if not d or not last:
        return _away("chat")
    text = last.get("text") or ("…" if not last.get("files") else "")
    if wide * high == 1:
        return {"faces": [{**(_say(text, 1) or [{"t": "icon", "icon": "image"}])[0], "top": last.get("author")}]}
    return {"faces": [_member({"name": last.get("author"), "avatar": last.get("avatar")})] + (_say(text, wide * high - 1) or [{"t": "icon", "icon": "image", "off": True}])}


def _discord_sounds(host, w, wide, high):
    d, board = _discord(host), host.state.get("discord_sounds") or {}
    picked = [s.get("value") for s in w.get("sounds") or [] if isinstance(s, dict)]
    sounds = [s for s in board.get("sounds") or [] if not picked or s["key"] in picked] if d and d.get("channel_id") else []
    if not sounds:
        return _away("music")
    sounds.sort(key=lambda s: picked.index(s["key"]) if picked else 0 if not s.get("guild") else 1 if s["guild"] == d.get("guild_id") else 2)
    return {"faces": [{"t": "words", "text": s.get("name") or "", "icon": "music", "do": [{"do": "discord.play_sound", "sound": s["key"]}]} for s in sounds], "more": True}


def _soundboard(host, w, wide, high):
    picked = [s.get("value") for s in w.get("sounds") or [] if isinstance(s, dict)]
    sounds = [s for s in host.state.get("soundboard_files") or [] if not picked or s["name"] in picked]
    if not sounds:
        return _away("megaphone")
    if picked:
        sounds.sort(key=lambda s: picked.index(s["name"]))
    playing = (host.state.get("soundboard") or {}).get("playing") or {}
    return {"faces": [{"t": "words", "text": s["label"], "icon": "music", "fill": "on" if s["name"] in playing else None,
                       "do": [{"do": "soundboard.play", "sound": s["name"], "volume": w.get("volume", 100)}]} for s in sounds], "more": True}


VIEWS = {"media.player": _player, "discord.controls": _discord_controls, "discord.voice": _discord_voice, "discord.mixer": _discord_mixer, "discord.lobby": _discord_lobby,
         "discord.channel": _discord_channel, "discord.soundboard": _discord_sounds, "soundboard.board": _soundboard, "media.lyrics": _lyrics,
         "button": _button, "slider": _slider, "timer": _timer, "pomodoro": _timer, "clock": _clock, "worldclock": _world, "gauge": _gauge,
         "goal": _goal, "rings": _rings, "graph": _graph, "stat": _stat, "linechart": _linechart, "barchart": _barchart, "piechart": _piechart,
         "ranking": _ranks, "funnel": _ranks, "heatmap": _heatmap, "statusgrid": _statuses, "timeline": _states, "table": _card, "value": _value, "text": _note}


def _owner(host, kind):
    plugin = host.plugins.get(str(kind).partition(".")[0]) if "." in str(kind) else None
    return plugin if plugin and host.enabled(plugin) and callable(getattr(plugin, "stream_deck", None)) else None


def support(host):
    out = dict(SUPPORT)
    for plugin in host.plugins.values():
        if host.enabled(plugin):
            out.update({k: v for k, v in (getattr(plugin, "stream_deck_support", None) or {}).items() if k.startswith(f"{plugin.id}.")})
    return out


def _extension(host, w, wide, high):
    owner = _owner(host, w.get("type"))
    try:
        out = owner.stream_deck(w, wide, high) if owner else None
    except Exception as e:
        print(f"Stream Deck: {w.get('type')} keys failed: {e!r}", flush=True)
        out = None
    return out if isinstance(out, dict) and isinstance(out.get("faces"), list) else _card(host, w, wide, high)


def _listed(w, out, wide, high):
    # A list longer than its keys: the last key turns to the next rows. On a single key a long press does, or a double press when holding sets a level.
    faces, keys = out.get("faces") or [], wide * high
    if not out.pop("more", None) or len(faces) <= keys:
        return out
    room = max(keys - 1, 1)
    parts = -(-len(faces) // room)
    at = SCROLL.get(w.get("id"), 0) % parts
    shown = faces[at * room:(at + 1) * room]
    if keys == 1:
        return {**out, "faces": [{**shown[0], "double" if shown[0].get("slide") else "hold": MORE}]}
    return {**out, "faces": [*shown, {"t": "icon", "icon": "chevron-right", "foot": f"{at + 1}/{parts}", "do": MORE, "at": [wide - 1, high - 1]}]}


def _failure(w, keys):
    text = FAILED[w["id"]][0]
    alert = {"t": "icon", "icon": "alert"}
    return {"kind": "keys", "bg": ALERT, "faces": [alert, *_say(text, keys - 1)] if keys > 1 else [{**alert, "t": "words", "text": text} if len(text) <= 24 else alert]}


def _dress(host, w):
    # The theme of the screens, then what the item sets for itself.
    theme = keytheme.worn(host)
    corners, glass = w.get("corners"), w.get("opacity")
    if corners not in (None, ""):
        theme["radius"] = min(max(_number(corners), 0), 40)
    if glass not in (None, ""):
        theme["glass"] = _part(_number(glass))
    elif w.get("bg"):
        theme["glass"] = max(theme["glass"], 0.3)
    if w.get("accent"):
        theme["accent"] = theme["glow"] = "#%02x%02x%02x" % rgb(w["accent"], theme["accent"])[:3]
    if w.get("strip") or "x" not in w or "y" not in w:
        theme.pop("wall", None)
    grid = (host.deck or {}).get("streamdeck") or {}
    if "wall" in theme:
        theme["wall"] = [*theme["wall"], int(_number(w["x"])) // 2, int(_number(w["y"])) // 2, grid.get("cols") or 5, grid.get("rows") or 3]
    return {"theme": theme, **{key: w[key] for key in ("textColor", "iconColor") if w.get(key)},
            **({"photo": [w["bgImage"], _number(w.get("bgDim", 0.35))]} if w.get("bgImage") else {})}


def failed(w):
    return FAILED.get(w.get("id"), ("", 0))[1] > time.monotonic()


def view(host, w):
    """How to draw a widget: `kind`, its `faces` (one per key, described with "Stream Deck keys" in the documentation of
    extensions), the `body` some have across their keys, and the colours, `theme` and `photo` behind them."""
    size, blocked = _size(w), getattr(host, "blocked", None)
    dress = {"bg": w.get("bg"), **_dress(host, w)}
    away = blocked(w) if blocked else None
    if away:
        return {"kind": "keys", **dress, **_empty({"icon": "wifi-off", "label": away}, "wifi-off")}
    if failed(w):
        return {"kind": "keys", **dress, **_failure(w, size[0] * size[1])}
    out = {"kind": "keys", **dress, **_listed(w, VIEWS.get(w.get("type"), _extension)(host, w, *size), *size)}
    if out["kind"] == "keys" and armed(w):
        out["faces"] = [{**{k: f[k] for k in ("at", "do", "confirm") if k in f}, "t": "words", "icon": f["confirm"], "text": i18n.t("core.press_again"), "fill": "on"}
                        if f.get("confirm") and armed(w, f.get("do")) else f for f in out["faces"]]
    if w.get("look") == "styled":
        return _dressed({**out, "look": "styled", "strip": bool(w.get("strip"))}, w)
    out.pop("backdrop", None)
    return {**out, "strip": True} if w.get("strip") else out


def bare(host, col, row, face=None):
    # A key with no item: a face of a panel, or the page of the theme, None when that is plain black.
    dress = _dress(host, {"x": col * 2, "y": row * 2})
    if face is None:
        if "wall" not in dress["theme"] and keytheme.luminance(dress["theme"]["ground"]) < 0.0005:
            return None
        dress["theme"]["glass"] = 0
    return json.dumps({"kind": "keys", "bg": None, **dress, "faces": [face] if face else []}, sort_keys=True, ensure_ascii=False, default=str)


SOON = None


def soon(seconds):
    # A view that changes before the next second says when, so the keys follow a song closer than once a second.
    global SOON
    at = time.monotonic() + max(seconds, 0.05)
    SOON = at if SOON is None else min(SOON, at)


# ---- For the extensions that draw their own keys (see docs/extensions/stream-deck-keys.md) ----

big, say, away, member, part, number, span = _big, _say, _away, _member, _part, _number, _span


def image(url):
    # The key of a picture fetched in the background, "" until it is there: a face then shows its icon.
    return _wanted(url, url) if url else ""


@functools.lru_cache(maxsize=4)
def _photo(name, wide, high, dim):
    path = photos.find(name)
    try:
        with Image.open(path) as img:
            img.draft("RGB", (wide, high))  # A JPEG of 4K is then decoded near the size of the keys, not whole.
            fit = ImageOps.fit(img.convert("RGB"), (wide, high), Image.LANCZOS)
    except (AttributeError, OSError, ValueError):
        return None
    return Image.blend(fit, Image.new("RGB", fit.size), min(max(dim, 0), 1))


def _wall(wall, wide, high, k):
    # One picture behind the whole Stream Deck. A part of it falls between the keys, as if it went on under the case.
    name, dim, col, row, cols, rows = wall
    # Kept at the size of the keys, and enlarged only while one is drawn, to save memory.
    one = k // SS
    step = round(one * 1.3)
    photo = _photo(name, (cols - 1) * step + one, (rows - 1) * step + one, dim)
    if not photo:
        return None
    out = Image.new("RGB", (wide * k, high * k))
    for c in range(wide):
        for r in range(high):
            x, y = (col + c) * step, (row + r) * step
            out.paste(photo.crop((x, y, x + one, y + one)).resize((k, k), Image.BICUBIC), (c * k, r * k))
    return out


class Pad:
    def __init__(self, canvas, k, v):
        self.k, self.styled, self.theme = k, v.get("look") == "styled", v["theme"]
        self.wide, self.high = canvas.width // k, canvas.height // k
        t = self.theme
        self.accent, self.glow, self.badge = rgb(t["accent"]), rgb(t["glow"]), t["badge"]
        self.base = (_wall(t["wall"], self.wide, self.high, k) if t.get("wall") else None) or Image.new("RGB", canvas.size, rgb(t["ground"]))
        lit = v.get("on") and not v.get("bg") and not self.badge
        tile, glass = rgb(v.get("bg") or (t["accent"] if lit else t["tile"])), 1 if lit else t["glass"]
        photo = _photo(v["photo"][0], canvas.width // SS, canvas.height // SS, v["photo"][1]) if v.get("photo") else None
        canvas.paste(photo and photo.resize(canvas.size, Image.BICUBIC) or Image.blend(self.base, Image.new("RGB", canvas.size, tile), glass))
        self.canvas, self.pen = canvas, ImageDraw.Draw(canvas)
        self.ground = (24, 22, 24) if photo else tuple(round(g + (c - g) * glass) for g, c in zip(rgb(t["ground"]), tile))
        plain = not (v.get("bg") or lit or photo)
        own = v.get("textColor")
        self.ink = rgb(own) if own else rgb(t["text"]) if plain else ink(self.ground)
        self.dim = self.mix(self.ink, 0.72) if own or plain else ink(self.ground, dim=True)
        self.tint = rgb(v["iconColor"]) if v.get("iconColor") else None
        self.track = self.mix(self.ink, 0.15)
        # The colour of a level has to stand out on a key that wears a colour of its own.
        if not plain and keytheme.contrast(keytheme.hexed(self.glow), keytheme.hexed(self.ground)) < 2:
            self.glow = self.ink

    def mix(self, colour, share):
        return tuple(round(g + (c - g) * share) for g, c in zip(self.ground, colour))

    def tone(self, f):
        return self.track if f.get("off") else rgb(ALERT) if f.get("alert") else rgb(f["paint"]) if f.get("paint") else self.series(f["color"]) if "color" in f else self.glow

    def series(self, i):
        return rgb(SERIES[(i - 1) % len(SERIES)]) if i else self.glow

    def text(self, c, r, x, y, text, size, fill=None, anchor="mm", width=0.86, smallest=None):
        k = self.k
        _text(self.pen, ((c + x) * k, (r + y) * k), str(text or ""), width * k, size * k, fill or self.ink, anchor, smallest and smallest * k)

    def icon(self, c, r, name, x, y, size, fill=None):
        k = self.k
        return _icon(self.canvas, name, ((c + x - size / 2) * k, (r + y - size / 2) * k, size * k), fill or self.tint or self.ink)

    def pill(self, box, ratio, fill, upright=False):
        x0, y0, x1, y1 = (round(edge) for edge in box)
        wide, high = x1 - x0, y1 - y0
        shape = Image.new("L", (wide, high))
        ImageDraw.Draw(shape).rounded_rectangle((0, 0, wide - 1, high - 1), radius=min(wide, high) / 2, fill=255)
        self.canvas.paste(self.track, (x0, y0), shape)
        # The fill is cut out of the same shape: a low level stays as short as it is.
        cut = (0, round(high * (1 - ratio)), wide, high) if upright else (0, 0, round(wide * ratio), high)
        if cut[2] > cut[0] and cut[3] > cut[1]:
            self.canvas.paste(fill, (x0 + cut[0], y0 + cut[1]), shape.crop(cut))

    def cap(self, c, r, f):
        top, icon = f.get("top"), f.get("icon")
        if icon and top:
            self.icon(c, r, icon, 0.17, 0.19, 0.18, self.dim)
            self.text(c, r, 0.3, 0.19, top, 0.15, self.dim, "lm", 0.63)
        elif icon:
            self.icon(c, r, icon, 0.5, 0.2, 0.22, self.dim)
        elif top:
            self.text(c, r, 0.5, 0.19, top, 0.155, self.dim)
        return 0.32 if top or icon else 0.1


def _face_big(P, c, r, f):
    k, low, high = P.k, P.cap(c, r, f), 0.92
    foot, mini = f.get("foot"), None if f.get("foot") else f.get("mini")
    if "bar" in f:
        P.pill(((c + 0.12) * k, (r + 0.8) * k, (c + 0.88) * k, (r + 0.9) * k), f["bar"], P.tone(f))
        high = 0.74
    if mini:
        BODY[mini["t"]](P, (c * k, (r + 0.58) * k, (c + 1) * k, (r + 1) * k), mini)
        high = 0.6
    if foot:
        tone = {"up": (95, 211, 141), "down": (255, 122, 112)}.get(f.get("tone"), P.dim)
        P.text(c, r, 0.5, high - 0.1 if high < 0.9 else 0.83, foot, 0.15, tone)
        high -= 0.2
    fill = (255, 122, 112) if f.get("alert") else P.dim if f.get("off") else None
    P.text(c, r, 0.5, (low + high) / 2, f.get("text"), min(0.46, (high - low) * 0.82), fill, width=0.88, smallest=0.13)


def _face_ring(P, c, r, f):
    k, foot = P.k, f.get("foot")
    cx, cy, radius, thick = (c + 0.5) * k, (r + (0.45 if foot else 0.5)) * k, (0.36 if foot else 0.4) * k, round(0.085 * P.k)
    box, sweep, fill = (cx - radius, cy - radius, cx + radius, cy + radius), 270 * f.get("ratio", 0), P.tone(f)
    P.pen.arc(box, 135, 405, fill=P.track, width=thick)
    if sweep > 0 and not f.get("off"):
        P.pen.arc(box, 135, 135 + sweep, fill=fill, width=thick)
    # Pillow cuts an arc square: a dot at each end rounds it.
    for angle, colour in ((405, P.track), (135, fill if sweep > 0 and not f.get("off") else P.track), (135 + sweep, fill if sweep > 0 and not f.get("off") else None)):
        if colour:
            x, y = cx + (radius - thick / 2) * math.cos(math.radians(angle)), cy + (radius - thick / 2) * math.sin(math.radians(angle))
            P.pen.ellipse((x - thick / 2, y - thick / 2, x + thick / 2, y + thick / 2), fill=colour)
    at = 0.45 if foot else 0.5
    if not (f.get("icon") and P.icon(c, r, f["icon"], 0.5, at, 0.27, P.dim if f.get("off") else None)):
        P.text(c, r, 0.5, at, f.get("text"), 0.22, P.dim if f.get("off") else None, width=0.5, smallest=0.11)
    P.text(c, r, 0.5, 0.88, foot, 0.14, P.dim)


def _chip(P, c, r, radius, fill=None, at=(0.5, 0.5)):
    k = P.k
    box = tuple(round(v) for v in ((c + at[0]) * k - radius, (r + at[1]) * k - radius, (c + at[0]) * k + radius, (r + at[1]) * k + radius))
    mask = Image.new("L", (box[2] - box[0], box[3] - box[1]))
    ImageDraw.Draw(mask).ellipse((0, 0, mask.width - 1, mask.height - 1), fill=255)
    area = P.canvas.crop(box)
    P.canvas.paste(Image.new("RGB", area.size, fill) if fill else Image.blend(area, Image.new("RGB", area.size, (255, 255, 255)), 0.16), box[:2], mask)


def _face_icon(P, c, r, f):
    foot = f.get("foot")
    if P.styled and f.get("do") and not f.get("off") and not foot:
        _chip(P, c, r, 0.36 * P.k, P.accent if f.get("main") else None)
        return P.icon(c, r, f["icon"], 0.5, 0.5, 0.34, (255, 255, 255))
    P.icon(c, r, f["icon"], 0.5, 0.42 if foot else 0.5, 0.4 if foot else 0.46, P.dim if f.get("off") else None)
    P.text(c, r, 0.5, 0.82, foot, 0.155, P.dim)


def _face_dial(P, c, r, f):
    k = P.k
    cx, cy, radius = (c + 0.5) * k, (r + 0.5) * k, 0.43 * k

    def hand(turn, near, far, colour, width):
        angle = math.radians(turn * 360)
        P.pen.line([(cx + math.sin(angle) * radius * near, cy - math.cos(angle) * radius * near),
                    (cx + math.sin(angle) * radius * far, cy - math.cos(angle) * radius * far)], fill=colour, width=round(width * k))

    P.pen.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=P.mix(P.ink, 0.08))
    for tick in range(12):
        hand(tick / 12, 0.84 if tick % 3 else 0.74, 0.93, P.dim if tick % 3 else P.ink, 0.02 if tick % 3 else 0.03)
    hand(f["h"] / 12, -0.1, 0.5, P.ink, 0.065)
    hand(f["m"] / 60, -0.12, 0.8, P.ink, 0.045)
    if f.get("s") is not None:
        hand(f["s"] / 60, -0.16, 0.86, P.glow, 0.02)
    P.pen.ellipse((cx - 0.04 * k, cy - 0.04 * k, cx + 0.04 * k, cy + 0.04 * k), fill=P.glow)


def _face_bits(P, c, r, f):
    k, digits = P.k, f["digits"]
    step = min(0.9 / len(digits), 0.19)
    dot, left = step * 0.34, 0.5 - step * len(digits) / 2
    for i, digit in enumerate(digits):
        x = (c + left + step * (i + 0.5)) * k
        for j, bit in enumerate((8, 4, 2, 1)):
            y = (r + 0.5 + (j - 2) * step) * k
            P.pen.ellipse((x - dot * k, y - dot * k, x + dot * k, y + dot * k), fill=P.glow if int(digit) & bit else P.track)
        P.text(c, r, left + step * (i + 0.5), 0.5 + 2 * step - 0.01, digit, min(step * 0.8, 0.14), P.dim, width=step)


def _face_donut(P, c, r, f):
    k = P.k
    box, at = ((c + 0.08) * k, (r + 0.08) * k, (c + 0.92) * k, (r + 0.92) * k), -90.0
    paints = f.get("paints") or []
    for i, share in enumerate(f["shares"]):
        P.pen.pieslice(box, at, at + 360 * share, fill=rgb(paints[i]) if paints[i:] and paints[i] else P.series(i))
        at += 360 * share
    if f.get("hole"):
        P.pen.ellipse(((c + 0.24) * k, (r + 0.24) * k, (c + 0.76) * k, (r + 0.76) * k), fill=P.ground)
        P.text(c, r, 0.5, 0.5, f.get("text"), 0.17, width=0.46, smallest=0.1)


def _wrapped(P, f, size):
    k, words = P.k, str(f.get("text") or "").split()
    room, fits = 0.92 - (0.32 if f.get("top") or f.get("icon") else 0.1), lambda line, face: P.pen.textlength(line, font=face) <= 0.86 * k
    while True:
        face, lines = font(max(int(size * k), 6), any(ord(ch) > 0x2E80 for ch in "".join(words))), []
        for word in words:
            if lines and fits(f"{lines[-1]} {word}", face):
                lines[-1] += f" {word}"
            else:
                lines.append(word)
        if size <= 0.13 or (len(lines) * size * 1.2 <= room and all(fits(line, face) for line in lines)):
            break
        size *= 0.9
    broken = []
    for line in lines:
        while not fits(line, face) and len(line) > 1:
            cut = next(n for n in range(len(line) - 1, 0, -1) if n == 1 or fits(line[:n], face))
            cut = max((line.rfind(mark, 1, cut) + 1 for mark in ".-_/"), default=0) or cut
            broken.append(line[:cut])
            line = line[cut:]
        broken.append(line)
    return size, broken[:max(int(room / (size * 1.2)), 1)], room


def _face_words(P, c, r, f):
    low = P.cap(c, r, f)
    size, lines, room = _wrapped(P, f, f.get("size") or 0.34)
    for i, line in enumerate(lines):
        P.text(c, r, 0.5, low + room / 2 + (i + 0.5 - len(lines) / 2) * size * 1.2, line, size, P.dim if f.get("off") else None, smallest=size)


@functools.lru_cache(maxsize=4)
def _record(src, angle, d, accent):
    disc, image = Image.new("RGB", (d, d), (16, 16, 18)), COVERS.get(src)
    pen = ImageDraw.Draw(disc)
    for i in range(5):
        edge = d * (0.03 + i * 0.045)
        pen.ellipse((edge, edge, d - edge, d - edge), outline=(36, 36, 40) if i % 2 else (28, 28, 31), width=max(round(d / 72), 1))
    side = round(d * 0.5)
    label = ImageOps.fit(image, (side, side), Image.LANCZOS).rotate(-angle, resample=Image.BICUBIC) if image else Image.new("RGB", (side, side), accent)
    disc.paste(label, ((d - side) // 2, (d - side) // 2), _disc(side))
    hole = d * 0.035
    pen.ellipse((d / 2 - hole, d / 2 - hole, d / 2 + hole, d / 2 + hole), fill=(16, 16, 18))
    return disc


@functools.lru_cache(maxsize=96)
def _small_record(src, angle, d, accent):
    return _record(src, angle, d * SS, accent).resize((d, d), Image.LANCZOS), _disc(d * SS).resize((d, d), Image.LANCZOS)


def _vinyl(P, c, r, f, image):
    k = P.k
    d = round(0.9 * k)
    P.canvas.paste(_record(f.get("src") if image else "", f["spin"], d, P.accent), (round((c + 0.5) * k - d / 2), round((r + 0.5) * k - d / 2)), _disc(d))


@functools.lru_cache(maxsize=32)
def _disc(size):
    mask = Image.new("L", (size, size))
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    return mask


def _caption(P, c, r, text, over=True):
    if text and over:
        box = tuple(round(v * P.k) for v in (c, r + 0.74, c + 1, r + 1))
        P.canvas.paste(Image.blend(P.canvas.crop(box), Image.new("RGB", (box[2] - box[0], box[3] - box[1])), 0.6), box[:2])
    P.text(c, r, 0.5, 0.87, text, 0.15, (255, 255, 255) if over else P.dim)


def _face_cover(P, c, r, f):
    k, image, foot = P.k, COVERS.get(f.get("src")), f.get("foot")
    if P.styled and not f.get("round"):
        if f.get("spin") is not None:
            _vinyl(P, c, r, f, image)
        elif image:
            side = round(0.84 * k)
            mask = Image.new("L", (side, side))
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, side - 1, side - 1), radius=side * 0.16, fill=255)
            P.canvas.paste(ImageOps.fit(image, (side, side), Image.LANCZOS), (round((c + 0.5) * k - side / 2), round((r + 0.5) * k - side / 2)), mask)
        else:
            _chip(P, c, r, 0.36 * k, P.accent)
        if f.get("over"):
            _chip(P, c, r, 0.2 * k, P.accent)
        if f.get("over") or not image and f.get("spin") is None:
            P.icon(c, r, f.get("over") or f["icon"], 0.5, 0.5, 0.22 if f.get("over") else 0.34, (255, 255, 255))
        return _caption(P, c, r, foot)
    if not f.get("round"):
        if image:
            P.canvas.paste(ImageOps.fit(image, (k, k), Image.LANCZOS), (c * k, r * k))
            if f.get("over"):
                shade = Image.new("RGB", (k, k))
                P.canvas.paste(Image.blend(P.canvas.crop((c * k, r * k, (c + 1) * k, (r + 1) * k)), shade, 0.45), (c * k, r * k))
        if f.get("over") or not image:
            P.icon(c, r, f.get("over") or f["icon"], 0.5, 0.5, 0.44, (255, 255, 255) if image else P.dim if f.get("off") or not f.get("over") else None)
        return _caption(P, c, r, foot, bool(image))
    side, cy = round((0.54 if foot else 0.7) * k), 0.4 if foot else 0.5
    x, y = round((c + 0.5) * k - side / 2), round((r + cy) * k - side / 2)
    disc = Image.new("L", (side, side))
    ImageDraw.Draw(disc).ellipse((0, 0, side - 1, side - 1), fill=255)
    if f.get("live"):
        edge = round(0.05 * k)
        P.pen.ellipse((x - edge, y - edge, x + side + edge, y + side + edge), fill=rgb(LIVE))
    P.canvas.paste(ImageOps.fit(image, (side, side), Image.LANCZOS) if image else P.track, (x, y), disc)
    if not image:
        P.text(c, r, 0.5, cy, str(f.get("text") or "").upper(), 0.2, width=0.4)
    if f.get("badge"):
        bx, by, half = x + side * 0.86, y + side * 0.86, 0.11 * k
        P.pen.ellipse((bx - half, by - half, bx + half, by + half), fill=rgb(ALERT))
        _icon(P.canvas, f["badge"], (bx - half * 0.7, by - half * 0.7, half * 1.4), (255, 255, 255))
    P.text(c, r, 0.5, 0.86, foot, 0.145, P.ink if f.get("live") else P.dim)


FACE = {"cover": _face_cover, "big": _face_big, "ring": _face_ring, "icon": _face_icon, "dial": _face_dial, "bits": _face_bits, "donut": _face_donut, "words": _face_words}


def _body_bar(P, box, b):
    x0, y0, x1, y1 = box
    k, thick = P.k, 0.17 * P.k
    if P.wide == 1 and P.high > 1:
        P.pill((x0 + k / 2 - thick, y0 + 0.12 * k, x0 + k / 2 + thick, y1 - 0.12 * k), b["ratio"], P.tone(b), upright=True)
    else:
        middle = y0 + ((round((y1 - y0) / k) - 1) // 2 + 0.5) * k
        P.pill((x0 + 0.12 * k, middle - thick, x1 - 0.12 * k, middle + thick), b["ratio"], P.tone(b))
        for text, x, anchor in zip(b.get("ends") or [], (x0 + 0.14 * k, x1 - 0.14 * k), ("lm", "rm")):
            _text(P.pen, (x, middle + 0.36 * k), text, 0.7 * k, 0.14 * k, P.dim, anchor)


def _body_plot(P, box, b):
    x0, y0, x1, y1 = box
    k = P.k
    top = b.get("top") or max((max(values, default=0) for values in b["series"]), default=0) or 1
    lines = [[(x0 + 0.08 * k + (x1 - x0 - 0.16 * k) * j / (b.get("span") or len(values) - 1), y1 - 0.08 * k - (y1 - y0 - 0.2 * k) * min(max(v / top, 0), 1))
              for j, v in enumerate(values)] for values in b["series"] if len(values) > 1]
    paints = b.get("paints") or []
    shades = [rgb(paints[i]) if paints[i:] and paints[i] else P.series(i) for i in range(len(lines))]
    if lines and b.get("area", True):
        P.pen.polygon([(lines[0][0][0], y1), *lines[0], (lines[0][-1][0], y1)], fill=P.mix(shades[0], 0.3))
    for i, points in reversed(list(enumerate(lines))):
        P.pen.line(points, fill=shades[i], width=max(round(0.035 * k), 2), joint="curve")


def _body_bars(P, box, b):
    x0, y0, x1, y1 = box
    k, values = P.k, b["values"]
    slots = 6 * max(round((x1 - x0) / k), 1)
    slot, top = (x1 - x0) / slots, max(max(values), 0) or 1
    for i, v in enumerate(values[-slots:]):
        tall = max((y1 - y0 - 0.2 * k) * max(v, 0) / top, 0.03 * k)
        P.pen.rounded_rectangle((x0 + slot * (i + 0.2), y1 - 0.1 * k - tall, x0 + slot * (i + 0.8), y1 - 0.1 * k), radius=slot * 0.14, fill=P.tone(b))


def _body_heat(P, box, b):
    x0, y0, x1, y1 = box
    keys = max(round((x1 - x0) / P.k), 1)
    cell = (x1 - x0) / keys * 0.86 / 7
    top = (y0 + y1) / 2 - cell * 3.5
    for i, level in enumerate(b["cells"][-keys * 49:]):
        if level >= 0:
            x, y = x0 + (x1 - x0) / keys * (i // 49 + 0.07) + cell * (i // 7 % 7), top + cell * (i % 7)
            P.pen.rounded_rectangle((x + cell * 0.1, y + cell * 0.1, x + cell * 0.9, y + cell * 0.9), radius=cell * 0.18, fill=P.mix(P.glow, level / 4) if level else P.track)


def _lines_in(P, text, width, height, size):
    wide = any(ord(ch) > 0x2E80 for ch in text)
    words, gap = (list(text), "") if wide else (text.split(), " ")
    while True:
        face, lines = font(max(int(size), 6), wide), []
        for word in words:
            if lines and P.pen.textlength(lines[-1] + gap + word, font=face) <= width:
                lines[-1] += gap + word
            else:
                lines.append(word)
        if size <= 0.11 * P.k or (len(lines) * size * 1.18 <= height and all(P.pen.textlength(line, font=face) <= width for line in lines)):
            return face, [line.strip() for line in lines[:max(int(height // (size * 1.18)), 1)]], size
        size *= 0.9


def _body_lyric(P, box, b):
    x0, y0, x1, y1 = box
    k, width, after = P.k, (x1 - x0) * 0.9, str(b.get("next") or "")
    room = (y1 - y0) * (0.66 if after else 0.92)
    for text, top, height, size, fill in ((str(b.get("now") or ""), y0, room, min(0.38 * k, room / 1.18), P.dim if b.get("quiet") else P.ink),
                                          (after, y0 + room, y1 - y0 - room, min(0.2 * k, (y1 - y0 - room) / 1.25), P.dim)):
        if not text or height <= 0:
            continue
        face, lines, size = _lines_in(P, text, width, height * 0.92, size)
        first = top + (height - len(lines) * size * 1.18) / 2 + size * 0.59
        for i, line in enumerate(lines):
            P.pen.text(((x0 + x1) / 2, first + i * size * 1.18), line, font=face, fill=fill, anchor="mm")


BODY = {"bar": _body_bar, "plot": _body_plot, "bars": _body_bars, "heat": _body_heat, "lyric": _body_lyric}


@functools.lru_cache(maxsize=16)
def _blurred(src, wide, high, accent):
    small = ImageOps.fit(COVERS[src], (max(wide // 4, 8), max(high // 4, 8)), Image.LANCZOS).filter(ImageFilter.GaussianBlur(max(wide, high) / 60))
    small = ImageEnhance.Brightness(Image.blend(small, Image.new("RGB", small.size, accent), 0.2)).enhance(0.42)
    return small.resize((wide, high), Image.BICUBIC)


@functools.lru_cache(maxsize=16)
def _fade(wide, high, accent):
    top = Image.new("RGB", (wide, high), tuple(round(c * 0.85) for c in accent))
    return Image.composite(Image.new("RGB", (wide, high), (12, 11, 14)), top, Image.linear_gradient("L").resize((wide, high)))


def _styled(P, v):
    wide, high = P.canvas.size
    if COVERS.get(v.get("backdrop")):
        P.canvas.paste(_blurred(v["backdrop"], wide, high, P.accent), (0, 0))
    else:
        P.canvas.paste(_fade(wide, high, P.accent), (0, 0))
    P.ground, P.ink, P.dim = (20, 18, 22), (246, 243, 240), (206, 200, 196)
    P.track = (78, 74, 82)


@functools.lru_cache(maxsize=32)
def _corners(wide, high, k, strip, radius):
    mask = Image.new("L", (wide, high), 255)
    pen = ImageDraw.Draw(mask)
    boxes = [(0, 0, wide, high)] if strip else [(c * k, r * k, (c + 1) * k, (r + 1) * k) for r in range(high // k) for c in range(wide // k)]
    for x0, y0, x1, y1 in boxes:
        pen.rounded_rectangle((x0, y0, x1 - 1, y1 - 1), radius=radius, fill=0)
    return mask


# The side of a key in the editor, where a radius of the theme looks as it does on a screen.
SIDE = 116


def _rounded(P, strip):
    radius = min(P.theme["radius"] / SIDE, 0.5) * P.k
    if radius >= 1:
        P.canvas.paste(P.base, (0, 0), _corners(*P.canvas.size, P.k, bool(strip), round(radius)))


def _placed(v, wide, high):
    spots = [(c, r) for r in range(high) for c in range(wide)]
    if v.get("body"):
        spots = spots[:1 if 1 in (wide, high) else wide]
    return [(tuple(face.get("at") or spot), face) for spot, face in zip(spots, v.get("faces") or [])]


def face_at(host, w, dx, dy):
    return next((face for spot, face in _placed(view(host, w), *_size(w)) if spot == (dx, dy)), None)


def _draw_keys(P, v):
    k, faces, body, tank = P.k, v.get("faces") or [], v.get("body"), v.get("tank")
    if P.styled:
        _styled(P, v)
    if tank:
        width, height = P.canvas.size
        clear = keytheme.contrast(keytheme.hexed(P.ink), keytheme.hexed(P.accent)) >= 3 and P.ground != P.accent
        fill = P.track if tank.get("off") else P.mix(P.ink, 0.3) if P.badge else P.accent if clear else P.mix(P.accent, 0.35)
        P.dim = P.ink
        P.pen.rectangle((0, height * (1 - tank["ratio"]), width, height) if tank["upright"] else (0, 0, width * tank["ratio"], height), fill=fill)
    if body:
        box = (0, 0, P.wide, P.high) if not faces else (1, 0, P.wide, 1) if P.high == 1 else (0, 1, P.wide, P.high)
        if box[2] > box[0] and box[3] > box[1]:
            BODY[body["t"]](P, tuple(edge * k for edge in box), body)
    placed = _placed(v, P.wide, P.high)
    said = min((_wrapped(P, face, 0.34)[0] for _, face in placed if face["t"] == "words"), default=0.34)
    worn = P.ink, P.dim, P.tint
    for (c, r), face in placed:
        if face.get("fill"):
            filled = P.accent if face["fill"] == "on" else rgb(face["fill"])
            P.pen.rectangle((c * k, r * k, (c + 1) * k - 1, (r + 1) * k - 1), fill=filled)
            P.ink, P.dim, P.tint = ink(filled), ink(filled, dim=True), None
        FACE[face["t"]](P, c, r, {**face, "size": said} if face["t"] == "words" else face)
        P.ink, P.dim, P.tint = worn


def _draw_button(P, v):
    labels, icon = v["labels"], v.get("icon")
    if icon and v["size"] == "fill" and str(icon).startswith("img:") and _icon(P.canvas, icon, (0, 0, P.canvas.width), P.tint or P.ink, cover=v.get("fit") or "cover"):
        icon = None
    middle = ((P.wide - 1) // 2, (P.high - 1) // 2)
    low = any(l["pos"] in ("auto", "bottom") for l in labels)
    split = P.wide * P.high > 1 and icon and any(l["pos"] == "auto" for l in labels)
    icon_at, text_at = (((0, middle[1]), (1, middle[1])) if P.wide > 1 else ((0, 0), (0, 1))) if split else (middle, middle)
    if icon:
        size = ICON_SIZES.get(v["size"], ICON_SIZES["m"]) * (1.2 if split else 1)
        spot, drawn = (0.5, 0.5 - (0.13 if low and not split else 0)), _themed(icon) or not str(icon).startswith("img:")
        if P.badge and drawn:
            _chip(P, *icon_at, size * 0.68 * P.k, P.accent if v["on"] else P.mix(P.tint or P.ink, 0.16), spot)
            size *= 0.78
        if not P.icon(*icon_at, icon, *spot, size, ink(P.accent) if P.badge and drawn and v["on"] else None):
            icon = None
    pad, base = 0.07, 0.17
    for l in labels:
        auto = l["pos"] == "auto"
        pos = l["pos"] if not auto else "middle" if split or not icon else "bottom"
        c = 0 if "left" in pos else P.wide - 1 if "right" in pos else text_at[0] if auto else middle[0]
        r = 0 if "top" in pos else P.high - 1 if "bottom" in pos else text_at[1] if auto else middle[1]
        x, across = (pad, "l") if "left" in pos else (1 - pad, "r") if "right" in pos else (0.5, "m")
        y, down = (pad, "a") if "top" in pos else (1 - pad, "d") if "bottom" in pos else (0.5, "m")
        P.text(c, r, x, y, l["text"], base * v.get("scale", 1) * LABEL_SIZES.get(l["size"], 1) * (1.25 if auto and pos == "middle" else 1),
               rgb(l["color"]) if l.get("color") else None, across + down, 1 - 2 * pad)


def _turned(v, face, keys_wide, keys_high, px):
    # Only the record moves: the widget is drawn once with it still, and each step pastes the record at its new angle.
    still = draw(json.dumps({**v, "faces": [{**f, "spin": 0} if f is face else f for f in v["faces"]]}, sort_keys=True, ensure_ascii=False, default=str),
                 keys_wide, keys_high, px).copy()
    c, r = next(spot for spot, f in _placed(v, keys_wide, keys_high) if f is face)
    d = round(0.9 * px)
    disc, mask = _small_record(face.get("src") if COVERS.get(face.get("src")) else "", face["spin"], d, rgb(v["theme"]["accent"]))
    still.paste(disc, (round((c + 0.5) * px - d / 2), round((r + 0.5) * px - d / 2)), mask)
    return still


def _drawn(signature, keys_wide, keys_high, px):
    pillow()
    v = json.loads(signature)
    FONT.set(v["theme"]["font"])
    face = next((f for f in v.get("faces") or [] if f.get("spin")), None) if v.get("look") == "styled" else None
    if face:
        return _turned(v, face, keys_wide, keys_high, px)
    canvas = Image.new("RGB", (keys_wide * px * SS, keys_high * px * SS))
    pad = Pad(canvas, px * SS, v)
    (_draw_button if v["kind"] == "button" else _draw_keys)(pad, v)
    _rounded(pad, v.get("strip"))
    return canvas.resize((keys_wide * px, keys_high * px), Image.LANCZOS)


# A picture over several keys takes up to 1 MB, and a graph or a player makes a new one every second or two.
_single, _wide = functools.lru_cache(maxsize=256)(_drawn), functools.lru_cache(maxsize=16)(_drawn)


def draw(signature, keys_wide, keys_high, px):
    return (_single if keys_wide * keys_high == 1 else _wide)(signature, keys_wide, keys_high, px)


def filling(image, share):
    # A bar that fills while the key is held says how long is left.
    out = image.copy()
    wide, high = out.size
    pen = ImageDraw.Draw(out)
    pen.rectangle((0, high * 0.9, wide, high), fill=(0, 0, 0))
    pen.rectangle((0, high * 0.92, wide * share, high), fill=(255, 255, 255))
    return out


def signature(host, w):
    return json.dumps(view(host, w), sort_keys=True, ensure_ascii=False, default=str)

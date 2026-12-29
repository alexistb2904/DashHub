"""The theme of the screens as the keys of a Stream Deck wear it. The rules are those of apps/ui/src/core/theme.ts and apps/ui/src/styles/deck/."""
import functools
import json
import math
import time

from ..dashboard import themes

ACCENT, RADIUS = "#86393f", 14
# The files that come closest to the fonts of a theme, by system.
FACES = {"rounded": ("SFNSRounded.ttf", "Nunito-SemiBold.ttf", "Quicksand-SemiBold.ttf", "SegUIVar.ttf"),
         "serif": ("palab.ttf", "georgiab.ttf", "Georgia Bold.ttf", "NotoSerif-Bold.ttf", "DejaVuSerif-Bold.ttf"),
         "mono": ("CascadiaMono.ttf", "CascadiaCode.ttf", "consolab.ttf", "Menlo.ttc", "LiberationMono-Bold.ttf", "DejaVuSansMono-Bold.ttf"),
         "condensed": ("bahnschrift.ttf", "RobotoCondensed-Bold.ttf", "Arial Narrow Bold.ttf")}


def rgb(value, fallback="#000000"):
    text = str(value or "").lstrip("#")
    text = "".join(c * 2 for c in text) if len(text) == 3 else text
    try:
        return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return rgb(fallback)


def hexed(colour):
    return "#" + "".join(f"{min(max(round(c), 0), 255):02x}" for c in colour)


def mix(a, b, part):
    return hexed(x + (y - x) * part for x, y in zip(rgb(a), rgb(b)))


def _linear(value):
    return [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in (c / 255 for c in rgb(value))]


def luminance(value):
    return sum(part * v for part, v in zip((0.2126, 0.7152, 0.0722), _linear(value)))


def contrast(a, b):
    low, high = sorted((luminance(a), luminance(b)))
    return (high + 0.05) / (low + 0.05)


def oklch(value):
    r, g, b = _linear(value)
    l, m, s = (math.cbrt(v) for v in (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b, 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b,
                                      0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b))
    light, x, y = (0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
                   0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s)
    return light, math.hypot(x, y), math.atan2(y, x)


def from_oklch(light, chroma, hue):
    x, y = chroma * math.cos(hue), chroma * math.sin(hue)
    l, m, s = ((light + p * x + q * y) ** 3 for p, q in ((0.3963377774, 0.2158037573), (-0.1055613458, -0.0638541728), (-0.0894841775, -1.291485548)))
    out = (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
           -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s)
    return hexed(255 * min(max(12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055, 0), 1) for v in out)


def light(theme, state):
    mode = theme.get("mode")
    if mode in (None, "", "light"):
        return bool(mode)
    if mode == "system":
        return bool((state.get("appearance") or {}).get("light"))
    sky = (state.get("weather") or {}).get("sky") or {}
    if mode == "sun" and sky.get("rise") and sky.get("set"):
        return sky["rise"] <= time.time() < sky["set"]
    now, start, end = time.strftime("%H:%M"), theme.get("from") or "09:00", theme.get("to") or "18:00"
    return start <= now < end if start <= end else now >= start or now < end


@functools.lru_cache(maxsize=32)
def _worn(look, accent, day):
    look = json.loads(look)
    own = look.get("light" if day else "dark")
    own = own if isinstance(own, dict) and all(own.get(k) for k in ("ground", "tile", "text")) else None
    pale = luminance(own["text"]) < luminance(own["tile"]) if own else day
    badge = look.get("keys") == "badge"
    l, c, h = oklch(accent)
    if look.get("vivid"):
        glow = from_oklch(min(l, 0.48) if pale else max(l, 0.75), c, h)
    elif pale:
        l, c = min(max(l, 0.46), 0.54), min(c + 0.04, 0.17)
        accent, glow = from_oklch(l, c, h), from_oklch(l - 0.07, c + 0.02, h)
    else:
        l, c = min(max(l, 0.3), 0.56 if badge else 0.42), min(c, 0.2 if badge else 0.14)
        accent, glow = from_oklch(l, c, h), from_oklch(l + (0.14 if badge else 0.33), c + (0 if badge else 0.03), h)
    if own:
        ground, tile, text = own["ground"], own["tile"], own["text"]
    elif day:
        ground, tile, text = mix("#e9e5e1", accent, 0.04), mix("#fbf9f7", accent, 0.02), "#221d1b"
    else:
        # The gaps between the keys are black: a page almost black would only look like a badly lit key.
        ground, tile, text = "#000000", mix("#19191b", accent, 0.09), "#ebe5e2"
    if not look.get("exact") and contrast(text, tile) < 4.5:
        text = max(("#000000", "#ffffff"), key=lambda c: contrast(c, tile))
    radius, glass = look.get("radius"), look.get("opacity")
    return {"ground": ground, "tile": tile, "text": text, "accent": accent, "glow": text if badge else glow, "badge": badge,
            "radius": radius if isinstance(radius, (int, float)) else RADIUS, "glass": glass if isinstance(glass, (int, float)) else 1,
            "font": look.get("fontFile") or look.get("font") or ""}


def worn(host):
    """What the keys wear: the theme picked for the Stream Deck, else the one the screens show now."""
    cfg, state = host.deck or {}, host.state
    theme = cfg.get("theme") or {}
    picked = themes.find(cfg, (cfg.get("streamdeck") or {}).get("theme"))
    over = picked or (state.get("flow_theme") if isinstance(state.get("flow_theme"), dict) else None)
    accent = (over or theme).get("accent")
    if accent == "system":
        accent = (state.get("appearance") or {}).get("accent")
    out = _worn(json.dumps(over or theme.get("look") or {}, sort_keys=True), hexed(rgb(accent, ACCENT)), light(theme, state))
    return {**out, **({"wall": [theme["image"], theme.get("dim", 0.3)]} if theme.get("image") and not picked else {})}

import colorsys
import math

STILL = {
    "relax": {"look": "#ffb46b", "kelvin": 2700, "level": 0.6},
    "reading": {"look": "#ffdcb4", "kelvin": 4000, "level": 1},
    "focus": {"look": "#dfe8ff", "kelvin": 6000, "level": 1},
    "night": {"look": "#ff6a14", "kelvin": 2200, "level": 0.1},
    "blue": {"look": "#1e46ff", "level": 0.8},
    "cinema": {"look": "#4a24c8", "level": 0.25},
    "romance": {"look": "#ff2e6d", "level": 0.45},
}

# A blink lasts 0.4 s at the fastest speed: under three flashes a second, for people sensitive to them.
MOVING = {
    "rainbow": {"style": "flow", "step": 3, "look": ["#ff0000", "#ffff00", "#00ff00", "#00ffff", "#0000ff", "#ff00ff"]},
    "pastel": {"style": "flow", "step": 5, "look": ["#ffa8c8", "#ffd9a0", "#b4f0c0", "#a0d8ff", "#cdb4ff"]},
    "aurora": {"style": "flow", "step": 5, "look": ["#00ff90", "#00c8b4", "#3c50ff", "#a028ff", "#00e070"]},
    "ocean": {"style": "flow", "step": 4, "look": ["#0028ff", "#0078ff", "#00d2e6", "#0050c8"]},
    "forest": {"style": "flow", "step": 5, "look": ["#0a8c1e", "#50c800", "#a0dc28", "#008250"]},
    "sunset": {"style": "flow", "step": 6, "look": ["#ff5a00", "#ff2850", "#b4289b", "#ff9628"]},
    "lava": {"style": "flow", "step": 3, "look": ["#ff1400", "#ff6400", "#c80028", "#ff3c00"]},
    "neon": {"style": "flow", "step": 2, "look": ["#ff00c8", "#00e6ff", "#7800ff"]},
    "halloween": {"style": "flow", "step": 3, "look": ["#ff5a00", "#7800c8", "#ff8200", "#3cb400"]},
    "fire": {"style": "flicker", "step": 0.3, "look": ["#ff3200", "#ff6e00", "#ff9600", "#dc1e00"]},
    "candle": {"style": "flicker", "step": 0.6, "look": ["#ff8c28", "#ff7814", "#ffa046", "#f06e0a"]},
    "snow": {"style": "flicker", "step": 1.2, "look": ["#ffffff", "#c8e1ff", "#96c8ff", "#e6f0ff"]},
    "christmas": {"style": "blink", "step": 2, "look": ["#ff0014", "#00c828", "#ffb432"]},
    "party": {"style": "blink", "step": 0.8, "look": ["#ff0050", "#00c8ff", "#ffdc00", "#a000ff", "#00ff64"]},
    "police": {"style": "blink", "step": 0.8, "look": ["#ff0000", "#0028ff"]},
}
SPEEDS = {"slow": 0.5, "normal": 1, "fast": 2}


def parse(color):
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


PALETTES = {k: [parse(c) for c in v["look"]] for k, v in MOVING.items()}


def blend(palette, at):
    at %= len(palette)
    i = int(at)
    a, b, part = palette[i], palette[(i + 1) % len(palette)], at - i
    return tuple(round(x + (y - x) * part) for x, y in zip(a, b))


def noise(a, b):
    return math.sin(a * 12.9898 + b * 78.233) * 43758.5453 % 1


def colors(effect, at, places=(0,)):
    """The colors of LEDs, `at` seconds into the effect. A place goes from 0, on the left, to 1."""
    palette, move = PALETTES[effect], MOVING[effect]
    turn = at / move["step"]
    if move["style"] == "flow":
        return [blend(palette, turn + p * len(palette)) for p in places]
    if move["style"] == "blink":
        return [palette[(int(turn) + int(p * 3.99)) % len(palette)] for p in places]
    beat, part = int(turn), turn % 1
    return [blend(palette, (noise(beat, i // 2) * (1 - part) + noise(beat + 1, i // 2) * part) * (len(palette) - 1)) for i in range(len(places))]


def tint(color):
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, round(c))) for c in color))


def warmth(kelvin):
    """The color a white of that temperature looks like."""
    t = max(1000, min(12000, kelvin)) / 100
    red = 255 if t <= 66 else 329.7 * (t - 60) ** -0.1332
    green = 99.47 * math.log(t) - 161.12 if t <= 66 else 288.12 * (t - 60) ** -0.0755
    blue = 255 if t >= 66 else 0 if t <= 19 else 138.52 * math.log(t - 10) - 305.04
    return tint((red, green, blue))


def sample(colors):
    """Up to six of these colors, enough to draw what the light looks like."""
    return list(dict.fromkeys(colors[i * len(colors) // 6] for i in range(6))) if colors else []


def shade_of(kelvin, hue=0, saturation=0):
    if kelvin:
        return {"look": warmth(kelvin), "kelvin": kelvin}
    return {"look": tint(c * 255 for c in colorsys.hsv_to_rgb((hue or 0) / 360 % 1, (saturation or 0) / 100, 1))}

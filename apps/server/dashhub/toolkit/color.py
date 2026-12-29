import math
import re


def rgb(color):
    """The value of a colour field (#rgb, #rrggbb or oklch) as red, green and blue from 0 to 1, None when it is something else."""
    color = str(color or "").strip().lower()
    if m := re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", color):
        digits = m[1] if len(m[1]) == 6 else "".join(c * 2 for c in m[1])
        return [int(digits[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    if m := re.fullmatch(r"oklch\(([\d.]+) ([\d.]+) ([\d.]+)\)", color):
        lightness, chroma, hue = map(float, m.groups())
        a, b = chroma * math.cos(math.radians(hue)), chroma * math.sin(math.radians(hue))
        lc = (lightness + 0.3963377774 * a + 0.2158037573 * b) ** 3
        mc = (lightness - 0.1055613458 * a - 0.0638541728 * b) ** 3
        sc = (lightness - 0.0894841775 * a - 1.2914855480 * b) ** 3
        linear = [max(0.0, min(1.0, v)) for v in (
            4.0767416621 * lc - 3.3077115913 * mc + 0.2309699292 * sc,
            -1.2684380046 * lc + 2.6097574011 * mc - 0.3413193965 * sc,
            -0.0041960863 * lc - 0.7034186147 * mc + 1.7076147010 * sc,
        )]
        return [12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055 for v in linear]
    return None

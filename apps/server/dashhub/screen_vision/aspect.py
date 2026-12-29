import math
import re

_ASPECT = re.compile(r"([1-9][0-9]{0,4}):([1-9][0-9]{0,4})\Z")
# A 1366x768 panel is nominally 16:9. This also tolerates a one-pixel
# rounding difference without falling back to differently shaped displays.
TOLERANCE = .002


def aspect_key(value):
    if value is None:
        return None
    match = _ASPECT.fullmatch(value) if isinstance(value, str) else None
    if not match:
        raise ValueError("Vision aspect must be WIDTH:HEIGHT, such as 16:9")
    width, height = (int(x) for x in match.groups())
    divisor = math.gcd(width, height)
    return f"{width // divisor}:{height // divisor}"


def format_aspect(w, h):
    divisor = math.gcd(w, h)
    return f"{w//divisor}:{h//divisor}"


def aspect_difference(width, height, expected):
    target_w, target_h = map(int, expected.split(":"))
    return abs(width * target_h - height * target_w) / (height * target_w)


def aspect_matches(width, height, expected):
    return width > 0 and height > 0 and aspect_difference(width, height, expected) <= TOLERANCE

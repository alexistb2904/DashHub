"""What a Stream Deck shows on all its keys for a moment. Each panel is {key: (face, what it does)}."""
from . import keyart

DIGITS = "1234567890"


def _icon(name, does, **more):
    return {"t": "icon", "icon": name, **more}, does


def digits(p, cols, rows):
    """The PIN code or the minutes of a timer. Three rows of five keys hold a whole pad, fewer keys show the digits in turn."""
    pin, typed = p["kind"] == "pin", p["typed"]
    text = p["note"] or ("•" * len(typed) if pin else f"{typed or 0} min")
    title = {"t": "words", "text": text, "alert": True} if p["note"] else keyart.big(text or "PIN", p["w"].get("label") or "", icon="lock" if pin else "timer")
    back = _icon("backspace", "erase") if typed else _icon("x", "close")
    if cols >= 5 and rows >= 3:
        left = (cols - 5) // 2
        pad = {(n % 3, n // 3): (keyart.big(DIGITS[n]), DIGITS[n]) for n in range(9)}
        pad.update({(3, 0): back, (3, 1): (keyart.big("0"), "0"), (3, 2): _icon("x", "close") if typed else (None, None),
                    (4, 0): (title, None), (4, 2): _icon("check", "ok", off=not typed, fill="on" if typed else None)})
        return {row * cols + left + col: key for (col, row), key in pad.items() if key[0]}
    room = cols * rows - 3
    parts = -(-len(DIGITS) // room)
    at = p["part"] % parts
    out = {key: (keyart.big(d), d) for key, d in enumerate(DIGITS[at * room:(at + 1) * room])}
    last = cols * rows - 1
    # With so few keys, the one that confirms also says what is typed.
    done = (keyart.big(text, "OK", icon="check", fill="on"), "ok") if typed else (title, None) if p["note"] else _icon("lock" if pin else "timer", None, off=True)
    return {**out, last - 2: _icon("chevron-right", "part", foot=f"{at + 1}/{parts}"), last - 1: back, last: done}


def levels(level, muted, mutes, cols, rows):
    """A level to set: minus, the level, plus, then steps ready to press."""
    ring = {"t": "ring", "ratio": level, "text": f"{round(level * 100)} %", "off": muted, **({"icon": "volume-off"} if muted else {})}
    out = {0: _icon("minus", ("by", -0.05)), 1: (ring, ("mute", 0) if mutes else None), 2: _icon("plus", ("by", 0.05))}
    last = cols * rows - 1
    steps = min(cols, last - cols, 5)
    for i in range(steps):
        part = i / (steps - 1)
        out[cols + i] = keyart.big(f"{round(part * 100)} %", off=abs(part - level) > 0.02), ("to", part)
    return {**out, last: _icon("x", "close")}

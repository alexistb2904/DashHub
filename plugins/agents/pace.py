"""How fast a usage window is being spent, compared with how much of it has gone by.

The widget only draws what this returns (widget.js reads `pace` on each window), so the rule lives in one place.
d = share used − share of the window elapsed, in points:
- over: the limit is reached, or d > 25 (far ahead: it runs out well before the reset);
- fast: d > 10;
- on: d within ±10;
- calm: d < −10, or too early to say (under 4 % of the window gone, or under 1 % used).
At a steady pace any d > 0 runs out before the reset, so `full_at` (when it would be full) is given whenever that
comes first, once a tenth of the window has gone by, whatever the state.
"""

SPANS = {"five_hour": 5 * 3600, "seven_day": 7 * 86400, "week": 7 * 86400, "month": 30 * 86400}


def span_of(key, window):
    """The length of a window in seconds: its own `span`, else the one its key implies, else None."""
    span = window.get("span") if isinstance(window, dict) else None
    if isinstance(span, (int, float)) and span > 0:
        return span
    if key.startswith("seven_day"):
        return SPANS["seven_day"]
    return SPANS.get(key)


def pace(pct, resets_at, span, now):
    """{"elapsed": 0..1, "state": over|fast|on|calm, "full_at": epoch or None}, or None without a known window."""
    if not span or not resets_at or not isinstance(pct, (int, float)):
        return None
    left = resets_at - now
    elapsed = min(1.0, max(0.0, 1 - left / span))
    full_at = None
    if 0 < pct < 100 and elapsed >= 0.1 and left > 0:
        to_full = (100 - pct) * elapsed * span / pct
        full_at = round(now + to_full) if to_full < left else None
    diff = pct - elapsed * 100
    if pct >= 100 or (elapsed >= 0.04 and diff > 25):
        state = "over"
    elif elapsed < 0.04 or pct < 1 or diff < -10:
        state = "calm"
    else:
        state = "fast" if diff > 10 else "on"
    return {"elapsed": round(elapsed, 4), "state": state, "full_at": full_at}


def windows(usage, now):
    """The live windows of a usage reading, each with its pace."""
    out = {}
    for key, w in (usage or {}).items():
        if isinstance(w, dict) and isinstance(w.get("pct"), (int, float)) and w.get("resets_at", 0) > now:
            found = pace(w["pct"], w["resets_at"], span_of(key, w), now)
            out[key] = {**w, "pace": found} if found else w
    return out

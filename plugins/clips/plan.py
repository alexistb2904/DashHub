import re

MIN_SECONDS, MAX_SECONDS = 5, 1800
GB = 1 << 30
MOST_MBPS, MOST_SOFTWARE_MBPS = 100, 8
DETAIL = {"light": 0.07, "balanced": 0.1, "high": 0.15}
HEVC_SAVES = 0.65
SOUND = 192_000  # bytes a second of one source, kept as it is until a clip is saved
KINDS = ("output", "input", "app")
SCREEN = {"id": "", "name": "", "width": 1920, "height": 1080, "hz": 60, "primary": True}

# What each profile writes in the settings. Any other mix is "custom".
AUTO = {"resolution": "auto", "fps": "auto", "seconds": "auto", "bitrate": "auto", "quality": "auto"}
PROFILES = {
    "auto": AUTO,
    "low": {"resolution": "720", "fps": "30", "seconds": "20", "bitrate": "4", "quality": "light"},
    "medium": {"resolution": "1080", "fps": "60", "seconds": "30", "bitrate": "12", "quality": "balanced"},
    "high": {"resolution": "1440", "fps": "60", "seconds": "30", "bitrate": "30", "quality": "high"},
    "ultimate": {"resolution": "screen", "fps": "screen", "seconds": "60", "bitrate": "auto", "quality": "high"},
}


def bounded(value, default, low, high):
    try:
        return min(high, max(low, int(float(value))))
    except (TypeError, ValueError, OverflowError):
        return default


def percent(level):
    return bounded(level, 100, 0, 200)


def sources(rows):
    out, seen = [], set()
    for row in rows if isinstance(rows, list) else []:
        value = str(row.get("value") or "") if isinstance(row, dict) and row.get("on", True) else ""
        kind, _, name = value.partition(":")
        # A name typed by hand is the program of an app that was not open.
        if kind not in KINDS or not name:
            kind, name = "app", value
        if name and (kind, name) not in seen:
            seen.add((kind, name))
            out.append({"id": name, "kind": kind, "level": percent(row.get("level", 100)) / 100, "label": str(row.get("label") or name)})
    return out


def main_of(screens):
    return next((s for s in screens if s.get("primary")), screens[0])


def chosen(machine, wanted):
    screens = machine.get("monitors") or [SCREEN]
    return [s for s in screens if s["id"] in wanted] or [main_of(screens)]


def numbers(machine):
    """The number of each screen: the order of Windows when it gives one, else the order of the list."""
    def order(item):
        found = re.search(r"DISPLAY(\d+)$", item[1])
        return int(found[1]) if found else item[0]

    return {name: n for n, (_, name) in enumerate(sorted(enumerate(s["id"] for s in machine.get("monitors") or [SCREEN]), key=order), 1)}


def listening(heard, microphone):
    """The sources with an ear on the microphone, which is only heard by DashHub when it is not in the clips."""
    mine = sources([{**row, "on": True} for row in microphone[:1]])
    out = [{**s, "ear": bool(mine) and (s["kind"], s["id"]) == (mine[0]["kind"], mine[0]["id"])} for s in heard]
    return out + [{**s, "level": 0, "ear": True} for s in mine if not any(o["ear"] for o in out)]


STILL, STIRRED, LOOKED = 0.02, 1.5, 20  # LOOKED: the seconds compared, the last 5 against the ones before


def stirred(motion, bitrate):
    """How the picture moved around a reaction: True when it moved more than before, False when nothing did, None in between."""
    now, before = sum(motion[-5:]) / 5, sorted(motion[:-5])
    if now < bitrate / 8 * STILL:
        return False
    return True if before and now > STIRRED * before[len(before) // 2] else None


def plan(config, machine, memory, heard=0, screen=None, count=1, around=0):
    def pick(key, auto):
        value = config.get(key)
        return auto if value in (None, "", "auto") else value

    screen, software, dedicated = screen or chosen(machine, ())[0], not machine.get("hardware"), machine.get("dedicated")
    wide, tall, hz = screen["width"], screen["height"], max(24, screen.get("hz") or 60)
    small = memory < 8 * GB
    lines = pick("resolution", 720 if software else 1440 if dedicated else 1080)
    fps = pick("fps", 30 if software else 60)
    seconds = bounded(pick("seconds", 20 if software or small else 30), 30, MIN_SECONDS, MAX_SECONDS)
    kept = min(MAX_SECONDS, max(seconds, around))
    detail = DETAIL.get(pick("quality", "light" if software else "balanced"), DETAIL["balanced"])
    hevc = config.get("format") == "h265" and bool(machine.get("hevc"))

    # "1080p" counts the short side, so a screen turned on its side keeps the same detail.
    short = min(wide, tall)
    lines = short if lines == "screen" else bounded(lines, short, 240, short)
    fps = hz if fps == "screen" else bounded(fps, 60, 10, hz)
    if software:
        lines, fps = min(lines, 720), min(fps, 30)
    height = tall * lines // short
    width = wide * lines // short

    asked = bounded(pick("bitrate", 0), 0, 0, MOST_MBPS) * 1_000_000
    # Pictures that follow each other closely differ less, so the ones past 60 a second cost half as much.
    bitrate = asked or detail * width * height * (min(fps, 60) + max(0, fps - 60) / 2) * (HEVC_SAVES if hevc else 1)
    sound = SOUND * (kept + 2) * heard
    room = (max(GB // 4, memory // 8) / count - sound) * 8 / (kept + 2)
    bitrate = int(max(1_000_000, min(bitrate, room, (MOST_SOFTWARE_MBPS if software else MOST_MBPS) * 1_000_000)))
    return {"monitor": screen["id"], "width": width, "height": height, "native": height == tall, "fps": fps, "bitrate": bitrate, "seconds": seconds, "kept": kept, "hevc": hevc,
            "software": software, "megabytes": round((bitrate / 8 * (kept + 2) + sound) / 1e6)}

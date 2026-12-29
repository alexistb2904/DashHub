"""The Stream Deck keys: one large figure per key, read in half a second."""
from dashhub.stream_deck import keyart

# The colours of widget.css
YELLOW, BLUE, GREEN, RED, PIT, PALE = "#f2c200", "#1f6fe0", "#1f9d55", "#d3212c", "#7a35d8", "#f4f4f4"
FLAGS = {"red": RED, "black": "#000000", "orange": "#e8730c", "checkered": PALE, "sc": YELLOW, "vsc": YELLOW, "formation": YELLOW, "yellow": YELLOW, "slippery": YELLOW,
         "blue": BLUE, "white": PALE, "green": GREEN, "penalty": RED, "limiter": PIT, "lane": PIT}
MARKS = {"best": "#a866ff", "own": "#2fb866", "slow": "#e0b400"}


def clock(seconds):
    m, rest = divmod(round(seconds, 3), 60)
    return f"{int(m)}:{rest:06.3f}" if m else f"{rest:.3f}"


def flag(plugin, s, state, w, wide, high):
    kind = "limiter" if s.get("pit") == "limiter" else s["flag"] if s.get("flag") in FLAGS and s["flag"] != "green" else "lane" if s.get("pit") == "lane" else s.get("flag")
    if kind not in FLAGS:
        return keyart.away("flag")
    text = plugin.t(f"simracing.pit_{kind}" if kind in ("limiter", "lane") else f"simracing.flag_{kind}")
    where = s.get("yellow_sectors") if kind == "yellow" else None
    head = {"t": "words", "text": text, "icon": "flag", "fill": FLAGS[kind], **({"top": plugin.t("simracing.sector", n=", ".join(map(str, where)))} if where else {})}
    return {"faces": [head] + [{"t": "icon", "icon": "flag", "fill": FLAGS[kind]}] * (wide * high - 1)}


def fuel(plugin, s, state, w, wide, high):
    f = state.get("simracing_fuel") or {}
    laps, level, percent, unit = f.get("laps"), f.get("level"), f.get("percent"), f.get("unit")
    if level is None and percent is None:
        return keyart.away("drop")
    litres = "" if level is None else f"{level:.1f} {unit}"
    if laps is not None:
        big, foot = f"{laps:.1f}", litres or f"{percent} %"
    else:
        big, foot = (f"{level:.1f}", unit) if level is not None else (f"{percent} %", "")
    margin, add, per_lap = f.get("margin"), f.get("add"), f.get("per_lap")
    low = (laps is not None and laps < 2) or (margin is not None and margin < 0)
    faces = [keyart.big(big, foot=foot, icon="drop", fill=keyart.ALERT if low else None)]
    if add is not None and add > 0:
        faces.append(keyart.big(f"+{add:.1f}", plugin.t("simracing.v_fuel_add"), foot=unit))
    if margin is not None:
        faces.append(keyart.big(f"{margin:+.1f}", plugin.t("simracing.v_fuel_margin"), fill=keyart.ALERT if margin < 0 else None))
    if per_lap is not None:
        faces.append(keyart.big(f"{per_lap:.2f}", plugin.t("simracing.v_fuel_per_lap"), foot=unit))
    return {"faces": faces[:wide * high]}


def laps(plugin, s, state, w, wide, high):
    done = state.get("simracing_laps") or []
    if not done:
        return keyart.away("timer")
    last, best = done[-1][1], min((lap[1] for lap in done if lap[2] != 0 and not any(lap[3:])), default=None)
    fill = MARKS["best"] if last == best else None
    head = keyart.big(clock(last), plugin.t("simracing.v_last"), fill=fill)
    if wide * high == 1:
        return {"faces": [{**head, **({"foot": clock(best)} if best else {})}]}
    return {"faces": [head, keyart.big(clock(best) if best else "-", plugin.t("simracing.v_best"))]}


def sectors(plugin, s, state, w, wide, high):
    found = state.get("simracing_sectors") or {}
    now, last = found.get("now") or [], found.get("last") or []
    count = max(len(now), len(last), min(s.get("sectors") or 0, 4))
    if not 1 < count < 7:
        return keyart.away("timer")

    def face(i):
        one = now[i] if i < len(now) else last[i] if i < len(last) else None
        old = i >= len(now)
        return keyart.big(clock(one["time"]) if one else "-", plugin.t("simracing.sector", n=i + 1), off=old, fill=None if old else MARKS.get(one.get("mark")))

    # One key shows the sector that ended last
    return {"faces": [face(max(len(now or last), 1) - 1)] if wide * high == 1 else [face(i) for i in range(count)][:wide * high]}


def dash(plugin, s, state, w, wide, high):
    live, car = state.get("simracing_live") or {}, state.get("simracing_car") or {}
    gear, speed, rpm = live.get("gear"), live.get("speed"), live.get("rpm")
    if gear is None and speed is None:
        return keyart.away("steering")
    unit = plugin.t("simracing.mph" if s.get("unit") == "mph" else "simracing.kmh")
    most = car.get("max_rpm") or car.get("shift_rpm")
    bar = keyart.part(rpm / most if most and rpm is not None else (live.get("lights") or 0) / 15)
    head = keyart.big(gear or "-", bar=bar, fill=keyart.ALERT if live.get("shift") else None)
    fast = "-" if speed is None else str(speed)
    if wide * high == 1:
        return {"faces": [{**head, "foot": f"{fast} {unit}"}]}
    faces = [head, keyart.big(fast, foot=unit)]
    if rpm is not None:
        faces.append(keyart.big(str(round(rpm, -1)), foot=plugin.t("simracing.rpm"), bar=bar))
    return {"faces": faces[:wide * high]}


def tyres(plugin, s, state, w, wide, high):
    found = state.get("simracing_tyres") or {}
    wheels = found.get("wheels") or []
    if not wheels:
        return keyart.away("car")

    def own(key):
        if w.get(key) in (None, ""):
            return found.get(key)
        value = keyart.number(w[key])
        return value * 1.8 + 32 if s.get("temp") == "f" else value

    cold, hot = own("cold"), own("hot")

    def temp(v):
        return v.get("temp") if v.get("temp") is not None else v.get("surface")

    def face(v):
        # A game that only says how warm a tyre is, from 0.9 to 1.1 in its range
        x, low, high_ = (v["heat"], 0.9, 1.1) if v.get("heat") is not None and cold is None else (temp(v), cold, hot)
        fill = None if None in (x, low, high_) or high_ <= low else BLUE if x < low else RED if x > high_ else GREEN
        pressure = v.get("pressure")
        foot = "" if pressure is None else f"{pressure:.{2 if s.get('pressure') == 'bar' else 1}f} {s.get('pressure') or ''}".strip()
        return keyart.big("-" if temp(v) is None else f"{round(temp(v))}°", foot=foot, fill=fill)

    if wide * high < 4:
        return {"faces": [face(max(wheels, key=lambda v: temp(v) or 0))]}
    square = wide >= 2 and high >= 2
    return {"faces": [{**face(v), **({"at": [i % 2, i // 2]} if square else {})} for i, v in enumerate(wheels[:4])]}


KINDS = {"dash": dash, "flag": flag, "fuel": fuel, "laps": laps, "sectors": sectors, "tyres": tyres}
ICONS = {"dash": "steering", "flag": "flag", "fuel": "drop", "sectors": "timer", "tyres": "car"}


def faces(plugin, w, wide, high):
    kind = str(w.get("type", "")).partition(".")[2]
    if kind not in KINDS:
        return None
    state = plugin.host.state
    s = state.get("simracing") or {}
    # The lap times stay once the car is left
    if not s.get("on") and kind != "laps":
        return keyart.away(ICONS[kind])
    return KINDS[kind](plugin, s, state, w, wide, high)

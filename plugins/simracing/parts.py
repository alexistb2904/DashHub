"""The state keys, their names, and the units people chose. A name is always there, and null when the game does not give it."""
import math
import re

KEYS = {
    "": "on status demo game title unit temp pressure volume driver car car_id car_class track track_id layout length session position cars class_position class_cars lap laps laps_to_go time_left "
        "distance_left last best gap gap_behind flag yellow_sectors pit pits pits_to_do valid lap_kind sectors incidents warnings penalties beside driver_time_left aid aid_on problem",
    "live": "gear speed rpm lights shift time delta delta_last delta_game predicted spot throttle brake clutch steer boost",
    "motion": "g_lateral g_longitudinal g_vertical x y heading",
    "tyres": "compound age stop cold hot low high wheels fl fr rl rr",
    "fuel": "level unit percent capacity per_lap last_lap laps margin to_finish add battery energy",
    "car": "max_rpm shift_rpm max_boost tc tc_cut tc_on abs abs_on map bias water oil oil_pressure damage lights wiper tyre_set power torque",
    "sectors": "number now last best ideal",
    "weather": "air track sky rain rain_10 rain_30 rain_percent wetness grip grip_level wind",
    "cars": "me list classes hint",
    "spots": "me heading cars",
    "track": "id name layout length closed source learning box path points sectors corners",
}
BLANK = {part: dict.fromkeys(names.split()) for part, names in KEYS.items()}
WHEEL = dict.fromkeys("temp inner middle outer surface pressure wear brake heat".split())
CORNERS = ("fl", "fr", "rl", "rr")
LISTS = ("laps", "stints")
PARTS = {*KEYS, *LISTS, "raw"} - {""}
WORD = re.compile(r"simracing_([a-z]+)")
TYPE = re.compile(r'"simracing\.([a-z_]+)"')
# What each widget reads, besides the values people choose for its slots
READS = {"dash": ("live", "fuel", "car"), "tyres": ("tyres",), "fuel": ("fuel",), "laps": ("laps",), "relative": ("cars",), "radar": ("spots", "cars"), "map": ("track", "spots", "cars"),
         "sectors": ("sectors", "live"), "stint": ("stints", "fuel", "laps")}
MPH, FOOT, GALLON, PSI_BAR = 0.621371, 3.28084, 0.2641720524, 14.50377


def needs(text):
    """The parts read by a piece of the setup, given as JSON."""
    found = {p for p in WORD.findall(text) if p in PARTS}
    for kind in TYPE.findall(text):
        found.update(READS.get(kind, ()))
    if "simracing.class_" in text:
        # Worked out from the list of cars
        found.add("cars")
    return found


class Units:
    def __init__(self, config):
        self.speed_unit, self.temp_unit = config.get("speed") or "kmh", config.get("temp") or "c"
        self.pressure_unit, self.volume_unit = config.get("pressure") or "psi", config.get("volume") or "l"

    @property
    def names(self):
        return {"unit": self.speed_unit, "temp": self.temp_unit, "pressure": self.pressure_unit, "volume": self.volume_unit}

    def speed(self, v):
        return None if v is None else round(v * MPH if self.speed_unit == "mph" else v)

    def heat(self, v):
        return None if v is None else round(v * 1.8 + 32) if self.temp_unit == "f" else v

    def psi(self, v):
        return None if v is None else round(v / PSI_BAR, 2) if self.pressure_unit == "bar" else v

    def bar(self, v):
        return None if v is None else round(v * PSI_BAR, 1) if self.pressure_unit == "psi" else v

    def tyres(self, t):
        if not t:
            return dict(BLANK["tyres"])
        wheels = [{**WHEEL, **w, **{k: self.heat(w.get(k)) for k in ("temp", "inner", "middle", "outer", "surface", "brake")}, "pressure": self.psi(w.get("pressure"))} for w in t["wheels"]]
        return {**BLANK["tyres"], **t, "cold": self.heat(t.get("cold")), "hot": self.heat(t.get("hot")), "low": self.psi(t.get("low")), "high": self.psi(t.get("high")), "wheels": wheels,
                **dict(zip(CORNERS, wheels))}

    def fuel(self, f):
        out = {**BLANK["fuel"], **f}
        out.update((k, round(out[k])) for k in ("percent", "energy") if out[k] is not None)
        if not out["unit"]:
            # Only a share of the tank is known: a quantity would be made up
            return {**out, "level": None, "per_lap": None, "last_lap": None, "to_finish": None, "add": None}
        gallons = out["unit"] == "L" and self.volume_unit == "gal"
        for key, digits in (("level", 1), ("capacity", 1), ("per_lap", 2), ("last_lap", 2), ("to_finish", 1), ("add", 1)):
            if out[key] is not None:
                out[key] = round(out[key] * (GALLON if gallons else 1), digits)
        return {**out, "unit": "gal"} if gallons else out

    def car(self, c):
        return {**BLANK["car"], **c, "water": self.heat(c.get("water")), "oil": self.heat(c.get("oil")), "oil_pressure": self.bar(c.get("oil_pressure")), "max_boost": self.bar(c.get("max_boost"))}

    def weather(self, w):
        return {**BLANK["weather"], **w, "air": self.heat(w.get("air")), "track": self.heat(w.get("track"))}


def tidy(value):
    """What the game holds, made safe to send: no NaN, and no more digits than useful."""
    if isinstance(value, dict):
        return {k: tidy(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [tidy(v) for v in value]
    if isinstance(value, float):
        return float(f"{value:.5g}") if math.isfinite(value) else None
    return value

"""Assetto Corsa EVO, from the shared memory document Kunos published for it. Its physics page is the one of Competizione, the two others are its own."""
import math

from . import shm
from .assetto import readable
from .layout import Layout
from .model import Game, clean, filled, gear_name, lap_time, percent

PHYSICS, GRAPHICS, STATIC = (r"Local\acevo_pmf_" + page for page in ("physics", "graphics", "static"))
MAPPING = GRAPHICS
MOVE = Layout("tick@0i gas@4f brake@8f fuel@12f gear@16i rpm@20i steer@24f speed@28f g@44f3 limiter@248i boost@276f clutch@364f")
CAR = Layout("damage@224f5 out@244i bias@564f top@588i tcOn@672i absOn@676i suspension@680f4 water@712f pads@740f4 discs@756f4")
HEAD = Layout("tick@0i status@4i changeUp@43? tcOn@45? absOn@46? drs@53? water@116b air@117b oil@120f oilBar@124f waterBar@108f fuelBar@112f exhaust@128f km@160f delta@184i now@188i "
              "predicted@192i fuelPerKm@204f torque@212f power@216i spot@1244f battery@1248f where@1388i used@1456f perLap@1460f lapsLeft@1464f")
TYRE = Layout("slip@0f pressure@8f temp@12f brake@16f left@24f middle@28f right@32f compound@36s33 heat@124f")
TYRES_AT, TYRE_SIZE, GRAPHICS_SIZE, ID = 220, 256, 3964, 16
RACE = Layout("tc@1872b tcCut@1873b abs@1874b esc@1875b bias@1880f map@1884b done@2384i position@2388I drivers@2392I last@2396i best@2400i flag@2404i allFlag@2408i performance@2422s33 "
              "phase@2476s33 left@2524i laps@2544i lengthKm@2560f ideal@2819s15 first@3020s33 surname@3053s33 car@3086s33 box@3119? lane@3120? valid@3121? coordinates@3124f180 ahead@3844f after@3848f "
              "cars@3852B maxFuel@3928f maxBoost@3932f")
SHEET = Layout("version@15s15 session@32i sessionName@36s33 grip@72i air@76f ground@80f online@86? track@136s33 layout@169s33 length@204f")
CAR_IDS, CARS = (3940, 3944), 60
FLAGS = {1: "white", 2: "green", 3: "red", 4: "blue", 5: "yellow", 6: "black", 7: "penalty", 8: "checkered", 9: "orange", 10: "slippery"}
SESSIONS = {0: "time_attack", 1: "race", 2: "hotlap", 3: "cruise"}
NONE = 0x7FFFFFFF
REPLAY, LIVE, PAUSE = 1, 2, 3
WHEELS = ("FL", "FR", "RL", "RR")


def seconds(ms):
    return None if ms == NONE else lap_time(ms)


class Evo(Game):
    id, title = "ace", "Assetto Corsa EVO"
    turn = 1
    exes = ("assettocorsaevo.exe",)
    tick = page = graphics = sheet = key = None

    def read(self):
        with shm.view(GRAPHICS) as graphics:
            self.graphics = graphics and (graphics(0, GRAPHICS_SIZE + CARS * ID) or graphics(0, RACE.size))
            status = int.from_bytes(self.graphics[4:8], "little") if self.graphics else 0
        if status not in (REPLAY, LIVE, PAUSE):
            self.tick = None
            return False
        with shm.view(PHYSICS) as physics:
            self.page = physics and physics(0, 800)
        with shm.view(STATIC) as static:
            data = static and static(0, 256)
        if not self.page or not data:
            return False
        head = RACE.read(self.graphics)
        key = data[32:36], data[136:208], head["car"]
        if key != self.key:
            self.key, self.sheet = key, SHEET.read(data)
            self.reset()
        self.mode = {REPLAY: "replay", PAUSE: "pause"}.get(status, "drive")
        tick, self.tick = self.tick, (self.page[:4], self.graphics[:4])
        return tick not in (None, self.tick) and bool(head["car"])

    def close(self):
        self.tick = self.key = self.pid = None

    def _places(self, race):
        """[(number, me, x, z)]. Two readings of the document put the numbers 4 bytes apart: the right one is where my own car is."""
        count, me = min(race["cars"], CARS), self.graphics[24:24 + ID]
        at = race["coordinates"]
        for start in CAR_IDS:
            ids = [self.graphics[start + i * ID:start + (i + 1) * ID] for i in range(count)]
            if me in ids:
                return [(int.from_bytes(one, "little") % 0x7FFFFFFF, one == me, at[i * 3], at[i * 3 + 2]) for i, one in enumerate(ids)
                        if math.isfinite(at[i * 3]) and math.isfinite(at[i * 3 + 2]) and (at[i * 3] or at[i * 3 + 2])]
        return []

    def sample(self):
        m, h, r = MOVE.read(self.page), HEAD.read(self.graphics), RACE.read(self.graphics)
        pit = r["box"] or r["lane"] or h["where"] == 1
        x, z = next(((x, z) for _, me, x, z in self._places(r) if me), (None, None))
        delta = None if h["delta"] == NONE else clean(h["delta"] / 1000, -99, 99, 2)
        return {"gear": gear_name(m["gear"], 0), "speed": clean(abs(m["speed"]), 0, 1000), "rpm": clean(m["rpm"], 0, 50000), "shift": h["changeUp"] or None, "throttle": percent(m["gas"]),
                "brake": percent(m["brake"]), "clutch": percent(1 - m["clutch"]), "steer": percent(m["steer"]), "boost": clean(m["boost"], 0.01, 10, 2),
                "time": None if h["now"] == NONE else clean(h["now"] / 1000, 0, 3599, 3), "lap": clean(r["done"] + 1, 1, 9999), "spot": clean(h["spot"], 0, 1, 5), "last": seconds(r["last"]),
                "fuel": clean(m["fuel"], 0, 2000, 3), "pit": pit,
                # In the pits the game clears it for reasons of its own
                "valid": True if r["valid"] else None if pit else False, "x": x, "z": z, "game_delta": delta,
                "g": [clean(v, -50, 50, 2) for v in (m["g"][0], m["g"][2], m["g"][1])]}

    def race(self):
        r, s, h = RACE.read(self.graphics), self.sheet, HEAD.read(self.graphics)
        total = r["laps"] if 1 < r["laps"] < 2000 else None
        kind = SESSIONS.get(s["session"])
        # The leader is 0 in the running game, whatever the document says
        place = clean(r["position"] + 1, 1, 200) if r["drivers"] else None
        return {"car": readable(r["car"]), "car_id": r["car"], "car_class": r["performance"] or None, "track": readable(s["track"]) if s["track"] else None, "track_id": s["track"] or None,
                "layout": s["layout"] or None, "length": clean(s["length"], 100, 100000) or clean(r["lengthKm"] * 1000, 100, 100000), "driver": " ".join(filter(None, (r["first"], r["surname"]))) or None,
                "session": kind, "position": place, "cars": clean(r["drivers"], 1, 200), "lap": clean(r["done"] + 1, 1, 9999), "laps": total, "last": seconds(r["last"]), "best": seconds(r["best"]),
                "flag": FLAGS.get(r["allFlag"]) or FLAGS.get(r["flag"]), "time_left": clean(r["left"] / 1000, 0, 90000) if not total and 0 < r["left"] < NONE else None,
                "pit": "limiter" if MOVE.read(self.page)["limiter"] == 1 else "lane" if r["box"] or r["lane"] or h["where"] == 1 else None,
                "gap": clean(abs(r["ahead"]), 0.001, 600, 1) if (place or 0) > 1 else None, "gap_behind": clean(abs(r["after"]), 0.001, 600, 1)}

    def tyres(self):
        wheels, kind = [], None
        for i, name in enumerate(WHEELS):
            t = TYRE.read(self.graphics, TYRES_AT + i * TYRE_SIZE)
            # Left and right are seen from the driver, so the inside of a left wheel is its right
            inner, outer = (t["right"], t["left"]) if name[1] == "L" else (t["left"], t["right"])
            kind = kind or t["compound"] or None
            wheels.append({"temp": clean(t["temp"], 1, 500), "inner": clean(inner, 1, 500), "middle": clean(t["middle"], 1, 500), "outer": clean(outer, 1, 500),
                           "pressure": clean(t["pressure"], 1, 100, 1), "brake": clean(t["brake"], 5, 2000), "heat": clean(t["heat"], 0.01, 9, 2)})
        return {"compound": kind, "wheels": wheels}

    def fuel(self):
        h, r = HEAD.read(self.graphics), RACE.read(self.graphics)
        return {"level": clean(MOVE.read(self.page)["fuel"], 0, 2000, 3), "unit": "L", "capacity": clean(r["maxFuel"], 1, 2000, 1), "per_lap": clean(h["perLap"], 0.01, 500, 2),
                "battery": clean(h["battery"] * 100, 1, 100)}

    def car(self):
        c, h, r = CAR.read(self.page), HEAD.read(self.graphics), RACE.read(self.graphics)
        return {"max_rpm": clean(c["top"], 500, 50000), "water": clean(h["water"], 1, 200), "oil": clean(h["oil"], 1, 250), "oil_pressure": clean(h["oilBar"], 0.01, 30, 1),
                "max_boost": clean(r["maxBoost"], 0.05, 10, 2), "tc": clean(r["tc"], 0, 30), "tc_cut": clean(r["tcCut"], 0, 30), "abs": clean(r["abs"], 0, 30), "map": clean(r["map"], 0, 30),
                "bias": clean(r["bias"] * 100, 1, 99, 1), "tc_on": h["tcOn"], "abs_on": h["absOn"], "damage": max([min(v, 100) for v in (clean(d, 0, 1e5) or 0 for d in c["damage"])])}

    def weather(self):
        return filled(air=clean(HEAD.read(self.graphics)["air"], -30, 60), track=clean(self.sheet["ground"], -30, 90))

    def cars(self):
        return [{"id": one, "me": me, "x": x, "z": z} for one, me, x, z in self._places(RACE.read(self.graphics))]

    def raw(self):
        race = {k: v for k, v in RACE.read(self.graphics).items() if k not in ("first", "surname", "coordinates")}
        return {"physics": {**MOVE.read(self.page), **CAR.read(self.page)}, "graphics": {**HEAD.read(self.graphics), **race},
                "tyres": [TYRE.read(self.graphics, TYRES_AT + i * TYRE_SIZE) for i in range(4)], "static": self.sheet}

"""RaceRoom Racing Experience, from r3e.h of Sector3's own r3e-api (version 3). New fields only come where old ones were kept free, so the first ones never move."""
import math

from . import shm
from .layout import Layout
from .model import PSI_KPA, Game, clean, gear_name, percent

MAPPING = "$R3E"
MAJOR, MAX_CARS = 3, 128
HEAD = Layout("major@0i minor@4i drivers@8i size@12i mode@16i paused@20i menu@24i replay@28i tick@44i x@56d y@64d z@72d track@600s64 layout@664s64 trackId@728i layoutId@732i length@736f "
              "starts@740f3 session@780i lengthFormat@788i left@820f laps@812i lane@848i pits@920i phase@796i")
RACE = Layout("yellow@932i yellows@948i3 blue@964i black@968i green@972i checkered@976i white@980i warning@984i place@988i classPlace@992i warnings@1000i penalties@1024i done@1028i valid@1032i "
              "sector@1036i spot@1044f best@1068f last@1084f now@1100f split1@1104f split2@1108f ahead@1124f after@1128f delta@1132f incidents@1172i me@1196s64 number@1260i class@1264i model@1268i "
              "slot@1288i engine@1296i name@1324s64 control@1388i")
CAR = Layout("speed@1392f rps@1396f topRps@1400f shiftRps@1404f gear@1408i force@1440f3 fuel@1456f capacity@1460f perLap@1464f energy@1468f energyFull@1472f water@1480f oil@1484f oilPressure@1492f "
             "boost@1496f gas@1500f brake@1508f clutch@1516f steer@1524f absOn@1536i tcOn@1540i drs@1556i drsReady@1560i drsOpen@1568i limiter@1572i push@1576i pushing@1580i bias@1596f battery@1608f "
             "abs@1616i lights@1620i")
TYRES = Layout("wear@1680f4 pressure@1712f4 heat@1744f24 kind@1848i brake@1856f16 tc@1936i map@1940i hurt@1984f4 count@2008i")
DRIVER = Layout("name@0s64 number@64i class@68i model@72i slot@92i finish@128i place@132i classPlace@136i spot@144f at@148f3 done@164i best@200f3 lane@224i last@188f3")
SIZE, DRIVERS_AT = 2012, 4
SESSIONS = {0: "practice", 1: "qualifying", 2: "race", 3: "practice"}
COMPOUNDS = {0: "primary", 1: "alternate", 2: "soft", 3: "medium", 4: "hard"}
RPM = 60 / math.tau
PLAYER, REPLAY, ACTIVE = 0, 3, 5


class RaceRoom(Game):
    id, title = "raceroom", "RaceRoom"
    # The same left-handed world as rFactor 2, its header gives +x to the left and +z to the back of the car
    turn = -1
    exes = ("rrre64.exe", "rrre.exe")
    tick = key = None

    def read(self):
        with shm.view(MAPPING) as view:
            data = view and view(0, SIZE)
            head = HEAD.read(data) if data else {}
            if not head or head["major"] != MAJOR or head["session"] not in SESSIONS or not head["track"]:
                self.tick = None
                return False
            tyres = TYRES.read(data)
            count, size, at = min(max(tyres["count"], 0), MAX_CARS), head["size"], head["drivers"] + DRIVERS_AT
            table = view(at, count * size) if count and DRIVER.size <= size <= 4096 and at >= SIZE else None
        self.head, self.facts, self.machine, self.wheels = head, RACE.read(data), CAR.read(data), tyres
        self.field = [DRIVER.read(table, i * size) for i in range(count)] if table else []
        key = head["trackId"], head["layoutId"], head["session"], self.facts["model"]
        if key != self.key:
            self.key = key
            self.reset()
        control = self.facts["control"]
        self.mode = "replay" if head["replay"] == 1 or control == REPLAY else "pause" if head["paused"] == 1 else "watch" if head["menu"] == 1 or control != PLAYER else "drive"
        tick, self.tick = self.tick, head["tick"]
        return tick not in (None, self.tick)

    def close(self):
        self.tick = self.key = self.pid = None

    def _splits(self):
        r = self.facts
        first, both = clean(r["split1"], 1, 3599, 3), clean(r["split2"], 1, 3599, 3)
        if r["sector"] not in (2, 3) or not first:
            return []
        return [first, round(both - first, 3)] if r["sector"] == 3 and both and both > first else [first]

    def sample(self):
        h, r, c = self.head, self.facts, self.machine
        rpm = clean(c["rps"] * RPM, 0, 50000)
        here = math.isfinite(h["x"]) and math.isfinite(h["z"]) and bool(h["x"] or h["z"])
        return {"gear": gear_name(c["gear"]), "speed": clean(abs(c["speed"]) * 3.6, 0, 1000, 1), "rpm": rpm, "throttle": clean(c["gas"] * 100, 0, 100), "brake": clean(c["brake"] * 100, 0, 100),
                "clutch": clean(c["clutch"] * 100, 0, 100), "steer": percent(c["steer"]), "boost": clean(c["boost"], 0.01, 10, 2), "time": clean(r["now"], 0, 3599, 3),
                "lap": clean(r["done"] + 1, 1, 9999), "spot": clean(r["spot"], 0, 1, 5), "last": clean(r["last"], 1, 3599, 3), "fuel": clean(c["fuel"], 0, 2000, 3), "energy": self._energy(),
                "pit": h["lane"] == 1, "valid": None if r["valid"] < 0 else r["valid"] == 1, "x": round(h["x"], 2) if here else None, "z": round(h["z"], 2) if here else None,
                "splits": self._splits(), "game_delta": clean(r["delta"], -99, 99, 2), "g": [clean(v / 9.80665, -50, 50, 2) for v in (c["force"][0], -c["force"][2], c["force"][1])]}

    def _energy(self):
        c = self.machine
        return clean(c["energy"] / c["energyFull"] * 100, 0, 100, 3) if c["energyFull"] > 0 else None

    def _flag(self):
        r = self.facts
        return next((name for name, on in (("black", r["black"]), ("checkered", r["checkered"]), ("yellow", r["yellow"]), ("blue", r["blue"]), ("white", r["white"]), ("penalty", r["warning"]),
                                           ("green", r["green"])) if on > 0), None)

    def race(self):
        h, r, c = self.head, self.facts, self.machine
        total = clean(h["laps"], 1, 2000)
        out = {"car": None, "car_id": str(r["model"]) if r["model"] > 0 else None, "car_class": None, "track": h["track"], "track_id": str(h["trackId"]) if h["trackId"] > 0 else h["track"],
               "layout": h["layout"] or None, "length": clean(h["length"], 100, 100000), "driver": r["name"] or None, "session": SESSIONS[h["session"]], "position": clean(r["place"], 1, 200),
               "class_position": clean(r["classPlace"], 1, 200), "cars": len(self.field) or None, "lap": clean(r["done"] + 1, 1, 9999), "laps": total,
               "time_left": clean(h["left"], 0, 90000) if not total else None, "last": clean(r["last"], 1, 3599, 3), "best": clean(r["best"], 1, 3599, 3), "gap": clean(r["ahead"], 0.001, 600, 1),
               "gap_behind": clean(r["after"], 0.001, 600, 1), "flag": self._flag(), "pit": "limiter" if c["limiter"] == 1 else "lane" if h["lane"] == 1 else None, "pits": clean(h["pits"], 0, 999),
               "incidents": clean(r["incidents"], 0, 9999), "warnings": clean(r["warnings"], 0, 999), "penalties": clean(r["penalties"], 0, 99), "sectors": 3,
               # 2 is a race on time with one more lap after the clock
               "extra_laps": int(h["lengthFormat"] == 2)}
        if any(v == 1 for v in r["yellows"]):
            out["yellow_sectors"] = [i + 1 for i, v in enumerate(r["yellows"]) if v == 1]
        if c["drs"] == 1:
            out.update(aid="drs", aid_on=c["drsOpen"] == 1)
        elif c["push"] > 0:
            out.update(aid="overtake", aid_on=c["pushing"] == 1)
        return out

    def tyres(self):
        t, wheels = self.wheels, []
        for i, side in enumerate("LRLR"):
            left, middle, right, _, cold, hot = t["heat"][i * 6:i * 6 + 6]
            left, middle, right = (clean(v, 1, 500) for v in (left, middle, right))
            inner, outer = (right, left) if side == "L" else (left, right)
            wheels.append({"temp": round((left + middle + right) / 3) if None not in (left, middle, right) else None, "inner": inner, "middle": middle, "outer": outer,
                           "pressure": clean(t["pressure"][i] * PSI_KPA, 1, 100, 1), "wear": clean(100 - t["wear"][i] * 100, 0, 100), "brake": clean(t["brake"][i * 4], 5, 2000)})
        cold, hot = clean(t["heat"][4], 1, 500), clean(t["heat"][5], 1, 500)
        return {"compound": COMPOUNDS.get(t["kind"]), "wheels": wheels, **({"cold": cold, "hot": hot} if cold and hot and cold < hot else {})}

    def fuel(self):
        c = self.machine
        return {"level": clean(c["fuel"], 0, 2000, 3), "unit": "L", "capacity": clean(c["capacity"], 1, 2000, 1), "per_lap": clean(c["perLap"], 0.01, 500, 2), "battery": clean(c["battery"], 0.1, 100),
                "energy": self._energy()}

    def car(self):
        c, t = self.machine, self.wheels
        whole = [v for v in t["hurt"] if 0 <= v <= 1]
        return {"max_rpm": clean(c["topRps"] * RPM, 500, 50000), "shift_rpm": clean(c["shiftRps"] * RPM, 500, 50000), "water": clean(c["water"], 1, 200), "oil": clean(c["oil"], 1, 250),
                "oil_pressure": clean(c["oilPressure"] / 100, 0.01, 30, 1), "bias": clean(100 - c["bias"] * 100, 1, 99, 1) if c["bias"] >= 0 else None, "tc": clean(t["tc"], 0, 30),
                "abs": clean(c["abs"], 0, 30), "map": clean(t["map"], 0, 30), "tc_on": c["tcOn"] == ACTIVE if c["tcOn"] >= 0 else None, "abs_on": c["absOn"] == ACTIVE if c["absOn"] >= 0 else None,
                "lights": clean(c["lights"], 0, 5), "damage": round((1 - min(whole)) * 100) if whole else None}

    def cars(self):
        out, mine = [], self.facts["slot"]
        for d in self.field:
            spot, (x, _, z) = clean(d["spot"], 0, 1, 5), d["at"]
            here = math.isfinite(x) and math.isfinite(z) and bool(x or z)
            # Times since the start of the lap, like the ones of the lap being driven
            first, both, whole = (clean(v, 1, 3599, 3) for v in d["best"])
            out.append({"id": d["slot"], "me": d["slot"] == mine, "number": str(d["number"]) if d["number"] > 0 else None, "driver": d["name"] or None,
                        "class": str(d["class"]) if d["class"] > 0 else None, "position": clean(d["place"], 1, 200), "class_position": clean(d["classPlace"], 1, 200),
                        "lap": clean(d["done"] + 1, 1, 9999), "spot": spot, "progress": d["done"] + (spot or 0), "x": round(x, 2) if here else None, "z": round(z, 2) if here else None,
                        "pit": d["lane"] == 1, "out": d["finish"] > 1, "last": clean(d["last"][2], 1, 3599, 3), "best": whole,
                        "best_sectors": [first, round(both - first, 3), round(whole - both, 3)] if first and both and whole and first < both < whole else []})
        return out

    def sectors(self):
        starts = [clean(v, 0, 0.999, 4) for v in self.head["starts"]]
        return starts if None not in starts and starts[0] < starts[1] < starts[2] else []

    def raw(self):
        return {"session": self.head, "race": {k: v for k, v in self.facts.items() if k not in ("me", "name")}, "car": self.machine, "tyres": self.wheels}

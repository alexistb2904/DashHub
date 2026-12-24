"""Automobilista 2 and Project CARS 2 fill the same shared memory (SharedMemory.h of Project CARS 2, version 8, and what Automobilista 2 added after it, versions 10 to 14)."""
import math

from . import shm
from .layout import Layout
from .model import PSI_KPA, Game, clean, filled, gear_name, percent

MAPPING = "$pcars2$"
MAX_CARS = 64
HEAD = Layout("version@0I game@8I session@12I state@16I me@20i count@24i")
CAR = Layout("active@0? driver@1s64 at@68f3 distance@80f place@84I done@88I lap@92I sector@96i")
CARS_AT, CAR_SIZE = 28, 100
MAIN = Layout("car@6444s64 class@6508s64 laps@6572I track@6576s64 layout@6640s64 length@6704f sectors@6708i invalid@6712? best@6716f last@6720f now@6724f ahead@6728f behind@6732f left@6740f "
              "split1@6752f split2@6756f split3@6760f flag@6800I reason@6804I pit@6808I schedule@6812I lights@6816I oil@6820f oilPressure@6824f water@6828f fuel@6840f capacity@6844f speed@6848f "
              "rpm@6852f top@6856f brake@6860f gas@6864f clutch@6868f steer@6872f gear@6876i absOn@6888? boosting@6900? boost@6904f heading@6912f force@6956f3")
WHEELS = Layout("heat@7072f4 wear@7136f4 brake@7184f4 tread@7200f4 carcass@7232f4 aero@7284f engine@7288f air@7292f ground@7296f rain@7300f wind@7304f pressure@7372f4")
NAMES = Layout("name@19252s64 layoutName@19316s64 bias@19380f tyre@19388s40")
MORE = Layout("duration@20576f extraLaps@20580i left@20584f4 middle@20600f4 right@20616f4 drs@20632I abs@20660i tc@20664i yellow@20688i")
SEQUENCE = Layout("tick@7320I")
# One value per car each: sectors of this lap and best ones, best and last lap, pit mode, car and class
MANY = {"best1": (8176, "f"), "best2": (8432, "f"), "best3": (8688, "f"), "best": (8944, "f"), "last": (9200, "f"), "state": (9520, "I"), "pit": (9776, "I")}
TABLE = Layout(" ".join(f"{k}@{at}{kind}64" for k, (at, kind) in MANY.items()))
CAR_NAMES, CLASS_NAMES, NAME = 11056, 15152, 64
OLD_SIZE, SIZE, NEW = 20576, 20692, 10
PLAYING, PAUSED, MENU, REPLAYS = 2, 3, 4, (6, 7)
LIMITER, HAS_DRS, DRS_OPEN = 8, 1, 16
FLAGS = {1: "green", 2: "blue", 3: "white", 4: "white", 5: "red", 6: "yellow", 7: "yellow", 8: "penalty", 9: "orange", 10: "black", 11: "checkered"}
SESSIONS = {1: "practice", 2: "practice", 3: "qualifying", 4: "race", 5: "race", 6: "time_attack"}
KELVIN = 273.15


class Madness(Game):
    id, title = "ams2", "Automobilista 2"
    # RaceIQ and Crew Chief both turn its world around: x and z drawn as they are would mirror the track
    turn = -1
    exes = ("ams2avx.exe", "ams2.exe", "pcars2avx.exe", "pcars2.exe")
    tick = key = None
    data = b""

    def read(self):
        with shm.view(MAPPING) as view:
            head = view and view(0, HEAD.size)
            info = HEAD.read(head) if head else {}
            if not info or info["game"] not in (PLAYING, PAUSED, MENU, *REPLAYS) or not 0 <= info["me"] < info["count"] <= MAX_CARS or not 8 <= info["version"] <= 30:
                self.tick = None
                return False
            data = view(0, SIZE) or view(0, OLD_SIZE)
            # An odd count means that the game was writing
            tick = data and SEQUENCE.read(data)["tick"]
            if not data or tick % 2 or tick != SEQUENCE.read(view(0, SEQUENCE.size))["tick"]:
                return False
        self.data, self.head, self.main = data, info, MAIN.read(data)
        self.new = info["version"] >= NEW and len(data) == SIZE
        self.id, self.title = ("ams2", "Automobilista 2") if info["version"] >= NEW else ("pc2", "Project CARS 2")
        self.mine = self._car(info["me"])
        key = self.main["car"], self.main["track"], self.main["layout"], info["session"]
        if key != self.key:
            self.key, self.milli = key, False
            self.reset()
        self.mode = {PAUSED: "pause", MENU: "watch"}.get(info["game"], "replay" if info["game"] in REPLAYS else "drive")
        before, self.tick = self.tick, tick
        return before not in (None, tick) and bool(self.main["track"])

    def close(self):
        self.tick = self.key = self.pid = None

    def _car(self, i):
        return CAR.read(self.data, CARS_AT + i * CAR_SIZE)

    def _spot(self, distance):
        return clean(distance / self.main["length"], 0, 1, 5) if self.main["length"] > 0 else None

    def sample(self):
        m, me = self.main, self.mine
        done = [clean(m[f"split{i + 1}"], 1, 3599, 3) for i in range(max(0, min(me["sector"], 2)))]
        x, _, z = me["at"]
        here = math.isfinite(x) and math.isfinite(z) and bool(x or z)
        return {"gear": gear_name(m["gear"]), "speed": clean(abs(m["speed"]) * 3.6, 0, 1000, 1), "rpm": clean(m["rpm"], 0, 50000), "throttle": percent(m["gas"]), "brake": percent(m["brake"]),
                "clutch": percent(m["clutch"]), "steer": percent(m["steer"]), "time": clean(m["now"], 0, 3599, 3), "lap": clean(me["done"] + 1, 1, 9999), "spot": self._spot(me["distance"]),
                "last": clean(m["last"], 1, 3599, 3), "fuel": clean(m["fuel"] * m["capacity"], 0, 2000, 3), "pit": m["pit"] != 0, "valid": not m["invalid"],
                "x": round(x, 2) if here else None, "z": round(z, 2) if here else None, "splits": done if None not in done else [],
                "g": [clean(v / 9.80665, -50, 50, 2) for v in (m["force"][0], -m["force"][2], m["force"][1])]}

    def _left(self, more):
        """Seconds left. The header says milliseconds and Crew Chief reads seconds: the length of the session tells which one this game writes."""
        left, whole = self.main["left"], more["duration"] * 60
        if not 0 <= left < 1e9 or not 0 < whole <= 90000:
            return None
        self.milli = self.milli or left > whole + 1
        return clean(left / 1000 if self.milli else left, 0, whole + 1)

    def race(self):
        m, me, names = self.main, self.mine, NAMES.read(self.data)
        more = MORE.read(self.data) if self.new else {}
        total = m["laps"] if 1 < m["laps"] < 2000 and not more.get("duration") else None
        out = {"car": m["car"] or None, "car_id": m["car"] or None, "car_class": m["class"] or None, "track": names["name"] or m["track"], "track_id": m["track"], "layout": m["layout"] or None,
               "length": clean(m["length"], 100, 100000), "driver": me["driver"] or None, "session": SESSIONS.get(self.head["session"]), "position": clean(me["place"], 1, 200), "cars": self.head["count"],
               "lap": clean(me["done"] + 1, 1, 9999), "laps": total, "time_left": self._left(more) if more else None, "last": clean(m["last"], 1, 3599, 3), "best": clean(m["best"], 1, 3599, 3),
               "gap": clean(m["ahead"], 0.001, 600, 1), "gap_behind": clean(m["behind"], 0.001, 600, 1), "flag": "sc" if more.get("yellow", 0) > 0 else FLAGS.get(m["flag"]),
               "pit": "limiter" if m["lights"] & LIMITER else "lane" if m["pit"] else None, "sectors": clean(m["sectors"], 1, 20), "extra_laps": clean(more.get("extraLaps"), 0, 9)}
        if more.get("drs", 0) & HAS_DRS:
            out.update(aid="drs", aid_on=bool(more["drs"] & DRS_OPEN))
        return out

    def tyres(self):
        w, more = WHEELS.read(self.data), MORE.read(self.data) if self.new else None
        wheels = []
        for i, side in enumerate("LRLR"):
            left, middle, right = (clean(more[k][i], 1, 500) for k in ("left", "middle", "right")) if more else (None, None, None)
            inner, outer = (right, left) if side == "L" else (left, right)
            # The header says psi, the numbers are kilopascals
            wheels.append({"temp": clean(w["heat"][i], 1, 500), "inner": inner, "middle": middle, "outer": outer, "pressure": clean(w["pressure"][i] * PSI_KPA, 1, 100, 1),
                           "wear": clean(w["wear"][i] * 100, 0, 100), "brake": clean(w["brake"][i], 5, 2000)})
        return {"compound": NAMES.read(self.data)["tyre"] or None, "wheels": wheels}

    def fuel(self):
        m = self.main
        return {"level": clean(m["fuel"] * m["capacity"], 0, 2000, 3), "unit": "L", "capacity": clean(m["capacity"], 1, 2000, 1)} if m["capacity"] > 0 else {"percent": clean(m["fuel"] * 100, 0, 100, 1)}

    def car(self):
        m, w, more = self.main, WHEELS.read(self.data), MORE.read(self.data) if self.new else {}
        return {"max_rpm": clean(m["top"], 500, 50000), "water": clean(m["water"], 1, 200), "oil": clean(m["oil"], 1, 250), "oil_pressure": clean(m["oilPressure"] / 100, 0.01, 30, 1),
                "bias": clean(100 - NAMES.read(self.data)["bias"] * 100, 1, 99, 1), "tc": clean(more.get("tc"), 0, 30), "abs": clean(more.get("abs"), 0, 30), "abs_on": m["absOn"],
                "damage": clean(max(w["aero"], w["engine"]) * 100, 0, 100)}

    def weather(self):
        w = WHEELS.read(self.data)
        return filled(air=clean(w["air"], -30, 60), track=clean(w["ground"], -30, 90), rain_percent=percent(w["rain"]))

    def cars(self):
        table, out = TABLE.read(self.data), []
        for i in range(self.head["count"]):
            c = self._car(i)
            if not c["active"]:
                continue
            x, _, z = c["at"]
            here, spot = math.isfinite(x) and math.isfinite(z) and bool(x or z), self._spot(c["distance"])
            name, kind = (Layout("name@0s64").read(self.data, at + i * NAME)["name"] or None for at in (CAR_NAMES, CLASS_NAMES))
            best = [clean(table[f"best{n}"][i], 1, 3599, 3) for n in (1, 2, 3)]
            out.append({"id": i, "me": i == self.head["me"], "driver": c["driver"] or None, "car": name, "class": kind, "position": clean(c["place"], 1, 200), "lap": clean(c["done"] + 1, 1, 9999),
                        "spot": spot, "progress": c["done"] + (spot or 0), "x": round(x, 2) if here else None, "z": round(z, 2) if here else None, "pit": table["pit"][i] != 0,
                        "out": table["state"][i] > 3, "last": clean(table["last"][i], 1, 3599, 3), "best": clean(table["best"][i], 1, 3599, 3), "best_sectors": best if None not in best else []})
        return out

    def raw(self):
        return {"state": self.head, "car": self.main, "wheels": WHEELS.read(self.data), "more": MORE.read(self.data) if self.new else {}}

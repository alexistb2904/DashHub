"""Le Mans Ultimate, from the shared memory it writes itself: the header is in its Support\\SharedMemoryInterface folder. Its temperatures are in kelvins, whatever the header says of the brakes."""
import math
import re

from . import shm
from .layout import Layout
from .model import PSI_KPA, Game, clean, filled, gear_name, pair, percent

MAPPING = "LMU_Data"
SCORING, INFO_SIZE, CARS_AT, CAR_SIZE = 1632, 548, 560, 584
TELEMETRY, ROW_SIZE, MAX_CARS = 128464, 1888, 104
INFO = Layout("track@0s64 session@64i now@68d end@76d laps@84i length@88d count@104i phase@108B yellow@109b sectorFlag@110B3 realtime@115? player@116s32 rain@220d air@228d ground@236d "
              "wetness@332d grip@349B")
CAR = Layout("id@0i driver@4s32 vehicle@36s64 done@100h sector@102b distance@104d best1@128d best@144d last1@152d last2@160d last@168d now1@176d now2@184d pits@192h penalties@194h "
             "me@196? control@197b pit@198? place@199B class@200s32 behindNext@232d lapsBehind@240i x@264d z@280d into@464d estimate@472d flag@504B lap1@528f lap2@532f")
ROW = Layout("id@0i clock@12d lap@20i start@24d x@160d z@176d velocity@184d3 force@208d3 gear@352i rpm@356d water@364d oil@372d gas@388d brake@396d steer@404d clutch@412d fuel@524d top@532d "
             "dents@544B8 limiter@604B capacity@608d compound@620s18 rearBias@664d boost@672d delta@696d charge@704d invalid@745? absOn@746? tcOn@747? wiper@749B tc@750B tcMax@751B "
             "tcCut@754B tcCutMax@755B abs@756B absMax@757B map@758B mapMax@759B energy@776f model@796s30")
PLACE = Layout("x@160d z@176d")
WHEELS_AT, WHEEL_SIZE = 848, 260
WHEEL = Layout("brake@24d pressure@120d tread@128d3 wear@152d flat@177? carcass@204d")
KELVIN = 273.15
GRIP = ("green", "low", "medium", "high", "saturated")
COLORS = {"hypercar": "#d8232a", "lmp2": "#2c62c9", "lmp2_elms": "#2c62c9", "lmp3": "#8b3fb0", "gte": "#e07b1a", "gt3": "#1f9d55"}
COUNTDOWN, FULL_YELLOW, STOPPED, OVER, PAUSED = 4, 6, 7, 8, 9
REPLAY = 3


class LeMans(Game):
    id, title = "lmu", "Le Mans Ultimate"
    # Left-handed world, as the header says: x and z drawn as they are would mirror the track
    turn = -1
    exes = ("le mans ultimate.exe",)
    tick = key = None
    info, field, row, rows = {}, [], None, {}

    def read(self):
        with shm.view(MAPPING) as view:
            head = view and view(SCORING, INFO_SIZE)
            info = INFO.read(head) if head else {}
            if not info or not info["track"] or not 0 < info["count"] <= MAX_CARS:
                self.tick = None
                return False
            board = view(SCORING + CARS_AT, info["count"] * CAR_SIZE)
            counts = view(TELEMETRY, 3)
            active, mine, has = counts or (0, 0, 0)
            table = view(TELEMETRY + 4, min(active, MAX_CARS) * ROW_SIZE) if active else b""
            if None in (board, counts, table):
                # Shorter than the layout of the released game
                self.tick = None
                return False
        # The scoring page moves five times a second only, and a full grid takes a while to read
        if info != self.info:
            self.info, self.field = info, [CAR.read(board, i * CAR_SIZE) for i in range(info["count"])]
        self.table = table
        self.rows = {int.from_bytes(table[at:at + 4], "little", signed=True): at for at in range(0, len(table), ROW_SIZE)}
        self.me = next((c for c in self.field if c["me"]), None)
        at = self.rows.get(self.me["id"]) if self.me else mine * ROW_SIZE if has and mine < active else None
        self.at, self.row = at, ROW.read(table, at) if at is not None else None
        key = info["track"], info["session"], self.row and (self.row["model"], self.me and self.me["vehicle"])
        if key != self.key:
            self.key = key
            self.reset()
        self.mode = "pause" if info["phase"] == PAUSED else "replay" if self.me and self.me["control"] == REPLAY else "drive" if info["realtime"] and self.row and self.me else "watch"
        tick, self.tick = self.tick, (info["now"], self.row and self.row["clock"])
        return tick not in (None, self.tick)

    def close(self):
        self.tick = self.key = self.pid = None

    def _ahead(self):
        """Seconds since the scoring page was written: it only moves five times a second, the telemetry far more."""
        late = self.row["clock"] - self.info["now"]
        return late if 0 < late < 0.5 else 0

    def _spot(self, distance, speed=0):
        length = self.info["length"]
        if not length > 0 or not math.isfinite(distance):
            return None
        return round((distance + speed * self._ahead()) / length % 1, 5) if speed else clean(distance / length, 0, 1, 5)

    def _splits(self):
        me = self.me
        first, both = clean(me["now1"], 1, 3599, 3), clean(me["now2"], 1, 3599, 3)
        # The game counts its sectors 1, 2, 0
        if me["sector"] == 1 or not first:
            return []
        return [first, round(both - first, 3)] if me["sector"] == 0 and both and both > first else [first]

    def sample(self):
        r, me = self.row, self.me
        if not r or not me:
            return {}
        speed, (x, z) = math.hypot(*r["velocity"]), pair(r["x"], r["z"])
        speed = speed if math.isfinite(speed) else 0
        return {"gear": gear_name(r["gear"]), "speed": clean(speed * 3.6, 0, 1000, 1), "rpm": clean(r["rpm"], 0, 50000), "throttle": percent(r["gas"]), "brake": percent(r["brake"]),
                "clutch": percent(r["clutch"]), "steer": percent(r["steer"]), "boost": clean(r["boost"] / 100000, 0.01, 10, 2), "time": clean(r["clock"] - r["start"], 0, 3599, 3) if r["start"] >= 0 else None,
                "lap": clean(r["lap"] + 1, 1, 9999), "spot": self._spot(me["distance"], speed), "last": clean(me["last"], 1, 3599, 3), "fuel": clean(r["fuel"], 0, 2000, 3), "energy": self._energy(),
                "pit": me["pit"], "valid": not r["invalid"], "x": x, "z": z, "splits": self._splits(),
                "game_delta": clean(r["delta"], -99, 99, 2) or None, "g": [clean(v / 9.80665, -50, 50, 2) for v in (r["force"][0], -r["force"][2], r["force"][1])]}

    def _energy(self):
        """Percent of the virtual energy that is left, for the classes that race with it."""
        return clean(self.row["energy"] * 100, 0.01, 100, 3) if self.row else None

    def _flag(self):
        i = self.info
        if i["phase"] in (FULL_YELLOW, STOPPED, OVER):
            return {FULL_YELLOW: "sc", STOPPED: "red", OVER: "checkered"}[i["phase"]]
        return "yellow" if 1 in i["sectorFlag"] else "blue" if self.me and self.me["flag"] == 6 else None

    def race(self):
        i, me, r = self.info, self.me or {}, self.row
        kind = i["session"]
        total = i["laps"] if 1 < i["laps"] < 2000 else None
        behind = next((c for c in self.field if me and c["place"] == me["place"] + 1), None)
        # Before the first line the penalty of a lap down is not a time
        near = [c and clean(c["behindNext"], 0.001, 600, 1) if c and not c["lapsBehind"] else None for c in (me, behind)]
        model = r and r["model"]
        return {"car": model or me.get("vehicle") or None, "car_id": model or me.get("vehicle") or None, "car_class": me.get("class") or None, "track": i["track"], "track_id": i["track"],
                "length": clean(i["length"], 100, 100000), "driver": me.get("driver") or i["player"] or None, "session": "race" if kind >= 10 else "qualifying" if 5 <= kind <= 8 else "practice",
                "position": clean(me.get("place"), 1, 200), "cars": i["count"], "lap": clean(r["lap"] + 1, 1, 9999) if r else None, "laps": total,
                "time_left": clean(i["end"] - i["now"], 0, 90000) if not total and i["end"] > 0 else None, "last": clean(me.get("last"), 1, 3599, 3), "best": clean(me.get("best"), 1, 3599, 3),
                "gap": near[0] if me.get("place", 1) > 1 else None, "gap_behind": near[1], "flag": self._flag(), "pit": "limiter" if r and r["limiter"] else "lane" if me.get("pit") else None,
                "pits": clean(me.get("pits"), 0, 999), "penalties": clean(me.get("penalties"), 0, 99), "sectors": 3, "pace": clean(me.get("estimate"), 1, 3599, 3)}

    def tyres(self):
        if not self.row:
            return {}
        wheels = []
        for i, side in enumerate("LRLR"):
            w = WHEEL.read(self.table, self.at + WHEELS_AT + i * WHEEL_SIZE)
            left, middle, right = (clean(t - KELVIN, 1, 500) for t in w["tread"])
            inner, outer = (right, left) if side == "L" else (left, right)
            wheels.append({"temp": clean(w["carcass"] - KELVIN, 1, 500), "inner": inner, "middle": middle, "outer": outer, "pressure": clean(w["pressure"] * PSI_KPA, 1, 100, 1),
                           "wear": clean(100 - w["wear"] * 100, 0, 100), "brake": clean(w["brake"] - KELVIN, 5, 2000)})
        return {"compound": self.row["compound"] or None, "wheels": wheels}

    def fuel(self):
        r = self.row
        return {"level": clean(r["fuel"], 0, 2000, 3), "unit": "L", "capacity": clean(r["capacity"], 1, 2000, 1), "battery": clean(r["charge"] * 100, 0.1, 100), "energy": self._energy()} if r else {}

    def car(self):
        r = self.row
        if not r:
            return {}
        # A car without the setting has no highest value for it
        levels = {k: clean(r[name], 0, 30) if r[name + "Max"] else None for k, name in (("tc", "tc"), ("tc_cut", "tcCut"), ("abs", "abs"), ("map", "map"))}
        return {**levels, "max_rpm": clean(r["top"], 500, 50000), "water": clean(r["water"], 1, 200), "oil": clean(r["oil"], 1, 250), "bias": clean(100 - r["rearBias"] * 100, 1, 99, 1),
                "tc_on": r["tcOn"], "abs_on": r["absOn"], "wiper": clean(r["wiper"], 0, 5), "damage": round(sum(min(d, 2) for d in r["dents"]) / 16 * 100)}

    def weather(self):
        i = self.info
        return filled(air=clean(i["air"], -30, 60), track=clean(i["ground"], -30, 90), rain_percent=percent(i["rain"]), grip_level=GRIP[i["grip"]] if i["grip"] < len(GRIP) else None)

    def cars(self):
        out, me = [], self.me
        for c in self.field:
            at = self.rows.get(c["id"])
            spot, number = self._spot(c["distance"]), re.search(r"#(\w{1,4})\b", c["vehicle"])
            x, z = PLACE.read(self.table, at).values() if at is not None else (c["x"], c["z"])
            here = math.isfinite(x) and math.isfinite(z) and bool(x or z)
            gap = None
            if me and c is not me and me["estimate"] > 1 and c["estimate"] > 1 and me["into"] > 0 and c["into"] > 0:
                gap = clean((c["into"] - me["into"] + me["estimate"] / 2) % me["estimate"] - me["estimate"] / 2, -999, 999, 1)
            out.append({"id": c["id"], "me": c is me, "number": number and number[1], "driver": c["driver"] or None, "car": c["vehicle"] or None, "class": c["class"] or None,
                        "color": COLORS.get(c["class"].lower()), "position": clean(c["place"], 1, 200), "lap": clean(c["done"] + 1, 1, 9999), "spot": spot, "progress": c["done"] + (spot or 0),
                        "x": round(x, 2) if here else None, "z": round(z, 2) if here else None, "pit": c["pit"], "gap": gap, "last": clean(c["last"], 1, 3599, 3), "best": clean(c["best"], 1, 3599, 3),
                        "best_sectors": self._best(c)})
        return out

    @staticmethod
    def _best(c):
        """The sectors of the car's best lap, with its best first sector of all: the game does not keep the best of the two others."""
        first, both, whole, top = (clean(c[k], 1, 3599, 3) for k in ("lap1", "lap2", "best", "best1"))
        return [min(first, top or first), round(both - first, 3), round(whole - both, 3)] if first and both and whole and first < both < whole else []

    def raw(self):
        out = {"session": {k: v for k, v in self.info.items() if k != "player"}, "scoring": {k: v for k, v in (self.me or {}).items() if k != "driver"}}
        if self.row:
            out.update(telemetry=self.row, wheels=[WHEEL.read(self.table, self.at + WHEELS_AT + i * WHEEL_SIZE) for i in range(4)])
        return out

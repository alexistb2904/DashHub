"""Assetto Corsa, Assetto Corsa Competizione and Assetto Corsa Rally share the same three pages. Offsets from Kunos' "ACC Shared Memory" 1.8.12,
the start of the pages being the one of Assetto Corsa, and from what the running Rally shows (its temperatures are in kelvins)."""
import json
import math
import re
import time

from . import acc, shm, track
from .layout import Layout
from .model import Game, clean, filled, gear_name, lap_time, pair, percent, process

PHYSICS, GRAPHICS, STATIC = (r"Local\acpmf_" + page for page in ("physics", "graphics", "static"))
MAPPING = GRAPHICS
REPLAY, LIVE, PAUSE = 1, 2, 3
MOVE = Layout("tick@0i gas@4f brake@8f fuel@12f gear@16i rpm@20i steer@24f speed@28f g@44f3 limiter@248i boost@276f drs@340i2 clutch@364f contact@420f3")
CAR = Layout("pressure@88f4 wear@120f4 core@152f4 damage@224f5 out@244i air@288f road@292f brake@348f4 inner@368f4 middle@384f4 outer@400f4 bias@564f top@588i "
             "tcOn@672i absOn@676i suspension@680f4 water@712f brakePressure@716f4 pads@740f4 discs@756f4 ignition@772i engine@780i")
MORE = Layout("slip@56f4 load@72f4 angular@104f4 dirty@136f4 camber@168f4 travel@184f4 heading@208f pitch@212f roll@216f height@220f ride@268f2 density@284f spin@296f3 "
              "force@308f meter@312f ersRecovery@320i ersPower@324i ersCharging@332i kersKJ@336f contactPoint@420f12 localVelocity@568f3")
PAGE = 800
# Competizione puts every car on track after the spot, so what follows is further in the page
TIMING = Layout("status@4i kind@8i done@132i position@136i now@140i last@144i best@148i left@152f distance@156f inPit@160i sector@164i split@168i laps@172i compound@176u33 "
                "replay@244f spot@248f")
AC = Layout("x@252f y@256f z@260f flag@268i lane@276i grip@280f wind@288f windFrom@292f")
ACC = Layout("cars@252i me@1216i flag@1224i penalty@1228i lane@1236i grip@1240f wind@1248f windFrom@1252f tc@1268i tcCut@1272i map@1276i abs@1280i perLap@1284f rainLights@1288i "
             "lights@1296i wiper@1304i stintTotal@1308i stintLeft@1312i used@1324f delta@1360i estimated@1396i behind@1400i valid@1408i lapsLeft@1412f grip_@1416u33 missing@1484i "
             "clock@1488f yellow@1500i yellows@1504i3 white@1516i green@1520i checkered@1524i red@1528i setFuel@1536f setPressures@1540f4 rain@1560i rain10@1564i rain30@1568i "
             "tyreSet@1572i ahead@1580i after@1584i")
PLACES, IDS, CARS = Layout("at@256f180"), Layout("ids@976i60"), 60
GRAPHICS_SIZE = 1588
# The Rally leaves the numbers of its clock at 0, only the text runs
CLOCK, CLOCK_TEXT = Layout("clock@12u15"), re.compile(r"(\d+):(\d\d)[.:](\d{3})")
# The clock of a stage stands still for this long, and the car rolls on for this many metres: that was the finish
STOPPED_SECONDS, STOPPED_METRES, SHORTEST_STAGE = 2.0, 20, 1000
SHEET = Layout("version@0u15 cars@64i car@68u33 track@134u33 first@200u33 last@266u33 nick@332u33 sectors@400i maxRpm@412i maxFuel@416f maxTurbo@452f drs@496i ers@500i kers@504i "
               "length@520f layout@524u33 extra@600i skin@604u33 pitStart@676i pitEnd@680i online@684i dry@688u33 wet@754u33")
FLAGS = {1: "blue", 2: "yellow", 3: "black", 4: "white", 5: "checkered", 6: "penalty", 7: "green", 8: "orange"}
SESSIONS = {0: "practice", 1: "qualifying", 2: "race", 3: "hotlap", 4: "time_attack", 5: "drift", 6: "drag", 7: "hotlap", 8: "hotlap"}
EXES = {"acs.exe": "ac", "acs_x86.exe": "ac", "acc.exe": "acc", "ac2-win64-shipping.exe": "acc", "acr.exe": "acr", "acr-win64-shipping.exe": "acr"}
TITLES = {"ac": "Assetto Corsa", "acc": "Assetto Corsa Competizione", "acr": "Assetto Corsa Rally"}
RAIN = ("none", "drizzle", "light", "medium", "heavy", "storm")
CAPITALS = {"amg", "bmw", "gt", "gtr", "gto", "gts", "ktm", "lms", "nsx", "rs", "rc", "gp", "wrc", "tcr"}
KELVIN = 273.15
# Written by ac_app/DashHub.lua, which sees every car: the game's own pages only have ours
APP, APP_VERSION, SLOTS, NAME = r"Local\dashhub_ac", 1, 256, 48
APP_HEAD = Layout("version@0i tick@4i count@8i")
APP_CARS = Layout("active@16i256 position@1040i256 lap@2064i256 last@3088i256 best@4112i256 pit@5136i256 x@6160f256 z@7184f256 spot@8208f256")
APP_NAMES, APP_MODELS, APP_SIZE = 9232, 21520, 33808
MAX_JSON = 1 << 20


def inside(folder, *parts):
    """A file of the game named after what the game says, never outside of its folder."""
    path = folder.joinpath(*(p for p in parts if p))
    return path if all(p not in (".", "..") and not set(p) & set('\\/:*?"<>|') for p in parts if p) and path.is_file() else None


def sheet(path):
    """A ui_*.json of Assetto Corsa: often with real line breaks inside its texts, and not always UTF-8."""
    try:
        if not path or path.stat().st_size > MAX_JSON:
            return {}
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", "replace")
        data = json.loads(text, strict=False)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def word(page, at):
    """A name cut in the middle of a letter loses that letter."""
    return "".join(c for c in page[at:at + NAME].split(b"\0")[0].decode("utf-8", "ignore") if c.isprintable()).strip() or None


def named(data, key="name"):
    value = data.get(key)
    return value.strip()[:60] if isinstance(value, str) and value.strip() else None


def readable(name):
    return " ".join(w.upper() if w.lower() in CAPITALS or any(c.isdigit() for c in w) else w.capitalize() for w in name.removeprefix("ks_").replace("_", " ").split())[:60]


class Assetto(Game):
    id, title = "ac", TITLES["ac"]
    turn = 1
    tick = page = graphics = info = folder = exe = None

    def __init__(self):
        super().__init__()
        self.net = self.shared = None

    def reset(self):
        super().reset()
        self.names, self.splits, self.sector, self.drawn, self.corners = {}, [], None, None, []
        self.finish = self.mark = None

    def close(self):
        if self.net:
            self.net.close()
            self.net = None
        self.exe = self.tick = self.info = None

    def read(self):
        """True when the game moved since the last call."""
        with shm.view(GRAPHICS) as graphics:
            head = graphics and graphics(0, 8)
            status = int.from_bytes(head[4:8], "little") if head else 0
            timing = graphics(0, GRAPHICS_SIZE) if head else None
        with shm.view(PHYSICS) as physics:
            page = physics and physics(0, PAGE)
        # The Rally never writes its status
        if not page or not timing or status > PAUSE or not self._static() or not status and self.id != "acr":
            self.tick = None
            return False
        self.page, self.graphics = page, timing
        if self.id == "ac":
            self._share()
        self.mode = {REPLAY: "replay", PAUSE: "pause"}.get(status, "drive")
        tick, self.tick = self.tick, (self.page[:4], self.graphics[:4])
        # Its physics page counts on while it is paused, with everything at zero. In kelvins the air never is
        if self.id == "acr" and not any(self.page[288:292]):
            self.mode = "pause"
            return False
        return tick not in (None, self.tick)

    def _share(self):
        with shm.view(APP) as view:
            page = view and view(0, APP_SIZE)
            after = page and view(0, APP_HEAD.size)
        head = APP_HEAD.read(page) if after else None
        if not head or head["version"] != APP_VERSION:
            self.shared = None
        elif head["tick"] % 2 == 0 and after == page[:APP_HEAD.size]:
            self.shared = page
        # Caught while it was being written: the one before is still good

    def _static(self):
        with shm.view(STATIC) as page:
            data = page and page(0, 820)
        if not data:
            return False
        key = data[:400] + data[520:604]
        if not self.info or key != self.info[0]:
            info = SHEET.read(data)
            if not info["car"]:
                # The Rally empties the page in its menus
                return False
            # Without the program's name: the Rally gives no version, and only Competizione names its dry tyres here
            self.id = EXES.get(self.exe) or ("acr" if not info["version"] else "acc" if info["dry"] else "ac")
            self.title, self.info = TITLES[self.id], (key, info)
            self.reset()
        return True

    @property
    def sheet(self):
        return self.info[1]

    def prepare(self):
        """Runs in a thread each time the car or the track changes: finds the program and reads the names from its files."""
        if not self.exe:
            self.exe, self.folder, self.pid = process(EXES)
            self.id = EXES.get(self.exe) or self.id
            self.title = TITLES[self.id]
        info, names = self.sheet, {}
        if self.id == "ac" and self.folder:
            content = self.folder / "content"
            car = sheet(inside(content, "cars", info["car"], "ui", "ui_car.json"))
            place = sheet(inside(content, "tracks", info["track"], "ui", info["layout"], "ui_track.json"))
            tags = [t for t in car.get("tags") or [] if isinstance(t, str) and t[:1] == "#"] if isinstance(car.get("tags"), list) else []
            names = filled(car=named(car), car_class=(tags[0][1:40] if tags else named(car, "class")), track=named(place))
            line = inside(content, "tracks", info["track"], info["layout"], "ai", "fast_lane.ai")
            self.drawn = track.ai_file(line) if line else None
            corners = inside(content, "tracks", info["track"], info["layout"], "data", "sections.ini")
            self.corners = track.corners(corners) if corners else []
        elif self.id == "acc":
            names = acc.names(info["car"], info["track"])
            if self.net is None:
                self.net = acc.connect()
        self.names = names

    def outline(self):
        return self.drawn

    def _heat(self, value, low=1, high=2000):
        if self.id == "acr" and value > 200:
            value -= KELVIN
        return clean(value, low, high)

    def sample(self):
        m, t = MOVE.read(self.page), TIMING.read(self.graphics)
        modern = self.id != "ac"
        spot = clean(t["spot"], 0, 1, 5)
        out = {"gear": gear_name(m["gear"], 0), "speed": clean(abs(m["speed"]), 0, 1000), "rpm": clean(m["rpm"], 0, 50000), "throttle": percent(m["gas"]),
               "brake": percent(m["brake"]), "clutch": percent(1 - m["clutch"]), "steer": percent(m["steer"]), "boost": clean(m["boost"], 0.01, 10, 2),
               "time": clean(t["now"] / 1000, 0, 3599, 3), "lap": clean(t["done"] + 1, 1, 9999), "spot": spot, "last": lap_time(t["last"]),
               "fuel": clean(m["fuel"], 0, 2000, 3), "g": [clean(v, -50, 50, 2) for v in (m["g"][0], m["g"][2], m["g"][1])], "sector": t["sector"]}
        if modern:
            a = ACC.read(self.graphics)
            out["pit"], out["valid"] = a["lane"] == 1 or t["inPit"] == 1, a["valid"] == 1 if self.id == "acc" else None
            if self.id == "acr":
                # The Rally has no list of cars: the wheel that touches the road is where the car is
                out["x"], out["z"], out["valid"] = m["contact"][0], m["contact"][2], None
                self._stage(t["distance"], out)
            else:
                out["x"], out["z"] = self._place(a)
                delta = clean(abs(a["delta"]) / 1000, 0, 99, 2)
                out["game_delta"] = delta and (delta if a["behind"] else -delta)
        else:
            a = AC.read(self.graphics)
            out["x"], out["z"], out["pit"] = a["x"], a["z"], a["lane"] == 1 or t["inPit"] == 1
        if out["x"] is not None and not (math.isfinite(out["x"]) and math.isfinite(out["z"]) and (out["x"] or out["z"])):
            out["x"] = out["z"] = None
        out["splits"] = self._splits(t)
        return out

    def _stage(self, distance, out):
        """The length the game gives goes past the finish, and is the one of another stage at times. The finish is where the clock stops while the car rolls on."""
        found, now, length = CLOCK_TEXT.fullmatch(CLOCK.read(self.graphics)["clock"]), time.monotonic(), self.sheet["length"]
        clock = out["time"] = clean(int(found[1]) * 60 + int(found[2]) + int(found[3]) / 1000, 0, 3599, 3) if found else None
        if not self.mark or clock != self.mark[0]:
            # The first look does not say whether the clock was running
            self.mark = clock, distance, now, self.mark is not None
        elif self.finish is None and clock and self.mark[3] and now - self.mark[2] > STOPPED_SECONDS and distance - self.mark[1] >= STOPPED_METRES and self.mark[1] > SHORTEST_STAGE and length > 0:
            self.finish = self.mark[1]
            out["finish"] = round(self.finish / length, 5)
        if (self.finish or length) > 0:
            out["spot"] = clean(min(distance / (self.finish or length), 1), 0, 1, 5)

    def _place(self, a):
        count = clean(a["cars"], 0, CARS) or 0
        ids = IDS.read(self.graphics)["ids"][:count]
        if a["me"] not in ids:
            return None, None
        i = ids.index(a["me"]) * 3
        at = PLACES.read(self.graphics)["at"]
        return at[i], at[i + 2]

    def _splits(self, t):
        """The sectors done in this lap. Competizione counts from the start of the lap, Assetto Corsa from the start of the sector."""
        if t["sector"] != self.sector:
            moved = self.sector is not None and t["sector"] == self.sector + 1
            self.sector = t["sector"]
            if t["sector"] == 0:
                self.splits = []
            elif moved and len(self.splits) == t["sector"] - 1 and t["split"] > 0:
                value = t["split"] / 1000 - (sum(self.splits) if self.id != "ac" else 0)
                self.splits = [*self.splits, round(value, 3)] if value > 1 else []
            else:
                self.splits = []
        return self.splits

    def race(self):
        t, info = TIMING.read(self.graphics), self.sheet
        modern = self.id != "ac"
        a = (ACC if modern else AC).read(self.graphics)
        m = MOVE.read(self.page)
        flag = FLAGS.get(a["flag"])
        if modern:
            flag = "red" if a["red"] == 1 else "checkered" if a["checkered"] == 1 else flag or ("yellow" if a["yellow"] == 1 else None)
        name = " ".join(filter(None, (info["first"], info["last"]))) or info["nick"] or None
        kind = SESSIONS.get(t["kind"]) if self.id != "acr" else "stage"
        total = t["laps"] if not modern and 1 < t["laps"] < 2000 else None
        place = clean(t["position"], 1, 200) if self.id != "acr" else None
        out = {"car": self.names.get("car") or readable(info["car"]), "car_id": info["car"], "car_class": self.names.get("car_class"),
               "track": self.names.get("track") or readable(info["track"]), "track_id": info["track"], "layout": info["layout"] or self.names.get("layout"),
               "length": clean(self.finish or info["length"], 100, 100000) or self.names.get("length"), "driver": name, "session": kind,
               "position": place, "cars": clean(a["cars"] if modern else APP_HEAD.read(self.shared)["count"] if self.shared else info["cars"], 1, SLOTS) if self.id != "acr" else None,
               "lap": clean(t["done"] + 1, 1, 9999), "laps": total, "last": lap_time(t["last"]), "best": lap_time(t["best"]), "flag": flag,
               "time_left": clean(t["left"] / 1000, 0, 90000) if not total and kind != "stage" else None,
               "pit": "limiter" if m["limiter"] == 1 else "lane" if a["lane"] == 1 else None, "sectors": clean(info["sectors"], 1, 20)}
        if self.id == "acc":
            out["gap"] = clean(a["ahead"] / 1000, 0.001, 600, 1) if t["position"] > 1 else None
            out["gap_behind"] = clean(a["after"] / 1000, 0.001, 600, 1)
            out["pits_to_do"] = clean(a["missing"], 0, 20)
            out["driver_time_left"] = clean(a["stintLeft"] / 1000, 0, 90000)
            if a["yellow"] == 1 or any(v == 1 for v in a["yellows"]):
                out["yellow_sectors"] = [i + 1 for i, v in enumerate(a["yellows"]) if v == 1]
        if not modern:
            out["extra_laps"] = clean(info["extra"], 0, 1)
        if not modern and info["drs"] == 1 and any(m["drs"]):
            out.update(aid="drs", aid_on=m["drs"][1] == 1)
        return out

    def tyres(self):
        c, t = CAR.read(self.page), TIMING.read(self.graphics)
        kind = {"dry_compound": "dry", "wet_compound": "wet"}.get(t["compound"], t["compound"]) or None
        layers = self.id == "ac" and any(c["middle"])
        wheels = []
        for i in range(4):
            wheel = {"temp": self._heat(c["core"][i]), "pressure": clean(c["pressure"][i], 1, 100, 1), "brake": self._heat(c["brake"][i], 5)}
            if layers:
                wheel.update((k, clean(c[k][i], 1, 500)) for k in ("inner", "middle", "outer"))
            if self.id == "ac":
                wheel["wear"] = clean(100 - c["wear"][i], 0, 100)
            wheels.append(wheel)
        # Known for Competizione's own tyres only, the other games have a different window for each car
        window = {"cold": 70, "hot": 100, "low": 26.0, "high": 27.3} if self.id == "acc" and kind == "dry" else {"cold": 25, "hot": 65} if self.id == "acc" and kind == "wet" else {}
        return {"compound": kind, "wheels": wheels, **window}

    def fuel(self):
        out = {"level": clean(MOVE.read(self.page)["fuel"], 0, 2000, 3), "unit": "L", "capacity": clean(self.sheet["maxFuel"], 1, 2000, 1)}
        if self.id == "acc":
            out["per_lap"] = clean(ACC.read(self.graphics)["perLap"], 0.01, 500, 2)
        return out

    def car(self):
        c, info = CAR.read(self.page), self.sheet
        out = {"max_rpm": clean(info["maxRpm"], 500, 50000), "max_boost": clean(info["maxTurbo"], 0.05, 10, 2)}
        if self.id != "ac":
            out["max_rpm"] = clean(c["top"], 500, 50000) or out["max_rpm"]
            out["water"] = self._heat(c["water"], 1, 200)
        if self.id == "acr":
            return out
        # Front, rear, left, right and centre, from 0 to 100 or more after a big hit
        hits = [min(v, 100) for v in (clean(d, 0, 1e5) or 0 for d in c["damage"])]
        out["damage"] = max(hits)
        if self.id == "acc":
            a = ACC.read(self.graphics)
            bias = acc.bias(info["car"], c["bias"])
            out.update(tc=clean(a["tc"], 0, 30), tc_cut=clean(a["tcCut"], 0, 30), abs=clean(a["abs"], 0, 30), map=clean(a["map"] + 1, 1, 30), bias=bias,
                       tc_on=c["tcOn"] == 1, abs_on=c["absOn"] == 1, lights=clean(a["lights"], 0, 5), wiper=clean(a["wiper"], 0, 5), tyre_set=clean(a["tyreSet"], 1, 60))
        else:
            out["bias"] = clean(c["bias"] * 100, 1, 99, 1)
        return out

    def weather(self):
        c, a = CAR.read(self.page), (ACC if self.id != "ac" else AC).read(self.graphics)
        out = {"air": self._heat(c["air"], -30, 60), "track": self._heat(c["road"], -30, 90), "wind": clean(a["wind"], 0, 300)}
        if self.id == "ac":
            out["grip"] = clean(a["grip"] * 100, 1, 110)
        elif self.id == "acc":
            out.update((k, RAIN[a[at]] if 0 <= a[at] < len(RAIN) else None) for k, at in (("rain", "rain"), ("rain_10", "rain10"), ("rain_30", "rain30")))
            out["grip_level"] = a["grip_"].lower() or None
        return out

    def _shared_cars(self):
        c, out = APP_CARS.read(self.shared), []
        for i in range(SLOTS):
            if c["active"][i] != 1:
                continue
            x, z = pair(c["x"][i], c["z"][i])
            spot, done = clean(c["spot"][i], 0, 1, 5), max(c["lap"][i], 0)
            out.append({"id": i, "me": i == 0, "x": x, "z": z, "spot": spot, "lap": done + 1, "progress": done + (spot or 0), "position": clean(c["position"][i], 1, SLOTS), "pit": c["pit"][i] == 1,
                        "last": lap_time(c["last"][i]), "best": lap_time(c["best"][i]), "driver": word(self.shared, APP_NAMES + i * NAME), "car": word(self.shared, APP_MODELS + i * NAME)})
        return out

    def cars(self):
        if self.id == "ac" and self.shared:
            return self._shared_cars()
        if self.id != "acc":
            return []
        a = ACC.read(self.graphics)
        count = clean(a["cars"], 0, CARS) or 0
        ids, at = IDS.read(self.graphics)["ids"][:count], PLACES.read(self.graphics)["at"]
        known = self.net.cars if self.net else {}
        out = []
        for i, one in enumerate(ids):
            x, z = at[i * 3], at[i * 3 + 2]
            here = math.isfinite(x) and math.isfinite(z) and bool(x or z)
            out.append({"id": one, "me": one == a["me"], "x": x if here else None, "z": z if here else None, **known.get(one, {})})
        return out

    def poll(self, now):
        if self.net and self.id == "acc":
            self.net.poll(now)

    def raw(self):
        out = {"physics": {**MOVE.read(self.page), **CAR.read(self.page), **MORE.read(self.page)}, "timing": TIMING.read(self.graphics),
               "graphics": (ACC if self.id != "ac" else AC).read(self.graphics), "static": {k: v for k, v in self.sheet.items() if k not in ("first", "last", "nick")}}
        return out

    @property
    def stage(self):
        return self.id == "acr"

    @property
    def hint(self):
        """Why the other cars have no name and no place."""
        if self.id == "ac":
            return None if self.shared else "ac_app"
        return self.net.problem if self.net and self.id == "acc" else None

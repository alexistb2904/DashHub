"""F1 23 to F1 25 with its 2026 season pack, over UDP. Layouts from EA's "Data Output from F1" documents, checked with their packet sizes."""
import math
import struct
import time

from .layout import Layout
from .model import LIGHTS, Game, clean, filled, gear_name, lap_time, pair, percent

HEADER = 29
MOTION, SESSION, LAP, EVENT, PARTICIPANTS, TELEMETRY, STATUS, DAMAGE, HISTORY, TELEMETRY_2 = 0, 1, 2, 3, 4, 6, 7, 10, 11, 16
CARS = {2023: 22, 2024: 22, 2025: 22, 2026: 24}
# Bytes of one car, and what follows the cars
STRIDE = {
    2023: {MOTION: (60, 0), LAP: (50, 2), TELEMETRY: (60, 3), STATUS: (55, 0), DAMAGE: (42, 0)},
    2024: {MOTION: (60, 0), LAP: (57, 2), TELEMETRY: (60, 3), STATUS: (55, 0), DAMAGE: (42, 0)},
    2025: {MOTION: (60, 0), LAP: (57, 2), TELEMETRY: (60, 3), STATUS: (55, 0), DAMAGE: (46, 0)},
    2026: {MOTION: (54, 0), LAP: (57, 2), TELEMETRY: (59, 3), STATUS: (59, 0), DAMAGE: (46, 0), TELEMETRY_2: (10, 0)},
}
PERSON = {2023: (58, 7, 48), 2024: (60, 7, 48), 2025: (57, 7, 32), 2026: (60, 10, 32)}
# The other packets are only read near their start
AT_LEAST = {SESSION: 154, EVENT: 33, HISTORY: 1460}
PLACE = Layout("x@0f y@4f z@8f forward@24h3 right@30h3")
FORCE, FORCE_2026 = Layout("g@36f3"), Layout("g@36h3")
LAP_2023 = Layout("last@0I now@4I s1@8H m1@10B s2@11H m2@13B ahead@14H leader@16H distance@18f place@30B number@31B pit@32B stops@33B sector@34B invalid@35B penalties@36B warnings@37B "
                  "status@42B result@43B")
LAP_2024 = Layout("last@0I now@4I s1@8H m1@10B s2@11H m2@13B ahead@14H aheadMinutes@16B leader@17H leaderMinutes@19B distance@20f place@32B number@33B pit@34B stops@35B sector@36B "
                  "invalid@37B penalties@38B warnings@39B status@44B result@45B")
PEDALS = Layout("speed@0H throttle@2f steer@6f brake@10f clutch@14B gear@15b rpm@16H drs@18B revs@19B")
HEAT = Layout("brake@22H4 surface@30B4 inner@34B4 engine@38H pressure@40f4")
HEAT_2026 = Layout("brake@22H4 surface@30B4 inner@34B4 engine@38B pressure@39f4")
STATE = Layout("tc@0B abs@1B mix@2B bias@3B limiter@4B fuel@5f capacity@9f margin@13f maxRpm@17H drsAllowed@22B compound@26B age@27B flag@28b battery@37f mode@41B")
HURT, HURT_2025 = Layout("wear@0f4 body@24B6"), Layout("wear@0f4 body@28B6")
MEETING = Layout("weather@0B track@1b air@2b laps@3B length@4H kind@6B place@7b formula@8B left@9H pitSpeed@13B paused@14B spectating@15B safety@124B")
PAST_LAP = struct.Struct("<IHBHBHBB")
OVERTAKE = struct.Struct("<4xBB")
WHEELS = (2, 3, 0, 1)
COMPOUNDS = {7: "inter", 8: "wet", 9: "dry", 10: "wet", 15: "wet", 16: "soft", 17: "medium", 18: "hard",
             19: "supersoft", 20: "soft", 21: "medium", 22: "hard"}
FLAGS = {1: "green", 2: "blue", 3: "yellow", 4: "red"}
SECTORS_AT, SECTORS = HEADER + 716, struct.Struct("<2f")
SAFETY_CAR = {1: "sc", 2: "vsc", 3: "formation"}
EVENTS = {b"RDFL": "red", b"CHQF": "checkered"}
EVENT_SECONDS = 15
ERS_JOULES = 4_000_000
WEATHER = ("clear", "light_cloud", "overcast", "light_rain", "heavy_rain", "storm")
FORMULAS = {0: "F1", 1: "F1 Classic", 2: "F2", 3: "F1", 8: "F1 World"}
TRACKS = ("Melbourne", "Paul Ricard", "Shanghai", "Sakhir (Bahrain)", "Barcelona", "Monaco", "Montreal", "Silverstone", "Hockenheim", "Hungaroring", "Spa", "Monza", "Singapore", "Suzuka",
          "Abu Dhabi", "Austin", "Interlagos", "Red Bull Ring", "Sochi", "Mexico City", "Baku", "Sakhir Short", "Silverstone Short", "Austin Short", "Suzuka Short", "Hanoi", "Zandvoort",
          "Imola", "Portimão", "Jeddah", "Miami", "Las Vegas", "Losail")
MORE_TRACKS = {39: "Silverstone Reverse", 40: "Red Bull Ring Reverse", 41: "Zandvoort Reverse", 42: "Madrid"}
TEAMS = {0: "Mercedes", 1: "Ferrari", 2: "Red Bull", 3: "Williams", 4: "Aston Martin", 5: "Alpine", 6: "Racing Bulls", 7: "Haas", 8: "McLaren", 9: "Sauber", 41: "F1 World car", 42: "My Team",
         104: "My Team", **dict(enumerate(("Mercedes", "Ferrari", "Red Bull", "Williams", "Aston Martin", "Alpine", "Racing Bulls", "Haas", "McLaren", "Audi", "Cadillac"), 476))}
TEAMS_2023 = {**TEAMS, 6: "AlphaTauri", 9: "Alfa Romeo"}
COLORS = {"Mercedes": "#27f4d2", "Ferrari": "#f0364a", "Red Bull": "#4f7dd1", "Williams": "#4aa3ff", "Aston Martin": "#2fa58a", "Alpine": "#ff87bc", "Racing Bulls": "#8da5ff", "AlphaTauri": "#8da5ff", "Alfa Romeo": "#e0574f", "Haas": "#c3c7c9",
          "McLaren": "#ff8a1f", "Sauber": "#52e252", "Audi": "#e0574f", "Cadillac": "#d9c27a"}


def session_kind(kind, version):
    if version == 2023 and kind >= 10:
        return "time_attack" if kind == 13 else "race"
    return "practice" if 1 <= kind <= 4 else "qualifying" if 5 <= kind <= 14 else "race" if 15 <= kind <= 17 else "time_attack" if kind == 18 else None


def split(ms, minutes):
    return clean(minutes * 60 + ms / 1000, 1, 600, 3)


class F1(Game):
    id, title = "f1", "F1"
    format = me = session = None

    def reset(self):
        super().reset()
        self.packets, self.shown, self.has_battery, self.turn = {}, (None, 0), False, None
        self.bests = {}

    def feed(self, data):
        if len(data) < HEADER:
            return False
        version = data[0] | data[1] << 8
        if version not in CARS:
            if 2018 <= version <= 2022:
                self.problem = "f1_format"
            return False
        kind, me = data[6], data[27]
        if kind in STRIDE[version]:
            size, tail = STRIDE[version][kind]
            if len(data) != HEADER + CARS[version] * size + tail:
                return False
        elif kind == PARTICIPANTS:
            if len(data) < HEADER + 1 + CARS[version] * PERSON[version][0]:
                return False
        elif len(data) < AT_LEAST.get(kind, 1 << 16):
            return False
        if me >= CARS[version]:
            return False
        self.problem = None
        if (version, data[7:15]) != (self.format, self.session):
            self.reset()
            self.format, self.session = version, data[7:15]
        self.me = me
        if kind == EVENT:
            if flag := EVENTS.get(data[HEADER:HEADER + 4]):
                self.shown = flag, time.monotonic() + EVENT_SECONDS
        elif kind == HISTORY:
            self._remember(data)
        else:
            self.packets[kind] = data
            if kind == SESSION:
                self.mode = "pause" if data[HEADER + 14] == 1 else "drive"
            elif kind == MOTION and self.turn is None:
                self._handed()
        return True

    def _remember(self, data):
        """Each car's laps come one car at a time: only its best ones are kept for the others."""
        car, count = data[HEADER], min(data[HEADER + 1], 100)
        if car >= CARS[self.format]:
            return
        if car == self.me:
            self.packets[HISTORY] = data

        def lap(number):
            return PAST_LAP.unpack_from(data, HEADER + 7 + (number - 1) * 14) if 0 < number <= count else (0,) * 8
        self.bests[car] = lap_time(lap(data[HEADER + 3])[0]), [split(*lap(data[HEADER + 4 + i])[1 + i * 2:3 + i * 2]) for i in range(3)]

    def _handed(self):
        """The game sends where the car points and where its right is, which tells if the map would come out mirrored."""
        at = self._row(MOTION, PLACE)
        cross = at["forward"][0] * at["right"][2] - at["forward"][2] * at["right"][0]
        if abs(cross) > 1e8:
            self.turn = 1 if cross > 0 else -1

    def _row(self, kind, layout, car=None):
        data = self.packets.get(kind)
        return layout.read(data, HEADER + (self.me if car is None else car) * STRIDE[self.format][kind][0]) if data else {}

    def _lap(self, car=None):
        return self._row(LAP, LAP_2023 if self.format == 2023 else LAP_2024, car)

    def _team(self, person):
        return (TEAMS_2023 if self.format == 2023 else TEAMS).get(person.get("team"))

    def _hurt(self):
        return self._row(DAMAGE, HURT_2025 if self.format >= 2025 else HURT)

    def _meeting(self):
        data = self.packets.get(SESSION)
        return MEETING.read(data, HEADER) if data else {}

    def _spot(self, distance):
        length = self._meeting().get("length")
        return clean(distance / length, 0, 1, 5) if length and math.isfinite(distance) else None

    def sample(self):
        p, lap, at, state = self._row(TELEMETRY, PEDALS), self._lap(), self._row(MOTION, PLACE), self._row(STATUS, STATE)
        out = {}
        if p:
            out.update(gear=gear_name(p["gear"]), speed=p["speed"], rpm=p["rpm"], lights=round(min(p["revs"], 100) * LIGHTS / 100), shift=p["revs"] >= 100, throttle=percent(p["throttle"]),
                       brake=percent(p["brake"]), clutch=clean(p["clutch"], 0, 100), steer=percent(p["steer"]))
        if lap:
            out.update(time=clean(lap["now"] / 1000, 0, 3599, 3), lap=lap["number"], spot=self._spot(lap["distance"]), last=lap_time(lap["last"]), valid=not lap["invalid"],
                       pit=lap["pit"] > 0 or lap["status"] == 0, sector=lap["sector"],
                       splits=[v for v in (split(lap["s1"], lap["m1"]), split(lap["s2"], lap["m2"])) if v][:lap["sector"]])
        if at:
            force = self._row(MOTION, FORCE_2026 if self.format == 2026 else FORCE)["g"]
            scale = 1000 if self.format == 2026 else 1
            out["x"], out["z"] = pair(at["x"], at["z"])
            out.update(g=[clean(v / scale, -50, 50, 2) for v in force])
        if state:
            out["fuel"] = clean(state["fuel"], 0, 2000, 3)
        return out

    def _flag(self, meeting, own):
        flag, until = self.shown
        if time.monotonic() < until:
            return flag
        return SAFETY_CAR.get(meeting.get("safety")) or FLAGS.get(own)

    def history(self):
        data = self.packets.get(HISTORY)
        if not data:
            return None
        rows = [(n + 1, *PAST_LAP.unpack_from(data, HEADER + 7 + n * 14)) for n in range(min(data[HEADER + 1], 100))]
        return [[n, lap_time(ms), valid & 1, None] for n, ms, *_, valid in rows if lap_time(ms)][-30:]

    def _people(self):
        data = self.packets.get(PARTICIPANTS)
        if not data:
            return []
        size, at, letters = PERSON[self.format]
        layout = Layout(f"team@{5 if self.format == 2026 else 3}{'H' if self.format == 2026 else 'B'} number@{8 if self.format == 2026 else 5}B name@{at}s{letters}")
        return [layout.read(data, HEADER + 1 + i * size) for i in range(CARS[self.format])]

    def race(self):
        meeting, lap, state = self._meeting(), self._lap(), self._row(STATUS, STATE)
        people, data = self._people(), self.packets.get(PARTICIPANTS)
        me = people[self.me] if people else {}
        team = self._team(me)
        history = self.history() or []
        best = self.bests.get(self.me, (None,))[0]
        place = meeting.get("place", -1)
        out = {"car": team, "car_id": str(me["team"]) if me else None, "car_class": FORMULAS.get(meeting.get("formula")), "driver": me.get("name") or None,
               "track": (TRACKS[place] if 0 <= place < len(TRACKS) else MORE_TRACKS.get(place)) if meeting else None, "track_id": str(place) if place >= 0 else None,
               "length": meeting.get("length") or None, "session": session_kind(meeting.get("kind", 0), self.format), "cars": clean(data[HEADER], 1, 30) if data else None,
               "best": best or min((r[1] for r in history if r[2]), default=None), "flag": self._flag(meeting, state.get("flag")), "sectors": 3}
        if meeting.get("laps", 0) > 1 and out["session"] == "race":
            out["laps"] = meeting["laps"]
        elif meeting:
            out["time_left"] = meeting["left"] or None
        if lap:
            ahead = lap["ahead"] / 1000 + lap.get("aheadMinutes", 0) * 60
            out.update(position=lap["place"] or None, lap=lap["number"], last=lap_time(lap["last"]), gap=clean(ahead, 0.001, 600, 1) if lap["place"] > 1 else None, pits=lap["stops"],
                       penalties=lap["penalties"] or None, warnings=lap["warnings"] or None)
        out["pit"] = "limiter" if state.get("limiter") else "lane" if lap.get("pit") else None
        data = self.packets.get(TELEMETRY_2)
        more, open_ = OVERTAKE.unpack_from(data, HEADER + self.me * 10) if data else None, self._row(TELEMETRY, PEDALS).get("drs")
        if more and any(more):
            out.update(aid="overtake", aid_on=bool(more[1]))
        elif state.get("drsAllowed") or open_:
            out.update(aid="drs", aid_on=bool(open_))
        return out

    def tyres(self):
        h, state = self._row(TELEMETRY, HEAT_2026 if self.format == 2026 else HEAT), self._row(STATUS, STATE)
        if not h:
            return {}
        wear = self._hurt().get("wear")
        return {"compound": COMPOUNDS.get(state.get("compound")), "age": state.get("age"), "wheels": [
            {"temp": h["inner"][w] or None, "surface": h["surface"][w] or None, "pressure": clean(h["pressure"][w], 1, 100, 1), "brake": h["brake"][w] or None,
             "wear": clean(wear[w], 0, 100) if wear else None} for w in WHEELS]}

    def fuel(self):
        s = self._row(STATUS, STATE)
        if not s or not s["capacity"]:
            return {}
        # A Formula 2 car has no battery: its charge never leaves zero
        self.has_battery = self.has_battery or s["battery"] > 0
        return {"level": clean(s["fuel"], 0, 2000, 3), "unit": "kg", "capacity": clean(s["capacity"], 1, 2000, 1), "margin": clean(s["margin"], -99, 99, 1),
                "battery": clean(s["battery"] / ERS_JOULES * 100, 0, 100) if self.has_battery else None}

    def car(self):
        s, h = self._row(STATUS, STATE), self._row(TELEMETRY, HEAT_2026 if self.format == 2026 else HEAT)
        hurt = self._hurt()
        out = {"max_rpm": clean(s["maxRpm"], 500, 50000), "bias": clean(s["bias"], 1, 99), "map": s["mix"] + 1} if s else {}
        if h:
            out["water"] = clean(h["engine"], 1, 250)
        if hurt:
            out["damage"] = max(min(v, 100) for v in hurt["body"])
        return out

    def weather(self):
        m = self._meeting()
        return {"air": m["air"], "track": m["track"], "sky": WEATHER[m["weather"]] if m["weather"] < len(WEATHER) else None} if m else {}

    def cars(self):
        if LAP not in self.packets:
            return []
        people, out = self._people(), []
        leader = 0
        for i in range(CARS[self.format]):
            lap = self._lap(i)
            if not lap["place"] or not 2 <= lap["result"] <= 7 or lap["place"] > CARS[self.format]:
                continue
            who, at, spot = people[i] if people else {}, self._row(MOTION, PLACE, i), self._spot(lap["distance"])
            leader = max(leader, lap["number"])
            best, sectors = self.bests.get(i, (None, []))
            team, (x, z) = self._team(who), pair(at.get("x"), at.get("z"))
            out.append({"id": i, "me": i == self.me, "number": who.get("number") or None, "driver": who.get("name") or None, "car": team, "color": COLORS.get(team), "position": lap["place"],
                        "lap": lap["number"], "spot": spot, "progress": lap["number"] - 1 + (spot or 0), "pit": lap["pit"] > 0 or lap["status"] == 0, "out": lap["result"] > 3,
                        "last": lap_time(lap["last"]), "best": best, "best_sectors": sectors, "compound": COMPOUNDS.get(self._row(STATUS, STATE, i).get("compound")),
                        **filled(x=x, z=z)})
        return out

    def sectors(self):
        """Where the second and the third sector start, as a share of the lap."""
        data, length = self.packets.get(SESSION), self._meeting().get("length")
        if self.format < 2024 or not length or len(data) < SECTORS_AT + SECTORS.size:
            return []
        starts = [clean(v / length, 0.01, 0.99, 4) for v in SECTORS.unpack_from(data, SECTORS_AT)]
        return [0, *starts] if None not in starts and starts[0] < starts[1] else []

    def raw(self):
        return {"lap": self._lap(), "telemetry": {**self._row(TELEMETRY, PEDALS), **self._row(TELEMETRY, HEAT_2026 if self.format == 2026 else HEAT)}, "status": self._row(STATUS, STATE),
                "session": self._meeting()}

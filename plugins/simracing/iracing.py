"""iRacing's live telemetry. The game describes its own values, so only the header is fixed (irsdk_defines.h of the iRacing SDK)."""
import math
import re
import struct

from . import shm
from .model import LIGHTS, PSI_KPA, Game, clean, gear_name, percent, rev_lights

MAPPING = r"Local\IRSDKMemMapFileName"
HEADER = struct.Struct("<10i")
BUFFER = struct.Struct("<3i4x")
VARIABLE = struct.Struct("<3i4x32s")
VARIABLE_SIZE = 144
KINDS = "c?iIfd"
CONNECTED, PIT_LIMITER = 1, 0x10
FLAGS = ((0x10, "red"), (0x30000, "black"), (0x100000, "orange"), (0x1, "checkered"), (0xC000, "sc"), (0x108, "yellow"), (0x20, "blue"), (0x2, "white"),
         (0x404, "green"))
CORNERS = ("LF", "RF", "LR", "RR")
ONE = {"IsOnTrack", "Speed", "Gear", "RPM", "PlayerCarSLFirstRPM", "PlayerCarSLShiftRPM", "PlayerCarSLLastRPM", "PlayerCarSLBlinkRPM", "LapCurrentLapTime", "LapDeltaToBestLap",
       "LapDeltaToBestLap_OK", "Lap", "LapDistPct", "SessionLapsTotal", "LapLastLapTime", "LapBestLapTime", "PlayerCarPosition", "PlayerCarClassPosition", "SessionFlags", "EngineWarnings",
       "OnPitRoad", "FuelLevel", "FuelLevelPct", "Throttle", "Brake", "Clutch", "SteeringWheelAngle", "SteeringWheelAngleMax", "LatAccel", "LongAccel", "VertAccel", "VelocityX", "YawNorth",
       "SessionTime", "SessionNum", "SessionTimeRemain", "WaterTemp", "OilTemp", "OilPress", "ManifoldPress", "AirTemp", "TrackTempCrew", "TrackWetness", "Precipitation", "WindVel", "WindDir",
       "PlayerCarMyIncidentCount", "BrakeABSactive", "CarLeftRight", "dcBrakeBias", "dcTractionControl", "dcTractionControl2", "dcABS", "dcFuelMixture", "PlayerCarIdx",
       *(c + v for c in CORNERS for v in ("tempCL", "tempCM", "tempCR", "wearL", "wearM", "wearR", "coldPressure"))}
MANY = {"CarIdx" + v for v in ("LapDistPct", "EstTime", "Position", "ClassPosition", "Class", "Lap", "LastLapTime", "BestLapTime", "OnPitRoad", "TrackSurface", "F2Time")}
SESSIONS = (("practice", "practice"), ("warmup", "practice"), ("testing", "practice"), ("qualify", "qualifying"), ("race", "race"), ("time trial", "time_attack"))
SPOTTER = {2: "left", 3: "right", 4: "both", 5: "two_left", 6: "two_right"}
LINE = re.compile(r"^(\s*)(- )?(\w+):\s?(.*)$")
PEOPLE = ("CarIdx", "UserName", "AbbrevName", "CarNumber", "CarPath", "CarScreenName", "CarClassShortName", "CarClassColor", "CarClassEstLapTime", "CarIsPaceCar", "IsSpectator")
MAX_INFO = 1 << 20


def lines(info):
    """(section, starts a new item, key, value) of each line of the session text. It looks like YAML, but driver names can break a real YAML reader."""
    section = ""
    for line in info.splitlines():
        found = LINE.match(line)
        if not found:
            continue
        space, item, key, value = found.groups()
        if not space and not item:
            section = key
        yield section, bool(item), key, value.strip().strip('"').strip()


def session_info(info):
    out, people, kinds, sectors, driver, now = {"color": {}}, {}, {}, [], {}, None
    for section, item, key, value in lines(info):
        if section == "WeekendInfo" and key in ("TrackName", "TrackDisplayName", "TrackConfigName", "TrackLength"):
            out[key] = value
        elif section == "SessionInfo":
            if key == "SessionNum":
                now = value
            elif key == "SessionType" and now is not None:
                kinds[now] = value
        elif section == "DriverInfo":
            if key == "CarIdx" and item:
                driver = people[value] = {}
            if key in PEOPLE and people:
                driver[key] = value
            elif key in ("DriverCarFuelMaxLtr", "DriverCarMaxFuelPct", "DriverCarEstLapTime", "DriverCarRedLine"):
                out[key] = value
        elif section == "SplitTimeInfo" and key == "SectorStartPct":
            sectors.append(number(value))
    return {**out, "people": {int(k): v for k, v in people.items() if k.isdigit()}, "kinds": kinds, "sectors": sectors if None not in sectors else []}


def number(value):
    found = re.match(r"-?\d+(\.\d+)?", value or "")
    return float(found[0]) if found else None


class IRacing(Game):
    id, title = "iracing", "iRacing"
    tick = layout = None
    readers, row, text, seen = {}, b"", b"", None
    # The game does not say where the cars are, so the track is drawn from the speed and the compass
    reckoned = True

    def reset(self):
        super().reset()
        self.info, self.x, self.z, self.at = {}, 0.0, 0.0, None
        self.before, self.crossed, self.counting = None, [], False

    def close(self):
        self.tick = self.layout = self.seen = None

    def read(self):
        """True when the game moved since the last call."""
        with shm.view(MAPPING) as view:
            head = view and view(0, 112)
            if not head:
                return False
            _, status, _, update, length, start_info, count, at, buffers, size = HEADER.unpack_from(head)
            if not status & CONNECTED or not 0 < count <= 4096 or not 1 <= buffers <= 4 or not 0 < size <= 1 << 20:
                self.tick = self.layout = None
                return False
            tick, start, _ = max(BUFFER.unpack_from(head, 48 + i * 16) for i in range(buffers))
            if tick == self.tick:
                return False
            row = view(start, size)
            fresh = (count, at, size) != self.layout
            table = view(at, count * VARIABLE_SIZE) if fresh else None
            if update != self.seen and 0 < length <= MAX_INFO:
                self.text, self.seen, self.fresh = view(start_info, length) or b"", update, True
        if row is None or fresh and not table:
            return False
        if table:
            self.layout, self.readers = (count, at, size), {}
            for i in range(count):
                kind, offset, many, name = VARIABLE.unpack_from(table, i * VARIABLE_SIZE)
                name = name.split(b"\0", 1)[0].decode("latin-1")
                if not 0 <= kind < len(KINDS) or not (many == 1 and name in ONE or 1 <= many <= 64 and name in MANY):
                    continue
                reader = struct.Struct(f"<{many}{KINDS[kind]}")
                if 0 <= offset <= size - reader.size:
                    self.readers[name] = reader, offset
        first, self.tick, self.row = self.tick is None, tick, row
        # Out of the car, a team mate may be driving: the others and the track still move
        self.mode = "drive" if self._get("IsOnTrack") else "watch"
        return not first

    def prepare(self):
        self.info = session_info(self.text.split(b"\0")[0].decode("cp1252", "replace"))

    def _get(self, name):
        reader = self.readers.get(name)
        return reader[0].unpack_from(self.row, reader[1])[0] if reader else None

    def _all(self, name):
        reader = self.readers.get(name)
        return reader[0].unpack_from(self.row, reader[1]) if reader else ()

    def sample(self):
        rpm, speed = clean(self._get("RPM"), 0, 50000), clean(self._get("Speed"), -300, 300, 3)
        first, shift, last, blink = (clean(self._get(f"PlayerCarSL{n}RPM"), 1, 50000) or 0 for n in ("First", "Shift", "Last", "Blink"))
        lights = rev_lights(rpm, first, last)
        # The last light comes on when it is time to change gear, so the bar only fills there
        if lights is not None and blink:
            lights = LIGHTS if rpm >= blink else min(lights, LIGHTS - 1)
        clutch, wheel, full = self._get("Clutch"), self._get("SteeringWheelAngle"), self._get("SteeringWheelAngleMax")
        spot, now = clean(self._get("LapDistPct"), 0, 1, 5), clean(self._get("LapCurrentLapTime"), 0, 3599, 3)
        out = {"gear": gear_name(self._get("Gear")) if "Gear" in self.readers else None, "speed": None if speed is None else abs(speed) * 3.6, "rpm": rpm, "lights": lights,
               "shift": rpm >= (shift or last) if rpm is not None and (shift or last) else None, "throttle": percent(self._get("Throttle")), "brake": percent(self._get("Brake")),
               "clutch": None if clutch is None else percent(1 - clutch), "steer": clean(-wheel / full * 200, -100, 100) if wheel is not None and full else None,
               "boost": clean((self._get("ManifoldPress") or 0) - 1, 0.05, 10, 2), "time": now, "lap": clean(self._get("Lap"), 0, 9999), "spot": spot,
               "last": clean(self._get("LapLastLapTime"), 1, 3599, 3), "fuel": clean(self._get("FuelLevel"), 0, 2000, 3), "pit": bool(self._get("OnPitRoad")),
               "game_delta": clean(self._get("LapDeltaToBestLap"), -99, 99, 2) if self._get("LapDeltaToBestLap_OK") else None,
               "g": [clean(v / 9.80665, -50, 50, 2) if v is not None else None for v in (self._get("LatAccel"), self._get("LongAccel"), self._get("VertAccel"))]}
        self._sectors(out)
        self._walk(out)
        return out

    def _walk(self, out):
        """Speed and compass added up. Good for the shape of one lap, not for where the car is after an hour."""
        clock, speed, yaw = self._get("SessionTime"), self._get("VelocityX"), self._get("YawNorth")
        if None in (clock, speed, yaw) or not all(map(math.isfinite, (clock, speed, yaw))):
            return
        step = clock - self.at if self.at is not None else 0
        self.at = clock
        if 0 < step < 0.5:
            self.x += speed * step * math.sin(yaw)
            self.z -= speed * step * math.cos(yaw)
        out["x"], out["z"] = round(self.x, 2), round(self.z, 2)

    def _sectors(self, out):
        """The game only says where the sectors start: the time at each line is worked out between two samples."""
        starts, spot, now = self.info.get("sectors") or [], out["spot"], out["time"]
        if len(starts) < 2 or spot is None or now is None:
            return
        before, self.before = self.before, (out["lap"], spot, now)
        if not before or before[0] != out["lap"] or now < before[2]:
            self.crossed, self.counting = [], spot < 0.02
            return
        for i, line in enumerate(starts[1:]):
            if before[1] < line <= spot and self.counting and len(self.crossed) == i:
                self.crossed.append(before[2] + (now - before[2]) * (line - before[1]) / (spot - before[1]))
        out["splits"] = [round(b - a, 3) for a, b in zip([0, *self.crossed], self.crossed)]

    def _tyre(self, corner):
        temps = [clean(self._get(f"{corner}tempC{side}"), 1, 500, 1) for side in "LMR"]
        tread = [clean(self._get(f"{corner}wear{side}"), 0, 1, 3) for side in "LMR"]
        pressure = clean(self._get(f"{corner}coldPressure"), 1, 1000, 2)
        # Left and right are seen from the driver
        inner, outer = (temps[2], temps[0]) if corner[0] == "L" else (temps[0], temps[2])
        return {"temp": round(sum(temps) / 3) if None not in temps else None, "inner": inner and round(inner), "middle": temps[1] and round(temps[1]), "outer": outer and round(outer),
                "wear": round(100 - min(tread) * 100) if None not in tread else None, "pressure": pressure and round(pressure * PSI_KPA, 1)}

    def tyres(self):
        wheels = [self._tyre(corner) for corner in CORNERS]
        return {"wheels": wheels, "stop": True} if any(v is not None for w in wheels for v in w.values()) else {}

    def race(self):
        info, people = self.info, self.info.get("people", {})
        mine = people.get(self._get("PlayerCarIdx"), {})
        kind = (info.get("kinds") or {}).get(str(self._get("SessionNum")), "").lower()
        length = number(info.get("TrackLength"))
        flags = self._get("SessionFlags") or 0
        total = clean(self._get("SessionLapsTotal"), 2, 2000)
        config = info.get("TrackConfigName")
        session, place = next((name for word, name in SESSIONS if word in kind), None), clean(self._get("PlayerCarPosition"), 1, 200)
        # Seconds behind the leader, by position. Outside of a race the same field holds lap times
        behind = dict(zip(self._all("CarIdxPosition"), self._all("CarIdxF2Time"))) if session == "race" and place else {}

        def gap(front, back):
            return clean(behind[back] - behind[front], 0.001, 600, 1) if front > 0 and front in behind and back in behind else None
        return {"car": mine.get("CarScreenName") or None, "car_id": mine.get("CarPath") or None, "car_class": mine.get("CarClassShortName") or None, "track": info.get("TrackDisplayName") or None,
                "track_id": info.get("TrackName") or None, "layout": config if config and config != "null" else None, "length": clean(length * 1000, 100, 100000) if length else None,
                "driver": mine.get("UserName") or None, "session": session, "position": place,
                "cars": sum(p.get("IsSpectator") != "1" and p.get("CarIsPaceCar") != "1" for p in people.values()) or None,
                "gap": gap(place - 1, place) if place else None, "gap_behind": gap(place, place + 1) if place else None,
                "class_position": clean(self._get("PlayerCarClassPosition"), 1, 200), "lap": clean(self._get("Lap"), 1, 9999), "laps": total,
                "time_left": clean(self._get("SessionTimeRemain"), 0, 90000) if not total else None, "last": clean(self._get("LapLastLapTime"), 1, 3599, 3),
                "best": clean(self._get("LapBestLapTime"), 1, 3599, 3), "flag": next((name for bits, name in FLAGS if flags & bits), None),
                "pit": "limiter" if (self._get("EngineWarnings") or 0) & PIT_LIMITER else "lane" if self._get("OnPitRoad") else None,
                "incidents": clean(self._get("PlayerCarMyIncidentCount"), 0, 9999), "beside": SPOTTER.get(self._get("CarLeftRight")), "sectors": len(info.get("sectors") or []) or None,
                "pace": number(info.get("DriverCarEstLapTime"))}

    def fuel(self):
        level, share = clean(self._get("FuelLevel"), 0, 2000, 3), clean(self._get("FuelLevelPct"), 0.001, 1, 4)
        return {"level": level, "unit": "L", "capacity": clean(level / share, 1, 2000, 1) if share else None} if level is not None else {}

    def car(self):
        bias, first = clean(self._get("dcBrakeBias"), 1, 99, 1), clean(self._get("PlayerCarSLShiftRPM"), 1, 50000)
        return {"max_rpm": clean(number(self.info.get("DriverCarRedLine")), 500, 50000) or clean(self._get("PlayerCarSLBlinkRPM"), 500, 50000), "shift_rpm": first, "bias": bias,
                "tc": clean(self._get("dcTractionControl"), 0, 30), "tc_cut": clean(self._get("dcTractionControl2"), 0, 30), "abs": clean(self._get("dcABS"), 0, 30),
                "map": clean(self._get("dcFuelMixture"), 0, 30), "abs_on": self._get("BrakeABSactive"), "water": clean(self._get("WaterTemp"), 1, 200), "oil": clean(self._get("OilTemp"), 1, 250),
                "oil_pressure": clean(self._get("OilPress"), 0.01, 30, 1)}

    def weather(self):
        rain = self._get("Precipitation")
        return {"air": clean(self._get("AirTemp"), -30, 60), "track": clean(self._get("TrackTempCrew"), -30, 90), "rain_percent": percent(rain), "wetness": clean(self._get("TrackWetness"), 1, 7),
                "wind": clean((self._get("WindVel") or 0) * 3.6, 0, 300)}

    def cars(self):
        spots, people, me = self._all("CarIdxLapDistPct"), self.info.get("people", {}), self._get("PlayerCarIdx")
        values = {k: self._all("CarIdx" + k) for k in ("Position", "ClassPosition", "Lap", "LastLapTime", "BestLapTime", "OnPitRoad", "EstTime")}
        surface = self._all("CarIdxTrackSurface")

        def of(name, i, low, high, digits=0):
            row = values[name]
            return clean(row[i], low, high, digits) if i < len(row) else None
        mine = of("EstTime", me, 0, 3599, 3) if isinstance(me, int) and 0 <= me < len(spots) else None
        pace = number(people.get(me, {}).get("CarClassEstLapTime")) or number(self.info.get("DriverCarEstLapTime"))
        out = []
        for i, spot in enumerate(spots):
            who = people.get(i, {})
            here = 0 <= spot <= 1 and (i >= len(surface) or surface[i] != -1)
            if who.get("IsSpectator") == "1" or not here and not of("Position", i, 1, 200):
                continue
            lap, spot = of("Lap", i, 0, 9999), clean(spot, 0, 1, 5) if here else None
            theirs, gap = of("EstTime", i, 0, 3599, 3), None
            if i != me and spot is not None and mine and theirs and pace:
                # The game's own estimate of how long each car needs to get where it is
                gap = round((theirs - mine + pace / 2) % pace - pace / 2, 1)
            color = re.sub(r"^0x", "", who.get("CarClassColor") or "")
            out.append({"id": i, "me": i == me, "number": who.get("CarNumber") or None, "driver": who.get("UserName") or None, "short": who.get("AbbrevName") or None,
                        "car": who.get("CarScreenName") or None, "class": who.get("CarClassShortName") or None, "color": f"#{color.zfill(6)}" if re.fullmatch(r"[0-9a-fA-F]{1,6}", color) else None,
                        "pace": who.get("CarIsPaceCar") == "1", "position": of("Position", i, 1, 200), "class_position": of("ClassPosition", i, 1, 200), "lap": lap, "spot": spot,
                        "progress": lap - 1 + spot if lap and spot is not None else None, "pit": bool(values["OnPitRoad"] and values["OnPitRoad"][i]), "gap": gap,
                        "last": of("LastLapTime", i, 1, 3599, 3), "best": of("BestLapTime", i, 1, 3599, 3)})
        return out

    def raw(self):
        out = {}
        for name in self.readers:
            if name in ONE:
                value = self._get(name)
                out[name] = value if not isinstance(value, float) or math.isfinite(value) else None
        return out

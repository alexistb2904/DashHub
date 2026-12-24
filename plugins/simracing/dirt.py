"""DiRT Rally 2.0: the 66 numbers it sends with extradata="3". It never names the car or the stage, so both get a mark made of what stays the same: their revs and gears, their length and start."""
import math
import struct

from .model import Game, clean, gear_name, percent

PACKET = struct.Struct("<66f")
CLOCK, TIME, DISTANCE, DONE, X, Z, SPEED = 0, 1, 2, 3, 4, 6, 7
GAS, STEER, BRAKE, CLUTCH, GEAR, SIDE, FORTH, RPM = 29, 30, 31, 32, 33, 34, 35, 37
PLACE, SECTOR1, SECTOR2, BRAKES, LAPS_DONE, LAPS, LENGTH, LAST, TOP, IDLE, GEARS = 39, 49, 50, 51, 59, 60, 61, 62, 63, 64, 65
# The revs are in radians per second
RPM_PER_RAD = 60 / math.tau
REVERSE = 10


class Dirt(Game):
    id, title = "dr2", "DiRT Rally 2.0"
    values = None

    def reset(self):
        super().reset()
        self.start = None

    def feed(self, data):
        if len(data) != PACKET.size:
            return False
        v = PACKET.unpack(data)
        if not all(map(math.isfinite, v)) or not 100 < v[LENGTH] < 100000 or not 50 < v[TOP] < 3000 or not 0 <= v[RPM] < 3000:
            return False
        before, self.values = self.values, v
        if before and (abs(before[LENGTH] - v[LENGTH]) > 0.01 or before[TOP] != v[TOP]):
            self.reset()
        if v[TIME] == 0 and v[DISTANCE] < 30:
            self.start = round(v[Z])
        return True

    @property
    def stage(self):
        return self.values is not None and self.values[LAPS] <= 1

    def _mark(self, start):
        return f"{self.values[LENGTH]:.0f}m {start}"

    @property
    def aliases(self):
        """The start moves a little from one run to the next, so its metre can be the one before or after."""
        return () if self.start is None else (self._mark(self.start - 1), self._mark(self.start + 1))

    def _spot(self):
        v = self.values
        return clean(min(v[DISTANCE] / v[LENGTH], 1), 0, 1, 5) if self.stage else clean(v[DONE] % 1, 0, 1, 5)

    def sample(self):
        v = self.values
        gear = round(v[GEAR])
        lap = round(v[LAPS_DONE])
        return {"gear": "R" if gear in (-1, REVERSE) else gear_name(gear), "speed": clean(abs(v[SPEED]) * 3.6, 0, 1000, 1), "rpm": clean(v[RPM] * RPM_PER_RAD, 0, 50000), "throttle": percent(v[GAS]),
                "brake": percent(v[BRAKE]), "clutch": percent(v[CLUTCH]), "steer": percent(v[STEER]), "time": clean(v[TIME], 0, 3599, 3), "lap": clean(lap + 1, 1, 999), "spot": self._spot(),
                "last": clean(v[LAST], 1, 3599, 3), "x": round(v[X], 2), "z": round(v[Z], 2), "splits": [round(s, 3) for s in v[SECTOR1:SECTOR2 + 1] if s > 0],
                "g": [clean(v[SIDE], -50, 50, 2), clean(v[FORTH], -50, 50, 2), None]}

    def race(self):
        v = self.values
        top, idle = (round(v[i] * RPM_PER_RAD) for i in (TOP, IDLE))
        return {"car_id": f"{top}-{idle}-{round(v[GEARS])}", "track_id": self._mark(self.start) if self.start is not None else None, "length": clean(v[LENGTH], 100, 100000),
                "session": "stage" if self.stage else "race", "lap": clean(v[LAPS_DONE] + 1, 1, 999), "laps": clean(v[LAPS], 2, 999), "position": clean(v[PLACE], 1, 200) if not self.stage else None,
                "last": clean(v[LAST], 1, 3599, 3)}

    def tyres(self):
        rl, rr, fl, fr = (clean(t, 5, 2000) for t in self.values[BRAKES:BRAKES + 4])
        return {"wheels": [{"brake": t} for t in (fl, fr, rl, rr)]}

    def car(self):
        return {"max_rpm": clean(self.values[TOP] * RPM_PER_RAD, 500, 50000)}

    def raw(self):
        return {"values": self.values}

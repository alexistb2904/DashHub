"""An invented drive, to set up a page without a game. It runs through the same readers as a real one, and says it is a demo."""
import math
import random
import time
from bisect import bisect_right

from .model import Game, clean

STEP = 5.0
GRIP, PULL, STOP = 17.0, 7.5, 16.0
CIRCUIT = ((0, 0), (0, -420), (30, -640), (150, -700), (260, -620), (270, -480), (400, -400), (560, -470), (700, -430), (740, -300), (640, -190), (460, -180), (430, -80), (560, 10), (700, 60),
           (690, 190), (540, 240), (330, 210), (170, 280), (40, 220))
STAGE = ((0, 0), (60, -300), (200, -480), (140, -760), (320, -900), (520, -820), (640, -980), (560, -1240), (760, -1400), (1000, -1320), (1120, -1500), (1040, -1760), (1240, -1900), (1500, -1840),
         (1580, -2050), (1480, -2300), (1700, -2480))
KINDS = {
    "gt": dict(car="Demo GT3", car_class="GT3", top=7600, gears=(82, 118, 156, 198, 240, 285), tank=110.0, burn=2.9, unit="L", limit=78, laps=None),
    "formula": dict(car="Demo Formula", car_class="Formula", top=12800, gears=(95, 130, 165, 200, 235, 270, 302, 335), tank=105.0, burn=1.9, unit="kg", limit=92, laps=30),
    "rally": dict(car="Demo Rally2", car_class="Rally2", top=7800, gears=(60, 88, 116, 146, 182), tank=60.0, burn=3.0, unit="L", limit=50, laps=None),
}
NAMES = ("A. Marlow", "B. Okafor", "C. Lindqvist", "D. Rossi", "E. Tanaka", "F. Duarte", "G. Weber", "H. Novak", "I. Moreau", "J. Silva", "K. Larsen", "L. Costa", "M. Petrov", "N. Ito",
         "O. Brandt", "P. Quinn", "Q. Reyes", "R. Fischer", "S. Haddad", "T. Kowal", "U. Varga", "V. Nyström", "W. Adler")
SECTORS = (0, 0.34, 0.68)


def curve(points, closed):
    """A smooth line through these points, one point every few metres: [(x, y)]."""
    n, out = len(points), []
    for i in range(n if closed else n - 1):
        a, b, c, d = (points[(i + k) % n] if closed else points[min(max(i + k, 0), n - 1)] for k in (-1, 0, 1, 2))
        for step in range(24):
            t = step / 24
            out.append(tuple(0.5 * (2 * q + (r - p) * t + (2 * p - 5 * q + 4 * r - s) * t * t + (3 * q - p - 3 * r + s) * t ** 3) for p, q, r, s in zip(a, b, c, d)))
    ends, line, left = [*out, out[0]] if closed else out, [out[0]], STEP
    for (ax, ay), (bx, by) in zip(ends, ends[1:]):
        size, at = math.hypot(bx - ax, by - ay), 0.0
        while size - at >= left:
            at += left
            line.append((ax + (bx - ax) * at / size, ay + (by - ay) * at / size))
            left = STEP
        left -= size - at
    return line


class Road:
    def __init__(self, points, closed, limit):
        self.line, n = curve(points, closed), 0
        n = len(self.line)
        self.bend, speed = [], []
        for i in range(n):
            (ax, ay), (bx, by), (cx, cy) = (self.line[(i + k) % n if closed else min(max(i + k, 0), n - 1)] for k in (-3, 0, 3))
            turn = (math.atan2(cy - by, cx - bx) - math.atan2(by - ay, bx - ax) + math.pi) % math.tau - math.pi if (cx, cy) != (bx, by) != (ax, ay) else 0
            self.bend.append(turn / (3 * STEP))
            speed.append(min(limit, math.sqrt(GRIP / max(abs(turn / (3 * STEP)), 1e-4))))
        if not closed:
            speed[0] = 3
        for _ in range(2):
            for i in range(n):
                if i or closed:
                    speed[i] = min(speed[i], math.sqrt(speed[i - 1] ** 2 + 2 * PULL * (1.05 - speed[i - 1] / (limit * 1.15)) * STEP))
            for i in reversed(range(n)):
                if i < n - 1 or closed:
                    speed[i] = min(speed[i], math.sqrt(speed[(i + 1) % n] ** 2 + 2 * STOP * STEP))
        self.speed, self.at = speed, [0.0]
        for v in speed:
            self.at.append(self.at[-1] + STEP / v)
        self.seconds, self.length = self.at[-1], n * STEP

    def where(self, seconds):
        """(share of the lap, x, y, speed, bend, pull) after this many seconds of a perfect lap."""
        i = min(max(bisect_right(self.at, seconds) - 1, 0), len(self.line) - 1)
        share = (seconds - self.at[i]) / (self.at[i + 1] - self.at[i])
        j = (i + 1) % len(self.line)
        (ax, ay), (bx, by) = self.line[i], self.line[j] if j else self.line[i]
        return (i + share) / len(self.line), ax + (bx - ax) * share, ay + (by - ay) * share, self.speed[i] + (self.speed[j] - self.speed[i]) * share, self.bend[i], \
            (self.speed[j] ** 2 - self.speed[i] ** 2) / (2 * STEP)


class Demo(Game):
    id, title = "demo", "Demo"
    turn = 1

    def __init__(self, kind="gt", clock=time.monotonic, others=None):
        super().__init__()
        self.kind, self.clock, self.car_data = kind, clock, KINDS.get(kind, KINDS["gt"])
        self.stage = kind == "rally"
        self.road = Road(STAGE if self.stage else CIRCUIT, not self.stage, self.car_data["limit"])
        self.start, chance = clock(), random.Random(7)
        self.number, self.driven = 0, {}
        count = 0 if self.stage else (len(NAMES) - 1 if others is None else others)
        # The place on the grid in seconds, and how much slower than a perfect lap
        self.others = [(0.9 * (i - 8) + 0.4, 1 + 0.004 * i + chance.random() * 0.004) for i in range(count)]

    def read(self):
        self.tick = self.clock()
        return True

    def rehearse(self, session, laps=3):
        """Three laps before anyone looks, so the lap times, the gaps and the fuel are there from the start."""
        if self.stage:
            return
        now = self.clock()
        self.start = now - self.road.seconds * laps * 1.006 - 12
        for i in range(round((now - self.start) / 0.2)):
            self.tick = self.start + i * 0.2
            session.update(self.sample(), self.tick)

    def outline(self):
        n = len(self.road.line)
        return [(i / n, x, y) for i, (x, y) in enumerate(self.road.line)]

    def _run(self, i=None):
        """(laps done, seconds into the lap, a lap of this driver in seconds, the last lap, the best lap)."""
        ahead, slow = (0.0, 1.006) if i is None else self.others[i]
        run = self.tick - self.start - ahead
        if self.stage:
            total = self.road.seconds * slow
            return 0, min(run, total) if run < total + 6 else self._again(), total, None, None
        # Goes on from the last answer: counted from the start, each car has hundreds of laps after a few hours
        spent, done, last, best = self.driven.get(i, (0, 0, None, None))
        if run < spent:
            spent, done, last, best = 0, 0, None, None
        run -= spent
        while True:
            # Each lap is a little different, the same way every time
            lap = self.road.seconds * slow * (1 + 0.006 * math.sin((done + 1) * 2.4 + (i or 0)))
            if run < lap:
                self.driven[i] = spent, done, last, best
                return done, max(run, 0), lap, last, best
            run, spent, done, last = run - lap, spent + lap, done + 1, round(lap, 3)
            if i is None and done == self.car_data["laps"]:
                return 0, self._again(), lap, None, None
            best = min(best or last, last)
            if done > 400:
                self.start = self.tick

    def _again(self):
        self.start, self.fresh = self.tick, True
        self.number += 1
        return 0.0

    def _state(self):
        done, now, lap, last, best = self._run()
        spot, x, y, speed, bend, pull = self.road.where(now * self.road.seconds / lap)
        return done, now, lap, last, best, spot, x, y, speed * self.road.seconds / lap, bend, pull

    def sample(self):
        done, now, lap, last, _, spot, x, y, speed, bend, pull = self._state()
        kmh, gears = speed * 3.6, self.car_data["gears"]
        gear = next((i for i, top in enumerate(gears) if kmh < top * 0.985), len(gears) - 1)
        rpm = self.car_data["top"] * min(max(kmh / gears[gear], 0.18), 1)
        splits = [round((self._split(b) - self._split(a)) * lap, 3) for a, b in zip(SECTORS, SECTORS[1:]) if spot >= b]
        return {"gear": str(gear + 1), "speed": round(kmh, 1), "rpm": round(rpm), "throttle": round(min(max(0, pull / PULL + 0.35), 1) * 100) if pull > -1 else 0,
                "brake": round(min(max(0, -pull / STOP * 100), 100)), "clutch": 0, "steer": round(min(max(bend * 1400, -100), 100)), "boost": round(0.4 + max(pull, 0) / 8, 1) if self.kind == "rally" else None,
                "time": round(now, 3), "lap": done + 1, "spot": round(spot, 5), "valid": True, "pit": False, "last": last, "x": x, "z": y, "splits": None if self.stage else splits,
                "fuel": self._level(done, spot), "g": [round(speed * speed * bend / 9.81, 2), round(pull / 9.81, 2), 1.0]}

    def _split(self, share):
        return self.road.at[round(share * len(self.road.line))] / self.road.seconds

    def _level(self, done, spot):
        d = self.car_data
        return round(max(d["tank"] * 0.62 - (done % 18 + spot) * d["burn"], 0), 3)

    def race(self):
        done, now, _, last, best, spot, *_ = self._state()
        d, cars = self.car_data, self.cars()
        mine = next((c for c in cars if c["me"]), None)
        ahead = next((c for c in cars if mine and c["position"] == mine["position"] - 1), None)
        gap = (ahead["progress"] - mine["progress"]) * self.road.seconds if ahead else None
        return {"car": d["car"], "car_id": f"demo_{self.kind}", "car_class": d["car_class"], "track": "Demo stage" if self.stage else "Demo circuit", "track_id": f"demo_{'stage' if self.stage else 'circuit'}",
                "layout": None, "length": round(self.road.length), "driver": "You", "session": "stage" if self.stage else "race", "position": mine and mine["position"], "cars": len(cars) or None,
                "lap": done + 1, "laps": d["laps"], "time_left": None if d["laps"] or self.stage else max(0, round(2400 - (self.tick - self.start) % 2400)), "last": last, "best": best,
                "gap": clean(gap, 0, 600, 1), "gap_behind": None, "flag": "yellow" if not self.stage and 0.52 < spot < 0.56 and done % 3 == 1 else None, "pit": None, "sectors": None if self.stage else 3}

    def cars(self):
        if self.stage:
            return []
        out = []
        for i in (None, *range(len(self.others))):
            done, now, lap, last, best = self._run(i)
            spot, x, y, *_ = self.road.where(now * self.road.seconds / lap)
            if i is not None:
                # Not all on the same line, or the radar would show them nose to tail
                _, bx, by, *_ = self.road.where(now * self.road.seconds / lap + 0.2)
                away, side = math.hypot(bx - x, by - y) or 1, 3.2 * (i % 3 - 1)
                x, y = x - (by - y) / away * side, y + (bx - x) / away * side
            slow = i is not None and i > 14
            kind = ("GT4", "#4a90ff") if slow else (self.car_data["car_class"], "#ff9a3d")
            out.append({"id": 0 if i is None else i + 1, "me": i is None, "number": str(7 if i is None else 11 + i * 4), "driver": "You" if i is None else NAMES[i % len(NAMES)],
                        "short": "YOU" if i is None else NAMES[i % len(NAMES)].split()[1][:3].upper(), "class": kind[0] if self.kind == "gt" else self.car_data["car_class"],
                        "color": kind[1] if self.kind == "gt" else None, "lap": done + 1, "spot": round(spot, 5), "progress": done + spot, "x": x, "z": y, "last": last, "best": best})
        for place, c in enumerate(sorted(out, key=lambda c: -c["progress"]), 1):
            c["position"] = place
        return out

    def tyres(self):
        done, now, _, _, _, spot, *_ = self._state()
        base = {"formula": 98, "rally": 62}.get(self.kind, 84)
        wave = math.sin(now / 7)
        wheels = []
        for i in range(4):
            mid = base + (4 if i < 2 else 0) + 3 * wave * (1 if i % 2 else -1)
            wheels.append({"temp": round(mid), "inner": round(mid + 6), "middle": round(mid + 1), "outer": round(mid - 5), "pressure": round(26.4 + 0.2 * i % 0.5, 1), "wear": min(round(done % 18 * 2.4 + i), 100),
                           "brake": round(420 + 160 * wave * (1 if i < 2 else 0.6))})
        return {"compound": "medium" if self.kind == "formula" else "dry", "age": done % 18 + 1, "wheels": wheels, "cold": base - 14, "hot": base + 14}

    def fuel(self):
        done, _, _, _, _, spot, *_ = self._state()
        return {"level": self._level(done, spot), "unit": self.car_data["unit"], "capacity": self.car_data["tank"], "battery": round(55 + 30 * math.sin(self.tick / 9)) if self.kind == "formula" else None}

    def car(self):
        aids = {} if self.kind == "rally" else {"tc": 4, "abs": 3, "map": 2} if self.kind == "gt" else {"map": 2}
        # A press on the wheel now and then, to show how a change looks
        if "tc" in aids and self.tick // 23 % 2:
            aids["tc"] = 5
        return {"max_rpm": self.car_data["top"], **aids, "bias": 54.2 if self.kind != "rally" else None, "water": 88, "oil": 101, "oil_pressure": 4.6, "damage": 0}

    def weather(self):
        return {"air": 21, "track": 32}

    def sectors(self):
        return [] if self.stage else list(SECTORS)

"""What DashHub works out itself, the same way for every game: the gap to your best lap, the fuel of a lap, sectors, stints and gaps on track."""
import math
import time
from bisect import bisect_left, bisect_right
from collections import deque
from itertools import accumulate

from .model import clean, filled

MAX_TRACE = 6000
STEP = 0.2
MAX_LAPS, MAX_STINTS = 30, 30
FUEL_LAPS = PACE_LAPS = 5
# A jump of more than this share of a lap between two samples is a trip to the pits, not driving
JUMP = 0.03
# Some games give the time of a lap a few seconds after the line
LATE = 5.0
# Metres between two points of a drawing, and between two samples when the car was put somewhere else
APART, TELEPORT = 3, 100
# A flashback over the line: how far back it can go, in seconds
UNDO = 60


class Lap:
    def __init__(self, number, whole, fuel, energy, last):
        self.number, self.whole, self.fuel, self.energy, self.before = number, whole, fuel, energy, last
        self.valid, self.out, self.inside, self.slow, self.stint = True, False, False, False, None
        self.spots, self.times, self.turn = [], [], 0
        self.path, self.trail, self.steer = [], [], 0.0
        self.sectors, self.used, self.spent, self.deadline = [], None, None, 0.0

    @property
    def kind(self):
        return "out" if self.out else "in" if self.inside else None

    @property
    def clean(self):
        return self.whole and self.valid and not self.kind

    @property
    def clock(self):
        return self.times[-1] if self.times else self.trail[-1][0] if self.trail else None

    def place(self, spot):
        """The spot counted from the line this lap started on: the game may move its lap counter just before or just after the spot starts over."""
        if not self.spots:
            self.turn = -1 if spot > 0.5 else 0
            return spot + self.turn
        ahead = spot + self.turn - self.spots[-1]
        if ahead < -0.5:
            self.turn += 1
        elif ahead > 0.5:
            self.turn -= 1
        return spot + self.turn

    def add(self, spot, now):
        at = self.place(spot)
        if self.spots:
            if at - self.spots[-1] > JUMP:
                self.whole = False
            if at <= self.spots[-1]:
                # A flashback or a spin: what came after this place did not happen
                if now < self.times[-1]:
                    # The clock went back too: a flashback, and the cut it undoes never was
                    self.valid = True
                keep = bisect_left(self.spots, at)
                del self.spots[keep:], self.times[keep:]
                while self.path and self.path[-1][0] > at:
                    self.path.pop()
        elif at > 0.05:
            self.whole = False
        if len(self.spots) < MAX_TRACE and (not self.times or now - self.times[-1] >= STEP):
            self.spots.append(at)
            self.times.append(now)
        return at

    def follow(self, road, at, x, z, steer):
        if len(road) > 1:
            (_, ax, az), (_, bx, bz) = road[-2:]
            self.steer += ((bx - ax) * (z - bz) - (bz - az) * (x - bx)) * (steer or 0)
        if not road or math.hypot(x - road[-1][1], z - road[-1][2]) >= APART:
            road.append((at, x, z))

    def wander(self, now, x, z, steer):
        """A game that never says how far along the lap the car is: the road is kept by the clock until the line."""
        while self.trail and self.trail[-1][0] >= now:
            self.trail.pop()
        if self.trail and math.hypot(x - self.trail[-1][1], z - self.trail[-1][2]) > TELEPORT:
            self.whole = False
        self.follow(self.trail, now, x, z, steer)

    def measure(self):
        """At the line, the metres driven give each point of that road its place on the lap."""
        def away(a, b):
            return math.hypot(a[1] - b[1], a[2] - b[2])
        # A race starts on the grid, before the line
        first = min(range(len(self.trail) // 10 + 1), key=lambda i: away(self.trail[i], self.trail[-1]))
        road = self.trail[first:]
        metres = list(accumulate((away(a, b) for a, b in zip(road, road[1:])), initial=0.0))
        whole = metres[-1] + away(road[-1], road[0])
        if whole > 0:
            self.path = [(m / whole, x, z) for m, (_, x, z) in zip(metres, road)]
            self.spots, self.times = [p[0] for p in self.path], [p[0] for p in road]

    def cut(self, share):
        """The stage ended here, short of the length the game gave: its places are counted again."""
        keep = bisect_right(self.spots, share)
        self.spots, self.times = [spot / share for spot in self.spots[:keep]], self.times[:keep]
        self.path = [(at / share, x, z) for at, x, z in self.path if at <= share]
        if self.path:
            self.path[-1] = 1.0, *self.path[-1][1:]


class Trace:
    def __init__(self, lap, seconds):
        self.spots, self.times, self.seconds = lap.spots, lap.times, seconds
        if self.spots[-1] < 1 and self.times[-1] < seconds:
            self.spots.append(1.0)
            self.times.append(seconds)

    def at(self, spot):
        """Seconds into the lap at this place, or None outside of what was driven."""
        i = bisect_left(self.spots, spot)
        if not 0 < i < len(self.spots):
            return self.times[0] if i == 0 and self.spots[0] - spot < 0.002 else None
        share = (spot - self.spots[i - 1]) / (self.spots[i] - self.spots[i - 1] or 1)
        return self.times[i - 1] + share * (self.times[i] - self.times[i - 1])


class Session:
    def __init__(self):
        self.lap = self.pending = self.best = self.previous = self.done = self.undo = self.over = None
        self.at = None
        self.laps, self.pace = deque(maxlen=MAX_LAPS), deque(maxlen=PACE_LAPS)
        self.used, self.spent = deque(maxlen=FUEL_LAPS), deque(maxlen=FUEL_LAPS)
        self.last_used = None
        self.sectors, self.own, self.counted = [], [], True
        self.stints, self.stint = deque(maxlen=MAX_STINTS), None
        self.clock = self.seen = 0.0

    def again(self):
        """A new start with the same car on the same track: what a lap takes and burns is still known."""
        used, spent, pace = self.used, self.spent, self.pace
        self.__init__()
        self.used, self.spent, self.pace = used, spent, pace

    def update(self, s, moment=None):
        """One sample of the game. Gives the lap that was just finished, for the drawing of the track."""
        moment = time.monotonic() if moment is None else moment
        self.clock += min(moment - self.seen, 1.0) if self.seen else 0
        self.seen, self.done = moment, None
        number, spot, now, fuel, last = s.get("lap"), s.get("spot"), s.get("time"), s.get("fuel"), s.get("last")
        energy = s.get("energy")
        if number is None:
            return None
        lap = self.lap
        if lap and number < lap.number:
            if self._rewound(number, spot, now):
                lap = self.lap
            else:
                self.again()
                self.seen, lap = moment, None
        if lap and number == lap.number and now is not None and now < 2 < (lap.clock or 0):
            # The same lap from its start again: a restart, or the run-up of a hot lap
            if last is None and lap.clean and lap.spots and lap.spots[-1] > 0.985:
                # The number of the lap never moves on a stage, so its last run ends here
                self.previous = Trace(lap, lap.times[-1])
                if self.best is None or self.previous.seconds < self.best.seconds:
                    self.best = self.previous
            lap = self._open(number, True, fuel, energy, last)
        if lap is None or number != lap.number:
            if lap and number == lap.number + 1:
                self._close(lap, fuel, energy, moment)
            lap = self._open(number, now is not None and now < 3, fuel, energy, last)
        if s.get("pit"):
            if now is not None and now < 10 or not lap.spots:
                lap.out = True
            lap.inside = True
        x, z, self.at = s.get("x"), s.get("z"), None
        if spot is not None and now is not None:
            self.at = lap.add(spot, now)
            if x is not None and (not lap.path or self.at > lap.path[-1][0]):
                lap.follow(lap.path, self.at, x, z, s.get("steer"))
        elif now is not None and x is not None:
            lap.wander(now, x, z, s.get("steer"))
        lap.valid = lap.valid and s.get("valid") is not False
        splits = s.get("splits")
        if splits is not None:
            lap.sectors = [v for v in splits if v]
        self._settle(last, moment)
        self._drive(s, fuel)
        return self.done

    def _open(self, number, whole, fuel, energy, last):
        self.lap = Lap(number, whole, fuel, energy, last)
        return self.lap

    def _rewound(self, number, spot, now):
        """A flashback over the line takes back the lap that had just been counted."""
        if not self.undo:
            return False
        lap, before, stint = self.undo
        if number != lap.number or self.lap.number != number + 1 or now is None or not 2 < now or spot is not None and spot < 0.5 or abs((lap.clock or 0) - now) > UNDO:
            return False
        vars(self).update(before)
        if lap.stint:
            lap.stint.update(stint)
        self.undo = None
        return True

    def _close(self, lap, fuel, energy, moment):
        kept = {k: v.copy() if isinstance(v, deque) else v for k, v in vars(self).items() if k not in ("clock", "seen", "undo")}
        self.undo = lap, kept, lap.stint and {"laps": lap.stint["laps"], "times": list(lap.stint["times"])}
        if len(lap.trail) > 1 and not lap.spots:
            lap.measure()
        lap.whole = lap.whole and (not lap.spots or lap.spots[-1] > 0.97)
        if fuel is not None and lap.fuel is not None and lap.fuel > fuel:
            lap.used = lap.fuel - fuel
        if energy is not None and lap.energy is not None and lap.energy > energy:
            lap.spent = lap.energy - energy
        lap.deadline = moment + LATE
        self.pending, self.done = lap, lap

    def _settle(self, last, moment):
        lap = self.pending
        if not lap:
            return
        if last is None or last == lap.before:
            if moment < lap.deadline:
                return
            if last is None or not lap.times or abs(lap.times[-1] - last) > 1:
                last = None
        self.pending = None
        if last is not None:
            # Come after the line, it was taken for the time of the lap before: the next lap must not close on it
            self.lap.before = last
        if lap.used and lap.whole and not lap.kind:
            self.last_used = lap.used
            if lap.valid and not lap.slow:
                self.used.append(lap.used)
                if lap.spent:
                    self.spent.append(lap.spent)
        if last is None:
            return
        self.laps.append([lap.number, last, int(lap.valid), lap.kind])
        rest = last - sum(lap.sectors)
        self.sectors, self.counted = [*lap.sectors, round(rest, 3)] if lap.sectors and rest > 1 else [], lap.valid
        if lap.stint:
            if not lap.stint["laps"]:
                self.stints.append(lap.stint)
            lap.stint["laps"] += 1
            if lap.clean:
                lap.stint["times"].append(last)
        if not lap.clean:
            return
        if not lap.slow:
            self.pace.append(last)
        if self.sectors and (not self.own or len(self.own) == len(self.sectors)):
            self.own = [min(a, b) for a, b in zip(self.own, self.sectors)] if self.own else list(self.sectors)
        if len(lap.spots) > 10:
            self.previous = Trace(lap, last)
            if self.best is None or last < self.best.seconds:
                self.best = self.previous

    def _drive(self, s, fuel):
        if s.get("pit"):
            self.stint = None
        elif self.stint is None:
            self.stint = {"laps": 0, "times": [], "start": self.clock, "fuel": fuel}
        if self.stint:
            self.stint["seconds"] = self.clock - self.stint["start"]
        # The lap that ends in the pits still belongs to the stint it started in
        self.lap.stint = self.lap.stint or self.stint

    def gap(self, trace, now):
        before = trace.at(self.at) if trace and self.at is not None and now is not None else None
        return None if before is None else clean(now - before, -99, 99, 2)

    def live(self, s):
        """To the best valid lap of this session, to the lap before, and the time this lap is heading for."""
        delta = self.gap(self.best, s.get("time"))
        return {"delta": delta, "delta_last": self.gap(self.previous, s.get("time")),
                "predicted": clean(self.best.seconds + delta, 1, 3599, 2) if delta is not None else None}

    @property
    def per_lap(self):
        return sum(self.used) / len(self.used) if self.used else None

    def to_go(self, race, spot):
        """Laps left in the race, the one being driven included. With a clock it is counted at your own pace, so it can be one lap off."""
        done = min(max(spot or 0, 0), 1)
        if race.get("laps") and race.get("lap"):
            return max(0.0, race["laps"] - race["lap"] + 1 - done)
        pace = sum(self.pace) / len(self.pace) if self.pace else race.get("pace")
        if race.get("time_left") is None or not pace:
            return None
        extra = race.get("extra_laps") or 0
        if race["time_left"] > 0:
            self.over = None
        elif extra and race.get("lap"):
            # The clock has run out: the extra lap comes after the lap it ended in
            self.over = self.over or race["lap"]
            extra = max(0, extra - race["lap"] + self.over)
        return max(0.0, math.ceil(race["time_left"] / pace + done) - done + extra)

    def fuel(self, f, race, spot, reserve):
        level = f.get("level") if f.get("unit") else f.get("percent")
        if level is None:
            return f
        if f.get("unit") and f.get("capacity"):
            f = {**f, "percent": clean(level / f["capacity"] * 100, 0, 100)}
        # What was burnt on your own laps beats the game's guess, which often starts from the car's file
        per_lap = self.per_lap or f.get("per_lap")
        out = {**f, "per_lap": clean(per_lap, 0, 500, 2), "last_lap": clean(self.last_used, 0, 500, 2)}
        if not per_lap:
            return out
        left, to_go = level / per_lap, self.to_go(race, spot) if race.get("session") in (None, "race") else None
        # With virtual energy the car stops at whichever runs out first
        energy = f["energy"] / (sum(self.spent) / len(self.spent)) if f.get("energy") is not None and self.spent else left
        # Litres say nothing about the energy to take on
        starved, left = energy < left and to_go is not None and energy < to_go, min(left, energy)
        out["laps"] = clean(left, 0, 999, 1)
        if to_go is not None:
            need = to_go * per_lap
            out.update(margin=clean(left - to_go, -999, 999, 1) if f.get("margin") is None else f["margin"], to_finish=clean(need, 0, 5000, 1),
                       # A game that gives its own margin is F1, where nobody refuels
                       add=None if starved or f.get("margin") is not None else clean(max(0.0, need + (reserve * per_lap if to_go else 0) - level), 0, 5000, 1))
        return out

    def splits(self, others=(), alone=False):
        """The sectors of this lap and of the last one. A lap that does not count wins no colour. Purple needs everyone's best times, so it only shows when the game gives them or you drive alone."""
        known = [min((o[i] for o in others if len(o) > i and o[i]), default=None) for i in range(3)] if others else []

        def mark(i, value, valid):
            own = self.own[i] if i < len(self.own) else None
            top = known[i] if i < len(known) else None
            if not valid:
                return "slow" if own is not None and value > own else None
            if (top is not None or alone) and value <= min(v for v in (top, own, 1e9) if v is not None):
                return "best"
            return "own" if own is None or value <= own else "slow"
        rows = [[{"time": v, "mark": mark(i, v, valid)} for i, v in enumerate(part)]
                for part, valid in ((self.lap.sectors, self.lap.valid) if self.lap else ([], True), (self.sectors, self.counted))]
        return {"now": rows[0], "last": rows[1], "best": self.own, "ideal": round(sum(self.own), 3) if self.own else None}

    def stint_list(self):
        out = []
        # A stint joins the others with its first lap
        for n, one in enumerate([*self.stints, *([self.stint] if self.stint and not self.stint["laps"] else [])], 1):
            times = one["times"]
            out.append(filled(n=n, laps=one["laps"], time=round(one.get("seconds", 0)), best=min(times, default=None),
                              average=round(sum(times) / len(times), 3) if times else None))
        return out


def behind_leader(cars, trace):
    leader = next((c for c in cars if c.get("position") == 1), None)
    if not leader or leader.get("progress") is None or leader.get("spot") is None:
        return
    front = trace.at(leader["spot"]) if trace else None
    for c in cars:
        behind = leader["progress"] - c["progress"] if c is not leader and c.get("progress") is not None else 0
        if behind >= 1:
            c["laps_down"] = int(behind)
        elif behind > 0 and front is not None and c.get("spot") is not None and (there := trace.at(c["spot"])) is not None:
            c["to_leader"] = round((front - there) % trace.seconds, 1)


def field(cars, session, length, race=False):
    """Class places and gaps on track for every car. Seconds come from how long that stretch took you, so there are none before your first whole lap."""
    me = next((c for c in cars if c.get("me")), None)
    trace = session.best or session.previous
    ranks, sizes = {}, {}
    for c in sorted((c for c in cars if c.get("position")), key=lambda c: c["position"]):
        ranks[c.get("class")] = c["class_position"] = c.get("class_position") or ranks.get(c.get("class"), 0) + 1
    for c in cars:
        sizes[c.get("class")] = sizes.get(c.get("class"), 0) + 1
    mine = me and me.get("spot")
    here = trace.at(mine) if trace and mine is not None else None
    for c in cars:
        if c is me or mine is None or c.get("spot") is None:
            continue
        away = (c["spot"] - mine + 0.5) % 1 - 0.5
        if length:
            c["metres"] = round(away * length)
        there = trace.at(c["spot"]) if here is not None else None
        if c.get("gap") is None and there is not None:
            seconds = there - here
            c["gap"] = clean(seconds + (trace.seconds if away > 0 > seconds else -trace.seconds if away < 0 < seconds else 0), -999, 999, 1)
        if c.get("progress") is not None and me.get("progress") is not None:
            # What is left without the distance on track is a whole number of laps. On the grid, a car behind the line has not lapped anyone
            c["laps_ahead"] = round(c["progress"] - me["progress"] - away) if c.get("lap") != 1 or me.get("lap") != 1 else 0
    if race:
        behind_leader(cars, trace)
    return me, sizes.get(me.get("class")) if me else None

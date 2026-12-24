"""The drawing of the track: from the game's own file when there is one, otherwise learned while you drive a clean lap."""
import math
import struct
from bisect import bisect_left

from .model import clean

MAX_POINTS = 700
MAX_FILE = 2 << 20
# Metres between the two ends of a lap, and the share of its length that may be missing or too much
GAP, GAP_SHARE, LENGTH_SHARE = 60, 0.03, 0.12
AI_HEADER, AI_POINT = struct.Struct("<4i"), struct.Struct("<4fi")


def distance(points):
    return sum(math.hypot(b[1] - a[1], b[2] - a[2]) for a, b in zip(points, points[1:]))


def simplify(points, tolerance):
    """Douglas-Peucker without recursion on [(spot, x, z)]."""
    keep, stack = {0, len(points) - 1}, [(0, len(points) - 1)]
    while stack:
        a, b = stack.pop()
        (_, ax, az), (_, bx, bz) = points[a], points[b]
        dx, dz = bx - ax, bz - az
        size = math.hypot(dx, dz)
        far, at = tolerance, None
        for i in range(a + 1, b):
            _, x, z = points[i]
            away = abs(dx * (z - az) - dz * (x - ax)) / size if size > 1 else math.hypot(x - ax, z - az)
            if away > far:
                far, at = away, i
        if at:
            keep.update((at,))
            stack += [(a, at), (at, b)]
    return [points[i] for i in sorted(keep)]


def reduce(points, limit=MAX_POINTS):
    tolerance = 0.4
    out = simplify(points, tolerance)
    while len(out) > limit:
        tolerance *= 1.6
        out = simplify(points, tolerance)
    return out


def ai_file(path):
    try:
        with open(path, "rb") as f:
            return ai_line(f.read(MAX_FILE))
    except OSError:
        return None


def corners(path):
    """[name, first spot, last spot] of each corner in the sections.ini of a track."""
    import configparser

    parser, out = configparser.ConfigParser(strict=False, interpolation=None), []
    try:
        parser.read_string(path.read_bytes()[:65536].decode("utf-8-sig", "replace"))
        for one in parser.sections()[:80]:
            name, start, end = parser[one].get("text", "").strip()[:40], parser[one].getfloat("in"), parser[one].getfloat("out")
            if name and start is not None and end is not None and 0 <= start <= 1 and 0 <= end <= 1:
                out.append([name, start, end])
    except (OSError, ValueError, configparser.Error):
        return []
    return out


def ai_line(data):
    """fast_lane.ai of Assetto Corsa: a version, the number of points, then x, y, z, the metres driven and an index for each."""
    if len(data) < 16:
        return None
    version, count, _, _ = AI_HEADER.unpack_from(data)
    if version != 7 or not 50 <= count <= (len(data) - 16) // AI_POINT.size:
        return None
    rows = [AI_POINT.unpack_from(data, 16 + i * AI_POINT.size) for i in range(count)]
    total = rows[-1][3]
    if not all(math.isfinite(v) and abs(v) < 1e6 for row in rows for v in row[:4]) or total < 100:
        return None
    return [(min(max(m / total, 0), 1), x, z) for x, _, z, m, _ in rows]


class Track:
    """An outline in metres, x to the right and y down, with the share of the lap at each point."""

    def __init__(self, points, closed, source, turn=1, sectors=()):
        self.closed, self.source, self.turn = closed, source, turn
        self.points = reduce([(s, x * turn, z) for s, x, z in points])
        self.spots = [p[0] for p in self.points]
        self.length = round(distance(self.points) + (math.hypot(self.points[0][1] - self.points[-1][1], self.points[0][2] - self.points[-1][2]) if closed else 0))
        self.sectors, self.near, self.finish = list(sectors), {}, None

    def saved(self):
        return {"points": [[round(s, 5), round(x, 1), round(z, 1)] for s, x, z in self.points], "closed": self.closed, "source": self.source, "turn": self.turn, "finish": self.finish}

    @classmethod
    def load(cls, data):
        try:
            points = [(float(s), float(x), float(z)) for s, x, z in data["points"]]
            if not 3 < len(points) <= MAX_POINTS or not all(math.isfinite(v) for p in points for v in p):
                return None
            track = cls([(s, x, z) for s, x, z in points], bool(data["closed"]), str(data["source"]))
            track.turn, track.finish = -1 if data.get("turn") == -1 else 1, clean(data.get("finish"), 100, 100000, 1)
            return track
        except (KeyError, TypeError, ValueError):
            return None

    def shape(self):
        xs, ys = [p[1] for p in self.points], [p[2] for p in self.points]
        left, top = min(xs), min(ys)
        path = "M" + "L".join(f"{x:.1f} {y:.1f}" for _, x, y in self.points) + ("Z" if self.closed else "")
        return {"box": [round(left, 1), round(top, 1), round(max(xs) - left, 1), round(max(ys) - top, 1)], "path": path,
                "points": [[round(x, 1), round(y, 1), round(s, 4)] for s, x, y in self.points]}

    def place(self, spot):
        """The point at this share of the lap, for the games that do not say where the cars are."""
        spots = self.spots
        i = bisect_left(spots, spot)
        a, b = self.points[i - 1], self.points[i % len(spots)]
        span = (b[0] - a[0]) % 1 or 1
        share = ((spot - a[0]) % 1) / span
        return a[1] + (b[1] - a[1]) * share, a[2] + (b[2] - a[2]) * share

    def spot(self, key, x, z, reach=60):
        """The share of the lap nearest to this point, looked for around the last one of the same car. None when the car is off the track, in the pits for example."""
        n = len(self.points)
        last = self.near.get(key)
        around = range(n) if last is None else range(last - 4, last + 12)
        best, found = reach * reach, None
        for i in around:
            a, b = self.points[i % n], self.points[(i + 1) % n]
            if not self.closed and i % n == n - 1:
                continue
            dx, dz = b[1] - a[1], b[2] - a[2]
            size = dx * dx + dz * dz
            share = min(max(((x - a[1]) * dx + (z - a[2]) * dz) / size, 0), 1) if size else 0
            away = (a[1] + dx * share - x) ** 2 + (a[2] + dz * share - z) ** 2
            if away < best:
                best, found = away, (i % n, (a[0] + ((b[0] - a[0]) % 1) * share) % 1)
        if found is None:
            self.near.pop(key, None)
            return None if last is None else self.spot(key, x, z, reach)
        self.near[key] = found[0]
        return found[1]


def learn(lap, length, stage=False, turn=None):
    """A Track from a finished lap, or None when the lap cannot be trusted: pits, a cut, a jump, a shape that does not close or the wrong length."""
    path = lap.path
    if not lap.clean or len(path) < 30:
        return None
    driven, ends = distance(path), math.hypot(path[0][1] - path[-1][1], path[0][2] - path[-1][2])
    if driven < 200 or not stage and ends > max(GAP, driven * GAP_SHARE):
        return None
    if length and abs(driven + (0 if stage else ends) - length) > length * LENGTH_SHARE:
        return None
    # With x to the right and y down, a right turn has a positive cross product: a game that counts the other way comes out mirrored
    return Track([(max(s, 0) if s <= 1 else 1, x, z) for s, x, z in path], not stage, "learned", turn or (-1 if lap.steer < 0 else 1))


def dead_reckoning(lap_path):
    """The points of a lap when only the speed and the compass are known: what is missing at the end is spread over the whole lap."""
    (_, ax, az), (_, bx, bz) = lap_path[0], lap_path[-1]
    n = len(lap_path) - 1
    return [(s, x - (bx - ax) * i / n, z - (bz - az) * i / n) for i, (s, x, z) in enumerate(lap_path)]

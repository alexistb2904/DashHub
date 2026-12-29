"""What every game is turned into: km/h, seconds, degrees C, psi, bar and percent. A value a game does not give is None."""
import math
import time
from pathlib import Path

from dashhub.platform import focus

LIGHTS = 15
PROBLEM_SECONDS = 60
PSI_KPA, PSI_BAR = 0.1450377, 14.50377


def clean(value, low, high, digits=0):
    # NaN fails the comparison too, and it would break the JSON sent to the screens
    if value is None or not low <= value <= high:
        return None
    return round(value, digits) if digits else round(value)


def filled(**values):
    return {k: v for k, v in values.items() if v is not None}


def pair(x, z):
    """A place on the ground, both numbers or neither."""
    x, z = clean(x, -1e5, 1e5, 2), clean(z, -1e5, 1e5, 2)
    return (x, z) if x is not None and z is not None else (None, None)


def lap_time(ms):
    return clean(ms / 1000, 1, 3599, 3)


def rev_lights(rpm, first, last):
    if rpm is None or not 0 < first < last:
        return None
    return max(0, min(LIGHTS, round((rpm - first) / (last - first) * LIGHTS)))


def celsius(fahrenheit):
    return (fahrenheit - 32) / 1.8


def percent(share):
    return clean(share * 100 if share is not None else None, -100, 100)


def gear_name(gear, reverse=-1):
    """`reverse` is the number the game uses for the reverse gear, and neutral is the next one."""
    n = gear - reverse - 1
    return None if not -1 <= n <= 20 else {-1: "R", 0: "N"}.get(n, str(n))


def process(names):
    """(name, folder, process number) of the first of these programs that runs."""
    import psutil

    for pid, name in focus.programs().items():
        if name in names:
            try:
                return name, Path(psutil.Process(pid).exe()).parent, pid
            except (psutil.Error, OSError):
                return name, None, pid
    return None, None, None


class Game:
    """One reader. `sample()` is asked at the refresh rate, everything else a few times a second and only when something shows it."""

    id = title = ""
    # "drive", "pause", "replay" or "watch" when out of the car while the race goes on
    mode = "drive"
    reckoned = stage = False
    tick = None
    hint = None
    corners = ()
    # The names of its program, to know when it is gone, and other names the same track may have been kept under
    exes, pid, aliases = (), None, ()
    # Metres to the finish of a stage, when the length the game gives is not the right one
    finish = None
    # Turns the world the right way round on the map: 1 when x goes right and y goes down, -1 when mirrored, None to find out by driving
    turn = None
    _problem = None, 0

    @property
    def problem(self):
        what, at = self._problem
        return what if time.monotonic() - at < PROBLEM_SECONDS else None

    @problem.setter
    def problem(self, what):
        self._problem = what, time.monotonic()

    def __init__(self):
        self.reset()

    def reset(self):
        """A new session, a new car or a new track."""
        self.fresh = True

    def close(self):
        pass

    def prepare(self):
        """Slow work after a reset: files and programs. Runs in a thread."""
        if self.exes and self.pid is None:
            self.pid = process(self.exes)[2]

    def running(self):
        """False when the program is gone and only its memory is left, while it is paused."""
        if self.pid is None:
            return True
        import psutil

        return psutil.pid_exists(self.pid)

    def poll(self, now):
        pass

    def sample(self):
        """gear, speed, rpm, lights, shift, throttle, brake, clutch, steer, boost, time, lap, spot (0 to 1), valid, pit, last, fuel, sector, splits, delta, x, z, g"""
        return {}

    def race(self):
        return {}

    def tyres(self):
        return {}

    def fuel(self):
        return {}

    def car(self):
        return {}

    def weather(self):
        return {}

    def cars(self):
        """Every car on track, me included, or [] when the game keeps the others to itself."""
        return []

    def raw(self):
        return {}

    def history(self):
        """[[lap, seconds, valid, "out" or "in"]] when the game keeps the list itself."""
        return None

    def sectors(self):
        """Where each sector starts, as a share of the lap."""
        return []

    def outline(self):
        """(source, points) of the track when a file of the game describes it."""
        return None


def finite(*values):
    return all(v is not None and math.isfinite(v) for v in values)

"""BeamNG.drive through its OutGauge setting. The layout is the one of the game's own lua/vehicle/protocols/outgauge.lua, it has no car name, no lap and no track."""
import math

from .layout import Layout
from .model import Game, clean, gear_name, percent

GAUGE = Layout("car@4s4 flags@8H gear@10B speed@12f rpm@16f boost@20f water@24f fuel@28f oil@36f has@40I on@44I gas@48f brake@52f clutch@56f")
# The number at the end is optional
SIZES = (92, 96)
SHIFT, HANDBRAKE, TC, ABS = 1, 4, 16, 1024


class BeamNG(Game):
    id, title = "beamng", "BeamNG.drive"
    values = None

    def feed(self, data):
        if len(data) not in SIZES or data[4:8] != b"beam":
            return False
        v = GAUGE.read(data)
        if not all(map(math.isfinite, (v["speed"], v["rpm"], v["gas"], v["brake"], v["fuel"]))):
            return False
        self.values = v
        return True

    def _light(self, bit):
        v = self.values
        return bool(v["on"] & bit) if v["has"] & bit else None

    def sample(self):
        v = self.values
        return {"gear": gear_name(v["gear"], 0), "speed": clean(abs(v["speed"]) * 3.6, 0, 1500, 1), "rpm": clean(v["rpm"], 0, 50000), "shift": self._light(SHIFT), "throttle": percent(v["gas"]),
                "brake": percent(v["brake"]), "clutch": percent(v["clutch"]), "boost": clean(v["boost"], 0.01, 10, 2), "fuel": clean(v["fuel"] * 100, 0, 100, 3)}

    def fuel(self):
        return {"percent": clean(self.values["fuel"] * 100, 0, 100, 1)}

    def car(self):
        v = self.values
        return {"water": clean(v["water"], 1, 200), "oil": clean(v["oil"], 1, 250), "tc_on": self._light(TC), "abs_on": self._light(ABS)}

    def raw(self):
        return {**self.values, "handbrake": self._light(HANDBRAKE)}

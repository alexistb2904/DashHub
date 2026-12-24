"""Forza Motorsport and Forza Horizon "Data Out", from the packet lists on support.forza.net."""
import math

from .layout import Layout
from .model import PSI_BAR, Game, celsius, clean, gear_name, percent

SLED = 232
# Where the dashboard values start: Horizon keeps 12 more bytes before them
DASH = {311: SLED, 331: SLED, 324: SLED + 12}
ENGINE = Layout("racing@0i top@8f idle@12f rpm@16f accel@20f3 slip@84f4 car@212i class@216i index@220i drive@224i cylinders@228i")
VALUES = Layout("x@0f y@4f z@8f speed@12f power@16f torque@20f heat@24f4 boost@40f fuel@44f best@52f last@56f now@60f race@64f done@68H place@70B gas@71B brake@72B clutch@73B hand@74B "
                "gear@75B steer@76b")
MORE = Layout("wear@311f4 track@327i")
NEUTRAL = 11
HORIZON_CLASSES = ("D", "C", "B", "A", "S1", "S2", "R", "X")


class Forza(Game):
    id, title = "forza", "Forza Motorsport"
    data = None

    def reset(self):
        super().reset()
        self.data = None

    def feed(self, data):
        if len(data) not in DASH:
            if len(data) == SLED and data[:4] in (b"\0\0\0\0", b"\1\0\0\0"):
                self.problem = "sled"
            return False
        engine = ENGINE.read(data)
        if engine["racing"] != 1 or not 0 < engine["top"] < 50000:
            return False
        self.problem, self.data = None, data
        horizon = len(data) == 324
        self.id, self.title = ("horizon", "Forza Horizon") if horizon else ("forza", "Forza Motorsport")
        self.engine, self.values = engine, VALUES.read(data, DASH[len(data)])
        self.more = MORE.read(data) if len(data) == 331 else {}
        return True

    def _lap(self):
        v = self.values
        # Free roam has no laps: the clock of the lap never starts
        return v["done"] + 1 if clean(v["now"], 0.01, 1e6) is not None or clean(v["last"], 1, 3599) else None

    def sample(self):
        e, v = self.engine, self.values
        here = math.isfinite(v["x"]) and math.isfinite(v["z"])
        return {"gear": "R" if v["gear"] == 0 else "N" if v["gear"] == NEUTRAL else gear_name(v["gear"]) if v["gear"] < NEUTRAL else None, "speed": clean(abs(v["speed"]) * 3.6, 0, 1000, 1),
                "rpm": clean(e["rpm"], 0, 50000), "throttle": percent(v["gas"] / 255), "brake": percent(v["brake"] / 255), "clutch": percent(v["clutch"] / 255), "steer": percent(v["steer"] / 127),
                "boost": clean(v["boost"] / PSI_BAR, 0.01, 10, 2), "time": clean(v["now"], 0.01, 3599, 3), "lap": self._lap(), "last": clean(v["last"], 1, 3599, 3), "fuel": clean(v["fuel"] * 100, 0, 100, 3),
                "x": round(v["x"], 2) if here else None, "z": round(v["z"], 2) if here else None,
                "g": [clean(a / 9.80665, -50, 50, 2) for a in (e["accel"][0], e["accel"][2], e["accel"][1])]}

    def race(self):
        e, v = self.engine, self.values
        horizon = self.id == "horizon"
        track = self.more.get("track")
        # Horizon 6 put its R class where X was in Horizon 4 and 5, and X has one index only
        rank = 7 if e["index"] == 999 else e["class"]
        return {"car_id": str(e["car"]) if e["car"] > 0 else None, "car_class": f"{HORIZON_CLASSES[rank]} {e['index']}" if horizon and 0 <= rank < len(HORIZON_CLASSES) else None,
                "track_id": str(track) if track else None, "position": v["place"] or None, "lap": self._lap(), "last": clean(v["last"], 1, 3599, 3), "best": clean(v["best"], 1, 3599, 3)}

    def tyres(self):
        wear = self.more.get("wear") or [None] * 4
        return {"wheels": [{"temp": clean(celsius(t), -50, 500), "wear": clean(w * 100, 0, 100) if w is not None else None} for t, w in zip(self.values["heat"], wear)]}

    def fuel(self):
        return {"percent": clean(self.values["fuel"] * 100, 0, 100, 1)}

    def car(self):
        return {"max_rpm": clean(self.engine["top"], 500, 50000), "power": clean(self.values["power"] / 1000, 0, 5000), "torque": clean(self.values["torque"], 0, 9000)}

    def raw(self):
        return {**self.engine, **self.values, **self.more}

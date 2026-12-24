"""What Assetto Corsa Competizione keeps outside of its shared memory: readable names, the brake bias shown on the dash of each car,
and the other drivers, from the broadcasting service of the game (protocol 4 of Kunos' broadcasting SDK)."""
import contextlib
import json
import os
import socket
import struct
from pathlib import Path

from .model import clean, filled, lap_time

# id: (number in the broadcasting service, name, what the dash of the car adds to the brake bias in memory)
CARS = {
    "porsche_991_gt3_r": (0, "Porsche 911 GT3 R", -21), "mercedes_amg_gt3": (1, "Mercedes-AMG GT3", -14), "ferrari_488_gt3": (2, "Ferrari 488 GT3", -17),
    "audi_r8_lms": (3, "Audi R8 LMS", -14), "lamborghini_huracan_gt3": (4, "Lamborghini Huracán GT3", -14), "mclaren_650s_gt3": (5, "McLaren 650S GT3", -17),
    "nissan_gt_r_gt3_2018": (6, "Nissan GT-R Nismo GT3 2018", -15), "bmw_m6_gt3": (7, "BMW M6 GT3", -15), "bentley_continental_gt3_2018": (8, "Bentley Continental GT3 2018", -7),
    "porsche_991ii_gt3_cup": (9, "Porsche 911 II GT3 Cup", -5), "nissan_gt_r_gt3_2017": (10, "Nissan GT-R Nismo GT3 2015", -15),
    "bentley_continental_gt3_2016": (11, "Bentley Continental GT3 2015", -7), "amr_v12_vantage_gt3": (12, "Aston Martin V12 Vantage GT3", -7),
    "lamborghini_gallardo_rex": (13, "Lamborghini Gallardo R-EX", -14), "jaguar_g3": (14, "Emil Frey Jaguar G3", -7), "lexus_rc_f_gt3": (15, "Lexus RC F GT3", -14),
    "lamborghini_huracan_gt3_evo": (16, "Lamborghini Huracán GT3 Evo", -14), "honda_nsx_gt3": (17, "Honda NSX GT3", -14), "lamborghini_huracan_st": (18, "Lamborghini Huracán ST", -14),
    "audi_r8_lms_evo": (19, "Audi R8 LMS Evo", -14), "amr_v8_vantage_gt3": (20, "Aston Martin V8 Vantage GT3", -7), "honda_nsx_gt3_evo": (21, "Honda NSX GT3 Evo", -14),
    "mclaren_720s_gt3": (22, "McLaren 720S GT3", -17), "porsche_991ii_gt3_r": (23, "Porsche 911 II GT3 R", -21), "ferrari_488_gt3_evo": (24, "Ferrari 488 GT3 Evo", -17),
    "mercedes_amg_gt3_evo": (25, "Mercedes-AMG GT3 2020", -14), "ferrari_488_challenge_evo": (26, "Ferrari 488 Challenge Evo", -13), "bmw_m2_cs_racing": (27, "BMW M2 CS Racing", -17),
    "porsche_992_gt3_cup": (28, "Porsche 911 GT3 Cup (992)", -5), "lamborghini_huracan_st_evo2": (29, "Lamborghini Huracán ST Evo2", -14), "bmw_m4_gt3": (30, "BMW M4 GT3", -14),
    "audi_r8_lms_evo_ii": (31, "Audi R8 LMS Evo II", -14), "ferrari_296_gt3": (32, "Ferrari 296 GT3", -5), "lamborghini_huracan_gt3_evo2": (33, "Lamborghini Huracán GT3 Evo2", -14),
    "porsche_992_gt3_r": (34, "Porsche 911 GT3 R (992)", -21), "mclaren_720s_gt3_evo": (35, "McLaren 720S GT3 Evo", -17), "ford_mustang_gt3": (36, "Ford Mustang GT3", -14),
    "alpine_a110_gt4": (50, "Alpine A110 GT4", -15), "amr_v8_vantage_gt4": (51, "Aston Martin V8 Vantage GT4", -20), "audi_r8_gt4": (52, "Audi R8 LMS GT4", -15),
    "bmw_m4_gt4": (53, "BMW M4 GT4", -22), "chevrolet_camaro_gt4r": (55, "Chevrolet Camaro GT4.R", -18), "ginetta_g55_gt4": (56, "Ginetta G55 GT4", -18),
    "ktm_xbow_gt4": (57, "KTM X-Bow GT4", -20), "maserati_mc_gt4": (58, "Maserati GranTurismo MC GT4", -15), "mclaren_570s_gt4": (59, "McLaren 570S GT4", -9),
    "mercedes_amg_gt4": (60, "Mercedes-AMG GT4", -20), "porsche_718_cayman_gt4_mr": (61, "Porsche 718 Cayman GT4 Clubsport", -20), "audi_r8_lms_gt2": (80, "Audi R8 LMS GT2", -15),
    "ktm_xbow_gt2": (82, "KTM X-Bow GT2", -20), "maserati_mc20_gt2": (83, "Maserati MC20 GT2", -5), "mercedes_amg_gt2": (84, "Mercedes-AMG GT2", -10),
    "porsche_991_gt2_rs_mr": (85, "Porsche 911 GT2 RS CS Evo", -5), "porsche_935": (86, "Porsche 935", -5),
}
MODELS = {number: (cid, name) for cid, (number, name, _) in CARS.items()}
CLASSES = {"audi_r8_lms": "GT3", "audi_r8_lms_evo": "GT3", "audi_r8_lms_evo_ii": "GT3", "jaguar_g3": "GT3", "lamborghini_gallardo_rex": "GT3", "porsche_935": "GT2",
           "porsche_991ii_gt3_cup": "Cup", "porsche_992_gt3_cup": "Cup", "lamborghini_huracan_st": "ST", "lamborghini_huracan_st_evo2": "ST", "ferrari_488_challenge_evo": "CHL",
           "bmw_m2_cs_racing": "TCX"}
COLORS = {"GT3": "#e8e8e8", "GT4": "#3f8cff", "GT2": "#ff5a4d", "Cup": "#ffb02e", "ST": "#c9e265", "CHL": "#d18cff", "TCX": "#39c6c0"}
TRACKS = {
    "barcelona": ("Barcelona", 4655), "brands_hatch": ("Brands Hatch", 3908), "cota": ("Circuit of the Americas", 5513), "donington": ("Donington Park", 4020),
    "hungaroring": ("Hungaroring", 4381), "imola": ("Imola", 4959), "indianapolis": ("Indianapolis", 4167), "kyalami": ("Kyalami", 4522), "laguna_seca": ("Laguna Seca", 3602),
    "misano": ("Misano", 4226), "monza": ("Monza", 5793), "mount_panorama": ("Mount Panorama", 6213), "nurburgring_24h": ("Nürburgring 24h", 25378), "nurburgring": ("Nürburgring", 5137),
    "oulton_park": ("Oulton Park", 4307), "paul_ricard": ("Paul Ricard", 5770), "red_bull_ring": ("Red Bull Ring", 4318), "silverstone": ("Silverstone", 5891),
    "snetterton": ("Snetterton", 4779), "spa": ("Spa-Francorchamps", 7004), "suzuka": ("Suzuka", 5807), "valencia": ("Valencia", 4005), "watkins_glen": ("Watkins Glen", 5552),
    "zandvoort": ("Zandvoort", 4252), "zolder": ("Zolder", 4011),
}
CONFIG = Path("Assetto Corsa Competizione", "Config", "broadcasting.json")
VERSION, EVERY_MS = 4, 100
NO_TIME = 0x7FFFFFFF
RETRY, SILENCE, LIST_EVERY = 5.0, 5.0, 2.0
MAX_PACKET, MAX_DRAIN, MAX_CARS, MAX_TEXT = 4096, 300, 120, 200


def class_of(cid):
    return CLASSES.get(cid) or next((c.upper() for c in ("gt4", "gt3", "gt2") if c in cid), None)


def names(car, place):
    _, name, _ = CARS.get(car, (0, None, 0))
    label, length = TRACKS.get(place.lower(), (None, None))
    return filled(car=name, car_class=class_of(car), track=label, length=length)


def bias(car, value):
    """None for a car that is not in the list: its number would not be the one of its dash."""
    offset = CARS.get(car, (0, None, None))[2]
    return clean(value * 100 + offset, 20, 90, 1) if offset is not None else None


def documents():
    if os.name != "nt":
        return Path.home() / "Documents"
    import winreg

    with contextlib.suppress(OSError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
        return Path(os.path.expandvars(winreg.QueryValueEx(key, "Personal")[0]))
    return Path.home() / "Documents"


def settings(path=None):
    """(port, password) of broadcasting.json. The port is 0 until the player picks one."""
    try:
        raw = (path or documents() / CONFIG).read_bytes()[:65536]
        data = json.loads(raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-16-le") if raw[1:2] == b"\0" else raw.decode("utf-8-sig"))
        # The game writes the key with its first spelling
        port = int(data.get("updListenerPort") or data.get("udpListenerPort") or 0)
        return (port if 1024 <= port < 65536 else 0), str(data.get("connectionPassword") or "")[:100]
    except (OSError, ValueError, TypeError, AttributeError):
        return 0, ""


def connect():
    port, password = settings()
    return Broadcast(port, password)


class Reader:
    def __init__(self, data):
        self.data, self.at = data, 0

    def __call__(self, form):
        s = struct.Struct("<" + form)
        values = s.unpack_from(self.data, self.at)
        self.at += s.size
        return values[0] if len(values) == 1 else values

    def text(self):
        size = self("H")
        if size > len(self.data) - self.at:
            raise struct.error("text past the end")
        raw, self.at = self.data[self.at:self.at + size], self.at + size
        return "".join(c for c in raw.decode("utf-8", "replace") if c.isprintable())[:MAX_TEXT]

    def lap(self):
        ms, _, _, count = self("iHHB")
        splits = [self("i") for _ in range(count)]
        invalid, _, out, inside = self("4B")
        return {"time": lap_time(ms) if 0 < ms < NO_TIME else None, "splits": [round(v / 1000, 3) for v in splits if 0 < v < NO_TIME], "valid": not invalid, "out": bool(out),
                "in": bool(inside)}


def text(value):
    raw = value.encode()
    return struct.pack("<H", len(raw)) + raw


class Broadcast:
    def __init__(self, port, password):
        self.port, self.password = port, password
        self.sock = self.connection = self.refused = None
        self.cars, self.entries = {}, {}
        self.asked = self.heard = self.listed = 0.0
        self.track = None

    @property
    def problem(self):
        return "acc_port" if not self.port else "acc_password" if self.refused else None

    def close(self):
        if self.sock:
            if self.connection is not None:
                self._send(b"\x09")
            self.sock.close()
        self.sock = self.connection = None
        self.cars, self.entries = {}, {}

    def _send(self, data):
        with contextlib.suppress(OSError):
            self.sock.send(data)

    def poll(self, now):
        if not self.port or self.refused:
            return
        if self.sock is None:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sock.setblocking(False)
            # Connected: only the game on this PC is heard
            self.sock.connect(("127.0.0.1", self.port))
        if now - self.heard > SILENCE and now - self.asked > RETRY:
            self.asked, self.connection = now, None
            self._send(bytes([1, VERSION]) + text("DashHub") + text(self.password) + struct.pack("<i", EVERY_MS) + text(""))
        for _ in range(MAX_DRAIN):
            try:
                data = self.sock.recv(MAX_PACKET)
            except BlockingIOError:
                break
            except OSError:
                # Windows says here that nothing listens on the port yet
                break
            self.heard = now
            with contextlib.suppress(struct.error, IndexError):
                self.feed(data, now)

    def feed(self, data, now=0.0):
        r = Reader(data)
        kind = r("B")
        if kind == 1:
            self.connection, good = r("iB")
            if not good:
                self.refused = True
                return
            self._ask(now)
        elif kind == 4:
            _, count = r("iH")
            wanted = {r("H") for _ in range(min(count, MAX_CARS))}
            self.entries = {k: v for k, v in self.entries.items() if k in wanted}
            self.cars = {k: v for k, v in self.cars.items() if k in wanted}
        elif kind == 5:
            _, name, number, metres = r("i"), r.text(), r("i"), r("i")
            self.track = name, number, clean(metres, 100, 100000)
        elif kind == 6 and len(self.entries) < MAX_CARS:
            one, model = r("HB")
            team, number, cup, current, _, count = r.text(), *r("iBBHB")
            drivers = [(r.text(), r.text(), r.text(), r("BH"))[:3] for _ in range(min(count, 12))]
            cid, name = MODELS.get(model, (None, None))
            self.entries[one] = {"car": name, "class": class_of(cid) if cid else None, "number": number if 0 <= number < 10000 else None, "team": team or None,
                                 "drivers": [(" ".join(filter(None, (first, last))), short) for first, last, short in drivers], "current": current}
        elif kind == 3:
            self._car(r, now)

    def _ask(self, now):
        self.listed = now
        if self.sock and self.connection is not None:
            for what in (10, 11):
                self._send(bytes([what]) + struct.pack("<i", self.connection))

    def _car(self, r, now):
        one, driver, _, _, _, _, _, where, _, place, _, _, spot, laps, _ = r("HHBBfffBHHHHfHi")
        best, last, _ = r.lap(), r.lap(), r.lap()
        entry = self.entries.get(one)
        if entry is None:
            if now - self.listed > LIST_EVERY:
                self._ask(now)
            entry = {}
        if one not in self.cars and len(self.cars) >= MAX_CARS:
            return
        drivers = entry.get("drivers") or []
        name, short = drivers[driver] if driver < len(drivers) else (None, None)
        spot = clean(spot, 0, 1, 5)
        self.cars[one] = {"number": entry.get("number"), "driver": name, "short": short or None, "car": entry.get("car"), "class": entry.get("class"),
                          "color": COLORS.get(entry.get("class")), "position": clean(place, 1, 200), "lap": laps + 1, "spot": spot, "progress": laps + (spot or 0),
                          "pit": where in (2, 3, 4), "last": last["time"], "best": best["time"], "best_sectors": best["splits"]}

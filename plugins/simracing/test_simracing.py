import asyncio
import ctypes
import importlib.util
import json
import math
import mmap
import os
import re
import socket
import struct
import sys
import tempfile
import time
from pathlib import Path

import psutil

HERE = Path(__file__).resolve().parent
os.environ["DASHHUB_DATA"] = str(Path(tempfile.mkdtemp()).resolve())
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
spec = importlib.util.spec_from_file_location("simracing_test_pkg", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)
from simracing_test_pkg import acc, assetto, beamng, dirt, evo, f1, iracing, layout, lmu, madness, model, parts, raceroom, session as sessions, track  # noqa: E402
from simracing_test_pkg.demo import Demo  # noqa: E402
from simracing_test_pkg.session import Session, field  # noqa: E402
from simracing_test_pkg.forza import Forza  # noqa: E402

ME = 3
acc_settings = acc.settings


def header(kind, version, session=77):
    return struct.pack("<HBBBBBQfIIBB", version, version % 100, 1, 0, 1, kind, session, 1.0, 5, 5, ME, 255)


def f1_packets(version=2025, lap=4, now=41250, spot=2500.0, last=92366, limiter=0, own=0, safety=0, gear=7, fuel=40.0, session=77, paused=0):
    cars = f1.CARS[version]
    late = version == 2026

    def cars_of(kind, mine, tail=0):
        return header(kind, version, session) + b"\xff" * len(mine) * ME + mine + b"\0" * len(mine) * (cars - ME - 1) + b"\0" * tail

    gaps = struct.pack("<HBHB", 1300, 0, 9000, 0) if version > 2023 else struct.pack("<HH", 1300, 9000)
    lap_row = (struct.pack("<IIHBHB", last, now, 30000, 0, 31000, 0) + gaps + struct.pack("<fff", spot, 9000.0, 0.0)
               + bytes([4, lap, 0, 1, 1, 0, 0, 0, 0, 0, 0, 6, 1, 2, 0]) + struct.pack("<HHB", 0, 0, 0) + (struct.pack("<fB", 300.0, 1) if version > 2023 else b""))
    engine = struct.pack("<B" if late else "<H", 95)
    car = struct.pack("<HfffBbHBBH4H4B4B", 287, 1.0, 0.0, 0.0, 0, gear, 11240, 1, 80, 0, 500, 500, 500, 500, 90, 91, 92, 93, 100, 101, 102, 103) + engine + struct.pack("<4f4B", 21.0, 21.1, 23.0, 23.1, 0, 0, 0, 0)
    status = (struct.pack("<BBBBBfffHHBBHBBBb", 0, 0, 1, 55, limiter, fuel, 110.0, 0.42, 13000, 4000, 8, 1, 0, 18, 17, 9, own) + struct.pack("<fffB", 1.0, 1.0, 2_000_000.0, 1)
              + struct.pack("<4f" if late else "<3f", *[0.0] * (4 if late else 3)) + b"\0")
    damage = struct.pack("<4f", 40.4, 41.0, 30.0, 31.0) + bytes(26 if version < 2025 else 30)
    past = b"".join(struct.pack("<IHBHBHBB", t, 0, 0, 0, 0, 0, 0, v) for t, v in ((93412, 15), (91000, 14), (92366, 15))) + bytes(14 * 97)
    history = header(11, version, session) + bytes([ME, 3, 1, 3, 1, 1, 1]) + past + bytes(24)
    zones = bytes(105)
    race = header(1, version, session) + struct.pack("<BbbBHBbBHHBBBBBB", 0, 30, 25, 27, 5000, 15, 5, 0, 0, 0, 80, paused, 0, 0, 0, 0) + zones + bytes([safety]) + bytes(600)
    race = race[:745] + struct.pack("<2f", 1700.0, 3400.0) if version > 2023 else race
    row = {2023: lambda n, name: struct.pack("<7B48s3B", 0, 1, 2, 8, 0, 4, 5, name, 1, 1, 0), 2024: lambda n, name: struct.pack("<7B48s2BHB", 0, 1, 2, 8, 0, 4, 5, name, 1, 1, 0, 0),
           2025: lambda n, name: struct.pack("<7B32s2BHBB12x", 0, 1, 2, 8, 0, 4, 5, name, 1, 1, 0, 0, 0), 2026: lambda n, name: struct.pack("<BHHH3B32s2BHBB12x", 0, 1, 2, 8, 0, 4, 5, name, 1, 1, 0, 0, 0)}[version]
    people = header(4, version, session) + bytes([20]) + b"".join(row(n, f"Driver {n}".encode()) for n in range(cars))
    # The car points to -z and its right is +x: with y down on the map, nothing is mirrored
    motion = struct.pack("<6f6h", 120.5, 3.0, -340.25, 0, 0, -80.0, 0, 0, -32767, 32767, 0, 0) + (struct.pack("<3h3f", 1200, -500, 1000, 0, 0, 0) if late else struct.pack("<6f", 1.2, -0.5, 1.0, 0, 0, 0))
    return [race, cars_of(2, lap_row, 2), people, cars_of(6, car, 3), cars_of(7, status), cars_of(10, damage), history, cars_of(0, motion)]


def forza_packet(size, gear=4, speed=50.0, lap=2, last=81.5, fuel=0.5, racing=1, rpm=7000.0):
    out = bytearray(size)
    struct.pack_into("<iIfff", out, 0, racing, 1, 8000.0, 900.0, rpm)
    struct.pack_into("<3i", out, 212, 2543, 3, 800)
    if size > 232:
        at = 244 if size == 324 else 232
        struct.pack_into("<17f", out, at, 1, 2, 3, speed, 0, 0, 212.0, 212.0, 230.0, 230.0, 0, fuel, 5000.0, 80.25, last, 12.34, 200.0)
        struct.pack_into("<HBBBBBBbbb", out, at + 68, lap, 5, 255, 0, 0, 0, gear, 0, 0, 0)
    if size == 331:
        struct.pack_into("<4f", out, 311, 0.1, 0.1, 0.25, 0.25)
        struct.pack_into("<i", out, 327, 37)
    return bytes(out)


def page(fields):
    """A Kunos page written from the fields of the documentation, so the offsets of the reader are checked and not repeated."""
    kinds = {"i": ctypes.c_int32, "f": ctypes.c_float}

    def kind(text):
        base = ctypes.c_uint16 * int(text[1:]) if text[0] == "w" else kinds[text[0]]
        for n in text[1:].split("x") if text[0] != "w" and text[1:] else ():
            base = base * int(n)
        return base
    return type("Page", (ctypes.Structure,), {"_pack_": 4, **({"_layout_": "ms"} if sys.version_info >= (3, 14) else {}),
                                              "_fields_": [(n, kind(k)) for n, k in (f.split(":") for f in fields.split())]})


Physics = page("packetId:i gas:f brake:f fuel:f gear:i rpm:i steer:f speed:f velocity:f3 accG:f3 slip:f4 load:f4 pressure:f4 angular:f4 wear:f4 dirty:f4 core:f4 camber:f4 "
               "travel:f4 drs:f tc:f heading:f pitch:f roll:f cg:f damage:f5 out:i limiter:i abs:f kers:f kersIn:f auto:i ride:f2 turbo:f ballast:f density:f air:f road:f "
               "local:f3 ff:f meter:f engineBrake:i ersRecovery:i ersPower:i ersHeat:i ersCharging:i kersKJ:f drsAvailable:i drsEnabled:i brakes:f4 clutch:f tI:f4 tM:f4 tO:f4 ai:i "
               "contact:f12 normal:f12 facing:f12 bias:f localVelocity:f3")
HEAD = ("packetId:i status:i session:i current:w15 lastText:w15 bestText:w15 split:w15 done:i position:i now:i last:i best:i left:f distance:f inPit:i sector:i lastSector:i "
        "laps:i compound:w33 replay:f spot:f ")
AcGraphics = page(HEAD + "coordinates:f3 penaltyTime:f flag:i ideal:i pitLane:i grip:f mandatory:i")
AccGraphics = page(HEAD + "cars:i coordinates:f180 ids:i60 player:i penaltyTime:f flag:i penalty:i ideal:i pitLane:i grip:f mandatory:i wind:f windFrom:f setup:i display:i display2:i "
                   "tc:i tcCut:i map:i abs:i fuelLap:f rain:i flashing:i lights:i exhaust:f wiper:i stintTotal:i stintLeft:i rainTyres:i sessionIndex:i usedFuel:f deltaText:w15 delta:i "
                   "estimatedText:w15 estimated:i deltaPositive:i iSplit:i valid:i fuelLaps:f trackStatus:w33 missingPits:i clock:f left_:i right_:i yellow:i yellow1:i yellow2:i yellow3:i "
                   "white:i green:i checkered:i red:i mfdSet:i mfdFuel:f mfdPressure:f4 gripStatus:i rainNow:i rain10:i rain30:i tyreSet:i strategySet:i gapAhead:i gapBehind:i")
Static = page("smVersion:w15 acVersion:w15 sessions:i cars:i car:w33 track:w33 name:w33 surname:w33 nick:w33 sectors:i torque:f power:f maxRpm:i maxFuel:f suspension:f4 radius:f4 turbo:f "
              "old1:f old2:f penalties:i fuelRate:f tyreRate:f damageRate:f blankets:f stability:f autoClutch:i autoBlip:i hasDRS:i hasERS:i hasKERS:i kersMax:f brakeSettings:i ersPowers:i "
              "spline:f layout:w33 ersMax:f timed:i extra:i skin:w33 reversed_:i pitStart:i pitEnd:i online:i dry:w33 wet:w33")


def words(text, size=33):
    return (ctypes.c_uint16 * size)(*text.encode("utf-16-le")[::2])


def test_model():
    assert model.clean(math.nan, 0, 9) is None and model.clean(math.inf, 0, 9) is None and model.clean(4.26, 0, 9, 1) == 4.3
    assert model.rev_lights(8000, 8000, 10000) == 0 and model.rev_lights(12000, 8000, 10000) == 15 and model.rev_lights(5, 0, 0) is None
    assert [model.gear_name(n, 0) for n in (0, 1, 2, 9, 99)] == ["R", "N", "1", "8", None]
    me = psutil.Process().name().lower()
    assert model.process({me, "no such game"})[0] == me and model.process({"no such game"}) == (None, None, None)
    spec = layout.Layout("name@4u3 count@0i place@12f2")
    assert spec.read(struct.pack("<i6s2x2f", 7, "ab".encode("utf-16-le"), 1.5, 2.5)) == {"count": 7, "name": "ab", "place": (1.5, 2.5)}
    try:
        layout.Layout("a@0i b@2i")
        raise SystemExit("overlapping fields went through")
    except ValueError:
        pass
    assert parts.needs(json.dumps({"type": "simracing.map", "text": "{simracing_weather.air}"})) == {"track", "spots", "cars", "weather"}
    assert parts.tidy({"a": [math.nan, 1.23456789], "b": True}) == {"a": [None, 1.2346], "b": True}


def lap_of(session, number, seconds, moment, last=None, steps=200, fuel=50.0, burn=2.0, start=0, end=None, late=0, before=100, **more):
    """One lap at a steady speed. `late` samples pass after the line before the game counts the lap."""
    done = None
    for i in range(start, steps if end is None else end):
        spot = i / steps
        sample = {"lap": number, "spot": spot, "time": spot * seconds, "last": last, "fuel": fuel - burn * spot, **more}
        if i < late:
            sample.update(lap=number - 1, time=before + spot * seconds)
        done = session.update(sample, moment + spot * seconds) or done
    return done


def test_session():
    s = Session()
    lap_of(s, 1, 100, 0, late=2)
    lap_of(s, 2, 90, 100, last=100.0, fuel=48, late=1)
    assert s.best.seconds == 100.0 and s.laps[0] == [1, 100.0, 1, None] and abs(s.per_lap - 2) < 0.02, "the lap counter may move just after the line"
    lap_of(s, 3, 91.8, 190, last=90.0, fuel=46, end=101)
    assert s.best.seconds == 90.0 and abs(s.live({"time": 45.9})["delta"] - 0.9) < 0.05 and abs(s.live({"time": 45.9})["predicted"] - 90.9) < 0.05
    assert abs(s.live({"time": 45.9})["delta_last"] - 0.9) < 0.05
    s.update({"lap": 3, "spot": 0.25, "time": 23.0, "last": 90.0, "fuel": 45.5}, 236.0)
    assert s.lap.spots[-1] == 0.25 and s.lap.times[-1] == 23.0, "a flashback forgets what came after"

    s = Session()
    lap_of(s, 1, 100, 0)
    lap_of(s, 2, 80, 100, last=100.0, fuel=48, valid=False)
    lap_of(s, 3, 95, 180, last=80.0, fuel=46, burn=1.0)
    lap_of(s, 4, 95, 275, last=95.0, fuel=45, end=40)
    assert s.laps[1] == [2, 80.0, 0, None] and s.best.seconds == 95.0, "a lap with a cut is no reference"
    assert list(s.used) == [2.0, 1.0], "and its fuel does not count either"

    s = Session()
    lap_of(s, 1, 100, 0, end=190, pit=False)
    lap_of(s, 1, 100, 0, start=190, pit=True)
    lap_of(s, 2, 130, 100, last=100.0, end=20, pit=True)
    lap_of(s, 2, 130, 100, last=100.0, start=20, fuel=80, burn=9)
    lap_of(s, 3, 90, 230, last=130.0, fuel=71, end=5)
    assert [lap[3] for lap in s.laps] == ["in", "out"] and s.best is None and s.per_lap is None and not s.pace
    assert [(one["n"], one["laps"]) for one in s.stint_list()] == [(1, 1), (2, 1)], "the lap that ends in the pits belongs to the stint it started in"

    s = Session()
    lap_of(s, 1, 100, 0, end=100)
    s.update({"lap": 1, "spot": 0.9, "time": 51, "last": None}, 51)
    lap_of(s, 1, 100, 0, start=181)
    lap_of(s, 2, 100, 100, last=100.0, end=3)
    assert s.best is None and s.laps, "a jump to the pits is no lap to compare with"
    s.update({"lap": 1, "spot": 0.0, "time": 0.0, "last": None}, 500)
    assert not s.laps and s.best is None, "a new session starts empty"

    s = Session()
    lap_of(s, 1, 100, 0, start=20)
    lap_of(s, 2, 100, 100, last=99.0, end=30)
    assert s.best is None and s.laps[0][1] == 99.0, "DashHub opened in the middle of a lap: the time counts, the trace does not"
    lap_of(s, 2, 100, 100, last=99.0, start=30)
    s.update({"lap": 3, "spot": 0.01, "time": 1.0, "last": 99.0}, 201)
    assert len(s.laps) == 1, "the time of the lap has not come yet"
    s.update({"lap": 3, "spot": 0.04, "time": 4.0, "last": 98.5}, 203)
    assert s.laps[1][1] == 98.5

    s.pace.clear()
    s.pace.append(100.0)
    s.used.clear()
    s.used.append(2.0)
    fuel = s.fuel({"level": 20.0, "unit": "L", "capacity": 100}, {"laps": 20, "lap": 6, "session": "race"}, 0.5, 1)
    assert fuel["laps"] == 10.0 and fuel["to_finish"] == 29.0 and fuel["margin"] == -4.5 and fuel["add"] == 11.0 and fuel["percent"] == 20, fuel
    assert s.to_go({"time_left": 250}, 0.75) == 3.25, "the lap that is running when the clock ends is driven to the line"
    assert s.fuel({"level": 20.0, "unit": "L"}, {"session": "practice", "laps": 5, "lap": 1}, 0.5, 1).get("add") is None

    s.spent.append(10.0)
    short = s.fuel({"level": 60.0, "unit": "L", "energy": 40.0}, {"laps": 20, "lap": 6, "session": "race"}, 0.5, 1)
    assert short["laps"] == 4.0 and short["margin"] == -10.5 and short["add"] is None, "litres would not bring the energy back"
    assert s.fuel({"level": 4.0, "unit": "L", "energy": 90.0}, {"laps": 20, "lap": 6, "session": "race"}, 0.5, 1)["laps"] == 2.0, "and the fuel can still be the first to run out"

    s.own, s.sectors, s.lap.sectors = [30.0, 40.0, 28.5], [30.5, 40.0, 28.9], [29.9]
    marks = s.splits()
    assert [m["mark"] for m in marks["last"]] == ["slow", "own", "slow"] and marks["now"][0]["mark"] == "own" and marks["ideal"] == 98.5
    assert s.splits([[29.95, 39.0, 28.0]])["now"][0]["mark"] == "best" and s.splits([[29.0, 39.0, 28.0]])["now"][0]["mark"] == "own"

    s = Session()
    lap_of(s, 1, 100, 0)
    lap_of(s, 2, 100, 100, last=100.0, end=20)
    cars = [{"id": 1, "me": True, "spot": 0.02, "class": "GT4", "position": 5, "progress": 3.02}, {"id": 2, "spot": 0.99, "class": "GT3", "position": 2, "progress": 4.99},
            {"id": 3, "spot": 0.07, "class": "GT4", "position": 3, "progress": 3.07}]
    me, mates = field(cars, s, 5000)
    assert me["class_position"] == 2 and mates == 2 and cars[1]["class_position"] == 1
    assert cars[1]["gap"] == -3.0 and cars[1]["metres"] == -150 and cars[1]["laps_ahead"] == 2 and cars[2]["gap"] == 5.0 and cars[2]["laps_ahead"] == 0, cars

    cars = [{"id": 1, "position": 1, "spot": 0.05, "progress": 5.05}, {"id": 2, "me": True, "position": 2, "spot": 0.95, "progress": 4.95},
            {"id": 3, "position": 3, "spot": 0.9, "progress": 2.9}, {"id": 4, "position": 4, "spot": None}]
    field(cars, s, 5000, True)
    assert [(c.get("to_leader"), c.get("laps_down")) for c in cars] == [(None, None), (10.0, None), (None, 2), (None, None)], cars


def test_late_times():
    """Four laps of different length, their time coming on the line or after it."""
    laps = (100, 92, 95, 93, 90)
    for late in (0, 0.1, 1, 2.5):
        s, moment = Session(), 0.0
        for n, seconds in enumerate(laps, 1):
            for i in range(200):
                now = i / 200 * seconds
                given = laps[n - 2] if n > 1 and now >= late else laps[n - 3] if n > 2 else None
                s.update({"lap": n, "spot": i / 200, "time": now, "last": given and float(given)}, moment + now)
            moment += seconds
        assert [lap[1] for lap in s.laps] == [100, 92, 95, 93] and s.best.seconds == 92, (late, s.laps)


def test_neutral_and_flashback():
    s = Session()
    for n in range(1, 9):
        lap_of(s, n, 90 if n < 5 else 170, n * 200, last=None if n == 1 else 90.0 + (n - 1) / 100 if n < 6 else 170.0 + n, fuel=100 - n * 3, burn=3.0 if n < 5 else 1.4)
        s.lap.slow = n >= 5
    assert abs(s.per_lap - 3) < 0.05 and max(s.pace) < 91 and len(s.laps) == 7, "laps behind the safety car are listed, and count for neither fuel nor pace"

    s = Session()
    lap_of(s, 1, 100, 0)
    lap_of(s, 2, 92, 100, last=100.0, fuel=48)
    lap_of(s, 3, 95, 192, last=92.0, fuel=46)
    lap_of(s, 4, 95, 287, last=95.0, fuel=44, end=20)
    assert len(s.laps) == 3 and s.stint["laps"] == 3
    s.update({"lap": 3, "spot": 0.95, "time": 90.25, "last": 92.0, "fuel": 44.1}, 298)
    assert [lap[1] for lap in s.laps] == [100.0, 92.0] and s.best.seconds == 92 and s.stint["laps"] == 2 and s.lap.number == 3 and s.lap.whole, "a flashback over the line takes the lap back"
    s.update({"lap": 3, "spot": 0.99, "time": 94.0, "last": 92.0, "fuel": 44.0}, 302)
    lap_of(s, 4, 95, 303, last=95.5, fuel=44, end=20)
    assert [lap[1] for lap in s.laps] == [100.0, 92.0, 95.5] and s.stint["laps"] == 3
    used = s.per_lap
    s.update({"lap": 1, "spot": 0.0, "time": 0.0, "last": None, "fuel": 50}, 400)
    assert not s.laps and s.best is None and s.per_lap == used, "a real restart empties the session, and what a lap burns stays true"

    s = Session()
    lap_of(s, 1, 100, 0, end=84)
    s.update({"lap": 1, "spot": 0.42, "time": 42.0, "valid": False}, 42)
    assert not s.lap.valid
    s.update({"lap": 1, "spot": 0.35, "time": 35.0, "valid": True}, 45)
    assert s.lap.valid, "the flashback undid the cut"
    s.update({"lap": 1, "spot": 0.34, "time": 36.0, "valid": False}, 46)
    s.update({"lap": 1, "spot": 0.33, "time": 37.0, "valid": True}, 47)
    assert not s.lap.valid, "a spin does not"

    s.own, s.sectors, s.lap.sectors, s.counted = [30.0, 40.0], [31.0, 39.0], [25.0], False
    assert s.splits(alone=True)["now"][0]["mark"] is None and [m["mark"] for m in s.splits()["last"]] == ["slow", None], "a cut wins no colour"

    s.pace.append(100.0)
    timed = {"lap": 5, "time_left": 250, "extra_laps": 1}
    assert s.to_go(timed, 0.75) == 4.25 and s.to_go({**timed, "time_left": 0}, 0.5) == 1.5 and s.to_go({**timed, "lap": 6, "time_left": 0}, 0.5) == 0.5
    formula = s.fuel({"level": 40.0, "unit": "kg", "margin": 0.4, "per_lap": 1.7}, {"laps": 30, "lap": 7, "session": "race"}, 0.0, 1)
    assert formula["margin"] == 0.4 and formula["add"] is None, "nobody refuels a Formula 1 car"

    s = Session()
    lap_of(s, 1, 100, 0)
    lap_of(s, 1, 98, 200, end=100)
    assert abs(s.best.seconds - 99.5) < 0.01 and abs(s.live({"time": 48.5})["delta"] + 1) < 0.1, "a stage driven again is compared with the run before"

    def ahead(mine, theirs, lap=(6, 6)):
        cars = [{"id": 1, "me": True, "spot": mine % 1, "progress": mine, "lap": lap[0]}, {"id": 2, "spot": theirs % 1, "progress": theirs, "lap": lap[1]}]
        field(cars, s, 5000)
        return cars[1]["laps_ahead"]
    assert [ahead(5.10, v) for v in (6.07, 4.13, 6.13, 5.2, 4.95)] == [1, -1, 1, 0, 0] and ahead(0.01, 0.98, (1, 1)) == 0


def circle(number, session, moment, seconds=60, radius=200.0, steps=300, jump=None, end=None, side=1, **more):
    done = None
    for i in range(steps if end is None else end):
        spot = i / steps
        angle = spot * math.tau
        x, z = side * radius * math.sin(angle), -radius * math.cos(angle)
        if jump and i > jump:
            x, z = 900.0, 900.0
        done = session.update({"lap": number, "spot": spot, "time": spot * seconds, "last": None, "x": x, "z": z, "steer": 20, **more}, moment + spot * seconds) or done
    return done


def test_track():
    length = math.tau * 200
    s = Session()
    circle(1, s, 0)
    drawn = track.learn(circle(2, s, 60), length)
    assert drawn and drawn.closed and drawn.turn == 1 and abs(drawn.length - length) < 20 and len(drawn.points) < 80
    x, y = drawn.place(0.25)
    assert abs(x - 200) < 3 and abs(y) < 3 and abs(drawn.spot("a", 200, 0) - 0.25) < 0.01 and drawn.spot("a", 0, 0) is None
    assert abs(drawn.spot("b", 0, -200) % 1) < 0.01 or drawn.spot("b", 0, -200) > 0.99
    again = track.Track.load(json.loads(json.dumps(drawn.saved())))
    assert again.points[5] == tuple(drawn.saved()["points"][5]) and again.closed and track.Track.load({"points": [[0, 1, math.nan]] * 9, "closed": 1, "source": ""}) is None and track.Track.load(None) is None
    box = drawn.shape()["box"]
    assert abs(box[2] - 400) < 3 and drawn.shape()["path"].endswith("Z")
    assert track.learn(circle(3, s, 120), length * 1.3) is None, "the wrong length"

    s = Session()
    circle(1, s, 0, side=-1)
    mirrored = track.learn(circle(2, s, 60, side=-1), length)
    assert mirrored.turn == -1 and mirrored.place(0.25)[0] > 0, "steering right on a map that turns left: the world of this game is mirrored"

    for wrong in (dict(jump=150), dict(pit=True), dict(end=200), dict(valid=False)):
        s = Session()
        circle(1, s, 0, **wrong)
        assert track.learn(circle(2, s, 60), length) is None, wrong

    raw = struct.pack("<4i", 7, 60, 0, 0) + b"".join(struct.pack("<4fi", math.sin(i / 60 * math.tau) * 100, 5.0, math.cos(i / 60 * math.tau) * 100, i * 10.4, i) for i in range(60))
    line = track.ai_line(raw + bytes(500))
    assert len(line) == 60 and line[0][0] == 0 and line[-1][0] == 1 and abs(line[15][1] - 100) < 0.01
    assert track.ai_line(raw[:200]) is None and track.ai_line(b"\x03" + raw[1:]) is None and track.ai_line(b"") is None


def test_f1():
    sizes = {2023: (1131, 1306, 1352, 1239, 953, 1349), 2024: (1285, 1350, 1352, 1239, 953, 1349), 2025: (1285, 1284, 1352, 1239, 1041, 1349), 2026: (1399, 1470, 1448, 1445, 1133, 1325)}
    for version, expected in sizes.items():
        game, packets = f1.F1(), f1_packets(version)
        assert tuple(len(p) for p in packets if p[6] in (0, 2, 4, 6, 7, 10)) == expected, (version, [len(p) for p in packets])
        assert all(game.feed(p) for p in packets), version
        now = game.sample()
        assert {k: now[k] for k in ("gear", "speed", "rpm", "lights", "shift", "time", "lap", "spot", "last", "valid", "sector", "splits", "throttle", "x", "z", "fuel", "pit")} == {
            "gear": "7", "speed": 287, "rpm": 11240, "lights": 12, "shift": False, "time": 41.25, "lap": 4, "spot": 0.5, "last": 92.366, "valid": True, "sector": 1, "splits": [30.0], "throttle": 100,
            "x": 120.5, "z": -340.25, "fuel": 40.0, "pit": False}, (version, now)
        assert now["g"] == [1.2, -0.5, 1.0] and game.turn == 1
        race = game.race()
        assert {k: race[k] for k in ("position", "cars", "lap", "laps", "last", "best", "gap", "aid", "aid_on", "car", "car_id", "track", "track_id", "length", "session", "driver", "flag")} == {
            "position": 4, "cars": 20, "lap": 4, "laps": 27, "last": 92.366, "best": 92.366, "gap": 1.3, "aid": "drs", "aid_on": True, "car": "McLaren", "car_id": "8", "track": "Monaco", "track_id": "5",
            "length": 5000, "session": "race", "driver": f"Driver {ME}", "flag": None}, race
        tyres = game.tyres()
        assert (tyres["compound"], tyres["age"]) == ("medium", 9) and [(w["temp"], w["surface"], w["pressure"], w["wear"], w["brake"]) for w in tyres["wheels"]] == [
            (102, 92, 23.0, 30, 500), (103, 93, 23.1, 31, 500), (100, 90, 21.0, 40, 500), (101, 91, 21.1, 41, 500)], tyres
        assert game.fuel() == {"level": 40.0, "unit": "kg", "capacity": 110.0, "margin": 0.4, "battery": 50}, game.fuel()
        assert game.history() == [[1, 93.412, 1, None], [2, 91.0, 0, None], [3, 92.366, 1, None]] and game.weather() == {"air": 25, "track": 30, "sky": "clear"}
        assert game.car()["max_rpm"] == 13000 and game.car()["bias"] == 55 and game.sectors() == ([0, 0.34, 0.68] if version > 2023 else []), (version, game.car(), game.sectors(), len(packets[0]))
        assert [c["driver"] for c in game.cars()] == [f"Driver {ME}"] and game.cars()[0]["me"], "an empty seat is not a car"
    more = header(16, 2026) + bytes(10 * ME) + struct.pack("<BBHBBHBB", 0, 1, 0, 1, 1, 0, 1, 0) + bytes(10 * 20)
    assert len(more) == 269 and game.feed(more) and game.race()["aid"] == "overtake" and game.race()["aid_on"]
    for p in f1_packets(2026, limiter=1, own=3, gear=-1):
        game.feed(p)
    assert game.race()["pit"] == "limiter" and game.race()["flag"] == "yellow" and game.sample()["gear"] == "R"
    game.feed(f1_packets(2026, safety=1)[0])
    assert game.race()["flag"] == "sc" and game.mode == "drive"
    game.feed(f1_packets(2026, paused=1)[0])
    assert game.mode == "pause"
    assert game.feed(header(3, 2026) + b"RDFL" + bytes(12)) and game.race()["flag"] == "red"
    others = bytearray(f1_packets(2026)[6])
    others[29], others[30] = ME + 1, 0
    assert game.feed(bytes(others)) and game.history(), "another driver's laps are not ours"
    game.feed(f1_packets(2026, session=78)[3])
    assert game.history() is None and "position" not in game.race(), "a new session starts empty"
    good = f1_packets(2025)[3]
    for bad in (b"", good[:28], good[:-1], good + b"\0", good[:27] + b"\x63" + good[28:], b"\xff" * 1352, header(6, 2019) + bytes(1300)):
        assert not game.feed(bad)
    old = f1.F1()
    for p in f1_packets(2023):
        old.feed(p)
    people = bytearray(f1_packets(2023)[2])
    for team, name in ((6, "AlphaTauri"), (9, "Alfa Romeo"), (8, "McLaren")):
        people[29 + 1 + 58 * ME + 3] = team
        assert old.feed(bytes(people)) and old.race()["car"] == name and old.cars()[0]["color"], "the names of that year"
    motion = bytearray(f1_packets(2025)[7])
    struct.pack_into("<f", motion, 29 + 60 * ME + 8, math.nan)
    lost = f1.F1()
    assert all(lost.feed(p) for p in (*f1_packets(2025)[:7], bytes(motion))) and lost.sample()["x"] is None and "x" not in lost.cars()[0], "half a place is no place"
    assert game.problem == "f1_format" and f1.F1().sample() == {} and f1.F1().cars() == [] and f1.F1().race()["track"] is None
    game._problem = "f1_format", time.monotonic() - model.PROBLEM_SECONDS
    assert game.problem is None, "the warning does not outlive the game that caused it"


def test_forza():
    game = Forza()
    assert not game.feed(forza_packet(232)) and game.problem == "sled"
    for size, name in ((311, "forza"), (331, "forza"), (324, "horizon")):
        assert game.feed(forza_packet(size)) and game.id == name and game.problem is None
        now = game.sample()
        assert {k: now[k] for k in ("gear", "speed", "rpm", "time", "lap", "last", "fuel", "x", "z", "throttle", "brake")} == {
            "gear": "4", "speed": 180, "rpm": 7000, "time": 12.34, "lap": 3, "last": 81.5, "fuel": 50, "x": 1.0, "z": 3.0, "throttle": 100, "brake": 0}, now
        race = game.race()
        assert (race["position"], race["lap"], race["last"], race["best"], race["car_id"]) == (5, 3, 81.5, 80.25, "2543") and race["car_class"] == ("A 800" if name == "horizon" else None)
        assert race["track_id"] == ("37" if size == 331 else None) and game.car()["max_rpm"] == 8000
        assert [w["temp"] for w in game.tyres()["wheels"]] == [100, 100, 110, 110] and game.fuel()["percent"] == 50 and "unit" not in game.fuel()
        assert (game.tyres()["wheels"][0]["wear"] is not None) == (size == 331)
    for rank, index, name in ((6, 990, "R 990"), (6, 999, "X 999"), (7, 999, "X 999"), (5, 998, "S2 998")):
        packet = bytearray(forza_packet(324))
        struct.pack_into("<2i", packet, 216, rank, index)
        assert game.feed(bytes(packet)) and game.race()["car_class"] == name
    assert not game.feed(forza_packet(324, racing=0)) and not game.feed(bytes(500)) and not game.feed(b"\1\0\0\0")
    assert game.feed(forza_packet(324, speed=math.nan, rpm=math.nan, fuel=math.nan, last=math.inf))
    assert json.dumps([game.sample(), game.race(), game.fuel(), parts.tidy(game.raw())], allow_nan=False) and game.sample()["speed"] is None


CAR, PLACE = "ks_mazda_mx5_cup", "magione"


def kunos_pages(acc, tick=1, sheet=(), physics=(), **more):
    p = Physics(packetId=tick, gas=0.8, fuel=30.0, gear=5, rpm=8000, speed=201.4, limiter=1, pressure=(27.31, 27.4, 26.9, 27.0), wear=(98.0, 97.0, 96.0, 95.0), core=(80.2, 81, 82, 83),
                drsAvailable=1, bias=0.71 if acc else 0.6, clutch=1.0)
    graphics = (AccGraphics if acc else AcGraphics)(packetId=tick, status=2, session=2, done=2, position=3, now=45210, last=101500, best=100200, spot=0.4, flag=1, pitLane=1, laps=10, left=600000.0)
    graphics.compound = words("dry_compound" if acc else "Semislicks (SM)")
    static = Static(smVersion=words("1.9" if acc else "1.7", 15), maxRpm=9000, maxFuel=60.0, cars=12, hasDRS=1, sectors=3, spline=2455.0, car=words("bmw_m4_gt3" if acc else CAR), track=words("Spa" if acc else PLACE), name=words("Ana"),
                    surname=words("Silva"))
    if acc:
        graphics.cars, graphics.gapAhead, graphics.fuelLap, graphics.fuelLaps, graphics.delta, static.dry = 3, 2350, 2.8, 10.7, 310, words("DHE")
        graphics.player, graphics.ids = 1002, (ctypes.c_int32 * 60)(1001, 1002, 1003)
        graphics.coordinates = (ctypes.c_float * 180)(10, 1, 20, 30, 1, 40, 0, 0, 0)
        graphics.tc, graphics.abs, graphics.map, graphics.valid = 4, 3, 0, 1
    else:
        p.tI, p.tM, p.tO, p.damage = (90, 91, 92, 93), (85, 86, 87, 88), (75, 76, 77, 78), (0, 12, 0, 0, 0)
    for target, values in ((graphics, more), (static, dict(sheet)), (p, dict(physics))):
        for key, value in values.items():
            setattr(target, key, value)
    # The size of the first Competizione page, and what follows the fields of Assetto Corsa
    after = bytes(8) + struct.pack("<i", 7300) + bytes(120) + struct.pack("<f", 88.0) + bytes(84) if acc else b""
    return {assetto.PHYSICS: bytes(p) + after, assetto.GRAPHICS: bytes(graphics), assetto.STATIC: bytes(static)}


class FakeMemory:
    def __init__(self):
        self.pages = {}

    def view(self, name):
        data = self.pages.get(name)
        data = data and data + bytes(-len(data) % 4096)

        class View:
            def __enter__(self):
                return data and (lambda at, size: data[at:at + size] if 0 <= at and 0 < size <= len(data) - at else None)

            def __exit__(self, *_):
                return False
        return View()


def assetto_folder():
    root = Path(tempfile.mkdtemp())
    for at, text in ((f"content/cars/{CAR}/ui/ui_car.json", '{"name": "Mazda MX-5 Cup", "class": "race", "tags": ["#Cup", "race"], "description": "a real\nline break"}'),
                     (f"content/tracks/{PLACE}/ui/ui_track.json", '{"name": "Magione"}'), (f"content/tracks/{PLACE}/data/sections.ini", "\ufeff[SECTION_0]\nIN=0.1\nOUT=0.2\nTEXT=First\n")):
        path = root / at
        path.parent.mkdir(parents=True)
        path.write_text(text, encoding="utf-8")
    ai = root / f"content/tracks/{PLACE}/ai/fast_lane.ai"
    ai.parent.mkdir()
    ai.write_bytes(struct.pack("<4i", 7, 60, 0, 0) + b"".join(struct.pack("<4fi", math.sin(i / 60 * math.tau) * 100, 5.0, math.cos(i / 60 * math.tau) * 100, i * 10.4, i) for i in range(60)))
    return root


def test_assetto(memory):
    assert ctypes.sizeof(AccGraphics) == 1588 and ctypes.sizeof(Static) == 820 and ctypes.sizeof(Physics) == 580
    found = {}
    assetto.process = lambda names: (found.get("exe"), found.get("folder"), None)
    game = assetto.Assetto()
    assert not game.read()
    memory.pages = kunos_pages(True)
    assert not game.read(), "one look does not tell a running game from one that left its memory behind"
    memory.pages = kunos_pages(True, tick=2)
    assert game.read() and game.id == "acc" and not game.read() and game.mode == "drive"
    found["exe"] = "acc.exe"
    acc.settings = lambda: (0, "")
    game.prepare()
    now = game.sample()
    assert {k: now[k] for k in ("gear", "speed", "rpm", "throttle", "clutch", "time", "lap", "spot", "last", "valid", "pit", "game_delta", "x", "z", "fuel")} == {
        "gear": "4", "speed": 201, "rpm": 8000, "throttle": 80, "clutch": 0, "time": 45.21, "lap": 3, "spot": 0.4, "last": 101.5, "valid": True, "pit": True, "game_delta": -0.31, "x": 30.0, "z": 40.0,
        "fuel": 30.0}, now
    race = game.race()
    assert {k: race[k] for k in ("car", "car_id", "car_class", "track", "track_id", "length", "driver", "session", "position", "cars", "lap", "laps", "last", "best", "flag", "pit", "gap", "time_left")} == {
        "car": "BMW M4 GT3", "car_id": "bmw_m4_gt3", "car_class": "GT3", "track": "Spa-Francorchamps", "track_id": "Spa", "length": 2455, "driver": "Ana Silva", "session": "race", "position": 3, "cars": 3,
        "lap": 3, "laps": None, "last": 101.5, "best": 100.2, "flag": "blue", "pit": "limiter", "gap": 2.4, "time_left": 600}, race
    tyres = game.tyres()
    assert tyres["compound"] == "dry" and (tyres["cold"], tyres["hot"]) == (70, 100) and tyres["wheels"][0] == {"temp": 80, "pressure": 27.3, "brake": None}, tyres
    assert game.fuel() == {"level": 30.0, "unit": "L", "capacity": 60.0, "per_lap": 2.8}
    car = game.car()
    assert (car["max_rpm"], car["water"], car["bias"], car["tc"], car["abs"], car["map"]) == (7300, 88, 57.0, 4, 3, 1), car
    assert game.hint == "acc_port" and [(c["id"], c["me"], c["x"]) for c in game.cars()] == [(1001, False, 10.0), (1002, True, 30.0), (1003, False, None)]
    assert acc.bias("a_car_from_a_mod", 0.7) is None and json.dumps(parts.tidy(game.raw()), allow_nan=False)
    memory.pages = kunos_pages(True, tick=3, red=1)
    assert game.read() and game.race()["flag"] == "red"

    # Sectors: Competizione counts from the start of the lap
    for tick, sector, split_, expected in ((4, 0, 0, []), (5, 1, 31000, [31.0]), (6, 2, 71500, [31.0, 40.5]), (7, 0, 100000, []), (8, 2, 71500, [])):
        memory.pages = kunos_pages(True, tick=tick, sector=sector, lastSector=split_)
        assert game.read() and game.sample()["splits"] == expected, (tick, game.sample()["splits"])

    memory.pages = kunos_pages(False, tick=9)
    game, found["exe"], found["folder"] = assetto.Assetto(), "acs.exe", assetto_folder()
    game.read()
    memory.pages = kunos_pages(False, tick=10)
    assert game.read() and game.id == "ac"
    game.prepare()
    race = game.race()
    assert (race["car"], race["car_class"], race["track"], race["cars"], race["laps"], race["aid"], race["aid_on"]) == ("Mazda MX-5 Cup", "Cup", "Magione", 12, 10, "drs", False) and race["extra_laps"] == 0, race
    assert len(game.outline()) == 60 and game.corners == [["First", 0.1, 0.2]] and game.cars() == [] and "gap" not in race
    assert game.tyres()["wheels"][0] == {"temp": 80, "pressure": 27.3, "brake": None, "inner": 90, "middle": 85, "outer": 75, "wear": 2} and game.car()["damage"] == 12 and game.car()["bias"] == 60.0
    for name in ("..", "a/b", "c:", "x\\..\\y"):
        assert assetto.inside(found["folder"], "content", "cars", name, "ui", "ui_car.json") is None, name
    memory.pages = kunos_pages(False, tick=10, status=3)
    assert not game.read() and game.mode == "pause" and game.tick
    memory.pages = kunos_pages(False, tick=11, status=1)
    assert game.read() and game.mode == "replay"
    memory.pages = kunos_pages(False, tick=12, status=0)
    assert not game.read() and not game.tick

    # The Rally: the same pages in kelvins, no list of cars, and an empty static page in its menus
    game, found["exe"] = assetto.Assetto(), "acr.exe"

    def stage(tick, clock="02:30.250", distance=4500.0, **sheet):
        return kunos_pages(True, tick=tick, status=0, now=0, spot=0.0, distance=distance, current=words(clock, 15),
                           sheet=dict(smVersion=words("", 15), car=words("lancia_delta"), track=words("loch_ness"), spline=9000.0, **sheet),
                           physics=dict(core=(353.15, 354.15, 355.15, 356.15), brakes=(673.15,) * 4, contact=(ctypes.c_float * 12)(5, 1, 7), air=288.0))
    memory.pages = kunos_pages(True, tick=13, status=0, sheet=dict(smVersion=words("", 15), car=words("")))
    assert not game.read() and not game.tick
    memory.pages = stage(14)
    game.read()
    memory.pages = stage(15)
    assert game.read() and game.id == "acr", "its status stays at 0, also while driving"
    game.prepare()
    assert game.id == "acr" and game.title == "Assetto Corsa Rally" and game.stage and game.cars() == []
    assert [w["temp"] for w in game.tyres()["wheels"]] == [80, 81, 82, 83] and game.tyres()["wheels"][0]["brake"] == 400 and "cold" not in game.tyres()
    now, race = game.sample(), game.race()
    assert (now["x"], now["z"], now["spot"], race["session"], race["position"], race["car"], race["length"]) == (5.0, 7.0, 0.5, "stage", None, "Lancia Delta", 9000), (now, race)
    assert now["time"] == 150.25, "the clock is a text only"
    clock, assetto.time = [100.0], type("Clock", (), {"monotonic": staticmethod(lambda: clock[0])})
    for tick, text_, distance, after, spot, ended in ((16, "05:00.000", 8500.0, 1, 0.94444, None), (17, "05:01.000", 8550.0, 1, 0.95, None), (18, "05:01.000", 8560.0, 1, 0.95111, None),
                                                      (19, "05:01.000", 8590.0, 2, 1, 0.95), (20, "05:01.000", 8600.0, 1, 1, None)):
        clock[0] += after
        memory.pages = stage(tick, text_, distance)
        assert game.read()
        now = game.sample()
        assert (now["spot"], now.get("finish")) == (spot, ended), (tick, now)
    assert game.race()["length"] == 8550, "the finish is where the clock stopped"
    memory.pages = stage(21)
    memory.pages[assetto.PHYSICS] = struct.pack("<i", 21) + bytes(len(memory.pages[assetto.PHYSICS]) - 4)
    assert not game.read() and game.mode == "pause" and game.tick, "paused, its physics page counts on with everything at zero"
    assetto.time = time
    memory.pages = kunos_pages(True, tick=30, status=0)
    assert not assetto.Assetto().read() and not game.read(), "Competizione at 0 does not run"


def evo_pages():
    """The pages of the EVO document, with the alignment a C compiler gives them."""
    kinds = {"i": ctypes.c_int32, "f": ctypes.c_float, "I": ctypes.c_uint32, "b": ctypes.c_int8, "B": ctypes.c_uint8, "h": ctypes.c_int16, "H": ctypes.c_uint16, "Q": ctypes.c_uint64, "?": ctypes.c_bool,
             "s": ctypes.c_char}

    def struct_of(fields, size=None, **known):
        out = []
        for f in fields.split():
            name, kind = f.split(":")
            base = known.get(kind) or kinds[kind[0]]
            for n in reversed([n for n in kind[1:].split("x") if n] if kind not in known else []):
                base = base * int(n)
            out.append((name, base))
        made = type("Part", (ctypes.Structure,), {"_fields_": out})
        return type("Padded", (ctypes.Structure,), {"_fields_": [("v", made), ("pad", ctypes.c_char * (size - ctypes.sizeof(made)))]}) if size else made
    tyre = struct_of("slip:f lock:? pressure:f temp:f brake:f brakePressure:f left:f center:f right:f front:s33 rear:s33 nPressure:f nLeft:f nCenter:f nRight:f nBrake:f nCore:f", 256)
    electronics = struct_of("tc:b tcCut:b abs:b esc:b ebb:b bias:f map:b turbo:f", 128)
    session = struct_of("phase:s33 timeLeft:s15 left:i wait:s15 laps:i lap:i lights:i mode:i lengthKm:f end:i", 256)
    blob = {n: struct_of("x:s4", size) for n, size in (("damage", 128), ("pit", 64), ("panel", 128), ("timing", 256), ("assists", 64))}
    page = struct_of("packetId:i status:i focused:Q2 me:Q2 rpm:H limiter:? changeUp:? changeDown:? tcOn:? absOn:? esc:? launch:? ignition:? engine:? kers:? wrongWay:? drs:? battery:? maxKj:? maxCharge:? kmh:h "
                     "mph:h ms:h pitDelta:f gear:h rpmPercent:f gas:f brake:f hand:f clutch:f steer:f ffb:f mult:f waterPercent:f waterBar:f fuelBar:f water:b air:b oil:f oilBar:f exhaust:f g:f3 boost:f level:f "
                     "perc:f steerDegrees:i km:f totalKm:I driving:I hour:i minute:i second:i delta:i now:i predicted:i fuel:f fuelPercent:f fuelKm:f kmFuel:f torque:f bhp:i tyres:tyre npos:f kersCharge:f kersCurrent:f "
                     "lock:f damage:damage where:i pit:pit used:f perLap:f lapsLeft:f batteryTemp:f volt:f fuelNow:f kmNow:f window:f panels:panel electronics:electronics done:i position:I drivers:I last:i best:i "
                     "flag:i allFlag:i maxGears:I engineType:i hasKers:? lastLap:? performance:s33 diffCoast:f diffPower:f cutGain:i deadline:i cutDelta:f session:session timing:timing ping:i8 first:s33 surname:s33 "
                     "car:s33 box:? lane:? valid:? places:f60x3 ahead:f after:f cars:B lapFuel:f lapsFuel:f assists:assists maxFuel:f maxBoost:f single:?",
                     tyre=tyre * 4, damage=blob["damage"], pit=blob["pit"], panel=blob["panel"] * 3, electronics=electronics, session=session, timing=blob["timing"], assists=blob["assists"])
    return page, struct_of("sm:s15 version:s15 session:i name:s33 event:B sessionId:B grip:i air:f ground:f still:? timed:? online:? sessions:i nation:s33 longitude:f latitude:f track:s33 layout:s33 length:f")


def test_evo(memory):
    Page, Sheet = evo_pages()
    # The four copies of the electronics are read as one, so the last three are put back here
    def pages(tick, gap=4, **more):
        page = Page(packetId=tick, status=2, me=(ctypes.c_uint64 * 2)(5, 6), rpm=7000, changeUp=True, tcOn=True, water=91, air=22, oil=104.0, oilBar=4.5, delta=-250, now=61500, npos=0.61, where=4,
                    perLap=2.4)
        for i in range(4):
            t = page.tyres[i].v
            t.pressure, t.temp, t.brake, t.left, t.center, t.right, t.front, t.nCore = 27.0, 80 + i, 410, 70, 75, 90, b"Slick M", 1.02
        head = bytes(page)[:Page.electronics.offset]
        e = page.electronics.v
        e.tc, e.abs, e.bias, e.map = 5, 4, 0.56, 2
        for key, value in {**dict(done=3, position=1, drivers=14, last=95123, best=0x7FFFFFFF, flag=0, allFlag=5, performance=b"GT3", first=b"Ana", surname=b"Silva", car=b"ks_bmw_m4_gt3", lane=False, valid=True,
                               ahead=-1.26, after=2.5, cars=3, maxFuel=100.0, places=((1, 0, 2), (30, 0, 40), (0, 0, 0))), **more}.items():
            setattr(page, key, value)
        page.session.v.left, page.session.v.lengthKm = 1200000, 5.793
        body = bytes(page)
        whole = head + body[Page.electronics.offset:Page.done.offset] + bytes(128 * 3) + body[Page.done.offset:]
        end = len(head) + 128 * 4 + Page.single.offset - Page.done.offset
        ids = b"".join(struct.pack("<2Q", *pair) for pair in ((1, 2), (5, 6), (7, 8)))
        sheet = Sheet(session=1, track=b"monza", layout=b"gp", length=5793.0, ground=31.0, air=22.0)
        body = Physics(packetId=tick, gas=0.5, fuel=40.0, gear=4, rpm=7001, speed=180.6, clutch=1.0)
        return {evo.PHYSICS: bytes(body) + bytes(8) + struct.pack("<i", 7300) + bytes(220), evo.GRAPHICS: whole[:end] + bytes(gap) + ids + bytes(57 * 16), evo.STATIC: bytes(sheet)}
    assert (Page.tyres.offset, Page.npos.offset, Page.electronics.offset, Page.done.offset + 384, Page.car.offset + 384, Page.places.offset + 384, Page.single.offset + 384) == (
        220, 1244, 1872, 2384, 3086, 3124, 3936)
    game = evo.Evo()
    memory.pages = pages(1)
    assert not game.read()
    for tick, gap in ((2, 4), (3, 8)):
        memory.pages = pages(tick, gap)
        assert game.read()
        now = game.sample()
        assert {k: now[k] for k in ("gear", "speed", "rpm", "shift", "time", "lap", "spot", "last", "valid", "pit", "x", "z", "game_delta", "fuel")} == {
            "gear": "3", "speed": 181, "rpm": 7001, "shift": True, "time": 61.5, "lap": 4, "spot": 0.61, "last": 95.123, "valid": True, "pit": False, "x": 30.0, "z": 40.0, "game_delta": -0.25, "fuel": 40.0}, now
        assert [c["me"] for c in game.cars()] == [False, True], "the numbers of the cars are found in both readings of the document"
    race = game.race()
    assert {k: race[k] for k in ("car", "car_id", "car_class", "track", "layout", "length", "session", "position", "cars", "best", "flag", "gap", "gap_behind", "driver", "time_left")} == {
        "car": "BMW M4 GT3", "car_id": "ks_bmw_m4_gt3", "car_class": "GT3", "track": "Monza", "layout": "gp", "length": 5793, "session": "race", "position": 2, "cars": 14, "best": None, "flag": "yellow",
        "gap": 1.3, "gap_behind": 2.5, "driver": "Ana Silva", "time_left": 1200}, race
    memory.pages = pages(4, position=0, valid=False, lane=True)
    assert game.read() and game.race()["position"] == 1 and game.race()["gap"] is None and game.sample()["valid"] is None, "the leader is 0, and the pits clear the lap for no fault"
    memory.pages = pages(5, valid=False)
    assert game.read() and game.sample()["valid"] is False
    left, right = game.tyres()["wheels"][:2]
    assert (left["inner"], left["outer"], right["inner"], right["outer"], left["heat"], game.tyres()["compound"]) == (90, 70, 70, 90, 1.02, "Slick M")
    car = game.car()
    assert (car["max_rpm"], car["tc"], car["abs"], car["map"], car["bias"], car["water"], car["oil"]) == (7300, 5, 4, 2, 56.0, 91, 104) and game.fuel()["per_lap"] == 2.4
    assert game.weather() == {"air": 22, "track": 31} and json.dumps(parts.tidy(game.raw()), allow_nan=False)


def text(value):
    return struct.pack("<H", len(value.encode())) + value.encode()


def test_broadcast():
    """The packets of Competizione's broadcasting service, written field by field."""
    path = Path(tempfile.mkdtemp()) / "broadcasting.json"
    assert acc_settings(path) == (0, "")
    path.write_bytes('{"updListenerPort": 9000, "connectionPassword": "asd", "commandPassword": ""}'.encode("utf-16-le"))
    assert acc_settings(path) == (9000, "asd")
    path.write_bytes(b"\xff\xfe[")
    assert acc_settings(path) == (0, "")

    def lap(ms, *splits):
        return struct.pack("<iHHB", ms, 1, 0, len(splits)) + struct.pack(f"<{len(splits)}i", *splits) + bytes([0, 1, 0, 0])
    entry = struct.pack("<BHB", 6, 7, 30) + text("Team A") + struct.pack("<iBBHB", 46, 0, 1, 2, 2) + b"".join(text(a) + text(b) + text(c) + struct.pack("<BH", 3, 2) for a, b, c in (
        ("Ana", "Silva", "SIL"), ("Zoé", "Martin", "MAR")))
    car = struct.pack("<BHHBBfffBHHHHfHi", 3, 7, 1, 2, 5, 10.0, 20.0, 0.5, 1, 210, 3, 3, 3, 0.25, 6, -120) + lap(138000, 41000, 50000, 47000) + lap(139500) + lap(0x7FFFFFFF)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as game:
        game.bind(("127.0.0.1", 0))
        game.settimeout(5)
        net = acc.Broadcast(game.getsockname()[1], "asd")
        net.poll(100.0)
        hello, back = game.recvfrom(500)
        assert hello == bytes([1, 4]) + text("DashHub") + text("asd") + struct.pack("<i", 100) + text(""), hello
        for data in (struct.pack("<BiBB", 1, 55, 1, 0) + text(""), struct.pack("<BiH", 4, 55, 1) + struct.pack("<H", 7), entry, car, entry[:12], b"", b"\x06", struct.pack("<BHB", 6, 9, 1) + b"\xff\xff"):
            game.sendto(data, back)
        time.sleep(0.1)
        net.poll(101.0)
        assert {game.recv(500), game.recv(500)} == {b"\x0a" + struct.pack("<i", 55), b"\x0b" + struct.pack("<i", 55)}
        one = net.cars[7]
        assert {k: one[k] for k in ("number", "driver", "short", "car", "class", "position", "lap", "spot", "pit", "last", "best", "best_sectors")} == {
            "number": 46, "driver": "Zoé Martin", "short": "MAR", "car": "BMW M4 GT3", "class": "GT3", "position": 3, "lap": 7, "spot": 0.25, "pit": False, "last": 139.5, "best": 138.0,
            "best_sectors": [41.0, 50.0, 47.0]}, one
        net.close()
        assert game.recv(10) == b"\x09" and net.sock is None
        net = acc.Broadcast(game.getsockname()[1], "wrong")
        net.poll(200.0)
        _, back = game.recvfrom(500)
        game.sendto(struct.pack("<BiBB", 1, 0, 0, 0) + text("password"), back)
        time.sleep(0.1)
        net.poll(200.1)
        assert net.problem == "acc_password"
        net.close()


SESSION_TEXT = """---
WeekendInfo:
 TrackName: spa up
 TrackLength: 6.93 km
 TrackDisplayName: Circuit de Spa: up
 TrackConfigName: Grand Prix Pits
SessionInfo:
 Sessions:
 - SessionNum: 0
   SessionType: Practice
 - SessionNum: 1
   SessionType: Race
DriverInfo:
 DriverCarIdx: 1
 DriverCarEstLapTime: 138.0
 DriverCarRedLine: 7250.000
 Drivers:
 - CarIdx: 0
   UserName: "Pace: Car"
   CarIsPaceCar: 1
   CarNumber: "0"
 - CarIdx: 1
   UserName: Ana Silva
   AbbrevName: Silva, A
   CarNumber: "46"
   CarPath: bmwm4gt3
   CarScreenName: BMW M4 GT3
   CarClassShortName: GT3
   CarClassColor: 0xffda59
   CarClassEstLapTime: 138.0
 - CarIdx: 2
   UserName: Li: "x"
   CarNumber: "7"
   CarClassShortName: GTP
   CarClassColor: 0xff5888
SplitTimeInfo:
 Sectors:
 - SectorNum: 0
   SectorStartPct: 0.000000
 - SectorNum: 1
   SectorStartPct: 0.300000
...
"""


def iracing_memory(tick, connected=1, values=(), info=SESSION_TEXT):
    table = {"IsOnTrack": ("?", True), "Speed": ("f", 50.0), "Gear": ("i", 3), "RPM": ("f", 6990.0), "PlayerCarSLFirstRPM": ("f", 6000.0), "PlayerCarSLLastRPM": ("f", 7000.0),
             "PlayerCarSLShiftRPM": ("f", 7100.0), "PlayerCarSLBlinkRPM": ("f", 7200.0), "LapCurrentLapTime": ("f", 30.26), "LapDeltaToBestLap": ("f", 0.123), "LapDeltaToBestLap_OK": ("?", True),
             "Lap": ("i", 6), "SessionLapsTotal": ("i", 32767), "LapLastLapTime": ("f", 90.5), "LapBestLapTime": ("f", 89.75), "PlayerCarPosition": ("i", 7), "PlayerCarClassPosition": ("i", 2),
             "SessionFlags": ("I", 0x4 | 0x20), "EngineWarnings": ("I", 0x10), "OnPitRoad": ("?", True), "FuelLevel": ("f", 20.0), "FuelLevelPct": ("f", 0.4), "SessionTime": ("d", 99.0),
             "SessionNum": ("i", 1), "SessionTimeRemain": ("d", 604800.0), "LapDistPct": ("f", 0.29), "Throttle": ("f", 1.0), "Clutch": ("f", 1.0), "SteeringWheelAngle": ("f", -1.0),
             "SteeringWheelAngleMax": ("f", 10.0), "PlayerCarIdx": ("i", 1), "CarLeftRight": ("i", 3), "dcBrakeBias": ("f", 54.5), "VelocityX": ("f", 50.0), "YawNorth": ("f", 0.0),
             "CarIdxLapDistPct": ("f", (-1.0, 0.29, 0.31)), "CarIdxEstTime": ("f", (0.0, 40.0, 42.5)), "CarIdxPosition": ("i", (0, 7, 3)), "CarIdxLap": ("i", (0, 6, 6)),
             "CarIdxClassPosition": ("i", (0, 2, 1)), "CarIdxTrackSurface": ("i", (-1, 3, 3)), "CarIdxOnPitRoad": ("?", (False, True, False)), "CarIdxLastLapTime": ("f", (-1.0, 90.5, 88.0)),
             "CarIdxBestLapTime": ("f", (-1.0, 89.75, 87.5)), "CarIdxF2Time": ("f", (0.0, 0.0, 0.0)),
             **{c + v: ("f", n) for c in ("LF", "RF", "LR", "RR") for v, n in (("tempCL", 80.0), ("tempCM", 85.0), ("tempCR", 90.0), ("wearL", 0.9), ("wearM", 0.8), ("wearR", 0.95),
                                                                              ("coldPressure", 180.0))}}
    table.update({k: (table[k][0], v) for k, v in dict(values).items()})
    kinds, row, heads = "c?iIfd", bytearray(), bytearray()
    for name, (kind, value) in table.items():
        many = value if isinstance(value, tuple) else (value,)
        heads += struct.pack("<3i4x32s64s32s", kinds.index(kind), len(row), len(many), name.encode(), b"", b"")
        row += struct.pack(f"<{len(many)}{kind}", *many)
    at, info = 4096, info.encode("cp1252") + b"\0"
    start = at + len(heads)
    after = start + len(row) * 3
    head = struct.pack("<10i", 2, connected, 60, 1, len(info), after, len(table), at, 3, len(row)) + bytes(8)
    head += b"".join(struct.pack("<3i4x", t, start + i * len(row), t) for i, t in enumerate((tick - 2, tick, tick - 1)))
    return {iracing.MAPPING: head.ljust(at, b"\0") + bytes(heads) + bytes(len(row)) + bytes(row) + bytes(len(row)) + info}


def test_iracing(memory):
    game = iracing.IRacing()
    memory.pages = iracing_memory(10)
    assert not game.read()
    memory.pages = iracing_memory(11)
    assert game.read() and not game.read() and game.fresh
    game.prepare()
    now = game.sample()
    assert {k: now[k] for k in ("gear", "speed", "rpm", "lights", "shift", "time", "game_delta", "spot", "throttle", "clutch", "steer", "last")} == {
        "gear": "3", "speed": 180, "rpm": 6990, "lights": 14, "shift": False, "time": 30.26, "game_delta": 0.12, "spot": 0.29, "throttle": 100, "clutch": 0, "steer": 20, "last": 90.5}, now
    race = game.race()
    assert {k: race[k] for k in ("position", "class_position", "lap", "laps", "last", "best", "flag", "pit", "car", "car_id", "car_class", "track", "track_id", "layout", "length", "session", "driver",
                                 "beside", "time_left")} == {
        "position": 7, "class_position": 2, "lap": 6, "laps": None, "last": 90.5, "best": 89.75, "flag": "blue", "pit": "limiter", "car": "BMW M4 GT3", "car_id": "bmwm4gt3", "car_class": "GT3",
        "track": "Circuit de Spa: up", "track_id": "spa up", "layout": "Grand Prix Pits", "length": 6930, "session": "race", "driver": "Ana Silva", "beside": "right", "time_left": None}, race
    left, right = game.tyres()["wheels"][:2]
    assert left == {"temp": 85, "inner": 90, "middle": 85, "outer": 80, "wear": 20, "pressure": 26.1} and right["inner"] == 80 and game.tyres()["stop"]
    assert game.fuel() == {"level": 20.0, "unit": "L", "capacity": 50.0} and game.car()["max_rpm"] == 7250 and game.car()["bias"] == 54.5
    cars = game.cars()
    assert [(c["number"], c["driver"], c["class"], c["color"], c["gap"], c["position"]) for c in cars] == [("46", "Ana Silva", "GT3", "#ffda59", None, 7), ("7", 'Li: "x', "GTP", "#ff5888", 2.5, 3)], cars
    for tick, spot, seconds, clock in ((12, 0.001, 0.1, 100.0), (13, 0.29, 30.0, 100.4), (14, 0.31, 32.0, 100.5)):
        memory.pages = iracing_memory(tick, values={"LapDistPct": spot, "LapCurrentLapTime": seconds, "Lap": 7, "SessionTime": clock})
        assert game.read()
        now = game.sample()
    assert now["splits"] == [31.0], "the time at the line is worked out between two samples"
    assert (now["x"], now["z"]) == (0.0, -25.0), "50 m/s to the north for half a second"
    memory.pages = iracing_memory(15, values={"IsOnTrack": False})
    assert game.read() and game.mode == "watch"
    memory.pages = iracing_memory(16, connected=0)
    assert not game.read()
    memory.pages = iracing_memory(17, values={"PlayerCarPosition": 2, "CarIdxPosition": (0, 2, 1), "CarIdxF2Time": (0.0, 4.25, 1.0)})
    game.read()
    memory.pages = iracing_memory(18, values={"PlayerCarPosition": 2, "CarIdxPosition": (0, 2, 1), "CarIdxF2Time": (0.0, 4.25, 1.0)})
    assert game.read()
    game.prepare()
    race = game.race()
    assert (race["cars"], race["gap"], race["gap_behind"]) == (2, 3.2, None), race
    broken = bytearray(iracing_memory(17)[iracing.MAPPING])
    struct.pack_into("<i", broken, 28, 1 << 30)
    memory.pages = {iracing.MAPPING: bytes(broken)}
    assert not game.read()


# Where the official headers of these games put their fields, as their C compiler sees it: "name@offset:format"
PCARS = """mVersion@0:I mGameState@8:I mSessionState@12:I mViewedParticipantIndex@20:i mNumParticipants@24:i mCarName@6444:s mCarClassName@6508:s mLapsInEvent@6572:I
    mTrackLocation@6576:s mTrackVariation@6640:s mTrackLength@6704:f mNumSectors@6708:i mLapInvalidated@6712:? mBestLapTime@6716:f mLastLapTime@6720:f mCurrentTime@6724:f
    mSplitTimeAhead@6728:f mSplitTimeBehind@6732:f mEventTimeRemaining@6740:f mCurrentSector1Time@6752:f mCurrentSector2Time@6756:f mHighestFlagColour@6800:I mPitMode@6808:I
    mCarFlags@6816:I mOilTempCelsius@6820:f mOilPressureKPa@6824:f mWaterTempCelsius@6828:f mFuelLevel@6840:f mFuelCapacity@6844:f mSpeed@6848:f mRpm@6852:f mMaxRPM@6856:f
    mBrake@6860:f mThrottle@6864:f mClutch@6868:f mSteering@6872:f mGear@6876:i mAntiLockActive@6888:? mLocalAcceleration@6956:3f mTyreTemp@7072:4f mTyreWear@7136:4f
    mBrakeTempCelsius@7184:4f mAeroDamage@7284:f mAmbientTemperature@7292:f mTrackTemperature@7296:f mRainDensity@7300:f mSequenceNumber@7320:I mAirPressure@7372:4f
    mFastestSector1Times@8176:64f mFastestSector2Times@8432:64f mFastestSector3Times@8688:64f mFastestLapTimes@8944:64f mLastLapTimes@9200:64f mRaceStates@9520:64I
    mPitModes@9776:64I mCarNames@11056:s mCarClassNames@15152:s mTranslatedTrackLocation@19252:s mBrakeBias@19380:f mTyreCompound@19388:s mSessionDuration@20576:f mSessionAdditionalLaps@20580:i
    mTyreTempLeft@20584:4f mTyreTempCenter@20600:4f mTyreTempRight@20616:4f mDrsState@20632:I mAntiLockSetting@20660:i mTractionControlSetting@20664:i mYellowFlagState@20688:i"""
R3E = """version_major@0:i all_drivers_offset@8:i driver_data_size@12:i game_paused@20:i game_in_menus@24:i game_in_replay@28:i player.game_simulation_ticks@44:i player.position@56:3d
    track_name@600:s layout_name@664:s track_id@728:i layout_id@732:i layout_length@736:f sector_start_factors@740:3f session_type@780:i session_length_format@788:i number_of_laps@812:i
    session_time_remaining@820:f in_pitlane@848:i num_pitstops@920:i flags.yellow@932:i flags.sector_yellow@948:3i flags.blue@964:i position@988:i position_class@992:i
    cut_track_warnings@1000:i completed_laps@1028:i current_lap_valid@1032:i track_sector@1036:i lap_distance_fraction@1044:f lap_time_best_self@1068:f
    lap_time_previous_self@1084:f lap_time_current_self@1100:f sector_time_current_self@1104:3f time_delta_front@1124:f time_delta_behind@1128:f time_delta_best_self@1132:f
    incident_points@1172:i vehicle_info.model_id@1268:i vehicle_info.class_id@1264:i vehicle_info.slot_id@1288:i player_name@1324:s control_type@1388:i car_speed@1392:f
    engine_rps@1396:f max_engine_rps@1400:f upshift_rps@1404:f gear@1408:i local_acceleration@1440:3f fuel_left@1456:f fuel_capacity@1460:f fuel_per_lap@1464:f
    virtual_energy_left@1468:f virtual_energy_capacity@1472:f engine_temp@1480:f engine_oil_temp@1484:f engine_oil_pressure@1492:f throttle@1500:f brake@1508:f clutch@1516:f
    steer_input_raw@1524:f aid_settings.abs@1536:i aid_settings.tc@1540:i drs.equipped@1556:i drs.engaged@1568:i push_to_pass.available@1576:i pit_limiter@1572:i brake_bias@1596:f
    battery_soc@1608:f abs_setting@1616:i tire_wear@1680:4f tire_pressure@1712:4f tire_temp@1744:24f tire_subtype_front@1848:i brake_temp@1856:16f traction_control_setting@1936:i
    engine_map_setting@1940:i car_damage@1984:4f num_cars@2008:i"""
R3E_DRIVER = """driver_info.name@0:s driver_info.car_number@64:i driver_info.class_id@68:i driver_info.slot_id@92:i finish_status@128:i place@132:i place_class@136:i
    lap_distance_fraction@144:f position@148:3f completed_laps@164:i sector_time_previous_self@188:3f sector_time_best_self@200:3f in_pitlane@224:i"""
LMU_INFO = """mTrackName@1632:s mSession@1696:i mCurrentET@1700:d mEndET@1708:d mMaxLaps@1716:i mLapDist@1720:d mNumVehicles@1736:i mGamePhase@1740:B mSectorFlag@1742:3B mInRealtime@1747:?
    mPlayerName@1748:s mRaining@1852:d mAmbientTemp@1860:d mTrackTemp@1868:d"""
LMU_CAR = """mID@2192:i mDriverName@2196:s mVehicleName@2228:s mTotalLaps@2292:h mSector@2294:b mLapDist@2296:d mBestSector1@2320:d mBestLapTime@2336:d mLastLapTime@2360:d
    mCurSector1@2368:d mCurSector2@2376:d mNumPitstops@2384:h mNumPenalties@2386:h mIsPlayer@2388:? mControl@2389:b mInPits@2390:? mPlace@2391:B mVehicleClass@2392:s
    mTimeBehindNext@2424:d mLapsBehindNext@2432:i mPos@2456:3d mTimeIntoLap@2656:d mEstimatedLapTime@2664:d mFlag@2696:B mBestLapSector1@2720:f mBestLapSector2@2724:f"""
LMU_ROW = """mID@128468:i mElapsedTime@128480:d mLapNumber@128488:i mLapStartET@128492:d mPos@128628:3d mLocalVel@128652:3d mLocalAccel@128676:3d mGear@128820:i mEngineRPM@128824:d
    mEngineWaterTemp@128832:d mEngineOilTemp@128840:d mUnfilteredThrottle@128856:d mUnfilteredBrake@128864:d mUnfilteredSteering@128872:d mUnfilteredClutch@128880:d mFuel@128992:d
    mEngineMaxRPM@129000:d mDentSeverity@129012:8B mSpeedLimiter@129072:B mFuelCapacity@129076:d mFrontTireCompoundName@129088:s mRearBrakeBias@129132:d
    mTurboBoostPressure@129140:d mDeltaBest@129164:d mBatteryChargeFraction@129172:d mLapInvalidated@129213:? mABSActive@129214:? mTCActive@129215:? mTC@129218:B mTCMax@129219:B
    mTCCut@129222:B mTCCutMax@129223:B mABS@129224:B mABSMax@129225:B mMotorMap@129226:B mMotorMapMax@129227:B mVirtualEnergy@129244:f mVehicleModel@129264:s"""
LMU_WHEEL = """mBrakeTemp@129340:d mPressure@129436:d mTemperature@129444:3d mWear@129468:d mTireCarcassTemperature@129520:d"""


def put(page, spec, values, base=0):
    fields = {name: (int(at), form) for name, at, form in re.findall(r"(\S+)@(\d+):(\S+)", spec)}
    for name, value in values.items():
        at, form = fields[name]
        if form == "s":
            raw = value.encode() + b"\0"
            page[base + at:base + at + len(raw)] = raw
        else:
            struct.pack_into("<" + form, page, base + at, *value if isinstance(value, tuple) else (value,))


def pcars_page(version=14, tick=2, cars=(), **more):
    page = bytearray(20692)
    put(page, PCARS, {
        "mVersion": version, "mGameState": 2, "mSessionState": 5, "mViewedParticipantIndex": 1, "mNumParticipants": 3, "mCarName": "Formula Ultimate Gen2", "mCarClassName": "F-Ultimate",
        "mTrackLocation": "Interlagos", "mTrackVariation": "Grand Prix", "mTranslatedTrackLocation": "Autódromo", "mTrackLength": 4300.0, "mNumSectors": 3, "mLapsInEvent": 12, "mLastLapTime": 72.5,
        "mBestLapTime": 71.9, "mCurrentTime": 40.0, "mCurrentSector1Time": 20.5, "mSplitTimeAhead": 1.25, "mSplitTimeBehind": 0.75, "mFuelLevel": 0.5, "mFuelCapacity": 100.0, "mSpeed": 50.0, "mRpm": 11000.0,
        "mMaxRPM": 12500.0, "mThrottle": 1.0, "mSteering": -0.25, "mGear": 6, "mTyreTemp": (90.0, 91.0, 92.0, 93.0), "mTyreWear": (0.1, 0.2, 0.0, 0.0), "mBrakeTempCelsius": (400.0,) * 4,
        "mAirPressure": (160.0, 160.0, 150.0, 150.0), "mWaterTempCelsius": 95.0, "mOilPressureKPa": 550.0, "mCarFlags": 8, "mAmbientTemperature": 24.0, "mTrackTemperature": 33.0, "mRainDensity": 0.5,
        "mLocalAcceleration": (9.80665, 0.0, -19.6133), "mSequenceNumber": tick, "mHighestFlagColour": 6, "mTyreCompound": "Soft", "mBrakeBias": 0.42, "mEventTimeRemaining": -1.0, "mAntiLockSetting": 3,
        "mTractionControlSetting": 2, "mTyreTempLeft": (80.0, 81.0, 82.0, 83.0), "mTyreTempCenter": (85.0,) * 4, "mTyreTempRight": (95.0, 96.0, 97.0, 98.0), "mDrsState": 17, **more})
    for i, name in enumerate(("Bia", "Me", "Caio")):
        # ParticipantInfo of the header: bool, char[64], float[3], float, four unsigned, int
        struct.pack_into("<?64s3x4f3Ii", page, 28 + 100 * i, True, name.encode(), 100.0 * i, 5.0, 10.0, 1075.0 * (i + 1), i + 1, 3, 4, 1)
        put(page, "name@11056:s class@15152:s", {"name": f"Car {i}", "class": "F-Ultimate"}, i * 64)
    for name, value in (("mFastestSector1Times", 20.0), ("mFastestSector2Times", 30.0), ("mFastestSector3Times", 21.0), ("mFastestLapTimes", 71.0), ("mLastLapTimes", 72.0)):
        put(page, PCARS, {name: (value,) * 64})
    put(page, PCARS, {"mPitModes": (0, 0, 1, *[0] * 61), "mRaceStates": (2,) * 64})
    return page


def test_madness(memory):
    game = madness.Madness()

    def read(tick, **more):
        memory.pages = {"$pcars2$": pcars_page(tick=tick, **more)}
        return game.read()
    assert not read(2) and read(4), "one look says nothing about whether the game still runs"
    assert not read(4) and not read(7), "the same page, and a page being written"
    assert read(8) and (game.id, game.mode) == ("ams2", "drive")
    now, race = game.sample(), game.race()
    assert {k: now[k] for k in ("gear", "speed", "rpm", "throttle", "steer", "time", "lap", "spot", "last", "fuel", "pit", "valid", "x", "z", "splits", "g")} == {
        "gear": "6", "speed": 180.0, "rpm": 11000, "throttle": 100, "steer": -25, "time": 40.0, "lap": 4, "spot": 0.5, "last": 72.5, "fuel": 50.0, "pit": False, "valid": True, "x": 100.0, "z": 10.0,
        "splits": [20.5], "g": [1.0, 2.0, 0.0]}, now
    assert {k: race[k] for k in ("car", "car_class", "track", "track_id", "layout", "driver", "session", "position", "cars", "laps", "time_left", "gap", "gap_behind", "flag", "pit", "aid", "aid_on")} == {
        "car": "Formula Ultimate Gen2", "car_class": "F-Ultimate", "track": "Autódromo", "track_id": "Interlagos", "layout": "Grand Prix", "driver": "Me", "session": "race", "position": 2, "cars": 3,
        "laps": 12, "time_left": None, "gap": 1.2, "gap_behind": 0.8, "flag": "yellow", "pit": "limiter", "aid": "drs", "aid_on": True}, race
    left, right = game.tyres()["wheels"][:2]
    assert left == {"temp": 90, "inner": 95, "middle": 85, "outer": 80, "pressure": 23.2, "wear": 10, "brake": 400} and (right["inner"], right["outer"]) == (81, 96), (left, right)
    assert game.fuel() == {"level": 50.0, "unit": "L", "capacity": 100.0} and game.weather() == {"air": 24, "track": 33, "rain_percent": 50}
    car = game.car()
    assert (car["max_rpm"], car["water"], car["oil_pressure"], car["bias"], car["tc"], car["abs"], car["abs_on"]) == (12500, 95, 5.5, 58.0, 2, 3, False), car
    cars = game.cars()
    assert [(c["driver"], c["car"], c["me"], c["position"], c["spot"], c["pit"], c["best"]) for c in cars] == [
        ("Bia", "Car 0", False, 1, 0.25, False, 71.0), ("Me", "Car 1", True, 2, 0.5, False, 71.0), ("Caio", "Car 2", False, 3, 0.75, True, 71.0)] and cars[0]["best_sectors"] == [20.0, 30.0, 21.0]
    assert json.dumps(parts.tidy(game.raw()), allow_nan=False)
    read(10, mSessionDuration=30.0, mEventTimeRemaining=600.0)
    assert game.race()["time_left"] == 600 and game.race()["laps"] is None and game.race()["extra_laps"] == 0
    read(14, mSessionDuration=30.0, mEventTimeRemaining=600.0, mSessionAdditionalLaps=1)
    assert game.race()["extra_laps"] == 1
    read(12, mSessionDuration=30.0, mEventTimeRemaining=600000.0)
    assert game.race()["time_left"] == 600, "milliseconds or seconds: the length of the session tells"
    for state, mode in ((3, "pause"), (4, "watch"), (6, "replay")):
        read(20 + state * 2, mGameState=state)
        assert game.mode == mode
    assert read(40, version=8) and game.id == "pc2" and game.tyres()["wheels"][0]["inner"] is None and game.car()["tc"] is None and "aid" not in game.race() and game.race()["time_left"] is None
    assert read(42, mSpeed=math.nan, mFuelLevel=math.nan, mTrackLength=math.nan, mCurrentTime=math.inf)
    assert json.dumps([game.sample(), game.race(), game.fuel(), game.cars(), parts.tidy(game.raw())], allow_nan=False) and game.sample()["speed"] is None
    assert not read(44, mGameState=1) and not read(46, mNumParticipants=900) and not read(48, version=5)


def raceroom_page(tick=1, drivers=2, **more):
    page = bytearray(2012 + 328 * 128)
    put(page, R3E, {
        "version_major": 3, "all_drivers_offset": 2008, "driver_data_size": 328, "player.game_simulation_ticks": tick, "player.position": (12.5, 1.0, -40.25), "track_name": "Zandvoort",
        "layout_name": "Grand Prix", "track_id": 1693, "layout_id": 1694, "layout_length": 4250.0, "sector_start_factors": (0.0, 0.31, 0.65), "session_type": 2, "number_of_laps": -1,
        "session_time_remaining": 1200.0, "num_pitstops": 1, "flags.sector_yellow": (0, 1, 0), "flags.yellow": 1, "position": 2, "position_class": 1, "cut_track_warnings": 1, "completed_laps": 4,
        "current_lap_valid": 1, "track_sector": 2, "lap_distance_fraction": 0.4, "lap_time_best_self": 95.5, "lap_time_previous_self": 96.0, "lap_time_current_self": 41.0,
        "sector_time_current_self": (30.0, -1.0, -1.0), "time_delta_front": 2.5, "time_delta_behind": -1.0, "time_delta_best_self": -0.12, "incident_points": 3, "vehicle_info.model_id": 1717,
        "vehicle_info.class_id": 1703, "vehicle_info.slot_id": 7, "player_name": "Ana", "car_speed": 50.0, "engine_rps": 733.0383, "max_engine_rps": 942.4778, "upshift_rps": 890.1179, "gear": 4,
        "local_acceleration": (0.0, 0.0, 9.80665), "fuel_left": 40.0, "fuel_capacity": 110.0, "fuel_per_lap": 2.75, "virtual_energy_left": 450.0, "virtual_energy_capacity": 900.0, "engine_temp": 88.0,
        "engine_oil_temp": 101.0, "engine_oil_pressure": 480.0, "throttle": 1.0, "brake": 0.0, "clutch": 0.0, "steer_input_raw": 0.1, "aid_settings.abs": 1, "aid_settings.tc": 5, "drs.equipped": 0,
        "push_to_pass.available": 1, "pit_limiter": 0, "brake_bias": 0.44, "battery_soc": -1.0, "abs_setting": 3, "tire_wear": (0.9, 0.8, 1.0, 1.0), "tire_pressure": (172.4, 172.4, 170.0, 170.0),
        "tire_temp": (80.0, 85.0, 95.0, 85.0, 70.0, 110.0) * 4, "tire_subtype_front": 3, "brake_temp": (450.0, 450.0, 200.0, 550.0) * 4, "traction_control_setting": 5, "engine_map_setting": -1,
        "car_damage": (0.9, 1.0, 1.0, 1.0), "num_cars": drivers, **more})
    for i, (name, slot) in enumerate((("Bo", 3), ("Ana", 7))):
        put(page, R3E_DRIVER, {"driver_info.name": name, "driver_info.car_number": 11 + i, "driver_info.class_id": 1703, "driver_info.slot_id": slot, "place": i + 1, "place_class": i + 1,
                               "lap_distance_fraction": 0.5 - i / 10, "position": (1.0 + i, 0.0, 2.0), "completed_laps": 4, "sector_time_previous_self": (31.0, 64.0, 96.0),
                               "sector_time_best_self": (30.0, 63.0, 95.5), "in_pitlane": 0}, 2012 + 328 * i)
    return page


def test_raceroom(memory):
    game = raceroom.RaceRoom()

    def read(tick, **more):
        memory.pages = {"$R3E": raceroom_page(tick, **more)}
        return game.read()
    assert not read(1) and read(2) and not read(2) and read(3) and game.mode == "drive"
    now, race = game.sample(), game.race()
    assert {k: now[k] for k in ("gear", "speed", "rpm", "time", "lap", "spot", "last", "fuel", "energy", "valid", "x", "z", "splits", "game_delta", "g")} == {
        "gear": "4", "speed": 180.0, "rpm": 7000, "time": 41.0, "lap": 5, "spot": 0.4, "last": 96.0, "fuel": 40.0, "energy": 50.0, "valid": True, "x": 12.5, "z": -40.25, "splits": [30.0],
        "game_delta": -0.12, "g": [0.0, -1.0, 0.0]}, now
    assert {k: race[k] for k in ("car", "car_id", "car_class", "track", "track_id", "layout", "length", "driver", "session", "position", "class_position", "cars", "laps", "time_left", "gap", "gap_behind",
                                 "flag", "yellow_sectors", "pits", "incidents", "warnings", "aid", "aid_on")} == {
        "car": None, "car_id": "1717", "car_class": None, "track": "Zandvoort", "track_id": "1693", "layout": "Grand Prix", "length": 4250, "driver": "Ana", "session": "race", "position": 2,
        "class_position": 1, "cars": 2, "laps": None, "time_left": 1200, "gap": 2.5, "gap_behind": None, "flag": "yellow", "yellow_sectors": [2], "pits": 1, "incidents": 3, "warnings": 1,
        "aid": "overtake", "aid_on": False}, race
    tyres = game.tyres()
    left, right = tyres["wheels"][:2]
    assert left == {"temp": 87, "inner": 95, "middle": 85, "outer": 80, "pressure": 25.0, "wear": 10, "brake": 450} and right["inner"] == 80, (left, right)
    assert (tyres["compound"], tyres["cold"], tyres["hot"]) == ("medium", 70, 110)
    assert game.fuel() == {"level": 40.0, "unit": "L", "capacity": 110.0, "per_lap": 2.75, "battery": None, "energy": 50.0}
    car = game.car()
    assert (car["max_rpm"], car["shift_rpm"], car["bias"], car["tc"], car["abs"], car["map"], car["tc_on"], car["abs_on"], car["damage"], car["oil_pressure"]) == (
        9000, 8500, 56.0, 5, 3, None, True, False, 10, 4.8), car
    cars = game.cars()
    assert [(c["id"], c["me"], c["number"], c["driver"], c["position"], c["spot"], c["last"], c["best"], c["best_sectors"]) for c in cars] == [
        (3, False, "11", "Bo", 1, 0.5, 96.0, 95.5, [30.0, 33.0, 32.5]), (7, True, "12", "Ana", 2, 0.4, 96.0, 95.5, [30.0, 33.0, 32.5])], cars
    assert game.sectors() == [0, 0.31, 0.65] and json.dumps(parts.tidy(game.raw()), allow_nan=False)
    for more, mode in ((dict(game_paused=1), "pause"), (dict(game_in_replay=1), "replay"), (dict(game_in_menus=1), "watch"), (dict(control_type=1), "watch")):
        read(9, **more)
        assert game.mode == mode, more
    assert read(10, engine_rps=math.nan, car_speed=math.nan, fuel_left=-1.0, lap_distance_fraction=-1.0) and json.dumps([game.sample(), game.fuel(), parts.tidy(game.raw())], allow_nan=False)
    assert game.sample()["rpm"] is None and game.fuel()["level"] is None and game.sample()["spot"] is None
    assert read(15, session_length_format=2) and game.race()["extra_laps"] == 1
    assert not read(11, version_major=4) and not read(12, session_type=-1) and read(13) is False
    assert read(14, driver_data_size=9) and game.cars() == [], "a size that cannot be right"


def lmu_page(clock=500.0, now=499.9, **more):
    page = bytearray(128464 + 4 + 1888 * 104)
    info, row = {k: v for k, v in more.items() if f"{k}@" in LMU_INFO}, {k: v for k, v in more.items() if f"{k}@" in LMU_ROW}
    put(page, LMU_INFO, {"mTrackName": "Circuit de la Sarthe", "mSession": 10, "mCurrentET": now, "mEndET": 3600.0, "mMaxLaps": 2147483647, "mLapDist": 13626.0, "mNumVehicles": 3, "mGamePhase": 5,
                         "mInRealtime": True, "mPlayerName": "Ana", "mRaining": 0.25, "mAmbientTemp": 21.0, "mTrackTemp": 29.0, **info})
    for i, (name, kind, place, distance, me) in enumerate((("Peugeot 9X8 #94", "Hypercar", 1, 6950.0, False), ("BMW M4 GT3 #31", "GT3", 2, 6813.0, True), ("Oreca 07 #22", "LMP2", 3, 100.0, False))):
        put(page, LMU_CAR, {"mID": 40 + i, "mDriverName": f"Driver {i}", "mVehicleName": name, "mTotalLaps": 3, "mSector": 2, "mLapDist": distance, "mBestSector1": 40.0, "mBestLapTime": 240.0,
                            "mLastLapTime": 241.5, "mCurSector1": 41.0, "mCurSector2": -1.0, "mNumPitstops": 1, "mIsPlayer": me, "mPlace": place, "mVehicleClass": kind, "mTimeBehindNext": 1.5 * i,
                            "mPos": (1.0, 0.0, 1.0), "mTimeIntoLap": (123.0, 120.0, 2.0)[i], "mEstimatedLapTime": 240.0, "mFlag": 6 if me else 0, "mBestLapSector1": 40.5, "mBestLapSector2": 140.0}, 584 * i)
    # The telemetry is in another order than the scoring
    page[128464:128467] = bytes([3, 1, True])
    for i, car in enumerate((42, 41, 40)):
        put(page, LMU_ROW, {"mID": car, "mElapsedTime": clock, "mLapNumber": 3, "mLapStartET": 380.0, "mPos": (10.0 * car, 2.0, -5.0), "mLocalVel": (0.0, 0.0, -50.0), "mLocalAccel": (0.0, 0.0, 9.80665),
                            "mGear": 5, "mEngineRPM": 6500.0, "mEngineMaxRPM": 7000.0, "mEngineWaterTemp": 88.0, "mEngineOilTemp": 99.0, "mUnfilteredThrottle": 0.9, "mUnfilteredSteering": -0.1, "mFuel": 60.0,
                            "mFuelCapacity": 100.0, "mFrontTireCompoundName": "Medium", "mRearBrakeBias": 0.455, "mDeltaBest": 0.33, "mVehicleModel": "BMW M4 GT3", "mVirtualEnergy": 0.62, "mTC": 4, "mTCMax": 11,
                            "mABS": 3, "mABSMax": 10, "mMotorMapMax": 0, "mTCActive": True, **row}, 1888 * i)
        for wheel in range(4):
            put(page, LMU_WHEEL, {"mBrakeTemp": 673.15, "mPressure": 172.4, "mTemperature": (353.15, 358.15, 363.15), "mWear": 0.95, "mTireCarcassTemperature": 356.15}, 1888 * i + 260 * wheel)
    return page


def test_lmu(memory):
    game = lmu.LeMans()

    def read(clock, now=None, **more):
        memory.pages = {"LMU_Data": lmu_page(clock, clock - 0.1 if now is None else now, **more)}
        return game.read()
    assert not read(500.0) and read(500.02, now=499.9) and not read(500.02, now=499.9) and read(500.1, now=500.0) and game.mode == "drive"
    now, race = game.sample(), game.race()
    # 6813 m on the scoring page, and 50 m/s for the tenth of a second since then
    assert {k: now[k] for k in ("gear", "speed", "rpm", "throttle", "steer", "time", "lap", "spot", "last", "fuel", "energy", "pit", "valid", "x", "z", "splits", "game_delta", "g")} == {
        "gear": "5", "speed": 180.0, "rpm": 6500, "throttle": 90, "steer": -10, "time": 120.1, "lap": 4, "spot": round(6818 / 13626, 5), "last": 241.5, "fuel": 60.0, "energy": 62.0, "pit": False,
        "valid": True, "x": 410.0, "z": -5.0, "splits": [41.0], "game_delta": 0.33, "g": [0.0, -1.0, 0.0]}, now
    assert {k: race[k] for k in ("car", "car_id", "car_class", "track", "track_id", "length", "driver", "session", "position", "cars", "laps", "time_left", "gap", "gap_behind", "flag", "pits", "best")} == {
        "car": "BMW M4 GT3", "car_id": "BMW M4 GT3", "car_class": "GT3", "track": "Circuit de la Sarthe", "track_id": "Circuit de la Sarthe", "length": 13626, "driver": "Driver 1", "session": "race",
        "position": 2, "cars": 3, "laps": None, "time_left": 3100, "gap": 1.5, "gap_behind": 3.0, "flag": "blue", "pits": 1, "best": 240.0}, race
    left, right = game.tyres()["wheels"][:2]
    assert left == {"temp": 83, "inner": 90, "middle": 85, "outer": 80, "pressure": 25.0, "wear": 5, "brake": 400} and right["inner"] == 80 and game.tyres()["compound"] == "Medium", (left, right)
    assert game.fuel()["energy"] == 62.0 and game.fuel()["level"] == 60.0 and game.fuel()["capacity"] == 100.0
    car = game.car()
    assert (car["tc"], car["abs"], car["map"], car["tc_on"], car["bias"], car["max_rpm"], car["damage"]) == (4, 3, None, True, 54.5, 7000, 0), car
    assert game.weather() == {"air": 21, "track": 29, "rain_percent": 25, "grip_level": "green"}
    cars = game.cars()
    assert [(c["id"], c["me"], c["number"], c["class"], c["position"], c["x"], c["gap"]) for c in cars] == [
        (40, False, "94", "Hypercar", 1, 400.0, 3.0), (41, True, "31", "GT3", 2, 410.0, None), (42, False, "22", "LMP2", 3, 420.0, -118.0)], cars
    assert cars[0]["best_sectors"] == [40.0, 99.5, 100.0] and json.dumps(parts.tidy(game.raw()), allow_nan=False)
    read(510.0, mGamePhase=9)
    assert game.mode == "pause"
    read(520.0, mInRealtime=False)
    assert game.mode == "watch"
    assert read(530.0, mVirtualEnergy=0.0, mMaxLaps=50) and game.fuel()["energy"] is None and game.race()["laps"] == 50 and game.race()["time_left"] is None
    assert read(540.0, mLocalVel=(math.nan, 0.0, 0.0), mEngineRPM=math.nan, mFuel=math.nan, mLapDist=math.nan) and json.dumps([game.sample(), game.race(), game.cars(), game.fuel()], allow_nan=False)
    assert read(541.0, mPos=(1.0, 2.0, math.nan)) and (game.sample()["x"], game.sample()["z"]) == (None, None)
    assert read(542.0, mLapStartET=-1.0) and game.sample()["time"] is None, "no lap has started yet"
    assert read(543.0, mLocalVel=(1e308,) * 3) and json.dumps(game.sample(), allow_nan=False)
    memory.pages = {"LMU_Data": bytes(lmu_page()[:12000])}
    assert not game.read() and not game.tick, "a shorter page than the one of the released game"
    assert not read(550.0, mNumVehicles=900) and not read(560.0, mTrackName="")


def rally_packet(**more):
    v = [0.0] * 66
    for at, value in {0: 100.0, 1: 41.5, 2: 2500.0, 3: 0.25, 4: 10.0, 5: 80.0, 6: -200.0, 7: 30.0, 29: 1.0, 30: 0.2, 33: 3.0, 34: 0.5, 35: -0.25, 37: 523.5988, 49: 0.0, 51: 201.0, 52: 202.0, 53: 401.0, 54: 402.0,
                      60: 1.0, 61: 10000.0, 63: 785.3982, 64: 104.7198, 65: 6.0, **{int(k[1:]): x for k, x in more.items()}}.items():
        v[at] = value
    return struct.pack("<66f", *v)


def test_dirt():
    game = dirt.Dirt()
    assert game.feed(rally_packet(_1=0.0, _2=0.0, _6=-350.4)) and game.feed(rally_packet())
    now, race = game.sample(), game.race()
    assert {k: now[k] for k in ("gear", "speed", "rpm", "throttle", "steer", "time", "lap", "spot", "last", "x", "z", "g")} == {
        "gear": "3", "speed": 108.0, "rpm": 5000, "throttle": 100, "steer": 20, "time": 41.5, "lap": 1, "spot": 0.25, "last": None, "x": 10.0, "z": -200.0, "g": [0.5, -0.25, None]}, now
    assert (race["car_id"], race["track_id"], race["length"], race["session"], race["position"]) == ("7500-1000-6", "10000m -350", 10000, "stage", None) and race.get("car") is None and game.stage
    assert [w["brake"] for w in game.tyres()["wheels"]] == [401, 402, 201, 202] and game.car()["max_rpm"] == 7500
    assert game.feed(rally_packet(_33=10.0)) and game.sample()["gear"] == "R" and game.feed(rally_packet(_33=-1.0)) and game.sample()["gear"] == "R"
    assert game.aliases == ("10000m -351", "10000m -349") and game.feed(rally_packet(_2=10020.0)) and game.sample()["spot"] == 1
    assert game.feed(rally_packet(_61=8000.0)) and game.race()["track_id"] is None, "another stage, seen from its middle"
    assert not game.feed(rally_packet(_37=math.nan)) and not game.feed(rally_packet()[:-4]) and not game.feed(b"") and not game.feed(bytes(264)) and dirt.Dirt().stage is False


def test_beamng():
    game = beamng.BeamNG()

    def gauge(speed=25.0, gear=3, name=b"beam", on=1 | 4, tail=b""):
        return struct.pack("<I4sHBB7f2I3f16s16s", 5, name, 0, gear, 0, speed, 3500.0, 0.4, 90.0, 0.5, 0.0, 95.0, 1 | 4 | 16, on, 0.75, 0.0, 0.0, b"", b"") + tail
    for tail in (b"", bytes(4)):
        assert game.feed(gauge(tail=tail))
        now = game.sample()
        assert {k: now[k] for k in ("gear", "speed", "rpm", "shift", "throttle", "boost")} == {"gear": "2", "speed": 90.0, "rpm": 3500, "shift": True, "throttle": 75, "boost": 0.4}, now
    assert game.fuel() == {"percent": 50.0} and game.car() == {"water": 90, "oil": 95, "tc_on": False, "abs_on": None} and game.raw()["handbrake"] is True
    assert game.feed(gauge(gear=0)) and game.sample()["gear"] == "R" and game.race() == {} and game.cars() == []
    assert not game.feed(gauge(name=b"xxxx")) and not game.feed(gauge(speed=math.nan)) and not game.feed(gauge()[:-1]) and not game.feed(b"")


def test_demo():
    for kind in ("gt", "formula", "rally"):
        clock = [1000.0]
        game, session = Demo(kind, lambda: clock[0]), Session()
        game.rehearse(session)
        game.read()
        assert json.dumps([game.sample(), game.race(), game.cars(), game.tyres(), game.fuel(), game.car(), game.weather()], allow_nan=False)
        clock[0] += 2700
        game.read()
        assert kind != "formula" or game.race()["lap"] <= game.race()["laps"] == 30, "the race starts again after its last lap"
        game.cars()
        clock[0] += 100
        game.read()
        other = Demo(kind, lambda: clock[0])
        other.start = game.start
        other.read()
        places = lambda g: [(c["lap"], c["last"], c["best"], c["position"]) for c in g.cars()]
        assert places(game) == places(other), "going on from the last count gives what a count from the start gives"
        assert (len(session.laps) == 3 and session.best and len(session.own) == 3) if kind != "rally" else not session.laps, (kind, session.laps)


class Screen:
    idle, editing, token = False, False, "phone"


class FakeHost:
    def __init__(self):
        self.data, self.plugins, self.settings = Path(os.environ["DASHHUB_DATA"]), {}, {"pc_ip": "192.168.1.20", "port": 1}
        self.deck = {"pages": [{"id": "race", "widgets": [{"type": t} for t in ("simracing.dash", "simracing.tyres", "simracing.laps", "simracing.map")]}, {"id": "home", "widgets": []}]}
        self.state, self.sent, self.clients, self.watchers = {"screens": {"phone": {"page": "race", "asleep": False, "hidden": False}, "any_asleep": False}}, [], {Screen()}, []

    def set_state(self, key, value):
        if self.state.get(key) != value:
            self.state[key] = value
            self.sent.append((time.monotonic(), key, len(json.dumps(value, allow_nan=False))))

    def observe_state(self, key, callback):
        self.watchers.append(callback)
        return lambda: self.watchers.remove(callback)

    def kick(self, _):
        pass


def udp_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def until(check, what, seconds=10):
    end = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < end, what
        await asyncio.sleep(0.02)


async def test_plugin():
    host = FakeHost()
    p = mod.SimRacing(host, HERE)
    port, second = udp_port(), udp_port()
    p.config = {**{f["key"]: f.get("default") for f in p.settings}, "port": port, "speed": "mph"}
    await p.start()
    mod.MEMORY = ()
    assert host.state["simracing"]["on"] is False and host.state["simracing"]["car"] is None and p.sock is None and p.task is None and not p.wanted() and not p.always
    assert p.status() == ("ok", "Starts when a screen shows one of its widgets"), p.status()

    host.state["screens"]["phone"]["page"] = "home"
    await p.poll()
    assert p.sock is None and p.task is None, "another page on screen: no port, no task"

    host.state["screens"]["phone"]["page"] = "race"
    await p.poll()
    assert p.sock and p.task and p.status()[0] == "ok"
    sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    async def drive(seconds, version=2025):
        end, n = time.monotonic() + seconds, 0
        while time.monotonic() < end:
            n += 1
            for packet in f1_packets(version, now=40000 + n * 16, spot=2000.0 + n, gear=2 + n // 9 % 6):
                sender.sendto(packet, ("127.0.0.1", port))
            await asyncio.sleep(1 / 60)
    sender.sendto(header(6, 2022) + bytes(1300), ("127.0.0.1", port))
    await until(lambda: host.state["simracing"]["problem"] == "f1_format", "the dash says why it stays empty")
    next(g for g in p.udp if isinstance(g, f1.F1))._problem = "f1_format", time.monotonic() - model.PROBLEM_SECONDS
    await until(lambda: host.state["simracing"]["problem"] is None, "and stops saying it")
    driving = asyncio.create_task(drive(4))
    await until(lambda: host.state["simracing"].get("on") and host.state.get("simracing_laps"), "the dash fills in")
    race = host.state["simracing"]
    assert race["title"] == "F1" and race["position"] == 4 and race["unit"] == "mph" and host.state["simracing_live"]["speed"] == 178
    assert race["status"] == "driving" and race["driver"] == f"Driver {ME}" and host.state["simracing_tyres"]["compound"] == "medium" and host.state["simracing_tyres"]["fl"]["temp"] == 102
    assert host.state["simracing_weather"] == parts.BLANK["weather"], "nothing on the page reads the weather"
    assert p.redact("simracing", race)["driver"] is None and p.redact("simracing", race)["car"] == "McLaren"
    assert p.redact("simracing_cars", {"list": [{"id": 1, "driver": "A", "short": "B"}]}) == {"list": [{"id": 1}]}
    host.sent.clear()
    start = time.monotonic()
    await asyncio.sleep(1.5)
    spent = time.monotonic() - start
    live = [s for s in host.sent if s[1] == "simracing_live"]
    names = {s[1] for s in host.sent}
    assert 10 <= len(live) <= 21 * spent and names <= {"simracing_live", "simracing_spots", "simracing_cars", "simracing_track", "simracing", "simracing_tyres"}, (len(live), names)
    assert all(size < 320 for _, _, size in live)
    p.config["rate"] = "60"
    host.sent.clear()
    start = time.monotonic()
    await asyncio.sleep(1)
    spent, live = time.monotonic() - start, sum(s[1] == "simracing_live" for s in host.sent)
    # The game of this test sleeps in the loop too, and a busy Mac makes it slower than 60 a second.
    assert (40 if sys.platform == "win32" else 10) <= live <= 62 * spent, f"{live} in {spent:.2f} s: a sleep of the loop would stop at 32 on Windows"
    await driving
    await until(lambda: not host.state["simracing"]["on"], "silence ends the race")
    assert host.state["simracing_live"] == parts.BLANK["live"] and host.state["simracing_tyres"]["wheels"] is None and host.state["simracing_laps"], "the lap times stay after the race"

    host.state["screens"]["phone"]["asleep"] = True
    await p.poll()
    await until(lambda: p.task.done() and p.sock is None, "a sleeping screen closes the port")

    host.state["screens"]["phone"]["asleep"] = False
    taken = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    taken.bind(("127.0.0.1", port))
    p.config["speed"] = "kmh"
    await p.configure()
    await p.poll()
    assert p.sock is None and p.status()[0] == "error" and str(port) in p.status()[1] and p.status()[2] == "port", p.status()
    assert host.state["simracing"]["problem"] == "port"
    taken.close()

    other = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    other.bind(("127.0.0.1", second))
    other.settimeout(5)
    p.config["forward"] = second
    assert p.wanted() and p.always
    host.clients.clear()
    await p.configure()
    await p.poll()
    assert p.sock and p.out, p.status()
    sender.sendto(b"for another program", ("127.0.0.1", port))
    assert await asyncio.to_thread(other.recv, 100) == b"for another program", "passed on with no screen on"
    await until(lambda: not p.passed, "nothing comes in any more")
    turns, listen = [], p._listen
    p._listen = lambda now: turns.append(now) or listen(now)
    await asyncio.sleep(2)
    assert len(turns) < 20, "the second port does not keep the PC busy while nobody sends"
    sender.sendto(b"after a rest", ("127.0.0.1", port))
    assert await asyncio.to_thread(other.recv, 100) == b"after a rest"
    del p._listen
    p.config["forward"] = port
    assert not p.wanted() and p.status()[2] == "forward"

    reply = json.loads((await p._setup(None)).body)
    assert reply["ip"] == "127.0.0.1" and reply["port"] == port
    p.config["source"] = "network"
    assert json.loads((await p._setup(None)).body)["ip"] == "192.168.1.20"
    listed = json.loads((await p._values(None)).body)
    assert {"value": "simracing_fuel.per_lap", "label": "Fuel per lap"} in listed and all(not v["label"].startswith("simracing.") for v in listed), listed
    p.config.update(forward=None, source="pc", demo="gt")
    host.clients.add(Screen())
    await p.configure()
    await p.poll()
    await until(lambda: host.state["simracing"]["demo"] and host.state["simracing_track"]["path"], "the demo draws its track")
    assert len(host.state["simracing_spots"]["cars"]) > 10 and host.state["simracing_live"]["delta"] is not None
    await p.stop()
    assert p.sock is None and p.task.done() and not host.watchers
    for s in (sender, other):
        s.close()


def test_real_memory():
    """The Windows calls, on a mapping made here."""
    from simracing_test_pkg import shm

    name = f"Local\\dashhub_simracing_{os.getpid()}"
    with shm.view(name) as nothing:
        assert nothing is None
    with mmap.mmap(-1, 5000, tagname=name) as m:
        m[:4], m[4996:5000] = b"abcd", b"wxyz"
        with shm.view(name) as read:
            assert read(0, 4) == b"abcd" and read(4996, 4) == b"wxyz" and read(1 << 30, 4) is None and read(-1, 4) is None and read(0, 1 << 30) is None


async def test_memory_game(memory):
    """A whole drive through the plugin: the names of the files, the track of the game, a pause, and the end."""
    from simracing_test_pkg import shm

    host = FakeHost()
    p = mod.SimRacing(host, HERE)
    p.config = {**{f["key"]: f.get("default") for f in p.settings}, "port": udp_port(), "pressure": "bar", "volume": "gal", "rate": "60"}
    host.deck["pages"][0]["widgets"] += [{"type": "simracing.fuel"}, {"type": "html", "html": "dashhub.get('simracing_raw.physics')"}]
    mod.MEMORY = MEMORY
    shm.view, mod.LOOK_EVERY = memory.view, 0.05
    folder = assetto_folder()
    assetto.process = lambda names: ("acs.exe", folder, None)
    await p.start()
    tick = [100]

    def turn(**more):
        tick[0] += 1
        memory.pages = kunos_pages(False, tick=tick[0], now=tick[0] * 10, **more)
    turn()
    await p.poll()

    async def drive(check, what, **more):
        end = time.monotonic() + 5
        while not check():
            assert time.monotonic() < end, (what, host.state["simracing"])
            turn(**more)
            await asyncio.sleep(0.01)
    await drive(lambda: host.state["simracing"]["car"] == "Mazda MX-5 Cup" and host.state["simracing_track"]["path"], "the car and the track have their names and their drawing")
    track_ = host.state["simracing_track"]
    assert track_["source"] == "file" and track_["corners"] == [["First", 0.1, 0.2]] and track_["name"] == "Magione"
    await drive(lambda: host.state["simracing_tyres"]["wheels"] and host.state["simracing_fuel"]["unit"] == "gal" and host.state.get("simracing_raw"), "the units and the raw values")
    assert host.state["simracing_tyres"]["fl"]["pressure"] == 1.88 and host.state["simracing_fuel"]["level"] == 7.9 and host.state["simracing_raw"]["physics"]["gas"] == 0.8
    await drive(lambda: host.state["simracing"]["status"] == "paused", "a pause shows", status=3)
    assert host.state["simracing_live"] == parts.BLANK["live"] and host.state["simracing"]["on"]
    await drive(lambda: host.state["simracing"]["status"] == "replay", "a replay is not a race", status=1)
    assert not host.state["simracing"]["on"]
    await drive(lambda: host.state["simracing_live"]["gear"] == "4", "and back on track")
    memory.pages = {}
    await until(lambda: host.state["simracing"]["status"] == "off", "the game is closed")
    assert host.state["simracing_track"]["path"] is None and host.state["simracing"]["car"] is None
    await drive(lambda: host.state["simracing_track"]["path"] and host.state["simracing"]["car"], "the same game again: its car and its track come back")
    await p.stop()


class Bench:
    """The plugin without its port and its loop, on a clock of its own: hours of driving in a moment."""

    def __init__(self, *widgets, **config):
        self.host, self.now = FakeHost(), 1000.0
        self.host.deck["pages"][0]["widgets"] = [{"type": t} for t in widgets] or self.host.deck["pages"][0]["widgets"]
        self.p = mod.SimRacing(self.host, HERE)
        self.p.config = {**{f["key"]: f.get("default") for f in self.p.settings}, "rate": "60", **config}

    async def __aenter__(self):
        self.times = mod.time, sessions.time, assetto.time
        mod.time = sessions.time = assetto.time = type("Clock", (), {"monotonic": staticmethod(lambda: self.now)})
        await self.p.start()
        self.p.needs, self.p.until = self.p._uses(), 1e9
        return self

    async def stored(self):
        await asyncio.gather(*asyncio.all_tasks() - {asyncio.current_task()})

    async def __aexit__(self, *_):
        await self.stored()
        mod.time, sessions.time, assetto.time = self.times
        await self.p.stop()

    def __getitem__(self, part):
        return self.host.state[f"simracing_{part}" if part else "simracing"]

    async def show(self, game, seconds):
        self.now += seconds
        self.p._heard(game, self.now)
        self.p._sample(self.now)
        while self.p.preparing:
            await asyncio.sleep(0.001)


async def test_forza_track():
    for size in (331, 324):
        async with Bench() as bench:
            game = next(g for g in bench.p.udp if isinstance(g, Forza))

            async def lap(number, seconds, radius=300.0, last=0.0, grid=0.0, east=0.0, end=1.0):
                for i in range(round(400 * end)):
                    angle = (i / 400 * (1 + grid) - grid) * math.tau
                    packet = bytearray(forza_packet(size, lap=number - 1, last=last))
                    at = 244 if size == 324 else 232
                    struct.pack_into("<3f", packet, at, east + radius * math.sin(angle), 0, -radius * math.cos(angle))
                    struct.pack_into("<f", packet, at + 60, max(i / 400 * seconds, 0.011))
                    packet[at + 76] = 20
                    assert game.feed(bytes(packet))
                    await bench.show(game, seconds / 400)
            await lap(1, 42, grid=0.05)
            assert bench["track"]["learning"] == 0 and bench["track"]["path"], "the road shows while it is driven"
            await lap(2, 40, last=42.0)
            assert bench["track"]["source"] == "learned" and abs(bench["track"]["box"][2] - 600) < 5 and abs(bench.p.track.length - math.tau * 300) < 30, bench["track"]
            assert abs((bench["live"]["spot"] + 0.0025 + 0.5) % 1 - 0.5) < 0.005, bench["live"]
            await lap(3, 38, last=40.0, end=0.5)
            assert abs(bench["live"]["delta"] + 1) < 0.2 and [one[1] for one in bench["laps"]] == [42.0, 40.0], (bench["live"], bench["laps"])
            await bench.stored()
            assert bench.p._place_key() is None if size == 324 else await bench.p.storage.get(bench.p._place_key())
            if size == 324:
                await lap(1, 60, radius=500.0, east=5000.0)
                await lap(2, 60, radius=500.0, last=60.0, east=5000.0, end=0.5)
                assert abs(bench["track"]["box"][2] - 1000) < 8, "another event, on a road without a name"


async def test_motion_on_the_map():
    """A game whose world is mirrored: the place given to widgets is on the same side as the map."""
    for turn in (1, -1):
        async with Bench("simracing.map") as bench:
            game = next(g for g in bench.p.udp if isinstance(g, Forza))
            game.turn = turn
            bench.p.needs = {*bench.p.needs, "motion"}
            packet = bytearray(forza_packet(331, lap=0))
            struct.pack_into("<3f", packet, 232, 120.0, 0, -40.0)
            assert game.feed(bytes(packet))
            await bench.show(game, 0.1)
            assert (bench["motion"]["x"], bench["motion"]["y"]) == (120.0 * turn, -40.0), bench["motion"]


async def test_silence_keeps_the_session():
    async with Bench("simracing.fuel", "simracing.stint") as bench:
        game = next(g for g in bench.p.udp if isinstance(g, f1.F1))

        async def drive(lap, start=0, end=100, last=0, fuel=40.0):
            for i in range(start, end):
                for packet in f1_packets(lap=lap, now=i * 900, spot=i * 50.0, last=last, fuel=fuel - i / 50):
                    game.feed(packet)
                await bench.show(game, 0.9)
        await drive(1)
        await drive(2, last=90000, fuel=38.0, end=50)
        assert bench["fuel"]["laps"] == 18.5 and bench["stints"][-1]["laps"] == 1, bench["fuel"]
        bench.now += 60
        bench.p._quiet()
        assert not bench[""]["on"] and bench["fuel"]["laps"] is None
        await drive(2, last=90000, fuel=38.0, start=50, end=60)
        assert bench["fuel"]["laps"] and bench["stints"][-1]["laps"] == 1 and bench.p.session.lap.whole, "a game that sends nothing while paused goes on where it was"
        bench.now += 2000
        bench.p._quiet()
        bench.now += 2000
        await drive(2, last=90000, fuel=38.0, start=60, end=62)
        assert bench["fuel"]["laps"] is None, "but not the next day"


async def test_stage_to_its_end():
    async def run(bench, game, seconds, length=9000.0, start=-340.4, end=300):
        for i in range(end + 1):
            assert game.feed(rally_packet(_1=i / 300 * seconds, _2=i / 300 * length, _4=i * 30.0, _6=start - 100 * math.sin(i / 60), _61=length))
            await bench.show(game, seconds / 300)
    async with Bench() as bench:
        game = next(g for g in bench.p.udp if isinstance(g, dirt.Dirt))
        await run(bench, game, 300)
        assert bench.p.track and bench.p.track.points[-1][0] >= 0.999 and bench.p.track.points[-1][1] == 9000, "drawn to the finish"
        await run(bench, game, 270, end=150)
        assert abs(bench["live"]["delta"] + 15) < 0.5, "against the run before"
    async with Bench() as bench:
        await run(bench, next(g for g in bench.p.udp if isinstance(g, dirt.Dirt)), 300, start=-340.6, end=20)
        assert bench.p.track, "a start on the other side of a half metre is the same stage"


async def test_rally_finish():
    """The Rally gives a length that goes past the finish: 8000 m of 9000."""
    folder, name = words("lancia_delta"), words("loch_ness")

    async def run(bench, game, seconds, end=260):
        for i in range(end):
            tick[0] += 1
            clock, metres = min(i, 200) / 200 * seconds, i * 40.0 if i <= 200 else 8000.0 + min(i - 200, 40)
            memory.pages = kunos_pages(True, tick=tick[0], status=0, now=0, last=0, best=0, spot=0.0, pitLane=0, distance=metres, current=words(f"{int(clock // 60):02}:{clock % 60:06.3f}", 15),
                                       sheet=dict(smVersion=words("", 15), car=folder, track=name, spline=9000.0),
                                       physics=dict(air=288.0, contact=(ctypes.c_float * 12)(metres, 1, 100 * math.sin(metres / 900))))
            bench.now += seconds / 200
            if game.read():
                await bench.show(game, 0)
    tick, assetto.process = [0], lambda names: (None, None, None)
    async with Bench() as bench:
        game = assetto.Assetto()
        await run(bench, game, 240)
        assert bench.p.track and bench.p.track.finish == 8000 and bench.p.track.points[-1][0] == 1 and abs(bench.p.track.points[-1][1] - 8000) < 60, bench.p.track and bench.p.track.points[-1]
        await run(bench, game, 220, end=101)
        assert abs(bench["live"]["spot"] - 0.5) < 0.01 and abs(bench["live"]["delta"] + 10) < 1.5 and bench[""]["distance_left"] in range(3900, 4200), (bench["live"], bench[""]["distance_left"])
    async with Bench() as bench:
        await run(bench, assetto.Assetto(), 240, end=51)
        assert bench["track"]["length"] == 8000 and abs(bench["live"]["spot"] - 0.25) < 0.01, "kept with the track"


class Field(model.Game):
    """A game made of what the test says."""
    id, title = "field", "Field"

    def __init__(self, **race):
        super().__init__()
        self.facts, self.now, self.others = {"track_id": "a", "car_id": "b", "session": "race", **race}, {}, []

    def sample(self):
        return dict(self.now)

    def race(self):
        return dict(self.facts)

    def fuel(self):
        return {"level": 30.0, "unit": "L"}

    def cars(self):
        return [dict(c) for c in self.others]


async def test_race_facts():
    async with Bench("simracing.sectors", "simracing.fuel") as bench:
        game = Field(session="qualifying")

        async def lap(number, burn, seconds=100, last=None):
            for i in range(100):
                game.now = {"lap": number, "spot": i / 100, "time": i / 100 * seconds, "last": last, "fuel": 90 - number * burn - i / 100 * burn, "splits": [30.0, 40.0] if i > 80 else []}
                await bench.show(game, seconds / 100)
        await lap(1, 2.0)
        await lap(2, 2.0, last=100.0)
        assert bench["fuel"]["per_lap"] == 2
        game.facts.update(session="race", laps=20, lap=1)
        await lap(1, 2.0, last=100.0)
        assert bench["fuel"]["per_lap"] == 2 and bench["fuel"]["add"] is not None, "known on the grid from qualifying"
        game.facts["flag"] = "sc"
        await lap(2, 1.0, 170, last=100.5)
        game.facts["flag"] = None
        await lap(3, 2.0, last=170.0)
        assert bench["fuel"]["per_lap"] == 2 and len(bench.p.session.laps) == 2
        game.others = [{"id": 1, "me": True, "class": "GT3"}, {"id": 2, "class": "GT3", "best_sectors": [30.5, 40.5, 30.0]}, {"id": 3, "class": "LMP2", "best_sectors": [27.0, 36.0, 27.0]}]
        await lap(4, 2.0, last=100.0)
        assert [one["mark"] for one in bench["sectors"]["now"]] == ["best", "best"], "the best of the class"
        game.facts["car_id"] = "c"
        await lap(5, 2.0, last=100.0)
        assert bench["fuel"]["per_lap"] is None, "another car burns something else"

    async with Bench("value") as bench:
        bench.host.deck["pages"][0]["widgets"] = [{"type": "simracing.dash", "slot1": "simracing.class_position"}]
        bench.p.cfg, bench.p.needs = None, parts.needs(json.dumps(bench.host.deck))
        game = Field()
        game.now = {"lap": 1, "spot": 0.5, "time": 50.0}
        game.others = [{"id": 1, "me": True, "class": "GT3", "position": 3}, {"id": 2, "class": "GT3", "position": 2}, {"id": 3, "class": "LMP2", "position": 1}]
        for _ in range(60):
            await bench.show(game, 0.1)
        assert (bench[""]["class_position"], bench[""]["class_cars"]) == (2, 2)
        game.facts["class_position"] = 1
        for _ in range(20):
            await bench.show(game, 0.1)
        assert (bench[""]["class_position"], bench[""]["class_cars"]) == (1, 2), "the place of the game, and how many there are"


async def test_ports():
    async with Bench(port="", forward=mod.PORT) as bench:
        assert bench.p.port == mod.PORT and not bench.p.forward and bench.p.status()[2] == "forward", "an empty port is the usual one, and nothing is sent back to it"
        bench.p.config.update(port="abc", forward=None)
        assert bench.p.status()[2] == "port"
        bench.p.config.update(port=None)
        assert bench.p.status()[0] == "ok"

    class Wire(list):
        def __bool__(self):
            return True

        def recvfrom(self, _):
            if not len(self):
                raise BlockingIOError
            return self.pop(0)

        def sendto(self, data, _):
            self.append(data)

        def close(self):
            pass
    async with Bench(forward=5000) as bench:
        p, game = bench.p, next(g for g in bench.p.udp if isinstance(g, f1.F1))
        p.sock, p.out = Wire(), Wire()
        packets = f1_packets()
        p.sock += [(d, ("10.0.0.5", 9)) for d in packets]
        assert p._drain(bench.now) and len(p.out) == len(packets)
        p.sock += [(d, ("127.0.0.1", 7)) for d in p.out]
        assert not p._drain(bench.now + 0.2) and len(p.out) == len(packets), "what the other program sends back stops here"
        p.sock += [(d, ("10.0.0.5", 9)) for d in packets]
        assert p._drain(bench.now + 2) and len(p.out) == 2 * len(packets) and len(p.passed) == len(packets)
        p.sock += [(d, ("10.0.0.6", 9)) for d in f1_packets(session=99)]
        assert not p._drain(bench.now + 2.1) and game.sample()["gear"] == "7", "a second console does not mix its race in"
        p._quiet()
        p.sock += [(d, ("10.0.0.6", 9)) for d in f1_packets(session=99, gear=3)]
        assert p._drain(bench.now + 6) and game.sample()["gear"] == "3"

    async with Bench(forward=5000, demo="gt") as bench:
        bench.p.until = 0.0
        bench.p._listen(bench.now)
        assert bench.p.game is None, "no demo for nobody"
        bench.p.until = bench.now + 10
        bench.p._listen(bench.now + 5)
        assert bench.p.game is bench.p.demo and bench.p.demo
        bench.now += 11
        bench.p._listen(bench.now)
        assert bench.p.game is None and not bench[""]["on"]


async def test_paused_game_lets_go(memory):
    mod.MEMORY, shm_ = MEMORY, sys.modules["simracing_test_pkg.shm"]
    shm_.view, real = memory.view, shm_.view
    try:
        async with Bench() as bench:
            paused = {"LMU_Data": lmu_page(500.0, 499.9, mGamePhase=9)}
            memory.pages = {"LMU_Data": lmu_page(499.0, 498.9)}
            bench.p._listen(bench.now)
            for i, pages in enumerate((lmu_page(499.5, 499.4), paused["LMU_Data"], paused["LMU_Data"])):
                bench.now += 3
                memory.pages = {"LMU_Data": pages}
                bench.p._listen(bench.now)
            assert bench.p.game.id == "lmu" and bench.p.game.mode == "pause" and bench.p.game.running()
            for tick in (1, 2, 3):
                bench.now += 3
                memory.pages = {**paused, "$R3E": raceroom_page(tick)}
                bench.p._listen(bench.now)
            assert bench.p.game.id == "raceroom", "the game that moves wins over the one left on pause"
            bench.p.game.pid = 0x7FFFFFF0
            assert not bench.p.game.running(), "a page can outlive its game"
    finally:
        shm_.view = real


def test_keys():
    state = {"simracing": {"on": True, "pit": None, "flag": "yellow", "sectors": 3, "unit": "kmh", "pressure": "psi", "temp": "c"},
             "simracing_live": {"gear": "4", "speed": 212, "rpm": 6000}, "simracing_car": {"max_rpm": 8000},
             "simracing_fuel": {"laps": 1.5, "level": 4.0, "unit": "L"}, "simracing_laps": [[1, 92.366, 1], [2, 91.0, 0]],
             "simracing_sectors": {"now": [{"time": 30.5, "mark": "best"}], "last": [{"time": 31, "mark": "own"}] * 3},
             "simracing_tyres": {"cold": 70, "hot": 100, "wheels": [{"temp": t, "pressure": 26.5} for t in (60, 80, 110, 80)]}}
    fake = type("Fake", (), {"host": type("Host", (), {"state": state}), "t": lambda self, key, **_: key})()

    def shown(kind, wide=2, high=2, **w):
        return mod.SimRacing.stream_deck(fake, {"type": f"simracing.{kind}", **w}, wide, high)["faces"]

    assert shown("dash")[0]["text"] == "4" and shown("dash")[0]["bar"] == 0.75 and shown("dash", 1, 1)[0]["foot"] == "212 simracing.kmh"
    assert len({f["fill"] for f in shown("flag")}) == 1
    assert shown("fuel", 1, 1)[0]["text"] == "1.5" and shown("fuel", 1, 1)[0]["foot"] == "4.0 L" and shown("fuel", 1, 1)[0]["fill"]
    assert [f["text"] for f in shown("laps")] == ["1:31.000", "1:32.366"]
    assert [f["off"] for f in shown("sectors", 3, 1)] == [False, True, True] and shown("sectors", 1, 1)[0]["text"] == "30.500"
    assert [f["at"] for f in shown("tyres")] == [[0, 0], [1, 0], [0, 1], [1, 1]] and shown("tyres", 1, 1)[0]["text"] == "110°"
    assert len({f["fill"] for f in shown("tyres")}) == 3 and mod.SimRacing.stream_deck(fake, {"type": "simracing.map"}, 2, 2) is None
    state["simracing"]["on"] = False
    assert shown("dash")[0]["off"] and shown("laps")[0]["text"] == "1:31.000"


memory, MEMORY = FakeMemory(), mod.MEMORY
test_model()
test_session()
test_late_times()
test_neutral_and_flashback()
test_track()
test_f1()
test_forza()
test_dirt()
test_beamng()
test_demo()
test_keys()
if sys.platform == "win32":
    test_real_memory()
assetto.shm = iracing.shm = evo.shm = lmu.shm = madness.shm = raceroom.shm = memory
test_assetto(memory)
test_evo(memory)
test_broadcast()
test_iracing(memory)
test_lmu(memory)
test_madness(memory)
test_raceroom(memory)
asyncio.run(test_plugin())
for test in (test_forza_track, test_silence_keeps_the_session, test_stage_to_its_end, test_rally_finish, test_race_facts, test_ports):
    asyncio.run(test())
if sys.platform == "win32":
    asyncio.run(test_paused_game_lets_go(memory))
    asyncio.run(test_memory_game(memory))
print("simracing: ok")

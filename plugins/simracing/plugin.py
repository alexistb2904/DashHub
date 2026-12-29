import asyncio
import contextlib
import importlib
import json
import math
import re
import socket
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from aiohttp import web

from dashhub.dashboard import tiles
from dashhub.api import Plugin, field, preset

from . import keys, parts
from .model import clean, rev_lights
from .session import Session, field as standings
from .track import Track, dead_reckoning, learn, reduce

IDLE_TICK = 0.5
FORWARD_TICK = 0.01
RATES = (10, 20, 30, 60)
RACE_EVERY, HALF_EVERY, REST_EVERY, SPOTS_EVERY, RAW_EVERY = 0.25, 0.5, 2.0, 0.1, 0.1
LOOK_EVERY = 2.0
SILENCE = 3.0
# Two polls missed, even with "checks: minimal": no screen shows the dash any more
UNWATCHED = 10.0
RETRY = 10.0
# A game that comes back sooner goes on with its session: some send nothing while they are paused
ABSENT = 1800.0
# A car away from the road for this long is on another one, in a game that does not name its tracks
ASTRAY = 10.0
# A stage is over when its clock stands still for this long
STILL = 0.5
# The same packet again within this time came back from the program it was sent to
ECHO = 1.0
MAX_PACKET = 2048
MAX_DRAIN = 600
BUFFER = 1 << 20
# One file per game, read only once its memory is there
MEMORY = ((r"Local\acpmf_graphics", "assetto", "Assetto"), (r"Local\acevo_pmf_graphics", "evo", "Evo"), (r"Local\IRSDKMemMapFileName", "iracing", "IRacing"),
          ("LMU_Data", "lmu", "LeMans"), ("$pcars2$", "madness", "Madness"), ("$R3E", "raceroom", "RaceRoom"))
# The packets with a fixed size come first: F1 looks at two bytes only, and those of the others can hold anything
UDP = (("dirt", "Dirt"), ("beamng", "BeamNG"), ("f1", "F1"), ("forza", "Forza"))
SHIFT_AT = 97
# Where the storage keeps the folder of Assetto Corsa that was picked by hand
FOLDER = "folder:ac"
PORT = 20777
# Laps under these say nothing about the pace and the fuel of a racing lap
NEUTRAL = ("sc", "vsc", "red", "formation")
STATUS = {"drive": "driving", "pause": "paused", "replay": "replay", "watch": "watching"}


def port_of(value):
    try:
        port = int(value or 0)
    except (TypeError, ValueError):
        return 0
    return port if 0 < port < 65536 else 0


def holder(port):
    """The program that already listens on this UDP port, "" when it cannot be named, None when the port is free."""
    import psutil

    with contextlib.suppress(psutil.Error, OSError):
        for c in psutil.net_connections("udp4"):
            if c.laddr and c.laddr.port == port and c.laddr.ip in ("0.0.0.0", "127.0.0.1"):
                with contextlib.suppress(psutil.Error, OSError):
                    return psutil.Process(c.pid).name() if c.pid else ""
                return ""
    return None


def listen(port, everywhere):
    # Windows lets 127.0.0.1 be bound over a program that listens on every address, and that program then goes silent: ask first
    if sys.platform == "win32" and (name := holder(port)) is not None:
        return None, name
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        if sys.platform == "win32":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        with contextlib.suppress(OSError):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, BUFFER)
        sock.bind(("0.0.0.0" if everywhere else "127.0.0.1", port))
        sock.setblocking(False)
    except OSError:
        sock.close()
        return None, ""
    return sock, None


# Everything a slot of a dash can show, by group
VALUES = {
    "": "position class_position lap laps_to_go time_left last best gap gap_behind incidents distance_left driver_time_left car track session",
    "live": "time delta delta_last delta_game predicted speed rpm boost throttle brake",
    "fuel": "laps level per_lap last_lap margin to_finish add battery energy",
    "car": "tc tc_cut abs map bias water oil oil_pressure damage",
    "tyres": "compound age fl.temp fr.temp rl.temp rr.temp fl.pressure fr.pressure rl.pressure rr.pressure",
    "sectors": "ideal",
    "weather": "air track rain wetness",
}
SLOTS = 9
DASH_WORDS = ["F1", "Forza", "iRacing", "Assetto Corsa", "ACC", "race", "rpm", "gauge", "tachometer", "DDU"]


def slot(n, designs):
    return field(f"slot{n}", f"simracing.slot_{n}", kind="remote", url="/p/simracing/values", custom=True, when=f"design={designs}", **({"help": "simracing.slot_help"} if n == 1 else {}))


class SimRacing(Plugin):
    stream_deck_support = dict.fromkeys((f"simracing.{kind}" for kind in keys.KINDS), "simple")
    id = "simracing"
    keywords = ["F1", "Assetto Corsa", "iRacing", "Forza Horizon", "Forza Motorsport", "Assetto Corsa Competizione", "Le Mans Ultimate", "BeamNG.drive", "Assetto Corsa EVO", "Assetto Corsa Rally", "Automobilista 2", "RaceRoom", "DiRT Rally 2.0", "Project CARS 2"]
    name = "simracing.name"
    description = "simracing.description"
    icon = "steering"
    on_demand = True
    reads = ()
    interval = 2
    setup_help = "simracing.setup"

    settings = [
        field("games", "simracing.setup_games", kind="installs", url="/p/simracing/games", help="simracing.setup_games_help"),
        field("rate", "simracing.rate", kind="select", default="20", help="simracing.rate_help", quick=True,
              choices=[["10", "simracing.rate_10"], ["20", "simracing.rate_20"], ["30", "simracing.rate_30"], ["60", "simracing.rate_60"]]),
        field("speed", "simracing.speed_unit", kind="select", default="kmh", choices=[["kmh", "simracing.kmh"], ["mph", "simracing.mph"]], quick=True),
        field("temp", "simracing.temp_unit", kind="select", default="c", choices=[["c", "simracing.celsius"], ["f", "simracing.fahrenheit"]], quick=True),
        field("pressure", "simracing.pressure_unit", kind="select", default="psi", choices=[["psi", "psi"], ["bar", "bar"]]),
        field("volume", "simracing.volume_unit", kind="select", default="l", choices=[["l", "simracing.litres"], ["gal", "simracing.gallons"]]),
        field("shift", "simracing.shift_at", kind="range", default=SHIFT_AT, min=70, max=100, step=1, plus="%", help="simracing.shift_help"),
        field("reserve", "simracing.reserve", kind="range", default=1, min=0, max=5, step=0.5, help="simracing.reserve_help"),
        field("demo", "simracing.demo", kind="select", default="off", help="simracing.demo_help",
              choices=[["off", "simracing.demo_off"], ["gt", "simracing.demo_gt"], ["formula", "simracing.demo_formula"], ["rally", "simracing.demo_rally"]]),
        field("source", "simracing.source", kind="select", default="pc", help="simracing.source_help",
              choices=[["pc", "simracing.source_pc"], ["network", "simracing.source_network"]]),
        field("port", "simracing.port", kind="number", default=PORT, help="simracing.port_help"),
        field("forward", "simracing.forward", kind="number", help="simracing.forward_help", advanced=True),
    ]
    widgets = [
        dict(type="simracing.dash", may=[], label="simracing.dash", icon="steering", w=12, h=8, keywords=DASH_WORDS, fields=[
            field("design", "simracing.design", kind="variant", default="digital", choices=[
                ["digital", "simracing.design_digital"], ["race", "simracing.design_race"], ["analog", "simracing.design_analog"], ["arc", "simracing.design_arc"]]),
            field("big", "simracing.big", kind="select", default="gear", choices=[["gear", "simracing.gear"], ["speed", "simracing.speed"]], when="design=digital|arc"),
            field("dial", "simracing.dial", kind="select", default="both", choices=[["both", "simracing.dial_both"], ["rpm", "simracing.dial_rpm"], ["speed", "simracing.speed"]], when="design=analog"),
            field("top", "simracing.top_speed", kind="number", help="simracing.top_speed_help", when="design=analog"),
            *(slot(n, "digital|race|analog|arc" if n < 3 else "digital|race|analog" if n < 5 else "digital|race") for n in range(1, SLOTS + 1)),
        ]),
        dict(type="simracing.map", may=[], label="simracing.map", icon="map-pin", w=8, h=8, keywords=["circuit", "track", "race", "stage"], fields=[
            field("design", "simracing.design", kind="variant", default="full", choices=[
                ["full", "simracing.map_full"], ["follow", "simracing.map_follow"], ["ring", "simracing.map_ring"], ["strip", "simracing.map_strip"], ["minimal", "simracing.map_minimal"]]),
            field("who", "simracing.who", kind="select", default="all", choices=[["all", "simracing.who_all"], ["class", "simracing.who_class"], ["near", "simracing.who_near"]],
                  when="design=full|follow|ring|strip"),
            field("label", "simracing.car_labels", kind="select", default="position", choices=[
                ["position", "simracing.position"], ["number", "simracing.label_number"], ["short", "simracing.label_short"], ["none", "simracing.label_none"]], when="design=full|follow|ring|strip"),
            # The value names the part it needs, so it is only sent when chosen
            field("paint", "simracing.paint", kind="select", choices=[["", "simracing.paint_none"], ["simracing_sectors", "simracing.paint_sectors"], ["simracing_live.speed", "simracing.paint_speed"],
                                                                      ["simracing_live.delta", "simracing.paint_delta"]]),
            field("up", "simracing.map_up", kind="select", default="heading", choices=[["heading", "simracing.up_heading"], ["north", "simracing.up_north"]], when="design=follow"),
        ]),
        dict(type="simracing.relative", may=[], label="simracing.relative", icon="ranking", w=6, h=6, keywords=["race", "opponents", "gap", "standings", "leaderboard"], fields=[
            field("design", "simracing.shows", kind="select", default="near", choices=[["near", "simracing.near_me"], ["order", "simracing.race_order"]]),
            field("who", "simracing.who", kind="select", default="all", choices=[["all", "simracing.who_all"], ["class", "simracing.who_class"]]),
        ]),
        dict(type="simracing.radar", may=[], label="simracing.radar", icon="target", w=4, h=4, keywords=["race", "spotter", "opponents"], fields=[
            field("range", "simracing.radar_range", kind="range", default=30, min=10, max=100, step=5, plus="m"),
        ]),
        dict(type="simracing.flag", may=[], label="simracing.flags", icon="flag", w=4, h=2, keywords=["race", "pit", "safety car"], fields=[]),
        dict(type="simracing.tyres", may=[], label="simracing.tyres", icon="car", w=4, h=4, keywords=["race", "tires", "pressure", "brakes"], fields=[
            field("cold", "simracing.cold", kind="number", help="simracing.cold_help"),
            field("hot", "simracing.hot", kind="number"),
        ]),
        dict(type="simracing.fuel", may=[], label="simracing.fuel", icon="drop", w=4, h=4, keywords=["race", "ERS", "battery"], fields=[]),
        dict(type="simracing.sectors", may=[], label="simracing.timing", icon="timer", w=6, h=4, keywords=["race", "sectors", "delta", "purple"], fields=[]),
        dict(type="simracing.laps", may=[], label="simracing.lap_times", icon="history", w=4, h=4, keywords=["race", "best"], fields=[]),
        dict(type="simracing.stint", may=[], label="simracing.stints", icon="list", w=6, h=4, keywords=["race", "endurance", "24h"], fields=[]),
    ]
    presets = [
        preset("simracing.preset_race", "steering", "simracing.dash", label="simracing.dash", icon="steering", w=12, h=8, design="race"),
        preset("simracing.preset_analog", "speed", "simracing.dash", label="simracing.dash", icon="steering", w=12, h=6, design="analog"),
        preset("simracing.preset_arc", "speed", "simracing.dash", label="simracing.dash", icon="steering", w=6, h=6, design="arc"),
        preset("simracing.gear", "steering", "value", label="simracing.gear", icon="steering", text="{simracing_live.gear}"),
        preset("simracing.speed", "speed", "value", label="simracing.speed", icon="speed", text="{simracing_live.speed}"),
        preset("simracing.position", "trophy", "value", label="simracing.position", icon="trophy", text="{simracing.position}"),
        preset("simracing.laps_of_fuel", "drop", "value", label="simracing.laps_of_fuel", icon="drop", text="{simracing_fuel.laps}"),
    ]

    def stream_deck(self, w, wide, high):
        return keys.faces(self, w, wide, high)

    async def start(self):
        self.udp = [getattr(importlib.import_module(f".{module}", __package__), name)() for module, name in UDP]
        self.memory = {}
        self.sock = self.out = self.task = self.game = self.taken = self.told = self.cfg = self.unsubscribe = self.demo = self.preparing = self.resting = self.sender = None
        self.until = self.retry = self.heard = self.look = 0.0
        self.due, self.passed, self.changing = {}, {}, asyncio.Lock()
        self.everything, self.pages, self.elsewhere, self.needs = set(), {}, set(), set()
        self.blank()
        if hasattr(self.host, "observe_state"):
            self.unsubscribe = self.host.observe_state("screens", lambda *_: self.refresh())
        self._quiet()

    async def stop(self):
        if self.unsubscribe:
            self.unsubscribe()
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
        self._close()

    async def configure(self):
        self._close()
        self.retry = 0.0
        if self.game is self.demo:
            self.game = None
        self.demo = self.resting = None

    def blank(self):
        """Nothing is known about this drive yet."""
        self.session, self.track, self.key, self.place = Session(), None, None, None
        self.revs = self.mates = None, None
        self.rest()

    def rest(self):
        """The game went quiet: what was live is gone, the session is kept."""
        self.last, self.spot, self.heading, self.before, self.shown = {}, None, None, None, None
        self.astray, self.ticked = None, (None, 0.0)

    @property
    def port(self):
        return port_of(self.config.get("port")) or PORT

    @property
    def forward(self):
        port = port_of(self.config.get("forward"))
        return port if port != self.port else 0

    @property
    def shares(self):
        """The games set up to feed another program too: {id: {"to": its port, "at": the one of DashHub then}}."""
        return self.config.get("share") or {}

    @property
    def forwards(self):
        return {self.forward, *(port_of(s["to"]) for s in self.shares.values())} - {0, self.port}

    @property
    def rate(self):
        try:
            rate = int(self.config.get("rate") or 20)
        except (TypeError, ValueError):
            return 20
        return rate if rate in RATES else 20

    def _number(self, key, default, low, high):
        try:
            return min(max(float(self.config.get(key)), low), high)
        except (TypeError, ValueError):
            return default

    def wanted(self):
        return bool(self.forwards)

    # The programs behind the other ports need the telemetry even when no screen is awake
    always = property(wanted)

    def _uses(self):
        """The parts that a page on screen, an automation or another extension reads right now, "" being the race itself."""
        cfg = self.host.deck
        if cfg is not self.cfg:
            self.cfg = cfg
            self.pages = {p.get("id"): parts.needs(text) | {""} for p in tiles.pages(cfg) if self.id in (text := json.dumps(p, ensure_ascii=False))}
            rest = json.dumps({k: v for k, v in cfg.items() if k not in ("pages", "desktop")}, ensure_ascii=False)
            self.elsewhere = parts.needs(rest) | {""} if self.id in rest else set()
            self.everything = set().union(*self.pages.values(), self.elsewhere)
        clients = [c for c in self.host.clients if not getattr(c, "idle", False)]
        screens = [s for s in (self.host.state.get("screens") or {}).values() if isinstance(s, dict)]
        if any(getattr(c, "editing", False) for c in clients):
            # The editor lists every value and draws every widget
            return parts.PARTS | {""}
        if clients and (not screens or any(not hasattr(c, "token") for c in clients)):
            # A Stream Deck or a linked server does not say which page it shows
            return self.everything
        found = set(self.elsewhere)
        for s in screens if clients else ():
            if not s.get("asleep") and not s.get("hidden"):
                found |= self.pages.get(s["page"], set()) if s.get("page") else self.everything
        return found

    async def poll(self):
        self.needs = self._uses()
        used = bool(self.needs)
        if used:
            self.until = time.monotonic() + UNWATCHED
        elif not self.forwards:
            self.until = 0.0
        if self.task and self.task.done():
            task, self.task = self.task, None
            task.result()
        if not used and not self.forwards:
            return
        if not self.sock and time.monotonic() >= self.retry:
            self.retry = time.monotonic() + RETRY
            sock, self.taken = await asyncio.to_thread(listen, self.port, self.config.get("source") == "network")
            self._close()
            self.sock = sock
            if self.forwards:
                self.out = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                self.out.setblocking(False)
            self._race()
        if not self.task:
            self.task = asyncio.create_task(self._run())

    def _close(self):
        for sock in (self.sock, self.out):
            if sock:
                sock.close()
        self.sock = self.out = self.sender = None

    async def _run(self):
        loop, waiting = asyncio.get_running_loop(), False
        # A sleep of the loop lasts a multiple of 15.6 ms on Windows, a sleep of a thread does not
        with ThreadPoolExecutor(1, "simracing") as clock:
            turn = time.monotonic()
            try:
                while (now := time.monotonic()) < self.until or self.forwards:
                    waiting = self._listen(now) or waiting
                    if not self.game and self._problem() != self.told:
                        self._race()
                    if self.game and now - self.heard > SILENCE:
                        self._quiet()
                    if not self.game:
                        await asyncio.sleep(FORWARD_TICK if self.passed else IDLE_TICK)
                        turn = time.monotonic()
                        continue
                    if now >= turn:
                        if waiting:
                            waiting = False
                            self._sample(now)
                        # Late by more than a turn: start again from here instead of catching up
                        turn = max(turn + 1 / self.rate, now)
                    pause = turn - time.monotonic()
                    if self.out:
                        pause = min(pause, FORWARD_TICK)
                    await loop.run_in_executor(clock, time.sleep, max(pause, 0.001))
            finally:
                self._quiet()
                self._close()
                self.retry = 0.0

    def _quiet(self):
        """No race: what was live goes, the lap times stay to be read."""
        if self.game:
            self.game.close()
        for game in self.memory.values():
            game.close()
        self.memory.clear()
        self.resting, self.game, self.sender = self.game.id if self.game else self.resting, None, None
        self.rest()
        for part, names in parts.BLANK.items():
            if part and part not in parts.LISTS:
                self.publish(dict(names), part=part)
        if "simracing_raw" in self.host.state:
            self.publish({}, part="raw")
        self._race()

    def _listen(self, now):
        fresh, moved = self._drain(now), True
        if self.game in self.memory.values():
            moved = self.game.read()
            if moved or self.game.mode in ("pause", "replay") and self.game.tick and self.game.running():
                self._heard(self.game, now)
                fresh = True
            self.game.poll(now)
        elif self.game and self.game is self.demo:
            if now >= self.until:
                # Only the second port keeps the task alive, nobody looks at the demo
                self._quiet()
                return False
            fresh = self.game.read()
            self._heard(self.game, now)
        # A paused game may be a forgotten one, with another running by now
        if (not self.game or self.game is self.demo or not moved) and now >= self.look:
            self.look = now + LOOK_EVERY
            fresh = self._find(now) or fresh
        return fresh

    def _find(self, now):
        """A game that shares its memory, or the demo when nothing real runs."""
        if sys.platform == "win32":
            from . import shm

            for name, module, kind in MEMORY:
                with shm.view(name) as there:
                    if not there:
                        continue
                if name not in self.memory:
                    self.memory[name] = getattr(importlib.import_module(f".{module}", __package__), kind)()
                if self.memory[name].read():
                    self._heard(self.memory[name], now)
                    return True
        kind = self.config.get("demo") or "off"
        if kind != "off" and not self.game and now < self.until:
            if self.demo is None:
                from .demo import Demo

                self.demo = Demo(kind)
            self._heard(self.demo, now)
            self.demo.rehearse(self.session)
            return self.demo.read()
        return False

    def _heard(self, game, now):
        if game is not self.game:
            if game.id != self.resting or now - self.heard > ABSENT:
                self.blank()
                # The same reader may come back after a pause, and what was known about its track went with blank()
                game.fresh = True
            self.game, self.resting = game, None
        self.heard = now

    def _drain(self, now):
        fresh, forwards = False, self.forwards if self.out else ()
        while self.passed and now - next(iter(self.passed.values())) > ECHO:
            del self.passed[next(iter(self.passed))]
        for _ in range(MAX_DRAIN if self.sock else 0):
            try:
                data, (sender, _) = self.sock.recvfrom(MAX_PACKET)
            except BlockingIOError:
                break
            except OSError:
                # Windows reports a packet larger than the buffer as an error
                continue
            if self.out:
                if (mark := hash(data)) in self.passed:
                    continue
                self.passed[mark] = now
                for port in forwards:
                    with contextlib.suppress(OSError):
                        self.out.sendto(data, ("127.0.0.1", port))
            if self.sender not in (None, sender):
                # Two machines at once would mix two races, so the first one stays until it goes quiet
                continue
            for game in self.udp:
                if game.feed(data):
                    self.sender = sender
                    self._heard(game, now)
                    fresh = True
                    break
        return fresh

    def _is_due(self, part, now, every):
        if part not in self.needs and part:
            return False
        if now < self.due.get(part, 0):
            return False
        # Under one turn early, or a turn that comes a hair too soon would wait for the next one
        self.due[part] = now + every - 0.4 / self.rate
        return True

    def _sample(self, now):
        game, units = self.game, parts.Units(self.config)
        if game.fresh and not self.preparing:
            game.fresh = False
            self.preparing = asyncio.create_task(self._prepare(game))
        if game.mode in ("drive", "watch"):
            self._drive(game.sample(), units, now)
        elif self.last:
            self.last = {}
            for part in ("live", "motion"):
                self.publish(dict(parts.BLANK[part]), part=part)
        if self._is_due("", now, RACE_EVERY):
            self._race(self._story())
        if game.mode in ("drive", "watch"):
            self._details(game, units, now)

    async def _prepare(self, game):
        try:
            await asyncio.to_thread(game.prepare)
            if self.game is game:
                self._story()
                await self._load(game)
        except Exception:
            import logging

            logging.getLogger("simracing").exception("could not read the files of %s", game.title)
        finally:
            self.preparing = None

    def _drive(self, s, units, now):
        """One sample at the chosen rate: the lap clock, the gaps, and the values that move."""
        game = self.game
        if game.mode == "watch":
            self.last, self.spot = {}, None
            self.publish(dict(parts.BLANK["live"]), part="live")
            return
        x, z = s.get("x"), s.get("z")
        if s.get("spot") is None and x is not None and self.track and not game.reckoned:
            s["spot"] = self.track.spot("me", x * self.track.turn, z)
        s["spot"], self.spot = s.get("spot"), s.get("spot")
        if s.get("time") != self.ticked[0]:
            self.ticked = s.get("time"), now
        if s.get("finish") and self.session.lap:
            self.session.lap.cut(s["finish"])
        done, self.last = self.session.update(s), s
        lap = self.session.lap
        if game.stage and lap and lap.spots and lap.spots[-1] > 0.985 and ((self.spot or 0) >= 0.999 or now - self.ticked[1] > STILL):
            done = lap
        if self.track and self.place and not self.place[1] and x is not None:
            self.astray = None if self.spot is not None else self.astray or now
            if self.astray and now - self.astray > ASTRAY:
                self.track = self.session.best = self.session.previous = None
        if done and not self.track and self.place:
            self._learn(done)
        if x is not None and not game.reckoned:
            self._turn(x * self._side(), z)
        top, shift = self.revs
        rpm = s.get("rpm")
        if s.get("lights") is None and shift:
            s["lights"], s["shift"] = rev_lights(rpm, shift * 0.82, shift), s["shift"] if s.get("shift") is not None else rpm is not None and rpm >= shift
        if "live" in self.needs:
            live = {**self.session.live(s), "delta_game": s.get("game_delta")}
            self.publish({**parts.BLANK["live"], **{k: s.get(k) for k in ("gear", "rpm", "lights", "shift", "throttle", "brake", "clutch", "steer")}, "speed": units.speed(s.get("speed")),
                          "boost": units.bar(s.get("boost")), "time": None if s.get("time") is None else round(s["time"], 1), "spot": None if self.spot is None else round(self.spot, 4), **live}, part="live")
        if "motion" in self.needs:
            g = s.get("g") or (None, None, None)
            self.publish({"g_lateral": g[0], "g_longitudinal": g[1], "g_vertical": g[2], "x": None if game.reckoned or x is None else round(x * self._side(), 2), "y": None if game.reckoned or z is None else round(z, 2),
                          "heading": self.heading}, part="motion")

    def _side(self):
        return self.track.turn if self.track else self.game.turn or 1

    def _turn(self, x, y):
        """Where the car goes, in degrees from the top of the map. A car that stands still keeps its last direction."""
        if self.before is None:
            self.before = x, y
        dx, dy = x - self.before[0], y - self.before[1]
        away = math.hypot(dx, dy)
        if away >= 1:
            self.before = x, y
            if away < 100:
                self.heading = round(math.degrees(math.atan2(dx, -dy)) % 360, 1)

    def _story(self):
        """The slow facts of the race, and a new start when the car, the track or the session changes."""
        game = self.game
        race = game.race()
        place = (game.id, race.get("track_id"), race.get("layout"))
        key = (*place, race.get("car_id"), race.get("session"))
        if key != self.key:
            if self.key is not None and key[:-1] == self.key[:-1]:
                self.session.again()
            elif self.key is not None:
                self.session = Session()
            self.key = key
        if place != self.place:
            if self.place is not None:
                game.fresh = True
            self.place, self.track, self.shown = place, None, None
        if self.track and self.track.finish:
            game.finish = self.track.finish
        car = game.car()
        self.revs = car.get("max_rpm"), car.get("shift_rpm") or (car["max_rpm"] * self._number("shift", SHIFT_AT, 70, 100) / 100 if car.get("max_rpm") else None)
        lap = self.session.lap
        if lap and race.get("flag") in NEUTRAL:
            lap.slow = True
        race["to_go"] = self.session.to_go(race, self.spot) if race.get("session") in (None, "race") else None
        if lap and game.mode == "drive":
            race["valid"], race["lap_kind"] = (lap.valid if self.last.get("valid") is not None else None), lap.kind
        race["best"] = race.get("best") or (self.session.best.seconds if self.session.best else None)
        if game.stage and self.spot is not None and race.get("length"):
            race["distance_left"] = round(race["length"] * (1 - self.spot))
        return race

    def _details(self, game, units, now):
        spot, cars = self.spot, None
        if self._is_due("cars", now, HALF_EVERY):
            cars = self._cars(game)
        if self._is_due("spots", now, max(SPOTS_EVERY, 1 / self.rate)):
            self._spots(game)
        if self._is_due("track", now, 1.0):
            self._draw(game)
        if self._is_due("tyres", now, HALF_EVERY):
            self.publish(units.tyres(game.tyres()), part="tyres")
        if self._is_due("fuel", now, HALF_EVERY):
            self.publish(units.fuel(self.session.fuel(game.fuel(), game.race(), spot, self._number("reserve", 1, 0, 5))), part="fuel")
        if self._is_due("car", now, RACE_EVERY):
            self.publish(units.car({**game.car(), "shift_rpm": self.revs[1] and round(self.revs[1])}), part="car")
        if self._is_due("sectors", now, RACE_EVERY):
            everyone = cars or game.cars()
            mine = next((c.get("class") for c in everyone if c.get("me")), None)
            others = [c["best_sectors"] for c in everyone if c.get("best_sectors") and not c.get("me") and c.get("class") == mine]
            race = game.race()
            alone = race.get("cars") == 1 or race.get("session") in ("hotlap", "time_attack")
            self.publish({"number": len(self.session.lap.sectors) + 1 if self.session.lap else None, **self.session.splits(others, alone)}, part="sectors")
        if self._is_due("weather", now, REST_EVERY):
            self.publish(units.weather(game.weather()), part="weather")
        if self._is_due("laps", now, 1.0):
            history = game.history()
            self.publish(list(self.session.laps) if history is None else history, part="laps")
        if self._is_due("stints", now, 1.0):
            self.publish(self.session.stint_list(), part="stints")
        if self._is_due("raw", now, RAW_EVERY):
            self.publish(parts.tidy(game.raw()), part="raw")

    def _length(self, race=None):
        return (race or self.game.race()).get("length") or (self.track.length if self.track else None)

    def _with_spots(self, cars):
        """The place on the lap and on the map of each car, whichever of the two the game gives."""
        track, side = self.track, self._side()
        for c in cars:
            if c.get("x") is not None:
                c["at"] = c["x"] * side, c["z"]
                if c.get("me") and self.spot is not None:
                    c["spot"] = self.spot
                elif c.get("spot") is None and track:
                    c["spot"] = track.spot(c["id"], *c["at"])
            elif track and c.get("spot") is not None:
                c["at"] = track.place(c["spot"])
        return cars

    def _cars(self, game):
        cars = self._with_spots(game.cars())
        me, mates = standings(cars, self.session, self._length(), game.race().get("session") == "race")
        cars.sort(key=lambda c: c.get("position") or 999)
        classes = {}
        for c in cars:
            if c.get("class") and not c.get("pace"):
                one = classes.setdefault(c["class"], {"name": c["class"], "color": c.get("color"), "count": 0})
                one["count"] += 1
        hidden = ("x", "z", "at", "best_sectors", "progress", "pace_time")
        self.publish({"me": me["id"] if me else None, "list": [{k: v for k, v in c.items() if k not in hidden and v is not None and v is not False} for c in cars],
                      "classes": list(classes.values()), "hint": game.hint}, part="cars")
        self.mates = me and me.get("class_position"), mates
        return cars

    def _spots(self, game):
        cars = self._with_spots(game.cars())
        if not cars and self.last.get("spot") is not None or not cars and self.last.get("x") is not None:
            # The others are a secret of the game: me alone
            cars = self._with_spots([{"id": 0, "me": True, "spot": self.spot, "x": None if game.reckoned else self.last.get("x"), "z": self.last.get("z")}])
        heading, me = self.heading, next((c["id"] for c in cars if c.get("me")), None)
        if self.track and self.spot is not None and (game.reckoned or heading is None):
            (ax, ay), (bx, by) = self.track.place(self.spot), self.track.place((self.spot + 0.002) % 1)
            heading = round(math.degrees(math.atan2(bx - ax, ay - by)) % 360, 1)
        self.publish({"me": me, "heading": heading, "cars": [[c["id"], *([round(v, 1) for v in c["at"]] if c.get("at") else (None, None)), None if c.get("spot") is None else round(c["spot"], 4)]
                                                            for c in cars if (c.get("at") or c.get("spot") is not None) and not c.get("out")]}, part="spots")

    def _place_key(self, alias=None):
        game, track, layout = self.place or (None, None, None)
        track = alias or track
        return "track:" + re.sub(r"[^\w.-]+", "_", f"{game}/{track or ''}/{layout or ''}")[:180] if track else None

    async def _load(self, game):
        """The drawing of this track: from the game's files, or from a lap driven here before."""
        if self.track or not self.place:
            return
        found, place = game.outline(), self.place
        if found:
            ends = math.hypot(found[0][1] - found[-1][1], found[0][2] - found[-1][2])
            self.track = await asyncio.to_thread(Track, found, ends < 60, "file")
            return
        for alias in (None, *game.aliases):
            key = self._place_key(alias)
            if key and (saved := await self.storage.get(key)) and self.place == place:
                self.track = Track.load(saved)
                return

    def _learn(self, lap):
        game = self.game
        length = game.race().get("length")
        if game.reckoned and len(lap.path) > 30:
            # Speed and compass never close the loop exactly: refuse a lap that is far off, spread the rest
            if math.hypot(lap.path[0][1] - lap.path[-1][1], lap.path[0][2] - lap.path[-1][2]) > 0.03 * (length or 5000):
                return
            lap.path = dead_reckoning(lap.path)
        track = learn(lap, length, game.stage, game.turn)
        if not track:
            return
        track.finish = game.finish
        self.track = track
        if key := self._place_key():
            asyncio.create_task(self.storage.set(key, track.saved()))

    def _draw(self, game):
        """The outline goes out once. While it is being learned, the part already driven shows."""
        race = game.race()
        head = {"id": race.get("track_id"), "name": race.get("track"), "layout": race.get("layout"), "length": self._length(race)}
        if self.track:
            state = (self.track, tuple(head.values()))
            if state != self.shown:
                self.shown = state
                self.publish({**parts.BLANK["track"], **head, "closed": self.track.closed, "source": self.track.source, "sectors": game.sectors(), "corners": game.corners, **self.track.shape()}, part="track")
            return
        lap = self.session.lap
        learning = path = box = None
        road = lap and (lap.path or lap.trail)
        if road and lap.clean and len(road) > 2:
            # Without a place on the lap, how much of it is done is only known at the line
            learning, side = round(min(max(road[-1][0], 0), 1) * 100) if lap.path else 0, game.turn or (-1 if lap.steer < 0 else 1)
            # Thinned first: simplifying a long lap whole would hold every screen up
            line = reduce([(s, x * side, z) for s, x, z in (*road[:-1:len(road) // 700 + 1], road[-1])], 200)
            xs, ys = [p[1] for p in line], [p[2] for p in line]
            path, box = "M" + "L".join(f"{x:.0f} {y:.0f}" for _, x, y in line), [round(v) for v in (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))]
        self.shown = None
        self.publish({**parts.BLANK["track"], **head, "closed": not game.stage, "learning": learning if learning is not None else 0, "path": path, "box": box, "points": [], "sectors": [], "corners": []},
                     part="track")

    def _problem(self):
        return "port" if self.taken is not None else next((g.problem for g in self.udp if g.problem), None)

    def _race(self, race=None):
        out = {**parts.BLANK[""], **parts.Units(self.config).names, "on": False, "status": "off", "demo": False}
        problem = self.told = self._problem()
        if self.game:
            race = dict(race or {})
            replay = self.game.mode == "replay"
            place, mates = self.mates
            to_go = race.pop("to_go", None)
            if "cars" in self.needs:
                race.update(class_position=race.get("class_position") or place, class_cars=mates)
            out.update({k: v for k, v in race.items() if k in out}, on=not replay, status=STATUS.get(self.game.mode, "driving"), demo=self.game is self.demo, game=self.game.id, title=self.game.title,
                       laps_to_go=clean(to_go, 0, 9999, 1))
        elif problem:
            out["problem"] = problem
        self.publish(out)

    def redact(self, key, value):
        """A view-only screen sees the race without the names of the people in it."""
        if not isinstance(value, dict):
            return value
        if key == "simracing":
            return {**value, "driver": None}
        if key == "simracing_cars":
            return {**value, "list": [{k: v for k, v in c.items() if k not in ("driver", "short")} for c in value.get("list") or []]}
        return {} if key == "simracing_raw" else value

    def status(self):
        port = self.port
        if self.config.get("port") and not port_of(self.config["port"]):
            return "error", self.t("simracing.bad_port"), "port"
        if port_of(self.config.get("forward")) == port:
            return "error", self.t("simracing.same_port"), "forward"
        if self.error:
            return "error", self.error
        if self.game:
            return "ok", self.t("simracing.reading", game=self.game.title)
        if self.taken:
            return "error", self.t("simracing.port_taken_by", port=port, name=self.taken), "port"
        if self.taken is not None:
            return "error", self.t("simracing.port_taken", port=port), "port"
        for game in self.udp:
            if game.problem:
                return "warn", self.t(f"simracing.problem_{game.problem}")
        return "ok", self.t("simracing.waiting", port=port) if self.sock else self.t("simracing.resting")

    def routes(self):
        return [("GET", "setup", self._setup), ("GET", "values", self._values), ("GET", "games", self._games), ("POST", "games", self._change)]

    async def _setup(self, req):
        network = self.config.get("source") == "network"
        return web.json_response({"ip": self.host.settings.get("pc_ip") if network else "127.0.0.1", "port": self.port,
                                  "windows": sys.platform == "win32"})

    async def _held(self):
        """Another program listens on our port."""
        return not self.sock and await asyncio.to_thread(holder, self.port) is not None

    async def _rows(self):
        from . import games

        found = await asyncio.to_thread(games.rows, self.port, await self.storage.get(FOLDER), self.shares, await self._held())
        labels = {"ready": "simracing.setup_turn_on", "other": "simracing.setup_turn_on", "outdated": "simracing.setup_update", "share": "simracing.setup_share"}
        for row in found:
            label = "simracing.setup_install" if row["id"] == "ac" and row["state"] == "ready" else labels.get(row["state"])
            row.update(text=self.t(f"simracing.setup_state_{row['state']}", port=self.shares.get(row["id"], {}).get("to")), install=self.t(label) if row["install"] else None, done=row["state"] in ("installed", "shared"),
                       remove=self.t("simracing.setup_unshare" if row["state"] == "shared" else "simracing.setup_remove") if row["remove"] else None)
            if (row["id"], row["state"]) in (("ac", "ready"), ("ac", "installed"), ("acc", "ready")):
                row["text"] = self.t(f"simracing.setup_{row['id']}_{row['state']}")
        return web.json_response({"rows": found, "empty": self.t("simracing.windows_only") if sys.platform != "win32" else None})

    async def _games(self, req):
        """What is on this PC, with its folders: for its owner only."""
        if req.get("role") != "admin":
            raise web.HTTPForbidden()
        return await self._rows()

    async def _change(self, req):
        if req.get("role") != "admin":
            raise web.HTTPForbidden()
        from . import games

        try:
            body = await req.json()
            id, what, folder = body["id"], body["do"], body.get("folder")
        except (ValueError, KeyError, TypeError, AttributeError):
            raise web.HTTPBadRequest() from None
        async with self.changing:
            try:
                if what == "folder":
                    if id != "ac" or not isinstance(folder, str) or not await asyncio.to_thread(games.Corsa.is_game, Path(folder)):
                        raise games.Refused("setup_wrong_folder")
                    await self.storage.set(FOLDER, folder)
                else:
                    port, shares = await asyncio.to_thread(games.change, id, what, self.port, await self.storage.get(FOLDER), self.shares, await self._held(), holder)
                    if (port, shares) != (self.port, self.shares):
                        self.config["share"] = shares
                        await self.host.set_config(self.id, {"port": port})
            except games.Refused as e:
                raise web.HTTPBadRequest(text=self.t(f"simracing.{e.key}", **{k: str(v) for k, v in e.values.items()})) from None
            return await self._rows()

    async def _values(self, req):
        paths = [f"simracing_{part}.{name}" if part else f"simracing.{name}" for part, names in VALUES.items() for name in names.split()]
        keys = [path.replace("simracing", "v", 1).replace(".", "_") for path in paths]
        return web.json_response([{"value": path, "label": self.t(f"simracing.{key}")} for path, key in zip(paths, keys)])

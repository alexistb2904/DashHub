import asyncio
import sys

from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, button, control, field, preset, slider
from dashhub.toolkit.manager import Manager
from dashhub.core.paths import read_json, write_json
from dashhub.toolkit.surface import Surface

from . import ports

FIRST = "default"
NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
KNOWN_CC = {1: "midi.cc_mod", 2: "midi.cc_breath", 7: "midi.cc_volume", 10: "midi.cc_pan", 11: "midi.cc_expression", 64: "midi.cc_sustain", 71: "midi.cc_resonance",
            72: "midi.cc_release", 73: "midi.cc_attack", 74: "midi.cc_cutoff", 91: "midi.cc_reverb", 93: "midi.cc_chorus"}
# MIDI Machine Control: what a studio's transport buttons send.
TRANSPORT = {"play": 2, "stop": 1, "record": 6, "pause": 9, "rewind": 5, "forward": 4}
SCAN = 3
MAX_VALUES = 2000
DEVICE = field("device", "midi.device", kind="remote", url="/p/midi/devices", default=FIRST)
CHANNEL = field("channel", "midi.channel", kind="number", min=1, max=16, default=1, advanced=True)
NOTE = field("note", "midi.note", kind="remote", url="/p/midi/notes", default=60)
NUMBER = field("number", "midi.number", kind="remote", url="/p/midi/numbers", custom=True, default=1)
VELOCITY = field("velocity", "midi.velocity", kind="number", min=1, max=127, default=100, advanced=True)


def note_name(note):
    return f"{NAMES[note % 12]}{note // 12 - 1}"


def whole(value, low, high, default=0):
    try:
        return min(max(int(float(value)), low), high)
    except (TypeError, ValueError, OverflowError):
        return default


def read(message):
    """(kind, channel 1 to 16, number, level 0 to 1) of a channel message, None for anything else."""
    if not message or not 0x80 <= message[0] < 0xF0 or any(not 0 <= b < 128 for b in message[1:]):
        return None
    kind, channel, data = message[0] >> 4, (message[0] & 15) + 1, [*message[1:], 0, 0]
    if kind in (8, 9):
        return "note", channel, data[0], data[1] / 127 if kind == 9 else 0.0
    if kind == 11:
        return "cc", channel, data[0], data[1] / 127
    if kind == 12:
        return "program", channel, data[0], None
    if kind == 14:
        return "pitch", channel, 0, (data[0] + data[1] * 128) / 16383
    return None


class Midi(Plugin):
    id = "midi"
    name = "midi.name"
    description = "midi.description"
    setup_help = "midi.setup_help"
    icon = "piano"
    keywords = ["MIDI", "DAW", "synth", "piano", "controller", "Launchpad", "nanoKONTROL", "X-Touch", "Ableton", "FL Studio", "Logic Pro", "Cubase", "Bitwig", "music"]
    opt_in = True
    always = True
    interval = SCAN
    settings = [
        field("devices", "midi.devices", kind="manager", url="/p/midi/manage", help="midi.devices_help"),
        field("inputs", "midi.inputs", kind="manager", url="/p/midi/inputs", help="midi.inputs_help"),
    ]
    widgets = [
        dict(type="midi.piano", label="midi.piano", icon="piano", w=12, h=5, may=["midi.hold"], fields=[
            DEVICE, field("start", "midi.first_note", kind="remote", url="/p/midi/notes?white=1", default=48), field("octaves", "midi.octaves", kind="range", min=1, max=4, step=1, default=2),
            CHANNEL, VELOCITY]),
        dict(type="midi.pads", label="midi.pads", icon="grid", w=6, h=6, may=["midi.hold"], fields=[
            DEVICE, field("start", "midi.first_note", kind="remote", url="/p/midi/notes", default=36), field("size", "midi.pads_size", kind="variant", default="4x4", choices=[["2x4", "2 x 4"], ["4x4", "4 x 4"], ["8x8", "8 x 8"]]),
            field("names", "midi.show_names", kind="bool", default=True), {**CHANNEL, "default": 10}, VELOCITY]),
        dict(type="midi.bend", label="midi.bend", icon="sliders", w=2, h=5, may=["midi.pitch_send"], fields=[DEVICE, CHANNEL]),
    ]
    presets = [
        button("midi.play_note", "music", "midi.note", device=FIRST, note=60),
        button("midi.toggle", "bolt", "midi.toggle", device=FIRST, number=20),
        button("midi.program", "list", "midi.program", device=FIRST, program=1),
        button("midi.t_play", "play", "midi.transport", device=FIRST, what="play"),
        button("midi.t_stop", "stop", "midi.transport", device=FIRST, what="stop"),
        button("midi.t_record", "record", "midi.transport", device=FIRST, what="record"),
        slider("midi.fader", "sliders", "midi.level", device=FIRST, number=7),
        preset("midi.pads_big", "grid", "midi.pads", w=8, h=8, size="8x8", names=False),
    ]

    surface = None
    stream_deck_support = {"midi.pads": "keys"}

    def stream_deck(self, w, wide, high):
        device = w.get("device") or FIRST
        d = ((self.host.state.get(self.id) or {}).get("devices") or {}).get(device)
        if not d:
            return keyart.away("piano")
        channel, start, velocity = whole(w.get("channel"), 1, 16, 10), whole(w.get("start"), 0, 127, 36), whole(w.get("velocity"), 1, 127, 100)
        rows, cols = {"2x4": (2, 4), "8x8": (8, 8)}.get(w.get("size"), (4, 4))
        lit, fits = (d.get("notes") or {}).get(str(channel)) or {}, wide >= cols and high >= rows

        def key(note):
            sent = {"do": "midi.hold", "device": device, "note": note, "channel": channel, "velocity": velocity}
            face = keyart.big(note_name(note)) if w.get("names") is not False else {"t": "icon", "icon": "music"}
            face |= {"off": not d.get("online"), "fill": "on" if str(note) in lit else None, "do": [{**sent, "down": True}, {**sent, "down": False}]}
            # The lowest note is at the bottom left, as on the screens.
            return {**face, "at": [(note - start) % cols, rows - 1 - (note - start) // cols]} if fits else face

        faces = [key(note) for note in range(start, min(start + rows * cols, 128))]
        return {"faces": faces} if fits else {"faces": faces, "more": True}

    def wanted(self):
        return bool(self.surface and self.surface.keys)

    def watching(self):
        return sorted(self.surface.keys) if self.surface else ()

    async def start(self):
        self.path = self.data_dir / "midi.devices.json"
        self.wanted_names = [n for n in read_json(self.path, []) if isinstance(n, str) and n][:32]
        self.loop = asyncio.get_running_loop()
        self.ports = ports.Ports(self._incoming)
        self.found, self.opened_in, self.opened_out, self.failed = [], set(), set(), {}
        self.values, self.telling, self.broken = {}, None, False
        self.surface = Surface(self, self._echo, self._describe)
        self.manager = Manager(self, self._listing, {"use": self._flow_use, "remove": self._flow_remove})
        self.learning = Manager(self, lambda: {"items": self.surface.items(), "add": self.t("midi.learn"), "empty": self.t("midi.no_inputs")},
                                {"add": self._flow_learn, "edit": self.surface.edit, "remove": self.surface.remove})
        self.surface.start()
        await self._sync()

    async def stop(self):
        self.manager.close()
        self.learning.close()
        self.surface.stop()
        if self.telling:
            self.telling.cancel()
        await self._silence()
        await ports.call(self.ports.close)

    async def poll(self):
        await self._sync()

    async def _sync(self):
        """Open what was plugged in, forget what was pulled out."""
        if self.ports.midi:
            before = set(self.opened_out)
            try:
                self.found, self.opened_in, self.opened_out, self.failed = await ports.call(self.ports.sync, list(self.wanted_names))
                self.broken = False
            except Exception as e:
                # A server with no sound system, such as a container without /dev/snd.
                if not self.broken:
                    print(f"midi: {e!r}", flush=True)
                self.broken = True
            for name in before - self.opened_out:
                self.values.pop(name, None)
            if self.opened_out - before:
                self.surface.resync()
        self._tell()

    def status(self):
        if not self.ports.midi:
            return "error", self.t("midi.no_library")
        if self.broken:
            return "error", self.t("midi.no_system")
        if not self.wanted_names:
            return "warn", self.t("midi.none_yet"), "devices"
        lost = [n for n in self.wanted_names if n not in self.opened_in | self.opened_out]
        return ("warn", self.t("midi.unplugged", names=", ".join(lost)), "devices") if lost else None

    # What comes in

    def _incoming(self, name, message):
        # The library calls from a thread of its own.
        self.loop.call_soon_threadsafe(self._take, name, message)

    def _take(self, name, message):
        found = read(message)
        if not found:
            return
        kind, channel, number, level = found
        self._note(name, kind, channel, number, level)
        if kind == "program":
            self.surface.feed(f"{name}|program|{channel}|{number}")
        else:
            self.surface.feed(f"{name}|{kind}|{channel}|{number}", level)

    def _note(self, name, kind, channel, number, level):
        known = self.values.setdefault(name, {})
        if kind == "program":
            known[(kind, channel, 0)] = number + 1
        elif (kind, channel, number) in known or len(known) < MAX_VALUES:
            known[(kind, channel, number)] = level
        if self.telling is None:
            self.telling = self.loop.call_later(0.03, self._tell)

    def _tell(self):
        self.telling = None
        out = {}
        for name in self.wanted_names:
            notes, cc, pitch, program = {}, {}, {}, {}
            for (kind, channel, number), value in self.values.get(name, {}).items():
                if kind == "note" and value:
                    notes.setdefault(str(channel), {})[str(number)] = round(value, 2)
                elif kind == "cc":
                    cc.setdefault(str(channel), {})[str(number)] = round(value, 3)
                elif kind == "pitch":
                    pitch[str(channel)] = round(value, 3)
                elif kind == "program":
                    program[str(channel)] = {str(value): True}
            out[name] = {"online": name in self.opened_out, "input": name in self.opened_in, "notes": notes, "cc": cc, "pitch": pitch, "program": program,
                         "on": {c: {n: True for n, v in found.items() if v >= 0.5} for c, found in cc.items()}}
        first = self._first()
        # The names of ports can hold a dot, which a path to a value cannot: the ids are used there.
        listed = {self._id(n): {"name": n, **v} for n, v in out.items()}
        self.publish({"count": len(self.opened_in | self.opened_out), "devices": {**({FIRST: listed[self._id(first)]} if first else {}), **listed}})
        self.host.wake_automations()

    @staticmethod
    def _id(name):
        return "".join(c if c.isalnum() or c in "-_" else "_" for c in name)[:80]

    def _first(self):
        return next((n for n in self.wanted_names if n in self.opened_out), next(iter(self.wanted_names), None))

    # What goes out

    def _device(self, device):
        name = self._first() if device in (None, "", FIRST) else next((n for n in self.wanted_names if self._id(n) == device), None)
        if not self.ports.midi:
            raise RuntimeError(self.t("midi.no_library"))
        if not name:
            raise RuntimeError(self.t("midi.none_yet"))
        return name

    async def _send(self, device, message):
        name, found = self._device(device), read(message)
        if found and found[3] is not None:
            # Before it leaves: the device can repeat it before the call is over.
            self.surface.mark(f"{name}|{found[0]}|{found[1]}|{found[2]}", found[3])
        try:
            sent = await ports.call(self.ports.send, name, message)
        except Exception:
            sent = False
        if not sent:
            raise ConnectionError(self.t("midi.unplugged", names=name))
        if found:
            self._note(name, *found)

    def _echo(self, match, level):
        name, kind, channel, number = match.rsplit("|", 3)
        if name not in self.opened_out or kind == "program":
            return False
        channel, number, value = int(channel) - 1, int(number), round(level * 127)
        bend = round(level * 16383)
        message = [0xE0 | channel, bend & 127, bend >> 7] if kind == "pitch" else [(0x90 if kind == "note" else 0xB0) | channel, number, value]
        ports.call(self.ports.send, name, message)
        return True

    async def _silence(self):
        """A note left on would ring for ever once DashHub is gone."""
        for name, known in self.values.items():
            for (kind, channel, number), value in list(known.items()):
                if kind == "note" and value:
                    try:
                        await ports.call(self.ports.send, name, [0x80 | channel - 1, number, 0])
                    except Exception:
                        break

    @action("note", "midi.play_note", icon="music", active="midi.devices.{device}.notes.{channel}.{note}", guess=False, fields=[
        DEVICE, NOTE, field("length", "midi.length", kind="number", min=0.05, max=30, step=0.05, default=0.3, advanced=True), CHANNEL, VELOCITY])
    async def note(self, device=FIRST, note=60, length=0.3, channel=1, velocity=100):
        await self.hold(device, note, True, channel, velocity)
        try:
            await asyncio.sleep(min(max(float(length or 0.3), 0.05), 30))
        finally:
            await self.hold(device, note, False, channel)

    @action("hold", "midi.hold", icon="music", fields=[DEVICE, NOTE, field("down", "midi.down", kind="bool", default=True), CHANNEL, VELOCITY], section="midi.section_more")
    async def hold(self, device=FIRST, note=60, down=True, channel=1, velocity=100):
        channel, note = whole(channel, 1, 16, 1) - 1, whole(note, 0, 127, 60)
        await self._send(device, [0x90 | channel, note, whole(velocity, 1, 127, 100)] if down else [0x80 | channel, note, 0])

    @action("cc", "midi.send_cc", icon="sliders", fields=[DEVICE, NUMBER, field("value", "midi.value", kind="number", min=0, max=127, default=127), CHANNEL], section="midi.section_more")
    async def cc(self, device=FIRST, number=1, value=127, channel=1):
        await self._send(device, [0xB0 | whole(channel, 1, 16, 1) - 1, whole(number, 0, 127, 1), whole(value, 0, 127)])

    @action("toggle", "midi.toggle", icon="bolt", active="midi.devices.{device}.on.{channel}.{number}", fields=[DEVICE, NUMBER, CHANNEL])
    async def toggle(self, device=FIRST, number=1, channel=1):
        now = self.values.get(self._device(device), {}).get(("cc", whole(channel, 1, 16, 1), whole(number, 0, 127, 1))) or 0
        await self.cc(device, number, 0 if now >= 0.5 else 127, channel)

    @action("program", "midi.program", icon="list", active="midi.devices.{device}.program.{channel}.{program}", select=True, fields=[
        DEVICE, field("program", "midi.program_number", kind="number", min=1, max=128, default=1), field("bank", "midi.bank", kind="number", min=0, max=16383, advanced=True), CHANNEL])
    async def program(self, device=FIRST, program=1, bank=None, channel=1):
        at = whole(channel, 1, 16, 1) - 1
        if bank not in (None, ""):
            bank = whole(bank, 0, 16383)
            await self._send(device, [0xB0 | at, 0, bank >> 7])
            await self._send(device, [0xB0 | at, 32, bank & 127])
        await self._send(device, [0xC0 | at, whole(program, 1, 128, 1) - 1])

    @action("pitch_send", "midi.send_pitch", icon="sliders", fields=[DEVICE, field("value", "midi.pitch_value", kind="number", min=-1, max=1, step=0.05, default=0), CHANNEL], section="midi.section_more")
    async def pitch_send(self, device=FIRST, value=0, channel=1):
        bend = min(max(round((float(value or 0) + 1) * 8192), 0), 16383)
        await self._send(device, [0xE0 | whole(channel, 1, 16, 1) - 1, bend & 127, bend >> 7])

    @action("transport", "midi.transport", icon="play", fields=[
        DEVICE, field("what", "midi.what", kind="select", choices=[[k, f"midi.t_{k}"] for k in TRANSPORT], default="play")])
    async def transport(self, device=FIRST, what="play"):
        if what not in TRANSPORT:
            raise ValueError(what)
        await self._send(device, [0xF0, 0x7F, 0x7F, 0x06, TRANSPORT[what], 0xF7])

    @action("quiet", "midi.quiet", icon="volume-off", fields=[DEVICE])
    async def quiet(self, device=FIRST):
        for channel in range(16):
            await self._send(device, [0xB0 | channel, 123, 0])
        self.values[self._device(device)] = {k: v for k, v in self.values.get(self._device(device), {}).items() if k[0] != "note"}
        self._tell()

    @control("level", "midi.level", icon="sliders", value="midi.devices.{device}.cc.{channel}.{number}", fields=[DEVICE, NUMBER, CHANNEL])
    async def level(self, value, device=FIRST, number=1, channel=1):
        await self.cc(device, number, round(value * 127), channel)

    @control("pitch", "midi.pitch", icon="sliders", value="midi.devices.{device}.pitch.{channel}", fields=[DEVICE, CHANNEL])
    async def pitch(self, value, device=FIRST, channel=1):
        await self.pitch_send(device, value * 2 - 1, channel)

    # Lists for the editor

    def routes(self):
        return [("GET", "manage", self.manager.get), ("POST", "manage", self.manager.post), ("GET", "inputs", self.learning.get), ("POST", "inputs", self.learning.post),
                ("GET", "devices", self._devices_route), ("GET", "notes", self._notes_route), ("GET", "numbers", self._numbers_route)]

    async def _devices_route(self, _):
        first = self._first()
        return web.json_response([{"value": FIRST, "label": self.t("midi.first_device"), "icon": "piano", **({"hint": first} if first else {})},
                                  *({"value": self._id(n), "label": n, "icon": "piano"} for n in self.wanted_names)])

    async def _notes_route(self, req):
        white = req.query.get("white")
        return web.json_response([{"value": n, "label": note_name(n), "hint": str(n)} for n in range(128) if not white or n % 12 == 0])

    async def _numbers_route(self, _):
        return web.json_response([{"value": n, "label": f"{n} · {self.t(KNOWN_CC[n])}" if n in KNOWN_CC else str(n)} for n in [*KNOWN_CC, *(n for n in range(120) if n not in KNOWN_CC)]])

    def _describe(self, match):
        name, kind, channel, number = match.rsplit("|", 3)
        what = {"note": note_name(int(number)), "cc": f"CC {number}", "program": self.t("midi.program_n", n=int(number) + 1), "pitch": self.t("midi.pitch")}[kind]
        return f"{what} · {name}" + (f" · {self.t('midi.channel_n', n=channel)}" if channel != "1" else "")

    def _listing(self):
        items = []
        for n in self.wanted_names:
            sides = [self.t(k) for k, side in (("midi.sends", self.opened_in), ("midi.receives", self.opened_out)) if n in side]
            items.append({"id": n, "label": n, "icon": "piano", "online": bool(sides), "detail": ", ".join(sides) or self.t("midi.not_plugged"), "warn": n in self.failed,
                          "status": self.t("midi.busy") if n in self.failed else "", "actions": [{"do": "remove", "label": self.t("midi.stop_using"), "icon": "trash", "danger": True}]})
        found = [{"id": n, "label": n, "icon": "piano", "do": "use"} for n in self.found if n not in self.wanted_names]
        if sys.platform != "win32" and self.ports.midi and not self.broken and ports.VIRTUAL not in self.wanted_names:
            found.append({"id": ports.VIRTUAL, "label": ports.VIRTUAL, "detail": self.t("midi.virtual"), "icon": "music", "do": "use"})
        return {"items": items, "found": found, "found_title": self.t("midi.plugged_in"), "empty": self.t("midi.no_library" if not self.ports.midi else "midi.no_system" if self.broken else "midi.nothing_found")}

    async def _keep(self, names):
        self.wanted_names = names
        write_json(self.path, names)
        await self._sync()
        self.refresh()

    async def _flow_use(self, flow, row, _):
        if row not in self.found and row != ports.VIRTUAL:
            raise LookupError(self.t("midi.not_plugged"))
        await self._keep([*self.wanted_names, row])
        if row in self.failed:
            raise RuntimeError(self.t("midi.busy"))

    async def _flow_remove(self, flow, row, _):
        await self._keep([n for n in self.wanted_names if n != row])

    async def _flow_learn(self, flow, *_):
        if not self.opened_in:
            raise RuntimeError(self.t("midi.none_yet"))
        title = self.t("midi.learn")
        flow.tell(title, self.t("midi.move_something"))
        await self.surface.ask(flow, title, {"match": await self.surface.heard()})

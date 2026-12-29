"""MIDI against simulated ports: no driver and no instrument is involved."""
import asyncio
import importlib
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("dashhub_ext_midi", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
midi = importlib.util.module_from_spec(spec)
sys.modules["dashhub_ext_midi"] = midi
spec.loader.exec_module(midi)
ports = importlib.import_module("dashhub_ext_midi.ports")
ports.SEQUENCER = str(HERE)


class Rtmidi:
    """The library, with ports that can be plugged and pulled."""

    ins, outs, sent, live, busy = [], [], [], {}, set()

    class MidiIn:
        def __init__(self, name=None):
            self.port = None

        def get_ports(self):
            return list(Rtmidi.ins)

        def open_port(self, index, name=None):
            if Rtmidi.ins[index] in Rtmidi.busy:
                raise OSError("busy")
            self.port = Rtmidi.live[Rtmidi.ins[index]] = self

        def open_virtual_port(self, name):
            Rtmidi.live[name] = self

        def ignore_types(self, **kwargs):
            pass

        def set_callback(self, fn):
            self.fn = fn

        def close_port(self):
            pass

        def delete(self):
            pass

    class MidiOut(MidiIn):
        def get_ports(self):
            return list(Rtmidi.outs)

        def open_port(self, index, name=None):
            self.port = Rtmidi.outs[index]

        def send_message(self, message):
            Rtmidi.sent.append(list(message))


class Host:
    def __init__(self):
        self.state, self.data, self.deck, self.watchers = {}, Path(tempfile.mkdtemp()), {}, {}
        self.ran, self.moved = [], []
        self.controls = {"windows.volume": ({"value": "windows.volume", "label": "Volume", "fields": []}, None)}
        self.actions = {"windows.mute": ({"active": "windows.muted", "label": "Mute", "fields": []}, None)}
        self.usage = SimpleNamespace(changed=lambda: None)

    def set_state(self, key, value):
        self.state[key] = value
        for callback in tuple(self.watchers.get(key, ())):
            callback(value, 0)

    def observe_state(self, key, callback):
        self.watchers.setdefault(key, set()).add(callback)
        return lambda: self.watchers[key].discard(callback)

    def kick(self, *_):
        pass

    def wake_automations(self):
        pass

    async def run(self, actions):
        self.ran.append(actions)
        return {"client": [], "errors": []}

    async def set_control(self, widget, value):
        self.moved.append((widget["control"], round(value, 2)))
        self.set_state("windows", {**self.state.get("windows", {}), "volume": value})


class Req(dict):
    def __init__(self, body=None, role="admin", **query):
        super().__init__(role=role)
        self.body, self.query, self.content_length = body, query, 10

    async def json(self):
        return self.body


async def until(check, what, seconds=8):
    for _ in range(int(seconds / 0.02)):
        if check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError(f"never happened: {what}")


async def answered(manager, body):
    out = json.loads((await manager.post(Req(body))).text)
    for _ in range(400):
        if not out["step"] or not out["step"].get("busy") or out["step"].get("text"):
            return out
        await asyncio.sleep(0.02)
        out = json.loads((await manager.get(Req(step="1"))).text)
    raise AssertionError("still busy")


def test_messages():
    assert midi.read([0x90, 60, 127]) == ("note", 1, 60, 1.0) and midi.read([0x80, 60, 64]) == ("note", 1, 60, 0.0) and midi.read([0x99, 36, 0])[3] == 0
    assert midi.read([0xB2, 7, 127]) == ("cc", 3, 7, 1.0) and midi.read([0xC0, 4]) == ("program", 1, 4, None)
    assert midi.read([0xE0, 0, 0])[3] == 0 and midi.read([0xE0, 127, 127])[3] == 1
    for junk in ([], [0xF8], [0x10, 1, 2], [0x90, 200, 1], [0xF0, 1, 0xF7]):
        assert midi.read(junk) is None, junk
    assert midi.note_name(60) == "C4"
    real = ports.sys.platform
    try:
        ports.sys.platform = "win32"
        assert ports.bare("nanoKONTROL2 1") == ports.bare("nanoKONTROL2 3") == "nanoKONTROL2"
        ports.sys.platform = "linux"
        assert ports.bare("nanoKONTROL2:nanoKONTROL2 MIDI 1 20:0") == ports.bare("nanoKONTROL2:nanoKONTROL2 MIDI 1 24:0") == "nanoKONTROL2"
        assert ports.bare("Launchpad:Launchpad MIDI 2 20:1") != ports.bare("Launchpad:Launchpad MIDI 1 20:0")
        ports.sys.platform = "darwin"
        assert ports.bare("IAC Driver Bus 1") == "IAC Driver Bus 1"
    finally:
        ports.sys.platform = real


async def test_missing():
    ports.library = lambda: None
    host = Host()
    p = midi.Midi(host, HERE)
    await p.start()
    await p.poll()
    assert p.status()[0] == "error" and host.state["midi"] == {"count": 0, "devices": {}}
    try:
        await p.cc()
        raise AssertionError
    except RuntimeError:
        pass
    await p.stop()


async def test_no_sound():
    class Bare:
        class MidiIn:
            def __init__(self, name=None):
                raise SystemError("no ALSA sequencer")

    real = ports.sys.platform, ports.SEQUENCER
    ports.sys.platform, ports.SEQUENCER = "linux", str(HERE / "missing")
    try:
        ports.Ports(None).sync([])
        raise AssertionError("ALSA is not asked when it has no device")
    except OSError as e:
        assert "missing" in str(e)
    finally:
        ports.sys.platform, ports.SEQUENCER = real
    ports.library = lambda: Bare
    p = midi.Midi(Host(), HERE)
    await p.start()
    await p.poll()
    assert p.status()[0] == "error" and json.loads((await p.manager.get(Req())).text)["empty"]
    await p.stop()


async def test_plugin():
    ports.library = lambda: Rtmidi
    rank = " 1" if sys.platform == "win32" else ""
    Rtmidi.ins, Rtmidi.outs = [f"Desk.Pro{rank}"], [f"Desk.Pro{rank}"]
    host = Host()
    p = midi.Midi(host, HERE)
    await p.start()
    assert p.status()[0] == "warn" and not Rtmidi.live, "nothing is opened before the owner chooses it"
    out = json.loads((await p.manager.get(Req())).text)
    assert out["found"][0]["id"] == "Desk.Pro"
    out = await answered(p.manager, {"do": "use", "id": "Desk.Pro"})
    assert out["items"][0]["online"] and p.status() is None
    desk = lambda: Rtmidi.live[f"Desk.Pro{rank}"]  # noqa: E731
    state = lambda: host.state["midi"]["devices"]["default"]  # noqa: E731
    # Out: notes, controls, program, pitch, transport.
    await p.note(note=60, length=0.05)
    await p.level(0.5, number=7)
    await p.toggle(number=20)
    await p.toggle(number=20)
    await p.program(program=5, bank=129)
    await p.pitch(0.5)
    await p.transport(what="record")
    assert Rtmidi.sent == [[0x90, 60, 100], [0x80, 60, 0], [0xB0, 7, 64], [0xB0, 20, 127], [0xB0, 20, 0], [0xB0, 0, 1], [0xB0, 32, 1], [0xC0, 4], [0xE0, 0, 64],
                           [0xF0, 0x7F, 0x7F, 6, 6, 0xF7]], Rtmidi.sent
    await until(lambda: state()["cc"].get("1", {}).get("7") == 0.504 and state()["program"] == {"1": {"5": True}}, "what was sent is shown")
    assert "Desk_Pro" in host.state["midi"]["devices"], "an id without a dot"
    # In: a key held on the desk is lit, then released.
    desk().fn(([0x90, 64, 100], 0))
    await until(lambda: "64" in state()["notes"].get("1", {}), "a key goes down")
    desk().fn(([0x90, 64, 0], 0))
    await until(lambda: not state()["notes"], "a key comes up")
    # Learn a fader, which moves the volume and follows it.
    host.set_state("windows", {"volume": 0.2, "muted": False})
    out = await answered(p.learning, {"do": "add"})
    desk().fn(([0xB0, 12, 90], 0))
    for _ in range(200):
        out = json.loads((await p.learning.get(Req(step="1"))).text)
        if not out["step"].get("busy"):
            break
        await asyncio.sleep(0.02)
    assert out["step"]["text"].startswith("CC 12"), out["step"]
    Rtmidi.sent.clear()
    await answered(p.learning, {"do": "answer", "values": {"in_name": "Fader", "in_does": "slider", "control": "windows.volume"}})
    await until(lambda: [0xB0, 12, 25] in Rtmidi.sent, "a motorized fader goes to the volume")
    desk().fn(([0xB0, 12, 25], 0))
    await asyncio.sleep(0.15)
    assert not host.moved, "its own echo moves nothing"
    # A slider moved by hand on a screen sends many values, and each one can come back.
    for value in (10, 20, 30):
        await p.cc(number=12, value=value)
    for value in (10, 20, 30):
        desk().fn(([0xB0, 12, value], 0))
    await asyncio.sleep(0.15)
    assert not host.moved, "none of its echoes moves anything"
    desk().fn(([0xB0, 12, 127], 0))
    await until(lambda: host.moved == [("windows.volume", 1.0)], "the volume moves")
    # A learned button lights up with what it switches.
    p.surface.rows.append({"id": "b", "name": "Mute", "match": "Desk.Pro|note|1|40", "does": "button", "actions": [{"do": "windows.mute"}], "feedback": True})
    p.surface._watch()
    desk().fn(([0x90, 40, 127], 0))
    desk().fn(([0x80, 40, 0], 0))
    await until(lambda: len(host.ran) == 1, "one press, one run")
    Rtmidi.sent.clear()
    host.set_state("windows", {"volume": 1.0, "muted": True})
    await until(lambda: [0x90, 40, 127] in Rtmidi.sent, "the button lights up")
    # DashHub starts again: the extension the fader follows is only there later.
    assert p.wanted() and p.watching() == ["windows"]
    await p.stop()
    late, host.controls = host.controls, {}
    host.actions, actions = {}, host.actions
    p = midi.Midi(host, HERE)
    Rtmidi.sent.clear()
    midi.Surface.__init__.__globals__["AGAIN"] = 0.05
    await p.start()
    await asyncio.sleep(0.1)
    assert not Rtmidi.sent and not p.wanted()
    host.controls, host.actions = late, actions
    await until(lambda: [0xB0, 12, 127] in Rtmidi.sent, "the fader takes its place once the volume is known")
    p.surface.rows.append({"id": "b", "name": "Mute", "match": "Desk.Pro|note|1|40", "does": "button", "actions": [{"do": "windows.mute"}], "feedback": True})
    p.surface._watch()
    # Pulled out: nothing it showed is kept. Plugged back under another rank: opened again, and told everything again.
    Rtmidi.ins, Rtmidi.outs = [], []
    await p.poll()
    assert not state()["online"] and not state()["cc"] and p.status()[0] == "warn"
    try:
        await p.cc()
        raise AssertionError("sending to nothing must say so")
    except ConnectionError:
        pass
    Rtmidi.sent.clear()
    Rtmidi.ins, Rtmidi.outs = [f"Other{rank}", f"Desk.Pro{' 2' if rank else ''}"], [f"Other{rank}", f"Desk.Pro{' 2' if rank else ''}"]
    await p.poll()
    assert state()["online"]
    await until(lambda: [0x90, 40, 127] in Rtmidi.sent and [0xB0, 12, 127] in Rtmidi.sent, "lights and faders come back")
    # A port another program holds is said.
    Rtmidi.busy = {f"Other{rank}"}
    out = await answered(p.manager, {"do": "use", "id": "Other"})
    assert out["step"]["error"] and out["items"][1]["warn"]
    # Nothing is left ringing.
    await p.hold(note=72, down=True)
    Rtmidi.sent.clear()
    await p.stop()
    assert [0x80, 72, 0] in Rtmidi.sent


def test_deck():
    p = midi.Midi.__new__(midi.Midi)
    p.host = type("Host", (), {"state": {"midi": {"devices": {"default": {"online": True, "notes": {"10": {"36": 1}}}}}}})()
    out = p.stream_deck({"type": "midi.pads"}, 3, 3)
    first = out["faces"][0]
    assert out["more"] and len(out["faces"]) == 16 and first["fill"] == "on" and [a["down"] for a in first["do"]] == [True, False]
    assert first["do"][0] == {"do": "midi.hold", "device": "default", "note": 36, "channel": 10, "velocity": 100, "down": True}
    assert p.stream_deck({"type": "midi.pads", "size": "2x4"}, 4, 2)["faces"][0]["at"] == [0, 1]


test_messages()
test_deck()
asyncio.run(test_missing())
asyncio.run(test_no_sound())
asyncio.run(test_plugin())
print("midi OK")

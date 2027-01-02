import asyncio
import importlib.util
import json
import math
import os
import sys
import tempfile
import time
from array import array
from datetime import datetime
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location("clips_plugin", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
clips = importlib.util.module_from_spec(spec)
sys.modules["clips_plugin"] = clips
spec.loader.exec_module(clips)
plans = sys.modules["clips_plugin.plan"]
linux = importlib.import_module("clips_plugin.linux")
GB = plans.GB
MEMORY = 32 * GB

DESK = {"monitors": [{"id": "A", "name": "Desk", "width": 2560, "height": 1440, "hz": 165, "primary": True}, {"id": "B", "name": "", "width": 1080, "height": 1920, "hz": 60, "primary": False}],
        "audio": [{"id": "default", "kind": "output", "name": ""}, {"id": "x", "kind": "input", "name": "Yeti"}, {"id": "cs2.exe", "kind": "app", "name": "cs2"}],
        "hardware": True, "hevc": True, "dedicated": True}


def planned(memory=32 * GB, machine=None, on="", **config):
    machine = {**DESK, **(machine or {})}
    out = plans.plan(config, machine, memory, screen=plans.chosen(machine, [on])[0])
    return out["width"], out["height"], out["fps"], out["seconds"], out


assert planned()[:4] == (2560, 1440, 60, 30)
assert planned(machine={"dedicated": False})[:4] == (1920, 1080, 60, 30), "a graphics chip in the processor gets less to do"
assert planned(machine={"hardware": False})[:4] == (1280, 720, 30, 20), "the processor alone gets the least"
assert planned(memory=6 * GB)[3] == 20
assert planned(**plans.PROFILES["ultimate"])[:4] == (2560, 1440, 165, 60)
assert planned(**plans.PROFILES["low"])[:4] == (1280, 720, 30, 20)
assert planned(on="B", resolution="720")[:3] == (720, 1280, 60), "a screen on its side keeps its short side"
assert planned(on="gone")[4]["monitor"] == "A" and planned(resolution="2160", fps="240")[:3] == (2560, 1440, 165), "never more than the screen shows"
assert planned(resolution="2160", fps="60", machine={"hardware": False})[:3] == (1280, 720, 30)
assert planned(seconds="nonsense")[3] == 30 and planned(seconds="99999")[3] == 1800 and planned(seconds="0")[3] == 5
assert plans.plan({}, {"monitors": [], "hardware": True}, GB)["width"] == 1920, "no list of screens is not a reason to stop"
assert [s["id"] for s in plans.chosen(DESK, ["B", "A", "gone"])] == ["A", "B"] and [s["id"] for s in plans.chosen(DESK, [])] == ["A"]
assert plans.numbers(DESK) == {"A": 1, "B": 2}
assert plans.numbers({"monitors": [{"id": r"\\.\DISPLAY2"}, {"id": r"\\.\DISPLAY10"}, {"id": r"\\.\DISPLAY1"}]}) == {r"\\.\DISPLAY1": 1, r"\\.\DISPLAY2": 2, r"\\.\DISPLAY10": 3}
assert plans.plan({"seconds": "1800"}, DESK, 8 * GB, count=2)["megabytes"] * 2 <= 1100, "two screens share the memory of one"
assert planned(format="h265")[4]["hevc"] and planned(format="h265")[4]["bitrate"] < planned()[4]["bitrate"]
assert not planned(format="h265", machine={"hevc": False})[4]["hevc"], "a card that lost H.265 falls back"
assert planned(seconds="1800", memory=8 * GB)[4]["megabytes"] <= 1100, "the buffer never takes more than an eighth of the memory"
assert not planned(**plans.PROFILES["medium"])[4]["native"] and planned()[4]["native"]

assert planned(resolution="1080", fps="15", bitrate="40")[4]["bitrate"] == 40_000_000, "a bitrate typed by hand does not follow the frame rate"
assert [planned(**plans.PROFILES[name])[4]["bitrate"] for name in ("low", "medium", "high")] == [4_000_000, 12_000_000, 30_000_000]
assert planned(bitrate="9999")[4]["bitrate"] == 100_000_000 and planned(bitrate="80", machine={"hardware": False})[4]["bitrate"] == 8_000_000
assert planned(bitrate="nonsense")[4]["bitrate"] == planned(bitrate="auto")[4]["bitrate"] == planned()[4]["bitrate"]
assert planned(bitrate="100", seconds="1800", memory=8 * GB)[4]["megabytes"] <= 1100, "it still fits in the memory"

assert plans.sources([{"value": "output:default", "level": 50}, {"value": "cs2.exe", "level": 999}, {"value": "output:default"}, "x", {}, None]) == [
    {"id": "default", "kind": "output", "level": 0.5, "label": "default"}, {"id": "cs2.exe", "kind": "app", "level": 2.0, "label": "cs2.exe"}]
assert plans.sources([{"value": "input:default", "on": False}, {"value": "output:default", "on": True}])[0]["kind"] == "output"
assert plans.sources(None) == [] and plans.sources([{"value": "output:{0.0}:x"}])[0]["id"] == "{0.0}:x"

only = plans.sources([{"value": "output:default"}])
assert [(s["id"], s["level"], s["ear"]) for s in plans.listening(only, [{"value": "input:mic", "on": False}])] == [("default", 1.0, False), ("mic", 0, True)], "it is heard without being in the clip"
both = plans.sources([{"value": "input:mic", "level": 50}, {"value": "output:default"}])
assert [(s["id"], s["level"], s["ear"]) for s in plans.listening(both, [{"value": "input:mic"}])] == [("mic", 0.5, True), ("default", 1.0, False)], "one microphone is opened once"
assert not any(s["ear"] for s in plans.listening(both, []))
wide = plans.plan({"seconds": "20"}, DESK, MEMORY, around=70)
assert (wide["seconds"], wide["kept"]) == (20, 70) and planned(seconds="60")[4]["kept"] == 60, "a clip made by hand keeps its length"
assert [plans.stirred(m, 8_000_000) for m in ([0] * 20, [100_000] * 20, [100_000] * 15 + [400_000] * 5)] == [False, None, True]

ear = sys.modules["clips_plugin.ear"]
words = ["oh my god", "c'est pas possible", "まじで"]
assert [ear.said(t, words) for t in ("Oh, my GOD!", "Oh mon Dieu, c’est pas possible !", "え、まじで？", "oh my goddess", "")] == ["oh my god", "c'est pas possible", "まじで", None, None]

at = datetime(2026, 12, 24, 15, 4, 5)
assert clips.file_name("Baldur's Gate 3: Deluxe?", at) == "Baldur's Gate 3 Deluxe 2026-12-24 15.04.05"
assert clips.file_name("", at).startswith("Clip ") and clips.file_name("../..", at).startswith("Clip ") and clips.file_name("CON", at).startswith("CON_ ")

fields = {f["key"]: f for f in clips.Clips.settings}
for values in fields["profile"]["sets"].values():
    for key, value in values.items():
        assert value in [c[0] for c in fields[key]["choices"]], f"{key}={value} is not in the list"
assert set(fields["profile"]["sets"]) | {"custom"} == {c[0] for c in fields["profile"]["choices"]}

assert linux.screens("DP-1|2560x1440\nHDMI-A-1|1920x1080\n", "DP-1 connected primary 2560x1440+1920+0 (normal)\n   2560x1440  59.95 + 164.96*\n") == [
    {"id": "DP-1", "name": "DP-1", "width": 2560, "height": 1440, "area": [1920, 0, 2560, 1440], "hz": 165, "primary": True},
    {"id": "HDMI-A-1", "name": "HDMI-A-1", "width": 1920, "height": 1080, "area": None, "hz": 60, "primary": False}]
assert linux.codecs("section=gpu_info\nvendor|amd\nsection=video_codecs\nh264\nhevc\nsection=image_formats\njpeg") == {"h264", "hevc"}
assert [linux.length_for(s, 60) for s in (5, 10, 15, 30, 45, 60)] == [10, 10, 30, 30, None, None]
args = linux.arguments({**planned(resolution="1080")[4], "monitor": "DP-1"}, plans.sources([{"value": "output:default"}, {"value": "input:mic", "level": 0}, {"value": "app:Firefox"}]), "/v", False)
assert args[:4] == ["-w", "DP-1", "-s", "1920x1080"] and args[-1] == "default_output|app:Firefox", args
assert linux.arguments(planned()[4], [], "/v", True)[:4] == ["-w", "portal", "-restore-portal-session", "yes"] and "-a" not in linux.arguments(planned()[4], [], "/v", True)

assert "-r" in linux.arguments(planned()[4], [], "/v", False) and "-r" not in linux.arguments(planned()[4], [], "/v.mp4", False, replay=False)


class Proc:
    pid = 0


async def queued():
    r, sent = linux.Recorder(None), []
    r.proc, r.total, r._signal = Proc(), 60, lambda _proc, number: sent.append(number)
    with mock.patch.multiple(linux.signal, SIGUSR1=10, SIGRTMIN=34, create=True):
        await r.save(1, "a", 60)
        await r.save(2, "b", 10)
        assert sent == [10], "one request at a time"
        r.forget(1)
        assert sent == [10, 35] and [s[0] for s in r.saves] == [2], "a clip given up does not hold the next one"


asyncio.run(queued())


async def stuck():
    r, killed = linux.Recorder(None), []
    r.plan, r.sources = planned()[4], []
    proc = mock.Mock(returncode=None, kill=lambda: killed.append(True), wait=asyncio.Event().wait)
    with mock.patch.object(linux, "command", lambda: ["x"]), mock.patch.object(linux, "PATIENCE", 0.1), mock.patch.object(linux, "wayland", lambda: True), \
            mock.patch.object(linux.asyncio, "create_subprocess_exec", mock.AsyncMock(return_value=proc)), mock.patch.object(linux, "which", lambda _name: None):
        try:
            await r.record(1, Path(tempfile.mkdtemp()) / "a.mp4")
            raise AssertionError("it waits for a screen nobody shares")
        except linux.Failed:
            assert killed == [True]
        r._signal = lambda *_: None
        await r.finish(1)
        await asyncio.sleep(0.5)
        assert killed == [True, True], "a recorder that does not end is ended"
        await r.levels([{"level": 0.4}])
        assert r.sources == [{"level": 0.4}], "the next video has the volumes of now"
    r.films[1]["end"].cancel()


asyncio.run(stuck())

with tempfile.TemporaryDirectory() as tmp:
    mine, other = Path(tmp, "Hades II 2026-12-24 15.04.05 (2).mp4.part"), Path(tmp, "film.mp4.part")
    mine.touch(), other.touch()
    screen = Path(tmp, "Clip 2026-12-24 15.04.05 screen 2.mp4.part")
    screen.touch()
    clips.sweep(Path(tmp))
    assert not mine.exists() and not screen.exists() and other.exists()

assert planned(seconds="1800")[4]["bitrate"] > plans.plan({"seconds": "1800"}, DESK, 32 << 30, 3)["bitrate"]


class Engine:
    made, opened, sent, broken, slow, desk, motion = [], [], [], None, False, DESK, [10_000_000] * 20

    def __init__(self, tell):
        self.tell, self.alive = tell, False

    async def look(self):
        if Engine.broken:
            raise clips.Failed(Engine.broken)
        return Engine.desk

    async def open(self, plans, heard):
        self.alive = True
        Engine.made.append(self)
        for screen, plan in enumerate(plans):
            self.opened.append((plan, heard))
            self.tell({"event": "ready", "screen": screen, "hardware": True, "hevc": plan["hevc"], "width": plan["width"], "height": plan["height"], "fps": plan["fps"]})

    async def save(self, number, path, seconds, screen):
        self.sent.append((path.name, seconds))

        def done():
            path.write_bytes(b"x")
            self.tell({"event": "saved", "id": number, "path": str(path), "seconds": seconds})
        asyncio.get_running_loop().call_later(0.05 if self.slow else 0, done)

    def forget(self, number):
        pass

    async def record(self, number, path, screen, since=None):
        self.since = since
        if self.slow:
            await asyncio.sleep(60)
        self.rolls = {**getattr(self, "rolls", {}), number: (path, screen)}

    async def pause(self, number, on):
        self.sent.append(("pause", on))

    async def finish(self, number):
        self.cut(number)

    def cut(self, number, **more):
        if number not in getattr(self, "rolls", {}):
            return
        path, screen = self.rolls.pop(number)
        path.write_bytes(b"x")
        self.tell({"event": "recorded", "id": number, "path": str(path), "seconds": 5, "screen": screen, **more})

    async def look_back(self, number, seconds, screen):
        self.tell({"event": "looked", "id": number, "motion": Engine.motion, "screen": screen})

    async def levels(self, heard):
        self.sent.append([s["level"] for s in heard])

    async def close(self):
        self.alive = False


class Host:
    def __init__(self):
        self.state, self.plugins, self.notes, self.published = {}, {"games": 1, "discord": 1}, [], 0
        self.settings, self.managed, self.ran = {"port": 1}, True, []

    async def run(self, actions):
        self.ran += actions

    def set_state(self, key, value):
        self.state[key] = value

    def publish(self, *_):
        self.published += 1

    def enabled(self, _plugin):
        return True

    def notify(self, *args, **more):
        self.notes.append((*args, more.get("actions")))


ADMIN = {"role": "admin"}


async def refused(what):
    try:
        await what
    except RuntimeError as e:
        return str(e)
    raise AssertionError("nothing was refused")


async def main(folder):
    clips.Engine = Engine
    # The length of a clip follows the memory of the PC, and some build servers have less than 8 GB.
    clips.psutil = mock.Mock(**{"virtual_memory.return_value.total": MEMORY})
    host = Host()
    p = clips.Clips(host, HERE)
    p.config = {"folder": str(folder / "new" / "clips"), "when": "game"}
    await p.start()
    toasts = []

    async def toast(title, body, on_answer=None, **_):
        toasts.append((title, body, on_answer))

    clips.overlay = mock.Mock(notify=toast)
    assert p.wanted() and p.watching() == ["games"]

    await p.poll()
    assert not Engine.opened and not host.state["clips"]["recording"], "no game, no program"
    assert "off" in (await refused(p.save())).lower()

    host.state["games"] = {"playing": True, "running": "Hades II"}
    await p.poll()
    await p.poll()
    engine = Engine.made[-1]
    assert len(engine.opened) == 1 and host.state["clips"]["recording"] and p.status()[0] == "ok"
    await asyncio.gather(p.save(), p.save("10"))
    names = [name for name, _ in engine.sent]
    assert len(set(names)) == 2 and all(n.startswith("Hades II ") for n in names) and sorted(s for _, s in engine.sent) == [10, 30], engine.sent
    assert host.state["clips"]["last"]["seconds"] in (10, 30) and len(host.notes) == 2 and not host.state["clips"]["saving"]
    assert p.redact("clips", host.state["clips"])["last"] == {}

    p.config["sources"] = [{"value": "output:default", "level": 40}]
    await p.configure()
    assert engine.sent[-1] == [0.4] and len(engine.opened) == 1, "a volume changes without losing what is in memory"
    assert len(toasts) == 2 and host.notes[0][-1] == [{"do": "clips.show", "name": names[0]}], (host.notes, names)
    toasts[0][2](0)
    await p.opening
    assert host.ran == [{"do": "clips.show", "name": toasts[0][1].partition(",")[0]}], "a click on the PC opens the same clip as a tap on a screen"
    p.config["fps"] = "30"
    await p.configure()
    engine = Engine.made[-1]
    assert len(engine.opened) == 2 and engine.opened[-1][0]["fps"] == 30

    engine.tell({"event": "error", "code": "no_device", "source": 0})
    assert p.status()[0] == "warn" and p.status()[2] == "sources"
    engine.tell({"event": "recovered", "source": 0})
    assert p.status()[0] == "ok"

    Engine.slow = True
    late = asyncio.create_task(p.save())
    while not p.saves:
        await asyncio.sleep(0.001)
    host.state["games"] = {"playing": False}
    await p.poll()
    await late
    assert not engine.alive, "the clip asked for as the game closed is written before the recording ends"

    await p.record_mode("start")
    engine = Engine.made[-1]
    assert engine.alive and host.state["clips"]["on"]
    host.state["games"] = {"playing": True}
    await p.poll()
    host.state["games"] = {"playing": False}
    await p.poll()
    assert not engine.alive, "the rule takes over again at its next change"
    host.state["games"] = {"playing": True}
    await p.poll()
    await p.record_mode()
    await p.poll()
    assert not engine.alive, "a key can stop it in the middle of a game"
    await p.record_mode()
    engine = Engine.made[-1]
    assert engine.alive

    host.state["games"] = {"playing": False}
    await p.poll()
    host.state["games"] = {"playing": True}
    await p.record_mode("stop")
    assert not engine.alive, "an automation that stops it as the game starts is heard"
    await p.record_mode("start")
    engine = Engine.made[-1]
    assert engine.alive

    engine.alive = False
    engine.tell({"event": "gone", "code": "stopped", "halted": True})
    await p.poll()
    assert not engine.alive and p.status()[0] == "ok", "stopped from the menu bar, it stays off"
    await p.record_mode("start")
    engine = Engine.made[-1]

    opened = len(engine.opened)
    engine.alive = False
    engine.tell({"event": "gone", "code": "stopped"})
    await p.poll()
    assert len(engine.opened) == opened and p.status()[0] == "error", "it waits before trying again"
    p.retry_at = 0
    await p.poll()
    engine = Engine.made[-1]
    assert engine.alive and p.status()[0] == "ok"
    engine.alive = False
    engine.tell({"event": "gone", "code": "permission", "refused": True})
    assert p.retry_at == float("inf"), "a refused screen is not asked for again"

    engine.alive = False
    host.state["games"] = {"playing": False}
    await p.poll()
    host.state["games"] = {"playing": True}
    await p.poll()
    engine = Engine.made[-1]
    assert engine.alive, "the next game asks again"
    engine.alive = False

    Engine.broken = "media_pack"
    await p.configure()
    assert p.status()[0] == "error" and "Media Feature Pack" in p.status()[1] and p.failures == 1
    Engine.broken = None
    await p.configure()
    clips.room_at, room = lambda _folder: 1000, clips.room_at
    assert "full" in await refused(p.save())
    clips.room_at = room
    assert room(folder / "not" / "there") > 0

    p.config.update(when="call")
    host.state["discord"] = {"channel": ""}
    await p.configure()
    assert not engine.alive
    host.state["discord"] = {"channel": "Lobby"}
    await p.poll()
    engine = Engine.made[-1]
    assert engine.alive
    host.enabled = lambda _plugin: False
    host.state["discord"] = {}
    await p.poll()
    assert p.status()[0] == "warn" and "Discord" in p.status()[1]

    try:
        await p._sources({"role": "control"})
        raise AssertionError("a screen must not list what this PC runs")
    except clips.web.HTTPForbidden:
        pass
    listed = json.loads((await p._sources(ADMIN)).text)
    assert [o["value"] for o in listed] == ["output:default", "app:cs2.exe", "input:x"]
    assert [o["value"] for o in json.loads((await p._microphones(ADMIN)).text)] == ["input:x"]
    assert [o["value"] for o in json.loads((await p._formats(ADMIN)).text)] == ["h264", "h265"]
    p.machine = {**DESK, "hevc": False}
    assert [o["value"] for o in json.loads((await p._formats(ADMIN)).text)] == ["h264"]
    await p.stop()
    for together in (True, False):
        clips.TOGETHER = together
        await screens(folder / f"two {together}", together)
        await filmed(folder / f"video {together}")
        if not clips.LINUX:
            await reactions(folder / f"auto {together}")
    await listened()


async def until(check):
    for _ in range(400):
        if check():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("timed out")


async def reactions(folder):
    Engine.sent.clear()
    Engine.slow = False
    host = Host()
    p = clips.Clips(host, HERE)
    p.config = {"folder": str(folder), "auto": True, "before": "30", "after": "1", "seconds": "15"}
    await p.start()
    clips.overlay.notify = mock.AsyncMock()
    await p.configure()
    engine = Engine.made[-1]
    plan, heard = Engine.opened[-1]
    assert (plan["seconds"], plan["kept"]) == (15, 32) and heard[-1]["ear"] and heard[-1]["level"] == 0
    await p.save()
    assert Engine.sent[-1][1] == 15

    await p._reacted("laugh", 0.1)
    await p._reacted("shout", 0.1)
    assert not p.moment, "too weak"
    Engine.motion = [0] * 20
    await p._reacted("laugh", 0.3)
    assert not p.moment, "nobody laughs that softly at a still desktop"
    Engine.motion = [1000] * 15 + [10_000_000] * 5
    await p._reacted("laugh", 0.15)
    assert p.moment and len(Engine.sent) == 1, "a softer laugh counts when the picture starts to move, and the clip waits for what follows"
    await asyncio.sleep(0.6)
    host.dictation = mock.Mock(**{"installed.return_value": "x"}, text=mock.AsyncMock(side_effect=["We should wait.", "Oh my God!"]))
    await p._spoke(b"")
    assert len(p.moment.why) == 1
    await p._spoke(b"")
    await until(lambda: len(Engine.sent) == 2)
    assert not p.moment and Engine.sent[-1][1] in (31, 32), Engine.sent[-1]
    await until(lambda: not p.moments)
    assert Engine.sent[-1][0].startswith("Laugh, oh my god ") and host.state["clips"]["last"]["why"] == "Laugh, oh my god" and "Laugh" in host.notes[-1][1]

    await p._reacted("laugh", 1)
    assert not p.moment, "the end of the same laugh is not another clip"
    p.rested = 0
    p.config.update(after="0")
    for _ in range(5):
        await p._reacted("shout", 1)
        await asyncio.sleep(0.02)
    await until(lambda: not p.moments)
    assert len(Engine.sent) == 3, "without any time after, one shout is still one clip"
    p.rested = 0

    heard = p._phrases()
    assert "no way" in heard and "clip that" in heard and "headshot" not in heard, "great plays and scares wait for the owner"
    p.config["banks"] = {"surprise": {"on": False}, "win": {"words": ["easy"]}, "kills": {}, "own": {"words": ["pineapple"]}}
    changed = p._phrases()
    assert "no way" not in changed and "headshot" in changed and {"easy", "pineapple"} <= set(changed) and "victory" not in changed, changed
    del p.config["banks"]

    p.config["reactions"] = ["words"]
    await p._reacted("shout", 1)
    assert not p.moment, "a reaction the owner left out"
    p.config.update(reactions=["shout"], after="60")
    await p._reacted("shout", 1)
    begun = asyncio.get_running_loop().time()
    await p.record_mode("stop")
    assert len(Engine.sent) == 4 and Engine.sent[-1][1] == 30 and not engine.alive and asyncio.get_running_loop().time() - begun < 5, "the game that closes does not lose the moment"
    await p.stop()
    p.config["auto"] = False
    await p.start()
    await p.configure()
    assert not any(s["ear"] for s in Engine.opened[-1][1]) and Engine.opened[-1][0]["kept"] == 15, "nothing listens when it is off"
    await p.stop()


async def listened():
    if not clips.CAN_HEAR:
        return
    quiet, tone = bytes(ear.HEARD * 2), array("h", [int(8000 * math.sin(i / 5)) for i in range(ear.HEARD)]).tobytes()
    assert max(ear.Model().hear(tone).values()) < 0.5, "a whistle is not a laugh"
    kinds, sentences = [], []

    async def reacted(kind, score):
        kinds.append((kind, score))

    async def spoke(pcm):
        sentences.append(len(pcm) // 4)

    e = ear.Ear(reacted, spoke)
    scores = iter([{"speech": s, "laugh": la, "shout": 0} for s, la in ((0, 0.9), (0, 0), (0.9, 0.8), (0.9, 0.6), (0, 0))])
    e._scores = lambda _window: next(scores)
    e.feed(quiet * 3)
    await e.task
    assert [round(s, 1) for k, s in kinds if k == "laugh"] == [0, 0, 0, 0.6, 0], "one window alone is a cough"
    assert sentences == [ear.HEARD + 2 * ear.HOP]

    broken, tries = ear.Ear(reacted), []
    broken._scores = lambda _window: tries.append(1) or 1 / 0
    broken.feed(quiet)
    await broken.task
    broken.feed(quiet)
    assert broken.broken and len(tries) == 1, "a model that does not load is not tried twice a second"

    from dashhub.ai.dictation import Dictation

    inside, most = [], []

    def slow(_name, _pcm):
        inside.append(1)
        most.append(len(inside))
        time.sleep(0.1)
        inside.pop()
        return "x"

    d = Dictation(tempfile.mkdtemp())
    d.installed, d._transcribe = lambda: "x", slow
    first = asyncio.create_task(d.text(b""))
    await asyncio.sleep(0.03)
    first.cancel()
    assert await d.text(b"") == "x" and first.cancelled() and max(most) == 1, "two threads never share the model"
    await d.close()


async def filmed(folder):
    Engine.sent.clear()
    Engine.slow = False
    host = Host()
    p = clips.Clips(host, HERE)
    p.config = {"folder": str(folder), "when": "manual"}
    await p.start()
    clips.overlay.notify = mock.AsyncMock()
    begun, ended = [{"do": "a.begin"}], [{"do": "a.end"}]

    def files():
        return sorted(f.name for f in folder.glob("*.mp4"))

    assert "video" in (await refused(p.video_pause())).lower()
    await p.video("stop", then=begun, **{"else": ended})
    assert not host.ran and not Engine.sent, "nothing to stop, nothing follows"

    await p.video(then=begun, **{"else": ended})
    engine = Engine.made[-1]
    assert host.state["clips"]["video"] and engine.alive and host.ran == begun, "it starts the recorder that the settings leave off"
    assert host.notes[-1][1] == "Recording started" and not clips.overlay.notify.await_count, "the video does not show its own banner"
    await p.video("start", then=begun)
    assert host.ran == begun and len(engine.rolls) == 1

    opened = len(Engine.opened)
    p.config["bitrate"] = "50"
    await p.configure()
    assert engine.alive and len(Engine.opened) == opened, "a new setting waits for the end of the video"

    await p.video_pause(then=begun, **{"else": ended})
    length = p.film.length()
    await asyncio.sleep(0.1)
    assert host.state["clips"]["video_paused"] and p.film.length() == length and Engine.sent == [("pause", True)]
    await p.video_pause("pause", then=begun)
    await p.video_pause("resume", **{"else": ended})
    assert not host.state["clips"]["video_paused"] and Engine.sent == [("pause", True), ("pause", False)] and host.ran == begun + begun + ended

    await p.video(notify=False, **{"else": ended})
    assert not host.state["clips"]["video"] and len(files()) == 1 and host.ran[-2:] == ended * 2 and len(host.notes) == 1, host.notes
    assert host.state["clips"]["last"]["seconds"] == 5 and host.state["clips_time"]["video"] == ""
    await p.poll()
    assert not engine.alive, "the recorder goes back to its rule"

    await p.video("start", notify=False)
    engine = Engine.made[-1]
    assert Engine.opened[-1][0]["bitrate"] == 50_000_000 and len(host.notes) == 1
    p.config["when"] = "always"
    await p.poll()
    p.config["bitrate"] = "20"
    engine.cut(next(iter(engine.rolls)), next=1234)
    await until(lambda: engine.rolls)
    assert engine.since == 1234, "the next file goes on where this one ended"
    await p.video("stop")
    assert len(files()) == 3 and host.notes[-1][1] == "2 videos saved", (files(), host.notes[-1])
    await p.poll()
    assert Engine.opened[-1][0]["bitrate"] == 20_000_000, "the setting that waited is used"

    room, notes = clips.room_at, len(host.notes)
    await p.video("start", notify=False)
    clips.room_at = lambda _folder: 1000
    await until(lambda: not host.state["clips"]["video"])
    clips.room_at = room
    assert len(files()) == 4 and [n[1] for n in host.notes[notes:]] == ["Video saved", "The video recording stopped"], "a full disk ends the video and says so"

    def unplugged(_folder):
        raise OSError("no such drive")

    await p.video("start", notify=False)
    clips.room_at = unplugged
    await until(lambda: not host.state["clips"]["video"])
    clips.room_at = room
    assert "cannot write" in host.notes[-1][2], "a drive that is gone ends the video too"

    await p.video("start", notify=False)
    engine = Engine.made[-1]
    engine.cut(next(iter(engine.rolls)), next=None, code="write", detail="full")
    await until(lambda: not host.state["clips"]["video"])
    assert host.notes[-1][1] == "The video recording stopped" and len(files()) == 6
    await p.save()
    assert p.status()[0] == "ok", "a file that failed does not stop the clips"

    Engine.slow = True
    start = asyncio.create_task(p.video("start"))
    await until(lambda: p.films)
    start.cancel()
    await asyncio.wait({start})
    Engine.slow = False
    assert start.cancelled() and not host.state["clips"]["video"] and not p.films, "an automation stopped as it starts a video leaves nothing"

    made = len(files())
    await p.video("start", notify=False)
    await p.stop()
    assert len(files()) == made + 1 and not p.takes, "closing DashHub finishes the video"


async def screens(folder, together):
    Engine.sent.clear()
    host = Host()
    p = clips.Clips(host, HERE)
    p.config = {"folder": str(folder), "screen": "A", "shortcut": "ctrl+f8"}
    await p.start()
    assert p.config["screens"] == ["A"] and "screen" not in p.config, "the single screen of 0.4.8 is kept"
    assert p.shortcuts() == [("ctrl+f8", "save")]
    p.config["screens"] = ["A", "B"]
    await p.configure()
    a, b = [p.takes[name].engine for name in "AB"]
    which = 1 if together else 0
    assert (a is b) == together, "Windows only lets a few programs watch the screens"
    assert [plan["monitor"] for plan, _ in Engine.opened[-2:]] == ["A", "B"] and p.status()[0] == "ok" and "2" in p.status()[1]
    Engine.sent.clear()
    await p.save()
    names = sorted(f.name for f in folder.glob("*.mp4"))
    assert len(names) == 2 and names[0].endswith(" screen 1.mp4") and names[1].endswith(" screen 2.mp4"), names
    assert len(host.notes) == 1 and host.notes[0][-1][0]["name"] == names[0], "one notification for both"

    b.tell({"event": "error", "code": "no_device", "screen": which})
    assert p.status()[0] == "warn" and p.status()[2] == "screens" and host.state["clips"]["recording"]
    Engine.sent.clear()
    await p.save()
    assert len(Engine.sent) == 1 and "screen" not in Engine.sent[0][0], "the other screen still makes its clip"
    b.tell({"event": "recovered", "screen": which})
    b.tell({"event": "ready", "screen": which, "hardware": True, "width": 1, "height": 1, "fps": 60})

    made = len(Engine.made)
    b.alive = False
    b.tell({"event": "gone", "code": "stopped"})
    p.retry_at = 0
    await p.poll()
    assert len(Engine.made) == made + 1 and a.alive != together and Engine.made[-1].alive, "a program that stopped starts again, and only that one"
    a = p.takes["A"].engine

    a = p.takes["A"].engine
    b = p.takes["B"].engine
    if together:
        b.tell({"event": "error", "code": "no_device", "screen": 1})
        for monitors in (DESK["monitors"][:1], [], DESK["monitors"]):
            Engine.desk, p.looked = {**DESK, "monitors": monitors, "hardware": bool(monitors)}, float("-inf")
            await p.poll()
            assert p.takes["A"].engine is a and list(p.takes) == ["A", "B"], "an unplugged screen, or all of them off, leaves the memory of the others alone"
        Engine.broken, p.looked = "stopped", float("-inf")
        await p.poll()
        assert p.problem == "stopped" and p.status()[0] == "warn"
        Engine.broken, p.retry_at = None, 0
        b.tell({"event": "ready", "screen": 1, "hardware": True, "width": 1, "height": 1, "fps": 60})
        assert p.status()[0] == "ok", p.status()
    p.config["screens"] = ["A", "gone"]
    await p.configure()
    assert p.takes["A"].engine.alive and list(p.takes) == ["A"] and p.lacking
    Engine.desk = {**DESK, "monitors": [*DESK["monitors"], {**DESK["monitors"][1], "id": "gone"}]}
    await p.poll()
    assert len(p.takes) == 1, "a missing screen is not looked for at each check"
    p.looked = float("-inf")
    await p.poll()
    assert list(p.takes) == ["A", "gone"]
    Engine.desk = p.machine = DESK

    listed = json.loads((await p._screens(ADMIN)).text)
    assert [(s["value"], s["number"], s["label"], s["primary"]) for s in listed] == [("A", 1, "Desk", True), ("B", 2, "Screen 2", False)]

    opened = []
    with mock.patch.object(clips.sys, "platform", "win32"), mock.patch.object(clips.subprocess, "Popen", opened.append), mock.patch.object(p, "open_folder", mock.AsyncMock()) as whole, \
            mock.patch.object(clips, "OUT_OF_GAME", 0), mock.patch.object(clips.focus, "foreground", mock.AsyncMock(return_value=mock.Mock(fullscreen=False))) as front:
        await p.show(names[1])
        assert opened == [f'explorer.exe /select,"{folder / names[1]}"']
        for name in ("..\\..\\secret.mp4", "/etc/passwd", "gone.mp4", ""):
            await p.show(name)
        assert len(opened) == 1 and whole.await_count == 4, "nothing outside the folder of the clips is shown"
        front.return_value = mock.Mock(fullscreen=True)
        await p.show(names[0])
        await p.show(names[1])
        await asyncio.sleep(0.05)
        assert len(opened) == 1 and "full screen" in host.notes[-1][1], "a window in front of a full screen game can close it"
        front.side_effect = [mock.Mock(fullscreen=full) for full in (False, True, False, False)]
        await asyncio.wait_for(p.to_open, 5)
        assert opened[1:] == [f'explorer.exe /select,"{folder / names[1]}"'], "only the last clip asked for opens, once the game is really left"
    await p.stop()
    assert not p.takes


with tempfile.TemporaryDirectory() as tmp:
    asyncio.run(main(Path(tmp)))
print("clips: ok")

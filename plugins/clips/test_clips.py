import asyncio
import importlib.util
import json
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "server"))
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


def planned(memory=32 * GB, machine=None, **config):
    out = plans.plan(config, {**DESK, **(machine or {})}, memory)
    return out["width"], out["height"], out["fps"], out["seconds"], out


assert planned()[:4] == (2560, 1440, 60, 30)
assert planned(machine={"dedicated": False})[:4] == (1920, 1080, 60, 30), "a graphics chip in the processor gets less to do"
assert planned(machine={"hardware": False})[:4] == (1280, 720, 30, 20), "the processor alone gets the least"
assert planned(memory=6 * GB)[3] == 20
assert planned(**plans.PROFILES["ultimate"])[:4] == (2560, 1440, 165, 60)
assert planned(**plans.PROFILES["low"])[:4] == (1280, 720, 30, 20)
assert planned(screen="B", resolution="720")[:3] == (720, 1280, 60), "a screen on its side keeps its short side"
assert planned(screen="gone")[4]["monitor"] == "A" and planned(resolution="2160", fps="240")[:3] == (2560, 1440, 165), "never more than the screen shows"
assert planned(resolution="2160", fps="60", machine={"hardware": False})[:3] == (1280, 720, 30)
assert planned(seconds="nonsense")[3] == 30 and planned(seconds="99999")[3] == 1800 and planned(seconds="0")[3] == 5
assert plans.plan({}, {"monitors": [], "hardware": True}, GB)["width"] == 1920, "no list of screens is not a reason to stop"
assert planned(format="h265")[4]["hevc"] and planned(format="h265")[4]["bitrate"] < planned()[4]["bitrate"]
assert not planned(format="h265", machine={"hevc": False})[4]["hevc"], "a card that lost H.265 falls back"
assert planned(seconds="1800", memory=8 * GB)[4]["megabytes"] <= 1100, "the buffer never takes more than an eighth of the memory"
assert not planned(**plans.PROFILES["medium"])[4]["native"] and planned()[4]["native"]

assert plans.sources([{"value": "output:default", "level": 50}, {"value": "cs2.exe", "level": 999}, {"value": "output:default"}, "x", {}, None]) == [
    {"id": "default", "kind": "output", "level": 0.5, "label": "default"}, {"id": "cs2.exe", "kind": "app", "level": 2.0, "label": "cs2.exe"}]
assert plans.sources([{"value": "input:default", "on": False}, {"value": "output:default", "on": True}])[0]["kind"] == "output"
assert plans.sources(None) == [] and plans.sources([{"value": "output:{0.0}:x"}])[0]["id"] == "{0.0}:x"

at = datetime(2026, 12, 24, 15, 4, 5)
assert clips.file_name("Baldur's Gate 3: Deluxe?", at) == "Baldur's Gate 3 Deluxe 2026-12-24 15.04.05"
assert clips.file_name("", at).startswith("Clip ") and clips.file_name("../..", at).startswith("Clip ") and clips.file_name("CON", at).startswith("CON_ ")

fields = {f["key"]: f for f in clips.Clips.settings}
for values in fields["profile"]["sets"].values():
    for key, value in values.items():
        assert value in [c[0] for c in fields[key]["choices"]], f"{key}={value} is not in the list"
assert set(fields["profile"]["sets"]) | {"custom"} == {c[0] for c in fields["profile"]["choices"]}

assert linux.screens("DP-1|2560x1440\nHDMI-A-1|1920x1080\n", "DP-1 connected\n   2560x1440  59.95 + 164.96*\n") == [
    {"id": "DP-1", "name": "DP-1", "width": 2560, "height": 1440, "hz": 165, "primary": True},
    {"id": "HDMI-A-1", "name": "HDMI-A-1", "width": 1920, "height": 1080, "hz": 60, "primary": False}]
assert linux.codecs("section=gpu_info\nvendor|amd\nsection=video_codecs\nh264\nhevc\nsection=image_formats\njpeg") == {"h264", "hevc"}
assert [linux.length_for(s, 60) for s in (5, 10, 15, 30, 45, 60)] == [10, 10, 30, 30, None, None]
args = linux.arguments({**planned(resolution="1080")[4], "monitor": "DP-1"}, plans.sources([{"value": "output:default"}, {"value": "input:mic", "level": 0}, {"value": "app:Firefox"}]), "/v", False)
assert args[:4] == ["-w", "DP-1", "-s", "1920x1080"] and args[-1] == "default_output|app:Firefox", args
assert linux.arguments(planned()[4], [], "/v", True)[:4] == ["-w", "portal", "-restore-portal-session", "yes"] and "-a" not in linux.arguments(planned()[4], [], "/v", True)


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

with tempfile.TemporaryDirectory() as tmp:
    mine, other = Path(tmp, "Hades II 2026-12-24 15.04.05 (2).mp4.part"), Path(tmp, "film.mp4.part")
    mine.touch(), other.touch()
    clips.sweep(Path(tmp))
    assert not mine.exists() and other.exists()

assert planned(seconds="1800")[4]["bitrate"] > plans.plan({"seconds": "1800"}, DESK, 32 << 30, 3)["bitrate"]


class Engine:
    made = []

    def __init__(self, tell):
        self.tell, self.alive, self.opened, self.sent, self.broken, self.slow = tell, False, [], [], None, False
        Engine.made.append(self)

    async def look(self):
        if self.broken:
            raise clips.Failed(self.broken)
        return DESK

    async def open(self, plan, heard):
        self.alive = True
        self.opened.append((plan, heard))
        self.tell({"event": "ready", "hardware": True, "hevc": plan["hevc"], "width": plan["width"], "height": plan["height"], "fps": plan["fps"]})

    async def save(self, number, path, seconds):
        self.sent.append((path.name, seconds))

        def done():
            path.write_bytes(b"x")
            self.tell({"event": "saved", "id": number, "path": str(path), "seconds": seconds})
        asyncio.get_running_loop().call_later(0.05 if self.slow else 0, done)

    def forget(self, number):
        pass

    async def levels(self, heard):
        self.sent.append([s["level"] for s in heard])

    async def close(self):
        self.alive = False


class Host:
    def __init__(self):
        self.state, self.plugins, self.notes, self.published = {}, {"games": 1, "discord": 1}, [], 0

    def set_state(self, key, value):
        self.state[key] = value

    def publish(self, *_):
        self.published += 1

    def enabled(self, _plugin):
        return True

    def notify(self, *args, **_):
        self.notes.append(args)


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
    engine = Engine.made[-1]
    assert p.wanted() and p.watching() == ["games"]

    await p.poll()
    assert not engine.opened and not host.state["clips"]["recording"], "no game, no program"
    assert "off" in (await refused(p.save())).lower()

    host.state["games"] = {"playing": True, "running": "Hades II"}
    await p.poll()
    await p.poll()
    assert len(engine.opened) == 1 and host.state["clips"]["recording"] and p.status()[0] == "ok"
    await asyncio.gather(p.save(), p.save("10"))
    names = [name for name, _ in engine.sent]
    assert len(set(names)) == 2 and all(n.startswith("Hades II ") for n in names) and sorted(s for _, s in engine.sent) == [10, 30], engine.sent
    assert host.state["clips"]["last"]["seconds"] in (10, 30) and len(host.notes) == 2 and not host.state["clips"]["saving"]
    assert p.redact("clips", host.state["clips"])["last"] == {}

    p.config["sources"] = [{"value": "output:default", "level": 40}]
    await p.configure()
    assert engine.sent[-1] == [0.4] and len(engine.opened) == 1, "a volume changes without losing what is in memory"
    p.config["fps"] = "30"
    await p.configure()
    assert len(engine.opened) == 2 and engine.opened[-1][0]["fps"] == 30

    engine.tell({"event": "error", "code": "no_device", "source": 0})
    assert p.status()[0] == "warn" and p.status()[2] == "sources"
    engine.tell({"event": "recovered", "source": 0})
    assert p.status()[0] == "ok"

    engine.slow = True
    late = asyncio.create_task(p.save())
    await asyncio.sleep(0.01)
    host.state["games"] = {"playing": False}
    await p.poll()
    await late
    assert not engine.alive, "the clip asked for as the game closed is written before the recording ends"

    await p.record_mode("start")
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
    assert engine.alive

    host.state["games"] = {"playing": False}
    await p.poll()
    host.state["games"] = {"playing": True}
    await p.record_mode("stop")
    assert not engine.alive, "an automation that stops it as the game starts is heard"
    await p.record_mode("start")
    assert engine.alive

    engine.alive = False
    engine.tell({"event": "gone", "code": "stopped", "halted": True})
    await p.poll()
    assert not engine.alive and p.status()[0] == "ok", "stopped from the menu bar, it stays off"
    await p.record_mode("start")

    opened = len(engine.opened)
    engine.alive = False
    engine.tell({"event": "gone", "code": "stopped"})
    await p.poll()
    assert len(engine.opened) == opened and p.status()[0] == "error", "it waits before trying again"
    p.retry_at = 0
    await p.poll()
    assert engine.alive and p.status()[0] == "ok"
    engine.alive = False
    engine.tell({"event": "gone", "code": "permission", "refused": True})
    assert p.retry_at == float("inf"), "a refused screen is not asked for again"

    engine.alive = False
    host.state["games"] = {"playing": False}
    await p.poll()
    host.state["games"] = {"playing": True}
    await p.poll()
    assert engine.alive, "the next game asks again"
    engine.alive = False

    engine.broken = "media_pack"
    await p.configure()
    assert p.status()[0] == "error" and "Media Feature Pack" in p.status()[1] and p.failures == 1
    engine.broken = None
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


with tempfile.TemporaryDirectory() as tmp:
    asyncio.run(main(Path(tmp)))
print("clips: ok")

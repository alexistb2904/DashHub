import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

SERVER = Path(__file__).resolve().parents[2]
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
sys.path.insert(0, str(SERVER))

if sys.platform == "win32":
    sys.modules["fcntl"] = mock.MagicMock()

from dashhub.platform.linux import pulse  # noqa: E402
from dashhub.platform.linux.builtin import Linux  # noqa: E402

spawned = []


async def missing(*args, **kwargs):
    spawned.append(args[:2])
    raise FileNotFoundError(args[0])


async def main():
    with mock.patch("asyncio.create_subprocess_exec", missing):
        for _ in range(20):
            try:
                await pulse.default("sink")
            except Exception:
                pass
            await asyncio.sleep(0.01)
        assert len(spawned) <= 2, f"a missing pactl is not spawned again on every read: {spawned}"
        try:
            await pulse.nodes("sinks")
            raise AssertionError("a read without pactl fails")
        except RuntimeError:
            pass
    pulse._watch[0].cancel()


async def devices():
    found = {"sinks": [{"name": "spk", "description": "Speakers", "monitor": False}],
             "sources": [{"name": "spk.monitor", "description": "Monitor", "monitor": True}, {"name": "mic", "description": "", "monitor": False}]}

    async def nodes(kind):
        return found[kind]

    computer = Linux(None, None)
    with mock.patch.object(pulse, "nodes", nodes):
        assert [d["value"] for d in await computer.audio_devices()] == ["spk", "mic"]
        assert [(d["value"], d["label"], d["icon"]) for d in await computer.audio_devices("output")] == [("spk", "Speakers", "speaker")]
        assert [(d["value"], d["label"], d["icon"]) for d in await computer.audio_devices("input")] == [("mic", "mic", "mic")]


async def virtual_microphones():
    node = lambda name, monitor=False, **props: {"name": name, "description": name.title(), "monitor": monitor, "props": props}
    found = {"sinks": [node("spk"), node("cable"), node("loop", **{"node.link-group": "g1"})],
             "sources": [node("mic"), node("cable.monitor", True), node("remap", **{"pulse.module.id": "7"}), node("loop_mic", **{"node.link-group": "g1"}),
                         node("filtered", **{"pulse.module.id": "8", "node.link-group": "g2"})]}
    modules = [{"name": "module-null-sink", "argument": "sink_name=cable"}, {"name": "module-always-sink", "argument": None},
               {"name": "module-remap-source", "argument": "master=cable.monitor source_name=remap"},
               {"name": "module-remap-source", "argument": "master=mic source_name=filtered"}]

    async def nodes(kind):
        return found[kind]

    async def pactl(*_):
        return json.dumps(modules)

    with mock.patch.object(pulse, "nodes", nodes), mock.patch.object(pulse, "arun", pactl):
        for source, output in (("mic", None), ("cable.monitor", "cable"), ("remap", "cable"), ("loop_mic", "loop"), ("filtered", None), ("gone", None)):
            async def default(kind):
                return "spk" if kind == "sink" else source

            with mock.patch.object(pulse, "default", default):
                assert await Linux(None, None).audio_defaults() == {"pc": ("spk", "Spk"), "mic": output and (output, output.title())}, source


asyncio.run(main())
asyncio.run(devices())
asyncio.run(virtual_microphones())
print("pulse: ok")

import asyncio
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

if sys.platform != "win32":
    raise SystemExit(0)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location("voicemeeter_plugin", HERE / "plugin.py")
voicemeeter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(voicemeeter)


class FakeRemote:
    def __init__(self, kind):
        self.type, self.values, self.changed, self.running = kind, {"Strip[0].Label": "Mic", "Strip[1].Mute": 1.0, "Bus[0].Gain": -60.0}, False, True

    def kind(self):
        if not self.running:
            raise RuntimeError("offline")
        return self.type

    def dirty(self):
        changed, self.changed = self.changed, False
        return changed

    def get(self, name):
        return self.values.get(name, 0.0)

    def text(self, name):
        return self.values.get(name, "")

    def set(self, name, value):
        self.values[name], self.changed = float(value), True

    def close(self):
        pass


class Host:
    def __init__(self):
        self.state = {}

    def set_state(self, key, value):
        self.state[key] = value


async def refused(call):
    try:
        await call
    except ValueError:
        return True
    return False


async def main():
    plugin = voicemeeter.Voicemeeter(Host(), HERE)
    await plugin.start()
    vm = plugin.vm = FakeRemote(2)
    state = await plugin.poll()
    assert state["outs"] == ["A1", "A2", "A3", "B1", "B2"]
    assert [k for k in state if k.startswith("strip")] == [f"strip{i}" for i in range(5)] and "bus4" in state and "bus5" not in state
    assert state["strip0"]["label"] == "Mic" and state["strip3"]["label"] == "Virtual input 1" and state["bus3"]["label"] == "B1"
    assert state["strip0"]["vol"] == 0.833 and state["bus0"]["vol"] == 0 and state["strip1"]["muted"] and not state["strip0"]["A1"]

    await plugin.mute("strip0")
    assert vm.values["Strip[0].Mute"] == 1.0 and plugin.host.state["voicemeeter"]["strip0"]["muted"]
    await plugin.mute("strip0", "on")
    assert vm.values["Strip[0].Mute"] == 1.0
    await plugin.mute("bus3", "off")
    assert vm.values["Bus[3].Mute"] == 0.0
    await plugin.volume(1, "bus0")
    assert vm.values["Bus[0].Gain"] == 12.0
    await plugin.volume(0, "strip4")
    assert vm.values["Strip[4].Gain"] == -60.0
    await plugin.route("strip0", "B2")
    assert vm.values["Strip[0].B2"] == 1.0 and plugin.host.state["voicemeeter"]["strip0"]["B2"]

    vm.values["Strip[0].B2"] = 0.0
    assert (await plugin.poll())["strip0"]["B2"]
    plugin.settled = 0
    assert not (await plugin.poll())["strip0"]["B2"]

    for call in (plugin.mute("strip5"), plugin.mute("muted"), plugin.route("bus0", "A1"), plugin.route("strip0", "A4"), plugin.route("strip0", "muted")):
        assert await refused(call)

    vm.type = 3
    assert len((await plugin.poll())["outs"]) == 8 and "strip7" in plugin.last
    vm.running = False
    try:
        await plugin.poll()
        raise AssertionError("an offline Voicemeeter must fail the poll")
    except RuntimeError:
        assert plugin.last is None
    print("voicemeeter ok")


asyncio.run(main())

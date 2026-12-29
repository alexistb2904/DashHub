import asyncio
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from dashhub.displays import devices  # noqa: E402
from dashhub.hosting import permissions  # noqa: E402
from dashhub.hosting.link_server import LinkHub  # noqa: E402


def test_devices(folder):
    grants = permissions.clean_grants({"manage_pcs": "yes", "nonsense": True})
    assert grants == {"show": True, "edit": True, "control": True, "see_devices": True, "manage_devices": False, "manage_pcs": False}
    rules = devices.Rules(folder / "rules.json")
    assert rules.allowed("b:192.168.1.5", "0a1b2c3d") and rules.allowed(None, "0a1b2c3d")
    rules.set("0a1b2c3d/s:DECK", "11112222", False)
    rules.set("b:192.168.1.5", "0a1b2c3d", False)
    assert not rules.allowed("0a1b2c3d/s:DECK", "11112222") and rules.allowed("0a1b2c3d/s:DECK", "0a1b2c3d")
    assert devices.Rules(folder / "rules.json").denied() == {"0a1b2c3d/s:DECK": ["11112222"], "b:192.168.1.5": ["0a1b2c3d"]}
    rules.forget_pc("0a1b2c3d")
    assert rules.denied() == {}, "a removed PC takes its devices and the rules about it with it"
    for bad in ("x:1", "../b:1", "b:" + "1" * 90):
        try:
            rules.set(bad, "0a1b2c3d", False)
            raise AssertionError(bad)
        except ValueError:
            pass
    listed = devices.clean_list([{"id": "c:10.0.0.4", "kind": "cast", "name": "TV", "can": "admin", "online": "yes"}, {"id": "nope"}])
    assert listed == [{"id": "c:10.0.0.4", "kind": "cast", "name": "TV", "can": "view", "online": None}]


async def test_relayed_device():
    seen = []

    async def run(actions):
        seen.append(devices.acting.get())
        return {"errors": [], "client": []}

    hub = SimpleNamespace(clients={"0a1b2c3d": {}}, host=SimpleNamespace(run=run))
    assert await LinkHub._handle(hub, "0a1b2c3d", {"t": "press", "device": "../b:1", "actions": []}) == {"refused": True}
    await LinkHub._handle(hub, "0a1b2c3d", {"t": "press", "actions": []})
    await LinkHub._handle(hub, "0a1b2c3d", {"t": "press", "device": "s:DECK1", "actions": []})
    assert seen == ["0a1b2c3d/", "0a1b2c3d/s:DECK1"], seen


async def test_server_automations_from_pc():
    ran = []

    class Automations:
        def activity(self):
            return {"runs": [], "running": []}

        def find(self, aid):
            return {"id": aid} if aid == "noon" else None

        async def manual(self, auto):
            ran.append(auto["id"])
            return {"errors": []}

    grants = {"show": True, "edit": False, "control": True}
    hub = SimpleNamespace(clients={"0a1b2c3d": {"grants": grants}}, app={"automations": Automations()}, host=SimpleNamespace(plugins={}))
    for op in ("activity", "run"):
        try:
            await LinkHub._handle(hub, "0a1b2c3d", {"t": "automation", "op": op, "aid": "noon"})
            raise AssertionError(op)
        except PermissionError:
            pass
    assert LinkHub.actions_message(hub, "0a1b2c3d")["groups"] == []
    grants["edit"] = True
    assert (await LinkHub._handle(hub, "0a1b2c3d", {"t": "automation", "op": "activity"}))["data"]["runs"] == []
    assert (await LinkHub._handle(hub, "0a1b2c3d", {"t": "automation", "op": "run", "aid": "gone"}))["missing"]
    await LinkHub._handle(hub, "0a1b2c3d", {"t": "automation", "op": "run", "aid": "noon"})
    grants["control"] = False
    try:
        await LinkHub._handle(hub, "0a1b2c3d", {"t": "automation", "op": "run", "aid": "noon"})
        raise AssertionError("ran without the right to control")
    except PermissionError:
        pass
    assert ran == ["noon"]
    zone = LinkHub.actions_message(SimpleNamespace(clients=hub.clients, host=SimpleNamespace(plugins={})), "0a1b2c3d")["zone"]
    assert zone["utc"].startswith("UTC"), zone


async def main():
    await test_relayed_device()
    await test_server_automations_from_pc()
    with tempfile.TemporaryDirectory(prefix="dashhub-hosting-") as tmp:
        base = Path(tmp)
        test_devices(base)
    print("linked devices: ok")


if __name__ == "__main__":
    asyncio.run(main())

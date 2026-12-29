import asyncio
import json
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
from dashhub.hosting.link_client import LinkClient  # noqa: E402
from dashhub.hosting.link_server import LinkHub  # noqa: E402


def test_pages_after_link(folder):
    import dashhub.hosting.link_client as link_client

    class Host:
        mirror, actions = None, {}

    keep = link_client.MIRROR
    link_client.MIRROR = folder / "mirror.json"
    try:
        client = LinkClient(Host(), {"port": 1})
        client.save = lambda: None
        empty = {"pages": [{"id": "a", "widgets": []}]}
        full = {"pages": [{"id": "a", "widgets": [{"type": "clock"}]}]}
        for deck, expected in ((empty, "pc"), (full, "pc"), (None, "pc")):
            client.config.update(pages="pc", pages_set=False)
            client._received({"t": "mirror", "deck": deck})
            assert client.config["pages"] == expected and client.config["pages_set"] == (deck is not None), (deck, client.config)
        client.config.update(pages="server", pages_set=True)
        client._received({"t": "mirror", "deck": empty})
        assert client.config["pages"] == "server", "the owner's choice is never undone by the server's pages"
    finally:
        link_client.MIRROR = keep


async def test_rules_belong_to_their_pc(folder):
    hub = SimpleNamespace(clients={"0a1b2c3d": {}, "11112222": {}}, rules=devices.Rules(folder / "owned_rules.json"),
                          host=SimpleNamespace(publish=lambda *_: None), sockets={}, send_overview=lambda _: None)
    rule = {"op": "rule", "device": "0a1b2c3d/s:DECK", "pc": "11112222", "allow": False}
    every = dict.fromkeys(permissions.GRANTS, True)
    try:
        LinkHub._manage(hub, "11112222", every, rule)
        raise AssertionError("another PC set a rule on a PC's own screen")
    except PermissionError:
        pass
    assert LinkHub._manage(hub, "0a1b2c3d", dict.fromkeys(permissions.GRANTS, False), rule) == {"ok": True}
    assert hub.rules.denied() == {"0a1b2c3d/s:DECK": ["11112222"]}
    try:
        LinkHub._manage(hub, "0a1b2c3d", dict.fromkeys(permissions.GRANTS, False), {**rule, "device": "b:192.168.1.5"})
        raise AssertionError("a PC set a rule on the server's screen without the right")
    except PermissionError:
        pass


def test_copy_pages():
    from dashhub.routes.hosting import copy_pages

    flow = SimpleNamespace(id="flow", builtin=True, declared=lambda _: {"page": ({"fields": [{"key": "page", "kind": "page"}]}, None)})
    host = SimpleNamespace(plugins={"flow": flow}, enabled=lambda _: True, widget_meta=lambda _: None)
    pc = {"pages": [{"id": "p1", "name": "Bureau", "widgets": [
        {"id": "w1", "type": "button", "actions": [{"do": "windows.command", "cmd": "x"}, {"do": "flow.page", "page": "p1"}]},
        {"id": "w2", "type": "clock"}, {"id": "w3", "type": "gallery", "source": "folder", "folder": "C:\\Users\\Nadia\\Pictures"}]}],
          "profiles": [], "sequences": []}
    fresh = {"pages": [{"id": "empty", "name": "Page", "widgets": []}], "profiles": []}
    assert copy_pages(fresh, pc, host, "PC Nadia") == 1
    assert [p["name"] for p in fresh["pages"]] == ["Bureau"], "the lone empty page makes way"
    frame = next(w for w in fresh["pages"][0]["widgets"] if w["type"] == "gallery")
    assert frame["source"] == "folder" and "folder" not in frame, "a folder of the PC is not carried to the server"
    assert "PC Nadia" in fresh["profiles"][0]["name"]
    filled = {"pages": [{"id": "a", "name": "Salon", "widgets": [{"id": "c", "type": "clock"}]}], "profiles": []}
    assert copy_pages(filled, pc, host, "PC Nadia") == 1
    assert [p["name"] for p in filled["pages"]] == ["Salon", "Bureau"], "a server with pages keeps them first"
    assert "machine" not in filled["pages"][1]
    aimed = {"pages": [{"id": "a", "name": "Salon", "widgets": [{"id": "c", "type": "clock"}]}], "profiles": []}
    copy_pages(aimed, pc, host, "PC Nadia", "pc:0a1b2c3d")
    assert [p.get("machine") for p in aimed["pages"]] == [None, "pc:0a1b2c3d"], "copied pages keep acting on the PC that sent them"
    assert [p.get("machine") for p in aimed["profiles"]] == ["pc:0a1b2c3d"], "and its profile follows that PC's apps"


def test_kept_pages_and_pc_actions(folder):
    from dashhub.dashboard import deck as deck_module
    from dashhub.hosting.link_server import _pc_actions
    from dashhub.routes import onboarding

    keep, deck_module.BACKUP = deck_module.BACKUP, folder / "deck.backup.json"
    try:
        mine = {"pages": [{"id": "a", "widgets": [{"id": "w", "type": "clock"}]}]}
        onboarding._keep({"pages": [{"id": "e", "widgets": []}]})
        assert not deck_module.BACKUP.exists(), "an empty page is not worth keeping"
        onboarding._keep(mine)
        template = {"pages": [{"id": "t", "widgets": [{"id": "x", "type": "clock"}]}]}
        onboarding._applied["rev"] = onboarding._pages_rev(template)
        onboarding._keep(template)
        assert json.loads(deck_module.BACKUP.read_text())["pages"][0]["id"] == "a", "the template does not cover the owner's pages"
    finally:
        deck_module.BACKUP, onboarding._applied["rev"] = keep, None
    plain = {"automations": [{"actions": [{"do": "flow.set"}]}]}
    aimed = {"automations": [{"actions": [{"do": "flow.if", "then": [{"do": "pc-0a1b2c3d.link.power", "what": "shutdown"}]}]}]}
    assert _pc_actions(plain) == [] and _pc_actions(aimed) != _pc_actions(plain), "nested PC actions count"


async def main():
    test_copy_pages()
    with tempfile.TemporaryDirectory(prefix="dashhub-hosting-") as tmp:
        base = Path(tmp)
        test_pages_after_link(base)
        await test_rules_belong_to_their_pc(base)
        test_kept_pages_and_pc_actions(base)
    print("linked pages: ok")


if __name__ == "__main__":
    asyncio.run(main())

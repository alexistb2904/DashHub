import asyncio
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
spec = importlib.util.spec_from_file_location("notes_plugin", HERE / "plugin.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class Host:
    def __init__(self):
        self.data, self.state, self.plugins = Path(os.environ["DASHHUB_DATA"]), {}, {}

    def set_state(self, key, value):
        self.state[key] = value


async def fails(call, words):
    try:
        await call
    except ValueError as e:
        assert words in str(e), str(e)
        return
    raise AssertionError("did not fail")


async def plugin():
    assert mod.key_of("  Courses  du Samedi! ") == "courses_du_samedi" and mod.key_of("") == mod.key_of("!!") == "main"
    host = Host()
    p = mod.Notes(host, HERE)
    host.plugins["notes"] = p
    p.config = {}
    await p.start()
    assert host.state["notes"] == {"lists": {}, "left": 0}

    await fails(p.add("", "   "), "Write what to add")
    await p.add("", "Milk")
    await p.add("", "  call   the bank ")
    await p.add("Shopping list", "Eggs")
    s = host.state["notes"]
    main = s["lists"]["main"]
    assert [i["text"] for i in main["items"]] == ["Milk", "call the bank"] and main["left"] == 2 and main["name"] == ""
    assert s["lists"]["shopping_list"]["name"] == "Shopping list" and s["left"] == 3

    await p.toggle("", main["items"][0]["id"])
    await p.toggle("shopping LIST", "eggs")
    s = host.state["notes"]
    assert s["lists"]["main"]["items"][0]["done"] and s["lists"]["main"]["left"] == 1 and s["left"] == 1
    await p.toggle("Shopping list", "Eggs")
    assert not host.state["notes"]["lists"]["shopping_list"]["items"][0]["done"]
    await fails(p.toggle("", "bread"), "no longer in the list")

    await p.clear_done("")
    assert [i["text"] for i in host.state["notes"]["lists"]["main"]["items"]] == ["call the bank"]

    await p.set_note("Ideas", "  Paint   the shed \n\n  Fix the bike ")
    assert host.state["notes"]["lists"]["ideas"]["note"] == "Paint the shed\n\nFix the bike"
    await p.set_note("Ideas", "")
    assert "ideas" not in host.state["notes"]["lists"]

    await p.toggle("Shopping list", "Eggs")
    await p.clear_done("Shopping list")
    assert "shopping_list" not in host.state["notes"]["lists"]

    for n in range(mod.MAX_ITEMS - 1):
        await p.add("", f"item {n}")
    await fails(p.add("", "one more"), "full")
    assert len(mod.clean("x" * 500, mod.MAX_TEXT)) == mod.MAX_TEXT

    again = mod.Notes(host, HERE)
    again.config = {}
    await again.start()
    assert len(host.state["notes"]["lists"]["main"]["items"]) == mod.MAX_ITEMS
    faces = again.stream_deck({"list": "", "show": "checklist"}, 2, 1)["faces"]
    assert faces[0]["text"] == "call the bank" and faces[0]["do"] == [{"do": "notes.toggle", "list": "", "item": host.state["notes"]["lists"]["main"]["items"][0]["id"]}]
    assert again.stream_deck({"list": "nothing"}, 1, 1)["faces"][0]["off"]


def check_deck():
    plugin = mod.Notes(__import__("types").SimpleNamespace(state={"notes": {"lists": {mod.key_of(""): {"items": [{"id": n, "text": "x", "done": False} for n in range(5)]}}}}, settings={"port": 1}), HERE)
    deck = plugin.stream_deck({}, 2, 1)
    assert deck["more"] and len(deck["faces"]) == 5

check_deck()
asyncio.run(plugin())
print("notes: ok")

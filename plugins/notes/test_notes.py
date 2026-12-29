import asyncio
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
spec = importlib.util.spec_from_file_location("notes_plugin", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
mod = sys.modules["notes_plugin"] = importlib.util.module_from_spec(spec)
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
async def apple():
    mac, real = mod.macos, (mod.MAC, mod.macos.run, mod.macos.awake)
    ident, asked, up = "x-coredata://AB-12/ICNote/p7", [], False
    answers = {"list": f"{ident}\x1fx-coredata://AB-12/ICNote/p8\x1eTrip\x1fSecret\x1efalse\x1ftrue", "note": "Trip\x1fTrip\nPassport\nTickets"}

    def run(script):
        asked.append(script)
        said = answers["list" if "id of notes" in script else "note"]
        if isinstance(said, Exception):
            raise said
        return said

    mac.run, mac.awake, mod.MAC = run, lambda: up, True
    try:
        assert mac.names() == [(ident, "Trip")], "a locked note is not offered"
        answers["list"] = ""
        assert mac.names() == [], "a Mac without notes"
        for bad in ('x"\ndo shell script "id"', "", "x-coredata://a/ICNote/p1 "):
            try:
                mac.note(bad)
                raise AssertionError(bad)
            except LookupError:
                pass
        host = Host()
        host.deck = {"pages": [{"id": "p", "widgets": [{"id": "w", "type": "notes.list", "show": "apple", "apple": ident}]}]}
        p = mod.Notes(host, HERE)
        await p.start()
        asked.clear()
        await p.poll()
        assert host.state["notes"]["apple"] == {ident: {"name": "Trip", "text": "Passport\nTickets"}} and len(asked) == 1
        p.read.clear()
        await p.poll()
        assert len(asked) == 1, "a closed Notes app is not opened again for a note already read"
        up, answers["note"] = True, "Trip\x1fTrip\nVisa"
        await p.poll()
        await p.poll()
        assert host.state["notes"]["apple"][ident]["text"] == "Visa" and len(asked) == 2
        p.read.clear()
        answers["note"] = RuntimeError("Not authorized to send Apple events to Notes. (-1743)")
        await p.poll()
        assert "Automation" in p.status() and host.state["notes"]["apple"][ident]["text"] == "Visa"
        up = False
        await p.poll()
        assert "Automation" in p.status(), "the reason stays while Notes is closed"
        up = True
        seen = p.redact("notes", host.state["notes"])["apple"][ident]
        assert seen["hidden"] and "Visa" not in str(seen) and "Trip" not in str(seen)
        p.read.clear()
        answers["note"] = RuntimeError("Can\u2019t get note. (-1728)")
        await p.poll()
        assert host.state["notes"]["apple"][ident]["gone"] and p.status() is None
        host.deck = {"pages": []}
        await p.poll()
        assert "apple" not in host.state["notes"], "a note no widget shows is forgotten"
    finally:
        mod.MAC, mac.run, mac.awake = real


asyncio.run(apple())
asyncio.run(plugin())
print("notes: ok")

import re
import secrets

from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, action, button, field

MAX_LISTS = 50
MAX_ITEMS = 200
MAX_TEXT = 200
MAX_NOTE = 4000

LIST = field("list", "notes.list", kind="remote", url="/p/notes/lists", custom=True, help="notes.list_help")


def key_of(name):
    return re.sub(r"[\W_]+", "_", " ".join(str(name or "").split()).lower()).strip("_") or "main"


def clean(text, limit):
    return " ".join(str(text or "").split())[:limit]


class Notes(Plugin):
    id = "notes"
    scope = "network"
    name = "notes.name"
    description = "notes.description"
    icon = "note"
    private_storage = True

    widgets = [
        dict(type="notes.list", label="notes.checklist", icon="list", w=4, h=4,
             may=["notes.add", "notes.toggle", "notes.clear_done", "notes.set_note"], fields=[
                 LIST,
                 field("show", "notes.show", kind="select", default="checklist", choices=[
                     ["checklist", "notes.show_checklist"], ["note", "notes.show_note"]]),
             ]),
    ]
    stream_deck_support = {"notes.list": "keys"}

    presets = [
        button("notes.clear_done_items", "trash", "notes.clear_done"),
    ]

    async def start(self):
        self.lists = await self.storage.get("lists", {})
        self._publish()

    def routes(self):
        return [("GET", "lists", self._lists_route)]

    async def _lists_route(self, _):
        return web.json_response([{"value": l["name"], "label": l["name"] or self.t("notes.notes")} for l in self.lists.values()])

    @action("add", "notes.add_an_item", icon="plus", fields=[LIST, field("text", "notes.item")])
    async def add(self, list="", text=""):
        text = clean(text, MAX_TEXT)
        if not text:
            raise ValueError(self.t("notes.write_something"))
        notes = self._list(list)
        if len(notes["items"]) >= MAX_ITEMS:
            raise ValueError(self.t("notes.list_is_full"))
        notes["items"].append({"id": secrets.token_hex(4), "text": text, "done": False})
        await self._save()

    @action("toggle", "notes.tick_an_item", icon="check", fields=[LIST, field("item", "notes.item", help="notes.item_help")])
    async def toggle(self, list="", item=""):
        items = self.lists.get(key_of(list), {}).get("items", [])
        wanted = str(item or "").strip()
        found = next((i for i in items if i["id"] == wanted), None) or next((i for i in items if i["text"].casefold() == wanted.casefold()), None)
        if not found:
            raise ValueError(self.t("notes.item_not_found"))
        found["done"] = not found["done"]
        await self._save()

    @action("clear_done", "notes.clear_done_items", icon="trash", fields=[LIST])
    async def clear_done(self, list=""):
        notes = self.lists.get(key_of(list))
        if notes:
            notes["items"] = [i for i in notes["items"] if not i["done"]]
            await self._save()

    @action("set_note", "notes.write_the_note", icon="note", fields=[LIST, field("text", "notes.note", kind="textarea")])
    async def set_note(self, list="", text=""):
        lines = [" ".join(line.split()) for line in str(text or "").strip().splitlines()]
        self._list(list)["note"] = "\n".join(lines)[:MAX_NOTE]
        await self._save()

    def _list(self, name):
        key = key_of(name)
        if key not in self.lists:
            if len(self.lists) >= MAX_LISTS:
                raise ValueError(self.t("notes.too_many_lists"))
            self.lists[key] = {"name": clean(name, MAX_TEXT), "note": "", "items": []}
        return self.lists[key]

    async def _save(self):
        self.lists = {k: l for k, l in self.lists.items() if l["items"] or l["note"]}
        await self.storage.set("lists", self.lists)
        self._publish()

    def _publish(self):
        self.publish({
            "lists": {k: {**l, "left": sum(not i["done"] for i in l["items"])} for k, l in self.lists.items()},
            "left": sum(not i["done"] for l in self.lists.values() for i in l["items"]),
        })

    def stream_deck(self, w, wide, high):
        notes = ((self.host.state.get("notes") or {}).get("lists") or {}).get(key_of(w.get("list")))
        if not notes:
            return keyart.away("note")
        if w.get("show") == "note":
            return {"faces": keyart.say(notes["note"], wide * high)} if notes["note"] else keyart.away("note")
        return {"faces": [{"t": "words", "text": i["text"], "icon": "check" if i["done"] else None, "off": i["done"],
                           "do": [{"do": "notes.toggle", "list": w.get("list") or "", "item": i["id"]}]} for i in notes["items"][:60]], "more": True}

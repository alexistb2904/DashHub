import asyncio
import re
import time

from aiohttp import web

from dashhub.stream_deck import keyart
from dashhub.api import Plugin, field

GROWN = 72
WET_FOR = 8 * 3600
LIMITS = {"food": 100, "joy": 100, "rest": 100, "xp": 10 ** 6, "coins": 10 ** 6, "tree": GROWN, "paid": 100, "streak": 10 ** 4, "best": 999}
# The prices of game.js.
PRICES = {
    "skin": {"mint": 60, "sky": 80, "lilac": 100, "sun": 120, "snow": 140, "night": 220, "candy": 260, "gold": 600, "rainbow": 900},
    "hat": {"beanie": 30, "cap": 35, "party": 40, "straw": 45, "flowers": 50, "santa": 60, "bunny": 60, "chef": 70, "witch": 70, "headphones": 90,
            "pirate": 90, "cowboy": 100, "viking": 120, "frog": 130, "crown": 300, "astronaut": 280, "halo": 350},
    "face": {"glasses": 40, "shades": 70, "patch": 60, "hearts": 80, "moustache": 90, "monocle": 110, "visor": 180},
    "neck": {"scarf": 40, "bowtie": 45, "tie": 60, "medal": 90, "cape": 160, "bell": 80, "pearls": 160},
    "pack": {"bag": 60, "balloon": 80, "shell": 110, "sword": 140, "wings": 220, "fairy": 280, "jetpack": 380},
    "house": {"house": 200, "manor": 700, "castle": 1600},
    "roof": {"blue": 60, "green": 60, "slate": 60, "pink": 90, "night": 180, "gold": 450},
    "wall": {"mint": 50, "sky": 50, "rose": 50, "brick": 90, "stars": 120, "jungle": 130, "waves": 160},
    "rug": {"sea": 30, "sun": 30, "check": 50, "rainbow": 90},
    "bed": {"forest": 40, "rose": 40, "cloud": 130, "royal": 260},
    "lamp": {"paper": 60, "neon": 90, "disco": 180},
    "picture": {"painting": 40, "clock": 60, "calendar": 60, "moon": 90, "portrait": 90, "record": 200},
    "shelf": {"cactus": 40, "thermometer": 80, "forecast": 140, "turntable": 110, "speaker": 130, "robot": 160},
    "corner": {"plant": 40, "guitar": 80, "aquarium": 120, "arcade": 220, "drums": 280, "piano": 340},
    "attic": {"telescope": 150, "desk": 200, "easel": 160, "trampoline": 260},
    "loft": {"train": 420, "throne": 500, "decks": 700},
    "dome": {"bath": 420, "chest": 450, "rocket": 900},
    "yard": {"flowers": 30, "mailbox": 35, "gnome": 70, "campfire": 80, "pond": 150, "lights": 100, "hive": 90, "scarecrow": 80, "well": 140,
             "fountain": 300},
    "branch": {"birdhouse": 50, "swing": 80, "lanterns": 110, "cabin": 400},
    "top": {"flag": 50, "weathercock": 60, "dish": 90, "nest": 120, "dragon": 900},
    "air": {"kite": 70, "hotair": 220, "blimp": 380},
    "under": {"burrow": 60, "bones": 90, "crystals": 180, "metro": 500},
}
GUESTS = ("cat", "bird", "butterfly", "snail", "hedgehog", "owl", "bee", "frog", "mole", "fox", "penguin", "ghost", "dino", "alien")
COUNTED = ("eat", "play", "score", "pat", "greet", "nap", "tree")
ITEM = re.compile(r"[a-z]{2,10}\.[a-z]{2,12}")
DATE = re.compile(r"\d{4}-\d\d-\d\d")
MAX_ITEMS = 200
MAX_SEEN = 50
NAME = "Dashy"
LOOK_EVERY = 60
KEYWORDS = ["tamagotchi", "virtual pet", "animal", "mascot", "mascotte", "compagnon", "jeu", "game"]


def fresh(at):
    return {"v": 1, "born": at, "at": at, "stopped": 0, "food": 70, "joy": 70, "rest": 90, "xp": 0, "coins": 40, "tree": 6, "wet": at + WET_FOR, "picked": at,
            "gift": "", "paid": 0, "streak": 0, "best": 0, "hello": 0, "doze": False, "met": [], "did": {}, "own": [], "on": {}}


def clean(raw, at):
    """What a screen sends back, held to what the game allows. Its clock may be wrong, so nothing it says lies in the future."""
    if not isinstance(raw, dict):
        raise ValueError("pet")
    out = fresh(at)

    def number(key, high):
        value = raw.get(key)
        if type(value) not in (int, float) or value != value:
            raise ValueError(key)
        return min(max(value, 0), high)

    out.update({key: number(key, high) for key, high in LIMITS.items()})
    out.update({key: number(key, at + ahead) for key, ahead in (("at", 0), ("born", 0), ("picked", 0), ("wet", WET_FOR))})
    out.update({key: number(key, at) for key in ("stopped", "hello") if key in raw})
    out["doze"] = raw.get("doze") is True
    if isinstance(raw.get("gift"), str) and DATE.fullmatch(raw["gift"]):
        # A day ahead at most: the screen can be in another time zone.
        out["gift"] = min(raw["gift"], time.strftime("%Y-%m-%d", time.gmtime(at + 86400)))
    met = raw.get("met") if isinstance(raw.get("met"), list) else []
    out["met"] = [x for x in GUESTS if x in met]
    did = raw.get("did") if isinstance(raw.get("did"), dict) else {}
    if isinstance(did.get("day"), str) and DATE.fullmatch(did["day"]):
        out["did"] = {"day": did["day"], **{k: min(max(did[k], 0), 999) for k in COUNTED if type(did.get(k)) is int}}
    own = raw.get("own") if isinstance(raw.get("own"), list) else []
    out["own"] = list(dict.fromkeys(x for x in own if isinstance(x, str) and ITEM.fullmatch(x)))[:MAX_ITEMS]
    worn = raw.get("on") if isinstance(raw.get("on"), dict) else {}
    out["on"] = {slot: look for slot, look in worn.items() if isinstance(look, str) and look in PRICES.get(slot, ()) and f"{slot}.{look}" in out["own"]}
    return out


def _counted(mine, base, now):
    if mine.get("day", "") != now.get("day", ""):
        return max(mine, now, key=lambda d: d.get("day", ""))
    before = base if base.get("day") == now.get("day") else {}
    return {**mine, **{k: max(mine.get(k, 0), n) if k == "score" else mine.get(k, 0) + max(n - before.get(k, 0), 0) for k, n in now.items() if k != "day"}}


def merge(mine, base, now):
    """What a screen did since `base`, added to what the PC has. Another screen may have looked after the pet meanwhile."""
    out = dict(now if now["at"] >= mine["at"] else mine)
    bought = {*now["own"]} & {*mine["own"]} - {*base["own"]}
    twice = {"coins": -sum(PRICES.get(slot, {}).get(look, 0) for slot, look in (x.split(".") for x in bought)), "xp": 5 * len(bought)}
    if base["gift"] < now["gift"] == mine["gift"]:
        twice = {"coins": twice["coins"] + now["paid"], "xp": twice["xp"] + 5}
    for key in ("coins", "xp"):
        out[key] = min(max(mine[key] + now[key] - base[key] - twice[key], 0), LIMITS[key])
    for key in ("tree", "wet", "picked", "best", "at", "hello"):
        out[key] = max(mine[key], now[key])
    given = max(mine, now, key=lambda s: s["gift"])
    out.update(gift=given["gift"], paid=given["paid"], streak=given["streak"], born=mine["born"], stopped=mine["stopped"])
    out["met"] = [x for x in GUESTS if x in (*mine["met"], *now["met"])]
    out["did"] = _counted(mine["did"], base["did"], now["did"])
    out["own"] = list(dict.fromkeys([*mine["own"], *now["own"]]))[:MAX_ITEMS]
    out["on"] = now["on"] if now["on"] != base["on"] else mine["on"]
    return out


class Pet(Plugin):
    id = "pet"
    scope = "network"
    name = "pet.name"
    description = "pet.description"
    icon = "pet"
    keywords = KEYWORDS
    private_storage = True
    on_demand = True
    reads = ("weather", "media")

    settings = [
        field("name", "pet.pet_name", default=NAME, quick=True, help="pet.pet_name_help"),
    ]
    widgets = [
        dict(type="pet.home", may=[], label="pet.name", icon="pet", w=6, h=6, offline=True, keywords=KEYWORDS, fields=[]),
    ]
    stream_deck_support = {"pet.home": "simple"}

    async def start(self):
        kept = await self.storage.get("pet")
        at = round(time.time())
        try:
            self.pet = clean(kept, at)
            self.seen = list(kept.get("seen") or [])
        except ValueError:
            self.pet, self.seen = fresh(at), []
            await self._keep()
        self._publish()
        self.watch = asyncio.create_task(self._watch())

    async def stop(self):
        self.watch.cancel()

    async def _watch(self):
        while True:
            await asyncio.sleep(LOOK_EVERY)
            if self._settle(time.time()):
                self._publish()
                await self._keep()

    def _has_home(self):
        idle, settings = self.host.deck.get("idle") or {}, self.host.settings
        savers = [idle.get("mode"), (idle.get("night") or {}).get("mode")]
        savers += [s.get("saver") for s in (*settings["clients"], *settings["casts"]) if isinstance(s, dict)]
        return "pet.home" in self.host.usage.types or bool(idle.get("seconds")) and "pet" in savers

    def _settle(self, at):
        """Without a widget or a screensaver nobody sees it, so its needs stop going down. They go on from there once it has one again."""
        home, pet, stopped = self._has_home(), self.pet, self.pet["stopped"]
        if home != bool(stopped):
            return False
        if not home:
            self.pet = {**pet, "stopped": at}
            return True
        since = at - max(stopped - pet["at"], 0)
        grown = max(min(since, pet["wet"]) - pet["at"], 0) / 3600
        self.pet = {**pet, "stopped": 0, "at": since, "tree": min(pet["tree"] + grown, GROWN)}
        return True

    async def _keep(self):
        await self.storage.set("pet", {**self.pet, "seen": self.seen})

    async def configure(self):
        self._publish()

    def routes(self):
        return [("POST", "sync", self._sync)]

    async def _sync(self, req):
        at = time.time()
        try:
            body = await req.json()
            change, base, now = str(body["id"])[:40], clean(body["base"], at), clean(body["now"], at)
        except (ValueError, KeyError, TypeError) as e:
            raise web.HTTPBadRequest(text="pet") from e
        if change not in self.seen:
            self.pet = merge(self.pet, base, now)
            self.seen = [*self.seen, change][-MAX_SEEN:]
            self._publish()
            await self._keep()
        return web.json_response(self._state())

    def _state(self):
        name = " ".join(str(self.config.get("name") or "").split())[:16]
        return {**self.pet, "name": name or NAME}

    def _publish(self):
        self.publish(self._state())

    def stream_deck(self, w, wide, high):
        s = self.host.state.get("pet") or {}
        if not s:
            return keyart.away("pet")
        gone = max((s["stopped"] or time.time()) - s["at"], 0) / 3600
        level = lambda key, rate: keyart.part(max(s[key] - gone * rate, 0) / 100)  # noqa: E731
        rings = [{"t": "ring", "ratio": level(key, rate), "icon": icon, "foot": self.t(f"pet.{key}")} for key, rate, icon in (
            ("food", 3, "bowl"), ("joy", 2, "heart"), ("rest", 1, "bolt"))]
        return {"faces": [min(rings, key=lambda r: r["ratio"])] if wide * high == 1 else rings[:wide * high]}

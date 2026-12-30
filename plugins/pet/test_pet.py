import asyncio
import importlib.util
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from aiohttp import web

HERE = Path(__file__).resolve().parent
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))

spec = importlib.util.spec_from_file_location("pet_plugin", HERE / "plugin.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

NOW = 1_790_000_000


class FakeHost:
    def __init__(self):
        self.data = Path(os.environ["DASHHUB_DATA"])
        self.state = {}
        self.plugins = {}
        self.deck = {"idle": {"seconds": 90}}
        self.settings = {"clients": [], "casts": []}
        self.usage = SimpleNamespace(types=frozenset())

    def set_state(self, key, value):
        self.state[key] = value


def merging():
    base = {**mod.fresh(NOW - 5000), "coins": 100, "own": ["hat.cap", "roof.blue"], "on": {"hat": "cap"}}
    phone = {**base, "at": NOW - 100, "coins": 130, "xp": 12, "food": 90, "tree": 9, "gift": "2026-09-21", "streak": 3}
    hub = {**base, "at": NOW - 50, "coins": 70, "food": 40, "own": [*base["own"], "neck.scarf"], "on": {"hat": "cap", "neck": "scarf"}}
    both = mod.merge(mod.merge(base, base, phone), base, hub)
    assert (both["coins"], both["xp"], both["tree"]) == (100, 12, 9), "what two screens earned and spent adds up"
    assert both["food"] == 40 and both["at"] == NOW - 50, "the needs are those of the last one"
    assert mod.merge({**base, "stopped": NOW}, base, phone)["stopped"] == NOW, "only the PC knows whether it has a home"
    assert both["own"] == ["hat.cap", "roof.blue", "neck.scarf"] and both["on"]["neck"] == "scarf"
    assert (both["gift"], both["streak"]) == ("2026-09-21", 3)
    late = mod.merge(both, base, {**base, "coins": 105})
    assert late["on"] == both["on"] and late["food"] == 40 and late["coins"] == 105, "an old screen only brings its difference"
    assert mod.merge({**base, "coins": 0}, base, {**base, "coins": 0})["coins"] == 0, "never below zero"
    first = {**base, "coins": 80, "xp": 10, "gift": "2026-09-21", "paid": 20, "own": [*base["own"], "neck.scarf"]}
    second = {**base, "coins": 115, "xp": 5, "gift": "2026-09-21", "paid": 15}
    both = mod.merge(mod.merge(base, base, first), base, first)
    assert (both["coins"], both["xp"]) == (80, 10), "the gift of the day and an object count once, whoever took them"
    assert mod.merge(mod.merge(base, base, first), base, second)["coins"] == 80
    first = {**base, "met": ["fox", "cat"], "hello": 9, "did": {"day": "2026-09-21", "eat": 2, "score": 30}}
    second = {**base, "met": ["owl"], "hello": 8, "did": {"day": "2026-09-21", "eat": 1, "pat": 4, "score": 12}}
    both = mod.merge(mod.merge(base, base, first), base, second)
    assert sorted(both["met"]) == ["cat", "fox", "owl"] and both["hello"] == 9
    assert both["did"] == {"day": "2026-09-21", "eat": 3, "pat": 4, "score": 30}, "both screens count for the goals of the day"
    assert mod.merge(both, base, {**base, "did": {"day": "2026-09-22", "eat": 1}})["did"] == {"day": "2026-09-22", "eat": 1}


def prices():
    rows = re.findall(r'item\("(\w+)", "(\w+)", (\d+)', (HERE / "game.js").read_text(encoding="utf-8"))
    assert {(slot, look, int(price)) for slot, look, price in rows} == {(slot, look, price) for slot, looks in mod.PRICES.items() for look, price in looks.items()}


def cleaning():
    good = mod.fresh(NOW)
    assert mod.clean(good, NOW) == good
    wild = mod.clean({**good, "food": 900, "coins": -4, "tree": 10 ** 9, "at": NOW * 2, "wet": NOW * 2, "own": ["hat.cap", "hat.cap", "../x", 4], "on": {"hat": "cap", "roof": "gold"},
                      "gift": "9999-01-01", "extra": "x" * 9999}, NOW)
    assert (wild["food"], wild["coins"], wild["tree"], wild["at"], wild["wet"]) == (100, 0, mod.GROWN, NOW, NOW + mod.WET_FOR)
    assert wild["own"] == ["hat.cap"] and wild["on"] == {"hat": "cap"} and wild["gift"] < "2027" and "extra" not in wild
    odd = mod.clean({**good, "own": ["hat.nan", "hat.zzz", "neck.scarf"], "on": {"hat": float("nan"), "neck": "scarf"}}, NOW)
    assert odd["on"] == {"neck": "scarf"} and mod.clean({**odd, "on": {"hat": "zzz"}}, NOW)["on"] == {}, "only what a screen can draw is worn"
    old = {k: v for k, v in good.items() if k not in ("met", "did", "hello", "doze")}
    assert mod.clean(old, NOW) == good, "a pet from before the visitors is still welcome"
    assert mod.clean({**good, "doze": True}, NOW)["doze"] is True and mod.clean({**good, "doze": "x"}, NOW)["doze"] is False
    odd = mod.clean({**good, "met": ["cat", "wolf", 4], "did": {"day": "2026-09-21", "eat": 1e9, "pat": 5000, "x": 1}}, NOW)
    assert odd["met"] == ["cat"] and odd["did"] == {"day": "2026-09-21", "pat": 999} and mod.clean({**good, "met": 4, "did": {"day": "../x"}}, NOW) == good
    for bad in (None, [], {**good, "food": "9"}, {**good, "xp": float("nan")}, {**good, "coins": True}, {k: v for k, v in good.items() if k != "at"}):
        try:
            mod.clean(bad, NOW)
        except ValueError:
            continue
        raise AssertionError(f"accepted {bad}")


async def plugin():
    host = FakeHost()
    p = mod.Pet(host, HERE)
    p.config = {"name": "  Nova  "}
    await p.start()
    assert host.state["pet"]["name"] == "Nova" and host.state["pet"]["coins"] == 40
    base = {k: v for k, v in host.state["pet"].items() if k != "name"}

    def request(body):
        async def read():
            return json.loads(json.dumps(body))
        return SimpleNamespace(json=read)

    change = {"id": "one", "base": base, "now": {**base, "coins": 55}}
    for _ in range(2):
        answer = json.loads((await p._sync(request(change))).text)
        assert answer["coins"] == 55 and host.state["pet"]["coins"] == 55, "sent again after a lost answer, it counts once"
    assert "seen" not in answer
    for body in ({}, {"id": "two", "base": base}, {"base": base, "now": base}, {"id": "two", "base": base, "now": {**base, "food": None}}, []):
        try:
            await p._sync(request(body))
        except web.HTTPBadRequest:
            continue
        raise AssertionError(f"accepted {body}")
    await p.stop()
    again = mod.Pet(host, HERE)
    again.config = {}
    await again.start()
    await again._sync(request(change))
    assert host.state["pet"]["coins"] == 55 and host.state["pet"]["name"] == "Dashy", "it is kept for the next start"
    await again.stop()
    assert len(again.stream_deck({}, 1, 1)["faces"]) == 1 and len(again.stream_deck({}, 3, 1)["faces"]) == 3


def homes():
    host = FakeHost()
    p = mod.Pet(host, HERE)
    assert not p._has_home()
    host.deck["idle"]["lost"] = "pet"
    assert not p._has_home(), "the screen of an absent PC does not count"
    host.usage.types = frozenset({"pet.home"})
    assert p._has_home()
    host.usage.types = frozenset()
    host.settings["casts"] = [{"ip": "10.0.0.9", "saver": "pet"}]
    assert p._has_home()
    host.settings["casts"] = []
    for idle in ({"mode": "pet"}, {"mode": "clock", "night": {"mode": "pet"}}):
        host.deck["idle"] = {"seconds": 90, **idle}
        assert p._has_home()
        host.deck["idle"]["seconds"] = 0
        assert not p._has_home(), "a screensaver that never comes"

    p.pet = {**mod.fresh(NOW), "wet": NOW + 4 * 3600}
    assert p._settle(NOW + 7200) and p.pet["stopped"] == NOW + 7200 and not p._settle(NOW + 9000)
    host.usage.types = frozenset({"pet.home"})
    assert p._settle(NOW + 90000) and not p._settle(NOW + 90001)
    assert (p.pet["stopped"], p.pet["at"], p.pet["tree"]) == (0, NOW + 90000 - 7200, 10), "only the two hours it had a home count, and the tree kept growing"


merging()
homes()
prices()
cleaning()
asyncio.run(plugin())
print("pet: ok")

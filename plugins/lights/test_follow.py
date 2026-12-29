import asyncio
import copy
import importlib.util
import io
import os
import sys
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("lights_plugin", HERE / "plugin.py", submodule_search_locations=[str(HERE)])
lights = sys.modules["lights_plugin"] = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lights)
follow = sys.modules["lights_plugin.follow"]
lights.MDNS = False
lights.lepro.supported = lambda: False
follow.TICK = 0.02
follow.QUIET = 0.1
follow.REST = 0.2
lights.PACE.clear()


def picture(*colors):
    image = Image.new("RGB", (40, 40))
    for i, color in enumerate(colors):
        image.paste(color, (i * 40 // len(colors), 0, 40, 40))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue(), "image/png"


class Bulbs:
    """A brand kept in memory: what each light shows, and every order it got."""

    released = False

    def __init__(self, **bulbs):
        self.bulbs = {k: {"name": k, "address": k, "color": True, "white": True, "state": {"on": True, "level": 0.5, "look": "#ffffff"}, **v} for k, v in bulbs.items()}
        self.got = []

    async def poll(self, *_):
        return copy.deepcopy(self.bulbs)

    async def close(self):
        pass

    async def send(self, light, on=None, level=None, color=None, kelvin=None):
        state = self.bulbs[light["address"]]["state"]
        self.got.append((light["address"], {k: v for k, v in (("on", on), ("level", level), ("color", color), ("kelvin", kelvin)) if v is not None}))
        if not light.get("soft"):
            state["on"] = on is not False
        if level is not None:
            state["level"] = level
        if color is not None:
            state.pop("kelvin", None)
            state["look"] = lights.tint(color)
        if kelvin is not None:
            state.update(kelvin=kelvin, look=lights.warmth(kelvin))


class Keyboard(Bulbs):
    async def paint(self, light, colors, level=None, fade=0, glow=1):
        self.got.append((light["address"], {"paint": list(colors), "level": level, "glow": glow}))
        self.bulbs[light["address"]]["state"].update(looks=[lights.tint(c) for c in colors], kept=list(colors))

    async def restore(self, light, kept):
        self.got.append((light["address"], {"restore": kept}))


class Host:
    def __init__(self, state=None):
        self.state, self.data, self.http = state if state is not None else {}, Path(tempfile.mkdtemp()), None
        self.art = picture((220, 20, 20))
        self.seen, self.frames, self.listening = True, asyncio.Queue(), 0
        self.audio = SimpleNamespace(listen=self.listen)
        self.plugins = {"media": SimpleNamespace(id="media", interval=0.01, prefer="", backend=SimpleNamespace(art=self.cover), poll=self.media)}
        self.polled = 0

    async def media(self):
        self.polled += 1

    async def cover(self, _):
        return self.art

    @asynccontextmanager
    async def listen(self):
        self.listening += 1
        try:
            yield self.frames
        finally:
            self.listening -= 1

    def watched(self):
        return self.seen

    def enabled(self, plugin):
        return True

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass


async def until(check, seconds=3):
    end = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < end, "never happened"
        await asyncio.sleep(0.01)


async def fails(call, words):
    try:
        await call
    except (ValueError, ConnectionError) as e:
        assert words in str(e).lower(), str(e)
        return
    raise AssertionError("did not fail")


async def started(host, drivers):
    plugin = lights.Lights(host, HERE)
    plugin.config["brands"] = list(drivers)
    plugin.publish = lambda state: host.set_state("lights", state)
    for b in lights.BRANDS:
        plugin.config.setdefault("brands", []).append(b) if b in drivers and b not in plugin.config["brands"] else None
    real = lights.OpenRGB
    lights.OpenRGB = lambda: drivers.get("openrgb") or real()
    try:
        await plugin.start()
    finally:
        lights.OpenRGB = real
    plugin.drivers.update(drivers)
    plugin.publish(await plugin.poll())
    return plugin


async def keep_polling(plugin):
    while True:
        await plugin.poll()
        await asyncio.sleep(0.02)


async def main():
    vivid = follow.vivid(picture((20, 20, 20), (200, 30, 30), (30, 60, 200))[0])
    assert len(vivid) == 2 and {max(range(3), key=c.__getitem__) for c in vivid} == {0, 2}, vivid
    assert follow.vivid(picture((90, 90, 90))[0]) == [follow.PALE]
    middle = follow.between((52, 199, 89), (255, 59, 48), 0.5)
    assert middle[0] > 180 and middle[1] > 180 and middle[2] < 90, middle

    wiz = Bulbs(desk={}, shelf={"state": {"on": True, "level": 0.8, "look": lights.warmth(2700), "kelvin": 2700}}, hall={"state": {"on": False, "level": 0.3, "look": "#ffffff"}})
    keys = Keyboard(keyboard={"places": [0, 0.5, 1], "live": True, "white": False, "extra": {"modes": {"direct": {}}},
                              "state": {"on": True, "level": 1, "look": "#0000ff", "kept": [(0, 0, 255)] * 3}})
    host = Host({"media": {"has": True, "playing": True, "title": "One", "artist": "A"}})
    plugin = await started(host, {"wiz": wiz, "openrgb": keys})
    polling = asyncio.create_task(keep_polling(plugin))
    look = lambda k: wiz.bulbs[k]["state"]["look"]
    red = lambda c: int(c[1:3], 16) > 200 and int(c[3:5], 16) < 60
    assert not plugin.wanted() and not plugin.always

    # Everything follows the cover, except what is off.
    await plugin.follow("all", "cover")
    assert plugin.wanted() and plugin.always and plugin.watching() == ("media",)
    assert host.state["lights"]["following"]["desk"] == {"cover": True} == host.state["lights"]["following"]["all"]
    await until(lambda: red(look("desk")) and red(look("shelf")) and any("paint" in d or "color" in d for _, d in keys.got))
    assert look("hall") == "#ffffff" and not wiz.bulbs["hall"]["state"]["on"]
    sent = len(wiz.got)
    await asyncio.sleep(0.15)
    assert len(wiz.got) == sent, "the same color is not sent again"
    host.art = picture((30, 60, 220))
    host.state["media"] = {**host.state["media"], "title": "Two"}
    await until(lambda: look("desk").endswith("ff"))

    # A color given by hand to one light takes it out, the others go on.
    await plugin.color("desk", color="#00ff00")
    host.art = picture((220, 20, 20))
    host.state["media"] = {**host.state["media"], "title": "Three"}
    await until(lambda: red(look("shelf")))
    assert look("desk") == "#00ff00" and host.state["lights"]["following"]["desk"] == {"cover": True} or plugin._state()["following"]["desk"] == {}

    # The closest choice wins over the group, and survives an order given to the group.
    host.state["system"] = {"cpu": 100}
    await plugin.follow("desk", "value", path="system.cpu", low=0, high=100, **{"from": "#00ff00", "to": "#ff0000"})
    assert set(plugin.watching()) == {"media", "system", "cpu"}
    await until(lambda: look("desk") == "#ff0000")
    host.state["system"] = {"cpu": 0}
    await until(lambda: look("desk") == "#00ff00")
    host.state["system"] = {"cpu": 50}
    await until(lambda: look("desk") == "#ffff00")
    await plugin.color("all", color="#ff00ff")
    assert look("shelf") == "#ff00ff" and look("desk") == "#ffff00"
    assert plugin._state()["following"]["shelf"] == {} and plugin._state()["following"]["desk"] == {"value": True, "value:system.cpu": True}
    await plugin.follow("desk", "off")
    assert not plugin.rules
    await until(lambda: look("desk") == "#00ff00" and not plugin.held)

    # The music stops: every light gets its own look back, and takes the cover again after.
    await plugin.white("shelf", kelvin=2700)
    await asyncio.sleep(0.05)
    await plugin.follow("all", "cover")
    await until(lambda: red(look("shelf")))
    host.state["media"] = {**host.state["media"], "playing": False}
    await until(lambda: wiz.bulbs["shelf"]["state"].get("kelvin") == 2700 and look("desk") == "#00ff00")
    assert wiz.bulbs["shelf"]["state"]["level"] == 0.8 and any("restore" in d for _, d in keys.got)
    host.state["media"] = {**host.state["media"], "playing": True}
    await until(lambda: red(look("shelf")))

    # An alert comes first, then the light follows again. A light that was off goes back off.
    wiz.got.clear()
    await plugin.flash("shelf", color="#0000ff", times=1)
    await until(lambda: ("shelf", {"level": 1, "color": [0, 0, 255]}) in wiz.got)
    await until(lambda: "shelf" not in plugin.alerts and red(look("shelf")))
    assert wiz.bulbs["shelf"]["state"]["level"] == 0.8
    await plugin.light("hall", mode="off")
    wiz.bulbs["hall"]["state"].update(level=0.3, look="#ffffff")
    await asyncio.sleep(0.05)
    await plugin.flash("hall", times=1)
    await until(lambda: "hall" not in plugin.alerts)
    assert wiz.bulbs["hall"]["state"] == {"on": False, "level": 0.3, "look": "#ffffff"}, [g for g in wiz.got if g[0] == "hall"]

    await plugin.light("desk", mode="off")
    await asyncio.sleep(0.4)
    assert not wiz.bulbs["desk"]["state"]["on"], "following never turns a light on"
    await plugin.light("desk", mode="on")
    await until(lambda: red(look("desk")))

    # A choice survives a restart, and stopping gives the lights back.
    await plugin.stop()
    polling.cancel()
    assert wiz.bulbs["shelf"]["state"]["kelvin"] == 2700
    plugin = await started(host, {"wiz": wiz, "openrgb": keys})
    polling = asyncio.create_task(keep_polling(plugin))
    await until(lambda: red(look("shelf")))
    await plugin.follow("all", "off")
    await until(lambda: not plugin.held and not plugin.follower)
    assert not plugin.wanted() and not plugin.always

    # A gauge and the rhythm, LED by LED, only where it is allowed.
    keys.got.clear()
    host.state["system"] = {"cpu": 50}
    await plugin.follow("keyboard", "value", path="system.cpu", gauge=True)
    await until(lambda: any("paint" in d for _, d in keys.got))
    first, half, last = keys.got[-1][1]["paint"]
    assert last == (0, 0, 0) and first == (52, 199, 89) and half != (0, 0, 0)
    await fails(plugin.follow("desk", "music"), "openrgb")
    keys.got.clear()
    await plugin.follow("keyboard", "music")
    await until(lambda: host.listening)
    host.frames.put_nowait(["k", 0, -20, 90, 80, 10, 10, 100, 0, 0, 0, 0, 0, 0])
    host.frames.put_nowait(["k", 0, -60, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    await until(lambda: sum("paint" in d for _, d in keys.got) == 2)
    loud, quiet = (d["glow"] for _, d in keys.got if "paint" in d)
    assert loud == 1 and 0.7 < quiet < 1, "it lights up at once and fades slowly"
    await plugin.brightness(0.4, light="keyboard")
    host.frames.put_nowait(["k", 0, -60, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0])
    await until(lambda: keys.got[-1][1].get("level") == 0.4)
    await plugin.follow("keyboard", "off")
    await until(lambda: not host.listening and not plugin.held)

    # Without a screen, it reads by itself what it follows.
    host.seen = False
    await plugin.follow("desk", "cover")
    await until(lambda: host.polled > 1)
    await plugin.follow("desk", "off")
    host.seen = True

    await fails(plugin.follow("desk", "value", path=""), "value")
    host.plugins.pop("media")
    await fails(plugin.follow("desk", "cover"), "media")

    await plugin.rename("desk", "  My lamp ")
    await plugin.poll()
    assert plugin._state()["names"]["desk"] == "My lamp"
    await plugin.rename("desk", "")
    assert plugin.lights["desk"]["name"] == "desk"

    # Another light extension: one more brand, gone when it is off.
    orders = []

    async def set_lamp(lamp, **change):
        orders.append((lamp, change))

    hue = SimpleNamespace(id="hue", interval=2, set_lamp=set_lamp, lamps=lambda: {
        "3": {"name": "Sofa", "color": True, "white": True, "state": {"on": True, "level": 0.5, "hue": 0, "saturation": 100}}})
    host.plugins["hue"] = hue
    plugin.config["brands"] = ["wiz", "hue"]
    state = await plugin.poll()
    assert state["names"]["hue-3"] == "Sofa" and state["looks"]["hue-3"] == ["#ff0000"] and state["brands"]["hue-3"] == "Philips Hue"
    await plugin.color("hue-3", color="#0000ff", fade=1)
    assert orders == [("3", {"fade": 1000, "soft": False, "on": None, "level": None, "color": [0, 0, 255], "kelvin": None})], orders
    host.plugins.pop("hue")
    assert "hue-3" not in (await plugin.poll())["names"]
    polling.cancel()
    await plugin.stop()


async def after_the_review():
    wiz = Bulbs(desk={}, lamp={"state": {"on": True, "level": 0.5, "look": "#ffffff"}})
    keys = Keyboard(keyboard={"places": [0, 1], "live": True, "white": False, "extra": {"modes": {"direct": {}}},
                              "state": {"on": True, "level": 1, "look": "#0000ff", "kept": [(0, 0, 255)] * 2}},
                    old={"white": False, "extra": {"modes": {}}})
    host = Host({"system": {"cpu": 0}, "media": {"has": True, "playing": True, "title": "One", "artist": "A"}})
    host.on = {"media"}
    host.enabled = lambda p: p.id in host.on
    plugin = await started(host, {"wiz": wiz, "openrgb": keys})
    state = lambda k: wiz.bulbs[k]["state"]

    host.plugins["hue"] = SimpleNamespace(id="hue", lamps=dict)
    assert plugin.reads == (), "Lights never turns the Hue extension on by itself"
    host.on.add("hue")
    assert plugin.reads == ("hue",)

    # Turned off in its own app, before the next reading: neither following nor an effect lights it.
    await plugin.follow("desk", "value", path="system.cpu")
    await until(lambda: state("desk")["look"] == "#34c759")
    state("desk")["on"] = False
    host.state["system"] = {"cpu": 100}
    lights.PACE["wiz"] = 0.05
    await until(lambda: state("desk")["look"] == "#ff3b30")
    assert not state("desk")["on"]
    await plugin.follow("desk", "off")
    await until(lambda: not plugin.held and not plugin.always)
    assert not state("desk")["on"]
    await plugin.effect("lamp", effect="rainbow")
    assert plugin.always, "an effect keeps the lights read with no screen open"
    await until(lambda: state("lamp")["look"] != "#ffffff")
    state("lamp")["on"] = False
    await asyncio.sleep(0.2)
    assert not state("lamp")["on"]

    # Off, an effect turns it on. Stopping DashHub undoes the effect, and leaves off what is off.
    await plugin.effect("lamp", effect="stop")
    await plugin.poll()
    await plugin.effect("lamp", effect="rainbow")
    assert state("lamp")["on"]
    await plugin.effect("lamp", effect="stop")
    assert not plugin.always

    # Without a Direct mode, no effect.
    await fails(plugin.effect("old", effect="rainbow"), "effect")

    # An order during an alert, and two alerts in a row, keep the level and the look.
    await asyncio.sleep(0.25)
    state("lamp").update(on=True, level=0.5, look="#ffffff")
    await plugin.poll()
    await plugin.flash("lamp", times=2)
    await until(lambda: state("lamp")["level"] == 1)
    await plugin.poll()
    await plugin.color("lamp", color="#00ff00")
    assert state("lamp")["level"] == 0.5 and state("lamp")["look"] == "#00ff00", state("lamp")
    await plugin.poll()
    await plugin.flash("lamp", times=1)
    await until(lambda: state("lamp")["level"] == 1)
    await plugin.poll()
    await plugin.brightness(0.3, light="lamp")
    assert state("lamp")["level"] == 0.3 and state("lamp")["look"] == "#00ff00", state("lamp")
    await plugin.poll()
    await plugin.flash("lamp", times=1)
    await until(lambda: state("lamp")["level"] == 0.05)
    await plugin.poll()
    await until(lambda: "lamp" not in plugin.alerts)
    await plugin.flash("lamp", times=1)
    await until(lambda: "lamp" not in plugin.alerts)
    assert state("lamp")["level"] == 0.3 and state("lamp")["look"] == "#00ff00", state("lamp")

    # A keyboard that follows the music turns off at once.
    await plugin.follow("keyboard", "music")
    await until(lambda: host.listening)
    await plugin.light("keyboard", mode="off")
    keys.got.clear()
    host.frames.put_nowait(["k", 0, -20, 90, 80, 10, 10, 100, 0, 0, 0, 0, 0, 0])
    await asyncio.sleep(0.1)
    assert not keys.got, keys.got
    await plugin.follow("keyboard", "off")

    # The choice of a light that is gone goes away with "nothing for all".
    await plugin.follow("desk", "value", path="system.cpu")
    del plugin.lights["desk"]
    await plugin.follow("all", "off")
    assert not plugin.rules

    await plugin.poll()
    await plugin.effect("lamp", effect="rainbow")
    await until(lambda: state("lamp")["look"] != "#00ff00")
    await plugin.follow("desk", "value", path="system.cpu")
    await asyncio.sleep(0.1)
    state("desk")["on"] = False
    await plugin.poll()
    await plugin.stop()
    assert state("lamp")["look"] == "#00ff00" and not state("desk")["on"], (state("lamp"), state("desk"))


if __name__ == "__main__":
    asyncio.run(main())
    asyncio.run(after_the_review())
    print("lights follow: ok")

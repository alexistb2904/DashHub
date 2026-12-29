import asyncio
import colorsys
import math
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from . import effects
from .grab import HIGH, WIDE, Full, Shared, Shrunk, small, unlocked

SIDES = ("left", "top", "right", "bottom", "all")
SOFT = 4
DEPTH = 0.3
RATE, FASTEST = 15, 25
BARS_LAST = 1.5
SHARE_AGAIN = 30
DRAFT = 15
TEST = (("sides", 6), ("top", 5), ("tour", 12), ("sunset", 6), ("black", 3))


def inside(area, margins):
    """The part of a screen left once its margins, in pixels, are taken off."""
    def cut(side, whole):
        try:
            return max(0, min(round(whole * 0.45), int(margins.get(side) or 0)))
        except (TypeError, ValueError):
            return 0

    left, top = cut("left", area["width"]), cut("top", area["height"])
    return {"left": area["left"] + left, "top": area["top"] + top, "width": area["width"] - left - cut("right", area["width"]),
            "height": area["height"] - top - cut("bottom", area["height"])}


def zone_of(part):
    """The part of the screen a section follows, as left, top, right and bottom from 0 to 1. None for the edge it is on."""
    try:
        left, top, right, bottom = (max(-0.5, min(1.5, float(v))) for v in part.get("zone"))
        far = max(0.0, min(1.0, float(part.get("far") or 0)))
    except (TypeError, ValueError):
        return {}
    return {"zone": (left, top, right, bottom), "far": far} if right - left >= 0.01 and bottom - top >= 0.01 else {}


def parts_of(layout, light, count):
    """The sections of a light around the screen, cleaned. A light with a single color is one section."""
    out = []
    for p in layout if isinstance(layout, list) else []:
        if not isinstance(p, dict) or p.get("light") != light or p.get("side") not in SIDES:
            continue
        try:
            first, last = sorted((int(p.get("first") or 1), int(p.get("last") or count)))
            begin, end = sorted(max(-0.5, min(1.5, float(p.get(k, d)))) for k, d in (("from", 0), ("to", 1)))
        except (TypeError, ValueError):
            continue
        first, last = max(1, first), min(count, last)
        if first <= last:
            out.append({"side": p["side"], "first": first, "last": last, "flip": bool(p.get("flip")), "from": begin, "to": end, **zone_of(p)})
    return out


def around(count):
    """Where a light goes until someone says so: up the left side, across the top and down the right one."""
    side = round(count * 9 / 34)
    return parts_of([{"side": "left", "last": side, "flip": True}, {"side": "top", "first": side + 1, "last": count - side}, {"side": "right", "first": count - side + 1}]
                    if side else [{"side": "all"}], None, count)


def spots(parts, count):
    """For each LED its place on the screen, from 0 to 1: a point, or an area. None leaves it dark, a side alone means the whole of it."""
    out = [None] * count
    for p in parts:
        n = p["last"] - p["first"] + 1
        for i in range(n):
            if "zone" in p:
                out[p["first"] - 1 + i] = onto(p["zone"]) if count == 1 or p["side"] == "all" else share(p, n - i - 1 if p["flip"] else i, n)
                continue
            along = max(0, min(1, p["from"] + (n - i - 0.5 if p["flip"] else i + 0.5) / n * (p["to"] - p["from"])))
            out[p["first"] - 1 + i] = p["side"] if count == 1 or p["side"] == "all" else {
                "left": (0, along), "right": (1, along), "top": (along, 0), "bottom": (along, 1)}[p["side"]]
    return out


def share(part, i, n):
    """What one LED of a section takes of its zone. The farther it is, the more it takes of its neighbors too."""
    left, top, right, bottom = part["zone"]
    begin, end = max(0, i / n - part["far"] / 2), min(1, (i + 1) / n + part["far"] / 2)
    if part["side"] in ("left", "right"):
        return onto((left, top + begin * (bottom - top), right, top + end * (bottom - top)))
    return onto((left + begin * (right - left), top, left + end * (right - left), bottom))


def onto(area):
    """An area kept on the screen. What is past an edge, as the end of a strip longer than the screen, takes the color of that edge."""
    def side(begin, end):
        return (0, 0.05) if end <= 0 else (0.95, 1) if begin >= 1 else (max(0, begin), min(1, end))
    (left, right), (top, bottom) = side(area[0], area[2]), side(area[1], area[3])
    return left, top, right, bottom


def read(picture, places, vivid=1.25):
    """The color of each place. The blur makes neighbors melt together, corners included."""
    from PIL import Image, ImageFilter

    soft = picture.filter(ImageFilter.GaussianBlur(SOFT)).load()
    whole = {}

    def mean(side):
        if side not in whole:
            box = {"left": (0, 0, WIDE * DEPTH, HIGH), "right": (WIDE * (1 - DEPTH), 0, WIDE, HIGH), "top": (0, 0, WIDE, HIGH * DEPTH),
                   "bottom": (0, HIGH * (1 - DEPTH), WIDE, HIGH)}.get(side, (0, 0, WIDE, HIGH)) if isinstance(side, str) else tuple(v * size for v, size in zip(side, (WIDE, HIGH, WIDE, HIGH)))
            whole[side] = picture.resize((1, 1), Image.BOX, box=box).getpixel((0, 0))
        return whole[side]

    return [(0, 0, 0) if at is None else bright(mean(at) if isinstance(at, str) or len(at) == 4 else soft[round(at[0] * (WIDE - 1)), round(at[1] * (HIGH - 1))], vivid) for at in places]


def bright(color, vivid):
    # A LED at half its power still looks bright, and the mean of a picture is paler than the picture.
    h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in color))
    return tuple(round(c * 255) for c in colorsys.hsv_to_rgb(h, min(1, s * vivid), v ** 1.4))


def glide(before, after, part):
    return after if not before or len(before) != len(after) else [tuple(b if abs(b - a) < 2 else a + (round((b - a) * part) or (1 if b > a else -1)) for a, b in zip(p, q)) for p, q in zip(before, after)]


def lift(color, least):
    """A color no darker than `least`, its hue kept. Black has none and turns to a faint white, without a jump in between."""
    top = max(color)
    if top >= least:
        return color
    hue = min(1, top / 16)
    return tuple(round(least * (c / top * hue + 1 - hue)) if top else least for c in color)


def test_picture(at):
    """The picture of the test `at` seconds into it, and the name of its step. None once it is over."""
    for step, length in TEST:
        if at < length:
            break
        at -= length
    else:
        return None
    from PIL import Image, ImageDraw, ImageFilter

    picture = Image.new("RGB", (WIDE, HIGH))
    draw = ImageDraw.Draw(picture)
    if step == "sides":
        # The colors the editor gives to each side.
        draw.rectangle((0, 0, WIDE // 2 - 1, HIGH), "#00ff3c")
        draw.rectangle((WIDE // 2, 0, WIDE, HIGH), "#ff0000")
    elif step == "top":
        draw.rectangle((0, 0, WIDE, HIGH // 3), "#0050ff")
    elif step == "tour":
        way = at / length * 2 * (WIDE + HIGH)
        x, y = (way, 0) if way < WIDE else (WIDE, way - WIDE) if way < WIDE + HIGH else (2 * WIDE + HIGH - way, HIGH) if way < 2 * WIDE + HIGH else (0, 2 * (WIDE + HIGH) - way)
        draw.ellipse((x - 11, y - 11, x + 11, y + 11), "white")
    elif step == "sunset":
        for y in range(HIGH):
            down = y / (HIGH - 1)
            draw.line((0, y, WIDE, y), (round(40 + 200 * down), round(30 + 60 * down), round(140 - 110 * down)))
        draw.ellipse((44, 9, 56, 21), "#ffb020")
        picture = picture.filter(ImageFilter.GaussianBlur(2))
    return picture, step


def bars_of(picture):
    """How many rows and columns are black on both sides at once, as around a film. None for a picture all black, which says nothing."""
    light = picture.convert("L").tobytes()
    out = []
    for lines in ([light[y * WIDE:(y + 1) * WIDE] for y in range(HIGH)], [light[x::WIDE] for x in range(WIDE)]):
        lit = [i for i, line in enumerate(lines) if max(line) > 14]
        if not lit:
            return None
        before, after = lit[0], len(lines) - 1 - lit[-1]
        # The line where the film begins is half black.
        out.append(min(before, after) + 1 if min(before, after) and abs(before - after) < 2 and before < len(lines) // 3 else 0)
    return out[1], out[0]


class Sight:
    """Reads a screen of the PC, always from the same thread, as Windows wants it."""

    def __init__(self):
        self.pool = ThreadPoolExecutor(1, "lights-screen")
        self.display = self.shared = self.shrunk = None
        self.retry, self.full = -math.inf, False
        self.bars, self.guess, self.since = (0, 0), (0, 0), 0.0

    async def look(self, monitor, margins=None):
        return await asyncio.get_running_loop().run_in_executor(self.pool, self._look, monitor, margins or {})

    async def monitors(self):
        return await asyncio.get_running_loop().run_in_executor(self.pool, self._monitors)

    def film(self, picture):
        """The picture without the black bars of a film. New bars have to last, or a dark scene would pass for them."""
        from PIL import Image

        now, seen = time.monotonic(), bars_of(picture)
        if seen is not None:
            if seen != self.guess:
                self.guess, self.since = seen, now
            if now - self.since > BARS_LAST or seen[0] < self.bars[0] or seen[1] < self.bars[1]:
                self.bars = seen
        x, y = self.bars
        return picture.resize((WIDE, HIGH), Image.BOX, box=(x, y, WIDE - x, HIGH - y)) if x or y else picture

    def _open(self):
        from dashhub.screen_vision.display import DisplayCapture

        self.display = self.display or DisplayCapture()
        return self.display

    def _monitors(self):
        from dashhub.screen_vision.display import monitor_metadata

        display = self._open()
        display.select(1)
        return monitor_metadata(display._monitors)

    def _look(self, monitor, margins):
        display = self._open()
        if monitor is None:
            monitor = next((m["monitor"] for m in self._monitors() if m["is_primary"]), 1)
        if sys.platform == "win32":
            return self._windows(inside(display.select(monitor)[1], margins))

        def shot(capture, area, _):
            taken = capture.grab(inside(area, margins))
            return small(taken.bgra, *taken.size)

        return display.read(monitor, shot)

    def _windows(self, area):
        # Asked first: on a locked session the capture only fails after a graphics device was made, once a second.
        if not unlocked():
            raise OSError("the screen can't be read")
        if self.shared and self.shared.area != area:
            self._unshare(0)
        if not self.shared and time.monotonic() >= self.retry:
            try:
                self.shared, self.full = Shared(area), False
            except OSError as e:
                self.full = isinstance(e, Full)
                # Windows shares a screen with four programs at most, and never one that is turned.
                self.retry = time.monotonic() + SHARE_AGAIN
        if self.shared:
            try:
                return self.shared.grab()
            except OSError:
                self._unshare(1)
        self.shrunk = self.shrunk or Shrunk()
        return self.shrunk.grab(area)

    def _unshare(self, wait):
        self.shared.close()
        self.shared, self.retry = None, time.monotonic() + wait

    def _close(self):
        for one in (self.shared, self.shrunk, self.display):
            if one:
                one.close()
        self.display = self.shared = self.shrunk = None
        self.retry, self.full = -math.inf, False

    async def close(self):
        await asyncio.get_running_loop().run_in_executor(self.pool, self._close)


class Ambient:
    """Lights that show what is around them on the screen."""

    # How many times a second each brand takes a new color. One that is missing takes what the settings ask.
    LIMITS = {"wiz": 10, "govee": 10, "lifx": 15, "hue": 5, "elgato": 2, "nanoleaf": 0.5, "tapo": 0.5, "kasa": 0.5, "yeelight": 0.5, "twinkly": 0.5}
    # WLED goes back to its own look when it hears nothing for two seconds. A Lepro strip is let go after a minute.
    AGAIN = {"wled": 1, "lepro": 30}

    parts_of = staticmethod(parts_of)

    @staticmethod
    def _leds(light):
        return light.get("leds") or len(light.get("places") or [0])

    def _ambient_start(self):
        self.sight = Sight()
        self.filming, self.film, self.testing, self.seen_now, self.drafts = {}, None, None, None, {}
        self.film_error, self.patience = "", 0.0

    async def _ambient_stop(self):
        # The follower first, or it would start filming again.
        tasks = [t for t in (self.follower, self.film) if t]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self.filming, self.testing, self.drafts = {}, None, {}
        await self.sight.close()
        self.sight.pool.shutdown(wait=False)

    def _number(self, key, default, low, high):
        try:
            return max(low, min(high, float(self.config.get(key, default))))
        except (TypeError, ValueError):
            return default

    def _layout(self):
        layout = self._around().get("parts")
        return layout if isinstance(layout, list) else []

    def _around(self):
        around = self.config.get("screen_layout")
        return around if isinstance(around, dict) else {}

    def _margins(self):
        margins = self._around().get("margins")
        return margins if isinstance(margins, dict) else {}

    def _surrounds(self, light):
        return any(isinstance(p, dict) and p.get("light") == light for p in self._layout())

    def _filmed(self, key):
        """Whether the screen drives this light. Once some are placed around it, a group means only those."""
        if key in self.drafts:
            return True
        if self.testing is not None:
            return bool(self.lights[key].get("color")) and (self._surrounds(key) or not self._layout())
        rule = self._rule(key)
        return bool(rule) and rule["source"] == "screen"

    def _spots(self, light):
        count = self._leds(light)
        return spots(parts_of(self._layout(), light["key"], count) if self._surrounds(light["key"]) else around(count), count)

    def _monitor(self):
        chosen = str(self.config.get("screen_monitor") or "")
        return int(chosen) if chosen.isdigit() and 1 <= int(chosen) <= 32 else None

    def _film(self, keys):
        """Says which lights the screen now drives."""
        self.filming = {k: self.filming.get(k) or {"colors": None, "sent": None, "at": 0.0, "count": 0, "task": None} for k in keys}
        if self.filming and (not self.film or self.film.done()):
            self.film = asyncio.create_task(self._keep_filming())

    def _refilm(self):
        """Lets go at once of the lights the screen no longer drives. The next round gives them their look back."""
        self._wake()
        self.filming = {k: v for k, v in self.filming.items() if self._filmed(k)}

    def _expire(self):
        """Ends the test and the colors of the brush once their time is up."""
        now = time.monotonic()
        over = self.testing is not None and now - self.testing >= sum(length for _, length in TEST)
        if not over and all(d[1] >= now for d in self.drafts.values()):
            return False
        self.testing = None if over else self.testing
        self.drafts = {k: d for k, d in self.drafts.items() if d[1] >= now}
        self._refilm()
        return True

    async def draft(self, light, colors, exact=False):
        """Shows these colors on a light for a moment, while someone sets it up. Exact ones skip its brightness and its color profile."""
        if not colors:
            self.drafts.pop(light["key"], None)
            return self._refilm()
        count = self._leds(light)
        shown = [effects.parse(c) if re.fullmatch("#[0-9a-f]{6}", str(c)) else (0, 0, 0) for c in list(colors)[:count]]
        self.drafts[light["key"]] = shown + [(0, 0, 0)] * (count - len(shown)), time.monotonic() + DRAFT, exact
        if light["key"] not in self.filming:
            self._wake()
            await self._tick()
        return None

    async def _keep_filming(self):
        told = False
        while self.filming:
            began, rate = time.monotonic(), self._number("screen_rate", RATE, 1, FASTEST)
            if self._expire():
                continue
            try:
                if self.testing is not None:
                    # The picture waits for the lights: connecting to a strip takes a few seconds.
                    if began < self.patience and not all(one["count"] for one in self.filming.values()):
                        self.testing = began
                    picture, step = test_picture(began - self.testing)
                elif self.filming.keys() - self.drafts.keys():
                    picture, step = await self.sight.look(self._monitor(), self._margins()), ""
                    if self.config.get("screen_bars", True):
                        picture = self.sight.film(picture)
                else:
                    picture, step = None, ""
                told, self.film_error = False, ""
            except Exception as e:
                if not told:
                    print(f"lights: can't read the screen: {type(e).__name__}: {e}", flush=True)
                told, self.film_error = True, str(e)
                # A screen was unplugged or changed: start over with those there now.
                await self.sight.close()
                await asyncio.sleep(1)
                continue
            self.seen_now = (picture, step)
            smooth = self._number("screen_smooth", 0.1, 0, 1)
            part = 1 - math.exp(-1 / (rate * smooth)) if smooth else 1
            vivid, least = self._number("screen_vivid", 1.25, 0, 2), round(self._number("screen_least", 0, 0, 0.5) * 255)
            for key, one in list(self.filming.items()):
                light = self.lights.get(key)
                if not light or not light.get("state") or key in self.alerts or key not in self.held:
                    continue
                if key in self.drafts:
                    one["colors"] = self.drafts[key][0]
                elif picture:
                    # Most of the time nothing moves on a screen: the same picture gives the same colors.
                    seen = (picture, self._layout(), self._leds(light), vivid, least)
                    if one.get("seen") != seen:
                        spots = self._spots(light)
                        one["seen"], one["aim"] = seen, [lift(c, least) if spot else c for c, spot in zip(read(picture, spots, vivid), spots)]
                    one["colors"] = glide(one["colors"], one["aim"], part)
                else:
                    continue
                pace = min(rate, self.LIMITS.get(light["brand"], rate))
                quiet = began - one["at"]
                if one["task"] and not one["task"].done() or quiet < 0.9 / pace:
                    continue
                exact = key in self.drafts and self.drafts[key][2]
                fix, level = (None, 1) if exact else (self._fix(light), self.held[key]["level"])
                if one["sent"] != (one["colors"], level, fix) or quiet > self.AGAIN.get(light["brand"], math.inf):
                    one["at"] = began
                    one["task"] = self.held[key]["filmed"] = asyncio.create_task(self._light_up(light, one, level, fix, exact))
            await asyncio.sleep(max(0.005, 1 / rate - (time.monotonic() - began)))
        self.film = self.seen_now = None
        # Windows shares a screen with four programs: the place goes back at once.
        await self.sight.close()

    async def _light_up(self, light, one, level, fix, exact):
        colors, driver, soft = one["colors"], self.drivers[light["brand"]] if exact else self._driver(light), {**light, "soft": True, "fade": 0}
        try:
            if exact and getattr(driver, "own_level", False) and not one["count"]:
                await driver.send(soft, level=1)
            if len(colors) > 1:
                taken = await driver.paint(soft, colors, level)
            else:
                # A lamp has its brightness apart from its color: a dark picture dims it.
                top = max(colors[0])
                shade = [round(c * 255 / top) for c in colors[0]] if top else None
                taken = await driver.send(soft, level=max(0.01, level * top / 255), **({"color": shade} if shade else {}))
            if taken is not False:
                one["sent"] = (colors, level, fix)
                one["count"] += 1
        except self.bad:
            one["at"] = time.monotonic() + 2

    def ambient_view(self):
        """What the editor draws: the picture the lights follow and the color each one shows."""
        picture, step = self.seen_now or (None, "")
        return {"at": round(time.monotonic(), 2), "on": bool(self.filming), "following": bool(self.filming.keys() - self.drafts.keys()) and self.testing is None, "testing": self.testing is not None, "step": step, "error": self.film_error if self.filming else "",
                "slow": self.t("lights.screen_slow") if self.sight.full else "",
                "wide": WIDE, "high": HIGH, "pixels": picture.tobytes().hex() if picture else "",
                "lights": {k: {"colors": ["#{:02x}{:02x}{:02x}".format(*c) for c in one["colors"] or []], "sent": one["count"]} for k, one in self.filming.items()}}

import math
import re
import time

from . import effects

# What a light needs to show the colors it is asked for. Whites are pairs of a brightness and the color to send for it,
# colors pairs of the color wanted and the color to send. Under `least`, a white is too dim for the light to show.
# The first one was measured with a camera on an S1-5: led by led, it rounds dim whites down until only the red is left.
READY = [{"id": "lepro-s1", "name": "Lepro S1-5", "least": 36, "reach": 0.3, "vivid": 1, "curve": 1, "colors": [], "whites": [
    {"level": level, "to": to} for level, to in ((36, "#2e2d3e"), (40, "#2e3040"), (48, "#303746"), (64, "#404650"), (80, "#50545b"), (96, "#606265"), (110, "#6e6e6e"))]}]
MADE_FOR = {"lepro": "lepro-s1"}
NEAR = 5
# How long what was just sent is trusted over what the light says, in seconds.
FRESH = 5


def number(value, default, low, high):
    try:
        value = float(value)
        return max(low, min(high, value)) if math.isfinite(value) else default
    except (TypeError, ValueError):
        return default


def pairs(profile, name, key):
    found = profile.get(name)
    return [(p[key], effects.parse(p["to"])) for p in (found if isinstance(found, list) else [])[:64] if isinstance(p, dict) and p.get(key) and re.fullmatch("#[0-9a-f]{6}", str(p.get("to")))]


class Correction:
    """The colors to send to a light so that it shows the ones asked for."""

    def __init__(self, profile):
        self.least = number(profile.get("least"), 0, 0, 255)
        self.reach = number(profile.get("reach"), 1, 0.05, 1)
        self.vivid = number(profile.get("vivid"), 1, 0, 2)
        self.curve = number(profile.get("curve"), 1, 0.3, 3)
        self.whites = sorted({255: (255, 255, 255), **{number(level, 255, 1, 255): to for level, to in pairs(profile, "whites", "level")}}.items())
        self.anchors = []
        for wanted, to in pairs(profile, "colors", "from"):
            if re.fullmatch("#[0-9a-f]{6}", str(wanted)) and any(wanted := effects.parse(wanted)):
                top = max(wanted)
                self.anchors.append(([c / top for c in wanted], [(a - b) / top for a, b in zip(to, self._base(wanted))]))
        # White has its own values, and a color nobody corrected stays as it is.
        plain = ((1, 1, 1), (1, 0, 0), (0, 1, 0), (0, 0, 1)) if self.anchors else ()
        self.anchors += [(list(at), (0, 0, 0)) for at in plain if all(list(at) != known for known, _ in self.anchors)]

    def _white(self, level):
        above = next(i for i, (at, _) in enumerate(self.whites) if at >= level)
        high, to = self.whites[above]
        if not above:
            return [c * level / high for c in to]
        low, was = self.whites[above - 1]
        return [a + (b - a) * (level - low) / (high - low) for a, b in zip(was, to)]

    def _base(self, color):
        top = max(color)
        level = min(255, 255 * (top / 255) ** self.curve)
        color = [max(0, level - (top - c) * self.vivid * level / top) for c in color]
        near = max(0, 1 - (1 - min(color) / level) / self.reach)
        if level < self.least:
            return [c * (1 - near) for c in color]
        return [c + (w - level) * near for c, w in zip(color, self._white(level))]

    def _shift(self, color):
        """How far the corrected colors around this one pull it, the closest ones most."""
        away = [(sum((a - b) ** 2 for a, b in zip(color, at)), shift) for at, shift in self.anchors]
        exact = next((shift for d, shift in away if d < 1e-6), None)
        whole = sum(1 / d for d, _ in away) if exact is None else 1
        return exact or [sum(shift[i] / d for d, shift in away) / whole for i in range(3)]

    def __call__(self, color, level=1):
        """`level` is the brightness the light puts on top of the color."""
        top = max(color) * level
        if top <= 0:
            return tuple(color)
        out = self._base([c * level for c in color])
        if self.anchors:
            out = [c + shift * top for c, shift in zip(out, self._shift([c * level / top for c in color]))]
        out = [max(0, c) for c in out]
        fit = min(1 / level, 255 / max(1, *out))
        return tuple(round(c * fit) for c in out)


class Fixed:
    """A driver that corrects the colors on their way to one light."""

    def __init__(self, driver, fix, told):
        self.driver, self.fix, self.told = driver, fix, told

    def __getattr__(self, name):
        if name == "play":
            self.told.clear()
        return getattr(self.driver, name)

    def _tell(self, asked, sent, level, painted=False):
        self.told.clear()
        self.told.update(asked=[tuple(c) for c in asked], sent=sent, level=level, painted=painted, at=time.monotonic())
        return sent

    def _single(self, color, level):
        """One color for the whole light. A light with a mode of its own for a full color shows its dim whites right."""
        if getattr(self.driver, "clean", False):
            if max(color) == 255:
                sent = self.fix(color)
                return tuple(round(c * 255 / max(1, *sent)) for c in sent)
            return tuple(min(254, c) for c in self.fix(color, level))
        # Never turned off by a color: under its dimmest white, a light keeps the balance of that one.
        return self.fix(color, max(level, self.fix.least / max(1, *color)))

    async def send(self, light, **change):
        state, told = light.get("state") or {}, self.told
        level, shown = change.get("level"), told.get("asked")
        if change.get("kelvin"):
            told.clear()
        elif level and shown and not change.get("color") and not state.get("effect") and (time.monotonic() - told["at"] < FRESH or state.get("look") in map(effects.tint, shown)):
            # The correction depends on the brightness.
            if not told["painted"]:
                change["color"] = list(shown[0])
            elif getattr(self.driver, "clean", False):
                await self.driver.send(light, **change)
                return await self.paint(light, shown, level)
            else:
                told["level"] = level
        if color := change.get("color"):
            level = level or state.get("level") or 1
            change["color"] = list(self._tell([color], [self._single(color, level)], level)[0])
        return await self.driver.send(light, **change)

    async def paint(self, light, colors, level=None, fade=0, glow=1):
        shown = (light["state"]["level"] or 1) if level is None else level
        sent = [self.fix(c, shown * glow or 1) for c in colors]
        return await self.driver.paint(light, self._tell(colors, sent, shown, True), level, fade, glow)


class Correct:
    """Color profiles: which one each light has, and what they change."""

    def _correct_start(self):
        self.fixes, self.told = {}, {}

    def _corrections(self):
        found = self.config.get("correction")
        found = found if isinstance(found, dict) else {}
        profiles, lights = found.get("profiles"), found.get("lights")
        return [p for p in profiles if isinstance(p, dict)] if isinstance(profiles, list) else [], lights if isinstance(lights, dict) else {}

    def _fix(self, light):
        profiles, lights = self._corrections()
        chosen = lights.get(light["key"], MADE_FOR.get(light["brand"], ""))
        profile = next((p for p in (*profiles, *READY) if chosen and p.get("id") == chosen), None)
        if not profile:
            return None
        if self.fixes.get(chosen, (None,))[0] != profile:
            self.fixes[chosen] = profile, Correction(profile)
        return self.fixes[chosen][1]

    def _driver(self, target):
        driver, fix = self.drivers[target["brand"]], self._fix(target)
        if not fix:
            self.told.pop(target["key"], None)
            return driver
        return Fixed(driver, fix, self.told.setdefault(target["key"], {}))

    def _asked(self, key, color):
        """The color that was asked for, when the light says it shows its correction."""
        color, told = tuple(color[:3]), self.told.get(key) or {"sent": [], "asked": []}

        def full(c):
            return [x * 255 / max(1, *c) for x in c]

        # Some lights only say their hue and saturation, whatever the brightness of the color.
        for same in (lambda c: c, full):
            for sent, asked in zip(told["sent"], told["asked"]):
                if max(abs(a - b) for a, b in zip(same(sent), same(color))) <= NEAR:
                    return asked
        return color

    def _as_asked(self, light):
        """Puts what was asked in the state of a light, and keeps what it said under `shown`."""
        state, told = light.get("state"), self.told.get(light["key"])
        if not state or not told:
            return
        state["shown"] = state.get("look")
        for name in ("look", "looks"):
            if shown := state.get(name):
                state[name] = [effects.tint(self._asked(light["key"], effects.parse(c))) for c in shown] if name == "looks" else effects.tint(self._asked(light["key"], effects.parse(shown)))
        # A light that only knows its colors says a weaker one is a lower brightness.
        top = max(map(max, told["sent"]))
        if max(map(max, told["asked"])) == 255 > top and abs(state["level"] - told["level"] * top / 255) < 0.006:
            state["level"] = told["level"]

import asyncio
import colorsys
import contextlib
import io
import time

from dashhub.core.logic import resolve

from . import effects

TICK = 1
QUIET = 8
STEPS = 24
GLIDE = 800
REST = 5
SOURCES = ("cover", "music", "value", "screen")
DANCE = [(255, 45, 85), (175, 82, 222), (52, 120, 246), (50, 211, 230)]
PALE = (255, 236, 214)


def vivid(data):
    """Up to four colors of a picture, the one that marks it most first, bright enough for a lamp."""
    from PIL import Image

    with Image.open(io.BytesIO(data)) as picture:
        picture.thumbnail((64, 64))
        small = picture.convert("RGB").quantize(12)
    palette, found = small.getpalette(), []
    for count, i in small.getcolors():
        h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in palette[i * 3:i * 3 + 3]))
        found.append((count * s * v, h, s))
    found.sort(reverse=True)
    kept = []
    for score, h, s in found:
        if score > 64 * 64 * 0.005 and all(min(abs(h - k), 1 - abs(h - k)) > 0.07 for k, _ in kept):
            kept.append((h, s))
    return [tuple(round(c * 255) for c in colorsys.hsv_to_rgb(h, min(1, s * 1.3), 1)) for h, s in kept[:4]] or [PALE]


def spread(palette, places):
    return [effects.blend(palette, p * (len(palette) - 1)) if len(palette) > 1 else palette[0] for p in places]


def between(first, last, part):
    """A color between two others, around the color wheel, so that green to red goes through yellow."""
    (h1, s1, v1), (h2, s2, v2) = (colorsys.rgb_to_hsv(*(c / 255 for c in color)) for color in (first, last))
    h1, h2 = h1 if s1 else h2, h2 if s2 else h1
    turn = (h2 - h1 + 0.5) % 1 - 0.5
    return tuple(round(c * 255) for c in colorsys.hsv_to_rgb((h1 + turn * part) % 1, s1 + (s2 - s1) * part, v1 + (v2 - v1) * part))


class Follow:
    """What the lights do by themselves: follow the music or a value, flash, then come back to what they were."""

    pace = {}
    bad = (OSError,)

    async def _follow_start(self):
        self.held, self.alerts, self.dancing, self.resting, self.lately = {}, {}, {}, {}, {}
        self.follower = self.dancer = None
        self.busy = {}
        self.cover, self.palette, self.tries = None, [], 0
        self.heard, self.fed = -QUIET, {}
        rules = await self.storage.get("follow", {})
        self.rules = rules if isinstance(rules, dict) else {}
        self._wake()

    async def _follow_stop(self):
        tasks = [t for t in (self.follower, self.dancer, *self.busy.values(), *(a["task"] for a in self.alerts.values())) if t]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        # Turned off or closed, DashHub leaves the lights as it found them.
        with contextlib.suppress(asyncio.TimeoutError):
            async with asyncio.timeout(3):
                await asyncio.gather(*(self._leave(key) for key in {*self.alerts, *self.held, *self.playing}), return_exceptions=True)
        self.held, self.alerts = {}, {}

    async def _leave(self, key):
        light, alert, held, playing = self.lights.get(key), self.alerts.get(key), self.held.get(key), self._halt(key)
        if not light or not light.get("state") or not alert and not light["state"]["on"]:
            return
        if playing and playing.get("flow"):
            await self._driver(light).halt(light)
        snap = held["snap"] if held else alert["snap"] if alert else self.before.get(key)
        if snap and snap.get("playing"):
            # No effect goes on once DashHub is gone: back to what was there before it.
            snap = {**(self.before.get(key) or snap), "playing": None}
        if alert:
            await self._restore(key, {**snap, "level": alert["snap"]["level"], "on": alert["snap"]["on"]}, True)
        elif snap:
            await self._restore(key, snap, level=await self._dimmed(light, held))

    # ---- Who follows what: the closest choice wins ----

    def _chain(self, light):
        brand = self.lights[light]["brand"] if light in self.lights else ""
        return list(dict.fromkeys([light, *([f"all-{brand}"] if brand else []), "all"]))

    def _rule(self, light):
        by = next((k for k in self._chain(light) if k in self.rules), None)
        rule = self.rules.get(by)
        if not rule or rule["source"] not in SOURCES:
            return None
        # Once lights are placed around the screen, a group that follows it means only those.
        if rule["source"] == "screen" and by != light and light in self.lights and self._layout() and not self._surrounds(light):
            return None
        return rule

    def _ruled(self):
        return [r for r in self.rules.values() if r["source"] in SOURCES]

    async def _follow_rule(self, light, rule):
        self.rules.pop(light, None)
        inside = [k for k in self.rules if k != light and light in self._chain(k)]
        if rule:
            # A light set aside by hand joins its group again when the group starts something new.
            for k in inside:
                if self.rules[k]["source"] not in SOURCES:
                    del self.rules[k]
            self.rules[light] = rule
        elif light == "all":
            for k in [k for k in self.rules if k not in self.lights and not k.startswith("all")]:
                del self.rules[k]
        for k in [k for k in self.rules if self.rules[k]["source"] not in SOURCES and not any(w in self.rules for w in self._chain(k)[1:])]:
            del self.rules[k]
        await self.storage.set("follow", self.rules)
        self._wake()

    async def _claim(self, light, targets):
        """The lights an order given by hand really changes: a closer choice keeps following, the others stop."""
        if not self._ruled():
            return targets
        free = []
        for t in targets:
            chain = self._chain(t["key"])
            closer = chain[:chain.index(light)] if light in chain else []
            if not any(k in self.rules and self.rules[k]["source"] in SOURCES for k in closer):
                free.append(t)
        self.rules.pop(light, None)
        if any(k in self.rules and self.rules[k]["source"] in SOURCES for k in self._chain(light)[1:]):
            self.rules[light] = {"source": "none"}
        for t in free:
            held = self.held.pop(t["key"], None)
            self.lately.pop(t["key"], None)
            self.dancing.pop(t["key"], None)
            self.filming.pop(t["key"], None)
            if task := self.busy.pop(t["key"], None):
                task.cancel()
            if level := await self._dimmed(t, held):
                with contextlib.suppress(*self.bad):
                    await self._driver(t).send({**t, "soft": True}, level=level)
                t["state"]["level"] = level
        await self.storage.set("follow", self.rules)
        self._wake()
        return free

    async def _dimmed(self, light, held):
        """The brightness a light goes back to once DashHub no longer sets it. None when it was left alone."""
        if held and (task := held.get("filmed")):
            # Its last color must not land after what follows.
            await asyncio.wait({task}, timeout=2)
        return held["level"] if held and (held.get("filmed") or light["brand"] == "lepro") else None

    def _wake(self):
        follows = bool(self._ruled() or self.held or self.testing is not None or self.drafts)
        # An effect keeps the lights read too: one turned off elsewhere has to stop it.
        self.always = follows or any(p.get("task") for p in self.playing.values())
        if follows and not self.follower:
            self.follower = asyncio.create_task(self._keep_following())
        if usage := getattr(self.host, "usage", None):
            usage.changed()

    def wanted(self):
        return bool(getattr(self, "playing", None) or getattr(self, "held", None) or getattr(self, "rules", None) and self._ruled())

    def watching(self):
        words = {w for r in self._ruled() for w in (str(r.get("path") or "").split(".") if r["source"] == "value" else ["media"] if r["source"] != "screen" else [])}
        return tuple(sorted(w for w in words if w))

    # ---- The loop ----

    async def _keep_following(self):
        told = False
        while self._ruled() or self.held or self.testing is not None or self.drafts:
            try:
                await self._feed()
                await self._look_at_cover()
                if await self._tick():
                    self.publish(self._state())
            except Exception as e:
                if not told:
                    print(f"lights: can't follow: {e!r}", flush=True)
                told = True
            await asyncio.sleep(TICK)
        self.follower = None
        self._wake()

    async def _feed(self):
        """With no screen open, DashHub stops reading most values: read the ones the lights follow."""
        if getattr(self.host, "watched", lambda: True)():
            return
        plugins = getattr(self.host, "plugins", {})
        for pid in {w.partition("_")[0] for w in self.watching()} - {self.id}:
            p = plugins.get(pid)
            if p and self.host.enabled(p) and time.monotonic() - self.fed.get(p.id, -999) >= (p.interval or 2):
                self.fed[p.id] = time.monotonic()
                state = await p.poll()
                if state is not None:
                    self.host.set_state(p.id, state)

    def _media(self):
        media = self.host.state.get("media") or {}
        if media.get("has") and media.get("playing"):
            self.heard = time.monotonic()
        return media if time.monotonic() - self.heard < QUIET else None

    async def _look_at_cover(self):
        media = self._media()
        if not media or not any(r["source"] in ("cover", "music") for r in self._ruled()):
            return
        track = (media.get("title"), media.get("artist"))
        if track != self.cover:
            self.cover, self.tries = track, 3
        if not self.tries:
            return
        # The player often shows the new title before the new picture.
        self.tries -= 1
        player = getattr(self.host, "plugins", {}).get("media")
        try:
            found = await player.backend.art(player.prefer) if player else None
            if found:
                self.palette = await asyncio.to_thread(vivid, found[0])
        except Exception as e:
            print(f"lights: can't read the cover: {type(e).__name__}", flush=True)

    def _wish(self, light, rule):
        """The colors this light should show now, or None to give it back."""
        places = light.get("places") or [0]
        if not rule:
            return None
        if rule["source"] == "value":
            try:
                value, low, high = float(resolve(self.host.state, rule["path"])), float(rule["low"]), float(rule["high"])
            except (TypeError, ValueError):
                return None
            part = round(max(0.0, min(1.0, (value - low) / (high - low))) * STEPS) / STEPS
            first, last = effects.parse(rule["from"]), effects.parse(rule["to"])
            if rule.get("gauge") and len(places) > 1:
                return [between(first, last, p) if p <= part else (0, 0, 0) for p in places]
            return [between(first, last, part)]
        if rule["source"] == "screen" or not self._media() or rule["source"] == "music" and not light.get("live"):
            return None
        return spread(self.palette, places) if self.palette else None

    async def _tick(self):
        self._expire()
        jobs, dancing, filming = {}, {}, []
        for key, light in list(self.lights.items()):
            state, held = light.get("state"), self.held.get(key)
            if not state or key in self.alerts or not state["on"] or time.monotonic() < self.resting.get(key, 0):
                continue
            if light["color"] and self._filmed(key):
                if not held:
                    self._hold(light)
                filming.append(key)
                continue
            rule = self._rule(key)
            if rule and rule["source"] == "music" and light.get("live") and self._media():
                if not held:
                    self._hold(light)
                dancing[key] = True
                continue
            if key in self.busy and not self.busy[key].done():
                continue
            wish = self._wish(light, rule)
            if wish is None:
                # Between two tracks, a light that already follows keeps its color.
                if held and not (rule and rule["source"] != "value" and self._media()):
                    jobs[key] = self._give_back(key)
            elif not held or wish != held["wish"] and time.monotonic() - held["at"] >= self.pace.get(light["brand"], 1):
                jobs[key] = self._show(light, wish)
        self.dancing = dancing
        self._film(filming)
        if dancing and (not self.dancer or self.dancer.done()):
            self.dancer = asyncio.create_task(self._dance())
        elif not dancing and self.dancer:
            self.dancer.cancel()
            self.dancer = None
        if jobs:
            started = {key: asyncio.create_task(self._quietly(job)) for key, job in jobs.items()}
            self.busy.update(started)
            # A light that takes long to answer goes on alone, the others don't wait for it.
            for task in (await asyncio.wait(started.values(), timeout=1))[0]:
                if not task.cancelled():
                    task.result()
        return bool(jobs)

    async def _quietly(self, job):
        with contextlib.suppress(*self.bad):
            await job

    def _rest(self, key):
        """A light just turned off may still read as on for a moment: following must not light it again."""
        self.resting[key] = time.monotonic() + REST
        self.dancing.pop(key, None)
        self.filming.pop(key, None)

    def _hold(self, light):
        key = light["key"]
        snap = self._snapshot(light)
        self.lately.pop(key, None)
        if playing := self._halt(key):
            snap["playing"] = {k: playing[k] for k in ("effect", "speed")}
        self.held[key] = {"snap": snap, "wish": None, "at": 0.0, "level": light["state"]["level"] or 1}
        return self.held[key]

    async def _show(self, light, wish):
        held = self.held.get(light["key"]) or self._hold(light)
        first = held["wish"] is None
        held["at"] = time.monotonic()
        await self._paint(light, wish, fade=GLIDE)
        held["wish"] = wish
        if first and self._playing_flow(held["snap"]):
            await self._driver(light).halt(light)

    async def _give_back(self, key):
        held = self.held[key]
        snap, light = held["snap"], self.lights.get(key)
        if light and await self._restore(key, snap, level=await self._dimmed(light, held)):
            self.held.pop(key, None)
            self.lately[key] = (time.monotonic(), snap)
            if key in self.filming:
                self.filming[key]["sent"] = None

    async def _paint(self, light, colors, level=None, fade=0):
        # Soft: a light turned off elsewhere a moment ago must not be lit again.
        light, driver = {**light, "soft": True}, self._driver(light)
        if len(colors) > 1:
            await driver.paint(light, colors, level, fade)
        else:
            await driver.send({**light, "fade": fade}, color=list(colors[0]))

    # ---- The rhythm ----

    async def _dance(self):
        began, glow = time.monotonic(), 0.0
        async with self.host.audio.listen() as frames:
            while (sample := await frames.get()) is not None:
                energy, bass, attack = sample[3] / 100, sample[4] / 100, sample[7] / 100
                # It lights up at once and fades slowly: quick beats melt together instead of strobing.
                glow = max(0.45 * energy + 0.2 * bass + 0.55 * attack, glow * 0.8)
                palette = self.palette if len(self.palette) > 1 else DANCE
                shift = (time.monotonic() - began) * 0.12
                for key in list(self.dancing):
                    light, held = self.lights.get(key), self.held.get(key)
                    if not light or not held or not light.get("state") or key in self.alerts:
                        continue
                    colors = [effects.blend(palette, shift + p * (len(palette) - 1)) for p in light["places"]]
                    with contextlib.suppress(*self.bad):
                        await self._driver(light).paint(light, colors, held["level"], glow=0.3 + 0.7 * min(1, glow))

    # ---- Coming back ----

    def _snapshot(self, light):
        # Just given back, a light may still read as it was while following or flashing.
        since, snap = self.lately.get(light["key"], (0, None))
        if snap and time.monotonic() - since < REST:
            return snap
        state, playing = light["state"], self.playing.get(light["key"])
        return {**{k: state.get(k) for k in ("on", "level", "effect", "look", "kelvin", "kept", "shown")}, "told": dict(self.told.get(light["key"], {})),
                "playing": {k: playing.get(k) for k in ("effect", "speed", "flow")} if playing else None}

    @staticmethod
    def _playing_flow(snap):
        return bool((snap.get("playing") or {}).get("flow"))

    async def _restore(self, key, snap, full=False, level=None):
        """Puts a light back as `snap` found it, at `level` when given. `full` also puts back its brightness, and turns it off again."""
        light = self.lights.get(key)
        if not light or not light.get("state"):
            return False
        light = light if full else {**light, "soft": True}
        level = level or full and snap["level"]
        # What the light said it showed is already corrected.
        driver, level = self.drivers[light["brand"]], {"level": level} if level else {}
        self.told[key] = dict(snap.get("told") or {})
        if snap.get("playing"):
            if level:
                await driver.send(light, **level)
            await self._play(light, snap["playing"]["effect"], snap["playing"]["speed"])
        elif snap.get("kept") is not None:
            if not await driver.restore(light, snap["kept"]) and level:
                await driver.send(light, **level)
        elif snap.get("effect"):
            await driver.play(light, snap["effect"])
            if level:
                await driver.send(light, **level)
        elif snap.get("kelvin") and effects.whitens(light, snap["kelvin"]):
            await driver.send(light, kelvin=snap["kelvin"], **level)
        elif snap.get("look") and light["color"]:
            await driver.send(light, color=list(effects.parse(snap.get("shown") or snap["look"])), **level)
        elif level:
            await driver.send(light, **level)
        if full and not snap["on"]:
            self._halt(key)
            await driver.send(light, on=False)
        return True

    # ---- Alerts ----

    def _flash(self, light, color, times):
        key = light["key"]
        old = self.alerts.get(key)
        if old:
            old["task"].cancel()
        alert = self.alerts[key] = {"snap": old["snap"] if old else self._snapshot(light)}
        alert["task"] = asyncio.create_task(self._alert(light, alert, color, times))

    def _calm_down(self, key):
        """A new order ends the alert of a light. Returns what the light was before it."""
        self.lately.pop(key, None)
        if alert := self.alerts.pop(key, None):
            alert["task"].cancel()
            if key in self.held:
                self.held[key]["wish"] = None
            return alert["snap"]
        return None

    def _settled(self, light):
        """The light without its alert, which would otherwise pass for its own look."""
        snap = self._calm_down(light["key"])
        if snap:
            self.told[light["key"]] = dict(snap.get("told") or {})
        return {**light, "state": {**light["state"], **{k: snap[k] for k in ("on", "level", "effect", "look", "kelvin", "kept")}}} if snap else light

    async def _alert(self, light, alert, color, times):
        key, driver, snap = light["key"], self._driver(light), alert["snap"]
        own = hasattr(driver, "flash")
        beat = max(0.5, self.pace.get(light["brand"], 0) / 2)
        shade = {"color": list(color)} if light["color"] else {}
        try:
            with contextlib.suppress(*self.bad):
                if own:
                    await driver.flash(light, color, times)
                    await asyncio.sleep(times + 0.3)
                else:
                    for _ in range(times):
                        await driver.send(light, level=1, **shade)
                        await asyncio.sleep(beat)
                        await driver.send(light, level=0.05)
                        await asyncio.sleep(beat)
            for wait in (2, 5, 0):
                try:
                    if not own or snap.get("kept") is not None or self._playing_flow(snap):
                        await self._restore(key, snap, True)
                    elif not snap["on"]:
                        await driver.send(light, on=False)
                    if not snap["on"]:
                        self._rest(key)
                    break
                except self.bad:
                    await asyncio.sleep(wait)
        finally:
            if self.alerts.get(key) is alert:
                del self.alerts[key]
                self.lately[key] = (time.monotonic(), snap)
                if key in self.held:
                    self.held[key]["wish"] = None
                self.refresh()

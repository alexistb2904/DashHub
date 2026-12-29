import asyncio
import cmath
from collections import deque
from contextlib import aclosing, asynccontextmanager, suppress
from functools import partial
from itertools import accumulate
import math
from operator import add, itemgetter, mul, sub
import sys
import time

RATE = 16000
FRAME_TIME = 0.125
FRAMES = round(RATE * FRAME_TIME)
WIDE, NARROW = 40, 3
STEP = FRAMES // 5
STEPS = RATE / STEP

ALL, HEARD = "all", "output:default"
HOP = FRAMES // 4
SIZE = 1024
HALF = SIZE // 2
BANDS = 48
FLOOR = 90
SILENCE = 2 * (FLOOR - 72)

def _unit(value):
    return min(1.0, max(0.0, value))

def _pitch(samples):
    rate = RATE // 4
    size = 136
    first = len(samples) - size
    tail = samples[first:]
    energy = sum(map(mul, tail, tail))
    scores = [0.0] * 8
    for lag in range(8, 59):
        before = samples[first - lag:first - lag + size]
        scores.append(sum(map(mul, tail, before)) / math.sqrt(max(1e-12, energy * sum(map(mul, before, before)))))
    peak = max(scores)
    if peak < .82:
        return 0.0, 0.0, 0.0
    lag = next((i for i in range(9, 58) if scores[i] >= max(.82, peak * .91, scores[i - 1], scores[i + 1])), 0)
    if not lag:
        return 0.0, 0.0, 0.0
    a, b, c = scores[lag - 1:lag + 2]
    hz = rate / (lag + .5 * (a - c) / min(-1e-8, a - 2 * b + c))
    window = samples[-size:]

    def harmonic(n):
        w = 2 * math.pi * n * hz / rate
        angles = [i * w for i in range(size)]
        return sum(map(mul, window, map(math.sin, angles))) ** 2 + sum(map(mul, window, map(math.cos, angles))) ** 2

    fundamental, second, third = harmonic(1), harmonic(2), harmonic(3)
    if fundamental < energy * size * .065 or min(second, third) < fundamental * .022:
        return 0.0, 0.0, 0.0
    return hz, b, math.sqrt(fundamental + second + third) / size

def _bands(tail, samples):
    data = tail + samples
    sums = [0.0, *accumulate(data)]
    half = WIDE // 2
    low = [v / WIDE for v in map(sub, sums[WIDE:-1], sums)]
    smooth = [v / NARROW for v in map(sub, sums[half + 2:], sums[half - 1:len(samples) + half - 1])]
    return low, list(map(sub, smooth, low)), list(map(sub, data[half:], smooth)), data[-WIDE:]

def _power(samples):
    return [sum(map(mul, part, part)) for part in (samples[i:i + STEP] for i in range(0, len(samples), STEP))]

class Tempo:
    """Finds the beat in the last seconds of note attacks, with its period and the time since it last fell."""

    def __init__(self):
        self.attacks = deque(maxlen=round(8 * STEPS))
        self.before = None
        self.period = self.phase = self.strength = 0

    def feed(self, *bands):
        for levels in zip(*bands):
            levels = [math.log1p(3000 * v / STEP) for v in levels]
            self.attacks.append(sum(max(0, v - w) for v, w in zip(levels, self.before or levels)))
            self.before = levels
        self.phase += len(bands[0]) / STEPS

    def find(self):
        count = len(self.attacks)
        if count < 4 * STEPS:
            return
        mean = sum(self.attacks) / count
        wave = [v - mean for v in self.attacks]
        total = sum(map(mul, wave, wave))
        if total < 1e-6:
            self.strength = 0
            return
        match = [sum(map(mul, wave, wave[lag:])) / total * count / (count - lag) for lag in range(count // 2 + 1)]
        shortest, longest = round(.32 * STEPS), round(STEPS)

        def score(lag):
            found = match[lag] + .5 * max(match[2 * lag - 1:2 * lag + 2])
            return found * math.exp(-.7 * math.log2(lag / STEPS / .5) ** 2)

        lag = max(range(shortest, longest + 1), key=score)
        strength = _unit((match[lag] - .08) / .35)
        self.strength += (strength - self.strength) * .5
        for times in (2, 4):
            around = range(max(2, round(lag * times) - 2), min(len(match) - 2, round(lag * times) + 2) + 1)
            if len(around) < 3:
                break
            peak = max(around, key=match.__getitem__)
            a, b, c = match[peak - 1:peak + 2]
            bend = a - 2 * b + c
            lag = (peak + (max(-.5, min(.5, .5 * (a - c) / bend)) if bend < 0 else 0)) / times
        slots = range(round(lag))

        def fall(offset):
            found, at, weight = 0, count - 1 - offset, 1
            while at >= 1:
                i = round(at)
                found += weight * (wave[i] + .5 * wave[i - 1] + (.5 * wave[i + 1] if i + 1 < count else 0))
                at -= lag
                weight *= .9
            return found

        self.period, self.phase = lag / STEPS, (max(slots, key=fall) + .5) / STEPS

class Analyzer:
    def __init__(self):
        self.tails = [[0.0] * WIDE, [0.0] * WIDE]
        self.short = self.song = None
        self.previous = (0, 0, 0)
        self.tempo = Tempo()
        self.pitch = 0
        self.voice_level = None
        self.blocks = self.heard = self.silent = 0
        self.voice = self.tilt = 0
        self.recent = deque(maxlen=9)

    def measure(self, frames, stamp):
        left, right = zip(*frames)
        count = len(frames)
        low, band, high, self.tails[0] = _bands(self.tails[0], [(a + b) * .5 for a, b in zip(left, right)])
        lows, mids, highs = _power(low), _power(band), _power(high)
        voice_mid, voice_high, side = sum(mids), sum(highs), 0
        if left != right:
            low, wide, high, self.tails[1] = _bands(self.tails[1], [(a - b) * .5 for a, b in zip(left, right)])
            others = [_power(low), _power(wide), _power(high)]
            side = sum(map(sum, others))
            lows, mids, highs = ([a + b for a, b in zip(ours, more)] for ours, more in zip((lows, mids, highs), others))
        powers = [sum(lows), sum(mids), sum(highs)]
        db = max(-90, 10 * math.log10(max(1e-9, (sum(map(mul, left, left)) + sum(map(mul, right, right))) / 2 / count)))
        bands = [math.sqrt(v / max(1e-9, sum(powers))) for v in powers]
        if self.short is None:
            self.short = self.song = max(-58, db)
        reference = .65 * self.short + .35 * self.song
        energy = _unit(.5 + (db - reference) / 29) if db > -69 else 0
        swell = _unit(.5 + (self.short - self.song) / 19)
        rms = [math.sqrt(v / count) for v in powers]
        flux = sum(max(0, v - before) for v, before in zip(rms, self.previous))
        attack = _unit(flux / max(.035, sum(self.previous) * .85))
        self.previous = rms
        if db > -65:
            self.short += (db - self.short) * .07
            self.song += (db - self.song) * .005
        self.tempo.feed(lows, mids, highs)
        self.blocks += 1
        if self.blocks % 8 == 0:
            self.tempo.find()
        sums = [0.0, *accumulate(band)][::4]
        contour = [v * .25 for v in map(sub, sums[1:], sums)]
        hz, strength, harmonic = _pitch(contour) if db > -48 and voice_mid > side * 1.6 and bands[1] > .40 and len(contour) >= 194 else (0, 0, 0)
        delta = 12 * math.log2(hz / self.pitch) if hz and self.pitch else 0
        confidence = strength * .86 if hz and self.pitch and abs(delta) < 3.5 else 0
        self.pitch = hz
        expression = 0
        if confidence:
            level = 20 * math.log10(max(1e-6, harmonic))
            if self.voice_level is None:
                self.voice_level = level
            expression = _unit(.5 + (level - self.voice_level) / 24)
            self.voice_level += (level - self.voice_level) * .08
        whisper, shout = self._tone(db, voice_mid / count, voice_high / count, hz)
        self.silent = 0 if db > -60 else self.silent + 1
        beat = self.tempo.strength if self.tempo.period and self.silent < 16 else 0
        return [round(db), *(round(v * 100) for v in (energy, *bands, attack, beat, swell)),
                round(hz) if confidence else 0, round(confidence * 100), round(delta * 10) if confidence else 0, round(expression * 100),
                round(whisper * 100), round(shout * 100),
                round(self.tempo.period * 1000) if beat else 0, round(self.tempo.phase % self.tempo.period * 1000) if beat else 0]

    def _tone(self, db, mid, high, hz):
        """A whisper is breath: under the song's usual voice, hissing and without a note. A shout is over it, and as bright or brighter."""
        if db <= -60:
            return 0, 0
        voice = 10 * math.log10(max(1e-9, mid))
        tilt = 10 * math.log10(max(1e-9, high) / max(1e-9, mid))
        self.heard += 1
        rate = max(.006, 1 / self.heard)
        self.voice += (voice - self.voice) * rate
        self.tilt += (tilt - self.tilt) * rate
        self.recent.append((voice, tilt, bool(hz)))
        if self.heard < 24:
            return 0, 0
        # The median of a second: a drum hit or a breath between two words is not a change of voice.
        voices, tilts, notes = zip(*self.recent)
        middle = len(self.recent) // 2
        over, brighter = sorted(voices)[middle] - self.voice, sorted(tilts)[middle] - self.tilt
        sung = sum(notes) / len(notes)
        whisper = _unit((-over - 3) / 5) * _unit((brighter + 1) / 4) * (1 - .7 * sung)
        shout = _unit((over - 2) / 4) * _unit((brighter + 2.5) / 4)
        return whisper, shout

HANN = [.5 - .5 * math.cos(2 * math.pi * i / SIZE) for i in range(SIZE)]
TURNS = [[cmath.exp(-2j * math.pi * (i >> step << step) / SIZE) for i in range(HALF)] for step in range(SIZE.bit_length() - 1)]
IN_ORDER = itemgetter(*(int(f"{k:0{SIZE.bit_length() - 1}b}"[::-1], 2) for k in range(HALF)))

def _edges():
    edges = [2]
    for i in range(BANDS):
        rest = BANDS - i
        edges.append(max(edges[-1] + 1, round(edges[-1] * (HALF / edges[-1]) ** (1 / rest))))
    return edges

EDGES = _edges()

class Spectrum:
    """How loud each band is, from the bass to the treble, in half decibels over silence. The sound can't be rebuilt from it."""

    def __init__(self):
        self.samples = [0.0] * SIZE

    def measure(self, frames):
        self.samples = (self.samples + [(a + b) * .5 for a, b in frames])[-SIZE:]
        if not any(self.samples):
            return [0] * BANDS
        wave = list(map(mul, self.samples, HANN))
        for turns in TURNS:
            first, second = wave[:HALF], wave[HALF:]
            wave[::2] = map(add, first, second)
            wave[1::2] = map(mul, map(sub, first, second), turns)
        sizes = list(map(abs, IN_ORDER(wave)))
        return [round(2 * max(0, FLOOR + 20 * math.log10(max(1e-9, max(sizes[a:b]) * 4 / SIZE)))) for a, b in zip(EDGES, EDGES[1:])]

class AudioFeatures:
    """What the screens hear of this computer: `audio`, the measures behind the lyrics, and `spectrum`, about 30 times a second.
    `of` gives the same for all the outputs, one of them, an app or a microphone."""

    def __init__(self, track, capture=None):
        self.track = track
        self.capture = capture
        self.others = {}
        self.listeners = {"audio": set(), "spectrum": set()}
        self.lock = asyncio.Lock()
        self.task = None
        self.closed = False

    def of(self, source):
        # Only Windows tells the outputs apart from the default one here.
        if source == HEARD or source == ALL and sys.platform != "win32":
            return self
        if source not in self.others:
            from .audio_capture import frames

            self.others[source] = AudioFeatures(lambda: ("", False), partial(frames, source=source))
            self.others[source].closed = self.closed
        return self.others[source]

    @asynccontextmanager
    async def listen(self, kind="audio"):
        queue = asyncio.Queue(maxsize=1)
        async with self.lock:
            if self.closed:
                queue.put_nowait(None)
            else:
                self.listeners[kind].add(queue)
                if self.task is None:
                    self.task = asyncio.create_task(self._run())
        try:
            yield queue
        finally:
            async with self.lock:
                self.listeners[kind].discard(queue)
                if not any(self.listeners.values()):
                    await self._stop()

    def _send(self, kind, sample):
        for queue in self.listeners[kind]:
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(sample)

    async def _stop(self):
        if self.task:
            self.task.cancel()
            with suppress(asyncio.CancelledError):
                await self.task
            self.task = None

    async def close(self):
        async with self.lock:
            self.closed = True
            for kind in self.listeners:
                self._send(kind, None)
            await self._stop()
        for other in list(self.others.values()):
            await other.close()

    async def _run(self):
        from .audio_capture import frames

        key, meter, last_sent = "", None, 0
        while True:
            # The lyrics alone only need the sound eight times a second, and only while a song plays.
            fine = bool(self.listeners["spectrum"])
            if not fine and not self.track()[1]:
                await asyncio.sleep(.25)
                continue
            spectrum, loud, held = Spectrum(), True, []
            try:
                async with aclosing((self.capture or frames)(HOP if fine else FRAMES)) as source:
                    async for block in source:
                        playing_key, playing = self.track()
                        if fine != bool(self.listeners["spectrum"]) or not (fine or playing):
                            break
                        if fine:
                            bands = spectrum.measure(block)
                            # Nothing is sent during a silence, so the screens stop drawing.
                            quiet = max(bands) <= SILENCE
                            if loud or not quiet:
                                self._send("spectrum", bands)
                            loud = not quiet
                        if not playing or not self.listeners["audio"]:
                            meter, held = None, []
                            continue
                        held += block
                        if len(held) < FRAMES:
                            continue
                        block, held = held, []
                        if key != playing_key or meter is None:
                            key, meter = playing_key, Analyzer()
                        stamp = time.time()
                        values = await asyncio.to_thread(meter.measure, block, stamp)
                        tick = time.monotonic()
                        if tick - last_sent >= .10 and self.track() == (key, True):
                            self._send("audio", [key, round(stamp, 3), *values])
                            last_sent = tick
            except LookupError:
                await asyncio.sleep(3)
            except Exception:
                self._send("spectrum", [sys.platform])
                await asyncio.sleep(4)
            else:
                await asyncio.sleep(.05 if fine else .25)

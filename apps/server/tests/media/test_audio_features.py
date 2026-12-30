import asyncio
import json
import math
from pathlib import Path
import random
import sys
from types import SimpleNamespace

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from contextlib import suppress
from unittest import mock

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.extensions.host import Host
from dashhub.media import audio_capture
from dashhub.media.audio import AudioFeatures, Analyzer, BANDS, FRAMES, HOP, RATE, SILENCE, Spectrum
from dashhub.routes.events import ScreenQueue, _named_sources, audio_events


def signal(frequency, gain=0.3, stereo=1):
    wave = [gain * math.sin(2 * math.pi * frequency * i / RATE) for i in range(FRAMES)]
    return [(v, v * stereo) for v in wave]


quiet = [(0.0, 0.0)] * FRAMES
low = Analyzer().measure(signal(80), 0)
mid = Analyzer().measure(signal(680), 0)
high = Analyzer().measure(signal(5600), 0)
assert low[2] > low[3] > low[4]
assert mid[3] > mid[2] and mid[3] > mid[4]
assert high[4] > high[2] and high[4] > high[3]
assert Analyzer().measure(quiet, 0)[0] <= -80
assert Analyzer().measure(signal(220), 0)[9] == 0
assert Analyzer().measure(signal(220, stereo=-1), 0)[9] == 0

harmonics = [.28, .17, .12, .08]
wave = [sum(a * math.sin(2 * math.pi * 220 * h * i / RATE) for h, a in enumerate(harmonics, 1)) for i in range(FRAMES)]
voice = [(v, v) for v in wave]
meter = Analyzer()
for i in range(6):
    measured = meter.measure(voice, i / 8)
assert 205 < measured[8] < 235 and measured[9] >= 60, measured
assert meter.measure([(v * 1.5, v * 1.5) for v in wave], .75)[11] > measured[11]
assert meter.measure(quiet, 1)[9] == 0
assert meter.measure(signal(80), 1.125)[5] > 45

clicks = [math.exp(-(i % (RATE // 2)) / 400) * math.sin(i * .5) * .5 for i in range(RATE * 10)]
meter = Analyzer()
for i in range(0, len(clicks), FRAMES):
    measured = meter.measure([(v, v) for v in clicks[i:i + FRAMES]], i / RATE)
assert abs(measured[14] - 500) < 8 and measured[6] > 60, measured
since = (len(clicks) % (RATE // 2)) / RATE * 1000
assert min((measured[15] - since) % 500, (since - measured[15]) % 500) < 45, measured

noise = random.Random(3)
def sung(gain, breath):
    return [(v, v) for v in (gain * w + noise.gauss(0, breath) for w in wave)]
meter = Analyzer()
for i in range(48):
    measured = meter.measure(sung(.5, .004), i / 8)
assert measured[12] < 20 and measured[13] < 20, measured
for i in range(12):
    measured = meter.measure(sung(0, .02), 6 + i / 8)
assert measured[12] > 60 and measured[13] < 20, measured
for i in range(12):
    measured = meter.measure(sung(1.3, .03), 8 + i / 8)
assert measured[13] > 60 and measured[12] < 20, measured
assert meter.measure(quiet, 10)[12:14] == [0, 0]


def bands(frequency, gain=.3):
    meter, wave = Spectrum(), signal(frequency, gain)
    for i in range(0, FRAMES, HOP):
        found = meter.measure(wave[i:i + HOP])
    return found


loudest = [max(range(BANDS), key=bands(f).__getitem__) for f in (60, 220, 1000, 3500, 7000)]
assert loudest == sorted(set(loudest)) and loudest[0] < 4 and loudest[-1] > 44, loudest
assert abs(max(bands(1000, .4)) - max(bands(1000, .2)) - 12) <= 1, "half as loud is 6 dB less"
assert Spectrum().measure(quiet[:HOP]) == [0] * BANDS


async def check_service():
    starts = stops = 0
    sizes = []

    async def capture(size):
        nonlocal starts, stops
        starts += 1
        sizes.append(size)
        try:
            while True:
                await asyncio.sleep(.01)
                yield voice[:size]
        finally:
            stops += 1

    features = AudioFeatures(lambda: ("Song|Artist", True), capture)
    async with features.listen() as first, features.listen() as second:
        assert await asyncio.wait_for(first.get(), 2) == await asyncio.wait_for(second.get(), 2)
        assert starts == 1
        assert features.task and not features.task.done()
    assert stops == 1 and features.task is None

    page, other = ScreenQueue(), ScreenQueue()
    page.tab, other.tab = "page", "other"
    page.ip = other.ip = "127.0.0.1"
    app = web.Application()
    deck = {"pages": [{"widgets": [{"type": "visualizer.sound", "sources": [{"value": "output:default"}, {"value": "input:default", "on": False}, {"value": "Spotify"}]}]}]}
    app["host"] = SimpleNamespace(audio=features, clients={page, other}, deck=deck, running={"visualizer"})
    app.router.add_post("/api/audio", audio_events)
    async with TestClient(TestServer(app)) as client:
        assert (await client.post("/api/audio", json={"tab": "page", "on": True})).status == 200
        kind, sample = await asyncio.wait_for(page.get(), 2)
        assert kind == "audio" and sample[0] == "Song|Artist"
        assert len(sample) == 18 and all(isinstance(value, (int, float)) for value in sample[1:])
        await asyncio.sleep(.35)
        assert page.qsize() == 1, "a page that stopped reading keeps only the last measure"
        for n in range(50):
            page.put_nowait(("state", {"n": n}))
            page.put_nowait(("audio", [n]))
        assert page.qsize() <= 2, "the sound keeps the readings of a stalled page in one message"
        assert other.empty(), "only the page that asked hears the sound"
        await client.post("/api/audio", json={"tab": "page", "on": False})
        await asyncio.sleep(.05)
        assert not any(features.listeners.values())
        assert starts == stops == 2 and sizes == [FRAMES, FRAMES]

        async def heard(kind):
            while (item := await asyncio.wait_for(page.get(), 3))[0] != kind:
                pass
            return item[1]

        await client.post("/api/audio", json={"tab": "page", "on": True})
        await heard("audio")
        await client.post("/api/audio", json={"tab": "page", "on": True, "spectrum": ["output:default", "input:default", 3]})
        source, *found = await heard("spectrum")
        assert source == "output:default" and len(found) == BANDS and max(found) > SILENCE
        assert (await heard("audio"))[0] == "Song|Artist", "the lyrics still get their measures beside a visualizer"
        assert set(page.hearing) == {"", "output:default"}, "a screen can't listen to a microphone that is turned off"
        assert list(_named_sources(app["host"])) == ["output:default", "app:Spotify"]
        app["host"].running = set()
        assert not list(_named_sources(app["host"])), "a visualizer that is off names nothing to hear"
        app["host"].running = {"visualizer"}
        assert sizes[2:] == [FRAMES, HOP] and starts - stops == 1, "one capture serves both"
        page.keep({""})
        assert set(page.hearing) == {""}, "a source taken off the pages is no longer sent"
        await client.post("/api/audio", json={"tab": "page", "on": True, "spectrum": ["output:default"]})
        await heard("spectrum")
        await client.post("/api/audio", json={"tab": "page", "on": False})
        await asyncio.sleep(.05)
        assert not any(features.listeners.values()) and starts == stops


async def check_spectrum():
    sound = signal(440)[:HOP]
    playing = [sound] * 5 + [quiet[:HOP]] * 40

    async def capture(size):
        for block in playing:
            await asyncio.sleep(.002)
            yield block
        await asyncio.Event().wait()

    features, sent = AudioFeatures(lambda: ("", False), capture), []
    features._send = lambda kind, sample: sent.append(sample)
    async with features.listen("spectrum"):
        await asyncio.sleep(1.5)
    assert 5 <= len(sent) <= 9 and max(sent[-1]) <= SILENCE, f"a silence is said once, then nothing is sent: {len(sent)}"

    async def broken(size):
        raise OSError("no sound here")
        yield

    async with AudioFeatures(lambda: ("", False), broken).listen("spectrum") as queue:
        assert await asyncio.wait_for(queue.get(), 2) == [sys.platform], "a screen is told that nothing can be heard"


async def check_pulse():
    class Recorder:
        def __init__(self, ends):
            self.stdout = asyncio.StreamReader()
            if ends:
                self.stdout.feed_eof()

        def kill(self):
            pass

        async def wait(self):
            pass

    async def sessions():
        return {"spotify": {"indexes": [7]}}

    async def error_of(kind, ends):
        async def start(*args, **kwargs):
            return Recorder(ends)

        with mock.patch.object(asyncio, "create_subprocess_exec", start), mock.patch("dashhub.platform.pc.controls._linux_sessions", sessions):
            try:
                await anext(audio_capture._pulse(HOP, kind, "spotify" if kind == "app" else "default"))
            except Exception as error:
                return type(error)

    kinds = [await error_of("app", True), await error_of("output", True)]
    assert kinds == [LookupError, asyncio.IncompleteReadError], "an app that closes is waited for, a recorder that dies is reported"
    assert await error_of("output", False) is LookupError, "a paused output is waited for"


async def check_poll_shutdown():
    kick = asyncio.Event()
    host = SimpleNamespace(kicks={"system": kick}, clients=set(), watched=lambda: False, usage=SimpleNamespace(needs=lambda plugin: True, waits=lambda plugin: False, kept=()))
    task = asyncio.create_task(Host._poll(host, SimpleNamespace(id="system", always=False, interval=60)))
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    kick.set()
    asyncio.get_running_loop().call_soon(task.cancel)
    try:
        await asyncio.wait({task}, timeout=.2)
        assert task.cancelled(), "the poller swallowed shutdown during a simultaneous kick"
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task

    started = asyncio.Event()

    async def poll():
        started.set()
        with suppress(asyncio.CancelledError):
            await asyncio.Event().wait()

    task = asyncio.create_task(Host._poll(host, SimpleNamespace(id="system", always=True, interval=60, poll=poll)))
    await started.wait()
    task.cancel()
    try:
        await asyncio.wait({task}, timeout=.2)
        assert task.done(), "a native poll caught cancellation and the Core kept polling"
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


asyncio.run(check_service())
asyncio.run(check_spectrum())
asyncio.run(check_pulse())
asyncio.run(check_poll_shutdown())
print("ok")

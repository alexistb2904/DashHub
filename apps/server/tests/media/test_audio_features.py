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

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.extensions.host import Host
from dashhub.media.audio import AudioFeatures, Analyzer, RATE, FRAMES
from dashhub.routes.events import ScreenQueue, audio_events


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


async def check_service():
    starts = stops = 0

    async def capture():
        nonlocal starts, stops
        starts += 1
        try:
            while True:
                await asyncio.sleep(.01)
                yield voice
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
    app["host"] = SimpleNamespace(audio=features, clients={page, other})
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
        assert not features.listeners
    assert starts == stops == 2


async def check_poll_shutdown():
    kick = asyncio.Event()
    host = SimpleNamespace(kicks={"system": kick}, clients=set(), watched=lambda: False, usage=SimpleNamespace(needs=lambda plugin: True, waits=lambda plugin: False))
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
asyncio.run(check_poll_shutdown())
print("ok")

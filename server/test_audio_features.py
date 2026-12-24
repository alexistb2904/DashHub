import asyncio
import json
import math
from pathlib import Path
import sys
from types import SimpleNamespace

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from contextlib import suppress

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dashhub.audio import AudioFeatures, Analyzer, RATE, FRAMES
from dashhub.host import Host
from dashhub.web import audio_events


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

    app = web.Application()
    app["host"] = SimpleNamespace(audio=features)
    app["settings"] = {}
    app.router.add_get("/api/audio", audio_events)
    async with TestClient(TestServer(app)) as client:
        assert (await client.get("/api/audio")).status == 406
        headers = {"Accept": "text/event-stream"}
        assert (await client.get("/api/audio", headers={**headers, "Sec-Fetch-Site": "cross-site"})).status == 406
        async with client.get("/api/audio", headers=headers) as response:
            assert response.headers["Content-Type"] == "text/event-stream"
            assert await asyncio.wait_for(response.content.readline(), 2) == b"event: audio\n"
            sample = json.loads((await response.content.readline())[6:])
            assert sample[0] == "Song|Artist"
            assert len(sample) == 14 and all(isinstance(value, (int, float)) for value in sample[1:])
            await features.close()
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

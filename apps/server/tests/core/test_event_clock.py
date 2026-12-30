import asyncio
import sys
from contextlib import suppress
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.routes import events as stream


async def _check_clock_under_continuous_updates():
    app = web.Application()
    host = SimpleNamespace(clients=set(), kick=lambda: None, state={}, deck={}, mirror=None, me=None, deck_for=lambda device: {},
                          visible=lambda data, role, commands=True: data,
                          notice=lambda item, commands=True: item, usage=SimpleNamespace(scans=False))
    app.update(host=host, settings={"port": 4000, "casts": []}, viewers={}, shown={})

    async def events(request):
        request["role"] = request["see"] = "admin"
        request["commands"] = True
        return await stream.events(request)

    app.router.add_get("/api/events", events)

    async def publish():
        while True:
            for queue in host.clients:
                queue.put_nowait(("state", {"test": 1}))
            await asyncio.sleep(0.01)

    with patch.object(stream, "CLOCK_SYNC_INTERVAL", 0.05):
        async with TestClient(TestServer(app)) as client:
            response = await client.get("/api/events")
            traffic = asyncio.create_task(publish())
            clocks, states = 0, 0
            try:
                async with asyncio.timeout(1):
                    while clocks < 3:
                        line = await response.content.readline()
                        assert line, "event stream closed"
                        clocks += line == b"event: time\n"
                        states += line == b"event: state\n"
                assert states > 3
            except TimeoutError as error:
                raise AssertionError(f"Received only {clocks} clock events during {states} state updates") from error
            finally:
                traffic.cancel()
                with suppress(asyncio.CancelledError):
                    await traffic


def test_clock_under_continuous_updates():
    asyncio.run(_check_clock_under_continuous_updates())


async def _check_burst_is_one_message():
    app = web.Application()
    host = SimpleNamespace(clients=set(), kick=lambda: None, state={}, deck={}, mirror=None, me=None, deck_for=lambda device: {},
                          visible=lambda data, role, commands=True: data,
                          notice=lambda item, commands=True: item, usage=SimpleNamespace(scans=False))
    app.update(host=host, settings={"port": 4000, "casts": []}, viewers={}, shown={})

    async def events(request):
        request["role"] = request["see"] = "admin"
        request["commands"] = True
        return await stream.events(request)

    app.router.add_get("/api/events", events)
    async with TestClient(TestServer(app)) as client:
        response = await client.get("/api/events")
        while not host.clients:
            await asyncio.sleep(0.01)
        for item in (("state", {"a": 1}), ("state", {"b": 2}), ("notify", {"id": 1}), ("state", {"a": None})):
            for queue in host.clients:
                queue.put_nowait(item)
        got = []
        async with asyncio.timeout(2):
            while len(got) < 4:
                line = (await response.content.readline()).decode().strip()
                if line.startswith("event: ") and line[7:] in ("state", "notify"):
                    got.append((line[7:], (await response.content.readline()).decode().strip()[6:]))
        # The snapshot sent on connect, then the burst: its two state events arrive as one, in order around the notification.
        assert got == [("state", "{}"), ("state", '{"a": 1, "b": 2}'), ("notify", '{"id": 1}'), ("state", '{"a": null}')], got


def test_burst_is_one_message():
    asyncio.run(_check_burst_is_one_message())


def test_a_long_list_sends_only_what_moved():
    known, one, two = {}, {"id": "a", "log": ["x"]}, {"id": "b"}
    assert stream._only_changed({"agents": {"n": 1, "sessions": [one, two]}, "b": 1}, known) == {
        "agents": {"n": 1, "sessions": [one, two]}, "b": 1, "~": [["agents", "sessions"]]}
    # Completed in place: the same object, and still news.
    one["log"].append("y")
    assert stream._only_changed({"agents": {"n": 2, "sessions": [two, one]}}, known)["agents"] == {"n": 2, "sessions": [1, one]}
    assert stream._only_changed({"agents": {"n": 2, "sessions": [two]}}, known)["agents"]["sessions"] == [0]
    assert stream._only_changed({"b": 2}, known) == {"b": 2}
    assert stream._only_changed({"agents": None}, known) == {"agents": None}
    assert stream._only_changed({"agents": {"sessions": [two]}}, known)["agents"]["sessions"] == [two]


def test_screens_given_the_same_list_get_what_equal_lists_give():
    def sent(copy):
        screens, out = ({}, {}), []
        for ids in ("ab", "ba", "bc"):
            items = [{"id": i} for i in ids]
            out += [stream._only_changed({"agents": {"sessions": copy(items)}}, known) for known in screens]
        return out

    assert sent(lambda items: items) == sent(list)
    stream._only_changed({"agents": None}, {})
    assert not stream._marked, "the last list is let go when the extension stops"


if __name__ == "__main__":
    test_a_long_list_sends_only_what_moved()
    test_screens_given_the_same_list_get_what_equal_lists_give()
    test_clock_under_continuous_updates()
    test_burst_is_one_message()
    print("Event clock: ok")

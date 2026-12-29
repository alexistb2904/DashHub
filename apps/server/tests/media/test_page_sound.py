"""The sound of a Custom HTML page: the owner's choice of output decides, whatever the page or the request says."""
import asyncio
import io
import os
import sys
import tempfile
import wave
from pathlib import Path

os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.builtin.sound import Sound
from dashhub.dashboard import deck
from dashhub.extensions.host import Host
from dashhub.media import player
from dashhub.routes.editor import builtin_sound
from dashhub.routes.screen import page_sound

played, stopped = [], []


async def fake_play(path, device, volume, loop=False):
    done = asyncio.get_running_loop().create_future()
    with wave.open(str(path)) as w:
        played.append((w.getframerate(), w.getnframes(), volume, loop, path))

    def stop():
        stopped.append(path)
        done.done() or done.set_result(True)

    return stop, done


player.play = fake_play


def urls(queue):
    return [data for _, data in (queue.get_nowait() for _ in range(queue.qsize())) if data.get("url")]


async def main():
    host = Host({"clients": [], "casts": [], "hub_url": "http://192.168.1.10:4000/"})
    page = lambda wid, **more: {"id": wid, "type": "html", "x": 0, "y": 0, "w": 2, "h": 2, "html": "x", **more}
    host.deck = deck.clean({**deck.empty(), "pages": [{"id": "p", "name": "P", "widgets": [
        page("pc", soundWhere="pc"), page("all", x=2, soundWhere="screens"), page("one", x=4, soundWhere="screen:192.168.1.20"), page("new", x=6, soundWhere="pc", review=True),
        {"id": "text", "type": "text", "x": 8, "y": 0, "w": 2, "h": 2}]}]})
    host._add(Sound, None)
    sound = host.plugins["sound"]
    await sound.start()
    near, far = asyncio.Queue(), asyncio.Queue()
    near.ip, far.ip = "192.168.1.20", "192.168.1.30"
    host.clients |= {near, far}
    app = web.Application()
    app["host"], app["settings"] = host, host.settings
    app.add_routes([web.post("/api/sound/{wid}", page_sound), web.get("/sounds/{name}.wav", builtin_sound)])
    pcm = b"\x01\x02" * 4410
    async with TestClient(TestServer(app)) as http:
        ask = lambda wid, body=pcm, query="rate=44100&volume=0.5&loop=1": http.post(f"/api/sound/{wid}?{query}", data=body)

        assert (await ask("pc")).status == 200
        assert played[0][:4] == (44100, 4410, 0.5, True) and not urls(near) and not urls(far), "a sound for the PC never reaches a screen"
        assert (await ask("pc", query="rate=8000&volume=1")).status == 200
        assert stopped == [played[0][4]] and played[1][3] is False, "a new sound takes the place of the widget's last one"
        assert (await ask("pc", b"")).status == 200 and len(stopped) == 2 and not sound.pages
        await asyncio.sleep(0.05)
        assert not any(p[4].exists() for p in played), "the file on the disk goes with the sound"

        assert (await ask("one")).status == 200
        [data] = urls(near)
        assert data["channel"] == "one" and data["loop"] is True and data["volume"] == 0.5 and not urls(far)
        got = await http.get(data["url"])
        with wave.open(io.BytesIO(await got.read())) as w:
            assert got.status == 200 and w.readframes(9999) == pcm
        assert (await ask("one", b"")).status == 200 and near.get_nowait() == ("sound", {"channel": "one", "stop": True})
        assert (await http.get(data["url"])).status == 404
        assert (await http.get("/sounds/chime.wav")).status == 200

        for wid, more, status in (("text", {}, 403), ("new", {}, 403), ("gone", {}, 404), ("all", {"query": "rate=1&volume=1"}, 400), ("all", {"query": "rate=44100&volume=9"}, 400),
                                  ("all", {"query": "rate=44100&volume=nan"}, 400), ("all", {"query": ""}, 400), ("all", {"body": b"\x01"}, 400)):
            assert (await ask(wid, **more)).status == status, (wid, more)
    host.clients.clear()


asyncio.run(main())
print("test_page_sound: ok")

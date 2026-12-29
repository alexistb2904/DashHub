import asyncio
import os
import sys
import tempfile
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, str(SERVER))

from dashhub.api import Plugin  # noqa: E402
from dashhub.dashboard import deck  # noqa: E402
from dashhub.extensions.host import Host as RealHost  # noqa: E402

real = RealHost({"disabled": ["weather"], "opted": []})
real.discover()


async def sounds():
    import io
    import wave

    from dashhub.builtin.sound import SOUNDS, wav

    for name in SOUNDS:
        with wave.open(io.BytesIO(wav(name))) as w:
            assert w.getframerate() == 32000 and 0.2 * 32000 < w.getnframes() < 4 * 32000, name
    real.settings["hub_url"] = "http://192.168.1.10:4000/"
    hub, other = asyncio.Queue(), asyncio.Queue()
    hub.ip, other.ip = "192.168.1.20", "192.168.1.30"
    real.clients |= {hub, other}
    played = []

    class Speakers(Plugin):
        id = "speakers"

        def speakers(self):
            return [{"value": "mini", "label": "Kitchen"}]

        async def play_sound(self, speaker, url):
            played.append((speaker, url))

    real._add(Speakers, None)
    was = real.settings.get("casts"), real.settings.get("clients")
    real.settings.update(casts=[{"ip": "192.168.1.40", "name": "Nest Hub"}], clients=[])
    assert real.screen_addresses() == {"192.168.1.20", "192.168.1.30", "192.168.1.40"}
    assert [(c["value"], c["label"]) for c in real.speaker_choices(real.screen_addresses())] == [
        ("screens", "Every screen"), ("screen:192.168.1.20", "192.168.1.20"), ("screen:192.168.1.30", "192.168.1.30"),
        ("screen:192.168.1.40", "192.168.1.40 (Nest Hub)"), ("speakers:mini", "Kitchen")]
    real.settings.update(casts=was[0] or [], clients=was[1] or [])
    play = real.plugins["sound"].play
    await play("screens", "ding")
    assert hub.get_nowait() == other.get_nowait() == ("sound", {"url": "/sounds/ding.wav"})
    await play("screen:192.168.1.20", "url", " https://x.test/a.mp3 ")
    assert hub.get_nowait() == ("sound", {"url": "https://x.test/a.mp3"}) and other.empty()
    await play("speakers:mini", "beep")
    assert played == [("mini", "http://192.168.1.10:4000/sounds/beep.wav")]
    for bad in (("screens", "url", "file:///etc/passwd"), ("screens", "nope"), ("gone:x", "ding"), ("speakers:", "ding")):
        try:
            await play(*bad)
            raise AssertionError(f"accepted {bad}")
        except ValueError:
            pass
    meta, fn = real.plugins["sound"].declared("action")["play"]
    real.actions["sound.play"] = (meta, fn)
    real.deck = deck.clean({**real.deck, "sounds": {"notify": "pop", "attention": "question", "done": "none", "where": "screen:192.168.1.30",
                                                   "bogus": "x", "error": 3}})
    assert real.deck["sounds"] == {"notify": "pop", "attention": "question", "done": "none", "where": "screen:192.168.1.30"}
    for kind, heard in ((None, "pop"), ("attention", "question"), ("error", "pop"), ("where", "pop"), ("done", None)):
        real.notify("Test", "hello", kind=kind)
        await asyncio.gather(*real.chimes)
        got = [q for q in (other.get_nowait() for _ in range(other.qsize())) if q[0] == "sound"]
        assert got == ([("sound", {"url": f"/sounds/{heard}.wav"})] if heard else []), (kind, got)
        assert not any(e == "sound" for e, _ in (hub.get_nowait() for _ in range(hub.qsize())))
    real.clients -= {hub, other}
    del real.plugins["speakers"]


asyncio.run(sounds())

print("sounds: ok")

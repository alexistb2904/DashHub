import asyncio
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
spec = importlib.util.spec_from_file_location("soundboard_plugin", HERE / "plugin.py")
soundboard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(soundboard)

started = []


async def fake_play(path, device, volume):
    done = asyncio.get_running_loop().create_future()
    entry = {"file": path.name, "device": device, "volume": volume, "done": done, "stopped": 0}
    started.append(entry)

    def stop():
        entry["stopped"] += 1
        done.done() or done.set_result(True)

    return stop, done


soundboard.play = fake_play


class Computer:
    async def audio_devices(self, kind=None):
        return [{"value": "cable", "label": "Virtual cable"}]

    async def audio_defaults(self):
        return {"pc": ("speakers", "Headset"), "mic": ("cable", "Virtual cable")}


class Cast(soundboard.Plugin):
    id = "googlehome"

    def __init__(self):
        super().__init__(None, None)
        self.played = []

    def speakers(self):
        return [{"value": "kitchen", "label": "Kitchen"}]

    async def play_sound(self, speaker, url):
        self.played.append((speaker, url))


class Host:
    def __init__(self):
        self.state, self.data, self.plugins, self.notes = {}, Path(os.environ["DASHHUB_DATA"]), {"windows": Computer(), "googlehome": Cast()}, []
        self.published, self.settings = [], {"hub_url": "http://192.168.1.10:4000/"}

    def enabled(self, plugin):
        return True

    def screen_addresses(self):
        return {"192.168.1.130"}

    def speaker_choices(self, addresses):
        return [{"value": "screens", "label": "Every screen"}, *({"value": f"screen:{ip}", "label": ip} for ip in sorted(addresses)),
                {"value": "googlehome:kitchen", "label": "Kitchen", "group": "Google Home"}]

    def publish(self, event, data, ips=None):
        self.published.append((event, data, ips))

    def set_state(self, key, value):
        self.state[key] = value

    def notify(self, app, title, *_, **__):
        self.notes.append(title)


async def refused(call):
    try:
        await call
    except ValueError:
        return True
    return False


async def main():
    host = Host()
    plugin = soundboard.Soundboard(host, HERE)
    folder = Path(tempfile.mkdtemp())
    plugin.config = {"device": "cable", "monitor": "headset", "folder": str(folder)}
    for name in ("horn.mp3", "Clap.wav", "notes.txt"):
        (folder / name).write_bytes(b"x")
    await plugin.start()
    state = lambda: host.state["soundboard"]

    class Req:
        query = {"first": "pc"}

    assert [s["value"] for s in __import__("json").loads((await plugin._sounds(Req)).text)] == ["Clap.wav", "horn.mp3"]
    outputs = __import__("json").loads((await plugin._outputs(Req)).text)
    assert outputs[0] == {"value": "pc", "label": "The PC's sound output (Headset)"}
    assert outputs[1] == {"value": "none", "label": "Nowhere else"} and outputs[2]["value"] == "cable"
    Req.query = {"first": "mic"}
    outputs = __import__("json").loads((await plugin._outputs(Req)).text)
    assert outputs[0] == {"value": "mic", "label": "The PC's default microphone (Virtual cable)"}
    Req.query = {"first": "same"}
    outputs = __import__("json").loads((await plugin._outputs(Req)).text)
    assert outputs[0]["value"] == "" and [o["value"] for o in outputs[-3:]] == ["screens", "screen:192.168.1.130", "googlehome:kitchen"]
    assert not any(o["value"].startswith("screen") for o in __import__("json").loads((await plugin._outputs(type("R", (), {"query": {"first": "mic"}}))).text))

    await plugin.poll()
    assert host.state["soundboard_files"] == [{"name": "Clap.wav", "label": "Clap"}, {"name": "horn.mp3", "label": "horn"}]

    await plugin.play("horn.mp3", 50, device="screen:192.168.1.130")
    assert host.published == [("sound", {"url": "/p/soundboard/file?name=horn.mp3", "channel": "soundboard", "volume": 0.5}, ["192.168.1.130"])]
    assert [(s["device"]) for s in started] == ["headset"]
    await plugin.play("horn.mp3", 50, device="screen:192.168.1.130")
    assert host.published[-1] == ("sound", {"channel": "soundboard", "stop": True}, None) and started[0]["stopped"] == 1
    started.clear()
    host.published.clear()
    await plugin.play("Clap.wav", device="googlehome:kitchen")
    assert host.plugins["googlehome"].played == [("kitchen", "http://192.168.1.10:4000/p/soundboard/file?name=Clap.wav")]
    outside = Path(tempfile.mkdtemp()) / "far.wav"
    outside.write_bytes(b"x")
    assert await refused(plugin.play(str(outside), device="screens"))
    for entry in started:
        entry["done"].set_result(True)
    await asyncio.sleep(0)
    started.clear()
    await plugin.stop_all()
    assert host.published[-1] == ("sound", {"channel": "soundboard", "stop": True}, None)
    host.published.clear()

    await plugin.play("horn.mp3", 50)
    assert [(s["device"], s["volume"]) for s in started] == [("cable", 0.5), ("headset", 0.5)]
    assert state() == {"busy": True, "playing": {"horn.mp3": True}}
    for entry in started:
        entry["done"].set_result(True)
    await asyncio.sleep(0.01)
    assert state() == {"busy": False, "playing": {}} and [s["stopped"] for s in started] == [1, 1]

    started.clear()
    await plugin.play("horn.mp3", device="speakers")
    assert [s["device"] for s in started] == ["speakers", "headset"]
    await plugin.play("horn.mp3")
    await asyncio.sleep(0.01)
    assert len(started) == 2 and all(s["stopped"] == 1 for s in started) and not state()["busy"]

    started.clear()
    plugin.config.update(device="mic", monitor="pc")
    await plugin.play("horn.mp3")
    assert [s["device"] for s in started] == ["cable", ""]
    await plugin.stop_all()
    started.clear()
    plugin.config.update(device="", monitor="none")
    await plugin.play("horn.mp3")
    assert [s["device"] for s in started] == [""]
    await plugin.stop_all()
    plugin.config.update(device="cable", monitor="")
    started.clear()
    await plugin.play("horn.mp3", again="restart")
    await plugin.play("horn.mp3", again="restart")
    assert len(started) == 2 and started[0]["stopped"] == 1 and started[1]["stopped"] == 0
    await plugin.play("horn.mp3", again="overlap")
    await plugin.play(str(folder / "Clap.wav"))
    assert len(started) == 4 and state()["playing"] == {"horn.mp3": True, str(folder / "Clap.wav"): True}
    await plugin.stop_all()
    await asyncio.sleep(0.01)
    assert not plugin.playing and not state()["busy"] and [s["stopped"] for s in started] == [1, 1, 1, 1]

    started.clear()
    plugin.config["monitor"] = "headset"
    await plugin.play("Clap.wav")
    for entry in started:
        entry["done"].set_result(False)
    await asyncio.sleep(0.01)
    assert host.notes == ["The soundboard can't play Clap.wav."] and not state()["busy"]

    started.clear()
    real, soundboard.play = soundboard.play, None

    async def second_output_missing(path, device, volume):
        if device == "headset":
            raise FileNotFoundError(device)
        return await real(path, device, volume)

    soundboard.play = second_output_missing
    try:
        await plugin.play("horn.mp3")
        raise AssertionError("a missing output must fail the action")
    except FileNotFoundError:
        assert state()["playing"] == {"horn.mp3": True}
    await plugin.stop_all()
    assert started[0]["stopped"] == 1 and not state()["busy"]
    plugin.config["device"] = "headset"
    try:
        await plugin.play("horn.mp3")
    except FileNotFoundError:
        assert not plugin.playing and not state()["busy"]

    plugin.config["folder"] = str(folder := Path(tempfile.mkdtemp()))
    (folder / "a.mp3").write_bytes(b"x")
    (folder / "b.wav").write_bytes(b"x")

    class Req:
        remote = "127.0.0.1"
        query = {}

        def __init__(self, body=None, remote="127.0.0.1"):
            self.body, self.remote = body, remote

        async def json(self):
            return self.body

    call = lambda handler, body=None, **kw: handler(Req(body, **kw))
    body = lambda res: __import__("json").loads(res.text)
    assert [s["name"] for s in body(await call(plugin._library))] == ["a.mp3", "b.wav"]
    (folder / "c.mp3").write_bytes(b"x")
    assert body(await call(plugin._rename, {"name": "a.mp3", "to": 'new/na:me?'})) == {"name": "newname.mp3"}
    for bad in ({"name": "c.mp3", "to": "newname"}, {"name": "../a.mp3", "to": "x"}, {"name": "missing.mp3", "to": "x"}):
        try:
            await call(plugin._rename, bad)
            raise AssertionError("rename must be refused")
        except soundboard.web.HTTPException as refused_error:
            assert refused_error.status in (404, 409)
    assert body(await call(plugin._rename, {"name": "b.wav", "to": "CON"})) == {"name": "CON_.wav"}
    try:
        await call(plugin._remove, {"names": ["newname.mp3"]}, remote="192.168.1.5")
        raise AssertionError("other screens must not delete")
    except soundboard.web.HTTPForbidden:
        pass
    assert body(await call(plugin._remove, {"names": ["newname.mp3", "CON_.wav", "c.mp3"]})) == {"removed": 3} and not list(folder.iterdir())

    class Page:
        status = 200

        def __init__(self, text="", data=b""):
            self.page, self.data = text, data
            self.content = self

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        def raise_for_status(self):
            pass

        async def text(self):
            return self.page

        async def iter_chunked(self, _n):
            yield self.data

    page = """<button onclick="play('/media/sounds/horn_1.mp3', 'loader-1', 'horn')" type="button"></button><a href="/en/instant/horn/" class="instant-link link-secondary">Big &amp; Loud</a>"""
    asked = []

    class Web:
        def get(self, url, **_):
            asked.append(url)
            return Page(page, b"mp3") if "/search/" in url or "/index/" in url else Page(data=b"mp3")

    host.http = Web()
    Req.query = {"q": "big horn", "page": "2"}
    found = body(await call(plugin._find))
    assert found["results"] == [{"path": "/media/sounds/horn_1.mp3", "title": "Big & Loud", "url": "https://www.myinstants.com/media/sounds/horn_1.mp3"}] and not found["more"]
    assert asked[0].endswith("/en/search/?name=big%20horn&page=2")
    assert body(await call(plugin._get, {"path": "/media/sounds/horn_1.mp3", "title": "Big & Loud"})) == {"name": "Big & Loud.mp3"}
    assert body(await call(plugin._get, {"path": "/media/sounds/horn_1.mp3", "title": "Big & Loud"})) == {"name": "Big & Loud (2).mp3"}
    for path in ("/media/../a.mp3", "http://evil.example/a.mp3", "/media/sounds/a.exe"):
        try:
            await call(plugin._get, {"path": path})
            raise AssertionError("only sounds of the site may be downloaded")
        except soundboard.web.HTTPBadRequest:
            pass

    for call_ in (plugin.play(""), plugin.play("missing.mp3"), plugin.play("sub/none.mp3")):
        assert await refused(call_)
    print("soundboard ok")


asyncio.run(main())

import asyncio
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

import aiohttp

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ.setdefault("DASHHUB_DATA", tempfile.mkdtemp())
from dashhub.core import i18n  # noqa: E402
from dashhub.api import Plugin  # noqa: E402

i18n.set_language("en")
spec = importlib.util.spec_from_file_location("radio_plugin", HERE / "plugin.py")
radio = importlib.util.module_from_spec(spec)
spec.loader.exec_module(radio)

FIP = {"stationuuid": "fip", "name": " FIP ", "favicon": "https://fip.example/logo.png", "countrycode": "FR", "codec": "AAC",
       "bitrate": 192, "url": "http://fip.example/playlist.m3u", "url_resolved": "https://fip.example/fip.aac"}
JAZZ = {"stationuuid": "jazz", "name": "Jazz", "countrycode": "US", "codec": "MP3", "bitrate": 128, "url_resolved": "http://jazz.example/live"}


class Content:
    def __init__(self, data):
        self.data = data

    async def readexactly(self, n):
        if n > len(self.data):
            raise asyncio.IncompleteReadError(self.data, n)
        chunk, self.data = self.data[:n], self.data[n:]
        return chunk


class Response:
    def __init__(self, body=None, status=200, headers=None, raw=b""):
        self.body, self.status, self.headers, self.content = body, status, headers or {}, Content(raw)

    async def __aenter__(self):
        if isinstance(self.body, Exception):
            raise self.body
        return self

    async def __aexit__(self, *_):
        return False

    def raise_for_status(self):
        if self.status >= 400:
            raise aiohttp.ClientResponseError(None, (), status=self.status)

    async def json(self, content_type=None):
        return self.body


class Http:
    def __init__(self):
        self.calls, self.routes = [], {}

    def get(self, url, params=None, headers=None):
        self.calls.append((url, dict(params or {}), dict(headers or {})))
        answer = self.routes.get(url.split("?")[0])
        return answer(url, params or {}) if callable(answer) else answer or Response(aiohttp.ClientConnectionError("offline"))


class Storage:
    def __init__(self):
        self.data = {}

    async def get(self, key, default=None):
        return json.loads(json.dumps(self.data.get(key, default)))

    async def set(self, key, value):
        self.data[key] = json.loads(json.dumps(value))


class Speakers(Plugin):
    id = "googlehome"
    name = "Google Home"

    def __init__(self):
        super().__init__(None, None)
        self.played, self.stopped = [], []

    def speakers(self):
        return [{"value": "kitchen", "label": "Kitchen"}]

    async def play_sound(self, speaker, url):
        self.played.append((speaker, url))

    async def media(self, device="", command="toggle"):
        self.stopped.append((device, command))


class Host:
    def __init__(self):
        self.state, self.data, self.http, self.banners, self.kicked = {}, Path(tempfile.mkdtemp()), Http(), [], 0
        self.speakers = Speakers()
        self.plugins = {"googlehome": self.speakers}
        self.published = []

    def enabled(self, plugin):
        return True

    def screen_addresses(self):
        return {"192.168.1.130"}

    def speaker_choices(self, addresses):
        return [{"value": "screens", "label": "Every screen"},
                *({"value": f"screen:{ip}", "label": ip, "group": "Screens"} for ip in sorted(addresses)),
                *({**s, "value": f"googlehome:{s['value']}", "group": "Google Home"} for s in self.speakers.speakers())]

    def publish(self, event, data, ips=None):
        self.published.append((event, data, ips))

    def set_state(self, key, value):
        self.state[key] = json.loads(json.dumps(value))

    def kick(self, *_):
        self.kicked += 1

    async def set_config(self, plugin_id, values):
        plugin = self.plugins[plugin_id]
        plugin.config.update(values)
        await plugin.configure()

    def notify(self, app, title, *_, **__):
        self.banners.append(title)


class Req:
    def __init__(self, **query):
        self.query = query


started = []


async def fake_play(url):
    done = asyncio.get_running_loop().create_future()
    entry = {"url": url, "done": done, "killed": 0}
    started.append(entry)

    def stop():
        entry["killed"] += 1
        done.done() or done.set_result(False)

    return stop, done


async def refused(call, text=None):
    try:
        await call
    except ValueError as e:
        return text is None or text in str(e)
    return False


def parsing():
    assert radio.station(FIP) == {"id": "fip", "name": "FIP", "favicon": "https://fip.example/logo.png", "country": "FR", "codec": "AAC",
                                  "bitrate": 192, "url": "https://fip.example/fip.aac"}
    assert radio.station({"stationuuid": "x", "url": "http://x/y"})["url"] == "http://x/y"
    assert radio.station({"stationuuid": "x"})["name"] == "?"
    assert radio.stream_title(b"StreamTitle='Miles Davis - So What';StreamUrl='';\0\0") == "Miles Davis - So What"
    assert radio.stream_title("StreamTitle='Édith Piaf - Hymne';".encode("latin-1")) == "Édith Piaf - Hymne"
    assert radio.stream_title("StreamTitle='Björk';".encode()) == "Björk"
    assert radio.stream_title(b"StreamTitle='';") is None and radio.stream_title(b"\0" * 16) is None


async def mac_streams():
    import math
    import struct
    import subprocess
    import wave

    from aiohttp import web

    folder = Path(tempfile.mkdtemp())
    with wave.open(str(folder / "tone.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(b"".join(struct.pack("<h", int(2000 * math.sin(i / 8))) for i in range(22050 * 8)))
    subprocess.run(["/usr/bin/afconvert", "-f", "adts", "-d", "aac", str(folder / "tone.wav"), str(folder / "tone.aac")], check=True)
    app = web.Application()
    app.router.add_static("/", folder)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    try:
        stop, done = await radio.play(f"http://127.0.0.1:{port}/tone.aac", volume=0)
        await asyncio.sleep(3)
        assert not done.done(), "the stream stopped by itself"
        stop()
        assert await asyncio.wait_for(done, 5) is True
        stop, done = await radio.play(f"http://127.0.0.1:{port}/missing.aac", volume=0)
        assert await asyncio.wait_for(done, 25) is False
    finally:
        await runner.cleanup()


async def players():
    if sys.platform == "win32":
        return
    if sys.platform == "darwin":
        return await mac_streams()
    folder = Path(tempfile.mkdtemp())
    log = folder / "args"
    (folder / "mpv").write_text(f"#!/bin/sh\necho \"$@\" > '{log}'\nexec /bin/sleep 30\n")
    (folder / "mpv").chmod(0o755)
    path = os.environ["PATH"]
    os.environ["PATH"] = str(folder)
    try:
        stop, done = await radio.play("https://fip.example/live.aac")
        for _ in range(100):
            if log.exists():
                break
            await asyncio.sleep(0.02)
        assert log.read_text().split() == ["--no-video", "--really-quiet", "https://fip.example/live.aac"]
        await asyncio.sleep(0.1)
        assert not done.done()
        stop()
        assert await asyncio.wait_for(done, 5) is False
        (folder / "mpv").unlink()
        try:
            await radio.play("https://fip.example/live.aac")
        except LookupError:
            pass
        else:
            raise AssertionError("played without a player")
    finally:
        os.environ["PATH"] = path


async def main():
    parsing()
    await players()
    radio.play = fake_play
    host = Host()
    plugin = radio.Radio(host, HERE)
    plugin.storage = Storage()
    plugin.config = {"output": "pc"}
    http = host.http
    http.routes[radio.DISCOVERY] = Response([{"name": "de1.api.radio-browser.info"}, {"name": "evil.example.com"}, {"name": "de1.api.radio-browser.info"}])
    base = "https://de1.api.radio-browser.info"
    http.routes[base + "/json/stations/search"] = lambda url, params: Response([FIP, JAZZ] if params.get("name") != "none" else [])
    http.routes[base + "/json/url/fip"] = Response({"ok": True, "url": "https://fip.example/live.aac"})
    http.routes[base + "/json/stations/byuuid/jazz"] = Response([JAZZ])
    host.plugins["radio"] = plugin
    await plugin.start()
    assert plugin.config["favorites"] == [], "an empty list seeds the setting"
    state = lambda: host.state["radio"]  # noqa: E731
    assert state()["playing"] is False and state()["favorites"] == []

    found = json.loads((await plugin._stations(Req(q="fip"))).text)
    assert [s["value"] for s in found] == ["fip", "jazz"] and found[0]["label"] == "FIP" and not found[0]["favorite"]
    search = [c for c in http.calls if c[0].endswith("/search")][-1]
    assert search[1]["name"] == "fip" and search[1]["hidebroken"] == "true" and "DashHub" in search[2]["User-Agent"]
    assert plugin.servers == ["de1.api.radio-browser.info"]

    await plugin.favorite("fip")
    assert host.state["radio"]["favorites"][0]["id"] == "fip" and plugin.storage.data["favorites"][0]["name"] == "FIP"
    plugin.seen.clear()
    await plugin.favorite("jazz")
    assert [s["id"] for s in state()["favorites"]] == ["fip", "jazz"]
    listed = json.loads((await plugin._stations(Req(q=""))).text)
    assert [s["value"] for s in listed] == ["fip", "jazz"] and listed[0]["favorite"] and listed[0]["icon"] == "star"
    assert "name" not in [c for c in http.calls if c[0].endswith("/search")][-1][1]
    await plugin.favorite("jazz")
    assert [s["id"] for s in plugin.storage.data["favorites"]] == ["fip"]
    assert plugin.config["favorites"] == [{"value": "fip", "label": "FIP"}], "a star updates the setting"

    plugin.seen.clear()
    await host.set_config("radio", {"favorites": [{"value": "jazz", "label": "Jazz"}, {"value": "fip", "label": "FIP"}, {"value": "gone", "label": "?"}]})
    assert [s["id"] for s in state()["favorites"]] == ["jazz", "fip", "gone"], "the setting sets the list and its order, an unreachable directory keeps a stub"
    assert [s["id"] for s in plugin.storage.data["favorites"]] == ["jazz", "fip", "gone"]
    await host.set_config("radio", {"favorites": "jazz"})
    assert [s["id"] for s in state()["favorites"]] == ["jazz", "fip", "gone"], "a value that is not a list never wipes the favorites"
    assert plugin.config["favorites"] == plugin._chosen()
    await host.set_config("radio", {"favorites": ["fip", {"value": "jazz"}]})
    assert [s["id"] for s in state()["favorites"]] == ["fip", "jazz"], "bare ids are accepted"
    await host.set_config("radio", {"favorites": [{"value": "fip", "label": "FIP"}]})
    assert [s["id"] for s in state()["favorites"]] == ["fip"]

    await plugin.play("fip")
    assert started[-1]["url"] == "https://fip.example/live.aac" and state()["playing"] and state()["on"] == {"fip": True}
    assert state()["station"]["name"] == "FIP" and state()["output"] == "pc" and host.kicked == 1

    meta = b"StreamTitle='Miles Davis - So What';".ljust(48, b"\0")
    http.routes["https://fip.example/live.aac"] = Response(headers={"icy-metaint": "8"}, raw=b"x" * 8 + bytes([3]) + meta)
    await plugin.poll()
    assert state()["title"] == "Miles Davis - So What" and http.calls[-1][2]["Icy-MetaData"] == "1"
    http.routes["https://fip.example/live.aac"] = Response(headers={})
    await plugin.poll()
    assert state()["title"] is None

    await plugin.play("fip")
    assert started[-1]["killed"] == 1 and not state()["playing"] and state()["on"] == {}
    await asyncio.sleep(0)
    assert host.banners == []

    await plugin.play("fip")
    started[-1]["done"].set_result(False)
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    assert not state()["playing"] and host.banners == ["FIP stopped playing."]

    http.routes[base + "/json/url/jazz"] = Response(aiohttp.ClientConnectionError("down"))
    await plugin.play("jazz", output="googlehome:kitchen")
    assert host.speakers.played == [("kitchen", "http://jazz.example/live")] and state()["output"] == "googlehome:kitchen"
    await plugin.play("fip")
    assert host.speakers.stopped == [("kitchen", "stop")] and started[-1]["url"] == "https://fip.example/live.aac"
    await plugin.stop_radio()
    assert started[-1]["killed"] == 1 and not state()["playing"]

    assert await refused(plugin.play(""), "Pick a station")
    assert await refused(plugin.play("fip", output="sonos:den"), "speaker isn't available")
    http.routes[base + "/json/stations/byuuid/gone"] = Response([])
    assert await refused(plugin.play("gone"), "no longer in the directory")
    http.routes[base + "/json/url/bad"] = Response({"url": "file:///etc/passwd"})
    plugin.seen["bad"] = radio.station({"stationuuid": "bad", "name": "Bad", "url": "-o/tmp/x"})
    assert await refused(plugin.play("bad"), "no address")
    assert not state()["playing"]

    async def no_player(url):
        raise LookupError("none")

    radio.play = no_player
    assert await refused(plugin.play("fip"), "install mpv")
    radio.play = fake_play

    outputs = json.loads((await plugin._outputs(Req(same="1"))).text)
    assert [o["value"] for o in outputs] == ["", "pc", "screens", "screen:192.168.1.130", "googlehome:kitchen"] and outputs[4]["group"] == "Google Home"
    assert [o["value"] for o in json.loads((await plugin._outputs(Req())).text)][0] == "pc"

    for path in list(http.routes):
        if path.startswith(base):
            http.routes[path] = Response(status=503)
    calls = len(http.calls)
    try:
        await plugin._stations(Req(q="jazz"))
    except aiohttp.web.HTTPBadGateway as e:
        assert "isn't answering" in e.text
    else:
        raise AssertionError("no error for a dead directory")
    assert plugin.servers == [] and len(http.calls) == calls + 1
    assert [s["value"] for s in json.loads((await plugin._stations(Req(q=""))).text)] == ["fip"]

    http.routes[radio.DISCOVERY] = Response(aiohttp.ClientConnectionError("offline"))
    plugin.servers = []
    assert await plugin._discover() == ["all.api.radio-browser.info"]

    host.published.clear()
    await plugin.play("fip", output="screen:192.168.1.130")
    assert host.published == [("sound", {"url": "https://fip.example/fip.aac", "channel": "radio"}, ["192.168.1.130"])], host.published
    assert state()["output"] == "screen:192.168.1.130"
    host.published.clear()
    await plugin.stop_radio()
    assert host.published == [("sound", {"channel": "radio", "stop": True}, ["192.168.1.130"])] and not state()["playing"]
    host.published.clear()
    await plugin.play("fip", output="screens")
    assert host.published == [("sound", {"url": "https://fip.example/fip.aac", "channel": "radio"}, None)], host.published
    await plugin.play("fip")
    assert host.published[-1] == ("sound", {"channel": "radio", "stop": True}, None) and not state()["playing"]

    plugin.favorites = [radio.station({"stationuuid": str(n)}) for n in range(radio.MAX_FAVORITES)]
    plugin.seen["new"] = radio.station({"stationuuid": "new"})
    assert await refused(plugin.favorite("new"), "up to 60")
    await plugin.stop()

    deck = lambda wide: plugin.stream_deck({"type": "radio.stations"}, wide, 1)  # noqa: E731
    host.set_state("radio", {"station": radio.station(JAZZ), "favorites": [radio.station(FIP)]})
    out = deck(3)
    assert out["more"] and [f["do"][0]["station"] for f in out["faces"]] == ["jazz", "fip"] and out["faces"][0]["fill"] == "on"
    assert deck(1)["faces"][0]["do"] == [{"do": "radio.play", "station": "jazz"}]
    host.set_state("radio", {"station": None, "favorites": []})
    assert deck(1)["faces"][0]["off"]
    print("radio: ok")


asyncio.run(main())

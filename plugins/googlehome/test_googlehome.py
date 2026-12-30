import asyncio
import datetime
import json
import importlib.util
import os
import ssl
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import aiohttp
import certifi
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("googlehome_plugin", HERE / "plugin.py")
gh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gh)

LOCAL = SimpleNamespace(remote="127.0.0.1", query={})


class FakeGoogle:
    def __init__(self):
        self.grants, self.sdm, self.said, self.next_status = [], [], [], []
        self.devices = [{
            "name": "enterprises/proj/devices/t1", "type": "sdm.devices.types.THERMOSTAT",
            "traits": {"sdm.devices.traits.Info": {"customName": ""}, "sdm.devices.traits.Temperature": {"ambientTemperatureCelsius": 19.26},
                       "sdm.devices.traits.Humidity": {"ambientHumidityPercent": 48},
                       "sdm.devices.traits.ThermostatMode": {"mode": "HEAT", "availableModes": ["HEAT", "COOL", "HEATCOOL", "OFF"]},
                       "sdm.devices.traits.ThermostatEco": {"mode": "OFF", "availableModes": ["OFF", "MANUAL_ECO"], "heatCelsius": 16},
                       "sdm.devices.traits.ThermostatHvac": {"status": "HEATING"},
                       "sdm.devices.traits.ThermostatTemperatureSetpoint": {"heatCelsius": 20.5},
                       "sdm.devices.traits.Settings": {"temperatureScale": "CELSIUS"}},
            "parentRelations": [{"displayName": "Hallway"}],
        }, {"name": "enterprises/proj/devices/c1", "type": "sdm.devices.types.CAMERA", "traits": {}}]
        self.expired = set()

    async def token(self, req):
        form = dict(await req.post())
        self.grants.append(form)
        if form.get("client_secret") != "shh":
            return web.json_response({"error": "invalid_client"}, status=401)
        if form["grant_type"] == "refresh_token" and form["refresh_token"] == "dead":
            return web.json_response({"error": "invalid_grant"}, status=400)
        n = len(self.grants)
        body = {"access_token": f"at{n}", "expires_in": 3600, "scope": f"{gh.SCOPE_ASSISTANT} {gh.SCOPE_SDM}"}
        if form["grant_type"] == "authorization_code":
            body["refresh_token"] = "rt"
        return web.json_response(body)

    async def api(self, req):
        token = req.headers.get("Authorization", "").removeprefix("Bearer ")
        if token in self.expired:
            return web.json_response({"error": {"message": "expired"}}, status=401)
        if req.method == "POST":
            self.sdm.append((req.match_info["tail"], await req.json()))
            return web.json_response({})
        return web.json_response({"devices": self.devices})

    async def grpc(self, host, path, message, token, timeout=25):
        assert host == gh.ASSISTANT and path == gh.ASSIST
        fields = gh.unpb(message)
        config = gh.unpb(fields[1][0])
        dialog = gh.unpb(config[3][0])
        text = config[6][0].decode()
        self.said.append((text, dialog[2][0].decode(), bool(dialog.get(1)), token))
        status = self.next_status.pop(0) if self.next_status else "0"
        if status != "0":
            return {":status": "200", "grpc-status": status, "grpc-message": "nope%20here"}, []
        reply = gh.pb(5, gh.pb(1, f"OK, {text}") + gh.pb(2, b"conv-state"))
        page = gh.pb(4, gh.pb(2, '<html><div class="show_text_content">Ignored</div></html>'))
        return {":status": "200", "grpc-status": "0"}, [page, reply]


class Host:
    def __init__(self):
        self.state, self.data, self.http = {}, Path(tempfile.mkdtemp()), aiohttp.ClientSession()
        self.settings, self.plugins, self.notes, self.kicks = {"port": 47615}, {}, [], 0

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        self.kicks += 1

    def notify(self, app, title, body="", *rest, **kw):
        self.notes.append((title, body))


class Media:
    def __init__(self):
        self.calls = []
        self.status = SimpleNamespace(player_state="PLAYING", title="Song", content_id="x", artist="Band", album_artist=None,
                                      media_metadata={}, album_name="Album", images=[SimpleNamespace(url="https://img/a.jpg")],
                                      current_time=12.3, duration=200.0, supports_seek=True, supports_queue_next=True,
                                      last_updated=datetime.datetime.now())

    def __getattr__(self, name):
        if name in ("play", "pause", "queue_next", "queue_prev", "stop", "seek", "play_media"):
            return lambda *a: self.calls.append((name, *a))
        raise AttributeError(name)


class Cast:
    def __init__(self, name, kind="audio", app="CC1AD845"):
        self.name, self.model_name, self.cast_type, self.calls = name, "Nest Mini", kind, []
        self.status = SimpleNamespace(app_id=app, volume_level=0.4, volume_muted=False, display_name="Spotify")
        self.media_controller = Media()

    def set_volume(self, v):
        self.calls.append(("volume", v))

    def set_volume_muted(self, m):
        self.calls.append(("muted", m))

    def volume_up(self, d):
        self.calls.append(("up", d))

    def volume_down(self, d):
        self.calls.append(("down", d))


async def fails(call, words=""):
    try:
        await call
    except (ValueError, RuntimeError, gh.GoogleError) as e:
        assert words in str(e).lower(), str(e)
        return
    except web.HTTPForbidden:
        assert not words
        return
    raise AssertionError("did not fail")


def check_protobuf():
    assert gh.varint(300) == b"\xac\x02" and gh.unpb(gh.pb(1, 300) + gh.pb(2, "hé") + gh.pb(3, True)) == {1: [300], 2: ["hé".encode()], 3: [1]}
    fields = gh.unpb(gh.assist_request("turn on lamp", "en-US"))
    config = gh.unpb(fields[1][0])
    assert config[6] == [b"turn on lamp"] and gh.unpb(config[2][0]) == {1: [2], 2: [24000], 3: [100]}
    assert gh.unpb(config[3][0]) == {2: [b"en-US"], 7: [1]} and gh.unpb(config[4][0]) == {1: [b"default"], 3: [b"default"]} and gh.unpb(config[8][0]) == {1: [3]}
    follow = gh.unpb(gh.unpb(gh.unpb(gh.assist_request("and now", "fr-FR", b"st"))[1][0])[3][0])
    assert follow == {1: [b"st"], 2: [b"fr-FR"]}
    framed = b"".join(b"\x00" + len(m).to_bytes(4, "big") + m for m in (b"ab", b"", b"cde"))
    assert gh.frames(framed) == [b"ab", b"", b"cde"]
    page = '<html><head><style>x{}</style></head><div class="show_text_content">It&#39;s 18 degrees</div><div>more</div></html>'
    assert gh.page_text(page) == "It's 18 degrees" and gh.page_text("<p>Hello <b>there</b></p>") == "Hello there"
    only_page = gh.pb(4, gh.pb(2, page))
    assert gh.answer_of([only_page]) == ("It's 18 degrees", b"")
    assert gh.nearest("#FF8A3D") == ("orange", "orange") and gh.nearest("#fe0101") == ("red", "rouge") and gh.nearest("nope") is None
    assert gh.shown(20.26, "C") == 20.5 and gh.shown(20, "F") == 68 and round(gh.celsius(68, "F"), 1) == 20.0
    home = gh.parse_home(["Salon / Plafonnier", "Salon / Volet du salon", "Cuisine / Prise café : plug", "Chambre / Lampe / lumière",
                          "Chambre / Chauffage d'appoint / plug", "Télé du salon", "", " / ", "Salon / Plafonnier / fan", {"value": "Garage / Porte"}])
    assert home["rooms"] == {"salon": {"name": "Salon", "things": ["d:plafonnier", "d:volet_du_salon"]},
                             "cuisine": {"name": "Cuisine", "things": ["d:prise_café"]},
                             "chambre": {"name": "Chambre", "things": ["d:lampe", "d:chauffage_d_appoint"]},
                             "garage": {"name": "Garage", "things": ["d:porte"]}}
    assert {k: v["kind"] for k, v in home["things"].items()} == {"d:plafonnier": "light", "d:volet_du_salon": "blind", "d:prise_café": "plug",
                                                                 "d:lampe": "light", "d:chauffage_d_appoint": "plug", "d:télé_du_salon": "tv",
                                                                 "d:porte": "light"}
    assert "room" not in home["things"]["d:télé_du_salon"] and gh.parse_home("A / B\nC / D")["rooms"]["c"]["things"] == ["d:d"]


async def main():
    check_protobuf()
    fake = FakeGoogle()
    app = web.Application()
    app.router.add_post("/token", fake.token)
    app.router.add_route("*", "/v1/{tail:.*}", fake.api)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    gh.TOKEN, gh.SDM, gh.grpc = f"http://127.0.0.1:{port}/token", f"http://127.0.0.1:{port}/v1", fake.grpc

    host = Host()
    plugin = gh.GoogleHome(host, HERE)
    plugin.config = {"speakers": False, "client_id": "", "client_secret": "", "language": "en-US"}
    await plugin.start()
    assert "redirect" in plugin.status().lower() and host.state["googlehome"]["signed_in"] is False
    await fails(plugin.device("Lamp", "on"), "oauth client")

    plugin.config.update(client_id="cid", client_secret="shh", project="proj")
    assert "sign in" in plugin.status().lower()
    await fails(plugin._login(SimpleNamespace(remote="192.168.1.9")))
    try:
        await plugin._login(LOCAL)
        raise AssertionError("no redirect")
    except web.HTTPFound as r:
        url = urlparse(r.location)
        q = parse_qs(url.query)
    assert url.netloc == "nestservices.google.com" and "/proj/" in url.path and q["access_type"] == ["offline"]
    assert q["redirect_uri"] == ["http://localhost:47615/p/googlehome/callback"] and gh.SCOPE_SDM in q["scope"][0]
    bad = await plugin._callback(SimpleNamespace(remote="127.0.0.1", query={"state": "forged", "code": "c"}))
    assert bad.status == 400
    ok = await plugin._callback(SimpleNamespace(remote="127.0.0.1", query={"state": q["state"][0], "code": "c"}))
    assert ok.status == 200 and plugin.oauth["refresh"] == "rt" and fake.grants[-1]["redirect_uri"] == q["redirect_uri"][0]
    assert await plugin.storage.get("oauth") and host.state["googlehome"]["signed_in"] is True and plugin.status() is None
    assert (await plugin._callback(SimpleNamespace(remote="127.0.0.1", query={"state": q["state"][0], "code": "c"}))).status == 400

    await plugin.device("Living room lamp", "toggle")
    await plugin.device("Living room lamp", "level", "40.6")
    await plugin.device("Living room lamp", "color", "#3478F6")
    await plugin.device("Living room lamp", "toggle")
    await plugin.device("Hall heater", "temp", "21,5")
    await plugin.device("Garage door", "open")
    await plugin.device("Garage door", "toggle")
    await plugin.room("Kitchen", "toggle")
    await plugin.room("Kitchen", "level", "30")
    await plugin.broadcast("Dinner is ready")
    await fails(plugin.device("Lamp", "level", "lots"), "level")
    await fails(plugin.device("Lamp", "color", "blue"), "color")
    await fails(plugin.device("", "on"), "device")
    await fails(plugin.device("Lamp", "explode"), "command")
    assert [s[0] for s in fake.said] == [
        "turn on Living room lamp", "set Living room lamp to 41 percent", "set Living room lamp to blue", "turn off Living room lamp",
        "set Hall heater to 21,5 degrees", "open Garage door", "close Garage door", "turn on the lights in Kitchen",
        "set the lights in Kitchen to 30 percent", "broadcast Dinner is ready"], fake.said
    assert all(not s[2] and s[1] == "en-US" and s[3] == "at1" for s in fake.said)
    devices = host.state["googlehome_devices"]
    lamp = devices["living_room_lamp"]
    assert lamp["on"] is False and lamp["level"] == 41 and lamp["color"] == "#3478F6" and lamp["said"] == "OK, turn off Living room lamp"
    assert devices["hall_heater"]["temp"] == 21.5 and devices["garage_door"]["open"] is False
    assert devices["room_kitchen"] == {**devices["room_kitchen"], "on": True, "level": 30, "name": "Kitchen"}
    await asyncio.sleep(0.1)
    assert (await plugin.storage.get("devices"))["living_room_lamp"]["level"] == 41

    n = len(fake.said)
    await plugin.device("Living room lamp", "level", "40", kind="light")
    await plugin.device("Living room lamp", "level", "0", kind="light")
    await plugin.device("Bedroom shutter", "level", "0", kind="blind")
    await plugin.room("Kitchen", "level", "0")
    assert [s[0] for s in fake.said[n:]] == ["set Living room lamp to 40 percent", "turn off Living room lamp",
                                            "set Bedroom shutter to 0 percent", "turn off the lights in Kitchen"], fake.said[n:]
    lamp = host.state["googlehome_devices"]["living_room_lamp"]
    assert lamp["on"] is False and lamp["level"] == 40 and host.state["googlehome_devices"]["room_kitchen"]["on"] is False
    assert "kind" in plugin.device._dh["legacy"]

    await plugin.ask("what's the temperature inside")
    await plugin.ask("and upstairs")
    assert fake.said[-2][2] is False and fake.said[-1][2] is True
    feed = host.state["googlehome_feed"]
    assert feed[-1]["title"] == "and upstairs" and feed[-1]["body"] == "OK, and upstairs" and feed[-3]["icon"] == "megaphone"
    assert not host.notes

    plugin.config["language"] = "fr-FR"
    await plugin.device("Lampe", "off")
    await plugin.device("Lampe", "color", "#ffd9a8")
    await plugin.room("Salon", "on")
    assert [s[0] for s in fake.said[-3:]] == ["éteins Lampe", "mets Lampe en blanc chaud", "allume les lumières dans Salon"]
    assert fake.said[-1][1] == "fr-FR"
    plugin.config["language"] = "en-US"

    plugin.oauth["expires"] = time.time() - 10
    await plugin.device("Lamp", "on")
    assert fake.said[-1][3] == "at2" and fake.grants[-1]["grant_type"] == "refresh_token"
    fake.next_status = ["16"]
    await plugin.device("Lamp", "off")
    assert fake.said[-2][3] == "at2" and fake.said[-1][3] == "at3"
    fake.next_status = ["7"]
    await fails(plugin.device("Lamp", "on"), "google assistant api")
    assert "google assistant api" in plugin.status().lower()
    await plugin.device("Lamp", "on")
    assert plugin.status() is None

    await plugin.poll()
    nest = host.state["googlehome_nest"]
    t1 = nest["t1"]
    assert list(nest) == ["t1", "c1"] and t1["name"] == "Hallway" and t1["temp"] == 19.5 and t1["target"] == 20.5
    assert t1["humidity"] == 48 and t1["hvac"] == "HEATING" and t1["modes"] == ["HEAT", "COOL", "HEATCOOL", "OFF", "ECO"]
    routes = dict((path, fn) for _, path, fn in plugin.routes())
    listed = (await routes["thermostats"](LOCAL)).text
    assert '"t1"' in listed and "c1" not in listed

    await plugin.thermostat("t1", "step", 0.5)
    await plugin.thermostat("t1", "set", 22)
    assert fake.sdm[-2] == ("enterprises/proj/devices/t1:executeCommand",
                            {"command": "sdm.devices.commands.ThermostatTemperatureSetpoint.SetHeat", "params": {"heatCelsius": 21.0}})
    assert fake.sdm[-1][1]["params"] == {"heatCelsius": 22.0} and host.state["googlehome_nest"]["t1"]["target"] == 22
    await plugin.thermostat_mode("t1", "HEATCOOL")
    plugin.nest["t1"].update(low=19, high=24)
    await plugin.thermostat("t1", "step", -1)
    assert fake.sdm[-1][1] == {"command": "sdm.devices.commands.ThermostatTemperatureSetpoint.SetRange",
                               "params": {"heatCelsius": 18.0, "coolCelsius": 23.0}}
    plugin._publish()
    sent = host.state["googlehome_nest"]
    await plugin.thermostat_mode("t1", "ECO")
    assert sent["t1"] != host.state["googlehome_nest"]["t1"], "a command must not change what was already published"
    assert fake.sdm[-1][1] == {"command": "sdm.devices.commands.ThermostatEco.SetMode", "params": {"mode": "MANUAL_ECO"}}
    await fails(plugin.thermostat("t1", "step", 1), "mode first")
    n = len(fake.sdm)
    await plugin.thermostat_mode("t1", "COOL")
    assert [c[1]["command"].rsplit(".", 2)[-2:] for c in fake.sdm[n:]] == [["ThermostatEco", "SetMode"], ["ThermostatMode", "SetMode"]]
    await fails(plugin.thermostat_mode("t1", "DRY"), "mode")
    await fails(plugin.thermostat("c1", "set", 20), "nest thermostat")
    fake.expired.add(plugin.oauth["access"])
    plugin.nest_at = float("-inf")
    await plugin.poll()
    assert plugin.nest_problem is None and plugin.oauth["access"] not in fake.expired

    speaker, screen = Cast("Kitchen speaker"), Cast("Living room TV", "cast", gh.DASHCAST)
    plugin.casts = {"u1": speaker, "u2": screen}
    plugin._publish()
    rec = host.state["googlehome_casts"]["u1"]
    assert rec["title"] == "Song" and rec["playing"] and rec["volume"] == 0.4 and rec["art"] == "https://img/a.jpg" and rec["kind"] == "speaker"
    assert host.state["googlehome_casts"]["u2"]["hub"] and "title" not in host.state["googlehome_casts"]["u2"]
    assert host.state["googlehome"]["speakers"] == 2 and host.state["googlehome"]["playing"] == 1
    await plugin.media("u1", "toggle")
    await plugin.media("u1", "next")
    await plugin.media("u1", "mute")
    await plugin.media("u1", "volume_up")
    await plugin.set_volume("u1", 75)
    await plugin.volume(1.4, "u1")
    await plugin.seek("u1", 42)
    await plugin.play_url("u1", "https://example.com/a.mp3")
    assert speaker.media_controller.calls == [("pause",), ("queue_next",), ("seek", 42.0), ("play_media", "https://example.com/a.mp3", "audio/mpeg")]
    assert speaker.calls == [("muted", True), ("up", 0.05), ("volume", 0.75), ("volume", 1.0)]
    await fails(plugin.media("u2", "pause"), "dashhub")
    await plugin.media("u2", "volume_down")
    await fails(plugin.media("u9", "pause"), "network")
    await fails(plugin.play_url("u1", "file:///etc/passwd"), "address")
    assert plugin.speakers() == [{"value": "u1", "label": "Kitchen speaker", "icon": "speaker"}, {"value": "u2", "label": "Living room TV", "icon": "tv"}]
    await plugin.play_sound("u1", "http://192.168.1.10:47615/sounds/ding.wav")
    assert speaker.media_controller.calls[-1] == ("play_media", "http://192.168.1.10:47615/sounds/ding.wav", "audio/wav")
    screen.cast_info, host.published = SimpleNamespace(host="192.168.1.20"), []
    host.publish = lambda *a, **kw: host.published.append((a, kw))
    await plugin.play_sound("u2", "https://example.com/a.mp3")
    assert host.published == [(("sound", {"url": "https://example.com/a.mp3"}), {"ips": ["192.168.1.20"]})] and not screen.media_controller.calls
    listed = (await routes["casts"](LOCAL)).text
    assert "Kitchen speaker" in listed and '"icon": "tv"' in listed
    plugin.home = gh.parse_home(["Salon / Plafonnier", "Salon / Télé : tv"])
    plugin._publish()
    assert host.state["googlehome_home"]["rooms"]["salon"]["things"] == ["d:plafonnier", "d:télé"]
    things = json.loads((await routes["things"](SimpleNamespace(query={"kinds": "tv,cast"}))).text)
    assert [x["value"] for x in things] == ["d:télé", "c:u1", "c:u2"] and things[0]["group"] == "Assistant (experimental) · Salon" and things[1]["group"].startswith("Local Cast")
    rooms = json.loads((await routes["rooms"](LOCAL)).text)
    assert {"value": "salon", "label": "Salon", "icon": "sofa"} in rooms

    LAN = {"name": "Ethernet", "ip": "192.168.1.5", "broadcast": "192.168.1.255", "network": "192.168.1.0/24", "kind": "lan"}
    TS = {"name": "Tailscale", "ip": "100.64.0.2", "broadcast": None, "network": "100.64.0.0/10", "kind": "tailscale"}
    gh.networks = lambda: [LAN, TS, {**LAN, "name": "Ethernet 2"}]
    gh.REFRESH_WAIT = 0.05
    answer = json.loads((await routes["detected"](SimpleNamespace(query={}))).text)
    assert answer["scanned"] == [{"name": n["name"], "ip": n["ip"], "kind": n["kind"]} for n in gh.networks()] and not answer["scanning"]
    seen = {d["label"]: d for d in answer["devices"]}
    assert seen["Living room TV"]["via"] == "Ethernet" and seen["Living room TV"]["address"] == "192.168.1.20" and seen["Living room TV"]["icon"] == "tv"
    assert seen["Kitchen speaker"]["via"] == "" and seen["Kitchen speaker"]["detail"] == "Nest Mini" and seen["Kitchen speaker"]["online"]

    import zeroconf
    import pychromecast.discovery as discovery
    made = []

    class FakeZc:
        def __init__(self, interfaces=None):
            made.append(interfaces)
            if interfaces and "boom" in interfaces:
                raise OSError("interface")

        closed = False

        def close(self):
            self.closed = True

    class FakeBrowser:
        devices = {"uuid-hub": SimpleNamespace(friendly_name="Nest Hub", model_name="Nest Hub", host="100.64.0.9", cast_type="cast")}

        def __init__(self, listener, zc):
            self.zc, self._zc_browser = zc, SimpleNamespace(cancel=lambda: None)
            self.host_browser = SimpleNamespace(stop=SimpleNamespace(set=lambda: None))

        def start_discovery(self):
            assert not self.zc.closed

        def stop_discovery(self):
            self.zc.close()

    real = zeroconf.Zeroconf, discovery.CastBrowser
    zeroconf.Zeroconf, discovery.CastBrowser = FakeZc, FakeBrowser
    plugin.config = {**plugin.config, "speakers": True}
    def admin():
        plugin._refreshed = -1e9
        return SimpleNamespace(query={"refresh": "1"}, get={"role": "admin"}.get)

    await routes["detected"](SimpleNamespace(query={"refresh": "1"}, get={"role": "control"}.get))
    assert made == [], made
    answer = json.loads((await routes["detected"](admin())).text)
    assert made == [["192.168.1.5", "100.64.0.2"]], made
    kept = plugin.zc
    await routes["detected"](admin())
    assert plugin.zc is kept and plugin.casts and made == [["192.168.1.5", "100.64.0.2"]], made
    plugin._undiscover()
    assert ("Nest Hub", "Nest Hub", "Tailscale", True) in [(d["label"], d["detail"], d["via"], d["online"]) for d in answer["devices"]], answer
    gh.networks = lambda: [{**LAN, "ip": "boom"}]
    await routes["detected"](admin())
    assert made[-2:] == [["boom"], None], made
    plugin._undiscover()
    def broken():
        raise RuntimeError("psutil")
    gh.networks = broken
    answer = json.loads((await routes["detected"](admin())).text)
    assert made[-1] is None and answer["scanned"] == [] and answer["devices"][0]["via"] == ""
    zeroconf.Zeroconf, discovery.CastBrowser = real
    plugin.config = {**plugin.config, "speakers": False}

    await plugin._logout(LOCAL)
    assert plugin.oauth is None and await plugin.storage.get("oauth") is None
    plugin.oauth = {"access": "x", "refresh": "dead", "expires": 0, "scope": ""}
    await fails(plugin.device("Lamp", "on"), "sign in again")
    assert plugin.oauth is None
    await plugin.stop()
    await host.http.close()
    await runner.shutdown()


def test_tls():
    context = gh.tls()
    assert gh.tls() is context and context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
    assert context.cert_store_stats()["x509"] == certifi.contents().count("BEGIN CERTIFICATE"), "every authority is there"


test_tls()
def check_deck():
    plugin = gh.GoogleHome(__import__("types").SimpleNamespace(state={"googlehome_casts": {"u": {"name": "Den", "volume": 0.2, "has": False}}}, settings={"port": 1}), HERE)
    deck = plugin.stream_deck({"type": "googlehome.speakers"}, 1, 1)
    assert deck["more"] and deck["faces"][0]["slide"]["do"] == {"do": "googlehome.set_volume", "device": "u"}
    key = plugin._thing_key({"name": "Lamp", "kind": "light"})
    assert key["slide"]["do"] == {"do": "googlehome.device", "device": "Lamp", "command": "level", "kind": "light"} and key["slide"]["key"] == "value"

check_deck()
asyncio.run(main())
print("googlehome: ok")

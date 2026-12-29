import asyncio
import contextlib
import importlib.util
import io
import json
import os
import ssl
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import aiohttp
from aiohttp import WSCloseCode, web
from aiohttp.test_utils import make_mocked_request

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = str(Path(tempfile.mkdtemp()).resolve())
spec = importlib.util.spec_from_file_location("ha_plugin", HERE / "plugin.py")
ha = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ha)

from dashhub.core import logic
from dashhub.hosting import pki  # noqa: E402

TOKEN = "secret-long-lived-token"
# Use a long fixture so a feed timestamp cannot accidentally contain it.
CODE = "432197052836"
JPEG = b"\xff\xd8camera-frame"
PNG = b"\x89PNGcover"


def entity(eid, state, name, **attrs):
    return {"entity_id": eid, "state": state, "attributes": {"friendly_name": name, "ip_address": "10.0.0.9", **attrs}}


class FakeHA:
    def __init__(self):
        self.states = {s["entity_id"]: s for s in [
            entity("light.desk", "off", "Desk lamp", supported_color_modes=["color_temp"]),
            entity("light.ceiling", "on", "Ceiling", brightness=128, supported_color_modes=["xy", "color_temp"], effect_list=["rainbow"]),
            entity("light.kitchen", "on", "Kitchen light", supported_color_modes=["onoff"]),
            entity("sensor.power", "312.4567", "Power", unit_of_measurement="W", device_class="power"),
            entity("sensor.noise", "41.23789", "Noise", unit_of_measurement="dB"),
            entity("sensor.living_temp", "21.44", "Living temperature", unit_of_measurement="°C", device_class="temperature"),
            entity("sensor.living_humidity", "48", "Living humidity", unit_of_measurement="%", device_class="humidity"),
            entity("scene.movie", "2026-12-01T10:00:00+00:00", "Movie night"), entity("script.goodnight", "off", "Good night"),
            entity("lock.front_door", "locked", "Front door"), entity("alarm_control_panel.home", "armed_away", "Alarm"),
            entity("cover.blind", "open", "Blind", current_position=80, device_class="blind"),
            entity("cover.garage", "closed", "Garage", device_class="garage"),
            entity("valve.garden", "open", "Garden valve", current_position=100),
            entity("fan.bedroom", "on", "Bedroom fan", percentage=30, oscillating=False, preset_modes=["sleep"]),
            entity("media_player.tv", "playing", "TV", volume_level=0.25, is_volume_muted=False, source="Netflix", source_list=["Netflix", "HDMI 1"],
                   media_title="Song", media_artist="Band", media_album_name="Album", media_duration=200, media_position=12,
                   media_position_updated_at="2026-12-01T10:00:00+00:00", entity_picture="/api/media_player_proxy/media_player.tv?token=abc"),
            entity("media_player.radio", "idle", "Radio"),
            entity("climate.living", "heat", "Thermostat", temperature=21, current_temperature=19.5, min_temp=7, max_temp=35,
                   target_temp_step=0.5, hvac_modes=["off", "heat"], preset_modes=["eco", "comfort"], preset_mode="comfort"),
            entity("vacuum.robot", "docked", "Robot"), entity("sensor.robot_battery", "76", "Robot battery", device_class="battery"),
            entity("sensor.oven_probe", "180.5", "Oven probe", unit_of_measurement="°C", device_class="temperature"),
            entity("climate.upstairs", "heat_cool", "Upstairs", temperature=None, target_temp_low=19, target_temp_high=24, min_temp=7, max_temp=25),
            entity("water_heater.boiler", "eco", "Boiler", temperature=50, current_temperature=47, min_temp=40, max_temp=65, operation_list=["eco", "performance"]),
            entity("lawn_mower.garden", "docked", "Mower"), entity("cover.shutter", "open", "Shutter", current_position=50, current_tilt_position=20),
            entity("weather.home", "clear-night", "Weather", temperature=12.4), entity("calendar.family", "off", "Family", message="Dentist", start_time="2026-12-24 09:30:00"),
            entity("humidifier.bedroom", "on", "Humidifier", humidity=40, min_humidity=30, max_humidity=80),
            entity("input_number.delay", "5", "Delay", min=0, max=10, step=1), entity("number.offset", "0.5", "Offset", min=0, max=2, step=0.1),
            entity("input_select.mode", "Day", "House mode", options=["Day", "Night"]), entity("select.profile", "A", "Profile", options=["A", "B"]),
            entity("counter.guests", "2", "Guests"), entity("timer.oven", "idle", "Oven timer"), entity("automation.morning", "on", "Morning"),
            entity("button.restart", "unknown", "Restart"), entity("update.core", "on", "Core update"), entity("switch.heater", "off", "Heater"),
            entity("switch.hidden", "on", "Hidden"), entity("switch.diag", "on", "Diagnostic"), entity("camera.door", "idle", "Door camera"),
            entity("todo.shopping", "1", "Shopping"), entity("tts.piper", "unknown", "Piper"), entity("notify.kitchen_display", "unknown", "Kitchen display"),
        ]}
        self.todo = [{"summary": "Milk", "uid": "u1", "status": "needs_action"}, {"summary": "Eggs", "uid": "u2", "status": "completed"}]
        self.calls, self.events, self.sockets, self.subs, self.seen_auth, self.external_auth = [], [], {}, {}, [], "unset"
        self.asked, self.logins, self.followed, self.booting, self.statistics, self.picture_bytes, self.quiet = [], [], [], False, True, JPEG, 0

    async def socket(self, req):
        ws = web.WebSocketResponse()
        await ws.prepare(req)
        await ws.send_json({"type": "auth_required", "ha_version": "2026.12.0"})
        auth = await ws.receive_json()
        self.logins.append(auth.get("access_token") == TOKEN)
        if auth.get("access_token") != TOKEN:
            await ws.send_json({"type": "auth_invalid", "message": "Invalid access token or password"})
            await ws.close()
            return ws
        await ws.send_json({"type": "auth_ok", "ha_version": "2026.12.0"})
        follows = self.sockets[ws] = {}
        try:
            async for msg in ws:
                d = json.loads(msg.data)
                await ws.send_str(json.dumps(self.answer(d, follows)))
        finally:
            self.sockets.pop(ws, None)
        return ws

    def answer(self, d, follows):
        ok = lambda result=None: [{"id": d["id"], "type": "result", "success": True, "result": result}]  # noqa: E731
        kind = d["type"]
        self.asked.append(kind)
        if kind in ("supported_features", "unsubscribe_events"):
            follows.pop(d.get("subscription"), None)
            return ok()
        if kind == "get_config":
            return ok({"state": "STARTING" if self.booting else "RUNNING"})
        if kind == "subscribe_entities":
            follows[d["id"]] = set(d["entity_ids"])
            self.followed.append(d["entity_ids"])
            return ok() + [{"id": d["id"], "type": "event", "event": {"a": {
                eid: {"s": self.states[eid]["state"], "a": self.states[eid]["attributes"], "c": "ctx", "lc": 1796119200.5} for eid in d["entity_ids"] if eid in self.states}}}]
        if kind == "todo/item/subscribe":
            follows[d["id"]] = "todo"
            return ok() + [{"id": d["id"], "type": "event", "event": {"items": self.todo}}]
        if kind == "config/floor_registry/list":
            return ok([{"floor_id": "ground", "name": "Ground floor", "level": 0}])
        if kind == "recorder/statistics_during_period":
            eid = d["statistic_ids"][0]
            return ok({eid: [{"start": 1796119200000 + n * 300000, "mean": n / 3} for n in range(288)]} if self.statistics else {})
        if kind == "history/history_during_period":
            return ok({d["entity_ids"][0]: [{"s": "19", "lu": 1796119200.1}, {"s": "unavailable", "lu": 1796119300.1}, {"s": "20.456", "lu": 1796119400.1}]})
        if kind == "get_states":
            return ok(list(self.states.values()))
        if kind == "subscribe_events":
            self.subs[d["event_type"]] = d["id"]
            return ok()
        if kind == "persistent_notification/subscribe":
            self.subs["persistent"] = d["id"]
            return ok()
        if kind == "config/area_registry/list":
            return ok([{"area_id": "living_room", "name": "Living room", "floor_id": "ground"},
                       {"area_id": "kitchen", "name": "Kitchen", "floor_id": "ground", "temperature_entity_id": "sensor.oven_probe"}])
        if kind == "config/device_registry/list":
            return ok([{"id": "dev1", "area_id": "living_room", "name": "Desk"}])
        if kind == "config/entity_registry/list_for_display":
            room = lambda eid, **more: {"ei": eid, "pl": "demo", "lb": [], "ai": "living_room", **more}  # noqa: E731
            return ok({"entity_categories": {"0": "config", "1": "diagnostic"}, "entities": [
                room("light.ceiling"), {"ei": "light.desk", "pl": "demo", "lb": [], "di": "dev1"}, room("sensor.living_temp"),
                room("sensor.living_humidity"), room("climate.living"), room("cover.blind"), room("media_player.tv"),
                room("switch.hidden", hb=True), room("switch.diag", ec=1), {"ei": "light.kitchen", "pl": "demo", "lb": [], "ai": "kitchen"},
                {"ei": "sensor.power", "pl": "demo", "lb": [], "dp": 1}, {"ei": "vacuum.robot", "pl": "demo", "lb": [], "di": "dev2"},
                {"ei": "sensor.robot_battery", "pl": "demo", "lb": [], "di": "dev2"}]})
        if kind == "get_services":
            return ok({"notify": {"mobile_app_phone": {}, "send_message": {}}, "tts": {"speak": {}, "google_translate_say": {}}})
        if kind == "fire_event":
            self.events.append((d["event_type"], d.get("event_data")))
            return ok({"context": {}})
        if kind == "call_service":
            return self.service(d, ok, follows)
        return [{"id": d["id"], "type": "result", "success": False, "error": {"code": "unknown_command", "message": "Unknown command."}}]

    def service(self, d, ok, follows):
        target = (d.get("target") or {}).get("entity_id")
        self.calls.append((d["domain"], d["service"], target, d.get("service_data")))
        if d.get("target", {}).get("area_id"):
            self.calls[-1] += (d["target"]["area_id"],)
        if d["service"] == "alarm_arm_night":
            return [{"id": d["id"], "type": "result", "success": False,
                     "error": {"code": "service_validation_error", "message": f"Invalid code {CODE} for {TOKEN}"}}]
        if d["service"] == "add_item":
            self.todo.append({"summary": d["service_data"]["item"], "uid": "u3", "status": "needs_action"})
        if d["service"] == "update_item":
            next(i for i in self.todo if i["uid"] == d["service_data"]["item"])["status"] = d["service_data"]["status"]
        if d["domain"] == "conversation":
            return ok({"context": {}, "response": {"response": {"speech": {"plain": {"speech": "Turned off the lights"}}}}})
        out = ok({"context": {}})
        if d["domain"] == "todo":
            out += [{"id": rid, "type": "event", "event": {"items": self.todo}} for rid, what in follows.items() if what == "todo"]
        if d["domain"] == "lock":
            self.states[target] = {**self.states[target], "state": "locked" if d["service"] == "lock" else "unlocked"}
            out += self.change(follows, target, {"+": {"s": self.states[target]["state"]}})
        if d["domain"] == "light" and d["service"] == "toggle":
            self.states[target] = {**self.states[target], "state": "off" if self.states[target]["state"] == "on" else "on"}
            out += self.change(follows, target, {"+": {"s": self.states[target]["state"]}})
        return out

    def change(self, follows, eid, diff):
        return [{"id": rid, "type": "event", "event": {"c": {eid: diff}}} for rid, ids in follows.items() if ids != "todo" and eid in ids]

    async def send(self, message):
        for ws in list(self.sockets):
            await ws.send_json(message)

    async def push(self, eid, state=None, gone=(), **attrs):
        was = self.states[eid]
        self.states[eid] = {**was, "state": was["state"] if state is None else state,
                            "attributes": {k: v for k, v in {**was["attributes"], **attrs}.items() if k not in gone}}
        diff = {"+": {"lc": 1796119201.5, **({} if state is None else {"s": state}), **({"a": attrs} if attrs else {})}, **({"-": {"a": list(gone)}} if gone else {})}
        for ws, follows in list(self.sockets.items()):
            for message in self.change(follows, eid, diff):
                await ws.send_json(message)

    async def remove(self, eid):
        self.states.pop(eid)
        for ws, follows in list(self.sockets.items()):
            for rid, ids in list(follows.items()):
                if ids != "todo" and eid in ids:
                    await ws.send_json({"id": rid, "type": "event", "event": {"r": [eid]}})

    async def drop(self):
        for ws in list(self.sockets):
            await ws.close(code=WSCloseCode.GOING_AWAY)

    async def picture(self, req):
        self.seen_auth.append(req.headers.get("Authorization"))
        if req.headers.get("Authorization") != f"Bearer {TOKEN}":
            raise web.HTTPUnauthorized()
        return web.Response(body=self.picture_bytes if "camera_proxy" in req.path else PNG, content_type="image/jpeg" if "camera_proxy" in req.path else "image/png")

    async def video(self, req):
        assert req.headers.get("Authorization") == f"Bearer {TOKEN}"
        out = web.StreamResponse(headers={"Content-Type": "multipart/x-mixed-replace;boundary=frame"})
        await out.prepare(req)
        with contextlib.suppress(ConnectionError):
            for _ in range(2 if self.quiet else 200):
                await out.write(b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + JPEG + b"\r\n")
                await asyncio.sleep(self.quiet or 0.05)
        return out

    async def external(self, req):
        self.external_auth = req.headers.get("Authorization")
        return web.Response(body=PNG, content_type="image/png")


class Host:
    def __init__(self):
        self.state, self.data, self.deck, self.banners, self.sent, self.http = {}, Path(os.environ["DASHHUB_DATA"]), {}, [], [], None
        self.opens, self.editing, self.usage = [], False, SimpleNamespace(editing=lambda: self.editing)

    def set_state(self, key, value):
        if self.state.get(key) != value:
            self.state[key] = value
            self.sent.append(key)

    def kick(self, *_):
        pass

    def notify(self, app, title, body="", sticky=False, *, approval_id=None, open=None, **_):
        self.banners.append((title, body))
        self.opens.append(open)


def deck(*more):
    return {"pages": [{"id": "p", "widgets": [
        {"id": "w1", "type": "button", "actions": [{"do": "homeassistant.light", "light": "light.desk"}]},
        {"id": "w2", "type": "slider", "control": "homeassistant.brightness", "light": "light.ceiling"},
        {"id": "w3", "type": "value", "text": "{homeassistant.state.sensor.power} W"},
        {"id": "w4", "type": "homeassistant.room", "area": "living_room"},
        {"id": "w5", "type": "homeassistant.todo", "entity": "todo.shopping"},
        {"id": "w6", "type": "homeassistant.entity", "entity": "media_player.tv"}, *more]}],
        "automations": [{"id": "a", "trigger": {"kind": "when", "conds": [{"path": "homeassistant.on.lock.front_door", "op": "false"}]},
                         "actions": [{"do": "homeassistant.entity", "entity": "alarm_control_panel.home"}]}], "sequences": []}


async def until(check, seconds=10):
    for _ in range(int(seconds * 20)):
        if check():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("timed out")


async def refused(kind, call):
    try:
        await call
    except kind as e:
        return str(e)
    raise AssertionError("should have been refused")


def ask(**query):
    return SimpleNamespace(query=query)


async def listed(route, **query):
    return json.loads((await route(ask(**query))).body)


def check_addresses():
    assert ha.ws_url("http://home.home/") == "ws://home.home/api/websocket"
    assert ha.ws_url("https://ha.example:8123") == "wss://ha.example:8123/api/websocket"
    assert ha.ws_url("home.home") == "ws://home.home:8123/api/websocket" and ha.http_url("192.168.1.20:8124") == "http://192.168.1.20:8124"
    assert ha.http_url("https://ha.example:8123/") == "https://ha.example:8123" and ha.http_url("http://h.home/ha/") == "http://h.home/ha"
    for page in ("lovelace/default_view", "profile/security", "config/devices/dashboard", "auth/authorize?x=1"):
        assert ha.http_url(f"http://h.home:8123/{page}") == "http://h.home:8123", page
    for bad in ("", "ftp://h.home", "http://", "http://h.home:99999"):
        assert ha.ws_url(bad) == "", bad
    told = {"location_name": "Home", "internal_url": "http://homeassistant.local:8123"}
    assert list(ha.announced(told, ["192.168.1.20"], 8123, "Home._home-assistant._tcp.local.")) == ["http://homeassistant.local:8123", "http://192.168.1.20:8123"]
    assert ha.announced({}, ["192.168.1.20"], 8123, "Home._home-assistant._tcp.local.") == {"http://192.168.1.20:8123": "Home (http://192.168.1.20:8123)"}
    assert list(ha.announced({"internal_url": "https://ha.example"}, ["192.168.1.20"], 8123, "Home.x")) == ["https://ha.example"]
    assert ha.announced({"internal_url": "javascript:alert(1)"}, [], 8123, "Home.x") == {}


def check_values():
    assert ha.number("21.50") == 21.5 and ha.number("312") == 312 and ha.number("nan") is None and ha.number("on") is None
    assert ha.nest({"light.desk": True, "sensor.power": 3}) == {"light": {"desk": True}, "sensor": {"power": 3}}
    thin = ha.thinned([(n, n) for n in range(5000)])
    assert len(thin) == 96 and thin[0][1] < 60 and thin[-1][1] > 4940 and ha.thinned([(1, 2)]) == [(1, 2)]
    assert len(ha.thinned([(5, 1)] * 200)) == 1
    from PIL import Image
    big = io.BytesIO()
    Image.effect_noise((1600, 900), 60).save(big, "PNG")
    small = ha.smaller(big.getvalue(), 480)
    assert Image.open(io.BytesIO(small)).size == (480, 270) and len(small) < len(big.getvalue()) / 5
    return big.getvalue()


async def check_problems(fake, url):
    host = Host()
    host.http = aiohttp.ClientSession()
    folder = Path(tempfile.mkdtemp()).resolve()
    authority = pki.Authority(folder)
    authority.ensure()
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(authority.cert, authority.key)

    async def nope(req):
        raise web.HTTPForbidden() if req.path.startswith("/banned") else web.HTTPNotFound()

    async def other(req):
        ws = web.WebSocketResponse()
        await ws.prepare(req)
        await ws.send_json({"hello": "world"})
        await ws.close()
        return ws

    app = web.Application()
    app.router.add_get("/chat/api/websocket", other)
    app.router.add_get("/api/websocket", fake.socket)
    app.router.add_get("/{rest:.*}", nope)
    runner = web.AppRunner(app)
    await runner.setup()
    sites = [web.TCPSite(runner, "127.0.0.1", 0), web.TCPSite(runner, "127.0.0.1", 0, ssl_context=tls)]
    for site in sites:
        await site.start()
    plain, secure = (site._server.sockets[0].getsockname()[1] for site in sites)
    closed = await asyncio.start_server(lambda r, w: w.close(), "127.0.0.1", 0)
    shut = closed.sockets[0].getsockname()[1]
    closed.close()
    await closed.wait_closed()
    try:
        for config, problem, key in (
                ({"url": url, "token": ""}, "auth", "token"), ({"url": url, "token": "a-wrong-token-0000"}, "auth", "token"),
                ({"url": "ftp://home.home", "token": TOKEN}, "address", "url"), ({"url": f"http://127.0.0.1:{shut}", "token": TOKEN}, "off", None),
                ({"url": f"http://127.0.0.1:{plain}/banned", "token": TOKEN}, "banned", None), ({"url": f"http://127.0.0.1:{plain}/shop", "token": TOKEN}, "other", "url"),
                ({"url": f"http://127.0.0.1:{plain}/chat", "token": TOKEN}, "other", "url"), ({"url": f"https://127.0.0.1:{plain}", "token": TOKEN}, "http", "url"),
                ({"url": f"http://127.0.0.1:{secure}", "token": TOKEN}, "https", "url"), ({"url": f"https://127.0.0.1:{secure}", "token": TOKEN}, "cert", "insecure"),
                ({"url": f"https://127.0.0.1:{secure}", "token": TOKEN, "insecure": True}, "ready", None)):
            plugin = ha.HomeAssistant(host, HERE)
            plugin.config = config
            await plugin.start()
            await until(lambda: plugin.problem != "connecting")
            told = plugin.status()
            assert plugin.problem == problem, (config["url"], plugin.problem, problem)
            assert host.state["homeassistant"]["status"] == problem and host.state["homeassistant"]["connected"] is (problem == "ready")
            assert told is None if problem == "ready" else told[0] == "error" and not told[1].startswith("homeassistant.") and (told[2:] or (None,))[0] == key, told
            assert plugin.task.done() is (problem in ("auth", "address"))
            await plugin.stop()
        assert fake.logins.count(False) == 1, "a wrong token is tried once, Home Assistant bans an address that insists"
    finally:
        await host.http.close()
        await runner.cleanup()


async def check_live(plugin, host, fake):
    app = web.Application()
    app.router.add_get("/live", plugin._live)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    live = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}/live?entity=camera.door"
    try:
        async with host.http.get(live) as answer:
            assert answer.status == 200 and answer.headers["Content-Type"].startswith("multipart/x-mixed-replace")
            got = b""
            async for chunk in answer.content.iter_any():
                got += chunk
                if got.count(JPEG) > 2:
                    break
            assert plugin.streams == 1 and TOKEN.encode() not in got and TOKEN not in str(answer.headers)
            assert answer.headers["Content-Security-Policy"] == "sandbox" and answer.headers["X-Content-Type-Options"] == "nosniff"
        await until(lambda: plugin.streams == 0)
        ha.LIVE_LOOK, ha.LIVE_RETRY, fake.quiet, got = 0.05, 0.05, 0.3, b""
        async with host.http.get(live) as answer:
            async for chunk in answer.content.iter_any():
                got += chunk
                if got.count(JPEG) > 4:
                    break
        await until(lambda: plugin.streams == 0)
        fake.quiet = 0
        plugin.streams = 4
        async with host.http.get(live) as answer:
            assert answer.status == 503
        plugin.streams = 0
        async with host.http.get(live.replace("camera.door", "light.desk")) as answer:
            assert answer.status == 404
    finally:
        await runner.cleanup()
    relayed = make_mocked_request("GET", "/p/homeassistant/live?entity=camera.door")
    await refused(web.HTTPNotFound, plugin._live(relayed))


async def check_history(plugin, fake):
    points = (await listed(plugin._history, entity="sensor.power", hours="24"))["points"]
    assert len(points) == 96 and points[0][0] < points[-1][0] and points[-1][1] == 95.3, points[-1]
    before = len(fake.asked)
    assert (await listed(plugin._history, entity="sensor.power", hours="24"))["points"] == points and len(fake.asked) == before, "kept a few minutes"
    fake.statistics = False
    assert (await listed(plugin._history, entity="sensor.noise", hours="3"))["points"] == [[1796119200, 19], [1796119400, 20.46]]
    for eid in ("light.desk", "sensor.missing", ""):
        await refused(web.HTTPNotFound, plugin._history(ask(entity=eid)))
    for hours in range(1, 60):
        await plugin._history(ask(entity="sensor.noise", hours=str(hours)))
    assert len(plugin.graphs) <= 40


async def check_more_devices(plugin, host, fake):
    ids = ("vacuum.robot", "water_heater.boiler", "climate.upstairs", "weather.home", "calendar.family", "cover.shutter", "lawn_mower.garden")
    host.deck = deck(*({"id": f"m{n}", "type": "homeassistant.entity", "entity": eid} for n, eid in enumerate(ids)),
                     {"id": "g", "type": "homeassistant.graph", "entity": "sensor.oven_probe"})
    await plugin.poll()
    recs = ha.Records(host.state)
    assert recs["vacuum.robot"]["battery"] == 76, "the battery is a sensor of its own since Home Assistant 2026"
    await until(lambda: "sensor.robot_battery" in plugin.followed)
    await fake.push("sensor.robot_battery", "75")
    await until(lambda: ha.Records(host.state)["vacuum.robot"]["battery"] == 75)
    assert "sensor.robot_battery" not in plugin.watched
    boiler = recs["water_heater.boiler"]
    assert boiler["on"] and boiler["target"] == 50 and boiler["current"] == 47 and boiler["modes"] == ["eco", "performance"] and boiler["min"] == 40
    assert recs["climate.upstairs"]["low"] == 19 and recs["climate.upstairs"]["high"] == 24 and "target" not in recs["climate.upstairs"]
    assert recs["weather.home"]["icon"] == "moon" and recs["weather.home"]["current"] == 12.4
    assert recs["calendar.family"]["title"] == "Dentist" and recs["calendar.family"]["starts"] == "2026-12-24 09:30:00"
    assert recs["cover.shutter"]["tilt"] is True and recs["lawn_mower.garden"]["on"] is False
    for w, wide, high in (({"type": "homeassistant.graph", "entity": "sensor.oven_probe"}, 1, 1), ({"type": "homeassistant.thermostat", "entity": "water_heater.boiler"}, 3, 1),
                          ({"type": "homeassistant.entity", "entity": "lawn_mower.garden"}, 2, 2), ({"type": "homeassistant.entity", "entity": "weather.home"}, 1, 1)):
        assert plugin.stream_deck(w, wide, high)["faces"], w
    assert plugin.stream_deck({"type": "homeassistant.graph", "entity": "sensor.oven_probe"}, 1, 1)["faces"][0]["text"].startswith("180.5")
    await until(lambda: "weather.home" in plugin.followed)
    await fake.remove("weather.home")
    await until(lambda: "homeassistant_info" in host.state and "weather.home" not in host.state["homeassistant_info"])
    assert await listed(plugin._options, entity="media_player.radio") == [] and "media_player.radio" not in plugin.followed
    fake.states["media_player.radio"]["attributes"]["source_list"] = ["FM"]
    plugin._registry_changed({"data": {"action": "update", "entity_id": "media_player.radio", "changes": {"capabilities": None, "supported_features": 0}}})
    assert plugin.reload is None, "a device that only lists its options again does not read the home again"
    assert [o["value"] for o in await listed(plugin._options, entity="media_player.radio")] == ["source:FM"], "the picker asks for them"
    plugin._registry_changed({"data": {"action": "update", "entity_id": "media_player.radio", "changes": {"capabilities": None, "area_id": None}}})
    first = plugin.reload
    plugin._registry_changed({})
    assert plugin.reload is first and first.when() - asyncio.get_running_loop().time() > 2, "a burst of registry changes reads the home once"


async def main():
    check_addresses()
    noise = check_values()

    fake = FakeHA()
    app = web.Application()
    app.router.add_get("/api/websocket", fake.socket)
    app.router.add_get("/api/camera_proxy/{eid}", fake.picture)
    app.router.add_get("/api/camera_proxy_stream/{eid}", fake.video)
    app.router.add_get("/api/media_player_proxy/{eid}", fake.picture)
    app.router.add_get("/pic/external.png", fake.external)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    url = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
    fake.states["media_player.radio"]["attributes"]["entity_picture"] = f"{url}/pic/external.png"
    await check_problems(fake, url)
    host = Host()
    host.http = aiohttp.ClientSession()
    host.deck = deck()
    state = lambda: host.state["homeassistant"]  # noqa: E731
    part = lambda name: host.state[f"homeassistant_{name}"]  # noqa: E731
    records = lambda: ha.Records(host.state)  # noqa: E731
    shown = lambda: set(part("info"))  # noqa: E731

    log = io.StringIO()
    with contextlib.redirect_stdout(log):
        plugin = ha.HomeAssistant(host, HERE)
        plugin.config = {"url": url, "token": TOKEN, "alarm_code": CODE, "event": "dashhub_notify", "persistent": True}
        await plugin.start()
        await until(lambda: state()["connected"])
        act = lambda: fake.calls[-1]  # noqa: E731

        used = {"light.desk", "light.ceiling", "sensor.power", "todo.shopping", "media_player.tv", "lock.front_door", "alarm_control_panel.home",
                "sensor.living_temp", "sensor.living_humidity", "climate.living", "cover.blind"}
        assert shown() == used == plugin.watched == set(part("entities")[0]) | set(part("values")), shown() ^ used
        await until(lambda: "light.kitchen" in plugin.followed)
        assert set(fake.followed[-1]) == used | {"light.kitchen"}, "only what the pages use, and the lights that are counted"
        assert len(plugin.raw) == len(fake.states) and "sensor.noise" not in json.dumps(host.state)
        s = state()
        assert s["names"]["light"] == {"desk": "Desk lamp", "ceiling": "Ceiling"} and s["lights_on"] == 2
        assert s["on"]["light"] == {"desk": False, "ceiling": True} and s["on"]["lock"]["front_door"] is True
        assert s["brightness"] == {"light": {"desk": 0, "ceiling": 0.502}} and s["state"]["lock"]["front_door"] == "locked"
        assert s["state"]["sensor"] == {"power": 312.5} and "climate" not in s["current"] and part("values")["sensor.living_temp"] == 21.44
        host.editing = True
        await plugin.poll()
        s = state()
        assert s["state"]["sensor"] == {"power": 312.5, "living_temp": 21.44, "living_humidity": 48}, "an open editor offers every device in use"
        assert s["current"]["climate"]["living"] == 19.5 and s["target"]["climate"]["living"] == 21 and s["level"]["cover"]["blind"] == 0.8
        host.editing = False
        await plugin.poll()
        assert "climate" not in state()["current"]
        assert logic.resolve(host.state, "homeassistant.state.sensor.power") == 312.5
        assert logic.render("{homeassistant.state.sensor.power} W", host.state) == "312.5 W"
        assert logic.test(host.state, "homeassistant.on.lock.front_door", "true") and logic.test(host.state, "homeassistant.state.sensor.power", ">", "300")
        assert records()["sensor.power"] == {"name": "Power", "state": 312.5, "on": False, "icon": "bolt", "unit": "W", "cls": "power"}
        assert records()["light.ceiling"]["level"] == 0.502 and records()["light.ceiling"]["color"] and records()["light.ceiling"]["effects"] == ["rainbow"]
        assert records()["climate.living"]["presets"] == ["eco", "comfort"] and records()["cover.blind"]["icon"] == "window"
        assert "10.0.0.9" not in json.dumps(host.state) and TOKEN not in json.dumps(host.state) and CODE not in json.dumps(host.state)

        host.deck = deck({"id": "w9", "type": "homeassistant.entity", "entity": "sensor.noise"})
        await plugin.poll()
        await until(lambda: "sensor.noise" in plugin.followed)
        assert records()["sensor.noise"]["state"] == 41.24 and state()["state"]["sensor"]["noise"] == 41.24
        host.deck = deck()
        await plugin.poll()
        assert "sensor.noise" not in records() and "sensor.noise" not in shown()
        assert json.loads((await plugin._watch(ask(entity="sensor.noise,sensor.missing"))).body) == {"ok": True}
        assert "sensor.noise" in records() and "sensor.missing" not in plugin.asked

        host.sent.clear()
        await fake.push("counter.guests", "3")
        for n in range(15):
            await fake.push("sensor.power", str(400 + n))
        await until(lambda: state()["state"]["sensor"]["power"] == 414 and records()["sensor.power"]["state"] == 414)
        assert len(host.sent) <= 6 and not {"homeassistant_entities", "homeassistant_info", "homeassistant_values"} & set(host.sent), host.sent
        assert plugin.raw["counter.guests"]["state"] == "2", "Home Assistant doesn't send what no page uses"
        host.sent.clear()
        await fake.push("sensor.power", "414.01")
        await until(lambda: plugin.raw["sensor.power"]["state"] == "414.01")
        await asyncio.sleep(2.5)
        assert host.sent == [], host.sent

        await fake.push("light.desk", "on")
        await until(lambda: state()["on"]["light"]["desk"] and state()["lights_on"] == 3)
        await fake.push("light.desk", brightness=255)
        await until(lambda: records()["light.desk"]["level"] == 1)
        await fake.push("light.desk", gone=("brightness",))
        await until(lambda: records()["light.desk"]["level"] == 0)
        assert records()["light.desk"]["name"] == "Desk lamp"

        assert part("rooms") == {"living_room": {"name": "Living room", "lights": ["light.ceiling", "light.desk"], "temp": "sensor.living_temp",
                                                 "humidity": "sensor.living_humidity", "sensors": ["sensor.living_humidity", "sensor.living_temp"],
                                                 "things": ["light.ceiling", "light.desk", "climate.living", "cover.blind", "media_player.tv"],
                                                 "alerts": []}}
        assert records()["light.ceiling"]["area"] == "living_room" and part("meters") == []
        host.deck = deck({"id": "w8", "type": "homeassistant.home"}, {"id": "w9", "type": "homeassistant.energy"})
        await plugin.poll()
        assert set(part("rooms")) == {"kitchen", "living_room"} and part("meters") == ["sensor.power"]
        assert part("rooms")["kitchen"]["temp"] == "sensor.oven_probe" and records()["sensor.oven_probe"]["state"] == 180.5, "the sensor chosen in Home Assistant"
        assert records()["light.kitchen"]["area"] == "kitchen"
        host.deck = deck({"id": "w8", "type": "homeassistant.lights", "area": "kitchen"})
        await plugin.poll()
        assert set(part("rooms")) == {"kitchen", "living_room"} and part("meters") == []
        host.deck = {"pages": [{"id": "p", "widgets": [{"id": "s", "type": "stack", "children": [{"id": "s1", "type": "homeassistant.room", "area": "kitchen"}]}]}]}
        await plugin.poll()
        assert set(part("rooms")) == {"kitchen"}, "a card inside a stack counts"
        host.mirror = SimpleNamespace(server_deck=deck())
        plugin.stale = True
        await plugin.poll()
        assert set(part("rooms")) == {"kitchen", "living_room"} and "todo.shopping" in shown(), "so do the pages of a linked server"
        del host.mirror
        host.deck = deck()
        await plugin.poll()
        assert set(part("rooms")) == {"living_room"}
        areas = [{"value": "kitchen", "label": "Kitchen", "icon": "sofa", "group": "Ground floor"},
                 {"value": "living_room", "label": "Living room", "icon": "sofa", "group": "Ground floor"}]
        assert await listed(plugin._areas) == areas
        assert await listed(plugin._areas, floors="1") == [{"value": "floor:ground", "label": "Ground floor", "icon": "home", "group": "Whole floor"}, *areas]

        assert part("media") == {"media_player.tv": {"title": "Song", "artist": "Band", "album": "Album", "playing": True, "pos": 12, "dur": 200,
                                                     "at": 1796119200.0, "volume": 0.25, "muted": False, "source": "Netflix", "art": True}}

        devices = await listed(plugin._list(None))
        assert {"value": "lock.front_door", "label": "Front door", "icon": "lock", "group": "lock"} in devices
        assert not any(d["value"].startswith(("sensor.", "camera.")) or d["value"] == "switch.hidden" for d in devices)
        assert [x["value"] for x in await listed(plugin._list("light"))] == ["light.ceiling", "light.desk", "light.kitchen"]
        assert [x["value"] for x in await listed(plugin._list(None), d="camera,todo")] == ["camera.door", "todo.shopping"]
        assert "sensor.noise" in [x["value"] for x in await listed(plugin._list(None), all="1")]
        assert [c["value"] for c in await listed(plugin._commands, entity="vacuum.robot")] == ["start", "pause", "stop", "dock", "locate"]
        assert await listed(plugin._commands, entity="sensor.power") == []
        assert [c["value"] for c in await listed(plugin._commands, entity="cover.blind")] == ["open", "close", "stop"]
        assert [c["value"] for c in await listed(plugin._commands, entity="cover.shutter")] == ["open", "close", "stop", "tilt_open", "tilt_close"]
        assert "get_services" not in fake.asked, "a long answer that only two lists need"
        assert await listed(plugin._options, entity="climate.living") == [
            {"value": "mode:off", "label": "off", "group": "Mode"}, {"value": "mode:heat", "label": "heat", "group": "Mode"},
            {"value": "preset:eco", "label": "eco", "group": "Preset"}, {"value": "preset:comfort", "label": "comfort", "group": "Preset"}]
        assert await listed(plugin._notifiers) == [{"value": "notify.mobile_app_phone", "label": "mobile_app_phone"},
                                                   {"value": "notify.kitchen_display", "label": "Kitchen display"}]
        assert await listed(plugin._voices) == [{"value": "tts.piper", "label": "Piper"}, {"value": "tts.google_translate_say", "label": "tts.google_translate_say"}]

        shot = await plugin._camera(ask(entity="camera.door"))
        assert shot.headers["Content-Security-Policy"] == "sandbox" and shot.headers["X-Content-Type-Options"] == "nosniff"
        assert shot.body == JPEG and shot.content_type == "image/jpeg" and fake.seen_auth[-1] == f"Bearer {TOKEN}"
        art = await plugin._art(ask(entity="media_player.tv"))
        assert art.body == PNG and art.content_type == "image/png"
        assert (await plugin._art(ask(entity="media_player.radio"))).body == PNG and fake.external_auth is None
        fake.picture_bytes = noise
        light = await plugin._camera(ask(entity="camera.door", w="480"))
        assert light.content_type == "image/jpeg" and len(light.body) < len(noise) / 5
        fake.picture_bytes, limit, ha.IMAGE_LIMIT = noise, ha.IMAGE_LIMIT, 100_000
        await refused(web.HTTPBadGateway, plugin._camera(ask(entity="camera.door")))
        fake.picture_bytes, ha.IMAGE_LIMIT = JPEG, limit
        for answer in (shot, art, light):
            assert TOKEN not in json.dumps(dict(answer.headers)) and TOKEN.encode() not in answer.body
        for route, eid in ((plugin._camera, "camera.missing"), (plugin._camera, "light.desk"), (plugin._art, "light.desk"), (plugin._art, "media_player.none")):
            await refused(web.HTTPNotFound, route(ask(entity=eid)))
        plugin.config["token"] = "expired"
        assert TOKEN not in str((await refused(web.HTTPBadGateway, plugin._camera(ask(entity="camera.door")))))
        plugin.config["token"] = TOKEN
        await check_live(plugin, host, fake)
        await check_history(plugin, fake)

        fake.calls.clear()
        await plugin.light("light.ceiling")
        await until(lambda: state()["on"]["light"]["ceiling"] is False)
        await plugin.light("light.ceiling", mode="on")
        await plugin.scene("scene.movie")
        await plugin.script("script.goodnight")
        await plugin.brightness(value=0.4, light="light.ceiling")
        await plugin.brightness(value=0, light="light.ceiling")
        await plugin.color("light.ceiling", color="#ff8800", level=60)
        await plugin.color("light.desk", kind="white", kelvin=2700)
        await refused(ValueError, plugin.color("light.desk", color="#00ff00"))
        assert fake.calls == [("light", "toggle", "light.ceiling", None), ("light", "turn_on", "light.ceiling", None),
                              ("scene", "turn_on", "scene.movie", None), ("script", "turn_on", "script.goodnight", None),
                              ("light", "turn_on", "light.ceiling", {"brightness_pct": 40}), ("light", "turn_off", "light.ceiling", None),
                              ("light", "turn_on", "light.ceiling", {"brightness_pct": 60, "rgb_color": [255, 136, 0]}),
                              ("light", "turn_on", "light.desk", {"color_temp_kelvin": 2700})]
        for call, eid in ((plugin.light, "lock.front_door"), (plugin.light, "light.missing"), (plugin.light, "")):
            await refused(ValueError, call(eid))

        fake.calls.clear()
        for eid, value in (("cover.blind", 0.3), ("valve.garden", 0.5), ("fan.bedroom", 0.5), ("fan.bedroom", 0), ("media_player.tv", 0.4),
                           ("climate.living", 0.5), ("input_number.delay", 0.34), ("number.offset", 0.26), ("humidifier.bedroom", 0.5), ("light.desk", 1)):
            await plugin.level(value=value, entity=eid)
        await plugin.set_level("cover.blind", percent=75)
        await plugin.level_tap("media_player.tv")
        assert fake.calls == [("cover", "set_cover_position", "cover.blind", {"position": 30}), ("valve", "set_valve_position", "valve.garden", {"position": 50}),
                              ("fan", "set_percentage", "fan.bedroom", {"percentage": 50}), ("fan", "turn_off", "fan.bedroom", None),
                              ("media_player", "volume_set", "media_player.tv", {"volume_level": 0.4}),
                              ("climate", "set_temperature", "climate.living", {"temperature": 21}),
                              ("input_number", "set_value", "input_number.delay", {"value": 3}), ("number", "set_value", "number.offset", {"value": 0.5}),
                              ("humidifier", "set_humidity", "humidifier.bedroom", {"humidity": 55}), ("light", "turn_on", "light.desk", {"brightness_pct": 100}),
                              ("cover", "set_cover_position", "cover.blind", {"position": 75}),
                              ("media_player", "volume_mute", "media_player.tv", {"is_volume_muted": True})]
        assert "Heater" in await refused(ValueError, plugin.level(value=0.5, entity="switch.heater"))
        assert "Garage" in await refused(ValueError, plugin.level(value=0.5, entity="cover.garage"))

        fake.calls.clear()
        await plugin.entity("lock.front_door")
        await until(lambda: state()["on"]["lock"]["front_door"] is False)
        assert records()["lock.front_door"]["icon"] == "lock-open" and logic.test(host.state, "homeassistant.on.lock.front_door", "false")
        await plugin.entity("alarm_control_panel.home")
        await plugin.entity("script.goodnight", mode="on")
        await plugin.entity("vacuum.robot")
        await plugin.entity("cover.garage")
        await plugin.entity("switch.heater", mode="off")
        await plugin.entity("lawn_mower.garden")
        assert fake.calls == [("lock", "unlock", "lock.front_door", None), ("alarm_control_panel", "alarm_disarm", "alarm_control_panel.home", {"code": CODE}),
                              ("script", "turn_on", "script.goodnight", None), ("vacuum", "start", "vacuum.robot", None),
                              ("cover", "open_cover", "cover.garage", None), ("homeassistant", "turn_off", "switch.heater", None),
                              ("lawn_mower", "start_mowing", "lawn_mower.garden", None)]
        assert "Power" in await refused(ValueError, plugin.entity("sensor.power"))

        fake.calls.clear()
        wanted = []
        for eid, commands in (("cover.blind", {"stop": "stop_cover"}), ("cover.shutter", {"tilt_open": "open_cover_tilt", "tilt_close": "close_cover_tilt"}),
                              ("lawn_mower.garden", {"pause": "pause", "dock": "dock"}), ("valve.garden", {"close": "close_valve"}),
                              ("vacuum.robot", {"start": "start", "pause": "pause", "dock": "return_to_base", "locate": "locate"}),
                              ("media_player.tv", {"play": "media_play", "pause": "media_pause", "next": "media_next_track",
                                                   "previous": "media_previous_track", "stop": "media_stop"}),
                              ("automation.morning", {"trigger": "trigger"}), ("counter.guests", {"increment": "increment", "decrement": "decrement", "reset": "reset"}),
                              ("timer.oven", {"start": "start", "pause": "pause", "cancel": "cancel"}), ("button.restart", {"press": "press"}),
                              ("update.core", {"install": "install"}), ("lock.front_door", {"open": "open"})):
            for name, service in commands.items():
                await plugin.command(eid, name)
                wanted.append((eid.split(".")[0], service, eid, None))
        for name in ("arm_home", "arm_away", "arm_vacation", "disarm"):
            await plugin.command("alarm_control_panel.home", name)
            wanted.append(("alarm_control_panel", f"alarm_{name}", "alarm_control_panel.home", {"code": CODE}))
        await plugin.command("media_player.tv", "mute")
        assert fake.calls == wanted + [("media_player", "volume_mute", "media_player.tv", {"is_volume_muted": True})]
        await plugin.seek("media_player.tv", 42.44)
        assert fake.calls[-1] == ("media_player", "media_seek", "media_player.tv", {"seek_position": 42.4})
        await refused(ValueError, plugin.command("cover.blind", "locate"))
        await refused(ValueError, plugin.command("cover.blind", ""))
        said = await refused(RuntimeError, plugin.command("alarm_control_panel.home", "arm_night"))
        assert said.startswith("Home Assistant refused: Invalid code") and CODE not in said and TOKEN not in said

        fake.calls.clear()
        for eid, option in (("input_select.mode", "option:Night"), ("select.profile", "B"), ("climate.living", "mode:off"), ("climate.living", "preset:eco"),
                            ("climate.living", "eco"), ("fan.bedroom", "preset:sleep"), ("media_player.tv", "source:HDMI 1"), ("light.ceiling", "effect:rainbow")):
            await plugin.option(eid, option)
        await plugin.temperature("climate.living", value=22)
        await plugin.temperature("climate.living", kind="step", value=0.5)
        await plugin.temperature("climate.living", kind="step", value=-0.5)
        await plugin.temperature("climate.living", value=90)
        assert fake.calls == [("input_select", "select_option", "input_select.mode", {"option": "Night"}), ("select", "select_option", "select.profile", {"option": "B"}),
                              ("climate", "set_hvac_mode", "climate.living", {"hvac_mode": "off"}), ("climate", "set_preset_mode", "climate.living", {"preset_mode": "eco"}),
                              ("climate", "set_preset_mode", "climate.living", {"preset_mode": "eco"}), ("fan", "set_preset_mode", "fan.bedroom", {"preset_mode": "sleep"}),
                              ("media_player", "select_source", "media_player.tv", {"source": "HDMI 1"}), ("light", "turn_on", "light.ceiling", {"effect": "rainbow"}),
                              ("climate", "set_temperature", "climate.living", {"temperature": 22}), ("climate", "set_temperature", "climate.living", {"temperature": 21.5}),
                              ("climate", "set_temperature", "climate.living", {"temperature": 20.5}), ("climate", "set_temperature", "climate.living", {"temperature": 35})]
        fake.calls.clear()
        await plugin.temperature("climate.upstairs", kind="step", value=2)
        await plugin.temperature("water_heater.boiler", value=55)
        await plugin.option("water_heater.boiler", "mode:performance")
        assert fake.calls == [("climate", "set_temperature", "climate.upstairs", {"target_temp_low": 21, "target_temp_high": 25}),
                              ("water_heater", "set_temperature", "water_heater.boiler", {"temperature": 55}),
                              ("water_heater", "set_operation_mode", "water_heater.boiler", {"operation_mode": "performance"})]
        assert "Dusk" in await refused(ValueError, plugin.option("input_select.mode", "option:Dusk"))
        await refused(ValueError, plugin.option("switch.heater", "x"))
        await refused(ValueError, plugin.temperature("climate.living", value="warm"))
        await refused(ValueError, plugin.temperature("light.desk", value=20))

        fake.calls.clear()
        await plugin.send_notification("notify.mobile_app_phone", "Laundry", "The wash is done")
        await plugin.send_notification("notify.kitchen_display", "", "Dinner")
        await plugin.speak("media_player.tv", "Dinner is ready")
        await plugin.speak("media_player.tv", "Dinner is ready", engine="tts.google_translate_say")
        await plugin.area("living_room", what="lights", mode="off")
        await plugin.area("living_room", what="all")
        await plugin.area("kitchen", what="lights")
        await plugin.area("floor:ground", mode="on")
        assert fake.calls == [("notify", "mobile_app_phone", None, {"message": "The wash is done", "title": "Laundry"}),
                              ("notify", "send_message", "notify.kitchen_display", {"message": "Dinner"}),
                              ("tts", "speak", "tts.piper", {"media_player_entity_id": "media_player.tv", "message": "Dinner is ready"}),
                              ("tts", "google_translate_say", "media_player.tv", {"message": "Dinner is ready"}),
                              ("light", "turn_off", ["light.ceiling", "light.desk"], None),
                              ("homeassistant", "turn_off", ["light.ceiling", "light.desk"], None), ("light", "turn_off", ["light.kitchen"], None),
                              ("light", "turn_on", ["light.ceiling", "light.desk", "light.kitchen"], None)]
        for bad in (plugin.send_notification("", "", "x"), plugin.send_notification("notify.mobile_app_phone", "x", " "), plugin.speak("media_player.tv", ""),
                    plugin.speak("media_player.tv", "x", engine="tts.none"), plugin.speak("light.desk", "x"), plugin.area(""), plugin.area("garden"), plugin.area("floor:attic")):
            await refused(ValueError, bad)
        fake.calls.clear()
        await plugin.area_lights("living_room", percent=140)
        await plugin.area_lights("living_room", color="#ff0000")
        await plugin.oscillate("fan.bedroom", on=True)
        assert fake.calls == [("light", "turn_on", ["light.ceiling", "light.desk"], {"brightness_pct": 100}),
                              ("light", "turn_on", ["light.ceiling"], {"rgb_color": [255, 0, 0]}),
                              ("fan", "oscillate", "fan.bedroom", {"oscillating": True})], "a room color skips the lights that take none"
        for bad in (plugin.area_lights(""), plugin.area_lights("living_room", color="nope"), plugin.oscillate("light.desk")):
            await refused(ValueError, bad)
        host.banners.clear()
        await plugin.assist("turn off the lights")
        assert act() == ("conversation", "process", None, {"text": "turn off the lights"}) and host.banners == [("turn off the lights", "Turned off the lights")]
        assert part("feed")[-1]["icon"] == "chat" and part("feed")[-1]["body"] == "Turned off the lights"
        await refused(ValueError, plugin.assist(" "))
        await plugin.event("dashhub_scene", '{"room": "office"}')
        await plugin.event("dashhub_ping")
        assert fake.events == [("dashhub_scene", {"room": "office"}), ("dashhub_ping", None)]
        await refused(ValueError, plugin.event(""))
        await refused(ValueError, plugin.event("x", "[1]"))

        await until(lambda: "todo.shopping" in part("todo"))
        assert part("todo") == {"todo.shopping": [{"uid": "u1", "summary": "Milk", "done": False}, {"uid": "u2", "summary": "Eggs", "done": True}]}
        await plugin.todo_add("todo.shopping", " Bread ")
        assert ("todo", "add_item", "todo.shopping", {"item": "Bread"}) in fake.calls
        await plugin.todo_check("todo.shopping", "u1", True)
        assert ("todo", "update_item", "todo.shopping", {"item": "u1", "status": "completed"}) in fake.calls
        await until(lambda: [i["done"] for i in part("todo")["todo.shopping"]] == [True, True, False])
        fake.todo[2]["due"] = "2026-12-24"
        await plugin.todo_check("todo.shopping", "u2", False)
        await until(lambda: part("todo")["todo.shopping"][2].get("due") == "2026-12-24")
        await refused(ValueError, plugin.todo_add("todo.shopping", ""))
        await refused(ValueError, plugin.todo_add("light.desk", "x"))

        fake.calls.clear()
        await plugin.service("media_player.volume_set", "media_player.tv", '{"volume_level": 0.3}')
        await plugin.service("homeassistant.restart")
        await plugin.service("light.turn_off", "light.desk", entities=[{"value": "light.ceiling", "label": "Ceiling"}], area="kitchen")
        assert fake.calls == [("media_player", "volume_set", "media_player.tv", {"volume_level": 0.3}), ("homeassistant", "restart", None, None),
                              ("light", "turn_off", ["light.desk", "light.ceiling"], None, "kitchen")]
        for bad in (("nodot",), ("light.turn_on", "", "{nope")):
            await refused(ValueError, plugin.service(*bad))

        await check_more_devices(plugin, host, fake)
        host.deck = deck()
        await plugin.poll()

        host.banners.clear()
        host.opens.clear()
        for data in ({"title": "Doorbell", "message": "Someone is at the door", "camera": "camera.door"}, {"message": "Wash done", "camera": "camera.none"}, {}):
            await fake.send({"id": fake.subs["dashhub_notify"], "type": "event", "event": {"event_type": "dashhub_notify", "data": data}})
        await fake.send({"id": fake.subs["persistent"], "type": "event", "event": {"type": "current", "notifications": {"old": {"title": "Old", "message": "x"}}}})
        await fake.send({"id": fake.subs["persistent"], "type": "event", "event": {"type": "added", "notifications": {"n1": {
            "notification_id": "n1", "title": "Update", "message": "Core 2026.12 is ready"}}}})
        await until(lambda: len(host.banners) == 3)
        assert host.banners == [("Doorbell", "Someone is at the door"), ("Wash done", ""), ("Update", "Core 2026.12 is ready")]
        assert host.opens == [{"plugin": "homeassistant", "params": {"camera": "camera.door"}}, None, None], "a tap on the doorbell opens its camera"
        assert [(i["icon"], i["title"]) for i in part("feed")[-3:]] == [("bell", "Doorbell"), ("bell", "Wash done"), ("bell", "Update")]

        await fake.drop()
        await until(lambda: not state()["connected"])
        assert state()["on"] == {} and state()["lights_on"] is None and shown() == set() and part("rooms") == {} and part("media") == {}
        assert part("entities") == [{}] and part("values") == {} and part("fresh") == {} and part("todo") == {}
        await refused(RuntimeError, plugin.light("light.desk"))
        await refused(RuntimeError, plugin.command("vacuum.robot", "start"))
        await refused(web.HTTPNotFound, plugin._camera(ask(entity="camera.door")))
        fake.booting = True
        await until(lambda: state()["connected"], seconds=15)
        assert state()["on"]["light"]["desk"] is True and used <= shown() and "living_room" in part("rooms")
        assert plugin.starting
        lit = state()["lights_on"]
        fake.states["light.late"] = entity("light.late", "on", "Late lamp", supported_color_modes=["onoff"])
        fake.booting = False
        await plugin.poll()
        assert not plugin.starting and state()["lights_on"] == lit + 1, "devices that load while Home Assistant starts are picked up"
        await plugin.stop()
    assert TOKEN not in log.getvalue() and CODE not in log.getvalue()
    assert TOKEN not in json.dumps(host.state) and CODE not in json.dumps(host.state)
    await host.http.close()
    await runner.cleanup()


def check_deck():
    plugin = ha.HomeAssistant(__import__("types").SimpleNamespace(state={"homeassistant": {"connected": True}, "homeassistant_entities": [{"light.a": {"on": True, "level": 0.5, "dim": True}}],
                                                        "homeassistant_info": {"light.a": {"name": "A"}}}, settings={"port": 1}), HERE)
    deck = plugin.stream_deck({"type": "homeassistant.lights", "entities": ["light.a"]}, 1, 1)
    assert deck["more"] and deck["faces"][1]["slide"] == {"at": 0.5, "do": {"do": "homeassistant.set_level", "entity": "light.a"}, "key": "percent", "most": 100}

check_deck()
asyncio.run(main())
print("homeassistant: ok")

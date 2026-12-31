import asyncio
import importlib.util
import json
import os
import sys
import tempfile
import types
from datetime import datetime, timezone
from pathlib import Path

from aiohttp import WSCloseCode, web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("streamlabs_plugin", HERE / "plugin.py")
sl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sl)
from dashhub.extensions.usage import Usage  # noqa: E402

TOKEN = "t0ken"
SOCKET_TOKEN = "s0cket-secret"
SCENES = [{"id": "scene_a", "name": "Starting"}, {"id": "scene_b", "name": "Live"}]
COLLECTIONS = [{"id": "col_a", "name": "Main"}, {"id": "col_b", "name": "Videos"}]
MIC = "wasapi_input_capture_1"
DESK = "wasapi_output_capture_1"
SUBSCRIPTIONS = ("sceneSwitched", "sceneAdded", "sceneRemoved", "itemAdded", "itemRemoved", "itemUpdated", "streamingStatusChange",
                 "recordingStatusChange", "replayBufferStatusChange", "sourceUpdated", "audioSourceUpdated", "studioModeChanged",
                 "collectionSwitched", "runningChanged", "installStatusChanged", "latestRecordingPath", "filterAdded", "filterRemoved", "filterUpdated")
now, wall = [1000.0], [1_800_000_000.0]
sl.time = types.SimpleNamespace(monotonic=lambda: now[0], time=lambda: wall[0])


def iso(seconds_ago):
    return datetime.fromtimestamp(wall[0] - seconds_ago, timezone.utc).isoformat().replace("+00:00", "Z")


class FakeStreamlabs:
    def __init__(self):
        self.active, self.streaming, self.recording = "scene_b", "offline", "offline"
        self.muted = {MIC: False, DESK: False}
        self.volume = {MIC: 1.0, DESK: 1.0}
        self.visible = {"cam": True}
        self.replay, self.studio, self.transitions = "offline", False, 0
        self.sockets = set()
        self.toggled_stream = 0
        self.saved = False
        self.nested = True
        self.collection = "col_a"
        self.camera = {"running": False, "outputType": 3, "outputSelection": "", "installStatus": "notPresent"}
        self.stats = {"CPU": 12.34, "bandwidth": None, "frameRate": 30.0, "numberDroppedFrames": 0, "percentageDroppedFrames": 0}
        self.texts, self.refreshed, self.opened = {}, [], []
        self.monitoring = {MIC: 0, DESK: 0}
        self.gain = {"name": "Gain", "type": "gain_filter", "visible": True, "settings": {"db": 0, "kept": 1}}
        self.splits, self.markers, self.shots, self.newer = 0, [], 0, False

    async def handler(self, req):
        ws = web.WebSocketResponse()
        await ws.prepare(req)
        authed = False
        self.sockets.add(ws)
        try:
            async for msg in ws:
                for line in msg.data.splitlines():
                    d = json.loads(line)
                    method, resource, args = d["method"], d["params"]["resource"], d["params"].get("args") or []
                    if method == "auth":
                        authed = args == [TOKEN]
                        reply = {"result": True} if authed else {"error": {"code": -32600, "message": "Invalid token"}}
                    elif not authed:
                        reply = {"error": {"code": -32600, "message": "Authorization required"}}
                    elif method == "takeScreenshot" and not self.newer:
                        reply = {"error": {"code": -32601, "message": "Method not found"}}
                    else:
                        reply = {"result": await self.answer(method, resource, args)}
                    await ws.send_str(json.dumps({"jsonrpc": "2.0", "id": d["id"], **reply}) + "\n")
        finally:
            self.sockets.discard(ws)
        return ws

    def audio(self):
        return [{"_type": "HELPER", "name": "Mic/Aux", "sourceId": MIC, "muted": self.muted[MIC], "monitoringType": self.monitoring[MIC], "fader": {"deflection": self.volume[MIC]}},
                {"_type": "HELPER", "name": "Desktop Audio", "sourceId": DESK, "muted": self.muted[DESK], "monitoringType": self.monitoring[DESK], "fader": {"deflection": self.volume[DESK]}}]

    def item(self):
        return {"resourceId": 'SceneItem["scene_b", "i1", "cam"]', "sceneId": "scene_b", "sceneItemId": "i1", "sourceId": "cam",
                "name": "Camera", "sceneNodeType": "item", "visible": self.visible["cam"]}

    def model(self):
        if self.nested:
            return {"status": {"horizontal": {
                "streaming": self.streaming, "streamingTime": iso(3725), "recording": self.recording, "recordingTime": iso(65),
                "replayBuffer": self.replay, "replayBufferTime": iso(0)}, "vertical": {}}}
        return {"streamingStatus": self.streaming, "streamingStatusTime": iso(10), "recordingStatus": self.recording,
                "recordingStatusTime": iso(3725), "replayBufferStatus": self.replay, "replayBufferStatusTime": iso(0)}

    async def answer(self, method, resource, args):
        if resource == "ScenesService" and method == "getScenes":
            return SCENES
        if method == "activeSceneId":
            return self.active
        if resource == "SourceFiltersService" and method == "getFilters":
            return [self.gain] if args[0] == MIC else []
        if resource == "SourceFiltersService" and method == "setVisibility":
            assert args[:2] == [MIC, "Gain"], args
            self.gain = {**self.gain, "visible": args[2]}
            await self.event("SourceFiltersService.filterUpdated", {"sourceId": MIC, **self.gain})
            return True
        if resource == "SourceFiltersService" and method == "setSettings":
            assert args[:2] == [MIC, "Gain"], args
            self.gain = {**self.gain, "settings": args[2]}
            return None
        if resource.startswith("AudioSource[") and method == "setSettings":
            source = resource.split('"')[1]
            self.monitoring[source] = args[0]["monitoringType"]
            await self.event("AudioService.audioSourceUpdated", {"sourceId": source, "muted": self.muted[source], "monitoringType": self.monitoring[source],
                                                                 "fader": {"deflection": self.volume[source]}})
            return None
        if method == "splitFile":
            self.splits += 1
            return None
        if method == "addMarker":
            self.markers.append(args[0])
            return None
        if method == "takeScreenshot":
            self.shots += 1
            return None
        if method == "getSourcesForCurrentScene":
            return self.audio()
        if method == "getSources":
            return [{"sourceId": "text_1", "name": "Title", "type": "text_gdiplus", "resourceId": 'Source["text_1"]'},
                    {"sourceId": "browser_1", "name": "Alerts", "type": "browser_source"},
                    {"sourceId": MIC, "name": "Mic/Aux", "type": "wasapi_input_capture"}]
        if method == "updateSettings":
            self.texts[resource] = args[0]
            return None
        if method == "refresh":
            self.refreshed.append(resource)
            return None
        if method == "showSourceProperties":
            self.opened.append(args[0])
            return None
        if method == "collections":
            return COLLECTIONS
        if method == "activeCollection":
            return next(c for c in COLLECTIONS if c["id"] == self.collection)
        if method == "load":
            self.collection = args[0]
            await self.event("SceneCollectionsService.collectionSwitched", next(c for c in COLLECTIONS if c["id"] == args[0]))
            return None
        if method == "getModel" and resource == "TransitionsService":
            return {"studioMode": self.studio}
        if method == "getModel" and resource == "PerformanceService":
            return self.stats
        if method == "getModel":
            return self.model()
        if method == "getItems":
            return [self.item(), {"name": "Group", "sceneNodeType": "folder"}] if resource == 'Scene["scene_b"]' else []
        if method == "setVisibility":
            self.visible["cam"] = args[0]
            await self.event("ScenesService.itemUpdated", self.item())
            return None
        if method == "setDeflection":
            source = resource.split('"')[1]
            self.volume[source] = args[0]
            await self.event("AudioService.audioSourceUpdated", {"sourceId": source, "muted": self.muted[source], "fader": {"deflection": args[0]}})
            return None
        if method in ("startReplayBuffer", "stopReplayBuffer"):
            self.replay = "running" if method == "startReplayBuffer" else "offline"
            await self.event("StreamingService.replayBufferStatusChange", self.replay)
            return None
        if resource == "VirtualWebcamService" and method == "state":
            return self.camera
        if resource == "VirtualWebcamService" and method in ("start", "stop"):
            self.camera["running"] = method == "start"
            await self.event("VirtualWebcamService.runningChanged", self.camera["running"])
            return None
        if method == "saveReplay":
            self.saved = True
            return None
        if method in ("enableStudioMode", "disableStudioMode"):
            self.studio = method == "enableStudioMode"
            await self.event("TransitionsService.studioModeChanged", self.studio)
            return None
        if method == "executeStudioModeTransition":
            self.transitions += 1
            return True
        if method == "makeSceneActive":
            self.active = args[0]
            await self.event("ScenesService.sceneSwitched", next(s for s in SCENES if s["id"] == args[0]))
            return True
        if method == "setMuted":
            source = resource.split('"')[1]
            self.muted[source] = args[0]
            await self.mute_event(source)
            return None
        if method == "toggleRecording":
            self.recording = "offline" if self.recording == "recording" else "recording"
            await self.event("StreamingService.recordingStatusChange", self.recording)
            if self.recording == "offline":
                await self.event("StreamingService.latestRecordingPath", "C:\\Videos\\take 1.mp4")
            return None
        if method == "toggleStreaming":
            self.toggled_stream += 1
            return None
        if method in SUBSCRIPTIONS:
            return {"_type": "SUBSCRIPTION", "resourceId": f"{resource}.{method}", "emitter": "STREAM"}
        raise AssertionError(f"unexpected {resource}.{method}")

    async def event(self, resource_id, data):
        for ws in list(self.sockets):
            await ws.send_str(json.dumps({"id": None, "result": {"_type": "EVENT", "resourceId": resource_id, "emitter": "STREAM", "data": data}, "jsonrpc": "2.0"}) + "\n")

    async def mute_event(self, source):
        name = "Mic/Aux" if source == MIC else "Desktop Audio"
        await self.event("SourcesService.sourceUpdated", {"sourceId": source, "name": name, "audio": True, "muted": self.muted[source]})

    async def drop(self):
        for ws in list(self.sockets):
            await ws.close(code=WSCloseCode.GOING_AWAY)


class FakeSocket:
    def __init__(self):
        self.sockets, self.asked, self.only = set(), [], None
        self.pings = self.pongs = 0

    async def handler(self, req):
        eio = int(req.query["EIO"])
        self.asked.append(eio)
        if self.only and eio != self.only:
            return web.json_response({"code": 5, "message": "Unsupported protocol version"}, status=400)
        ws = web.WebSocketResponse()
        await ws.prepare(req)
        await ws.send_str("0" + json.dumps({"sid": "abc", "upgrades": [], "pingInterval": 150, "pingTimeout": 600}))
        known = req.query.get("token") == SOCKET_TOKEN
        if eio == 4:
            assert await ws.receive_str() == "40"
            await ws.send_str('40{"sid":"def"}' if known else '44{"message":"Authentication error"}')
        else:
            await ws.send_str("40" if known else '44"Authentication error"')
        if known:
            self.sockets.add(ws)
        beat = asyncio.create_task(self.beat(ws)) if eio == 4 else None
        try:
            async for msg in ws:
                if msg.data == "2":
                    self.pings += 1
                    await ws.send_str("3")
                elif msg.data == "3":
                    self.pongs += 1
        finally:
            self.sockets.discard(ws)
            if beat:
                beat.cancel()
        return ws

    @staticmethod
    async def beat(ws):
        while True:
            await asyncio.sleep(0.15)
            await ws.send_str("2")

    async def emit(self, kind, where, *messages, name="event"):
        for ws in list(self.sockets):
            await ws.send_str("42" + json.dumps([name, {"type": kind, "message": list(messages), **({"for": where} if where else {})}]))

    async def drop(self):
        for ws in list(self.sockets):
            await ws.close(code=WSCloseCode.GOING_AWAY)


async def monitor(plugin, fake, state):
    sl.sys = types.SimpleNamespace(platform="win32")
    sl.virtualcam = types.SimpleNamespace(picture=lambda width: b"%d wide" % width)
    screen = types.SimpleNamespace(query={"w": "640", "every": "33"})
    plugin._publish()
    assert state()["camera"] == "missing" and state()["virtualcam"] is False
    for call, error in ((plugin.virtualcam("start"), RuntimeError), (plugin.shot_route(screen), web.HTTPServiceUnavailable)):
        try:
            await call
        except error:
            continue
        raise AssertionError("the camera is not installed")
    await fake.event("VirtualWebcamService.installStatusChanged", "installed")
    await until(lambda: state()["camera"] == "off")
    await plugin.virtualcam("start")
    await until(lambda: state()["camera"] == "on" and state()["virtualcam"])
    shot = await plugin.shot_route(screen)
    assert shot.body == b"640 wide" and shot.content_type == "image/jpeg"
    await plugin.virtualcam("toggle")
    await until(lambda: state()["camera"] == "off" and not fake.camera["running"])
    for sl.sys.platform, plugin.config["host"] in (("linux", "127.0.0.1"), ("win32", "192.168.1.20")):
        assert plugin._camera() == "elsewhere", "the camera is only on this Windows PC"
    plugin.config["host"] = "127.0.0.1"


class Host:
    def __init__(self):
        self.state, self.data, self.banners, self.ran = {}, Path(os.environ["DASHHUB_DATA"]), [], []

    async def run(self, actions):
        self.ran += actions

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass

    def notify(self, app, title, body="", sticky=False, **_):
        self.banners.append(title)


async def until(check, seconds=5):
    for _ in range(int(seconds * 20)):
        if check():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("timed out")


async def fails(call, kind=RuntimeError, said=""):
    try:
        await call
    except kind as e:
        assert said.lower() in str(e).lower(), str(e)
        return
    raise AssertionError("did not fail")


async def listed(plugin, name, **query):
    handler = next(h for _, n, h in plugin.routes() if n == name)
    return [o["value"] for o in json.loads((await handler(types.SimpleNamespace(query=query))).body)]


async def main():
    fake, cloud = FakeStreamlabs(), FakeSocket()
    app = web.Application()
    app.router.add_get("/api/websocket", fake.handler)
    app.router.add_get("/socket.io/", cloud.handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    sl.SOCKET = f"ws://127.0.0.1:{port}"
    host = Host()

    def state(part=""):
        return host.state["streamlabs" + part]

    def feed():
        return [(item["title"], item["body"]) for item in state("_feed")]

    async def read():
        now[0] += 2
        wall[0] += 2
        await plugin.poll()
        return state("_stats")

    for token, hint in (("", "paste"), ("nope", "refused")):
        plugin = sl.Streamlabs(host, HERE)
        plugin.config = {"host": "127.0.0.1", "port": port, "token": token}
        await plugin.start()
        await until(lambda: plugin.problem == "auth")
        assert not state()["connected"] and state()["status"] == "auth" and hint in plugin.status().lower()
        assert state()["feed_status"] == "none" and not cloud.asked and state()["needs_token"] is (token == "")
        await plugin.stop()

    plugin = sl.Streamlabs(host, HERE)
    plugin.config = {"host": "127.0.0.1", "port": port, "token": TOKEN, "socket_token": "wrong", "drop_alert": 2}
    await plugin.start()
    await until(lambda: state()["connected"] and state()["feed_status"] == "auth")
    s = state()
    assert s["scene"] == "Live" and s["scenes"] == ["Starting", "Live"] and s["current"] == {"Live": True}
    assert s["streaming"] is False and s["recording"] is False and s["mic"] == "Mic/Aux" and s["mic_muted"] is False
    assert s["collection"] == "Main" and s["collection_on"] == {"Main": True} and s["mixer"] == ["Mic/Aux", "Desktop Audio"]
    assert s["previous"] == "" and s["reconnecting"] is False and "socket api token" in plugin.status().lower()
    await plugin.poll()
    assert state("_time") == {"stream": "00:00", "record": "00:00"}

    await monitor(plugin, fake, state)

    fake.active = "scene_a"
    await fake.event("ScenesService.sceneSwitched", SCENES[0])
    fake.muted[MIC] = True
    await fake.mute_event(MIC)
    await until(lambda: state()["scene"] == "Starting" and state()["mic_muted"] and state()["previous"] == "Live")

    await plugin.previous_scene()
    await until(lambda: state()["scene"] == "Live" and state()["previous"] == "Starting")
    await plugin.scene("Starting")
    await plugin.scene("Live")
    await plugin.mic_action()
    await plugin.record_action("start")
    await until(lambda: state()["scene"] == "Live" and state()["mic_muted"] is False and state()["recording"])
    await plugin.record_action("start")
    await asyncio.sleep(0.2)
    assert state()["recording"] and fake.recording == "recording"
    wall[0] += 65
    await plugin.poll()
    assert state("_time") == {"stream": "00:00", "record": "01:05"}

    assert state()["visible"] == {"Live": {"Camera": True}} and state()["volume"]["Mic/Aux"] == 1.0 and state()["replay"] is False
    await plugin.source("Live", "Camera")
    await plugin.volume(value=0.4, input="Mic/Aux")
    await fails(plugin.save_replay())
    await plugin.replay("start")
    await plugin.studio()
    await until(lambda: state()["visible"]["Live"]["Camera"] is False and state()["volume"]["Mic/Aux"] == 0.4
                and state()["replay"] and state()["studio"])
    await plugin.replay("start")
    await plugin.set_volume(input="Mic/Aux", level=80)
    await plugin.save_replay()
    await plugin.transition()
    await plugin.source("Live", "Camera", mode="show")
    await until(lambda: state()["visible"]["Live"]["Camera"] and fake.saved and fake.transitions == 1 and state()["volume"]["Mic/Aux"] == 0.8)
    await plugin.studio()
    await plugin.replay()
    await until(lambda: state()["studio"] is False and state()["replay"] is False and fake.replay == "offline")
    assert json.loads((await plugin.sources_route(type("R", (), {"query": {"scene": "Live"}})())).body) == [{"value": "Camera", "label": "Camera", "icon": "layers"}]
    await fails(plugin.scene("Nope"), ValueError)

    await plugin.text("Title", "Back soon")
    await plugin.refresh_browser("Alerts")
    await plugin.properties("Title")
    assert fake.texts == {'Source["text_1"]': {"text": "Back soon"}} and fake.refreshed == ['Source["browser_1"]'] and fake.opened == ["text_1"]
    await fails(plugin.text("Nope", "x"), ValueError)
    assert await listed(plugin, "texts") == ["Title"] and await listed(plugin, "browsers") == ["Alerts"]
    assert await listed(plugin, "collections") == ["Main", "Videos"] and await listed(plugin, "all") == ["Title", "Alerts", "Mic/Aux"]

    assert state()["filters"] == {"Mic/Aux": {"Gain": True}} and state()["filter_levels"] == {"Mic/Aux": {"Gain": {"db": 0.5}}}
    assert await listed(plugin, "filtered", levels="1") == ["Mic/Aux"] and await listed(plugin, "filters", source="Mic/Aux") == ["Gain"]
    assert await listed(plugin, "filter_settings", source="Mic/Aux", filter="Gain") == ["db"]
    await plugin.filter("Mic/Aux", "Gain")
    await until(lambda: state()["filters"]["Mic/Aux"]["Gain"] is False)
    await plugin.filter_level(0.75, "Mic/Aux", "Gain", "db")
    assert fake.gain["settings"] == {"db": 15, "kept": 1} and state()["filter_levels"]["Mic/Aux"]["Gain"]["db"] == 0.75, "the other settings are kept"
    await plugin.set_filter_level("Mic/Aux", "Gain", "db", 50)
    assert fake.gain["settings"]["db"] == 0
    await fails(plugin.filter("Mic/Aux", "Nope"), ValueError)
    await fails(plugin.filter_level(1, "Mic/Aux", "Gain", "opacity"), ValueError)
    await plugin.monitoring("Mic/Aux")
    await until(lambda: state()["monitored"] == {"Mic/Aux": True, "Desktop Audio": False} and fake.monitoring[MIC] == 2)
    await plugin.monitoring("Mic/Aux", "monitor")
    await plugin.split()
    await plugin.marker()
    assert fake.monitoring[MIC] == 1 and fake.splits == 1 and fake.markers == ["MARKER_1"]
    await fails(plugin.screenshot(), said="update")
    fake.newer = True
    await plugin.screenshot()
    assert fake.shots == 1

    await fails(plugin.collection("Videos"), said="stop")
    await fails(plugin.collection("Nope"), ValueError)
    begun, ended = [{"do": "a.begin"}], [{"do": "a.end"}]
    await plugin.record_action("start", notify=True, then=begun)
    assert not host.ran and not host.banners, "it is recording already"
    await plugin.record_action("stop", then=begun, **{"else": ended})
    await until(lambda: state()["recording"] is False and feed()[-1] == ("Recording saved", "take 1.mp4"))
    assert host.ran == ended and not host.banners
    await fails(plugin.split())
    await plugin.record_action(notify=True, then=begun)
    await until(lambda: state()["recording"])
    await plugin.record_action(notify=True, then=begun)
    await until(lambda: state()["recording"] is False and len(host.banners) == 2)
    assert host.ran == ended + begun and host.banners == ["Recording started", "Recording saved"]
    host.banners.clear()
    await plugin.collection("Videos")
    await until(lambda: state()["collection_on"] == {"Videos": True})
    await plugin.record_action()
    await until(lambda: state()["recording"])

    stats = await read()
    assert stats == {"cpu": 12.3, "fps": 30, "dropped": 0, "dropped_pct": 0, "bitrate": 0, "dropping": 0, "dropping_now": False}
    await fake.event("StreamingService.streamingStatusChange", "live")
    await until(lambda: state()["streaming"])
    fake.stats.update(bandwidth=5999.6, numberDroppedFrames=30, percentageDroppedFrames=1.26)
    stats = await read()
    assert stats["bitrate"] == 5999 and stats["dropped"] == 30 and stats["dropped_pct"] == 1.3 and stats["dropping"] == 25.0
    assert stats["dropping_now"] is True and feed()[-1][0] == "Streamlabs is dropping frames" and host.banners == ["Streamlabs is dropping frames"]
    assert state("_time")["stream"] == "00:02"
    await read()
    assert len(host.banners) == 1

    usage, before = Usage(types.SimpleNamespace(clients=(), running=(), hub=None, me=None)), dict(host.state)
    host.usage, usage.everything, usage.types, usage.words = usage, False, {"streamlabs.scenes"}, {"streamlabs"}
    now[0] += 60
    fake.stats.update(numberDroppedFrames=90)
    await read()
    assert host.banners == ["Streamlabs is dropping frames"] * 2, "the alert needs no tile"
    assert state("_stats") is before["streamlabs_stats"] and state("_time") is before["streamlabs_time"], "no tile shows the readings"
    usage.words = {"streamlabs_stats"}
    await plugin.poll()
    assert state("_stats")["dropped"] == 90 and state("_time") is before["streamlabs_time"], "a text that names them has them at once"
    usage.types = {"streamlabs.status"}
    await plugin.poll()
    assert state("_time")["stream"] == "00:06", "the first tile has the time at once"
    del host.usage, host.banners[1:]

    await fake.event("StreamingService.streamingStatusChange", "reconnecting")
    await until(lambda: state()["reconnecting"] and state()["streaming"] and feed()[-1][0] == "The stream is reconnecting")
    await fake.event("StreamingService.streamingStatusChange", "live")
    await fake.event("StreamingService.streamingStatusChange", "offline")
    await until(lambda: state()["streaming"] is False and state()["reconnecting"] is False)
    await plugin.poll()
    assert state("_time")["stream"] == "00:00" and host.banners[1:] == ["The stream is reconnecting"]

    plugin.config["socket_token"] = SOCKET_TOKEN
    await plugin.configure()
    await until(lambda: state()["connected"] and state()["feed_status"] == "ready")
    assert plugin.status() is None and cloud.asked[-1] == 3
    host.banners.clear()
    count = len(feed())
    await cloud.emit("follow", "twitch_account", {"name": "Alex", "_id": "a1"})
    await cloud.emit("subscription", "twitch_account", {"name": "Sam", "months": 3, "message": "hello there", "sub_plan": "1000", "_id": "a2"})
    await cloud.emit("donation", "", {"name": "Kim", "amount": "5", "formatted_amount": "$5.00", "message": "gg", "currency": "USD", "_id": "a3"})
    await cloud.emit("subscription", "twitch_account", {"name": "New", "months": 1, "message": None, "_id": "a4"})
    await cloud.emit("resub", "twitch_account", {"name": "Old", "months": 12, "_id": "a5"})
    await cloud.emit("subscription", "twitch_account", {"name": "Lucky", "gifter": "Rich", "months": 1, "_id": "a6"})
    await cloud.emit("bits", "twitch_account", {"name": "Bo", "amount": "250", "message": "cheer250", "_id": "a7"})
    await cloud.emit("raid", "twitch_account", {"name": "Raider", "raiders": 138, "_id": "a8"})
    await cloud.emit("host", "twitch_account", {"name": "Hoster", "viewers": "5", "type": "manual", "_id": "a9"})
    await cloud.emit("superchat", "youtube_account", {"name": "Kappa Lord", "comment": "love the stream", "displayString": "$2.00", "_id": "b1"})
    await cloud.emit("follow", "youtube_account", {"name": "Tuber", "_id": "b2"})
    await cloud.emit("subscription", "youtube_account", {"name": "Member", "months": 3, "_id": "b3"}, {"name": "Fresh", "months": 1, "_id": "b4"})
    await cloud.emit("follow", "twitch_account", {"name": "Alex", "_id": "a1"})
    await cloud.emit("loyalty_store_redemption", "", {"name": "Nobody", "_id": "b5"})
    await cloud.emit("follow", "twitch_account", {"name": "Ghost", "_id": "b6"}, name="other")
    await cloud.emit("subMysteryGift", "twitch_account", {"gifter_display_name": "Santa", "amount": 5, "_id": "b7"})
    await until(lambda: len(feed()) == count + 14)
    assert feed()[count:] == [
        ("Alex followed", ""), ("Sam subscribed for 3 months", "hello there"), ("Kim tipped $5.00", "gg"), ("New subscribed", ""),
        ("Old subscribed for 12 months", ""), ("Rich gifted a sub to Lucky", ""), ("Bo cheered 250 bits", "cheer250"),
        ("Raider raided with 138 viewers", ""), ("Hoster hosted with 5 viewers", ""), ("Kappa Lord sent a $2.00 Super Chat", "love the stream"),
        ("Tuber subscribed on YouTube", ""), ("Member has been a member for 3 months", ""), ("Fresh became a member", ""),
        ("Santa gifted 5 subs", "")]
    assert host.banners == [title for title, _ in feed()[count:]] and state("_feed")[count]["icon"] == "user-add"
    await until(lambda: cloud.pings >= 1)

    plugin.config["banners"] = ["follow"]
    host.banners.clear()
    await cloud.emit("donation", "", {"name": "Quiet", "formatted_amount": "$1.00", "_id": "c1"})
    await cloud.emit("follow", "twitch_account", {"name": "Loud", "_id": "c2"})
    await until(lambda: feed()[-1][0] == "Loud followed")
    assert host.banners == ["Loud followed"] and feed()[-2][0] == "Quiet tipped $1.00"
    plugin.test_event("tip")
    plugin.test_event()
    assert feed()[-2:] == [("DashHub tipped $5.00", "This is a test from DashHub."), ("DashHub followed", "")]
    assert host.banners == ["Loud followed", "DashHub followed"]

    await cloud.drop()
    await until(lambda: state()["feed_status"] != "ready")
    await until(lambda: state()["feed_status"] == "ready" and cloud.sockets, seconds=8)
    await cloud.emit("follow", "twitch_account", {"name": "Back", "_id": "c3"})
    await until(lambda: feed()[-1][0] == "Back followed")

    cloud.only = 4
    await cloud.drop()
    await until(lambda: state()["feed_status"] == "ready" and cloud.asked[-1] == 4 and cloud.sockets, seconds=12)
    await cloud.emit("follow", "twitch_account", {"name": "Four", "_id": "c4"})
    await until(lambda: feed()[-1][0] == "Four followed" and cloud.pongs >= 1)

    everything = json.dumps([host.state, host.banners, plugin.status()])
    assert TOKEN not in everything and SOCKET_TOKEN not in everything and "wrong" not in everything

    fake.nested = False
    await fake.drop()
    await until(lambda: not state()["connected"])
    s = state()
    assert s["streaming"] is None and s["recording"] is None and s["mic_muted"] is None and s["scene"] == "" and s["current"] == {}
    assert s["mixer"] == [] and state("_stats") == {} and state("_time") == {"stream": "", "record": ""} and s["feed_status"] == "ready"
    for act in (plugin.record_action, plugin.stream, plugin.mic_action, plugin.previous_scene, plugin.replay):
        await fails(act())
    await until(lambda: state()["connected"], seconds=8)
    assert state()["scene"] == "Live" and state()["recording"] and state()["collection"] == "Videos"
    await plugin.poll()
    assert state("_time") == {"stream": "00:00", "record": "1:02:05"}

    made = [p["widget"] for p in sl.Streamlabs.presets] + [{"actions": [{"do": f"streamlabs.{k}"}]} for k, (m, _) in plugin.declared("action").items() if m["short"]]
    assert not any(w.get("actions", [{}])[0].get("do") == "streamlabs.stream" for w in made)
    assert fake.toggled_stream == 0
    await plugin.stop()
    await runner.cleanup()


def check_deck():
    plugin = sl.Streamlabs(__import__("types").SimpleNamespace(state={"streamlabs": {"connected": True, "scene": "A", "scenes": ["A", "B", "C"], "mixer": ["Mic", "Desktop"],
                                                "volume": {"Mic": 0.5, "Desktop": 1}, "muted": {}}}, settings={"port": 1}), HERE)
    scenes, mixer = (plugin.stream_deck({"type": f"streamlabs.{kind}"}, 2, 1) for kind in ("scenes", "mixer"))
    assert scenes["more"] and len(scenes["faces"]) == 3 and mixer["more"] and len(mixer["faces"]) == 2
    assert mixer["faces"][0]["slide"] == {"at": 0.5, "do": {"do": "streamlabs.set_volume", "input": "Mic"}, "key": "level", "most": 100}

check_deck()
asyncio.run(main())
print("streamlabs: ok")

import asyncio
import base64
import importlib.util
import json
import os
import sys
import tempfile
import time
import types
from pathlib import Path

from aiohttp import WSCloseCode, web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "apps" / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("obs_plugin", HERE / "plugin.py")
obs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(obs)
from dashhub.extensions.usage import Usage  # noqa: E402

PASSWORD = "hunter2"
PICTURE = b"\xff\xd8 a small picture"
KINDS = {"Mic/Aux": "wasapi_input_capture", "Desktop": "wasapi_output_capture", "Clip": "ffmpeg_source",
         "Title": "text_gdiplus", "Chat box": "browser_source"}
now = [1000.0]
obs.time = obs.shots.time = types.SimpleNamespace(monotonic=lambda: now[0], time=time.time)


class Refuse(Exception):
    def __init__(self, code, comment=None):
        self.code, self.comment = code, comment


class FakeObs:
    def __init__(self):
        self.scene, self.muted, self.streaming, self.recording = "Game", {"Mic/Aux": False, "Desktop": False}, False, False
        self.sockets = set()
        self.started_stream = False
        self.volume = {"Mic/Aux": 1.0, "Desktop": 0.125}
        self.items = {"Game": {"Camera": [1, True], "Overlay": [2, False], "Desktop": [3, True]}, "Chat": {}}
        self.replay, self.vcam, self.studio, self.preview, self.paused = False, False, False, "Chat", False
        self.saved = self.transitions = self.splits = 0
        self.filters = {"Mic/Aux": {"Noise gate": True}}
        self.gate = {"open_threshold": -48}
        self.monitor = {"Mic/Aux": "OBS_MONITORING_TYPE_NONE", "Desktop": "OBS_MONITORING_TYPE_NONE"}
        self.playing = False
        self.transition, self.duration = "Fade", 300
        self.profile, self.collection = "Main", "Stream"
        self.format, self.old = "mkv", False
        self.stats = {"cpuUsage": 3.14159, "memoryUsage": 512.4, "availableDiskSpace": 204800.0, "activeFps": 59.94,
                      "averageFrameRenderTime": 1.234, "renderSkippedFrames": 0, "renderTotalFrames": 1000,
                      "outputSkippedFrames": 0, "outputTotalFrames": 1000}
        self.stream = {"outputBytes": 0, "outputDuration": 0, "outputCongestion": 0.0, "outputSkippedFrames": 0,
                       "outputTotalFrames": 0, "outputReconnecting": False}
        self.record_ms = 0
        self.subscribed = 0
        self.asked, self.hotkeys, self.texts, self.shots, self.pressed, self.opened, self.chapters = [], [], {}, [], [], [], []

    async def handler(self, req):
        ws = web.WebSocketResponse(protocols=("obswebsocket.json",))
        await ws.prepare(req)
        await ws.send_json({"op": 0, "d": {"obsWebSocketVersion": "5.0.0", "rpcVersion": 1,
                                           "authentication": {"challenge": "ch", "salt": "salt"}}})
        hello = await ws.receive_json()
        if hello["d"].get("authentication") != obs.secret(PASSWORD, "salt", "ch"):
            await ws.close(code=4009)
            return ws
        self.subscribed = hello["d"]["eventSubscriptions"]
        await ws.send_json({"op": 2, "d": {"negotiatedRpcVersion": 1}})
        self.sockets.add(ws)
        try:
            async for msg in ws:
                op, d = msg.json()["op"], msg.json()["d"]
                if op == 3:
                    self.subscribed = d["eventSubscriptions"]
                    await ws.send_json({"op": 2, "d": {"negotiatedRpcVersion": 1}})
                    continue
                self.asked.append(d["requestType"])
                try:
                    data, status = await self.answer(d["requestType"], d.get("requestData") or {}), {"result": True, "code": 100}
                except Refuse as e:
                    data, status = {}, {"result": False, "code": e.code, **({"comment": e.comment} if e.comment else {})}
                await ws.send_json({"op": 7, "d": {"requestId": d["requestId"], "requestType": d["requestType"],
                                                   "requestStatus": status, "responseData": data}})
        finally:
            self.sockets.discard(ws)
        return ws

    async def answer(self, kind, data):
        name = data.get("inputName")
        if kind == "GetVersion":
            return {"supportedImageFormats": ["jpg", "png"]}
        if kind == "GetSceneList":
            return {"currentProgramSceneName": self.scene, "scenes": [{"sceneName": "Chat"}, {"sceneName": "Game"}]}
        if kind == "GetSpecialInputs":
            return {"mic1": "Mic/Aux", "mic2": None, "desktop1": None}
        if kind == "GetInputList":
            return {"inputs": [{"inputName": n, "inputKind": k + "_v3", "unversionedInputKind": k} for n, k in KINDS.items()]}
        if kind in ("GetInputMute", "GetInputVolume", "GetInputAudioMonitorType") and name not in self.muted:
            raise Refuse(604, "The specified input does not support audio.")
        if kind == "GetInputMute":
            return {"inputMuted": self.muted[name]}
        if kind == "GetInputVolume":
            return {"inputVolumeMul": self.volume[name]}
        if kind == "GetInputAudioMonitorType":
            return {"monitorType": self.monitor[name]}
        if kind == "SetInputAudioMonitorType":
            self.monitor[name] = data["monitorType"]
            await self.event("InputAudioMonitorTypeChanged", inputName=name, monitorType=data["monitorType"])
        if kind == "GetStats":
            return self.stats
        if kind == "GetStreamStatus":
            return {"outputActive": self.streaming, **self.stream}
        if kind == "GetRecordStatus":
            return {"outputActive": self.recording, "outputPaused": self.paused, "outputDuration": self.record_ms, "outputBytes": 0}
        if kind == "GetSceneItemList":
            return {"sceneItems": [{"sceneItemId": i, "sourceName": n, "sceneItemEnabled": on} for n, (i, on) in self.items[data["sceneName"]].items()]}
        if kind == "GetSourceFilterList":
            return {"filters": [{"filterName": f, "filterEnabled": on, "filterKind": "noise_gate_filter", "filterSettings": self.gate} for f, on in self.filters.get(data["sourceName"], {}).items()]}
        if kind == "SetSourceFilterEnabled":
            self.filters[data["sourceName"]][data["filterName"]] = data["filterEnabled"]
            await self.event("SourceFilterEnableStateChanged", sourceName=data["sourceName"], filterName=data["filterName"],
                             filterEnabled=data["filterEnabled"])
        if kind == "SetSourceFilterSettings":
            self.gate = {**self.gate, **data["filterSettings"]}
            if self.gate["open_threshold"] != -96:
                await self.event("SourceFilterSettingsChanged", sourceName=data["sourceName"], filterName=data["filterName"], filterSettings=self.gate)
        if kind == "GetMediaInputStatus":
            return {"mediaState": "OBS_MEDIA_STATE_PLAYING" if self.playing else "OBS_MEDIA_STATE_PAUSED"}
        if kind == "TriggerMediaInputAction":
            self.playing = data["mediaAction"].endswith(("PLAY", "RESTART"))
            await self.event("MediaInputActionTriggered", inputName=name, mediaAction=data["mediaAction"])
        if kind == "GetSceneTransitionList":
            return {"currentSceneTransitionName": self.transition, "transitions": [
                {"transitionName": "Cut", "transitionFixed": True}, {"transitionName": "Fade", "transitionFixed": False}]}
        if kind == "GetCurrentSceneTransition":
            return {"transitionName": self.transition, "transitionDuration": None if self.transition == "Cut" else self.duration}
        if kind == "SetCurrentSceneTransition":
            self.transition = data["transitionName"]
            await self.event("CurrentSceneTransitionChanged", transitionName=self.transition)
        if kind == "SetCurrentSceneTransitionDuration":
            if self.transition == "Cut":
                raise Refuse(606, "The current transition is fixed.")
            self.duration = data["transitionDuration"]
            await self.event("CurrentSceneTransitionDurationChanged", transitionDuration=self.duration)
        if kind == "GetProfileList":
            return {"currentProfileName": self.profile, "profiles": ["Main", "Recording"]}
        if kind == "SetCurrentProfile":
            self.profile = data["profileName"]
            await self.event("CurrentProfileChanged", profileName=self.profile)
        if kind == "GetSceneCollectionList":
            return {"currentSceneCollectionName": self.collection, "sceneCollections": ["Stream", "Videos"]}
        if kind == "SetCurrentSceneCollection":
            await self.event("CurrentSceneCollectionChanging", sceneCollectionName=self.collection)
            self.collection = data["sceneCollectionName"]
            asyncio.get_running_loop().call_later(0.05, lambda: asyncio.ensure_future(
                self.event("CurrentSceneCollectionChanged", sceneCollectionName=self.collection)))
        if kind == "GetHotkeyList":
            return {"hotkeys": ["OBSBasic.ResetStats", "libobs.mute", "libobs.mute"]}
        if kind == "TriggerHotkeyByName":
            self.hotkeys.append(data["hotkeyName"])
        if kind == "SetInputSettings":
            self.texts[name] = data["inputSettings"]["text"]
        if kind == "GetRecordDirectory":
            return {"recordDirectory": "C:\\Videos"}
        if kind == "SaveSourceScreenshot":
            self.shots.append((data["sourceName"], data["imageFormat"], data["imageFilePath"]))
        if kind == "GetSourceScreenshot":
            self.shots.append((data["sourceName"], data["imageFormat"], data["imageWidth"]))
            return {"imageData": "data:image/jpg;base64," + base64.b64encode(PICTURE).decode()}
        if kind in ("CreateRecordChapter", "SplitRecordFile"):
            if self.old:
                raise Refuse(204, "Your request type is not valid.")
            if not self.recording:
                raise Refuse(501)
            if kind == "SplitRecordFile":
                self.splits += 1
                await self.event("RecordFileChanged", newOutputPath="C:\\Videos\\part 2.mkv")
            elif self.format != "hybrid_mp4":
                raise Refuse(702, "Chapters are not supported by this format.")
            else:
                self.chapters.append(data.get("chapterName"))
        if kind == "PressInputPropertiesButton":
            self.pressed.append((name, data["propertyName"]))
        if kind == "GetMonitorList":
            return {"monitors": [{"monitorIndex": 0, "monitorName": "Main screen"}]}
        if kind in ("OpenVideoMixProjector", "OpenSourceProjector", "OpenInputPropertiesDialog", "OpenInputFiltersDialog"):
            self.opened.append((kind, data.get("videoMixType") or data.get("sourceName") or name, data.get("monitorIndex")))
        if kind == "GetReplayBufferStatus":
            return {"outputActive": self.replay}
        if kind in ("GetVirtualCamStatus", "ToggleVirtualCam"):
            raise Refuse(604, "Not available")
        if kind == "GetStudioModeEnabled":
            return {"studioModeEnabled": self.studio}
        if kind == "GetCurrentPreviewScene":
            return {"currentPreviewSceneName": self.preview}
        if kind == "SetSceneItemEnabled":
            source = next(n for n, (i, _) in self.items[data["sceneName"]].items() if i == data["sceneItemId"])
            self.items[data["sceneName"]][source][1] = data["sceneItemEnabled"]
            await self.event("SceneItemEnableStateChanged", sceneName=data["sceneName"], sceneItemId=data["sceneItemId"],
                             sceneItemEnabled=data["sceneItemEnabled"])
        if kind == "SetInputVolume":
            self.volume[name] = data["inputVolumeMul"]
            await self.event("InputVolumeChanged", inputName=name, inputVolumeMul=data["inputVolumeMul"])
        if kind == "ToggleReplayBuffer":
            self.replay = not self.replay
            await self.event("ReplayBufferStateChanged", outputActive=self.replay)
        if kind == "SaveReplayBuffer":
            self.saved += 1
            await self.event("ReplayBufferSaved", savedReplayPath="C:\\Videos\\Replay 1.mkv")
        if kind == "SetStudioModeEnabled":
            self.studio = data["studioModeEnabled"]
            await self.event("StudioModeStateChanged", studioModeEnabled=self.studio)
        if kind == "SetCurrentPreviewScene":
            self.preview = data["sceneName"]
            await self.event("CurrentPreviewSceneChanged", sceneName=self.preview)
        if kind == "TriggerStudioModeTransition":
            self.transitions += 1
        if kind in ("StartRecord", "StopRecord", "ToggleRecord"):
            on = kind == "StartRecord" or kind == "ToggleRecord" and not self.recording
            await self.output("Record", "STARTED" if on else "STOPPED", **({} if on else {"outputPath": "C:\\Videos\\take 2.mkv"}))
        if kind in ("PauseRecord", "ResumeRecord"):
            self.paused = kind == "PauseRecord"
            await self.output("Record", "PAUSED" if self.paused else "RESUMED")
        if kind == "SetCurrentProgramScene":
            self.scene = data["sceneName"]
            await self.event("CurrentProgramSceneChanged", sceneName=self.scene)
        if kind == "ToggleInputMute":
            self.muted[name] = not self.muted[name]
            await self.event("InputMuteStateChanged", inputName=name, inputMuted=self.muted[name])
        if kind in ("StartStream", "ToggleStream"):
            self.started_stream = True
        return {}

    async def event(self, kind, **data):
        for ws in list(self.sockets):
            await ws.send_json({"op": 5, "d": {"eventType": kind, "eventIntent": 1, "eventData": data}})

    async def output(self, kind, state, **data):
        active = state not in ("STOPPED",)
        if kind == "Record":
            self.recording = active
        else:
            self.streaming = active
        await self.event(f"{kind}StateChanged", outputActive=active, outputState=f"OBS_WEBSOCKET_OUTPUT_{state}", **data)

    async def drop(self):
        for ws in list(self.sockets):
            await ws.close(code=WSCloseCode.GOING_AWAY)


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


class Request:
    def __init__(self, **query):
        self.query = query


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
    return [o["value"] for o in json.loads((await handler(Request(**query))).body)]


async def main():
    fake = FakeObs()
    app = web.Application()
    app.router.add_get("/", fake.handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    host = Host()
    plugin = obs.Obs(host, HERE)

    def state(part=""):
        return host.state["obs" + part]

    async def read():
        now[0] += 2
        await plugin.poll()
        return state("_stats")

    plugin.config = {"host": "127.0.0.1", "port": port, "password": "nope"}
    await plugin.start()
    await until(lambda: plugin.problem == "auth")
    assert not state()["connected"] and state()["status"] == "auth" and plugin.status()[0] == "error" and "password" in plugin.status()[1].lower()
    assert state("_time") == {"stream": "", "record": ""} and state("_stats") == {}
    await plugin.stop()

    plugin = obs.Obs(host, HERE)
    plugin.config = {"host": "127.0.0.1", "port": port, "password": PASSWORD, "drop_alert": 2, "banners": True, "meters": False}
    await plugin.start()
    await until(lambda: state()["connected"])
    s = state()
    assert s["scene"] == "Game" and s["scenes"] == ["Game", "Chat"] and s["current"] == {"Game": True}
    assert s["streaming"] is False and s["recording"] is False and s["mic_muted"] is False and plugin.status() is None
    assert s["inputs"] == ["Mic/Aux", "Desktop"] and s["mixer"] == ["Mic/Aux", "Desktop"] and s["meters"] is False
    assert s["profile"] == "Main" and s["profile_on"] == {"Main": True} and s["collection"] == "Stream"
    assert s["transition"] == "Fade" and s["transition_on"] == {"Fade": True} and s["transition_ms"] == 300
    assert s["filters"] == {"Mic/Aux": {"Noise gate": True}} and s["monitored"] == {"Mic/Aux": False, "Desktop": False}
    assert s["playing"] == {"Clip": False} and s["previous"] == "" and s["reconnecting"] is False

    await fake.event("CurrentProgramSceneChanged", sceneName="Chat")
    await fake.output("Record", "STARTED")
    fake.muted["Mic/Aux"] = True
    await fake.event("InputMuteStateChanged", inputName="Mic/Aux", inputMuted=True)
    await until(lambda: state()["scene"] == "Chat" and state()["recording"] and state()["mic_muted"])
    assert state()["previous"] == "Game" and state()["mixer"] == ["Mic/Aux"]

    await plugin.scene("Game")
    await plugin.mic_action()
    await until(lambda: state()["scene"] == "Game" and state()["mic_muted"] is False)
    await plugin.previous_scene()
    await until(lambda: state()["scene"] == "Chat" and state()["previous"] == "Game")
    await plugin.previous_scene()
    await until(lambda: state()["scene"] == "Game")

    s = state()
    assert s["visible"] == {"Game": {"Camera": True, "Overlay": False, "Desktop": True}} and s["volume"] == {"Mic/Aux": 1.0, "Desktop": 0.5}
    assert s["replay"] is False and s["virtualcam"] is None and s["studio"] is False
    await plugin.source("Game", "Overlay")
    await plugin.volume(value=0.5, input="Desktop")
    await plugin.replay()
    await plugin.pause()
    await plugin.studio()
    await until(lambda: state()["visible"]["Game"]["Overlay"] and state()["volume"]["Desktop"] == 0.5 and fake.volume["Desktop"] == 0.125
                and state()["replay"] and state()["paused"] and state()["studio"])
    await plugin.save_replay()
    await plugin.preview("Game")
    await plugin.transition()
    await until(lambda: state()["previewing"] == {"Game": True} and fake.saved == 1 and fake.transitions == 1)
    await fails(plugin.virtualcam())
    await plugin.studio()
    await plugin.pause()
    await until(lambda: state()["studio"] is False and state()["preview"] == "" and not state()["paused"])
    await plugin.set_volume(input="Desktop", level=100)
    await until(lambda: state()["volume"]["Desktop"] == 1.0)

    await plugin.filter("Mic/Aux", "Noise gate")
    await plugin.monitoring("Desktop")
    await plugin.media("Clip")
    await plugin.set_transition("Fade", 500)
    await until(lambda: state()["filters"]["Mic/Aux"]["Noise gate"] is False and state()["monitored"]["Desktop"]
                and state()["playing"]["Clip"] and state()["transition_ms"] == 500)
    assert fake.monitor["Desktop"] == "OBS_MONITORING_TYPE_MONITOR_AND_OUTPUT"
    await plugin.filter("Mic/Aux", "Noise gate", mode="on")
    await plugin.monitoring("Desktop", mode="monitor")
    await plugin.media("Clip")
    await plugin.set_transition("Cut", 900)
    await until(lambda: state()["filters"]["Mic/Aux"]["Noise gate"] and not state()["playing"]["Clip"]
                and state()["transition_on"] == {"Cut": True} and state()["transition_ms"] is None)
    assert fake.monitor["Desktop"] == "OBS_MONITORING_TYPE_MONITOR_ONLY" and fake.duration == 500
    await fails(plugin.filter("Mic/Aux", ""), ValueError)
    assert state()["filter_levels"] == {"Mic/Aux": {"Noise gate": {"open_threshold": 0.5, "close_threshold": 0.6667}}}
    await plugin.filter_level(0.25, "Mic/Aux", "Noise gate", "open_threshold")
    await until(lambda: state()["filter_levels"]["Mic/Aux"]["Noise gate"]["open_threshold"] == 0.25)
    await plugin.set_filter_level("Mic/Aux", "Noise gate", "close_threshold", 100)
    await until(lambda: state()["filter_levels"]["Mic/Aux"]["Noise gate"]["close_threshold"] == 1)
    assert fake.gate == {"open_threshold": -72, "close_threshold": 0}
    await plugin.filter_level(0, "Mic/Aux", "Noise gate", "open_threshold")
    assert state()["filter_levels"]["Mic/Aux"]["Noise gate"] == {"open_threshold": 0, "close_threshold": 1}, "an older OBS does not tell"
    await fails(plugin.filter_level(1, "Mic/Aux", "Noise gate", "opacity"), ValueError)
    assert await listed(plugin, "filter_settings", source="Mic/Aux", filter="Noise gate") == ["open_threshold", "close_threshold"]
    assert await listed(plugin, "filtered", levels="1") == ["Mic/Aux"] and await listed(plugin, "filters", source="Mic/Aux", levels="1") == ["Noise gate"]
    await fails(plugin.set_transition(), ValueError)
    real, missed = plugin._sync, []

    async def once():
        if not missed:
            missed.append(True)
            raise asyncio.TimeoutError
        await real()

    plugin._sync = once
    await plugin.set_transition("Fade")
    await until(lambda: state()["transition_on"] == {"Fade": True})
    plugin._sync = real
    assert missed

    await plugin.hotkey("OBSBasic.ResetStats")
    await plugin.text("Title", "Back in 5 minutes")
    await plugin.refresh_browser("Chat box")
    await plugin.projector()
    await plugin.projector(view="source", source="Camera", monitor="0")
    await plugin.properties("Title", window="filters")
    assert fake.hotkeys == ["OBSBasic.ResetStats"] and fake.texts == {"Title": "Back in 5 minutes"}
    assert fake.pressed == [("Chat box", "refreshnocache")]
    assert fake.opened == [("OpenVideoMixProjector", "OBS_WEBSOCKET_VIDEO_MIX_TYPE_PROGRAM", -1), ("OpenSourceProjector", "Camera", 0),
                           ("OpenInputFiltersDialog", "Title", None)]
    await fails(plugin.projector(view="source"), ValueError)
    await fails(plugin.hotkey(), ValueError)

    fake.shots.clear()
    await plugin.screenshot()
    await plugin.screenshot(source="Camera", folder="D:\\Shots\\", format="jpg")
    (scene, kind, path), (source, other, second) = fake.shots
    assert scene == "Game" and kind == "png" and path.startswith("C:\\Videos/Screenshot ") and path.endswith(".png")
    assert source == "Camera" and other == "jpg" and second.startswith("D:\\Shots/Screenshot ") and second.endswith(".jpg")

    def feed():
        return [item["title"] for item in state("_feed")]

    await fails(plugin.chapter("Intro"), said="Hybrid MP4")
    fake.format = "hybrid_mp4"
    await plugin.chapter("Intro")
    await plugin.split()
    await until(lambda: "New recording file" in feed())
    assert fake.chapters == ["Intro"] and fake.splits == 1 and "Chapter added" in feed() and "Replay saved" in feed()
    assert state("_feed")[-1]["body"] == "part 2.mkv" and feed().count("Screenshot saved") == 2 and not host.banners
    fake.old = True
    await fails(plugin.chapter(), said="30.2")
    await fails(plugin.split(), said="30.2")
    fake.old = False

    await fails(plugin.profile("Recording"), said="stop")
    await fails(plugin.collection("Videos"), said="stop")
    await fake.output("Record", "STOPPED", outputPath="C:\\Videos\\take 1.mkv")
    await until(lambda: state()["recording"] is False and "Recording saved" in feed())
    begun, ended = [{"do": "a.begin"}], [{"do": "a.end"}]
    banners, saved = len(host.banners), feed().count("Recording saved")
    await plugin.record_action(notify=True, then=begun, **{"else": ended})
    await until(lambda: state()["recording"])
    await plugin.pause(then=begun, **{"else": ended})
    await until(lambda: state()["paused"])
    await plugin.pause("pause", then=begun)
    await plugin.pause("resume", then=begun, **{"else": ended})
    await until(lambda: not state()["paused"])
    assert host.ran == begun + begun + ended and host.banners[banners:] == ["Recording started"], "a pause already there starts nothing"
    await plugin.record_action("stop", notify=True, then=begun, **{"else": ended})
    await until(lambda: state()["recording"] is False and feed().count("Recording saved") == saved + 1)
    assert host.ran[3:] == ended and host.banners[banners:] == ["Recording started", "Recording saved"]
    del host.banners[banners:]
    await fails(plugin.chapter(), said="isn't recording")
    await fails(plugin.split(), said="isn't recording")
    await plugin.replay()
    await until(lambda: state()["replay"] is False)
    await plugin.profile("Recording")
    await until(lambda: state()["profile_on"] == {"Recording": True})
    asked = len(fake.asked)
    await plugin.collection("Videos")
    assert plugin.busy
    await plugin.poll()
    await fails(plugin.scene("Chat"), said="switching")
    assert len(fake.asked) == asked + 1
    await until(lambda: state()["collection_on"] == {"Videos": True} and not plugin.busy)
    await until(lambda: len(fake.asked) > asked + 10)

    assert await listed(plugin, "hotkeys") == ["OBSBasic.ResetStats", "libobs.mute"]
    assert await listed(plugin, "transitions") == ["Cut", "Fade"] and await listed(plugin, "profiles") == ["Main", "Recording"]
    assert await listed(plugin, "collections") == ["Stream", "Videos"] and await listed(plugin, "filtered") == ["Mic/Aux"]
    assert await listed(plugin, "filters", source="Mic/Aux") == ["Noise gate"] and await listed(plugin, "media") == ["Clip"]
    assert await listed(plugin, "texts") == ["Title"] and await listed(plugin, "browsers") == ["Chat box"]
    assert await listed(plugin, "monitors") == ["-1", "0"] and await listed(plugin, "sources", scene="Game") == ["Camera", "Overlay", "Desktop"]
    assert await listed(plugin, "views") == ["Game", "Chat", *KINDS] and await listed(plugin, "all") == list(KINDS)

    fake.shots.clear()
    shot = await plugin.shot_route(Request(view="program", w="320"))
    again = await plugin.shot_route(Request(view="program", w="320"))
    assert shot.body == PICTURE and again.body == PICTURE and shot.content_type == "image/jpeg" and fake.shots == [("Game", "jpg", 320)]
    await plugin.shot_route(Request(view="source", source="Camera", w="9999"))
    await plugin.shot_route(Request(view="preview"))
    assert fake.shots[1:] == [("Camera", "jpg", 1920), ("Game", "jpg", 480)]
    now[0] += 0.02
    live = dict(view="program", w="320", every="33")
    fresh = await plugin.shot_route(Request(**live))
    assert fake.shots[3:] == [("Game", "jpg", 320)], "real time gets a new picture each time"
    same = await plugin.shot_route(Request(**live, seen=fresh.headers["X-Shot"]))
    assert same.status == 204 and not same.body and len(fake.shots) == 4, "a picture the screen has is not sent again"
    now[0] += 1
    await asyncio.gather(*(plugin.shot_route(Request(**live)) for _ in range(3)))
    assert len(fake.shots) == 5 and list(plugin.shots.taken) == [("Game", 320)], "several screens share one, the old ones are let go"

    assert json.loads((await plugin.levels_route(Request())).body) == {} and fake.subscribed == obs.EVENTS
    plugin.config["meters"] = True
    await plugin.levels_route(Request())
    await until(lambda: fake.subscribed == obs.EVENTS | obs.METERS)
    await fake.event("InputVolumeMeters", inputs=[{"inputName": "Mic/Aux", "inputLevelsMul": [[0.1, 1.0, 1.0], [0.1, 0.001, 0.5]]},
                                                 {"inputName": "Desktop", "inputLevelsMul": []}])
    await until(lambda: plugin.levels)
    assert json.loads((await plugin.levels_route(Request())).body) == {"Mic/Aux": 1.0, "Desktop": 0}
    now[0] += 10
    await plugin.poll()
    await until(lambda: fake.subscribed == obs.EVENTS)
    assert plugin.levels == {}

    stats = await read()
    assert stats["cpu"] == 3.1 and stats["memory"] == 512 and stats["fps"] == 60 and stats["frame_ms"] == 1.2
    assert stats["disk"] == 200.0 and stats["low_disk"] is False and stats["bitrate"] == 0 and stats["dropping_now"] is False
    assert state("_time") == {"stream": "00:00", "record": "00:00"}
    banners = len(host.banners)
    await fake.output("Stream", "STARTED")
    await until(lambda: state()["streaming"])
    fake.stream.update(outputBytes=1_000_000, outputDuration=3_723_000, outputSkippedFrames=0, outputTotalFrames=100)
    fake.stats["availableDiskSpace"] = 2048.0
    await read()
    fake.stream.update(outputBytes=1_500_000, outputDuration=3_725_000, outputSkippedFrames=30, outputTotalFrames=220, outputCongestion=0.42)
    stats = await read()
    assert stats["bitrate"] == 2000 and stats["dropped"] == 30 and stats["dropped_pct"] == 13.6 and stats["congestion"] == 42
    assert stats["dropping"] == 13.6 and stats["dropping_now"] is True and stats["low_disk"] is True and stats["disk"] == 2.0
    assert state("_time")["stream"] == "1:02:05" and feed()[-1] == "OBS is dropping frames" and "network" in state("_feed")[-1]["body"]
    assert host.banners[banners:] == ["OBS is dropping frames"]
    now[0] += 1
    await plugin.poll()
    assert state("_time")["stream"] == "1:02:06"
    fake.stream.update(outputSkippedFrames=60, outputTotalFrames=340)
    await read()
    assert len(host.banners) == banners + 1
    now[0] += 60
    plugin.config["banners"] = False
    fake.stream.update(outputSkippedFrames=90, outputTotalFrames=460)
    await read()
    assert len(host.banners) == banners + 1 and feed().count("OBS is dropping frames") == 2
    plugin.config["banners"] = True

    usage, before = Usage(types.SimpleNamespace(clients=(), running=(), hub=None, me=None)), dict(host.state)
    host.usage, usage.everything, usage.types, usage.words = usage, False, {"obs.scenes"}, {"obs", "scene"}
    now[0] += 60
    fake.stream.update(outputDuration=3_800_000, outputSkippedFrames=120, outputTotalFrames=580)
    await read()
    assert feed().count("OBS is dropping frames") == 3 and host.banners[-1] == "OBS is dropping frames", "the alert needs no tile"
    assert state("_stats") is before["obs_stats"] and state("_time") is before["obs_time"], "no tile shows the readings"
    usage.types = {"obs.status"}
    await plugin.poll()
    assert state("_stats")["dropped"] == 120 and state("_time")["stream"] == "1:03:20", "the first tile has them at once"
    usage.types, usage.words = set(), {"obs_time"}
    now[0] += 1
    await plugin.poll()
    assert state("_time")["stream"] == "1:03:21", "a text that names the time follows it"
    del host.usage

    await fake.output("Stream", "RECONNECTING")
    await until(lambda: state()["reconnecting"] and feed()[-1] == "The stream is reconnecting")
    await fake.output("Stream", "RECONNECTED")
    await until(lambda: state()["reconnecting"] is False and feed()[-1] == "The stream is back")
    await fake.output("Stream", "STOPPED")
    await until(lambda: state()["streaming"] is False and feed()[-1] == "The stream stopped by itself")
    assert host.banners[-3:] == ["The stream is reconnecting", "The stream is back", "The stream stopped by itself"]
    now[0] += 120
    await fake.output("Stream", "STARTED")
    await fake.output("Stream", "STOPPING")
    await fake.output("Stream", "STOPPED")
    await fake.event("CurrentProgramSceneChanged", sceneName="Chat")
    await until(lambda: state()["scene"] == "Chat" and state()["streaming"] is False and plugin.stopping is False)
    assert feed().count("The stream stopped by itself") == 1 and len(state("_feed")) <= 30

    assert PASSWORD not in json.dumps(host.state) and PASSWORD not in json.dumps(host.banners)

    await fake.drop()
    await until(lambda: not state()["connected"])
    s = state()
    assert s["streaming"] is None and s["recording"] is None and s["mic_muted"] is None and s["scene"] == "" and s["current"] == {}
    assert s["mixer"] == [] and s["filters"] == {} and state("_stats") == {} and state("_time") == {"stream": "", "record": ""}
    await fails(plugin.record_action())
    await fails(plugin.chapter())
    await fails(plugin.shot_route(Request()), web.HTTPServiceUnavailable)
    await until(lambda: state()["connected"], seconds=8)
    assert state()["scene"] == "Game" and state()["collection"] == "Videos"

    made = [p["widget"] for p in obs.Obs.presets] + [{"actions": [{"do": f"obs.{k}"}]} for k, (m, _) in plugin.declared("action").items() if m["short"]]
    live = [w for w in made if w.get("actions", [{}])[0].get("do") == "obs.stream"]
    assert [w["label"] for w in live] == ["obs.go_live"], "only the button named for going live starts a stream"
    assert not fake.started_stream
    await plugin.stop()
    await runner.cleanup()


def check_deck():
    plugin = obs.Obs(__import__("types").SimpleNamespace(state={"obs": {"connected": True, "scene": "A", "scenes": ["A", "B", "C"], "mixer": ["Mic", "Desktop"],
                                                "volume": {"Mic": 0.5, "Desktop": 1}, "muted": {}}}, settings={"port": 1}), HERE)
    scenes, mixer = (plugin.stream_deck({"type": f"obs.{kind}"}, 2, 1) for kind in ("scenes", "mixer"))
    assert scenes["more"] and len(scenes["faces"]) == 3 and mixer["more"] and len(mixer["faces"]) == 2
    assert mixer["faces"][0]["slide"] == {"at": 0.5, "do": {"do": "obs.set_volume", "input": "Mic"}, "key": "level", "most": 100}

check_deck()
asyncio.run(main())
print("obs: ok")

import asyncio
import base64
import hashlib
import json
import math
import ntpath
import os
import sys
import time
import uuid
from collections import deque
from datetime import datetime
from pathlib import Path

import aiohttp
from aiohttp import web

from dashhub.toolkit import shots, studio
from dashhub.api import Plugin, action, button, control, field, preset, slider

LOCAL = {"127.0.0.1", "localhost", "::1"}
EVENTS = 2 | 4 | 8 | 16 | 32 | 64 | 128 | 256 | 1024
METERS = 1 << 16
AUTH_FAILED = 4009
UNKNOWN_REQUEST = 204
NOT_RUNNING = 501
LOW_DISK_GB = 5
MODES = [["toggle", "obs.toggle"], ["start", "obs.start"], ["stop", "obs.stop"]]
MONITORING = {"off": "OBS_MONITORING_TYPE_NONE", "monitor": "OBS_MONITORING_TYPE_MONITOR_ONLY",
              "both": "OBS_MONITORING_TYPE_MONITOR_AND_OUTPUT"}
MEDIA_KINDS = ("ffmpeg_source", "vlc_source")
DIALOGS = {"properties": "OpenInputPropertiesDialog", "filters": "OpenInputFiltersDialog", "interact": "OpenInputInteractDialog"}
MIXES = {"program": "PROGRAM", "preview": "PREVIEW", "multiview": "MULTIVIEW"}
GONE = (RuntimeError, ConnectionError, asyncio.TimeoutError)


def secret(password, salt, challenge):
    key = base64.b64encode(hashlib.sha256((password + salt).encode()).digest()).decode()
    return base64.b64encode(hashlib.sha256((key + challenge).encode()).digest()).decode()


def fader(mul):
    return round(max(0.0, min(1.0, float(mul))) ** (1 / 3), 4)


def level(mul):
    return round(max(0.0, 1 + 20 * math.log10(mul) / 60), 2) if mul > 0 else 0


def share(part, total):
    return round(max(0, part) / total * 100, 1) if total > 0 else 0


def own_password():
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", ""))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    try:
        config = json.loads((base / "obs-studio" / "plugin_config" / "obs-websocket" / "config.json").read_text("utf-8"))
    except (OSError, ValueError):
        return ""
    return str(config.get("server_password") or "") if config.get("auth_required", True) else ""


class Refused(RuntimeError):
    def __init__(self, message, code):
        super().__init__(message)
        self.code = code


class Obs(Plugin):
    id = "obs"
    opt_in = True
    name = "obs.name"
    description = "obs.description"
    setup_help = "obs.setup_help"
    icon = "obs"
    interval = 1
    always = True
    settings = [
        field("host", "obs.address", default="127.0.0.1", required=True, help="obs.address_help"),
        field("port", "obs.port", kind="number", default=4455, setup=True),
        field("password", "obs.password", kind="secret", setup=True, help="obs.password_help"),
        field("drop_alert", "obs.warn_above_dropped_frames", kind="number", default=2, help="obs.warn_above_dropped_frames_help"),
        field("banners", "obs.show_warnings_as_banners", kind="bool", default=True, help="obs.show_warnings_as_banners_help"),
        field("meters", "obs.level_meters", kind="bool", default=False, help="obs.level_meters_help"),
    ]
    widgets = [
        dict(type="obs.scenes", may=["obs.scene"], label="obs.scenes", icon="video", w=8, h=4, fields=[]),
        dict(type="obs.status", may=[], label="obs.status_card", icon="pulse", w=6, h=4, fields=[]),
        dict(type="obs.mixer", may=["obs.set_volume", "obs.mute"], label="obs.mixer", icon="sliders", w=8, h=6, fields=[
            field("inputs", "obs.sources_to_show", kind="remote", url="/p/obs/inputs", multi=True, help="obs.sources_to_show_help"),
        ]),
        dict(type="obs.monitor", may=[], label="obs.monitor", icon="monitor", w=8, h=6, fields=[
            field("view", "obs.what_to_show", kind="select", default="program",
                  choices=[["program", "obs.program"], ["preview", "obs.preview"], ["source", "obs.one_source"]]),
            field("source", "obs.source", kind="remote", url="/p/obs/views", help="obs.one_source_help"),
            *shots.FIELDS,
        ]),
        dict(type="obs.events", may=[], label="obs.history", icon="list", w=6, h=6, fields=[]),
    ]
    stream_deck_support = {"obs.scenes": "keys", "obs.mixer": "keys", "obs.status": "simple", "obs.events": "simple"}
    presets = [
        preset("obs.current_scene", "video", "value", w=4, h=2, label="obs.scene", icon="video", text="{obs.scene}"),
        preset("obs.stream_time", "broadcast", "value", w=4, h=2, label="obs.stream_time", icon="broadcast", text="{obs_time.stream}"),
        preset("obs.record_time", "record", "value", w=4, h=2, label="obs.record_time", icon="record", text="{obs_time.record}"),
        preset("obs.dropped_frames", "pulse", "value", w=4, h=2, label="obs.dropped_frames", icon="pulse", text="obs.dropped_frames_text"),
        preset("obs.bitrate", "upload", "value", w=4, h=2, label="obs.bitrate", icon="upload", text="obs.bitrate_text"),
        preset("obs.disk_space", "disk", "value", w=4, h=2, label="obs.disk_space", icon="disk", text="obs.disk_space_text"),
        preset("obs.preview_monitor", "monitor", "obs.monitor", w=8, h=6, view="preview"),
        button("obs.mic", "mic", "obs.mic", icon_on="mic-off"),
        button("obs.go_live", "broadcast", "obs.stream", mode="toggle",
               keywords=["direct", "live", "go live", "stream", "streaming", "diffusion", "lancer le direct", "start stream"]),
        button("obs.start_recording", "record", "obs.record", mode="toggle",
               keywords=["enregistrer", "enregistrement", "record", "recording", "rec", "lancer l'enregistrement", "start recording"]),
        button("obs.pause_recording", "pause", "obs.pause", icon_on="play", mode="toggle"),
        button("obs.save_replay", "download", "obs.save_replay"),
        button("obs.filter", "sliders", "obs.filter", mode="toggle",
               keywords=["filtre", "filter", "censor", "censurer", "blur", "flou", "flouter", "move"]),
        slider("obs.mic_volume", "mic", "obs.volume", input="Mic/Aux"),
    ]

    async def start(self):
        self.ws = None
        self.waiting = {}
        self.problem = "connecting"
        self.version = ""
        self.mic = ""
        self.special = []
        self.items = {}
        self.kinds = {}
        self.filter_kinds = {}
        self.announce = False
        self.monitor = {}
        self.transitions = {}
        self.profiles = []
        self.collections = []
        self.image = "jpg"
        self.busy = False
        self.stale = False
        self.resync = None
        self.stopping = False
        self.metered = False
        self.meter_until = 0
        self.levels = {}
        self.shots = shots.Shots(self._grab)
        self.read_at = 0
        self.samples = deque(maxlen=6)
        self.stats = {}
        self.warned = {}
        self.clock = {"stream": None, "record": None}
        self.live = {"scene": "", "previous": "", "scenes": [], "streaming": None, "recording": None, "paused": None, "replay": None,
                     "virtualcam": None, "studio": None, "reconnecting": None, "preview": "", "muted": {}, "volume": {}, "inputs": [],
                     "visible": {}, "filters": {}, "filter_levels": {}, "playing": {}, "profile": "", "collection": "", "transition": "", "transition_ms": None}
        self._offline("connecting")
        self.task = asyncio.create_task(studio.stay_connected(self.id, self._session, self._offline))

    async def stop(self):
        self.task.cancel()
        if self.ws is not None:
            await self.ws.close()

    async def configure(self):
        if self.ws is not None:
            await self.ws.close()
        self.task.cancel()
        self.task = asyncio.create_task(studio.stay_connected(self.id, self._session, self._offline))

    def status(self):
        if self.problem in (None, "", "ready"):
            return None
        if self.problem == "connecting":
            return "warn", self.t("obs.connecting")
        if self.problem == "auth":
            return "error", self.t("obs.wrong_password"), "password"
        if self.problem == "off":
            return "warn", self.t("obs.obs_isnt_answering")
        return "error", self.problem

    def stream_deck(self, w, wide, high):
        return studio.stream_deck(self, w, wide, high)

    def routes(self):
        live, kinds = self.live, self.kinds

        def named(*kind):
            return [n for n, k in kinds.items() if k.startswith(kind)]

        lists = {
            "scenes": (lambda: live["scenes"], "video"),
            "inputs": (lambda: live["inputs"], "mic"),
            "all": (lambda: list(kinds), "layers"),
            "transitions": (lambda: list(self.transitions), "swap"),
            "profiles": (lambda: self.profiles, "user"),
            "collections": (lambda: self.collections, "folder"),
            "media": (lambda: named(*MEDIA_KINDS), "film"),
            "texts": (lambda: named("text_"), "type"),
            "browsers": (lambda: named("browser_source"), "globe"),
            "views": (lambda: live["scenes"] + list(kinds), "layers"),
        }
        return [("GET", name, self._lister(*spec)) for name, spec in lists.items()] + [
            ("GET", "sources", self.sources_route), ("GET", "filtered", self.filtered_route), ("GET", "filters", self.filters_route),
            ("GET", "filter_settings", self.filter_settings_route), ("GET", "hotkeys", self.hotkeys_route),
            ("GET", "monitors", self.monitors_route), ("GET", "levels", self.levels_route), ("GET", "shot", self.shot_route),
        ]

    @staticmethod
    def _lister(names, icon):
        async def handler(_):
            return web.json_response([{"value": n, "label": n, "icon": icon} for n in names()])
        return handler

    async def sources_route(self, req):
        scene = req.query.get("scene", "")
        return web.json_response([{"value": s, "label": s, "icon": "layers"} for (sc, s) in self.items if sc == scene])

    async def filtered_route(self, req):
        named = self.live["filter_levels" if req.query.get("levels") else "filters"]
        return web.json_response([{"value": n, "label": n, "icon": "layers"} for n in named])

    async def filters_route(self, req):
        named = self.live["filter_levels" if req.query.get("levels") else "filters"].get(req.query.get("source", ""), {})
        return web.json_response([{"value": f, "label": f, "icon": "sliders"} for f in named])

    async def filter_settings_route(self, req):
        levels = self.live["filter_levels"].get(req.query.get("source", ""), {}).get(req.query.get("filter", ""), {})
        return web.json_response([{"value": n, "label": self.t(f"shared.filter_{n}"), "icon": "sliders"} for n in levels])

    async def hotkeys_route(self, _):
        try:
            names = (await self.call("GetHotkeyList")).get("hotkeys") or []
        except GONE:
            names = []
        return web.json_response([{"value": n, "label": n, "icon": "keyboard"} for n in dict.fromkeys(names)])

    async def monitors_route(self, _):
        try:
            monitors = (await self.call("GetMonitorList")).get("monitors") or []
        except GONE:
            monitors = []
        return web.json_response([{"value": "-1", "label": self.t("obs.in_a_window"), "icon": "window"}] + [
            {"value": str(m.get("monitorIndex")), "label": str(m.get("monitorName") or m.get("monitorIndex")), "icon": "monitor"}
            for m in monitors])

    async def levels_route(self, _):
        if not self.config.get("meters") or self.problem != "ready":
            return web.json_response({})
        self.meter_until = time.monotonic() + 5
        if not self.metered:
            try:
                await self._meter(True)
            except GONE:
                pass
        return web.json_response(self.levels)

    async def shot_route(self, req):
        live, view = self.live, req.query.get("view")
        name = req.query.get("source") if view == "source" else live["preview"] if view == "preview" else ""
        name = name or live["scene"]
        if self.problem != "ready" or self.busy or not name:
            raise web.HTTPServiceUnavailable()
        return await self.shots.answer(req, name)

    async def _grab(self, name, width):
        data = (await self.call("GetSourceScreenshot", sourceName=name, imageFormat=self.image, imageWidth=width,
                                imageCompressionQuality=60)).get("imageData") or ""
        return base64.b64decode(data.split(",", 1)[-1]), "image/jpeg" if self.image == "jpg" else "image/png"

    def _password(self):
        given = self.config.get("password") or ""
        return given or (own_password() if str(self.config.get("host") or "").strip() in LOCAL else "")

    def _url(self):
        host = str(self.config.get("host") or "127.0.0.1").strip()
        return f"ws://{'[' + host + ']' if ':' in host else host}:{int(self.config.get('port') or 4455)}"

    async def _session(self):
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None, connect=5)) as session, \
                session.ws_connect(self._url(), protocols=("obswebsocket.json",), heartbeat=20) as ws:
            hello = (await ws.receive_json(timeout=5))["d"]
            identify = {"rpcVersion": 1, "eventSubscriptions": EVENTS}
            if hello.get("authentication"):
                challenge = hello["authentication"]
                identify["authentication"] = secret(self._password(), challenge["salt"], challenge["challenge"])
            await ws.send_json({"op": 1, "d": identify})
            first = await ws.receive(timeout=5)
            if first.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.CLOSING):
                if ws.close_code == AUTH_FAILED or first.data == AUTH_FAILED:
                    raise studio.AuthFailed()
                raise ConnectionError("closed")
            if json.loads(first.data).get("op") != 2:
                raise ConnectionError("not identified")
            self.ws, self.version = ws, str(hello.get("obsWebSocketVersion") or "")
            self.busy = self.metered = False
            reader = asyncio.create_task(self._read(ws))
            try:
                await self._sync()
                self.problem = "ready"
                self._publish()
                await reader
            finally:
                reader.cancel()
                self.ws = None
                for future in self.waiting.values():
                    if not future.done():
                        future.set_exception(ConnectionError("closed"))
                self.waiting.clear()

    async def _read(self, ws):
        async for msg in ws:
            if msg.type != aiohttp.WSMsgType.TEXT:
                continue
            data = json.loads(msg.data)
            op, d = data.get("op"), data.get("d") or {}
            if op == 7:
                future = self.waiting.pop(d.get("requestId"), None)
                if future and not future.done():
                    future.set_result(d)
            elif op == 5:
                self._event(d.get("eventType"), d.get("eventData") or {})

    async def call(self, kind, _wait=5, **data):
        if self.ws is None:
            raise RuntimeError(self.t("obs.obs_isnt_connected"))
        if self.busy:
            raise RuntimeError(self.t("obs.obs_is_switching_collection"))
        rid = uuid.uuid4().hex
        future = asyncio.get_running_loop().create_future()
        self.waiting[rid] = future
        await self.ws.send_json({"op": 6, "d": {"requestType": kind, "requestId": rid, "requestData": data}})
        try:
            reply = await asyncio.wait_for(future, _wait)
        finally:
            self.waiting.pop(rid, None)
        status = reply.get("requestStatus") or {}
        if not status.get("result"):
            raise Refused(status.get("comment") or self.t("obs.obs_refused"), status.get("code"))
        return reply.get("responseData") or {}

    async def _meter(self, on):
        if self.ws is None:
            return
        await self.ws.send_json({"op": 3, "d": {"eventSubscriptions": EVENTS | (METERS if on else 0)}})
        self.metered = on
        if not on:
            self.levels = {}

    async def _sync(self):
        live = self.live
        formats = (await self.call("GetVersion")).get("supportedImageFormats") or ["jpg"]
        self.image = "jpg" if "jpg" in formats else "png"
        scenes = await self.call("GetSceneList")
        live["scene"] = scenes.get("currentProgramSceneName") or ""
        live["scenes"] = [s["sceneName"] for s in reversed(scenes.get("scenes") or [])]
        special = await self.call("GetSpecialInputs")
        self.mic, self.special = special.get("mic1") or "", [name for name in special.values() if name]
        inputs = (await self.call("GetInputList")).get("inputs") or []
        self.kinds = {i["inputName"]: str(i.get("unversionedInputKind") or i.get("inputKind") or "") for i in inputs}
        muted, volume, monitor = {}, {}, {}
        for name in self.kinds:
            try:
                muted[name] = (await self.call("GetInputMute", inputName=name))["inputMuted"]
            except RuntimeError:
                continue
            try:
                volume[name] = fader((await self.call("GetInputVolume", inputName=name))["inputVolumeMul"])
                monitor[name] = (await self.call("GetInputAudioMonitorType", inputName=name)).get("monitorType") or MONITORING["off"]
            except (RuntimeError, KeyError):
                pass
        live["muted"], live["inputs"], live["volume"], self.monitor = muted, list(muted), volume, monitor
        items, visible = {}, {}
        for scene in live["scenes"]:
            for item in (await self.call("GetSceneItemList", sceneName=scene)).get("sceneItems") or []:
                items[(scene, item["sourceName"])] = item["sceneItemId"]
                visible.setdefault(scene, {})[item["sourceName"]] = bool(item.get("sceneItemEnabled"))
        self.items, live["visible"] = items, visible
        filters, filter_kinds, filter_levels, playing = {}, {}, {}, {}
        for source in [*self.kinds, *live["scenes"]]:
            try:
                found = (await self.call("GetSourceFilterList", sourceName=source)).get("filters") or []
            except RuntimeError:
                continue
            if found:
                filters[source] = {f["filterName"]: bool(f.get("filterEnabled")) for f in found}
                filter_kinds[source] = {f["filterName"]: f.get("filterKind") for f in found}
                if levels := {f["filterName"]: at for f in found if (at := studio.filter_levels(f.get("filterKind"), f.get("filterSettings")))}:
                    filter_levels[source] = levels
        for name, kind in self.kinds.items():
            if kind.startswith(MEDIA_KINDS):
                state = await self._optional("GetMediaInputStatus", inputName=name)
                playing[name] = (state or {}).get("mediaState") == "OBS_MEDIA_STATE_PLAYING"
        self.filter_kinds, live["filter_levels"] = filter_kinds, filter_levels
        live["filters"], live["playing"] = filters, playing
        stream, record = await self.call("GetStreamStatus"), await self.call("GetRecordStatus")
        live["streaming"], live["reconnecting"] = stream.get("outputActive"), bool(stream.get("outputReconnecting"))
        live["recording"], live["paused"] = record.get("outputActive"), record.get("outputPaused")
        self._output("stream", stream)
        self._output("record", record)
        live["replay"] = self._active(await self._optional("GetReplayBufferStatus"))
        live["virtualcam"] = self._active(await self._optional("GetVirtualCamStatus"))
        live["studio"] = bool((await self.call("GetStudioModeEnabled")).get("studioModeEnabled"))
        live["preview"] = ""
        if live["studio"]:
            live["preview"] = (await self.call("GetCurrentPreviewScene")).get("currentPreviewSceneName") or ""
        listed = await self._optional("GetSceneTransitionList") or {}
        self.transitions = {x["transitionName"]: bool(x.get("transitionFixed")) for x in listed.get("transitions") or []}
        live["transition"] = listed.get("currentSceneTransitionName") or ""
        live["transition_ms"] = (await self._optional("GetCurrentSceneTransition") or {}).get("transitionDuration")
        profiles = await self._optional("GetProfileList") or {}
        self.profiles, live["profile"] = profiles.get("profiles") or [], profiles.get("currentProfileName") or ""
        collections = await self._optional("GetSceneCollectionList") or {}
        self.collections, live["collection"] = collections.get("sceneCollections") or [], collections.get("currentSceneCollectionName") or ""

    async def _optional(self, kind, **data):
        try:
            return await self.call(kind, **data)
        except RuntimeError:
            return None

    @staticmethod
    def _active(status):
        return None if status is None else bool(status.get("outputActive"))

    def _output(self, key, status):
        running = bool(status.get("outputActive")) and not status.get("outputPaused")
        self.clock[key] = (status.get("outputDuration") or 0, time.monotonic(), running) if status.get("outputActive") else None

    def _event(self, kind, d):
        live, name = self.live, d.get("inputName")
        state = str(d.get("outputState") or "").replace("OBS_WEBSOCKET_OUTPUT_", "")
        if kind == "InputVolumeMeters":
            self.levels = {i.get("inputName"): level(max((c[1] for c in i.get("inputLevelsMul") or [] if len(c) > 1), default=0))
                           for i in d.get("inputs") or []}
            return
        if kind == "CurrentSceneCollectionChanging":
            self.busy = True
            return
        if kind == "CurrentSceneCollectionChanged":
            self.busy = False
            live["collection"] = d.get("sceneCollectionName") or ""
            self._later()
        elif kind == "CurrentProgramSceneChanged":
            if d.get("sceneName") != live["scene"]:
                live["previous"] = live["scene"]
            live["scene"] = d.get("sceneName") or ""
        elif kind == "SceneListChanged":
            live["scenes"] = [s["sceneName"] for s in reversed(d.get("scenes") or [])]
        elif kind in ("SceneCreated", "SceneRemoved", "SceneNameChanged", "InputCreated", "InputRemoved", "InputNameChanged",
                      "SceneItemCreated", "SceneItemRemoved", "SourceFilterCreated", "SourceFilterRemoved", "SourceFilterNameChanged",
                      "CurrentSceneTransitionChanged"):
            self._later()
            return
        elif kind == "InputMuteStateChanged":
            live["muted"] = {**live["muted"], name: bool(d.get("inputMuted"))}
        elif kind == "InputVolumeChanged" and name in live["muted"]:
            live["volume"] = {**live["volume"], name: fader(d.get("inputVolumeMul") or 0)}
        elif kind == "InputAudioMonitorTypeChanged":
            self.monitor = {**self.monitor, name: d.get("monitorType") or MONITORING["off"]}
        elif kind in ("MediaInputPlaybackStarted", "MediaInputPlaybackEnded", "MediaInputActionTriggered"):
            verb = str(d.get("mediaAction") or "").rsplit("_", 1)[-1]
            if kind == "MediaInputActionTriggered" and verb not in ("PLAY", "RESTART", "PAUSE", "STOP"):
                return
            live["playing"] = {**live["playing"], name: kind == "MediaInputPlaybackStarted" or verb in ("PLAY", "RESTART")}
        elif kind == "SceneItemEnableStateChanged":
            scene = d.get("sceneName")
            source = next((src for (sc, src), iid in self.items.items() if sc == scene and iid == d.get("sceneItemId")), None)
            if source is None:
                return
            live["visible"] = {**live["visible"], scene: {**live["visible"].get(scene, {}), source: bool(d.get("sceneItemEnabled"))}}
        elif kind == "SourceFilterEnableStateChanged":
            source = d.get("sourceName")
            live["filters"] = {**live["filters"], source: {**live["filters"].get(source, {}), d.get("filterName"): bool(d.get("filterEnabled"))}}
        elif kind == "SourceFilterSettingsChanged":
            self._filter_moved(d.get("sourceName"), d.get("filterName"), d.get("filterSettings"))
        elif kind == "CurrentSceneTransitionDurationChanged":
            live["transition_ms"] = d.get("transitionDuration")
        elif kind == "CurrentProfileChanged":
            live["profile"] = d.get("profileName") or ""
        elif kind == "ProfileListChanged":
            self.profiles = d.get("profiles") or []
            return
        elif kind == "SceneCollectionListChanged":
            self.collections = d.get("sceneCollections") or []
            return
        elif kind == "ReplayBufferStateChanged":
            live["replay"] = bool(d.get("outputActive"))
        elif kind == "ReplayBufferSaved":
            self.record("download", self.t("obs.replay_saved"), ntpath.basename(str(d.get("savedReplayPath") or "")), banner=False)
            return
        elif kind == "ScreenshotSaved":
            self.record("screenshot", self.t("obs.screenshot_saved"), ntpath.basename(str(d.get("savedScreenshotPath") or "")), banner=False)
            return
        elif kind == "RecordFileChanged":
            self.record("film", self.t("obs.new_recording_file"), ntpath.basename(str(d.get("newOutputPath") or "")), banner=False)
            return
        elif kind == "VirtualcamStateChanged":
            live["virtualcam"] = bool(d.get("outputActive"))
        elif kind == "StudioModeStateChanged":
            live["studio"] = bool(d.get("studioModeEnabled"))
            if not live["studio"]:
                live["preview"] = ""
            else:
                self._later()
        elif kind == "CurrentPreviewSceneChanged":
            live["preview"] = d.get("sceneName") or ""
        elif kind == "StreamStateChanged":
            was, live["streaming"] = live["streaming"], bool(d.get("outputActive"))
            if state == "STOPPING":
                self.stopping = True
            elif state == "RECONNECTING":
                live["reconnecting"] = True
                self._warn("reconnecting", "wifi", self.t("obs.the_stream_is_reconnecting"))
            elif state == "RECONNECTED":
                live["reconnecting"] = False
                self._warn("reconnected", "wifi", self.t("obs.the_stream_is_back"))
            elif state == "STARTED":
                self.stopping = False
                self.clock["stream"] = (0, time.monotonic(), True)
            elif state == "STOPPED":
                if was and not self.stopping:
                    self._warn("stopped", "alert", self.t("obs.the_stream_stopped_by_itself"), self.t("obs.the_stream_stopped_by_itself_hint"))
                self.stopping, live["reconnecting"], self.clock["stream"] = False, False, None
        elif kind == "RecordStateChanged":
            live["recording"] = bool(d.get("outputActive"))
            live["paused"] = state == "PAUSED"
            if state == "STARTED":
                self.clock["record"] = (0, time.monotonic(), True)
            elif state == "STOPPED":
                self.clock["record"] = None
                if d.get("outputPath"):
                    self.record("film", self.t("obs.recording_saved"), ntpath.basename(str(d["outputPath"])), banner=self.announce)
                self.announce = False
            else:
                self.read_at = 0
                self.refresh()
        else:
            return
        self._publish()

    def _later(self):
        self.stale = True
        if self.resync is None or self.resync.done():
            self.resync = asyncio.create_task(self._resync())

    async def _resync(self):
        while self.stale and not self.busy:
            await asyncio.sleep(0.2)
            self.stale = False
            try:
                await self._sync()
                self._publish()
            except asyncio.TimeoutError:
                self.stale = True
            except GONE:
                return

    def _offline(self, problem):
        self.problem = problem
        self.samples.clear()
        self.stats = {}
        self.clock = {"stream": None, "record": None}
        self.live = {**self.live, "streaming": None, "recording": None, "paused": None, "replay": None, "virtualcam": None,
                     "studio": None, "reconnecting": None, "preview": "", "previous": "", "muted": {}, "volume": {}}
        self._publish()
        self._tick()

    def _publish(self):
        live, ready = self.live, self.problem == "ready"

        def one(name):
            return {name: True} if ready and name else {}

        mixer = [n for n in live["inputs"] if n in self.special or (live["scene"], n) in self.items]
        self.publish({
            "connected": ready, "status": self.problem if self.problem in ("ready", "connecting", "auth", "off") else "error",
            "scene": live["scene"] if ready else "", "scenes": live["scenes"] if ready else [], "current": one(live["scene"]),
            "previous": live["previous"] if ready else "",
            "streaming": live["streaming"], "recording": live["recording"], "paused": live["paused"],
            "reconnecting": live["reconnecting"],
            "replay": live["replay"], "virtualcam": live["virtualcam"], "studio": live["studio"],
            "preview": live["preview"] if ready else "", "previewing": one(live["preview"]),
            "muted": live["muted"], "volume": live["volume"], "inputs": live["inputs"] if ready else [],
            "mixer": (mixer or live["inputs"]) if ready else [],
            "monitored": {n: kind != MONITORING["off"] for n, kind in self.monitor.items()} if ready else {},
            "visible": live["visible"] if ready else {}, "filters": live["filters"] if ready else {},
            "filter_levels": live["filter_levels"] if ready else {},
            "playing": live["playing"] if ready else {},
            "profile": live["profile"] if ready else "", "profile_on": one(live["profile"]),
            "collection": live["collection"] if ready else "", "collection_on": one(live["collection"]),
            "transition": live["transition"] if ready else "", "transition_on": one(live["transition"]),
            "transition_ms": live["transition_ms"] if ready else None,
            "meters": bool(self.config.get("meters")),
            "mic": self.mic, "mic_muted": bool(live["muted"].get(self.mic)) if ready and self.mic else None,
        })

    async def poll(self):
        self._tick()
        now = time.monotonic()
        if self.problem != "ready" or self.busy or now - self.read_at < 2:
            return
        self.read_at = now
        try:
            if self.metered and now > self.meter_until:
                await self._meter(False)
            stats, stream, record = [await self.call(kind) for kind in ("GetStats", "GetStreamStatus", "GetRecordStatus")]
        except GONE:
            return
        self._output("stream", stream)
        self._output("record", record)
        self.live["reconnecting"] = bool(stream.get("outputReconnecting"))
        self._measure(stats, stream)
        self._publish()
        self._tick()

    def _uses(self, *words):
        usage = getattr(self.host, "usage", None)
        return usage is None or usage.shows(self.id, *words)

    def _tick(self):
        ready = self.problem == "ready"
        if not ready or self._uses("obs.status", "obs_time"):
            self.publish({key: studio.span(self._elapsed(key)) if ready else "" for key in self.clock}, part="time")
        if not ready or self._uses("obs.status", "obs_stats"):
            self.publish(self.stats, part="stats")

    def _elapsed(self, key):
        at = self.clock[key]
        return 0 if at is None else (at[0] + (time.monotonic() - at[1]) * 1000 * at[2]) / 1000

    def _measure(self, stats, stream):
        live, now = self.live, time.monotonic()

        def count(source, key):
            return source.get(key) or 0

        sample = (now, count(stream, "outputBytes"),
                  count(stats, "renderSkippedFrames"), count(stats, "renderTotalFrames"),
                  count(stats, "outputSkippedFrames"), count(stats, "outputTotalFrames"),
                  count(stream, "outputSkippedFrames"), count(stream, "outputTotalFrames"))
        last = self.samples[-1] if self.samples else sample
        self.samples.append(sample)
        first = self.samples[0]
        recent = {key: share(sample[i] - first[i], sample[i + 1] - first[i + 1]) for key, i in (("render", 2), ("encode", 4), ("network", 6))}
        worst = max(recent, key=recent.get)
        limit = float(self.config.get("drop_alert") or 0)
        dropping = bool(limit and (live["streaming"] or live["recording"]) and recent[worst] > limit)
        disk = count(stats, "availableDiskSpace") / 1024
        self.stats = {
            "cpu": round(count(stats, "cpuUsage"), 1), "memory": round(count(stats, "memoryUsage")),
            "fps": round(count(stats, "activeFps")), "frame_ms": round(count(stats, "averageFrameRenderTime"), 1),
            "disk": round(disk, 1), "low_disk": disk < LOW_DISK_GB,
            "bitrate": int(round(max(0, sample[1] - last[1]) * 8 / 1000 / (now - last[0]), -1)) if live["streaming"] and now > last[0] else 0,
            "congestion": round(count(stream, "outputCongestion") * 100),
            "dropped": sample[6], "dropped_pct": share(sample[6], sample[7]),
            "render_dropped": sample[2], "render_pct": share(sample[2], sample[3]),
            "encode_dropped": sample[4], "encode_pct": share(sample[4], sample[5]),
            "dropping": recent[worst], "dropping_now": dropping,
        }
        if dropping:
            n = max(1, round(recent[worst]))
            self._warn("drops", "alert", self.t("obs.obs_is_dropping_frames"), {
                "render": self.t("obs.frames_missed_rendering", n=n), "encode": self.t("obs.frames_skipped_encoding", n=n),
                "network": self.t("obs.frames_dropped_network", n=n),
            }[worst])

    def _warn(self, key, icon, title, body=""):
        now = time.monotonic()
        if now - self.warned.get(key, -60) < 60:
            return
        self.warned[key] = now
        self.record(icon, title, body, banner=bool(self.config.get("banners", True)))

    def _idle(self):
        live = self.live
        if live["streaming"] or live["recording"] or live["replay"] or live["virtualcam"]:
            raise RuntimeError(self.t("obs.stop_the_outputs_first"))

    async def _while_recording(self, kind, refused, **data):
        if self.ws is not None and not self.live["recording"]:
            raise RuntimeError(self.t("obs.not_recording_now"))
        try:
            await self.call(kind, **data)
        except Refused as e:
            raise RuntimeError({UNKNOWN_REQUEST: self.t("obs.needs_a_newer_obs"), NOT_RUNNING: self.t("obs.not_recording_now")}.get(e.code, refused)) from None

    @action("scene", "obs.switch_scene", icon="video", active="obs.current.{scene}", select=True, fields=[
        field("scene", "obs.scene", kind="remote", url="/p/obs/scenes"),
    ])
    async def scene(self, scene=""):
        if not scene:
            raise ValueError(self.t("obs.pick_a_scene"))
        await self.call("SetCurrentProgramScene", sceneName=scene)

    @action("previous_scene", "obs.back_to_the_previous_scene", icon="swap", short="obs.previous_scene")
    async def previous_scene(self):
        if self.ws is not None and not self.live["previous"]:
            raise RuntimeError(self.t("obs.no_previous_scene"))
        await self.call("SetCurrentProgramScene", sceneName=self.live["previous"])

    @action("mic", "obs.mute_the_mic", icon="mic", icon_on="mic-off", active="obs.mic_muted")
    async def mic_action(self):
        if not self.mic:
            raise RuntimeError(self.t("obs.no_mic_in_obs"))
        await self.call("ToggleInputMute", inputName=self.mic)

    @action("mute", "obs.mute_an_audio_source", icon="volume", icon_on="volume-off", active="obs.muted.{input}", fields=[
        field("input", "obs.audio_source", kind="remote", url="/p/obs/inputs"),
    ])
    async def mute(self, input=""):
        if not input:
            raise ValueError(self.t("obs.pick_an_audio_source"))
        await self.call("ToggleInputMute", inputName=input)

    @action("record", "obs.recording", icon="record", active="obs.recording", fields=[
        field("mode", "obs.what_to_do", kind="select", default="toggle", choices=MODES),
        field("notify", "shared.notify_me", kind="bool", default=False),
        *studio.follow_ups("start", "stop"),
    ])
    async def record_action(self, mode="toggle", notify=False, then=None, **rest):
        on = not self.live["recording"] if mode == "toggle" else mode == "start"
        self.announce = bool(notify)
        await self.call({"start": "StartRecord", "stop": "StopRecord"}.get(mode, "ToggleRecord"))
        if on and notify:
            self.notify(self.t("obs.recording_started"))
        return await self._follow(then if on else rest.get("else"))

    async def _follow(self, actions):
        return await self.host.run(actions) if actions else None

    @action("stream", "obs.stream", icon="broadcast", active="obs.streaming", fields=[
        field("mode", "obs.what_to_do", kind="select", default="toggle", choices=MODES),
    ])
    async def stream(self, mode="toggle"):
        ending = bool(self.live["streaming"]) and mode != "start"
        await self.call({"start": "StartStream", "stop": "StopStream"}.get(mode, "ToggleStream"))
        self.stopping = self.stopping or ending

    @action("pause", "obs.pause_recording", icon="pause", icon_on="play", active="obs.paused", fields=[
        field("mode", "obs.what_to_do", kind="select", default="toggle", choices=[
            ["toggle", "obs.pause_or_resume"], ["pause", "obs.pause"], ["resume", "obs.resume"]]),
        *studio.follow_ups("pause", "resume"),
    ])
    async def pause(self, mode="toggle", then=None, **rest):
        if not self.live["recording"]:
            raise RuntimeError(self.t("obs.not_recording_now"))
        on = not self.live["paused"] if mode == "toggle" else mode == "pause"
        if on == bool(self.live["paused"]):
            return None
        await self.call("PauseRecord" if on else "ResumeRecord")
        return await self._follow(then if on else rest.get("else"))

    @action("chapter", "obs.add_a_chapter_marker", icon="bookmark", short="obs.chapter", fields=[
        field("name", "obs.chapter_name", help="obs.chapter_help"),
    ])
    async def chapter(self, name=""):
        name = str(name or "").strip()
        await self._while_recording("CreateRecordChapter", self.t("obs.chapters_need_hybrid_mp4"), **({"chapterName": name} if name else {}))
        self.record("bookmark", self.t("obs.chapter_added"), f"{studio.span(self._elapsed('record'))} {name}".strip(), banner=False)

    @action("split", "obs.split_the_recording_file", icon="scissors", short="obs.split")
    async def split(self):
        await self._while_recording("SplitRecordFile", self.t("obs.turn_on_file_splitting"))

    @action("screenshot", "obs.save_a_screenshot", icon="screenshot", short="obs.screenshot", fields=[
        field("source", "obs.what_to_capture", kind="remote", url="/p/obs/views", help="obs.what_to_capture_help"),
        field("folder", "obs.folder", help="obs.folder_help"),
        field("format", "obs.format", kind="select", default="png", choices=[["png", "PNG"], ["jpg", "JPEG"]]),
    ])
    async def screenshot(self, source="", folder="", format="png"):
        folder = str(folder or "").strip() or (await self.call("GetRecordDirectory")).get("recordDirectory") or ""
        if not folder:
            raise ValueError(self.t("obs.pick_a_folder"))
        name = f"Screenshot {datetime.now():%Y-%m-%d %H-%M-%S}.{'jpg' if format == 'jpg' else 'png'}"
        await self.call("SaveSourceScreenshot", sourceName=source or self.live["scene"], imageFormat="jpg" if format == "jpg" else "png",
                        imageFilePath=folder.rstrip("/\\") + "/" + name)
        self.record("screenshot", self.t("obs.screenshot_saved"), name, banner=False)

    @action("replay", "obs.replay_buffer", icon="repeat", active="obs.replay", fields=[
        field("mode", "obs.what_to_do", kind="select", default="toggle", choices=MODES),
    ])
    async def replay(self, mode="toggle"):
        if self.ws is not None and self.live["replay"] is None:
            raise RuntimeError(self.t("obs.turn_on_the_replay_buffer_in_obs"))
        await self.call({"start": "StartReplayBuffer", "stop": "StopReplayBuffer"}.get(mode, "ToggleReplayBuffer"))

    @action("save_replay", "obs.save_the_replay", icon="download")
    async def save_replay(self):
        if self.ws is not None and not self.live["replay"]:
            raise RuntimeError(self.t("obs.start_the_replay_buffer_first"))
        await self.call("SaveReplayBuffer")

    @action("virtualcam", "obs.virtual_camera", icon="camera", active="obs.virtualcam", fields=[
        field("mode", "obs.what_to_do", kind="select", default="toggle", choices=MODES),
    ])
    async def virtualcam(self, mode="toggle"):
        await self.call({"start": "StartVirtualCam", "stop": "StopVirtualCam"}.get(mode, "ToggleVirtualCam"))

    @action("source", "obs.show_or_hide_a_source", icon="layers", active="obs.visible.{scene}.{source}", fields=[
        field("scene", "obs.scene", kind="remote", url="/p/obs/scenes"),
        field("source", "obs.source", kind="remote", url="/p/obs/sources?scene={scene}"),
        field("mode", "obs.what_to_do", kind="select", default="toggle",
              choices=[["toggle", "obs.toggle"], ["show", "obs.show"], ["hide", "obs.hide"]]),
    ])
    async def source(self, scene="", source="", mode="toggle"):
        if self.ws is None:
            raise RuntimeError(self.t("obs.obs_isnt_connected"))
        item = self.items.get((scene, source))
        if item is None:
            raise ValueError(self.t("obs.pick_a_source"))
        now = self.live["visible"].get(scene, {}).get(source)
        await self.call("SetSceneItemEnabled", sceneName=scene, sceneItemId=item,
                        sceneItemEnabled={"show": True, "hide": False}.get(mode, not now))

    @action("filter", "obs.turn_a_filter_on_or_off", icon="sliders", active="obs.filters.{source}.{filter}", fields=[
        field("source", "obs.source", kind="remote", url="/p/obs/filtered", help="obs.filter_source_help"),
        field("filter", "obs.filter", kind="remote", url="/p/obs/filters?source={source}"),
        field("mode", "obs.what_to_do", kind="select", default="toggle",
              choices=[["toggle", "obs.toggle"], ["on", "obs.turn_on"], ["off", "obs.turn_off"]]),
    ])
    async def filter(self, source="", filter="", mode="toggle"):
        if not source or not filter:
            raise ValueError(self.t("obs.pick_a_source_and_a_filter"))
        now = self.live["filters"].get(source, {}).get(filter)
        await self.call("SetSourceFilterEnabled", sourceName=source, filterName=filter,
                        filterEnabled={"on": True, "off": False}.get(mode, not now))

    def _filter_moved(self, source, name, settings):
        now = self.live["filter_levels"].get(source, {})
        if name in now:
            levels = studio.filter_levels(self.filter_kinds[source][name], settings)
            self.live["filter_levels"] = {**self.live["filter_levels"], source: {**now, name: levels}}

    async def _set_filter(self, source, name, settings):
        await self.call("SetSourceFilterSettings", sourceName=source, filterName=name, filterSettings=settings)
        # Before 30.1, OBS does not tell about the change.
        levels = self.live["filter_levels"].get(source, {})
        new = studio.filter_levels(self.filter_kinds[source][name], settings)
        self.live["filter_levels"] = {**self.live["filter_levels"], source: {**levels, name: {**levels.get(name, {}), **{k: new[k] for k in settings}}}}
        self._publish()

    @control("filter_level", "obs.level_of_a_filter", icon="sliders", value="obs.filter_levels.{source}.{filter}.{setting}",
             fields=studio.filter_fields("obs"))
    async def filter_level(self, value=0, source="", filter="", setting=""):
        kind = self.filter_kinds.get(source, {}).get(filter)
        if setting not in studio.FILTER_LEVELS.get(kind, {}):
            raise ValueError(self.t("obs.pick_a_filter_setting"))
        await self._set_filter(source, filter, {setting: studio.filter_value(kind, setting, value)})

    @action("set_filter_level", "obs.set_the_level_of_a_filter", icon="sliders", fields=[
        *studio.filter_fields("obs"), field("level", "shared.filter_level", kind="number", default=50, help="shared.filter_level_middle"),
    ])
    async def set_filter_level(self, source="", filter="", setting="", level=50):
        await self.filter_level(value=float(level or 0) / 100, source=source, filter=filter, setting=setting)

    @control("volume", "obs.volume_of_a_source", icon="volume", value="obs.volume.{input}", muted="obs.muted.{input}", tap="obs.mute",
             fields=[field("input", "obs.audio_source", kind="remote", url="/p/obs/inputs")])
    async def volume(self, value=0, input=""):
        input = input or self.mic
        if not input:
            raise ValueError(self.t("obs.pick_an_audio_source"))
        await self.call("SetInputVolume", inputName=input, inputVolumeMul=max(0.0, min(1.0, float(value))) ** 3)

    @action("set_volume", "obs.set_the_volume_of_a_source", icon="volume", fields=[
        field("input", "obs.audio_source", kind="remote", url="/p/obs/inputs"),
        field("level", "obs.level", kind="number", default=50, help="obs.level_help"),
    ])
    async def set_volume(self, input="", level=50):
        await self.volume(value=float(level or 0) / 100, input=input)

    @action("monitoring", "obs.audio_monitoring", icon="headphones", active="obs.monitored.{input}", fields=[
        field("input", "obs.audio_source", kind="remote", url="/p/obs/inputs"),
        field("mode", "obs.what_to_do", kind="select", default="toggle", choices=[
            ["toggle", "obs.toggle"], ["off", "obs.monitor_off"], ["monitor", "obs.monitor_only"], ["both", "obs.monitor_and_output"]]),
    ])
    async def monitoring(self, input="", mode="toggle"):
        if not input:
            raise ValueError(self.t("obs.pick_an_audio_source"))
        if mode not in MONITORING:
            mode = "off" if self.monitor.get(input, MONITORING["off"]) != MONITORING["off"] else "both"
        await self.call("SetInputAudioMonitorType", inputName=input, monitorType=MONITORING[mode])

    @action("media", "obs.control_a_media_source", icon="play", icon_on="pause", active="obs.playing.{input}", fields=[
        field("input", "obs.media_source", kind="remote", url="/p/obs/media"),
        field("mode", "obs.what_to_do", kind="select", default="toggle", choices=[
            ["toggle", "obs.play_or_pause"], ["play", "obs.play"], ["pause", "obs.pause"], ["restart", "obs.restart"],
            ["stop", "obs.stop"], ["next", "obs.next"], ["previous", "obs.previous"]]),
    ])
    async def media(self, input="", mode="toggle"):
        if not input:
            raise ValueError(self.t("obs.pick_a_media_source"))
        if mode not in ("play", "pause", "restart", "stop", "next", "previous"):
            mode = "pause" if self.live["playing"].get(input) else "play"
        await self.call("TriggerMediaInputAction", inputName=input, mediaAction=f"OBS_WEBSOCKET_MEDIA_INPUT_ACTION_{mode.upper()}")

    @action("text", "obs.set_the_text_of_a_source", icon="type", fields=[
        field("input", "obs.text_source", kind="remote", url="/p/obs/texts"),
        field("text", "obs.text", kind="textarea"),
    ])
    async def text(self, input="", text=""):
        if not input:
            raise ValueError(self.t("obs.pick_a_text_source"))
        await self.call("SetInputSettings", inputName=input, inputSettings={"text": str(text)})

    @action("refresh_browser", "obs.refresh_a_browser_source", icon="refresh", fields=[
        field("input", "obs.browser_source", kind="remote", url="/p/obs/browsers"),
    ])
    async def refresh_browser(self, input=""):
        if not input:
            raise ValueError(self.t("obs.pick_a_browser_source"))
        await self.call("PressInputPropertiesButton", inputName=input, propertyName="refreshnocache")

    @action("set_transition", "obs.set_the_transition", icon="swap", active="obs.transition_on.{transition}", select=True, fields=[
        field("transition", "obs.transition_name", kind="remote", url="/p/obs/transitions"),
        field("duration", "obs.duration", kind="number", help="obs.duration_help"),
    ])
    async def set_transition(self, transition="", duration=None):
        if not transition and not duration:
            raise ValueError(self.t("obs.pick_a_transition"))
        if transition:
            await self.call("SetCurrentSceneTransition", transitionName=transition)
        if duration and not self.transitions.get(transition or self.live["transition"]):
            await self.call("SetCurrentSceneTransitionDuration", transitionDuration=max(50, min(20000, int(duration))))

    @action("profile", "obs.switch_profile", icon="user", active="obs.profile_on.{profile}", select=True, fields=[
        field("profile", "obs.profile", kind="remote", url="/p/obs/profiles"),
    ])
    async def profile(self, profile=""):
        if not profile:
            raise ValueError(self.t("obs.pick_a_profile"))
        self._idle()
        await self.call("SetCurrentProfile", profileName=profile)

    @action("collection", "obs.switch_scene_collection", icon="folder", active="obs.collection_on.{collection}", select=True, fields=[
        field("collection", "obs.scene_collection", kind="remote", url="/p/obs/collections"),
    ])
    async def collection(self, collection=""):
        if not collection:
            raise ValueError(self.t("obs.pick_a_scene_collection"))
        self._idle()
        await self.call("SetCurrentSceneCollection", _wait=30, sceneCollectionName=collection)

    @action("hotkey", "obs.trigger_an_obs_hotkey", icon="keyboard", fields=[
        field("hotkey", "obs.hotkey", kind="remote", url="/p/obs/hotkeys", help="obs.hotkey_help"),
    ])
    async def hotkey(self, hotkey=""):
        if not hotkey:
            raise ValueError(self.t("obs.pick_a_hotkey"))
        await self.call("TriggerHotkeyByName", hotkeyName=hotkey)

    @action("projector", "obs.open_a_projector", icon="tv", fields=[
        field("view", "obs.what_to_show", kind="select", default="program", choices=[
            ["program", "obs.program"], ["preview", "obs.preview"], ["multiview", "obs.multiview"], ["source", "obs.one_source"]]),
        field("source", "obs.source", kind="remote", url="/p/obs/views", help="obs.one_source_help"),
        field("monitor", "obs.where", kind="remote", url="/p/obs/monitors"),
    ])
    async def projector(self, view="program", source="", monitor="-1"):
        where = int(monitor) if str(monitor).lstrip("-").isdigit() else -1
        if view != "source":
            await self.call("OpenVideoMixProjector", videoMixType=f"OBS_WEBSOCKET_VIDEO_MIX_TYPE_{MIXES.get(view, 'PROGRAM')}", monitorIndex=where)
        elif source:
            await self.call("OpenSourceProjector", sourceName=source, monitorIndex=where)
        else:
            raise ValueError(self.t("obs.pick_a_source_to_show"))

    @action("properties", "obs.open_a_source_window", icon="window", fields=[
        field("input", "obs.source", kind="remote", url="/p/obs/all"),
        field("window", "obs.window", kind="select", default="properties", choices=[
            ["properties", "obs.properties"], ["filters", "obs.filters"], ["interact", "obs.interact"]]),
    ])
    async def properties(self, input="", window="properties"):
        if not input:
            raise ValueError(self.t("obs.pick_a_source_to_open"))
        await self.call(DIALOGS.get(window, DIALOGS["properties"]), inputName=input)

    @action("studio", "obs.studio_mode", icon="monitor", active="obs.studio")
    async def studio(self):
        if self.ws is None:
            raise RuntimeError(self.t("obs.obs_isnt_connected"))
        await self.call("SetStudioModeEnabled", studioModeEnabled=not self.live["studio"])

    @action("preview", "obs.preview_a_scene", icon="video", active="obs.previewing.{scene}", select=True, fields=[
        field("scene", "obs.scene", kind="remote", url="/p/obs/scenes"),
    ])
    async def preview(self, scene=""):
        if not scene:
            raise ValueError(self.t("obs.pick_a_scene"))
        if self.ws is not None and not self.live["studio"]:
            raise RuntimeError(self.t("obs.turn_on_studio_mode_first"))
        await self.call("SetCurrentPreviewScene", sceneName=scene)

    @action("transition", "obs.transition", icon="next")
    async def transition(self):
        if self.ws is not None and not self.live["studio"]:
            raise RuntimeError(self.t("obs.turn_on_studio_mode_first"))
        await self.call("TriggerStudioModeTransition")

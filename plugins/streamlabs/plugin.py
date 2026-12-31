import asyncio
import json
import ntpath
import sys
import time
from collections import deque
from datetime import datetime

import aiohttp
from aiohttp import web

from dashhub.toolkit import shots, studio, virtualcam
from dashhub.api import Plugin, action, button, control, field, preset, slider

MODES = [["toggle", "streamlabs.toggle"], ["start", "streamlabs.start"], ["stop", "streamlabs.stop"]]
LIVE = {"live", "starting", "reconnecting"}
REPLAY_ON = {"running", "saving"}
EVENTS = [
    ("ScenesService", "sceneSwitched"), ("ScenesService", "sceneAdded"), ("ScenesService", "sceneRemoved"),
    ("ScenesService", "itemAdded"), ("ScenesService", "itemRemoved"), ("ScenesService", "itemUpdated"),
    ("StreamingService", "streamingStatusChange"), ("StreamingService", "recordingStatusChange"),
    ("StreamingService", "replayBufferStatusChange"),
    ("StreamingService", "latestRecordingPath"),
    ("SourceFiltersService", "filterAdded"), ("SourceFiltersService", "filterRemoved"), ("SourceFiltersService", "filterUpdated"),
    ("SourcesService", "sourceUpdated"), ("AudioService", "audioSourceUpdated"), ("TransitionsService", "studioModeChanged"),
    ("SceneCollectionsService", "collectionSwitched"),
    ("VirtualWebcamService", "runningChanged"), ("VirtualWebcamService", "installStatusChanged"),
]
MONITORING = {"off": 0, "monitor": 1, "both": 2}
LOCAL = {"", "127.0.0.1", "localhost", "::1"}
SOCKET = "wss://sockets.streamlabs.com"
KINDS = ["follow", "subscription", "gift", "bits", "tip", "raid", "host", "superchat", "member", "warning"]
SAMPLES = {
    "follow": ("follow", "twitch_account", {}),
    "subscription": ("subscription", "twitch_account", {"months": 3}),
    "gift": ("subscription", "twitch_account", {"gifter": "DashHub", "name": "Sam"}),
    "bits": ("bits", "twitch_account", {"amount": "100"}),
    "tip": ("donation", "", {"formatted_amount": "$5.00"}),
    "raid": ("raid", "twitch_account", {"raiders": 42}),
    "host": ("host", "twitch_account", {"viewers": "12"}),
    "superchat": ("superchat", "youtube_account", {"displayString": "$2.00"}),
    "member": ("subscription", "youtube_account", {"months": 1}),
}
GONE = (RuntimeError, ConnectionError, asyncio.TimeoutError)


def began(text):
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return time.time()


def whole(value):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


class Streamlabs(Plugin):
    id = "streamlabs"
    opt_in = True
    name = "streamlabs.name"
    description = "streamlabs.description"
    setup_help = "streamlabs.setup_help"
    icon = "streamlabs"
    interval = 1
    always = True
    settings = [
        field("host", "streamlabs.address", default="127.0.0.1", setup=True, help="streamlabs.address_help"),
        field("port", "streamlabs.port", kind="number", default=59650, setup=True),
        field("token", "streamlabs.token", kind="secret", help="streamlabs.token_help", required=True),
        field("socket_token", "streamlabs.socket_token", kind="secret", help="streamlabs.socket_token_help"),
        field("banners", "streamlabs.show_as_a_banner", kind="multi", default=KINDS, help="streamlabs.show_as_a_banner_help", choices=[
            ["follow", "streamlabs.follows"], ["subscription", "streamlabs.subscriptions"], ["gift", "streamlabs.gift_subs"],
            ["bits", "streamlabs.bits"], ["tip", "streamlabs.tips"], ["raid", "streamlabs.raids"], ["host", "streamlabs.hosts"],
            ["superchat", "streamlabs.super_chats"], ["member", "streamlabs.members"], ["warning", "streamlabs.warnings"]]),
        field("drop_alert", "streamlabs.warn_above_dropped_frames", kind="number", default=2, help="streamlabs.warn_above_dropped_frames_help"),
    ]
    widgets = [
        dict(type="streamlabs.scenes", may=["streamlabs.scene"], label="streamlabs.scenes", icon="video", w=8, h=4, fields=[]),
        dict(type="streamlabs.status", may=[], label="streamlabs.status_card", icon="pulse", w=6, h=4, keywords=["fps", "cpu", "dropped"], fields=[]),
        dict(type="streamlabs.mixer", may=["streamlabs.set_volume", "streamlabs.mute"], label="streamlabs.mixer", icon="sliders", w=8, h=6, fields=[
            field("inputs", "streamlabs.sources_to_show", kind="remote", url="/p/streamlabs/inputs", multi=True, help="streamlabs.sources_to_show_help"),
        ]),
        dict(type="streamlabs.monitor", may=["streamlabs.virtualcam"], label="streamlabs.monitor", icon="monitor", w=8, h=6, fields=shots.FIELDS),
        dict(type="streamlabs.events", may=[], label="streamlabs.streamlabs_alerts", icon="bell", w=6, h=6, fields=[], needs=["socket_token"]),
    ]
    stream_deck_support = {"streamlabs.scenes": "keys", "streamlabs.mixer": "keys", "streamlabs.status": "simple", "streamlabs.events": "simple"}
    presets = [
        preset("streamlabs.current_scene", "video", "value", w=4, h=2, label="streamlabs.scene", icon="video", text="{streamlabs.scene}"),
        preset("streamlabs.stream_time", "broadcast", "value", w=4, h=2, label="streamlabs.stream_time", icon="broadcast", text="{streamlabs_time.stream}"),
        preset("streamlabs.record_time", "record", "value", w=4, h=2, label="streamlabs.record_time", icon="record", text="{streamlabs_time.record}"),
        preset("streamlabs.dropped_frames", "pulse", "value", w=4, h=2, label="streamlabs.dropped_frames", icon="pulse", text="streamlabs.dropped_frames_text"),
        button("streamlabs.mic", "mic", "streamlabs.mic", icon_on="mic-off"),
        button("streamlabs.record", "record", "streamlabs.record", mode="toggle"),
        button("streamlabs.save_replay", "download", "streamlabs.save_replay"),
        slider("streamlabs.mic_volume", "mic", "streamlabs.volume", input="Mic/Aux"),
    ]

    async def start(self):
        self.ws = None
        self.waiting = {}
        self.next_id = 0
        self.problem = "connecting"
        self.ids = {}
        self.sources = {}
        self.items = {}
        self.all = {}
        self.filter_kinds, self.filter_settings = {}, {}
        self.announce = False
        self.collections = {}
        self.mic = ""
        self.touched = set()
        self.since = {"stream": None, "record": None}
        self.read_at = 0
        self.samples = deque(maxlen=6)
        self.stats = {}
        self.warned = {}
        self.feed_status = "none"
        self.eio = 3
        self.seen = deque(maxlen=50)
        self.shots = shots.Shots(self._grab)
        self.live = {"scene": "", "previous": "", "scenes": [], "streaming": None, "recording": None, "replay": None, "studio": None,
                     "reconnecting": None, "muted": {}, "volume": {}, "inputs": [], "visible": {}, "filters": {}, "filter_levels": {},
                     "monitored": {}, "collection": "", "virtualcam": None, "camera": ""}
        self._offline("connecting")
        self.task = asyncio.create_task(studio.stay_connected(self.id, self._session, self._offline))
        self.listener = asyncio.create_task(self._listen())

    async def stop(self):
        self.task.cancel()
        self.listener.cancel()
        if self.ws is not None:
            await self.ws.close()

    async def configure(self):
        await self.stop()
        self.task = asyncio.create_task(studio.stay_connected(self.id, self._session, self._offline))
        self.listener = asyncio.create_task(self._listen())

    def status(self):
        return {
            "ready": {"auth": self.t("streamlabs.socket_token_refused"), "off": self.t("streamlabs.events_arent_reachable")}.get(self.feed_status),
            "connecting": self.t("streamlabs.connecting"),
            "auth": self.t("streamlabs.wrong_token" if self.config.get("token") else "streamlabs.paste_the_token"),
            "off": self.t("streamlabs.isnt_answering"),
        }.get(self.problem, self.problem)

    def stream_deck(self, w, wide, high):
        return studio.stream_deck(self, w, wide, high)

    def routes(self):
        def typed(*kinds):
            return [n for n, s in self.all.items() if str(s.get("type") or "").startswith(kinds)]

        lists = {
            "scenes": (lambda: self.live["scenes"], "video"),
            "inputs": (lambda: self.live["inputs"], "mic"),
            "all": (lambda: list(self.all), "layers"),
            "collections": (lambda: list(self.collections), "folder"),
            "texts": (lambda: typed("text_"), "type"),
            "browsers": (lambda: typed("browser_source"), "globe"),
        }
        return [("GET", name, self._lister(*spec)) for name, spec in lists.items()] + [
            ("GET", "sources", self.sources_route), ("GET", "filtered", self.filtered_route), ("GET", "filters", self.filters_route),
            ("GET", "filter_settings", self.filter_settings_route), ("GET", "shot", self.shot_route)]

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

    async def shot_route(self, req):
        if self._camera() != "on":
            raise web.HTTPServiceUnavailable()
        return await self.shots.answer(req)

    async def _grab(self, _, width):
        return await asyncio.to_thread(virtualcam.picture, width), "image/jpeg"

    def _camera(self):
        if sys.platform != "win32" or str(self.config.get("host") or "").strip() not in LOCAL:
            return "elsewhere"
        if self.live["virtualcam"]:
            return "on"
        return "missing" if self.live["camera"] == "notPresent" else "off"

    def _url(self):
        host = str(self.config.get("host") or "127.0.0.1").strip()
        return f"ws://{'[' + host + ']' if ':' in host else host}:{int(self.config.get('port') or 59650)}/api/websocket"

    async def _session(self):
        if not self.config.get("token"):
            raise studio.AuthFailed()
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None, connect=5)) as session, \
                session.ws_connect(self._url(), heartbeat=20) as ws:
            self.ws = ws
            reader = asyncio.create_task(self._read(ws))
            try:
                try:
                    if not await self.call("auth", "TcpServerService", str(self.config.get("token") or "")):
                        raise studio.AuthFailed()
                except RuntimeError as e:
                    raise studio.AuthFailed() from e
                for resource, event in EVENTS:
                    try:
                        await self.call(event, resource)
                    except RuntimeError:
                        pass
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
            for line in msg.data.splitlines():
                if not line.strip():
                    continue
                data = json.loads(line)
                result = data.get("result")
                if isinstance(result, dict) and result.get("_type") == "EVENT":
                    self._event(result.get("resourceId") or "", result.get("data"))
                    continue
                future = self.waiting.pop(data.get("id"), None)
                if future and not future.done():
                    future.set_result(data)

    async def call(self, method, resource, *args, wait=5):
        if self.ws is None:
            raise RuntimeError(self.t("streamlabs.isnt_connected"))
        self.next_id += 1
        rid = self.next_id
        future = asyncio.get_running_loop().create_future()
        self.waiting[rid] = future
        await self.ws.send_str(json.dumps({"jsonrpc": "2.0", "id": rid, "method": method, "params": {"resource": resource, "args": list(args)}}))
        try:
            reply = await asyncio.wait_for(future, wait)
        finally:
            self.waiting.pop(rid, None)
        if reply.get("error"):
            raise RuntimeError((reply["error"] or {}).get("message") or self.t("streamlabs.refused"))
        return reply.get("result")

    async def _optional(self, method, resource, *args):
        try:
            return await self.call(method, resource, *args)
        except RuntimeError:
            return None

    async def _sync(self):
        live = self.live
        scenes = await self.call("getScenes", "ScenesService") or []
        self.ids = {s["name"]: s["id"] for s in scenes}
        active = await self.call("activeSceneId", "ScenesService")
        live["scenes"] = [s["name"] for s in scenes]
        live["scene"] = next((s["name"] for s in scenes if s["id"] == active), "")
        await self._sync_items()
        await self._sync_audio()
        self.all = {s["name"]: s for s in await self._optional("getSources", "SourcesService") or [] if s.get("name")}
        await self._sync_filters()
        model = await self.call("getModel", "StreamingService") or {}
        now = (model.get("status") or {}).get("horizontal") or {}

        def read(flat, short):
            return model.get(f"{flat}Status") or now.get(short), model.get(f"{flat}StatusTime") or now.get(f"{short}Time")

        (streaming, stream_at), (recording, record_at), (replay, _) = read("streaming", "streaming"), read("recording", "recording"), read("replayBuffer", "replayBuffer")
        live["streaming"], live["reconnecting"] = streaming in LIVE, streaming == "reconnecting"
        live["recording"] = recording == "recording"
        live["replay"] = replay in REPLAY_ON
        self.since = {"stream": began(stream_at) if live["streaming"] else None, "record": began(record_at) if live["recording"] else None}
        live["studio"] = None
        studio = await self._optional("getModel", "TransitionsService")
        if studio is not None:
            live["studio"] = bool(studio.get("studioMode"))
        camera = await self._optional("state", "VirtualWebcamService") or {}
        live["virtualcam"], live["camera"] = camera.get("running"), camera.get("installStatus") or ""
        self.collections = {c["name"]: c["id"] for c in await self._optional("collections", "SceneCollectionsService") or []}
        live["collection"] = (await self._optional("activeCollection", "SceneCollectionsService") or {}).get("name") or ""

    async def _sync_items(self):
        items, visible = {}, {}
        for name, sid in self.ids.items():
            for item in await self.call("getItems", f'Scene["{sid}"]') or []:
                if item.get("sceneNodeType", "item") != "item":
                    continue
                items[(name, item["name"])] = item["resourceId"]
                visible.setdefault(name, {})[item["name"]] = bool(item.get("visible"))
        self.items, self.live["visible"] = items, visible

    async def _sync_filters(self, only=None):
        names = [n for n, s in self.all.items() if only in (None, s.get("sourceId"))]
        # Only sources that still exist keep their filters.
        kept = {key: {} if only is None else {n: v for n, v in now.items() if n not in names} for key, now in (
            ("filters", self.live["filters"]), ("filter_levels", self.live["filter_levels"]), ("kinds", self.filter_kinds), ("settings", self.filter_settings))}
        for name in names:
            found = await self._optional("getFilters", "SourceFiltersService", self.all[name].get("sourceId"))
            if not isinstance(found, list) or not found:
                continue
            kept["filters"][name] = {f["name"]: bool(f.get("visible")) for f in found}
            kept["kinds"][name] = {f["name"]: f.get("type") for f in found}
            kept["settings"][name] = {f["name"]: f.get("settings") or {} for f in found}
            if levels := {f["name"]: at for f in found if (at := studio.filter_levels(f.get("type"), f.get("settings")))}:
                kept["filter_levels"][name] = levels
        self.live["filters"], self.live["filter_levels"] = kept["filters"], kept["filter_levels"]
        self.filter_kinds, self.filter_settings = kept["kinds"], kept["settings"]

    async def _refilter(self, source):
        try:
            await self._sync_filters(source)
            self._publish()
        except GONE:
            pass

    async def _sync_audio(self):
        self.touched = set()
        audio = await self.call("getSourcesForCurrentScene", "AudioService") or []
        self.sources = {a["name"]: a["sourceId"] for a in audio}
        muted = {a["name"]: bool(a.get("muted")) for a in audio}
        muted.update({n: self.live["muted"][n] for n in self.touched if n in muted and n in self.live["muted"]})
        self.live["muted"] = muted
        self.live["volume"] = {a["name"]: float((a.get("fader") or {}).get("deflection") or 0) for a in audio}
        self.live["monitored"] = {a["name"]: bool(a.get("monitoringType")) for a in audio}
        self.live["inputs"] = list(self.sources)
        names = [a["name"] for a in audio if "input_capture" in str(a.get("sourceId"))]
        self.mic = "Mic/Aux" if "Mic/Aux" in self.sources else (names[0] if names else "")

    def _event(self, kind, d):
        live = self.live
        if kind == "ScenesService.sceneSwitched" and isinstance(d, dict):
            if d.get("name") != live["scene"]:
                live["previous"] = live["scene"]
            live["scene"] = d.get("name") or ""
            asyncio.create_task(self._resync(audio_only=True))
        elif kind in ("ScenesService.sceneAdded", "ScenesService.sceneRemoved", "ScenesService.itemAdded", "ScenesService.itemRemoved",
                      "SceneCollectionsService.collectionSwitched"):
            asyncio.create_task(self._resync())
            return
        elif kind == "ScenesService.itemUpdated" and isinstance(d, dict):
            scene = next((n for n, sid in self.ids.items() if sid == d.get("sceneId")), None)
            if scene is None or d.get("name") not in live["visible"].get(scene, {}):
                return
            live["visible"] = {**live["visible"], scene: {**live["visible"][scene], d["name"]: bool(d.get("visible"))}}
        elif kind == "StreamingService.streamingStatusChange":
            was, live["streaming"], live["reconnecting"] = live["streaming"], d in LIVE, d == "reconnecting"
            if not live["streaming"] or not was:
                self.since["stream"] = time.time() if live["streaming"] else None
            if d == "reconnecting":
                self._warn("reconnecting", "wifi", self.t("streamlabs.the_stream_is_reconnecting"))
        elif kind == "StreamingService.recordingStatusChange":
            live["recording"] = d == "recording"
            self.since["record"] = time.time() if live["recording"] else None
        elif kind == "StreamingService.latestRecordingPath":
            self.record("film", self.t("streamlabs.recording_saved"), ntpath.basename(str(d or "")), banner=self.announce)
            self.announce = False
            return
        elif kind.startswith("SourceFiltersService.") and isinstance(d, dict):
            asyncio.create_task(self._refilter(d.get("sourceId")))
            return
        elif kind == "StreamingService.replayBufferStatusChange":
            live["replay"] = d in REPLAY_ON
        elif kind == "TransitionsService.studioModeChanged":
            live["studio"] = bool(d)
        elif kind == "VirtualWebcamService.runningChanged":
            live["virtualcam"] = bool(d)
        elif kind == "VirtualWebcamService.installStatusChanged":
            live["camera"] = str(d or "")
        elif kind == "SourcesService.sourceUpdated" and isinstance(d, dict) and d.get("audio") and d.get("name") in live["muted"]:
            live["muted"] = {**live["muted"], d["name"]: bool(d.get("muted"))}
            self.touched.add(d["name"])
        elif kind == "AudioService.audioSourceUpdated" and isinstance(d, dict):
            name = next((n for n, sid in self.sources.items() if sid == d.get("sourceId")), None)
            if name is None:
                return
            live["volume"] = {**live["volume"], name: float((d.get("fader") or {}).get("deflection") or 0)}
            live["muted"] = {**live["muted"], name: bool(d.get("muted"))}
            if "monitoringType" in d:
                live["monitored"] = {**live["monitored"], name: bool(d["monitoringType"])}
            self.touched.add(name)
        else:
            return
        self._publish()
        self._tick()

    async def _resync(self, audio_only=False):
        try:
            await (self._sync_audio() if audio_only else self._sync())
            self._publish()
        except GONE:
            pass

    def _offline(self, problem):
        self.problem = problem
        self.samples.clear()
        self.stats = {}
        self.since = {"stream": None, "record": None}
        self.live = {**self.live, "streaming": None, "recording": None, "replay": None, "studio": None, "reconnecting": None,
                     "virtualcam": None, "previous": "", "muted": {}, "volume": {}}
        self._publish()
        self._tick()

    def _publish(self):
        live, ready = self.live, self.problem == "ready"
        self.publish({
            "connected": ready, "status": self.problem if self.problem in ("ready", "connecting", "auth", "off") else "error",
            "scene": live["scene"] if ready else "", "scenes": live["scenes"] if ready else [],
            "current": {live["scene"]: True} if ready and live["scene"] else {},
            "previous": live["previous"] if ready else "",
            "streaming": live["streaming"], "recording": live["recording"], "paused": False if ready else None,
            "reconnecting": live["reconnecting"],
            "replay": live["replay"], "studio": live["studio"], "virtualcam": live["virtualcam"], "camera": self._camera(),
            "muted": live["muted"], "volume": live["volume"], "inputs": live["inputs"] if ready else [],
            "mixer": live["inputs"] if ready else [],
            "visible": live["visible"] if ready else {}, "monitored": live["monitored"] if ready else {},
            "filters": live["filters"] if ready else {}, "filter_levels": live["filter_levels"] if ready else {},
            "collection": live["collection"] if ready else "",
            "collection_on": {live["collection"]: True} if ready and live["collection"] else {},
            "feed_status": self.feed_status,
            "needs_token": self.problem == "auth" and not self.config.get("token"),
            "mic": self.mic, "mic_muted": bool(live["muted"].get(self.mic)) if ready and self.mic else None,
        })

    def _connected(self):
        if self.ws is None:
            raise RuntimeError(self.t("streamlabs.isnt_connected"))

    def _source(self, name):
        self._connected()
        source = self.all.get(name)
        if not source:
            raise ValueError(self.t("streamlabs.pick_a_source_first"))
        return source

    async def _mute(self, name):
        source = self.sources.get(name)
        if not source:
            raise RuntimeError(self.t("streamlabs.pick_an_audio_source"))
        await self.call("setMuted", f'AudioSource["{source}"]', not self.live["muted"].get(name))

    async def poll(self):
        self._tick()
        now = time.monotonic()
        if self.problem != "ready" or now - self.read_at < 2:
            return
        self.read_at = now
        try:
            stats = await self.call("getModel", "PerformanceService") or {}
        except GONE:
            return
        live = self.live
        dropped, fps = whole(stats.get("numberDroppedFrames")), float(stats.get("frameRate") or 0)
        self.samples.append((now, dropped))
        first = self.samples[0]
        frames = fps * (now - first[0])
        recent = round(max(0, dropped - first[1]) / frames * 100, 1) if frames > 0 else 0
        limit = float(self.config.get("drop_alert") or 0)
        dropping = bool(limit and (live["streaming"] or live["recording"]) and recent > limit)
        self.stats = {
            "cpu": round(float(stats.get("CPU") or 0), 1), "fps": round(fps),
            "dropped": dropped, "dropped_pct": round(float(stats.get("percentageDroppedFrames") or 0), 1),
            "bitrate": whole(stats.get("bandwidth")) if live["streaming"] else 0,
            "dropping": recent, "dropping_now": dropping,
        }
        self._tick()
        if dropping:
            self._warn("drops", "alert", self.t("streamlabs.is_dropping_frames"), self.t("streamlabs.frames_dropped_lately", n=max(1, round(recent))))

    def _uses(self, *words):
        usage = getattr(self.host, "usage", None)
        return usage is None or usage.shows(self.id, *words)

    def _tick(self):
        now, ready = time.time(), self.problem == "ready"
        if not ready or self._uses("streamlabs.status", "streamlabs_time"):
            self.publish({key: studio.span(now - at if at else 0) if ready else "" for key, at in self.since.items()}, part="time")
        if not ready or self._uses("streamlabs.status", "streamlabs_stats"):
            self.publish(self.stats, part="stats")

    def _warn(self, key, icon, title, body=""):
        now = time.monotonic()
        if now - self.warned.get(key, -60) < 60:
            return
        self.warned[key] = now
        self.record(icon, title, body, banner=self._banner("warning"))

    def _banner(self, kind):
        return kind in (self.config.get("banners", KINDS) or [])

    def _feed(self, status):
        self.feed_status = status
        self._publish()

    async def _listen(self):
        wait = 2
        while True:
            token = str(self.config.get("socket_token") or "").strip()
            if not token:
                return self._feed("none")
            try:
                await self._socket(token)
                wait = 1
            except studio.AuthFailed:
                self._feed("auth")
                wait = 60
            except asyncio.CancelledError:
                raise
            except aiohttp.WSServerHandshakeError:
                self.eio = 7 - self.eio
                self._feed("off")
            except Exception:
                self._feed("off")
            await asyncio.sleep(wait)
            wait = min(wait * 2, 60)

    async def _socket(self, token):
        if self.feed_status != "auth":
            self._feed("connecting")
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None, connect=10)) as session, \
                session.ws_connect(f"{SOCKET}/socket.io/", params={"token": token, "EIO": str(self.eio), "transport": "websocket"}) as ws:
            opened = json.loads((await ws.receive_str(timeout=10))[1:])
            every, patience = opened.get("pingInterval", 25000) / 1000, opened.get("pingTimeout", 20000) / 1000
            if self.eio == 4:
                await ws.send_str("40")
            pinger = asyncio.create_task(self._ping(ws, every)) if self.eio == 3 else None
            try:
                while True:
                    msg = await ws.receive(timeout=every + patience)
                    if msg.type != aiohttp.WSMsgType.TEXT or msg.data.startswith("41"):
                        break
                    if msg.data == "2":
                        await ws.send_str("3")
                    elif msg.data.startswith("44"):
                        raise studio.AuthFailed()
                    elif msg.data.startswith("40"):
                        self._feed("ready")
                    elif msg.data.startswith("42"):
                        name, *payloads = json.loads(msg.data[2:])
                        for payload in payloads if name == "event" else []:
                            self._alert(payload)
            finally:
                if pinger:
                    pinger.cancel()
        if self.feed_status != "ready":
            raise ConnectionError("closed")
        self._feed("off")

    @staticmethod
    async def _ping(ws, every):
        while True:
            await asyncio.sleep(every)
            await ws.send_str("2")

    def _alert(self, data):
        if not isinstance(data, dict):
            return
        messages = data.get("message")
        for m in messages if isinstance(messages, list) else [messages]:
            if not isinstance(m, dict) or m.get("_id") in self.seen:
                continue
            if m.get("_id"):
                self.seen.append(m["_id"])
            told = self._tell(str(data.get("type") or ""), str(data.get("for") or ""), m)
            if told:
                group, icon, title, body = told
                self.record(icon, title, str(body or ""), banner=self._banner(group))

    def _tell(self, kind, where, m):
        name = str(m.get("display_name") or m.get("name") or m.get("from") or self.t("streamlabs.someone"))
        months, youtube = whole(m.get("months")), where == "youtube_account"
        gifter = m.get("gifter_display_name") or m.get("gifter")
        if kind == "donation":
            amount = m.get("formatted_amount") or f"{m.get('amount') or ''} {m.get('currency') or ''}".strip()
            return "tip", "coin", self.t("streamlabs.name_tipped_amount", name=name, amount=amount), m.get("message")
        if kind == "follow":
            return "follow", "user-add", self.t("streamlabs.name_subscribed_on_youtube" if youtube else "streamlabs.name_followed", name=name), ""
        if kind in ("subscription", "resub") and youtube:
            title = self.t("streamlabs.name_member_for_months", name=name, n=months) if months > 1 else self.t("streamlabs.name_became_a_member", name=name)
            return "member", "star", title, m.get("message")
        if kind in ("subscription", "resub") and gifter:
            return "gift", "gift", self.t("streamlabs.gifter_gifted_a_sub_to_name", gifter=gifter, name=name), m.get("message")
        if kind in ("subscription", "resub"):
            title = self.t("streamlabs.name_subscribed_for_months", name=name, n=months) if months > 1 else self.t("streamlabs.name_subscribed", name=name)
            return "subscription", "heart", title, m.get("message")
        if kind == "subMysteryGift":
            return "gift", "gift", self.t("streamlabs.name_gifted_subs", name=gifter or name, n=whole(m.get("amount")) or 1), ""
        if kind == "bits":
            return "bits", "sparkle", self.t("streamlabs.name_cheered_bits", name=name, n=whole(m.get("amount"))), m.get("message")
        if kind in ("raid", "raids"):
            return "raid", "group", self.t("streamlabs.name_raided_with_viewers", name=name, n=whole(m.get("raiders") or m.get("viewers"))), ""
        if kind == "host":
            return "host", "tv", self.t("streamlabs.name_hosted_with_viewers", name=name, n=whole(m.get("viewers"))), ""
        if kind == "superchat":
            return "superchat", "chat", self.t("streamlabs.name_sent_a_super_chat", name=name, amount=m.get("displayString") or ""), m.get("comment")
        return None

    @action("scene", "streamlabs.switch_scene", icon="video", active="streamlabs.current.{scene}", select=True, fields=[
        field("scene", "streamlabs.scene", kind="remote", url="/p/streamlabs/scenes"),
    ])
    async def scene(self, scene=""):
        if not scene:
            raise ValueError(self.t("streamlabs.pick_a_scene"))
        self._connected()
        if scene not in self.ids:
            raise ValueError(self.t("streamlabs.no_scene_named", scene=scene))
        await self.call("makeSceneActive", "ScenesService", self.ids[scene])

    @action("previous_scene", "streamlabs.back_to_the_previous_scene", icon="swap", short="streamlabs.previous_scene")
    async def previous_scene(self):
        self._connected()
        if self.live["previous"] not in self.ids:
            raise RuntimeError(self.t("streamlabs.no_previous_scene"))
        await self.call("makeSceneActive", "ScenesService", self.ids[self.live["previous"]])

    @action("collection", "streamlabs.switch_scene_collection", icon="folder", active="streamlabs.collection_on.{collection}", select=True, fields=[
        field("collection", "streamlabs.scene_collection", kind="remote", url="/p/streamlabs/collections"),
    ])
    async def collection(self, collection=""):
        self._connected()
        if collection not in self.collections:
            raise ValueError(self.t("streamlabs.pick_a_scene_collection"))
        if self.live["streaming"] or self.live["recording"]:
            raise RuntimeError(self.t("streamlabs.stop_the_outputs_first"))
        await self.call("load", "SceneCollectionsService", self.collections[collection], wait=30)

    @action("mic", "streamlabs.mute_the_mic", icon="mic", icon_on="mic-off", active="streamlabs.mic_muted")
    async def mic_action(self):
        self._connected()
        if not self.mic:
            raise RuntimeError(self.t("streamlabs.no_mic"))
        await self._mute(self.mic)

    @action("mute", "streamlabs.mute_an_audio_source", icon="volume", icon_on="volume-off", active="streamlabs.muted.{input}", fields=[
        field("input", "streamlabs.audio_source", kind="remote", url="/p/streamlabs/inputs"),
    ])
    async def mute(self, input=""):
        if not input:
            raise ValueError(self.t("streamlabs.pick_an_audio_source"))
        self._connected()
        await self._mute(input)

    @control("volume", "streamlabs.volume_of_a_source", icon="volume", value="streamlabs.volume.{input}", muted="streamlabs.muted.{input}",
             tap="streamlabs.mute", fields=[field("input", "streamlabs.audio_source", kind="remote", url="/p/streamlabs/inputs")])
    async def volume(self, value=0, input=""):
        self._connected()
        source = self.sources.get(input)
        if not source:
            raise RuntimeError(self.t("streamlabs.pick_an_audio_source"))
        await self.call("setDeflection", f'AudioSource["{source}"]', max(0.0, min(1.0, float(value))))

    @action("set_volume", "streamlabs.set_the_volume_of_a_source", icon="volume", fields=[
        field("input", "streamlabs.audio_source", kind="remote", url="/p/streamlabs/inputs"),
        field("level", "streamlabs.level", kind="number", default=50, help="streamlabs.level_help"),
    ])
    async def set_volume(self, input="", level=50):
        await self.volume(value=float(level or 0) / 100, input=input)

    @action("source", "streamlabs.show_or_hide_a_source", icon="layers", active="streamlabs.visible.{scene}.{source}", fields=[
        field("scene", "streamlabs.scene", kind="remote", url="/p/streamlabs/scenes"),
        field("source", "streamlabs.source", kind="remote", url="/p/streamlabs/sources?scene={scene}"),
        field("mode", "streamlabs.what_to_do", kind="select", default="toggle",
              choices=[["toggle", "streamlabs.toggle"], ["show", "streamlabs.show"], ["hide", "streamlabs.hide"]]),
    ])
    async def source(self, scene="", source="", mode="toggle"):
        self._connected()
        item = self.items.get((scene, source))
        if not item:
            raise ValueError(self.t("streamlabs.pick_a_source"))
        now = self.live["visible"].get(scene, {}).get(source)
        await self.call("setVisibility", item, {"show": True, "hide": False}.get(mode, not now))

    @action("filter", "streamlabs.turn_a_filter_on_or_off", icon="sliders", active="streamlabs.filters.{source}.{filter}", fields=[
        field("source", "streamlabs.source", kind="remote", url="/p/streamlabs/filtered", help="streamlabs.filter_source_help"),
        field("filter", "streamlabs.filter", kind="remote", url="/p/streamlabs/filters?source={source}"),
        field("mode", "streamlabs.what_to_do", kind="select", default="toggle",
              choices=[["toggle", "streamlabs.toggle"], ["on", "streamlabs.turn_on"], ["off", "streamlabs.turn_off"]]),
    ])
    async def filter(self, source="", filter="", mode="toggle"):
        self._connected()
        now = self.live["filters"].get(source, {}).get(filter)
        if now is None:
            raise ValueError(self.t("streamlabs.pick_a_source_and_a_filter"))
        await self.call("setVisibility", "SourceFiltersService", self._source(source)["sourceId"], filter, {"on": True, "off": False}.get(mode, not now))

    async def _set_filter(self, source, name, settings):
        # Streamlabs keeps what it is given as all the settings of the filter, and does not tell about the change.
        settings = {**self.filter_settings[source][name], **settings}
        await self.call("setSettings", "SourceFiltersService", self._source(source)["sourceId"], name, settings)
        self.filter_settings[source][name] = settings
        levels = studio.filter_levels(self.filter_kinds[source][name], settings)
        self.live["filter_levels"] = {**self.live["filter_levels"], source: {**self.live["filter_levels"].get(source, {}), name: levels}}
        self._publish()

    @control("filter_level", "streamlabs.level_of_a_filter", icon="sliders", value="streamlabs.filter_levels.{source}.{filter}.{setting}",
             fields=studio.filter_fields("streamlabs"))
    async def filter_level(self, value=0, source="", filter="", setting=""):
        kind = self.filter_kinds.get(source, {}).get(filter)
        if setting not in studio.FILTER_LEVELS.get(kind, {}):
            raise ValueError(self.t("streamlabs.pick_a_filter_setting"))
        await self._set_filter(source, filter, {setting: studio.filter_value(kind, setting, value)})

    @action("set_filter_level", "streamlabs.set_the_level_of_a_filter", icon="sliders", fields=[
        *studio.filter_fields("streamlabs"), field("level", "shared.filter_level", kind="number", default=50, help="shared.filter_level_middle"),
    ])
    async def set_filter_level(self, source="", filter="", setting="", level=50):
        await self.filter_level(value=float(level or 0) / 100, source=source, filter=filter, setting=setting)

    @action("monitoring", "streamlabs.audio_monitoring", icon="headphones", active="streamlabs.monitored.{input}", fields=[
        field("input", "streamlabs.audio_source", kind="remote", url="/p/streamlabs/inputs"),
        field("mode", "streamlabs.what_to_do", kind="select", default="toggle", choices=[
            ["toggle", "streamlabs.toggle"], ["off", "streamlabs.monitor_off"], ["monitor", "streamlabs.monitor_only"], ["both", "streamlabs.monitor_and_output"]]),
    ])
    async def monitoring(self, input="", mode="toggle"):
        self._connected()
        if input not in self.sources:
            raise ValueError(self.t("streamlabs.pick_an_audio_source"))
        if mode not in MONITORING:
            mode = "off" if self.live["monitored"].get(input) else "both"
        await self.call("setSettings", f'AudioSource["{self.sources[input]}"]', {"monitoringType": MONITORING[mode]})

    @action("text", "streamlabs.set_the_text_of_a_source", icon="type", fields=[
        field("input", "streamlabs.text_source", kind="remote", url="/p/streamlabs/texts"),
        field("text", "streamlabs.text", kind="textarea"),
    ])
    async def text(self, input="", text=""):
        source = self._source(input)
        await self.call("updateSettings", source.get("resourceId") or f'Source["{source.get("sourceId")}"]', {"text": str(text)})

    @action("refresh_browser", "streamlabs.refresh_a_browser_source", icon="refresh", fields=[
        field("input", "streamlabs.browser_source", kind="remote", url="/p/streamlabs/browsers"),
    ])
    async def refresh_browser(self, input=""):
        source = self._source(input)
        await self.call("refresh", source.get("resourceId") or f'Source["{source.get("sourceId")}"]')

    @action("properties", "streamlabs.open_source_properties", icon="window", fields=[
        field("input", "streamlabs.source", kind="remote", url="/p/streamlabs/all"),
    ])
    async def properties(self, input=""):
        await self.call("showSourceProperties", "SourcesService", self._source(input).get("sourceId"))

    async def _output(self, mode, on, method):
        if self.ws is None or on is None:
            raise RuntimeError(self.t("streamlabs.isnt_connected"))
        change = mode == "toggle" or (mode == "start") != on
        if change:
            await self.call(method, "StreamingService")
        return change

    @action("record", "streamlabs.recording", icon="record", active="streamlabs.recording", fields=[
        field("mode", "streamlabs.what_to_do", kind="select", default="toggle", choices=MODES),
        field("notify", "shared.notify_me", kind="bool", default=False),
        *studio.follow_ups("start", "stop"),
    ])
    async def record_action(self, mode="toggle", notify=False, then=None, **rest):
        on, before = not self.live["recording"], self.announce
        self.announce = bool(notify)
        if not await self._output(mode, self.live["recording"], "toggleRecording"):
            self.announce = before
            return None
        if on and notify:
            self.notify(self.t("streamlabs.recording_started"))
        actions = then if on else rest.get("else")
        return await self.host.run(actions) if actions else None

    def _recording(self):
        self._connected()
        if not self.live["recording"]:
            raise RuntimeError(self.t("streamlabs.not_recording_now"))

    @action("split", "streamlabs.split_the_recording_file", icon="scissors", short="streamlabs.split")
    async def split(self):
        self._recording()
        await self.call("splitFile", "StreamingService")

    @action("marker", "streamlabs.add_a_marker", icon="bookmark", short="streamlabs.marker")
    async def marker(self):
        self._recording()
        await self.call("addMarker", "MarkersService", "MARKER_1")

    @action("screenshot", "streamlabs.save_a_screenshot", icon="screenshot", short="streamlabs.screenshot")
    async def screenshot(self):
        try:
            await self.call("takeScreenshot", "ScreenshotService")
        except RuntimeError:
            self._connected()
            raise RuntimeError(self.t("streamlabs.screenshot_needs_newer")) from None

    @action("stream", "streamlabs.stream", icon="broadcast", active="streamlabs.streaming", fields=[
        field("mode", "streamlabs.what_to_do", kind="select", default="toggle", choices=MODES),
    ])
    async def stream(self, mode="toggle"):
        await self._output(mode, self.live["streaming"], "toggleStreaming")

    @action("replay", "streamlabs.replay_buffer", icon="repeat", active="streamlabs.replay", fields=[
        field("mode", "streamlabs.what_to_do", kind="select", default="toggle", choices=MODES),
    ])
    async def replay(self, mode="toggle"):
        await self._output(mode, self.live["replay"], "stopReplayBuffer" if self.live["replay"] else "startReplayBuffer")

    @action("save_replay", "streamlabs.save_the_replay", icon="download")
    async def save_replay(self):
        self._connected()
        if not self.live["replay"]:
            raise RuntimeError(self.t("streamlabs.start_the_replay_buffer_first"))
        await self.call("saveReplay", "StreamingService")

    @action("studio", "streamlabs.studio_mode", icon="monitor", active="streamlabs.studio")
    async def studio(self):
        self._connected()
        await self.call("disableStudioMode" if self.live["studio"] else "enableStudioMode", "TransitionsService")

    @action("virtualcam", "streamlabs.virtual_camera", icon="camera", active="streamlabs.virtualcam", fields=[
        field("mode", "streamlabs.what_to_do", kind="select", default="toggle", choices=MODES),
    ])
    async def virtualcam(self, mode="toggle"):
        on = self.live["virtualcam"]
        if not on and mode != "stop" and self.live["camera"] == "notPresent":
            raise RuntimeError(self.t("streamlabs.camera_missing_hint"))
        if self.ws is None or on is None:
            raise RuntimeError(self.t("streamlabs.isnt_connected"))
        if mode == "toggle" or (mode == "start") != on:
            await self.call("stop" if on else "start", "VirtualWebcamService")

    @action("transition", "streamlabs.transition", icon="next")
    async def transition(self):
        self._connected()
        if not self.live["studio"]:
            raise RuntimeError(self.t("streamlabs.turn_on_studio_mode_first"))
        await self.call("executeStudioModeTransition", "TransitionsService")

    @action("test_event", "streamlabs.send_a_test_event", icon="bell", short="streamlabs.test_event", fields=[
        field("kind", "streamlabs.kind_of_event", kind="select", default="follow", choices=[
            ["follow", "streamlabs.follows"], ["subscription", "streamlabs.subscriptions"], ["gift", "streamlabs.gift_subs"],
            ["bits", "streamlabs.bits"], ["tip", "streamlabs.tips"], ["raid", "streamlabs.raids"], ["host", "streamlabs.hosts"],
            ["superchat", "streamlabs.super_chats"], ["member", "streamlabs.members"]]),
    ])
    def test_event(self, kind="follow"):
        kind, where, extra = SAMPLES.get(kind, SAMPLES["follow"])
        text = self.t("streamlabs.this_is_a_test")
        self._alert({"type": kind, "for": where, "message": [{"name": "DashHub", "message": text, "comment": text, **extra}]})

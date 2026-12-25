import asyncio
import html
import re
import sys
from pathlib import Path
from subprocess import DEVNULL
from urllib.parse import quote

import aiohttp
from aiohttp import web

from dashhub.api import Plugin, action, button, field

TYPES = {".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac", ".wma", ".opus"}
OUTPUTS = "/p/soundboard/outputs?first="
LOCAL = {"127.0.0.1", "::1"}
SITE = "https://www.myinstants.com"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; DashHub soundboard)"}
MAX_SIZE = 10 * 1024 * 1024
SOUND_PATH = re.compile(r"/media/sounds/[\w.\-]+\.(?:mp3|wav|ogg)")
RESULT = re.compile(r"""onclick="play\('(/media/sounds/[\w.\-]+\.(?:mp3|wav|ogg))'[^>]*>.*?class="instant-link[^>]*>([^<]+)</a>""", re.S)
RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"{kind}{n}" for kind in ("COM", "LPT") for n in range(1, 10))}


def clean(name):
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", html.unescape(str(name or ""))).strip(" .")[:80].strip(" .") or "sound"
    return name + "_" if name.upper() in RESERVED else name

if sys.platform == "win32":
    RENDER = "\\\\?\\SWD#MMDEVAPI#{}#{{e6327cad-dcec-4949-ae8a-991e976a79d2}}"

    async def play(path, device, volume):
        from winsdk.windows.devices.enumeration import DeviceInformation
        from winsdk.windows.media.core import MediaSource
        from winsdk.windows.media.playback import MediaPlayer
        from winsdk.windows.storage import StorageFile

        loop, player = asyncio.get_running_loop(), MediaPlayer()
        done = loop.create_future()

        def finish(ok):
            return lambda *_: loop.call_soon_threadsafe(lambda: done.done() or done.set_result(ok))

        if device:
            player.audio_device = await DeviceInformation.create_from_id_async(RENDER.format(device))
        player.volume = volume
        player.add_media_ended(finish(True))
        player.add_media_failed(finish(False))
        player.source = MediaSource.create_from_storage_file(await StorageFile.get_file_from_path_async(str(path)))
        player.play()
        return lambda: (player.close(), finish(True)()), done

elif sys.platform.startswith("linux"):
    from dashhub.xdg import clean_env

    async def play(path, device, volume):
        args = [f"--device={device}"] if device else []
        proc = await asyncio.create_subprocess_exec("paplay", *args, f"--volume={round(volume * 65536)}", str(path),
                                                    env=clean_env(), stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL)

        async def wait():
            return await proc.wait() == 0

        return lambda: proc.returncode is None and proc.kill(), asyncio.ensure_future(wait())

elif sys.platform == "darwin":
    from dashhub.macos.player import play_file as play

else:
    raise ImportError("The soundboard needs Windows, macOS or Linux")


class Soundboard(Plugin):
    id = "soundboard"
    name = "soundboard.name"
    category = "sound"
    keywords = ["MyInstants"]
    system = True
    icon = "megaphone"
    interval = 5
    on_demand = True
    description = "soundboard.description"
    settings = [
        field("device", "soundboard.output", kind="remote", url=OUTPUTS + "mic", default="mic", quick=True, help="soundboard.output_help"),
        field("monitor", "soundboard.also_play_on", kind="remote", url=OUTPUTS + "pc", default="pc", quick=True, help="soundboard.also_play_on_help"),
        field("folder", "soundboard.folder", default="", quick=True, help="soundboard.folder_help"),
    ]
    presets = [button("soundboard.soundboard_sound", "megaphone", "soundboard.play", sound="", device="", volume=100, again="stop")]

    widgets = [dict(type="soundboard.board", may=["soundboard.play"], label="soundboard.board", icon="megaphone", w=6, h=4, fields=[
        field("sounds", "soundboard.sounds_shown", kind="remote", multi=True, url="/p/soundboard/sounds", help="soundboard.sounds_shown_help"),
        field("volume", "soundboard.volume", kind="range", default=100, min=0, max=100, step=5, plus="soundboard.percent"),
    ])]

    async def start(self):
        self.playing, self.cast = {}, set()
        self.folder_path().mkdir(parents=True, exist_ok=True)
        self._publish()

    async def stop(self):
        await self.stop_all()

    async def poll(self):
        self.publish([{"name": f.name, "label": f.stem} for f in self._files()], part="files")

    def folder_path(self):
        return Path(self.config.get("folder") or self.data_dir / "soundboard").expanduser()

    def _publish(self):
        self.publish({"busy": bool(self.playing), "playing": dict.fromkeys(self.playing, True)})

    def routes(self):
        return [("GET", "sounds", self._sounds), ("GET", "outputs", self._outputs), ("GET", "library", self._library), ("GET", "file", self._file),
                ("GET", "find", self._find), ("POST", "get", self._get), ("POST", "rename", self._rename), ("POST", "remove", self._remove)]

    def _files(self):
        folder = self.folder_path()
        return sorted((f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in TYPES), key=lambda f: f.name.lower()) if folder.is_dir() else []

    def _sound(self, name):
        path = self.folder_path() / Path(str(name or "")).name
        if path.suffix.lower() not in TYPES or not path.is_file():
            raise web.HTTPNotFound(text=self.t("soundboard.this_sound_is_missing"))
        return path

    def _free(self, stem, suffix):
        path, n = self.folder_path() / (stem + suffix), 1
        while path.exists():
            n += 1
            path = self.folder_path() / f"{stem} ({n}){suffix}"
        return path

    @staticmethod
    def _pc_only(req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()

    async def _sounds(self, _req):
        return web.json_response([{"value": f.name, "label": f.stem, "icon": "music"} for f in self._files()])

    async def _library(self, _req):
        return web.json_response([{"name": f.name, "label": f.stem, "size": f.stat().st_size} for f in self._files()])

    async def _file(self, req):
        return web.FileResponse(self._sound(req.query.get("name")))

    async def _find(self, req):
        self._pc_only(req)
        query, page = req.query.get("q", "").strip(), min(max(int(req.query.get("page") or 1), 1), 50)
        url = f"{SITE}/en/search/?name={quote(query)}&page={page}" if query else f"{SITE}/en/index/us/?page={page}"
        try:
            async with self.http.get(url, headers=HEADERS) as res:
                res.raise_for_status()
                page_html = await res.text()
        except (aiohttp.ClientError, asyncio.TimeoutError):
            raise web.HTTPBadGateway(text=self.t("soundboard.myinstants_unreachable"))
        found = [{"path": path, "title": html.unescape(title).strip(), "url": SITE + path} for path, title in RESULT.findall(page_html)]
        return web.json_response({"results": found, "more": len(found) >= 30})

    async def _get(self, req):
        self._pc_only(req)
        body = await req.json()
        path = str(body.get("path") or "")
        if not SOUND_PATH.fullmatch(path):
            raise web.HTTPBadRequest(text=self.t("soundboard.this_sound_is_missing"))
        suffix = Path(path).suffix.lower()
        target = self._free(clean(body.get("title") or Path(path).stem), suffix)
        data = bytearray()
        try:
            async with self.http.get(SITE + path, headers=HEADERS) as res:
                res.raise_for_status()
                async for chunk in res.content.iter_chunked(65536):
                    data += chunk
                    if len(data) > MAX_SIZE:
                        raise web.HTTPRequestEntityTooLarge(max_size=MAX_SIZE, actual_size=len(data), text=self.t("soundboard.too_big"))
        except (aiohttp.ClientError, asyncio.TimeoutError):
            raise web.HTTPBadGateway(text=self.t("soundboard.myinstants_unreachable"))
        self.folder_path().mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        await self.poll()
        return web.json_response({"name": target.name})

    async def _rename(self, req):
        self._pc_only(req)
        body = await req.json()
        path = self._sound(body.get("name"))
        target = path.with_name(clean(body.get("to")) + path.suffix)
        if target.exists() and not target.samefile(path):
            raise web.HTTPConflict(text=self.t("soundboard.name_taken"))
        if target != path:
            self._stop(path.name)
            path.rename(target)
            await self.poll()
        return web.json_response({"name": target.name})

    async def _remove(self, req):
        self._pc_only(req)
        paths = [self._sound(name) for name in (await req.json()).get("names") or []]
        for path in paths:
            self._stop(path.name)
            path.unlink()
        await self.poll()
        return web.json_response({"removed": len(paths)})

    async def _defaults(self):
        found = getattr(self.host.plugins["windows"], "audio_defaults", None)
        return await found() if found else {}

    async def _outputs(self, req):
        first, defaults = req.query.get("first"), await self._defaults()
        named = lambda key, value: {"value": value, "label": self.t(key) + (f" ({defaults[value][1]})" if defaults.get(value) else "")}
        entries = {"mic": named("soundboard.the_pcs_microphone", "mic"), "pc": named("soundboard.the_pcs_sound_output", "pc")}
        head = {"same": [{"value": "", "label": self.t("soundboard.the_output_of_the_extension")}, *entries.values()],
                "mic": [entries["mic"], entries["pc"]],
                "pc": [entries["pc"], {"value": "none", "label": self.t("soundboard.nowhere_else")}]}[first]
        far = [] if first == "mic" else self.host.speaker_choices(self.host.screen_addresses())
        return web.json_response([*head, *await self.host.plugins["windows"].audio_devices("output"), *far])

    def _far(self, value):
        owner, _, target = value.partition(":")
        if owner in ("screens", "screen"):
            return owner, target
        plugin = self.host.plugins.get(owner)
        return (owner, target) if plugin and target and type(plugin).speakers is not Plugin.speakers else None

    async def _cast(self, path, level, owner, target):
        if path.parent != self.folder_path():
            raise ValueError(self.t("soundboard.only_the_sounds_folder_can_cast"))
        link = f"p/soundboard/file?name={quote(path.name)}"
        if owner in ("screens", "screen"):
            self.host.publish("sound", {"url": "/" + link, "channel": "soundboard", "volume": level}, ips=[target] if target else None)
            return
        plugin = self.host.plugins[owner]
        if not self.host.enabled(plugin):
            raise ValueError(self.t("soundboard.this_output_is_not_available"))
        await plugin.play_sound(target, self.host.settings["hub_url"] + link)

    async def _target(self, value):
        if value == "mic":
            return ((await self._defaults()).get("mic") or ("",))[0]
        return "" if value in ("pc", "none") else value

    @action("play", "soundboard.play_a_sound_on_the_pc", icon="megaphone", active="soundboard.playing.{sound}", fields=[
        field("sound", "soundboard.sound", kind="remote", url="/p/soundboard/sounds", custom=True, help="soundboard.sound_help"),
        field("volume", "soundboard.volume", kind="range", default=100, min=0, max=100, step=5, plus="soundboard.percent"),
        field("again", "soundboard.pressed_while_it_plays", kind="select", default="stop",
              choices=[["stop", "soundboard.stop_it"], ["restart", "soundboard.start_it_again"], ["overlap", "soundboard.play_it_over_itself"]]),
        field("device", "soundboard.output", kind="remote", url=OUTPUTS + "same", default="", advanced=True),
    ])
    async def play(self, sound="", volume=100, again="stop", device=""):
        sound = str(sound or "").strip()
        path = Path(sound).expanduser() if Path(sound).is_absolute() else self.folder_path() / Path(sound).name
        if not sound or not path.is_file():
            raise ValueError(self.t("soundboard.this_sound_is_missing"))
        if sound in self.playing and again != "overlap":
            self._stop(sound)
            if again == "stop":
                return
        monitor = self.config.get("monitor")
        main = await self._target(device or self.config.get("device") or "pc")
        outputs = dict.fromkeys([main, *([await self._target(monitor)] if monitor and monitor != "none" else [])])
        level = min(max(float(volume if volume not in (None, "") else 100) / 100, 0), 1)
        handles = self.playing.setdefault(sound, [])
        try:
            for output in outputs:
                if far := self._far(output):
                    await self._cast(path, level, *far)
                    self.cast.add(sound)
                    continue
                handles.append(await play(path, output, level))
                asyncio.ensure_future(self._watch(sound, handles[-1]))
        finally:
            if not handles:
                del self.playing[sound]
            self._publish()

    async def _watch(self, sound, handle):
        stop, done = handle
        ok = await done
        handles = self.playing.get(sound, [])
        if handle in handles:
            handles.remove(handle)
            stop()
            if not ok and not handles:
                self.notify(self.t("soundboard.cant_play_this_file", name=Path(sound).name))
        if not handles:
            self.playing.pop(sound, None)
        self._publish()

    def _stop(self, sound):
        for stop, _ in self.playing.pop(sound, []):
            stop()
        if sound in self.cast:
            self.cast.discard(sound)
            self.host.publish("sound", {"channel": "soundboard", "stop": True})
        self._publish()

    @action("stop", "soundboard.stop_every_sound", icon="stop", short="soundboard.stop_sounds", active="soundboard.busy")
    async def stop_all(self):
        for sound in list(self.playing):
            self._stop(sound)
        self.host.publish("sound", {"channel": "soundboard", "stop": True})

    @action("folder", "soundboard.open_the_sounds_folder", icon="folder", short="soundboard.sounds_folder")
    async def open_folder(self):
        return await self.host.run([{"do": "windows.open", "target": str(self.folder_path())}])

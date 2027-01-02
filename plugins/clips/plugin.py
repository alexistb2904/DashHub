import asyncio
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from functools import partial
from pathlib import Path

import psutil
from aiohttp import web

from dashhub.core import i18n
from dashhub.platform import focus, overlay, xdg
from dashhub.toolkit import studio
from dashhub.api import Plugin, action, button, field, preset

from .ear import LIMITS, Ear, said
from .engine import Failed
from .plan import LOOKED, PROFILES, bounded, chosen, listening, numbers, plan, sources, stirred

if sys.platform.startswith("linux"):
    from . import linux
    from .linux import Recorder as Engine
else:
    from .engine import Native as Engine

LINUX = sys.platform.startswith("linux")
TOGETHER = not LINUX  # one program records every screen, where Linux has one for each
WAITS = (2, 5, 15, 60)
STEADY = 60  # a recording this long means the trouble before it is over
SAVE_LIMIT = 90
START_LIMIT = 20
LOOK_AGAIN = 60  # between two looks for a chosen screen that is not plugged in
CLICKABLE = 3600
OUT_OF_GAME = 1  # seconds between two looks at whether a full screen app is still in front
LOOK_LIMIT, READ_LIMIT = 1, 10
REST = 5  # seconds after a clip in which the end of the same laugh does not make another one
CAN_HEAR = importlib.util.find_spec("wasmtime") is not None
# A picture that moves more than before makes a clip of a softer reaction, and one where nothing moves asks for a stronger one.
EAGER = {True: 0.7, None: 1, False: 1.8}
SPARE = 500_000_000
GAME, CALL = ("game", "game_or_call"), ("call", "game_or_call")
LENGTHS = [["15", "clips.s15"], ["20", "clips.s20"], ["30", "clips.s30"], ["60", "clips.m1"], ["120", "clips.m2"], ["300", "clips.m5"], ["600", "clips.m10"]]
HALF = re.compile(r" \d{4}-\d\d-\d\d \d\d\.\d\d\.\d\d( screen \d+)?[ ()_\d]*\.mp4\.part$")
BANKS = [[bank, f"clips.bank_{bank}", f"clips.bank_{bank}_words"] for bank in ("surprise", "win", "anger", "laugh", "clip", "kills", "fear")]
RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"{kind}{n}" for kind in ("COM", "LPT") for n in range(1, 10))}


def videos():
    home = Path.home()
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
                return Path(os.path.expandvars(winreg.QueryValueEx(key, "My Video")[0]))
        except OSError:
            return home / "Videos"
    if sys.platform == "darwin":
        return home / "Movies"
    try:
        named = re.search(r'^XDG_VIDEOS_DIR="(.+)"', (home / ".config" / "user-dirs.dirs").read_text("utf-8"), re.M)
    except (OSError, UnicodeDecodeError):
        named = None
    return Path(named[1].replace("$HOME", str(home))) if named else home / "Videos"


def file_name(game, at):
    game = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "", str(game or "")).strip(" .")[:60].strip(" .")
    if game.upper().partition(".")[0] in RESERVED:
        game += "_"
    return f"{game or 'Clip'} {at:%Y-%m-%d %H.%M.%S}"


def free_path(folder, stem):
    path, n = folder / f"{stem}.mp4", 1
    while path.exists() or path.with_name(path.name + ".part").exists():
        n += 1
        path = folder / f"{stem} ({n}).mp4"
    return path


def sweep(folder):
    """Makes the folder, and removes what a recording stopped in the middle of a clip has left there."""
    folder.mkdir(parents=True, exist_ok=True)
    for left in folder.glob("*.mp4.part"):
        if HALF.search(left.name):
            left.unlink(missing_ok=True)


def room_at(folder):
    while not folder.exists() and folder.parent != folder:
        folder = folder.parent
    return shutil.disk_usage(folder).free


def monitor_at(area):
    from dashhub.screen_vision.display import DisplayCapture, monitor_metadata

    display = DisplayCapture()
    try:
        display.select(1)
        found = monitor_metadata(display._monitors)
    finally:
        display.close()
    here = next((m for m in found if area and [m["left"], m["top"]] == list(area[:2])), None) or next((m for m in found if m["is_primary"]), found[0])
    return here["monitor"]


class Take:
    """The recording of one screen."""

    def __init__(self, planned, number, engine, index, problem):
        self.plan, self.number, self.engine, self.index, self.problem = planned, number, engine, index, problem
        self.ready = None
        self.deaf = {}
        self.since = time.monotonic()


class Moment:
    """A reaction that was heard, until the seconds after it are recorded too."""

    def __init__(self, before, after):
        self.at, self.before = time.monotonic(), before
        self.until, self.limit = self.at + after, self.at + 2 * after
        self.why, self.cut_short, self.task = [], asyncio.Event(), None


class Film:
    """A video being recorded, with one file for each screen."""

    def __init__(self):
        self.done, self.takes = [], []
        self.task = self.code = None
        self.ending = self.paused = False
        self.notify = True
        self.spent, self.since = 0, time.monotonic()

    def length(self):
        return self.spent + (0 if self.paused else time.monotonic() - self.since)

    def pause(self, on):
        self.spent, self.since, self.paused = self.length(), time.monotonic(), on


class Clips(Plugin):
    id = "clips"
    name = "clips.name"
    description = "clips.description"
    icon = "film"
    category = "clips"
    system = True
    opt_in = True
    experimental = True
    always = True
    interval = 2
    settings = [
        *([field("engine", "clips.recorder", kind="installs", url="/p/clips/recorder", help="clips.recorder_help")] if LINUX else []),
        field("microphone", "clips.microphone", kind="levels", url="/p/clips/microphones", section="clips.sound", single=True, icon="mic", icon_off="mic-off",
              default=[{"value": "input:default", "label": "", "level": 100, "on": False}]),
        field("sources", "clips.sources", kind="levels", url="/p/clips/sources", custom=True, icon="volume", icon_off="volume-off", placeholder="clips.add_source",
              default=[{"value": "output:default", "label": "", "level": 100}], help="clips.sources_linux_help" if LINUX else "clips.sources_help"),
        field("when", "clips.when", kind="variant", section="clips.recording", default="always", help="clips.when_help", choices=[
            ["always", "clips.when_always"], ["game", "clips.when_game"], ["call", "clips.when_call"], ["game_or_call", "clips.when_game_or_call"], ["manual", "clips.when_manual"]],
            icons={"always": "repeat", "game": "gamepad", "call": "headphones", "game_or_call": "layers", "manual": "power"}),
        field("screens", "clips.screens", kind="screens", url="/p/clips/screens", default=[], help="clips.screen_wayland_help" if LINUX and linux.wayland() else "clips.screens_help"),
        field("profile", "clips.profile", kind="variant", default="auto", sets=PROFILES, choices=[
            ["auto", "clips.profile_auto"], ["low", "clips.profile_low"], ["medium", "clips.profile_medium"], ["high", "clips.profile_high"],
            ["ultimate", "clips.profile_ultimate"], ["custom", "clips.profile_custom"]]),
        field("seconds", "clips.length", kind="select", default="auto", custom=True, help="clips.length_help", choices=[["auto", "clips.auto"], *LENGTHS]),
        field("auto", "clips.auto_clips", kind="bool", section="clips.reactions_section", default=False, help="clips.auto_clips_help" if CAN_HEAR else "clips.auto_clips_unsupported"),
        field("reactions", "clips.reactions", kind="multi", default=["laugh", "shout", "words"], when="auto", choices=[
            ["laugh", "clips.reaction_laugh"], ["shout", "clips.reaction_shout"], ["words", "clips.reaction_words"]]),
        field("before", "clips.before", kind="select", default="30", custom=True, when="auto", choices=[["10", "clips.s10"], *LENGTHS[:5]]),
        field("after", "clips.after", kind="select", default="20", custom=True, when="auto", help="clips.after_help", choices=[
            ["0", "clips.right_away"], ["5", "clips.s5"], ["10", "clips.s10"], *LENGTHS[:4]]),
        field("sensitivity", "clips.sensitivity", kind="select", default="medium", when="auto", help="clips.sensitivity_help", choices=[
            ["low", "clips.sensitivity_low"], ["medium", "clips.sensitivity_medium"], ["high", "clips.sensitivity_high"]]),
        field("speech", "clips.speech", kind="installs", url="/p/clips/speech", when="auto", help="clips.speech_help"),
        field("banks", "clips.words", kind="banks", default={"kills": {"on": False}, "fear": {"on": False}}, when="auto", help="clips.words_help",
              choices=[*BANKS, ["own", "clips.bank_own", ""]]),
        field("vision_capture", "clips.read_screen", kind="bool", default=False, when="auto", help="clips.read_screen_help"),
        field("shortcut", "clips.shortcut", kind="keys", section="clips.saved_clips", default="", help="clips.shortcut_linux_help" if LINUX else "clips.shortcut_help"),
        field("folder", "clips.folder", kind="folder", default=str(videos() / "DashHub"), help="clips.folder_help"),
        field("banner", "clips.banner", kind="bool", default=True),
        field("desktop", "clips.desktop", kind="bool", default=True),
        field("resolution", "clips.resolution", kind="select", default="auto", advanced=True, choices=[
            ["auto", "clips.auto"], ["720", "720p"], ["1080", "1080p"], ["1440", "1440p"], ["2160", "4K"], ["screen", "clips.like_screen"]]),
        field("fps", "clips.fps", kind="select", default="auto", custom=True, advanced=True, choices=[
            ["auto", "clips.auto"], ["15", "15"], ["24", "24"], ["30", "30"], ["60", "60"], ["90", "90"], ["120", "120"], ["screen", "clips.like_screen_rate"]]),
        field("bitrate", "clips.bitrate", kind="select", default="auto", custom=True, advanced=True, help="clips.bitrate_help", choices=[
            ["auto", "clips.auto"], *([n, n] for n in ("4", "8", "12", "20", "30", "50", "80", "100"))]),
        field("quality", "clips.quality", kind="select", default="auto", advanced=True, when="bitrate=auto", help="clips.quality_help", choices=[
            ["auto", "clips.auto"], ["light", "clips.light"], ["balanced", "clips.balanced"], ["high", "clips.high"]]),
        field("format", "clips.format", kind="remote", url="/p/clips/formats", default="h264", advanced=True, help="clips.format_help"),
    ]
    presets = [
        button("clips.short_save", "download", "clips.save", keywords=["clip", "replay", "highlight", "save clip", "sauver le clip", "instant replay"], seconds=""),
        button("clips.short_record", "repeat", "clips.record", icon_on="stop", mode="toggle", keywords=["clip", "replay", "record", "enregistrer"]),
        button("clips.short_video", "record", "clips.video", icon_on="stop", mode="toggle",
               keywords=["record", "recording", "rec", "video", "screen recording", "enregistrer", "enregistrement", "start recording"]),
        button("clips.short_video_pause", "pause", "clips.video_pause", icon_on="play", mode="toggle", keywords=["pause", "record", "enregistrement"]),
        preset("clips.video_time", "record", "value", w=4, h=2, label="clips.video_time", icon="record", text="{clips_time.video}"),
        button("clips.short_folder", "folder", "clips.folder", keywords=["clip", "video"]),
    ]

    async def start(self):
        # Up to 0.4.8, a clip showed a single screen.
        if (screen := self.config.pop("screen", None)) and not self.config.get("screens"):
            self.config["screens"] = [screen]
        self.takes = {}
        self.wanted_screens, self.lacking = [], False
        self.lock = asyncio.Lock()
        self.machine = None
        self.looked = float("-inf")
        self.key = self.volumes = None
        self.asked = None  # what a button or an automation asked for, until the rule of the settings changes its mind
        self.rule = None
        self.problem = None
        self.retry_at, self.failures = 0, 0
        self.saves, self.number = {}, 0
        self.film, self.films, self.filming = None, {}, asyncio.Lock()
        self.last = None
        self.ear = self.moment = None  # the moment a new reaction adds to, among those not saved yet
        self.moments, self.looks = set(), {}
        self.rested, self.closing = 0, False
        self.shown = None
        self.to_open = None
        self._publish()
        self.publish({"video": ""}, part="time")

    async def stop(self):
        if self.to_open:
            self.to_open.cancel()
        if self.film and self.film.task:
            await self._end(self.film)
            await asyncio.wait({self.film.task}, timeout=SAVE_LIMIT + 5)
        async with self.lock:
            await self._close()

    async def configure(self):
        self.retry_at = self.failures = 0
        await self._sync()

    async def poll(self):
        await self._sync()

    def _value(self, key):
        value = self.config.get(key)
        return next(f.get("default") for f in self.settings if f["key"] == key) if value in (None, "") else value

    def shortcuts(self):
        keys = self.config.get("shortcut")
        return [(keys, "save")] if keys else []

    def _hears(self):
        return CAN_HEAR and bool(self._value("auto"))

    def _around(self):
        return bounded(self._value("before"), 30, 1, 600), bounded(self._value("after"), 20, 0, 300)

    def _screens_wanted(self):
        value = self.config.get("screens")
        return [str(s) for s in value] if isinstance(value, list) and not (LINUX and linux.wayland()) else []

    def _ready(self):
        return [take for take in self.takes.values() if take.ready and take.engine.alive]

    def _trouble(self):
        return self.problem or next((take.problem for take in self.takes.values() if take.problem), None)

    def _state(self, name):
        return self.host.state.get(name) or {}

    def wanted(self):
        return self._value("when") in (*GAME, *CALL)

    def watching(self):
        when = self._value("when")
        return [*(["games"] if when in GAME else []), *(["discord"] if when in CALL else [])]

    def _rule(self):
        when = self._value("when")
        return (when == "always" or when in GAME and bool(self._state("games").get("playing"))
                or when in CALL and bool(self._state("discord").get("channel")))

    def _wished(self):
        rule = self._rule()
        if rule != self.rule:
            self.rule, self.asked = rule, None
        return rule if self.asked is None else self.asked

    def _on(self):
        return self._wished() or self.film is not None

    async def _sync(self):
        async with self.lock:
            try:
                if self._on():
                    await self._record()
                else:
                    await self._close()
                    self.problem, self.retry_at, self.failures = None, 0, 0
            except Failed as e:
                self._failed(e.code, e.detail)
            except OSError as e:
                self._failed("folder", str(e))
        self._publish()

    async def _record(self):
        heard = sources([row for key in ("microphone", "sources") for row in self.config.get(key, self._value(key)) or []])
        around, microphone = 0, []
        if self._hears():
            before, after = self._around()
            # A second reaction makes the clip longer, up to twice the time after the first.
            around = before + 2 * after + (READ_LIMIT if self._value("vision_capture") else 0)
            microphone = self.config.get("microphone", self._value("microphone")) or [{"value": "input:default"}]
        heard = listening(heard, microphone)
        volumes = [s["level"] for s in heard]
        key = json.dumps([{k: self._value(k) for k in ("resolution", "fps", "seconds", "bitrate", "quality", "format", "folder")},
                          [(s["kind"], s["id"], s["ear"], LINUX and s["level"] > 0) for s in heard], around])
        wanted = self._screens_wanted()
        # Another setting would cut the video in two, so it waits for its end.
        if self.films and key != self.key:
            return
        if key != self.key:
            await self._close()
        elif volumes != self.volumes:
            for engine in {take.engine for take in self.takes.values()}:
                if engine.alive:
                    await engine.levels(heard)
        self.key, self.volumes, self.heard = key, volumes, heard
        now = time.monotonic()
        settled = bool(self.takes) and wanted == self.wanted_screens and all(take.engine.alive for take in self.takes.values())
        absent = self.lacking or any(take.problem for take in self.takes.values())
        if self.films or settled and not (absent and now - self.looked > LOOK_AGAIN) or now < self.retry_at:
            return
        self.looked = now
        self.machine = await Engine(None).look()
        self.problem = None
        present = {s["id"] for s in self.machine["monitors"]}
        # With every screen off there is nothing to choose from, and the recorder waits for them by itself.
        if not present and settled:
            return
        folder = self._folder()
        if not any(take.engine.alive for take in self.takes.values()):
            await asyncio.to_thread(sweep, folder)
        # On Linux the recorder keeps the sound compressed, which hardly counts.
        kept = 0 if LINUX else len(heard)
        screens, number = chosen(self.machine, wanted), numbers(self.machine)
        # One that has just been unplugged is waited for: starting again without it would empty the memory of the others.
        away = {name: take.plan for name, take in self.takes.items() if TOGETHER and name in wanted and name not in present and take.engine.alive}
        plans = {s["id"]: {**plan(self.config, self.machine, psutil.virtual_memory().total, kept, s, len(screens) + len(away), around), "folder": str(folder), "strict": len(wanted) > 1}
                 for s in screens} | away
        self.wanted_screens, self.lacking = wanted, not present or bool(set(wanted) - present)
        if dropped := [name for name in self.takes if name not in plans]:
            await self._close(None if TOGETHER else dropped)
            self.key = key
        for group in [list(plans)] if TOGETHER else [[name] for name in plans]:
            before = [self.takes.get(name) for name in group]
            # What stays the same keeps what it has in memory.
            if all(take and take.engine.alive and take.plan == plans[name] for name, take in zip(group, before)):
                continue
            await self._close(group)
            takes = []
            engine = Engine(lambda event, takes=takes: self._told(takes, event))
            for name, old in zip(group, before):
                take = self.takes[name] = Take(plans[name], number.get(name) or old.number, engine, len(takes), old and old.problem)
                takes.append(take)
            try:
                await engine.open([take.plan for take in takes], heard)
            except Failed as e:
                self._failed(e.code, e.detail, takes)

    async def _close(self, names=None):
        self.closing = True
        try:
            await self._shut(names)
        finally:
            self.closing = False

    async def _shut(self, names):
        if self.moments:
            for moment in self.moments:
                moment.cut_short.set()
            await asyncio.wait({moment.task for moment in self.moments}, timeout=SAVE_LIMIT)
        if names is None and self.ear:
            self.ear.close()
            self.ear = None
        closing = {name: take for name, take in self.takes.items() if names is None or name in names}
        # A game often ends right after the moment worth keeping, so a clip being written is finished first.
        if waiting := [waiting for _, waiting, take in self.saves.values() if take in closing.values()]:
            await asyncio.wait(waiting, timeout=SAVE_LIMIT)
        for take in closing.values():
            take.ready = None
        for name, take in closing.items():
            await take.engine.close()
            self._drop("stopped", [take])
            del self.takes[name]
        if names is None:
            self.key = None

    def _folder(self):
        return Path(self._value("folder")).expanduser()

    def _failed(self, code, detail="", takes=(), refused=False):
        print(f"clips: {code} {detail}".strip(), flush=True)
        if any(take.ready and time.monotonic() - take.since > STEADY for take in takes):
            self.failures = 0
        # Asking again for a screen the owner has just refused to share would open the same window over and over.
        self.retry_at = float("inf") if refused else time.monotonic() + WAITS[min(self.failures, len(WAITS) - 1)]
        self.failures += 1
        if not takes:
            self.problem = code
        for take in takes:
            take.problem, take.ready = code, None
        self._drop(code, takes)

    def _drop(self, code, takes):
        # On Linux, a video has a recorder of its own.
        for _, waiting, take in (*self.saves.values(), *(self.films.values() if TOGETHER else ())):
            if take in takes and not waiting.done():
                waiting.set_exception(Failed(code))

    def _told(self, takes, event):
        kind, source, take = event.get("event"), event.get("source"), takes[event.get("screen", 0)]
        if take not in self.takes.values():
            return
        if kind == "voice":
            # On Linux each screen has a recorder, and each recorder an ear.
            if take.engine is next(iter(self.takes.values())).engine and self._hears() and not self.closing:
                self.ear = self.ear or Ear(self._reacted, self._spoke)
                self.ear.feed(event["pcm"])
            return
        if kind == "looked":
            if (waiting := self.looks.get(event["id"])) and not waiting.done():
                waiting.set_result(event["motion"])
            return
        if kind == "ready":
            take.ready, take.problem, self.problem = event, None, None
        elif kind in ("saved", "recorded", "failed"):
            _, waiting, _ = self.saves.get(event.get("id")) or self.films.get(event.get("id")) or (None, None, None)
            if waiting and not waiting.done():
                waiting.set_result(event) if kind != "failed" else waiting.set_exception(Failed(event.get("code"), event.get("detail")))
        elif kind == "gone" and event.get("halted"):
            self.asked = False
            for take in takes:
                take.ready = None
            self._drop("stopped", takes)
        elif kind == "gone":
            self._failed(event["code"], event.get("detail", ""), takes, event.get("refused", False))
        elif kind == "error":
            print(f"clips: {event.get('code')} {event.get('detail')}", flush=True)
            if source is None:
                take.problem, take.ready = event.get("code"), None
            else:
                take.deaf[source] = event.get("code")
        elif kind == "recovered":
            if source is None:
                take.problem = None
            else:
                take.deaf.pop(source, None)
        self._publish()

    def _publish(self):
        taking, trouble = self._ready(), self._trouble()
        first = taking[0].ready if taking else {}
        self.publish({"recording": bool(taking), "on": bool(self.rule if self.asked is None else self.asked), "problem": self._text(trouble) if trouble else "",
                      "seconds": taking[0].plan["seconds"] if taking else 0, "saving": len(self.saves), "width": first.get("width", 0), "height": first.get("height", 0),
                      "fps": first.get("fps", 0), "last": self.last or {},
                      "video": self.film is not None, "video_paused": bool(self.film and self.film.paused)})
        status = self.status()
        if status != self.shown:
            self.shown = status
            self.host.publish("manifest", {})

    def redact(self, key, value):
        return {**value, "last": {}} if isinstance(value, dict) else value

    def _text(self, code):
        known = {"config", "encoder", "screen", "no_screen", "hybrid", "audio", "app_audio", "no_device", "microphone", "permission", "write", "empty",
                 "missing", "media_pack", "stopped", "no_ear", "no_recorder", "old_system", "folder", "full"}
        key = f"clips.error_{code if code in known else 'stopped'}"
        return self.t(key)

    def status(self):
        taking, trouble = self._ready(), self._trouble()
        if trouble and not taking:
            return "error", self._text(trouble), {"no_recorder": "engine", "folder": "folder"}.get(trouble)
        if not (self.rule if self.asked is None else self.asked):
            when = self._value("when")
            off = [p for p in self.watching() if p not in self.host.plugins or not self.host.enabled(self.host.plugins[p])]
            if off and self.asked is None:
                return "warn", self.t("clips.needs_games" if "games" in off else "clips.needs_discord"), "when"
            return "ok", self.t("clips.waiting" if when in (*GAME, *CALL) and self.asked is None else "clips.off")
        if not taking:
            return "ok", self.t("clips.starting")
        r, length, megabytes = taking[0].ready, self._length(taking[0].plan["seconds"]), sum(take.plan["megabytes"] for take in taking)
        if len(taking) > 1:
            text = self.t("clips.recording_screens", n=len(taking), length=length, megabytes=megabytes,
                          screens=", ".join(f"{take.ready['width']} × {take.ready['height']}, {self._rate(take)}" for take in taking))
        else:
            text = self.t("clips.recording_now", width=r["width"], height=r["height"], fps=r["fps"], length=length,
                          format=f"{'H.265' if r.get('hevc') else 'H.264'}, {self._rate(taking[0])}", megabytes=megabytes)
        for take in self.takes.values():
            if take.problem:
                return "warn", f"{self.t('clips.screen_n', n=take.number)}: {self._text(take.problem)} {text}", "screens"
        if self.problem:
            return "warn", f"{self._text(self.problem)} {text}"
        for source, code in sorted({source: code for take in taking for source, code in take.deaf.items()}.items()):
            return "warn", f"{self._name(source)}: {self._text(code)} {text}", "microphone" if self.heard[source]["kind"] == "input" else "sources"
        if self.ear and self.ear.broken:
            return "warn", f"{self.t('clips.auto_clips_unsupported')} {text}", "auto"
        if not r.get("hardware"):
            return "warn", f"{self.t('clips.on_processor')} {text}"
        return "ok", text

    def _name(self, index):
        source = self.heard[index]
        return self.t({"output": "clips.default_output", "input": "clips.default_input"}[source["kind"]]) if source["id"] == "default" else source["label"]

    def _rate(self, take):
        return self.t("clips.mbps", n=round(take.plan["bitrate"] / 1_000_000))

    def _length(self, seconds):
        return self.t("clips.n_minutes", n=seconds // 60) if seconds % 60 == 0 else self.t("clips.n_seconds", n=seconds)

    @action("save", "clips.save_a_clip", icon="download", fields=[
        field("seconds", "clips.length", kind="select", default="", custom=True, help="clips.save_length_help", choices=[["", "clips.whole"], *LENGTHS])])
    async def save(self, seconds=""):
        taking = self._ready()
        if not taking:
            trouble = self._trouble()
            raise RuntimeError(self._text(trouble) if trouble else self.t("clips.not_recording"))
        whole = taking[0].plan["seconds"]
        await self._keep(taking, bounded(seconds, whole, 1, whole))

    async def _keep(self, taking, length, moment=None):
        folder, why = Path(taking[0].plan["folder"]), ", ".join(moment.why) if moment else ""
        try:
            if await asyncio.to_thread(room_at, folder) < SPARE + sum(take.plan["bitrate"] for take in taking) // 8 * length * 2:
                raise Failed("full")
            await asyncio.to_thread(folder.mkdir, parents=True, exist_ok=True)
            stem = self._stem(why)
            orders = [self._claim(self.saves, folder, stem, take, len(taking) > 1) for take in taking]
            paths = [self.saves[number][0] for number in orders]
            saved = await asyncio.gather(*(self._save(number, length) for number in orders), return_exceptions=True)
            done = [(path, event) for path, event in zip(paths, saved) if isinstance(event, dict)]
            if done:
                path, seconds = done[0][0], done[0][1]["seconds"]
                title = self.t("clips.saved_by_itself", why=why) if why else self.t("clips.saved") if len(done) == 1 else self.t("clips.saved_n", n=len(done))
                await self._tell(path, seconds, title, self._length(max(1, round(seconds))), why=why)
            for error in saved:
                if isinstance(error, BaseException):
                    raise error
        except Failed as e:
            raise RuntimeError(self._text(e.code)) from None
        except OSError as e:
            print(f"clips: {e}", flush=True)
            raise RuntimeError(self._text("folder")) from None

    async def _reacted(self, kind, score):
        limit = LIMITS.get(self._value("sensitivity"), LIMITS["medium"])[kind]
        if kind in self._value("reactions") and score >= limit * EAGER[True] and score >= limit * EAGER[await self._stirred()]:
            self._moment(self.t(f"clips.reaction_{kind}"))

    async def _spoke(self, pcm):
        dictation = getattr(self.host, "dictation", None)
        if "words" not in self._value("reactions") or not dictation or not dictation.installed():
            return
        try:
            text = await dictation.text(pcm)
        except (LookupError, RuntimeError):
            return
        if phrase := said(text, self._phrases()):
            self._moment(phrase)

    def _phrases(self):
        banks, original, out = self._value("banks"), {bank: text for bank, _, text in BANKS}, []
        for bank in (*original, "own"):
            mine = banks.get(bank) or {}
            if mine.get("on", True):
                out += mine["words"] if "words" in mine else self._listed(self.t(original[bank])) if bank in original else []
        return out

    # Games write "Victory" in any language.
    def _both(self, key):
        with i18n.using("en"):
            english = self.t(key)
        return f"{self.t(key)},{english}"

    @staticmethod
    def _listed(text):
        return [part.strip() for part in text.split(",")]

    async def _stirred(self):
        found = []
        # The Linux recorder does not say what its pictures weigh.
        for take in () if LINUX else self._ready():
            self.number += 1
            number, waiting = self.number, asyncio.get_running_loop().create_future()
            self.looks[number] = waiting
            try:
                await take.engine.look_back(number, LOOKED, take.index)
                found.append(stirred(await asyncio.wait_for(waiting, LOOK_LIMIT), take.plan["bitrate"]))
            except (Failed, asyncio.TimeoutError):
                found.append(None)
            finally:
                del self.looks[number]
        return True if True in found else None if None in found or not found else False

    def _moment(self, why):
        if self.closing or self.moment is None and time.monotonic() < self.rested:
            return
        before, after = self._around()
        if self.moment is None:
            self.moment = Moment(before, after)
            self.moment.task = asyncio.create_task(self._catch(self.moment))
            self.moments.add(self.moment)
        moment = self.moment
        moment.until = min(time.monotonic() + after, moment.limit)
        if why not in moment.why:
            moment.why.append(why)

    async def _catch(self, moment):
        try:
            await self._wait_and_keep(moment)
        finally:
            self.moments.discard(moment)

    async def _wait_and_keep(self, moment):
        reading = asyncio.create_task(self._read_screen()) if self._value("vision_capture") else None
        while (left := moment.until - time.monotonic()) > 0 and not moment.cut_short.is_set():
            try:
                await asyncio.wait_for(moment.cut_short.wait(), left)
            except asyncio.TimeoutError:
                pass
        self.moment, self.rested = None, time.monotonic() + REST
        if reading:
            hurry = asyncio.create_task(moment.cut_short.wait())
            await asyncio.wait({reading, hurry}, timeout=READ_LIMIT, return_when=asyncio.FIRST_COMPLETED)
            hurry.cancel()
            if not reading.done():
                reading.cancel()
            elif seen := reading.result():
                moment.why.append(seen)
        if not (taking := self._ready()):
            return
        try:
            await self._keep(taking, min(taking[0].plan["kept"], round(moment.before + time.monotonic() - moment.at)), moment)
        except RuntimeError as e:
            print(f"clips: {e}", flush=True)

    async def _read_screen(self):
        """What a game writes across the screen as something happens, such as Victory or Game over."""
        try:
            area = next((s.get("area") for s in self.machine["monitors"] if s["id"] == next(iter(self.takes))), None)
            monitor = await asyncio.to_thread(monitor_at, area)
            async with asyncio.timeout(READ_LIMIT):
                found = await self.vision.read({"middle": {"region": (0.1, 0.05, 0.8, 0.7), "kind": "ocr", "detect": True, "threshold": 0.6}}, monitor=monitor)
        except Exception as e:
            print(f"clips: screen: {e!r}", flush=True)
            return None
        return said(str(found["middle"]["value"] or ""), self._listed(self._both("clips.scene_words")))

    def _stem(self, why=""):
        games = self._state("games")
        return file_name(f"{games.get('running') or '' if games.get('playing') else ''} {why}", datetime.now())

    def _claim(self, among, folder, stem, take, several):
        path = free_path(folder, f"{stem} screen {take.number}" if several else stem)
        while path in [p for p, _, _ in (*self.saves.values(), *self.films.values())]:
            path = path.with_name(f"{path.stem}_.mp4")
        # Its name is taken before anything waits, so two files asked for at once never share one.
        self.number += 1
        among[self.number] = path, asyncio.get_running_loop().create_future(), take
        return self.number

    async def _tell(self, path, seconds, title, length, notify=True, why=""):
        self.last = {"name": path.stem, "seconds": round(seconds), "time": int(time.time()), "why": why}
        self._publish()
        if not notify:
            return
        body = self.t("clips.saved_body", name=path.name, length=length)
        show = [{"do": "clips.show", "name": path.name}]
        if self._value("banner"):
            self.notify(title, body, actions=show)
        if self._value("desktop"):
            def clicked(_):
                self.opening = asyncio.get_running_loop().create_task(self.host.run(show))

            try:
                await overlay.notify(title, body, on_answer=clicked, seconds=CLICKABLE, port=self.host.settings["port"] if self.host.managed else None,
                                     tap=self.t("clips.show_clip"))
            except Exception as e:
                print(f"clips: notification: {e!r}", flush=True)

    async def _save(self, number, length):
        path, waiting, take = self.saves[number]
        self._publish()
        try:
            await take.engine.save(number, path, length, take.index)
            return await asyncio.wait_for(waiting, SAVE_LIMIT)
        except asyncio.TimeoutError:
            raise Failed("write", "timeout") from None
        finally:
            del self.saves[number]
            take.engine.forget(number)
            self._publish()

    @action("record", "clips.turn_recording_on_or_off", icon="repeat", active="clips.on", fields=[
        field("mode", "clips.what_to_do", kind="select", default="toggle", choices=[["toggle", "clips.toggle"], ["start", "clips.start"], ["stop", "clips.stop"]])])
    async def record_mode(self, mode="toggle"):
        now = self._wished()
        on = not now if mode == "toggle" else mode == "start"
        self.asked = None if on == self.rule else on
        self.retry_at = self.failures = 0
        await self._sync()

    @action("video", "clips.record_a_video", icon="record", icon_on="stop", active="clips.video", short="clips.short_video", fields=[
        field("mode", "clips.what_to_do", kind="select", default="toggle", choices=[
            ["toggle", "clips.video_toggle"], ["start", "clips.video_start"], ["stop", "clips.video_stop"]]),
        field("notify", "shared.notify_me", kind="bool", default=True), *studio.follow_ups("start", "stop")],
        keywords=["record", "recording", "video", "enregistrer", "enregistrement"])
    async def video(self, mode="toggle", notify=True, then=None, **rest):
        async with self.filming:
            on = self.film is None if mode == "toggle" else mode == "start"
            if on == (self.film is not None):
                return None
            await (self._begin if on else self._finish)(bool(notify))
        return await self.host.run((then if on else rest.get("else")) or [])

    @action("video_pause", "clips.pause_the_video", icon="pause", icon_on="play", active="clips.video_paused", short="clips.short_video_pause", fields=[
        field("mode", "clips.what_to_do", kind="select", default="toggle", choices=[
            ["toggle", "clips.pause_toggle"], ["pause", "clips.pause"], ["resume", "clips.resume"]]),
        *studio.follow_ups("pause", "resume")])
    async def video_pause(self, mode="toggle", then=None, **rest):
        async with self.filming:
            if self.film is None or self.film.ending:
                raise RuntimeError(self.t("clips.no_video"))
            on = not self.film.paused if mode == "toggle" else mode == "pause"
            if on == self.film.paused:
                return None
            self.film.pause(on)
            for number, (_, _, take) in list(self.films.items()):
                await take.engine.pause(number, on)
            self._publish()
        return await self.host.run((then if on else rest.get("else")) or [])

    async def _begin(self, notify):
        # From here on the recorder runs, even outside the moments of the settings.
        self.film = film = Film()
        self.retry_at = self.failures = 0
        try:
            await self._sync()
            limit = time.monotonic() + START_LIMIT
            while not self.takes or any(not take.ready and not take.problem for take in self.takes.values()):
                if self.problem or time.monotonic() > limit:
                    break
                await asyncio.sleep(0.1)
            film.takes = self._ready()
            if not film.takes:
                raise Failed(self._trouble() or "stopped")
            folder = Path(film.takes[0].plan["folder"])
            if await asyncio.to_thread(room_at, folder) < 2 * SPARE:
                raise Failed("full")
            await asyncio.to_thread(folder.mkdir, parents=True, exist_ok=True)
            stem = self._stem()
            numbers = [await self._roll(film, take, stem) for take in film.takes]
        # An automation can also be stopped while the recorder starts.
        except BaseException as e:
            self.film = None
            await self._end(film)
            self.films.clear()
            self._publish()
            if not isinstance(e, (Failed, OSError)):
                raise
            raise RuntimeError(self._text(getattr(e, "code", "folder"))) from None
        film.since = time.monotonic()
        film.task = asyncio.create_task(self._film(film, numbers))
        self._publish()
        # Not on the PC, where the video would show it.
        if notify and self._value("banner"):
            self.notify(self.t("clips.video_started"))

    async def _roll(self, film, take, stem, since=None):
        number = self._claim(self.films, Path(take.plan["folder"]), stem, take, len(film.takes) > 1)
        await take.engine.record(number, self.films[number][0], take.index, since)
        if film.paused:
            await take.engine.pause(number, True)
        if film.ending:
            await take.engine.finish(number)
        return number

    async def _reel(self, film, number):
        while True:
            path, waiting, take = self.films[number]
            try:
                event = await waiting
            finally:
                del self.films[number]
            film.done.append((path, event.get("seconds") or film.length()))
            if event.get("code"):
                raise Failed(event["code"], event.get("detail") or "")
            # A screen that changed its size needs another file.
            if event.get("next") is None or film.ending:
                return
            number = await self._roll(film, take, self._stem(), event["next"])

    async def _film(self, film, numbers):
        folder = Path(film.takes[0].plan["folder"])
        reels = asyncio.gather(*(self._reel(film, number) for number in numbers), return_exceptions=True)
        limit = float("inf")
        while not (await asyncio.wait({reels}, timeout=1))[0]:
            self.publish({"video": studio.span(film.length())}, part="time")
            if film.ending:
                limit = min(limit, time.monotonic() + SAVE_LIMIT)
                if time.monotonic() > limit:
                    break
                continue
            try:
                film.code = "full" if await asyncio.to_thread(room_at, folder) < SPARE else None
            except OSError:
                film.code = "folder"
            if film.code:
                await self._end(film)
        asked = film.ending and not film.code
        failed = next((e for e in reels.result() if isinstance(e, BaseException)), None) if reels.done() else Failed("write", "timeout")
        reels.cancel()
        if failed:
            print(f"clips: {failed!r}", flush=True)
        film.code = film.code or (getattr(failed, "code", "stopped") if failed else None if film.ending else "stopped")
        self.film = None
        self.publish({"video": ""}, part="time")
        self._publish()
        if film.done:
            path, seconds = film.done[0]
            title = self.t("clips.video_saved") if len(film.done) == 1 else self.t("clips.videos_saved", n=len(film.done))
            await self._tell(path, seconds, title, studio.span(seconds), film.notify or not asked)
        if not asked:
            self.notify(self.t("clips.video_stopped"), self._text(film.code))

    async def _end(self, film):
        film.ending = True
        for number, (_, _, take) in list(self.films.items()):
            try:
                await take.engine.finish(number)
            except Failed:
                pass

    async def _finish(self, notify):
        film = self.film
        film.notify = notify
        await self._end(film)
        await asyncio.wait({film.task}, timeout=SAVE_LIMIT + 5)
        if film.code and not film.done:
            raise RuntimeError(self._text(film.code))

    @action("folder", "clips.open_folder", icon="folder")
    async def open_folder(self):
        await self._out_of_game(self._open_folder)

    async def _open_folder(self):
        folder = self._folder()
        try:
            await asyncio.to_thread(folder.mkdir, parents=True, exist_ok=True)
            if sys.platform == "win32":
                await asyncio.to_thread(os.startfile, os.path.join(folder, ""))
            else:
                xdg.spawn(["open" if sys.platform == "darwin" else "xdg-open", str(folder)])
        except OSError:
            raise RuntimeError(self._text("folder")) from None

    @action("show", "clips.show_clip", icon="folder", hidden=True, fields=[field("name", "clips.show_clip")])
    async def show(self, name=""):
        # The name comes from a screen, so it only ever points inside the folder of the clips.
        path = self._folder() / Path(str(name).replace("\\", "/")).name
        if path.suffix != ".mp4" or not await asyncio.to_thread(path.is_file):
            return await self.open_folder()
        await self._out_of_game(partial(self._select, path))

    async def _select(self, path):
        if sys.platform == "win32":
            subprocess.Popen(f'explorer.exe /select,"{path}"')
        elif sys.platform == "darwin":
            xdg.spawn(["open", "-R", str(path)])
        else:
            from dashhub.platform.linux import dbus

            try:
                await dbus.call("org.freedesktop.FileManager1", "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1", "ShowItems", "ass", [[path.as_uri()], ""])
            except Exception:
                await self._open_folder()

    # A window that comes in front of a game in exclusive full screen takes the screen from it, and some games close.
    async def _out_of_game(self, opening):
        if not await self._full_screen():
            return await opening()
        if self.to_open:
            self.to_open.cancel()
        self.to_open = asyncio.create_task(self._open_later(opening))
        self.notify(self.t("clips.opens_later"))

    async def _open_later(self, opening):
        # Twice in a row, because a game that changes its display leaves the front for an instant.
        clear = 0
        while clear < 2:
            await asyncio.sleep(OUT_OF_GAME)
            clear = 0 if await self._full_screen() else clear + 1
        try:
            await opening()
        except (OSError, RuntimeError) as e:
            print(f"clips: {e}", flush=True)

    @staticmethod
    async def _full_screen():
        window = await focus.foreground(fullscreen=True) if sys.platform == "win32" else None
        return bool(window and window.fullscreen)

    @staticmethod
    def _owner(req):
        if req.get("role") != "admin":
            raise web.HTTPForbidden()

    def routes(self):
        return [("GET", "screens", self._screens), ("GET", "formats", self._formats), ("GET", "sources", self._sources), ("GET", "microphones", self._microphones),
                ("GET", "speech", self._speech), ("POST", "speech", self._speech_install),
                *([("GET", "recorder", self._recorder), ("POST", "recorder", self._recorder_install)] if LINUX else [])]

    async def _look(self, req):
        self._owner(req)
        if self.machine is None or time.monotonic() - self.looked > 5:
            try:
                self.machine = await Engine(None).look()
            except Failed as e:
                raise web.HTTPBadGateway(text=self._text(e.code)) from None
            self.looked = time.monotonic()
        return self.machine

    async def _screens(self, req):
        machine = await self._look(req)
        if LINUX and linux.wayland():
            return web.json_response([])
        number = numbers(machine)
        return web.json_response(sorted(({
            "value": s["id"], "number": number[s["id"]], "label": s.get("name") or self.t("clips.screen_n", n=number[s["id"]]), "primary": bool(s.get("primary")),
            "width": s["width"], "height": s["height"], "area": s.get("area"),
            "note": " · ".join([*([self.t("clips.main_screen")] if s.get("primary") else []), *([] if s["id"].isdigit() else [s["id"].removeprefix("\\\\.\\")]), f"{s['width']} × {s['height']}", f"{s['hz']} Hz"])}
            for s in machine["monitors"]), key=lambda s: s["number"]))

    async def _formats(self, req):
        found = await self._look(req)
        return web.json_response([{"value": "h264", "label": self.t("clips.h264")}, *([{"value": "h265", "label": self.t("clips.h265")}] if found.get("hevc") else [])])

    async def _sources(self, req):
        # A second microphone can be added here, after what most people look for.
        found = [a for a in (await self._look(req))["audio"] if (a["kind"], a["id"]) != ("input", "default")]
        return web.json_response(self._heard(sorted(found, key=lambda a: ("output", "app", "input").index(a["kind"]))))

    async def _microphones(self, req):
        return web.json_response([{**row, "group": None} for row in self._heard([a for a in (await self._look(req))["audio"] if a["kind"] == "input"])])

    def _heard(self, found):
        default = {"output": "clips.default_output", "input": "clips.default_input"}
        group = {"output": "clips.outputs", "input": "clips.microphones", "app": "clips.apps"}
        return [{"value": f"{a['kind']}:{a['id']}", "label": self.t(default[a["kind"]]) if a["id"] == "default" else a["name"], "group": self.t(group[a["kind"]])}
                for a in found]

    async def _speech(self, req):
        self._owner(req)
        dictation = getattr(self.host, "dictation", None)
        status = dictation.status() if dictation else {"supported": False}
        if not status["supported"]:
            return web.json_response({"rows": [], "empty": self.t("clips.speech_unsupported")})
        here = next((m for m in status["models"] if m["id"] == status["installed"]), None)
        row = {"id": "speech", "name": here["name"] if here else self.t("clips.speech_name"), "text": self.t("clips.speech_ready" if here else "clips.speech_needed"), "done": bool(here)}
        if not here:
            row["install"] = self.t("clips.install")
        return web.json_response({"rows": [row]})

    async def _speech_install(self, req):
        self._owner(req)
        dictation = self.host.dictation
        dictation.begin(f"tinyasr-{i18n.current()}")
        if dictation.task:
            await asyncio.shield(dictation.task)
        if dictation.error:
            raise web.HTTPBadGateway(text=dictation.error)
        return await self._speech(req)

    async def _recorder(self, req):
        self._owner(req)
        here = linux.command()
        row = {"id": "recorder", "name": "GPU Screen Recorder", "text": self.t("clips.recorder_ready" if here else "clips.recorder_needed"), "done": bool(here)}
        if not here and linux.can_install():
            row["install"] = self.t("clips.install")
        return web.json_response({"rows": [row]})

    async def _recorder_install(self, req):
        self._owner(req)
        try:
            await linux.install()
        except (OSError, RuntimeError) as e:
            print(f"clips: {e}", flush=True)
            raise web.HTTPBadGateway(text=self.t("clips.install_failed")) from None
        await self.configure()
        return await self._recorder(req)

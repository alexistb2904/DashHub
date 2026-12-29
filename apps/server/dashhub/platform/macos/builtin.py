"""macOS computer actions. Preserve the existing windows.* action namespace."""
import asyncio
import ctypes
import plistlib
import re
import shlex
import subprocess
import threading
from pathlib import Path

import psutil
import objc
from aiohttp import web
from AppKit import NSWorkspace, NSBitmapImageRep, NSPNGFileType

from ...core import i18n
from .. import xdg
from . import coreaudio, input as minput
from ...api import action, control, field
from ..pc.computer import Computer, device_choices
from ..appwatch import AppWatch
from ..focus import whole


def _run(*args, timeout=5):
    result = subprocess.run(args, capture_output=True, text=True, errors="replace", timeout=timeout, env=xdg.clean_env())
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"{args[0]} failed")
    return result.stdout.strip()


def _script(script):
    return _run("/usr/bin/osascript", "-e", script)


def _bundle(path):
    try:
        with (Path(path) / "Contents" / "Info.plist").open("rb") as f:
            return plistlib.load(f)
    except (OSError, ValueError, plistlib.InvalidFileException):
        return {}


def process_of(path, process=""):
    if process:
        return process.lower()
    info = _bundle(path or "")
    return str(info.get("CFBundleIdentifier") or info.get("CFBundleExecutable") or Path(path or "").stem).lower()


def _entry(path):
    info = _bundle(path)
    name = info.get("CFBundleDisplayName") or info.get("CFBundleName") or Path(path).stem
    return {"name": str(name), "path": str(path), "process": process_of(path), "exe": str(path)}


def installed_apps():
    apps = {}
    for root in (Path("/Applications"), Path("/System/Applications"), Path.home() / "Applications"):
        if not root.is_dir():
            continue
        for path in sorted(root.glob("*.app")) + sorted(root.glob("*/*.app")):
            item = _entry(path)
            if item["process"]:
                apps.setdefault(item["process"], item)
    return sorted(apps.values(), key=lambda a: a["name"].casefold())


def _running():
    with objc.autorelease_pool():
        out = []
        for app in NSWorkspace.sharedWorkspace().runningApplications():
            url = app.bundleURL()
            if url is None:
                continue
            path = str(url.path())
            if not path.endswith(".app"):
                continue
            item = _entry(path)
            item["name"] = str(app.localizedName() or item["name"])
            item["title"] = item["name"]
            item["pid"] = int(app.processIdentifier())
            out.append(item)
        return out


def running_apps():
    return [{k:v for k,v in app.items() if k != "pid"} for app in _running()]


def running_processes():
    names = {app["process"] for app in _running()}
    names.update(whole(p.info["name"]).lower() for p in psutil.process_iter(["name"]))
    return names


def process_list():
    found = {}
    for p in psutil.process_iter(["name", "exe"]):
        name = whole(p.info["name"])
        if name:
            item = found.setdefault(name, {"name":name,"count":0,"exe":""})
            item["count"] += 1
            item["exe"] = item["exe"] or p.info["exe"] or ""
    return sorted(found.values(), key=lambda item:item["name"].casefold())


def app_icon(path, process=""):
    if not path and process:
        path = next((a["path"] for a in installed_apps() if a["process"] == process.lower()), "")
    if not path or not Path(path).exists():
        return None
    with objc.autorelease_pool():
        icon = NSWorkspace.sharedWorkspace().iconForFile_(path)
        # The icon holds one picture per size, and the first one can be only 32 pixels wide.
        reps = NSBitmapImageRep.imageRepsWithData_(icon.TIFFRepresentation())
        if not reps:
            return None
        rep = min(reps, key=lambda r: abs(r.pixelsWide() - 256))
        return bytes(rep.representationUsingType_properties_(NSPNGFileType, {}))


def browse_program():
    # The OS owns this file chooser; no shell interpolation.
    try:
        return _run('/usr/bin/osascript', '-e', 'POSIX path of (choose application as alias)', timeout=120).rstrip("/")
    except (RuntimeError, OSError, subprocess.SubprocessError):
        return ""


def _osascript_state():
    level, muted, mic = _script('set v to get volume settings\nreturn (output volume of v as text) & "|" & (output muted of v as text) & "|" & (input volume of v as text)').split("|")
    return (float(level) / 100 if level not in ("missing value", "") else None,
            {"true": True, "false": False}.get(muted),
            float(mic) / 100 if mic not in ("missing value", "") else None)


_slow = coreaudio.SlowReading(_osascript_state)
_mic_previous = 0.5
_audio_lock = threading.RLock()


def volume_state(force=False):
    """(output level 0..1, output muted, input gain 0..1); None where unknown. See coreaudio.read_state."""
    with _audio_lock:
        return coreaudio.read_state(_slow, force)


def set_volume(value):
    value = min(1, max(0, float(value)))
    with _audio_lock:
        if not coreaudio.set_volume(coreaudio.default_device(), value):
            _script(f"set volume output volume {round(value * 100)}")
            _slow.invalidate()


def set_mute(muted):
    with _audio_lock:
        if not coreaudio.set_mute(coreaudio.default_device(), muted):
            _script("set volume output muted " + ("true" if muted else "false"))
            _slow.invalidate()


def _set_input(value):
    value = min(1, max(0, float(value)))
    if not coreaudio.set_volume(coreaudio.default_device(True), value, True):
        _script(f"set volume input volume {round(value * 100)}")
        _slow.invalidate()


def _mic_state(force=True):
    """(gain, muted). The microphone counts as muted at zero gain or with its own mute set."""
    _, _, mic = volume_state(force=force)
    device = coreaudio.default_device(True)
    flag = coreaudio.mute(device, True) if device else None
    if mic is None and not flag and not coreaudio.can_mute(device, True):
        raise RuntimeError("The default input does not expose a software volume")
    return mic, bool(flag) or mic == 0


def audio_snapshot(volume=True, mic=True, devices=True):
    out = {}
    if volume:
        level, muted, _ = volume_state()
        if level is not None and muted is not None:
            out.update(volume=level, muted=muted)
    if mic:
        try:
            out["mic_muted"] = _mic_state(force=False)[1]
        except RuntimeError:
            pass
    defaults = default_devices() if devices else None
    if defaults:
        out["audio"] = dict.fromkeys(defaults, True)
    return out


def _microphone(volume=None, mute=None):
    global _mic_previous
    mic, _ = _mic_state()
    if mic:
        _mic_previous = mic
    if volume is not None:
        _set_input(volume)
    if mute is not None:
        device = coreaudio.default_device(True)
        # Gain first: System Settings shows it. The input's own mute only for an input without gain.
        if mic is not None and (device is None or coreaudio.can_set_volume(device, True) or not coreaudio.can_mute(device, True)):
            _set_input(0 if mute else _mic_previous)
            if not mute and coreaudio.mute(device, True):
                coreaudio.set_mute(device, False, True)
        elif not coreaudio.set_mute(device, mute, True):
            raise RuntimeError("The default input cannot be muted")
    mic, muted = _mic_state()
    return mic, muted


def _master_volume(volume=None, mute=None, *, microphone=False):
    with _audio_lock:
        if microphone:
            return _microphone(volume, mute)
        level, muted, _ = volume_state(force=True)
        if level is None or muted is None:
            raise RuntimeError("The default output does not expose software volume or mute")
        if volume is not None:
            set_volume(volume)
        if mute is not None:
            set_mute(mute)
        if volume is not None or mute is not None:
            level, muted, _ = volume_state(force=True)
        return level, muted


async def master_volume(volume=None, mute=None, *, microphone=False):
    return await asyncio.to_thread(_master_volume, volume, mute, microphone=microphone)


def volume_key(key):
    level, muted, _ = volume_state(force=True)
    if level is None or muted is None:
        raise RuntimeError("The default output does not expose software volume or mute")
    if key == "volumemute":
        set_mute(not muted)
    else:
        set_volume(level + (0.0625 if key == "volumeup" else -0.0625))


def audio_devices():
    found = coreaudio.devices()
    return ([(coreaudio.device_value(d["uid"], False), d["name"]) for d in found if d["output"]],
            [(coreaudio.device_value(d["uid"], True), d["name"]) for d in found if d["input"]])


def default_devices(switch=None):
    if switch and not coreaudio.set_default(switch):
        raise RuntimeError("This audio device is not available")
    return coreaudio.default_values()


SETTINGS_PAGES = {
    "": ("core.home", ""),
    "sound": ("core.sound", "com.apple.Sound-Settings.extension"),
    "display": ("core.display", "com.apple.Displays-Settings.extension"),
    "bluetooth": ("core.mac_bluetooth", "com.apple.BluetoothSettings"),
    "network": ("core.network", "com.apple.Network-Settings.extension"),
    "notifications": ("core.notifications", "com.apple.Notifications-Settings.extension"),
    "battery": ("core.mac_battery", "com.apple.Battery-Settings.extension"),
    "windowsupdate": ("core.mac_software_update", "com.apple.Software-Update-Settings.extension"),
    "privacy": ("core.mac_privacy", "com.apple.settings.PrivacySecurity.extension"),
    "accessibility": ("core.mac_accessibility", "com.apple.preference.security?Privacy_Accessibility"),
    "automation": ("core.automation", "com.apple.preference.security?Privacy_Automation"),
}
ADMIN_SCRIPT = ("on run argv", "do shell script (item 1 of argv) with administrator privileges", "end run")
LOGIN = "/System/Library/PrivateFrameworks/login.framework/login"


def lock_screen():
    try:
        fn = ctypes.CDLL(LOGIN).SACLockScreenImmediate
    except (OSError, AttributeError):
        return minput.hotkey("ctrl+cmd+q")
    fn.restype = ctypes.c_int32
    if fn() != 0:
        minput.hotkey("ctrl+cmd+q")


def run_as_admin(cmd):
    args = ["/usr/bin/osascript"]
    for line in ADMIN_SCRIPT:
        args += ["-e", line]
    return xdg.spawn([*args, "--", cmd], cwd=str(Path.home()))


SHORTCUTS = "/usr/bin/shortcuts"
SHORTCUT = re.compile(r"(.*) \(([0-9A-Fa-f-]{36})\)")


def shortcuts():
    try:
        lines = _run(SHORTCUTS, "list", "--show-identifiers", timeout=20)
    except RuntimeError:  # before macOS 13, a shortcut only has its name
        lines = _run(SHORTCUTS, "list", timeout=20)
    found = [(m[2], m[1]) if (m := SHORTCUT.fullmatch(line)) else (line, line) for line in lines.splitlines() if line.strip()]
    return sorted(found, key=lambda s: s[1].casefold())


def run_shortcut(name):
    # `--` keeps a shortcut whose name starts with a dash from being read as an option.
    job = subprocess.Popen([SHORTCUTS, "run", "--", name], env=xdg.clean_env(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                           text=True, errors="replace", start_new_session=True)
    try:
        said = job.communicate(timeout=5)[1]
    except subprocess.TimeoutExpired:
        # A long one, or one that waits for an answer on the Mac, goes on by itself.
        threading.Thread(target=job.communicate, daemon=True).start()
        return
    if job.returncode:
        raise RuntimeError(said.strip() or i18n.t("core.shortcut_failed"))


def audio_defaults():
    found = coreaudio.devices()
    out_id, in_id = coreaudio.default_device(False), coreaudio.default_device(True)
    speaker = next(((d["uid"], d["name"]) for d in found if d["id"] == out_id and d["output"]), None)
    # A loopback device such as BlackHole is both an input and an output: playing to it reaches the apps that record it.
    twin = next(((d["uid"], d["name"]) for d in found if d["id"] == in_id and d["output"]), None)
    return {"pc": speaker, "mic": twin}


def _close(name):
    if not name or name in ("com.dashhub.desktop", "dashhub", "dashhub-server"):
        raise ValueError("Select an application other than DashHub")
    with objc.autorelease_pool():
        for app in NSWorkspace.sharedWorkspace().runningApplications():
            bundle = str(app.bundleIdentifier() or "").lower()
            executable = app.executableURL()
            exe = Path(str(executable.path())).name.lower() if executable else ""
            if name in (bundle, exe) and not app.terminate():
                raise RuntimeError("The application refused to quit")


class MacOS(Computer):
    keywords = ["macOS"]

    async def start(self):
        self.apps = AppWatch(process_of, running_processes)
        await self.pc_start()

    async def poll(self):
        out = {"running": await self.apps.state(self.host.deck)}
        wanted = self.audio_wanted()
        if any(wanted):
            try:
                out.update(await asyncio.to_thread(audio_snapshot, *wanted))
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                pass
        return await self.pc_poll(out)

    def routes(self):
        return [*super().routes(), ("GET", "shortcuts", self._shortcuts)]

    async def _shortcuts(self, req):
        if req["role"] == "view":
            raise web.HTTPForbidden()
        try:
            return web.json_response([{"value": value, "label": name, "icon": "bolt"} for value, name in await asyncio.to_thread(shortcuts)])
        except (OSError, RuntimeError, subprocess.SubprocessError):
            raise web.HTTPServiceUnavailable(text=i18n.t("core.shortcuts_not_answering")) from None

    @action("shortcut", "core.run_a_shortcut", icon="bolt", keywords=["Siri", "HomeKit", "Apple Shortcuts", "Raccourcis"], fields=[
        field("shortcut", "core.apple_shortcut", kind="remote", url="/p/windows/shortcuts", custom=True, help="core.apple_shortcut_help")])
    async def shortcut(self, shortcut=""):
        if not shortcut.strip():
            raise ValueError(i18n.t("core.pick_a_shortcut"))
        await asyncio.to_thread(run_shortcut, shortcut.strip())

    async def audio_defaults(self):
        return await asyncio.to_thread(audio_defaults)

    async def audio_devices(self, kind=None):
        return device_choices(*await asyncio.to_thread(audio_devices), kind)

    @control("volume","core.windows_master_volume",icon="volume",value="windows.volume",muted="windows.muted",tap="windows.mute")
    async def volume(self,value):
        await master_volume(value)

    @action("mute","core.mute_or_unmute_the_pc",icon="volume",icon_on="volume-off",short="core.pc_sound",active="windows.muted",
            keywords=["muet", "mute", "couper le son", "son", "volume", "silence", "sound", "audio"])
    async def mute(self):
        _, muted = await master_volume()
        await master_volume(mute=not muted)

    @action("mic_mute","core.mute_or_unmute_the_pc_mic",icon="mic",icon_on="mic-off",short="core.pc_microphone",active="windows.mic_muted",
            keywords=["micro", "muet", "mute", "couper le micro", "mic", "microphone"])
    async def mic_mute(self):
        _, muted = await master_volume(microphone=True)
        await master_volume(mute=not muted, microphone=True)

    @action("audio_device", "core.switch_the_sound_device", icon="headphones", select=True, active="windows.audio.{device}", fields=[
        field("device", "core.device", kind="remote", url="/p/windows/audio_devices"),
        field("other", "core.second_device", kind="remote", url="/p/windows/audio_devices", help="core.a_second_press_switches_to_it"),
    ])
    async def audio_device(self, device="", other=""):
        target = other if other and device in await asyncio.to_thread(default_devices) else device
        if not target:
            raise ValueError(i18n.t("core.pick_a_device"))
        await asyncio.to_thread(default_devices, target)

    @action("volume_step","core.turn_the_pc_volume_up_or",icon="volume",fields=[field("step","core.by_how_much_in_negative_to",kind="number",default=5)])
    async def volume_step(self,step=5):
        level, _ = await master_volume()
        await self.volume(level + float(step)/100)

    @action("app","core.open_or_close_an_app",icon="app",active="windows.running.{process|lower}",fields=[
        field("path","core.program",kind="app"),field("args","core.arguments",advanced=True),
        field("process","core.process_name",kind="process",advanced=True),
        field("mode","core.if_the_app_is_already_open",kind="select",default="toggle",choices=[["toggle","core.close_it"],["open","core.leave_it_as_is_open_only"],["close","core.close_it_never_open_it"]])])
    async def app(self,path="",args="",process="",mode="toggle"):
        name = process_of(path,process)
        running = name in await asyncio.to_thread(running_processes)
        self.apps.changed()
        if mode == "close" or (mode == "toggle" and running):
            await asyncio.to_thread(_close,name)
        elif mode == "open" and running:
            return
        elif mode in ("open","toggle") and path:
            target = str(Path(path).expanduser().resolve())
            if not target.endswith(".app") or not Path(target).is_dir():
                raise ValueError("Choose a macOS .app bundle")
            extra = shlex.split(args) if args else []
            await asyncio.to_thread(_run,"/usr/bin/open","-a",target,* (["--args",*extra] if extra else []))
        else:
            raise ValueError("Choose an application and valid action")

    @action("open","core.open_a_file_folder_or_website",icon="folder",fields=[field("target","core.path_or_address")])
    async def open(self,target=""):
        if not target:
            raise ValueError("Choose a file or URL")
        target = target if target.startswith(("http://","https://")) else str(Path(target).expanduser().resolve())
        await asyncio.to_thread(_run,"/usr/bin/open",target)

    @action("command","core.run_a_command",icon="terminal",fields=[field("cmd","core.command",kind="textarea"),
            field("admin","core.run_as_administrator",kind="bool",default=False,help="core.mac_asks_for_the_password_each_time")])
    async def command(self,cmd="",admin=False):
        if cmd and admin:
            run_as_admin(cmd)
        elif cmd:
            xdg.spawn(cmd,shell=True,cwd=str(Path.home()))

    @action("lock","core.lock_the_pc",icon="lock",short="core.lock")
    async def lock(self):
        await asyncio.to_thread(lock_screen)

    @action("sleep","core.put_the_pc_to_sleep",icon="moon",short="core.sleep")
    async def sleep(self):
        await asyncio.to_thread(_run,"/usr/bin/pmset","sleepnow")

    @action("screen_off","core.turn_off_the_displays",icon="monitor",short="core.screen_off")
    async def screen_off(self):
        await asyncio.to_thread(_run,"/usr/bin/pmset","displaysleepnow")

    @action("screenshot","core.capture_part_of_the_screen",icon="camera",short="core.capture_part_of_the_screen")
    async def screenshot(self):
        await asyncio.to_thread(minput.hotkey,"cmd+shift+4")

    @action("desktop","core.show_the_desktop",icon="monitor",short="core.desktop")
    async def desktop(self):
        await asyncio.to_thread(minput.hotkey,"f11")

    @action("close_window","core.close_the_active_window",icon="x",short="core.close_window")
    async def close_window(self):
        await asyncio.to_thread(minput.hotkey,"cmd+w")

    @action("task_manager","core.open_task_manager",icon="cpu",short="core.task_manager")
    async def task_manager(self):
        await asyncio.to_thread(_run,"/usr/bin/open","-a","Activity Monitor")

    @action("explorer","core.open_file_explorer",icon="folder",short="core.file_explorer")
    async def explorer(self):
        await asyncio.to_thread(_run,"/usr/bin/open",str(Path.home()))

    @action("settings","core.open_a_windows_settings_page",icon="settings",short="core.settings",fields=[
        field("page","core.page",kind="select",default="",choices=[[key,label] for key,(label,_) in SETTINGS_PAGES.items()])])
    async def open_settings(self,page=""):
        pane = SETTINGS_PAGES.get(page, ("", ""))[1]
        if pane:
            await asyncio.to_thread(_run,"/usr/bin/open","x-apple.systempreferences:"+pane)
        else:
            await asyncio.to_thread(_run,"/usr/bin/open","-a","System Settings")

    @action("power","core.shut_down_restart_or_sign_out",icon="power",fields=[
        field("what","core.action",kind="select",default="shutdown",choices=[["shutdown","core.shut_down"],["restart","core.restart"],["signout","core.sign_out"]])])
    async def power(self,what="shutdown"):
        commands = {"shutdown":"shut down","restart":"restart","signout":"log out"}
        if what not in commands:
            raise ValueError("Unsupported macOS power action")
        await asyncio.to_thread(_script, 'tell application "System Events" to ' + commands[what])

    @action("recycle","core.empty_recycle_bin",icon="trash",short="core.empty_recycle_bin")
    async def recycle(self):
        await asyncio.to_thread(_script, 'tell application "Finder" to empty trash')


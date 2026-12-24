import asyncio
import ctypes
import os
import shlex
import subprocess

import psutil
from aiohttp import web

from .. import i18n
from .. import elevate
from . import input as winput
from ..appwatch import AppWatch
from ..capture import Capture
from ..deck import all_actions
from ..api import Plugin, action, button, control, field, slider
from ..pc.integration import SETTINGS as PC_SETTINGS, PcIntegration
from ..pc.windowing import PRESETS as WINDOW_PRESETS


def running_processes():
    return {(p.info["name"] or "").lower() for p in psutil.process_iter(["name"])}


def process_of(path, process=""):
    return (process or os.path.basename(path or "")).lower()


def installed_apps():
    import pythoncom
    from win32com.client import Dispatch

    pythoncom.CoInitialize()
    shell = Dispatch("WScript.Shell")
    apps = {}
    for var in ("APPDATA", "PROGRAMDATA"):
        root = os.path.join(os.environ.get(var, ""), r"Microsoft\Windows\Start Menu\Programs")
        for folder, _, files in os.walk(root):
            for f in files:
                if not f.lower().endswith(".lnk") or "uninstall" in f.lower() or "désinstaller" in f.lower():
                    continue
                path = os.path.join(folder, f)
                try:
                    target = shell.CreateShortCut(path).Targetpath
                except Exception:
                    continue
                if target.lower().endswith(".exe"):
                    apps[f[:-4]] = {"name": f[:-4], "path": path, "process": os.path.basename(target), "exe": target}
    return sorted(apps.values(), key=lambda a: a["name"].lower())


def running_apps():
    import win32gui
    import win32process

    found = {}

    def visit(hwnd, _):
        title = win32gui.GetWindowText(hwnd)
        if not win32gui.IsWindowVisible(hwnd) or not title or win32gui.GetWindow(hwnd, 4):
            return
        try:
            exe = psutil.Process(win32process.GetWindowThreadProcessId(hwnd)[1]).exe()
        except (psutil.Error, OSError):
            return
        process = os.path.basename(exe)
        if process.lower() not in ("applicationframehost.exe", "textinputhost.exe", "explorer.exe"):
            found.setdefault(exe.lower(), {"name": process[:-4] if process.lower().endswith(".exe") else process,
                                           "title": title[:70], "path": exe, "process": process, "exe": exe})

    win32gui.EnumWindows(visit, None)
    return sorted(found.values(), key=lambda a: a["name"].lower())


def process_list():
    found = {}
    for p in psutil.process_iter(["name", "exe"]):
        name = p.info["name"]
        if name:
            entry = found.setdefault(name, {"name": name, "count": 0, "exe": ""})
            entry["count"] += 1
            entry["exe"] = entry["exe"] or p.info["exe"] or ""
    return sorted(found.values(), key=lambda e: e["name"].lower())


_icons = {}


def app_icon(exe, process=""):
    key = os.path.normcase(os.path.abspath(exe)) if exe else ""
    if key not in _icons:
        _icons[key] = _extract_icon(key) if key.endswith(".exe") and os.path.isfile(key) else None
    if _icons[key] is None and process:
        name = process.lower()
        for p in psutil.process_iter(["name", "exe"]):
            if (p.info["name"] or "").lower() == name and p.info["exe"]:
                return app_icon(p.info["exe"])
    return _icons[key]


def _extract_icon(exe):
    import io

    import win32gui
    import win32ui
    from PIL import Image

    try:
        large, small = win32gui.ExtractIconEx(exe, 0)
    except Exception:
        return None
    if not large:
        return None
    try:
        screen = win32ui.CreateDCFromHandle(win32gui.GetDC(0))
        bitmap = win32ui.CreateBitmap()
        bitmap.CreateCompatibleBitmap(screen, 32, 32)
        memory = screen.CreateCompatibleDC()
        memory.SelectObject(bitmap)
        memory.DrawIcon((0, 0), large[0])
        image = Image.frombuffer("RGBA", (32, 32), bitmap.GetBitmapBits(True), "raw", "BGRA", 0, 1)
        if image.getextrema()[3][1] == 0:
            image.putalpha(image.convert("L").point(lambda v: 255 if v else 0))
        out = io.BytesIO()
        image.save(out, "PNG")
        return out.getvalue()
    except Exception:
        return None
    finally:
        for handle in list(large) + list(small):
            win32gui.DestroyIcon(handle)


def browse_program():
    import win32con
    import win32gui

    try:
        path, _, _ = win32gui.GetOpenFileNameW(
            hwndOwner=win32gui.GetForegroundWindow(), Title=i18n.t("core.choose_a_program"),
            Filter=f"{i18n.t('core.programs_and_shortcuts')}\0*.exe;*.lnk;*.bat;*.cmd\0{i18n.t('core.all_files')}\0*.*\0",
            Flags=win32con.OFN_EXPLORER | win32con.OFN_FILEMUSTEXIST | win32con.OFN_NOCHANGEDIR)
        return path
    except Exception:
        return None


SETTINGS_PAGES = [["", "core.home"], ["sound", "core.sound"], ["display", "core.display"], ["bluetooth", "core.bluetooth_devices"],
                  ["network", "core.network"], ["windowsupdate", "core.windows_update"], ["apps-volume", "core.volume_mixer"],
                  ["nightlight", "core.night_light"], ["notifications", "core.notifications"], ["gaming-gamebar", "core.game_bar"]]


def master_volume(volume=None, mute=None, *, microphone=False):
    import comtypes
    from pycaw.constants import CLSID_MMDeviceEnumerator, ERole
    from pycaw.pycaw import IAudioEndpointVolume, IMMDeviceEnumerator

    comtypes.CoInitialize()
    try:
        enumerator = comtypes.CoCreateInstance(CLSID_MMDeviceEnumerator, IMMDeviceEnumerator, comtypes.CLSCTX_INPROC_SERVER)
        device = enumerator.GetDefaultAudioEndpoint(1 if microphone else 0, ERole.eMultimedia.value)
        endpoint = device.Activate(IAudioEndpointVolume._iid_, comtypes.CLSCTX_ALL, None).QueryInterface(IAudioEndpointVolume)
        if volume is not None:
            endpoint.SetMasterVolumeLevelScalar(min(1.0, max(0.0, float(volume))), None)
        if mute is not None:
            endpoint.SetMute(bool(mute), None)
        return round(endpoint.GetMasterVolumeLevelScalar(), 2), bool(endpoint.GetMute())
    finally:
        endpoint = device = enumerator = None
        comtypes.CoUninitialize()


def audio_devices():
    import comtypes
    from pycaw.pycaw import AudioUtilities

    comtypes.CoInitialize()
    try:
        return [[(d.id, d.FriendlyName) for d in AudioUtilities.GetAllDevices(flow, 1)] for flow in (0, 1)]
    finally:
        comtypes.CoUninitialize()


def audio_defaults():
    import comtypes
    from pycaw.constants import ERole
    from pycaw.pycaw import AudioUtilities

    instance = "{B3F8FA53-0004-438E-9003-51A46E139BFC} 2"
    comtypes.CoInitialize()
    try:
        enumerator = AudioUtilities.GetDeviceEnumerator()
        ids = []
        for flow in (0, 1):
            try:
                ids.append(enumerator.GetDefaultAudioEndpoint(flow, ERole.eMultimedia.value).GetId())
            except comtypes.COMError:
                ids.append(None)
        outputs, inputs = ([(d.id, d.FriendlyName, d.properties.get(instance)) for d in AudioUtilities.GetAllDevices(flow, 1)] for flow in (0, 1))
        speaker = next(((i, n) for i, n, _ in outputs if i == ids[0]), None)
        mic = next((m for m in inputs if m[0] == ids[1]), None)
        twin = mic and next(((i, n) for i, n, k in outputs if n == mic[1] and k == mic[2]), None)
        return {"pc": speaker, "mic": twin or None}
    finally:
        enumerator = None
        comtypes.CoUninitialize()


def default_devices(switch=None):
    import comtypes
    from pycaw.constants import ERole
    from pycaw.pycaw import AudioUtilities

    comtypes.CoInitialize()
    enumerator, found = None, set()
    try:
        if switch:
            AudioUtilities.SetDefaultDevice(switch, [ERole.eConsole, ERole.eMultimedia])
        enumerator = AudioUtilities.GetDeviceEnumerator()
        for flow in (0, 1):
            try:
                found.add(enumerator.GetDefaultAudioEndpoint(flow, ERole.eMultimedia.value).GetId())
            except comtypes.COMError:
                pass
        return found
    finally:
        enumerator = None
        comtypes.CoUninitialize()


class Windows(PcIntegration, Capture, Plugin):
    id = "windows"
    name = "core.computer"
    icon = "monitor"
    description = "core.apps_volume_power_system_shortcuts_and"
    interval = 2
    settings = PC_SETTINGS
    presets = [
        slider("core.pc_volume", "volume", "windows.volume", keywords=["son", "volume", "audio", "sound"]),
        button("core.shut_down", "power", "windows.power", what="shutdown"),
        button("core.restart", "power", "windows.power", what="restart"),
        button("core.sign_out", "user", "windows.power", what="signout"),
        button("core.volume", "volume", "windows.volume_step", step=5, keywords=["son", "volume", "augmenter", "plus fort", "sound", "louder"]),
        button("core.volume_2", "volume", "windows.volume_step", step=-5, keywords=["son", "volume", "baisser", "moins fort", "sound", "quieter"]),
        button("core.sound_output", "headphones", "windows.audio_device", device="", other=""),
        button("core.app", "app", "windows.app", mode="toggle", path="", process=""),
        button("core.folder_or_website", "folder", "windows.open", target=""),
        button("core.command", "terminal", "windows.command", cmd=""),
        *WINDOW_PRESETS,
    ]

    async def start(self):
        self.apps = AppWatch(process_of, running_processes)
        self.audio_deck = self.audio_used = None
        elevate.watch(self.host.deck)
        await self.pc_start()

    async def poll(self):
        elevate.watch(self.host.deck)
        if self.host.deck is not self.audio_deck:
            self.audio_deck = self.host.deck
            self.audio_used = any(a.get("do") == "windows.audio_device" for a in all_actions(self.audio_deck))
        out = {"running": await self.apps.state(self.host.deck)}
        reads = self.host.usage.reads
        if reads("windows", "volume", "muted", "mute"):
            try:
                out["volume"], out["muted"] = await asyncio.to_thread(master_volume)
            except Exception:
                pass
        if reads("windows", "mic_muted", "mic_mute"):
            try:
                _, out["mic_muted"] = await asyncio.to_thread(master_volume, microphone=True)
            except Exception:
                pass
        if self.audio_used:
            try:
                out["audio"] = dict.fromkeys(await asyncio.to_thread(default_devices), True)
            except Exception:
                pass
        return await self.pc_poll(out)

    async def stop(self):
        await self.pc_stop()

    def routes(self):
        return [("GET", "audio_devices", self._audio_devices), *self.pc_routes()]

    async def _audio_devices(self, req):
        return web.json_response(await self.audio_devices(req.query.get("kind")))

    async def audio_devices(self, kind=None):
        outputs, inputs = await asyncio.to_thread(audio_devices)
        groups = (("output", outputs, "core.outputs", "speaker"), ("input", inputs, "core.microphones", "mic"))
        return [{"value": value, "label": label, "group": i18n.t(group), "icon": icon}
                for name, devices, group, icon in groups if kind in (None, name) for value, label in devices]


    async def audio_defaults(self):
        return await asyncio.to_thread(audio_defaults)

    @control("volume", "core.windows_master_volume", icon="volume", value="windows.volume", muted="windows.muted", tap="windows.mute")
    async def volume(self, value):
        await asyncio.to_thread(master_volume, value)

    @action("mute", "core.mute_or_unmute_the_pc", icon="volume", icon_on="volume-off", short="core.pc_sound", active="windows.muted",
            keywords=["muet", "mute", "couper le son", "son", "volume", "silence", "sound", "audio"])
    async def mute(self):
        _, muted = await asyncio.to_thread(master_volume)
        await asyncio.to_thread(master_volume, None, not muted)

    @action("mic_mute", "core.mute_or_unmute_the_pc_mic", icon="mic", icon_on="mic-off", short="core.pc_microphone", active="windows.mic_muted",
            keywords=["micro", "muet", "mute", "couper le micro", "mic", "microphone"])
    async def mic_mute(self):
        _, muted = await asyncio.to_thread(master_volume, microphone=True)
        await asyncio.to_thread(master_volume, mute=not muted, microphone=True)

    @action("audio_device", "core.switch_the_sound_device", icon="headphones", select=True, active="windows.audio.{device}", fields=[
        field("device", "core.device", kind="remote", url="/p/windows/audio_devices"),
        field("other", "core.second_device", kind="remote", url="/p/windows/audio_devices", help="core.a_second_press_switches_to_it"),
    ])
    async def audio_device(self, device="", other=""):
        target = other if other and device in await asyncio.to_thread(default_devices) else device
        if not target:
            raise ValueError(i18n.t("core.pick_a_device"))
        await asyncio.to_thread(default_devices, target)

    @action("volume_step", "core.turn_the_pc_volume_up_or", icon="volume", fields=[
        field("step", "core.by_how_much_in_negative_to", kind="number", default=5),
    ])
    async def volume_step(self, step=5):
        level, _ = await asyncio.to_thread(master_volume)
        await asyncio.to_thread(master_volume, level + float(step) / 100)


    @action("power", "core.shut_down_restart_or_sign_out", icon="power", fields=[
        field("what", "core.action", kind="select", default="shutdown",
              choices=[["shutdown", "core.shut_down"], ["restart", "core.restart"], ["hibernate", "core.hibernate"], ["signout", "core.sign_out"]]),
    ])
    def power(self, what="shutdown"):
        args = {"shutdown": ["/s", "/t", "0"], "restart": ["/r", "/t", "0"], "hibernate": ["/h"], "signout": ["/l"]}[what]
        subprocess.Popen(["shutdown", *args], creationflags=subprocess.CREATE_NO_WINDOW)

    @action("screen_off", "core.turn_off_the_displays", icon="monitor", short="core.screen_off")
    def screen_off(self):
        ctypes.windll.user32.PostMessageW(0xFFFF, 0x0112, 0xF170, 2)


    @action("screenshot", "core.capture_part_of_the_screen", icon="camera", short="core.capture_part_of_the_screen")
    async def screenshot(self):
        await asyncio.to_thread(winput.hotkey, "win+shift+s")

    @action("desktop", "core.show_the_desktop", icon="monitor", short="core.desktop")
    async def desktop(self):
        await asyncio.to_thread(winput.hotkey, "win+d")

    @action("close_window", "core.close_the_active_window", icon="x", short="core.close_window")
    async def close_window(self):
        await asyncio.to_thread(winput.hotkey, "alt+f4")

    @action("task_manager", "core.open_task_manager", icon="cpu", short="core.task_manager")
    def task_manager(self):
        os.startfile("taskmgr.exe")

    @action("explorer", "core.open_file_explorer", icon="folder", short="core.file_explorer")
    def explorer(self):
        os.startfile("explorer.exe")

    @action("settings", "core.open_a_windows_settings_page", icon="settings", short="core.settings", fields=[
        field("page", "core.page", kind="select", choices=SETTINGS_PAGES, default=""),
    ])
    def open_settings(self, page=""):
        os.startfile(f"ms-settings:{page}")

    @action("recycle", "core.empty_recycle_bin", icon="trash", short="core.empty_recycle_bin")
    def recycle(self):
        ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 7)


    @action("app", "core.open_or_close_an_app", icon="app", active="windows.running.{process|lower}", fields=[
        field("path", "core.program", kind="app"),
        field("args", "core.arguments", advanced=True),
        field("process", "core.process_name", kind="process", advanced=True, help="core.used_to_tell_whether_the_app"),
        field("mode", "core.if_the_app_is_already_open", kind="select", default="toggle",
              choices=[["toggle", "core.close_it"], ["open", "core.leave_it_as_is_open_only"], ["close", "core.close_it_never_open_it"]]),
    ])
    async def app(self, path="", args="", process="", mode="toggle"):
        name = process_of(path, process)
        running = name in await asyncio.to_thread(running_processes)
        self.apps.changed()
        if mode == "close" or (mode == "toggle" and running):
            await asyncio.to_thread(self._kill, name)
        else:
            path = os.path.expandvars(path)
            if args:
                subprocess.Popen([path, *shlex.split(args, posix=False)], cwd=os.path.dirname(path) or None)
            else:
                os.startfile(path)

    @staticmethod
    def _kill(name):
        for p in psutil.process_iter(["name"]):
            if (p.info["name"] or "").lower() == name:
                try:
                    p.terminate()
                except psutil.Error:
                    pass

    @action("open", "core.open_a_file_folder_or_website", icon="folder", fields=[
        field("target", "core.path_or_address", help="core.examples_c_games_https_twitch_tv"),
    ])
    def open(self, target=""):
        os.startfile(os.path.expandvars(target))

    @action("command", "core.run_a_command", icon="terminal", fields=[
        field("cmd", "core.command", kind="textarea"),
        field("admin", "core.run_as_administrator", kind="bool", default=False, help="core.windows_asks_for_administrator_rights_once"),
    ])
    async def command(self, cmd="", admin=False):
        if admin and not elevate.is_admin():
            return await elevate.run(cmd)
        subprocess.Popen(cmd, shell=True, creationflags=subprocess.CREATE_NO_WINDOW)

    @action("lock", "core.lock_the_pc", icon="lock", short="core.lock")
    def lock(self):
        ctypes.windll.user32.LockWorkStation()

    @action("sleep", "core.put_the_pc_to_sleep", icon="moon", short="core.sleep")
    def sleep(self):
        subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], creationflags=subprocess.CREATE_NO_WINDOW)

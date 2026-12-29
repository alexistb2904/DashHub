import asyncio
import os
import shlex

import psutil
from aiohttp import web

from .. import elevate, xdg
from ...core import i18n
from . import pulse
from . import input as linput
from . import dbus
from ..appwatch import AppWatch
from ..focus import whole
from ..capture import Capture
from ...api import Plugin, action, button, control, field, slider
from ..pc.integration import SETTINGS as PC_SETTINGS, PcIntegration
from ..pc.windowing import PRESETS as WINDOW_PRESETS

SETTINGS_PAGES = [["", "core.home"], ["sound", "core.sound"], ["display", "core.display"], ["bluetooth", "core.bluetooth_devices"],
                  ["network", "core.network"], ["windowsupdate", "core.system_updates"], ["nightlight", "core.night_light"],
                  ["notifications", "core.notifications"]]
KDE_PAGES = {"sound": "kcm_pulseaudio", "apps-volume": "kcm_pulseaudio", "display": "kcm_kscreen", "bluetooth": "kcm_bluetooth",
             "network": "kcm_networkmanagement", "nightlight": "kcm_nighttime", "notifications": "kcm_notifications"}
GNOME_PAGES = {"sound": "sound", "apps-volume": "sound", "display": "display", "bluetooth": "bluetooth", "network": "network",
               "nightlight": "display", "notifications": "notifications"}
KWIN = ("org.kde.kglobalaccel", "/component/kwin", "org.kde.kglobalaccel.Component", "invokeShortcut", "s")
LOGIND = ("org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager")

_apps = {"list": None}


def kde():
    return "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper()


def installed_apps():
    _apps["list"] = xdg.applications()
    return [{k: a[k] for k in ("name", "path", "process", "exe")} for a in _apps["list"]]


def _app_list():
    if _apps["list"] is None:
        installed_apps()
    return _apps["list"]


def flatpaks_running():
    if not xdg.which("flatpak"):
        return set()
    try:
        return {line.strip().lower() for line in xdg.run(["flatpak", "ps", "--columns=application"]).splitlines() if line.strip()}
    except Exception:
        return set()


def running_processes():
    names = {whole(p.info["name"]).lower() for p in psutil.process_iter(["name"])}
    if any(a["flatpak"] for a in _app_list()):
        names |= flatpaks_running()
    return names


def process_of(path, process=""):
    if process:
        return process.lower()
    if (path or "").endswith(".desktop"):
        entry = xdg.read_entry(path)
        return xdg.process_from_entry(entry).lower() if entry else ""
    return os.path.basename(path or "").lower()


def running_apps():
    running = running_processes()
    return [{**{k: a[k] for k in ("name", "path", "process", "exe")}, "title": a["name"]}
            for a in _app_list() if a["process"] and a["process"].lower() in running]


def process_list():
    found = {}
    for p in psutil.process_iter(["name", "exe"]):
        name = whole(p.info["name"])
        if name:
            entry = found.setdefault(name, {"name": name, "count": 0, "exe": ""})
            entry["count"] += 1
            entry["exe"] = entry["exe"] or p.info["exe"] or ""
    return sorted(found.values(), key=lambda e: e["name"].lower())


_icons = {}


def app_icon(path, process=""):
    key = (path or "", (process or "").lower())
    if key not in _icons:
        _icons[key] = _icon(*key)
    return _icons[key]


def _icon(path, process):
    name = ""
    if path.endswith(".desktop") and os.path.isfile(path):
        name = (xdg.read_entry(path) or {}).get("Icon", "")
    if not name and (process or path):
        wanted = process or os.path.basename(path).lower()
        app = next((a for a in _app_list() if a["process"].lower() == wanted), None)
        name = app["icon"] if app else wanted
    file = xdg.find_icon(name)
    if not file:
        return None
    try:
        with open(file, "rb") as f:
            return f.read(2_000_000)
    except OSError:
        return None


def browse_program():
    return xdg.pick_file(i18n.t("core.choose_a_program"))


async def master_volume(volume=None, mute=None, *, microphone=False):
    kind, target = ("source", "@DEFAULT_SOURCE@") if microphone else ("sink", "@DEFAULT_SINK@")
    if volume is not None:
        await pulse.set_volume(kind, target, volume)
    if mute is not None:
        await pulse.set_mute(kind, target, mute)
    name = await pulse.default(kind)
    node = next((n for n in await pulse.nodes(f"{kind}s") if n["name"] == name), None)
    if node is None:
        raise RuntimeError(f"no default {kind}")
    return node["volume"], node["muted"]


async def _first(*attempts):
    errors = []
    for attempt in attempts:
        try:
            result = attempt()
            if asyncio.iscoroutine(result):
                await result
            return
        except Exception as e:
            errors.append(str(e))
    raise RuntimeError(errors[-1] if errors else "unavailable")


def _launch(*cmd):
    if not xdg.which(cmd[0]):
        raise RuntimeError(f"{cmd[0]} not found")
    xdg.spawn(list(cmd))


class Linux(PcIntegration, Capture, Plugin):
    id = "windows"
    keywords = ["Linux"]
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
        elevate.watch(self.host.deck)
        await self.pc_start()

    async def poll(self):
        elevate.watch(self.host.deck)
        out = {"running": await self.apps.state(self.host.deck)}
        volume, microphone, devices = self.audio_wanted()
        if volume:
            try:
                out["volume"], out["muted"] = await master_volume()
            except Exception:
                pass
        if microphone:
            try:
                _, out["mic_muted"] = await master_volume(microphone=True)
            except Exception:
                pass
        if devices:
            try:
                out["audio"] = {await pulse.default("sink"): True, await pulse.default("source"): True}
            except Exception:
                pass
        return await self.pc_poll(out)

    async def stop(self):
        await self.pc_stop()

    def routes(self):
        return [("GET", "audio_devices", self._audio_devices), *self.pc_routes()]

    async def _audio_devices(self, req):
        return web.json_response(await self.audio_devices(req.query.get("kind")))

    async def audio_defaults(self):
        speaker = await pulse.default("sink")
        found = {"pc": next((n for n in await pulse.nodes("sinks") if n["name"] == speaker), None),
                 "mic": await pulse.twin(await pulse.default("source"))}
        return {key: n and (n["name"], n["description"] or n["name"]) for key, n in found.items()}

    async def audio_devices(self, kind=None):
        outputs, inputs = [[(n["name"], n["description"] or n["name"]) for n in await pulse.nodes(nodes) if not n["monitor"]]
                           for nodes in ("sinks", "sources")]
        groups = (("output", outputs, "core.outputs", "speaker"), ("input", inputs, "core.microphones", "mic"))
        return [{"value": value, "label": label, "group": i18n.t(group), "icon": icon}
                for name, devices, group, icon in groups if kind in (None, name) for value, label in devices]

    @control("volume", "core.windows_master_volume", icon="volume", value="windows.volume", muted="windows.muted", tap="windows.mute")
    async def volume(self, value):
        await master_volume(value)

    @action("mute", "core.mute_or_unmute_the_pc", icon="volume", icon_on="volume-off", short="core.pc_sound", active="windows.muted",
            keywords=["muet", "mute", "couper le son", "son", "volume", "silence", "sound", "audio"])
    async def mute(self):
        _, muted = await master_volume()
        await master_volume(None, not muted)

    @action("mic_mute", "core.mute_or_unmute_the_pc_mic", icon="mic", icon_on="mic-off", short="core.pc_microphone", active="windows.mic_muted",
            keywords=["micro", "muet", "mute", "couper le micro", "mic", "microphone"])
    async def mic_mute(self):
        _, muted = await master_volume(microphone=True)
        await master_volume(mute=not muted, microphone=True)

    @action("audio_device", "core.switch_the_sound_device", icon="headphones", select=True, active="windows.audio.{device}", fields=[
        field("device", "core.device", kind="remote", url="/p/windows/audio_devices"),
        field("other", "core.second_device", kind="remote", url="/p/windows/audio_devices", help="core.a_second_press_switches_to_it"),
    ])
    async def audio_device(self, device="", other=""):
        target = other if other and device in (await pulse.default("sink"), await pulse.default("source")) else device
        if not target:
            raise ValueError(i18n.t("core.pick_a_device"))
        kind = "source" if any(n["name"] == target for n in await pulse.nodes("sources")) else "sink"
        await pulse.set_default(kind, target)

    @action("volume_step", "core.turn_the_pc_volume_up_or", icon="volume", fields=[
        field("step", "core.by_how_much_in_negative_to", kind="number", default=5),
    ])
    async def volume_step(self, step=5):
        level, _ = await master_volume()
        await master_volume(level + float(step) / 100)

    @action("power", "core.shut_down_restart_or_sign_out", icon="power", fields=[
        field("what", "core.action", kind="select", default="shutdown",
              choices=[["shutdown", "core.shut_down"], ["restart", "core.restart"], ["hibernate", "core.hibernate"], ["signout", "core.sign_out"]]),
    ])
    async def power(self, what="shutdown"):
        member = {"shutdown": "PowerOff", "restart": "Reboot", "hibernate": "Hibernate"}.get(what)
        kde_member = {"shutdown": "logoutAndShutdown", "restart": "logoutAndReboot", "signout": "logout"}.get(what)
        attempts = []
        if kde() and kde_member:
            attempts.append(lambda: dbus.call("org.kde.Shutdown", "/Shutdown", "org.kde.Shutdown", kde_member))
        if member:
            attempts.append(lambda: dbus.call(*LOGIND, member, "b", [True], system=True))
            attempts.append(lambda: _launch("systemctl", {"PowerOff": "poweroff", "Reboot": "reboot", "Hibernate": "hibernate"}[member]))
        else:
            attempts.append(lambda: dbus.call("org.gnome.SessionManager", "/org/gnome/SessionManager", "org.gnome.SessionManager",
                                              "Logout", "u", [1]))
            attempts.append(lambda: _launch("loginctl", "terminate-session", os.environ.get("XDG_SESSION_ID", "")))
        await _first(*attempts)

    @action("screen_off", "core.turn_off_the_displays", icon="monitor", short="core.screen_off")
    async def screen_off(self):
        await _first(lambda: _launch("kscreen-doctor", "--dpms", "off"),
                     lambda: _launch("xset", "dpms", "force", "off"),
                     lambda: dbus.call("org.gnome.ScreenSaver", "/org/gnome/ScreenSaver", "org.gnome.ScreenSaver", "SetActive", "b", [True]))

    @action("screenshot", "core.capture_part_of_the_screen", icon="camera", short="core.capture_part_of_the_screen")
    async def screenshot(self):
        await _first(lambda: _launch("spectacle", "--region"),
                     lambda: _launch("gnome-screenshot", "--area", "--clipboard"),
                     lambda: _launch("flameshot", "gui"),
                     lambda: asyncio.to_thread(linput.hotkey, "printscreen"))

    @action("desktop", "core.show_the_desktop", icon="monitor", short="core.desktop")
    async def desktop(self):
        await _first(lambda: dbus.call(*KWIN, ["Show Desktop"]), lambda: asyncio.to_thread(linput.hotkey, "win+d"))

    @action("close_window", "core.close_the_active_window", icon="x", short="core.close_window")
    async def close_window(self):
        await _first(lambda: dbus.call(*KWIN, ["Window Close"]), lambda: asyncio.to_thread(linput.hotkey, "alt+f4"))

    @action("task_manager", "core.open_task_manager", icon="cpu", short="core.task_manager")
    def task_manager(self):
        tool = xdg.which("plasma-systemmonitor", "gnome-system-monitor", "missioncenter", "xfce4-taskmanager", "ksysguard", "lxtask")
        if not tool:
            raise RuntimeError(self.t("core.no_task_manager_found"))
        xdg.spawn([tool])

    @action("explorer", "core.open_file_explorer", icon="folder", short="core.file_explorer")
    def explorer(self):
        _launch("xdg-open", str(xdg.HOME))

    @action("settings", "core.open_a_windows_settings_page", icon="settings", short="core.settings", fields=[
        field("page", "core.page", kind="select", choices=SETTINGS_PAGES, default=""),
    ])
    def open_settings(self, page=""):
        if page == "windowsupdate":
            tool = xdg.which("plasma-discover", "gnome-software", "pamac-manager", "mintupdate")
            if tool:
                xdg.spawn([tool] + (["--mode", "update"] if tool.endswith("plasma-discover") else
                                    ["--mode", "updates"] if tool.endswith("gnome-software") else []))
                return
        if xdg.which("systemsettings"):
            xdg.spawn(["systemsettings"] + ([KDE_PAGES[page]] if page in KDE_PAGES else []))
        elif xdg.which("gnome-control-center"):
            xdg.spawn(["gnome-control-center"] + ([GNOME_PAGES[page]] if page in GNOME_PAGES else []))
        else:
            raise RuntimeError(self.t("core.no_settings_app_found"))

    @action("recycle", "core.empty_recycle_bin", icon="trash", short="core.empty_recycle_bin")
    async def recycle(self):
        await _first(lambda: xdg.arun("gio", "trash", "--empty"), lambda: xdg.arun("ktrash6", "--empty"),
                     lambda: xdg.arun("ktrash5", "--empty"))

    @action("app", "core.open_or_close_an_app", icon="app", active="windows.running.{process|lower}", fields=[
        field("path", "core.program", kind="app"),
        field("args", "core.arguments", advanced=True),
        field("process", "core.process_name", kind="process", advanced=True, help="core.used_to_tell_whether_the_app"),
        field("mode", "core.if_the_app_is_already_open", kind="select", default="toggle",
              choices=[["toggle", "core.close_it"], ["open", "core.leave_it_as_is_open_only"], ["close", "core.close_it_never_open_it"]]),
    ])
    async def app(self, path="", args="", process="", mode="toggle"):
        name = await asyncio.to_thread(process_of, path, process)
        running = name in await asyncio.to_thread(running_processes)
        self.apps.changed()
        if mode == "close" or (mode == "toggle" and running):
            await asyncio.to_thread(self._kill, name)
            return
        path = os.path.expanduser(os.path.expandvars(path))
        extra = shlex.split(args) if args else []
        if path.endswith(".desktop"):
            entry = xdg.read_entry(path)
            if entry is None:
                raise RuntimeError(self.t("core.app_not_found_path", path=path))
            if extra or not xdg.which("gio"):
                xdg.spawn(xdg.exec_args(entry, extra), cwd=entry.get("Path") or None)
            else:
                xdg.spawn(["gio", "launch", path])
        elif os.access(path, os.X_OK) and not os.path.isdir(path):
            xdg.spawn([path, *extra], cwd=os.path.dirname(path) or None)
        elif xdg.which(path):
            xdg.spawn([xdg.which(path), *extra])
        else:
            xdg.spawn(["xdg-open", path])

    @staticmethod
    def _kill(name):
        if "." in name and name in flatpaks_running():
            xdg.run(["flatpak", "kill", name])
            return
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
        _launch("xdg-open", os.path.expanduser(os.path.expandvars(target)))

    @action("command", "core.run_a_command", icon="terminal", fields=[
        field("cmd", "core.command", kind="textarea"),
        field("admin", "core.run_as_administrator", kind="bool", default=False, help="core.linux_asks_for_the_password_once"),
    ])
    async def command(self, cmd="", admin=False):
        if admin and not elevate.is_admin():
            return await elevate.run(cmd)
        xdg.spawn(cmd, shell=True, cwd=str(xdg.HOME))

    @action("lock", "core.lock_the_pc", icon="lock", short="core.lock")
    async def lock(self):
        await _first(lambda: dbus.call("org.freedesktop.ScreenSaver", "/ScreenSaver", "org.freedesktop.ScreenSaver", "Lock"),
                     lambda: xdg.arun("loginctl", "lock-session", *([os.environ["XDG_SESSION_ID"]] if os.environ.get("XDG_SESSION_ID") else [])),
                     lambda: xdg.arun("xdg-screensaver", "lock"))

    @action("sleep", "core.put_the_pc_to_sleep", icon="moon", short="core.sleep")
    async def sleep(self):
        await _first(lambda: dbus.call(*LOGIND, "Suspend", "b", [True], system=True), lambda: xdg.arun("systemctl", "suspend"))

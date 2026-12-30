import asyncio
import ctypes
import glob
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from functools import cached_property, lru_cache

import psutil

from ..dashboard import deck
from ..platform import focus, interfaces
from ..api import Plugin, field, preset
from . import power
from .processes import Processes

METRICS = [["cpu", "core.cpu"], ["ram", "core.memory"], ["gpu", "core.gpu"], ["vram", "core.video_memory"],
           ["disk", "core.system_disk"], ["net", "core.network"], ["swap", "core.page_file"],
           ["cpu_temp", "core.cpu_temperature"], ["gpu_temp", "core.gpu_temperature"], ["gpu_fan", "core.gpu_fan"],
           ["core_max", "core.busiest_core"], ["cpu_mhz", "core.cpu_clock"], ["cpu_watts", "core.cpu_power"], ["gpu_watts", "core.gpu_power"],
           ["disk_io", "core.disk_activity"], ["pc_battery", "core.laptop_battery"]]
if sys.platform == "darwin":
    METRICS = [metric for metric in METRICS if metric[0] not in ("vram", "gpu_fan", "cpu_mhz", "cpu_watts", "gpu_watts")]
GB = 2 ** 30


def vram_sizes():
    base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    if sys.platform != "win32":
        return []
    import winreg

    sizes = []
    for i in range(8):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, f"{base}\\{i:04d}") as key:
                sizes.append(winreg.QueryValueEx(key, "HardwareInformation.qwMemorySize")[0])
        except OSError:
            continue
    return sizes


def readable_hwinfo(host):
    plugin = host.plugins.get("hwinfo")
    return plugin if plugin and host.enabled(plugin) else None


def adapter(luid):
    if sys.platform != "win32":
        return None
    import winreg

    base = r"SOFTWARE\Microsoft\DirectX"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                with winreg.OpenKey(root, winreg.EnumKey(root, i)) as key:
                    try:
                        if winreg.QueryValueEx(key, "AdapterLuid")[0] & 0xFFFFFFFF == luid:
                            return winreg.QueryValueEx(key, "Description")[0], winreg.QueryValueEx(key, "DedicatedVideoMemory")[0]
                    except OSError:
                        continue
    except OSError:
        pass
    return None


SYSTEM_DISK = os.environ.get("SystemDrive", "C:") + "\\" if sys.platform == "win32" else "/"
HIDDEN_FS = {"squashfs", "overlay", "tmpfs", "devtmpfs", "efivarfs", "vfat", "iso9660"}
HIDDEN_MOUNTS = ("/boot", "/efi", "/snap/", "/var/lib/snapd", "/var/lib/docker")


def slug(name):
    # ASCII only, because templates read {system.drive.d.percent} with a [\w.] pattern.
    return re.sub(r"\W+", "_", name, flags=re.ASCII).strip("_").lower() or "root"


HARDWARE_TTL = 30
IDLE_CHECK = 1
HOOK_SAFETY = 5
WATCH_EVERY = 2
POWER_KEYS = ("gpu_watts", "gpu_watts_max", "gpu_mhz")
GPU_KEYS = ("gpu", "vram", "gpus", "card", "vram_used", "vram_total", "gpu_temp", "gpu_fan", *POWER_KEYS)
PROCESS_EVERY = 3
TOP = 10
CORE_KEYS = ("cores_load", "core_max")
CLOCK_KEYS = ("cpu_mhz", "cpu_mhz_max")
BATTERY_KEYS = ("on_battery", "pc_battery", "pc_battery_seconds")
DISK_KEYS = ("disk_read", "disk_write", "disk_io")
MONITOR_KEYS = ("cpu_temp", "cpu_watts")
BOARD_KEYS = ("cpu_temp", "fan_rpm")


def cached(ttl):
    def wrap(fn):
        box = [-ttl, None]

        def call():
            now = time.monotonic()
            if now - box[0] >= ttl:
                box[:] = [now, fn()]
            return box[1]

        return call

    return wrap


@lru_cache(maxsize=64)
def nic_number(name):
    if sys.platform != "win32":
        return None
    number = ctypes.c_uint64()
    failed = ctypes.windll.iphlpapi.ConvertInterfaceAliasToLuid(ctypes.c_wchar_p(name), ctypes.byref(number))
    return None if failed else number.value


@cached(5)
def up_nics():
    """The adapters that are up, each with the number Windows knows it by."""
    stats, addresses = interfaces.adapters()
    return {name: nic_number(name) for name in {**addresses, **stats}
            if name in stats and stats[name].isup and "loopback" not in name.lower() and name != "lo"}


ROW2, IN_OCTETS, OUT_OCTETS = 1352, 1208, 1280


def nic_counters():
    """The bytes received and sent by each adapter. psutil lists them all on every call, which costs Windows milliseconds: the known ones that are up are asked one by one, the others do not move."""
    up = up_nics()
    if None in up.values() or not up:
        return {name: (c.bytes_recv, c.bytes_sent) for name, c in psutil.net_io_counters(pernic=True).items()}
    out, row = {}, ctypes.create_string_buffer(ROW2)
    for name, number in up.items():
        ctypes.memset(row, 0, ROW2)
        ctypes.c_uint64.from_buffer(row).value = number
        if ctypes.windll.iphlpapi.GetIfEntry2(row):
            nic_number.cache_clear()
        else:
            out[name] = ctypes.c_uint64.from_buffer(row, IN_OCTETS).value, ctypes.c_uint64.from_buffer(row, OUT_OCTETS).value
    return out


def rates(now, before, span):
    """Megabits a second in and out: of the whole PC, and of each adapter that is up and in use."""
    moved = {name: [max(0, a - b) * 8 / span / 1e6 for a, b in zip(count, before[name])] for name, count in now.items() if name in before}
    down, up = (round(sum(way), 1) for way in zip((0, 0), *moved.values()))
    shown = up_nics()
    return (down, up), {name: tuple(round(way, 1) for way in ways) for name, ways in moved.items() if name in shown and any(now[name])}


@cached(HARDWARE_TTL)
def partitions():
    out, seen = [], set()
    for part in psutil.disk_partitions(all=False):
        if {"cdrom", "remote"} & set(part.opts.split(",")):
            continue
        if sys.platform != "win32":
            if part.fstype in HIDDEN_FS or part.mountpoint.startswith(HIDDEN_MOUNTS) or part.device in seen:
                continue
            seen.add(part.device)
        out.append(part.mountpoint)
    return out


@cached(PROCESS_EVERY)
def disks():
    system = SYSTEM_DISK.rstrip("\\/").upper() or "/"
    out = []
    for mountpoint in partitions():
        try:
            use = psutil.disk_usage(mountpoint)
        except OSError:
            continue
        name = mountpoint.rstrip("\\/") or "/"
        out.append({"name": name, "percent": round(use.percent), "used": round(use.used / GB), "total": round(use.total / GB),
                    "system": name.upper() == system})
    return sorted(out, key=lambda d: not d["system"])


def memory():
    """Bytes used, bytes in all, and how full the memory and the page file are."""
    if sys.platform == "win32":
        from ..platform.windows import load

        total, free = load.memory()
        return total - free, total, 100 * (total - free) / total, load.page_file()
    mem = psutil.virtual_memory()
    return mem.used, mem.total, mem.percent, psutil.swap_memory().percent


def cpu_load():
    # Above 64 cores Windows splits them in groups, psutil adds them up.
    if sys.platform == "win32" and psutil.cpu_count() <= 64:
        from ..platform.windows.load import CpuLoad

        return CpuLoad().read
    psutil.cpu_percent(None)
    return lambda: psutil.cpu_percent(None)


class _Util(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


class _Memory(ctypes.Structure):
    _fields_ = [("total", ctypes.c_ulonglong), ("free", ctypes.c_ulonglong), ("used", ctypes.c_ulonglong)]


def nvml_paths():
    if sys.platform != "win32":
        return ["libnvidia-ml.so.1"]
    # Recent drivers keep the library in their own folder of the driver store, not in System32.
    root = os.environ.get("SystemRoot", r"C:\Windows") + r"\System32"
    stores = glob.glob(root + r"\DriverStore\FileRepository\nv*\nvml.dll")
    return [root + r"\nvml.dll", *sorted(stores, key=os.path.getmtime, reverse=True)]


class Nvml:
    def __init__(self):
        self.lib, self.handles = None, []
        for path in nvml_paths():
            try:
                lib = ctypes.CDLL(path)
                if lib.nvmlInit_v2() != 0:
                    continue
            except (OSError, AttributeError):
                continue
            count = ctypes.c_uint()
            lib.nvmlDeviceGetCount_v2(ctypes.byref(count))
            for i in range(count.value):
                handle = ctypes.c_void_p()
                if lib.nvmlDeviceGetHandleByIndex_v2(i, ctypes.byref(handle)) == 0:
                    name = ctypes.create_string_buffer(96)
                    lib.nvmlDeviceGetName(handle, name, 96)
                    self.handles.append((handle, name.value.decode(errors="replace")))
            self.lib = lib
            break

    def sensors(self, handle, power=False):
        out, value, lib = {}, ctypes.c_uint(), self.lib
        reads = [("gpu_temp", lambda: lib.nvmlDeviceGetTemperature(handle, 0, ctypes.byref(value)), 1),
                 ("gpu_fan", lambda: lib.nvmlDeviceGetFanSpeed(handle, ctypes.byref(value)), 1)]
        if power:
            reads += [("gpu_watts", lambda: lib.nvmlDeviceGetPowerUsage(handle, ctypes.byref(value)), 1000),
                      ("gpu_watts_max", lambda: lib.nvmlDeviceGetEnforcedPowerLimit(handle, ctypes.byref(value)), 1000),
                      ("gpu_mhz", lambda: lib.nvmlDeviceGetClockInfo(handle, 0, ctypes.byref(value)), 1)]
        for key, read, scale in reads:
            try:
                if read() == 0 and (key != "gpu_temp" or 0 < value.value < 150):
                    out[key] = round(value.value / scale, 1 if key == "gpu_watts" else None)
            except AttributeError:
                pass
        return out


def amd_sensors(device, watts=False):
    out = power.amd_power(device) if watts else {}
    for key, name, scale in (("gpu_temp", "temp1_input", 1000), ("gpu_fan", "pwm1", 2.55)):
        for path in glob.glob(f"{device}/hwmon/hwmon*/{name}"):
            try:
                out[key] = round(int(open(path).read()) / scale)
            except (OSError, ValueError):
                pass
    return out


CPU_CHIPS = ("coretemp", "k10temp", "zenpower", "cpu_thermal")


def board_sensors():
    out = {}
    temps = getattr(psutil, "sensors_temperatures", dict)()
    chip = next((temps[c] for c in CPU_CHIPS if temps.get(c)), None)
    if chip:
        out["cpu_temp"] = round(max(t.current for t in chip))
    fans = [f.current for chip in getattr(psutil, "sensors_fans", dict)().values() for f in chip if f.current]
    if fans:
        out["fan_rpm"] = max(fans)
    return out


class LinuxGpus:
    def __init__(self):
        self.amd = [os.path.dirname(p) for p in sorted(glob.glob("/sys/class/drm/card[0-9]*/device/gpu_busy_percent"))]

    @cached_property
    def nvml(self):
        return Nvml()

    def read(self, watts=False):
        cards = []
        lib = self.nvml.lib
        for handle, name in self.nvml.handles:
            util, mem = _Util(), _Memory()
            if lib.nvmlDeviceGetUtilizationRates(handle, ctypes.byref(util)) or lib.nvmlDeviceGetMemoryInfo(handle, ctypes.byref(mem)):
                continue
            cards.append((mem.total, {"name": name, "gpu": int(util.gpu), "vram_used": round(mem.used / GB, 1),
                                      "vram_total": round(mem.total / GB, 1), "vram": round(mem.used / mem.total * 100) if mem.total else 0,
                                      **self.nvml.sensors(handle, watts)}))
        for device in self.amd:
            try:
                busy = int(open(f"{device}/gpu_busy_percent").read())
                used = int(open(f"{device}/mem_info_vram_used").read())
                total = int(open(f"{device}/mem_info_vram_total").read())
            except (OSError, ValueError):
                continue
            card = {"name": "AMD GPU", "gpu": busy, "vram_used": round(used / GB, 1), "vram_total": round(total / GB, 1),
                    "vram": round(used / total * 100) if total else 0, **amd_sensors(device, watts)}
            cards.append((total, card))
        return [card for _, card in sorted(cards, key=lambda c: -c[0])]


class System(Plugin):
    id = "system"
    name = "core.hardware"
    icon = "cpu"
    description = "core.cpu_memory_graphics_card_disk_and"
    category = "windows"
    on_demand = shown_only = True
    presets = [
        preset("core.cpu", "cpu", "gauge", w=4, h=2, label="core.cpu", path="system.cpu", max=100, unit="%", keywords=["cpu", "processor", "load"]),
        preset("core.memory", "cpu", "gauge", w=4, h=2, label="core.memory", path="system.ram", max=100, unit="%", keywords=["ram", "memory"]),
        preset("core.gpu", "monitor", "gauge", w=4, h=2, label="core.gpu", path="system.gpu", max=100, unit="%", keywords=["gpu", "graphics"]),
        preset("core.video_memory", "monitor", "gauge", w=4, h=2, label="core.video_memory", path="system.vram", max=100, unit="%", keywords=["vram", "gpu", "ram", "memory"]),
        preset("core.cpu_graph", "sliders", "graph", w=4, h=2, label="core.cpu", path="system.cpu", max=100, unit="%", keywords=["cpu", "processor", "load"]),
        preset("core.gpu_graph", "sliders", "graph", w=4, h=2, label="core.gpu", path="system.gpu", max=100, unit="%", keywords=["gpu", "graphics"]),
        preset("core.cpu_temperature", "thermometer", "gauge", w=4, h=2, label="core.cpu_temperature", path="system.cpu_temp", max=100, unit="°C", keywords=["cpu", "temp", "temperature"]),
        preset("core.gpu_temperature", "thermometer", "gauge", w=4, h=2, label="core.gpu_temperature", path="system.gpu_temp", max=100, unit="°C", keywords=["gpu", "temp", "temperature"]),
        preset("core.pc_uptime", "clock", "value", label="core.uptime", icon="clock", text="{system.uptime}"),
        preset("core.processes", "app", "value", label="core.processes", icon="app", text="{system.processes}"),
        preset("core.busiest_core", "cpu", "gauge", w=4, h=2, label="core.busiest_core", path="system.core_max", max=100, unit="%",
               keywords=["cpu", "core", "thread", "load"]),
        preset("core.cpu_clock", "cpu", "value", label="core.cpu_clock", icon="cpu", text="{system.cpu_mhz} MHz",
               keywords=["cpu", "clock", "frequency", "mhz", "ghz"]),
        preset("core.cpu_power", "bolt", "gauge", w=4, h=2, label="core.cpu_power", path="system.cpu_watts", max=150, unit="W",
               keywords=["cpu", "power", "watts", "energy"]),
        preset("core.gpu_power", "bolt", "gauge", w=4, h=2, label="core.gpu_power", path="system.gpu_watts", max=300, unit="W",
               keywords=["gpu", "power", "watts", "energy"]),
        preset("core.gpu_clock", "monitor", "value", label="core.gpu_clock", icon="monitor", text="{system.gpu_mhz} MHz",
               keywords=["gpu", "clock", "frequency", "mhz"]),
        preset("core.disk_activity", "disk", "value", label="core.disk_activity", icon="disk", text="↓ {system.disk_read}  ↑ {system.disk_write} MB/s",
               keywords=["disk", "drive", "ssd", "read", "write", "io"]),
        preset("core.laptop_battery", "battery", "gauge", w=4, h=2, label="core.laptop_battery", path="system.pc_battery", max=100, unit="%",
               alert=101, keywords=["battery", "laptop", "power", "charge"]),
    ]
    if sys.platform == "darwin":
        presets = [p for p in presets if p["label"] not in ("core.cpu_power", "core.gpu_power", "core.cpu_clock", "core.gpu_clock")]
    elif not power.RaplPower().zones:
        presets = [p for p in presets if p["label"] != "core.cpu_power"]
    if not power.battery():
        presets = [p for p in presets if p["label"] != "core.laptop_battery"]
    if sys.platform == "darwin":
        presets = [p for p in presets if p["widget"].get("path") != "system.vram"]
    if not sys.platform.startswith("linux") and sys.platform not in ("darwin", "win32"):
        presets = [p for p in presets if p["widget"].get("path") != "system.cpu_temp"]
    widgets = [
        dict(type="system.stats", label="core.pc_load_bars", icon="cpu", w=4, h=2, keywords=["cpu", "gpu", "ram", "vram", "load"], fields=[
            field("metrics", "core.metrics_shown", kind="multi", choices=METRICS, default=["cpu", "ram", "disk"] if sys.platform == "darwin" else ["cpu", "ram", "vram"]),
            field("palette", "core.palette", kind="palette", default=""),
            field("colors", "core.colors_by_name", kind="namecolors"),
        ]),
        dict(type="system.top", label="core.busiest_apps", icon="app", w=4, h=4, keywords=["process", "task", "manager", "cpu", "ram", "memory", "app"], fields=[
            field("sort", "core.sort_by", kind="variant", default="cpu", choices=[["cpu", "core.cpu"], ["ram", "core.memory"]]),
            field("rows", "core.rows_shown", kind="range", default=5, min=1, max=TOP, step=1),
        ]),
        dict(type="system.cores", label="core.cpu_cores", icon="cpu", w=4, h=2, keywords=["cpu", "core", "thread", "load", "processor"]),
    ]

    def __init__(self, host, folder):
        super().__init__(host, folder)
        self.gpu = self.linux_gpu = self.reader = None
        self.front, self.focus_listeners, self.focus_wake = {}, {}, asyncio.Event()
        self.launches = focus.LaunchWatch()
        self.follower = self.watcher = None

    @property
    def interval(self):
        return deck.checks(self.host.deck)["system"]

    @property
    def always(self):
        return "system" in self.host.usage.automated

    def _wants(self, keys, kind=None):
        usage = self.host.usage
        return usage.everything or usage.editing() or bool(usage.words.intersection(keys)) or kind in usage.types

    async def start(self):
        self.gpu_ready = False
        self.cards = {}
        self.sizes = vram_sizes()
        # psutil compares with the last call of the same thread, so the readings keep one of their own.
        self.reader = ThreadPoolExecutor(1, thread_name_prefix="hardware")
        await self._aside(self._first)
        self.speed, self.nic_speed = (0.0, 0.0), {}
        self.counted_at, self.counted = -PROCESS_EVERY, 0
        self.board_at, self.board = -HARDWARE_TTL, {}
        self.linux_gpu = LinuxGpus() if sys.platform.startswith("linux") else None
        self.processes = self.clock = self.monitor = None
        self.rapl = power.RaplPower() if sys.platform.startswith("linux") else None
        self.disk_activity = power.DiskActivity()
        self.top, self.top_at, self.monitored, self.monitor_at = {}, 0.0, {}, -PROCESS_EVERY
        self.nvml = None
        self.gpu_temperature_at, self.gpu_temperatures, self.gpu_measured = -PROCESS_EVERY, {}, set()
        self.mac_gpu = None
        if sys.platform == "darwin":
            from ..platform.macos.hardware import MacGpus
            self.mac_gpu = MacGpus()
        self.follow()

    def follow(self):
        if self.follower:
            return
        loop, wake = asyncio.get_running_loop(), self.focus_wake

        def woken():
            if not loop.is_closed():
                loop.call_soon_threadsafe(wake.set)

        self.watcher = asyncio.create_task(focus.watch(woken, details=lambda: any(self.focus_listeners.values())))
        self.follower = asyncio.create_task(self._follow(wake))

    async def _aside(self, fn, *args):
        return await asyncio.get_running_loop().run_in_executor(self.reader, fn, *args)

    def _open_gpu(self):
        if self.gpu:
            return
        try:
            from ..platform.windows.load import Gpus

            gpu = Gpus()
            gpu.read()
            # A load is measured between two reads: read at once, the first one is always 0.
            time.sleep(0.25)
            self.gpu = gpu
        except Exception:
            self.gpu = None

    def _since(self, seconds):
        hours, minutes = int(seconds // 3600), int(seconds % 3600 // 60)
        if hours >= 24:
            return self.t("core.days_d_hours_h", days=hours // 24, hours=hours % 24)
        return self.t("core.hours_h_minutes_02d_min", hours=hours, minutes=minutes)

    def _first(self):
        psutil.cpu_percent(None, percpu=True)
        self.cpu, self.net = cpu_load(), (time.time(), nic_counters())

    def _basics(self):
        now, counters, (then, before) = time.time(), nic_counters(), self.net
        if now - then >= 0.5:
            self.speed, self.nic_speed = rates(counters, before, now - then)
            self.net = (now, counters)
        if time.monotonic() - self.counted_at >= PROCESS_EVERY:
            self.counted_at, self.counted = time.monotonic(), len(psutil.pids())
        drives, (used, total, ram, swap) = disks(), memory()
        return {
            "platform": sys.platform,
            "cpu": round(self.cpu()),
            "ram": round(ram),
            "ram_used": round(used / GB, 1),
            "ram_total": round(total / GB, 1),
            "disk": next((d["percent"] for d in drives if d["system"]), None) or round(psutil.disk_usage(SYSTEM_DISK).percent),
            "net_down": self.speed[0],
            "net_up": self.speed[1],
            "disks": drives,
            "drive": {slug(d["name"]): {k: d[k] for k in ("percent", "used", "total")} for d in drives},
            "nic": {slug(name): {"name": name, "down": down, "up": up} for name, (down, up) in self.nic_speed.items()},
            "swap": round(swap),
            "processes": self.counted,
            "cores": psutil.cpu_count(),
            "uptime": self._since(now - psutil.boot_time()),
            "uptime_seconds": round(now - psutil.boot_time()),
        }

    async def poll(self):
        out = await self._aside(self._basics)
        usage = self.host.usage
        await self._extras(out)
        sensor_defaults = getattr(usage, "sensor_defaults", ())
        if self.mac_gpu and (sensor_defaults or usage.reads("system", "cpu_temp", "gpu_temp", "fan_rpm")):
            from ..platform.macos.hardware import temperatures
            out.update(await asyncio.to_thread(temperatures))
        gpu = "gpu" in sensor_defaults or usage.reads("system", *GPU_KEYS)
        watts = self._wants(POWER_KEYS)
        if sys.platform == "win32" and gpu:
            temps = "gpu" in sensor_defaults or usage.reads("system", "gpu_temp", strict=True) or usage.editing()
            sensors = usage.reads("system", "gpu_fan", *POWER_KEYS, strict=True) or usage.editing()
            gpus = await self._windows_gpus(temps, sensors, watts)
            if gpus:
                out["gpus"] = gpus
                out.update({k: v for k, v in gpus[0].items() if k != "name"})
        if self.linux_gpu and gpu:
            try:
                gpus = await asyncio.to_thread(self.linux_gpu.read, watts)
                if gpus:
                    out["gpus"] = gpus
                    out.update({k: v for k, v in gpus[0].items() if k != "name"})
            except Exception:
                pass
        if self.mac_gpu and gpu:
            try:
                gpus = await asyncio.to_thread(self.mac_gpu.read)
                if gpus:
                    out["gpus"] = gpus
                    out.update({k: v for k, v in gpus[0].items() if k != "name"})
            except Exception:
                pass
        if "gpus" in out:
            out["card"] = {str(i + 1): card for i, card in enumerate(out["gpus"])}
        return {**out, **await self._programs(), **self.front}

    async def _programs(self):
        """When the apps of a profile started, and whether the ones that conditions name are open."""
        watched = {focus.app_name(app) for p in self.host.profiles() if deck.profile_trigger(p) == "launch" for app in p["apps"]} - {""}
        asked = self.host.usage.open_apps
        running = await asyncio.to_thread(focus.running_names) if watched or asked else set()
        # A dot would cut the path of the value in two.
        names = {name.replace(".", "_") for name in running} if asked else ()
        return {"profile_launches": dict(self.launches.update(watched, running)), **({"open": {app: app in names for app in asked}} if asked else {})}

    async def _windows_gpus(self, temps, sensors, watts):
        cards = []
        if not self.gpu_ready:
            self.gpu_ready = True
            await asyncio.to_thread(self._open_gpu)
        if self.gpu:
            try:
                for luid, (load, used) in (await self._aside(self.gpu.read)).items():
                    if luid not in self.cards:
                        name, total = adapter(luid[1]) or ("GPU", 0)
                        self.cards[luid] = (name, next((v for v in sorted(self.sizes) if total <= v <= total * 1.1),
                                                       total or max(self.sizes, default=0)))
                    name, total = self.cards[luid]
                    if name.startswith("Microsoft"):
                        continue
                    card = {"name": name, "gpu": round(min(load, 100)), "vram_used": round(used / GB, 1)}
                    if total:
                        card.update(vram=round(used / total * 100), vram_total=round(total / GB, 1))
                    cards.append((total, luid, card))
            except Exception:
                pass
        # Windows gives the temperature by itself. NVIDIA's library holds 20 MB until DashHub closes, so it only loads for the rest.
        if temps and not sensors and cards:
            await self._adapter_temperatures(cards)
        if sensors or temps and (not cards or any("NVIDIA" in card["name"] and luid not in self.gpu_measured for _, luid, card in cards)):
            if self.nvml is None:
                self.nvml = await asyncio.to_thread(Nvml)
            native = await asyncio.to_thread(lambda: {name: self.nvml.sensors(handle, watts) for handle, name in self.nvml.handles})
            if not cards:
                return [{"name": name, **values} for name, values in native.items() if values]
            for _, _, card in cards:
                card.update(native.get(card["name"], {}))
            if temps:
                await self._adapter_temperatures(cards)
        return [card for _, _, card in sorted(cards, key=lambda row: -row[0])]

    async def _adapter_temperatures(self, cards):
        missing = [luid for _, luid, card in cards if "gpu_temp" not in card]
        if not missing:
            return
        from ..platform.windows import gpu_temperature
        now = time.monotonic()
        if now - self.gpu_temperature_at >= PROCESS_EVERY:
            self.gpu_temperature_at = now
            before, self.gpu_temperatures = self.gpu_temperatures.keys(), await asyncio.to_thread(gpu_temperature.read, missing)
            # One missed read is forgiven, a second in a row hands the card over to NVIDIA's library.
            self.gpu_measured = self.gpu_measured & before | self.gpu_temperatures.keys()
        for _, luid, card in cards:
            if luid in self.gpu_temperatures:
                temp = self.gpu_temperatures[luid]
                card.setdefault("gpu_temp", round(temp) if "NVIDIA" in card["name"] else temp)

    async def _windows_hardware(self):
        monitor = self.monitor or power.hardware_monitor()
        self.monitor = monitor
        try:
            values = await asyncio.to_thread(monitor.read)
        except Exception:
            values = {}
        hwinfo = readable_hwinfo(self.host)
        if hwinfo:
            snapshot = await asyncio.to_thread(hwinfo.sample)
            if "cpu_temp" in snapshot:
                values["cpu_temp"] = snapshot["cpu_temp"]
        if "cpu_temp" not in values:
            from ..platform.windows.sensor_exports import cpu_temperature

            temp = await asyncio.to_thread(cpu_temperature)
            if temp is not None:
                values["cpu_temp"] = temp
        return values

    async def _extras(self, out):
        mono, defaults = time.monotonic(), getattr(self.host.usage, "sensor_defaults", frozenset())
        if self.linux_gpu:
            # Reading every chip of the board takes milliseconds: often for a screen that shows it, now and then for whoever asks for the state.
            if self._wants(BOARD_KEYS) or defaults & {"cpu", "fan"} or self.host.usage.whole(self.id) or mono - self.board_at >= HARDWARE_TTL:
                self.board_at, self.board = mono, await self._aside(board_sensors)
            out.update(self.board)
        if self._wants(CORE_KEYS, "system.cores"):
            cores = [round(c) for c in await self._aside(psutil.cpu_percent, None, True)]
            out.update(cores_load=cores, core_max=max(cores, default=0))
        if self._wants(CLOCK_KEYS):
            self.clock = self.clock or await self._aside(power.CpuClock)
            if mhz := await self._aside(self.clock.read):
                out["cpu_mhz"] = mhz
            if self.clock.top:
                out["cpu_mhz_max"] = self.clock.top
        if self.rapl and self._wants(("cpu_watts",)) and (watts := self.rapl.read()) is not None:
            out["cpu_watts"] = watts
        if sys.platform == "win32":
            if not self._wants(MONITOR_KEYS) and "cpu" not in defaults:
                self.monitored = {}
            elif mono - self.monitor_at >= PROCESS_EVERY:
                self.monitor_at = mono
                self.monitored = await self._windows_hardware()
            out.update(self.monitored)
        if self._wants(BATTERY_KEYS):
            out.update(power.battery())
        if self._wants(DISK_KEYS):
            out.update(await self._aside(self.disk_activity.read))
        else:
            self.disk_activity.last = None
        if self._wants(("top_cpu", "top_ram"), "system.top"):
            if mono >= self.top_at:
                self.processes = self.processes or Processes()
                ready, by_cpu, by_ram = await asyncio.to_thread(self.processes.read, TOP)
                self.top = {"top_cpu": by_cpu, "top_ram": by_ram} if ready else {**self.top, "top_ram": by_ram}
                self.top_at = mono + (PROCESS_EVERY if ready else 1)
            out.update(self.top)
        elif self.processes:
            self.processes.reset()
            self.top, self.top_at = {}, 0.0

    async def stop(self):
        self.gpu, self.gpu_ready = None, False
        self.reader.shutdown(wait=False)
        self.front = {}
        if self.host.enabled(self):
            for task in (self.follower, self.watcher):
                task.cancel()
            self.follower = self.watcher = None

    def subscribe_focus(self, listener, *, details=False):
        self.focus_listeners[listener] = details
        self.focus_wake.set()

        def unsubscribe():
            self.focus_listeners.pop(listener, None)
            self.focus_wake.set()

        return unsubscribe

    async def _follow(self, wake):
        woke, detailed_at, detailed = True, 0.0, None
        while True:
            profiles = self.host.profiles()
            modes = {deck.profile_trigger(p) for p in profiles if p.get("apps")}
            modes |= {"fullscreen" for p in profiles if p.get("anyFullscreen")}
            shown = (self.host.watched() or self.id in self.host.usage.kept) and not self.host.usage.waits(self)
            # A condition on a widget or in an automation reads it too.
            front_need = bool(shown and (modes & {"foreground", "fullscreen"} or self.host.usage.reads("system", "focus", strict=True)))
            watchers = self.focus_listeners
            details = True if any(v is True for v in watchers.values()) else "app" if any(watchers.values()) else False
            due = not details or woke or time.monotonic() - detailed_at >= WATCH_EVERY
            if front_need or watchers:
                wake.clear()
                fullscreen = front_need and "fullscreen" in modes
                # Profiles may check many times a second: the window title the listeners want is read on focus changes and every WATCH_EVERY.
                window = await focus.foreground(fullscreen=fullscreen, details=details if due else False)
                if not due and window and detailed and window.app != detailed.app:
                    window, due = await focus.foreground(fullscreen=fullscreen, details=details), True
                if due and details:
                    detailed_at, detailed = time.monotonic(), window
            else:
                window = None
            if watchers and due:
                now = time.time()
                for listener in tuple(watchers):
                    if listener not in self.focus_listeners:
                        continue
                    try:
                        listener(window, now)
                    except Exception:
                        print("Could not deliver a foreground notification.", flush=True)
            if shown:
                front = window if front_need else None
                found = {} if front is None else {"focus": front.app, **({} if front.fullscreen is None else {"fullscreen": front.fullscreen})}
                if not self.host.enabled(self):
                    if profiles or self.host.usage.open_apps:
                        try:
                            self.host.set_state("system", {**await self._programs(), **found})
                        except psutil.Error:
                            pass
                elif found != self.front:
                    self.front = found
                    current = self.host.state.get("system")
                    if current is not None:
                        self.host.set_state("system", {**{k: v for k, v in current.items() if k not in ("focus", "fullscreen")}, **found})
            try:
                interval = focus.poll_every(deck.checks(self.host.deck)["focus"])
                if not (front_need or watchers):
                    interval = IDLE_CHECK
                elif watchers and not front_need:
                    interval = max(interval, WATCH_EVERY)
                elif not watchers and focus.backend() == "windows" and "fullscreen" not in modes:
                    interval = max(interval, HOOK_SAFETY)
                async with asyncio.timeout(interval):
                    await wake.wait()
            except asyncio.TimeoutError:
                pass
            woke = wake.is_set()
            wake.clear()

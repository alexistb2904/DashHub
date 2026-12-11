"""Read-only hardware telemetry, no sudo, private frameworks or external tools.

Temperatures come from the AppleSMC IOKit user client (smc.py): undocumented keys, read only.

IORegistry properties are driver-dependent and are not a stable Apple API.
Known properties are also used by Stats (exelban/stats, Modules/GPU and
Modules/Bluetooth). Missing or invalid values are deliberately not invented.
"""
import json
import math
import plistlib
import subprocess
import threading
import time

from ..xdg import clean_env


def registry(service):
    if service not in ("IOAccelerator", "AppleDeviceManagementHIDEventService"):
        raise ValueError("Unknown IORegistry service")
    try:
        result = subprocess.run(["/usr/sbin/ioreg", "-a", "-r", "-d", "1", "-c", service],
                                capture_output=True, timeout=3, check=True, env=clean_env())
        if len(result.stdout) > 4_000_000:
            return []
        rows = plistlib.loads(result.stdout)
        return rows if isinstance(rows, list) else []
    except (OSError, ValueError, plistlib.InvalidFileException, subprocess.SubprocessError):
        return []


def percent(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or not 0 <= value <= 100:
        return None
    return round(value)


def text(value):
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace").strip("\x00")
    return value if isinstance(value, str) else ""


def gpu_cards(rows):
    cards = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        stats = row.get("PerformanceStatistics")
        if not isinstance(stats, dict):
            continue
        load = next((p for key in ("Device Utilization %", "GPU Activity(%)")
                     if (p := percent(stats.get(key))) is not None), None)
        if load is None:
            continue
        name = text(row.get("model")) or text(row.get("IOName")) or text(row.get("IOClass")) or "GPU"
        card = {"name": name, "gpu": load}
        # In use system memory is shared/system allocation, not dedicated VRAM.
        memory = stats.get("In use system memory")
        if isinstance(memory, int) and not isinstance(memory, bool) and memory >= 0:
            card["gpu_shared_used"] = round(memory / (2 ** 30), 2)
        cards.append(card)
    return cards


class MacGpus:
    def __init__(self, temperatures=None):
        self.last = []
        self.checked = -1e20
        self.temperatures = temperatures

    def read(self):
        now = time.monotonic()
        if now - self.checked >= 2:
            self.last = with_temperature(gpu_cards(registry("IOAccelerator")), self._sensors())
            self.checked = now
        return self.last

    def _sensors(self):
        if self.temperatures is None:
            self.temperatures = sensors()
        return self.temperatures.read()


def with_temperature(cards, temperatures):
    """The SMC has one GPU temperature: only given to a Mac with a single GPU (all Apple silicon), never guessed."""
    gpu_temp = temperatures.get("gpu_temp") if isinstance(temperatures, dict) else None
    if len(cards) == 1 and isinstance(gpu_temp, (int, float)) and math.isfinite(gpu_temp) and "gpu_temp" not in cards[0]:
        cards = [{**cards[0], "gpu_temp": round(gpu_temp)}, *cards[1:]]
    return cards


_sensors = None


def sensors():
    """The shared SMC reader (opened lazily, at most once a minute after a failure)."""
    global _sensors
    if _sensors is None:
        from .smc import Temperatures
        _sensors = Temperatures()
    return _sensors


def temperatures():
    """{"cpu_temp": °C, "gpu_temp": °C}, whichever the SMC gives; {} elsewhere."""
    return sensors().read()


def bluetooth_batteries(rows):
    found = {}
    for row in rows:
        if not isinstance(row, dict) or row.get("BluetoothDevice") is not True:
            continue
        name = text(row.get("Product")).strip()
        level = percent(row.get("BatteryPercent"))
        if not name or level is None:
            continue
        # Do not publish serial numbers, addresses or unrelated registry data.
        found.setdefault(name, {"name": name, "level": level,
                               "charging": row.get("BatteryIsCharging") is True,
                               "source": "Bluetooth"})
    return list(found.values())


def profiler_batteries(data):
    """Connected Bluetooth devices with a battery level in `system_profiler SPBluetoothDataType -json`.

    AirPods and most headphones only report here (left, right and case; the case is left out and the
    lowest bud is shown). Names come from the user's own pairing list; addresses are not kept.
    """
    out = []
    sections = data.get("SPBluetoothDataType") if isinstance(data, dict) else None
    for section in sections if isinstance(sections, list) else ():
        connected = section.get("device_connected") if isinstance(section, dict) else None
        for entry in connected if isinstance(connected, list) else ():
            for name, info in (entry.items() if isinstance(entry, dict) else ()):
                if not isinstance(info, dict) or not isinstance(name, str) or not name.strip():
                    continue
                levels = [level for key in ("device_batteryLevelLeft", "device_batteryLevelRight", "device_batteryLevelMain")
                          if (level := _profiler_level(info.get(key))) is not None]
                if not levels:
                    continue
                device = {"name": name.strip(), "level": min(levels), "charging": False, "source": "Bluetooth"}
                if str(info.get("device_minorType", "")).lower() in ("headphones", "headset") or len(levels) > 1:
                    device["kind"] = "headphones"
                out.append(device)
    return out


def _profiler_level(value):
    if not isinstance(value, str) or not value.strip().endswith("%"):
        return None
    try:
        return percent(int(value.strip().rstrip("%").strip()))
    except ValueError:
        return None


class Profiler:
    """system_profiler takes seconds of CPU: run it at most once a minute, in the background, never in the caller."""

    EVERY = 60

    def __init__(self, run=None, clock=time.monotonic):
        self.run = run or self._run
        self.clock = clock
        self.devices = []
        self.at = None
        self.thread = None
        self.lock = threading.Lock()

    @staticmethod
    def _run():
        result = subprocess.run(["/usr/sbin/system_profiler", "SPBluetoothDataType", "-json"],
                                capture_output=True, timeout=20, check=True, env=clean_env())
        if len(result.stdout) > 4_000_000:
            return []
        return profiler_batteries(json.loads(result.stdout))

    def _refresh(self):
        try:
            devices = self.run()
        except (OSError, ValueError, subprocess.SubprocessError):
            devices = None
        with self.lock:
            if devices is not None:
                self.devices = devices
            self.thread = None

    def read(self, wait=False):
        """The last result; starts a refresh when it is older than a minute (wait=True: wait for it, for tests)."""
        with self.lock:
            due = self.thread is None and (self.at is None or self.clock() - self.at >= self.EVERY)
            if due:
                self.at = self.clock()
                self.thread = threading.Thread(target=self._refresh, name="dashhub-bluetooth", daemon=True)
                self.thread.start()
            thread = self.thread
        if wait and thread is not None:
            thread.join()
        with self.lock:
            return list(self.devices)


_profiler = Profiler()


def bluetooth():
    """HID devices from IORegistry (Magic Mouse/Keyboard/Trackpad...), then headphones from system_profiler."""
    found = bluetooth_batteries(registry("AppleDeviceManagementHIDEventService"))
    names = {d["name"] for d in found}
    return found + [d for d in _profiler.read() if d["name"] not in names]


def controller_batteries(controllers, charging_states):
    """The GameController framework reports -1 for an unknown battery level."""
    out = []
    counts = {}
    for controller in controllers:
        try:
            battery = controller.battery()
            if battery is None:
                continue
            raw = battery.batteryLevel()
            level = percent(raw * 100)
            if level is None:
                continue
            name = text(controller.vendorName()).strip() or "Controller"
            counts[name] = counts.get(name, 0) + 1
            label = name if counts[name] == 1 else f"{name} {counts[name]}"
            out.append({"name": label, "level": level, "charging": battery.batteryState() in charging_states,
                        "source": "GameController", "kind": "gamepad"})
        except (AttributeError, TypeError, ValueError):
            continue
    return out


def controllers():
    import objc
    from GameController import GCController, GCDeviceBatteryStateCharging
    with objc.autorelease_pool():
        return controller_batteries(GCController.controllers(), {GCDeviceBatteryStateCharging})

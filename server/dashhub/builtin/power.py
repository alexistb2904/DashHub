from functools import lru_cache
import glob
import threading
import sys
import time

import psutil

RAPL = "/sys/class/powercap/intel-rapl:*"
CPU_CHIPS = ("/intelcpu/", "/amdcpu/")
HARDWARE_MONITORS = ("root\\LibreHardwareMonitor", "root\\OpenHardwareMonitor")
MONITOR_RETRY = 60


def text(path):
    with open(path) as f:
        return f.read()


class RaplPower:
    """Package power from the kernel's energy counters. Most distributions keep them root-only, then this stays empty."""

    def __init__(self, root=RAPL):
        self.zones, self.last = [], None
        for zone in sorted(glob.glob(root)):
            try:
                if not text(f"{zone}/name").startswith("package"):
                    continue
                int(text(f"{zone}/energy_uj"))
                self.zones.append((f"{zone}/energy_uj", int(text(f"{zone}/max_energy_range_uj"))))
            except (OSError, ValueError):
                continue

    def read(self):
        if not self.zones:
            return None
        try:
            now, energy = time.monotonic(), [int(text(path)) for path, _ in self.zones]
        except (OSError, ValueError):
            self.zones = []
            return None
        last, self.last = self.last, (now, energy)
        if not last or now - last[0] < 0.2:
            return None
        used = sum((e - b) % top for e, b, (_, top) in zip(energy, last[1], self.zones))
        return round(used / 1e6 / (now - last[0]), 1)


class WindowsClock:
    """The clock Task Manager shows: the base frequency scaled by the performance counter."""

    def __init__(self):
        import win32pdh

        self.pdh = win32pdh
        self.query = win32pdh.OpenQuery()
        self.performance = win32pdh.AddEnglishCounter(self.query, r"\Processor Information(_Total)\% Processor Performance")
        self.base = win32pdh.AddEnglishCounter(self.query, r"\Processor Information(_Total)\Processor Frequency")
        win32pdh.CollectQueryData(self.query)

    def read(self):
        self.pdh.CollectQueryData(self.query)
        performance = self.pdh.GetFormattedCounterValue(self.performance, self.pdh.PDH_FMT_DOUBLE)[1]
        base = self.pdh.GetFormattedCounterValue(self.base, self.pdh.PDH_FMT_DOUBLE)[1]
        return round(base * performance / 100) if base > 0 and performance > 0 else None


class CpuClock:
    def __init__(self):
        self.windows, self.top = None, None
        if sys.platform == "win32":
            try:
                self.windows = WindowsClock()
            except Exception:
                self.windows = None
        if sys.platform == "darwin":
            return
        try:
            freq = psutil.cpu_freq()
            self.top = round(freq.max) if freq and freq.max else None
        except (OSError, NotImplementedError, AttributeError):
            pass

    def read(self):
        if self.windows:
            try:
                return self.windows.read()
            except Exception:
                return None
        if sys.platform == "darwin":
            return None
        try:
            freq = psutil.cpu_freq()
        except (OSError, NotImplementedError):
            return None
        return round(freq.current) if freq and freq.current else None


def monitor_values(rows):
    temps, power = {}, {}
    for identifier, name, kind, value in rows:
        if not str(identifier).startswith(CPU_CHIPS) or not isinstance(value, (int, float)) or value <= 0:
            continue
        if kind == "Temperature":
            temps[str(name)] = value
        elif kind == "Power":
            power[str(name)] = value
    out = {}
    temp = next((temps[n] for n in ("CPU Package", "Core (Tctl/Tdie)", "Core (Tctl)", "Tdie", "Core Average") if n in temps), None)
    if temp is None and temps:
        temp = max(temps.values())
    if temp is not None and temp < 150:
        out["cpu_temp"] = round(temp)
    watts = next((power[n] for n in ("Package", "CPU Package") if n in power), None)
    if watts is not None:
        out["cpu_watts"] = round(watts, 1)
    return out


class HardwareMonitor:
    def __init__(self):
        self.namespace, self.checked = None, float("-inf")
        self.lock, self.sampled_at, self.snapshot = threading.Lock(), float("-inf"), ("", [])

    def read(self):
        return monitor_values(self.sample()[1])

    def sample(self):
        with self.lock:
            now = time.monotonic()
            if now - self.sampled_at >= 2:
                self.sampled_at = now
                self.snapshot = self._read_rows()
            return self.snapshot

    def _read_rows(self):
        if self.namespace:
            names = [self.namespace]
        elif time.monotonic() - self.checked >= MONITOR_RETRY:
            names, self.checked = HARDWARE_MONITORS, time.monotonic()
        else:
            return "", []
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        try:
            for namespace in names:
                try:
                    service = win32com.client.GetObject(f"winmgmts:{namespace}")
                    rows = [(s.Identifier, s.Name, s.SensorType, s.Value) for s in
                            service.ExecQuery("SELECT Identifier, Name, SensorType, Value FROM Sensor WHERE SensorType='Temperature' OR SensorType='Power' OR SensorType='Fan'")]
                except Exception:
                    if namespace == self.namespace:
                        self.namespace = None
                    continue
                if not rows:
                    self.namespace = None
                    continue
                self.namespace = namespace
                return namespace.rsplit("\\", 1)[-1], rows
            return "", []
        finally:
            pythoncom.CoUninitialize()


@lru_cache(maxsize=1)
def hardware_monitor():
    return HardwareMonitor()


def battery():
    try:
        state = psutil.sensors_battery()
    except (OSError, NotImplementedError, AttributeError):
        return {}
    if state is None or state.percent is None:
        return {}
    out = {"pc_battery": round(state.percent), "on_battery": state.power_plugged is False}
    if out["on_battery"] and isinstance(state.secsleft, int) and state.secsleft > 0:
        out["pc_battery_seconds"] = state.secsleft
    return out


class DiskActivity:
    def __init__(self):
        self.last = None

    def read(self):
        try:
            counters = psutil.disk_io_counters(perdisk=False)
        except (OSError, RuntimeError):
            return {}
        if counters is None:
            return {}
        now, last = time.monotonic(), self.last
        self.last = (now, counters.read_bytes, counters.write_bytes)
        if not last or now - last[0] < 0.2:
            return {}
        span = now - last[0]
        return {"disk_read": round(max(0, counters.read_bytes - last[1]) / span / 1e6, 1),
                "disk_write": round(max(0, counters.write_bytes - last[2]) / span / 1e6, 1)}


def amd_power(device):
    out = {}
    for key, names, scale in (("gpu_watts", ("power1_average", "power1_input"), 1e6), ("gpu_watts_max", ("power1_cap",), 1e6),
                              ("gpu_mhz", ("freq1_input",), 1e6)):
        for name in names:
            path = next(iter(glob.glob(f"{device}/hwmon/hwmon*/{name}")), None)
            if not path:
                continue
            try:
                value = int(text(path)) / scale
            except (OSError, ValueError):
                continue
            if value > 0:
                out[key] = round(value, 1) if key == "gpu_watts" else round(value)
                break
    return out


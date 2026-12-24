"""Read the documented HWiNFO Shared Memory v2 feed, without changing its settings."""
import asyncio
import ctypes
from functools import lru_cache
import json
import math
import re
import struct
import sys
import threading
import time
from ctypes import wintypes

from dashhub.api import Plugin, preset

# https://www.hwinfo.com/forum/threads/shared-memory-interface-v2.1032/
MAPPING = r"Global\HWiNFO_SENS_SM2"
MUTEX = r"Global\HWiNFO_SM2_MUTEX"
HEADER = struct.Struct("<IIIq6I")
SENSOR = struct.Struct("<II128s")
READING = struct.Struct("<III128s128s16sd")
ACTIVE = int.from_bytes(b"HWiS", "little")
LIMIT = 16 * 1024 * 1024
CPU = re.compile(r"^CPU\s*\[#(\d+)\]", re.I)
GPU = re.compile(r"^GPU\s*\[#(\d+)\]", re.I)
CPU_PACKAGE = ("cpu package", "cpu (tctl/tdie)", "cpu die (average)", "core (tctl/tdie)", "cpu (tdie)", "tdie", "core (tctl)", "cpu (tctl)", "core max", "core average")
GPU_EDGE = ("gpu temperature", "gpu core temperature", "gpu edge temperature", "gpu (edge)", "gpu temperature (edge)")
EVERY_ROW = re.compile(r"hwinfo\b(?!\.[cg]pu_temp\b|\.temperatures\.s[0-9a-f]{8}_)")


def layout(data):
    if len(data) < HEADER.size:
        return None
    signature, version, revision, polled, a, step_a, count_a, b, step_b, count_b = HEADER.unpack_from(data)
    if signature != ACTIVE or version not in (1, 2):
        return None
    start = HEADER.size + (4 if revision else 0)
    if not (start <= a <= LIMIT and start <= b <= LIMIT and
            264 <= step_a <= 4096 and 316 <= step_b <= 4096 and
            0 < count_a <= 1024 and 0 < count_b <= 8192):
        return None
    end_a, end_b = a + step_a * count_a, b + step_b * count_b
    end = max(end_a, end_b)
    if end > LIMIT or not (end_a <= b or end_b <= a):
        return None
    return polled, revision, a, step_a, count_a, b, step_b, count_b, end


def label(raw):
    raw = raw.split(b"\0", 1)[0]
    try:
        return raw.decode("utf-8").strip()
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace").strip()


def decode(data, now):
    parsed = layout(data)
    if not parsed:
        return {}
    polled, revision, a, step_a, count_a, b, step_b, count_b, end = parsed
    if len(data) < end:
        return {}
    period = struct.unpack_from("<I", data, HEADER.size)[0] if revision else 2000
    if polled <= 0 or not -5 <= now - polled <= min(180, max(10, period * 0.003)):
        return {}
    sensors = [SENSOR.unpack_from(data, a + i * step_a) for i in range(count_a)]
    temps, cpus, gpus = {}, {}, {}
    for i in range(count_b):
        kind, group, rid, original, _, unit, value = READING.unpack_from(data, b + i * step_b)
        if kind != 1 or group >= count_a or label(unit) not in ("°C", "℃", "C") or not math.isfinite(value) or not -100 <= value < 150:
            continue
        sid, instance, name = sensors[group]
        sensor, item = label(name), label(original)
        if not item:
            continue
        value = round(value, 1)
        temps[f"s{sid:08x}_{instance}_{rid:08x}"] = {"sensor": sensor, "name": item, "value": value}
        key = item.casefold()
        for pattern, candidates, preferred in ((CPU, cpus, CPU_PACKAGE), (GPU, gpus, GPU_EDGE)):
            match = pattern.match(sensor)
            if not match:
                continue
            if key in preferred:
                rank = preferred.index(key)
            elif pattern is CPU and re.fullmatch(r"(?:cpu )?core\s*#?\d+(?:\s*\(t\d+\))?", key):
                rank = len(preferred)
            else:
                continue
            candidates.setdefault(int(match[1]), []).append((rank, -value))
    if not temps:
        return {}
    out = {"temperatures": temps}
    if cpus:
        out["cpu_temp"] = max(-min(readings)[1] for readings in cpus.values())
    if gpus:
        out["gpu_temp"] = -min(gpus[min(gpus)])[1]
    return out


@lru_cache(maxsize=1)
def kernel():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    for name, result, args in (
        ("OpenFileMappingW", wintypes.HANDLE, (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)),
        ("MapViewOfFile", ctypes.c_void_p, (wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t)),
        ("UnmapViewOfFile", wintypes.BOOL, (ctypes.c_void_p,)),
        ("OpenMutexW", wintypes.HANDLE, (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)),
        ("WaitForSingleObject", wintypes.DWORD, (wintypes.HANDLE, wintypes.DWORD)),
        ("ReleaseMutex", wintypes.BOOL, (wintypes.HANDLE,)),
        ("CloseHandle", wintypes.BOOL, (wintypes.HANDLE,)),
    ):
        fn = getattr(k, name)
        fn.restype, fn.argtypes = result, args
    return k


def shared_snapshot(mapping_name=MAPPING, mutex_name=MUTEX):
    if sys.platform != "win32":
        return None
    k = kernel()
    mapping = k.OpenFileMappingW(4, False, mapping_name)  # FILE_MAP_READ; never creates a mapping.
    if not mapping:
        return None
    mutex, locked = None, False
    try:
        mutex = k.OpenMutexW(0x00100001, False, mutex_name)  # SYNCHRONIZE | MUTEX_MODIFY_STATE
        if not mutex:
            return None
        result = k.WaitForSingleObject(mutex, 25)
        locked = result in (0, 0x80)
        if result != 0:
            return None
        head = k.MapViewOfFile(mapping, 4, 0, 0, HEADER.size)
        if not head:
            return None
        try:
            parsed = layout(ctypes.string_at(head, HEADER.size))
        finally:
            k.UnmapViewOfFile(head)
        if not parsed:
            return None
        view = k.MapViewOfFile(mapping, 4, 0, 0, parsed[-1])
        if not view:
            return None
        try:
            return ctypes.string_at(view, parsed[-1])
        finally:
            k.UnmapViewOfFile(view)
    finally:
        if locked:
            k.ReleaseMutex(mutex)
        if mutex:
            k.CloseHandle(mutex)
        k.CloseHandle(mapping)


class Reader:
    def __init__(self):
        self.lock = threading.Lock()
        self.at, self.state = -math.inf, {}

    def read(self):
        with self.lock:
            now = time.monotonic()
            if now - self.at >= 2:
                self.at = now
                try:
                    data = shared_snapshot()
                    self.state = decode(data, time.time()) if data else {}
                except (OSError, AttributeError):
                    self.state = {}
            return self.state


class HWiNFO(Plugin):
    id = "hwinfo"
    name = "HWiNFO"
    description = "hwinfo.description"
    setup_help = "hwinfo.setup"
    category = "windows"
    icon = "thermometer"
    opt_in = True
    on_demand = True
    reads = ()
    interval = 3
    presets = [
        preset("hwinfo.cpu", "thermometer", "gauge", w=4, h=2, label="hwinfo.cpu",
               path="hwinfo.cpu_temp", max=100, unit="°C", keywords=["HWiNFO", "CPU", "temperature"]),
        preset("hwinfo.gpu", "thermometer", "gauge", w=4, h=2, label="hwinfo.gpu",
               path="hwinfo.gpu_temp", max=100, unit="°C", keywords=["HWiNFO", "GPU", "temperature"]),
    ]

    def __init__(self, host, folder):
        super().__init__(host, folder)
        self.reader = Reader()
        self.words, self.whole = None, True

    def sample(self):
        return self.reader.read()

    async def poll(self):
        state = await asyncio.to_thread(self.sample)
        usage = self.host.usage
        if not state or usage.whole(self.id):
            return state
        if usage.words is not self.words:
            self.words = usage.words
            self.whole = bool(EVERY_ROW.search(json.dumps(self.host.deck, ensure_ascii=False)))
        rows = state["temperatures"]
        return state if self.whole else {**state, "temperatures": {key: rows[key] for key in rows.keys() & self.words}}

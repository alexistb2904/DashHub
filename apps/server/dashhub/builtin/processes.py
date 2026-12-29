import ctypes
import os
import sys
import time

import psutil

from ..platform.focus import whole

MB = 2 ** 20
KERNEL_THREAD = 0x00200000
INFO_LENGTH_MISMATCH = 0xC0000004
PROCESS_INFORMATION = 5


class UnicodeString(ctypes.Structure):
    _fields_ = [("length", ctypes.c_uint16), ("maximum", ctypes.c_uint16), ("buffer", ctypes.c_void_p)]


# SYSTEM_PROCESS_INFORMATION up to WorkingSetSize, with fixed-width integers so it reads the same on every 64-bit build.
class ProcessEntry(ctypes.Structure):
    _fields_ = [("next", ctypes.c_uint32), ("threads", ctypes.c_uint32), ("private_working_set", ctypes.c_int64),
                ("hard_faults", ctypes.c_uint32), ("threads_peak", ctypes.c_uint32), ("cycles", ctypes.c_uint64),
                ("created", ctypes.c_int64), ("user", ctypes.c_int64), ("kernel", ctypes.c_int64),
                ("image", UnicodeString), ("priority", ctypes.c_int32), ("pid", ctypes.c_void_p), ("parent", ctypes.c_void_p),
                ("handles", ctypes.c_uint32), ("session", ctypes.c_uint32), ("key", ctypes.c_void_p),
                ("peak_virtual", ctypes.c_size_t), ("virtual", ctypes.c_size_t), ("page_faults", ctypes.c_uint32),
                ("peak_working_set", ctypes.c_size_t), ("working_set", ctypes.c_size_t)]


def parse_windows(buffer):
    base, offset, size = ctypes.addressof(buffer), 0, len(buffer)
    while offset + ctypes.sizeof(ProcessEntry) <= size:
        entry = ProcessEntry.from_buffer(buffer, offset)
        pid = entry.pid or 0
        if pid:
            start = (entry.image.buffer or 0) - base
            name = ""
            if entry.image.length and 0 <= start <= size - entry.image.length:
                name = bytes(buffer[start:start + entry.image.length]).decode("utf-16-le", errors="replace")
            yield pid, name or str(pid), (entry.user + entry.kernel) / 1e7, max(entry.private_working_set, 0)
        if not entry.next:
            break
        offset += entry.next


class WindowsTable:
    def __init__(self):
        self.query = ctypes.windll.ntdll.NtQuerySystemInformation
        self.query.restype = ctypes.c_ulong
        self.buffer = ctypes.create_string_buffer(512 * 1024)

    def __call__(self):
        needed = ctypes.c_ulong()
        for _ in range(4):
            status = self.query(PROCESS_INFORMATION, self.buffer, len(self.buffer), ctypes.byref(needed))
            if status != INFO_LENGTH_MISMATCH:
                break
            self.buffer = ctypes.create_string_buffer(max(needed.value, len(self.buffer)) + 64 * 1024)
        if status:
            raise OSError(f"NtQuerySystemInformation: {status:#x}")
        return list(parse_windows(self.buffer))


def parse_stat(data, tick, page):
    left, right = data.find(b"("), data.rfind(b")")
    fields = data[right + 2:].split()
    if left < 0 or len(fields) < 22 or int(fields[6]) & KERNEL_THREAD:
        return None
    return data[left + 1:right].decode(errors="replace"), (int(fields[11]) + int(fields[12])) / tick, int(fields[21]) * page


class LinuxTable:
    def __init__(self):
        self.tick, self.page = os.sysconf("SC_CLK_TCK"), os.sysconf("SC_PAGE_SIZE")

    def __call__(self):
        out = []
        for entry in os.scandir("/proc"):
            if not entry.name.isdigit():
                continue
            try:
                with open(f"/proc/{entry.name}/stat", "rb") as f:
                    row = parse_stat(f.read(), self.tick, self.page)
            except (OSError, ValueError, IndexError):
                continue
            if row:
                out.append((int(entry.name), *row))
        return out


def psutil_table():
    out = []
    for p in psutil.process_iter(["name", "cpu_times", "memory_info"]):
        times, memory = p.info["cpu_times"], p.info["memory_info"]
        if times is not None and memory is not None:
            out.append((p.pid, whole(p.info["name"]) or str(p.pid), times.user + times.system, memory.rss))
    return out


def native_table():
    if sys.platform == "win32":
        try:
            table = WindowsTable()
            table()
            return table
        except (OSError, AttributeError):
            return psutil_table
    if sys.platform.startswith("linux") and os.path.exists("/proc/self/stat"):
        return LinuxTable()
    return psutil_table


class Processes:
    """The busiest programs, grouped by name. CPU is a share of the whole machine, like the total in system.cpu."""

    def __init__(self, table=None):
        self.table = table or native_table()
        self.cores = psutil.cpu_count() or 1
        self.times, self.at = {}, None

    def reset(self):
        self.times, self.at = {}, None

    def read(self, count):
        rows, now = self.table(), time.monotonic()
        span = now - self.at if self.at is not None else 0
        groups, times = {}, {}
        for pid, name, cpu, memory in rows:
            times[pid] = (name, cpu)
            before = self.times.get(pid)
            used = cpu - before[1] if span and before and before[0] == name and cpu >= before[1] else 0.0
            group = groups.setdefault(name, [0.0, 0, 0])
            group[0] += used
            group[1] += memory
            group[2] += 1
        ready = bool(span)
        self.times, self.at = times, now
        scale = 100 / span / self.cores if span else 0
        every = [{"name": name, "cpu": min(round(cpu * scale, 1), 100.0), "ram_mb": round(memory / MB), "count": n}
                 for name, (cpu, memory, n) in groups.items()]
        by_cpu = sorted(every, key=lambda e: (-e["cpu"], -e["ram_mb"]))[:count]
        by_ram = sorted(every, key=lambda e: -e["ram_mb"])[:count]
        return ready, by_cpu, by_ram

"""Processor, memory and graphics load, asked straight from Windows.

The performance counters give the same numbers, but they keep 9 MB and list every program on each read.
psutil asks the cores one after the other, which holds the caller 40 ms on a busy PC.
"""
import ctypes as c
import functools
import os
import struct
import time

from .gpu_temperature import CloseAdapter, Luid, QueryAdapter, functions

U32, U64 = c.c_uint32, c.c_uint64
PERFORMANCE, PAGE_FILES, PROGRAM = 2, 18, 88
ADAPTER, SEGMENT, NODE = 0, 3, 5
RESULT, ARGUMENT = 24, 800
ADAPTER_TYPE, NODE_DATA = (15, 4), (25, 78)
RENDERS, SOFTWARE, ENGINE_3D = 1, 4, 1
LIST_EVERY = 30

kernel32, ntdll = c.WinDLL("kernel32"), c.WinDLL("ntdll")


class MemoryStatus(c.Structure):
    _fields_ = [("length", U32), ("load", U32), ("total", U64), ("available", U64), ("rest", U64 * 5)]


def memory():
    status = MemoryStatus(c.sizeof(MemoryStatus))
    if not kernel32.GlobalMemoryStatusEx(c.byref(status)):
        raise c.WinError()
    return status.total, status.available


def _system(kind):
    buffer, size = c.create_string_buffer(4096), U32()
    if ntdll.NtQuerySystemInformation(kind, buffer, len(buffer), c.byref(size)):
        raise OSError(f"NtQuerySystemInformation {kind}")
    return buffer, size.value


def page_file():
    buffer, size = _system(PAGE_FILES)
    total = used = offset = 0
    while offset < size:
        step, pages, busy = struct.unpack_from("<III", buffer, offset)
        total, used = total + pages, used + busy
        offset += step or size
    return 100 * used / total if total else 0


class Program(c.Structure):
    _fields_ = [("pid", c.c_void_p), ("length", c.c_uint16), ("room", c.c_uint16), ("path", c.c_void_p)]


@functools.lru_cache(2048)
def _file_name(path):
    return path.decode("utf-16-le", "replace").rpartition("\\")[2].lower()


def programs(pids):
    """Each program with its file name, empty when Windows does not tell. Asked again each time: the number of a program
    that closed goes to another one."""
    path, asked = c.create_string_buffer(2048), Program()
    for pid in pids:
        asked.pid, asked.length, asked.room, asked.path = pid, 0, len(path), c.addressof(path)
        known = not ntdll.NtQuerySystemInformation(PROGRAM, c.byref(asked), c.sizeof(asked), None)
        yield pid, _file_name(path[:asked.length]) if known else ""


class CpuLoad:
    """The share of time the cores were not idle since the last read. The clock stops while the PC sleeps, like the idle time."""

    def __init__(self):
        self.clock, self.cores = c.WinDLL("kernelbase").QueryUnbiasedInterruptTimePrecise, os.cpu_count()
        self.last = self._sample()

    def _sample(self):
        now = U64()
        self.clock(c.byref(now))
        return now.value, struct.unpack_from("<q", _system(PERFORMANCE)[0])[0]

    def read(self):
        (then, before), self.last = self.last, self._sample()
        now, idle = self.last
        return min(max(100 - 100 * (idle - before) / max(1, now - then) / self.cores, 0), 100)


class Listed(c.Structure):
    _fields_ = [("handle", U32), ("luid", Luid), ("sources", U32), ("precise", c.c_int32)]


class Listing(c.Structure):
    _fields_ = [("count", U32), ("adapters", c.POINTER(Listed))]


class Gpus:
    """What Task Manager shows for each card, from the graphics kernel (d3dkmthk.h)."""

    def __init__(self):
        gdi = c.WinDLL("gdi32")
        self.statistics, self.enumerate = gdi.D3DKMTQueryStatistics, gdi.D3DKMTEnumAdapters2
        _, self.query, self.close = functions()
        self.buffer, self.cards, self.listed, self.worked = c.create_string_buffer(2048), {}, float("-inf"), {}

    def _ask(self, kind, luid, which=0):
        struct.pack_into("<III", self.buffer, 0, kind, luid[1], luid[0])
        struct.pack_into("<I", self.buffer, ARGUMENT, which)
        return self.statistics(self.buffer) == 0

    def _data(self, handle, what, which=0):
        kind, size = what
        data = c.create_string_buffer(struct.pack("<I", which), size)
        failed = self.query(c.byref(QueryAdapter(handle, kind, c.addressof(data), size)))
        return bytes(size) if failed else data.raw

    def _list(self):
        """The cards that render, each with its memory segments and its 3D engines. A virtual screen is an adapter too, and repeats the card behind it."""
        found, cards = (Listed * 64)(), {}
        listing = Listing(len(found), found)
        if self.enumerate(c.byref(listing)):
            raise OSError("D3DKMTEnumAdapters2")
        for adapter in found[:listing.count]:
            luid = adapter.luid.high & 0xFFFFFFFF, adapter.luid.low
            if self._data(adapter.handle, ADAPTER_TYPE)[0] & (RENDERS | SOFTWARE) == RENDERS and self._ask(ADAPTER, luid):
                segments, nodes = struct.unpack_from("<II", self.buffer, RESULT)
                engines = [n for n in range(nodes) if self._data(adapter.handle, NODE_DATA, n)[4] == ENGINE_3D]
                cards[luid] = range(segments), engines or [0]
            self.close(c.byref(CloseAdapter(adapter.handle)))
        return cards

    def read(self):
        """For each card, the load of its 3D engines since the last read in percent and the bytes used of its own memory."""
        now, out, worked = time.perf_counter(), {}, {}
        if now - self.listed >= LIST_EVERY:
            self.cards, self.listed = self._list(), now
        for luid, (segments, engines) in self.cards.items():
            busy = used = 0
            for n in engines:
                if not self._ask(NODE, luid, n):
                    self.listed = float("-inf")
                    break
                busy += struct.unpack_from("<q", self.buffer, RESULT)[0]
            else:
                for n in segments:
                    if self._ask(SEGMENT, luid, n):
                        resident, _, _, _, shared = struct.unpack_from("<QQIII", self.buffer, RESULT + 16)
                        used += 0 if shared else resident
                worked[luid] = now, busy
                then, before = self.worked.get(luid, worked[luid])
                out[luid] = (busy - before) / 1e5 / (now - then) if now > then else 0, used
        self.worked = worked
        return out

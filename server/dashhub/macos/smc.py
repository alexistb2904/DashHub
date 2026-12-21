"""CPU and GPU temperatures and fan speeds from the System Management Controller, without root.

On Apple silicon the CPU is the average of the "Tp*", "Te*" and "Ts*" float keys
(except "Ts?P", which do not follow the load) and the GPU the average of "Tg*".
The SMC exposes these to unprivileged readers from macOS 14. Intel Macs use the
classic fixed-point "sp78" keys (TC0P/TC0D... and TG0P/TG0D...). "FNum" counts the fans and
"F<n>Ac" holds each one's speed in RPM, a float or, on older Intel Macs, "fpe2" fixed point.

Apple documents neither the keys nor the AppleSMC user client: everything here is
read-only, bounded and fails soft (None), and importing it is safe on every OS.
"""
import ctypes
import math
import platform
import struct
import sys
import threading
import time

IOKIT = "/System/Library/Frameworks/IOKit.framework/IOKit"
LIBSYSTEM = "/usr/lib/libSystem.dylib"
STRUCT_SIZE = 80  # SMCKeyData_t
HANDLE_YPC_EVENT = 2  # kSMCHandleYPCEvent
READ_KEY, READ_INDEX, READ_KEY_INFO = 5, 8, 9
MAX_KEYS = 4096  # an M4 has about 1350
INTEL_CPU = ("TC0P", "TC0D", "TC0E", "TC0F", "TC1C", "TC2C", "TC3C", "TC4C", "TCXC")
INTEL_GPU = ("TG0P", "TG0D", "TG0E", "TG0F")


def fourcc(key):
    return struct.unpack(">I", key.encode("ascii"))[0]


def key_name(code):
    return struct.pack(">I", code).decode("ascii", errors="replace")


FLT = fourcc("flt ")
SP78 = fourcc("sp78")
FPE2 = fourcc("fpe2")
UI8 = fourcc("ui8 ")
MAX_FANS = 8


def is_cpu_key(key):
    return len(key) == 4 and (key.startswith(("Tp", "Te")) or (key.startswith("Ts") and key[3] != "P"))


def is_gpu_key(key):
    return len(key) == 4 and key.startswith("Tg")


def average(values):
    """Mean of plausible die temperatures; a sensor that is off reads 0 or a few degrees."""
    valid = [v for v in values if v is not None and math.isfinite(v) and 10 < v <= 150]
    return round(sum(valid) / len(valid), 1) if valid else None


def decode(data_type, data):
    if data_type == FLT and len(data) == 4:
        return struct.unpack("<f", data)[0]
    if data_type == SP78 and len(data) == 2:
        return struct.unpack(">h", data)[0] / 256
    if data_type == FPE2 and len(data) == 2:
        return struct.unpack(">H", data)[0] / 4
    return None


def fan_speed(values):
    valid = [v for v in values if v is not None and math.isfinite(v) and 0 <= v < 20000]
    return round(max(valid)) if valid else None


def request(key=0, command=0, size=0, index=0):
    """An SMCKeyData_t: key@0, keyInfo.dataSize@28, data8@42, data32@44."""
    buf = bytearray(STRUCT_SIZE)
    struct.pack_into("<I", buf, 0, key)
    struct.pack_into("<I", buf, 28, size)
    buf[42] = command
    struct.pack_into("<I", buf, 44, index)
    return bytes(buf)


class SMC:
    def __init__(self, call):
        self.call = call
        self.cpu, self.gpu, self.fans = [], [], []

    def raw(self, key, wanted=None):
        info = self.call(request(key, READ_KEY_INFO))
        if not info or len(info) < STRUCT_SIZE or info[40]:
            return None
        size, data_type = struct.unpack_from("<II", info, 28)
        if not 0 < size <= 32 or (wanted and data_type not in wanted):
            return None
        out = self.call(request(key, READ_KEY, size))
        if not out or len(out) < STRUCT_SIZE or out[40]:
            return None
        return data_type, bytes(out[48:48 + size])

    def value(self, key):
        found = self.raw(key, (FLT, SP78, FPE2))
        return decode(*found) if found else None

    def find_fans(self):
        count = self.raw(fourcc("FNum"), (UI8,))
        total = count[1][0] if count and count[1] else 0
        self.fans = [code for code in (fourcc(f"F{i}Ac") for i in range(min(total, MAX_FANS))) if self.value(code) is not None]

    def find_keys(self, apple_silicon=True):
        self.cpu, self.gpu = [], []
        self.find_fans()
        if not apple_silicon:
            for names, target in ((INTEL_CPU, self.cpu), (INTEL_GPU, self.gpu)):
                target.extend(code for code in map(fourcc, names) if average([self.value(code)]) is not None)
            return bool(self.cpu or self.gpu or self.fans)
        count = self.raw(fourcc("#KEY"))
        total = struct.unpack(">I", count[1])[0] if count and len(count[1]) == 4 else 0
        for index in range(min(total, MAX_KEYS)):
            out = self.call(request(command=READ_INDEX, index=index))
            if not out or len(out) < STRUCT_SIZE:
                continue
            code = struct.unpack_from("<I", out, 0)[0]
            name = key_name(code)
            cpu = is_cpu_key(name)
            if not cpu and not is_gpu_key(name):
                continue
            if self.raw(code, (FLT,)) is None:
                continue
            (self.cpu if cpu else self.gpu).append(code)
        return bool(self.cpu or self.gpu or self.fans)

    def read(self):
        cpu = {k: self.value(k) for k in self.cpu}
        gpu = {k: self.value(k) for k in self.gpu}
        fans = {k: self.value(k) for k in self.fans}
        self.details = {}
        if all(v is None for group in (cpu, gpu, fans) for v in group.values()):
            raise OSError("The SMC answered no temperature or fan key")
        for group, values, normalize in (("cpu", cpu, average), ("gpu", gpu, average), ("fan", fans, fan_speed)):
            for code, value in values.items():
                if (valid := normalize([value])) is not None:
                    self.details[key_name(code)] = (group, valid)
        return average(cpu.values()), average(gpu.values()), fan_speed(fans.values())


class _IOKit:
    def __init__(self):
        iokit = ctypes.CDLL(IOKIT)
        libsystem = ctypes.CDLL(LIBSYSTEM)
        u32 = ctypes.c_uint32
        self.matching = iokit.IOServiceMatching
        self.matching.argtypes, self.matching.restype = [ctypes.c_char_p], ctypes.c_void_p
        self.service = iokit.IOServiceGetMatchingService
        self.service.argtypes, self.service.restype = [u32, ctypes.c_void_p], u32
        self.open_ = iokit.IOServiceOpen
        self.open_.argtypes, self.open_.restype = [u32, u32, u32, ctypes.POINTER(u32)], ctypes.c_int
        self.close = iokit.IOServiceClose
        self.close.argtypes, self.close.restype = [u32], ctypes.c_int
        self.release = iokit.IOObjectRelease
        self.release.argtypes, self.release.restype = [u32], ctypes.c_int
        self.struct_method = iokit.IOConnectCallStructMethod
        self.struct_method.argtypes = [u32, u32, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t)]
        self.struct_method.restype = ctypes.c_int
        self.task = ctypes.c_uint32.in_dll(libsystem, "mach_task_self_").value
        self.conn = 0

    def open(self):
        service = self.service(0, self.matching(b"AppleSMC"))  # consumes the matching dictionary
        if not service:
            return False
        try:
            conn = ctypes.c_uint32(0)
            if self.open_(service, self.task, 0, ctypes.byref(conn)) != 0 or not conn.value:
                return False
            self.conn = conn.value
            return True
        finally:
            self.release(service)

    def call(self, data):
        if not self.conn:
            return None
        inp = ctypes.create_string_buffer(data, STRUCT_SIZE)
        out = ctypes.create_string_buffer(STRUCT_SIZE)
        size = ctypes.c_size_t(STRUCT_SIZE)
        if self.struct_method(self.conn, HANDLE_YPC_EVENT, inp, STRUCT_SIZE, out, ctypes.byref(size)) != 0:
            return None
        return out.raw

    def dispose(self):
        if self.conn:
            self.close(self.conn)
        self.conn = 0


class Temperatures:
    RETRY = 60

    def __init__(self, opener=None, clock=time.monotonic):
        self.opener = opener or self._open
        self.clock = clock
        self.smc = None
        self.failed_at = None
        self.lock = threading.Lock()
        self.sampled_at, self.snapshot = float("-inf"), ({}, {})

    @staticmethod
    def _open():
        if sys.platform != "darwin":
            return None
        native = _IOKit()
        if not native.open():
            return None
        smc = SMC(native.call)
        smc.dispose = native.dispose
        if not smc.find_keys(platform.machine() == "arm64"):
            native.dispose()
            return None
        return smc

    def read(self):
        return self.sample()[0]

    def sample(self):
        with self.lock:
            now = self.clock()
            if now - self.sampled_at >= 2:
                values = self._read()
                details = getattr(self.smc, "details", {}) if values else {}
                self.sampled_at, self.snapshot = now, (values, details)
            return self.snapshot

    def _read(self):
        if self.smc is None:
            if self.failed_at is not None and self.clock() - self.failed_at < self.RETRY:
                return {}
            try:
                self.smc = self.opener()
            except (OSError, AttributeError, ValueError, ctypes.ArgumentError):
                self.smc = None
            if self.smc is None:
                self.failed_at = self.clock()
                return {}
        try:
            cpu, gpu, fan = self.smc.read()
        except (OSError, ValueError, struct.error, ctypes.ArgumentError):
            # The connection is gone (sleep, SMC reset): open it again later.
            getattr(self.smc, "dispose", lambda: None)()
            self.smc, self.failed_at = None, self.clock()
            return {}
        return {k: v for k, v in (("cpu_temp", cpu), ("gpu_temp", gpu), ("fan_rpm", fan)) if v is not None}

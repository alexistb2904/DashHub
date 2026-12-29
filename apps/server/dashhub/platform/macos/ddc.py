"""Brightness of external screens on Apple silicon over DDC/CI, through the display controller's I2C service.

Apple documents neither IOAVService nor DCPAVServiceProxy. Every call fails soft: a screen that does not answer reads None.
"""
import ctypes
import threading
import time

IOKIT = "/System/Library/Frameworks/IOKit.framework/IOKit"
COREFOUNDATION = "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
UTF8 = 0x08000100
CHIP, OFFSET, HOST = 0x37, 0x51, 0x6E
BRIGHTNESS = 0x10
TRIES = 3
REPLY_WAIT = 0.05
MAX_SERVICES = 8


def checksum(data, start=HOST ^ OFFSET):
    for byte in data:
        start ^= byte
    return start


def set_packet(code, value):
    data = [0x84, 0x03, code, (value >> 8) & 0xFF, value & 0xFF]
    return bytes(data + [checksum(data)])


def get_packet(code):
    data = [0x82, 0x01, code]
    return bytes(data + [checksum(data)])


def parse_reply(raw, code):
    """(current, maximum) from a "VCP feature reply", wherever it starts in the buffer."""
    raw = bytes(raw)
    for i in range(1, len(raw) - 7):
        if raw[i - 1] == 0x88 and raw[i] == 0x02 and raw[i + 1] == 0 and raw[i + 2] == code:
            maximum = raw[i + 4] << 8 | raw[i + 5]
            current = raw[i + 6] << 8 | raw[i + 7]
            return (current, maximum) if maximum or code != BRIGHTNESS else None
    return None


class _Native:
    def __init__(self):
        io, cf = ctypes.CDLL(IOKIT), ctypes.CDLL(COREFOUNDATION)
        vp, u32 = ctypes.c_void_p, ctypes.c_uint32
        io.IOServiceMatching.argtypes, io.IOServiceMatching.restype = [ctypes.c_char_p], vp
        io.IOServiceGetMatchingServices.argtypes = [u32, vp, ctypes.POINTER(u32)]
        io.IOServiceGetMatchingServices.restype = ctypes.c_int
        io.IOIteratorNext.argtypes, io.IOIteratorNext.restype = [u32], u32
        io.IOObjectRelease.argtypes, io.IOObjectRelease.restype = [u32], ctypes.c_int
        io.IORegistryEntryCreateCFProperty.argtypes = [u32, vp, vp, u32]
        io.IORegistryEntryCreateCFProperty.restype = vp
        io.IOAVServiceCreateWithService.argtypes, io.IOAVServiceCreateWithService.restype = [vp, u32], vp
        io.IOAVServiceReadI2C.argtypes = io.IOAVServiceWriteI2C.argtypes = [vp, u32, u32, vp, u32]
        io.IOAVServiceReadI2C.restype = io.IOAVServiceWriteI2C.restype = ctypes.c_int
        cf.CFStringCreateWithCString.argtypes, cf.CFStringCreateWithCString.restype = [vp, ctypes.c_char_p, u32], vp
        cf.CFStringGetCString.argtypes, cf.CFStringGetCString.restype = [vp, ctypes.c_char_p, ctypes.c_long, u32], ctypes.c_bool
        cf.CFGetTypeID.argtypes, cf.CFGetTypeID.restype = [vp], ctypes.c_ulong
        cf.CFStringGetTypeID.restype = ctypes.c_ulong
        cf.CFRelease.argtypes, cf.CFRelease.restype = [vp], None
        self.io, self.cf = io, cf

    def text(self, entry, key):
        name = self.cf.CFStringCreateWithCString(None, key.encode(), UTF8)
        try:
            value = self.io.IORegistryEntryCreateCFProperty(entry, name, None, 0)
        finally:
            self.cf.CFRelease(name)
        if not value:
            return ""
        try:
            if self.cf.CFGetTypeID(value) != self.cf.CFStringGetTypeID():
                return ""
            buffer = ctypes.create_string_buffer(256)
            return buffer.value.decode(errors="replace") if self.cf.CFStringGetCString(value, buffer, 256, UTF8) else ""
        finally:
            self.cf.CFRelease(value)

    def services(self):
        found, iterator = [], ctypes.c_uint32(0)
        if self.io.IOServiceGetMatchingServices(0, self.io.IOServiceMatching(b"DCPAVServiceProxy"), ctypes.byref(iterator)):
            return found
        try:
            while len(found) < MAX_SERVICES:
                entry = self.io.IOIteratorNext(iterator)
                if not entry:
                    break
                try:
                    if self.text(entry, "Location") == "External":
                        service = self.io.IOAVServiceCreateWithService(None, entry)
                        if service:
                            found.append(service)
                finally:
                    self.io.IOObjectRelease(entry)
        finally:
            self.io.IOObjectRelease(iterator)
        return found

    def write(self, service, packet):
        buffer = ctypes.create_string_buffer(packet, len(packet))
        return self.io.IOAVServiceWriteI2C(service, CHIP, OFFSET, buffer, len(packet)) == 0

    def read(self, service, size=12):
        buffer = ctypes.create_string_buffer(size)
        return buffer.raw if self.io.IOAVServiceReadI2C(service, CHIP, OFFSET, buffer, size) == 0 else None


class Screens:
    def __init__(self, native=None, sleep=time.sleep):
        self.native, self.sleep, self.lock = native, sleep, threading.Lock()
        self.found, self.tried = None, False

    def _services(self):
        if self.found is None:
            if self.native is None and not self.tried:
                self.tried = True
                try:
                    self.native = _Native()
                except (OSError, AttributeError):
                    self.native = None
            self.found = self.native.services() if self.native else []
        return self.found

    def recount(self, externals, refresh=False):
        """Looks for the screens again when macOS reports another number of external screens."""
        with self.lock:
            if self.found is not None and (refresh or len(self.found) != externals):
                for service in self.found if self.native else ():
                    self.native.cf.CFRelease(service)
                self.found = None

    def _vcp(self, service, code):
        for _ in range(TRIES):
            if self.native.write(service, get_packet(code)):
                self.sleep(REPLY_WAIT)
                reply = parse_reply(self.native.read(service) or b"", code)
                if reply:
                    return reply
            self.sleep(REPLY_WAIT)
        return None

    def _level(self, service):
        return self._vcp(service, BRIGHTNESS)

    def get_input(self):
        with self.lock:
            services = self._services()
            reply = self._vcp(services[0], 0x60) if len(services) == 1 else None
            return reply[0] if reply and reply[0] else None

    def set_input(self, value):
        with self.lock:
            services = self._services()
            if len(services) != 1 or not self._vcp(services[0], 0x60):
                return False
            return self.native.write(services[0], set_packet(0x60, value))

    def levels(self):
        """[(current percent or None, maximum)] for each external screen, in the order the system lists them."""
        with self.lock:
            out = []
            for service in self._services():
                reply = self._level(service)
                out.append((round(reply[0] * 100 / reply[1]) if reply else None, reply[1] if reply else None))
            return out

    def set(self, index, percent):
        with self.lock:
            services = self._services()
            if not 0 <= index < len(services):
                return None
            service = services[index]
            reply = self._level(service)
            if not reply:
                return None
            target = round(max(0, min(100, percent)) * reply[1] / 100)
            if not self.native.write(service, set_packet(BRIGHTNESS, target)):
                return None
            self.sleep(REPLY_WAIT)
            check = self._level(service)
            return round(check[0] * 100 / check[1]) if check else round(target * 100 / reply[1])


screens = Screens()

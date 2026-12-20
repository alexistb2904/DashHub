"""In-process CoreAudio volume, mute and default-device control through ctypes.

Polling AppleScript (`osascript`) every few seconds registers a new client with
WindowServer each time; repeated for days, this leaks WindowServer Mach ports
until the user session ends. Reading the default devices here costs a few
property reads and starts no process.

Only public CoreAudio/CoreFoundation symbols are used. Importing this module is
safe on every OS: the frameworks are loaded on first use, only on macOS, and any
failure (missing symbol, device without the property, OSStatus error) returns
None/False so the caller can fall back to AppleScript.
"""
import ctypes
import math
import struct
import subprocess
import sys
import threading
import time

COREAUDIO = "/System/Library/Frameworks/CoreAudio.framework/CoreAudio"
COREFOUNDATION = "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
UTF8 = 0x08000100  # kCFStringEncodingUTF8


def fourcc(code):
    return struct.unpack(">I", code.encode("ascii"))[0]


SYSTEM = 1  # kAudioObjectSystemObject
MAIN = 0  # kAudioObjectPropertyElementMain (formerly ...Master)
GLOBAL = fourcc("glob")
OUTPUT = fourcc("outp")
INPUT = fourcc("inpt")
DEVICES = fourcc("dev#")  # kAudioHardwarePropertyDevices
DEFAULT_OUTPUT = fourcc("dOut")  # kAudioHardwarePropertyDefaultOutputDevice
DEFAULT_INPUT = fourcc("dIn ")  # kAudioHardwarePropertyDefaultInputDevice
UID = fourcc("uid ")  # kAudioDevicePropertyDeviceUID
NAME = fourcc("lnam")  # kAudioObjectPropertyName
STREAMS = fourcc("stm#")  # kAudioDevicePropertyStreams
HIDDEN = fourcc("hidn")  # kAudioDevicePropertyIsHidden
ALIVE = fourcc("livn")  # kAudioDevicePropertyDeviceIsAlive
VOLUME = fourcc("volm")  # kAudioDevicePropertyVolumeScalar
MUTE = fourcc("mute")  # kAudioDevicePropertyMute
# kAudioHardwareServiceDeviceProperty_VirtualMainVolume ('vmvc'): the level the
# menu bar, System Settings and AppleScript's "output volume" show and move.
VIRTUAL_MAIN = fourcc("vmvc")
RUNNING_SOMEWHERE = fourcc("gone")  # kAudioDevicePropertyDeviceIsRunningSomewhere
PROCESSES = fourcc("prs#")  # kAudioHardwarePropertyProcessObjectList, macOS 14 and later
PROCESS_PID = fourcc("ppid")
RECORDING = fourcc("piri")  # kAudioProcessPropertyIsRunningInput
PLAYING = fourcc("piro")  # kAudioProcessPropertyIsRunningOutput


class Address(ctypes.Structure):
    _fields_ = [("selector", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("element", ctypes.c_uint32)]


class HAL:
    def __init__(self):
        ca = ctypes.CDLL(COREAUDIO)
        cf = ctypes.CDLL(COREFOUNDATION)
        addr = ctypes.POINTER(Address)
        u32 = ctypes.c_uint32
        self.get = ca.AudioObjectGetPropertyData
        self.get.argtypes = [u32, addr, u32, ctypes.c_void_p, ctypes.POINTER(u32), ctypes.c_void_p]
        self.get.restype = ctypes.c_int32
        self.set = ca.AudioObjectSetPropertyData
        self.set.argtypes = [u32, addr, u32, ctypes.c_void_p, u32, ctypes.c_void_p]
        self.set.restype = ctypes.c_int32
        self.size_of = ca.AudioObjectGetPropertyDataSize
        self.size_of.argtypes = [u32, addr, u32, ctypes.c_void_p, ctypes.POINTER(u32)]
        self.size_of.restype = ctypes.c_int32
        self.has_property = ca.AudioObjectHasProperty
        self.has_property.argtypes = [u32, addr]
        self.has_property.restype = ctypes.c_ubyte
        self.is_settable = ca.AudioObjectIsPropertySettable
        self.is_settable.argtypes = [u32, addr, ctypes.POINTER(ctypes.c_ubyte)]
        self.is_settable.restype = ctypes.c_int32
        self.cf_length = cf.CFStringGetLength
        self.cf_length.argtypes = [ctypes.c_void_p]
        self.cf_length.restype = ctypes.c_long
        self.cf_max = cf.CFStringGetMaximumSizeForEncoding
        self.cf_max.argtypes = [ctypes.c_long, ctypes.c_uint32]
        self.cf_max.restype = ctypes.c_long
        self.cf_cstring = cf.CFStringGetCString
        self.cf_cstring.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
        self.cf_cstring.restype = ctypes.c_ubyte
        self.cf_release = cf.CFRelease
        self.cf_release.argtypes = [ctypes.c_void_p]
        self.cf_release.restype = None

    def has(self, obj, selector, scope=GLOBAL, element=MAIN):
        try:
            return bool(self.has_property(obj, ctypes.byref(Address(selector, scope, element))))
        except (ctypes.ArgumentError, OSError):
            return False

    def settable(self, obj, selector, scope=GLOBAL, element=MAIN):
        flag = ctypes.c_ubyte(0)
        try:
            address = Address(selector, scope, element)
            return self.is_settable(obj, ctypes.byref(address), ctypes.byref(flag)) == 0 and bool(flag.value)
        except (ctypes.ArgumentError, OSError):
            return False

    def _read(self, obj, selector, scope, element, value):
        size = ctypes.c_uint32(ctypes.sizeof(value))
        try:
            address = Address(selector, scope, element)
            # No HasProperty check: 'vmvc' is served by the HAL but not always announced by it.
            return self.get(obj, ctypes.byref(address), 0, None, ctypes.byref(size), ctypes.byref(value)) == 0 \
                and size.value == ctypes.sizeof(value)
        except (ctypes.ArgumentError, OSError):
            return False

    def u32(self, obj, selector, scope=GLOBAL, element=MAIN):
        value = ctypes.c_uint32(0)
        return value.value if self._read(obj, selector, scope, element, value) else None

    def f32(self, obj, selector, scope=GLOBAL, element=MAIN):
        value = ctypes.c_float(0)
        return float(value.value) if self._read(obj, selector, scope, element, value) else None

    def size(self, obj, selector, scope=GLOBAL, element=MAIN):
        size = ctypes.c_uint32(0)
        try:
            address = Address(selector, scope, element)
            return size.value if self.size_of(obj, ctypes.byref(address), 0, None, ctypes.byref(size)) == 0 else None
        except (ctypes.ArgumentError, OSError):
            return None

    def u32_list(self, obj, selector, scope=GLOBAL, element=MAIN):
        size = self.size(obj, selector, scope, element)
        if not size or size % 4 or size > 4 * 4096:
            return []
        values = (ctypes.c_uint32 * (size // 4))()
        actual = ctypes.c_uint32(size)
        try:
            if self.get(obj, ctypes.byref(Address(selector, scope, element)), 0, None, ctypes.byref(actual), values) != 0:
                return []
        except (ctypes.ArgumentError, OSError):
            return []
        return list(values[:actual.value // 4])

    def string(self, obj, selector, scope=GLOBAL, element=MAIN):
        ref = ctypes.c_void_p(None)
        if not self._read(obj, selector, scope, element, ref) or not ref.value:
            return None
        try:
            limit = self.cf_max(self.cf_length(ref), UTF8) + 1
            if not 0 < limit <= 1 << 16:
                return None
            buffer = ctypes.create_string_buffer(limit)
            if not self.cf_cstring(ref, buffer, limit, UTF8):
                return None
            return buffer.value.decode("utf-8", errors="replace")
        except (ctypes.ArgumentError, OSError):
            return None
        finally:
            self.cf_release(ref)

    def _write(self, obj, selector, scope, element, value):
        try:
            return self.set(obj, ctypes.byref(Address(selector, scope, element)), 0, None,
                            ctypes.sizeof(value), ctypes.byref(value)) == 0
        except (ctypes.ArgumentError, OSError):
            return False

    def set_u32(self, obj, selector, scope, element, value):
        return self._write(obj, selector, scope, element, ctypes.c_uint32(int(value)))

    def set_f32(self, obj, selector, scope, element, value):
        return self._write(obj, selector, scope, element, ctypes.c_float(float(value)))


_hal = None
_hal_failed = False
_hal_lock = threading.Lock()


def hal():
    global _hal, _hal_failed
    if sys.platform != "darwin":
        return None
    with _hal_lock:
        if _hal is None and not _hal_failed:
            try:
                _hal = HAL()
            except (OSError, AttributeError):
                _hal_failed = True
        return _hal


def _scope(is_input):
    return INPUT if is_input else OUTPUT


def _valid(value):
    return value is not None and math.isfinite(value) and 0 <= value <= 1


def default_device(is_input=False, h=None):
    h = h or hal()
    if h is None:
        return None
    device = h.u32(SYSTEM, DEFAULT_INPUT if is_input else DEFAULT_OUTPUT)
    return device or None


def volume(device, is_input=False, h=None):
    """Scalar 0..1: the virtual main volume, else the main element, else the channel average."""
    h = h or hal()
    if h is None or not device:
        return None
    scope = _scope(is_input)
    for selector in (VIRTUAL_MAIN, VOLUME):
        value = h.f32(device, selector, scope, MAIN)
        if _valid(value):
            return round(value, 4)
    channels = [v for v in (h.f32(device, VOLUME, scope, 1), h.f32(device, VOLUME, scope, 2)) if _valid(v)]
    return round(sum(channels) / len(channels), 4) if channels else None


def scale_channels(current, target):
    if not current:
        return []
    average = sum(current) / len(current)
    if average <= 0:
        return [target] * len(current)
    levels = [min(1.0, max(0.0, c * target / average)) for c in current]
    for _ in levels:
        missing = target * len(levels) - sum(levels)
        open_ = [i for i, level in enumerate(levels) if level < 1]
        if missing <= 1e-6 or not open_:
            break
        for i in open_:
            levels[i] = min(1.0, levels[i] + missing / len(open_))
    return levels


def set_volume(device, value, is_input=False, h=None):
    h = h or hal()
    if h is None or not device:
        return False
    value = min(1.0, max(0.0, float(value)))
    scope = _scope(is_input)
    # Write the virtual main volume without asking first: the HAL serves it but may not call it settable.
    if h.set_f32(device, VIRTUAL_MAIN, scope, MAIN, value):
        return True
    if h.settable(device, VOLUME, scope, MAIN) and h.set_f32(device, VOLUME, scope, MAIN, value):
        return True
    current = {element: h.f32(device, VOLUME, scope, element) for element in (1, 2)}
    current = {element: level for element, level in current.items() if _valid(level)}
    if not current or not all(h.settable(device, VOLUME, scope, element) for element in current):
        return False
    targets = scale_channels(list(current.values()), value)
    return all([h.set_f32(device, VOLUME, scope, element, level) for element, level in zip(current, targets)])


def mute(device, is_input=False, h=None):
    """True/False; False when the device has no mute at all; None when it has one that cannot be read."""
    h = h or hal()
    if h is None or not device:
        return None
    scope = _scope(is_input)
    if not h.has(device, MUTE, scope, MAIN):
        return False
    value = h.u32(device, MUTE, scope, MAIN)
    return None if value is None else bool(value)


def can_mute(device, is_input=False, h=None):
    h = h or hal()
    return bool(h and device and h.settable(device, MUTE, _scope(is_input), MAIN))


def can_set_volume(device, is_input=False, h=None):
    h = h or hal()
    if h is None or not device:
        return False
    scope = _scope(is_input)
    return any(h.settable(device, selector, scope, element)
               for selector, element in ((VIRTUAL_MAIN, MAIN), (VOLUME, MAIN), (VOLUME, 1)))


def set_mute(device, muted, is_input=False, h=None):
    h = h or hal()
    if h is None or not device or not h.settable(device, MUTE, _scope(is_input), MAIN):
        return False
    return h.set_u32(device, MUTE, _scope(is_input), MAIN, 1 if muted else 0)


def devices(h=None):
    """Visible, alive devices: [{"id", "uid", "name", "output", "input"}]. UIDs persist across reboots; ids do not."""
    h = h or hal()
    if h is None:
        return []
    out = []
    for device in h.u32_list(SYSTEM, DEVICES):
        if h.u32(device, HIDDEN) or h.u32(device, ALIVE) == 0:
            continue
        uid = h.string(device, UID)
        if not uid:
            continue
        outputs, inputs = (h.size(device, STREAMS, scope) or 0 for scope in (OUTPUT, INPUT))
        if not outputs and not inputs:
            continue
        out.append({"id": device, "uid": uid, "name": h.string(device, NAME) or uid,
                    "output": outputs > 0, "input": inputs > 0})
    return out


def process_pids(selector=RECORDING, h=None):
    """The processes recording (RECORDING) or playing (PLAYING) audio now, None where the system cannot say."""
    h = h or hal()
    if h is None:
        return None
    objects = h.u32_list(SYSTEM, PROCESSES)
    if not objects and not h.has(SYSTEM, PROCESSES):
        return None
    return [pid for pid in (h.u32(obj, PROCESS_PID) for obj in objects if h.u32(obj, selector)) if pid]


INPUT_PREFIX = "in:"


def device_value(uid, is_input):
    """The value an audio_device action stores: the UID for an output, "in:" + UID for an input.

    A USB headset is often one CoreAudio device with both directions, so the UID alone cannot say which default to set.
    """
    return INPUT_PREFIX + uid if is_input else uid


def default_values(h=None):
    h = h or hal()
    if h is None:
        return set()
    defaults = ((default_device(False, h), False), (default_device(True, h), True))
    found = set()
    for device in devices(h):
        for device_id, is_input in defaults:
            if device_id and device["id"] == device_id and device["input" if is_input else "output"]:
                found.add(device_value(device["uid"], is_input))
    return found


def set_default(value, h=None):
    h = h or hal()
    if h is None or not value:
        return None
    is_input = value.startswith(INPUT_PREFIX)
    uid = value[len(INPUT_PREFIX):] if is_input else value
    kind = "input" if is_input else "output"
    device = next((d for d in devices(h) if d["uid"] == uid and d[kind]), None)
    if device is None:
        return None
    selector = DEFAULT_INPUT if is_input else DEFAULT_OUTPUT
    return kind if h.set_u32(SYSTEM, selector, GLOBAL, MAIN, device["id"]) else None


SLOW_READ = 10
SLOW_READ_CAP = 300


class SlowReading:
    """AppleScript fallback for what CoreAudio cannot read, at most every SLOW_READ seconds.

    Each osascript launch registers a client with WindowServer and leaks Mach ports when repeated
    every few seconds for days. Readings that do not give what is needed
    wait 10 s, 20 s, 40 s... up to SLOW_READ_CAP; choosing another device starts over at once.
    """

    def __init__(self, read, clock=time.monotonic):
        self.read, self.clock = read, clock
        self.key, self.value, self.at, self.failures = None, None, None, 0

    def max_age(self):
        if not self.failures:
            return SLOW_READ
        return min(SLOW_READ * 2 ** min(self.failures - 1, 16), SLOW_READ_CAP)

    def invalidate(self):
        self.at = None

    def get(self, key, need_output=True, need_input=True, force=False):
        now = self.clock()
        if key != self.key:
            self.key, self.value, self.at, self.failures = key, None, None, 0
        if not force and self.at is not None and now - self.at < self.max_age():
            return self.value
        try:
            value = self.read()
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            value = None
        complete = value is not None and (not need_output or (value[0] is not None and value[1] is not None)) \
            and (not need_input or value[2] is not None)
        self.failures = 0 if complete else self.failures + 1
        self.value, self.at = value, now
        return value


def read_state(slow, force=False, h=None):
    """(output level 0..1, output muted, input gain 0..1); None where unknown.

    CoreAudio first. The SlowReading (AppleScript) only fills what CoreAudio could not read,
    for example a display's own HDMI volume.
    """
    h = h or hal()
    out_dev, in_dev = default_device(False, h), default_device(True, h)
    level = volume(out_dev, False, h) if out_dev else None
    muted = mute(out_dev, False, h) if level is not None else None
    mic = volume(in_dev, True, h) if in_dev else None
    # With CoreAudio but no default device (a Mac without microphone), AppleScript has nothing more to say.
    need_output = (level is None or muted is None) and (out_dev is not None or h is None)
    need_input = mic is None and (in_dev is not None or h is None)
    if need_output or need_input:
        found = slow.get((out_dev, in_dev), need_output, need_input, force)
        if found:
            if need_output and found[0] is not None and found[1] is not None:
                level, muted = found[0], found[1]
            if need_input and found[2] is not None:
                mic = found[2]
    return level, muted, mic

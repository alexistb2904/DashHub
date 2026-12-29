"""Which apps use the microphone and whether a camera is on, without asking for either permission."""
import ctypes
import os
import struct
import threading

import psutil

from ..focus import whole

COREMEDIAIO = "/System/Library/Frameworks/CoreMediaIO.framework/CoreMediaIO"
LIBSYSTEM = "/usr/lib/libSystem.B.dylib"
SYSTEM = 1
GLOBAL, MAIN = struct.unpack(">I", b"glob")[0], 0
DEVICES = struct.unpack(">I", b"dev#")[0]
RUNNING_SOMEWHERE = struct.unpack(">I", b"gone")[0]
MAX_DEVICES = 64


class Address(ctypes.Structure):
    _fields_ = [("selector", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("element", ctypes.c_uint32)]


_lock = threading.Lock()
_cmio = None
_responsible = None


def _media_io():
    global _cmio
    if _cmio is None:
        lib = ctypes.CDLL(COREMEDIAIO)
        u32, addr = ctypes.c_uint32, ctypes.POINTER(Address)
        lib.CMIOObjectGetPropertyDataSize.argtypes = [u32, addr, u32, ctypes.c_void_p, ctypes.POINTER(u32)]
        lib.CMIOObjectGetPropertyDataSize.restype = ctypes.c_int32
        lib.CMIOObjectGetPropertyData.argtypes = [u32, addr, u32, ctypes.c_void_p, u32, ctypes.POINTER(u32), ctypes.c_void_p]
        lib.CMIOObjectGetPropertyData.restype = ctypes.c_int32
        _cmio = lib
    return _cmio


def camera_devices(lib):
    address, size = Address(DEVICES, GLOBAL, MAIN), ctypes.c_uint32(0)
    if lib.CMIOObjectGetPropertyDataSize(SYSTEM, ctypes.byref(address), 0, None, ctypes.byref(size)):
        return None
    count = min(size.value // 4, MAX_DEVICES)
    found, used = (ctypes.c_uint32 * max(count, 1))(), ctypes.c_uint32(0)
    if count and lib.CMIOObjectGetPropertyData(SYSTEM, ctypes.byref(address), 0, None, count * 4, ctypes.byref(used), found):
        return None
    return list(found[:min(count, used.value // 4)])


def camera_on(lib=None):
    """True when any camera streams to some app, False when none does, None when the system cannot say."""
    with _lock:
        try:
            lib = lib or _media_io()
            devices = camera_devices(lib)
            if devices is None:
                return None
            address, value, used = Address(RUNNING_SOMEWHERE, GLOBAL, MAIN), ctypes.c_uint32(0), ctypes.c_uint32(0)
            for device in devices:
                value.value = 0
                if not lib.CMIOObjectGetPropertyData(device, ctypes.byref(address), 0, None, 4, ctypes.byref(used), ctypes.byref(value)) and value.value:
                    return True
            return False
        except (OSError, AttributeError, ctypes.ArgumentError):
            return None


def responsible(pid):
    """The app a helper process works for, such as the browser behind its audio or GPU helper."""
    global _responsible
    if _responsible is None:
        try:
            fn = ctypes.CDLL(LIBSYSTEM).responsibility_get_pid_responsible_for_pid
            fn.argtypes, fn.restype = [ctypes.c_int32], ctypes.c_int32
            _responsible = fn
        except (OSError, AttributeError):
            _responsible = False
    found = _responsible(pid) if _responsible else -1
    return found if found > 0 else pid


def app_name(pid):
    from AppKit import NSRunningApplication
    import objc

    owner = responsible(pid)
    with objc.autorelease_pool():
        app = NSRunningApplication.runningApplicationWithProcessIdentifier_(owner)
        name = str(app.localizedName() or "") if app is not None else ""
    if name:
        return name
    try:
        return whole(psutil.Process(owner).name())
    except psutil.Error:
        return ""


def app_names(pids, own=None):
    own = own or os.getpid()
    return sorted({name for name in (app_name(pid) for pid in pids if pid != own) if name})

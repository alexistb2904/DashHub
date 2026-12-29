"""Resolve logical shortcut keys with the public Text Input Source/Unicode layout API.

No keyboard monitoring, input-source switching, or private frameworks.
"""
import ctypes as C
from functools import lru_cache


@lru_cache(maxsize=1)
def _apis():
    carbon = C.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
    cf = C.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    carbon.TISCopyCurrentKeyboardLayoutInputSource.restype = C.c_void_p
    carbon.TISGetInputSourceProperty.argtypes = [C.c_void_p, C.c_void_p]
    carbon.TISGetInputSourceProperty.restype = C.c_void_p
    carbon.LMGetKbdType.restype = C.c_uint8
    carbon.UCKeyTranslate.argtypes = [C.c_void_p, C.c_uint16, C.c_uint16, C.c_uint32, C.c_uint32,
                                      C.c_uint32, C.POINTER(C.c_uint32), C.c_uint32,
                                      C.POINTER(C.c_uint32), C.POINTER(C.c_uint16)]
    carbon.UCKeyTranslate.restype = C.c_int32
    cf.CFDataGetBytePtr.argtypes = [C.c_void_p]
    cf.CFDataGetBytePtr.restype = C.c_void_p
    cf.CFStringGetCString.argtypes = [C.c_void_p, C.c_void_p, C.c_long, C.c_uint32]
    cf.CFStringGetCString.restype = C.c_bool
    cf.CFRelease.argtypes = [C.c_void_p]
    cf.CFRelease.restype = None
    return carbon, cf


def _source_id(source):
    carbon, cf = _apis()
    prop = C.c_void_p.in_dll(carbon, "kTISPropertyInputSourceID")
    value = carbon.TISGetInputSourceProperty(source, prop)
    buf = C.create_string_buffer(256)
    return buf.value if value and cf.CFStringGetCString(value, buf, len(buf), 0x08000100) else None


class ActiveMapping:
    def __init__(self):
        self.identity = None
        self.table = {}

    def current(self):
        carbon, cf = _apis()
        source = carbon.TISCopyCurrentKeyboardLayoutInputSource()
        if not source:
            return self.table
        try:
            identifier = _source_id(source)
            identity = (identifier, carbon.LMGetKbdType())
            if identifier is None or identity != self.identity:
                self.table = _mapping(source, identity[1])
                self.identity = identity
            return self.table
        finally:
            cf.CFRelease(source)


def mapping():
    """Return characters mapped by the current layout, with required Shift/Option.

    Prefer unmodified characters; digits on AZERTY may require Shift.
    """
    return ActiveMapping().current()


def _mapping(source, keyboard_type):
    carbon, cf = _apis()
    prop = C.c_void_p.in_dll(carbon, "kTISPropertyUnicodeKeyLayoutData")
    data = carbon.TISGetInputSourceProperty(source, prop)
    if not data:
        return {}
    layout = cf.CFDataGetBytePtr(data)
    if not layout:
        return {}
    found = {}
    # Carbon modifier state is the high byte of the classic modifier mask.
    for modifiers, names in ((0, ()), (2, ("shift",)), (8, ("option",)), (10, ("shift", "option"))):
        for code in range(128):
            dead, length = C.c_uint32(), C.c_uint32()
            chars = (C.c_uint16 * 8)()
            status = carbon.UCKeyTranslate(layout, code, 0, modifiers, keyboard_type,
                                           1, C.byref(dead), len(chars), C.byref(length), chars)
            if status or length.value != 1 or dead.value:
                continue
            char = chr(chars[0]).lower()
            if len(char) == 1 and char.isprintable():
                found.setdefault(char, (code, names))
    return found

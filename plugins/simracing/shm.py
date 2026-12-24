"""Reads another program's shared memory on Windows. It only opens what exists and never creates or writes a mapping."""
import ctypes
from contextlib import contextmanager
from ctypes import wintypes
from functools import lru_cache

FILE_MAP_READ = 4


class Region(ctypes.Structure):
    _fields_ = [("base", ctypes.c_void_p), ("allocation", ctypes.c_void_p), ("allocation_protect", wintypes.DWORD),
                ("partition", wintypes.WORD), ("size", ctypes.c_size_t), ("state", wintypes.DWORD), ("protect", wintypes.DWORD), ("type", wintypes.DWORD)]


@lru_cache(maxsize=1)
def kernel():
    k = ctypes.WinDLL("kernel32")
    for name, result, args in (
        ("OpenFileMappingW", wintypes.HANDLE, (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)),
        ("MapViewOfFile", ctypes.c_void_p, (wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t)),
        ("UnmapViewOfFile", wintypes.BOOL, (ctypes.c_void_p,)),
        ("VirtualQuery", ctypes.c_size_t, (ctypes.c_void_p, ctypes.POINTER(Region), ctypes.c_size_t)),
        ("CloseHandle", wintypes.BOOL, (wintypes.HANDLE,)),
    ):
        fn = getattr(k, name)
        fn.restype, fn.argtypes = result, args
    return k


@contextmanager
def view(name):
    """`read(offset, size)` in the mapping, or None when no program made it. A read outside the mapping gives None."""
    k = kernel()
    handle = k.OpenFileMappingW(FILE_MAP_READ, False, name)
    address = k.MapViewOfFile(handle, FILE_MAP_READ, 0, 0, 0) if handle else None
    region = Region()
    try:
        if not address or not k.VirtualQuery(address, ctypes.byref(region), ctypes.sizeof(region)):
            yield None
        else:
            yield lambda at, size: ctypes.string_at(address + at, size) if 0 <= at and 0 < size <= region.size - at else None
    finally:
        if address:
            k.UnmapViewOfFile(address)
        if handle:
            k.CloseHandle(handle)

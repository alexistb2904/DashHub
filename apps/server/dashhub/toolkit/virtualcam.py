import ctypes
import io
import struct
import sys

# The queue OBS and Streamlabs share with their virtual camera on Windows:
# https://github.com/obsproject/obs-studio/blob/master/plugins/win-dshow/shared-memory-queue.c
QUEUE = "OBSVirtualCamVideo"
READY = 2
HEADER = struct.Struct("<9I")
FRAME_HEADER = 32
LARGEST = 8192
MAP_READ = 4
Y, C = 255 / 219, 255 / 224
R_V, G_U, G_V, B_U = 1.5748 * C, -0.1873 * C, -0.4681 * C, 1.8556 * C
BT709 = (Y, 0, R_V, -16 * Y - 128 * R_V, Y, G_U, G_V, -16 * Y - 128 * (G_U + G_V), Y, B_U, 0, -16 * Y - 128 * B_U)

if sys.platform == "win32":
    from ctypes import wintypes

    class Region(ctypes.Structure):
        _fields_ = [("base", ctypes.c_void_p), ("allocation", ctypes.c_void_p), ("allocation_protect", wintypes.DWORD),
                    ("partition", wintypes.WORD), ("size", ctypes.c_size_t), ("state", wintypes.DWORD), ("protect", wintypes.DWORD),
                    ("type", wintypes.DWORD)]

    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenFileMappingW.restype = wintypes.HANDLE
    kernel.OpenFileMappingW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.MapViewOfFile.restype = ctypes.c_void_p
    kernel.MapViewOfFile.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t]
    kernel.VirtualQuery.restype = ctypes.c_size_t
    kernel.VirtualQuery.argtypes = [ctypes.c_void_p, ctypes.POINTER(Region), ctypes.c_size_t]
    kernel.UnmapViewOfFile.argtypes = [ctypes.c_void_p]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]


# Opened and closed for each picture: the camera refuses to start again while someone still holds its queue.
def frame():
    handle = kernel.OpenFileMappingW(MAP_READ, False, QUEUE)
    if not handle:
        return None
    view = kernel.MapViewOfFile(handle, MAP_READ, 0, 0, 0)
    try:
        region = Region()
        if not view or not kernel.VirtualQuery(view, ctypes.byref(region), ctypes.sizeof(region)) or region.size < HEADER.size:
            return None
        _, last, state, *offsets, _, wide, high = HEADER.unpack(ctypes.string_at(view, HEADER.size))
        start, size = offsets[last % 3] + FRAME_HEADER, wide * high * 3 // 2
        if state != READY or not 2 <= wide <= LARGEST or not 2 <= high <= LARGEST or wide % 2 or high % 2 or start + size > region.size:
            return None
        return wide, high, ctypes.string_at(view + start, size)
    finally:
        if view:
            kernel.UnmapViewOfFile(view)
        kernel.CloseHandle(handle)


def picture(width):
    from PIL import Image

    seen = frame()
    if seen is None:
        raise RuntimeError("the virtual camera sends no picture")
    wide, high, data = seen
    width = min(width, wide)
    size = width, max(1, round(width * high / wide))
    light = Image.frombuffer("L", (wide, high), data, "raw", "L", 0, 1).resize(size, Image.Resampling.BOX)
    colours = Image.frombuffer("LA", (wide // 2, high // 2), memoryview(data)[wide * high:], "raw", "LA", 0, 1).split()
    planes = [light, *(c.resize(size, Image.Resampling.NEAREST) for c in colours)]
    out = io.BytesIO()
    Image.merge("RGB", planes).convert("RGB", BT709).save(out, "JPEG", quality=60)
    return out.getvalue()

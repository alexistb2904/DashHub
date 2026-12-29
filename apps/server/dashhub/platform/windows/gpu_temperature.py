"""Read a WDDM adapter's main temperature without starting another program."""
import ctypes as c
from functools import lru_cache

U32 = c.c_uint32
I32 = c.c_int32


class Luid(c.Structure):
    _fields_ = [("low", U32), ("high", I32)]


class OpenAdapter(c.Structure):
    _fields_ = [("luid", Luid), ("handle", U32)]


class CloseAdapter(c.Structure):
    _fields_ = [("handle", U32)]


class QueryAdapter(c.Structure):
    _fields_ = [("handle", U32), ("kind", I32), ("data", c.c_void_p), ("size", U32)]


class AdapterPerf(c.Structure):
    # d3dkmthk.h aligns the 64-bit fields to eight bytes.
    _fields_ = [
        ("physical_index", U32), ("_pad", U32),
        ("memory_frequency", c.c_uint64), ("max_memory_frequency", c.c_uint64),
        ("max_memory_frequency_oc", c.c_uint64), ("memory_bandwidth", c.c_uint64),
        ("pcie_bandwidth", c.c_uint64), ("fan_rpm", U32), ("power", U32),
        ("temperature", U32), ("power_override", c.c_ubyte),
    ]


@lru_cache(maxsize=1)
def functions():
    try:
        gdi = c.WinDLL("gdi32.dll")
        return tuple(_bind(gdi, name, request) for name, request in (
            ("D3DKMTOpenAdapterFromLuid", OpenAdapter),
            ("D3DKMTQueryAdapterInfo", QueryAdapter),
            ("D3DKMTCloseAdapter", CloseAdapter),
        ))
    except (AttributeError, OSError):
        return ()


def _bind(lib, name, request):
    fn = getattr(lib, name)
    fn.argtypes, fn.restype = (c.POINTER(request),), I32
    return fn


def read_adapter(open_adapter, query_adapter, close_adapter, luid):
    high, low = luid
    adapter = OpenAdapter(Luid(low, c.c_int32(high).value))
    if open_adapter(c.byref(adapter)) != 0:
        return None
    try:
        perf = AdapterPerf()
        # KMTQAITYPE_ADAPTERPERFDATA, from d3dkmthk.h. Temperature is in tenths of °C.
        query = QueryAdapter(adapter.handle, 62, c.addressof(perf), c.sizeof(perf))
        if query_adapter(c.byref(query)) == 0 and 0 < perf.temperature < 1500:
            return perf.temperature / 10
        return None
    finally:
        close_adapter(c.byref(CloseAdapter(adapter.handle)))


def read(luids):
    api = functions()
    return {luid: temp for luid in luids if (temp := read_adapter(*api, luid)) is not None} if api else {}

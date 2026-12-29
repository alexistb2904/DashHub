"""Optional read-only telemetry from AIDA64's documented shared memory exporter."""
import ctypes as c
from ctypes import wintypes
from functools import lru_cache
import re
import sys

MAPPING = "AIDA64_SensorValues"
FILE_MAP_READ = 4
SIZES = (262144, 131072, 65536, 32768, 16384, 12288, 10240, 8192, 4096)
IDENTIFIER = re.compile(r"[A-Z][A-Z0-9_-]{0,63}", re.ASCII)


def parse_aida(data):
    if not data or len(data) > SIZES[0]:
        return []
    raw, sep, _ = data.partition(b"\0")
    if not sep or b"<!" in raw or b"<?" in raw:
        return []
    from xml.etree import ElementTree

    try:
        nodes = ElementTree.fromstring("<readings>" + raw.decode("utf-8", "replace") + "</readings>")
    except ElementTree.ParseError:
        return []
    sensors = []
    for node in nodes:
        unit = {"temp": "°C", "fan": "rpm"}.get(node.tag)
        if not unit:
            continue
        ident = (node.findtext("id") or "").strip().upper()
        name = (node.findtext("label") or "").strip()
        if not IDENTIFIER.fullmatch(ident) or not name:
            continue
        try:
            value = float(node.findtext("value", "").strip())
        except ValueError:
            continue
        sensors.append((ident, name[:180], value, unit))
    return sensors


@lru_cache(maxsize=1)
def _kernel():
    k = c.WinDLL("kernel32", use_last_error=True)
    for name, result, args in (
        ("OpenFileMappingW", wintypes.HANDLE, (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)),
        ("MapViewOfFile", c.c_void_p, (wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, c.c_size_t)),
        ("UnmapViewOfFile", wintypes.BOOL, (c.c_void_p,)),
        ("CloseHandle", wintypes.BOOL, (wintypes.HANDLE,)),
    ):
        fn = getattr(k, name)
        fn.restype, fn.argtypes = result, args
    return k


def aida_snapshot(name=MAPPING):
    if sys.platform != "win32":
        return None
    k = _kernel()
    handle = k.OpenFileMappingW(FILE_MAP_READ, False, name)
    if not handle:
        return None
    try:
        for size in SIZES:
            view = k.MapViewOfFile(handle, FILE_MAP_READ, 0, 0, size)
            if not view:
                continue
            try:
                data = c.string_at(view, size)
                # Compare the live prefix again: the writer may have been updating the XML.
                end = data.find(b"\0")
                if end >= 0 and c.string_at(view, end + 1) == data[:end + 1]:
                    return data[:end + 1]
                return None
            finally:
                k.UnmapViewOfFile(view)
    finally:
        k.CloseHandle(handle)


def cpu_temperature():
    try:
        rows = parse_aida(aida_snapshot())
    except OSError:
        return None
    temps = {ident: value for ident, _, value, unit in rows if unit == "°C" and 0 < value < 150}
    packages = [value for ident, value in temps.items() if re.fullmatch(r"TCPU\d*PKG", ident)]
    return max(packages, default=temps.get("TCPU"))

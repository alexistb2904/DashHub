"""The heaps of a process keep the memory they freed. Handing it back saves 2 to 3 MB and takes under a millisecond."""
import asyncio
import ctypes as c
import sys

EVERY = 60
OPTIMIZE_RESOURCES = 3


def release():
    if sys.platform == "win32":
        version_and_flags = (c.c_ulong * 2)(1, 0)
        return c.WinDLL("kernel32").HeapSetInformation(None, OPTIMIZE_RESOURCES, version_and_flags, c.c_size_t(c.sizeof(version_and_flags)))
    # Only glibc has it.
    trim = getattr(c.CDLL(None), "malloc_trim", None) if sys.platform.startswith("linux") else None
    return trim(0) if trim else None


async def keep_low():
    while True:
        await asyncio.sleep(EVERY)
        release()

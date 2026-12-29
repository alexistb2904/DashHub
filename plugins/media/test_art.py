"""The cover of the player: one that never comes does not hold its request, and on Windows the desktop widgets leave it readable.

Run: python plugins/media/test_art.py
"""
import asyncio
import subprocess
import sys
from pathlib import Path

from aiohttp import web

HERE = Path(__file__).resolve().parent
SERVER = HERE.parents[1] / "apps" / "server"
sys.path[:0] = [str(SERVER), str(HERE.parent)]

from media import plugin as media  # noqa: E402


class Stuck:
    async def art(self, prefer):
        await asyncio.Event().wait()


async def main():
    media.ART_TIMEOUT = 0.05
    player = media.Media.__new__(media.Media)
    player._backend, player.config = Stuck(), {}
    try:
        await asyncio.wait_for(player.art(None), 5)
        raise AssertionError("a cover that never comes has no answer")
    except web.HTTPNotFound:
        pass


asyncio.run(main())

if sys.platform == "win32":
    # In a process of its own: only the first import of comtypes chooses for the thread. 1 is APTTYPE_MTA.
    code = """
import ctypes
from dashhub.platform.windows import desktop
kind, more = ctypes.c_int(-1), ctypes.c_int()
ctypes.oledll.ole32.CoGetApartmentType(ctypes.byref(kind), ctypes.byref(more))
assert kind.value == 1, f"the main thread waits for a message loop: {kind.value}"
"""
    subprocess.run([sys.executable, "-c", code], cwd=SERVER, check=True, timeout=60)
print("cover: ok")

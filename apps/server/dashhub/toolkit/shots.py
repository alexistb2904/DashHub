import asyncio
import time
import zlib

from aiohttp import web

from ..api import field

KEPT = 0.4
FAILED = (RuntimeError, ConnectionError, asyncio.TimeoutError)
FIELDS = [
    field("every", "shared.studio_refresh", kind="select", default="live", help="shared.studio_refresh_help",
          choices=[["live", "shared.studio_real_time"], ["0.5", "shared.studio_half_a_second"], ["1", "shared.studio_one_second"],
                   ["2", "shared.studio_two_seconds"], ["5", "shared.studio_five_seconds"]]),
    field("fps", "shared.studio_rate", kind="select", default="30", when="every=live", choices=["10", "15", "30", "60"]),
    field("resolution", "shared.studio_size", kind="select", default="auto", help="shared.studio_size_help",
          choices=[["auto", "shared.studio_size_auto"], ["854", "480p"], ["1280", "720p"], ["1920", "1080p"]]),
]


def between(text, low, high, default):
    try:
        return max(low, min(high, int(text)))
    except (TypeError, ValueError):
        return default


class Shots:
    def __init__(self, grab):
        self.grab = grab
        self.taken = {}

    async def answer(self, req, name=""):
        key = name, between(req.query.get("w"), 160, 1920, 480)
        # Half the gap between two pictures: several screens share one, and none sees the same twice.
        fresh = between(req.query.get("every"), 16, KEPT * 2000, KEPT * 2000) / 2000
        now = time.monotonic()
        self.taken = {k: shot for k, shot in self.taken.items() if now - shot[0] <= KEPT}
        began, picture = self.taken.get(key, (0, None))
        if picture is None or now - began > fresh:
            picture = asyncio.ensure_future(self.grab(*key))
            self.taken[key] = now, picture
        try:
            body, kind = await asyncio.shield(picture)
        except FAILED:
            self.taken.pop(key, None)
            raise web.HTTPNotFound() from None
        tag = f"{zlib.crc32(body):x}"
        headers = {"Cache-Control": "no-store", "X-Shot": tag}
        if req.query.get("seen") == tag:
            return web.Response(status=204, headers=headers)
        return web.Response(body=body, content_type=kind, headers=headers)

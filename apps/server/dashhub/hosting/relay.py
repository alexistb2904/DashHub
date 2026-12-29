"""Extensions a linked PC runs, shown on the server's screens: their data routes answered as plain data, and the
server's own copy of their files. A PC never sends code, only JSON and a few kinds of images."""

import asyncio
import base64
import json
import mimetypes
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import web

from ..extensions import market
from ..core.paths import USER_PLUGINS, bundled

MAX_BYTES = 1_500_000
IMAGES = {"image/png", "image/jpeg", "image/webp", "image/gif"}


def asset_folder(pid, version):
    if not isinstance(pid, str) or not market.SLUG.fullmatch(pid):
        return None
    if bundled(pid).is_dir():
        return bundled(pid)
    folder = USER_PLUGINS / pid
    return folder if version and folder.is_dir() and market.installed_tag(folder) == version else None


def _image(ctype, body):
    if ctype not in IMAGES:
        return {"status": 415}
    if len(body) > MAX_BYTES:
        return {"status": 413}
    return {"status": 200, "type": ctype, "b64": base64.b64encode(body).decode()}


async def call_route(host, app, url, role, commands):
    path = urlsplit(url).path
    parts = path.split("/")
    plugin = host.plugins.get(parts[2]) if path.startswith("/p/") and len(parts) == 4 and ".." not in url else None
    if plugin is None or plugin.id.startswith("pc-") or not host.enabled(plugin):
        return {"status": 404}
    handler = next((h for method, name, h in plugin.routes() if method == "GET" and name == parts[3]), None)
    if handler is None:
        return {"status": 404}
    from aiohttp.test_utils import make_mocked_request

    req = make_mocked_request("GET", url, app=app, match_info={"pid": parts[2], "name": parts[3]})
    req["role"] = req["see"] = role
    req["commands"] = commands
    try:
        response = await handler(req)
    except web.HTTPException as e:
        return {"status": e.status}
    except Exception:
        return {"status": 502}
    status = getattr(response, "status", 502)
    if status != 200:
        return {"status": status}
    if isinstance(response, web.FileResponse):
        file = Path(response._path)
        ctype = (response.headers.get("Content-Type") or mimetypes.guess_type(file.name)[0] or "").split(";")[0].strip()
        try:
            if ctype not in IMAGES or file.stat().st_size > MAX_BYTES:
                return {"status": 415 if ctype not in IMAGES else 413}
            return _image(ctype, await asyncio.to_thread(file.read_bytes))
        except OSError:
            return {"status": 404}
    body = getattr(response, "body", None) if isinstance(response, web.Response) else None
    if not isinstance(body, (bytes, bytearray)):
        return {"status": 415}
    if response.content_type == "application/json":
        try:
            return {"status": 200, "type": "application/json", "data": json.loads(body)}
        except (TypeError, ValueError):
            return {"status": 502}
    return _image(response.content_type, bytes(body))

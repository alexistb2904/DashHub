import asyncio
import copy
import json
import math
import re
import shutil
import tempfile
import time
from pathlib import Path
from urllib.parse import quote

import aiohttp
from aiohttp import web
from yarl import URL

from ..extensions import market
from ..core.paths import USER_PLUGINS, bundled
from .base import _host

routes = web.RouteTableDef()


@routes.get("/api/admin/market")
async def market_list(req):
    try:
        found = await _market_get(req.app, URL(f"{market.MARKET}/api/v1/extensions"), 300)
        found = found.get("extensions")
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, AttributeError):
        return web.json_response({"extensions": [], "offline": True}, headers={"Cache-Control": "no-store"})
    host = _host(req)
    plugins = host.plugins.keys() | host.extension_errors.keys()
    items = [{**e, "installed": e.get("slug") in plugins} for e in found if isinstance(e, dict)] if isinstance(found, list) else []
    return web.json_response({"extensions": items}, headers={"Cache-Control": "no-store"})


# Themes and widgets shared on the market: each page of the list is kept 5 minutes, unless the owner asks for a fresh one.
@routes.get("/api/admin/shares")
async def share_list(req):
    kind = req.query.get("kind")
    if kind not in ("theme", "widget"):
        raise web.HTTPBadRequest()
    query = {"kind": kind, "sort": "popular" if req.query.get("sort") == "popular" else "new"}
    if q := req.query.get("q", "").strip()[:80]:
        query["q"] = q
    if re.fullmatch("[1-9][0-9]{0,5}", page := req.query.get("page", "")):
        query["page"] = page
    url = URL(f"{market.MARKET}/api/v1/shares")
    if "fresh" in req.query:
        cache = req.app.setdefault("market_cache", {})
        for key in [k for k in cache if k.startswith(str(url))]:
            del cache[key]
    try:
        answer = await _market_get(req.app, url.with_query(query), 300)
        found, after = answer.get("items"), answer.get("next")
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, AttributeError):
        return web.json_response({"items": [], "offline": True}, headers={"Cache-Control": "no-store"})
    items = [i for i in found if isinstance(i, dict) and isinstance(i.get("slug"), str)] if isinstance(found, list) else []
    return web.json_response({"items": items, "next": after if type(after) is int else None}, headers={"Cache-Control": "no-store"})


@routes.get("/api/admin/shares/{slug}")
async def share_get(req):
    slug = req.match_info["slug"]
    if not market.SHARE_SLUG.fullmatch(slug):
        raise web.HTTPNotFound()
    # The details give the data and its revision together. The download is still asked so the market counts it, except for a preview.
    try:
        info = await _market_get(req.app, URL(f"{market.MARKET}/api/v1/shares/{slug}"), 300)
        if "preview" not in req.query:
            await _market_get(req.app, URL(f"{market.MARKET}/api/v1/shares/{slug}/download"), 300)
    except aiohttp.ClientResponseError as e:
        raise (web.HTTPNotFound() if e.status == 404 else web.HTTPBadGateway()) from None
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
        raise web.HTTPBadGateway() from None
    data = info.get("data") if isinstance(info, dict) else None
    if not isinstance(data, dict):
        raise web.HTTPBadGateway()
    revision = info.get("revision")
    known = {"X-Share-Revision": str(revision)} if type(revision) is int and revision > 0 else {}
    return web.json_response(data, headers={"Cache-Control": "no-store", **known})


@routes.get("/api/admin/market/{slug}")
async def market_info(req):
    slug = req.match_info["slug"]
    if not market.SLUG.match(slug):
        raise web.HTTPNotFound()
    version = market.app_version(req.app["updates"].snapshot())
    url = URL(f"{market.MARKET}/api/v1/extensions/{slug}").with_query({"dashhub": version} if version else {})
    try:
        info = await _market_get(req.app, url, 60)
    except aiohttp.ClientResponseError as e:
        raise (web.HTTPNotFound() if e.status == 404 else web.HTTPBadGateway()) from None
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
        raise web.HTTPBadGateway() from None
    if not isinstance(info, dict):
        raise web.HTTPBadGateway()
    info = copy.deepcopy(info)
    builtin = bundled(slug).exists()
    plugins = _host(req).plugins
    for dep in info.get("dependencies") or []:
        if dep.get("kind") == "extension":
            dep["installed"] = isinstance(dep.get("slug"), str) and dep["slug"] in plugins
    installed_tag = (await asyncio.to_thread(market.installed_tags)).get(slug)
    return web.json_response({**info, "app_version": version, "builtin": builtin,
                              "installed": slug in plugins or slug in _host(req).extension_errors,
                              "installed_tag": installed_tag}, headers={"Cache-Control": "no-store"})


async def _market_get(app, url, ttl):
    cache, now = app.setdefault("market_cache", {}), time.monotonic()
    hit = cache.get(str(url))
    if hit and now - hit[0] < ttl:
        return hit[1]
    async with app["host"].http.get(url) as res:
        res.raise_for_status()
        data = await res.json()
    if len(cache) > 200:
        cache.clear()
    cache[str(url)] = (now, data)
    return data


async def _check_extension_updates(app, only=None):
    host = app["host"]
    have = await asyncio.to_thread(market.installed_tags)
    asked = {only: have[only]} if only in have else {} if only else have
    # The widgets and themes from the market's shares ride along on the full check: still one request.
    shares = {} if only else dict(list(market.share_origins(host.deck).items())[:100])
    if asked or shares:
        version = market.app_version(app["updates"].snapshot())
        query = {**({"have": ",".join(f"{slug}@{tag}" for slug, tag in asked.items())} if asked else {}),
                 **({"shares": ",".join(f"{slug}@{rev}" for slug, rev in shares.items())} if shares else {}),
                 **({"dashhub": version} if version else {})}
        async with host.http.get(URL(f"{market.MARKET}/api/v1/updates").with_query(query)) as res:
            res.raise_for_status()
            answer = await res.json()
        found, changed = answer.get("updates"), answer.get("shares") or []
        if not isinstance(found, list) or not isinstance(changed, list):
            raise ValueError("updates")
        fresh = [u for u in found if isinstance(u, dict) and u.get("slug") in asked
                 and isinstance(u.get("to"), dict) and isinstance(u["to"].get("tag"), str)]
        kept = [u for u in host.state.get("extension_updates") or [] if u["slug"] in have and u["slug"] not in asked]
        host.set_state("extension_updates", kept + fresh)
        if not only:
            newer = [u for u in changed if isinstance(u, dict) and u.get("slug") in shares and u.get("kind") in ("theme", "widget")
                     and type(u.get("to")) is int]
            host.set_state("share_updates", market.share_updates(host.deck, newer))
    elif not only:
        host.set_state("share_updates", [])
    return [u for u in host.state.get("extension_updates") or [] if not only or u["slug"] == only]


async def _extension_updates(app):
    await asyncio.sleep(10)
    while True:
        try:
            await _check_extension_updates(app)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, AttributeError):
            pass
        await asyncio.sleep(15 * 60)


@routes.post("/api/admin/market/updates")
async def market_updates(req):
    try:
        body = await req.json() if req.can_read_body else {}
    except ValueError:
        raise web.HTTPBadRequest() from None
    only = body.get("slug") if isinstance(body, dict) else None
    if only is not None and not (isinstance(only, str) and market.SLUG.match(only)):
        raise web.HTTPBadRequest()
    checked, now = req.app.setdefault("updates_checked", {}), time.monotonic()
    if now - checked.get(only, -math.inf) < 30 or now - checked.get(None, -math.inf) < 30:
        return web.json_response({"updates": [u for u in _host(req).state.get("extension_updates") or [] if not only or u["slug"] == only]})
    checked[only] = now
    try:
        found = await _check_extension_updates(req.app, only)
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError, AttributeError):
        checked.pop(only, None)
        return web.json_response({"error": "check_failed"}, status=502)
    return web.json_response({"updates": found})


async def _download(url, anywhere=False):
    allowed = {URL(market.MARKET).host} | market.HOSTS
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=120)) as http:
        for _ in range(6):
            if url.scheme != "https" or not (anywhere or url.host in allowed):
                raise market.Refused("bad_source")
            async with http.get(url, allow_redirects=False) as res:
                if res.status in (301, 302, 303, 307, 308):
                    url = url.join(URL(res.headers.get("Location", "")))
                    allowed = market.HOSTS
                    continue
                if res.status == 403 and not anywhere:
                    raise market.Refused("blocked")
                if res.status != 200 or not (anywhere or url.host in market.HOSTS):
                    raise market.Refused("download_failed")
                data = bytearray()
                async for chunk in res.content.iter_chunked(65536):
                    data += chunk
                    if len(data) > market.MAX_ZIP:
                        raise market.Refused("too_big")
                return bytes(data)
    raise market.Refused("download_failed")


async def _install(req, files, slug, tag=None):
    host = _host(req)
    async with req.app.setdefault("extension_files_lock", asyncio.Lock()):
        if slug in host.plugins and host.plugins[slug].folder != USER_PLUGINS / slug:
            raise market.Refused("builtin")
        fresh = not (USER_PLUGINS / slug).exists()

        async def write():
            await asyncio.to_thread(market.install, files, slug, tag=tag)
            # On a server, an extension a linked PC shares is installed for its widget code only: the PC keeps running it.
            if fresh and host.hub and slug in host.hub.offers():
                host.off_on_start(slug)
            elif fresh:
                host.enable_on_start(slug)

        try:
            loaded = await host.swap_extension(slug, write)
        except OSError as e:
            print(f"Extension {slug} could not be saved: {e}", flush=True)
            raise market.Refused("install_failed") from e
        print(f"Extension {slug} {'installed and loaded' if loaded else 'saved; waiting for restart'}", flush=True)
        return loaded


@routes.delete("/api/admin/plugin/{pid}")
async def remove_extension(req):
    host = _host(req)
    async with req.app.setdefault("extension_files_lock", asyncio.Lock()):
        try:
            slug = market.check_slug(req.match_info["pid"])
            folder = USER_PLUGINS / slug
            plugin = host.plugins.get(slug)
            if plugin and plugin.folder != folder:
                raise market.Refused("builtin")
            if not folder.is_dir() or folder.resolve() != USER_PLUGINS.resolve() / slug:
                raise web.HTTPNotFound()
            with tempfile.TemporaryDirectory(prefix=f".{slug}-removed-", dir=USER_PLUGINS) as temp:
                retired = folder.rename(Path(temp) / slug)
                await host.remove_extension(slug)
                await asyncio.to_thread(shutil.rmtree, retired)
        except market.Refused as e:
            raise web.HTTPForbidden() from e
        except OSError as e:
            print(f"Extension removal failed: {e}", flush=True)
            raise web.HTTPInternalServerError() from e
        print(f"Extension {slug} removed", flush=True)
    return web.json_response({"ok": True})


@routes.post("/api/admin/market/install")
async def market_install(req):
    try:
        body = await req.json()
        slug, tag = market.check_slug(body.get("slug")), body.get("tag")
        if not isinstance(tag, str) or not market.TAG.match(tag):
            raise market.Refused("bad_release")
        url = URL(f"{market.MARKET}/api/v1/extensions/{slug}/download/{quote(tag, safe='')}", encoded=True)
        files = market.unpack(await _download(url), slug)
        loaded = await _install(req, files, slug, tag=tag)
        host = _host(req)
        host.set_state("extension_updates", [u for u in host.state.get("extension_updates") or [] if u["slug"] != slug])
    except market.Refused as e:
        return web.json_response({"error": str(e)}, status=400)
    except (ValueError, AttributeError):
        raise web.HTTPBadRequest() from None
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
        return web.json_response({"error": "download_failed"}, status=502)
    return web.json_response({"ok": True, "restart": not loaded})


@routes.post("/api/admin/market/manual")
async def market_manual(req):
    try:
        if req.content_type == "application/json":
            url = URL((await req.json()).get("url", "").strip())
            data = await _download(url, anywhere=True)
        else:
            data = bytearray()
            async for chunk in req.content.iter_chunked(65536):
                data += chunk
                if len(data) > market.MAX_ZIP:
                    raise market.Refused("too_big")
            data = bytes(data)
        files = market.unpack(data)
        manifest = json.loads(files["dashhub.json"])
        loaded = await _install(req, files, manifest["id"])
    except market.Refused as e:
        return web.json_response({"error": str(e)}, status=400)
    except (ValueError, AttributeError, TypeError):
        raise web.HTTPBadRequest() from None
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
        return web.json_response({"error": "download_failed"}, status=502)
    return web.json_response({"ok": True, "restart": not loaded, "name": manifest["id"]})

import asyncio
import ipaddress
import re
import sys
import threading
import time

import aiohttp
import psutil
from aiohttp import web

from ..android import SCREEN_PREFIX
from .. import i18n, whatsnew
from ..cast import SHOW, CastKeeper, cast_url
from ..market import app_version
from ..updates import ACTIONS
from ..paths import KEYBOARDS, LOG, local_ip, port_free, raw_settings, save_settings
from .base import LOCAL, ROLES, RESTART, VIRTUAL, access, device_address, _host, _announce
from .device_names import known_names

routes = web.RouteTableDef()


def _ipv4(value):
    try:
        return isinstance(ipaddress.ip_address(value), ipaddress.IPv4Address)
    except ValueError:
        return False


SIDES = ("left", "right", "top", "bottom")


def _rail(screen):
    size = screen.get("size")
    return {**({"side": screen["side"]} if screen.get("side") in SIDES else {}),
            **({"size": size} if type(size) is int and 40 <= size <= 120 else {})}


def _clients(value, errors):
    out = {}
    for client in value if isinstance(value, list) else [None]:
        ip = str(client.get("ip", "")).strip().lower() if isinstance(client, dict) else ""
        can = client.get("can") if isinstance(client, dict) else None
        if not device_address(ip) or can not in ROLES[1:]:
            errors.append(i18n.t("core.invalid_device_address_ip", ip=ip or "?"))
            continue
        show = client.get("show")
        out[ip] = {"ip": ip, "can": can, "name": str(client.get("name") or "")[:80],
                   "show": show if isinstance(show, str) and SHOW.fullmatch(show) else "",
                   "commands": client.get("commands") is not False, **_rail(client)}
    if len(out) > 64:
        errors.append(i18n.t("core.too_many_devices"))
    return list(out.values())


def _casts(value, errors):
    out = {}
    for cast in value if isinstance(value, list) else [None]:
        ip = str(cast.get("ip", "")).strip().lower() if isinstance(cast, dict) else ""
        if not device_address(ip):
            errors.append(i18n.t("core.invalid_cast_device_address"))
            continue
        show = cast.get("show")
        out[ip] = {"ip": ip, "name": str(cast.get("name") or "")[:80],
                   "show": show if isinstance(show, str) and SHOW.fullmatch(show) else "", "patient": cast.get("patient") is True,
                   "commands": cast.get("commands") is not False, **_rail(cast)}
    if len(out) > 16:
        errors.append(i18n.t("core.too_many_devices"))
    return list(out.values())


def _keepers(app):
    settings, page = app["settings"], app["shown"].get
    return {cast["ip"]: CastKeeper(cast["ip"], cast_url(settings["hub_url"], cast["show"]), cast["show"], cast.get("patient", False), page)
            for cast in settings["casts"]}


def _retire(keeper):
    keeper.uncast()
    keeper.stop()


def _sync_casts(app):
    """Keep a screen's keeper while its page stays the same, recast the screens whose page changed, take the page off removed screens."""
    old, app["casts"] = app["casts"], _keepers(app)
    for ip, keeper in app["casts"].items():
        previous = old.pop(ip, None)
        if previous and previous.hub_url == keeper.hub_url:
            previous.patient = keeper.patient
            app["casts"][ip] = previous
            continue
        if previous:
            previous.stop()
        keeper.start(force=previous is not None)
    for keeper in old.values():
        threading.Thread(target=_retire, args=(keeper,), daemon=True, name="uncast").start()


def _interfaces():
    out = []
    for name, addrs in psutil.net_if_addrs().items():
        for a in addrs:
            if a.family.name == "AF_INET" and not a.address.startswith(("127.", "169.254.")) and not VIRTUAL.search(name):
                out.append({"name": name, "ip": a.address})
    return out


def _settings_view(app):
    running = app["settings"]
    return {"settings": raw_settings(), "running": {"port": running["port"], "pc_ip": running["pc_ip"], "hub_ip": running["hub_ip"]},
            "language": i18n.current(), "languages": i18n.LANGUAGES, "system_language": i18n.system_language(),
            "managed": app["managed"], "log": str(LOG)}


@routes.get("/api/admin/updates")
async def get_updates(req):
    return web.json_response(req.app["updates"].snapshot(), headers={"Cache-Control": "no-store"})


@routes.post("/api/admin/updates")
async def post_updates(req):
    try:
        body = await req.json()
    except ValueError:
        raise web.HTTPBadRequest() from None
    if not isinstance(body, dict) or body.get("action") not in ACTIONS:
        raise web.HTTPBadRequest()
    if body["action"] == "automatic" and type(body.get("value")) is not bool:
        raise web.HTTPBadRequest()
    if not req.app["updates"].request(body["action"], body.get("value")):
        raise web.HTTPConflict()
    return web.json_response(req.app["updates"].snapshot(), headers={"Cache-Control": "no-store"})


def _version(app):
    return app_version(app["updates"].snapshot())


@routes.get("/api/admin/whatsnew")
async def whats_new(req):
    version, settings = _version(req.app), raw_settings()
    if not version or not settings["onboarded"] or settings["seen_version"] == version:
        return web.json_response({"show": False})
    try:
        sections = await whatsnew.release(version)
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
        sections = []
    repo = f"https://github.com/{whatsnew.REPO}"
    return web.json_response({"show": True, "version": version, "sections": sections, "repo": repo, "url": f"{repo}/releases/tag/v{version}"})


@routes.post("/api/admin/whatsnew")
async def whats_new_seen(req):
    save_settings({"seen_version": _version(req.app)})
    return web.json_response({"ok": True})


@routes.post("/api/admin/feedback")
async def send_feedback(req):
    try:
        body = await req.json()
    except ValueError:
        raise web.HTTPBadRequest() from None
    text = body["text"].strip() if isinstance(body, dict) and isinstance(body.get("text"), str) else ""
    if not text or len(text) > whatsnew.MAX_FEEDBACK:
        raise web.HTTPBadRequest()
    web_engine = body.get("web")
    payload = {"text": text, "version": _version(req.app), "os": sys.platform, "lang": i18n.current(), **whatsnew.system()}
    if isinstance(web_engine, str) and web_engine:
        payload["web"] = web_engine[:120]
    try:
        status = await whatsnew.send_feedback(payload)
    except (aiohttp.ClientError, asyncio.TimeoutError):
        status = 0
    if status == 429:
        raise web.HTTPTooManyRequests(text=i18n.t("core.feedback_too_many"))
    if status != 200:
        raise web.HTTPBadGateway(text=i18n.t("core.feedback_not_sent"))
    return web.json_response({"ok": True})


@routes.get("/api/admin/settings")
async def get_settings(req):
    return web.json_response(_settings_view(req.app))


def _recent_logs():
    with LOG.open("rb") as stream:
        start = max(0, stream.seek(0, 2) - 128 * 1024)
        stream.seek(start)
        data = stream.read(128 * 1024)
    if start and b"\n" in data:
        data = data.partition(b"\n")[2]
    return data.decode("utf-8", errors="replace")


@routes.get("/api/admin/logs")
async def get_logs(req):
    try:
        content = await asyncio.to_thread(_recent_logs)
    except FileNotFoundError:
        content = ""
    return web.json_response({"content": content}, headers={"Cache-Control": "no-store"})


@routes.put("/api/admin/settings")
async def put_settings(req):
    body = await req.json()
    app, running = req.app, req.app["settings"]
    patch, errors = {}, []
    if "casts" in body:
        patch["casts"] = _casts(body["casts"], errors)
    elif "hub_ip" in body:
        # The setup wizard picks one screen: it goes first, the others stay.
        ip = str(body["hub_ip"] or "").strip().lower()
        if ip and not device_address(ip):
            errors.append(i18n.t("core.invalid_cast_device_address"))
        first = next((c for c in running["casts"] if c["ip"] == ip), {"ip": ip, "name": "", "show": ""})
        patch["casts"] = [first, *(c for c in running["casts"] if c["ip"] != ip)] if ip else []
    if "casts" in patch:
        patch["hub_ip"] = patch["casts"][0]["ip"] if patch["casts"] else ""
    if "pc_ip" in body:
        if body["pc_ip"] not in ("", "auto") and not _ipv4(body["pc_ip"]):
            errors.append(i18n.t("core.invalid_pc_address"))
        patch["pc_ip"] = body["pc_ip"] or "auto"
    if "port" in body:
        port = int(body["port"]) if str(body["port"]).isdigit() else 0
        if not 1024 <= port <= 65535:
            errors.append(i18n.t("core.the_port_must_be_a_number"))
        elif port != running["port"] and not port_free(port):
            errors.append(i18n.t("core.port_port_is_already_used_by", port=port))
        patch["port"] = port
    if "language" in body:
        if body["language"] not in ("auto", *i18n.LANGUAGES):
            errors.append(i18n.t("core.unknown_language"))
        patch["language"] = body["language"]
    if "keyboard" in body:
        if body["keyboard"] not in KEYBOARDS:
            errors.append(i18n.t("core.unknown_keyboard_layout"))
        patch["keyboard"] = body["keyboard"]
    if "editor_accent" in body:
        if body["editor_accent"] != "system" and not re.fullmatch(r"#[0-9a-fA-F]{6}", str(body["editor_accent"])):
            errors.append(i18n.t("core.invalid_color"))
        patch["editor_accent"] = body["editor_accent"]
    for key in ("onboarded", "autostart"):
        if key in body:
            patch[key] = bool(body[key])
    # A new install has nothing to be told about: only a later version shows what changed.
    if patch.get("onboarded") and not raw_settings()["onboarded"]:
        patch["seen_version"] = _version(req.app)
    if "clients" in body:
        patch["clients"] = _clients(body["clients"], errors)
    if "api_limits" in body:
        from ..builtin.feeds import LIMITS, limits

        patch["api_limits"] = {k: v for k, v in limits(body["api_limits"]).items() if v != LIMITS[k][0]}
    if "others" in body:
        if body["others"] not in ROLES:
            errors.append(i18n.t("core.unknown_access_level"))
        patch["others"] = body["others"]
    if errors:
        return web.json_response({"errors": errors}, status=400)
    saved = save_settings(patch)
    host = _host(req)
    if "language" in patch:
        i18n.set_language(saved["language"])
    if "language" in patch or "keyboard" in patch:
        host.publish("manifest", {})
    running["clients"], running["others"], running["api_limits"] = saved["clients"], saved["others"], saved["api_limits"]
    app["names_changed"].set()
    if "casts" in patch and patch["casts"] != running["casts"]:
        running["hub_ip"], running["casts"] = saved["hub_ip"], saved["casts"]
        _sync_casts(app)
    if "casts" in patch or "clients" in patch or "others" in patch:
        host.publish("state", dict(host.state))
        # The screen's rights and pages changed: it reloads its manifest, so a view-only screen can control at once.
        host.publish("deck", host.deck)
        host.publish("manifest", {})
    _announce(app, "settings")
    resolved_pc = saved["pc_ip"] if saved["pc_ip"] != "auto" else await asyncio.to_thread(local_ip, saved["hub_ip"] or "192.168.0.1")
    restart = saved["port"] != running["port"] or resolved_pc != running["pc_ip"]
    return web.json_response({**_settings_view(app), "restart": restart})


@routes.get("/api/admin/access")
async def access_route(req):
    app = req.app
    settings, now = app["settings"], time.time()
    refused = [ip for ip, at in reversed(app["refused"].items()) if now - at < 900 and access(settings, ip) == "none"]
    service = app.get("companion")
    wifi = service.wifi_devices() if service else {}
    clients = {c["ip"]: c for c in settings["clients"] if isinstance(c, dict) and c.get("ip")}
    for ip, uid in wifi.items():
        if ip not in clients:
            clients[ip] = {"ip": ip, "companionId": uid, **service.screen(uid)}
    casts = [c["ip"] for c in settings["casts"]]
    connected = sorted(ip for ip in set(app["viewers"]) | wifi.keys() if ip not in LOCAL and not ip.startswith(SCREEN_PREFIX))
    names = known_names(app, dict.fromkeys([*clients, *casts, *refused, *connected]), wifi)
    return web.json_response({"refused": refused, "connected": connected, "clients": list(clients.values()),
                              "casts": casts, "names": names}, headers={"Cache-Control": "no-store"})


@routes.post("/api/admin/restart")
async def restart_route(req):
    req.app["exit"] = RESTART
    asyncio.get_running_loop().call_later(0.3, req.app["stop"].set)
    return web.json_response({"ok": True, "port": raw_settings()["port"]})

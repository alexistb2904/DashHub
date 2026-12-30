import asyncio
import contextlib
import ipaddress
import os
import sys
import threading
import time

import aiohttp
from aiohttp import web

from ..mobile.android import SCREEN_PREFIX
from ..displays import devices, display_failover
from ..core import feedback, i18n, whatsnew
from ..displays.cast import SHOW, CastKeeper, cast_url, find
from ..dashboard.deck import BARS, SAVERS, SIDES
from ..extensions.market import app_version
from ..core.updates import ACTIONS
from ..core.paths import KEYBOARDS, LOG, hub_url, locate, offered, port_free, raw_settings, save_settings, up_addresses
from .base import LOCAL, ROLES, RESTART, VIRTUAL, access, shared_address, device_address, claim_of, settle_claim, json_object, _host, _announce
from .device_names import known_names

routes = web.RouteTableDef()


def _ipv4(value):
    try:
        return isinstance(ipaddress.ip_address(value), ipaddress.IPv4Address)
    except ValueError:
        return False


def _rail(screen):
    size = screen.get("size")
    return {**({"side": screen["side"]} if screen.get("side") in SIDES else {}),
            **({"size": size} if type(size) is int and 40 <= size <= 120 else {}),
            **({"bar": screen["bar"]} if screen.get("bar") in BARS else {}),
            **({"saver": screen["saver"]} if screen.get("saver") in SAVERS else {}),
            **({"hide_profiles": True} if screen.get("hide_profiles") is True else {})}


def _backup(screen, errors):
    peer = display_failover.origin(screen.get("display_failover", ""))
    if peer is None:
        errors.append(i18n.t("core.invalid_display_failover"))
    return {"display_failover": peer} if peer else {}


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
                   "commands": client.get("commands") is not False, **_rail(client), **_backup(client, errors)}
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
                   "commands": cast.get("commands") is not False, **_rail(cast), **_backup(cast, errors)}
    if len(out) > 16:
        errors.append(i18n.t("core.too_many_devices"))
    return list(out.values())


def _keepers(app):
    settings, page, known = app["settings"], app["shown"].get, app.get("known")

    def search(uuid):
        ip = find(uuid, offered(settings) if settings.get("_server") else ())
        return None if ip in {c["ip"] for c in (*settings["casts"], *settings["clients"])} else ip

    def following(ip):
        # The keepers run in their own threads.
        def later(call, *args):
            app["loop"].call_soon_threadsafe(call, *args)
        return {"uuid": known.casts.get(ip), "identified": lambda uuid: later(known.learn, ip, uuid),
                "find": search, "moved": lambda new: later(_move_cast, app, ip, new)} if known else {}

    return {cast["ip"]: CastKeeper(cast["ip"], cast_url(hub_url(settings, cast["ip"]), cast["show"]), cast["show"], cast.get("patient", False), page,
                                   paused=cast.get("paused") is True, **following(cast["ip"]))
            for cast in settings["casts"]}


def _move_cast(app, old, new):
    keeper = app["casts"].get(old)
    if keeper is None or not devices.move(app, "casts", old, new):
        return
    # Stopped here, without the "uncast" of a removed screen: another device may answer at the old address.
    del app["casts"][old]
    keeper.stop()
    _sync_casts(app)
    _announce(app, "settings")


def set_casting(app, on, ip=None):
    """Starts or stops one Cast screen, or all of them. Saved with the screen, so only its owner brings a stopped one back.
    Returns the calls under way on the devices, none for an address that isn't in the list."""
    settings = app["settings"]
    chosen = {c["ip"] for c in settings["casts"] if ip in (None, c["ip"]) and c["ip"] in app["casts"]}
    casts = [{**{k: v for k, v in c.items() if k != "paused"}, **({} if on else {"paused": True})} if c["ip"] in chosen else c for c in settings["casts"]]
    if casts != settings["casts"]:
        settings["casts"] = save_settings({"casts": casts})["casts"]
    _announce(app, "settings")
    calls = []
    for keeper in [app["casts"][address] for address in chosen]:
        keeper.auto = on
        calls.append(asyncio.get_running_loop().run_in_executor(None, keeper.recast if on else keeper.uncast))
    return calls


def _retire(keeper):
    keeper.auto = False
    keeper.uncast()
    keeper.stop()


def _sync_casts(app):
    old, app["casts"] = app["casts"], _keepers(app)
    for ip, keeper in app["casts"].items():
        previous = old.pop(ip, None)
        # A page that is connected hears of its new pages by itself: starting the cast again would only turn the screen off and on.
        told = previous and ip in app["shown"] and previous.hub_url.partition("?")[0] == keeper.hub_url.partition("?")[0]
        if previous and (told or previous.hub_url == keeper.hub_url):
            previous.patient, previous.show, previous.hub_url = keeper.patient, keeper.show, keeper.hub_url
            if told:
                app["shown"][ip] = keeper.show
            app["casts"][ip] = previous
            continue
        if previous:
            previous.stop()
        keeper.start(force=previous is not None)
    for keeper in old.values():
        threading.Thread(target=_retire, args=(keeper,), daemon=True, name="uncast").start()


def _interfaces():
    return [{"name": name, "ip": ip} for name, ips in up_addresses().items() if not VIRTUAL.search(name) for ip in ips]


async def follow_addresses(app):
    settings = app["settings"]
    found = await asyncio.to_thread(locate, settings)
    if all(settings.get(k) == v for k, v in found.items()):
        return
    print(f"PC addresses: {settings['pc_ip']} -> {', '.join(found['_addresses'] or [found['pc_ip']])}", flush=True)
    settings.update(found)
    settings["_hosts"] |= {f"{ip}:{port}" for ip in found["_local"] for port in (settings["port"], settings.get("_tls_port")) if port}
    if "tls_context" in app:
        authority = app["link_hub"].authority
        await asyncio.to_thread(authority.ensure)
        app["tls_context"].load_cert_chain(authority.cert, authority.key)
    _sync_casts(app)
    _announce(app, "settings")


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
    body = await json_object(req)
    if body.get("action") not in ACTIONS:
        raise web.HTTPBadRequest()
    if body["action"] == "automatic" and type(body.get("value")) is not bool:
        raise web.HTTPBadRequest()
    if not req.app["updates"].request(body["action"], body.get("value")):
        raise web.HTTPConflict()
    return web.json_response(req.app["updates"].snapshot(), headers={"Cache-Control": "no-store"})


def _version(app):
    return app_version(app["updates"].snapshot())


def _release(app):
    state = app["updates"].snapshot()
    return (state["current"], f"server-v{state['current']}") if state.get("server") else (_version(app), f"v{_version(app)}")


@routes.get("/api/admin/whatsnew")
async def whats_new(req):
    (version, tag), settings = _release(req.app), raw_settings()
    if not version or version == "dev" or not settings["onboarded"] or settings["seen_version"] == version:
        return web.json_response({"show": False})
    if not settings["seen_version"] and req.app["updates"].snapshot().get("server"):
        save_settings({"seen_version": version})
        return web.json_response({"show": False})
    try:
        notes = await whatsnew.release(tag)
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
        notes = ""
    repo = f"https://github.com/{whatsnew.REPO}"
    return web.json_response({"show": True, "version": version, "notes": notes, "repo": repo, "url": f"{repo}/releases/tag/{tag}"})


@routes.post("/api/admin/whatsnew")
async def whats_new_seen(req):
    save_settings({"seen_version": _release(req.app)[0]})
    return web.json_response({"ok": True})


async def _feedback_text(req):
    body = await json_object(req)
    text = body["text"].strip() if isinstance(body.get("text"), str) else ""
    if not text or len(text) > whatsnew.MAX_FEEDBACK:
        raise web.HTTPBadRequest()
    return body, text


@routes.post("/api/admin/feedback")
async def send_feedback(req):
    body, text = await _feedback_text(req)
    web_engine = body.get("web")
    payload = {"text": text, "version": _version(req.app), "os": sys.platform, "lang": i18n.current(), **whatsnew.system()}
    if isinstance(web_engine, str) and web_engine:
        payload["web"] = web_engine[:120]
    try:
        status, ticket = await feedback.send(payload)
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
        status, ticket = 0, False
    if status == 429:
        raise web.HTTPTooManyRequests(text=i18n.t("core.feedback_too_many"))
    if status != 200:
        raise web.HTTPBadGateway(text=i18n.t("core.feedback_not_sent"))
    return web.json_response({"ok": True, "ticket": ticket})


FEEDBACK_HEADERS = {"Cache-Control": "private, no-store"}


@routes.get("/api/admin/feedback")
async def feedback_list(req):
    try:
        return web.json_response(await feedback.listing(), headers=FEEDBACK_HEADERS)
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
        raise web.HTTPBadGateway(headers=FEEDBACK_HEADERS) from None


@routes.get(r"/api/admin/feedback/{ticket:\d{1,9}}")
async def feedback_thread(req):
    try:
        result = await feedback.thread(int(req.match_info["ticket"]))
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
        raise web.HTTPBadGateway(headers=FEEDBACK_HEADERS) from None
    if result is None:
        raise web.HTTPNotFound(headers=FEEDBACK_HEADERS)
    return web.json_response(result, headers=FEEDBACK_HEADERS)


@routes.post(r"/api/admin/feedback/{ticket:\d{1,9}}")
async def feedback_answer(req):
    _, text = await _feedback_text(req)
    try:
        status = await feedback.answer(int(req.match_info["ticket"]), text)
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
        status = 0
    if status == 409:
        raise web.HTTPConflict(text=i18n.t("core.feedback_closed"))
    if status == 429:
        raise web.HTTPTooManyRequests(text=i18n.t("core.feedback_too_many_replies"))
    if status != 200:
        raise web.HTTPBadGateway(text=i18n.t("core.feedback_reply_not_sent"))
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


@routes.delete("/api/admin/logs")
async def clear_logs(req):
    # Emptied in place: DashHub keeps the file open and goes on writing at its end.
    with contextlib.suppress(FileNotFoundError):
        await asyncio.to_thread(os.truncate, LOG, 0)
    return web.json_response({"ok": True})


@routes.put("/api/admin/settings")
async def put_settings(req):
    body = await req.json()
    app, running = req.app, req.app["settings"]
    patch, errors = {}, []
    for field in ("casts", "clients"):
        if field in body and "known" in app:
            body[field] = app["known"].current(field, body[field], {c["ip"] for c in running[field]})
    if "casts" in body:
        patch["casts"] = _casts(body["casts"], errors)
        if running.get("_server"):
            # A new screen of a server shows only until allowed to control, as browsers do: it could reach every linked PC.
            known = {c.get("ip") for c in running.get("casts") or []}
            given = {str(c.get("ip", "")).strip().lower() for c in body["casts"] if isinstance(c, dict) and "commands" in c}
            for cast in patch["casts"]:
                if cast["ip"] not in known and cast["ip"] not in given:
                    cast["commands"] = False
    elif "hub_ip" in body:
        ip = str(body["hub_ip"] or "").strip().lower()
        if ip and not device_address(ip):
            errors.append(i18n.t("core.invalid_cast_device_address"))
        first = next((c for c in running["casts"] if c["ip"] == ip), {"ip": ip, "name": "", "show": "", "commands": not running.get("_server")})
        patch["casts"] = [first, *(c for c in running["casts"] if c["ip"] != ip)] if ip else []
    if "casts" in patch:
        # An editor left open sends the list it read: starting and stopping a screen only goes through set_casting.
        stopped = {c["ip"] for c in running["casts"] if c.get("paused")}
        patch["casts"] = [{**c, "paused": True} if c["ip"] in stopped else c for c in patch["casts"]]
        patch["hub_ip"] = patch["casts"][0]["ip"] if patch["casts"] else ""
    if "pc_ip" in body:
        if body["pc_ip"] not in ("", "auto") and not _ipv4(body["pc_ip"]):
            errors.append(i18n.t("core.invalid_pc_address"))
        patch["pc_ip"] = body["pc_ip"] or "auto"
    if "interfaces" in body:
        names = body["interfaces"]
        if not isinstance(names, list) or len(names) > 16 or not all(isinstance(n, str) and 0 < len(n) <= 64 for n in names):
            errors.append(i18n.t("core.invalid_pc_address"))
        else:
            patch["interfaces"] = list(dict.fromkeys(names))
    if "port" in body:
        port = int(body["port"]) if str(body["port"]).isdigit() else 0
        if not 1024 <= port <= 65535:
            errors.append(i18n.t("core.the_port_must_be_a_number"))
        elif port != running["port"] and not port_free(port):
            errors.append(i18n.t("core.port_port_is_already_used_by", port=port))
        patch["port"] = port
    if "display_failover" in body:
        peer = display_failover.origin(body["display_failover"])
        if peer is None:
            errors.append(i18n.t("core.invalid_display_failover"))
        else:
            patch["display_failover"] = peer
    if "language" in body:
        if body["language"] not in ("auto", *i18n.LANGUAGES):
            errors.append(i18n.t("core.unknown_language"))
        patch["language"] = body["language"]
    if "time_format" in body:
        if body["time_format"] not in i18n.TIME_FORMATS:
            errors.append(i18n.t("core.unknown_time_format"))
        patch["time_format"] = body["time_format"]
    if "keyboard" in body:
        if body["keyboard"] not in KEYBOARDS:
            errors.append(i18n.t("core.unknown_keyboard_layout"))
        patch["keyboard"] = body["keyboard"]
    if "apps" in body:
        apps = body["apps"]
        if not isinstance(apps, list) or len(apps) > 40 or not all(isinstance(path, str) and 0 < len(path) <= 1024 for path in apps):
            raise web.HTTPBadRequest()
        patch["apps"] = list(dict.fromkeys(apps))
    for key in ("onboarded", "autostart", "old_tablets"):
        if key in body:
            patch[key] = bool(body[key])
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
    if "time_format" in patch:
        i18n.set_time_format(saved["time_format"])
    if "display_failover" in patch:
        running["display_failover"] = saved["display_failover"]
    if "language" in patch or "time_format" in patch or "keyboard" in patch or "display_failover" in patch:
        host.publish("manifest", {})
    for gone in {c["ip"] for c in running["clients"]} - {c["ip"] for c in saved["clients"]}:
        app["refused"].pop(gone, None)
    running["clients"], running["others"], running["api_limits"] = saved["clients"], saved["others"], saved["api_limits"]
    if "old_tablets" in patch:
        running["old_tablets"] = saved["old_tablets"]
        if not saved["old_tablets"]:
            await app["old_tablets"].stop()
    app["names_changed"].set()
    if "casts" in patch and patch["casts"] != running["casts"]:
        running["hub_ip"], running["casts"] = saved["hub_ip"], saved["casts"]
        _sync_casts(app)
    if "known" in app and ("casts" in patch or "clients" in patch):
        app["known"].prune({c["ip"] for c in running["casts"]}, {c["ip"] for c in running["clients"]})
    if "casts" in patch or "clients" in patch or "others" in patch:
        host.publish("state", dict(host.state))
        host.publish("deck", host.deck)
        host.publish("manifest", {})
    if "pc_ip" in patch or "interfaces" in patch or "casts" in patch:
        running["interfaces"] = saved["interfaces"]
        # On a server, DASHHUB_ADDRESS outranks the editor's choice.
        if not (running.get("_server") and os.environ.get("DASHHUB_ADDRESS", "").strip()):
            running["_pc_choice"] = saved["pc_ip"]
        await follow_addresses(app)
    _announce(app, "settings")
    restart = saved["port"] != running["port"]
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
            clients[ip] = {"ip": ip, "companionId": uid, **service.screen(uid, settings["clients"])}
    casts = [c["ip"] for c in settings["casts"]]
    connected = sorted(ip for ip in set(app["viewers"]) | wifi.keys() if ip not in LOCAL and not ip.startswith(SCREEN_PREFIX))
    names = known_names(app, dict.fromkeys([*clients, *casts, *refused, *connected]), wifi)
    named = {c["ip"]: c.get("name") for c in settings["clients"]}
    moved = [{"ip": ip, "from": claim["from"], "name": named.get(claim["from"]) or claim["from"]}
             for ip in list(app.get("claims", {})) if (claim := claim_of(app, ip))]
    return web.json_response({"refused": refused, "moved": moved, "connected": connected, "clients": list(clients.values()),
                              "casts": casts, "names": names, "shared": shared_address()}, headers={"Cache-Control": "no-store"})


@routes.post("/api/admin/access/moved")
async def moved_route(req):
    body = await req.json()
    if not isinstance(body, dict) or not isinstance(body.get("ip"), str) or type(body.get("same")) is not bool:
        raise web.HTTPBadRequest()
    return web.json_response({"ok": settle_claim(req.app, body["ip"], body["same"])})


@routes.post("/api/admin/restart")
async def restart_route(req):
    req.app["exit"] = RESTART
    asyncio.get_running_loop().call_later(0.3, req.app["stop"].set)
    return web.json_response({"ok": True, "port": raw_settings()["port"]})

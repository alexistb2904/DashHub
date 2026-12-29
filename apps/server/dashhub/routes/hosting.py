"""The API of a DashHub server: its settings, the PCs linked to it, and on such a PC, its side of the link."""
import asyncio
import copy
import json
import os
import platform
import time
from datetime import datetime
from urllib.parse import quote, urlsplit

from aiohttp import web

from ..dashboard import deck, profiles, tiles
from ..displays import devices
from ..core import i18n
from ..extensions import market
from ..hosting import permissions, pki
from ..media import photos
from ..hosting.admin_auth import COOKIE, MIN_PASSWORD
from ..dashboard.deck import walk
from ..hosting.link_server import _name
from ..hosting.mirror import filled
from ..core.paths import save_settings
from .base import _announce, json_object, shared_address
from .login import _server, _session_cookie, admin_network, network_refusal, scope

routes = web.RouteTableDef()

# What each role of a linked PC turns on, among the grants it already had: a role is only a set of grants.
ROLES = {
    "screens": {"show": True, "control": True, "edit": False, "see_devices": False, "manage_devices": False, "manage_pcs": False},
    "editor": {"show": True, "control": True, "edit": True, "see_devices": True, "manage_devices": False, "manage_pcs": False},
    "admin": dict.fromkeys(permissions.GRANTS, True),
}


def _client(req):
    client = req.app.get("link_client")
    if client is None:
        raise web.HTTPNotFound()
    return client


@routes.get("/link/ca")
async def link_ca(req):
    hub, _ = _server(req)
    if not req.secure:
        raise web.HTTPNotFound()
    return web.Response(text=hub.authority.ca_pem(), content_type="application/x-pem-file", headers={"Cache-Control": "no-store"})


@routes.post("/link/pair")
async def link_pair(req):
    hub, _ = _server(req)
    ip = req.remote
    if not req.secure or not admin_network(req):
        # Told apart from a wrong code, or the PC asks for new codes that can never work from where it is.
        raise web.HTTPForbidden(text="proxy" if network_refusal(req) == "core.server_login_proxy" else "network")
    if hub.limits.blocked(ip):
        raise web.HTTPTooManyRequests()
    body = await json_object(req)
    csr = body.get("csr")
    if not isinstance(csr, str) or len(csr) > 8000:
        raise web.HTTPBadRequest()
    try:
        cid, cert = hub.pair(body.get("code"), body.get("name"), body.get("os"), csr)
    except PermissionError:
        hub.limits.failed(ip)
        raise web.HTTPForbidden() from None
    except ValueError:
        raise web.HTTPBadRequest() from None
    hub.limits.succeeded(ip)
    await hub._add_plugin(cid)
    hub.host.publish("manifest", {})
    print(f"Paired PC {hub.clients[cid]['name']} from {ip}.", flush=True)
    return web.json_response({"id": cid, "cert": cert, "name": hub.clients[cid]["name"]})


@routes.get("/link/ws")
async def link_ws(req):
    hub, _ = _server(req)
    if not req.secure:
        raise web.HTTPNotFound()
    cid = hub.client_for(pki.peer_fingerprint(req.transport))
    if cid is None:
        ws = web.WebSocketResponse()
        await ws.prepare(req)
        await ws.close(code=4003, message=b"unknown")
        return ws
    return await hub.serve(req, cid)


def _addresses(req):
    names, ips = pki.local_names(req.app.get("extra_names", ()))
    return [n for n in (*ips, *names) if n != "localhost" and not n.startswith("127.")]


def _timezone():
    now = datetime.now().astimezone()
    return {"name": os.environ.get("TZ") or now.tzname() or "UTC", "offset": now.strftime("%z"), "set": bool(os.environ.get("TZ"))}


@routes.get("/api/admin/hosting")
async def hosting(req):
    settings = req.app["settings"]
    if not settings.get("_server"):
        return web.json_response({"mode": "local", "link": {**_client(req).snapshot(), "roles": ROLES}})
    hub, auth = _server(req)
    port, tls = settings["port"], req.app["tls_port"]
    address = settings["pc_ip"]
    return web.json_response({
        "mode": "server", "name": settings.get("server_name") or "DashHub Server", "filled": filled(req.app["host"].deck),
        "shared": shared_address(), "timezone": _timezone(),
        "address": address, "port": port, "tls_port": tls, "addresses": _addresses(req),
        "display_url": f"http://{address}:{port}/", "editor_url": f"https://{address}:{tls}/edit",
        "fingerprint": hub.authority.ca_fingerprint(), "version": market.app_version(req.app["updates"].snapshot()), "pcs": hub.summary(), "sessions": auth.count(), "scope": scope(),
        "log": list(hub.log)[:50], "docker": os.path.exists("/.dockerenv"), "rights": list(permissions.RIGHTS),
        "sensitive": list(permissions.SENSITIVE_RIGHTS), "grants": list(permissions.GRANTS), "roles": ROLES, "overview": hub.overview(),
        "start": {"timezone": settings.get("start_timezone") is True, "dismissed": settings.get("start_dismissed") is True}})


@routes.put("/api/admin/hosting/start")
async def hosting_start(req):
    _server(req)
    body = await json_object(req)
    patch = {f"start_{k}": True for k in ("timezone", "dismissed") if body.get(k) is True}
    if not patch:
        raise web.HTTPBadRequest()
    save_settings(patch)
    req.app["settings"].update(patch)
    return web.json_response({"ok": True})


@routes.put("/api/admin/hosting/name")
async def hosting_name(req):
    hub, _ = _server(req)
    body = await json_object(req)
    name = _name(body.get("name"), "DashHub Server")
    req.app["settings"]["server_name"] = save_settings({"server_name": name})["server_name"]
    for cid in list(hub.sockets):
        hub.send_overview(cid)
    return web.json_response({"ok": True, "name": name})


@routes.post("/api/admin/hosting/pair")
async def hosting_pair(req):
    hub, _ = _server(req)
    body = await json_object(req) if req.can_read_body else {}
    again = body.get("pc") if isinstance(body.get("pc"), str) and body.get("pc") in hub.clients else None
    grants = hub.clients[again].get("grants") if again else body.get("grants") if isinstance(body.get("grants"), dict) else None
    code, expires = hub.new_code(grants, again)
    settings = req.app["settings"]
    host = urlsplit(f"https://{req.host}").hostname if req.secure else settings["pc_ip"]
    host = host if host and host not in ("localhost",) and not host.startswith("127.") else settings["pc_ip"]
    shown = f"[{host}]" if ":" in host else host
    link = f"https://{shown}:{req.app['tls_port']}/link#ca={hub.authority.ca_fingerprint()}&code={quote(code)}"
    return web.json_response({"code": code, "link": link, "expires": expires, "left": round(expires - time.time()), "fingerprint": hub.authority.ca_fingerprint(),
                              "grants": permissions.clean_grants(grants)})


@routes.patch("/api/admin/hosting/pcs/{cid}")
async def hosting_rename(req):
    hub, _ = _server(req)
    body = await json_object(req)
    if not hub.rename(req.match_info["cid"], body.get("name")):
        raise web.HTTPNotFound()
    return web.json_response({"ok": True})


@routes.delete("/api/admin/hosting/pcs/{cid}")
async def hosting_remove(req):
    hub, _ = _server(req)
    if not await hub.remove(req.match_info["cid"]):
        raise web.HTTPNotFound()
    return web.json_response({"ok": True})


@routes.put("/api/admin/hosting/pcs/{cid}/grants")
async def hosting_grants(req):
    hub, _ = _server(req)
    body = await json_object(req)
    grants = ROLES.get(body["role"]) if isinstance(body.get("role"), str) else body.get("grants")
    if not isinstance(grants, dict) or not hub.set_grants(req.match_info["cid"], grants):
        raise web.HTTPNotFound()
    return web.json_response({"ok": True, "overview": hub.overview()})


@routes.put("/api/admin/hosting/rules")
async def hosting_rules(req):
    hub, _ = _server(req)
    body = await json_object(req)
    if str(body.get("pc")) not in hub.clients:
        raise web.HTTPNotFound()
    if "/" in str(body.get("device") or ""):
        # A screen paired to a linked PC: that PC alone decides which PCs it may control.
        return web.json_response({"ok": False, "error": i18n.t("core.device_setting_belongs_to_pc")}, status=403)
    try:
        hub.rules.set(str(body.get("device") or ""), str(body["pc"]), body.get("allow") is True)
    except ValueError:
        raise web.HTTPBadRequest() from None
    for cid in list(hub.sockets):
        hub.send_overview(cid)
    return web.json_response({"ok": True, "overview": hub.overview()})


@routes.put("/api/admin/hosting/partner")
async def hosting_partner(req):
    hub, _ = _server(req)
    body = await json_object(req)
    pc = str(body.get("pc") or "")
    if pc and pc != "server" and pc not in hub.clients:
        raise web.HTTPNotFound()
    try:
        hub.partners.set(str(body.get("device") or ""), pc)
    except ValueError:
        raise web.HTTPBadRequest() from None
    hub.host.publish("deck", hub.host.deck)
    return web.json_response({"ok": True, "overview": hub.overview()})


@routes.put("/api/admin/hosting/sources")
async def hosting_sources(req):
    hub, _ = _server(req)
    body = await json_object(req)
    try:
        hub.set_sources(str(body.get("device") or ""), body.get("sources"))
    except ValueError:
        raise web.HTTPBadRequest() from None
    for cid in list(hub.sockets):
        hub.send_overview(cid)
    return web.json_response({"ok": True, "overview": hub.overview()})


@routes.put("/api/admin/hosting/devices/can")
async def hosting_device_can(req):
    hub, _ = _server(req)
    body = await json_object(req)
    try:
        found = devices.set_can(req.app, str(body.get("device") or ""), body.get("can"))
    except ValueError:
        raise web.HTTPBadRequest() from None
    if not found:
        raise web.HTTPNotFound()
    for cid in list(hub.sockets):
        hub.send_overview(cid)
    return web.json_response({"ok": True, "overview": hub.overview()})


@routes.put("/api/admin/devices/name")
async def device_name(req):
    body = await json_object(req)
    try:
        found = devices.set_name(req.app, str(body.get("device") or ""), body.get("name"))
    except ValueError:
        raise web.HTTPBadRequest() from None
    if not found:
        raise web.HTTPNotFound()
    _announce(req.app, "settings")
    hub = req.app.get("link_hub")
    for cid in list(hub.sockets) if hub else []:
        hub.send_overview(cid)
    return web.json_response({"ok": True})


@routes.get("/api/admin/server/pcs/{cid}/choices")
async def hosting_choices(req):
    hub, _ = _server(req)
    return web.json_response(await hub.choices(req.match_info["cid"], req.query.get("u", "")))


@routes.post("/api/admin/hosting/password")
async def hosting_password(req):
    _, auth = _server(req)
    body = await json_object(req)
    try:
        token = auth.change_password(body.get("current"), body.get("password"))
    except PermissionError:
        return web.json_response({"ok": False, "error": i18n.t("core.server_login_wrong")}, status=403)
    except ValueError:
        return web.json_response({"ok": False, "error": i18n.t("core.server_setup_short", n=MIN_PASSWORD)}, status=400)
    resp = web.json_response({"ok": True})
    if req.secure:
        _session_cookie(resp, token)
    return resp


@routes.post("/api/admin/hosting/sessions/close")
async def hosting_close_sessions(req):
    _, auth = _server(req)
    auth.close_all()
    resp = web.json_response({"ok": True})
    resp.del_cookie(COOKIE, path="/")
    return resp


@routes.post("/api/admin/link/pair")
async def link_client_pair(req):
    client = _client(req)
    body = await json_object(req)
    rights = permissions.PRESETS.get(body.get("preset")) if body.get("preset") else body.get("permissions")
    try:
        return web.json_response(await client.pair(body.get("link"), str(body.get("name") or "").strip()[:40],
                                                   rights if isinstance(rights, dict) else None))
    except ValueError:
        return web.json_response({"ok": False, "error": i18n.t("core.link_bad_link")}, status=400)
    except PermissionError as e:
        key = {"limit": "core.link_too_many_tries", "network": "core.link_network_refused",
               "proxy": "core.link_proxy_refused"}.get(str(e), "core.link_bad_code")
        return web.json_response({"ok": False, "error": i18n.t(key)}, status=403)
    except Exception as e:
        name = type(e).__name__
        key = "core.link_wrong_server" if "SSL" in name or "fingerprint" in str(e) else "core.link_unreachable"
        print(f"Pairing with the DashHub server failed: {name}: {e}", flush=True)
        return web.json_response({"ok": False, "error": i18n.t(key)}, status=502)


@routes.put("/api/admin/link/permissions")
async def link_client_permissions(req):
    client = _client(req)
    body = await json_object(req)
    rights = permissions.PRESETS.get(body.get("preset")) if body.get("preset") else body.get("permissions")
    if not isinstance(rights, dict):
        raise web.HTTPBadRequest()
    await client.set_permissions(rights)
    return web.json_response(client.snapshot())


@routes.put("/api/admin/link/commands")
async def link_client_commands(req):
    client = _client(req)
    body = await json_object(req)
    await client.set_commands(body.get("commands"))
    return web.json_response(client.snapshot())


@routes.put("/api/admin/link/delay")
async def link_client_delay(req):
    client = _client(req)
    body = await json_object(req)
    try:
        client.set_delay(int(body.get("delay")))
    except (TypeError, ValueError):
        raise web.HTTPBadRequest() from None
    return web.json_response(client.snapshot())


@routes.put("/api/admin/link/pages")
async def link_client_pages(req):
    client = _client(req)
    body = await json_object(req)
    device = body.get("device")
    if device is None and body.get("pages") not in ("server", "pc"):
        raise web.HTTPBadRequest()
    if device is not None and not (isinstance(device, str) and devices.DEVICE.fullmatch(device)):
        raise web.HTTPBadRequest()
    client.set_pages(body.get("pages"), device)
    return web.json_response(client.snapshot())


def _to_review(cfg):
    widgets = list(tiles.every(cfg))
    actions = [a for w in widgets for key in profiles.GESTURES for a in walk(w.get(key))]
    actions += [a for s in cfg.get("sequences") or [] if isinstance(s, dict) for a in walk(s.get("actions"))]
    autos = [a for a in cfg.get("automations") or [] if isinstance(a, dict)]
    actions += [a for auto in autos for a in walk(auto.get("actions"))]
    return sum(x.get("review") is True for x in [*widgets, *actions, *autos, *(cfg.get("apis") or [])] if isinstance(x, dict))


def copy_pages(cfg, deck, host, name, machine=None):
    """Add the PC's pages to the server's deck, in place of a fresh server's lone empty page so its screens open on them.
    `machine` ("pc:<id>") pins the copied pages and profiles to the PC that sent them, when the server's screens don't
    already control it: its media keys and volume keep acting on it, and its profiles follow its apps.
    Returns how many things the copy left off for review."""
    if len(cfg.get("pages") or []) == 1 and not filled(cfg):
        cfg["pages"] = []
    before = _to_review(cfg)
    had = {id(p) for p in [*(cfg.get("pages") or []), *(cfg.get("profiles") or [])]}
    for pid in _sent(deck):
        data = profiles.export(deck, host, pid)
        if pid is None:
            data["profile"]["name"] = i18n.t("core.pages_of_pc", name=name)
        profiles.apply(cfg, data, host)
    for item in [*(cfg.get("pages") or []), *(cfg.get("profiles") or [])]:
        if id(item) in had:
            continue
        if machine and not item.get("target") and not item.get("machine"):
            item["machine"] = machine
        # A folder of the PC means nothing on the server: the frame is kept, its folder is picked again there.
        for widget in tiles.of(item):
            if widget.get("type") in ("gallery", "video") and widget.get("source") == "folder":
                widget.pop("folder", None)
    return _to_review(cfg) - before


def _sent(deck):
    profiles_ = [p for p in deck.get("profiles") or [] if isinstance(p, dict) and p.get("id")]
    held = {x for p in profiles_ for x in p.get("pages") or []}
    every = {p.get("id") for p in deck.get("pages") or [] if isinstance(p, dict)}
    if profiles_ and all(p.get("pages") for p in profiles_) and every <= held:
        return [p["id"] for p in profiles_]
    return [None]


@routes.post("/api/admin/link/send-pages")
async def link_client_send_pages(req):
    """Copy this PC's pages to the server, the way a profile import would: what could act on its own is turned off for review."""
    client = _client(req)
    host = req.app["host"]
    mirror = host.mirror
    if not (client.linked and mirror and mirror.editable and mirror.server_deck):
        return web.json_response({"ok": False, "error": i18n.t("core.edit_not_allowed")}, status=403)
    if not filled(host.deck):
        return web.json_response({"ok": False, "error": i18n.t("core.link_nothing_to_send")}, status=400)
    cfg = copy.deepcopy(mirror.editor_deck())
    base = deck.revision(mirror.server_deck)
    try:
        pc = client.config.get("id")
        pin = f"pc:{pc}" if pc and pc != client.first_pc else None
        review = copy_pages(cfg, host.deck, host, client.config.get("name") or platform.node(), pin)
        for name in sorted(photos.named(json.dumps(cfg)) - photos.named(json.dumps(mirror.server_deck))):
            if path := photos.find(name):
                await mirror.push_photo(path.read_bytes())
        await mirror.save(cfg, base)
    except deck.Conflict:
        return web.json_response({"ok": False, "error": i18n.t("core.deck_changed_elsewhere")}, status=409)
    except ValueError as e:
        return web.json_response({"ok": False, "error": str(e)}, status=400)
    except PermissionError as e:
        return web.json_response({"ok": False, "error": str(e)}, status=403)
    except (ConnectionError, TimeoutError):
        return web.json_response({"ok": False, "error": i18n.t("core.server_no_answer")}, status=503)
    client.after_done()
    return web.json_response({**client.snapshot(), "review": review})


@routes.post("/api/admin/link/after-done")
async def link_client_after_done(req):
    client = _client(req)
    client.after_done()
    return web.json_response(client.snapshot())


@routes.post("/api/admin/link/manage")
async def link_client_manage(req):
    client = _client(req)
    body = await json_object(req)
    change = {k: body[k] for k in ("op", "device", "pc", "allow", "can", "on", "name", "grants", "sources") if k in body}
    before = client.overview
    try:
        await client.manage(change)
    except PermissionError as e:
        return web.json_response({"ok": False, "error": str(e)}, status=403)
    except (ConnectionError, TimeoutError):
        return web.json_response({"ok": False, "error": i18n.t("core.server_no_answer")}, status=503)
    for _ in range(10):
        if client.overview is not before:
            break
        await asyncio.sleep(0.1)
    return web.json_response(client.snapshot())


@routes.post("/api/admin/link/cancel")
async def link_client_cancel(req):
    client = _client(req)
    client.cancel_power(by="pc")
    return web.json_response(client.snapshot())


@routes.delete("/api/admin/link")
async def link_client_unlink(req):
    client = _client(req)
    await client.unlink()
    return web.json_response(client.snapshot())


@routes.get("/api/admin/link")
async def link_client_get(req):
    return web.json_response(_client(req).snapshot())


def server_banner(app):
    settings, auth, hub = app["settings"], app["admin_auth"], app["link_hub"]
    address, port, tls = settings["pc_ip"], settings["port"], app["tls_port"]
    lines = ["", "DashHub server is running.", f"  Version:          {app['updates'].snapshot()['current']}", f"  Screens and Cast: http://{address}:{port}/", f"  Editor:           https://{address}:{tls}/edit",
             f"  Root certificate (DashHub server CA) fingerprint, SHA-256: {hub.authority.ca_fingerprint()}"]
    if shared_address():
        lines.append(f"  Warning: devices reach this container through {shared_address()}, so it cannot tell them apart. See docs/SERVER.md.")
    path = app["server_folder"] / "setup-code.txt"
    try:
        saved = path.read_text("ascii")
    except (OSError, UnicodeError):
        saved = None
    code = auth.setup_code(saved=saved)
    if code:
        path.write_text(code + "\n", "ascii")
        try:
            path.chmod(0o600)
        except OSError:
            pass
        lines += [f"  First time: open the editor and enter this setup code: {code}", f"  (also saved in {path})"]
    else:
        path.unlink(missing_ok=True)
    print("\n".join(lines) + "\n", flush=True)
    return time.time()

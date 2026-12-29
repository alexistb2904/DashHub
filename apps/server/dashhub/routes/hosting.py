import asyncio
import contextlib
import copy
import json
import html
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
from ..hosting.admin_auth import COOKIE, MIN_PASSWORD, SESSION_DAYS, network_allowed
from ..dashboard.deck import walk
from ..hosting.link_client import parse_link
from ..hosting.link_server import _name
from ..hosting.mirror import filled
from ..core.paths import raw_settings, save_settings
from .base import _announce, shared_address

routes = web.RouteTableDef()

# What each role of a linked PC turns on, among the grants it already had: a role is only a set of grants.
ROLES = {
    "screens": {"show": True, "control": True, "edit": False, "see_devices": False, "manage_devices": False, "manage_pcs": False},
    "editor": {"show": True, "control": True, "edit": True, "see_devices": True, "manage_devices": False, "manage_pcs": False},
    "admin": dict.fromkeys(permissions.GRANTS, True),
}


def scope():
    value = os.environ.get("DASHHUB_ADMIN_FROM", "lan").strip().lower()
    return value if value in ("lan", "any", "local") else "lan"


PROXY_HEADERS = ("Forwarded", "X-Forwarded-For", "X-Real-IP")


def admin_network(req):
    """Whether the editor answers this request: from the allowed networks, and never through an HTTP reverse proxy
    unless DASHHUB_ADMIN_FROM=any opens it to every network anyway."""
    if scope() != "any" and any(h in req.headers for h in PROXY_HEADERS):
        return False
    return network_allowed(req.remote, scope())


def network_refusal(req):
    return "core.server_login_proxy" if scope() != "any" and any(h in req.headers for h in PROXY_HEADERS) else "core.server_login_network"


def _server(req):
    if not req.app["settings"].get("_server"):
        raise web.HTTPNotFound()
    return req.app["link_hub"], req.app["admin_auth"]


def _client(req):
    client = req.app.get("link_client")
    if client is None:
        raise web.HTTPNotFound()
    return client


def secure_url(req, path):
    try:
        host = urlsplit(f"http://{req.host}").hostname
    except ValueError:
        host = None
    host = host or req.app["settings"]["pc_ip"]
    host = f"[{host}]" if ":" in host else host
    return f"https://{host}:{req.app['tls_port']}{path}"


async def _json(req):
    try:
        body = await req.json()
    except ValueError:
        raise web.HTTPBadRequest() from None
    if not isinstance(body, dict):
        raise web.HTTPBadRequest()
    return body


@routes.get("/healthz")
async def healthz(_):
    return web.Response(text="ok", headers={"Cache-Control": "no-store"})


SHELL = """<!doctype html>
<html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark"><meta name="theme-color" content="#08070d"><title>{title} · DashHub</title>
<style>
:root{{--accent:#86393f;--accent-hi:#f0989a;--on-accent:#f1e7e4;--ground:color-mix(in oklab,var(--accent) 8%,#050506);
--panel:color-mix(in oklab,var(--accent) 12%,#0a0a0b);--field:color-mix(in oklab,var(--accent) 6%,#1c1c1e);
--line:color-mix(in oklab,var(--accent) 16%,#323235);--text:#d8d0cd;--text-2:#a0978f;--bad:#ef8a7d;--ease:cubic-bezier(.16,1,.3,1)}}
*{{box-sizing:border-box}}
html{{color-scheme:dark;background:var(--ground);accent-color:var(--accent-hi);-webkit-tap-highlight-color:transparent}}
::selection{{background:color-mix(in oklab,var(--accent-hi) 40%,transparent)}}
body{{margin:0;min-height:100vh;min-height:100dvh;display:grid;place-items:center;padding:24px 16px;color:var(--text);
font:15px/1.5 "Google Sans","Segoe UI Variable Text","Segoe UI",Roboto,system-ui,sans-serif;-webkit-font-smoothing:antialiased;
background:radial-gradient(120% 80% at 50% 0%,color-mix(in oklab,var(--accent) 22%,transparent),transparent 70%) var(--ground)}}
main{{width:min(420px,100%);padding:32px 28px 24px;border:1px solid var(--line);border-radius:18px;background:var(--panel);
box-shadow:0 30px 80px rgb(0 0 0 / .55)}}
.logo{{display:block;margin:0 0 24px}}
h1{{margin:0 0 8px;font-size:24px;font-weight:500;line-height:1.2;letter-spacing:-.01em;text-wrap:balance}}
.lead{{margin:0 0 24px;color:var(--text-2);text-wrap:pretty}}
form{{display:grid;gap:16px;margin:0}}
.field{{display:grid;gap:6px}}
label{{font-weight:500}}
.hint{{color:var(--text-2);font-size:13px}}
input{{width:100%;min-height:46px;padding:10px 14px;border:1px solid var(--line);border-radius:12px;background:var(--field);color:var(--text);
font:inherit;transition:border-color 140ms var(--ease)}}
input:hover{{border-color:color-mix(in oklab,var(--line),var(--text-2) 30%)}}
input:focus-visible{{outline:2px solid var(--accent-hi);outline-offset:1px;border-color:transparent}}
input.code{{font:500 17px ui-monospace,"Cascadia Mono",Consolas,monospace;letter-spacing:.12em;text-transform:uppercase}}
input.code::placeholder{{letter-spacing:.12em;color:var(--text-2)}}
.go{{display:flex;align-items:center;justify-content:center;width:100%;min-height:46px;margin-top:4px;padding:0 18px;border:0;border-radius:12px;
background:var(--accent);color:var(--on-accent);font:inherit;font-weight:500;text-decoration:none;cursor:pointer;
transition:background 140ms var(--ease),transform 140ms var(--ease)}}
.go:hover{{background:color-mix(in oklab,var(--accent),#fff 10%)}}
.go:active{{transform:scale(.985)}}
.go:focus-visible,summary:focus-visible{{outline:2px solid var(--accent-hi);outline-offset:2px}}
.error{{margin:0 0 20px;padding:10px 14px;border-radius:12px;background:color-mix(in oklab,var(--bad) 14%,var(--panel));color:var(--bad)}}
.help{{margin:24px -28px -24px;padding:6px 28px 14px;border-top:1px solid var(--line)}}
details{{border-bottom:1px solid color-mix(in oklab,var(--line) 60%,transparent)}}
details:last-child{{border-bottom:0}}
summary{{display:flex;align-items:center;gap:10px;min-height:44px;color:var(--text-2);cursor:pointer;list-style:none;border-radius:8px}}
summary::-webkit-details-marker{{display:none}}
summary::after{{content:"";margin-left:auto;width:7px;height:7px;border:solid currentColor;border-width:0 1.5px 1.5px 0;transform:rotate(45deg) translateY(-2px);
transition:transform 180ms var(--ease)}}
details[open] summary::after{{transform:rotate(-135deg) translateY(-1px)}}
summary:hover,details[open] summary{{color:var(--text)}}
details p{{margin:0 0 10px;color:var(--text-2);font-size:14px}}
details p:last-child{{margin-bottom:14px}}
code{{display:block;margin:0 0 10px;padding:8px 12px;border-radius:10px;background:var(--field);color:var(--text);
font:13px/1.45 ui-monospace,"Cascadia Mono",Consolas,monospace;overflow-wrap:anywhere;user-select:all}}
.lg-key{{transform-box:fill-box;transform-origin:center;animation:key 760ms var(--ease) calc(120ms + var(--i) * 90ms) both}}
@keyframes key{{from{{opacity:0;transform:translate(var(--dx),var(--dy)) scale(.3)}}40%{{opacity:1}}}}
@media (prefers-reduced-motion:reduce){{.lg-key{{animation:none}}}}
@media (max-width:420px){{main{{padding:28px 20px 20px}}.help{{margin:24px -20px -20px;padding:6px 20px 10px}}}}
</style></head>
<body><main>{logo}<h1>{title}</h1>{content}</main></body></html>"""

# The DashHub mark of apps/ui/src/core/logo.tsx, drawn once: keys slide out from the centre as in the app's boot screen.
LOGO = ('<svg class="logo" width="52" height="52" viewBox="0 0 320 320" aria-hidden="true"><defs>'
        '<linearGradient id="b" x1="0" y1="0" x2=".16" y2="1"><stop offset="0" stop-color="#3b3f46"/><stop offset="1" stop-color="#292c33"/></linearGradient>'
        '<linearGradient id="r" x1="0" y1="0" x2=".1" y2="1"><stop offset="0" stop-color="#d52b3e"/><stop offset="1" stop-color="#cd2637"/></linearGradient>'
        '<linearGradient id="s" x1="0" y1="0" x2=".15" y2="1"><stop offset="0" stop-color="#90939f"/><stop offset="1" stop-color="#818592"/></linearGradient>'
        '<linearGradient id="c" x1="0" y1="0" x2=".1" y2="1"><stop offset="0" stop-color="#f64f4d"/><stop offset="1" stop-color="#ee4947"/></linearGradient>'
        '<linearGradient id="e" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".19"/><stop offset="1" stop-color="#fff" stop-opacity=".025"/></linearGradient>'
        '</defs><rect x="8" y="8" width="304" height="304" rx="65" fill="url(#b)"/><g stroke="url(#e)" stroke-width="1.15">'
        + "".join(f'<rect class="lg-key" x="{x}" y="{y}" width="102" height="102" rx="26" fill="url(#{f})" style="--i:{i};--dx:{109 - x}px;--dy:{112 - y}px"/>'
                  for i, (x, y, f) in enumerate(((52, 55, "r"), (166, 55, "s"), (166, 169, "c"), (52, 169, "s"))))
        + '</g></svg>')

CODE_PLACEHOLDER = "XXXX-XXXX-XXXX"


def browser_language(req):
    found = []
    for i, part in enumerate(req.headers.get("Accept-Language", "").split(",")[:20]):
        code, _, weight = part.strip().partition(";q=")
        try:
            weight = float(weight) if weight else 1.0
        except ValueError:
            continue
        short = code.strip().replace("_", "-").split("-")[0].lower()
        short = "nb" if short == "no" else short
        if weight > 0 and short in i18n.LANGUAGES:
            found.append((-weight, i, short))
    return min(found)[2] if found else None


@contextlib.contextmanager
def _language(req):
    """Before anyone has set the server up, its pages speak the browser's language. Only synchronous code may run inside."""
    chosen = i18n.current()
    wanted = None if req.app["admin_auth"].configured else browser_language(req)
    if not wanted or wanted == chosen:
        yield
        return
    i18n.set_language(wanted)
    try:
        yield
    finally:
        i18n.set_language(chosen)


def _shell(title, content):
    return SHELL.format(lang=html.escape(i18n.current()), logo=LOGO, title=html.escape(title), content=content)


def _field(name, label, kind="password", auto="current-password", extra="", hint=""):
    described = f' aria-describedby="{name}-hint"' if hint else ""
    return (f'<div class="field"><label for="{name}">{html.escape(label)}</label>'
            f'<input id="{name}" name="{name}" type="{kind}" autocomplete="{auto}" required{described} {extra}>'
            + (f'<span class="hint" id="{name}-hint">{html.escape(hint)}</span>' if hint else "") + "</div>")


def _help(title, *parts):
    """A question someone stuck on this page would ask. Parts are plain sentences, or ("cmd", text) for a command to copy."""
    body = "".join(f"<code>{html.escape(p[1])}</code>" if isinstance(p, tuple) else f"<p>{html.escape(p)}</p>" for p in parts)
    return f"<details><summary>{html.escape(title)}</summary>{body}</details>"


RESET = ("cmd", "docker compose exec dashhub python -m dashhub --server admin reset")


def login_page(auth, next_path="/edit", error="", code=""):
    setup = not auth.configured
    t = i18n.t
    if setup:
        fields = (_field("code", t("core.server_setup_code"), "text", "one-time-code",
                         f'class="code" spellcheck="false" autocapitalize="characters" maxlength="16" placeholder="{CODE_PLACEHOLDER}"'
                         f' value="{html.escape(code, quote=True)}"{"" if code else " autofocus"}')
                  + _field("password", t("core.server_setup_password"), auto="new-password", extra=f'minlength="{MIN_PASSWORD}"' + (" autofocus" if code else ""),
                           hint=t("core.server_setup_short", n=MIN_PASSWORD))
                  + _field("confirm", t("core.server_setup_confirm"), auto="new-password", extra=f'minlength="{MIN_PASSWORD}"'))
        title, intro, button = t("core.server_setup_title"), t("core.server_setup_how"), t("core.server_setup_button")
        help_ = (_help(t("core.server_help_code_title"), t("core.server_help_code_log"), ("cmd", "docker compose logs dashhub"),
                       ("cmd", "journalctl -u dashhub-server"), t("core.server_help_code_file"), t("core.server_help_code_once"))
                 + _help(t("core.server_help_cert_title"), t("core.server_help_cert_body")))
    else:
        fields = _field("password", t("core.server_login_password"), extra="autofocus")
        title, intro, button = t("core.server_login_title"), t("core.server_login_intro"), t("core.server_login_button")
        help_ = _help(t("core.server_help_reset_title"), t("core.server_help_reset_body"), RESET, t("core.server_help_reset_after"))
    safe_next = next_path if next_path.startswith("/") and not next_path.startswith("//") else "/edit"
    content = (f'<p class="lead">{html.escape(intro)}</p>'
               + (f'<p class="error" role="alert">{html.escape(error)}</p>' if error else "")
               + f'<form method="post" action="/api/login" autocomplete="on"><input type="hidden" name="next" value="{html.escape(safe_next, quote=True)}">'
               + fields + f'<button class="go" type="submit">{html.escape(button)}</button></form>'
               + f'<div class="help">{help_}</div>')
    return _shell(title, content)


def welcome_page(req):
    with _language(req):
        return _welcome_page(req)


def _welcome_page(req):
    t = i18n.t
    content = (f'<p class="lead">{html.escape(t("core.server_welcome_intro"))}</p>'
               f'<a class="go" href="{html.escape(secure_url(req, "/login"), quote=True)}">{html.escape(t("core.server_welcome_button"))}</a>'
               f'<div class="help">{_help(t("core.server_help_code_title"), t("core.server_help_code_log"), ("cmd", "docker compose logs dashhub"), ("cmd", "journalctl -u dashhub-server"), t("core.server_help_code_file"))}'
               f'{_help(t("core.server_help_cert_title"), t("core.server_help_cert_body"))}</div>')
    return _shell(t("core.server_welcome_title"), content)


def _page(body, status=200):
    return web.Response(text=body, status=status, content_type="text/html",
                        headers={"Cache-Control": "no-store", "Referrer-Policy": "same-origin", "X-Frame-Options": "DENY",
                                 "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'"})


@routes.get("/login")
async def login_get(req):
    _, auth = _server(req)
    if not req.secure:
        raise web.HTTPFound(secure_url(req, "/login"))
    with _language(req):
        if not admin_network(req):
            return _page(login_page(auth, error=i18n.t(network_refusal(req))), 403)
        next_path = req.query.get("next", "/edit")
        if auth.session(req.cookies.get(COOKIE)):
            raise web.HTTPFound(next_path if next_path.startswith("/") and not next_path.startswith("//") else "/edit")
        return _page(login_page(auth, next_path))


def _session_cookie(resp, token):
    resp.set_cookie(COOKIE, token, max_age=SESSION_DAYS * 86400, path="/", secure=True, httponly=True, samesite="Strict")


@routes.post("/api/login")
async def login_post(req):
    _, auth = _server(req)
    if not req.secure:
        raise web.HTTPForbidden()
    form = await req.post() if req.content_type != "application/json" else await _json(req)
    wants_json = req.content_type == "application/json"
    next_path = str(form.get("next") or "/edit")
    next_path = next_path if next_path.startswith("/") and not next_path.startswith("//") else "/edit"
    ip = req.remote

    def fail(key, status, keep_code=False, **values):
        with _language(req):
            message = i18n.t(key, **values)
            if wants_json:
                return web.json_response({"ok": False, "error": message}, status=status)
            # The code stays filled in when only the passwords were refused: it is long to copy from a log.
            return _page(login_page(auth, next_path, message, str(form.get("code") or "")[:16] if keep_code else ""), status)

    if not admin_network(req):
        return fail(network_refusal(req), 403)
    wait = auth.limits.blocked(ip)
    if wait:
        return fail("core.server_login_locked", 429, minutes=max(1, wait // 60))
    password = str(form.get("password") or "")
    try:
        if not auth.configured:
            if password != str(form.get("confirm", password)):
                return fail("core.server_setup_mismatch", 400, keep_code=True)
            lang = browser_language(req)
            token = auth.setup(form.get("code"), password)
            (req.app["server_folder"] / "setup-code.txt").unlink(missing_ok=True)
            if lang and raw_settings()["language"] in ("en", "auto"):
                req.app["settings"]["language"] = save_settings({"language": lang})["language"]
                i18n.set_language(lang)
        else:
            token = auth.login(password)
    except ValueError:
        return fail("core.server_setup_short", 400, keep_code=True, n=MIN_PASSWORD)
    except PermissionError:
        auth.limits.failed(ip)
        return fail("core.server_setup_wrong_code" if not auth.configured else "core.server_login_wrong", 403)
    auth.limits.succeeded(ip)
    print(f"Editor signed in from {ip}.", flush=True)
    resp = web.json_response({"ok": True}) if wants_json else web.HTTPSeeOther(next_path)
    _session_cookie(resp, token)
    if wants_json:
        return resp
    raise resp


@routes.post("/api/logout")
async def logout(req):
    if req.app["settings"].get("_server"):
        req.app["admin_auth"].close_session(req.cookies.get(COOKIE))
    resp = web.json_response({"ok": True})
    resp.del_cookie(COOKIE, path="/")
    return resp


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
    body = await _json(req)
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
    body = await _json(req)
    patch = {f"start_{k}": True for k in ("timezone", "dismissed") if body.get(k) is True}
    if not patch:
        raise web.HTTPBadRequest()
    save_settings(patch)
    req.app["settings"].update(patch)
    return web.json_response({"ok": True})


@routes.put("/api/admin/hosting/name")
async def hosting_name(req):
    hub, _ = _server(req)
    body = await _json(req)
    name = _name(body.get("name"), "DashHub Server")
    req.app["settings"]["server_name"] = save_settings({"server_name": name})["server_name"]
    for cid in list(hub.sockets):
        hub.send_overview(cid)
    return web.json_response({"ok": True, "name": name})


@routes.post("/api/admin/hosting/pair")
async def hosting_pair(req):
    hub, _ = _server(req)
    body = await _json(req) if req.can_read_body else {}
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
    body = await _json(req)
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
    body = await _json(req)
    grants = ROLES.get(body["role"]) if isinstance(body.get("role"), str) else body.get("grants")
    if not isinstance(grants, dict) or not hub.set_grants(req.match_info["cid"], grants):
        raise web.HTTPNotFound()
    return web.json_response({"ok": True, "overview": hub.overview()})


@routes.put("/api/admin/hosting/rules")
async def hosting_rules(req):
    hub, _ = _server(req)
    body = await _json(req)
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
    body = await _json(req)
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
    body = await _json(req)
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
    body = await _json(req)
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
    body = await _json(req)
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
    body = await _json(req)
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
    body = await _json(req)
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
    body = await _json(req)
    rights = permissions.PRESETS.get(body.get("preset")) if body.get("preset") else body.get("permissions")
    if not isinstance(rights, dict):
        raise web.HTTPBadRequest()
    await client.set_permissions(rights)
    return web.json_response(client.snapshot())


@routes.put("/api/admin/link/commands")
async def link_client_commands(req):
    client = _client(req)
    body = await _json(req)
    await client.set_commands(body.get("commands"))
    return web.json_response(client.snapshot())


@routes.put("/api/admin/link/delay")
async def link_client_delay(req):
    client = _client(req)
    body = await _json(req)
    try:
        client.set_delay(int(body.get("delay")))
    except (TypeError, ValueError):
        raise web.HTTPBadRequest() from None
    return web.json_response(client.snapshot())


@routes.put("/api/admin/link/pages")
async def link_client_pages(req):
    client = _client(req)
    body = await _json(req)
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
    body = await _json(req)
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
        lines.append(f"  Warning: devices reach this container through {shared_address()}, so it cannot tell them apart. See docs/server/networking-cast.md.")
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

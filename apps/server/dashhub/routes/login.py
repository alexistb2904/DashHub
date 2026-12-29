"""Signing in to the editor of a server: the pages, the session, and which networks may ask."""
import contextlib
import html
import os
from urllib.parse import urlsplit

from aiohttp import web

from ..core import i18n
from ..core.paths import raw_settings, save_settings
from ..hosting.admin_auth import COOKIE, MIN_PASSWORD, SESSION_DAYS, network_allowed

routes = web.RouteTableDef()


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

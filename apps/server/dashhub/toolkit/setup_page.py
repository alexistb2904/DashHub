import base64
import hashlib
import secrets
from html import escape

from aiohttp import web

from ..core import i18n
from ..stream_deck import keyart

LOCAL = {"127.0.0.1", "::1"}

STYLE = """
:root { color-scheme: dark; --ground: #0b090f; --tile: #1a181f; --raise: #27252e; --line: #36313e;
  --text: #d8d0cd; --text-2: #a0978f; --accent: #86393f; --accent-hi: #f0989a; --on-accent: #f1e7e4; --ease: cubic-bezier(0.16, 1, 0.3, 1); }
@media (prefers-color-scheme: light) {
  :root { color-scheme: light; --ground: #dedad5; --tile: #ebe8e4; --raise: #f8f6f3; --line: #c0bab3;
    --text: #26211f; --text-2: #524a45; --accent: #9c4048; --accent-hi: #8a3a41; --on-accent: #fff; }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--ground); color: var(--text); font: 15px/1.45 "Google Sans", "Segoe UI Variable Text", "Segoe UI", Roboto, system-ui, sans-serif; }
main { max-width: 680px; margin: 0 auto; padding: 48px 24px 64px; display: grid; gap: 14px; }
h1 { margin: 0; font-size: 26px; font-weight: 500; letter-spacing: -0.01em; display: flex; align-items: center; gap: 12px; }
h1 svg { flex: none; }
.lead { margin: 0 0 10px; color: var(--text-2); max-width: 60ch; }
.step { background: var(--tile); border-radius: 14px; padding: 18px 20px; display: grid; gap: 12px; }
.step h2 { margin: 0; font-size: 18px; font-weight: 500; display: flex; align-items: center; gap: 10px; }
.num { width: 26px; height: 26px; border-radius: 50%; display: grid; place-items: center; font-size: 13px; background: var(--raise); color: var(--text-2); flex: none; }
.done .num { background: var(--accent); color: var(--on-accent); }
.step p { margin: 0; color: var(--text-2); }
.copy { display: grid; grid-template-columns: 9.5em minmax(0, 1fr) auto; align-items: center; gap: 10px; }
.copy span { color: var(--text-2); font-size: 13px; }
.copy code { font: 14px ui-monospace, "Cascadia Mono", Consolas, monospace; background: var(--raise); border-radius: 10px; padding: 9px 12px;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; user-select: all; }
button, .btn { font: inherit; border: 0; border-radius: 10px; height: 40px; padding: 0 16px; background: var(--raise); color: var(--text);
  cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 8px; text-decoration: none; transition: background 160ms var(--ease), transform 120ms var(--ease); }
button:hover, .btn:hover { background: var(--line); }
button:active, .btn:active { transform: scale(0.97); }
.primary { background: var(--accent); color: var(--on-accent); }
.primary:hover { background: color-mix(in oklch, var(--accent), var(--accent-hi) 22%); }
button:focus-visible, .btn:focus-visible, input:focus-visible { outline: 2px solid var(--accent-hi); outline-offset: 2px; }
.row { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
input { font: 15px ui-monospace, "Cascadia Mono", Consolas, monospace; height: 40px; border-radius: 10px; border: 1px solid var(--line); background: var(--raise);
  color: var(--text); padding: 0 12px; flex: 1; min-width: 18em; }
input::placeholder { color: var(--text-2); }
.error { color: var(--accent-hi); }
.ok { color: var(--accent-hi); font-weight: 500; }
small { color: var(--text-2); font-size: 13px; }
a { color: var(--accent-hi); }
"""

CODE = """
.code { font: 600 30px/1 ui-monospace, "Cascadia Mono", Consolas, monospace; letter-spacing: 0.08em; user-select: all; }
.copy code.wide { white-space: normal; overflow-wrap: anywhere; }
.step .error { color: var(--accent-hi); font-weight: 500; }
.step .ok { color: var(--text); }
.fields { display: grid; gap: 10px; }
.fields label { display: grid; grid-template-columns: 9.5em minmax(0, 1fr); align-items: center; gap: 10px; color: var(--text-2); font-size: 13px; }
.fields input { min-width: 0; width: 100%; }
@media (max-width: 520px) { .fields label, .copy { grid-template-columns: minmax(0, 1fr); } }
"""

# The new state of the page comes from the server as it is drawn, so a step turns done without a reload. A field being filled in is left alone.
LIVE = """
document.addEventListener("click", async (event) => {
  const b = event.target.closest("[data-copy]");
  if (!b) return;
  try { await navigator.clipboard.writeText(b.dataset.copy); }
  catch { getSelection().selectAllChildren(b.previousElementSibling); document.execCommand("copy"); }
  const label = b.textContent; b.textContent = b.dataset.done; setTimeout(() => (b.textContent = label), 1600);
});
const main = document.querySelector("main");
const part = new URL(location.href);
part.searchParams.set("part", "main");
let last;
async function look() {
  if (document.hidden || [...main.querySelectorAll("input")].some((i) => i === document.activeElement || i.value !== i.defaultValue)) return;
  try {
    const answer = await fetch(part);
    if (!answer.ok) return;
    const next = await answer.text();
    if (last !== undefined && next !== last) main.innerHTML = next;
    last = next;
  } catch {}
}
look();
setInterval(look, 2000);
"""

COPY = """
for (const b of document.querySelectorAll("[data-copy]")) {
  b.addEventListener("click", async () => {
    const text = b.dataset.copy;
    try { await navigator.clipboard.writeText(text); }
    catch { const r = document.createRange(); r.selectNodeContents(b.previousElementSibling); getSelection().removeAllRanges(); getSelection().addRange(r); document.execCommand("copy"); }
    const label = b.textContent; b.textContent = b.dataset.done; setTimeout(() => (b.textContent = label), 1600);
  });
}
"""

CHECK = '<svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M9.9997 15.1709L19.1921 5.97852L20.6063 7.39273L9.9997 17.9993L3.63574 11.6354L5.04996 10.2212L9.9997 15.1709Z"/></svg>'


def local(req):
    if req.remote not in LOCAL:
        raise web.HTTPForbidden()


async def posted(req, *names):
    local(req)
    if req.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
        raise web.HTTPForbidden()
    form = await req.post()
    return [str(form.get(name, "")).strip()[:300] for name in names]


def response(text, form_action=""):
    return web.Response(text=text, content_type="text/html",
                        headers={"Cache-Control": "no-store", "Content-Security-Policy":
                                 "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; "
                                 f"img-src data:; form-action 'self' {form_action}; base-uri 'none'; frame-ancestors 'none'"})


def copy(label, value, button, done, wide=False):
    return (f'<div class="copy"><span>{escape(label)}</span><code{" class=wide" if wide else ""}>{escape(value)}</code>'
            f'<button type="button" data-copy="{escape(value)}" data-done="{escape(done)}">{escape(button)}</button></div>')


def step(number, title, body, done):
    return (f'<section class="step{" done" if done else ""}"><h2><span class="num">{CHECK if done else number}</span>{escape(title)}</h2>'
            f'{body}</section>')


def pkce():
    verifier = secrets.token_urlsafe(64)
    return verifier, base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


def logo(icon):
    return f'<svg width="28" height="28" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="{keyart.icons().get(icon, "")}"/></svg>'


def text(value, kind=""):
    role = {"error": ' role="alert"', "ok": ' role="status"'}.get(kind, "")
    return f'<p{f" class={kind!r}" if kind else ""}{role}>{escape(value)}</p>'


def link(label, url, primary=True):
    outside = "" if url.startswith("/") else ' target="_blank" rel="noopener noreferrer"'
    return f'<a class="btn{" primary" if primary else ""}" href="{escape(url)}"{outside}>{escape(label)}</a>'


def row(*items):
    return f'<div class="row">{"".join(items)}</div>'


def button(action, label, do, primary=False):
    return (f'<form method="post" action="{escape(action)}"><input type="hidden" name="do" value="{escape(do)}">'
            f'<button{" class=primary" if primary else ""}>{escape(label)}</button></form>')


def fields(action, save, items, do="save"):
    rows = "".join(
        f'<label>{escape(label)}<input name="{name}" value="{escape("" if secret else value)}" type="{"password" if secret else "text"}" '
        f'placeholder="{escape(saved)}" autocomplete="off" spellcheck="false" maxlength="300"{"" if saved else " required"}></label>'
        for name, label, value, secret, saved in items)
    return (f'<form method="post" action="{escape(action)}" class="fields"><input type="hidden" name="do" value="{escape(do)}">{rows}'
            f'<div class="row"><button class="primary">{escape(save)}</button></div></form>')


def document(title, main, script=LIVE, style=STYLE + CODE):
    return (f'<!doctype html><html lang="{escape(i18n.current())}"><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{escape(title)} · DashHub</title>'
            f'<style>{style}</style><main>{main}</main><script>{script}</script></html>')


def main(title, logo, lead, steps, foot):
    return (f'<h1>{logo}{escape(title)}</h1><p class="lead">{escape(lead)}</p>{"".join(steps)}'
            f'<small>{escape(foot)}</small>')

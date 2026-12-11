from html import escape

from dashhub import i18n

DASHBOARD = "https://developer.spotify.com/dashboard"

STYLE = """
:root { color-scheme: dark; --ground: #0b090f; --tile: #1a181f; --raise: #27252e; --line: #36313e;
  --text: #d8d0cd; --text-2: #a0978f; --accent: #6b1a22; --accent-hi: #e57175; --on-accent: #f1e7e4; --ease: cubic-bezier(0.16, 1, 0.3, 1); }
@media (prefers-color-scheme: light) {
  :root { color-scheme: light; --ground: #dedad5; --tile: #ebe8e4; --raise: #f8f6f3; --line: #c0bab3;
    --text: #26211f; --text-2: #524a45; --accent: #9c2a33; --accent-hi: #8a2a30; --on-accent: #fff; }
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

SCRIPT = """
for (const b of document.querySelectorAll("[data-copy]")) {
  b.addEventListener("click", async () => {
    const text = b.dataset.copy;
    try { await navigator.clipboard.writeText(text); }
    catch { const r = document.createRange(); r.selectNodeContents(b.previousElementSibling); getSelection().removeAllRanges(); getSelection().addRange(r); document.execCommand("copy"); }
    const label = b.textContent; b.textContent = b.dataset.done; setTimeout(() => (b.textContent = label), 1600);
  });
}
const field = document.querySelector("input[name=client_id]");
field?.addEventListener("paste", () => setTimeout(() => {
  const value = field.value.trim().toLowerCase();
  if (/^[0-9a-f]{32}$/.test(value)) { field.value = value; field.form.requestSubmit(); }
}));
"""

LOGO = ('<svg width="28" height="28" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'
        '<path d="M12.001 2C6.50098 2 2.00098 6.5 2.00098 12C2.00098 17.5 6.50098 22 12.001 22C17.501 22 22.001 17.5 22.001 12C22.001 6.5 17.551 2 12.001 2ZM15.751 16.65C13.401 15.2 10.451 14.8992 6.95014 15.6992C6.60181 15.8008 6.30098 15.55 6.20098 15.25C6.10098 14.8992 6.35098 14.6 6.65098 14.5C10.451 13.6492 13.751 14 16.351 15.6C16.701 15.75 16.7501 16.1492 16.6018 16.45C16.4018 16.7492 16.0518 16.85 15.751 16.65ZM16.7501 13.95C14.051 12.3 9.95098 11.8 6.80098 12.8C6.40181 12.9 5.95098 12.7 5.85098 12.3C5.75098 11.9 5.95098 11.4492 6.35098 11.3492C10.001 10.25 14.501 10.8008 17.601 12.7C17.9018 12.8508 18.051 13.35 17.8018 13.7C17.551 14.05 17.101 14.2 16.7501 13.95ZM6.30098 9.75083C5.80098 9.9 5.30098 9.6 5.15098 9.15C5.00098 8.64917 5.30098 8.15 5.75098 7.99917C9.30098 6.94917 15.151 7.14917 18.8518 9.35C19.301 9.6 19.451 10.2 19.201 10.65C18.9518 11.0008 18.351 11.1492 17.9018 10.9C14.701 9 9.35098 8.8 6.30098 9.75083Z"/></svg>')

CHECK = '<svg width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M9.9997 15.1709L19.1921 5.97852L20.6063 7.39273L9.9997 17.9993L3.63574 11.6354L5.04996 10.2212L9.9997 15.1709Z"/></svg>'


def page(plugin, error=""):
    t = plugin.t
    client_id = plugin.config.get("client_id") or ""
    signed_in = bool(plugin.tokens)
    redirect = plugin._url("callback")
    copied = escape(t("spotify.copied"))

    def copy(label, value):
        return (f'<div class="copy"><span>{escape(label)}</span><code>{escape(value)}</code>'
                f'<button type="button" data-copy="{escape(value)}" data-done="{copied}">{escape(t("spotify.copy"))}</button></div>')

    def step(number, title, body, done):
        return (f'<section class="step{" done" if done else ""}"><h2><span class="num">{CHECK if done else number}</span>{escape(title)}</h2>'
                f'{body}</section>')

    one = (f'<p>{escape(t("spotify.setup_step1_text"))}</p>'
           f'<div class="row"><a class="btn primary" href="{DASHBOARD}" target="_blank" rel="noopener noreferrer">'
           f'{escape(t("spotify.open_the_dashboard"))}</a></div>'
           + copy(t("spotify.app_name"), "DashHub")
           + copy(t("spotify.app_description"), t("spotify.app_description_value"))
           + copy(t("spotify.redirect_uri"), redirect)
           + f'<p>{escape(t("spotify.setup_step1_end"))}</p>')
    two = (f'<p>{escape(t("spotify.setup_step2_text"))}</p>'
           f'<form method="post" action="/p/spotify/setup" class="row">'
           f'<input name="client_id" value="{escape(client_id)}" placeholder="{escape(t("spotify.client_id_placeholder"))}" '
           f'autocomplete="off" spellcheck="false" maxlength="32" pattern="[0-9a-fA-F]{{32}}" required aria-label="Client ID">'
           f'<button class="primary">{escape(t("spotify.save_and_sign_in" if not signed_in else "spotify.save"))}</button></form>'
           + (f'<p class="error" role="alert">{escape(t("spotify.client_id_wrong"))}</p>' if error == "client_id" else ""))
    if signed_in:
        three = (f'<p class="ok">{escape(t("spotify.setup_connected"))}</p>'
                 + (f'<p>{escape(t("spotify.setup_reconnect_needed"))}</p>' if plugin._missing_scopes() else "")
                 + f'<div class="row"><a class="btn{" primary" if plugin._missing_scopes() else ""}" href="/p/spotify/login">{escape(t("spotify.sign_in_again"))}</a>'
                 f'<a class="btn" href="/p/spotify/logout">{escape(t("spotify.sign_out"))}</a></div>')
    else:
        three = (f'<p>{escape(t("spotify.setup_step3_text"))}</p>'
                 + (f'<div class="row"><a class="btn primary" href="/p/spotify/login">{escape(t("spotify.sign_in_to_spotify"))}</a></div>' if client_id else ""))
    return (f'<!doctype html><html lang="{escape(i18n.current())}"><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{escape(t("spotify.connect_spotify"))} · DashHub</title>'
            f'<style>{STYLE}</style><main><h1>{LOGO}{escape(t("spotify.connect_spotify"))}</h1>'
            f'<p class="lead">{escape(t("spotify.setup_lead"))}</p>'
            + step(1, t("spotify.setup_step1"), one, bool(client_id))
            + step(2, t("spotify.setup_step2"), two, bool(client_id))
            + step(3, t("spotify.setup_step3"), three, signed_in)
            + f'<small>{escape(t("spotify.setup_more_people"))}</small></main><script>{SCRIPT}</script></html>')


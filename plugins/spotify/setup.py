from html import escape

from dashhub.toolkit.setup_page import COPY, STYLE, copy as copy_row, document, main, step

DASHBOARD = "https://developer.spotify.com/dashboard"

SCRIPT = COPY + """const field = document.querySelector("input[name=client_id]");
field?.addEventListener("paste", () => setTimeout(() => {
  const value = field.value.trim().toLowerCase();
  if (/^[0-9a-f]{32}$/.test(value)) { field.value = value; field.form.requestSubmit(); }
}));
"""

LOGO = ('<svg width="28" height="28" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">'
        '<path d="M12.001 2C6.50098 2 2.00098 6.5 2.00098 12C2.00098 17.5 6.50098 22 12.001 22C17.501 22 22.001 17.5 22.001 12C22.001 6.5 17.551 2 12.001 2ZM15.751 16.65C13.401 15.2 10.451 14.8992 6.95014 15.6992C6.60181 15.8008 6.30098 15.55 6.20098 15.25C6.10098 14.8992 6.35098 14.6 6.65098 14.5C10.451 13.6492 13.751 14 16.351 15.6C16.701 15.75 16.7501 16.1492 16.6018 16.45C16.4018 16.7492 16.0518 16.85 15.751 16.65ZM16.7501 13.95C14.051 12.3 9.95098 11.8 6.80098 12.8C6.40181 12.9 5.95098 12.7 5.85098 12.3C5.75098 11.9 5.95098 11.4492 6.35098 11.3492C10.001 10.25 14.501 10.8008 17.601 12.7C17.9018 12.8508 18.051 13.35 17.8018 13.7C17.551 14.05 17.101 14.2 16.7501 13.95ZM6.30098 9.75083C5.80098 9.9 5.30098 9.6 5.15098 9.15C5.00098 8.64917 5.30098 8.15 5.75098 7.99917C9.30098 6.94917 15.151 7.14917 18.8518 9.35C19.301 9.6 19.451 10.2 19.201 10.65C18.9518 11.0008 18.351 11.1492 17.9018 10.9C14.701 9 9.35098 8.8 6.30098 9.75083Z"/></svg>')


def page(plugin, error=""):
    t = plugin.t
    client_id = plugin.config.get("client_id") or ""
    signed_in = bool(plugin.tokens)
    redirect = plugin._url("callback")

    def copy(label, value):
        return copy_row(label, value, t("spotify.copy"), t("spotify.copied"))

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
    return document(t("spotify.connect_spotify"), main(t("spotify.connect_spotify"), LOGO, t("spotify.setup_lead"), [
        step(1, t("spotify.setup_step1"), one, bool(client_id)),
        step(2, t("spotify.setup_step2"), two, bool(client_id)),
        step(3, t("spotify.setup_step3"), three, signed_in),
    ], t("spotify.setup_more_people")), SCRIPT, STYLE)

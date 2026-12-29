import time

from dashhub.toolkit import setup_page as page

CONSOLE = "https://kick.com/settings/developer"
TAILSCALE = "https://tailscale.com/download"
CLOUDFLARED = "https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/downloads/"
ERRORS = {"client_id": "kick.client_wrong", "expired": "kick.sign_in_expired", "canceled": "kick.sign_in_canceled", "offline": "kick.cant_reach_kick"}
TUNNELS = {"tailscale": "kick.tunnel_tailscale", "cloudflared": "kick.tunnel_cloudflared", "signin": "kick.tunnel_sign_in", "full": "kick.tunnel_full"}
HERE = "/p/kick/setup"


def main(plugin, error=""):
    t, problem, done = plugin.t, plugin.problem, bool(plugin.token)

    def copy(label, value, wide=False):
        return page.copy(t(label), value, t("kick.copy"), t("kick.copied"), wide)

    given = bool(plugin.client and plugin.secret)
    wrong = error == "client_id" or problem == "bad_client"
    one = (page.text(t("kick.setup_step1_text")) + page.row(page.link(t("kick.open_developer_settings"), CONSOLE))
           + copy("kick.app_name", "DashHub") + copy("kick.redirect_url", plugin._url("callback"))
           + page.text(t("kick.setup_step1_end")))
    two = (page.text(t("kick.setup_step2_text"))
           + page.fields(HERE, t("kick.save_and_sign_in"), [
               ("client_id", t("kick.client_id"), plugin.client, False, ""),
               ("client_secret", t("kick.client_secret"), "", True, t("kick.already_saved") if plugin.secret else "")])
           + (page.text(t("kick.client_wrong"), "error") if wrong else ""))
    if done:
        three = (page.text(t("kick.setup_connected") if problem == "ready" else plugin.status()[1], "ok" if problem == "ready" else "")
                 + ("" if plugin._allowed(*plugin.scopes) else page.text(t("kick.setup_new_permissions")))
                 + page.row(page.link(t("kick.sign_in_again_button"), "/p/kick/login", not plugin._allowed(*plugin.scopes))))
    else:
        three = (page.text(t("kick.setup_step3_text")) + (page.row(page.link(t("kick.sign_in"), "/p/kick/login")) if given else "")
                 + (page.text(t(ERRORS[error]), "error") if error in ERRORS and not wrong else ""))
    return page.main(t("kick.setup_title"), page.logo("kick"), t("kick.setup_lead"), [
        page.step(1, t("kick.setup_step1"), one, given),
        page.step(2, t("kick.setup_step2"), two, given and not wrong),
        page.step(3, t("kick.setup_step3"), three, done),
        page.step(4, t("kick.setup_step4"), events(plugin, copy, error), done and plugin.heard_at is not None),
    ], t("kick.setup_foot"))


def events(plugin, copy, error):
    t = plugin.t
    if not plugin.token:
        return page.text(t("kick.setup_step4_later"))
    heard, before = plugin.heard_at is not None, plugin.token.get("heard")
    if not plugin.config.get("events"):
        return (page.text(t("kick.setup_works" if heard else "kick.setup_step4_text"), "ok" if heard else "")
                + ("" if heard else page.row(page.button(HERE, t("kick.turn_events_on"), "events_on", True))))
    body = page.text(plugin.door_problem, "error") if plugin.door_problem else ""
    if plugin.tunnel is None:
        body += (page.text(t("kick.tunnel_missing"))
                 + page.row(page.link(t("kick.get_tailscale"), TAILSCALE), page.link(t("kick.get_cloudflared"), CLOUDFLARED, False),
                            page.button(HERE, t("kick.turn_events_off"), "events_off")))
        if not before:
            return body
    elif not plugin.tunnel[1]:
        body += page.text(t(TUNNELS[plugin.tunnel[0]]))
        if not before:
            return body + page.row(page.button(HERE, t("kick.turn_events_off"), "events_off"))
    else:
        name, command, address, stop = plugin.tunnel
        body += page.text(t(TUNNELS[name])) + copy("kick.command", command, True)
        if address:
            body += page.text(t("kick.tunnel_allow"))
        body += page.text(t("kick.webhook_text")) + (copy("kick.webhook_url", address, True) if address else "")
        body += page.row(page.link(t("kick.open_developer_settings"), CONSOLE, False))
        if stop:
            body += copy("kick.command_to_stop", stop, True)
    body += page.text(t("kick.test_text"))
    waited = None if plugin.tested is None else time.monotonic() - plugin.tested
    arrived = heard and (waited is None or plugin.heard_at >= plugin.tested)
    body += page.row(page.button(HERE, t("kick.test_button"), "test", not heard), page.button(HERE, t("kick.turn_events_off"), "events_off"))
    if error == "test":
        return body + page.text(t("kick.test_not_sent"), "error")
    if arrived:
        return body + page.text(t("kick.setup_works"), "ok")
    if waited is not None:
        return body + page.text(t("kick.test_waiting" if waited < plugin.test_wait else "kick.test_failed"), "" if waited < plugin.test_wait else "error")
    return body + page.text(t("kick.nothing_since_start")) if before else body

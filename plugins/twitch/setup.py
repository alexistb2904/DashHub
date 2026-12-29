from html import escape

from dashhub.toolkit import setup_page as page

CONSOLE = "https://dev.twitch.tv/console/apps/create"
SECURITY = "https://www.twitch.tv/settings/security"


def main(plugin, error=""):
    t, problem = plugin.t, plugin.problem
    here, done = "/p/twitch/setup", bool(plugin.token)

    def copy(label, value):
        return page.copy(t(label), value, t("twitch.copy"), t("twitch.copied"))

    one = (page.text(t("twitch.setup_step1_text"))
           + page.row(page.link(t("twitch.open_the_console"), CONSOLE), page.link(t("twitch.open_security"), SECURITY, False))
           + copy("twitch.app_name", f"DashHub {plugin.suffix}") + copy("twitch.redirect_url", "http://localhost")
           + copy("twitch.app_category", "Application Integration") + copy("twitch.client_type", "Public")
           + page.text(t("twitch.setup_step1_end")))
    wrong = error == "client_id" or problem == "bad_client"
    two = (page.text(t("twitch.setup_step2_text"))
           + page.fields(here, t("twitch.save"), [("client_id", t("twitch.client_id"), plugin.client, False, "")])
           + (page.text(t("twitch.client_id_wrong"), "error") if wrong else ""))
    if done:
        three = (page.text(t("twitch.setup_connected") if problem == "ready" else plugin.status()[1], "ok" if problem == "ready" else "")
                 + ("" if plugin.moderate or problem != "ready" else page.text(t("twitch.setup_new_permissions")))
                 + page.row(page.button(here, t("twitch.sign_in_with_another_code"), "again")))
    elif problem == "signin":
        three = (page.text(t("twitch.setup_step3_code")) + f'<div class="row"><span class="code">{escape(plugin.code)}</span>'
                 + page.link(t("twitch.open_twitch_and_allow"), plugin.link) + "</div>" + page.text(t("twitch.setup_waiting")))
    else:
        three = page.text(t("twitch.setup_step3_text") if problem in ("setup", "bad_client") else plugin.status()[1])
    return page.main(t("twitch.setup_title"), page.logo("twitch"), t("twitch.setup_lead"), [
        page.step(1, t("twitch.setup_step1"), one, bool(plugin.client)),
        page.step(2, t("twitch.setup_step2"), two, bool(plugin.client) and not wrong),
        page.step(3, t("twitch.setup_step3"), three, done),
    ], t("twitch.setup_foot"))

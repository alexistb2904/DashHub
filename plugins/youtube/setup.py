from html import escape

from dashhub.toolkit import setup_page as page

PERSONAL = "https://console.cloud.google.com/auth/overview/personal"
LIBRARY = "https://console.cloud.google.com/apis/library/youtube.googleapis.com"
AUDIENCE = "https://console.cloud.google.com/auth/audience"
ERRORS = {"expired": "youtube.sign_in_expired", "canceled": "youtube.sign_in_canceled", "offline": "youtube.cant_reach_youtube",
          "scope": "youtube.sign_in_without_youtube"}
HERE = "/p/youtube/setup"


def main(plugin, error=""):
    t, problem, done = plugin.t, plugin.problem, bool(plugin.token)
    client, secret = plugin.client
    given = bool(client and secret)
    wrong = error == "client_id" or problem == "bad_client"

    one = (page.text(t("youtube.setup_step1_text")) + page.row(page.link(t("youtube.open_google_cloud"), PERSONAL))
           + page.text(t("youtube.setup_step1_end")))
    two = (page.text(t("youtube.setup_step2_text"))
           + page.fields(HERE, t("youtube.save"), [
               ("client_id", t("youtube.client_id"), client, False, ""),
               ("client_secret", t("youtube.client_secret"), "", True, t("youtube.already_saved") if secret else "")])
           + (page.text(t("youtube.client_wrong"), "error") if wrong else ""))
    three = (page.text(t("youtube.setup_step3_text")) + page.row(page.link(t("youtube.open_the_api_page"), LIBRARY))
             + (page.text(t("youtube.turn_the_api_on"), "error") + page.row(page.button(HERE, t("youtube.check_again"), "check", True))
                if problem == "api_off" else ""))
    if done:
        four = (page.text(t("youtube.setup_connected") if problem == "ready" else plugin.status()[1], "ok" if problem == "ready" else "")
                + page.row(page.button(HERE, t("youtube.check_again"), "check"), page.link(t("youtube.sign_in_again_button"), "/p/youtube/login", False)))
    elif problem == "signin":
        four = (page.text(t("youtube.setup_code")) + f'<div class="row"><span class="code">{escape(plugin.code)}</span>'
                + page.link(t("youtube.open_google"), plugin.url) + "</div>")
    else:
        four = (page.text(t("youtube.setup_step4_text")) + (page.row(page.link(t("youtube.sign_in"), "/p/youtube/login")) if problem == "browser" else ""))
    if not done and error in ERRORS:
        four += page.text(t(ERRORS[error]), "error")
    week = page.text(t("youtube.setup_week_text")) + page.row(page.link(t("youtube.open_audience"), AUDIENCE, plugin.weekly)) + page.text(t("youtube.setup_week_end"))
    return page.main(t("youtube.setup_title"), page.logo("youtube"), t("youtube.setup_lead"), [
        page.step(1, t("youtube.setup_step1"), one, given),
        page.step(2, t("youtube.setup_step2"), two, given and not wrong),
        page.step(3, t("youtube.setup_step3"), three, problem == "ready"),
        page.step(4, t("youtube.setup_step4"), four, done),
        page.step("?", t("youtube.setup_week"), week, False),
    ], t("youtube.setup_foot"))

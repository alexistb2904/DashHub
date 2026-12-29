from html import escape

from dashhub.toolkit import setup_page as page

from .accounts import ICLOUD

PERSONAL = "https://console.cloud.google.com/auth/overview/personal"
LIBRARY = "https://console.cloud.google.com/apis/library/calendar-json.googleapis.com"
AUDIENCE = "https://console.cloud.google.com/auth/audience"
APPLE = "https://account.apple.com/account/manage"
TOKENS = "https://www.notion.so/developers/tokens"
HERE = "/p/calendar/setup"
KINDS = {"google": "Google", "caldav": "iCloud", "notion": "Notion", "mac": "Mac"}
STYLE = page.STYLE + page.CODE + """
h3 { margin: 0; font-size: 15px; font-weight: 500; overflow-wrap: anywhere; }
.account { display: grid; gap: 10px; }
.account + .account { border-top: 1px solid var(--line); padding-top: 14px; }
.ticks { display: grid; gap: 2px; }
.ticks label { display: flex; align-items: center; gap: 10px; min-height: 40px; cursor: pointer; overflow-wrap: anywhere; }
input[type=checkbox] { flex: none; min-width: 0; width: 18px; height: 18px; margin: 0; accent-color: var(--accent); }
input[type=file] { height: auto; padding: 6px; font: inherit; }
::file-selector-button { font: inherit; border: 0; border-radius: 8px; padding: 6px 12px; margin-right: 10px; background: var(--line); color: var(--text); cursor: pointer; }
"""
SCRIPT = page.LIVE + """
document.addEventListener("change", async (event) => {
  const form = event.target.closest("form[data-live]");
  if (!form) return;
  const ok = await fetch(form.action, { method: "POST", body: new FormData(form) }).then((r) => r.ok, () => false);
  if (!ok) event.target.checked = !event.target.checked;
});
"""


def hidden(do, account=""):
    return f'<input type="hidden" name="do" value="{do}">' + (f'<input type="hidden" name="account" value="{escape(account)}">' if account else "")


def press(label, do, account):
    return f'<form method="post" action="{HERE}">{hidden(do, account)}<button>{escape(label)}</button></form>'


def connected(plugin):
    t, out = plugin.t, page.text(plugin.t("calendar.choose_shown"))
    for a in plugin.accounts:
        kind, body = KINDS.get(a["kind"], ""), ""
        if a["kind"] == "caldav" and a["server"] != ICLOUD:
            kind = a["server"].split("//", 1)[-1].split("/", 1)[0]
        if a["kind"] != "file":
            ticks = "".join(f'<label><input type="checkbox" name="calendar" value="{escape(c["id"])}"{" checked" if c["on"] else ""}>{escape(c["name"])}</label>'
                            for c in a["calendars"])
            body = f'<form method="post" action="{HERE}" data-live class="ticks">{hidden("tick", a["id"])}{ticks}</form>'
        body += "".join(page.text(p, "error") for p in plugin.trouble(a))
        again = [] if a["kind"] == "file" else [press(t("calendar.refresh_list"), "refresh", a["id"])]
        title = f"{kind} · {a['name']}" if kind and kind != a["name"] else a["name"]
        out += f'<div class="account"><h3>{escape(title)}</h3>{body}{page.row(*again, press(t("calendar.remove"), "remove", a["id"]))}</div>'
    return out


def google(plugin):
    t, (client, secret) = plugin.t, plugin.google
    if plugin.remote():
        return page.text(t("calendar.google_server"))
    form = page.fields(HERE, t("calendar.sign_in"), [
        ("client_id", t("calendar.client_id"), client, False, ""),
        ("client_secret", t("calendar.client_secret"), "", True, t("calendar.already_saved") if secret else "")], "client")
    api = page.text(t("calendar.google_step2")) + page.row(page.link(t("calendar.open_the_api_page"), LIBRARY, False))
    if not client:
        return (page.text(t("calendar.google_text")) + page.text(t("calendar.google_step1")) + page.row(page.link(t("calendar.open_google_cloud"), PERSONAL, False))
                + page.text(t("calendar.setup_step1_end")) + api + page.text(t("calendar.setup_step2_text")) + form)
    return (form + api + f'<h3>{escape(t("calendar.setup_week"))}</h3>' + page.text(t("calendar.setup_week_text")) + page.row(page.link(t("calendar.open_audience"), AUDIENCE, False)))


def main(plugin):
    t = plugin.t
    apple = (page.text(t("calendar.icloud_text")) + page.row(page.link(t("calendar.open_apple"), APPLE, False))
             + page.fields(HERE, t("calendar.connect_button"), [
                 ("user", t("calendar.apple_email"), "", False, ""), ("password", t("calendar.app_password"), "", True, ""),
                 ("server", t("calendar.server"), ICLOUD, False, "")], "caldav")
             + page.text(t("calendar.server_text")))
    notion = (page.text(t("calendar.notion_text")) + page.text(t("calendar.notion_token_text")) + page.row(page.link(t("calendar.open_notion"), TOKENS, False))
              + page.fields(HERE, t("calendar.connect_button"), [("token", t("calendar.token"), "", True, "")], "notion"))
    file = (page.text(t("calendar.file_text"))
            + f'<form method="post" action="{HERE}" enctype="multipart/form-data" class="row">{hidden("file")}'
              f'<input type="file" name="file" accept=".ics,text/calendar" required aria-label="{escape(t("calendar.file_title"))}">'
              f'<button class="primary">{escape(t("calendar.add_file"))}</button></form>')
    steps = [page.step("✓", t("calendar.your_calendars"), connected(plugin), True)] if plugin.accounts else []
    mac = page.text(t("calendar.mac_text")) + f'<form method="post" action="{HERE}">{hidden("mac")}<button class="primary">{escape(t("calendar.mac_button"))}</button></form>'
    here = plugin.on_mac() and not any(a["kind"] == "mac" for a in plugin.accounts)
    for kind, title, body in (*((("mac", t("calendar.mac_title"), mac),) if here else ()), ("google", "Google Calendar", google(plugin)), ("caldav", t("calendar.icloud_title"), apple),
                              ("notion", "Notion", notion), ("file", t("calendar.file_title"), file)):
        where, said = plugin.said
        steps.append(page.step("+", title, body + (page.text(said, "error") if where == kind else ""), False))
    return page.main(t("calendar.connect"), page.logo("calendar"), t("calendar.setup_lead"), steps, t("calendar.setup_foot"))

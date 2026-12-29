const { html, live: state = window.DashHub.state, registerWidget, run, Key, Empty, t, locale } = window.DashHub;

// The core icon set has no envelope, so the widget carries Remix Icon's mail-line glyph, drawn like the others.
const MAIL =
  "M3 3H21C21.5523 3 22 3.44772 22 4V20C22 20.5523 21.5523 21 21 21H3C2.44772 21 2 20.5523 2 20V4C2 3.44772 2.44772 3 3 3ZM20 7.23792L12.0718 14.338L4 7.21594V19H20V7.23792ZM4.51146 5L12.0619 11.662L19.501 5H4.51146Z";
const Envelope = ({ size = 24 }) => html`
  <svg class="icon mail-envelope" width=${size} height=${size} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
    <path d=${MAIL} />
  </svg>`;

const fmt = (n) => (n == null ? "–" : Number(n).toLocaleString(locale()));

function Unread({ w }) {
  const s = state.value.mail;
  if (!s) return html`<${Empty} icon="send" title=${t("mail.mail_is_off")} hint=${t("mail.turn_it_on")} />`;
  const all = s.accounts ?? [];
  if (!all.length) return html`<${Empty} icon="send" title=${t("mail.no_account_yet")} hint=${t("mail.add_an_account_hint")} />`;
  const accounts = w.account && w.account !== "all" ? all.filter((a) => String(a.n) === String(w.account)) : all;
  if (!accounts.length) return html`<${Empty} icon="send" title=${t("mail.account_not_set_up", { n: w.account })} hint=${t("mail.add_an_account_hint")} />`;
  const known = accounts.filter((a) => a.ok);
  const count = known.length ? known.reduce((sum, a) => sum + (a.unread ?? 0), 0) : null;
  const failed = accounts.some((a) => a.ok === false);
  const rows =
    accounts.length > 1
      ? accounts.map((a) => ({ key: a.n, name: a.label, unread: a.unread, error: a.error }))
      : (accounts[0].folders ?? []).length > 1
        ? accounts[0].folders.map((f) => ({ key: f.name, name: f.name, unread: f.unread, error: f.error }))
        : [];
  const label = count == null ? t("mail.unread_unknown") : t(count === 1 ? "mail.one_unread_check" : "mail.n_unread_check", { n: count });
  const title = accounts.length === 1 ? accounts[0].label : t("mail.unread");
  return html`
    <${Key} class=${`mail${count ? " has-mail" : ""}${failed ? " has-error" : ""}`} label=${label} onPress=${() => run(w, "mail.check")}>
      <div class="mail-in">
        <div class="mail-head">
          <span class="mail-icon"><${Envelope} size=${26} />${failed && html`<span class="mail-alert" aria-hidden="true"></span>`}</span>
          <span class="mail-count">${fmt(count)}</span>
          <span class="mail-title">${title}</span>
        </div>
        ${
          w.breakdown !== false &&
          rows.length > 0 &&
          html`
          <ul class="mail-list">
            ${rows.map(
              (r) => html`
              <li key=${r.key} class=${r.error ? "is-error" : r.unread ? "is-unread" : ""}>
                <span class="mail-name">${r.name}</span>
                <span class="mail-n">${r.error ? r.error : fmt(r.unread)}</span>
              </li>`
            )}
          </ul>`
        }
        ${rows.length === 0 && accounts[0].error && html`<p class="mail-error">${accounts[0].error}</p>`}
      </div>
    <//>`;
}

registerWidget("mail.unread", Unread);

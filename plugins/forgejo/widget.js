const { html, hooks, live: state = window.DashHub.state, editing, registerWidget, run, Key, Icon, Empty, openSheet, t, locale } = window.DashHub;

const DISC = { success: "check", failed: "x", running: "refresh", warning: "alert", skipped: "next" };
const CHECK = { s: "success", f: "failed", r: "running", w: "warning", k: "skipped" };
const STATUS = {
  success: "forgejo.status_success",
  failed: "forgejo.status_failed",
  running: "forgejo.status_running",
  warning: "forgejo.status_warning",
  skipped: "forgejo.status_skipped",
};
const KIND = { pull: "branch", issue: "target", commit: "pulse", repository: "folder" };

const count = (n) => (n == null ? "–" : n.toLocaleString(locale()));
const short = (path) => path.slice(path.lastIndexOf("/") + 1);
const small = (w) => w.w <= 2 || w.h <= 2;
const act = (w, name, params) => !editing.value && run(w, name, params);

const STEPS = [
  [60, "second"],
  [60, "minute"],
  [24, "hour"],
  [7, "day"],
  [4.35, "week"],
  [12, "month"],
  [Infinity, "year"],
];
let relative = {};
function ago(ts) {
  if (!ts) return "";
  if (relative.locale !== locale()) relative = { locale: locale(), format: new Intl.RelativeTimeFormat(locale(), { numeric: "auto", style: "short" }) };
  let n = Math.min(-1, ts - Date.now() / 1000);
  for (const [size, unit] of STEPS) {
    if (Math.abs(n) < size) return relative.format.format(Math.round(n), unit);
    n /= size;
  }
}

// Any state change of any extension redraws a widget. The list is only drawn again for its own data, or once a minute for the ages.
const useStill = (draw, deps) => hooks.useMemo(draw, [...deps, locale(), editing.value, Math.floor(Date.now() / 60000)]);

function Away({ s }) {
  return html`<${Empty} icon="forgejo" title=${t("forgejo.not_connected")} hint=${s?.problem && s.problem !== "setup" ? t("forgejo.look_in_settings") : t("forgejo.not_connected_hint")} />`;
}

function List({ title, extra, s, none, icon, children }) {
  if (icon && !children.length) return html`<${Empty} icon=${icon} title=${none} />`;
  return html`
    <section class="forgejo-section">
      <h3 class="forgejo-head">${title}<span class="forgejo-extra">${s.problem ? html`<${Icon} name="wifi-off" size=${14} /><span class="forgejo-stale">${t("forgejo.not_fresh")}</span>` : extra}</span></h3>
      ${children.length ? html`<ul>${children}</ul>` : html`<p class="forgejo-none">${none}</p>`}
    </section>`;
}

function Tail({ label, icon, onPress }) {
  return html`<button type="button" class="forgejo-tail" aria-label=${label} title=${label} onClick=${onPress}><${Icon} name=${icon} size=${20} /></button>`;
}

function useSure() {
  const [sure, setSure] = hooks.useState(false);
  hooks.useEffect(() => {
    if (!sure) return;
    const timer = setTimeout(() => setSure(false), 3000);
    return () => clearTimeout(timer);
  }, [sure]);
  return [sure, setSure];
}

function Cancel({ w, id }) {
  const [sure, setSure] = useSure();
  if (!sure) return html`<${Tail} label=${t("forgejo.cancel_short")} icon="stop" onPress=${() => !editing.value && setSure(true)} />`;
  return html`<button type="button" class="forgejo-tail forgejo-sure" onClick=${() => {
    setSure(false);
    act(w, "forgejo.control", { id, what: "cancel" });
  }}>${t("forgejo.sure")}</button>`;
}

function Clear({ w, n }) {
  const [sure, setSure] = useSure();
  return html`<button type="button" class=${`forgejo-clear${sure ? " forgejo-sure" : ""}`} aria-label=${sure ? undefined : t("forgejo.notes_read_short")} onClick=${() => {
    if (sure) act(w, "forgejo.notes_read");
    setSure(!sure && !editing.value);
  }}>
    ${sure ? t("forgejo.sure_all", { n: count(n) }) : html`<${Icon} name="check" size=${14} /><span>${t("forgejo.notes_read_short")}</span>`}</button>`;
}

const Disc = ({ status }) => html`<i class=${`forgejo-disc forgejo-${status}`} aria-hidden="true"><${Icon} name=${DISC[status]} size=${14} /></i>`;

const Track = ({ marks }) =>
  html`<span class=${`forgejo-track${marks.length > 6 ? " forgejo-many" : ""}`} aria-hidden="true">${[...marks].map((c, i) => html`<i key=${i} class=${`forgejo-${CHECK[c]}`}></i>`)}</span>`;

const where = (r) => `${r.job || t(STATUS[r.status])} · ${count(r.done)}/${count(r.total)}`;

function Repo({ w, r, s }) {
  const again = s.rerun && r.act && r.status === "failed",
    live = s.cancel && r.act && r.status === "running";
  return html`
    <li class=${`forgejo-item${again || live ? " forgejo-tailed" : ""}${r.status === "failed" ? " forgejo-broken" : ""}`}>
      <button type="button" class="forgejo-row" onClick=${() => act(w, "forgejo.open_item", { id: r.id })}
        aria-label=${`${r.repo}, ${r.ref}, ${t(STATUS[r.status])}. ${where(r)}`}>
        <${Disc} status=${r.status} />
        <span class="forgejo-name"><b>${short(r.repo)}</b><span class="forgejo-ref">${r.ref}</span></span>
        <span class="forgejo-time">${ago(r.time)}</span>
        <span class="forgejo-under">${r.marks && html`<${Track} marks=${r.marks} />`}<span class="forgejo-where">${where(r)}</span></span>
      </button>
      ${again && html`<${Tail} label=${t("forgejo.rerun_short")} icon="refresh" onPress=${() => act(w, "forgejo.control", { id: r.id, what: "rerun" })} />`}
      ${live && html`<${Cancel} w=${w} id=${r.id} />`}
    </li>`;
}

const picks = (w) =>
  (Array.isArray(w.repos) ? w.repos : [])
    .map((p) =>
      String(p?.value ?? p)
        .replace(/\/+$|\.git$/g, "")
        .split("/")
        .slice(0, /^https?:/.test(p?.value ?? p) ? undefined : 2)
        .slice(-2)
        .join("/")
        .toLowerCase()
    )
    .filter(Boolean);

function chosen(w, rows) {
  const picked = picks(w);
  return rows.filter((r) => (picked.length ? picked.includes(r.id) : r.auto));
}

function RepoList({ w }) {
  const s = state.value.forgejo,
    all = state.value.forgejo_ci ?? [];
  return useStill(() => {
    const mine = chosen(w, all),
      rows = w.failing_only ? mine.filter((r) => r.status === "failed") : mine;
    const red = mine.filter((r) => r.status === "failed").length;
    return html`<${List} title=${t("forgejo.ci_widget")} s=${s} none=${t(mine.length ? "forgejo.all_pass" : "forgejo.no_ci")}
      icon=${mine.length ? "check" : "forgejo"} extra=${red ? html`<b class="forgejo-red">${t("forgejo.n_failed", { n: count(red) })}</b>` : ""}>
      ${rows.map((r) => html`<${Repo} key=${r.id} w=${w} r=${r} s=${s} />`)}<//>`;
  }, [w, all, s.rerun, s.cancel, s.problem]);
}

function RepoKey({ w }) {
  const rows = chosen(w, state.value.forgejo_ci ?? []);
  const worst = rows[0],
    failed = rows.filter((r) => r.status === "failed").length,
    live = rows.filter((r) => r.status === "running").length;
  const one = rows.length === 1,
    status = worst?.status ?? "skipped";
  const text = !worst
    ? t("forgejo.no_ci")
    : one
      ? short(worst.repo)
      : failed
        ? t("forgejo.n_failed", { n: count(failed) })
        : live
          ? t("forgejo.n_running", { n: count(live) })
          : status === "warning"
            ? t(STATUS.warning)
            : t("forgejo.all_pass");
  const under = one ? worst.job || worst.ref : failed === 1 || status === "warning" ? short(worst.repo) : "";
  return html`
    <${Key} class="forgejo-key" label=${`${text} ${under}`} onPress=${() => openSheet(Sheet, { w, body: RepoList })}>
      <${Disc} status=${status} /><span class="forgejo-key-text">${text}</span>${under && html`<span class="forgejo-key-under">${under}</span>`}
    <//>`;
}

function Pull({ w, m, mine }) {
  const chip = m.draft ? "draft" : m.stuck ? "stuck" : "",
    [path, number] = m.id.split("#");
  return html`
    <li class="forgejo-item">
      <button type="button" class="forgejo-row" onClick=${() => act(w, "forgejo.open_item", { id: m.id })}>
        ${mine && m.ci ? html`<${Disc} status=${m.ci} />` : html`<i class="forgejo-disc" aria-hidden="true"><${Icon} name=${mine ? "branch" : "eye"} size=${14} /></i>`}
        <span class="forgejo-title">${m.title}</span>
        <span class="forgejo-under"><span class="forgejo-where">${short(path)} #${number}${!mine && m.author ? ` · ${m.author}` : ""} · ${ago(m.updated)}</span>
          ${chip && html`<span class=${`forgejo-chip forgejo-chip-${chip}`}>${t(`forgejo.${chip}`)}</span>`}</span>
      </button>
    </li>`;
}

function PullList({ w }) {
  const s = state.value.forgejo,
    all = state.value.forgejo_pulls;
  return useStill(() => {
    const part = (name, title, total, none) => html`<${List} key=${name} title=${t(title)} s=${s} extra=${total ? count(total) : ""} none=${t(none)}>
      ${(all?.[name] ?? []).filter((m) => w.drafts !== false || !m.draft).map((m) => html`<${Pull} key=${m.id} w=${w} m=${m} mine=${name === "mine"} />`)}<//>`;
    return html`<div>
      ${w.show !== "mine" && part("review", "forgejo.section_review", s.to_review, "forgejo.nothing_to_review")}
      ${w.show !== "review" && part("mine", "forgejo.section_mine", s.mine, "forgejo.nothing_open")}</div>`;
  }, [w, all, s.to_review, s.mine, s.problem]);
}

function CountKey({ w, icon, n, text, body, hot }) {
  return html`
    <${Key} class="forgejo-key" label=${`${count(n)} ${text}`} onPress=${() => openSheet(Sheet, { w, body })}>
      <span class=${`forgejo-big${hot && n ? " forgejo-hot" : ""}`}><${Icon} name=${icon} size=${20} /><b data-fit>${count(n)}</b></span><span class="forgejo-key-under">${text}</span>
    <//>`;
}

const PullKey = ({ w }) =>
  w.show === "mine"
    ? html`<${CountKey} w=${w} icon="branch" n=${state.value.forgejo.mine} text=${t("forgejo.section_mine")} body=${PullList} />`
    : html`<${CountKey} w=${w} icon="eye" n=${state.value.forgejo.to_review} text=${t("forgejo.section_review")} body=${PullList} hot=${true} />`;

function Note({ w, n, mark }) {
  return html`
    <li class=${`forgejo-item${mark ? " forgejo-tailed" : ""}`}>
      <button type="button" class="forgejo-row" disabled=${!n.link} onClick=${() => act(w, "forgejo.open_item", { id: n.id })}>
        <i class="forgejo-disc" aria-hidden="true"><${Icon} name=${KIND[n.kind]} size=${14} /></i>
        <span class="forgejo-title">${n.title}</span>
        <span class="forgejo-under"><span class="forgejo-where">${[short(n.repo), ago(n.time)].filter(Boolean).join(" · ")}</span></span>
      </button>
      ${mark && html`<${Tail} label=${t("forgejo.note_read")} icon="check" onPress=${() => act(w, "forgejo.note_read", { id: n.id })} />`}
    </li>`;
}

function NoteList({ w }) {
  const s = state.value.forgejo,
    all = state.value.forgejo_inbox ?? [];
  return useStill(
    () => html`<${List} title=${t("forgejo.inbox_widget")} s=${s} icon="check" none=${t("forgejo.inbox_empty")} extra=${
      s.unread > 0 &&
      html`${count(s.unread)}
      ${s.mark && html`<${Clear} w=${w} n=${s.unread} />`}`
    }>
      ${all.map((n) => html`<${Note} key=${n.id} w=${w} n=${n} mark=${s.mark} />`)}<//>`,
    [w, all, s.unread, s.mark, s.problem]
  );
}

const NoteKey = ({ w }) => html`<${CountKey} w=${w} icon="bell" n=${state.value.forgejo.unread} text=${t("forgejo.inbox_widget")} body=${NoteList} hot=${true} />`;

function due(day) {
  const at = new Date(`${day}T00:00`),
    late = at < new Date().setHours(0, 0, 0, 0);
  return { late, text: late ? t("forgejo.late") : t("forgejo.due", { date: at.toLocaleDateString(locale(), { day: "numeric", month: "short" }) }) };
}

function Issue({ w, i }) {
  const by = i.due && due(i.due),
    [path, number] = i.id.split("#");
  return html`
    <li class="forgejo-item">
      <button type="button" class="forgejo-row" onClick=${() => act(w, "forgejo.open_item", { id: i.id })}>
        <i class="forgejo-disc" aria-hidden="true"><${Icon} name="target" size=${14} /></i>
        <span class="forgejo-title">${i.title}</span>
        <span class="forgejo-under"><span class="forgejo-where">${short(path)} #${number} · ${ago(i.updated)}</span>
          ${by && html`<span class=${`forgejo-chip${by.late ? " forgejo-chip-stuck" : ""}`}>${by.text}</span>`}</span>
      </button>
    </li>`;
}

function IssueList({ w }) {
  const s = state.value.forgejo,
    all = state.value.forgejo_issues ?? [];
  return useStill(
    () => html`<${List} title=${t("forgejo.issues_widget")} s=${s} icon="target" none=${t("forgejo.issues_empty")} extra=${s.issues ? count(s.issues) : ""}>
      ${all.map((i) => html`<${Issue} key=${i.id} w=${w} i=${i} />`)}<//>`,
    [w, all, s.issues, s.problem]
  );
}

const IssueKey = ({ w }) => html`<${CountKey} w=${w} icon="target" n=${state.value.forgejo.issues} text=${t("forgejo.issues_widget")} body=${IssueList} />`;

const Sheet = ({ w, body: Body }) => html`<div class="sheet-body forgejo-sheet">${state.value.forgejo ? html`<${Body} w=${w} />` : ""}</div>`;

const widget =
  (Body, Small) =>
  ({ w }) => {
    const s = state.value.forgejo;
    if (!s?.connected) return html`<${Away} s=${s} />`;
    return small(w) ? html`<${Small} w=${w} />` : html`<div class="forgejo-list"><${Body} w=${w} /></div>`;
  };

registerWidget("forgejo.ci", widget(RepoList, RepoKey));
registerWidget("forgejo.pulls", widget(PullList, PullKey));
registerWidget("forgejo.inbox", widget(NoteList, NoteKey));
registerWidget("forgejo.issues", widget(IssueList, IssueKey));

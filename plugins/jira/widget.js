const { html, live: state = window.DashHub.state, editing, registerWidget, run, Key, Icon, Empty, openSheet, closeSheet, hooks, t, locale, now } = window.DashHub;

const BUILT_IN = ["mine", "due", "reported", "watching", "finished"];

const plain = (n, more) => n.toLocaleString(locale()) + (more ? "+" : "");
const relative = (n) => new Intl.RelativeTimeFormat(locale(), { numeric: "auto" }).format(n, "day");
const days = (n, unitDisplay) => new Intl.NumberFormat(locale(), { style: "unit", unit: "day", unitDisplay }).format(n);

function until(due) {
  const [y, m, d] = due.split("-").map(Number);
  return Math.round((new Date(y, m - 1, d) - new Date(now() * 1000).setHours(0, 0, 0, 0)) / 864e5);
}

const Ring = ({ kind }) => html`<i class="jira-ring" data-k=${kind} aria-hidden="true"></i>`;

function Priority({ level }) {
  if (!level) return null;
  return html`<svg class=${`jira-prio${level > 3 ? " top" : ""}`} viewBox="0 0 14 12" width="14" height="12" aria-hidden="true">
    ${
      level > 3
        ? html`<path d="M2 0h10a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H2a2 2 0 0 1-2-2V2a2 2 0 0 1 2-2zm4 2v5h2V2zm0 6v2h2V8z" fill-rule="evenodd" />`
        : [0, 1, 2].map((i) => html`<rect x=${i * 5} y=${8 - i * 4} width="3.5" height=${4 + i * 4} rx="1" opacity=${i < level ? 1 : 0.28} />`)
    }
  </svg>`;
}

function Row({ w, i, lead }) {
  const left = i.due ? until(i.due) : null;
  return html`<li><button type="button" class=${`jira-row${lead ? " lead" : ""}`} aria-label=${[i.key, i.title, i.status].join(", ")}
    onClick=${() => !editing.value && openSheet(IssueSheet, { w, i })}>
    <${Ring} kind=${i.kind} />
    <span class="jira-title">${i.title}</span>
    <${Priority} level=${i.prio} />
    <span class="jira-sub"><b>${i.key}</b>${left != null && html`<em class=${left < 0 ? "late" : left ? "" : "soon"}>${t("jira.due", { when: relative(left) })}</em>`}<span>${[i.status, i.who].filter(Boolean).join(" · ")}</span></span>
  </button></li>`;
}

const Rows = ({ w, issues, lead }) =>
  html`<ul class="jira-rows">${issues.map((i, n) => html`<${Row} key=${i.key} w=${w} i=${i} lead=${lead && !n && i.kind === "doing"} />`)}</ul>`;

function IssueSheet({ w, i }) {
  const [moves, setMoves] = hooks.useState(null);
  hooks.useEffect(() => {
    const abort = new AbortController();
    fetch(`/p/jira/moves?issue=${encodeURIComponent(i.key)}`, { signal: abort.signal })
      .then((r) => (r.ok ? r.json() : []))
      .then(setMoves, () => abort.signal.aborted || setMoves([]));
    return () => abort.abort();
  }, [i.key]);
  const act = (action, params) => {
    run(w, action, { issue: i.key, ...params });
    closeSheet();
  };
  const open = () => act("jira.open", { page: "issue" });
  return html`<div class="sheet-body jira-sheet">
    <h2 class="sheet-title">${i.title}</h2>
    <p class="sheet-sub jira-facts"><${Ring} kind=${i.kind} />${[i.key, i.status, i.due && t("jira.due", { when: relative(until(i.due)) }), i.who].filter(Boolean).join(" · ")}<${Priority} level=${i.prio} /></p>
    <div class="jira-scroll">
      <h3 class="jira-head">${t("jira.move_to")}</h3>
      ${
        !moves
          ? html`<p class="jira-none">${t("jira.loading")}</p>`
          : moves.length
            ? html`<div class="jira-acts">${moves.map(
                (m) => html`
        <button type="button" key=${m.value} class="jira-act" onClick=${() => (m.form ? open() : act("jira.move", { status: m.value }))}>
          <${Ring} kind=${m.kind} /><span>${m.label}</span>${m.form && html`<${Icon} name="external" size=${16} />`}</button>`
              )}</div>`
            : html`<p class="jira-none">${t("jira.no_moves")}</p>`
      }
    </div>
    <div class="jira-acts">
      <button type="button" class="jira-act main" onClick=${open}><${Icon} name="external" size=${18} /><span>${t("jira.open_on_pc")}</span></button>
      ${!i.me && html`<button type="button" class="jira-act" onClick=${() => act("jira.assign")}><${Icon} name="user-follow" size=${18} /><span>${t("jira.assign")}</span></button>`}
    </div>
  </div>`;
}

const off = () => html`<${Empty} icon="jira" title=${t("jira.not_connected")} hint=${t("jira.not_connected_hint")} />`;
const failed = (s) => html`<${Empty} icon="alert" title=${t(`jira.error_${s.error}`)} hint=${s.detail || t("jira.error_hint")} />`;
const waiting = () => html`<${Empty} icon="jira" title=${t("jira.loading")} />`;
const naming = (w) => (BUILT_IN.includes(w.source || "mine") ? t(`jira.source_${w.source || "mine"}`) : w.source_label || w.source);

const listOf = (w) => state.value.jira_lists?.[w.source || "mine"];

function ListBody({ w }) {
  const s = listOf(w);
  if (!s) return waiting();
  if (s.error) return failed(s);
  return html`<div class="jira-top"><b class="jira-num" data-fit="0.6">${plain(s.count, s.more)}</b><span class="jira-name">${naming(w)}</span>
      ${s.late > 0 && html`<span class="jira-late">${t("jira.n_late", { n: plain(s.late) })}</span>`}</div>
    <div class="jira-scroll">${s.issues.length ? html`<${Rows} w=${w} issues=${s.issues} lead=${true} />` : html`<p class="jira-none">${t("jira.nothing")}</p>`}</div>`;
}

const ListSheet = ({ w }) => html`<div class="sheet-body jira-sheet"><${ListBody} w=${w} /></div>`;

function Issues({ w }) {
  if (!state.value.jira?.connected) return off();
  if (w.w > 2 && w.h > 2) return html`<div class="jira"><${ListBody} w=${w} /></div>`;
  const s = listOf(w);
  if (!s) return waiting();
  if (s.error) return failed(s);
  const first = s.issues[0];
  return html`<${Key} class="jira-small" label=${`${naming(w)}: ${plain(s.count, s.more)}`} onPress=${() => openSheet(ListSheet, { w })}>
    <span class="jira-big"><${Icon} name="jira" size=${18} /><b data-fit>${plain(s.count, s.more)}</b><small class=${s.late ? "late" : ""}>${s.late ? t("jira.n_late", { n: plain(s.late) }) : naming(w)}</small></span>
    ${first && html`<span class="jira-beside"><b>${first.key}</b>${first.title}</span>`}
  <//>`;
}

function Track({ s }) {
  const at = s.start && s.end > s.start ? Math.min(100, Math.max(0, ((now() - s.start) / (s.end - s.start)) * 100)) : null;
  return html`<div class="jira-track" role="img" aria-label=${t("jira.progress", { done: s.done, doing: s.doing, todo: s.todo })}>
    <span>${["done", "doing", "todo"].map((k) => s[k] > 0 && html`<i key=${k} data-k=${k} style=${{ flexGrow: s[k] }}></i>`)}</span>
    ${at != null && html`<u style=${{ left: `${at}%` }}></u>`}
  </div>`;
}

const leftOf = (s) => (s.end ? Math.ceil((s.end - now()) / 86400) : null);

function SprintBody({ w }) {
  const s = state.value.jira_sprints?.[w.board];
  if (!w.board) return html`<${Empty} icon="flag" title=${t("jira.pick_a_board")} hint=${t("jira.board_help")} />`;
  if (!s) return waiting();
  if (s.error) return failed(s);
  const left = leftOf(s),
    issues = w.mine ? s.issues.filter((i) => i.me) : s.issues;
  return html`<div class="jira-top"><span class="jira-name strong">${s.name}</span>
      ${left != null && html`<span class=${`jira-left${left < 0 ? " late" : ""}`}>${left < 0 ? t("jira.ended", { when: relative(left) }) : t("jira.time_left", { time: days(left, "long") })}</span>`}</div>
    <${Track} s=${s} />
    <div class="jira-legend">${["done", "doing", "todo"].map((k) => html`<span key=${k}><${Ring} kind=${k} /><b>${plain(s[k], s.more)}</b><span>${t(`jira.kind_${k}`)}</span></span>`)}</div>
    ${s.goal && html`<p class="jira-goal">${s.goal}</p>`}
    <div class="jira-scroll">${issues.length ? html`<${Rows} w=${w} issues=${issues} />` : html`<p class="jira-none">${t(s.sprint ? "jira.nothing" : "jira.no_sprint")}</p>`}</div>`;
}

const SprintSheet = ({ w }) => html`<div class="sheet-body jira-sheet"><${SprintBody} w=${w} /></div>`;

function Sprint({ w }) {
  if (!state.value.jira?.connected) return off();
  const s = state.value.jira_sprints?.[w.board];
  if (!s || s.error || (w.w > 2 && w.h > 2)) return html`<div class="jira"><${SprintBody} w=${w} /></div>`;
  const left = leftOf(s),
    share = s.count ? Math.round((s.done / s.count) * 100) : 0;
  const percent = (share / 100).toLocaleString(locale(), { style: "percent" });
  return html`<${Key} class="jira-small" label=${`${s.name}: ${percent}`} onPress=${() => openSheet(SprintSheet, { w })}>
    <span class="jira-big"><${Icon} name="jira" size=${18} /><b data-fit class=${left != null && left < 0 ? "late" : ""}>${left == null ? percent : days(left, "narrow")}</b>
      <small>${left == null ? s.name : t("jira.percent_done", { percent })}</small><${Track} s=${s} /></span>
    <span class="jira-beside"><b>${s.board}</b>${s.name}</span>
  <//>`;
}

registerWidget("jira.issues", Issues);
registerWidget("jira.sprint", Sprint);

const { html, live: state = window.DashHub.state, editing, registerWidget, run, Key, Icon, Empty, openSheet, closeSheet, hooks, t, locale, now } = window.DashHub;

const BUILT_IN = ["mine", "due", "created", "following", "finished"];
const PRIORITY = [
  [1, 4],
  [2, 3],
  [3, 2],
  [4, 1],
  [0, 0],
];

const plain = (n, more) => n.toLocaleString(locale()) + (more ? "+" : "");
const relative = (n) => new Intl.RelativeTimeFormat(locale(), { numeric: "auto" }).format(n, "day");
const days = (n, unitDisplay) => new Intl.NumberFormat(locale(), { style: "unit", unit: "day", unitDisplay }).format(n);

function until(due) {
  const [y, m, d] = due.split("-").map(Number);
  return Math.round((new Date(y, m - 1, d) - new Date(now() * 1000).setHours(0, 0, 0, 0)) / 864e5);
}

const Ring = ({ kind }) => html`<i class="linear-ring" data-k=${kind} aria-hidden="true"></i>`;

function Priority({ level }) {
  if (!level) return null;
  return html`<svg class=${`linear-prio${level > 3 ? " top" : ""}`} viewBox="0 0 14 12" width="14" height="12" aria-hidden="true">
    ${
      level > 3
        ? html`<path d="M2 0h10a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H2a2 2 0 0 1-2-2V2a2 2 0 0 1 2-2zm4 2v5h2V2zm0 6v2h2V8z" fill-rule="evenodd" />`
        : [0, 1, 2].map((i) => html`<rect x=${i * 5} y=${8 - i * 4} width="3.5" height=${4 + i * 4} rx="1" opacity=${i < level ? 1 : 0.28} />`)
    }
  </svg>`;
}

function Row({ w, i, lead }) {
  const left = i.due ? until(i.due) : null;
  return html`<li><button type="button" class=${`linear-row${lead ? " lead" : ""}`} aria-label=${[i.key, i.title, i.status].join(", ")}
    onClick=${() => !editing.value && openSheet(IssueSheet, { w, i })}>
    <${Ring} kind=${i.kind} />
    <span class="linear-title">${i.title}</span>
    <${Priority} level=${i.prio} />
    <span class="linear-sub"><b>${i.key}</b>${left != null && html`<em class=${left < 0 ? "late" : left ? "" : "soon"}>${t("linear.due", { when: relative(left) })}</em>`}<span>${[i.status, i.who].filter(Boolean).join(" · ")}</span></span>
  </button></li>`;
}

const Rows = ({ w, issues, lead }) =>
  html`<ul class="linear-rows">${issues.map((i, n) => html`<${Row} key=${i.key} w=${w} i=${i} lead=${lead && !n && i.kind === "doing"} />`)}</ul>`;

function IssueSheet({ w, i }) {
  const [moves, setMoves] = hooks.useState(null);
  hooks.useEffect(() => {
    const abort = new AbortController();
    fetch(`/p/linear/states?issue=${encodeURIComponent(i.key)}`, { signal: abort.signal })
      .then((r) => (r.ok ? r.json() : []))
      .then(setMoves, () => abort.signal.aborted || setMoves([]));
    return () => abort.abort();
  }, [i.key]);
  const act = (action, params) => {
    run(w, action, { issue: i.key, ...params });
    closeSheet();
  };
  const open = () => act("linear.open", { page: "issue" });
  return html`<div class="sheet-body linear-sheet">
    <h2 class="sheet-title">${i.title}</h2>
    <p class="sheet-sub linear-facts"><${Ring} kind=${i.kind} />${[i.key, i.status, i.due && t("linear.due", { when: relative(until(i.due)) }), i.who].filter(Boolean).join(" · ")}<${Priority} level=${i.prio} /></p>
    <div class="linear-scroll">
      <h3 class="linear-head">${t("linear.move_to")}</h3>
      ${
        !moves
          ? html`<p class="linear-none">${t("linear.loading")}</p>`
          : moves.length
            ? html`<div class="linear-acts">${moves.map(
                (m) => html`
        <button type="button" key=${m.value} class=${`linear-act${m.value === i.status ? " on" : ""}`} aria-pressed=${m.value === i.status}
          onClick=${() => act("linear.move", { status: m.value })}><${Ring} kind=${m.kind} /><span>${m.label}</span></button>`
              )}</div>`
            : html`<p class="linear-none">${t("linear.no_moves")}</p>`
      }
      <h3 class="linear-head">${t("linear.priority_value")}</h3>
      <div class="linear-acts tight">${PRIORITY.map(
        ([value, level]) => html`
        <button type="button" key=${value} class=${`linear-act${level === (i.prio || 0) ? " on" : ""}`} aria-pressed=${level === (i.prio || 0)}
          onClick=${() => act("linear.priority", { priority: String(value) })}><${Priority} level=${level} /><span>${t(`linear.prio_${level}`)}</span></button>`
      )}</div>
    </div>
    <div class="linear-acts">
      <button type="button" class="linear-act main" onClick=${open}><${Icon} name="external" size=${18} /><span>${t("linear.open_on_pc")}</span></button>
      ${!i.me && html`<button type="button" class="linear-act" onClick=${() => act("linear.assign")}><${Icon} name="user-follow" size=${18} /><span>${t("linear.assign")}</span></button>`}
    </div>
  </div>`;
}

const off = () => html`<${Empty} icon="linear" title=${t("linear.not_connected")} hint=${t("linear.not_connected_hint")} />`;
const failed = (s) => html`<${Empty} icon="alert" title=${t(`linear.error_${s.error}`)} hint=${s.detail || t("linear.error_hint")} />`;
const waiting = () => html`<${Empty} icon="linear" title=${t("linear.loading")} />`;
const naming = (w) => (BUILT_IN.includes(w.source || "mine") ? t(`linear.source_${w.source || "mine"}`) : w.source_label || w.source);

const listOf = (w) => state.value.linear_lists?.[w.source || "mine"];

function ListBody({ w }) {
  const s = listOf(w);
  if (!s) return waiting();
  if (s.error) return failed(s);
  return html`<div class="linear-top"><b class="linear-num" data-fit="0.6">${plain(s.count, s.more)}</b><span class="linear-name">${naming(w)}</span>
      ${s.late > 0 && html`<span class="linear-late">${t("linear.n_late", { n: plain(s.late) })}</span>`}</div>
    <div class="linear-scroll">${s.issues.length ? html`<${Rows} w=${w} issues=${s.issues} lead=${true} />` : html`<p class="linear-none">${t("linear.nothing")}</p>`}</div>`;
}

const ListSheet = ({ w }) => html`<div class="sheet-body linear-sheet"><${ListBody} w=${w} /></div>`;

function Issues({ w }) {
  if (!state.value.linear?.connected) return off();
  if (w.w > 2 && w.h > 2) return html`<div class="linear"><${ListBody} w=${w} /></div>`;
  const s = listOf(w);
  if (!s) return waiting();
  if (s.error) return failed(s);
  const first = s.issues[0];
  return html`<${Key} class="linear-small" label=${`${naming(w)}: ${plain(s.count, s.more)}`} onPress=${() => openSheet(ListSheet, { w })}>
    <span class="linear-big"><${Icon} name="linear" size=${18} /><b data-fit>${plain(s.count, s.more)}</b><small class=${s.late ? "late" : ""}>${s.late ? t("linear.n_late", { n: plain(s.late) }) : naming(w)}</small></span>
    ${first && html`<span class="linear-beside"><b>${first.key}</b>${first.title}</span>`}
  <//>`;
}

function Track({ s }) {
  const at = s.start && s.end > s.start ? Math.min(100, Math.max(0, ((now() - s.start) / (s.end - s.start)) * 100)) : null;
  return html`<div class="linear-track" role="img" aria-label=${t("linear.progress", { done: s.done, doing: s.doing, todo: s.todo })}>
    <span>${["done", "doing", "todo"].map((k) => s[k] > 0 && html`<i key=${k} data-k=${k} style=${{ flexGrow: s[k] }}></i>`)}</span>
    ${at != null && html`<u style=${{ left: `${at}%` }}></u>`}
  </div>`;
}

const nameOf = (s) => s.name || t("linear.cycle_n", { n: s.number });
const leftOf = (s) => (s.end ? Math.ceil((s.end - now()) / 86400) : null);

function CycleBody({ w }) {
  const s = state.value.linear_cycles?.[w.team || ""];
  if (!s) return waiting();
  if (s.error === "none") return html`<${Empty} icon="repeat" title=${t("linear.no_cycle")} hint=${s.team || t("linear.no_cycle_hint")} />`;
  if (s.error) return failed(s);
  const left = leftOf(s),
    issues = w.mine ? s.issues.filter((i) => i.me) : s.issues;
  return html`<div class="linear-top"><span class="linear-name strong">${nameOf(s)}<small>${s.team}</small></span>
      ${left != null && html`<span class=${`linear-left${left < 0 ? " late" : ""}`}>${left < 0 ? t("linear.ended", { when: relative(left) }) : t("linear.time_left", { time: days(left, "long") })}</span>`}</div>
    <${Track} s=${s} />
    <div class="linear-legend">${["done", "doing", "todo"].map((k) => html`<span key=${k}><${Ring} kind=${k} /><b>${plain(s[k], s.more)}</b><span>${t(`linear.kind_${k}`)}</span></span>`)}</div>
    <div class="linear-scroll">${issues.length ? html`<${Rows} w=${w} issues=${issues} />` : html`<p class="linear-none">${t("linear.nothing")}</p>`}</div>`;
}

const CycleSheet = ({ w }) => html`<div class="sheet-body linear-sheet"><${CycleBody} w=${w} /></div>`;

function Cycle({ w }) {
  if (!state.value.linear?.connected) return off();
  const s = state.value.linear_cycles?.[w.team || ""];
  if (!s || s.error || (w.w > 2 && w.h > 2)) return html`<div class="linear"><${CycleBody} w=${w} /></div>`;
  const left = leftOf(s),
    share = s.count ? Math.round((s.done / s.count) * 100) : 0;
  const percent = (share / 100).toLocaleString(locale(), { style: "percent" });
  return html`<${Key} class="linear-small" label=${`${nameOf(s)}: ${percent}`} onPress=${() => openSheet(CycleSheet, { w })}>
    <span class="linear-big"><${Icon} name="linear" size=${18} /><b data-fit class=${left != null && left < 0 ? "late" : ""}>${left == null ? percent : days(left, "narrow")}</b>
      <small>${left == null ? nameOf(s) : t("linear.percent_done", { percent })}</small><${Track} s=${s} /></span>
    <span class="linear-beside"><b>${s.team}</b>${nameOf(s)}</span>
  <//>`;
}

const CATEGORY = { assignments: "user-follow", mentions: "chat", commentsAndReplies: "chat", statusChanges: "refresh", reviews: "eye", reactions: "heart", reminders: "clock" };

function ago(at) {
  const minutes = Math.round((at - now()) / 60);
  const [n, unit] = minutes > -60 ? [minutes, "minute"] : minutes > -1440 ? [minutes / 60, "hour"] : [minutes / 1440, "day"];
  return new Intl.RelativeTimeFormat(locale(), { numeric: "auto", style: "short" }).format(Math.min(0, Math.round(n)), unit);
}

function InboxBody({ w }) {
  const s = state.value.linear,
    all = state.value.linear_inbox ?? [],
    notes = w.unread ? all.filter((n) => n.unread) : all;
  return html`<div class="linear-top"><b class="linear-num" data-fit="0.6">${plain(s.unread, s.unread_more)}</b><span class="linear-name">${t("linear.unread")}</span>
      ${s.unread > 0 && html`<button type="button" class="linear-all" onClick=${() => !editing.value && run(w, "linear.read_all")}>${t("linear.read_all")}</button>`}</div>
    <div class="linear-scroll">${
      notes.length
        ? html`<ul class="linear-rows">${notes.map(
            (n) => html`<li key=${n.id} class=${n.unread ? "linear-new" : "linear-seen"}>
      <button type="button" class="linear-row" onClick=${() => !editing.value && run(w, "linear.open", { page: "note", note: n.id })}>
        <${Icon} name=${CATEGORY[n.cat] ?? "bell"} size=${16} />
        <span class="linear-title">${n.title || n.who}</span>
        <span class="linear-sub">${n.key && html`<b>${n.key}</b>`}<span>${[CATEGORY[n.cat] && t(`linear.cat_${n.cat.toLowerCase()}`), n.title && n.who, n.at && ago(n.at)].filter(Boolean).join(" · ")}</span></span>
      </button>
      ${
        n.unread &&
        html`<button type="button" class="linear-read" aria-label=${t("linear.read")} title=${t("linear.read")}
        onClick=${() => !editing.value && run(w, "linear.read", { note: n.id })}><${Icon} name="check" size=${18} /></button>`
      }
    </li>`
          )}</ul>`
        : html`<p class="linear-none">${t("linear.inbox_empty")}</p>`
    }</div>`;
}

const InboxSheet = ({ w }) => html`<div class="sheet-body linear-sheet"><${InboxBody} w=${w} /></div>`;

function Inbox({ w }) {
  const s = state.value.linear;
  if (!s?.connected) return off();
  if (w.w > 2 && w.h > 2) return html`<div class="linear"><${InboxBody} w=${w} /></div>`;
  const first = state.value.linear_inbox?.find((n) => n.unread);
  return html`<${Key} class="linear-small" label=${`${t("linear.unread")}: ${plain(s.unread, s.unread_more)}`} onPress=${() => openSheet(InboxSheet, { w })}>
    <span class="linear-big"><${Icon} name="linear" size=${18} /><b data-fit>${plain(s.unread, s.unread_more)}</b><small>${t("linear.unread")}</small></span>
    ${first && html`<span class="linear-beside"><b>${first.key || first.who}</b>${first.title}</span>`}
  <//>`;
}

registerWidget("linear.issues", Issues);
registerWidget("linear.cycle", Cycle);
registerWidget("linear.inbox", Inbox);

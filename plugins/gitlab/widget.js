const { html, hooks, live: state = window.DashHub.state, editing, registerWidget, run, Key, Icon, Empty, openSheet, t, locale } = window.DashHub;

const DISC = { success: "check", failed: "x", running: "refresh", pending: "timer", manual: "play", canceled: "stop", skipped: "next" };
const STAGE = { s: "success", f: "failed", r: "running", m: "manual" };
const STATUS = {
  success: "gitlab.status_success",
  failed: "gitlab.status_failed",
  running: "gitlab.status_running",
  pending: "gitlab.status_pending",
  manual: "gitlab.status_manual",
  canceled: "gitlab.status_canceled",
  skipped: "gitlab.status_skipped",
};
const MERGE = {
  ready: "gitlab.merge_ready",
  conflict: "gitlab.merge_conflict",
  rebase: "gitlab.merge_rebase",
  changes: "gitlab.merge_changes",
  threads: "gitlab.merge_threads",
  approval: "gitlab.merge_approval",
  draft: "gitlab.merge_draft",
};
const ASK = {
  assigned: ["user", "gitlab.ask_assigned"],
  review: ["eye", "gitlab.ask_review"],
  mention: ["chat", "gitlab.ask_mention"],
  failed: ["alert", "gitlab.ask_failed"],
  approval: ["check", "gitlab.ask_approval"],
  unmergeable: ["alert", "gitlab.ask_unmergeable"],
  reviewed: ["eye", "gitlab.ask_reviewed"],
  approved: ["check", "gitlab.ask_approved"],
  changes: ["edit", "gitlab.ask_changes"],
  added: ["bell", "gitlab.ask_added"],
  key: ["key", "gitlab.ask_key"],
  other: ["bell", "gitlab.ask_other"],
};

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
  return html`<${Empty} icon="gitlab" title=${t("gitlab.not_connected")} hint=${s?.problem && s.problem !== "setup" ? t("gitlab.look_in_settings") : t("gitlab.not_connected_hint")} />`;
}

function List({ title, extra, s, none, icon, children }) {
  if (icon && !children.length) return html`<${Empty} icon=${icon} title=${none} />`;
  return html`
    <section class="gitlab-section">
      <h3 class="gitlab-head">${title}<span class="gitlab-extra">${s.problem ? html`<${Icon} name="wifi-off" size=${14} /><span class="gitlab-stale">${t("gitlab.not_fresh")}</span>` : extra}</span></h3>
      ${children.length ? html`<ul>${children}</ul>` : html`<p class="gitlab-none">${none}</p>`}
    </section>`;
}

function Tail({ label, icon, onPress }) {
  return html`<button type="button" class="gitlab-tail" aria-label=${label} title=${label} onClick=${onPress}><${Icon} name=${icon} size=${20} /></button>`;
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
  if (!sure) return html`<${Tail} label=${t("gitlab.cancel_short")} icon="stop" onPress=${() => !editing.value && setSure(true)} />`;
  return html`<button type="button" class="gitlab-tail gitlab-sure" onClick=${() => {
    setSure(false);
    act(w, "gitlab.control", { id, what: "cancel" });
  }}>${t("gitlab.sure")}</button>`;
}

function Clear({ w, n }) {
  const [sure, setSure] = useSure();
  return html`<button type="button" class=${`gitlab-clear${sure ? " gitlab-sure" : ""}`} onClick=${() => {
    if (sure) act(w, "gitlab.todos_done");
    setSure(!sure && !editing.value);
  }}>
    ${sure ? t("gitlab.sure_all", { n: count(n) }) : html`<${Icon} name="check" size=${14} />${t("gitlab.todos_done_short")}`}</button>`;
}

const Disc = ({ status }) => html`<i class=${`gitlab-disc gitlab-${status}`} aria-hidden="true"><${Icon} name=${DISC[status] ?? "timer"} size=${14} /></i>`;

const Track = ({ stages }) =>
  html`<span class=${`gitlab-track${stages.length > 6 ? " gitlab-many" : ""}`} aria-hidden="true">${[...stages].map((c, i) => html`<i key=${i} class=${`gitlab-${STAGE[c] ?? "waiting"}`}></i>`)}</span>`;

function where(r) {
  if (r.job) return [r.at, r.job].filter(Boolean).join(": ");
  if (r.status === "manual") return [r.at, t(STATUS.manual)].filter(Boolean).join(" · ");
  if (r.at) return t("gitlab.stage_of", { stage: r.at, n: r.step, total: r.stages.length });
  return r.status === "success" ? r.title : t(STATUS[r.status]);
}

function Pipeline({ w, r, write }) {
  const again = write && (r.status === "failed" || r.status === "canceled");
  const live = write && (r.status === "running" || r.status === "pending");
  return html`
    <li class=${`gitlab-item${again || live ? " gitlab-tailed" : ""}${r.status === "failed" ? " gitlab-broken" : ""}`}>
      <button type="button" class="gitlab-row" onClick=${() => act(w, "gitlab.open_item", { id: r.id })}
        aria-label=${t("gitlab.pipeline_label", { project: r.project, ref: r.ref, state: t(STATUS[r.status]), detail: where(r) })}>
        <${Disc} status=${r.status} />
        <span class="gitlab-name"><b>${short(r.project)}</b><span class="gitlab-ref">${r.ref}</span></span>
        <span class="gitlab-time">${ago(r.time)}</span>
        <span class="gitlab-under">${r.stages && html`<${Track} stages=${r.stages} />`}<span class="gitlab-where">${where(r)}</span></span>
      </button>
      ${again && html`<${Tail} label=${t("gitlab.retry_short")} icon="refresh" onPress=${() => act(w, "gitlab.control", { id: r.id, what: "retry" })} />`}
      ${live && html`<${Cancel} w=${w} id=${r.id} />`}
    </li>`;
}

const picks = (w) =>
  (Array.isArray(w.projects) ? w.projects : [])
    .map((p) =>
      String(p?.value ?? p)
        .split("/-/")[0]
        .replace(/^https?:\/\/[^/]+\//, "")
        .replace(/\/+$|\.git$/g, "")
        .toLowerCase()
    )
    .filter(Boolean);

function chosen(w, rows) {
  const picked = picks(w);
  return rows.filter((r) => (w.show === "mine" ? r.mine : r.main) && (picked.length ? picked.includes(r.project.toLowerCase()) : r.auto));
}

function PipelineList({ w }) {
  const s = state.value.gitlab,
    all = state.value.gitlab_pipelines ?? [];
  return useStill(() => {
    const mine = chosen(w, all),
      rows = w.failing_only ? mine.filter((r) => r.status === "failed") : mine;
    const red = mine.filter((r) => r.status === "failed").length;
    const none = !mine.length ? t(w.show === "mine" ? "gitlab.no_pipeline_of_mine" : "gitlab.no_pipelines") : t("gitlab.all_pass");
    return html`<${List} title=${t(w.show === "mine" ? "gitlab.show_mine" : "gitlab.pipelines")} s=${s} none=${none}
      icon=${red || w.failing_only ? "check" : "gitlab"} extra=${red ? html`<b class="gitlab-red">${t("gitlab.n_failed", { n: count(red) })}</b>` : ""}>
      ${rows.map((r) => html`<${Pipeline} key=${r.id} w=${w} r=${r} write=${s.write} />`)}<//>`;
  }, [w, all, s.write, s.problem]);
}

function PipelineKey({ w }) {
  const rows = chosen(w, state.value.gitlab_pipelines ?? []);
  const worst = rows[0],
    failed = rows.filter((r) => r.status === "failed").length,
    live = rows.filter((r) => r.status === "running" || r.status === "pending").length;
  const one = rows.length === 1,
    status = failed ? "failed" : live ? "running" : one ? worst.status : rows.length ? "success" : "skipped";
  const text = !rows.length
    ? t("gitlab.no_pipelines")
    : one
      ? short(worst.project)
      : failed
        ? t("gitlab.n_failed", { n: count(failed) })
        : live
          ? t("gitlab.n_running", { n: count(live) })
          : t("gitlab.all_pass");
  const under = one ? worst.job || worst.at || worst.ref : failed === 1 ? short(worst.project) : "";
  return html`
    <${Key} class="gitlab-key" label=${`${text} ${under}`} onPress=${() => openSheet(Sheet, { w, body: PipelineList })}>
      <${Disc} status=${status} /><span class="gitlab-key-text">${text}</span>${under && html`<span class="gitlab-key-under">${under}</span>`}
    <//>`;
}

function Merge({ w, m, mine }) {
  const chip = m.draft ? "draft" : m.state,
    [path, iid] = m.id.split("!");
  return html`
    <li class="gitlab-item">
      <button type="button" class="gitlab-row" onClick=${() => act(w, "gitlab.open_item", { id: m.id })}>
        ${mine && m.ci ? html`<${Disc} status=${m.ci} />` : html`<i class="gitlab-disc" aria-hidden="true"><${Icon} name=${mine ? "branch" : "eye"} size=${14} /></i>`}
        <span class="gitlab-title">${m.title}</span>
        <span class="gitlab-under"><span class="gitlab-where">${short(path)} !${iid}${m.author ? ` · ${m.author}` : ""} · ${ago(m.updated)}</span>
          ${chip && html`<span class=${`gitlab-chip gitlab-chip-${chip}`}>${t(MERGE[chip])}</span>`}</span>
      </button>
    </li>`;
}

function MergeList({ w }) {
  const s = state.value.gitlab,
    all = state.value.gitlab_merges;
  return useStill(() => {
    const part = (name, title, total, none) => html`<${List} key=${name} title=${t(title)} s=${s} extra=${total ? count(total) : ""} none=${t(none)}>
      ${(all?.[name] ?? []).filter((m) => w.drafts !== false || !m.draft).map((m) => html`<${Merge} key=${m.id} w=${w} m=${m} mine=${name === "mine"} />`)}<//>`;
    return html`<div>
      ${w.show !== "mine" && part("review", "gitlab.section_review", s.to_review, "gitlab.nothing_to_review")}
      ${w.show !== "review" && part("mine", "gitlab.section_mine", s.mine, "gitlab.nothing_open")}</div>`;
  }, [w, all, s.to_review, s.mine, s.problem]);
}

function CountKey({ w, icon, n, text, body, hot }) {
  return html`
    <${Key} class="gitlab-key" label=${`${count(n)} ${text}`} onPress=${() => openSheet(Sheet, { w, body })}>
      <span class=${`gitlab-big${hot && n ? " gitlab-hot" : ""}`}><${Icon} name=${icon} size=${20} /><b data-fit>${count(n)}</b></span><span class="gitlab-key-under">${text}</span>
    <//>`;
}

const MergeKey = ({ w }) =>
  w.show === "mine"
    ? html`<${CountKey} w=${w} icon="branch" n=${state.value.gitlab.mine} text=${t("gitlab.section_mine")} body=${MergeList} />`
    : html`<${CountKey} w=${w} icon="eye" n=${state.value.gitlab.to_review} text=${t("gitlab.section_review")} body=${MergeList} hot=${true} />`;

function Todo({ w, n, write }) {
  const [icon, label] = ASK[n.ask] ?? ASK.other;
  return html`
    <li class=${`gitlab-item${write ? " gitlab-tailed" : ""}`}>
      <button type="button" class="gitlab-row" disabled=${!n.link} onClick=${() => act(w, "gitlab.open_item", { id: n.id })}>
        <i class=${`gitlab-disc${n.ask === "failed" || n.ask === "unmergeable" ? " gitlab-failed" : ""}`} aria-hidden="true"><${Icon} name=${icon} size=${14} /></i>
        <span class="gitlab-title">${n.title}</span>
        <span class="gitlab-under"><span class="gitlab-where">${[t(label, { who: n.by }), ago(n.time), n.about || short(n.project)].filter(Boolean).join(" · ")}</span></span>
      </button>
      ${write && html`<${Tail} label=${t("gitlab.todo_done")} icon="check" onPress=${() => act(w, "gitlab.todo_done", { id: n.id })} />`}
    </li>`;
}

function TodoList({ w }) {
  const s = state.value.gitlab,
    all = state.value.gitlab_todos ?? [];
  return useStill(
    () => html`<${List} title=${t("gitlab.todos_widget")} s=${s} icon="check" none=${t("gitlab.todos_empty")} extra=${
      s.todos > 0 &&
      html`${count(s.todos)}
      ${s.write && html`<${Clear} w=${w} n=${s.todos} />`}`
    }>
      ${all.map((n) => html`<${Todo} key=${n.id} w=${w} n=${n} write=${s.write} />`)}<//>`,
    [w, all, s.todos, s.write, s.problem]
  );
}

const TodoKey = ({ w }) => html`<${CountKey} w=${w} icon="bell" n=${state.value.gitlab.todos} text=${t("gitlab.todos_widget")} body=${TodoList} hot=${true} />`;

function due(day) {
  const at = new Date(`${day}T00:00`),
    left = Math.round((at - new Date().setHours(0, 0, 0, 0)) / 86400000);
  return { late: left < 0, text: left < 0 ? t("gitlab.late") : t("gitlab.due", { date: at.toLocaleDateString(locale(), { day: "numeric", month: "short" }) }) };
}

function Issue({ w, i }) {
  const by = i.due && due(i.due),
    [path, iid] = i.id.split("#");
  return html`
    <li class="gitlab-item">
      <button type="button" class="gitlab-row" onClick=${() => act(w, "gitlab.open_item", { id: i.id })}>
        <i class="gitlab-disc" aria-hidden="true"><${Icon} name="target" size=${14} /></i>
        <span class="gitlab-title">${i.title}</span>
        <span class="gitlab-under"><span class="gitlab-where">${short(path)} #${iid} · ${ago(i.updated)}</span>
          ${by && html`<span class=${`gitlab-chip${by.late ? " gitlab-chip-conflict" : ""}`}>${by.text}</span>`}</span>
      </button>
    </li>`;
}

function IssueList({ w }) {
  const s = state.value.gitlab,
    all = state.value.gitlab_issues ?? [];
  return useStill(
    () => html`<${List} title=${t("gitlab.issues_widget")} s=${s} icon="target" none=${t("gitlab.issues_empty")} extra=${s.issues ? count(s.issues) : ""}>
      ${all.map((i) => html`<${Issue} key=${i.id} w=${w} i=${i} />`)}<//>`,
    [w, all, s.issues, s.problem]
  );
}

const IssueKey = ({ w }) => html`<${CountKey} w=${w} icon="target" n=${state.value.gitlab.issues} text=${t("gitlab.issues_widget")} body=${IssueList} />`;

const Sheet = ({ w, body: Body }) => html`<div class="sheet-body gitlab-sheet">${state.value.gitlab ? html`<${Body} w=${w} />` : ""}</div>`;

const widget =
  (Body, Small) =>
  ({ w }) => {
    const s = state.value.gitlab;
    if (!s?.connected) return html`<${Away} s=${s} />`;
    return small(w) ? html`<${Small} w=${w} />` : html`<div class="gitlab-list"><${Body} w=${w} /></div>`;
  };

registerWidget("gitlab.pipelines", widget(PipelineList, PipelineKey));
registerWidget("gitlab.merges", widget(MergeList, MergeKey));
registerWidget("gitlab.todos", widget(TodoList, TodoKey));
registerWidget("gitlab.issues", widget(IssueList, IssueKey));

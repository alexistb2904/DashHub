const { html, hooks, live: state = window.DashHub.state, editing, registerWidget, run, guess, Key, Icon, Empty, TextField, openSheet, t, locale } = window.DashHub;

const PRIORITIES = [1, 2, 3];
const formats = new Map();

function format(kind, options, day, time = "00:00") {
  const key = `${locale()} ${kind}`;
  if (!formats.has(key)) formats.set(key, new Intl.DateTimeFormat(locale(), options));
  return formats.get(key).format(new Date(`${day}T${time}`));
}
const clock = (time) => format("time", { hour: "2-digit", minute: "2-digit" }, "2000-01-01", time);
const dated = (day) => format("date", { day: "numeric", month: "short" }, day);
const away = (day, from) => Math.round((new Date(`${day}T12:00`) - new Date(`${from}T12:00`)) / 864e5);

function when(r, today, grouped) {
  if (!r.day) return "";
  const n = away(r.day, today);
  const time = r.time ? clock(r.time) : "";
  if (n > 0 && grouped) return time;
  const day = n === 0 ? (time || grouped ? "" : t("todoist.group_today")) : n === 1 ? t("todoist.group_tomorrow") : n === -1 ? t("todoist.yesterday") : dated(r.day);
  return [day, n < -1 ? "" : time].filter(Boolean).join(" ");
}

function heading(group, today) {
  if (group === "late") return t("todoist.group_overdue");
  if (group === "today") return t("todoist.group_today");
  if (!/^\d{4}-\d\d-\d\d$/.test(group)) return group;
  return away(group, today) === 1 ? t("todoist.group_tomorrow") : format("day", { weekday: "long", day: "numeric", month: "short" }, group);
}

const viewOf = (w) => {
  const view = w.view || "today";
  return view === "project" || view === "filter" ? `${view}:${w[view] || ""}` : view;
};
const rowsOf = (w) => state.value.todoist_views?.[viewOf(w)];
const count = (view) => `${view.n}${view.more ? "+" : ""}`;
const named = (w, view) => view?.name || t({ upcoming: "todoist.next_7_days", project: "todoist.project", filter: "todoist.filter" }[w.view] ?? "todoist.group_today");

function toggle(w, view, r) {
  if (editing.value) return;
  const sent = run(w, r.done ? "todoist.undo" : "todoist.complete", { id: r.id });
  guess(["todoist_views", viewOf(w), "rows", view.rows.indexOf(r), "done"], !r.done, sent);
}

const spoken = (r, today) =>
  t(r.done ? "todoist.undo_task" : "todoist.tick_task", { task: [r.text, r.p && r.p < 4 && t(`todoist.p${r.p}`), when(r, today)].filter(Boolean).join(", ") });

function Tick({ r, size = 16 }) {
  return html`<span class="td-tick" data-p=${r.p}>${r.done && html`<${Icon} name="check" size=${size} />`}</span>`;
}

function TaskSheet({ w, r, close }) {
  const today = state.value.todoist?.day;
  const send = async (id, params) => !editing.value && (await run(w, id, { id: r.id, ...params })) && close();
  const key = (label, icon, id, params, more = "") => html`
    <${Key} class=${`td-go${more}`} label=${label} onPress=${() => send(id, params)}><${Icon} name=${icon} size=${20} /><span>${label}</span><//>`;
  return html`
    <div class="sheet-body td-sheet">
      <h2 class="sheet-title">${r.text}</h2>
      <p class="sheet-sub">${[when(r, today), r.repeats && t("todoist.repeats"), r.project, r.p < 4 && t(`todoist.p${r.p}`)].filter(Boolean).join(" · ")}</p>
      ${key(t("todoist.done"), "check", "todoist.complete", {}, " td-main")}
      <span class="td-ask">${t("todoist.move_to")}</span>
      <div class="td-choices">
        ${key(t("todoist.group_today"), "clock", "todoist.postpone", { day: "today" })}
        ${key(t("todoist.group_tomorrow"), "calendar", "todoist.postpone", { day: "tomorrow" })}
        ${key(t("todoist.next_week"), "calendar", "todoist.postpone", { day: "week" })}
      </div>
      ${key(t("todoist.open_on_pc"), "monitor", "todoist.open", {})}
    </div>`;
}

function AddSheet({ w, close }) {
  const [text, setText] = hooks.useState("");
  const [day, setDay] = hooks.useState((w.view || "today") === "today" ? "today" : "");
  const [priority, setPriority] = hooks.useState("");
  const [busy, setBusy] = hooks.useState(false);
  const add = async () => {
    if (editing.value || busy || !text.trim()) return;
    setBusy(true);
    const ok = await run(w, "todoist.add", { text: text.trim(), project: w.view === "project" ? w.project || "" : "", day, priority });
    setBusy(false);
    if (ok) close();
  };
  const chip = (on, label, press, p) => html`
    <button class=${`td-chip${on ? " on" : ""}`} aria-pressed=${on} data-p=${p} onClick=${press}>${p && html`<span class="td-tick" data-p=${p}></span>`}${label}</button>`;
  return html`
    <div class="sheet-body td-sheet">
      <h2 class="sheet-title">${t("todoist.add_a_task")}</h2>
      <${TextField} class="td-field" value=${text} onInput=${setText} label=${t("todoist.task")} placeholder=${t("todoist.task_example")}
        onKeyDown=${(e) => e.key === "Enter" && (e.preventDefault(), add())} />
      <div class="td-chips">
        ${["today", "tomorrow"].map((d) => chip(day === d, t(`todoist.group_${d}`), () => setDay(day === d ? "" : d)))}
      </div>
      <div class="td-chips">
        ${PRIORITIES.map((p) => chip(priority === p, t(`todoist.p${p}`), () => setPriority(priority === p ? "" : p), p))}
      </div>
      <p class="td-tip">${t("todoist.task_text_help")}</p>
      <${Key} class="td-go td-main td-end" label=${t("todoist.add_a_task")} onPress=${add}>${t("todoist.add")}<//>
    </div>`;
}

function Rows({ w, view, today }) {
  const grouped = w.view !== "project" && w.view !== "filter";
  let last = grouped ? "today" : "";
  const items = [];
  for (const r of view.rows) {
    const group = r.group || "";
    if (group !== last) items.push(html`<li key=${`# ${group}`} class=${`td-group${group === "late" ? " td-late" : ""}`}>${heading(group, today)}</li>`);
    last = group;
    const side = r.done ? t("todoist.undo") : when(r, today, grouped);
    items.push(html`
      <li key=${r.id}>
        <${Key} class=${`td-item${r.done ? " td-done" : ""}${r.late ? " td-late" : ""}`} style=${r.sub ? { "--sub": String(r.sub) } : undefined}
          label=${spoken(r, today)} onPress=${() => toggle(w, view, r)} onHold=${() => !r.done && openSheet(TaskSheet, { w, r })}>
          <${Tick} r=${r} />
          <span class="td-text">${r.text}</span>
          ${(side || r.repeats) && html`<span class="td-when">${r.repeats && !r.done && html`<${Icon} name="repeat" size=${13} />`}${side}</span>`}
          ${w.where !== false && r.project && html`<span class="td-where">${r.project}</span>`}
        <//>
      </li>`);
  }
  if (view.n > view.rows.length) items.push(html`<li key="more" class="td-more">${t("todoist.n_more", { n: `${view.n - view.rows.length}${view.more ? "+" : ""}` })}</li>`);
  return html`<ul class="td-list" data-noswipe>${items}</ul>`;
}

function Nothing({ w, root, view }) {
  if (view.bad) return html`<${Empty} icon="alert" title=${t(w.view === "filter" ? "todoist.filter_wrong" : "todoist.project_gone")} hint=${t("todoist.pick_again")} />`;
  const done = (w.view || "today") === "today" && root.done_today > 0;
  return html`<${Empty} icon="check" title=${t((w.view || "today") === "today" ? "todoist.all_done" : "todoist.no_tasks")}
    hint=${done ? t("todoist.n_done_today", { n: root.done_today }) : ""} />`;
}

function List({ w, root, view, bare }) {
  const goal = (w.view || "today") === "today" && root.goal > 0 ? Math.min(root.done_today / root.goal, 1) : null;
  const adder =
    w.add !== false &&
    html`
    <${Key} class="td-add" label=${t("todoist.add_a_task")} onPress=${() => openSheet(AddSheet, { w })}><${Icon} name="plus" size=${22} /><//>`;
  return html`
    <div class="td">
      ${
        !bare &&
        html`
        <span class="td-head">
          <${Icon} name="todoist" size=${18} /><span class="td-name">${named(w, view)}</span>${view.n > 0 && html`<b>${count(view)}</b>`}
          ${
            goal !== null &&
            html`<span class="td-goal" aria-label=${t("todoist.n_of_goal", { n: root.done_today, goal: root.goal })}>
            <${Icon} name="check" size=${14} />${root.done_today}/${root.goal}</span>`
          }
          ${adder}
        </span>
        ${goal !== null && html`<span class="td-bar"><i style=${{ transform: `scaleX(${goal})` }}></i></span>`}`
      }
      ${view.rows.length ? html`<${Rows} w=${w} view=${view} today=${root.day} />` : html`<div class="td-nothing"><${Nothing} w=${w} root=${root} view=${view} /></div>`}
      ${bare && adder}
    </div>`;
}

function ListSheet({ w }) {
  const root = state.value.todoist,
    view = rowsOf(w);
  return html`
    <div class="sheet-body td-sheet">
      <h2 class="sheet-title">${named(w, view)}</h2>
      ${root?.connected && view && html`<div class="td-inside"><${List} w=${w} root=${root} view=${view} bare /></div>`}
    </div>`;
}

// Every state change of any extension redraws a widget that reads the state, so the drawing itself is kept until its own part changes.
function useDrawn(w, draw) {
  const root = state.value.todoist,
    view = rowsOf(w),
    lang = locale();
  return hooks.useMemo(() => {
    if (!root?.connected) return html`<${Empty} icon="todoist" title=${t("todoist.not_connected")} hint=${root?.problem || t("todoist.not_connected_hint")} />`;
    if (w.view === "filter" && !w.filter) return html`<${Empty} icon="todoist" title=${t("todoist.pick_a_filter")} hint=${t("todoist.pick_a_filter_hint")} />`;
    return view ? draw(root, view) : null;
  }, [root, view, w, lang]);
}

function Tasks({ w }) {
  return useDrawn(w, (root, view) => {
    if (w.w > 2 && w.h > 2) return html`<${List} w=${w} root=${root} view=${view} />`;
    const late = view.rows.some((r) => r.late && !r.done);
    return html`
      <${Key} class=${`td-count${late ? " td-late" : ""}`} label=${t("todoist.open_the_list", { name: named(w, view), n: count(view) })} onPress=${() => openSheet(ListSheet, { w })}>
        ${view.n ? html`<b>${count(view)}</b>` : html`<${Icon} name="check" size=${30} />`}
        <span class="td-label" data-fit="0.7">${named(w, view)}</span>
      <//>`;
  });
}

function Next({ w }) {
  return useDrawn(w, (root, view) => {
    const r = view.rows[0];
    if (!r) return html`<${Nothing} w=${w} root=${root} view=${view} />`;
    const more = view.n - (r.done ? 0 : 1);
    const side = r.done ? t("todoist.undo") : [when(r, root.day), r.project].filter(Boolean).join(" · ");
    return html`
      <${Key} class=${`td-next${r.done ? " td-done" : ""}${r.late ? " td-late" : ""}`} label=${spoken(r, root.day)}
        onPress=${() => toggle(w, view, r)} onHold=${() => !r.done && openSheet(TaskSheet, { w, r })}>
        <${Tick} r=${r} size=${24} />
        <span class="td-body">
          <span class="td-text">${r.text}</span>
          <span class="td-foot"><span class="td-when">${r.repeats && !r.done && html`<${Icon} name="repeat" size=${13} />`}<span>${side}</span></span>
            ${more > 0 && html`<span class="td-rest">+${more}</span>`}</span>
        </span>
      <//>`;
  });
}

registerWidget("todoist.tasks", Tasks);
registerWidget("todoist.next", Next);

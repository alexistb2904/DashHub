const { html, live: state = window.DashHub.state, registerWidget, run, guess, Key, Icon, Empty, t } = window.DashHub;

const data = () => state.value.habits ?? { list: [], calendar: [], best: 0 };
const days = (n) => t(n === 1 ? "habits.one_day" : "habits.n_days", { n });
const none = () => html`<${Empty} icon="fire" title=${t("habits.no_habits")} hint=${t("habits.no_habits_hint")} />`;

function Calendar() {
  const h = data();
  const weeks = Math.ceil(h.calendar.length / 7);
  return html`
    <div class="hb-cal">
      <div class="hb-head">
        <span><${Icon} name="fire" size=${18} />${t("habits.streaks")}</span>
        <span class="hb-best">${t("habits.best_run")} <b>${days(h.best)}</b></span>
      </div>
      <div class="hb-grid" style=${`grid-template-columns:repeat(${weeks},1fr)`}>
        ${h.calendar.map((v, i) => html`<i key=${i} class=${`l${v}${i === h.calendar.length - 1 ? " today" : ""}`}></i>`)}
      </div>
    </div>`;
}

function Today() {
  const h = data();
  if (!h.list.length) return none();
  const done = h.list.filter((x) => x.done).length,
    all = h.list.length;
  const R = 40,
    C = 2 * Math.PI * R;
  return html`
    <div class="hb-today">
      <svg viewBox="0 0 100 100" aria-hidden="true">
        <circle cx="50" cy="50" r=${R} class="hb-track" />
        <circle cx="50" cy="50" r=${R} class="hb-arc" stroke-dasharray=${`${(C * done) / all} ${C}`} transform="rotate(-90 50 50)" />
      </svg>
      <span class="hb-count"><b data-fit>${done}</b><span>${t("habits.of_n", { n: all })}</span></span>
      <span class="hb-sub">${done === all ? t("habits.all_done_today") : t("habits.done_today")}</span>
    </div>`;
}

function Habit({ w }) {
  const list = data().list;
  const x = list.find((h) => h.id === w.habit) ?? (!w.habit && list[0]);
  if (!x) return none();
  return html`
    <${Key} class="hb-key" label=${x.label} active=${x.done} onPress=${() => guess(["habits", "list", list.indexOf(x), "done"], !x.done, run(w, "habits.tick", { habit: x.id }))}>
      <${Icon} name=${x.done ? "check" : w.icon || "check"} size=${34} />
      <span class="hb-name">${x.label}</span>
      <span class="hb-streak"><${Icon} name="fire" size=${14} />${days(x.streak)}</span>
    <//>`;
}

registerWidget("habits.calendar", Calendar);
registerWidget("habits.today", Today);
registerWidget("habits.habit", Habit);

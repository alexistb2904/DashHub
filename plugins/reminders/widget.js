const { html, hooks, live: state = window.DashHub.state, editing, registerWidget, run, guess, Key, Icon, Empty, TextField, openSheet, t, locale, now } = window.DashHub;

const REPEATS = ["none", "daily", "weekdays", "weekly", "monthly"];
const QUICK = [5, 15, 30, 60];

// Times are shown in the PC's time zone: each reminder carries the PC's UTC offset at its time.
const shifted = (ts, offset) => new Date((ts + (offset ?? 0)) * 1000);
const clock = (ts, offset) => shifted(ts, offset).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit", timeZone: "UTC" });
const nine = () => new Date(Date.UTC(2000, 0, 1, 9)).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit", timeZone: "UTC" });

function when(i, s) {
  if (i.when === null) return i.list;
  if (i.all_day) {
    const day = shifted(i.when, i.offset).toISOString().slice(0, 10);
    if (day === s.today) return t("reminders.today");
    return shifted(i.when, i.offset).toLocaleDateString(locale(), { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" });
  }
  const time = clock(i.when, i.offset);
  if (i.done) return t("reminders.done");
  if (i.overdue) return t("reminders.overdue_at", { time });
  if (i.snoozed) return t("reminders.snoozed_until", { time });
  const left = i.when - now();
  if (left < 3600) return t("reminders.in_n_min", { n: Math.max(1, Math.ceil(left / 60)) });
  const day = shifted(i.when, i.offset).toISOString().slice(0, 10);
  if (day === s.today) return time;
  if (day === s.tomorrow) return t("reminders.tomorrow_at", { time });
  const date = shifted(i.when, i.offset).toLocaleDateString(locale(), { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" });
  return `${date} ${time}`;
}

function AddSheet({ w, close }) {
  const [text, setText] = hooks.useState("");
  const [repeat, setRepeat] = hooks.useState("none");
  const s = state.value.reminders ?? {};
  const add = async (params) => {
    if (editing.value) return;
    if (await run(w, "reminders.add", { text: text.trim(), repeat, ...params })) close();
  };
  return html`
    <div class="sheet-body rm-sheet">
      <h2 class="sheet-title">${t("reminders.new_reminder")}</h2>
      <${TextField} class="rm-field" value=${text} onInput=${setText} label=${t("reminders.text")} placeholder=${t("reminders.what_to_remember")} />
      <div class="rm-chips" role="radiogroup" aria-label=${t("reminders.repeat")}>
        ${REPEATS.map(
          (r) => html`
          <button key=${r} class=${`rm-chip${repeat === r ? " on" : ""}`} role="radio" aria-checked=${repeat === r} onClick=${() => setRepeat(r)}>
            ${t(`reminders.repeat_${r}`)}
          </button>`
        )}
      </div>
      <span class="rm-ask">${t("reminders.remind_me")}</span>
      <div class="rm-quick">
        ${QUICK.map((n) => html`<${Key} key=${n} class="rm-go" label=${t("reminders.in_n_min", { n })} onPress=${() => add({ minutes: n })}>${t("reminders.in_n_min", { n })}<//>`)}
        ${
          s.tomorrow &&
          html`<${Key} class="rm-go" label=${t("reminders.tomorrow_at", { time: nine() })} onPress=${() => add({ at: `${s.tomorrow} 09:00` })}>
          ${t("reminders.tomorrow_at", { time: nine() })}<//>`
        }
      </div>
    </div>`;
}

function List({ w }) {
  const s = state.value.reminders;
  if (!s) return html`<${Empty} icon="bell" title=${t("reminders.reminders")} hint=${t("reminders.turn_it_on")} />`;
  const all = s.items ?? [];
  const items = all.filter((i) => w.done || !i.done);
  const adder =
    w.add !== false &&
    html`
    <${Key} class="rm-add" label=${t("reminders.add_a_reminder")} onPress=${() => !editing.value && openSheet(AddSheet, { w })}>
      <${Icon} name="plus" size=${22} />
    <//>`;
  if (!items.length) {
    return html`<div class="rm-empty"><${Empty} icon="bell" title=${t("reminders.nothing_to_remember")} hint=${w.add !== false ? t("reminders.add_hint") : ""} />${adder}</div>`;
  }
  return html`
    <div class="rm">
      <span class="rm-head"><${Icon} name="bell" size=${18} /><span data-fit="0.8">${t("reminders.reminders")}</span>
        ${s.due_count > 0 && html`<b class="rm-badge">${s.due_count}</b>`}</span>
      <ul class="rm-list">
        ${items.map((i) => {
          const done = () => {
            if (editing.value || i.done) return;
            const sent = run(w, "reminders.done", { id: i.id });
            if (i.repeat === "none") guess(["reminders", "items", all.indexOf(i), "done"], true, sent);
          };
          const apple = i.id.startsWith("apple:");
          const label = t(apple ? "reminders.apple_label" : "reminders.item_label", { text: i.text, when: when(i, s) });
          return html`
            <li key=${i.id}>
              <${Key} class=${`rm-item${i.overdue ? " rm-late" : ""}${i.done ? " rm-done" : ""}`} label=${label} active=${i.overdue}
                onPress=${done} onHold=${apple ? undefined : () => !editing.value && !i.done && run(w, "reminders.snooze", { id: i.id, minutes: w.snooze || s.snooze || 10 })}>
                <span class="rm-tick">${i.done && html`<${Icon} name="check" size=${16} />`}</span>
                <span class="rm-text" data-fit="0.8">${i.text}</span>
                <span class="rm-when">${i.repeat !== "none" && html`<${Icon} name="repeat" size=${13} />`}${when(i, s)}</span>
              <//>
            </li>`;
        })}
      </ul>
      ${adder}
    </div>`;
}

registerWidget("reminders.list", List);

const { html, live: state = window.DashHub.state, editing, registerWidget, run, Key, Icon, Empty, openSheet, t, locale, now } = window.DashHub;

const GROUPS = ["overdue", "today", "week", "later"];
const COLORS = ["green", "yellow", "orange", "red", "purple", "blue", "sky", "lime", "pink", "black"];

const trello = () => state.value.trello;

function groupOf(due) {
  const at = now();
  if (due < at) return "overdue";
  const midnight = new Date(at * 1000);
  midnight.setHours(0, 0, 0, 0);
  const day = (n) => new Date(midnight.getFullYear(), midnight.getMonth(), midnight.getDate() + n).getTime() / 1000;
  return due < day(1) ? "today" : due < day(7) ? "week" : "later";
}

function when(due, group) {
  const d = new Date(due * 1000);
  const time = d.toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" });
  if (group === "today") return time;
  if (group === "week") return d.toLocaleDateString(locale(), { weekday: "short" }) + " " + time;
  return d.toLocaleDateString(locale(), { day: "numeric", month: "short" });
}

const base = (color) => (color ?? "").replace(/_(dark|light)$/, "");

function Card({ w, c, group }) {
  const open = c.url && !editing.value;
  return html`
    <li>
      <button class=${`trello-card trello-${group}`} disabled=${!c.url} aria-label=${t("trello.card_due", { card: c.name, when: when(c.due, group) })}
        onClick=${() => open && run(w, "trello.open_card", { id: c.id })}>
        <span class="trello-name">${c.name}</span>
        <span class="trello-due">${when(c.due, group)}</span>
        ${
          (w.where !== false || (w.labels !== false && c.labels?.length)) &&
          html`
          <span class="trello-meta">
            ${
              w.labels !== false &&
              c.labels
                ?.filter((l) => COLORS.includes(base(l.color)))
                .map(
                  (l, i) => html`
              <i key=${i} class="trello-label" data-c=${base(l.color)} title=${l.name || ""}></i>`
                )
            }
            ${w.where !== false && html`<span class="trello-where">${c.board} · ${c.list}</span>`}
          </span>`
        }
      </button>
    </li>`;
}

const cardsFor = (w) => (w.board ? trello()?.by_board?.[w.board] : trello()?.cards) ?? [];

function Groups({ w }) {
  const cards = cardsFor(w);
  if (!cards.length) return html`<${Empty} icon="check" title=${t("trello.nothing_due")} hint=${t("trello.nothing_due_hint")} />`;
  const by = Object.fromEntries(GROUPS.map((g) => [g, []]));
  for (const c of cards) by[groupOf(c.due)].push(c);
  return html`
    <div class="trello-list">
      ${GROUPS.filter((g) => by[g].length).map(
        (g) => html`
        <section key=${g} class="trello-group">
          <h3 class=${`trello-head trello-${g}`}>${t(`trello.group_${g}`)}<span>${by[g].length}</span></h3>
          <ul>${by[g].map((c) => html`<${Card} key=${c.id} w=${w} c=${c} group=${g} />`)}</ul>
        </section>`
      )}
    </div>`;
}

function Counts({ w }) {
  const cards = cardsFor(w);
  const late = cards.filter((c) => groupOf(c.due) === "overdue").length;
  const today = cards.filter((c) => groupOf(c.due) === "today").length;
  return html`
    <div class="trello-counts">
      <span class=${`trello-count${late ? " late" : ""}`}><b>${late}</b><span class="trello-word">${t("trello.group_overdue")}</span></span>
      <span class=${`trello-count${today ? " soon" : ""}`}><b>${today}</b><span class="trello-word">${t("trello.group_today")}</span></span>
    </div>`;
}

function Sheet({ w }) {
  return html`
    <div class="sheet-body trello-sheet">
      <h2 class="sheet-title">${t("trello.name")}</h2>
      <div class="trello-body"><${Groups} w=${w} /></div>
    </div>`;
}

function Board({ w }) {
  const s = trello();
  if (!s?.connected) return html`<${Empty} icon="list" title=${t("trello.not_connected")} hint=${t("trello.not_connected_hint")} />`;
  if (w.w <= 2 || w.h <= 2) {
    return html`
      <${Key} class="trello-compact" label=${t("trello.open_the_list")} onPress=${() => openSheet(Sheet, { w })}>
        <${Icon} name="list" size=${22} />
        <${Counts} w=${w} />
      <//>`;
  }
  return html`<div class="trello"><div class="trello-body"><${Groups} w=${w} /></div></div>`;
}

registerWidget("trello.board", Board);

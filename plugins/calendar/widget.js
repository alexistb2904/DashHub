const { html, hooks, live: state = window.DashHub.state, registerWidget, registerOpener, run, Icon, Key, Empty, openSheet, t, locale, now } = window.DashHub;

const cal = () => state.value.calendar ?? {};
const events = (w) => (state.value.calendar_events ?? cal().events ?? []).filter((e) => !w?.calendar || e.calendar_id === w.calendar);

// Times are shown in the PC's time zone: each event carries the PC's UTC offset at its start.
const clock = (ts, offset) => new Date((ts + (offset ?? 0)) * 1000).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit", timeZone: "UTC" });
const shift = (iso, days) => new Date(Date.parse(`${iso}T12:00:00Z`) + days * 86400000).toISOString().slice(0, 10);
const todayIso = () => cal().today ?? new Date().toLocaleDateString("sv");

function dayLabel(iso, style = "long") {
  const today = todayIso();
  if (iso === today) return t("calendar.today");
  if (iso === shift(today, 1)) return t("calendar.tomorrow");
  return new Date(`${iso}T12:00:00Z`).toLocaleDateString(locale(), { weekday: style, day: "numeric", month: style === "long" ? "long" : "short", timeZone: "UTC" });
}

function span(e) {
  if (e.all_day) return e.days > 1 ? t("calendar.all_day_n_days", { n: e.days }) : t("calendar.all_day");
  return e.end > e.start ? `${clock(e.start, e.offset)} – ${clock(e.end, e.offset)}` : clock(e.start, e.offset);
}

function wait(seconds) {
  const m = Math.max(1, Math.ceil(seconds / 60));
  if (m < 60) return t("calendar.n_min", { n: m });
  if (m < 24 * 60) return t("calendar.h_min", { h: Math.floor(m / 60), m: String(m % 60).padStart(2, "0") });
  return t("calendar.n_days", { n: Math.round(seconds / 86400) });
}

function byDay(list) {
  const today = todayIso();
  const days = new Map();
  for (const e of list) {
    const day = e.day < today ? today : e.day;
    if (!days.has(day)) days.set(day, []);
    days.get(day).push(e);
  }
  return [...days.entries()];
}

function useTick(ms) {
  const [, set] = hooks.useState(0);
  hooks.useEffect(() => {
    const id = setInterval(() => set((n) => n + 1), ms);
    return () => clearInterval(id);
  }, [ms]);
}

const notSetUp = () => html`<${Empty} icon="calendar" title=${t("calendar.no_calendar")} hint=${t("calendar.add_one_in_extensions")} />`;
const failed = () => (cal().calendars ?? []).length > 0 && cal().calendars.every((s) => !s.ok);
const nothing = () =>
  failed()
    ? html`<${Empty} icon="wifi-off" title=${t("calendar.agenda_unreachable")} hint=${cal().problem} />`
    : html`<${Empty} icon="check" title=${t("calendar.nothing_coming_up")} hint=${t("calendar.free_for_n_days", { n: cal().days ?? 7 })} />`;
const ready = () => cal().configured === true;

// The tile stays one button: the event under the finger opens its details, the rest of the tile opens the agenda.
function Frame({ w, cls, label, event, children }) {
  const hit = hooks.useRef(null);
  if (w.expand === false) return html`<div class=${cls} role="group" aria-label=${label}>${children}</div>`;
  const press = () => {
    const e = event ?? events(w).find((x) => x.id === hit.current);
    hit.current = null;
    if (e) openSheet(EventSheet, { w, e });
    else openSheet(AgendaSheet, { w });
  };
  const said = event ? t("calendar.open_event_label", { title: event.title || t("calendar.untitled") }) : t("calendar.open_label", { label });
  return html`
    <div class="cal-hit" onPointerDownCapture=${(ev) => (hit.current = ev.target.closest("[data-ev]")?.dataset.ev ?? null)}>
      <${Key} class=${cls} label=${said} onPress=${press}>${children}<//>
    </div>`;
}

function Row({ w, e, where, full }) {
  const cells = html`
    <span class="cal-time">${e.now && !e.all_day ? t("calendar.now") : span(e)}</span>
    <span class="cal-title">${e.title || t("calendar.untitled")}</span>
    ${where && e.location && html`<span class="cal-where">${e.location}</span>`}
    ${full && html`<span class="cal-from">${e.calendar}</span>`}`;
  const cls = `cal-ev${e.now ? " cal-on" : ""}`;
  if (!w) return html`<li class=${cls} data-ev=${e.id}>${cells}</li>`;
  const label = t("calendar.open_event_label", { title: e.title || t("calendar.untitled") });
  return html`<li><${Key} class=${`${cls} cal-row`} label=${label} onPress=${() => openSheet(EventSheet, { w, e })}>${cells}<//></li>`;
}

function useDetails(id) {
  const [got, set] = hooks.useState(null);
  const { details } = cal();
  hooks.useEffect(() => {
    if (!id) return;
    const stop = new AbortController();
    fetch(`/p/calendar/event?id=${encodeURIComponent(id)}`, { signal: stop.signal })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => data && set({ id, data }))
      .catch(() => {});
    return () => stop.abort();
  }, [id, details]);
  return got && got.id === id ? got.data : {};
}

function Facts({ e, d }) {
  const guests = d.guests ?? [];
  return html`
    ${e.location && html`<p class="cal-fact"><${Icon} name="map-pin" size=${18} /><span>${e.location}</span></p>`}
    ${
      (guests.length > 0 || d.organizer) &&
      html`<div class="cal-fact"><${Icon} name="user" size=${18} />
        <ul class="cal-guests">
          ${d.organizer && html`<li>${t("calendar.organized_by", { name: d.organizer })}</li>`}
          ${guests.map((g, i) => html`<li key=${i} class=${g.state === "no" ? "cal-out" : ""}>${g.state ? t(`calendar.guest_${g.state}`, { name: g.name }) : g.name}</li>`)}
          ${d.more > 0 && html`<li>${t("calendar.more_guests", { n: d.more })}</li>`}
        </ul></div>`
    }
    ${d.notes && html`<div class="cal-fact"><${Icon} name="note" size=${18} /><span class="cal-notes">${d.notes}</span></div>`}`;
}

const lasting = (e) => {
  if (!e.all_day || !(e.days > 1)) return `${dayLabel(e.day)} · ${span(e)}`;
  return `${dayLabel(e.day)} – ${dayLabel(shift(e.day, e.days - 1))}`;
};

function EventSheet({ w, e: opened }) {
  useTick(15000);
  const e = events().find((x) => x.id === opened.id) ?? opened;
  const d = useDetails(e.id);
  const left = e.all_day
    ? ""
    : e.start > now()
      ? t("calendar.starts_in", { time: wait(e.start - now()) })
      : e.end > now()
        ? t("calendar.ends_in", { time: wait(e.end - now()) })
        : "";
  return html`
    <div class="sheet-body cal-sheet">
      <h2 class="sheet-title">${e.title || t("calendar.untitled")}</h2>
      <p class="sheet-sub">${lasting(e)}</p>
      <div class="cal-about">
        <p class="cal-fact"><${Icon} name="calendar" size=${18} /><span>${[e.calendar, left].filter(Boolean).join(" · ")}</span></p>
        <${Facts} e=${e} d=${d} />
      </div>
      <div class="cal-actions">
        ${
          d.link &&
          w?.id &&
          html`<${Key} class="cal-go cal-main" label=${t(d.call ? "calendar.join" : "calendar.open_the_link")} onPress=${() => run(w, "calendar.open_link", { id: e.id })}>
            <${Icon} name=${d.call ? "video" : "external"} size=${20} /><span>${t(d.call ? "calendar.join" : "calendar.open_the_link")}</span><//>`
        }
        <${Key} class="cal-go" label=${t("calendar.agenda")} onPress=${() => openSheet(AgendaSheet, { w })}><span>${t("calendar.agenda")}</span><//>
      </div>
    </div>`;
}

function Days({ w, list, where, full }) {
  return byDay(list).map(
    ([day, items]) => html`
    <li class="cal-group" key=${day}>
      <span class="cal-day">${dayLabel(day)}</span>
      <ul>${items.map((e) => html`<${Row} key=${e.id} w=${w} e=${e} where=${where} full=${full} />`)}</ul>
    </li>`
  );
}

function AgendaSheet({ w }) {
  const c = cal();
  const list = events(w);
  return html`
    <div class="sheet-body cal-sheet">
      <h2 class="sheet-title">${t("calendar.agenda")}</h2>
      <p class="sheet-sub">${c.offline ? t("calendar.offline_last_copy") : t("calendar.next_n_days", { n: c.days ?? 7 })}</p>
      ${
        !ready()
          ? notSetUp()
          : !list.length
            ? nothing()
            : html`
        <ol class="cal-list cal-full">
          <${Days} w=${w ?? {}} list=${list} where=${true} full=${(c.calendars ?? []).length > 1} />
        </ol>`
      }
    </div>`;
}

function Agenda({ w }) {
  if (!ready()) return notSetUp();
  const list = events(w);
  const body = html`
    <span class="cal-head"><${Icon} name="calendar" size=${18} /><span data-fit>${t("calendar.agenda")}</span>
      ${cal().offline && html`<${Icon} name="wifi-off" size=${15} />`}</span>
    ${list.length ? html`<ol class="cal-list"><${Days} list=${list} where=${w.location !== false} /></ol>` : nothing()}`;
  return html`<${Frame} w=${w} cls="cal-agenda" label=${t("calendar.agenda")}>${body}<//>`;
}

function upNow(w) {
  const c = cal();
  const at = now(),
    timed = w.calendar ? events(w).filter((e) => !e.all_day) : [];
  const cur = w.calendar ? timed.filter((e) => e.start <= at && e.end > at && !e.free).at(-1) : c.current;
  const next = w.calendar ? timed.find((e) => e.start > at) : c.next;
  const soon = cur || next?.day === todayIso();
  const when = cur ? t("calendar.ends_in", { time: wait(cur.end - at) }) : !next ? "" : soon ? t("calendar.starts_in", { time: wait(next.start - at) }) : dayLabel(next.day);
  return { cur, next, when };
}

function Next({ w }) {
  useTick(15000);
  if (!ready()) return notSetUp();
  const { cur, next, when } = upNow(w);
  if (!cur && !next) return html`<${Frame} w=${w} cls="cal-next" label=${t("calendar.next_up")}>${nothing()}<//>`;
  const e = cur ?? next;
  const body = html`
    <span class="cal-label">${cur ? t("calendar.now") : t("calendar.next_up")}</span>
    <span class="cal-big">${e.title || t("calendar.untitled")}</span>
    <span class="cal-sub"><span class="cal-when">${when}</span><span class="cal-range">${span(e)}</span></span>
    ${cur && next && html`<span class="cal-then">${t("calendar.then_title_at", { title: next.title || t("calendar.untitled"), time: next.day === todayIso() ? clock(next.start, next.offset) : dayLabel(next.day, "short") })}</span>`}`;
  return html`<${Frame} w=${w} cls=${`cal-next${cur ? " cal-busy" : ""}`} label=${t("calendar.next_up")} event=${e}>${body}<//>`;
}

function Current({ w }) {
  useTick(15000);
  const { cur, next, when } = upNow(w);
  const e = cur ?? next;
  const d = useDetails(e?.id);
  if (!ready()) return notSetUp();
  if (!e) return html`<${Frame} w=${w} cls="cal-next" label=${t("calendar.current_event")}>${nothing()}<//>`;
  const done = cur && Math.min(100, Math.max(0, ((now() - cur.start) / (cur.end - cur.start)) * 100));
  const body = html`
    <span class="cal-label">${cur ? t("calendar.now") : t("calendar.next_up")}</span>
    <span class="cal-big">${e.title || t("calendar.untitled")}</span>
    <span class="cal-sub"><span class="cal-when">${when}</span><span class="cal-range">${span(e)}</span></span>
    ${cur && html`<span class="cal-bar"><i style=${{ width: `${done}%` }}></i></span>`}
    <div class="cal-facts"><${Facts} e=${e} d=${d} /></div>`;
  return html`<${Frame} w=${w} cls=${`cal-current${cur ? " cal-busy" : ""}`} label=${t("calendar.current_event")} event=${e}>${body}<//>`;
}

function weekStart() {
  try {
    const l = new Intl.Locale(locale());
    return ((l.getWeekInfo?.() ?? l.weekInfo)?.firstDay ?? 1) % 7;
  } catch {
    return 1;
  }
}

function Month({ w }) {
  const c = cal();
  const today = todayIso();
  const [y, m] = today.split("-").map(Number);
  const first = new Date(Date.UTC(y, m - 1, 1));
  const count = new Date(Date.UTC(y, m, 0)).getUTCDate();
  const start = weekStart();
  const lead = (first.getUTCDay() - start + 7) % 7;
  const names = [...Array(7)].map((_, i) => new Date(Date.UTC(2026, 0, 4 + ((start + i) % 7))).toLocaleDateString(locale(), { weekday: "narrow", timeZone: "UTC" }));
  const cells = [...Array(lead).fill(null), ...[...Array(count)].map((_, i) => i + 1)];
  const day = Number(today.slice(8));
  const todays = (w.calendar ? c.today_counts?.[w.calendar] : c.today_count) ?? 0;
  const month = w.calendar ? c.months?.[w.calendar] : c.month;
  const body = html`
    <span class="cal-head"><${Icon} name="calendar" size=${18} />
      <span data-fit>${first.toLocaleDateString(locale(), { month: "long", year: "numeric", timeZone: "UTC" })}</span></span>
    <span class="cal-mini">
      <span class="cal-mini-day" data-fit>${new Date(`${today}T12:00:00Z`).toLocaleDateString(locale(), { weekday: "short", timeZone: "UTC" })}</span>
      <b data-fit>${day}</b>
      <span class="cal-mini-count" data-fit>${!ready() ? "" : todays ? t(todays === 1 ? "calendar.one_event" : "calendar.n_events", { n: todays }) : t("calendar.free_today")}</span>
    </span>
    <div class="cal-grid">
      ${names.map((n, i) => html`<span class="cal-wd" key=${`w${i}`}>${n}</span>`)}
      ${cells.map((d, i) => {
        if (!d) return html`<span key=${`b${i}`}></span>`;
        const iso = `${today.slice(0, 8)}${String(d).padStart(2, "0")}`;
        const n = Math.min(month?.[iso] ?? 0, 3);
        return html`<span key=${iso} class=${`cal-cell${iso === today ? " cal-today" : ""}${iso < today ? " cal-past" : ""}`}>
          <b>${d}</b><span class="cal-dots">${[...Array(n)].map((_, k) => html`<i key=${k}></i>`)}</span></span>`;
      })}
    </div>`;
  return html`<${Frame} w=${w} cls="cal-month" label=${t("calendar.month")}>${body}<//>`;
}

registerWidget("calendar.agenda", Agenda);
registerWidget("calendar.next", Next);
registerWidget("calendar.current", Current);
registerWidget("calendar.month", Month);
registerOpener("calendar", (params) => {
  const e = events().find((x) => x.id === params?.event);
  if (e) openSheet(EventSheet, { e });
  else openSheet(AgendaSheet);
});

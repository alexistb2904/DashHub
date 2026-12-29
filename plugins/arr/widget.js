const { html, hooks, live: state = window.DashHub.state, registerWidget, registerOpener, run, Key, Icon, Empty, openSheet, t, locale, editing } = window.DashHub;

const ARM_MS = 4000;
const TWICE_MS = 500; // a double tap must not answer the question it opens
const S = () => state.value.arr;
const list = (name, what) => (state.value[`arr_${name}`] ?? []).filter((i) => !what || i.app === what);
const count = (name, what) => (what ? (S().apps[what]?.[name] ?? 0) : S()[name]);
const dateOf = (iso) => new Date(`${iso}T12:00:00Z`);
const daysFromToday = (iso) => Math.round((dateOf(iso) - dateOf(S().today)) / 86400000);
const clock = (m) => new Date(m * 60000).toLocaleTimeString(locale(), { hour: "numeric", minute: "2-digit", timeZone: "UTC" });

function dayName(iso) {
  if (!iso) return "";
  const n = daysFromToday(iso);
  if (n >= -1 && n <= 1) return t(["arr.yesterday", "arr.today", "arr.tomorrow"][n + 1]);
  const far = Math.abs(n) > 6;
  return dateOf(iso).toLocaleDateString(
    locale(),
    far ? { day: "numeric", month: "short", ...(Math.abs(n) > 300 && { year: "numeric" }), timeZone: "UTC" } : { weekday: "short", timeZone: "UTC" }
  );
}

function code(i) {
  if (i.season == null || i.first == null) return i.release ? t(`arr.release_${i.release}`) : i.year ? String(i.year) : "";
  if (i.first === i.last) return t("arr.season_episode", { season: i.season, first: i.first });
  return i.last - i.first + 1 === i.count
    ? t("arr.season_episodes", { season: i.season, first: i.first, last: i.last })
    : t("arr.season_n_episodes", { season: i.season, n: i.count });
}

const details = (i) => [code(i), i.name].filter(Boolean).join(" · ");
const wait = (m) => (m < 60 ? t("arr.n_min", { n: m }) : t("arr.h_min", { h: Math.floor(m / 60), m: String(m % 60).padStart(2, "0") }));
const progress = (i) => (i.state === "downloading" ? (i.left != null ? wait(i.left) : `${Math.round(i.progress * 100)} %`) : t(`arr.state_${i.state}`));

function blocked() {
  const s = S();
  if (!s) return html`<${Empty} icon="film" title=${t("arr.is_off")} hint=${t("arr.turn_it_on")} />`;
  if (!Object.keys(s.apps).length) return html`<${Empty} icon="film" title=${t("arr.not_set_up")} hint=${t("arr.paste_a_key")} />`;
  if (!s.connected) return html`<${Empty} icon="wifi-off" title=${t("arr.not_connected")} hint=${t("arr.see_extensions")} />`;
  return null;
}

function Poster({ i, big }) {
  const h = big || innerHeight * devicePixelRatio > 900 ? 500 : 250;
  return html`
    <span class="arr-poster" aria-hidden="true">
      <span class="arr-noposter">${i.title}</span>
      ${
        i.poster &&
        html`<img src=${`/p/arr/poster?app=${i.app}&id=${i.poster}&h=${h}`} alt="" loading="lazy" decoding="async"
        onError=${(e) => (e.currentTarget.style.display = "none")} />`
      }
      ${i.have && html`<span class="arr-have"><${Icon} name="check" size=${14} /></span>`}
    </span>`;
}

const open = (w, from, i) => !editing.value && openSheet(ItemSheet, { w, from, id: i.id });

function Armed({ icon, label, sure, done, onGo }) {
  const [step, setStep] = hooks.useState(0);
  const armed = hooks.useRef(0);
  hooks.useEffect(() => {
    if (!step) return undefined;
    const id = setTimeout(() => setStep(0), ARM_MS);
    return () => clearTimeout(id);
  }, [step]);
  const press = () => {
    if (editing.value || step === 2) return;
    if (sure && !step) {
      armed.current = performance.now();
      return setStep(1);
    }
    if (sure && performance.now() - armed.current < TWICE_MS) return;
    setStep(2);
    onGo();
  };
  return html`
    <button class=${`arr-btn${step === 1 ? " is-armed" : ""}`} onClick=${press}>
      <${Icon} name=${step === 2 ? "check" : icon} size=${18} /><span>${step === 2 ? done : step ? sure : label}</span>
    </button>`;
}

function Line({ i, right, sub, children }) {
  return html`
    <li class="arr-line">
      <${Poster} i=${i} />
      <div class="arr-text"><b>${i.title}</b>${sub !== false && html`<span>${details(i)}</span>`}${children}</div>
      ${right}
    </li>`;
}

function Bar({ i }) {
  return html`<span class="arr-bar" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow=${Math.round(i.progress * 100)}>
    <i style=${{ transform: `scaleX(${i.progress})` }} /></span>`;
}

function ItemSheet({ from, id }) {
  const i = list(from).find((x) => x.id === id);
  const [more, setMore] = hooks.useState({});
  hooks.useEffect(() => {
    let on = true;
    fetch(`/p/arr/about?list=${from}&id=${encodeURIComponent(id)}`)
      .then((r) => (r.ok ? r.json() : {}))
      .then((d) => on && setMore(d))
      .catch(() => {});
    return () => (on = false);
  }, [from, id]);
  if (!i) return html`<div class="sheet-body"><h2 class="sheet-title">${t("arr.no_longer_listed")}</h2></div>`;
  const when = [dayName(i.day), i.time != null && clock(i.time)].filter(Boolean).join(", ");
  return html`
    <div class="sheet-body arr-item">
      <${Poster} i=${i} big />
      <div class="arr-item-text">
        <h2 class="sheet-title">${i.title}</h2>
        <p class="sheet-sub">${details(i)}</p>
        <p class="arr-when">${from === "recent" ? t("arr.added_when", { when }) : when}</p>
        ${more.facts?.length > 0 && html`<p class="arr-facts">${more.facts.join(" · ")}</p>`}
        ${more.overview && html`<p class="arr-overview">${more.overview}</p>`}
      </div>
    </div>`;
}

const TITLES = { upcoming: "arr.coming_up", recent: "arr.recently_added" };
const NOTHING = { upcoming: "arr.nothing_coming_up", recent: "arr.nothing_added" };

function Card({ w, from, i }) {
  return html`
    <button class=${`arr-card${from === "upcoming" && i.day === S().today ? " is-today" : ""}`} onClick=${() => open(w, from, i)}
      aria-label=${[i.title, details(i), dayName(i.day)].filter(Boolean).join(", ")}>
      <${Poster} i=${i} />
      <span class="arr-day">${dayName(i.day)}${from === "upcoming" && i.time != null && html`<small>${clock(i.time)}</small>`}</span>
      <span class="arr-code">${code(i)}</span>
    </button>`;
}

function Row({ w, from, i, same }) {
  return html`
    <button class=${`arr-row${from === "upcoming" && i.day === S().today ? " is-today" : ""}`} onClick=${() => open(w, from, i)}>
      <span class="arr-row-day">${same ? "" : dayName(i.day)}</span>
      <${Poster} i=${i} />
      <span class="arr-text"><b>${i.title}</b><span>${details(i)}</span></span>
      ${i.time != null && html`<span class="arr-time">${clock(i.time)}</span>`}
    </button>`;
}

const Rows = ({ w, from, items }) => items.map((i, n) => html`<${Row} key=${i.id} w=${w} from=${from} i=${i} same=${items[n - 1]?.day === i.day} />`);

function Week({ w, items }) {
  const first = dateOf(S().today).getTime();
  return html`
    <div class="arr-week">
      ${[0, 1, 2, 3, 4, 5, 6].map((n) => {
        const day = new Date(first + n * 86400000),
          iso = day.toISOString().slice(0, 10);
        const found = items.filter((i) => i.day === iso);
        return html`
          <div key=${iso} class=${`arr-column${n ? "" : " is-today"}`}>
            <span class="arr-column-head"><small>${day.toLocaleDateString(locale(), { weekday: "short", timeZone: "UTC" })}</small><b>${day.getUTCDate()}</b></span>
            <div class="arr-column-in">${found.slice(0, 6).map(
              (i) => html`
              <button key=${i.id} class="arr-mini" aria-label=${[i.title, details(i)].join(", ")} onClick=${() => open(w, "upcoming", i)}>
                <${Poster} i=${i} /><span>${i.time != null ? clock(i.time) : t("arr.film")}</span>
              </button>`
            )}</div>
          </div>`;
      })}
    </div>`;
}

function ShelfSheet({ w, from }) {
  const items = list(from, w?.what);
  return html`
    <div class="sheet-body arr-scroll">
      <h2 class="sheet-title">${t(TITLES[from])}</h2>
      ${items.length ? html`<div class="arr-rows">${Rows({ w, from, items })}</div>` : html`<${Empty} icon="film" title=${t(NOTHING[from])} />`}
    </div>`;
}

const Shelf =
  (from) =>
  ({ w }) => {
    const off = blocked();
    if (off) return off;
    const items = list(from, w.what);
    const icon = from === "upcoming" ? "calendar" : "film";
    if (!items.length) return html`<${Empty} icon=${icon} title=${t(NOTHING[from])} />`;
    const lines = Math.max(1, Math.floor(w.h / 4));
    return html`
    <div class=${`arr-shelf is-${w.layout ?? "posters"}`} style=${{ "--lines": lines }}>
      <button class="arr-title" onClick=${() => !editing.value && openSheet(ShelfSheet, { w, from })}>
        <${Icon} name=${icon} size=${16} /><span>${t(TITLES[from])}</span><${Icon} name="chevron-right" size=${16} />
      </button>
      ${
        w.layout === "week"
          ? html`<${Week} w=${w} items=${items} />`
          : w.layout === "list"
            ? html`<div class="arr-rows is-cut">${Rows({ w, from, items: items.slice(0, w.h + 2) })}</div>`
            : html`<div class="arr-cards">${items.slice(0, Math.min(20, w.w + w.h)).map((i) => html`<${Card} key=${i.id} w=${w} from=${from} i=${i} />`)}</div>`
      }
    </div>`;
  };

function Counted({ w, n, label, bad, note, onOpen, children }) {
  return html`
    <${Key} class=${`arr-counted${bad ? " is-bad" : ""}`} label=${[`${n} ${label}`, note].filter(Boolean).join(", ")} onPress=${onOpen}>
      <span class="arr-in">
        <span class="arr-head"><b data-fit>${n.toLocaleString(locale())}</b><span>${label}</span>${note && html`<em>${note}</em>`}</span>
        <ul class="arr-lines">${children}</ul>
      </span>
    <//>`;
}

function Queue({ w }) {
  const off = blocked();
  if (off) return off;
  const items = list("queue", w.what),
    n = count("queue", w.what);
  if (!n) return html`<${Empty} icon="check" title=${t("arr.nothing_on_the_way")} />`;
  const stuck = items.filter((i) => i.state === "stuck").length;
  return html`
    <${Counted} n=${n} label=${t("arr.on_the_way")} bad=${stuck > 0} note=${stuck > 0 && t("arr.n_stuck", { n: stuck })}
      onOpen=${() => openSheet(QueueSheet, { w })}>
      ${items.slice(0, w.h + 1).map((i) => {
        const why = i.state === "stuck" && i.why;
        return html`
          <${Line} key=${i.id} i=${i} sub=${!why} right=${html`<span class=${`arr-state is-${i.state}`}>${progress(i)}</span>`}>
            ${why ? html`<small class="arr-why">${[code(i), why].filter(Boolean).join(" · ")}</small>` : html`<${Bar} i=${i} />`}
          <//>`;
      })}
    <//>`;
}

function QueueSheet({ w }) {
  const items = list("queue", w.what);
  return html`
    <div class="sheet-body arr-scroll">
      <h2 class="sheet-title">${t("arr.on_the_way")}</h2>
      <div class="arr-actions"><${Armed} icon="refresh" label=${t("arr.check_downloads")} done=${t("arr.asked")}
        onGo=${() => run(w, "arr.refresh", { app: w.what ?? "", what: "downloads" })} /></div>
      ${
        items.length
          ? html`<ul class="arr-lines">${items.map(
              (i) => html`
        <${Line} key=${i.id} i=${i} right=${html`<span class=${`arr-state is-${i.state}`}>${progress(i)}</span>`}>
          <${Bar} i=${i} />
          ${
            i.state === "stuck" &&
            html`
            <p class="arr-why">${i.why || t("arr.no_reason_given")}</p>
            <${Armed} icon="swap" label=${t("arr.remove_and_try_another")} sure=${t("arr.tap_again_to_remove")} done=${t("arr.asked")}
              onGo=${() => run(w, "arr.drop", { item: i.id })} />`
          }
        <//>`
            )}</ul>`
          : html`<${Empty} icon="check" title=${t("arr.nothing_on_the_way")} />`
      }
    </div>`;
}

const outWhen = (i) => (i.out ? dayName(i.day) : t("arr.not_out_yet"));

function Missing({ w }) {
  const off = blocked();
  if (off) return off;
  const n = count("missing", w.what);
  if (!n) return html`<${Empty} icon="check" title=${t("arr.nothing_missing")} />`;
  return html`
    <${Counted} n=${n} label=${t("arr.missing")} onOpen=${() => openSheet(MissingSheet, { w })}>
      ${list("missing", w.what)
        .slice(0, w.h + 1)
        .map((i) => html`<${Line} key=${i.id} i=${i} right=${html`<span class="arr-state">${outWhen(i)}</span>`} />`)}
    <//>`;
}

function MissingSheet({ w }) {
  const items = list("missing", w.what),
    n = count("missing", w.what);
  return html`
    <div class="sheet-body arr-scroll">
      <h2 class="sheet-title">${t("arr.n_missing", { n: n.toLocaleString(locale()) })}</h2>
      ${n > items.length && html`<p class="sheet-sub">${t("arr.latest_n_shown", { n: items.length })}</p>`}
      ${
        n > 0 &&
        html`<div class="arr-actions"><${Armed} icon="search" label=${t("arr.search_everything_missing")} sure=${t("arr.tap_again_to_search")}
        done=${t("arr.searching")} onGo=${() => run(w, "arr.search_missing", { app: w.what ?? "" })} /></div>`
      }
      <ul class="arr-lines">${items.map(
        (i) => html`
        <${Line} key=${i.id} i=${i} right=${html`<${Armed} icon="search" label=${t("arr.search")} done=${t("arr.searching")}
          onGo=${() => run(w, "arr.search", { item: i.id })} />`}><small>${outWhen(i)}</small><//>`
      )}</ul>
    </div>`;
}

const NAMES = { sonarr: "Sonarr", radarr: "Radarr" };
const away = () =>
  Object.entries(S().apps)
    .filter(([, a]) => !a.ok)
    .map(([id]) => id);

function Health({ w }) {
  const off = blocked();
  if (off) return off;
  const found = list("health"),
    gone = away();
  const n = found.length + gone.length;
  const text = gone.length
    ? t("arr.app_isnt_answering", { app: NAMES[gone[0]] })
    : found[0]?.text ||
      Object.keys(S().apps)
        .map((a) => NAMES[a])
        .join(", ");
  return html`
    <${Key} class=${`arr-health${n ? " is-bad" : ""}`} label=${`${n ? t("arr.n_warnings", { n }) : t("arr.all_good")}. ${text}`}
      onPress=${() => openSheet(HealthSheet, { w })}>
      <${Icon} name=${n ? "alert" : "check"} size=${28} />
      <span class="arr-text"><b>${n ? t("arr.n_warnings", { n }) : t("arr.all_good")}</b><span>${text}</span></span>
    <//>`;
}

function HealthSheet({ w }) {
  const gone = away();
  return html`
    <div class="sheet-body arr-scroll">
      <h2 class="sheet-title">${t("arr.health")}</h2>
      <ul class="arr-lines">${Object.keys(S().apps).map((app) => {
        const found = list("health", app),
          off = gone.includes(app);
        return html`
          <li key=${app} class="arr-app">
            <${Icon} name=${app} size=${28} />
            <div class="arr-text"><b>${NAMES[app]}</b>
              ${
                off
                  ? html`<p class="arr-why">${t("arr.app_isnt_answering", { app: NAMES[app] })}</p>`
                  : found.length
                    ? found.map((h) => html`<p class=${h.level === "notice" ? "" : "arr-why"}>${h.text || t("arr.see_the_app")}</p>`)
                    : html`<p>${t("arr.all_good")}</p>`
              }
            </div>
            ${
              !off &&
              html`<${Armed} icon="refresh" label=${t("arr.refresh")} done=${t("arr.asked")}
              onGo=${() => run(w, "arr.refresh", { app, what: "library" })} />`
            }
          </li>`;
      })}</ul>
    </div>`;
}

registerOpener("arr", () => openSheet(ShelfSheet, { from: "recent" }));
registerWidget("arr.upcoming", Shelf("upcoming"));
registerWidget("arr.recent", Shelf("recent"));
registerWidget("arr.queue", Queue);
registerWidget("arr.missing", Missing);
registerWidget("arr.health", Health);

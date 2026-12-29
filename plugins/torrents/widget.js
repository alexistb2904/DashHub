const { html, hooks, live: state = window.DashHub.state, registerWidget, run, Empty, Icon, TextField, openSheet, t, locale, editing } = window.DashHub;

const UNITS = ["b", "kb", "mb", "gb", "tb"];
const BAD = ["error", "missing"];
const TWICE_MS = 500; // a double tap must not answer the question it opens

function size(bytes) {
  let n = bytes,
    i = 0;
  while (n >= 999.5 && i < UNITS.length - 1) {
    n /= 1000;
    i++;
  }
  return `${n.toLocaleString(locale(), { maximumFractionDigits: n < 10 && i > 1 ? 1 : 0 })} ${t(`torrents.unit_${UNITS[i]}`)}`;
}

const speed = (bytes) => t("torrents.per_second", { n: size(bytes) });

function span(seconds) {
  const m = Math.round(seconds / 60);
  if (m < 60) return t("torrents.minutes", { m });
  if (m < 1440) return t("torrents.hours", { h: Math.floor(m / 60), m: String(m % 60).padStart(2, "0") });
  return t("torrents.days", { d: Math.floor(m / 1440), h: Math.floor((m % 1440) / 60) });
}

const about = (r) => (r.eta ? span(r.eta) : t(`torrents.state_${r.state}`));
const mood = (r) => (BAD.includes(r.state) ? " is-bad" : r.state === "paused" ? " is-paused" : "");
const fill = (percent) => ({ transform: `scaleX(${percent / 100})` });
const press = (w, action, params) => () => !editing.value && run(w, `torrents.${action}`, params);

function blocked(s) {
  if (!s) return html`<${Empty} icon="download" title=${t("torrents.off")} hint=${t("torrents.turn_it_on")} />`;
  if (!s.connected) return html`<${Empty} icon=${s.kind} title=${t("torrents.not_connected")} hint=${t("torrents.see_extensions")} />`;
  return null;
}

function Row({ r }) {
  return html`
    <li class=${`torrents-row${mood(r)}`}>
      <i style=${fill(r.percent)}></i>
      <span class="torrents-name">${r.name}</span>
      <span class="torrents-about">${about(r)}</span>
      <b>${r.percent} %</b>
    </li>`;
}

function Done({ r }) {
  return html`
    <li class="torrents-row is-done">
      <${Icon} name="check" size=${16} />
      <span class="torrents-name">${r.name}</span>
      <span class="torrents-about">${size(r.size)}</span>
    </li>`;
}

function Buttons({ w, s, open }) {
  return html`
    <div class="torrents-buttons">
      ${
        s.total > 0 &&
        html`
        <button class=${s.paused ? "is-on" : ""} aria-label=${t(s.paused ? "torrents.resume_all" : "torrents.pause_all")}
          onClick=${press(w, "pause", { what: s.paused ? "resume" : "pause" })}>
          <${Icon} name=${s.paused ? "play" : "pause"} size=${20} /><span>${t(s.paused ? "torrents.resume_all" : "torrents.pause_all")}</span>
        </button>`
      }
      ${!s.total && open && html`<button aria-label=${t("torrents.add_a_magnet")} onClick=${open}><${Icon} name="plus" size=${20} /><span>${t("torrents.add_a_magnet")}</span></button>`}
      <button class=${s.slow ? "is-on" : ""} aria-label=${t("torrents.slow_mode")} aria-pressed=${s.slow} onClick=${press(w, "slow", { what: s.slow ? "off" : "on" })}>
        <${Icon} name="walk" size=${20} /><span>${t("torrents.slow_mode")}</span>
      </button>
    </div>`;
}

function Downloads({ w }) {
  const s = state.value.torrents;
  const rows = state.value.torrents_list ?? [],
    done = state.value.torrents_done ?? [];
  const lang = locale();
  // every sensor of the PC redraws the widgets: the rows only follow their own part of the state
  const list = hooks.useMemo(
    () => html`
    <ul class="torrents-list">
      ${rows.slice(0, 24).map((r) => html`<${Row} key=${r.id} r=${r} />`)}
      ${w.finished !== false && done.map((r) => html`<${Done} key=${r.id} r=${r} />`)}
    </ul>`,
    [rows, done, w.finished, lang]
  );
  const wait = blocked(s);
  if (wait) return wait;
  const busy = s.total > 0;
  const rate = speed(s.down);
  const open = () => !editing.value && openSheet(Sheet, { w });
  const label = busy ? t("torrents.summary", { n: s.total, percent: s.percent, speed: rate }) : t("torrents.nothing");
  return html`
    <div class=${`torrents${busy ? "" : " is-idle"}${s.paused ? " is-paused" : ""}`}>
      <button class="torrents-open" aria-label=${label} onClick=${open}>
        <i class="torrents-tide" style=${fill(s.percent)}></i>
        <span class="torrents-head">
          <span class="torrents-big" data-fit>${!busy ? t("torrents.nothing") : s.paused ? t("torrents.state_paused") : rate}</span>
          ${busy && html`<span class="torrents-left" data-fit="0.8">${s.eta ? span(s.eta) : s.faults && !s.downloading ? t("torrents.state_error") : `${s.percent} %`}</span>`}
        </span>
        <span class="torrents-facts">
          ${s.up > 0 && html`<span>${t("torrents.sending", { n: speed(s.up) })}</span>`}
          ${s.free > 0 && html`<span>${t("torrents.free", { n: size(s.free) })}</span>`}
        </span>
        ${list}
      </button>
      ${w.buttons !== false && html`<${Buttons} w=${w} s=${s} open=${open} />`}
    </div>`;
}

function Card({ w, r, done }) {
  const [asking, setAsking] = hooks.useState(0);
  const remove = (files) => () => {
    if (performance.now() - asking < TWICE_MS) return;
    setAsking(0);
    press(w, "remove", { torrent: r.id, files })();
  };
  const paused = r.state === "paused";
  if (asking)
    return html`
    <li class="torrents-card" role="alertdialog" aria-label=${t("torrents.remove_n", { name: r.name })}>
      <span class="torrents-name">${t("torrents.remove_n", { name: r.name })}</span>
      <div class="torrents-ask">
        <button onClick=${() => setAsking(0)}>${t("torrents.cancel")}</button>
        <button onClick=${remove(false)}>${t("torrents.keep_files")}</button>
        <button class="is-danger" onClick=${remove(true)}>${t("torrents.delete_files")}</button>
      </div>
    </li>`;
  return html`
    <li class=${`torrents-card${done ? "" : mood(r)}`}>
      ${!done && html`<i style=${fill(r.percent)}></i>`}
      <div class="torrents-words">
        <span class="torrents-name">${r.name}</span>
        <span class="torrents-about">
          ${done ? size(r.size) : [`${r.percent} %`, r.size && size(r.size), r.down && speed(r.down), about(r)].filter(Boolean).join(" · ")}
        </span>
      </div>
      ${
        !done &&
        html`
        <button class="torrents-tool" aria-label=${t(paused ? "torrents.resume" : "torrents.pause")} onClick=${press(w, "pause", { torrent: r.id, what: paused ? "resume" : "pause" })}>
          <${Icon} name=${paused ? "play" : "pause"} size=${22} />
        </button>`
      }
      <button class="torrents-tool" aria-label=${t("torrents.remove")} onClick=${() => setAsking(performance.now())}><${Icon} name="trash" size=${20} /></button>
    </li>`;
}

function Sheet({ w }) {
  const [link, setLink] = hooks.useState("");
  const s = state.value.torrents;
  const rows = state.value.torrents_list ?? [],
    done = state.value.torrents_done ?? [];
  const add = async (e) => {
    e.preventDefault();
    if (link.trim() && (await run(w, "torrents.add", { link: link.trim() }))) setLink("");
  };
  return html`
    <div class="sheet-body torrents-sheet">
      <h2 class="sheet-title">${t("torrents.downloads")}</h2>
      ${
        blocked(s) ??
        html`
        <div class="torrents-bar">
          <${Buttons} w=${w} s=${s} />
          <form class="torrents-add" onSubmit=${add}>
            <${TextField} value=${link} onInput=${setLink} label=${t("torrents.magnet_link")} placeholder=${t("torrents.add_a_magnet")} />
            <button disabled=${!link.trim()}><${Icon} name="plus" size=${20} /><span>${t("torrents.add")}</span></button>
          </form>
        </div>
        <div class="torrents-scroll">
          <ul class="torrents-cards">
            ${rows.map((r) => html`<${Card} key=${r.id} w=${w} r=${r} />`)}
          </ul>
          ${!rows.length && html`<p class="torrents-none">${t("torrents.nothing")}</p>`}
          ${
            done.length > 0 &&
            html`
            <h3>${t("torrents.finished")}</h3>
            <ul class="torrents-cards">${done.map((r) => html`<${Card} key=${r.id} w=${w} r=${r} done />`)}</ul>`
          }
        </div>`
      }
    </div>`;
}

registerWidget("torrents.downloads", Downloads);

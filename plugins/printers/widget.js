const { html, hooks, live: state = window.DashHub.state, registerWidget, run, Icon, Key, Empty, openSheet, t, locale, now, editing } = window.DashHub;

const ICONS = { idle: "layers", finished: "check", error: "alert", offline: "wifi-off" };
const COMMANDS = { printing: [["pause", "pause"], ["cancel", "stop"]], paused: [["resume", "play"], ["cancel", "stop"]] };
const ARM_MS = 4000;
const TWICE_MS = 500; // a double tap must not answer the question it opens

function useTick(ms) {
  const [, setTick] = hooks.useState(0);
  hooks.useEffect(() => {
    const id = setInterval(() => setTick((n) => n + 1), ms);
    return () => clearInterval(id);
  }, [ms]);
}

// A callback ref, because the list only appears once a printer is set up.
function useSize() {
  const [el, setEl] = hooks.useState(null);
  const [size, setSize] = hooks.useState(null);
  hooks.useLayoutEffect(() => {
    if (!el) return;
    const watch = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      setSize((old) => (old && old.width === width && old.height === height ? old : { width, height }));
    });
    watch.observe(el);
    return () => watch.disconnect();
  }, [el]);
  return [setEl, size];
}

const kind = (p) => (p.online ? p.state : "offline");
const pct = (p) => (p.progress == null ? null : Math.floor(p.progress * 100));
const deg = (v) => (v == null ? "-" : Math.round(v));

const left = (p) => (p.state === "printing" && p.eta != null ? Math.max(0, p.eta - now()) : p.remaining);

function duration(s) {
  const m = Math.max(0, Math.round(s / 60));
  return m < 60 ? t("printers.min", { m }) : t("printers.h_min", { h: Math.floor(m / 60), m: m % 60 });
}

function clock(ts) {
  const at = new Date(ts * 1000);
  const time = at.toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" });
  return at.toDateString() === new Date(now() * 1000).toDateString()
    ? time
    : `${at.toLocaleDateString(locale(), { weekday: "short" })} ${time}`;
}

function stateText(p) {
  if (!p.online) return p.problem ? t(`printers.problem_${p.problem}`) : t("printers.offline");
  return t(`printers.state_${p.state}`);
}

function timeLine(p) {
  const k = kind(p);
  const s = left(p);
  if (k === "printing" && s != null) return [t("printers.time_left_n", { time: duration(s) }), t("printers.done_at", { at: clock(now() + s) })];
  if (k === "paused" && s != null) return [t("printers.paused_left", { time: duration(s) }), null];
  if (k === "offline") return [t("printers.offline"), null];
  return [t(`printers.state_${p.state}`), null];
}

function Ring({ p }) {
  const k = kind(p);
  const n = pct(p);
  const fill = k === "finished" ? 100 : n ?? 0;
  const shown = (k === "printing" || k === "paused") && n != null;
  return html`
    <span class="printers-ring" aria-hidden="true">
      <svg viewBox="0 0 100 100">
        <circle class="printers-track" cx="50" cy="50" r="43" />
        ${fill > 0 && html`<circle class="printers-arc" cx="50" cy="50" r="43" pathLength="100" stroke-dasharray=${`${fill} 100`} />`}
      </svg>
      <span class="printers-mid">
        ${shown ? html`<span class="printers-pct">${n}<small>%</small></span>` : html`<${Icon} name=${ICONS[k] ?? "layers"} size=${22} />`}
        ${k === "paused" && html`<span class="printers-paused"><${Icon} name="pause" size=${12} /></span>`}
      </span>
    </span>`;
}

function Card({ p, w }) {
  const k = kind(p);
  const n = pct(p);
  const temps = w.temps !== false && p.online && (p.nozzle != null || p.bed != null);
  const layer = p.layer != null && p.layers ? t("printers.layer_of", { layer: p.layer, layers: p.layers }) : null;
  const [main, at] = timeLine(p);
  return html`
    <div class="printers-cell"><div class=${`printers-card printers-${k}`}>
      <span class="printers-name" data-fit="0.8">${p.name}</span>
      <span class="printers-state" data-fit="0.8">${stateText(p)}</span>
      <${Ring} p=${p} />
      <span class="printers-big" data-fit data-state=${k === "offline" ? t("printers.offline") : t(`printers.state_${p.state}`)}>${n != null && (k === "printing" || k === "paused") ? `${n}%` : ""}</span>
      <span class="printers-time" data-fit>${main}${at && html`<span class="printers-at">${at}</span>`}</span>
      ${w.file !== false && p.file && k !== "idle" && html`<span class="printers-file">${p.file}</span>`}
      ${layer && k !== "idle" && html`<span class="printers-layer" data-fit>${layer}</span>`}
      ${temps && html`
        <span class="printers-temps">
          <span><${Icon} name="fire" size=${14} />${t("printers.temp_of", { now: deg(p.nozzle), target: deg(p.nozzle_target) })}</span>
          <span><${Icon} name="thermometer" size=${14} />${t("printers.temp_of", { now: deg(p.bed), target: deg(p.bed_target) })}</span>
        </span>`}
      <span class="printers-bar" aria-hidden="true"><i style=${{ width: `${k === "finished" ? 100 : n ?? 0}%` }} /></span>
    </div></div>`;
}

function chosen(w) {
  const list = state.value.printers?.list ?? [];
  return w.printer ? list.filter((p) => String(p.slot) === String(w.printer)) : list;
}

function summary(list) {
  return list.map((p) => `${p.name}: ${stateText(p)}${pct(p) != null && kind(p) === "printing" ? `, ${pct(p)}%` : ""}`).join(". ");
}

function Status({ w }) {
  useTick(30000);
  const [ref, size] = useSize();
  const s = state.value.printers;
  if (!s) return html`<${Empty} icon="layers" title=${t("printers.not_running")} hint=${t("printers.turn_it_on")} />`;
  const list = chosen(w);
  if (!list.length) return html`<${Empty} icon="layers" title=${t("printers.no_printer_set_up")} hint=${t("printers.add_one_in_settings")} />`;
  const ratio = size ? size.width / Math.max(size.height, 1) : 1;
  const cols = Math.max(1, Math.min(list.length, Math.round(ratio / 1.4) || 1));
  const body = html`
    <div ref=${ref} class=${`printers-list${list.length > 1 ? " multi" : ""}`} style=${{ "--cols": cols, "--rows": Math.ceil(list.length / cols) }}>
      ${list.map((p) => html`<${Card} key=${p.slot} p=${p} w=${w} />`)}
    </div>`;
  if (w.expand === false) return html`<div class="printers" role="group" aria-label=${summary(list)}>${body}</div>`;
  return html`<${Key} class="printers" label=${summary(list)} onPress=${() => openSheet(Details, { w })}>${body}<//>`;
}

function Fact({ icon, label, value }) {
  if (value == null || value === "") return null;
  return html`<li><span class="printers-fact-label"><${Icon} name=${icon} size=${15} />${label}</span><span class="printers-fact-value" data-fit="0.8">${value}</span></li>`;
}

function Command({ w, p, what, icon }) {
  const [armed, setArmed] = hooks.useState(0);
  hooks.useEffect(() => {
    if (!armed) return undefined;
    const id = setTimeout(() => setArmed(0), ARM_MS);
    return () => clearTimeout(id);
  }, [armed]);
  const press = () => {
    if (editing.value) return;
    if (!armed) return setArmed(performance.now());
    if (performance.now() - armed < TWICE_MS) return;
    setArmed(0);
    run(w, "printers.job", { printer: String(p.slot), what });
  };
  return html`<button class=${`printers-command${armed ? " is-armed" : ""}`} onClick=${press}><${Icon} name=${icon} size=${18} />${t(armed ? `printers.tap_again_${what}` : `printers.${what}`)}</button>`;
}

function Details({ w }) {
  useTick(30000);
  const list = chosen(w);
  return html`
    <div class="sheet-body printers-sheet">
      <h2 class="sheet-title">${t("printers.name")}</h2>
      ${!list.length && html`<p class="sheet-sub">${t("printers.add_one_in_settings")}</p>`}
      ${list.map((p) => {
        const k = kind(p);
        const s = left(p);
        const active = k === "printing" || k === "paused";
        return html`
          <section key=${p.slot} class="printers-detail">
            <div class="printers-detail-card"><${Card} p=${p} w=${{}} /></div>
            <ul class="printers-facts">
              <${Fact} icon="flag" label=${t("printers.status")} value=${stateText(p)} />
              <${Fact} icon="note" label=${t("printers.file")} value=${k !== "idle" ? p.file : null} />
              <${Fact} icon="chart" label=${t("printers.progress")} value=${pct(p) != null && k !== "idle" ? `${pct(p)}%` : null} />
              <${Fact} icon="timer" label=${t("printers.time_left")} value=${active && s != null ? duration(s) : null} />
              <${Fact} icon="clock" label=${t("printers.finishes_at")} value=${k === "printing" && s != null ? clock(now() + s) : null} />
              <${Fact} icon="clock" label=${t("printers.printed_for")} value=${active && p.elapsed != null ? duration(p.elapsed) : null} />
              <${Fact} icon="layers" label=${t("printers.layer")} value=${p.layer != null && p.layers ? t("printers.layer_of", { layer: p.layer, layers: p.layers }) : null} />
              <${Fact} icon="fire" label=${t("printers.nozzle")} value=${p.online && p.nozzle != null ? t("printers.temp_of", { now: deg(p.nozzle), target: deg(p.nozzle_target) }) : null} />
              <${Fact} icon="thermometer" label=${t("printers.bed")} value=${p.online && p.bed != null ? t("printers.temp_of", { now: deg(p.bed), target: deg(p.bed_target) }) : null} />
              <${Fact} icon="alert" label=${t("printers.message")} value=${k === "error" ? p.message : null} />
            </ul>
            ${p.type !== "bambu" && COMMANDS[k] && html`
              <div class="printers-commands">${COMMANDS[k].map(([what, icon]) => html`<${Command} key=${what} w=${w} p=${p} what=${what} icon=${icon} />`)}</div>`}
          </section>`;
      })}
    </div>`;
}

registerWidget("printers.status", Status);

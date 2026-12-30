const { html, hooks, live: state = window.DashHub.state, registerWidget, Icon, t, Empty, Meters } = window.DashHub;

const ARC = "M13.6 71 A42 42 0 1 1 86.4 71";
const GAP = 8;
// Ideal cell size of each look and how much it is preferred when several fit.
const KINDS = [
  ["ring", 96, 104, 1],
  ["row", 220, 60, 0.95],
  ["chip", 64, 56, 0.7],
];

function plan(width, height, count) {
  let best = { score: 0, kind: "chip", cols: 1 };
  for (let cols = 1; cols <= count; cols++) {
    const rows = Math.ceil(count / cols);
    const cw = (width - GAP * (cols - 1)) / cols;
    const ch = (height - GAP * (rows - 1)) / rows;
    for (const [kind, w, h, weight] of KINDS) {
      const score = Math.min(cw / w, ch / h, 1) * weight;
      if (score > best.score) best = { score, kind, cols };
    }
  }
  return best;
}

function layout(width, height, list) {
  for (let shown = list.length; shown > 1; shown--) {
    const best = plan(width, height, shown);
    if (best.score >= 0.4) return { ...best, shown };
  }
  return { ...plan(width, height, 1), shown: 1 };
}

// A callback ref, because the element is missing while there is no device to list.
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

function Device({ d, low }) {
  const warn = d.level <= low && !d.charging && !d.offline;
  return html`
    <li class=${`bt-item${warn ? " low" : ""}${d.offline ? " off" : ""}`} title=${d.name}>
      <span class="bt-icon"><${Icon} name=${d.icon} size=${20} /></span>
      <span class="bt-name">${d.name}</span>
      <span class="bt-level" data-fit>
        ${d.charging && html`<span class="bt-bolt"><${Icon} name="bolt" size=${14} /></span>`}
        ${d.offline && html`<span class="bt-off">${t("battery.disconnected")}</span>`}${t("battery.level", { level: d.level })}
      </span>
      <span class="bt-track"><span class="bt-fill" style=${{ width: `${d.level}%` }} /></span>
      <svg class="bt-arc" viewBox="0 0 100 78" aria-hidden="true">
        <path d=${ARC} pathLength="100" />
        ${d.level > 0 && html`<path class="bt-arc-fill" d=${ARC} pathLength="100" stroke-dasharray=${`${d.level} 100`} />`}
      </svg>
    </li>`;
}

function Levels({ list, low, drawing }) {
  const items = list.map((d) => ({
    key: d.name,
    name: d.name,
    icon: !drawing && d.charging ? "battery-charging" : d.icon,
    level: d.level,
    battery: drawing,
    kind: d.kind || d.icon,
    charging: drawing && d.charging,
    high: d.level <= low && !d.charging && !d.offline,
    off: d.offline,
    note: d.offline ? t("battery.disconnected") : "",
  }));
  return html`<${Meters} items=${items} lowestFirst />`;
}

function Batteries({ w }) {
  const b = state.value.battery ?? {};
  const list = b.list ?? [];
  const low = 20;
  const [ref, size] = useSize();
  if (!list.length) {
    return html`<${Empty} icon="battery" title=${t("battery.no_wireless_devices")} hint=${t("battery.connected_mice_headsets_and_controllers_show")} />`;
  }
  // An app from before the other layouts has no Meters.
  if (Meters && (w.design === "drawing" || w.design === "lines")) return html`<${Levels} list=${list} low=${low} drawing=${w.design === "drawing"} />`;
  const fit = size ? layout(size.width, size.height, list) : { kind: "row", cols: 1, shown: list.length };
  const shown = fit.shown < list.length ? [...list].sort((a, c) => Number(!!a.offline) - Number(!!c.offline) || a.level - c.level).slice(0, fit.shown) : list;
  return html`
    <div class="bt-box" ref=${ref}>
      <ul class=${`bt bt-${fit.kind}`} style=${{ "--cols": fit.cols, "--rows": Math.ceil(shown.length / fit.cols) }}>
        ${shown.map((d) => html`<${Device} key=${d.name} d=${d} low=${low} />`)}
      </ul>
      ${fit.shown < list.length && html`<span class="bt-more">+${list.length - fit.shown}</span>`}
    </div>`;
}

registerWidget("battery.list", Batteries);

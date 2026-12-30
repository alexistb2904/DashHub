const { html, hooks, state, registerWidget, registerOpener, Key, Empty, Icon, Markdown, openSheet, t, locale, now, editing, colorOf, curve } = window.DashHub;
const { useEffect, useMemo, useRef, useState } = hooks;

const RANGES = ["now-15m", "now-1h", "now-3h", "now-6h", "now-24h", "now-7d", "now-30d", "now/d"];
const HOUR = 3600e3;
const DAY = 24 * HOUR;
const WIDTH = 1000;
const HEIGHT = 400;

// ---- Numbers and units ----

const SI = ["", "k", "M", "G", "T", "P"];
const IEC = ["", "Ki", "Mi", "Gi", "Ti", "Pi"];
const SCALED = {
  bytes: ["B", 1024, 0],
  kbytes: ["B", 1024, 1],
  mbytes: ["B", 1024, 2],
  gbytes: ["B", 1024, 3],
  tbytes: ["B", 1024, 4],
  decbytes: ["B", 1000, 0],
  deckbytes: ["B", 1000, 1],
  decmbytes: ["B", 1000, 2],
  decgbytes: ["B", 1000, 3],
  dectbytes: ["B", 1000, 4],
  bits: ["b", 1024, 0],
  decbits: ["b", 1000, 0],
  deckbits: ["b", 1000, 1],
  decmbits: ["b", 1000, 2],
  decgbits: ["b", 1000, 3],
  Bps: ["B/s", 1000, 0],
  KBs: ["B/s", 1000, 1],
  MBs: ["B/s", 1000, 2],
  GBs: ["B/s", 1000, 3],
  binBps: ["B/s", 1024, 0],
  KiBs: ["B/s", 1024, 1],
  MiBs: ["B/s", 1024, 2],
  GiBs: ["B/s", 1024, 3],
  bps: ["b/s", 1000, 0],
  Kbits: ["b/s", 1000, 1],
  Mbits: ["b/s", 1000, 2],
  Gbits: ["b/s", 1000, 3],
  binbps: ["b/s", 1024, 0],
  hertz: ["Hz", 1000, 0],
  rothz: ["Hz", 1000, 0],
  watt: ["W", 1000, 0],
  kwatt: ["W", 1000, 1],
  megwatt: ["W", 1000, 2],
  watth: ["Wh", 1000, 0],
  kwatth: ["Wh", 1000, 1],
  voltamp: ["VA", 1000, 0],
  volt: ["V", 1000, 0],
  amp: ["A", 1000, 0],
  joule: ["J", 1000, 0],
  pps: ["p/s", 1000, 0],
  hashrate: ["H/s", 1000, 0],
  Hs: ["H/s", 1000, 0],
  flops: ["FLOPS", 1000, 0],
};
const SUFFIX = {
  celsius: "°C",
  fahrenheit: "°F",
  kelvin: "K",
  humidity: "%H",
  lux: "lx",
  pressurehpa: "hPa",
  pressurembar: "mbar",
  pressurebar: "bar",
  pressurepsi: "psi",
  velocitykmh: "km/h",
  velocityms: "m/s",
  velocitymph: "mph",
  rotrpm: "rpm",
  dB: "dB",
  dBm: "dBm",
  lengthkm: "km",
  lengthm: "m",
  lengthmm: "mm",
  litre: "L",
  mlitre: "mL",
  m3: "m³",
  massg: "g",
  masskg: "kg",
  mamp: "mA",
  mvolt: "mV",
  ppm: "ppm",
  conμgm3: "µg/m³",
  degree: "°",
  reqps: "req/s",
  ops: "ops/s",
  rps: "rd/s",
  wps: "wr/s",
  iops: "io/s",
  cps: "c/s",
  mps: "msg/s",
  eps: "evt/s",
  recps: "rec/s",
  reqpm: "req/m",
  opm: "ops/m",
  cpm: "c/m",
  flowlpm: "L/min",
  ohm: "Ω",
  pixel: "px",
  lm: "lm",
};
const TIMES = {
  ns: 1e-9,
  µs: 1e-6,
  us: 1e-6,
  ms: 1e-3,
  s: 1,
  m: 60,
  h: 3600,
  d: 86400,
  dtdurations: 1,
  dtdurationms: 1e-3,
  dtdhms: 1,
  dtdhmss: 1,
  dthms: 1,
  clocks: 1,
  clockms: 1e-3,
  timeticks: 0.01,
};
const PLAIN = new Set(["", "none", "short", "string", "sishort", "locale", "bool", "bool_yes_no", "bool_on_off"]);

const formats = new Map();

function number(v, options) {
  const key = `${locale()} ${options.unit} ${options.minimumFractionDigits} ${options.maximumFractionDigits} ${options.maximumSignificantDigits}`;
  if (!formats.has(key)) formats.set(key, new Intl.NumberFormat(locale(), options));
  return formats.get(key).format(v);
}

function digits(v, decimals) {
  const size = Math.abs(v);
  const auto = size >= 1000 ? 0 : size >= 100 ? 1 : size >= 1 ? 2 : undefined;
  const options =
    decimals != null
      ? { minimumFractionDigits: Math.min(10, Math.max(0, decimals)), maximumFractionDigits: Math.min(10, Math.max(0, decimals)) }
      : auto === undefined
        ? { maximumSignificantDigits: 3 }
        : { maximumFractionDigits: auto };
  return number(v, options);
}

function scaled(v, [unit, base, from], decimals) {
  const names = base === 1024 ? IEC : SI;
  let at = from;
  while (Math.abs(v) >= base && at < names.length - 1) ((v /= base), at++);
  while (Math.abs(v) < 1 && v && at > 0) ((v *= base), at--);
  return `${digits(v, decimals)} ${names[at]}${unit}`;
}

function lasting(seconds, decimals) {
  const size = Math.abs(seconds);
  if (size < 60) {
    const [unit, by] = !size || size >= 1 ? ["s", 1] : size >= 1e-3 ? ["ms", 1e3] : size >= 1e-6 ? ["µs", 1e6] : ["ns", 1e9];
    return `${digits(seconds * by, decimals)} ${unit}`;
  }
  const [unit, by] = size < 3600 ? ["minute", 60] : size < 86400 ? ["hour", 3600] : ["day", 86400];
  return number(seconds / by, { style: "unit", unit, unitDisplay: "short", maximumFractionDigits: decimals ?? 1 });
}

function date(ms, wide) {
  return new Date(ms).toLocaleString(locale(), wide ? { dateStyle: "medium", timeStyle: "short" } : { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

function ago(seconds) {
  const size = Math.abs(seconds);
  const [unit, by] = size < 60 ? ["second", 1] : size < 3600 ? ["minute", 60] : size < 86400 ? ["hour", 3600] : ["day", 86400];
  const key = `${locale()} ago`;
  if (!formats.has(key)) formats.set(key, new Intl.RelativeTimeFormat(locale(), { numeric: "auto", style: "short" }));
  return formats.get(key).format(Math.round(seconds / by), unit);
}

function fmt(v, { unit = "", decimals } = {}) {
  if (v == null) return "–";
  if (typeof v === "string") return v;
  if (typeof v === "boolean" || (unit.startsWith("bool") && unit)) return v ? "✓" : "✗";
  if (unit === "dateTimeFromNow") return ago(v / 1000 - now());
  if (unit.startsWith("dateTime") || unit.startsWith("time:")) return date(v, true);
  if (unit === "percent") return `${digits(v, decimals)} %`;
  if (unit === "percentunit") return `${digits(v * 100, decimals)} %`;
  if (SCALED[unit]) return scaled(v, SCALED[unit], decimals);
  if (TIMES[unit]) return lasting(v * TIMES[unit], decimals);
  if (unit === "short" && Math.abs(v) >= 1e4) return v.toLocaleString(locale(), { notation: "compact", maximumFractionDigits: decimals ?? 1 });
  if (PLAIN.has(unit)) return digits(v, decimals);
  if (/^currency[A-Z]{3}$/.test(unit)) return v.toLocaleString(locale(), { style: "currency", currency: unit.slice(8), maximumFractionDigits: decimals ?? 2 });
  const [kind, ...rest] = unit.split(":");
  const text = rest.join(":");
  if (kind === "prefix") return `${text}${digits(v, decimals)}`;
  if (kind === "si") return scaled(v, [text, 1000, 0], decimals);
  return `${digits(v, decimals)} ${kind === "suffix" ? text : (SUFFIX[unit] ?? unit)}`;
}

function clock(ms, span) {
  const d = new Date(ms);
  if (span > 2 * DAY) return d.toLocaleDateString(locale(), { day: "numeric", month: "short" });
  return d.toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit", ...(span < HOUR / 6 ? { second: "2-digit" } : {}) });
}

// ---- Loading ----

function useFeed(url, every, box) {
  const [got, setGot] = useState({});
  const [seen, setSeen] = useState(false);
  useEffect(() => {
    if (!box.current) return undefined;
    const watch = new IntersectionObserver(([entry]) => setSeen(entry.isIntersecting), { rootMargin: "120px" });
    watch.observe(box.current);
    return () => watch.disconnect();
  }, []);
  useEffect(() => {
    if (!url || !seen) return undefined;
    const stop = new AbortController();
    let timer;
    let busy = false;
    const load = async () => {
      if (busy) return;
      clearTimeout(timer);
      let failed = false;
      if (!document.hidden) {
        busy = true;
        try {
          const r = await fetch(url, { signal: stop.signal, cache: "no-store" });
          const data = r.ok ? await r.json() : { error: t(r.status === 403 ? "grafana.not_for_this_screen" : "grafana.isnt_answering") };
          failed = !!data.error;
          if (!stop.signal.aborted)
            setGot((old) => (data.error && old.url === url && old.data ? { ...old, error: data.error } : { url, data: data.error ? null : data, error: data.error }));
        } catch {
          failed = true;
          if (!stop.signal.aborted) setGot((old) => ({ ...old, url, error: t("grafana.isnt_answering") }));
        }
        busy = false;
      }
      if (!stop.signal.aborted) timer = setTimeout(load, (failed ? Math.min(every, 15) : every) * 1000);
    };
    const back = () => !document.hidden && load();
    document.addEventListener("visibilitychange", back);
    load();
    return () => {
      document.removeEventListener("visibilitychange", back);
      stop.abort();
      clearTimeout(timer);
    };
  }, [url, seen, every]);
  return { ...got, stale: got.url !== url };
}

function address(route, w, more = {}) {
  const q = new URLSearchParams({ dashboard: w.dashboard ?? "", ...more });
  for (const v of w.vars ?? []) q.append("vars", typeof v === "string" ? v : v.value);
  return `/p/grafana/${route}?${q}`;
}

const NO_FILL = { fill: 0 };

function dressed(d, w) {
  if (!d) return d;
  const named = (name) => colorOf({ colors: w.colors }, String(name ?? ""), 0);
  const paint = (x, i) => ({ ...x, color: colorOf(w, x.name, i) ?? x.color });
  const line = (s, i) => ({
    ...paint(s, i),
    ...(w.shape && { draw: w.shape === "bars" || w.shape === "points" ? w.shape : "line", step: w.shape === "steps", smooth: w.shape === "smooth" }),
    ...(w.fill && (w.fill === "0" ? NO_FILL : { fill: Number(w.fill) })),
  });
  return {
    ...d,
    ...(w.legend && { legend: w.legend === "show" }),
    ...(d.items && { items: d.items.map(paint) }),
    ...(d.kind === "lines" && { series: d.series.map(line) }),
    ...(d.kind === "bars" && {
      series: d.series.map((s, i) => {
        const own = paint(s, i);
        const alone = d.series.length === 1 && d.labels.map((label, k) => named(label) ?? (own.color === s.color ? s.colors?.[k] : undefined));
        return { ...own, colors: alone || (own.color === s.color ? s.colors : undefined) };
      }),
    }),
    ...(d.lanes && { lanes: d.lanes.map((lane) => ({ ...lane, parts: lane.parts.map((p) => ({ ...p, color: named(p.text ?? p.value) ?? p.color })) })) }),
  };
}

const everyOf = (w) => Math.max(10, Number(w.every) || 30);

// ---- Drawings ----

function ticks(lo, hi, count, unit) {
  const size = SCALED[unit]?.[1] === 1024 ? 1024 ** Math.max(0, Math.floor(Math.log(Math.max(Math.abs(lo), Math.abs(hi), 1)) / Math.log(1024))) : 1;
  if (size > 1) return ticks(lo / size, hi / size, count).map((v) => v * size);
  const rough = (hi - lo) / count;
  const base = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 2.5, 5, 10].map((n) => n * base).find((n) => n >= rough);
  const out = [];
  for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + step * 1e-6; v += step) out.push(Number(v.toPrecision(10)));
  return out;
}

function scaleOf(series) {
  let lo = Infinity;
  let hi = -Infinity;
  for (const s of series) {
    for (let i = 0; i < s.v.length; i++) {
      if (s.v[i] == null) continue;
      lo = Math.min(lo, s.v[i], s.base ? s.base[i] : Infinity);
      hi = Math.max(hi, s.v[i]);
    }
    if (s.draw === "bars") lo = Math.min(lo, 0);
  }
  if (lo === Infinity) [lo, hi] = [0, 1];
  const mins = series.map((s) => s.min).filter((v) => v != null);
  const maxs = series.map((s) => s.max).filter((v) => v != null);
  if (lo === hi) [lo, hi] = lo ? [Math.min(0, lo), Math.max(0, hi)] : [0, 1];
  const pad = (hi - lo) * 0.05;
  const from = mins.length ? Math.min(...mins) : lo >= 0 && lo - pad < 0 ? 0 : lo && lo - pad;
  const to = maxs.length ? Math.max(...maxs) : hi + pad;
  return { from, to: to > from ? to : from + 1 };
}

function trace(s, times, x, y) {
  if (s.smooth) return soft(s, times, x, y);
  const points = [];
  let line = "";
  let area = "";
  let first = null;
  let before = null;
  const floor = y(Math.max(0, y.from));
  const close = () => {
    if (first == null || !points.length) return;
    if (s.base)
      area +=
        points
          .reverse()
          .map(([px, i]) => `L${px} ${y(s.base[i] ?? 0)}`)
          .join("") + "Z";
    else area += `L${before} ${floor}L${first} ${floor}Z`;
    points.length = 0;
    first = null;
  };
  for (let i = 0; i < times.length; i++) {
    if (s.v[i] == null) {
      if (!s.span) close();
      continue;
    }
    const px = x(times[i]).toFixed(1);
    const py = y(s.v[i]).toFixed(1);
    if (first == null) {
      line += `M${px} ${py}h0`;
      area += `M${px} ${py}`;
      first = px;
    } else {
      const go = s.step ? `H${px}V${py}` : `L${px} ${py}`;
      line += go;
      area += go;
    }
    before = px;
    points.push([px, i]);
  }
  close();
  return { line, area };
}

function soft(s, times, x, y) {
  const floor = y(Math.max(0, y.from));
  const runs = [[]];
  times.forEach((at, i) => {
    if (s.v[i] != null) runs[runs.length - 1].push([x(at), y(s.v[i]), y(s.base ? (s.base[i] ?? 0) : Math.max(0, y.from))]);
    else if (!s.span && runs[runs.length - 1].length) runs.push([]);
  });
  const drawn = runs.filter((run) => run.length);
  const start = (run) => `M${run[0][0].toFixed(1)} ${run[0][1].toFixed(1)}`;
  const go = (run) => (run.length > 1 ? curve(run, "smooth") : "h0");
  const back = (run) => run.map(([px, , low]) => [px, low]).reverse();
  return {
    line: drawn.map((run) => start(run) + go(run)).join(""),
    area: drawn
      .map((run) => {
        const under = back(run);
        return `${start(run)}${go(run)}L${under[0][0].toFixed(1)} ${under[0][1].toFixed(1)}${s.base ? go(under) : `H${run[0][0].toFixed(1)}V${floor.toFixed(1)}`}Z`;
      })
      .join(""),
  };
}

function columns(s, times, x, y, nth = 0, count = 1) {
  const wide = Math.max(1, ((times.length > 1 ? (x(times[times.length - 1]) - x(times[0])) / (times.length - 1) : 20) * 0.7) / count);
  return times
    .map((at, i) => {
      if (s.v[i] == null) return "";
      const top = y(s.v[i]);
      const foot = y(s.base ? s.base[i] : Math.max(0, y.from));
      return `M${(x(at) + (nth - count / 2) * wide).toFixed(1)} ${foot.toFixed(1)}V${top.toFixed(1)}h${wide.toFixed(1)}V${foot.toFixed(1)}Z`;
    })
    .join("");
}

const nearest = (times, at) => times.reduce((best, v, i) => (Math.abs(v - at) < Math.abs(times[best] - at) ? i : best), 0);

function Lines({ d, big }) {
  const [at, setAt] = useState(null);
  const units = [...new Set(d.series.map((s) => s.unit ?? ""))];
  const drawn = useMemo(() => {
    const beside = d.series.filter((s) => s.draw === "bars" && !s.base);
    const x = (ms) => ((ms - d.from) / (d.to - d.from)) * WIDTH;
    const scales = units.map((u) => {
      const { from, to } = scaleOf(d.series.filter((s) => (s.unit ?? "") === u));
      const y = (v) => HEIGHT - ((Math.min(to, Math.max(from, v)) - from) / (to - from)) * HEIGHT;
      return Object.assign(y, { from, to });
    });
    return {
      x,
      scales,
      paths: d.series.map((s) => {
        const y = scales[units.indexOf(s.unit ?? "")];
        return s.draw === "bars" ? { area: columns(s, d.times[s.t], x, y, Math.max(0, beside.indexOf(s)), s.base ? 1 : beside.length) } : trace(s, d.times[s.t], x, y);
      }),
    };
  }, [d]);
  const span = d.to - d.from;
  const axis = (i) =>
    ticks(drawn.scales[i].from, drawn.scales[i].to, big ? 5 : 3, units[i]).map((v) => {
      const s = d.series.find((x) => (x.unit ?? "") === units[i]);
      return html`<span key=${v} style=${{ top: `${(drawn.scales[i](v) / HEIGHT) * 100}%` }}>${fmt(v, { unit: s.unit })}</span>`;
    });
  const move = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    setAt(d.from + Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)) * span);
  };
  const keys = (e) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault();
    setAt((v) => Math.min(d.to, Math.max(d.from, (v ?? d.to) + (span / 40) * (e.key === "ArrowLeft" ? -1 : 1))));
  };
  const value = (s) => {
    const i = at == null ? s.v.reduce((last, v, n) => (v == null ? last : n), -1) : nearest(d.times[s.t], at);
    const v = i < 0 ? null : s.v[i];
    return v == null ? "–" : fmt(s.base ? v - s.base[i] : v, s);
  };
  const legend = (d.legend || big) && (d.series.length > 1 || big);
  const spots = big ? 6 : 4;
  return html`
    <div class="grafana-chart">
      <div class="grafana-plot">
        <div class="grafana-axis" aria-hidden="true"><b>${fmt(drawn.scales[0].to, { unit: units[0] })}</b>${axis(0)}</div>
        <div class="grafana-area" ...${big ? { tabIndex: 0, role: "group", "aria-label": t("grafana.read_values"), onPointerMove: move, onPointerDown: move, onPointerLeave: () => setAt(null), onKeyDown: keys } : {}}>
          <svg viewBox=${`0 0 ${WIDTH} ${HEIGHT}`} preserveAspectRatio="none" aria-hidden="true">
            ${ticks(drawn.scales[0].from, drawn.scales[0].to, big ? 5 : 3, units[0]).map((v) => html`<path key=${`g${v}`} class="grafana-grid" d=${`M0 ${drawn.scales[0](v)}H${WIDTH}`} />`)}
            ${d.series.map(
              (s, i) => html`
              <g key=${i} style=${{ color: s.color ?? "var(--accent-hi)" }}>
                ${(s.fill || s.draw === "bars") && html`<path class="grafana-fill" d=${drawn.paths[i].area} style=${{ opacity: s.draw === "bars" ? 0.85 : s.fill / 100 }} />`}
                ${drawn.paths[i].line && html`<path class=${`grafana-line${s.draw === "points" ? " is-points" : ""}`} d=${s.draw === "points" ? drawn.paths[i].line.replace(/[LHV]([^LMHV]+)/g, (m, p) => (m[0] === "L" ? `M${p}h0` : m)) : drawn.paths[i].line} />`}
              </g>`
            )}
            ${(d.series[0]?.marks ?? []).map(
              ([v, color]) =>
                v >= drawn.scales[0].from &&
                v <= drawn.scales[0].to &&
                html`<path key=${`m${v}`} class="grafana-mark" style=${{ color: color ?? "var(--text-2)" }} d=${`M0 ${drawn.scales[0](v)}H${WIDTH}`} />`
            )}
          </svg>
          ${at != null && html`<i class="grafana-cross" style=${{ left: `${((at - d.from) / span) * 100}%` }}></i>`}
        </div>
        ${units.length > 1 && html`<div class="grafana-axis is-right" aria-hidden="true"><b>${fmt(drawn.scales[1].to, { unit: units[1] })}</b>${axis(1)}</div>`}
      </div>
      <div class="grafana-times" aria-hidden="true">
        ${at != null ? html`<span>${date(at, true)}</span>` : Array.from({ length: spots }, (_, i) => html`<span key=${i}>${clock(d.from + (span * i) / (spots - 1), span)}</span>`)}
      </div>
      ${
        legend &&
        html`
        <ul class="grafana-legend">
          ${d.series.map((s, i) => html`<li key=${i}><i style=${{ background: s.color ?? "var(--accent-hi)" }}></i><span>${s.name}</span><b>${value(s)}</b></li>`)}
          ${d.more > 0 && html`<li>${t("grafana.n_more", { n: d.more })}</li>`}
        </ul>`
      }
    </div>`;
}

const textOf = (item) => item.text ?? (item.time ? date(item.value, true) : fmt(item.value, item));

function Trend({ values }) {
  const { from, to } = scaleOf([{ v: values }]);
  const y = Object.assign((v) => HEIGHT - ((v - from) / (to - from)) * HEIGHT, { from, to });
  const { line, area } = trace(
    { v: values },
    values.map((_, i) => i),
    (i) => (i / (values.length - 1)) * WIDTH,
    y
  );
  return html`<svg class="grafana-trend" viewBox=${`0 0 ${WIDTH} ${HEIGHT}`} preserveAspectRatio="none" aria-hidden="true">
    <path class="grafana-fill" d=${area} style=${{ opacity: 0.18 }} /><path class="grafana-line" d=${line} /></svg>`;
}

function Stats({ d }) {
  return html`
    <div class=${`grafana-stats paint-${d.paint}`}>
      ${d.items.map(
        (item, i) => html`
        <div key=${i} class="grafana-stat" style=${{ "--c": item.color ?? "var(--text)" }}>
          ${item.trend && html`<${Trend} values=${item.trend} />`}
          ${d.names && html`<span class="grafana-name">${item.name}</span>`}
          ${d.values && html`<b data-fit>${textOf(item)}</b>`}
        </div>`
      )}
    </div>`;
}

function Gauges({ d }) {
  return html`
    <div class="grafana-stats is-gauges">
      ${d.items.map(
        (item, i) => html`
        <div key=${i} class="grafana-gauge" style=${{ "--c": item.color ?? "var(--accent-hi)" }}>
          <div class="grafana-dial">
            <svg viewBox="0 0 100 84" aria-hidden="true">
              <path d="M18.2 81.8A45 45 0 1 1 81.8 81.8" pathLength="100" />
              ${item.ratio > 0 && html`<path class="is-on" d="M18.2 81.8A45 45 0 1 1 81.8 81.8" pathLength="100" stroke-dasharray=${`${item.ratio * 100} 200`} />`}
            </svg>
            <b data-fit>${textOf(item)}</b>
          </div>
          ${d.items.length > 1 && html`<span class="grafana-name">${item.name}</span>`}
        </div>`
      )}
    </div>`;
}

function Meters({ d }) {
  return html`
    <ul class="grafana-meters">
      ${d.items.map(
        (item, i) => html`
        <li key=${i} style=${{ "--c": item.color ?? "var(--accent-hi)" }}>
          <span class="grafana-name">${item.name}</span><b>${textOf(item)}</b>
          <i><i style=${{ width: `${(item.ratio ?? 0) * 100}%` }}></i></i>
        </li>`
      )}
    </ul>`;
}

function Pie({ d }) {
  const total = d.items.reduce((n, x) => n + Math.max(0, Number(x.value) || 0), 0);
  const r = d.donut ? 40 : 25;
  let at = 0;
  const share = (x) => (total ? Math.max(0, Number(x.value) || 0) / total : 0);
  return html`
    <div class="grafana-pie">
      <svg viewBox="0 0 100 100" aria-hidden="true">
        ${d.items.map((x, i) => {
          const part = share(x) * 100;
          const slice = html`<circle key=${i} cx="50" cy="50" r=${r} pathLength="100" stroke=${x.color ?? "var(--accent-hi)"} stroke-width=${d.donut ? 16 : 50}
            stroke-dasharray=${`${Math.max(0, part - (d.items.length > 1 ? 0.6 : 0))} 200`} stroke-dashoffset=${-at} />`;
          at += part;
          return slice;
        })}
      </svg>
      <ul class="grafana-legend">
        ${d.items.map((x, i) => html`<li key=${i}><i style=${{ background: x.color ?? "var(--accent-hi)" }}></i><span>${x.name}</span><b>${textOf(x)} · ${fmt(share(x) * 100, { unit: "percent", decimals: 0 })}</b></li>`)}
      </ul>
    </div>`;
}

function Bars({ d, big }) {
  const [on, setOn] = useState(null);
  const sums = d.labels.map((_, i) => d.series.reduce((n, s) => n + Math.max(0, s.v[i] ?? 0), 0));
  const top = (d.stack ? Math.max(...sums) : Math.max(...d.series.flatMap((s) => s.v.map((v) => v ?? 0)))) || 1;
  const every = Math.ceil(d.labels.length / (big ? 12 : 6));
  const name = (v) => (d.dates ? clock(v, 3 * DAY) : fmt(v));
  return html`
    <div class="grafana-chart">
      <div class="grafana-bars">
        ${d.labels.map(
          (label, i) => html`
          <div key=${i} class=${`grafana-group${d.stack ? " is-stack" : ""}${on === i ? " is-on" : ""}`} ...${big ? { onPointerEnter: () => setOn(i), onPointerDown: () => setOn(i), onPointerLeave: () => setOn(null) } : {}}>
            <div>${d.series.map((s, k) => html`<i key=${k} style=${{ height: `${(Math.max(0, s.v[i] ?? 0) / top) * 100}%`, background: s.colors?.[i] ?? s.color ?? "var(--accent-hi)" }}></i>`)}</div>
            <span>${i % every ? "\u00a0" : name(label)}</span>
          </div>`
        )}
      </div>
      <ul class="grafana-legend">
        ${on != null && html`<li><b>${name(d.labels[on])}</b></li>`}
        ${(d.series.length > 1 || big) && d.series.map((s, i) => html`<li key=${i}><i style=${{ background: s.color ?? "var(--accent-hi)" }}></i><span>${s.name}</span>${on != null && html`<b>${fmt(s.v[on], s)}</b>`}</li>`)}
      </ul>
    </div>`;
}

function Table({ d }) {
  const cell = (c, v) => (c.type === "time" && typeof v === "number" ? date(v) : fmt(v, c));
  return html`
    <div class="grafana-table">
      <table>
        <thead><tr>${d.columns.map((c, i) => html`<th key=${i} class=${c.type === "number" ? "is-number" : ""} scope="col">${c.name}</th>`)}</tr></thead>
        <tbody>${d.rows.map(
          (row, i) =>
            html`<tr key=${i}>${row.map((x, k) => {
              const [v, text, color, back] = Array.isArray(x) ? x : [x];
              return html`<td key=${k} class=${`${d.columns[k].type === "number" ? "is-number" : ""}${color ? (back ? " is-back" : " is-color") : ""}`} style=${color ? { "--c": color } : undefined}>${text ?? cell(d.columns[k], v)}</td>`;
            })}</tr>`
        )}</tbody>
      </table>
      ${d.more > 0 && html`<p class="grafana-note">${t("grafana.n_more", { n: d.more })}</p>`}
    </div>`;
}

function States({ d }) {
  const span = d.to - d.from;
  const place = (ms) => Math.min(100, Math.max(0, ((ms - d.from) / span) * 100));
  return html`
    <div class="grafana-chart">
      <div class="grafana-lanes">
        ${d.lanes.map(
          (lane, i) => html`
          <div key=${i} class="grafana-lane">
            <span class="grafana-name">${lane.name}</span>
            <div>${lane.parts.map((p, k) => {
              const from = place(p.from);
              const wide = place(p.to) - from;
              const text = p.text ?? fmt(p.value, lane);
              return (
                wide > 0 &&
                html`<i key=${k} title=${`${text}, ${date(p.from)}`} style=${{ left: `${from}%`, width: `${wide}%`, "--c": p.color ?? "var(--accent-hi)" }}>${wide > 9 ? text : ""}</i>`
              );
            })}</div>
          </div>`
        )}
      </div>
      <div class="grafana-times" aria-hidden="true">${[0, 0.5, 1].map((p) => html`<span key=${p}>${clock(d.from + span * p, span)}</span>`)}</div>
    </div>`;
}

function Heat({ d }) {
  const canvas = useRef(null);
  const span = d.to - d.from;
  useEffect(() => {
    const el = canvas.current;
    const wide = Math.max(1, d.times.length);
    el.width = wide;
    el.height = d.bands.length;
    const pen = el.getContext("2d");
    pen.fillStyle = getComputedStyle(el).color;
    const top = Math.max(...d.bands.flatMap((b) => b.v.map((v) => v ?? 0))) || 1;
    d.bands.forEach((band, row) =>
      band.v.forEach((v, i) => {
        if (!(v > 0)) return;
        pen.globalAlpha = 0.12 + 0.88 * Math.sqrt(v / top);
        pen.fillRect(i, d.bands.length - 1 - row, 1, 1);
      })
    );
  }, [d]);
  const every = Math.ceil(d.bands.length / 6);
  return html`
    <div class="grafana-chart">
      <div class="grafana-plot">
        <div class="grafana-axis" aria-hidden="true"><b>${d.bands.reduce((best, b) => (b.name.length > best.length ? b.name : best), "").slice(0, 14)}</b>
          ${d.bands.map((b, i) => i % every === 0 && html`<span key=${i} style=${{ top: `${(1 - (i + 0.5) / d.bands.length) * 100}%` }}>${b.name}</span>`)}</div>
        <div class="grafana-area"><canvas ref=${canvas} class="grafana-heat"></canvas></div>
      </div>
      <div class="grafana-times" aria-hidden="true">${[0, 0.5, 1].map((p) => html`<span key=${p}>${clock(d.from + span * p, span)}</span>`)}</div>
    </div>`;
}

function Logs({ d }) {
  return html`<ul class="grafana-logs">${d.lines.map((x, i) => html`<li key=${i} class=${x.level && `is-${x.level}`}>${x.at && html`<time>${new Date(x.at).toLocaleTimeString(locale())}</time>`}<span>${x.text}</span></li>`)}</ul>`;
}

const DRAW = { lines: Lines, stat: Stats, gauge: Gauges, bargauge: Meters, pie: Pie, bars: Bars, table: Table, states: States, heat: Heat, logs: Logs };

function Body({ d, big }) {
  if (d.kind === "text") return html`<div class="grafana-text"><${Markdown} text=${d.text} /></div>`;
  if (d.kind === "alerts") return html`<${AlertList} />`;
  if (d.kind === "none") return html`<p class="grafana-note">${t("grafana.no_drawing")}</p>`;
  if (d.empty || !DRAW[d.kind]) return html`<p class="grafana-note">${t("grafana.no_data")}</p>`;
  return html`<${DRAW[d.kind]} d=${d} big=${big} />`;
}

// ---- Panels and dashboards ----

function off() {
  const s = state.value.grafana;
  if (!s) return html`<${Empty} icon="grafana" title=${t("grafana.grafana_is_off")} hint=${t("grafana.turn_it_on")} />`;
  if (s.problem === "setup") return html`<${Empty} icon="grafana" title=${t("grafana.not_connected")} hint=${t("grafana.see_extensions")} />`;
  return null;
}

function PanelView({ w, panel, title, range, big }) {
  const box = useRef(null);
  const { data, error, stale } = useFeed(
    address("panel", w, { panel, range: range ?? w.range ?? "", ...(w.type === "grafana.panel" && w.show && { show: w.show }) }),
    everyOf(w),
    box
  );
  const name = title || data?.title;
  // The hub renders again at every new reading of the PC: a drawing is only made again when its own data changes.
  const body = useMemo(() => data && html`<${Body} d=${dressed(data, w)} big=${big} />`, [data, big, w]);
  return html`
    <div ref=${box} class=${`grafana-panel${w.stroke ? ` is-${w.stroke}` : ""}${big ? " is-big" : ""}${stale && data ? " is-stale" : ""}`}>
      ${(name || (error && data)) && !big && html`<div class="grafana-head"><span>${name}</span>${error && data && html`<${Icon} name="alert" size=${14} />`}</div>`}
      ${big && error && data && html`<p class="grafana-note">${error}</p>`}
      ${
        data
          ? html`<div class="grafana-body">${body}</div>`
          : error
            ? html`<p class="grafana-note is-error">${error}</p>`
            : html`<div class="grafana-wait" role="status" aria-label=${t("grafana.loading")}></div>`
      }
      ${big && data?.warning && html`<p class="grafana-note">${data.warning}</p>`}
      ${big && data?.skipped?.length > 0 && html`<p class="grafana-note">${t("grafana.skipped", { names: data.skipped.join(", ") })}</p>`}
    </div>`;
}

function Section({ w, s, range, open }) {
  const [closed, setClosed] = useState(s.closed);
  return html`
    ${s.title && html`<button class="grafana-row" aria-expanded=${!closed} onClick=${() => setClosed(!closed)}><${Icon} name=${closed ? "chevron-right" : "chevron-down"} size=${18} /><span>${s.title}</span></button>`}
    ${
      !closed &&
      html`
      <div class="grafana-board">
        ${s.panels.map((p) => {
          const place = { "--x": p.x + 1, "--y": p.y + 1, "--w": p.w, "--h": p.h };
          const view = html`<${PanelView} w=${w} panel=${p.id} title=${p.title} range=${range} />`;
          return p.kind === "text"
            ? html`<div key=${p.id} class=${`grafana-cell${p.w < 9 ? " is-half" : ""}`} style=${place}>${view}</div>`
            : html`<button key=${p.id} class=${`grafana-cell${p.w < 9 ? " is-half" : ""}`} style=${place} aria-label=${p.title || t("grafana.panel_n", { n: String(p.id).split("~")[0] })} onClick=${() => !editing.value && open(p)}>${view}</button>`;
        })}
      </div>`
    }`;
}

function Board({ w, range, open, named, onTitle }) {
  const box = useRef(null);
  const { data, error } = useFeed(w.dashboard ? address("dashboard", w) : "", 300, box);
  useEffect(() => data?.title && onTitle?.(data.title), [data?.title]);
  return html`
    <div ref=${box} class="grafana-scroll">
      ${named && data?.title && html`<h3 class="grafana-title">${data.title}</h3>`}
      ${data?.sections.map((s, i) => html`<${Section} key=${`${i}${s.title}`} w=${w} s=${s} range=${range} open=${open} />`)}
      ${data && !data.sections.length && html`<p class="grafana-note">${t("grafana.no_panel")}</p>`}
      ${!data && (error ? html`<p class="grafana-note is-error">${error}</p>` : html`<div class="grafana-wait" role="status" aria-label=${t("grafana.loading")}></div>`)}
    </div>`;
}

function Sheet({ w, first }) {
  const [panel, setPanel] = useState(first);
  const [range, setRange] = useState(w.range ?? "");
  const [name, setName] = useState("");
  const whole = w.type === "grafana.dashboard";
  const short = (r) => {
    const [, n, unit] = /^now-(\d+)([mhd])$/.exec(r) ?? [];
    return n ? new Intl.NumberFormat(locale(), { style: "unit", unit: { m: "minute", h: "hour", d: "day" }[unit], unitDisplay: "short" }).format(n) : t("grafana.range_today");
  };
  return html`
    <div class="sheet-body grafana-sheet">
      <div class="grafana-bar">
        ${panel && whole && html`<button class="grafana-chip" onClick=${() => setPanel(null)}><${Icon} name="chevron-left" size=${18} />${t("grafana.back")}</button>`}
        <h2 class="sheet-title">${panel?.title || w.label || (!panel && name) || t(whole ? "grafana.a_dashboard" : "grafana.a_panel")}</h2>
      </div>
      <div class="grafana-chips" role="group" aria-label=${t("grafana.range")}>
        ${["", ...RANGES].map((r) => html`<button key=${r} class=${`grafana-chip${r === range ? " is-on" : ""}`} aria-pressed=${r === range} onClick=${() => setRange(r)}>${r ? short(r) : t("grafana.range_auto")}</button>`)}
      </div>
      ${panel ? html`<${PanelView} key=${panel.id} w=${w} panel=${panel.id} range=${range} big />` : html`<${Board} w=${w} range=${range} open=${setPanel} onTitle=${setName} />`}
    </div>`;
}

function Dashboard({ w }) {
  const blocked = off();
  const board = useMemo(() => html`<${Board} key=${w.dashboard} w=${w} named open=${(p) => openSheet(Sheet, { w, first: p })} />`, [w]);
  if (blocked) return blocked;
  if (!w.dashboard) return html`<${Empty} icon="grafana" title=${t("grafana.pick_a_dashboard")} hint=${t("grafana.pick_hint")} />`;
  return html`<div class="grafana grafana-whole">${board}
    <button class="grafana-expand" aria-label=${t("grafana.full_screen")} onClick=${() => !editing.value && openSheet(Sheet, { w, first: null })}><${Icon} name="fullscreen" size=${18} /></button></div>`;
}

function Panel({ w }) {
  const blocked = off();
  const view = useMemo(() => html`<${PanelView} key=${`${w.dashboard}/${w.panel}`} w=${w} panel=${w.panel} title=${w.label} />`, [w]);
  if (blocked) return blocked;
  if (!w.dashboard || !w.panel) return html`<${Empty} icon="chart" title=${t("grafana.pick_a_panel")} hint=${t("grafana.pick_hint")} />`;
  return html`<${Key} class="grafana" label=${w.label || t("grafana.a_panel")} onPress=${() => openSheet(Sheet, { w, first: { id: w.panel, title: w.label } })}>
    <div class="grafana-in">${view}</div><//>`;
}

function Value({ w }) {
  const box = useRef(null);
  const blocked = off();
  const ready = w.dashboard && w.panel;
  const { data, error, stale } = useFeed(ready && !blocked ? address("value", w, { panel: w.panel, range: w.range ?? "", reading: w.reading ?? "" }) : "", everyOf(w), box);
  const item = data?.item;
  const color = w.color || item?.color;
  const trend = useMemo(() => item?.trend && !w.design && html`<${Trend} values=${item.trend} />`, [item, w.design]);
  const name = w.label || w.reading || data?.title;
  return html`<div ref=${box} class="grafana-hold">
    ${
      blocked ||
      (!ready
        ? html`<${Empty} icon="pulse" title=${t("grafana.pick_a_panel")} hint=${t("grafana.pick_hint")} />`
        : html`<${Key} class="grafana" label=${[name || t("grafana.a_value"), item && textOf(item)].filter(Boolean).join(": ")} onPress=${() => openSheet(Sheet, { w, first: { id: w.panel, title: data?.title } })}>
        <div class=${`grafana-one${stale && data ? " is-stale" : ""}`} style=${{ "--c": color ?? "var(--text)" }}>
          ${trend}
          ${name && html`<span class="grafana-name">${name}${error && data && html` <${Icon} name="alert" size=${13} />`}</span>`}
          ${
            item
              ? w.design === "gauge"
                ? html`<${Gauges} d=${{ items: [{ ...item, color }] }} />`
                : html`<b data-fit>${textOf(item)}</b>${w.design === "bar" && html`<i class="grafana-level"><i style=${{ width: `${(item.ratio ?? 0) * 100}%` }}></i></i>`}`
              : data
                ? html`<p class="grafana-note">${t("grafana.no_data")}</p>`
                : error
                  ? html`<p class="grafana-note">${error}</p>`
                  : html`<div class="grafana-wait" role="status" aria-label=${t("grafana.loading")}></div>`
          }
        </div><//>`)
    }
  </div>`;
}

// ---- Alerts ----

const ON_TILE = 30;
const RULE = {
  firing: ["alert", "grafana.rule_firing"],
  error: ["alert", "grafana.rule_error"],
  pending: ["clock", "grafana.rule_pending"],
  nodata: ["help", "grafana.no_data"],
  ok: ["check", "grafana.rule_ok"],
  paused: ["pause", "grafana.rule_paused"],
};

function RuleList({ rules, full }) {
  if (!rules.length) return html`<p class="grafana-calm">${t("grafana.no_rule")}</p>`;
  return html`
    <ul class="grafana-alerts grafana-rules">
      ${(full ? rules : rules.slice(0, ON_TILE)).map(
        (r) => html`
        <li key=${r.id} class=${`is-${r.state}`}>
          <${Icon} name=${RULE[r.state][0]} size=${16} />
          <div><b>${r.name}</b>${full && r.folder && html`<small>${r.folder}</small>`}</div>
          <span>${t(RULE[r.state][1])}${full && r.since ? html` · ${ago(r.since - now())}` : ""}</span>
        </li>`
      )}
    </ul>`;
}

function useRules(w, box) {
  const q = new URLSearchParams();
  for (const r of w.rules ?? []) q.append("rules", typeof r === "string" ? r : r.value);
  return useFeed(off() ? "" : `/p/grafana/rules?${q}`, 30, box);
}

function RuleSheet({ w }) {
  const box = useRef(null);
  const { data, error } = useRules(w, box);
  return html`<div ref=${box} class="sheet-body grafana-sheet"><h2 class="sheet-title">${t("grafana.rules")}</h2><div class="grafana-scroll">
    ${data ? html`<${RuleList} rules=${data.rules} full />` : error && html`<p class="grafana-note">${error}</p>`}</div></div>`;
}

function Rules({ w }) {
  const box = useRef(null);
  const blocked = off();
  const { data, error } = useRules(w, box);
  const rules = data?.rules ?? [];
  const fine = rules.filter((r) => r.state === "ok").length;
  const bad = rules.some((r) => r.state === "firing" || r.state === "error");
  const list = useMemo(() => data && html`<${RuleList} rules=${data.rules} />`, [data]);
  return html`<div ref=${box} class="grafana-hold">
    ${
      blocked ||
      html`<${Key} class=${`grafana grafana-alert${bad ? " is-bad" : ""}`} label=${data ? `${t("grafana.rules_ok")}: ${fine}/${rules.length}` : t("grafana.rules")} onPress=${() => openSheet(RuleSheet, { w })}>
      <div class="grafana-in">
        ${
          data
            ? html`<div class="grafana-count"><b data-fit>${fine}/${rules.length}</b><span>${t("grafana.rules_ok")}</span></div>${list}`
            : error
              ? html`<p class="grafana-note is-error">${error}</p>`
              : html`<div class="grafana-wait" role="status" aria-label=${t("grafana.loading")}></div>`
        }
      </div><//>`
    }
  </div>`;
}

function AlertList({ full }) {
  const s = state.value.grafana;
  if (!s?.alerts.length) return html`<p class="grafana-calm"><${Icon} name="check" size=${18} />${t("grafana.no_alert")}</p>`;
  return html`
    <ul class="grafana-alerts">
      ${(full ? s.alerts : s.alerts.slice(0, ON_TILE)).map(
        (a) => html`
        <li key=${a.id}>
          <${Icon} name="alert" size=${16} />
          <div><b>${a.name}</b>${a.summary && html`<span>${a.summary}</span>`}
            ${full && html`<small>${[a.severity, a.folder].filter(Boolean).join(" · ")}</small>`}</div>
          ${a.since && html`<time>${ago(a.since - now())}</time>`}
        </li>`
      )}
    </ul>`;
}

function AlertSheet() {
  return html`<div class="sheet-body grafana-sheet"><h2 class="sheet-title">${t("grafana.alerts")}</h2><div class="grafana-scroll"><${AlertList} full /></div></div>`;
}

function Alerts() {
  const blocked = off();
  if (blocked) return blocked;
  const s = state.value.grafana;
  if (!s.connected) return html`<${Empty} icon="grafana" title=${t("grafana.not_connected")} hint=${t("grafana.see_extensions")} />`;
  return html`
    <${Key} class=${`grafana grafana-alert${s.firing ? " is-bad" : ""}`} label=${`${t("grafana.firing_count")}: ${s.firing}`} onPress=${() => openSheet(AlertSheet, {})}>
      <div class="grafana-in">
        <div class="grafana-count"><b data-fit>${s.firing}</b><span>${t("grafana.firing_count")}</span></div>
        <${AlertList} />
      </div>
    <//>`;
}

registerWidget("grafana.dashboard", Dashboard);
registerWidget("grafana.panel", Panel);
registerWidget("grafana.alerts", Alerts);
registerWidget("grafana.value", Value);
registerWidget("grafana.rules", Rules);
registerOpener("grafana", () => openSheet(AlertSheet, {}));

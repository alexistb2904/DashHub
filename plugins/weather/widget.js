const { html, hooks, live: state = window.DashHub.state, registerWidget, Icon, Key, openSheet, t, locale, now, Empty } = window.DashHub;

const dayName = (iso, i, style = "long") => (i === 0 && style === "long" ? t("weather.today") : new Date(`${iso}T12:00`).toLocaleDateString(locale(), { weekday: style }));
const hm = (time) => time && new Date(`2000-01-01T${time}`).toLocaleTimeString(locale(), { hour: "numeric", minute: "2-digit" });
const fmt = (n, digits = 0) => (n == null ? "-" : Number(n).toLocaleString(locale(), { maximumFractionDigits: digits }));
const weather = () => state.value.weather ?? {};
const ready = (w) => w.temp !== undefined;
const CARDINALS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
const cardinal = (deg) => t(`weather.dir_${CARDINALS[Math.round(((deg ?? 0) % 360) / 45) % 8]}`);

// A callback ref, because the element only appears once the forecast has arrived.
function useSize() {
  const [el, setEl] = hooks.useState(null);
  const [size, setSize] = hooks.useState({ width: 0, height: 0 });
  hooks.useLayoutEffect(() => {
    if (!el) return;
    const watch = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      setSize((old) => (old.width === width && old.height === height ? old : { width, height }));
    });
    watch.observe(el);
    return () => watch.disconnect();
  }, [el]);
  return [setEl, size, el];
}

function frame(widget, kind, label, body) {
  const inner = html`<div class="wv-in">${body}</div>`;
  if (widget.expand === false) return html`<div class=${`wv wv-${kind}`} role="group" aria-label=${label}>${inner}</div>`;
  return html`<${Key} class=${`wv wv-${kind}`} label=${label} onPress=${() => openSheet(Forecast)}>${inner}<//>`;
}

const notSetUp = () => {
  const missing = weather().missing;
  if (missing) return html`<${Empty} icon="alert" title=${t("weather.city_not_found_title")} hint=${t("weather.city_not_found_hint", { city: missing })} />`;
  if (weather().unread) return html`<${Empty} icon="wifi-off" title=${t("weather.no_forecast")} hint=${t("weather.no_forecast_hint")} />`;
  return html`<${Empty} icon="cloud-sun" title=${t("weather.weather_not_set_up")} hint=${t("weather.set_your_city_in_the_editor")} />`;
};

const UV = [
  [3, "weather.uv_low"],
  [6, "weather.uv_moderate"],
  [8, "weather.uv_high"],
  [11, "weather.uv_very_high"],
  [Infinity, "weather.uv_extreme"],
];
const uvWord = (uv) => t(UV.find(([top]) => (uv ?? 0) < top)[1]);

const METRICS = {
  feels: (w) => ({ icon: "thermometer", value: `${fmt(w.feels)}°` }),
  humidity: (w) => ({ icon: "drop", value: fmt(w.humidity), unit: "%" }),
  wind: (w) => ({ icon: "windy", value: fmt(w.wind), unit: w.units?.wind, dir: w.wind_dir, note: cardinal(w.wind_dir) }),
  gusts: (w) => ({ icon: "windy", value: fmt(w.gusts), unit: w.units?.wind }),
  pressure: (w) => ({ icon: "speed", value: fmt(w.pressure), unit: "hPa" }),
  uv: (w) => ({ icon: "sun", value: fmt(w.uv), note: uvWord(w.uv), alert: (w.uv ?? 0) >= 6 }),
  visibility: (w) => ({ icon: "eye", value: fmt(w.visibility, 1), unit: w.units?.distance }),
  dew: (w) => ({ icon: "drop", value: `${fmt(w.dew)}°` }),
  clouds: (w) => ({ icon: "cloud", value: fmt(w.clouds), unit: "%" }),
  precip: (w) => ({ icon: "rain", value: fmt(w.precip, 1), unit: w.units?.rain }),
};
const METRIC_LABELS = {
  feels: "weather.feels_like",
  humidity: "weather.humidity",
  wind: "weather.wind",
  gusts: "weather.gusts",
  pressure: "weather.pressure",
  uv: "weather.uv_index",
  visibility: "weather.visibility",
  dew: "weather.dew_point",
  clouds: "weather.cloud_cover",
  precip: "weather.precipitation",
};
const DEFAULT_METRICS = ["feels", "humidity", "wind", "uv", "pressure", "visibility"];

function grid(width, height, count, cellW, cellH, gap = 6) {
  for (let shown = count; shown >= 1; shown--) {
    let best = { score: 0, cols: 1 };
    for (let cols = 1; cols <= shown; cols++) {
      const rows = Math.ceil(shown / cols);
      const score = Math.min((width - gap * (cols - 1)) / cols / cellW, (height - gap * (rows - 1)) / rows / cellH);
      if (score > best.score) best = { score, cols };
    }
    if (best.score >= 0.75 || shown === 1) return { ...best, shown, rows: Math.ceil(shown / best.cols) };
  }
}

function Arrow({ deg, size }) {
  return html`<svg class="wv-arrow" width=${size} height=${size} viewBox="0 0 24 24" aria-hidden="true"
    style=${{ transform: `rotate(${(deg ?? 0) + 180}deg)` }}><path d="M12 3 L18 19 L12 15.5 L6 19 Z" fill="currentColor" /></svg>`;
}

function Cell({ name, w, wide }) {
  const m = METRICS[name](w);
  return html`
    <div class=${`wd-cell${m.alert ? " alert" : ""}`}>
      <span class="wd-label"><${Icon} name=${m.icon} size=${14} /><span data-fit="0.8">${t(METRIC_LABELS[name])}</span></span>
      <span class="wd-value">${m.dir != null && html`<${Arrow} deg=${m.dir} size=${16} />`}${m.value}${m.unit && html`<small>${m.unit}</small>`}</span>
      ${m.note && wide && html`<span class="wd-note" data-fit="0.8">${m.note}</span>`}
    </div>`;
}

function Details({ w: widget }) {
  const w = weather();
  const [ref, size] = useSize();
  const names = (Array.isArray(widget.metrics) && widget.metrics.length ? widget.metrics : DEFAULT_METRICS).filter((m) => METRICS[m]);
  if (!ready(w)) return notSetUp();
  const plan = grid(size.width, size.height, names.length, 96, 58);
  const cellH = (size.height - 6 * (plan.rows - 1)) / plan.rows;
  return frame(
    widget,
    "details",
    t("weather.details_in_city", { city: w.city }),
    html`
    <div ref=${ref} class=${`wd${cellH < 62 ? " tight" : ""}`} style=${{ "--cols": plan.cols }}>
      ${names.slice(0, plan.shown).map((name) => html`<${Cell} key=${name} name=${name} w=${w} wide=${cellH >= 78} />`)}
    </div>`
  );
}

function Hours({ w: widget }) {
  const w = weather();
  const [ref, size] = useSize();
  if (!ready(w)) return notSetUp();
  const count = Math.max(2, Math.min(w.hours.length, Math.floor(size.width / 58) || 6));
  const hours = w.hours.slice(0, count);
  const temps = hours.map((h) => h.temp);
  const lo = Math.min(...temps),
    hi = Math.max(...temps);
  const y = (temp) => (hi === lo ? 62 : 90 - ((temp - lo) / (hi - lo)) * 56);
  const showRain = widget.rain !== false;
  // Each hour draws its own piece of the curve, from the middle of the gap with the hour before to the one after.
  // The last hour runs past its column, out to the tile's edge, which clips it.
  const right = (i) => (i === hours.length - 1 ? 1000 : 100);
  const piece = (i) => {
    const at = y(hours[i].temp);
    const side = (j) => (hours[j] ? (at + y(hours[j].temp)) / 2 : at);
    return `0,${side(i - 1)} 50,${at} ${right(i)},${side(i + 1)}`;
  };
  return frame(
    widget,
    "hours",
    t("weather.next_hours_in_city", { city: w.city }),
    html`
    <ol ref=${ref} class="wh" style=${{ "--n": count }}>
      ${hours.map(
        (h, i) => html`
        <li key=${h.time} class=${i === 0 ? "now" : ""}>
          <span class="wh-time">${i === 0 ? t("weather.now") : hm(h.time)}</span>
          <${Icon} name=${h.icon} size=${22} />
          <span class="wh-plot">
            <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
              <polygon points=${`0,100 ${piece(i)} ${right(i)},100`} />
              <polyline points=${piece(i)} vector-effect="non-scaling-stroke" />
            </svg>
            <span class="wh-temp" style=${{ top: `${y(h.temp)}%` }}>${h.temp}°</span>
          </span>
          ${showRain && html`<span class=${`wh-rain${(h.rain ?? 0) >= 50 ? " wet" : ""}`}>${t("weather.n", { n: h.rain ?? 0 })}</span>`}
        </li>`
      )}
    </ol>`
  );
}

function Days({ w: widget }) {
  const w = weather();
  const [ref, size, el] = useSize();
  const [tight, setTight] = hooks.useState(false);
  hooks.useLayoutEffect(() => setTight(false), [size.width, size.height, locale()]);
  hooks.useLayoutEffect(() => {
    if (!tight && el && [...el.querySelectorAll(".wk-day")].some((d) => d.scrollWidth > d.clientWidth)) setTight(true);
  });
  if (!ready(w)) return notSetUp();
  const across = size.width / Math.max(size.height, 1) > 2.2;
  const count = Math.max(1, Math.min(w.days.length, across ? Math.floor(size.width / 70) : Math.floor(size.height / 30)));
  const days = w.days.slice(0, count);
  const lo = Math.min(...days.map((d) => d.low)),
    hi = Math.max(...days.map((d) => d.high));
  const pos = (v) => (hi === lo ? 0 : ((v - lo) / (hi - lo)) * 100);
  const short = size.width < 300;
  return frame(
    widget,
    "days",
    t("weather.week_in_city", { city: w.city }),
    html`
    <ol ref=${ref} class=${`wk${across ? " across" : ""}${short ? " short" : ""}`} style=${{ "--n": count }}>
      ${days.map(
        (d, i) => html`
        <li key=${d.date} class=${i === 0 ? "today" : ""}>
          <span class="wk-day" data-fit="0.8">${dayName(d.date, i, across || short || tight ? "short" : "long")}</span>
          <${Icon} name=${d.icon} size=${20} />
          <span class="wk-rain">${(d.rain ?? 0) >= 20 ? t("weather.n", { n: d.rain }) : ""}</span>
          <span class="wk-low">${d.low}°</span>
          <span class="wk-bar" aria-hidden="true"><i style=${{ left: `${pos(d.low)}%`, right: `${100 - pos(d.high)}%` }} /></span>
          <span class="wk-high">${d.high}°</span>
        </li>`
      )}
    </ol>`
  );
}

function Wind({ w: widget }) {
  const w = weather();
  if (!ready(w)) return notSetUp();
  const ticks = [0, 45, 90, 135, 180, 225, 270, 315];
  return frame(
    widget,
    "wind",
    t("weather.wind_label", { speed: fmt(w.wind), unit: w.units?.wind, dir: cardinal(w.wind_dir) }),
    html`
    <div class="ww">
      <div class="ww-dial">
        <svg viewBox="0 0 100 100" aria-hidden="true">
          <circle class="ww-ring" cx="50" cy="50" r="44" />
          ${ticks.map((a) => html`<line key=${a} class=${a % 90 ? "minor" : ""} x1="50" y1="4" x2="50" y2=${a % 90 ? 9 : 12} transform=${`rotate(${a} 50 50)`} />`)}
          <text x="50" y="22" class="ww-n">${t("weather.dir_N")}</text>
          <g transform=${`rotate(${(w.wind_dir ?? 0) + 180} 50 50)`}><path class="ww-needle" d="M50 8 L56 22 L50 19 L44 22 Z" /></g>
        </svg>
        <span class="ww-speed"><b>${fmt(w.wind)}</b><small>${w.units?.wind}</small></span>
      </div>
      <div class="ww-side">
        <span class="ww-dir" data-fit="0.8">${t(`weather.from_${CARDINALS[Math.round(((w.wind_dir ?? 0) % 360) / 45) % 8]}`)}</span>
        ${w.gusts != null && html`<span class="ww-gust" data-fit="0.8">${t("weather.gusts_n", { n: fmt(w.gusts), unit: w.units?.wind })}</span>`}
      </div>
    </div>`
  );
}

const clock = (ts, offset) => hm(new Date((ts + offset) * 1000).toISOString().slice(11, 16));
const duration = (s) => t("weather.h_min", { h: Math.floor(s / 3600), m: Math.round((s % 3600) / 60) });

function Sun({ w: widget }) {
  const w = weather();
  if (!ready(w) || !w.sky?.rise) return notSetUp();
  const { rise, set, next_rise: nextRise, daylight } = w.sky;
  const offset = w.place?.offset ?? 0;
  const at = now();
  const up = at >= rise && at < set;
  const p = Math.min(1, Math.max(0, (at - rise) / (set - rise)));
  const x = 10 + 180 * p,
    y = 92 - Math.sin(Math.PI * p) * 78;
  const label = up ? t("weather.sunset_at", { time: clock(set, offset) }) : t("weather.sunrise_at", { time: clock(at < rise ? rise : (nextRise ?? rise), offset) });
  return frame(
    widget,
    "sun",
    label,
    html`
    <div class=${`ws${up ? " up" : ""}`}>
      <svg class="ws-arc" viewBox="0 0 200 100" preserveAspectRatio="xMidYMax meet" aria-hidden="true">
        <path class="ws-path" d="M10 92 A90 78 0 0 1 190 92" />
        ${up && html`<path class="ws-done" d=${`M10 92 A90 78 0 0 1 ${x} ${y}`} />`}
        <line class="ws-horizon" x1="0" y1="92" x2="200" y2="92" />
        ${up && html`<circle class="ws-dot" cx=${x} cy=${y} r="7" />`}
      </svg>
      <span class="ws-time rise"><${Icon} name="sun" size=${14} />${clock(rise, offset)}</span>
      <span class="ws-time set"><${Icon} name="moon" size=${14} />${clock(set, offset)}</span>
      <span class="ws-main" data-fit="0.8">${label}</span>
      <span class="ws-sub" data-fit="0.8">${t("weather.daylight", { time: duration(daylight ?? set - rise) })}</span>
    </div>`
  );
}

const SYNODIC = 29.530588853;
const NEW_MOON = 947182440;
const PHASES = ["new", "waxing_crescent", "first_quarter", "waxing_gibbous", "full", "waning_gibbous", "last_quarter", "waning_crescent"];

function moonPhase(seconds) {
  const p = ((((seconds - NEW_MOON) / 86400 / SYNODIC) % 1) + 1) % 1;
  return { p, lit: (1 - Math.cos(2 * Math.PI * p)) / 2, name: PHASES[Math.round(p * 8) % 8], full: ((0.5 - p + 1) % 1) * SYNODIC };
}

function moonPath(p) {
  const rx = Math.abs(Math.cos(2 * Math.PI * p)) * 40;
  if (p < 0.5) return `M50 10 A40 40 0 0 1 50 90 A${rx} 40 0 0 ${p < 0.25 ? 0 : 1} 50 10`;
  return `M50 10 A40 40 0 0 0 50 90 A${rx} 40 0 0 ${p < 0.75 ? 0 : 1} 50 10`;
}

function Moon({ w: widget }) {
  const w = weather();
  const m = moonPhase(now());
  const south = (w.place?.lat ?? 0) < 0;
  const days = Math.round(m.full);
  const name = t(`weather.moon_${m.name}`);
  return frame(
    widget,
    "moon",
    `${name}, ${t("weather.n", { n: Math.round(m.lit * 100) })}`,
    html`
    <div class="wm">
      <svg class="wm-disc" viewBox="0 0 100 100" aria-hidden="true">
        <circle cx="50" cy="50" r="40" class="wm-dark" />
        <path d=${moonPath(m.p)} class="wm-lit" transform=${south ? "translate(100 0) scale(-1 1)" : undefined} />
      </svg>
      <span class="wm-text">
        <span class="wm-name">${name}</span>
        <span class="wm-sub">${t("weather.lit_n", { n: Math.round(m.lit * 100) })}</span>
        <span class="wm-next">${m.name === "full" ? "" : days <= 1 ? t("weather.full_moon_tomorrow") : t("weather.full_moon_in_n_days", { n: days })}</span>
      </span>
    </div>`
  );
}

const WET = 0.1;

function rainSentence(soon) {
  const wet = soon.map((s) => s.mm >= WET);
  if (!wet.includes(true)) return ["weather.no_rain_for_2_hours", {}];
  if (wet[0]) {
    const stop = wet.indexOf(false);
    return stop < 0 ? ["weather.rain_for_2_hours", {}] : ["weather.rain_stops_around", { time: hm(soon[stop].time) }];
  }
  return ["weather.rain_from", { time: hm(soon[wet.indexOf(true)].time) }];
}

function Rain({ w: widget }) {
  const w = weather();
  if (!ready(w)) return notSetUp();
  const soon = w.soon?.length ? w.soon : [];
  const top = Math.max(0.5, ...soon.map((s) => s.mm));
  const [key, values] = rainSentence(soon);
  const sentence = t(key, values);
  return frame(
    widget,
    "rain",
    sentence,
    html`
    <div class="wr">
      <span class="wr-head"><${Icon} name=${key === "weather.no_rain_for_2_hours" ? "cloud" : "rain"} size=${18} /><span>${sentence}</span></span>
      <div class="wr-bars" aria-hidden="true">
        ${soon.map((s) => html`<span key=${s.time} class=${s.mm >= WET ? "wet" : ""} style=${{ "--h": `${Math.max(4, (s.mm / top) * 100)}%` }} />`)}
      </div>
      <span class="wr-ticks" aria-hidden="true">
        <span>${t("weather.now")}</span><span>${hm(soon[4]?.time) ?? ""}</span><span>${t("weather.in_2_h")}</span>
      </span>
    </div>`
  );
}

const LEVELS = {
  eu: {
    top: 100,
    steps: [
      [20, "good"],
      [40, "fair"],
      [60, "moderate"],
      [80, "poor"],
      [100, "very_poor"],
      [Infinity, "extremely_poor"],
    ],
  },
  us: {
    top: 300,
    steps: [
      [51, "good"],
      [101, "moderate"],
      [151, "sensitive"],
      [201, "unhealthy"],
      [301, "very_unhealthy"],
      [Infinity, "hazardous"],
    ],
  },
};
const POLLEN_ORDER = ["grass", "birch", "alder", "ragweed", "mugwort", "olive"];

function Air({ w: widget }) {
  const w = weather();
  if (!ready(w)) return notSetUp();
  if (!w.air) return html`<${Empty} icon="leaf" title=${t("weather.air_quality_unavailable")} hint=${t("weather.air_quality_unavailable_hint")} />`;
  const scale = widget.index === "us" ? "us" : "eu";
  const value = w.air[scale] ?? 0;
  const level = LEVELS[scale].steps.find(([below]) => value < below)[1];
  const bad = LEVELS[scale].steps.findIndex(([, name]) => name === level) >= 3;
  const ratio = Math.min(1, value / LEVELS[scale].top);
  const pollen = POLLEN_ORDER.filter((k) => (w.air.pollen?.[k] ?? 0) >= 1).sort((a, b) => w.air.pollen[b] - w.air.pollen[a]);
  const hasPollen = w.air.pollen && Object.keys(w.air.pollen).length > 0;
  return frame(
    widget,
    "air",
    t("weather.air_label", { n: value, level: t(`weather.aqi_${level}`) }),
    html`
    <div class=${`wa${bad ? " bad" : ""}`}>
      <div class="wa-dial">
        <svg viewBox="0 0 100 100" aria-hidden="true">
          <path class="wa-track" d="M21.7 78.3 A40 40 0 1 1 78.3 78.3" pathLength="100" />
          <path class="wa-fill" d="M21.7 78.3 A40 40 0 1 1 78.3 78.3" pathLength="100" style=${{ strokeDasharray: `${ratio * 100} 100` }} />
        </svg>
        <b>${value}</b>
      </div>
      <div class="wa-text">
        <span class="wa-level">${t(`weather.aqi_${level}`)}</span>
        <span class="wa-list">
          <span>PM2.5 <b>${fmt(w.air.pm2_5)}</b></span><span>PM10 <b>${fmt(w.air.pm10)}</b></span>
          <span>O₃ <b>${fmt(w.air.ozone)}</b></span><span>NO₂ <b>${fmt(w.air.no2)}</b></span>
        </span>
        ${
          widget.pollen !== false &&
          hasPollen &&
          html`<span class="wa-pollen" data-fit="0.8"><${Icon} name="leaf" size=${13} />${
            pollen.length
              ? pollen
                  .slice(0, 2)
                  .map((k) => t(`weather.pollen_${k}`))
                  .join(", ")
              : t("weather.no_pollen")
          }</span>`
        }
      </div>
    </div>`
  );
}

const degrees = (v, pos, neg) => `${fmt(Math.abs(v), 2)}° ${v >= 0 ? pos : neg}`;

function Place({ w: widget }) {
  const w = weather();
  if (!ready(w) || !w.place) return notSetUp();
  const p = w.place;
  const local = clock(now(), p.offset ?? 0);
  return frame(
    widget,
    "place",
    [p.name, p.region, p.country].filter(Boolean).join(", "),
    html`
    <div class="wp">
      <span class="wp-head"><${Icon} name="map-pin" size=${16} /><span data-fit="0.8">${p.name}</span></span>
      <span class="wp-where" data-fit="0.8">${[p.region, p.country].filter(Boolean).join(", ")}</span>
      <span class="wp-facts">
        <span><${Icon} name="clock" size=${13} />${local}${p.timezone && html`<small>${p.timezone.replace(/_/g, " ")}</small>`}</span>
        <span><${Icon} name="map" size=${13} />${degrees(p.lat, t("weather.dir_N"), t("weather.dir_S"))}, ${degrees(p.lon, t("weather.dir_E"), t("weather.dir_W"))}</span>
        ${p.elevation != null && html`<span><${Icon} name="flag" size=${13} />${t("weather.elevation_n", { n: fmt(p.elevation), unit: w.units?.height })}</span>`}
      </span>
    </div>`
  );
}

function Forecast() {
  const w = weather();
  if (!ready(w)) return html`<div class="sheet-body"><h2 class="sheet-title">${t("weather.weather_unavailable")}</h2></div>`;
  const offset = w.place?.offset ?? 0;
  const facts = [
    ["windy", `${fmt(w.wind)} ${w.units?.wind ?? ""} ${cardinal(w.wind_dir)}`],
    ["drop", t("weather.humidity_n", { n: fmt(w.humidity) })],
    ["sun", t("weather.uv_n", { n: fmt(w.uv), level: uvWord(w.uv) })],
    w.sky?.rise && ["sun", t("weather.sunrise_at", { time: clock(w.sky.rise, offset) })],
    w.sky?.set && ["moon", t("weather.sunset_at", { time: clock(w.sky.set, offset) })],
    w.air && ["leaf", t("weather.aqi_n", { n: w.air.eu })],
  ].filter(Boolean);
  return html`
    <div class="sheet-body wf">
      <div class="wf-head">
        <${Icon} name=${w.icon} size=${44} />
        <span class="wx-temp">${w.temp}°</span>
        <div>
          <h2 class="sheet-title">${w.city}</h2>
          <p class="sheet-sub">${t("weather.condition_feels_like_feels", { condition: w.condition, feels: w.feels })}</p>
        </div>
        <ul class="wf-facts">${facts.map(([icon, text]) => html`<li key=${text}><${Icon} name=${icon} size=${15} />${text}</li>`)}</ul>
      </div>
      <ol class="wf-hours" aria-label=${t("weather.next_hours")}>
        ${(w.hours ?? []).slice(0, 12).map(
          (h) => html`
          <li key=${h.time}>
            <span class="wf-time">${hm(h.time)}</span>
            <${Icon} name=${h.icon} size=${26} />
            <span class="wf-temp">${h.temp}°</span>
            <span class="wf-rain"><${Icon} name="drop" size=${13} />${t("weather.n", { n: h.rain ?? 0 })}</span>
          </li>`
        )}
      </ol>
      <ol class="wf-days" aria-label=${t("weather.next_days")}>
        ${(w.days ?? []).map(
          (d, i) => html`
          <li key=${d.date}>
            <span class="wf-day">${dayName(d.date, i)}</span>
            <${Icon} name=${d.icon} size=${22} />
            <span class="wf-cond" data-fit="0.8">${d.condition}</span>
            <span class="wf-rain"><${Icon} name="drop" size=${13} />${t("weather.n", { n: d.rain ?? 0 })}</span>
            <span class="wf-range">${d.low}° / ${d.high}°</span>
          </li>`
        )}
      </ol>
    </div>`;
}

function Now({ w: widget }) {
  const w = weather();
  if (!ready(w)) return notSetUp();
  const body = html`
    <${Icon} name=${w.icon} size=${40} />
    <span class="wx-temp">${w.temp}°</span>
    <span class="wx-text">
      <span class="wx-cond" data-fit="0.8">${w.condition}</span>
      <span class="wx-more" data-fit="0.8">${w.city}</span>
      <span class="wx-more" data-fit="0.8">${t("weather.city_low_to_high", { city: "", low: w.low, high: w.high }).replace(/^[\s,、，]+/, "")}</span>
    </span>`;
  if (widget.expand === false) return html`<div class="wx">${body}</div>`;
  return html`<${Key} class="wx" label=${t("weather.weather_in_city_open_the_forecast", { city: w.city })} onPress=${() => openSheet(Forecast)}>${body}<//>`;
}

registerWidget("weather.now", Now);
registerWidget("weather.hours", Hours);
registerWidget("weather.days", Days);
registerWidget("weather.details", Details);
registerWidget("weather.wind", Wind);
registerWidget("weather.sun", Sun);
registerWidget("weather.moon", Moon);
registerWidget("weather.rain", Rain);
registerWidget("weather.air", Air);
registerWidget("weather.place", Place);

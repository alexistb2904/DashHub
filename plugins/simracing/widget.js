const { html, hooks, effect, live: state = window.DashHub.state, registerWidget, Key, Empty, Icon, openSheet, t } = window.DashHub;

const LIGHTS = Array.from({ length: 15 }, (_, i) => i);
const FLAGS = ["red", "black", "orange", "checkered", "sc", "vsc", "formation", "yellow", "slippery", "blue", "white", "green", "penalty"];
const PROBLEMS = ["port", "f1_format", "sled"];
const COMPOUNDS = ["soft", "medium", "hard", "supersoft", "inter", "wet", "dry"];
const AIDS = ["tc", "tc_cut", "abs", "map", "bias"];
const NONE = "–";
const still = window.matchMedia("(prefers-reduced-motion: reduce)");

/* ---------- State ---------- */

// A widget draws again only when its own part changes: the speed comes up to 60 times a second and must not redraw the lap times.
function usePart(name, pick = (part) => part) {
  const key = name ? `simracing_${name}` : "simracing";
  const [part, setPart] = hooks.useState(() => pick(state.peek()[key]));
  hooks.useEffect(() => effect(() => setPart(pick(state.value[key]))), [key]);
  return part;
}

// Runs when one of these parts changes, outside Preact: the fast values are written straight into the page.
function watch(keys, run) {
  let last = [];
  return effect(() => {
    const now = keys.map((k) => state.value[k]);
    if (now.every((v, i) => v === last[i]) && last.length) return;
    const before = last;
    last = now;
    run(now, before);
  });
}

function useWatch(keys, run, deps = []) {
  const ref = hooks.useRef(null);
  hooks.useEffect(() => watch(keys, (now, before) => ref.current && run(ref.current, now, before)), deps);
  return ref;
}

const LIVE = ["simracing_live"];
const useLive = (draw, deps) => useWatch(LIVE, (el, [live]) => draw(el, live ?? {}), deps);

/* ---------- Motion ---------- */

// One frame loop for every needle and every car, stopped as soon as nothing moves
const moving = new Set();
let beat = 0,
  turned = 0;

function turn(now) {
  beat = 0;
  if (document.documentElement.dataset.graphics === "performance" && now - turned < 30) return void (beat = requestAnimationFrame(turn));
  turned = now;
  for (const step of moving) if (!step(now)) moving.delete(step);
  if (moving.size) beat = requestAnimationFrame(turn);
}

function animate(step) {
  moving.add(step);
  if (!beat) beat = requestAnimationFrame(turn);
}

// Pages stay mounted when you swipe away: what is off screen keeps its last value and catches up when it comes back
function onSight(el, run) {
  const watcher = new IntersectionObserver((all) => run(all.at(-1).isIntersecting));
  watcher.observe(el);
  return () => watcher.disconnect();
}

const LONGEST = 250;

// Goes from one sample to the next in the time that separates them
function glide(el, apply) {
  let from = null,
    to = null,
    at = 0,
    span = 50,
    shown = null,
    seen = true;
  const leave = onSight(el, (now) => {
    seen = now;
    if (!seen || to == null) return;
    shown = to;
    apply(to);
  });
  const step = (now) => {
    const k = Math.min(Math.max(now - at, 0) / span, 1);
    shown = from + (to - from) * k;
    apply(shown);
    return k < 1;
  };
  const set = (value) => {
    const now = performance.now();
    if (value === to) return;
    if (shown == null || still.matches || !seen) {
      shown = to = value;
      at = now;
      if (seen) apply(value);
      return;
    }
    span = Math.min(Math.max(now - at, 16), LONGEST);
    from = shown;
    to = value;
    at = now;
    animate(step);
  };
  return { set, stop: () => (leave(), moving.delete(step)) };
}

/* ---------- Values ---------- */

function clock(s, digits = 3) {
  if (s == null) return "";
  const all = Number(s.toFixed(digits));
  const m = Math.floor(all / 60);
  const rest = (all - m * 60).toFixed(digits);
  return m ? `${m}:${rest.padStart(digits ? digits + 3 : 2, "0")}` : rest;
}

function long(s) {
  const m = Math.floor(s / 60);
  const rest = String(Math.floor(s % 60)).padStart(2, "0");
  return m < 60 ? `${m}:${rest}` : `${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}:${rest}`;
}

const signed = (n, digits) => `${n > 0 ? "+" : n < 0 ? "−" : ""}${Math.abs(n).toFixed(digits)}`;
const heat = (v, s) => [Math.round(v), s?.temp === "f" ? "°F" : "°C"];
const press = (v, s) => [v.toFixed(s?.pressure === "bar" ? 2 : 1), s?.pressure];
const share = (v) => [Math.round(v), "%"];
const quantity = (digits) => (v) => [v.toFixed(digits), state.peek().simracing_fuel?.unit];
const second = (v) => [clock(v)];
// The sign keeps its place at zero, or the figure would shake around your best lap
const change = (v) => [v ? signed(v, 2) : "±0.00"];
const known = (key, v) => {
  const name = t(key);
  return [name === key ? v : name];
};

// How the values of a slot are written: the text, then its unit
const WRITE = {
  "simracing.position": (v, s) => [v, s.cars && `/${s.cars}`],
  "simracing.class_position": (v, s) => [v, s.class_cars && `/${s.class_cars}`],
  "simracing.lap": (v, s) => [v, s.laps && `/${s.laps}`],
  "simracing.laps_to_go": (v) => [v.toFixed(1)],
  "simracing.time_left": (v) => [long(v)],
  "simracing.driver_time_left": (v) => [long(v)],
  "simracing.distance_left": (v) => [(v / 1000).toFixed(1), "km"],
  "simracing.last": second,
  "simracing.best": second,
  "simracing.gap": (v) => [v.toFixed(1), "s"],
  "simracing.gap_behind": (v) => [v.toFixed(1), "s"],
  "simracing.session": (v) => known(`simracing.session_${v}`, v),
  "simracing_live.time": (v) => [clock(v, 1)],
  "simracing_live.delta": change,
  "simracing_live.delta_last": change,
  "simracing_live.delta_game": change,
  "simracing_live.predicted": second,
  "simracing_live.speed": (v, s) => [v, t(s?.unit === "mph" ? "simracing.mph" : "simracing.kmh")],
  "simracing_live.rpm": (v) => [Math.round(v / 10) * 10],
  "simracing_live.boost": press,
  "simracing_live.throttle": share,
  "simracing_live.brake": share,
  "simracing_fuel.level": quantity(1),
  "simracing_fuel.per_lap": quantity(2),
  "simracing_fuel.last_lap": quantity(2),
  "simracing_fuel.to_finish": quantity(1),
  "simracing_fuel.add": quantity(1),
  "simracing_fuel.laps": (v) => [v.toFixed(1)],
  "simracing_fuel.margin": (v) => [signed(v, 1)],
  "simracing_fuel.battery": share,
  "simracing_fuel.energy": share,
  "simracing_car.bias": (v) => [v.toFixed(1), "%"],
  "simracing_car.water": heat,
  "simracing_car.oil": heat,
  "simracing_car.oil_pressure": press,
  "simracing_car.damage": share,
  "simracing_tyres.compound": (v) => known(`simracing.tyre_${v}`, v),
  "simracing_sectors.ideal": second,
  "simracing_weather.air": heat,
  "simracing_weather.track": heat,
  "simracing_weather.wetness": (v) => [v, "/7"],
};
const TYRE_VALUE = /^simracing_tyres\.(?:fl|fr|rl|rr)\.(\w+)$/;
const tyreValue = { pressure: press, wear: share, heat: null };
const GAPS = ["simracing_live.delta", "simracing_live.delta_last", "simracing_live.delta_game"];

function valueAt(path) {
  let v = state.peek();
  for (const name of path.split(".")) v = v?.[name];
  return v;
}

function written(path) {
  const v = valueAt(path);
  if (v == null || v === "" || typeof v === "object") return null;
  const tyre = path.match(TYRE_VALUE)?.[1];
  const how = tyre ? (tyre in tyreValue ? tyreValue[tyre] : heat) : WRITE[path];
  if (how && (typeof v === "number" || path.endsWith("compound") || path.endsWith("session"))) return how(v, state.peek().simracing ?? {});
  return [typeof v === "number" ? Math.round(v * 100) / 100 : typeof v === "boolean" ? t(v ? "simracing.yes" : "simracing.no") : String(v)];
}

function nameOf(path) {
  if (path === "simracing_live.time" && state.peek().simracing?.session === "stage") return t("simracing.stage_time");
  const key = `simracing.v_${path.replace(/^simracing[._]/, "").replaceAll(".", "_")}`;
  const name = t(key);
  return name === key ? path.split(".").slice(1).join(" ").replaceAll("_", " ") || path : name;
}

function put(el, text) {
  if (el.textContent !== text) el.textContent = text;
}

function Slot({ path, bare, fit }) {
  const own = path.split(".")[0];
  const ref = useWatch(
    [own, "simracing", "simracing_fuel"],
    (el) => {
      const [text, unit] = written(path) ?? [NONE];
      const [number, small] = el.lastElementChild.children;
      put(number, String(text));
      put(small, unit || "");
      if (GAPS.includes(path)) {
        const v = valueAt(path);
        el.dataset.gap = v == null || !v ? "" : v > 0 ? "slower" : "faster";
      }
    },
    [path]
  );
  return html`<div class="simracing-slot" ref=${ref}>
    ${!bare && html`<span class="simracing-name">${nameOf(path)}</span>`}
    <span class="simracing-number" data-fit=${fit}><span></span><small></small></span>
  </div>`;
}

/* ---------- Shared pieces of the dashes ---------- */

const SLOTS = {
  digital: [
    "simracing_live.time",
    "simracing.position",
    "simracing_live.delta",
    "simracing.lap",
    "simracing_live.rpm",
    "simracing.gap",
    "simracing.last",
    "simracing.best",
    "simracing_fuel.laps",
  ],
  race: [
    "simracing.position",
    "simracing_live.time",
    "simracing.lap",
    "simracing.last",
    "simracing.gap",
    "simracing.best",
    "simracing_fuel.laps",
    "simracing_fuel.per_lap",
    "simracing_live.predicted",
  ],
  analog: ["simracing.position", "simracing_fuel.laps", "simracing_live.time", "simracing_live.delta"],
  arc: ["simracing_live.time", "simracing_live.delta"],
};
// A rally stage has no opponents on the road and no laps
const ON_STAGE = {
  "simracing_live.delta": "simracing_live.throttle",
  "simracing_fuel.per_lap": "simracing_live.brake",
  "simracing_live.predicted": "simracing_live.rpm",
  "simracing.position": "simracing.distance_left",
  "simracing.lap": "simracing_live.boost",
  "simracing.gap": "simracing_car.water",
  "simracing_fuel.laps": "simracing_fuel.level",
  "simracing.last": "simracing_car.oil",
  "simracing.best": "simracing_car.damage",
};
// The strip of the race dash already shows the distance left
const RACE_ON_STAGE = { ...ON_STAGE, "simracing.position": "simracing_live.throttle" };

function slotsOf(w, design, s) {
  const other = s.session !== "stage" ? {} : design === "race" ? RACE_ON_STAGE : ON_STAGE;
  return SLOTS[design].map((path, i) => (w[`slot${i + 1}`] || "").trim() || other[path] || path);
}

const alertOf = (s) => (s.pit === "limiter" ? "limiter" : FLAGS.includes(s.flag) && s.flag !== "green" ? s.flag : s.pit === "lane" ? "lane" : "");
const alertText = (kind) => (kind === "limiter" ? t("simracing.pit_limiter") : kind === "lane" ? t("simracing.pit_lane") : t(`simracing.flag_${kind}`));

function noticeOf(s) {
  const alert = alertOf(s);
  if (alert) return [alert, alertText(alert)];
  if (s.status === "paused") return ["paused", t("simracing.paused")];
  if (s.status === "watching") return ["watching", t("simracing.watching")];
  return [null, ""];
}

function Notice({ notice: [kind, text], children }) {
  return kind ? html`<div class=${`simracing-alert is-${kind}`} role="status">${text}</div>` : (children ?? null);
}

const TITLES = {
  replay: ["simracing.replay", "simracing.replay_hint"],
  off: ["simracing.no_game", "simracing.no_game_hint"],
};

function Idle({ w }) {
  const s = usePart();
  const [title, hint] = TITLES[s?.status] ?? TITLES.off;
  const problem = PROBLEMS.includes(s?.problem) ? s.problem : null;
  return html`<${Key} class="simracing-idle" label=${t("simracing.set_up")} onPress=${() => openSheet(Setup, { w })}>
    <${Empty} icon="steering" title=${t(problem ? "simracing.needs_a_look" : title)} hint=${t(problem ? `simracing.problem_${problem}` : hint)} />
  <//>`;
}

function light(row, count, shift) {
  row.classList.toggle("is-none", count == null);
  row.classList.toggle("is-full", shift || count === LIGHTS.length);
  for (const i of LIGHTS) if (row.children[i].classList.contains("is-on") !== i < count) row.children[i].classList.toggle("is-on");
}

function Lights() {
  const ref = useLive((el, live) => light(el, live.lights, live.shift));
  return html`<div class="simracing-lights" ref=${ref} aria-hidden="true">${LIGHTS.map((i) => html`<i key=${i}></i>`)}</div>`;
}

function Live({ name, extra, children }) {
  const ref = useLive(
    (el, live) => {
      put(el.firstElementChild, live[name] == null ? NONE : String(live[name]));
      if (name === "gear" && el.classList.contains("is-shift") !== Boolean(live.shift)) el.classList.toggle("is-shift");
    },
    [name]
  );
  return html`<div class=${`simracing-live is-${name}${extra ? " is-extra" : ""}`} ref=${ref}><span></span>${children}</div>`;
}

const Gear = ({ extra }) => html`<${Live} name="gear" extra=${extra} />`;
const Speed = ({ s, extra }) => html`<${Live} name="speed" extra=${extra}><small>${t(s.unit === "mph" ? "simracing.mph" : "simracing.kmh")}</small><//>`;

function Centre({ w, s }) {
  const both = [html`<${Gear} />`, html`<${Speed} s=${s} />`];
  return html`<div class=${`simracing-centre${w.big === "speed" ? " is-speed" : ""}`}>${w.big === "speed" ? both.reverse() : both}</div>`;
}

const CHANGE_FOR = 1800;

// A new setting on the wheel shows large for a moment, so the eyes can stay on the road
function Change() {
  const [shown, setShown] = hooks.useState(null);
  const timer = hooks.useRef(0);
  hooks.useEffect(() => {
    const stop = watch(["simracing_car", "simracing"], ([car, s], [before, was]) => {
      if (!car || !before || car === before || !s || s.car_id !== was?.car_id || s.status !== "driving") return;
      const name = AIDS.find((k) => car[k] != null && before[k] != null && car[k] !== before[k]);
      if (!name) return;
      setShown([name, name === "bias" ? car[name].toFixed(1) : car[name]]);
      clearTimeout(timer.current);
      timer.current = setTimeout(() => setShown(null), CHANGE_FOR);
    });
    return () => (stop(), clearTimeout(timer.current));
  }, []);
  return shown && html`<div class="simracing-change" role="status"><span>${t(`simracing.v_car_${shown[0]}`)}</span><b>${shown[1]}</b></div>`;
}

function Aid({ s }) {
  return s.aid ? html`<span class=${`simracing-aid${s.aid_on ? " is-on" : ""}`}>${t(s.aid === "overtake" ? "simracing.overtake" : "simracing.drs")}</span>` : null;
}

/* ---------- Dashes ---------- */

function Digital({ w, s, notice }) {
  const slot = slotsOf(w, "digital", s).map((path) => html`<${Slot} key=${path} path=${path} />`);
  return html`
    <${Lights} />
    <div class="simracing-side is-left">${[slot[0], slot[2], slot[4]]}</div>
    <${Centre} w=${w} s=${s} />
    <div class="simracing-side is-right">${[slot[1], slot[3], slot[5]]}<${Aid} s=${s} /></div>
    <div class="simracing-foot"><${Notice} notice=${notice}>${slot.slice(6)}<//></div>`;
}

const DELTA_SPAN = 1.5;

function Delta() {
  const ref = useLive((el, { delta }) => {
    const [bar, text] = el.children;
    put(text, delta == null ? NONE : change(delta)[0]);
    el.dataset.gap = !delta ? "" : delta > 0 ? "slower" : "faster";
    bar.style.transform = `scaleX(${Math.max(Math.min((delta ?? 0) / DELTA_SPAN, 1), -1)})`;
  });
  return html`<div class="simracing-delta" ref=${ref}><i aria-hidden="true"></i><span></span></div>`;
}

function Stage({ s }) {
  const ref = useLive((el, { spot }) => (el.firstElementChild.style.transform = `scaleX(${spot ?? 0})`));
  return html`<div class="simracing-delta is-stage" ref=${ref}><i aria-hidden="true"></i><span>${s.distance_left == null ? NONE : `${(s.distance_left / 1000).toFixed(1)} km ${t("simracing.to_the_finish")}`}</span></div>`;
}

function Race({ w, s, notice }) {
  const car = usePart("car");
  const slots = slotsOf(w, "race", s);
  const aids = AIDS.filter((k) => car?.[k] != null);
  return html`
    <${Lights} />
    <${Notice} notice=${notice}>${s.session === "stage" ? html`<${Stage} s=${s} />` : html`<${Delta} />`}<//>
    <div class="simracing-side is-left">${[0, 2, 4].map((i) => html`<${Slot} key=${i} path=${slots[i]} />`)}</div>
    <${Centre} s=${s} w=${w} />
    <div class="simracing-side is-right">${[1, 3, 5].map((i) => html`<${Slot} key=${i} path=${slots[i]} />`)}</div>
    <div class="simracing-foot">${[6, 7, 8].map((i) => html`<${Slot} key=${i} path=${slots[i]} />`)}</div>
    ${
      (aids.length > 0 || s.aid) &&
      html`<div class="simracing-aids">
      ${aids.map((k) => html`<div key=${k} class=${`is-${k}${car[`${k}_on`] ? " is-on" : ""}`}><span>${t(k === "bias" ? "simracing.bias" : `simracing.v_car_${k}`)}</span><b>${k === "bias" ? car[k].toFixed(1) : car[k]}</b></div>`)}
      ${s.aid && html`<div class=${`is-aid${s.aid_on ? " is-on" : ""}`}><b>${t(s.aid === "overtake" ? "simracing.overtake" : "simracing.drs")}</b></div>`}
    </div>`
    }`;
}

const SWEEP = 270;
const START = -135;
const polar = (angle, r) => {
  const a = ((angle - 90) * Math.PI) / 180;
  return [100 + r * Math.cos(a), 100 + r * Math.sin(a)].map((v) => v.toFixed(2));
};
const bow = (from, to, r) => `M${polar(from, r).join(" ")}A${r} ${r} 0 ${to - from > 180 ? 1 : 0} 1 ${polar(to, r).join(" ")}`;

// The scale follows the car: its own rev limit, and a top speed that only grows for a car that goes past it
const highest = new Map();
const TOPS = { kmh: [320, 360, 400, 480], mph: [200, 240, 280, 320] };

function useTop(name, first) {
  const s = usePart();
  const id = `${name} ${s?.unit} ${s?.car_id ?? s?.car ?? ""}`;
  const [top, setTop] = hooks.useState(first);
  hooks.useEffect(
    () =>
      watch(LIVE, ([live]) => {
        const v = live?.[name];
        if (v != null && v > (highest.get(id) ?? first)) highest.set(id, v * 1.04);
        setTop(highest.get(id) ?? first);
      }),
    [id, first]
  );
  return top;
}

function useRevs() {
  const car = usePart("car");
  const seen = useTop("rpm", 7000);
  const max = car?.max_rpm || seen;
  return { max: Math.max(Math.ceil((max * 1.02) / 1000), 1) * 1000, red: car?.shift_rpm };
}

function Dial({ kind, max, step, minor, red, divide = 1, name, digits, children }) {
  const angle = (v) => START + (Math.min(Math.max(v, 0), max) / max) * SWEEP;
  const ref = hooks.useRef(null);
  hooks.useEffect(() => {
    const needle = glide(ref.current.parentElement, (v) => ref.current && (ref.current.style.transform = `rotate(${v}deg)`));
    const stop = watch(LIVE, ([live]) => needle.set(angle(live?.[kind] ?? 0)));
    return () => (stop(), needle.stop());
  }, [kind, max]);
  const ticks = [];
  for (let v = 0; v <= max + 1e-6; v += step / minor) ticks.push(v);
  const main = (v) => Math.abs(v / step - Math.round(v / step)) < 1e-6;
  return html`<div class=${`simracing-dial is-${kind}`}>
    <svg viewBox="0 0 200 200" aria-hidden="true">
      <circle class="simracing-face" cx="100" cy="100" r="98" />
      ${red && red < max && html`<path class="simracing-red" d=${bow(angle(red), angle(max), 94)} />`}
      ${ticks.map((v) => {
        const [x, y] = polar(angle(v), 92);
        const [a, b] = polar(angle(v), main(v) ? 80 : 87);
        return html`<path key=${v} class=${`${main(v) ? "is-main" : ""}${red && v >= red ? " is-red" : ""}`} d=${`M${x} ${y}L${a} ${b}`} />`;
      })}
      ${ticks.filter(main).map((v) => {
        const [x, y] = polar(angle(v), digits > 2 ? 63 : 66);
        return html`<text key=${v} x=${x} y=${y} class=${red && v >= red ? "is-red" : ""} font-size=${digits > 2 ? 14 : 18}>${Math.round(v / divide)}</text>`;
      })}
      <text class="simracing-dial-name" x="100" y="66" font-size="10">${name}</text>
    </svg>
    <div class="simracing-needle" ref=${ref}><i></i></div>
    <b class="simracing-hub"></b>
    <div class="simracing-dial-low">${children}</div>
  </div>`;
}

function Rpm({ children }) {
  const { max, red } = useRevs();
  return html`<${Dial} kind="rpm" max=${max} step=${max > 11000 ? 2000 : 1000} minor=${max > 11000 ? 4 : 2} red=${red} divide=${1000} name=${`${t("simracing.rpm")} ×1000`}>${children}<//>`;
}

function Kmh({ w, s, children }) {
  const mph = s.unit === "mph";
  const scale = TOPS[mph ? "mph" : "kmh"];
  const seen = useTop("speed", scale[0]);
  const asked = Number(w.top) > 0 ? Math.min(Number(w.top), 600) : 0;
  const max = asked || scale.find((v) => v >= seen) || scale.at(-1);
  const step = max > (mph ? 160 : 200) ? 40 : 20;
  return html`<${Dial} kind="speed" max=${max} step=${step} minor=${step === 40 ? 4 : 2} digits=${3} name=${t(mph ? "simracing.mph" : "simracing.kmh")}>${children}<//>`;
}

function Tank() {
  const f = usePart("fuel");
  if (f?.percent == null) return null;
  return html`<div class="simracing-tank" role="img" aria-label=${`${t("simracing.tank")} ${f.percent} %`}><${Icon} name="drop" /><b><i style=${{ transform: `scaleX(${f.percent / 100})` }}></i></b></div>`;
}

function Analog({ w, s, notice }) {
  const slots = slotsOf(w, "analog", s);
  const dial = w.dial || "both";
  const one = dial !== "both";
  return html`
    <${Lights} />
    <div class=${`simracing-cluster${one ? " is-one" : ""}`}>
      ${dial !== "speed" && html`<${Rpm}>${one ? html`<${Gear} /><${Speed} s=${s} />` : html`<${Slot} key=${slots[0]} path=${slots[0]} /><${Gear} extra /><${Speed} s=${s} extra />`}<//>`}
      <div class="simracing-between">
        ${one ? html`<${Slot} key=${slots[0]} path=${slots[0]} /><${Slot} key=${slots[1]} path=${slots[1]} />` : html`<${Gear} />`}
        <${Slot} key=${slots[2]} path=${slots[2]} /><${Slot} key=${slots[3]} path=${slots[3]} />
        <${Tank} />
      </div>
      ${dial !== "rpm" && html`<${Kmh} w=${w} s=${s}>${one ? html`<${Gear} />` : html`<${Slot} key=${slots[1]} path=${slots[1]} />`}<//>`}
    </div>
    <${Notice} notice=${notice} />`;
}

const BAND = 84;
const BAND_LENGTH = (SWEEP / 180) * Math.PI * BAND;

function Arc({ w, s, notice }) {
  const { max, red } = useRevs();
  const ref = hooks.useRef(null);
  const slots = slotsOf(w, "arc", s);
  hooks.useEffect(() => {
    const line = glide(ref.current.ownerSVGElement, (v) => ref.current && (ref.current.style.strokeDashoffset = (BAND_LENGTH * (1 - v)).toFixed(1)));
    const stop = watch(LIVE, ([live]) => {
      line.set(Math.min(Math.max((live?.rpm ?? 0) / max, 0), 1));
      ref.current?.classList.toggle("is-shift", Boolean(live?.shift));
    });
    return () => (stop(), line.stop());
  }, [max]);
  const at = (v) => START + (v / max) * SWEEP;
  const marks = [];
  for (let v = 0; v <= max; v += max > 11000 ? 2000 : 1000) marks.push(v);
  return html`<div class="simracing-ring">
      <svg viewBox="0 0 200 200" aria-hidden="true">
        <path class="simracing-band" d=${bow(START, -START, BAND)} />
        ${red && red < max && html`<path class="simracing-red" d=${bow(at(red), -START, 97)} />`}
        <path class="simracing-revs" ref=${ref} d=${bow(START, -START, BAND)} stroke-dasharray=${BAND_LENGTH} stroke-dashoffset=${BAND_LENGTH} />
        ${marks.map((v) => {
          const [x, y] = polar(at(v), 65);
          return html`<text key=${v} x=${x} y=${y} font-size="9" class=${red && v >= red ? "is-red" : ""}>${v / 1000}</text>`;
        })}
      </svg>
      <${Centre} w=${w} s=${s} />
    </div>
    <div class="simracing-foot"><${Notice} notice=${notice}>${slots.map((path) => html`<${Slot} key=${path} path=${path} />`)}<//></div>`;
}

const DESIGNS = { digital: Digital, race: Race, analog: Analog, arc: Arc };

const NOTICE_FOR = 4000;

// Large while it is news, then a short tag, so the values it covered come back
function useNews(kind) {
  const [old, setOld] = hooks.useState(null);
  hooks.useEffect(() => {
    setOld(null);
    if (!kind) return undefined;
    const timer = setTimeout(() => setOld(kind), NOTICE_FOR);
    return () => clearTimeout(timer);
  }, [kind]);
  return old !== kind;
}

function Dash({ w }) {
  const s = usePart();
  const news = useNews(s?.on ? alertOf(s) : "");
  if (!s?.on) return html`<${Idle} w=${w} />`;
  const design = w.design in DESIGNS ? w.design : "digital";
  const [kind, text] = noticeOf(s);
  const alert = alertOf(s),
    brief = alert && !news && design !== "race";
  const tag = [brief && text, s.demo && t("simracing.demo_tag")].filter(Boolean).join(" · ");
  return html`<div class=${`simracing-dash is-${design}${kind ? ` is-${kind}` : ""}${kind && !brief ? " has-notice" : ""}${alert ? " has-alert" : ""}${tag ? " is-tagged" : ""}`} role="group" aria-label=${s.title}>
    <${DESIGNS[design]} w=${w} s=${s} notice=${brief ? [null, ""] : [kind, text]} />
    <${Change} />
    ${tag && html`<span class=${`simracing-tag${brief ? " is-alert" : ""}`} data-fit="0.75">${tag}</span>`}
  </div>`;
}

function Flag({ w }) {
  const s = usePart();
  if (!s?.on) return html`<${Idle} w=${w} />`;
  const kind = alertOf(s) || (s.flag === "green" ? "green" : "");
  const where = kind === "yellow" && s.yellow_sectors?.length ? t("simracing.in_sector", { n: s.yellow_sectors.join(", ") }) : "";
  return html`<div class=${`simracing-flag${kind ? ` is-${kind}` : ""}`} role="status">
    ${kind ? html`<span class="simracing-word">${alertText(kind)}</span>${where && html`<span class="simracing-where">${where}</span>`}` : html`<${Icon} name="flag" /><span>${t("simracing.no_flag")}</span>`}
  </div>`;
}

/* ---------- Canvas ---------- */

// Two layers: the ground is drawn once, only the cars are drawn again
function canvas(root, { ground, front, size }) {
  const layers = [...root.querySelectorAll("canvas")];
  const pens = layers.map((c) => c.getContext("2d"));
  const box = { w: 0, h: 0, dpr: 1, ink: {}, seen: true };
  const clear = (i) => {
    pens[i].setTransform(1, 0, 0, 1, 0, 0);
    pens[i].clearRect(0, 0, layers[i].width, layers[i].height);
    pens[i].setTransform(box.dpr, 0, 0, box.dpr, 0, 0);
  };
  const paint = () => {
    if (!box.w || !box.seen) return;
    const css = getComputedStyle(root);
    for (const name of ["text", "text-2", "line", "raise", "tile", "accent-hi", "ground"]) box.ink[name] = css.getPropertyValue(`--${name}`).trim() || "#888";
    box.font = css.fontFamily;
    box.badges = new Map();
    if (layers[1]) {
      clear(0);
      ground?.(pens[0], box);
    }
    draw();
  };
  const draw = () => {
    if (!box.w || !box.seen) return;
    clear(layers.length - 1);
    front(pens.at(-1), box);
  };
  const watcher = new ResizeObserver(() => {
    box.w = root.clientWidth;
    box.h = root.clientHeight;
    box.dpr = Math.min(window.devicePixelRatio || 1, 2);
    for (const c of layers) {
      c.width = Math.round(box.w * box.dpr);
      c.height = Math.round(box.h * box.dpr);
    }
    size?.(box);
    paint();
  });
  watcher.observe(root);
  const leave = onSight(root, (seen) => {
    const back = seen && !box.seen;
    box.seen = seen;
    if (back) paint();
  });
  const theme = new MutationObserver(paint);
  theme.observe(document.documentElement, { attributes: true, attributeFilter: ["data-light", "style"] });
  return { box, paint, draw, pen: pens[0], stop: () => (watcher.disconnect(), leave(), theme.disconnect()) };
}

const YELLOW = "#f2c200";
const MARKS = { best: "#a866ff", own: "#2fb866", slow: "#e0b400" };

function inkOn(color) {
  const hex = /^#([0-9a-f]{6})$/i.exec(color)?.[1];
  if (!hex) return "#fff";
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(hex.slice(i, i + 2), 16));
  return r * 0.299 + g * 0.587 + b * 0.114 > 140 ? "#111" : "#fff";
}

const apart = (a, b) => ((((a - b) % 1) + 1.5) % 1) - 0.5;

// Every car goes from one position to the next at the speed it really has, seen ten times a second
function crowd({ box, draw }, pause) {
  const cars = new Map();
  let at = 0,
    span = 100,
    heading = null,
    drawn = 0;
  // On a whole track a car moves by a pixel or less per frame, so those maps are drawn less often than the needles
  const step = (now) => {
    const k = Math.min(Math.max(now - at, 0) / span, 1);
    for (const c of cars.values()) {
      if (c.to.x != null) {
        c.x = c.from.x + (c.to.x - c.from.x) * k;
        c.y = c.from.y + (c.to.y - c.from.y) * k;
      } else c.x = c.y = null;
      c.spot = c.to.spot == null ? null : (c.from.spot + apart(c.to.spot, c.from.spot) * k + 1) % 1;
    }
    if (heading) heading.now = heading.from + heading.by * k;
    if (now - drawn >= pause || still.matches) {
      drawn = now;
      draw();
    }
    return k < 1;
  };
  const set = (spots) => {
    const now = performance.now();
    span = Math.min(Math.max(now - at, 16), LONGEST);
    at = now;
    const seen = new Set();
    for (const [id, x, y, spot] of spots?.cars ?? []) {
      seen.add(id);
      const c = cars.get(id) ?? { id };
      const near = c.x != null && x != null && Math.hypot(c.x - x, c.y - y) < 150 && !still.matches;
      const same = c.spot != null && spot != null && Math.abs(apart(spot, c.spot)) < 0.03 && !still.matches;
      c.from = { x: near ? c.x : x, y: near ? c.y : y, spot: same ? c.spot : spot };
      c.to = { x, y, spot };
      cars.set(id, c);
    }
    for (const id of cars.keys()) if (!seen.has(id)) cars.delete(id);
    if (spots?.heading == null) heading = null;
    else {
      const from = heading && !still.matches ? heading.now : spots.heading;
      heading = { from, by: apart(spots.heading / 360, from / 360) * 360, now: from };
    }
    if (box.seen) animate(step);
    else step(at + span);
  };
  return { cars, set, heading: () => heading?.now ?? null, stop: () => moving.delete(step) };
}

/* ---------- Track map ---------- */

const BINS = 160;
const FOLLOW = 260;
const NEAR = 3;

function pointAt(points, spot) {
  let low = 0,
    high = points.length;
  while (low < high) {
    const mid = (low + high) >> 1;
    if (points[mid][2] < spot) low = mid + 1;
    else high = mid;
  }
  const a = points[(low - 1 + points.length) % points.length],
    b = points[low % points.length];
  const span = (b[2] - a[2] + 1) % 1 || 1;
  const k = Math.min(((spot - a[2] + 1) % 1) / span, 1);
  return { x: a[0] + (b[0] - a[0]) * k, y: a[1] + (b[1] - a[1]) * k, dx: b[0] - a[0], dy: b[1] - a[1] };
}

// Each badge is drawn once and then copied: sixty cars cost sixty copies, not sixty outlines and texts
function dot(pen, x, y, r, color, look, badges, dpr) {
  const key = `${color} ${look.text} ${look.me} ${look.hollow} ${r.toFixed(1)}`;
  let badge = badges.get(key);
  if (!badge) {
    badge = document.createElement("canvas");
    const half = Math.ceil(r * (look.text?.length > 2 ? 0.45 * look.text.length + 1.4 : 1.6) + 2);
    badge.half = half;
    badge.width = badge.height = Math.ceil(half * 2 * dpr);
    const own = badge.getContext("2d");
    own.scale(dpr, dpr);
    stamp(own, half, half, r, color, look);
    if (badges.size > 400) badges.clear();
    badges.set(key, badge);
  }
  pen.drawImage(badge, Math.round((x - badge.half) * dpr) / dpr, Math.round((y - badge.half) * dpr) / dpr, badge.width / dpr, badge.height / dpr);
}

function stamp(pen, x, y, r, color, { text, me, hollow, ink, font }) {
  pen.globalAlpha = hollow ? 0.45 : 1;
  const wide = text && text.length > 2;
  if (text) pen.font = `700 ${Math.round(r * (me ? 1.2 : 1.15))}px ${font}`;
  const half = wide ? Math.max(pen.measureText(text).width / 2 + r * 0.35, r) : r;
  pen.beginPath();
  if (wide) {
    pen.moveTo(x - half + r * 0.6, y - r);
    pen.arcTo(x + half, y - r, x + half, y + r, r * 0.6);
    pen.arcTo(x + half, y + r, x - half, y + r, r * 0.6);
    pen.arcTo(x - half, y + r, x - half, y - r, r * 0.6);
    pen.arcTo(x - half, y - r, x + half, y - r, r * 0.6);
    pen.closePath();
  } else pen.arc(x, y, r, 0, 7);
  if (me) {
    pen.lineWidth = r * 0.5;
    pen.strokeStyle = ink.text;
    pen.stroke();
  } else {
    pen.lineWidth = Math.max(r * 0.28, 1.5);
    pen.strokeStyle = ink.ground;
    pen.stroke();
  }
  pen.fillStyle = color;
  pen.fill();
  if (text) {
    pen.fillStyle = me ? ink.ground : inkOn(color);
    pen.textAlign = "center";
    pen.textBaseline = "middle";
    pen.fillText(text, x, y + r * 0.08);
  }
}

// What was measured on this lap, by place on the track
function traces() {
  const speed = new Array(BINS),
    delta = new Array(BINS);
  let bin = -1,
    before = null;
  return {
    speed,
    delta,
    add(live) {
      if (live?.spot == null) return -1;
      const next = Math.min(Math.floor(live.spot * BINS), BINS - 1);
      if (next === bin) return -1;
      const crossed = bin >= 0 && next === (bin + 1) % BINS;
      bin = next;
      speed[bin] = live.speed ?? undefined;
      delta[bin] = crossed && before != null && live.delta != null ? live.delta - before : undefined;
      before = live.delta;
      return bin;
    },
  };
}

function shades(kind, trace) {
  if (kind === "delta") return Array.from(trace.delta, (d) => (d == null ? null : d < -0.004 ? "#2fb866" : d > 0.004 ? "#e5484d" : "#8a8a8a"));
  const seen = trace.speed.filter((v) => v != null),
    low = Math.min(...seen),
    span = Math.max(Math.max(...seen) - low, 40);
  return Array.from(trace.speed, (v) => (v == null ? null : `hsl(${Math.round(((v - low) / span) * 130)} 70% 48%)`));
}

function mapEngine(root, w, shape) {
  const { design } = shape;
  let track = null,
    meta = new Map(),
    fit = null,
    foot = 0,
    outline = null,
    sectors = null,
    race = {};
  const trace = traces();
  const paintBy = w.paint?.startsWith("simracing_live.") ? w.paint.slice(15) : null;
  const flat = design === "strip",
    ring = design === "ring",
    follow = design === "follow",
    minimal = design === "minimal";

  const place = (box) => {
    fit = null;
    foot = flat ? (root.parentElement.querySelector(".simracing-strip-foot")?.offsetHeight ?? 0) : 0;
    if (!track?.box || flat || ring) return;
    const [x, y, tw, th] = track.box;
    const pad = Math.max(Math.min(box.w, box.h) * (minimal ? 0.09 : 0.1), 12);
    const [left, top] = [pad, pad + (shape.head && !follow ? shape.head() : 0)];
    const [iw, ih] = [box.w - pad * 2, box.h - top - pad - (track.learning != null ? 36 : 0)];
    const straight = Math.min(iw / (tw || 1), ih / (th || 1)),
      turned = Math.min(iw / (th || 1), ih / (tw || 1));
    const over = turned > straight * 1.15;
    const k = over ? turned : straight;
    fit = { k, over, cx: x + tw / 2, cy: y + th / 2, mx: left + iw / 2, my: top + ih / 2 };
  };

  // From metres on the ground to the screen
  const spin = (box) => {
    if (!follow) {
      const { k, over, cx, cy, mx, my } = fit;
      return over ? [0, k, -k, 0, mx + cy * k, my - cx * k] : [k, 0, 0, k, mx - cx * k, my - cy * k];
    }
    const me = crew.cars.get(shape.me);
    if (me?.x == null) return null;
    const k = Math.min(box.w, box.h) / FOLLOW,
      a = w.up === "north" ? 0 : (-(crew.heading() ?? 0) * Math.PI) / 180;
    const c = Math.cos(a) * k,
      n = Math.sin(a) * k;
    const [mx, my] = [box.w / 2, box.h * (w.up === "north" ? 0.5 : 0.66)];
    return [c, n, -n, c, mx - me.x * c + me.y * n, my - me.x * n - me.y * c];
  };
  const on = (m, p) => [m[0] * p.x + m[2] * p.y + m[4], m[1] * p.x + m[3] * p.y + m[5]];

  const lane = (box) => {
    const tall = box.h > box.w * 1.3;
    const pad = Math.max(Math.min(box.w, box.h) * 0.12, 16);
    const low = foot ? Math.max(pad, box.h * 0.05 + foot + pad * 0.5) : pad;
    return (spot) => (tall ? [box.w * 0.5, box.h - low - spot * (box.h - pad - low)] : [pad + spot * (box.w - pad * 2), box.h * 0.42]);
  };
  const hoop = (box) => {
    const r = Math.min(box.w, box.h) * 0.41;
    return (spot, away = 0) => {
      const a = spot * Math.PI * 2 - Math.PI / 2;
      return [box.w / 2 + (r + away) * Math.cos(a), box.h / 2 + (r + away) * Math.sin(a)];
    };
  };

  const width = (box) => (follow ? 14 : Math.min(Math.max(Math.min(box.w, box.h) * (minimal ? 0.01 : 0.022), minimal ? 2 : 4), 14));

  const road = (pen, box, m) => {
    const thick = width(box),
      k = follow ? 1 : Math.hypot(m[0], m[1]);
    pen.save();
    pen.transform(...m);
    pen.lineJoin = pen.lineCap = "round";
    if (!minimal) {
      pen.lineWidth = (follow ? thick + 4 : thick * 1.7) / k;
      pen.strokeStyle = box.ink.line;
      pen.stroke(outline);
    }
    pen.lineWidth = thick / k;
    pen.strokeStyle = track.learning != null ? box.ink["text-2"] : minimal ? box.ink.text : box.ink["text-2"];
    pen.stroke(outline);
    pen.restore();
  };

  // A stretch of the lap in another colour, on any of the drawings
  const stretch = (pen, box, m, from, to, color, thick) => {
    pen.beginPath();
    const steps = Math.max(Math.ceil((to - from) * 200), 2);
    for (let i = 0; i <= steps; i++) {
      const spot = from + ((to - from) * i) / steps;
      const [x, y] = ring ? hoop(box)(spot) : flat ? lane(box)(spot) : on(m, pointAt(track.points, Math.min(spot, 0.99999)));
      if (i) pen.lineTo(x, y);
      else pen.moveTo(x, y);
    }
    pen.lineWidth = thick;
    pen.lineCap = "butt";
    pen.lineJoin = "round";
    pen.strokeStyle = color;
    pen.stroke();
  };

  const tick = (pen, box, m, spot, size, color, thick) => {
    let x, y, nx, ny;
    if (ring) [[x, y], [nx, ny]] = [hoop(box)(spot, -size), hoop(box)(spot, size)];
    else if (flat) {
      const tall = box.h > box.w * 1.3,
        [cx, cy] = lane(box)(spot);
      [x, y, nx, ny] = tall ? [cx - size, cy, cx + size, cy] : [cx, cy - size, cx, cy + size];
    } else {
      const p = pointAt(track.points, spot || 0.0005),
        [cx, cy] = on(m, p),
        far = Math.hypot(p.dx, p.dy) || 1;
      const k = Math.hypot(m[0], m[1]);
      const ox = ((m[0] * -p.dy + m[2] * p.dx) / far / k) * size,
        oy = ((m[1] * -p.dy + m[3] * p.dx) / far / k) * size;
      [x, y, nx, ny] = [cx - ox, cy - oy, cx + ox, cy + oy];
    }
    pen.beginPath();
    pen.moveTo(x, y);
    pen.lineTo(nx, ny);
    pen.lineCap = "butt";
    pen.lineWidth = thick;
    pen.strokeStyle = color;
    pen.stroke();
  };

  const starts = () => (track?.sectors?.length > 1 ? track.sectors : []);

  const marks = (pen, box, m) => {
    const thick = follow ? width(box) * Math.hypot(m[0], m[1]) : width(box);
    const lines = starts(),
      ends = [...lines.slice(1), 1];
    if (w.paint === "simracing_sectors" && lines.length) {
      const now = sectors?.now ?? [],
        last = sectors?.last ?? [];
      lines.forEach((from, i) => {
        const mark = (now[i] ?? last[i])?.mark;
        if (mark) stretch(pen, box, m, from, ends[i], MARKS[mark], thick);
      });
    }
    for (const n of race.yellow_sectors ?? []) if (lines[n - 1] != null) stretch(pen, box, m, lines[n - 1], ends[n - 1], YELLOW, thick * 1.2);
    if (minimal) return;
    for (const spot of lines.slice(1)) tick(pen, box, m, spot, thick * 1.3, box.ink.text, 2);
    tick(pen, box, m, 0, thick * 1.8, box.ink.text, Math.max(thick * 0.5, 3));
    if (track && !track.closed && track.learning == null) tick(pen, box, m, flat ? 1 : 0.9999, thick * 1.8, box.ink.text, Math.max(thick * 0.5, 3));
  };

  const names = (pen, box, m) => {
    if (!track.corners?.length || Math.min(box.w, box.h) < 340 || follow) return;
    pen.font = `500 ${Math.round(Math.min(Math.max(Math.min(box.w, box.h) * 0.026, 11), 16))}px ${box.font}`;
    pen.fillStyle = box.ink["text-2"];
    pen.textBaseline = "middle";
    pen.textAlign = "left";
    const [cx, cy] = on(m, { x: track.box[0] + track.box[2] / 2, y: track.box[1] + track.box[3] / 2 });
    // Clear of the badges, on the outside of the corner first, and never on another stretch of road
    const far = Math.max(Math.min(box.w, box.h) * 0.034, 7.5) * 1.5 + 6,
      edge = width(box) + 2,
      half = 8;
    const line = track.points.map(([x, y]) => on(m, { x, y })),
      used = [];
    for (const [name, from, to] of track.corners) {
      const [x, y] = on(m, pointAt(track.points, (from + apart(to, from) / 2 + 1) % 1));
      const size = pen.measureText(name).width,
        sx = x > cx ? 1 : -1,
        sy = y > cy ? 1 : -1;
      const places = [
        [sx, sy * 0.4],
        [0, sy],
        [-sx, sy * 0.4],
        [0, -sy],
      ].map(([dx, dy]) => {
        const left = Math.min(Math.max(x + dx * far - (dx > 0 ? 0 : dx < 0 ? size : size / 2), 4), box.w - size - 4),
          middle = y + dy * far;
        return [left, middle - half, left + size, middle + half];
      });
      const area = places.find(
        (p) =>
          p[1] > 0 &&
          p[3] < box.h &&
          !used.some((u) => p[0] < u[2] && p[2] > u[0] && p[1] < u[3] && p[3] > u[1]) &&
          !line.some(([px, py]) => px > p[0] - edge && px < p[2] + edge && py > p[1] - edge && py < p[3] + edge)
      );
      if (!area) continue;
      used.push(area);
      pen.fillText(name, area[0], area[1] + half);
    }
  };

  const base = (pen, box) => {
    const drawn = track?.path && outline;
    let m = null;
    if (ring || flat) {
      stretch(pen, box, null, 0, 1, box.ink.line, width(box) * 1.7);
      stretch(pen, box, null, 0, 1, box.ink["text-2"], width(box));
    } else {
      if (!drawn || (!fit && !follow)) return;
      m = spin(box);
      if (!m) return;
      road(pen, box, m);
    }
    if (!(ring || flat) && !track.points?.length) return;
    if (paintBy) {
      const thick = follow ? width(box) * Math.hypot(m[0], m[1]) : width(box);
      shades(paintBy, trace).forEach((color, i) => color && stretch(pen, box, m, i / BINS, (i + 1.15) / BINS, color, thick));
    }
    marks(pen, box, m);
    if (m && !minimal) names(pen, box, m);
  };

  const shown = () => {
    const all = [...crew.cars.values()].map((c) => ({ ...c, ...meta.get(c.id), spot: c.spot, x: c.x, y: c.y, me: c.id === shape.me }));
    const me = all.find((c) => c.me);
    if (!me) return all;
    if (minimal) return all.filter((c) => c.me || c.position === 1 || (me.position && c.position && Math.abs(c.position - me.position) === 1));
    if (w.who === "class") return all.filter((c) => c.me || c.pace || c.class === me.class);
    if (w.who === "near" && me.spot != null) {
      const away = (c) => apart(c.spot ?? me.spot + 0.5, me.spot);
      const line = all.filter((c) => !c.me && c.spot != null).sort((a, b) => away(a) - away(b));
      const ahead = line.filter((c) => away(c) >= 0).slice(0, NEAR),
        behind = line.filter((c) => away(c) < 0).slice(-NEAR);
      return [...ahead, ...behind, me];
    }
    return all;
  };

  const front = (pen, box) => {
    if (follow) base(pen, box);
    const cars = shown();
    const m = ring || flat ? null : fit || follow ? spin(box) : null;
    const size = Math.min(box.w, box.h);
    const crowded = cars.length > 30 ? 0.78 : 1;
    const label = w.label || "position";
    const r = Math.max((minimal ? 0.026 : follow ? 0.045 : 0.034) * size * crowded, minimal ? 4 : label === "none" ? 4 : 7.5) * (label === "none" && !minimal ? 0.62 : 1);
    cars.sort((a, b) => (a.me ? 1 : b.me ? -1 : (b.position ?? 999) - (a.position ?? 999)));
    const lift = flat ? size * (label === "none" ? 0.05 : 0.09) + r : 0,
      tall = box.h > box.w * 1.3;
    for (const c of cars) {
      const at = ring ? c.spot != null && hoop(box)(c.spot) : flat ? c.spot != null && lane(box)(c.spot) : m && c.x != null && on(m, c);
      if (!at || at[0] < -40 || at[1] < -40 || at[0] > box.w + 40 || at[1] > box.h + 40) continue;
      if (lift && !c.me) {
        // Above the line, below the line, by race position: a car never jumps from one side to the other on its own
        const away = (c.position ?? 0) % 2 ? -lift : lift,
          [x, y] = at;
        if (tall) at[0] += away;
        else at[1] += away;
        pen.beginPath();
        pen.moveTo(x, y);
        pen.lineTo(at[0], at[1]);
        pen.lineWidth = 1;
        pen.strokeStyle = box.ink["text-2"];
        pen.stroke();
      }
      if (c.me && follow) {
        arrow(pen, box, at, r * 1.15);
        continue;
      }
      const color = c.me ? box.ink["accent-hi"] : c.pace ? YELLOW : c.color || (minimal && c.position === 1 ? box.ink.text : box.ink["text-2"]);
      const text = label === "none" || minimal ? "" : c.pace ? "SC" : String(c[label] ?? "");
      dot(pen, at[0], at[1], c.me ? r * 1.2 : r, color, { text, me: c.me, hollow: Boolean(c.pit && !c.me), ink: box.ink, font: box.font }, box.badges, box.dpr);
    }
  };

  const arrow = (pen, box, [x, y], r) => {
    pen.save();
    pen.translate(x, y);
    if (w.up === "north") pen.rotate(((crew.heading() ?? 0) * Math.PI) / 180);
    pen.beginPath();
    pen.moveTo(0, -r * 1.5);
    pen.lineTo(r, r);
    pen.lineTo(0, r * 0.5);
    pen.lineTo(-r, r);
    pen.closePath();
    pen.lineJoin = "round";
    pen.lineWidth = r * 0.4;
    pen.strokeStyle = box.ink.text;
    pen.stroke();
    pen.fillStyle = box.ink["accent-hi"];
    pen.fill();
    pen.restore();
  };

  const view = canvas(root, { ground: follow ? null : base, front, size: place });
  const crew = crowd(view, follow ? 30 : 45);
  const stop = watch(["simracing_track", "simracing_cars", "simracing_spots", "simracing_live", "simracing_sectors", "simracing"], ([tr, cars, spots, live, sect, s], was) => {
    let whole = false;
    if (tr !== was[0]) {
      track = tr;
      outline = tr?.path ? new Path2D(tr.path) : null;
      place(view.box);
      whole = true;
    }
    if (cars !== was[1]) meta = new Map((cars?.list ?? []).map((c) => [c.id, c]));
    if (sect !== was[4]) {
      sectors = sect;
      whole ||= w.paint === "simracing_sectors";
    }
    if (s?.yellow_sectors?.join() !== race.yellow_sectors?.join()) whole = true;
    race = s ?? {};
    if (paintBy && live !== was[3] && trace.add(live) >= 0 && !follow) whole = true;
    if (whole) view.paint();
    if (spots !== was[2]) {
      shape.me = spots?.me ?? null;
      crew.set(spots);
    }
  });
  return () => (stop(), crew.stop(), view.stop());
}

function useNeighbours() {
  const cars = usePart("cars");
  const me = cars?.list?.find((c) => c.me);
  const near = (cars?.list ?? []).filter((c) => !c.me && !c.pit && !c.pace && c.gap != null).sort((a, b) => a.gap - b.gap);
  return { me, ahead: near.find((c) => c.gap >= 0), behind: near.filter((c) => c.gap < 0).at(-1), cars };
}

function StripFoot({ s }) {
  const { ahead, behind } = useNeighbours();
  if (s.session === "stage") {
    return html`<div class="simracing-strip-foot">${s.distance_left != null && html`<span><b>${(s.distance_left / 1000).toFixed(1)} km</b> ${t("simracing.to_the_finish")}</span>`}</div>`;
  }
  const one = (c, name) => c && html`<span>${name} <b>${c.short || c.number || c.position}</b> ${Math.abs(c.gap).toFixed(1)} s</span>`;
  return html`<div class="simracing-strip-foot">${one(behind, t("simracing.behind")) || html`<span></span>`}${one(ahead, t("simracing.ahead"))}</div>`;
}

function TrackMap({ w }) {
  const s = usePart();
  if (!s?.on) return html`<${Idle} w=${w} />`;
  return html`<${Circuit} w=${w} s=${s} />`;
}

function Circuit({ w, s }) {
  const track = usePart("track");
  const placed = usePart("spots", (spots) => Boolean(spots?.cars?.some((c) => c[3] != null)));
  const root = hooks.useRef(null);
  const head = hooks.useRef(null);
  const drawn = Boolean(track?.path);
  const asked = ["full", "follow", "ring", "strip", "minimal"].includes(w.design) ? w.design : "full";
  // A stage is not a loop, and a game that only gives the share of the lap has nothing to draw but a ring
  const design = asked === "ring" && s.session === "stage" ? "strip" : drawn || asked === "strip" ? asked : placed ? (s.session === "stage" ? "strip" : "ring") : asked;
  const ready = placed || drawn;
  hooks.useEffect(() => (ready ? mapEngine(root.current, w, { design, head: () => head.current?.offsetHeight ?? 0 }) : undefined), [ready, design, w.who, w.label, w.up, w.paint]);
  const learning = track?.learning != null;
  const small = design === "minimal" || design === "strip" || design === "ring";
  if (!ready) return html`<${Empty} icon="map-pin" title=${t("simracing.no_map")} hint=${t("simracing.no_map_hint")} />`;
  return html`<div class=${`simracing-map is-${design}`} role="img" aria-label=${[t("simracing.map"), track?.name, track?.layout].filter(Boolean).join(", ")}>
    <div class="simracing-canvas" ref=${root} key=${design}>${design !== "follow" && html`<canvas></canvas>`}<canvas></canvas></div>
    ${!small && track?.name && html`<div class="simracing-map-head" ref=${head}><b>${track.name}</b>${track.layout && html`<span>${track.layout}</span>`}</div>`}
    ${design === "ring" && html`<div class="simracing-map-centre"><${Slot} path=${s.session === "race" || s.position ? "simracing.position" : "simracing.lap"} bare /><span>${track?.name}</span></div>`}
    ${design === "strip" && html`<${StripFoot} s=${s} />`}
    ${learning && html`<div class="simracing-learning" role="status">${t("simracing.learning", { n: track.learning })}</div>`}
  </div>`;
}

/* ---------- Radar ---------- */

const CAR = [2, 4.6];
const CLOSE = 9;

function radarEngine(root, w) {
  const range = Math.min(Math.max(Number(w.range) || 30, 10), 100);
  let me = null,
    beside = null;
  const front = (pen, box) => {
    const [cx, cy, size] = [box.w / 2, box.h / 2, Math.min(box.w, box.h) / 2 - 6],
      k = size / range;
    pen.lineWidth = 1.5;
    pen.strokeStyle = box.ink.line;
    for (const part of [0.5, 1]) {
      pen.beginPath();
      pen.arc(cx, cy, size * part, 0, 7);
      pen.stroke();
    }
    const body = (x, y, color, close) => {
      const [bw, bh] = [Math.max(CAR[0] * k, 9), Math.max(CAR[1] * k, 20)];
      pen.fillStyle = color;
      pen.beginPath();
      pen.moveTo(x - bw / 2, y + bh / 2);
      pen.lineTo(x - bw / 2, y - bh * 0.36);
      pen.quadraticCurveTo(x, y - bh * 0.62, x + bw / 2, y - bh * 0.36);
      pen.lineTo(x + bw / 2, y + bh / 2);
      pen.closePath();
      pen.fill();
      if (close) {
        pen.lineWidth = 2;
        pen.strokeStyle = box.ink.text;
        pen.stroke();
      }
      pen.fillStyle = box.ink.ground;
      pen.fillRect(x - bw * 0.34, y - bh * 0.16, bw * 0.68, bh * 0.14);
      pen.fillRect(x - bw * 0.34, y + bh * 0.26, bw * 0.68, bh * 0.09);
    };
    const own = crew.cars.get(me);
    let left = /left|both/.test(beside ?? ""),
      right = /right|both/.test(beside ?? "");
    if (own?.x != null) {
      const a = (-(crew.heading() ?? 0) * Math.PI) / 180,
        [c, n] = [Math.cos(a), Math.sin(a)];
      for (const o of crew.cars.values()) {
        if (o === own || o.x == null) continue;
        const [dx, dy] = [o.x - own.x, o.y - own.y],
          [x, y] = [dx * c - dy * n, dx * n + dy * c],
          away = Math.hypot(x, y);
        if (away > range) continue;
        if (Math.abs(y) < CAR[1] && Math.abs(x) > 1 && Math.abs(x) < 4.5) x < 0 ? (left = true) : (right = true);
        body(cx + x * k, cy + y * k, away < CLOSE ? "#ef3b34" : box.ink["text-2"], away < CLOSE);
      }
    }
    body(cx, cy, box.ink.text);
    pen.fillStyle = "#ef3b34";
    const tall = size * 0.9,
      thick = Math.max(size * 0.09, 6);
    if (left) pen.fillRect(cx - size * 0.62, cy - tall / 2, thick, tall);
    if (right) pen.fillRect(cx + size * 0.62 - thick, cy - tall / 2, thick, tall);
  };
  const view = canvas(root, { front });
  const crew = crowd(view, 30);
  const stop = watch(["simracing_spots", "simracing"], ([spots, s], was) => {
    beside = s?.beside;
    me = spots?.me;
    if (spots !== was[0]) crew.set(spots);
    else view.draw();
  });
  return () => (stop(), crew.stop(), view.stop());
}

function Radar({ w }) {
  const s = usePart();
  return s?.on ? html`<${Around} w=${w} s=${s} />` : html`<${Idle} w=${w} />`;
}

function Around({ w, s }) {
  const root = hooks.useRef(null);
  const cars = usePart("cars");
  const others = cars?.list?.some((c) => !c.me) || s.beside;
  hooks.useEffect(() => (others ? radarEngine(root.current, w) : undefined), [Boolean(others), w.range]);
  if (!others) return html`<${NoCars} w=${w} cars=${cars} />`;
  return html`<div class="simracing-canvas" ref=${root} role="img" aria-label=${t("simracing.radar")}><canvas></canvas></div>`;
}

function NoCars({ w, cars }) {
  const hint = ["ac_app", "acc_port", "acc_password"].includes(cars?.hint) ? t(`simracing.hint_${cars.hint}`) : t("simracing.no_cars_hint");
  const empty = html`<${Empty} icon="target" title=${t("simracing.no_cars")} hint=${hint} />`;
  return cars?.hint ? html`<${Key} class="simracing-idle" label=${t("simracing.set_up")} onPress=${() => openSheet(Setup, { w })}>${empty}<//>` : empty;
}

/* ---------- Relative and standings ---------- */

function useRows(deps) {
  const ref = hooks.useRef(null);
  const [n, setN] = hooks.useState(5);
  hooks.useEffect(() => {
    if (!ref.current) return undefined;
    const seen = new ResizeObserver(() => {
      const el = ref.current;
      if (el) setN(Math.max(Math.floor(el.clientHeight / Math.max(parseFloat(getComputedStyle(el).fontSize) * 1.9, 24)), 1));
    });
    seen.observe(ref.current);
    return () => seen.disconnect();
  }, deps);
  return [ref, n];
}

function around(list, at, n) {
  const from = Math.min(Math.max(at - Math.floor((n - 1) / 2), 0), Math.max(list.length - n, 0));
  return list.slice(from, from + n);
}

function Relative({ w }) {
  const s = usePart();
  return s?.on ? html`<${Rows} w=${w} />` : html`<${Idle} w=${w} />`;
}

const shortOf = (c) => c.short || (c.me ? t("simracing.you") : c.driver?.trim().split(/\s+/).at(-1).slice(0, 3).toUpperCase() || c.number);
const toLeader = (c) => (c.laps_down ? t("simracing.laps_behind", { n: c.laps_down }) : c.to_leader ? `+${clock(c.to_leader, 1)}` : "");

function Rows({ w }) {
  const cars = usePart("cars");
  const me = cars?.list?.find((c) => c.me);
  const list = (cars?.list ?? []).filter((c) => c.me || w.who !== "class" || c.class === me?.class);
  const some = list.some((c) => !c.me);
  const [ref, n] = useRows([some]);
  if (!some) return html`<${NoCars} w=${w} cars=${cars} />`;
  const order = w.design === "order" || !me;
  const many = (cars.classes?.length ?? 0) > 1;
  const best = Math.min(...list.map((c) => c.best || Infinity));
  let rows;
  if (order) {
    const all = list.filter((c) => c.position);
    rows = around(all, Math.max(all.indexOf(me), 0), n);
    if (rows.length > 3 && rows[0] !== all[0]) rows = [all[0], ...rows.slice(1)];
  } else {
    const away = (c) => (c.me ? 0 : (c.gap ?? (c.metres != null ? c.metres / 50 : null)));
    const all = list.filter((c) => away(c) != null).sort((a, b) => away(b) - away(a));
    rows = around(all, all.indexOf(me), n);
  }
  const led = order && rows.some(toLeader);
  const lap = (c) => (c.laps_ahead > 0 ? " is-lap-up" : c.laps_ahead < 0 ? " is-lap-down" : "");
  return html`<ol class=${`simracing-rows${led ? " has-lead" : ""}`} ref=${ref}>
    ${rows.map(
      (c) => html`<li key=${c.id} class=${`${c.me ? "is-me" : ""}${order ? "" : lap(c)}${c.pit ? " is-pit" : ""}`}>
      <span class="simracing-place">${(w.who === "class" ? c.class_position : c.position) ?? ""}</span>
      <span class="simracing-plate" style=${c.color && (many || order) ? { background: c.color, color: inkOn(c.color) } : null}>${c.number ?? ""}</span>
      <span class="simracing-driver"><span>${c.driver || c.short || (c.me ? t("simracing.you") : "")}</span><span class="simracing-short">${shortOf(c)}</span></span>
      ${c.pit && html`<span class="simracing-pit">${t("simracing.pit")}</span>`}
      ${led && html`<span class="simracing-lead">${toLeader(c)}</span>`}
      <span class=${`simracing-far${order && c.last && c.last === best ? " is-best" : ""}`}>${order ? (c.last ? clock(c.last) : NONE) : c.me ? "0.0" : c.gap != null ? signed(c.gap, 1) : `${signed(c.metres, 0)} m`}</span>
    </li>`
    )}
  </ol>`;
}

/* ---------- Tyres ---------- */

const toF = (c) => c * 1.8 + 32;

// Blue when cold, green in the range, red when hot. No range, no judgement.
function tone(v, low, high) {
  if (v == null || low == null || high == null || high <= low) return null;
  const k = (v - low) / (high - low);
  const stops = [
    [-0.45, 212],
    [0.05, 150],
    [0.9, 130],
    [1.15, 45],
    [1.45, 4],
  ];
  if (k <= stops[0][0]) return "hsl(212 75% 55%)";
  for (let i = 1; i < stops.length; i++) {
    const [a, from] = stops[i - 1],
      [b, to] = stops[i];
    if (k <= b) return `hsl(${Math.round(from + ((to - from) * (k - a)) / (b - a))} 65% 47%)`;
  }
  return "hsl(4 78% 52%)";
}

function Wheel({ v, i, cold, hot, low, high, unit }) {
  const left = i % 2 === 0;
  const one = v.temp ?? v.surface;
  const bands = v.inner != null && v.outer != null ? (left ? [v.outer, v.middle ?? one, v.inner] : [v.inner, v.middle ?? one, v.outer]) : [one];
  const paint = (x) => (v.heat != null && cold == null ? tone(v.heat, 0.9, 1.1) : tone(x, cold, hot));
  const state = one == null || cold == null || hot == null ? "" : one < cold ? "cold" : one > hot ? "hot" : "good";
  const off = v.pressure != null && low != null && high != null ? (v.pressure < low ? "low" : v.pressure > high ? "high" : "good") : "";
  const psi = v.pressure != null && `${v.pressure.toFixed(unit === "bar" ? 2 : 1)}`;
  const three = bands.length === 3 && bands.every((x) => x != null) && bands.map((x) => Math.round(x));
  const says = [
    one != null && `${Math.round(one)}°`,
    state && t(`simracing.is_${state}`),
    three && three.join(" "),
    psi && `${psi} ${unit}`,
    (off === "low" || off === "high") && t(`simracing.is_${off}`),
  ]
    .filter(Boolean)
    .join(", ");
  return html`<div class=${`simracing-wheel${left ? "" : " is-right"}`} role="img" aria-label=${`${t(`simracing.wheel_${["fl", "fr", "rl", "rr"][i]}`)}: ${says}`}>
    <div class="simracing-tyre">
      ${bands.map((x, n) => html`<i key=${n} style=${{ background: paint(x) || undefined }}></i>`)}
    </div>
    <div class="simracing-wheel-facts">
      <span class="simracing-temp">${one != null ? `${Math.round(one)}°` : NONE}</span>
      ${three && html`<span class="simracing-bands">${three.map((x, n) => html`<span key=${n}>${x}</span>`)}</span>`}
      ${psi && html`<span class=${`simracing-psi${off ? ` is-${off}` : ""}`}>${off === "low" ? "↓" : off === "high" ? "↑" : ""}${psi} <small>${unit}</small></span>`}
      ${v.brake != null && html`<span class="simracing-brake"><small>${t("simracing.brake")}</small> ${Math.round(v.brake)}°</span>`}
      ${v.wear != null && html`<span class=${v.wear >= 60 ? "simracing-worn" : "simracing-wear"}><small>${t("simracing.wear")}</small> ${Math.round(v.wear)} %</span>`}
    </div>
  </div>`;
}

function Tyres({ w }) {
  const s = usePart();
  const tyres = usePart("tyres");
  if (!s?.on) return html`<${Idle} w=${w} />`;
  if (!tyres?.wheels?.length) return html`<${Empty} icon="car" title=${t("simracing.no_tyres")} />`;
  const kind = tyres.compound;
  const name = COMPOUNDS.includes(kind) ? t(`simracing.tyre_${kind}`) : kind;
  const own = (key) => (w[key] === "" || w[key] == null || !Number.isFinite(Number(w[key])) ? tyres[key] : s.temp === "f" ? toF(Number(w[key])) : Number(w[key]));
  return html`<div class="simracing-tyres" role="group" aria-label=${t("simracing.tyres")}>
    <div class="simracing-head">
      ${name && html`<span class=${`simracing-compound is-${COMPOUNDS.includes(kind) ? kind : "other"}`}>${name}</span>`}
      ${tyres.age != null && html`<span>${t("simracing.tyre_age", { n: tyres.age })}</span>`}
      ${tyres.stop && html`<span>${t("simracing.at_last_stop")}</span>`}
    </div>
    <div class="simracing-wheels">${tyres.wheels.map((v, i) => html`<${Wheel} key=${i} i=${i} v=${v} cold=${own("cold")} hot=${own("hot")} low=${tyres.low} high=${tyres.high} unit=${s.pressure} />`)}</div>
  </div>`;
}

/* ---------- Fuel ---------- */

function Gauge({ name, percent, kind }) {
  return html`<div class=${`simracing-gauge is-${kind}`}>
    <span class="simracing-name">${name}</span><span>${percent} %</span>
    <b aria-hidden="true"><i style=${{ transform: `scaleX(${percent / 100})` }}></i></b>
  </div>`;
}

function Fuel({ w }) {
  const s = usePart();
  const f = usePart("fuel");
  if (!s?.on) return html`<${Idle} w=${w} />`;
  if (f?.level == null && f?.percent == null) return html`<${Empty} icon="drop" title=${t("simracing.no_fuel")} />`;
  const short = f.margin != null && f.margin < 0;
  const low = f.laps != null && f.laps < 2;
  const big = f.laps != null ? f.laps.toFixed(1) : f.level != null ? f.level.toFixed(1) : `${f.percent}`;
  const unit = f.laps != null ? t("simracing.laps_left") : f.level != null ? t("simracing.of_fuel", { unit: f.unit }) : t("simracing.of_fuel", { unit: "%" });
  const facts = [
    f.laps != null && f.level != null && `${f.level.toFixed(1)} ${f.unit}`,
    f.per_lap != null && t("simracing.per_lap", { n: f.per_lap.toFixed(2), unit: f.unit }),
    f.margin != null && html`<b class=${short ? "is-short" : ""}>${t(short ? "simracing.short_by" : "simracing.spare", { n: Math.abs(f.margin).toFixed(1) })}</b>`,
  ].filter(Boolean);
  return html`<div class=${`simracing-fuel${low ? " is-low" : ""}`} role="group" aria-label=${t("simracing.fuel")}>
    <div class="simracing-left"><span class="simracing-big">${big}</span><span>${unit}</span></div>
    ${facts.length > 0 && html`<div class="simracing-facts">${facts.map((x, i) => html`<span key=${i}>${x}</span>`)}</div>`}
    ${f.add > 0 && html`<div class="simracing-add">${t("simracing.add_fuel", { n: f.add.toFixed(1), unit: f.unit })}</div>`}
    <div class="simracing-gauges">
      ${f.percent != null && html`<${Gauge} name=${t("simracing.tank")} percent=${f.percent} kind="tank" />`}
      ${f.battery != null && html`<${Gauge} name=${t("simracing.battery")} percent=${f.battery} kind="battery" />`}
      ${f.energy != null && html`<${Gauge} name=${t("simracing.energy")} percent=${f.energy} kind="battery" />`}
    </div>
  </div>`;
}

/* ---------- Timing, laps and stints ---------- */

function Timing({ w }) {
  const s = usePart();
  return s?.on ? html`<${Times} s=${s} />` : html`<${Idle} w=${w} />`;
}

function Times({ s }) {
  const sectors = usePart("sectors");
  const stage = s.session === "stage";
  const count = Math.max(sectors?.last?.length ?? 0, sectors?.now?.length ?? 0, Math.min(s.sectors ?? 0, 4));
  return html`<div class="simracing-times" role="group" aria-label=${t("simracing.timing")}>
    <div class="simracing-now"><${Slot} path="simracing_live.time" /><${Slot} path=${stage ? "simracing.distance_left" : "simracing_live.delta"} /></div>
    ${
      count > 1 &&
      count < 7 &&
      html`<div class="simracing-sectors">
      ${Array.from({ length: count }, (_, i) => {
        const now = sectors?.now?.[i],
          one = now ?? sectors?.last?.[i];
        return html`<div key=${i} class=${`${one?.mark ? `is-${one.mark}` : ""}${now ? "" : " is-old"}`}>
          <span class="simracing-name">${t("simracing.sector", { n: i + 1 })}</span><b data-fit>${one ? clock(one.time) : NONE}</b>
        </div>`;
      })}
    </div>`
    }
    ${!stage && html`<div class="simracing-under"><${Slot} path="simracing.last" fit /><${Slot} path="simracing.best" fit /><${Slot} path="simracing_sectors.ideal" fit /></div>`}
  </div>`;
}

function Laps({ w }) {
  const s = usePart();
  const laps = usePart("laps");
  if (!s?.on && !laps?.length) return html`<${Idle} w=${w} />`;
  if (!laps?.length) return html`<${Empty} icon="timer" title=${t("simracing.no_lap")} hint=${t("simracing.no_lap_hint")} />`;
  const valid = laps.filter((l) => l[2] !== 0 && !l[3]);
  const best = Math.min(...valid.map((l) => l[1]));
  const says = ([, time, ok, kind]) => (ok === 0 ? t("simracing.not_valid") : kind ? t(`simracing.lap_${kind}`) : time === best ? t("simracing.best") : signed(time - best, 3));
  return html`<ol class="simracing-laps">
    ${[...laps].reverse().map(
      (lap) => html`
      <li key=${lap[0]} class=${lap[1] === best && lap[2] !== 0 ? "is-best" : lap[2] === 0 ? "is-void" : lap[3] ? "is-apart" : ""}>
        <span class="simracing-lap">${lap[0]}</span>
        <span class="simracing-time">${clock(lap[1])}</span>
        <span class="simracing-gap">${says(lap)}</span>
      </li>`
    )}
  </ol>`;
}

function Stint({ w }) {
  const s = usePart();
  const stints = usePart("stints");
  const fuel = usePart("fuel");
  if (!s?.on && !stints?.length) return html`<${Idle} w=${w} />`;
  if (!stints?.length) return html`<${Empty} icon="list" title=${t("simracing.no_stint")} hint=${t("simracing.no_stint_hint")} />`;
  const now = stints.at(-1);
  const facts = [
    [t("simracing.this_stint"), long(now.time)],
    fuel?.laps != null && [t("simracing.v_fuel_laps"), fuel.laps.toFixed(1)],
    s?.driver_time_left != null && [t("simracing.v_driver_time_left"), long(s.driver_time_left)],
    s?.time_left != null && [t("simracing.v_time_left"), long(s.time_left)],
  ].filter(Boolean);
  return html`<div class="simracing-stints">
    <div class="simracing-stint-facts">${facts.slice(0, 3).map(([name, v]) => html`<div key=${name}><span class="simracing-name">${name}</span><b>${v}</b></div>`)}</div>
    <div class="simracing-scroll"><table>
      <thead><tr><th>${t("simracing.stint")}</th><th>${t("simracing.laps")}</th><th>${t("simracing.time")}</th><th>${t("simracing.best")}</th><th>${t("simracing.average")}</th></tr></thead>
      <tbody>${[...stints].reverse().map((x) => html`<tr key=${x.n}><td>${x.n}</td><td>${x.laps}</td><td>${long(x.time)}</td><td>${x.best ? clock(x.best) : NONE}</td><td>${x.average ? clock(x.average) : NONE}</td></tr>`)}</tbody>
    </table></div>
  </div>`;
}

/* ---------- Setup ---------- */

const GAMES = ["ac", "acc_cars", "iracing", "lmu", "raceroom", "ams2", "f1", "motorsport", "horizon", "dr2", "beamng"];
const WINDOWS = ["ac", "acc_cars", "iracing", "lmu", "raceroom", "ams2"];

function Setup() {
  const [info, setInfo] = hooks.useState(null);
  const [rows, setRows] = hooks.useState([]);
  const [failed, setFailed] = hooks.useState({});
  hooks.useEffect(() => {
    fetch("/p/simracing/games")
      .then((r) => (r.ok ? r.json() : null))
      .then(
        (d) => setRows(d?.rows ?? []),
        () => {}
      );
    fetch("/p/simracing/setup")
      .then((r) => (r.ok ? r.json() : null))
      .then(setInfo, () => {});
  }, []);
  const install = async (id) => {
    setFailed({});
    const r = await fetch("/p/simracing/games", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id, do: "install" }) }).catch(() => null);
    if (r?.ok) setRows((await r.json()).rows);
    else if (r) setFailed({ id, text: await r.text() });
  };
  const at = { ip: info?.ip ?? "127.0.0.1", port: info?.port ?? 20777 };
  return html`<div class="sheet-body simracing-setup">
    <h2 class="sheet-title">${t("simracing.setup_title")}</h2>
    <p class="sheet-sub">${t("simracing.setup_intro")}</p>
    <ul>
      ${GAMES.map(
        (g) => html`<li key=${g}>
        <h3>${t(`simracing.game_${g}`)}</h3>
        <p>${info?.windows === false && WINDOWS.includes(g) ? t("simracing.windows_only") : t(`simracing.steps_${g}`, at)}</p>
        ${rows
          .filter((r) => r.game === g)
          .map(
            (r) => html`<div key=${r.id} class="simracing-install">
          <p><b>${r.name}</b> ${r.text}</p>
          ${r.install && html`<${Key} class="simracing-install-key" label=${`${r.install}, ${r.name}`} onPress=${() => install(r.id)}>${r.install}<//>`}
          ${failed.id === r.id && html`<p role="alert">${failed.text}</p>`}
        </div>`
          )}
      </li>`
      )}
    </ul>
  </div>`;
}

registerWidget("simracing.dash", Dash);
registerWidget("simracing.map", TrackMap);
registerWidget("simracing.relative", Relative);
registerWidget("simracing.radar", Radar);
registerWidget("simracing.flag", Flag);
registerWidget("simracing.tyres", Tyres);
registerWidget("simracing.fuel", Fuel);
registerWidget("simracing.sectors", Timing);
registerWidget("simracing.laps", Laps);
registerWidget("simracing.stint", Stint);

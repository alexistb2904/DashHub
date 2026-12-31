const { html, hooks, live: state = window.DashHub.state, editing, now, registerWidget, Icon, Feed, Empty, run, t, locale, TextField, home, registerOpener } = window.DashHub;
const { useState, useEffect, useRef, useMemo } = hooks;

const STATES = {
  on: "homeassistant.s_on",
  off: "homeassistant.s_off",
  open: "homeassistant.s_open",
  closed: "homeassistant.s_closed",
  opening: "homeassistant.s_opening",
  closing: "homeassistant.s_closing",
  locked: "homeassistant.s_locked",
  unlocked: "homeassistant.s_unlocked",
  locking: "homeassistant.s_locking",
  unlocking: "homeassistant.s_unlocking",
  jammed: "homeassistant.s_jammed",
  home: "homeassistant.s_home",
  not_home: "homeassistant.s_away",
  playing: "homeassistant.s_playing",
  paused: "homeassistant.s_paused",
  idle: "homeassistant.s_idle",
  standby: "homeassistant.s_standby",
  buffering: "homeassistant.s_buffering",
  unavailable: "homeassistant.s_unavailable",
  unknown: "homeassistant.s_unknown",
  heat: "homeassistant.s_heat",
  cool: "homeassistant.s_cool",
  heat_cool: "homeassistant.s_heat_cool",
  auto: "homeassistant.s_auto",
  dry: "homeassistant.s_dry",
  fan_only: "homeassistant.s_fan_only",
  cleaning: "homeassistant.s_cleaning",
  docked: "homeassistant.s_docked",
  returning: "homeassistant.s_returning",
  error: "homeassistant.s_error",
  armed_home: "homeassistant.s_armed_home",
  armed_away: "homeassistant.s_armed_away",
  armed_night: "homeassistant.s_armed_night",
  armed_vacation: "homeassistant.s_armed_vacation",
  disarmed: "homeassistant.s_disarmed",
  triggered: "homeassistant.s_triggered",
  pending: "homeassistant.s_pending",
  arming: "homeassistant.s_arming",
  active: "homeassistant.s_running",
  mowing: "homeassistant.s_mowing",
  above_horizon: "homeassistant.s_day",
  below_horizon: "homeassistant.s_night",
  "clear-night": "homeassistant.s_clear_sky",
  cloudy: "homeassistant.s_cloudy",
  exceptional: "homeassistant.s_severe",
  fog: "homeassistant.s_fog",
  hail: "homeassistant.s_hail",
  lightning: "homeassistant.s_storm",
  "lightning-rainy": "homeassistant.s_storm",
  partlycloudy: "homeassistant.s_partly_cloudy",
  pouring: "homeassistant.s_pouring",
  rainy: "homeassistant.s_rain",
  snowy: "homeassistant.s_snow",
  "snowy-rainy": "homeassistant.s_sleet",
  sunny: "homeassistant.s_sunny",
  windy: "homeassistant.s_windy",
  "windy-variant": "homeassistant.s_windy",
};
const OPENS = ["homeassistant.s_open", "homeassistant.s_closed"];
const SENSES = ["homeassistant.s_detected", "homeassistant.s_clear"];
const BINARY = {
  door: OPENS,
  window: OPENS,
  opening: OPENS,
  garage_door: OPENS,
  motion: SENSES,
  occupancy: SENSES,
  presence: SENSES,
  smoke: SENSES,
  gas: SENSES,
  carbon_monoxide: SENSES,
  moisture: SENSES,
  sound: SENSES,
  vibration: SENSES,
  problem: SENSES,
  safety: SENSES,
  tamper: SENSES,
  lock: ["homeassistant.s_unlocked", "homeassistant.s_locked"],
  connectivity: ["homeassistant.s_connected", "homeassistant.s_disconnected"],
};
const TOGGLES = ["light", "switch", "fan", "input_boolean", "siren", "humidifier"];
const SWITCHED = [...TOGGLES, "automation", "media_player", "water_heater", "remote"];
const RUNS = ["script", "scene", "button", "input_button"];
const PASSIVE = [
  "sensor",
  "binary_sensor",
  "person",
  "device_tracker",
  "zone",
  "sun",
  "weather",
  "todo",
  "event",
  "input_text",
  "text",
  "input_datetime",
  "calendar",
  "date",
  "time",
  "datetime",
];
const KINDS = {
  light: "light",
  switch: "switch",
  input_boolean: "switch",
  siren: "switch",
  fan: "fan",
  cover: "cover",
  valve: "cover",
  lock: "lock",
  climate: "climate",
  water_heater: "climate",
  humidifier: "climate",
  media_player: "media",
  remote: "media",
  vacuum: "vacuum",
  lawn_mower: "vacuum",
  scene: "scene",
  script: "scene",
  sensor: "sensor",
  binary_sensor: "sensor",
  alarm_control_panel: "alarm",
};
const ALERTS = {
  moisture: "leak",
  smoke: "smoke",
  gas: "smoke",
  carbon_monoxide: "smoke",
  door: "open",
  window: "open",
  opening: "open",
  garage_door: "open",
  motion: "motion",
  occupancy: "motion",
  presence: "motion",
};
const ARMS = {
  arm_home: ["home", "homeassistant.arm_home"],
  arm_away: ["shield", "homeassistant.arm_away"],
  arm_night: ["moon", "homeassistant.arm_night"],
  arm_vacation: ["plane", "homeassistant.arm_vacation"],
};
const PICKS = ["effect", "mode", "preset", "source", "option", "fan", "swing", "speed", "sound"];

const link = () => state.value.homeassistant ?? {};
const merged = new Map();
// The live part and the part with the names travel apart: put back together once, and again only when one of them changed.
function record(id) {
  const s = state.value;
  const live = s.homeassistant_entities?.[0]?.[id] ?? s.homeassistant_fresh?.[id] ?? s.homeassistant_values?.[id];
  if (live === undefined) return undefined;
  const info = s.homeassistant_info?.[id];
  const was = merged.get(id);
  if (was && was.live === live && was.info === info) return was.full;
  const full = typeof live === "object" ? { ...info, ...live } : { ...info, state: live, on: live === "on" };
  if (merged.size > 4000) merged.clear();
  merged.set(id, { live, info, full });
  return full;
}
const domainOf = (id) => String(id ?? "").split(".")[0];
const fmt = (n) => Number(n).toLocaleString(locale(), { maximumFractionDigits: 2 });
const pct = (ratio) => t("homeassistant.n_percent", { n: Math.round((ratio ?? 0) * 100) });
const degrees = (n) => (n === undefined || n === null ? "…" : t("homeassistant.n_degrees", { n: fmt(n) }));
const label = (value) => (STATES[value] ? t(STATES[value]) : String(value));
const words = (value) => (STATES[value] ? t(STATES[value]) : /^[a-z0-9_]+$/.test(value) ? String(value).replace(/_/g, " ") : String(value));
const act = (w, name, params) => run(w, `homeassistant.${name}`, params);
const span = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

function when(text) {
  const at = new Date(String(text).replace(" ", "T"));
  if (isNaN(at)) return String(text);
  const time = String(text).length > 10 && at.toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" });
  if (at.toDateString() === new Date().toDateString()) return time || t("homeassistant.today");
  return [at.toLocaleDateString(locale(), { day: "numeric", month: "short" }), time].filter(Boolean).join(" ");
}

function describe(id, e) {
  const domain = domainOf(id);
  const s = e.state;
  if (s === "unavailable" || s === "unknown") return t(STATES[s]);
  if (domain === "binary_sensor" && BINARY[e.cls]) return t(BINARY[e.cls][s === "on" ? 0 : 1]);
  if (typeof s === "number") return e.unit ? `${fmt(s)} ${e.unit}` : fmt(s);
  if (e.cls === "timestamp" && !isNaN(Date.parse(s))) return new Date(s).toLocaleString(locale(), { dateStyle: "short", timeStyle: "short" });
  if (RUNS.includes(domain)) return "";
  if (domain === "light" && e.on && e.level) return pct(e.level);
  if (domain === "weather") return e.current === undefined ? label(s) : `${degrees(e.current)}, ${label(s)}`;
  if (domain === "calendar") return !e.title ? t("homeassistant.no_event") : e.on || !e.starts ? e.title : `${e.title}, ${when(e.starts)}`;
  if (["event", "image", "input_datetime", "date", "datetime"].includes(domain)) return when(s);
  if (domain === "climate" || domain === "water_heater") return e.target === undefined ? words(s) : `${words(s)}, ${degrees(e.target)}`;
  if (domain === "cover" && e.on && e.level !== undefined) return pct(e.level);
  if (domain === "media_player" && e.title) return e.artist ? `${e.title}, ${e.artist}` : e.title;
  if (domain === "timer" && s === "active" && e.ends) return span(Math.max(0, e.ends - now()));
  if (domain === "timer" && s === "paused" && e.left) return `${t(STATES.paused)}, ${e.left}`;
  if (domain === "update" && e.busy) return e.busy === true ? t("homeassistant.installing") : t("homeassistant.installing_n", { n: pct(e.busy / 100) });
  if (domain === "update") return t(e.on ? "homeassistant.update_ready" : "homeassistant.up_to_date");
  return label(s);
}

function alertOf(domain, e) {
  if (e.state === "unavailable") return KINDS[domain] === "sensor" ? undefined : "offline";
  if (e.cls === "battery") return (domain === "binary_sensor" ? e.on : typeof e.state === "number" && e.state <= 15) ? "battery" : undefined;
  if (domain === "binary_sensor" && e.on) return ALERTS[e.cls];
  if (domain === "lock" && (e.state === "unlocked" || e.state === "open")) return "unlocked";
}

const PICKED = {
  effect: "homeassistant.effect",
  mode: "homeassistant.mode",
  preset: "homeassistant.preset",
  source: "homeassistant.source",
  option: "homeassistant.option",
  fan: "homeassistant.fan_mode",
  swing: "homeassistant.swing",
  speed: "homeassistant.suction",
  sound: "homeassistant.sound_mode",
};

function choice(intent, options, current, named) {
  if (!options?.length) return null;
  return { intent, title: t(PICKED[intent]), current, options: options.map((o) => ({ value: o, label: named ? words(o) : String(o) })) };
}

const cmd = (intent, icon, key, on) => [intent, icon, t(key), on];

function build(id, e) {
  const domain = domainOf(id);
  const s = e.state;
  const ratio = (name) => (e.level === undefined || e.fixed ? undefined : { value: Math.round(e.level * 100), name });
  const th = {
    name: e.name,
    icon: e.icon,
    kind: KINDS[domain] ?? "other",
    text: describe(id, e),
    on: e.on,
    online: s !== "unavailable",
    room: e.area,
    tap: PASSIVE.includes(domain)
      ? "none"
      : TOGGLES.includes(domain)
        ? "toggle"
        : RUNS.includes(domain)
          ? "run"
          : domain === "media_player" && s !== "off"
            ? "play_pause"
            : "sheet",
    power: SWITCHED.includes(domain),
    alert: alertOf(domain, e),
  };
  switch (domain) {
    case "light":
      if (e.dim) th.level = ratio("brightness");
      if (e.white) th.white = { value: e.kelvin ?? e.min_k ?? 2700, min: e.min_k ?? 2000, max: e.max_k ?? 6500 };
      th.colors = e.color;
      th.choices = [choice("effect", e.effects, e.effect)];
      break;
    case "fan":
      th.level = ratio("speed");
      if (e.turning !== undefined) th.commands = [cmd("oscillate", "refresh", "homeassistant.oscillation", e.turning)];
      th.choices = [choice("preset", e.presets, e.preset)];
      break;
    case "cover":
    case "valve":
      th.level = ratio("position");
      th.stop = e.stop;
      th.commands = [
        cmd("open", "chevron-up", "homeassistant.open"),
        e.stop !== false && cmd("stop", "stop", "homeassistant.stop"),
        cmd("close", "chevron-down", "homeassistant.close"),
        e.tilt && cmd("tilt_open", "arrow-up", "homeassistant.tilt_open"),
        e.tilt && cmd("tilt_close", "arrow-down", "homeassistant.tilt_close"),
      ];
      break;
    case "humidifier":
      th.level = ratio("humidity");
      th.choices = [choice("mode", e.modes, e.mode, true)];
      break;
    case "climate":
    case "water_heater":
      th.climate = { current: e.current, target: e.target, low: e.low, high: e.high, step: e.step, mode: words(s), doing: e.doing };
      th.choices = [choice("mode", e.modes, s, true), choice("preset", e.presets, e.preset, true), choice("fan", e.fans, e.fan, true), choice("swing", e.swings, e.swing, true)];
      break;
    case "media_player":
      th.media = { playing: s === "playing", muted: e.muted, skip: e.skip, mute: e.mute, steps: e.steps ?? true, tv: e.cls === "tv" };
      th.level = ratio("volume");
      th.choices = [choice("source", e.sources, e.source), choice("sound", e.sounds, e.sound)];
      break;
    case "lock":
      th.commands = [cmd("lock", "lock", "homeassistant.lock", s === "locked"), cmd("unlock", "lock-open", "homeassistant.unlock", s === "unlocked")];
      break;
    case "alarm_control_panel":
      th.alarm = { level: s === "triggered" ? "triggered" : String(s).startsWith("armed") ? "armed" : "disarmed" };
      th.commands = [
        ...(e.arms ?? ["arm_home", "arm_away", "arm_night"]).map((m) => cmd(m, ARMS[m][0], ARMS[m][1], s === `armed_${m.slice(4)}`)),
        cmd("disarm", "lock-open", "homeassistant.disarm", s === "disarmed"),
      ];
      break;
    case "lawn_mower":
      th.commands = [
        cmd("start", "play", "homeassistant.start", s === "mowing"),
        cmd("pause", "pause", "homeassistant.pause", s === "paused"),
        cmd("dock", "home", "homeassistant.back_to_the_dock", s === "docked"),
      ];
      break;
    case "vacuum":
      th.commands = [
        cmd("start", "play", "homeassistant.start", s === "cleaning"),
        cmd("pause", "pause", "homeassistant.pause", s === "paused"),
        cmd("dock", "home", "homeassistant.back_to_the_dock", s === "docked"),
        cmd("locate", "map-pin", "homeassistant.locate"),
      ];
      th.choices = [choice("speed", e.speeds, e.speed, true)];
      if (e.battery !== undefined) th.facts = [["battery", pct(e.battery / 100)]];
      break;
    case "counter":
      th.commands = [cmd("decrement", "minus", "homeassistant.remove_one"), cmd("increment", "plus", "homeassistant.add_one"), cmd("reset", "refresh", "homeassistant.reset")];
      break;
    case "timer":
      th.ticking = Boolean(s === "active" && e.ends);
      th.commands = [cmd("start", "play", "homeassistant.start"), cmd("pause", "pause", "homeassistant.pause"), cmd("cancel", "x", "homeassistant.cancel")];
      break;
    case "automation":
      th.commands = [cmd("trigger", "play", "homeassistant.run_now")];
      break;
    case "update":
      if (e.on) th.commands = [cmd("install", "download", "homeassistant.install")];
      break;
    case "input_select":
    case "select":
      th.choices = [choice("option", e.options, s)];
      break;
    case "input_number":
    case "number":
      th.level = { value: s, min: e.min, max: e.max, step: e.step, name: "value", show: (v) => (e.unit ? `${fmt(v)} ${e.unit}` : fmt(v)) };
      break;
    case "sensor":
      if (e.cls === "power" && typeof s === "number") th.watts = e.unit === "kW" ? s * 1000 : s;
      break;
  }
  th.commands = th.commands?.filter(Boolean);
  th.choices = th.choices?.filter(Boolean);
  return th;
}

const built = new WeakMap();
function thing(id) {
  const e = record(id);
  if (!e) return undefined;
  if (domainOf(id) === "timer") return build(id, e);
  if (!built.has(e)) built.set(e, build(id, e));
  return built.get(e);
}

const asked = new Set();
function watch(id) {
  if (asked.has(id)) return;
  asked.add(id);
  fetch(`/p/homeassistant/watch?entity=${encodeURIComponent(id)}`).catch(() => asked.delete(id));
}

let memo = [[], {}];
function rooms() {
  const s = state.value;
  const raw = s.homeassistant_rooms;
  const from = [raw, s.homeassistant_entities, s.homeassistant_info, s.homeassistant_values, s.homeassistant_fresh];
  if (memo[0].length && from.every((part, i) => part === memo[0][i])) return memo[1];
  const out = {};
  for (const [area, r] of Object.entries(raw ?? {})) {
    const lights = (r.lights ?? []).filter((id) => record(id));
    const lit = lights.filter((id) => record(id).on);
    const levels = lit.map((id) => record(id).level).filter((n) => typeof n === "number");
    const things = (r.things ?? r.devices ?? []).filter((id) => record(id));
    const temp = record(r.temp)?.state;
    const humidity = record(r.humidity)?.state;
    out[area] = {
      name: r.name,
      things,
      lights,
      lit: lit.length,
      sensors: r.sensors ?? [],
      alerts: r.alerts ?? [],
      level: levels.length ? Math.round((levels.reduce((a, b) => a + b, 0) / levels.length) * 100) : lit.length ? 100 : 0,
      dim: lights.some((id) => record(id).dim) ? undefined : false,
      temp:
        typeof temp === "number"
          ? temp
          : things
              .filter((id) => domainOf(id) === "climate")
              .map((id) => record(id).current)
              .find((n) => n !== undefined),
      humidity: typeof humidity === "number" ? humidity : undefined,
    };
  }
  memo = [from, out];
  return out;
}

function send(w, id, intent, value) {
  const e = record(id) ?? {};
  const domain = domainOf(id);
  if (intent === "toggle" && domain === "media_player") return act(w, "entity", { entity: id, mode: e.state === "off" ? "on" : "off" });
  if (intent === "toggle" || intent === "on" || intent === "off") return act(w, "entity", { entity: id, mode: intent });
  if (intent === "run") return act(w, "entity", { entity: id, mode: "on" });
  if (intent === "level" && (domain === "input_number" || domain === "number")) {
    return act(w, "set_level", { entity: id, percent: e.max > e.min ? ((value - e.min) / (e.max - e.min)) * 100 : 0 });
  }
  if (intent === "level") return act(w, "set_level", { entity: id, percent: value });
  if (intent === "kelvin") return act(w, "color", { light: id, kind: "white", kelvin: value });
  if (intent === "color") return act(w, "color", { light: id, kind: "color", color: value });
  if (intent === "temp_step") return act(w, "temperature", { entity: id, kind: "step", value });
  if (PICKS.includes(intent)) return act(w, "option", { entity: id, option: `${intent}:${value}` });
  if (intent === "oscillate") return act(w, "oscillate", { entity: id, on: !e.turning });
  const name = { channel_up: "next", channel_down: "previous" }[intent] ?? intent;
  return act(w, "command", { entity: id, command: name });
}

function roomSend(w, area, intent, value) {
  if (intent === "toggle") return act(w, "area", { area, what: "lights", mode: "toggle" });
  if (intent === "level" && !value) return act(w, "area", { area, what: "lights", mode: "off" });
  if (intent === "level") return act(w, "area_lights", { area, percent: value });
  if (intent === "color") return act(w, "area_lights", { area, color: value });
}

const provider = {
  ready: () => Boolean(link().connected),
  offline: () => ({ icon: "home", title: t("homeassistant.not_connected"), hint: t("homeassistant.check_the_extension") }),
  thing,
  watch,
  rooms,
  key: (w) => w.entity,
  keys: (w) => (w.devices ?? w.entities ?? []).map((d) => d.value ?? d),
  roomKey: (w) => w.area,
  meters: () => state.value.homeassistant_meters ?? [],
  noRooms: () => t("homeassistant.no_areas_hint"),
  extra: (w, id) => {
    const domain = domainOf(id);
    if (domain === "camera") return html`<${Live} id=${id} />`;
    if (domain === "image") return html`<${Picture} id=${id} every=${30} />`;
    return domain === "sensor" && typeof record(id)?.state === "number" && html`<${Chart} id=${id} hours="24" />`;
  },
  do: send,
  roomDo: roomSend,
};

home.register(provider, {
  tile: "homeassistant.entity",
  room: "homeassistant.room",
  home: "homeassistant.home",
  thermostat: "homeassistant.thermostat",
  lights: "homeassistant.lights",
  covers: "homeassistant.covers",
  sensors: "homeassistant.sensors",
  scenes: "homeassistant.scenes",
  remote: "homeassistant.remote",
  alarm: "homeassistant.alarm",
  energy: "homeassistant.energy",
});

function Missing({ picked, icon, pick }) {
  if (!link().connected) return html`<span class="hm-off" title=${provider.offline().hint}><${Icon} name="wifi-off" size=${16} />${provider.offline().title}</span>`;
  if (!picked) return html`<${Empty} icon=${icon} title=${pick} hint=${t("homeassistant.in_the_editor")} />`;
  return html`<${Empty} icon=${icon} title=${t("homeassistant.not_found")} hint=${picked} />`;
}

function useEntity(id) {
  const e = record(id);
  const connected = link().connected;
  useEffect(() => {
    if (id && connected && !e) watch(id);
  }, [id, connected, e === undefined]);
  return e;
}

const inView = (el) => {
  if (!el || document.hidden || el.closest("[inert], [aria-hidden=true]")) return false;
  const r = el.getBoundingClientRect();
  return r.width > 0 && r.right > 0 && r.bottom > 0 && r.left < innerWidth && r.top < innerHeight;
};

function Picture({ id, every }) {
  const box = useRef(null);
  const [shot, setShot] = useState(0);
  const [broken, setBroken] = useState(false);
  const off = editing.value;
  useEffect(() => {
    if (off || !id) return;
    let last = 0;
    const look = () => {
      if (Date.now() - last < every * 1000 || !inView(box.current)) return;
      last = Date.now();
      setBroken(false);
      setShot(`${last}&w=${Math.ceil((box.current.clientWidth * Math.min(devicePixelRatio, 2)) / 160) * 160}`);
    };
    look();
    const timer = setInterval(look, 1000);
    return () => clearInterval(timer);
  }, [id, every, off]);
  return html`
    <div class="ha-cam" ref=${box}>
      ${
        shot && !broken
          ? html`<img alt="" src=${`/p/homeassistant/camera?entity=${encodeURIComponent(id)}&t=${shot}`} onError=${() => setBroken(true)} />`
          : html`<span class="ha-cam-wait"><${Icon} name=${broken ? "eye-off" : "video"} size=${28} /></span>`
      }
    </div>`;
}

function Live({ id }) {
  const img = useRef(null);
  const [still, setStill] = useState(false);
  const [seen, setSeen] = useState(true);
  const pictures = still || editing.value || !link().connected || record(id)?.state === "unavailable";
  useEffect(() => {
    const el = img.current;
    if (!el) return undefined;
    // A closed sheet stays in the page.
    const watch = new IntersectionObserver((entries) => setSeen(entries.at(-1).isIntersecting));
    watch.observe(el.parentElement);
    // A browser keeps reading the stream of a picture that left the page until its address changes.
    return () => {
      watch.disconnect();
      el.src = "data:,";
    };
  }, [pictures]);
  if (pictures) return html`<${Picture} id=${id} every=${2} />`;
  return html`<div class="ha-cam"><img ref=${img} alt="" src=${seen ? `/p/homeassistant/live?entity=${encodeURIComponent(id)}` : "data:,"} onError=${() => seen && setStill(true)} /></div>`;
}

const HOURS = { 3: "homeassistant.last_3_hours", 12: "homeassistant.last_12_hours", 24: "homeassistant.last_24_hours", 168: "homeassistant.last_7_days" };

function Chart({ id, hours }) {
  const box = useRef(null);
  const [points, setPoints] = useState(null);
  const now = record(id)?.state;
  useEffect(() => {
    let gone = false;
    let last = 0;
    const load = () => {
      if (Date.now() - last < 290000 || !inView(box.current)) return;
      last = Date.now();
      fetch(`/p/homeassistant/history?entity=${encodeURIComponent(id)}&hours=${hours}`)
        .then((r) => (r.ok ? r.json() : { points: [] }))
        .then(
          (d) => !gone && setPoints(d.points ?? []),
          () => (last = 0)
        );
    };
    const seen = new IntersectionObserver(load);
    seen.observe(box.current);
    const timer = setInterval(load, 300000);
    return () => {
      gone = true;
      seen.disconnect();
      clearInterval(timer);
    };
  }, [id, hours]);
  const drawn = useMemo(() => {
    if (!points?.length) return null;
    const all = typeof now === "number" ? [...points, [Math.max(Date.now() / 1000, points.at(-1)[0] + 1), now]] : points;
    if (all.length < 2) return null;
    const values = all.map((p) => p[1]);
    const low = Math.min(...values);
    const high = Math.max(...values);
    const from = all[0][0];
    const wide = all.at(-1)[0] - from || 1;
    const line = all.map(([at, v]) => `${(((at - from) / wide) * 100).toFixed(2)},${high > low ? (38 - ((v - low) / (high - low)) * 36).toFixed(2) : 20}`).join(" ");
    return { low, high, line };
  }, [points, now]);
  return html`
    <div class="ha-chart" ref=${box}>
      ${
        drawn
          ? html`
        <svg viewBox="0 0 100 40" preserveAspectRatio="none" aria-hidden="true">
          <polygon points=${`0,40 ${drawn.line} 100,40`} /><polyline points=${drawn.line} />
        </svg>
        <span class="ha-chart-foot"><span>${t(HOURS[hours] ?? HOURS[24])}</span>
          <span class="ha-chart-range"><${Icon} name="arrow-down" size=${13} />${fmt(drawn.low)}<${Icon} name="arrow-up" size=${13} />${fmt(drawn.high)}</span></span>`
          : html`<span class="ha-chart-none">${points && t("homeassistant.no_history")}</span>`
      }
    </div>`;
}

function Graph({ w }) {
  const id = w.entity;
  const e = useEntity(id);
  if (!e) return html`<${Missing} picked=${id} icon="chart" pick=${t("homeassistant.pick_a_sensor_first")} />`;
  const text = describe(id, e);
  return html`
    <div class="ha-graph${alertOf(domainOf(id), e) ? " alert" : ""}">
      <span class="ha-graph-head"><${Icon} name=${e.icon} size=${18} /><span class="ha-graph-name">${w.name || e.name}</span></span>
      <span class="ha-graph-now" data-fit style=${{ "--n": Math.max(4, text.length) }}>${text}</span>
      <${Chart} id=${id} hours=${String(w.hours ?? "24")} />
    </div>`;
}

function Camera({ w }) {
  const id = w.entity;
  const e = useEntity(id);
  if (!e) return html`<${Missing} picked=${id} icon="video" pick=${t("homeassistant.pick_a_camera_first")} />`;
  return html`
    <button class="ha-camera" aria-label=${t("homeassistant.larger_view_of", { name: e.name })} onClick=${() => home.open(provider, w, id)}>
      <${Picture} id=${id} every=${Math.max(2, Number(w.every) || 5)} />
      <span class="ha-camera-name">${e.name}</span>
    </button>`;
}

const late = (due) => new Date(due.length > 10 ? due : `${due}T23:59:59`) < new Date();

function Todo({ w }) {
  const id = w.entity;
  const e = useEntity(id);
  const [text, setText] = useState("");
  if (!e) return html`<${Missing} picked=${id} icon="list" pick=${t("homeassistant.pick_a_list_first")} />`;
  const items = (state.value.homeassistant_todo?.[id] ?? []).filter((i) => w.done || !i.done);
  const add = (ev) => {
    ev.preventDefault();
    if (!text.trim() || editing.value) return;
    act(w, "todo_add", { entity: id, item: text.trim() });
    setText("");
  };
  return html`
    <div class="ha-todo">
      <span class="value-head"><${Icon} name="list" size=${18} /><span>${w.name || e.name}</span></span>
      <ul class="ha-todo-list" data-noswipe>
        ${items.map(
          (i) => html`
          <li key=${i.uid}>
            <button class="ha-todo-item${i.done ? " done" : ""}" role="checkbox" aria-checked=${i.done}
              onClick=${() => !editing.value && act(w, "todo_check", { entity: id, uid: i.uid, done: !i.done })}>
              <span class="ha-tick">${i.done && html`<${Icon} name="check" size=${16} />`}</span><span class="ha-todo-text">${i.summary}</span>
              ${i.due && !i.done && html`<span class="ha-due${late(i.due) ? " late" : ""}">${when(i.due)}</span>`}
            </button>
          </li>`
        )}
        ${!items.length && html`<li class="ha-todo-none">${t("homeassistant.nothing_left")}</li>`}
      </ul>
      ${
        w.add !== false &&
        html`
        <form class="ha-todo-add" onSubmit=${add}>
          <${TextField} value=${text} placeholder=${t("homeassistant.add_an_item")} label=${t("homeassistant.add_an_item")}
            disabled=${editing.value} onInput=${setText} />
          <button class="ha-round" aria-label=${t("homeassistant.add_an_item")}><${Icon} name="plus" size=${22} /></button>
        </form>`
      }
    </div>`;
}

function Activity() {
  return html`<${Feed} items=${state.value.homeassistant_feed}
    empty=${{ icon: "bell", title: t("homeassistant.nothing_yet"), hint: t("homeassistant.banners_show_up_here") }} />`;
}

registerWidget("homeassistant.camera", Camera);
registerWidget("homeassistant.todo", Todo);
registerWidget("homeassistant.graph", Graph);
registerWidget("homeassistant.activity", Activity);

registerOpener("homeassistant", ({ camera }) => home.open(provider, { id: "" }, camera));

window.DashHub.player.register("homeassistant.player", {
  read: (w) => {
    const m = state.value.homeassistant_media?.[w.entity];
    return m && { ...m, has: !!m.title, app: "homeassistant" };
  },
  path: (w) => ["homeassistant_media", w.entity],
  volume: (m, w) => ({ control: "homeassistant.level", level: state.value.homeassistant_entities?.[0]?.[w.entity]?.level }),
  art: (m, w) => (m.art ? `/p/homeassistant/art?entity=${encodeURIComponent(w.entity)}&t=${encodeURIComponent(m.title)}` : ""),
  actions: { toggle: "homeassistant.command", next: "homeassistant.command", prev: "homeassistant.command", seek: "homeassistant.seek" },
  params: (w, name) => ({ entity: w.entity, command: { toggle: "play_pause", next: "next", prev: "previous" }[name] }),
  lyrics: (m) => `/p/media/lyrics?${new URLSearchParams({ title: m.title, artist: m.artist, dur: m.dur })}`,
  hint: () => t("homeassistant.play_something_on_this_speaker"),
});

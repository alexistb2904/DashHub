const { html, hooks, state, editing, now, registerWidget, Icon, Empty, run, t, locale, home } = window.DashHub;
const { useState, useEffect, useMemo } = hooks;

const connected = () => Boolean(state.value.mqtt?.connected);
const record = (id) => state.value.mqtt_entities?.[0]?.[id];
const card = (key) => state.value.mqtt_cards?.[0]?.[key];
const fmt = (n) => Number(n).toLocaleString(locale(), { maximumFractionDigits: 2 });
const offline = () => ({ icon: "broadcast", title: t("mqtt.not_connected"), hint: t("mqtt.check_the_extension") });

const OPENS = ["mqtt.is_open", "mqtt.is_closed"];
const SENSES = ["mqtt.detected", "mqtt.clear"];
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
  vibration: SENSES,
  problem: SENSES,
  tamper: SENSES,
};

function plain(value, unit) {
  if (value === undefined || value === null) return "…";
  const word = String(value).toLowerCase();
  if (value === true || word === "on") return t("mqtt.on");
  if (value === false || word === "off") return t("mqtt.off");
  return `${typeof value === "number" ? fmt(value) : value}${unit ? ` ${unit}` : ""}`;
}

function describe(r, unit = r.unit) {
  if (!r.online) return t("mqtt.unavailable");
  if (r.kind === "button") return "";
  if (r.kind === "binary_sensor") return r.on === undefined ? "…" : t((BINARY[r.cls] ?? ["mqtt.on", "mqtt.off"])[r.on ? 0 : 1]);
  if (r.kind === "switch") return r.on === undefined ? "…" : plain(r.on);
  if (r.kind === "light") return r.on === undefined ? "…" : r.on && r.level ? `${Math.round(r.level * 100)} %` : plain(r.on);
  if (r.kind === "cover") return r.level !== undefined ? `${Math.round(r.level * 100)} %` : r.on === undefined ? "…" : t(OPENS[r.on ? 0 : 1]);
  return plain(r.state, unit);
}

function thing(id) {
  const r = record(id);
  if (!r) return undefined;
  const th = {
    name: r.name,
    icon: r.icon,
    text: describe(r),
    on: r.on,
    online: r.online,
    assumed: r.assumed,
    kind: ["light", "switch", "cover", "sensor"].includes(r.kind) ? r.kind : r.kind === "binary_sensor" ? "sensor" : "other",
    power: r.kind === "switch" || r.kind === "light",
    tap: { switch: "toggle", light: "toggle", button: "run", number: "sheet", select: "sheet", cover: "sheet" }[r.kind] ?? "none",
  };
  if (r.kind === "button") th.commands = [["run", "bolt", t("mqtt.press")]];
  if (r.kind === "light" && r.dim) th.level = { value: Math.round((r.level ?? 0) * 100), name: "brightness" };
  if (r.kind === "cover") {
    if (r.move) th.level = { value: Math.round((r.level ?? 0) * 100), name: "position" };
    th.commands = [["open", "chevron-up", t("mqtt.open")], r.stop && ["stop", "stop", t("mqtt.stop")], ["close", "chevron-down", t("mqtt.close")]].filter(Boolean);
  }
  if (r.kind === "number") {
    th.level = { value: r.state ?? r.min, min: r.min, max: r.max, step: r.step, name: "value", show: (v) => plain(v, r.unit) };
  }
  if (r.kind === "select") th.choices = [{ intent: "option", title: r.name, current: r.state, options: r.options.map((o) => ({ value: o })) }];
  return th;
}

function send(w, id, intent, value) {
  const r = record(id);
  if (!r) return;
  if (["toggle", "on", "off"].includes(intent)) return run(w, "mqtt.device", { device: id, mode: intent });
  if (intent === "run") return run(w, "mqtt.device", { device: id, mode: "on" });
  if (intent === "option") return run(w, "mqtt.option", { device: id, option: value });
  if (intent === "level") {
    const percent = r.kind === "number" ? ((value - r.min) / (r.max - r.min)) * 100 : value;
    return run(w, "mqtt.set_level", { device: id, percent });
  }
  return run(w, "mqtt.command", { device: id, command: intent });
}

const provider = { ready: connected, offline, thing, rooms: () => ({}), key: (w) => w.device, keys: () => [], do: send };
home.register(provider, { tile: "mqtt.device" });

function Spark({ points }) {
  if (!(points?.length > 1)) return null;
  const low = Math.min(...points);
  const span = Math.max(...points) - low;
  const at = (v, i) => `${(i / (points.length - 1)) * 100},${span ? 22 - ((v - low) / span) * 20 : 12}`;
  return html`<svg class="mqtt-spark" viewBox="0 0 100 24" preserveAspectRatio="none" aria-hidden="true">
    <polyline points=${points.map(at).join(" ")} />
  </svg>`;
}

function Ago({ at }) {
  const [, tick] = useState(0);
  useEffect(() => {
    const timer = setInterval(() => tick((n) => n + 1), 10000);
    return () => clearInterval(timer);
  }, []);
  const gap = Math.min(0, Math.round(at - (now() || Date.now() / 1000)));
  const [size, unit] = gap > -60 ? [1, "second"] : gap > -3600 ? [60, "minute"] : gap > -86400 ? [3600, "hour"] : [86400, "day"];
  return html`<span class="mqtt-ago">${new Intl.RelativeTimeFormat(locale(), { numeric: "auto", style: "short" }).format(Math.round(gap / size), unit)}</span>`;
}

function Value({ w }) {
  const source = String(w.source ?? "").trim();
  if (!source) return html`<${Empty} icon="chart" title=${t("mqtt.pick_a_source")} hint=${t("mqtt.in_the_editor")} />`;
  const device = source.startsWith("device:") ? record(source.slice(7)) : undefined;
  const key = source.startsWith("value:") || source.startsWith("device:") ? source : `${source}|${String(w.path ?? "").trim()}`;
  const c = card(key);
  if (!connected() && !c?.at) return html`<${Empty} ...${offline()} />`;
  if (source.startsWith("device:") && !device) return html`<${Empty} icon="chart" title=${t("mqtt.not_found")} hint=${source.slice(7)} />`;
  const unit = w.unit || device?.unit || c?.unit;
  const text = device ? describe(device, unit) : plain(c?.value, unit);
  const name = w.name || device?.name || c?.name || source;
  return html`
    <div class=${`mqtt-value${connected() ? "" : " is-stale"}`} role="group" aria-label=${`${name}, ${text}`}>
      <span class="mqtt-name">${name}</span>
      <span class="mqtt-number" data-fit style=${{ "--n": Math.max(3, text.length) }}>${text}</span>
      ${w.graph !== false && html`<${Spark} points=${c?.history} />`}
      ${c?.at ? html`<${Ago} at=${c.at} />` : !device?.assumed && html`<span class="mqtt-ago">${t("mqtt.waiting")}</span>`}
    </div>`;
}

function Row({ w, id }) {
  const r = record(id);
  const go = (intent) => !editing.value && send(w, id, intent);
  const sheet = () => home.open(provider, w, id);
  const text = describe(r);
  const sensor = r.kind === "sensor" || r.kind === "binary_sensor";
  return html`
    <li class=${`mqtt-row${r.on ? " is-on" : ""}${r.online ? "" : " is-off"}`}>
      <button class="mqtt-main" onClick=${sheet}>
        <${Icon} name=${r.icon} size=${20} />
        <span class="mqtt-label">${r.name}</span>
        ${text && html`<span class="mqtt-state">${text}</span>`}
      </button>
      ${
        !sensor &&
        (r.kind === "switch" || r.kind === "light") &&
        !r.assumed &&
        html`
        <button class="mqtt-press" aria-pressed=${Boolean(r.on)} aria-label=${r.name} onClick=${() => go("toggle")}><${Icon} name="power" size=${20} /></button>`
      }
      ${r.kind === "button" && html`<button class="mqtt-press" aria-label=${`${t("mqtt.press")}, ${r.name}`} onClick=${() => go("run")}><${Icon} name="bolt" size=${20} /></button>`}
    </li>`;
}

function Devices({ w }) {
  const all = state.value.mqtt_entities?.[0];
  const picked = (w.devices ?? []).map((d) => d.value ?? d);
  const every = !picked.length;
  const sorted = useMemo(() => (every && all ? Object.keys(all).sort((a, b) => all[a].name.localeCompare(all[b].name)) : []), [all, every]);
  if (!connected()) return html`<${Empty} ...${offline()} />`;
  const ids = (every ? sorted : picked.filter((id) => all?.[id])).filter((id) => !w.group || all[id].group === w.group || all[id].area === w.group);
  if (!ids.length) return html`<${Empty} icon="list" title=${t("mqtt.no_device")} hint=${t("mqtt.no_device_hint")} />`;
  return html`
    <div class="mqtt-list">
      <span class="mqtt-name">${w.name || w.group || t("mqtt.devices")}</span>
      <ul data-noswipe>${ids.map((id) => html`<${Row} key=${id} w=${w} id=${id} />`)}</ul>
    </div>`;
}

registerWidget("mqtt.value", Value);
registerWidget("mqtt.devices", Devices);

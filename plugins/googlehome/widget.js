const { html, hooks, state, editing, now, registerWidget, Icon, Empty, run, t, locale, TextField, player, home } = window.DashHub;
const { useState } = hooks;
const { Range, Button } = home.ui;

const ICONS = {
  light: "lightbulb",
  plug: "plug",
  fan: "windy",
  blind: "window",
  thermostat: "thermometer",
  tv: "tv",
  speaker: "speaker",
  vacuum: "bot",
  lock: "lock",
  garage: "garage",
  scene: "star",
};
const KINDS = {
  light: "light",
  plug: "switch",
  fan: "fan",
  blind: "cover",
  garage: "cover",
  thermostat: "climate",
  tv: "media",
  speaker: "media",
  vacuum: "vacuum",
  lock: "lock",
  scene: "scene",
};
const SAYS = ["on", "off", "open", "close", "stop", "lock", "unlock", "start", "pause", "dock", "mute", "volume_up", "volume_down", "channel_up", "channel_down"];
const CASTS = { play_pause: "toggle", toggle: "toggle", next: "next", previous: "previous", mute: "mute", volume_up: "volume_up", volume_down: "volume_down" };
const NEST_MODES = ["HEAT", "COOL", "HEATCOOL", "ECO", "OFF"];
const NEST_LABELS = { HEAT: "googlehome.n_heat", COOL: "googlehome.n_cool", HEATCOOL: "googlehome.n_heatcool", ECO: "googlehome.n_eco", OFF: "googlehome.n_off" };
const HVAC = { HEATING: "googlehome.h_heating", COOLING: "googlehome.h_cooling", OFF: "googlehome.h_off" };
const SAID = {
  open: "googlehome.c_open",
  stop: "googlehome.c_stop",
  close: "googlehome.c_close",
  lock: "googlehome.c_lock",
  unlock: "googlehome.c_unlock",
  start: "googlehome.c_start",
  pause: "googlehome.c_pause",
  dock: "googlehome.c_dock",
};

const link = () => state.value.googlehome ?? {};
const casts = () => state.value.googlehome_casts ?? {};
const listed = () => state.value.googlehome_home ?? { rooms: {}, things: {} };
const slug = (text) =>
  String(text ?? "")
    .trim()
    .toLowerCase()
    .replace(/[^\p{L}\p{N}_]+/gu, "_")
    .replace(/^_+|_+$/g, "");
const known = (key) => state.value.googlehome_devices?.[key] ?? {};
const listOf = (v) => (Array.isArray(v) ? v : String(v ?? "").split("\n")).map((s) => String(s?.value ?? s).trim()).filter(Boolean);
const fmt = (n, digits = 1) => Number(n).toLocaleString(locale(), { maximumFractionDigits: digits });
const pct = (n) => t("googlehome.n_percent", { n: Math.round(n ?? 0) });
const degrees = (n, unit = "") => (n === undefined || n === null ? "…" : `${fmt(n)}°${unit}`);
const act = (w, name, params) => run(w, `googlehome.${name}`, params);
const nestMode = (m) => (NEST_LABELS[m] ? t(NEST_LABELS[m]) : String(m));
const span = (r) => t("googlehome.from_to", { low: degrees(r.low, r.scale), high: degrees(r.high, r.scale) });
const valueOf = (v) => v?.value ?? v;

function ago(at) {
  const s = Math.max(0, now() - at);
  if (s < 60) return t("googlehome.just_now");
  if (s < 3600) return t("googlehome.n_min_ago", { n: Math.floor(s / 60) });
  return t("googlehome.n_h_ago", { n: Math.floor(s / 3600) });
}

function notReady() {
  return link().client
    ? { icon: "home", title: t("googlehome.not_signed_in"), hint: t("googlehome.not_signed_in_hint") }
    : { icon: "home", title: t("googlehome.not_set_up"), hint: t("googlehome.not_set_up_hint") };
}

function describe(kind, d) {
  switch (kind) {
    case "scene":
      return "";
    case "thermostat":
      return [d.mode, d.temp !== undefined && degrees(d.temp)].filter(Boolean).join(", ");
    case "lock":
      return d.locked === undefined ? "" : t(d.locked ? "googlehome.s_locked" : "googlehome.s_unlocked");
    case "blind":
    case "garage":
      if (kind === "blind" && d.level !== undefined && d.open !== false) return pct(d.level);
      return d.open === undefined ? "" : t(d.open ? "googlehome.s_open" : "googlehome.s_closed");
    case "vacuum":
      return d.running === undefined ? "" : t(d.running ? "googlehome.s_cleaning" : "googlehome.s_docked");
  }
  if (d.on === undefined) return "";
  if (!d.on) return t("googlehome.s_off");
  if (d.level !== undefined && (kind === "light" || kind === "fan")) return pct(d.level);
  return d.mode ? String(d.mode) : t("googlehome.s_on");
}

const lit = (d) => Boolean(d.on || d.open || d.locked === false || d.running);
const defaultModes = () => ["HEAT", "COOL", "HEATCOOL", "ECO", "OFF"].map((m) => nestMode(m).toLowerCase());

function parseDevice(line) {
  const m = line.match(/^(.*?)\s*[:=]\s*([a-z]+)$/i);
  const kind = m && ICONS[m[2].toLowerCase()] ? m[2].toLowerCase() : null;
  return { name: kind ? m[1] : line, kind: kind ?? "light" };
}

const declared = new Map();
const declaredRooms = new Map();

function stateOf(k, kind, room) {
  const own = known(k.slice(2));
  const r = room && kind === "light" ? known(`room_${room}`) : {};
  if (!r.at || (own.at ?? 0) >= r.at) return own;
  return { ...own, on: r.on, level: r.level ?? own.level, at: r.at, said: r.said };
}

function castNamed(name) {
  const want = slug(name);
  return Object.entries(casts()).find(([, c]) => slug(c.name) === want);
}

function castMedia(c) {
  return { playing: Boolean(c.playing), muted: Boolean(c.muted), skip: Boolean(c.can_skip), mute: true, steps: true };
}

function castThing(id, c) {
  return {
    name: c.name,
    icon: c.kind === "group" ? "group" : c.kind === "screen" ? "tv" : "speaker",
    kind: "media",
    text: castLine(c),
    on: c.playing,
    online: c.online !== false,
    tap: c.has ? "play_pause" : "sheet",
    media: castMedia(c),
    via: t("googlehome.via_cast"),
    level: c.volume === undefined ? undefined : { value: Math.round(c.volume * 100), name: "volume" },
  };
}

function nestThing(id, r) {
  const ranged = r.mode === "HEATCOOL";
  const off = ["OFF", "ECO"].includes(r.mode);
  const doing = r.hvac && r.hvac !== "OFF" && HVAC[r.hvac] ? t(HVAC[r.hvac]) : nestMode(r.mode ?? "OFF");
  return {
    name: r.name,
    icon: "thermometer",
    kind: "climate",
    room: r.room ? slug(r.room) : undefined,
    online: r.online !== false,
    alert: r.online === false ? "offline" : undefined,
    tap: "sheet",
    on: r.hvac === "HEATING" || r.hvac === "COOLING",
    via: t("googlehome.via_nest"),
    text: [doing, !off && (ranged ? span(r) : r.target !== undefined && degrees(r.target, r.scale))].filter(Boolean).join(", "),
    climate: {
      current: r.temp,
      target: off || ranged ? undefined : r.target,
      low: ranged ? r.low : undefined,
      high: ranged ? r.high : undefined,
      step: r.scale === "F" ? 1 : 0.5,
      mode: doing,
      doing: { HEATING: "heating", COOLING: "cooling" }[r.hvac],
    },
    choices: [
      { intent: "nest_mode", title: t("googlehome.mode"), current: r.mode, options: NEST_MODES.filter((m) => r.modes?.includes(m)).map((m) => ({ value: m, label: nestMode(m) })) },
    ],
    facts: r.humidity === undefined ? undefined : [["drop", pct(r.humidity)]],
  };
}

function deviceThing(k, spec) {
  const kind = spec.kind ?? "light";
  const d = stateOf(k, kind, spec.room);
  const found = kind === "tv" || kind === "speaker" ? castNamed(spec.name) : undefined;
  const say = (intent, icon, on) => [intent, icon, t(SAID[intent]), on];
  const level = (name) => (spec.dim === false ? undefined : { value: d.level ?? (d.on ? 100 : 50), name });
  const sent = describe(kind, d);
  const th = {
    name: spec.name,
    icon: spec.icon || ICONS[kind],
    kind: KINDS[kind] ?? "other",
    gkind: kind,
    on: lit(d),
    room: spec.room,
    text: kind === "scene" ? "" : sent ? t("googlehome.sent_x", { what: sent }) : t("googlehome.state_unknown"),
    tap: kind === "scene" ? "run" : "sheet",
    assumed: true,
    said: d.said,
    via: t("googlehome.via_assistant"),
    facts: d.at ? [["clock", ago(d.at)]] : undefined,
    power: ["light", "plug", "fan", "tv", "speaker"].includes(kind),
  };
  switch (kind) {
    case "light":
      th.level = level("brightness");
      th.colors = spec.color !== false;
      break;
    case "fan":
      th.level = level("speed");
      break;
    case "blind":
      th.level = level("position");
      th.commands = [say("open", "chevron-up", d.open === true), say("stop", "stop"), say("close", "chevron-down", d.open === false)];
      break;
    case "garage":
      th.stop = false;
      th.commands = [say("open", "chevron-up", d.open === true), say("close", "chevron-down", d.open === false)];
      break;
    case "lock":
      th.commands = [say("lock", "lock", d.locked === true), say("unlock", "lock-open", d.locked === false)];
      break;
    case "vacuum":
      th.commands = [say("start", "play", d.running === true), say("pause", "pause"), say("dock", "home", d.running === false)];
      break;
    case "thermostat":
      th.climate = { target: d.temp ?? 20, step: 0.5, mode: d.mode };
      break;
    case "tv":
    case "speaker": {
      const c = found?.[1];
      th.cast = found?.[0];
      th.media = c ? castMedia(c) : { playing: false, muted: Boolean(d.muted), skip: false, mute: true, steps: true };
      th.media.tv = kind === "tv";
      if (c?.volume !== undefined) th.level = { value: Math.round(c.volume * 100), name: "volume" };
      if (c?.has) th.text = castLine(c);
      break;
    }
  }
  const modes = spec.modes?.length ? spec.modes : kind === "thermostat" ? defaultModes() : null;
  if (modes && ["light", "fan", "tv", "speaker", "thermostat"].includes(kind)) {
    th.choices = [{ intent: "mode", title: t("googlehome.mode"), current: d.mode, options: modes.map((m) => ({ value: m, label: m })) }];
  }
  return th;
}

function filled(spec) {
  return Object.fromEntries(Object.entries(spec ?? {}).filter(([, v]) => v !== undefined && v !== "" && !(Array.isArray(v) && !v.length)));
}

function thing(k) {
  if (!k) return undefined;
  const id = k.slice(2);
  if (k.startsWith("c:")) return casts()[id] && castThing(id, casts()[id]);
  if (k.startsWith("n:")) return state.value.googlehome_nest?.[id] && nestThing(id, state.value.googlehome_nest[id]);
  const spec = listed().things[k];
  const mine = declared.get(k);
  if (!spec && !mine) return undefined;
  return deviceThing(k, { ...spec, ...filled(mine) });
}

function keyOf(w, kind) {
  if (w.thing) return valueOf(w.thing);
  if (w.nest) return `n:${valueOf(w.nest)}`;
  const name = String(w.device ?? "").trim();
  if (!name) return undefined;
  const k = `d:${slug(name)}`;
  declared.set(k, { name, kind: kind ?? w.kind, dim: w.dim, color: w.color, modes: listOf(w.modes), icon: w.icon });
  return k;
}

function roomOf(w) {
  const name = typeof w.room === "string" ? w.room.trim() : "";
  if (!name) return valueOf(w.area) || undefined;
  const rk = slug(name);
  const keys = listOf(w.devices)
    .map(parseDevice)
    .map(({ name: device, kind }) => {
      const k = `d:${slug(device)}`;
      if (!listed().things[k]) declared.set(k, { name: device, kind, room: rk, color: w.color });
      return k;
    });
  declaredRooms.set(rk, { name, things: keys });
  return rk;
}

function rooms() {
  const out = {};
  const add = (rk, name) => (out[rk] ??= { name, things: [], lights: [], lit: 0, level: 0, dim: true, sensors: [], alerts: [] });
  const put = (room, keys) => room.things.push(...keys.filter((k) => !room.things.includes(k)));
  for (const [rk, r] of Object.entries(listed().rooms)) put(add(rk, r.name), r.things);
  for (const [rk, r] of declaredRooms) put(add(rk, r.name), r.things);
  for (const [id, r] of Object.entries(state.value.googlehome_nest ?? {})) {
    if (r.type !== "thermostat" || !r.room) continue;
    const room = add(slug(r.room), r.room);
    put(room, [`n:${id}`]);
    room.temp ??= r.temp;
    room.humidity ??= r.humidity;
  }
  for (const [rk, room] of Object.entries(out)) {
    const lights = room.things.map((k) => [k, thing(k)]).filter(([, th]) => th?.gkind === "light");
    const on = lights.filter(([, th]) => th.on);
    const r = known(`room_${rk}`);
    room.lights = lights.map(([k]) => k);
    room.lit = lights.length ? on.length : r.on ? 1 : 0;
    room.level = on.length ? Math.round(on.reduce((sum, [, th]) => sum + (th.level?.value ?? 100), 0) / on.length) : r.on ? (r.level ?? 100) : 0;
  }
  return out;
}

function castSend(w, device, intent, value) {
  if (intent === "level") return act(w, "set_volume", { device, percent: value });
  return CASTS[intent] && act(w, "media", { device, command: CASTS[intent] });
}

function send(w, k, intent, value) {
  const id = k.slice(2);
  if (k.startsWith("c:")) return castSend(w, id, intent, value);
  if (k.startsWith("n:")) {
    if (intent === "temp_step") return act(w, "thermostat", { nest: id, kind: "step", value });
    if (intent === "nest_mode") return act(w, "thermostat_mode", { nest: id, mode: value });
    return;
  }
  const th = thing(k);
  if (!th) return;
  if (th.cast && (CASTS[intent] || intent === "level") && intent !== "toggle") return castSend(w, th.cast, intent, value);
  const say = (command, v) => act(w, "device", { device: th.name, command, ...(v === undefined ? {} : { value: String(v) }) });
  const d = known(id);
  if (intent === "toggle") {
    if (th.gkind === "lock") return say(d.locked ? "unlock" : "lock");
    if (th.gkind === "garage" || th.gkind === "blind") return say(d.open ? "close" : "open");
    if (th.gkind === "vacuum") return say(d.running ? "dock" : "start");
    if (th.gkind === "scene") return say("activate");
    return say(th.on ? "off" : "on");
  }
  if (intent === "run") return say("activate");
  if (intent === "play_pause") return say("pause");
  if (intent === "level") return act(w, "device", { device: th.name, command: "level", value: String(value), kind: th.gkind });
  if (intent === "color" || intent === "mode") return say(intent, value);
  if (intent === "temp_step") return say("temp", (th.climate?.target ?? 20) + value);
  if (SAYS.includes(intent)) return say(intent);
}

function roomSend(w, rk, intent, value) {
  const room = rooms()[rk];
  if (!room) return;
  const command = intent === "toggle" ? (room.lit ? "off" : "on") : intent;
  act(w, "room", { room: room.name, command, ...(value === undefined ? {} : { value: String(value) }) });
}

const provider = {
  ready: () => Boolean(link().signed_in || Object.keys(casts()).length),
  offline: notReady,
  thing,
  rooms,
  key: (w) => keyOf(w),
  keys: (w) => (typeof w.room === "string" && w.room.trim() ? listOf(w.devices).map((line) => `d:${slug(parseDevice(line).name)}`) : (w.things ?? []).map(valueOf)),
  roomKey: roomOf,
  noRooms: () => t("googlehome.no_rooms_hint"),
  alerts: false,
  do: send,
  roomDo: roomSend,
};

home.register(provider, {
  tile: "googlehome.device",
  room: "googlehome.room",
  home: "googlehome.home",
  lights: "googlehome.lights",
  covers: "googlehome.covers",
  scenes: "googlehome.scenes",
  remote: "googlehome.remote",
});
home.register({ ...provider, key: (w) => keyOf(w, "thermostat") }, { thermostat: "googlehome.thermostat" });

function castLine(c) {
  if (c.online === false) return t("googlehome.offline");
  if (c.hub) return t("googlehome.showing_dashhub");
  if (c.title) return [c.title, c.artist].filter(Boolean).join(" · ");
  return c.app ?? t("googlehome.idle");
}

const live = (w, name, params) => !editing.value && act(w, name, params);

function Speaker({ w, id, c }) {
  return html`
    <div class="gh-speaker${c.playing ? " on" : ""}">
      <div class="gh-speaker-head">
        ${
          c.art
            ? html`<img class="gh-art" src=${c.art} alt="" loading="lazy" />`
            : html`<span class="gh-art gh-art-icon"><${Icon} name=${c.kind === "group" ? "group" : c.kind === "screen" ? "tv" : "speaker"} size=${20} /></span>`
        }
        <span class="gh-speaker-text"><span class="gh-speaker-name">${c.name}</span><span class="gh-chip-state">${castLine(c)}</span></span>
        ${
          c.has &&
          html`<button class="gh-round" aria-label=${t(c.playing ? "googlehome.m_pause" : "googlehome.m_play")}
          onClick=${() => live(w, "media", { device: id, command: "toggle" })}><${Icon} name=${c.playing ? "pause" : "play"} size=${22} /></button>`
        }
      </div>
      ${
        c.volume !== undefined &&
        html`
        <div class="gh-speaker-volume">
          <button class="gh-mute${c.muted ? " on" : ""}" aria-pressed=${Boolean(c.muted)} aria-label=${t("googlehome.m_mute")}
            onClick=${() => live(w, "media", { device: id, command: "mute" })}><${Icon} name=${c.muted ? "volume-off" : "volume"} size=${18} /></button>
          <${Range} label=${t("googlehome.volume")} value=${Math.round(c.volume * 100)} show=${pct}
            onSet=${(v) => live(w, "set_volume", { device: id, percent: v })} />
        </div>`
      }
    </div>`;
}

function Speakers({ w }) {
  const all = casts();
  const picked = (w.devices ?? []).map(valueOf);
  const ids = (picked.length ? picked : Object.keys(all)).filter((id) => all[id]);
  ids.sort((a, b) => all[b].playing - all[a].playing || all[a].name.localeCompare(all[b].name));
  if (!ids.length) return html`<${Empty} icon="speaker" title=${t("googlehome.no_speakers")} hint=${t("googlehome.no_speakers_hint")} />`;
  return html`<div class="gh-speakers" data-noswipe>${ids.map((id) => html`<${Speaker} key=${id} w=${w} id=${id} c=${all[id]} />`)}</div>`;
}

player.register("googlehome.player", {
  read: (w) => {
    const c = casts()[w.device];
    return c && { has: c.has, title: c.title, artist: c.artist, playing: c.playing, pos: c.pos, dur: c.dur, at: c.at, app: c.app ?? "googlehome" };
  },
  path: (w) => ["googlehome_casts", w.device],
  volume: (m, w) => ({ control: "googlehome.volume", level: casts()[w.device]?.volume }),
  art: (m, w) => casts()[w.device]?.art ?? "",
  actions: { toggle: "googlehome.media", next: "googlehome.media", prev: "googlehome.media", seek: "googlehome.seek" },
  params: (w, name) => ({ device: w.device, command: { toggle: "toggle", next: "next", prev: "previous" }[name] }),
  lyrics: (m) => `/p/media/lyrics?${new URLSearchParams({ title: m.title, artist: m.artist ?? "", dur: m.dur ?? 0 })}`,
  hint: () => t("googlehome.cast_something"),
});

function Assistant({ w }) {
  const [text, setText] = useState("");
  const [loud, setLoud] = useState(false);
  const [sent, setSent] = useState(false);
  if (!link().signed_in) return html`<${Empty} ...${notReady()} />`;
  const quick = listOf(w.quick);
  const ask = (words) => {
    if (!words.trim() || editing.value) return;
    act(w, loud ? "broadcast" : "ask", loud ? { message: words } : { text: words });
    setText("");
    setSent(true);
    setTimeout(() => setSent(false), 1500);
  };
  const feed = (state.value.googlehome_feed ?? []).slice(-12);
  return html`
    <div class="gh-assistant">
      <form class="gh-ask" onSubmit=${(ev) => {
        ev.preventDefault();
        ask(text);
      }}>
        ${
          w.broadcast !== false &&
          html`<button type="button" class="gh-round${loud ? " on" : ""}" aria-pressed=${loud}
          aria-label=${t("googlehome.broadcast_mode")} onClick=${() => setLoud(!loud)}><${Icon} name="megaphone" size=${20} /></button>`
        }
        <${TextField} value=${text} label=${t(loud ? "googlehome.message" : "googlehome.command")}
          placeholder=${t(loud ? "googlehome.message_to_broadcast" : "googlehome.ask_placeholder")} disabled=${editing.value} onInput=${setText} />
        <button class="gh-round${sent ? " on" : ""}" aria-label=${t("googlehome.send")}><${Icon} name=${sent ? "check" : "send"} size=${20} /></button>
      </form>
      ${quick.length > 0 && html`<div class="hm-chips gh-quick" data-noswipe>${quick.map((q) => html`<${Button} key=${q} text=${q} onClick=${() => ask(q)} />`)}</div>`}
      <div class="gh-answers" data-noswipe>
        ${
          feed.length
            ? feed
                .slice()
                .reverse()
                .map(
                  (e) => html`
          <div key=${e.id} class="gh-answer">
            <span class="gh-asked"><${Icon} name=${e.icon} size=${14} />${e.title}</span>
            ${e.body && html`<span class="gh-replied">${e.body}</span>`}
          </div>`
                )
            : html`<span class="gh-none">${t("googlehome.ask_hint")}</span>`
        }
      </div>
    </div>`;
}

registerWidget("googlehome.speakers", Speakers);
registerWidget("googlehome.assistant", Assistant);

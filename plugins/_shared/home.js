const { html, hooks, state, editing, registerWidget, Icon, Key, Empty, openSheet, t, locale } = window.DashHub;
const { useState, useEffect, useRef } = hooks;

const offline = (p) => html`<span class="hm-off" title=${p.offline().hint}><${Icon} name="wifi-off" size=${16} />${p.offline().title}</span>`;
const SWATCHES = ["#ff3b30", "#ff8a3d", "#ffd60a", "#34c759", "#32d3e6", "#3478f6", "#af52de", "#ff5fa2", "#ffffff", "#ffd9a8"];
const GROUPS = [
  ["light", "lightbulb", "shared.home_g_light"],
  ["climate", "thermometer", "shared.home_g_climate"],
  ["cover", "window", "shared.home_g_cover"],
  ["media", "speaker", "shared.home_g_media"],
  ["lock", "lock", "shared.home_g_lock"],
  ["switch", "plug", "shared.home_g_switch"],
  ["fan", "windy", "shared.home_g_fan"],
  ["vacuum", "bot", "shared.home_g_vacuum"],
  ["scene", "star", "shared.home_g_scene"],
  ["sensor", "chart", "shared.home_g_sensor"],
  ["other", "grid", "shared.home_g_other"],
];
const ALERTS = [
  ["leak", "water", "shared.home_a_leak"],
  ["smoke", "fire", "shared.home_a_smoke"],
  ["open", "door", "shared.home_a_open"],
  ["unlocked", "lock-open", "shared.home_a_unlocked"],
  ["motion", "walk", "shared.home_a_motion"],
  ["battery", "battery-low", "shared.home_a_battery"],
  ["offline", "wifi-off", "shared.home_a_offline"],
];
const ALERT_WORDS = Object.fromEntries(ALERTS.map(([a, , key]) => [a, key]));
const LEVELS = {
  brightness: "shared.home_brightness",
  position: "shared.home_position",
  speed: "shared.home_speed",
  volume: "shared.home_volume",
  humidity: "shared.home_humidity",
  value: "shared.home_value",
  level: "shared.home_level",
};
const ROOM_ICONS = [
  [/salon|séjour|living|lounge/i, "sofa"],
  [/cuisine|kitchen/i, "fire"],
  [/chambre|bed/i, "moon"],
  [/bain|bath|douche|shower|wc|toilet/i, "drop"],
  [/bureau|office|study/i, "monitor"],
  [/garage/i, "garage"],
  [/jardin|garden|terrasse|terrace|balcon|balcony|extérieur|outdoor|yard/i, "leaf"],
  [/entrée|hall|couloir|entry|hallway|corridor/i, "door"],
  [/enfant|kid|child|bébé|baby|nursery/i, "star"],
  [/cave|basement|cellier|laundry|buanderie/i, "water"],
];

const fmt = (n, digits = 1) => Number(n).toLocaleString(locale(), { maximumFractionDigits: digits });
const pct = (n) => t("shared.home_n_percent", { n: Math.round(n ?? 0) });
const degrees = (n) => (n === undefined || n === null ? "…" : `${fmt(n)}°`);
const everything = (room) => [...new Set([...room.things, ...(room.sensors ?? []), ...(room.alerts ?? [])])];
const roomIcon = (name) => ROOM_ICONS.find(([re]) => re.test(name ?? ""))?.[1] ?? "home";

function onRelease(open) {
  const done = (ev) => {
    removeEventListener("pointerup", done);
    removeEventListener("pointercancel", done);
    if (ev.type === "pointerup") open();
  };
  addEventListener("pointerup", done);
  addEventListener("pointercancel", done);
}

function useThing(p, key) {
  const th = key ? p.thing(key) : undefined;
  const ready = p.ready();
  useEffect(() => {
    if (key && ready && !th) p.watch?.(key);
  }, [key, ready, th === undefined]);
  const [, tick] = useState(0);
  useEffect(() => {
    if (!th?.ticking) return;
    const timer = setInterval(() => tick((n) => n + 1), 1000);
    return () => clearInterval(timer);
  }, [th?.ticking]);
  return th;
}

function useHold(onTap, onHold) {
  const timer = useRef(0);
  const held = useRef(false);
  const stop = () => clearTimeout(timer.current);
  return {
    onPointerDown: () => {
      held.current = false;
      timer.current = setTimeout(() => (held.current = true), 550);
    },
    onPointerUp: stop,
    onPointerLeave: stop,
    onPointerCancel: stop,
    onContextMenu: (ev) => ev.preventDefault(),
    onClick: () => (held.current ? onHold() : onTap()),
  };
}

const live = (p, w) => (intent, key, value) => !editing.value && p.do(w, key, intent, value);

function Range({ label, value, min = 0, max = 100, step = 1, show, onSet, compact }) {
  const [local, setLocal] = useState(null);
  const shown = local ?? value ?? min;
  return html`
    <label class="hm-range${compact ? " compact" : ""}">
      ${label !== undefined && html`<span class="hm-range-head"><span data-fit="0.8">${label}</span><span>${show(shown)}</span></span>`}
      <input type="range" min=${min} max=${max} step=${step} value=${shown} aria-label=${label}
        style=${{ "--v": `${max > min ? ((shown - min) / (max - min)) * 100 : 0}%` }}
        onPointerDown=${(ev) => ev.stopPropagation()}
        onInput=${(ev) => setLocal(Number(ev.currentTarget.value))}
        onChange=${(ev) => {
          onSet(Number(ev.currentTarget.value));
          setTimeout(() => setLocal(null), 2500);
        }} />
    </label>`;
}

function Button({ icon, text, on, onClick, wide, label, round }) {
  return html`
    <button class="${round ? "hm-round" : "hm-btn"}${on ? " on" : ""}${wide ? " wide" : ""}" aria-pressed=${on === undefined ? undefined : Boolean(on)}
      aria-label=${label ?? (round ? text : undefined)} onClick=${onClick}>
      ${icon && html`<${Icon} name=${icon} size=${22} />`}${text && !round && html`<span>${text}</span>`}
    </button>`;
}

function Choices({ title, options, current, onPick }) {
  if (!options?.length) return null;
  return html`
    <div class="hm-group" role="group" aria-label=${title}>
      <span class="hm-group-title">${title}</span>
      <div class="hm-chips">
        ${options.map((o) => html`<${Button} key=${o.value} text=${o.label ?? String(o.value)} on=${o.value === current} onClick=${() => onPick(o.value)} />`)}
      </div>
    </div>`;
}

function Swatches({ onPick, row }) {
  return html`
    <div class="hm-group" role="group" aria-label=${t("shared.home_color")}>
      ${!row && html`<span class="hm-group-title">${t("shared.home_color")}</span>`}
      <div class="hm-chips${row ? " hm-swatch-row" : ""}">
        ${SWATCHES.map((c) => html`<button key=${c} class="hm-swatch" style=${{ background: c }} aria-label=${c} onClick=${() => onPick(c)} />`)}
      </div>
    </div>`;
}

function Stepper({ c, onStep, big }) {
  const ranged = c.target === undefined && c.low !== undefined;
  const main = ranged ? t("shared.home_from_to", { low: degrees(c.low), high: degrees(c.high) }) : degrees(c.target ?? c.current);
  const sub = c.target === undefined && !ranged ? (c.mode ?? "") : c.current !== undefined ? t("shared.home_now_n", { n: degrees(c.current) }) : (c.mode ?? "");
  const fixed = c.target === undefined && !ranged;
  return html`
    <div class="hm-stepper${big ? " big" : ""}">
      ${!fixed && html`<button class="hm-round" aria-label=${t("shared.home_cooler")} onClick=${() => onStep(-1)}><${Icon} name="minus" size=${24} /></button>`}
      <span class="hm-target">
        <span class="hm-target-now" data-fit>${main}</span>
        ${sub && html`<span class="hm-target-sub">${sub}</span>`}
      </span>
      ${!fixed && html`<button class="hm-round" aria-label=${t("shared.home_warmer")} onClick=${() => onStep(1)}><${Icon} name="plus" size=${24} /></button>`}
    </div>`;
}

function Facts({ facts }) {
  if (!facts?.length) return null;
  return html`<div class="hm-facts">${facts.map(([icon, text], i) => html`<span key=${i}><${Icon} name=${icon} size=${16} />${text}</span>`)}</div>`;
}

function Missing({ p, picked, icon, pick }) {
  if (!p.ready()) return offline(p);
  if (!picked) return html`<${Empty} icon=${icon} title=${pick} hint=${t("shared.home_in_the_editor")} />`;
  return html`<${Empty} icon=${icon} title=${t("shared.home_not_found")} hint=${String(picked)} />`;
}

function tapOf(p, w, key, th, mode = w.tap ?? "auto") {
  const sheet = () => openSheet(Sheet, { p, w, key });
  if (mode === "none") return null;
  if (mode === "sheet") return sheet;
  if (mode === "toggle" && th.tap !== "none") return () => live(p, w)("toggle", key);
  const tap = th.tap ?? "sheet";
  if (tap === "none") return null;
  if (tap === "sheet") return sheet;
  return () => live(p, w)(tap, key);
}

const levelWord = (name) => t(LEVELS[name] ?? LEVELS.level);

// A device that doesn't report its state gets On and Off, never a toggle that flips a guess
function OnOff({ go, on = "shared.home_turn_on", off = "shared.home_turn_off" }) {
  return html`
    <div class="hm-row hm-onoff">
      <${Button} text=${t(on)} onClick=${() => go("on")} />
      <${Button} text=${t(off)} onClick=${() => go("off")} />
    </div>`;
}

function Controls({ p, w, k, th }) {
  const go = live(p, w);
  // Optimistic: play, mute and power flip at once, the next report from the home (or 5 s) replaces the guess.
  const [flip, setFlip] = useState({});
  const real = [th.media?.playing, th.media?.muted, th.on];
  useEffect(() => setFlip({}), real);
  useEffect(() => {
    if (!Object.keys(flip).length) return;
    const id = setTimeout(() => setFlip({}), 5000);
    return () => clearTimeout(id);
  }, [flip]);
  const run = (intent, value) => {
    const done = go(intent, k, value);
    const was = { play_pause: th.media?.playing, mute: th.media?.muted, toggle: th.on };
    if (intent in was) {
      setFlip((f) => ({ ...f, [intent]: !(f[intent] ?? was[intent]) }));
      done?.then?.((ok) => ok === false && setFlip({}));
    }
    return done;
  };
  const c = th.climate;
  const m = th.media && { ...th.media, playing: flip.play_pause ?? th.media.playing, muted: flip.mute ?? th.media.muted };
  const on = flip.toggle ?? th.on;
  const lv = th.level;
  return html`
    <${Facts} facts=${th.facts} />
    ${c && html`<${Stepper} big c=${c} onStep=${(by) => run("temp_step", by * (c.step || 0.5))} />`}
    ${
      m &&
      html`
      <div class="hm-row">
        ${m.skip !== false && html`<${Button} icon="prev" text=${t("shared.home_previous")} onClick=${() => run("previous")} />`}
        <${Button} icon=${m.playing ? "pause" : "play"} text=${t(m.playing ? "shared.home_pause" : "shared.home_play")} onClick=${() => run("play_pause")} />
        ${m.skip !== false && html`<${Button} icon="next" text=${t("shared.home_next")} onClick=${() => run("next")} />`}
      </div>
      <div class="hm-row">
        ${m.mute !== false && html`<${Button} icon=${m.muted ? "volume-off" : "volume"} text=${t("shared.home_mute")} on=${m.muted} onClick=${() => run("mute")} />`}
        ${
          m.steps &&
          html`<${Button} icon="minus" text=${t("shared.home_quieter")} onClick=${() => run("volume_down")} />
          <${Button} icon="plus" text=${t("shared.home_louder")} onClick=${() => run("volume_up")} />`
        }
      </div>
      ${
        m.tv &&
        html`<div class="hm-row"><${Button} icon="chevron-down" text=${t("shared.home_channel_down")} onClick=${() => run("channel_down")} />
        <${Button} icon="chevron-up" text=${t("shared.home_channel_up")} onClick=${() => run("channel_up")} /></div>`
      }`
    }
    ${
      th.power &&
      (th.assumed
        ? html`<${OnOff} go=${run} />`
        : html`<${Button} wide icon="power" text=${t(on ? "shared.home_turn_off" : "shared.home_turn_on")} on=${on} onClick=${() => run("toggle")} />`)
    }
    ${
      lv &&
      html`<${Range} label=${levelWord(lv.name)} value=${lv.value} min=${lv.min ?? 0} max=${lv.max ?? 100} step=${lv.step ?? 1}
      show=${lv.show ?? pct} onSet=${(v) => run("level", v)} />`
    }
    ${
      th.white &&
      html`<${Range} label=${t("shared.home_white")} value=${th.white.value} min=${th.white.min} max=${th.white.max} step=${100}
      show=${(v) => `${v} K`} onSet=${(v) => run("kelvin", v)} />`
    }
    ${th.colors && html`<${Swatches} onPick=${(col) => run("color", col)} />`}
    ${
      (th.commands ?? []).length > 0 &&
      html`
      <div class="hm-row hm-wrap">
        ${th.commands.map(([intent, icon, text, on]) => html`<${Button} key=${intent} icon=${icon} text=${text} on=${on} onClick=${() => run(intent)} />`)}
      </div>`
    }
    ${(th.choices ?? []).map(
      (ch) => html`<${Choices} key=${ch.intent} title=${ch.title} options=${ch.options} current=${ch.current}
      onPick=${(v) => run(ch.intent, v)} />`
    )}
    ${p.extra?.(w, k, th)}
    ${th.said && html`<p class="hm-said"><${Icon} name="chat" size=${16} /><span>${th.said}</span></p>`}
    ${(th.via || th.assumed) && html`<p class="hm-note">${th.via ?? t("shared.home_assumed")}</p>`}`;
}

function Sheet({ p, w, key }) {
  const th = useThing(p, key);
  if (!th) return html`<div class="sheet-body"><h2 class="sheet-title">${t("shared.home_not_found")}</h2></div>`;
  const room = th.room && p.rooms()[th.room]?.name;
  return html`
    <div class="sheet-body hm-sheet">
      <h2 class="sheet-title">${th.name}</h2>
      <p class="sheet-sub">${[room, th.text].filter(Boolean).join(" · ")}</p>
      <div class="hm-controls"><${Controls} p=${p} w=${w} k=${key} th=${th} /></div>
    </div>`;
}

const hasControls = (th) => Boolean(th.power || th.level || th.climate || th.media || th.commands?.length || th.choices?.length || th.facts?.length);

function Tile({ p, w }) {
  const key = p.key(w);
  const th = useThing(p, key);
  if (!th) return html`<${Missing} p=${p} picked=${key} icon="home" pick=${t("shared.home_pick_a_device")} />`;
  const name = w.name || th.name;
  const text = th.text ?? "";
  const tap = tapOf(p, w, key, th);
  const sheet = () => openSheet(Sheet, { p, w, key });
  if (!tap) {
    const body = html`
      <span class="value-head"><${Icon} name=${w.icon || th.icon} size=${18} /><span>${name}</span></span>
      <span class="value-text" data-fit style=${{ "--n": Math.max(4, text.length) }}>${text}</span>`;
    return hasControls(th) && w.tap !== "none"
      ? html`<button class="value hm-value${th.alert ? " hm-alert" : ""}" onClick=${sheet} aria-label=${`${name}, ${text}`}>${body}</button>`
      : html`<div class="value hm-value${th.alert ? " hm-alert" : ""}">${body}</div>`;
  }
  const bar = th.on && th.level && th.level.name !== "volume" ? (th.level.value - (th.level.min ?? 0)) / ((th.level.max ?? 100) - (th.level.min ?? 0)) : 0;
  return html`
    <${Key} class="hm-tile${th.online === false ? " hm-off" : ""}" active=${th.on} label=${text ? `${name}, ${text}` : name} onPress=${tap}
      onHold=${() => onRelease(sheet)}>
      <${Icon} name=${w.icon || th.icon} size=${30} />
      <span class="key-label">${name}</span>
      ${text && html`<span class="hm-state" data-fit="0.8">${text}</span>`}
      ${bar > 0 && html`<span class="hm-tile-bar" style=${{ "--lvl": `${Math.round(bar * 100)}%` }} />`}
    <//>`;
}

function Chip({ p, w, k, tap = "auto" }) {
  const th = useThing(p, k);
  const sheet = () => openSheet(Sheet, { p, w, key: k });
  const press = th ? (tapOf(p, { ...w, tap }, k, th) ?? sheet) : () => {};
  const hold = useHold(press, sheet);
  if (!th) return null;
  const text = th.text ?? "";
  return html`
    <button class="hm-chip${th.on ? " on" : ""}${th.alert ? " alert" : ""}${th.online === false ? " hm-off" : ""}" aria-pressed=${Boolean(th.on)}
      aria-label=${text ? `${th.name}, ${text}` : th.name} ...${hold}>
      <${Icon} name=${th.icon} size=${20} />
      <span class="hm-chip-name" data-fit="0.8">${th.name}</span>
      ${text && html`<span class="hm-chip-state" data-fit="0.8">${text}</span>`}
    </button>`;
}

function Air({ room }) {
  if (room.temp === undefined && room.humidity === undefined) return null;
  return html`
    <span class="hm-air">
      ${room.temp !== undefined && html`<span><${Icon} name="thermometer" size=${15} />${degrees(room.temp)}</span>`}
      ${room.humidity !== undefined && html`<span><${Icon} name="drop" size=${15} />${pct(room.humidity)}</span>`}
    </span>`;
}

const litWord = (room) => (!room.lit ? t("shared.home_lights_are_off") : room.lights?.length ? t("shared.home_n_lit", { n: room.lit }) : t("shared.home_lights_are_on"));

function RoomLights({ p, w, rk, room, slider = true }) {
  if (!room.lights?.length && !room.dim) return null;
  const go = (intent, value) => !editing.value && p.roomDo(w, rk, intent, value);
  return html`
    <div class="hm-room-lights">
      ${
        room.assumed
          ? html`<${OnOff} go=${go} on="shared.home_lights_on" off="shared.home_lights_off" />`
          : html`
        <button class="hm-power${room.lit ? " on" : ""}" aria-pressed=${room.lit > 0}
          aria-label=${t(room.lit ? "shared.home_lights_off" : "shared.home_lights_on")} onClick=${() => go("toggle")}>
          <${Icon} name="lightbulb" size=${22} />
        </button>`
      }
      ${
        slider && room.dim !== false
          ? html`<${Range} label=${litWord(room)} value=${room.level ?? (room.lit ? 100 : 0)} show=${pct} onSet=${(v) => go("level", v)} />`
          : html`<span class="hm-room-lit">${litWord(room)}</span>`
      }
    </div>`;
}

function Room({ p, w }) {
  const rk = p.roomKey(w);
  const room = rk ? p.rooms()[rk] : undefined;
  if (!room) return html`<${Missing} p=${p} picked=${rk} icon="sofa" pick=${t("shared.home_pick_a_room")} />`;
  const picked = p.keys(w);
  const shown = picked.length ? picked : room.things.filter((k) => !room.lights?.includes(k) || room.lights.length === 1);
  return html`
    <div class="hm-room">
      <div class="hm-room-head">
        <button class="hm-room-name" onClick=${() => openSheet(RoomSheet, { p, w, rk })}>
          <${Icon} name=${roomIcon(room.name)} size=${18} /><span data-fit="0.8">${w.name || room.name}</span>
        </button>
        <${Air} room=${room} />
      </div>
      <${RoomLights} p=${p} w=${w} rk=${rk} room=${room} slider=${w.slider !== false} />
      ${w.color && room.lights?.length > 0 && html`<${Swatches} row onPick=${(c) => !editing.value && p.roomDo(w, rk, "color", c)} />`}
      <div class="hm-room-list" data-noswipe>
        ${shown.map((k) => html`<${Chip} key=${k} p=${p} w=${w} k=${k} />`)}
        ${!shown.length && html`<span class="hm-none">${t("shared.home_nothing_in_this_room")}</span>`}
      </div>
    </div>`;
}

function groupOf(th) {
  return GROUPS.some(([g]) => g === th.kind) ? th.kind : "other";
}

function RoomSheet({ p, w, rk }) {
  const room = p.rooms()[rk];
  if (!room) return html`<div class="sheet-body"><h2 class="sheet-title">${t("shared.home_not_found")}</h2></div>`;
  const things = [...new Set([...room.things, ...(room.sensors ?? [])])].map((k) => [k, p.thing(k)]).filter(([, th]) => th);
  return html`
    <div class="sheet-body hm-sheet">
      <h2 class="sheet-title">${room.name}</h2>
      <p class="sheet-sub">${[room.temp !== undefined && degrees(room.temp), room.humidity !== undefined && pct(room.humidity)].filter(Boolean).join(" · ")}</p>
      <div class="hm-controls">
        <${RoomLights} p=${p} w=${w} rk=${rk} room=${room} />
        ${GROUPS.map(([g, icon, title]) => {
          const list = things.filter(([, th]) => groupOf(th) === g);
          if (!list.length) return null;
          return html`
            <div key=${g} class="hm-group">
              <span class="hm-group-title"><${Icon} name=${icon} size=${15} />${t(title)}</span>
              <div class="hm-grid">${list.map(([k]) => html`<${Chip} key=${k} p=${p} w=${w} k=${k} />`)}</div>
            </div>`;
        })}
        ${!things.length && html`<span class="hm-none">${t("shared.home_nothing_in_this_room")}</span>`}
      </div>
    </div>`;
}

function alertsOf(p, keys) {
  const out = {};
  for (const k of keys) {
    const th = p.thing(k);
    if (th?.alert) (out[th.alert] ??= []).push(k);
  }
  return out;
}

function Home({ p, w }) {
  if (!p.ready()) return offline(p);
  const rooms = p.rooms();
  const picked = (w.rooms ?? []).map((r) => r.value ?? r);
  const keys = (picked.length ? picked : Object.keys(rooms)).filter((k) => rooms[k]);
  if (!keys.length) return html`<${Empty} icon="home" title=${t("shared.home_no_rooms")} hint=${p.noRooms?.() ?? t("shared.home_no_rooms_hint")} />`;
  const alerts = alertsOf(p, [...new Set(keys.flatMap((k) => everything(rooms[k])))]);
  const kinds = ALERTS.filter(([a]) => alerts[a]?.length && (a !== "motion" || w.motion));
  return html`
    <div class="hm-home">
      ${
        w.summary !== false &&
        (kinds.length > 0 || p.alerts !== false) &&
        html`
        <div class="hm-home-head${kinds.length ? "" : " ok"}" data-noswipe>
          <${Icon} name=${kinds.length ? "alert" : "shield"} size=${20} />
          <span class="hm-home-title">${kinds.length ? t("shared.home_needs_a_look") : t("shared.home_all_good")}</span>
          ${kinds.length > 0 && html`<span class="hm-home-total">${kinds.reduce((n, [a]) => n + alerts[a].length, 0)}</span>`}
          ${kinds.map(
            ([a, icon, title]) => html`
            <button key=${a} class="hm-badge" onClick=${() => openSheet(AlertSheet, { p, w, kind: a, keys: alerts[a] })}>
              <${Icon} name=${icon} size=${15} /><span>${alerts[a].length}</span><span class="hm-badge-word">${t(title)}</span>
            </button>`
          )}
        </div>`
      }
      <div class="hm-rooms" data-noswipe>
        ${keys.map((rk) => {
          const room = rooms[rk];
          const bad = alertsOf(p, everything(room));
          const warn = Object.keys(bad).filter((a) => a !== "motion" && a !== "offline").length > 0;
          const hold = () => openSheet(RoomSheet, { p, w, rk });
          return html`
            <${Key} key=${rk} class="hm-room-tile${warn ? " alert" : ""}" active=${room.lit > 0} label=${room.name}
              onPress=${hold} onHold=${() => (room.assumed ? hold() : room.lights?.length && !editing.value && p.roomDo(w, rk, "toggle"))}>
              <span class="hm-room-tile-top"><${Icon} name=${roomIcon(room.name)} size=${22} />${warn && html`<${Icon} name="alert" size=${16} />`}</span>
              <span class="hm-room-tile-name" data-fit="0.8">${room.name}</span>
              <span class="hm-room-tile-sub">
                ${room.temp !== undefined && html`<span>${degrees(room.temp)}</span>`}
                ${room.lights?.length > 0 && html`<span><${Icon} name="lightbulb" size=${13} />${room.lit || 0}</span>`}
              </span>
            <//>`;
        })}
      </div>
    </div>`;
}

function AlertSheet({ p, w, kind, keys }) {
  return html`
    <div class="sheet-body hm-sheet">
      <h2 class="sheet-title">${t(ALERT_WORDS[kind])}</h2>
      <div class="hm-controls"><div class="hm-grid">${keys.map((k) => html`<${Chip} key=${k} p=${p} w=${w} k=${k} />`)}</div></div>
    </div>`;
}

function Thermostat({ p, w }) {
  const key = p.key(w);
  const th = useThing(p, key);
  if (!th?.climate) return html`<${Missing} p=${p} picked=${th ? undefined : key} icon="thermometer" pick=${t("shared.home_pick_a_thermostat")} />`;
  const c = th.climate;
  const heat = c.doing === "heating" ? " heating" : c.doing === "cooling" ? " cooling" : "";
  return html`
    <div class="hm-thermo${heat}">
      <button class="hm-thermo-name" onClick=${() => openSheet(Sheet, { p, w, key })} aria-label=${t("shared.home_controls_of", { name: w.name || th.name })}>
        <${Icon} name="thermometer" size=${16} /><span data-fit="0.8">${w.name || th.name}</span><span class="hm-thermo-mode">${c.mode ?? th.text ?? ""}</span>
      </button>
      <${Stepper} c=${c} onStep=${(by) => live(p, w)("temp_step", key, by * (c.step || 0.5))} />
    </div>`;
}

function keysFor(p, w, kinds) {
  const picked = p.keys(w);
  if (picked.length) return picked;
  const rk = p.roomKey(w);
  const rooms = p.rooms();
  const pool = (rk ? [rooms[rk]].filter(Boolean) : Object.values(rooms)).flatMap(everything);
  return [...new Set(pool)].filter((k) => kinds.includes(p.thing(k)?.kind));
}

function ListHead({ icon, title, sub, children }) {
  return html`
    <div class="hm-list-head">
      <${Icon} name=${icon} size=${18} /><span class="hm-list-title" data-fit="0.8">${title}</span>
      ${sub && html`<span class="hm-list-sub" data-fit="0.8">${sub}</span>`}
      <span class="hm-list-actions">${children}</span>
    </div>`;
}

function Lights({ p, w }) {
  if (!p.ready()) return offline(p);
  const keys = keysFor(p, w, ["light"]);
  if (!keys.length) return html`<${Empty} icon="lightbulb" title=${t("shared.home_no_lights")} hint=${t("shared.home_in_the_editor")} />`;
  const go = live(p, w);
  const lit = keys.filter((k) => p.thing(k)?.on);
  const all = (intent) => keys.forEach((k) => go(intent, k));
  return html`
    <div class="hm-list">
      <${ListHead} icon="lightbulb" title=${w.name || t("shared.home_g_light")} sub=${lit.length ? t("shared.home_n_lit", { n: lit.length }) : t("shared.home_lights_are_off")}>
        ${
          keys.some((k) => p.thing(k)?.assumed)
            ? html`
          <${Button} round icon="lightbulb" text=${t("shared.home_lights_on")} onClick=${() => all("on")} />
          <${Button} round icon="moon" text=${t("shared.home_lights_off")} onClick=${() => all("off")} />`
            : html`<${Button} round icon="power" text=${t(lit.length ? "shared.home_lights_off" : "shared.home_lights_on")} on=${lit.length > 0}
          onClick=${() => (lit.length ? lit : keys).forEach((k) => go(lit.length ? "off" : "on", k))} />`
        }
      <//>
      <div class="hm-list-rows" data-noswipe>${keys.map((k) => html`<${LightRow} key=${k} p=${p} w=${w} k=${k} />`)}</div>
    </div>`;
}

function LightRow({ p, w, k }) {
  const th = useThing(p, k);
  const go = live(p, w);
  const sheet = () => openSheet(Sheet, { p, w, key: k });
  const hold = useHold(() => (th?.assumed ? sheet() : go("toggle", k)), sheet);
  if (!th) return null;
  return html`
    <div class="hm-line${th.on ? " on" : ""}">
      <button class="hm-line-toggle" aria-pressed=${Boolean(th.on)} aria-label=${th.name} ...${hold}>
        <${Icon} name=${th.icon} size=${20} />
      </button>
      ${
        th.level
          ? html`<${Range} compact label=${th.name} value=${th.on ? th.level.value : 0} show=${pct} onSet=${(v) => go("level", k, v)} />`
          : html`<span class="hm-line-name" data-fit="0.8">${th.name}<small>${th.text}</small></span>`
      }
    </div>`;
}

function Covers({ p, w }) {
  if (!p.ready()) return offline(p);
  const keys = keysFor(p, w, ["cover"]);
  if (!keys.length) return html`<${Empty} icon="window" title=${t("shared.home_no_covers")} hint=${t("shared.home_in_the_editor")} />`;
  const go = live(p, w);
  const all = (intent) => keys.forEach((k) => go(intent, k));
  return html`
    <div class="hm-list">
      <${ListHead} icon="window" title=${w.name || t("shared.home_g_cover")}>
        <${Button} round icon="chevron-up" text=${t("shared.home_open_all")} onClick=${() => all("open")} />
        <${Button} round icon="chevron-down" text=${t("shared.home_close_all")} onClick=${() => all("close")} />
      <//>
      <div class="hm-list-rows" data-noswipe>${keys.map((k) => html`<${CoverRow} key=${k} p=${p} w=${w} k=${k} />`)}</div>
    </div>`;
}

function CoverRow({ p, w, k }) {
  const th = useThing(p, k);
  if (!th) return null;
  const go = (intent, value) => live(p, w)(intent, k, value);
  return html`
    <div class="hm-line hm-cover${th.on ? " on" : ""}">
      <button class="hm-line-name" data-fit="0.8" onClick=${() => openSheet(Sheet, { p, w, key: k })}>${th.name}<small>${th.text}</small></button>
      ${th.level && w.slider !== false && html`<${Range} compact label=${th.name} value=${th.level.value} show=${pct} onSet=${(v) => go("level", v)} />`}
      <span class="hm-cover-btns">
        <${Button} round icon="chevron-up" text=${t("shared.home_open")} onClick=${() => go("open")} />
        ${th.stop !== false && html`<${Button} round icon="stop" text=${t("shared.home_stop")} onClick=${() => go("stop")} />`}
        <${Button} round icon="chevron-down" text=${t("shared.home_close")} onClick=${() => go("close")} />
      </span>
    </div>`;
}

function Sensors({ p, w }) {
  if (!p.ready()) return offline(p);
  const keys = keysFor(p, w, ["sensor"]);
  if (!keys.length) return html`<${Empty} icon="chart" title=${t("shared.home_no_sensors")} hint=${t("shared.home_in_the_editor")} />`;
  return html`
    <div class="hm-glance${w.name ? " titled" : ""}" data-noswipe>
      ${w.name && html`<span class="hm-glance-title">${w.name}</span>`}
      ${keys.map((k) => html`<${Glance} key=${k} p=${p} w=${w} k=${k} />`)}
    </div>`;
}

function Glance({ p, w, k }) {
  const th = useThing(p, k);
  if (!th) return null;
  return html`
    <button class="hm-glance-cell${th.alert ? " alert" : ""}${th.on && th.kind !== "sensor" ? " on" : ""}" onClick=${() => openSheet(Sheet, { p, w, key: k })}>
      <${Icon} name=${th.icon} size=${20} />
      <span class="hm-glance-value" data-fit>${th.text}</span>
      <span class="hm-glance-name" data-fit="0.8">${th.name}</span>
    </button>`;
}

function Scenes({ p, w }) {
  const [ran, setRan] = useState(null);
  if (!p.ready()) return offline(p);
  const keys = keysFor(p, w, ["scene"]);
  if (!keys.length) return html`<${Empty} icon="star" title=${t("shared.home_no_scenes")} hint=${t("shared.home_in_the_editor")} />`;
  return html`
    <div class="hm-scenes" data-noswipe>
      ${keys.map((k) => {
        const th = p.thing(k);
        if (!th) return null;
        return html`
          <button key=${k} class="hm-scene${ran === k ? " on" : ""}" onClick=${() => {
            live(p, w)(th.tap && th.tap !== "sheet" ? th.tap : "run", k);
            setRan(k);
            setTimeout(() => setRan(null), 1400);
          }}>
            <${Icon} name=${ran === k ? "check" : th.icon} size=${22} /><span data-fit="0.8">${th.name}</span>
          </button>`;
      })}
    </div>`;
}

function Remote({ p, w }) {
  const key = p.key(w);
  const th = useThing(p, key);
  if (!th?.media) return html`<${Missing} p=${p} picked=${th ? undefined : key} icon="tv" pick=${t("shared.home_pick_a_player")} />`;
  const m = th.media;
  const go = (intent, value) => live(p, w)(intent, key, value);
  const round = (intent, icon, label) => html`<button class="hm-round" aria-label=${label} onClick=${() => go(intent)}><${Icon} name=${icon} size=${22} /></button>`;
  const volume = th.level?.name === "volume" ? th.level : null;
  const sources = th.choices?.find((c) => c.intent === "source");
  return html`
    <div class="hm-remote">
      <div class="hm-remote-head">
        ${
          th.power &&
          (th.assumed
            ? html`<${OnOff} go=${go} />`
            : html`<button class="hm-power${th.on ? " on" : ""}" aria-pressed=${Boolean(th.on)} aria-label=${t(th.on ? "shared.home_turn_off" : "shared.home_turn_on")}
          onClick=${() => go("toggle")}><${Icon} name="power" size=${22} /></button>`)
        }
        <span class="hm-remote-name"><span data-fit="0.8">${w.name || th.name}</span><span class="hm-state" data-fit="0.8">${th.text}</span></span>
        <button class="hm-round" aria-label=${t("shared.home_all_controls")} onClick=${() => openSheet(Sheet, { p, w, key })}><${Icon} name="grid" size=${20} /></button>
      </div>
      <div class="hm-remote-pads">
        <div class="hm-rocker" role="group" aria-label=${t("shared.home_volume")}>
          ${round("volume_up", "plus", t("shared.home_louder"))}
          <span class="hm-rocker-label">${volume ? Math.round(volume.value) : t("shared.home_vol")}</span>
          ${round("volume_down", "minus", t("shared.home_quieter"))}
        </div>
        <div class="hm-remote-mid">
          ${
            m.mute !== false &&
            html`<button class="hm-round${m.muted ? " on" : ""}" aria-pressed=${Boolean(m.muted)} aria-label=${t("shared.home_mute")}
            onClick=${() => go("mute")}><${Icon} name=${m.muted ? "volume-off" : "volume"} size=${22} /></button>`
          }
          <div class="hm-transport">
            ${m.skip !== false && round("previous", "prev", t("shared.home_previous"))}
            ${round("play_pause", m.playing ? "pause" : "play", t(m.playing ? "shared.home_pause" : "shared.home_play"))}
            ${m.skip !== false && round("next", "next", t("shared.home_next"))}
          </div>
        </div>
        ${
          m.tv &&
          html`
          <div class="hm-rocker" role="group" aria-label=${t("shared.home_channel")}>
            ${round("channel_up", "chevron-up", t("shared.home_channel_up"))}
            <span class="hm-rocker-label">${t("shared.home_ch")}</span>
            ${round("channel_down", "chevron-down", t("shared.home_channel_down"))}
          </div>`
        }
      </div>
      ${
        sources?.options.length > 0 &&
        html`
        <div class="hm-inputs">
          ${sources.options.map(
            (o) => html`<button key=${o.value} class="hm-btn${o.value === sources.current ? " on" : ""}"
            aria-pressed=${o.value === sources.current} onClick=${() => go("source", o.value)}>${o.label ?? o.value}</button>`
          )}
        </div>`
      }
    </div>`;
}

function Alarm({ p, w }) {
  const key = p.key(w);
  const th = useThing(p, key);
  if (!th?.alarm) return html`<${Missing} p=${p} picked=${th ? undefined : key} icon="shield" pick=${t("shared.home_pick_an_alarm")} />`;
  const a = th.alarm;
  return html`
    <div class="hm-alarm ${a.level ?? ""}">
      <button class="hm-alarm-state" onClick=${() => openSheet(Sheet, { p, w, key })}>
        <${Icon} name=${a.level === "armed" ? "shield" : a.level === "triggered" ? "siren" : "lock-open"} size=${28} />
        <span><span class="hm-alarm-name" data-fit="0.8">${w.name || th.name}</span><span class="hm-alarm-word" data-fit="0.8">${th.text}</span></span>
      </button>
      <div class="hm-alarm-modes">
        ${(th.commands ?? []).map(
          ([intent, icon, text, on]) => html`<${Button} key=${intent} icon=${icon} text=${text} on=${on}
          onClick=${() => live(p, w)(intent, key)} />`
        )}
      </div>
    </div>`;
}

function Energy({ p, w }) {
  if (!p.ready()) return offline(p);
  const picked = p.keys(w).length > 0;
  const keys = picked ? p.keys(w) : (p.meters?.() ?? []);
  const meters = keys
    .map((k) => [k, p.thing(k)])
    .filter(([, th]) => typeof th?.watts === "number")
    .sort((a, b) => b[1].watts - a[1].watts);
  if (!meters.length) return html`<${Empty} icon="bolt" title=${t("shared.home_no_meters")} hint=${t("shared.home_in_the_editor")} />`;
  const top = Math.max(1, meters[0][1].watts);
  const total = meters.reduce((sum, [, th]) => sum + Math.max(0, th.watts), 0);
  return html`
    <div class="hm-energy">
      <div class="hm-energy-total">
        ${picked && html`<span class="hm-energy-now">${fmt(total, 0)}</span><small>W</small>`}
        <span class="hm-list-sub" data-fit="0.8">${w.name || t("shared.home_power_now")}</span>
      </div>
      <div class="hm-energy-list" data-noswipe>
        ${meters.map(
          ([k, th]) => html`
          <button key=${k} class="hm-energy-item" onClick=${() => openSheet(Sheet, { p, w, key: k })}>
            <span class="hm-energy-name" data-fit="0.8">${th.name}</span><span>${fmt(th.watts, 0)} W</span>
            <span class="hm-bar"><span style=${{ transform: `translateX(${(Math.max(0, th.watts) / top) * 100 - 100}%)` }} /></span>
          </button>`
        )}
      </div>
    </div>`;
}

const CARDS = {
  tile: Tile,
  room: Room,
  home: Home,
  thermostat: Thermostat,
  lights: Lights,
  covers: Covers,
  sensors: Sensors,
  scenes: Scenes,
  remote: Remote,
  alarm: Alarm,
  energy: Energy,
};

function register(p, types) {
  for (const [card, type] of Object.entries(types)) {
    const Card = CARDS[card];
    if (Card) registerWidget(type, ({ w }) => html`<${Card} p=${p} w=${w} />`);
  }
}

window.DashHub.home = { register, open: (p, w, key) => openSheet(Sheet, { p, w, key }), ui: { Range, Button, Choices, Stepper, Swatches, Facts } };

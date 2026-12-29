const { html, hooks, live: state = window.DashHub.state, editing, registerWidget, openSheet, Icon, Empty, TextField, run, t } = window.DashHub;
const { useEffect, useRef, useState } = hooks;

const ICONS = {
  power: "power",
  power_on: "power",
  power_off: "power",
  up: "chevron-up",
  down: "chevron-down",
  left: "chevron-left",
  right: "chevron-right",
  back: "undo",
  home: "home",
  menu: "menu",
  exit: "x",
  info: "info",
  guide: "calendar",
  settings: "settings",
  search: "search",
  volume_up: "plus",
  volume_down: "minus",
  mute: "volume-off",
  channel_up: "chevron-up",
  channel_down: "chevron-down",
  input: "swap",
  play_pause: "play",
  play: "play",
  pause: "pause",
  stop: "stop",
  previous: "prev",
  next: "next",
  rewind: "rewind",
  forward: "forward",
  record: "record",
  subtitles: "subtitles",
  enter: "check",
  delete: "backspace",
};
const GROUPS = {
  volume: ["volume_up", "mute", "volume_down"],
  channels: ["channel_up", "channel_down"],
  playback: ["previous", "rewind", "play_pause", "play", "pause", "stop", "forward", "next", "record"],
  colors: ["red", "green", "yellow", "blue"],
  numbers: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "delete", "0", "enter"],
};
const REPEATS = new Set(["up", "down", "left", "right", "volume_up", "volume_down", "channel_up", "channel_down", "rewind", "forward", "delete"]);
const HOLD = 380;
const SLIP = 12;
const SWIPE = 36;

const device = (id) => state.value.remotes?.devices?.[id || "default"];
const listed = (id, what) => state.value.remotes_lists?.[id || "default"]?.[what] ?? [];
const known = (key) => t(`remotes.key_${key}`) !== `remotes.key_${key}`;
const named = (key) => (known(key) ? t(`remotes.key_${key}`) : key);
const press = (w, id, key) => run(w, "remotes.key", { device: id || "default", key });

// A tap sends one press. A finger that stays repeats it, one at a time: a slow device never gets a queue to work through after the finger is gone.
function useHold(send, repeats) {
  const held = useRef(null);
  const latest = useRef(send);
  latest.current = send;
  const stop = () => {
    const was = held.current;
    held.current = null;
    clearTimeout(was?.timer);
    return was;
  };
  useEffect(() => stop, []);
  const loop = async (me) => {
    me.long = true;
    while (held.current === me) {
      const started = Date.now();
      if ((await latest.current()) === false) break;
      await new Promise((done) => setTimeout(done, Math.max(20, 130 - (Date.now() - started))));
    }
  };
  return {
    onPointerDown: (e) => {
      if (editing.value || (e.button ?? 0) > 0) return;
      const me = (held.current = { x: e.clientX, y: e.clientY });
      if (repeats) me.timer = setTimeout(() => loop(me), HOLD);
    },
    onPointerMove: (e) => {
      const me = held.current;
      if (me && !me.long && Math.hypot(e.clientX - me.x, e.clientY - me.y) > SLIP) stop();
    },
    onPointerUp: () => {
      const me = stop();
      if (me && !me.long) latest.current();
    },
    onPointerCancel: stop,
    onPointerLeave: stop,
    onContextMenu: (e) => e.preventDefault(),
    // A press of Enter or Space, or of a screen reader, has no pointer.
    onClick: (e) => e.detail === 0 && !editing.value && latest.current(),
  };
}

function Key({ w, id, name, icon, text, on, cls = "", label }) {
  const hold = useHold(() => press(w, id, name), REPEATS.has(name));
  const color = GROUPS.colors.includes(name);
  const body =
    text ?? (color ? html`<i class="rmt-ink" />` : /^\d$/.test(name) ? name : ICONS[name] || icon ? html`<${Icon} name=${icon ?? ICONS[name]} size=${24} />` : named(name));
  return html`<button type="button" class=${`rmt-key ${cls}${color ? ` rmt-${name}` : ""}${on ? " on" : ""}`} aria-label=${label ?? named(name)} title=${label ?? named(name)}
    aria-pressed=${on === undefined ? null : Boolean(on)} ...${hold}>${body}</button>`;
}

function Tap({ icon, label, on, cls = "", tap, children }) {
  return html`<button type="button" class=${`rmt-key ${cls}${on ? " on" : ""}`} aria-label=${label} title=${label} aria-pressed=${on === undefined ? null : Boolean(on)}
    onClick=${() => !editing.value && tap()}>${icon && html`<${Icon} name=${icon} size=${22} />`}${children}</button>`;
}

function Nav({ w, id, d }) {
  const has = (k) => d.keys.includes(k);
  return html`<div class="rmt-nav" role="group" aria-label=${t("remotes.widget_pad")}>
    ${["up", "left", "right", "down"].map((k) => has(k) && html`<${Key} key=${k} w=${w} id=${id} name=${k} cls=${`rmt-${k}`} />`)}
    ${has("ok") && html`<${Key} w=${w} id=${id} name="ok" text="OK" cls="rmt-ok" />`}
  </div>`;
}

function Group({ w, id, d, group }) {
  const keys = GROUPS[group].filter((k) => d.keys.includes(k) && !((k === "play" || k === "pause") && d.keys.includes("play_pause")));
  return html`<div class=${`rmt-group rmt-g-${group}`} role="group" aria-label=${t(`remotes.group_${group}`)}>
    ${keys.map(
      (k) => html`<${Key} key=${k} w=${w} id=${id} name=${k} on=${k === "mute" && d.muted !== null ? d.muted : undefined}
      icon=${k === "play_pause" && d.playing ? "pause" : undefined} />`
    )}
  </div>`;
}

function Launch({ w, id, d, show, tap }) {
  const rows = listed(id, show);
  const at = show === "apps" ? d.app : d.source;
  return html`<div class="rmt-list">
    ${rows.map(
      (r) => html`<${Tap} key=${r.id} cls="rmt-row" label=${r.name} on=${at === r.id}
      tap=${() => {
        run(w, show === "apps" ? "remotes.open_app" : "remotes.source", { device: id || "default", [show === "apps" ? "app" : "source"]: r.id });
        tap?.();
      }}>
      <span>${r.name}</span><//>`
    )}
  </div>`;
}

function ListSheet({ w, id, show, close }) {
  const d = device(id);
  return html`<div class="sheet-body rmt-sheet"><h2 class="sheet-title">${t(`remotes.${show}`)}</h2>
    ${d && html`<${Launch} w=${w} id=${id} d=${d} show=${show} tap=${close} />`}</div>`;
}

function KeysSheet({ w, id }) {
  const d = device(id);
  if (!d) return null;
  const main = new Set([...GROUPS.numbers, ...GROUPS.colors, ...GROUPS.volume, ...GROUPS.channels, "power", "up", "down", "left", "right", "ok", "back", "home"]);
  const others = d.keys.filter((k) => !main.has(k));
  return html`<div class="sheet-body rmt-sheet"><h2 class="sheet-title">${d.name}</h2>
    ${d.keys.includes("1") && html`<${Group} w=${w} id=${id} d=${d} group="numbers" />`}
    ${d.keys.includes("red") && html`<${Group} w=${w} id=${id} d=${d} group="colors" />`}
    ${
      others.length > 0 &&
      html`<div class="rmt-list">${others.map(
        (k) => html`<${Key} key=${k} w=${w} id=${id} name=${k} cls="rmt-row"
      text=${html`${ICONS[k] && html`<${Icon} name=${ICONS[k]} size=${20} />`}<span>${named(k)}</span>`} />`
      )}</div>`
    }</div>`;
}

function TextSheet({ w, id, close }) {
  const [text, setText] = useState("");
  const send = async (e) => {
    e.preventDefault();
    if (text && (await run(w, "remotes.text", { device: id || "default", text }))) close();
  };
  return html`<form class="sheet-body rmt-sheet" onSubmit=${send}><h2 class="sheet-title">${t("remotes.type_text")}</h2>
    <${TextField} value=${text} onInput=${setText} label=${t("remotes.text")} placeholder=${t("remotes.text")} maxLength=${500} />
    <button type="submit" class="rmt-key rmt-send" disabled=${!text}>${t("remotes.send")}</button></form>`;
}

const PROBLEMS = { pair: "remotes.pair_again", limited: "remotes.roku_limited", emitter: "remotes.emitter_silent", connecting: "remotes.connecting", off: "remotes.off_or_away" };
const says = (d) => (d.problem ? t(PROBLEMS[d.problem] ?? PROBLEMS.off) : d.title || (d.power === false ? t("remotes.is_off") : ""));

const Missing = () => html`<${Empty} icon="remote" title=${t("remotes.none_yet")} hint=${t("remotes.none_yet_hint")} />`;

function Remote({ w }) {
  const id = w.device || "default";
  const d = device(id);
  if (!d) return Missing();
  const soundId = w.sound || id;
  const sound = device(soundId) ?? d;
  const has = (k) => d.keys.includes(k);
  const listName = (what, at) => listed(id, what).find((x) => x.id === at)?.name;
  const sub = says(d) || listName("apps", d.app) || listName("sources", d.source) || "";
  const apps = w.apps === false ? [] : listed(id, "apps");
  const power = () => {
    // Two devices told to toggle can end up opposite: once the first one says what it is, both get the same order.
    const mode = d.power === null || !d.online ? "toggle" : d.power ? "off" : "on";
    run(w, "remotes.power", { device: id, mode });
    if (w.power && w.power !== id) run(w, "remotes.power", { device: w.power, mode });
  };
  const more = has("1") || has("red") || d.keys.some((k) => !ICONS[k] && !/^\d$/.test(k) && k !== "ok");
  const nav = ["up", "down", "left", "right", "ok"].some(has);
  const play = GROUPS.playback.some(has);
  return html`<div class=${`rmt${d.online ? "" : " away"}`}>
    <header class="rmt-head">
      <span class="rmt-name"><b data-fit="0.8">${d.name}</b>${sub && html`<small>${sub}</small>`}</span>
      ${d.can.includes("text") && html`<${Tap} icon="keyboard" label=${t("remotes.type_text")} tap=${() => openSheet(TextSheet, { w, id })} />`}
      ${more && html`<${Tap} icon="dial" label=${t("remotes.group_numbers")} tap=${() => openSheet(KeysSheet, { w, id })} />`}
      ${(has("power") || d.can.includes("on") || d.can.includes("off")) && html`<${Tap} icon="power" cls="rmt-power" label=${t("remotes.power")} on=${d.power === null ? undefined : d.power} tap=${power} />`}
    </header>
    ${nav && html`<${Nav} w=${w} id=${id} d=${d} />`}
    <div class="rmt-rest">
      <div class="rmt-line">
        ${["back", "home", "menu"].filter(has).map((k) => html`<${Key} key=${k} w=${w} id=${id} name=${k} />`)}
        ${listed(id, "sources").length > 0 ? html`<${Tap} icon="swap" label=${t("remotes.sources")} tap=${() => openSheet(ListSheet, { w, id, show: "sources" })} />` : has("input") && html`<${Key} w=${w} id=${id} name="input" />`}
      </div>
      <div class="rmt-line rmt-sound">
        ${["volume_down", "mute", "volume_up"].filter((k) => sound.keys.includes(k)).map((k) => html`<${Key} key=${k} w=${w} id=${soundId} name=${k} on=${k === "mute" && sound.muted !== null ? sound.muted : undefined} />`)}
        ${sound.volume !== null && html`<span class="rmt-level" aria-label=${t("remotes.volume")}>${Math.round(sound.volume * 100)}</span>`}
      </div>
      ${
        play &&
        html`<div class="rmt-line">${["previous", "rewind", "play_pause", ...(has("play_pause") ? [] : ["play", "pause"]), "forward", "next"].filter(has).map(
          (k) => html`<${Key} key=${k} w=${w} id=${id} name=${k}
        icon=${k === "play_pause" && d.playing ? "pause" : undefined} />`
        )}</div>`
      }
      ${apps.length > 0 && html`<${Tap} icon="app" cls="rmt-apps" label=${t("remotes.apps")} tap=${() => openSheet(ListSheet, { w, id, show: "apps" })}><span>${t("remotes.apps")}</span><//>`}
    </div>
  </div>`;
}

function Touch({ w, id, d }) {
  const at = useRef(null);
  const [dot, setDot] = useState(null);
  const box = useRef(null);
  const busy = useRef(false);
  const go = (key) => {
    if (busy.current || !d.keys.includes(key)) return;
    busy.current = true;
    Promise.resolve(press(w, id, key)).finally(() => {
      busy.current = false;
    });
  };
  const place = (e) => {
    const r = box.current.getBoundingClientRect();
    setDot({ x: e.clientX - r.left, y: e.clientY - r.top });
  };
  return html`<div ref=${box} class="rmt-touch" data-noswipe tabIndex="0" role="application" aria-label=${t("remotes.touch_hint")}
    onPointerDown=${(e) => {
      if (editing.value) return;
      e.currentTarget.setPointerCapture(e.pointerId);
      at.current = { x: e.clientX, y: e.clientY, moved: false };
      place(e);
    }}
    onPointerMove=${(e) => {
      const s = at.current;
      if (!s) return;
      place(e);
      const x = e.clientX - s.x,
        y = e.clientY - s.y;
      if (Math.max(Math.abs(x), Math.abs(y)) < SWIPE) return;
      go(Math.abs(x) > Math.abs(y) ? (x > 0 ? "right" : "left") : y > 0 ? "down" : "up");
      at.current = { x: e.clientX, y: e.clientY, moved: true };
    }}
    onPointerUp=${(e) => {
      const s = at.current;
      at.current = null;
      setDot(null);
      if (s && !s.moved && Math.hypot(e.clientX - s.x, e.clientY - s.y) < SLIP) go("ok");
    }}
    onPointerCancel=${() => {
      at.current = null;
      setDot(null);
    }}
    onKeyDown=${(e) => {
      const key = { ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right", Enter: "ok", Backspace: "back" }[e.key];
      if (key && !editing.value) {
        e.preventDefault();
        go(key);
      }
    }}>
    <span>${d.problem ? says(d) : t("remotes.touch_hint")}</span>${dot && html`<i style=${`transform: translate(${dot.x}px, ${dot.y}px)`} />`}
  </div>`;
}

function Pad({ w }) {
  const id = w.device || "default";
  const d = device(id);
  if (!d) return Missing();
  if (!d.keys.includes("ok")) return html`<${Empty} icon="target" title=${t("remotes.not_offered", { name: d.name })} />`;
  return html`<div class=${`rmt rmt-only${d.online ? "" : " away"}`}>${w.design === "touch" ? html`<${Touch} w=${w} id=${id} d=${d} />` : html`<${Nav} w=${w} id=${id} d=${d} />`}</div>`;
}

function Keys({ w }) {
  const id = w.device || "default";
  const d = device(id);
  const group = GROUPS[w.group] ? w.group : "playback";
  if (!d) return Missing();
  if (!GROUPS[group].some((k) => d.keys.includes(k))) return html`<${Empty} icon="remote" title=${t("remotes.not_offered", { name: d.name })} />`;
  return html`<div class=${`rmt rmt-only${d.online ? "" : " away"}`}><${Group} w=${w} id=${id} d=${d} group=${group} /></div>`;
}

function Launcher({ w }) {
  const id = w.device || "default";
  const d = device(id);
  const show = w.show === "sources" ? "sources" : "apps";
  if (!d) return Missing();
  if (!listed(id, show).length) return html`<${Empty} icon=${show === "apps" ? "app" : "swap"} title=${d.problem ? says(d) : t("remotes.no_list", { name: d.name })} />`;
  return html`<div class=${`rmt rmt-only rmt-scroll${d.online ? "" : " away"}`}><${Launch} w=${w} id=${id} d=${d} show=${show} /></div>`;
}

registerWidget("remotes.remote", Remote);
registerWidget("remotes.pad", Pad);
registerWidget("remotes.keys", Keys);
registerWidget("remotes.launch", Launcher);

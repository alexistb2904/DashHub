const { html, hooks, live: state = window.DashHub.state, editing, registerWidget, openSheet, Empty, Key, TextField, run, t } = window.DashHub;
const { useState, useEffect, useRef } = hooks;
const { Range, Button, Swatches, Choices } = window.DashHub.home.ui;

const LIVE_MS = 2000;
const SEND_MS = 250;
const FIRST = 48;
const pct = (v) => `${Math.round(v * 100)}%`;
const lightsOf = () => state.value.wled?.lights ?? {};
const keysOf = () =>
  Object.keys(lightsOf())
    .filter((k) => k !== "all")
    .sort((a, b) => lightsOf()[a].name.localeCompare(lightsOf()[b].name));
const paint = (colors) => (!colors?.length ? undefined : colors.length === 1 ? colors[0] : `linear-gradient(90deg, ${colors.join(", ")})`);
const says = (s) => (!s.online ? t("wled.offline") : !s.on ? t("wled.off") : s.source || s.preset || s.effect || t("wled.on"));

const inView = (el) => {
  if (!el || document.hidden || el.closest("[inert], [aria-hidden=true]")) return false;
  const r = el.getBoundingClientRect();
  return r.width > 0 && r.right > 0 && r.bottom > 0 && r.left < innerWidth && r.top < innerHeight;
};

// The colors of the LEDs right now, asked for only while this strip is on screen and its effect moves.
function useLive(box, light, moving) {
  const [colors, setColors] = useState(null);
  useEffect(() => {
    setColors(null);
    if (!light || !moving) return undefined;
    const stop = new AbortController();
    let timer;
    const load = async () => {
      let wait = LIVE_MS;
      if (inView(box.current)) {
        try {
          const r = await fetch(`/p/wled/live?light=${encodeURIComponent(light)}`, { signal: stop.signal });
          const got = r.ok ? (await r.json()).colors : null;
          if (!got) wait = LIVE_MS * 15;
          if (!stop.signal.aborted) setColors(got);
        } catch {
          wait = LIVE_MS * 5;
        }
      }
      if (!stop.signal.aborted) timer = setTimeout(load, wait);
    };
    load();
    return () => {
      stop.abort();
      clearTimeout(timer);
    };
  }, [light, moving]);
  return colors;
}

// The strip shows its colors up to its brightness, and a drag along it sets that brightness.
function Strip({ s, light, live, onLevel }) {
  const box = useRef(null);
  const colors = useLive(box, light, Boolean(live && s.on && s.moving && !editing.value));
  const [local, setLocal] = useState(null);
  const sent = useRef(0);
  const drag = useRef(false);
  useEffect(() => {
    if (local === null || drag.current) return undefined;
    const timer = setTimeout(() => setLocal(null), Math.abs(local - s.brightness) < 0.02 ? 0 : 3000);
    return () => clearTimeout(timer);
  }, [local, s.brightness]);
  const level = local ?? s.brightness;
  const set = (v, final) => {
    const next = Math.min(1, Math.max(0.01, v));
    setLocal(next);
    if (!final && Date.now() - sent.current < SEND_MS) return;
    sent.current = Date.now();
    onLevel(Math.round(next * 100));
  };
  const at = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    return (e.clientX - r.left) / r.width;
  };
  const end = (e) => {
    if (!drag.current) return;
    drag.current = false;
    set(at(e), true);
  };
  return html`
    <div class="wled-strip${s.on ? "" : " off"}" ref=${box} role="slider" tabindex="0" data-noswipe aria-label=${t("wled.set_brightness")}
      aria-valuemin="0" aria-valuemax="100" aria-valuenow=${Math.round(level * 100)} aria-valuetext=${s.on ? pct(level) : t("wled.off")}
      onPointerDown=${(e) => {
        if (editing.value || !s.online) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        drag.current = true;
        setLocal(at(e));
      }}
      onPointerMove=${(e) => drag.current && set(at(e))} onPointerUp=${end}
      onPointerCancel=${() => {
        drag.current = false;
        setLocal(null);
      }}
      onKeyDown=${(e) => {
        const step = { ArrowUp: 0.05, ArrowRight: 0.05, ArrowDown: -0.05, ArrowLeft: -0.05 }[e.key];
        if (step && !editing.value) {
          e.preventDefault();
          set(level + step, true);
        }
      }}>
      <span class="wled-lit" style=${{ background: paint(colors ?? s.look) }}></span>
      <span class="wled-dark" style=${{ transform: `scaleX(${s.on || local !== null ? 1 - level : 1})` }}></span>
      <span class="wled-leds"></span>
    </div>`;
}

function Scene({ p, on, onPress }) {
  return html`
    <button class="wled-scene${on ? " on" : ""}" aria-pressed=${on} onClick=${onPress}>
      <span class="wled-dot" style=${{ background: paint(p.look) }}></span><span class="wled-name">${p.name}</span>
    </button>`;
}

const doer =
  (w, light, segment = "") =>
  (what, params) =>
    !editing.value && run(w, `wled.${what}`, { light, ...(segment ? { segment } : {}), ...params });

// ---- Everything about one light ----

function Colors({ s, go }) {
  const [[hue, sat], setHue] = useState([30, 100]);
  const pick = (h, v, final) => {
    setHue([h, v]);
    if (final) go("color", { color: hex(h, v / 100) });
  };
  return html`
    ${
      s.colors &&
      html`
      <${Swatches} onPick=${(color) => go("color", { color })} />
      <div class="wled-hues" style=${{ "--hue": `hsl(${hue} 100% 50%)` }}>
        <input class="wled-hue" type="range" min="0" max="359" value=${hue} aria-label=${t("wled.hue")}
          onInput=${(e) => pick(Number(e.currentTarget.value), sat)} onChange=${(e) => pick(Number(e.currentTarget.value), sat, true)} />
        <input class="wled-hue pale" type="range" min="0" max="100" value=${sat} aria-label=${t("wled.saturation")}
          onInput=${(e) => pick(hue, Number(e.currentTarget.value))} onChange=${(e) => pick(hue, Number(e.currentTarget.value), true)} />
      </div>`
    }
    ${
      s.whites &&
      html`<${Range} label=${t("wled.kelvin")} value=${2700} min=${2000} max=${6500} step=${100} show=${(v) => `${v} K`}
      onSet=${(kelvin) => go("white", { kelvin })} />`
    }`;
}

function hex(h, s) {
  const part = (n) => {
    const k = (n + h / 60) % 6;
    return Math.round((1 - s * Math.max(0, Math.min(k, 4 - k, 1))) * 255)
      .toString(16)
      .padStart(2, "0");
  };
  return `#${part(5)}${part(3)}${part(1)}`;
}

function Picks({ items, current, onPick }) {
  const [find, setFind] = useState("");
  const [all, setAll] = useState(false);
  if (!items) return html`<p class="wled-hint">${t("wled.loading")}</p>`;
  const word = find.trim().toLowerCase();
  const found = items.filter((i) => i.label.toLowerCase().includes(word));
  const shown = all ? found : found.slice(0, FIRST);
  return html`
    <${TextField} class="wled-find" value=${find} onInput=${setFind} placeholder=${t("wled.search")} label=${t("wled.search")} />
    <div class="wled-picks">
      ${shown.map(
        (i) => html`
        <button key=${i.value} class="wled-pick${i.value === current ? " on" : ""}" aria-pressed=${i.value === current} onClick=${() => onPick(i.value)}>
          ${i.look?.length > 0 && !i.look[0].startsWith("c") && html`<span class="wled-bar" style=${{ background: paint(i.look) }}></span>`}
          <span class="wled-name">${i.label}</span>
        </button>`
      )}
    </div>
    ${found.length > shown.length && html`<${Button} wide text=${t("wled.show_all", { n: found.length })} onClick=${() => setAll(true)} />`}
    ${!found.length && html`<p class="wled-hint">${t("wled.nothing_found")}</p>`}`;
}

function Effects({ s, light, go }) {
  const [effects, setEffects] = useState(null);
  const [palettes, setPalettes] = useState(null);
  const [tab, setTab] = useState("effects");
  useEffect(() => {
    let alive = true;
    const list = (what, set) =>
      fetch(`/p/wled/${what}?light=${encodeURIComponent(light)}`)
        .then((r) => (r.ok ? r.json() : []))
        .catch(() => [])
        .then((x) => alive && set(x));
    list("effects", setEffects).then(() => alive && list("palettes", setPalettes));
    return () => {
      alive = false;
    };
  }, [light]);
  const now = effects?.find((e) => e.value === String(s.fx));
  const slide = (name, key, usual) =>
    now?.[key] &&
    html`<${Range} label=${now[key] === "!" ? usual : now[key]} value=${Math.round(s[key] * 100)}
    show=${(v) => `${v}%`} onSet=${(v) => go("tune", { [name]: v })} />`;
  return html`
    ${slide("speed", "speed", t("wled.speed"))}
    ${slide("intensity", "intensity", t("wled.intensity"))}
    <${Choices} title=${now?.label ?? ""} current=${tab} onPick=${setTab}
      options=${[
        { value: "effects", label: t("wled.effects") },
        { value: "palettes", label: t("wled.palettes") },
      ]} />
    ${
      tab === "effects"
        ? html`<${Picks} key="e" items=${effects} current=${String(s.fx)} onPick=${(effect) => go("effect", { effect })} />`
        : html`${now && !now.palette && html`<p class="wled-hint">${t("wled.no_palette_here")}</p>`}
        <${Picks} key="p" items=${palettes} current=${String(s.pal)} onPick=${(palette) => go("palette", { palette })} />`
    }`;
}

function More({ s, go }) {
  return html`
    <${Choices} title=${t("wled.nightlight")} current=${s.nightlight ? s.minutes : null}
      options=${[5, 15, 30, 60, 90].map((n) => ({ value: n, label: t("wled.n_minutes", { n }) }))} onPick=${(minutes) => go("nightlight", { minutes, mode: "on" })} />
    <p class="wled-hint">${t("wled.nightlight_help")}</p>
    ${s.nightlight && html`<${Button} wide icon="moon" on text=${t("wled.stop_nightlight")} onClick=${() => go("nightlight", { mode: "off" })} />`}
    <${Button} wide icon="refresh" on=${s.sync} text=${t(s.sync ? "wled.sync_is_on" : "wled.sync_is_off")} onClick=${() => go("sync", { mode: s.sync ? "off" : "on" })} />
    <p class="wled-hint">${t("wled.sync_help")}</p>`;
}

function Sheet({ w, light }) {
  const s = lightsOf()[light];
  const scenes = state.value.wled_presets?.[light] ?? [];
  const parts = state.value.wled_segments?.[light] ?? {};
  const [segment, setSegment] = useState("");
  const [tab, setTab] = useState(scenes.length ? "presets" : "color");
  if (!s) return html`<div class="sheet-body"><h2 class="sheet-title">${t("wled.offline")}</h2></div>`;
  const part = parts[segment];
  const go = doer(w, light, part ? segment : "");
  const whole = doer(w, light);
  const shown = part ? { ...s, ...part, on: s.on && part.on } : s;
  const tabs = [
    ["presets", "wled.presets"],
    ["color", "wled.color"],
    ["effects", "wled.effects"],
    ["more", "wled.more"],
  ].filter(([k]) => k !== "presets" || scenes.length);
  return html`
    <div class="sheet-body hm-sheet">
      <h2 class="sheet-title">${s.name}</h2>
      <p class="sheet-sub">${says(shown)}</p>
      <div class="hm-controls">
        <div class="wled-main">
          <${Strip} s=${shown} light=${part ? "" : light} live=${w.live !== false} onLevel=${(percent) => go("set_brightness", { percent })} />
          <${Button} round icon="power" on=${shown.on} label=${t(shown.on ? "wled.turn_off" : "wled.turn_on")}
            onClick=${() => (part ? whole("segment", { segment, mode: part.on ? "off" : "on" }) : go("power", { mode: s.on ? "off" : "on" }))} />
        </div>
        ${
          Object.keys(parts).length > 1 &&
          html`<${Choices} title=${t("wled.segment")} current=${part ? segment : ""} onPick=${setSegment}
          options=${[{ value: "", label: t("wled.whole_light") }, ...Object.entries(parts).map(([value, p]) => ({ value, label: p.name }))]} />`
        }
        <div class="wled-tabs" role="tablist">
          ${tabs.map(([k, label]) => html`<button key=${k} role="tab" aria-selected=${tab === k} class=${tab === k ? "on" : ""} onClick=${() => setTab(k)}>${t(label)}</button>`)}
        </div>
        ${
          tab === "presets" &&
          html`<div class="wled-scenes">
          ${scenes.map((p) => html`<${Scene} key=${p.id} p=${p} on=${Boolean(s.playing?.[p.id])} onPress=${() => whole("preset", { preset: p.id })} />`)}</div>`
        }
        ${tab === "color" && html`<${Colors} s=${s} go=${go} />`}
        ${tab === "effects" && html`<${Effects} s=${shown} light=${light} go=${go} />`}
        ${tab === "more" && html`<${More} s=${s} go=${whole} />`}
      </div>
    </div>`;
}

// ---- Tiles ----

function None() {
  return html`<${Empty} icon="palette" title=${t("wled.no_light")} hint=${t("wled.no_light_hint")} />`;
}

function Small({ on, name, says, look, ...presses }) {
  return html`
    <div class="wled-small">
      <${Key} class="wled-key" active=${on} label=${`${name}, ${says}`} ...${presses}>
        <span class="wled-bar" style=${{ background: on ? paint(look) : undefined }}></span>
        <span class="wled-name">${name}</span>
      <//>
    </div>`;
}

function One({ w }) {
  const keys = keysOf();
  const light = w.light || keys[0];
  const s = lightsOf()[light];
  if (!s) return html`<${None} />`;
  const scenes = w.presets === false ? [] : (state.value.wled_presets?.[light] ?? []);
  const go = doer(w, light);
  const open = () => !editing.value && openSheet(Sheet, { w, light });
  const name = w.title || s.name;
  const flip = () => go("power", { mode: s.on ? "off" : "on" });
  return html`
    <div class="wled${s.online ? "" : " away"}">
      <div class="wled-head">
        <button class="wled-title" onClick=${open}><span class="wled-name">${name}</span><span class="wled-sub">${says(s)}</span></button>
        <span class="wled-pct" data-fit="0.8">${s.on ? pct(s.brightness) : ""}</span>
        <${Button} round icon="power" on=${s.on} label=${`${name}, ${t(s.on ? "wled.turn_off" : "wled.turn_on")}`} onClick=${flip} />
      </div>
      <${Strip} s=${s} light=${light} live=${w.live !== false} onLevel=${(percent) => go("set_brightness", { percent })} />
      ${
        scenes.length > 0 &&
        html`<div class="wled-scenes">
        ${scenes.map((p) => html`<${Scene} key=${p.id} p=${p} on=${Boolean(s.playing?.[p.id])} onPress=${() => go("preset", { preset: p.id })} />`)}</div>`
      }
    </div>
    <${Small} on=${s.on} name=${name} says=${says(s)} look=${s.look} onPress=${flip} onHold=${open} />`;
}

const picked = (v) => (Array.isArray(v) ? v : []).map((x) => String(x?.value ?? x));

function List({ w }) {
  const every = lightsOf();
  const chosen = picked(w.lights);
  const keys = (chosen.length ? chosen : keysOf()).filter((k) => every[k]);
  if (!keys.length) return html`<${None} />`;
  const lit = keys.filter((k) => every[k].on);
  const flip = (light) => doer(w, light)("power", { mode: every[light].on ? "off" : "on" });
  const title = w.title || t("wled.lights");
  const all = () => (lit.length ? lit : keys.filter((k) => every[k].online)).forEach((k) => !editing.value && flip(k));
  return html`
    <div class="wled">
      <div class="wled-head">
        <span class="wled-title"><span class="wled-name">${title}</span>
          <span class="wled-sub">${lit.length ? t("wled.n_on", { n: lit.length }) : t("wled.all_off")}</span></span>
        <${Button} round icon="power" on=${lit.length > 0} label=${t(lit.length ? "wled.turn_all_off" : "wled.turn_all_on")} onClick=${all} />
      </div>
      <ul class="wled-rows" data-noswipe>
        ${keys.map((k) => {
          const s = every[k];
          return html`
            <li class="wled-row${s.on ? " on" : ""}" key=${k}>
              <button class="wled-title" onClick=${() => !editing.value && openSheet(Sheet, { w, light: k })}>
                <span class="wled-line"><span class="wled-name">${s.name}</span><span class="wled-sub">${says(s)}</span></span>
                <span class="wled-bar"><span style=${{ background: paint(s.look), transform: `scaleX(${s.brightness})` }}></span></span>
              </button>
              <button class="wled-switch" role="switch" aria-checked=${s.on} aria-label=${s.name} disabled=${!s.online} onClick=${() => flip(k)}></button>
            </li>`;
        })}
      </ul>
    </div>
    <${Small} on=${lit.length > 0} name=${title} says=${t(lit.length ? "wled.n_on" : "wled.all_off", { n: lit.length })} look=${lit.map((k) => every[k].look[every[k].look.length >> 1]).filter(Boolean)}
      onPress=${all} />`;
}

registerWidget("wled.strip", One);
registerWidget("wled.lights", List);

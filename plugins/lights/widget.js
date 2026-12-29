const { html, hooks, live: state = window.DashHub.state, editing, registerWidget, openSheet, Empty, Icon, Key, run, t } = window.DashHub;
const { Range, Button, Swatches, Choices } = window.DashHub.home.ui;
const { useState, useEffect, useRef } = hooks;

const ALL = "all";
const SEND_MS = 250;
const lights = () => state.value.lights ?? {};
const nameOf = (s, light) => s.groups?.[light] ?? s.names?.[light] ?? light;
const paint = (colors) => (!colors?.length ? undefined : colors.length === 1 ? colors[0] : `linear-gradient(90deg, ${colors.join(", ")})`);
const lit = (s, light) => (s.on?.[light] ? (paint(s.looks?.[light]) ?? "var(--accent)") : undefined);
const doer = (w, light) => (what, params) => !editing.value && run(w, `lights.${what}`, { light, ...params });
const says = (s, light) => {
  if (s.on?.[light] === null || s.on?.[light] === undefined) return t("lights.offline");
  return s.on[light] ? `${Math.round((s.brightness?.[light] ?? 0) * 100)}%` : t("lights.off");
};
const target = (s, w) => w.light || ALL;
const known = (s, light) => light in (s.on ?? {});
const unit = (n) => Math.min(1, Math.max(0, n));

function hex([h, s, v]) {
  const f = (n) => {
    const k = (n + h / 60) % 6;
    return Math.round((v - v * s * Math.max(0, Math.min(k, 4 - k, 1))) * 255)
      .toString(16)
      .padStart(2, "0");
  };
  return `#${f(5)}${f(3)}${f(1)}`;
}

function Picker({ onPick }) {
  const [hsv, setHsv] = useState([30, 0.9, 1]);
  const [h, s, v] = hsv;
  const at = (e) => {
    const r = e.currentTarget.getBoundingClientRect();
    return [h, unit((e.clientX - r.left) / r.width), 1 - unit((e.clientY - r.top) / r.height)];
  };
  const move = (next) => {
    setHsv(next);
    onPick(hex(next));
  };
  return html`
    <div class="lt-picker">
      <div class="lt-area" role="slider" tabindex="0" aria-label=${t("lights.color")} aria-valuetext=${hex(hsv)} style=${{ "--hue": `hsl(${h} 100% 50%)` }}
        onPointerDown=${(e) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          setHsv(at(e));
        }}
        onPointerMove=${(e) => e.buttons === 1 && setHsv(at(e))}
        onPointerUp=${(e) => move(at(e))}
        onKeyDown=${(e) => {
          const d = { ArrowRight: [0.02, 0], ArrowLeft: [-0.02, 0], ArrowUp: [0, 0.02], ArrowDown: [0, -0.02] }[e.key];
          if (d) {
            e.preventDefault();
            move([h, unit(s + d[0]), unit(v + d[1])]);
          }
        }}>
        <span class="lt-dot" style=${{ left: `${s * 100}%`, top: `${(1 - v) * 100}%`, background: hex(hsv) }}></span>
      </div>
      <input class="lt-hue" type="range" min="0" max="359" step="1" value=${h} aria-label=${t("lights.color")}
        onInput=${(e) => setHsv([Number(e.currentTarget.value), s, v])}
        onChange=${(e) => move([Number(e.currentTarget.value), s, v])} />
    </div>`;
}

const picked = (v) => (Array.isArray(v) ? v : []).map((x) => String(x?.value ?? x));

function useList(url) {
  const [items, setItems] = useState(null);
  useEffect(() => {
    let alive = true;
    setItems(null);
    fetch(url)
      .then((r) => (r.ok ? r.json() : []))
      .catch(() => [])
      .then((x) => alive && setItems(x));
    return () => {
      alive = false;
    };
  }, [url]);
  return items;
}

const useEffects = (s, light) => useList(`/p/lights/effects?light=${encodeURIComponent(light)}&n=${Object.keys(s.names ?? {}).length}`);

function Fx({ e, on, onPress }) {
  return html`
    <button class="lt-fx${on ? " on" : ""}" aria-pressed=${on} onClick=${onPress}>
      ${e.look ? html`<span class="lt-chip" style=${{ background: paint(e.look) }}></span>` : html`<${Icon} name=${e.icon} size=${18} />`}
      <span class="lt-name">${e.label}</span>
    </button>`;
}

function Level({ s, light, onLevel }) {
  const real = s.on?.[light] ? (s.brightness?.[light] ?? 0) : 0;
  const [local, setLocal] = useState(null);
  const drag = useRef(false);
  const sent = useRef(0);
  useEffect(() => {
    if (local === null || drag.current) return undefined;
    const timer = setTimeout(() => setLocal(null), Math.abs(local - real) < 0.02 ? 0 : 3000);
    return () => clearTimeout(timer);
  }, [local, real]);
  const level = local ?? real;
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
  return html`
    <div class="lt-level" role="slider" tabindex="0" data-noswipe aria-label=${t("lights.percent")} aria-valuemin="0" aria-valuemax="100"
      aria-valuenow=${Math.round(level * 100)} aria-valuetext=${`${Math.round(level * 100)}%`}
      onPointerDown=${(e) => {
        if (editing.value) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        drag.current = true;
        setLocal(at(e));
      }}
      onPointerMove=${(e) => drag.current && set(at(e))}
      onPointerUp=${(e) => {
        if (!drag.current) return;
        drag.current = false;
        set(at(e), true);
      }}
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
      <span class="lt-lit" style=${{ background: paint(s.looks?.[light]) }}></span>
      <span class="lt-dark" style=${{ transform: `scaleX(${1 - level})` }}></span>
    </div>`;
}

function Whites({ go, kind }) {
  if (kind === "warm") return html`<${Button} text=${t("lights.warm_white")} icon="sun" onClick=${() => go("white", { kelvin: 2700 })} />`;
  return html`<${Range} label=${t("lights.kelvin")} value=${2700} min=${2200} max=${6500} step=${100} show=${(v) => `${v} K`} onSet=${(kelvin) => go("white", { kelvin })} />`;
}

function Effects({ s, w, light, only, speed, bare }) {
  const items = useEffects(s, light);
  if (!items) return html`<p class="lt-hint">${t("lights.loading")}</p>`;
  const go = doer(w, light);
  const playing = s.playing?.[light] ?? {};
  const shown = only?.length ? items.filter((e) => only.includes(e.value)) : items.filter((e) => !bare || e.value !== "stop");
  const groups = [...new Set(shown.map((e) => e.group ?? ""))];
  return groups.map(
    (g) => html`
    <div class="lt-part" key=${g} role="group" aria-label=${g || undefined}>
      ${g && !(bare && groups.length === 1) && html`<span class="lt-brand">${g}</span>`}
      <div class="lt-grid">
        ${shown
          .filter((e) => (e.group ?? "") === g)
          .map(
            (e) => html`<${Fx} key=${e.value} e=${e} on=${Boolean(playing[e.value])}
          onPress=${() => go("effect", { effect: playing[e.value] ? "stop" : e.value, speed })} />`
          )}
      </div>
    </div>`
  );
}

function Follow({ s, w, light }) {
  const items = useList(`/p/lights/sources?light=${encodeURIComponent(light)}`);
  if (!items) return html`<p class="lt-hint">${t("lights.loading")}</p>`;
  const now = s.following?.[light] ?? {};
  const go = doer(w, light);
  return html`
    <div class="lt-grid">
      ${items.map(
        (e) => html`<${Fx} key=${e.value} e=${e} on=${e.value === "off" ? !Object.keys(now).length : Boolean(now[e.value])}
        onPress=${() => go("follow", now[e.value] ? { source: "off" } : (e.params ?? { source: e.value }))} />`
      )}
    </div>
    <p class="lt-hint">${t("lights.follow_help")}</p>`;
}

function Name({ s, w, light }) {
  const [draft, setDraft] = useState(null);
  const save = () => {
    doer(w, light)("rename", { name: draft });
    setDraft(null);
  };
  if (draft === null) {
    return html`<div class="lt-main">
      <h2 class="sheet-title">${nameOf(s, light)}</h2>
      ${light in (s.names ?? {}) && html`<${Button} round icon="edit" label=${t("lights.rename")} onClick=${() => setDraft(s.names[light])} />`}
    </div>`;
  }
  return html`<form class="lt-main" onSubmit=${(e) => {
    e.preventDefault();
    save();
  }}>
    <input class="lt-input" value=${draft} maxlength="60" aria-label=${t("lights.new_name")} ref=${(el) => el && !el.dataset.ready && ((el.dataset.ready = "1"), el.focus())}
      onInput=${(e) => setDraft(e.currentTarget.value)} onKeyDown=${(e) => e.key === "Escape" && (e.stopPropagation(), setDraft(null))} />
    <${Button} round icon="check" label=${t("lights.rename")} onClick=${save} />
  </form>`;
}

function Sheet({ w, light, start }) {
  const s = lights();
  const on = s.on?.[light];
  const [tab, setTab] = useState(start ?? "color");
  const [speed, setSpeed] = useState(w.speed ?? "normal");
  const go = doer(w, light);
  return html`
    <div class="sheet-body hm-sheet">
      <${Name} s=${s} w=${w} light=${light} />
      <p class="sheet-sub">${s.brands?.[light] ?? says(s, light)}</p>
      <div class="hm-controls">
        <div class="lt-main">
          <${Level} s=${s} light=${light} onLevel=${(percent) => go("set_brightness", { percent })} />
          <${Button} round icon="power" on=${on} label=${t(on ? "lights.turn_off" : "lights.turn_on")} onClick=${() => go("light", { mode: on ? "off" : "on" })} />
        </div>
        <div class="lt-tabs" role="tablist">
          ${[
            ["color", "lights.color"],
            ["effects", "lights.effects"],
            ["follow", "lights.follow_tab"],
          ].map(
            ([k, label]) => html`
            <button key=${k} role="tab" aria-selected=${tab === k} class=${tab === k ? "on" : ""} onClick=${() => setTab(k)}>${t(label)}</button>`
          )}
        </div>
        ${
          tab === "color" &&
          s.colors?.[light] &&
          html`<${Swatches} onPick=${(color) => go("color", { color })} />
          <${Picker} onPick=${(color) => go("color", { color })} />`
        }
        ${tab === "color" && s.whites?.[light] && html`<${Whites} go=${go} kind=${s.whites[light]} />`}
        ${tab === "color" && !s.colors?.[light] && !s.whites?.[light] && html`<p class="lt-hint">${t("lights.only_dims")}</p>`}
        ${
          tab === "effects" &&
          html`
          <${Choices} title=${t("lights.speed")} current=${speed} onPick=${setSpeed}
            options=${["slow", "normal", "fast"].map((value) => ({ value, label: t(`lights.${value}`) }))} />
          <${Effects} s=${s} w=${w} light=${light} speed=${speed} />`
        }
        ${tab === "follow" && html`<${Follow} s=${s} w=${w} light=${light} />`}
      </div>
    </div>`;
}

// ---- Tiles ----

function None() {
  return html`<${Empty} icon="lightbulb" title=${t("lights.none")} hint=${t("lights.none_hint")} />`;
}

function Head({ s, w, light, title, start }) {
  const on = Boolean(s.on?.[light]);
  const name = title || w.title || nameOf(s, light);
  return html`
    <div class="lt-head">
      <button class="lt-title" onClick=${() => !editing.value && openSheet(Sheet, { w, light, start })}>
        <span class="lt-name">${name}</span><span class="lt-brand">${says(s, light)}</span>
      </button>
      <${Button} round icon="power" on=${on} label=${`${name}, ${t(on ? "lights.turn_off" : "lights.turn_on")}`} onClick=${() => doer(w, light)("light", { mode: on ? "off" : "on" })} />
    </div>`;
}

function Small({ s, w, light, icon, start, tap }) {
  const name = w.title || nameOf(s, light);
  const open = () => !editing.value && openSheet(Sheet, { w, light, start });
  return html`
    <div class="lt-small">
      <${Key} class="lt-key" active=${Boolean(s.on?.[light])} label=${`${name}, ${says(s, light)}`} onPress=${tap ?? open} onHold=${open}>
        ${icon ? html`<${Icon} name=${icon} size=${24} />` : html`<span class="lt-bar" style=${{ background: lit(s, light) }}></span>`}
        <span class="lt-name">${name}</span>
      <//>
    </div>`;
}

function One({ w }) {
  const s = lights();
  const light = target(s, w);
  if (!known(s, light)) return html`<${None} />`;
  const go = doer(w, light);
  return html`
    <div class="lt">
      <${Head} s=${s} w=${w} light=${light} />
      <${Level} s=${s} light=${light} onLevel=${(percent) => go("set_brightness", { percent })} />
      ${s.colors?.[light] && html`<div class="lt-quick" data-noswipe><${Swatches} row onPick=${(color) => go("color", { color })} /></div>`}
    </div>
    <${Small} s=${s} w=${w} light=${light} tap=${() => go("light", { mode: s.on?.[light] ? "off" : "on" })} />`;
}

function Color({ w }) {
  const s = lights();
  const light = target(s, w);
  if (!known(s, light)) return html`<${None} />`;
  const go = doer(w, light);
  if (!s.colors?.[light] && !s.whites?.[light]) return html`<${Empty} icon="palette" title=${nameOf(s, light)} hint=${t("lights.only_dims")} />`;
  return html`
    <div class="lt lt-colors">
      <${Head} s=${s} w=${w} light=${light} />
      <div class="lt-scroll" data-noswipe>
        ${
          s.colors?.[light] &&
          html`<div class="lt-pick"><${Picker} onPick=${(color) => go("color", { color })} /></div>
          <${Swatches} onPick=${(color) => go("color", { color })} />`
        }
        ${s.whites?.[light] && html`<${Whites} go=${go} kind=${s.whites[light]} />`}
      </div>
    </div>
    <${Small} s=${s} w=${w} light=${light} icon="palette" />`;
}

function EffectsTile({ w }) {
  const s = lights();
  const light = target(s, w);
  if (!known(s, light)) return html`<${None} />`;
  return html`
    <div class="lt">
      <${Head} s=${s} w=${w} light=${light} start="effects" />
      <div class="lt-scroll" data-noswipe><${Effects} s=${s} w=${w} light=${light} only=${picked(w.effects)} speed=${w.speed ?? "normal"} bare /></div>
    </div>
    <${Small} s=${s} w=${w} light=${light} icon="sparkle" start="effects" />`;
}

function Profiles({ w }) {
  const s = lights();
  const items = useList(`/p/lights/profiles?n=${Object.values(s.brands ?? {}).filter((b) => b === "OpenRGB").length}`);
  if (items && !items.length) return html`<${Empty} icon="layers" title=${t("lights.no_profiles")} hint=${t("lights.profile_help")} />`;
  return html`
    <div class="lt lt-profiles">
      <span class="lt-title"><span class="lt-name">${w.title || t("lights.profiles_widget")}</span></span>
      <div class="lt-scroll" data-noswipe><div class="lt-grid">
        ${(items ?? []).map(
          (p) => html`<${Fx} key=${p.value} e=${{ ...p, icon: "layers" }} on=${s.profile === p.value}
          onPress=${() => !editing.value && run(w, "lights.openrgb_profile", { profile: p.value })} />`
        )}
      </div></div>
    </div>`;
}

function List({ w }) {
  const s = lights();
  const names = s.names ?? {};
  const chosen = picked(w.lights);
  const keys = chosen.length ? chosen : Object.keys(names).sort((a, b) => names[a].localeCompare(names[b]));
  if (!keys.length) return html`<${None} />`;
  const on = keys.filter((k) => s.on?.[k]);
  const title = w.title || t("lights.name");
  const all = () => (on.length ? on : keys.filter((k) => s.on?.[k] === false)).forEach((k) => doer(w, k)("light", { mode: on.length ? "off" : "on" }));
  return html`
    <div class="lt">
      <div class="lt-head">
        <span class="lt-title"><span class="lt-name">${title}</span><span class="lt-brand">${on.length ? t("lights.n_on", { n: on.length }) : t("lights.all_are_off")}</span></span>
        <${Button} round icon="power" on=${on.length > 0} label=${t(on.length ? "lights.all_off" : "lights.all_on")} onClick=${all} />
      </div>
      <ul class="lt-rows" data-noswipe>
        ${keys.map(
          (k) => html`
          <li class="lt-row" key=${k}>
            <button class="lt-open" onClick=${() => !editing.value && openSheet(Sheet, { w, light: k })}>
              <span class="lt-swatch" aria-hidden="true" style=${{ background: lit(s, k) }}></span>
              <span class="lt-text"><span class="lt-name">${names[k] ?? k}</span><span class="lt-brand">${s.brands?.[k] ?? ""}</span></span>
            </button>
            <button class=${`lt-switch${s.on?.[k] ? " on" : ""}`} role="switch" aria-checked=${Boolean(s.on?.[k])} aria-label=${names[k] ?? k}
              disabled=${s.on?.[k] === null || s.on?.[k] === undefined} onClick=${() => doer(w, k)("light", { mode: "toggle" })}></button>
          </li>`
        )}
      </ul>
    </div>`;
}

registerWidget("lights.light", One);
registerWidget("lights.list", List);
registerWidget("lights.color", Color);
registerWidget("lights.effects", EffectsTile);
registerWidget("lights.profiles", Profiles);

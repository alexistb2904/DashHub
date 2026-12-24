const { html, hooks, live: state = window.DashHub.state, editing, registerWidget, openSheet, Empty, run, t } = window.DashHub;
const { Range, Button, Swatches } = window.DashHub.home.ui;

const unit = (n) => Math.min(1, Math.max(0, n));

function hex([h, s, v]) {
  const f = (n) => {
    const k = (n + h / 60) % 6;
    return Math.round((v - v * s * Math.max(0, Math.min(k, 4 - k, 1))) * 255).toString(16).padStart(2, "0");
  };
  return `#${f(5)}${f(3)}${f(1)}`;
}

function Picker({ onPick }) {
  const [hsv, setHsv] = hooks.useState([30, 0.9, 1]);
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
        onPointerDown=${(e) => { e.currentTarget.setPointerCapture(e.pointerId); setHsv(at(e)); }}
        onPointerMove=${(e) => e.buttons === 1 && setHsv(at(e))}
        onPointerUp=${(e) => move(at(e))}
        onKeyDown=${(e) => {
          const d = { ArrowRight: [0.02, 0], ArrowLeft: [-0.02, 0], ArrowUp: [0, 0.02], ArrowDown: [0, -0.02] }[e.key];
          if (d) { e.preventDefault(); move([h, unit(s + d[0]), unit(v + d[1])]); }
        }}>
        <span class="lt-dot" style=${{ left: `${s * 100}%`, top: `${(1 - v) * 100}%`, background: hex(hsv) }}></span>
      </div>
      <input class="lt-hue" type="range" min="0" max="359" step="1" value=${h} aria-label=${t("lights.color")}
        onInput=${(e) => setHsv([Number(e.currentTarget.value), s, v])}
        onChange=${(e) => move([Number(e.currentTarget.value), s, v])} />
    </div>`;
}

const picked = (v) => (Array.isArray(v) ? v : []).map((x) => String(x?.value ?? x));

function Sheet({ w, light }) {
  const s = state.value.lights ?? {};
  const on = s.on?.[light];
  const go = (what, params) => run(w, `lights.${what}`, { light, ...params });
  return html`
    <div class="sheet-body hm-sheet">
      <h2 class="sheet-title">${s.names?.[light] ?? light}</h2>
      <p class="sheet-sub">${s.brands?.[light] ?? ""}</p>
      <div class="hm-controls">
        <${Button} wide icon="power" text=${t(on ? "lights.turn_off" : "lights.turn_on")} on=${on} onClick=${() => go("light", { mode: on ? "off" : "on" })} />
        <${Range} label=${t("lights.percent")} value=${Math.round((s.brightness?.[light] ?? 0) * 100)} min=${1} max=${100}
          show=${(v) => `${v}%`} onSet=${(percent) => go("set_brightness", { percent })} />
        ${s.whites?.[light] && html`<${Range} label=${t("lights.kelvin")} value=${2700} min=${2200} max=${6500} step=${100}
          show=${(v) => `${v} K`} onSet=${(kelvin) => go("white", { kelvin })} />`}
        ${s.colors?.[light] && html`<${Swatches} onPick=${(color) => go("color", { color })} />
          <${Picker} onPick=${(color) => go("color", { color })} />`}
      </div>
    </div>`;
}

function List({ w }) {
  const s = state.value.lights ?? {};
  const names = s.names ?? {};
  const keys = picked(w.lights).length ? picked(w.lights) : Object.keys(names);
  const go = (light) => !editing.value && run(w, "lights.light", { light, mode: "toggle" });
  if (!keys.length) return html`<${Empty} icon="lightbulb" title=${t("lights.pick_a_light")} />`;
  return html`
    <div class="lt">
      <div class="lt-title">${w.title || t("lights.name")}</div>
      <ul class="lt-rows">
        ${keys.map((k) => {
          const on = s.on?.[k];
          return html`
            <li class="lt-row" key=${k}>
              <button class="lt-open" onClick=${() => !editing.value && openSheet(Sheet, { w, light: k })}>
                <span class=${`lt-swatch${on ? " on" : ""}`} aria-hidden="true"></span>
                <span class="lt-text"><span class="lt-name">${names[k] ?? k}</span><span class="lt-brand">${s.brands?.[k] ?? ""}</span></span>
              </button>
              <button class=${`lt-switch${on ? " on" : ""}`} role="switch" aria-checked=${Boolean(on)} aria-label=${names[k] ?? k}
                disabled=${on === null || on === undefined} onClick=${() => go(k)}></button>
            </li>`;
        })}
      </ul>
    </div>`;
}

registerWidget("lights.list", List);

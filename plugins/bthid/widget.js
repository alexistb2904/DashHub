const { html, hooks, live: state = window.DashHub.state, editing, registerWidget, Icon, Empty, run, t, locale } = window.DashHub;
const { useEffect, useRef, useState } = hooks;

const SLIP = 8;
const NOTCH = 18;
const ROWS = {
  qwerty: ["qwertyuiop", "asdfghjkl", "zxcvbnm"],
  azerty: ["azertyuiop", "qsdfghjklm", "wxcvbn"],
  qwertz: ["qwertzuiop", "asdfghjkl", "yxcvbnm"],
};
const MODS = [
  ["ctrl", "Ctrl"],
  ["alt", "Alt"],
  ["win", "Win"],
];
const MEDIA = [
  ["previous", "prev"],
  ["play_pause", "play"],
  ["next", "next"],
  ["mute", "volume-off"],
  ["volume_down", "minus"],
  ["volume_up", "plus"],
];

const phone = (id) => state.value.bthid?.phones?.[id || "auto"];
const why = (p) =>
  t(
    p.ready
      ? "bthid.no_host"
      : ({
          old_android: "bthid.why_old",
          no_bluetooth: "bthid.why_none",
          off: "bthid.why_off",
          permission: "bthid.why_permission",
          unsupported: "bthid.why_unsupported",
          taken: "bthid.why_taken",
          stopped: "bthid.why_stopped",
        }[p.why] ?? "bthid.no_host")
  );

function Ready({ w, icon, children }) {
  const p = phone(w.phone);
  if (!p) return html`<${Empty} icon=${icon} title=${t("bthid.no_phone")} />`;
  if (!p.connected) return html`<${Empty} icon=${icon} title=${why(p)} hint=${p.name} />`;
  return children(p);
}

// Moves add up while a request is on its way, so the pointer never lags behind the finger.
function useMotion(w, what, line) {
  const flight = useRef({ busy: false, x: 0, y: 0 });
  const go = (x, y) => {
    const f = flight.current;
    f.x += x;
    f.y += y;
    if (f.busy) return;
    const dx = Math.trunc(f.x),
      dy = Math.trunc(f.y);
    if (!dx && !dy) return;
    f.x -= dx;
    f.y -= dy;
    f.busy = true;
    line.current = line.current
      .then(() => run(w, what, { phone: w.phone || "auto", x: dx, y: dy }))
      .finally(() => {
        f.busy = false;
        go(0, 0);
      });
  };
  return go;
}

function Trackpad({ w }) {
  const speed = Number(w.speed) || 1.5;
  // One after the other: a button that goes up before it went down would stay pressed.
  const line = useRef(Promise.resolve());
  const move = useMotion(w, "bthid.move", line);
  const scroll = useMotion(w, "bthid.scroll", line);
  const fingers = useRef(new Map());
  const touch = useRef(null);
  const [held, setHeld] = useState("");
  const click = (button, hold = "click") => {
    line.current = line.current.then(() => run(w, "bthid.click", { phone: w.phone || "auto", button, hold }));
  };
  const dragging = useRef("");
  const drop = () => {
    if (dragging.current) {
      click(dragging.current, "up");
      dragging.current = "";
      setHeld("");
    }
  };
  // A button left pressed on the other computer is worse than a lost drag.
  useEffect(() => drop, []);
  const hold = (button) => ({
    onPointerDown: (e) => {
      if (editing.value) return;
      e.currentTarget.setPointerCapture(e.pointerId);
      drop();
      dragging.current = button;
      setHeld(button);
      click(button, "down");
    },
    onPointerUp: drop,
    onPointerCancel: drop,
    onContextMenu: (e) => e.preventDefault(),
    onClick: (e) => e.detail === 0 && !editing.value && click(button),
  });
  const end = (e) => {
    fingers.current.delete(e.pointerId);
    const s = touch.current;
    if (fingers.current.size || !s) return;
    touch.current = null;
    if (!s.moved && Date.now() - s.at < 350 && e.type === "pointerup") click(s.most > 1 ? "right" : "left");
  };
  return html`<${Ready} w=${w} icon="mouse">${(p) => html`<div class="hid" data-noswipe>
    <div class="hid-pad" role="application" aria-label=${t("bthid.trackpad")} tabIndex="0"
      onPointerDown=${(e) => {
        if (editing.value) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        fingers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
        touch.current ??= { at: Date.now(), moved: false, most: 0, from: { x: e.clientX, y: e.clientY } };
        touch.current.most = Math.max(touch.current.most, fingers.current.size);
      }}
      onPointerMove=${(e) => {
        const was = fingers.current.get(e.pointerId),
          s = touch.current;
        if (!was || !s) return;
        if (!s.moved && s.most === 1 && Math.hypot(e.clientX - s.from.x, e.clientY - s.from.y) < SLIP) return;
        if (!s.moved && s.most > 1 && Math.hypot(e.clientX - was.x, e.clientY - was.y) < SLIP) return;
        s.moved = true;
        const x = e.clientX - was.x,
          y = e.clientY - was.y;
        fingers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
        if (s.most > 1) scroll(-x / NOTCH / s.most, y / NOTCH / s.most);
        else move(x * speed * (1 + Math.min(1.5, Math.hypot(x, y) / 20)), y * speed * (1 + Math.min(1.5, Math.hypot(x, y) / 20)));
      }}
      onPointerUp=${end} onPointerCancel=${end}
      onKeyDown=${(e) => {
        const to = { ArrowUp: [0, -12], ArrowDown: [0, 12], ArrowLeft: [-12, 0], ArrowRight: [12, 0] }[e.key];
        if (editing.value) return;
        if (to) {
          e.preventDefault();
          move(...to);
        } else if (e.key === "Enter") click("left");
      }}>
      <span>${p.host}</span></div>
    ${
      w.buttons !== false &&
      html`<div class="hid-buttons">
      ${["left", "right"].map((b) => html`<button type="button" key=${b} class=${`hid-key${held === b ? " on" : ""}`} aria-label=${t(`bthid.${b}`)} ...${hold(b)}>${t(`bthid.${b}`)}</button>`)}</div>`
    }
  </div>`}<//>`;
}

function Keyboard({ w }) {
  const [mods, setMods] = useState([]);
  const [shift, setShift] = useState(false);
  const [digits, setDigits] = useState(false);
  const lang = locale();
  const rows = ROWS[lang.startsWith("fr") ? "azerty" : lang.startsWith("de") ? "qwertz" : "qwerty"];
  const to = { phone: w.phone || "auto" };
  // Letters go one after the other: two requests could arrive the other way round.
  const line = useRef(Promise.resolve());
  const send = (action, params) => {
    line.current = line.current.then(() => run(w, action, { ...to, ...params }));
  };
  const press = (key, char) => {
    if (editing.value) return;
    if (char !== undefined && !mods.length) send("bthid.text", { text: shift ? char.toUpperCase() : char });
    else send("bthid.keys", { keys: [...mods, ...(shift ? ["shift"] : []), key].join("+") });
    setMods([]);
    setShift(false);
  };
  const key = (label, tap, cls = "", on) =>
    html`<button type="button" class=${`hid-key ${cls}${on ? " on" : ""}`} aria-pressed=${on === undefined ? null : on} onClick=${() => !editing.value && tap()}>${label}</button>`;
  const icon = (name, label, tap, cls = "") =>
    html`<button type="button" class=${`hid-key ${cls}`} aria-label=${label} title=${label} onClick=${() => !editing.value && tap()}><${Icon} name=${name} size=${20} /></button>`;
  return html`<${Ready} w=${w} icon="keyboard">${() => html`<div class="hid hid-board" data-noswipe role="group" aria-label=${t("bthid.keyboard")}>
    ${w.media !== false && html`<div class="hid-row hid-media">${MEDIA.map(([name, i]) => icon(i, t(`bthid.${name}`), () => send("bthid.media", { key: name })))}</div>`}
    ${(digits ? ["1234567890", "-/:()&@\"'", ".,?!+*="] : rows).map(
      (row, i) => html`<div class="hid-row" key=${i}>
      ${i === 2 && icon("arrow-up", "Shift", () => setShift(!shift), shift ? "wide on" : "wide")}
      ${[...row].map((c) => key(shift ? c.toUpperCase() : c, () => press(c, c)))}
      ${i === 2 && icon("backspace", "Backspace", () => press("backspace"), "wide")}</div>`
    )}
    <div class="hid-row">
      ${key(digits ? "abc" : "123", () => setDigits(!digits))}
      ${MODS.map(([id, label]) => key(label, () => setMods(mods.includes(id) ? mods.filter((m) => m !== id) : [...mods, id]), "small hid-extra", mods.includes(id)))}
      <button type="button" class="hid-key space" aria-label=${t("bthid.space")} onClick=${() => !editing.value && press("space", " ")} />
      ${key("Tab", () => press("tab"), "small hid-extra")}${key("Esc", () => press("esc"), "small hid-extra")}
      ${icon("check", "Enter", () => press("enter"), "wide")}
    </div>
  </div>`}<//>`;
}

registerWidget("bthid.trackpad", Trackpad);
registerWidget("bthid.keyboard", Keyboard);

export const QUICK = `<button id="card">
  <b id="title">Nothing playing</b>
  <span id="artist"></span>
</button>
<style>
  #card {
    display: grid; align-content: center; gap: 4px;
    width: 100%; height: 100%; padding: 16px; box-sizing: border-box;
    border: 0; background: none; color: inherit; font: inherit; text-align: left;
  }
  b { font-size: 20px; }
  span { color: var(--text-2); }
</style>
<script>
  dashhub.on((s) => {
    title.textContent = s["media.title"] || "Nothing playing";
    artist.textContent = s["media.artist"] ?? "";
  });
  card.onclick = () => dashhub.press();
</script>
<script type="application/json" id="dashhub">
  { "actions": [{ "do": "media.toggle", "note": "Play or pause" }] }
</script>`;

export const ON = `dashhub.on((s, settings) => {
  title.textContent = s["media.title"] ?? "";
});`;

export const MANIFEST = `<script type="application/json" id="dashhub">
{
  "actions": [
    { "do": "media.toggle", "note": "Play or pause" }
  ],
  "settings": [
    { "key": "source", "label": "Variable", "type": "path", "default": "system.cpu" },
    { "key": "warn", "label": "Warn above", "type": "number", "default": 90, "min": 0, "max": 100 },
    { "key": "style", "label": "Style", "type": "select", "default": "ring", "options": [["ring", "Ring"], ["bar", "Bar"]] }
  ]
}
</script>`;

export const TRANSLATIONS = `<script type="application/json" id="dashhub">
{
  "settings": [{ "key": "color", "label": "Color", "type": "color" }],
  "translations": {
    "fr": { "Color": "Couleur" },
    "de": { "Color": "Farbe" }
  }
}
</script>`;

export const REQUIRES = `<script type="application/json" id="dashhub">
{
  "requires": ["obs"]
}
</script>`;

export const PERMISSIONS = `<script type="application/json" id="dashhub">
{
  "permissions": ["webrtc"]
}
</script>`;

export const PLAYER = `<div class="player">
  <div class="names">
    <b id="title">Nothing playing</b>
    <span id="artist"></span>
  </div>
  <div class="bar"><i id="fill"></i></div>
  <div class="keys">
    <button aria-label="Previous" onclick="dashhub.press(1)"><svg viewBox="0 0 24 24"><path d="M6 5h2v14H6zM20 5v14L9 12z"/></svg></button>
    <button aria-label="Play or pause" onclick="dashhub.press(2)"><svg viewBox="0 0 24 24"><path id="icon" d="M7 4v16l13-8z"/></svg></button>
    <button aria-label="Next" onclick="dashhub.press(3)"><svg viewBox="0 0 24 24"><path d="M16 5h2v14h-2zM4 5v14l11-7z"/></svg></button>
  </div>
</div>
<style>
  .player { display: grid; grid-template-rows: 1fr auto auto; gap: 12px; height: 100%; padding: 14px; box-sizing: border-box; }
  .names { display: grid; align-content: center; gap: 2px; min-width: 0; }
  .names * { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
  b { font-size: 18px; }
  span { color: var(--text-2); }
  .bar { height: 4px; border-radius: 2px; background: var(--raise); overflow: hidden; }
  #fill { display: block; width: 0; height: 100%; background: var(--accent-hi); }
  .keys { display: flex; justify-content: center; gap: 8px; }
  button { width: 48px; height: 48px; border: 0; border-radius: 12px; background: var(--raise); color: var(--text); }
  button:active { background: var(--accent); color: var(--on-accent); }
  svg { width: 24px; height: 24px; fill: currentColor; }
</style>
<script>
  let last = {};
  dashhub.on((s) => {
    last = s;
    title.textContent = s["media.title"] || "Nothing playing";
    artist.textContent = s["media.artist"] ?? "";
    icon.setAttribute("d", s["media.playing"] ? "M6 5h4v14H6zM14 5h4v14h-4z" : "M7 4v16l13-8z");
  });
  setInterval(() => {
    const length = last["media.dur"] || 0;
    const played = (last["media.pos"] || 0) + (last["media.playing"] ? dashhub.now() / 1000 - last["media.at"] : 0);
    fill.style.width = length ? Math.min(played / length, 1) * 100 + "%" : "0";
  }, 500);
</script>
<script type="application/json" id="dashhub">
{
  "actions": [
    { "do": "media.prev", "note": "Previous track" },
    { "do": "media.toggle", "note": "Play or pause" },
    { "do": "media.next", "note": "Next track" }
  ]
}
</script>`;

export const GAUGE = `<div class="gauge">
  <svg viewBox="0 0 120 64" aria-hidden="true">
    <path class="track" d="M10 58 A50 50 0 0 1 110 58" pathLength="100" />
    <path id="arc" d="M10 58 A50 50 0 0 1 110 58" pathLength="100" />
  </svg>
  <b id="reading">?</b>
  <span id="caption"></span>
</div>
<style>
  .gauge { display: grid; place-items: center; align-content: center; height: 100%; padding: 12px; box-sizing: border-box; }
  svg { width: min(100%, 220px); }
  path { fill: none; stroke-width: 10; stroke-linecap: round; }
  .track { stroke: var(--raise); }
  #arc { stroke-dasharray: 0 100; transition: stroke-dasharray 0.4s; }
  b { margin-top: -1.4em; font-size: 28px; font-variant-numeric: tabular-nums; }
  span { color: var(--text-2); }
</style>
<script>
  dashhub.on((s, settings) => {
    const raw = s[settings.source];
    const n = Number(raw?.value ?? raw);
    const known = raw != null && Number.isFinite(n);
    const pct = known ? Math.min(Math.max((n / (settings.max || 100)) * 100, 0), 100) : 0;
    arc.style.strokeDasharray = pct + " 100";
    arc.style.stroke = pct > settings.warn ? "#ef6b5b" : settings.color || "var(--accent-hi)";
    reading.textContent = known ? Math.round(n) : "?";
    caption.textContent = settings.label;
  });
</script>
<script type="application/json" id="dashhub">
{
  "settings": [
    { "key": "source", "label": "Variable", "type": "path", "default": "system.cpu" },
    { "key": "label", "label": "Name", "type": "text", "default": "CPU" },
    { "key": "max", "label": "Full scale", "type": "number", "default": 100 },
    { "key": "warn", "label": "Warn above (%)", "type": "number", "default": 85, "min": 0, "max": 100, "step": 5 },
    { "key": "color", "label": "Arc color", "type": "color", "default": "" }
  ]
}
</script>`;

export const THEME = `dashhub.on((s, settings, theme) => {
  ctx.fillStyle = theme.accent;
  document.body.classList.toggle("light", theme.mode === "light");
});`;

export const POSITION = `const played = s["media.pos"] + (s["media.playing"] ? dashhub.now() / 1000 - s["media.at"] : 0);`;

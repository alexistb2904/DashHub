const { html, hooks, live: state = window.DashHub.state, deck, ambient, editing, registerWidget, openSheet, player, Empty, t } = window.DashHub;

const BANDS = 48;
const ROUND = ["ring", "halo", "orbit", "pulse", "echo", "cosmos"];
const EDGES = [...ROUND, "waves", "aurora", "heat"];
const TURN = Math.PI * 2;
const UP = -Math.PI / 2;
const clamp = (x, min = 0, max = 1) => Math.min(max, Math.max(min, x));
const root = document.documentElement;

// ---- Sound ----

const RANGE = 44;
const QUIETEST = 44;
// Music loses about 3 dB per octave: without this, everything over the bass would stay flat.
const TILT = Array.from({ length: BANDS }, (_, i) => Math.max(0, i - 8) * 0.52);

export const makeEar = () => ({ top: 62, at: 0, deaf: "", bands: new Float32Array(BANDS) });

// The server sends half decibels over silence. They become heights from 0 to 1, measured from the loudest of the last seconds.
export function hear(ear, bands, time) {
  if (typeof bands[0] === "string") {
    ear.deaf = bands[0];
    ear.bands.fill(0);
    return;
  }
  ear.deaf = "";
  let loud = 0;
  for (let i = 0; i < BANDS; i++) loud = Math.max(loud, bands[i] ? bands[i] / 2 + TILT[i] : 0);
  const gap = clamp(time - ear.at, 0.01, 0.2);
  ear.at = time;
  ear.top = Math.max(QUIETEST, ear.top + (loud > ear.top ? (loud - ear.top) * Math.min(1, gap * 8) : -gap * 1.6));
  for (let i = 0; i < BANDS; i++) ear.bands[i] = bands[i] ? clamp((bands[i] / 2 + TILT[i] - ear.top + RANGE) / RANGE) ** 1.9 : 0;
}

// Values for `count` bars: the loudest band under a wide one, and a curve between two bands under a narrow one.
export function spread(bands, count, mirror, out = new Float32Array(count)) {
  const span = mirror ? (2 * BANDS) / count : BANDS / count;
  for (let i = 0; i < count; i++) {
    const place = (i + 0.5) / count;
    const at = (mirror ? Math.abs(place * 2 - 1) : place) * BANDS - 0.5;
    if (span > 1.5) {
      let most = 0;
      for (let k = Math.max(0, Math.ceil(at - span / 2)); k <= Math.min(BANDS - 1, at + span / 2); k++) most = Math.max(most, bands[k]);
      out[i] = most;
    } else {
      const low = clamp(Math.floor(at), 0, BANDS - 1),
        part = clamp(at - low),
        ease = part * part * (3 - 2 * part);
      out[i] = bands[low] * (1 - ease) + bands[Math.min(BANDS - 1, low + 1)] * ease;
    }
  }
  return out;
}

const pretend = (out, time) => {
  for (let i = 0; i < BANDS; i++)
    out[i] = clamp((0.92 - i / 75) * (0.48 + 0.3 * Math.sin(i * 0.9 + time * 5) + 0.24 * Math.sin(i * 2.3 - time * 3)) + (i < 6 ? 0.3 * Math.max(0, Math.sin(time * 12)) : 0));
};

// ---- Colors ----

const pixel = Object.assign(document.createElement("canvas"), { width: 1, height: 1 }).getContext("2d", { willReadFrequently: true });

function rgbOf(css, probe) {
  probe.style.color = "";
  probe.style.color = css;
  pixel.clearRect(0, 0, 1, 1);
  pixel.fillStyle = "#888";
  pixel.fillStyle = getComputedStyle(probe).color;
  pixel.fillRect(0, 0, 1, 1);
  return [...pixel.getImageData(0, 0, 1, 1).data].slice(0, 3);
}

function toHsl([r, g, b]) {
  const max = Math.max(r, g, b) / 255,
    min = Math.min(r, g, b) / 255,
    light = (max + min) / 2,
    wide = max - min;
  if (!wide) return [0, 0, light];
  const [x, y, z] = [r / 255, g / 255, b / 255];
  const hue = max === x ? ((y - z) / wide + 6) % 6 : max === y ? (z - x) / wide + 2 : (x - y) / wide + 4;
  return [hue / 6, wide / (1 - Math.abs(2 * light - 1)), light];
}

function toRgb([hue, sat, light]) {
  const reach = sat * Math.min(light, 1 - light);
  return [0, 8, 4].map((n) => {
    const k = (n + hue * 12) % 12;
    return Math.round(255 * (light - reach * Math.max(-1, Math.min(k - 3, 9 - k, 1))));
  });
}

// The two hues that stand out in a cover, kept clear enough to be seen on the page.
export function huesOf(pixels, bright) {
  const bins = Array.from({ length: 24 }, () => [0, 0, 0, 0]);
  for (let i = 0; i < pixels.length; i += 4) {
    const [hue, sat, light] = toHsl(pixels.subarray(i, i + 3));
    const weight = sat * sat * (1 - Math.abs(2 * light - 1)) + 0.0001;
    const bin = bins[Math.min(23, Math.floor(hue * 24))];
    bin[0] += weight;
    bin[1] += hue * weight;
    bin[2] += sat * weight;
    bin[3] += light * weight;
  }
  const far = (a, b) => Math.min(Math.abs(a - b), 24 - Math.abs(a - b));
  const best = bins.map((bin, i) => i).sort((a, b) => bins[b][0] - bins[a][0]);
  const first = best[0];
  const next = best.find((i) => far(i, first) > 2 && bins[i][0] > bins[first][0] * 0.12);
  const color = (i, shift = 0) => {
    const [weight, hue, sat, light] = bins[i];
    const gray = weight < 1;
    return toRgb([
      (hue / weight + shift + 1) % 1,
      gray ? 0 : clamp(sat / weight, 0.45, 0.9),
      bright ? clamp(light / weight, 0.34, 0.46) : clamp(light / weight + 0.08, 0.58, 0.72),
    ]);
  };
  return [color(first), next === undefined ? color(first, 0.09) : color(next)];
}

const css = ([r, g, b], alpha = 1) => `rgba(${r},${g},${b},${alpha})`;
const RAINBOW = Array.from({ length: 7 }, (_, i) => `hsl(${(i * 330) / 6} 90% 64%)`);

const SPRITES = {
  light: (brush, color) => {
    const fade = brush.createRadialGradient(48, 48, 0, 48, 48, 48);
    for (let i = 0; i <= 8; i++) fade.addColorStop(i / 8, css(color, ((1 - i / 8) ** 2).toFixed(3)));
    brush.fillStyle = fade;
    brush.fillRect(0, 0, 96, 96);
  },
  spark: (brush, color) => {
    const fade = brush.createRadialGradient(48, 48, 0, 48, 48, 48);
    [1, 1, 0.3, 0.1, 0].forEach((alpha, i) => fade.addColorStop([0, 0.3, 0.42, 0.65, 1][i], css(color, alpha)));
    brush.fillStyle = fade;
    brush.fillRect(0, 0, 96, 96);
  },
  wave: (brush, color) => {
    const fade = brush.createRadialGradient(48, 48, 0, 48, 48, 48);
    [0, 0, 0.12, 0.6, 1, 0.6, 0.12, 0].forEach((alpha, i) => fade.addColorStop([0, 0.3, 0.45, 0.62, 0.74, 0.85, 0.94, 1][i], css(color, alpha)));
    brush.fillStyle = fade;
    brush.fillRect(0, 0, 96, 96);
  },
  // A fold of a curtain: bright at the hem, fading upwards, soft on both sides.
  fold: (brush, color) => {
    const up = brush.createLinearGradient(0, 96, 0, 0);
    [0, 0.85, 1, 0.5, 0.16, 0].forEach((alpha, i) => up.addColorStop([0, 0.07, 0.13, 0.4, 0.7, 1][i], css(color, alpha)));
    brush.fillStyle = up;
    brush.fillRect(0, 0, 96, 96);
    const across = brush.createLinearGradient(0, 0, 96, 0);
    for (let i = 0; i <= 12; i++) across.addColorStop(i / 12, css([0, 0, 0], (Math.sin((i / 12) * Math.PI) ** 2.2).toFixed(3)));
    brush.globalCompositeOperation = "destination-in";
    brush.fillStyle = across;
    brush.fillRect(0, 0, 96, 96);
  },
};
const sprites = new Map();
function sprite(color, kind = "light") {
  const key = kind + color.join();
  let made = sprites.get(key);
  if (!made) {
    made = Object.assign(document.createElement("canvas"), { width: 96, height: 96 });
    SPRITES[kind](made.getContext("2d"), color);
    sprites.set(key, made);
    if (sprites.size > 40) sprites.delete(sprites.keys().next().value);
  }
  return made;
}

// ---- Shapes ----

function curve(ctx, points, count, closed) {
  const x = (i) => points[(i % count) * 2],
    y = (i) => points[(i % count) * 2 + 1];
  if (closed) ctx.moveTo((x(count - 1) + x(0)) / 2, (y(count - 1) + y(0)) / 2);
  else ctx.moveTo(x(0), y(0));
  const last = closed ? count : count - 1;
  for (let i = closed ? 0 : 1; i < last; i++) ctx.quadraticCurveTo(x(i), y(i), (x(i) + x(i + 1)) / 2, (y(i) + y(i + 1)) / 2);
  if (closed) ctx.closePath();
  else ctx.lineTo(x(count - 1), y(count - 1));
}

const between = (a, b, part) => a.map((x, i) => Math.round(x + (b[i] - x) * part));

function backlight(s) {
  if (!s.look.light) return;
  const { ctx, W, H, X, Y } = s;
  const grow = 0.72 + s.level * 0.28;
  ctx.globalAlpha = 0.1 + s.level * 0.42;
  const wide = s.round ? s.size * 2.3 : W,
    high = s.round ? s.size * 2.3 : H;
  ctx.drawImage(sprite(s.colors.glow), X - (wide * grow) / 2, Y - (high * grow) / 2, wide * grow, high * grow);
  ctx.globalAlpha = 1;
}

function disc(s, radius) {
  const { ctx, X, Y } = s;
  const r = radius * (1 + (s.calm ? 0 : s.bass * 0.05 + s.beat * 0.03));
  if (s.disc) {
    ctx.save();
    ctx.translate(X, Y);
    if (s.look.cover === "spin") ctx.rotate(s.turn);
    ctx.drawImage(s.disc, -r, -r, r * 2, r * 2);
    ctx.restore();
    return;
  }
  ctx.globalAlpha = 0.12 + s.bass * 0.16;
  ctx.fillStyle = css(s.colors.bar);
  ctx.beginPath();
  ctx.arc(X, Y, r, 0, TURN);
  ctx.fill();
  ctx.globalAlpha = 1;
}

function contour(s, points, radius, reach, turn, bands = s.bands) {
  const { X, Y } = s;
  const count = points.length / 2;
  const list = s.list("contour" + count, count, true, bands);
  for (let i = 0; i < count; i++) {
    const angle = UP + turn + ((i + 0.5) / count) * TURN,
      far = radius + list[i] * reach;
    points[i * 2] = X + Math.cos(angle) * far;
    points[i * 2 + 1] = Y + Math.sin(angle) * far;
  }
}

function cells(s, round) {
  const { ctx, W, H, look, colors } = s;
  const count = s.fit(round ? 9 : 7);
  const step = W / count,
    tall = round ? step : Math.max(4, Math.min(step * 0.55, H / 9)),
    rows = Math.max(3, Math.floor(H / tall)),
    line = H / rows;
  const key = [round, count, rows, W, H, s.scale, look.thick, s.paint].join();
  if (s.grid?.key !== key) {
    const [lit, dim] = [0, 1].map((faint) => {
      const sheet = Object.assign(document.createElement("canvas"), { width: Math.ceil(W * s.scale), height: Math.ceil(H * s.scale) });
      const brush = sheet.getContext("2d");
      brush.scale(s.scale, s.scale);
      brush.fillStyle = s.gradient("up", brush);
      brush.globalAlpha = faint ? 0.13 : 1;
      brush.beginPath();
      for (let c = 0; c < count; c++) for (let r = 0; r < rows; r++) cell(brush, c, r);
      brush.fill();
      return sheet;
    });
    s.grid = { key, lit, dim };
  }
  function cell(brush, c, r) {
    const wide = step * look.thick,
      x = (c + 0.5) * step,
      y = H - (r + 0.5) * line;
    if (round) {
      const radius = Math.min(step, line) * 0.5 * look.thick;
      brush.moveTo(x + radius, y);
      brush.arc(x, y, radius, 0, TURN);
    } else brush.rect(x - wide / 2, y - line * 0.36, wide, line * 0.72);
  }
  const list = s.list("cells", count, look.mirror);
  ctx.drawImage(s.grid.dim, 0, 0, W, H);
  const px = s.grid.lit.width / W,
    py = s.grid.lit.height / H;
  for (let c = 0; c < count; c++) {
    const high = Math.round(list[c] * rows) * line;
    if (high) ctx.drawImage(s.grid.lit, c * step * px, (H - high) * py, step * px, high * py, c * step, H - high, step, high);
  }
  if (!look.peaks) return;
  const peaks = s.peaks(list);
  ctx.fillStyle = css(colors.peak);
  ctx.beginPath();
  for (let c = 0; c < count; c++) if (peaks[c] * rows >= 1) cell(ctx, c, Math.min(rows, Math.round(peaks[c] * rows)) - 1);
  ctx.fill();
}

// They fly from the circle to the edges of the tile, wherever the circle is in it.
function sparks(s, radius) {
  const { ctx, W, H, X, Y } = s;
  if (s.calm) return;
  const all = (s.sparks ??= []);
  const room = (x, y) => Math.max(radius * 2.2, Math.min((x > 0 ? W - X : X) / Math.max(0.001, Math.abs(x)), (y > 0 ? H - Y : Y) / Math.max(0.001, Math.abs(y))));
  s.owed = Math.min(20, (s.owed ?? 0) + s.dt * (s.level > 0.04 ? 8 + s.level * 70 : 0) + (s.hit ? 14 : 0));
  while (s.owed >= 1) {
    s.owed--;
    if (all.length >= STEPS[quality].sparks) continue;
    const angle = Math.random() * TURN,
      slow = clamp(room(Math.cos(angle), Math.sin(angle)) / (radius * 3), 1, 2.4);
    all.push({
      angle,
      way: Math.random() * 0.06,
      speed: ((0.15 + Math.random() * 0.6) * (0.6 + s.level)) / slow,
      age: 0,
      life: (0.9 + Math.random() * 1.5) * slow,
      size: 0.7 + Math.random() ** 3 * 2.4,
    });
  }
  const dot = sprite(s.colors.peak, "spark");
  const unit = Math.max(2, radius * 0.032);
  for (let i = all.length - 1; i >= 0; i--) {
    const p = all[i];
    p.age += s.dt;
    if (p.age > p.life) {
      all[i] = all[all.length - 1];
      all.pop();
      continue;
    }
    p.way += p.speed * s.dt * (1 + s.bass * 2);
    p.angle += s.dt * 0.12;
    const x = Math.cos(p.angle),
      y = Math.sin(p.angle),
      far = radius + (room(x, y) - radius) * p.way,
      part = p.age / p.life,
      side = p.size * unit * (1 - part * 0.5);
    ctx.globalAlpha = Math.min(1, part * 8) * (1 - part) * (s.apart ? 0.75 : 1);
    ctx.drawImage(dot, X + x * far - side, Y + y * far - side, side * 2, side * 2);
  }
  ctx.globalAlpha = 1;
}

function spokes(s, from, reach, count, wide) {
  const { ctx, X, Y } = s;
  const list = s.list("spokes", count, true);
  ctx.strokeStyle = s.gradient("out");
  ctx.lineWidth = wide;
  ctx.lineCap = "round";
  ctx.beginPath();
  for (let i = 0; i < count; i++) {
    const angle = UP + ((i + 0.5) / count) * TURN,
      x = Math.cos(angle),
      y = Math.sin(angle),
      far = from + Math.max(0.01, list[i] * reach);
    ctx.moveTo(X + x * from, Y + y * from);
    ctx.lineTo(X + x * far, Y + y * far);
  }
  ctx.stroke();
}

// Wisps with no visible edge or repeat: smooth noise, added to itself at smaller and smaller sizes.
let wisps = null;
function makeWisps() {
  const side = 128;
  const made = Object.assign(document.createElement("canvas"), { width: side, height: side });
  const brush = made.getContext("2d");
  const image = brush.createImageData(side, side);
  const heights = new Float32Array(side * side);
  const ease = (x) => x * x * (3 - 2 * x);
  for (let cells = 4, strength = 0.5; cells <= 32; cells *= 2, strength /= 2) {
    const grid = Float32Array.from({ length: (cells + 1) ** 2 }, Math.random);
    for (let y = 0; y < side; y++) {
      const v = (y / side) * cells,
        row = Math.floor(v),
        down = ease(v - row);
      for (let x = 0; x < side; x++) {
        const u = (x / side) * cells,
          column = Math.floor(u),
          across = ease(u - column),
          at = row * (cells + 1) + column;
        const top = grid[at] + (grid[at + 1] - grid[at]) * across,
          bottom = grid[at + cells + 1] + (grid[at + cells + 2] - grid[at + cells + 1]) * across;
        heights[y * side + x] += (top + (bottom - top) * down) * strength;
      }
    }
  }
  heights.forEach((height, i) => (image.data[i * 4 + 3] = 255 * (0.3 + 0.7 * ease(clamp((height - 0.3) / 0.36)))));
  brush.putImageData(image, 0, 0);
  return made;
}

// A sky that fills the whole tile. It is drawn very small then stretched, so its light costs the same whatever the size.
function nebula(s, strength) {
  const { ctx, W, H } = s;
  const small = 144 / Math.max(W, H),
    w = Math.max(8, Math.round(W * small)),
    h = Math.max(8, Math.round(H * small)),
    x = (s.X / W) * w,
    y = (s.Y / H) * h,
    far = Math.hypot(Math.max(x, w - x), Math.max(y, h - y));
  s.sky ??= document.createElement("canvas").getContext("2d");
  const sky = s.sky;
  if (sky.canvas.width !== w || sky.canvas.height !== h) Object.assign(sky.canvas, { width: w, height: h });
  const time = s.calm ? 0 : s.time;
  sky.setTransform(1, 0, 0, 1, 0, 0);
  sky.globalCompositeOperation = "source-over";
  sky.clearRect(0, 0, w, h);
  sky.globalAlpha = 0.26 + s.level * 0.2;
  sky.fillStyle = css(between(s.colors.bar, s.colors.bar2, 0.5));
  sky.fillRect(0, 0, w, h);
  sky.globalCompositeOperation = "lighter";
  const clouds = 9;
  for (let i = 0; i < clouds; i++) {
    const loud = s.bands[4 + i * 4],
      angle = i * 2.4 + time * 0.05,
      away = 0.25 + ((i * 0.618) % 1) * 0.75,
      size = Math.sqrt(w * h) * (0.7 + ((i * 0.37) % 1) * 0.45) * (0.85 + loud * 0.3);
    sky.globalAlpha = 0.22 + loud * 0.6;
    sky.drawImage(sprite(s.tones[i % s.tones.length]), w * (0.5 + Math.cos(angle) * away * 0.55) - size / 2, h * (0.5 + Math.sin(angle) * away * 0.55) - size / 2, size, size);
  }
  if (!s.calm) {
    if (s.hit) (s.waves ??= []).push(0);
    s.waves = (s.waves ?? []).map((age) => age + s.dt).filter((age) => age < 1.4);
    for (const age of s.waves) {
      const reach = far * (0.2 + (age / 1.4) * 1.1);
      sky.globalAlpha = 0.24 * (1 - age / 1.4) ** 1.3;
      sky.drawImage(sprite(s.colors.bar2, "wave"), x - reach, y - reach, reach * 2, reach * 2);
    }
  }
  sky.globalAlpha = 1;
  sky.globalCompositeOperation = "destination-in";
  sky.translate(x, y);
  sky.rotate(time * 0.03);
  const zoom = 1.05 + s.bass * 0.1;
  sky.scale(zoom, zoom);
  sky.drawImage((wisps ??= makeWisps()), -far, -far, far * 2, far * 2);
  ctx.globalAlpha = strength;
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(sky.canvas, 0, 0, W, H);
  ctx.globalAlpha = 1;
}

function curtains(s, strength) {
  const { ctx, W, H, look } = s;
  const count = 40;
  const list = s.list("curtains", count, look.mirror);
  const wide = (W / count) * 3.4;
  ctx.globalCompositeOperation = "lighter";
  // Two veils that drift apart, the far one paler.
  for (let veil = 1; veil >= 0; veil--) {
    for (let i = 0; i < count; i++) {
      const v = list[veil ? count - 1 - i : i];
      const place = (i + 0.5) / count,
        sway = Math.sin(place * 7 + s.time * 0.45 + veil * 2.4) + 0.5 * Math.sin(place * 15 - s.time * 0.3 + veil),
        high = H * (0.3 + v * 0.75) * (veil ? 0.8 : 1);
      ctx.globalAlpha = strength * (0.05 + v * 0.62) * (veil ? 0.4 : 0.8) * clamp(s.level * 8);
      const x = (place * 1.1 - 0.05) * W + Math.sin(place * 9 + s.time * 0.4) * W * 0.02;
      ctx.drawImage(sprite(s.tones[(i >> 2) % s.tones.length], "fold"), x - wide / 2, H * (0.86 - veil * 0.14 + sway * 0.055) - high, wide, high);
    }
  }
  ctx.globalAlpha = 1;
  ctx.globalCompositeOperation = "source-over";
}

function swell(s, base, reach, strength) {
  const { ctx, W, look } = s;
  const count = 26;
  s.lag ??= [0, 1, 2].map(() => new Float32Array(BANDS));
  const points = s.points("swell", count);
  ctx.fillStyle = s.gradient("across");
  s.lag.forEach((slow, k) => {
    const pull = 1 - Math.exp(-s.dt / (0.03 + k * 0.13));
    for (let i = 0; i < BANDS; i++) slow[i] += (s.bands[i] - slow[i]) * pull;
  });
  for (let k = 2; k >= 0; k--) {
    const list = s.list("swell" + k, count, look.mirror, s.lag[k]);
    for (let i = 0; i < count; i++) {
      const soft = (list[Math.max(0, i - 1)] + 2 * list[i] + list[Math.min(count - 1, i + 1)]) / 4;
      points[i * 2] = (i / (count - 1)) * W;
      points[i * 2 + 1] = base - 2 - soft * reach * (0.74 + k * 0.13) - (0.4 + s.level) * reach * 0.05 * (1 + Math.sin(i * 0.55 + s.time * (0.9 + k * 0.3) + k * 2));
    }
    ctx.globalAlpha = strength * [0.8, 0.42, 0.24][k];
    ctx.beginPath();
    curve(ctx, points, count, false);
    if (!k) {
      ctx.lineWidth = 2;
      ctx.strokeStyle = ctx.fillStyle;
      ctx.stroke();
    }
    ctx.lineTo(W, base);
    ctx.lineTo(0, base);
    ctx.fill();
  }
  ctx.globalAlpha = 1;
}

const DRAW = {
  bars(s) {
    const { ctx, W, H, look, colors } = s;
    const count = s.fit(6),
      step = W / count,
      wide = Math.max(1.5, step * look.thick),
      list = s.list("bars", count, look.mirror),
      high = H - wide * (look.peaks ? 2.2 : 1);
    ctx.lineCap = "round";
    ctx.lineWidth = wide;
    ctx.strokeStyle = s.gradient("up");
    ctx.beginPath();
    for (let i = 0; i < count; i++) {
      ctx.moveTo((i + 0.5) * step, H - wide / 2);
      ctx.lineTo((i + 0.5) * step, H - wide / 2 - Math.max(0.01, list[i] * high));
    }
    ctx.stroke();
    if (!look.peaks) return;
    const peaks = s.peaks(list);
    ctx.strokeStyle = css(colors.peak);
    ctx.lineWidth = Math.min(wide, 5);
    ctx.beginPath();
    const half = Math.max(0.01, (wide - ctx.lineWidth) / 2);
    for (let i = 0; i < count; i++) {
      if (peaks[i] < 0.02) continue;
      const y = H - wide * 1.6 - peaks[i] * high;
      ctx.moveTo((i + 0.5) * step - half, y);
      ctx.lineTo((i + 0.5) * step + half, y);
    }
    ctx.stroke();
  },

  center(s) {
    const { ctx, W, H, look } = s;
    const count = s.fit(6),
      step = W / count,
      wide = Math.max(1.5, step * look.thick),
      list = s.list("bars", count, look.mirror);
    ctx.lineCap = "round";
    ctx.lineWidth = wide;
    ctx.strokeStyle = s.gradient("across");
    ctx.beginPath();
    for (let i = 0; i < count; i++) {
      const half = Math.max(0.01, (list[i] * (H - wide)) / 2);
      ctx.moveTo((i + 0.5) * step, H / 2 - half);
      ctx.lineTo((i + 0.5) * step, H / 2 + half);
    }
    ctx.stroke();
  },

  blocks: (s) => cells(s, false),
  dots: (s) => cells(s, true),

  line(s) {
    const { ctx, W, H } = s;
    const count = clamp(Math.round(W / 14), 16, 72) | 1;
    const list = s.list("line", count, true),
      points = s.points("line", count);
    for (let i = 0; i < count; i++) {
      points[i * 2] = (i / (count - 1)) * W;
      points[i * 2 + 1] = H / 2 + (i % 2 ? 1 : -1) * list[i] * H * 0.62 * Math.sin((i / (count - 1)) * Math.PI);
    }
    ctx.strokeStyle = s.gradient("across");
    ctx.lineJoin = "round";
    ctx.beginPath();
    curve(ctx, points, count, false);
    const wide = clamp(H / 70, 2, 5);
    if (s.look.light) {
      ctx.globalAlpha = 0.16;
      ctx.lineWidth = wide * 4;
      ctx.stroke();
      ctx.globalAlpha = 1;
    }
    ctx.lineWidth = wide;
    ctx.stroke();
  },

  waves: (s) => swell(s, s.H, s.H * 0.8, 1),

  ridge(s) {
    const { ctx, W, H } = s;
    const rows = clamp(Math.round(H / 13), 9, 26),
      every = 0.075,
      count = 44;
    const all = (s.rows ??= []);
    s.since = (s.since ?? every) + s.dt;
    if (s.since >= every) {
      s.since %= every;
      all.unshift(Float32Array.from(s.list("ridge", count, true)));
      all.length = Math.min(all.length, rows + 1);
    }
    const points = s.points("ridge", count),
      gap = (H * 0.76) / rows,
      reach = H * 0.3;
    ctx.lineWidth = clamp(H / 190, 1.2, 2.4);
    ctx.strokeStyle = s.gradient("up");
    ctx.lineJoin = "round";
    for (let r = Math.min(all.length, rows) - 1; r >= 0; r--) {
      const place = (r + s.since / every) / rows,
        inset = W * 0.13 * place,
        base = H - 2 - (r + s.since / every) * gap;
      for (let i = 0; i < count; i++) {
        const x = i / (count - 1);
        points[i * 2] = inset + x * (W - inset * 2);
        points[i * 2 + 1] = base - all[r][i] * reach * Math.sin(x * Math.PI) ** 0.8;
      }
      ctx.beginPath();
      curve(ctx, points, count, false);
      // Each line hides the ones behind it, on any background.
      ctx.globalCompositeOperation = "destination-out";
      ctx.fill();
      ctx.globalCompositeOperation = "source-over";
      ctx.globalAlpha = clamp(1.05 - place);
      ctx.stroke();
      ctx.globalAlpha = 1;
    }
  },

  aurora: (s) => curtains(s, 1),

  heat(s) {
    const { ctx, W, H } = s;
    const columns = clamp(Math.round(W / 3), 60, 320);
    if (s.map?.width !== columns || s.ramp?.key !== s.paint) {
      s.map = Object.assign(document.createElement("canvas"), { width: columns, height: BANDS });
      s.at = 0;
      const { bar, bar2, peak } = s.colors;
      s.ramp = Object.assign(
        Array.from({ length: 64 }, (_, i) => {
          const v = i / 63;
          return [...(v < 0.6 ? between(bar, bar2, v / 0.6) : between(bar2, peak, (v - 0.6) / 0.4)), Math.round(255 * Math.min(1, v * 1.5))];
        }),
        { key: s.paint }
      );
      s.strip = new ImageData(1, BANDS);
    }
    s.due = (s.due ?? 0) + s.dt * 40;
    const brush = s.map.getContext("2d");
    for (; s.due >= 1; s.due--) {
      for (let i = 0; i < BANDS; i++) s.strip.data.set(s.ramp[Math.round(clamp(s.bands[i]) ** 1.5 * 63)], (BANDS - 1 - i) * 4);
      brush.putImageData(s.strip, s.at, 0);
      s.at = (s.at + 1) % columns;
      // An empty column between the newest and the oldest: smoothed, one would show on the edge of the other.
      brush.clearRect(s.at, 0, 1, BANDS);
    }
    const old = columns - s.at - 1,
      unit = W / (columns - 1);
    if (old) ctx.drawImage(s.map, s.at + 1, 0, old, BANDS, 0, 0, old * unit + 0.5, H);
    if (s.at) ctx.drawImage(s.map, 0, 0, s.at, BANDS, old * unit, 0, s.at * unit, H);
  },

  ring(s) {
    const { size, look } = s;
    const from = size * 0.58;
    const count = Math.min(Math.max(24, look.count * 2), Math.floor((from * TURN) / 4));
    spokes(s, from, size * 0.4, count, Math.max(1.5, ((from * TURN) / count) * look.thick));
    disc(s, size * 0.5);
  },

  halo(s) {
    const { ctx, size } = s;
    const points = s.points("halo", 56);
    ctx.fillStyle = s.gradient("out");
    for (let k = 2; k >= 0; k--) {
      contour(s, points, size * (0.53 + k * 0.015), size * (0.24 + k * 0.1), s.calm ? 0 : Math.sin(s.time * 0.35 + k * 2.1) * 0.5 * k);
      ctx.globalAlpha = [0.95, 0.4, 0.2][k];
      ctx.beginPath();
      curve(ctx, points, 56, true);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
    disc(s, size * 0.5);
  },

  orbit(s) {
    const { ctx, X, Y, size, look } = s;
    sparks(s, size * 0.56);
    const count = clamp(look.count * 2, 24, 128);
    const list = s.list("spokes", count, true);
    ctx.fillStyle = s.gradient("out");
    ctx.beginPath();
    const most = Math.min(6, ((size * 0.6 * TURN) / count) * 0.5) * look.thick;
    for (let i = 0; i < count; i++) {
      const angle = UP + ((i + 0.5) / count) * TURN + (s.calm ? 0 : s.time * 0.05),
        far = size * (0.58 + list[i] * 0.34),
        x = X + Math.cos(angle) * far,
        y = Y + Math.sin(angle) * far,
        radius = Math.max(0.8, most * (0.55 + list[i] * 0.9));
      ctx.moveTo(x + radius, y);
      ctx.arc(x, y, radius, 0, TURN);
    }
    ctx.fill();
    disc(s, size * 0.5);
  },

  pulse(s) {
    const { ctx, X, Y, size } = s;
    const rings = [
      [0.55 + s.bass * 0.4, 0.2, s.colors.bar],
      [0.55 + s.mid * 0.32, 0.34, between(s.colors.bar, s.colors.bar2, 0.5)],
      [0.53 + s.high * 0.24, 0.6, s.colors.bar2],
    ];
    for (const [far, alpha, color] of rings) {
      ctx.globalAlpha = alpha;
      ctx.fillStyle = css(color);
      ctx.beginPath();
      ctx.arc(X, Y, size * far, 0, TURN);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
    disc(s, size * 0.5);
  },

  echo(s) {
    const { ctx, size } = s;
    const life = 1.5,
      every = 0.11;
    const all = (s.rings ??= []);
    s.since = (s.since ?? every) + s.dt;
    if (s.since >= every) {
      s.since %= every;
      if (s.level > 0.02) all.push({ age: 0, bands: Float32Array.from(s.bands) });
    }
    const points = s.points("echo", 48);
    ctx.strokeStyle = s.gradient("out");
    ctx.lineJoin = "round";
    for (const ring of all) {
      ring.age += s.dt;
      const part = ring.age / life;
      if (part >= 1) continue;
      contour(s, points, size * (0.53 + part * 0.32), size * 0.16 * (1 - part * 0.4), 0, ring.bands);
      ctx.globalAlpha = (1 - part) ** 1.4 * 0.9;
      ctx.lineWidth = Math.max(1, size * 0.018 * (1 - part * 0.6));
      ctx.beginPath();
      curve(ctx, points, 48, true);
      ctx.stroke();
    }
    ctx.globalAlpha = 1;
    s.rings = all.filter((ring) => ring.age < life);
    disc(s, size * 0.5);
  },

  cosmos(s) {
    const { ctx, size, look } = s;
    nebula(s, s.apart ? 0.6 : 0.8);
    sparks(s, size * 0.56);
    const points = s.points("halo", 56);
    contour(s, points, size * 0.55, size * 0.36, s.calm ? 0 : Math.sin(s.time * 0.4) * 0.6);
    ctx.fillStyle = css(s.colors.glow);
    ctx.globalAlpha = 0.2;
    ctx.beginPath();
    curve(ctx, points, 56, true);
    ctx.fill();
    ctx.globalAlpha = 1;
    const from = size * 0.55,
      count = Math.min(Math.max(24, look.count * 2), Math.floor((from * TURN) / 4));
    spokes(s, from, size * 0.36, count, Math.max(1.5, ((from * TURN) / count) * look.thick));
    disc(s, size * 0.48);
  },
};

// ---- Drawing loop: one for the whole page, which only runs while something moves ----

const scenes = new Set();
// A desktop follows the frame rate its owner picked, which would look like a slow device here.
const measured = location.pathname !== "/desktop";
// From the lightest to the finest: pixels for each point of the page, pixels at most, milliseconds between two pictures, and how late they come before the next one down is used.
const STEPS = [
  { scale: 1, pixels: 0.5e6, gap: 45, sparks: 60 },
  { scale: 1.5, pixels: 1e6, gap: 30, late: 1 / 22, sparks: 120 },
  { scale: 2, pixels: 2.1e6, gap: 13, late: 1 / 38, sparks: 200 },
];
const LEVELS = { performance: 0, normal: 1, quality: 2 };
let frame = 0,
  timer = 0,
  asked = 0,
  beat = 0,
  learned = 0,
  last = 0,
  usual = 1 / 60,
  most = 2,
  quality = 2,
  watch = 0;

// A timer sleeps through the frames that would be skipped: each one asked for wakes the whole page, even with nothing drawn.
function again(wait = 0) {
  if (frame || timer) return;
  const ask = () => ((timer = 0), (frame = requestAnimationFrame(tick)));
  if (wait > 0) timer = setTimeout(ask, wait);
  else ask();
}

function use(step) {
  quality = step;
  usual = STEPS[step].gap / 1000;
  for (const scene of scenes) scene.resize();
}

function follow() {
  const wanted = LEVELS[root.dataset.graphics] ?? (matchMedia("(pointer: coarse)").matches ? 1 : 2);
  if (wanted !== most) use((most = wanted));
}

function tick(stamp) {
  frame = 0;
  const { gap } = STEPS[quality];
  // The first frames follow each other, which tells the rate of the screen.
  if (learned < 12) {
    if (asked && stamp - asked > 3) beat = Math.min(beat || 50, stamp - asked);
    asked = stamp;
    learned++;
  }
  if (last && stamp - last < gap - beat * 0.1) return void again();
  const dt = last ? (stamp - last) / 1000 : 1 / 60;
  if (measured && last && dt < 0.2) {
    usual += (dt - usual) * 0.03;
    if (usual > STEPS[quality].late) use(quality - 1);
  }
  last = stamp;
  let busy = false;
  for (const scene of scenes) if (scene.shown) busy = scene.step(Math.min(dt, 0.1)) || busy;
  if (!busy) last = asked = beat = learned = 0;
  else if (learned < 12) again();
  else again((Math.ceil(gap / beat - 0.1) - 0.6) * beat - (performance.now() - stamp));
}

const check = () => {
  follow();
  scenes.forEach((scene) => scene.check());
};
document.addEventListener("visibilitychange", check);

function makeScene(canvas, latest) {
  const box = canvas.parentElement;
  const ctx = canvas.getContext("2d");
  const probe = document.createElement("i");
  probe.hidden = true;
  box.appendChild(probe);
  const peek = Boolean(box.closest(".lib-peek"));
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  const lists = new Map(),
    shapes = new Map();
  const ears = new Map();
  let near = false,
    release = null,
    tuned = "",
    resting = true,
    cover = "",
    picture = null,
    average = 0,
    hitAt = 0,
    levels = {};

  const s = {
    ctx,
    W: 0,
    H: 0,
    scale: 1,
    size: 0,
    X: 0,
    Y: 0,
    time: 0,
    dt: 0,
    turn: 0,
    bands: new Float32Array(BANDS),
    aim: new Float32Array(BANDS),
    level: 0,
    bass: 0,
    mid: 0,
    high: 0,
    beat: 0,
    hit: false,
    shown: false,
    // The number of bars asked, or as many as there is room for.
    fit: (least) => Math.max(4, Math.min(s.look.count, Math.floor(s.W / least))),
    list(name, count, mirror, bands = s.bands) {
      let out = lists.get(name);
      if (out?.length !== count) lists.set(name, (out = new Float32Array(count)));
      return spread(bands, count, mirror, out);
    },
    points(name, count) {
      if (!shapes.has(name)) shapes.set(name, new Float32Array(count * 2));
      return shapes.get(name);
    },
    peaks(list) {
      if (s.tops?.length !== list.length) {
        s.tops = new Float32Array(list.length);
        s.drop = new Float32Array(list.length);
      }
      for (let i = 0; i < list.length; i++) {
        s.drop[i] += s.dt * 1.1;
        s.tops[i] -= s.drop[i] * s.dt;
        if (list[i] < s.tops[i]) continue;
        s.tops[i] = list[i];
        s.drop[i] = -0.12;
      }
      return s.tops;
    },
    gradient(way, brush = ctx) {
      const key = way + s.paint + s.W + "," + s.H + "," + s.X + "," + s.Y + "," + s.size;
      const kept = s.gradients.get(way);
      if (kept?.key === key && brush === ctx) return kept.fill;
      const { W, H, X, Y, size, colors } = s;
      let fill;
      const rainbow = colors.rainbow;
      if (way === "out" && rainbow && brush.createConicGradient) fill = brush.createConicGradient(UP, X, Y);
      else if (way === "out") fill = brush.createRadialGradient(X, Y, size * 0.5, X, Y, size);
      else fill = rainbow || way === "across" ? brush.createLinearGradient(0, 0, W, 0) : brush.createLinearGradient(0, H, 0, 0);
      const round = way === "out" && brush.createConicGradient;
      const stops = rainbow ? (round ? [...RAINBOW, RAINBOW[0]] : RAINBOW) : [css(colors.bar), css(colors.bar2)];
      stops.forEach((color, i) => fill.addColorStop(i / (stops.length - 1), color));
      if (brush === ctx) s.gradients.set(way, { key, fill });
      return fill;
    },
    gradients: new Map(),

    resize() {
      s.W = box.clientWidth;
      s.H = box.clientHeight;
      if (!s.W || !s.H) return;
      const { scale, pixels } = STEPS[quality];
      s.scale = Math.min(window.devicePixelRatio || 1, scale, Math.sqrt(pixels / (s.W * s.H)));
      canvas.width = Math.round(s.W * s.scale);
      canvas.height = Math.round(s.H * s.scale);
      ctx.setTransform(canvas.width / s.W, 0, 0, canvas.height / s.H, 0, 0);
      s.draw();
    },

    check() {
      const off = document.hidden || !near || peek || box.closest("[inert], [aria-hidden=true]") || (root.dataset.covered && box.closest(".pages"));
      s.shown = !off && s.W > 0;
      if (s.shown && !resting) again();
      const wanted = s.shown ? Object.keys(levels).sort() : [];
      if (wanted.join("\n") === tuned) return;
      tuned = wanted.join("\n");
      release?.();
      release = wanted.length ? window.DashHub.hearSpectrum(listen, wanted) : null;
      for (const source of ears.keys()) if (!wanted.includes(source)) ears.delete(source);
    },

    refresh() {
      const { w, art, apart, spot } = latest.current;
      const style = DRAW[w.style] ? w.style : apart === undefined ? "bars" : "ring";
      if (s.look?.style !== style) {
        s.sparks = s.waves = s.rows = s.rings = s.map = s.lag = undefined;
        s.since = s.due = undefined;
      }
      s.look = {
        style,
        gain: (w.sensitivity ?? 100) / 100,
        fall: 0.05 + ((w.smooth ?? 40) / 100) ** 1.5 * 0.75,
        count: w.count ?? 48,
        thick: clamp((w.thick ?? 60) / 100, 0.1, 1),
        mirror: Boolean(w.mirror),
        peaks: w.peaks !== false,
        cover: w.cover ?? "spin",
        light: w.light !== false,
      };
      s.round = ROUND.includes(style);
      s.apart = Boolean(apart);
      s.spot = spot;
      s.calm = still.matches || Boolean(box.closest(".desk.still"));
      levels = {};
      for (const { value, level = 100, on } of w.sources ?? [{ value: "all" }])
        if (on !== false && value) levels[/^(all$|(app|output|input):)/.test(value) ? value : "app:" + value] = level / 100;
      const src = art && ((s.look.cover !== "off" && s.round) || (w.palette ?? "cover") === "cover") ? art : "";
      if (src !== cover) {
        cover = src;
        if (!src) picture = null;
        else load(src);
      }
      recolor();
      s.check();
      s.draw();
    },

    // One picture outside the loop: at rest, or an example of the style where nothing plays yet.
    draw() {
      if (!s.look || !s.W || !resting) return;
      const example = peek || editing.value;
      const calm = s.calm;
      s.bands.fill(0);
      s.level = s.bass = s.mid = s.high = s.beat = 0;
      if (example) {
        s.sparks = s.waves = s.rows = s.rings = s.map = s.lag = s.tops = undefined;
        for (let i = 1; i <= 70; i++) {
          s.dt = 0.034;
          s.time = i * s.dt;
          pretend(s.bands, s.time);
          measure(i % 14 === 0);
          paint();
        }
      } else {
        s.dt = 0;
        paint();
      }
      s.calm = calm;
    },

    step(dt) {
      s.dt = dt;
      s.time += dt;
      const time = performance.now() / 1000;
      s.aim.fill(0);
      let recent = false;
      for (const [source, ear] of ears) {
        if (time - ear.at > 0.4) continue;
        recent = true;
        const gain = levels[source] ?? 0;
        for (let i = 0; i < BANDS; i++) s.aim[i] = Math.max(s.aim[i], ear.bands[i] * gain);
      }
      const up = 1 - Math.exp(-dt / (s.calm ? 0.12 : 0.02)),
        down = 1 - Math.exp(-dt / (s.calm ? Math.max(0.5, s.look.fall) : s.look.fall));
      let most = 0;
      for (let i = 0; i < BANDS; i++) {
        const aim = Math.min(1, s.aim[i] * s.look.gain);
        s.bands[i] += (aim - s.bands[i]) * (aim > s.bands[i] ? up : down);
        most = Math.max(most, s.bands[i], s.tops?.[i] ?? 0);
      }
      measure(false);
      s.turn += dt * (s.calm ? 0 : 0.25 + s.level * 0.5);
      resting = !recent && most < 0.006 && !s.sparks?.length && !s.waves?.length && !s.rings?.length && !(s.rows?.length && s.rows.some((row) => row.some((v) => v > 0.006)));
      if (resting) s.draw();
      else paint();
      return !resting;
    },

    dispose() {
      scenes.delete(s);
      release?.();
      size.disconnect();
      sight.disconnect();
      probe.remove();
      cover = "";
      if (!scenes.size) clearInterval(watch);
    },
  };

  function measure(hit) {
    const mean = (from, to) => {
      let sum = 0;
      for (let i = from; i < to; i++) sum += s.bands[i];
      return sum / (to - from);
    };
    s.bass = mean(0, 7);
    s.mid = mean(10, 28);
    s.high = mean(30, 46);
    s.level = s.bass * 0.4 + s.mid * 0.4 + s.high * 0.2;
    average += (s.bass - average) * Math.min(1, s.dt * 2.5);
    s.hit = !s.calm && (hit || (s.bass > average * 1.22 + 0.06 && s.time - hitAt > 0.22));
    if (s.hit) hitAt = s.time;
    s.beat = s.hit ? 1 : s.beat * Math.exp(-s.dt * 7);
  }

  function paint() {
    ctx.clearRect(0, 0, s.W, s.H);
    [s.X, s.Y, s.size] = s.spot(s.W, s.H);
    if (s.look.style !== "aurora" && s.look.style !== "heat") backlight(s);
    DRAW[s.look.style](s);
  }

  function recolor() {
    const { w } = latest.current;
    const palette = w.palette ?? "cover";
    const auto = palette === "cover" && picture ? picture.hues : [rgbOf("var(--accent)", probe), rgbOf("var(--accent-hi)", probe)];
    const pick = (value, fallback) => (value ? rgbOf(value, probe) : fallback);
    const bar = pick(w.bar, auto[0]);
    // A color picked alone is not blended with one that was not.
    const bar2 = pick(w.bar2, w.bar ? bar : auto[1]);
    const rainbow = palette === "rainbow" && !w.bar && !w.bar2;
    s.colors = { bar, bar2, rainbow, peak: pick(w.peak, rgbOf("var(--text)", probe)), glow: pick(w.glow, rainbow ? rgbOf(RAINBOW[4], probe) : bar) };
    s.tones = rainbow ? RAINBOW.map((color) => rgbOf(color, probe)) : [0, 0.35, 0.7, 1, 0.6, 0.2].map((part) => between(bar, bar2, part));
    s.paint = JSON.stringify(s.colors);
    s.disc = s.look.cover !== "off" && picture ? picture.disc : null;
  }

  function load(src) {
    const img = new Image();
    img.onload = () => {
      if (cover !== src) return;
      const small = Object.assign(document.createElement("canvas"), { width: 24, height: 24 }).getContext("2d", { willReadFrequently: true });
      small.drawImage(img, 0, 0, 24, 24);
      const round = Object.assign(document.createElement("canvas"), { width: 360, height: 360 });
      const brush = round.getContext("2d");
      brush.beginPath();
      brush.arc(180, 180, 179, 0, TURN);
      brush.clip();
      const side = Math.min(img.naturalWidth, img.naturalHeight) || 1;
      brush.drawImage(img, (img.naturalWidth - side) / 2, (img.naturalHeight - side) / 2, side, side, 0, 0, 360, 360);
      picture = { hues: huesOf(small.getImageData(0, 0, 24, 24).data, root.hasAttribute("data-light")), disc: round };
      recolor();
      s.draw();
    };
    img.onerror = () => {
      if (cover !== src) return;
      picture = null;
      recolor();
      s.draw();
    };
    img.src = src;
  }

  function listen(source, bands) {
    let ear = ears.get(source);
    if (!ear) ears.set(source, (ear = makeEar()));
    hear(ear, bands, performance.now() / 1000);
    const deaf = [...ears.values()].every((one) => one.deaf) ? ear.deaf : "";
    latest.current.tell(deaf);
    if (resting && !ear.bands.some((v) => v > 0.02)) return;
    if (resting) s.sparks = s.waves = s.rows = s.rings = undefined;
    resting = false;
    again();
  }

  const size = new ResizeObserver(() => {
    if (box.clientWidth !== s.W || box.clientHeight !== s.H) s.resize();
    s.check();
  });
  const sight = new IntersectionObserver(([entry]) => {
    near = entry.isIntersecting;
    s.check();
  });
  follow();
  scenes.add(s);
  s.refresh();
  s.resize();
  size.observe(box);
  sight.observe(box);
  // What hides a page (another page, a sheet, the screen saver) says nothing to its widgets.
  clearInterval(watch);
  watch = setInterval(check, 500);
  return s;
}

// ---- Widgets ----

const artOf = (m) => (m?.has ? `/p/media/art?t=${encodeURIComponent(`${m.title}|${m.artist}`)}` : "");

function Visual({ w, apart, spot = spotOf }) {
  const canvas = hooks.useRef(null),
    scene = hooks.useRef(null),
    latest = hooks.useRef(null);
  const [deaf, tell] = hooks.useState("");
  const art = artOf(state.value.media);
  latest.current = { w, art, apart, spot, tell };
  hooks.useLayoutEffect(() => {
    scene.current = makeScene(canvas.current, latest);
    return () => scene.current.dispose();
  }, []);
  hooks.useLayoutEffect(() => scene.current.refresh(), [JSON.stringify(w), art, apart, deck.value?.theme, ambient.value, editing.value]);
  return html`<div class="vz-stage">
		<canvas ref=${canvas} class="vz-canvas" />
		${deaf && html`<div class="vz-deaf"><${Empty} icon="volume-off" title=${t("visualizer.deaf")} hint=${t(deaf === "darwin" ? "visualizer.deaf_mac" : "visualizer.deaf_hint")} /></div>`}
	</div>`;
}

const Name = ({ m }) => html`<div class="vz-name"><b data-fit="0.6">${m.title || t("visualizer.untitled")}</b><span data-fit="0.6">${m.artist}</span></div>`;

function Tap({ w, view, full }) {
  if (full || w.expand === false) return null;
  return html`<button type="button" class="vz-tap" aria-label=${t("visualizer.open")} onClick=${() => !editing.value && openSheet(Sheet, { w, view })} />`;
}

function Sound({ w, full }) {
  const m = state.value.media;
  return html`<div class=${`vz${full ? " vz-full" : ""}${EDGES.includes(w.style) ? " vz-edges" : ""}`}>
		<${Visual} w=${w} spot=${ROUND.includes(w.style) ? (W, H) => spotOf(W, H, "", full ? 56 : 24, w.title && m?.has ? 30 : 0) : undefined} />
		${w.title && m?.has && html`<${Name} m=${m} />`}
		<${Tap} w=${w} view=${Sound} full=${full} />
	</div>`;
}

const LYRICS = { localAudio: true, lyrics: (m) => `/p/media/lyrics?${new URLSearchParams({ title: m.title, artist: m.artist ?? "", dur: m.dur ?? 0 })}` };

// Half of the width left free in the middle, bars included.
export const circle = (W, H) => Math.min(H * 0.47, W * 0.19);
export const placeOf = (W, H) => (W >= 560 && W / H >= 1.45 ? "around" : W / H >= 1.15 ? "side" : "stack");

// The middle and the radius of the circle. The canvas is the whole tile, so its light and its particles stop nowhere before the edges.
export function spotOf(W, H, at = "", margin = 0, foot = 0) {
  const edge = Math.min(margin, Math.min(W, H) * 0.2),
    wide = W - edge,
    high = H - edge - foot;
  if (at === "around") return [W / 2, H / 2, circle(wide, high)];
  if (at === "side") return [W - edge / 2 - wide * 0.21, H / 2, Math.min(wide * 0.42, high) / 2];
  if (at === "stack") return [W / 2, edge / 2 + high * 0.24, Math.min(wide, high * 0.48) / 2];
  return [W / 2, (H - foot) / 2, Math.min(wide, high) / 2];
}

function WithLyrics({ w, full }) {
  const box = hooks.useRef(null);
  const [auto, place] = hooks.useState("");
  hooks.useLayoutEffect(() => {
    const look = () => place(placeOf(box.current.clientWidth, box.current.clientHeight || 1));
    look();
    const size = new ResizeObserver(look);
    size.observe(box.current);
    return () => size.disconnect();
  }, []);
  const m = state.value.media;
  const at = w.place || auto;
  const around = at === "around";
  const quiet = m?.has && html`<div class="vz-song"><b data-fit="0.5">${m.title || t("visualizer.untitled")}</b><span data-fit="0.5">${m.artist}</span></div>`;
  return html`<div class=${`vz vz-with vz-${at}${full ? " vz-full" : ""}`} ref=${box}>
		${
      at &&
      html`<${Visual} key=${at} w=${w} apart=${true} spot=${(W, H) => spotOf(W, H, at, full ? 56 : 24)} />
			<div class="vz-lyrics">
				${m?.has && html`<${player.Lines} key=${at} m=${m} source=${LYRICS} style="dynamic" colors=${false} hideCredit=${w.hideCredit} hole=${around ? (W, H) => circle(W, H) * 2 : undefined}>${quiet}<//>`}
			</div>`
    }
		<${Tap} w=${w} view=${WithLyrics} full=${full} />
	</div>`;
}

const Sheet = ({ w, view: View }) => html`<${View} w=${w} full />`;

registerWidget("visualizer.sound", Sound);
registerWidget("visualizer.lyrics", WithLyrics);

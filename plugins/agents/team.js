const FPS = 8;
const SKINS = ["mint", "sky", "lilac", "candy", "sun", "snow", "gold", "night"];
const HATS = ["headphones", "cap", "beanie", "straw", "chef", "flowers", "cowboy", "frog", "pirate", "viking"];
const WALLS = {
  red: ["#4b2630", "#562d38"],
  mint: ["#23403a", "#274840"],
  sky: ["#22364c", "#263d56"],
  lilac: ["#35294a", "#3b2e53"],
  candy: ["#4a2a3a", "#553043"],
  sun: ["#4a3a22", "#554328"],
  snow: ["#2f3943", "#36424d"],
  gold: ["#463b1f", "#514524"],
  night: ["#22254a", "#282c56"],
  stuck: ["#4a3320", "#553b25"],
  asleep: ["#313131", "#3a3a3a"],
};
export const wallOf = (look, mood) => WALLS[mood in WALLS ? mood : look.skin] ?? WALLS.red;

const LEADS = { claude: { skin: "red" }, codex: { skin: "sky" }, gemini: { skin: "lilac" }, copilot: { skin: "mint" }, cursor: { skin: "snow" } };
const OTHER = { skin: "sun" };
export const leadLook = (agent) => LEADS[agent] ?? OTHER;

const looks = new Map();
export function lookOf(session, id, arrived) {
  const mine = looks.get(session) ?? new Map();
  looks.set(session, mine);
  if (!mine.has(id)) for (const one of [...arrived(), id]) if (!mine.has(one)) mine.set(one, { skin: SKINS[mine.size % SKINS.length], hat: HATS[mine.size % HATS.length] });
  return mine.get(id);
}

export const stuck = (x) => x.status === "working" && x.fails?.n > 2;
const RESTS = { approval: "ask", waiting: "ask", error: "sad", done: "happy" };
const PROUD = 300;
export const moodOf = (x, now) =>
  x.status === "done" && now - x.since > PROUD
    ? "asleep"
    : x.status !== "working"
      ? (RESTS[x.status] ?? "asleep")
      : stuck(x)
        ? "stuck"
        : x.act && x.act !== "agent"
          ? x.act
          : "think";

export function leftOf({ plan, typical, began }, now) {
  if (plan?.pace && plan.done < plan.n) {
    const open = plan.n - plan.done - (plan.since ? 1 : 0);
    return plan.pace * open + (plan.since ? plan.since + plan.pace - now : 0);
  }
  return typical && began ? began + typical - now : null;
}

export function shareOf({ status, plan, typical, began, stage }, now) {
  if (status === "done") return 1;
  if (plan) return (plan.done + (plan.since ? 0.4 : 0)) / plan.n;
  if (typical && began) return Math.min(0.92, Math.max(0.04, (now - began) / typical));
  return [0.06, 0.25, 0.55, 0.8][stage ?? 0];
}

const NAME = 24,
  SAY = 42,
  TIME = 20;

/** How many Dashys fit in a box, at which size, and with how much text. */
export function fitTeam(w, h, n) {
  for (let shown = Math.min(n, 8); shown > 0; shown--) {
    let best = null;
    for (let cols = 1; cols <= shown; cols++) {
      const cw = w / cols,
        ch = (h - (shown < n ? 24 : 0)) / Math.ceil(shown / cols);
      for (const side of [false, true])
        for (const say of [true, false]) {
          const text = NAME + TIME + (say ? SAY : 0);
          const k = Math.floor(
            side ? Math.min((cw - (say ? 170 : 110)) / 44, (ch - 6) / 34, ch < text + 6 ? 0 : 5) : Math.min((cw - 2) / 44, (ch - text - 14) / 34, cw < (say ? 168 : 96) ? 0 : 5)
          );
          const score = k + (say ? 2 : 0) + (side ? 0 : 1.5);
          if (k >= 2 && (!best || score > best.score)) best = { shown, cols, side, say, k, score };
        }
    }
    if (best) return best;
  }
  const k = Math.max(1, Math.min(4, Math.floor(Math.min(w / 30, h / 30))));
  return { shown: Math.max(1, Math.min(n, Math.floor(w / (30 * k)))), cols: n, side: false, say: false, k, bare: true };
}

export function fitRace(w, h, n) {
  for (let shown = Math.min(n, 8); shown > 0; shown--) {
    const lane = (h - (shown < n ? 24 : 0)) / shown;
    if (w >= 600 && lane >= 66) return { shown, kind: "wide", k: Math.min(3, Math.floor((lane - 4) / 30)) };
    if (w >= 220 && lane >= 108) return { shown, kind: "tall", k: Math.min(3, Math.floor((lane - 46) / 30)) };
    if (lane >= 36) return { shown, kind: w < 240 ? "bare" : "slim", k: lane >= 66 ? 2 : 1 };
  }
  return { shown: 1, kind: "bare", k: 1 };
}

const QUESTION = ["WWW", "..W", ".WW", ".W.", "...", ".W."],
  CALL = ["WW", "WW", "WW", "WW", "..", "WW"],
  SLEEP = ["WWW", "..W", ".W.", "WWW"];
const DESK = new Set(["write", "test", "run"]);

const POSES = {
  write: (t) => ({ focus: true, look: [1, Math.sin(t * 3) > 0 ? 1 : 0] }),
  run: (t) => ({ look: [1, 0], wide: t % 5 < 0.6 }),
  test: (t) => ({ look: [1, 0], wide: true, mouth: t % 6 < 0.5 }),
  read: (t) => ({ look: [Math.floor(t * 1.6) % 3, 1] }),
  search: (t) => ({ wide: true, look: [Math.round(Math.sin(t * 1.7) * 2), 0] }),
  think: (t) => ({ look: [t % 6 < 3 ? 1 : -1, -1] }),
  ask: (t) => ({ wide: true, mouth: t % 2 < 1 }),
  stuck: () => ({ dizzy: true, sad: true }),
  sad: () => ({ sad: true, tear: true }),
  happy: () => ({ happy: true }),
  asleep: () => ({ shut: true, asleep: true }),
};

function paint(s, t) {
  const { art, g, W, H, mood, look, room, run, late, live } = s;
  const { R } = art.pen(g);
  const base = H - 4,
    desk = DESK.has(mood) && W > 40 && !run,
    x = W / 2 - (desk ? 6 : 0);
  g.clearRect(0, 0, W, H);
  if (room) {
    const [wall, stripe] = wallOf(look, mood);
    R(0, 0, W, H, wall);
    R(0, base - 1, W, 5, "#5a4433");
    R(0, base - 1, W, 1, "#7a5c43");
    R(5, 6, 13, 10, "#00000038");
    R(6, 7, 11, 8, "#8fb9d8");
    R(11, 7, 1, 8, stripe);
    R(6, 11, 11, 1, stripe);
  }
  const still = ["asleep", "stuck", "sad"].includes(mood);
  const pose = POSES[mood in POSES ? mood : "run"](t);
  if (!live && DESK.has(mood)) pose.look = [1, -1];
  const top = art.drawPet(g, {
    x,
    base: mood === "happy" ? base - (Math.sin(t * 5) > 0.3 ? 1 : 0) : base,
    stage: 1,
    on: look,
    pose: {
      ...pose,
      squish: still ? 0 : Math.max(0, Math.sin(t * (mood === "write" ? 9 : 2.4))) * 0.06,
      shut: pose.shut || (!pose.happy && !pose.dizzy && t % 3.7 < 0.14),
      foot: run && !still && mood !== "ask" ? Math.sin(t * 7) : 0,
      sweat: late,
    },
    dir: 1,
    act: run && !still ? "walk" : mood === "stuck" || mood === "ask" || mood === "asleep" ? "front" : "",
    t,
  });
  const mark = (rows, color) => {
    const y = Math.max(0, top - 2 + Math.round(Math.sin(t * 3)));
    rows.forEach((row, j) => [...row].forEach((dot, i) => dot === "W" && R(x + 9 + i, y + j, 1, 1, color)));
  };
  if (mood === "stuck") mark(QUESTION, "#f0bd62");
  else if (mood === "ask") mark(CALL, "#f0bd62");
  else if (mood === "asleep") mark(SLEEP, "#b9c4cf");
  else if (mood === "think") for (let i = 0; i < 3; i++) Math.floor(t * 2) % 4 > i && R(x + 8 + i * 3, Math.max(1, top), 2, 2, "#b9c4cf");
  if (run || W < 40) return;
  if (mood === "read") {
    const b = x + 7,
      y = base - 10;
    R(b, y, 13, 8, "#4f7fb5");
    R(b + 1, y - 1, 5, 8, "#fff6e6");
    R(b + 7, y - 1, 5, 8, "#fff6e6");
    for (let i = 0; i < 3; i++) {
      R(b + 2, y + 1 + i * 2, 3, 1, "#a99f94");
      R(b + 8, y + 1 + i * 2, 3, 1, "#a99f94");
    }
    if (t % 4 < 0.3) R(b + 5, y - 2, 4, 9, "#fff");
  } else if (mood === "search") {
    const b = x + 9 + Math.round(Math.sin(t * 1.7) * 2),
      y = base - 13;
    R(b + 1, y, 5, 7, "#b9c4cf");
    R(b, y + 1, 7, 5, "#b9c4cf");
    R(b + 1, y + 1, 5, 5, "#a9dcf3");
    R(b + 2, y + 2, 1, 2, "#fff");
    for (let i = 0; i < 4; i++) R(b + 6 + i, y + 6 + i, 2, 2, "#8a5638");
  } else if (desk) {
    const d = x + 9;
    R(d, base - 7, 17, 2, "#8a5638");
    R(d + 1, base - 5, 2, 5, "#6e4430");
    R(d + 14, base - 5, 2, 5, "#6e4430");
    R(d + 3, base - 16, 12, 8, "#2b2e35");
    R(d + 4, base - 15, 10, 6, "#152230");
    R(d + 2, base - 8, 14, 1, "#b9c4cf");
    const beat = live ? t : 2;
    for (let i = 0; i < 3; i++) {
      const y = base - 14 + i * 2;
      if (mood === "write") R(d + 5, y, 2 + ((Math.floor(beat * 4) + i * 3) % 7), 1, ["#8dff7a", "#5fd8ff", "#ffd766"][i]);
      else if (mood === "test") {
        const ok = Math.floor(beat * 1.5) % 4 > i;
        R(d + 5, y, 1, 1, ok ? "#8dff7a" : "#6b7480");
        R(d + 7, y, 5, 1, ok ? "#b9c4cf" : "#47505c");
      } else if (i < 2) R(d + 5, y, i ? 2 + (Math.floor(beat * 2) % 5) : 6, 1, i ? "#8dff7a" : "#6b7480");
    }
  }
}

const scenes = new Set();
let timer = 0;
const tick = () => {
  const t = performance.now() / 1000;
  if (document.hidden) return;
  const covered = document.documentElement.dataset.covered;
  for (const s of scenes) if (s.art && s.seen && s.moves && (!covered || s.canvas.closest(".sheet"))) paint(s, t + s.phase);
};
const turn = () => {
  const needed = [...scenes].some((s) => s.seen && s.moves);
  if (needed === Boolean(timer)) return;
  timer = needed ? setInterval(tick, 1000 / FPS) : clearInterval(timer);
};
const eye = new IntersectionObserver((rows) => {
  for (const row of rows) for (const s of scenes) if (s.canvas === row.target) s.seen = row.isIntersecting;
  turn();
});

let art = null;
// Dashy comes from his own extension, and only once a screen shows him.
const fetched = () => (art ??= Promise.all([import("../pet/dashy.js"), import("../pet/sprites.js")]).then(([{ drawPet }, { pen }]) => ({ drawPet, pen })));

/** Shows a Dashy on a canvas. Returns {set, stop}, and `set` takes what paint() reads. */
export function show(canvas, first) {
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  const s = { canvas, g: canvas.getContext("2d"), phase: Math.random() * 20, seen: false, ...first };
  const set = (next) => {
    Object.assign(s, next, { moves: !next.still && !calm.matches && next.mood !== "asleep" });
    if (s.art) paint(s, s.moves ? performance.now() / 1000 + s.phase : 2);
    turn();
  };
  scenes.add(s);
  eye.observe(canvas);
  fetched().then(
    (found) => {
      s.art = found;
      if (scenes.has(s)) set(s);
    },
    () => (art = null)
  );
  const stop = () => {
    eye.unobserve(canvas);
    scenes.delete(s);
    turn();
  };
  return { set, stop };
}

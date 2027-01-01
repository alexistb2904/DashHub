import { painter } from "./art.js";
import { GAME_SECONDS, hasRoom } from "./game.js";

const FALLS = [
  { kind: "apple", points: 1, odds: 0.46 },
  { kind: "coin", points: 2, odds: 0.28 },
  { kind: "star", points: 5, odds: 0.06 },
  { kind: "cloud", points: -3, odds: 0.2 },
];
const go = (to, speed = 0.3) => ({ act: "walk", to, speed });
const climb = (to) => ({ act: "climb", to });
const wait = (act, d, more) => ({ act, d, ...more });
const still = matchMedia("(prefers-reduced-motion: reduce)");

/** What it does with the things it owns, and what comes out of them. */
const USES = {
  guitar: ["play", "note"],
  piano: ["play", "note"],
  drums: ["bang", "note"],
  decks: ["bang", "note", { wear: { hat: "headphones" } }],
  aquarium: ["look", "heart"],
  arcade: ["play", "star"],
  plant: ["look", "leaf"],
  telescope: ["look", "star"],
  desk: ["play", "heart"],
  easel: ["play", "heart"],
  trampoline: ["bounce", "star"],
  train: ["look", "heart"],
  throne: ["front", "star", { wear: { hat: "crown" } }],
  bath: ["hide", "bubble"],
  chest: ["jump", "coin"],
  rocket: ["shiver", "bolt"],
  campfire: ["look", "heart", { prop: "icecream" }],
  fountain: ["splash", "drop"],
  pond: ["splash", "drop"],
  well: ["look", "coin"],
  flowers: ["look", "heart"],
  hive: ["shiver", "bang"],
};
const DANCES = ["hop", "spin", "sway", "nod", "slide"];
const DIZZY_PATS = 6;
const RESTS = ["idle", "sleep", "look", "front", "hide"];

/** What moves on the canvas: the pet's own life, what it is asked to do, and the mini-game. */
export function stage(canvas) {
  const paint = painter(canvas);
  const P = { x: 0.6, lift: 0, dir: 1, act: "idle", t: 0, d: 1, to: 0, speed: 0.16, press: 0, blink: 0, fx: [], pose: { up: 0, squish: 0 }, rope: 1 };
  let queue = [],
    view = null,
    spots = {},
    game = null,
    rope = null,
    from = 1,
    clock = 0,
    last = 0,
    frame = 0,
    timer = 0,
    running = false,
    thunder = 0,
    room = null,
    sound = null,
    usual = 40,
    dropped = 0,
    pats = [],
    dim = false;

  /** The beat of the music: heard from the PC, else a steady one. */
  function beatNow() {
    if (!view.music) return null;
    const fresh = sound && clock - sound.heard < 1.5,
      period = (fresh && sound.period) || 0.52,
      turns = (clock - (fresh ? sound.at : 0)) / period,
      phase = turns - Math.floor(turns);
    return { n: Math.floor(turns) + (fresh ? sound.count : 0), phase, pulse: (1 - phase) ** 2, energy: fresh ? sound.energy : 0.5 };
  }
  const say = (kind, at = "pet", n = 1) => {
    for (let i = 0; i < n; i++) P.fx.push({ kind, at, age: -i * 0.18, life: 1.3, side: n > 1 ? i - (n - 1) / 2 : 0, seed: P.fx.length });
  };
  const next = () => {
    P.end?.();
    P.end = null;
    if (!queue.length) queue = wander();
    const step = queue.shift();
    P.t = P.d = 0;
    P.prop = P.wear = null;
    Object.assign(P, step);
    if (step.face) P.dir = step.face;
    step.fn?.();
  };
  const begin = (steps) => {
    wake();
    P.end = null;
    P.meal = false;
    queue = steps;
    next();
  };
  const run = (steps) => {
    begin([...toFloor(0, 0.4), ...steps]);
  };

  const toFloor = (floor, speed = 0.15) => (P.lift === floor ? [] : [go(spots.ladder, speed), climb(floor)]);
  const FLOOR = { corner: 1, attic: 1, loft: 2, dome: 2 };
  /** Goes to something it owns and uses it. */
  function use(slot, speed) {
    const look = view.s.on[slot];
    if (!look) return [...toFloor(FLOOR[slot] ?? 0, speed), go(spots[slot] ?? spots.window, speed), wait("look", 3)];
    const [act, kind, more] = USES[look] ?? ["look", "heart"];
    return [...toFloor(FLOOR[slot] ?? 0, speed), go(spots[slot], speed), wait(act, 4, { ...more, fn: () => say(kind, "pet", 2) })];
  }
  const sleep = (d) => wait("sleep", d, { face: -1 });
  /** What the weather, the hour and the season make it want to do outdoors. */
  function outing() {
    const { sky, season, temp } = view,
      bright = sky.phase === "day",
      out = (d, act, more) => [go(spots.out, 0.15), wait(act, d, more)];
    if (sky.kind === "rain") return out(6, "splash", { prop: "umbrella", fn: () => say("drop", "pet", 2) });
    if (sky.kind === "snow") return out(5, "hop", { prop: "snowball", fn: () => say("flake", "pet", 3) });
    if (sky.kind === "fog") return out(6, "look", { prop: "lantern" });
    if (temp != null && temp <= 2 && Math.random() < 0.6) return out(3, "shiver", { wear: { neck: "scarf" }, fn: () => say("flake", "pet", 2) });
    if (sky.phase === "night") return out(7, "look", { fn: () => say("star") });
    if (temp >= 25 && bright && sky.kind === "clear") return out(8, "look", { prop: "icecream", wear: { face: "shades" } });
    if (season === "spring" && bright) return out(6, "hop", { prop: "butterfly" });
    if (season === "autumn" && bright) return out(4, "jump", { fn: () => say("leaf", "pet", 3) });
    if (season === "winter") return out(5, "hop", { prop: "snowball" });
    return out(5, "look", { fn: () => sky.phase === "dusk" && say("heart") });
  }

  function wander() {
    const r = Math.random(),
      { sky, level, s } = view;
    const home = toFloor(0);
    if (view.sleepy) return [...home, go(spots.bed, 0.14), sleep(20)];
    if (still.matches) return [wait("idle", 8)];
    if (sky.kind === "storm") return [...home, go(spots.bed, 0.4), wait("hide", 8, { face: -1 })];
    if (view.music && r < 0.8) {
      const loud = beatNow().energy,
        move = loud < 0.3 ? "sway" : DANCES[Math.floor(Math.random() * DANCES.length)];
      const wear = Math.random() < 0.3 ? { hat: "headphones" } : loud > 0.7 && Math.random() < 0.5 ? { face: "visor" } : null;
      return [wait("dance", 4 + Math.random() * 4, { move, wear, calm: loud < 0.3, fn: () => say("note") })];
    }
    if (view.mood === "hungry" && r < 0.5) return [...home, go(spots.bowl.x - 11 / paint.width, 0.14), wait("look", 3, { fn: () => say("bowl") })];
    if (view.mood === "bored" && r < 0.4) return [wait("look", 3, { fn: () => say("ball") })];
    if (Math.random() < 0.34) return [...home, ...outing()];
    if (sky.kind !== "clear" && Math.random() < 0.35 && !P.lift) return [go(spots.window, 0.14), wait("look", 4)];
    if (view.guest && !P.lift && Math.random() < 0.3) return [go(spots.out, 0.15), wait("hop", 3, { fn: () => say("heart") })];
    if (level && Math.random() < 0.45) {
      const slots = ["corner", "attic", "loft", "dome"].filter((slot) => s.on[slot] && hasRoom(s, slot));
      if (slots.length) return use(slots[Math.floor(Math.random() * slots.length)], 0.14);
      if (!P.lift) return [...toFloor(1), go(spots.window, 0.13), wait("look", 4)];
    }
    if (P.lift) return home;
    if (Math.random() < 0.4)
      return [
        [wait("yawn", 1.8)],
        [wait("sneeze", 1.2, { fn: () => say("bubble") })],
        [wait("look", 6, { prop: "book" })],
        [wait("play", 5, { prop: "juggle" })],
        [wait("spin", 1.4)],
        [wait("hop", 1.6, { fn: () => say("heart") })],
      ][Math.floor(Math.random() * 6)];
    if (Math.random() < 0.3) return [wait("idle", 1 + Math.random() * 3)];
    return [go(spots.left + Math.random() * (spots.right - spots.left), 0.13)];
  }

  const shows = {
    eat: () =>
      run([
        wait("idle", 0.1, { fn: () => (P.meal = true) }),
        go(spots.bowl.x - 11 / paint.width, 0.4),
        wait("eat", 2, { face: 1, end: () => ((P.meal = false), say("heart", "pet", 3)) }),
      ]),
    water: () => run([go(spots.tree.x + 14 / paint.width, 0.4), wait("water", 1.6, { face: -1, fn: () => say("drop", "tree", 3), end: () => say("leaf", "tree", 2) })]),
    pick: () => run([go(spots.tree.x + 14 / paint.width, 0.4), wait("jump", 1.2, { face: -1, fn: () => say("apple", "tree"), end: () => say("coin", "pet", 3) })]),
    nap: () => run([go(spots.bed, 0.3), sleep(6)]),
    gift: () => run([wait("jump", 1.4, { fn: () => say("coin", "pet", 3) })]),
    buy: () => run([wait("front", 2.6, { fn: () => say("star", "pet", 3) })]),
    put: () => run([wait("front", 2)]),
    pat: () => {
      P.press = 1;
      pats = [...pats.filter((at) => clock - at < 2.5), clock];
      if (pats.length >= DIZZY_PATS) {
        pats = [];
        say("star", "pet", 3);
        return run([wait("dizzy", 2.6)]);
      }
      say("heart");
      if (P.act === "sleep") run([wait("look", 2)]);
    },
    greet: () => run([go(spots.out, 0.5), wait("jump", 1.6, { fn: () => say("heart", "pet", 3) })]),
    level: () => run([wait("spin", 2.2, { fn: () => say("star", "pet", 5) })]),
    goal: () => run([wait("jump", 1.6, { fn: () => say("star", "pet", 4) })]),
  };

  /** What happens when something of the scene is touched. */
  const touched = {
    lamp: () => {
      dim = !dim;
      run([wait("look", 1)]);
    },
    window: () => run([go(spots.window, 0.35), wait("look", 3)]),
    picture: () => run([go(spots.picture, 0.35), wait("look", 2.5, { fn: () => say(view.s.on.picture === "record" ? "note" : "heart") })]),
    shelf: () =>
      run([
        go(spots.shelf.x, 0.35),
        wait(["speaker", "turntable"].includes(view.s.on.shelf) ? "dance" : "look", 3, {
          move: "hop",
          fn: () => say(["speaker", "turntable"].includes(view.s.on.shelf) ? "note" : "heart"),
        }),
      ]),
    sky: () => run([go(spots.out, 0.4), view.sky.phase === "night" ? wait("look", 3, { fn: () => say("star", "pet", 3) }) : wait("hop", 3, { wear: { face: "shades" } })]),
    roof: () => run([wait("jump", 1.2, { fn: () => say(view.s.on.top === "dragon" ? "bolt" : "star") })]),
    yard: () => run([go(spots.yard, 0.4), ...use("yard").slice(-1)]),
  };
  for (const slot of ["corner", "attic", "loft", "dome"]) touched[slot] = () => begin(use(slot, 0.45));

  /** How it moves to the beat. */
  function dance(beat) {
    const { n, phase, pulse, energy } = beat,
      up = Math.sin(phase * Math.PI),
      side = n % 2 ? 1 : -1;
    if (P.move === "spin") P.dir = Math.floor((n + phase) * 2) % 2 ? 1 : -1;
    return {
      hop: { up: up * (0.2 + energy * 0.25), squish: pulse * 0.16 },
      spin: { up: up * 0.14 },
      sway: { shift: Math.sin((n + phase) * Math.PI) * 4, squish: 0.04 },
      nod: { squish: pulse * (0.2 + energy * 0.14) },
      slide: { shift: side * (1 - pulse) * 5, foot: Math.sin(phase * Math.PI * 2), squish: pulse * 0.08 },
    }[P.move ?? "hop"];
  }

  function pose() {
    const walk = P.act === "walk" || P.act === "pull" || P.act === "climb" || !!game;
    const steps = P.act === "dance" ? dance(beatNow() ?? { n: Math.floor(P.t * 2), phase: (P.t * 2) % 1, pulse: 0.3, energy: 0.5 }) : null;
    if (["spin", "dizzy"].includes(P.act)) P.dir = Math.floor(P.t * (P.act === "spin" ? 9 : 5)) % 2 ? 1 : -1;
    const beat =
      P.act === "bounce"
        ? Math.abs(Math.sin(P.t * 4)) * 2
        : ["jump", "spin"].includes(P.act)
          ? Math.abs(Math.sin(P.t * 5))
          : ["splash", "hop"].includes(P.act)
            ? Math.max(0, Math.sin(P.t * 5))
            : 0;
    P.shake = P.act === "shiver" || (P.act === "hide" && clock % 11 < 1.5) ? Math.sin(clock * 38) * 0.9 : P.act === "dizzy" ? Math.sin(clock * 9) * 2 : (steps?.shift ?? 0);
    const hits = P.act === "bang" ? Math.abs(Math.sin(P.t * 9)) : P.act === "play" ? Math.abs(Math.sin(P.t * 6)) * 0.5 : P.act === "sneeze" && P.t > 0.6 && P.t < 0.9 ? 1.6 : 0;
    const asleep = P.act === "sleep";
    return {
      asleep,
      dizzy: P.act === "dizzy",
      shut: asleep || P.act === "hide" || P.blink < 0.13 || (P.act === "yawn" && P.t > 0.3) || (P.act === "sneeze" && P.t > 0.3) || (P.act === "dance" && P.calm),
      up: walk && P.act !== "climb" ? Math.abs(Math.sin(clock * 11)) * 0.12 : steps ? (steps.up ?? 0) : beat * (P.act === "jump" ? 0.6 : 0.3),
      squish:
        P.press * 0.32 +
        (steps?.squish ?? 0) +
        hits * 0.14 -
        (P.act === "yawn" ? Math.sin(Math.min(1, P.t / 1.6) * Math.PI) * 0.16 : 0) +
        (P.act === "eat" ? (Math.sin(P.t * 12) + 1) * 0.06 : 0) +
        (asleep ? 0.12 + Math.sin(clock * 1.6) * 0.05 : P.act === "hide" ? 0.2 : Math.sin(clock * 2.4) * 0.03),
      foot: walk ? Math.sin(clock * 11) : (steps?.foot ?? 0),
      mouth: (P.act === "eat" && Math.sin(P.t * 12) > 0) || (P.act === "yawn" && P.t > 0.3 && P.t < 1.4) || P.act === "bounce",
      sad: !game && ["hungry", "bored"].includes(view.mood) && P.act !== "eat",
      ball: null,
    };
  }

  function live(dt) {
    P.t += dt;
    P.press = Math.max(0, P.press - dt * 4);
    P.blink = (P.blink + dt) % 3.4;
    for (const f of P.fx) f.age += dt;
    P.fx = P.fx.filter((f) => f.age < f.life);
    if (rope) {
      P.rope = rope();
      const to = P.rope - 15 / paint.width,
        step = 2.6 * dt,
        gap = to - P.x;
      const pulls = P.rope < from;
      P.dir = pulls ? -1 : 1;
      P.x = Math.abs(gap) <= step || pulls ? to : P.x + Math.sign(gap) * step;
      return;
    }
    if (view.sky.kind === "storm" && Math.floor(clock / 11) !== thunder) {
      thunder = Math.floor(clock / 11);
      if (!["sleep", "eat"].includes(P.act)) say("bang");
    }
    if (P.act === "walk") {
      const gap = P.to - P.x,
        step = P.speed * dt;
      if (Math.abs(gap) <= step) {
        P.x = P.to;
        next();
      } else {
        P.dir = Math.sign(gap);
        P.x += Math.sign(gap) * step;
      }
    } else if (P.act === "climb") {
      const gap = P.to - P.lift,
        step = dt * 0.9;
      P.lift += Math.sign(gap) * step;
      if (Math.abs(gap) <= step) {
        P.lift = P.to;
        next();
      }
    } else if (P.t > P.d) next();
  }

  function fall(dt) {
    const done = 1 - game.left / game.total;
    game.left -= dt;
    game.next -= dt;
    P.dir = game.to > game.x + 0.01 ? 1 : game.to < game.x - 0.01 ? -1 : P.dir;
    game.x += (game.to - game.x) * Math.min(1, dt * 14);
    if (game.next <= 0 && game.left > 1.2) {
      let r = Math.random();
      const what = FALLS.find((f) => (r -= f.odds) < 0) ?? FALLS[0];
      game.falls.push({ ...what, x: 0.08 + Math.random() * 0.84, y: 0, v: 0.42 + done * 0.4 + Math.random() * 0.12 });
      game.next = 0.7 - done * 0.36;
    }
    const reach = 13 / paint.width;
    for (const f of game.falls) {
      f.y += f.v * dt;
      if (f.y < 0.86 || f.y > 1.02 || Math.abs(f.x - game.x) > reach) continue;
      f.y = 2;
      game.score = Math.max(0, game.score + f.points);
      game.fx.push({ kind: f.points > 0 ? "heart" : "bolt", x: f.x, age: 0 });
      P.press = 0.6;
    }
    game.falls = game.falls.filter((f) => f.y < 1.02);
    for (const f of game.fx) f.age += dt;
    game.fx = game.fx.filter((f) => f.age < 0.6);
    if (game.left <= 0) {
      const { done: end, score } = game;
      P.x = game.x = 0.5;
      game = null;
      end(score);
    }
  }

  function render() {
    if (game) paint.meadow({ ...view, pet: P }, game, clock);
    else spots = paint.draw({ ...view, pet: P, meal: P.meal, asleep: P.pose.asleep, beat: still.matches ? null : beatNow(), dim }, clock);
  }

  const pace = () => {
    if (game || rope) return 60;
    if (still.matches) return 3;
    if (view.resting) return 6;
    const light = document.documentElement.dataset.graphics === "performance";
    return view.music || P.fx.length || P.press || !RESTS.includes(P.act) ? (light ? 12 : 20) : light ? 8 : 12;
  };
  /** Asks for the next picture. The wait is a timer, because each frame asked for wakes the whole page, up to 144 times a second. */
  function wake(wait = 0) {
    const ask = () => (frame = requestAnimationFrame(tick));
    clearTimeout(timer);
    cancelAnimationFrame(frame);
    if (running) wait ? (timer = setTimeout(ask, wait)) : ask();
  }

  function tick(at) {
    const dt = Math.min(0.4, last ? (at - last) / 1000 : 0);
    last = at;
    clock += dt;
    if (game) fall(dt);
    if (!game) live(dt);
    P.pose = pose();
    render();
    if (room) {
      const wide = canvas.clientWidth,
        x = Math.min(0, Math.max(room.w - wide, room.w / 2 - spots.pet.x * wide));
      const y = Math.max(0, canvas.clientHeight * (1 - spots.pet.y) - room.h * 0.4);
      canvas.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px)`;
    }
    const fps = pace();
    wake(fps === 60 ? 0 : 1000 / fps - 8);
  }

  return {
    set(next) {
      const woke = view?.sleepy && !next.sleepy;
      view = next;
      if (!spots.pet) spots = paint.draw({ ...view, pet: P }, 0);
      if (woke && P.act === "sleep") P.d = 0;
    },
    /** `near`: a tile too small for the whole house follows the pet closely. */
    size(w, h, dpr, near, covered) {
      room = near ? { w, h } : null;
      if (!near) canvas.style.transform = "";
      if (paint.size(near ? w * 2.2 : w, near ? Math.max(h, w * 2.2) : h, dpr, covered) && spots.pet) render();
    },
    show: (what) => shows[what]?.(),
    play(done) {
      P.lift = 0;
      P.fx = [];
      game = { x: 0.5, to: 0.5, left: GAME_SECONDS, total: GAME_SECONDS, score: 0, falls: [], fx: [], next: 0.4, done };
      wake();
    },
    stop: () => (game = null),
    steer: (x) => game && (game.to = Math.min(0.95, Math.max(0.05, x))),
    nudge: (by) => game && (game.to = Math.min(0.95, Math.max(0.05, game.to + by))),
    /** Runs to the edge, then in front of it. `edge` answers where the pages are, in widths of the canvas. */
    pull(edge) {
      if (!edge && !rope) return;
      rope = edge;
      from = edge?.();
      P.lift = 0;
      P.fx = [];
      queue = [];
      P.end = null;
      P.act = edge ? "pull" : "idle";
      P.t = P.d = 0;
      if (!edge) P.x = 0.6;
      wake();
    },
    at: (x, y) => paint.at(x, y),
    /** Something of the scene was touched, or the ground itself: it goes there. */
    touch(what, x, y) {
      if (touched[what]) return touched[what]();
      const [ground, ...above] = spots.floors ?? [];
      if (ground == null || y > ground + 0.06) return;
      const inside = x > spots.home[0] && x < spots.home[1],
        floor = inside ? above.filter((line) => y < line).length : 0;
      begin([...toFloor(floor, 0.45), go(inside ? Math.min(spots.right, Math.max(spots.left, x)) : Math.min(0.97, Math.max(0.03, x)), 0.45), wait("look", 1.5)]);
    },
    /** The measures of the sound of the PC, about ten times a second. */
    hear([, , , energy, , , , attack, strength, , , , , , , , period, ago]) {
      const long = strength > 25 ? period / 1000 : 0,
        at = clock - ago / 1000,
        count = sound ? sound.count + Math.round((at - sound.at) / (long || 0.52)) : 0;
      sound = { heard: clock, energy: energy / 100, period: long, at: long ? at : (sound?.at ?? 0), count: long ? count : (sound?.count ?? 0) };
      if (energy > 74 && attack > 40 && usual < 52 && clock - dropped > 8 && !game && !view.sleepy && !still.matches) {
        dropped = clock;
        run([wait("bounce", 1.6, { fn: () => say("star", "pet", 5) })]);
      }
      usual += (energy - usual) * 0.08;
    },
    start() {
      if (running) return;
      running = true;
      last = 0;
      wake();
    },
    pause() {
      running = false;
      wake();
    },
  };
}

const HOUR = 3600;
const STEP = HOUR / 2;
const AWAY_MAX = 14 * 24 * HOUR;
// Too tired, it sleeps until it has enough energy again, whatever the hour.
const TIRED_AT = 25;
const AWAKE_AT = 50;
const WET_FOR = 8 * HOUR;
const RIPE_AFTER = 6 * HOUR;
export const GROWN = 72;
export const GAME_SECONDS = 25;

export const FOODS = [
  { id: "apple", price: 0, food: 20, joy: 0 },
  { id: "soup", price: 4, food: 45, joy: 5 },
  { id: "cake", price: 8, food: 25, joy: 25 },
];

const item = (slot, id, price, level = 1) => ({ id: `${slot}.${id}`, slot, look: id, price, level });
export const ITEMS = [
  item("skin", "mint", 60),
  item("skin", "sky", 80, 2),
  item("skin", "lilac", 100, 3),
  item("skin", "sun", 120, 4),
  item("skin", "snow", 140, 5),
  item("skin", "night", 220, 7),
  item("skin", "candy", 260, 9),
  item("skin", "gold", 600, 12),
  item("skin", "rainbow", 900, 15),
  item("hat", "beanie", 30),
  item("hat", "cap", 35),
  item("hat", "party", 40),
  item("hat", "straw", 45, 2),
  item("hat", "flowers", 50, 2),
  item("hat", "santa", 60, 2),
  item("hat", "bunny", 60, 2),
  item("hat", "chef", 70, 3),
  item("hat", "witch", 70, 3),
  item("hat", "headphones", 90, 3),
  item("hat", "pirate", 90, 4),
  item("hat", "cowboy", 100, 5),
  item("hat", "viking", 120, 6),
  item("hat", "frog", 130, 7),
  item("hat", "crown", 300, 8),
  item("hat", "astronaut", 280, 10),
  item("hat", "halo", 350, 13),
  item("face", "glasses", 40),
  item("face", "shades", 70, 3),
  item("face", "patch", 60, 4),
  item("face", "hearts", 80, 4),
  item("face", "moustache", 90, 5),
  item("face", "monocle", 110, 6),
  item("face", "visor", 180, 9),
  item("neck", "scarf", 40),
  item("neck", "bowtie", 45, 2),
  item("neck", "tie", 60, 3),
  item("neck", "medal", 90, 4),
  item("neck", "cape", 160, 5),
  item("neck", "bell", 80, 6),
  item("neck", "pearls", 160, 8),
  item("pack", "bag", 60, 2),
  item("pack", "balloon", 80, 3),
  item("pack", "shell", 110, 4),
  item("pack", "sword", 140, 5),
  item("pack", "wings", 220, 6),
  item("pack", "fairy", 280, 8),
  item("pack", "jetpack", 380, 11),
  item("house", "house", 200, 3),
  item("house", "manor", 700, 6),
  item("house", "castle", 1600, 10),
  item("roof", "blue", 60),
  item("roof", "green", 60),
  item("roof", "slate", 60),
  item("roof", "pink", 90, 4),
  item("roof", "night", 180, 8),
  item("roof", "gold", 450, 12),
  item("wall", "mint", 50),
  item("wall", "sky", 50),
  item("wall", "rose", 50),
  item("wall", "brick", 90, 3),
  item("wall", "stars", 120, 4),
  item("wall", "jungle", 130, 5),
  item("wall", "waves", 160, 7),
  item("rug", "sea", 30),
  item("rug", "sun", 30),
  item("rug", "check", 50, 2),
  item("rug", "rainbow", 90, 5),
  item("bed", "forest", 40),
  item("bed", "rose", 40),
  item("bed", "cloud", 130, 5),
  item("bed", "royal", 260, 9),
  item("lamp", "paper", 60, 2),
  item("lamp", "neon", 90, 4),
  item("lamp", "disco", 180, 5),
  item("picture", "painting", 40),
  item("picture", "clock", 60, 2),
  item("picture", "calendar", 60, 2),
  item("picture", "moon", 90, 3),
  item("picture", "portrait", 90, 4),
  item("picture", "record", 200, 8),
  item("shelf", "cactus", 40),
  item("shelf", "thermometer", 80, 2),
  item("shelf", "forecast", 140, 3),
  item("shelf", "turntable", 110, 3),
  item("shelf", "speaker", 130, 4),
  item("shelf", "robot", 160, 6),
  item("corner", "plant", 40, 3),
  item("corner", "guitar", 80, 3),
  item("corner", "aquarium", 120, 4),
  item("corner", "arcade", 220, 5),
  item("corner", "drums", 280, 7),
  item("corner", "piano", 340, 9),
  item("attic", "telescope", 150, 6),
  item("attic", "desk", 200, 6),
  item("attic", "easel", 160, 7),
  item("attic", "trampoline", 260, 8),
  item("loft", "train", 420, 10),
  item("loft", "throne", 500, 11),
  item("loft", "decks", 700, 13),
  item("dome", "bath", 420, 10),
  item("dome", "chest", 450, 11),
  item("dome", "rocket", 900, 14),
  item("yard", "flowers", 30),
  item("yard", "mailbox", 35),
  item("yard", "gnome", 70, 2),
  item("yard", "campfire", 80, 3),
  item("yard", "pond", 150, 3),
  item("yard", "lights", 100, 4),
  item("yard", "hive", 90, 4),
  item("yard", "scarecrow", 80, 5),
  item("yard", "well", 140, 6),
  item("yard", "fountain", 300, 9),
  item("branch", "birdhouse", 50, 2),
  item("branch", "swing", 80, 3),
  item("branch", "lanterns", 110, 5),
  item("branch", "cabin", 400, 9),
  item("top", "flag", 50, 2),
  item("top", "weathercock", 60, 3),
  item("top", "dish", 90, 4),
  item("top", "nest", 120, 6),
  item("top", "dragon", 900, 14),
  item("air", "kite", 70, 3),
  item("air", "hotair", 220, 6),
  item("air", "blimp", 380, 9),
  item("under", "burrow", 60, 2),
  item("under", "bones", 90, 4),
  item("under", "crystals", 180, 7),
  item("under", "metro", 500, 11),
];
const byId = new Map(ITEMS.map((x) => [x.id, x]));
export const itemOf = (id) => byId.get(id);

export const SHELVES = [
  { id: "outfit", icon: "shirt", slots: ["skin", "hat", "face", "neck", "pack"] },
  { id: "home", icon: "home", slots: ["house", "roof", "wall", "rug", "bed", "lamp", "picture", "shelf", "corner", "attic", "loft", "dome"] },
  { id: "yard", icon: "plant", slots: ["yard", "branch", "top", "air", "under"] },
];
export const floorsOf = (s) => ({ house: 1, manor: 2, castle: 3 })[s.on.house] ?? 0;
const FLOORS = { corner: 1, attic: 2, loft: 3, dome: 3 };
/** Some slots need a larger house, and one a larger tree. */
export const hasRoom = (s, slot) => (slot === "branch" ? treeStage(s.tree) > 2 : floorsOf(s) >= (FLOORS[slot] ?? 0));
/** Outfits stay a surprise until their level. */
export const isSecret = (s, x) => SHELVES[0].slots.includes(x.slot) && !s.own.includes(x.id) && levelOf(s.xp) < x.level;

const day = (w) => w.phase !== "night",
  dark = (w) => w.phase === "night",
  rainy = (w) => w.kind === "rain" || w.kind === "storm",
  warm = (w) => w.season === "spring" || w.season === "summer";
/** Who may come by. `icons` hint at when, for those not met yet. */
export const GUESTS = [
  { id: "cat", icons: ["sun", "moon"], when: (w) => !rainy(w) },
  { id: "bird", icons: ["sun"], when: (w) => day(w) && !rainy(w) },
  { id: "butterfly", icons: ["plant", "sun"], when: (w) => day(w) && warm(w) && w.kind === "clear" },
  { id: "snail", icons: ["rain"], when: rainy },
  { id: "hedgehog", icons: ["moon"], when: (w) => dark(w) && w.kind !== "snow" },
  { id: "owl", icons: ["moon", "leaf"], when: (w, s) => dark(w) && treeStage(s.tree) > 2 },
  { id: "bee", icons: ["sun", "home"], when: (w, s) => day(w) && !rainy(w) && ["hive", "flowers"].includes(s.on.yard) },
  { id: "frog", icons: ["drop", "home"], when: (w, s) => ["pond", "fountain", "well"].includes(s.on.yard) },
  { id: "mole", icons: ["arrow-down", "home"], when: (_, s) => Boolean(s.on.under) },
  { id: "fox", icons: ["leaf", "snowflake"], when: (w) => !warm(w) },
  { id: "penguin", icons: ["snow"], when: (w) => w.kind === "snow" || w.season === "winter" },
  { id: "ghost", icons: ["moon", "fog"], when: (w) => dark(w) && ["fog", "storm", "cloud"].includes(w.kind) },
  { id: "dino", icons: ["star", "arrow-down"], when: (_, s) => s.on.under === "bones" },
  { id: "alien", icons: ["star", "moon"], rare: true, when: (w) => dark(w) && w.kind === "clear" },
];
const STAYS = 15 * 60;
const luck = (n) => {
  const v = Math.sin(n * 91.7 + 3.1) * 43758.5453;
  return v - Math.floor(v);
};
/** The visitor of this quarter of an hour, the same on every screen. */
export function guestOf(s, world, now) {
  const turn = Math.floor(now / STAYS);
  if (luck(turn) > 0.7) return null;
  const able = GUESTS.filter((x) => x.when(world, s) && (!x.rare || luck(turn + 0.7) < 0.35));
  const who = able[Math.floor(luck(turn + 0.3) * able.length)];
  return who ? { id: who.id, new: !s.met?.includes(who.id), met: s.hello === turn } : null;
}

const GOALS = [
  { id: "eat", n: 3, icon: "bowl" },
  { id: "play", n: 2, icon: "gamepad" },
  { id: "score", n: 25, icon: "trophy" },
  { id: "pat", n: 10, icon: "heart" },
  { id: "greet", n: 2, icon: "eye" },
  { id: "nap", n: 1, icon: "moon" },
  { id: "tree", n: 1, icon: "plant" },
];
export const GOAL_COINS = 15;
/** The three small goals of the day, with how far they are. */
export function goalsOf(s, now) {
  const date = dayOf(now),
    from = Math.floor(luck(Number(date.replaceAll("-", ""))) * GOALS.length);
  return [0, 2, 4].map((i) => {
    const goal = GOALS[(from + i) % GOALS.length];
    return { ...goal, done: Math.min(goal.n, s.did?.day === date ? (s.did[goal.id] ?? 0) : 0) };
  });
}

export const fresh = (now) => ({
  v: 1,
  born: now,
  at: now,
  stopped: 0,
  food: 70,
  joy: 70,
  rest: 90,
  xp: 0,
  coins: 40,
  tree: 6,
  wet: now + WET_FOR,
  picked: now,
  gift: "",
  paid: 0,
  streak: 0,
  best: 0,
  hello: 0,
  doze: false,
  met: [],
  did: {},
  own: [],
  on: {},
});

const cap = (v) => Math.min(100, Math.max(0, v));
export const bedtime = (at) => {
  const hour = new Date(at * 1000).getHours();
  return hour >= 22 || hour < 7;
};
/** Whether it sleeps by itself: the night alone is no reason while the PC is on. */
export const drowsy = (s, at, alone) => Boolean(s.doze || (alone && bedtime(at)));
export const dayOf = (at) => {
  const d = new Date(at * 1000);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

function tire(out, from, to) {
  for (let t = Math.max(from, to - AWAY_MAX); t < to; t += STEP) {
    const hours = Math.min(STEP, to - t) / HOUR,
      asleep = bedtime(t);
    out.food = cap(out.food - hours * (asleep ? 1.5 : 4));
    out.joy = cap(out.joy - hours * (asleep ? 1 : 3));
    out.doze = out.rest < (out.doze ? AWAKE_AT : TIRED_AT);
    out.rest = cap(out.rest + hours * (asleep ? 12 : out.doze ? 8 : -4.5));
  }
}

/**
 * The state as it is at `now`: hunger, fatigue and the tree only depend on the time gone by, so every screen finds the same one alone.
 * The needs stay as they were from `s.stopped`, when it lost its last widget and screensaver, except on a screen that shows it anyway since `shown`.
 */
export function live(s, now, shown = now) {
  const out = { ...s };
  tire(out, s.at, s.stopped || now);
  if (s.stopped) tire(out, Math.max(s.at, shown), now);
  out.tree = Math.min(GROWN, s.tree + Math.max(0, Math.min(now, s.wet) - s.at) / HOUR);
  out.at = Math.max(s.at, now);
  return out;
}

export const levelOf = (xp) => Math.floor(Math.sqrt(xp / 10)) + 1;
const xpFor = (level) => 10 * (level - 1) ** 2;
export const progress = (xp) => {
  const level = levelOf(xp);
  return (xp - xpFor(level)) / (xpFor(level + 1) - xpFor(level));
};
export const stageOf = (xp) => [3, 6, 11].filter((level) => levelOf(xp) >= level).length;
export const treeStage = (tree) => (tree < 4 ? 0 : tree < 16 ? 1 : tree < 36 ? 2 : tree < GROWN ? 3 : 4);
export const ripe = (s, now) => s.tree >= GROWN && now - s.picked >= RIPE_AFTER;
export const thirsty = (s, now) => s.tree < GROWN && s.wet - now < HOUR;
export const mood = (s) => (s.food < 25 ? "hungry" : s.doze ? "tired" : s.joy < 25 ? "bored" : (s.food + s.joy + s.rest) / 3 > 65 ? "happy" : "fine");
export const giftReady = (s, now) => s.gift !== dayOf(now);
export const giftOf = (s, now) => (15 + 5 * Math.min(7, s.gift === dayOf(now - 24 * HOUR) ? s.streak : 0)) * (bigDay(s.born, now) ? 2 : 1);

/** Easter Sunday, by the Gregorian computus. */
export function easter(year) {
  const a = year % 19,
    b = Math.floor(year / 100),
    c = year % 100,
    h = (19 * a + b - Math.floor(b / 4) - Math.floor((b - Math.floor((b + 8) / 25) + 1) / 3) + 15) % 30,
    l = (32 + 2 * (b % 4) + 2 * Math.floor(c / 4) - h - (c % 4)) % 7,
    m = Math.floor((a + 11 * h + 22 * l) / 451),
    n = h + l - 7 * m + 114;
  return new Date(year, Math.floor(n / 31) - 1, (n % 31) + 1);
}

const FEASTS = [
  ["newyear", 12, 31, 2],
  ["valentine", 2, 13, 2],
  ["halloween", 10, 24, 8],
  ["christmas", 12, 1, 30],
];
const DAY_MS = 86400000;
/** What is celebrated around that day, for its decorations. */
export function feastOf(born, at) {
  const d = new Date(at * 1000),
    b = new Date(born * 1000),
    today = new Date(d.getFullYear(), d.getMonth(), d.getDate()),
    since = (from) => Math.round((today - from) / DAY_MS);
  if (d.getMonth() === b.getMonth() && d.getDate() === b.getDate() && d.getFullYear() > b.getFullYear()) return "birthday";
  const spring = since(easter(d.getFullYear()));
  if (spring >= -7 && spring <= 1) return "easter";
  for (const [name, month, day, long] of FEASTS)
    for (const year of [d.getFullYear(), d.getFullYear() - 1]) {
      const gone = since(new Date(year, month - 1, day));
      if (gone >= 0 && gone < long) return name;
    }
  return "";
}
/** The day itself: the gift counts twice. */
export function bigDay(born, at) {
  const d = new Date(at * 1000),
    feast = feastOf(born, at),
    date = `${d.getMonth() + 1}-${d.getDate()}`;
  return feast === "birthday" || ["1-1", "2-14", "10-31", "12-25"].includes(date) || (feast === "easter" && dayOf(easter(d.getFullYear()) / 1000) === dayOf(at));
}

const moves = {
  eat(s, id) {
    const food = FOODS.find((f) => f.id === id);
    if (!food) return "unknown";
    if (s.food > 92) return "full";
    if (s.coins < food.price) return "poor";
    s.coins -= food.price;
    s.food = cap(s.food + food.food);
    s.joy = cap(s.joy + food.joy);
    s.xp += 4;
  },
  play(s, score) {
    if (s.rest < 8) return "tired";
    s.joy = cap(s.joy + 25);
    s.rest = cap(s.rest - 6);
    s.coins += Math.min(60, Math.max(0, Math.round(score) || 0));
    s.best = Math.max(s.best, Math.min(999, Math.round(score) || 0));
    s.xp += 5 + Math.min(15, Math.floor((score || 0) / 3));
  },
  water(s, _, now) {
    if (s.tree >= GROWN) return "grown";
    if (!thirsty(s, now)) return "wet";
    s.wet = now + WET_FOR;
    s.xp += 3;
  },
  rain(s, _, now) {
    if (!thirsty(s, now)) return "wet";
    s.wet = now + WET_FOR;
  },
  pick(s, _, now) {
    if (!ripe(s, now)) return "unripe";
    s.picked = now;
    s.coins += 20;
    s.food = cap(s.food + 10);
    s.xp += 5;
  },
  nap(s) {
    if (s.rest > 85) return "rested";
    s.rest = cap(s.rest + 35);
    s.xp += 2;
  },
  pat(s) {
    if (s.joy > 97) return "glad";
    s.joy = cap(s.joy + 2);
  },
  greet(s, id, now) {
    const turn = Math.floor(now / STAYS);
    if (s.hello === turn) return "greeted";
    s.hello = turn;
    s.joy = cap(s.joy + 8);
    s.xp += 4;
    if ((s.met ?? []).includes(id)) return void (s.coins += 3);
    s.met = [...(s.met ?? []), id];
    s.coins += 25;
    s.xp += 8;
  },
  gift(s, _, now) {
    if (!giftReady(s, now)) return "taken";
    s.paid = giftOf(s, now);
    s.coins += s.paid;
    s.streak = s.gift === dayOf(now - 24 * HOUR) ? s.streak + 1 : 1;
    s.gift = dayOf(now);
    s.xp += 5;
  },
  buy(s, id) {
    const x = byId.get(id);
    if (!x || s.own.includes(id)) return "unknown";
    if (levelOf(s.xp) < x.level) return "level";
    const smaller = { "house.manor": "house.house", "house.castle": "house.manor" }[id];
    if (smaller && !s.own.includes(smaller)) return "order";
    if (s.coins < x.price) return "poor";
    s.coins -= x.price;
    s.own = [...s.own, id];
    s.on = { ...s.on, [x.slot]: x.look };
    s.xp += 5;
  },
  put(s, id) {
    const x = byId.get(id);
    if (!x || !s.own.includes(id)) return "unknown";
    const on = { ...s.on };
    if (on[x.slot] === x.look) delete on[x.slot];
    else on[x.slot] = x.look;
    s.on = on;
  },
};

/** What an action adds to the goals of the day. A goal reached pays coins at once. */
function count(s, what, arg, now) {
  const date = dayOf(now),
    key = { water: "tree", pick: "tree" }[what] ?? what,
    before = goalsOf(s, now),
    did = s.did?.day === date ? { ...s.did } : { day: date };
  did[key] = (did[key] ?? 0) + 1;
  if (what === "play") did.score = Math.max(did.score ?? 0, Math.min(999, Math.round(arg) || 0));
  s.did = did;
  const reached = goalsOf(s, now).filter((goal, i) => goal.done === goal.n && before[i].done < goal.n);
  s.coins += GOAL_COINS * reached.length;
  s.xp += 10 * reached.length;
  return reached.length;
}

/** The state after an action, or why it is refused. A new level pays coins. */
export function act(state, what, arg, now) {
  const s = live(state, now),
    before = levelOf(s.xp),
    had = s.coins;
  const no = moves[what](s, arg, now);
  if (no) return { state, no };
  const goal = count(s, what, arg, now);
  const level = levelOf(s.xp);
  if (level > before) s.coins += 10 * level;
  return { state: s, goal, level: level > before ? level : 0, gain: Math.max(0, s.coins - had) };
}

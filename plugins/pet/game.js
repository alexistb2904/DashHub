const HOUR = 3600;
const STEP = HOUR / 2;
const AWAY_MAX = 14 * 24 * HOUR;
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
	item("hat", "beanie", 30),
	item("hat", "cap", 35),
	item("hat", "party", 40),
	item("hat", "straw", 45, 2),
	item("hat", "santa", 60, 2),
	item("hat", "bunny", 60, 2),
	item("hat", "witch", 70, 3),
	item("hat", "headphones", 90, 3),
	item("hat", "crown", 300, 8),
	item("face", "glasses", 40),
	item("face", "shades", 70, 3),
	item("neck", "scarf", 40),
	item("neck", "bowtie", 45, 2),
	item("neck", "cape", 160, 5),
	item("house", "house", 200, 3),
	item("house", "manor", 700, 6),
	item("roof", "blue", 60),
	item("roof", "green", 60),
	item("roof", "slate", 60),
	item("wall", "mint", 50),
	item("wall", "sky", 50),
	item("wall", "rose", 50),
	item("wall", "stars", 120, 4),
	item("rug", "sea", 30),
	item("rug", "sun", 30),
	item("rug", "check", 50, 2),
	item("bed", "forest", 40),
	item("bed", "rose", 40),
	item("lamp", "paper", 60, 2),
	item("lamp", "neon", 90, 4),
	item("picture", "painting", 40),
	item("picture", "clock", 60, 2),
	item("picture", "calendar", 60, 2),
	item("picture", "moon", 90, 3),
	item("shelf", "thermometer", 80, 2),
	item("shelf", "forecast", 140, 3),
	item("shelf", "turntable", 110, 3),
	item("corner", "plant", 40, 3),
	item("corner", "guitar", 80, 3),
	item("corner", "aquarium", 120, 4),
	item("corner", "arcade", 220, 5),
	item("attic", "telescope", 150, 6),
	item("attic", "desk", 200, 6),
	item("yard", "flowers", 30),
	item("yard", "mailbox", 35),
	item("yard", "gnome", 70, 2),
	item("yard", "pond", 150, 4),
	item("yard", "lights", 100, 3),
];
const byId = new Map(ITEMS.map((x) => [x.id, x]));
export const itemOf = (id) => byId.get(id);

export const SHELVES = [
	{ id: "outfit", icon: "shirt", slots: ["hat", "face", "neck"] },
	{ id: "home", icon: "home", slots: ["house", "roof", "wall", "rug", "bed", "lamp", "picture", "shelf", "corner", "attic"] },
	{ id: "yard", icon: "plant", slots: ["yard"] },
];
/** A slot that only a larger house has room for. */
const ROOM = { corner: ["house", "manor"], attic: ["manor"] };
export const hasRoom = (s, slot) => !ROOM[slot] || ROOM[slot].includes(s.on.house);

export const fresh = (now) => ({
	v: 1,
	born: now,
	at: now,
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
	own: [],
	on: {},
});

const cap = (v) => Math.min(100, Math.max(0, v));
export const bedtime = (at) => {
	const hour = new Date(at * 1000).getHours();
	return hour >= 22 || hour < 7;
};
export const dayOf = (at) => {
	const d = new Date(at * 1000);
	return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

/** The state as it is at `now`: hunger, fatigue and the tree only depend on the time gone by, so every screen finds the same one alone. */
export function live(s, now) {
	const out = { ...s };
	for (let t = Math.max(s.at, now - AWAY_MAX); t < now; t += STEP) {
		const hours = Math.min(STEP, now - t) / HOUR,
			asleep = bedtime(t);
		out.food = cap(out.food - hours * (asleep ? 1.5 : 4));
		out.joy = cap(out.joy - hours * (asleep ? 1 : 3));
		out.rest = cap(out.rest + hours * (asleep ? 12 : -4.5));
		if (t < s.wet) out.tree = Math.min(GROWN, out.tree + Math.min(hours, (s.wet - t) / HOUR));
	}
	out.at = Math.max(s.at, now);
	return out;
}

export const levelOf = (xp) => Math.floor(Math.sqrt(xp / 10)) + 1;
const xpFor = (level) => 10 * (level - 1) ** 2;
export const progress = (xp) => {
	const level = levelOf(xp);
	return (xp - xpFor(level)) / (xpFor(level + 1) - xpFor(level));
};
export const stageOf = (xp) => (levelOf(xp) < 3 ? 0 : levelOf(xp) < 6 ? 1 : 2);
export const treeStage = (tree) => (tree < 4 ? 0 : tree < 16 ? 1 : tree < 36 ? 2 : tree < GROWN ? 3 : 4);
export const ripe = (s, now) => s.tree >= GROWN && now - s.picked >= RIPE_AFTER;
export const thirsty = (s, now) => s.tree < GROWN && s.wet - now < HOUR;
export const mood = (s) => (s.food < 25 ? "hungry" : s.rest < 20 ? "tired" : s.joy < 25 ? "bored" : (s.food + s.joy + s.rest) / 3 > 65 ? "happy" : "fine");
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
		if (id === "house.manor" && !s.own.includes("house.house")) return "order";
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

/** The state after an action, or why it is refused. A new level pays coins. */
export function act(state, what, arg, now) {
	const s = live(state, now),
		before = levelOf(s.xp),
		had = s.coins;
	const no = moves[what](s, arg, now);
	if (no) return { state, no };
	const level = levelOf(s.xp);
	if (level > before) s.coins += 10 * level;
	return { state: s, level: level > before ? level : 0, gain: Math.max(0, s.coins - had) };
}

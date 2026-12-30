import assert from "node:assert/strict";
import {
	act,
	bigDay,
	drowsy,
	easter,
	feastOf,
	FOODS,
	fresh,
	GOAL_COINS,
	goalsOf,
	GROWN,
	GUESTS,
	giftOf,
	guestOf,
	hasRoom,
	isSecret,
	ITEMS,
	levelOf,
	live,
	mood,
	progress,
	ripe,
	SHELVES,
	stageOf,
	thirsty,
} from "../../../../plugins/pet/game.js";

const at = (day, h, m = 0) => new Date(2026, 5, day, h, m).getTime() / 1000;
const noon = at(1, 12);
const start = fresh(noon);
const plain = JSON.stringify(start);

const later = live(start, at(1, 18));
assert.ok(later.food < start.food && later.joy < start.joy && later.rest < start.rest, "a day tires it");
const slept = live({ ...start, at: at(1, 23), rest: 10 }, at(2, 6));
assert.ok(slept.rest > 80 && slept.food > 50, "a night rests it and costs little food");
assert.ok(!drowsy(start, at(1, 23), false), "the night alone does not put it to sleep while the PC is on");
assert.ok(drowsy(start, at(1, 23), true) && !drowsy(start, noon, true), "with the PC off, it sleeps at night");
const weary = { ...start, at: at(1, 9), rest: 27 };
const dozing = live(weary, at(1, 11));
assert.ok(drowsy(dozing, at(1, 11), false) && dozing.rest > live(weary, at(1, 10)).rest, "tired in the day, it sleeps and its energy goes up");
assert.ok(live(live(weary, at(1, 11)), at(1, 12)).rest > dozing.rest + 7, "it goes on after it was saved");
let peak = 0;
for (let h = 9; h < 22; h++) peak = Math.max(peak, live(weary, at(1, h)).rest);
const rested = live(weary, at(1, 14));
assert.ok(peak >= 50 && peak < 56 && !rested.doze, "it wakes up once rested");
const twice = live(live(start, at(1, 15)), at(1, 18));
for (const k of ["food", "joy", "rest", "tree"]) assert.ok(Math.abs(twice[k] - later[k]) < 0.01, `${k} is the same in one step or two`);
const lost = live(start, at(1, 12) + 200 * 86400);
assert.ok(lost.food === 0 && lost.joy >= 0 && lost.coins === start.coins, "a long absence empties it but takes nothing");
assert.equal(live(start, noon - 5000).at, noon, "a clock set back changes nothing");
const needs = (s) => [s.food, s.joy, s.rest].map((n) => Math.round(n * 100) / 100);
const alone = { ...start, stopped: at(1, 14) };
assert.deepEqual(needs(live(alone, at(9, 12))), needs(live(start, at(1, 14))), "without a widget or a screensaver, its needs stay as they were");
assert.equal(live(alone, at(1, 18)).tree, later.tree, "its tree still grows");
assert.deepEqual(needs(live(live(alone, at(3, 12)), at(9, 12))), needs(live(alone, at(9, 12))));
const seen = live(alone, at(9, 15), at(9, 12));
assert.ok(seen.food === live(alone, at(9, 12)).food - 12, "the screen of an absent PC only counts the time it shows it");

assert.equal(act(start, "eat", "apple", noon).state.food, 90);
assert.equal(act({ ...start, food: 95 }, "eat", "apple", noon).no, "full");
assert.equal(act({ ...start, coins: 2 }, "eat", "cake", noon).no, "poor");
assert.equal(act(start, "eat", "stone", noon).no, "unknown");
assert.equal(JSON.stringify(start), plain, "an action never changes the state it starts from");

assert.equal(act(start, "water", null, noon).no, "wet", "it was just planted");
const dry = at(1, 20);
assert.ok(thirsty(live(start, dry), dry));
const wet = act(start, "water", null, dry).state;
assert.ok(live(wet, dry + 3600 * 4).tree > wet.tree + 3.9 && live(wet, dry + 3600 * 20).tree < wet.tree + 8.1, "it grows for eight hours after water");
const grown = { ...start, tree: GROWN, xp: 15 };
assert.equal(act(grown, "pick", null, noon + 60).no, "unripe");
assert.ok(ripe(grown, noon + 7 * 3600));
const picked = act(grown, "pick", null, noon + 7 * 3600);
assert.equal(picked.gain, 20 + GOAL_COINS * picked.goal);

const gift = act(start, "gift", null, noon);
assert.deepEqual([gift.gain, gift.state.paid], [15, 15]);
assert.equal(act(gift.state, "gift", null, noon + 60).no, "taken");
assert.equal(giftOf(gift.state, noon + 86400), 20, "a second day in a row gives more");
assert.equal(giftOf(gift.state, noon + 3 * 86400), 15, "a missed day starts again");

const rich = { ...start, coins: 5000, xp: 1000 };
assert.equal(act(start, "buy", "hat.crown", noon).no, "level");
for (const id of ["house.manor", "house.castle"]) assert.equal(act({ ...rich, xp: 5000 }, "buy", id, noon).no, "order");
const hat = act(rich, "buy", "hat.cap", noon).state;
assert.ok(hat.own.includes("hat.cap") && hat.on.hat === "cap" && hat.coins === 4965);
assert.equal(act(hat, "put", "hat.cap", noon).state.on.hat, undefined, "putting on what is worn takes it off");
assert.equal(act(rich, "put", "hat.cap", noon).no, "unknown");
assert.ok(
	!hasRoom(rich, "corner") &&
		hasRoom({ ...rich, on: { house: "house" } }, "corner") &&
		!hasRoom({ ...rich, on: { house: "manor" } }, "loft") &&
		hasRoom({ ...rich, on: { house: "castle" } }, "loft")
);
assert.ok(!hasRoom(start, "branch") && hasRoom(grown, "branch"), "a swing needs a larger tree");
const shop = (id) => ITEMS.find((x) => x.id === id);
assert.ok(
	isSecret(start, shop("hat.crown")) && !isSecret(rich, shop("hat.crown")) && !isSecret(start, shop("house.castle")),
	"outfits hide until their level, the rest never does"
);

const goals = goalsOf(start, noon);
assert.equal(new Set(goals.map((g) => g.id)).size, 3);
assert.ok(
	Array.from({ length: 7 }, (_, d) => goalsOf(start, noon + d * 86400)[0].id).some((id) => id !== goals[0].id),
	"the goals change with the day"
);
for (const { id, n } of goals) {
	const what = { score: "play", tree: "water" }[id] ?? id;
	let s = { ...start, food: 50, rest: 50, joy: 20, coins: 500, wet: noon },
		paid = 0;
	for (let i = 0; i < n; i++) {
		const done = act({ ...s, hello: 0, food: 50, rest: 50, joy: 20, wet: noon }, what, { eat: "apple", score: n, greet: "cat" }[id], noon + i);
		paid += done.goal;
		s = done.state;
	}
	assert.equal(paid, 1, `${id} pays once`);
	assert.equal(goalsOf(s, noon).find((g) => g.id === id).done, n);
	assert.equal(
		goalsOf(s, noon + 86400).every((g) => g.done === 0),
		true,
		"the next day starts again"
	);
}

const sunny = { kind: "clear", phase: "day", season: "summer" };
const visits = Array.from({ length: 400 }, (_, i) => guestOf(start, sunny, noon + i * 900));
assert.deepEqual([...new Set(visits.map((v) => v?.id))].sort(), ["bird", "butterfly", "cat", undefined].sort(), "who comes depends on the world");
assert.deepEqual(guestOf(start, sunny, noon + 899), guestOf(start, sunny, noon), "it stays a quarter of an hour, on every screen");
assert.ok(
	GUESTS.every((g) =>
		["spring", "winter"].some((season) =>
			["day", "night"].some((phase) =>
				["clear", "rain", "snow", "fog"].some(
					(kind) =>
						g.when({ kind, phase, season }, { tree: GROWN, on: { yard: "flowers", under: "bones" } }) ||
						g.when({ kind, phase, season }, { tree: 0, on: { yard: "pond" } })
				)
			)
		)
	),
	"every visitor can come"
);
const met = act(start, "greet", "cat", noon);
assert.ok(met.state.met.includes("cat") && met.state.coins >= start.coins + 25);
assert.equal(act(met.state, "greet", "cat", noon + 60).no, "greeted");
const again = act(met.state, "greet", "cat", noon + 900);
assert.equal(again.gain, 3 + GOAL_COINS * again.goal);
assert.ok(act({ ...start, met: undefined, did: undefined, hello: undefined }, "greet", "cat", noon).state.met.length === 1, "a pet from before the visitors meets them too");

assert.deepEqual([0, 9, 10, 40, 90].map(levelOf), [1, 1, 2, 3, 4]);
assert.equal(progress(25), 0.5);
assert.ok(stageOf(0) === 0 && stageOf(40) === 1 && stageOf(250) === 2 && stageOf(1000) === 3);
const up = act({ ...start, xp: 8 }, "eat", "apple", noon);
assert.ok(up.level === 2 && up.gain === 20, "a new level pays");
assert.equal(act(start, "play", 1e9, noon).gain <= 60 + 20 + GOAL_COINS, true, "one game cannot pay a fortune");
assert.equal(act({ ...start, rest: 3 }, "play", 10, noon).no, "tired");

const on = (y, m, d) => new Date(y, m - 1, d, 12).getTime() / 1000;
assert.deepEqual(
	[2026, 2027, 2028, 2030].map((y) => [easter(y).getMonth() + 1, easter(y).getDate()]),
	[
		[4, 5],
		[3, 28],
		[4, 16],
		[4, 21],
	]
);
for (const [day, feast, big] of [
	[on(2026, 12, 1), "christmas", false],
	[on(2026, 12, 25), "christmas", true],
	[on(2026, 12, 31), "newyear", false],
	[on(2027, 1, 1), "newyear", true],
	[on(2027, 1, 2), "", false],
	[on(2027, 2, 14), "valentine", true],
	[on(2027, 3, 28), "easter", true],
	[on(2027, 3, 22), "easter", false],
	[on(2026, 10, 31), "halloween", true],
	[on(2026, 11, 1), "", false],
	[on(2027, 6, 1), "birthday", true],
	[on(2026, 6, 1), "", false],
])
	assert.deepEqual([feastOf(noon, day), bigDay(noon, day)], [feast, big], new Date(day * 1000).toDateString());
assert.equal(giftOf(start, on(2026, 12, 25)), 30, "a holiday doubles the gift");

assert.equal(mood({ food: 10, joy: 90, rest: 90 }), "hungry");
assert.equal(mood({ food: 90, joy: 90, rest: 90 }), "happy");
assert.equal(new Set(ITEMS.map((x) => x.id)).size, ITEMS.length);
assert.deepEqual([...new Set(ITEMS.map((x) => x.slot))].sort(), SHELVES.flatMap((s) => s.slots).sort(), "every item is on a shelf of the shop");
assert.ok(
	FOODS.some((f) => f.price === 0),
	"it can always eat"
);

const kept = new Map();
globalThis.localStorage = { getItem: (k) => kept.get(k) ?? null, setItem: (k, v) => kept.set(k, v) };
const posts = [];
let answers = false,
	clock = noon;
globalThis.fetch = async (_, { body }) => {
	posts.push(JSON.parse(body));
	if (!answers) throw new Error("lost");
	return { ok: true, json: async () => ({ ...posts.at(-1).now, name: "Nova" }) };
};
const access = { value: "control" },
	online = { value: true },
	hears = [];
globalThis.window = { DashHub: { access, online, live: { value: {} }, now: () => clock, effect: (run) => hears.push(run) } };
const { care, pet, showing } = await import("../../../../plugins/pet/care.js");
const until = async (done) => {
	for (let i = 0; i < 100 && !done(); i++) await new Promise((r) => setTimeout(r, 50));
	assert.ok(done());
};
care("eat", "apple");
await until(() => posts.length === 1);
care("gift");
await until(() => posts.length === 2);
assert.deepEqual(posts[1], posts[0], "without an answer, the same change leaves again under the same id");
answers = true;
hears[0]();
await until(() => posts.length === 4);
assert.ok(posts[3].id !== posts[0].id && posts[3].base.coins === posts[0].now.coins && posts[3].now.gift, "then only what was done since");
await until(() => pet().name === "Nova");
online.value = false;
care("play", 10);
access.value = "view";
window.DashHub.live.value = { pet: { ...start, coins: 7 } };
hears[0]();
assert.equal(pet().coins, 7, "a screen that may no longer act shows the pet of the PC");

window.DashHub.live.value = { pet: { ...start, stopped: noon } };
hears[0]();
clock = noon + 3 * 3600;
assert.equal(pet().food, start.food);
showing(true);
clock += 3600;
assert.equal(pet().food, start.food - 4, "shown while the PC is away, it gets hungry");
showing(false);
assert.equal(pet().food, start.food);
console.log("pet: ok");

import { painter } from "./art.js";
import { GAME_SECONDS } from "./game.js";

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
		drawn = 0,
		frame = 0,
		running = false,
		thunder = 0,
		room = null;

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
	const run = (steps) => {
		P.end = null;
		queue = [...(P.lift ? [go(spots.ladder, 0.4), climb(0)] : []), ...steps];
		next();
	};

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
		const home = P.lift ? [go(spots.ladder, 0.16), climb(0)] : [];
		if (view.sleepy) return [...home, go(spots.bed, 0.14), sleep(20)];
		if (still.matches) return [wait("idle", 8)];
		if (sky.kind === "storm") return [...home, go(spots.bed, 0.4), wait("hide", 8, { face: -1 })];
		if (view.music && r < 0.75) return [wait("dance", 5, { fn: () => say("note") })];
		if (view.mood === "hungry" && r < 0.5) return [...home, go(spots.bowl.x - 11 / paint.width, 0.14), wait("look", 3, { fn: () => say("bowl") })];
		if (view.mood === "bored" && r < 0.4) return [wait("look", 3, { fn: () => say("ball") })];
		if (Math.random() < 0.34) return [...home, ...outing()];
		if (sky.kind !== "clear" && Math.random() < 0.35 && !P.lift) return [go(spots.window, 0.14), wait("look", 4)];
		if (level && Math.random() < 0.4) {
			const use = level > 1 && s.on.attic && Math.random() < 0.6 ? "attic" : s.on.corner && "corner";
			const there = [go(spots[use || "window"], 0.13), wait(use ? "use" : "look", 5, { fn: () => use && say({ guitar: "note", arcade: "star", telescope: "star" }[s.on[use]] ?? "heart") })];
			return P.lift ? there : [go(spots.ladder, 0.15), climb(1), ...there];
		}
		if (P.lift) return home;
		if (Math.random() < 0.45) return [wait("idle", 1 + Math.random() * 3)];
		return [go(spots.left + Math.random() * (spots.right - spots.left), 0.13)];
	}

	const shows = {
		eat: () => run([wait("idle", 0.1, { fn: () => (P.meal = true) }), go(spots.bowl.x - 11 / paint.width, 0.4), wait("eat", 2, { face: 1, end: () => ((P.meal = false), say("heart", "pet", 3)) })]),
		water: () => run([go(spots.tree.x + 14 / paint.width, 0.4), wait("water", 1.6, { face: -1, fn: () => say("drop", "tree", 3), end: () => say("leaf", "tree", 2) })]),
		pick: () => run([go(spots.tree.x + 14 / paint.width, 0.4), wait("jump", 1.2, { face: -1, fn: () => say("apple", "tree"), end: () => say("coin", "pet", 3) })]),
		nap: () => run([go(spots.bed, 0.3), sleep(6)]),
		gift: () => run([wait("jump", 1.4, { fn: () => say("coin", "pet", 3) })]),
		buy: () => run([wait("front", 2.6, { fn: () => say("star", "pet", 3) })]),
		put: () => run([wait("front", 2)]),
		pat: () => {
			P.press = 1;
			say("heart");
			if (P.act === "sleep") run([wait("look", 2)]);
		},
		level: () => say("star", "pet", 3),
	};

	function pose() {
		const walk = P.act === "walk" || P.act === "pull" || P.act === "climb" || !!game;
		const beat = P.act === "dance" ? Math.abs(Math.sin(P.t * 7)) : P.act === "jump" ? Math.abs(Math.sin(P.t * 5)) : ["splash", "hop"].includes(P.act) ? Math.max(0, Math.sin(P.t * 5)) : 0;
		P.shake = P.act === "shiver" || (P.act === "hide" && clock % 11 < 1.5) ? Math.sin(clock * 38) * 0.9 : 0;
		const asleep = P.act === "sleep";
		return {
			asleep,
			shut: asleep || P.act === "hide" || P.blink < 0.13,
			up: walk && P.act !== "climb" ? Math.abs(Math.sin(clock * 11)) * 0.12 : beat * (P.act === "jump" ? 0.6 : 0.3),
			squish: P.press * 0.32 + (P.act === "eat" ? (Math.sin(P.t * 12) + 1) * 0.06 : 0) + (asleep ? 0.12 + Math.sin(clock * 1.6) * 0.05 : P.act === "hide" ? 0.2 : Math.sin(clock * 2.4) * 0.03),
			foot: walk ? Math.sin(clock * 11) : 0,
			mouth: P.act === "eat" && Math.sin(P.t * 12) > 0,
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
			P.lift += Math.sign(P.to - P.lift) * dt * 0.9;
			if (P.to ? P.lift >= 1 : P.lift <= 0) {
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

	function tick(at) {
		if (!running) return;
		frame = requestAnimationFrame(tick);
		const fps = game || rope ? 60 : still.matches ? 4 : view?.resting ? 8 : 20;
		if (!view || at - drawn < 1000 / fps - 4) return;
		const dt = Math.min(0.25, last ? (at - last) / 1000 : 0);
		last = drawn = at;
		clock += dt;
		if (game) fall(dt);
		if (!game) live(dt);
		P.pose = pose();
		if (game) paint.meadow({ ...view, pet: P }, game, clock);
		else spots = paint.draw({ ...view, pet: P, meal: P.meal, asleep: P.pose.asleep }, clock);
		if (room) {
			const wide = canvas.clientWidth,
				x = Math.min(0, Math.max(room.w - wide, room.w / 2 - spots.pet.x * wide));
			const y = Math.max(0, canvas.clientHeight * (1 - spots.pet.y) - room.h * 0.4);
			canvas.style.transform = `translate(${Math.round(x)}px, ${Math.round(y)}px)`;
		}
	}

	return {
		set(next) {
			const woke = view?.sleepy && !next.sleepy;
			view = next;
			if (!spots.pet) spots = paint.draw({ ...view, pet: P }, 0);
			if (woke && P.act === "sleep") P.d = 0;
		},
		/** `near`: a tile too small for the whole house follows the pet closely. */
		size(w, h, dpr, floors, near) {
			room = near ? { w, h } : null;
			if (!near) canvas.style.transform = "";
			paint.size(near ? w * 2.2 : w, near ? Math.max(h, w * 2.2) : h, dpr, floors);
		},
		show: (what) => shows[what]?.(),
		play(done) {
			P.lift = 0;
			P.fx = [];
			game = { x: 0.5, to: 0.5, left: GAME_SECONDS, total: GAME_SECONDS, score: 0, falls: [], fx: [], next: 0.4, done };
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
		},
		at(x, y) {
			const near = (spot, w, h) => spot && Math.abs(spot.x - x) * paint.width < w && Math.abs(spot.y - y) < h;
			return near(spots.pet, 13, 0.14) ? "pet" : near(spots.bowl, 9, 0.08) ? "bowl" : near(spots.tree, 13, 0.24) ? "tree" : near(spots.shelf, 11, 0.1) ? "shelf" : null;
		},
		start() {
			if (running) return;
			running = true;
			last = 0;
			frame = requestAnimationFrame(tick);
		},
		pause() {
			running = false;
			cancelAnimationFrame(frame);
		},
	};
}

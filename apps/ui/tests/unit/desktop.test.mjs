import assert from "node:assert/strict";
import { around, asBlock, asGrid, scaled, fitted, freePlace, inPixels, inside, inUnits, joined, parted, gridOf } from "../../src/core/layout/desktop.ts";

const monitor = { id: "m", name: "LG", w: 1920, h: 1032 };
const page = {
	id: "p",
	monitor,
	widgets: [
		{ id: "a", type: "clock", x: 0, y: 0, w: 248, h: 184 },
		{ id: "b", type: "player", x: 0, y: 192, w: 400, h: 300 },
		{ id: "c", type: "button", x: 1672, y: 848, w: 248, h: 184 },
	],
};
const apart = (widgets) =>
	widgets.forEach((a, i) =>
		widgets.slice(i + 1).forEach((b) => assert.ok(a.x >= b.x + b.w || b.x >= a.x + a.w || a.y >= b.y + b.h || b.y >= a.y + a.h, `${a.id} overlaps ${b.id}`))
	);

assert.equal(fitted(page, 1920, 1032), page, "the same monitor changes nothing");
assert.equal(fitted(page, 1919, 1031), page, "nor does the pixel a scaling loses");
for (const [w, h] of [
	[2560, 1392],
	[1280, 672],
	[1032, 1920],
	[3440, 1392],
	[800, 552],
]) {
	const now = fitted(page, w, h);
	apart(now.widgets);
	assert.ok(
		now.widgets.every((x) => x.x >= 0 && x.y >= 0 && x.x + x.w <= w && x.y + x.h <= h),
		`everything stays on a ${w}x${h} monitor`
	);
	const [a, , c] = now.widgets;
	assert.deepEqual([a.x, a.y], [0, 0]);
	assert.ok(Math.abs(c.x + c.w - w) <= 1 && Math.abs(c.y + c.h - h) <= 1, "a corner stays a corner");
	assert.ok(Math.abs(a.w / a.h - 248 / 184) < 0.05, "a widget keeps its shape");
	assert.deepEqual(now.monitor, { ...monitor, w, h });
}
assert.equal(page.widgets[2].x, 1672, "the saved page is not touched");
assert.deepEqual(fitted({ ...page, widgets: [{ id: "big", x: 0, y: 0, w: 1920, h: 1032 }] }, 1280, 672).widgets[0], { id: "big", x: 0, y: 0, w: 1250, h: 672 });

assert.deepEqual(inside({ x: -50, y: 5000, w: 10, h: 9999 }, 1000, 500), { x: 0, y: 0, w: 24, h: 500 });
assert.deepEqual([inPixels(4), inUnits(inPixels(4)), inUnits(3)], [248, 4, 1]);
assert.deepEqual(freePlace([], 248, 184, 1920, 1032), { x: 16, y: 16 });
const many = [];
for (let i = 0; i < 20; i++) many.push({ id: String(i), ...freePlace(many, 248, 184, 1920, 1032), w: 248, h: 184 });
apart(many);
assert.ok(freePlace([{ x: 0, y: 0, w: 1920, h: 1032 }], 248, 184, 1920, 1032).x > 0, "a full desktop still takes a widget");

const deck = { theme: {}, pages: [{ id: "home", widgets: [] }], desktop: { pages: [page] } };
const all = joined(deck);
assert.deepEqual(
	all.pages.map((p) => p.target),
	[undefined, "desktop"]
);
assert.ok(!("desktop" in all));
assert.deepEqual(parted(all), deck, "saved as it came");
assert.equal(parted(deck), deck);
assert.equal(joined({ pages: [] }).pages.length, 0);
console.log("ok");

// The grid leaves 8 pixels between widgets and the same margin on both sides.
const across = gridOf(1920, 64);
assert.deepEqual([across.from, across.start(100), across.end(250), 1920 - across.end(1920)], [4, 132, 252, 4]);
assert.equal(gridOf(1392, 64).from, 28);
assert.deepEqual([gridOf(1920, 0).start(100.4), gridOf(1920, 0).end(250.6)], [100, 251]);
assert.equal(freePlace([], 248, 120, 1920, 1032, 64).x, 4);

const ready = {
	cols: 8,
	rows: 5,
	widgets: [
		{ id: "l", x: 0, y: 0, w: 8, h: 10 },
		{ id: "r", x: 8, y: 0, w: 8, h: 4 },
		{ id: "s", x: 8, y: 4, w: 8, h: 6 },
	],
};
const laid = asBlock(ready, [], 1920, 1032);
apart(laid);
const whole = around(laid);
assert.ok(whole.x > 960 && whole.y === 16 && whole.x + whole.w >= 1900 && whole.x + whole.w <= 1908, "a ready-made page goes to the top right corner");
assert.ok(Math.abs(whole.w - 640) < 3, "at a third of the monitor");
const second = asBlock(ready, laid, 1920, 1032);
apart([...laid, ...second.map((w) => ({ ...w, id: `${w.id}2` }))]);
const bigger = scaled(laid, 1.2, [1, 0], 1920, 1032);
assert.ok(Math.abs(around(bigger).w - whole.w * 1.2) < 3 && Math.abs(around(bigger).x + around(bigger).w - whole.x - whole.w) < 2, "the opposite corner stays");
apart(bigger);
for (const by of [0.001, 50]) {
	const end = scaled(laid, by, [1, 0], 1920, 1032);
	assert.ok(
		end.every((w) => w.w >= 24 && w.h >= 24 && w.x >= 0 && w.y >= 0 && w.x + w.w <= 1920 && w.y + w.h <= 1032),
		"never too small nor out of the monitor"
	);
}
assert.deepEqual(asGrid({ monitor, widgets: [{ x: 64, y: 0, w: 248, h: 120 }] }).widgets[0], { x: 1, y: 0, w: 4, h: 2 });

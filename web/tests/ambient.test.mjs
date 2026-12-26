import assert from "node:assert/strict";
import { test } from "node:test";
import { arrange, zonesOf } from "../src/edit/ambient.ts";

const paint = (...runs) => runs.flatMap(([side, n]) => Array(n).fill(side));

test("a strip that goes down the right side and stops half way down the left one", () => {
	const [right, top, left] = arrange("s", paint(["right", 9], ["top", 12], ["left", 4]));
	assert.deepEqual(right, { light: "s", side: "right", first: 1, last: 9, flip: true, from: 0, to: 1 });
	assert.deepEqual(top, { light: "s", side: "top", first: 10, last: 21, flip: true, from: 0, to: 1 });
	assert.deepEqual([left.flip, left.from, left.to], [false, 0, 0.59]);
});

test("the usual way round, through the bottom too", () => {
	const all = arrange("s", paint(["left", 9], ["top", 16], ["right", 9], ["bottom", 5]));
	assert.deepEqual(all.map((s) => s.flip), [true, false, false, true]);
	assert.deepEqual([all[3].from, all[3].to], [0.69, 1]);
});

test("a gap cuts a strip, a lone section takes its whole side", () => {
	const out = arrange("s", paint(["top", 2], ["", 2], ["right", 3], ["all", 1]));
	assert.deepEqual(out.map((s) => [s.side, s.first, s.last]), [["top", 1, 2], ["right", 5, 7], ["all", 8, 8]]);
	assert.deepEqual([out[1].from, out[1].to], [0, 1]);
	assert.deepEqual(zonesOf(out, "s", 8), paint(["top", 2], ["", 2], ["right", 3], ["all", 1]));
	assert.deepEqual(zonesOf(out, "other", 2), ["", ""]);
});

test("painting one side after the other ends like painting them all at once", () => {
	const whole = paint(["right", 9], ["top", 12], ["left", 4]);
	let sections = [];
	for (const end of [9, 21, 25]) sections = arrange("s", whole.map((zone, i) => (i < end ? zone : "")), sections);
	assert.deepEqual(sections, arrange("s", whole));
});

test("a section moved by hand stays as it is until its LEDs change", () => {
	const first = arrange("s", paint(["right", 9], ["top", 12]));
	const moved = first.map((s) => (s.side === "right" ? { ...s, from: 0.2, flip: false, hand: true } : s));
	assert.deepEqual(arrange("s", paint(["right", 9], ["top", 11]), moved)[0], moved[0]);
	assert.equal(arrange("s", paint(["right", 8], ["top", 12]), moved)[0].flip, true);
	assert.deepEqual(arrange("s", ["", ""]), [{ light: "s", side: "none", first: 1, last: 2 }]);
});

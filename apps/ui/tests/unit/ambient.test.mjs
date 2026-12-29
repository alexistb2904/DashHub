import assert from "node:assert/strict";
import { test } from "node:test";
import { arrange, autoZone, clip, dragZone, edgeZone, placeLamp, pushLamp, settle, slide, stretch, zonesOf } from "../../src/editor/fields/ambient.ts";

const paint = (...runs) => runs.flatMap(([side, n]) => Array(n).fill(side));

test("a strip that goes down the right side and stops half way down the left one", () => {
	const [right, top, left] = arrange("s", paint(["right", 9], ["top", 12], ["left", 4]));
	assert.deepEqual(right, { light: "s", side: "right", first: 1, last: 9, flip: true, from: 0, to: 1 });
	assert.deepEqual(top, { light: "s", side: "top", first: 10, last: 21, flip: true, from: 0, to: 1 });
	assert.deepEqual([left.flip, left.from, left.to], [false, 0, 0.59]);
});

test("the usual way round, through the bottom too", () => {
	const all = arrange("s", paint(["left", 9], ["top", 16], ["right", 9], ["bottom", 5]));
	assert.deepEqual(
		all.map((s) => s.flip),
		[true, false, false, true]
	);
	assert.deepEqual([all[3].from, all[3].to], [0.69, 1]);
});

test("a gap cuts a strip, a lone section takes its whole side", () => {
	const out = arrange("s", paint(["top", 2], ["", 2], ["right", 3], ["all", 1]));
	assert.deepEqual(
		out.map((s) => [s.side, s.first, s.last]),
		[
			["top", 1, 2],
			["right", 5, 7],
			["all", 8, 8],
		]
	);
	assert.deepEqual([out[1].from, out[1].to], [0, 1]);
	assert.deepEqual(zonesOf(out, "s", 8), paint(["top", 2], ["", 2], ["right", 3], ["all", 1]));
	assert.deepEqual(zonesOf(out, "other", 2), ["", ""]);
});

test("painting one side after the other ends like painting them all at once", () => {
	const whole = paint(["right", 9], ["top", 12], ["left", 4]);
	let sections = [];
	for (const end of [9, 21, 25])
		sections = arrange(
			"s",
			whole.map((zone, i) => (i < end ? zone : "")),
			sections
		);
	assert.deepEqual(sections, arrange("s", whole));
});

test("a section moved by hand stays as it is until its LEDs change", () => {
	const first = arrange("s", paint(["right", 9], ["top", 12]));
	const moved = first.map((s) => (s.side === "right" ? { ...s, from: 0.2, flip: false, hand: true } : s));
	assert.deepEqual(arrange("s", paint(["right", 9], ["top", 11]), moved)[0], moved[0]);
	assert.equal(arrange("s", paint(["right", 8], ["top", 12]), moved)[0].flip, true);
	assert.deepEqual(arrange("s", ["", ""]), [{ light: "s", side: "none", first: 1, last: 2 }]);
});

test("the farther a light is, the more of the screen it follows", () => {
	const left = arrange("s", paint(["left", 9]))[0];
	assert.deepEqual(settle({ ...left, far: 0 }, false), left, "right at the edge, nothing changes for those already placed");
	assert.deepEqual(settle({ ...left, far: 1 }, false).zone, [0, 0, 0.62, 1]);
	assert.deepEqual(settle({ ...left, from: 0.5, far: 0.2 }, false).zone, [0, 0.5, 0.22, 1]);
	const own = { ...left, own: true, zone: [0.1, 0.1, 0.4, 0.4] };
	assert.deepEqual(settle({ ...own, far: 1 }, false).zone, own.zone);
	assert.equal(settle({ ...own, own: false }, false).zone, undefined);
});

test("a lamp follows the corner it is next to", () => {
	const lamp = { light: "l", side: "top", first: 1, last: 1, ...placeLamp(-0.1, -0.1) };
	assert.equal(lamp.side, "left");
	const zone = autoZone(lamp, true);
	assert.deepEqual(zone.slice(0, 2), [0, 0]);
	assert.ok(zone[2] > 0.3 && zone[2] < 0.8 && zone[3] === zone[2]);
	assert.deepEqual([placeLamp(0.5, 0.5).side, placeLamp(9, 0.5).far, placeLamp(0.5, 1.2).side], ["all", 1, "bottom"]);
	const away = pushLamp(lamp, 1);
	assert.ok(away.far > 0.99 && away.x < lamp.x && away.y < lamp.y);
	assert.ok(autoZone({ ...lamp, ...away }, true)[2] > zone[2]);
});

test("a zone stays on the screen and never closes", () => {
	assert.deepEqual(dragZone([0.2, 0.2, 0.5, 0.5], 1, -1), [0.7, 0, 1, 0.3]);
	assert.deepEqual(dragZone([0.2, 0.2, 0.5, 0.5], 1, 0.1, [0, 3]), [0.48, 0.2, 0.5, 0.6]);
	assert.deepEqual(dragZone([0.2, 0.2, 0.5, 0.5], -1, 1, [2, 3]), [0.2, 0.2, 0.22, 1]);
});

test("a strip can go past the ends of its side, and its zone stays on the screen", () => {
	const left = arrange("s", paint(["left", 9]))[0];
	assert.deepEqual([stretch(left, "from", -0.123), stretch(left, "to", 9), stretch(left, "from", 2)], [{ from: -0.123 }, { to: 1.444 }, { from: 0.98 }]);
	assert.deepEqual(slide({ ...left, from: 0.2, to: 0.7 }, 0.1), { from: 0.3, to: 0.8 });
	assert.deepEqual(slide({ ...left, side: "top" }, -9), { from: -0.25, to: 0.75 });
	assert.deepEqual(clip(settle({ ...left, from: -0.2, to: 0.5, far: 0.2 }, false).zone), [0, 0, 0.22, 0.5]);
	assert.deepEqual(clip([0, -0.4, 0.3, -0.1]), [0, 0, 0.3, 0.02]);
	assert.deepEqual(
		[edgeZone([0, 0, 0.5, 0.5], 2, 0.333), edgeZone([0, 0, 0.5, 0.5], 1, 9)],
		[
			[0, 0, 0.333, 0.5],
			[0, 0.48, 0.5, 0.5],
		]
	);
});

test("painting more LEDs keeps the distance and the zone of the side", () => {
	const zone = [0, 0.2, 0.3, 0.6];
	const before = arrange("s", paint(["left", 4], ["top", 5])).map((s) => (s.side === "left" ? { ...s, own: true, zone, far: 0.5 } : s));
	const after = arrange("s", paint(["left", 5], ["top", 4]), before);
	assert.deepEqual([after[0].zone, after[0].far, after[0].last, after[1].zone], [zone, 0.5, 5, undefined]);
});

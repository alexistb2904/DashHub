import assert from "node:assert/strict";
import { test } from "node:test";

const signal = { value: {} };
globalThis.location = { pathname: "/" };
globalThis.document = { documentElement: {}, addEventListener() {}, createElement: () => ({ getContext: () => ({}) }) };
globalThis.window = { DashHub: { state: signal, deck: signal, ambient: signal, editing: signal, registerWidget() {} } };
const { hear, makeEar, placeOf, spotOf, spread } = await import("../../../../plugins/visualizer/widget.js");

const sound = (level) => new Array(48).fill(0).map((_, i) => (i === 10 ? level * 2 : 60));
const settle = (ear, level) => {
	for (let i = 0; i < 400; i++) hear(ear, sound(level), 1 + i / 31);
	return ear.bands;
};

test("a quiet song moves the bars as much as a loud one", () => {
	const quiet = settle(makeEar(), 55)[10],
		loud = settle(makeEar(), 85)[10];
	assert.ok(quiet > 0.8 && loud > 0.8, `${quiet} ${loud}`);
});

test("silence is flat, and a computer that hears nothing says why", () => {
	const ear = makeEar();
	assert.ok(settle(ear, 80)[10] > 0);
	hear(ear, new Array(48).fill(0), 20);
	assert.ok(ear.bands.every((v) => v === 0));
	hear(ear, ["darwin"], 21);
	assert.equal(ear.deaf, "darwin");
	hear(ear, sound(80), 22);
	assert.equal(ear.deaf, "");
});

test("a wide bar keeps the loudest band under it, and a mirror puts the bass in the middle", () => {
	const bands = new Float32Array(48);
	bands[0] = 1;
	assert.equal(spread(bands, 12, false)[0], 1);
	const mirrored = spread(bands, 24, true);
	assert.ok(mirrored[11] > 0.5 && mirrored[12] > 0.5 && mirrored[0] === 0 && mirrored[23] === 0);
	for (const count of [4, 48, 128]) assert.ok(spread(bands.fill(0.5), count, false).every((v) => Math.abs(v - 0.5) < 1e-6));
});

test("the lyrics go around a wide widget, beside a narrow one and under a tall one", () => {
	assert.equal(placeOf(1000, 560), "around");
	assert.equal(placeOf(460, 280), "side");
	assert.equal(placeOf(340, 480), "stack");
	const [middle, , radius] = spotOf(1000, 560, "around", 24);
	assert.ok(middle === 500 && radius * 2 < 1000 * 0.4, "the words keep most of the width");
	const [x, y, beside] = spotOf(460, 280, "side", 24);
	assert.ok(x - beside >= 460 * 0.55 && x + beside <= 460 && y === 140);
	const [, high, over] = spotOf(340, 480, "stack", 24);
	assert.ok(high - over >= 0 && high + over <= 240);
});

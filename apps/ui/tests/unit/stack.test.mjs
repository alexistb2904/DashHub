import assert from "node:assert/strict";
import { PHONE_ROWS, STACK_COLS, stack } from "../../src/core/layout/stack.ts";

const page = [
	{ id: "clock", x: 0, y: 0, w: 6, h: 4 },
	{ id: "player", x: 6, y: 0, w: 10, h: 4 },
	{ id: "slider", x: 5, y: 6, w: 1, h: 4 },
	{ id: "mic", x: 6, y: 6, w: 4, h: 2 },
	{ id: "stats", x: 0, y: 6, w: 5, h: 4 },
];
const boxes = stack(page);
assert.equal(boxes.size, page.length);
const all = [...boxes.entries()];
for (const [id, b] of all) {
	assert.ok(b.x >= 0 && b.x + b.w <= STACK_COLS, `${id} stays inside the columns`);
	assert.ok(b.w >= 2 && b.h >= 2, `${id} is at least one button`);
	for (const [other, o] of all) {
		if (other !== id) assert.ok(b.x >= o.x + o.w || o.x >= b.x + b.w || b.y >= o.y + o.h || o.y >= b.y + b.h, `${id} overlaps ${other}`);
	}
}
assert.deepEqual(boxes.get("clock"), { x: 0, y: 0, w: 8, h: 4 });
const alone = stack([{ id: "alone", x: 3, y: 2, w: 6, h: 2 }]).get("alone");
assert.deepEqual([alone.x, alone.w], [0, 8], "a widget alone on its rows takes the whole width");
const full = stack([{ id: "a", x: 0, y: 0, w: 8, h: 10 }, ...[0, 1, 2, 3].map((i) => ({ id: `k${i}`, x: 8 + (i % 2) * 4, y: i < 2 ? 0 : 5, w: 4, h: 5 }))]);
assert.deepEqual(
	[...full.values()],
	[
		{ x: 0, y: 0, w: 8, h: 10 },
		{ x: 0, y: 10, w: 4, h: 5 },
		{ x: 4, y: 10, w: 4, h: 5 },
		{ x: 0, y: 15, w: 4, h: 5 },
		{ x: 4, y: 15, w: 4, h: 5 },
	],
	"keys stay side by side under the half they were next to"
);
assert.deepEqual(stack([{ id: "one", x: 0, y: 0, w: 16, h: 10 }]).get("one"), { x: 0, y: 0, w: 8, h: PHONE_ROWS }, "a page that fills its screen fills the phone");
assert.deepEqual(boxes.get("player"), { x: 0, y: 4, w: 8, h: 4 }, "a wide widget takes the whole width");
assert.ok(boxes.get("stats").y < boxes.get("mic").y || boxes.get("stats").x < boxes.get("mic").x, "reading order is kept");
console.log("stack: ok");

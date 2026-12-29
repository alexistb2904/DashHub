import assert from "node:assert/strict";
import { test } from "node:test";
import { carry, guided, setLevel, setTo, wantedOf } from "../../src/editor/fields/correction.ts";

test("the guide keeps what the light already has and passes the balance on", () => {
	const own = { id: "x", name: "x", whites: [{ level: 64, to: "#404650" }], colors: [{ from: "#ffb478", to: "#ffa05a" }], least: 36, reach: 0.3, vivid: 1, curve: 1 };
	const start = guided("Mine", own);
	assert.deepEqual([start.whites.map((w) => w.level), start.whites[2].to, start.colors.length, start.reach, start.id === "x"], [[255, 128, 64, 40], "#404650", 4, 0.3, false]);
	const one = carry(setTo(start, { of: "whites", at: 0 }, "#ffe6d2"), 0);
	assert.equal(one.whites[1].to, "#807369");
	assert.equal(carry(one, 1).whites[2].to, "#404650");
	assert.equal(carry(one, 3), one);
	const back = setLevel(setLevel(one, 1, 2, one.whites[1]), 1, 128, one.whites[1]);
	assert.equal(back.whites[1].to, one.whites[1].to);
	const dim = setLevel(one, 0, 51);
	assert.deepEqual([dim.whites[0], wantedOf(dim, { of: "whites", at: 0 })], [{ level: 51, to: "#332e2a" }, "#333333"]);
});

import assert from "node:assert/strict";
import { colorOf, PALETTES, paletteOf, stepColor } from "../../src/widgets/paints.ts";
import { curve, itemKeys, rowsOf, runsOf, tableOf, ticksOf } from "../../src/widgets/rows.ts";

const w = { palette: "vivid", colors: [{ name: "Steam", color: "#112233" }, { name: "Bad", color: "url(http://x)" }, null] };
assert.equal(colorOf(w, " steam ", 0), "#112233");
assert.equal(colorOf(w, "Bad", 1), PALETTES.vivid[1]);
assert.equal(colorOf(w, "Other", PALETTES.vivid.length), PALETTES.vivid[0]);
assert.equal(colorOf({}, "Steam", 0), undefined);
assert.deepEqual(paletteOf("constructor"), []);
assert.deepEqual(paletteOf(["#fff", "", "url(x)"]), ["#fff"]);

const steps = [
	{ value: 80, color: "red" },
	{ value: 0, color: "green" },
	{ value: null, color: "blue" },
	{ value: "50", color: "orange" },
];
assert.equal(stepColor(steps, 85), "red");
assert.equal(stepColor(steps, 50), "orange");
assert.equal(stepColor(steps, -1), undefined);
assert.equal(stepColor(steps, null), undefined);

assert.deepEqual(rowsOf({ a: { n: 2 }, b: { n: 3 } }, "", "n"), [
	{ label: "a", value: 2 },
	{ label: "b", value: 3 },
]);
assert.deepEqual(itemKeys([{ name: "a", stats: { hp: 1 }, list: [1] }]), ["name", "stats.hp"]);
assert.deepEqual(tableOf({ web: { up: true }, db: 3 }, [{ key: "name" }, { key: "up", title: "Up" }], 5), {
	columns: [
		{ key: "name", title: "name" },
		{ key: "up", title: "Up" },
	],
	rows: [
		["web", true],
		["db", undefined],
	],
});

assert.deepEqual(ticksOf(0, 100, 4), [0, 25, 50, 75, 100]);
assert.deepEqual(ticksOf(-3, 14, 3), [-10, 0, 10, 20]);
for (const [lo, hi] of [
	[0, 0],
	[5, 5],
	[0.02, 0.09],
	[1e6, 3.3e9],
]) {
	const t = ticksOf(lo, hi);
	assert.ok(t.length >= 2 && t.length < 8 && t[0] <= lo && t.at(-1) >= hi, `${lo} ${hi} ${t}`);
}

assert.equal(
	curve(
		[
			[0, 0],
			[10, 5],
		],
		"steps"
	),
	"H10V5"
);
assert.equal(
	curve(
		[
			[0, 0],
			[1, 5],
			[2, 5],
		],
		"smooth"
	),
	"C0.333 1.667 0.667 5 1 5C1.333 5 1.667 5 2 5"
);
assert.deepEqual(runsOf([null, 1, 2, null, 3]), [
	[1, 2],
	[4, 4],
]);

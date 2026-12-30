import assert from "node:assert/strict";
import { batteryPlan, meterPlan } from "../../src/widgets/meterPlan.ts";

const sizes = [
	[80, 60],
	[120, 90],
	[200, 90],
	[380, 90],
	[200, 200],
	[110, 400],
	[400, 260],
	[600, 400],
	[10, 10],
];
for (const count of [1, 2, 3, 4, 6, 12]) {
	for (const [width, height] of sizes) {
		const p = meterPlan(width, height, count);
		const where = `${count} in ${width}x${height}`;
		assert.ok(p.shown >= 1 && p.shown <= count, where);
		assert.ok(p.cols * p.rows >= p.shown, where);
		assert.equal(batteryPlan(width, height, count).shown, p.shown, where);
	}
}
assert.equal(meterPlan(600, 400, 4).shown, 4);
assert.equal(meterPlan(600, 130, 3).cols, 3);
assert.equal(meterPlan(110, 400, 3).cols, 1);
assert.deepEqual(meterPlan(400, 44, 1), { cols: 1, rows: 1, kind: "row", shown: 1 });
assert.ok(meterPlan(80, 60, 6).shown < 6);
assert.ok(meterPlan(300, 130, 6, 1.5).shown <= meterPlan(300, 130, 6).shown);
assert.ok(meterPlan(268, 252, 3).cols === 3 && batteryPlan(268, 252, 3).cols < 3, "three devices keep their drawings");
console.log("meterPlan: ok");

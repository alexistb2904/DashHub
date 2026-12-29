import assert from "node:assert/strict";
import { GAP, ringPlan } from "../../src/widgets/ringPlan.ts";

const sizes = [[80, 60], [120, 90], [200, 90], [380, 90], [200, 200], [110, 400], [400, 260], [600, 400], [60, 60]];
for (const card of [false, true]) {
  for (const count of [1, 2, 3, 4, 6]) {
    for (const [width, height] of sizes) {
      const p = ringPlan(width, height, count, card);
      const where = `${card ? "card" : "ring"} ${count} in ${width}x${height}`;
      assert.ok(p.shown >= 1 && p.shown <= count, where);
      assert.ok(p.cols * p.rows >= p.shown, where);
      assert.ok(p.cols * p.dial + GAP * (p.cols - 1) <= width + 0.5 || p.shown === 1, `${where}: dials overflow the width`);
      assert.ok(p.rows * p.dial * (card ? 1 : 0.94) + GAP * (p.rows - 1) <= height + 0.5 || p.shown === 1, `${where}: dials overflow the height`);
    }
  }
}
assert.equal(ringPlan(600, 400, 4, false).shown, 4);
assert.equal(ringPlan(110, 400, 3, false).cols, 1);
assert.equal(ringPlan(380, 90, 3, true).cols, 3);
assert.ok(ringPlan(80, 60, 6, false).shown < 6);
console.log("ringPlan: ok");

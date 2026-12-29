import assert from "node:assert/strict";
import { planCovers } from "../../src/core/covers.ts";

const steam = { ratio: 1.5, min: 72, ideal: 120, scroll: "vertical" };

const few = planCovers(3, 800, 400, 10, 0, steam);
assert.equal(few.mode, "fit");
assert.equal(few.count, 3, "three covers side by side");
assert.ok(few.size * 1.5 <= 400 && few.size * 3 + 20 <= 800, "they fit the box");
assert.ok(few.size > 250, "and fill it");

const many = planCovers(60, 800, 400, 10, 0, steam);
assert.equal(many.mode, "vertical");
assert.equal(many.count, Math.round(810 / (many.size + 10)), "columns fill the width");
assert.ok(many.size >= 72);

const side = planCovers(60, 800, 400, 10, 20, { ...steam, scroll: "horizontal" });
assert.equal(side.mode, "horizontal");
assert.ok(side.count * (side.size * 1.5 + 20) + (side.count - 1) * 10 <= 400, "rows fit the height");
assert.ok(side.size >= 72);

const strip = planCovers(60, 800, 60, 6, 0, steam);
assert.equal(strip.mode, "vertical");
assert.ok(strip.size * 1.5 <= 60, "one whole row shows in a short widget");
assert.ok(strip.count * strip.size + (strip.count - 1) * 6 >= 800, "and it reaches both sides");

const spotify = planCovers(6, 576, 444, 12, 46, { ratio: 1, min: 90, ideal: 140, scroll: "vertical" }, 14);
assert.ok(2 * (spotify.size + 46) + 14 <= 444, "the row gap counts on its own");

assert.equal(planCovers(0, 800, 400, 10, 0, steam), null);
assert.equal(planCovers(5, 0, 400, 10, 0, steam), null);

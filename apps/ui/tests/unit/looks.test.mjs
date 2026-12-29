import assert from "node:assert/strict";
import { lookOf } from "../../src/core/logic.ts";

const w = {
	type: "button",
	bg: "#1c5133",
	corners: "6",
	looks: [
		{ name: "Playing", conds: [{ path: "media.playing", op: "true" }], style: { bg: "#2f7a3a", corners: "", opacity: "0.5" } },
		{
			join: "or",
			conds: [
				{ path: "system.cpu", op: ">", value: "90" },
				{
					join: "and",
					conds: [
						{ path: "media.title", op: "contains", value: "jazz" },
						{ path: "media.volume", op: "<", value: "20" },
					],
				},
			],
			style: { textColor: "#ff0000", evil: "url(x)" },
		},
	],
};

assert.equal(lookOf(w, {}), w, "no rule holds: the widget keeps its own style");
const playing = lookOf(w, { media: { playing: true, title: "jazz", volume: 5 } });
assert.equal(playing.bg, "#2f7a3a", "the first rule that holds wins");
assert.equal(playing.corners, "6", "an empty value keeps the widget's own");
assert.equal(playing.opacity, "0.5");
const grouped = lookOf(w, { media: { playing: false, title: "Jazz hour", volume: 10 }, system: { cpu: 3 } });
assert.equal(grouped.textColor, "#ff0000", "a group of conditions counts as one");
assert.equal(grouped.bg, "#1c5133");
assert.equal(grouped.evil, undefined, "only style keys are taken");
assert.equal(lookOf(w, { media: { title: "jazz", volume: 50 }, system: { cpu: 3 } }), w);
assert.equal(lookOf({ type: "text", looks: [{ conds: [], style: { bg: "#000" } }] }, {}).bg, undefined, "a rule without conditions never holds");
assert.equal(lookOf({ type: "text", looks: "junk" }, {}).bg, undefined);

console.log("looks ok");

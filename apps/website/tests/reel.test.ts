import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import test from "node:test";
import { LANGS } from "../app/i18n.ts";
import { BEATS, frame, picture } from "../app/reel.ts";
import { START } from "../app/stage.ts";

test("every moment of the phone hero has its picture, in every language", () => {
	for (const lang of Object.keys(LANGS))
		for (const { id } of BEATS)
			for (const done of [false, true]) assert.ok(existsSync(new URL(`../public${picture(lang, id, done)}`, import.meta.url)), picture(lang, id, done));
});

test("the PC changes when the finger lands, and only then", () => {
	for (const beat of BEATS) assert.notDeepEqual(frame(beat, false), frame(beat, true));
	assert.equal(frame(BEATS[0], false).chapter, "");
	assert.equal(frame(BEATS[2], false).pc.lamp, START.lamp);
	assert.equal(frame(BEATS[2], true).pc.lamp, 0);
});

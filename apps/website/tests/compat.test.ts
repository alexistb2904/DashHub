import assert from "node:assert/strict";
import { test } from "node:test";
import { advise, compare, epoch } from "../server/extensions/compat.ts";

const breaks = [
	{ version: "0.3.0", summary: "a" },
	{ version: "1.0.0", summary: "b" },
];
const at = (dashhub: string) => ({ dashhub, publishedAt: new Date() });

test("compare", () => {
	assert.ok(compare("0.10.0", "0.9.9") > 0);
	assert.equal(compare("v1.2.3", "1.2.3"), 0);
});

test("epoch counts breaks at or below", () => {
	assert.equal(epoch("0.2.9", breaks), 0);
	assert.equal(epoch("0.3.0", breaks), 1);
	assert.equal(epoch("2.0.0", breaks), 2);
});

test("advise picks the newest fitting release", () => {
	const releases = [at("0.3.1"), at("0.2.3"), at("0.2.0")];
	const old = advise(releases, "0.2.5", breaks);
	assert.equal(old.compatible, false);
	assert.equal(old.recommended, releases[1]);
	assert.deepEqual(
		old.between.map((b) => b.version),
		["0.3.0"]
	);
	const now = advise(releases, "0.4.0", breaks);
	assert.equal(now.compatible, true);
	assert.equal(now.between.length, 0);
	assert.equal(advise([], "0.4.0", breaks).latest, null);
});

test("a release needs at least the DashHub it was built for", () => {
	const releases = [at("0.2.9"), at("0.2.8")];
	const older = advise(releases, "0.2.8", breaks);
	assert.equal(older.compatible, false);
	assert.equal(older.needsUpdate, true);
	assert.equal(older.recommended, releases[1]);
	assert.equal(advise(releases, "0.2.9", breaks).recommended, releases[0]);
	assert.equal(advise([at("0.2.9")], "0.2.8", breaks).recommended, null);
});

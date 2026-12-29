import assert from "node:assert/strict";
import { test } from "node:test";
import { SKIP, asProfile } from "../server/profiles/profile-file.ts";

const exported = {
	format: "dashhub.profile",
	version: 1,
	profile: { name: "Stream", icon: "broadcast" },
	pages: [{ widgets: [{}, {}] }, { widgets: [{}] }],
	requires: ["obs", 3, "spotify"],
};

test("an export from DashHub is read with its counts and plugins", () => {
	const f = asProfile("setup/stream.json", JSON.stringify(exported));
	assert.ok(f);
	assert.equal(f.name, "Stream");
	assert.equal(f.pages, 2);
	assert.equal(f.widgets, 3);
	assert.deepEqual(f.requires, ["obs", "spotify"]);
});

test("other json, broken json and empty profiles are skipped", () => {
	assert.equal(asProfile("a.json", "{nope"), null);
	assert.equal(asProfile("a.json", JSON.stringify({ name: "x" })), null);
	assert.equal(asProfile("a.json", JSON.stringify({ ...exported, pages: [] })), null);
	assert.equal(asProfile("a.json", "null"), null);
});

test("a profile without a name takes the file name", () => {
	assert.equal(asProfile("dir/My Desk.json", JSON.stringify({ ...exported, profile: {} }))?.name, "My Desk");
});

test("tooling files are not read", () => {
	assert.ok(SKIP.test("package.json") && SKIP.test("web/tsconfig.json") && SKIP.test(".eslintrc.json"));
	assert.ok(!SKIP.test("profiles/stream.json"));
});

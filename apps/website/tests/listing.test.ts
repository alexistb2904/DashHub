import assert from "node:assert/strict";
import { test } from "node:test";
import { freeSlug } from "../server/listing.ts";

test("the address of a listing comes from its title, numbered when it is taken", async () => {
	const free = (title: string, ...taken: string[]) => freeSlug(title, "theme", async (slug) => taken.includes(slug));
	assert.equal(await free("My Theme!"), "my-theme");
	assert.equal(await free("My Theme!", "my-theme"), "my-theme-2");
	assert.equal(await free("My Theme!", "my-theme", "my-theme-2"), "my-theme-3");
	assert.equal(await free("x".repeat(60)), "x".repeat(48));
	assert.equal(await free("日本"), "theme");
});

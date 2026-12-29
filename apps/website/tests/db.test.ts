import assert from "node:assert/strict";
import { test } from "node:test";

process.env.DATABASE_URL ??= "postgres://localhost/unused";
const { containing } = await import("../server/db/index.ts");

test("a search for %, _ or \\ finds the character, not anything", () => {
	assert.equal(containing("50%_a\\b"), "%50\\%\\_a\\\\b%");
});

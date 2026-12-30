import assert from "node:assert/strict";
import { test } from "node:test";

process.env.DATABASE_URL ??= "postgres://localhost/unused";
process.env.PUBLIC_URL = "https://new.example";
process.env.OLD_PUBLIC_URL = "https://old.example/";
const { movedPage } = await import("../server/old-domain.ts");
const to = (url: string, method = "GET") => movedPage(new Request(url, { method }))?.headers.get("location") ?? null;

test("a page of the old domain moves with its path and parameters", () => {
	assert.equal(movedPage(new Request("http://old.example/"))?.status, 301);
	assert.equal(to("http://old.example/fr/extensions?category=media&q=a%20b"), "https://new.example/fr/extensions?category=media&q=a%20b");
	assert.equal(to("http://old.example/docs", "HEAD"), "https://new.example/docs");
	assert.equal(to("http://old.example//evil.example/x"), "https://new.example//evil.example/x");
});

test("forms, the admin area and every other domain stay where they are", () => {
	assert.equal(to("http://old.example/submit", "POST"), null);
	assert.equal(to("http://old.example/admin/feedback?id=1"), null);
	assert.equal(to("http://new.example/docs"), null);
	assert.equal(to("http://127.0.0.1:3000/docs"), null);
});

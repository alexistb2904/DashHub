import assert from "node:assert/strict";
import { test } from "node:test";
import { readManifest } from "../server/repositories/repos.ts";

const repo = { host: "github", path: "a/b", url: "https://github.com/a/b" } as const;

test("dashhub.json is read with a byte order mark, and refused past its size cap", async (t) => {
	const manifest = JSON.stringify({ id: "demo", dashhub: "0.5.0" });
	const answer = (body: string) => t.mock.method(globalThis, "fetch", async () => new Response(body));
	answer(`\uFEFF${manifest}`);
	assert.deepEqual(await readManifest(repo, "v1.0.0", "demo"), { id: "demo", dashhub: "0.5.0" });
	answer(manifest + " ".repeat(70 * 1024));
	assert.match(String(await readManifest(repo, "v1.0.0", "demo")), /not valid JSON/);
	answer("null");
	assert.match(String(await readManifest(repo, "v1.0.0", "demo")), /it must be "demo"/);
});

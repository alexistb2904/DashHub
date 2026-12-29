import assert from "node:assert/strict";
import { test } from "node:test";
import { type Repo, archiveUrl, bounded } from "../server/repositories/archive.ts";

const SHA = "0123456789abcdef0123456789abcdef01234567";

test("a release with a recorded commit downloads that commit, not the tag", () => {
	const hub = { host: "github", path: "someone/thing", url: "https://github.com/someone/thing" } as Repo;
	assert.equal(archiveUrl(hub, "v1.0.0", SHA), `https://codeload.github.com/someone/thing/zip/${SHA}`);
	assert.equal(archiveUrl(hub, "v1.0.0"), "https://codeload.github.com/someone/thing/zip/refs/tags/v1.0.0");
	const lab = { host: "gitlab", path: "group/sub/thing", url: "https://gitlab.com/group/sub/thing" } as Repo;
	assert.equal(archiveUrl(lab, "v1.0.0", SHA), `https://gitlab.com/group/sub/thing/-/archive/${SHA}/thing-${SHA}.zip`);
});

test("a recorded commit that isn't a commit id is ignored", () => {
	const hub = { host: "github", path: "someone/thing", url: "https://github.com/someone/thing" } as Repo;
	assert.equal(archiveUrl(hub, "v1.0.0", "../../other/repo"), "https://codeload.github.com/someone/thing/zip/refs/tags/v1.0.0");
});

test("an answer is read up to the limit, whatever its size header says", async () => {
	assert.equal(await bounded(new Response("hello"), 5), "hello");
	assert.equal(await bounded(new Response("hello!"), 5), null);
	assert.equal(await bounded(new Response("x", { headers: { "content-length": "999" } }), 5), null);
});

import assert from "node:assert/strict";
import { test } from "node:test";
import { redditPost, submitLink } from "../server/announcements/reddit.ts";

const release = (body: string) => ({ tag: "v1.2.3", body, url: "https://github.com/a/b/releases/tag/v1.2.3" });

test("the title is the first sentence of the notes", () => {
	assert.equal(redditPost("https://s", "a/b", release("DashHub 1.2.3 brings **Mac** keys. And more.\n\n## New\n\n- x")).title, "DashHub 1.2.3 brings Mac keys");
	assert.equal(redditPost("https://s", "a/b", release("## New\n\nFaster [pages](https://x). Done.")).title, "DashHub 1.2.3: Faster pages");
});

test("notes without a sentence, or with one too long, get the plain title", () => {
	assert.equal(redditPost("https://s", "a/b", release("## New\n\n- one\n- two")).title, "DashHub 1.2.3 is out");
	assert.equal(redditPost("https://s", "a/b", release(`${"long ".repeat(80)}.`)).title, "DashHub 1.2.3 is out");
});

test("pictures become links, issues are linked, and the footer has the download", () => {
	const { body } = redditPost("https://s", "a/b", release("Fixes #12 (#13).\n\n![shot](https://i.imgur.com/a.png)\n\n### Notes\n<!-- hidden -->"));
	assert.ok(body.includes("Fixes [#12](https://github.com/a/b/issues/12) ([#13](https://github.com/a/b/issues/13))."));
	assert.ok(body.includes("\n[shot](https://i.imgur.com/a.png)\n"));
	assert.ok(!body.includes("hidden"));
	assert.ok(body.includes("### Notes"));
	assert.ok(body.includes("**Download:** https://s/download"));
	assert.ok(body.endsWith("Stream Deck for your PC."));
});

test("the Reddit link drops the text when it would be too long", () => {
	assert.ok(submitLink("T & t", "body").endsWith("submit?type=TEXT&title=T%20%26%20t&text=body"));
	assert.ok(submitLink("T", "x".repeat(7000)).endsWith("title=T"));
});

test("a server release is titled with the server's name", () => {
	const post = redditPost("https://dashhub.example", "a/b", {
		tag: "server-v0.1.4",
		body: "Themes reach the screens the server serves.",
		url: "https://github.com/a/b/releases/tag/server-v0.1.4",
	});
	assert.equal(post.title, "DashHub Server 0.1.4: Themes reach the screens the server serves");
});

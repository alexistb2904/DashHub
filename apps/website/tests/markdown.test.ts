import assert from "node:assert/strict";
import { test } from "node:test";
import { renderMarkdown, youtubeId } from "../server/markdown.ts";

test("raw html is escaped, not run", () => {
	const html = renderMarkdown("<script>alert(1)</script>\n\n<img src=x onerror=alert(1)>");
	assert.ok(!html.includes("<script"));
	assert.ok(!html.includes("<img"));
});

test("unsafe links and foreign images are neutralised", () => {
	const html = renderMarkdown("[x](javascript:alert(1)) ![a](https://evil.example/a.png) ![b](https://i.imgur.com/b.png)");
	assert.ok(!html.includes("javascript:"));
	assert.ok(!html.includes('src="https://evil.example'));
	assert.ok(html.includes('src="https://i.imgur.com/b.png"'));
	assert.ok(html.includes('rel="nofollow ugc noopener noreferrer"'));
});

test("headings start at h2 and blob links become raw", () => {
	const html = renderMarkdown("# Title\n\n![s](https://github.com/a/b/blob/main/s.png)");
	assert.ok(html.includes("<h2>Title</h2>"));
	assert.ok(html.includes("https://github.com/a/b/raw/main/s.png"));
});

test("youtube ids", () => {
	assert.equal(youtubeId("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=3"), "dQw4w9WgXcQ");
	assert.equal(youtubeId("https://youtu.be/dQw4w9WgXcQ"), "dQw4w9WgXcQ");
	assert.equal(youtubeId("https://evil.com/watch?v=dQw4w9WgXcQ"), null);
});

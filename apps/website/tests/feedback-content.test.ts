import test from "node:test";
import assert from "node:assert/strict";
import { receipt, receiptHash, replyParts, feedbackImage, boundedBody, boundedForm, QUESTION } from "../server/feedback/feedback-content.ts";
import sharp from "sharp";

test("questions and requests are told apart from kind words", () => {
	const question = new RegExp(QUESTION.replaceAll("\\y", "\\b"), "i");
	for (const text of ["Would it be possible", "Can you add OBS", "It doesn\u2019t start", "Est-ce prévu", "いつですか？"]) assert.match(text, question, text);
	for (const text of ["Simply great", "Thanks a lot", "Very nice work", "Super application, merci", "A comfortable table"]) assert.doesNotMatch(text, question, text);
});

test("ticket capability is random, validated, and not stored as-is", () => {
	const a = receipt(),
		b = receipt();
	assert.notEqual(a, b);
	assert.notEqual(receiptHash(a), a);
	assert.equal(receiptHash("not-a-ticket"), null);
	assert.equal(receiptHash(a)?.length, 64);
});

test("plain text and HTTPS links are accepted, executable URLs are not", () => {
	assert.deepEqual(replyParts("  Go to Settings. ", "https://dashhub.alexistb.com/docs\nhttps://github.com/alexistb2904/DashHub")?.links.length, 2);
	assert.equal(replyParts("text", "javascript:alert(1)"), null);
	assert.equal(replyParts("text", "https://name:password@example.org/"), null);
	assert.equal(replyParts("x".repeat(4001), ""), null);
});

test("image bytes are verified, resized and re-encoded as WebP", async () => {
	const png = await sharp({ create: { width: 1800, height: 900, channels: 3, background: "blue" } })
		.png()
		.toBuffer();
	const res = await feedbackImage(new File([new Uint8Array(png)], "pic.png", { type: "image/png" }));
	assert.ok(res);
	const meta = await sharp(Buffer.from(res, "base64")).metadata();
	assert.equal(meta.format, "webp");
	assert.equal(meta.width, 1600);
	assert.equal(await feedbackImage(new File(["<svg/>"], "fake.png", { type: "image/png" })), null);
});

test("body cap does not trust a missing length header", async () => {
	assert.equal(await boundedBody(new Request("https://example.com", { method: "POST", body: "x".repeat(40) }), 30), null);
	assert.equal((await boundedBody(new Request("https://example.com", { method: "POST", body: "abc" }), 30))?.length, 3);
});

test("a form is read up to its cap", async () => {
	const form = (body: string) => new Request("https://example.com", { method: "POST", body: new URLSearchParams({ body }) });
	assert.equal((await boundedForm(form("hello"))).get("body"), "hello");
	await assert.rejects(boundedForm(form("x".repeat(3 * 1024 * 1024))), (e) => e instanceof Response && e.status === 413);
});

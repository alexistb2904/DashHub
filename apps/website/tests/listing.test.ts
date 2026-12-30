import assert from "node:assert/strict";
import { test } from "node:test";
import { useLocaleFrom } from "../app/i18n.ts";
import english from "../app/locales/en/store.json" with { type: "json" };

process.env.DATABASE_URL ??= "postgres://localhost/unused";
const { freeSlug, pickedImages, readListing } = await import("../server/listing.ts");

useLocaleFrom(() => ({ lang: "en", strings: english }));

const picture = (n: number) => `https://i.imgur.com/${n}.png`;
const ok = { title: "ab", summary: "1234567890", tags: "", images: "", description: "", youtube: "" };
const read = (fields: Partial<typeof ok>, max = 2) => readListing((name) => ({ ...ok, ...fields })[name as keyof typeof ok], max, "too many");

test("the shared fields of a listing are cleaned", () => {
	assert.deepEqual(read({ summary: "one  line\nof text", tags: "OBS, obs ,Music,,", images: `${picture(1)} ${picture(1)}\nhttps://github.com/you/repo/blob/main/a.png` }), {
		title: "ab",
		summary: "one line of text",
		tags: ["obs", "music"],
		images: [picture(1), "https://github.com/you/repo/raw/main/a.png"],
		errors: {},
	});
});

test("each shared field of a listing has its limits", () => {
	const wrong = (fields: Partial<typeof ok>) => Object.keys(read(fields).errors);
	const tags = (n: number) => Array.from({ length: n }, (_, i) => `t${i}`).join();
	assert.deepEqual(wrong({ title: "a" }), ["title"]);
	assert.deepEqual(wrong({ title: "a".repeat(60) }), []);
	assert.deepEqual(wrong({ title: "a".repeat(61) }), ["title"]);
	assert.deepEqual(wrong({ summary: "123456789" }), ["summary"]);
	assert.deepEqual(wrong({ summary: "a".repeat(200) }), []);
	assert.deepEqual(wrong({ summary: "a".repeat(201) }), ["summary"]);
	assert.deepEqual(wrong({ tags: tags(8) }), []);
	assert.deepEqual(wrong({ tags: tags(9) }), ["tags"]);
	assert.deepEqual(wrong({ tags: "a".repeat(24) }), []);
	assert.deepEqual(wrong({ tags: "a".repeat(25) }), ["tags"]);
	assert.deepEqual(wrong({ images: `${picture(1)} ${picture(2)}` }), []);
	assert.equal(read({ images: `${picture(1)} ${picture(2)} ${picture(3)}` }).errors.images, "too many");
	assert.deepEqual(wrong({ images: "https://elsewhere.example/a.png" }), ["images"]);
});

const wrongPictures = (n: number) => Object.keys(read({ description: Array.from({ length: n }, (_, i) => `![a](${picture(i)})`).join(" ") }).errors);

test("the pictures of the description stand in when there is no picture and no video", () => {
	const local = "http://localhost:5173/svg/123e4567-e89b-12d3-a456-426614174000.svg";
	const description = `![a](${picture(1)}) ![badge](https://raw.githubusercontent.com/a/b/main/badge.svg) \`![code](${picture(9)})\`\n\n- ![b](${local})\n- ![c](${picture(3)})\n\n![x](https://elsewhere.example/a.png)`;
	assert.deepEqual(read({ description }, 8).images, [picture(1), local, picture(3)]);
	assert.deepEqual(read({ description }).images, [picture(1), local]);
	assert.deepEqual(read({ description, images: picture(5) }).images, [picture(5)]);
	assert.deepEqual(read({ description, youtube: "https://youtu.be/dQw4w9WgXcQ" }).images, []);

	assert.deepEqual(wrongPictures(30), []);
	assert.deepEqual(wrongPictures(31), ["description"]);

	assert.deepEqual(pickedImages({ description, images: [picture(1), local, picture(3)] }, 8), []);
	assert.deepEqual(pickedImages({ description, images: [picture(1)] }, 8), [picture(1)]);
	assert.deepEqual(pickedImages({ description, images: [picture(1), local, picture(3)], youtubeId: "dQw4w9WgXcQ" }, 8).length, 3);
});

test("the address of a listing comes from its title, numbered when it is taken", async () => {
	const free = (title: string, ...taken: string[]) => freeSlug(title, "theme", async (slug) => taken.includes(slug));
	assert.equal(await free("My Theme!"), "my-theme");
	assert.equal(await free("My Theme!", "my-theme"), "my-theme-2");
	assert.equal(await free("My Theme!", "my-theme", "my-theme-2"), "my-theme-3");
	assert.equal(await free("x".repeat(60)), "x".repeat(48));
	assert.equal(await free("日本"), "theme");
});

import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import test from "node:test";
import { COMPARISONS, DISCOVERY_PATHS, NEST_GUIDE, PHONE_GUIDE, RIVALS, VERSUS, findComparison } from "../app/content/discover.ts";
import english from "../app/locales/en/discover.json" with { type: "json" };

const read = (value: unknown) => JSON.stringify(value, (_, v) => (typeof v === "string" ? ((english as Record<string, string>)[v] ?? v) : v));

test("discovery pages have distinct paths, titles and descriptions", () => {
	const pages = [PHONE_GUIDE, NEST_GUIDE, ...COMPARISONS];
	assert.equal(new Set(DISCOVERY_PATHS).size, pages.length);
	assert.equal(new Set(pages.map((page) => page.title)).size, pages.length);
	assert.equal(new Set(pages.map((page) => page.description)).size, pages.length);
	for (const { path } of pages) assert.match(path, /^\/(compare|guides)\/[a-z-]+$/);
});

test("comparison slugs are explicit and use existing local screenshots", () => {
	assert.equal(findComparison("stream-deck")?.name, "Stream Deck");
	assert.equal(findComparison("macro-deck")?.name, "Macro Deck");
	assert.equal(findComparison("phonebox")?.name, "PhoneBox");
	assert.equal(findComparison("unknown"), undefined);
	assert.equal(findComparison(undefined), undefined);
	for (const comparison of COMPARISONS) {
		assert.ok(readFileSync(new URL(`../public${comparison.image.src}`, import.meta.url)).length > 0);
	}
});

test("the four-way table is complete and every rival has a comparison page", () => {
	assert.equal(new Set(VERSUS.map((row) => row.topic)).size, VERSUS.length);
	for (const row of VERSUS) for (const cell of [row.dashhub, row.deck, row.macro, row.phonebox]) assert.ok(cell.text, row.topic);
	assert.doesNotMatch(read(VERSUS), /[;—]/);
	for (const c of COMPARISONS) assert.equal(RIVALS.filter((r) => r.name.endsWith(c.name)).length, 1, c.name);
});

test("comparisons are complete, sourced and free of banned punctuation", () => {
	for (const c of COMPARISONS) {
		assert.ok(c.rows.length >= 6, `${c.slug} rows`);
		assert.ok(c.faq.length >= 4, `${c.slug} faq`);
		assert.ok(c.sources.length >= 3, `${c.slug} sources`);
		for (const { src, small } of [c.image, ...c.scenes.map((s) => s.image), ...(c.looks ? [c.looks.dashhub, c.looks.other] : [])])
			for (const file of [src, small]) assert.ok(readFileSync(new URL(`../public${file}`, import.meta.url)).length > 0);
		const text = read(c);
		assert.doesNotMatch(text, /[;—]/, `${c.slug} has a semicolon or em dash`);
		for (const s of c.sources) assert.match(s.href, /^https:\/\//);
	}
});

test("every store capture has its light copy for phones", () => {
	const names = (dir: string, end: string) =>
		readdirSync(new URL(`../public/shots/${dir}`, import.meta.url))
			.filter((f) => f.endsWith(end))
			.map((f) => f.slice(0, -end.length));
	const small = new Set(names("small/", ".webp"));
	assert.deepEqual(
		names("", ".jpg").filter((name) => !small.has(name)),
		[],
		"ffmpeg -i x.jpg -vf scale=1080:-2 -quality 78 small/x.webp"
	);
});

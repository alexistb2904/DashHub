import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { BRANDS, markOf, MORE } from "../app/content/brands.ts";
import builtin from "../server/extensions/builtin.json" with { type: "json" };

test("every app on the home page has its drawing, and a link only when the store has its page", () => {
	const sprite = readFileSync(new URL("../app/icons/apps.svg", import.meta.url), "utf8");
	const pages = new Set(builtin.map((e) => e.slug));
	for (const { name, icon, slug, image } of BRANDS) {
		assert.ok(image ? existsSync(new URL(`../public/home/apps/${icon}.webp`, import.meta.url)) : sprite.includes(`<symbol id="${icon}"`), name);
		assert.ok(!slug || pages.has(slug), name);
	}
});

test("every bundled extension has its logo or a drawing in the store", () => {
	const read = (name: string) => readFileSync(new URL(`../app/icons/${name}.svg`, import.meta.url), "utf8");
	const glyphs = read("glyphs"),
		logos = read("apps") + read("apps-more");
	for (const { slug } of builtin) {
		const mark = markOf(slug);
		assert.ok(mark, slug);
		if ("glyph" in mark) assert.ok(glyphs.includes(`<symbol id="${mark.glyph}"`), slug);
		else
			assert.ok(
				[...BRANDS, ...MORE].some((b) => b.icon === mark.icon && (b.image || logos.includes(`<symbol id="${mark.icon}"`))),
				slug
			);
	}
});

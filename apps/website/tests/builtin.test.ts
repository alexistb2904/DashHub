import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { test } from "node:test";
import { CATEGORIES } from "../app/categories.ts";
import builtin from "../server/extensions/builtin.json" with { type: "json" };

const root = new URL("../../../", import.meta.url);

test("every bundled extension has a store page that is ready to read", () => {
	assert.equal(new Set(builtin.map((e) => e.slug)).size, builtin.length);
	const listed = new Set(builtin.map((e) => e.repoUrl.split("/plugins/")[1]));
	for (const folder of readdirSync(new URL("plugins", root))) assert.ok(folder.startsWith("_") || listed.has(folder), `${folder} is not in builtin.json`);
	for (const { slug, summary, description, category, repoUrl, images } of builtin) {
		assert.ok(
			CATEGORIES.some((c) => c.id === category),
			slug
		);
		assert.ok(summary && description.length > 200, slug);
		assert.doesNotMatch(summary + description, /[;—]/, slug);
		const folder = repoUrl.split("/tree/main/")[1];
		if (folder) assert.ok(existsSync(new URL(folder, root)), slug);
		for (const image of images) assert.ok(statSync(new URL(`../public${image}`, import.meta.url)).size < 220_000, image);
	}
});

test("the links of the descriptions to the docs land on a heading", () => {
	const anchors = (file: string) =>
		new Set(
			[...readFileSync(new URL(`docs/${file}`, root), "utf8").matchAll(/^#+ (.+)$/gm)].map(([, h]) =>
				h
					.toLowerCase()
					.replace(/[^\p{L}\p{N}\s-]/gu, "")
					.trim()
					.replaceAll(" ", "-")
			)
		);
	for (const { slug, description } of builtin)
		for (const [, file, anchor] of description.matchAll(/blob\/main\/docs\/([\w/-]+\.md)(?:#([\w-]+))?/g))
			assert.ok(anchor ? anchors(file).has(anchor) : existsSync(new URL(`docs/${file}`, root)), `${slug}: ${file}#${anchor}`);
});

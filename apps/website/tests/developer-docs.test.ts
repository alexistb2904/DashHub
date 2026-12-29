import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { test } from "node:test";
import { type Block, readDeveloperDocs } from "../scripts/developer-docs.ts";

const { sections, pages } = await readDeveloperDocs();
const root = new URL("../../../", import.meta.url);
const page = (path: string) => pages.find((p) => p.path === `/developers/${path}`)!;
const flat = (blocks: Block[]): Block[] => blocks.flatMap((b) => ("items" in b ? b.items.flatMap(flat) : [b]));
const html = (blocks: Block[]) =>
	flat(blocks)
		.map((b) => ("code" in b ? "" : "head" in b ? b.head + b.body : "html" in b ? b.html : ""))
		.join("\n");
const anchors = new Map(pages.map((p) => [p.path, new Set(flat(p.blocks).flatMap((b) => ("id" in b ? [b.id] : [])))]));

test("every section has its pages, its title and its text", () => {
	assert.ok(pages.length >= 40);
	for (const { id, title, text } of sections) assert.ok(title && text && pages.some((p) => p.folder === id), id);
});

test("a link goes to the page here, or to GitHub, and what it names exists", () => {
	const wrong: string[] = [];
	for (const p of pages) {
		for (const [, href] of html(p.blocks).matchAll(/(?:href|src)="([^"]*)"/g)) {
			const [path, anchor] = href.split("#");
			const file = /^https:\/\/github\.com\/alexistb2904\/DashHub\/(?:blob|tree)\/main\/(.*)/.exec(path)?.[1];
			const right = file !== undefined ? existsSync(new URL(file, root)) : /^https?:/.test(path) || !!anchors.get(path || p.path);
			const known = file !== undefined || /^https?:/.test(path) || !anchor || anchors.get(path || p.path)?.has(decodeURIComponent(anchor));
			if (!right || !known) wrong.push(`${p.source}: ${href}`);
		}
	}
	assert.deepEqual(wrong, []);
	const plugin = html(page("reference/plugin-class").blocks);
	assert.ok(plugin.includes('href="/developers/extensions/first-extension"'));
	assert.ok(html(page("development/building-desktop").blocks).includes('href="https://github.com/alexistb2904/DashHub/blob/main/docs/getting-started/'));
});

test("anchors are the ones GitHub makes", () => {
	assert.ok(anchors.get("/developers/ai/extension")!.has("fieldkey-label-kindtext-defaultnone-choicesnone-helpnone-extra"));
});

test("the raw version has no front matter, no relative link, and leads to other raw pages", () => {
	for (const { source, title, markdown } of pages) {
		assert.ok(markdown.startsWith(`# ${title}\n`), source);
		assert.deepEqual(
			[
				...markdown
					.replace(/^```.*?^```/gms, "")
					.replace(/`[^`\n]*`/g, "")
					.matchAll(/\]\(([^)]+)\)/g),
			]
				.map(([, href]) => href)
				.filter((href) => !/^(https?:|#|\/developers\/[\w/-]+\.md(#|$))/.test(href)),
			[],
			source
		);
	}
});

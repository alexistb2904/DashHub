import assert from "node:assert/strict";
import { globSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { bare, filesFor, langOf, localPath } from "../app/i18n.ts";

const root = new URL("..", import.meta.url);
const files = (pattern: string) => globSync(pattern, { cwd: root }).map((file) => file.replaceAll("\\", "/"));
const read = (file: string) => readFileSync(new URL(file, root), "utf8");
const strings = (lang: string): Record<string, string> => Object.assign({}, ...files(`app/locales/${lang}/*.json`).map((file) => JSON.parse(read(file))));
const en = strings("en");
/* The tags, the values and the links of a text, which its translation needs too. */
const marks = (text: string) => (text.match(/<\/?\d+\/?>|\{\d+\}|\]\([^)]+\)/g) ?? []).sort().join(" ");

for (const lang of ["fr", "es"])
	test(`every text has its ${lang} translation, with the same tags, values and links`, () => {
		const other = strings(lang);
		assert.deepEqual(
			Object.keys(en).filter((id) => !other[id]),
			[],
			"missing"
		);
		assert.deepEqual(
			Object.keys(other).filter((id) => !(id in en)),
			[],
			"not in English any more"
		);
		assert.deepEqual(
			Object.keys(en).filter((id) => marks(en[id]) !== marks(other[id])),
			[],
			"different marks"
		);
		assert.deepEqual(
			Object.keys(other).filter((id) => /[;—]/.test(other[id].replace(/<(\d+)>[^<]*<\/\1>/g, "")) && !/[;—]/.test(en[id])),
			[],
			"semicolon or long dash"
		);
	});

test("the code only names texts that exist, and every text is used", () => {
	const code = [...files("app/**/*.{ts,tsx}"), ...files("server/**/*.ts")].map(read).join("\n");
	const spaces = [...new Set(Object.keys(en).map((id) => id.split(".")[0]))].join("|");
	const used = new Set([...code.matchAll(new RegExp(`["'\`]((?:${spaces})\\.[a-z0-9_]+)["'\`]`, "g"))].map(([, id]) => id));
	const built = [...code.matchAll(new RegExp(`\`((?:${spaces})\\.[a-z0-9_]*)\\$\\{`, "g"))].map(([, start]) => start);
	assert.deepEqual(
		[...used].filter((id) => !(id in en) && !/\.(json|ts|tsx|py)$/.test(id)),
		[],
		"not in locales/en"
	);
	assert.deepEqual(
		Object.keys(en).filter((id) => !used.has(id) && !built.some((start) => id.startsWith(start))),
		[],
		"never used"
	);
});

test("an address keeps its language, and what has no translation keeps its address", () => {
	assert.equal(localPath("/docs/faq#free", "fr"), "/fr/docs/faq#free");
	assert.equal(localPath("/", "es"), "/es");
	assert.equal(localPath("/#try", "es"), "/es#try");
	assert.equal(localPath("/fr/download?x=1", "es"), "/es/download?x=1");
	assert.equal(localPath("/fr/download", "en"), "/download");
	for (const path of ["/admin/users", "/demo/editor.html", "/api/v1/extensions", "/profiles/a/download?file=b", "/compare/desk-off-900.webp", "https://github.com", "#top"])
		assert.equal(localPath(path, "fr"), path);
	assert.equal(bare("/fr"), "/");
	assert.equal(bare("/free"), "/free");
	assert.deepEqual(["/fr", "/fr/docs", "/free", "/es.data"].map(langOf), ["fr", "fr", "en", "es"]);
	assert.deepEqual(filesFor("/fr/docs/server/link-pc"), ["common", "docs", "docs-server-link-pc"]);
	assert.deepEqual(filesFor("/_root.data"), ["common", "home", "versus", "features"]);
});

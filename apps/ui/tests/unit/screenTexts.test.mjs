import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import test from "node:test";

const REPO = resolve(import.meta.dirname, "../../../..");
const SRC = join(REPO, "apps/ui/src");
const EN = join(SRC, "i18n/en");
// The two catalogues core/i18n.ts loads by itself. The others come with editor/texts.ts, which a screen never loads.
const ON_SCREENS = ["hub", "windows"];
const elsewhere = readdirSync(EN)
	.map((f) => f.replace(".json", ""))
	.filter((ns) => !ON_SCREENS.includes(ns));
const known = new Set(ON_SCREENS.flatMap((ns) => Object.keys(JSON.parse(readFileSync(join(EN, `${ns}.json`), "utf8")))));
// Their labels and error codes are only shown by the editor.
const EDITOR_ONLY = ["widgets/definitions.ts", "core/theme.ts"];

const missingOnScreens = (text) => [
	...[...text.matchAll(new RegExp(`["'\`]((?:${elsewhere.join("|")})\\.[a-z0-9_]+)`, "g"))].map((m) => m[1]),
	...[...text.matchAll(/["'`](hub\.[a-z0-9_]+)["'`]/g)].map((m) => m[1]).filter((key) => !known.has(key)),
];

function loadedBy(entry) {
	const seen = new Set();
	const visit = (file) => {
		if (seen.has(file)) return;
		seen.add(file);
		for (const [, types, path] of readFileSync(file, "utf8").matchAll(/(?:import(?!\.)|export)\s*(type\s)?[^;"'`]*["'](\.\.?\/[^"']*)["']/g)) {
			if (types) continue;
			const found = ["", ".ts", ".tsx"].map((end) => resolve(dirname(file), path + end)).find((f) => existsSync(f) && statSync(f).isFile());
			assert.ok(found, `${relative(SRC, file)} imports ${path}`);
			if (/\.tsx?$/.test(found)) visit(found);
		}
	};
	visit(join(SRC, entry));
	return [...seen].map((f) => relative(SRC, f).replaceAll("\\", "/"));
}

for (const entry of ["entries/hub.tsx", "entries/desktop.tsx"]) {
	test(`${entry} only shows texts a screen loads`, () => {
		const files = loadedBy(entry);
		for (const file of ["core/i18n.ts", "core/store.ts", "hub/PageGrid.tsx", "hub/FixSheet.tsx", "widgets/core.tsx", ...EDITOR_ONLY])
			assert.ok(files.includes(file), `${file} was not followed`);
		assert.deepEqual(
			files.filter((f) => f.startsWith("editor/")),
			[]
		);
		for (const file of files.filter((f) => !EDITOR_ONLY.includes(f))) assert.deepEqual(missingOnScreens(readFileSync(join(SRC, file), "utf8")), [], file);
	});
}

test("extensions only borrow texts a screen loads", () => {
	const scripts = readdirSync(join(REPO, "plugins"), { recursive: true }).filter((f) => f.endsWith(".js") && !f.includes("node_modules"));
	assert.ok(scripts.length);
	for (const file of scripts) assert.deepEqual(missingOnScreens(readFileSync(join(REPO, "plugins", file), "utf8")), [], file);
});

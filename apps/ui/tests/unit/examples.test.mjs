// The theme and Custom HTML formats are only read in TypeScript, so this checks the examples with the same readers.
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { readLook } from "../../src/core/theme.ts";
import { readManifest } from "../../src/widgets/htmlManifest.ts";

const root = new URL("../../../../examples/", import.meta.url);
const files = (kind, end) =>
	readdirSync(new URL(`${kind}/`, root))
		.filter((name) => name.endsWith(end))
		.map((name) => [name, readFileSync(new URL(`${kind}/${name}`, root), "utf8")]);

const themes = files("themes", ".json");
assert.ok(themes.length);
for (const [name, text] of themes) assert.deepEqual(readLook(JSON.parse(text)), JSON.parse(text), `${name}: DashHub would refuse or change it`);

const pages = files("custom-html", ".html");
assert.ok(pages.length);
for (const [name, code] of pages) {
	const written = JSON.parse(/<script type="application\/json" id="dashhub">([\s\S]*?)<\/script>/.exec(code)[1]);
	const read = readManifest(code);
	for (const part of ["actions", "settings"]) assert.equal(read[part].length, written[part].length, `${name}: an entry of ${part} would be dropped`);
	assert.equal(read.summary, written.summary, name);
}

const sources = [];
globalThis.window = { DashHub: { player: { register: (type, source) => sources.push(source) }, state: {}, t: (key) => key } };
await import(new URL("extensions/simple_player/widget.js", root));
assert.ok(sources.length && sources.every((source) => source.read && source.art && source.actions.toggle), "the player needs read, art and actions");

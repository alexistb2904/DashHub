import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { asLook } from "../../src/core/theme.ts";
import { forTheAi, jsonIn } from "../../src/editor/assistant/prompt.ts";

const theme = { dashhub_theme: 1, name: "Sea", accent: "#3f8fb0", css: ".tile { color: red }" };
const code = JSON.stringify(theme, null, 2);
assert.deepEqual(JSON.parse(jsonIn(code)), theme);
assert.deepEqual(JSON.parse(jsonIn(`Here it is:\n\n\`\`\`json\n${code}\n\`\`\`\nTry {this} next.`)), theme, "the code block wins over the text around it");
assert.deepEqual(JSON.parse(jsonIn(`Your theme: ${code} Enjoy!`)), theme);
assert.equal(jsonIn("no code here"), "");
for (const name of ["HUB_CREATOR.md", "THEME_CREATOR.md"]) {
	const guide = readFileSync(new URL(`../../../../${name}`, import.meta.url), "utf8");
	assert.ok(forTheAi(guide).startsWith("## For the AI assistant"), name);
	assert.ok(!/\]\((?!https:|#)/.test(guide), `${name}: a link must work outside the repository`);
}
const example = asLook(JSON.parse(/```json\r?\n([\s\S]*?)```/.exec(readFileSync(new URL("../../../../THEME_CREATOR.md", import.meta.url), "utf8"))[1]));
assert.ok(example?.dark && example.light, "the example of the theme guide is a valid theme");
console.log("prompt ok");

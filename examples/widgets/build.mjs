// node build.mjs : checks every widget of this folder and writes the code to paste on the site in dist/.
import fs from "node:fs";
import { fileURLToPath } from "node:url";

const here = fileURLToPath(new URL(".", import.meta.url)), MAX = 256 * 1024;
// Same pattern as server/dashhub/widget_code.py.
const ADDRESS = /(?:\b(?:https?|wss?):)?\/\/[^\s"'`<>()\\]{3,300}/i;
const LANGS = JSON.parse(fs.readFileSync(here + "translations.json", "utf8"));
// Texts that read the same everywhere: numbers, dice, sizes in grams, names of standards.
const SAME = /^(d?\d+|\w+, \d+ g|WEP)$/;
const WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const TYPES = ["text", "number", "bool", "select", "color", "path"], BUILT_IN = ["flow", "media", "windows"];
const list = JSON.parse(fs.readFileSync(here + "widgets.json", "utf8"));
let failed = false;

function inLanguage(lang, word) {
	const day = WEEKDAYS.indexOf(word);
	if (day >= 0) { const name = new Intl.DateTimeFormat(lang, { weekday: "long", timeZone: "UTC" }).format(Date.UTC(2024, 0, 1 + day)); return name[0].toLocaleUpperCase(lang) + name.slice(1); }
	const n = word.match(/\d+/)?.[0], text = LANGS[lang][word] ?? LANGS[lang][word.replace(n, "{n}")]?.replace("{n}", n);
	return text && [...word.matchAll(/{\d}/g)].every(([hole]) => text.includes(hole)) ? text : undefined;
}

fs.mkdirSync(here + "dist", { recursive: true });
for (const [slug, { name, w, h }] of Object.entries(list)) {
	const errors = [], source = fs.readFileSync(`${here}${slug}.html`, "utf8").trim();
	const block = source.match(/<script type="application\/json" id="dashhub">([\s\S]*?)<\/script>/);
	const manifest = block ? JSON.parse(block[1]) : {}, { actions = [], settings = [] } = manifest;
	const labels = [...settings.flatMap((s) => [s.label, ...(s.options ?? []).map((o) => o[1])]), ...actions.map((a) => a.note)];
	const texts = [...source.matchAll(/\bT\("((?:[^"\\]|\\.)*)"/g)].map((m) => JSON.parse(`"${m[1]}"`));
	const words = [...new Set([...labels, ...texts, ...settings.map((s) => s.default).filter((d) => d in LANGS.fr)])].filter((w) => !SAME.test(w));
	const translations = Object.fromEntries(Object.keys(LANGS).map((lang) => [lang, Object.fromEntries(words.map((w) => [w, inLanguage(lang, w) ?? errors.push(`no ${lang} for: ${w}`)]))]));
	// First in the page: the script that follows reads its words from it.
	const html = `<script type="application/json" id="dashhub">${JSON.stringify({ ...manifest, translations }).replace(/</g, "\\u003c")}</script>\n${source.replace(block?.[0] ?? "", "").trim()}`;
	const needs = [...new Set(actions.map((a) => a.do.split(".")[0]))].filter((p) => !BUILT_IN.includes(p));
	const code = JSON.stringify({ dashhub_widget: 1, name, widget: { type: "html", w, h, html, settings: {}, paths: [], actions, transparent: false }, needs });
	const presses = [...html.matchAll(/dashhub\.press\((\d+)\)/g)].map((m) => Number(m[1]));
	if (Buffer.byteLength(code) > MAX) errors.push("over 256 KB");
	if (ADDRESS.test(html)) errors.push(`names an address: ${html.match(ADDRESS)[0].slice(0, 60)}`);
	if (/@@/.test(html)) errors.push("a font is missing");
	if (actions.length > 32 || settings.length > 24) errors.push("too many actions or settings");
	if (settings.some((s) => !s.key || !s.label || !TYPES.includes(s.type))) errors.push("a setting is incomplete");
	if (presses.some((n) => n > actions.length)) errors.push("presses an action that does not exist");
	fs.writeFileSync(`${here}dist/${slug}.json`, code + "\n");
	failed ||= errors.length > 0;
	console.log(`${errors.length ? "FAIL" : "ok  "} ${slug.padEnd(13)} ${String(Math.ceil(code.length / 1024)).padStart(3)} KB  ${needs.join(", ")}${errors.map((e) => `\n     ${e}`).join("")}`);
}
if (failed) process.exitCode = 1;

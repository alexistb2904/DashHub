import { browser, filesFor, langOf, type Strings } from "./i18n";

const chunks = import.meta.glob<Strings>("./locales/*/*.json", { import: "default" });
const loaded = new Set<string>();
/** In the browser: the first page brings its own texts, the next ones fetch what they miss. */
export async function loadStrings(path: string) {
	browser.lang = langOf(path);
	const missing = filesFor(path)
		.map((file) => `./locales/${browser.lang}/${file}.json`)
		.filter((file) => file in chunks && !loaded.has(file));
	await Promise.all(missing.map(async (file) => (Object.assign(browser.strings, await chunks[file]()), loaded.add(file))));
}
export function startStrings(path: string, strings: Strings) {
	browser.lang = langOf(path);
	Object.assign(browser.strings, strings);
	for (const file of filesFor(path)) loaded.add(`./locales/${browser.lang}/${file}.json`);
}

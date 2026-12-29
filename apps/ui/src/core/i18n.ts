import { signal } from "@preact/signals";
import { lang } from "./lang.ts";

// English (the fallback) and French ship in the main bundle. Every other language is its own chunk, fetched only by
// the screens that use it, so a Nest Hub doesn't download and parse fifteen languages.
// Only the texts a screen shows are here: the pages with the editor add the others with editor/catalogues.ts.
const eager = import.meta.glob<Record<string, string>>("../i18n/{en,fr}/{hub,windows}.json", { eager: true, import: "default" });
const lazy = import.meta.glob<Record<string, string>>(["../i18n/*/{hub,windows}.json", "!../i18n/{en,fr}/*.json"], { import: "default" });

const folder = (path: string) => path.split("/").at(-2);

const FALLBACK: Record<string, string> = {};
const loaded: Record<string, Record<string, string>> = { en: {}, fr: {} };

/** Before the first setLanguage(), which makes the table and marks a language as loaded. */
export function addCatalogues(texts: typeof eager, chunks: typeof lazy) {
	for (const [path, data] of Object.entries(texts)) Object.assign(folder(path) === "en" ? FALLBACK : loaded.fr, data);
	Object.assign(lazy, chunks);
}
addCatalogues(eager, {});

async function fetchLanguage(code: string) {
	const parts = await Promise.all(
		Object.entries(lazy)
			.filter(([path]) => folder(path) === code)
			.map(([, get]) => get())
	);
	return Object.assign({}, ...parts) as Record<string, string>;
}

export { lang };
export const timeFormat = signal<"auto" | "24" | "12">("auto");
// Bumped when a table changes, so t() re-renders even when the language code itself stays the same.
const revision = signal(0);
let table = FALLBACK;
let fromPlugins: Record<string, string> = {};
let borrowed: Record<string, string> = {};
let wanted = "en";

export function setLanguage(code: string, pluginStrings: Record<string, string> = {}) {
	wanted = code;
	fromPlugins = pluginStrings;
	document.documentElement.lang = code;
	const apply = () => {
		if (wanted !== code) return;
		table = { ...FALLBACK, ...loaded[code] };
		lang.value = code;
		revision.value++;
	};
	if (loaded[code]) return apply();
	// Until the chunk arrives the page stays in the language it had; an unknown code stays on English.
	fetchLanguage(code).then(
		(data) => {
			loaded[code] = data;
			apply();
		},
		() => {
			loaded[code] = {};
			apply();
		}
	);
}

/** The texts of extensions that are off, kept apart: the next manifest replaces the ones of the extensions that are on. */
export function borrowStrings(strings: Record<string, string>) {
	borrowed = { ...borrowed, ...strings };
	revision.value++;
}

export function t(key: string, values?: Record<string, unknown>): string {
	void lang.value;
	void revision.value;
	let out = table[key] ?? fromPlugins[key] ?? borrowed[key] ?? key;
	if (values) out = out.replace(/\{(\w+)\}/g, (all, name) => (name in values ? String(values[name]) : all));
	return out;
}

export function locale() {
	const regions: Record<string, string> = {
		fr: "fr-FR",
		en: "en-US",
		nb: "nb-NO",
		pt: "pt-BR",
		zh: "zh-CN",
		de: "de-DE",
		es: "es-ES",
		ja: "ja-JP",
		ko: "ko-KR",
		nl: "nl-NL",
		pl: "pl-PL",
		ru: "ru-RU",
		uk: "uk-UA",
		tr: "tr-TR",
		id: "id-ID",
		it: "it-IT",
	};
	const region = regions[lang.value] ?? lang.value;
	return timeFormat.value === "auto" ? region : `${region}-u-hc-h${timeFormat.value === "24" ? 23 : 12}`;
}

/** Hours and minutes, as the time format setting writes them. */
export const hourMinute = (date: Date) => date.toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" });
/** A stored "HH:MM", written the same way. */
export const clockTime = (time: string) => hourMinute(new Date(`2000-01-01T${time}`));

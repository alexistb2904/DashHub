/* Every text of the site has an id, "page.what_it_says", and one file per page in locales/<language>/. `t` gives the text in the language of the page. */
import { Children, cloneElement, Fragment, type ReactElement, type ReactNode, createElement } from "react";

export const LANGS = { en: "English", fr: "Français", es: "Español" } as const;
export type Lang = keyof typeof LANGS;
export type Strings = Record<string, string>;
export type Locale = { lang: Lang; strings: Strings };

/* What the browser shows, filled by strings.ts. */
export const browser: Locale = { lang: "en", strings: {} };
let current = () => browser;
/* The browser has one language per page load. The server has one per request, see server/locale.ts. */
export const useLocaleFrom = (source: () => Locale) => void (current = source);
export const lang = () => current().lang;

/* What has a page in each language. The rest (admin, API, pictures, the demo) has one address. */
const PAGES = new Set([
	"",
	"download",
	"guides",
	"compare",
	"extensions",
	"submit",
	"profiles",
	"themes",
	"widgets",
	"share",
	"docs",
	"publishing",
	"u",
	"login",
	"account",
	"terms",
	"privacy",
	"search",
]);
const FILES = /^\/(account\/export|compare\/.+\.webp|docs\/guide\.md|extensions\/[^/]+\/readme\.md|profiles\/[^/]+\/(readme\.md|download))/;

export const langOf = (path: string): Lang => (/^\/(fr|es)(?=[/.?#]|$)/.exec(path)?.[1] as Lang) ?? "en";
export const bare = (path: string) => path.replace(/^\/(fr|es)(?=[/?#]|$)/, "").replace(/^(?!\/)/, "/");
export function localPath(path: string, to: Lang = lang()) {
	const plain = bare(path);
	if (to === "en" || !path.startsWith("/") || FILES.test(plain) || !PAGES.has(/^\/([^/?#]*)/.exec(plain)![1])) return path.startsWith("/") ? plain : path;
	return `/${to}${plain}`.replace(/\/(?=$|[?#])/, "");
}

/** The demo, in the language of the page. */
export const demoUrl = () => `/demo/hub.html?stage&lang=${lang()}`;

/** The files of texts a page needs. */
export function filesFor(path: string) {
	const [first, ...rest] = bare(path)
		.split(/[?#]/)[0]
		.replace(/\.data$/, "")
		.split("/")
		.filter(Boolean);
	if (!first || first === "_root") return ["common", "home", "versus", "features"];
	if (rest[0] === "troubleshooting") return ["common", "docs", "docs-troubleshooting", "docs-faq"];
	if (first === "docs") return ["common", "docs", ...(rest.length ? [["docs", ...rest].join("-")] : ["docs-troubleshooting", "discover", "versus"])];
	if (first === "guides" || first === "compare") return ["common", "docs", "discover", "versus"];
	if (first === "terms" || first === "privacy") return ["common", "legal"];
	if (first === "download" || first === "publishing") return ["common", "docs", first];
	if (first === "developers") return ["common", "docs"];
	if (first === "search") return ["common"];
	return ["common", "store", "account"];
}

/** On the server: the texts to send with a page. */
export function stringsFor(path: string): Strings {
	const files = new Set(filesFor(path));
	return Object.fromEntries(Object.entries(current().strings).filter(([id]) => files.has(id.slice(0, id.indexOf(".")))));
}

/** On the server: every text of one file, to search in it. */
export const stringsIn = (file: string) => Object.entries(current().strings).flatMap(([id, text]) => (id.startsWith(`${file}.`) ? [text.replace(/<\/?\d+\/?>|\{\d+\}/g, "")] : []));

/** The part of each text of a file that fits a pattern. */
export const stringsWith = (file: string, part: RegExp) =>
	Object.entries(current().strings).flatMap(([id, text]) => (id.startsWith(`${file}.`) ? (part.exec(text)?.[1] ?? []) : []));

const fill = (text: string, values: unknown[]) => text.replace(/\{(\d+)\}/g, (_, n) => String(values[n] ?? ""));
export function t(text: string, ...values: unknown[]): string;
export function t<T>(value: T): T;
export function t(text: unknown, ...values: unknown[]) {
	if (typeof text !== "string") return text;
	const found = current().strings[text] ?? text;
	return values.length ? fill(found, values) : found;
}

/* A sentence with elements in it: <0>words</0> goes in the first one, <0/> is an element kept whole, {0} a value. */
export function rich(text: string, elements: ReactElement[], ...values: ReactNode[]): ReactNode {
	const parts = t(text).split(/(<\/?\d+\/?>|\{\d+\})/);
	let at = 0;
	const until = (end?: string): ReactNode[] => {
		const out: ReactNode[] = [];
		while (at < parts.length) {
			const part = parts[at++];
			if (part === end) break;
			const [, value] = /^\{(\d+)\}$/.exec(part) ?? [];
			const [, element, alone] = /^<(\d+)(\/?)>$/.exec(part) ?? [];
			if (value) out.push(values[+value]);
			else if (element) out.push(alone ? elements[+element] : cloneElement(elements[+element], undefined, ...until(`</${element}>`)));
			else if (part) out.push(part);
		}
		return out;
	};
	return createElement(Fragment, null, ...Children.toArray(until()));
}

const LOCALES = { en: "en-GB", fr: "fr-FR", es: "es-ES" };
export const locale = () => LOCALES[lang()];

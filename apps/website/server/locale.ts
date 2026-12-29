import { AsyncLocalStorage } from "node:async_hooks";
import { redirect } from "react-router";
import { type Lang, type Locale, LANGS, langOf, localPath, useLocaleFrom } from "../app/i18n";

const files = import.meta.glob<Record<string, string>>("../app/locales/*/*.json", { eager: true, import: "default" });
const LOCALES = Object.fromEntries(
	Object.keys(LANGS).map((lang) => [
		lang,
		{ lang, strings: Object.assign({}, ...Object.entries(files).flatMap(([path, strings]) => (path.includes(`/${lang}/`) ? [strings] : []))) },
	])
) as Record<Lang, Locale>;

const request = new AsyncLocalStorage<Locale>();
useLocaleFrom(() => request.getStore() ?? LOCALES.en);

/** Everything a request does, its loaders and its render, happens in the language of its address. */
export const inLocale = <T>(path: string, run: () => T) => request.run(LOCALES[langOf(path)], run);

/** The language a first visit to the home page should land on. Search engines send no Accept-Language, so they always get the page they asked for. */
export function preferred(headers: Headers): Lang {
	const chosen = /(?:^|;\s*)lang=(en|fr|es)\b/.exec(headers.get("cookie") ?? "")?.[1];
	if (chosen) return chosen as Lang;
	const wanted = (headers.get("accept-language") ?? "")
		.split(",")
		.map((part) => {
			const [tag, q] = part.trim().split(";q=");
			return { lang: tag.slice(0, 2).toLowerCase(), q: q ? Number(q) : 1 };
		})
		.filter(({ lang, q }) => lang in LANGS && q > 0)
		.sort((a, b) => b.q - a.q);
	return (wanted[0]?.lang as Lang) ?? "en";
}

/** Sends a visitor who arrives on the home page to their language. Moving around the site never does. */
export function greet(request: Request) {
	const { headers } = request;
	if (new URL(request.url).pathname !== "/" || headers.get("sec-fetch-dest") !== "document" || headers.get("sec-fetch-site") === "same-origin") return;
	const lang = preferred(headers);
	if (lang !== "en") throw redirect(localPath("/", lang), { headers: { Vary: "Accept-Language, Cookie" } });
}

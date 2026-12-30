import type { MetaDescriptor } from "react-router";

export const SITE = "DashHub";
export const DISCORD = "https://discord.gg/M5Wr5Np6JK";
import { SUBREDDIT } from "../server/announcements/reddit.ts";
import { SVG } from "./cover.ts";
import { LANGS, type Lang, lang, locale, localPath, t } from "./i18n.ts";

export const REDDIT = SUBREDDIT;

const OG_LOCALES = { en: "en_US", fr: "fr_FR", es: "es_ES" };

/* Structured data in the language of the page: its texts, its links and `inLanguage`. */
function localized(value: any, origin: string): any {
	if (Array.isArray(value)) return value.map((item) => localized(item, origin));
	if (value && typeof value === "object") return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, key === "inLanguage" ? lang() : localized(item, origin)]));
	if (typeof value !== "string") return value;
	return value.startsWith(`${origin}/`) ? origin + localPath(value.slice(origin.length)) : t(value);
}

/** Google cuts a title after about 60 characters: the first of these that fits, else the last. */
export const fitTitle = (...titles: string[]) => titles.find((title) => title.length <= 60) ?? titles.at(-1)!;
export const listingTitle = (id: string, name: string) => fitTitle(t(id, name), `${name} | ${SITE}`, name);

type Seo = { title: string; description: string; origin: string; path: string; image?: string; noindex?: boolean; type?: string; jsonLd?: object | object[] };

export function seo({ title, description, origin, path, image, noindex, type = "website", jsonLd }: Seo): MetaDescriptor[] {
	const url = origin + localPath(path);
	title = t(title);
	description = t(description);
	// Discord, X and Facebook don't show SVG previews.
	const own = image && !SVG.test(image) ? new URL(image, origin).href : null;
	const img = own ?? `${origin}/og.png`;
	const card = image?.startsWith("/og/");
	const alt = own ? title : t("common.dashhub_on_a_nest_hub_a");
	const tags: MetaDescriptor[] = [
		{ title },
		{ name: "description", content: description },
		{ tagName: "link", rel: "canonical", href: url },
		...(noindex || localPath(path, "fr") === path
			? []
			: [...Object.keys(LANGS), "x-default"].map((to) => ({
					tagName: "link",
					rel: "alternate",
					hrefLang: to,
					href: origin + localPath(path, to in LANGS ? (to as Lang) : "en"),
				}))),
		{ property: "og:site_name", content: SITE },
		{ property: "og:type", content: type },
		{ property: "og:title", content: title },
		{ property: "og:description", content: description },
		{ property: "og:url", content: url },
		{ property: "og:image", content: img },
		{ property: "og:image:alt", content: alt },
		...(own && !card
			? []
			: [
					{ property: "og:image:width", content: "1200" },
					{ property: "og:image:height", content: "630" },
					{ property: "og:image:type", content: card ? "image/jpeg" : "image/png" },
				]),
		{ property: "og:locale", content: OG_LOCALES[lang()] },
		{ name: "twitter:card", content: "summary_large_image" },
		{ name: "twitter:title", content: title },
		{ name: "twitter:description", content: description },
		{ name: "twitter:image", content: img },
		{ name: "twitter:image:alt", content: alt },
	];
	tags.push({ name: "robots", content: noindex ? "noindex, follow" : "max-image-preview:large" });
	for (const ld of [jsonLd ?? []].flat()) tags.push({ "script:ld+json": localized(ld, origin) });
	return tags;
}

export const crumbs = (origin: string, items: [string, string][]) => ({
	"@context": "https://schema.org",
	"@type": "BreadcrumbList",
	itemListElement: items.map(([name, path], i) => ({ "@type": "ListItem", position: i + 1, name, item: origin + path })),
});

const REPO = "https://github.com/alexistb2904/DashHub";
const ctx = "https://schema.org";

export const LINK = /\[([^\]]+)\]\(([^)]+)\)/g;
export const plain = (text: string) => t(text).replace(LINK, "$1");

export const org = (origin: string) => ({
	"@type": "Organization",
	name: SITE,
	url: `${origin}/`,
	logo: `${origin}/logo.png`,
	sameAs: [REPO, DISCORD, REDDIT],
});

export const article = (origin: string, { title, description, path, image }: { title: string; description: string; path: string; image?: string }) => ({
	"@context": ctx,
	"@type": "TechArticle",
	headline: title,
	description,
	url: origin + path,
	mainEntityOfPage: origin + path,
	inLanguage: "en",
	...(image && { image }),
	author: org(origin),
	publisher: org(origin),
});

export const howTo = (name: string, steps: { name: string; text: string }[], totalTime?: string) => ({
	"@context": ctx,
	"@type": "HowTo",
	name,
	...(totalTime && { totalTime }),
	step: steps.map((s, position) => ({ "@type": "HowToStep", position: position + 1, ...s })),
});

export const faqPage = (items: { q: string; a: string }[]) => ({
	"@context": ctx,
	"@type": "FAQPage",
	mainEntity: items.map(({ q, a }) => ({ "@type": "Question", name: q, acceptedAnswer: { "@type": "Answer", text: a } })),
});

export const app = ({ name, url, os }: { name: string; url: string; os: string }) => ({
	"@type": "SoftwareApplication",
	name,
	url,
	applicationCategory: "UtilitiesApplication",
	operatingSystem: os,
});

export const webPage = (origin: string, { name, description, path, type = "WebPage" }: { name: string; description: string; path: string; type?: string }) => ({
	"@context": ctx,
	"@type": type,
	name,
	description,
	url: origin + path,
	inLanguage: "en",
	isPartOf: { "@type": "WebSite", name: SITE, url: `${origin}/` },
	publisher: org(origin),
});

export const itemList = (origin: string, items: [string, string][]) => ({
	"@type": "ItemList",
	numberOfItems: items.length,
	itemListElement: items.map(([name, path], i) => ({ "@type": "ListItem", position: i + 1, name, url: origin + path })),
});

export const date = (d: Date | string | null | undefined) =>
	d ? new Date(d).toLocaleDateString(locale(), { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }) : "";

export const count = (n: number) => (n >= 10_000 ? `${Math.round(n / 1000)}k` : n >= 1000 ? `${(n / 1000).toFixed(1).replace(/\.0$/, "")}k` : String(n));

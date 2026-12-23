import type { MetaDescriptor } from "react-router";

export const SITE = "DashHub";
export const DISCORD = "https://discord.gg/M5Wr5Np6JK";
import { SUBREDDIT } from "../server/reddit";

export const REDDIT = SUBREDDIT;

type Seo = { title: string; description: string; origin: string; path: string; image?: string; noindex?: boolean; type?: string; jsonLd?: object | object[] };

export function seo({ title, description, origin, path, image, noindex, type = "website", jsonLd }: Seo): MetaDescriptor[] {
	const url = origin + path;
	// Discord, X and Facebook don't show SVG previews.
	const own = image && !/\.svg(\?|$)/i.test(image) ? image : null;
	const img = own ?? `${origin}/og.png`;
	const alt = own ? title : "DashHub on a Nest Hub: a clock, a music player with lyrics, Discord and the mixer, labeled, next to the words: The screen on your desk is now a control deck for your PC.";
	const tags: MetaDescriptor[] = [
		{ title },
		{ name: "description", content: description },
		{ tagName: "link", rel: "canonical", href: url },
		{ property: "og:site_name", content: SITE },
		{ property: "og:type", content: type },
		{ property: "og:title", content: title },
		{ property: "og:description", content: description },
		{ property: "og:url", content: url },
		{ property: "og:image", content: img },
		{ property: "og:image:alt", content: alt },
		...(own
			? []
			: [
					{ property: "og:image:width", content: "1200" },
					{ property: "og:image:height", content: "630" },
					{ property: "og:image:type", content: "image/png" },
				]),
		{ property: "og:locale", content: "en_US" },
		{ name: "twitter:card", content: "summary_large_image" },
		{ name: "twitter:title", content: title },
		{ name: "twitter:description", content: description },
		{ name: "twitter:image", content: img },
		{ name: "twitter:image:alt", content: alt },
	];
	if (noindex) tags.push({ name: "robots", content: "noindex, follow" });
	for (const ld of [jsonLd ?? []].flat()) tags.push({ "script:ld+json": ld });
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
export const plain = (text: string) => text.replace(LINK, "$1");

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
	d ? new Date(d).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }) : "";

export const count = (n: number) => (n >= 10_000 ? `${Math.round(n / 1000)}k` : n >= 1000 ? `${(n / 1000).toFixed(1).replace(/\.0$/, "")}k` : String(n));

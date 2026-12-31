import { GROUPS } from "../app/content/faq";
import { FIXES } from "../app/content/fixes";
import { COMPARE, GUIDES } from "../app/content/guides";
import { SERVER_PAGES } from "../app/components/docs/ServerDocs";
import { stringsIn, t } from "../app/i18n";
import { type Entry, correct, fold, headingFor, match, wordsOf } from "../app/search";
import { plain } from "../app/seo";
import { cached } from "./cache";
import { developerPages } from "./seo/developers";
import { type Card, categoryName, listCards } from "./extensions/catalog";
import { listPacks } from "./profiles/packs";
import { listShares } from "./shares/share-store";

type Hit = { to: string; title: string; text: string; image?: string | null };
export type Results = { id: "guides" | "questions" | "extensions" | "profiles" | "themes" | "widgets" | "developers"; total: number; hits: Hit[] }[];

/* The texts of a guide are in the file named after its address. */
const guides = (): Entry[] =>
	[{ to: "/download", title: "common.download_dashhub", text: "common.turn_the_screen_on_your_desk" }, ...GUIDES, ...SERVER_PAGES.slice(1), ...COMPARE].map((g) => ({
		to: g.to,
		title: t(g.title),
		text: t(g.text),
		body: g.to === "/docs/faq" ? "" : `${stringsIn(g.to.slice(1).replaceAll("/", "-")).join(" ")} ${("words" in g && g.words) || ""}`,
	}));

/* The other ones answer with the texts of the FAQ, which has them already. */
const fixes = (): Entry[] =>
	FIXES.flatMap((g) => g.fixes)
		.filter((fix) => fix.steps[0].startsWith("docs-troubleshooting."))
		.map((fix) => ({ to: `/docs/troubleshooting#${fix.id}`, title: t(fix.q), text: plain(fix.steps[0]), body: fix.steps.map(plain).join(" ") }));

const questions = (): Entry[] =>
	GROUPS.flatMap((g) => g.questions).map((item) => ({
		to: `/docs/faq#${item.id}`,
		title: t(item.q),
		text: plain(item.a),
		body: `${t(item.also ?? "")} ${(item.more ?? []).flatMap((part) => (typeof part === "string" ? plain(part) : part.flat().map(plain))).join(" ")}`,
	}));

const asHit = (e: Card) => ({ to: `/extensions/${e.slug}`, title: e.title, text: e.summary, image: e.logo });

const extensions = async () =>
	(await listCards({ size: 5000 })).items.map((e) => ({
		...asHit(e),
		body: `${e.slug} ${e.tags.join(" ")} ${categoryName(e.category)}`,
	}));

const developers = (): Entry[] => developerPages.map((page) => ({ to: page.path, title: page.title, text: page.description, body: page.words }));

const inFull = (): Entry[] => developerPages.map((page) => ({ to: page.path, title: page.title, text: page.description, body: page.markdown }));

const findDeveloper = (q: string, found = match(q, developers())) =>
	group(
		"developers",
		found.map((entry) => {
			const heading = headingFor(q, entry.title, developerPages.find((page) => page.path === entry.to)!.headings);
			return heading ? { ...entry, to: `${entry.to}#${heading.id}`, text: heading.text } : entry;
		}),
		24
	);

const group = (id: Results[number]["id"], all: Hit[], most = 8) => ({
	id,
	total: all.length,
	hits: all.slice(0, most).map(({ to, title, text, image }) => ({ to, title, text, image })),
});

async function find(q: string, within?: "developers"): Promise<Results> {
	if (within) return [findDeveloper(q), findDeveloper(q, match(q, inFull()))].filter((g) => g.total).slice(0, 1);
	const [cards, packs, themes, widgets] = await Promise.all([
		listCards({ q, size: 24, typos: false }),
		cached(`packs:${q.toLowerCase()}`, 30_000, () => listPacks(q, "downloads")),
		listShares("theme", q, "popular"),
		listShares("widget", q, "popular"),
	]);
	const at = (path: string) => (row: { slug: string; title: string; summary: string }) => ({ to: `${path}/${row.slug}`, title: row.title, text: row.summary });
	const named = (g: Results[number]) => Math.max(...g.hits.map((hit) => (fold(hit.title) === fold(q) ? 2 : Number(fold(hit.title).includes(fold(q))))));
	return [
		group("guides", match(q, guides())),
		group("questions", match(q, [...fixes(), ...questions()])),
		{ ...group("extensions", cards.items.map(asHit), 24), total: cards.total },
		group("widgets", widgets.map(at("/widgets"))),
		group("themes", themes.map(at("/themes"))),
		group("profiles", packs.map(at("/profiles"))),
		findDeveloper(q),
	]
		.filter((g) => g.total)
		.sort((a, b) => named(b) - named(a));
}

/** What the site has for these words, or for the closest ones when they are mistyped. */
export async function searchSite(q: string, within?: "developers"): Promise<{ used: string; results: Results }> {
	const results = await find(q, within);
	if (results.length) return { used: q, results };
	const cards = await extensions();
	const known = new Set([...guides(), ...fixes(), ...questions(), ...developers(), ...cards].flatMap((e) => wordsOf(e.title)).concat(cards.flatMap((e) => wordsOf(e.body))));
	const used = correct(q, known);
	return used === wordsOf(q).join(" ") ? { used: q, results } : { used, results: await find(used, within) };
}

const FIRST = ["discord", "spotify", "homeassistant", "agents", "games", "lights"].map((slug) => `/extensions/${slug}`);

/** Where to go when a search has nothing to show. */
export async function startingPoints(): Promise<Results> {
	const cards = await extensions();
	return [
		group("guides", guides().slice(1, 5)),
		group(
			"extensions",
			FIRST.flatMap((to) => cards.find((e) => e.to === to) ?? [])
		),
	];
}

/** The questions and their answers, for llms-full.txt. */
export const faqMarkdown = () => ["## Questions and answers", "", ...GROUPS.flatMap((g) => g.questions).flatMap((item) => [`### ${t(item.q)}`, "", plain(item.a), ""])].join("\n");

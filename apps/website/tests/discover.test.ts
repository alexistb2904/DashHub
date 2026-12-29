import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import test from "node:test";
import { COMPARISONS, DISCOVERY_PATHS, NEST_GUIDE, PHONE_GUIDE, RIVALS, VERSUS, findComparison } from "../app/content/discover.ts";
import { ANSWERS, DESKS, LINKS, LOOKS, OTHERS, PRICES, RIVAL_IDS, RIVAL_PICTURES, SHOP, WIPES } from "../app/content/rounds.ts";
import discover from "../app/locales/en/discover.json" with { type: "json" };
import versus from "../app/locales/en/versus.json" with { type: "json" };

const english: Record<string, string> = { ...discover, ...versus };
const read = (value: unknown) => JSON.stringify(value, (_, v) => (typeof v === "string" ? (english[v] ?? v) : v));
const picture = (file: string) => assert.ok(readFileSync(new URL(`../public${file}`, import.meta.url)).length > 0);

test("discovery pages have distinct paths, titles and descriptions", () => {
	const pages = [PHONE_GUIDE, NEST_GUIDE, ...COMPARISONS];
	assert.equal(new Set(DISCOVERY_PATHS).size, pages.length);
	assert.equal(new Set(pages.map((page) => page.title)).size, pages.length);
	assert.equal(new Set(pages.map((page) => page.description)).size, pages.length);
	for (const { path } of pages) assert.match(path, /^\/(compare|guides)\/[a-z-]+$/);
});

test("comparison slugs are explicit and use existing local screenshots", () => {
	assert.equal(findComparison("stream-deck")?.name, "Stream Deck");
	assert.equal(findComparison("macro-deck")?.name, "Macro Deck");
	assert.equal(findComparison("phonebox")?.name, "PhoneBox");
	assert.equal(findComparison("unknown"), undefined);
	assert.equal(findComparison(undefined), undefined);
	for (const comparison of COMPARISONS) picture(comparison.image);
});

test("the four-way table is complete and every rival has a comparison page", () => {
	assert.equal(new Set(VERSUS.map((row) => row.topic)).size, VERSUS.length);
	for (const row of VERSUS) for (const cell of [row.dashhub, row.deck, row.macro, row.phonebox]) assert.ok(cell.text, row.topic);
	assert.doesNotMatch(read(VERSUS), /[;—]/);
	for (const c of COMPARISONS) assert.equal(RIVALS.filter((r) => r.name.endsWith(c.name)).length, 1, c.name);
});

test("comparisons are complete, sourced and free of banned punctuation", () => {
	for (const c of COMPARISONS) {
		assert.ok(c.rows.length >= 6, `${c.slug} rows`);
		assert.ok(c.faq.length >= 4, `${c.slug} faq`);
		assert.ok(c.sources.length >= 3, `${c.slug} sources`);
		assert.equal(OTHERS[c.rival].path, c.path);
		for (const { image } of c.scenes) for (const file of [image.src, image.small]) picture(file);
		const text = read(c);
		assert.doesNotMatch(text, /[;—]/, `${c.slug} has a semicolon or em dash`);
		for (const s of c.sources) assert.match(s.href, /^https:\/\//);
	}
});

test("each comparison answers its own questions, and its description fits a search result", () => {
	const questions = COMPARISONS.flatMap((c) => c.faq.map(({ q }) => q));
	assert.equal(new Set(questions).size, questions.length);
	for (const lang of ["en", "fr", "es"]) {
		const texts = JSON.parse(readFileSync(new URL(`../app/locales/${lang}/discover.json`, import.meta.url), "utf8"));
		for (const { slug, description } of COMPARISONS) assert.ok(texts[description].length <= 160, `${lang} ${slug}: ${texts[description].length}`);
	}
});

test("every round of every rival has its texts, its answer and its pictures", () => {
	const sizes = (name: string, all: string[]) => all.forEach((size) => picture(`/compare/${name}${size}.webp`));
	const wipe = (name: string) => sizes(name, ["-900", "-1600", "-tall-720", "-tall-1080"]);
	const text = (id: string) => assert.ok(english[id], id);
	for (const rival of RIVAL_IDS)
		for (const round of OTHERS[rival].rounds) {
			for (const id of [`versus.pick_${round}`, `versus.round_${round}`, `versus.round_${round}_text`]) text(id);
			const answer = ANSWERS[round]?.[rival];
			if (answer) [`versus.ours_${round}`, answer.text].forEach(text);
			else assert.ok(["price", "connect", "screens"].includes(round), `${rival} has no answer for ${round}`);
			if (round === "price") assert.ok(PRICES[rival]?.length, `${rival} has no price`);
			if (round === "space" || round === "editor") [WIPES[round]!.them[rival]!.ours, WIPES[round]!.them[rival]!.theirs].forEach(wipe);
			if (round === "look")
				for (const page of LOOKS) {
					text(`versus.look_${page}`);
					for (const name of [`panel-${page}`, `panel-${page}-rich`, `rivals/${rival}-${page}`]) sizes(name, ["-900", "-1600"]);
				}
			if (round === "desktop") [DESKS[rival], `${DESKS[rival]}-off`].forEach(wipe);
		}
	for (const { id } of LINKS) [`versus.link_${id}`, `versus.link_${id}_ours`].forEach(text);
	for (const { slug } of SHOP) picture(`/compare/widget-${slug}.webp`);
});

test("search engines are asked to leave out every picture of another project", () => {
	const files = readdirSync(new URL("../public", import.meta.url), { recursive: true, encoding: "utf8" }).map((file) => `/${file.replaceAll("\\", "/")}`);
	const theirs = files.filter((file) => /(phonebox|macro-?deck|space-streamdeck)[^/]*\.\w+$/i.test(file));
	assert.ok(theirs.length > 10);
	assert.deepEqual(
		theirs.filter((file) => !RIVAL_PICTURES.some((path) => file.startsWith(path))),
		[]
	);
	assert.match(readFileSync(new URL("../server/seo/seo.ts", import.meta.url), "utf8"), /RIVAL_PICTURES\.map\(\(path\) => `Disallow: /);
	for (const them of Object.values(WIPES)) for (const { theirs: name } of Object.values(them.them)) assert.match(name, /^rivals\//);
});

test("every store capture has its light copy for phones", () => {
	const names = (dir: string, end: string) =>
		readdirSync(new URL(`../public/shots/${dir}`, import.meta.url))
			.filter((f) => f.endsWith(end))
			.map((f) => f.slice(0, -end.length));
	const small = new Set(names("small/", ".webp"));
	assert.deepEqual(
		names("", ".jpg").filter((name) => !small.has(name)),
		[],
		"ffmpeg -i x.jpg -vf scale=1080:-2 -quality 78 small/x.webp"
	);
});

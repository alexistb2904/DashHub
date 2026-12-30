import assert from "node:assert/strict";
import { randomFillSync } from "node:crypto";
import { readFileSync, statSync } from "node:fs";
import { test } from "node:test";
import sharp from "sharp";
import { useLocaleFrom } from "../app/i18n.ts";
import english from "../app/locales/en/store.json" with { type: "json" };

process.env.DATABASE_URL ??= "postgres://localhost/unused";
useLocaleFrom(() => ({ lang: "en", strings: english }));
const { COLUMN, SUMMARY, TITLE, cardPath, drawCard, fit, framed } = await import("../server/pictures/card.ts");
const { listingTitle } = await import("../app/seo.ts");

const picture = (width: number, height: number) =>
	sharp({ create: { width, height, channels: 4, background: "#2a7a" } })
		.png()
		.toBuffer();

test("a title and a summary of any length stay in their box", async () => {
	const texts = [
		"Hue",
		"The longest title a listing can have, which is 60 characters",
		"W".repeat(60),
		"x".repeat(200),
		"Умный дом 日本語 🎮",
		"<b>&amp;</span> \0\ud800",
		"word ".repeat(40),
	];
	for (const text of texts)
		for (const style of [TITLE, SUMMARY]) {
			const { info } = (await fit(text, style))!;
			assert.ok(info.width <= COLUMN && info.height <= style.height, `${text}: ${info.width} × ${info.height}`);
		}
	assert.equal(await fit("\u200b\u200b ", TITLE), null);
});

test("a picture of any shape stays in the frame, and an icon isn't blown up", async () => {
	for (const [width, height] of [
		[1920, 1080],
		[400, 3000],
		[3000, 100],
		[300, 300],
	]) {
		const { info } = await sharp((await framed(await picture(width, height)))![1].input).toBuffer({ resolveWithObject: true });
		assert.ok(info.width <= 580 && info.height <= 500 && Math.min(info.width, info.height) >= 240, `${width} × ${height}: ${info.width} × ${info.height}`);
	}
	assert.equal(await framed(await picture(64, 64)), null);
});

test("every card is a 1200 × 630 JPEG far under 1 MB, with no picture or with the heaviest one there can be", async () => {
	const noise = sharp(randomFillSync(Buffer.alloc(580 * 500 * 3)), { raw: { width: 580, height: 500, channels: 3 } });
	for (const file of [null, await noise.png().toBuffer()]) {
		const card = await drawCard({ title: "\u200b\u200b", summary: "One line.", button: "Get this extension", picture: file && (await framed(file)) });
		const { format, width, height } = await sharp(card).metadata();
		assert.deepEqual([format, width, height], ["jpeg", 1200, 630]);
		assert.ok(card.length < 400_000, `${card.length}`);
	}
	assert.ok(statSync(new URL("../public/og.png", import.meta.url)).size < 1_000_000);
});

test("the address of a card changes with what it shows", () => {
	const listing = { slug: "obs", title: "OBS", summary: "One line.", images: [] };
	assert.match(cardPath("extensions", listing), /^\/og\/en\/extensions\/obs\/[0-9a-f]{12}\.jpg$/);
	assert.equal(cardPath("extensions", listing), cardPath("extensions", { ...listing }));
	for (const change of [{ title: "OBS 2" }, { summary: "Another line." }, { images: ["/shots/obs.jpg"] }, { youtubeId: "x" }])
		assert.notEqual(cardPath("extensions", listing), cardPath("extensions", { ...listing, ...change }));
});

test("page titles fit in a search result", () => {
	assert.equal(listingTitle("store.title_extension", "OBS Studio"), "OBS Studio, a DashHub extension");
	assert.equal(listingTitle("store.title_extension", "x".repeat(45)), `${"x".repeat(45)} | DashHub`);
	assert.equal(listingTitle("store.title_extension", "x".repeat(60)), "x".repeat(60));
	const ids = {
		home: ["title"],
		download: ["download_dashhub_for_windows_macos_linux"],
		discover: ["use_an_old_phone_or_tablet_2", "google_nest_hub_dashboard_for_your"],
		"docs-faq": ["dashhub_faq_phones_tablets_nest_hub"],
		"docs-troubleshooting": ["seo_title"],
		"docs-android": ["control_your_pc_from_an_android"],
		"docs-webhooks": ["webhooks_send_values_to_dashhub_from"],
	};
	for (const lang of ["en", "fr", "es"])
		for (const [file, names] of Object.entries(ids)) {
			const texts = JSON.parse(readFileSync(new URL(`../app/locales/${lang}/${file}.json`, import.meta.url), "utf8"));
			for (const name of names) assert.ok(texts[`${file}.${name}`].length <= 60, `${lang} ${file}.${name}`);
		}
});

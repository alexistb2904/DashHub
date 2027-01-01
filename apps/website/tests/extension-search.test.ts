import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import builtin from "../server/extensions/builtin.json" with { type: "json" };
import { searchWords, tsquery } from "../server/extensions/search-terms.ts";

test("the same search typed another way gives the same words", () => {
	for (const q of ["Lumière  RÉSEAU", "lumiere reseau", " lumière, réseau! lumière "]) assert.deepEqual(searchWords(q), ["lumiere", "reseau"]);
	assert.deepEqual(searchWords("Streamer.bot"), ["streamer", "bot"]);
	assert.deepEqual(searchWords("l'extension Spotify pour DashHub"), ["spotify"]);
	assert.deepEqual(searchWords("extension"), ["extension"]);
	assert.deepEqual(searchWords("to-do"), ["todo"]);
	assert.deepEqual(searchWords("& | ! :* '"), []);
});

test("every word is asked for with its synonyms, and only the last one may be unfinished", () => {
	assert.equal(tsquery(["obs", "spot"]), "(obs) & (spot:*)");
	assert.equal(tsquery(["obs", "spot"], true), "(obs) | (spot:*)");
	assert.equal(tsquery(["imprimantes"]), "(imprimantes:* | printer | imprimante | impresora)");
	assert.match(tsquery(["cs2"]), /\| counter <-> strike/);
});

// These need an empty database, which they fill: SEARCH_TEST_DATABASE_URL=postgres://... pnpm test
const url = process.env.SEARCH_TEST_DATABASE_URL;
if (url) process.env.DATABASE_URL = url;

test("the search in PostgreSQL", { skip: !url && "SEARCH_TEST_DATABASE_URL is not set" }, async (t) => {
	const { db, extensions, migrateDb } = await import("../server/db/index.ts");
	const { listCards } = await import("../server/extensions/catalog.ts");
	const { eq } = await import("drizzle-orm");
	const find = async (q: string, more = {}) => (await listCards({ q, ...more })).items.map((e) => e.slug);

	before(async () => {
		await migrateDb();
		assert.equal(await db.$count(extensions), 0, "the test database is not empty");
		await db
			.insert(extensions)
			.values(
				builtin.map(({ slug, title, summary, description, category, tags, repoUrl }) => ({
					slug,
					title,
					summary,
					description,
					category,
					tags,
					repoUrl,
					builtin: true,
					status: "published" as const,
				}))
			);
	});
	after(async () => {
		await db.delete(extensions);
		await db.$client.end();
	});

	const first: Record<string, string> = {
		obs: "obs",
		discord: "discord",
		spotify: "spotify",
		spoti: "spotify",
		notificat: "notifications",
		streamerbot: "streamerbot",
		"streamer.bot": "streamerbot",
		pihole: "adblock",
		homeassistant: "homeassistant",
		"home assistant": "homeassistant",
		"wake on lan": "network",
		cs2: "gamestate",
		"3d printer": "printers",
		"imprimante 3D": "printers",
		météo: "weather",
		meteo: "weather",
		clima: "weather",
		calendrier: "calendar",
		"presse-papiers": "clipboard",
		"fond d'écran": "wallpaperengine",
		télécommande: "remotes",
		"batterie manette": "battery",
		rappel: "reminders",
		"mute microphone teams": "meetings",
		"gpu temperature": "hwinfo",
		discrod: "discord",
		spotfy: "spotify",
		"home asistant": "homeassistant",
		"tâches todoist": "todoist",
	};
	for (const [q, slug] of Object.entries(first)) await t.test(`${q}: ${slug} comes first`, async () => assert.equal((await find(q))[0], slug));

	const among: Record<string, string[]> = {
		lumières: ["hue", "lights", "elgato", "wled"],
		musique: ["spotify", "deezer", "applemusic", "youtubemusic"],
		"pull requests": ["github", "forgejo"],
		"home lab": ["docker", "proxmox", "grafana"],
		"obs scene switcher": ["obs", "streamlabs"],
		"to-do": ["todoist", "notes", "homeassistant"],
	};
	for (const [q, slugs] of Object.entries(among))
		await t.test(`${q}: ${slugs.join(", ")} are in the first ten`, async () => {
			const top = (await find(q)).slice(0, 10);
			assert.deepEqual(
				slugs.filter((slug) => !top.includes(slug)),
				[],
				top.join(", ")
			);
		});

	await t.test("filters, pages and typos", async () => {
		assert.ok((await find("lights", { category: "smart-home" })).every((slug) => builtin.find((e) => e.slug === slug)!.category === "smart-home"));
		assert.deepEqual(await find("spotify", { source: "community" }), []);
		const all = await find("music", { size: 100 });
		assert.deepEqual([...(await find("music", { size: 5 })), ...(await find("music", { size: 5, page: 2 }))], all.slice(0, 10));
		assert.equal((await listCards({ q: "discrod" })).corrected, "discord");
		assert.equal((await listCards({ q: "home asistant", source: "community" })).corrected, null);
		assert.equal((await listCards({ q: "discrod", typos: false })).total, 0);
		assert.equal((await listCards({ q: "%" })).total, 0);
		assert.equal((await listCards({ q: "xqzwvk" })).total, 0);
	});

	await t.test("an edited listing is found by its new words at once", async () => {
		await db.update(extensions).set({ title: "Zorglub" }).where(eq(extensions.slug, "obs"));
		assert.deepEqual(await find("zorglub"), ["obs"]);
	});
});

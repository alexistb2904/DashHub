import assert from "node:assert/strict";
import { test } from "node:test";
import { useLocaleFrom } from "../app/i18n.ts";
import english from "../app/locales/en/store.json" with { type: "json" };
import { readLook } from "../../ui/src/core/theme.ts";
import {
	type Draft,
	MAX_BYTES,
	MAX_CHANGES,
	MAX_DESCRIPTION,
	acceptCode,
	firstCode,
	kindOfCode,
	nextRevision,
	parseShareRevisions,
	placeCode,
	previewOf,
	ratingText,
	readChanges,
	readDescription,
	readShare,
	readStars,
	readTheme,
	readWidget,
	widgetFlags,
} from "../server/shares/shares.ts";

useLocaleFrom(() => ({ lang: "en", strings: english }));

test("reads a rating of 1 to 5 whole stars only", () => {
	assert.equal(readStars("1"), 1);
	assert.equal(readStars("5"), 5);
	for (const bad of ["0", "6", "4.5", " 3", "", "03", null, 3]) assert.equal(readStars(bad), null);
});

test("tells a theme from a widget by its code", () => {
	assert.equal(kindOfCode('{ "dashhub_widget": 1, "widget": {} }'), "widget");
	assert.equal(kindOfCode('{ "dashhub_theme": 1 }'), "theme");
	for (const other of ["", "{", "null", "[]", '{ "name": "x" }']) assert.equal(kindOfCode(other), null);
});

test("words the average rating", () => {
	assert.equal(ratingText(null, 0), "No ratings yet");
	assert.equal(ratingText(4, 1), "4.0 out of 5, 1 rating");
	assert.equal(ratingText(4.25, 12), "4.3 out of 5, 12 ratings");
});

test("cleans a theme and keeps only known fields", () => {
	const t = readTheme({
		dashhub_theme: 1,
		id: "Bad Id!",
		name: "  Ember  ",
		accent: "#F0A",
		dark: { ground: "#000", tile: "#111111", text: "#eee" },
		radius: 99,
		blur: -3,
		opacity: -1,
		nav: "slim",
		keys: "huge",
		fontFile: "0123456789abcdef01234567.woff2",
		fontName: "Mine",
		extra: "x",
	});
	assert.deepEqual(t, {
		dashhub_theme: 1,
		id: "ember",
		name: "Ember",
		accent: "#ff00aa",
		dark: { ground: "#000000", tile: "#111111", text: "#eeeeee" },
		radius: 28,
		opacity: 0,
		nav: "slim",
	});
});

test("drops a font or color that tries to escape CSS", () => {
	const t = readTheme({ dashhub_theme: 1, name: "X", accent: "#123456", font: 'Arial"; } body { background: url(//evil) } "' });
	assert.equal(typeof t, "object");
	assert.equal((t as { font?: string }).font, undefined);
	assert.equal(typeof readTheme({ dashhub_theme: 1, name: "X", accent: "red;}" }), "string");
	assert.equal(typeof readTheme({ dashhub_theme: 1, name: "X", accent: "#123456", dark: { ground: "#000", tile: "#000", text: "url(x)" } }), "string");
	assert.equal((readTheme({ dashhub_theme: 1, name: "X", accent: "#123456", font: "Fira Sans" }) as { font?: string }).font, "Fira Sans");
});

test("rejects what is not a theme", () => {
	assert.equal(typeof readTheme([]), "string");
	assert.equal(typeof readTheme({ name: "X", accent: "#000" }), "string");
	assert.equal(typeof readTheme({ dashhub_theme: 2, name: "X", accent: "#000" }), "string");
	assert.equal(typeof readTheme({ dashhub_theme: 1, accent: "#000" }), "string");
});

test("a widget is 256 KB at most", () => {
	const big = JSON.stringify({ dashhub_widget: 1, widget: { type: "html", html: "x".repeat(MAX_BYTES) } });
	assert.match(readShare("widget", big) as string, /256 KB/);
	assert.equal(typeof readWidget({ dashhub_widget: 1, widget: { type: "button" } }, MAX_BYTES + 1), "string");
	assert.equal(typeof readShare("widget", "{nope"), "string");
});

test("checks the widget type and version", () => {
	assert.equal(typeof readWidget({ dashhub_widget: 1, widget: {} }, 10), "string");
	assert.equal(typeof readWidget({ dashhub_widget: 1, widget: { type: "x".repeat(61) } }, 10), "string");
	assert.equal(typeof readWidget({ dashhub_widget: 2, widget: { type: "button" } }, 10), "string");
	assert.equal(typeof readWidget({ dashhub_widget: 1, widget: { type: "button" }, needs: [3] }, 10), "string");
	const w = readWidget({ dashhub_widget: 1, widget: { type: "button" }, needs: ["obs", "obs"] }, 10);
	assert.deepEqual(w, { dashhub_widget: 1, name: "button", widget: { type: "button" }, needs: ["obs"] });
});

test("lists what a widget runs, nested children, looks and branches included", () => {
	const flags = widgetFlags({
		type: "stack",
		children: [
			{ type: "button", actions: [{ do: "media.play" }, { do: "flow.if", then: [{ do: "windows.command" }], else: [{ do: "obs.scene" }] }] },
			{ type: "html", holdActions: [{ do: "flow.choose", branches: [{ then: [{ do: "keyboard.hotkey" }] }] }] },
		],
		looks: [{ when: { path: "media.playing" }, set: { bg: "#0f0" }, actions: [{ do: "homeassistant.toggle" }] }],
		label: "do",
		do: "not.an.action",
	});
	assert.equal(flags.html, true);
	assert.deepEqual(flags.runs, ["flow.choose", "flow.if", "homeassistant.toggle", "keyboard.hotkey", "media.play", "obs.scene", "windows.command"]);
	assert.deepEqual(flags.risky, ["homeassistant.toggle", "keyboard.hotkey", "windows.command"]);
});

const sly = [
	"@im@im@im@import a;port b;port c;port url(data:text/css;base64,QUJD);",
	"@im\\port url(data:text/css;base64,QUJD);",
	".a{background:url(https:sly-552718.invalid/k)}",
	'.a{background:url("/\t/sly-552718.invalid/k")}',
	".a{background:url(ht//tps:sly-552718.invalid/k)}",
];

test("a theme's CSS names no other site, however the address is split", () => {
	for (const css of sly) {
		const out = (readTheme({ dashhub_theme: 1, name: "Sly", accent: "#123456", css }) as { css?: string }).css ?? "";
		assert.ok(!/\/\/|https?:|ftp:|[a-z]:\/|@import|\\|\t/i.test(out), `${JSON.stringify(css)} leaves ${JSON.stringify(out)}`);
	}
	const kept = ".tile{background:url(data:image/png;base64,AAAA)}";
	assert.equal((readTheme({ dashhub_theme: 1, name: "Plain", accent: "#123456", css: kept }) as { css?: string }).css, kept);
});

test("reads a theme as the app does", () => {
	const base = { dashhub_theme: 1, name: "X", accent: "#123456" };
	const themes: unknown[] = [
		null,
		3,
		[],
		{},
		{ name: "X", accent: "#000" },
		{ ...base, dashhub_theme: 2 },
		{ ...base, name: " " },
		{ ...base, accent: "red" },
		{ ...base, dark: null },
		{ ...base, dark: { ground: "#000" } },
		{ ...base, dark: { ground: "#000", tile: "#111", text: "#fff", desk: "#222" }, light: { ground: "#FFF", tile: "#eee", text: "#111" } },
		{ ...base, id: "sea-1", name: ` ${"é".repeat(60)} `, author: ` ${"a".repeat(60)} `, editor: "#abc" },
		{ ...base, vivid: true, exact: true, clear: true, keys: "badge", nav: "slim", bar: "swipe", side: "top", dots: false, dotsAt: "left", swipe: "y" },
		{ ...base, vivid: 1, keys: "huge", nav: "full", bar: "never", side: ["top"], dots: "yes", dotsAt: "middle", swipe: ["x"] },
		{ ...base, radius: 99, blur: 3.4, opacity: 0.456 },
		{ ...base, radius: -1, blur: 99, opacity: 1 },
		...["Fira Sans", "sans", "serif", "constructor", 'Arial"; }', " ", "f".repeat(41)].map((font) => ({ ...base, font })),
		{ ...base, fontFile: "0123456789abcdef01234567.woff2", fontName: "Mine" },
		...[...sly, 'a{b:url(ht//tps://x.y)}@im@import;port "//z";\\', "x".repeat(70_000)].map((css) => ({ ...base, css })),
	];
	for (const theme of themes) {
		const app = readLook(theme);
		const site = readTheme(theme);
		const said = JSON.stringify(theme)?.slice(0, 200);
		assert.equal(typeof site, typeof app, said);
		if (typeof app === "string") continue;
		// A shared theme cannot bring its font file.
		const { fontFile: _file, fontName: _name, ...look } = app;
		assert.deepEqual(site, look, said);
	}
});

test("flags what the app holds for a check: chat actions, controls and home widgets", () => {
	const flags = widgetFlags({
		type: "stack",
		children: [
			{ type: "slider", control: "homeassistant.level" },
			{ type: "button", holdSlider: { control: "sound.volume" }, actions: [{ do: "twitch.chat" }, { do: "youtube.chat" }] },
			{ type: "googlehome.device" },
		],
	});
	assert.deepEqual(flags.runs, ["googlehome.device", "homeassistant.level", "sound.volume", "twitch.chat", "youtube.chat"]);
	assert.deepEqual(flags.risky, ["googlehome.device", "homeassistant.level", "twitch.chat", "youtube.chat"]);
});

test("a plain widget runs nothing and is not HTML", () => {
	assert.deepEqual(widgetFlags({ type: "clock" }), { html: false, runs: [], risky: [], addresses: [] });
	const read = readShare("widget", JSON.stringify({ dashhub_widget: 1, name: "Mute", widget: { type: "button", actions: [{ do: "api.run" }, { do: "network.wake" }] } }));
	assert.deepEqual((read as { flags: { risky: string[] } }).flags.risky, ["api.run", "network.wake"]);
});

test("lists the addresses a widget connects to, without changing them", () => {
	const flags = widgetFlags({
		type: "stack",
		children: [
			{ type: "html", html: '<img src="https://cdn-884213.invalid/a.png"><script>fetch("//api-884213.invalid/v1")</script>' },
			{ type: "web", url: "https://page-884213.invalid/{entity}" },
			{ type: "html", html: "<b>local 884213</b>" },
		],
	});
	assert.deepEqual(flags.addresses, ["https://cdn-884213.invalid/a.png", "//api-884213.invalid/v1", "https://page-884213.invalid/{entity}"]);
	assert.equal(flags.html, true);
	const odd = widgetFlags({ type: "html", html: '<img src="https://api.spotify.com@evil-884213.invalid/x"><img src="https://pаypal-884213.invalid/">' });
	assert.deepEqual(odd.addresses, ["https://evil-884213.invalid/x", "https://xn--pypal-884213-x9j.invalid/"]);
});

test("previews stay small", () => {
	const p = previewOf("widget", { dashhub_widget: 1, name: "x", widget: { type: "button", w: 2, h: 1, bg: "#123", label: "Hi", html: "<b>big</b>", corners: 8 } });
	assert.deepEqual(p, { type: "button", w: 2, h: 1, icon: undefined, label: "Hi", bg: "#123", corners: 8, opacity: undefined });
});

test("a description is optional, trimmed and 10,000 characters at most", () => {
	assert.deepEqual(readDescription(undefined), { value: null });
	assert.deepEqual(readDescription("  \n "), { value: null });
	assert.deepEqual(readDescription("  ## Setup\n1. Add it  "), { value: "## Setup\n1. Add it" });
	assert.deepEqual(readDescription("a".repeat(MAX_DESCRIPTION)), { value: "a".repeat(MAX_DESCRIPTION) });
	assert.ok("error" in readDescription("a".repeat(MAX_DESCRIPTION + 1)));
});

test("nextRevision bumps only when the code changes, whatever the key order", () => {
	assert.equal(nextRevision({ a: 1, b: { c: [1, 2], d: 2 } }, { b: { d: 2, c: [1, 2] }, a: 1 }, 3), 3);
	assert.equal(nextRevision({ a: 1 }, { a: 2 }, 3), 4);
	assert.equal(nextRevision({ a: [1, 2] }, { a: [2, 1] }, 1), 2);
});

test("readChanges trims, empties to null and caps the length", () => {
	assert.deepEqual(readChanges(undefined), { value: null });
	assert.deepEqual(readChanges("  fixed it \n"), { value: "fixed it" });
	assert.ok("error" in readChanges("a".repeat(MAX_CHANGES + 1)));
});

test("parseShareRevisions keeps good pairs and ignores bad ones", () => {
	const m = parseShareRevisions("mic-mute@2,Bad Slug@1,ok-theme@0,x@-1,y@1.5,noat,z@,dark-2@12");
	assert.deepEqual(
		[...m],
		[
			["mic-mute", 2],
			["dark-2", 12],
		]
	);
	assert.equal(parseShareRevisions(null).size, 0);
	const many = Array.from({ length: 150 }, (_, i) => `s${i}@1`).join(",");
	assert.equal(parseShareRevisions(many).size, 100);
});

test("the HTML code of a widget waits for a moderator and never replaces the accepted one by itself", () => {
	const code = (html: string | null): Draft => {
		const widget = html === null ? { type: "button" } : { type: "stack", children: [{ type: "html", html }] };
		const read = readShare("widget", JSON.stringify({ dashhub_widget: 1, name: "Test", widget }));
		if (typeof read === "string") throw new Error(read);
		return { ...read, preview: previewOf("widget", read.data), changes: null };
	};
	type Row = Parameters<typeof placeCode>[0];
	const save = (old: Row | null, next: Draft, staff = false): Row =>
		({ ...(old ?? { revision: 1, reviewNote: null, draft: null }), ...(old ? placeCode(old, next, staff) : firstCode(next, staff)) }) as Row;

	assert.equal(save(null, code(null)).approved, true);
	assert.equal(save(null, code("a"), true).approved, true);
	const sent = save(null, code("a"));
	assert.deepEqual([sent.approved, sent.review], [false, "waiting"]);

	const refused: Row = { ...sent, review: "refused", reviewNote: "Why" };
	assert.deepEqual([save(refused, code("a")).review, save(refused, code("a")).reviewNote], ["refused", "Why"]);
	assert.deepEqual([save(refused, code("b")).approved, save(refused, code("b")).review], [false, "waiting"]);
	assert.equal(save(refused, code(null)).approved, true);

	const live: Row = { ...sent, ...acceptCode(sent) } as Row;
	assert.deepEqual([live.approved, live.review, live.revision], [true, null, 1]);
	const changed = save(live, code("b"));
	assert.deepEqual([changed.approved, changed.review, changed.revision], [true, "waiting", 1]);
	assert.deepEqual(changed.data, code("a").data);
	assert.equal(save({ ...changed, review: "refused" }, code("b")).review, "refused");
	assert.equal(save(changed, code("a")).draft, null);
	assert.equal(save(changed, { ...code("b"), changes: "Clearer" }).draft?.changes, "Clearer");
	let deep: unknown = { type: "html", html: "x" };
	for (let i = 0; i < 40; i++) deep = { type: "stack", children: [deep] };
	assert.equal(widgetFlags(deep).html, true);

	const accepted = { ...changed, ...acceptCode(changed) } as Row;
	assert.deepEqual([accepted.data, accepted.revision, accepted.draft], [code("b").data, 2, null]);
	assert.equal(save(accepted, code("c"), true).revision, 3);
});

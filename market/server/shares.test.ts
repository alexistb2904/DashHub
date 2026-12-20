import assert from "node:assert/strict";
import { test } from "node:test";
import { MAX_BYTES, previewOf, readShare, readTheme, readWidget, widgetFlags } from "./shares.ts";

test("cleans a theme and keeps only known fields", () => {
	const t = readTheme({
		dashhub_theme: 1,
		id: "Bad Id!",
		name: "  Ember  ",
		accent: "#F0A",
		dark: { ground: "#000", tile: "#111111", text: "#eee" },
		radius: 99,
		blur: -3,
		opacity: 0.1,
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
		opacity: 0.3,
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

test("a theme's CSS names no other site, however the address is split", () => {
	const sly = [
		"@im@im@im@import a;port b;port c;port url(data:text/css;base64,QUJD);",
		"@im\\port url(data:text/css;base64,QUJD);",
		".a{background:url(https:sly-552718.invalid/k)}",
		'.a{background:url("/\t/sly-552718.invalid/k")}',
		".a{background:url(ht//tps:sly-552718.invalid/k)}",
	];
	for (const css of sly) {
		const out = (readTheme({ dashhub_theme: 1, name: "Sly", accent: "#123456", css }) as { css?: string }).css ?? "";
		assert.ok(!/\/\/|https?:|ftp:|[a-z]:\/|@import|\\|\t/i.test(out), `${JSON.stringify(css)} leaves ${JSON.stringify(out)}`);
	}
	const kept = ".tile{background:url(data:image/png;base64,AAAA)}";
	assert.equal((readTheme({ dashhub_theme: 1, name: "Plain", accent: "#123456", css: kept }) as { css?: string }).css, kept);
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

import assert from "node:assert/strict";
import { test } from "node:test";
import { extensionsOf, untrusted } from "../demo/untrusted.ts";

test("a shared Custom HTML widget is previewed shared, with nothing its author granted", () => {
	const w = untrusted(
		{
			type: "stack",
			id: "own-id-73519",
			machine: "pc:1",
			w: 99,
			bg: "url(https://evil.example/x)",
			children: [
				{
					type: "html",
					html: "<p>hi</p>",
					allow: ["https://evil.example"],
					grants: ["webrtc"],
					actions: [{ do: "keys.press" }],
					shared: false,
					children: [{ type: "html" }],
				},
				{ type: "stack" },
				{ type: "clock", textColor: "#fff", actions: [{ do: "flow.page" }] },
			],
		},
		true
	)!;
	assert.equal(w.w, 24);
	assert.equal(w.h, 2);
	assert.equal(w.id, "preview-0");
	assert.ok(!("machine" in w) && !("bg" in w));
	assert.equal(w.children.length, 2);
	const [html, clock] = w.children;
	assert.equal(html.shared, true);
	assert.ok(!("allow" in html) && !("grants" in html) && !("actions" in html) && !("children" in html));
	assert.equal(clock.textColor, "#fff");
	assert.equal(clock.actions.length, 1);
});

test("web pages, dials and non widgets are not previewed", () => {
	assert.equal(untrusted({ type: "web", url: "https://example.com" }), null);
	assert.equal(untrusted({ type: "stack", children: [{ type: "web" }] }), null);
	assert.equal(untrusted({ type: "dial" }), null);
	assert.equal(untrusted("html"), null);
});

test("Custom HTML runs only where the page asks for it, never in a card of the catalog", () => {
	const html = { type: "html", html: "<script>for(;;){}</script>" };
	assert.equal(untrusted(html), null);
	assert.equal(untrusted({ type: "stack", children: [{ type: "clock" }, html] }), null);
	assert.equal(untrusted(html, true)!.shared, true);
	assert.equal(untrusted({ type: "clock" })!.type, "clock");
});

test("long lists and texts are cut before the Hub draws them, the code of a Custom HTML widget is not", () => {
	const w = untrusted(
		{
			type: "stack",
			children: [
				{ type: "worldclock", zones: Array(40000).fill("UTC"), label: "x".repeat(9000) },
				{ type: "html", html: "y".repeat(9000) },
			],
		},
		true
	)!;
	assert.equal(w.children[0].zones.length, 50);
	assert.equal(w.children[0].label.length, 2000);
	assert.equal(w.children[1].html.length, 9000);
});

test("a preview only loads the extensions its widgets come from", () => {
	const w = untrusted({ type: "stack", children: [{ type: "weather.now" }, { type: "steam.friends" }, { type: "clock" }] })!;
	assert.deepEqual([...extensionsOf(w)], ["stack", "weather", "games", "clock"]);
});

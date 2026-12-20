import assert from "node:assert/strict";
import { test } from "node:test";
import { untrusted } from "../demo/untrusted.ts";

test("a shared Custom HTML widget is previewed shared, with nothing its author granted", () => {
	const w = untrusted({
		type: "stack", id: "own-id-73519", machine: "pc:1", w: 99, bg: "url(https://evil.example/x)",
		children: [
			{ type: "html", html: "<p>hi</p>", allow: ["https://evil.example"], grants: ["webrtc"], actions: [{ do: "keys.press" }], shared: false, children: [{ type: "html" }] },
			{ type: "stack" },
			{ type: "clock", textColor: "#fff", actions: [{ do: "flow.page" }] },
		],
	})!;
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

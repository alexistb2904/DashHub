import assert from "node:assert/strict";
import { overlap } from "../../src/core/layout/box.ts";
import { copied, isPhone, laid, layoutKey, layoutOf, phoneLayout, viewOf } from "../../src/core/layout/screens.ts";

const page = {
	id: "p",
	cols: 8,
	rows: 5,
	widgets: [
		{ id: "a", type: "clock", x: 0, y: 0, w: 6, h: 4 },
		{ id: "b", type: "player", x: 6, y: 0, w: 10, h: 4 },
		{ id: "c", type: "button", x: 0, y: 4, w: 2, h: 2 },
	],
};
const apart = (widgets) =>
	widgets.forEach((a, i) =>
		widgets.slice(i + 1).forEach((b) => assert.ok(a.x >= b.x + b.w || b.x >= a.x + a.w || a.y >= b.y + b.h || b.y >= a.y + a.h, `${a.id} overlaps ${b.id}`))
	);

const box = { x: 2, y: 2, w: 2, h: 2 };
assert.ok(!overlap(box, { x: 4, y: 2, w: 2, h: 2 }) && !overlap(box, { x: 2, y: 0, w: 2, h: 2 }), "side by side is not over each other");
assert.ok(overlap(box, { x: 3, y: 3, w: 4, h: 4 }) && overlap(box, { x: 0, y: 0, w: 8, h: 8 }));

const portrait = { cols: 5, rows: 8, at: { a: [0, 0, 10, 4], b: [0, 4, 10, 4] } };
const shown = laid(page, portrait);
assert.deepEqual([shown.cols, shown.rows], [5, 8]);
assert.deepEqual(shown.widgets[2], { id: "c", type: "button", x: 0, y: 8, w: 2, h: 2 }, "a new widget takes a free place and keeps its content");
apart(shown.widgets);
assert.equal(page.widgets[0].w, 6, "the page itself is not touched");
assert.deepEqual(laid(page, layoutOf(shown, false)).widgets, shown.widgets, "a saved layout gives the same page back");

const full = laid(page, { cols: 2, rows: 2, at: { a: [0, 0, 4, 4] } });
assert.deepEqual(
	full.left.map((w) => w.id),
	["b", "c"],
	"what has no room is left out, and said so"
);

const phone = laid(page, phoneLayout(page));
assert.equal(phone.left.length, 0);
assert.ok(phone.widgets.every((w) => w.x + w.w <= 8));
apart(phone.widgets);
const grown = laid({ ...page, widgets: [...page.widgets, { id: "d", type: "clock", x: 0, y: 6, w: 16, h: 4 }] }, layoutOf(phone, true));
assert.equal(grown.left.length, 0, "a phone's page gets the rows it needs");
apart(grown.widgets);
assert.equal(viewOf(phone), undefined, "a phone shows the whole page");
assert.equal(viewOf(laid(page, { ...layoutOf(phone, true), view: undefined })), undefined);
const long = { ...page, rows: 10, view: 5, widgets: [...page.widgets, { id: "d", type: "clock", x: 0, y: 10, w: 16, h: 10 }] };
const longPhone = laid(long, phoneLayout(long));
assert.ok(viewOf(longPhone) < longPhone.rows, "a page that scrolls does so on a phone too");
assert.equal(laid(page, layoutOf({ ...shown, rows: 12, view: 6 }, false)).view, 6);
assert.equal(viewOf(laid(page, { cols: 4, rows: 20, scroll: true, at: { a: [0, 0, 8, 30] } })), 8, "an older phone layout still scrolls");

const layouts = { "b:1@p": portrait, "800x1280": portrait, "360x800": { ...portrait, scroll: true } };
assert.equal(layoutKey(layouts, "b:1@p", 800, 1280), "b:1@p", "a screen's own layout comes first");
assert.equal(layoutKey(layouts, "b:2@p", 800, 1280), "800x1280");
assert.equal(layoutKey(layouts, "b:2@p", 360, 800), "360x800");
assert.equal(layoutKey(layouts, "b:1@p", 400, 900), undefined, "a tablet's layout is not used on a phone");
assert.equal(layoutKey(undefined, "b:1@p", 800, 1280), undefined);
const phoneOnly = { p: true, l: false };
const old = { "b:1@p": { ...portrait, scroll: true }, "b:1@l": portrait, "b:2@l": layouts["360x800"], "800x1280": portrait };
const given = copied(old, "b:1", "a:9", phoneOnly);
assert.deepEqual(Object.keys(given).sort(), ["800x1280", "a:9@l", "a:9@p", "b:1@l", "b:1@p", "b:2@l"], "both ways up, and the first screen keeps its own");
assert.notEqual(given["a:9@p"].at, old["b:1@p"].at, "the two then change apart");
assert.equal(copied(old, "b:2", "a:9", phoneOnly), old, "what cannot be shown there is not copied");
assert.equal(copied(old, "b:7", "a:9", phoneOnly), old);
assert.ok(isPhone(360, 800) && !isPhone(800, 360) && !isPhone(600, 960));

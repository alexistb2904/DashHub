import assert from "node:assert/strict";
import { alphabetical, bySection, groupByCategory } from "../../src/editor/library/groups.ts";

const ext = (id, category = id) => ({ id, category });
const shape = (list) => groupByCategory(list).map((g) => [g.id, g.head.id, g.members.map((p) => p.id)]);

assert.deepEqual(
	shape([ext("calendar"), ext("games"), ext("gameservers", "games"), ext("gamestate", "games"), ext("steam"), ext("epic")]),
	[
		["calendar", "calendar", ["calendar"]],
		["games", "games", ["games", "gameservers", "gamestate"]],
		["steam", "steam", ["steam"]],
		["epic", "epic", ["epic"]],
	],
	"a category is one entry, each launcher keeps its own"
);
assert.deepEqual(shape([ext("gameservers", "games"), ext("games")]), [["games", "games", ["games", "gameservers"]]], "the namesake leads, wherever it was");
assert.deepEqual(
	shape([ext("battery", "windows"), ext("clipboard", "windows")]),
	[
		["battery", "battery", ["battery"]],
		["clipboard", "clipboard", ["clipboard"]],
	],
	"without its namesake a category is not merged"
);
assert.deepEqual(shape([{ id: "old" }]), [["old", "old", ["old"]]], "an entry without a category stands alone");
assert.deepEqual(shape([]), []);

const named = (list) => list.map((x) => x.name);
const parts = [{ section: "WLED" }, { section: "Hue", sectionOff: true }, { section: "OpenRGB" }, {}, { section: "WLED" }];
assert.deepEqual(named(bySection(parts)), ["", "OpenRGB", "WLED", "Hue"], "what concerns all of it leads, turned-off subcategories close");
assert.deepEqual(named(bySection(parts, undefined, true)), ["WLED", "Hue", "OpenRGB", ""], "a search keeps its own order");
assert.equal(bySection(parts)[2].items.length, 2);
const list = [{ name: "Spotify" }, { name: "Discord", off: true }, { name: "Flow" }, { name: "Agents" }];
assert.deepEqual(named(alphabetical(list, "en", (x) => x.name === "Flow")), ["Flow", "Agents", "Spotify", "Discord"]);
assert.deepEqual(
	named(alphabetical(list, "en", (x) => ["Discord", "Spotify"].includes(x.name))),
	["Spotify", "Discord", "Agents", "Flow"],
	"one that leads stays ahead of the others when it is off"
);

console.log("groups ok");

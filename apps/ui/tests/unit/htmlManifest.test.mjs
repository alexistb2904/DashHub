import assert from "node:assert/strict";
import { keptAnswers, neededBy, newlyShared, readManifest, settingValues, sharedPaths, systemsOf, wrongSystem } from "../../src/widgets/htmlManifest.ts";

const block = (data, type = "application/json") =>
	`<b>hi</b><script type="${type}" id="dashhub">${typeof data === "string" ? data : JSON.stringify(data)}</script><script>dashhub.on(s => s["media.title"])</script>`;

const code = block({
	actions: [{ do: "media.toggle", note: "Play or pause", off: false, review: false }, { do: "media.next" }, { do: "nodot" }, "junk", { do: 5 }],
	settings: [
		{ key: "warn", label: "Warn above", type: "number", default: 140, min: 0, max: 100, step: 1 },
		{ key: "style", label: "Style", type: "select", options: ["dark", ["light", "Light"]], default: "dim" },
		{ key: "track", label: "Track", type: "path", default: "media.artist" },
		{ key: "accent", type: "color" },
		{ key: "on", label: "On", type: "bool", default: "yes" },
		{ key: "warn", label: "Twice", type: "text" },
		{ key: "1bad", label: "Bad key", type: "text" },
		{ key: "odd", label: "Odd type", type: "slider" },
		{ key: "empty", label: "No options", type: "select", options: [] },
	],
});
const m = readManifest(code);
assert.deepEqual(m.actions, [{ do: "media.toggle", note: "Play or pause" }, { do: "media.next" }], "only real actions, without the flags the review sets");
assert.deepEqual(
	m.settings.map((s) => s.key),
	["warn", "style", "track", "accent", "on"],
	"bad keys, unknown types, empty selects and repeats are dropped"
);
assert.equal(m.settings[0].default, 100, "a default is clamped");
assert.deepEqual(m.settings[1].options, [
	["dark", "dark"],
	["light", "Light"],
]);
assert.equal(m.settings[1].default, "dark", "a default outside the options falls back to the first");
assert.equal(m.settings[3].label, "accent", "a missing label shows the key");
assert.equal(m.settings[4].default, false);

assert.deepEqual(settingValues(m.settings, { warn: -5, style: "light", track: "bad path!", accent: "#ff3366", on: true, extra: 1 }), {
	warn: 0,
	style: "light",
	track: "media.artist",
	accent: "#ff3366",
	on: true,
});
assert.deepEqual(settingValues(m.settings, "junk").warn, 100);

const empty = { actions: [], settings: [], permissions: [], requires: [], os: [], summary: "", tags: [] };
assert.deepEqual(readManifest(block("{not json")), empty, "invalid JSON is ignored");
assert.deepEqual(readManifest(block({ actions: [{ do: "media.next" }] }, "text/javascript")).actions, [], "only a JSON block is read");
assert.deepEqual(readManifest(block({ actions: Array.from({ length: 50 }, () => ({ do: "media.next" })) })).actions.length, 32);
assert.deepEqual(readManifest(block([1, 2])), empty);

assert.deepEqual(m.permissions, [], "a code that asks for nothing gets nothing");
assert.deepEqual(readManifest(block({ permissions: ["camera", "webrtc", 7, "webrtc", ["webrtc"], "WebRTC"] })).permissions, ["webrtc"], "only a known permission is kept, once");
for (const junk of ["webrtc", { webrtc: true }, [["webrtc"]], [" webrtc"], null])
	assert.deepEqual(readManifest(block({ permissions: junk })).permissions, [], `permissions ${JSON.stringify(junk)} ask for nothing`);

const w = { html: code, paths: ["system.cpu", "media.title"], settings: { track: "media.album" }, denied: ["media.title", "media.album"] };
const seen = sharedPaths(w);
assert.deepEqual(seen.listed, ["system.cpu", "media.title"]);
assert.deepEqual(seen.found, ["media.album"], "the code's names and the variables its settings point at are found, never the names inside the block");
assert.deepEqual(seen.shared, ["system.cpu"], "a denied variable is not shared, even when listed or found");
assert.deepEqual(seen.denied, ["media.title", "media.album"]);
assert.deepEqual(sharedPaths({ html: code }).shared, ["media.title", "media.artist"], "the default of a variable setting is shared");

const later = { ...w, html: `${code}<script>dashhub.state["notifications.list"] + dashhub.state["media.title"]</script>` };
assert.deepEqual(newlyShared(w, later), ["notifications.list"], "only what a new version adds to the shared variables, never one the owner already holds back");

const asking = block({ permissions: ["webrtc"] });
assert.deepEqual(
	keptAnswers({ grants: ["webrtc", "camera", 5], refused: "webrtc" }, asking),
	{ grants: ["webrtc"] },
	"an update keeps the owner's answer while the code still asks"
);
assert.deepEqual(keptAnswers({ refused: ["webrtc"] }, asking), { refused: ["webrtc"] });
assert.deepEqual(keptAnswers({ grants: ["webrtc"], refused: ["webrtc"] }, code), {}, "and drops it once the code stops asking");

const needy = { html: block({ requires: ["obs", "Bad id", 7, "obs"], os: ["windows", "beos"], summary: " Bins ", tags: ["home", 5] }), needs: ["my_ext", "obs"] };
const { requires, os, summary, tags } = readManifest(needy.html);
assert.deepEqual({ requires, os, summary, tags }, { requires: ["obs"], os: ["windows"], summary: "Bins", tags: ["home"] }, "malformed entries are dropped one by one");
assert.deepEqual(neededBy(needy), ["obs", "my_ext"], "the code and the settings add up");
assert.equal(wrongSystem(needy, "linux"), "linux");
assert.equal(wrongSystem(needy, "win32"), undefined);
assert.equal(wrongSystem(needy, undefined), undefined, "an unknown system rules nothing out");
assert.deepEqual(systemsOf({ ...needy, os: ["linux"] }), ["linux"], "the settings win over the code");
assert.deepEqual(systemsOf({ html: "" }), ["windows", "macos", "linux"]);

console.log("html manifest ok");

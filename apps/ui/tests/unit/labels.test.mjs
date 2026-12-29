import assert from "node:assert/strict";
import { keyLabels, storeLabels } from "../../src/widgets/labels.ts";

assert.deepEqual(keyLabels({ label: "Mute" }), [{ text: "Mute" }]);
assert.deepEqual(keyLabels({}), [{ text: "" }]);
assert.deepEqual(keyLabels({ label: "Mute" }, { label: "Muted" }), [{ text: "Muted" }]);
assert.deepEqual(keyLabels({ label: "Mute" }, { label: "" }), [{ text: "Mute" }]);

const many = { label: "CPU", labels: [{ text: "CPU" }, { text: "{system.cpu} %", pos: "bottom", size: "l" }, { text: "a", pos: "top-left" }, { text: "b" }, { text: "fifth" }] };
assert.equal(keyLabels(many).length, 4);
assert.deepEqual(
	keyLabels(many, { label2: "hot", label4: "" }).map((l) => l.text),
	["CPU", "hot", "a", "b"]
);
assert.equal(keyLabels(many)[1].pos, "bottom");
assert.equal(keyLabels({ ...many, label: "Renamed" })[0].text, "Renamed");

assert.deepEqual(storeLabels([{ text: "Solo" }]), { label: "Solo", labels: undefined });
assert.deepEqual(storeLabels([{ text: "Solo", pos: "top" }]), { label: "Solo", labels: [{ text: "Solo", pos: "top" }] });
assert.deepEqual(storeLabels([]), { label: "", labels: undefined });
assert.equal(storeLabels([{ text: "1" }, { text: "2" }, { text: "3" }, { text: "4" }, { text: "5" }]).labels.length, 4);

console.log("labels ok");

import assert from "node:assert/strict";
import { render, test, testAll } from "../../src/core/logic.ts";
import { toActions, withPauses } from "../../src/editor/logic/macro.ts";

const key = (key, at, more) => ({ key, at, held: [], hold: 0.05, ...more });
const click = (at, more) => ({ button: "left", at, held: [], hold: 0.05, ...more });

assert.deepEqual(toActions([key("c", 0, { held: ["ctrl"] }), key("tab", 1.1, { held: ["alt"] })], "mine", 0), [
	{ do: "keyboard.hotkey", keys: "ctrl+c" },
	{ do: "flow.delay", ms: 1000 },
	{ do: "keyboard.hotkey", keys: "alt+tab" },
]);
assert.deepEqual(toActions([click(0, { x: 812, y: 440 }), click(1, { x: 5, y: 6, held: ["ctrl"] })], "same", 0.2), [
	{ do: "mouse.click", button: "left", double: false, spot: { x: 812, y: 440 } },
	{ do: "flow.delay", ms: 200 },
	{ do: "mouse.click", button: "left", double: false, spot: { x: 5, y: 6 }, keys: "ctrl" },
]);
assert.deepEqual(toActions([click(0, { x: 10, y: 10 }), click(0.2, { x: 11, y: 10 })], "none", 0), [{ do: "mouse.click", button: "left", double: true, spot: { x: 10, y: 10 } }]);
const word = [key("h", 0, { held: ["shift"] }), key("i", 0.1), key("space", 0.2), key("é", 0.3), key("enter", 0.5)];
assert.deepEqual(toActions(word, "none", 0), [
	{ do: "keyboard.text", text: "Hi é" },
	{ do: "keyboard.hotkey", keys: "enter" },
]);
assert.equal(toActions(word, "mine", 0).filter((a) => a.do === "keyboard.hotkey").length, 5, "keeping the rhythm keeps each key");
assert.deepEqual(toActions([key("a", 0, { hold: 0.6 }), key("e", 0.03, { hold: 0.5 })], "none", 0), [{ do: "keyboard.hotkey", keys: "a+e", hold: 0.6 }]);
assert.deepEqual(
	toActions([key("a", 0), key("b", 25)], "mine", 0)
		.filter((a) => a.do === "flow.delay")
		.map((a) => a.ms),
	[10000, 10000, 4900],
	"a wait lasts 10 s at most"
);
assert.deepEqual(toActions([{ button: "back", at: 0, held: [] }], "mine", 0), []);

const paused = toActions([key("f1", 0), key("f2", 1), key("f3", 2)], "same", 0.5);
assert.deepEqual(
	withPauses(paused, { 1: 12.5, 3: 0 }).map((a) => a.ms ?? a.keys),
	["f1", 10000, 2500, "f2", "f3"],
	"a long pause is split, one of 0 goes away"
);

const state = { clock: { minute: 620 }, run: { minute: 600 }, vars: { n: 3 }, system: { focus: "OBS64.exe" } };
assert.equal(test(state, "clock.minute", ">=", "{run.minute + 20}"), true);
assert.equal(testAll(state, [{ path: "system.focus", op: "==", value: "obs64" }]), true);
assert.equal(render("{vars.n * 1.5} {vars.none + 1}|{vars.n / 0}|{vars.n}", state), "4.5 ||3");

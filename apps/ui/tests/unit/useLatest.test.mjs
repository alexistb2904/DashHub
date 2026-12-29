import assert from "node:assert/strict";
import { h, render } from "preact";
import { useLatest } from "../../src/widgets/useLatest.ts";

const sent = [];
const answers = [];
let push;
function Slider() {
	push = useLatest((v) => {
		sent.push(v);
		return new Promise((ok, fail) => answers.push({ ok, fail })).catch(() => {});
	});
	return null;
}
render(h(Slider), { nodeType: 1, childNodes: [], firstChild: null });
const settled = () => new Promise(setImmediate);

push(0.1);
push(0.2);
push(0.3);
assert.deepEqual(sent, [0.1], "one request at a time");
answers[0].fail(new Error("the PC didn't answer"));
await settled();
assert.deepEqual(sent, [0.1, 0.3], "then the latest value, even after a failure");
answers[1].ok();
await settled();
assert.deepEqual(sent, [0.1, 0.3], "nothing is sent twice");
push(0.4);
assert.deepEqual(sent, [0.1, 0.3, 0.4]);
console.log("useLatest ok");

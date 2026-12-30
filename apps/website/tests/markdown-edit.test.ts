import assert from "node:assert/strict";
import { test } from "node:test";
import { type Edit, type Format, addBlock, format } from "../app/components/forms/markdown-edit.ts";

/** Runs an edit on a text whose selection sits between two "¦", and gives the result with its selection marked the same way. */
function run(marked: string, edit: (value: string, start: number, end: number) => Edit) {
	const [a, b, c] = marked.split("¦");
	const value = a + b + c;
	const e = edit(value, a.length, a.length + b.length);
	const out = value.slice(0, e.start) + e.text + value.slice(e.end);
	return `${out.slice(0, e.select[0])}¦${out.slice(...e.select)}¦${out.slice(e.select[1])}`;
}
const use = (kind: Format, marked: string) => run(marked, (...at) => format(kind, ...at));

test("bold, italic and links wrap the word, not the space around it", () => {
	assert.equal(use("bold", "a ¦word ¦b"), "a **¦word¦** b");
	assert.equal(use("italic", "¦¦"), "*¦text¦*");
	assert.equal(use("link", "see ¦docs¦"), "see [docs](¦https://¦)");
});

test("lists and headings take whole lines", () => {
	assert.equal(use("list", "x\no¦ne\ntw¦o\ny"), "x\n- one\n- two¦¦\ny");
	assert.equal(use("numbers", "¦one\ntwo\n¦three"), "1. one\n2. two¦¦\nthree");
	assert.equal(use("heading", "¦¦\nx"), "## ¦¦\nx");
});

test("a table or a picture stands on its own under the line", () => {
	assert.equal(
		run("Te¦¦xt\nmore", (v, _, end) => addBlock("![a](b)", v, end)),
		"Text\n\n![a](b)\n\n¦¦\nmore"
	);
	assert.equal(
		run("¦¦", (v, _, end) => addBlock("![a](b)", v, end)),
		"![a](b)\n\n¦¦"
	);
	assert.match(use("table", "Hi¦¦"), /^Hi\n\n\| Name \| Details \|\n\| --- \| --- \|/);
});

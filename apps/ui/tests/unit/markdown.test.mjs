import assert from "node:assert/strict";
import { parseInline, parseMarkdown } from "../../src/widgets/parseMarkdown.ts";

const text = (nodes) => nodes.map((n) => (n.kind === "br" ? "\n" : (n.text ?? text(n.children)))).join("");
const kinds = (s) => parseInline(s).map((n) => n.kind);
const one = (s) => parseMarkdown(s)[0];

assert.deepEqual(kinds("a **b** *c* ~~d~~ `e` _f_"), ["text", "strong", "text", "em", "text", "del", "text", "code", "text", "em"]);
for (const plain of ["snake_case_name and other_name_x", "2 * 3 * 4", "*.py and *.js", "a ** b", "**open", "`open", "[a] (b)", "x_1_y"])
	assert.deepEqual(parseInline(plain), [{ kind: "text", text: plain }], plain);
assert.deepEqual(parseInline("`**raw**`"), [{ kind: "code", text: "**raw**" }]);
assert.deepEqual(parseInline("``a ` b``"), [{ kind: "code", text: "a ` b" }]);
assert.deepEqual(parseInline("\\*no\\*"), [{ kind: "text", text: "*no*" }]);
const both = parseInline("***x***")[0];
assert.ok(both.kind === "strong" && both.children[0].kind === "em" && text([both]) === "x");
assert.equal(text(parseInline("**`a_b` and _c_**")), "a_b and c");

assert.equal(parseInline("[a](https://x.y/z_(1))")[0].href, "https://x.y/z_(1)");
for (const target of ["javascript:alert(1)", "src/a.ts#L4", "data:text/html,x"]) {
	const [link] = parseInline(`[a](${target})`);
	assert.ok(link.kind === "link" && link.href === undefined && text([link]) === "a", target);
}
const said = parseInline("See https://x.y/a_b_c. Then (https://x.y), <https://z.w> ok");
assert.deepEqual(
	said.filter((n) => n.kind === "link").map((n) => n.href),
	["https://x.y/a_b_c", "https://x.y", "https://z.w"]
);
assert.equal(text(said), "See https://x.y/a_b_c. Then (https://x.y), https://z.w ok");
assert.deepEqual(kinds("**https://x.y**"), ["strong"]);

const table = one("| Name | N |\n|:--|--:|\n| a \\| b | **1** |\n| c |\n\nafter");
assert.equal(table.kind, "table");
assert.deepEqual(table.align, ["left", "right"]);
assert.deepEqual(
	table.rows.map((r) => r.map(text)),
	[
		["a | b", "1"],
		["c", ""],
	]
);
assert.equal(one("a | b\n--- | ---\n1 | 2").kind, "table");
assert.equal(one("this | that\nplain").kind, "p");

const list = one("- a\n  - b\n    1. c\n\n  more\n- [x] d\n- [ ] e");
assert.equal(list.items.length, 3);
assert.deepEqual(
	list.items.map((i) => i.done),
	[undefined, true, false]
);
assert.deepEqual(
	list.items[0].children.map((b) => b.kind),
	["p", "list", "p"]
);
assert.equal(list.items[0].children[1].items[0].children[1].ordered, true);
const steps = one("3. a\n\n   ```sh\n   run\n     this\n   ```\n\n4. b");
assert.ok(steps.start === 3 && steps.items.length === 2 && steps.items[0].children[1].text === "run\n  this");
assert.deepEqual(
	parseMarkdown("- a\n1. b").map((b) => b.ordered),
	[false, true]
);

assert.deepEqual(
	parseMarkdown("# A\ntext\nnext\n---\n> q\n> - r\n\n```\n# no\n```").map((b) => b.kind),
	["h", "p", "hr", "quote", "code"]
);
assert.equal(text(one("one\ntwo").children), "one\ntwo");
assert.equal(one("### T ##").level, 3);
assert.deepEqual(parseMarkdown("```js\nnever closed"), [{ kind: "code", text: "never closed" }]);
assert.deepEqual(parseMarkdown(""), []);

const before = performance.now();
for (const heavy of ["> ".repeat(5000) + "x", "[".repeat(8000), "**a ".repeat(4000), "`a``".repeat(3000), "- ".repeat(4000), "_a ".repeat(5000), "|".repeat(9000)])
	parseMarkdown(heavy);
assert.ok(performance.now() - before < 3000, `slow: ${performance.now() - before} ms`);

console.log("markdown ok");

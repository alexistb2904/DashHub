import assert from "node:assert/strict";
import { Component, h, render } from "preact";
import "../../src/core/vnodes.ts";

let page, first, changed;
const Leaf = () => null;
class Part extends Component {
  shouldComponentUpdate() { return this.props.name === changed; }
  render() { return h(Leaf); }
}
class Page extends Component {
  render() {
    page = this;
    const parts = [h(Part, { name: "a" }), h(Part, { name: "b" })];
    first ??= parts[0];
    return parts;
  }
}
const draw = (name) => new Promise((done) => {
  changed = name;
  page.forceUpdate(done);
});
const held = () => {
  const seen = new Set([first]);
  for (const vnode of seen) for (const next of [vnode.__, ...(vnode.__k ?? [])]) if (next) seen.add(next);
  return seen.size;
};
// Enough of an element for components that draw nothing.
render(h(Page), { nodeType: 1, childNodes: [], firstChild: null });
await draw("a");
await draw("b");
const before = held();
for (let i = 0; i < 20; i++) {
  await draw("a");
  await draw("b");
}
assert.ok(held() <= before, `a vnode of the first page went from holding ${before} vnodes to ${held()} after 40 more pages`);
console.log("vnodes ok");

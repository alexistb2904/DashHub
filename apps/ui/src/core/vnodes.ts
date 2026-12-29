import { options } from "preact";

// Preact leaves a replaced vnode its parent. One still held, by a closure over old props or by the cache of htm, would then keep every page drawn after it.
const { diffed } = options;
options.diffed = (vnode) => {
	const component = (vnode as any).__c;
	if (component) {
		if (component._drawn && component._drawn !== vnode) component._drawn.__ = null;
		component._drawn = vnode;
	}
	diffed?.(vnode);
};

/** Follows the pointer until it is let go. */
export function follow(onMove: (e: PointerEvent) => void, onEnd: (dropped: boolean, e: PointerEvent) => void) {
	const end = (e: PointerEvent) => {
		window.removeEventListener("pointermove", onMove);
		window.removeEventListener("pointerup", end);
		window.removeEventListener("pointercancel", end);
		onEnd(e.type === "pointerup", e);
	};
	window.addEventListener("pointermove", onMove);
	window.addEventListener("pointerup", end);
	window.addEventListener("pointercancel", end);
}

/** The click that ends a drag must not also reach what is under the pointer. */
export function swallowClick() {
	const swallow = (c: Event) => c.stopPropagation();
	window.addEventListener("click", swallow, { capture: true, once: true });
	setTimeout(() => window.removeEventListener("click", swallow, true));
}

/** How much each handle of a tile moves its left, top, right and bottom sides. */
export const EDGES: Record<string, [number, number, number, number]> = {
	n: [0, 1, 0, 0],
	s: [0, 0, 0, 1],
	w: [1, 0, 0, 0],
	e: [0, 0, 1, 0],
	nw: [1, 1, 0, 0],
	ne: [0, 1, 1, 0],
	sw: [1, 0, 0, 1],
	se: [0, 0, 1, 1],
};

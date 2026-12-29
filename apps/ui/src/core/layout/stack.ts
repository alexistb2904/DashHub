export type Box = { x: number; y: number; w: number; h: number };
type Item = Box & { id: string };

export const STACK_COLS = 8;
/** What an upright phone shows at once, in half buttons. */
export const PHONE_ROWS = 16;
// Tiles side by side up to this width stay so. Wider, they go one under the other.
const BESIDE = 10;

const groups = (items: Item[], at: "x" | "y", size: "w" | "h"): Item[][] => {
	const out: Item[][] = [];
	let end = -Infinity;
	for (const it of [...items].sort((a, b) => a[at] - b[at])) {
		if (it[at] >= end) out.push([]);
		out.at(-1)!.push(it);
		end = Math.max(end, it[at] + it[size]);
	}
	return out;
};

function shelve(items: Item[], cols: number): Item[] {
	const taken: boolean[][] = [];
	const free = (x: number, y: number, w: number, h: number) => {
		for (let r = y; r < y + h; r++) for (let c = x; c < x + w; c++) if (taken[r]?.[c]) return false;
		return true;
	};
	const boxes = [...items]
		.sort((a, b) => a.y - b.y || a.x - b.x)
		.map((it) => {
			const w = Math.min(cols, Math.max(2, it.w));
			let x = 0,
				y = 0;
			while (!free(x, y, w, it.h))
				if (++x + w > cols) {
					x = 0;
					y++;
				}
			for (let r = y; r < y + it.h; r++) for (let c = x; c < x + w; c++) (taken[r] ??= [])[c] = true;
			return { id: it.id, x, y, w, h: it.h };
		});
	for (const b of boxes)
		while (b.x + b.w < cols && free(b.x + b.w, b.y, 1, b.h)) {
			for (let r = b.y; r < b.y + b.h; r++) taken[r][b.x + b.w] = true;
			b.w++;
		}
	return boxes;
}

const bottom = (items: Box[]) => Math.max(0, ...items.map((b) => b.y + b.h));

function fold(items: Item[], cols: number): Item[] {
	if (items.length === 1) return [{ id: items[0].id, x: 0, y: 0, w: cols, h: Math.max(2, items[0].h) }];
	const pile = (parts: Item[][]) => {
		let y = 0;
		return parts.flatMap((part) => {
			const inner = fold(part, cols).map((b) => ({ ...b, y: b.y + y }));
			y = bottom(inner);
			return inner;
		});
	};
	const rows = groups(items, "y", "h");
	if (rows.length > 1) return pile(rows);
	const left = Math.min(...items.map((b) => b.x)),
		top = Math.min(...items.map((b) => b.y));
	const wide = Math.max(...items.map((b) => b.x + b.w)) - left;
	const to = (x: number) => Math.round(((x - left) * cols) / wide);
	const beside = items.map((b) => ({ id: b.id, x: to(b.x), y: b.y - top, w: to(b.x + b.w) - to(b.x), h: b.h }));
	if (wide <= BESIDE && beside.every((b) => b.w >= 2)) return beside;
	const columns = groups(items, "x", "w");
	if (columns.length < 2) return shelve(items, cols);
	const cuts = columns.slice(1).map((c) => Math.min(...c.map((b) => b.x)));
	const cut = cuts.reduce((best, x) => (Math.abs(x - left - wide / 2) < Math.abs(best - left - wide / 2) ? x : best));
	return pile([items.filter((b) => b.x < cut), items.filter((b) => b.x >= cut)]);
}

/** A page made for a wide screen, folded for an upright phone: halves go one under the other and small tiles stay side by side.
 * A page that filled its screen fills this one. */
export function stack<T extends Item>(widgets: T[], cols = STACK_COLS): Map<string, Box> {
	if (!widgets.length) return new Map();
	const boxes = fold(widgets, cols);
	const high = bottom(boxes);
	const target = high < PHONE_ROWS ? Math.min(PHONE_ROWS, Math.ceil(high * 0.8) * 2) : Math.ceil(high / 2) * 2;
	const to = (y: number) => Math.round((y * target) / high);
	return new Map(boxes.map(({ id, x, y, w, h }) => [id, { x, y: to(y), w, h: to(y + h) - to(y) }]));
}

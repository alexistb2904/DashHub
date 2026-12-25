import { stack, STACK_COLS, type Box } from "./stack.ts";

type Placed = Box & { id: string };
type Grid<W extends Placed> = { cols: number; rows: number; widgets: W[] };
/** Where a page's widgets are on a screen that does not follow the page itself. Boxes are [x, y, w, h] in half buttons. */
export type Layout = { cols: number; rows: number; scroll?: boolean; at: Record<string, [number, number, number, number]> };

/** A phone held upright stacks its widgets and scrolls. */
export const isPhone = (w: number, h: number) => w <= 499 && h >= w;
export const sideOf = (w: number, h: number) => (h >= w ? "p" : "l");
export const sizeKey = (w: number, h: number) => `${Math.round(w)}x${Math.round(h)}`;

/** The layout a screen uses on a page, by its own name first, then by size. One made for a phone means nothing on a tablet. */
export function layoutKey(layouts: Record<string, Layout> | undefined, name: string, w: number, h: number): string | undefined {
	return layouts && [name, sizeKey(w, h)].find((key) => layouts[key] && !!layouts[key].scroll === isPhone(w, h));
}

/** A page's layouts with those of one screen copied to another. One made for a phone never goes to a tablet, nor the other way. */
export function copied(layouts: Record<string, Layout>, from: string, to: string, phone: Record<"p" | "l", boolean>): Record<string, Layout> {
	const sides = (["p", "l"] as const).filter((side) => layouts[`${from}@${side}`] && !!layouts[`${from}@${side}`].scroll === phone[side]);
	return sides.length ? { ...layouts, ...Object.fromEntries(sides.map((side) => [`${to}@${side}`, structuredClone(layouts[`${from}@${side}`])])) } : layouts;
}

const overlap = (a: Box, b: Box) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

/** The page with the places of a layout. A widget the layout does not know takes the first free place, or is left out when none is left. */
export function laid<W extends Placed, P extends Grid<W>>(page: P, layout: Layout): P & { left: W[] } {
	const wide = layout.cols * 2;
	const boxes = new Map<string, Box>();
	for (const w of page.widgets) {
		const at = layout.at[w.id];
		if (at) boxes.set(w.id, { x: at[0], y: at[1], w: at[2], h: at[3] });
	}
	const bottom = () => Math.max(0, ...[...boxes.values()].map((b) => b.y + b.h));
	const free = (w: number, h: number): Box | undefined => {
		const high = layout.scroll ? bottom() + h : layout.rows * 2;
		const taken = [...boxes.values()];
		for (let y = 0; y + h <= high; y++)
			for (let x = 0; x + w <= wide; x++) {
				const box = { x, y, w, h };
				if (!taken.some((b) => overlap(b, box))) return box;
			}
	};
	const left: W[] = [];
	for (const w of page.widgets) {
		if (boxes.has(w.id)) continue;
		const box = free(Math.min(w.w, wide), w.h) ?? free(Math.min(w.w, 2), Math.min(w.h, 2)) ?? free(1, 1);
		if (box) boxes.set(w.id, box);
		else left.push(w);
	}
	const widgets = page.widgets.flatMap((w) => (boxes.has(w.id) ? [{ ...w, ...boxes.get(w.id) }] : []));
	return { ...page, cols: layout.cols, rows: layout.scroll ? Math.ceil(bottom() / 2) : layout.rows, widgets, left };
}

const boxesOf = (widgets: Iterable<Placed>): Layout["at"] => Object.fromEntries([...widgets].map((w) => [w.id, [w.x, w.y, w.w, w.h]]));

/** The layout that keeps a page as it is shown. */
export const layoutOf = (page: Grid<Placed>, scroll: boolean): Layout => ({ cols: page.cols, rows: page.rows, ...(scroll && { scroll }), at: boxesOf(page.widgets) });

/** What a phone shows when nobody arranged the page for it. */
export const phoneLayout = (widgets: Placed[]): Layout => ({
	cols: STACK_COLS / 2,
	rows: 1,
	scroll: true,
	at: boxesOf([...stack(widgets)].map(([id, box]) => ({ id, ...box }))),
});

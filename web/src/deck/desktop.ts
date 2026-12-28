// The computer's own desktop: places in CSS pixels of a monitor's work area, free to overlap, one page per monitor.

type Box = { x: number; y: number; w: number; h: number };
export type OwnMonitor = { id: string; name: string; w: number; h: number };
type Placed = Box & { id: string };
type Desk = { widgets: Placed[]; monitor?: OwnMonitor };

export const LEAST = 24;
const GAP = 8;
/** A half button of the screens' grid, so a widget starts here at the size it has there. */
export const inPixels = (units: number) => units * 64 - 8;
export const inUnits = (pixels: number) => Math.max(1, Math.round((pixels + 8) / 64));

const between = (n: number, low: number, high: number) => Math.max(low, Math.min(n, high));

/** A box kept whole inside the work area. */
export function inside(box: Box, w: number, h: number): Box {
	const wide = between(Math.round(box.w), LEAST, w),
		high = between(Math.round(box.h), LEAST, h);
	return { x: between(Math.round(box.x), 0, w - wide), y: between(Math.round(box.y), 0, h - high), w: wide, h: high };
}

/** The page as a work area of another size shows it. Widgets keep their shape, and what was against an edge stays there. */
export function fitted<P extends Desk>(page: P, w: number, h: number): P {
	const from = page.monitor;
	// A fraction of a pixel is lost at 125 or 175 %.
	if (!from || !w || !h || (Math.abs(from.w - w) <= 2 && Math.abs(from.h - h) <= 2)) return page;
	const scale = Math.min(w / from.w, h / from.h);
	const along = (at: number, size: number, was: number, now: number) => (was > size ? (Math.min(at, was - size) / (was - size)) * (now - size * scale) : 0);
	return {
		...page,
		monitor: { ...from, w, h },
		widgets: page.widgets.map((x) => ({ ...x, ...inside({ x: along(x.x, x.w, from.w, w), y: along(x.y, x.h, from.h, h), w: x.w * scale, h: x.h * scale }, w, h) })),
	};
}

/** The grid of a work area, centered so both sides keep the same margin. Its cells are `step` apart and 8 pixels are left between
 * widgets, as on the screens. A step of 0 is no grid at all. */
export function gridOf(room: number, step: number) {
	const from = step ? GAP / 2 + Math.floor((room % step) / 2) : 0;
	const near = (n: number) => (step ? from + Math.round((n - from) / step) * step : Math.round(n));
	return { from, start: near, end: (n: number) => (step ? near(n + GAP) - GAP : Math.round(n)) };
}

const over = (a: Box, b: Box) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

/** Where a new widget goes: the first free place next to the others, or a step away from the last one when there is none. */
export function freePlace(widgets: Box[], w: number, h: number, wide: number, high: number, step = 0) {
	const across = gridOf(wide, step),
		down = gridOf(high, step);
	const xs = [across.from || GAP * 2, ...widgets.map((o) => o.x + o.w + GAP)].sort((a, b) => a - b);
	const ys = [down.from || GAP * 2, ...widgets.flatMap((o) => [o.y, o.y + o.h + GAP])].sort((a, b) => a - b);
	for (const y of ys)
		for (const x of xs) if (x + w <= wide && y + h <= high && !widgets.some((o) => over(o, { x, y, w, h }))) return { x, y };
	const last = widgets[widgets.length - 1];
	const { x, y } = inside({ x: (last?.x ?? 0) + (step || GAP * 3), y: (last?.y ?? 0) + (step || GAP * 3), w, h }, wide, high);
	return { x, y };
}

/** The smallest box around several. */
export function around(boxes: Box[]): Box {
	const x = Math.min(...boxes.map((b) => b.x)),
		y = Math.min(...boxes.map((b) => b.y));
	return { x, y, w: Math.max(...boxes.map((b) => b.x + b.w)) - x, h: Math.max(...boxes.map((b) => b.y + b.h)) - y };
}

/** A block made `by` times bigger from the corner that stays, [1, 1] for the bottom right one. No widget gets too small, and the block stays in the work area. */
export function scaled<T extends Box>(block: T[], by: number, [right, bottom]: [number, number], w: number, h: number): T[] {
	const all = around(block);
	const at = { x: all.x + right * all.w, y: all.y + bottom * all.h };
	const least = LEAST / Math.min(...block.flatMap((b) => [b.w, b.h]));
	const most = Math.min((right ? at.x : w - at.x) / all.w, (bottom ? at.y : h - at.y) / all.h);
	const k = Math.max(Math.min(by, most), Math.min(least, 1));
	return block.map((b) => ({ ...b, ...inside({ x: at.x + (b.x - at.x) * k, y: at.y + (b.y - at.y) * k, w: b.w * k, h: b.h * k }, w, h) }));
}

/** A page of the screens laid on a work area: a third of its width, in the first free place from the top right corner. */
export function asBlock<T extends Box>(page: { cols: number; rows: number; widgets: T[] }, others: Box[], w: number, h: number): T[] {
	const wide = inPixels(page.cols * 2),
		high = inPixels(page.rows * 2);
	const k = Math.min(between(w / 3 / wide, 0.5, 1), (w - GAP * 4) / wide, (h - GAP * 4) / high);
	const size = { w: Math.floor(wide * k), h: Math.floor(high * k) };
	const spot = freePlace(others.map((o) => ({ ...o, x: w - o.x - o.w })), size.w, size.h, w, h);
	const left = w - spot.x - size.w;
	return page.widgets.map((x) => ({ ...x, ...inside({ x: left + x.x * 64 * k, y: spot.y + x.y * 64 * k, w: inPixels(x.w) * k, h: inPixels(x.h) * k }, w, h) }));
}

/** A work area as a page of the screens' grid, for what only draws those. */
export function asGrid<P extends Desk>(page: P): P {
	const unit = <T extends Box>(b: T) => ({ ...b, x: b.x / 64, y: b.y / 64, w: (b.w + GAP) / 64, h: (b.h + GAP) / 64 });
	return page.monitor ? { ...page, cols: page.monitor.w / 128, rows: page.monitor.h / 128, widgets: page.widgets.map(unit) } : page;
}

type Paged = { pages: any[]; desktop?: { pages: any[] } };

/** The editor lists every page together. Everywhere else the desktop's are apart, so no screen takes one for its own. */
export function joined<D extends Paged>(deck: D): D {
	const { desktop, ...rest } = deck;
	return desktop?.pages?.length ? ({ ...rest, pages: [...deck.pages, ...desktop.pages.map((p) => ({ ...p, cols: 8, rows: 5, target: "desktop" }))] } as unknown as D) : deck;
}

export function parted<D extends Paged>(deck: D): D {
	const mine = deck.pages.filter((p) => p.target === "desktop");
	if (!mine.length) return deck;
	return { ...deck, pages: deck.pages.filter((p) => p.target !== "desktop"), desktop: { pages: mine.map(({ target: _t, cols: _c, rows: _r, ...page }) => page) } };
}

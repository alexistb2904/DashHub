// The computer's own desktop: places in CSS pixels of a monitor's work area, free to overlap, one page per monitor.

type Box = { x: number; y: number; w: number; h: number };
export type OwnMonitor = { id: string; name: string; w: number; h: number };
type Placed = Box & { id: string };
type Desk = { widgets: Placed[]; monitor?: OwnMonitor };

export const SNAP = 8;
export const LEAST = 24;
const MARGIN = 16;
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

const over = (a: Box, b: Box) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

/** Where a new widget goes: the first free place next to the others, or a step away from the last one when there is none. */
export function freePlace(widgets: Box[], w: number, h: number, wide: number, high: number) {
	const xs = [MARGIN, ...widgets.map((o) => o.x + o.w + SNAP)].sort((a, b) => a - b);
	const ys = [MARGIN, ...widgets.flatMap((o) => [o.y, o.y + o.h + SNAP])].sort((a, b) => a - b);
	for (const y of ys)
		for (const x of xs) if (x + w <= wide && y + h <= high && !widgets.some((o) => over(o, { x, y, w, h }))) return { x, y };
	const last = widgets[widgets.length - 1];
	const { x, y } = inside({ x: (last?.x ?? 0) + SNAP * 3, y: (last?.y ?? 0) + SNAP * 3, w, h }, wide, high);
	return { x, y };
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

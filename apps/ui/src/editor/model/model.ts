import { computed, effect, signal } from "@preact/signals";
import { shownLook } from "../../core/appearance";
import { locale, t } from "../../core/i18n";
import {
	api,
	ask,
	deck,
	deckRev,
	desktopOptions,
	editingServer,
	machineFor,
	pageIndex,
	plugins,
	say,
	state,
	type Deck,
	type Page,
	type PluginInfo,
	type Rail,
	type Widget,
} from "../../core/store";
import { moving, without } from "../logic/drag";
import { navOf } from "../../core/profiles";
import { around, asBlock, fitted, freePlace, inPixels, inside, inUnits, LEAST, parted } from "../../core/layout/desktop";
import { copied as copiedLayouts, isPhone, laid, layoutKey, layoutOf, phoneLayout, type Layout } from "../../core/layout/screens";
import { FONT_FILE, FONTS, type Look } from "../../core/theme";
import type { Option } from "../controls/ui";
import { allWidgets } from "../../widgets/definitions";

export const selected = signal<string | null>(null);
export const dialog = signal<"plugins" | "settings" | "automations" | "profiles" | null>(null);
export const saving = signal<"saved" | "saving" | "error">("saved");
export const storeSlug = signal<string | undefined>(new URLSearchParams(location.search).get("install") ?? undefined);

export const uid = () => Math.random().toString(16).slice(2, 10);

export type ShareOrigin = { slug: string; revision: number };

/** `preview` only draws it: the site counts any other call as a download. */
export async function fetchShare(slug: string, preview = false): Promise<{ data: unknown; share?: ShareOrigin }> {
	const r = await fetch(`/api/admin/shares/${encodeURIComponent(slug)}${preview ? "?preview=1" : ""}`);
	if (!r.ok) throw new Error();
	const revision = Number(r.headers.get("X-Share-Revision"));
	return { data: await r.json(), share: Number.isInteger(revision) && revision > 0 ? { slug, revision } : undefined };
}

export type Surface = "screens" | "streamdeck" | "desktop";
const askedSurface = new URLSearchParams(location.search).get("surface");
export const surface = signal<Surface>(askedSurface === "streamdeck" || askedSurface === "desktop" ? askedSurface : "screens");
export const onSurface = (p: Page) => (p.target ?? "screens") === surface.value;
export const isKeys = (page?: { target?: string } | null) => page?.target === "streamdeck";
export const isDesktop = (page?: { target?: string } | null) => page?.target === "desktop";

/** A monitor as the computer has it now. `area` and `work` are in the system's units, `scale` of them in a CSS pixel. */
export type Monitor = {
	id: string;
	name: string;
	primary: boolean;
	area: [number, number, number, number];
	work: [number, number, number, number];
	scale: number;
	page: string | null;
	wallpaper: { position: string; color: string | null; url: string | null; size: [number, number] | null };
};
export const monitors = signal<Monitor[]>([]);
export const deskGrid = () => desktopOptions.value?.grid ?? 0;
export const workSize = (m: Monitor) => [Math.round(m.work[2] / m.scale), Math.round(m.work[3] / m.scale)] as const;
const ownOf = (m: Monitor) => ({ id: m.id, name: m.name, w: workSize(m)[0], h: workSize(m)[1] });
/** The page a monitor shows. The PC knows which one it is when a monitor moved to another port. */
export const pageOfMonitor = (d: Deck, m: Monitor) => d.pages.find((p) => p.target === "desktop" && p.monitor?.id === m.id) ?? d.pages.find((p) => p.target === "desktop" && p.id === m.page);
export const monitorOf = (page?: Page) => (page?.target === "desktop" && deck.value ? monitors.value.find((m) => pageOfMonitor(deck.value!, m)?.id === page.id) : undefined);

/** A desktop page as its monitor shows it now. The first change made there keeps those places. */
function onMonitor<P extends Page>(page: P): P {
	const m = monitorOf(page);
	if (!m) return page;
	const now = fitted(page, ...workSize(m));
	return now === page && page.monitor!.id === m.id ? page : { ...now, monitor: ownOf(m) };
}

/** Gives every monitor a page to drop widgets on. Saved with the first change, and never a step to undo. */
export function seatMonitors() {
	const d = deck.value;
	const bare = d ? monitors.value.filter((m) => !pageOfMonitor(d, m)) : [];
	if (!d || !bare.length) return;
	const next = { ...d, pages: [...d.pages] };
	for (const m of bare)
		next.pages.push({ id: uid(), name: freeName(next, "desktop", (n) => (n === 1 ? m.name : `${m.name} (${n})`), 1), icon: "monitor", cols: 8, rows: 5, target: "desktop", monitor: ownOf(m), widgets: [] });
	if (known === d) known = next;
	deck.value = next;
}
// A Stream Deck key is one whole button (two grid units), so its widgets move and grow by whole keys.
export const stepOf = (page?: Page | null) => (isKeys(page) ? 2 : isDesktop(page) ? deskGrid() || 1 : 1);
// With dials, a Stream Deck page has one more row: its top half is the touch strip, its bottom half holds one item per dial.
export const gridRows = (grid: { rows: number; dials?: number }) => grid.rows + (grid.dials ? 1 : 0);
export const dialTop = (page?: Page | null) => (isKeys(page) && deck.value?.streamdeck?.dials ? deck.value.streamdeck.rows * 2 : Infinity);
export const isDial = (w?: { type: string } | null) => w?.type === "dial";
type Box = { x: number; y: number; w: number; h: number };
// A box that reaches under the keys lies on the touch strip (half a row, above the dials), and one brought back up is a whole key again.
export function seat(page: Page, box: Box): Box {
	const top = dialTop(page),
		wide = (deck.value?.streamdeck?.dials ?? 0) * 2;
	if (box.y + box.h <= top) return isKeys(page) && box.h % 2 ? { ...box, h: box.h + 1 } : box;
	const w = Math.min(box.w, wide);
	return { x: Math.min(box.x, wide - w), y: top, w, h: 1 };
}
// Every Stream Deck page keeps one item per dial, as the server does when it saves.
function seatDials(d: Deck) {
	const grid = d.streamdeck;
	for (const p of d.pages) {
		if (!isKeys(p) || !grid) continue;
		const own = p.widgets.filter(isDial);
		p.widgets = p.widgets.filter((w) => !isDial(w));
		for (let x = 0; x < (grid.dials ?? 0) * 2; x += 2)
			p.widgets.push({ id: uid(), mode: "follow", ...own.find((w) => w.x === x), type: "dial", x, y: grid.rows * 2 + 1, w: 2, h: 1 } as Widget);
	}
}
export function keySized(page: Page, box: { w: number; h: number }) {
	if (isDesktop(page)) return { w: inPixels(box.w), h: inPixels(box.h) };
	if (!page.target) return box;
	const whole = (n: number, most: number) => Math.min(Math.max(2, Math.ceil(n / 2) * 2), most * 2);
	return { w: whole(box.w, page.cols), h: whole(box.h, page.rows) };
}

const narrow = () => matchMedia("(max-width: 1179px)").matches;
const PANELS = "dashhub.editor.panels";
function savedPanels() {
	try {
		return JSON.parse(localStorage.getItem(PANELS) ?? "{}");
	} catch {
		return {};
	}
}
const kept = savedPanels();
export const panels = signal({ left: !narrow() && kept.left !== false, right: !narrow() && kept.right !== false });
export function showPanel(side: "left" | "right", open: boolean) {
	const other = side === "left" ? "right" : "left";
	panels.value = { ...panels.peek(), [side]: open, ...(open && narrow() ? { [other]: false } : {}) };
	if (!narrow()) localStorage.setItem(PANELS, JSON.stringify(panels.value));
}

export type Spot = { x: number; y: number; mid?: { x: number; y: number } };
export type Carried = { label: string; icon: string; w: number; h: number; add: (at?: Spot) => void; x: number; y: number };
export const carried = signal<Carried | null>(null);
export const spotUnder: { find: ((x: number, y: number, w: number, h: number) => (Spot & { ok: boolean }) | null) | null } = { find: null };

// Saves go one after the other, each with the revision the previous one returned: two in flight would refuse each other.
let timer = 0,
	waiting = false,
	queued = 0,
	chain = Promise.resolve();
function scheduleSave(wait = 350, force = false) {
	saving.value = "saving";
	deckRev.busy = waiting = true;
	clearTimeout(timer);
	timer = window.setTimeout(() => {
		waiting = false;
		queued++;
		chain = chain.then(() => send(force));
	}, wait);
}
async function send(force: boolean) {
	try {
		const out = await api("PUT", editingServer ? "/api/admin/deck?deck=server" : "/api/admin/deck", { ...parted(deck.value!), rev: force ? null : deckRev.value });
		deckRev.value = out.rev ?? null;
		if (!waiting && queued === 1) {
			saving.value = "saved";
			deckRev.busy = false;
		}
	} catch (e) {
		saving.value = "error";
		if ((e as { status?: number }).status === 409) {
			ask(
				t("editor.deck_conflict"),
				{ label: t("editor.deck_conflict_theirs"), run: () => location.reload() },
				{ label: t("editor.deck_conflict_mine"), run: () => scheduleSave(0, true) }
			);
		} else say(t("editor.couldnt_save_error", { error: (e as Error).message }));
	} finally {
		queued--;
	}
}
export const saveNow = () => scheduleSave(0);

export function tourUrl(tour?: string) {
	const url = new URL(location.href);
	url.hash = "";
	if (tour) url.searchParams.set("tour", tour);
	else url.searchParams.delete("tour");
	return url.toString();
}

/** Waits for the changes on their way to be saved. False when they could not be. */
export async function saved() {
	while (saving.peek() === "saving") await new Promise((done) => setTimeout(done, 100));
	return saving.peek() !== "error";
}

export async function openTour(tour: string) {
	if (!(await saved())) return say(t("editor.not_saved"));
	location.assign(tourUrl(tour));
}

// Undo: the decks before each change. Changes that follow one another closely (typing, a slider) count as one step.
const STEPS = 50,
	SAME_STEP = 500;
const past: Deck[] = [],
	future: Deck[] = [];
let known: Deck | null = null,
	stamp = 0;
export const steps = signal({ undo: 0, redo: 0 });
const count = () => (steps.value = { undo: past.length, redo: future.length });

export function mutate(change: (draft: Deck) => void, apart = false) {
	if (!deck.value) return;
	// The deck was replaced from outside (an import, a restore): the older steps no longer lead to it.
	if (deck.value !== known) past.length = 0;
	const now = Date.now();
	if (apart || !past.length || deck.value !== known || now - stamp > SAME_STEP) past.push(deck.value);
	if (past.length > STEPS) past.shift();
	stamp = apart ? 0 : now;
	future.length = 0;
	const draft = structuredClone(deck.value);
	const seen = draft.pages[pageIndex.value];
	if (isDesktop(seen)) draft.pages[pageIndex.value] = onMonitor(seen);
	change(draft);
	seatDials(draft);
	if (moving.item) Object.assign(draft, without(draft, moving.item));
	known = draft;
	deck.value = draft;
	count();
	scheduleSave();
}

function step(from: Deck[], to: Deck[]) {
	if (deck.value !== known) past.length = future.length = 0;
	if (!deck.value || !from.length) return (count(), false);
	to.push(deck.value);
	known = from.pop()!;
	deck.value = known;
	stamp = 0;
	if (!findWidget(known, selected.value)) selected.value = null;
	pageIndex.value = Math.min(pageIndex.value, known.pages.length - 1);
	count();
	scheduleSave();
	return true;
}
/** Makes an undo step of what the server changed by itself since `before`. With `same`, it joins the step before it. */
export function adopt(before: Deck, same = false) {
	const now = deck.value;
	if (!now || now === before || now === known) return false;
	if (before !== known) past.length = 0;
	if (before !== known || !same) past.push(before);
	if (past.length > STEPS) past.shift();
	future.length = 0;
	known = now;
	stamp = 0;
	pageIndex.value = Math.min(pageIndex.value, now.pages.length - 1);
	if (!findWidget(now, selected.value)) selected.value = null;
	count();
	return true;
}
export function showAdded(before: Deck) {
	const added = deck.value!.pages.findIndex((p) => onSurface(p) && !before.pages.some((x) => x.id === p.id));
	if (added >= 0) pageIndex.value = added;
}
export const undo = () => step(past, future);
export const redo = () => step(future, past);

/** The screen the pages are shown and arranged for. None is every screen, on the page itself. */
export type Canvas = { key: string; name: string; w: number; h: number; density: number; rail?: Rail };
export const canvas = signal<Canvas | null>(null);
export const canvasIsPhone = () => !!canvas.value && isPhone(canvas.value.w, canvas.value.h);
/** The navigation bar of the chosen screen. */
export function canvasNav() {
	const { w = 0, h = 0, rail } = canvas.value ?? {};
	return navOf({ screen: rail, theme: deck.value?.theme, look: shownLook.value, handheld: !!canvas.value && Math.min(w, h) <= 499 });
}
export const ownLayout = (page: Page) => (canvas.value && !page.target ? layoutKey(page.layouts, canvas.value.key, canvas.value.w, canvas.value.h) : undefined);

/** A page as the chosen screen shows it. `left` holds the widgets its layout has no room for. */
export function pageOn(page: Page): Page & { left?: Widget[] } {
	const key = ownLayout(page);
	const phone = canvasIsPhone() && !page.target;
	if (!key && !phone) return page;
	return laid<Widget, Page>(page, key ? page.layouts![key] : phoneLayout(page));
}

/** Arranges the page on show: for every screen, or for the chosen one alone, which then stops following the page. */
export function arrangePage(change: (page: Page) => void) {
	const page = currentPage(),
		on = canvas.value;
	if (!page) return;
	if (!on || page.target) return mutate((d) => change(d.pages[pageIndex.value]));
	const shown = structuredClone(pageOn(page));
	change(shown);
	mutate((d) => setLayout(d.pages[pageIndex.value], on.key, layoutOf(shown, canvasIsPhone())));
}
const setLayout = (page: Page, key: string, layout: Layout) => (page.layouts = { ...page.layouts, [key]: layout });

export const placeWidget = (id: string, box: Partial<Box>) =>
	arrangePage((page) => {
		const w = page.widgets.find((x) => x.id === id);
		if (w) Object.assign(w, box);
	});

/** Several widgets of a monitor moved in one step. */
export const placeWidgets = (boxes: Record<string, Box>) =>
	mutate((d) => {
		for (const w of d.pages[pageIndex.value].widgets) if (boxes[w.id]) Object.assign(w, boxes[w.id]);
	});
/** Every selected widget of a monitor when there are several. `selected` is the last one taken. */
export const picked = signal<string[]>([]);
// An undo or another computer can take some of them away.
effect(() => {
	const [d, last, had] = [deck.value, selected.value, picked.peek()];
	if (!had.length) return;
	const kept = d && last && had.includes(last) ? had.filter((id) => findWidget(d, id)) : [];
	if (kept.length !== had.length) picked.value = kept.length > 1 ? kept : [];
});
/** The widgets that move together with this one: the selected ones, or those of a ready-made page put on a monitor. */
export function blockOf(page: Page, w: Widget) {
	if (!isDesktop(page)) return [w];
	if (picked.value.includes(w.id)) return page.widgets.filter((x) => picked.value.includes(x.id));
	return w.group ? page.widgets.filter((x) => x.group === w.group) : [w];
}
/** Selects several widgets of a monitor. A ready-made page is taken whole. */
export function pick(page: Page, ids: string[]) {
	const groups = new Set(page.widgets.flatMap((w) => (ids.includes(w.id) && w.group) || []));
	const all = page.widgets.filter((w) => ids.includes(w.id) || groups.has(w.group));
	picked.value = all.length > 1 ? all.map((w) => w.id) : [];
	selected.value = ids.filter((id) => all.some((w) => w.id === id)).at(-1) ?? null;
}

/** Two widgets take each other's place and size. */
export const swapWidgets = (one: string, other: string) =>
	arrangePage((page) => {
		const [a, b] = [one, other].map((id) => page.widgets.find((x) => x.id === id));
		if (!a || !b) return;
		const { x, y, w, h } = a;
		Object.assign(a, { x: b.x, y: b.y, w: b.w, h: b.h });
		Object.assign(b, { x, y, w, h });
	});

/** The screens some page keeps places for, a screen that is gone included. */
export const arrangedScreens = (d: Deck) => new Set(d.pages.flatMap((p) => Object.keys(p.layouts ?? {}).flatMap((key) => (key.includes("@") ? [key.slice(0, key.lastIndexOf("@"))] : []))));

/** Gives a screen the places another one has on every page. */
export function takeLayouts(from: string, to: string, phone: Record<"p" | "l", boolean>) {
	const next = (deck.value?.pages ?? []).map((p) => p.layouts && copiedLayouts(p.layouts, from, to, phone));
	if (!next.some((layouts, i) => layouts !== deck.value!.pages[i].layouts)) return false;
	mutate((d) => d.pages.forEach((p, i) => next[i] && (p.layouts = next[i])), true);
	return true;
}

/** Gives the chosen screen the page's own places back. */
export function syncLayout() {
	const page = currentPage(),
		key = canvas.value?.key;
	if (!page || !key || !page.layouts?.[key]) return;
	mutate((d) => {
		const { [key]: _, ...others } = d.pages[pageIndex.value].layouts!;
		d.pages[pageIndex.value].layouts = others;
	}, true);
	say(t("editor.layout_synced"), { label: t("editor.undo"), run: undo });
}

export const currentPage = () => {
	const page = deck.value?.pages[Math.min(pageIndex.value, (deck.value?.pages.length ?? 1) - 1)];
	return page && onMonitor(page);
};

export function findWidget(d: Deck, id: string | null): Widget | undefined {
	for (const p of d.pages) for (const w of tilesOf(p)) if (w.id === id) return w;
}

/** A page's widgets, the ones its stacks hold included. */
export const tilesOf = (page: Page): Widget[] => page.widgets.flatMap((w) => [w, ...(w.children ?? [])]);

/** The stack that holds a widget, for a widget inside one. */
export function stackOf(d: Deck, id: string | null): Widget | undefined {
	for (const p of d.pages) for (const w of p.widgets) if ((w.children as Widget[] | undefined)?.some((c) => c.id === id)) return w;
}

// A copy gets ids of its own, the widgets of a copied stack included: a press finds a widget by its id.
const renewed = <T extends Record<string, any>>(w: T): T & { id: string } => ({
	...w,
	id: uid(),
	group: undefined,
	...(Array.isArray(w.children) && { children: w.children.map((c: Widget) => ({ ...c, id: uid() })) }),
});

// A widget in a stack takes the stack's place, so it keeps none of its own.
const bare = (w: Record<string, any>) => Object.fromEntries(Object.entries(w).filter(([k]) => !["x", "y", "w", "h"].includes(k))) as Widget;

export function makeStack(id: string) {
	const page = currentPage();
	const w = page?.widgets.find((x) => x.id === id);
	if (!page || isKeys(page) || !w || w.type === "stack" || isDial(w)) return;
	const stack = { id: uid(), type: "stack", mode: "swipe", x: w.x, y: w.y, w: w.w, h: w.h, children: [bare(w)] } as Widget;
	mutate((d) => {
		const widgets = d.pages[pageIndex.value].widgets;
		widgets.splice(
			widgets.findIndex((x) => x.id === id),
			1,
			stack
		);
		for (const { at } of Object.values(d.pages[pageIndex.value].layouts ?? {})) if (at[id]) at[stack.id] = at[id];
	}, true);
	selected.value = stack.id;
}

/** Puts a widget of the page, or a new one of a type ("new:<type>"), at the end of a stack. */
export function addToStack(stackId: string, what: string) {
	const made = what.startsWith("new:") ? newWidget(what.slice(4)) : null;
	if (what.startsWith("new:") && !made) return;
	mutate((d) => {
		const widgets = d.pages[pageIndex.value].widgets;
		const stack = widgets.find((x) => x.id === stackId);
		const at = widgets.findIndex((x) => x.id === what);
		if (!stack || (!made && at < 0)) return;
		const child = made ? { ...bare(made), id: uid() } : bare(widgets.splice(at, 1)[0]);
		stack.children = [...(stack.children ?? []), child];
	}, true);
}

export function moveInStack(stackId: string, id: string, by: number) {
	mutate((d) => {
		const kids: Widget[] | undefined = findWidget(d, stackId)?.children;
		const from = kids?.findIndex((c) => c.id === id) ?? -1;
		if (!kids || from < 0 || from + by < 0 || from + by >= kids.length) return;
		kids.splice(from + by, 0, kids.splice(from, 1)[0]);
	}, true);
}

/** The widgets a change of look reaches when several are selected: a stack passes it on to the ones it holds. */
export const pickedTiles = (page: Page): Widget[] =>
	page.widgets.filter((w) => picked.value.includes(w.id)).flatMap((w) => (w.type === "stack" ? ((w.children ?? []) as Widget[]) : [w]));

export function patchPicked(patch: Record<string, unknown>) {
	mutate((d) => pickedTiles(d.pages[pageIndex.value]).forEach((w) => Object.assign(w, structuredClone(patch))));
}

export function patchWidget(id: string, patch: Record<string, unknown>) {
	mutate((d) => {
		const w = findWidget(d, id);
		if (w) Object.assign(w, patch);
	});
}

export function overlaps(page: Page, box: { x: number; y: number; w: number; h: number }, ignore?: string) {
	return page.widgets.some((o) => o.id !== ignore && box.x < o.x + o.w && o.x < box.x + box.w && box.y < o.y + o.h && o.y < box.y + box.h);
}

export function fits(page: Page, box: Box, ignore?: string) {
	if (isDesktop(page)) return box.x >= 0 && box.y >= 0 && box.w >= LEAST && box.h >= LEAST && box.x + box.w <= page.monitor!.w && box.y + box.h <= page.monitor!.h;
	const top = dialTop(page);
	const placed = box.y >= top ? box.y === top && box.h === 1 && box.x + box.w <= deck.value!.streamdeck!.dials! * 2 : box.y + box.h <= Math.min(top, page.rows * 2);
	return box.x >= 0 && box.y >= 0 && box.w >= 1 && box.h >= 1 && box.x + box.w <= page.cols * 2 && box.y + box.h <= page.rows * 2 && placed && !overlaps(page, box, ignore);
}

// The biggest box that still covers the point aimed at (the pointer, else the middle of the box asked), from its size
// down to half of it, the shape closest to it first, then the place closest to centred. Else the nearest free place.
export function fitAround(page: Page, box: Box, ignore?: string, mid?: { x: number; y: number }): Box | null {
	const clamp = (n: number | undefined, lo: number, size: number) => (n === undefined ? lo + size / 2 : Math.min(Math.max(n, lo), lo + size - 0.01));
	const step = stepOf(page),
		cx = clamp(mid?.x, box.x, box.w),
		cy = clamp(mid?.y, box.y, box.h);
	const least = (n: number) => Math.min(n, Math.max(step, Math.ceil(n / 2 / step) * step));
	const shape = (w: number, h: number) => Math.abs(Math.log((w / h) * (box.h / box.w)));
	const sizes: [number, number][] = [];
	for (let w = box.w; w >= least(box.w); w -= step) for (let h = box.h; h >= least(box.h); h -= step) sizes.push([w, h]);
	sizes.sort((a, b) => b[0] * b[1] - a[0] * a[1] || shape(...a) - shape(...b));
	const places = (mid: number, size: number, most: number) => {
		const out: number[] = [];
		for (let n = Math.max(0, Math.ceil((mid - size) / step) * step); n <= Math.min(mid, most - size); n += step) out.push(n);
		return out.sort((a, b) => Math.abs(a + size / 2 - mid) - Math.abs(b + size / 2 - mid));
	};
	const bottom = box.y < dialTop(page) ? Math.min(dialTop(page), page.rows * 2) : page.rows * 2;
	for (const [w, h] of sizes)
		for (const y of places(cy, h, bottom))
			for (const x of places(cx, w, page.cols * 2)) {
				const at = seat(page, { x, y, w, h });
				if (fits(page, at, ignore)) return at;
			}
	// Nothing covers the point: the free place closest to it, at the biggest size that has one.
	for (const [w, h] of sizes) {
		let best: Box | null = null,
			far = Infinity;
		for (let y = 0; y + h <= bottom; y += step)
			for (let x = 0; x + w <= page.cols * 2; x += step) {
				const at = seat(page, { x, y, w, h });
				const d = Math.hypot(Math.max(at.x - cx, 0, cx - at.x - at.w), Math.max(at.y - cy, 0, cy - at.y - at.h));
				if (d < far && fits(page, at, ignore)) [best, far] = [at, d];
			}
		if (best) return best;
	}
	return null;
}

function freeSpot(page: Page, w: number, h: number) {
	if (isDesktop(page)) return freePlace(page.widgets, w, h, page.monitor!.w, page.monitor!.h, deskGrid());
	const step = stepOf(page);
	for (let y = page.target && h < 2 ? dialTop(page) : 0; y + h <= page.rows * 2; y += step)
		for (let x = 0; x + w <= page.cols * 2; x += step) if (fits(page, { x, y, w, h })) return { x, y };
	return null;
}

function dropOnDesktop(page: Page, given: Record<string, any> & { w: number; h: number }, at?: Spot) {
	const { w, h } = page.monitor!;
	const size = inside({ x: 0, y: 0, w: given.w, h: given.h }, w, h);
	const box = inside({ ...size, ...(at ?? freeSpot(page, size.w, size.h)) }, w, h);
	const widget = { ...renewed(structuredClone(given)), ...box } as unknown as Widget;
	mutate((d) => d.pages[pageIndex.value].widgets.push(widget));
	selected.value = widget.id;
}

function drop(given: Record<string, any> & { type: string; w: number; h: number }, at?: Spot) {
	const page = currentPage();
	if (!page) return;
	const { desk, ...rest } = given;
	if (isDesktop(page)) return dropOnDesktop(page, { ...rest, ...(desk ?? keySized(page, given)) }, at);
	const base = stamped(page, { ...rest, ...keySized(page, given) });
	const shown = pageOn(page);
	// A screen with places of its own takes the widget where it was dropped, and the page finds it a free spot.
	const there = at && shown !== page ? fitAround(shown, { x: at.x, y: at.y, w: Math.min(base.w, shown.cols * 2), h: base.h }, undefined, at.mid) : undefined;
	if (there === null) return say(t("editor.that_spot_is_taken_or_goes"));
	if (at && !there) {
		const box = fitAround(page, seat(page, { x: at.x, y: at.y, w: base.w, h: base.h }), undefined, at.mid);
		if (!box) return say(t("editor.that_spot_is_taken_or_goes"));
		const widget = { ...renewed(structuredClone(base)), ...box } as Widget;
		mutate((d) => d.pages[pageIndex.value].widgets.push(widget));
		selected.value = widget.id;
		return;
	}
	const size = [[base.w, base.h], [2, 2], ...(page.target ? [] : [[1, 1]])].find(([w, h]) => freeSpot(page, w, h));
	if (!size)
		return say(t("editor.this_page_is_full_free_up"), {
			label: t("editor.add_to_a_new_page"),
			run: () => {
				addPage();
				drop(given);
			},
		});
	const widget = { ...renewed(structuredClone(base)), ...freeSpot(page, size[0], size[1])!, w: size[0], h: size[1] } as Widget;
	mutate((d) => {
		const p = d.pages[pageIndex.value];
		p.widgets.push(widget);
		if (there) setLayout(p, canvas.value!.key, layoutOf({ ...shown, widgets: [...shown.widgets, { ...widget, ...there }] }, canvasIsPhone()));
	});
	selected.value = widget.id;
}

export function newWidget(type: string) {
	const meta = allWidgets().find((m) => m.type === type);
	if (!meta) return null;
	const defaults = Object.fromEntries(meta.fields.filter((f) => f.default !== undefined).map((f) => [f.key, f.default]));
	const extra = type === "button" ? { label: t("editor.button"), icon: "star", actions: [] } : type === "slider" ? { label: t("editor.volume"), icon: "volume" } : {};
	return { type, w: meta.w, h: meta.h, ...defaults, ...extra };
}

/** Lays ready-made pages on the monitor that is open, each one as a block. */
export function addBlocks(d: Deck, pages: Page[]) {
	const { monitor, widgets } = d.pages[pageIndex.value];
	for (const page of pages) widgets.push(...asBlock(page, widgets, monitor!.w, monitor!.h).map((w) => ({ ...w, group: page.id })));
}

export function addPreset(widget: Record<string, any>, at?: Spot) {
	drop(widget as { type: string; w: number; h: number }, at);
}

function removePicked() {
	const [ids, last] = [picked.value, selected.value];
	mutate((d) => d.pages.forEach((p) => (p.widgets = p.widgets.filter((w) => !ids.includes(w.id)))), true);
	selected.value = null;
	say(t("desktop.many_deleted", { n: ids.length }), {
		label: t("editor.undo"),
		run: () => {
			if (!undo()) return;
			picked.value = ids;
			selected.value = last;
		},
	});
}

export function removeWidget(id: string) {
	if (picked.value.includes(id)) return removePicked();
	const dial = deck.value && findWidget(deck.value, id);
	if (isDial(dial))
		return mutate(
			(d) => d.pages.forEach((p) => (p.widgets = p.widgets.map((w) => (w.id === id ? ({ id, type: "dial", mode: "follow", x: w.x, y: w.y, w: 2, h: 1 } as Widget) : w)))),
			true
		);
	const stack = deck.value && stackOf(deck.value, id);
	mutate(
		(d) =>
			d.pages.forEach((p) => {
				p.widgets = p.widgets.filter((w) => w.id !== id);
				for (const w of p.widgets) if (w.children) w.children = w.children.filter((c: Widget) => c.id !== id);
			}),
		true
	);
	selected.value = stack?.id ?? null;
	say(t("editor.widget_deleted"), {
		label: t("editor.undo"),
		run: () => {
			if (undo()) selected.value = id;
		},
	});
}

export function duplicateWidget(id: string) {
	const page = currentPage();
	const source = page?.widgets.find((w) => w.id === id);
	if (!page || !source || isDial(source)) return;
	if (picked.value.includes(id)) {
		const block = blockOf(page, source);
		const all = around(block);
		const to = freeSpot(page, all.w, all.h)!;
		const copies = block.map((w) => ({ ...renewed(structuredClone(w)), ...inside({ ...w, x: w.x + to.x - all.x, y: w.y + to.y - all.y }, page.monitor!.w, page.monitor!.h) }));
		mutate((d) => d.pages[pageIndex.value].widgets.push(...copies));
		picked.value = copies.map((w) => w.id);
		selected.value = copies[copies.length - 1].id;
		return;
	}
	const spot = freeSpot(page, source.w, source.h);
	if (!spot) return say(t("editor.not_enough_room_for_a_copy"));
	const copy = { ...renewed(structuredClone(source)), ...spot };
	mutate((d) => d.pages[pageIndex.value].widgets.push(copy));
	selected.value = copy.id;
}

export const copied = signal<Widget | null>(null);
// A page menu carries the order of the page row it was opened from, so Move left and Move right follow what the row shows.
export const menu = signal<{ x: number; y: number; id?: string; page?: number; order?: number[] } | null>(null);

/** A widget that leaves its page, at the size it has there and in the grid's units. */
export function sized(id: string, source: Widget): Widget {
	const { w, h } = stackOf(deck.value!, id) ?? source;
	const pixels = deck.value!.pages.some((p) => isDesktop(p) && tilesOf(p).some((x) => x.id === id));
	return pixels ? { ...source, w: inUnits(w), h: inUnits(h), desk: { w, h } } : { ...source, w, h };
}

export function copyWidget(id: string) {
	const source = deck.value && findWidget(deck.value, id);
	if (!source || isDial(source)) return;
	copied.value = structuredClone(sized(id, source));
	say(t("editor.widget_copied"));
}

export function pasteWidget() {
	if (copied.value) drop(copied.value);
}

export function moveWidget(id: string, to: number) {
	const target = deck.value?.pages[to];
	const source = deck.value && findWidget(deck.value, id);
	if (!target || !source || isDial(source) || target.widgets.includes(source)) return;
	const room = target.monitor && inside(source, target.monitor.w, target.monitor.h);
	const spot = freeSpot(target, room?.w ?? source.w, room?.h ?? source.h);
	if (!spot) return say(t("editor.that_page_is_full"));
	const from = deck.value?.pages.find((p) => p.widgets.includes(source));
	const moved = stamped(target, { ...structuredClone(source), ...room, ...spot }, from);
	mutate((d) => {
		d.pages.forEach((p) => (p.widgets = p.widgets.filter((w) => w.id !== id)));
		d.pages[to].widgets.push(moved);
	}, true);
	selected.value = null;
	say(t("editor.moved_to_page", { page: target.name }), { label: t("editor.undo"), run: undo });
}

function freeName(d: Deck, kind: string | undefined, name: (n: number) => string, from: number) {
	const taken = new Set(d.pages.filter((p) => p.target === kind).map((p) => p.name));
	let n = from;
	while (taken.has(name(n))) n++;
	return name(n);
}

export function addPage(template?: Page, profile?: string) {
	const keys = surface.value === "streamdeck" && !template ? deck.value?.streamdeck : undefined;
	const id = uid();
	const home = !profile && !keys && !template?.target ? deck.value?.profiles?.find((p) => p.id === deck.value?.defaultProfile) : undefined;
	// An empty profile shows every page: joining it would leave only the new blank page on the screens.
	const fallback = home?.pages.some((id) => deck.value?.pages.some((x) => x.id === id)) ? home : undefined;
	mutate((d) => {
		const kind = template ? template.target : keys ? "streamdeck" : undefined;
		const count = d.pages.filter((p) => p.target === kind).length;
		const name = template ? freeName(d, kind, (n) => (n === 1 ? template.name : `${template.name} (${n})`), 1) : freeName(d, kind, (n) => t("editor.page_n", { n }), count + 1);
		d.pages.push(
			template
				? { ...template, id, name, widgets: template.widgets.map(renewed), layouts: undefined }
				: keys
					? { id, name, icon: "grid", cols: keys.cols, rows: gridRows(keys), widgets: [], target: "streamdeck" }
					: { id, name, icon: "grid", cols: 8, rows: 5, widgets: [] }
		);
		if (!kind) d.profiles?.find((p) => p.id === (profile ?? fallback?.id))?.pages.push(id);
	});
	pageIndex.value = (deck.value?.pages.length ?? 1) - 1;
	selected.value = null;
	if (fallback) say(t("editor.page_joined_profile", { profile: fallback.name }));
}

export function duplicatePage(index: number) {
	const source = deck.value?.pages[index];
	if (!source) return;
	const copy = structuredClone(source);
	mutate((d) => {
		const name = freeName(d, source.target, (n) => `${source.name} (${n})`, 2);
		const id = uid();
		const widgets = copy.widgets.map(renewed);
		const ids = new Map(copy.widgets.map((w, i) => [w.id, widgets[i].id]));
		const layouts = Object.entries(copy.layouts ?? {}).map(([key, l]) => [key, { ...l, at: Object.fromEntries(Object.entries(l.at).map(([w, box]) => [ids.get(w) ?? w, box])) }]);
		d.pages.splice(index + 1, 0, { ...copy, id, name, widgets, ...(layouts.length && { layouts: Object.fromEntries(layouts) }) });
		for (const p of d.profiles ?? []) if (p.pages.includes(source.id)) p.pages.push(id);
	});
	pageIndex.value = index + 1;
	selected.value = null;
}

export function removePage(index: number) {
	const gone = deck.value?.pages[index];
	if (!gone || monitorOf(gone)) return;
	const kind = gone.target;
	// The screens always keep one page. A Stream Deck can lose its last one: that takes DashHub off its keys.
	if (!kind && deck.value!.pages.filter((p) => !p.target).length < 2) return say(t("editor.you_need_to_keep_at_least"));
	mutate((d) => {
		d.pages.splice(index, 1);
		if (kind === "streamdeck" && !d.pages.some(isKeys)) delete d.streamdeck;
	});
	const left = deck.value!.pages;
	let next = -1;
	left.forEach((p, i) => {
		if (p.target === kind && (i < index || next < 0)) next = i;
	});
	pageIndex.value = Math.max(0, next);
	selected.value = null;
}

export function movePage(index: number, by: number) {
	const target = index + by;
	if (!by || target < 0 || target >= (deck.value?.pages.length ?? 0)) return;
	mutate((d) => d.pages.splice(target, 0, d.pages.splice(index, 1)[0]), true);
	pageIndex.value = target;
}

const PC_KEY = /^pc-[0-9a-f]{8}$/;

export const extensionOf = (w: { type: string; control?: string; actions?: { do: string }[] }) =>
	(w.type.includes(".") ? w.type : w.control || w.actions?.[0]?.do || w.type).split(".")[0];

export const relayedOf = (p?: PluginInfo) => (p?.relayed ? p : undefined);
/** The extensions as this PC runs them, whatever the server it shows does. */
export const onThisPc = (list: PluginInfo[]) =>
	list.map((p) => ({ ...p, enabled: p.here ?? p.enabled })).map((p) => (p.blocked ? { ...p, enabled: false, relayed: false } : editingServer && p.relayed ? { ...p, relayed: false } : p));
export const relayedMachines = (pid: string) => relayedOf(plugins.value.find((p) => p.id === pid))?.machines ?? null;

export const machineName = (m: string) =>
	m === "server" ? t("hosting.short_server") : (((state.value as Record<string, any>)[`pc-${m.slice(3)}`]?.name as string | undefined) ?? m.slice(3));
/** The linked PCs' names, as one value that changes only when a name does: a dependency for lists that show them. */
export const pcNames = computed(() =>
	Object.entries(state.value)
		.filter(([k]) => PC_KEY.test(k))
		.map(([k, v]) => `${k}=${(v as any)?.name ?? ""}`)
		.join("|")
);
export const machineList = (machines: string[]) => new Intl.ListFormat(locale(), { type: "conjunction" }).format(machines.map(machineName));

// A page shows one machine per relayed extension: a tile arriving on a page follows the tiles of its extension already
// there, else keeps its machine, else the one it had on the page it comes `from`, else the page's when it has the
// extension, else the first machine that shares it.
function stamped<T extends Record<string, any> & { type: string }>(page: Page, w: T, from?: Page): T {
	const pid = extensionOf(w);
	const machines = isKeys(page) ? null : relayedMachines(pid);
	if (!machines?.length) return w;
	const sibling = page.widgets.find((o) => o.id !== w.id && extensionOf(o) === pid);
	if (sibling) return { ...w, machine: sibling.machine };
	if (w.machine) return w;
	const was = from && machineFor(pid, {}, from);
	const machine = was && was !== machineFor(pid, {}, page) ? was : machines.includes(page.machine ?? "") ? undefined : machines[0];
	return machine ? { ...w, machine } : w;
}

export function aimTile(id: string, machine: string | undefined) {
	const page = currentPage();
	const w = page && tilesOf(page).find((o) => o.id === id);
	if (!page || !w) return 0;
	const pid = extensionOf(w);
	const ids = new Set(
		relayedMachines(pid)
			? tilesOf(page)
					.filter((o) => extensionOf(o) === pid)
					.map((o) => o.id)
			: [id]
	);
	mutate((d) =>
		tilesOf(d.pages[pageIndex.value]).forEach((o) => {
			if (ids.has(o.id)) o.machine = machine;
		})
	);
	return ids.size - 1;
}

export function machineOptions(only?: string[] | null): Option[] {
	const info = deck.value?.machine;
	const pcs = Object.entries(state.value).filter(([k, v]) => PC_KEY.test(k) && (v as any)?.name) as [string, { name: string; online?: boolean }][];
	if (!info || !pcs.length) return [];
	const here = (id: string, name: string) => (id === info.me ? t("editor.machine_here", { name }) : name);
	const all = [
		{ value: "server", label: here("server", t("hosting.short_server")), icon: "cloud" },
		...pcs.map(([k, v]) => ({ value: `pc:${k.slice(3)}`, label: here(`pc:${k.slice(3)}`, v.name), icon: "computer", hint: v.online ? undefined : t("hosting.device_off") })),
	];
	return only ? all.filter((o) => only.includes(o.value)) : all;
}

const FONT_TYPES = /\.(woff2|woff|ttf|otf)$/i;
const FONT_BYTES = 5_000_000;
type FontAnswer = { name: string; family: string } | { error: string };

async function fontAnswer(res: Response | null, fallback: string): Promise<FontAnswer> {
	if (!res) return { error: "hub.the_pc_didnt_answer" };
	if (res.status === 413) return { error: "settings.theme_font_error_size" };
	if (res.status === 404) return { error: "settings.theme_font_missing" };
	if (!res.ok) return { error: "settings.theme_font_error_type" };
	const body = await res.json().catch(() => ({}));
	return typeof body.name === "string" && FONT_FILE.test(body.name) ? { name: body.name, family: String(body.family || fallback).slice(0, 40) } : { error: "settings.theme_font_error_type" };
}

// The fonts installed on the PC that runs DashHub, by family name.
export const systemFonts = (): Promise<string[]> =>
	fetch("/api/admin/fonts")
		.then((r) => (r.ok ? r.json() : []))
		.then((list: { value: string }[]) => list.map((f) => f.value))
		.catch(() => []);

// A font of the PC is copied for the screens, which do not have it.
export const useFont = (family: string) =>
	fetch("/api/admin/fonts/use", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ family }) })
		.catch(() => null)
		.then((res) => fontAnswer(res, family));

export async function uploadFont(file: File): Promise<FontAnswer> {
	if (!FONT_TYPES.test(file.name)) return { error: "settings.theme_font_error_type" };
	if (file.size > FONT_BYTES) return { error: "settings.theme_font_error_size" };
	const res = await fetch("/api/admin/fonts", { method: "POST", body: file }).catch(() => null);
	return fontAnswer(res, file.name.replace(FONT_TYPES, ""));
}

// A theme travels with the name of its font, never the file: a font has its own licence.
export const packLook = (look: Look): Record<string, unknown> => {
	const { fontFile: _, fontName: __, ...rest } = look;
	return { ...rest, ...(look.fontFile && !look.font ? { font: look.fontName } : {}) };
};

// An imported theme that names a font of its own gets it from this PC. `missing` is the family to warn about: the owner
// then cancels, or goes on with the standard font.
export async function fontFor(look: Look): Promise<{ look: Look; missing?: string }> {
	const { fontFile: _, fontName: __, ...clean } = look;
	if (!clean.font || Object.hasOwn(FONTS, clean.font)) return { look: clean };
	const got = await useFont(clean.font);
	if ("name" in got) return { look: { ...clean, font: got.family, fontFile: got.name, fontName: got.family } };
	const { font, ...fallback } = clean;
	return { look: fallback, missing: font };
}

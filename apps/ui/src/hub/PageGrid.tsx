import { signal } from "@preact/signals";
import { useLayoutEffect, useMemo, useRef } from "preact/hooks";
import { ink, onPhoto, textInk, tileAccent } from "../core/appearance";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { lookOf, testAll } from "../core/logic";
import { calm } from "../core/motion";
import { widgetFor } from "../core/registry";
import {
	aimOf,
	deck,
	editing,
	enabledPlugins,
	machineFor,
	plugins,
	reachable,
	readings,
	say,
	scoped,
	live as state,
	viewport,
	type Page,
	type PluginInfo,
	type Widget,
} from "../core/store";
import { plainColor } from "../core/theme";
import { PHOTO_DIM, TEXT_SIZES } from "../widgets/definitions";
import type { Box } from "../core/layout/box";
import { foldedView, laid, layoutKey, sideOf, viewOf } from "../core/layout/screens";
import { PHONE_ROWS, stack, STACK_COLS } from "../core/layout/stack";

const upright = matchMedia("(max-width: 499px) and (orientation: portrait)");
export const phone = signal(upright.matches);
upright.addEventListener("change", () => (phone.value = upright.matches));

export function place(b: Box) {
	return { gridColumn: `${b.x + 1} / span ${b.w}`, gridRow: `${b.y + 1} / span ${b.h}` };
}

const SIDES = ["left", "right", "above", "below"];

/** The place in SIDES of `b`, when it shares a whole edge with `g`, or -1. */
const sideNext = (b: Box, g: Box) =>
	[
		b.y === g.y && b.h === g.h && b.x + b.w === g.x,
		b.y === g.y && b.h === g.h && g.x + g.w === b.x,
		b.x === g.x && b.w === g.w && b.y + b.h === g.y,
		b.x === g.x && b.w === g.w && g.y + g.h === b.y,
	].indexOf(true);

export function arrange(widgets: Widget[], shown: (w: Widget) => boolean): Map<string, Box> {
	const boxes = new Map<string, Box>(widgets.map((w) => [w.id, { x: w.x, y: w.y, w: w.w, h: w.h }]));
	const visible = widgets.filter(shown);
	const hidden = widgets.filter((w) => !shown(w)).sort((a, b) => a.y - b.y || a.x - b.x);
	for (const gone of hidden) {
		const g = boxes.get(gone.id)!;
		const chosen = SIDES.indexOf(gone.giveTo);
		let best: Widget | null = null;
		let rank = 4;
		for (const v of visible) {
			const r = sideNext(boxes.get(v.id)!, g);
			const score = r === chosen ? -1 : r;
			if (r >= 0 && score < rank) [best, rank] = [v, score];
		}
		if (best) {
			const b = boxes.get(best.id)!;
			const x = Math.min(b.x, g.x),
				y = Math.min(b.y, g.y);
			boxes.set(best.id, { x, y, w: Math.max(b.x + b.w, g.x + g.w) - x, h: Math.max(b.y + b.h, g.y + g.h) - y });
		}
	}
	return boxes;
}

export function isShown(w: Widget): boolean {
	if (!editing.value && w.requires && !enabledPlugins.value.has(w.requires)) return false;
	// A stack with nothing to show gives its place to its neighbours, like a hidden widget.
	if (w.type === "stack" && !editing.value && !(Array.isArray(w.children) && w.children.some(isShown))) return false;
	const rule = w.showWhen;
	return !(rule?.path || rule?.conds?.length) || testAll(state.value, [rule]);
}

const canHide = (w: Widget): boolean =>
	Boolean((w.requires && !enabledPlugins.value.has(w.requires)) || w.showWhen?.path || w.showWhen?.conds?.length) ||
	(w.type === "stack" && !(Array.isArray(w.children) && w.children.some((c: Widget) => !canHide(c))));

/** The part of the screen each photo of a page fills, for the PC to send a smaller copy. All of it for a tile that takes the place of one
 * that hides, because a photo blinks when its address changes, and for a GIF, which has no smaller copy. */
function photoShares(page: Page, rows: number) {
	const shares = new Map<string, number[]>();
	const hiding = page.widgets.filter(canHide);
	for (const w of page.widgets) {
		if (!w.bgImage) continue;
		const fixed = !String(w.bgImage).endsWith(".gif") && !hiding.some((g) => sideNext(w, g) >= 0);
		const [across, down] = shares.get(w.bgImage) ?? [0, 0];
		shares.set(w.bgImage, fixed ? [Math.max(across, w.w / (page.cols * 2)), Math.max(down, w.h / (rows * 2))] : [1, 1]);
	}
	return shares;
}

export function tileStyle(widget: Widget, share?: number[]) {
	const w = widget.looks?.length ? lookOf(widget, state.value) : widget;
	const scale = TEXT_SIZES[w.textSize] ?? 1;
	const clear = w.type === "html" && !!w.transparent;
	const photo = !clear && w.type !== "gallery" && w.type !== "video" ? onPhoto(w.bgImage, w.bgDim ?? PHOTO_DIM, share) : {};
	const own = parseFloat(w.opacity);
	const { background, ...inks } = ink(clear ? undefined : w.bg) as Record<string, string>;
	return {
		...inks,
		...tileAccent(w.accent),
		...(background ? { "--tile-bg": background } : {}),
		...photo,
		...textInk(w.textColor),
		...(plainColor(w.iconColor) ? { "--icon": w.iconColor } : {}),
		...(scale !== 1 ? { "--ts": scale } : {}),
		// A colour of its own often is an alert: it stays visible under a theme without tiles.
		...(own >= 0 ? { "--tile-alpha": Math.min(1, own) } : background ? { "--tile-alpha": "max(var(--glass), 0.3)" } : {}),
		...(own === 0 || background === "transparent" ? { "--blur": "none" } : {}),
		...(w.corners !== undefined && w.corners !== "" && Number(w.corners) >= 0 ? { "--r": `${Math.min(40, Number(w.corners))}px` } : {}),
		...(clear ? { background: "none", backdropFilter: "none", WebkitBackdropFilter: "none" } : {}),
	};
}

const plugin = (id?: unknown) => String(id ?? "").split(".")[0];
const GESTURES = ["actions", "holdActions", "doubleActions", "leftActions", "rightActions"];

function machineUse(w: Widget, bound: string[]) {
	const acts =
		GESTURES.some((k) => (w[k] ?? []).some((a: any) => bound.includes(plugin(a?.do)))) ||
		[w.control, w.type === "button" ? w.holdSlider?.control : undefined].some((name) => bound.includes(plugin(name)));
	const rest = JSON.stringify(Object.fromEntries(Object.entries(w).filter(([k]) => !GESTURES.includes(k))));
	const own = bound.includes(plugin(w.type)) && plugin(w.type) !== "system";
	const reads = w.type === "rings" || /\b(system|media|windows)\./.test(rest);
	return { acts, reads: reads || own, onlySystem: !own && !/\b(media|windows)\./.test(rest) };
}

/** A tile aimed at a machine that can't answer: offline, or online without sharing its readings. Readings of the system
 * alone come from the server instead, and say so. Nothing else falls back: the tile stops working. */
function machineStatus(w: Widget, pageMachine?: string) {
	const bound = deck.value?.machine?.bound;
	const found = bound && aimOf(w.machine || pageMachine);
	if (!found || (readings(), reachable(found.from))) return null;
	const { acts, reads, onlySystem } = machineUse(w, bound);
	if (!acts && !reads) return null;
	const name = found.from?.name ?? (found.aim === "server" ? t("hub.short_server") : "PC");
	if (found.from?.online && !reads) return null;
	if (!acts && onlySystem && found.aim !== "server") return { kind: "server" as const, name };
	return { kind: found.from?.online ? ("unshared" as const) : ("offline" as const), name };
}

function relayStatus(w: Widget, pageMachine: string | undefined, pid: string, info?: PluginInfo) {
	if (info?.needs_install) return { kind: info.needs_install, name: "", ext: info.name };
	readings();
	const at = machineFor(pid, w, { machine: pageMachine });
	const found = aimOf(at ?? (w.machine || pageMachine));
	const name = found?.from?.name ?? "PC",
		ext = info?.name ?? pid;
	if (!found?.aim.startsWith("pc:")) return at || !info ? null : { kind: "choose" as const, name, ext };
	if (!found.from?.online) return { kind: "offline" as const, name, ext };
	return at ? null : { kind: "unoffered" as const, name, ext };
}

const WHY: Record<string, [string, string]> = {
	offline: ["hub.machine_offline", "wifi-off"],
	unshared: ["hub.machine_unshared", "eye-off"],
	server: ["hub.machine_server_readings", "eye-off"],
	unoffered: ["hub.ext_not_shared", "eye-off"],
	choose: ["hub.ext_pick_pc", "computer"],
	install: ["hub.ext_install_on_server", "download"],
	update: ["hub.ext_update_on_server", "download"],
};

export function Tile({ w, box, machine, at, share }: { w: Widget; box?: Box; machine?: string; at?: Record<string, string>; share?: number[] }) {
	const Component = widgetFor(w.type);
	const shown = isShown(w);
	const pid = plugin(w.type),
		info = plugins.value.find((p) => p.id === pid);
	const away = info?.relayed || (!Component && !info) ? relayStatus(w, machine, pid, info) : machineStatus(w, machine);
	const own = w.machine && w.machine !== machine ? scoped(readings(), w.machine) : undefined;
	const why = away && t(WHY[away.kind][0], { name: away.name, ext: "ext" in away ? away.ext : "" });
	const pin = editing.value && !away && w.machine && w.machine !== machine ? w.machine : "";
	const pinName = !pin
		? ""
		: pin === "profile"
			? t("hub.tile_on_screen_pc")
			: pin === "server"
				? t("hub.short_server")
				: String((readings()[`pc-${pin.slice(3)}`] as { name?: string } | undefined)?.name ?? "PC");
	return (
		<div
			class={`tile${shown ? "" : " gone"}${away && away.kind !== "server" ? " unreachable" : ""}`}
			data-type={w.type}
			data-id={w.id}
			data-nofit={w.textFit === false ? "" : undefined}
			inert={!shown}
			style={{ ...(at ?? place(box ?? w)), ...tileStyle(w, share) }}>
			{away?.kind === "server" && (
				<span class="tile-from" title={why!}>
					{t("hub.short_server")}
				</span>
			)}
			{pinName && (
				<span class="tile-from" title={pin === "profile" ? t("hub.tile_pinned_screen") : t("hub.tile_pinned", { name: pinName })}>
					{pinName}
				</span>
			)}
			{away && away.kind !== "server" && (
				<button type="button" class="tile-away" title={why!} onClick={() => say(why!)}>
					<Icon name={WHY[away.kind][1]} size={18} />
					<span>{why}</span>
				</button>
			)}
			{Component ? <Component w={w} data={own} /> : !info?.needs_install && !info?.asleep && <Missing type={w.type} />}
		</div>
	);
}

export function Missing({ type }: { type: string }) {
	const info = plugins.value.find((p) => p.id === plugin(type));
	const need = info?.relayed ? info.needs_install : null;
	return (
		<div class="missing">
			<Icon name={need ? "download" : "alert"} size={22} />
			<span>{need ? t(WHY[need][0], { ext: info!.name }) : t("hub.extension_turned_off")}</span>
			{!need && info && <b>{info.name}</b>}
		</div>
	);
}

/** The layout this screen has of its own for a page. */
export function ownLayout(page: Page) {
	const [width, height] = viewport.value;
	const key = editing.value ? undefined : layoutKey(page.layouts, `${deck.value?.layout_key}@${sideOf(width, height)}`, width, height);
	return key ? page.layouts![key] : undefined;
}

export function PageGrid({ page: given, live = true }: { page: Page; live?: boolean }) {
	const own = ownLayout(given);
	const page = useMemo(() => (own ? laid<Widget, Page>(given, own) : given), [given, own]);
	const stacked = phone.value && !editing.value && !own;
	const arranged = arrange(page.widgets, isShown);
	const boxes = stacked ? stack(page.widgets.filter(isShown).map((w) => ({ id: w.id, ...arranged.get(w.id)! }))) : arranged;
	const rows = stacked ? Math.max(PHONE_ROWS / 2, ...[...boxes.values()].map((b) => Math.ceil((b.y + b.h) / 2))) : page.rows;
	const view = stacked ? foldedView(page, rows) : viewOf(page);
	// A phone folds the page when it is held upright, and a layout can be made for one way up only: the tiles change size when the screen turns.
	const shares = !stacked && !given.layouts && Math.min(screen.width, screen.height) >= 500 ? photoShares(page, view || rows) : undefined;
	const drawn =
		(stacked ? "s" : "") +
		page.widgets
			.map((w) => {
				const b = boxes.get(w.id) ?? w;
				return `${w.id}:${b.x},${b.y},${b.w},${b.h}`;
			})
			.join("|");
	const grid = useRef<HTMLDivElement>(null);
	const sizes = useRef(new Map<string, [number, number, number, number]>());
	useLayoutEffect(() => {
		// Measuring a page that is not drawn would force its layout: it forgets its sizes and skips the animation.
		if (!live) return void sizes.current.clear();
		const still = calm();
		const next = new Map<string, [number, number, number, number]>();
		for (const el of Array.from(grid.current?.children ?? []) as HTMLElement[]) {
			const now: [number, number, number, number] = [el.offsetLeft, el.offsetTop, el.offsetWidth, el.offsetHeight];
			const before = sizes.current.get(el.dataset.id ?? "");
			next.set(el.dataset.id ?? "", now);
			if (!before || still || el.classList.contains("gone") || now[2] * now[3] <= before[2] * before[3]) continue;
			const [l, t, w, h] = now;
			const inset = `inset(${before[1] - t}px ${l + w - before[0] - before[2]}px ${t + h - before[1] - before[3]}px ${before[0] - l}px round 14px)`;
			el.animate([{ clipPath: inset }, { clipPath: "inset(0px 0px 0px 0px round 14px)" }], { duration: 420, easing: "cubic-bezier(0.16, 1, 0.3, 1)" });
		}
		sizes.current = next;
	}, [drawn, live]);
	return (
		<div
			class={`grid${stacked ? " stack" : ""}${view ? " scrolls" : ""}`}
			ref={grid}
			style={{ "--cols": stacked ? STACK_COLS : page.cols * 2, "--rows": rows * 2, ...(view && { "--view": view * 2 }) }}>
			{page.widgets.map((w) => (
				<Tile key={w.id} w={w} box={boxes.get(w.id)} machine={page.machine} share={shares?.get(w.bgImage)} />
			))}
		</div>
	);
}

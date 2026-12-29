import { signal } from "@preact/signals";
import { Fragment } from "preact";
import { useEffect, useLayoutEffect, useRef, useState } from "preact/hooks";
import { accentOf, backdrop, light, useTheme } from "../core/appearance";
import { lang, locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { Boot, Logo } from "../core/logo";
import { widgetFor } from "../core/registry";
import { editorColor } from "../core/server";
import { asLook } from "../core/theme";
import {
	actionMeta,
	deck,
	desktopOptions,
	editingServer,
	enabledPlugins,
	hosting,
	linkInfo,
	machineFor,
	pageIndex,
	platformOf,
	plugins,
	practicing,
	say,
	type Field,
	type LinkInfo,
	type Page,
	type Widget,
} from "../core/store";
import { editedChild } from "../widgets/Stack";
import { cpuTemperatureSetup } from "../widgets/cpuTemperature";
import { allWidgets, BACKGROUND, BACKGROUND_PHOTO, GIVE_TO, INK, SHOW_WHEN, TEXT_FIT, TEXT_SIZE, TILE_STYLE, translateField } from "../widgets/definitions";
import { AccessAsks } from "./screens/Access";
import { Assistant } from "./assistant/Assistant";
import { AutomationStudio, studioStart } from "./automations/Automations";
import { actionLabels, nameOf } from "./library/catalog";
import { PagesFromCatalogue } from "./profiles/Catalogue";
import { openPalette, paletteKeys } from "./CommandPalette";
import { Extensions, QuickSettings } from "./extensions/Extensions";
import { ExtensionUpdates } from "./extensions/ExtensionUpdates";
import { FeedbackBadge, inboxAsked } from "./help/FeedbackInbox";
import { Fields, visibleFields } from "./fields/Fields";
import { Library } from "./library/Library";
import { ScreenPick } from "./screens/ScreenPick";
import { condsText, Gestures, States } from "./logic/Logic";
import { autoLine } from "./logic/machines";
import {
	addPage,
	addToStack,
	aimTile,
	arrangePage,
	canvas,
	canvasNav,
	canvasIsPhone,
	carried,
	copied,
	copyWidget,
	currentPage,
	dialog,
	dialTop,
	duplicatePage,
	duplicateWidget,
	extensionOf,
	findWidget,
	fitAround,
	fits,
	isDesktop,
	isDial,
	isKeys,
	keySized,
	makeStack,
	moveInStack,
	machineList,
	machineName,
	machineOptions,
	menu,
	movePage,
	moveWidget,
	mutate,
	onSurface,
	pageOn,
	panels,
	pasteWidget,
	patchWidget,
	placeWidget,
	redo,
	relayedMachines,
	relayedOf,
	removePage,
	removeWidget,
	saveNow,
	saving,
	seat,
	selected,
	showPanel,
	spotUnder,
	stackOf,
	stepOf,
	steps,
	storeSlug,
	swapWidgets,
	surface,
	blockOf,
	pick,
	picked,
	patchPicked,
	pickedTiles,
	placeWidgets,
	tilesOf,
	undo,
} from "./model/model";
import { Profiles } from "./profiles/Profiles";
import { reopen as openDialog, Settings, settingsJump } from "./settings/Settings";
import { DeckLink, DeckPanel, DeckSetup, DeckStatus, firstPage, blankKey, KeyPanel, KeyShots, levelOf, marks, marksOf, noteOf, openScreens, openStreamDeck, presets } from "./streamdeck/StreamDeck";
import { BlockPanel, SeveralPanel, DesktopPanel, desktopOn, DesktopSetup, DesktopStage, MonitorRow, openDesktop, PixelBox, shifted, useDesktop } from "./desktop/Desktop";
import { inPixels, inside } from "../core/layout/desktop";
import { viewOf } from "../core/layout/screens";
import { Menu, Select, Switch, Toast, type MenuItem, type Option } from "./controls/ui";
import { WhatsNew } from "./help/WhatsNew";
import { ThemeButton, ThemeEditor } from "./themes/Themes";
import { NeedsNotice } from "./code/Requirements";
import { missingFields, WidgetSetup } from "./extensions/WidgetSetup";
import { Looks } from "./logic/Looks";
import { copyWidgetCode, parseCode, pasteCode, PasteCode, SharedNotice } from "./code/WidgetCode";
import { isShown, Missing, place, tileStyle } from "../hub/PageGrid";

const HUB = { w: 1024, h: 600 };
const KEY = 116,
	CASE = 26;
const SIZES: [number, number][] = [
	[1, 4],
	[2, 2],
	[4, 2],
	[2, 4],
	[4, 4],
	[8, 4],
	[2, 6],
];
const units = (n: number) => (n / 2).toLocaleString(locale());

type Side = "left" | "right";
const PANEL_WIDTHS = "dashhub.editor.panelWidths";

function readPanelWidths(): Partial<Record<Side, number>> {
	try {
		const saved = JSON.parse(localStorage.getItem(PANEL_WIDTHS) ?? "{}");
		return Object.fromEntries(
			(["left", "right"] as const)
				.filter((side) => typeof saved[side] === "number" && Number.isFinite(saved[side]))
				.map((side) => [side, Math.max(220, Math.min(800, saved[side]))])
		);
	} catch {
		return {};
	}
}

function PanelResize({ side, onResize }: { side: Side; onResize: (side: Side, width: number) => void }) {
	const drag = useRef<{ x: number; width: number } | null>(null);
	useEffect(() => {
		const stop = () => {
			drag.current = null;
		};
		window.addEventListener("resize", stop);
		window.addEventListener("blur", stop);
		return () => {
			window.removeEventListener("resize", stop);
			window.removeEventListener("blur", stop);
		};
	}, []);
	const panel = () => document.querySelector<HTMLElement>(`.ed-${side}`);
	const label = t(side === "left" ? "editor.library" : "editor.selection_settings");
	return (
		<div
			class={`ed-resize ${side}`}
			role="separator"
			aria-label={label}
			aria-orientation="vertical"
			tabindex={0}
			onPointerDown={(e) => {
				if (e.button !== 0) return;
				const width = panel()?.getBoundingClientRect().width;
				if (!width) return;
				drag.current = { x: e.clientX, width };
				e.currentTarget.setPointerCapture(e.pointerId);
				e.preventDefault();
			}}
			onPointerMove={(e) => {
				if (drag.current) onResize(side, drag.current.width + (e.clientX - drag.current.x) * (side === "left" ? 1 : -1));
			}}
			onPointerUp={() => {
				drag.current = null;
			}}
			onPointerCancel={() => {
				drag.current = null;
			}}
			onLostPointerCapture={() => {
				drag.current = null;
			}}
			onKeyDown={(e) => {
				if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
				e.preventDefault();
				e.stopPropagation();
				const delta = (e.key === "ArrowRight" ? 16 : -16) * (side === "left" ? 1 : -1);
				onResize(side, (panel()?.getBoundingClientRect().width ?? 320) + delta);
			}}
		/>
	);
}

const EDGES: Record<string, [number, number, number, number]> = {
	n: [0, 1, 0, 0],
	s: [0, 0, 0, 1],
	w: [1, 0, 0, 0],
	e: [0, 0, 1, 0],
	nw: [1, 1, 0, 0],
	ne: [0, 1, 1, 0],
	sw: [1, 0, 0, 1],
	se: [0, 0, 1, 1],
};

type Ghost = { id: string; x: number; y: number; w: number; h: number; ok: boolean; swap?: Widget };

/** Drags a page along the row or the column that lists them. `order` holds the place of each one in the deck, `scale` how much the preview is shrunk. */
function sortPages(e: PointerEvent, el: HTMLElement, selector: string, from: number, order: number[], scale = 1) {
	if (e.button) return;
	const row = getComputedStyle(el).flexDirection === "row";
	const at = (ev: PointerEvent) => (row ? ev.clientX : ev.clientY);
	const span = (x: HTMLElement) => {
		const r = x.getBoundingClientRect();
		return row ? { from: r.left, to: r.right } : { from: r.top, to: r.bottom };
	};
	const scrolled = () => (row ? el.scrollLeft : el.scrollTop) * scale;
	const all = Array.from(el.querySelectorAll<HTMLElement>(selector));
	const boxes = all.map(span);
	const start = at(e);
	const scroll0 = scrolled();
	const step = boxes[from].to - boxes[from].from + (parseFloat(getComputedStyle(el).columnGap) || 0) * scale;
	let to = -1;
	let last = start;
	let frame = 0;
	const draw = () => {
		const edge = span(el);
		const by = last < edge.from + 28 ? -8 : last > edge.to - 28 ? 8 : 0;
		if (by) el.scrollBy(row ? { left: by } : { top: by });
		const d = last - start + scrolled() - scroll0;
		to = from;
		all.forEach((tab, i) => {
			const middle = (boxes[i].from + boxes[i].to) / 2;
			const shift = i === from ? d : i > from && boxes[from].to + d > middle ? -step : i < from && boxes[from].from + d < middle ? step : 0;
			if (i !== from && shift) to += shift < 0 ? 1 : -1;
			tab.style.transform = shift ? `translate${row ? "X" : "Y"}(${shift / scale}px)` : "";
		});
		frame = requestAnimationFrame(draw);
	};
	const onMove = (ev: PointerEvent) => {
		last = at(ev);
		if (frame || Math.abs(last - start) < 6) return;
		el.classList.add("sorting");
		all[from].classList.add("dragging");
		draw();
	};
	const onUp = (ev: Event) => {
		window.removeEventListener("pointermove", onMove);
		window.removeEventListener("pointerup", onUp);
		window.removeEventListener("pointercancel", onUp);
		window.removeEventListener("keydown", onKey, true);
		cancelAnimationFrame(frame);
		el.classList.remove("sorting");
		all[from].classList.remove("dragging");
		for (const tab of all) tab.style.transform = "";
		if (to < 0) return;
		// The click that ends a drag must not also select the tab under the pointer.
		const swallow = (c: Event) => c.stopPropagation();
		window.addEventListener("click", swallow, { capture: true, once: true });
		setTimeout(() => window.removeEventListener("click", swallow, true));
		if (ev.type === "pointerup") movePage(order[from], order[to] - order[from]);
	};
	const onKey = (ev: KeyboardEvent) => {
		if (ev.key === "Escape") onUp(ev);
	};
	window.addEventListener("pointermove", onMove);
	window.addEventListener("pointerup", onUp);
	window.addEventListener("pointercancel", onUp);
	window.addEventListener("keydown", onKey, true);
}

function StageRail({ scale }: { scale: number }) {
	const rail = useRef<HTMLElement>(null);
	const pages = deck.value!.pages.map((p, i) => ({ p, i })).filter(({ p }) => !p.target);
	const here = deck.value!.pages[pageIndex.value]?.id;
	useEffect(() => {
		const bar = rail.current;
		const on = bar?.querySelector(".rail-btn.on")?.getBoundingClientRect();
		if (!bar || !on) return;
		// Not scrollIntoView: it would scroll the editor too.
		const box = bar.getBoundingClientRect();
		const by = (start: number, stop: number, from: number, to: number) => (stop > to - 12 ? stop - to + 12 : Math.min(0, start - from - 12)) / scale;
		bar.scrollBy({ left: by(on.left, on.right, box.left, box.right), top: by(on.top, on.bottom, box.top, box.bottom) });
	}, [here, scale]);
	return (
		<nav
			class="rail"
			ref={rail}
			aria-label={t("editor.pages")}
			onWheel={(e) => {
				const bar = e.currentTarget;
				if (e.deltaX || bar.scrollWidth <= bar.clientWidth) return;
				e.preventDefault();
				bar.scrollLeft += e.deltaY;
			}}>
			{pages.map(({ p, i }, n) => (
				<button
					type="button"
					key={p.id}
					class={`rail-btn${i === pageIndex.value ? " on" : ""}`}
					aria-label={p.name}
					title={p.name}
					aria-current={i === pageIndex.value ? "page" : undefined}
					onPointerDown={(e) => sortPages(e, rail.current!, ".rail-btn", n, pages.map((x) => x.i), scale)}
					onClick={() => {
						pageIndex.value = i;
						selected.value = null;
					}}>
					<Icon name={p.icon} size={24} />
				</button>
			))}
		</nav>
	);
}

function Stage({ page }: { page: Page & { left?: Widget[] } }) {
	const keys = page.target === "streamdeck";
	const frame = keys ? { w: page.cols * KEY + CASE * 2, h: page.rows * KEY + CASE * 2 } : (canvas.value ?? HUB);
	const phone = !keys && canvasIsPhone();
	const view = keys ? undefined : viewOf(page);
	const nav = canvasNav();
	const bare = !keys && nav.bar !== "show";
	const gap = keys ? 0 : 8,
		step = stepOf(page);
	const snap = (n: number) => Math.round(n / step) * step;
	const wrap = useRef<HTMLDivElement>(null);
	const grid = useRef<HTMLDivElement>(null);
	const [scale, setScale] = useState(1);
	const [ghost, setGhost] = useState<Ghost | null>(null);
	const live = useRef<Ghost | null>(null);

	useLayoutEffect(() => {
		const el = wrap.current!;
		const fit = () => setScale(Math.max(0, Math.min(1.25, (el.clientWidth - 56) / frame.w, (el.clientHeight - (keys ? 250 : 150)) / frame.h)));
		fit();
		const observer = new ResizeObserver(fit);
		observer.observe(el);
		return () => observer.disconnect();
	}, [frame.w, frame.h]);

	const spotAt = (px: number, py: number, wide: number, high: number) => {
		const r = grid.current?.getBoundingClientRect();
		// A page that scrolls is taller than its frame.
		const seen = grid.current?.parentElement?.getBoundingClientRect();
		if (!r || !seen || px < r.left || px > r.right || py < Math.max(r.top, seen.top) || py > Math.min(r.bottom, seen.bottom)) return null;
		const { w, h } = keySized(page, { w: wide, h: high });
		const stepX = (r.width + gap * scale) / (page.cols * 2),
			stepY = (r.height + gap * scale) / (page.rows * 2);
		const x = Math.max(0, Math.min(snap((px - r.left) / stepX - w / 2), page.cols * 2 - w));
		const y = Math.max(0, Math.min(snap((py - r.top) / stepY - h / 2), page.rows * 2 - h));
		const mid = { x: Math.min((px - r.left) / stepX, page.cols * 2 - 0.01), y: Math.min((py - r.top) / stepY, page.rows * 2 - 0.01) };
		const box = seat(page, { x, y, w, h });
		const fit = fitAround(page, box, undefined, mid);
		// The model drops from the spot at the size asked and shrinks it the same way, so it lands where the preview shows.
		return { x: box.x, y: box.y, mid, ok: !!fit, box: fit ?? box };
	};
	spotUnder.find = spotAt;
	useEffect(() => () => void (spotUnder.find = null), []);
	const c = carried.value;
	const landing = c && spotAt(c.x, c.y, c.w, c.h);
	// With a default profile, a page in no profile is on no screen.
	const profiles = deck.value!.profiles ?? [];
	const home = profiles.find((x) => x.id === deck.value!.defaultProfile);
	const lost = !keys && home && home.pages.some((id) => deck.value!.pages.some((x) => x.id === id)) && !profiles.some((x) => x.pages.includes(page.id)) ? home : undefined;

	const begin = (e: PointerEvent, w: Widget, edge?: string) => {
		e.stopPropagation();
		if (e.button === 2) return;
		e.preventDefault();
		selected.value = w.id;
		showPanel("right", true);
		if (isDial(w)) return;
		const rect = grid.current!.getBoundingClientRect();
		const stepX = (rect.width + gap * scale) / (page.cols * 2),
			stepY = (rect.height + gap * scale) / (page.rows * 2);
		const from = { x: e.clientX, y: e.clientY };
		const [l, u, r, b] = edge ? EDGES[edge] : [0, 0, 0, 0];
		const onMove = (ev: PointerEvent) => {
			const dx = snap((ev.clientX - from.x) / stepX),
				dy = snap((ev.clientY - from.y) / stepY);
			let box = { x: w.x + dx, y: w.y + dy, w: w.w, h: w.h };
			let swap: Widget | undefined;
			if (edge) {
				const left = l ? Math.min(dx, w.w - step) : 0,
					top = u ? Math.min(dy, w.h - step) : 0;
				box = { x: w.x + left, y: w.y + top, w: Math.max(step, w.w - left + (r ? dx : 0)), h: Math.max(step, w.h - top + (b ? dy : 0)) };
				if (w.y >= dialTop(page)) box = { ...box, y: w.y, h: w.h };
			} else {
				box = seat(page, box);
				// Let go off the grid and the move is called off, so only aim inside it.
				const inside = ev.clientX >= rect.left && ev.clientX <= rect.right && ev.clientY >= rect.top && ev.clientY <= rect.bottom;
				const mid = { x: (ev.clientX - rect.left) / stepX, y: (ev.clientY - rect.top) / stepY };
				const strip = dialTop(page);
				swap = inside && w.y < strip && !fits(page, box, w.id) ? page.widgets.find((o) => o.id !== w.id && o.y < strip && mid.x >= o.x && mid.x < o.x + o.w && mid.y >= o.y && mid.y < o.y + o.h) : undefined;
				const fit = swap ?? (inside && fitAround(page, box, w.id, mid));
				if (fit) box = { x: fit.x, y: fit.y, w: fit.w, h: fit.h };
			}
			live.current = { id: w.id, ...box, ok: !!swap || fits(page, box, w.id), swap };
			setGhost(live.current);
		};
		const onUp = () => {
			window.removeEventListener("pointermove", onMove);
			window.removeEventListener("pointerup", onUp);
			const g = live.current;
			live.current = null;
			setGhost(null);
			if (g?.swap) swapWidgets(w.id, g.swap.id);
			else if (g?.ok && (g.x !== w.x || g.y !== w.y || g.w !== w.w || g.h !== w.h)) placeWidget(w.id, { x: g.x, y: g.y, w: g.w, h: g.h });
			else if (g && !g.ok) say(t("editor.that_spot_is_taken_or_goes"));
		};
		window.addEventListener("pointermove", onMove);
		window.addEventListener("pointerup", onUp);
	};

	const tiles = (
		<div
			class={`grid ed-grid${keys ? " sd-grid" : ""}${view ? " scrolls" : ""}`}
			ref={grid}
			style={{ "--cols": page.cols * 2, "--rows": page.rows * 2, ...(view && { "--view": view * 2 }) }}
			onContextMenu={(e) => {
				e.preventDefault();
				selected.value = null;
				menu.value = { x: e.clientX, y: e.clientY };
			}}>
			{page.widgets.map((w) => {
				const g = ghost?.id === w.id ? ghost : null;
				const away = ghost?.swap?.id === w.id && page.widgets.find((o) => o.id === ghost.id);
				const at = { ...w, ...(g ?? (away && { x: away.x, y: away.y, w: away.w, h: away.h })) };
				const Component = widgetFor(w.type);
				const dial = isDial(w);
				return (
					<div
						key={w.id}
						data-widget={w.id}
						role="button"
						tabIndex={0}
						aria-label={dial ? t("streamdeck.dial_n", { n: w.x / 2 + 1 }) : t("editor.name_w_by_h", { name: nameOf(w), w: units(w.w), h: units(w.h) })}
						class={`tile ed-tile${keys ? " sd-tile" : ""}${dial ? " sd-dial" : w.y >= dialTop(page) ? " sd-strip" : ""}${selected.value === w.id ? " sel" : ""}${g && !g.ok ? " bad" : ""}${g ? " moving" : ""}${isShown(w) ? "" : " cond-off"}`}
						style={{ ...place(at), ...(keys ? {} : tileStyle(w)) }}
						onPointerDown={(e) => begin(e, w)}
						onContextMenu={(e) => {
							e.preventDefault();
							e.stopPropagation();
							selected.value = w.id;
							showPanel("right", true);
							if (!dial) menu.value = { x: e.clientX, y: e.clientY, id: w.id };
						}}
						onFocus={() => {
							selected.value = w.id;
							showPanel("right", true);
						}}>
						<div class="ed-inner">{keys ? <KeyShots page={page} w={at} /> : Component ? <Component w={w} /> : <Missing type={w.type} />}</div>
						{!dial && Object.keys(EDGES).map((edge) => <span key={edge} class={`ed-edge ed-${edge}`} onPointerDown={(e) => begin(e, w, edge)} />)}
						{g && (
							<span class="ed-size">
								{units(g.w)} × {units(g.h)}
							</span>
						)}
					</div>
				);
			})}
			{c && landing && (
				<div class={`ed-drop${landing.ok ? "" : " bad"}`} style={place(landing.box)} aria-hidden="true">
					<Icon name={c.icon} size={24} />
				</div>
			)}
			{!page.widgets.some((w) => !isDial(w)) && !c && <p class="ed-blank">{t("editor.this_page_is_empty_pick_an")}</p>}
		</div>
	);
	return (
		<div
			class={`stage${keys ? " sd-stage" : ""}`}
			ref={wrap}
			onPointerDown={(e) => {
				if (e.button !== 2) selected.value = null;
			}}>
			{keys && <DeckLink page={page.id} />}
			{keys && <DeckStatus />}
			{keys && linkInfo.value && marksOf.value === page.id && !Object.keys(marks.value).length && page.widgets.some((w) => !isDial(w)) && (
				<p class="stage-mirror" role="status">
					<Icon name="info" size={16} />
					{t("streamdeck.preview_still", { server: linkInfo.value.server })}
				</p>
			)}
			{lost && (
				<p class="stage-mirror lost" role="status">
					<Icon name="eye-off" size={16} />
					<span>{t("editor.page_on_no_screen")}</span>
					<button type="button" class="btn" onClick={() => mutate((d) => d.profiles?.find((x) => x.id === lost.id)?.pages.push(page.id))}>
						{t("editor.page_add_to_profile", { profile: lost.name })}
					</button>
				</p>
			)}
			{!keys && !!page.left?.length && (
				<p class="stage-mirror" role="status">
					<Icon name="alert" size={16} />
					{t("editor.layout_no_room", { names: page.left.map(nameOf).join(", ") })}
				</p>
			)}
			{!keys && linkInfo.value?.shown && (
				<p class={`stage-mirror${editingServer ? " server" : ""}`} role="status">
					<Icon name={editingServer ? "cloud" : "computer"} size={16} />
					{mirrorNote(linkInfo.value)}
				</p>
			)}
			{!keys && <ScreenPick page={deck.value!.pages.find((p) => p.id === page.id) ?? page} />}
			<div
				class={`hub-frame deck-tint${keys ? " sd-frame" : ""}`}
				data-light={light.value ? "" : undefined}
				style={{ width: `${frame.w * scale}px`, height: `${frame.h * scale}px`, "--accent-raw": accentOf(deck.value!.theme) }}>
				{keys ? (
					<div class="sd" style={{ width: `${frame.w}px`, height: `${frame.h}px`, transform: `scale(${scale})`, "--k": scale }}>
						<div class="sd-keys" style={{ "--cols": page.cols, "--rows": page.rows }} aria-hidden="true">
							{Array.from({ length: page.cols * page.rows }, (_, i) => {
								const dial = i - (dialTop(page) / 2) * page.cols;
								return <i key={i} class={dial < 0 ? "" : dial < (deck.value!.streamdeck?.dials ?? 0) ? "sd-under" : "sd-off"} style={dial < 0 ? blankKey(i) : undefined} />;
							})}
						</div>
						{tiles}
						<KeyPanel page={page} />
					</div>
				) : (
					<div
						class={`hub${backdrop(deck.value!.theme) ? " photo" : ""}${phone ? " phone" : ""}${view ? " page-scrolls" : ""}${bare ? " bare" : ""}${nav.slim ? " slim-nav" : ""}${nav.dots ? " dot-nav" : ""}`}
						data-side={bare ? "bottom" : (nav.side ?? (phone ? "bottom" : "left"))}
						style={{ width: `${frame.w}px`, height: `${frame.h}px`, "--page-w": `${frame.w}px`, "--rail": `${canvas.value?.rail?.size ?? nav.size}px`, transform: `scale(${scale})`, "--k": scale, ...backdrop(deck.value!.theme) }}>
						<StageRail scale={scale} />
						<div class="page">{tiles}</div>
					</div>
				)}
			</div>
			<p class="stage-note">
				{t(keys ? "streamdeck.stage_note" : "editor.drag_an_item_to_move_it")}
				{dialTop(page) < Infinity && ` ${t("streamdeck.stage_note_dials")}`}
			</p>
		</div>
	);
}

const APPEARANCE = new Set([
	"icon",
	"iconOn",
	"iconSize",
	"iconFit",
	"showLabel",
	"bg",
	"bgOn",
	"bgImage",
	"bgDim",
	"opacity",
	"corners",
	"textColor",
	"iconColor",
	"textColorOn",
	"iconColorOn",
	"size",
	"align",
	"direction",
	"showValue",
	"compact",
	"seek",
	"hours",
	"design",
	"textSize",
	"textFit",
	"look",
]);
// What "Use the theme's style" clears: the tile's own colours, transparency and corners.
const OWN_STYLE = ["bg", "bgOn", "opacity", "corners", "textColor", "iconColor", "textColorOn", "iconColorOn"];
const BEHAVIOUR = new Set(["actions", "holdActions", "holdTime", "doubleActions", "confirm", "holdConfirm", "doubleConfirm", "leftActions", "rightActions", "rules", "cycle", "expand", "swipePages"]);
const BUTTON_LOGIC = new Set(["actions", "holdActions", "doubleActions", "confirm", "holdConfirm", "doubleConfirm", "leftActions", "rightActions", "rules", "cycle"]);
const LIT = new Set(["iconOn", "bgOn", "textColorOn", "iconColorOn"]);

const always = (machines: Option[]) => machines.map((m) => ({ ...m, label: t("editor.machine_always", { name: m.label }) }));
// "profile" on a tile is the screen's own computer, whatever its page is pinned to.
const screenAim = (): Option => ({ value: "profile", label: t("editor.machine_each_screen"), icon: "monitor", hint: t("editor.machine_each_screen_hint") });

function Section({ title, children, closed }: { title: string; children: any; closed?: boolean }) {
	return (
		<details class="section" open={!closed}>
			<summary>
				{title}
				<Icon name="chevron-down" size={14} />
			</summary>
			<div class="section-body">{children}</div>
		</details>
	);
}

function Stepper({
	label,
	value,
	min,
	max,
	text,
	step = 1,
	onChange,
}: {
	label: string;
	value: number;
	min: number;
	max: number;
	text?: string;
	step?: number;
	onChange: (v: number) => void;
}) {
	return (
		<div class="stepper">
			<span class="label">{label}</span>
			<button type="button" class="mini" aria-label={t("editor.decrease_label", { label })} disabled={value - step < min} onClick={() => onChange(value - step)}>
				<Icon name="minus" size={14} />
			</button>
			<output>{text ?? units(value)}</output>
			<button type="button" class="mini" aria-label={t("editor.increase_label", { label })} disabled={value + step > max} onClick={() => onChange(value + step)}>
				<Icon name="plus" size={14} />
			</button>
		</div>
	);
}

function DialPanel({ w }: { w: Widget }) {
	const meta = allWidgets().find((m) => m.type === "dial")!;
	const mode = w.mode ?? "follow";
	const patch = (p: Partial<Widget>) => patchWidget(w.id, p);
	return (
		<>
			<header class="insp-head">
				<span class="lib-icon">
					<Icon name={meta.icon} size={20} />
				</span>
				<span class="lib-text">
					<span>{t("streamdeck.dial_n", { n: w.x / 2 + 1 })}</span>
					<span class="lib-hint">{t("streamdeck.title")}</span>
				</span>
				{mode !== "follow" && (
					<button type="button" class="mini danger" title={t("streamdeck.dial_reset")} aria-label={t("streamdeck.dial_reset")} onClick={() => removeWidget(w.id)}>
						<Icon name="refresh" size={16} />
					</button>
				)}
			</header>
			<Section title={t("streamdeck.dial_this_page")}>
				<Fields fields={meta.fields} values={w} onChange={patch} />
				<span class="hint">{t(`streamdeck.dial_hint_${mode}`)}</span>
			</Section>
			{mode === "actions" && (
				<Section title={t("editor.behavior")}>
					<Gestures w={w} onChange={patch} />
				</Section>
			)}
		</>
	);
}

function StackChildren({ page, stack }: { page: Page; stack: Widget }) {
	const kids: Widget[] = stack.children ?? [];
	const fromPage = page.widgets.filter((x) => x.id !== stack.id && x.type !== "stack" && !isDial(x));
	const types = allWidgets().filter((m) => m.type !== "stack" && m.type !== "dial");
	const row = (c: Widget, i: number) => {
		const name = nameOf(c);
		const when = c.showWhen ? condsText([c.showWhen]) || (c.showWhen.conds?.length ? t("logic.condition_to_pick") : "") : "";
		return (
			<li key={c.id} class="stack-row">
				<button type="button" class="pickrow" onClick={() => (selected.value = c.id)}>
					<span class="app-badge">
						<Icon name={c.icon || allWidgets().find((m) => m.type === c.type)?.icon || "grid"} size={16} />
					</span>
					<span class="picker-text">
						<span>{name}</span>
						<span class="picker-sub">{t(when ? "editor.stack_when" : "editor.stack_always", { path: when })}</span>
					</span>
				</button>
				<button
					type="button"
					class="mini"
					aria-label={t("editor.stack_up", { name })}
					title={t("editor.stack_up", { name })}
					disabled={i === 0}
					onClick={() => moveInStack(stack.id, c.id, -1)}>
					<Icon name="chevron-up" size={16} />
				</button>
				<button
					type="button"
					class="mini"
					aria-label={t("editor.stack_down", { name })}
					title={t("editor.stack_down", { name })}
					disabled={i === kids.length - 1}
					onClick={() => moveInStack(stack.id, c.id, 1)}>
					<Icon name="chevron-down" size={16} />
				</button>
				<button
					type="button"
					class="mini danger"
					aria-label={t("editor.stack_remove", { name })}
					title={t("editor.stack_remove", { name })}
					onClick={() => removeWidget(c.id)}>
					<Icon name="trash" size={16} />
				</button>
			</li>
		);
	};
	return (
		<Section title={t("editor.stack_widgets")}>
			{kids.length ? <ul class="stack-list">{kids.map(row)}</ul> : <p class="hint">{t("editor.stack_none_yet")}</p>}
			<Select
				adder
				label={t("editor.stack_add")}
				placeholder={t("editor.stack_add")}
				value=""
				onChange={(v) => addToStack(stack.id, v)}
				options={[
					...fromPage.map((x) => ({ value: x.id, label: nameOf(x), icon: x.icon || types.find((m) => m.type === x.type)?.icon, group: t("editor.stack_from_page") })),
					...types.map((m) => ({ value: `new:${m.type}`, label: m.label, icon: m.icon, group: t("editor.stack_new_widget") })),
				]}
			/>
			<span class="hint">{t(stack.mode === "first" ? "editor.stack_order_first" : "editor.stack_order")}</span>
		</Section>
	);
}

/** The settings of a widget that are not about its place, in their order. */
function fieldsOf(w: Widget, keys = false): Field[] {
	return [
		...(allWidgets().find((m) => m.type === w.type)?.fields ?? []),
		...(w.type === "text" || (keys && w.type !== "button") ? [] : [TEXT_SIZE]),
		...(keys ? [] : [TEXT_FIT]),
		BACKGROUND,
		...TILE_STYLE,
		...INK,
		...(["gallery", "video", "web", "html"].includes(w.type) ? [] : BACKGROUND_PHOTO),
	];
}

/** What the selected widgets can all look like, changed on every one of them. It shows the values of the last one taken. */
function SharedLook({ page, last }: { page: Page; last: Widget }) {
	const all = pickedTiles(page);
	if (!all.length) return null;
	const shown = all.find((w) => w === last || (last.children as Widget[] | undefined)?.includes(w)) ?? all[0];
	const same = (f: Field) => JSON.stringify([f.key, f.kind, f.choices]);
	const others = [...new Map(all.map((w) => [w.type, w])).values()].map((w) => new Set(fieldsOf(w).map(same)));
	const fields = fieldsOf(shown).filter((f) => APPEARANCE.has(f.key) && !LIT.has(f.key) && others.every((had) => had.has(same(f))));
	return (
		<Section title={t("editor.appearance")}>
			<span class="hint">{t("desktop.many_look")}</span>
			<Fields key={shown.id} fields={fields} values={shown} onChange={patchPicked} />
			{all.some((w) => OWN_STYLE.some((k) => w[k] !== undefined && w[k] !== "")) && (
				<button type="button" class="btn small tile-style-reset" onClick={() => patchPicked(Object.fromEntries(OWN_STYLE.map((k) => [k, undefined])))}>
					<Icon name="palette" size={14} />
					{t("editor.style_reset")}
				</button>
			)}
		</Section>
	);
}

function WidgetPanel({ page, w }: { page: Page; w: Widget }) {
	const [setup, setSetup] = useState(false);
	const meta = allWidgets().find((m) => m.type === w.type);
	const stack = stackOf(deck.value!, w.id);
	const isStack = w.type === "stack";
	useEffect(() => {
		editedChild.value = stack ? w.id : null;
		return () => void (editedChild.value = null);
	}, [w.id, stack?.id]);
	const keys = isKeys(page),
		desk = isDesktop(page);
	const styled = keys && !["button", "slider", "dial"].includes(w.type) && levelOf(w.type) !== "static";
	const all: Field[] = [
		...fieldsOf(w, keys),
		...(styled
			? [
					{
						key: "look",
						label: t("streamdeck.look"),
						kind: "select",
						help: t("streamdeck.look_help"),
						choices: [
							["", t("streamdeck.look_clear")],
							["styled", t("streamdeck.look_styled")],
						],
					} as Field,
				]
			: []),
	];
	const fields = isStack ? (meta?.fields ?? []) : all;
	const owner = plugins.value.find((p) => p.id === extensionOf(w));
	const shared = relayedOf(owner);
	const offered = shared?.machines ?? [];
	const machines =
		keys || isStack ? [] : shared ? always(machineOptions(offered)) : [...(page.machine || w.machine === "profile" ? [screenAim()] : []), ...always(machineOptions())];
	const pageAim = !page.machine ? t("editor.machine_screen_short") : machines.some((m) => m.value === page.machine) ? machineName(page.machine) : undefined;
	// A relayed extension runs only on a PC that shares it (machineFor): the choice to follow the page says where that lands.
	const follow: Option =
		!shared || pageAim
			? { value: "", label: t("editor.machine_like_page", { name: pageAim ?? t("editor.machine_screen_short") }) }
			: page.machine?.startsWith("pc:")
				? {
						value: "",
						label: t("editor.machine_like_page", { name: machineName(page.machine) }),
						hint: t("editor.machine_lacks", { name: machineName(page.machine), ext: shared.name }),
					}
				: offered.length === 1
					? { value: "", label: t("editor.machine_auto", { name: machineName(offered[0]) }) }
					: { value: "", label: t("editor.machine_choose"), hint: t("editor.machine_several", { list: machineList(offered) }) };
	const aim = (v: string) => {
		const others = aimTile(w.id, v || undefined);
		if (others) say(t(others === 1 ? "editor.machine_aligned_one" : "editor.machine_aligned", { n: others, name: shared!.name }));
	};
	// The PC's extension settings mean nothing for a tile of the server's pages, so they stay in the server's Extensions dialog.
	const own = owner && !editingServer ? owner : undefined;
	const gaps = own?.enabled ? missingFields(own, w.type) : [];
	const needs = own?.widgets.find((x) => x.type === w.type)?.needs;
	const needed = own?.enabled ? (own.settings ?? []).filter((f) => gaps.includes(f) || (needs ? needs.includes(f.key) : f.required)) : [];
	const extKeys = (own?.settings ?? []).filter((f) => f.quick || needed.includes(f) || (needed.length > 0 && f.setup)).map((f) => f.key);
	const urgent = useRef(false);
	if (gaps.length) urgent.current = true;
	const extSection = own && extKeys.length > 0 && (
		<Section title={t("editor.name_settings", { name: own.name })} closed={!urgent.current && !own.settings!.some((f) => f.quick)}>
			{gaps.length > 0 && (
				<p class={own.setup_help ? "hint" : "hint warn"} role="status">
					{own.setup_help || t("editor.ext_settings_needed")}
				</p>
			)}
			<QuickSettings p={own} only={extKeys} />
			<span class="hint">{t("editor.these_settings_apply_to_the_whole")}</span>
		</Section>
	);
	const media = meta?.lyrics && !editingServer ? plugins.value.find((p) => p.id === "media" && p.enabled) : undefined;
	const timing = media && (
		<Section title={t("editor.lyrics_timing")}>
			<QuickSettings p={media} only={["lead"]} />
			<span class="hint">{t("editor.lyrics_timing_shared")}</span>
		</Section>
	);
	const needsSetup = owner && (!owner.enabled || (!extKeys.length && missingFields(owner, w.type).length > 0));
	const cpuSetup = cpuTemperatureSetup(w, platformOf(w.machine || page.machine));
	const actionId = w.actions?.[0]?.do;
	const groups: [string, Field[]][] = [
		[t("editor.content"), fields.filter((f) => !APPEARANCE.has(f.key) && !BEHAVIOUR.has(f.key))],
		[t("editor.behavior"), fields.filter((f) => BEHAVIOUR.has(f.key) && !(w.type === "button" && (BUTTON_LOGIC.has(f.key) || f.key === "holdTime")))],
		[t("editor.appearance"), fields.filter((f) => APPEARANCE.has(f.key) && !(w.type === "button" && LIT.has(f.key)))],
	];
	const lit = w.type === "button" && (actionMeta.value.get(actionId)?.active || w.iconOn || w.bgOn || w.textColorOn || w.iconColorOn);
	const what =
		w.type === "button" ? (actionLabels.value.get(actionId) ?? actionMeta.value.get(actionId)?.label ?? t("editor.button")) : (meta?.label ?? t("editor.extension_turned_off"));
	const tryBox = (patch: Partial<Widget>) => {
		const box = { x: w.x, y: w.y, w: w.w, h: w.h, ...patch };
		if (fits(page, box, w.id)) placeWidget(w.id, patch);
		else say(t("editor.not_enough_room_there"));
	};
	return (
		<>
			<header class="insp-head">
				{stack && (
					<button type="button" class="mini" title={t("editor.stack_back")} aria-label={t("editor.stack_back")} onClick={() => (selected.value = stack.id)}>
						<Icon name="chevron-left" size={16} />
					</button>
				)}
				<span class="lib-icon">
					<Icon name={w.icon || meta?.icon || "alert"} size={20} />
				</span>
				<span class="lib-text">
					<span>{nameOf(w)}</span>
					{what !== nameOf(w) && <span class="lib-hint">{what}</span>}
				</span>
				{!stack && !keys && !isStack && !isDial(w) && (
					<button type="button" class="mini" title={t("editor.stack_make_hint")} aria-label={t("editor.stack_make")} onClick={() => makeStack(w.id)}>
						<Icon name="layers" size={16} />
					</button>
				)}
				{!stack && (
					<button type="button" class="mini" title={t("editor.duplicate_ctrl_d")} aria-label={t("editor.duplicate")} onClick={() => duplicateWidget(w.id)}>
						<Icon name="copy" size={16} />
					</button>
				)}
				<button type="button" class="mini danger" title={t("editor.delete_del")} aria-label={t("editor.delete")} onClick={() => removeWidget(w.id)}>
					<Icon name="trash" size={16} />
				</button>
			</header>
			{keys && levelOf(w.type) !== "full" && (
				<p class="hint sd-note">
					<Icon name="info" size={16} />
					<span>{noteOf(w.type)}</span>
				</p>
			)}
			{w.y >= dialTop(page) && (
				<p class="hint sd-note">
					<Icon name="info" size={16} />
					<span>{t("streamdeck.note_dial")}</span>
				</p>
			)}
			<SharedNotice w={w} onChange={(patch) => patchWidget(w.id, patch)} />
			<NeedsNotice w={w} machine={page.machine} onChange={(patch) => patchWidget(w.id, patch)} />
			{meta?.note && (
				<p class="hint sd-note">
					<Icon name="info" size={16} />
					<span>{meta.note}</span>
				</p>
			)}
			{cpuSetup && (
				<div class="sd-note insp-cpu-source">
					<Icon name="info" size={16} />
					<div>
						<strong>{t("hub.cpu_temperature_source")}</strong>
						<p>{cpuSetup.hint}</p>
					</div>
				</div>
			)}
			{needsSetup && owner && (
				<Section title={t("editor.widget_setup_required")}>
					<button type="button" class="btn" onClick={() => setSetup(true)}>
						{t("setup.configure_apps")}
					</button>
					{setup && <WidgetSetup key={owner.id} plugin={owner} type={w.type} close={() => setSetup(false)} done={() => {}} />}
				</Section>
			)}
			{urgent.current && extSection}
			{isStack && <StackChildren page={page} stack={w} />}
			{groups.map(([title, list], i) =>
				w.type === "button" && i === 1 ? (
					<>
						<Section key={title} title={title}>
							<Gestures
								w={w}
								onChange={(patch) => patchWidget(w.id, patch)}
								hold={<Fields fields={fields.filter((f) => f.key === "holdTime")} values={w} onChange={(patch) => patchWidget(w.id, patch)} />}
								confirms={fields}
							/>
							{list.length > 0 && <Fields fields={list} values={w} onChange={(patch) => patchWidget(w.id, patch)} />}
						</Section>
						<Section key="states" title={t("hub.states")} closed={!w.rules?.length && !w.iconOn && !w.bgOn && !w.textColorOn && !w.iconColorOn}>
							{lit && (
								<div class="state ed-lit">
									<span class="state-name">{t("editor.state_lit")}</span>
									<span class="hint">{t("editor.state_lit_hint", { action: what })}</span>
									<Fields
										fields={fields
											.filter((f) => LIT.has(f.key))
											.map((f) => ({ ...f, label: { iconOn: t("editor.icon"), bgOn: BACKGROUND.label, textColorOn: t("editor.text_color"), iconColorOn: t("editor.icon_color") }[f.key]! }))}
										values={w}
										onChange={(patch) => patchWidget(w.id, patch)}
									/>
								</div>
							)}
							<States w={w} onChange={(patch) => patchWidget(w.id, patch)} />
						</Section>
					</>
				) : (
					<Fragment key={title}>
						{i === 1 && timing}
						{visibleFields(list, w).length > 0 && (
							<Section title={title}>
								<Fields fields={list} values={w} onChange={(patch) => patchWidget(w.id, patch)} />
								{i === 2 && OWN_STYLE.some((k) => w[k] !== undefined && w[k] !== "") && (
									<button type="button" class="btn small tile-style-reset" onClick={() => patchWidget(w.id, Object.fromEntries(OWN_STYLE.map((k) => [k, undefined])))}>
										<Icon name="palette" size={14} />
										{t("editor.style_reset")}
									</button>
								)}
							</Section>
						)}
					</Fragment>
				)
			)}
			{!urgent.current && extSection}
			{machines.length > 0 && (
				<Section title={t("editor.machine")} closed={!w.machine && !shared}>
					<Select label={t("editor.machine")} value={w.machine ?? ""} options={[follow, ...machines]} onChange={aim} />
					<span class="hint">{shared ? t("editor.machine_shared_hint", { name: shared.name, list: machineList(offered) }) : t("editor.machine_tile_hint")}</span>
					{(w.machine === "profile" || (!w.machine && !page.machine)) && !shared && <span class="hint">{autoLine()}</span>}
				</Section>
			)}
			<Section title={t("editor.conditional_display")} closed={!(w.showWhen?.path || w.showWhen?.conds?.length || w.giveTo)}>
				<Fields fields={stack || page.target ? [SHOW_WHEN] : [SHOW_WHEN, translateField(GIVE_TO)]} values={w} onChange={(patch) => patchWidget(w.id, patch)} />
				<span class="hint">{t(stack ? "editor.stack_child_condition" : "logic.when_its_hidden_on_the_hub")}</span>
			</Section>
			{!keys && !isStack && (
				<Section title={t("editor.conditional_appearance")} closed={!w.looks?.length}>
					<Looks w={w} onChange={(patch) => patchWidget(w.id, patch)} />
				</Section>
			)}
			{blockOf(page, w).length > 1 && <BlockPanel page={page} w={w} />}
			{!stack && (
				<Section title={t("editor.size_and_position")} closed>
					<span class="chips">
						{SIZES.filter(([sw, sh]) => !keys || (sw % 2 === 0 && sh % 2 === 0)).map(([sw, sh]) => {
							const [bw, bh] = desk ? [inPixels(sw), inPixels(sh)] : [sw, sh];
							const box = desk ? inside({ x: w.x, y: w.y, w: bw, h: bh }, page.monitor!.w, page.monitor!.h) : { w: bw, h: bh };
							return (
								<button type="button" key={`${sw}-${sh}`} class={`chip${w.w === bw && w.h === bh ? " on" : ""}`} onClick={() => tryBox(box)}>
									{units(sw)} × {units(sh)}
								</button>
							);
						})}
					</span>
					{desk ? <PixelBox page={page} w={w} /> : <div class="steppers">
						<Stepper label={t("editor.width")} value={w.w} min={stepOf(page)} max={page.cols * 2 - w.x} step={stepOf(page)} onChange={(v) => tryBox({ w: v })} />
						<Stepper label={t("editor.height")} value={w.h} min={stepOf(page)} max={page.rows * 2 - w.y} step={stepOf(page)} onChange={(v) => tryBox({ h: v })} />
						<Stepper label={t("editor.column")} value={w.x} min={0} max={page.cols * 2 - w.w} step={stepOf(page)} onChange={(v) => tryBox({ x: v })} />
						<Stepper label={t("editor.row")} value={w.y} min={0} max={page.rows * 2 - w.h} step={stepOf(page)} onChange={(v) => tryBox({ y: v })} />
					</div>}
					<span class="hint">{t(desk ? "desktop.size_help" : "editor.the_unit_is_one_button_0")}</span>
				</Section>
			)}
		</>
	);
}

const SHORTCUTS = { duplicate: "Ctrl+D", copy: "Ctrl+C", paste: "Ctrl+V" };

function TileMenu({ at }: { at: { x: number; y: number; id?: string; page?: number; order?: number[] } }) {
	const el = useRef<HTMLDivElement>(null);
	const pages = deck.value!.pages;
	const close = () => (menu.value = null);
	const [confirm, setConfirm] = useState(false);
	useLayoutEffect(() => {
		setConfirm(false);
		const pop = el.current!;
		pop.showPopover();
		const r = pop.getBoundingClientRect();
		pop.style.left = `${Math.max(8, Math.min(at.x, innerWidth - r.width - 8))}px`;
		pop.style.top = `${Math.max(8, Math.min(at.y, innerHeight - r.height - 8))}px`;
		pop.querySelector("button")?.focus();
		window.addEventListener("scroll", close, true);
		window.addEventListener("wheel", close, true);
		window.addEventListener("resize", close);
		return () => {
			window.removeEventListener("scroll", close, true);
			window.removeEventListener("wheel", close, true);
			window.removeEventListener("resize", close);
		};
	}, [at]);
	const item = (icon: string, label: string, run: () => void, keys?: string, off?: boolean) => (
		<button
			type="button"
			role="menuitem"
			class="select-opt"
			disabled={off}
			onClick={() => {
				close();
				run();
			}}>
			<Icon name={icon} size={16} />
			<span class="select-text">{label}</span>
			{keys && <span class="select-hint">{keys}</span>}
		</button>
	);
	const id = at.id;
	const one = id && picked.value.includes(id) ? undefined : id;
	const p = at.page;
	const same = pages.filter((x) => p !== undefined && x.target === pages[p]?.target);
	const order = at.order ?? pages.flatMap((x, i) => (same.includes(x) ? [i] : []));
	const spot = p === undefined ? -1 : order.indexOf(p);
	const shift = (by: number) => p !== undefined && movePage(p, order[spot + by] - p);
	return (
		<div
			ref={el}
			popover="auto"
			role="menu"
			class="select-pop tile-menu"
			aria-label={t(p === undefined ? "editor.widget_menu" : "editor.page_menu")}
			onToggle={(e) => {
				if (e.newState === "closed") close();
			}}
			onContextMenu={(e) => e.preventDefault()}
			onKeyDown={(e) => {
				const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
				if (!step) return;
				e.preventDefault();
				const all = Array.from(el.current!.querySelectorAll<HTMLButtonElement>("button:not(:disabled)"));
				all[(all.indexOf(document.activeElement as HTMLButtonElement) + step + all.length) % all.length]?.focus();
			}}>
			{p !== undefined && (
				<>
					{item("chevron-left", t("editor.move_left"), () => shift(-1), undefined, spot <= 0)}
					{item("chevron-right", t("editor.move_right"), () => shift(1), undefined, spot < 0 || spot === order.length - 1)}
					{item("copy", t("editor.duplicate"), () => duplicatePage(p))}
					<hr />
					<button
						type="button"
						role="menuitem"
						class={`select-opt${confirm ? " danger" : ""}`}
						disabled={!pages[p]?.target && same.length < 2}
						onClick={() => {
							if (!confirm) return setConfirm(true);
							close();
							removePage(p);
						}}>
						<Icon name="trash" size={16} />
						<span class="select-text">{confirm ? t("editor.confirm_q") : t("editor.delete_page")}</span>
					</button>
				</>
			)}
			{id && item("copy", t("editor.duplicate"), () => duplicateWidget(id), SHORTCUTS.duplicate)}
			{one && item("note", t("access.copy"), () => copyWidget(one), SHORTCUTS.copy)}
			{one && item("api", t("editor.widget_code_copy"), () => void copyWidgetCode(one, nameOf(findWidget(deck.value!, one)!)))}
			{p === undefined && !id && item("download", t("editor.paste"), pasteWidget, SHORTCUTS.paste, !copied.value)}
			{p === undefined && !id && item("api", t("editor.widget_code_paste"), () => (pasteCode.value = { screen: { x: at.x, y: at.y } }))}
			{one && pages.filter(onSurface).length > 1 && <p class="select-group">{t("editor.move_to_page")}</p>}
			{one && pages.map((p, i) => i !== pageIndex.value && onSurface(p) && item(p.icon, p.name, () => moveWidget(one, i)))}
			{id && <hr />}
			{id && item("trash", t("editor.delete"), () => removeWidget(id), t("editor.key_del"))}
		</div>
	);
}

function PagePanel({ page }: { page: Page }) {
	const index = pageIndex.value;
	const count = deck.value!.pages.filter((p) => p.target === page.target).length;
	const [confirm, setConfirm] = useState(false);
	useEffect(() => setConfirm(false), [page.id]);
	const set = (patch: Partial<Page>) => mutate((d) => Object.assign(d.pages[index], patch));
	// Tiles of a relayed extension that followed the page keep the machine they had when the new one doesn't share it.
	const aimPage = (machine?: string) =>
		mutate((d) => {
			const p = d.pages[index];
			for (const w of tilesOf(p)) {
				const pid = extensionOf(w);
				if (w.machine || !relayedMachines(pid)) continue;
				const was = machineFor(pid, w, p);
				if (was && was !== machineFor(pid, w, { machine })) w.machine = was;
			}
			p.machine = machine;
		});
	const machines = page.target ? [] : always(machineOptions());
	const pinned = page.machine && page.machine !== "profile" ? page.machine : "";
	const resize = (patch: { cols?: number; rows?: number }) => {
		const next = { cols: page.cols, rows: page.rows, ...patch };
		if (page.widgets.some((w) => w.x + w.w > next.cols * 2 || w.y + w.h > next.rows * 2)) return say(t("editor.some_items_wouldnt_fit_move_them"));
		arrangePage((p) => Object.assign(p, next));
	};
	const scrolls = !!page.view;
	// Turned on, the page shows as it was, with room to add under it. Turned off, the empty rows under the last item go.
	const letScroll = (on: boolean) => {
		const used = Math.max(2, page.view ?? 0, ...page.widgets.map((w) => Math.ceil((w.y + w.h) / 2)));
		arrangePage((p) => Object.assign(p, on ? { view: page.rows, rows: page.rows + Math.ceil(page.rows / 2) } : { view: undefined, rows: Math.min(used, page.rows) }));
	};
	return (
		<>
			<header class="insp-head">
				<span class="lib-icon">
					<Icon name={page.icon} size={20} />
				</span>
				<span class="lib-text">
					<span>{page.name}</span>
					<span class="lib-hint">
						{page.widgets.length > 1 ? t("editor.page_n_items", { n: page.widgets.length }) : t("editor.page_n_item", { n: page.widgets.length })}
					</span>
				</span>
			</header>
			<Section title={t("editor.page")}>
				<Fields
					fields={[
						{ key: "name", label: t("editor.name"), kind: "text" },
						...(page.target ? [] : [{ key: "icon", label: t("editor.icon_in_the_side_rail"), kind: "icon" }]),
					]}
					values={page}
					onChange={set}
				/>
				<div class="row wrap">
					<button type="button" class="btn danger" disabled={!page.target && count < 2} onClick={() => (confirm ? removePage(index) : setConfirm(true))}>
						<Icon name="trash" size={14} />
						{confirm ? t("editor.confirm") : t("editor.delete_page")}
					</button>
				</div>
			</Section>
			{page.target ? (
				<DeckPanel />
			) : (
				<Section title={t("editor.grid")}>
					<div class="steppers">
						<Stepper label={t("editor.columns")} value={page.cols} min={2} max={12} text={String(page.cols)} onChange={(v) => resize({ cols: v })} />
						<Stepper label={t("editor.rows")} value={page.rows} min={2} max={scrolls ? 40 : 12} text={String(page.rows)} onChange={(v) => resize({ rows: v })} />
						{scrolls && (
							<Stepper label={t("editor.rows_at_once")} value={page.view!} min={2} max={12} text={String(page.view)} onChange={(v) => arrangePage((p) => void (p.view = v))} />
						)}
					</div>
					<span class="hint">{t("editor.how_many_buttons_fit_across_and")}</span>
					<label class="row">
						<Switch label={t("editor.page_scrolls")} checked={scrolls} onChange={letScroll} />
						<span>{t("editor.page_scrolls")}</span>
					</label>
					<span class="hint">{t(scrolls ? "editor.page_scrolls_on" : "editor.page_scrolls_off")}</span>
				</Section>
			)}
			{machines.length > 0 && (
				<Section title={t("editor.machine")} closed={!pinned}>
					<Select label={t("editor.machine")} value={pinned} options={[{ ...screenAim(), value: "" }, ...machines]} onChange={(v) => aimPage(v || undefined)} />
					{!pinned && <span class="hint">{autoLine()}</span>}
					<span class="hint">{t("editor.machine_page_help")}</span>
				</Section>
			)}
			<p class="empty">{t("editor.click_an_item_in_the_preview")}</p>
		</>
	);
}

function mirrorNote(link: LinkInfo) {
	const side = editingServer ? "server" : "pc";
	if (editingServer && link.status !== "online") return t("hosting.editing_server_offline", { server: link.server });
	if (autoLine() === t("access.machine_no_screen")) return t(`hosting.editing_${side}_note_empty`, { server: link.server });
	const odd = Object.values(link.screens).filter((p) => p !== link.pages).length;
	const key = link.pages === side ? (odd ? "except" : "all") : odd ? "some" : "none";
	return t(`hosting.editing_${side}_note_${key}${odd === 1 ? "_one" : ""}`, { server: link.server, n: odd });
}

function EditingWhere() {
	const link = linkInfo.value!;
	const go = (server: boolean) => {
		const url = new URL(location.href);
		url.searchParams.set("deck", server ? "server" : "pc");
		url.searchParams.delete("surface");
		location.assign(url.toString());
	};
	const busy = saving.value === "saving";
	return (
		<span class="segmented ed-where" role="group" aria-label={t("hosting.editing_where")}>
			<button
				type="button"
				class={editingServer ? "" : "on"}
				aria-pressed={!editingServer}
				disabled={busy}
				title={t("hosting.edit_this_pc")}
				onClick={() => editingServer && go(false)}>
				<Icon name="computer" size={16} />
				<span>{t("hosting.edit_this_pc")}</span>
			</button>
			<button type="button" class={editingServer ? "on" : ""} aria-pressed={editingServer} disabled={busy} title={link.server} onClick={() => !editingServer && go(true)}>
				<Icon name="cloud" size={16} />
				<span>{link.server}</span>
				<span class={`ed-where-dot${link.status === "online" ? " on" : ""}`} aria-hidden="true" />
			</button>
		</span>
	);
}

const rowProfile = signal("");

function PageRow({ onCatalogue }: { onCatalogue: () => void }) {
	const d = deck.value!;
	const keys = surface.value === "streamdeck";
	const all = d.pages.map((p, i) => ({ p, i })).filter(({ p }) => onSurface(p));
	const here = currentPage();
	const profiles = keys ? [] : (d.profiles ?? []).filter((x) => all.some(({ p }) => x.pages.includes(p.id)));
	const picked = profiles.find((x) => x.id === rowProfile.value);
	const profile = picked && here && picked.pages.includes(here.id) ? picked : undefined;
	const tabs = profile ? all.filter(({ p }) => profile.pages.includes(p.id)) : all;
	const remember = (id: string) => (rowProfile.value = id);
	useEffect(() => {
		if (rowProfile.value && !profile) remember("");
	}, [profile?.id, here?.id]);
	const choose = (id: string) => {
		const next = profiles.find((x) => x.id === id);
		const first = next && !next.pages.includes(here?.id ?? "") && (all.find(({ p }) => p.id === next.defaultPage) ?? all.find(({ p }) => next.pages.includes(p.id)));
		if (first) {
			pageIndex.value = first.i;
			selected.value = null;
		}
		remember(id);
	};
	const go = (i: number) => {
		pageIndex.value = i;
		selected.value = null;
	};

	const strip = useRef<HTMLElement>(null);
	const fade = () => {
		const el = strip.current;
		if (!el) return;
		el.classList.toggle("more-left", el.scrollLeft > 1);
		el.classList.toggle("more-right", el.scrollLeft + el.clientWidth < el.scrollWidth - 1);
	};
	useEffect(() => {
		const el = strip.current;
		if (!el) return;
		el.querySelector(".pagetab.on")?.scrollIntoView({ block: "nearest", inline: "nearest" });
		fade();
		const observer = new ResizeObserver(fade);
		observer.observe(el);
		return () => observer.disconnect();
	}, [here?.id, tabs.length, panels.value, surface.value]);

	const grab = (e: PointerEvent, from: number) => {
		if (strip.current) sortPages(e, strip.current, ".pagetab", from, tabs.map((x) => x.i));
	};

	const blank: MenuItem = { icon: "plus", label: t("streamdeck.blank_page"), run: () => addPage(undefined, profile?.id) };
	const more: MenuItem[] = keys
		? presets.value.map((x) => ({ icon: x.icon, label: x.name, run: () => void firstPage(x.id, d.streamdeck) }))
		: [{ icon: "sparkle", label: t("editor.catalogue_open"), run: onCatalogue }];
	const every = d.profiles ?? [];
	const jump: Option[] = all.map(({ p }) => {
		const owners = every.filter((x) => x.pages.includes(p.id)).map((x) => x.name);
		return {
			value: p.id,
			label: p.name,
			icon: p.icon,
			full: t("editor.pages_n", { n: all.length }),
			sub: keys || !every.length ? undefined : owners.length ? owners.join(", ") : t("editor.page_in_no_profile"),
		};
	});
	return (
		<div class="ed-pages">
			{profiles.length > 0 && (
				<div class={`ed-pages-profile${profile ? " on" : ""}`}>
					<Select
						label={t("editor.profile_filter")}
						title={t("editor.profile_filter")}
						value={profile?.id ?? ""}
						onChange={choose}
						options={[
							{ value: "", label: t("hub.all_pages"), icon: "layers", hint: String(all.length) },
							...profiles.map((x) => ({
								value: x.id,
								label: x.name,
								icon: x.icon || "layers",
								group: t("profiles.profiles"),
								hint: String(all.filter(({ p }) => x.pages.includes(p.id)).length),
							})),
						]}
					/>
				</div>
			)}
			<nav
				class="pagetabs"
				ref={strip}
				aria-label={t("editor.pages")}
				onScroll={fade}
				onWheel={(e) => {
					if (!e.deltaX) e.currentTarget.scrollLeft += e.deltaY;
				}}>
				{tabs.map(({ p, i }, n) => (
					<button
						type="button"
						key={p.id}
						aria-current={i === pageIndex.value ? "page" : undefined}
						class={`pagetab${i === pageIndex.value ? " on" : ""}`}
						onPointerDown={(e) => grab(e, n)}
						onClick={() => go(i)}
						onContextMenu={(e) => {
							e.preventDefault();
							go(i);
							const r = e.currentTarget.getBoundingClientRect();
							menu.value = { x: e.clientX || r.left, y: e.clientY || r.bottom, page: i, order: tabs.map((x) => x.i) };
						}}>
						<Icon name={p.icon} size={16} />
						<span>{p.name}</span>
					</button>
				))}
			</nav>
			{all.length > 1 && (
				<div class="ed-pages-all">
					<Select
						label={t("editor.go_to_page")}
						title={t("editor.go_to_page")}
						value={here?.id ?? ""}
						options={jump}
						search
						icon="list"
						onChange={(id) => {
							const to = all.find(({ p }) => p.id === id);
							if (to) go(to.i);
						}}
					/>
				</div>
			)}
			{more.length ? (
				<Menu class="ed-new-page" label={t("editor.new_page")} icon="plus" items={[blank, ...more]} />
			) : (
				<button type="button" class="btn ed-new-page" aria-label={t("editor.new_page")} title={t("editor.new_page")} onClick={blank.run}>
					<Icon name="plus" size={16} />
				</button>
			)}
		</div>
	);
}

const OPEN = { screens: openScreens, streamdeck: openStreamDeck, desktop: openDesktop };

export function Editor() {
	const [catalogueOpen, setCatalogueOpen] = useState(false);
	const [panelWidths, setPanelWidths] = useState(readPanelWidths);
	const resizePanel = (side: Side, width: number) => {
		const max = Math.min(800, window.innerWidth < 1180 ? Math.max(0, window.innerWidth - 40) : (window.innerWidth - 280) / 2);
		setPanelWidths((previous) => {
			const next = { ...previous, [side]: Math.round(Math.min(max, Math.max(Math.min(220, max), width))) };
			try {
				localStorage.setItem(PANEL_WIDTHS, JSON.stringify(next));
			} catch {
				/* Storage may be unavailable. */
			}
			return next;
		});
	};
	const d = deck.value;
	useTheme(d, editorColor(accentOf(d?.theme), asLook(d?.theme.look)?.editor));
	const install = storeSlug.value;
	useEffect(() => {
		const media = matchMedia("(max-width: 1179px)");
		let desktopPanels = media.matches ? null : { ...panels.peek() };
		const onChange = (event: MediaQueryListEvent) => {
			if (event.matches) {
				desktopPanels = { ...panels.peek() };
				if (panels.peek().left && panels.peek().right) panels.value = { left: true, right: false };
			} else {
				if (!desktopPanels) {
					try {
						const saved = JSON.parse(localStorage.getItem("dashhub.editor.panels") ?? "{}");
						desktopPanels = { left: saved.left !== false, right: saved.right !== false };
					} catch {
						desktopPanels = { left: true, right: true };
					}
				}
				panels.value = desktopPanels;
			}
		};
		media.addEventListener("change", onChange);
		return () => media.removeEventListener("change", onChange);
	}, []);
	useEffect(() => {
		if (location.hash === "#profiles") studioStart.tab = "profiles";
		if (location.hash === "#automations" || location.hash === "#profiles") dialog.value = "automations";
		if (!install) return;
		history.replaceState(null, "", location.pathname);
		openDialog("plugins");
	}, []);
	useEffect(() => {
		const onHash = () => {
			if (location.hash !== "#feedback") return;
			history.replaceState(null, "", location.pathname + location.search);
			settingsJump.value = { tab: "suggest", id: "" };
			inboxAsked.value = true;
			openDialog("settings");
		};
		onHash();
		addEventListener("hashchange", onHash);
		return () => removeEventListener("hashchange", onHash);
	}, []);
	useEffect(() => {
		const onKey = (e: KeyboardEvent) => {
			const el = e.target as HTMLElement;
			const key = e.key.toLowerCase();
			if ((e.ctrlKey || e.metaKey) && !e.altKey && (key === "z" || key === "y") && !el.closest("input, textarea, select, dialog, [contenteditable]")) {
				e.preventDefault();
				if (key === "y" || e.shiftKey) redo();
				else undo();
				return;
			}
			if (el.closest("input, textarea, select, dialog, [popover]") || dialog.value) return;
			const combo = (e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey;
			// The paste event says whether the clipboard holds widget code, the internal copy follows when no event comes.
			if (combo && key === "v") {
				clearTimeout(pasteLater);
				pasteLater = window.setTimeout(() => copied.value && pasteWidget(), 150);
				return;
			}
			const base = currentPage();
			if (combo && key === "a" && base && isDesktop(base) && onSurface(base) && desktopOn()) {
				e.preventDefault();
				pick(base, base.widgets.map((w) => w.id));
				return;
			}
			if (!selected.value) return;
			const page = base && pageOn(base);
			const w = page?.widgets.find((x) => x.id === selected.value) ?? findWidget(deck.value!, selected.value);
			if (!page || !w) return;
			const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
			if (step && page.widgets.includes(w)) {
				e.preventDefault();
				const by = isDesktop(page) && e.altKey ? 1 : stepOf(page);
				const block = blockOf(page, w);
				if (block.length > 1) return placeWidgets(shifted(page, block, step[0] * by, step[1] * by));
				const moved = { x: w.x + step[0] * by, y: w.y + step[1] * by, w: w.w, h: w.h };
				const box = isDesktop(page) ? inside(moved, page.monitor!.w, page.monitor!.h) : moved;
				if (!isDial(w) && fits(page, box, w.id)) placeWidget(w.id, { x: box.x, y: box.y });
			} else if (e.key === "Delete") removeWidget(w.id);
			else if (e.key === "Escape") selected.value = null;
			else if (combo && key === "d") {
				e.preventDefault();
				duplicateWidget(w.id);
			} else if (combo && key === "c" && !picked.value.length && !getSelection()?.toString()) {
				e.preventDefault();
				copyWidget(w.id);
			} else if (e.key === "ContextMenu" || (e.key === "F10" && e.shiftKey)) {
				e.preventDefault();
				const r = document.querySelector(".ed-tile.sel")?.getBoundingClientRect();
				if (r) menu.value = { x: r.left + r.width / 2, y: r.top + r.height / 2, id: w.id };
			}
		};
		const onPaste = (e: ClipboardEvent) => {
			if ((e.target as HTMLElement).closest?.("input, textarea, select, dialog, [popover], [contenteditable]") || dialog.value) return;
			clearTimeout(pasteLater);
			const text = e.clipboardData?.getData("text") ?? "";
			if (parseCode(text.trim())) {
				e.preventDefault();
				pasteCode.value = { text };
			} else if (copied.value) pasteWidget();
		};
		let pasteLater = 0;
		window.addEventListener("keydown", onKey);
		window.addEventListener("paste", onPaste);
		return () => {
			window.removeEventListener("keydown", onKey);
			window.removeEventListener("paste", onPaste);
		};
	}, []);

	const tabsOf = (d?.pages ?? []).map((p, i) => ({ p, i })).filter(({ p }) => onSurface(p));
	const here = d?.pages[Math.min(pageIndex.value, (d?.pages.length ?? 1) - 1)];
	const keysOn = enabledPlugins.value.has("streamdeck");
	useDesktop();
	const deskOn = desktopOn(),
		hasDesktop = desktopOptions.value !== null;
	useEffect(() => {
		if ((surface.value === "streamdeck" && !keysOn && plugins.value.length) || (surface.value === "desktop" && !hasDesktop && here)) openScreens();
		// An undo or an import can leave the editor on a page of the other surface.
		else if (here && !onSurface(here) && (surface.value === "screens" || tabsOf.length)) OPEN[surface.value]();
	}, [here?.id, surface.value, tabsOf.length, keysOn, hasDesktop]);

	const top = useRef<HTMLElement>(null);
	const [narrow, setNarrow] = useState(false);
	const fit = () => {
		const el = top.current;
		if (!el) return;
		el.removeAttribute("data-narrow");
		for (const level of ["wide", "menu", "tight"]) {
			el.dataset.fit = level;
			if (el.scrollWidth <= el.clientWidth) break;
		}
		const over = el.scrollWidth > el.clientWidth;
		el.toggleAttribute("data-narrow", over);
		setNarrow(over);
	};
	useEffect(() => {
		const el = top.current;
		if (!el) return;
		const observer = new ResizeObserver(fit);
		observer.observe(el);
		document.fonts?.ready.then(fit);
		return () => observer.disconnect();
	}, [!d, dialog.value === "automations"]);
	// The bar's own size does not change when its content does, so these refit it too.
	const where = !!linkInfo.value && (editingServer || (!!linkInfo.value.shown && linkInfo.value.edit));
	useLayoutEffect(fit, [lang.value, where, linkInfo.value?.server, keysOn, hasDesktop, hosting.value, saving.value]);

	document.title = editingServer && linkInfo.value ? `${t("editor.dashhub_editor")} · ${linkInfo.value.server}` : t("editor.dashhub_editor");
	if (!d && editingServer) {
		return (
			<>
				<Boot text={t("hosting.waiting_server")} />
				<a class="btn boot-back" href="/edit?deck=pc">
					<Icon name="computer" size={16} />
					{t("hosting.back_to_pc")}
				</a>
			</>
		);
	}
	if (!d) return <Boot text={t("editor.loading_your_setup")} />;
	if (dialog.value === "automations") return <AutomationStudio onClose={() => (dialog.value = null)} />;
	const page = pageOn(currentPage()!);
	const setup = surface.value !== "screens" && (!onSurface(page) || (surface.value === "desktop" && !deskOn));
	const widget = setup ? undefined : (page.widgets.find((w) => w.id === selected.value) ?? findWidget(d, selected.value));
	const status = { saved: t("editor.saved"), saving: t("editor.saving"), error: t("editor.not_saved") }[saving.value];
	const { left, right } = panels.value;
	const tools: MenuItem[] = [
		{
			icon: "layers",
			label: t("profiles.profiles"),
			run: () => {
				studioStart.tab = "profiles";
				openDialog("automations");
			},
		},
		{ icon: "bolt", label: t("automate.studio_title"), run: () => openDialog("automations") },
		{ icon: "puzzle", label: t("editor.extensions"), run: () => openDialog("plugins") },
	];
	// The buttons a narrow bar hides.
	const hidden: MenuItem[] = [
		{ icon: "search", label: t("editor.cmdk_open"), run: openPalette },
		{ icon: "external", label: t("setup.open_dashboard"), run: () => window.open("/", "_blank", "noopener") },
	];
	const leftLabel = t(left ? "editor.hide_the_library" : "editor.show_the_library");
	const rightLabel = t(right ? "editor.hide_the_settings_panel" : "editor.show_the_settings_panel");

	return (
		<div
			class={`ed${left ? "" : " no-left"}${right ? "" : " no-right"}${editingServer || hosting.value === "server" ? " on-server" : ""}`}
			style={{
				...(panelWidths.left && { "--left-width": `${panelWidths.left}px` }),
				...(panelWidths.right && { "--right-width": `${panelWidths.right}px` }),
			}}>
			<header class="ed-top" ref={top}>
				<button type="button" class="btn ed-toggle" aria-pressed={left} aria-label={leftLabel} title={leftLabel} onClick={() => showPanel("left", !left)}>
					<Icon name="panel-left" size={18} />
				</button>
				<span class="brand">
					<Logo size={24} />
					<span>DashHub</span>
				</span>
				{hosting.value === "server" && (
					<span class="chip static ed-host">
						<Icon name="cloud" size={14} />
						<span>{t("hosting.short_server")}</span>
					</span>
				)}
				{linkInfo.value && (editingServer || (linkInfo.value.shown && linkInfo.value.edit)) && <EditingWhere />}
				{(keysOn || hasDesktop) && (
					<span class="segmented ed-surface" role="group" aria-label={t("streamdeck.surface")}>
						{(
							[
								["screens", "devices", "streamdeck.screens", true],
								["desktop", "computer", "desktop.title", hasDesktop],
								["streamdeck", "grid", "streamdeck.title", keysOn],
							] as const
						).map(
							([id, icon, label, there]) =>
								there && (
									<button
										type="button"
										key={id}
										class={surface.value === id ? "on" : ""}
										aria-pressed={surface.value === id}
										title={t(label)}
										onClick={() => {
											selected.value = null;
											OPEN[id]();
										}}>
										<Icon name={icon} size={16} />
										<span>{t(label)}</span>
									</button>
								)
						)}
					</span>
				)}
				<span class="ed-top-gap" />
				<button type="button" class="btn ed-find" onClick={openPalette} aria-label={t("editor.cmdk_title")} title={`${t("editor.cmdk_title")} (${paletteKeys})`}>
					<Icon name="search" size={16} />
					<span>{t("editor.cmdk_open")}</span>
					<kbd>{paletteKeys}</kbd>
				</button>
				<span class="ed-top-gap" />
				<button type="button" class="mini" disabled={!steps.value.undo} aria-label={t("editor.undo")} title={t("editor.undo_ctrl_z")} onClick={undo}>
					<Icon name="undo" size={16} />
				</button>
				<button type="button" class="mini" disabled={!steps.value.redo} aria-label={t("editor.redo")} title={t("editor.redo_ctrl_y")} onClick={redo}>
					<Icon name="redo" size={16} />
				</button>
				{saving.value === "error" ? (
					<button type="button" class="save error" title={t("editor.retry")} onClick={saveNow}>
						<span class="save-dot" />
						<span>
							{status} · {t("editor.retry")}
						</span>
					</button>
				) : (
					<span class={`save ${saving.value}`} role="status" title={status}>
						<span class="save-dot" />
						<span>{status}</span>
					</span>
				)}
				<span class="ed-sep" />
				<span class="ed-tools">
					{tools.map((tool) => (
						<button type="button" key={tool.label} class="btn" onClick={tool.run}>
							<Icon name={tool.icon} size={16} />
							<span>{tool.label}</span>
						</button>
					))}
				</span>
				<Menu class="ed-more" label={t("editor.more_tools")} icon="menu" items={narrow ? [...tools, ...hidden] : tools} />
				<ThemeButton />
				<button type="button" class="btn ed-icon ed-settings" aria-label={t("editor.settings")} title={t("editor.settings")} onClick={() => openDialog("settings")}>
					<Icon name="settings" size={18} />
					<FeedbackBadge />
				</button>
				<button
					type="button"
					class="btn ed-open"
					onClick={() => window.open("/", "_blank", "noopener")}
					title={t("setup.open_dashboard")}>
					<Icon name="external" size={16} />
					<span>{t("editor.open_hub")}</span>
				</button>
				<button type="button" class="btn ed-toggle" aria-pressed={right} aria-label={rightLabel} title={rightLabel} onClick={() => showPanel("right", !right)}>
					<Icon name="panel-right" size={18} />
				</button>
			</header>
			{!setup && (isDesktop(page) ? <MonitorRow onCatalogue={() => setCatalogueOpen(true)} /> : <PageRow onCatalogue={() => setCatalogueOpen(true)} />)}
			{catalogueOpen && <PagesFromCatalogue onClose={() => setCatalogueOpen(false)} />}

			<Library />
			{left && <PanelResize side="left" onResize={resizePanel} />}
			{setup ? surface.value === "desktop" ? <DesktopSetup /> : <DeckSetup /> : isDesktop(page) ? <DesktopStage key={page.id} page={page} /> : <Stage page={page} />}

			<aside class="ed-right" aria-label={t("editor.selection_settings")}>
				{setup ? (
					<p class="empty">{t(surface.value === "desktop" ? "desktop.setup_first" : "streamdeck.setup_first")}</p>
				) : isDial(widget) ? (
					<DialPanel key={widget!.id} w={widget!} />
				) : widget && picked.value.length ? (
					<SeveralPanel id={widget.id}>
						<SharedLook page={page} last={widget} />
					</SeveralPanel>
				) : widget ? (
					<WidgetPanel key={widget.id} page={page} w={widget} />
				) : isDesktop(page) ? (
					<DesktopPanel page={page} />
				) : (
					<PagePanel page={page} />
				)}
			</aside>
			{right && <PanelResize side="right" onResize={resizePanel} />}

			{dialog.value === "plugins" && (
				<Extensions
					install={install}
					onClose={() => {
						dialog.value = null;
						storeSlug.value = undefined;
					}}
				/>
			)}
			{dialog.value === "profiles" && <Profiles onClose={() => (dialog.value = null)} />}
			{dialog.value === "settings" && <Settings onClose={() => (dialog.value = null)} />}
			<ThemeEditor />
			{!practicing && !editingServer && !install && <Assistant />}
			{!practicing && !dialog.value && !install && <ExtensionUpdates />}
			{!practicing && !dialog.value && !install && <WhatsNew />}
			{!practicing && !dialog.value && <AccessAsks />}
			{menu.value && <TileMenu at={menu.value} />}
			{pasteCode.value && <PasteCode />}
			<Toast />
		</div>
	);
}

import { useEffect, useLayoutEffect, useRef, useState } from "preact/hooks";
import { accentOf, backdrop, light } from "../core/appearance";
import { locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { widgetFor } from "../core/registry";
import { deck, editingServer, linkInfo, pageIndex, say, type LinkInfo, type Page, type Widget } from "../core/store";
import { nameOf } from "./catalog";
import { ScreenPick } from "./screens/ScreenPick";
import { autoLine } from "./machines";
import {
	canvas,
	canvasNav,
	canvasIsPhone,
	carried,
	dialTop,
	fitAround,
	fits,
	isDial,
	keySized,
	menu,
	movePage,
	mutate,
	placeWidget,
	seat,
	selected,
	showPanel,
	spotUnder,
	stepOf,
	swapWidgets,
} from "./model";
import { DeckLink, DeckStatus, blankKey, KeyPanel, KeyShots, marks, marksOf } from "./StreamDeck";
import { viewOf } from "../core/layout/screens";
import { isShown, Missing, place, tileStyle } from "../hub/PageGrid";

const HUB = { w: 1024, h: 600 };
const KEY = 116,
	CASE = 26;

export const units = (n: number) => (n / 2).toLocaleString(locale());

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
export function sortPages(e: PointerEvent, el: HTMLElement, selector: string, from: number, order: number[], scale = 1) {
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

export function Stage({ page }: { page: Page & { left?: Widget[] } }) {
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

function mirrorNote(link: LinkInfo) {
	const side = editingServer ? "server" : "pc";
	if (editingServer && link.status !== "online") return t("hosting.editing_server_offline", { server: link.server });
	if (autoLine() === t("access.machine_no_screen")) return t(`hosting.editing_${side}_note_empty`, { server: link.server });
	const odd = Object.values(link.screens).filter((p) => p !== link.pages).length;
	const key = link.pages === side ? (odd ? "except" : "all") : odd ? "some" : "none";
	return t(`hosting.editing_${side}_note_${key}${odd === 1 ? "_one" : ""}`, { server: link.server, n: odd });
}

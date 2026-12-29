import { effect } from "@preact/signals";
import { useEffect, useLayoutEffect, useRef, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { Logo } from "../../core/logo";
import { deck, hush, pageIndex, plugins, type Deck } from "../../core/store";
import { closePalette } from "../CommandPalette";
import { dialog, menu, surface, tourUrl } from "../model";
import { at, FRAME, lacksClock, practicePages, STEPS, switched, visible, type Point, type Side, type Step } from "./tourSteps";
import { TOURS, type TourId } from "./tours";
import "../../styles/tour.css";

const NEXT_MS = 1800,
	LOOK_MS = 4500;

let first: Deck;
const reset = () => {
	pageIndex.value = 0;
	deck.value = practicePages(first);
};

const SAMPLE = { city: "Paris", temperature: 21.4, humidity: 48, wind: { speed: 12, direction: "NW" } };
const keep = (path?: string) => (path ? path.split(".").reduce<any>((value, name) => value?.[name], SAMPLE) : SAMPLE);

// The practice recorder types an example, a little at a time.
const TYPED = [
	{ at: 0.4, held: ["ctrl"], key: "c", hold: 0.08 },
	{ at: 1.2, held: ["alt"], key: "tab", hold: 0.08 },
	{ at: 2.1, held: [], button: "left", x: 640, y: 360, hold: 0.06 },
	{ at: 2.9, held: ["ctrl"], key: "v", hold: 0.08 },
];
let recordedAt = 0;
function recording() {
	const passed = (Date.now() - recordedAt) / 1000;
	return { on: passed < 3.6, failed: false, full: false, steps: TYPED.filter((s) => s.at < passed) };
}

/** What the PC would answer, without anything reaching it. */
async function pretend(url: string, body: any) {
	const extension = /^\/api\/admin\/plugin\/([^/?]+)$/.exec(url)?.[1];
	if (extension && typeof body.enabled === "boolean") switched.value = { ...switched.value, [extension]: body.enabled };
	if (url === "/api/admin/feeds/test") {
		await new Promise((done) => setTimeout(done, 500));
		const raw = JSON.stringify(SAMPLE);
		return { ok: true, status: 200, ms: 84, size: raw.length, data: SAMPLE, raw, value: keep(body.path), headers: { "content-type": "application/json" } };
	}
	if (url === "/api/admin/feeds/shape") return { ok: true, value: keep(body.source?.path) };
	if (url === "/api/admin/record") recordedAt = Date.now();
	if (url === "/api/admin/record/stop") recordedAt = Math.min(recordedAt, Date.now() - 3600);
	if (url.startsWith("/api/admin/record")) return recording();
	if (/^\/api\/admin\/(run|automation\/[^/]+\/run)$/.test(url)) return { errors: [t("tour.nothing_runs")] };
	return {};
}

/** Swaps the first pages the PC sends for the practice ones, and keeps every change in this window. */
export function startPractice() {
	const real = window.fetch;
	window.fetch = async (input, init) => {
		const method = init?.method ?? (input instanceof Request ? input.method : "GET");
		if (method === "GET" && String(input) === "/api/admin/record") return new Response(JSON.stringify(recording()));
		if (/^(GET|HEAD)$/i.test(method) || String(input) === "/api/client-error") return real(input, init);
		const body = typeof init?.body === "string" ? JSON.parse(init.body) : {};
		return new Response(JSON.stringify(await pretend(String(input), body)), { headers: { "Content-Type": "application/json" } });
	};
	Storage.prototype.setItem = () => {};
	document.documentElement.toggleAttribute("data-tour", true);
	effect(() => {
		if (first || !deck.value) return;
		first = deck.value;
		surface.value = "screens";
		dialog.value = null;
		reset();
	});
	effect(() => {
		const on = switched.value;
		if (plugins.value.some((p) => p.id in on && p.enabled !== on[p.id]))
			plugins.value = plugins.value.map((p) => (p.id in on ? { ...p, enabled: on[p.id], here: on[p.id], on_call: false } : p));
	});
	return Tour;
}

type Box = { x: number; y: number; w: number; h: number };
type Layout = { holes: Box[]; hand: { from: Point; to: Point } | null; card: { x: number; y: number } | null };
const PAD = 8,
	GAP = 16,
	EDGE = 16;

const usable = (step: Step) => step.lit.flatMap((list) => list.map(visible).find(Boolean) ?? []);
const litBy = (step: Step, done: boolean) => {
	const look = done && step.shown ? visible(step.shown) : undefined;
	return look ? [...usable(step), look] : usable(step);
};

const within = (n: number, size: number, room: number) => Math.max(EDGE, Math.min(n, room - EDGE - size));
const shared = (a: Box, b: Box) => Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x)) * Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));

/** The first place around the lit boxes that hides none of them nor an open menu, else the one that hides the least. */
function settle(holes: Box[], menus: Box[], w: number, h: number, sides: Side[]) {
	if (!holes.length) return { x: (innerWidth - w) / 2, y: (innerHeight - h) / 2 };
	const spots: Point[] = [];
	const x0 = Math.min(...holes.map((b) => b.x)),
		y0 = Math.min(...holes.map((b) => b.y)),
		x1 = Math.max(...holes.map((b) => b.x + b.w)),
		y1 = Math.max(...holes.map((b) => b.y + b.h));
	for (const box of [{ x: x0, y: y0, w: x1 - x0, h: y1 - y0 }, ...holes])
		for (const side of sides)
			spots.push(
				side === "right"
					? [box.x + box.w + GAP, box.y + (box.h - h) / 2]
					: side === "left"
						? [box.x - GAP - w, box.y + (box.h - h) / 2]
						: [box.x + (box.w - w) / 2, side === "below" ? box.y + box.h + GAP : box.y - GAP - h]
			);
	spots.push([EDGE, innerHeight], [innerWidth, innerHeight], [EDGE, EDGE], [innerWidth, EDGE]);
	let best = { x: EDGE, y: EDGE },
		least = Infinity;
	for (const [px, py] of spots) {
		const spot = { x: within(px, w, innerWidth), y: within(py, h, innerHeight) };
		// The first box is the one to click or to drag from.
		const hidden = [...holes, ...holes.slice(0, 1), ...holes.slice(0, 1), ...menus].reduce((sum, b) => sum + shared({ ...spot, w, h }, b), 0);
		if (hidden < least) [best, least] = [spot, hidden];
	}
	return best;
}

/** A small screen that shows what the switch does: the bar slides away and the tiles take its place. */
const MiniScreen = ({ hidden }: { hidden: boolean }) => (
	<div class={`tour-mini${hidden ? " off" : ""}`} aria-hidden="true">
		<span class="tour-mini-rail">
			<i />
			<i />
			<i />
		</span>
		<span class="tour-mini-page">
			{Array.from({ length: 8 }, (_, i) => (
				<i key={i} />
			))}
		</span>
		<b />
	</div>
);

const asked = new URLSearchParams(location.search).get("tour");

function Tour() {
	const [tour, setTour] = useState<TourId | "all">(() => (asked === "all" ? asked : (TOURS.find((x) => x.id === asked)?.id ?? "start")));
	const [played, setPlayed] = useState<TourId[]>([]);
	const [index, setIndex] = useState(-1);
	const [done, setDone] = useState(false);
	const [held, setHeld] = useState(false);
	const [tabbed, setTabbed] = useState(false);
	const [layout, setLayout] = useState<Layout>({ holes: [], hand: null, card: null });
	const card = useRef<HTMLDivElement>(null);
	const start = useRef({ count: 0, value: "", at: 0 });
	const list = (id: typeof tour) => (id === "all" ? TOURS.flatMap((x) => STEPS[x.id]) : STEPS[id]);
	const steps = list(tour);
	const step = steps[index] as Step | undefined;
	const ready = !!deck.value;
	const lost = !!step?.needsClock && lacksClock();

	const enter = (to: number, id = tour) => {
		const next = list(id)[to];
		menu.value = null;
		hush();
		if (next && to > 0 && TOURS.some((x) => STEPS[x.id][0] === next)) reset();
		if (next) next.prepare?.();
		else {
			dialog.value = null;
			closePalette();
			setPlayed((had) => (id === "all" ? TOURS.map((x) => x.id) : [...had, id]));
		}
		start.current = { count: next?.count?.() ?? 0, value: JSON.stringify(next?.changed?.()), at: performance.now() };
		setDone(false);
		setTabbed(false);
		setIndex(to);
	};
	const next = () => enter(index + 1);
	const play = (id: TourId) => {
		reset();
		setTour(id);
		enter(0, id);
	};
	const leave = () => location.assign(tourUrl());

	useEffect(() => {
		if (lost) enter(index);
	}, [lost]);

	const reached = () => {
		const was = start.current;
		// Opening the step may still be closing what the last one left on screen.
		if (!step || performance.now() - was.at < 300) return false;
		if (step.count) return step.count() > was.count;
		if (step.changed) return JSON.stringify(step.changed()) !== was.value;
		return !!step.done?.();
	};
	const timed = done && !held && !tabbed;
	useEffect(() => {
		if (!timed) return;
		const timer = setTimeout(next, step?.long ? LOOK_MS : NEXT_MS);
		return () => clearTimeout(timer);
		// A choice changed while waiting gives the time to look at it again.
	}, [timed, index, deck.value]);

	useEffect(() => {
		if (!ready) return;
		card.current?.focus({ preventScroll: true });
		// The studio and the panels draw later than the step that opens them.
		const timer = setTimeout(() => {
			const target = step?.hand && visible(step.hand.from);
			for (const el of [...(step ? usable(step) : []), ...(target ? [target] : [])]) el.scrollIntoView({ block: "nearest", behavior: "auto" });
		}, 180);
		return () => clearTimeout(timer);
	}, [index, ready]);
	useEffect(() => {
		if (done && step) requestAnimationFrame(() => litBy(step, true).at(-1)?.scrollIntoView({ block: "nearest", behavior: "auto" }));
	}, [done]);

	useLayoutEffect(() => {
		if (!ready) return;
		let frame = 0,
			last = "";
		const follow = () => {
			frame = requestAnimationFrame(follow);
			if (!done && reached()) return step!.opens ? next() : setDone(true);
			const el = card.current;
			if (!el) return;
			const holes = (step ? litBy(step, done) : []).map((lit) => {
				const r = lit.getBoundingClientRect();
				const pad = r.height < 60 ? PAD / 2 : PAD;
				const framed = lit.matches(FRAME);
				// On a narrow window a panel lies over the page: only the part beside it is lit.
				const x = Math.max(4, r.left - pad, framed ? (visible(".ed-left")?.getBoundingClientRect().right ?? 0) + PAD : 0),
					y = Math.max(4, r.top - pad);
				const right = Math.min(innerWidth - 4, r.right + pad, framed ? (visible(".ed-right")?.getBoundingClientRect().left ?? Infinity) - PAD * 2 : Infinity);
				return { x, y, w: right - x, h: Math.min(innerHeight - 4, r.bottom + pad) - y };
			});
			const open = [...document.querySelectorAll(".select-pop")].map((el) => el.getBoundingClientRect()).filter((r) => r.width);
			const from = step?.hand && visible(step.hand.from)?.getBoundingClientRect();
			const stage = visible(FRAME)?.getBoundingClientRect();
			const first: Point | undefined = from && (step!.hand!.corner ? [from.right - 2, from.bottom - 2] : step!.hand!.carry ? at(from, 0.35, 0.5) : at(from, 0.5, 0.5));
			const wanted: Layout = {
				holes,
				hand: first ? { from: first, to: (stage && step!.hand!.to?.(from!, stage)) || first } : null,
				card: settle(
					holes,
					open.map((r) => ({ x: r.x, y: r.y, w: r.width, h: r.height })),
					el.offsetWidth,
					el.offsetHeight,
					step?.sides ?? ["right", "left", "below", "above"]
				),
			};
			const now = JSON.stringify(wanted);
			if (now === last) return;
			last = now;
			setLayout(wanted);
		};
		follow();
		return () => cancelAnimationFrame(frame);
	}, [tour, index, done, ready]);

	useEffect(() => {
		const mayUse = (target: EventTarget | null) => {
			if (!(target instanceof Element)) return false;
			if (card.current?.contains(target) || target.closest(".toast")) return true;
			return !!step && (usable(step).some((el) => el.contains(target)) || !!target.closest(step.also ?? ".select-pop:not(.ed-menu)"));
		};
		// Tab goes round what the step uses, then the card: the rest of the editor cannot take the focus.
		const goRound = (back: boolean) => {
			const areas = [...(step ? usable(step) : []), ...document.querySelectorAll<HTMLElement>(step?.also ?? ".select-pop:not(.ed-menu)"), card.current!];
			const stops = [...new Set(areas.flatMap((el) => [el, ...el.querySelectorAll<HTMLElement>("*")]))].filter(
				(el) => el.matches("button, a[href], input, select, textarea, [tabindex]") && el.tabIndex >= 0 && !el.matches(":disabled") && el.getClientRects().length
			);
			const from = stops.indexOf(document.activeElement as HTMLElement);
			stops.at(back ? (from < 0 ? -1 : from - 1) : (from + 1) % stops.length)?.focus();
		};
		const stop = (e: Event) => {
			e.preventDefault();
			e.stopImmediatePropagation();
		};
		const onPointer = (e: Event) => {
			if (!e.isTrusted) return;
			if (e.type !== "contextmenu" && mayUse(e.target)) return void (e.type === "pointerdown" && !card.current?.contains(e.target as Node) && setHeld(true));
			stop(e);
			if (e.type === "pointerdown")
				card.current?.animate([{ transform: "none" }, { transform: "scale(1.025)" }, { transform: "none" }], { duration: 260, easing: "cubic-bezier(0.16, 1, 0.3, 1)" });
		};
		const release = () => setHeld(false);
		const onKey = (e: KeyboardEvent) => {
			const typing = (e.target as Element).closest?.("input, textarea, [contenteditable]");
			if (e.key === "Tab") {
				stop(e);
				return goRound(e.shiftKey);
			}
			// Escape would close or unselect what the step needs.
			if (e.key === "Escape" && !(e.target as Element).closest?.(".select-pop:not(.look-pop)")) return stop(e);
			if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === { undo: "z", find: "k" }[step?.id ?? ""]) return;
			if (!mayUse(e.target) || (e.key === "Delete" && !typing) || ((e.ctrlKey || e.metaKey) && !typing)) stop(e);
		};
		const onFocus = (e: FocusEvent) => {
			if (!mayUse(e.target)) card.current?.focus({ preventScroll: true });
		};
		const pointer = ["pointerdown", "mousedown", "click", "dblclick", "auxclick", "contextmenu"];
		for (const name of pointer) window.addEventListener(name, onPointer, true);
		window.addEventListener("pointerup", release, true);
		window.addEventListener("pointercancel", release, true);
		window.addEventListener("keydown", onKey, true);
		window.addEventListener("focusin", onFocus);
		return () => {
			for (const name of pointer) window.removeEventListener(name, onPointer, true);
			window.removeEventListener("pointerup", release, true);
			window.removeEventListener("pointercancel", release, true);
			window.removeEventListener("keydown", onKey, true);
			window.removeEventListener("focusin", onFocus);
		};
	}, [tour, index, done]);

	if (!ready) return null;
	const { holes, hand } = layout;
	const finished = index >= steps.length;
	const id = step?.id ?? (finished ? "done" : "welcome");
	const task = !!(step?.count || step?.changed || step?.done);
	const about = TOURS.find((x) => (tour === "all" && step ? STEPS[x.id].includes(step) : x.id === tour));
	const after = finished ? (TOURS.find((x) => !played.includes(x.id) && TOURS.indexOf(x) > TOURS.indexOf(about!)) ?? TOURS.find((x) => !played.includes(x.id))) : undefined;
	const title = step
		? t(`tour.${id}`)
		: finished
			? t(after ? (tour === "start" ? "tour.done" : "tour.chapter_done") : "tour.all_done")
			: tour === "start"
				? t("tour.welcome")
				: t(`tour.${tour}_name`);
	const text = step
		? t(`tour.${id}_text`, step.words?.())
		: finished
			? t("tour.done_text", { path: `${t("editor.settings")} > ${t("tour.title")}` })
			: tour === "start"
				? t("tour.welcome_text")
				: `${t(`tour.${tour}_hint`)} ${t("tour.hint")}`;
	const words = step?.words?.();
	const slots = [holes[0], holes[1] ?? holes[0]].map((b) => b ?? { x: innerWidth / 2, y: innerHeight / 2, w: 0, h: 0 });
	const drag = !!step?.hand?.to;
	return (
		<div class="tour">
			<svg class="tour-shade" aria-hidden="true">
				<mask id="tour-mask">
					<rect width="100%" height="100%" fill="#fff" />
					{slots.map((b, i) => (
						<rect key={i} class="tour-hole" x={b.x} y={b.y} width={b.w} height={b.h} rx={14} fill="#000" />
					))}
				</mask>
				<rect class="tour-dim" width="100%" height="100%" mask="url(#tour-mask)" />
				{slots.map((b, i) => (
					<rect key={i} class={`tour-ring${done ? " ok" : ""}${b.w ? "" : " none"}`} x={b.x} y={b.y} width={b.w} height={b.h} rx={14} />
				))}
			</svg>
			{hand && !done && !held && (
				<div
					key={`${id}-${Math.round(hand.from[0])}-${Math.round(hand.from[1])}`}
					class={`tour-hand ${drag ? "drag" : "tap"}${step?.hand?.carry ? " carry" : ""}`}
					style={{ "--x0": `${hand.from[0]}px`, "--y0": `${hand.from[1]}px`, "--x1": `${hand.to[0]}px`, "--y1": `${hand.to[1]}px` }}
					aria-hidden="true">
					<i />
					<svg width="26" height="26" viewBox="0 0 24 24">
						<path d="M5 3.2v15.6l4.3-3.9 2.8 6.2 3-1.4-2.8-6h5.9z" />
					</svg>
				</div>
			)}
			<div
				ref={card}
				class={`tour-card ${id}`}
				role="dialog"
				aria-labelledby="tour-title"
				aria-describedby="tour-text"
				tabIndex={-1}
				onFocusCapture={(e) => setTabbed(e.target !== card.current && (e.target as Element).matches(":focus-visible"))}
				style={{ left: `${layout.card?.x ?? 0}px`, top: `${layout.card?.y ?? 0}px`, visibility: layout.card ? undefined : "hidden" }}>
				{step && (
					<div class="tour-head">
						<span class="tour-chapter">{about && t(`tour.${about.id}_name`)}</span>
						<button type="button" class="tour-skip" onClick={leave}>
							{t("tour.skip")}
						</button>
						<span class="tour-bar" role="img" aria-label={t("setup.step_n_of_total", { n: index + 1, total: steps.length })}>
							<i style={{ transform: `scaleX(${(index + (done || !task ? 1 : 0)) / steps.length})` }} />
						</span>
					</div>
				)}
				<div class="tour-body" key={id}>
					{!step && (
						<div class="tour-hero">
							<Logo size={72} intro busy={!finished} />
							{finished && Array.from({ length: 14 }, (_, i) => <i key={i} style={{ "--i": i }} />)}
						</div>
					)}
					<h2 id="tour-title">{title}</h2>
					{(!finished || after) && <p id="tour-text">{text}</p>}
					{id === "hide" && <MiniScreen hidden={done} />}
					{task && (
						<p class={`tour-task${done ? " ok" : ""}`}>
							<span class="tour-tick">
								<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true">
									<path d="M5 12.5l4.6 4.6L19 7.5" />
								</svg>
							</span>
							{t(`tour.${id}_task`, words)}
						</p>
					)}
				</div>
				<span class="tour-said" role="status">
					{task && done ? t("hub.done") : ""}
				</span>
				{finished && (
					<>
						<ul class="tour-more" aria-label={t("tour.title")}>
							{TOURS.map((x) => (
								<li key={x.id}>
									<button type="button" class={played.includes(x.id) ? "seen" : ""} onClick={() => play(x.id)}>
										<Icon name={x.icon} size={18} />
										<span>{t(`tour.${x.id}_name`)}</span>
										{played.includes(x.id) && <Icon name="check" size={16} />}
									</button>
								</li>
							))}
						</ul>
						<p class="tour-docs">
							{t("tour.docs_text")}{" "}
							<a href={about?.docs ?? TOURS[0].docs} target="_blank" rel="noreferrer">
								{t("tour.docs")}
								<Icon name="external" size={14} />
							</a>
						</p>
					</>
				)}
				<div class="tour-foot">
					{!step && (!finished || after) && (
						<button type="button" class="btn ghost" onClick={leave}>
							{t(finished ? "tour.finish" : "tour.skip")}
						</button>
					)}
					{task && !done ? (
						<button type="button" class="btn ghost" onClick={next}>
							{t("tour.skip_step")}
						</button>
					) : (
						<button
							type="button"
							class={`btn primary${timed ? " timed" : ""}`}
							style={{ "--wait": `${step?.long ? LOOK_MS : NEXT_MS}ms` }}
							onClick={finished ? () => (after ? play(after.id) : leave()) : next}>
							<span>{after ? t("tour.next", { name: t(`tour.${after.id}_name`) }) : t(finished ? "tour.finish" : step ? "hub.continue" : "tour.start")}</span>
							{(!finished || after) && <Icon name="chevron-right" size={16} />}
						</button>
					)}
				</div>
			</div>
		</div>
	);
}

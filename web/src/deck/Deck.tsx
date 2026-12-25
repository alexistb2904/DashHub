import { signal } from "@preact/signals";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { KeyboardLayer } from "../core/keyboard";
import { lookOf, resolve, testAll } from "../core/logic";
import { Boot } from "../core/logo";
import { NumpadLayer } from "../core/numpad";
import { activeProfile, eligible, followAll, hidesNav, lingering, pick, watches } from "../core/profiles";
import { openNotification, PHOTO_DIM, TEXT_SIZES, widgetFor } from "../core/registry";
import {
	accentOf,
	applyAccent,
	access,
	aimOf,
	ambient,
	autoAccent,
	lookOverride,
	backdrop,
	banner,
	closeSheet,
	deck,
	dimmed,
	editing,
	effectiveProfile,
	enabledPlugins,
	goToPage,
	hosting,
	ink,
	machineFor,
	machinesInSight,
	online,
	onPhoto,
	openProfile,
	openSheet,
	pageIndex,
	pinnedPages,
	plugins,
	profileChoice,
	reachable,
	readings,
	say,
	scoped,
	sheet,
	shownPages,
	live as state,
	viewport,
	systemOf,
	textInk,
	toast,
	type Deck as DeckConfig,
	type Page,
	type PluginInfo,
	type Widget,
} from "../core/store";
import { plainColor } from "../core/theme";
import { Approval } from "../widgets/Approval";
import { LinkLayer, useClock } from "./Link";
import { SaverFace } from "./Saver";
import { saverAt } from "./idle";
import { laid, layoutKey, sideOf } from "./layout";
import { stack, STACK_COLS } from "./stack";

const companionQuery = new URLSearchParams(location.search);
const companionScreen = companionQuery.get("companion") === "1";
const companionHome = companionScreen && companionQuery.get("home") === "1";
if (companionScreen) document.documentElement.dataset.companion = "";

const castScreen = /CrKey|Nest ?Hub|Cast/i.test(navigator.userAgent);
const fullWindow = matchMedia("(display-mode: fullscreen)");
const shortOfScreen = () => outerWidth < screen.width || outerHeight < screen.height;
const showButton = () => document.fullscreenEnabled && !castScreen && (!!document.fullscreenElement || !fullWindow.matches || shortOfScreen());

function useFullscreen() {
	const [on, setOn] = useState(!!document.fullscreenElement);
	const [can, setCan] = useState(showButton);
	useEffect(() => {
		const sync = () => {
			setOn(!!document.fullscreenElement);
			setCan(showButton());
		};
		const fit = () => setCan(showButton());
		// Without a window manager (gamescope on a Steam Deck) Chrome takes --start-fullscreen but keeps its default window size. An app window may resize itself.
		// Only at load: during an F11 switch the window is briefly smaller than the screen.
		if (/X11/.test(navigator.userAgent) && fullWindow.matches && !document.fullscreenElement && shortOfScreen()) resizeTo(screen.width, screen.height);
		fit();
		document.addEventListener("fullscreenchange", sync);
		addEventListener("resize", fit);
		fullWindow.addEventListener("change", fit);
		return () => {
			document.removeEventListener("fullscreenchange", sync);
			removeEventListener("resize", fit);
			fullWindow.removeEventListener("change", fit);
		};
	}, []);
	return [on, can, () => (on ? document.exitFullscreen() : document.documentElement.requestFullscreen()).catch(() => {})] as const;
}

type Box = { x: number; y: number; w: number; h: number };

const upright = matchMedia("(max-width: 499px) and (orientation: portrait)");
const phone = signal(upright.matches);
upright.addEventListener("change", () => (phone.value = upright.matches));

const INTRO_MS = 1500;
const RELEASE_MS = 180;
export const SLIDE_MS: Record<string, number> = { normal: 320, fast: 150, none: 0 };

export function place(b: Box) {
	return { gridColumn: `${b.x + 1} / span ${b.w}`, gridRow: `${b.y + 1} / span ${b.h}` };
}

const SIDES = ["left", "right", "above", "below"];

export function arrange(widgets: Widget[], shown: (w: Widget) => boolean): Map<string, Box> {
	const boxes = new Map<string, Box>(widgets.map((w) => [w.id, { x: w.x, y: w.y, w: w.w, h: w.h }]));
	const visible = widgets.filter(shown);
	const hidden = widgets.filter((w) => !shown(w)).sort((a, b) => a.y - b.y || a.x - b.x);
	for (const gone of hidden) {
		const g = boxes.get(gone.id)!;
		const side = (b: Box) =>
			[
				b.y === g.y && b.h === g.h && b.x + b.w === g.x,
				b.y === g.y && b.h === g.h && g.x + g.w === b.x,
				b.x === g.x && b.w === g.w && b.y + b.h === g.y,
				b.x === g.x && b.w === g.w && g.y + g.h === b.y,
			].indexOf(true);
		const chosen = SIDES.indexOf(gone.giveTo);
		let best: Widget | null = null;
		let rank = 4;
		for (const v of visible) {
			const r = side(boxes.get(v.id)!);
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

export function tileStyle(widget: Widget) {
	const w = widget.looks?.length ? lookOf(widget, state.value) : widget;
	const scale = TEXT_SIZES[w.textSize] ?? 1;
	const clear = w.type === "html" && !!w.transparent;
	const photo = !clear && w.type !== "gallery" && w.type !== "video" ? onPhoto(w.bgImage, w.bgDim ?? PHOTO_DIM) : {};
	const { background, ...inks } = ink(clear ? undefined : w.bg) as Record<string, string>;
	return {
		...inks,
		...(background ? { "--tile-bg": background } : {}),
		...photo,
		...textInk(w.textColor),
		...(plainColor(w.iconColor) ? { "--icon": w.iconColor } : {}),
		...(scale !== 1 ? { "--ts": scale } : {}),
		...(Number(w.opacity) > 0 ? { "--tile-alpha": Math.min(1, Number(w.opacity)) } : {}),
		...(w.corners !== undefined && w.corners !== "" && Number(w.corners) >= 0 ? { "--r": `${Math.min(40, Number(w.corners))}px` } : {}),
		...(clear ? { background: "none", backdropFilter: "none", WebkitBackdropFilter: "none" } : {}),
	};
}

const plugin = (id?: unknown) => String(id ?? "").split(".")[0];
const GESTURES = ["actions", "holdActions", "doubleActions", "leftActions", "rightActions"];

function machineUse(w: Widget, bound: string[]) {
	const acts = GESTURES.some((k) => (w[k] ?? []).some((a: any) => bound.includes(plugin(a?.do)))) ||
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
	const name = found.from?.name ?? (found.aim === "server" ? t("hosting.short_server") : "PC");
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

export function Tile({ w, box, machine }: { w: Widget; box?: Box; machine?: string }) {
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
				? t("hosting.short_server")
				: String((readings()[`pc-${pin.slice(3)}`] as { name?: string } | undefined)?.name ?? "PC");
	return (
		<div
			class={`tile${shown ? "" : " gone"}${away && away.kind !== "server" ? " away" : ""}`}
			data-type={w.type}
			data-id={w.id}
			data-nofit={w.textFit === false ? "" : undefined}
			inert={!shown}
			style={{ ...place(box ?? w), ...tileStyle(w) }}>
			{away?.kind === "server" && (
				<span class="tile-from" title={why!}>
					{t("hosting.short_server")}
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
			{Component ? <Component w={w} data={own} /> : !info?.needs_install && <Missing type={w.type} />}
		</div>
	);
}

export function Missing({ type }: { type: string }) {
	const info = plugins.value.find((p) => p.id === plugin(type));
	const need = info?.relayed ? info.needs_install : null;
	return (
		<div class="missing">
			<Icon name={need ? "download" : "alert"} size={22} />
			<span>{need ? t(WHY[need][0], { ext: info!.name }) : t("editor.extension_turned_off")}</span>
			{!need && info && <b>{info.name}</b>}
		</div>
	);
}

export function PageGrid({ page: given, live = true }: { page: Page; live?: boolean }) {
	const [width, height] = viewport.value;
	const key = editing.value ? undefined : layoutKey(given.layouts, `${deck.value?.layout_key}@${sideOf(width, height)}`, width, height);
	const own = key ? given.layouts![key] : undefined;
	const page = useMemo(() => (own ? laid<Widget, Page>(given, own) : given), [given, own]);
	const scrolls = phone.value && !editing.value;
	const stacked = scrolls && !own;
	const boxes = stacked ? stack(page.widgets.filter(isShown)) : arrange(page.widgets, isShown);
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
		const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
		const next = new Map<string, [number, number, number, number]>();
		for (const el of Array.from(grid.current?.children ?? []) as HTMLElement[]) {
			const now: [number, number, number, number] = [el.offsetLeft, el.offsetTop, el.offsetWidth, el.offsetHeight];
			const before = sizes.current.get(el.dataset.id ?? "");
			next.set(el.dataset.id ?? "", now);
			if (!before || calm || el.classList.contains("gone") || now[2] * now[3] <= before[2] * before[3]) continue;
			const [l, t, w, h] = now;
			const inset = `inset(${before[1] - t}px ${l + w - before[0] - before[2]}px ${t + h - before[1] - before[3]}px ${before[0] - l}px round 14px)`;
			el.animate([{ clipPath: inset }, { clipPath: "inset(0px 0px 0px 0px round 14px)" }], { duration: 420, easing: "cubic-bezier(0.16, 1, 0.3, 1)" });
		}
		sizes.current = next;
	}, [drawn, live]);
	return (
		<div class={`grid${scrolls ? " stack" : ""}`} ref={grid} style={{ "--cols": stacked ? STACK_COLS : page.cols * 2, "--rows": page.rows * 2 }}>
			{page.widgets.map((w) => (
				<Tile key={w.id} w={w} box={boxes.get(w.id)} machine={page.machine} />
			))}
		</div>
	);
}

export function useTheme(d: DeckConfig | null, accent?: string) {
	const tint = editing.value ? null : (ambient.value ?? autoAccent.value);
	const screens = (editing.value ? undefined : lookOverride.value?.accent) ?? accentOf(d?.theme);
	useEffect(() => {
		if (d) applyAccent(tint ?? accent ?? screens);
	}, [screens, tint, accent]);
}

function useIdle(seconds: number, enabled: boolean, wakeOnly: boolean) {
	const [dim, setDim] = useState(false);
	const dimmed = useRef(false);
	dimmed.current = dim;
	useEffect(() => {
		if (!enabled || !seconds) return setDim(false);
		let timer = window.setTimeout(() => setDim(true), seconds * 1000);
		const touch = (e: Event) => {
			clearTimeout(timer);
			timer = window.setTimeout(() => setDim(true), seconds * 1000);
			if (dimmed.current && wakeOnly) {
				e.stopPropagation();
				e.preventDefault();
			}
			setDim(false);
		};
		window.addEventListener("pointerdown", touch, true);
		return () => {
			clearTimeout(timer);
			window.removeEventListener("pointerdown", touch, true);
		};
	}, [seconds, enabled, wakeOnly]);
	return dim;
}

function Standby({ d, on }: { d: DeckConfig; on: boolean }) {
	const now = useClock(on, 30000);
	const mode = saverAt(d.idle, now, d.screen?.saver);
	const woke = useRef(false);
	useEffect(() => {
		if (on) woke.current = true;
		else if (woke.current && d.idle.wake === "home") openProfile();
	}, [on]);
	const dims = on && mode === "dim";
	const saver = on && !dims ? mode : "";
	useLayoutEffect(() => {
		if (saver) document.documentElement.dataset.covered = saver;
		return () => void delete document.documentElement.dataset.covered;
	}, [saver]);
	return (
		<>
			<div class={`dim${dims && d.idle.wake_only ? " on" : ""}`} style={{ opacity: dims ? 1 - (d.idle.level ?? 0.2) : 0 }} />
			{saver && <SaverFace idle={d.idle} mode={saver} wakes={d.idle.wake_only} />}
		</>
	);
}

function Banner() {
	const current = banner.value;
	const approvalId = current?.approval_id;
	const approval = approvalId && state.value.agents_approvals?.[approvalId];
	const last = useRef(current);
	if (current) last.current = current;
	const seconds = current?.sticky ? 45 : Number(state.value.notifications?.seconds) || 6;
	// The state may only catch up after the banner arrives: close once it was true and no longer is.
	const holds = Boolean(current?.until && resolve(state.value, current.until));
	const held = useRef<typeof current>(null);
	useEffect(() => {
		if (holds) held.current = current;
		else if (current && held.current === current) banner.value = null;
	}, [current, holds]);
	useEffect(() => {
		if (!current) return;
		const id = setTimeout(() => (banner.value = null), seconds * 1000);
		return () => clearTimeout(id);
	}, [current]);
	const n = last.current;
	const drag = useRef<{ x: number; y: number } | null>(null);
	const slide = (el: HTMLElement, dx: number, dy: number) => {
		el.style.transition = dx || dy ? "none" : "";
		el.style.transform = dx || dy ? `translate(${dx}px, ${Math.min(0, dy)}px)` : "";
		el.style.opacity = dx || dy ? String(Math.max(0.2, 1 - Math.hypot(dx, Math.min(0, dy)) / 220)) : "";
	};
	const tap = () => {
		banner.value = null;
		if (current) openNotification(current);
	};
	if (approvalId && current)
		return approval ? (
			<section class="banner banner-approval show" data-noswipe aria-label={t("hub.permission_request")}>
				<span class="banner-app">
					{current.app} · {approval.project}
				</span>
				<strong class="banner-title">{t("hub.permission_needed")}</strong>
				<button type="button" class="banner-close" aria-label={t("hub.hide_banner")} onClick={() => (banner.value = null)}>
					<Icon name="x" size={18} />
				</button>
				<Approval key={approvalId} id={approvalId} />
			</section>
		) : null;
	return (
		<button
			class={`banner${current ? " show" : ""}${n?.sticky ? " sticky" : ""}`}
			aria-live="polite"
			tabIndex={current ? 0 : -1}
			aria-hidden={!current}
			data-noswipe
			onPointerDown={(e) => {
				drag.current = { x: e.clientX, y: e.clientY };
				e.currentTarget.setPointerCapture(e.pointerId);
			}}
			onPointerMove={(e) => drag.current && slide(e.currentTarget, e.clientX - drag.current.x, e.clientY - drag.current.y)}
			onPointerUp={(e) => {
				const d = drag.current;
				drag.current = null;
				slide(e.currentTarget, 0, 0);
				if (d && Math.hypot(e.clientX - d.x, e.clientY - d.y) < 8) tap();
				else if (d && (Math.abs(e.clientX - d.x) > 60 || d.y - e.clientY > 30)) banner.value = null;
			}}
			onPointerCancel={(e) => {
				drag.current = null;
				slide(e.currentTarget, 0, 0);
			}}
			onClick={(e) => e.detail === 0 && tap()}>
			{n && (
				<>
					<span class="banner-app">{n.app}</span>
					<span class="banner-title">{n.title}</span>
					{n.body && <span class="banner-body">{n.body}</span>}
				</>
			)}
		</button>
	);
}

const autoMachine = () => deck.peek()?.machine?.auto ?? deck.peek()?.machine?.me ?? "";
const frontOf = (system?: Record<string, any>) => ({ app: String(system?.focus ?? ""), fullscreen: system?.fullscreen as boolean | undefined });
const foreground = () => frontOf(systemOf(profileChoice.peek().by ?? autoMachine()));
// A machine that drops off keeps its profile this long, so a short network hiccup does not flip the screen.
const GONE_MS = 15000;

function ProfileSheet() {
	const d = deck.value!;
	const choice = profileChoice.value;
	const active = effectiveProfile.value;
	const choose = (id: string | null) => {
		profileChoice.value = pick(choice, id, foreground());
		openProfile();
		closeSheet();
	};
	const toggleLock = () => (profileChoice.value = choice.locked ? { ...choice, locked: false, dismissed: undefined } : { ...pick(choice, active), locked: true });
	const toggleFollow = () => {
		profileChoice.value = { ...choice, follow: !choice.follow, automatic: undefined, dismissed: undefined };
		if (active !== effectiveProfile.value) openProfile();
	};
	return (
		<div class="sheet-body">
			<h2 class="sheet-title">{t("hub.profiles")}</h2>
			<p class="sheet-sub">{t("hub.this_screen_shows")}</p>
			<div class="pf-keys" role="group" aria-label={t("hub.profiles")}>
				<button type="button" class={`pf-key${active ? "" : " on"}`} aria-pressed={!active} onClick={() => choose(null)}>
					<Icon name="grid" size={26} />
					<span>{t("hub.all_pages")}</span>
				</button>
				{(d.profiles ?? []).map((p) => (
					<button type="button" key={p.id} class={`pf-key${active === p.id ? " on" : ""}`} aria-pressed={active === p.id} onClick={() => choose(p.id)}>
						<Icon name={p.icon} size={26} />
						<span>{p.name}</span>
					</button>
				))}
			</div>
			<div class="pf-keys pf-options">
				<button type="button" class={`pf-key${choice.locked ? " on" : ""}`} aria-pressed={choice.locked} onClick={toggleLock}>
					<Icon name="lock" size={22} />
					<span>{t("hub.keep_this_profile")}</span>
				</button>
				<button type="button" class={`pf-key${choice.follow ? " on" : ""}`} aria-pressed={choice.follow} disabled={choice.locked} onClick={toggleFollow}>
					<Icon name="app" size={22} />
					<span>{t("hub.follow_the_app_in_front")}</span>
				</button>
			</div>
			<p class="sheet-sub">
				{choice.locked ? t("hub.locked_this_screen_stays_on") : choice.follow ? t("hub.following_switches_when_you_bring") : t("hub.each_screen_keeps_its_own")}
			</p>
		</div>
	);
}

/** Switch profile with the app in front of the PC, never while the screen is touched, a sheet is open or an agent waits. */
function useFollow() {
	const touched = useRef(0);
	const checks = deck.value?.checks ?? "balanced";
	const every =
		checks === "custom"
			? Math.min(Math.max((deck.value?.checks_custom?.focus ?? 0.25) * 1500, 250), 3000)
			: ({ minimal: 3000, light: 1500, balanced: 400, fast: 250 }[checks] ?? 400);
	useEffect(() => {
		const seen = new Map<string, { sample: string; changed: number; launches?: Record<string, number>; pending: Set<string>; away?: number }>();
		const heldAt = new Map<string, number>();
		const touch = () => (touched.current = Date.now());
		window.addEventListener("pointerdown", touch, true);
		const id = setInterval(() => {
			const d = deck.value,
				choice = profileChoice.value;
			if (!d?.profiles?.length || editing.value || !online.value) return;
			const busy = Date.now() - touched.current < 5000 || !!sheet.value || !!banner.value?.approval_id || (state.value.agents?.attention ?? 0) > 0;
			const now = Date.now(),
				auto = autoMachine();
			readings();
			const machines = machinesInSight()
				.filter((m) => d.profiles!.some((p) => watches(p, m, auto)))
				.map((m) => {
					const s = seen.get(m) ?? { sample: "", changed: now, pending: new Set<string>() };
					seen.set(m, s);
					const system = systemOf(m);
					const current = system?.profile_launches as Record<string, number> | undefined;
					if (current) {
						if (s.launches) for (const [app, event] of Object.entries(current)) if (event && s.launches[app] !== event) s.pending.add(app);
						s.launches = current;
					}
					if (!choice.follow || choice.locked) s.pending.clear();
					const front = frontOf(system),
						sample = JSON.stringify(front),
						steady = sample === s.sample;
					if (!steady) s.changed = now;
					s.sample = sample;
					s.away = system ? undefined : (s.away ?? now);
					return { ...front, id: m, started: [...s.pending], changed: s.changed, steady, gone: s.away !== undefined && now - s.away > GONE_MS };
				});
			const next = followAll(
				eligible(d.profiles, (only) => testAll(state.value, only.conds, only.join), lingering(heldAt, now)),
				machines,
				auto,
				choice,
				busy
			);
			if (!busy) for (const m of machines) if (m.steady) seen.get(m.id)!.pending.clear();
			if (next !== choice) {
				const switched = activeProfile(d.profiles, next, d.defaultProfile) !== effectiveProfile.value;
				profileChoice.value = next;
				if (switched) openProfile();
			}
		}, every);
		return () => {
			clearInterval(id);
			window.removeEventListener("pointerdown", touch, true);
		};
	}, [every]);
}

function SheetLayer() {
	const current = sheet.value;
	const last = useRef(current);
	const box = useRef<HTMLDivElement>(null);
	// What changed while the sheet was not drawn would glide in now. It lands at once, as if the sheet had stayed drawn.
	if (current && box.current?.classList.contains("gone")) {
		box.current.classList.remove("gone");
		box.current.dispatchEvent(new Event("wake"));
		for (const a of box.current.getAnimations({ subtree: true })) if (Number.isFinite(a.effect?.getComputedTiming().endTime)) a.finish();
	}
	if (current) last.current = current;
	useEffect(() => {
		if (current) return;
		const id = setTimeout(() => box.current?.classList.add("gone"), 400);
		return () => clearTimeout(id);
	}, [current]);
	useEffect(() => {
		if (!current) return;
		const onKey = (e: KeyboardEvent) => e.key === "Escape" && closeSheet();
		window.addEventListener("keydown", onKey);
		return () => window.removeEventListener("keydown", onKey);
	}, [current]);
	const shown = last.current;
	const Component = shown?.component;
	return (
		<div ref={box} class={`sheet${current ? " show" : ""}`} role="dialog" aria-modal="true" aria-hidden={!current} inert={!current} data-noswipe>
			{Component && <Component {...shown!.props} close={closeSheet} />}
			<button class="sheet-close" aria-label={t("editor.close")} onClick={closeSheet}>
				<Icon name="x" size={24} />
			</button>
		</div>
	);
}

let updatesTold = false;

function useUpdatesBanner() {
	const list = [
		...((state.value.extension_updates ?? []) as { title: string; to: { version: string } }[]).map((u) => `${u.title} ${u.to.version}`),
		...((state.value.share_updates ?? []) as { title: string }[]).map((u) => u.title),
	];
	useEffect(() => {
		if (updatesTold || !list.length || banner.value) return;
		updatesTold = true;
		const names = list.join(", ");
		banner.value = {
			id: "extension-updates",
			app: "DashHub",
			title: t("hub.ext_updates_title"),
			body: t(hosting.value === "server" ? "hub.ext_updates_body_server" : "hub.ext_updates_body", { names }),
			time: Date.now() / 1000,
		};
	}, [list.join("\n"), banner.value]);
}

export function Deck() {
	const d = deck.value;
	const track = useRef<HTMLDivElement>(null);
	const swipe = useRef<{ x: number; y: number; on: boolean; warm?: boolean; t?: number } | null>(null);
	useTheme(d);
	const dim = useIdle(d?.idle.seconds ?? 0, !editing.value, Boolean(d?.idle.wake_only));
	useEffect(() => void (dimmed.value = dim), [dim]);
	useFollow();
	useUpdatesBanner();
	// The Android app has already shown its own opening screen.
	const [intro, setIntro] = useState(!companionScreen);
	const [navFor, setNavFor] = useState<string | null>(null);
	const profileId = effectiveProfile.value;
	useEffect(() => {
		const id = setTimeout(() => setIntro(false), INTRO_MS);
		return () => clearTimeout(id);
	}, []);
	useEffect(() => setNavFor((shown) => (shown === profileId ? shown : null)), [profileId]);
	// Only the page on screen is drawn. Its neighbours come back for the time of a swipe or a slide.
	const slideMs = SLIDE_MS[d?.transition ?? "normal"] ?? SLIDE_MS.normal;
	const [near, setNear] = useState<[number, number] | null>(null);
	const [full, canFull, toggleFull] = useFullscreen();
	const settling = useRef(0);
	const settle = () => {
		clearTimeout(settling.current);
		settling.current = window.setTimeout(
			() => {
				setNear(null);
				if (track.current) track.current.style.transition = "";
			},
			(slideMs || RELEASE_MS) + 80
		);
	};
	const at = Math.min(pageIndex.value, Math.max(0, shownPages.value.length - 1));
	const from = useRef(at);
	useLayoutEffect(() => {
		const was = from.current;
		from.current = at;
		if (was === at || !slideMs) return;
		setNear((n) => [Math.min(was, at, n?.[0] ?? at), Math.max(was, at, n?.[1] ?? at)]);
		settle();
	}, [at]);
	useEffect(() => () => clearTimeout(settling.current), []);
	const rail = useRef<HTMLElement>(null);
	const booted = Boolean(d && !intro);
	useEffect(() => {
		const bar = rail.current;
		if (!bar) return;
		// Not scrollIntoView: it can scroll the whole deck, and it ignores the sticky end buttons that cover the last page.
		const reveal = () => {
			const on = bar.querySelector(".rail-btn.on")?.getBoundingClientRect();
			if (!on) return;
			const box = bar.getBoundingClientRect();
			const end = bar.querySelector(".rail-end")?.getBoundingClientRect();
			const row = getComputedStyle(bar).flexDirection === "row";
			const from = (row ? box.left : box.top) + 12;
			const to = row ? (end?.width ? end.left : box.right - 12) : (end?.height ? end.top : box.bottom) - 12;
			const [start, stop] = row ? [on.left, on.right] : [on.top, on.bottom];
			const by = stop > to ? stop - to : Math.min(0, start - from);
			if (by) bar.scrollBy(row ? { left: by } : { top: by });
		};
		reveal();
		const watch = new ResizeObserver(reveal);
		watch.observe(bar);
		return () => watch.disconnect();
	}, [at, booted]);
	if (!d || intro) return <Boot text={t("hub.connecting_to_pc")} />;

	const pages = shownPages.value;
	const count = pages.length;
	const profile = d.profiles?.find((p) => p.id === profileId);
	const immersive = !editing.value && hidesNav(profile, navFor);
	const index = Math.min(pageIndex.value, count - 1);
	const shift = (dx: number, animate: boolean) => {
		const el = track.current;
		if (!el) return;
		// A released drag always glides, even with page animations off: a jump under the finger reads as a bug.
		el.style.transition = animate ? (slideMs ? "" : `transform ${RELEASE_MS}ms var(--ease)`) : "none";
		el.style.transform = `translateX(calc(${-index * 100}% + ${dx}px))`;
	};

	return (
		<div
			class={`deck deck-enter${immersive ? " immersive" : ""}${phone.value ? " phone" : ""}${backdrop(d.theme) ? " photo" : ""}`}
			data-side={d.screen?.side ?? (phone.value ? "bottom" : "left")}
			style={{ "--slide": `${slideMs}ms`, "--rail": `${d.screen?.size ?? 60}px`, ...backdrop(d.theme) }}>
			{immersive && (
				<button type="button" class="nav-show" data-noswipe aria-label={t("hub.show_navigation")} title={t("hub.show_navigation")} onClick={() => setNavFor(profile!.id)}>
					<Icon name="menu" size={20} />
					{!online.value && <span class="nav-show-off" />}
				</button>
			)}
			<nav class="rail" ref={rail} aria-label={t("editor.pages")} hidden={immersive}>
				{(d.profiles?.length ?? 0) > 0 && !pinnedPages.value.length && (
					<button
						type="button"
						class={`rail-btn rail-profile${profileChoice.value.locked ? " locked" : ""}`}
						aria-label={t("hub.profile_name", { name: profile?.name ?? t("hub.all_pages") })}
						title={profile?.name ?? t("hub.all_pages")}
						onClick={() => openSheet(ProfileSheet)}>
						<Icon name="layers" size={22} />
					</button>
				)}
				{pages.map((p, i) => (
					<button
						key={p.id}
						class={`rail-btn${i === index ? " on" : ""}`}
						aria-label={p.name}
						aria-current={i === index ? "page" : undefined}
						onClick={() => goToPage(i)}>
						<Icon name={p.icon} size={24} />
					</button>
				))}
				<div class="rail-end">
					{canFull && (
						<button
							type="button"
							class={`rail-btn rail-fs${full ? " on" : ""}`}
							aria-pressed={full}
							aria-label={t("hub.fullscreen")}
							title={t("hub.fullscreen")}
							onClick={toggleFull}>
							<Icon name="fullscreen" size={22} />
						</button>
					)}
					{companionScreen && !editing.value ? (
						<a
							class="rail-btn rail-editor rail-companion"
							href={companionHome ? "/_companion/apps" : "/_companion/settings"}
							data-noswipe
							aria-label={t(companionHome ? "android.all_apps" : "android.screen_settings")}
							title={t(companionHome ? "android.all_apps" : "android.screen_settings")}>
							<Icon name={companionHome ? "app" : "settings"} size={22} />
						</a>
					) : (
						access.value === "admin" && (
							<a class="rail-btn rail-editor" href="/edit" aria-label={t("setup.open_the_editor")} title={t("setup.open_the_editor")}>
								<Icon name="settings" size={22} />
							</a>
						)
					)}
					{access.value === "view" && (
						<button
							type="button"
							class="rail-btn rail-view"
							aria-label={t("hub.screen_shows_only")}
							title={t("hub.screen_shows_only")}
							onClick={() => say(t(hosting.value === "server" ? "hub.this_screen_can_only_view_server" : "hub.this_screen_can_only_view"))}>
							<Icon name="lock" size={20} />
						</button>
					)}
					{!online.value && (
						<span class="rail-off" title={t(hosting.value === "server" ? "hub.lost_connection_to_server" : "hub.lost_connection_to_pc")}>
							<Icon name="alert" size={20} />
						</span>
					)}
					{!editing.value && profile?.immersive && navFor === profile.id && (
						<button
							type="button"
							class="rail-btn rail-immersive"
							aria-label={t("hub.hide_navigation")}
							title={t("hub.hide_navigation")}
							onClick={() => setNavFor(null)}>
							<Icon name="fullscreen" size={22} />
						</button>
					)}
				</div>
			</nav>
			<main
				class="pages"
				onPointerDown={(e) => {
					if (!(e.target as HTMLElement).closest("[data-noswipe]")) swipe.current = { x: e.clientX, y: e.clientY, on: false };
				}}
				onPointerMove={(e) => {
					const s = swipe.current;
					if (!s) return;
					let dx = e.clientX - s.x;
					const dy = e.clientY - s.y,
						across = Math.abs(dx) > Math.abs(dy) * 1.5;
					// The neighbours are drawn a few pixels before the page moves, so that cost never lands on the first frame.
					if (!s.warm && Math.abs(dx) > 3 && across) {
						s.warm = true;
						clearTimeout(settling.current);
						setNear([index - 1, index + 1]);
					}
					if (!s.on && Math.abs(dx) > 8 && across) {
						s.on = true;
						s.t = e.timeStamp;
						s.x = e.clientX;
						dx = 0;
					}
					if (s.on) shift((index === 0 && dx > 0) || (index === count - 1 && dx < 0) ? dx / 4 : dx, false);
				}}
				onPointerUp={(e) => {
					const s = swipe.current;
					swipe.current = null;
					if ((s?.warm || near) && !s?.on) settle();
					if (!s?.on) return;
					const dx = e.clientX - s.x;
					shift(0, true);
					settle();
					const far = Math.min(Math.max(e.currentTarget.clientWidth * 0.18, 60), 180);
					const flick = Math.abs(dx) > 30 && e.timeStamp - (s.t ?? 0) < 300;
					if (Math.abs(dx) > far || flick) goToPage(Math.min(count - 1, Math.max(0, index + (dx < 0 ? 1 : -1))));
				}}
				onPointerCancel={() => {
					swipe.current = null;
					shift(0, true);
					settle();
				}}>
				<div class={`track${near ? " moving" : ""}`} ref={track} style={{ transform: `translateX(${-index * 100}%)` }}>
					{pages.map((p, i) => {
						const live = i === index || (near !== null && i >= near[0] && i <= near[1]);
						return (
							<section key={p.id} class={`page${live ? "" : " away"}`} aria-label={p.name} aria-hidden={i !== index} inert={i !== index || Boolean(sheet.value)}>
								{p.widgets.length ? (
									<PageGrid page={p} live={live} />
								) : (
									<div class="page-empty">
										<Icon name="grid" size={40} />
										<strong>{t("hub.page_empty")}</strong>
										<span>{t(`hub.page_empty_hint${hosting.value === "server" ? "_server" : ""}`)}</span>
									</div>
								)}
							</section>
						);
					})}
				</div>
			</main>
			<SheetLayer />
			<KeyboardLayer />
			<NumpadLayer />
			<Banner />
			<div class={`toast${toast.value ? " show" : ""}`} role="status">
				{toast.value}
			</div>
			<Standby d={d} on={dim} />
			<LinkLayer covered={companionScreen} />
		</div>
	);
}

import { signal } from "@preact/signals";
import { useEffect, useLayoutEffect, useRef, useState } from "preact/hooks";
import { backdrop, shownLook, useTheme } from "../core/appearance";
import { fitAhead, followFits } from "../core/fit";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { KeyboardLayer } from "../core/keyboard";
import { resolve, testAll } from "../core/logic";
import { Boot } from "../core/logo";
import { NumpadLayer } from "../core/numpad";
import { activeProfile, dotsSide, eligible, followAll, navOf, lingering, pick, watches } from "../core/profiles";
import { faceFor, openNotification } from "../core/registry";
import {
	access,
	autoMachine,
	banner,
	called,
	closeSheet,
	deck,
	dimmed,
	editing,
	covered,
	effectiveProfile,
	foreground,
	frontOf,
	goToPage,
	hosting,
	link,
	machinesInSight,
	online,
	openProfile,
	openSheet,
	pageIndex,
	pinnedPages,
	pinnedProfile,
	profileChoice,
	profileSwitched,
	readings,
	say,
	sheet,
	shownPages,
	live as state,
	systemOf,
	toast,
	type Deck as DeckConfig,
	type Page,
	type Widget,
} from "../core/store";
import { type Side } from "../core/theme";
import { useClock } from "../core/useClock";
import { Approval } from "../widgets/Approval";
import { isShown, ownLayout, PageGrid, phone } from "./PageGrid";
import { LinkLayer } from "./SleepFace";
import { SaverFace } from "./Saver";
import { saverAt, swallow } from "./idle";
import { pullIn } from "./pull";
import { holdNew, holdPage, releasePage } from "./still";
import { laid, viewOf } from "../core/layout/screens";

const companionQuery = new URLSearchParams(location.search);
export const companionScreen = companionQuery.get("companion") === "1";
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

// A phone in the hand or on its stand, either way up. A narrow window on a PC is not one.
const pocket = matchMedia("(pointer: coarse) and (orientation: portrait) and (max-width: 499px), (pointer: coarse) and (orientation: landscape) and (max-height: 499px)");
const handheld = signal(pocket.matches);
pocket.addEventListener("change", () => (handheld.value = pocket.matches));

const INTRO_MS = 1500;
const RELEASE_MS = 180;
const NAV_MS = 6000;
const PULL_PX = 14;
const MAX_DOTS = 10;
const MAX_KEPT = 10;
const BESIDE_MS = 250;
const DRAW_MS = 60;
const REST_MS = 700;
const WARM_MS = 250;
export const SLIDE_MS: Record<string, number> = { normal: 320, fast: 150, none: 0 };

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
			if (dimmed.current && wakeOnly) swallow(e);
			setDim(false);
		};
		window.addEventListener("pointerdown", touch, true);
		let calls = called.peek();
		const stop = called.subscribe((n) => {
			if (n === calls) return;
			calls = n;
			clearTimeout(timer);
			timer = window.setTimeout(() => setDim(true), seconds * 1000);
			setDim(false);
		});
		return () => {
			stop();
			clearTimeout(timer);
			window.removeEventListener("pointerdown", touch, true);
		};
	}, [seconds, enabled, wakeOnly]);
	return dim;
}

const pageEl = (id: string) => document.getElementById(`page-${id}`);
/** A picture of a hidden page is only asked for once it shows. Those of a page that is laid out come before, without the ones further down a list. */
function loadAhead(page: HTMLElement) {
	for (const img of page.querySelectorAll<HTMLImageElement>('img[loading="lazy"]')) {
		const a = img.getBoundingClientRect();
		const b = img.closest(".tile")?.getBoundingClientRect();
		if (b && a.right > b.left && a.left < b.right && a.bottom > b.top && a.top < b.bottom) img.loading = "eager";
	}
}
const leavePages = () => {
	const el = document.activeElement as HTMLElement | null;
	if (el?.closest(".pages")) el.blur();
};
// Making a page inert restyles all of it, which a slow screen shows. Only a keyboard needs it: a touch cannot reach a hidden page.
const tabbing = signal(false);
addEventListener("keydown", (e) => e.key === "Tab" && (tabbing.value = true), true);

/**
 * Draws the page on screen alone. Once nobody touches the screen, the others are laid out one by one and stay so: a page that is
 * ready comes at once, while one hidden by the browser is styled anew each time, up to a second on a Nest Hub.
 */
function usePages(at: number, pages: Page[], busy: boolean) {
	const [rest, setRest] = useState(-2);
	const [, redraw] = useState({});
	const kept = useRef<string[]>([]);
	const drawn = useRef(new Set<string>());
	const here = pages[at]?.id;
	if (here && kept.current[0] !== here) kept.current = [here, ...kept.current.filter((id) => id !== here)].slice(0, MAX_KEPT);
	useLayoutEffect(() => {
		leavePages();
		const page = here && pageEl(here);
		if (!page) return;
		releasePage(page);
		followFits(page, true);
	}, [here]);
	// The tiles of the other pages are made one page at a time: all at once, they would hold back the first picture.
	useEffect(() => {
		if (busy) return;
		drawn.current.forEach((id) => pages.some((p) => p.id === id) || drawn.current.delete(id));
		let timer = 0;
		const make = () => {
			const page = pages.find((p) => !drawn.current.has(p.id));
			if (!page) return;
			drawn.current.add(page.id);
			redraw({});
			timer = window.setTimeout(make, DRAW_MS);
		};
		timer = window.setTimeout(make, DRAW_MS);
		return () => clearTimeout(timer);
	}, [pages, busy]);
	useEffect(() => {
		if (busy) return;
		let timer = 0;
		const next = () => {
			const [near] = pages
				.map((p, i) => ({ id: p.id, far: Math.abs(i - at) }))
				.filter((p) => !kept.current.includes(p.id))
				.sort((a, b) => a.far - b.far);
			if (!near || kept.current.length >= MAX_KEPT) return;
			timer = window.setTimeout(() => {
				kept.current.push(near.id);
				redraw({});
				timer = window.setTimeout(() => {
					const page = pageEl(near.id);
					if (page) {
						fitAhead(page);
						loadAhead(page);
						holdPage(page);
					}
					next();
				}, 50);
			}, WARM_MS);
		};
		const wait = () => {
			clearTimeout(timer);
			timer = window.setTimeout(next, REST_MS);
		};
		// The pages beside are drawn for the finger to move them at once. Not with the page itself, which would come after them.
		const beside = window.setTimeout(() => setRest(at), BESIDE_MS);
		kept.current = kept.current.filter((id) => pages.some((p) => p.id === id));
		const still = window.setTimeout(() => {
			for (const id of kept.current) {
				const page = id !== here && pageEl(id);
				if (!page) continue;
				holdPage(page);
				followFits(page, false);
			}
		}, REST_MS);
		wait();
		window.addEventListener("pointerdown", wait, true);
		return () => {
			clearTimeout(timer);
			clearTimeout(beside);
			clearTimeout(still);
			window.removeEventListener("pointerdown", wait, true);
		};
	}, [at, pages, busy]);
	return { rest, kept: kept.current, drawn: drawn.current };
}

function Standby({ d, on }: { d: DeckConfig; on: boolean }) {
	const now = useClock(on, 30000);
	const mode = saverAt(d.idle, now, d.screen?.saver);
	const calls = useRef<number | null>(null);
	// Before the paint: an order that comes right as the screen saver shows must not pass for one of before.
	useLayoutEffect(() => {
		if (on) calls.current = called.peek();
		else if (calls.current === called.peek() && d.idle.wake === "home") openProfile();
	}, [on]);
	const dims = on && mode === "dim";
	const saver = on && !dims ? mode : "";
	const box = useRef<HTMLDivElement>(null);
	const [edge, setEdge] = useState<(() => number) | null>(null);
	const [, redraw] = useState({});
	const pet = useRef(false);
	pet.current = on ? saver === "pet" && !!faceFor("pet") : pet.current;
	useLayoutEffect(() => {
		if (on || !pet.current || !box.current) return;
		const gone = () => {
			pet.current = false;
			setEdge(null);
			redraw({});
		};
		// Under the screen of a PC that does not answer, nobody sees it go.
		if (link.value !== "up") return gone();
		const from = pullIn(box.current, gone);
		if (from() > 0) setEdge(() => from);
	}, [on]);
	useLayoutEffect(() => {
		if (saver) document.documentElement.dataset.covered = saver;
		covered.value = Boolean(saver);
		return () => {
			delete document.documentElement.dataset.covered;
			covered.value = false;
		};
	}, [saver]);
	return (
		<>
			<div class={`dim${dims && d.idle.wake_only ? " on" : ""}`} style={{ opacity: dims ? 1 - (d.idle.level ?? 0.2) : 0 }} />
			{(saver || pet.current) && <SaverFace box={box} idle={d.idle} mode={saver || "pet"} wakes={d.idle.wake_only || pet.current} edge={(!on && edge) || undefined} />}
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
			if (!d?.profiles?.length || pinnedProfile.value || editing.value || !online.value) return;
			const busy = Date.now() - touched.current < 5000 || (!!sheet.value && !sheet.value.owner) || !!banner.value?.approval_id || (state.value.agents?.attention ?? 0) > 0;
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
				if (switched) profileSwitched();
			}
		}, every);
		return () => {
			clearInterval(id);
			window.removeEventListener("pointerdown", touch, true);
		};
	}, [every]);
}

/** Whether this widget is on the page this screen shows. A stack counts whichever of its widgets is in front. */
function onScreen(id: string) {
	const pages = shownPages.value,
		holds = (w: Widget): boolean => isShown(w) && (w.id === id || (Array.isArray(w.children) && w.children.some(holds)));
	return Boolean(pages[Math.min(pageIndex.value, pages.length - 1)]?.widgets.some(holds));
}

export function SheetLayer() {
	const current = sheet.value;
	const orphan = Boolean(current?.owner && !onScreen(current.owner));
	useLayoutEffect(() => {
		if (orphan) closeSheet();
	}, [orphan]);
	const last = useRef(current);
	const box = useRef<HTMLDivElement>(null);
	// What changed while the sheet was not drawn would glide in now. It lands at once, as if the sheet had stayed drawn.
	if (current && box.current?.classList.contains("gone")) {
		box.current.classList.remove("gone");
		box.current.dispatchEvent(new Event("wake"));
		for (const a of box.current.getAnimations({ subtree: true })) if (Number.isFinite(a.effect?.getComputedTiming().endTime)) a.finish();
	}
	if (current) last.current = current;
	// Before the next picture, or a sheet opened again on a slow screen would be hidden by the end of the last one.
	useLayoutEffect(() => {
		if (current) return;
		const id = setTimeout(() => box.current?.classList.add("gone"), 400);
		return () => clearTimeout(id);
	}, [current]);
	useLayoutEffect(() => {
		if (!current) return;
		leavePages();
		const onKey = (e: KeyboardEvent) => e.key === "Escape" && closeSheet();
		window.addEventListener("keydown", onKey);
		return () => window.removeEventListener("keydown", onKey);
	}, [current]);
	const shown = last.current;
	const Component = shown?.component;
	return (
		<div ref={box} class={`sheet${current ? " show" : ""}`} role="dialog" aria-modal="true" aria-hidden={!current} inert={!current} data-noswipe>
			{Component && <Component {...shown!.props} close={closeSheet} />}
			<button class="sheet-close" aria-label={t("hub.close")} onClick={closeSheet}>
				<Icon name="x" size={24} />
			</button>
		</div>
	);
}

// Always there, even empty: a screen reader stays silent on a live region added with its text.
export function ToastLayer() {
	return (
		<div class={`toast${toast.value ? " show" : ""}`} role="status">
			{toast.value}
		</div>
	);
}

export const OPENS: Record<Side, string> = { left: "chevron-right", right: "chevron-left", top: "chevron-down", bottom: "chevron-up" };

export function NavDots({ count, index }: { count: number; index: number }) {
	return (
		<span class={`nav-dots${online.value ? "" : " off"}`}>
			{count <= MAX_DOTS ? Array.from({ length: count }, (_, i) => <i key={i} class={i === index ? "on" : undefined} />) : <i class="on" />}
		</span>
	);
}

/**
 * Whether something between `el` and `root` needs the drag that would change the page: a slider, content that scrolls that way,
 * or a gesture of its own (`data-noswipe`, or `data-noswipe="x"` for sideways only). On a list, `data-noswipe` counts only while it scrolls that way.
 */
function keepsSwipe(el: HTMLElement | null, root: HTMLElement, vertical: boolean) {
	for (; el && el !== root; el = el.parentElement) {
		if (el.matches(`input[type="range"], [role="slider"]${vertical ? "" : ":not(.slider)"}`)) return true;
		const { overflowX, overflowY, touchAction } = getComputedStyle(el);
		const list = /auto|scroll/;
		// A list made to scroll one way can be a few pixels too wide the other way, where no finger can move it.
		const long = touchAction !== (vertical ? "pan-x" : "pan-y") && (vertical ? el.scrollHeight > el.clientHeight + 1 : el.scrollWidth > el.clientWidth + 1);
		if (long && list.test(vertical ? overflowY : overflowX) && !el.classList.contains("page")) return true;
		const own = el.dataset.noswipe;
		if (own !== undefined && own !== (vertical ? "x" : "y") && !list.test(overflowX + overflowY)) return true;
	}
	return false;
}

/** A swipe made inside a frame, whose touches never reach the deck. */
export function swipeFrom(frame: HTMLElement, x: number, y: number) {
	const page = frame.closest<HTMLElement>(".page");
	const vertical = frame.closest<HTMLElement>(".deck")?.dataset.swipe === "y";
	const [along, across] = vertical ? [y, x] : [x, y];
	if (editing.value || !page || !(Math.abs(along) >= 60 && Math.abs(along) > Math.abs(across) * 1.5)) return;
	if (keepsSwipe(frame, page, vertical) || (vertical && page.scrollHeight > page.clientHeight + 1)) return;
	goToPage(pageIndex.value + (along < 0 ? 1 : -1));
}

/** The edge of a screen whose navigation is hidden. A tap or a swipe inwards brings the bar back. */
function NavGrip({ side, dots, count, index, onOpen }: { side: Side; dots: boolean; count: number; index: number; onOpen: () => void }) {
	const from = useRef<number | null>(null);
	const upright = side === "left" || side === "right";
	const inwards = side === "left" || side === "top" ? 1 : -1;
	const at = (e: PointerEvent) => (upright ? e.clientX : e.clientY) * inwards;
	return (
		<button
			type="button"
			class="nav-grip"
			aria-label={t("hub.show_navigation")}
			title={t("hub.show_navigation")}
			onPointerDown={(e) => {
				from.current = at(e);
				e.currentTarget.setPointerCapture(e.pointerId);
			}}
			onPointerMove={(e) => {
				if (from.current === null || at(e) - from.current < PULL_PX) return;
				from.current = null;
				onOpen();
			}}
			onPointerUp={() => (from.current = null)}
			onPointerCancel={() => (from.current = null)}
			onClick={onOpen}>
			{dots && <NavDots count={count} index={index} />}
		</button>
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

/** `ready` once the code of the extensions is there. The first page is drawn under the opening screen. */
export function Deck({ ready = true }: { ready?: boolean }) {
	// The Android app has already shown its own opening screen.
	const [intro, setIntro] = useState(!companionScreen);
	useEffect(() => {
		const id = setTimeout(() => setIntro(false), INTRO_MS);
		return () => clearTimeout(id);
	}, []);
	const up = Boolean(deck.value && ready);
	return (
		<>
			<Pages up={up} enter={!intro} />
			{(!up || intro) && <Boot text={ready ? t("hub.connecting_to_pc") : "\u00a0"} />}
		</>
	);
}

function Pages({ up, enter }: { up: boolean; enter: boolean }) {
	const d = deck.value;
	const track = useRef<HTMLDivElement>(null);
	const swipe = useRef<{ x: number; y: number; on: boolean; warm?: boolean; t?: number } | null>(null);
	const swiped = useRef(false);
	const pull = useRef<{ x: number; y: number; first: boolean; last: boolean } | null>(null);
	useTheme(d);
	const petting = !!d && saverAt(d.idle, new Date(), d.screen?.saver) === "pet" && !!faceFor("pet");
	const dim = useIdle(d?.idle.seconds ?? 0, !editing.value, Boolean(d?.idle.wake_only) || petting);
	useEffect(() => void (dimmed.value = dim), [dim]);
	useFollow();
	useUpdatesBanner();
	const [navOpen, setNavOpen] = useState(false);
	const profileId = effectiveProfile.value;
	const held = pinnedProfile.value ?? pinnedPages.value.join();
	const heldBefore = useRef(held);
	useEffect(() => {
		if (heldBefore.current !== held) openProfile();
		heldBefore.current = held;
	}, [held]);
	const at = Math.min(pageIndex.value, Math.max(0, shownPages.value.length - 1));
	useEffect(() => setNavOpen(false), [profileId, at]);
	useEffect(() => {
		if (!navOpen) return;
		let timer = 0;
		const later = () => {
			clearTimeout(timer);
			timer = window.setTimeout(() => setNavOpen(false), NAV_MS);
		};
		later();
		const bar = rail.current;
		for (const type of ["pointerdown", "scroll", "keydown"]) bar?.addEventListener(type, later);
		return () => {
			clearTimeout(timer);
			for (const type of ["pointerdown", "scroll", "keydown"]) bar?.removeEventListener(type, later);
		};
	}, [navOpen]);
	// Only the page on screen is drawn, and on a touch screen the ones beside it once it is settled. Neighbours come back for the time of a swipe or a slide.
	const slideMs = SLIDE_MS[d?.transition ?? "normal"] ?? SLIDE_MS.normal;
	const [near, setNear] = useState<[number, number] | null>(null);
	const [full, canFull, toggleFull] = useFullscreen();
	const settling = useRef(0);
	const rail = useRef<HTMLElement>(null);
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
	const from = useRef(at);
	useLayoutEffect(() => {
		const was = from.current;
		from.current = at;
		if (was === at || !slideMs) return;
		setNear((n) => [Math.min(was, at, n?.[0] ?? at), Math.max(was, at, n?.[1] ?? at)]);
		settle();
	}, [at]);
	useEffect(() => () => clearTimeout(settling.current), []);
	useEffect(() => {
		const el = track.current;
		for (const type of ["animationstart", "transitionrun"]) el?.addEventListener(type, holdNew);
		return () => {
			for (const type of ["animationstart", "transitionrun"]) el?.removeEventListener(type, holdNew);
		};
	}, [up]);
	const { rest, kept, drawn } = usePages(at, shownPages.value, !up || editing.value);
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
	}, [at, up]);
	if (!d || !up) return null;

	const pages = shownPages.value;
	const count = pages.length;
	const profile = d.profiles?.find((p) => p.id === profileId);
	const nav = navOf({ screen: d.screen, profile, theme: d.theme, look: shownLook.value, handheld: handheld.value });
	const immersive = !editing.value && nav.bar !== "show";
	const side = nav.side ?? (phone.value || (immersive && handheld.value) ? "bottom" : "left");
	const covered = immersive && !navOpen;
	const dotsAt = dotsSide(nav, side);
	const apart = nav.dots && dotsAt !== side;
	const vertical = nav.swipe === "y";
	const current = pages[Math.min(pageIndex.value, count - 1)];
	const own = current && ownLayout(current);
	const long = !!current && !!viewOf(own ? laid<Widget, Page>(current, own) : current);
	// A page that scrolls leaves the vertical drags to the browser: the page changes once its end is reached.
	const scrolls = vertical && long;
	const along = (e: { clientX: number; clientY: number }) => (vertical ? e.clientY : e.clientX);
	const index = Math.min(pageIndex.value, count - 1);
	const shift = (dx: number, animate: boolean) => {
		const el = track.current;
		if (!el) return;
		// A released drag always glides, even with page animations off: a jump under the finger reads as a bug.
		el.style.transition = animate ? (slideMs ? "" : `transform ${RELEASE_MS}ms var(--ease)`) : "none";
		el.style.transform = `translate${vertical ? "Y" : "X"}(calc(${-index * 100}% + ${dx}px))`;
	};

	return (
		<div
			class={`deck${enter ? " deck-enter" : ""}${immersive ? " immersive" : ""}${immersive && navOpen ? " nav-open" : ""}${phone.value ? " phone" : ""}${long ? " page-scrolls" : ""}${nav.slim ? " slim-nav" : ""}${nav.dots && !apart ? " dot-nav" : ""}${backdrop(d.theme) ? " photo" : ""}`}
			data-side={side}
			data-swipe={nav.swipe ?? "x"}
			style={{ "--slide": `${slideMs}ms`, "--rail": `${d.screen?.size ?? nav.size}px`, ...backdrop(d.theme) }}>
			{immersive &&
				(nav.bar === "button" ? (
					!navOpen && (
						<button type="button" class="nav-tab" data-noswipe aria-label={t("hub.show_navigation")} title={t("hub.show_navigation")} onClick={() => setNavOpen(true)}>
							<span class={online.value ? undefined : "off"}>
								{nav.dots && !apart && <NavDots count={count} index={index} />}
								<Icon name={OPENS[side]} size={18} />
							</span>
						</button>
					)
				) : (
					<NavGrip side={side} dots={nav.dots && !apart} count={count} index={index} onOpen={() => setNavOpen(true)} />
				))}
			{immersive && navOpen && (
				<button type="button" class="nav-scrim" aria-label={t("hub.hide_navigation")} title={t("hub.hide_navigation")} onClick={() => setNavOpen(false)} />
			)}
			<nav class="rail" ref={rail} aria-label={t("hub.pages")} inert={covered} aria-hidden={covered}>
				{(d.profiles?.length ?? 0) > 0 && !pinnedPages.value.length && !pinnedProfile.value && !d.screen?.hide_profiles && (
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
							aria-label={t(companionHome ? "hub.all_apps" : "hub.screen_settings")}
							title={t(companionHome ? "hub.all_apps" : "hub.screen_settings")}>
							<Icon name={companionHome ? "app" : "settings"} size={22} />
						</a>
					) : (
						access.value === "admin" && (
							<a class="rail-btn rail-editor" href="/edit" aria-label={t("hub.open_the_editor")} title={t("hub.open_the_editor")}>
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
				</div>
			</nav>
			<main
				class="pages"
				onPointerDown={(e) => {
					const on = e.target as HTMLElement;
					if ((scrolls && e.pointerType === "touch") || keepsSwipe(on, e.currentTarget, vertical)) return;
					swipe.current = { x: e.clientX, y: e.clientY, on: false };
				}}
				onPointerMove={(e) => {
					const s = swipe.current;
					if (!s) return;
					let dx = vertical ? e.clientY - s.y : e.clientX - s.x;
					const dy = vertical ? e.clientX - s.x : e.clientY - s.y,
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
						s.y = e.clientY;
						dx = 0;
					}
					if (s.on) shift((index === 0 && dx > 0) || (index === count - 1 && dx < 0) ? dx / 4 : dx, false);
				}}
				onPointerUp={(e) => {
					const s = swipe.current;
					swipe.current = null;
					if ((s?.warm || near) && !s?.on) settle();
					if (!s?.on) return;
					// A mouse still sends a click to the button it dragged the page from.
					swiped.current = true;
					setTimeout(() => (swiped.current = false));
					const dx = along(e) - (vertical ? s.y : s.x);
					shift(0, true);
					settle();
					const far = Math.min(Math.max((vertical ? e.currentTarget.clientHeight : e.currentTarget.clientWidth) * 0.18, 60), 180);
					const flick = Math.abs(dx) > 30 && e.timeStamp - (s.t ?? 0) < 300;
					if (Math.abs(dx) > far || flick) goToPage(Math.min(count - 1, Math.max(0, index + (dx < 0 ? 1 : -1))));
				}}
				onPointerCancel={() => {
					swipe.current = null;
					shift(0, true);
					settle();
				}}
				onClickCapture={(e) => {
					if (!swiped.current) return;
					e.preventDefault();
					e.stopPropagation();
				}}
				onTouchMove={(e) => {
					const s = swipe.current;
					if (!s || !e.cancelable) return;
					// A list lets the browser pan it even when it has nothing to scroll, which would cancel the swipe.
					const dx = Math.abs(e.touches[0].clientX - s.x),
						dy = Math.abs(e.touches[0].clientY - s.y);
					if (s.on || (vertical ? dy > dx : dx > dy)) e.preventDefault();
				}}
				onTouchStart={(e) => {
					const on = e.target as HTMLElement;
					const page = on.closest<HTMLElement>(".page");
					pull.current = null;
					if (!scrolls || !page || e.touches.length > 1 || keepsSwipe(on, page, true)) return;
					const { clientX: x, clientY: y } = e.touches[0];
					pull.current = { x, y, first: page.scrollTop <= 1, last: page.scrollTop + page.clientHeight >= page.scrollHeight - 1 };
				}}
				onTouchEnd={(e) => {
					const s = pull.current;
					pull.current = null;
					if (!s) return;
					const dy = e.changedTouches[0].clientY - s.y;
					if (Math.abs(dy) < 60 || Math.abs(dy) < Math.abs(e.changedTouches[0].clientX - s.x) * 1.5) return;
					if (dy < 0 ? s.last : s.first) goToPage(Math.min(count - 1, Math.max(0, index + (dy < 0 ? 1 : -1))));
				}}>
				{apart &&
					(immersive ? (
						<button type="button" class="nav-spot" data-at={dotsAt} tabIndex={-1} aria-hidden="true" title={t("hub.show_navigation")} onClick={() => setNavOpen(true)}>
							<NavDots count={count} index={index} />
						</button>
					) : (
						<span class="nav-spot" data-at={dotsAt} aria-hidden="true">
							<NavDots count={count} index={index} />
						</span>
					))}
				<div class={`track${near ? " moving" : ""}`} ref={track} style={{ transform: `translate${vertical ? "Y" : "X"}(${-index * 100}%)` }}>
					{pages.map((p, i) => {
						const live = i === index || (near !== null && i >= near[0] && i <= near[1]);
						const beside = !near && Math.abs(i - rest) <= 1;
						if (live || beside || kept.includes(p.id) || editing.value) drawn.add(p.id);
						return (
							<section
								key={p.id}
								id={`page-${p.id}`}
								class={`page${live ? "" : ` away${kept.includes(p.id) ? " kept" : ""}${beside ? " beside" : ""}`}`}
								aria-label={p.name}
								aria-hidden={i !== index}
								inert={i === index ? Boolean(sheet.value) : tabbing.value}>
								{!drawn.has(p.id) ? null : p.widgets.length ? (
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
			<ToastLayer />
			<Standby d={d} on={dim && link.value === "up"} />
			<LinkLayer covered={companionScreen} />
		</div>
	);
}

import { joined, type OwnMonitor } from "./layout/desktop";
import type { Layout as Places } from "./layout/screens";
import { computed, effect, signal, type Signal } from "@preact/signals";
import type { ComponentType } from "preact";
import { DisplayFailover, probeBackup } from "./displayFailover";
import { borrowStrings, setLanguage, t, timeFormat } from "./i18n";
import { keyboardLayout, type Layout } from "./keyboard";
import { askPin } from "./numpad";
import type { Cond, State } from "./logic";
import { activeProfile, landingPage, pagesOf, pick, profileWith, restoreChoice, START, switchProfile, type Choice, type Profile } from "./profiles";
import { flatten, RELATIVE } from "./oklch";
import { loopFrom } from "./sound";
import { type Bar, type Look, type Side, type Theme } from "./theme";

export type Action = { do: string; [key: string]: any };
export type Rule = {
	name?: string;
	path: string;
	op: string;
	value?: string;
	conds?: Cond[];
	join?: "and" | "or";
	label?: string;
	icon?: string;
	color?: string;
	active?: boolean;
	/** Replaces the confirmation of the tap in this state. */
	confirm?: "none" | "tap";
};
export type Widget = { id: string; type: string; x: number; y: number; w: number; h: number; machine?: string; [key: string]: any };
export type Page = {
	id: string;
	name: string;
	icon: string;
	cols: number;
	rows: number;
	view?: number;
	widgets: Widget[];
	requires?: string;
	target?: "streamdeck" | "desktop";
	machine?: string;
	layouts?: Record<string, Places>;
	/** On the desktop: the monitor the page was laid out on, and the picture its preview shows. */ monitor?: OwnMonitor;
	image?: string;
};
export type Sequence = { id: string; name: string; actions: Action[] };
export type ApiSource = {
	id: string;
	name: string;
	method?: string;
	url?: string;
	headers?: string;
	body?: string;
	path?: string;
	map?: string;
	every?: number;
	open?: boolean;
	manual?: boolean;
	enabled?: boolean;
	whole?: boolean;
	mode?: "path" | "js";
	script?: string;
	review?: boolean;
	todo?: string[];
};
export type Deck = {
	theme: Theme;
	themes?: Look[];
	idle: Idle;
	checks?: "minimal" | "light" | "balanced" | "fast" | "custom";
	checks_custom?: { automations?: number; system?: number; focus?: number };
	transition?: "fast" | "none";
	pages: Page[];
	profiles?: Profile[];
	defaultProfile?: string;
	sequences?: Sequence[];
	apis?: ApiSource[];
	automations?: any[];
	sounds?: Record<string, string>;
	screen?: Rail & { show?: string; saver?: Saver; cast?: boolean };
	machine?: MachineInfo;
	/** What this screen is called in the layouts of the pages. */
	layout_key?: string;
	desktop?: { pages: Page[] };
	streamdeck?: { model: string; cols: number; rows: number; dials?: number; brightness: number; theme?: string; pin?: "hold"; sleep?: number };
};
export type Saver = "dim" | "clock" | "pet" | "photos" | "page" | "black";
export type Idle = {
	seconds: number;
	level: number;
	wake_only?: boolean;
	sleep?: string[];
	mode?: Saver;
	overlays?: string[];
	bg?: string;
	bg2?: string;
	image?: string;
	dim?: number;
	photos?: string[];
	every?: number;
	shuffle?: boolean;
	page?: string;
	wake?: "home";
	night?: { mode: Saver; from: string; to: string };
	/** What shows while the PC does not answer. Absent, the clock. */
	lost?: "pet" | "page" | "black";
	lost_page?: string;
	/** The widgets of that page that need the PC stay too, with their last values. */
	lost_all?: boolean;
};
export type MachineInfo = { me: string; auto: string; bound: string[] };
export type { Side };
export type Rail = { side?: Side; size?: number; bar?: Bar; hide_profiles?: boolean };
export type Field = {
	key: string;
	label: string;
	kind: string;
	default?: any;
	/** What a widget saved before this field existed does without it, when that is not the default. */
	unset?: any;
	choices?: [any, string, string?][];
	help?: string;
	source?: string;
	url?: string;
	server_only?: boolean;
	advanced?: boolean;
	quick?: boolean;
	renew?: string;
	required?: boolean;
	setup?: boolean;
	when?: string;
	multi?: boolean;
	custom?: boolean;
	rescan?: boolean;
	debounce?: number;
	min_chars?: number;
	choicesFrom?: (state: any, current: any[]) => [any, string][];
	placeholder?: string;
	error?: string;
	saved?: boolean;
	icons?: Record<string, string>;
	recommend?: string;
	programs?: boolean;
	sets?: Record<string, Record<string, any>>;
	section?: string;
	single?: boolean;
	icon?: string;
	icon_off?: string;
	/** For `devices`: the action that renames one, with its `light` and `name`. */
	rename?: string;
};
export type Meta = {
	id: string;
	label: string;
	fields: Field[];
	icon?: string;
	active?: string;
	keywords?: string[];
	/** Subcategory of its extension it is listed under. */
	section?: string;
	select?: boolean;
	/** `false`: the button waits for the PC instead of lighting at once. */
	guess?: boolean;
	value?: string;
	muted?: string;
	tap?: string;
	pool?: string;
	short?: string;
	hidden?: boolean;
};
export type Preset = { label: string; icon: string; kind: "button" | "slider" | "widget"; hidden?: boolean; keywords?: string[]; section?: string; widget: Record<string, any> };
export type WidgetMeta = {
	type: string;
	label: string;
	icon: string;
	w: number;
	h: number;
	fields: Field[];
	needs?: string[];
	keywords?: string[];
	section?: string;
	lyrics?: boolean;
	/** It still says something true while the PC does not answer. */
	offline?: boolean;
	/** What the widget only works with, said when it is added. */ note?: string;
};
export type PluginInfo = {
	id: string;
	name: string;
	icon: string;
	description: string;
	category: string;
	/** Names it is looked up by, such as the products it covers. */
	keywords?: string[];
	builtin: boolean;
	system?: boolean;
	experimental?: boolean;
	version?: string | null;
	enabled: boolean;
	// Turned on on this PC. `enabled` is also true when only the server it shows runs it.
	here?: boolean;
	status: string | null;
	status_level?: "ok" | "warn" | "error" | null;
	status_field?: string | null;
	removable?: boolean;
	load_error?: string;
	setup_help?: string;
	missing?: string[];
	actions: Meta[];
	controls: Meta[];
	widgets: WidgetMeta[];
	presets: Preset[];
	script: string | null;
	style: string | null;
	settings?: Field[];
	config?: Record<string, any>;
	secrets_set?: string[];
	opens_here?: boolean;
	strings?: Record<string, string>;
	credits?: { name: string; url: string }[];
	adds: { widgets: number; presets: number; actions: number; controls: number };
	machines?: string[];
	relayed?: boolean;
	blocked?: boolean;
	on_call?: boolean;
	/** On a server: an admin turned it off, so a page using it does not start it. */
	turned_off?: boolean;
	running?: boolean;
	used?: { tiles: number; automations: number; sequences: number };
	needs_install?: "install" | "update" | null;
	/** On, but used nowhere: a screen does not load its code. */
	asleep?: boolean;
};
export type Notif = {
	id: string | number;
	app: string;
	title: string;
	body: string;
	time: number;
	sticky?: boolean;
	approval_id?: string;
	until?: string;
	open?: { plugin: string; params: unknown };
	page?: string;
	tap?: boolean;
};
/** `owner`: the widget it belongs to. Such a sheet closes with its widget, and never keeps the screen from changing page or profile. */
export type Sheet = { component: ComponentType<any>; props: Record<string, any>; owner?: string };

export const deck = signal<Deck | null>(null);
export const state = signal<State>({});
const cells = new Map<string, Signal<unknown>>();
const names = signal("");
effect(() => {
	const next = state.value;
	names.value = Object.keys(next).join("|");
	for (const [key, cell] of cells) cell.value = next[key];
});
function cellOf(key: string) {
	let cell = cells.get(key);
	if (!cell) cells.set(key, (cell = signal<unknown>(state.peek()[key])));
	return cell;
}
const view: State = new Proxy(
	{},
	{
		get: (_, key) => (typeof key === "string" ? cellOf(key).value : undefined),
		has: (_, key) => (void names.value, key in state.peek()),
		ownKeys: () => (void names.value, Reflect.ownKeys(state.peek())),
		getOwnPropertyDescriptor: (_, key) => (typeof key === "string" && void cellOf(key).value, Reflect.getOwnPropertyDescriptor(state.peek(), key)),
	}
);
export const minute = signal(0);
setInterval(() => minute.value++, 20000);
/** The same readings as `state`, but a component is drawn again only when a key it read changes. */
export const live = {
	get value() {
		// A label such as "5 min ago" has no timer of its own, so every reader is also drawn again with the clock.
		void minute.value;
		return view;
	},
	peek: () => state.peek(),
};
export const plugins = signal<PluginInfo[]>([]);
export const hostPlatform = signal("");
export const online = signal(false);
export const banner = signal<Notif | null>(null);
const queued: Notif[] = [];
export const toast = signal<string | null>(null);
export type ToastAction = { label: string; run: () => void };
export const toastActions = signal<ToastAction[]>([]);
export const pageIndex = signal(0);
export const link = signal<"up" | "down" | "sleep">("up");
export const dimmed = signal(false);
/** The screen saver hides the pages. */
export const covered = signal(false);
const asleep = computed(() => dimmed.value || link.value === "sleep");

const CHOICE_KEY = "dashhub.profile";
const pinned = typeof location === "undefined" ? null : new URLSearchParams(location.search);
const urlProfile = pinned?.get("profile");
function savedChoice(): Choice {
	try {
		const saved = restoreChoice(JSON.parse(localStorage.getItem(CHOICE_KEY) ?? "{}"));
		// Up to 0.5.7, a profile pinned by the address was saved as a choice of this screen, which kept it once unpinned.
		return urlProfile && saved.locked && saved.active === urlProfile ? START : saved;
	} catch {
		return START;
	}
}
const urlPages = pinned?.get("pages")?.split(",") ?? [];
/** What the PC set for this screen in its settings: "profile:<id>" or "pages:<id>,<id>", for a screen whose address pins nothing.
 * DashHub itself wrote the address of a Cast screen, when the cast started: its settings are newer. */
const byAddress = () => !deck.value?.screen?.cast;
function screenShow(kind: "profile" | "pages") {
	const show = deck.value?.screen?.show ?? "";
	return show.startsWith(`${kind}:`) ? show.slice(kind.length + 1).split(",") : [];
}
export const pinnedPages = computed(() => (urlPages.length && byAddress() ? urlPages : screenShow("pages")));
/** The profile this screen is held to, by its address or by its settings: nothing on the screen or on the PC switches it. */
export const pinnedProfile = computed(() => {
	const id = (byAddress() && urlProfile) || screenShow("profile")[0];
	return deck.value?.profiles?.some((p) => p.id === id) ? id : undefined;
});
export const profileChoice = signal<Choice>(typeof localStorage === "undefined" ? START : savedChoice());
if (typeof localStorage !== "undefined")
	effect(() => {
		const { active, manual, locked, follow } = profileChoice.value;
		localStorage.setItem(CHOICE_KEY, JSON.stringify({ version: 2, active, manual, locked, follow }));
	});
export const effectiveProfile = computed(() => pinnedProfile.value ?? activeProfile(deck.value?.profiles ?? [], profileChoice.value, deck.value?.defaultProfile));
export const profileBy = computed(() => {
	const choice = profileChoice.value,
		shown = effectiveProfile.value;
	return shown && (shown === choice.automatic || shown === choice.active) ? choice.by : undefined;
});
export const enabledPlugins = computed(() => new Set(plugins.value.filter((p) => p.enabled).map((p) => p.id)));
/** With the pages of the desktop, which `pages` only holds in the editor. */
export const everyPage = () => [...(deck.value?.pages ?? []), ...(deck.value?.desktop?.pages ?? [])];
const heldPages = computed(() => deck.value?.pages.filter((p) => !p.target && pinnedPages.value.includes(p.id)) ?? []);
export const shownPages = computed(() => {
	const d = deck.value;
	if (!d) return [];
	if (editing.value) return d.pages;
	if (desktopPage) return d.desktop?.pages.filter((p) => p.id === desktopPage) ?? [];
	const enabled = enabledPlugins.value;
	const screens = d.pages.filter((p) => !p.target);
	const pages = screens.filter((p) => !p.requires || enabled.has(p.requires));
	if (heldPages.value.length) return heldPages.value;
	return pagesOf(pages.length ? pages : screens, d.profiles ?? [], effectiveProfile.value);
});
export function openProfile() {
	pageIndex.value = landingPage(shownPages.value, deck.value?.profiles ?? [], effectiveProfile.value);
}
/** Another profile came on by itself or from a button: a screen held to some pages stays where it is. */
export function profileSwitched() {
	if (!heldPages.value.length) openProfile();
}
export const editing = signal(false);
export const viewport = signal([innerWidth, innerHeight]);
addEventListener("resize", () => {
	// A phone's own keyboard takes the bottom of the page: the screen has not changed.
	if (innerWidth === viewport.value[0] && document.activeElement?.matches("input, textarea")) return;
	viewport.value = [innerWidth, innerHeight];
});
export const sheet = signal<Sheet | null>(null);
const QUEUED_FOR = 60;
const waiting = (id?: string) => Boolean(id && state.value.agents_approvals?.[id]);
const answering = () => waiting(banner.value?.approval_id) || waiting(sheet.value?.props.id);
effect(() => {
	const id = banner.value?.approval_id;
	if (id && state.value.agents_resolved?.[id]) banner.value = null;
	if (banner.value || answering() || !queued.length) return;
	const fresh = queued.splice(0).filter((n) => (n.approval_id ? waiting(n.approval_id) : Date.now() / 1000 - n.time < QUEUED_FOR));
	const next = fresh.find((n) => n.approval_id) ?? fresh[0];
	queued.push(...fresh.filter((n) => n !== next));
	if (next) banner.value = next;
});
export const ambient = signal<string | null>(null);
/** What this screen may do: the PC itself is "admin", a Cast device or allowed device "control" or "view". */
export const access = signal<"admin" | "control" | "view">("control");
export const hosting = signal<"local" | "server">("local");
export type DeckSummary = { pages: { id: string; name: string }[]; profiles: { id: string; name: string; icon: string; pages: string[] }[] };
export type LinkInfo = {
	server: string;
	status: string;
	shown: boolean;
	edit: boolean;
	pages: "server" | "pc";
	/** The screens with a choice of their own, by device ("c:<ip>", "b:<ip>", "a:<id>"). The others follow `pages`. */
	screens: Record<string, "server" | "pc">;
	decks: { pc: DeckSummary | null; server: DeckSummary | null };
};
export const linkInfo = signal<LinkInfo | null>(null);
/** The revision of the pages the editor started from, sent back with each save so it never undoes someone else's.
 * `busy` while the editor holds changes not saved yet: until then it keeps its own pages over the ones that arrive. */
export const deckRev: { value: string | null; busy: boolean } = { value: null, busy: false };
export const editingServer = typeof location !== "undefined" && new URLSearchParams(location.search).get("deck") === "server";
/** The page of the desktop this window shows, in the windows the desktop app puts over the wallpaper. */
export const desktopPage = typeof location !== "undefined" && location.pathname === "/desktop" ? new URLSearchParams(location.search).get("page") : null;
/** That window holds the widgets that stay above the other windows, or else the ones behind them. */
export const desktopFront = !!desktopPage && new URLSearchParams(location.search).has("front");
const LIVE_AFTER_TOUCH = 3000;
let touchedAt = -LIVE_AFTER_TOUCH;
if (desktopPage) addEventListener("pointerdown", () => (touchedAt = performance.now()), true);
/** A click never gives a desktop window the keyboard: it is asked for when there is something to type in. */
export const askKeyboard = () => {
	if (desktopPage) void api("POST", "/api/desktop/keyboard", { page: desktopPage, front: desktopFront }).catch(() => {});
};
/** `grid` in pixels, `rate` in milliseconds between two updates, `fps` for what widgets draw themselves. 0 is no grid and no limit. */
export type DesktopOptions = {
	on: boolean;
	grid: number;
	accent: string;
	rate: number;
	fps: number;
	motion: boolean;
	pictures: "sharp" | "light";
	game: boolean;
	/** What actions changed, by widget. */ moved?: Record<string, { shown?: boolean; through?: boolean; x?: number; y?: number; front?: boolean }>;
};
/** null where there is no desktop to offer: only the desktop app has one, and only for pages of its own computer. */
export const desktopOptions = signal<DesktopOptions | null>(null);
/** Goes up when the monitors or the desktop windows change. */
export const desktopChanged = signal(0);
/** The tutorial: the editor runs on made-up pages that never leave this window. */
export const practicing = typeof location !== "undefined" && new URLSearchParams(location.search).has("tour");

export function openSheet(component: ComponentType<any>, props: Record<string, any> = {}, owner?: string) {
	if (!editing.value) sheet.value = { component, props, owner };
}

export function closeSheet() {
	sheet.value = null;
}

export const actionMeta = computed(() => new Map(plugins.value.flatMap((p) => p.actions).map((m) => [m.id, m])));
export const controlMeta = computed(() => new Map(plugins.value.flatMap((p) => p.controls).map((m) => [m.id, m])));

let viewOnly = false;

// A screen has no console anyone reads: its errors go to the log on the PC, a few per page load at most.
let reports = 5;
function report(what: unknown) {
	if (reports-- <= 0) return;
	void fetch("/api/client-error", {
		method: "POST",
		keepalive: true,
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({ message: `${location.pathname} ${what}` }),
	}).catch(() => {});
}
window.addEventListener("error", (e) => report(e.error?.stack ?? e.message));
window.addEventListener("unhandledrejection", (e) => report(e.reason?.stack ?? e.reason));

export async function api<T = any>(method: string, url: string, body?: unknown, signal?: AbortSignal): Promise<T> {
	if (viewOnly && method !== "GET") throw new Error(t("hub.this_screen_can_only_view"));
	const by = method === "GET" ? undefined : profileBy.peek();
	// The server's routes refuse what only works on this PC's pages, so the editor of the server's pages names them on every call.
	if (editingServer && url.startsWith("/api/admin/") && !/[?&]deck=/.test(url)) url += `${url.includes("?") ? "&" : "?"}deck=server`;
	const res = await fetch(url, {
		method,
		signal,
		headers: { ...(body === undefined ? {} : { "Content-Type": "application/json" }), ...(by ? { "X-DashHub-By": by } : {}) },
		body: body === undefined ? undefined : JSON.stringify(body),
	}).catch((e) => {
		// A fetch that never reached the PC: the browser's own wording ("Failed to fetch") says nothing to the owner.
		throw e instanceof TypeError ? new Error(t("hub.the_pc_didnt_answer")) : e;
	});
	if (!res.ok) throw Object.assign(new Error((await res.text()) || t("hub.error_status", { status: res.status })), { status: res.status });
	return res.json();
}

let toastTimer = 0;
export function say(message: string, ...actions: ToastAction[]) {
	toast.value = message;
	toastActions.value = actions;
	clearTimeout(toastTimer);
	toastTimer = window.setTimeout(hush, actions.length ? 7000 : 4000);
}

export function ask(message: string, ...actions: ToastAction[]) {
	say(message, ...actions);
	clearTimeout(toastTimer);
}

export function hush() {
	clearTimeout(toastTimer);
	toast.value = null;
}

export async function send(url: string, body?: unknown, what = ""): Promise<boolean> {
	try {
		let out = await api("POST", url, body ?? {});
		while (out.pin === "ask" || out.pin === "wrong") {
			if (out.pin === "wrong") say(out.errors[0]);
			const pin = await askPin(what);
			if (pin === null) return false;
			out = await api("POST", url, { ...(body as object), pin });
		}
		obey(out.client);
		const fix = (out.client ?? []).find((c: { do?: string }) => c?.do === "flow.fix");
		if (fix && !editing.value) openSheet((await import("../hub/FixSheet")).FixSheet, { ...fix, retry: () => send(url, body, what) });
		else if (out.errors?.length) say(out.errors[0]);
		return !out.errors?.length;
	} catch (e) {
		say(String((e as Error).message || e));
		return false;
	}
}

// Optimistic UI: a guess shows at once on top of what the PC reported, until the PC reports that value
// changing (it agrees or it differs, either way the real value wins), the action fails, or GUESS_MS pass.
const GUESS_MS = 5000;
let real: State = {};
const guesses = new Map<string, { path: string[]; value: unknown; was: unknown }>();

const at = (node: any, path: string[]) => path.reduce((n, seg) => n?.[seg], node);
const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

export function setIn(node: any, [key, ...rest]: string[], value: unknown): any {
	const copy = Array.isArray(node) ? [...node] : { ...node };
	copy[key] = rest.length ? setIn(node?.[key] ?? {}, rest, value) : value;
	return copy;
}

export type Machine = { name?: string; online?: boolean; state?: State };
const SHARED = ["system", "media", "windows"] as const;

/** The machine a page or a widget aims at on this screen, and where its readings come from: null when it is the one this screen talks to. */
export function aimOf(target?: string): { aim: string; from: Machine | undefined } | null {
	const m = deck.peek()?.machine;
	const aim = m && ((target !== "profile" && target) || autoAim());
	if (!m || !aim || aim === m.me) return null;
	return { aim, from: machineAt(aim) };
}

export const autoAim = () => profileBy.value || deck.peek()?.machine?.auto || "";

const machineAt = (aim: string) => real[aim === "server" ? "server" : `pc-${aim.slice(3)}`] as Machine | undefined;

export function systemOf(aim: string): Record<string, any> | undefined {
	const me = deck.peek()?.machine?.me ?? "";
	if (aim === me) return real.system as Record<string, any> | undefined;
	const there = machineAt(aim);
	return there?.online ? (there.state?.system as Record<string, any> | undefined) : undefined;
}

export function machinesInSight() {
	const me = deck.peek()?.machine?.me ?? "";
	const pcs = Object.keys(real)
		.filter((k) => /^pc-[0-9a-f]{8}$/.test(k))
		.map((k) => `pc:${k.slice(3)}`);
	return [...new Set([me, ...(real.server ? ["server"] : []), ...pcs])];
}

/** An action or a level as the machine a widget aims at names it: "pc-<id>.<name>" for a PC this screen does not talk to. */
export function aimedId(name: string | undefined, w: Widget) {
	const m = deck.value?.machine;
	const pid = name?.split(".")[0] ?? "";
	if (!name || !m?.bound.includes(pid)) return name;
	const page = shownPages.value[pageIndex.value];
	let aim = isRelayed(pid) ? machineFor(pid, w, page) : w.machine || page?.machine || "";
	if (!aim || aim === "profile") aim = autoAim();
	return !aim || aim === m.me || aim === "server" ? name : `pc-${aim.slice(3)}.${name}`;
}

const isRelayed = (pid: string) => plugins.value.some((p) => p.id === pid && p.relayed);

export function machineFor(pid: string, w?: Pick<Widget, "machine">, page?: Pick<Page, "machine">): string | null {
	const machines = plugins.value.find((p) => p.id === pid)?.machines ?? [];
	if (machines.includes("server")) return "server";
	let target = w?.machine || page?.machine || "";
	const auto = !target || target === "profile";
	if (auto) target = autoAim();
	if (machines.includes(target)) return target;
	// Same order as the server's relay_target: a named PC that stopped sharing it says so instead of switching PC.
	if (!auto && target.startsWith("pc:")) return null;
	return machines.length === 1 ? machines[0] : null;
}

function overlay(base: State, aim: string | null | undefined, pid?: string): State {
	// A PC keeps its own extensions' readings under their bare names, and the server never sends it its own back.
	if (aim && aim === deck.peek()?.machine?.me) return base;
	const from = aim?.startsWith("pc:") ? `pc-${aim.slice(3)}_` : "";
	const mine = (key: string, prefix: string) => !pid || key === prefix + pid || key.startsWith(`${prefix}${pid}_`);
	const next = { ...base };
	if (pid) for (const key of Object.keys(next)) if (mine(key, "")) delete next[key];
	if (from) for (const [key, value] of Object.entries(real)) if (key.startsWith(from) && mine(key, from)) next[key.slice(from.length)] = value;
	return next;
}

export function readings() {
	void state.value;
	return real;
}

/** The system a widget aimed at another machine runs on. Read alone, it redraws nothing while the other readings move. */
const platforms = new Map<string, Signal<string | undefined>>();
export function platformOf(target?: string) {
	const key = target ?? "";
	let found = platforms.get(key);
	if (!found) platforms.set(key, (found = computed(() => scoped(readings(), target).system?.platform)));
	return found.value;
}

export const reachable = (from?: Machine) => !!from?.online && Object.keys(from.state ?? {}).length > 0;

/** The readings as a page or a widget aimed at another machine sees them. A PC that can't answer shows nothing of its own,
 * except the system readings, which come from the server when it has them. */
export function scoped(base: State, target?: string): State {
	const found = aimOf(target);
	if (!found) return base;
	const next = { ...base };
	const live = reachable(found.from);
	const me = deck.peek()?.machine?.me;
	for (const key of SHARED) next[key] = live ? found.from!.state![key] : undefined;
	if (!live && found.aim !== "server") next.system = me === "server" ? base.system : (real.server as Machine | undefined)?.state?.system;
	return found.aim.startsWith("pc:") ? overlay(next, found.aim) : next;
}

/** Example readings laid over the real ones while the catalogue shows a page whose extensions have nothing to say yet. */
export const sample = signal<State>({});

function show() {
	const page = shownPages.peek()[pageIndex.peek()];
	let next = scoped(real, page?.machine);
	// Plugin widgets read one global state, so the first tile of a relayed extension picks the machine for the whole page.
	const done = new Set<string>();
	for (const w of page?.widgets ?? []) {
		const pid = w.type.split(".")[0];
		if (done.has(pid) || !isRelayed(pid)) continue;
		done.add(pid);
		next = overlay(next, machineFor(pid, w, page), pid);
	}
	const profile = effectiveProfile.peek();
	// This screen's own page, profile and sleep, for the conditions it tests itself. The PC knows every screen's under "screens".
	const screen = {
		page: page?.id ?? "",
		page_name: page?.name ?? "",
		profile: profile ?? "",
		profile_name: deck.peek()?.profiles?.find((p) => p.id === profile)?.name ?? "",
		asleep: asleep.peek(),
	};
	const was = state.peek().screen;
	next = { ...next, screen: same(screen, was) ? was : screen };
	Object.assign(next, sample.value);
	for (const g of guesses.values()) next = setIn(next, g.path, g.value);
	state.value = next;
}
effect(() => {
	void [deck.value, pageIndex.value, shownPages.value, profileBy.value, plugins.value, effectiveProfile.value, asleep.value, sample.value];
	show();
});

export function guess(path: string[], value: unknown, done?: Promise<unknown>) {
	const key = JSON.stringify(path);
	const mine = { path, value, was: at(real, path) };
	guesses.set(key, mine);
	show();
	const drop = () => {
		if (guesses.get(key) !== mine) return;
		guesses.delete(key);
		show();
	};
	setTimeout(drop, GUESS_MS);
	void done?.then((ok) => ok === false && drop());
}

export const autoMachine = () => deck.peek()?.machine?.auto ?? deck.peek()?.machine?.me ?? "";
export const frontOf = (system?: Record<string, any>) => ({ app: String(system?.focus ?? ""), fullscreen: system?.fullscreen as boolean | undefined });
export const foreground = () => frontOf(systemOf(profileChoice.peek().by ?? autoMachine()));

/** Goes up when an action changes what this screen shows: the screen saver would hide it. */
export const called = signal(0);

function obey(items: Action[] | undefined) {
	const before = shownPages.value[pageIndex.value]?.id;
	carryOut(items);
	if (shownPages.value[pageIndex.value]?.id !== before) called.value++;
}

/** A page outside the profile on screen brings its own profile, unless this screen is held to what it shows. */
function openPage(target: string) {
	const d = deck.value;
	const known = d?.pages.some((p) => p.id === target && !p.target) && !shownPages.value.some((p) => p.id === target);
	if (known && !editing.value && !desktopPage && !pinnedProfile.value && !heldPages.value.length && !profileChoice.value.locked)
		profileChoice.value = pick(profileChoice.value, profileWith(d!.profiles ?? [], target, d!.defaultProfile), foreground());
	goToPage(target);
}

function carryOut(items: Action[] | undefined) {
	for (const a of items ?? []) {
		if (a?.do === "flow.page") openPage(a.page);
		else if (a?.do === "flow.open" && !editing.value) void import("./registry").then((r) => r.openWith(a.plugin, a.params));
		else if (a?.do === "flow.profile" && !pinnedProfile.value && deck.value?.profiles?.some((p) => p.id === a.profile)) {
			const next = switchProfile(profileChoice.value, a.profile, a.on === true, effectiveProfile.value, foreground());
			if (next === profileChoice.value) continue;
			profileChoice.value = next;
			profileSwitched();
		}
	}
}

export function goToPage(target: string | number) {
	const pages = shownPages.value;
	if (!pages.length) return;
	let index = typeof target === "number" ? target : pages.findIndex((p) => p.id === target);
	if (target === "next") index = (pageIndex.value + 1) % pages.length;
	if (target === "prev") index = (pageIndex.value - 1 + pages.length) % pages.length;
	if (index < 0 || index >= pages.length) return;
	if (sheet.value?.owner) closeSheet();
	pageIndex.value = index;
}

const loaded = new Set<string>();
const sheets = new Map<string, HTMLElement>();
const displayFailover = new DisplayFailover();

async function load(url: string | null | undefined, from: string) {
	if (!url || loaded.has(url)) return;
	loaded.add(url);
	if (/\.css(\?|$)/.test(url)) {
		const old = RELATIVE
			? null
			: await fetch(url).then(
					(r) => (r.ok ? r.text() : null),
					() => null
				);
		const sheet =
			old === null
				? Object.assign(document.createElement("link"), { rel: "stylesheet", href: url })
				: Object.assign(document.createElement("style"), { textContent: flatten(old, url) });
		// An extension updated while this page is open comes back at a new address: its old styles leave once the new ones apply.
		const file = url.split("?")[0];
		const before = sheets.get(file);
		sheets.set(file, sheet);
		sheet.addEventListener("load", () => before?.remove());
		return void document.head.append(sheet);
	}
	try {
		await import(/* @vite-ignore */ url);
	} catch (e) {
		loaded.delete(url);
		console.error(`${from}: ${url} failed to load`, e);
	}
}

/** The extensions still off whose widgets the catalogue draws. */
export const lent = signal<string[]>([]);

/** Loads what draws the widgets of extensions that are off, without turning them on. */
export async function borrowWidgets(ids: string[]) {
	if (!ids.length) return;
	const found = await api<Record<string, { strings: Record<string, string>; files: string[] }>>("GET", `/api/admin/catalogue/widgets?ids=${ids}`);
	borrowStrings(Object.assign({}, ...Object.values(found).map((x) => x.strings)));
	await Promise.all(Object.entries(found).flatMap(([id, x]) => x.files.map((url) => load(url, `Extension ${id}`))));
}

const loadPlugin = (p: PluginInfo) => Promise.all([load(p.style, `Extension ${p.id}`), load(p.script, `Extension ${p.id}`)]);

/** Loads the code of an extension that no page uses, for a notification that opens it. */
export function wakePlugin(id: string) {
	const info = plugins.value.find((p) => p.id === id && p.asleep);
	return info && loadPlugin(info);
}

export async function loadPlugins() {
	const data = await api<{
		plugins: PluginInfo[];
		lang: string;
		time_format?: typeof timeFormat.value;
		platform?: string;
		keyboard?: Layout;
		access?: string;
		display_failover?: string;
		hosting?: string;
		link?: LinkInfo | null;
		strings?: Record<string, string>;
		shared?: string[];
		server_machines?: Record<string, string[]>;
	}>("GET", editingServer ? "/api/manifest?deck=server" : editing.value ? "/api/manifest" : "/api/manifest?screen=1");
	if (!editing.value) displayFailover.configure(data.display_failover, location.origin);
	viewOnly = data.access === "view";
	access.value = (data.access as typeof access.value) ?? "control";
	hosting.value = data.hosting === "server" ? "server" : "local";
	linkInfo.value = data.link ?? null;
	document.documentElement.toggleAttribute("data-view-only", viewOnly);
	setLanguage(data.lang, Object.assign({}, data.strings, ...data.plugins.map((p) => p.strings ?? {})));
	hostPlatform.value = data.platform ?? "";
	keyboardLayout.value = data.keyboard ?? "auto";
	timeFormat.value = data.time_format ?? "auto";
	await Promise.all((data.shared ?? []).map((url) => load(url, "Shared code")));
	await Promise.all(data.plugins.filter((p) => !p.asleep || editing.value).map(loadPlugin));
	const shared = data.server_machines;
	plugins.value = shared ? data.plugins.map((p) => (shared[p.id] ? { ...p, relayed: true, machines: shared[p.id] } : p)) : data.plugins;
}

// Measure elapsed time on the screen even if its system clock is adjusted.
let clockOffset = (Date.now() - performance.now()) / 1000;
export const now = () => performance.now() / 1000 + clockOffset;

export const PING_EVERY = 30;
const SLEEP_PING_EVERY = 30;
let muted = false;
let pingTimer = 0;
let eventStreamClosed = false;
// The PC refused this screen while it was hidden. Its page is still good: only the stream has to open again.
let refusedAway = false;
let lastHeard = 0;
let build: string | null = null;
let reopen = () => {};
let hangUp = () => {};
// Two pages can be open on one device: this names the page to the PC.
const TAB = Math.random().toString(36).slice(2);
// The PC sends its clock every 20 seconds, so a longer silence means the stream is dead even if the browser sees it open.
const SILENCE_MS = 60_000;
let pinging: Promise<void> | null = null;

function schedule() {
	clearTimeout(pingTimer);
	const usualDelay = (link.value === "sleep" ? SLEEP_PING_EVERY : PING_EVERY) * 1000;
	pingTimer = window.setTimeout(() => void check(), displayFailover.retryDelay ?? usualDelay);
}

export function check(tap = false) {
	if (pinging) return pinging;
	pinging = checkLink(tap).finally(() => (pinging = null));
	return pinging;
}

async function checkLink(tap: boolean) {
	const status = await fetch("/api/ping", { cache: "no-store", signal: AbortSignal.timeout(5000) }).then(
		(r) => r.status,
		() => 0
	);
	const ok = status >= 200 && status < 300;
	if (ok) {
		displayFailover.recovered();
		if (refusedAway) resume();
		else if (!online.value && (link.value !== "up" || muted || (displayFailover.enabled && eventStreamClosed)) && (!displayFailover.enabled || !document.hidden))
			return rejoin();
		muted = false;
		link.value = "up";
		if (lastHeard && performance.now() - lastHeard > SILENCE_MS) reopen();
	} else if (tap || (link.value === "up" && !muted)) {
		link.value = "down";
	} else if (link.value === "down") {
		link.value = "sleep";
	}
	// A sleeping host can leave the old SSE socket looking open until its TCP timeout. Trust explicit pings here.
	if (!ok && (status === 0 || status >= 500)) {
		const moved = await displayFailover.missed(
			() => !document.hidden,
			probeBackup,
			(url) => location.replace(url)
		);
		if (moved) return;
	} else if (!ok) {
		// An explicit refusal (e.g. revoked access) isn't an outage.
		displayFailover.recovered();
	}
	schedule();
}

export const watchLink = schedule;
export function carryOn() {
	muted = true;
	link.value = "up";
}
export function goToSleep() {
	link.value = "sleep";
	schedule();
}

export const playSound = (name?: string) => void (name && name !== "none" && new Audio(`/sounds/${name}.wav`).play().catch(() => {}));

export function connect(sounds = false) {
	const recheck = () => document.visibilityState === "visible" && void check();
	document.addEventListener("visibilitychange", recheck);
	window.addEventListener("online", recheck);
	listen(sounds);
	if (editing.value) restWhileHidden(60_000);
	else tellScreen();
	// Nobody sees a covered desktop, so its windows stop hearing of anything at once.
	if (desktopPage) restWhileHidden(500);
}

// A proxy whose DashHub is restarting answers with an error page: loaded in place of the Hub, nothing would ever leave it.
function resume() {
	if (!refusedAway) return;
	refusedAway = false;
	reopen();
	void loadPlugins().catch(console.error);
}

/** The page stays: loading it anew from a PC that goes away again halfway would leave an empty screen that nothing brings back. */
function rejoin() {
	if (!deck.value) return location.reload();
	reopen();
	void loadPlugins().catch(console.error);
	schedule();
}

async function reloadWhenBack(away: boolean) {
	const status = await fetch("/api/ping", { cache: "no-store", redirect: "manual", signal: AbortSignal.timeout(5000) }).then(
		// A redirect is a sign-in page: the reload has to reach it.
		(r) => (r.type === "opaqueredirect" ? 401 : r.status),
		() => 0
	);
	if (away && status >= 200 && status < 300) resume();
	else if (status >= 200 && status < 300) rejoin();
	else if (status === 401 || status === 403) location.reload();
	else setTimeout(() => void reloadWhenBack(away), 5000);
}

type Hear = (values: any[]) => void;
type HearSpectrum = (source: string, bands: number[]) => void;
const hearing = new Set<Hear>();
const tuned = new Map<HearSpectrum, string[]>();
let asked: Promise<unknown> = Promise.resolve();
// One request at a time, each saying what is true when it leaves: "off" arriving after "on" would leave the lyrics without sound.
const askSound = () =>
	(asked = asked.then(() =>
		fetch("/api/audio", {
			method: "POST",
			headers: { "Content-Type": "application/json" },
			body: JSON.stringify({ tab: TAB, on: hearing.size > 0, spectrum: [...new Set([...tuned.values()].flat())] }),
			signal: AbortSignal.timeout(10_000),
		}).catch(() => {})
	));
/** The measures of what this computer plays, ten times a second, until the returned function is called. */
export function hearSound(user: Hear) {
	hearing.add(user);
	if (hearing.size === 1) void askSound();
	return () => {
		if (hearing.delete(user) && !hearing.size) void askSound();
	};
}
/** How loud each band of these sources is, about 30 times a second while they make a sound, until the returned function is called. */
export function hearSpectrum(user: HearSpectrum, sources = ["all"]) {
	tuned.set(user, sources);
	void askSound();
	return () => {
		if (tuned.delete(user)) void askSound();
	};
}

function listen(sounds: boolean) {
	lastHeard = performance.now();
	const query = new URLSearchParams(location.search);
	query.set("tab", TAB);
	query.set("kept", "1");
	const source = new EventSource(`/api/events?${query}`);
	if (sounds) {
		const channels = new Map<string, { pause(): void }>();
		source.addEventListener("sound", (e) => {
			const { url, channel, stop, volume, loop } = JSON.parse((e as MessageEvent).data) as {
				url?: string;
				channel?: string;
				stop?: boolean;
				volume?: number;
				loop?: boolean;
			};
			channels.get(channel ?? "")?.pause();
			channels.delete(channel ?? "");
			if (stop || !url) return;
			if (loop && channel) {
				const held = loopFrom(url, volume ?? 1).catch(() => null);
				channels.set(channel, { pause: () => void held.then((sound) => sound?.stop(0)) });
				return;
			}
			const audio = new Audio(url);
			if (typeof volume === "number") audio.volume = Math.min(Math.max(volume, 0), 1);
			if (channel) channels.set(channel, audio);
			void audio.play().catch(() => {});
		});
	}
	source.addEventListener("time", (e) => {
		lastHeard = performance.now();
		clockOffset = Number((e as MessageEvent).data) - performance.now() / 1000;
		displayFailover.recovered();
	});
	source.onopen = () => {
		eventStreamClosed = false;
		displayFailover.recovered();
		online.value = true;
		muted = false;
		link.value = "up";
		if (hearing.size || tuned.size) void askSound();
	};
	source.addEventListener("audio", (e) => {
		const values = JSON.parse((e as MessageEvent).data);
		for (const user of hearing) user(values);
	});
	source.addEventListener("spectrum", (e) => {
		const [from, ...bands] = JSON.parse((e as MessageEvent).data);
		for (const [user, sources] of tuned) if (sources.includes(from)) user(from, bands);
	});
	source.onerror = () => {
		online.value = false;
		eventStreamClosed = source.readyState === EventSource.CLOSED;
		if (displayFailover.enabled) {
			// Keep the dashboard loaded so both machines can be checked while its sleep face is showing.
			if (!document.hidden && !displayFailover.retryDelay) void check();
			return;
		}
		// A hidden screen waits to be shown again: reloading in the background only gets it refused over and over.
		if (source.readyState !== EventSource.CLOSED) return;
		const away = (refusedAway = document.hidden);
		const reload = (): void => {
			if (document.hidden) document.addEventListener("visibilitychange", reload, { once: true });
			else if (!away || refusedAway) void reloadWhenBack(away);
		};
		setTimeout(reload, 5000);
	};
	source.addEventListener("build", (e) => {
		const next = (e as MessageEvent).data;
		if (build !== null && build !== next) location.reload();
		build = next;
	});
	source.addEventListener("deck", (e) => {
		const next = JSON.parse((e as MessageEvent).data);
		// An editor with nothing left to save takes pages changed elsewhere (a restore, an import, another window).
		if (editing.value && deck.value && (practicing || deckRev.busy || !next.rev || next.rev === deckRev.value)) return;
		deckRev.value = next.rev ?? null;
		deck.value = editing.value ? joined(next) : next;
	});
	source.addEventListener("desktop", (e) => {
		desktopOptions.value = JSON.parse((e as MessageEvent).data);
		desktopChanged.value++;
	});
	// The first message holds every reading this screen may see: older ones that are not in it are gone.
	let fresh = true;
	// In a long list the server only writes what changed: a number is the place an entry had in the list before.
	const lists = new Map<string, any[]>();
	source.addEventListener("state", (e) => {
		const { "~": long = [], ...news } = JSON.parse((e as MessageEvent).data);
		for (const [key, field] of long as [string, string][]) {
			const before = lists.get(key) ?? [];
			news[key][field] = news[key][field].map((x: unknown) => (typeof x === "number" ? before[x] : x));
			lists.set(key, news[key][field]);
		}
		if (fresh || !desktopPage) return take(news);
		held = { ...held, ...news };
		clearTimeout(holding);
		const wait = touchedAt + LIVE_AFTER_TOUCH > performance.now() ? 0 : tookAt + (desktopOptions.value?.rate ?? 0) - performance.now();
		if (wait > 0) holding = window.setTimeout(() => take(held), wait);
		else take(held);
	});
	// The desktop is redrawn at the pace its owner chose, except right after a click, whose result has to show.
	let held: Record<string, unknown> = {},
		holding = 0,
		tookAt = 0;
	const take = (news: Record<string, unknown>) => {
		held = {};
		tookAt = performance.now();
		const next = fresh ? {} : { ...real };
		fresh = false;
		for (const [key, value] of Object.entries(news)) {
			if (value === null) delete next[key];
			else next[key] = value;
		}
		real = next;
		for (const [key, g] of guesses) if (!same(at(real, g.path), g.was)) guesses.delete(key);
		show();
	};
	source.addEventListener("notify", (e) => {
		if (desktopPage) return;
		const next: Notif = JSON.parse((e as MessageEvent).data);
		// A request that waits for an answer keeps the screen, here or in its sheet. What comes meanwhile is shown after it.
		if (answering()) queued.push({ ...next, time: Date.now() / 1000 });
		else banner.value = next;
	});
	source.addEventListener("client", (e) => {
		if (editing.value || desktopPage) return;
		obey(JSON.parse((e as MessageEvent).data));
	});
	source.addEventListener("power", (e) => {
		if (JSON.parse((e as MessageEvent).data).state === "sleep" && !editing.value && !desktopPage) goToSleep();
	});
	let reload = 0;
	source.addEventListener("manifest", () => {
		clearTimeout(reload);
		reload = window.setTimeout(() => void loadPlugins(), 250);
	});
	hangUp = () => {
		clearTimeout(reload);
		clearTimeout(holding);
		source.close();
	};
	reopen = () => {
		hangUp();
		listen(sounds);
	};
}

// An open editor keeps every reading of the PC going, so one left in the background lets go of them.
function restWhileHidden(after: number) {
	let timer = 0,
		resting = false;
	document.addEventListener("visibilitychange", () => {
		clearTimeout(timer);
		if (document.hidden)
			timer = window.setTimeout(() => {
				resting = true;
				lastHeard = 0;
				hangUp();
			}, after);
		else if (resting) {
			resting = false;
			reopen();
		}
	});
}

// The PC drops a screen it has not heard from in 10 minutes, so an unchanged screen still says it every 4.
function tellScreen() {
	const hidden = signal(false),
		unseen = signal(false);
	const look = () => {
		hidden.value = document.visibilityState !== "visible";
		unseen.value = false;
		if (!hidden.value) return;
		// Some displays call a page hidden while they show it. Only a page that draws no frame is out of sight.
		let drawn = false;
		requestAnimationFrame(() => (drawn = true));
		setTimeout(() => (unseen.value = document.hidden && !drawn), 5000);
	};
	look();
	document.addEventListener("visibilitychange", look);
	let timer = 0,
		body = "",
		sent = "",
		busy = false,
		resting = false;
	// One report at a time: "hidden" arriving after "shown" would leave a page in view with old values.
	const tell = async () => {
		if (busy || body === sent || !online.value) return;
		busy = true;
		const report = (sent = body),
			away = unseen.value;
		const ok = await fetch("/api/screen", {
			method: "POST",
			headers: { "Content-Type": "application/json" },
			body: report,
			signal: AbortSignal.timeout(10_000),
		}).then(
			(r) => r.ok,
			() => false
		);
		busy = false;
		if (ok) resting = away;
		else sent = "";
		if (body !== report) void tell();
		else if (!ok && resting && !away) timer = window.setTimeout(tell, 3000);
	};
	effect(() => {
		if (!online.value) return void ((sent = ""), (resting = false));
		const pages = shownPages.value,
			page = pages[Math.min(pageIndex.value, pages.length - 1)];
		if (!page) return;
		body = JSON.stringify({
			page: page.id,
			profile: effectiveProfile.value,
			asleep: asleep.value,
			hidden: hidden.value,
			unseen: unseen.value,
			locked: profileChoice.value.locked || !!pinnedProfile.value || undefined,
			tab: TAB,
			front: desktopFront || undefined,
			size: self === top ? [...viewport.value, devicePixelRatio] : undefined,
		});
		clearTimeout(timer);
		timer = window.setTimeout(tell, resting && !unseen.value ? 0 : 300);
	});
	setInterval(() => {
		sent = "";
		void tell();
	}, 240_000);
}

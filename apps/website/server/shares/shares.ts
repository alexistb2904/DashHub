import { t } from "../../app/i18n.ts";
// Checks for the themes and widgets people paste on the site. The theme rules copy readLook in apps/ui/src/core/theme.ts: keep them in step, tests/shares.test.ts compares the two.
export type Palette = { ground: string; tile: string; text: string; desk?: string };
export type Theme = {
	dashhub_theme: 1;
	id: string;
	name: string;
	author?: string;
	accent: string;
	editor?: string;
	css?: string;
	dark?: Palette;
	light?: Palette;
	font?: string;
	radius?: number;
	blur?: number;
	opacity?: number;
	nav?: "slim";
	bar?: string;
	side?: string;
	dots?: boolean;
	dotsAt?: string;
	swipe?: string;
	keys?: "badge";
	exact?: true;
	vivid?: true;
	clear?: true;
};
export type Widget = { dashhub_widget: 1; name: string; widget: { type: string; [key: string]: unknown }; needs?: string[] };
export type Flags = { html: boolean; runs: string[]; risky: string[]; addresses?: string[] };
// Same pattern as apps/server/dashhub/dashboard/widget_code.py: the addresses a widget names, listed before anyone adds it.
const ADDRESS = /(?:\b(?:https?|wss?):)?\/\/[^\s"'`<>()\\]{3,300}/gi;
export type Kind = "theme" | "widget";

export const KINDS: Record<Kind, { path: string; one: string; many: string }> = {
	theme: { path: "/themes", one: "theme", many: "themes" },
	widget: { path: "/widgets", one: "widget", many: "widgets" },
};

export const SORTS = { popular: "store.most_downloaded", new: "store.newest" } as const;
export type Sort = keyof typeof SORTS;
export const readSort = (v: string | null): Sort => (v === "new" ? "new" : "popular");

export const MAX_BYTES = 256 * 1024;
export const MAX_DESCRIPTION = 10_000;
export const MAX_CHANGES = 500;

export function readChanges(raw: unknown): { value: string | null } | { error: string } {
	const text = typeof raw === "string" ? raw.trim() : "";
	if (text.length > MAX_CHANGES) return { error: t("store.the_note_is_limited_to_characters", MAX_CHANGES) };
	return { value: text || null };
}

/** A rating from a form: a whole number of stars from 1 to 5, or null. */
export const readStars = (raw: unknown) => (typeof raw === "string" && /^[1-5]$/.test(raw) ? Number(raw) : null);

/** "4.3 out of 5, 12 ratings", or "No ratings yet". */
export const ratingText = (average: number | null, total: number) =>
	!total || average == null ? t("store.no_ratings_yet") : t("store.rating_text", average.toFixed(1), total === 1 ? t("store.one_rating") : t("store.n_ratings", total));

const canon = (v: unknown): unknown =>
	Array.isArray(v)
		? v.map(canon)
		: v && typeof v === "object"
			? Object.fromEntries(
					Object.entries(v)
						.sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
						.map(([k, x]) => [k, canon(x)])
				)
			: v;

/** The revision after an edit: one more only when the code itself changed. */
export const nextRevision = (oldData: unknown, newData: unknown, revision: number) => (JSON.stringify(canon(oldData)) === JSON.stringify(canon(newData)) ? revision : revision + 1);

export type Review = "waiting" | "refused";
export type Draft = { data: Theme | Widget; flags: Flags | null; preview: Preview; changes: string | null };
type Placed = { data: unknown; revision: number; approved: boolean; review: Review | null; reviewNote: string | null; draft: Draft | null };

const publicNow = (next: Draft, staff: boolean) => staff || !next.flags?.html;

/** The code of a new listing. */
export function firstCode({ changes, ...code }: Draft, staff: boolean) {
	const approved = publicNow({ changes, ...code }, staff);
	return { ...code, approved, review: approved ? null : ("waiting" as const) };
}

/** Where the code of an edit goes. A widget's own HTML waits for a moderator: a new one stays private, and an accepted one keeps its public code until the change is accepted. */
export function placeCode(old: Placed, next: Draft, staff: boolean) {
	const { changes, ...code } = next;
	const same = (data: unknown) => nextRevision(data, next.data, 0) === 0;
	if (publicNow(next, staff) || (old.approved && same(old.data))) {
		const revision = old.approved ? nextRevision(old.data, next.data, old.revision) : old.revision;
		return { ...code, revision, ...(revision !== old.revision && { changes }), approved: true, review: null, reviewNote: null, draft: null };
	}
	if (!old.approved) return { ...code, approved: false, ...(!same(old.data) && { review: "waiting" as const, reviewNote: null }) };
	return old.draft && same(old.draft.data) ? { draft: { ...next, changes: changes ?? old.draft.changes } } : { draft: next, review: "waiting" as const, reviewNote: null };
}

/** What accepting the waiting code changes. */
export const acceptCode = ({ draft, revision }: Pick<Placed, "draft" | "revision">) => ({
	...(draft && { ...draft, revision: revision + 1 }),
	approved: true,
	review: null,
	reviewNote: null,
	draft: null,
});

const SHARE_SLUG = /^[a-z0-9][a-z0-9-]{0,63}$/;

/** The `shares` query of the update check: `slug@revision` pairs, at most 100, bad ones ignored. */
export function parseShareRevisions(raw: string | null): Map<string, number> {
	const out = new Map<string, number>();
	for (const pair of (raw ?? "").split(",").slice(0, 100)) {
		const at = pair.lastIndexOf("@");
		const slug = pair.slice(0, at);
		const rev = pair.slice(at + 1);
		if (at > 0 && SHARE_SLUG.test(slug) && /^[1-9]\d{0,8}$/.test(rev)) out.set(slug, Number(rev));
	}
	return out;
}

/** The description as stored: null when empty, or an error text when it is too long. */
export function readDescription(raw: unknown): { value: string | null } | { error: string } {
	const text = typeof raw === "string" ? raw.trim() : "";
	if (text.length > MAX_DESCRIPTION) return { error: t("store.the_description_is_limited_to_10") };
	return { value: text || null };
}

export const BASE: Record<"dark" | "light", Palette> = {
	dark: { ground: "#0a0607", tile: "#1a1314", text: "#d8d0cd" },
	light: { ground: "#dcd5d1", tile: "#ebe6e3", text: "#26211f" },
};

const FONTS: Record<string, string> = {
	rounded: `ui-rounded, "SF Pro Rounded", Nunito, "Varela Round", Quicksand, "Segoe UI Variable Display", system-ui, sans-serif`,
	serif: `"Iowan Old Style", "Palatino Linotype", Palatino, "Book Antiqua", Georgia, ui-serif, serif`,
	mono: `ui-monospace, "Cascadia Code", "JetBrains Mono", "SF Mono", Menlo, Consolas, monospace`,
	condensed: `Bahnschrift, "Roboto Condensed", "Arial Narrow", sans-serif-condensed, system-ui, sans-serif`,
};
const DEFAULT_FONT = `"Google Sans", "Segoe UI Variable Text", "Segoe UI", Roboto, system-ui, sans-serif`;
export const fontOf = (font?: string) => (!font ? undefined : Object.hasOwn(FONTS, font) ? FONTS[font] : `"${font}", ${DEFAULT_FONT}`);

function color(v: unknown) {
	if (typeof v !== "string") return undefined;
	const m = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(v.trim());
	if (!m) return undefined;
	const h = m[1].toLowerCase();
	return "#" + (h.length === 3 ? [...h].map((c) => c + c).join("") : h);
}

const number = (v: unknown, min: number, max: number) => (typeof v === "number" && Number.isFinite(v) ? Math.min(max, Math.max(min, v)) : undefined);

const slug = (text: string) =>
	text
		.normalize("NFKD")
		.toLowerCase()
		.replace(/[^a-z0-9]+/g, "-")
		.replace(/^-|-$/g, "")
		.slice(0, 40) || "theme";

function palette(v: any): Palette | undefined | null {
	if (v === undefined) return undefined;
	const p = { ground: color(v?.ground), tile: color(v?.tile), text: color(v?.text) };
	const desk = color(v?.desk);
	return p.ground && p.tile && p.text ? ({ ...p, ...(desk ? { desk } : {}) } as Palette) : null;
}

// Copied from themeCss in apps/ui/src/core/theme.ts. Taken out until nothing is left to take: what a removal joins cannot form an address again.
const OUTSIDE = /\\|@import|https?:|ftp:|\b(?!data:)[a-z][\w+.-]*:\/+|\/\//gi;
function themeCss(css: string) {
	let out = css
		.slice(0, 64 * 1024)
		.replace(/@import[^;]*;?/gi, "")
		.replace(/\t/g, " ");
	for (let before = ""; before !== out;) {
		before = out;
		out = out.replace(OUTSIDE, "");
	}
	return out.trim();
}

/** The cleaned theme, or a sentence saying what is wrong with it. */
export function readTheme(raw: unknown): Theme | string {
	if (!raw || typeof raw !== "object" || Array.isArray(raw)) return t("store.this_isnt_a_dashhub_theme_export");
	const v = raw as any;
	if (typeof v.dashhub_theme !== "number") return t("store.this_isnt_a_dashhub_theme_the");
	if (v.dashhub_theme > 1) return t("store.this_theme_comes_from_a_newer");
	const name = typeof v.name === "string" ? v.name.trim().slice(0, 40) : "";
	const accent = color(v.accent);
	if (!name) return t("store.the_theme_has_no_name");
	if (!accent) return t("store.the_accent_must_be_a_color");
	const dark = palette(v.dark),
		light = palette(v.light);
	if (dark === null || light === null) return t("store.each_palette_needs_ground_tile_and");
	const look: Theme = { dashhub_theme: 1, id: typeof v.id === "string" && /^[a-z0-9-]{1,40}$/.test(v.id) ? v.id : slug(name), name, accent };
	if (typeof v.author === "string" && v.author.trim()) look.author = v.author.trim().slice(0, 40);
	const editor = color(v.editor);
	if (editor) look.editor = editor;
	if (dark) look.dark = dark;
	if (light) look.light = light;
	if (typeof v.font === "string" && (Object.hasOwn(FONTS, v.font) || /^[\p{L}\p{N} -]{1,40}$/u.test(v.font.trim()))) {
		if (v.font.trim() && v.font !== "sans") look.font = v.font.trim();
	}
	const radius = number(v.radius, 0, 28),
		blur = number(v.blur, 0, 24),
		opacity = number(v.opacity, 0, 1);
	if (radius !== undefined) look.radius = Math.round(radius);
	if (blur) look.blur = Math.round(blur);
	if (opacity !== undefined && opacity < 1) look.opacity = Math.round(opacity * 100) / 100;
	if (v.nav === "slim") look.nav = "slim";
	if (["show", "swipe", "button"].includes(v.bar)) look.bar = v.bar;
	if (["left", "right", "top", "bottom"].includes(v.side)) look.side = v.side;
	if (typeof v.dots === "boolean") look.dots = v.dots;
	if (["left", "right", "top", "bottom"].includes(v.dotsAt)) look.dotsAt = v.dotsAt;
	if (["x", "y"].includes(v.swipe)) look.swipe = v.swipe;
	if (v.keys === "badge") look.keys = "badge";
	if (v.exact === true) look.exact = true;
	if (v.vivid === true) look.vivid = true;
	if (v.clear === true) look.clear = true;
	// Same rule as the app: no @import, no escapes, and no address of another site.
	const css = typeof v.css === "string" ? themeCss(v.css) : "";
	if (css) look.css = css;
	return look;
}

// Copied from apps/server/dashhub/dashboard/profiles.py: the actions that reach outside the deck.
const RISKY_ENDS = [".command", ".open", ".app", ".power", ".lock", ".sleep", ".close_window", ".recycle"];
const RISKY = new Set([
	...["keyboard.text", "keyboard.hotkey", "network.wake", "api.run", "api.refresh", "youtube.chat"],
	...["twitch.chat", "twitch.announce", "twitch.raid", "twitch.ad", "twitch.shoutout", "twitch.title", "twitch.category"],
]);
const RISKY_PLUGINS = new Set(["homeassistant", "googlehome"]);
export const isRisky = (id: string) => RISKY.has(id) || RISKY_ENDS.some((end) => id.endsWith(end)) || RISKY_PLUGINS.has(id.split(".")[0]);

const ACTION_LISTS = new Set(["actions", "holdActions", "doubleActions", "leftActions", "rightActions", "then", "else"]);

// A name before an @ or look-alike letters would pass for another site: such an address is shown as the browser reads it.
function plainAddress(url: string) {
	if (/^[\x21-\x7e]+$/.test(url) && !url.includes("@")) return url;
	try {
		const u = new URL(url.startsWith("//") ? `https:${url}` : url);
		u.username = u.password = "";
		return u.href;
	} catch {
		return url;
	}
}

/** What a widget does beyond drawing itself, read from every child, look and nested action. */
export function widgetFlags(widget: unknown): Flags {
	const runs = new Set<string>();
	const addresses = new Set<string>();
	let html = false;
	const walk = (v: unknown, inActions: boolean, depth: number): void => {
		if (!v || typeof v !== "object") return;
		/* Nobody can say what lies deeper, so a moderator looks. */
		if (depth > 64) return void (html = true);
		if (Array.isArray(v)) return v.forEach((x) => walk(x, inActions, depth + 1));
		const o = v as Record<string, unknown>;
		if (o.type === "html") html = true;
		if (o.type === "html" && typeof o.html === "string") for (const m of o.html.matchAll(ADDRESS)) addresses.add(plainAddress(m[0].replace(/[.,;]+$/, "")));
		if (o.type === "web" && typeof o.url === "string" && o.url.trim()) addresses.add(plainAddress(o.url.trim().slice(0, 300)));
		if (inActions && typeof o.do === "string" && o.do) runs.add(o.do.slice(0, 80));
		// A slider's control and a Home Assistant or Google Home widget act without an action list: the app holds them for a check too.
		if (!inActions && typeof o.control === "string" && o.control) runs.add(o.control.slice(0, 80));
		if (!inActions && typeof o.type === "string" && RISKY_PLUGINS.has(o.type.split(".")[0])) runs.add(o.type.slice(0, 80));
		for (const [k, x] of Object.entries(o)) walk(x, ACTION_LISTS.has(k), depth + 1);
	};
	walk(widget, false, 0);
	const list = [...runs].sort();
	return { html, runs: list, risky: list.filter(isRisky), addresses: [...addresses].slice(0, 50) };
}

/** The widget as stored, or a sentence saying what is wrong with it. */
export function readWidget(raw: unknown, bytes: number): Widget | string {
	if (bytes > MAX_BYTES) return t("store.a_widget_is_256_kb_at");
	if (!raw || typeof raw !== "object" || Array.isArray(raw)) return t("store.this_isnt_a_dashhub_widget_in");
	const v = raw as any;
	if (v.dashhub_widget !== 1) return typeof v.dashhub_widget === "number" ? t("store.this_widget_comes_from_a_newer") : t("store.this_isnt_a_dashhub_widget_the");
	const w = v.widget;
	if (!w || typeof w !== "object" || Array.isArray(w)) return t("store.the_widget_field_is_missing");
	if (typeof w.type !== "string" || !w.type.trim() || w.type.length > 60) return t("store.the_widget_has_no_type");
	if (v.needs !== undefined && (!Array.isArray(v.needs) || v.needs.some((n: unknown) => typeof n !== "string" || n.length > 60))) return t("store.needs_must_be_a_list_of");
	const name = typeof v.name === "string" && v.name.trim() ? v.name.trim().slice(0, 60) : w.type;
	return { ...v, dashhub_widget: 1, name, ...(v.needs ? { needs: [...new Set(v.needs as string[])].slice(0, 40) } : {}) };
}

/** What pasted text says it is, or null when it doesn't say. */
export function kindOfCode(text: string): Kind | null {
	try {
		const v = JSON.parse(text);
		return v?.dashhub_widget !== undefined ? "widget" : v?.dashhub_theme !== undefined ? "theme" : null;
	} catch {
		return null;
	}
}

/** Reads pasted text as the given kind. */
export function readShare(kind: Kind, text: string): { data: Theme | Widget; flags: Flags | null } | string {
	const bytes = new TextEncoder().encode(text).length;
	if (bytes > MAX_BYTES) return t("store.the_code_is_256_kb_at");
	let raw: unknown;
	try {
		raw = JSON.parse(text);
	} catch {
		return t("store.this_isnt_valid_json_copy_the");
	}
	if (kind === "theme") {
		const theme = readTheme(raw);
		return typeof theme === "string" ? theme : { data: theme, flags: null };
	}
	const widget = readWidget(raw, bytes);
	return typeof widget === "string" ? widget : { data: widget, flags: widgetFlags(widget.widget) };
}

const str = (v: unknown, max: number) => (typeof v === "string" && v.trim() ? v.trim().slice(0, max) : undefined);
const num = (v: unknown) => (typeof v === "number" && Number.isFinite(v) ? v : undefined);

export type Preview = ReturnType<typeof previewOf>;

/** The few fields the app and the cards need to draw a thumbnail without the whole code. */
export function previewOf(
	kind: Kind,
	data: unknown
): {
	accent?: string;
	dark?: Palette;
	light?: Palette;
	font?: string;
	radius?: number;
	opacity?: number;
	type?: string;
	w?: number;
	h?: number;
	icon?: string;
	label?: string;
	bg?: string;
	corners?: number;
} {
	if (kind === "theme") {
		const t = data as Theme;
		return { accent: t.accent, dark: t.dark, light: t.light, font: t.font, radius: t.radius, opacity: t.opacity };
	}
	const w = ((data as Widget).widget ?? {}) as Record<string, unknown>;
	return {
		type: String(w.type ?? ""),
		w: num(w.w),
		h: num(w.h),
		icon: str(w.icon, 40),
		label: str(w.label, 60),
		bg: str(w.bg, 60),
		corners: num(w.corners),
		opacity: num(w.opacity),
	};
}

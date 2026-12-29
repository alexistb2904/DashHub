import { signal } from "@preact/signals";
import { accentOf, DEFAULT_ACCENT } from "../../core/appearance";
import { t } from "../../core/i18n";
import { deck, say, type Deck } from "../../core/store";
import { asLook, LOOK_BYTES, NAV, readLook, slug, FONT_FILE, FONTS, type Look, type Nav, type Palette, type Theme } from "../../core/theme";
import { setEditorAccent } from "../../core/server";
import { dialog, fetchShare, mutate } from "../model";

export const BASE: Record<"dark" | "light", Palette> = {
	dark: { ground: "#0a0607", tile: "#1e1719", text: "#ebe5e2" },
	light: { ground: "#e4ddd9", tile: "#f9f5f3", text: "#221d1b" },
};

export const builtinLooks = signal<Look[] | null>(null);
export const themesWanted = signal(false);
// Lists load on the first render that needs them, and again a minute after a failure, never in a loop.
let asked = 0;
export function loadLooks() {
	if (Date.now() - asked < 60_000 && asked) return;
	asked = Date.now();
	fetch("/api/admin/themes")
		.then((r) => (r.ok ? r.json() : Promise.reject()))
		.then((list: unknown[]) => {
			asked = Infinity;
			builtinLooks.value = list.map(asLook).filter((l): l is Look => !!l);
		})
		.catch(() => {
			builtinLooks.value ??= [];
		});
}

const builtinIds = () => new Set((builtinLooks.value ?? []).map((l) => l.id));
export const currentLook = () => asLook(deck.value?.theme.look);
/** The owner's themes, and the one in use when an update took it out of the built-in ones. */
export const savedLooks = () => {
	const own = (deck.value?.themes ?? []).map(asLook).filter((l): l is Look => !!l && !builtinIds().has(l.id));
	const worn = currentLook();
	return worn && builtinLooks.value && !builtinIds().has(worn.id) && !own.some((l) => l.id === worn.id) ? [worn, ...own] : own;
};
export const isSaved = (look?: Look) => !!look && (deck.value?.themes ?? []).some((l) => l?.id === look.id) && !builtinIds().has(look.id);
const BUILTIN_NAMES: Record<string, string> = {
	minimal: "Minimal",
	"dashhub-graphite": "Graphite",
	"dashhub-midnight": "Midnight",
	"dashhub-ocean": "Ocean",
	"dashhub-forest": "Forest",
	"dashhub-grape": "Grape",
	"dashhub-candy": "Candy",
	"dashhub-coral": "Coral",
	"dashhub-cobalt": "Cobalt",
	paper: "Paper",
	terminal: "Terminal",
};
export const lookName = (look?: Look) =>
	!look ? t("settings.theme_default") : BUILTIN_NAMES[look.id] === look.name && builtinIds().has(look.id) ? t(`settings.theme_name_${look.id.replace("dashhub-", "")}`) : look.name;

const navIn = (from: Nav): Nav => Object.fromEntries(NAV.filter((key) => from[key] !== undefined).map((key) => [key, from[key]]));
const snapshot = (theme: Theme) => ({ ...(theme.look ? { look: theme.look } : {}), accent: theme.accent, ...(theme.css ? { css: theme.css } : {}), ...navIn(theme) });

// The screens' CSS is the owner's own when it differs from what the current theme brought.
const ownCss = (theme: Theme) => !!theme.css?.trim() && theme.css !== (theme.look?.css ?? "");

type Answers = { css?: "theirs" | "mine"; nav?: "theirs" | "mine" };
/** The answers of a page that never asks. The setup fills it. */
export const unasked: Answers = {};

/** The navigation settings of a theme that would change what the screens show today. */
const navChanges = (theme: Theme, look?: Look) => NAV.filter((key) => (look?.[key] ?? theme[key]) !== (theme[key] ?? theme.look?.[key]));

// Taken out of the built-in ones: whoever still wears one keeps it as their own when they change.
const RETIRED = new Set(["ink", "moss", "glass"]);

function wear(x: { theme: Theme; themes?: Deck["themes"] }, look: Look | undefined, { css, nav }: Answers) {
	const keep = ownCss(x.theme) && css === "mine";
	const mine = nav === "mine" ? { ...navIn(x.theme.look ?? {}), ...navIn(x.theme) } : undefined;
	if (look && mine) look = Object.fromEntries(Object.entries(look).filter(([key]) => !(NAV as readonly string[]).includes(key))) as Look;
	x.theme.previous = snapshot(x.theme);
	const old = asLook(x.theme.look);
	if (old && RETIRED.has(old.id) && !x.themes?.some((l) => l?.id === old.id)) x.themes = [...(x.themes ?? []), old];
	if (look) {
		x.theme.look = look;
		x.theme.accent = look.accent;
		// The bar a theme brings replaces the one of the settings, or it would never show. A theme without one leaves it alone.
		for (const key of NAV) if (look[key] !== undefined) delete x.theme[key];
		if (look.editor) setEditorAccent("system");
	} else {
		delete x.theme.look;
		x.theme.accent = DEFAULT_ACCENT;
	}
	Object.assign(x.theme, mine);
	if (keep) return;
	if (look?.css) x.theme.css = look.css;
	else if (!ownCss({ ...x.theme, look: x.theme.previous.look })) delete x.theme.css;
}

// A theme asks before it replaces CSS the owner wrote or changes the navigation of the screens. Without an answer nothing changes.
export const lookAsk = signal<{ look?: Look; about: "css" | "nav"; answers: Answers } | null>(null);

export function applyLook(look?: Look, answers: Answers = unasked) {
	const theme = deck.value?.theme;
	if (!theme) return;
	if ((look?.id ?? "") === (theme.look?.id ?? "") && JSON.stringify(look) === JSON.stringify(theme.look)) return;
	if (look?.css && !answers.css && ownCss(theme) && theme.css !== look.css) return void (lookAsk.value = { look, about: "css", answers });
	if (!answers.nav && navChanges(theme, look).length) return void (lookAsk.value = { look, about: "nav", answers });
	mutate((x) => wear(x, look, answers));
}

export function undoLook() {
	const before = deck.value?.theme.previous;
	if (!before) return;
	mutate((x) => {
		const now = snapshot(x.theme);
		if (before.look) x.theme.look = before.look;
		else delete x.theme.look;
		x.theme.accent = before.accent;
		if (before.css) x.theme.css = before.css;
		else delete x.theme.css;
		for (const key of NAV) delete x.theme[key];
		Object.assign(x.theme, navIn(before));
		x.theme.previous = now;
	});
}

function freeId(base: string) {
	const taken = new Set([...builtinIds(), ...(deck.value?.themes ?? []).map((l) => l?.id)]);
	let id = base.slice(0, 36),
		n = 2;
	while (taken.has(id)) id = `${base.slice(0, 36)}-${n++}`;
	return id;
}

function saveLook(look: Look, apply = true) {
	const kept = { ...look, id: freeId(look.id) };
	mutate((x) => {
		x.themes = [...(x.themes ?? []), kept];
	});
	if (apply) applyLook(kept);
	return kept;
}

/** Changes the theme in use, whichever it is. A built-in one stays as it is: the change goes to a copy that takes its place on the screens. */
export function tuneLook(change: (look: Look) => Look) {
	const look = currentLook();
	if (look && isSaved(look)) return updateLook(look.id, change);
	const copy = copyOf(look, t("settings.theme_new_name"));
	const own = deck.value!.theme.accent;
	const next = asLook(change({ ...copy, accent: own === "system" ? copy.accent : own }));
	if (!next) return;
	mutate((x) => {
		if (next.editor && next.editor !== copy.editor) setEditorAccent("system");
		x.themes = [...(x.themes ?? []), next];
		x.theme.previous = snapshot(x.theme);
		x.theme.look = next;
		if (x.theme.accent !== "system") x.theme.accent = next.accent;
	});
}

export function copyOf(look?: Look, named?: string): Look {
	const from = look ?? { dashhub_theme: 1 as const, id: "dashhub", name: lookName(), accent: accentOf(deck.value?.theme) ?? DEFAULT_ACCENT, ...BASE };
	const { author: _, ...rest } = from;
	const name = (named ?? t("settings.theme_copy_of", { name: lookName(look) })).slice(0, 40);
	return { ...rest, dark: from.dark ?? BASE.dark, light: from.light ?? BASE.light, id: freeId(slug(name)), name };
}

export const duplicateLook = (look?: Look, named?: string) => saveLook(copyOf(look, named));

// Customize on a theme that cannot change shows a copy, saved on the first change only.
export const draft = signal<Look | null>(null);

export function updateLook(id: string, change: (look: Look) => Look) {
	const unsaved = draft.peek();
	if (unsaved?.id === id) {
		if (JSON.stringify(change(structuredClone(unsaved))) === JSON.stringify(unsaved)) return;
		draft.value = null;
		saveLook(unsaved);
	}
	mutate((x) => {
		const at = (x.themes ?? []).findIndex((l) => l?.id === id);
		const next = at >= 0 && asLook(change(structuredClone(x.themes![at])));
		if (!next) return;
		const recolored = next.accent !== x.themes![at].accent;
		x.themes![at] = next;
		if (x.theme.look?.id === id) {
			if (!ownCss(x.theme)) {
				if (next.css) x.theme.css = next.css;
				else delete x.theme.css;
			}
			if (next.editor && next.editor !== x.theme.look.editor) setEditorAccent("system");
			x.theme.look = next;
			if (recolored) x.theme.accent = next.accent;
		}
	});
}

export function exportLook(look: Look) {
	const url = URL.createObjectURL(new Blob([JSON.stringify(packLook(look), null, "\t") + "\n"], { type: "application/json" }));
	const a = Object.assign(document.createElement("a"), { href: url, download: `${look.id}.dashhub-theme.json` });
	a.click();
	setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function removeLook(look: Look) {
	mutate((x) => {
		x.themes = (x.themes ?? []).filter((l) => l?.id !== look.id);
		if (!x.themes.length) delete x.themes;
	});
	say(t("settings.theme_removed", { name: look.name }));
}

// Nothing of a file is kept unless every value checks out, and a font the PC lacks is asked about first.
export async function readLookFile(file: File): Promise<string | { look: Look; missing?: string }> {
	if (file.size > LOOK_BYTES) return t("settings.theme_error_size");
	let raw: unknown;
	try {
		raw = JSON.parse(await file.text());
	} catch {
		return t("settings.theme_error_json");
	}
	const look = readLook(raw);
	return typeof look === "string" ? t(look) : fontFor(look);
}

export function keepImported(look: Look, apply?: boolean) {
	const kept = saveLook(look, !!apply);
	say(t("settings.theme_imported", { name: kept.name }));
}

export const fontAsk = signal<{ look: Look; missing: string; apply?: boolean } | null>(null);

export function take(got: { look: Look; missing?: string }, apply = true) {
	if (got.missing) fontAsk.value = { look: got.look, missing: got.missing, apply };
	else keepImported(got.look, apply);
}

export const installing = signal("");
export async function installShared(slugName: string) {
	installing.value = slugName;
	try {
		const { data, share } = await fetchShare(slugName);
		const look = readLook(data);
		if (typeof look === "string") return say(t("settings.theme_store_failed"));
		take(await fontFor(share ? { ...look, share } : look), true);
	} catch {
		say(t("settings.theme_store_failed"));
	} finally {
		installing.value = "";
	}
}

export async function updateSharedTheme(slug: string, targets: string[]) {
	const { data, share } = await fetchShare(slug);
	const look = readLook(data);
	if (!share || typeof look === "string") throw new Error();
	const { look: fresh } = await fontFor(look);
	mutate((x) => {
		x.themes = (x.themes ?? []).map((l) => {
			if (!targets.includes(l?.id) || l.share?.slug !== slug) return l;
			const next = { ...fresh, id: l.id, share };
			if (x.theme.look?.id === l.id) {
				if (!ownCss(x.theme)) {
					if (next.css) x.theme.css = next.css;
					else delete x.theme.css;
				}
				x.theme.look = next;
				x.theme.accent = next.accent;
			}
			return next;
		});
	}, true);
}

export function openThemeStore() {
	themesWanted.value = true;
	dialog.value = null;
	queueMicrotask(() => (dialog.value = "plugins"));
}

export const editingLook = signal<string | null>(null);

// Only a theme of the owner's own can change: a built-in one is duplicated first, so it is always there to go back to.
export function editLook(look?: Look) {
	const own = look && isSaved(look) ? look : null;
	draft.value = own ? null : copyOf(look);
	if (own && own.id !== currentLook()?.id) applyLook(own);
	editingLook.value = (own ?? draft.value!).id;
}

export const createLook = () => (editingLook.value = duplicateLook(currentLook(), t("settings.theme_new_name")).id);

export function copyLook(look?: Look) {
	editingLook.value = duplicateLook(look).id;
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

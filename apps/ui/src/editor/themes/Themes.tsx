import { signal } from "@preact/signals";
import { useId, useLayoutEffect, useRef, useState } from "preact/hooks";
import { accentOf, day, DEFAULT_ACCENT } from "../../core/appearance";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { deck, say, type Deck, type Side } from "../../core/store";
import { asLook, contrast, deskOf, fontFace, legible, fontOf, FONTS, LOOK_BYTES, NAV, readLook, slug, type Bar, type Look, type Nav, type Palette, type Theme } from "../../core/theme";
import { dotsSide, navOf } from "../../core/profiles";
import { NavField, putNav } from "./NavField";
import { editorColor, setEditorAccent } from "../../core/server";
import { dialog, fetchShare, fontFor, mutate, packLook, systemFonts, uploadFont, useFont } from "../model/model";
import { AiCard, AiGuide } from "../assistant/AiGuide";
import { CssField } from "../code/Code";
import { rank } from "../library/search";
import { MoreShares, ShareMeta, ShelfSearch, SortBy, useShares, words, type SharedItem, type Sort } from "../library/Shelf";
import { ColorPop, Modal, PointMenu, Select, Switch, Track } from "../controls/ui";

const BASE: Record<"dark" | "light", Palette> = {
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
const isSaved = (look?: Look) => !!look && (deck.value?.themes ?? []).some((l) => l?.id === look.id) && !builtinIds().has(look.id);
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

function copyOf(look?: Look, named?: string): Look {
	const from = look ?? { dashhub_theme: 1 as const, id: "dashhub", name: lookName(), accent: accentOf(deck.value?.theme) ?? DEFAULT_ACCENT, ...BASE };
	const { author: _, ...rest } = from;
	const name = (named ?? t("settings.theme_copy_of", { name: lookName(look) })).slice(0, 40);
	return { ...rest, dark: from.dark ?? BASE.dark, light: from.light ?? BASE.light, id: freeId(slug(name)), name };
}

export const duplicateLook = (look?: Look, named?: string) => saveLook(copyOf(look, named));

// Customize on a theme that cannot change shows a copy, saved on the first change only.
const draft = signal<Look | null>(null);

function updateLook(id: string, change: (look: Look) => Look) {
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

function exportLook(look: Look) {
	const url = URL.createObjectURL(new Blob([JSON.stringify(packLook(look), null, "\t") + "\n"], { type: "application/json" }));
	const a = Object.assign(document.createElement("a"), { href: url, download: `${look.id}.dashhub-theme.json` });
	a.click();
	setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function removeLook(look: Look) {
	mutate((x) => {
		x.themes = (x.themes ?? []).filter((l) => l?.id !== look.id);
		if (!x.themes.length) delete x.themes;
	});
	say(t("settings.theme_removed", { name: look.name }));
}

// Nothing of a file is kept unless every value checks out, and a font the PC lacks is asked about first.
async function readLookFile(file: File): Promise<string | { look: Look; missing?: string }> {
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

function keepImported(look: Look, apply?: boolean) {
	const kept = saveLook(look, !!apply);
	say(t("settings.theme_imported", { name: kept.name }));
}

const fontAsk = signal<{ look: Look; missing: string; apply?: boolean } | null>(null);

function take(got: { look: Look; missing?: string }, apply = true) {
	if (got.missing) fontAsk.value = { look: got.look, missing: got.missing, apply };
	else keepImported(got.look, apply);
}

function FontAsk() {
	const asking = fontAsk.value;
	if (!asking) return null;
	const close = (e: Event) => (e.currentTarget as HTMLElement).closest("dialog")?.close();
	return (
		<Modal
			class="look-font-ask"
			title={t("settings.theme_font_missing_title")}
			onClose={() => (fontAsk.value = null)}
			footer={
				<>
					<button type="button" class="btn" onClick={close}>
						{t("setup.cancel")}
					</button>
					<button
						type="button"
						class="btn primary"
						onClick={(e) => {
							keepImported(asking.look, asking.apply);
							close(e);
						}}>
						{t("hub.continue")}
					</button>
				</>
			}>
			<p class="look-font-ask-text">{t("settings.theme_font_missing_text", { name: asking.missing })}</p>
		</Modal>
	);
}

export function LookAsk() {
	const ask = lookAsk.value;
	if (!ask) return null;
	const { look, about, answers } = ask;
	const pick = (e: Event, answer: "theirs" | "mine") => {
		const box = (e.currentTarget as HTMLElement).closest("dialog");
		applyLook(look, { ...answers, [about]: answer });
		if (lookAsk.value === ask) box?.close();
	};
	return (
		<Modal
			key={about}
			class="look-font-ask"
			title={t(`settings.theme_${about}_ask_title`)}
			onClose={() => (lookAsk.value = null)}
			footer={
				<>
					<button type="button" class="btn" onClick={(e) => pick(e, "mine")}>
						{t(`settings.theme_${about}_keep`)}
					</button>
					<button type="button" class="btn primary" onClick={(e) => pick(e, "theirs")}>
						{t(`settings.theme_${about}_replace`)}
					</button>
				</>
			}>
			<p class="look-font-ask-text">{t(`settings.theme_${about}_ask_text`, { name: lookName(look) })}</p>
		</Modal>
	);
}

const installing = signal("");
async function installShared(slugName: string) {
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

function CommunityCard({ look, item }: { look: Look; item: SharedItem }) {
	const own = savedLooks().find((l) => l.id === look.id) ?? asLook((deck.value?.themes ?? []).find((l) => l?.share?.slug === look.id));
	const busy = installing.value === look.id;
	return (
		<li class={`look-card${own && currentLook()?.id === own.id ? " on" : ""}`} style={{ "--tools": 0 }}>
			<button type="button" class="look-card-main" aria-busy={busy} disabled={busy} onClick={() => (own ? applyLook(own) : installShared(look.id))}>
				<LookThumb look={look} />
				<span class="look-card-text">
					<span class="look-name">{look.name}</span>
					<span class="hint">{own ? t("settings.theme_installed") : look.author ? t("editor.market_by", { name: look.author }) : t("settings.theme_get")}</span>
				</span>
			</button>
			<ShareMeta item={item} />
		</li>
	);
}

function CommunityLooks({ query }: { query: string }) {
	const [sort, setSort] = useState<Sort>("new");
	const shares = useShares("theme", sort, query);
	const { find, loading, failed } = shares;
	const all = shares.items.flatMap((item) => {
		const look = readLook({ ...item.preview, dashhub_theme: 1, id: item.slug, name: item.title, author: item.author });
		return typeof look === "string" ? [] : [{ ...words(item), item, look }];
	});
	const shown = find ? rank(find, all) : all;
	return (
		<section class="mk-section" aria-busy={loading}>
			<div class="mk-section-head look-head">
				<h4>{t("settings.theme_community")}</h4>
				{!!shown.length && <span class="count">{`${shown.length}${shares.next ? "+" : ""}`}</span>}
				<span class="look-head-tools">
					<SortBy value={sort} onChange={setSort} />
					<a class="btn small ghost" href="https://dashhub.alexistb.com/share?kind=theme" target="_blank" rel="noopener noreferrer">
						<Icon name="external" size={14} />
						{t("settings.theme_share")}
					</a>
				</span>
			</div>
			{failed && !all.length ? (
				<p class="hint">{t("settings.theme_community_offline")}</p>
			) : !loading && !all.length && !query ? (
				<p class="hint">{t("settings.theme_community_empty")}</p>
			) : !loading && !shown.length ? (
				<p class="hint" role="status">
					{t("editor.nothing_matches_query", { query })}
				</p>
			) : (
				<>
					<ul class="look-cards">
						{shown.map(({ look, item }) => (
							<CommunityCard key={look.id} look={look} item={item} />
						))}
					</ul>
					<MoreShares shares={shares} />
				</>
			)}
		</section>
	);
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

function copyLook(look?: Look) {
	editingLook.value = duplicateLook(look).id;
}


type Thumb = { look?: Look; mode?: "dark" | "light"; big?: boolean; side?: Side; bar?: Bar; slim?: boolean; dots?: boolean; dotsAt?: Side; swipe?: "x" | "y"; phone?: boolean };

/** A small drawing of the screens under a theme. The navigation is the theme's own unless the caller gives another. `phone` adds the bar hidden on a phone. */
export function LookThumb({ look, mode, big, phone, swipe, ...nav }: Thumb) {
	const brought = navOf({ look });
	const { side = brought.side ?? "left", bar = brought.bar, slim = brought.slim, dots = brought.dots } = nav;
	const dotsAt = nav.dotsAt ?? dotsSide({ ...brought, bar }, side);
	const apart = dots && dotsAt !== side;
	const at = mode ?? (day.value ? "light" : "dark");
	const own = look?.[at] ?? BASE[at];
	const p = look?.exact ? own : legible(own);
	const r = look?.radius ?? 14;
	const face = fontFace(look);
	return (
		<span
			class={`look-thumb${big ? " big" : ""}${slim ? " slim" : ""}${dots && !apart ? " dots" : ""}${look?.keys ? " badge-keys" : ""}`}
			data-at={side}
			data-dots={apart ? dotsAt : undefined}
			data-bar={bar}
			aria-hidden="true"
			style={{
				"--lg": p.ground,
				"--lt": p.tile,
				"--lx": p.text,
				"--la": look?.accent ?? DEFAULT_ACCENT,
				"--lr": `${big ? Math.round(r * 0.6) : Math.max(r ? 1 : 0, Math.round(r / 3))}px`,
				"--lo": look?.opacity ?? 1,
				fontFamily: fontOf(look) || undefined,
			}}>
			{face && <style>{face}</style>}
			{bar === "show" && (
				<i class="look-rail">
					<b />
					<b />
					<b />
				</i>
			)}
			<i class="look-tiles">
				<b class="on">Aa</b>
				<b>12°</b>
				<b>{big && <Icon name="lightbulb" size={28} />}</b>
				<b>{big && <Icon name="music" size={28} />}</b>
			</i>
			{bar !== "show" && ((dots && !apart) || bar === "button") && (
				<i class="look-edge">
					{dots && !apart && [0, 1, 2].map((n) => <b key={n} />)}
					{bar === "button" && <Icon name={{ left: "chevron-right", right: "chevron-left", top: "chevron-down", bottom: "chevron-up" }[side]} size={big ? 16 : 10} />}
				</i>
			)}
			{apart && (
				<i class="look-spot">
					{[0, 1, 2].map((n) => (
						<b key={n} />
					))}
				</i>
			)}
			{swipe && (
				<i class="look-swipe" data-way={swipe}>
					<Icon name={swipe === "x" ? "chevron-left" : "chevron-up"} size={12} />
					<b />
					<Icon name={swipe === "x" ? "chevron-right" : "chevron-down"} size={12} />
				</i>
			)}
			{phone && (
				<i class="look-phone">
					<b />
					<b />
				</i>
			)}
		</span>
	);
}

function UndoLook() {
	const before = deck.value?.theme.previous;
	if (!before || (before.look?.id ?? "") === (deck.value?.theme.look?.id ?? "")) return null;
	return (
		<button type="button" class="btn small ghost look-undo" onClick={undoLook}>
			<Icon name="undo" size={14} />
			{t("settings.theme_back_to", { name: lookName(asLook(before.look)) })}
		</button>
	);
}

type MenuAt = { x: number; y: number; look?: Look };
type OpenMenu = (e: MouseEvent, look?: Look) => void;

// Right click on a theme, or its "more" button for touch and keyboard, opens the same small menu.
function useLookMenu(): [preact.JSX.Element | null, OpenMenu] {
	const [at, setAt] = useState<MenuAt | null>(null);
	const open: OpenMenu = (e, look) => {
		e.preventDefault();
		e.stopPropagation();
		const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
		setAt(e.type === "contextmenu" && e.clientX ? { x: e.clientX, y: e.clientY, look } : { x: r.left, y: r.bottom + 4, look });
	};
	return [at && <LookMenu at={at} onClose={() => setAt(null)} />, open];
}

function LookMenu({ at, onClose }: { at: MenuAt; onClose: () => void }) {
	const [sure, setSure] = useState(false);
	const { look } = at;
	const saved = isSaved(look);
	useLayoutEffect(() => setSure(false), [at]);
	return (
		<PointMenu at={at} label={lookName(look)} class="look-menu" onClose={onClose}>
			{(close) => {
				const item = (icon: string, label: string, run: () => void) => (
					<button
						type="button"
						role="menuitem"
						class="select-opt"
						onClick={() => {
							close();
							run();
						}}>
						<Icon name={icon} size={16} />
						<span class="select-text">{label}</span>
					</button>
				);
				return (
					<>
						{saved ? item("edit", t("settings.theme_edit"), () => editLook(look)) : item("copy", t("settings.theme_duplicate"), () => copyLook(look))}
						{look && item("download", t("settings.theme_export"), () => exportLook(look))}
						{saved && look && (
							<>
								<hr />
								<button
									type="button"
									role="menuitem"
									class={`select-opt${sure ? " danger" : ""}`}
									onClick={() => {
										if (!sure) return setSure(true);
										close();
										removeLook(look);
									}}>
									<Icon name="trash" size={16} />
									<span class="select-text">{t(sure ? "settings.theme_remove_sure" : "settings.theme_remove")}</span>
								</button>
							</>
						)}
					</>
				);
			}}
		</PointMenu>
	);
}

function LookOption({ look, current, menu }: { look?: Look; current?: Look; menu: OpenMenu }) {
	const on = (look?.id ?? "") === (current?.id ?? "");
	return (
		<span class="look-slot" onContextMenu={(e) => menu(e, look)}>
			<button type="button" class={`look-opt${on ? " on" : ""}`} aria-pressed={on} onClick={() => applyLook(look)}>
				<LookThumb look={look} />
				<span class="look-name">{lookName(look)}</span>
			</button>
			{isSaved(look) && (
				<button type="button" class="mini look-more" aria-haspopup="menu" aria-label={t("settings.theme_options", { name: lookName(look) })} title={t("settings.theme_options", { name: lookName(look) })} onClick={(e) => menu(e, look)}>
					<Icon name="more" size={16} />
				</button>
			)}
		</span>
	);
}

// Settings shows a few of the owner's themes, the one in use always among them: a long list waits behind one button.
function LookGrid({ few }: { few?: number }) {
	const current = currentLook();
	const [menuEl, menu] = useLookMenu();
	const [all, setAll] = useState(false);
	const saved = savedLooks();
	const shown = all || !few || saved.length <= few ? saved : saved.filter((l, i) => i < few || l.id === current?.id);
	return (
		<>
			<div class="look-grid">
				{[undefined, ...(builtinLooks.value ?? []), ...shown].map((look) => (
					<LookOption key={look?.id ?? ""} look={look} current={current} menu={menu} />
				))}
				{menuEl}
			</div>
			{shown.length < saved.length && (
				<button type="button" class="btn small ghost look-all" onClick={() => setAll(true)}>
					<Icon name="chevron-down" size={14} />
					{t("settings.theme_show_all", { n: saved.length })}
				</button>
			)}
		</>
	);
}


// Two clicks from the editor's top bar: open, pick.
export function ThemeButton() {
	const uid = useId().replace(/[^a-z0-9]/gi, "");
	const pop = useRef<HTMLDivElement>(null);
	const current = currentLook();
	const leave = (go: () => void) => {
		pop.current?.hidePopover();
		go();
	};
	return (
		<>
			<button
				type="button"
				class="btn ed-icon ed-theme"
				aria-haspopup="dialog"
				aria-label={t("settings.theme_short")}
				title={t("settings.theme_pick")}
				popovertarget={`look-${uid}`}
				style={{ anchorName: `--look-${uid}` }}
				onPointerEnter={loadLooks}
				onFocus={loadLooks}>
				<Icon name="palette" size={18} />
			</button>
			<div
				ref={pop}
				id={`look-${uid}`}
				popover="auto"
				role="dialog"
				aria-label={t("settings.theme_pick")}
				class="select-pop look-pop"
				style={{ positionAnchor: `--look-${uid}` }}
				onToggle={(e) => {
					if (e.newState !== "open" || !pop.current) return;
					loadLooks();
					pop.current.querySelector<HTMLElement>(".look-opt.on, .look-opt")?.focus();
				}}>
				<div class="look-pop-head">
					<strong>{t("settings.theme_pick")}</strong>
					<UndoLook />
				</div>
				<LookGrid />
				<div class="look-pop-foot">
					<button type="button" class="btn small ghost" onClick={() => leave(openThemeStore)}>
						<Icon name="store" size={14} />
						{t("settings.theme_more")}
					</button>
					<button type="button" class="btn small ghost" onClick={() => leave(() => editLook(current))}>
						<Icon name="edit" size={14} />
						{t("settings.theme_customize")}
					</button>
				</div>
			</div>
		</>
	);
}

function LookCard({ look, current, saved, menu }: { look?: Look; current?: Look; saved?: boolean; menu: OpenMenu }) {
	const on = (look?.id ?? "") === (current?.id ?? "");
	const [sure, setSure] = useState(false);
	const name = lookName(look);
	return (
		<li class={`look-card${on ? " on" : ""}`} style={{ "--tools": saved ? 4 : look ? 2 : 1 }} onContextMenu={(e) => menu(e, look)}>
			<button type="button" class="look-card-main" aria-pressed={on} onClick={() => applyLook(look)}>
				<LookThumb look={look} />
				<span class="look-card-text">
					<span class="look-name">{name}</span>
					<span class="hint">{on ? t("settings.theme_in_use") : look?.author ? t("editor.market_by", { name: look.author }) : t("settings.theme_by_dashhub")}</span>
				</span>
			</button>
			<span class="look-card-tools">
				{saved && look && (
					<button type="button" class="mini" title={t("settings.theme_edit")} aria-label={`${t("settings.theme_edit")} ${name}`} onClick={() => editLook(look)}>
						<Icon name="edit" size={16} />
					</button>
				)}
				<button type="button" class="mini" title={t("settings.theme_duplicate")} aria-label={`${t("settings.theme_duplicate")} ${name}`} onClick={() => copyLook(look)}>
					<Icon name="copy" size={16} />
				</button>
				{look && (
					<button type="button" class="mini" title={t("settings.theme_export")} aria-label={`${t("settings.theme_export")} ${name}`} onClick={() => exportLook(look)}>
						<Icon name="download" size={16} />
					</button>
				)}
				{saved && look && (
					<button
						type="button"
						class={`mini${sure ? " danger" : ""}`}
						title={t(sure ? "settings.theme_remove_sure" : "settings.theme_remove")}
						aria-label={`${t(sure ? "settings.theme_remove_sure" : "settings.theme_remove")} ${look.name}`}
						onBlur={() => setSure(false)}
						onClick={() => (sure ? removeLook(look) : setSure(true))}>
						<Icon name="trash" size={16} />
					</button>
				)}
			</span>
		</li>
	);
}

export function ImportLook({ ghost }: { ghost?: boolean }) {
	const picker = useRef<HTMLInputElement>(null);
	const [error, setError] = useState("");
	return (
		<>
			<button type="button" class={`btn small${ghost ? " ghost" : ""}`} onClick={() => picker.current?.click()}>
				<Icon name="upload" size={14} />
				{t("settings.theme_import")}
			</button>
			<input
				ref={picker}
				type="file"
				accept=".json,application/json"
				hidden
				onChange={async (e) => {
					const file = e.currentTarget.files?.[0];
					e.currentTarget.value = "";
					if (!file) return;
					const got = await readLookFile(file);
					setError(typeof got === "string" ? got : "");
					if (typeof got === "string") return;
					take(got);
				}}
			/>
			{error && (
				<p class="hint warn look-error" role="alert">
					{error}
				</p>
			)}
		</>
	);
}

/** Lets the owner's AI design the theme, from the one in use. */
export function AiLook() {
	const [open, setOpen] = useState(false);
	const look = currentLook();
	const theme = deck.value?.theme;
	const now = { ...packLook(copyOf(look, lookName(look))), accent: accentOf(theme) };
	return (
		<>
			<AiCard about="theme" onClick={() => setOpen(true)} />
			{open && (
				<AiGuide
					about="theme"
					start={`- My screens are in ${day.value ? "light" : "dark"} mode.\n- This is my current theme. I chose it as a starting point:\n\n\`\`\`json\n${JSON.stringify(now, null, 2)}\n\`\`\``}
					take={async (json) => {
						const got = await readLookFile(new File([json], "theme.json"));
						if (typeof got === "string") return got;
						take(got);
						setOpen(false);
					}}
					onClose={() => setOpen(false)}
				/>
			)}
		</>
	);
}

function CreateLook({ primary }: { primary?: boolean }) {
	return (
		<button type="button" class={`btn small${primary ? " primary" : ""}`} onClick={createLook}>
			<Icon name="plus" size={14} />
			{t("settings.theme_create")}
		</button>
	);
}

// The Themes shelf of the store: the same cards as the extensions, a click applies, another click on Back undoes.
export function ThemeStore() {
	loadLooks();
	const [query, setQuery] = useState("");
	const q = query.trim();
	const current = currentLook();
	const matching = <T extends Look | undefined>(looks: T[]) =>
		q ? rank(q, looks.map((look) => ({ name: lookName(look), text: `${lookName(look)} ${look?.author ?? ""}`, look }))).map((x) => x.look) : looks;
	const builtin = matching([undefined, ...(builtinLooks.value ?? [])]);
	const saved = matching(savedLooks());
	const [menuEl, menu] = useLookMenu();
	return (
		<div class="look-store">
			<ShelfSearch kind="theme" label={t("settings.theme_store_search")} value={query} onChange={setQuery} />
			<div class="look-store-bar">
				<p class="hint">{t("settings.theme_store_hint")}</p>
				<UndoLook />
			</div>
			{builtin.length > 0 && (
				<section class="mk-section" aria-busy={!builtinLooks.value}>
					<div class="mk-section-head">
						<h4>{t("settings.theme_builtin")}</h4>
					</div>
					<ul class="look-cards">
						{builtin.map((look) => (
							<LookCard key={look?.id ?? ""} look={look} current={current} menu={menu} />
						))}
					</ul>
				</section>
			)}
			{(!q || saved.length > 0) && (
				<section class="mk-section">
					<div class="mk-section-head look-head">
						<h4>{t("settings.theme_yours")}</h4>
						{!!saved.length && <span class="count">{saved.length}</span>}
						<span class="look-head-tools">
							<ImportLook />
							<CreateLook primary />
						</span>
					</div>
					{!q && <AiLook />}
					{saved.length ? (
						<ul class="look-cards">
							{saved.map((look) => (
								<LookCard key={look.id} look={look} current={current} menu={menu} saved />
							))}
						</ul>
					) : (
						<p class="hint">{t("settings.theme_yours_empty")}</p>
					)}
				</section>
			)}
			<CommunityLooks query={q} />
			{menuEl}
		</div>
	);
}

// Settings > Appearance: the same grid as the top bar, so changing theme never leaves Settings.
export function LookSettings() {
	loadLooks();
	const current = currentLook();
	return (
		<div class="look-settings">
			<LookGrid few={6} />
			<div class="look-settings-tools">
				<button type="button" class="btn small" onClick={() => editLook(current)}>
					<Icon name="edit" size={14} />
					{t(isSaved(current) ? "settings.theme_edit_this" : "settings.theme_customize")}
				</button>
				<CreateLook />
				<ImportLook ghost />
				<button type="button" class="btn small ghost" onClick={openThemeStore}>
					<Icon name="store" size={14} />
					{t("settings.theme_store")}
				</button>
				<UndoLook />
			</div>
		</div>
	);
}

const pcFonts = signal<string[] | null>(null);
let fontsAsked = false;
function loadFonts() {
	if (fontsAsked) return;
	fontsAsked = true;
	systemFonts().then((list) => (pcFonts.value = list));
}

// A preset is a font stack every screen has. A font of the PC, or an uploaded file, is copied so the screens can load it.
function FontField({ look, set }: { look: Look; set: (patch: Partial<Look>) => void }) {
	loadFonts();
	const picker = useRef<HTMLInputElement>(null);
	const [error, setError] = useState("");
	const [busy, setBusy] = useState(false);
	const take = async (ask: Promise<{ name: string; family: string } | { error: string }>, name: string) => {
		setBusy(true);
		const got = await ask;
		setBusy(false);
		if ("error" in got) return setError(t(got.error, { name }));
		setError("");
		set({ font: got.family, fontFile: got.name, fontName: got.family });
	};
	const value = look.fontFile ? (look.fontName ?? look.font ?? "") : (look.font ?? "sans");
	const own = !Object.hasOwn(FONTS, value) && !pcFonts.value?.includes(value);
	const options = [
		...Object.keys(FONTS).map((f) => ({ value: f, label: t(`settings.theme_font_${f}`), group: t("settings.theme_font_styles") })),
		...(own && value ? [{ value, label: value, group: t("settings.theme_font_styles") }] : []),
		...(pcFonts.value ?? []).map((f) => ({ value: f, label: f, group: t("settings.theme_font_on_pc") })),
	];
	return (
		<div class="look-font">
			<Select
				label={t("settings.theme_font")}
				value={value}
				search
				custom
				loading={!pcFonts.value || busy}
				options={options}
				onChange={(v) => {
					if (v === value) return;
					if (Object.hasOwn(FONTS, v)) {
						setError("");
						set({ font: v, fontFile: undefined, fontName: undefined });
					} else take(useFont(v), v);
				}}
			/>
			<button type="button" class="btn small look-font-upload" disabled={busy} onClick={() => picker.current?.click()}>
				<Icon name="upload" size={14} />
				{t("settings.theme_font_upload")}
			</button>
			<input
				ref={picker}
				type="file"
				accept=".woff2,.woff,.ttf,.otf"
				hidden
				onChange={(e) => {
					const file = e.currentTarget.files?.[0];
					e.currentTarget.value = "";
					if (file) take(uploadFont(file), file.name);
				}}
			/>
			{error ? (
				<p class="hint warn" role="alert">
					{error}
				</p>
			) : (
				<p class="hint">{t("settings.theme_font_file_hint")}</p>
			)}
		</div>
	);
}

function Slider({ label, text, ...rest }: { label: string; text: string; value: number; min: number; max: number; step: number; onChange: (v: number) => void }) {
	return (
		<div class="look-slider">
			<span class="look-label">
				<span>{label}</span>
				<span class="range-value">{text}</span>
			</span>
			<Track label={label} {...rest} />
		</div>
	);
}

function LookChoice<T extends string>({ label, value, options, name, set }: { label: string; value: T | ""; options: (T | "")[]; name: (v: T | "") => string; set: (v: T | "") => void }) {
	return (
		<div class="look-field">
			<span class="look-label">{label}</span>
			<div class="segmented small" role="group" aria-label={label}>
				{options.map((v) => (
					<button type="button" key={v} class={value === v ? "on" : ""} aria-pressed={value === v} onClick={() => set(v)}>
						{name(v)}
					</button>
				))}
			</div>
		</div>
	);
}

export function ThemeEditor() {
	const look = draft.value?.id === editingLook.value ? draft.value : savedLooks().find((l) => l.id === editingLook.value);
	return (
		<>
			{look && <LookDialog key={look.id} look={look} />}
			<FontAsk />
			<LookAsk />
		</>
	);
}

const CORNERS = { square: 0, soft: 14, round: 28 };

/** Every colour of a theme for one mode. `accent` adds its two accents, which the setup picks apart. The text has no transparent: nothing could be read. */
function LookColors({ look, mode, change, accent }: { look?: Look; mode: "dark" | "light"; change: (edit: (look: Look) => Look) => void; accent?: boolean }) {
	const p = look?.[mode] ?? BASE[mode];
	const paint = (patch: Partial<Palette>, rest: Partial<Look> = {}) => change((l) => ({ ...l, ...rest, [mode]: { ...(l[mode] ?? BASE[mode]), ...patch } }));
	const none = t("editor.color_transparent");
	return (
		<div class="look-colors">
			<div class="look-color-set" role="group" aria-label={t("settings.theme_colors_screens")}>
				<span class="look-label">{t("settings.theme_colors_screens")}</span>
				{accent && look && <ColorPop card active value={look.accent} label={t("settings.theme_color_accent")} onChange={(c) => c && change((l) => ({ ...l, accent: c }))} />}
				<ColorPop
					key={`${mode}-ground`}
					card
					active
					value={p.ground}
					label={t("settings.theme_color_ground")}
					none={{ label: none, on: !!look?.clear, pick: () => change((l) => ({ ...l, clear: true })) }}
					onChange={(c) => c && paint({ ground: c }, { clear: undefined })}
				/>
				<ColorPop
					key={`${mode}-tile`}
					card
					active
					value={p.tile}
					label={t("settings.theme_color_tile")}
					none={{ label: none, on: look?.opacity === 0, pick: () => change((l) => ({ ...l, opacity: 0 })) }}
					onChange={(c) => c && paint({ tile: c }, look?.opacity === 0 ? { opacity: undefined } : {})}
				/>
				<ColorPop key={`${mode}-text`} card active value={p.text} label={t("settings.theme_color_text")} onChange={(c) => c && paint({ text: c })} />
			</div>
			<div class="look-color-set" role="group" aria-label={t("settings.theme_colors_editor")}>
				<span class="look-label">{t("settings.theme_colors_editor")}</span>
				{accent && (
					<ColorPop
						card
						active
						value={look?.editor ?? editorColor(accentOf(deck.value?.theme)) ?? DEFAULT_ACCENT}
						label={t("settings.theme_color_editor")}
						none={{ label: t("settings.theme_color_editor_clear"), icon: "monitor", on: !look?.editor, pick: () => look?.editor && change(({ editor: _, ...l }) => l) }}
						onChange={(c) => c && change((l) => ({ ...l, editor: c }))}
					/>
				)}
				<ColorPop
					key={`${mode}-desk`}
					card
					active
					value={deskOf(p)}
					label={t("settings.theme_color_desk")}
					none={{ label: t("settings.theme_color_desk_clear"), icon: "tv", on: !p.desk, pick: () => p.desk && paint({ desk: undefined }) }}
					onChange={(c) => c && paint({ desk: c })}
				/>
			</div>
		</div>
	);
}

/** How much of the tiles shows over what is behind them. */
function GlassSliders({ look, set }: { look?: Look; set: (patch: Partial<Look>) => void }) {
	const opacity = look?.opacity ?? 1;
	return (
		<>
			<Slider
				label={t("settings.theme_opacity")}
				text={`${Math.round(opacity * 100)} %`}
				value={opacity}
				min={0}
				max={1}
				step={0.05}
				onChange={(v) => set({ opacity: Math.round(v * 20) / 20 })}
			/>
			<Slider
				label={t("settings.theme_blur")}
				text={look?.blur ? `${look.blur} px` : t("settings.theme_blur_off")}
				value={look?.blur ?? 0}
				min={0}
				max={24}
				step={1}
				onChange={(v) => set({ blur: Math.round(v) })}
			/>
		</>
	);
}

/** The theme editor in small: what changes the look the most, on the theme in use. */
export function QuickLook() {
	const look = currentLook();
	const radius = look?.radius ?? CORNERS.soft;
	const set = (patch: Partial<Look>) => tuneLook((l) => ({ ...l, ...patch }));
	return (
		<>
			<LookColors look={look} mode={day.value ? "light" : "dark"} change={tuneLook} />
			<ReadableSwitch look={look} set={set} />
			<div class="look-choices">
				<LookChoice
					label={t("settings.theme_corners")}
					value={(Object.keys(CORNERS) as (keyof typeof CORNERS)[]).find((key) => CORNERS[key] === radius) ?? ""}
					options={["square", "soft", "round"]}
					name={(v) => t(`setup.corners_${v}`)}
					set={(v) => v && set({ radius: CORNERS[v] })}
				/>
				<LookChoice label={t("settings.theme_keys")} value={look?.keys ?? ""} options={["", "badge"]} name={(v) => t(v ? "settings.theme_keys_badge" : "settings.theme_keys_plain")} set={(v) => set({ keys: v || undefined })} />
			</div>
			<div class="look-sliders">
				<GlassSliders look={look} set={set} />
			</div>
			<p class="hint">{t("settings.theme_blur_hint")}</p>
		</>
	);
}

function ReadableSwitch({ look, set }: { look?: Look; set: (patch: Partial<Look>) => void }) {
	const id = useId();
	return (
		<div class="look-readable">
			<span>
				<span class="look-label" id={id}>
					{t("settings.theme_exact")}
				</span>
				<span class="hint">{t("settings.theme_exact_hint")}</span>
			</span>
			<Switch checked={!look?.exact} label={t("settings.theme_exact")} onChange={(on) => set({ exact: on ? undefined : true })} />
		</div>
	);
}

function LookDialog({ look }: { look: Look }) {
	const [mode, setMode] = useState<"dark" | "light">(() => (day.peek() ? "light" : "dark"));
	const set = (patch: Partial<Look>) => updateLook(look.id, (l) => ({ ...l, ...patch }));
	const p = look[mode] ?? BASE[mode];
	const hard = !!look.exact && Math.min(contrast(p.text, p.tile), contrast(p.text, p.ground)) < 4.5;
	const helped = !look.exact && JSON.stringify(legible(p)) !== JSON.stringify(p);
	const close = (e: Event) => (e.currentTarget as HTMLElement).closest("dialog")?.close();
	return (
		<Modal
			wide
			class="look-dialog"
			title={t("settings.theme_edit_title")}
			onClose={() => {
				editingLook.value = null;
				draft.value = null;
			}}
			footer={
				<>
					<button type="button" class="btn" onClick={() => exportLook(look)}>
						<Icon name="download" size={16} />
						{t("settings.theme_export")}
					</button>
					<span class="look-foot-gap" />
					<button type="button" class="btn primary" onClick={close}>
						{t("settings.theme_done")}
					</button>
				</>
			}>
			<div class="look-edit">
				<div class="look-stage">
					<div class="segmented small look-mode" role="group" aria-label={t("settings.theme_mode")}>
						{(["dark", "light"] as const).map((m) => (
							<button type="button" key={m} class={mode === m ? "on" : ""} aria-pressed={mode === m} onClick={() => setMode(m)}>
								<Icon name={m === "dark" ? "moon" : "sun"} size={14} />
								<span>{t(m === "dark" ? "settings.theme_dark_colors" : "settings.theme_light_colors")}</span>
							</button>
						))}
					</div>
					<LookThumb look={look} mode={mode} big />
					{hard ? (
						<p class="hint warn" role="status">
							{t("settings.theme_hard_to_read")}
						</p>
					) : (
						<p class="hint">{t(helped ? "settings.theme_exact_helped" : "settings.theme_live_hint")}</p>
					)}
				</div>
				<div class="look-controls">
					<label class="look-field">
						<span class="look-label">{t("settings.theme_name")}</span>
						<input type="text" maxLength={40} value={look.name} onChange={(e) => e.currentTarget.value.trim() && set({ name: e.currentTarget.value })} />
					</label>
					<div class="look-group" role="group" aria-label={t("settings.theme_group_colors")}>
						<h4 aria-hidden="true">{t("settings.theme_group_colors")}</h4>
						<LookColors look={look} mode={mode} change={(edit) => updateLook(look.id, edit)} accent />
						<ReadableSwitch look={look} set={set} />
					</div>
					<div class="look-group" role="group" aria-label={t("settings.theme_group_text")}>
						<h4 aria-hidden="true">{t("settings.theme_group_text")}</h4>
						<FontField look={look} set={set} />
					</div>
					<div class="look-group" role="group" aria-label={t("settings.theme_group_shape")}>
						<h4 aria-hidden="true">{t("settings.theme_group_shape")}</h4>
						<div class="look-sliders">
							<Slider
								label={t("settings.theme_corners")}
								text={`${look.radius ?? 14} px`}
								value={look.radius ?? 14}
								min={0}
								max={28}
								step={1}
								onChange={(v) => set({ radius: Math.round(v) })}
							/>
							<GlassSliders look={look} set={set} />
						</div>
						<p class="hint">{t("settings.theme_blur_hint")}</p>
						<div class="look-choices">
							<LookChoice label={t("settings.theme_keys")} value={look.keys ?? ""} options={["", "badge"]} name={(v) => t(v ? "settings.theme_keys_badge" : "settings.theme_keys_plain")} set={(v) => set({ keys: v || undefined })} />
						</div>
					</div>
					<div class="look-group" role="group" aria-label={t("access.rail")}>
						<h4 aria-hidden="true">{t("access.rail")}</h4>
						<NavField
							value={look}
							look={look}
							auto
							onChange={(patch) =>
								updateLook(look.id, (l) => {
									putNav(l, patch);
									return l;
								})
							}
						/>
					</div>
					<details class="advanced look-group look-css-fold" open={!!look.css}>
						<summary>
							{t("settings.theme_css")}
							<Icon name="chevron-down" size={14} />
						</summary>
						<p class="hint">{t("settings.theme_css_hint")}</p>
						<CssField id={`look-css-${look.id}`} label={t("settings.theme_css")} value={look.css ?? ""} set={(v) => updateLook(look.id, (l) => ({ ...l, css: v }))} />
					</details>
				</div>
			</div>
		</Modal>
	);
}

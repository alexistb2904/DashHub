import { signal } from "@preact/signals";
import { useId, useLayoutEffect, useRef, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { deck, light, say } from "../core/store";
import { asLook, contrast, fontFace, fontOf, FONTS, LOOK_BYTES, readLook, slug, type Look, type Palette, type Theme } from "../core/theme";
import { setEditorAccent } from "../core/server";
import { dialog, fetchShare, fontFor, mutate, packLook, systemFonts, uploadFont, useFont } from "./model";
import { CssField } from "./Code";
import { ColorPop, Modal, Select, Track } from "./ui";

const DEFAULT_ACCENT = "#6b1a22";
const BASE: Record<"dark" | "light", Palette> = {
	dark: { ground: "#0a0607", tile: "#1a1314", text: "#d8d0cd" },
	light: { ground: "#dcd5d1", tile: "#ebe6e3", text: "#26211f" },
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
export const savedLooks = () => (deck.value?.themes ?? []).map(asLook).filter((l): l is Look => !!l && !builtinIds().has(l.id));
const currentLook = () => asLook(deck.value?.theme.look);
const isSaved = (look?: Look) => !!look && (deck.value?.themes ?? []).some((l) => l?.id === look.id) && !builtinIds().has(look.id);
const BUILTIN_NAMES: Record<string, string> = { ink: "Ink", moss: "Moss", paper: "Paper", terminal: "Terminal", glass: "Glass" };
export const lookName = (look?: Look) =>
	!look ? t("settings.theme_default") : BUILTIN_NAMES[look.id] === look.name && builtinIds().has(look.id) ? t(`settings.theme_name_${look.id}`) : look.name;

const snapshot = (theme: Theme) => ({ ...(theme.look ? { look: theme.look } : {}), accent: theme.accent, ...(theme.css ? { css: theme.css } : {}) });

// The screens' CSS is the owner's own when it differs from what the current theme brought.
const ownCss = (theme: Theme) => !!theme.css?.trim() && theme.css !== (theme.look?.css ?? "");

function wear(x: { theme: Theme }, look: Look | undefined, css: "theirs" | "mine") {
	const keep = ownCss(x.theme) && css === "mine";
	x.theme.previous = snapshot(x.theme);
	if (look) {
		x.theme.look = look;
		x.theme.accent = look.accent;
		if (look.editor) setEditorAccent("system");
	} else {
		delete x.theme.look;
		x.theme.accent = DEFAULT_ACCENT;
	}
	if (keep) return;
	if (look?.css) x.theme.css = look.css;
	else if (!ownCss({ ...x.theme, look: x.theme.previous.look })) delete x.theme.css;
}

// A theme with CSS asks before it replaces CSS the owner wrote. Without an answer nothing changes.
export const cssAsk = signal<Look | null>(null);

export function applyLook(look?: Look, css?: "theirs" | "mine") {
	const theme = deck.value?.theme;
	if (!theme) return;
	if ((look?.id ?? "") === (theme.look?.id ?? "") && JSON.stringify(look) === JSON.stringify(theme.look)) return;
	if (look?.css && !css && ownCss(theme) && theme.css !== look.css) return void (cssAsk.value = look);
	mutate((x) => wear(x, look, css ?? "theirs"));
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

function copyOf(look?: Look, named?: string): Look {
	const from = look ?? { dashhub_theme: 1 as const, id: "dashhub", name: lookName(), accent: deck.value?.theme.accent ?? DEFAULT_ACCENT, ...BASE };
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
		x.themes![at] = next;
		if (x.theme.look?.id === id) {
			if (!ownCss(x.theme)) {
				if (next.css) x.theme.css = next.css;
				else delete x.theme.css;
			}
			if (next.editor && next.editor !== x.theme.look.editor) setEditorAccent("system");
			x.theme.look = next;
			x.theme.accent = next.accent;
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

function CssAsk() {
	const look = cssAsk.value;
	if (!look) return null;
	const pick = (e: Event, css: "theirs" | "mine") => {
		applyLook(look, css);
		(e.currentTarget as HTMLElement).closest("dialog")?.close();
	};
	return (
		<Modal
			class="look-font-ask"
			title={t("settings.theme_css_ask_title")}
			onClose={() => (cssAsk.value = null)}
			footer={
				<>
					<button type="button" class="btn" onClick={(e) => pick(e, "mine")}>
						{t("settings.theme_css_keep")}
					</button>
					<button type="button" class="btn primary" onClick={(e) => pick(e, "theirs")}>
						{t("settings.theme_css_replace")}
					</button>
				</>
			}>
			<p class="look-font-ask-text">{t("settings.theme_css_ask_text", { name: look.name })}</p>
		</Modal>
	);
}

// Shared themes come through the DashHub server, which keeps the list a few minutes: the store opens without waiting on the market.
const community = signal<Look[] | "failed" | null>(null);
let communityAsked = 0;
function loadCommunity() {
	if (Date.now() - communityAsked < 60_000) return;
	communityAsked = Date.now();
	fetch("/api/admin/shares?kind=theme")
		.then((r) => (r.ok ? r.json() : Promise.reject()))
		.then(({ items, offline }: { items: { slug: string; title: string; author?: string; preview?: object }[]; offline?: boolean }) => {
			if (offline) throw new Error();
			community.value = items
				.map((i) => readLook({ ...i.preview, dashhub_theme: 1, id: i.slug, name: i.title, author: i.author }))
				.filter((l): l is Look => typeof l !== "string");
		})
		.catch(() => {
			community.value = "failed";
		});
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

function CommunityCard({ look }: { look: Look }) {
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
		</li>
	);
}

function CommunityLooks() {
	loadCommunity();
	const list = community.value;
	return (
		<section class="mk-section" aria-busy={!list}>
			<div class="mk-section-head look-head">
				<h4>{t("settings.theme_community")}</h4>
				{Array.isArray(list) && !!list.length && <span class="count">{list.length}</span>}
				<a class="btn small ghost look-head-tools" href="https://dashhub.alexistb.com/themes" target="_blank" rel="noopener noreferrer">
					<Icon name="external" size={14} />
					{t("settings.theme_share")}
				</a>
			</div>
			{list === "failed" ? (
				<p class="hint">{t("settings.theme_community_offline")}</p>
			) : list && !list.length ? (
				<p class="hint">{t("settings.theme_community_empty")}</p>
			) : (
				list && (
					<ul class="look-cards">
						{list.map((look) => (
							<CommunityCard key={look.id} look={look} />
						))}
					</ul>
				)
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


export function LookThumb({ look, mode, big }: { look?: Look; mode?: "dark" | "light"; big?: boolean }) {
	const at = mode ?? (light.value ? "light" : "dark");
	const p = look?.[at] ?? BASE[at];
	const r = look?.radius ?? 14;
	const face = fontFace(look);
	return (
		<span
			class={`look-thumb${big ? " big" : ""}`}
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
			<i class="look-rail">
				<b />
				<b />
				<b />
			</i>
			<i class="look-tiles">
				<b class="on">Aa</b>
				<b>12°</b>
				<b>{big && <Icon name="lightbulb" size={28} />}</b>
				<b>{big && <Icon name="music" size={28} />}</b>
			</i>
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
	const el = useRef<HTMLDivElement>(null);
	const [sure, setSure] = useState(false);
	const { look } = at;
	const saved = isSaved(look);
	useLayoutEffect(() => {
		setSure(false);
		const pop = el.current!;
		pop.showPopover();
		const r = pop.getBoundingClientRect();
		pop.style.left = `${Math.max(8, Math.min(at.x, innerWidth - r.width - 8))}px`;
		pop.style.top = `${Math.max(8, Math.min(at.y, innerHeight - r.height - 8))}px`;
		pop.querySelector("button")?.focus();
	}, [at]);
	const item = (icon: string, label: string, run: () => void) => (
		<button
			type="button"
			role="menuitem"
			class="select-opt"
			onClick={() => {
				el.current?.hidePopover();
				run();
			}}>
			<Icon name={icon} size={16} />
			<span class="select-text">{label}</span>
		</button>
	);
	return (
		<div
			ref={el}
			popover="auto"
			role="menu"
			class="select-pop tile-menu look-menu"
			aria-label={lookName(look)}
			onToggle={(e) => e.newState === "closed" && onClose()}
			onContextMenu={(e) => e.preventDefault()}
			onKeyDown={(e) => {
				const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
				if (!step) return;
				e.preventDefault();
				const all = Array.from(el.current!.querySelectorAll<HTMLButtonElement>("button"));
				all[(all.indexOf(document.activeElement as HTMLButtonElement) + step + all.length) % all.length]?.focus();
			}}>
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
							el.current?.hidePopover();
							removeLook(look);
						}}>
						<Icon name="trash" size={16} />
						<span class="select-text">{t(sure ? "settings.theme_remove_sure" : "settings.theme_remove")}</span>
					</button>
				</>
			)}
		</div>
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
	const current = currentLook();
	const saved = savedLooks();
	const [menuEl, menu] = useLookMenu();
	return (
		<div class="look-store">
			<div class="look-store-bar">
				<p class="hint">{t("settings.theme_store_hint")}</p>
				<UndoLook />
			</div>
			<section class="mk-section" aria-busy={!builtinLooks.value}>
				<div class="mk-section-head">
					<h4>{t("settings.theme_builtin")}</h4>
				</div>
				<ul class="look-cards">
					{[undefined, ...(builtinLooks.value ?? [])].map((look) => (
						<LookCard key={look?.id ?? ""} look={look} current={current} menu={menu} />
					))}
				</ul>
			</section>
			<section class="mk-section">
				<div class="mk-section-head look-head">
					<h4>{t("settings.theme_yours")}</h4>
					{!!saved.length && <span class="count">{saved.length}</span>}
					<span class="look-head-tools">
						<ImportLook />
						<CreateLook primary />
					</span>
				</div>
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
			<CommunityLooks />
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

export function ThemeEditor() {
	const look = draft.value?.id === editingLook.value ? draft.value : savedLooks().find((l) => l.id === editingLook.value);
	return (
		<>
			{look && <LookDialog key={look.id} look={look} />}
			<FontAsk />
			<CssAsk />
		</>
	);
}

function LookDialog({ look }: { look: Look }) {
	const [mode, setMode] = useState<"dark" | "light">(() => (light.peek() ? "light" : "dark"));
	const set = (patch: Partial<Look>) => updateLook(look.id, (l) => ({ ...l, ...patch }));
	const p = look[mode] ?? BASE[mode];
	const paint = (key: keyof Palette, c: string) => updateLook(look.id, (l) => ({ ...l, [mode]: { ...(l[mode] ?? BASE[mode]), [key]: c } }));
	const hard = Math.min(contrast(p.text, p.tile), contrast(p.text, p.ground)) < 4.5;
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
						<p class="hint">{t("settings.theme_live_hint")}</p>
					)}
				</div>
				<div class="look-controls">
					<label class="look-field">
						<span class="look-label">{t("settings.theme_name")}</span>
						<input type="text" maxLength={40} value={look.name} onChange={(e) => e.currentTarget.value.trim() && set({ name: e.currentTarget.value })} />
					</label>
					<div class="look-group" role="group" aria-label={t("settings.theme_group_colors")}>
						<h4 aria-hidden="true">{t("settings.theme_group_colors")}</h4>
						<div class="look-swatches">
							<span class="look-swatch">
								<ColorPop value={look.accent} active label={t("settings.theme_color_accent")} onChange={(c) => c && set({ accent: c })} />
								<span>{t("settings.theme_color_accent")}</span>
							</span>
							<span class="look-swatch">
								<ColorPop value={look.editor ?? ""} active={!!look.editor} label={t("settings.theme_color_editor")} onChange={(c) => c && set({ editor: c })} />
								<span>{t("settings.theme_color_editor")}</span>
								{look.editor && (
									<button type="button" class="btn ghost small look-swatch-clear" onClick={() => updateLook(look.id, ({ editor: _, ...l }) => l)}>
										{t("settings.theme_color_editor_clear")}
									</button>
								)}
							</span>
							{(["ground", "tile", "text"] as const).map((key) => (
								<span class="look-swatch" key={`${mode}-${key}`}>
									<ColorPop value={p[key]} active label={t(`settings.theme_color_${key}`)} onChange={(c) => c && paint(key, c)} />
									<span>{t(`settings.theme_color_${key}`)}</span>
								</span>
							))}
						</div>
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
							<Slider
								label={t("settings.theme_opacity")}
								text={`${Math.round((look.opacity ?? 1) * 100)} %`}
								value={look.opacity ?? 1}
								min={0.3}
								max={1}
								step={0.05}
								onChange={(v) => set({ opacity: Math.round(v * 20) / 20 })}
							/>
							<Slider
								label={t("settings.theme_blur")}
								text={look.blur ? `${look.blur} px` : t("settings.theme_blur_off")}
								value={look.blur ?? 0}
								min={0}
								max={24}
								step={1}
								onChange={(v) => set({ blur: Math.round(v) })}
							/>
						</div>
						<p class="hint">{t("settings.theme_blur_hint")}</p>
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

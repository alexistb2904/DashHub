import { useId, useLayoutEffect, useRef, useState } from "preact/hooks";
import { accentOf, day, DEFAULT_ACCENT } from "../../core/appearance";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { deck, type Side } from "../../core/store";
import { asLook, fontFace, legible, fontOf, readLook, type Bar, type Look } from "../../core/theme";
import { dotsSide, navOf } from "../../core/profiles";
import { packLook } from "../model";
import { AiCard, AiGuide } from "../assistant/AiGuide";
import { rank } from "../search";
import { MoreShares, ShareMeta, ShelfSearch, SortBy, useShares, words, type SharedItem, type Sort } from "../library/Shelf";
import { PointMenu } from "../ui";
import {
	applyLook,
	BASE,
	builtinLooks,
	copyLook,
	copyOf,
	createLook,
	currentLook,
	editLook,
	exportLook,
	installing,
	installShared,
	isSaved,
	loadLooks,
	lookName,
	openThemeStore,
	readLookFile,
	removeLook,
	savedLooks,
	take,
	undoLook,
} from "./themeState";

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

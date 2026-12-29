import { signal } from "@preact/signals";
import { useEffect, useMemo, useRef, useState } from "preact/hooks";
import { locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { appName, type Profile } from "../../core/profiles";
import { api, deck, loadPlugins, pageIndex, plugins, say, type Page } from "../../core/store";
import { LAST_EXTENSION } from "../extensions/Extensions";
import { addBlocks, currentPage, dialog, isDesktop, mutate, selected as selectedTile, tilesOf, undo } from "../model";
import { attachAutomations } from "../automations/packAutomations";
import { blocking, TEMPLATES, usesOf } from "../automations/templates";
import { Modal, Switch } from "../ui";
import { PagePreview, PageStage, unset } from "./PagePreview";

export type Need = { id: string; name: string; installed: boolean; enabled: boolean; setup: boolean };
export type Template = { id: string; name: string; description: string; icon: string; tags: string[]; needs: Need[]; page: Page };
export type Pack = {
	id: string;
	name: string;
	description: string;
	icon: string;
	pages: string[];
	more: string[];
	match: number;
	found?: string[];
	program?: boolean;
	minimal?: boolean;
	autos?: string[];
	opens?: { text: string; names: string[] };
};
export type CatalogueData = { profiles: Pack[]; templates: Template[] };
export type Pick = { templates: string[]; pack?: string };

export function useCatalogue() {
	const [data, setData] = useState<CatalogueData | null>(null);
	const [error, setError] = useState("");
	const [attempt, setAttempt] = useState(0);
	useEffect(() => {
		const request = new AbortController();
		api<CatalogueData>("GET", "/api/admin/catalogue", undefined, request.signal).then(setData, (e) => {
			if (!request.signal.aborted) setError((e as Error).message);
		});
		return () => request.abort();
	}, [attempt]);
	return {
		data,
		error,
		retry: () => {
			setError("");
			setAttempt(attempt + 1);
		},
	};
}

export function forYou(data: CatalogueData) {
	const everyday = data.profiles.find((p) => p.id === "everyday") ?? data.profiles[0];
	const found = data.profiles.filter((p) => p !== everyday && p.match > 0).sort((a, b) => b.match - a.match);
	return [...[everyday, ...found.filter((p) => !p.program)].filter(Boolean).slice(0, 3), ...found.filter((p) => p.program).slice(0, 2)];
}

function Tick({ name, on, icon = "check", tabIndex, onToggle }: { name: string; on: boolean; icon?: string; tabIndex?: number; onToggle: () => void }) {
	return (
		<button type="button" role="checkbox" class="cat-tick" aria-checked={on} aria-label={t("editor.catalogue_select", { name })} tabIndex={tabIndex} onClick={onToggle}>
			<Icon name={on ? "check" : icon} size={16} />
		</button>
	);
}

function needsLine(items: Template[]) {
	const needs = [...new Map(items.flatMap((x) => x.needs).map((n) => [n.id, n])).values()];
	const names = (test: (n: Need) => boolean) =>
		needs
			.filter(test)
			.map((n) => n.name)
			.join(", ");
	const off = names((n) => n.installed && !n.enabled && !n.setup),
		setup = names((n) => n.installed && n.setup),
		missing = names((n) => !n.installed);
	const labels = new Map(plugins.value.flatMap((p) => p.widgets.map((w) => [w.type, w.label])));
	const choose = [...new Set(items.flatMap((x) => tilesOf(x.page).filter(unset)).map((w) => labels.get(w.type)))].filter(Boolean).join(", ");
	return [
		off && t("editor.catalogue_turns_on", { names: off }),
		setup && t("editor.catalogue_needs_setup", { names: setup }),
		missing && t("editor.catalogue_not_installed", { names: missing }),
		choose && t("editor.catalogue_to_choose", { names: choose }),
	]
		.filter(Boolean)
		.join(" · ");
}

type Mode = "profiles" | "pages";
type Row = { id: string; icon: string; name: string; text: string; page?: Page; words: string };
type Group = { name: string; rows: Row[] };

/** What was ticked outlives the window, so closing it by mistake loses nothing. */
const kept = signal<{ pages: string[]; packs: Record<string, string[]> }>({ pages: [], packs: {} });

const focusOn = (find: () => HTMLElement | null | undefined) => requestAnimationFrame(() => find()?.focus());
const firstNames = (items: Template[]) => {
	const names = items.map((x) => x.name);
	return names.length > 3 ? t("editor.catalogue_and_more", { names: names.slice(0, 2).join(", "), n: names.length - 2 }) : names.join(", ");
};

export function Catalogue({
	data,
	start,
	asProfile,
	pagesOnly,
	busy,
	error,
	onUse,
}: {
	data: CatalogueData;
	start: Mode;
	/** Pages picked one by one make a profile too. */
	asProfile?: boolean;
	/** A monitor takes pages, never a profile. */
	pagesOnly?: boolean;
	busy: boolean;
	error: string;
	onUse: (templates: Template[], pack?: string, automate?: boolean) => void;
}) {
	const [automate, setAutomate] = useState(true);
	const [mode, setMode] = useState<Mode>(start);
	const [query, setQuery] = useState("");
	const [at, setAt] = useState<Record<Mode, string>>({ profiles: "", pages: "" });
	const [look, setLook] = useState("");
	const { pages: picked, packs: own } = kept.value;
	const setPicked = (pages: string[]) => (kept.value = { ...kept.peek(), pages });
	// On a narrow window the list and what it opens take turns.
	const [open, setOpen] = useState(false);
	const root = useRef<HTMLDivElement>(null);
	const byId = useMemo(() => new Map(data.templates.map((x) => [x.id, x])), [data]);
	const templates = (ids: string[]) => ids.map((id) => byId.get(id)).filter((x): x is Template => !!x);

	const index = useMemo(() => {
		const mine = forYou(data);
		const rest = data.profiles.filter((p) => !mine.includes(p));
		const low = (...texts: string[]) => texts.join(" ").toLocaleLowerCase(locale());
		const packs = (name: string, list: Pack[]): Group => ({
			name,
			rows: list.map((p) => ({
				id: p.id,
				icon: p.icon,
				name: p.name,
				text: p.description,
				page: byId.get(p.pages[0])?.page,
				words: low(p.name, p.description, ...(p.opens?.names ?? []), ...templates([...p.pages, ...p.more]).flatMap((x) => [x.name, ...x.needs.map((n) => n.name)])),
			})),
		});
		const tags = new Map(data.profiles.map((p) => [p.id, p.name]));
		const left = new Set(data.templates);
		const pages = (name: string, list: Template[]): Group => ({
			name,
			rows: list
				.filter((x) => left.delete(x))
				.map((x) => ({
					id: x.id,
					icon: x.icon,
					name: x.name,
					text: x.description,
					page: x.page,
					words: low(x.name, x.description, ...x.tags.map((id) => tags.get(id) ?? ""), ...x.needs.map((n) => n.name)),
				})),
		});
		return {
			profiles: [
				packs(t("editor.catalogue_for_you"), mine),
				packs(
					t("editor.catalogue_activities"),
					rest.filter((p) => !p.program)
				),
				packs(
					t("editor.catalogue_programs"),
					rest.filter((p) => p.program)
				),
			],
			pages: [...[...mine, ...rest].map((p) => pages(p.name, templates([...p.pages, ...p.more]))), pages(t("editor.catalogue_other"), [...left])],
		};
	}, [data, locale()]);
	const groups = useMemo(() => {
		const words = query.trim().toLocaleLowerCase(locale()).split(/\s+/);
		const hit = (list: Group[]) => list.map((g) => ({ ...g, rows: g.rows.filter((r) => words.every((w) => r.words.includes(w))) })).filter((g) => g.rows.length);
		return { profiles: hit(index.profiles), pages: hit(index.pages) };
	}, [index, query]);
	const count = (m: Mode) => groups[m].reduce((n, g) => n + g.rows.length, 0);
	const rows = groups[mode].flatMap((g) => g.rows);
	// Typing narrows the list and leaves what is open alone.
	const every = index[mode].flatMap((g) => g.rows);
	const current = every.find((r) => r.id === at[mode]) ?? every[0];
	const stop = rows.includes(current) ? current : rows[0];
	const other: Mode = mode === "pages" ? "profiles" : "pages";
	const tabName = (m: Mode) => t(m === "profiles" ? "profiles.profiles" : "hub.pages");

	const pack = mode === "profiles" ? data.profiles.find((p) => p.id === current?.id) : undefined;
	const chosen = pack ? (own[pack.id] ?? pack.pages) : picked;
	const strip = pack ? templates([...new Set([...pack.pages, ...pack.more])]) : [];
	const item = pack ? (strip.find((x) => x.id === look) ?? strip[0]) : byId.get(current?.id ?? "");
	const use = pack || picked.length ? templates(chosen) : item ? [item] : [];
	const toProfile = pack || asProfile;
	// Creating the profile turns on the extensions its pages use, so what only waits for that counts too.
	const turnsOn = new Set(
		use
			.flatMap((x) => x.needs)
			.filter((n) => n.installed && !n.enabled)
			.map((n) => n.id)
	);
	const autos = TEMPLATES.filter((x) => pack?.autos?.includes(x.id) && blocking(usesOf(x)).every((p) => turnsOn.has(p.id) && !p.missing?.length));

	const show = (id: string) => {
		setAt({ ...at, [mode]: id });
		setLook("");
	};
	const focusRow = () => focusOn(() => root.current?.querySelector<HTMLElement>('.cat-row[tabindex="0"]'));
	// "Try again" is gone once the list is there, and the keyboard with it.
	useEffect(() => {
		if (document.activeElement === document.body) focusRow();
	}, []);
	const move = (e: KeyboardEvent) => {
		const i = rows.findIndex((r) => r === current);
		const next = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: rows.length - 1 }[e.key];
		if (next === undefined) return;
		e.preventDefault();
		if (!rows[next]) return;
		show(rows[next].id);
		focusRow();
	};
	const turn = (id: string, ids: string[]) => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]);
	const turnIn = (id: string) => pack && (kept.value = { ...kept.peek(), packs: { ...own, [pack.id]: turn(id, chosen) } });
	const list = (items: Template[]) => (
		<ul>
			{items.map((x) => (
				<li key={x.id}>
					<button type="button" class="cat-thumb" aria-current={x === item} onClick={() => setLook(x.id)}>
						<PagePreview page={x.page} />
						<span>{x.name}</span>
					</button>
					<Tick name={x.name} icon="plus" on={chosen.includes(x.id)} onToggle={() => turnIn(x.id)} />
				</li>
			))}
		</ul>
	);
	const more = pack ? strip.filter((x) => !pack.pages.includes(x.id)) : [];
	return (
		<div class={`cat${open ? " open" : ""}${mode === "pages" && picked.length ? " picking" : ""}`} ref={root}>
			<div class="cat-side" inert={busy}>
				{!pagesOnly && (
					<div class="segmented cat-modes" role="group" aria-label={t("editor.catalogue")}>
						{(["profiles", "pages"] as Mode[]).map((m) => (
							<button type="button" key={m} class={mode === m ? "on" : ""} aria-pressed={mode === m} onClick={() => setMode(m)}>
								{tabName(m)}
								<span>{count(m)}</span>
							</button>
						))}
					</div>
				)}
				<input
					type="search"
					class="cat-search"
					value={query}
					aria-label={t("editor.catalogue_find")}
					placeholder={t("editor.catalogue_find")}
					onInput={(e) => setQuery(e.currentTarget.value)}
				/>
				<div class="cat-list" key={mode} onKeyDown={move}>
					{groups[mode].map((g) => (
						<section key={g.name} aria-label={g.name}>
							<h4>{g.name}</h4>
							<ul>
								{g.rows.map((r) => (
									<li key={r.id}>
										<button
											type="button"
											class="cat-row"
											aria-current={r === current}
											tabIndex={r === stop ? 0 : -1}
											onClick={() => {
												show(r.id);
												setOpen(true);
												requestAnimationFrame(() => {
													const back = root.current?.querySelector<HTMLElement>(".cat-back");
													if (back?.offsetParent) back.focus();
												});
											}}>
											{r.page && <PagePreview page={r.page} />}
											<span class="cat-row-name">
												<Icon name={r.icon} size={16} />
												<span>{r.name}</span>
											</span>
											<span class="cat-row-text">{r.text}</span>
										</button>
										{mode === "pages" && (
											<Tick name={r.name} on={picked.includes(r.id)} tabIndex={r === stop ? 0 : -1} onToggle={() => setPicked(turn(r.id, picked))} />
										)}
									</li>
								))}
							</ul>
						</section>
					))}
					{!rows.length && (
						<div class="cat-none">
							<p role="status">{t("editor.nothing_matches_query", { query: query.trim() })}</p>
							{!pagesOnly && count(other) > 0 && (
								<button
									type="button"
									class="btn"
									onClick={() => {
										setMode(other);
										focusRow();
									}}>
									{t("editor.catalogue_look_in", { tab: tabName(other), n: count(other) })}
								</button>
							)}
						</div>
					)}
				</div>
			</div>
			{current && item && (
				<section class="cat-main" aria-label={current.name} inert={busy}>
					<header class="cat-head">
						<button
							type="button"
							class="btn ghost cat-back"
							onClick={() => {
								setOpen(false);
								focusRow();
							}}>
							<Icon name="chevron-left" size={16} />
							{t("editor.catalogue_back")}
						</button>
						<span class="cat-icon">
							<Icon name={current.icon} size={22} />
						</span>
						<div>
							<h3>{current.name}</h3>
							<p>{current.text}</p>
							{pack?.opens && (
								<p class="cat-opens">
									<Icon name="bolt" size={14} />
									{pack.opens.text.replace("{name}", new Intl.ListFormat(locale(), { type: "disjunction" }).format(pack.opens.names))}
								</p>
							)}
						</div>
						{!pack && (
							<button type="button" role="checkbox" class="btn cat-pick" aria-checked={picked.includes(item.id)} onClick={() => setPicked(turn(item.id, picked))}>
								<Icon name="check" size={16} />
								{t("editor.catalogue_pick")}
							</button>
						)}
					</header>
					<PageStage item={item} pages={pack ? templates(chosen).concat(chosen.includes(item.id) ? [] : item) : [item]} caption={!!pack} />
					{pack && (
						<div class="cat-strip">
							{list(strip.filter((x) => pack.pages.includes(x.id)))}
							{more.length > 0 && (
								<div>
									<h4>{t("editor.catalogue_more")}</h4>
									{list(more)}
								</div>
							)}
						</div>
					)}
					{autos.length > 0 && (
						<div class="cat-autos">
							<div class="field inline">
								<span class="label">{t("editor.catalogue_autos")}</span>
								<Switch checked={automate} label={t("editor.catalogue_autos")} onChange={setAutomate} />
							</div>
							<ul>
								{autos.map((x) => (
									<li key={x.id} title={t(`automate.tpl_${x.id}_desc`)}>
										<Icon name={x.icon} size={14} />
										<strong>{t(`automate.tpl_${x.id}`)}</strong>
										<span class="hint">{t(`automate.tpl_${x.id}_desc`)}</span>
									</li>
								))}
							</ul>
						</div>
					)}
				</section>
			)}
			{current && (
				<footer class="cat-foot">
					<div class="hint">
						<span role="status">{pack ? t(use.length === 1 ? "profiles.one_page" : "profiles.n_pages", { n: use.length }) : firstNames(use)}</span>
						<span>{needsLine(use)}</span>
						{error && <strong role="alert">{error}</strong>}
					</div>
					{!pack && picked.length > 0 && (
						<button
							type="button"
							class="btn ghost"
							disabled={busy}
							onClick={() => {
								setPicked([]);
								focusRow();
							}}>
							{t("editor.catalogue_clear")}
						</button>
					)}
					<button
						type="button"
						class="btn primary"
						aria-busy={busy}
						disabled={!use.length || (!rows.length && !(picked.length && !pack))}
						onClick={() => busy || onUse(use, pack?.id, automate)}>
						{!busy && <Icon name="plus" size={16} />}
						{busy
							? t("sounds.adding")
							: toProfile
								? t(pack ? "editor.catalogue_create_profile" : "profiles.create_a_profile")
								: t(use.length === 1 ? "editor.catalogue_add_one" : "editor.catalogue_add_n", { n: use.length })}
					</button>
				</footer>
			)}
		</div>
	);
}

/** The shape of the catalogue while the PC looks for its programs, which takes a second the first time. */
export function CatalogueGhost() {
	return (
		<div class="cat ghost" role="status" aria-label={t("editor.loading")}>
			<div class="cat-side">
				{Array.from({ length: 9 }, (_, i) => (
					<i key={i} />
				))}
			</div>
			<div class="cat-main">
				<i />
				<i class="wide" />
			</div>
		</div>
	);
}

export function CatalogueState({ error, retry }: { error: string; retry: () => void }) {
	return error ? (
		<div class="cat-state">
			<h3>{t("editor.catalogue_failed")}</h3>
			<p class="hint" role="alert">
				{error}
			</p>
			<button type="button" class="btn" onClick={retry}>
				{t("editor.market_retry")}
			</button>
		</div>
	) : (
		<p class="cat-state hint" role="status">
			{t("editor.loading")}
		</p>
	);
}

type Built = { pages: Page[]; profile: Profile | null; enabled: string[]; autos?: Record<string, string[]> };

export async function addFromCatalogue(templates: string[], profile?: { pack?: string; name?: string; icon?: string }, automate = true) {
	const out = await api<Built>("POST", "/api/admin/catalogue/apply", { templates, profile, mode: "build" });
	if (out.enabled.length) await loadPlugins();
	mutate((d) => {
		if (!out.profile && isDesktop(d.pages[pageIndex.value])) return addBlocks(d, out.pages);
		if (!out.profile) return void d.pages.push(...out.pages);
		const mine = out.profile;
		// A page the deck already has, untouched since, serves both profiles.
		const text = (page: Page) => JSON.stringify(page, (key, value) => (key === "id" ? undefined : value));
		const had = new Map(d.pages.map((p) => [text(p), p.id]));
		mine.pages = out.pages.map((p) => had.get(text(p)) ?? p.id);
		d.pages.push(...out.pages.filter((p) => mine.pages.includes(p.id)));
		// The first profile that fits wins, so the one just added goes before the older ones that open for the same thing.
		const profiles = [...(d.profiles ?? [])];
		const apps = new Set(mine.apps.map(appName));
		const opens = (p: Profile) => (p.trigger === "state" || p.trigger === "hours" ? JSON.stringify([p.trigger, p.when, p.from, p.to]) : "");
		const at = profiles.findIndex((p) => p.apps.some((app) => apps.has(appName(app))) || (opens(mine) && opens(p) === opens(mine)));
		const names = new Set(profiles.map((p) => p.name));
		for (let n = 2, name = mine.name; names.has(mine.name); n++) mine.name = `${name} ${n}`;
		profiles.splice(at < 0 ? profiles.length : at, 0, mine);
		d.profiles = profiles;
		attachAutomations(d, mine.id, out.autos?.[mine.id] ?? [], automate);
	}, true);
	return out;
}

export function pickedLine(pick: Pick, data: CatalogueData | null) {
	const n = pick.templates.length;
	const count = t(n === 0 ? "editor.catalogue_selected_none" : n === 1 ? "editor.catalogue_selected_one" : "editor.catalogue_selected_n", { n });
	const pack = pick.pack && data?.profiles.find((p) => p.id === pick.pack);
	return pack ? `${count} · ${t("editor.catalogue_with_profile", { name: pack.name })}` : count;
}

/** Adds what was chosen, says so where the owner looks, and offers the way back and the next step. */
export function useAdding(onDone: (out: Built) => void, name?: string) {
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState("");
	const onUse = async (templates: Template[], pack?: string, automate?: boolean) => {
		setBusy(true);
		setError("");
		try {
			const out = await addFromCatalogue(
				templates.map((x) => x.id),
				pack ? { pack } : name ? { name, icon: "layers" } : undefined,
				automate
			);
			const { pages, packs } = kept.peek();
			kept.value = pack ? { pages, packs: { ...packs, [pack]: undefined! } } : { pages: [], packs };
			const next = templates.flatMap((x) => x.needs).find((n) => n.installed && n.setup);
			say(
				out.profile
					? t("profiles.profile_created", { name: out.profile.name })
					: t(templates.length === 1 ? "editor.catalogue_added_one" : "editor.catalogue_added_n", { n: templates.length }),
				...(next
					? [
							{
								label: t("automate.set_up_name", { name: next.name }),
								run: () => {
									try {
										localStorage.setItem(LAST_EXTENSION, next.id);
									} catch {
										/* Storage may be unavailable. */
									}
									dialog.value = "plugins";
								},
							},
						]
					: []),
				{ label: t("editor.undo"), run: undo }
			);
			onDone(out);
		} catch (e) {
			setError((e as Error).message);
			setBusy(false);
		}
	};
	return { busy, error, onUse };
}

export function PagesFromCatalogue({ onClose }: { onClose: () => void }) {
	const { data, error, retry } = useCatalogue();
	const onMonitor = isDesktop(currentPage());
	const adding = useAdding((out) => {
		if (onMonitor) selectedTile.value = out.pages[0]?.widgets[0]?.id ?? null;
		else {
			pageIndex.value = deck.value!.pages.length - out.pages.length;
			selectedTile.value = null;
		}
		onClose();
		focusOn(() => document.querySelector<HTMLElement>(".pagetab.on"));
	});
	return (
		<Modal title={t("editor.catalogue")} wide class="cat-window" locked={adding.busy} onClose={onClose}>
			{data ? <Catalogue data={data} start="pages" pagesOnly={onMonitor} {...adding} /> : error ? <CatalogueState error={error} retry={retry} /> : <CatalogueGhost />}
		</Modal>
	);
}

import { Fragment } from "preact";
import { useEffect, useMemo, useRef, useState } from "preact/hooks";
import { accentOf, light } from "../../core/appearance";
import { lang, locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { widgetFor } from "../../core/registry";
import { actionMeta, deck, hosting, platformOf, plugins, say, type PluginInfo, type Widget } from "../../core/store";
import { cpuTemperatureSetup } from "../../widgets/cpuTemperature";
import { CORE_WIDGETS } from "../../widgets/definitions";
import { automate } from "../automations/AutomationStudio";
import type { Trigger } from "../automations/Triggers";
import { qualifyLabels } from "../catalog";
import { useActionItems, useTriggerItems, withExtras } from "./extras";
import { WidgetStore } from "./WidgetStore";
import { alphabetical, bySection } from "./groups";
import { units } from "../format";
import { machineList, pcNames } from "../machines";
import {
	addPreset,
	carried,
	currentPage,
	dialog,
	fits,
	isKeys,
	keySized,
	newWidget,
	onThisPc,
	pageOn,
	relayedOf,
	showPanel,
	spotUnder,
	storeSlug,
	surface,
	type Spot,
} from "../model";
import { useExtensionMenu } from "../extensions/ExtensionMenu";
import { follow } from "../pointer";
import { fuzzy, rank } from "../search";
import { ShelfRefresh } from "./Shelf";
import { useStored } from "./stored";
import { badgeOf, noteOf, shot } from "../StreamDeck";
import { pasteCode } from "../code/WidgetCode";
import { missingFields, WidgetSetup } from "../extensions/WidgetSetup";
import { tileStyle } from "../../hub/PageGrid";

type Base = Record<string, any> & { type: string; w: number; h: number };
export type Item = {
	key: string;
	label: string;
	icon: string;
	hint: string;
	base: Base;
	from: string;
	source: string;
	owner?: string;
	keywords?: string[];
	note?: string;
	aliases?: { key: string; label: string; keywords?: string[] }[];
	where?: string;
	section?: string;
	sectionOff?: boolean;
	/** Other names it is looked up by: its extension's id and the products that extension covers. */
	lookup?: string;
	/** Found by a search only: an action as a new button, or a trigger as a new automation. */
	kind?: "action" | "trigger";
	trigger?: Trigger;
};
export type Category = {
	id: string;
	name: string;
	icon: string;
	items: Item[];
	mixed?: boolean;
	off?: boolean;
	builtin?: boolean;
	where?: string;
	install?: PluginInfo[];
	best?: number;
};

function itemsOf(p: PluginInfo, from: string, head: PluginInfo): Item[] {
	const file = (x: { section?: string }) => (p === head ? { section: x.section } : { section: p.name, sectionOff: !p.enabled });
	const lookup = [p.id, ...(p.keywords ?? [])].join(" ");
	const shared = relayedOf(p);
	const where = shared?.machines?.length ? machineList(shared.machines) : undefined;
	const at = where ? `${p.name} · ${where}` : from;
	const widgets = p.widgets.map((m) => ({
		key: m.type,
		label: m.label,
		icon: m.icon,
		hint: `${units(m.w)} × ${units(m.h)}`,
		base: newWidget(m.type) ?? { type: m.type, w: m.w, h: m.h },
		from: at,
		source: p.name,
		owner: p.id,
		keywords: m.keywords,
		note: m.note,
		where,
		lookup,
		...file(m),
	}));
	const presets = p.presets
		.filter((x) => !x.hidden)
		.map((x) => ({
			key: `${p.id}:${x.kind}:${x.label}`,
			label: x.label,
			icon: x.icon,
			hint: x.kind === "slider" ? t("editor.slider") : x.kind === "widget" ? t("editor.widget") : t("editor.button"),
			base: x.widget as Base,
			from: at,
			source: p.name,
			owner: p.id,
			keywords: x.keywords,
			where,
			lookup,
			...file(x),
		}));
	// A widget borrowed from the extension it is bundled with (a launcher's own game library) leads, as in the sections that hold nothing else.
	const borrowed = (i: Item) => i.base.type.includes(".") && !i.base.type.startsWith(`${p.id}.`);
	return [...presets.filter(borrowed), ...widgets, ...presets.filter((i) => !borrowed(i))];
}

function deduplicate(categories: Category[]): Category[] {
	const all = categories.flatMap((c) => c.items);
	const defaults = new Map(all.filter((i) => i.key === i.base.type).map((i) => [i.key, i.base]));
	const seen = new Map<string, Item>();
	const kept = categories
		.map((c) => ({
			...c,
			items: c.items.filter((item) => {
				const { label, icon, ...config } = { ...defaults.get(item.base.type), ...item.base };
				for (const gesture of ["actions", "holdActions", "doubleActions", "leftActions", "rightActions"]) {
					if (!Array.isArray(config[gesture])) continue;
					config[gesture] = config[gesture].map((a) => ({
						...Object.fromEntries((actionMeta.value.get(a.do)?.fields ?? []).filter((f) => f.default !== undefined).map((f) => [f.key, f.default])),
						...a,
					}));
				}
				const signature = JSON.stringify(config, (_, value) =>
					value && typeof value === "object" && !Array.isArray(value)
						? Object.fromEntries(
								Object.keys(value)
									.sort()
									.map((key) => [key, value[key]])
							)
						: value
				);
				const first = seen.get(signature);
				if (!first) {
					seen.set(signature, item);
					return true;
				}
				(first.aliases ??= []).push({ key: item.key, label: item.label, keywords: item.keywords });
				return false;
			}),
		}))
		.filter((c) => c.items.length);
	const names = new Map(
		qualifyLabels(
			kept.flatMap((c) => c.items),
			(item) => item.source
		).map((item) => [item.key, item.label])
	);
	return kept.map((c) => ({
		...c,
		items: c.items.map((item) => {
			const label = names.get(item.key) ?? item.label;
			return { ...item, label, base: item.base.label === item.label && label !== item.label ? { ...item.base, label } : item.base };
		}),
	}));
}

// Widgets that belong with another section's items, by widget type: the section, then the item they follow.
const HOME: Record<string, [string, string]> = {
	rings: ["windows", "system.stats"],
	web: ["websites", "websites.status"],
	"games.programs": ["core", "button"],
};

const SECTIONS = ["controls", "time", "values", "charts", "lists", "content"];

// Not a widget: the entry opens the paste dialog for the spot it was dropped on.
const CODE = "code";

export function useCategories(): Category[] {
	return useMemo(() => {
		const essentials = t("editor.essentials");
		const core: Category = {
			id: "core",
			name: essentials,
			icon: "grid",
			items: CORE_WIDGETS.flatMap((m) => {
				const item = {
					key: m.type,
					label: t(m.label),
					icon: m.icon,
					hint: `${units(m.w)} × ${units(m.h)}`,
					base: newWidget(m.type)!,
					from: essentials,
					source: essentials,
					section: m.section && t(m.section),
				};
				const styles = m.type === "clock" ? m.fields.find((f) => f.key === "design")!.choices!.slice(1) : [];
				return [
					item,
					...styles.map(([v, name]) => ({
						...item,
						key: `clock:${v}`,
						label: `${item.label} (${t(name).split(":")[0].trim().toLowerCase()})`,
						base: { ...item.base, design: v },
					})),
				];
			}).concat({
				key: CODE,
				label: t("editor.widget_from_code"),
				icon: "api",
				hint: t("editor.widget_from_code_hint"),
				base: { type: CODE, w: 2, h: 2 },
				from: essentials,
				source: essentials,
				section: t("hub.section_content"),
			}),
		};
		const order = SECTIONS.map((id) => t(`hub.section_${id}`));
		core.items.sort((a, b) => order.indexOf(a.section ?? "") - order.indexOf(b.section ?? ""));
		const groups = new Map<string, PluginInfo[]>();
		for (const p of plugins.value) if (p.enabled || p.widgets.length) groups.set(p.category, [...(groups.get(p.category) ?? []), p]);
		const rest = [...groups]
			.map(([id, members]) => {
				const head = members.find((p) => p.id === id) ?? members[0];
				// The PC's own actions share the "windows" id on every OS, macOS included where that extension doesn't exist.
				const [name, icon] = id === "windows" ? [t("editor.computer"), "monitor"] : [head.name, head.icon];
				const install = members.filter((p) => relayedOf(p)?.needs_install);
				// The extension a section is named after lists its items first, wherever the manifest put it.
				const ordered = [head, ...members.filter((p) => p !== head)];
				return {
					id,
					name,
					icon,
					items: ordered.flatMap((p) => itemsOf(p, name, head)),
					builtin: head.builtin || head.system,
					off: members.every((p) => !p.enabled),
					install: install.length ? install : undefined,
				};
			})
			.filter((c) => c.items.length);
		const all = [core, ...rest];
		for (const from of all)
			for (const item of from.items.filter((i) => HOME[i.base.type])) {
				const [id, after] = HOME[item.base.type];
				const home = id === "core" ? core : rest.find((c) => c.id === id);
				if (!home || home === from) continue;
				const at = home.items.map((i) => i.key === after || i.base.type === after || i.base.type === item.base.type).lastIndexOf(true);
				home.items.splice(at < 0 ? home.items.length : at + 1, 0, {
					...item,
					from: home.name,
					source: from === core ? home.name : item.source,
					section: home === core ? home.items[at]?.section : undefined,
					sectionOff: undefined,
				});
				from.items = from.items.filter((i) => i !== item);
			}
		return deduplicate([core, ...alphabetical(rest, locale(), (c) => !!c.builtin)].filter((c) => c.items.length)).map((c) => {
			const where = c.items[0].where;
			return where && c.items.every((i) => i.where === where) ? { ...c, where } : c;
		});
	}, [plugins.value, lang.value, pcNames.value]);
}

export const itemWords = (i: Item) =>
	[i.label, ...(i.aliases ?? []).map((a) => a.label), ...[i, ...(i.aliases ?? [])].flatMap((x) => x.keywords ?? []).map((k) => t(k)), i.kind ? "" : i.section, i.lookup].join(
		" "
	);

// The command palette adds items through the mounted library, which owns the setup dialog an item may need first.
export const libraryAdd: { add?: (i: Item) => void } = {};

function carry(e: PointerEvent, item: Item, put: (at?: Spot) => void, dragged: { current: boolean }) {
	if (e.button !== 0) return;
	const from = { x: e.clientX, y: e.clientY };
	const { w, h } = item.base;
	dragged.current = false;
	const onMove = (ev: PointerEvent) => {
		if (!dragged.current && Math.hypot(ev.clientX - from.x, ev.clientY - from.y) < 6) return;
		dragged.current = true;
		carried.value = { label: item.label, icon: item.icon, w, h, add: put, x: ev.clientX, y: ev.clientY };
	};
	follow(onMove, (dropped, ev) => {
		if (!carried.value) return;
		carried.value = null;
		const spot = dropped ? spotUnder.find?.(ev.clientX, ev.clientY, w, h) : null;
		if (spot) put({ x: spot.x, y: spot.y, mid: spot.mid });
	});
}

function Thumb({ w, h, icon }: { w: number; h: number; icon: string }) {
	const k = 30 / Math.max(w, h);
	const tw = Math.max(16, w * k),
		th = Math.max(16, h * k);
	return (
		<span class="lib-thumb" aria-hidden="true">
			<span style={{ width: `${tw}px`, height: `${th}px` }}>
				<Icon name={icon} size={Math.min(16, tw - 4, th - 4)} />
			</span>
		</span>
	);
}

// The page grid inside the 1024 × 600 hub, once the 60px rail and the 12px padding are taken off.
const GRID = { w: 940, h: 576, gap: 8 };
const span = (room: number, cells: number, n: number) => ((room - (cells - 1) * GRID.gap) / cells) * n + (n - 1) * GRID.gap;
const PEEK = { w: 280, h: 220 };
const FEW = 6;
const NO_PEEK = new Set(["web", CODE]);

function KeyPeek({ item, top, left }: { item: Item; top: number; left: number }) {
	const size = keySized(currentPage()!, item.base);
	const side = Math.min(96, PEEK.w / (size.w / 2), PEEK.h / (size.h / 2));
	const tw = (size.w / 2) * side,
		th = (size.h / 2) * side;
	const widget = { ...item.base, ...size, icon: item.base.icon ?? item.icon, label: item.base.label ?? item.label };
	return (
		<div
			class="lib-peek"
			style={{ top: `${Math.max(12, Math.min(top, innerHeight - th - 110))}px`, left: `${Math.max(12, Math.min(left, innerWidth - 316))}px` }}
			aria-hidden="true"
			inert>
			<img class="sd-peek" src={shot(`w=${encodeURIComponent(JSON.stringify(widget))}`)} width={tw} height={th} alt="" />
			<span class="lib-peek-name">{item.label}</span>
			<span class="lib-hint">{noteOf(item.base.type)}</span>
		</div>
	);
}

function Peek({ item, top, left }: { item: Item; top: number; left: number }) {
	const page = currentPage();
	const w = { id: `peek-${item.key}`, x: 0, y: 0, ...item.base } as Widget;
	const tw = span(GRID.w, (page?.cols ?? 8) * 2, w.w),
		th = span(GRID.h, (page?.rows ?? 5) * 2, w.h);
	const k = Math.min(1, PEEK.w / tw, PEEK.h / th);
	const Component = NO_PEEK.has(w.type) ? null : widgetFor(w.type);
	const y = Math.max(12, Math.min(top, innerHeight - th * k - 92));
	const x = Math.max(12, Math.min(left, innerWidth - tw * k - 36));
	return (
		<div
			class="lib-peek deck-tint"
			data-light={light.value ? "" : undefined}
			style={{ top: `${y}px`, left: `${x}px`, "--accent-raw": accentOf(deck.value?.theme) }}
			aria-hidden="true"
			inert>
			<div class={`lib-peek-frame${Component ? "" : " blank"}`} style={{ width: `${tw * k}px`, height: `${th * k}px` }}>
				<div class="tile lib-peek-tile" style={{ width: `${tw}px`, height: `${th}px`, transform: `scale(${k})`, ...tileStyle(w) }}>
					{Component && <Component w={w} />}
				</div>
				<span class="lib-peek-ph">
					<Icon name={item.icon} size={Math.min(36, th * k * 0.4)} />
					<i />
					<i />
				</span>
			</div>
			<span class="lib-peek-name">{item.label}</span>
			<span class="lib-hint">
				{item.from} · {item.hint}
			</span>
			{item.note && <span class="lib-hint">{item.note}</span>}
		</div>
	);
}

export function Library() {
	const categories = useCategories();
	const buttons = useActionItems();
	const [query, setQuery] = useState("");
	const triggers = useTriggerItems(!!query.trim());
	const [whole, setWhole] = useState<string[]>([]);
	const [open, setOpen] = useState("core");
	const [shop, setShop] = useState(false);
	const [everything, setEverything] = useState(false);
	const [favorites, setFavorites] = useStored("dashhub.library.favorites");
	const [recent, setRecent] = useStored("dashhub.library.recent");
	const [peek, setPeek] = useState<{ item: Item; top: number; left: number } | null>(null);
	const [setup, setSetup] = useState<{ id: string; item: Item; at?: Spot } | null>(null);
	const aside = useRef<HTMLElement>(null);
	const timer = useRef(0);
	const dragged = useRef(false);

	const keys = surface.value === "streamdeck" && isKeys(currentPage());
	const shopping = shop && !keys;
	const q = query.trim().toLowerCase();
	const byKey = new Map([...categories, ...buttons].flatMap((c) => c.items.flatMap((i) => [i.key, ...(i.aliases ?? []).map((a) => a.key)].map((key) => [key, i] as const))));
	const pick = (keys: string[]) => [...new Set(keys.map((k) => byKey.get(k)).filter((i): i is Item => !!i))];
	const mine: Category[] = [
		{ id: "favorites", name: t("editor.favorites"), icon: "star", items: pick(favorites), mixed: true },
		{ id: "recent", name: t("editor.recent"), icon: "clock", items: pick(recent), mixed: true },
	].filter((c) => c.items.length);
	const { favorites: pinned, menu, open: openMenu } = useExtensionMenu();
	const top = categories.filter((c) => pinned.includes(c.id));
	const others = categories.filter((c) => !pinned.includes(c.id));
	const hidden = others.filter((c) => c.off).length;
	const all = [...top, ...mine, ...others.filter((c) => everything || !c.off)];
	const starts = [top.length, top.length + mine.length];
	const current = all.find((c) => c.id === open) ?? categories[0];
	const found = useMemo(
		() =>
			q
				? withExtras(
						[],
						rank(
							q,
							withExtras(categories, [...buttons, ...triggers]).flatMap((c) =>
								c.items.map((i) => ({
									c,
									i,
									name: `${i.label} ${i.kind ? "" : (i.section ?? "")}`,
									text: `${itemWords(i)} ${c.name} ${i.kind ? "" : i.hint} ${i.source}`,
								}))
							)
						)
							.map((x) => ({ ...x, score: x.score + fuzzy(q, x.name) }))
							.sort((x, y) => y.score - x.score)
							.map(({ c, i, score }) => ({ ...c, items: [i], best: score + (fuzzy(q, `${c.name} ${c.id}`) ? 5 : 0) - (c.off ? 5.5 : 0) }))
					).sort((x, y) => y.best! - x.best!)
				: [],
		[q, categories, buttons, triggers]
	);

	const place = (i: Item, at?: Spot) => {
		addPreset(i.base, at);
		if (i.note) say(i.note);
		showPanel("right", true);
		setRecent([i.key, ...recent.filter((k) => byKey.get(k) !== i)].slice(0, 8));
	};
	const add = (i: Item, at?: Spot) => {
		if (i.trigger) return automate(i.trigger);
		if (i.key === CODE) return void (pasteCode.value = { spot: at });
		const page = currentPage();
		const plugin = plugins.value.find((p) => p.id === i.owner);
		if (plugin && page && (!at || fits(pageOn(page), { ...at, ...keySized(page, i.base) })) && (!plugin.enabled || missingFields(plugin, i.base.type).length)) {
			clearTimeout(timer.current);
			setPeek(null);
			setSetup({ id: plugin.id, item: i, at });
		} else place(i, at);
	};
	libraryAdd.add = add;
	useEffect(
		() => () => {
			libraryAdd.add = undefined;
		},
		[]
	);
	const setupPlugin = setup && plugins.value.find((p) => p.id === setup.id);
	const favoriteItems = new Set(pick(favorites));
	const star = (item: Item) => setFavorites(favoriteItems.has(item) ? favorites.filter((k) => byKey.get(k) !== item) : [...favorites, item.key]);
	const peekAt = (item: Item | null, el?: HTMLElement) => {
		if ((keys && item?.key === CODE) || item?.trigger) item = null;
		clearTimeout(timer.current);
		const top = el?.getBoundingClientRect().top ?? 0;
		const left = (aside.current?.getBoundingClientRect().right ?? 0) + 10;
		timer.current = window.setTimeout(() => setPeek(item && { item, top, left }), item ? (peek ? 0 : 220) : 120);
	};

	const simplified = t("streamdeck.simplified");
	const sharedBadge = (c: Category) => {
		if (!keys) return "";
		const counts = new Map<string, number>();
		for (const i of c.items) {
			const b = i.kind ? "" : badgeOf(i.base.type);
			if (b) counts.set(b, (counts.get(b) ?? 0) + 1);
		}
		const [badge, n] = [...counts].sort((a, b) => b[1] - a[1])[0] ?? ["", 0];
		return n >= 2 && n * 2 >= c.items.length ? badge : "";
	};
	const head = (c: Category) => {
		const badge = sharedBadge(c);
		return (
			<>
				<h3>
					{c.name}
					<span class="count">{c.items.length}</span>
					{c.off && <span class="tag">{t("editor.off_2")}</span>}
				</h3>
				{c.where && (
					<p class="lib-note lib-where">
						<Icon name="computer" size={14} />
						<span>{t("editor.ext_runs_on", { list: c.where })}</span>
					</p>
				)}
				{badge && (
					<p class="lib-note">
						<span class="sd-badge">{badge}</span>
						{t(badge === simplified ? "editor.lib_sd_mostly_simplified" : "editor.lib_sd_mostly_static")}
					</p>
				)}
				{c.install?.map((p) => (
					<p key={p.id} class="lib-note lib-install">
						<Icon name="download" size={14} />
						<span>{t(relayedOf(p)!.needs_install === "update" ? "editor.lib_update_on_server" : "editor.lib_install_on_server", { name: p.name })}</span>
						{hosting.value === "server" ? (
							<button
								type="button"
								class="btn small"
								onClick={() => {
									storeSlug.value = p.id;
									dialog.value = "plugins";
								}}>
								{t("editor.lib_open_store")}
							</button>
						) : (
							<span>{t("editor.ext_store_on_server")}</span>
						)}
					</p>
				))}
			</>
		);
	};

	const cpuPlatform = platformOf(currentPage()?.machine);
	const rows = (c: Category, shared = sharedBadge(c)) =>
		(c.mixed ? [{ name: "", off: false, items: c.items }] : bySection(c.items, locale(), !!q || c.id === "core")).map((part) => {
			const more = part.items[0].kind && !c.mixed && !whole.includes(`${q} ${c.id} ${part.name}`) ? part.items.length - FEW : 0;
			return (
				<Fragment key={part.name}>
					{part.name && (
						<h4 class="lib-sub">
							{part.name}
							{part.off && !c.off && <span class="tag">{t("editor.off_2")}</span>}
						</h4>
					)}
					<ul class="lib-rows">
						{part.items.slice(0, more > 0 ? FEW : undefined).map((i) => {
							const on = favoriteItems.has(i);
							const own = keys && !i.kind ? badgeOf(i.base.type) : "";
							const badge = own === shared ? "" : own;
							const cpuSetup = cpuTemperatureSetup(i.base, cpuPlatform);
							const label = t(on ? "editor.remove_name_from_favorites" : "editor.add_name_to_favorites", { name: i.label });
							return (
								<li key={i.key} class="lib-row">
									<button
										type="button"
										class="lib-add"
										data-item={i.key}
										title={i.trigger ? i.label : t("editor.add_name_to_the_page", { name: i.label })}
										onPointerDown={(e) => !i.trigger && carry(e, i, (at) => add(i, at), dragged)}
										onClick={(e) => (dragged.current && e.detail && !i.trigger ? (dragged.current = false) : add(i))}
										onPointerEnter={(e) => e.pointerType === "mouse" && peekAt(i, e.currentTarget)}
										onPointerLeave={() => peekAt(null)}
										onFocus={(e) => e.currentTarget.matches(":focus-visible") && peekAt(i, e.currentTarget)}
										onBlur={() => peekAt(null)}>
										<Thumb w={i.base.w} h={i.base.h} icon={i.icon} />
										<span class="lib-text">
											<span>{i.label}</span>
											<span class={cpuSetup ? "lib-hint lib-cpu-hint" : "lib-hint"}>
												{cpuSetup ? (
													<span class="lib-cpu-source" title={cpuSetup.hint}>
														<Icon name="info" size={12} />
														{cpuSetup.label}
													</span>
												) : i.note && !keys ? (
													<span class="lib-cpu-source" title={i.note}>
														<Icon name="info" size={12} />
														{i.hint}
													</span>
												) : badge ? (
													<span class="sd-badge">{badge}</span>
												) : c.mixed ? (
													`${i.from} · ${i.hint}`
												) : i.where && i.where !== c.where ? (
													`${i.where} · ${i.hint}`
												) : (
													i.hint
												)}
											</span>
										</span>
									</button>
									{!i.trigger && (
										<button type="button" class={`lib-star${on ? " on" : ""}`} aria-pressed={on} aria-label={label} title={label} onClick={() => star(i)}>
											<Icon name="star" size={16} />
										</button>
									)}
								</li>
							);
						})}
					</ul>
					{more > 0 && (
						<button type="button" class="btn small ghost lib-rest" onClick={() => setWhole([...whole, `${q} ${c.id} ${part.name}`])}>
							{t("editor.lib_show_all_n", { n: more })}
						</button>
					)}
				</Fragment>
			);
		});

	return (
		<aside class="ed-left" ref={aside} aria-label={t("editor.library")}>
			<div class="lib-head">
				{keys ? (
					<h2>{t("editor.library")}</h2>
				) : (
					<div class="segmented lib-tabs" role="group" aria-label={t("editor.library")}>
						{([false, true] as const).map((on) => (
							<button
								type="button"
								key={String(on)}
								class={shop === on ? "on" : ""}
								aria-pressed={shop === on}
								onClick={() => {
									peekAt(null);
									setQuery("");
									setShop(on);
								}}>
								<Icon name={on ? "store" : "grid"} size={16} />
								<span>{t(on ? "editor.widget_shop" : "editor.library")}</span>
							</button>
						))}
					</div>
				)}
				<div class="shelf-find">
					<input
						class="search"
						type="search"
						placeholder={t(shopping ? "editor.widget_shop_search" : "editor.search_buttons_and_widgets")}
						aria-label={t(shopping ? "editor.widget_shop_search" : "editor.search_the_library")}
						value={query}
						onInput={(e) => setQuery(e.currentTarget.value)}
					/>
					{shopping && <ShelfRefresh kind="widget" />}
				</div>
			</div>
			{carried.value && (
				<div class="lib-carry" style={{ left: `${carried.value.x}px`, top: `${carried.value.y}px` }} aria-hidden="true">
					<Icon name={carried.value.icon} size={18} />
					{carried.value.label}
				</div>
			)}
			{shopping ? (
				<div class="lib-shop">
					<WidgetStore query={query} />
				</div>
			) : (
				<div class="lib-body">
					<nav class={`lib-cats${q ? " searching" : ""}`} aria-label={t("editor.extensions")}>
						{all.map((c, n) => {
							const on = !q && c.id === current.id;
							return (
								<button
									type="button"
									key={c.id}
									data-cat={c.id}
									class={`lib-cat${on ? " on" : ""}${c.off ? " off" : ""}${n && starts.includes(n) ? " split" : ""}`}
									aria-current={on ? "true" : undefined}
									title={c.where ? `${c.name} · ${c.where}` : c.name}
									onContextMenu={(e) => {
										const members = onThisPc(plugins.value.filter((p) => p.category === c.id));
										if (members.length) openMenu(e, { id: c.id, name: c.name, members: members.sort((a, b) => Number(b.id === c.id) - Number(a.id === c.id)) });
									}}
									onClick={() => {
										setQuery("");
										setOpen(c.id);
									}}>
									<Icon name={c.icon} size={18} />
									<span>{c.name}</span>
								</button>
							);
						})}
						{hidden > 0 && (
							<button
								type="button"
								class="lib-cat lib-more"
								title={t(everything ? "editor.lib_show_on" : "editor.lib_show_all_n", { n: hidden })}
								onClick={() => setEverything(!everything)}>
								<Icon name={everything ? "eye-off" : "eye"} size={18} />
								<span>{t(everything ? "editor.lib_show_on" : "editor.lib_show_all_n", { n: hidden })}</span>
							</button>
						)}
					</nav>
					{menu}
					<div class="lib-items" onScroll={() => peekAt(null)}>
						{q ? (
							found.length ? (
								found.map((c) => (
									<section key={c.id}>
										{head(c)}
										{rows(c)}
									</section>
								))
							) : (
								<p class="empty">{t("editor.nothing_matches_query", { query })}</p>
							)
						) : (
							<section key={current.id}>
								{head(current)}
								{rows(current)}
							</section>
						)}
						{q && !keys && (
							<button type="button" class="btn lib-to-shop" onClick={() => setShop(true)}>
								<Icon name="store" size={14} />
								<span>{t("editor.widget_shop_find", { q: query.trim() })}</span>
							</button>
						)}
					</div>
				</div>
			)}
			{peek && !carried.value && (keys ? <KeyPeek {...peek} /> : <Peek {...peek} />)}
			{setup && setupPlugin && <WidgetSetup plugin={setupPlugin} type={setup.item.base.type} close={() => setSetup(null)} done={() => place(setup.item, setup.at)} />}
		</aside>
	);
}

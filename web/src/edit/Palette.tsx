import { useEffect, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { plugins, type PluginInfo } from "../core/store";
import { actionLabels, editorPlugins } from "./catalog";
import { grab } from "./drag";
import { loadServerActions, machineLabel, machineOf, onServer, remoteGroups } from "./machines";
import { fuzzy } from "./search";
import { missingFields, WidgetSetup } from "./WidgetSetup";

export type Pick = { kind: "action" | "trigger"; id: string };
export type PaletteItem = { id: string; label: string; icon: string; kind: Pick["kind"] | "slider"; setup?: string; keywords?: string[] };
type Group = { name: string; icon: string; items: PaletteItem[]; where?: string };

function offItems(p: PluginInfo): PaletteItem[] {
	const items = new Map<string, PaletteItem>();
	for (const x of p.presets) {
		const id = x.kind === "button" && !x.hidden && x.widget.actions?.length === 1 ? x.widget.actions[0].do : undefined;
		if (id && !items.has(id)) items.set(id, { id, label: x.label, icon: x.icon || p.icon || "puzzle", kind: "action", setup: p.id, keywords: x.keywords?.map((k) => t(k)) });
	}
	return items.size ? [...items.values()] : [{ id: p.id, label: p.name, icon: p.icon || "puzzle", kind: "action", setup: p.id }];
}

const isPlugin = (p: PluginInfo | { id: string }): p is PluginInfo => "builtin" in p;

function withSound(list: PluginInfo[]) {
	const sound = list.find((p) => p.id === "sound");
	return list
		.filter((p) => !(sound && p.id === "soundboard"))
		.map((p) => ({ name: p.name, icon: p.icon, members: p === sound ? [p, ...list.filter((x) => x.id === "soundboard")] : [p] }));
}

function keywordsByAction() {
	const out = new Map<string, string[]>();
	for (const p of plugins.value)
		for (const x of p.presets)
			for (const a of x.widget.actions ?? []) {
				if (x.keywords) out.set(a.do, [...(out.get(a.do) ?? []), ...x.keywords.map((k) => t(k))]);
			}
	return out;
}

export function Palette({ triggers, onPick, onSlider, autofocus }: {
	triggers?: PaletteItem[];
	onPick: (pick: Pick) => void;
	onSlider?: (id: string) => void;
	autofocus?: boolean;
}) {
	const [query, setQuery] = useState("");
	const [setup, setSetup] = useState<{ plugin: string; then?: string; again?: boolean }>();
	useEffect(loadServerActions, []);
	const where = (items: PaletteItem[], name: string) => {
		if (!onServer() || !items[0]) return undefined;
		const label = machineLabel(machineOf(items[0].id));
		return label === name ? undefined : label;
	};
	const words = keywordsByAction();
	const off = plugins.value.filter((p) => !p.enabled && !p.load_error && p.adds.actions > 0 && !p.id.startsWith("pc-"));
	const groups: Group[] = [
		...(triggers?.length ? [{ name: t("automate.palette_triggers"), icon: "bolt", items: triggers }] : []),
		...[...withSound(editorPlugins.value), ...remoteGroups.value.map((g) => ({ name: g.name, icon: g.icon, members: [g] }))]
			.map(({ name, icon, members }) => {
				const items = members.flatMap((p) => {
					const missing = isPlugin(p) && p.enabled && missingFields(p, "").length > 0;
					const actions = p.actions
						.filter((a) => !a.hidden)
						.map((a): PaletteItem => ({
							id: a.id,
							label: actionLabels.value.get(a.id) ?? a.label,
							icon: a.icon ?? p.icon,
							kind: "action",
							keywords: words.get(a.id),
							...(missing ? { setup: p.id } : {}),
						}));
					const sliders = onSlider && isPlugin(p) ? p.controls.map((c): PaletteItem => ({
						id: c.id, label: c.label, icon: c.icon ?? p.icon, kind: "slider", keywords: [t("editor.slider")],
					})) : [];
					return [...actions, ...sliders];
				});
				return { name, icon, items, where: where(items, name) };
			})
			.filter((g) => g.items.length),
		...off.map((p) => ({ name: p.name, icon: p.icon || "puzzle", items: offItems(p) })),
	];
	const choose = (item: PaletteItem) => {
		if (item.kind === "slider") onSlider?.(item.id);
		else if (item.setup) setSetup({ plugin: item.setup, then: item.id === item.setup ? undefined : item.id });
		else onPick({ kind: item.kind, id: item.id });
	};
	const q = query.trim();
	const found = q
		? groups
				.map((g) => ({
					...g,
					items: g.items
						.map((item) => ({ item, score: fuzzy(q, `${item.label} ${g.name} ${item.keywords?.join(" ") ?? ""}`) }))
						.filter((x) => x.score)
						.sort((a, b) => b.score - a.score)
						.map((x) => x.item),
				}))
				.filter((g) => g.items.length)
		: groups;
	const rows = (g: Group) => (
		<ul role="list">
			{g.items.map((item) => (
				<li key={`${item.kind}-${item.id}`}>
					<button
						type="button"
						class="pal-item"
						title={item.setup ? t("automate.palette_set_up_hint") : item.kind === "slider" ? undefined : t("automate.palette_hint")}
						onPointerDown={(e) => !item.setup && item.kind !== "slider" && grab(e, item.kind === "trigger" ? { kind: "trigger", id: item.id } : { kind: "new", id: item.id }, e.currentTarget)}
						onClick={() => choose(item)}>
						<Icon name={item.icon} size={16} />
						<span>{item.label}</span>
						{item.setup && <span class="pal-badge">{t("automate.to_set_up")}</span>}
					</button>
				</li>
			))}
		</ul>
	);
	const setupPlugin = setup && plugins.value.find((p) => p.id === setup.plugin);
	return (
		<div class="palette">
			<input
				class="search"
				type="search"
				autofocus={autofocus}
				value={query}
				placeholder={t("editor.search_an_action")}
				aria-label={t("editor.search_an_action")}
				onInput={(e) => setQuery(e.currentTarget.value)}
				onKeyDown={(e) => {
					const first = found[0]?.items[0];
					if (e.key === "Enter" && q && first) choose(first);
				}}
			/>
			<div class="palette-list">
				{!found.length && (
					<p class="pick-empty" role="status">
						{t("editor.no_action_found")}
					</p>
				)}
				{found.map((g, n) =>
					q ? (
						<section key={g.name}>
							<h4 class="pal-head">
								{g.name}
								{g.where && (
									<span class="pal-where">
										<Icon name={g.where === machineLabel("server") ? "cloud" : "computer"} size={12} />
										{g.where}
									</span>
								)}
							</h4>
							{rows(g)}
						</section>
					) : (
						<details key={g.name} class="pal-group" open={n === 0}>
							<summary>
								<Icon name={g.icon} size={18} />
								<span>{g.name}</span>
								{g.where && (
									<span class="pal-where">
										<Icon name={g.where === machineLabel("server") ? "cloud" : "computer"} size={12} />
										{g.where}
									</span>
								)}
								<span class="pal-count">{g.items.length}</span>
								<span class="pal-chev">
									<Icon name="chevron-right" size={14} />
								</span>
							</summary>
							{rows(g)}
						</details>
					)
				)}
			</div>
			{setupPlugin && (
				<WidgetSetup
					key={`${setupPlugin.id}-${setupPlugin.enabled}`}
					plugin={setupPlugin}
					type=""
					close={() => setSetup((s) => (s?.again ? { ...s, again: false } : undefined))}
					done={() => {
						const now = plugins.value.find((p) => p.id === setup.plugin);
						if (!setupPlugin.enabled && now?.enabled && missingFields(now, "").length) setSetup({ ...setup, again: true });
						else if (setup.then) onPick({ kind: "action", id: setup.then });
					}}
				/>
			)}
		</div>
	);
}

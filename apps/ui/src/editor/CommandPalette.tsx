import { desktopOn, openDesktop } from "./Desktop";
import { signal } from "@preact/signals";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import { deck, desktopOptions, enabledPlugins, pageIndex, practicing, say } from "../core/store";
import { useActionItems, useTriggerItems } from "./library/extras";
import { itemWords, libraryAdd, useCategories, type Category } from "./library/Library";
import { addPage, dialog, panels, redo, selected, showPanel, undo } from "./model";
import { rank } from "./search";
import { openSetting, reopen, settingEntries } from "./settings/Settings";
import { openScreens, openStreamDeck } from "./StreamDeck";
import { variableOptions } from "./fields/variables";
import { automate, studioStart } from "./automations/AutomationStudio";

const mac = /Mac/.test(navigator.platform);
export const paletteKeys = mac ? "⌘ K" : "Ctrl K";

const open = signal(false);
export const openPalette = () => (open.value = true);
export const closePalette = () => (open.value = false);

export const studioJump = signal<{ tab: "automations" | "sequences" | "profiles"; id: string; guided?: { vision: boolean } } | null>(null);

type Result = { key: string; name: string; text: string; icon: string; hint?: string; off?: boolean; run: () => void };
type Group = { id: string; label: string; items: Result[] };

const leave = () => {
	if (dialog.value) dialog.value = null;
};

function commands(): Result[] {
	const keysOn = enabledPlugins.value.has("streamdeck");
	const list: [string, string, () => void, string?][] = [
		[
			"plus",
			"editor.new_page",
			() => {
				leave();
				addPage();
			},
		],
		["undo", "editor.undo", undo, "Ctrl Z"],
		["redo", "editor.redo", redo, "Ctrl Y"],
		[
			"layers",
			"profiles.profiles",
			() => {
				studioStart.tab = "profiles";
				reopen("automations");
			},
		],
		["bolt", "automate.studio_title", () => reopen("automations")],
		["puzzle", "editor.extensions", () => reopen("plugins")],
		["settings", "editor.settings", () => reopen("settings")],
		[
			"panel-left",
			panels.value.left ? "editor.hide_the_library" : "editor.show_the_library",
			() => {
				leave();
				showPanel("left", !panels.value.left);
			},
		],
		[
			"panel-right",
			panels.value.right ? "editor.hide_the_settings_panel" : "editor.show_the_settings_panel",
			() => {
				leave();
				showPanel("right", !panels.value.right);
			},
		],
		...(keysOn || desktopOptions.value
			? ([
					[
						"monitor",
						"streamdeck.screens",
						() => {
							leave();
							selected.value = null;
							openScreens();
						},
					],
				] as [string, string, () => void][])
			: []),
		...(keysOn
			? ([
					[
						"grid",
						"streamdeck.title",
						() => {
							leave();
							selected.value = null;
							openStreamDeck();
						},
					],
				] as [string, string, () => void][])
			: []),
		...(desktopOptions.value
			? ([
					[
						"computer",
						"desktop.title",
						() => {
							leave();
							selected.value = null;
							openDesktop();
						},
					],
				] as [string, string, () => void][])
			: []),
		[
			"monitor",
			"editor.open_hub",
			() => {
				window.open("/", "_blank", "noopener");
			},
		],
	];
	return list.map(([icon, label, run, hint]) => ({
		key: `cmd-${label}`,
		name: t(label),
		text: label === "editor.new_page" ? `${t(label)} ${t("editor.cmdk_kw_new_page")}` : t(label),
		icon,
		hint,
		run,
	}));
}

function Palette({ onClose }: { onClose: () => void }) {
	const ref = useRef<HTMLDialogElement>(null);
	const list = useRef<HTMLDivElement>(null);
	const [query, setQuery] = useState("");
	const [active, setActive] = useState(0);
	const categories = useCategories();
	const buttons = useActionItems();
	const triggers = useTriggerItems(!!query.trim());
	const vars = useMemo(() => variableOptions(), []);
	useLayoutEffect(() => {
		try {
			if (practicing) ref.current?.show();
			else ref.current?.showModal();
		} catch {
			ref.current?.setAttribute("open", "");
		}
	}, []);

	const groups = useMemo((): Group[] => {
		const q = query.trim();
		if (!q) return [{ id: "actions", label: t("editor.cmdk_actions"), items: commands() }];
		const d = deck.value;
		const keysOn = enabledPlugins.value.has("streamdeck");
		const studio = (tab: "automations" | "sequences" | "profiles", id: string) => () => {
			studioJump.value = { tab, id };
			reopen("automations");
		};
		const labels = vars.map((v) => v.label);
		const twins = new Set(labels.filter((l, i) => labels.indexOf(l) !== i));
		const added = (list: Category[]) =>
			list.flatMap((c) =>
				c.items.map((i) => ({
					key: `lib-${i.key}`,
					name: i.label,
					text: `${itemWords(i)} ${c.name} ${i.source}`,
					icon: i.icon,
					hint: c.off ? `${c.name} · ${t("editor.off_2")}` : c.name,
					off: c.off,
					run: () => {
						leave();
						if (i.trigger) automate(i.trigger);
						else libraryAdd.add?.(i);
					},
				}))
			);
		const all: [string, string, Result[]][] = [
			[
				"pages",
				t("hub.pages"),
				(d?.pages ?? [])
					.map((p, i) => ({ p, i }))
					.filter(({ p }) => !p.target || (p.target === "desktop" ? desktopOn() : keysOn))
					.map(({ p, i }) => {
						const where = t(p.target ? `${p.target}.title` : "streamdeck.screens");
						return {
							key: `page-${p.id}`,
							name: p.name,
							text: `${p.name} ${where}`,
							icon: p.icon,
							hint: where,
							run: () => {
								leave();
								(p.target === "desktop" ? openDesktop : p.target ? openStreamDeck : openScreens)();
								pageIndex.value = i;
								selected.value = null;
							},
						};
					}),
			],
			["library", t("editor.cmdk_add"), libraryAdd.add ? added(categories) : []],
			["buttons", t("editor.lib_actions"), libraryAdd.add ? added(buttons) : []],
			["triggers", t("editor.lib_triggers"), added(triggers)],
			["actions", t("editor.cmdk_actions"), commands()],
			[
				"settings",
				t("editor.settings"),
				settingEntries(false).map((e) => ({
					key: `set-${e.tab ?? ""}-${e.id}`,
					name: e.name,
					text: e.text,
					icon: e.icon,
					hint: e.where,
					off: e.off,
					run: () => openSetting(e),
				})),
			],
			[
				"automations",
				t("automate.tab_automations"),
				((d?.automations ?? []) as { id: string; name?: string }[])
					.filter((a) => a.name)
					.map((a) => ({
						key: `auto-${a.id}`,
						name: a.name!,
						text: a.name!,
						icon: "bolt",
						run: studio("automations", a.id),
					})),
			],
			[
				"sequences",
				t("automate.tab_sequences"),
				(d?.sequences ?? []).map((s) => ({
					key: `seq-${s.id}`,
					name: s.name,
					text: s.name,
					icon: "play",
					run: studio("sequences", s.id),
				})),
			],
			[
				"profiles",
				t("profiles.profiles"),
				(d?.profiles ?? []).map((p) => ({
					key: `profile-${p.id}`,
					name: p.name,
					text: p.name,
					icon: p.icon || "layers",
					run: studio("profiles", p.id),
				})),
			],
			[
				"variables",
				t("editor.cmdk_variables"),
				vars.map((v) => ({
					key: `var-${v.value}`,
					name: v.label,
					text: `${v.label} ${v.group ?? ""} ${v.value.replace(/[._]/g, " ")}`,
					icon: v.icon ?? "variable",
					hint: twins.has(v.label) ? `${v.group} · ${v.hint}` : v.hint,
					run: () => {
						const text = `{${v.value}}`;
						navigator.clipboard.writeText(text).then(
							() => say(t("editor.cmdk_variable_copied", { name: text })),
							() => say(t("editor.cmdk_variable_not_copied", { name: text }))
						);
					},
				})),
			],
		];
		// Ranked all together, so a typo match hides in every group once something matches as typed.
		const found = rank(
			q,
			all.flatMap(([group, , items]) => items.map((x) => ({ ...x, group })))
		);
		return all
			.map(([id, label]) => {
				const items = found.filter((x) => x.group === id);
				return { id, label, items: items.slice(0, 5), best: items[0]?.score ?? 0 };
			})
			.filter((g) => g.items.length)
			.sort((a, b) => b.best - a.best);
	}, [query, categories, buttons, triggers, vars]);

	const flat = groups.flatMap((g) => g.items);
	const current = flat[Math.min(active, flat.length - 1)];
	useEffect(() => {
		list.current?.querySelector(".cmdk-option.on")?.scrollIntoView({ block: "nearest" });
	}, [active, query]);
	const run = (r: Result) => {
		ref.current?.close();
		r.run();
	};

	let n = -1;
	return (
		<dialog ref={ref} class="modal cmdk" aria-label={t("editor.cmdk_title")} onClose={onClose} onClick={(e) => e.target === ref.current && ref.current?.close()}>
			<div class="cmdk-field">
				<Icon name="search" size={18} />
				<input
					type="text"
					role="combobox"
					autofocus
					value={query}
					placeholder={t("editor.cmdk_placeholder")}
					aria-label={t("editor.cmdk_title")}
					aria-expanded="true"
					aria-controls="cmdk-list"
					aria-autocomplete="list"
					aria-activedescendant={current ? `cmdk-${current.key}` : undefined}
					onInput={(e) => {
						setQuery(e.currentTarget.value);
						setActive(0);
					}}
					onKeyDown={(e) => {
						if (e.key === "ArrowDown" || e.key === "ArrowUp") {
							e.preventDefault();
							if (flat.length) setActive((Math.min(active, flat.length - 1) + (e.key === "ArrowDown" ? 1 : flat.length - 1)) % flat.length);
						} else if (e.key === "Home" && !query) setActive(0);
						else if (e.key === "End" && !query) setActive(flat.length - 1);
						else if (e.key === "Enter" && current) {
							e.preventDefault();
							run(current);
						}
					}}
				/>
				<kbd>Esc</kbd>
			</div>
			<div class="cmdk-list" id="cmdk-list" role="listbox" aria-label={t("editor.cmdk_title")} ref={list}>
				{groups.map((g) => (
					<div key={g.id} role="group" aria-labelledby={`cmdk-g-${g.id}`}>
						<div class="cmdk-group" id={`cmdk-g-${g.id}`} role="presentation">
							{g.label}
						</div>
						{g.items.map((r) => {
							const i = ++n;
							return (
								<div
									key={r.key}
									id={`cmdk-${r.key}`}
									role="option"
									aria-selected={r === current}
									class={`cmdk-option${r === current ? " on" : ""}`}
									onPointerMove={() => r !== current && setActive(i)}
									onClick={() => run(r)}>
									<Icon name={r.icon} size={18} />
									<span class="cmdk-name">{r.name}</span>
									{r.hint && <span class="cmdk-hint">{r.hint}</span>}
								</div>
							);
						})}
					</div>
				))}
			</div>
			{!flat.length && (
				<p class="cmdk-empty" role="status">
					{t("editor.nothing_matches_query", { query: query.trim() })}
				</p>
			)}
		</dialog>
	);
}

export function CommandPalette() {
	useEffect(() => {
		const onKey = (e: KeyboardEvent) => {
			if ((mac ? e.metaKey : e.ctrlKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "k") {
				e.preventDefault();
				open.value = !open.value;
			}
		};
		window.addEventListener("keydown", onKey);
		return () => window.removeEventListener("keydown", onKey);
	}, []);
	return open.value ? <Palette onClose={() => (open.value = false)} /> : null;
}

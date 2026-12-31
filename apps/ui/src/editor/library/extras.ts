import { untracked } from "@preact/signals";
import { useEffect, useMemo } from "preact/hooks";
import { lang, t } from "../../core/i18n";
import { resolve } from "../../core/logic";
import { plugins, state } from "../../core/store";
import { startCards, freshTrigger, describeTrigger, type Card, type Trigger } from "../automations/Triggers";
import { variableOptions } from "../fields/variables";
import { condText } from "../logic/Conditions";
import { keywordsByAction } from "../logic/ActionPalette";
import { loadServerActions, machineList, remoteGroups, serverActions } from "../machines";
import { relayedOf } from "../model";
import type { Category, Item } from "./Library";

// They only make sense around other actions.
const STRUCTURE = new Set(["flow.if", "flow.repeat", "flow.delay"]);

/** Every action, as the button that runs it. */
export function useActionItems(): Category[] {
	useEffect(loadServerActions, []);
	return useMemo(() => {
		const words = keywordsByAction();
		const section = t("editor.lib_actions");
		const groups = [
			...plugins.value
				.filter((p) => p.enabled)
				.map((p) => ({ ...p, category: p.category, lookup: [p.id, ...(p.keywords ?? [])].join(" "), machines: relayedOf(p)?.machines })),
			...remoteGroups.value.map((g) => ({ ...g, category: g.id, lookup: g.id, machines: undefined })),
		];
		return groups.map((p) => ({
			id: p.category,
			name: p.name,
			icon: p.icon,
			items: p.actions
				.filter((a) => !a.hidden && !STRUCTURE.has(a.id))
				.map((a): Item => {
					const icon = a.icon ?? p.icon;
					const defaults = Object.fromEntries(a.fields.filter((f) => f.default !== undefined).map((f) => [f.key, f.default]));
					return {
						key: `action:${a.id}`,
						kind: "action",
						label: a.label,
						icon,
						hint: t("editor.button"),
						base: { type: "button", w: 2, h: 2, label: a.label, icon, actions: [{ do: a.id, ...defaults }] },
						from: p.name,
						source: p.name,
						owner: p.id,
						keywords: [...(words.get(a.id) ?? []), ...(a.keywords ?? [])],
						where: p.machines?.length ? machineList(p.machines) : undefined,
						lookup: p.lookup,
						section,
					};
				}),
		}));
	}, [plugins.value, lang.value, serverActions.value, remoteGroups.value]);
}

function startOn(path: string): { trigger: Trigger; label: string } {
	const now = resolve(state.value, path);
	if (typeof now === "boolean" || typeof now === "number") {
		const cond = typeof now === "boolean" ? { path, op: "true" } : { path, op: ">", value: "" };
		return { trigger: { kind: "when", conds: [cond] }, label: typeof now === "boolean" ? condText(cond) : `${condText(cond).trim()}…` };
	}
	const trigger: Trigger = { kind: "change", path };
	return { trigger, label: describeTrigger(trigger) };
}

/** What can start an automation: the kinds of trigger, then every value DashHub reads. A long list, so only while `on`. */
export function useTriggerItems(on: boolean): Category[] {
	return useMemo(() => {
		if (!on) return [];
		const out = new Map<string, Category>();
		const add = (id: string, name: string, icon: string, item: Pick<Item, "key" | "label" | "icon" | "trigger" | "lookup">) => {
			const c = out.get(id) ?? { id, name, icon, items: [] };
			out.set(id, c);
			c.items.push({
				...item,
				kind: "trigger",
				hint: t("automate.kind_label_automation"),
				base: { type: "trigger", w: 2, h: 2 },
				from: name,
				source: name,
				section: t("editor.lib_triggers"),
			});
		};
		const card = ({ id, name, hint, icon }: { id: Card; name: string; hint: string; icon: string }) =>
			add("core", t("editor.essentials"), "grid", { key: `trigger:${id}`, label: name, icon, trigger: freshTrigger(id), lookup: `${hint} ${t("logic.trigger")}` });
		startCards().forEach(card);
		// Read once: the values change every second, and a list that follows them would move under the pointer.
		untracked(() => {
			for (const v of variableOptions()) {
				const owner = plugins.value.find((p) => p.name === v.group);
				const { trigger, label } = startOn(v.value);
				add(owner?.category ?? `values:${v.group}`, v.group ?? "", v.icon ?? "variable", {
					key: `trigger:${v.value}`,
					label,
					icon: v.icon ?? "variable",
					trigger,
					lookup: `${v.label} ${owner?.id ?? ""} ${v.value.replace(/[._]/g, " ")}`,
				});
			}
		});
		return [...out.values()];
	}, [on, plugins.value, lang.value]);
}

/** The categories with the extra items after their own. */
export function withExtras(categories: Category[], extras: Category[]): Category[] {
	const out = new Map(categories.map((c) => [c.id, c]));
	for (const x of extras) {
		const c = out.get(x.id);
		if (x.items.length) out.set(x.id, c ? { ...c, items: [...c.items, ...x.items] } : x);
	}
	return [...out.values()];
}

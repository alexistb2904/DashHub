import { useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { deck, say, type Action, type Sequence } from "../../core/store";
import { Step, type Automation } from "./Automations";
import { InMacro } from "../fields/Fields";
import { ActionList, root } from "../logic/Logic";
import { Palette } from "../logic/ActionPalette";
import { canRecord } from "../logic/Recorder";
import { addPreset, currentPage, mutate, tilesOf, uid } from "../model/model";

const list = (): Sequence[] => deck.value?.sequences ?? [];
const save = (next: Sequence[]) => mutate((d) => (d.sequences = next));

function* walk(actions?: Action[]): Generator<Action> {
	for (const a of actions ?? []) {
		yield a;
		yield* walk(a.then);
		yield* walk(a.else);
		yield* walk(a.actions);
		for (const b of a.branches ?? []) yield* walk(b.then);
		for (const b of a.buttons ?? []) yield* walk(b?.actions);
	}
}

function* everyAction(): Generator<Action> {
	const d = deck.value!;
	for (const p of d.pages) for (const w of tilesOf(p)) for (const key of ["actions", "holdActions", "doubleActions", "leftActions", "rightActions"]) yield* walk(w[key]);
	for (const a of d.automations ?? []) yield* walk(a.actions);
	for (const s of d.sequences ?? []) yield* walk(s.actions);
}

const calls = (id: string) => (a: Action) => a.do === "flow.call" && a.sequence === id;
export const usesOf = (id: string) => [...everyAction()].filter(calls(id)).length;

export function saveAsSequence(name: string, actions: Action[]): Action[] {
	const seq: Sequence = { id: uid(), name: name.trim() || t("sequences.new_sequence"), actions: structuredClone(actions) };
	mutate((d) => (d.sequences = [...(d.sequences ?? []), seq]));
	return [{ do: "flow.call", sequence: seq.id }];
}

export function Sequences({ pick, setPick, onTemplates, onAutomate, onOpen }: {
	pick?: string;
	setPick: (id?: string) => void;
	onTemplates: () => void;
	onAutomate: (actions: Action[]) => void;
	onOpen: (automation: string) => void;
}) {
	const items = list();
	const [confirm, setConfirm] = useState(false);
	const [asking, setAsking] = useState(false);
	const [recorded, setRecorded] = useState("");
	const selected = asking ? undefined : (items.find((s) => s.id === pick) ?? items[0]);
	const replace = (s: Sequence) => save(items.map((x) => (x.id === s.id ? s : x)));
	const add = (record?: boolean) => {
		const s: Sequence = { id: uid(), name: t("sequences.new_sequence"), actions: [] };
		save([...items, s]);
		setPick(s.id);
		setRecorded(record ? s.id : "");
		setAsking(false);
	};
	const card = (id: string, icon: string, act: () => void) => (
		<button type="button" class="kind" data-card={id} onClick={act}>
			<Icon name={icon} size={18} />
			<span class="kind-name">{t(`sequences.start_${id}`)}</span>
			<span class="kind-hint">{t(`sequences.start_${id}_hint`)}</span>
		</button>
	);
	const start = (
		<div class="studio-page start">
			<header class="studio-page-head">
				<div>
					<h2>{t("sequences.start_title")}</h2>
					<p>{t("sequences.a_sequence_is_a_list")}</p>
				</div>
				{items.length > 0 && (
					<button type="button" class="btn ghost" onClick={() => setAsking(false)}>
						{t("profiles.cancel")}
					</button>
				)}
			</header>
			<div class="kinds">
				{card("pick", "list", () => add())}
				{canRecord() && card("record", "record", () => add(true))}
				{card("template", "sparkle", onTemplates)}
			</div>
		</div>
	);
	if (!items.length) return start;
	const used = selected ? usesOf(selected.id) : 0;
	const by = selected ? ((deck.value?.automations ?? []) as Automation[]).filter((a) => [...walk(a.actions)].some(calls(selected.id))) : [];
	return (
		<div class={`studio-split${selected ? " has-palette" : ""}`}>
			<div class="studio-list">
				<ul role="list">
					{items.map((s) => (
						<li key={s.id}>
							<button
								type="button"
								aria-current={s.id === selected?.id}
								class={`ext-row auto-row${s.id === selected?.id ? " on" : ""}`}
								onClick={() => {
									setPick(s.id);
									setAsking(false);
									setConfirm(false);
								}}>
								<Icon name="play" size={18} />
								<span class="auto-row-text">
									<span class="ext-name">{s.name || t("logic.untitled")}</span>
									<span class="auto-row-when">{t(s.actions.length === 1 ? "sequences.n_action" : "sequences.n_actions", { n: s.actions.length })}</span>
								</span>
							</button>
						</li>
					))}
				</ul>
				<button type="button" class="btn dashed" onClick={() => setAsking(true)}>
					<Icon name="plus" size={14} />
					{t("sequences.new_sequence")}
				</button>
				<button type="button" class="btn ghost" onClick={onTemplates}>
					<Icon name="sparkle" size={14} />
					{t("automate.start_from_a_template")}
				</button>
			</div>
			{!selected ? (
				start
			) : (
				<InMacro.Provider value={true}>
					<div class="flow" key={selected.id}>
						<header class="flow-head">
							<input
								class="auto-name"
								value={selected.name}
								aria-label={t("sequences.sequence_name")}
								onInput={(e) => replace({ ...selected, name: e.currentTarget.value })}
							/>
							<button
								type="button"
								class={`btn${confirm ? " danger" : " ghost"}`}
								aria-label={t("editor.delete")}
								title={t("editor.delete")}
								onClick={() => {
									if (!confirm) return setConfirm(true);
									save(items.filter((x) => x.id !== selected.id));
									setPick(undefined);
									setConfirm(false);
								}}>
								<Icon name="trash" size={14} />
								{confirm && t("editor.confirm")}
							</button>
						</header>
						{confirm && used > 0 && <span class="hint warn">{t("sequences.keys_that_call_it_will_show")}</span>}
						<div class="flow-steps">
							<Step icon="bolt" title={t("sequences.step_do")} hint={t("automate.sequence_hint")}>
								<ActionList actions={selected.actions} onChange={(actions) => replace({ ...selected, actions })} inSequence={selected.id} record={recorded === selected.id} />
							</Step>
							<Step
								icon="play"
								title={t("sequences.step_start")}
								hint={used ? t(used === 1 ? "sequences.used_once" : "sequences.used_n_times", { n: used }) : t("sequences.not_used_yet")}>
								{by.length > 0 && (
									<div class="chips">
										{by.map((a) => (
											<button type="button" key={a.id} class="chip" onClick={() => onOpen(a.id)}>
												<Icon name="bolt" size={14} />
												{a.name || t("logic.untitled")}
											</button>
										))}
									</div>
								)}
								<div class="kinds">
									{card("button", "grid", () => {
										addPreset({ type: "button", w: 2, h: 2, label: selected.name, icon: "play", actions: [{ do: "flow.call", sequence: selected.id }] });
										say(t("automate.added_to_page", { page: currentPage()?.name ?? "" }));
									})}
									{card("auto", "bolt", () => onAutomate([{ do: "flow.call", sequence: selected.id }]))}
								</div>
							</Step>
						</div>
					</div>
				</InMacro.Provider>
			)}
			{selected && (
				<aside class="studio-palette" aria-label={t("editor.add_an_action")}>
					<Palette onPick={(pick) => root.add?.(pick.id)} />
				</aside>
			)}
		</div>
	);
}

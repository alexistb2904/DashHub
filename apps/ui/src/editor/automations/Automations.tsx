import { signal } from "@preact/signals";
import type { ComponentChildren } from "preact";
import { useEffect, useRef, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { actionMeta, api, deck, say, type Action } from "../../core/store";
import { RemoteList } from "../fields/RemoteField";
import { ago, Duration } from "../fields/time";
import { InMacro, Near, nearOf, TemplateInput } from "../fields/variables";
import { CondList, UntilFields, untilConds, untilKind, type UntilKind } from "../logic/Conditions";
import { ActionList, root } from "../logic/Logic";
import { machineLabel, machineOf, myPc, onServer, pcName, pcOf } from "../machines";
import { mutate, uid } from "../model";
import { Palette } from "../logic/ActionPalette";
import { blocking, TEMPLATES, usesOf, type Template } from "./templates";
import {
	autoName,
	describe,
	freshTrigger,
	isReady,
	nextTime,
	Recap,
	startsOf,
	TriggerBox,
	TriggerCards,
	triggerIcon,
	visionSource,
	whenText,
	type Automation,
	type Card,
	type Repeat,
	type Tell,
	type Trigger,
} from "./Triggers";
import { Modal, Select, Switch } from "../ui";
import { VisionSourceContent } from "../vision/Vision";
import { describeVision, type VisionRole } from "../vision/VisionAutomation";

export type { Automation } from "./Triggers";
type Run = { id: string; name: string; at: number; ms: number; source: "trigger" | "manual"; errors: string[]; times?: number };
export type Activity = { runs: Run[]; running: string[] };

/** The guided creation: which automation it is about and the step on screen. Without an id, it asks what starts a new one. */
export const guide = signal<{ id?: string; step: number; vision?: boolean; actions?: Action[] } | null>(null);

function targetsOf(actions: unknown): string[] {
	const found = new Set<string>();
	const walk = (v: unknown) => {
		if (Array.isArray(v)) return v.forEach(walk);
		if (!v || typeof v !== "object") return;
		for (const [k, x] of Object.entries(v)) {
			const machine = k === "do" && typeof x === "string" ? machineOf(x) : "";
			if (machine && machine !== "server") found.add(machine);
			else if (k !== "do") walk(x);
		}
	};
	walk(actions);
	return [...found];
}

function Where({ a }: { a: Automation }) {
	const pcs = targetsOf(a.actions);
	if (!onServer() && !pcs.length) return null;
	return (
		<p class="flow-where">
			{onServer() ? (
				<span class="chip">
					<Icon name="cloud" size={14} />
					{t("automate.source_server")}
				</span>
			) : (
				<span class="chip">
					<Icon name="computer" size={14} />
					{t("automate.source_pc")}
				</span>
			)}
			<Icon name="chevron-right" size={14} />
			{(pcs.length ? pcs : [""]).map((id) => {
				const pc = id ? pcOf(id) : undefined;
				return id ? (
					<span key={id} class={`chip${pc?.online ? "" : " off"}`}>
						<Icon name="computer" size={14} />
						{machineLabel(id)}
						<span class="chip-sub">{t(pc?.online ? "automate.target_online" : "automate.target_offline")}</span>
					</span>
				) : (
					<span key="server" class="chip">
						<Icon name="cloud" size={14} />
						{t("automate.target_server")}
					</span>
				);
			})}
		</p>
	);
}

const VISION_RUN_TEXT: Record<string, string> = {
	vision_reconfigure: "vision.run_vision_reconfigure",
	vision_read_unavailable: "vision.run_vision_read_unavailable",
	vision_too_many_conditions: "vision.run_vision_too_many_conditions",
	input_unavailable: "automate.run_input_unavailable",
	conditions: "vision.run_conditions",
	busy: "vision.run_busy",
};
const runError = (error: string) => (VISION_RUN_TEXT[error] ? t(VISION_RUN_TEXT[error]) : error);

export const list = (): Automation[] => (deck.value?.automations as Automation[]) ?? [];
export const save = (next: Automation[]) => mutate((d) => (d.automations = next));

/** Adds a paused automation that starts with `trigger`, and gives its id. */
export function begin(trigger: Trigger, actions: Action[] = []) {
	const a: Automation = { id: uid(), name: "", enabled: false, trigger, actions };
	save([...list(), { ...a, name: autoName(a) }]);
	return a.id;
}

export function Step({ icon, title, hint, children, aside }: { icon: string; title: string; hint?: string; children: ComponentChildren; aside?: ComponentChildren }) {
	return (
		<section class="flow-step">
			<span class="flow-dot" aria-hidden="true">
				<Icon name={icon} size={16} />
			</span>
			<div class="flow-card">
				<header class="flow-card-head">
					<h3>{title}</h3>
					{aside}
				</header>
				{hint && <p class="flow-hint">{hint}</p>}
				{children}
			</div>
		</section>
	);
}

type Edit = (a: Automation) => void;

function useVision(a: Automation, onChange: Edit, first?: VisionRole) {
	const [edit, setEdit] = useState<{ role: VisionRole; index?: number } | undefined>(first && { role: first });
	const modal = edit && (
		<Modal wide title={t(edit.role === "trigger" ? "vision.source_trigger_title" : "vision.source_condition_title")} onClose={() => setEdit(undefined)}>
			<div class="vision-automation-modal">
				<VisionSourceContent
					id={a.id}
					role={edit.role}
					initial={edit.role === "trigger" ? visionSource(a.trigger) : a.only?.conds[edit.index ?? -1]?.vision}
					onSave={(probe) => {
						if (edit.role === "trigger") {
							onChange({ ...a, enabled: false, review: true, trigger: probe });
						} else {
							const conds = (a.only?.conds ?? []).map(({ link: _, ...c }) => c);
							const index = edit.index ?? conds.length;
							conds[index] = { path: "", op: "true", vision: probe };
							onChange({ ...a, enabled: false, review: true, only: { conds, join: a.only?.join ?? "and" } });
						}
						setEdit(undefined);
						say(t("vision.source_added_paused"));
					}}
				/>
			</div>
		</Modal>
	);
	return { open: setEdit, modal };
}
type Vision = ReturnType<typeof useVision>;

function WhenStep({ a, onChange, vision }: { a: Automation; onChange: Edit; vision: Vision }) {
	const [adding, setAdding] = useState(false);
	const also = a.also ?? [];
	const setAlso = (next: typeof also) => onChange({ ...a, also: next.length ? next : undefined });
	return (
		<Step icon={triggerIcon(a.trigger)} title={t("automate.step_when")}>
			<TriggerBox tr={a.trigger} vision={!onServer()} onChange={(trigger) => onChange({ ...a, trigger })} onVision={() => vision.open({ role: "trigger" })} />
			{also.map((tr, i) => (
				<div key={i} class="trigger-also">
					<span class="cond-join or static">{t("logic.or")}</span>
					<TriggerBox tr={tr} onChange={(next) => setAlso(also.map((x, k) => (k === i ? next : x)))} onRemove={() => setAlso(also.filter((_, k) => k !== i))} />
				</div>
			))}
			{adding ? (
				<div class="trigger-also">
					<span class="cond-join or static">{t("logic.or")}</span>
					<TriggerCards
						onPick={(card) => {
							setAlso([...also, freshTrigger(card)]);
							setAdding(false);
						}}
					/>
					<button type="button" class="btn small ghost" onClick={() => setAdding(false)}>
						{t("profiles.cancel")}
					</button>
				</div>
			) : (
				<button type="button" class="btn dashed small trigger-add" onClick={() => setAdding(true)}>
					<Icon name="plus" size={14} />
					{t("automate.another_trigger")}
				</button>
			)}
		</Step>
	);
}

function LimitStep({ a, onChange, vision }: { a: Automation; onChange: Edit; vision: Vision }) {
	return (
		<Step
			icon="funnel"
			title={t("automate.step_only_if")}
			hint={a.only?.conds?.length ? undefined : t("automate.only_if_hint")}
			aside={
				a.only?.conds?.length ? (
					<button
						type="button"
						class="mini"
						aria-label={t("automate.remove_the_filter")}
						title={t("automate.remove_the_filter")}
						onClick={() => onChange({ ...a, only: undefined })}>
						<Icon name="x" size={14} />
					</button>
				) : undefined
			}>
			<CondList
				optional
				conds={a.only?.conds ?? []}
				join={a.only?.join}
				onChange={(conds, join) => onChange({ ...a, only: conds.length ? { conds, join } : undefined })}
				onVision={onServer() ? undefined : () => vision.open({ role: "condition" })}
				onEditVision={(index) => (
					<button type="button" class="btn" onClick={() => vision.open({ role: "condition", index })}>
						<Icon name="eye" size={14} />
						{describeVision(a.only?.conds[index].vision)}
						<Icon name="chevron-right" size={14} />
					</button>
				)}
			/>
		</Step>
	);
}

const DoStep = ({ a, onChange }: { a: Automation; onChange: Edit }) => (
	<Step icon="bolt" title={t("automate.step_then")}>
		<ActionList actions={a.actions} onChange={(actions) => onChange({ ...a, actions })} />
	</Step>
);

type Mode = "once" | "again" | "held" | UntilKind;
const MODES: { id: Mode; icon: string }[] = [
	{ id: "once", icon: "check" },
	{ id: "again", icon: "repeat" },
	{ id: "held", icon: "keyboard" },
	{ id: "times", icon: "list" },
	{ id: "for", icon: "timer" },
	{ id: "cond", icon: "branch" },
];

function RepeatStep({ a, onChange }: { a: Automation; onChange: Edit }) {
	const r = a.repeat;
	const mode: Mode = !r ? "once" : r.mode === "until" ? untilKind(r.conds) : r.mode;
	const pressed = startsOf(a).some((tr) => tr.kind === "keys" || tr.kind === "click");
	const set = (next?: Repeat) => onChange({ ...a, repeat: next });
	const pick = (m: Mode) => {
		if (m === mode) return;
		const pause = r?.pause ?? 1;
		if (m === "once") set(undefined);
		else if (m === "again" || m === "held") set({ mode: m, pause });
		else set({ mode: "until", pause, conds: untilConds(m), join: "and" });
	};
	return (
		<Step icon="repeat" title={t("automate.step_repeat")}>
			<div class="kinds modes" role="radiogroup" aria-label={t("automate.step_repeat")}>
				{MODES.filter((m) => m.id !== "held" || pressed || mode === "held").map((m) => (
					<button
						type="button"
						key={m.id}
						role="radio"
						data-mode={m.id}
						aria-checked={mode === m.id}
						class={`kind${mode === m.id ? " on" : ""}`}
						onClick={() => pick(m.id)}>
						<Icon name={m.icon} size={16} />
						<span class="kind-name">{t(`automate.repeat_${m.id}`)}</span>
					</button>
				))}
			</div>
			{r?.mode === "until" && (
				<UntilFields key={mode} conds={r.conds ?? []} join={r.join} onChange={(conds, join) => set({ ...r, conds: conds.length ? conds : untilConds("cond"), join })} />
			)}
			{r && (
				<>
					<div class="act-inline">
						<span>{t("automate.repeat_pause")}</span>
						<Duration value={r.pause ?? 0} max={3600} label={t("automate.repeat_pause")} onChange={(pause) => set({ ...r, pause })} />
					</div>
					<span class="hint">{t(mode === "held" ? "automate.repeat_held_hint" : "automate.repeat_stop_hint")}</span>
				</>
			)}
		</Step>
	);
}

function TellFields({ a, onChange }: { a: Automation; onChange: Edit }) {
	const tell = a.tell ?? {};
	const set = (p: Partial<Tell>) => {
		const next = { ...tell, ...p };
		onChange({ ...a, tell: next.screens || next.pc ? next : undefined });
	};
	const places = actionMeta.value.get("flow.desktop_message")?.fields.find((f) => f.key === "position")?.choices ?? [];
	return (
		<div class="tell">
			<div class="field inline">
				<span class="label">{t("automate.tell_screens")}</span>
				<Switch checked={!!tell.screens} label={t("automate.tell_screens")} onChange={(screens) => set({ screens })} />
			</div>
			{tell.screens && (
				<>
					<RemoteList
						field={{ key: "ips", label: t("automate.tell_screens"), kind: "remote", url: "/api/admin/screens" }}
						value={tell.ips ?? []}
						values={{}}
						set={(ips) => set({ ips })}
					/>
					{!tell.ips?.length && <span class="hint">{t("automate.tell_every_screen")}</span>}
				</>
			)}
			{!onServer() && (
				<div class="field inline">
					<span class="label">{t("automate.tell_pc")}</span>
					<Switch checked={!!tell.pc} label={t("automate.tell_pc")} onChange={(on) => set({ pc: on ? "toast" : "" })} />
				</div>
			)}
			{tell.pc && (
				<Select
					value={tell.pc}
					label={t("automate.tell_pc")}
					options={[
						{ value: "toast", label: t("automate.tell_toast"), icon: "bell" },
						...places.map(([value, label]) => ({ value: String(value), label, icon: "window", group: t("automate.tell_message") })),
					]}
					onChange={(pc) => set({ pc })}
				/>
			)}
			{(tell.screens || tell.pc) && <TemplateInput value={tell.text ?? ""} label={t("automate.tell_text")} set={(text) => set({ text: text || undefined })} />}
		</div>
	);
}

const OptionsStep = ({ a, onChange }: { a: Automation; onChange: Edit }) => (
	<Step icon="settings" title={t("automate.step_options")}>
		<TellFields a={a} onChange={onChange} />
		<div class="act-inline">
			<span>{t("automate.at_most_once_every")}</span>
			<Duration value={a.cooldown ?? 0} label={t("automate.at_most_once_every")} onChange={(cooldown) => onChange({ ...a, cooldown: cooldown || undefined })} />
		</div>
		<span class="hint">{t("automate.options_hint")}</span>
	</Step>
);

function RunButton({ a, run, onRan }: { a: Automation; run: boolean; onRan: () => void }) {
	const start = async () => {
		const out = await api("POST", `/api/admin/automation/${a.id}/run`).catch((e) => ({ errors: [e.message] }));
		const error = out.errors?.[0];
		const mine = myPc();
		const ran = out.started
			? t("automate.loop_started")
			: onServer()
				? t("automate.ran_by_server")
				: mine
					? t("automate.ran_on_name", { name: pcName(mine) })
					: t("automate.ran_on_the_pc");
		say(error ? runError(error) : VISION_RUN_TEXT[out.skipped] ? t(VISION_RUN_TEXT[out.skipped]) : ran);
		onRan();
	};
	const stop = () => api("POST", `/api/admin/automation/${a.id}/stop`).then(onRan, (e) => say(e.message));
	return (
		<button type="button" class="btn" onClick={() => void (run ? stop() : start())}>
			<Icon name={run ? "stop" : "play"} size={14} />
			{t(run ? "automate.stop" : "automate.run_now")}
		</button>
	);
}

function Flow({
	a,
	run,
	last,
	onChange,
	onRemove,
	onDuplicate,
	onRan,
}: {
	a: Automation;
	run: boolean;
	last?: Run;
	onChange: Edit;
	onRemove: () => void;
	onDuplicate: () => void;
	onRan: () => void;
}) {
	const [confirm, setConfirm] = useState(false);
	const vision = useVision(a, onChange);
	const next = a.enabled ? nextTime(a) : undefined;
	return (
		<div class="flow">
			<header class="flow-head">
				<input class="auto-name" value={a.name} aria-label={t("logic.automation_name")} onInput={(e) => onChange({ ...a, name: e.currentTarget.value })} />
				<Switch checked={a.enabled} label={t("logic.automation_on")} onChange={(enabled) => onChange({ ...a, enabled, review: enabled ? undefined : a.review })} />
			</header>
			<div class="flow-bar">
				<p class="flow-status">
					{run ? (
						<>
							<span class="dot live" />
							{t("automate.running_now")}
						</>
					) : !a.enabled ? (
						<>
							<span class="dot" />
							{a.review ? t("automate.check_then_turn_on") : t("logic.paused_it_wont_run_on_its")}
						</>
					) : (
						<>
							<span class="dot on" />
							{next ? t("automate.next_run", { when: whenText(next) }) : t("automate.listening")}
						</>
					)}
					{last && (
						<span class={`flow-last${last.errors.length ? " bad" : ""}`}>
							{t(last.errors.length ? "automate.last_run_failed" : "automate.last_run_ok", { when: ago(last.at) })}
						</span>
					)}
				</p>
				<RunButton a={a} run={run} onRan={onRan} />
				<button type="button" class="mini" aria-label={t("editor.duplicate")} title={t("editor.duplicate")} onClick={onDuplicate}>
					<Icon name="copy" size={16} />
				</button>
				<DeleteButton sure={confirm} onClick={() => (confirm ? onRemove() : setConfirm(true))} onBlur={() => setConfirm(false)} />
			</div>
			{last?.errors.length ? <p class="flow-error">{runError(last.errors[0])}</p> : null}
			<Where a={a} />
			<div class="flow-steps">
				<WhenStep a={a} onChange={onChange} vision={vision} />
				<LimitStep a={a} onChange={onChange} vision={vision} />
				<DoStep a={a} onChange={onChange} />
				<RepeatStep a={a} onChange={onChange} />
				<OptionsStep a={a} onChange={onChange} />
			</div>
			{vision.modal}
		</div>
	);
}

const STEPS = ["when", "do", "finish"] as const;

function Guide({
	a,
	run,
	step,
	onStep,
	onChange,
	onRan,
	onClose,
}: {
	a: Automation;
	run: boolean;
	step: number;
	onStep: (step: number) => void;
	onChange: Edit;
	onRan: () => void;
	onClose: () => void;
}) {
	// The name follows what the automation does, until the owner types one.
	const change: Edit = (next) => onChange(next.name === a.name && (!a.name || a.name === autoName(a)) ? { ...next, name: autoName(next) } : next);
	const vision = useVision(a, change, guide.peek()?.vision ? "trigger" : undefined);
	const title = useRef<HTMLHeadingElement>(null);
	useEffect(() => title.current?.focus(), [step]);
	const missing = !startsOf(a).every(isReady) ? 1 : !a.actions.length ? 2 : 0;
	const name = STEPS[step - 1];
	return (
		<div class="flow guide" key={step}>
			<ol class="guide-steps">
				{STEPS.map((s, i) => (
					<li key={s}>
						<button
							type="button"
							aria-current={i + 1 === step ? "step" : undefined}
							class={i + 1 < step && missing !== i + 1 ? "done" : ""}
							onClick={() => onStep(i + 1)}>
							<span class="guide-n">{i + 1 < step && missing !== i + 1 ? <Icon name="check" size={14} /> : i + 1}</span>
							{t(`automate.guide_${s}`)}
						</button>
					</li>
				))}
			</ol>
			<h2 ref={title} tabIndex={-1}>
				{t(`automate.guide_${name}_title`)}
			</h2>
			<Recap a={a} />
			<div class="flow-steps">
				{step === 1 && (
					<>
						<WhenStep a={a} onChange={change} vision={vision} />
						<LimitStep a={a} onChange={change} vision={vision} />
					</>
				)}
				{step === 2 && (
					<>
						<DoStep a={a} onChange={change} />
						<RepeatStep a={a} onChange={change} />
					</>
				)}
				{step === 3 && (
					<>
						<Step icon="edit" title={t("automate.guide_name")}>
							<input
								class="auto-name"
								value={a.name}
								placeholder={autoName(a)}
								aria-label={t("logic.automation_name")}
								onInput={(e) => change({ ...a, name: e.currentTarget.value })}
							/>
							<Where a={a} />
							<div class="row">
								<RunButton a={a} run={run} onRan={onRan} />
							</div>
						</Step>
						<Step icon="bell" title={t("automate.guide_tell")} hint={t("automate.guide_tell_hint")}>
							<TellFields a={a} onChange={change} />
						</Step>
					</>
				)}
			</div>
			{step === 3 && missing > 0 && (
				<p class="hint warn" role="status">
					{t(missing === 1 ? "automate.guide_no_trigger" : "automate.guide_no_action")}
				</p>
			)}
			<footer class="guide-foot">
				{step > 1 && (
					<button type="button" class="btn" onClick={() => onStep(step - 1)}>
						<Icon name="chevron-left" size={14} />
						{t("automate.guide_back")}
					</button>
				)}
				<button type="button" class="btn ghost" onClick={onClose}>
					{t("automate.guide_all")}
				</button>
				{step < 3 ? (
					<button type="button" class="btn primary" onClick={() => onStep(step + 1)}>
						{t("automate.guide_next")}
						<Icon name="chevron-right" size={14} />
					</button>
				) : missing ? (
					<button type="button" class="btn primary" onClick={() => onStep(missing)}>
						{t("automate.guide_fix")}
					</button>
				) : (
					<button
						type="button"
						class="btn primary guide-on"
						onClick={() => {
							onChange({ ...a, name: a.name || autoName(a), enabled: true, review: undefined });
							onClose();
							say(t("automate.guide_is_on"));
						}}>
						<Icon name="power" size={14} />
						{t("automate.guide_turn_on")}
					</button>
				)}
			</footer>
			{vision.modal}
		</div>
	);
}

const IDEAS = ["micshortcut", "autoclick", "break", "night", "wheelpause", "sunset"];

function Start({ onPick, onTemplate, onTemplates, onClose }: { onPick: (card: Card) => void; onTemplate: (tpl: Template) => void; onTemplates: () => void; onClose?: () => void }) {
	const ideas = TEMPLATES.filter((x) => IDEAS.includes(x.id) && !blocking(usesOf(x)).length).slice(0, 4);
	return (
		<div class="studio-page start">
			<header class="studio-page-head">
				<div>
					<h2>{t("automate.start_title")}</h2>
					<p>{t(onServer() ? "automate.automations_intro_server" : "automate.start_intro")}</p>
				</div>
				{onClose && (
					<button type="button" class="btn ghost" onClick={onClose}>
						{t("profiles.cancel")}
					</button>
				)}
			</header>
			<TriggerCards vision={!onServer()} onPick={onPick} />
			<section class="start-ideas">
				<h4>{t("automate.start_ideas")}</h4>
				<div class="chips">
					{ideas.map((tpl) => (
						<button type="button" key={tpl.id} class="chip" onClick={() => onTemplate(tpl)}>
							<Icon name={tpl.icon} size={14} />
							{tplName(tpl)}
						</button>
					))}
					<button type="button" class="chip" onClick={onTemplates}>
						<Icon name="sparkle" size={14} />
						{t("automate.show_all_templates")}
					</button>
				</div>
			</section>
		</div>
	);
}

export function AutomationsTab({
	activity,
	reload,
	pick,
	setPick,
	onTemplate,
	onTemplates,
}: {
	activity: Activity;
	reload: () => void;
	pick?: string;
	setPick: (id?: string) => void;
	onTemplate: (tpl: Template) => void;
	onTemplates: () => void;
}) {
	const items = list();
	const g = guide.value;
	const starting = !items.length || (g && !g.id);
	const selected = starting ? undefined : (items.find((a) => a.id === (g?.id ?? pick)) ?? items[0]);
	const guided = selected && g?.id === selected.id ? g : undefined;
	const lastOf = (id: string) => activity.runs.find((r) => r.id === id);
	const replace = (a: Automation) => save(items.map((x) => (x.id === a.id ? a : x)));
	const open = (id?: string) => {
		guide.value = null;
		setPick(id);
	};
	const create = (card: Card) => {
		const id = begin(freshTrigger(card), g?.actions);
		setPick(id);
		guide.value = { id, step: 1, vision: card === "vision" };
	};
	const copy = (base: Automation) => {
		if (base.trigger.kind === "vision" || base.only?.conds.some((c) => c.vision)) return say(t("vision.duplicate_reconfigure"));
		const a = { ...structuredClone(base), id: uid(), name: t("logic.name_copy", { name: base.name }) };
		save([...items, a]);
		setPick(a.id);
	};
	const start = <Start onPick={create} onTemplate={onTemplate} onTemplates={onTemplates} onClose={items.length ? () => open(pick) : undefined} />;
	if (!items.length) return start;
	return (
		<div class={`studio-split${selected && !guided ? " has-palette" : ""}`}>
			<div class="studio-list">
				<ul role="list">
					{items.map((a) => {
						const last = lastOf(a.id);
						const status = activity.running.includes(a.id) ? "live" : !a.enabled ? "" : last?.errors.length ? "bad" : "on";
						return (
							<li key={a.id}>
								<button
									type="button"
									aria-current={a.id === selected?.id}
									class={`ext-row auto-row${a.id === selected?.id ? " on" : ""}${a.enabled ? "" : " off"}`}
									onClick={() => open(a.id)}>
									<Icon name={triggerIcon(a.trigger)} size={18} />
									<span class="auto-row-text">
										<span class="ext-name">{a.name || autoName(a)}</span>
										<span class="auto-row-when">{a.enabled ? describe(a) : t("logic.paused")}</span>
									</span>
									<span class={`dot ${status}`} title={last ? ago(last.at) : undefined} />
								</button>
							</li>
						);
					})}
				</ul>
				<button type="button" class="btn dashed" onClick={() => (guide.value = { step: 0 })}>
					<Icon name="plus" size={14} />
					{t("logic.new_automation")}
				</button>
				<button type="button" class="btn ghost" onClick={onTemplates}>
					<Icon name="sparkle" size={14} />
					{t("automate.start_from_a_template")}
				</button>
			</div>
			<InMacro.Provider value={true}>
				<Near.Provider value={nearOf(selected)}>
					{!selected ? (
						start
					) : guided ? (
						<Guide
							key={selected.id}
							a={selected}
							run={activity.running.includes(selected.id)}
							step={guided.step}
							onStep={(step) => (guide.value = { id: selected.id, step })}
							onChange={replace}
							onRan={reload}
							onClose={() => open(selected.id)}
						/>
					) : (
						<Flow
							key={selected.id}
							a={selected}
							run={activity.running.includes(selected.id)}
							last={lastOf(selected.id)}
							onChange={replace}
							onRan={reload}
							onDuplicate={() => copy(selected)}
							onRemove={() => {
								save(items.filter((x) => x.id !== selected.id));
								setPick(undefined);
							}}
						/>
					)}
				</Near.Provider>
			</InMacro.Provider>
			{selected && !guided && (
				<aside class="studio-palette" aria-label={t("editor.add_an_action")}>
					<Palette onPick={(pick) => root.add?.(pick.id)} />
				</aside>
			)}
		</div>
	);
}

/** The first click asks, the second one deletes. */
export function DeleteButton({ sure, onClick, onBlur }: { sure: boolean; onClick: () => void; onBlur?: () => void }) {
	return (
		<button type="button" class={`btn${sure ? " danger" : " ghost"}`} aria-label={t("editor.delete")} title={t("editor.delete")} onClick={onClick} onBlur={onBlur}>
			<Icon name="trash" size={14} />
			{sure && t("editor.confirm")}
		</button>
	);
}

export function Empty({ icon, title, text, children }: { icon: string; title: string; text: string; children?: ComponentChildren }) {
	return (
		<div class="studio-empty">
			<span class="es-icon">
				<Icon name={icon} size={26} />
			</span>
			<h3>{title}</h3>
			<p>{text}</p>
			<div class="row">{children}</div>
		</div>
	);
}

export const tplName = (tpl: Template) => t(`automate.tpl_${tpl.id}`);

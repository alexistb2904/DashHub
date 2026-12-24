import type { ComponentChildren } from "preact";
import { useEffect, useState } from "preact/hooks";
import { locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { api, appearance, deck, editingServer, say, state, type Action, type PluginInfo, type Sequence } from "../core/store";
import { Apis } from "./Apis";
import { studioJump } from "./CommandPalette";
import { zone } from "./drag";
import { ago, DayChips, KeysField, TimeSelect, VariableSelect, varLabel } from "./Fields";
import { ActionList, CondList, condsText, root, type Cond } from "./Logic";
import { loadServerActions, machineLabel, machineOf, myPc, onServer, pcName, pcOf, serverZone } from "./machines";
import { dialog, mutate, saving, tilesOf, uid } from "./model";
import { Palette, type PaletteItem } from "./Palette";
import { ProfilesBody } from "./Profiles";
import { Sequences } from "./Sequences";
import { blocking, CATEGORIES, TEMPLATES, usesOf, type Category, type Template } from "./templates";
import { Modal, Select, Switch, Toast } from "./ui";
import { VisionSourceContent } from "./Vision";
import { describeVision, type VisionRole, type VisionSource } from "./VisionAutomation";
import { Webhooks } from "./Webhooks";
import { WidgetSetup } from "./WidgetSetup";

type Kind = "time" | "interval" | "when" | "change" | "timer" | "keys" | "click" | "start" | "vision";
type Trigger = {
	kind: Kind;
	at?: string;
	days?: number[];
	every?: number;
	conds?: Cond[];
	join?: "and" | "or";
	hold?: number;
	path?: string;
	timer?: string;
	keys?: string;
	button?: string;
	count?: number;
} & Partial<Omit<VisionSource, "kind">>;
export type Automation = {
	id: string;
	name: string;
	enabled: boolean;
	trigger: Trigger;
	actions: Action[];
	only?: { conds: Cond[]; join?: "and" | "or" };
	cooldown?: number;
	review?: boolean;
};
type Run = { id: string; name: string; at: number; ms: number; source: "trigger" | "manual"; errors: string[] };
export type Activity = { runs: Run[]; running: string[] };
type Tab = "automations" | "sequences" | "apis" | "webhooks" | "profiles" | "templates" | "history";

export const studioStart: { tab: Tab } = { tab: "automations" };

const KINDS: { kind: Kind; icon: string; name: string; hint: string }[] = [
	{ kind: "time", icon: "clock", name: "automate.kind_time", hint: "automate.kind_time_hint" },
	{ kind: "interval", icon: "timer", name: "automate.kind_interval", hint: "automate.kind_interval_hint" },
	{ kind: "when", icon: "branch", name: "automate.kind_when", hint: "automate.kind_when_hint" },
	{ kind: "change", icon: "pulse", name: "automate.kind_change", hint: "automate.kind_change_hint" },
	{ kind: "timer", icon: "bell", name: "automate.kind_timer", hint: "automate.kind_timer_hint" },
	{ kind: "keys", icon: "keyboard", name: "automate.kind_keys", hint: "automate.kind_keys_hint" },
	{ kind: "click", icon: "mouse", name: "automate.kind_click", hint: "automate.kind_click_hint" },
	{ kind: "vision", icon: "eye", name: "vision.automation_trigger", hint: "vision.pick_trigger_hint" },
	{ kind: "start", icon: "power", name: "automate.kind_start", hint: "automate.kind_start_hint" },
];
const BUTTONS = ["left", "right", "middle", "back", "forward"];
// The order browsers number them in, which is what the detect button reads.
const BY_BROWSER = ["left", "middle", "right", "back", "forward"];
const buttonName = (b: string) => (BUTTONS.includes(b) ? t(`automate.click_${b}`) : t("automate.click_button", { n: b.replace(/\D/g, "") }));
const buttonOptions = () =>
	[...BUTTONS, ...(appearance.value?.os === "Windows" ? [] : Array.from({ length: 11 }, (_, i) => `button${i + 6}`))].map((b) => ({ value: b, label: buttonName(b) }));
const HELD = ["ctrl", "shift", "alt", /Mac/.test(navigator.platform) ? "cmd" : "win"];
const heldOf = (tr: Trigger) => (tr.keys ?? "").split("+").filter((k) => HELD.includes(k));
const pressText = (tr: Trigger) =>
	[...(tr.kind === "click" ? [...heldOf(tr), buttonName(tr.button ?? "middle")] : (tr.keys ?? "").split("+").filter(Boolean))].join(" + ") +
	((tr.count ?? 1) > 1 ? ` × ${tr.count}` : "");
const withKind = (tr: Trigger, kind: Kind): Partial<Trigger> => ({
	kind,
	...(kind === "interval" && !tr.every ? { every: 30 } : {}),
	...(kind === "click" && tr.kind !== "click" ? { button: "middle", count: 3, keys: "" } : {}),
	...(kind === "keys" && tr.kind !== "keys" ? { count: 1, keys: "" } : {}),
});
const triggerItems = (): PaletteItem[] =>
	kindsHere()
		.filter((k) => k.kind !== "vision")
		.map((k) => ({ id: k.kind, label: t(k.name), icon: k.icon, kind: "trigger" }));
// A server has no keyboard, mouse or screen of its own: those triggers belong to a PC.
const SESSION_KINDS: Kind[] = ["keys", "click", "vision"];
const kindsHere = () => (onServer() ? KINDS.filter((k) => !SESSION_KINDS.includes(k.kind)) : KINDS);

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

const kindIcon = (k: Kind) => KINDS.find((x) => x.kind === k)?.icon ?? "bolt";
const visionSource = (tr: Trigger) => (tr.kind === "vision" && tr.spec && tr.comparison && tr.aspect ? (tr as VisionSource) : undefined);

const VISION_RUN_TEXT: Record<string, string> = {
	vision_reconfigure: "vision.run_vision_reconfigure",
	vision_read_unavailable: "vision.run_vision_read_unavailable",
	vision_too_many_conditions: "vision.run_vision_too_many_conditions",
	input_unavailable: "automate.run_input_unavailable",
	conditions: "vision.run_conditions",
	busy: "vision.run_busy",
};
const runError = (error: string) => (VISION_RUN_TEXT[error] ? t(VISION_RUN_TEXT[error]) : error);

const dayName = (d: number, style: "long" | "narrow") => new Date(2026, 0, 4 + d).toLocaleDateString(locale(), { weekday: style });
const timerWidgets = () =>
	(deck.value?.pages ?? []).flatMap((p) =>
		tilesOf(p)
			.filter((w) => w.type === "timer" && w.mode !== "up")
			.map((w) => ({ value: w.id, label: `${w.label || t("hub.timer")} · ${p.name}` }))
	);
const list = (): Automation[] => (deck.value?.automations as Automation[]) ?? [];
const save = (next: Automation[]) => mutate((d) => (d.automations = next));

function nextTime(tr: Trigger): Date | null {
	const m = /^(\d{1,2}):(\d{2})$/.exec(tr.at ?? "");
	if (!m) return null;
	const now = new Date();
	for (let i = 0; i < 8; i++) {
		const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() + i, +m[1], +m[2]);
		if (d > now && (!tr.days?.length || tr.days.includes(d.getDay() || 7))) return d;
	}
	return null;
}

function describe(a: Automation): string {
	const tr = a.trigger;
	if (tr.kind === "start") return t("logic.when_dashhub_starts");
	if (tr.kind === "vision") return describeVision(visionSource(tr));
	if (tr.kind === "keys" || tr.kind === "click") return pressText(tr) || t("editor.no_key_yet");
	if (tr.kind === "interval") return t("automate.every_n_minutes", { n: tr.every ?? 15 });
	if (tr.kind === "timer")
		return tr.timer ? t("automate.when_name_ends", { name: timerWidgets().find((o) => o.value === tr.timer)?.label ?? tr.timer }) : t("automate.when_any_timer_ends");
	if (tr.kind === "change") return tr.path ? t("automate.when_path_changes", { path: varLabel(tr.path) }) : t("automate.pick_a_value");
	if (tr.kind === "when") {
		return condsText(tr.conds ?? [], tr.join) || t("logic.condition_to_pick_2");
	}
	const days = tr.days?.length && tr.days.length < 7 ? tr.days.map((d) => dayName(d, "long")).join(", ") : t("logic.every_day");
	return t("logic.at_time_days", { time: tr.at || "--:--", days });
}

function useActivity() {
	const [activity, setActivity] = useState<Activity>({ runs: [], running: [] });
	const load = () =>
		api<Activity>("GET", "/api/admin/automations/activity")
			.then(setActivity)
			.catch(() => {});
	useEffect(() => {
		void load();
		const id = setInterval(() => {
			if (!document.hidden) void load();
		}, 3000);
		return () => clearInterval(id);
	}, []);
	return { activity, reload: load };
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

function ButtonField({ value, set }: { value: string; set: (button: string) => void }) {
	const [listening, setListening] = useState(false);
	useEffect(() => {
		if (!listening) return;
		const quiet = (e: Event) => {
			e.preventDefault();
			e.stopPropagation();
		};
		const down = (e: MouseEvent) => {
			quiet(e);
			if (BY_BROWSER[e.button]) set(BY_BROWSER[e.button]);
		};
		// Listening ends after the release, so a side button does not also go back a page.
		const up = (e: Event) => {
			quiet(e);
			setTimeout(() => setListening(false));
		};
		const others = ["click", "auxclick", "contextmenu"];
		window.addEventListener("mousedown", down, true);
		window.addEventListener("mouseup", up, true);
		others.forEach((name) => window.addEventListener(name, quiet, true));
		return () => {
			window.removeEventListener("mousedown", down, true);
			window.removeEventListener("mouseup", up, true);
			others.forEach((name) => window.removeEventListener(name, quiet, true));
		};
	}, [listening]);
	return (
		<div class="act-inline">
			<Select value={value} options={buttonOptions()} onChange={set} />
			<button type="button" class={`btn${listening ? " primary" : ""}`} aria-pressed={listening} onClick={() => setListening(true)}>
				<Icon name="mouse" size={14} />
				{t(listening ? "automate.press_the_button" : "automate.detect_the_button")}
			</button>
		</div>
	);
}

function clockHint() {
	if (!onServer()) return t("logic.the_pcs_time_24_hour_clock");
	if (editingServer) loadServerActions();
	const clock = editingServer ? (serverZone.value ?? undefined) : (state.value.clock as { zone?: string; utc?: string } | undefined);
	const zone = [clock?.zone, clock?.utc].filter((x, i, all) => x && all.indexOf(x) === i).join(", ");
	return zone ? t("automate.server_time_zone", { zone }) : t("automate.server_time");
}

function TriggerStep({ tr, onChange, onVision }: { tr: Trigger; onChange: (p: Partial<Trigger>) => void; onVision: () => void }) {
	const [changing, setChanging] = useState(false);
	const kinds = kindsHere();
	const shown = changing || !kinds.some((k) => k.kind === tr.kind) ? kinds : kinds.filter((k) => k.kind === tr.kind);
	return (
		<Step
			icon={kindIcon(tr.kind)}
			title={t("automate.step_when")}
			aside={
				changing ? undefined : (
					<button type="button" class="btn small ghost" aria-expanded={false} onClick={() => setChanging(true)}>
						<Icon name="refresh" size={14} />
						{t("automate.change_trigger")}
					</button>
				)
			}>
			<div
				class={`kinds${shown.length === 1 ? " one" : ""}`}
				role="radiogroup"
				aria-label={t("logic.trigger")}
				ref={zone({
					accepts: (c) => c.kind === "trigger",
					drop: (c) => {
						if (c.kind === "trigger") onChange(withKind(tr, c.id as Kind));
					},
				})}>
				{shown.map(({ kind, icon, name, hint }) => (
					<button
						type="button"
						key={kind}
						role="radio"
						aria-checked={tr.kind === kind}
						class={`kind choice${tr.kind === kind ? " on" : ""}`}
						onClick={() => {
							setChanging(false);
							if (kind === "vision") onVision();
							else onChange(withKind(tr, kind));
						}}>
						<Icon name={icon} size={18} />
						<span class="kind-name">{t(name)}</span>
						<span class="kind-hint">{t(onServer() && kind === "start" ? "automate.kind_start_hint_server" : hint)}</span>
					</button>
				))}
			</div>
			{tr.kind === "vision" && (
				<button type="button" class="btn" onClick={onVision}>
					<Icon name="eye" size={16} />
					{describeVision(visionSource(tr))}
					<Icon name="chevron-right" size={14} />
				</button>
			)}
			{tr.kind === "time" && (
				<div class="auto-time">
					<div class="field">
						<span class="label">{t("logic.time")}</span>
						<TimeSelect value={tr.at ?? ""} label={t("logic.time")} onChange={(at) => onChange({ at })} />
					</div>
					<div class="field">
						<span class="label">{t("logic.days")}</span>
						<DayChips days={tr.days} onChange={(days) => onChange({ days })} />
						<span class="hint">{clockHint()}</span>
					</div>
				</div>
			)}
			{tr.kind === "interval" && (
				<label class="act-inline">
					<span>{t("automate.every")}</span>
					<input
						type="number"
						min={1}
						max={1440}
						value={tr.every ?? 30}
						aria-label={t("automate.minutes")}
						onInput={(e) => onChange({ every: Math.min(1440, Math.max(1, Number(e.currentTarget.value) || 1)) })}
					/>
					<span>{t("automate.minutes")}</span>
				</label>
			)}
			{tr.kind === "when" && (
				<>
					<CondList conds={tr.conds?.length ? tr.conds : [{ path: "", op: "true" }]} join={tr.join} onChange={(conds, join) => onChange({ conds, join })} />
					<label class="act-inline">
						<span>{t("automate.and_it_stays_true_for")}</span>
						<input
							type="number"
							min={0}
							max={3600}
							value={tr.hold ?? 0}
							aria-label={t("automate.seconds")}
							onInput={(e) => onChange({ hold: Math.min(3600, Math.max(0, Number(e.currentTarget.value) || 0)) })}
						/>
						<span>{t("automate.seconds")}</span>
					</label>
					<span class="hint">{t("logic.it_runs_the_moment_the_condition")}</span>
				</>
			)}
			{tr.kind === "change" && (
				<>
					<VariableSelect value={tr.path ?? ""} onChange={(path) => onChange({ path })} />
					<span class="hint">{t("automate.change_hint")}</span>
				</>
			)}
			{tr.kind === "timer" && (
				<>
					<Select value={tr.timer ?? ""} options={[{ value: "", label: t("automate.any_timer") }, ...timerWidgets()]} onChange={(timer) => onChange({ timer })} />
					<span class="hint">{t("automate.timer_hint")}</span>
				</>
			)}
			{tr.kind === "keys" && <KeysField id="auto-keys" value={tr.keys ?? ""} set={(keys) => onChange({ keys })} />}
			{tr.kind === "click" && (
				<div class="auto-time">
					<div class="field">
						<span class="label">{t("automate.mouse_button")}</span>
						<ButtonField value={tr.button ?? "middle"} set={(button) => onChange({ button })} />
					</div>
					<div class="field">
						<span class="label">{t("automate.while_holding")}</span>
						<span class="chips">
							{HELD.map((k) => {
								const on = heldOf(tr).includes(k);
								return (
									<button
										type="button"
										key={k}
										class={`chip${on ? " on" : ""}`}
										aria-pressed={on}
										onClick={() => onChange({ keys: HELD.filter((x) => (x === k ? !on : heldOf(tr).includes(x))).join("+") })}>
										{k}
									</button>
								);
							})}
						</span>
					</div>
				</div>
			)}
			{(tr.kind === "keys" || tr.kind === "click") && (
				<>
					<label class="act-inline">
						<span>{t("automate.times_in_a_row")}</span>
						<input
							type="number"
							min={1}
							max={9}
							value={tr.count ?? 1}
							onInput={(e) => onChange({ count: Math.min(9, Math.max(1, Math.round(Number(e.currentTarget.value)) || 1)) })}
						/>
					</label>
					<span class="hint">{t(tr.kind === "keys" ? "automate.keys_hint" : "automate.click_hint")}</span>
				</>
			)}
			{tr.kind === "start" && <span class="hint">{t(onServer() ? "automate.start_hint_server" : "logic.once_the_extensions_are_ready_a")}</span>}
		</Step>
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
	onChange: (a: Automation) => void;
	onRemove: () => void;
	onDuplicate: () => void;
	onRan: () => void;
}) {
	const [confirm, setConfirm] = useState(false);
	const tr = a.trigger;
	const [editVision, setEditVision] = useState<{ role: VisionRole; index?: number }>();
	const next = a.enabled && tr.kind === "time" ? nextTime(tr) : null;
	const runNow = async () => {
		const out = await api("POST", `/api/admin/automation/${a.id}/run`).catch((e) => ({ errors: [e.message] }));
		const error = out.errors?.[0];
		const mine = myPc();
		const ran = onServer() ? t("automate.ran_by_server") : mine ? t("automate.ran_on_name", { name: pcName(mine) }) : t("automate.ran_on_the_pc");
		say(error ? runError(error) : VISION_RUN_TEXT[out.skipped] ? t(VISION_RUN_TEXT[out.skipped]) : ran);
		onRan();
	};
	return (
		<div class="flow" key={a.id}>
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
							{next
								? t("automate.next_run", { when: next.toLocaleString(locale(), { weekday: "long", hour: "2-digit", minute: "2-digit" }) })
								: t("automate.listening")}
						</>
					)}
					{last && (
						<span class={`flow-last${last.errors.length ? " bad" : ""}`}>
							{t(last.errors.length ? "automate.last_run_failed" : "automate.last_run_ok", { when: ago(last.at) })}
						</span>
					)}
				</p>
				<button type="button" class="btn" onClick={() => void runNow()}>
					<Icon name="play" size={14} />
					{t("automate.run_now")}
				</button>
				<button type="button" class="mini" aria-label={t("editor.duplicate")} title={t("editor.duplicate")} onClick={onDuplicate}>
					<Icon name="copy" size={16} />
				</button>
				<button
					type="button"
					class={`btn${confirm ? " danger" : " ghost"}`}
					aria-label={t("editor.delete")}
					title={t("editor.delete")}
					onClick={() => (confirm ? onRemove() : setConfirm(true))}
					onBlur={() => setConfirm(false)}>
					<Icon name="trash" size={14} />
					{confirm && t("editor.confirm")}
				</button>
			</div>
			{last?.errors.length ? <p class="flow-error">{runError(last.errors[0])}</p> : null}
			<Where a={a} />

			<div class="flow-steps">
				<TriggerStep
					tr={tr}
					onVision={() => setEditVision({ role: "trigger" })}
					onChange={(p) => {
						const base = tr.kind === "vision" && p.kind && p.kind !== "vision" ? { kind: p.kind } : tr;
						onChange({ ...a, trigger: { ...base, ...p } });
					}}
				/>
				<Step
					icon="eye"
					title={t("automate.step_only_if")}
					hint={a.only?.conds.length ? undefined : t("automate.only_if_hint")}
					aside={
						a.only?.conds.length ? (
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
						conds={a.only?.conds ?? []}
						join={a.only?.join}
						onChange={(conds, join) => onChange({ ...a, only: conds.length ? { conds, join } : undefined })}
						onVision={onServer() ? undefined : () => setEditVision({ role: "condition" })}
						onEditVision={(index) => (
							<button type="button" class="btn" onClick={() => setEditVision({ role: "condition", index })}>
								<Icon name="eye" size={14} />
								{describeVision(a.only?.conds[index].vision)}
								<Icon name="chevron-right" size={14} />
							</button>
						)}
					/>
				</Step>
				<Step icon="bolt" title={t("automate.step_then")}>
					<ActionList actions={a.actions} onChange={(actions) => onChange({ ...a, actions })} />
				</Step>
				<Step icon="settings" title={t("automate.step_options")}>
					<label class="act-inline">
						<span>{t("automate.at_most_once_every")}</span>
						<input
							type="number"
							min={0}
							max={86400}
							value={a.cooldown ?? 0}
							aria-label={t("automate.seconds")}
							onInput={(e) => onChange({ ...a, cooldown: Math.min(86400, Math.max(0, Number(e.currentTarget.value) || 0)) || undefined })}
						/>
						<span>{t("automate.seconds")}</span>
					</label>
					<span class="hint">{t("automate.options_hint")}</span>
				</Step>
			</div>
			{editVision && (
				<Modal wide title={t(editVision.role === "trigger" ? "vision.source_trigger_title" : "vision.source_condition_title")} onClose={() => setEditVision(undefined)}>
					<div class="vision-automation-modal">
						<VisionSourceContent
							id={a.id}
							role={editVision.role}
							initial={editVision.role === "trigger" ? visionSource(tr) : a.only?.conds[editVision.index ?? -1]?.vision}
							onSave={(probe) => {
								if (editVision.role === "trigger") {
									onChange({ ...a, enabled: false, review: true, trigger: probe });
								} else {
									const conds = (a.only?.conds ?? []).map(({ link: _, ...c }) => c);
									const index = editVision.index ?? conds.length;
									conds[index] = { path: "", op: "true", vision: probe };
									onChange({ ...a, enabled: false, review: true, only: { conds, join: a.only?.join ?? "and" } });
								}
								setEditVision(undefined);
								say(t("vision.source_added_paused"));
							}}
						/>
					</div>
				</Modal>
			)}
		</div>
	);
}

function AutomationsTab({
	activity,
	reload,
	pick,
	setPick,
	onTemplates,
}: {
	activity: Activity;
	reload: () => void;
	pick?: string;
	setPick: (id?: string) => void;
	onTemplates: () => void;
}) {
	const items = list();
	const selected = items.find((a) => a.id === pick) ?? items[0];
	const lastOf = (id: string) => activity.runs.find((r) => r.id === id);
	const replace = (a: Automation) => save(items.map((x) => (x.id === a.id ? a : x)));
	const add = (base?: Automation) => {
		const a: Automation = base
			? { ...structuredClone(base), id: uid(), name: t("logic.name_copy", { name: base.name }) }
			: { id: uid(), name: t("logic.new_automation"), enabled: false, trigger: { kind: "time", at: "18:00", days: [] }, actions: [] };
		if (base?.trigger.kind === "vision" || base?.only?.conds.some((c) => c.vision)) {
			say(t("vision.duplicate_reconfigure"));
			return;
		}
		save([...items, a]);
		setPick(a.id);
	};
	if (!selected) {
		return (
			<Empty icon="bolt" title={t("logic.no_automations")} text={t(onServer() ? "automate.automations_intro_server" : "automate.automations_intro")}>
				<button type="button" class="btn primary" onClick={() => add()}>
					<Icon name="plus" size={14} />
					{t("logic.create_an_automation")}
				</button>
				<button type="button" class="btn" onClick={onTemplates}>
					<Icon name="sparkle" size={14} />
					{t("automate.start_from_a_template")}
				</button>
			</Empty>
		);
	}
	return (
		<div class="studio-split has-palette">
			<div class="studio-list">
				<ul role="list">
					{items.map((a) => {
						const last = lastOf(a.id);
						const status = activity.running.includes(a.id) ? "live" : !a.enabled ? "" : last?.errors.length ? "bad" : "on";
						return (
							<li key={a.id}>
								<button
									type="button"
									aria-current={a.id === selected.id}
									class={`ext-row auto-row${a.id === selected.id ? " on" : ""}${a.enabled ? "" : " off"}`}
									onClick={() => setPick(a.id)}>
									<Icon name={kindIcon(a.trigger.kind)} size={18} />
									<span class="auto-row-text">
										<span class="ext-name">{a.name || t("logic.untitled")}</span>
										<span class="auto-row-when">{a.enabled ? describe(a) : t("logic.paused")}</span>
									</span>
									<span class={`dot ${status}`} title={last ? ago(last.at) : undefined} />
								</button>
							</li>
						);
					})}
				</ul>
				<button type="button" class="btn dashed" onClick={() => add()}>
					<Icon name="plus" size={14} />
					{t("logic.new_automation")}
				</button>
				<button type="button" class="btn ghost" onClick={onTemplates}>
					<Icon name="sparkle" size={14} />
					{t("automate.start_from_a_template")}
				</button>
			</div>
			<Flow
				key={selected.id}
				a={selected}
				run={activity.running.includes(selected.id)}
				last={lastOf(selected.id)}
				onChange={replace}
				onRan={reload}
				onDuplicate={() => add(selected)}
				onRemove={() => {
					save(items.filter((x) => x.id !== selected.id));
					setPick(undefined);
				}}
			/>
			<aside class="studio-palette" aria-label={t("automate.palette_title")}>
				<Palette
					triggers={triggerItems()}
					onPick={(pick) => {
						if (pick.kind === "action") return root.add?.(pick.id);
						const tr = selected.trigger;
						replace({ ...selected, trigger: { ...(tr.kind === "vision" ? {} : tr), ...withKind(tr, pick.id as Kind) } as Trigger });
					}}
				/>
			</aside>
		</div>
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

const fold = (text: string) => text.normalize("NFD").replace(/\p{M}/gu, "").toLocaleLowerCase(locale());
const tplName = (tpl: Template) => t(`automate.tpl_${tpl.id}`);

function TemplateCard({ tpl, uses, onUse, onSetup }: { tpl: Template; uses: PluginInfo[]; onUse: () => void; onSetup: (p: PluginInfo) => void }) {
	const blocked = blocking(uses);
	const first = blocked[0];
	const installed = first && !!first.actions;
	return (
		<li class={`tpl${first ? " blocked" : ""}`}>
			<div class="tpl-body">
				<div class="tpl-top">
					<span class="tpl-icon" aria-hidden="true">
						<Icon name={tpl.icon} size={18} />
					</span>
					<span class="tpl-kind">
						<Icon name={tpl.kind === "automation" ? "bolt" : "play"} size={12} />
						{t(tpl.kind === "automation" ? "automate.kind_label_automation" : "automate.kind_label_sequence")}
					</span>
				</div>
				<h4>{tplName(tpl)}</h4>
				<p>{t(`automate.tpl_${tpl.id}_desc`)}</p>
			</div>
			{uses.length > 0 && (
				<ul class="tpl-uses" role="list">
					{uses.map((p) => {
						const off = blocked.includes(p);
						return (
							<li
								key={p.id}
								class={`tpl-ext${off ? " off" : ""}`}
								title={off ? t(p.enabled ? "automate.ext_needs_setup" : "automate.ext_off", { name: p.name }) : undefined}>
								<Icon name={p.icon || "puzzle"} size={12} />
								{off ? t("automate.needs", { names: p.name }) : p.name}
							</li>
						);
					})}
				</ul>
			)}
			<div class="tpl-foot">
				{!first ? (
					<button type="button" class="btn small" onClick={onUse}>
						<Icon name="plus" size={14} />
						{t("automate.use_this_template")}
					</button>
				) : installed ? (
					<button type="button" class="btn small" onClick={() => onSetup(first)}>
						<Icon name={first.enabled ? "settings" : "power"} size={14} />
						{t(first.enabled ? "automate.set_up_name" : "automate.turn_on_name", { name: first.name })}
					</button>
				) : (
					<button type="button" class="btn small" onClick={() => (dialog.value = "plugins")}>
						<Icon name="store" size={14} />
						{t("automate.get_the_extension")}
					</button>
				)}
			</div>
		</li>
	);
}

function Templates({ onUse }: { onUse: (tpl: Template) => void }) {
	const [only, setOnly] = useState<"all" | Template["kind"]>("all");
	const [query, setQuery] = useState("");
	const [cat, setCat] = useState<"all" | Category>("all");
	const [setup, setSetup] = useState<PluginInfo>();
	const words = fold(query).split(/\s+/).filter(Boolean);
	const all = TEMPLATES.map((tpl) => ({ tpl, uses: usesOf(tpl) }));
	const pool = all.filter(({ tpl, uses }) => {
		if (only !== "all" && tpl.kind !== only) return false;
		const text = fold(`${tplName(tpl)} ${t(`automate.tpl_${tpl.id}_desc`)} ${t(`automate.tpl_group_${tpl.cat}`)} ${uses.map((p) => p.name).join(" ")}`);
		return words.every((w) => text.includes(w));
	});
	const count = (c: Category) => pool.filter((x) => x.tpl.cat === c).length;
	const shown = pool.filter((x) => cat === "all" || x.tpl.cat === cat);
	const sections = CATEGORIES.filter((c) => cat === "all" || c.id === cat)
		.map((c) => ({ ...c, items: shown.filter((x) => x.tpl.cat === c.id).sort((a, b) => Math.sign(blocking(a.uses).length) - Math.sign(blocking(b.uses).length)) }))
		.filter((s) => s.items.length);
	return (
		<div class="studio-page tpl-page">
			<header class="studio-page-head">
				<div>
					<h2>{t("automate.templates")}</h2>
					<p>{t("automate.templates_intro")}</p>
				</div>
				<p class="tpl-count" role="status">
					{shown.length === TEMPLATES.length
						? t("automate.n_templates", { n: TEMPLATES.length })
						: t("automate.n_of_total", { n: shown.length, total: TEMPLATES.length })}
				</p>
			</header>
			<div class="tpl-tools">
				<div class="tpl-search" role="search">
					<Icon name="search" size={16} />
					<input
						type="search"
						value={query}
						spellcheck={false}
						autoComplete="off"
						aria-label={t("automate.search_templates")}
						placeholder={t("automate.search_templates")}
						onInput={(e) => setQuery(e.currentTarget.value)}
					/>
				</div>
				<div class="segmented small" role="radiogroup" aria-label={t("automate.templates")}>
					{(
						[
							["all", "automate.show_all"],
							["automation", "automate.show_automation"],
							["sequence", "automate.show_sequence"],
						] as const
					).map(([k, label]) => (
						<button type="button" key={k} role="radio" aria-checked={only === k} class={only === k ? "on" : ""} onClick={() => setOnly(k)}>
							{t(label)}
						</button>
					))}
				</div>
			</div>
			<div class="chips tpl-cats" role="group" aria-label={t("automate.template_category")}>
				<button type="button" class={`chip${cat === "all" ? " on" : ""}`} aria-pressed={cat === "all"} onClick={() => setCat("all")}>
					{t("automate.show_all")}
					<span class="chip-sub">{pool.length}</span>
				</button>
				{CATEGORIES.map((c) => (
					<button type="button" key={c.id} class={`chip${cat === c.id ? " on" : ""}`} aria-pressed={cat === c.id} disabled={!count(c.id)} onClick={() => setCat(c.id)}>
						<Icon name={c.icon} size={14} />
						{t(`automate.tpl_group_${c.id}`)}
						<span class="chip-sub">{count(c.id)}</span>
					</button>
				))}
			</div>
			{!sections.length && (
				<div class="tpl-none">
					<p class="hint">{t("automate.no_matching_templates")}</p>
					<button
						type="button"
						class="btn small"
						onClick={() => {
							setQuery("");
							setCat("all");
							setOnly("all");
						}}>
						<Icon name="refresh" size={14} />
						{t("automate.show_all_templates")}
					</button>
				</div>
			)}
			{sections.map((s) => (
				<section key={s.id} class="tpl-section" aria-labelledby={`tpl-${s.id}`}>
					<h3 id={`tpl-${s.id}`}>
						<Icon name={s.icon} size={16} />
						{t(`automate.tpl_group_${s.id}`)}
						<span>{s.items.length}</span>
					</h3>
					<ul class="tpl-grid" role="list">
						{s.items.map(({ tpl, uses }) => (
							<TemplateCard key={tpl.id} tpl={tpl} uses={uses} onUse={() => onUse(tpl)} onSetup={setSetup} />
						))}
					</ul>
				</section>
			))}
			{setup && <WidgetSetup plugin={setup} type="" close={() => setSetup(undefined)} done={() => say(t("automate.ext_ready", { name: setup.name }))} />}
		</div>
	);
}

function ActivityTab({ activity, onOpen }: { activity: Activity; onOpen: (id: string) => void }) {
	if (!activity.runs.length) return <Empty icon="pulse" title={t("automate.nothing_ran_yet")} text={t("automate.activity_intro")} />;
	return (
		<div class="studio-page">
			<header class="studio-page-head">
				<div>
					<h2>{t("automate.history")}</h2>
					<p>{t("automate.activity_intro")}</p>
				</div>
			</header>
			<ol class="runs">
				{activity.runs.map((r, i) => (
					<li key={`${r.at}-${i}`} class={`run${r.errors.length ? " bad" : ""}`}>
						<span class={`dot ${r.errors.length ? "bad" : "on"}`} />
						<button type="button" class="run-name" onClick={() => onOpen(r.id)}>
							{list().find((a) => a.id === r.id)?.name ?? r.name}
						</button>
						<span class="run-meta">
							{t(r.source === "manual" ? "automate.run_by_hand" : "automate.run_by_trigger")} · {r.ms < 1000 ? `${r.ms} ms` : `${(r.ms / 1000).toFixed(1)} s`}
						</span>
						<time class="run-time" dateTime={new Date(r.at * 1000).toISOString()} title={new Date(r.at * 1000).toLocaleString(locale())}>
							{ago(r.at)}
						</time>
						{r.errors.length > 0 && <p class="run-error">{r.errors.join(" · ")}</p>}
					</li>
				))}
			</ol>
		</div>
	);
}

export function AutomationStudio({ onClose }: { onClose: () => void }) {
	const [jump] = useState(() => {
		const j = studioJump.peek();
		studioJump.value = null;
		return j;
	});
	const [tab, setTab] = useState<Tab>(() => {
		const first = (jump?.tab as Tab | undefined) ?? studioStart.tab;
		studioStart.tab = "automations";
		return first;
	});
	const [pick, setPick] = useState<string | undefined>(jump?.id);
	const { activity, reload } = useActivity();
	useEffect(() => {
		history.replaceState(null, "", "#automations");
		return () => history.replaceState(null, "", location.pathname + location.search);
	}, []);
	const go = (next: Tab, id?: string) => {
		setTab(next);
		setPick(id);
	};
	const use = (tpl: Template) => {
		const { actions, ...rest } = tpl.make();
		const name = tplName(tpl);
		if (tpl.kind === "sequence") {
			const s: Sequence = { id: uid(), name, actions };
			mutate((d) => (d.sequences = [...(d.sequences ?? []), s]));
			go("sequences", s.id);
			say(t("automate.sequence_added"));
		} else {
			const a = { id: uid(), name, enabled: false, review: true, trigger: { kind: "time" }, ...rest, actions } as Automation;
			save([...list(), a]);
			go("automations", a.id);
			say(t("automate.automation_added_paused"));
		}
	};
	const failed = activity.runs.filter((r) => r.errors.length && Date.now() / 1000 - r.at < 86400).length;
	const tabs: { id: Tab; icon: string; label: string; count?: number; alert?: boolean }[] = [
		{ id: "automations", icon: "bolt", label: "automate.tab_automations", count: list().length },
		{ id: "sequences", icon: "play", label: "automate.tab_sequences", count: deck.value?.sequences?.length ?? 0 },
		{ id: "apis", icon: "api", label: "automate.tab_apis", count: deck.value?.apis?.length ?? 0 },
		...(editingServer ? [] : [{ id: "webhooks" as Tab, icon: "send", label: "automate.tab_webhooks" }]),
		{ id: "profiles", icon: "layers", label: "profiles.profiles", count: deck.value?.profiles?.length ?? 0 },
		{ id: "templates", icon: "sparkle", label: "automate.tab_templates" },
		{ id: "history", icon: "pulse", label: "automate.tab_history", alert: failed > 0 },
	];
	const status = { saved: t("editor.saved"), saving: t("editor.saving"), error: t("editor.not_saved") }[saving.value];
	return (
		<div class="studio">
			<header class="studio-top">
				<button type="button" class="btn ghost" onClick={onClose}>
					<Icon name="chevron-left" size={16} />
					{t("automate.back_to_the_editor")}
				</button>
				<h1 class="studio-title">
					<Icon name="bolt" size={18} />
					{t("automate.studio_title")}
				</h1>
				<span class={`save ${saving.value}`}>
					<span class="save-dot" />
					{status}
				</span>
			</header>
			<nav class="studio-nav" aria-label={t("automate.studio_title")}>
				{tabs.map((x) => (
					<button type="button" key={x.id} data-tab={x.id} class={`studio-tab${tab === x.id ? " on" : ""}`} aria-current={tab === x.id ? "page" : undefined} onClick={() => go(x.id)}>
						<Icon name={x.icon} size={18} />
						<span>{t(x.label)}</span>
						{x.count ? <span class="studio-count">{x.count}</span> : null}
						{x.alert && <span class="dot bad" title={t("automate.n_failed_today", { n: failed })} />}
					</button>
				))}
				<p class="studio-note">
					<Icon name={onServer() ? "cloud" : "cpu"} size={14} />
					{t(onServer() ? "automate.runs_on_server" : "automate.runs_in_the_background")}
				</p>
			</nav>
			<main class="studio-main">
				{tab === "automations" && <AutomationsTab activity={activity} reload={reload} pick={pick} setPick={setPick} onTemplates={() => go("templates")} />}
				{tab === "sequences" && <Sequences pick={pick} setPick={setPick} onTemplates={() => go("templates")} />}
				{tab === "apis" && <Apis pick={pick} setPick={setPick} />}
				{tab === "webhooks" && <Webhooks />}
				{tab === "profiles" && (
					<div class="studio-page studio-profiles">
						<ProfilesBody start={pick} />
					</div>
				)}
				{tab === "templates" && <Templates onUse={use} />}
				{tab === "history" && <ActivityTab activity={activity} onOpen={(id) => go("automations", id)} />}
			</main>
			<Toast />
		</div>
	);
}

import { useState } from "preact/hooks";
import { locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { actionMeta, deck, editingServer, state, type Action } from "../../core/store";
import { actionLabels } from "../catalog";
import { ProcessField } from "../fields/AppField";
import { KeysField, keysText } from "../fields/KeysField";
import { DayChips, dayName, Duration, TimeSelect } from "../fields/time";
import { OPEN_APP } from "../../core/logic";
import { VariableSelect, varLabel } from "../fields/variables";
import { appCond, CondList, condsText, lasts, untilText, type Cond } from "../logic/Conditions";
import { summarize } from "../logic/Logic";
import { loadServerActions, onServer, serverZone } from "../machines";
import { tilesOf } from "../model";
import { RadioBar, Select } from "../ui";
import { describeVision, type VisionSource } from "../vision/VisionAutomation";

type Kind = "time" | "interval" | "when" | "change" | "timer" | "keys" | "click" | "start" | "vision";
export type Trigger = {
	kind: Kind;
	at?: string;
	days?: number[];
	every?: number;
	conds?: Cond[];
	join?: "and" | "or";
	/** Seconds the condition must stay true, or the keys stay down. */
	hold?: number;
	path?: string;
	timer?: string;
	keys?: string;
	button?: string;
	count?: number;
} & Partial<Omit<VisionSource, "kind">>;
export type Repeat = { mode: "again" | "held" | "until"; pause?: number; conds?: Cond[]; join?: "and" | "or" };
export type Tell = { screens?: boolean; ips?: { value: string; label: string }[]; pc?: string; text?: string };
export type Automation = {
	id: string;
	name: string;
	enabled: boolean;
	trigger: Trigger;
	also?: Trigger[];
	actions: Action[];
	only?: { conds: Cond[]; join?: "and" | "or" };
	repeat?: Repeat;
	tell?: Tell;
	cooldown?: number;
	review?: boolean;
	/** Imported to be on, once what it holds is approved. */
	onApproval?: boolean;
};

/** A card of the "what starts it" choice. "app" is a condition on the app in front. */
export type Card = Kind | "app";
const ICONS: Record<Card, string> = {
	keys: "keyboard",
	click: "mouse",
	time: "clock",
	interval: "timer",
	timer: "bell",
	start: "power",
	app: "window",
	change: "pulse",
	when: "branch",
	vision: "eye",
};
const GROUPS: { id: string; cards: Card[] }[] = [
	{ id: "press", cards: ["keys", "click"] },
	{ id: "moment", cards: ["time", "interval", "timer", "start"] },
	{ id: "happens", cards: ["app", "change", "when", "vision"] },
];
// A server has no keyboard, mouse or screen of its own: those triggers belong to a PC.
const SESSION: Card[] = ["keys", "click", "app", "vision"];
const cardName = (c: Card) => t(c === "vision" ? "vision.automation_trigger" : `automate.kind_${c}`);
const cardHint = (c: Card) => t(c === "vision" ? "vision.pick_trigger_hint" : `automate.kind_${c}_hint${c === "start" && onServer() ? "_server" : ""}`);

const usableCards = (cards: Card[]) => cards.filter((c) => !onServer() || !SESSION.includes(c));
export const startCards = () => usableCards(GROUPS.flatMap((g) => g.cards)).map((id) => ({ id, name: cardName(id), hint: cardHint(id), icon: ICONS[id] }));

const cardOf = (tr: Trigger): Card =>
	tr.kind === "when" && !tr.hold && tr.conds?.length === 1 && tr.conds[0].path === "system.focus" && tr.conds[0].op === "==" ? "app" : tr.kind;
export const triggerIcon = (tr: Trigger) => ICONS[cardOf(tr)] ?? "bolt";
export const visionSource = (tr: Trigger) => (tr.kind === "vision" && tr.spec && tr.comparison && tr.aspect ? (tr as VisionSource) : undefined);
export const startsOf = (a: Automation) => [a.trigger, ...(a.also ?? [])];

export function freshTrigger(card: Card): Trigger {
	switch (card) {
		case "time":
			return { kind: "time", at: "18:00", days: [] };
		case "interval":
			return { kind: "interval", every: 30 };
		case "app":
			return { kind: "when", conds: [appCond()] };
		case "click":
			return { kind: "click", button: "middle", count: 3 };
		default:
			return { kind: card };
	}
}

const pressOf = (tr: Trigger) => [tr.keys, tr.kind === "click" && `mouse:${tr.button ?? "middle"}`].filter(Boolean).join("+");
function withPress(tr: Trigger, press: string): Trigger {
	const all = press.split("+").filter(Boolean);
	const button = all.find((k) => k.startsWith("mouse:"));
	const { button: _, ...rest } = tr;
	return { ...rest, kind: button ? "click" : "keys", keys: all.filter((k) => k !== button).join("+"), ...(button ? { button: button.slice(6) } : {}) };
}

const timerWidgets = () =>
	(deck.value?.pages ?? []).flatMap((p) =>
		tilesOf(p)
			.filter((w) => w.type === "timer" && w.mode !== "up")
			.map((w) => ({ value: w.id, label: `${w.label || t("hub.timer")} · ${p.name}` }))
	);

const usable = (conds?: Cond[]): boolean =>
	!!conds?.length && conds.every((c) => (c.conds ? usable(c.conds) : !!c.path && (c.path !== "system.focus" || !!c.value) && c.path !== OPEN_APP));

export function isReady(tr: Trigger): boolean {
	if (tr.kind === "keys") return !!tr.keys?.split("+").some((k) => k && !["ctrl", "shift", "alt", "win", "cmd"].includes(k));
	if (tr.kind === "when") return usable(tr.conds);
	if (tr.kind === "change") return !!tr.path;
	if (tr.kind === "vision") return !!visionSource(tr);
	return tr.kind !== "time" || !!tr.at;
}

export function describeTrigger(tr: Trigger): string {
	if (tr.kind === "start") return t("logic.when_dashhub_starts");
	if (tr.kind === "vision") return describeVision(visionSource(tr));
	if (tr.kind === "keys" || tr.kind === "click") {
		const press = keysText(pressOf(tr));
		if (!press) return t("editor.no_key_yet");
		return press + (tr.hold ? ` (${lasts(tr.hold)})` : (tr.count ?? 1) > 1 ? ` × ${tr.count}` : "");
	}
	if (tr.kind === "interval") return t("automate.every_n_minutes", { n: tr.every ?? 15 });
	if (tr.kind === "timer")
		return tr.timer ? t("automate.when_name_ends", { name: timerWidgets().find((o) => o.value === tr.timer)?.label ?? tr.timer }) : t("automate.when_any_timer_ends");
	if (tr.kind === "change") return tr.path ? t("automate.when_path_changes", { path: varLabel(tr.path) }) : t("automate.pick_a_value");
	if (tr.kind === "when") return condsText(tr.conds ?? [], tr.join) || t("logic.condition_to_pick_2");
	const days = tr.days?.length && tr.days.length < 7 ? tr.days.map((d) => dayName(d, "long")).join(", ") : t("logic.every_day");
	return t("logic.at_time_days", { time: tr.at || "--:--", days });
}

export const describe = (a: Automation) =>
	startsOf(a)
		.map(describeTrigger)
		.join(` ${t("logic.or")} `);

export function repeatText(r?: Repeat) {
	if (!r) return "";
	return r.mode === "until" ? untilText(r.conds ?? [], r.join) : t(`automate.repeat_${r.mode}`);
}

export const actionName = (a: Action) => (a.do === "flow.call" && summarize(a)) || actionLabels.value.get(a.do) || actionMeta.value.get(a.do)?.label || a.do;

/** The name an automation has until its owner types one. */
export function autoName(a: Automation) {
	const when = isReady(a.trigger) ? describeTrigger(a.trigger) : cardName(cardOf(a.trigger));
	const first = a.actions.find((x) => !x.off);
	return first ? `${when}: ${actionName(first)}`.slice(0, 80) : when;
}

/** The automation in one line: what starts it, the limits, what it does. */
export function Recap({ a }: { a: Automation }) {
	const live = a.actions.filter((x) => !x.off && x.do !== "flow.delay");
	const only = a.only?.conds ?? [];
	const limits = a.only?.join === "or" || only.some((c) => c.link) ? [condsText(only, a.only?.join)] : only.map((c) => condsText([c]));
	return (
		<p class="recap">
			{startsOf(a).map((tr, i) => (
				<span key={i} class={`chip static${isReady(tr) ? " on" : ""}`}>
					<Icon name={triggerIcon(tr)} size={14} />
					{isReady(tr) ? describeTrigger(tr) : cardName(cardOf(tr))}
				</span>
			))}
			{limits.filter(Boolean).map((text) => (
				<span key={text} class="chip static">
					<Icon name="funnel" size={14} />
					{text}
				</span>
			))}
			<Icon name="chevron-right" size={16} />
			{live.slice(0, 4).map((x, i) => (
				<span key={i} class="chip static">
					<Icon name={actionMeta.value.get(x.do)?.icon ?? "bolt"} size={14} />
					{actionName(x)}
				</span>
			))}
			{live.length > 4 && <span class="chip static">+{live.length - 4}</span>}
			{!live.length && <span class="recap-none">{t("automate.recap_nothing")}</span>}
			{a.repeat && (
				<span class="chip static">
					<Icon name="repeat" size={14} />
					{repeatText(a.repeat)}
				</span>
			)}
		</p>
	);
}

export function TriggerCards({ value, vision, onPick }: { value?: Trigger; vision?: boolean; onPick: (card: Card) => void }) {
	const chosen = value && cardOf(value);
	return (
		<div class="starts">
			{GROUPS.map((g) => {
				const cards = usableCards(g.cards).filter((c) => vision || c !== "vision");
				return (
					cards.length > 0 && (
						<section key={g.id}>
							<h4>{t(`automate.start_${g.id}`)}</h4>
							<div class="kinds">
								{cards.map((c) => (
									<button
										type="button"
										key={c}
										data-card={c}
										aria-pressed={value ? chosen === c : undefined}
										class={`kind${chosen === c ? " on" : ""}`}
										onClick={() => onPick(c)}>
										<Icon name={ICONS[c]} size={18} />
										<span class="kind-name">{cardName(c)}</span>
										<span class="kind-hint">{cardHint(c)}</span>
									</button>
								))}
							</div>
						</section>
					)
				);
			})}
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

function PressSetup({ tr, onChange }: { tr: Trigger; onChange: (tr: Trigger) => void }) {
	const style = tr.hold ? "hold" : (tr.count ?? 1) > 1 ? "times" : "once";
	const set = (p: Partial<Trigger>) => onChange({ ...tr, ...p });
	const plain = style === "once" && tr.kind === "click" && !tr.keys && (tr.button === "left" || tr.button === "right");
	return (
		<>
			<KeysField id="auto-keys" mouse value={pressOf(tr)} set={(press) => onChange(withPress(tr, press))} />
			{plain && <span class="hint warn">{t("automate.every_click_hint")}</span>}
			<div class="press-style">
				<RadioBar
					small
					label={t("automate.press_style")}
					value={style}
					options={(["once", "times", "hold"] as const).map((s) => ({ value: s, label: t(`automate.press_${s}`) }))}
					onChange={(s) => style !== s && set({ count: s === "times" ? 2 : 1, hold: s === "hold" ? 1 : undefined })}
				/>
				{style === "times" && (
					<label class="act-inline">
						<input
							type="number"
							min={2}
							max={9}
							value={tr.count}
							aria-label={t("automate.times_in_a_row")}
							onInput={(e) => set({ count: Math.min(9, Math.max(2, Math.round(Number(e.currentTarget.value)) || 2)) })}
						/>
						<span>{t("automate.times_in_a_row")}</span>
					</label>
				)}
				{style === "hold" && <Duration value={tr.hold!} max={30} label={t("automate.press_hold")} onChange={(hold) => set({ hold: Math.max(0.1, hold) })} />}
			</div>
			<span class="hint">{t(tr.kind === "keys" ? "automate.keys_hint" : "automate.click_hint")}</span>
		</>
	);
}

/** What the owner sets for one trigger, once its card is picked. */
export function TriggerSetup({ tr, onChange, onVision }: { tr: Trigger; onChange: (tr: Trigger) => void; onVision?: () => void }) {
	const set = (p: Partial<Trigger>) => onChange({ ...tr, ...p });
	const card = cardOf(tr);
	// Conditions being written stay in the full form, even while they look like the app card.
	const [full, setFull] = useState(card !== "app");
	if (card === "keys" || card === "click") return <PressSetup tr={tr} onChange={onChange} />;
	if (card === "vision")
		return (
			<button type="button" class="btn" onClick={onVision}>
				<Icon name="eye" size={16} />
				{describeVision(visionSource(tr))}
				<Icon name="chevron-right" size={14} />
			</button>
		);
	if (card === "time")
		return (
			<div class="auto-time">
				<div class="field">
					<span class="label">{t("logic.time")}</span>
					<TimeSelect value={tr.at ?? ""} label={t("logic.time")} onChange={(at) => set({ at })} />
				</div>
				<div class="field">
					<span class="label">{t("logic.days")}</span>
					<DayChips days={tr.days} onChange={(days) => set({ days })} />
					<span class="hint">{clockHint()}</span>
				</div>
			</div>
		);
	if (card === "interval")
		return (
			<label class="act-inline">
				<span>{t("automate.every")}</span>
				<input
					type="number"
					min={1}
					max={1440}
					value={tr.every ?? 30}
					aria-label={t("automate.minutes")}
					onInput={(e) => set({ every: Math.min(1440, Math.max(1, Number(e.currentTarget.value) || 1)) })}
				/>
				<span>{t("automate.minutes")}</span>
			</label>
		);
	if (card === "timer")
		return (
			<>
				<Select value={tr.timer ?? ""} options={[{ value: "", label: t("automate.any_timer") }, ...timerWidgets()]} onChange={(timer) => set({ timer })} />
				<span class="hint">{t("automate.timer_hint")}</span>
			</>
		);
	if (card === "change")
		return (
			<>
				<VariableSelect value={tr.path ?? ""} onChange={(path) => set({ path })} />
				<span class="hint">{t("automate.change_hint")}</span>
			</>
		);
	if (card === "app" && !full)
		return (
			<>
				<ProcessField title={t("editor.choose_an_app")} value={tr.conds![0].value ?? ""} set={(value) => set({ conds: [{ ...tr.conds![0], value }] })} />
				<button type="button" class="btn small ghost" onClick={() => setFull(true)}>
					<Icon name="plus" size={14} />
					{t("automate.app_more")}
				</button>
			</>
		);
	if (card === "start") return <span class="hint">{t(onServer() ? "automate.start_hint_server" : "logic.once_the_extensions_are_ready_a")}</span>;
	return (
		<>
			<CondList conds={tr.conds?.length ? tr.conds : [{ path: "", op: "true" }]} join={tr.join} onChange={(conds, join) => set({ conds, join })} />
			<div class="act-inline">
				<span>{t("automate.and_it_stays_true_for")}</span>
				<Duration value={tr.hold ?? 0} max={3600} label={t("automate.and_it_stays_true_for")} onChange={(hold) => set({ hold })} />
			</div>
			<span class="hint">{t("logic.it_runs_the_moment_the_condition")}</span>
		</>
	);
}

/** One trigger with its Change button, which brings the cards back. */
export function TriggerBox({
	tr,
	vision,
	onChange,
	onVision,
	onRemove,
}: {
	tr: Trigger;
	vision?: boolean;
	onChange: (tr: Trigger) => void;
	onVision?: () => void;
	onRemove?: () => void;
}) {
	const [changing, setChanging] = useState(false);
	const card = cardOf(tr);
	return (
		<div class="trigger">
			<header class="trigger-head">
				<Icon name={ICONS[card]} size={18} />
				<strong>{cardName(card)}</strong>
				<button type="button" class="btn small ghost" aria-expanded={changing} onClick={() => setChanging(!changing)}>
					<Icon name={changing ? "x" : "refresh"} size={14} />
					{t(changing ? "profiles.cancel" : "automate.change_trigger")}
				</button>
				{onRemove && (
					<button type="button" class="mini" aria-label={t("automate.remove_trigger")} title={t("automate.remove_trigger")} onClick={onRemove}>
						<Icon name="x" size={14} />
					</button>
				)}
			</header>
			{changing ? (
				<TriggerCards
					value={tr}
					vision={vision}
					onPick={(c) => {
						setChanging(false);
						if (c === "vision") onVision?.();
						else if (c !== card) onChange(freshTrigger(c));
					}}
				/>
			) : (
				<TriggerSetup tr={tr} onChange={onChange} onVision={onVision} />
			)}
		</div>
	);
}

export const nextTime = (a: Automation): Date | undefined => {
	const now = new Date();
	return startsOf(a)
		.flatMap((tr) => {
			const m = tr.kind === "time" && /^(\d{1,2}):(\d{2})$/.exec(tr.at ?? "");
			if (!m) return [];
			return Array.from({ length: 8 }, (_, i) => new Date(now.getFullYear(), now.getMonth(), now.getDate() + i, +m[1], +m[2]))
				.filter((d) => d > now && (!tr.days?.length || tr.days.includes(d.getDay() || 7)))
				.slice(0, 1);
		})
		.sort((a, b) => +a - +b)[0];
};
export const whenText = (d: Date) => d.toLocaleString(locale(), { weekday: "long", hour: "2-digit", minute: "2-digit" });

import { useContext } from "preact/hooks";
import { clockTime, locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { OPEN_APP, openApp, resolve } from "../../core/logic";
import { state } from "../../core/store";
import { grab, zone, type Carry } from "./drag";
import { ProcessField } from "../fields/AppField";
import { DayChips, dayName, Duration, TimeSelect } from "../fields/time";
import { formatValue, InMacro, TemplateInput, VariableSelect, varLabel } from "../fields/variables";
import { onServer } from "../machines";
import { Select } from "../ui";
import type { ComponentChildren } from "preact";
import type { VisionSource } from "../vision/VisionAutomation";

// A condition, or a group of them (conds and join) tested as one. link ties it to the one before, join of the list when unset.
export type Cond = { path?: string; op?: string; value?: string; vision?: VisionSource; join?: "and" | "or"; link?: "and" | "or"; conds?: Cond[] };

export const ops = (): [string, string][] => [
	["true", t("editor.is_true")],
	["false", t("editor.is_false")],
	["==", t("editor.equals")],
	["!=", t("editor.is_not")],
	[">", t("editor.is_greater_than")],
	["<", t("editor.is_less_than")],
	[">=", t("editor.is_at_least")],
	["<=", t("editor.is_at_most")],
	["contains", t("editor.contains")],
];
const needsValue = (op: string) => op !== "true" && op !== "false";
export const isGroup = (c: Cond) => Array.isArray(c.conds);
export const blank = (): Cond => ({ path: "", op: "true" });
const clock = (minute: unknown) => `${String(Math.floor(Number(minute) / 60)).padStart(2, "0")}:${String(Number(minute) % 60).padStart(2, "0")}`;
const appOf = (c: Cond) => (c.path!.startsWith(OPEN_APP) ? c.path!.slice(OPEN_APP.length) : (c.value ?? ""));
const minutes = (time: string) => String(Number(time.slice(0, 2)) * 60 + Number(time.slice(3)));

/** The conditions people ask for most, kept as plain ones and shown in one line. */
const QUICK = {
	hours: {
		icon: "clock",
		make: (from = "09:00", to = "18:00"): Cond => ({
			join: from < to ? "and" : "or",
			conds: [
				{ path: "clock.minute", op: ">=", value: minutes(from) },
				{ path: "clock.minute", op: "<", value: minutes(to) },
			],
		}),
	},
	days: { icon: "calendar", make: (days = [1, 2, 3, 4, 5]): Cond => ({ join: "or", conds: days.map((d) => ({ path: "clock.weekday", op: "==", value: String(d) })) }) },
	app: {
		icon: "window",
		make: (app = "", op = "=="): Cond => (op === "true" || op === "false" ? { path: openApp(app), op } : { path: "system.focus", op, value: app }),
	},
};
type Quick = keyof typeof QUICK;

function quickOf(c: Cond): Quick | undefined {
	if (c.path === "system.focus" && (c.op === "==" || c.op === "!=")) return "app";
	if (c.path?.startsWith(OPEN_APP) && (c.op === "true" || c.op === "false")) return "app";
	const all = c.conds;
	if (!all?.length) return undefined;
	if ((c.join === "or" || all.length === 1) && all.every((x) => x.path === "clock.weekday" && x.op === "==" && /^[1-7]$/.test(x.value ?? ""))) return "days";
	const [a, b] = all;
	const bound = (x: Cond, op: string) => x.path === "clock.minute" && x.op === op && /^\d+$/.test(x.value ?? "");
	return all.length === 2 && bound(a, ">=") && bound(b, "<") && (c.join === "or") === Number(a.value) >= Number(b.value) ? "hours" : undefined;
}

function quickText(c: Cond, kind: Quick) {
	if (kind === "app") return t(APP_TEXT[c.op!], { app: appOf(c) || "…" });
	if (kind === "days") return c.conds!.map((x) => dayName(Number(x.value), "short")).join(", ");
	return t("logic.between_times", { from: clockTime(clock(c.conds![0].value)), to: clockTime(clock(c.conds![1].value)) });
}

const APP_TEXT: Record<string, string> = { "==": "logic.app_in_front", "!=": "logic.app_not_in_front", true: "logic.app_open", false: "logic.app_not_open" };
export const appCond = QUICK.app.make;

export function condText(c: Cond) {
	const op = ops().find(([k]) => k === c.op)?.[1] ?? c.op;
	return c.path ? `${varLabel(c.path)} ${op}${needsValue(c.op ?? "true") ? ` ${c.value ?? ""}` : ""}` : t("logic.condition_to_pick");
}

export function condsText(conds: Cond[], join?: string): string {
	return conds
		.map((c) => ({ c, quick: quickOf(c) }))
		.map(({ c, quick }) => ({ c, text: quick ? quickText(c, quick) : isGroup(c) ? (c.conds!.length ? `(${condsText(c.conds!, c.join)})` : "") : c.path ? condText(c) : "" }))
		.filter((x) => x.text)
		.map((x, i) => (i ? ` ${t((x.c.link ?? join) === "or" ? "logic.or" : "logic.and")} ${x.text}` : x.text))
		.join("");
}

export const lasts = (s: number) =>
	s >= 60 && s % 60 === 0 ? t("logic.n_minutes", { n: s / 60 }) : t("logic.n_seconds", { n: s.toLocaleString(locale(), { maximumFractionDigits: 2 }) });

export type UntilKind = "times" | "for" | "cond";
/** What ends a loop: a number of rounds and a length of time are conditions on it, shown as one number. */
export function untilKind(conds: Cond[] = []): UntilKind {
	const [c] = conds;
	if (conds.length !== 1 || c.op !== ">=" || !/^\d+(\.\d+)?$/.test(c.value ?? "")) return "cond";
	return c.path === "loop.times" ? "times" : c.path === "loop.seconds" ? "for" : "cond";
}
export const untilConds = (kind: UntilKind): Cond[] =>
	kind === "cond" ? [blank()] : [{ path: kind === "times" ? "loop.times" : "loop.seconds", op: ">=", value: kind === "times" ? "10" : "60" }];

export function untilText(conds: Cond[], join?: string) {
	const kind = untilKind(conds);
	if (kind === "times") return t("logic.n_rounds", { n: conds[0].value! });
	if (kind === "for") return t("logic.for_time", { time: lasts(Number(conds[0].value)) });
	return t("logic.until_conds", { conds: condsText(conds, join) || t("logic.condition_to_pick") });
}

export function UntilFields({ conds, join, onChange }: { conds: Cond[]; join?: "and" | "or"; onChange: (conds: Cond[], join?: "and" | "or") => void }) {
	const kind = untilKind(conds);
	const value = (n: number) => onChange([{ ...conds[0], value: String(n) }]);
	if (kind === "for") return <Duration value={Number(conds[0].value)} label={t("logic.how_long")} onChange={value} />;
	if (kind === "times")
		return (
			<label class="act-inline">
				<input
					type="number"
					min={1}
					value={conds[0].value}
					aria-label={t("logic.number_of_repeats")}
					onInput={(e) => value(Math.max(1, Math.round(Number(e.currentTarget.value)) || 1))}
				/>
				<span>{t("logic.times")}</span>
			</label>
		);
	return (
		<>
			<CondList conds={conds} join={join} onChange={onChange} />
			<span class="hint">{t("logic.until_hint")}</span>
		</>
	);
}

export function CondList({
	conds,
	join,
	onChange,
	onVision,
	onEditVision,
	flat,
	inGroup,
	optional,
}: {
	conds: Cond[];
	join?: string;
	onChange: (conds: Cond[], join: "and" | "or") => void;
	onVision?: () => void;
	onEditVision?: (index: number) => ComponentChildren;
	flat?: boolean;
	inGroup?: boolean;
	optional?: boolean;
}) {
	const macro = useContext(InMacro);
	const j = join === "or" ? "or" : "and";
	const other = j === "or" ? "and" : "or";
	const linkOf = (c: Cond) => c.link ?? j;
	const uniform = conds.some((c) => c.vision);
	const flip = (i: number) => {
		const to = linkOf(conds[i]) === "or" ? "and" : "or";
		if (uniform)
			onChange(
				conds.map(({ link: _, ...c }) => c),
				to
			);
		else set(i, { link: to });
	};
	const mixed = new Set(conds.slice(1).map(linkOf)).size > 1;
	const set = (i: number, c: Partial<Cond>) =>
		onChange(
			conds.map((x, k) => (k === i ? { ...x, ...c } : x)),
			j
		);
	const put = (c: Cond, at = conds.length) => {
		const next = [...conds];
		next.splice(at, 0, c);
		onChange(next, j);
	};
	const remove = (i: number) =>
		onChange(
			conds.filter((_, k) => k !== i),
			j
		);
	const takes = (c: Carry) => c.kind === "cond" && !(flat && isGroup(c.item));
	const grip = (c: Cond) => (
		<span class="act-grip" title={t("logic.drag_to_move")} onPointerDown={(e) => grab(e, { kind: "cond", item: c }, e.currentTarget.closest<HTMLElement>(".cond")!)}>
			<Icon name="grip" size={16} />
		</span>
	);
	const removeBtn = (i: number, label = "logic.remove_the_condition") => (
		<button type="button" class="mini" aria-label={t(label)} title={t(label)} onClick={() => remove(i)}>
			<Icon name="x" size={14} />
		</button>
	);
	return (
		<div class={`conds${inGroup ? " nested" : ""}`} ref={zone({ items: ":scope > .cond", accepts: takes, drop: (c, at) => c.kind === "cond" && put(c.item, at) })}>
			{inGroup && !conds.length && <span class="hint">{t("logic.empty_group")}</span>}
			{conds.flatMap((c, i) => {
				const link = linkOf(c);
				const chip = i > 0 && (
					<button
						type="button"
						key={`j${i}`}
						class={`cond-join ${link}`}
						title={t("logic.switch_to", { join: t(link === "or" ? "logic.and" : "logic.or") })}
						onClick={() => flip(i)}>
						{t(`logic.${link}`)}
					</button>
				);
				if (c.vision && onEditVision)
					return [
						chip,
						<div key={i} class="cond">
							<div class="cond-path">
								{onEditVision(i)}
								{removeBtn(i)}
							</div>
						</div>,
					];
				const found = quickOf(c);
				const quick = macro || found === "app" ? found : undefined;
				if (quick) {
					const { link: tie } = c;
					const swap = (next: Cond) =>
						onChange(
							conds.map((x, k) => (k === i ? { ...next, ...(tie ? { link: tie } : {}) } : x)),
							j
						);
					const [from, to] = quick === "hours" ? c.conds!.map((x) => clock(x.value)) : ["", ""];
					return [
						chip,
						<div key={i} class="cond quick">
							{grip(c)}
							<Icon name={QUICK[quick].icon} size={16} />
							{quick === "hours" && (
								<>
									<span>{t("logic.between")}</span>
									<TimeSelect value={from} label={t("logic.from_time")} onChange={(v) => swap(QUICK.hours.make(v, to))} />
									<span>{t("logic.and")}</span>
									<TimeSelect value={to} label={t("logic.to_time")} onChange={(v) => swap(QUICK.hours.make(from, v))} />
								</>
							)}
							{quick === "days" && (
								<DayChips days={c.conds!.map((x) => Number(x.value))} onChange={(days) => swap(QUICK.days.make(days.length ? days : [1, 2, 3, 4, 5, 6, 7]))} />
							)}
							{quick === "app" && (
								<>
									<ProcessField title={t("editor.choose_an_app")} value={appOf(c)} set={(app) => swap(QUICK.app.make(app, c.op))} />
									<Select
										value={c.op!}
										label={t("editor.condition")}
										options={[
											{ value: "==", label: t("logic.is_in_front") },
											{ value: "!=", label: t("logic.is_not_in_front") },
											{ value: "true", label: t("logic.is_open") },
											{ value: "false", label: t("logic.is_not_open") },
										]}
										onChange={(op) => swap(QUICK.app.make(appOf(c), op))}
									/>
								</>
							)}
							{removeBtn(i)}
						</div>,
					];
				}
				if (isGroup(c))
					return [
						chip,
						<div key={i} class="cond group">
							<div class="cond-path">
								{grip(c)}
								<span class="cond-group-name">
									<Icon name="layers" size={14} />
									{t("logic.group")}
								</span>
								{removeBtn(i, "logic.remove_the_group")}
							</div>
							<CondList flat={flat} inGroup conds={c.conds!} join={c.join} onChange={(inner, jn) => set(i, { conds: inner, join: jn })} />
						</div>,
					];
				const now = c.path ? resolve(state.value, c.path) : undefined;
				return [
					chip,
					<div key={i} class="cond">
						<div class="cond-path">
							{grip(c)}
							<VariableSelect value={c.path ?? ""} onChange={(path) => set(i, { path })} />
							{(conds.length > 1 || inGroup || optional) && removeBtn(i)}
						</div>
						<div class="cond-test">
							<Select value={c.op ?? "true"} options={ops().map(([value, label]) => ({ value, label }))} onChange={(op) => set(i, { op })} />
							{needsValue(c.op ?? "true") &&
								(macro ? (
									<TemplateInput value={c.value ?? ""} label={t("editor.value_2")} set={(value) => set(i, { value })} />
								) : (
									<input
										value={c.value ?? ""}
										placeholder={t("editor.value_2")}
										aria-label={t("editor.value_2")}
										onInput={(e) => set(i, { value: e.currentTarget.value })}
									/>
								))}
						</div>
						{c.path && <span class="cond-now">{t("logic.now_value", { value: formatValue(now, c.path) })}</span>}
					</div>,
				];
			})}
			{mixed && <span class="hint">{t("logic.and_before_or")}</span>}
			<div class="cond-add">
				{(macro || optional) &&
					!flat &&
					!inGroup &&
					(Object.keys(QUICK) as Quick[])
						.filter((k) => (k === "app" ? !onServer() : macro))
						.map((k) => (
							<button type="button" key={k} class="btn dashed small" data-quick={k} onClick={() => put(QUICK[k].make())}>
								<Icon name={QUICK[k].icon} size={14} />
								{t(`logic.quick_${k}`)}
							</button>
						))}
				<button type="button" class="btn dashed small" ref={zone({ accepts: takes, drop: (c) => c.kind === "cond" && put(c.item) })} onClick={() => put(blank())}>
					<Icon name="plus" size={14} />
					{t("editor.condition")}
				</button>
				{!flat && (
					<button
						type="button"
						class="btn dashed small"
						title={t("logic.group_hint")}
						ref={zone({ accepts: (c) => c.kind === "cond", drop: (c) => c.kind === "cond" && put({ join: other, conds: [c.item] }) })}
						onClick={() => put({ join: other, conds: [blank(), blank()] })}>
						<Icon name="layers" size={14} />
						{t("logic.group")}
					</button>
				)}
				{onVision && (
					<button type="button" class="btn dashed small" disabled={conds.filter((c) => c.vision).length >= 8} onClick={onVision}>
						<Icon name="eye" size={14} />
						{t("vision.add_condition")}
					</button>
				)}
			</div>
		</div>
	);
}

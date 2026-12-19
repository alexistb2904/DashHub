import { useEffect, useState } from "preact/hooks";
import { locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { resolve } from "../core/logic";
import { CORE_WIDGETS, translateField } from "../core/registry";
import { actionMeta, api, controlMeta, deck, hosting, ink, say, state, type Action, type Field, type Widget } from "../core/store";
import { MAX_LABELS } from "../widgets/labels";
import { actionLabels } from "./catalog";
import { drops, grab, zone, type Carry } from "./drag";
import { Fields, formatValue, VariableSelect, varLabel } from "./Fields";
import { machineLabel, machineOf, remoteMeta } from "./machines";
import { currentPage, dialTop } from "./model";
import { loadPin, pinSet } from "./Pin";
import { Palette } from "./Palette";
import { saveAsSequence } from "./Sequences";
import { reopen, settingsJump } from "./Settings";
import { Modal, Select, Switch } from "./ui";

import type { ComponentChildren } from "preact";
import type { VisionSource } from "./VisionAutomation";

// A condition, or a group of them (conds and join) tested as one. link ties it to the one before, join of the list when unset.
export type Cond = { path?: string; op?: string; value?: string; vision?: VisionSource; join?: "and" | "or"; link?: "and" | "or"; conds?: Cond[] };
type Branch = { join?: "and" | "or"; conds: Cond[]; then: Action[] };
type Values = Record<string, any>;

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
const sliderLook = (): Field[] =>
	CORE_WIDGETS.find((m) => m.type === "slider")!
		.fields.filter((f) => f.key === "design" || f.key === "direction" || f.key === "showValue")
		.map((f) => translateField(f.key === "direction" ? { ...f, choices: f.choices!.filter(([v]) => v !== "auto"), default: "h" } : f));
const defaultsOf = (fields: Field[]) => Object.fromEntries(fields.filter((f) => f.default !== undefined).map((f) => [f.key, f.default]));
export const isGroup = (c: Cond) => Array.isArray(c.conds);
const blank = (): Cond => ({ path: "", op: "true" });
const metaOf = (id: string) => actionMeta.value.get(id) ?? remoteMeta(id);
const make = (id: string): Action | undefined => {
	const meta = metaOf(id);
	return meta && { do: meta.id, ...defaultsOf(meta.fields) };
};
const actionOf = (c: Carry) => (c.kind === "action" ? c.item : c.kind === "new" ? make(c.id) : undefined);
const takesAction = (c: Carry) => c.kind === "action" || c.kind === "new";

function show(v: unknown): string {
	if (Array.isArray(v))
		return v
			.map((x) => (typeof x === "object" && x ? (x.label ?? x.value ?? "") : String(x)))
			.filter(Boolean)
			.join(", ");
	return String(v);
}

export function condText(c: Cond) {
	const op = ops().find(([k]) => k === c.op)?.[1] ?? c.op;
	return c.path ? `${varLabel(c.path)} ${op}${needsValue(c.op ?? "true") ? ` ${c.value ?? ""}` : ""}` : t("logic.condition_to_pick");
}

export function condsText(conds: Cond[], join?: string): string {
	return conds
		.map((c) => ({ c, text: isGroup(c) ? (c.conds!.length ? `(${condsText(c.conds!, c.join)})` : "") : c.path ? condText(c) : "" }))
		.filter((x) => x.text)
		.map((x, i) => (i ? ` ${t((x.c.link ?? join) === "or" ? "logic.or" : "logic.and")} ${x.text}` : x.text))
		.join("");
}

// The wait action keeps milliseconds, people read and type seconds.
const seconds = (ms: unknown) => (Number(ms) / 1000).toLocaleString(locale(), { maximumFractionDigits: 2 });

export function summarize(a: Action): string {
	if (a.do === "flow.if") {
		const first = branchesOf(a).branches[0];
		return first ? `${t("logic.if")} ${condsText(first.conds, first.join) || t("logic.condition_to_pick")}` : "";
	}
	if (a.do === "flow.call") return deck.value?.sequences?.find((s) => s.id === a.sequence)?.name ?? t("sequences.sequence_missing");
	if (a.do === "flow.repeat") {
		const k = (a.actions ?? []).length;
		return t(k === 1 ? "logic.n_times_1_action" : "logic.n_times_k_actions", { n: a.times ?? 2, k });
	}
	if (a.do === "flow.delay") return `${seconds(a.ms ?? 500)} s`;
	const meta = metaOf(a.do);
	if (!meta) return "";
	return meta.fields
		.filter((f) => !["actions", "branches"].includes(f.kind))
		.map((f) => {
			const v = a[f.key];
			if (v === undefined || v === null || v === "" || (Array.isArray(v) && !v.length)) return "";
			if (f.kind === "buttons")
				return (v as { label?: string }[])
					.map((b) => b?.label)
					.filter(Boolean)
					.join(" / ");
			if (f.kind === "bool") return v ? f.label : "";
			if (f.kind === "select" || f.kind === "variant") return f.choices?.find(([k]) => String(k) === String(v))?.[1] ?? show(v);
			if (f.kind === "keys") return String(v).split("+").join(" + ");
			if (f.kind === "app" || f.kind === "path") return String(v).split(/[\\/]/).pop() ?? "";
			return show(v);
		})
		.filter(Boolean)
		.join(" · ");
}

export const root: { add?: (id: string) => void } = {};

export function ActionList({
	actions,
	onChange,
	nested,
	inSequence,
	onSlider,
	currentSlider,
	children,
}: {
	actions: Action[];
	onChange: (v: Action[]) => void;
	nested?: boolean;
	inSequence?: string;
	onSlider?: (id: string) => void;
	currentSlider?: string;
	children?: ComponentChildren;
}) {
	const [naming, setNaming] = useState<string | null>(null);
	const [fresh, setFresh] = useState<number | null>(null);
	const [version, setVersion] = useState(0);
	const [picking, setPicking] = useState<boolean | string>(false);
	const replacement = typeof picking === "string" ? picking : undefined;
	const insert = (a: Action, at = actions.length) => {
		const next = [...actions];
		next.splice(at, 0, a);
		onChange(next);
		if (at < actions.length) setVersion(version + 1);
	};
	const add = (id: string, at = actions.length) => {
		const a = make(id);
		if (!a) return;
		insert(a, at);
		setFresh(at);
	};
	const put = (c: Carry, at: number) => {
		if (c.kind === "new") add(c.id, at);
		else if (c.kind === "action") insert(c.item, at);
	};
	useEffect(() => {
		if (nested) return;
		root.add = add;
		return () => {
			if (root.add === add) root.add = undefined;
		};
	});
	const patch = (i: number, a: Action) => onChange(actions.map((x, j) => (j === i ? a : x)));
	return (
		<div class={`acts${nested ? " nested" : ""}`} ref={zone({ items: ":scope > .act", accepts: takesAction, drop: put })}>
			{actions.map((a, i) => (
				<ActionCard
					key={`${drops.n}-${version}-${i}`}
					a={a}
					startOpen={fresh === i}
					onChange={(x) => patch(i, x)}
					onRemove={() => onChange(actions.filter((_, j) => j !== i))}
				/>
			))}
			{children}
			<div class="acts-foot">
				<button type="button" class="btn dashed" ref={zone({ accepts: takesAction, drop: (c) => put(c, actions.length) })} onClick={() => setPicking(true)}>
					<Icon name="plus" size={14} />
					{t("editor.add_an_action")}
				</button>
				{!nested && actions.length > 0 && (
					<button
						type="button"
						class="btn"
						onClick={async () => {
							const out = await api("POST", "/api/admin/run", { actions }).catch((e) => ({ errors: [e.message] }));
							say(out.errors?.length ? out.errors[0] : t(hosting.value === "server" ? "automate.ran_by_server" : "editor.actions_ran_on_the_pc"));
						}}>
						<Icon name="play" size={14} />
						{t("editor.try_it")}
					</button>
				)}
				{!nested && !inSequence && actions.length > 0 && !(actions.length === 1 && actions[0].do === "flow.call") && naming === null && (
					<button type="button" class="btn ghost" onClick={() => setNaming("")}>
						<Icon name="copy" size={14} />
						{t("sequences.save_as_sequence")}
					</button>
				)}
			</div>
			{picking && (
				<Modal
					title={t(replacement ? "logic.replace_slider" : "editor.add_an_action")}
					onClose={() => setPicking(false)}
					footer={
						replacement && (
							<>
								<button type="button" class="btn ghost" autofocus onClick={() => setPicking(true)}>
									{t("profiles.cancel")}
								</button>
								<button
									type="button"
									class="btn"
									onClick={() => {
										onSlider?.(replacement);
										setPicking(false);
									}}>
									{t("editor.confirm")}
								</button>
							</>
						)
					}>
					{replacement ? (
						<p>
							{t("logic.replacing_the_slider_resets_its_settings", {
								current: controlMeta.value.get(currentSlider ?? "")?.label ?? currentSlider,
								next: controlMeta.value.get(replacement)?.label ?? replacement,
							})}
						</p>
					) : (
						<Palette
							autofocus
							onSlider={
								onSlider &&
								((id) => {
									if (currentSlider && currentSlider !== id) setPicking(id);
									else {
										onSlider(id);
										setPicking(false);
									}
								})
							}
							onPick={(pick) => {
								add(pick.id);
								setPicking(false);
							}}
						/>
					)}
				</Modal>
			)}
			{naming !== null && (
				<form
					class="row seq-name"
					onSubmit={(e) => {
						e.preventDefault();
						onChange(saveAsSequence(naming, actions));
						setNaming(null);
						say(t("sequences.saved_reuse_it"));
					}}>
					<input
						autofocus
						value={naming}
						placeholder={t("sequences.sequence_name")}
						aria-label={t("sequences.sequence_name")}
						onInput={(e) => setNaming(e.currentTarget.value)}
					/>
					<button type="submit" class="btn" disabled={!naming.trim()}>
						{t("sequences.save")}
					</button>
					<button type="button" class="btn ghost" onClick={() => setNaming(null)}>
						{t("profiles.cancel")}
					</button>
				</form>
			)}
		</div>
	);
}

type CardProps = { a: Action; startOpen: boolean; onChange: (a: Action) => void; onRemove: () => void };

function ActionCard({ a, startOpen, onChange, onRemove }: CardProps) {
	const meta = metaOf(a.do);
	const label = actionLabels.value.get(a.do) ?? (meta && !actionMeta.value.has(a.do) ? `${machineLabel(machineOf(a.do))} · ${meta.label}` : meta?.label);
	const block = a.do === "flow.if" || a.do === "flow.repeat";
	const [open, setOpen] = useState(startOpen || block);
	const [noting, setNoting] = useState(Boolean(a.note));
	const sum = summarize(a);
	let body = null;
	if (a.do === "flow.if") body = <IfBlock a={a} onChange={onChange} />;
	else if (a.do === "flow.repeat") {
		body = (
			<>
				<label class="act-inline">
					<span>{t("logic.repeat")}</span>
					<input
						type="number"
						min={1}
						max={50}
						value={a.times ?? 2}
						aria-label={t("logic.number_of_repeats")}
						onInput={(e) => onChange({ ...a, times: Math.min(50, Math.max(1, Number(e.currentTarget.value) || 1)) })}
					/>
					<span>{t("logic.times")}</span>
				</label>
				<ActionList nested actions={a.actions ?? []} onChange={(actions) => onChange({ ...a, actions })} />
			</>
		);
	} else if (a.do === "flow.delay") {
		body = (
			<label class="act-inline">
				<input
					key={a.ms}
					type="text"
					inputMode="decimal"
					defaultValue={seconds(a.ms ?? 500)}
					aria-label={t("automate.seconds")}
					onInput={(e) => onChange({ ...a, ms: Math.round(Math.min(10, Math.max(0, Number(e.currentTarget.value.replace(",", ".")) || 0)) * 1000) })}
				/>
				<span>{t("automate.seconds")}</span>
			</label>
		);
	} else if (meta?.fields.length) {
		body = <Fields fields={meta.fields} values={a} onChange={(p: Values) => onChange({ ...a, ...p })} />;
	}
	return (
		<div class={`act${a.off ? " off" : ""}${block ? " block" : ""}`}>
			<div class="act-row">
				<span
					class="act-grip"
					title={t("logic.drag_to_move")}
					onPointerDown={(e) => {
						const card = e.currentTarget.closest<HTMLElement>(".act")!;
						grab(e, { kind: "action", item: a }, card, card.querySelector<HTMLElement>(".act-row")!);
					}}>
					<Icon name="grip" size={16} />
				</span>
				<Switch
					checked={!a.off}
					label={t("logic.action_on")}
					onChange={(on) => onChange({ ...a, off: on ? undefined : true, review: on ? undefined : a.review, todo: on ? undefined : a.todo })}
				/>
				<button type="button" class="act-main" aria-expanded={open} disabled={!body} onClick={() => setOpen(!open)}>
					<Icon name={meta?.icon ?? "alert"} size={16} />
					<span class="act-name" title={label}>
						{label ?? t("editor.action_unavailable_id", { id: a.do })}
					</span>
					{a.review && (
						<span class="act-review" role="img" aria-label={t("sequences.imported_check_it")} title={t("sequences.imported_review_hint")}>
							<Icon name="shield" size={14} />
						</span>
					)}
					<span class="act-sum" title={sum}>
						{sum}
					</span>
					{body && (
						<span class={`act-chev${open ? " open" : ""}`}>
							<Icon name="chevron-right" size={14} />
						</span>
					)}
				</button>
				<button
					type="button"
					class={`mini act-notebtn${noting ? " on" : ""}`}
					aria-label={t("logic.note")}
					title={t("logic.note")}
					aria-pressed={noting}
					onClick={() => {
						if (noting && a.note) onChange({ ...a, note: undefined });
						setNoting(!noting);
					}}>
					<Icon name="note" size={14} />
				</button>
				<button type="button" class="mini danger" aria-label={t("editor.remove_action")} title={t("editor.remove_action")} onClick={onRemove}>
					<Icon name="trash" size={14} />
				</button>
			</div>
			{noting && (
				<input
					class="act-note"
					placeholder={t("logic.a_note_for_yourself_never_run")}
					aria-label={t("logic.note")}
					value={a.note ?? ""}
					onInput={(e) => onChange({ ...a, note: e.currentTarget.value || undefined })}
				/>
			)}
			{open && body && <div class="act-body">{body}</div>}
		</div>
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
							{needsValue(c.op ?? "true") && (
								<input
									value={c.value ?? ""}
									placeholder={t("editor.value_2")}
									aria-label={t("editor.value_2")}
									onInput={(e) => set(i, { value: e.currentTarget.value })}
								/>
							)}
						</div>
						{c.path && <span class="cond-now">{t("logic.now_value", { value: formatValue(now, c.path) })}</span>}
					</div>,
				];
			})}
			{mixed && <span class="hint">{t("logic.and_before_or")}</span>}
			<div class="cond-add">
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

function branchesOf(a: Action): { branches: Branch[]; otherwise: Action[] | undefined } {
	const branches: Branch[] =
		Array.isArray(a.branches) && a.branches.length
			? a.branches.map((b: Branch) => ({ join: b.join, conds: b.conds?.length ? b.conds : [blank()], then: b.then ?? [] }))
			: [{ join: "and", conds: [{ path: a.path ?? "", op: a.op ?? "true", value: a.value }], then: a.then ?? [] }];
	return { branches, otherwise: Array.isArray(a.else) ? a.else : undefined };
}

function IfBlock({ a, onChange }: { a: Action; onChange: (a: Action) => void }) {
	const { branches, otherwise } = branchesOf(a);
	const save = (b: Branch[], e: Action[] | undefined) => {
		const { path: _p, op: _o, value: _v, then: _t, ...rest } = a;
		onChange({ ...rest, branches: b, else: e });
	};
	const setBranch = (i: number, patch: Partial<Branch>) =>
		save(
			branches.map((b, k) => (k === i ? { ...b, ...patch } : b)),
			otherwise
		);
	return (
		<div class="if">
			{branches.map((b, i) => (
				<section key={i} class="if-branch">
					<header class="if-head">
						<span class="if-kw">{i === 0 ? t("logic.if") : t("logic.else_if")}</span>
						{i > 0 && (
							<button
								type="button"
								class="mini"
								aria-label={t("logic.remove_this_else_if")}
								onClick={() =>
									save(
										branches.filter((_, k) => k !== i),
										otherwise
									)
								}>
								<Icon name="x" size={14} />
							</button>
						)}
					</header>
					<CondList conds={b.conds} join={b.join} onChange={(conds, join) => setBranch(i, { conds, join })} />
					<span class="if-kw then">{t("logic.then")}</span>
					<ActionList nested actions={b.then} onChange={(then) => setBranch(i, { then })} />
				</section>
			))}
			{otherwise !== undefined && (
				<section class="if-branch">
					<header class="if-head">
						<span class="if-kw">{t("logic.else")}</span>
						<button type="button" class="mini" aria-label={t("logic.remove_the_else")} onClick={() => save(branches, undefined)}>
							<Icon name="x" size={14} />
						</button>
					</header>
					<ActionList nested actions={otherwise} onChange={(e) => save(branches, e)} />
				</section>
			)}
			<div class="if-add">
				<button
					type="button"
					class="btn dashed small"
					onClick={() => save([...branches, { join: "and", conds: [blank()], then: [] }], otherwise)}
					ref={zone({
						accepts: (c) => c.kind === "cond" || takesAction(c),
						drop: (c) => {
							const act = actionOf(c);
							save([...branches, { join: "and", conds: [c.kind === "cond" ? c.item : blank()], then: act ? [act] : [] }], otherwise);
						},
					})}>
					<Icon name="plus" size={14} />
					{t("logic.else_if")}
				</button>
				{otherwise === undefined && (
					<button
						type="button"
						class="btn dashed small"
						onClick={() => save(branches, [])}
						ref={zone({
							accepts: takesAction,
							drop: (c) => {
								const act = actionOf(c);
								if (act) save(branches, [act]);
							},
						})}>
						<Icon name="plus" size={14} />
						{t("logic.else")}
					</button>
				)}
			</div>
		</div>
	);
}

const GESTURES: [keyof Widget & string, string, string][] = [
	["actions", "logic.tap", ""],
	["holdActions", "logic.long_press", "logic.keep_your_finger_down_for_the"],
	["doubleActions", "logic.double_tap", "logic.two_quick_taps_when_this_list"],
];

const CONFIRM_OF: Record<string, string> = { actions: "confirm", holdActions: "holdConfirm", doubleActions: "doubleConfirm" };

function PinMissing() {
	useEffect(loadPin, []);
	if (pinSet.value !== false) return null;
	return (
		<p class="hint warn" role="status">
			<Icon name="alert" size={16} />
			<span>{t("logic.pin_missing")}</span>
			<button
				type="button"
				class="btn small"
				onClick={() => {
					settingsJump.value = { tab: "general", id: "pin" };
					reopen("settings");
				}}>
				{t("logic.pin_set")}
			</button>
		</p>
	);
}

const TURNS: typeof GESTURES = [
	["leftActions", "streamdeck.turn_left", "streamdeck.turn_hint"],
	["rightActions", "streamdeck.turn_right", "streamdeck.turn_hint"],
];

function namedAfter(w: Widget, key: string, next: Action[]): Values {
	const meta = key === "actions" && w.type === "button" && !w.actions?.length && next[0] ? metaOf(next[0].do) : undefined;
	if (!meta) return {};
	return {
		...(w.label === t("editor.button") && !w.labels?.length ? { label: meta.short || meta.label } : {}),
		...(w.icon === "star" && meta.icon ? { icon: meta.icon } : {}),
	};
}

export function Gestures({ w, onChange, hold, confirms }: { w: Widget; onChange: (patch: Values) => void; hold?: ComponentChildren; confirms?: Field[] }) {
	const [tab, setTab] = useState(0);
	const gestures = w.y >= dialTop(currentPage()) ? [...GESTURES, ...TURNS] : GESTURES;
	const [key, , hint] = gestures[tab] ?? gestures[0];
	const canShowSlider = w.type === "button" && key === "holdActions";
	const slider = canShowSlider ? w.holdSlider : undefined;
	const meta = controlMeta.value.get(slider?.control);
	const count = (k: string) => (w[k]?.length ?? 0) + Number(w.type === "button" && k === "holdActions" && !!w.holdSlider?.control);
	return (
		<div class="gestures">
			<div class="segmented" role="tablist" aria-label={t("logic.gesture")}>
				{gestures.map(([k, label], i) => (
					<button type="button" key={k} role="tab" aria-selected={i === tab} class={i === tab ? "on" : ""} onClick={() => setTab(i)}>
						{t(label)}
						{count(k) > 0 && <span class="badge">{count(k)}</span>}
					</button>
				))}
			</div>
			{hint && <span class="hint">{t(hint)}</span>}
			<ActionList
				key={key}
				actions={w[key] ?? []}
				onChange={(v) => onChange({ [key]: v, ...namedAfter(w, key, v) })}
				currentSlider={slider?.control}
				onSlider={
					canShowSlider
						? (control) => {
								const picked = controlMeta.value.get(control);
								if (picked && slider?.control !== control)
									onChange({
										holdSlider: { control, ...defaultsOf(picked.fields), design: slider?.design, direction: slider?.direction, showValue: slider?.showValue },
									});
							}
						: undefined
				}>
				{slider?.control && (
					<div class="act">
						<div class="act-row">
							<span class="act-main">
								<Icon name="sliders" size={16} />
								<span class="act-name">{meta?.label ?? slider.control}</span>
							</span>
							<button
								type="button"
								class="mini danger"
								aria-label={t("editor.remove_name", { name: t("editor.slider") })}
								onClick={() => onChange({ holdSlider: undefined })}>
								<Icon name="trash" size={14} />
							</button>
						</div>
						<div class="act-body">
							<Fields fields={[...(meta?.fields ?? []), ...sliderLook()]} values={slider} onChange={(patch) => onChange({ holdSlider: { ...slider, ...patch } })} />
						</div>
					</div>
				)}
			</ActionList>
			{key === "holdActions" && hold}
			{confirms && CONFIRM_OF[key] && (w[key]?.length ?? 0) > 0 && (
				<>
					<Fields fields={confirms.filter((f) => f.key === CONFIRM_OF[key])} values={w} onChange={onChange} />
					{w[CONFIRM_OF[key]] === "pin" && <PinMissing />}
				</>
			)}
		</div>
	);
}

const look = (w: Widget): Field[] => [
	{ key: "label", label: t("editor.text_shown"), kind: "template" },
	...(w.labels ?? []).slice(1, MAX_LABELS).map((_: unknown, i: number): Field => ({ key: `label${i + 2}`, label: t("hub.text_n", { n: i + 2 }), kind: "template" })),
	{ key: "icon", label: t("editor.icon"), kind: "icon" },
	{ key: "color", label: t("editor.background_color"), kind: "bgcolor", source: "on" },
	{
		key: "active",
		label: t("editor.on_or_off"),
		kind: "select",
		choices: [
			["", t("editor.dont_change")],
			["on", t("editor.on")],
			["off", t("editor.off")],
		],
	},
];

function KeyPreview({ bg, icon, label, on }: { bg?: string; icon?: string; label?: string; on?: boolean }) {
	return (
		<span class={`state-key${on ? " on" : ""}`} style={ink(bg, on)} aria-hidden="true">
			{icon && <Icon name={icon} size={18} />}
			{label && <span>{label}</span>}
		</span>
	);
}

export function States({ w, onChange }: { w: Widget; onChange: (patch: Values) => void }) {
	const rules: Values[] = w.rules ?? [];
	const cycle = Boolean(w.cycle);
	const set = (i: number, p: Values) => onChange({ rules: rules.map((r, k) => (k === i ? { ...r, ...p } : r)) });
	return (
		<div class="states">
			<div class="field inline">
				<span class="label">{t("hub.next_state_on_each_tap")}</span>
				<Switch checked={cycle} label={t("hub.next_state_on_each_tap")} onChange={(v) => onChange({ cycle: v || undefined })} />
			</div>
			<span class="hint">{cycle ? t("logic.each_tap_moves_to_the_next") : t("logic.the_first_state_whose_condition_is")}</span>
			<div class="state">
				<div class="state-head">
					<KeyPreview bg={w.bg} icon={w.icon} label={w.showLabel === false ? "" : w.label} />
					<span class="state-name">{t("editor.default")}</span>
				</div>
				<span class="hint">{t("logic.the_buttons_base_look_set_in")}</span>
			</div>
			{rules.map((r, i) => {
				const conds: Cond[] = r.conds ?? (r.path !== undefined ? [{ path: r.path, op: r.op ?? "true", value: r.value }] : [{ path: "", op: "true" }]);
				const values = { ...r, active: r.active === true ? "on" : r.active === false ? "off" : "" };
				return (
					<div key={i} class="state">
						<div class="state-head">
							<KeyPreview bg={r.color} icon={r.icon || w.icon} label={r.label || w.label} on={r.active === true && !r.color} />
							<input
								class="state-name"
								value={r.name ?? ""}
								placeholder={t("logic.state_n", { n: i + 2 })}
								aria-label={t("logic.state_name")}
								onInput={(e) => set(i, { name: e.currentTarget.value || undefined })}
							/>
							<button type="button" class="mini danger" aria-label={t("logic.remove_the_state")} onClick={() => onChange({ rules: rules.filter((_, k) => k !== i) })}>
								<Icon name="trash" size={14} />
							</button>
						</div>
						{!cycle && (
							<>
								<span class="if-kw">{t("logic.when")}</span>
								<CondList
									conds={conds}
									join={r.join}
									onChange={(c, join) => {
										const { path: _p, op: _o, value: _v, ...rest } = r;
										onChange({ rules: rules.map((x, k) => (k === i ? { ...rest, conds: c, join } : x)) });
									}}
								/>
							</>
						)}
						<Fields
							fields={look(w)}
							values={values}
							onChange={(p: Values) => set(i, "active" in p ? { active: p.active === "on" ? true : p.active === "off" ? false : undefined } : p)}
						/>
					</div>
				);
			})}
			<button type="button" class="btn dashed" onClick={() => onChange({ rules: [...rules, { conds: [{ path: "", op: "true" }] }] })}>
				<Icon name="plus" size={14} />
				{t("logic.add_a_state")}
			</button>
		</div>
	);
}

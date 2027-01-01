import { Fragment } from "preact";
import { useId, useRef } from "preact/hooks";
import { paint } from "../../core/appearance";
import { locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { resolve } from "../../core/logic";
import { actionMeta, api, controlMeta, deck, everyPage, playSound, say, state, type Action, type Field } from "../../core/store";
import { allWidgets } from "../../widgets/definitions";
import { keyLabels, LABEL_SPOTS, MAX_LABELS, storeLabels, type KeyLabel } from "../../widgets/labels";
import { editorPlugins, nameOf } from "../catalog";
import { alphabetical } from "../library/groups";
import { CodeField } from "../code/Code";
import { AppField, ProcessField } from "./AppField";
import { BanksField } from "./BanksField";
import { DevicesField } from "./DevicesField";
import { ColumnsField, ItemKeyField, NamedColorsField, PaletteField, StepsField } from "./ChartFields";
import { FolderField, FoldersField } from "./FolderField";
import { GameEditField } from "./GameEditor";
import { GameLibrariesField } from "./GameLibraries";
import { HtmlActions, HtmlPaths, HtmlSettings } from "../code/HtmlWidget";
import { HtmlListing, HtmlNeeds, HtmlSystems } from "../code/Requirements";
import { IconField } from "./IconField";
import { InstallsField } from "./InstallsField";
import { KeysField } from "./KeysField";
import { ManagerField } from "./ManagerField";
import { AmbientField } from "./AmbientField";
import { CorrectionField } from "./CorrectionField";
import { LeadField } from "./LeadField";
import { LevelsField } from "./LevelsField";
import { CondList, type Cond } from "../logic/Conditions";
import { ActionList, States } from "../logic/Logic";
import { PhotoField, PhotosField } from "./PhotoField";
import { RemoteField, RemoteList } from "./RemoteField";
import { VideosField, VideoStatus } from "./VideoFields";
import { SpotField } from "../logic/Recorder";
import { ScreensField } from "./ScreensField";
import { formatValue, TemplateInput, VarButton, useVariables, VariableSelect } from "./variables";
import { ColorPop, Select, Switch, Track, type Option } from "../ui";

export type Values = Record<string, any>;
export type Change = (patch: Values) => void;

// Only https:// becomes a link, so example addresses like http://localhost stay plain text.
const linked = (text: string) =>
	text.split(/(https:\/\/\S*[^\s.,;:)])/).map((part, i) =>
		i % 2 ? (
			<a key={i} href={part} target="_blank" rel="noopener noreferrer">
				{part}
			</a>
		) : (
			part
		)
	);

const TILE_COLORS: [string, string][] = [
	["", "editor.default"],
	["transparent", "editor.color_transparent"],
	["#2a1618", "editor.red"],
	["#2b1c12", "editor.orange"],
	["#2a2212", "editor.amber"],
	["#14241a", "editor.green"],
	["#112526", "editor.teal"],
	["#141f2e", "editor.blue"],
	["#1b1b33", "editor.indigo"],
	["#251a30", "editor.purple"],
	["#2c1826", "editor.pink"],
	["#2a2a2d", "editor.gray"],
	["#f2efec", "editor.white"],
];
const TEXT_COLORS: [string, string][] = [
	["", "editor.color_auto"],
	["#ffffff", "editor.white"],
	["#1d1a19", "editor.black"],
	["#ef6b5b", "editor.red"],
	["#f2a65a", "editor.orange"],
	["#f5c451", "editor.amber"],
	["#7fd49b", "editor.green"],
	["#6fd0d6", "editor.teal"],
	["#7fb6f5", "editor.blue"],
	["#b79cf2", "editor.purple"],
	["#f29bc4", "editor.pink"],
];
const ON_COLORS: [string, string][] = [
	["", "editor.accent"],
	["transparent", "editor.color_transparent"],
	["#6b1a22", "editor.red"],
	["#6b3413", "editor.orange"],
	["#5c4a12", "editor.amber"],
	["#1c5133", "editor.green"],
	["#145055", "editor.teal"],
	["#1c3f6e", "editor.blue"],
	["#2f2f7a", "editor.indigo"],
	["#4c2470", "editor.purple"],
	["#6b1d4d", "editor.pink"],
	["#4a4a50", "editor.gray"],
	["#f2efec", "editor.white"],
];

const defaultsOf = (fields: Field[]) => Object.fromEntries(fields.filter((f) => f.default !== undefined).map((f) => [f.key, f.default]));
export const toOptions = (choices: [any, string, string?][] = []): Option[] => choices.map(([value, label, group]) => ({ value: String(value), label, group }));

export function visibleFields(all: Field[], values: Values) {
	// A field with `when` only makes sense while the switch it names is on, or, written "key=a|b", while that field holds one of those values.
	const shown = (when: string) => {
		const [key, wanted] = when.split("=");
		const value = values[key] ?? all.find((x) => x.key === key)?.default;
		return wanted === undefined ? Boolean(value) : wanted.split("|").includes(String(value ?? ""));
	};
	return all.filter((f) => f.kind !== "hidden" && (!f.when || shown(f.when)));
}

// A select with `sets` fills other fields, and becomes "custom" once one of them is changed by hand.
export function withSets(fields: Field[], patch: Values): Values {
	const out = { ...patch };
	for (const f of fields) {
		if (!f.sets) continue;
		if (f.key in patch) Object.assign(out, f.sets[patch[f.key]]);
		else if (Object.values(f.sets).some((set) => Object.keys(set).some((key) => key in patch))) out[f.key] = "custom";
	}
	return out;
}

export function Fields({ fields: all, values, onChange: send }: { fields: Field[]; values: Values; onChange: Change }) {
	const fields = visibleFields(all, values);
	const onChange: Change = (patch) => send(withSets(all, patch));
	const advanced = fields.filter((f) => f.advanced);
	return (
		<div class="fields">
			{fields
				.filter((f) => !f.advanced)
				.map((f) => (
					<Fragment key={f.key}>
						{f.section && <h5 class="fields-section">{f.section}</h5>}
						<FieldRow field={f} values={values} onChange={onChange} />
					</Fragment>
				))}
			{advanced.length > 0 && (
				<details class="advanced">
					<summary>
						{t("editor.advanced_options")}
						<Icon name="chevron-down" size={14} />
					</summary>
					<div class="fields">
						{advanced.map((f) => (
							<FieldRow key={f.key} field={f} values={values} onChange={onChange} />
						))}
					</div>
				</details>
			)}
		</div>
	);
}

const TEMPLATED = ["text", "title", "body", "value"];
const MAX_BUTTONS = 3;

type Choice = { label: string; actions: Action[] };

function ButtonsField({ field: f, value, set }: { field: Field; value: Choice[]; set: (v: Choice[]) => void }) {
	const patch = (i: number, next: Partial<Choice>) => set(value.map((b, k) => (k === i ? { ...b, ...next } : b)));
	return (
		<div class="field">
			<span class="label">{f.label}</span>
			<div class="if">
				{value.map((b, i) => (
					<section key={i} class="if-branch">
						<header class="if-head">
							<input
								type="text"
								value={b.label ?? ""}
								maxLength={40}
								placeholder={t("logic.button_text")}
								aria-label={t("logic.button_text")}
								onInput={(e) => patch(i, { label: e.currentTarget.value })}
							/>
							<button type="button" class="mini" aria-label={t("logic.remove_this_button")} onClick={() => set(value.filter((_, k) => k !== i))}>
								<Icon name="x" size={14} />
							</button>
						</header>
						<ActionList nested actions={b.actions ?? []} onChange={(actions) => patch(i, { actions })} />
					</section>
				))}
				{value.length < MAX_BUTTONS && (
					<div class="if-add">
						<button type="button" class="btn dashed small" onClick={() => set([...value, { label: "", actions: [] }])}>
							<Icon name="plus" size={14} />
							{t("logic.add_a_button")}
						</button>
					</div>
				)}
			</div>
			{f.help && <span class="hint">{linked(f.help)}</span>}
		</div>
	);
}

export type Range = Field & { min?: number; max?: number; step?: number; plus?: string; minus?: string; zero?: string; percent?: boolean };

export function rangeText(x: Range, v: number) {
	const digits = (x.step ?? 0.1) >= 1 ? 0 : 1;
	if (x.percent) return v.toLocaleString(locale(), { style: "percent" });
	if (v === 0 && x.zero) return x.zero;
	return `${Math.abs(v).toLocaleString(locale(), { minimumFractionDigits: digits, maximumFractionDigits: digits })} ${v < 0 ? (x.minus ?? "") : (x.plus ?? "")}`;
}

function FieldRow({ field: f, values, onChange }: { field: Field; values: Values; onChange: Change }) {
	const variables = useVariables();
	const value = values[f.key] ?? f.unset ?? f.default;
	const set = (v: unknown) => onChange({ [f.key]: v });
	const id = `f-${useId().replace(/[^a-z0-9]/gi, "")}`;
	const box = useRef<HTMLInputElement | HTMLTextAreaElement>(null);
	if (f.kind === "bool") {
		return (
			<>
				<div class="field inline">
					<span class="label">{f.label}</span>
					<Switch checked={Boolean(value)} onChange={set} label={f.label} />
				</div>
				{f.help && <span class="hint">{linked(f.help)}</span>}
			</>
		);
	}
	if (f.kind === "actions") {
		return (
			<div class="field">
				<span class="label">{f.label}</span>
				<ActionList actions={value ?? []} onChange={set} />
			</div>
		);
	}
	if (f.kind === "htmlsettings") return <HtmlSettings field={f} values={values} onChange={onChange} />;
	if (f.kind === "htmlpaths") return <HtmlPaths field={f} values={values} onChange={onChange} />;
	if (f.kind === "htmlneeds") return <HtmlNeeds field={f} values={values} onChange={onChange} />;
	if (f.kind === "htmlos") return <HtmlSystems field={f} values={values} onChange={onChange} />;
	if (f.kind === "htmllisting") return <HtmlListing field={f} values={values} onChange={onChange} />;
	if (f.kind === "htmlactions") return <HtmlActions field={f} values={values} onChange={onChange} />;
	if (f.kind === "buttons") return <ButtonsField field={f} value={Array.isArray(value) ? value : []} set={set} />;
	if (f.kind === "rules") {
		return (
			<div class="field">
				<span class="label">{f.label}</span>
				<States w={values as any} onChange={onChange} />
			</div>
		);
	}
	if (f.kind === "labels") return <LabelsField field={f} values={values} onChange={onChange} />;
	if (f.kind === "control") return <ControlField value={value ?? ""} values={values} onChange={onChange} />;
	if (f.kind === "videostatus") return <VideoStatus />;
	if (f.kind === "gamelibs") return <GameLibrariesField field={f} value={Array.isArray(value) ? value : []} set={set} />;
	if (f.kind === "gameedit") return <GameEditField field={f} />;
	if (f.kind === "installs") return <InstallsField field={f} />;
	if (f.kind === "manager") return <ManagerField field={f} />;
	if (f.kind === "levels") return <LevelsField field={f} value={Array.isArray(value) ? value : []} values={values} set={set} />;
	if (f.kind === "banks") return <BanksField field={f} value={value && typeof value === "object" ? value : {}} set={set} />;
	if (f.kind === "lead") return <LeadField field={f} value={value} set={set} />;
	if (f.kind === "correction") return <CorrectionField field={f} value={value && typeof value === "object" ? value : {}} set={set} />;
	if (f.kind === "ambient") return <AmbientField field={f} value={value && typeof value === "object" ? value : {}} values={values} set={set} />;
	if (f.kind === "screens") return <ScreensField field={f} value={Array.isArray(value) ? value : []} values={values} set={set} />;
	if (f.kind === "order") return <OrderField field={f} value={Array.isArray(value) ? value : []} set={set} />;
	if (f.kind === "link") {
		return (
			<div class="field">
				<a class="btn" href={f.url} target="_blank" rel="noopener">
					<Icon name="external" size={16} />
					{f.label}
				</a>
				{f.help && <span class="hint">{linked(f.help)}</span>}
			</div>
		);
	}
	if (f.kind === "devices") {
		return (
			<>
				<DevicesField field={f} />
				{f.help && <span class="hint">{linked(f.help)}</span>}
			</>
		);
	}

	let control;
	switch (f.kind) {
		case "textarea":
			control = <textarea id={id} ref={box as any} rows={3} value={value ?? ""} onInput={(e) => set(e.currentTarget.value)} />;
			break;
		case "code":
			control = <CodeField id={id} label={f.label} value={value ?? ""} values={values} set={set} />;
			break;
		case "number":
			control = <input id={id} type="number" value={value ?? ""} onInput={(e) => set(e.currentTarget.value === "" ? null : Number(e.currentTarget.value))} />;
			break;
		case "datetime":
			control = (
				<input
					id={id}
					type="datetime-local"
					value={typeof value === "number" ? new Date(value - new Date(value).getTimezoneOffset() * 60000).toISOString().slice(0, 16) : ""}
					onInput={(e) => set(e.currentTarget.value ? new Date(e.currentTarget.value).getTime() : null)}
				/>
			);
			break;
		case "secret":
			control = (
				<input
					id={id}
					type="password"
					autocomplete="off"
					placeholder={!f.required && f.saved ? t("editor.leave_empty_to_keep_the_current") : undefined}
					value={value ?? ""}
					onInput={(e) => set(e.currentTarget.value)}
				/>
			);
			break;
		case "select":
			control = <Select id={id} value={String(value ?? "")} options={toOptions(f.choices)} onChange={set} custom={f.custom} />;
			break;
		case "variant":
			control = <VariantField label={f.label} value={String(value ?? "")} choices={f.choices ?? []} icons={f.icons} set={set} />;
			break;
		case "modes":
			control = <ModesField field={f} value={String(value ?? "")} set={set} />;
			break;
		case "bgcolor":
			control = <ColorField value={value ?? ""} set={set} colors={f.source === "on" ? ON_COLORS : TILE_COLORS} label={f.label} />;
			break;
		case "inkcolor":
			control = <ColorField value={value ?? ""} set={set} colors={TEXT_COLORS} label={f.label} auto />;
			break;
		case "palette":
			control = <PaletteField field={f} value={value} set={set} />;
			break;
		case "namecolors":
			control = <NamedColorsField field={f} value={value} values={values} set={set} />;
			break;
		case "steps":
			control = <StepsField field={f} value={value} set={set} />;
			break;
		case "itemkey":
			control = <ItemKeyField id={id} field={f} value={value ?? ""} values={values} set={set} />;
			break;
		case "columns":
			control = <ColumnsField field={f} value={value} values={values} set={set} />;
			break;
		case "desktop_widget":
			control = (
				<Select
					id={id}
					value={value ?? ""}
					onChange={set}
					placeholder={t("desktop.choose_widget")}
					options={everyPage()
						.filter((p) => p.monitor)
						.flatMap((p) => p.widgets.map((w) => ({ value: w.id, label: nameOf(w), icon: allWidgets().find((m) => m.type === w.type)?.icon, group: p.name })))}
				/>
			);
			break;
		case "page":
			control = (
				<Select
					id={id}
					value={value ?? ""}
					onChange={set}
					placeholder={t("editor.choose_a_page")}
					options={[
						{ value: "next", label: t("editor.next_page"), icon: "chevron-right" },
						{ value: "prev", label: t("editor.previous_page"), icon: "chevron-left" },
						...(deck.value?.pages ?? [])
							.filter((p) => p.target !== "desktop")
							.map((p) => ({ value: p.id, label: p.name, icon: p.icon, group: t("editor.your_pages") })),
					]}
				/>
			);
			break;
		case "api":
			control = (
				<>
					<Select
						id={id}
						value={value ?? ""}
						onChange={set}
						custom
						placeholder={t("editor.choose_a_request")}
						options={(deck.value?.apis ?? []).map((a) => ({
							value: a.name,
							label: a.name,
							icon: a.manual ? "send" : "refresh",
							hint: a.enabled === false ? t("editor.request_off") : (a.method ?? "GET"),
						}))}
					/>
					<span class="hint">{t("editor.requests_live_in_the_api_tab")}</span>
				</>
			);
			break;
		case "path":
			control = (
				<>
					<VariableSelect id={id} value={value ?? ""} onChange={set} lists={f.source === "list"} />
					{value && <span class="hint">{t("editor.current_value_value", { value: formatValue(resolve(state.value, value), value) })}</span>}
				</>
			);
			break;
		case "remote":
			control = f.multi ? (
				<RemoteList field={f} value={value ?? []} values={values} set={set} />
			) : (
				<RemoteField id={id} field={f} value={value ?? ""} values={values} onChange={onChange} />
			);
			break;
		case "spot":
			control = <SpotField value={value} set={set} />;
			break;
		case "condition":
			control = <ConditionField value={value} set={set} />;
			break;
		case "range": {
			const x = f as Range;
			const v = Number(value) || 0;
			control = (
				<>
					<span class="range-value">{rangeText(x, v)}</span>
					<Track
						label={f.label}
						value={v}
						min={x.min ?? 0}
						max={x.max ?? 1}
						step={x.step ?? 0.1}
						onChange={(n) => set(Math.round(n / (x.step ?? 0.1)) * (x.step ?? 0.1) === 0 ? 0 : Number((Math.round(n / (x.step ?? 0.1)) * (x.step ?? 0.1)).toFixed(2)))}
					/>
				</>
			);
			break;
		}
		case "multi":
			control = (
				<span class="chips">
					{(f.choicesFrom ? f.choicesFrom(state.value, value ?? []) : (f.choices ?? [])).map(([v, label]) => {
						const on = (value ?? []).includes(v);
						return (
							<button
								type="button"
								key={v}
								class={`chip${on ? " on" : ""}`}
								aria-pressed={on}
								onClick={() => set(on ? value.filter((x: string) => x !== v) : [...(value ?? []), v])}>
								{label}
							</button>
						);
					})}
				</span>
			);
			break;
		case "list":
			control = <ListField value={value ?? []} set={set} options={(f.source ? (resolve(state.value, f.source) ?? []) : []).map((s: string) => ({ value: s, label: s }))} />;
			break;
		case "paths":
			control = <ListField value={value ?? []} options={variables} set={set} />;
			break;
		case "entries":
			control = (
				<EntriesField
					label={f.label}
					value={value ?? []}
					columns={
						f.choices?.length
							? f.choices
							: [
									["name", t("editor.name")],
									["url", "URL"],
								]
					}
					set={set}
				/>
			);
			break;
		case "keys":
			control = <KeysField id={id} value={value ?? ""} set={set} />;
			break;
		case "app":
			control = <AppField value={value ?? ""} process={values.process ?? ""} onChange={onChange} />;
			break;
		case "process":
			control = <ProcessField value={value ?? ""} set={set} />;
			break;
		case "icon":
			control = <IconField value={value ?? ""} set={set} />;
			break;
		case "image":
			control = <PhotoField id={id} value={value ?? ""} set={set} />;
			break;
		case "images":
			control = <PhotosField id={id} value={value ?? []} set={set} />;
			break;
		case "videos":
			control = <VideosField id={id} value={value ?? []} set={set} />;
			break;
		case "folder":
			control = <FolderField id={id} value={value ?? ""} set={set} />;
			break;
		case "folders":
			control = <FoldersField id={id} label={f.label} value={value ?? []} set={set} />;
			break;
		case "sound":
			control = (
				<div class="row">
					<Select
						id={id}
						value={value ?? ""}
						onChange={set}
						options={[
							{ value: "", label: t("editor.no_sound") },
							...(actionMeta.value.get("sound.play")?.fields.find((s) => s.key === "sound")?.choices ?? [])
								.filter(([v]) => v !== "url")
								.map(([v, label]) => ({ value: v, label })),
						]}
					/>
					<button type="button" class="mini" title={t("editor.listen")} aria-label={t("editor.listen")} disabled={!value} onClick={() => playSound(value)}>
						<Icon name="play" size={16} />
					</button>
				</div>
			);
			break;
		default:
			control = (
				<input
					id={id}
					ref={box as any}
					type="text"
					value={value ?? ""}
					placeholder={f.placeholder || undefined}
					aria-invalid={f.error ? true : undefined}
					onInput={(e) => set(e.currentTarget.value)}
				/>
			);
	}
	if (f.kind === "template" || (TEMPLATED.includes(f.key) && (f.kind === "text" || f.kind === "textarea"))) {
		control = (
			<div class="var-field">
				{control}
				<VarButton target={box} value={String(value ?? "")} set={set} />
			</div>
		);
	}
	if (f.renew) {
		control = (
			<div class="renew">
				{control}
				<button
					type="button"
					class="btn"
					disabled={!value}
					onClick={() =>
						api("POST", f.renew!)
							.then(() => say(t("editor.permission_asked")))
							.catch((e) => say(e.message))
					}>
					<Icon name="refresh" size={16} />
					{t("editor.ask_permission_again")}
				</button>
			</div>
		);
	}
	return (
		<div class="field">
			{f.kind === "variant" || f.kind === "modes" ? (
				<span class="label">{f.label}</span>
			) : (
				<label class="label" for={id}>
					{f.label}
				</label>
			)}
			{control}
			{f.error && (
				<span class="hint warn field-error" role="alert">
					<Icon name="alert" size={14} />
					{f.error}
				</span>
			)}
			{f.help && <span class="hint">{linked(f.help)}</span>}
		</div>
	);
}

function LabelsField({ field: f, values, onChange }: { field: Field; values: Values; onChange: Change }) {
	const list = keyLabels(values);
	const save = (next: KeyLabel[]) => onChange(storeLabels(next));
	const edit = (i: number, patch: Partial<KeyLabel>) => save(list.map((l, k) => (k === i ? { ...l, ...patch } : l)));
	const names: Record<string, string> = {
		auto: t("hub.spot_auto"),
		top: t("hub.spot_top"),
		middle: t("hub.spot_middle"),
		bottom: t("hub.spot_bottom"),
		"top-left": t("hub.spot_top_left"),
		"top-right": t("hub.spot_top_right"),
		"bottom-left": t("hub.spot_bottom_left"),
		"bottom-right": t("hub.spot_bottom_right"),
	};
	const spots = LABEL_SPOTS.map((p) => ({ value: p, label: names[p] }));
	const sizes = [
		["s", "hub.small_2"],
		["m", "hub.normal"],
		["l", "hub.large_2"],
		["xl", "hub.extra_large"],
	].map(([value, label]) => ({ value, label: t(label) }));
	return (
		<div class="field">
			<span class="label">{f.label}</span>
			{list.map((l, i) => (
				<div key={i} class="key-text">
					<span class="act-inline">
						<TemplateInput value={l.text} label={t("hub.text_n", { n: i + 1 })} set={(text) => edit(i, { text })} />
						{i > 0 && (
							<button type="button" class="mini danger" aria-label={t("hub.remove_text_n", { n: i + 1 })} onClick={() => save(list.filter((_, k) => k !== i))}>
								<Icon name="trash" size={14} />
							</button>
						)}
					</span>
					<span class="act-inline">
						<Select value={l.pos ?? "auto"} options={spots} label={t("hub.position")} onChange={(v) => edit(i, { pos: v === "auto" ? undefined : v })} />
						<Select value={l.size ?? "m"} options={sizes} label={t("hub.size")} onChange={(v) => edit(i, { size: v === "m" ? undefined : v })} />
						<ColorPop value={l.color ?? ""} active={Boolean(l.color)} label={t("hub.text_color")} onChange={(c) => edit(i, { color: c })} />
						{l.color && (
							<button
								type="button"
								class="mini"
								aria-label={t("hub.default_text_color")}
								title={t("hub.default_text_color")}
								onClick={() => edit(i, { color: undefined })}>
								<Icon name="x" size={14} />
							</button>
						)}
					</span>
				</div>
			))}
			{list.length < MAX_LABELS && (
				<button type="button" class="btn dashed" onClick={() => save([...list, { text: "", pos: "bottom" }])}>
					<Icon name="plus" size={14} />
					{t("hub.add_a_text")}
				</button>
			)}
			{f.help && <span class="hint">{linked(f.help)}</span>}
		</div>
	);
}

// A widget's look, as cards. A choice written "Name: what it does" shows the name with the rest below it.
function VariantField({
	label,
	value,
	choices,
	icons,
	set,
}: {
	icons?: Record<string, string>;
	label: string;
	value: string;
	choices: [any, string, string?][];
	set: (v: string) => void;
}) {
	return (
		<div class="variants" role="group" aria-label={label}>
			{choices.map(([v, text]) => {
				const [head, ...rest] = text.split(": ");
				const name = head.trimEnd();
				const on = String(v) === value;
				return (
					<button type="button" key={v} class={`variant${on ? " on" : ""}`} aria-pressed={on} onClick={() => set(String(v))}>
						{icons?.[v] && <Icon name={icons[v]} size={18} />}
						<span class="variant-name">{name}</span>
						{rest.length > 0 && <span class="variant-sub">{rest.join(": ")}</span>}
					</button>
				);
			})}
		</div>
	);
}

function ColorField({ value, set, colors, label, auto }: { value: string; set: (v: string) => void; colors: [string, string][]; label: string; auto?: boolean }) {
	const custom = value && !colors.some(([c]) => c === value);
	return (
		<span class={`swatches${auto ? " ink-swatches" : ""}`} role="group" aria-label={label}>
			{colors.map(([color, name]) => (
				<button
					type="button"
					key={name}
					class={`swatch${value === color ? " on" : ""}${{ "": " base", transparent: " clear" }[color] ?? ""}`}
					style={color && color !== "transparent" ? { background: paint(color) } : undefined}
					title={t(name)}
					aria-label={t(name)}
					aria-pressed={value === color}
					onClick={() => set(color)}
				/>
			))}
			<ColorPop value={custom ? value : ""} onChange={set} active={Boolean(custom)} label={t("editor.other_color")} />
		</span>
	);
}

function ModesField({ field: f, value, set }: { field: Field; value: string; set: (v: string) => void }) {
	const lines = (text?: string) => (text ?? "").split("\n").filter(Boolean);
	return (
		<div class="modes" role="group" aria-label={f.label}>
			{(f.choices ?? []).map(([v, name, text, gives, needs]: any[]) => {
				const on = String(v) === value;
				return (
					<button type="button" key={v} class={`mode${on ? " on" : ""}`} aria-pressed={on} onClick={() => set(String(v))}>
						<span class="mode-head">
							<span class="mode-icon">
								<Icon name={f.icons?.[v] ?? "plug"} size={20} />
							</span>
							<span class="mode-name">{name}</span>
							{f.recommend === v && (
								<span class="mode-badge">
									<Icon name="star" size={12} />
									{t("editor.recommended")}
								</span>
							)}
						</span>
						{text && <span class="mode-text">{text}</span>}
						<span class="mode-points">
							{lines(gives).map((x) => (
								<span class="mode-point good" key={x}>
									<Icon name="check" size={14} />
									{x}
								</span>
							))}
							{lines(needs).map((x) => (
								<span class="mode-point" key={x}>
									<Icon name="info" size={14} />
									{x}
								</span>
							))}
						</span>
					</button>
				);
			})}
		</div>
	);
}

function ConditionField({ value, set }: { value?: Cond; set: (v: unknown) => void }) {
	const conds = value?.conds ?? (value?.path ? [value] : []);
	return (
		<>
			{!conds.length && <span class="hint">{t("editor.always_shown")}</span>}
			<CondList optional conds={conds} join={value?.join} onChange={(next, join) => set(next.length ? { conds: next, join } : undefined)} />
		</>
	);
}

function OrderField({ field: f, value, set }: { field: Field; value: string[]; set: (v: string[]) => void }) {
	const names = new Map((f.choices ?? []).map(([v, label]) => [String(v), label]));
	const order = [...new Set([...value.filter((v) => names.has(v)), ...names.keys()])];
	const swap = (i: number, to: number) => set(order.map((v, k) => (k === i ? order[to] : k === to ? order[i] : v)));
	return (
		<div class="field" role="group" aria-label={f.label}>
			<span class="label">{f.label}</span>
			<ol class="order-list">
				{order.map((v, i) => (
					<li key={v} class="state-head">
						<span class="state-name">
							{i + 1}. {names.get(v)}
						</span>
						<button
							type="button"
							class="mini"
							disabled={i === 0}
							aria-label={`${t("profiles.move_up")}: ${names.get(v)}`}
							title={t("profiles.move_up")}
							onClick={() => swap(i, i - 1)}>
							<Icon name="chevron-up" size={14} />
						</button>
						<button
							type="button"
							class="mini"
							disabled={i === order.length - 1}
							aria-label={`${t("profiles.move_down")}: ${names.get(v)}`}
							title={t("profiles.move_down")}
							onClick={() => swap(i, i + 1)}>
							<Icon name="chevron-down" size={14} />
						</button>
					</li>
				))}
			</ol>
			{f.help && <span class="hint">{linked(f.help)}</span>}
		</div>
	);
}

export function ListField({ value, options, set }: { value: string[]; options: Option[] | (() => Option[]); set: (v: string[]) => void }) {
	return (
		<>
			{value.length > 0 && (
				<span class="chips">
					{value.map((v) => (
						<button type="button" key={v} class="chip on" aria-label={t("editor.remove_name", { name: v })} onClick={() => set(value.filter((x) => x !== v))}>
							{v} <Icon name="x" size={12} />
						</button>
					))}
				</span>
			)}
			<Select
				value=""
				adder
				custom
				placeholder={t("editor.add")}
				onChange={(v) => v && !value.includes(v) && set([...value, v])}
				search
				fold={typeof options === "function"}
				options={() => (typeof options === "function" ? options() : options).filter((o) => !value.includes(o.value))}
			/>
		</>
	);
}

// Rows of free texts, one input per column. A row kept from the older "list" kind ("Name | address") is split on the way in.
function EntriesField({ label, value, columns, set }: { label: string; value: unknown[]; columns: [any, string, string?][]; set: (v: Values[]) => void }) {
	const keys = columns.map(([k]) => String(k));
	const rows: Values[] = value.map((row) => {
		if (row && typeof row === "object") return row as Values;
		const parts = String(row ?? "")
			.split("|")
			.map((p) => p.trim());
		return parts.length > 1 ? Object.fromEntries(keys.map((k, i) => [k, parts[i] ?? ""])) : { [keys[keys.length - 1]]: parts[0] };
	});
	const edit = (i: number, key: string, text: string) => set(rows.map((r, k) => (k === i ? { ...r, [key]: text } : r)));
	return (
		<div class="entries" role="group" aria-label={label}>
			{rows.map((r, i) => (
				<div key={i} class="entries-row">
					{columns.map(([k, name]) => (
						<input
							key={k}
							type="text"
							value={r[k] ?? ""}
							placeholder={name}
							aria-label={`${name} ${i + 1}`}
							onInput={(e) => edit(i, String(k), e.currentTarget.value)}
						/>
					))}
					<button
						type="button"
						class="mini danger"
						aria-label={t("editor.remove_name", { name: r[keys[0]] || String(i + 1) })}
						title={t("editor.remove_name", { name: r[keys[0]] || String(i + 1) })}
						onClick={() => set(rows.filter((_, k) => k !== i))}>
						<Icon name="trash" size={14} />
					</button>
				</div>
			))}
			<button type="button" class="btn dashed small" onClick={() => set([...rows, Object.fromEntries(keys.map((k) => [k, ""]))])}>
				<Icon name="plus" size={14} />
				{t("editor.add")}
			</button>
		</div>
	);
}

function ControlField({ value, values, onChange }: { value: string; values: Values; onChange: Change }) {
	const meta = controlMeta.value.get(value);
	const options = alphabetical(editorPlugins.value, locale()).flatMap((p) => p.controls.map((c) => ({ value: c.id, label: c.label, group: p.name, icon: c.icon ?? p.icon })));
	return (
		<>
			<div class="field">
				<span class="label">{t("editor.what_the_slider_controls")}</span>
				<Select
					value={value}
					options={options}
					placeholder={t("editor.choose_a_setting")}
					onChange={(v) => {
						const next = controlMeta.value.get(v);
						onChange({ control: v, ...(next ? defaultsOf(next.fields) : {}) });
					}}
				/>
			</div>
			{meta && meta.fields.length > 0 && <Fields fields={meta.fields} values={values} onChange={onChange} />}
		</>
	);
}

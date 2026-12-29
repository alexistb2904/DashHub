import { computed, signal } from "@preact/signals";
import { createContext, Fragment, type ComponentChildren } from "preact";
import { useContext, useEffect, useId, useLayoutEffect, useRef, useState } from "preact/hooks";
import { appearance, paint, photoUrl } from "../../core/appearance";
import { clockTime, locale, t } from "../../core/i18n";
import { Icon, ICONS } from "../../core/icons";
import { paths, resolve } from "../../core/logic";
import { actionMeta, api, controlMeta, deck, editingServer, enabledPlugins, playSound, plugins, say, state, type Action, type Field } from "../../core/store";
import { keyLabels, LABEL_SPOTS, MAX_LABELS, storeLabels, type KeyLabel } from "../../widgets/labels";
import { editorPlugins } from "../library/catalog";
import { alphabetical } from "../library/groups";
import { CodeField } from "../code/Code";
import { DevicesField } from "./DevicesField";
import { GameEditField } from "./GameEditor";
import { GameLibrariesField } from "./GameLibraries";
import { HtmlActions, HtmlPaths, HtmlSettings } from "../code/HtmlWidget";
import { HtmlListing, HtmlNeeds, HtmlSystems } from "../code/Requirements";
import { InstallsField } from "./InstallsField";
import { ManagerField } from "./ManagerField";
import { AmbientField } from "./AmbientField";
import { CorrectionField } from "./CorrectionField";
import { LeadField } from "./LeadField";
import { LevelsField } from "./LevelsField";
import { ActionList, CondList, States, type Cond } from "../logic/Logic";
import { VideosField, VideoStatus } from "./VideoFields";
import { SpotField } from "../logic/Recorder";
import { ScreensField } from "./ScreensField";
import { fuzzy } from "../library/search";
import { SoundManager } from "../extensions/SoundManager";
import { ColorPop, Modal, Select, Switch, Track, type Option } from "../controls/ui";

/** Inside an automation or a sequence, where a value of the run can be used. */
export const InMacro = createContext(false);
const RUN = ["run.time", "run.minute", "run.seconds", "run.count", "run.last_time", "run.last_seconds", "run.name", "loop.times", "loop.seconds"];
const runOptions = (): Option[] =>
	RUN.map((path) => {
		const { name } = groupOf(path.split(".")[0]);
		return { value: path, label: varLabel(path), sub: path, group: name, icon: "bolt", full: `${varLabel(path)} · ${name}` };
	});

const varNames = computed(() => {
	const out = new Map<string, string>();
	for (const p of plugins.value)
		for (const preset of p.presets ?? []) {
			const w = preset.widget ?? {};
			const one = typeof w.text === "string" && /^\{([\w.]+)\}\s*\S{0,3}$/.exec(w.text.trim());
			const path = one ? one[1] : typeof w.path === "string" ? w.path : "";
			if (path && !out.has(path)) out.set(path, w.label || preset.label);
		}
	return out;
});

const humanize = (key: string) => {
	const text = decodeURIComponent(key).replace(/[_-]+/g, " ").trim();
	return text.charAt(0).toUpperCase() + text.slice(1);
};

const word = (key: string, owner = "") => {
	const own = `logic.var_${owner}_${key.toLowerCase()}`;
	const name = `logic.var_${key.toLowerCase()}`;
	const known = t(own) !== own ? t(own) : t(name);
	return known === name ? humanize(key) : known;
};

const machineOf = (top: string): string | undefined => {
	const node = state.value[top];
	return (top === "server" || /^pc-[0-9a-f]{8}$/.test(top)) && node && typeof node === "object" && typeof node.name === "string" ? node.name : undefined;
};

export function varLabel(path: string): string {
	const named = varNames.value.get(path);
	if (named) return named;
	const parts = path.split(".");
	if (parts[0] === "vars" && parts.length > 1) return parts.slice(1).join(".");
	if (parts[1] === "state" && parts.length > 2 && machineOf(parts[0])) return varLabel(parts.slice(2).join("."));
	return parts.length > 1
		? parts
				.slice(1)
				.map((k) => word(k, parts[0]))
				.join(" · ")
		: word(path);
}

function groupOf(top: string) {
	const ext = plugins.value.find((p) => p.id === top) ?? plugins.value.find((p) => top.startsWith(`${p.id}_`));
	if (ext) return { name: ext.name, icon: ext.icon };
	if (top === "vars") return { name: t("logic.your_variables") };
	const machine = machineOf(top);
	if (machine) return { name: machine, icon: top === "server" ? "cloud" : "computer" };
	const name = `logic.var_group_${top}`;
	return { name: t(name) === name ? humanize(top) : t(name) };
}

export function ago(at: number) {
	const s = Math.round(at - Date.now() / 1000);
	const rtf = new Intl.RelativeTimeFormat(locale(), { numeric: "auto" });
	const abs = Math.abs(s);
	if (abs < 45) return rtf.format(0, "second");
	if (abs < 3600) return rtf.format(Math.round(s / 60), "minute");
	if (abs < 86400) return rtf.format(Math.round(s / 3600), "hour");
	return rtf.format(Math.round(s / 86400), "day");
}

function duration(seconds: number) {
	const s = Math.round(seconds),
		h = Math.floor(s / 3600),
		m = Math.floor((s % 3600) / 60);
	return h ? `${h} h ${String(m).padStart(2, "0")}` : m ? `${m} min ${String(s % 60).padStart(2, "0")} s` : `${s} s`;
}

// Epoch seconds between 2001 and 2096: what the extensions write for "when".
const isMoment = (v: number) => v > 1e9 && v < 4e9;
const DURATION = /(^|_)(seconds|dur|pos|daylight)$/i;

export function formatValue(v: unknown, path?: string): string {
	if (v === undefined || v === null || v === "") return t("editor.no_value");
	if (typeof v === "boolean") return t(v ? "logic.yes" : "logic.no");
	const last = path?.split(".").pop() ?? "";
	if (typeof v === "number" && path && isMoment(v)) return ago(v);
	if (typeof v === "number" && DURATION.test(last) && v >= 0) return duration(v);
	if (typeof v === "number") return v.toLocaleString(locale(), { maximumFractionDigits: 2 });
	if (Array.isArray(v)) return t("logic.n_items", { n: v.length });
	const text = typeof v === "object" ? JSON.stringify(v) : String(v);
	return text.length > 40 ? `${text.slice(0, 39)}…` : text;
}

function variablePaths() {
	const keys = paths(state.value);
	const current = state.value.activity?.app;
	if (typeof current === "string" && current) {
		const key = `activity.app_seconds.${encodeURIComponent(current).replaceAll(".", "%2E")}`;
		if (!keys.includes(key)) keys.push(key);
	}
	return keys;
}

function variableOption(path: string): Option {
	const group = groupOf(path.split(".")[0]);
	const label = varLabel(path);
	return { value: path, label, sub: path, group: group.name, icon: group.icon, hint: formatValue(resolve(state.value, path), path), full: `${label} · ${group.name}` };
}

/** Every reading, named and formatted: a long list, so ask for it only while it shows. */
export const variableOptions = (): Option[] => variablePaths().map(variableOption);

function useVarSearch(options: () => Option[]) {
	const [query, setQuery] = useState("");
	const q = query.trim();
	const shown = () => (q ? options().filter((o) => fuzzy(q, `${o.label} ${o.group ?? ""} ${o.value}`)) : options());
	return { options: shown, onQuery: setQuery };
}

export function VariableSelect({
	id,
	value,
	onChange,
	placeholder,
	extra = [],
}: {
	id?: string;
	value: string;
	onChange: (path: string) => void;
	placeholder?: string;
	extra?: Option[];
}) {
	const macro = useContext(InMacro);
	const own = macro ? runOptions() : [];
	const given = [...extra, ...own].find((o) => o.value === value);
	const typed = value && !given && !variablePaths().includes(value) ? [{ value, label: varLabel(value), sub: value, group: t("logic.typed_variable") }] : [];
	const options = () => [...extra, ...typed, ...own, ...variableOptions()];
	return (
		<Select
			id={id}
			value={value}
			custom
			search
			{...useVarSearch(options)}
			selected={given ?? typed[0] ?? (value ? variableOption(value) : undefined)}
			placeholder={placeholder ?? t("editor.choose_a_variable")}
			onChange={onChange}
		/>
	);
}

export function VarButton({ target, value, set }: { target: { current: HTMLInputElement | HTMLTextAreaElement | null }; value: string; set: (v: string) => void }) {
	const macro = useContext(InMacro);
	return (
		<span class="var-insert">
			<Select
				value=""
				adder
				search
				custom
				{...useVarSearch(() => [...(macro ? runOptions() : []), ...variableOptions()])}
				placeholder="{ }"
				label={t("logic.insert_a_variable")}
				onChange={(path) => {
					if (!path) return;
					const at = target.current?.selectionStart ?? value.length;
					const end = target.current?.selectionEnd ?? at;
					set(`${value.slice(0, at)}{${path}}${value.slice(end)}`);
				}}
			/>
		</span>
	);
}

// "7", "7h30", "730" or "07:30" read as 07:30, in 24 h. Undefined when it is not a time.
export function readTime(text: string): string | undefined {
	const half = /\s*([ap])\.?(?:m\.?)?$/i.exec(text.trim());
	const m = /^(\d{1,2})(?:\s*[:hH.]\s*|(?=\d{2}$))?(\d{2})?\s*$/.exec(text.trim().slice(0, half?.index));
	if (!m || Number(m[1]) > (half ? 12 : 23) || (half && !Number(m[1])) || Number(m[2] ?? 0) > 59) return undefined;
	const hour = half ? (Number(m[1]) % 12) + (half[1].toLowerCase() === "p" ? 12 : 0) : Number(m[1]);
	return `${String(hour).padStart(2, "0")}:${m[2] ?? "00"}`;
}

const QUARTERS = Array.from({ length: 96 }, (_, i) => `${String(Math.floor(i / 4)).padStart(2, "0")}:${String((i % 4) * 15).padStart(2, "0")}`);

export function TimeSelect({ id, value, label, onChange }: { id?: string; value: string; label?: string; onChange: (time: string) => void }) {
	const options = (QUARTERS.includes(value) || !value ? QUARTERS : [...QUARTERS, value].sort()).map((x) => ({ value: x, label: clockTime(x) }));
	return (
		<Select
			id={id}
			value={value}
			label={label}
			custom
			options={options}
			onChange={(v) => {
				const time = readTime(v);
				if (time) onChange(time);
				else say(t("logic.not_a_time"));
			}}
		/>
	);
}

export const dayName = (d: number, style: "long" | "short" | "narrow") => new Date(2026, 0, 4 + d).toLocaleDateString(locale(), { weekday: style });

/** Days of the week, 1 Monday to 7 Sunday, none stored as every day. The last day on stays on. */
export function DayChips({ days, onChange }: { days?: number[]; onChange: (days: number[]) => void }) {
	return (
		<span class="chips">
			{[1, 2, 3, 4, 5, 6, 7].map((d) => {
				const on = !days?.length || days.includes(d);
				return (
					<button
						type="button"
						key={d}
						class={`chip day${on ? " on" : ""}`}
						aria-pressed={on}
						aria-label={dayName(d, "long")}
						title={dayName(d, "long")}
						onClick={() => {
							const all = days?.length ? days : [1, 2, 3, 4, 5, 6, 7];
							const next = on ? all.filter((x) => x !== d) : [...all, d].sort();
							if (!next.length) return say(t("logic.keep_one_day"));
							onChange(next.length === 7 ? [] : next);
						}}>
						{dayName(d, "narrow")}
					</button>
				);
			})}
		</span>
	);
}

type Values = Record<string, any>;
type Change = (patch: Values) => void;
type App = { name: string; path: string; process: string; title?: string; exe?: string };

const userIcons = signal<string[] | null>(null);

const appIconUrl = (path = "", process = "", name = "") => `/api/admin/app-icon?${new URLSearchParams({ path, process, ...(name ? { name } : {}) })}`;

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
const toOptions = (choices: [any, string, string?][] = []): Option[] => choices.map(([value, label, group]) => ({ value: String(value), label, group }));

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

export function AppBadge({ exe, name, process }: { exe?: string; name: string; process?: string }) {
	const [failed, setFailed] = useState(false);
	useEffect(() => setFailed(false), [exe, process]);
	return (
		<span class="app-badge">
			{((exe && /\.(exe|desktop)$/i.test(exe)) || process) && !failed ? (
				<img src={appIconUrl(exe, process)} width={24} height={24} alt="" loading="lazy" onError={() => setFailed(true)} />
			) : name ? (
				name.slice(0, 1).toUpperCase()
			) : (
				<Icon name="app" size={16} />
			)}
		</span>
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
	const value = values[f.key] ?? f.default;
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
						...(deck.value?.pages ?? []).filter((p) => p.target !== "desktop").map((p) => ({ value: p.id, label: p.name, icon: p.icon, group: t("editor.your_pages") })),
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
					<VariableSelect id={id} value={value ?? ""} onChange={set} />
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
			control = <ListField value={value ?? []} options={variableOptions} set={set} />;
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

export function TemplateInput({ value, label, set }: { value: string; label: string; set: (v: string) => void }) {
	const box = useRef<HTMLInputElement>(null);
	return (
		<span class="var-field">
			<input ref={box} type="text" value={value} placeholder={label} aria-label={label} onInput={(e) => set(e.currentTarget.value)} />
			<VarButton target={box} value={value} set={set} />
		</span>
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
function VariantField({ label, value, choices, icons, set }: { icons?: Record<string, string>; label: string; value: string; choices: [any, string, string?][]; set: (v: string) => void }) {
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

const SEARCH_DELAY = 300;
const SEARCH_MIN = 2;

export function useRemote(field: Field, values: Values) {
	const searching = (field.url ?? "").includes("{query}");
	const min = field.min_chars ?? SEARCH_MIN;
	const wait = field.debounce ?? SEARCH_DELAY;
	const [typed, setTyped] = useState("");
	const [sent, setSent] = useState("");
	const [options, setOptions] = useState<Option[] | null>(null);
	const [error, setError] = useState("");
	const q = typed.trim();
	const owner = plugins.value.find((p) => field.url?.startsWith(`/p/${p.id}/`));
	const off = owner && !enabledPlugins.value.has(owner.id) ? t("automate.ext_off", { name: owner.name }) : undefined;
	const url =
		off || (searching && sent.length < min) ? null : (field.url ?? "").replace(/\{(\w+)\}/g, (_, key) => encodeURIComponent(searching && key === "query" ? sent : (values[key] ?? "")));
	useEffect(() => {
		const timer = setTimeout(() => setSent(q), q ? wait : 0);
		return () => clearTimeout(timer);
	}, [q, wait]);
	useEffect(() => {
		setError("");
		if (url === null) return setOptions([]);
		const stop = new AbortController();
		setOptions(null);
		api<Option[]>("GET", url, undefined, stop.signal)
			.then((list) => stop.signal.aborted || setOptions(list))
			.catch((e) => {
				if (!stop.signal.aborted) {
					setOptions([]);
					setError(e.message);
				}
			});
		return () => stop.abort();
	}, [url]);
	const waiting = searching && q !== sent;
	const short = searching && q.length < min;
	const loading = !off && !short && (waiting || options === null);
	const blocked = [...(field.url ?? "").matchAll(/\{(\w+)\}/g)].some(([, key]) => key !== "query" && !values[key]);
	return {
		empty: off ?? (!searching && !loading && !(options ?? []).length ? t(blocked ? "editor.choose_above_first" : "editor.nothing_to_choose_yet") : undefined),
		options: waiting ? [] : (options ?? []),
		loading,
		searching,
		error,
		note: off || error || (short ? t("editor.type_to_search", { n: min }) : searching ? t("editor.nothing_matches_query", { query: q }) : undefined),
		onQuery: searching ? setTyped : undefined,
	};
}

function RemoteField({ id, field, value, values, onChange }: { id: string; field: Field; value: string; values: Values; onChange: Change }) {
	const [manager, setManager] = useState(false);
	const [round, setRound] = useState(0);
	const sounds = field.url === "/p/soundboard/sounds";
	const remote = useRemote(round ? { ...field, url: `${field.url}${field.url?.includes("?") ? "&" : "?"}again=${round}` } : field, values);
	const labelKey = `${field.key}_label`;
	const kept = typeof values[labelKey] === "string" && values[labelKey] ? { value, label: values[labelKey] as string } : undefined;
	const pick = (v: string) => {
		const option = remote.options.find((o) => o.value === v);
		const label = option?.label ?? (v === value ? kept?.label : undefined);
		onChange({ [field.key]: v, ...option?.sets, ...(remote.searching ? { [labelKey]: label } : {}) });
	};
	return (
		<>
			<Select
				id={id}
				value={value}
				onChange={pick}
				options={remote.options}
				loading={remote.loading}
				search
				custom={field.custom}
				onQuery={remote.onQuery}
				note={remote.note}
				selected={kept}
				placeholder={(field.rescan && field.placeholder) || (remote.empty ?? t("editor.choose"))}
			/>
			{remote.error && <span class="hint">{remote.error}</span>}
			{field.rescan && (
				<button type="button" class="btn" disabled={remote.loading} onClick={() => setRound(round + 1)}>
					<Icon name="refresh" size={16} />
					{t(remote.loading ? "editor.devices_searching" : "settings.cast_search")}
				</button>
			)}
			{sounds && (
				<button type="button" class="btn" onClick={() => setManager(true)}>
					<Icon name="music" size={16} />
					{t("sounds.manage")}
				</button>
			)}
			{manager && (
				<SoundManager
					onClose={() => {
						setManager(false);
						setRound(round + 1);
					}}
				/>
			)}
		</>
	);
}

export function RemoteList({ field, value, values, set }: { field: Field; value: Option[]; values: Values; set: (v: Option[]) => void }) {
	const remote = useRemote(field, values);
	const free = remote.options.filter((o) => !value.some((v) => v.value === o.value));
	return (
		<>
			{value.length > 0 && (
				<span class="chips">
					{value.map((v) => (
						<button
							type="button"
							key={v.value}
							class="chip on"
							aria-label={t("editor.remove_name", { name: v.label })}
							onClick={() => set(value.filter((x) => x.value !== v.value))}>
							{v.label}
							{v.group && <span class="chip-sub">{v.group}</span>} <Icon name="x" size={12} />
						</button>
					))}
				</span>
			)}
			<Select
				value=""
				adder
				search
				custom={field.custom}
				options={free}
				loading={remote.loading}
				onQuery={remote.onQuery}
				note={remote.note}
				placeholder={remote.empty ?? t("editor.add")}
				onChange={(id) => {
					const o = free.find((x) => x.value === id) ?? (field.custom && id && !value.some((v) => v.value === id) ? { value: id, label: id } : undefined);
					if (o) set([...value, { value: o.value, label: o.label, ...(o.group ? { group: o.group } : {}) }]);
				}}
			/>
			{remote.error && <span class="hint">{remote.error}</span>}
		</>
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
						<button type="button" class="mini" disabled={i === 0} aria-label={`${t("profiles.move_up")}: ${names.get(v)}`} title={t("profiles.move_up")} onClick={() => swap(i, i - 1)}>
							<Icon name="chevron-up" size={14} />
						</button>
						<button type="button" class="mini" disabled={i === order.length - 1} aria-label={`${t("profiles.move_down")}: ${names.get(v)}`} title={t("profiles.move_down")} onClick={() => swap(i, i + 1)}>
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

const KEY_NAMES: Record<string, string> = {
	" ": "space",
	Escape: "esc",
	ArrowUp: "up",
	ArrowDown: "down",
	ArrowLeft: "left",
	ArrowRight: "right",
	PageUp: "pageup",
	PageDown: "pagedown",
	PrintScreen: "printscreen",
	CapsLock: "capslock",
	AudioVolumeUp: "volumeup",
	AudioVolumeDown: "volumedown",
	AudioVolumeMute: "volumemute",
	MediaTrackNext: "medianext",
	MediaTrackPrevious: "mediaprev",
	MediaPlayPause: "mediaplay",
	MediaStop: "mediastop",
};

const MODIFIERS = ["win", "cmd", "ctrl", "alt", "shift"];
const OTHER_KEYS = [
	..."abcdefghijklmnopqrstuvwxyz0123456789",
	// F13 to F24 exist on few keyboards, which makes them the usual keys to give a mouse's extra buttons.
	...Array.from({ length: /Mac/.test(navigator.platform) ? 20 : 24 }, (_, i) => `f${i + 1}`),
	"enter",
	"esc",
	"space",
	"tab",
	"backspace",
	"delete",
	"insert",
	"home",
	"end",
	"pageup",
	"pagedown",
	"up",
	"down",
	"left",
	"right",
	"printscreen",
	"capslock",
	...Array.from({ length: 10 }, (_, i) => `numpad${i}`),
	"volumeup",
	"volumedown",
	"volumemute",
	"mediaplay",
	"medianext",
	"mediaprev",
	"mediastop",
];
const arrange = (keys: string[]) => [...new Set([...MODIFIERS.filter((m) => keys.includes(m)), ...keys.filter((k) => !MODIFIERS.includes(k))])].join("+");

const BUTTONS = ["left", "right", "middle", "back", "forward"];
// The order browsers number them in.
const BY_BROWSER = ["left", "middle", "right", "back", "forward"];
export const buttonName = (b: string) => (BUTTONS.includes(b) ? t(`automate.click_${b}`) : t("automate.click_button", { n: b.replace(/\D/g, "") }));
const keyName = (k: string) => (k.startsWith("mouse:") ? buttonName(k.slice(6)) : k.charAt(0).toUpperCase() + k.slice(1));
export const keysText = (value: string) => value.split("+").filter(Boolean).map(keyName).join(" + ");

/** Keys that go down together, as "ctrl+a". With mouse, the buttons count too, as "ctrl+mouse:left". */
export function KeysField({ id, value, set, mouse }: { id: string; value: string; set: (v: string) => void; mouse?: boolean }) {
	const [down, setDown] = useState<string[] | null>(null);
	const listening = !!down;
	const mac = /Mac/.test(navigator.platform);
	useLayoutEffect(() => {
		if (!listening) return;
		let held: string[] = [];
		let done = false;
		const quiet = (e: Event) => {
			e.preventDefault();
			e.stopPropagation();
		};
		const press = (e: KeyboardEvent | MouseEvent, main?: string) => {
			const mods = [e.ctrlKey && "ctrl", e.shiftKey && "shift", e.altKey && "alt", e.metaKey && (mac ? "cmd" : "win")].filter(Boolean) as string[];
			held = arrange([...held, ...mods, ...(main ? [main] : [])]).split("+");
			setDown(held);
		};
		// The first release ends the recording, unless only Ctrl, Shift or Alt was down.
		const release = () => {
			if (done) return;
			if (held.every((k) => MODIFIERS.includes(k))) {
				held = [];
				return setDown([]);
			}
			done = true;
			set(held.join("+"));
			// Later, so that a side button does not also go back a page.
			setTimeout(() => setDown(null));
		};
		const onKey = (e: KeyboardEvent) => {
			quiet(e);
			if (e.repeat || done) return;
			if (["Control", "Shift", "Alt", "Meta", "AltGraph"].includes(e.key)) return press(e);
			// The digit row by position, except on a Mac: an AZERTY one types & there and e.key alone would record that.
			const code = /^Numpad\d$/.test(e.code) ? `numpad${e.code.slice(-1)}` : !mac && /^Digit\d$/.test(e.code) ? e.code.slice(-1) : "";
			press(e, code || KEY_NAMES[e.key] || e.key.toLowerCase());
		};
		const onUp = (e: Event) => {
			quiet(e);
			release();
		};
		const cancels = (e: Event) => e.target instanceof Element && !!e.target.closest(".keys-record");
		const onMouse = (e: MouseEvent) => {
			if (cancels(e)) return;
			quiet(e);
			if (e.type === "mousedown" && BY_BROWSER[e.button]) press(e, `mouse:${BY_BROWSER[e.button]}`);
			if (e.type === "mouseup" && held.length) release();
		};
		const clicks = mouse ? (["mousedown", "mouseup", "click", "auxclick", "contextmenu"] as const) : [];
		window.addEventListener("keydown", onKey, true);
		window.addEventListener("keyup", onUp, true);
		clicks.forEach((name) => window.addEventListener(name, onMouse, true));
		return () => {
			window.removeEventListener("keydown", onKey, true);
			window.removeEventListener("keyup", onUp, true);
			clicks.forEach((name) => window.removeEventListener(name, onMouse, true));
		};
	}, [listening]);
	const keys = value
		.split("+")
		.map((k) => k.trim().toLowerCase())
		.filter(Boolean);
	const option = (key: string, group: string) => ({ value: key, label: keyName(key), group });
	const extra = appearance.value?.os === "Windows" ? [] : Array.from({ length: 11 }, (_, i) => `button${i + 6}`);
	const options = [
		...MODIFIERS.filter((m) => m !== (mac ? "win" : "cmd")).map((m) => option(m, t("editor.keys_modifiers"))),
		...(mouse ? [...BUTTONS, ...extra].map((b) => option(`mouse:${b}`, t("automate.mouse"))) : []),
		...OTHER_KEYS.map((k) => option(k, t("editor.keys_others"))),
	].filter((o) => !keys.includes(o.value));
	return (
		<>
			<div class={`keys${listening ? " listening" : ""}`}>
				{down ? (
					down.length ? (
						down.map((k) => (
							<span key={k} class="keycap">
								{keyName(k)}
							</span>
						))
					) : (
						<span class="keys-wait">{t(mouse ? "automate.press_keys_or_buttons" : "editor.press_the_shortcut")}</span>
					)
				) : keys.length ? (
					keys.map((k) => (
						<button
							type="button"
							key={k}
							class="keycap"
							aria-label={t("editor.remove_name", { name: keyName(k) })}
							title={t("editor.remove_name", { name: keyName(k) })}
							onClick={() => set(arrange(keys.filter((x) => x !== k)))}>
							{keyName(k)}
							<Icon name="x" size={12} />
						</button>
					))
				) : (
					<span class="keys-wait">{t("editor.no_key_yet")}</span>
				)}
				<button
					type="button"
					class={`btn small keys-record${listening || keys.length ? "" : " primary"}`}
					aria-pressed={listening}
					title={t("editor.record_the_shortcut")}
					onClick={() => setDown(down ? null : [])}>
					<Icon name={listening ? "x" : "keyboard"} size={14} />
					{t(listening ? "profiles.cancel" : "automate.press_it")}
				</button>
			</div>
			<Select
				id={id}
				value=""
				adder
				search
				custom
				options={options}
				placeholder={t("editor.add_a_key")}
				onChange={(key) => key.trim() && set(arrange([...keys, key.trim().toLowerCase()]))}
			/>
			{!mac && <span class="hint">{t("editor.keys_win_hint")}</span>}
		</>
	);
}

/** A length of time kept in seconds, typed in seconds or minutes. */
export function Duration({ value, label, max = 86400, onChange }: { value: number; label: string; max?: number; onChange: (seconds: number) => void }) {
	const [unit, setUnit] = useState(value >= 60 && value % 60 === 0 ? 60 : 1);
	return (
		<span class="act-inline">
			<input
				key={unit}
				type="text"
				inputMode="decimal"
				defaultValue={(value / unit).toLocaleString(locale(), { maximumFractionDigits: 2, useGrouping: false })}
				aria-label={label}
				onInput={(e) => onChange(Math.min(max, Math.max(0, (Number(e.currentTarget.value.replace(",", ".")) || 0) * unit)))}
			/>
			<Select
				value={String(unit)}
				label={t("automate.unit")}
				options={[
					{ value: "1", label: t("automate.seconds") },
					{ value: "60", label: t("automate.minutes") },
				]}
				onChange={(u) => {
					onChange(Math.min(max, (value / unit) * Number(u)));
					setUnit(Number(u));
				}}
			/>
		</span>
	);
}

type AppTab = "running" | "installed";

export function AppPicker({
	value,
	open = true,
	initialTab = "running",
	onPick,
	onClose,
	footer,
	busy,
	error,
}: {
	value?: string;
	open?: boolean;
	initialTab?: AppTab;
	onPick: (app: App) => void;
	onClose: () => void;
	footer?: ComponentChildren;
	busy?: boolean;
	error?: string;
}) {
	const [apps, setApps] = useState<{ running: App[]; installed: App[] } | null>(null);
	const [tab, setTab] = useState<AppTab>(initialTab);
	const [query, setQuery] = useState("");
	const [loadError, setLoadError] = useState("");
	useEffect(() => {
		if (!open) return;
		api<{ running: App[]; installed: App[] }>("GET", "/api/admin/apps")
			.then((found) => {
				setApps(found);
				setLoadError("");
			})
			.catch((e) => setLoadError(e.message));
	}, [open]);
	if (!open) return null;
	const q = query.trim().toLowerCase();
	const list = (apps?.[tab] ?? []).filter((a) => !q || `${a.name} ${a.title ?? ""} ${a.process}`.toLowerCase().includes(q));
	return (
		<Modal title={t("editor.choose_an_app")} onClose={onClose} footer={footer}>
			<div class="segmented" role="tablist">
				{(
					[
						["running", t("editor.open")],
						["installed", t("editor.installed")],
					] as const
				).map(([id, label]) => (
					<button type="button" key={id} role="tab" aria-selected={tab === id} class={tab === id ? "on" : ""} onClick={() => setTab(id)}>
						{label}
						{apps && <span class="count">{apps[id].length}</span>}
					</button>
				))}
			</div>
			<input
				class="search"
				autofocus
				placeholder={t("editor.search_apps")}
				aria-label={t("editor.search_apps")}
				value={query}
				onInput={(e) => setQuery(e.currentTarget.value)}
				onKeyDown={(e) => !busy && !e.isComposing && e.key === "Enter" && list[0] && onPick(list[0])}
			/>
			{(error || loadError) && (
				<p class="hint warn" role="alert">
					{error || loadError}
				</p>
			)}
			{busy && (
				<p class="hint" role="status">
					{t("editor.loading")}
				</p>
			)}
			<ul class="picklist">
				{!apps && !loadError && <li class="pick-empty">{t("editor.looking_for_apps")}</li>}
				{list.map((a) => (
					<li key={a.path}>
						<button type="button" class={`pickrow${a.path === value ? " on" : ""}`} disabled={busy} onClick={() => onPick(a)}>
							<AppBadge exe={a.exe || a.path} name={a.name} process={a.process} />
							<span class="picker-text">
								<span>{a.name}</span>
								<span class="picker-sub">{a.title || a.process}</span>
							</span>
						</button>
					</li>
				))}
				{apps && !list.length && <li class="pick-empty">{t(q || tab === "installed" ? "editor.no_app_matches" : "editor.no_apps_are_open_right_now")}</li>}
			</ul>
		</Modal>
	);
}

function AppField({ value, process, onChange }: { value: string; process: string; onChange: Change }) {
	const [open, setOpen] = useState(false);
	const pick = (app: Pick<App, "path" | "process">) => {
		onChange({ path: app.path, process: app.process, args: "" });
		setOpen(false);
	};
	const browse = async () => {
		const out = await api("POST", "/api/admin/browse").catch((e) => (say(e.message), null));
		if (out?.path) pick(out);
	};
	const name = (process || value.split(/[\\/]/).pop() || "").replace(/\.(exe|lnk)$/i, "");
	return (
		<>
			<button type="button" class="picker" title={value || undefined} onClick={() => setOpen(true)}>
				<AppBadge exe={value} name={name} process={process} />
				<span class="picker-text">
					<span>{name || t("editor.choose_an_app")}</span>
				</span>
				<Icon name="chevron-right" size={14} />
			</button>
			<AppPicker
				open={open}
				value={value}
				onPick={pick}
				onClose={() => setOpen(false)}
				footer={
					<>
						<span class="hint">{t("editor.cant_find_your_app")}</span>
						<button type="button" class="btn" onClick={browse}>
							<Icon name="folder" size={16} />
							{t("editor.browse_this_pc")}
						</button>
					</>
				}
			/>
		</>
	);
}

export function ProcessField({ value, set, title = t("editor.choose_a_process") }: { value: string; set: (v: string) => void; title?: string }) {
	const [open, setOpen] = useState(false);
	const [list, setList] = useState<{ name: string; count: number; exe?: string }[] | null>(null);
	const [query, setQuery] = useState("");
	useEffect(() => {
		if (open)
			api("GET", "/api/admin/processes")
				.then(setList)
				.catch((e) => say(e.message));
	}, [open]);
	const pick = (v: string) => {
		set(v);
		setOpen(false);
	};
	const q = query.trim();
	const shown = (list ?? []).filter((p) => !q || p.name.toLowerCase().includes(q.toLowerCase()));
	return (
		<>
			<button type="button" class="picker" onClick={() => setOpen(true)}>
				<span class="app-badge">
					<Icon name="cpu" size={16} />
				</span>
				<span class="picker-text">
					<span>{value || title}</span>
				</span>
				<Icon name="chevron-right" size={14} />
			</button>
			{open && (
				<Modal title={title} onClose={() => setOpen(false)}>
					<input
						class="search"
						autofocus
						placeholder={t("editor.search_or_type_a_name_like")}
						aria-label={t("editor.search_processes")}
						value={query}
						onInput={(e) => setQuery(e.currentTarget.value)}
						onKeyDown={(e) => e.key === "Enter" && q && pick(q)}
					/>
					<ul class="picklist">
						{q && !shown.some((p) => p.name.toLowerCase() === q.toLowerCase()) && (
							<li>
								<button type="button" class="pickrow" onClick={() => pick(q)}>
									<span class="app-badge">
										<Icon name="plus" size={16} />
									</span>
									<span class="picker-text">
										<span>{t("editor.use_value", { value: q })}</span>
										<span class="picker-sub">{t("editor.this_process_isnt_running_right_now")}</span>
									</span>
								</button>
							</li>
						)}
						{!list && <li class="pick-empty">{t("editor.reading_processes")}</li>}
						{shown.map((p) => (
							<li key={p.name}>
								<button type="button" class={`pickrow${p.name === value ? " on" : ""}`} onClick={() => pick(p.name)}>
									<AppBadge exe={p.exe} name={p.name} />
									<span class="picker-text">
										<span>{p.name}</span>
									</span>
									{p.count > 1 && <span class="count">{p.count}</span>}
								</button>
							</li>
						))}
					</ul>
				</Modal>
			)}
		</>
	);
}

const iconName = (name: string) => {
	const key = `icons.${name}`;
	if (t(key) !== key) return t(key);
	const text = name.replace(/[-_]+/g, " ").trim();
	return text.charAt(0).toUpperCase() + text.slice(1);
};

/** `bare` shows the icon alone, for a header where its name says nothing. */
export function IconField({ value, set, bare }: { value: string; set: (v: string) => void; bare?: boolean }) {
	const [picker, setPicker] = useState<"icons" | "apps" | null>(null);
	const [query, setQuery] = useState("");
	const [savingApp, setSavingApp] = useState(false);
	const [appError, setAppError] = useState("");
	const file = useRef<HTMLInputElement>(null);
	const request = useRef<AbortController | null>(null);
	useEffect(() => () => request.current?.abort(), []);
	useEffect(() => {
		if (picker === "icons" && !userIcons.value)
			api("GET", "/api/admin/icons")
				.then((l) => (userIcons.value = l))
				.catch(() => (userIcons.value = []));
	}, [picker]);
	const pick = (name: string) => {
		set(name);
		setPicker(null);
	};
	const addImage = (name: string) => {
		userIcons.value = [...new Set([...(userIcons.value ?? []), name])];
		pick(`img:${name}`);
	};
	const upload = async (f: File) => {
		try {
			const res = await fetch(`/api/admin/icon?name=${encodeURIComponent(f.name)}`, { method: "POST", body: f });
			if (!res.ok) throw new Error(await res.text());
			const { name } = await res.json();
			addImage(name);
		} catch (e) {
			say((e as Error).message);
		}
	};
	const backToIcons = () => {
		request.current?.abort();
		request.current = null;
		setSavingApp(false);
		setAppError("");
		setPicker("icons");
	};
	const useAppIcon = async (app: App) => {
		if (request.current) return;
		const controller = new AbortController();
		request.current = controller;
		setSavingApp(true);
		setAppError("");
		try {
			const res = await fetch(appIconUrl(app.exe || app.path, app.process, app.name), { method: "POST", signal: controller.signal });
			if (!res.ok) throw new Error(res.status === 404 ? t("editor.app_icon_unavailable") : await res.text());
			const { name } = await res.json();
			if (!controller.signal.aborted) addImage(name);
		} catch (e) {
			if (!controller.signal.aborted) setAppError((e as Error).message);
		} finally {
			if (request.current === controller) {
				request.current = null;
				setSavingApp(false);
			}
		}
	};
	const q = query.trim();
	const names = q
		? Object.keys(ICONS)
				.map((n) => ({ n, score: fuzzy(q, `${n} ${iconName(n)}`) }))
				.filter((x) => x.score)
				.sort((a, b) => b.score - a.score)
				.map((x) => x.n)
		: Object.keys(ICONS);
	return (
		<>
			{bare ? (
				<button type="button" class="icon-pick" aria-label={t("editor.choose_an_icon")} title={t("editor.choose_an_icon")} onClick={() => setPicker("icons")}>
					<Icon name={value} size={26} />
					<span>
						<Icon name="edit" size={12} />
					</span>
				</button>
			) : (
				<button type="button" class="picker" onClick={() => setPicker("icons")}>
					<span class="app-badge">{value ? <Icon name={value} size={18} /> : null}</span>
					<span class="picker-text">
						<span>{value ? (value.startsWith("img:") ? value.slice(4) : iconName(value)) : t("editor.no_icon")}</span>
					</span>
					<Icon name="chevron-right" size={14} />
				</button>
			)}
			{picker === "apps" && (
				<AppPicker
					initialTab="installed"
					onPick={useAppIcon}
					onClose={backToIcons}
					busy={savingApp}
					error={appError}
					footer={
						<button type="button" class="btn" onClick={backToIcons}>
							{t("hub.back")}
						</button>
					}
				/>
			)}
			{picker === "icons" && (
				<Modal
					title={t("editor.choose_an_icon")}
					onClose={() => setPicker(null)}
					footer={
						<div class="row wrap end">
							<button type="button" class="btn ghost" onClick={() => pick("")}>
								{t("editor.no_icon")}
							</button>
							<div class="row wrap end">
								<button type="button" class="btn" onClick={() => file.current?.click()}>
									<Icon name="image" size={16} />
									{t("editor.import_an_image")}
								</button>
								<button type="button" class="btn" style={{ whiteSpace: "normal", maxWidth: "100%" }} onClick={() => setPicker("apps")}>
									<Icon name="app" size={16} />
									{t("editor.use_a_program_icon")}
								</button>
							</div>
							<input
								ref={file}
								type="file"
								accept=".png,.jpg,.jpeg,.webp,.gif,.svg"
								hidden
								onChange={(e) => e.currentTarget.files?.[0] && upload(e.currentTarget.files[0])}
							/>
						</div>
					}>
					<input
						class="search"
						autofocus
						placeholder={t("editor.search_icons_for_example_mic_play")}
						aria-label={t("editor.search_icons")}
						value={query}
						onInput={(e) => setQuery(e.currentTarget.value)}
					/>
					{(userIcons.value?.length ?? 0) > 0 && !query && (
						<>
							<h3 class="modal-sub">{t("editor.your_images")}</h3>
							<div class="icongrid">
								{userIcons.value!.map((name) => (
									<button
										type="button"
										key={name}
										class={`icon-opt${value === `img:${name}` ? " on" : ""}`}
										title={name}
										aria-label={name}
										onClick={() => pick(`img:${name}`)}>
										<Icon name={`img:${name}`} size={26} />
									</button>
								))}
							</div>
							<h3 class="modal-sub">{t("editor.dashhub_icons")}</h3>
						</>
					)}
					<div class="icongrid">
						{names.map((name) => (
							<button
								type="button"
								key={name}
								class={`icon-opt${value === name ? " on" : ""}`}
								title={`${iconName(name)} (${name})`}
								aria-label={iconName(name)}
								onClick={() => pick(name)}>
								<Icon name={name} size={22} />
							</button>
						))}
					</div>
					{!names.length && <p class="pick-empty">{t("editor.no_icon_has_that_name")}</p>}
				</Modal>
			)}
		</>
	);
}

type Folders = { path: string; parent: string | null; folders: { name: string; path: string }[]; photos: number };

function FolderField({ id, value, set }: { id: string; value: string; set: (v: string) => void }) {
	const [open, setOpen] = useState(false);
	const name = folderName(value);
	return (
		<>
			<button type="button" id={id} class="picker" title={value || undefined} onClick={() => setOpen(true)}>
				<span class="app-badge">
					<Icon name="folder" size={16} />
				</span>
				<span class="picker-text">
					<span>{name || t("editor.folder_choose")}</span>
					{value && name !== value && <span class="picker-sub">{value}</span>}
				</span>
				<Icon name="chevron-right" size={14} />
			</button>
			{open && <FolderDialog start={value} current={value} photos onPick={(path) => (set(path), setOpen(false))} onClose={() => setOpen(false)} />}
		</>
	);
}

function FoldersField({ id, label, value, set }: { id: string; label: string; value: string[]; set: (v: string[]) => void }) {
	const [open, setOpen] = useState(false);
	return (
		<div id={id} class="folders" role="group" aria-label={label}>
			{value.length > 0 && (
				<ul class="folders-list">
					{value.map((path) => (
						<li key={path} class="folders-row" title={path}>
							<span class="app-badge">
								<Icon name="folder" size={16} />
							</span>
							<span class="picker-text">
								<span>{folderName(path)}</span>
								{folderName(path) !== path && <span class="picker-sub">{path}</span>}
							</span>
							<button
								type="button"
								class="mini danger"
								aria-label={t("editor.remove_name", { name: path })}
								title={t("editor.remove_name", { name: path })}
								onClick={() => set(value.filter((x) => x !== path))}>
								<Icon name="x" size={14} />
							</button>
						</li>
					))}
				</ul>
			)}
			<button type="button" class="btn dashed small" onClick={() => setOpen(true)}>
				<Icon name="plus" size={14} />
				{t("editor.folder_add")}
			</button>
			{open && (
				<FolderDialog
					start=""
					onPick={(path) => {
						if (!value.includes(path)) set([...value, path]);
						setOpen(false);
					}}
					onClose={() => setOpen(false)}
				/>
			)}
		</div>
	);
}

const folderName = (path: string) => path.split(/[\\/]/).filter(Boolean).pop() || path;

export function FolderDialog({ start, current, photos, onPick, onClose }: { start: string; current?: string; photos?: boolean; onPick: (path: string) => void; onClose: () => void }) {
	const [here, setHere] = useState<Folders | null>(null);
	const [typed, setTyped] = useState(start);
	const [error, setError] = useState("");
	const go = (path: string) =>
		api<Folders>("GET", `/api/admin/folders?path=${encodeURIComponent(path)}`)
			.then((f) => {
				setHere(f);
				setTyped(f.path);
				return true;
			})
			.catch((e) => (setError(e.message), false));
	const visit = (path: string) => {
		setError("");
		void go(path);
	};
	useEffect(() => {
		// The server's editor runs on a linked PC, whose folders are not the server's: there the path is typed.
		if (!editingServer) void go(start).then((ok) => {
			if (!ok && start) void go("");
		});
	}, []);
	const pick = (path: string) => {
		const clean = path.trim();
		if (clean) onPick(clean);
	};
	const chosen = editingServer ? typed.trim() : here?.path;
	return (
		<Modal
			title={t("editor.folder_choose")}
			onClose={onClose}
			footer={
				<>
					{photos && !editingServer && here?.path && (
						<span class="hint" role="status">
							{t(here.photos === 1 ? "editor.folder_one_photo" : "editor.folder_n_photos", { n: here.photos })}
						</span>
					)}
					<button type="button" class="btn primary" disabled={!chosen} onClick={() => chosen && pick(chosen)}>
						<Icon name="check" size={16} />
						{t("editor.folder_use")}
					</button>
				</>
			}>
			<div class="row">
				<input
					class="search"
					autofocus
					spellcheck={false}
					placeholder={t("editor.folder_path_placeholder")}
					aria-label={t("editor.folder_path")}
					value={typed}
					onInput={(e) => setTyped(e.currentTarget.value)}
					onKeyDown={(e) => {
						if (e.isComposing || e.key !== "Enter" || !typed.trim()) return;
						e.preventDefault();
						if (editingServer) pick(typed);
						else visit(typed.trim());
					}}
				/>
				{!editingServer && (
					<button type="button" class="mini" title={t("editor.folder_open")} aria-label={t("editor.folder_open")} disabled={!typed.trim()} onClick={() => visit(typed.trim())}>
						<Icon name="chevron-right" size={16} />
					</button>
				)}
			</div>
			{error && (
				<p class="hint warn" role="alert">
					{error}
				</p>
			)}
			{editingServer ? (
				<p class="hint">{t("editor.folder_on_server")}</p>
			) : (
				<ul class="picklist">
					{!here && !error && <li class="pick-empty">{t("editor.loading")}</li>}
					{here && here.parent !== null && (
						<li>
							<button type="button" class="pickrow" onClick={() => visit(here.parent ?? "")}>
								<span class="app-badge">
									<Icon name="arrow-up" size={16} />
								</span>
								<span class="picker-text">
									<span>{t("editor.folder_up")}</span>
									<span class="picker-sub">{here.parent || t("editor.folder_roots")}</span>
								</span>
							</button>
						</li>
					)}
					{here?.folders.map((f) => (
						<li key={f.path}>
							<button type="button" class={`pickrow${current && f.path === current ? " on" : ""}`} onClick={() => visit(f.path)}>
								<span class="app-badge">
									<Icon name="folder" size={16} />
								</span>
								<span class="picker-text">
									<span>{f.name}</span>
								</span>
								<Icon name="chevron-right" size={14} />
							</button>
						</li>
					))}
					{here && !here.folders.length && <li class="pick-empty">{t("editor.folder_no_subfolders")}</li>}
				</ul>
			)}
		</Modal>
	);
}

const PHOTO_MAX = 5_000_000;
const PHOTO_TYPES = "image/png,image/jpeg,image/webp,image/gif";
const PHOTO_SIDES = [4096, 3072, 2560, 1920, 1440, 1080];

const encode = (canvas: HTMLCanvasElement, type: string, quality: number) => new Promise<Blob | null>((done) => canvas.toBlob(done, type, quality));

// A photo that fits is sent as it is. Past the limit it loses as little as it can: quality first, then size, step by step.
async function shrink(file: File): Promise<Blob> {
	if (file.size <= PHOTO_MAX && PHOTO_TYPES.split(",").includes(file.type)) return file;
	const bitmap = await createImageBitmap(file).catch(() => {
		throw new Error(t("editor.photo_unreadable"));
	});
	const long = Math.max(bitmap.width, bitmap.height);
	const sides = [Math.min(long, PHOTO_SIDES[0]), ...PHOTO_SIDES.filter((s) => s < Math.min(long, PHOTO_SIDES[0]))];
	const canvas = document.createElement("canvas");
	try {
		for (const side of sides) {
			const k = side / long;
			canvas.width = Math.max(1, Math.round(bitmap.width * k));
			canvas.height = Math.max(1, Math.round(bitmap.height * k));
			canvas.getContext("2d")!.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
			for (const quality of side === sides[sides.length - 1] ? [0.92, 0.85, 0.78, 0.65, 0.5] : [0.92, 0.85, 0.78]) {
				let blob = await encode(canvas, "image/webp", quality);
				if (blob?.type !== "image/webp") blob = await encode(canvas, "image/jpeg", quality);
				if (blob && blob.size <= PHOTO_MAX) return blob;
			}
		}
	} finally {
		bitmap.close();
	}
	throw new Error(t("editor.photo_too_big"));
}

export async function uploadPhoto(file: File): Promise<string> {
	const body = await shrink(file);
	const res = await fetch(`/api/admin/photo${editingServer ? "?deck=server" : ""}`, { method: "POST", body }).catch(() => {
		throw new Error(t("hub.the_pc_didnt_answer"));
	});
	if (!res.ok) throw new Error((await res.text()) || t("hub.error_status", { status: res.status }));
	const { name } = await res.json();
	if (!photoUrl(name)) throw new Error(t("hub.error_status", { status: res.status }));
	return name;
}

export function usePhotoUpload(multiple: boolean, onAdd: (names: string[]) => void) {
	const [busy, setBusy] = useState<[number, number] | null>(null);
	const input = useRef<HTMLInputElement>(null);
	const add = async (files: File[]) => {
		if (busy || !files.length) return;
		const done: string[] = [];
		for (const [i, file] of files.entries()) {
			setBusy([i + 1, files.length]);
			try {
				done.push(await uploadPhoto(file));
			} catch (e) {
				say(files.length > 1 ? `${file.name}: ${(e as Error).message}` : (e as Error).message);
			}
		}
		setBusy(null);
		if (done.length) onAdd(done);
	};
	const picker = (
		<input
			ref={input}
			type="file"
			accept="image/*"
			multiple={multiple}
			hidden
			onChange={(e) => {
				void add([...(e.currentTarget.files ?? [])]);
				e.currentTarget.value = "";
			}}
		/>
	);
	const dropped = (e: DragEvent) => [...(e.dataTransfer?.files ?? [])].filter((f) => f.type.startsWith("image/"));
	return { busy, add, picker, pick: () => input.current?.click(), dropped };
}

const busyText = (busy: [number, number]) => (busy[1] > 1 ? t("editor.photo_adding_n", { n: busy[0], total: busy[1] }) : t("editor.photo_adding"));

export function PhotoField({ id, value, set }: { id: string; value: string; set: (v: string | undefined) => void }) {
	const { busy, add, picker, pick, dropped } = usePhotoUpload(false, ([name]) => set(name));
	return (
		<div
			class="photo-one"
			onDragOver={(e) => e.preventDefault()}
			onDrop={(e) => {
				e.preventDefault();
				void add(dropped(e).slice(0, 1));
			}}>
			{photoUrl(value) && <img class="photo-thumb" src={photoUrl(value)} alt="" decoding="async" />}
			<div class="row wrap">
				<button type="button" id={id} class={`btn${value ? "" : " dashed"}`} disabled={!!busy} aria-busy={!!busy} onClick={pick}>
					<Icon name={busy ? "upload" : "image"} size={16} />
					{busy ? busyText(busy) : t(value ? "editor.photo_replace" : "editor.photo_choose")}
				</button>
				{value && !busy && (
					<button type="button" class="btn ghost" onClick={() => set(undefined)}>
						<Icon name="trash" size={16} />
						{t("editor.photo_remove")}
					</button>
				)}
			</div>
			{picker}
		</div>
	);
}

function PhotosField({ id, value, set }: { id: string; value: string[]; set: (v: string[]) => void }) {
	const latest = useRef(value);
	latest.current = value;
	const { busy, add, picker, pick, dropped } = usePhotoUpload(true, (names) => set([...new Set([...latest.current, ...names])]));
	const dragged = useRef<number | null>(null);
	const move = (from: number, to: number) => {
		if (to < 0 || to >= value.length || from === to) return;
		const next = [...value];
		next.splice(to, 0, ...next.splice(from, 1));
		set(next);
	};
	return (
		<>
			<div
				class="photo-list"
				onDragOver={(e) => e.preventDefault()}
				onDrop={(e) => {
					e.preventDefault();
					if (dragged.current === null) void add(dropped(e));
				}}>
				{value.map((name, i) => (
					<figure
						key={name}
						class="photo-cell"
						draggable
						onDragStart={() => (dragged.current = i)}
						onDragEnd={() => (dragged.current = null)}
						onDrop={(e) => {
							if (dragged.current === null) return;
							e.preventDefault();
							e.stopPropagation();
							move(dragged.current, i);
							dragged.current = null;
						}}>
						{photoUrl(name) && <img src={photoUrl(name)} alt={t("hub.gallery_photo_n", { n: i + 1, total: value.length })} loading="lazy" decoding="async" draggable={false} />}
						<span class="photo-tools">
							<button type="button" class="mini" aria-label={t("editor.photo_move_earlier")} title={t("editor.photo_move_earlier")} disabled={i === 0} onClick={() => move(i, i - 1)}>
								<Icon name="chevron-left" size={16} />
							</button>
							<button
								type="button"
								class="mini"
								aria-label={t("editor.photo_move_later")}
								title={t("editor.photo_move_later")}
								disabled={i === value.length - 1}
								onClick={() => move(i, i + 1)}>
								<Icon name="chevron-right" size={16} />
							</button>
							<button
								type="button"
								class="mini danger"
								aria-label={t("editor.photo_remove")}
								title={t("editor.photo_remove")}
								onClick={() => set(value.filter((x) => x !== name))}>
								<Icon name="x" size={16} />
							</button>
						</span>
					</figure>
				))}
				<button type="button" id={id} class="photo-add" disabled={!!busy} aria-busy={!!busy} onClick={pick}>
					<Icon name={busy ? "upload" : "plus"} size={20} />
					<span aria-live="polite">{busy ? busyText(busy) : t("editor.photos_add")}</span>
				</button>
			</div>
			<span class="hint">{t("editor.photos_hint")}</span>
			{picker}
		</>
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
